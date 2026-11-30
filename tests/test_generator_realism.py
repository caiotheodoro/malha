"""Generator realism audit (D068): the overlay is safe and leaves the
frozen generator alone; the committed artifact is internally consistent and
bound to its inputs. The full rebuild (`--check`) takes minutes and is run by
hand, not here."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import audit_generator_realism as audit
import v3_realism_overlay as ov

from malha.forge import generator
from malha.forge.generator import build_world, emit
from malha.oracle.oracle import recompute

SEED = 603


def _files(world) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "w"
        emit(world, d)
        return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(d.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def worlds():
    before = build_world(SEED, defect_classes=[])
    original = generator.simulate
    with ov.overlay():
        v3 = build_world(SEED, defect_classes=[])
        v3_again = build_world(SEED, defect_classes=[])
    assert generator.simulate is original
    after = build_world(SEED, defect_classes=[])
    return before, after, v3, v3_again


def test_overlay_leaves_frozen_generator_byte_identical(worlds):
    before, after, v3, _ = worlds
    assert before["signature"] == after["signature"]
    assert _files(before) == _files(after)
    assert v3["signature"] != before["signature"]


def test_overlay_is_deterministic(worlds):
    _, _, v3, v3_again = worlds
    assert v3["signature"] == v3_again["signature"]
    assert _files(v3) == _files(v3_again)


def test_overlay_world_is_balanced_and_silent(worlds):
    v3 = worlds[2]
    for lc in v3["lctos"]:
        assert (sum(ln["vl"] for ln in lc["lines"] if ln["dc"] == "D")
                == sum(ln["vl"] for ln in lc["lines"] if ln["dc"] == "C"))
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / "w"
        emit(v3, d)
        assert recompute((d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text(),
                         (d / "postings.jsonl").read_text()) == []


def test_overlay_removes_the_measured_texture(worlds):
    before, _, v3, _ = worlds
    m22 = audit.measure([before])["per_world"]
    m3 = audit.measure([v3])["per_world"]
    for k in ("credited_docs_booked_above_document_value",
              "creditable_docs_with_ambivalent_description",
              "travel_receipts_issued_by_other_suppliers",
              "lancamentos_dated_after_period_end",
              "nfe_items_with_service_wording",
              "adjacent_numbers_with_date_going_back"):
        assert m22[k]["mean"] > 0, k
        assert m3[k]["mean"] == 0, k
    assert len(v3["docs"]) == len(before["docs"])
    assert ([d.vl_doc for d in v3["docs"]] == [d.vl_doc for d in before["docs"]])


def test_renumber_closes_the_collateral_gap():
    w = build_world(SEED, defect_classes=["unrecorded_nfe"])
    nums = [int(lc["num_lcto"]) for lc in w["lctos"]]
    assert nums != list(range(1, len(nums) + 1))
    ov.renumber_world(w)
    assert [int(lc["num_lcto"]) for lc in w["lctos"]] == list(range(1, len(nums) + 1))


def test_artifact_bound_to_inputs_and_consistent():
    a = json.loads(audit.OUT.read_text())
    assert a["schema"] == audit.SCHEMA and a["status"] == "post_hoc_exploratory"
    for rel, digest in a["inputs"].items():
        assert audit.sha256(REPO / rel) == digest, rel
    assert a["regeneration"]["rows_with_signature_or_defect_mismatch"] == 0
    for c in a["fp_attribution"]["cells"]:
        mech = sum(m["fp"] for m in c["by_mechanism"].values())
        assert mech == c["fp_texture_consistent"]
        assert c["fp_texture_consistent"] + c["fp_unattributed"] == c["fp_all"]
        assert c["fp_texture_detail_quoted"] <= c["fp_texture_consistent"]
        assert sum(v["fp"] for v in c["by_class"].values()) == c["fp_all"]
    # the report is the rendering of the artifact, nothing typed
    assert audit.report(a) == audit.REPORT.read_text()


def test_artifact_overlay_gate():
    fs = json.loads(audit.OUT.read_text())["frozen_stack"]
    free = fs["defect_free"]["v3_overlay"]
    assert free["worlds_with_engine_findings"] == 0
    assert all(f["fp"] == 0 for f in free["floors"].values())
    g = fs["one_class_gate"]
    for cls, v3 in g["v3_overlay"].items():
        v22 = g["v22"][cls]
        assert v3["build_errors"] == 0, cls
        # the overlay may not lose oracle agreement the frozen generator has
        assert v3["agree"] >= v22["agree"] and v3["worlds"] == v22["worlds"], cls


def test_fp_counts_agree_with_the_fp_audit_population():
    """Cross-lane: D064 (scripts/build_v22_fp_audit.py) and this audit count the
    agent's false positives with different code; they must be the same findings."""
    theirs = json.loads((audit.V22 / "fp_audit" / "fp_audit.json").read_text())["cells"]
    ours = {f"{c['pool']}|{c['noise']}|{c['arm']}": c
            for c in json.loads(audit.OUT.read_text())["fp_attribution"]["cells"]}
    shared = sorted(set(theirs) & set(ours))
    assert len(shared) >= 5
    for key in shared:
        assert ours[key]["fp_all"] == theirs[key]["fp"], key
        assert ({k: v["fp"] for k, v in ours[key]["by_class"].items()}
                == theirs[key]["by_claimed_class"]), key
