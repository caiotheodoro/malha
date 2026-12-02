"""The seed-521 adoption rule read with the registered runner's revenue input
(lane `seed521-adoption-postanchor`), and the merge of the wave-6 worker
branch `seed521-overlay-implementation`.

The registered designs are read from the committed artifact. One world is
built here: a seed the artifact names, in a range already spent, as a design
check (D056).
"""
from __future__ import annotations

import difflib
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "v3x_seed521"
ART = OUT_DIR / "ADOPTION_POSTANCHOR.json"
PROTO = OUT_DIR / "ADOPTION_POSTANCHOR_PROTOCOL.json"
BEFORE = OUT_DIR / "ADOPTION.json"
NOTE = ROOT / "docs" / "V3X_SEED521_ADOPTION.md"
DECISIONS = ROOT / "docs" / "DECISIONS.md"
OVERLAY_LANE = "seed521-overlay-implementation"
OVERLAY_BRANCH_FILES = ["scripts/v3x_migration_check.py", "migration/gen3_draft/gate.patch",
                        "results/v3x_seed521/migration/PROTOCOL.json",
                        "results/v3x_seed521/migration/REPORT.json",
                        "migration/gen3_draft/PINNED_TESTS.json"]


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


pa = _load("v3x_adoption_postanchor")
ad = pa.ad
D = Decimal
PRE_F = {k: v[0] for k, v in ad.PRECONDITIONS.items()}


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _entry(lane: str, n: int = 1) -> tuple[str, str]:
    """The last entry whose heading names the lane; `n` such headings exist."""
    text = DECISIONS.read_text()
    head = [ln for ln in text.splitlines() if ln.startswith("## ") and f"`{lane}`" in ln]
    assert len(head) == n, (lane, head)
    return head[-1], text.split(head[-1], 1)[1].split("\n## ", 1)[0]


@pytest.fixture(scope="module")
def art():
    if not ART.exists():
        pytest.skip("results/v3x_seed521/ADOPTION_POSTANCHOR.json is not built yet")
    return json.loads(ART.read_text())


@pytest.fixture(scope="module")
def before():
    return json.loads(BEFORE.read_text())


# ---- the one change ---------------------------------------------------------
def test_the_child_differs_from_the_lanes_in_the_revenue_input_only():
    lane, reg = pa.LANE_CHILD.splitlines(), pa.registered_child().splitlines()
    removed = [ln[1:] for ln in difflib.ndiff(lane, reg) if ln.startswith("- ")]
    added = [ln[2:] for ln in difflib.ndiff(lane, reg) if ln.startswith("+ ")]
    assert len(removed) == 1 and "receita_bruta_periodo" in removed[0]
    assert len(added) == 5
    assert sum('man["truth_fields"]["receita_bruta"]' in ln for ln in added) == 1
    # the registered child still prices with the lane's input, as a second view only
    assert sum("receita_lane" in ln for ln in added) == 3
    # and the scoring call that feeds the readings is the lane's line, untouched
    assert 's = score(defects, fs, receita, "neutral")' in pa.registered_child()
    assert pa.LANE_CHILD == ad._CHILD


def test_the_registered_runner_reads_the_field_the_child_now_reads():
    assert pa.runner_reads_the_registered_field()
    src = (ROOT / "scripts" / "run_v2_ablation.py").read_text()
    ctx = src.split("def _world_ctx", 1)[1].split("\ndef ", 1)[0]
    assert pa.RUNNER_LINE in ctx and "company.json" not in ctx


def test_the_adoption_script_and_its_protocol_are_not_edited():
    p = json.loads(ad.PROTOCOL.read_text())
    assert [f for f, h in p["sha256"].items() if _sha(f) != h] == []
    assert json.loads(PROTO.read_text())["rule"]["adoption_protocol_sha256"] == _sha(
        "results/v3x_seed521/ADOPTION_PROTOCOL.json")


# ---- helpers, on made-up rows ----------------------------------------------
def _raw(reg: str, lane: str, loss: str, loss_lane: str) -> dict:
    row = {"seed": 7, "receita": {"registered": reg, "lane": lane},
           "arms": {"file_as_is": {"tp": 0, "fp": 0, "fn": 1, "loss": loss}},
           "loss_lane": {"file_as_is": loss_lane}}
    return {"p": {q: {"rows": [json.loads(json.dumps(row))]} for q in ("FF", "FD", "DD", "DF")}}


def test_lane_view_swaps_the_loss_and_nothing_else():
    raw = _raw("100.00", "101.00", "5.00", "6.00")
    view = pa.lane_view(raw)
    assert view["p"]["FF"]["rows"][0]["arms"]["file_as_is"] == {
        "tp": 0, "fp": 0, "fn": 1, "loss": "6.00"}
    assert raw["p"]["FF"]["rows"][0]["arms"]["file_as_is"]["loss"] == "5.00"


def test_revenue_readings_count_differing_fields_and_dependent_losses():
    r = pa.revenue_readings(_raw("100.00", "101.00", "5.00", "6.00"))["p"]
    for g in r.values():
        assert g["seeds_whose_two_revenue_fields_differ"] == [7]
        assert g["worlds_where_an_arm_loss_depends_on_the_input"] == 1
        assert g["every_such_world_has_differing_fields"]
    same = pa.revenue_readings(_raw("100.00", "100.0", "5.00", "5.00"))["p"]
    for g in same.values():
        assert g["worlds_whose_two_revenue_fields_differ"] == 0
        assert g["arm_losses_that_depend_on_the_input"] == {}
    odd = pa.revenue_readings(_raw("100.00", "100.00", "5.00", "6.00"))["p"]
    assert not any(g["every_such_world_has_differing_fields"] for g in odd.values())


def test_paths_lists_leaves_that_differ():
    assert pa._paths({"a": {"b": 1, "c": [1]}, "d": 2}, {"a": {"b": 1, "c": [2]}, "e": 2}) == [
        "a.c", "d", "e"]
    assert pa._paths({"a": 1}, {"a": 1}) == []


# ---- the protocol -----------------------------------------------------------
def test_protocol_is_what_the_script_states():
    p = json.loads(PROTO.read_text())
    assert p["checks"] == pa.CHECKS and p["the_one_change"]["inputs"] == pa.INPUTS
    assert p["the_one_change"]["child_source_sha256"] == {
        "lane": hashlib.sha256(pa.LANE_CHILD.encode()).hexdigest(),
        "registered": hashlib.sha256(pa.registered_child().encode()).hexdigest()}
    assert set(p["sha256"]) == set(pa.HASHED)
    assert "observed by someone else on one seed" in p["what_was_known_when_this_was_written"]


def test_protocol_was_committed_before_the_artifact():
    def first(path):
        out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", path],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        return out[-1] if out else None
    p, r = first(PROTO.relative_to(ROOT).as_posix()), first(ART.relative_to(ROOT).as_posix())
    if p is None or r is None:
        pytest.skip("history not available (shallow or uncommitted)")
    assert p != r
    assert subprocess.run(["git", "merge-base", "--is-ancestor", p, r], cwd=ROOT,
                          check=False).returncode == 0


# ---- the committed artifact -------------------------------------------------
def test_verdict_is_what_the_unchanged_rule_returns_on_the_readings(art):
    ev, retro = ad.evidence_from(art)
    assert art["evidence"] == ev and art["retroactive_readings"] == retro
    assert art["preconditions"] == PRE_F
    assert art["decision_by_rule"] == ad.decide(ev, retro, PRE_F)
    assert art["protocol"]["sha256"] == _sha(PROTO.relative_to(ROOT).as_posix())
    assert art["protocol"]["hashed_files_changed_since_the_protocol"] == []
    assert art["protocol"]["files_hashed_by_the_adoption_protocol_that_differ_in_this_tree"] == []
    p = json.loads(PROTO.read_text())
    assert [f for f, h in p["sha256"].items() if _sha(f) != h] == []


def test_checks_are_what_the_artifact_shows(art, before):
    c, cmp_ = art["checks"], art["against_the_committed_artifact"]
    assert set(c) == set(pa.CHECKS)
    assert c["A1_anchor_holds_with_the_registered_input"] is art["retroactive_readings"][
        "X1_anchor"]
    lane = cmp_["lane_input_view_of_this_build"]
    assert c["A2_the_input_is_the_only_difference"] is (
        lane["paths_that_differ_from_the_committed_artifact"] == [])
    assert c["A3_design_readings_unchanged"] is (art["evidence"] == before["evidence"])
    assert c["A4_loss_moves_only_where_the_fields_differ"] is all(
        g["every_such_world_has_differing_fields"]
        for p in art["revenue_input"]["by_design"].values() for g in p.values())
    assert art["protocol"]["checks_passed"] == sum(v is True for v in c.values())
    assert cmp_["sha256"] == _sha("results/v3x_seed521/ADOPTION.json")
    reg = cmp_["registered_input_against_committed"]
    assert reg["decision_by_rule"] == {"committed": before["decision_by_rule"],
                                       "here": art["decision_by_rule"]}
    assert reg["verdicts_changed"] == sorted(
        q for q, v in art["decision_by_rule"].items()
        if v["verdict"] != before["decision_by_rule"][q]["verdict"])
    if c["A2_the_input_is_the_only_difference"]:
        assert lane["decision_by_rule"] == before["decision_by_rule"]
        assert lane["retroactive_readings"] == before["retroactive_readings"]


def test_anchor_table_counts_the_committed_file(art):
    committed = ad.committed_rows()
    for p in art["registered_pool_designs"].values():
        a = p["frozen_generator_worlds"]["committed_rows_reproduced_by_the_frozen_engine"]
        for arm in ad.ARMS:
            n = sum(c["pool"] == p["committed_pool"] and c["noise"] == "clean"
                    and c["arm"] == arm for c in committed)
            assert a[arm]["committed_clean_rows"] == n == p["n_worlds"]
            assert a[arm]["reproduced"] <= n
        assert p["frozen_generator_worlds"]["gen_version"] == ["2.2"]
    assert art["seeds"]["seeds_built_outside_a_spent_range"] == 0


def test_no_verdict_moved_and_adoption_is_still_not_reachable(art):
    """What this lane reports. If a rebuild moves a verdict this test fails and
    the entry has to be rewritten by a new dated entry, not this assertion."""
    dec = art["decision_by_rule"]
    assert not any(PRE_F.values())
    assert dec["src_adoption_now"]["verdict"] != "adopt"
    assert dec["src_adoption_now"]["preconditions_unmet"] == sorted(PRE_F)
    assert dec["retroactive_use"]["verdict"] == "reject"
    assert art["against_the_committed_artifact"]["registered_input_against_committed"][
        "verdicts_changed"] == []
    assert art["migration_files_in_this_tree"]["counted_by_the_rule"] is False


def test_one_world_the_artifact_names_is_priced_by_both_inputs(art, tmp_path):
    """A frozen-generator world whose loss depends on the input: the registered
    input gives the committed rows, the lane's input does not."""
    name = "confirmatory_601_660"
    dep = art["revenue_input"]["by_design"][name]["frozen_generator_worlds"][
        "arm_losses_that_depend_on_the_input"]
    if not dep:
        pytest.skip("the artifact names no frozen world whose loss depends on the input")
    seed = int(next(iter(dep)))
    lo, hi = ad.SPENT[name]
    assert lo <= seed <= hi
    design = {r["seed"]: r for r in ad.d084._design_rows(name)}[seed]
    job = [[seed, design["defect_classes"], ad.POOLS[name][1]]]
    ad._CHILD = pa.registered_child()
    try:
        row = ad._child(ROOT / "src", "build", tmp_path / "f", job, ad.ARMS)["rows"][0]
    finally:
        ad._CHILD = pa.LANE_CHILD
    assert D(row["receita"]["registered"]) != D(row["receita"]["lane"])
    man = json.loads((tmp_path / "f" / f"seed{seed}" / "world.json").read_text())
    assert row["receita"]["registered"] == man["truth_fields"]["receita_bruta"]
    committed = {c["arm"]: c for c in ad.committed_rows()
                 if c["pool"] == ad.POOLS[name][0] and c["noise"] == "clean"
                 and c["seed"] == seed and c["arm"] in ad.ARMS}
    assert set(committed) == set(ad.ARMS)
    for arm, c in committed.items():
        assert c["world_signature"] == row["signature"]
        assert c["neutral_loss"] == row["arms"][arm]["loss"], arm
        moved = arm in dep[str(seed)]
        assert (row["loss_lane"][arm] != c["neutral_loss"]) is moved, arm
        if moved:
            assert dep[str(seed)][arm]["frozen_engine"] == {
                "registered_input": row["arms"][arm]["loss"],
                "lane_input": row["loss_lane"][arm]}


# ---- prose ------------------------------------------------------------------
def test_note_and_entry_state_the_artifact_and_type_no_reading(art):
    head, body = _entry(pa.LANE)
    assert "POST HOC" in head and "Reversal clause" in body
    for q, v in art["decision_by_rule"].items():
        assert f"`{q}`: {v['verdict']}" in body, q
    for k, v in art["checks"].items():
        assert f"`{k.split('_', 1)[0]}`: {'holds' if v else 'does not hold'}" in body, k
    note = NOTE.read_text()
    assert "ADOPTION_POSTANCHOR.json" in note and f"`{pa.LANE}`" in note
    sect = note.split("## 9.", 1)[1]
    for text in (sect, body):
        assert not re.search(r"\d+[.,]\d{2}\b", text)       # no BRL amount
        assert not re.search(r"\b\d+\s*(?:/|of|out of)\s*\d+\b", text)   # no typed count
    assert "confirmatory" not in body.lower() or "not confirmatory" in body.lower() \
        or "confirmatory design" in body.lower()


# ---- the merged worker branch ----------------------------------------------
def test_overlay_entry_is_renumbered_and_its_hashed_files_are_the_branchs():
    head, body = _entry(OVERLAY_LANE, n=2)       # D099 is the same lane, wave 5
    assert "POST HOC" in head and not head.startswith("## D110 ")
    assert "Merge note" in body and '"D110" means this entry' in body
    assert "Reversal clause" in body
    for rel in OVERLAY_BRANCH_FILES:
        assert "D110" in (ROOT / rel).read_text(), rel
    # the merged entry shares its number with no other heading, and D110 is one entry
    nums = re.findall(r"^## (D\d+)\b", DECISIONS.read_text(), flags=re.MULTILINE)
    assert nums.count(head.split()[1]) == 1 and nums.count("D110") == 1
    mig = json.loads((OUT_DIR / "migration" / "PROTOCOL.json").read_text())
    assert [f for f, h in mig["sha256"].items() if _sha(f) != h] == []
    rep = json.loads((OUT_DIR / "migration" / "REPORT.json").read_text())
    assert rep["protocol"]["sha256"] == _sha("results/v3x_seed521/migration/PROTOCOL.json")
    assert rep["protocol"]["hashed_files_changed_since_the_protocol"] == []
    pinned = json.loads((ROOT / "migration" / "gen3_draft" / "PINNED_TESTS.json").read_text())
    for rel, h in pinned["patches_sha256"].items():
        assert _sha(rel if "/" in rel else f"migration/gen3_draft/{rel}") == h, rel


def test_overlay_files_equal_the_blobs_of_the_merged_branch():
    def git(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, check=False)
    rel0 = OVERLAY_BRANCH_FILES[0]
    merges = [ln.split() for ln in git("log", "--merges", "--first-parent",
                                       "--format=%H %P").stdout.decode().splitlines()]
    branch = [m[2] for m in merges if len(m) == 3
              and git("cat-file", "-e", f"{m[1]}:{rel0}").returncode != 0
              and git("cat-file", "-e", f"{m[2]}:{rel0}").returncode == 0]
    if not branch:
        pytest.skip("history not available (shallow, or the merge was flattened)")
    for rel in OVERLAY_BRANCH_FILES:
        assert git("show", f"{branch[-1]}:{rel}").stdout == (ROOT / rel).read_bytes(), rel


def test_j150_count_of_the_migration_report_is_still_the_count_of_the_tree():
    mc = _load("v3x_migration_check")
    rep = json.loads((OUT_DIR / "migration" / "REPORT.json").read_text())
    assert mc.episodes_j150() == rep["episodes_j150"]


def test_frozen_paths_are_not_written():
    r = subprocess.run(["git", "status", "--porcelain", "--", "src", "taxonomy.json",
                        "CONTRACTS.md", "AGENTS.md", "PRE-REGISTRATION.md",
                        "PRE-REGISTRATION-V2.md", "PRE-REGISTRATION-V3.md"], cwd=ROOT,
                       capture_output=True, text=True, check=True)
    assert r.stdout == ""
