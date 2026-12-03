"""Lane seed521-remediation-negative-result-deepening (D198): the committed
report, its rule and its rendering agree, the transform touches what it says
and nothing else, and the negative result is kept. Seconds; no world is built
and the registered analysis is not rerun here (`make
seed521-blast-radius-build-check` does that)."""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v3x_seed521_blast_radius as br

DOC = json.loads(br.REPORT.read_text())
PAYLOAD = DOC["payload"]


def _row(family: str, seed: int = 635, j100: bool = True) -> dict:
    row = {"seed": seed, "arm": "malha_rules", "findings": [], "receita_bruta": "1000.00",
           "defects": [{"defect_class": br.J100 if j100 else "unbalanced_entry",
                        "anchors": [{"file": "ecd.txt", "record": "J100", "key": "1"}],
                        "params": {"cod_agl": "1", "vl_doc": "10.00"}}]}
    if family == "agent":
        row.update(arm="agent_v2_fixed+glm-flash", arm_kind="api", model="m")
    if family == "engine_blind":
        row["arm"] = "file_as_is"
    return row


def test_check_is_clean():
    assert br.check() == []


def test_the_verdict_is_what_the_rule_returns_and_the_negative_result_is_kept():
    readings = {sc: DOC["registered_analysis"][sc]["readings"]
                for sc in br.SCENARIOS if sc != "S0_committed"}
    assert br.decide(DOC["conditions"], readings) == DOC["verdict"]
    assert DOC["verdict"]["row_transform"] == "not_a_retroactive_fix"
    assert DOC["verdict"]["negative_result_stands"]
    assert not DOC["conditions"]["T5_not_a_reading_amended_after_the_failure"]


def test_the_rule_cannot_return_a_fix_while_a_condition_fails():
    cond = dict.fromkeys(DOC["conditions"], True)
    r = {"S": dict.fromkeys(br.READINGS, True)}
    assert br.decide(cond, r)["row_transform"] == "honest_retroactive_row_transform"
    for k in cond:
        assert br.decide({**cond, k: False}, r)["row_transform"] == "not_a_retroactive_fix"
    assert br.decide(cond, {"S": {**r["S"], "R3_registered_numbers_unchanged": False}})[
        "registered_readings"]["S"] == "decisions_hold_numbers_move"
    assert br.decide(cond, {"S": {**r["S"], "R2_registered_decisions_unchanged": False}})[
        "registered_readings"]["S"] == "a_registered_decision_moves"


def test_the_anchor_holds_and_s0_moves_nothing():
    s0 = DOC["registered_analysis"]["S0_committed"]
    assert s0["hypotheses_equal_the_committed_record"]
    assert s0["rows_moved_in_the_merged_file"] == 0 and all(s0["readings"].values())
    committed = json.loads((ROOT / br.REGISTERED).read_text())["hypotheses"]
    for h, e in s0["hypotheses"].items():
        assert e["verdict"] == committed[h]["verdict"]
        assert e["numbers"]["point"] == committed[h]["primary"]["point"]


def test_the_transform_touches_only_what_the_scenario_says():
    for fam, sc, touched in [
            ("engine_reading", "S0_committed", False),
            ("engine_reading", "S1_scripted_rows_only", True),
            ("engine_reading", "S2_first_order", True),
            ("agent", "S1_scripted_rows_only", False),
            ("agent", "S2_first_order", True),
            ("engine_blind", "S2_first_order", False)]:
        row = _row(fam)
        before = copy.deepcopy(row)
        t = br.transform(row, PAYLOAD, sc)
        assert row == before, "the committed row is never edited"
        assert (t is not row) == touched, (fam, sc)
        if touched:
            assert t["findings"] == [PAYLOAD["635"]]
            assert {k: v for k, v in t.items() if k != "findings"} == \
                {k: v for k, v in row.items() if k != "findings"}
    assert br.transform(_row("engine_reading", seed=601), PAYLOAD, "S2_first_order")["findings"] == []
    assert br.transform(_row("engine_reading", j100=False), PAYLOAD, "S2_first_order")["findings"] == []
    assert br.transform({**_row("engine_reading"), "error": "x"}, PAYLOAD,
                        "S2_first_order")["findings"] == []


def test_the_payload_is_one_j100_finding_on_the_broken_row():
    for seed, w in DOC["moved_worlds"].items():
        p = PAYLOAD[seed]
        assert w["payload_is_one_finding_and_the_same_for_every_arm"]
        assert p["defect_class"] == br.J100
        assert [(c["record"], c["key"]) for c in p["citations"]] == [("J100", w["cod_agl"])]
        assert br.rem.RULE_AGG in p["detail"]


def test_every_committed_row_named_is_there_and_no_blind_row_is_touched():
    cen = DOC["committed_rows"]
    assert cen["rows_on_a_moved_world"] == len(cen["rows"])
    assert cen["rows_the_transform_touches"] == sum(r["touched"] for r in cen["rows"])
    for r in cen["rows"]:
        assert r["touched"] == (r["family"] != "engine_blind"), r
        if not r["touched"]:
            assert r["counts_before"] == r["counts_after"]
            assert all(br.D(v) == 0 for v in r["loss_delta"].values())
        else:
            assert r["counts_after"][0] == r["counts_before"][0] + 1     # one defect recovered
            assert r["counts_after"][1] == r["counts_before"][1]         # no accusation added
    assert DOC["agrees_with_the_census_of_d182"]["holds"]


def test_an_agent_row_is_bracketed_not_transformed():
    """T4 fails wherever it was measured: the agent would read another prompt."""
    assert not DOC["conditions"]["T4_the_agent_reads_the_same_instruction"]
    for w in DOC["moved_worlds"].values():
        for e in w["envs"].values():
            assert not e["instruction_is_byte_equal"]
            assert e["instruction_lines_added"] and not e["baseline_removed"]
    src = (ROOT / "src/malha/env/env.py").read_text()
    assert "baseline=bl" in src and "self.baseline_findings = baseline" in src


def test_the_books_are_written_without_the_scan_noise():
    """The transform is applied to rows of every scan noise on the ground that
    the engine reads books the noise does not reach."""
    src = (ROOT / "src/malha/forge/generator.py").read_text()
    body = src[src.index("def emit("):src.index("scan_meta = render_scan_layer(")]
    for name in ("ecd", "efd", "postings"):
        line = next(ln for ln in body.splitlines() if f'paths["{name}"].write_text' in ln)
        assert "scan_noise" not in line and "ocr" not in line, line


def test_nothing_is_adopted_and_no_committed_record_was_rewritten():
    changed = DOC["protocol"]["hashed_files_changed_since_the_protocol"]
    assert not [p for p in changed if p != "scripts/v3x_seed521_blast_radius.py"]
    assert br.rem.RULE_AGG not in (ROOT / "src/malha/engine/invariants.py").read_text()
    proto = json.loads(br.PROTOCOL.read_text())["sha256"]
    for rel in (br.MERGED, br.REGISTERED, br.D182_REPORT):
        assert br._sha(rel) == proto[rel], rel


def test_world_changing_candidates_carry_agent_episodes_that_cannot_be_replayed():
    wc = DOC["world_changing_candidates"]
    for k in ("K0_frozen", "C1a_agg_rule_in_the_oracle_only", "C1b_agg_rule_in_the_engine"):
        assert wc[k]["agent_episodes_that_would_be_new_provider_runs"] == 0
    d182 = json.loads((ROOT / br.D182_REPORT).read_text())["candidates"]
    for k, x in wc.items():
        n = sum(x["registered_worlds_changed"].values())
        assert n == d182[k]["worlds_changed_in_the_registered_designs"]
        assert (x["agent_episodes_that_would_be_new_provider_runs"] > 0) == (n > 0)
