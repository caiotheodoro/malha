"""Migration checks of the seed-521 overlay (lane
`seed521-overlay-implementation`, D121): the gate written for src/ as a
draft patch, the floors under the frozen and the patched engine,
and the committed report.

src/ is never written: the patches are applied to a copy under tmp_path and
read by a child interpreter. Only development seeds (8001-8060) are built;
the held-out range 8101-8160 is read from the report.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "results" / "v3x_seed521" / "migration" / "REPORT.json"
PROTO = ROOT / "results" / "v3x_seed521" / "migration" / "PROTOCOL.json"
PINNED = ROOT / "migration" / "gen3_draft" / "PINNED_TESTS.json"


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


mig = _load("v3x_migration_check")
x = mig.x
J100 = mig.J100_CLASS
D = Decimal
SYNTHETIC_SEED, ANALYTIC_SEED = 8004, 8001     # where the J100-alone stream lands


@pytest.fixture(scope="module")
def patched(tmp_path_factory):
    td = tmp_path_factory.mktemp("patched")
    before = subprocess.run(["git", "status", "--porcelain", "--", "src"], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout
    src = mig.patched_tree(td)
    after = subprocess.run(["git", "status", "--porcelain", "--", "src"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout
    assert before == after
    return src, td


@pytest.fixture(scope="module")
def art():
    return json.loads(ART.read_text())


# ---- the gate patch ---------------------------------------------------------
def test_gate_patch_applies_after_the_src_patch_and_adds_one_module(patched):
    src, _ = patched
    added = sorted(p.relative_to(src).as_posix() for p in src.rglob("*.py")
                   if not (ROOT / "src" / p.relative_to(src)).exists())
    assert added == ["malha/forge/gate.py"]
    only_src = mig.patched_tree(src.parent / "only_src", gate=False)
    touched = sorted(p.relative_to(src).as_posix() for p in src.rglob("*.py")
                     if not (only_src / p.relative_to(src)).exists()
                     or p.read_bytes() != (only_src / p.relative_to(src)).read_bytes())
    assert touched == ["malha/cli.py", "malha/eval/runner.py", "malha/forge/gate.py"]


def test_gate_patch_reads_the_defect_list_only_to_compare(patched):
    """AGENTS rule 5: the oracle recomputes from artifacts. In the drafted
    gate, defects.json is read once, after `recompute` has its inputs, and
    `recompute` is not given it."""
    text = (patched[0] / "malha" / "forge" / "gate.py").read_text()
    assert text.count('"defects.json"') == 1
    assert "truth/defects" not in text
    call = text[text.index("findings = recompute((d /"):].split("\n", 1)[0]
    assert "defects" not in call


def test_patched_generate_gated_writes_the_overlay_world_and_the_floor_moves(patched):
    """One world whose J100 break is on a synthetic row, one on an analytic
    row. Same bytes from both paths; the frozen engine's `malha_rules` misses
    the first break and the patched engine's does not; nothing else moves."""
    src, td = patched
    jobs = [(SYNTHETIC_SEED, [J100], "overt"), (ANALYTIC_SEED, [J100], "overt")]
    theirs = mig._child(src, td, mig._job("gen", worlds=jobs))
    assert theirs["gen_version"] == "3.0-draft"
    for job, b, kind in zip(jobs, theirs["worlds"], ("S", "A")):
        a = mig.overlay_side(job)
        assert a["refused"] is None and b["refused"] is None
        assert a["files"] == b["files"] and a["gate"] == b["gate"] == [1, 1]
        assert a["label"] == x.gen_label() and b["label"] == "3.0-draft"
        assert [j["kind"] for j in a["j100"]] == [kind]
        assert b["coverage"]["unread"] == []
        for arm in ("file_as_is", "flag_everything"):
            assert a["arms"][arm] == b["arms"][arm]
        fa, fb = a["arms"]["malha_rules"], b["arms"]["malha_rules"]
        assert fb["matched_classes"] == [J100] and fa["fp"] == fb["fp"] == 0
        if kind == "S":
            assert fa["matched_classes"] == [] and fa["fn"] == 1
            assert D(fb["loss"]) < D(fa["loss"])
        else:
            assert fa == fb


def test_gate_counterfactuals_in_the_patched_copy(patched):
    """The drafted gate with the aggregate rule unmapped reproduces the
    D054/D069 miss and leaves nothing; with no rule named for J150 the
    precheck stops before any defect exists."""
    src, td = patched
    cf = mig._child(src, td, mig._job("counterfactuals", seed=8001,
                                      synthetic_row="1.01"))["counterfactuals"]
    assert cf["agg_unmapped"] == {"raised": "GateFailure", "missed": [J100],
                                  "entries_left_on_disk": 0}
    assert cf["agg_mapped"] == {"gate": [1, 1], "written": True, "row_broken": "1.01"}
    assert cf["j150_rule_unnamed"]["raised"] == "CoverageError"
    assert cf["j150_rule_unnamed"]["all_unread_are_j150"]
    assert cf["j150_rule_unnamed"]["entries_left_on_disk"] == 0


def test_patched_engine_charges_a_frozen_world_one_false_positive(patched, tmp_path):
    """Migration note: a 2.2 world read by the patched engine is cited once
    for its J150 top row, which no defect list contains."""
    src, td = patched
    m = mig.frozen_world_side((8001, None, "overt", str(tmp_path)))
    assert m["gen_version"] == "2.2"
    t = mig._child(src, td, mig._job("arms", dirs=[m["dir"]]))["worlds"][0]["arms"]
    assert t["malha_rules"]["fp"] == m["arms"]["malha_rules"]["fp"] + 1
    assert t["file_as_is"] == m["arms"]["file_as_is"]


def test_cli_of_the_patched_copy_gates(patched, tmp_path):
    src, _ = patched
    r = subprocess.run([sys.executable, "-m", "malha.cli", "generate", "--seed", "8002",
                        "--out", str(tmp_path / "w")], capture_output=True, text=True,
                       check=False, env={"PYTHONPATH": str(src), "PATH": "/usr/bin:/bin",
                                         "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout)
    assert out["gate"][0] == out["gate"][1] == len(out["defects"])
    assert json.loads((tmp_path / "w" / "world.json").read_text())["gen_version"] == "3.0-draft"
    assert not (tmp_path / "w.ungated").exists()


# ---- the committed artifacts -------------------------------------------------
def test_tests_never_build_the_held_out_range():
    text = Path(__file__).read_text().replace("8101-8160", "").replace("8101_8160", "")
    assert not any(str(s) in text for s in mig.HOLDOUT_SEEDS)


def test_protocol_was_committed_before_the_report():
    def first(path):
        out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", path],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        return out[-1] if out else None
    p = first(PROTO.relative_to(ROOT).as_posix())
    r = first(ART.relative_to(ROOT).as_posix())
    if p is None or r is None:
        pytest.skip("history not available (shallow or uncommitted)")
    assert p != r
    assert subprocess.run(["git", "merge-base", "--is-ancestor", p, r], cwd=ROOT,
                          check=False).returncode == 0


def test_protocol_names_what_was_already_known():
    proto = json.loads(PROTO.read_text())
    assert proto["pass_rules"] == mig.RULES
    assert "not for generation" in proto["what_was_known_when_this_was_written"]
    assert proto["status"] == "exploratory, post hoc, not confirmatory"


def test_report_verdict_is_what_the_readings_say(art):
    v = art["protocol"]["verdict"]
    assert set(v) == set(mig.RULES)
    assert art["protocol"]["rules_passed"] == sum(v.values())
    assert art["protocol"]["sha256"] == mig._sha(PROTO.relative_to(ROOT).as_posix())
    assert art["protocol"]["hashed_files_changed_since_the_protocol"] == []
    h = art["held_out_range_8101_8160"]
    pools = [h[k] for k in ("class_draw_overt", "class_draw_subtle", "j100_alone_overt")]
    assert v["M1_same_books"] == all(
        p["worlds_byte_equal_but_for_world_json"] == p["n_worlds"]
        == p["worlds_with_the_same_gate_reading"] and not p["refused"] for p in pools)
    allp = h["all_pools"]
    assert allp["worlds"] == sum(p["worlds_compared"] for p in pools)
    assert v["M2_engine_blind_floors"] == all(
        allp["floors"][arm]["worlds_with_any_difference"] == 0
        for arm in ("file_as_is", "flag_everything"))
    m = allp["floors"]["malha_rules"]
    assert v["M3_malha_rules_never_worse"] == (m["worlds_where_patched_loss_is_higher"] == 0)
    assert v["M5_no_new_false_positive"] == (m["worlds_where_fp_differs"] == 0)
    syn = allp["j100"]["on_a_synthetic_row"]
    assert v["M4_lower_exactly_on_synthetic_rows"] == (
        syn["worlds"] > 0
        and syn["worlds_where_patched_loss_is_lower"] == syn["worlds"]
        == m["worlds_where_patched_loss_is_lower"]
        and syn["j100_defect_matched_by_malha_rules_frozen_engine"] == 0
        and syn["j100_defect_matched_by_malha_rules_patched_engine"] == syn["worlds"])
    assert h["gate_patch"]["sha256"] == {
        p: mig._sha(f"migration/gen3_draft/{p}") for p in ("src.patch", "gate.patch")}


def test_report_carries_the_readings_the_note_cites(art):
    dev = art["development_range_8001_8060"]
    old = dev["frozen_generator_worlds_read_by_the_patched_engine"]
    assert old["gen_version_of_the_worlds"] == ["2.2"]
    assert old["worlds_with_an_extra_false_positive"] == old["n_worlds"]
    assert old["malha_rules_extra_false_positives_per_world"] == [1]
    for seed in ("521", "635", "647"):
        c = art["d054_d069_seeds_design_check"]["per_seed"][seed]
        assert [j["kind"] for j in c["j100_rows_broken"]] == ["S"]
        assert c["malha_rules_patched_engine"]["tp"] == c["malha_rules_frozen_engine"]["tp"] + 1
        assert c["malha_rules_patched_engine"]["fp"] == c["malha_rules_frozen_engine"]["fp"] + 1
    e = art["episodes_j150"]
    assert e["rows"] > 0 and e["findings"] > 0
    assert not any(f.startswith("results/v22/") for f in e["files_with_a_hit"])
    assert art["arms"] == list(mig.ARMS) and art["loss_profile"] == "neutral"


def test_pinned_tests_file_is_for_the_committed_patches():
    if not PINNED.exists():
        # the file is written by a run of this suite; it cannot precede it
        pytest.skip("migration/gen3_draft/PINNED_TESTS.json not built")
    doc = json.loads(PINNED.read_text())
    assert doc["patches_sha256"] == {
        p: mig._sha(f"migration/gen3_draft/{p}") for p in ("src.patch", "gate.patch")}
    assert doc["work_tree_changed_by_the_two_runs"] is False
    bad = doc["tests_that_fail_only_on_the_patched_copy"]
    assert sum(doc["by_file"].values()) == len(bad) and bad == sorted(bad)
    assert all("::" in t for t in bad)
