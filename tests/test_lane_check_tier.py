"""The check targets added since the wave-12 head: where each runs, and that it can run there (D202)."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


lt = _load("scripts/lane_check_tier.py", "_test_lane_check_tier")
ci = _load("scripts/ci_validate.py", "_test_lane_check_tier_ci_validate")
rb = _load("results/ci/closure_runbook.py", "_test_lane_check_tier_runbook")


def test_the_table_holds_on_this_tree():
    assert lt.check_problems() == []


@pytest.mark.parametrize("name", [c[0] for c in lt.CONTROLS])
def test_negative_control(name, tmp_path):
    fn = next(f for n, _, f in lt.CONTROLS if n == name)
    assert fn(tmp_path), name


def test_every_target_added_since_the_base_has_one_row_and_the_five_lanes_are_all_there():
    at_base = set(json.loads((ROOT / lt.BASE_TARGETS).read_text())["targets"])
    now = set(lt.SG.make_targets(ROOT))
    rows = [r["target"] for r in lt.TABLE]
    assert sorted(rows) == sorted(now - at_base - set(lt.OWN_TARGETS)) and len(set(rows)) == len(rows)
    assert set(lt.OWN_TARGETS) <= now
    # the lanes the wave-13 verifier names (not blocking 7) each have a check in an
    # aggregate lane: a tier, an existing gate or the suite. D192's store check is
    # suite-covered because its entry-program bytes changed after the historical
    # closed-wave experiments; the expensive rehearsal recomputation is its covered
    # strong check rather than a hidden unaggregated row.
    aggregate = (lt.RECEIPT, lt.CLOSED, lt.EXISTING, lt.SUITE)
    for d in ("D192", "D193", "D196", "D197", "D199"):
        assert any(r["decision"] == d and r["placement"] in aggregate for r in lt.TABLE), d
    assert any(r["decision"] == "D192" and r["target"] == "final-head-local-check"
               and r["placement"] == lt.SUITE for r in lt.TABLE)
    from_git = lt.base_targets_from_git()
    if from_git is not None:        # a shallow clone has no base commit to read
        assert set(from_git) == at_base


def test_the_tiers_are_wired_where_the_document_says_and_in_that_order():
    assert lt.STEP in ci.TIERS["extended"] and lt.STEP in ci.TIERS["full"]
    assert lt.STEP not in ci.TIERS["validate"] and lt.STEP not in ci.TIERS["repro"]
    gates = [list(c) for c in rb.VERIFY]
    assert lt.GATE in gates
    for later in lt.SUITE_GATES:
        assert gates.index(lt.GATE) < gates.index(later)
    assert gates[-1] == ["make", "slot-tier"]
    ran = []
    assert rb.verify(ROOT, "w0", runner=lambda cmd, repo: ran.append(cmd) or 0, out=lambda s: None) == rb.OK
    assert lt.GATE in ran
    said = []
    assert rb.verify(ROOT, "w0", runner=lambda cmd, repo: 2 if cmd == lt.GATE else 0, out=said.append) == rb.REFUSED
    assert any("lane-check-tier-closed" in s and "FAILED" in s for s in said)
    validate = next(ln for ln in (ROOT / "Makefile").read_text().splitlines() if ln.startswith("validate:"))
    assert "lane-check-tier" not in validate


def test_no_member_of_the_receipt_tier_opened_the_directory_a_receipt_does_not_hash():
    probed = {p["target"]: p for p in json.loads((ROOT / lt.PROBE).read_text())["targets"]}
    for r in lt.members(lt.RECEIPT):
        p = probed[r["target"]]
        assert p["opened_under_results_ci"] == [] and p["exit_code"] == r["expect_exit"], r["target"]
    # and the split is not vacuous: the closed-head tier is where the readers are
    assert all(probed[r["target"]]["opens_results_ci"] for r in lt.members(lt.CLOSED))


def test_the_experiment_is_of_a_closed_wave_and_the_stale_check_is_the_one_that_flips():
    exps = lt.experiments()
    assert exps
    for e in exps:
        assert e["same_contents_outside_results_ci"] and e["closed_head_descends_from_receipt_commit"]
        assert all(p["kind"] != "outside" for p in e["paths_changed_between"])
    current, superseded = lt.experiment_verdicts()
    seen = {t: v for t, rows in current.items() for v, _ in rows}
    for r in lt.members(lt.CLOSED):
        assert seen[r["target"]] == "holds_at_both", r["target"]
    # the wave-13 verifier's not blocking 1 remains visible, but as evidence of the
    # pre-D205 program bytes: it neither bars nor promotes the repaired program forever
    old = [v for v, _ in superseded.get("revenue-field-deepening-check", [])]
    assert "flips_to_fail" in old


def test_a_run_executes_the_recipes_as_the_makefile_has_them_and_reads_the_exit_codes():
    targets = lt.SG.make_targets(ROOT)
    for tier in lt.TIERS:
        ran, said = [], []
        expect = {tuple(c): r["expect_exit"] for r in lt.members(lt.TIERS[tier])
                  for c in lt.recipe(r["target"], targets)[0]}
        rc = lt.run(tier, ROOT, runner=lambda cmd, root, ran=ran, expect=expect: ran.append(tuple(cmd)) or expect[tuple(cmd)],
                    out=said.append, problems=[])
        assert rc == lt.OK and ran == list(expect)
        # every member exiting 0: a gate shut by design that opens is a failure of its tier
        rc = lt.run(tier, ROOT, runner=lambda cmd, root: 0, out=said.append, problems=[])
        assert rc == (lt.FAILED if any(v for v in expect.values()) else lt.OK)
        # a table that does not hold: nothing is run
        ran.clear()
        assert lt.run(tier, ROOT, runner=lambda cmd, root, ran=ran: ran.append(cmd) or 0, out=said.append,
                      problems=["x"]) == lt.REFUSED and not ran


def test_a_row_moved_into_the_wrong_tier_is_refused_on_this_tree():
    def moved(target, placement):
        return [dict(r, placement=placement) if r["target"] == target else r for r in lt.TABLE]

    closed = lt.members(lt.CLOSED)[0]["target"]
    bad = lt.check_problems(ROOT, moved(closed, lt.RECEIPT), wiring=False)
    assert any(closed in b and "a receipt does not hash that directory" in b for b in bad)
    stale = "revenue-field-deepening-check"
    if next(r for r in lt.TABLE if r["target"] == stale)["placement"] == lt.WORKER:
        for place in (lt.RECEIPT, lt.CLOSED):
            assert any(stale in b for b in lt.check_problems(ROOT, moved(stale, place), wiring=False)), place
    builder = next(r["target"] for r in lt.TABLE if r["role"] == lt.BUILDER)
    assert any("is not run by a tier" in b for b in lt.check_problems(ROOT, moved(builder, lt.RECEIPT), wiring=False))
    assert any("has no row" in b for b in lt.check_problems(ROOT, lt.TABLE[1:], wiring=False))


def test_the_coverage_artifact_distinguishes_worker_checks_from_builders_and_tools():
    committed = json.loads((ROOT / lt.COVERAGE).read_text())
    assert committed == lt.coverage()
    worker = committed["worker_only"]
    rows = [r for r in lt.TABLE if r["placement"] == lt.WORKER]
    assert worker["total"] == len(rows)
    assert worker["checks"] + worker["non_checks"] == worker["total"]
    assert worker["by_role"]["builder"] + worker["by_role"]["tool"] == worker["non_checks"]
    assert len(worker["check_rows"]) == worker["checks"]
    assert all(r["kind"] for r in worker["check_rows"])
    # byte-for-byte rehearsal checks are not merely covered by their read-only verifies:
    # they are cheap enough to run as themselves in the receipt tier, so they do
    assert {"fp-adjudication-guard-check", "fp-adjudication-human-package-check"} <= {
        r["target"] for r in lt.members(lt.RECEIPT)}
    # wave-23 target repair: the slot-transition, all-pinned run-attempts and revenue-cascade
    # checks are run by the suite in the D167 tier, so they are aggregated there rather than
    # left waiting for a closed-wave experiment. The checks left worker-only are the
    # minutes-long recomputations covered by read-only members and the one closing-layer
    # rehearsal check still awaiting a lawful current-byte closed-wave experiment.
    assert {"w13-adversarial-audit-check",
            "w14-adversarial-audit-check", "w15-adversarial-audit-check",
            "revenue-field-deepening-check"} <= {r["target"] for r in lt.members(lt.CLOSED)}
    assert "fp-adjudication-execution-automation-check" in {r["target"] for r in lt.members(lt.RECEIPT)}
    assert {"slot-transition-check", "run-attempts-check", "revenue-field-cascade-check"} <= {
        r["target"] for r in lt.TABLE if r["placement"] == lt.SUITE}
    # wave-24 transport cascade repair: the repaired program bytes are controlled by the
    # committed-tree suite test in the D167 tier. The old closed-wave experiment rows remain
    # visible as rows about superseded bytes, not as current-byte evidence.
    transport = {"final-head-transport-check", "final-head-transport-scope-check"}
    assert transport <= {r["target"] for r in lt.TABLE if r["placement"] == lt.SUITE}
    assert not transport & {r["target"] for r in lt.members(lt.CLOSED)}
    # wave-25 export-control repair: the committed-store check is suite-covered, while
    # the expensive byte-for-byte rehearsal remains runnable as a covered strong check.
    # The superseded closed-wave experiment rows stay visible but are not current-byte evidence.
    assert "final-head-local-check" in {r["target"] for r in lt.TABLE if r["placement"] == lt.SUITE}
    assert "final-head-local-check" not in {r["target"] for r in lt.members(lt.CLOSED)}
    rehearsal = next(r for r in worker["check_rows"] if r["target"] == "final-head-export-rehearsal-check")
    assert rehearsal["kind"] == lt.COVERED_STRONG_CHECK and rehearsal["covered_by"] == "final-head-local-check"
    assert {r["target"] for r in worker["check_rows"]} == {
        "final-head-export-rehearsal-check", "slot-handover-rehearsal-check",
        "seed521-blast-radius-build-check", "seed521-owner-readiness-build-check",
        "fp-adjudication-owner-cascade-check", "fp-adjudication-blind-workflow-check",
        "fp-adjudication-humanpacket-ops-check", "hosted-validation-w25-trigger-red-evidence-check",
        "hosted-validation-w25-exactfinalhead-green-evidence-check"}
    assert {r["target"] for r in worker["check_rows"] if r["kind"] == lt.COVERED_STRONG_CHECK} == {
        "final-head-export-rehearsal-check",
        "seed521-blast-radius-build-check", "seed521-owner-readiness-build-check",
        "fp-adjudication-owner-cascade-check", "fp-adjudication-blind-workflow-check",
        "fp-adjudication-humanpacket-ops-check"}
    blocked = [r for r in worker["check_rows"] if r["kind"] == lt.RECEIPT_BLOCKED_BY_RESULTS_CI]
    assert [r["target"] for r in blocked] == [
        "hosted-validation-w25-trigger-red-evidence-check",
        "hosted-validation-w25-exactfinalhead-green-evidence-check"]
    assert all(r["wanted"] == lt.RECEIPT for r in blocked)
    awaiting = [r for r in worker["check_rows"] if r["kind"] == lt.AWAITING_CLOSED_EXPERIMENT]
    assert [r["target"] for r in awaiting] == ["slot-handover-rehearsal-check"]
    assert all(r["wanted"] == lt.CLOSED for r in awaiting)


def test_the_document_and_the_makefile_name_what_the_script_holds():
    doc = (ROOT / lt.DOC).read_text()
    assert doc == lt.render()
    for r in lt.TABLE:
        assert f"| `{r['target']}` |" in doc
    mk = (ROOT / "Makefile").read_text()
    for t in lt.OWN_TARGETS:
        assert re.search(rf"^{t}:", mk, re.MULTILINE), t
    assert not re.search(r"lane_check_tier\.py.*\|\| true", mk)
    assert lt.DECISION in (ROOT / "docs/DECISIONS.md").read_text()
