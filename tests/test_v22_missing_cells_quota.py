"""Quota-window detection, 429 journalling, the bounded wait, the resume
schedule and the transcript provenance of the missing-cells guard
(docs/DECISIONS.md D128).

No test makes a model call or reads the credential: the launcher is a stub
that appends rows the way the real runner does, the probe is a function given
to the command, and the clock and the sleep are injected. Every test runs in a
temporary tree."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


M = _load("v22_missing_cells")
SUBTLE = next(c for c in M.CELLS
              if c["id"].endswith("v22_subtle/noisy_scan/agent_v2_fixed+glm-flash"))
FRONTIER = next(c for c in M.CELLS if c["id"].endswith("agent_v2_ledger+deepseek"))
VLM = next(c for c in M.CELLS if c["kind"] == "vlm")
ACCOUNT = "acct-ACCOUNTID77"
WEEKLY = (f"HTTP 429: OpenCode Go usage limit reached (weekly, resets in 4d 19h). "
          f"Turn on Extra Usage at https://x/console/{ACCOUNT}/go.")
OVERLOADED = ('HTTP 429: {"error":{"type":"server_error","message":"The inference service '
              f'is overloaded. Please try again later. {ACCOUNT}"}}}}')
BARE = "HTTP 429"
OK = {"prompt_tokens": 900, "completion_tokens": 100, "cost_usd": 0.10, "family": "glm-flash"}
KEY = "test-not-a-key"
ANSWERS = {"http": 200, "kind": "ok", "reset_hint": None, "attempts": 1, "rate_headers": {}}
CLOSED = {"http": 429, "kind": "usage_window", "reset_hint": M.parse_reset_hint(WEEKLY),
          "attempts": 1, "rate_headers": {"retry-after": "415805"}}


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPO", tmp_path)
    monkeypatch.setenv(M.KEY_ENV, KEY)
    ref = tmp_path / M.REFERENCE_SHARDS[SUBTLE["reference"]]
    ref.mkdir(parents=True)
    (ref / "shard-00-of-01.jsonl").write_text("".join(
        json.dumps({"seed": 601 + i, "episode": 0, "prompt_tokens": 900, "completion_tokens": 100,
                    "cost_usd": 0.10, "model": "prov/m", "api_base_url": "http://x"}) + "\n"
        for i in range(3)))
    (tmp_path / "results/v22/pool/subtle/noisy_scan/seed701").mkdir(parents=True)
    return tmp_path


def _args(**kw):
    base = {"cells": SUBTLE["id"], "max_usd": 10, "max_tokens": None, "batch": 4, "workers": 1,
            "dry_run": False, "no_probe": False, "retry_nonprovider": False,
            "overload_rechecks": 2}
    return argparse.Namespace(**{**base, **kw})


def _stub(rows_for, rc_for=lambda n: 0):
    """Appends one row per pending job of the batch to --out, in seed order,
    skipping successful units, as the runner does."""
    calls = []

    def launch(argv):
        out = M.REPO / argv[argv.index("--out") + 1]
        i, n = (int(x) for x in argv[argv.index("--shard") + 1].split("/"))
        batch = int(argv[argv.index("--max-jobs") + 1])
        done = {r["seed"] for r in M.read_rows(out) if not M.is_error(r)}
        todo = [s for s in M.shard_seeds(list(range(701, 731)), i, n) if s not in done][:batch]
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a") as f:
            for s in todo:
                f.write(json.dumps({"seed": s, "episode": 0, "ts_utc": "2026-01-01T00:00:00Z",
                                    **rows_for(s, len(calls))}) + "\n")
        calls.append(argv)
        return rc_for(len(calls))
    return launch, calls


def _probes(*answers):
    """A probe function that gives the listed answers in order, then fails."""
    asked, left = [], list(answers)

    def fn(model, url):
        asked.append((model, url))
        return left.pop(0)
    return fn, asked


def _journal(tree) -> list[dict]:
    return M.read_rows(tree / M.JOURNAL)


def _clean(tree, *texts) -> None:
    for f in tree.rglob("*"):
        if f.is_file() and M.JOURNAL.name in f.name:
            assert ACCOUNT not in f.read_text() and KEY not in f.read_text()
    for t in texts:
        assert ACCOUNT not in t and KEY not in t


# ------------------------------------------------------------- 429 journalling
def test_refusal_fields_keep_the_class_and_the_statement_and_drop_the_message():
    assert M.refusal_fields(WEEKLY) == {"class": "usage_window", "window": "weekly",
                                        "resets_in": "4d 19h", "resets_in_s": 414000,
                                        "resolution_s": 3600}
    assert M.refusal_fields(OVERLOADED) == {"class": "overloaded"}
    assert M.refusal_fields(BARE) == {"class": "rate_limited"}
    assert M.refusal_fields("HTTP 429: usage limit reached") == {"class": "usage_window"}
    assert M.refusal_fields("timeout") == {"class": "not_429"}
    assert M.refusal_fields(None) == {"class": "not_429"}


def test_batch_row_names_every_refused_unit_and_no_other_row(tree, capsys):
    def rows(s, k):
        if s == 703:
            return {"error": WEEKLY, "error_kind": "quota"}
        if s == 705:
            return {"error": "ValueError: bad json", "error_kind": "parse"}
        return OK
    launch, calls = _stub(rows, rc_for=lambda n: M.EXIT_QUOTA)
    fn, asked = _probes(ANSWERS)
    assert M.cmd_run(_args(), launch, fn) == M.EXIT_QUOTA
    batch = next(r for r in _journal(tree) if "batch" in r)
    assert batch["new_refusals"] == [{
        "seed": 703, "episode": 0, "row_ts_utc": "2026-01-01T00:00:00Z", "error_kind": "quota",
        "class": "usage_window", "window": "weekly", "resets_in": "4d 19h",
        "resets_in_s": 414000, "resolution_s": 3600}]
    assert batch["new_error_kinds"] == ["parse", "quota"] and batch["new_ok"] == 2
    # a named window is never asked about again: the only request is the run's first probe
    assert len(asked) == 1 and len(calls) == 1
    assert not [r for r in _journal(tree) if r.get("event") == "quota_recheck"]
    s = M.journal_summary(_journal(tree))[0]
    assert s["refusals_by_class"] == {"usage_window": 1} and s["quota_rechecks"] == 0
    _clean(tree, capsys.readouterr().out)


def test_transcript_refusals_are_keyed_by_document_and_ok_rows_are_left_out():
    """The transcript lane journals the same fields; a usage row has a document
    and no episode. A row without an error is never listed."""
    rows = [{"seed": 701, "doc_id": "nf-1", "status": "ok", "ts_utc": "2026-01-01T00:00:00Z"},
            {"seed": 701, "doc_id": "nf-2", "status": "error", "error": OVERLOADED,
             "ts_utc": "2026-01-01T00:00:01Z"},
            {"seed": 702, "doc_id": "nf-3", "status": "error", "error": "timeout"}]
    got = M.new_refusals([r for r in rows if r.get("status") != "ok"])
    assert got == [{"seed": 701, "doc_id": "nf-2", "row_ts_utc": "2026-01-01T00:00:01Z",
                    "error_kind": None, "class": "overloaded"}]
    assert ACCOUNT not in json.dumps(got)


# ------------------------------------------------------------ overload recheck
def test_overloaded_429_is_rechecked_once_and_the_run_goes_on_when_answered(tree, capsys):
    # the first launch ends on an overloaded 429 (exit 75), later launches succeed
    launch, _ = _stub(lambda s, k: {"error": OVERLOADED, "error_kind": "quota"}
                      if (k == 0 and s == 703) else OK,
                      rc_for=lambda n: M.EXIT_QUOTA if n == 1 else 0)
    fn, asked = _probes(ANSWERS, ANSWERS)
    assert M.cmd_run(_args(), launch, fn) == M.EXIT_OK
    assert len(asked) == 2  # the run's probe and one recheck
    j = _journal(tree)
    rc = [r for r in j if r.get("event") == "quota_recheck"]
    assert len(rc) == 1 and rc[0]["continues"] is True and rc[0]["probe_http"] == 200
    assert rc[0]["refusal_classes"] == ["overloaded"] and rc[0]["recheck"] == 1
    assert rc[0]["recheck_limit"] == 2 and rc[0]["run_id"] == j[0]["run_id"]
    assert j[-1]["event"] == "end" and j[-1]["exit"] == 0
    st = [M.shard_status(SUBTLE, i, 2) for i in (0, 1)]
    assert [x["ok"] for x in st] == [15, 15] and st[0]["ok_after_error"] == [[703, 0]]
    s = M.journal_summary(j)[0]
    assert s["refusals_by_class"] == {"overloaded": 1} and s["quota_rechecks"] == 1
    assert s["finished"] and M.cmd_journal(argparse.Namespace(check=True)) == M.EXIT_OK
    _clean(tree, capsys.readouterr().out)


def test_recheck_that_meets_a_closed_window_stops_and_records_the_statement(tree):
    launch, calls = _stub(lambda s, k: {"error": BARE, "error_kind": "quota"},
                          rc_for=lambda n: M.EXIT_QUOTA)
    fn, asked = _probes(ANSWERS, CLOSED)
    assert M.cmd_run(_args(), launch, fn) == M.EXIT_QUOTA
    assert len(calls) == 1 and len(asked) == 2
    rc = next(r for r in _journal(tree) if r.get("event") == "quota_recheck")
    assert rc["continues"] is False and rc["probe_kind"] == "usage_window"
    assert rc["refusal_classes"] == ["rate_limited"]
    assert rc["probe_rate_headers"] == {"retry-after": "415805"}
    # the recheck is a statement the ledger reads
    ls = M.window_state()["last_statement"]
    assert ls["window"] == "weekly" and ls["resets_in_from"] == "retry_after_header"


def test_rechecks_are_bounded_per_invocation_and_zero_restores_the_old_stop(tree):
    def always(s, k):
        return {"error": OVERLOADED, "error_kind": "quota"}
    launch, calls = _stub(always, rc_for=lambda n: M.EXIT_QUOTA)
    fn, asked = _probes(ANSWERS, ANSWERS)
    # limit 1: one recheck is answered, the second refused launch ends the run
    assert M.cmd_run(_args(overload_rechecks=1), launch, fn) == M.EXIT_QUOTA
    assert len(calls) == 2 and len(asked) == 2
    assert len([r for r in _journal(tree) if r.get("event") == "quota_recheck"]) == 1
    launch, calls = _stub(always, rc_for=lambda n: M.EXIT_QUOTA)
    fn, asked = _probes(ANSWERS)
    assert M.cmd_run(_args(overload_rechecks=0), launch, fn) == M.EXIT_QUOTA
    assert len(calls) == 1 and len(asked) == 1
    # --no-probe sends nothing at all, so it cannot recheck either
    launch, calls = _stub(always, rc_for=lambda n: M.EXIT_QUOTA)
    assert M.cmd_run(_args(no_probe=True), launch, lambda m, u: 1 / 0) == M.EXIT_QUOTA
    assert len(calls) == 1


def test_answered_rechecks_with_no_successful_unit_end_as_stalled_not_as_a_loop(tree):
    launch, calls = _stub(lambda s, k: {"error": OVERLOADED, "error_kind": "quota"},
                          rc_for=lambda n: M.EXIT_QUOTA)
    fn, _ = _probes(*[ANSWERS] * 9)
    assert M.cmd_run(_args(overload_rechecks=8), launch, fn) == M.EXIT_ERRORS
    j = _journal(tree)
    assert j[-1]["outcomes"][SUBTLE["id"]] == "stalled"
    assert len(calls) == 4  # two launches per shard, then the shard is given up


def test_dry_run_sends_no_request_and_writes_nothing(tree, capsys):
    launch, calls = _stub(lambda s, k: OK)
    before = sorted(str(p) for p in tree.rglob("*"))
    assert M.cmd_run(_args(dry_run=True), launch, lambda m, u: 1 / 0) == M.EXIT_OK
    assert not calls and sorted(str(p) for p in tree.rglob("*")) == before
    assert "DRY-RUN" in capsys.readouterr().out


# ------------------------------------------------------------- probe headers
def test_only_short_rate_limit_headers_are_kept():
    h = {"Retry-After": "415805", "X-RateLimit-Reset": "2026-12-07T00:00:00Z",
         "RateLimit-Remaining": "0", "Set-Cookie": "session=abc", "x-request-id": "r1",
         "x-ratelimit-scope": f"https://x/{ACCOUNT}", "ratelimit-policy": "x" * 80}
    assert M.rate_headers(h) == {"ratelimit-remaining": "0", "retry-after": "415805",
                                 "x-ratelimit-reset": "2026-12-07T00:00:00Z"}
    assert M.rate_headers(None) == {} and M.rate_headers({}) == {}


def test_probe_detail_carries_the_headers_and_accepts_the_older_two_tuple():
    res = M.probe_detail("m", "u", once=lambda m, u: (429, WEEKLY, {"retry-after": "415805"}))
    assert res["rate_headers"] == {"retry-after": "415805"} and res["kind"] == "usage_window"
    assert M._probe_row(res)["probe_rate_headers"] == {"retry-after": "415805"}
    assert ACCOUNT not in json.dumps(M._probe_row(res))
    old = M.probe_detail("m", "u", once=lambda m, u: (200, ""))
    assert "rate_headers" not in old and M._probe_row(old)["probe_rate_headers"] == {}


def test_retry_after_sharpens_a_statement_only_when_it_agrees_with_the_message():
    hint = M.parse_reset_hint(WEEKLY)
    got, how = M.refine_with_retry_after(hint, {"retry-after": "415805"})
    assert how == "agrees" and got["resets_in_s"] == 415805
    assert got["resolution_s"] == M.RETRY_AFTER_SLACK_S and got["resets_in"] == "4d 19h"
    assert got["resets_in_from"] == "retry_after_header"
    for hdr, want in (({}, "absent"), (None, "absent"), ({"retry-after": "30"}, "disagrees"),
                      ({"retry-after": "Mon, 07 Dec 2026 00:00:00 GMT"}, "not_seconds")):
        got, how = M.refine_with_retry_after(hint, hdr)
        assert how == want and got == hint


def _probe_rows(tree, *rows):
    p = tree / M.JOURNAL
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))


def test_window_state_uses_the_header_interval_and_counts_how_each_probe_was_read(tree):
    base = {"event": "window_probe", "probe_http": 429, "probe_kind": "usage_window",
            "probe_reset_hint": M.parse_reset_hint(WEEKLY)}
    _probe_rows(tree,
                {**base, "ts_utc": "2026-12-01T10:50:41Z"},
                {**base, "ts_utc": "2026-12-02T04:29:55Z",
                 "probe_rate_headers": {"retry-after": "415805"}})
    st = M.window_state()
    assert st["probe_statements_by_retry_after"] == {"absent": 1, "agrees": 1}
    ls = st["last_statement"]
    assert (ls["reset_earliest_utc"], ls["reset_latest_utc"]) == (
        "2026-12-06T23:59:00Z", "2026-12-07T00:01:00Z")
    _probe_rows(tree, {**base, "ts_utc": "2026-12-02T05:00:00Z",
                       "probe_rate_headers": {"retry-after": "5"}})
    st = M.window_state()
    assert st["probe_statements_by_retry_after"] == {"absent": 1, "agrees": 1, "disagrees": 1}
    assert "resets_in_from" not in st["last_statement"]  # the message stands, hour resolution
    assert st["last_statement"]["resolution_s"] == 3600


# --------------------------------------------------------------- bounded wait
def _wargs(**kw):
    return argparse.Namespace(**{"cells": FRONTIER["id"], "probe": False, "now": None,
                                 "wait_max_min": None, **kw})


def _closed_tree(tree):
    _probe_rows(tree, {"event": "window_probe", "probe_http": 429, "probe_kind": "usage_window",
                       "probe_reset_hint": M.parse_reset_hint(WEEKLY),
                       "probe_rate_headers": {"retry-after": "415805"},
                       "ts_utc": "2026-12-02T04:29:55Z"})
    lane = tree / M.lane_file(FRONTIER, 0, 2)
    lane.parent.mkdir(parents=True)
    lane.write_text(json.dumps({"seed": 601, "episode": 0, "ts_utc": "2026-01-01T00:00:00Z",
                                "model": "prov/model-a", "api_base_url": "http://x", **OK}) + "\n")


def test_wait_bound_sends_nothing_while_the_statement_says_closed_for_longer(tree, capsys):
    _closed_tree(tree)
    before = (tree / M.JOURNAL).read_text()
    slept = []
    a = _wargs(probe=True, now="2026-12-06T00:00:00Z", wait_max_min=30)
    assert M.cmd_window(a, lambda m, u: 1 / 0, sleep=slept.append) == M.EXIT_QUOTA
    out = json.loads(capsys.readouterr().out)
    assert out["asked"] is False and out["not_before_utc"] == "2026-12-07T00:01:00Z"
    assert out["wait_needed_s"] == 24 * 3600 + 60 and not slept
    assert (tree / M.JOURNAL).read_text() == before  # nothing asked, nothing journalled
    # a negative bound never waits, even one second before the reset
    a = _wargs(probe=True, now="2026-12-07T00:00:59Z", wait_max_min=-1)
    assert M.cmd_window(a, lambda m, u: 1 / 0, sleep=slept.append) == M.EXIT_QUOTA
    assert not slept


def test_wait_within_the_bound_sleeps_once_until_the_later_bound_then_asks_once(tree, capsys):
    _closed_tree(tree)
    slept = []
    fn, asked = _probes(ANSWERS)
    a = _wargs(probe=True, now="2026-12-06T23:51:00Z", wait_max_min=15)
    assert M.cmd_window(a, fn, sleep=slept.append) == M.EXIT_OK
    assert slept == [600] and asked == [("prov/model-a", "http://x")]
    row = _journal(tree)[-1]
    assert row["event"] == "window_probe" and row["waited_s"] == 600 and row["probe_http"] == 200
    # D327: the probe row is stamped with the command's logical clock (the injected
    # --now advanced by the wait), never the machine's wall clock — this test is
    # independent of the date it runs on.
    assert row["ts_utc"] == "2026-12-07T00:01:00Z"
    assert M.window_state()["state"] == "succeeded_after_last_statement"
    capsys.readouterr()
    # without --probe the wait ends in a verdict and no request
    _probe_rows(tree, {"event": "window_probe", "probe_http": 429,
                       "probe_reset_hint": {"window": "5-hour", "resets_in": "10m",
                                            "resets_in_s": 600, "resolution_s": 60},
                       "ts_utc": "2026-12-08T00:00:00Z"})
    a = _wargs(now="2026-12-08T00:05:00Z", wait_max_min=10)
    assert M.cmd_window(a, lambda m, u: 1 / 0, sleep=slept.append) == M.EXIT_OK
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "statement_expired" and out["waited_s"] == 360
    assert slept == [600, 360]


def test_without_the_wait_flag_the_probe_asks_at_once_as_before(tree):
    _closed_tree(tree)
    fn, asked = _probes(CLOSED)
    slept = []
    a = _wargs(probe=True, now="2026-12-03T00:00:00Z")
    assert M.cmd_window(a, fn, sleep=slept.append) == M.EXIT_QUOTA
    assert len(asked) == 1 and not slept


# ------------------------------------------------------------ resume schedule
def test_resume_schedule_reads_the_last_stop_of_each_open_cell_from_the_journal(tree):
    launch, _ = _stub(lambda s, k: {"error": WEEKLY, "error_kind": "quota"} if s == 703
                      else OK, rc_for=lambda n: M.EXIT_QUOTA)
    # no probe: its journal row would carry today's time, later than the stub rows
    assert M.cmd_run(_args(no_probe=True), launch, lambda m, u: 1 / 0) == M.EXIT_QUOTA
    cells = M.plan_cells({SUBTLE["id"]})
    rs = M.resume_schedule(cells, M.window_state())
    assert rs["advice"] == "wait_then_probe" and rs["not_before"]["window"] == "weekly"
    q = rs["queue"]
    assert [x["cell"] for x in q] == [SUBTLE["id"]] and q[0]["status"] == "ready"
    assert q[0]["last_stop"]["outcome"] == "quota" and q[0]["last_stop"]["exit"] == M.EXIT_QUOTA
    assert q[0]["missing"] == 30 - 3 and rs["unfinished_runs"] == []
    assert SUBTLE["id"] in rs["command"] and "WINDOW_WAIT_MAX_MIN" in rs["command"]
    # a later answered probe removes the wait; a run without an end row is named
    _probe_rows(tree, {"ts_utc": "2099-01-01T00:00:00Z", "probe_http": 200},
                {"event": "start", "run_id": "killed", "ts_utc": "2099-01-01T00:00:01Z"})
    rs = M.resume_schedule(cells, M.window_state())
    assert rs["not_before"] is None and rs["advice"] == "probe"
    assert rs["unfinished_runs"] == ["killed"]


def test_legacy_pool_cell_is_scheduled_as_blocked_and_left_out_of_the_command(tree):
    cells = [{"id": "a", "kind": "agent", "pool": "legacy_v2", "complete": False, "missing": 9},
             {"id": "b", "kind": "agent", "pool": "v22", "complete": False, "missing": 2},
             {"id": "c", "kind": "vlm", "pool": "v22", "complete": True, "missing": 0}]
    rs = M.resume_schedule(cells, M.window_state())
    assert [(x["cell"], x["status"]) for x in rs["queue"]] == [
        ("a", "blocked_pool_not_reproducible_by_prepare"), ("b", "ready")]
    assert "--cells b " in rs["command"] and rs["not_before"] is None


# ------------------------------------------------------ transcript provenance
def test_agent_rows_are_digest_recorded_absent_or_without_record(tree, capsys):
    arm = f"{SUBTLE['variant']}+{SUBTLE['family']}"

    def rows(s, k):
        return {"error": OVERLOADED, "error_kind": "quota"} if s == 707 else OK
    inner, _ = _stub(rows)

    def launch(argv):
        td = M.REPO / argv[argv.index("--traj-dir") + 1]
        td.mkdir(parents=True, exist_ok=True)
        (td / f"701_noisy_scan_{arm}_ep0.jsonl").write_text("traj of 701\n")
        return inner(argv)
    ref = M.reference_usage(SUBTLE["reference"])
    assert M.run_agent_shard(SUBTLE, 0, 2, None, ref, _args(batch=4), M.Budget(10, None),
                             M.token_prices(), lambda argv: (launch(argv), 9)[1]) == "failed:9"
    # a row with no sidecar entry at all, as every row drawn before D118
    with (tree / M.shard_file(SUBTLE, 0, 2)).open("a") as f:
        f.write(json.dumps({"seed": 709, "episode": 0, "ts_utc": "2025-01-01T00:00:00Z",
                            **OK}) + "\n")
    tp = M.transcript_provenance()
    assert tp["vlm_cells"] == [] and len(tp["agent_cells"]) == 1
    c = tp["agent_cells"][0]
    assert c == {"cell": SUBTLE["id"], "ok_rows": 4, "digest": 1, "recorded_absent": 2,
                 "no_record": 1, "provider_error_rows": 1,
                 "refusals_by_class": {"overloaded": 1}}
    assert tp["totals"]["agent_rows_without_record"] == 1
    # local check: equal, then changed, then gone
    ns = argparse.Namespace(verify_local=True)
    assert M.cmd_provenance(ns) == M.EXIT_OK
    assert json.loads(capsys.readouterr().out)["local"]["present_and_equal"] == 1
    t = tree / M.traj_dir(SUBTLE, 0, 2) / f"701_noisy_scan_{arm}_ep0.jsonl"
    t.write_text("edited\n")
    assert M.cmd_provenance(ns) == 1
    assert json.loads(capsys.readouterr().out)["local"]["present_and_different"] == [
        str(t.relative_to(tree))]
    t.unlink()
    assert M.cmd_provenance(ns) == M.EXIT_OK
    out = json.loads(capsys.readouterr().out)
    assert out["local"]["not_on_this_machine"] == 1 and out["committed"] == tp
    assert M.cmd_provenance(argparse.Namespace(verify_local=False)) == M.EXIT_OK
    assert "local" not in json.loads(capsys.readouterr().out)


def test_lane_rows_copied_into_a_post_hoc_file_are_not_counted_as_post_hoc(tree):
    lane = tree / M.lane_file(SUBTLE, 0, 2)
    lane.parent.mkdir(parents=True)
    lane.write_text(json.dumps({"seed": 701, "episode": 0, "ts_utc": "2025-01-01T00:00:00Z",
                                **OK}) + "\n")
    post = tree / M.shard_file(SUBTLE, 0, 2)
    post.parent.mkdir(parents=True)
    post.write_text(lane.read_text() + json.dumps(
        {"seed": 703, "episode": 0, "ts_utc": "2025-01-02T00:00:00Z", **OK}) + "\n")
    c = M.transcript_provenance()["agent_cells"][0]
    assert c["ok_rows"] == 1 and c["no_record"] == 1


def test_vlm_request_is_matched_to_the_committed_transcript_by_image_hash(tree):
    usage = tree / M.MEASURED_VLM / f"usage_{VLM['tag']}.jsonl"
    cache = tree / M.MEASURED_VLM / "cache" / VLM["tag"] / "vlm_m" / VLM["noise"] / "seed702"
    cache.mkdir(parents=True)
    sha = hashlib.sha256(b"png").hexdigest()
    (cache / "A.json").write_text(json.dumps({"image_sha256": sha, "full_text": "x"}))
    (cache / "B.json").write_text(json.dumps({"image_sha256": "other", "full_text": "y"}))
    row = {"noise": VLM["noise"], "seed": 702, "status": "ok", "image_sha256": sha}
    usage.write_text("".join(json.dumps(r) + "\n" for r in (
        {**row, "doc_id": "A"}, {**row, "doc_id": "B"}, {**row, "doc_id": "C"},
        {"noise": VLM["noise"], "seed": 702, "doc_id": "D", "status": "error",
         "error": OVERLOADED},
        {**row, "doc_id": "A", "noise": "another_noise"})))
    v = M.transcript_provenance()["vlm_cells"]
    assert v == [{"cell": VLM["id"], "ok_usage_rows": 3, "transcript_matches": 1,
                  "transcript_differs": 1, "transcript_absent": 1, "error_usage_rows": 1,
                  "refusals_by_class": {"overloaded": 1}}]


# ------------------------------------------------------- the committed record
def test_committed_journal_probes_name_a_window_and_store_no_body():
    rows = [r for r in M.read_rows(REPO / M.JOURNAL) if r.get("event") == "window_probe"]
    assert rows, "the journal holds the probes that were sent"
    allowed = {"cells", "event", "head", "probe_attempts", "probe_http", "probe_kind",
               "probe_model", "probe_rate_headers", "probe_reset_hint", "ts_utc", "waited_s"}
    for r in rows:
        assert set(r) <= allowed, sorted(set(r) - allowed)
        for k, v in (r.get("probe_rate_headers") or {}).items():
            assert M.RATE_HEADER_RE.match(k) and M.RATE_VALUE_RE.match(v)
        if r["probe_http"] == 429 and r["probe_kind"] == "usage_window":
            assert r["probe_reset_hint"]["window"]


def test_committed_plan_carries_the_schedule_and_the_provenance_it_is_built_from():
    plan = json.loads((REPO / M.PLAN).read_text())
    assert plan["resume_schedule"] == M.resume_schedule(plan["cells"],
                                                        plan["provider_window_state"])
    assert plan["transcript_provenance"] == M.transcript_provenance()
    t = plan["transcript_provenance"]["totals"]
    assert t["agent_ok_rows"] == (t["agent_rows_with_trajectory_digest"]
                                  + t["agent_rows_recorded_absent"]
                                  + t["agent_rows_without_record"])
    doc = (REPO / M.DOC).read_text()
    assert "### When and how to resume" in doc and "## Raw material behind the post hoc rows" in doc
