"""A machine-visible activation assessment for the closed-wave experiment runner (D281).

    uv run python scripts/lane_closedwave_activation.py build   # write the current assessment
    uv run python scripts/lane_closedwave_activation.py check   # byte-check it; write nothing
    uv run python scripts/lane_closedwave_activation.py scan    # print the assessment; write nothing

D274's runner already refuses to start unless a validated receipt-commit/closed-head pair
is applicable to the current entry-program bytes. This assessor does not weaken that gate
and does not run the experiment. It evaluates the live wave ledger, the runner plan, and
closed pairs already named by committed experiment records; invokes the runner only when no
lawful current-byte pair is visible (so the invocation is a refusal rehearsal, not an
experiment); and writes a machine-readable blocker when no lawful exact pair exists. The
artifact is evidence about the activation boundary only: no target is promoted and no
lane-tier table is edited.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D281"
LANE = "closedwave-currentbyte-experiment-activation"
WAVE = "w17"
SCHEMA = "malha-lane-closedwave-activation/1"
OUT_DIR = "results/lane_check_tier"
OUT_JSON = f"{OUT_DIR}/W17_CLOSEDWAVE_ACTIVATION.json"
OUT_MD = f"{OUT_DIR}/W17_CLOSEDWAVE_ACTIVATION.md"
OK, REFUSED = 0, 2

EXACT_PAIR_RULE = (
    "a receipt commit and the closed head of the same wave must validate; the wave ledger "
    "must terminate in receipts_closed; the pair must preserve contents outside results/ci; "
    "the receipts and release closure must bind those bytes; the recipe and entry-program "
    "blobs must be the current bytes and must also match inside the pair; at least one debt "
    "target must be ready, with no false promotion present"
)


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


ce = _load("scripts/lane_closedwave_experiment.py", "_lane_closedwave_activation_experiment")
cr = ce.cr


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ledger_observation(wave: str = WAVE, root: Path = ROOT) -> dict:
    """The current ledger facts a machine needs, including byte pins but no copied prose."""
    rel = f"results/ci/walks/{wave}.jsonl"
    path = root / rel
    if not path.is_file():
        return {"ledger_path": rel, "present": False, "closed_wave_pair_visible_in_worktree": False}
    raw = path.read_bytes()
    raw_rows = [x for x in raw.splitlines() if x.strip()]
    rows = []
    malformed = []
    for n, line in enumerate(raw_rows, 1):
        try:
            rows.append((n, line, json.loads(line)))
        except json.JSONDecodeError:
            malformed.append(n)
    terminal_n, terminal_raw, terminal = rows[-1] if rows else (None, b"", {})
    return {
        "ledger_path": rel,
        "present": True,
        "ledger_sha256": sha256(raw),
        "ledger_rows": len(raw_rows),
        "malformed_json_rows": malformed,
        "terminal_event": terminal.get("event"),
        "terminal_row": {
            "row": terminal_n,
            "sha256": sha256(terminal_raw) if terminal_raw else None,
            "event": terminal.get("event"),
            "kind": terminal.get("kind"),
            "step": terminal.get("step"),
            "seq": terminal.get("seq"),
            "walk": terminal.get("walk"),
            "head": terminal.get("head"),
            "reason_key_sha256": terminal.get("reason_key_sha256"),
        },
        "receipts_closed_events": sum(1 for _, _, r in rows if r.get("event") == "receipts_closed"),
        "closed_wave_pair_visible_in_worktree": terminal.get("event") == "receipts_closed",
    }


def blocker_for_plan(plan: dict, historical: list[dict] | None = None) -> dict:
    """The activation blocker as machine-actionable codes rather than prose alone.

    `plan` is the live wave plan. `historical` holds compact evaluations of closed pairs
    already named by committed experiment records. A valid historical pair is not lawful
    current-byte evidence merely because it is closed: its runner plan must also be runnable.
    """
    historical = historical or []
    scan = plan.get("scan") or {}
    pair = scan.get("candidate_pair")
    pair_valid = bool(pair and pair.get("valid"))
    scan_ready = list(plan.get("scan_ready_targets_before_pair_internal_byte_check") or [])
    ready = list(plan.get("ready_targets") or [])
    codes: list[str] = []
    if scan.get("scan_input_problems"):
        codes.append("scan_input_problem")
    if scan.get("false_promotions"):
        codes.append("false_promotion_present")
    if pair is None:
        codes.append("closed_wave_pair_not_visible")
    elif not pair_valid:
        codes.append("candidate_pair_invalid")
    if pair_valid:
        if scan_ready and not ready:
            codes.append("pair_internal_entry_program_bytes_differ")
        if not ready:
            codes.append("no_current_byte_ready_target")

    valid_historical = [h for h in historical if h.get("candidate_pair_valid")]
    runnable_historical = [h for h in valid_historical if h.get("runnable")]
    if historical:
        if not valid_historical:
            codes.append("historical_closed_pair_not_validated")
        elif not runnable_historical:
            codes.append("historical_closed_pairs_not_current_byte_runnable")
            if all(set((h.get("target_states") or {}).keys()) == {
                    "blocked_candidate_pair_is_of_other_entry_bytes"} for h in valid_historical):
                codes.append("historical_closed_pairs_are_of_other_entry_bytes")
    runnable = bool(plan.get("runnable")) or bool(runnable_historical)
    if runnable:
        codes = []
    elif not codes:
        codes.append("runner_premise_incomplete")

    if runnable:
        primary = "none"
        next_step = (
            "run exactly the printed make command if execution is intended; the assessor itself "
            "still writes no experiment evidence"
        )
    elif scan.get("scan_input_problems"):
        primary = "scan_input_problem"
        next_step = "repair the scan input before any experiment invocation"
    elif scan.get("false_promotions"):
        primary = "false_promotion_present"
        next_step = "repair the false promotion before any experiment invocation"
    else:
        primary = "no_lawful_current_byte_pair_visible"
        if valid_historical and not runnable_historical:
            next_step = (
                "close a wave whose commits contain the unchanged entry-program bytes, then rerun "
                "the read-only scan; the validated historical pairs are of other bytes and must "
                "not be rerun as current-byte evidence"
            )
        elif pair is None:
            next_step = (
                "close the wave through the closure machinery so its ledger terminates in "
                "receipts_closed, then rerun the read-only scan"
            )
        elif not pair_valid:
            next_step = "repair or replace the candidate pair before any experiment invocation"
        elif scan_ready and not ready:
            next_step = "wait for a closed pair whose entry-program bytes match inside the pair"
        else:
            next_step = "satisfy every runner premise before any experiment invocation"
    return {
        "primary_blocker": primary,
        "blocking_codes": codes,
        "candidate_pair_visible": pair is not None,
        "candidate_pair_valid": pair_valid,
        "historical_closed_pairs_seen": len(historical),
        "historical_closed_pairs_valid": len(valid_historical),
        "historical_closed_pairs_runnable": len(runnable_historical),
        "lawful_exact_pair_visible_for_current_bytes": runnable,
        "lawful_execution_permitted": runnable,
        "experiment_must_not_start": not runnable,
        "exact_pair_rule": EXACT_PAIR_RULE,
        "missing_or_failed_premises": list(plan.get("premise_failures") or []),
        "operator_next_lawful_step": next_step,
    }


def target_summary(plan: dict) -> list[dict]:
    rows = []
    for row in (plan.get("scan") or {}).get("targets", []):
        rows.append({
            "target": row.get("target"),
            "state": row.get("state"),
            "placement": row.get("placement"),
            "wanted": row.get("wanted"),
            "promotion_action_taken": row.get("promotion_action_taken"),
        })
    return rows


def pair_summary(pair: dict | None) -> dict | None:
    if pair is None:
        return None
    facts = pair.get("facts") or {}
    return {
        "receipt_commit": pair.get("receipt_commit"),
        "closed_head": pair.get("closed_head"),
        "valid": pair.get("valid"),
        "problems": list(pair.get("problems") or []),
        "terminal_event": facts.get("terminal_event"),
        "receipts_closed_events": facts.get("receipts_closed_events"),
        "same_contents_outside_results_ci": facts.get("same_contents_outside_results_ci"),
    }


def recorded_experiment_pairs(root: Path = ROOT) -> list[dict]:
    """Unique receipt/closed pairs named by committed experiment records."""
    rows = []
    seen = set()
    directory = root / OUT_DIR
    for path in sorted(directory.glob("experiment_*.json")):
        raw = path.read_bytes()
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            continue
        pair = (rec.get("receipt_commit"), rec.get("closed_head"))
        if not all(pair) or pair in seen:
            continue
        seen.add(pair)
        rows.append({
            "record": str(path.relative_to(root)),
            "record_sha256": sha256(raw),
            "receipt_commit": pair[0],
            "closed_head": pair[1],
        })
    return rows


def compact_plan_observation(plan: dict) -> dict:
    return {
        "runnable": plan.get("runnable"),
        "exact_command": plan.get("exact_command"),
        "target_states": plan.get("target_states"),
        "scan_ready_targets_before_pair_internal_byte_check": list(
            plan.get("scan_ready_targets_before_pair_internal_byte_check") or []),
        "ready_targets": list(plan.get("ready_targets") or []),
        "pair_internal_byte_problem_targets": sorted(plan.get("pair_internal_byte_problems") or {}),
        "premise_failures": list(plan.get("premise_failures") or []),
    }


def closing_waves_at(commit: str, root: Path = ROOT) -> list[str]:
    """Closing-wave names visible in the immutable `results/ci` tree, newest first."""
    raw = cr.git_text(["ls-tree", "--name-only", f"{commit}:results/ci"], root)
    if raw is None:
        return []
    nums = []
    for line in raw.splitlines():
        m = re.fullmatch(r"W(\d+)_CLOSING_OUTCOME\.md", line.strip())
        if m:
            nums.append(int(m.group(1)))
    return [f"w{n}" for n in sorted(set(nums), reverse=True)]


def historical_pair_assessments(root: Path = ROOT) -> list[dict]:
    """Evaluate recorded closed pairs without running any check.

    The D202 records do not carry a wave field. Closing-artifact names in the immutable
    `results/ci` tree supply candidates newest-first, but only successful pair validation
    decides the wave; neither an experiment filename nor an agent-supplied label is trusted.
    """
    rows = []
    for row in recorded_experiment_pairs(root):
        out = dict(row)
        valid_waves = []
        candidates = closing_waves_at(row["closed_head"], root)
        valid_plan = None
        for wave in candidates:
            plan = ce.evaluate(wave, row["receipt_commit"], row["closed_head"], root)
            pair = (plan.get("scan") or {}).get("candidate_pair") or {}
            if pair.get("valid"):
                valid_waves.append(wave)
                valid_plan = plan
                break
        out["validated_as_closed_wave_of"] = valid_waves
        out["candidate_pair_valid"] = bool(valid_waves)
        if valid_plan is not None:
            evaluation_wave = valid_waves[0]
            out["evaluation_wave"] = evaluation_wave
            out.update(compact_plan_observation(valid_plan))
        else:
            out["evaluation_wave"] = None
            out["runnable"] = False
            out["exact_command"] = None
            out["premise_failures"] = [
                "the recorded pair does not validate as a closed pair of any ledger wave in this tree"]
        rows.append(out)
    return rows


def build_assessment(wave: str = WAVE, root: Path = ROOT) -> dict:
    """Assess the activation boundary. The assessor itself never performs the experiment."""
    plan = ce.evaluate(wave, root=root)
    historical = historical_pair_assessments(root)
    blocker = blocker_for_plan(plan, historical)
    runnable = blocker["lawful_execution_permitted"]
    if runnable:
        runner = {
            "invoked": False,
            "why_not_invoked": (
                "a lawful current-byte pair is visible, so even a refusal rehearsal would be "
                "the wrong shape; execution remains confined to the explicit runner command"
            ),
        }
    else:
        rec, rc = ce.execute(wave, root=root)
        execution = rec.get("execution") or {}
        runner = {
            "invoked": True,
            "invocation_shape": "nonwriting_refusal_rehearsal_only",
            "exit_code": rc,
            "refused": rc == ce.REFUSED,
            "ran": execution.get("ran"),
            "problems": list(execution.get("problems") or []),
            "promotion_action_taken": execution.get("promotion_action_taken"),
        }
    state = ("ready_for_lawful_exact_pair_execution" if runnable
             else "blocked_" + blocker["primary_blocker"])
    commands = sorted({x for x in [plan.get("exact_command"),
                                   *(h.get("exact_command") for h in historical)] if x})
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "wave": wave,
        "what": (
            "the machine-visible activation assessment of the exact closed-wave current-byte "
            "experiment runner; it records why execution is blocked or ready, but it is not "
            "experiment evidence and it promotes nothing"
        ),
        "state": state,
        "closure_observation": ledger_observation(wave, root),
        "candidate_pair_observation": pair_summary((plan.get("scan") or {}).get("candidate_pair")),
        "pair_search_scope": {
            "current_wave_ledger": wave,
            "historical_pairs_source": (
                "unique receipt-commit/closed-head pairs named by committed experiment_*.json "
                "lane-check records"),
            "historical_wave_inference": (
                "closing-outcome names in the immutable results/ci tree supply candidates; "
                "candidate-pair validation decides the wave"),
            "is_census_of_every_possible_closed_wave": False,
            "visibility_boundary": (
                "the activation bits concern pairs visible in this scope; they do not invent or "
                "search unrecorded commit pairs"),
        },
        "activation": {
            "lawful_exact_pair_visible_for_current_bytes": blocker[
                "lawful_exact_pair_visible_for_current_bytes"],
            "lawful_execution_permitted": blocker["lawful_execution_permitted"],
            "experiment_must_not_start": blocker["experiment_must_not_start"],
            "experiment_executed_by_this_assessment": False,
            "experiment_record_written_by_this_assessment": False,
            "lane_table_edited_by_this_assessment": False,
            "promotion_action_taken": "none",
        },
        "blocker": blocker,
        "debt_targets": target_summary(plan),
        "runner_observation": runner,
        "runner_plan_observation": compact_plan_observation(plan),
        "historical_pair_observations": historical,
        "runnable_exact_commands": commands,
        "non_execution_boundary": [
            "this assessor never edits the lane-tier table or a worker-only justification",
            "this assessor never writes a D202 experiment record",
            "a refusal rehearsal is invoked only after no visible live or historical plan is runnable",
            "a future runnable plan does not execute here; it only makes the exact runner command visible",
        ],
        "not_done_here": [
            "no wave is closed or repaired",
            "no lane check is executed in scratch clones",
            "no worker-only target is promoted",
            "no frozen file, sealed input or scientific result is touched",
        ],
    }


def render(rec: dict) -> str:
    closure = rec["closure_observation"]
    terminal = closure.get("terminal_row") or {}
    blocker = rec["blocker"]
    lines = [
        f"# Closed-wave current-byte experiment activation assessment ({DECISION})",
        "",
        ("Generated by `scripts/lane_closedwave_activation.py` from the live wave ledger, "
         "the D274 runner plan and the closed pairs named by committed experiment records. "
         "Do not edit; `check` compares both files. This is activation boundary evidence, "
         "not experiment evidence and not a promotion."),
        "",
        f"- State: **{rec['state']}**.",
        f"- Primary machine-readable blocker: `{blocker['primary_blocker']}`.",
        (f"- Wave `{rec['wave']}` ledger: terminal event `{closure.get('terminal_event')}` "
         f"(kind `{terminal.get('kind')}`, step `{terminal.get('step')}`); "
         f"`receipts_closed` events `{closure.get('receipts_closed_events')}`."),
        (f"- Lawful exact pair visible for current bytes: "
         f"`{str(rec['activation']['lawful_exact_pair_visible_for_current_bytes']).lower()}`; "
         f"execution permitted: "
         f"`{str(rec['activation']['lawful_execution_permitted']).lower()}`."),
        "- Experiment executed or written by this assessment: `false`; promotion action: `none`.",
        "",
        "## Blocking codes",
        "",
    ]
    lines += [f"- `{x}`" for x in blocker["blocking_codes"]] or ["- none"]
    lines += [
        "",
        "The exact-pair rule is machine-visible in the JSON. In words: " + EXACT_PAIR_RULE + ".",
        "",
        "## Recorded closed pairs reassessed without execution",
        "",
        "| record | validated wave | runnable for current bytes | target-state keys |",
        "|---|---|---|---|",
    ]
    for row in rec["historical_pair_observations"]:
        states = ", ".join(sorted((row.get("target_states") or {}).keys())) or "none"
        lines.append(
            f"| `{row['record']}` | `{row.get('evaluation_wave')}` | "
            f"`{str(row.get('runnable')).lower()}` | {states} |")
    lines += [
        "",
        ("A validated historical closed pair is only a candidate. It is lawful activation "
         "evidence for this tree only when the D274 plan says it is runnable for the current "
         "entry-program bytes. The search scope is the live wave ledger plus pairs named by "
         "committed experiment records; it is not a census of every possible commit pair."),
        "",
        "## Debt-target states",
        "",
        "| target | state | placement | wanted tier | promotion action |",
        "|---|---|---|---|---|",
    ]
    for row in rec["debt_targets"]:
        lines.append(
            f"| `{row['target']}` | `{row['state']}` | `{row['placement']}` | "
            f"`{row['wanted']}` | `{row['promotion_action_taken']}` |")
    runner = rec["runner_observation"]
    lines += [
        "",
        "## Runner observation",
        "",
    ]
    if runner.get("invoked"):
        lines.append(
            f"The runner was invoked only after the plan was non-runnable. It exited "
            f"`{runner.get('exit_code')}`, ran `{str(runner.get('ran')).lower()}`, and "
            "took no promotion action. This is a refusal rehearsal, not an experiment.")
    else:
        lines.append(runner.get("why_not_invoked", "the runner was not invoked"))
    lines += [
        "",
        "## Not done here",
        "",
    ]
    lines += [f"- {x}." for x in rec["not_done_here"]]
    return "\n".join(lines) + "\n"


def outputs(rec: dict) -> dict[str, str]:
    return {OUT_JSON: dumps(rec), OUT_MD: render(rec)}


def problems_for(rec: dict, written: dict[str, str | None]) -> list[str]:
    bad = []
    for rel, text in outputs(rec).items():
        if written.get(rel) != text:
            bad.append(f"{rel} is not what scripts/lane_closedwave_activation.py writes now: "
                       "run `uv run python scripts/lane_closedwave_activation.py build`")
    activation = rec.get("activation") or {}
    blocker = rec.get("blocker") or {}
    closure = rec.get("closure_observation") or {}
    if rec.get("schema") != SCHEMA or rec.get("decision") != DECISION:
        bad.append("the assessment does not carry its schema and decision")
    if activation.get("lawful_execution_permitted") != (blocker.get("primary_blocker") == "none"):
        bad.append("the execution-permitted bit and primary blocker disagree")
    if activation.get("experiment_executed_by_this_assessment") is not False:
        bad.append("the assessment claims to have executed an experiment")
    if activation.get("experiment_record_written_by_this_assessment") is not False:
        bad.append("the assessment claims to have written experiment evidence")
    if activation.get("promotion_action_taken") != "none":
        bad.append("the assessment claims a promotion action")
    if any((row.get("promotion_action_taken") != "none") for row in rec.get("debt_targets", [])):
        bad.append("a debt-target row claims a promotion action")
    if not closure.get("present"):
        bad.append("the wave ledger is absent: the blocker cannot be evidenced")
    if closure.get("malformed_json_rows"):
        bad.append("the wave ledger has malformed rows: the blocker is not machine-safe")
    if ("closed_wave_pair_not_visible" in (blocker.get("blocking_codes") or [])
            and (closure.get("receipts_closed_events")
                 or closure.get("terminal_event") == "receipts_closed")):
        bad.append("the ledger appears closed while the blocker says no closed pair is visible")
    commands = rec.get("runnable_exact_commands") or []
    if activation.get("lawful_execution_permitted") is False and commands:
        bad.append("execution is forbidden while runnable exact commands are listed")
    if activation.get("lawful_execution_permitted") is True and not commands:
        bad.append("execution is permitted but no exact command is machine-visible")
    for row in rec.get("historical_pair_observations", []):
        if row.get("runnable") and not row.get("candidate_pair_valid"):
            bad.append("a historical pair is runnable without validating as a closed-wave pair")
    runner = rec.get("runner_observation") or {}
    if runner.get("invoked") and runner.get("ran") is not False:
        bad.append("a refusal rehearsal reports that an experiment ran")
    return bad


def write_outputs(rec: dict, root: Path = ROOT) -> None:
    for rel, text in outputs(rec).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def check(root: Path = ROOT, out=print) -> int:
    rec = build_assessment(WAVE, root)
    written = {}
    for rel in outputs(rec):
        path = root / rel
        written[rel] = path.read_text() if path.is_file() else None
    bad = problems_for(rec, written)
    for b in bad:
        out(f"lane closedwave activation: {b}")
    if not bad:
        out(f"lane closedwave activation ({DECISION}): the machine-visible activation assessment "
            "is current; no experiment was run or promoted")
    return REFUSED if bad else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "check", "scan"))
    ap.add_argument("--wave", default=WAVE)
    a = ap.parse_args(argv)
    rec = build_assessment(a.wave, ROOT)
    if a.cmd == "build":
        if a.wave != WAVE:
            print("lane closedwave activation: build is pinned to wave w17; use scan for another wave")
            return REFUSED
        write_outputs(rec, ROOT)
        print(f"lane closedwave activation: wrote {OUT_JSON} and {OUT_MD}; no experiment was run")
        return OK
    if a.cmd == "scan":
        print(dumps(rec), end="")
        return OK
    return check(ROOT)


if __name__ == "__main__":
    sys.exit(main())
