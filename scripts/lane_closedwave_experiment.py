"""The exact current-byte closed-wave lane-check experiment runner (D270).

    uv run python scripts/lane_closedwave_experiment.py plan --wave w17
    uv run python scripts/lane_closedwave_experiment.py run --wave w17 \
        --receipt-commit <commit> --closed-head <commit> --write --merge

D263 can say when the premises of a closed-wave experiment hold. This runner is the
narrow execution boundary for those premises: it validates the candidate receipt-commit/
closed-head pair, runs only targets whose recipe and entry-program blobs are still the
bytes of this checkout, verifies that the returned D202 record is exactly the selected
shard, writes that record only when asked, and never edits the lane-tier table. A
`holds_at_both` row can make the existing static gate demand a later manual table edit;
it never promotes a target here. A flip or failure row is experiment evidence too and is
written with the same care.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D270"
LANE = "closedwave-currentbyte-experiment-completion"
DEFAULT_WAVE = "w17"
PLAN_SCHEMA = "malha-lane-closedwave-currentbyte-plan/1"
RUN_SCHEMA = "malha-lane-closedwave-currentbyte-run/1"
OK, REFUSED = 0, 2
WATCHED_SOURCE_FILES = ("Makefile", "scripts/lane_check_tier.py")
NON_PROMOTION = (
    "the runner writes only the D202 experiment record when --write is given; it does not edit "
    "the lane-tier table, a worker-only justification, a placement, a frozen file or a scientific result"
)


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


cr = _load("scripts/lane_closedwave_readiness.py", "_lane_closedwave_experiment_readiness")
lt = cr.lt


class WriteRefusal(Exception):
    """The experiment record cannot be written without destroying or inventing evidence."""


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str | None:
    return sha256_bytes(path.read_bytes()) if path.is_file() else None


def watched_source_hashes(root: Path = ROOT) -> dict[str, str | None]:
    return {rel: file_sha256(root / rel) for rel in WATCHED_SOURCE_FILES}


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    tmp.write_text(text)
    os.replace(tmp, path)


def target_states(scan: dict) -> dict[str, str]:
    return {t["target"]: t["state"] for t in scan.get("targets", [])}


def selected_by_state(scan: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for target, state in target_states(scan).items():
        out.setdefault(state, []).append(target)
    return {k: sorted(v) for k, v in sorted(out.items())}


def closed_head_byte_problems(scan: dict, pair: dict | None, ready: list[str],
                              root: Path = ROOT) -> dict[str, dict]:
    """Refuse a pair whose two commits carry different entry-program bytes.

    D202/D263 applicability is anchored at the receipt commit. That is enough for programs
    outside `results/ci/`, because a valid pair has identical contents there. Three debt
    targets enter through files inside `results/ci/`, which the closing commits are allowed
    to change. The runner therefore adds the missing pair-internal comparison before it
    calls those bytes current-byte evidence.
    """
    if not pair or not pair.get("valid"):
        return {}
    rows = {t.get("target"): t for t in scan.get("targets", [])}
    bad = {}
    for target in ready:
        facts = rows.get(target, {}).get("current_byte_facts") or {}
        programs = []
        for p in facts.get("program_bytes", []):
            path = p.get("path")
            receipt_blob = p.get("receipt_commit_blob")
            closed_blob = cr.cd.blob_at(pair["closed_head"], path, root) if path else None
            programs.append({"path": path, "receipt_commit_blob": receipt_blob,
                             "closed_head_blob": closed_blob,
                             "same_bytes_in_pair": bool(receipt_blob and closed_blob == receipt_blob)})
        if not programs or not all(p["same_bytes_in_pair"] for p in programs):
            bad[target] = {"target": target,
                           "problem": "entry_program_blob_differs_inside_candidate_pair",
                           "program_bytes": programs}
    return bad


def evaluate(wave: str = DEFAULT_WAVE, receipt_commit: str | None = None,
             closed_head: str | None = None, root: Path = ROOT) -> dict:
    """The runner's execution plan. Zero exit in `plan` means evaluation completed."""
    scan = cr.scan(wave, receipt_commit, closed_head, root)
    states = selected_by_state(scan)
    scan_ready = list(states.get("ready_to_run_closed_wave_experiment", []))
    pair = scan.get("candidate_pair")
    pair_byte_problems = closed_head_byte_problems(scan, pair, scan_ready, root)
    ready = [t for t in scan_ready if t not in pair_byte_problems]
    if pair_byte_problems:
        states["ready_to_run_closed_wave_experiment"] = ready
        states["blocked_entry_program_differs_inside_candidate_pair"] = sorted(pair_byte_problems)
    premise_failures = []
    if scan.get("scan_input_problems"):
        premise_failures.extend(scan["scan_input_problems"])
    if scan.get("false_promotions"):
        premise_failures.append(
            "a closed-head row has no current-byte hold: repair that false promotion before running anything")
    if pair is None:
        premise_failures.append("no receipt-commit/closed-head pair is visible or supplied")
    elif not pair.get("valid"):
        premise_failures.extend("candidate pair: " + p for p in pair.get("problems", []))
    if pair and pair.get("valid") and not ready:
        premise_failures.append("no debt target is ready_to_run_closed_wave_experiment for this pair")
    if scan_ready and not ready:
        premise_failures.append(
            "every scan-ready target has different entry-program bytes inside the candidate pair")
    runnable = bool(pair and pair.get("valid") and ready and not scan.get("scan_input_problems")
                    and not scan.get("false_promotions"))
    command = None
    if runnable:
        command = ("make lane-closedwave-experiment "
                   f"CLOSEDWAVE_WAVE={wave} RECEIPT_COMMIT={pair['receipt_commit']} "
                   f"CLOSED_HEAD={pair['closed_head']}")
    return {"schema": PLAN_SCHEMA, "decision": DECISION, "lane": LANE, "wave": wave,
            "what": ("the exact execution plan for a closed-wave current-entry-byte lane-check experiment; "
                     "not experiment evidence and not a promotion"),
            "evaluated_at_head": (cr.git_text(["rev-parse", "HEAD"], root) or "").strip(),
            "scan": scan,
            "target_states": states,
            "scan_ready_targets_before_pair_internal_byte_check": scan_ready,
            "pair_internal_byte_problems": pair_byte_problems,
            "ready_targets": ready,
            "premise_failures": premise_failures,
            "runnable": runnable,
            "exact_command": command,
            "execution_contract": [
                "the candidate pair must validate before any check process starts",
                "only targets in ready_to_run_closed_wave_experiment are selected",
                "an entry program inside results/ci must also be the same blob at both candidate commits",
                "the D202 experiment runs in the two scratch clones, never in this working tree",
                "the returned record must name the validated commits and exactly the selected targets",
                "current-byte applicability is recomputed after the run and before any write",
                "--write preserves an existing shard only through the D202 merge rules",
                "no verdict, including holds_at_both, edits a placement or worker-only justification"],
            "non_promotion": NON_PROMOTION}


def returned_record_problems(rec: dict, pair: dict, selected: list[str]) -> list[str]:
    """The runner accepts only the exact shard of the validated pair it asked for."""
    bad = []
    if not isinstance(rec, dict):
        return ["the experiment function did not return a record"]
    if rec.get("schema") != lt.SCHEMA_EXPERIMENT:
        bad.append("the returned record is not a D202 lane-check experiment record")
    for key in ("receipt_commit", "closed_head"):
        if rec.get(key) != pair.get(key):
            bad.append(f"the returned record's {key} is not the validated {key}")
    if rec.get("closed_head_descends_from_receipt_commit") is not True:
        bad.append("the returned record does not carry the ancestry premise")
    if rec.get("same_contents_outside_results_ci") is not True:
        bad.append("the returned record does not carry the same-contents-outside-results/ci premise")
    rows = rec.get("targets")
    if not isinstance(rows, list):
        bad.append("the returned record has no target row list")
        rows = []
    names = [r.get("target") for r in rows if isinstance(r, dict)]
    if len(names) != len(set(names)):
        bad.append("the returned record names a target twice")
    if sorted(names) != sorted(selected):
        bad.append("the returned record is not exactly the selected target shard")
    selected_record = rec.get("targets_selected")
    if selected_record is not None and sorted(selected_record) != sorted(selected):
        bad.append("the returned record's targets_selected is not exactly the selected shard")
    return sorted(set(bad))


def write_experiment_record(rec: dict, root: Path = ROOT, merge: bool = False) -> dict:
    out = root / lt.OUT_DIR / lt.experiment_name(rec)
    action = "written"
    final = rec
    if out.is_file():
        old = json.loads(out.read_text())
        if old == rec:
            action = "already_present_identical"
        elif merge:
            try:
                final = lt.merge_experiment_records(old, rec)
            except ValueError as e:
                raise WriteRefusal(f"existing shard could not be merged: {e}") from e
            action = "merged_into_existing_record"
        else:
            raise WriteRefusal(
                f"{out.relative_to(root)} exists; pass --merge only if this is another shard of the same pair")
    if action != "already_present_identical":
        atomic_write(out, lt.dumps(final))
    return {"path": str(out.relative_to(root)), "action": action,
            "sha256": sha256_bytes(out.read_bytes()), "merged_from_runs": len(final.get("merged_from_runs", []))}


def post_run_byte_problems(pair: dict, selected: list[str], root: Path = ROOT) -> dict[str, dict]:
    """Current bytes can move during a minutes-long experiment; recheck before writing."""
    stale = {}
    for target in selected:
        facts = cr.current_byte_facts(target, pair["receipt_commit"], root)
        if not facts["applicable_to_current_entry_bytes"]:
            stale[target] = facts
    return stale


def execute(wave: str = DEFAULT_WAVE, receipt_commit: str | None = None,
            closed_head: str | None = None, *, write: bool = False, merge: bool = False,
            root: Path = ROOT, experiment_fn=None) -> tuple[dict, int]:
    plan = evaluate(wave, receipt_commit, closed_head, root)
    before = watched_source_hashes(root)
    execution = {"requested_write": write, "requested_merge": merge, "ran": False,
                 "watched_source_files_before": before,
                 "promotion_action_taken": "none", "verdicts": {}, "problems": []}
    result = {"schema": RUN_SCHEMA, "decision": DECISION, "lane": LANE, "wave": wave,
              "what": ("the execution record of the exact closed-wave current-byte runner; a zero exit "
                       "means the experiment process ran and its record passed shape/byte guards, not that "
                       "any target held or was promoted"),
              "plan": plan, "execution": execution, "non_promotion": NON_PROMOTION}
    if not plan["runnable"]:
        execution["problems"] = list(plan["premise_failures"])
        execution["watched_source_files_after"] = watched_source_hashes(root)
        return result, REFUSED

    pair = plan["scan"]["candidate_pair"]
    selected = list(plan["ready_targets"])
    experiment_fn = experiment_fn or lt.experiment
    progress: list[str] = []
    try:
        rec = experiment_fn(pair["receipt_commit"], pair["closed_head"], root=root,
                            only=selected, out=progress.append)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        # The operator gets a machine-readable refusal, not a half-written artifact.
        execution["problems"].append(f"the D202 experiment raised {type(e).__name__}: {e}")
        execution["progress"] = progress
        execution["watched_source_files_after"] = watched_source_hashes(root)
        return result, REFUSED
    execution["ran"] = True
    execution["progress"] = progress
    execution["problems"].extend(returned_record_problems(rec, pair, selected))
    stale = post_run_byte_problems(pair, selected, root)
    if stale:
        execution["problems"].append(
            "current entry bytes moved during the experiment: " + ", ".join(sorted(stale)))
        execution["post_run_stale_byte_facts"] = stale
    returned_rows = rec.get("targets", []) if isinstance(rec, dict) else []
    execution["verdicts"] = {r.get("target"): r.get("verdict") for r in returned_rows
                             if isinstance(r, dict)}
    execution["holds_at_both"] = sorted(t for t, v in execution["verdicts"].items() if v == "holds_at_both")
    execution["negative_or_flip_rows"] = sorted(t for t, v in execution["verdicts"].items()
                                                if v != "holds_at_both")
    if not execution["problems"] and write:
        try:
            execution["written_record"] = write_experiment_record(rec, root, merge)
        except (WriteRefusal, json.JSONDecodeError) as e:
            execution["problems"].append(f"experiment record write refused: {e}")
    elif write and execution["problems"]:
        execution["written_record"] = None
    else:
        execution["written_record"] = None if write else "not_requested"
    after = watched_source_hashes(root)
    execution["watched_source_files_after"] = after
    execution["watched_source_files_unchanged"] = before == after
    if before != after:
        execution["problems"].append("a watched lane-tier source file changed during the experiment")
    execution["manual_next_step_if_holds"] = (
        "for each holds_at_both row, a later deliberate source edit may move only that row to "
        "closed_head_tier and remove only that row's worker-only justification; this runner does neither")
    return result, REFUSED if execution["problems"] else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("plan", "run"))
    ap.add_argument("--wave", default=DEFAULT_WAVE)
    ap.add_argument("--receipt-commit")
    ap.add_argument("--closed-head")
    ap.add_argument("--write", action="store_true", help="run: write the D202 experiment record")
    ap.add_argument("--merge", action="store_true", help="run --write: merge into an existing same-pair shard")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        rec = evaluate(a.wave, a.receipt_commit, a.closed_head, ROOT)
        print(dumps(rec), end="")
        return REFUSED if rec["scan"]["scan_input_problems"] else OK
    rec, rc = execute(a.wave, a.receipt_commit, a.closed_head, write=a.write, merge=a.merge, root=ROOT)
    print(dumps(rec), end="")
    return rc


if __name__ == "__main__":
    sys.exit(main())
