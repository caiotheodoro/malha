"""The one-second tie of the usage-window guard and the verdict over every live
episode (docs/DECISIONS.md D142, D147; scripts/v22_missing_cells.py).

Journal and row timestamps are whole seconds. These tests state what the guard
may conclude from them and check it on generated cases: a seeded `random`, so
every run sees the same cases. No model call, no credential, no clock: the
times are numbers, and the commands run in a temporary tree with a launcher
and a probe that fail when called.

What is checked
  - an episode stops being live only when a success really came after its last
    statement, whatever the sub-second times were (soundness of the strict
    comparison), and a success one second later always ends it (liveness);
  - a success stamped in the second of the last statement leaves the window
    closed, in either order of the rows, and a real run then sends nothing;
  - the verdict is closed exactly while some live episode states its window
    closed, never less cautious than the binding-only reading it replaces, and
    equal to it when one episode is live;
  - neither the episodes nor the verdict depend on the order of the statements
    handed in, and equal instants do not leave a choice to that order.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_tie_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


M = _load("v22_missing_cells")
T0 = M._epoch("2026-01-05T00:00:00Z")
CASES = 400
RANK = {"open_unknown": 0, "statement_expired": 1, "statement_expiring": 2,
        "closed_per_statement": 3}
WINDOWS = ("5-hour", "weekly", "monthly")
# (stated time to reset, smallest unit shown): the shapes parse_reset_hint yields
SHAPES = ((45, 1), (9 * 60, 60), (2 * 3600 + 41 * 60, 60), (5 * 3600, 3600), (5 * 3600, 60),
          (4 * 86400 + 19 * 3600, 3600), (6 * 86400, 86400))


def _st(epoch: float, window: str, resets_in_s: int, resolution_s: int, source: str = "j"):
    return {"ts_utc": M._iso(math.floor(epoch)), "window": window, "resets_in_s": resets_in_s,
            "resolution_s": resolution_s, "source": source}


def _state(stmts: list[dict], last_ok: str | None) -> dict:
    """The part of `window_state` that follows from statements and successes."""
    eps = M.window_episodes(stmts, last_ok)
    live = [e for e in eps if e["live"]]
    return {"episodes": eps, "state": "closed_as_of_last_statement" if live else "no_statement",
            "binding": max(live, key=lambda e: (e["reset_latest_utc"], e["last_ts_utc"]),
                           default=None)}


def _binding_only_verdict(state: dict, now: float) -> str:
    """The reading before D147, kept here as the reference it is compared with."""
    ls = M.binding_statement(state)
    if not ls:
        return "open_unknown"
    if now < M._epoch(ls["reset_earliest_utc"]):
        return "closed_per_statement"
    if now < M._epoch(ls["reset_latest_utc"]):
        return "statement_expiring"
    return "statement_expired"


def _random_statements(rng: random.Random, n: int, span_s: float) -> list[tuple[float, dict]]:
    """(real time, statement) pairs; the real times crowd into a few seconds
    when `span_s` is small, which is where stamps tie."""
    out = []
    for k in range(n):
        t = T0 + rng.uniform(0, span_s)
        resets, res = rng.choice(SHAPES)
        out.append((t, _st(t, rng.choice(WINDOWS), resets, res, source=f"s{k % 3}")))
    return out


def _core(eps: list[dict]) -> list[tuple]:
    return sorted((e["window"], e["first_ts_utc"], e["last_ts_utc"], e["statements"],
                   e["conflicting_statements"], e["reset_earliest_utc"], e["reset_latest_utc"],
                   e["live"]) for e in eps)


# ------------------------------------------------------- the strict comparison
def test_whole_second_stamps_never_invert_the_order_and_equal_stamps_prove_nothing():
    rng = random.Random(144)
    for _ in range(CASES):
        a = T0 + rng.uniform(0, 3)
        b = a + rng.uniform(1e-6, 3)
        assert M._iso(math.floor(a)) <= M._iso(math.floor(b))
    # both orders of two events give one pair of equal stamps
    early, late = T0 + 0.1, T0 + 0.9
    assert M._iso(math.floor(early)) == M._iso(math.floor(late))


def test_an_episode_ends_only_when_a_success_really_came_after_its_last_statement():
    rng = random.Random(1441)
    ended = tied = 0
    for _ in range(CASES):
        timed = _random_statements(rng, rng.randint(1, 5), span_s=rng.choice((1.5, 4, 40)))
        oks = [T0 + rng.uniform(-1, 6) for _ in range(rng.randint(0, 3))]
        last_ok = max((M._iso(math.floor(t)) for t in oks), default=None)
        for e in M.window_episodes([s for _, s in timed], last_ok):
            real = [t for t, s in timed if s["window"] == e["window"]
                    and e["first_ts_utc"] <= s["ts_utc"] <= e["last_ts_utc"]]
            if not e["live"]:
                ended += 1
                assert max(oks) > max(real), "an episode ended on a success that was not later"
            elif last_ok == e["last_ts_utc"]:
                tied += 1
    assert ended and tied, "the generator must reach both sides of the tie"


def test_a_success_in_the_second_of_the_last_statement_leaves_it_live_and_the_next_second_ends_it():
    rng = random.Random(1442)
    for _ in range(CASES):
        (t, st), = _random_statements(rng, 1, span_s=86400)
        same, later = st["ts_utc"], M._iso(math.floor(t) + 1)
        assert M.window_episodes([st], same)[0]["live"] is True
        assert M.window_episodes([st], later)[0]["live"] is False
        assert M.window_episodes([st], None)[0]["live"] is True
        now = math.floor(t) + 1
        assert M.window_verdict(_state([st], same), now) != "open_unknown"
        assert M.window_verdict(_state([st], later), now) == "open_unknown"


# ---------------------------------------------------- the verdict over episodes
def test_the_verdict_is_closed_exactly_while_some_live_episode_states_its_window_closed():
    rng = random.Random(1443)
    seen = set()
    for _ in range(CASES):
        timed = _random_statements(rng, rng.randint(1, 6), span_s=rng.choice((2, 3600, 6 * 86400)))
        state = _state([s for _, s in timed], None)
        live = [e for e in state["episodes"] if e["live"]]
        marks = sorted({M._epoch(e[k]) for e in live
                        for k in ("reset_earliest_utc", "reset_latest_utc")})
        for now in [m + d for m in marks for d in (-1, -0.001, 0, 0.5)] + [T0]:
            v = M.window_verdict(state, now)
            seen.add(v)
            closed = any(now < M._epoch(e["reset_earliest_utc"]) for e in live)
            pending = any(now < M._epoch(e["reset_latest_utc"]) for e in live)
            assert (v == "closed_per_statement") == closed
            assert (v == "statement_expiring") == (pending and not closed)
            assert (v == "statement_expired") == (not pending)
            c = M.closed_statement(state, now)
            assert (c is not None) == closed
            if c:
                assert M._epoch(c["reset_earliest_utc"]) == max(
                    M._epoch(e["reset_earliest_utc"]) for e in live
                    if now < M._epoch(e["reset_earliest_utc"]))
    assert seen == {"closed_per_statement", "statement_expiring", "statement_expired"}


def test_the_verdict_is_never_less_cautious_than_the_binding_alone_and_equal_for_one_episode():
    rng = random.Random(1444)
    stricter = 0
    for _ in range(CASES):
        timed = _random_statements(rng, rng.randint(1, 6), span_s=rng.choice((2, 3600, 6 * 86400)))
        state = _state([s for _, s in timed], None)
        live = [e for e in state["episodes"] if e["live"]]
        marks = sorted({M._epoch(e[k]) for e in live
                        for k in ("reset_earliest_utc", "reset_latest_utc")})
        for now in [m + d for m in marks for d in (-1, 0, 0.5)]:
            new, old = M.window_verdict(state, now), _binding_only_verdict(state, now)
            assert RANK[new] >= RANK[old]
            if len(live) == 1:
                assert new == old
            stricter += new != old
    assert stricter, "the generator must reach a case the binding alone reads as not closed"


def test_another_live_episode_only_moves_the_verdict_towards_closed():
    rng = random.Random(1445)
    for _ in range(CASES):
        timed = _random_statements(rng, rng.randint(1, 4), span_s=3600)
        base = [s for _, s in timed]
        used = {s["window"] for s in base}
        resets, res = rng.choice(SHAPES)
        extra = _st(T0 + rng.uniform(0, 3600), "another-window", resets, res)
        assert "another-window" not in used
        for now in (T0 + rng.uniform(0, 7 * 86400) for _ in range(6)):
            assert RANK[M.window_verdict(_state(base + [extra], None), now)] >= \
                   RANK[M.window_verdict(_state(base, None), now)]


def test_a_wide_interval_that_has_begun_does_not_open_a_shorter_window_still_stated_closed():
    weekly = _st(T0, "weekly", 5 * 86400, 3600)
    short = _st(T0, "5-hour", 5 * 86400 + 600, 60)
    state = _state([weekly, short], None)
    assert M.binding_statement(state)["window"] == "weekly"      # the latest end of interval
    now = T0 + 5 * 86400                                         # inside the weekly interval
    assert _binding_only_verdict(state, now) == "statement_expiring"
    assert M.window_verdict(state, now) == "closed_per_statement"
    assert M.closed_statement(state, now)["window"] == "5-hour"
    assert M.window_verdict(state, T0 + 5 * 86400 + 540) == "statement_expiring"
    assert M.window_verdict(state, T0 + 5 * 86400 + 3600) == "statement_expired"


def test_a_state_written_before_episodes_is_read_through_its_last_statement():
    ls = {"window": "weekly", "reset_earliest_utc": "2026-01-06T00:00:00Z",
          "reset_latest_utc": "2026-01-06T02:00:00Z", "ts_utc": "2026-01-05T00:00:00Z"}
    old = {"state": "closed_as_of_last_statement", "last_statement": ls}
    assert M.live_episodes(old) is None
    assert M.window_verdict(old, M._epoch("2026-01-05T12:00:00Z")) == "closed_per_statement"
    assert M.closed_statement(old, M._epoch("2026-01-05T12:00:00Z")) is ls
    assert M.window_verdict(old, M._epoch("2026-01-06T01:00:00Z")) == "statement_expiring"
    assert M.window_verdict(old, M._epoch("2026-01-06T02:00:00Z")) == "statement_expired"
    assert M.window_verdict({"state": "no_statement", "last_statement": None}, 0) == "open_unknown"
    assert M.window_verdict({"episodes": [], "binding": None}, 0) == "open_unknown"


# ------------------------------------------------------------------ determinism
def test_the_order_of_the_statements_handed_in_changes_neither_episodes_nor_verdict():
    rng = random.Random(1446)
    ties = 0
    for _ in range(CASES):
        timed = _random_statements(rng, rng.randint(2, 7), span_s=rng.choice((1.2, 3, 7200)))
        stmts = [s for _, s in timed]
        ties += len({(s["ts_utc"], s["window"]) for s in stmts}) < len(stmts)
        last_ok = rng.choice((None, M._iso(T0 + 1), M._iso(T0 + 7200)))
        ref = _state(stmts, last_ok)
        for _ in range(4):
            other = stmts[:]
            rng.shuffle(other)
            got = _state(other, last_ok)
            assert _core(got["episodes"]) == _core(ref["episodes"])
            for now in (T0, T0 + 5 * 3600, T0 + 5 * 86400, T0 + 7 * 86400):
                assert M.window_verdict(got, now) == M.window_verdict(ref, now)
                a, b = M.closed_statement(got, now), M.closed_statement(ref, now)
                assert (a and (a["window"], a["reset_earliest_utc"], a["reset_latest_utc"])) == \
                       (b and (b["window"], b["reset_earliest_utc"], b["reset_latest_utc"]))
    assert ties, "the generator must produce statements of one window in one second"


def test_equal_instants_do_not_leave_the_closed_window_to_the_order_of_the_episodes():
    a = _st(T0, "weekly", 86400, 3600)
    b = _st(T0, "5-hour", 86400, 3600)
    eps = M.window_episodes([a, b], None)
    assert eps[0]["reset_earliest_utc"] == eps[1]["reset_earliest_utc"]
    for order in (eps, eps[::-1]):
        assert M.closed_statement({"episodes": order}, T0)["window"] == "weekly"


# ------------------------------------------------------- through the commands
SUBTLE = next(c for c in M.CELLS
              if c["id"].endswith("v22_subtle/noisy_scan/agent_v2_fixed+glm-flash"))
WEEKLY = "HTTP 429: OpenCode Go usage limit reached (weekly, resets in 4d 19h)."
FIVE_H = "HTTP 429: OpenCode Go usage limit reached (5-hour, resets in 4d 19h 30m)."


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPO", tmp_path)
    monkeypatch.setenv(M.KEY_ENV, "test-not-a-key")
    ref = tmp_path / M.REFERENCE_SHARDS[SUBTLE["reference"]]
    ref.mkdir(parents=True)
    (ref / "shard-00-of-01.jsonl").write_text("".join(
        json.dumps({"seed": 601 + i, "episode": 0, "prompt_tokens": 900, "completion_tokens": 100,
                    "cost_usd": 0.10, "model": "prov/m", "api_base_url": "http://x"}) + "\n"
        for i in range(3)))
    (tmp_path / "results/v22/pool/subtle/noisy_scan/seed701").mkdir(parents=True)
    (tmp_path / M.JOURNAL).parent.mkdir(parents=True, exist_ok=True)
    return tmp_path


def _journal(tree: Path, rows: list[dict]) -> None:
    (tree / M.JOURNAL).write_text("".join(json.dumps(r) + "\n" for r in rows))


def _run(now: float) -> int:
    def never(*a, **k):
        raise AssertionError("a request or a launch was attempted")
    ns = argparse.Namespace(cells=SUBTLE["id"], max_usd=10, max_tokens=None, batch=4, workers=1,
                            dry_run=False, no_probe=False, retry_nonprovider=False,
                            overload_rechecks=2)
    return M.cmd_run(ns, never, never, now=lambda: now)


def _probe(ts: str, http: int, text: str | None = None) -> dict:
    return {"event": "window_probe", "ts_utc": ts, "probe_http": http,
            **({"probe_reset_hint": M.parse_reset_hint(text)} if text else {})}


@pytest.mark.parametrize("answer_first", [False, True])
def test_a_refusal_and_an_answer_in_one_second_read_as_closed_in_either_row_order(
        tree, capsys, answer_first):
    ts = "2026-01-05T00:00:00Z"
    rows = [_probe(ts, 429, WEEKLY), _probe(ts, 200)]
    _journal(tree, rows[::-1] if answer_first else rows)
    st = M.window_state()
    assert st["state"] == "closed_as_of_last_statement"
    assert st["binding"]["window"] == "weekly" and st["binding"]["live"] is True
    before = (tree / M.JOURNAL).read_bytes()
    assert _run(T0 + 1) == M.EXIT_QUOTA
    out = json.loads(capsys.readouterr().out)
    assert (out["requests_sent"], out["launches"]) == (0, 0)
    assert (tree / M.JOURNAL).read_bytes() == before, "a refused run writes no journal row"


def test_an_answer_one_second_after_the_refusal_reopens_the_window(tree):
    _journal(tree, [_probe("2026-01-05T00:00:00Z", 429, WEEKLY),
                    _probe("2026-01-05T00:00:01Z", 200)])
    st = M.window_state()
    assert st["state"] == "succeeded_after_last_statement" and st["binding"] is None
    assert M.statement_gate(T0 + 2)["refuses_a_real_run"] is False


def test_a_real_run_sends_nothing_inside_the_shorter_window_and_the_gate_names_it(tree, capsys):
    ts = "2026-01-05T00:00:00Z"
    _journal(tree, [_probe(ts, 429, WEEKLY), _probe(ts, 429, FIVE_H)])
    st = M.window_state()
    assert st["binding"]["window"] == "weekly"
    now = M._epoch(st["binding"]["reset_earliest_utc"]) + 60     # the weekly interval has begun
    gate = M.statement_gate(now)
    assert gate["verdict"] == "closed_per_statement" and gate["refuses_a_real_run"] is True
    assert gate["window"] == "weekly" and gate["closed_window"]["window"] == "5-hour"
    assert _run(now) == M.EXIT_QUOTA
    assert json.loads(capsys.readouterr().out)["requests_sent"] == 0
    # with one window stated, the gate has no second window to name
    _journal(tree, [_probe(ts, 429, WEEKLY)])
    assert "closed_window" not in M.statement_gate(T0 + 60)
