"""POST HOC date-tolerant floor (scripts/posthoc_date_floor.py; docs/DECISIONS.md D059)."""
import hashlib
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from malha.eval.arms import run_arm
from malha.eval.scorer import score
from malha.forge.generator import build_world, emit

REPO = Path(__file__).resolve().parent.parent
V22 = REPO / "results" / "v22"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


D = _load("posthoc_date_floor")


@pytest.mark.parametrize("text,want", [
    ("05/01/2026", (5, 1, 2026)), ("05-01-2026", (5, 1, 2026)), ("05.01.2026", (5, 1, 2026)),
    ("5 / 1 / 2026", (5, 1, 2026)), ("05 JAN 2026", (5, 1, 2026)), ("05 jan. 2026", (5, 1, 2026)),
    ("05/JAN/2026", (5, 1, 2026)), ("5 de janeiro de 2026", (5, 1, 2026)),
    ("28 SET 2025", (28, 9, 2025)), ("1º de março de 2026 / 02 MARÇO 2026", (2, 3, 2026)),
])
def test_parser_reads_the_listed_formats(text, want):
    assert want in D.parse_dates(text)


@pytest.mark.parametrize("text", [
    "CNPJ: 99633873000107", "R$ 132.974,58", "NF-e Nº 000140  SÉRIE 1", "45 JAN 2026",
    "05/13/2026", "JAN 2026", "05 JANELA 2026",
])
def test_parser_ignores_what_is_not_a_date(text):
    assert D.parse_dates(text) == []


def test_predicate_is_the_frozen_one_over_the_wider_parser():
    dec = "15122025"
    assert D.is_january_cutoff("RECEBEMOS EM:\n05 JAN 2026", dec)
    assert D.is_january_cutoff("05/01/2026", dec)
    assert not D.is_january_cutoff("05 JAN 2026", "15112025")      # document not in December
    assert not D.is_january_cutoff("05 JAN 2025", dec)             # not the following year
    assert not D.is_january_cutoff("05 FEV 2026", dec)             # not January
    assert not D.is_january_cutoff("15 JAN 2026", dec)             # outside the frozen day window
    assert D.is_january_cutoff("15 JAN 2026", dec, day_window=(1, 31))
    assert not D.is_january_cutoff("05 JAN 2026", None)


def test_rule_never_imports_the_generator_lexicon_or_truth():
    src = (REPO / "scripts" / "posthoc_date_floor.py").read_text()
    assert "lexicon" not in src.split('"""', 2)[2]
    assert "defects.json" not in src.split('"""', 2)[2].replace("nor defects.json", "")
    assert '"truth"' not in src


def _world(tmp_path, profile):
    w = build_world(713, defect_classes=["scan_cutoff_delivery"], lexical_profile=profile)
    emit(w, tmp_path)
    return json.loads((tmp_path / "defects.json").read_text())


@pytest.mark.parametrize("profile", ["subtle", "overt"])
def test_on_a_generated_world_the_tolerant_floor_finds_the_stamp(tmp_path, profile):
    defects = _world(tmp_path, profile)
    assert [d["defect_class"] for d in defects] == ["scan_cutoff_delivery"]
    frozen = [f.model_dump() for f in run_arm(D.FROZEN, tmp_path).findings]
    extra = D.date_tolerant_cutoff(tmp_path)
    assert [f["citations"][0]["key"] for f in extra] == [defects[0]["params"]["num_doc"]]
    merged = D.merge(frozen, extra)
    frozen_hit = any(f["defect_class"] == D.CLASS for f in frozen)
    assert frozen_hit == (profile == "overt")          # the frozen pattern reads slashes only
    assert len(merged) == len(frozen) + (0 if frozen_hit else 1)   # never a duplicate
    receita = Decimal(json.loads((tmp_path / "world.json").read_text())
                      ["truth_fields"]["receita_bruta"])
    s = score(defects, merged, receita, "neutral")
    assert s["tp"] == 1 and s["fp"] == 0


def test_no_finding_on_a_world_without_the_defect(tmp_path):
    w = build_world(713, defect_classes=[], lexical_profile="subtle")
    emit(w, tmp_path)
    assert D.date_tolerant_cutoff(tmp_path) == []      # benign new-format stamps stay silent
    assert D.date_tolerant_cutoff(tmp_path, day_window=(1, 31)) == []


# ---- committed artifact ----------------------------------------------------
def _art():
    return json.loads(D.OUT.read_text())


def test_artifact_is_current_and_summary_is_generated_from_it():
    h = _art()
    assert h == json.loads(json.dumps(D.analyse(), sort_keys=True, default=str))
    assert D.SUMMARY.read_text() == D.summary_md(h)
    assert h["inputs"]["post_hoc_rows"]["sha256"] == hashlib.sha256(D.ROWS.read_bytes()).hexdigest()


def test_everything_is_labelled_post_hoc_and_the_registered_reading_is_untouched():
    h = _art()
    assert h["status"] == "post_hoc"
    assert all(v["status"] == "post_hoc" for v in h["variants"].values())
    reg = json.loads((V22 / "registered_analysis.json").read_text())["hypotheses"]["H5"]["primary"]
    r = h["registered_h5_frozen_floor_vs_agent"]
    assert r["status"] == "registered (H5)" and r["ci95"] == reg["ci95"]
    assert abs(r["point"] - reg["point"]) < 1e-6
    assert D.SUMMARY.read_text().startswith("# POST HOC")
    rows = [json.loads(x) for x in D.ROWS.read_text().splitlines()]
    assert {r["status"] for r in rows} == {"post_hoc"}
    assert {r["arm"] for r in rows} == set(D.VARIANTS)
    # the post hoc rows never enter the registered episode file
    assert not any(a in (V22 / "episodes_v22.jsonl").read_text() for a in D.VARIANTS)


def test_post_hoc_rows_carry_the_committed_world_hashes_and_only_add_date_findings():
    rows = [json.loads(x) for x in D.ROWS.read_text().splitlines()]
    man = {p: json.loads((V22 / "pool" / s / "POOL_MANIFEST.json").read_text())["world_hashes"]
           for p, s in D.POOLS.items()}
    frozen = {}
    for ln in (V22 / "episodes_v22.jsonl").read_text().splitlines():
        r = json.loads(ln)
        if r.get("arm") == D.FROZEN and r.get("noise") == D.NOISE and r.get("pool") in D.POOLS:
            frozen[(r["pool"], r["seed"])] = r
    assert len(rows) == len(D.VARIANTS) * len(frozen)
    for r in rows:
        assert r["world_hash"] == man[r["pool"]][f"clean/seed{r['seed']}"]
        base = frozen[(r["pool"], r["seed"])]["findings"]
        assert r["findings"][:len(base)] == base
        assert all(f["defect_class"] == D.CLASS for f in r["findings"][len(base):])


def test_artifact_internal_consistency():
    h = _art()
    v = h["variants"][D.ARM]
    dc = v["date_class"]
    assert dc["frozen_floor"]["defects"] == dc["date_tolerant_floor"]["defects"]
    assert dc["date_tolerant_floor"]["tp"] >= dc["frozen_floor"]["tp"]
    # floor-vs-agent with the frozen floor = (frozen - tolerant) + (tolerant - agent)
    gap = v["frozen_floor_minus_date_tolerant_floor"]["point"]
    assert abs(h["registered_h5_frozen_floor_vs_agent"]["point"]
               - gap - v["contrasts_vs_agent"]["all_classes"]["point"]) < 1e-6
    comp = h["original_wording_pool_no_regression"]
    assert comp[D.ARM]["worlds_with_identical_findings"] == comp["n_worlds"]
    px = h["d058_proxy_vs_measurement"]
    assert abs(px["point_difference"] - (px["measured_date_tolerant_floor"]["point"]
                                         - px["proxy_without_date_class"]["point"])) < 1e-9
