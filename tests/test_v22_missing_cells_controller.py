"""Controller checks around the missing-cells guard (docs/DECISIONS.md D138):
window episodes and the statement that binds, the refusal of `run` inside a
stated closed window, the resume manifest, the journal/row audit and the
negative controls.

No test makes a model call or reads the credential. Launchers and probes are
stubs; every scenario runs in a temporary tree."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_test_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


C = _load("v22_missing_cells_controller")
M = C.load_guard("_malha_test_controller_guard")
OUT = REPO / "results/v22/missing_cells"


def _st(ts, window, resets_in_s, resolution_s, source="j"):
    return {"ts_utc": ts, "window": window, "resets_in_s": resets_in_s,
            "resolution_s": resolution_s, "source": source}


# ------------------------------------------------------------------- episodes
def test_agreeing_statements_are_one_episode_with_the_intersection():
    eps = M.window_episodes([_st("2026-01-05T00:00:00Z", "weekly", 7 * 86400, 3600),
                             _st("2026-01-05T01:00:00Z", "weekly", 7 * 86400 - 3600 + 600, 60)],
                            None)
    assert len(eps) == 1
    e = eps[0]
    assert (e["statements"], e["conflicting_statements"], e["live"]) == (2, 0, True)
    assert e["reset_earliest_utc"] == "2026-01-12T00:09:00Z"
    assert e["reset_latest_utc"] == "2026-01-12T00:11:00Z"


def test_a_statement_after_the_reset_starts_a_new_episode():
    eps = M.window_episodes([_st("2026-01-05T00:00:00Z", "5-hour", 3600, 60),
                             _st("2026-01-05T09:00:00Z", "5-hour", 7200, 60)], None)
    assert [e["statements"] for e in eps] == [1, 1]
    assert all(e["conflicting_statements"] == 0 for e in eps)


def test_a_disagreeing_statement_is_counted_and_widens_the_interval():
    eps = M.window_episodes([_st("2026-01-05T00:00:00Z", "weekly", 86400, 60),
                             _st("2026-01-05T00:10:00Z", "weekly", 3 * 86400, 60)], None)
    assert len(eps) == 1 and eps[0]["conflicting_statements"] == 1
    assert eps[0]["reset_earliest_utc"] == "2026-01-05T23:59:00Z"
    assert eps[0]["reset_latest_utc"] == "2026-01-08T00:11:00Z"


def test_a_success_after_the_last_statement_makes_the_episode_not_live():
    eps = M.window_episodes([_st("2026-01-05T00:00:00Z", "weekly", 86400, 60)],
                            "2026-01-05T00:00:01Z")
    assert eps[0]["live"] is False
    same = M.window_episodes([_st("2026-01-05T00:00:00Z", "weekly", 86400, 60)],
                             "2026-01-05T00:00:00Z")
    assert same[0]["live"] is True  # as before D138: only a later success supersedes


def test_binding_is_the_live_episode_with_the_latest_reset():
    weekly = _st("2026-01-05T00:00:00Z", "weekly", 5 * 86400, 3600)
    short = _st("2026-01-05T00:01:00Z", "5-hour", 7200, 60)
    eps = M.window_episodes([weekly, short], None)
    state = {"episodes": eps, "state": "closed_as_of_last_statement",
             "binding": max((e for e in eps if e["live"]),
                            key=lambda e: (e["reset_latest_utc"], e["last_ts_utc"]))}
    assert M.binding_statement(state)["window"] == "weekly"
    assert M.window_verdict(state, M._epoch("2026-01-05T06:00:00Z")) == "closed_per_statement"
    assert M.window_verdict(state, M._epoch("2026-01-10T02:00:00Z")) == "statement_expired"


def test_a_state_without_episodes_falls_back_to_the_last_statement():
    ls = {"reset_earliest_utc": "2026-01-06T00:00:00Z", "reset_latest_utc": "2026-01-06T02:00:00Z"}
    state = {"state": "closed_as_of_last_statement", "last_statement": ls}
    assert M.binding_statement(state) is ls
    assert M.binding_statement({"state": "no_statement", "last_statement": None}) is None


# ------------------------------------------------------ the committed evidence
def test_committed_statements_agree_and_the_binding_matches_the_plan():
    plan = json.loads((OUT / "PLAN.json").read_text())
    w = plan["provider_window_state"]
    assert sum(e["statements"] for e in w["episodes"]) == w["statements"]
    assert all(e["reset_earliest_utc"] <= e["reset_latest_utc"] for e in w["episodes"])
    nb = plan["resume_schedule"]["not_before"]
    if w["binding"]:
        assert nb["latest_utc"] == w["binding"]["reset_latest_utc"]
        assert nb["window"] == w["binding"]["window"]
    else:
        assert nb is None


def test_committed_controller_files_are_current_and_hold():
    """Rebuilds the three files and the page in memory (stub runs in temporary
    trees) and compares them with the committed ones."""
    guard = C.load_guard("_malha_test_controller_guard_current")
    man, aud, con = C.build_manifest(guard), C.build_audit(guard), C.build_controls()
    assert (OUT / C.MANIFEST_NAME).read_text() == C._dump(man)
    assert (OUT / C.AUDIT_NAME).read_text() == C._dump(aud)
    assert (OUT / C.CONTROLS_NAME).read_text() == C._dump(con)
    assert (REPO / C.DOC).read_text() == C.render_doc(man, aud, con)
    assert aud["holds"] and not aud["failures"]
    assert con["holds"] and con["provider_requests_sent"] == 0
    assert con["totals"]["positive"] >= 2  # the stubs can pass: negatives are not vacuous
    assert C.verify_resume(guard, man) == []


def test_controls_cover_each_refusal_and_never_store_the_account_id():
    con = json.loads((OUT / C.CONTROLS_NAME).read_text())
    ids = {c["id"] for c in con["controls"]}
    for needed in ("dry_run_sends_and_writes_nothing",
                   "run_inside_a_stated_closed_window_sends_nothing",
                   "a_later_short_window_statement_does_not_hide_the_weekly_one",
                   "window_probe_past_the_wait_bound_asks_nothing",
                   "a_usage_window_429_is_not_asked_about_again",
                   "audit_catches_a_row_no_launch_wrote",
                   "audit_and_manifest_catch_an_edited_row",
                   "audit_and_manifest_catch_a_removed_row",
                   "audit_and_manifest_catch_a_truncated_journal"):
        assert needed in ids
    text = (OUT / C.CONTROLS_NAME).read_text() + (REPO / C.DOC).read_text()
    assert C.ACCOUNT not in text


def test_committed_audit_matches_the_ledger_counts():
    aud = json.loads((OUT / C.AUDIT_NAME).read_text())
    plan = json.loads((OUT / "PLAN.json").read_text())
    tp = plan["transcript_provenance"]["totals"]
    assert aud["totals"]["post_hoc_agent_ok_rows"] == tp["agent_ok_rows"]
    assert aud["totals"]["post_hoc_ok_usage_rows"] == tp["vlm_ok_usage_rows"]
    assert aud["totals"]["units_holding"] == aud["totals"]["units_checked"]


def test_manifest_lists_the_pending_units_of_every_open_cell():
    man = json.loads((OUT / C.MANIFEST_NAME).read_text())
    plan = {c["id"]: c for c in json.loads((OUT / "PLAN.json").read_text())["cells"]}
    for c in man["cells"]:
        assert (c["status"] == "complete") == plan[c["id"]]["complete"]
        if c["kind"] == "agent":
            assert sum(len(s["pending"]) for s in c["shards"]) == plan[c["id"]]["missing"]
            for s in c["shards"]:
                assert (s["runner_argv"] is None) == plan[c["id"]]["complete"]
                assert s["lane_prefix_intact"] is not False


# ---------------------------------------------------------- sandbox behaviour
@pytest.fixture
def sb(tmp_path, monkeypatch):
    box = C.Sandbox(tmp_path)
    monkeypatch.setenv(box.M.KEY_ENV, "test-not-a-key")
    return box


def test_ignore_flag_asks_inside_a_stated_closed_window(sb):
    sb.state_weekly()
    sb.answers = [C.OK_ANSWER]
    obs = sb.observe(C._run(sb, now=C.T_INSIDE, ignore_window_statement=True, batch=30))
    assert (obs["exit"], obs["probes"]) == (0, 1) and obs["launches"] >= 1
    start = next(r for r in sb.M.read_rows(sb.root / sb.M.JOURNAL) if r.get("event") == "start")
    assert start["ignore_window_statement"] is True
    assert start["window_verdict"] == "closed_per_statement"


def test_an_answered_probe_supersedes_the_statement(sb):
    sb.state_weekly()
    with (sb.root / sb.M.JOURNAL).open("a") as f:
        f.write(json.dumps({"event": "window_probe", "probe_http": 200,
                            "ts_utc": "2026-01-05T12:00:00Z"}) + "\n")
    sb.answers = [C.OK_ANSWER]
    obs = sb.observe(C._run(sb, now=C.T_INSIDE, batch=30))
    assert (obs["exit"], obs["probes"]) == (0, 1)


def test_refusal_comes_before_the_pool_and_credential_checks(sb, monkeypatch):
    sb.state_weekly()
    sb.pool.rmdir()
    monkeypatch.delenv(sb.M.KEY_ENV)
    obs = sb.observe(C._run(sb, now=C.T_INSIDE))
    assert obs["exit"] == sb.M.EXIT_QUOTA and obs["files_changed"] == 0


def test_resume_after_a_quota_stop_keeps_the_manifest(sb):
    """A run that stops on a window 429 and a later run that finishes: the
    manifest taken in between is not violated by the resume."""
    sb.answers = [C.OK_ANSWER, C.OK_ANSWER]
    sb.row_for = lambda seed, k: (
        {"error": C.WEEKLY, "error_kind": "quota"} if k == 1 else
        {"prompt_tokens": 900, "completion_tokens": 100, "cost_usd": 0.10, "family": "glm-flash"})
    sb.rc_for = lambda k: sb.M.EXIT_QUOTA if k == 2 else 0
    assert sb.observe(C._run(sb, now=C.T_AFTER))["exit"] == sb.M.EXIT_QUOTA
    mid = C.build_manifest(sb.M, sb.only)
    pending_mid = sum(len(s["pending"]) for s in mid["cells"][0]["shards"])
    assert 0 < pending_mid < 30
    assert C.build_audit(sb.M, sb.only)["holds"]
    sb.row_for = lambda seed, k: {"prompt_tokens": 900, "completion_tokens": 100,
                                  "cost_usd": 0.10, "family": "glm-flash"}
    sb.rc_for = lambda k: 0
    # the refusal rows of the first run are a statement too: inside it nothing is sent
    inside = sb.observe(C._run(sb, batch=30))
    assert (inside["exit"], inside["probes"], inside["launches"]) == (sb.M.EXIT_QUOTA, 0, 0)
    assert sb.observe(C._run(sb, now="2099-01-01T00:00:00Z", batch=30))["exit"] == 0
    assert C.verify_resume(sb.M, mid, sb.only) == []
    assert C.build_audit(sb.M, sb.only)["holds"]
    assert C.build_manifest(sb.M, sb.only)["cells"][0]["status"] == "complete"


def test_manifest_flags_a_changed_lane_file(sb):
    i, n = sb.cell["shards"][0]
    lane = sb.root / sb.M.lane_file(sb.cell, i, n)
    lane.parent.mkdir(parents=True)
    lane.write_text(json.dumps({"seed": 701, "episode": 0, "ts_utc": "2026-01-01T00:00:00Z",
                                "prompt_tokens": 1, "completion_tokens": 1}) + "\n")
    old = C.build_manifest(sb.M, sb.only)
    lane.write_text(lane.read_text().replace('"prompt_tokens": 1', '"prompt_tokens": 2'))
    assert any("sealed lane file" in v for v in C.verify_resume(sb.M, old, sb.only))


def test_cli_check_reports_stale(tmp_path, monkeypatch, capsys):
    guard = C.load_guard("_malha_test_controller_guard_cli")
    assert C._emit(guard, guard.OUT_DIR / C.AUDIT_NAME, "not the file\n", check=True) is False
    assert "stale" in capsys.readouterr().out
