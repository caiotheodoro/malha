"""Controller checks around the missing-cells guard (docs/DECISIONS.md D138).
No model call, no credential, no pool. Nothing here writes an episode row, a
transcript, a usage row or a journal row in the tree.

  manifest  results/v22/missing_cells/RESUME_MANIFEST.json: for every cell what
         a resume starts from. Digest of the journal; per shard the digest of
         the sealed lane file, of the post hoc file, of every successful post
         hoc row, the units still pending and the runner arguments; the
         statement that binds a launch. A function of committed files; no
         clock. `--against-rev REV` (or `--against FILE`) compares an earlier
         manifest with the tree: the journal and the usage files must still
         start with the bytes they had, every successful row must still be
         there unchanged, no sealed lane file may differ, and no finished unit
         may be pending again. Exit 1 otherwise.
  audit  results/v22/missing_cells/MEASUREMENT_AUDIT.json: every post hoc row
         against the journal. Per shard the rows, the successful rows and the
         tokens in the file must equal what the journalled launches recorded;
         every timestamped row must lie inside a journalled run that names its
         cell; a successful row carries tokens; no unit succeeds twice; the
         lane prefix is intact. Per run the spend column must be the running
         sum of its launches. It compares two committed files with each other:
         it shows that no row was added, removed or re-tokened outside a
         journalled launch, not that a provider produced the row.
  controls  results/v22/missing_cells/NEGATIVE_CONTROLS.json: the guard and the
         two checks above run in a temporary tree against stub launchers and
         stub probes. Each control states what must be refused and what was
         observed (exit, launches, probes, journal rows, files changed). Two
         positive controls show the stubs can pass. The observations are of
         stubs: they say what the code does, never what the provider does.
  all    the three, and docs/V22_MISSING_CELLS_CONTROLLER.md.

`--check` on any of them exits 1 when the committed file is stale or when it
does not hold.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF = "scripts/v22_missing_cells_controller.py"
DECISION = "D138"
MANIFEST_NAME = "RESUME_MANIFEST.json"
AUDIT_NAME = "MEASUREMENT_AUDIT.json"
CONTROLS_NAME = "NEGATIVE_CONTROLS.json"
DOC = Path("docs/V22_MISSING_CELLS_CONTROLLER.md")


def load_guard(key: str = "_malha_mc_controller_guard"):
    """A private instance of scripts/v22_missing_cells.py, so that pointing its
    REPO at a temporary tree never touches another importer's copy."""
    spec = importlib.util.spec_from_file_location(key, HERE / "v22_missing_cells.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def row_digest(r: dict) -> str:
    return _sha(json.dumps(r, sort_keys=True, separators=(",", ":")).encode())


def _tokens(r: dict) -> int:
    return (r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0)


def file_entry(M, rel: Path) -> dict:
    p = M.REPO / rel
    if not p.is_file():
        return {"path": str(rel), "exists": False}
    b = p.read_bytes()
    return {"path": str(rel), "exists": True, "bytes": len(b), "sha256": _sha(b),
            "rows": len(M.read_rows(p))}


def _lane_prefix_intact(M, cell: dict, i: int, n: int) -> bool | None:
    """None when either file is absent (nothing to compare)."""
    lane = M.REPO / M.lane_file(cell, i, n)
    meas = M.REPO / M.shard_file(cell, i, n)
    if not lane.is_file() or not meas.is_file():
        return None
    a, b = M.read_rows(lane), M.read_rows(meas)
    return b[:len(a)] == a


def _usage_file(M, cell: dict) -> Path:
    return M.MEASURED_VLM / f"usage_{cell['tag']}.jsonl"


# --------------------------------------------------------------------- manifest
def build_manifest(M, only: set[str] | None = None) -> dict:
    """`only` restricts the cells (the controls use a tree with one cell)."""
    plan = {c["id"]: c for c in M.plan_cells(only)}
    jrows = M.read_rows(M.REPO / M.JOURNAL)
    runs = [e for e in M.journal_summary(jrows) if e["run_id"] is not None]
    state = M.window_state()
    cells = []
    for cell in M.CELLS:
        if cell["id"] not in plan:
            continue
        c = plan[cell["id"]]
        status = ("complete" if c["complete"] else
                  "blocked_pool_not_reproducible_by_prepare" if cell["pool"] == "legacy_v2"
                  else "ready")
        e = {"id": cell["id"], "kind": cell["kind"], "planned": c["planned"], "ok": c["ok"],
             "missing": c["missing"], "status": status}
        if cell["kind"] == "vlm":
            e["usage_file"] = file_entry(M, _usage_file(M, cell))
            e["ok_usage_rows"] = sum(1 for r in M.read_rows(M.REPO / _usage_file(M, cell))
                                     if r.get("status") == "ok")
        else:
            e["shards"] = []
            for (i, n), st in zip(cell["shards"], c["shards"], strict=True):
                post = M._post_hoc_rows(cell, i, n) if (
                    M.REPO / M.shard_file(cell, i, n)).is_file() else []
                e["shards"].append({
                    "shard": f"{i}/{n}",
                    "lane_file": file_entry(M, M.lane_file(cell, i, n)),
                    "post_hoc_file": file_entry(M, M.shard_file(cell, i, n)),
                    "lane_prefix_intact": _lane_prefix_intact(M, cell, i, n),
                    "post_hoc_ok_row_sha256": [row_digest(r) for r in post if not M.is_error(r)],
                    "post_hoc_error_rows": sum(1 for r in post if M.is_error(r)),
                    "ok_units": st["ok"], "pending": st["pending"],
                    "runner_argv": (None if c["complete"] else M.runner_argv(cell, i, n))})
        cells.append(e)
    bind = M.binding_statement(state)
    return {
        "schema": "malha.v22.missing_cells.resume_manifest/1",
        "generated_by": f"{SELF} manifest",
        "what": ("What a resume of the open v2.2 cells starts from, as the committed files "
                 "stand. Counts and digests only; no estimate, no loss, no contrast. "
                 f"docs/DECISIONS.md {DECISION}."),
        "journal": {**file_entry(M, M.JOURNAL), "runs": len(runs),
                    "unfinished_runs": [e["run_id"] for e in runs if not e["finished"]],
                    "last_row_ts_utc": max((r["ts_utc"] for r in jrows if r.get("ts_utc")),
                                           default=None)},
        "window": {"state": state["state"],
                   "binding": ({k: bind[k] for k in ("window", "reset_earliest_utc",
                                                      "reset_latest_utc", "ts_utc", "source")}
                               if bind else None),
                   "note": ("the provider's statement at a past moment; `window --probe` is the "
                            "only measurement")},
        "cells": cells,
        "resume_command": M.resume_schedule(list(plan.values()), state)["command"],
    }


def verify_resume(M, old: dict, only: set[str] | None = None) -> list[str]:
    """Violations of an earlier manifest by the tree (empty = none). The files
    the guard appends to must still start with the bytes they had; successful
    rows are compared by digest because the runner may rewrite an error row."""
    bad = []

    def prefix(entry: dict, what: str) -> None:
        if not entry.get("exists"):
            return
        p = M.REPO / entry["path"]
        if not p.is_file():
            bad.append(f"{what}: {entry['path']} is gone")
        elif _sha(p.read_bytes()[:entry["bytes"]]) != entry["sha256"]:
            bad.append(f"{what}: {entry['path']} no longer starts with the "
                       f"{entry['bytes']} bytes it had")

    prefix(old["journal"], "journal")
    cur = {c["id"]: c for c in build_manifest(M, only)["cells"]}
    for oc in old["cells"]:
        nc = cur.get(oc["id"])
        if nc is None:
            bad.append(f"{oc['id']}: cell no longer in the ledger")
            continue
        if oc["kind"] == "vlm":
            prefix(oc["usage_file"], oc["id"])
            if nc["ok"] < oc["ok"]:
                bad.append(f"{oc['id']}: {oc['ok']} transcripts before, {nc['ok']} now")
            continue
        ns = {s["shard"]: s for s in nc["shards"]}
        for os_ in oc["shards"]:
            tag = f"{oc['id']} {os_['shard']}"
            s = ns.get(os_["shard"])
            if s is None:
                bad.append(f"{tag}: shard no longer in the ledger")
                continue
            lane = os_["lane_file"]
            if lane.get("exists") and s["lane_file"].get("sha256") != lane["sha256"]:
                bad.append(f"{tag}: sealed lane file {lane['path']} differs")
            if s["lane_prefix_intact"] is False:
                bad.append(f"{tag}: post hoc file no longer starts with the lane rows")
            lost = set(os_["post_hoc_ok_row_sha256"]) - set(s["post_hoc_ok_row_sha256"])
            if lost:
                bad.append(f"{tag}: {len(lost)} successful row(s) removed or altered")
            was_pending = {tuple(k) for k in os_["pending"]}
            again = [k for k in s["pending"] if tuple(k) not in was_pending]
            if again:
                bad.append(f"{tag}: {len(again)} unit(s) that were finished are pending again")
    return bad


# ------------------------------------------------------------------------ audit
def build_audit(M, only: set[str] | None = None) -> dict:
    jrows = M.read_rows(M.REPO / M.JOURNAL)
    runs = [e for e in M.journal_summary(jrows) if e["run_id"] is not None]
    by_cell: dict[tuple, dict] = {}
    for r in jrows:
        if "batch" not in r:
            continue
        e = by_cell.setdefault((r.get("cell"), r.get("shard")),
                               {"launches": 0, "rows": 0, "ok": 0, "tokens": 0})
        e["launches"] += 1
        e["ok"] += r.get("new_ok") or 0
        e["rows"] += (r["new_rows"] if "new_rows" in r
                      else (r.get("new_ok") or 0) + (r.get("new_errors") or 0))
        e["tokens"] += r.get("batch_tokens") or 0
    zero = {"launches": 0, "rows": 0, "ok": 0, "tokens": 0}
    failures: list[str] = []

    def covered(cid: str, ts: str) -> bool:
        return any(e["started_utc"] and e["started_utc"] <= ts
                   and (e["ended_utc"] is None or ts <= e["ended_utc"])
                   and cid in (e["cells"] or []) for e in runs)

    state = M.window_state()
    stmts = _closed_intervals(M)
    inside = 0
    cells = []
    for cell in M.CELLS:
        if only is not None and cell["id"] not in only:
            continue
        if cell["kind"] == "vlm":
            rows = M.read_rows(M.REPO / _usage_file(M, cell))
            ok = [r for r in rows if r.get("status") == "ok"]
            j = by_cell.get((cell["id"], None), zero)
            e = {"id": cell["id"], "kind": "vlm", "usage_rows": len(rows),
                 "journal_rows": j["rows"], "ok_usage_rows": len(ok), "journal_ok": j["ok"],
                 "ok_tokens": sum(_tokens(r) for r in ok), "journal_tokens": j["tokens"],
                 "journal_launches": j["launches"],
                 "ok_rows_without_tokens": sum(1 for r in ok if _tokens(r) <= 0)}
            e["holds"] = (e["usage_rows"] == e["journal_rows"]
                          and e["ok_usage_rows"] == e["journal_ok"]
                          and e["ok_tokens"] == e["journal_tokens"]
                          and e["ok_rows_without_tokens"] == 0)
            if not e["holds"]:
                failures.append(f"{cell['id']}: usage file and journal disagree")
            cells.append(e)
            continue
        shards = []
        for i, n in cell["shards"]:
            tag = f"{i}/{n}"
            post = (M._post_hoc_rows(cell, i, n)
                    if (M.REPO / M.shard_file(cell, i, n)).is_file() else [])
            ok = [r for r in post if not M.is_error(r)]
            j = by_cell.get((cell["id"], tag), zero)
            units = [(r.get("seed"), r.get("episode", 0)) for r in ok]
            inside += sum(1 for r in ok if r.get("ts_utc")
                          and any(a < r["ts_utc"] < b for a, b in stmts))
            s = {"shard": tag, "post_hoc_rows": len(post), "journal_rows": j["rows"],
                 "post_hoc_ok": len(ok), "journal_ok": j["ok"],
                 "post_hoc_tokens": sum(_tokens(r) for r in post),
                 "journal_tokens": j["tokens"], "journal_launches": j["launches"],
                 "rows_without_timestamp": sum(1 for r in post if not r.get("ts_utc")),
                 "rows_outside_a_journalled_run": sum(
                     1 for r in post if r.get("ts_utc") and not covered(cell["id"], r["ts_utc"])),
                 "ok_rows_without_tokens": sum(1 for r in ok if _tokens(r) <= 0),
                 "units_successful_more_than_once": len(units) - len(set(units)),
                 "lane_prefix_intact": _lane_prefix_intact(M, cell, i, n)}
            s["holds"] = (s["post_hoc_rows"] == s["journal_rows"]
                          and s["post_hoc_ok"] == s["journal_ok"]
                          and s["post_hoc_tokens"] == s["journal_tokens"]
                          and s["rows_without_timestamp"] == 0
                          and s["rows_outside_a_journalled_run"] == 0
                          and s["ok_rows_without_tokens"] == 0
                          and s["units_successful_more_than_once"] == 0
                          and s["lane_prefix_intact"] is not False)
            if not s["holds"]:
                failures.append(f"{cell['id']} {tag}: shard file and journal disagree")
            shards.append(s)
        cells.append({"id": cell["id"], "kind": "agent", "shards": shards,
                      "holds": all(s["holds"] for s in shards)})
    # the journal against itself
    chain_breaks = out_of_order = 0
    cum: dict = {}
    last_ts: dict = {}
    for r in jrows:
        rid = r.get("run_id")
        if rid is None:
            continue
        if r.get("ts_utc"):
            out_of_order += int(r["ts_utc"] < last_ts.get(rid, ""))
            last_ts[rid] = r["ts_utc"]
        if "batch" in r:
            cum[rid] = cum.get(rid, 0) + (r.get("batch_tokens") or 0)
            chain_breaks += int(r.get("spent_tokens") != cum[rid])
        elif r.get("event") == "end":
            chain_breaks += int(r.get("spent_tokens") != cum.get(rid, 0))
    jr = {"rows": len(jrows), "runs": len(runs),
          "runs_without_end_row": [e["run_id"] for e in runs if not e["finished"]],
          "runs_over_a_cap": [e["run_id"] for e in runs
                              if e.get("overshoot_usd") or e.get("overshoot_tokens")],
          "spend_rows_not_the_running_sum": chain_breaks,
          "rows_out_of_time_order_within_a_run": out_of_order}
    jr["holds"] = not (jr["runs_without_end_row"] or chain_breaks or out_of_order)
    if not jr["holds"]:
        failures.append("journal: a run has no end row, or its spend column or its order breaks")
    tot = {"post_hoc_agent_rows": sum(s["post_hoc_rows"] for c in cells if c["kind"] == "agent"
                                      for s in c["shards"]),
           "post_hoc_agent_ok_rows": sum(s["post_hoc_ok"] for c in cells if c["kind"] == "agent"
                                         for s in c["shards"]),
           "post_hoc_usage_rows": sum(c["usage_rows"] for c in cells if c["kind"] == "vlm"),
           "post_hoc_ok_usage_rows": sum(c["ok_usage_rows"] for c in cells
                                         if c["kind"] == "vlm"),
           "units_checked": sum(len(c["shards"]) if c["kind"] == "agent" else 1 for c in cells),
           "units_holding": sum(sum(s["holds"] for s in c["shards"]) if c["kind"] == "agent"
                                else int(c["holds"]) for c in cells)}
    return {
        "schema": "malha.v22.missing_cells.measurement_audit/1",
        "generated_by": f"{SELF} audit",
        "what": ("Every post hoc row of the missing-cells resume against the run journal. "
                 f"Counts only; no loss, no contrast. docs/DECISIONS.md {DECISION}."),
        "cells": cells, "journal": jr, "totals": tot,
        "window_evidence": {
            "statements": state["statements"],
            "episodes": len(state["episodes"]),
            "conflicting_statements": sum(e["conflicting_statements"]
                                          for e in state["episodes"]),
            "post_hoc_ok_rows_stamped_inside_a_stated_closed_interval": inside,
            "note": ("reported, not gated: a request already in flight when a window closes "
                     "can be answered after the first refusal"),
        },
        "failures": failures, "holds": not failures,
        "limits": [
            ("two committed files are compared with each other; a row and a journal line "
             "written together by hand would pass. The check shows that no row was added, "
             "removed or re-tokened outside a journalled launch, not that the provider "
             "produced the row"),
            "usage rows of transcript requests carry no timestamp; they are counted, not dated",
            ("no trajectory is read: what stands behind a successful agent row is in "
             "`transcript_provenance` of PLAN.json"),
        ],
    }


def _closed_intervals(M) -> list[tuple[str, str]]:
    """(statement time, earliest stated reset) of every committed statement."""
    out = []
    for _src, r in M._agent_shard_rows():
        if M.is_error(r) and r.get("error_kind") == "quota":
            h = M.parse_reset_hint(r.get("error"))
            if h:
                out.append((r["ts_utc"], M._iso(M._epoch(r["ts_utc"]) + h["resets_in_s"]
                                                - h["resolution_s"])))
    for r in M.read_rows(M.REPO / M.JOURNAL):
        if r.get("probe_reset_hint") and r.get("ts_utc") and "probe_http" in r:
            h, _ = M.refine_with_retry_after(r["probe_reset_hint"], r.get("probe_rate_headers"))
            out.append((r["ts_utc"], M._iso(M._epoch(r["ts_utc"]) + h["resets_in_s"]
                                            - h["resolution_s"])))
    return out


# --------------------------------------------------------------------- controls
ACCOUNT = "acct-CONTROLONLY00"  # a made-up identifier: must never reach the journal
WEEKLY = (f"HTTP 429: OpenCode Go usage limit reached (weekly, resets in 4d 19h). "
          f"Turn on Extra Usage at https://x/console/{ACCOUNT}/go.")
T_STATED = "2026-01-05T00:00:00Z"   # when the sandbox provider "spoke"; not a real event
T_INSIDE = "2026-01-06T00:00:00Z"   # inside the stated weekly window
T_AFTER_SHORT = "2026-01-05T06:00:00Z"  # after a 5-hour statement expires, weekly still closed
T_AFTER = "2026-01-12T00:00:00Z"    # after the stated weekly reset


class Sandbox:
    """A temporary tree with one open agent cell, a stub launcher that writes
    rows the way the runner does, and a stub probe. Counts what was called."""

    def __init__(self, root: Path):
        self.M = load_guard("_malha_mc_controller_sandbox")
        self.M.REPO = root
        self.root = root
        self.cell = next(c for c in self.M.CELLS
                         if c["id"].endswith("v22_subtle/noisy_scan/agent_v2_fixed+glm-flash"))
        self.only = {self.cell["id"]}
        ref = root / self.M.REFERENCE_SHARDS[self.cell["reference"]]
        ref.mkdir(parents=True)
        (ref / "shard-00-of-01.jsonl").write_text("".join(
            json.dumps({"seed": 601 + i, "episode": 0, "prompt_tokens": 900,
                        "completion_tokens": 100, "cost_usd": 0.10, "model": "prov/m",
                        "api_base_url": "http://x"}) + "\n" for i in range(3)))
        self.pool = root / "results/v22/pool/subtle/noisy_scan/seed701"
        self.pool.mkdir(parents=True)
        self.launches: list = []
        self.probes: list = []
        self.sleeps: list = []
        self.row_for = lambda seed, k: {"prompt_tokens": 900, "completion_tokens": 100,
                                        "cost_usd": 0.10, "family": "glm-flash"}
        self.rc_for = lambda k: 0
        self.answers: list = []

    def launch(self, argv):
        M = self.M
        out = M.REPO / argv[argv.index("--out") + 1]
        i, n = (int(x) for x in argv[argv.index("--shard") + 1].split("/"))
        batch = int(argv[argv.index("--max-jobs") + 1])
        done = {r["seed"] for r in M.read_rows(out) if not M.is_error(r)}
        todo = [s for s in M.shard_seeds(list(range(701, 731)), i, n) if s not in done][:batch]
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a") as f:
            for s in todo:
                f.write(json.dumps({"seed": s, "episode": 0,
                                    "ts_utc": time.strftime(M.TS_FMT, time.gmtime()),
                                    **self.row_for(s, len(self.launches))}) + "\n")
        self.launches.append(argv)
        return self.rc_for(len(self.launches))

    def probe(self, model, url):
        self.probes.append(model)
        return self.answers.pop(0)

    def args(self, **kw):
        base = {"cells": self.cell["id"], "max_usd": 10, "max_tokens": None, "batch": 4,
                "workers": 1, "dry_run": False, "no_probe": False, "retry_nonprovider": False,
                "overload_rechecks": 2, "ignore_window_statement": False}
        return argparse.Namespace(**{**base, **kw})

    def state_weekly(self, also_short_after: bool = False) -> None:
        """Journal rows as a refused probe leaves them: the weekly window stated
        closed at T_STATED; optionally a 5-hour statement one minute later."""
        rows = [{"event": "window_probe", "probe_http": 429, "probe_kind": "usage_window",
                 "probe_model": "prov/m", "ts_utc": T_STATED,
                 "probe_reset_hint": self.M.parse_reset_hint(WEEKLY)}]
        if also_short_after:
            rows.append({"event": "window_probe", "probe_http": 429,
                         "probe_kind": "usage_window", "probe_model": "prov/m",
                         "ts_utc": "2026-01-05T00:01:00Z",
                         "probe_reset_hint": {"window": "5-hour", "resets_in": "2h",
                                              "resets_in_s": 7200, "resolution_s": 3600}})
        p = self.root / self.M.JOURNAL
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")

    def snapshot(self) -> dict:
        return {str(f.relative_to(self.root)): _sha(f.read_bytes())
                for f in sorted(self.root.rglob("*")) if f.is_file()}

    def journal_rows(self) -> int:
        return len(self.M.read_rows(self.root / self.M.JOURNAL))

    def observe(self, fn) -> dict:
        """Run `fn` (returns an exit code) and report what it did to the tree."""
        before, j0 = self.snapshot(), self.journal_rows()
        l0, p0, s0 = len(self.launches), len(self.probes), len(self.sleeps)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = fn()
        after = self.snapshot()
        return {"exit": code, "launches": len(self.launches) - l0,
                "probes": len(self.probes) - p0, "sleeps": len(self.sleeps) - s0,
                "journal_rows_written": self.journal_rows() - j0,
                "files_changed": sum(1 for k in set(before) | set(after)
                                     if before.get(k) != after.get(k)),
                "account_id_in_tree": any(ACCOUNT.encode() in (self.root / k).read_bytes()
                                          for k in after if M_JOURNAL_NAME in k),
                "_out": buf.getvalue()}


M_JOURNAL_NAME = "run_journal"
OK_ANSWER = {"http": 200, "kind": "ok", "reset_hint": None, "attempts": 1, "rate_headers": {}}


def _epoch_of(sb: Sandbox, ts: str):
    return lambda: sb.M._epoch(ts)


def _run(sb: Sandbox, now: str | None = None, **kw):
    kwargs = {"now": _epoch_of(sb, now)} if now else {}
    return lambda: sb.M.cmd_run(sb.args(**kw), launch=sb.launch, probe_fn=sb.probe, **kwargs)


def run_controls() -> list[dict]:
    """Each control in a fresh temporary tree. `expect` is what the guard has
    to do; `observed` is what it did; `holds` is their agreement on every
    expected field."""
    out: list[dict] = []
    saved = os.environ.get("OPENCODE_API_KEY")

    def control(cid: str, kind: str, what: str, expect: dict, body) -> None:
        with tempfile.TemporaryDirectory(prefix="mc_control_") as d:
            sb = Sandbox(Path(d))
            os.environ[sb.M.KEY_ENV] = "control-not-a-key"
            try:
                obs = body(sb)
            finally:
                if saved is None:
                    os.environ.pop(sb.M.KEY_ENV, None)
                else:
                    os.environ[sb.M.KEY_ENV] = saved
        text = obs.pop("_out", "")
        if "says" in expect:
            obs["says"] = expect["says"] if expect["says"] in text else None
        obs = {k: obs[k] for k in expect}
        out.append({"id": cid, "kind": kind, "what": what, "expect": expect, "observed": obs,
                    "holds": obs == expect})

    nothing = {"launches": 0, "probes": 0, "journal_rows_written": 0, "files_changed": 0}

    control("dry_run_sends_and_writes_nothing", "negative",
            "a dry run with a budget that admits everything",
            {"exit": 0, **nothing}, lambda sb: sb.observe(_run(sb, dry_run=True)))
    control("dry_run_reports_a_cap_that_admits_nothing", "negative",
            "a dry run whose token cap is below one unit at the reference maximum",
            {"exit": 0, **nothing, "says": "cap_admits_0_of_"},
            lambda sb: sb.observe(_run(sb, dry_run=True, max_usd=None, max_tokens=10)))

    def closed_dry(sb):
        sb.state_weekly()
        return sb.observe(_run(sb, now=T_INSIDE, dry_run=True))
    control("dry_run_inside_a_stated_closed_window_says_so", "negative",
            "a dry run while the last committed statement says the weekly window is closed",
            {"exit": 0, **nothing, "says": '"refuses_a_real_run": true'}, closed_dry)

    control("run_without_a_budget_is_refused", "negative", "a real run with no cap",
            {"exit": 2, **nothing},
            lambda sb: sb.observe(_run(sb, max_usd=None, max_tokens=None)))

    def no_key(sb):
        os.environ.pop(sb.M.KEY_ENV, None)
        return sb.observe(_run(sb))
    control("run_without_the_credential_is_refused", "negative",
            "a real run with the credential absent from the environment",
            {"exit": 2, **nothing}, no_key)

    def no_pool(sb):
        sb.pool.rmdir()
        return sb.observe(_run(sb))
    control("run_without_the_pool_is_refused", "negative",
            "a real run when the pool worlds of the cell are not on disk",
            {"exit": 2, **nothing}, no_pool)

    def closed_run(sb):
        sb.state_weekly()
        sb.answers = [OK_ANSWER]
        return sb.observe(_run(sb, now=T_INSIDE))
    control("run_inside_a_stated_closed_window_sends_nothing", "negative",
            "a real run while the last committed statement says the weekly window is closed",
            {"exit": 75, **nothing, "says": "refused_by_window_statement"}, closed_run)

    def short_after(sb):
        sb.state_weekly(also_short_after=True)
        sb.answers = [OK_ANSWER]
        return sb.observe(_run(sb, now=T_AFTER_SHORT))
    control("a_later_short_window_statement_does_not_hide_the_weekly_one", "negative",
            "a real run after a later 5-hour statement has expired, the weekly one has not",
            {"exit": 75, **nothing, "says": '"window": "weekly"'}, short_after)

    def wait_bound(sb):
        sb.state_weekly()
        a = argparse.Namespace(cells=sb.cell["id"], probe=True, now=T_INSIDE, wait_max_min=0)
        return sb.observe(lambda: sb.M.cmd_window(
            a, probe_fn=sb.probe, sleep=lambda s: sb.sleeps.append(s)))
    control("window_probe_past_the_wait_bound_asks_nothing", "negative",
            "`window --probe --wait-max-min 0` inside a stated closed window",
            {"exit": 75, **nothing, "sleeps": 0}, wait_bound)

    def probe_closed(sb):
        sb.answers = [{"http": 429, "kind": "usage_window",
                       "reset_hint": sb.M.parse_reset_hint(WEEKLY), "attempts": 1,
                       "rate_headers": {}}]
        return sb.observe(_run(sb))
    control("a_refused_probe_stops_before_any_launch", "negative",
            "a real run whose first probe is refused with a usage-window 429",
            {"exit": 75, "launches": 0, "probes": 1, "account_id_in_tree": False}, probe_closed)

    def window_429(sb):
        sb.answers = [OK_ANSWER, OK_ANSWER]
        sb.row_for = lambda seed, k: {"error": WEEKLY, "error_kind": "quota"}
        sb.rc_for = lambda k: sb.M.EXIT_QUOTA
        return sb.observe(_run(sb))
    control("a_usage_window_429_is_not_asked_about_again", "negative",
            "a launch that ends on 429 rows naming the weekly window",
            {"exit": 75, "launches": 1, "probes": 1, "account_id_in_tree": False}, window_429)

    def positive(sb):
        sb.answers = [OK_ANSWER]
        obs = sb.observe(_run(sb, batch=30))
        aud = build_audit(sb.M, sb.only)
        obs["audit_holds"] = aud["holds"]
        obs["post_hoc_ok_rows"] = aud["totals"]["post_hoc_agent_ok_rows"]
        obs["resume_violations"] = len(
            verify_resume(sb.M, build_manifest(sb.M, sb.only), sb.only))
        return obs
    control("positive_a_journalled_stub_run_passes_audit_and_manifest", "positive",
            "a stub run that finishes the cell through the guard",
            {"exit": 0, "probes": 1, "audit_holds": True, "post_hoc_ok_rows": 30,
             "resume_violations": 0}, positive)

    def expired(sb):
        sb.state_weekly()
        sb.answers = [OK_ANSWER]
        return sb.observe(_run(sb, now=T_AFTER, batch=30))
    control("positive_an_expired_statement_does_not_refuse", "positive",
            "a real stub run after the stated weekly reset",
            {"exit": 0, "probes": 1}, expired)

    def tampered(mutate, with_manifest=False):
        def body(sb):
            sb.answers = [OK_ANSWER]
            sb.observe(_run(sb, batch=30))
            old = build_manifest(sb.M, sb.only)
            mutate(sb)
            aud = build_audit(sb.M, sb.only)
            return {"audit_holds": aud["holds"],
                    "resume_violations_found": bool(verify_resume(sb.M, old, sb.only))
                    if with_manifest else None}
        return body

    def shard0(sb) -> Path:
        i, n = sb.cell["shards"][0]
        return sb.root / sb.M.shard_file(sb.cell, i, n)

    def add_row(sb):
        with shard0(sb).open("a") as f:
            f.write(json.dumps({"seed": 999, "episode": 0, "ts_utc": T_STATED,
                                "prompt_tokens": 1, "completion_tokens": 1}) + "\n")
    control("audit_catches_a_row_no_launch_wrote", "negative",
            "a successful-looking row appended to a shard file outside the guard",
            {"audit_holds": False}, tampered(add_row))

    def retoken(sb):
        p = shard0(sb)
        rows = sb.M.read_rows(p)
        rows[0]["completion_tokens"] += 1
        p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    control("audit_and_manifest_catch_an_edited_row", "negative",
            "the token count of one successful row changed after the run",
            {"audit_holds": False, "resume_violations_found": True}, tampered(retoken, True))

    def drop_row(sb):
        p = shard0(sb)
        p.write_text("".join(json.dumps(r) + "\n" for r in sb.M.read_rows(p)[:-1]))
    control("audit_and_manifest_catch_a_removed_row", "negative",
            "one successful row removed after the run",
            {"audit_holds": False, "resume_violations_found": True}, tampered(drop_row, True))

    def cut_journal(sb):
        p = sb.root / sb.M.JOURNAL
        p.write_text("".join(p.read_text().splitlines(keepends=True)[:-1]))
    control("audit_and_manifest_catch_a_truncated_journal", "negative",
            "the `end` row of the run removed from the journal",
            {"audit_holds": False, "resume_violations_found": True}, tampered(cut_journal, True))
    return out


def build_controls() -> dict:
    cs = run_controls()
    return {
        "schema": "malha.v22.missing_cells.negative_controls/1",
        "generated_by": f"{SELF} controls",
        "what": ("The missing-cells guard and its two checks, run in a temporary tree against "
                 "stub launchers and stub probes. No provider request, no credential, no pool. "
                 "The observations are of stubs: they say what the code does, never what the "
                 f"provider does. Times in the scenarios are made up. docs/DECISIONS.md "
                 f"{DECISION}."),
        "provider_requests_sent": 0,
        "controls": cs,
        "totals": {"controls": len(cs),
                   "negative": sum(c["kind"] == "negative" for c in cs),
                   "positive": sum(c["kind"] == "positive" for c in cs),
                   "holding": sum(c["holds"] for c in cs)},
        "holds": all(c["holds"] for c in cs),
    }


# -------------------------------------------------------------------------- doc
def render_doc(man: dict, aud: dict, con: dict) -> str:
    b = man["window"]["binding"]
    j = man["journal"]
    o = [
        "# v2.2 missing cells: controller checks",
        "",
        (f"Generated by `{SELF} all` from committed files and from stub runs in a temporary "
         f"tree (docs/DECISIONS.md {DECISION}). No model call, no credential. No count here is "
         "a measurement of an agent or of the provider, and nothing here enters a table, a "
         "contrast or the paper. `all --check` exits 1 when this page or one of its three "
         "files is stale or does not hold."),
        "",
        "## What a resume starts from",
        "",
        (f"`results/v22/missing_cells/{MANIFEST_NAME}`. The journal has {j['rows']} rows in "
         f"{j['runs']} runs"
         + (f"; runs with no `end` row: {', '.join(j['unfinished_runs'])}"
            if j["unfinished_runs"] else "; every run has an `end` row")
         + (f". The statement that binds a launch names the `{b['window']}` window and puts "
            f"its reset between {b['reset_earliest_utc']} and {b['reset_latest_utc']} (stated "
            f"{b['ts_utc']}); it is the provider's statement, not a measurement."
            if b else ". No committed statement binds a launch.")),
        "",
        "| cell | status | done | planned | pending units listed | successful post hoc rows digested |",
        "|---|---|---|---|---|---|",
    ]
    for c in man["cells"]:
        if c["kind"] == "vlm":
            pend, dig = c["missing"], f"{c['ok_usage_rows']} (file digest)"
        else:
            pend = sum(len(s["pending"]) for s in c["shards"])
            dig = str(sum(len(s["post_hoc_ok_row_sha256"]) for s in c["shards"]))
        o.append(f"| `{c['id']}` | {c['status'].replace('_', ' ')} | {c['ok']} | "
                 f"{c['planned']} | {pend} | {dig} |")
    o += [
        "",
        ("`manifest --against-rev <REV>` compares the manifest committed at `<REV>` with the "
         "tree and exits 1 when the journal or a usage file no longer starts with the bytes it "
         "had, a successful row is gone or altered, a sealed lane file differs, or a finished "
         "unit is pending again. It is the check to run after any resume, before the new rows "
         "are read."),
        "",
        "## Every post hoc row against the journal",
        "",
        (f"`results/v22/missing_cells/{AUDIT_NAME}`. "
         f"{aud['totals']['units_holding']} of {aud['totals']['units_checked']} shard and "
         f"transcript files agree with the journal on rows, successful rows and tokens "
         f"({aud['totals']['post_hoc_agent_rows']} post hoc agent rows, "
         f"{aud['totals']['post_hoc_agent_ok_rows']} of them successful; "
         f"{aud['totals']['post_hoc_usage_rows']} usage rows, "
         f"{aud['totals']['post_hoc_ok_usage_rows']} successful). "
         f"Spend rows that are not the running sum of their run: "
         f"{aud['journal']['spend_rows_not_the_running_sum']}. "
         f"Rows out of time order within a run: "
         f"{aud['journal']['rows_out_of_time_order_within_a_run']}. "
         + ("The audit holds." if aud["holds"] else
            "**The audit does not hold:** " + "; ".join(aud["failures"]) + ".")),
        "",
        "| cell | shard | rows file / journal | successful file / journal | tokens file / journal | outside a run | holds |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in aud["cells"]:
        if c["kind"] == "vlm":
            o.append(f"| `{c['id']}` | usage file | {c['usage_rows']} / {c['journal_rows']} | "
                     f"{c['ok_usage_rows']} / {c['journal_ok']} | {c['ok_tokens']} / "
                     f"{c['journal_tokens']} | not dated | {'yes' if c['holds'] else 'NO'} |")
            continue
        for s in c["shards"]:
            o.append(f"| `{c['id']}` | {s['shard']} | {s['post_hoc_rows']} / "
                     f"{s['journal_rows']} | {s['post_hoc_ok']} / {s['journal_ok']} | "
                     f"{s['post_hoc_tokens']} / {s['journal_tokens']} | "
                     f"{s['rows_outside_a_journalled_run']} | "
                     f"{'yes' if s['holds'] else 'NO'} |")
    we = aud["window_evidence"]
    o += [
        "",
        (f"The {we['statements']} committed provider statements form {we['episodes']} window "
         f"episodes with {we['conflicting_statements']} conflicting statements. Successful "
         "post hoc rows stamped inside an interval a statement called closed: "
         f"{we['post_hoc_ok_rows_stamped_inside_a_stated_closed_interval']} "
         f"({we['note']})."),
        "",
        *[f"- {x[0].upper() + x[1:]}." for x in aud["limits"]],
        "",
        "## Negative controls",
        "",
        (f"`results/v22/missing_cells/{CONTROLS_NAME}`. {con['totals']['holding']} of "
         f"{con['totals']['controls']} controls hold ({con['totals']['negative']} negative, "
         f"{con['totals']['positive']} positive). Provider requests sent: "
         f"{con['provider_requests_sent']}. Every control runs in a fresh temporary tree with "
         "a stub launcher and a stub probe; the times in the scenarios are made up. A control "
         "that holds says the code refused; it says nothing about the provider."),
        "",
        "| control | kind | scenario | expected | holds |",
        "|---|---|---|---|---|",
    ]
    for c in con["controls"]:
        exp = ", ".join(f"{k}={json.dumps(v)}" for k, v in c["expect"].items()).replace("|", "/")
        o.append(f"| `{c['id']}` | {c['kind']} | {c['what']} | `{exp}` | "
                 f"{'yes' if c['holds'] else 'NO'} |")
    o += [
        "",
        "## What this does not show",
        "",
        "- No open cell was advanced and no provider request was sent to produce this page.",
        ("- The refusal inside a stated closed window has run only against stubs and against "
         "the committed statement; it has not met a real reset."),
        ("- The audit and the manifest compare committed files with each other. They do not "
         "authenticate a row against the provider."),
        "",
    ]
    return "\n".join(o)


# -------------------------------------------------------------------------- cli
def _dump(obj: dict) -> str:
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def _emit(M, rel: Path, text: str, check: bool) -> bool:
    """Write, or with `check` report whether the committed file is current."""
    p = M.REPO / rel
    if check:
        ok = p.is_file() and p.read_text() == text
        if not ok:
            print(f"stale: {rel} - rerun `{SELF} all`")
        return ok
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["manifest", "audit", "controls", "all"])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--against", default=None, help="an earlier RESUME_MANIFEST.json")
    ap.add_argument("--against-rev", default=None,
                    help="git revision whose committed manifest the tree is compared with")
    a = ap.parse_args(argv)
    M = load_guard()
    out = M.OUT_DIR
    if a.cmd == "manifest" and (a.against or a.against_rev):
        if a.against:
            old = json.loads(Path(a.against).read_text())
        else:
            r = subprocess.run(["git", "-C", str(M.REPO), "show",
                                f"{a.against_rev}:{out / MANIFEST_NAME}"],
                               capture_output=True, text=True, check=False)
            if r.returncode != 0:
                print(f"no manifest at {a.against_rev}: nothing compared", file=sys.stderr)
                return 2
            old = json.loads(r.stdout)
        bad = verify_resume(M, old)
        print(json.dumps({"violations": bad, "holds": not bad}, indent=1))
        return 1 if bad else 0
    ok = holds = True
    man = aud = con = None
    if a.cmd in ("manifest", "all"):
        man = build_manifest(M)
        ok &= _emit(M, out / MANIFEST_NAME, _dump(man), a.check)
    if a.cmd in ("audit", "all"):
        aud = build_audit(M)
        ok &= _emit(M, out / AUDIT_NAME, _dump(aud), a.check)
        holds &= aud["holds"]
        for f in aud["failures"]:
            print("audit:", f, file=sys.stderr)
    if a.cmd in ("controls", "all"):
        con = build_controls()
        ok &= _emit(M, out / CONTROLS_NAME, _dump(con), a.check)
        holds &= con["holds"]
        for c in con["controls"]:
            if not c["holds"]:
                print(f"control {c['id']}: expected {c['expect']}, observed {c['observed']}",
                      file=sys.stderr)
    if a.cmd == "all":
        ok &= _emit(M, DOC, render_doc(man, aud, con), a.check)
    print(json.dumps({"current" if a.check else "written": bool(ok), "holds": bool(holds)}))
    return 0 if ok and holds else 1


if __name__ == "__main__":
    sys.exit(main())
