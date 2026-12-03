"""D172: what the false-positive audit sample can show before any verdict, the blind
adjudication sheet, the reading of a return that places nothing, and the owner's next
step. Offline; placeholder codes in temporary directories only."""
from __future__ import annotations

import importlib.util
import json
import math
import os
import sys
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


D = _load("fp_adjudication_design")
C = _load("check_v22_fp_verdicts")
P = _load("fp_protocol")
E = _load("fp_execution")
Z = 1.959963984540054


@pytest.fixture(scope="module")
def built():
    return D.files()


def test_committed_files_are_what_the_script_writes(built):
    files, rec = built
    assert rec["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel
    assert D.leaks(files) == []


def test_every_control_is_listed_and_holds(built):
    _files, rec = built
    assert len(rec["stages"]) >= 12 and all(s["ok"] for s in rec["stages"])
    assert {w["stage"] for w in rec["owner_walk"]} >= {
        "O01", "O02", "O03", "O04", "O05", "O06", "O07", "O08", "O09", "O10", "O12"}
    assert all(w["ok"] for w in rec["owner_walk"])
    assert {x["expected_check"] for x in rec["apply_attacks"]} >= {
        "A01", "A02", "A04", "A05", "K03", "K04", "K05", "K06", "K07", "K08", "K09", "K10"}
    assert all(x["detected"] for x in rec["apply_attacks"])
    assert len(rec["randomization_controls"]) >= 6
    assert all(x["detected"] for x in rec["randomization_controls"])
    assert all(x["as_expected"] for x in rec["chain_controls"])
    assert all(x["as_held"] and x["nothing_placed"] for x in rec["byte_controls"])
    assert rec["holds_a_code_or_an_item"] is False


def test_what_the_chain_cannot_see_is_recorded_as_not_seen(built):
    """A whole rewriting without the anchor passes; the record says so and does not count
    it as seen. The control with nothing altered is not seen either."""
    _files, rec = built
    by = {x["id"]: x for x in rec["chain_controls"]}
    assert by["C06"]["expected_seen"] is False and by["C06"]["seen"] is False
    assert by["C05"]["seen"] is True
    assert by["C11"]["seen"] is False


def test_a_refusal_the_entry_holds_the_import_to_is_a_refusal(built):
    _files, rec = built
    for x in rec["byte_controls"]:
        if x["held_to"] == "refuse":
            assert x["refused"] and x["refused_under"], x["id"]
    # what is only observed stays visible with what was observed
    assert any(x["held_to"] == "report" for x in rec["byte_controls"])


def test_offline_verify_and_what_it_refuses(tmp_path, monkeypatch):
    assert D.verify_offline() == []
    rec = json.loads((REPO / D.RECORD).read_text())
    rec["apply_attacks"][0]["detected"] = False
    bad = tmp_path / "rec.json"
    bad.write_text(D._dump(rec))
    monkeypatch.setattr(D, "RECORD", str(bad))
    assert any("does not hold" in e for e in D.verify_offline())
    monkeypatch.undo()
    pw = json.loads((REPO / D.POWER).read_text())
    cell = min(pw["cells"])
    pw["cells"][cell]["all"]["largest_sd_of_the_estimate"] = 0.0
    bad.write_text(D._dump(pw))
    monkeypatch.setattr(D, "POWER", str(bad))
    assert any("not what the committed sample gives" in e for e in D.verify_offline())


def test_exact_reading_agrees_with_the_textbook_variance():
    """Independent of the enumeration: the design variance of a stratified share."""
    strata = [{"size": 19, "sampled": 10}, {"size": 7, "sampled": 7},
              {"size": 12, "sampled": 4}]
    for share in (Decimal("0.2"), Decimal("0.5"), Decimal("0.85")):
        Ks = D.scenario_counts(strata, share)
        N = sum(s["size"] for s in strata)
        var = 0.0
        for s, K in zip(strata, Ks, strict=True):
            Nh, nh, p = s["size"], s["sampled"], K / s["size"]
            if nh < Nh:
                var += Nh ** 2 * (1 - nh / Nh) * (Nh / (Nh - 1)) * p * (1 - p) / nh
        got = D.exact_reading(strata, share, Z)
        assert got["sd_of_the_estimate"] == pytest.approx(math.sqrt(var) / N, abs=6e-5)
        assert abs(got["bias_of_the_estimate"]) < 1e-6
        assert 0 <= got["coverage"] <= 1


def test_a_stratum_judged_in_full_has_no_sampling_error():
    got = D.exact_reading([{"size": 7, "sampled": 7}], Decimal("0.4"), Z)
    assert got["sd_of_the_estimate"] == 0 and got["coverage"] == 1


def test_interval_is_the_variance_formula_of_d064():
    """`build_v22_fp_audit.estimate` on the same counts gives the same standard error."""
    strata = [{"size": 19, "sampled": 10}, {"size": 12, "sampled": 4}]
    ks = (3, 1)
    est, lo, hi = D.interval(strata, ks, Z)
    N = 31
    var = sum(s["size"] ** 2 * (1 - s["sampled"] / s["size"]) * (k / s["sampled"])
              * (1 - k / s["sampled"]) / (s["sampled"] - 1)
              for s, k in zip(strata, ks, strict=True))
    assert est == pytest.approx((19 * 0.3 + 12 * 0.25) / N)
    assert (hi - lo) / 2 == pytest.approx(Z * math.sqrt(var) / N)
    # the estimator itself, on made-up unit ids in a made-up cell (no issued item)
    A = _load("build_v22_fp_audit")
    yes = next(c for c, (_m, ok) in A.VERDICTS_CODEBOOK.items() if ok)
    no = next(c for c, (_m, ok) in A.VERDICTS_CODEBOOK.items() if not ok)
    sample, verdicts = {}, {}
    for h, (s, k) in enumerate(zip(strata, ks, strict=True)):
        for j in range(s["sampled"]):
            sample[f"unit{h}_{j}"] = {"stratum": f"cell|s{h}", "stratum_size": s["size"]}
            verdicts[f"unit{h}_{j}"] = yes if j < k else no
    e = A.estimate(verdicts, sample, ["cell"])["cell"]
    assert e["estimated_share_not_false_accusation"] == pytest.approx(est)
    assert e["by_verdict"][yes]["se"] / N == pytest.approx((hi - lo) / 2 / Z)


def test_kappa_reading_is_a_distribution_and_narrows_with_items():
    small, large = D.kappa_reading(20), D.kappa_reading(60)
    for s, g in zip(small, large, strict=True):
        assert g["sd_of_kappa_hat"] < s["sd_of_kappa_hat"]
        lo, hi = g["central_95_percent_of_kappa_hat"]
        assert lo < g["kappa_in_the_scenario"] < hi
        assert abs(g["mean_of_kappa_hat"] - g["kappa_in_the_scenario"]) < 0.05


def test_design_reading_is_of_the_committed_sample_and_assumes_no_verdict():
    pw = json.loads((REPO / D.POWER).read_text())
    audit = json.loads((REPO / D.AUDIT_JSON).read_text())
    assert pw["hand_audit_status_when_written"] == audit["hand_audit"]["status"] == "not_done"
    assert pw["status"] == "post_hoc" and pw["evidential_status"] == "exploratory"
    for cell, c in audit["cells"].items():
        assert pw["cells"][cell]["all"]["n_false_positives"] == c["fp"]
        assert pw["cells"][cell]["all"]["n_sampled"] == c["n_sampled"]
        assert pw["cells"][cell]["agent_originated"]["n_false_positives"] == c[
            "agent_originated"]
        assert pw["cells"][cell]["second_rater"]["n_items"] == c["n_reliability"]
    for h, c in audit["forgiven_contrasts"].items():
        moves = c["decision_changes_at_q"] is not None
        assert (pw["contrasts"][h]["reading"] == "decision_moves_inside_a_bracket") is moves
        if moves:
            t = pw["contrasts"][h]["threshold"]
            lo, hi = t["committed_grid_bracket"]
            assert hi == c["decision_changes_at_q"]
            assert lo <= t["decision_kept_up_to_q"] < t["decision_changed_from_q"] <= hi
    # the interval's undercoverage is printed, not hidden
    assert any(c["all"]["lowest_coverage"] < pw["level"] for c in pw["cells"].values())


def test_order_and_sides_are_functions_of_the_seed():
    ids = [f"item{k}" for k in range(40)]
    o1, s1 = D.adj_arrange("s" * 64, ids)
    o2, s2 = D.adj_arrange("s" * 64, list(reversed(ids)))
    o3, s3 = D.adj_arrange("t" * 64, ids)
    assert (o1, s1) == (o2, s2) and (o1, s1) != (o3, s3)
    assert sorted(o1) == sorted(ids) and set(s1.values()) == {"a", "b"}


def test_owner_next_as_committed_waits_on_the_owner():
    out = D.owner_next_here()
    assert not (REPO / E.OWNER_DECISION).exists()
    assert (out["stage"], out["waits_on"], out["exit_code"]) == ("O01", "owner", 2)
    assert D.main(["owner-next"]) == 2


def test_owner_next_refuses_an_invalid_decision_and_a_wrong_record(tmp_path):
    for d in ("v", "g", "r"):
        (tmp_path / d).mkdir()
    dirs = (tmp_path / "v", tmp_path / "g", tmp_path / "r")
    out = D.owner_next({}, ["a problem"], *dirs)
    assert (out["stage"], out["exit_code"]) == ("O02", 2)
    out = D.owner_next(None, [], *dirs, records_ok=False)
    assert (out["stage"], out["exit_code"]) == ("O00", 1)


def test_commands_refuse_a_model_a_rater_and_a_dry_run_id_in_the_repository():
    with pytest.raises(SystemExit):
        D.main(["adj-issue", "--a", "x", "--b", "y", "--adjudicator", "z"])   # no decision
    R = _load("fp_review")
    for adj in ("gpt_4", "x", P.DRY_C):
        with pytest.raises(SystemExit):
            D.adj_issue(C.VERDICTS, R.GUESS_DIR, R.RECON_DIR, "x", "y", adj,
                        "across_boundary", "2000-01-01")
    assert D.adj_audit(R.RECON_DIR, "x", "y", "z")["ok"] is False


def test_nothing_of_the_protocol_moved():
    assert D.SCRIPT not in P.INSTRUMENT_FILES
    assert P.verify()["state"] == "not_started"
    rec = json.loads((REPO / D.RECORD).read_text())
    assert rec["protocol_sha256"] == P.protocol_sha256()
    assert not any(q.name.count(".adjudication.") for q in _load("fp_review").RECON_DIR.glob("*"))


def test_packet_script_is_read_only_and_executable():
    sh = REPO / D.PACKET_SH
    assert os.access(sh, os.X_OK)
    text = sh.read_text()
    assert ">" not in text.replace("=>", "").split("set -u", 1)[1].replace('; }', "")
    for name in ("fp_protocol.py verify", "fp_machine_dry_run.py verify",
                 "fp_packet_completion.py verify", "fp_adjudication_design.py verify",
                 "fp_execution.py preflight", "fp_adjudication_design.py owner-next"):
        assert name in text


def test_makefile_targets():
    mk = (REPO / "Makefile").read_text()
    for t in ("fp-adjudication-design:", "fp-adjudication-design-check:",
              "fp-adjudication-design-verify:", "fp-owner-next:"):
        assert t in mk
