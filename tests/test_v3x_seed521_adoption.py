"""The adopt/reject/defer decision on the seed-521 draft (lane
`seed521-adoption-decision`): the rule is a function of readings, the verdict
in the artifact is what that function returns, and the counterfactuals of the
rule and of the engine swap behave as the note says.

Worlds are built here on one development seed (8001-8060, spent by D084)
only. The registered designs are read from the committed artifact.
"""
from __future__ import annotations

import importlib.util
import itertools
import json
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "results" / "v3x_seed521" / "ADOPTION.json"
PROTO = ROOT / "results" / "v3x_seed521" / "ADOPTION_PROTOCOL.json"
NOTE = ROOT / "docs" / "V3X_SEED521_ADOPTION.md"


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


ad = _load("v3x_adoption")
D = Decimal
ALL_TRUE = dict.fromkeys(ad.EVIDENCE, True)
RETRO0 = {"X1_anchor": True, "X2_committed_floor_rows_would_change": 0,
          "X3_agent_rows_fed_by_the_frozen_engine": 0}
PRE_T = dict.fromkeys(ad.PRECONDITIONS, True)
PRE_F = {k: v[0] for k, v in ad.PRECONDITIONS.items()}


@pytest.fixture(scope="module")
def art():
    if not ART.exists():
        pytest.skip("results/v3x_seed521/ADOPTION.json is not built yet")
    return json.loads(ART.read_text())


# ---- the rule, counterfactually --------------------------------------------
def test_adopt_needs_every_evidence_item_and_every_precondition():
    assert ad.decide(ALL_TRUE, RETRO0, PRE_T)["src_adoption_now"]["verdict"] == "adopt"
    for k in PRE_T:
        d = ad.decide(ALL_TRUE, RETRO0, {**PRE_T, k: False})["src_adoption_now"]
        assert d["verdict"] == "defer" and d["preconditions_unmet"] == [k]


@pytest.mark.parametrize("k", sorted(ad.EVIDENCE))
def test_one_false_reading_rejects_whatever_the_preconditions(k):
    for pre in (PRE_T, PRE_F):
        d = ad.decide({**ALL_TRUE, k: False}, RETRO0, pre)
        assert d["src_adoption_now"]["verdict"] == "reject"
        assert d["src_adoption_now"]["evidence_false"] == [k]
        assert d["design_of_record"]["verdict"] == "withdraw"


@pytest.mark.parametrize("k", sorted(ad.EVIDENCE))
def test_an_unmeasured_reading_defers_and_never_adopts(k):
    d = ad.decide({**ALL_TRUE, k: None}, RETRO0, PRE_T)
    assert d["src_adoption_now"]["verdict"] == "defer"
    assert d["src_adoption_now"]["evidence_unmeasured"] == [k]
    assert d["design_of_record"]["verdict"] == "retain_incomplete"


def test_preconditions_of_this_lane_make_adopt_unreachable():
    assert not any(PRE_F.values())
    assert ad.decide(ALL_TRUE, RETRO0, PRE_F)["src_adoption_now"]["verdict"] == "defer"
    assert ad.decide(ALL_TRUE, RETRO0, PRE_F)["design_of_record"]["verdict"] == "retain"


def test_retroactive_use_is_rejected_on_principle_and_the_evidence_ground_is_separate():
    clean = ad.decide(ALL_TRUE, RETRO0, PRE_T)["retroactive_use"]
    assert clean == {"verdict": "reject", "on_principle": "D056", "on_evidence": "none found"}
    for k in ("X2_committed_floor_rows_would_change", "X3_agent_rows_fed_by_the_frozen_engine"):
        assert ad.decide(ALL_TRUE, {**RETRO0, k: 1}, PRE_T)["retroactive_use"][
            "on_evidence"] == "reject"
    lost = ad.decide(ALL_TRUE, {**RETRO0, "X1_anchor": False,
                                "X2_committed_floor_rows_would_change": 9}, PRE_T)
    assert lost["retroactive_use"]["on_evidence"].startswith("not interpreted")
    assert lost["retroactive_use"]["verdict"] == "reject"


# ---- the engine swap on one development seed -------------------------------
def test_draft_engine_on_a_frozen_world_and_on_a_draft_world(tmp_path):
    """Old world, new engine: one more finding, from INV-J150-I355, priced as
    one false positive in every arm that reads the engine and in no other.
    New world, new engine: nothing added. Same code path on both sides."""
    from malha.eval.loss import REWORK_COST
    seed = 8003
    assert ad.SPENT["design_8001_8060"][0] <= seed <= ad.SPENT["design_8001_8060"][1]
    patched = ad.rep.patched_tree(tmp_path / "patched")
    job = [[seed, None, "overt"]]
    ff = ad._child(ROOT / "src", "build", tmp_path / "f", job, ad.ARMS)["rows"][0]
    fd = ad._child(patched, "score", tmp_path / "f", job, ad.ARMS)["rows"][0]
    dd = ad._child(patched, "build", tmp_path / "d", job, ad.ARMS)["rows"][0]
    df = ad._child(ROOT / "src", "score", tmp_path / "d", job, ad.ARMS)["rows"][0]
    assert ff["gen_version"] == "2.2" and dd["gen_version"] != "2.2"
    assert ff["signature"] == fd["signature"] and ff["world_hash"] != dd["world_hash"]
    synthetic = any(r["kind"] == "S" for r in ad._j100(tmp_path / "f" / f"seed{seed}"))
    assert not synthetic, "pick a development seed with no synthetic-row break"
    added = ad._rules_added([ff], [fd])["findings_added_by_rule"]
    assert added == {"INV-J150-I355": 1}
    for arm in ad.ARMS:
        a, b = ff["arms"][arm], fd["arms"][arm]
        if arm in ad.ENGINE_BLIND:
            assert a == b
        else:
            assert (b["tp"], b["fn"], b["fp"]) == (a["tp"], a["fn"], a["fp"] + 1)
            assert D(b["loss"]) - D(a["loss"]) == REWORK_COST
    assert ad._rules_added([df], [dd])["findings_added_by_rule"] == {}
    if not any(r["kind"] == "S" for r in ad._j100(tmp_path / "d" / f"seed{seed}")):
        assert df["arms"] == dd["arms"]
    assert dd["gate"][0] == dd["gate"][1]


def test_compare_reads_lower_exactly_on_the_synthetic_seeds():
    def row(seed, loss, fp=0):
        return {"seed": seed, "arms": {a: {"tp": 0, "fp": fp, "fn": 1, "loss": loss,
                                           "n_findings": fp} for a in ad.ARMS}}
    a = [row(1, "10.00"), row(2, "10.00")]
    b = [row(1, "10.00"), row(2, "0.00")]
    assert ad._compare(a, b, {2})["malha_rules"]["lower_exactly_where_a_synthetic_row_is_broken"]
    assert not ad._compare(a, b, {1, 2})["malha_rules"][
        "lower_exactly_where_a_synthetic_row_is_broken"]
    assert not ad._compare(a, b, set())["malha_rules"][
        "lower_exactly_where_a_synthetic_row_is_broken"]
    c = ad._compare(a, [row(1, "260.00", fp=1), row(2, "10.00")], set())["malha_rules"]
    assert c["worlds_where_fp_differs"] == 1 and c["worlds_where_draft_loss_is_higher"] == 1
    assert c["per_world_loss_change_brl_min_max"] == ["0.00", "250.00"]


# ---- the committed artifact -------------------------------------------------
def test_protocol_is_what_the_script_states():
    p = json.loads(PROTO.read_text())
    assert p["questions"] == ad.RULE and p["evidence"] == ad.EVIDENCE
    assert p["retroactive_readings"] == ad.RETRO
    assert {k: v["holds"] for k, v in p["preconditions"].items()} == PRE_F
    assert p["worlds_built"]["arms"] == ad.ARMS


def test_protocol_was_committed_before_the_artifact():
    def first(path):
        out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", path],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        return out[-1] if out else None
    p, r = first("results/v3x_seed521/ADOPTION_PROTOCOL.json"), first(
        "results/v3x_seed521/ADOPTION.json")
    if p is None or r is None:
        pytest.skip("history not available (shallow or uncommitted)")
    assert p != r
    assert subprocess.run(["git", "merge-base", "--is-ancestor", p, r], cwd=ROOT,
                          check=False).returncode == 0


def test_verdict_is_what_the_rule_returns_on_the_readings(art):
    ev, retro = ad.evidence_from(art)
    assert art["evidence"] == ev and art["retroactive_readings"] == retro
    assert art["preconditions"] == PRE_F
    assert art["decision_by_rule"] == ad.decide(ev, retro, PRE_F)
    assert art["protocol"]["sha256"] == ad._sha("results/v3x_seed521/ADOPTION_PROTOCOL.json")
    assert art["protocol"]["hashed_files_changed_since_the_protocol"] == []


def test_no_file_hashed_by_the_protocol_has_changed_since():
    p = json.loads(PROTO.read_text())
    assert [f for f, h in p["sha256"].items() if ad._sha(f) != h] == []


def test_every_seed_is_in_a_spent_range_and_the_designs_are_whole(art):
    assert art["seeds"]["seeds_built_outside_a_spent_range"] == 0
    for name, p in art["registered_pool_designs"].items():
        rows = ad.d084._design_rows(name)
        assert p["n_worlds"] == len(rows)
        assert p["seeds"] == ad.SPENT[name] == [rows[0]["seed"], rows[-1]["seed"]]
    spans = sorted(ad.SPENT.values())
    assert all(a[1] < b[0] for a, b in itertools.pairwise(spans))


def test_frozen_side_is_anchored_to_the_committed_rows(art):
    committed = ad.committed_rows()
    for p in art["registered_pool_designs"].values():
        a = p["frozen_generator_worlds"]["committed_rows_reproduced_by_the_frozen_engine"]
        for arm in ad.ARMS:
            n = sum(c["pool"] == p["committed_pool"] and c["noise"] == "clean"
                    and c["arm"] == arm for c in committed)
            assert a[arm]["committed_clean_rows"] == n == p["n_worlds"]
        assert p["frozen_generator_worlds"]["gen_version"] == ["2.2"]
        assert p["draft_generator_worlds"]["gen_version"] != ["2.2"]


def test_census_counts_are_counts_of_the_committed_file(art):
    committed = ad.committed_rows()
    for p, c in zip(art["registered_pool_designs"].values(),
                    art["committed_rows_census"].values()):
        rows = [r for r in committed if r["pool"] == p["committed_pool"]]
        assert c["committed_rows"] == len(rows)
        assert c["agent_rows"] == sum(r["arm_kind"] == "api" for r in rows)
        moving = c["scripted_arms_whose_clean_reading_moves_under_the_draft_engine"]
        assert c["agent_rows_whose_prepass_is_such_an_arm"] == sum(
            r.get("prepass") in moving for r in rows)


def test_note_and_entry_state_the_verdicts_of_the_artifact_and_type_no_reading():
    """With the artifact: its verdicts. Without it: only the verdict the rule
    gives for any readings, and PENDING for the two the build decides."""
    note = NOTE.read_text()
    if ART.exists():
        dec = {q: v["verdict"] for q, v in json.loads(ART.read_text())[
            "decision_by_rule"].items()}
    else:
        dec = {"retroactive_use": "reject", "src_adoption_now": "pending",
               "design_of_record": "pending"}
        any_readings = ad.decide(dict.fromkeys(ad.EVIDENCE), {}, PRE_F)
        assert any_readings["retroactive_use"]["verdict"] == "reject"
    for q, v in dec.items():
        m = re.search(rf"\| `{q}` \| \*\*(\w+)\*\* \|", note)
        assert m and m.group(1).lower() == v, q
    entries = (ROOT / "docs" / "DECISIONS.md").read_text()
    head = [ln for ln in entries.splitlines()
            if ln.startswith("## ") and f"`{ad.LANE}`" in ln]
    assert len(head) == 1 and "POST HOC" in head[0]
    body = entries.split(head[0], 1)[1].split("\n## ", 1)[0]
    assert "Reversal clause" in body
    for q, v in dec.items():
        assert f"`{q}`: {v}" in body, q
    # readings are cited by field, not typed: no BRL amount
    for text in (note, body):
        assert not re.search(r"\d+[.,]\d{2}\b", text)


def test_src_is_not_written_by_the_build():
    r = subprocess.run(["git", "status", "--porcelain", "--", "src", "taxonomy.json",
                        "CONTRACTS.md", "AGENTS.md"], cwd=ROOT, capture_output=True,
                       text=True, check=True)
    assert r.stdout == ""
