"""gen_version 2.2: fixed, defect-independent scan inventory; scan-class
defects replace a planned scan; D046 SPED semantics; determinism."""
import json
import random
from decimal import Decimal

import pytest

from malha.forge import GEN_VERSION
from malha.forge.defects import SCAN_CLASSES
from malha.forge.generator import (
    N_SCANS,
    SCAN_INVENTORY,
    build_world,
    emit,
    scan_inventory,
    world_hash,
)
from malha.oracle.oracle import agreement, recompute

SCAN = sorted(SCAN_CLASSES)
DEFECT_SETS = [
    [],
    ["unrecorded_nfe"],
    ["scan_personal_expense"],
    ["scan_cutoff_delivery", "scan_value_alteration"],
    SCAN,
    None,
]


def _plan_key(world):
    return [(p["scan_id"], p["doc_id"], p["scan_type"], p["layout"])
            for p in world["scan_plans"]]


def test_gen_version_is_2_2():
    assert GEN_VERSION == "2.2"
    assert build_world(3, defect_classes=[])["gen_version"] == "2.2"


def test_fixed_inventory_constant():
    assert SCAN_INVENTORY == {"receipt": 4, "danfe": 8, "nfse": 4, "canhoto": 4}
    assert N_SCANS == 20


@pytest.mark.parametrize("seed", [7, 42, 101, 102, 103, 104, 105, 311, 2024])
def test_inventory_is_20_and_defect_independent(seed):
    """The lock: 20.0 / 20.0 / 20.0 whatever the defect list, and the SAME
    documents scanned in the defect-free and every defective variant."""
    ref = build_world(seed, defect_classes=[])
    for classes in DEFECT_SETS:
        w = build_world(seed, defect_classes=classes)
        assert scan_inventory(w["scan_plans"]) == SCAN_INVENTORY
        assert len(w["scan_plans"]) == N_SCANS
        assert _plan_key(w) == _plan_key(ref)


def test_plan_strata_exist_in_defect_free_worlds():
    """The strata that make every scan defect injectable (2 hospedagem
    receipts, 2 December canhotos, 2 creditable purchase DANFEs) are part of
    the baseline, so their presence is not a defect cue."""
    for seed in (7, 42, 103):
        w = build_world(seed, defect_classes=[])
        by_id = {d.doc_id: d for d in w["docs"]}
        def docs(t, w=w, by_id=by_id):
            return [by_id[p["doc_id"]] for p in w["scan_plans"] if p["scan_type"] == t]
        assert sum("HOSPEDAGEM" in d.items[0].descr for d in docs("receipt")) >= 2
        assert sum(d.dt_doc.month == 12 for d in docs("canhoto")) >= 2
        danfe = docs("danfe")
        assert sum(d.direction == "out" for d in danfe) == 4
        assert sum(d.direction == "in" for d in danfe) == 4
        assert sum(d.direction == "in" and d.creditable for d in danfe) >= 2
        # each canhoto belongs to a scanned sale DANFE
        sale_ids = {d.doc_id for d in danfe if d.direction == "out"}
        assert {d.doc_id for d in docs("canhoto")} == sale_ids
        assert [p["layout"] for p in w["scan_plans"] if p["scan_type"] == "nfse"].count("sp") == 2


@pytest.mark.parametrize("seed", [42, 104])
def test_scan_defects_replace_never_append(seed, tmp_path):
    clean = build_world(seed, defect_classes=[])
    dirty = build_world(seed, defect_classes=SCAN)
    planned = {p["scan_id"] for p in dirty["scan_plans"]}
    assert set(dirty["scan_overrides"]) <= planned
    assert len(dirty["scan_overrides"]) == 4          # one distinct scan per defect
    for d in dirty["defects"]:
        assert d["params"]["scan_id"] in planned
    a, b = tmp_path / "clean", tmp_path / "dirty"
    emit(clean, a)
    emit(dirty, b)
    fa = sorted(p.name for p in (a / "docs" / "scans").glob("*.png"))
    fb = sorted(p.name for p in (b / "docs" / "scans").glob("*.png"))
    assert fa == fb and len(fa) == N_SCANS
    assert sorted(p.name for p in (a / "docs" / "ocr").glob("*.json")) == \
        sorted(p.name for p in (b / "docs" / "ocr").glob("*.json"))
    # exactly the defect-carrying scans differ in pixels; the rest are identical
    differing = {n.removesuffix(".png") for n in fa
                 if (a / "docs" / "scans" / n).read_bytes() != (b / "docs" / "scans" / n).read_bytes()}
    assert differing == set(dirty["scan_overrides"])
    man = json.loads((b / "world.json").read_text())
    assert man["n_scans"] == N_SCANS
    assert man["scan_inventory"] == SCAN_INVENTORY
    assert man["gen_version"] == "2.2" and man["lexical_profile"] == "overt"
    # the manifest never states which classes were injected
    assert "defect" not in json.dumps(man["truth_fields"])


@pytest.mark.parametrize("noise", ["clean", "noisy_scan"])
def test_v22_byte_determinism(noise, tmp_path):
    classes = ["nfe_value_mismatch", "scan_value_alteration", "scan_ineligible_credit_desc"]
    a, b = tmp_path / "a", tmp_path / "b"
    emit(build_world(105, defect_classes=classes), a, scan_noise=noise)
    emit(build_world(105, defect_classes=classes), b, scan_noise=noise)
    assert world_hash(a) == world_hash(b)


@pytest.mark.parametrize("seed", [101, 102, 103])
def test_oracle_gate_holds_on_overt_v22(seed, tmp_path):
    """Frozen oracle, unchanged: 100% agreement on overt 2.2 worlds carrying
    all four scan classes plus a book defect on a possibly shared document."""
    w = build_world(seed, defect_classes=["nfe_value_mismatch", "cutoff_violation"] + SCAN)
    emit(w, tmp_path)
    efd = (tmp_path / "efd_contrib.txt").read_text()
    post = (tmp_path / "postings.jsonl").read_text()
    findings = recompute((tmp_path / "ecd.txt").read_text(), efd, post)
    defects = json.loads((tmp_path / "defects.json").read_text())
    ocr = {p.stem: json.loads(p.read_text())["full_text"]
           for p in (tmp_path / "truth" / "ocr_perfect").glob("*.json")}
    gate = agreement(defects, findings, efd, post, ocr)
    assert gate["agreement"] == 1.0, gate


def test_scan_defects_avoid_documents_hit_by_book_defects():
    for seed in range(40, 60):
        w = build_world(seed, defect_classes=["nfe_value_mismatch", "duplicate_posting",
                                              "scan_value_alteration"])
        book_docs = {d["params"].get("doc_id") for d in w["defects"]
                     if not d["defect_class"].startswith("scan_")}
        scan = next(d for d in w["defects"] if d["defect_class"] == "scan_value_alteration")
        assert scan["params"]["doc_id"] not in book_docs


def test_service_topup_guarantees_four_nfse():
    """Economies with < 4 service documents get end-of-stream top-ups, so the
    NFS-e quota never depends on luck. Simulated directly: no pool seed is
    touched."""
    from malha.forge.company import gen_company
    from malha.forge.economy import simulate
    for seed in range(1, 40):
        rng = random.Random(seed)
        profile, customers, suppliers = gen_company(rng, "t")
        docs, _l, stats = simulate(rng, profile, customers, suppliers, 2025, 12)
        assert sum(d.kind == "service" for d in docs) >= 4
        assert stats["counters"]["service"] >= 4


def test_short_world_is_best_effort_not_an_error():
    w = build_world(101, months=1, defect_classes=[])
    assert len(w["scan_plans"]) <= N_SCANS


# ---- D046 SPED semantics, asserted on a 2.2 world -------------------------

def _rows(text, reg):
    return [ln.split("|") for ln in text.splitlines() if ln.startswith(f"|{reg}|")]


def test_d046_sped_semantics_on_v22_world(tmp_path):
    w = build_world(104, defect_classes=[])
    emit(w, tmp_path)
    efd = (tmp_path / "efd_contrib.txt").read_text()
    ecd = (tmp_path / "ecd.txt").read_text()
    # block openers: 0 = block has data
    for reg in ("0001", "A001", "C001", "M001"):
        assert _rows(efd, reg)[0][2] == "0"
    for reg in ("0001", "I001", "J001"):
        assert _rows(ecd, reg)[0][2] == "0"
    # 0110: non-cumulative regime, IND_REG_CUM blank
    r0110 = _rows(efd, "0110")[0]
    assert r0110[2] == "1" and r0110[5] == ""
    # C100 IND_OPER: 0 = entrada, 1 = saída — cross-checked against the docs
    direction = {d["num_doc"]: d["direction"] for d in w["c_docs"]}
    c100 = _rows(efd, "C100")
    assert c100
    for r in c100:
        assert r[2] == ("1" if direction[r[8]] == "out" else "0")
    assert all(r[2] == "0" for r in _rows(efd, "A100"))   # all services are acquisitions
    # C170: outbound CST 01 with non-zero base/rate; inbound 50 or 70
    cur = None
    seen_out = seen_in = False
    for ln in efd.splitlines():
        p = ln.split("|")
        if ln.startswith("|C100|"):
            cur = direction[p[8]]
        elif ln.startswith("|C170|"):
            if cur == "out":
                seen_out = True
                assert p[25] == "01" and Decimal(p[26].replace(",", ".")) > 0
                assert Decimal(p[27].replace(",", ".")) == Decimal("1.65")
            else:
                seen_in = True
                assert p[25] in ("50", "70")
    assert seen_out and seen_in
    # block 9: 9900 counts include the control records themselves
    lines = [ln for ln in efd.splitlines() if ln]
    counts = {r[2]: int(r[3]) for r in _rows(efd, "9900")}
    for reg in ("9900", "9990", "9999", "C100"):
        assert counts[reg] == sum(1 for ln in lines if ln.startswith(f"|{reg}|"))
    assert int(_rows(efd, "9999")[0][2]) == len(lines)
    # NF-e XML emitter follows direction
    sale = next(d for d in w["c_docs"] if d["direction"] == "out")
    xml = (tmp_path / "docs" / "nfe" / f"{sale['doc_id']}.xml").read_text()
    assert f"<emit><CNPJ>{w['company']['cnpj']}</CNPJ>" in xml
    # money: comma decimals, never a dot-decimal amount in C100 VL_DOC
    assert all("." not in r[12] for r in c100)
    assert any("," in r[12] for r in c100)
