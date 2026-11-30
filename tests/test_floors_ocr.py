"""Transcription-substitution floors: deterministic deskew + external caches.

No network, no model calls. Tesseract-dependent tests skip when the binary
(or its `por` traineddata) is absent; everything else runs everywhere.
"""
import hashlib
import importlib.util
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from malha.eval import ocr_floor as of
from malha.eval import preprocess as pp
from malha.eval.arms import EXTERNAL_OCR_ARMS, SCRIPTED, evaluate_world, run_arm
from malha.forge.generator import build_world, emit

SCAN_CLASSES = ["scan_personal_expense", "scan_cutoff_delivery",
                "scan_value_alteration", "scan_ineligible_credit_desc"]
REPO = Path(__file__).resolve().parents[1]


def _has_tesseract() -> bool:
    cmd = of.tesseract_cmd()
    if not cmd:
        return False
    langs = subprocess.run([cmd, "--list-langs"], capture_output=True, text=True, check=False)
    return "por" in (langs.stdout + langs.stderr).split()


needs_tesseract = pytest.mark.skipif(not _has_tesseract(),
                                     reason="tesseract binary with por traineddata not found")


def _tree_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def _page(angle: float = 0.0, w: int = 900, h: int = 1200) -> Image.Image:
    """Synthetic text-like page: horizontal dashes in rows, then rotated the
    way forge.scans._rotate does (PIL CCW, white fill)."""
    img = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(img)
    for row, y in enumerate(range(80, h - 80, 36)):
        x = 60 + (row * 37) % 50
        while x < w - 120:
            ln = 30 + (x * 7 + row * 13) % 70
            d.rectangle([x, y, x + ln, y + 12], fill=0)
            x += ln + 18
    return img.rotate(angle, resample=Image.BICUBIC, fillcolor=255) if angle else img


@pytest.fixture(scope="module")
def clean_world(tmp_path_factory):
    d = tmp_path_factory.mktemp("clean") / "w"
    emit(build_world(42, defect_classes=SCAN_CLASSES), d, scan_noise="clean")
    return d


def _copy_cache(world: Path, cache: Path, **extra) -> None:
    """External cache whose transcripts equal the world's own OCR text — lets
    the arm plumbing be tested with no OCR engine at all."""
    cache.mkdir(parents=True, exist_ok=True)
    for png in of.scan_paths(world):
        src = json.loads((world / "docs" / "ocr" / f"{png.stem}.json").read_text())
        row = {"doc_id": png.stem, "doc_type": src["doc_type"], "full_text": src["full_text"],
               "image_sha256": of.sha256_file(png), "spans": [], "status": "ok", **extra}
        (cache / f"{png.stem}.json").write_text(json.dumps(row, ensure_ascii=False))


DESKEW_ID = {"backend_name": "tesseract", "backend_version": "test",
             "preprocess": {"version": pp.PREPROCESS_VERSION, "variant": "deskew"}}
VLM_ID = {"backend_name": "vlm_onepass", "backend_version": of.vlm_backend_version(of.VLM_MODEL),
          "prompt_sha256": of.VLM_PROMPT_SHA256}


# ------------------------------------------------------------- preprocessing

@pytest.mark.parametrize("angle", [-3.0, -1.7, -0.6, 0.0, 0.8, 2.2, 3.0])
def test_estimate_skew_recovers_generator_rotation(angle):
    est = pp.estimate_skew(_page(angle))
    # correction is the opposite rotation, to within one fine search step
    assert est == pytest.approx(-angle, abs=0.15)


def test_estimate_skew_survives_noisy_scan_degradation():
    import random

    from malha.forge.scans import degrade
    img, _ = degrade(_page(), [], "noisy_scan", random.Random(5))
    applied = random.Random(5)
    applied.randrange(2**31)                    # degrade() draws the numpy seed first
    angle = applied.uniform(-3.0, 3.0)
    assert pp.estimate_skew(img) == pytest.approx(-angle, abs=0.2)


def test_deskew_restores_row_alignment():
    skewed = _page(2.4)
    out, meta = pp.preprocess(skewed, "deskew_only")

    def sharp(im):
        rows = (np.asarray(im) < 128).sum(axis=1).astype(float)
        return float((rows ** 2).sum())

    assert meta["skew_correction_deg"] == pytest.approx(-2.4, abs=0.15)
    assert sharp(out) > 1.5 * sharp(skewed)
    assert out.size == skewed.size and out.mode == "L"


def test_blank_page_is_zero_skew_and_raw_is_identity():
    blank = Image.new("L", (400, 600), 255)
    assert pp.estimate_skew(blank) == 0.0
    page = _page(1.0)
    out, meta = pp.preprocess(page, "raw")
    assert out.tobytes() == page.tobytes()
    assert meta == {"version": pp.PREPROCESS_VERSION, "variant": "raw",
                    "skew_correction_deg": 0.0}


@pytest.mark.parametrize("variant", sorted(pp.VARIANTS))
def test_preprocess_is_deterministic(variant):
    page = _page(-1.3)
    a, ma = pp.preprocess(page, variant)
    b, mb = pp.preprocess(page.copy(), variant)
    assert a.tobytes() == b.tobytes() and ma == mb


def test_despeckle_removes_salt_and_pepper_and_flatten_undoes_fade():
    page = np.asarray(_page()).copy()
    rng = np.random.RandomState(0)
    mask = rng.random(page.shape)
    noisy = page.copy()
    noisy[mask < 0.004] = 0
    noisy[mask > 0.996] = 255
    cleaned = np.asarray(pp.despeckle(Image.fromarray(noisy, mode="L")))
    assert (cleaned != page).mean() < 0.25 * (noisy != page).mean()

    # thermal fade as in forge.scans.degrade: ink pulled toward white, left->right
    grad = np.linspace(0, 55, page.shape[1], dtype=np.float32)[None, :]
    faded = Image.fromarray((page + (255 - page) * (grad / 255.0)).astype(np.uint8), mode="L")
    out = np.asarray(pp.stretch_contrast(pp.flatten_background(faded)))
    ink = page < 128
    assert out[ink].mean() < 40 and out[~ink].mean() > 240


def test_otsu_and_binarize():
    arr = np.concatenate([np.full(500, 30, np.uint8), np.full(1500, 220, np.uint8)])
    assert 30 <= pp.otsu_threshold(arr) < 220
    out = np.asarray(pp.binarize(_page()))
    assert set(np.unique(out)) <= {0, 255}


# ------------------------------------------------------------ cache contract

def test_cache_must_live_outside_the_world(clean_world, tmp_path):
    for inside in (clean_world, clean_world / "docs" / "vlm_ocr", clean_world / "x" / "y"):
        with pytest.raises(of.CacheError):
            of.assert_external(inside, clean_world)
    with pytest.raises(of.CacheError):      # a cache that would contain the world
        of.assert_external(clean_world.parent, clean_world)
    assert of.assert_external(tmp_path / "cache", clean_world) == (tmp_path / "cache").resolve()
    with pytest.raises(of.CacheError):
        of.build_tesseract_cache(clean_world, clean_world / "docs" / "ocr2")
    with pytest.raises(of.CacheError):
        of.transcribe_scan(lambda body: {}, clean_world, of.scan_paths(clean_world)[0],
                           clean_world / "docs" / "vlm_ocr")


def test_external_arms_refuse_missing_stale_or_wrong_reader_cache(clean_world, tmp_path):
    arm = "ocr_rules_book4_deskew"
    with pytest.raises(of.CacheError, match="needs ocr_cache"):
        run_arm(arm, clean_world)
    with pytest.raises(of.CacheError, match="missing"):
        run_arm(arm, clean_world, ocr_cache=tmp_path / "empty")
    with pytest.raises(of.CacheError, match="must live outside"):
        run_arm(arm, clean_world, ocr_cache=clean_world / "docs" / "ocr")

    cache = tmp_path / "cache"
    _copy_cache(clean_world, cache, **DESKEW_ID)
    run_arm(arm, clean_world, ocr_cache=cache)          # valid
    with pytest.raises(of.CacheError, match="stale"):   # a VLM arm must not read it
        run_arm("ocr_rules_book4_vlm", clean_world, ocr_cache=cache)
    with pytest.raises(of.CacheError, match="stale"):   # nor the raw control
        run_arm("ocr_rules_book4_reocr", clean_world, ocr_cache=cache)

    victim = min(cache.glob("*.json"))
    row = json.loads(victim.read_text())
    row["image_sha256"] = "0" * 64                      # transcript of other pixels
    victim.write_text(json.dumps(row))
    with pytest.raises(of.CacheError, match="stale"):
        run_arm(arm, clean_world, ocr_cache=cache)
    victim.unlink()
    with pytest.raises(of.CacheError, match="missing"):
        run_arm(arm, clean_world, ocr_cache=cache)
    (cache / "NFE-999999.json").write_text(json.dumps(row))
    with pytest.raises(of.CacheError):
        run_arm(arm, clean_world, ocr_cache=cache)


def test_external_arms_are_registered():
    assert set(EXTERNAL_OCR_ARMS) <= SCRIPTED
    assert {"ocr_rules_book4_deskew", "ocr_rules_book4_vlm",
            "ocr_rules_book4_reocr"} <= set(EXTERNAL_OCR_ARMS)


# ------------------------------------------------- arms over an external cache

@pytest.mark.parametrize("arm,ident", [("ocr_rules_book4_deskew", DESKEW_ID),
                                       ("ocr_rules_deskew", DESKEW_ID),
                                       ("ocr_rules_book4_vlm", VLM_ID),
                                       ("ocr_rules_vlm", VLM_ID)])
def test_external_arm_equals_in_world_arm_on_identical_transcripts(clean_world, tmp_path,
                                                                    arm, ident):
    """Same rules, same text, different cache location -> identical findings.
    Proves the new arms change the transcript source and nothing else."""
    cache = tmp_path / "cache"
    _copy_cache(clean_world, cache, **ident)
    before = _tree_digest(clean_world)
    base = "ocr_rules_book4" if "book4" in arm else "ocr_rules"
    got = [f.model_dump() for f in run_arm(arm, clean_world, ocr_cache=cache).findings]
    ref = [f.model_dump() for f in run_arm(base, clean_world).findings]
    assert got == ref
    assert {f["defect_class"] for f in got} >= set(SCAN_CLASSES)
    assert _tree_digest(clean_world) == before          # the world was only read


def test_unread_document_degrades_instead_of_crashing(clean_world, tmp_path):
    cache = tmp_path / "cache"
    _copy_cache(clean_world, cache, **VLM_ID)
    for p in cache.glob("*.json"):                      # every transcript failed
        row = json.loads(p.read_text())
        row.update(full_text="", status="failed")
        p.write_text(json.dumps(row))
    rep = of.require_cache(clean_world, cache, EXTERNAL_OCR_ARMS["ocr_rules_book4_vlm"][1])
    assert len(rep["failed"]) == rep["n_scans"] and rep["n_ok"] == 0
    with pytest.raises(of.CacheError, match="failed"):
        of.require_cache(clean_world, cache, allow_failed=False)
    blind = run_arm("ocr_rules_book4_vlm", clean_world, ocr_cache=cache)
    ref = run_arm("malha_rules_book4", clean_world)
    assert [f.model_dump() for f in blind.findings] == [f.model_dump() for f in ref.findings]


def test_evaluate_world_passes_cache_through(clean_world, tmp_path):
    cache = tmp_path / "cache"
    _copy_cache(clean_world, cache, **DESKEW_ID)
    defects = json.loads((clean_world / "defects.json").read_text())
    receita = Decimal(json.loads((clean_world / "world.json").read_text())
                      ["truth_fields"]["receita_bruta"])
    a = evaluate_world(clean_world, defects, receita, "ocr_rules_book4_deskew", ocr_cache=cache)
    b = evaluate_world(clean_world, defects, receita, "ocr_rules_book4")
    assert a["expected_loss_brl"] == b["expected_loss_brl"] and a["fn"] == 0


# ------------------------------------------------ real Tesseract (integration)

@pytest.fixture(scope="module")
def noisy_world(tmp_path_factory):
    """A noisy_scan world trimmed to 4 scans (one DANFE, one canhoto, two
    others) so the real-OCR tests stay fast; generated with the perfect
    backend so the fixture itself needs no Tesseract."""
    import shutil
    full = tmp_path_factory.mktemp("noisy_full") / "w"
    emit(build_world(42, defect_classes=SCAN_CLASSES), full, scan_noise="noisy_scan")
    d = tmp_path_factory.mktemp("noisy") / "w"
    ids = [p.stem for p in of.scan_paths(full)]
    keep = set([i for i in ids if i.endswith("-CANH")][:1]
               + [i for i in ids if i.startswith("NFE-") and not i.endswith("-CANH")][:1]
               + [i for i in ids if not i.startswith("NFE-")][:2])

    def ignore(src, names):
        if Path(src).name in ("scans", "ocr", "ocr_perfect"):
            return [n for n in names if Path(n).stem not in keep]
        return []
    shutil.copytree(full, d, ignore=ignore)
    assert len(of.scan_paths(d)) == len(keep) == 4
    return d


@needs_tesseract
def test_tesseract_cache_is_external_idempotent_and_byte_deterministic(noisy_world, tmp_path):
    before = _tree_digest(noisy_world)
    c1, c2 = tmp_path / "a", tmp_path / "b"
    r1 = of.build_tesseract_cache(noisy_world, c1, "deskew")
    n = len(of.scan_paths(noisy_world))
    assert (r1["written"], r1["kept"]) == (n, 0)
    r1b = of.build_tesseract_cache(noisy_world, c1, "deskew")
    assert (r1b["written"], r1b["kept"]) == (0, n)       # resumable, no rework
    of.build_tesseract_cache(noisy_world, c2, "deskew")
    for p in sorted(c1.glob("*.json")):
        assert p.read_bytes() == (c2 / p.name).read_bytes()
    row = json.loads(min(c1.glob("*.json")).read_text())
    assert row["backend_name"] == "tesseract" and row["backend_version"] == of.tesseract_version()
    assert row["preprocess"]["variant"] == "deskew" and row["status"] == "ok"
    assert row["spans"] == [] and row["n_spans"] > 0
    # a recipe change invalidates the rows instead of mixing transcripts
    r_raw = of.build_tesseract_cache(noisy_world, c1, "raw")
    assert r_raw["written"] == n
    assert _tree_digest(noisy_world) == before


@needs_tesseract
def test_deskew_floor_end_to_end_reads_more_than_raw(noisy_world, tmp_path):
    raw, dsk = tmp_path / "raw", tmp_path / "deskew"
    of.build_tesseract_cache(noisy_world, raw, "raw")
    of.build_tesseract_cache(noisy_world, dsk, "deskew")
    f_raw, f_dsk = (of.transcript_fidelity(noisy_world, c) for c in (raw, dsk))
    assert f_dsk["n_docs"] == f_raw["n_docs"] > 0 and f_dsk["n_missing"] == 0
    # deskewing a +-3 degree page must not read fewer tokens than not deskewing
    assert f_dsk["all_hit"] >= f_raw["all_hit"]
    res = run_arm("ocr_rules_book4_deskew", noisy_world, ocr_cache=dsk)
    ctrl = run_arm("ocr_rules_book4_reocr", noisy_world, ocr_cache=raw)
    assert res.n_tool_calls == ctrl.n_tool_calls         # same scripted episode shape
    with pytest.raises(of.CacheError):                   # caches are not interchangeable
        run_arm("ocr_rules_book4_deskew", noisy_world, ocr_cache=raw)


# ---------------------------------------------------------- runner script CLI

def _script():
    spec = importlib.util.spec_from_file_location(
        "run_vlm_ocr_floor", REPO / "scripts" / "run_vlm_ocr_floor.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_vlm_ocr_floor"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_parse_seeds_and_layout(tmp_path):
    m = _script()
    assert m.parse_seeds("501-503,510") == [501, 502, 503, 510]
    assert m.parse_seeds(None) is None
    c = m.cache_dir(tmp_path, "legacy_v21", "tess_deskew", "noisy_scan", 501)
    assert c == tmp_path / "cache" / "legacy_v21" / "tess_deskew" / "noisy_scan" / "seed501"
    assert m.OUT_ROOT == REPO / "results" / "v2" / "vlm_ocr"
    assert set(m.ARM_BACKEND) == set(EXTERNAL_OCR_ARMS)


def test_eval_cli_skips_incomplete_arms_and_is_byte_deterministic(tmp_path):
    m = _script()
    pool, out = tmp_path / "pool", tmp_path / "out"
    for seed in (42, 43):
        emit(build_world(seed, defect_classes=SCAN_CLASSES),
             pool / "clean" / f"seed{seed}", scan_noise="clean")
    # deskew cache complete for both worlds; VLM cache for only one
    for seed in (42, 43):
        _copy_cache(pool / "clean" / f"seed{seed}",
                    m.cache_dir(out, "t", "tess_deskew", "clean", seed), **DESKEW_ID)
    _copy_cache(pool / "clean" / "seed42",
                m.cache_dir(out, "t", m.VLM_BACKEND, "clean", 42), **VLM_ID)
    before = _tree_digest(pool)
    argv = ["eval", "--pool-root", str(pool), "--pool-tag", "t", "--out-root", str(out),
            "--noise", "clean"]
    m.main(argv)
    ep = out / "episodes_t.jsonl"
    rows = [json.loads(ln) for ln in ep.read_text().splitlines()]
    arms = {r["arm"] for r in rows}
    assert "ocr_rules_book4_deskew" in arms and "ocr_rules_book4" in arms
    assert not any(a.endswith(("_vlm", "_reocr")) for a in arms)   # incomplete
    assert all(len([r for r in rows if r["arm"] == a]) == 2 for a in arms)
    by = {(r["arm"], r["seed"]): r for r in rows}
    for seed in (42, 43):
        assert (by[("ocr_rules_book4_deskew", seed)]["neutral_loss"]
                == by[("ocr_rules_book4", seed)]["neutral_loss"])
        assert by[("ocr_rules_book4_deskew", seed)]["ocr_backend"]["n_scans"] > 0
    first = ep.read_bytes()
    m.main(argv)
    assert ep.read_bytes() == first                    # rerun rewrites identical bytes
    with pytest.raises(SystemExit):
        m.main([*argv, "--strict"])
    m.main(["summary", "--pool-tag", "t", "--out-root", str(out)])
    summ = json.loads((out / "summary_t.json").read_text())
    k = "ocr_rules_book4_deskew_minus_ocr_rules_book4|clean"
    assert summ["paired_contrasts"][k]["mean_diff_brl"] == 0.0
    assert summ["arms"]["ocr_rules_book4_deskew|clean"]["n_worlds"] == 2
    assert _tree_digest(pool) == before                # pool untouched by eval/summary
