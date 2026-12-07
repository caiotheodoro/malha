"""A machine-visible activation assessment for the closed-wave experiment runner (D287).

    uv run python scripts/lane_closedwave_activation.py build   # write the current assessment
    uv run python scripts/lane_closedwave_activation.py check   # byte-check it; write nothing
    uv run python scripts/lane_closedwave_activation.py scan    # print the assessment; write nothing

D274's runner already refuses to start unless a validated receipt-commit/closed-head pair
is applicable to the current entry-program bytes. This assessor does not weaken that gate
and does not run the experiment. It evaluates the live wave ledger, the runner plan,
closed pairs named by committed experiment records, and the release-close commits reachable
from HEAD; the release-close subject is only a candidate generator, while the D263/D274
validation decides whether a pair is closed. It invokes the runner only when no lawful
current-byte pair is visible (so the invocation is a refusal rehearsal, not an experiment)
and writes a machine-readable blocker when no lawful exact pair exists. The artifact is
evidence about the activation boundary only: no target is promoted and no lane-tier table
is edited.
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
DECISION = "D292"
LANE = "closedwave-experiment-lawful-activation"
WAVE = "w17"
SCHEMA = "malha-lane-closedwave-activation/2"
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
        "historical_closed_pairs_invalid": len(historical) - len(valid_historical),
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


RELEASE_CLOSE_RE = re.compile(r"\bwave (w\d+), step `release_close`")


def head_release_close_candidates(root: Path = ROOT) -> list[dict]:
    """Release-close commits reachable from HEAD, newest first.

    The commit subject is a candidate generator only. It can nominate a wave label and a
    closed-head commit; it cannot validate either one. Validation below uses the ledger,
    receipts, content digests and release-closure bytes.
    """
    raw = cr.git_text(["log", "--format=%H%x09%s", "HEAD"], root) or ""
    rows = []
    for line in raw.splitlines():
        if "\t" not in line:
            continue
        commit, subject = line.split("\t", 1)
        match = RELEASE_CLOSE_RE.search(subject)
        if match:
            rows.append({
                "wave_label": match.group(1),
                "closed_head": commit,
                "subject_sha256": sha256(subject.encode()),
            })
    return rows


def validation_receipt_commit_at(closed_head: str, root: Path = ROOT) -> dict:
    """The receipt-commit field at a candidate closed head, with parse failure kept explicit."""
    rel = "results/ci/validation_receipt.json"
    raw = cr.file_at(closed_head, rel, root)
    out = {"path": rel, "present": raw is not None,
           "sha256": sha256(raw) if raw is not None else None,
           "json": False, "commit": None}
    if raw is None:
        return out
    try:
        rec = json.loads(raw)
    except json.JSONDecodeError:
        return out
    out["json"] = True
    out["commit"] = rec.get("commit")
    return out


def evaluation_failure_fields(problems: list[str]) -> dict:
    return {
        "evaluation_wave": None,
        "runnable": False,
        "exact_command": None,
        "target_states": {},
        "scan_ready_targets_before_pair_internal_byte_check": [],
        "ready_targets": [],
        "pair_internal_byte_problem_targets": [],
        "premise_failures": list(problems),
    }


def validate_with_wave_candidates(preferred_wave: str, receipt_commit: str, closed_head: str,
                                  root: Path = ROOT) -> tuple[str | None, dict, list[dict]]:
    """Validate a pair without trusting the subject-supplied wave label.

    The preferred label is tried first because it is usually correct and saves work. Closing
    outcome names at the candidate closed head are the independent fallback set. Only a
    successful D263 validation selects the evaluation wave.
    """
    waves = []
    for wave in [preferred_wave, *closing_waves_at(closed_head, root)]:
        if wave and wave not in waves:
            waves.append(wave)
    attempts = []
    first_pair = None
    for wave in waves:
        pair = cr.validate_candidate_pair(wave, receipt_commit, closed_head, root)
        attempts.append({"wave": wave, "valid": bool(pair.get("valid"))})
        if first_pair is None:
            first_pair = pair
        if pair.get("valid"):
            return wave, pair, attempts
    if first_pair is None:
        first_pair = {"valid": False, "problems": ["no closing-wave candidate is visible at the closed head"]}
    return None, first_pair, attempts


def release_close_pair_assessments(root: Path = ROOT) -> list[dict]:
    """Validate every release-close candidate reachable from HEAD, without running a check."""
    rows = []
    for candidate in head_release_close_candidates(root):
        wave = candidate["wave_label"]
        closed_head = candidate["closed_head"]
        receipt = validation_receipt_commit_at(closed_head, root)
        receipt_commit = receipt.get("commit")
        discovery = {
            "kind": "release_close_commit_reachable_from_head",
            "wave_label": wave,
            "closed_head": closed_head,
            "subject_sha256": candidate["subject_sha256"],
            "receipt_commit_source": receipt,
        }
        out = {
            "receipt_commit": receipt_commit,
            "closed_head": closed_head,
            "discovery": [discovery],
            "supporting_experiment_records": [],
            "wave_label_from_candidate_generator": wave,
        }
        if not receipt_commit:
            out["validated_as_closed_wave_of"] = []
            out["candidate_pair_valid"] = False
            out["validation_problems"] = [
                "the validation receipt at the candidate closed head does not parse or name a commit"]
            out.update(evaluation_failure_fields(out["validation_problems"]))
        else:
            validated_wave, pair, attempts = validate_with_wave_candidates(
                wave, receipt_commit, closed_head, root)
            out["wave_validation_attempts"] = attempts
            out["validated_as_closed_wave_of"] = [validated_wave] if validated_wave else []
            out["candidate_pair_valid"] = bool(pair.get("valid"))
            out["validation_problems"] = list(pair.get("problems") or [])
            out["candidate_pair_facts"] = pair_summary(pair)
            if pair.get("valid") and validated_wave:
                plan = ce.evaluate(validated_wave, receipt_commit, closed_head, root)
                out["evaluation_wave"] = validated_wave
                out.update(compact_plan_observation(plan))
            else:
                out.update(evaluation_failure_fields(out["validation_problems"]))
        rows.append(out)
    return rows


def experiment_record_pair_assessments(root: Path = ROOT, already_censused: set[tuple[str | None, str | None]] | None = None) -> list[dict]:
    """Evaluate pairs named by experiment records without running any check.

    The D202 records do not carry a wave field. Closing-artifact names in the immutable
    `results/ci` tree supply candidates newest-first, but only successful pair validation
    decides the wave; neither an experiment filename nor an agent-supplied label is trusted.
    """
    rows = []
    already_censused = already_censused or set()
    for row in recorded_experiment_pairs(root):
        out = {
            "receipt_commit": row["receipt_commit"],
            "closed_head": row["closed_head"],
            "discovery": [{
                "kind": "committed_experiment_record",
                "record": row["record"],
                "record_sha256": row["record_sha256"],
            }],
            "supporting_experiment_records": [
                {"record": row["record"], "record_sha256": row["record_sha256"]}],
            "wave_label_from_candidate_generator": None,
        }
        if (row["receipt_commit"], row["closed_head"]) in already_censused:
            # Merging below attaches this provenance to the census row. Re-evaluating the
            # same immutable pair would burn worker time without adding evidence.
            out["validated_as_closed_wave_of"] = []
            out["candidate_pair_valid"] = False
            out.update(evaluation_failure_fields(["pair already evaluated in the release-close census"]))
            rows.append(out)
            continue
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
            out.update(evaluation_failure_fields([
                "the recorded pair does not validate as a closed pair of any ledger wave in this tree"]))
        rows.append(out)
    return rows


def _pair_key(row: dict) -> tuple[str | None, str | None]:
    return row.get("receipt_commit"), row.get("closed_head")


def _merge_pair_row(old: dict, new: dict) -> dict:
    """Merge two observations of one pair; never let a label override validation."""
    for item in new.get("discovery", []):
        if item not in old["discovery"]:
            old["discovery"].append(item)
    for item in new.get("supporting_experiment_records", []):
        if item not in old["supporting_experiment_records"]:
            old["supporting_experiment_records"].append(item)
    if not old.get("candidate_pair_valid") and new.get("candidate_pair_valid"):
        for key, value in new.items():
            if key not in ("discovery", "supporting_experiment_records"):
                old[key] = value
    elif new.get("wave_label_from_candidate_generator") and not old.get("wave_label_from_candidate_generator"):
        old["wave_label_from_candidate_generator"] = new["wave_label_from_candidate_generator"]
    return old


def historical_pair_assessments(root: Path = ROOT) -> list[dict]:
    """The union of the release-close census and experiment-record pair search.

    Candidate-generation scope is now every release-close commit reachable from HEAD plus
    every unique pair named by committed experiment records. A pair appears once even when
    both scopes see it; validation and the D274 current-byte plan decide its meaning.
    """
    release_rows = release_close_pair_assessments(root)
    release_keys = {_pair_key(row) for row in release_rows if row.get("candidate_pair_valid")}
    experiment_rows = experiment_record_pair_assessments(root, release_keys)
    rows: list[dict] = []
    index: dict[tuple[str | None, str | None], int] = {}
    for row in [*release_rows, *experiment_rows]:
        key = _pair_key(row)
        if key in index:
            rows[index[key]] = _merge_pair_row(rows[index[key]], row)
        else:
            index[key] = len(rows)
            rows.append(row)
    return rows


def pair_search_summary(historical: list[dict], root: Path = ROOT) -> dict:
    release_seen = sum(
        1 for row in historical for item in row.get("discovery", [])
        if item.get("kind") == "release_close_commit_reachable_from_head")
    experiment_records = recorded_experiment_pairs(root)
    valid = [row for row in historical if row.get("candidate_pair_valid")]
    runnable = [row for row in historical if row.get("runnable")]
    waves = sorted({row.get("evaluation_wave") for row in valid if row.get("evaluation_wave")},
                   key=lambda x: int(x[1:]), reverse=True)
    return {
        "release_close_candidates_seen": release_seen,
        "release_close_candidate_pairs_seen": len({
            _pair_key(row) for row in historical
            if any(item.get("kind") == "release_close_commit_reachable_from_head"
                   for item in row.get("discovery", []))}),
        "experiment_record_pairs_seen": len(experiment_records),
        "unique_candidate_pairs_seen": len(historical),
        "validated_closed_pairs": len(valid),
        "invalid_candidate_pairs": len(historical) - len(valid),
        "current_byte_runnable_pairs": len(runnable),
        "validated_waves": waves,
    }


def build_assessment(wave: str = WAVE, root: Path = ROOT) -> dict:
    """Assess the activation boundary. The assessor itself never performs the experiment."""
    plan = ce.evaluate(wave, root=root)
    historical = historical_pair_assessments(root)
    search_summary = pair_search_summary(historical, root)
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
    lawful_pair_rows = {}
    live_pair = (plan.get("scan") or {}).get("candidate_pair")
    if plan.get("runnable") and live_pair:
        key = (live_pair.get("receipt_commit"), live_pair.get("closed_head"))
        lawful_pair_rows[key] = {
            "source": "current_wave_ledger",
            "wave": wave,
            "receipt_commit": key[0],
            "closed_head": key[1],
            "exact_command": plan.get("exact_command"),
        }
    for row in historical:
        if row.get("runnable"):
            key = (row.get("receipt_commit"), row.get("closed_head"))
            lawful_pair_rows[key] = {
                "source": "validated_historical_closed_pair",
                "wave": row.get("evaluation_wave"),
                "receipt_commit": key[0],
                "closed_head": key[1],
                "exact_command": row.get("exact_command"),
            }
    lawful_pairs = list(lawful_pair_rows.values())
    commands = sorted({x["exact_command"] for x in lawful_pairs if x.get("exact_command")})
    activation_summary = {
        "status": "ready" if runnable else "blocked",
        "reason_code": blocker["primary_blocker"],
        "lawful_pair_count": len(lawful_pairs),
        "candidate_pairs_examined": len(historical),
        "valid_closed_pair_count": sum(1 for h in historical if h.get("candidate_pair_valid")),
        "current_byte_runnable_pair_count": len(lawful_pairs),
        "experiment_execution": "not_executed",
        "experiment_record_write": "not_written",
        "promotion": "none",
    }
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
            "candidate_pairs_source": (
                "the union of every release-close commit reachable from HEAD and every unique "
                "receipt-commit/closed-head pair named by committed experiment_*.json lane-check records"),
            "release_close_candidate_generation": (
                "commit subjects matching the closure runner's release-close shape nominate candidates only; "
                "ledger, receipt, content-digest and release-closure validation decides every pair"),
            "historical_wave_inference": (
                "for experiment-record pairs outside the release-close census, closing-outcome names in "
                "the immutable results/ci tree supply candidates; candidate-pair validation decides the wave"),
            "is_census_of_release_close_commits_reachable_from_head": True,
            "is_census_of_every_possible_closed_wave": False,
            "visibility_boundary": (
                "the activation bits concern pairs visible in this scope; they do not invent arbitrary "
                "commit pairs, search refs outside HEAD ancestry, or treat a missing object as a pair"),
            "census": search_summary,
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
        "activation_summary": activation_summary,
        "lawful_pair_observations": lawful_pairs,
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
         "the D274 runner plan, the release-close commits reachable from HEAD and the closed "
         "pairs named by committed experiment records. Do not edit; `check` compares both "
         "files. This is activation boundary evidence, not experiment evidence and not a "
         "promotion."),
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
        (f"- Pair census: `{rec['pair_search_scope']['census']['unique_candidate_pairs_seen']}` "
         f"unique candidate pairs (`{rec['pair_search_scope']['census']['validated_closed_pairs']}` "
         f"validated closed, `{rec['pair_search_scope']['census']['current_byte_runnable_pairs']}` "
         "runnable for current bytes)."),
        "",
        "## Blocking codes",
        "",
    ]
    lines += [f"- `{x}`" for x in blocker["blocking_codes"]] or ["- none"]
    lines += [
        "",
        "The exact-pair rule is machine-visible in the JSON. In words: " + EXACT_PAIR_RULE + ".",
        "",
        "## Closed-pair census reassessed without execution",
        "",
        "| pair (receipt/closed) | sources | validated wave | valid | runnable for current bytes | target-state keys |",
        "|---|---|---|---|---|---|",
    ]
    for row in rec["historical_pair_observations"]:
        states = ", ".join(sorted((row.get("target_states") or {}).keys())) or "none"
        sources = []
        kinds = {item.get("kind") for item in row.get("discovery", [])}
        if "release_close_commit_reachable_from_head" in kinds:
            sources.append("release-close")
        if "committed_experiment_record" in kinds:
            sources.append("experiment-record")
        pair_names = (f"`{(row.get('receipt_commit') or 'none')[:12]}/"
                      f"{(row.get('closed_head') or 'none')[:12]}`")
        lines.append(
            f"| {pair_names} | {', '.join(sources) or 'none'} | `{row.get('evaluation_wave')}` | "
            f"`{str(row.get('candidate_pair_valid')).lower()}` | "
            f"`{str(row.get('runnable')).lower()}` | {states} |")
    lines += [
        "",
        ("A validated historical closed pair is only a candidate. It is lawful activation "
         "evidence for this tree only when the D274 plan says it is runnable for the current "
         "entry-program bytes. The candidate-generation scope is every release-close commit "
         "reachable from HEAD plus pairs named by committed experiment records; the commit "
         "subject only nominates a candidate, while ledger/receipt/content/release-closure "
         "validation decides whether it is a closed pair. This is still not a census of every "
         "possible commit pair."),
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
    summary = rec.get("activation_summary") or {}
    scope = rec.get("pair_search_scope") or {}
    lawful_pairs = rec.get("lawful_pair_observations") or []
    if rec.get("schema") != SCHEMA or rec.get("decision") != DECISION:
        bad.append("the assessment does not carry its schema and decision")
    if activation.get("lawful_execution_permitted") != (blocker.get("primary_blocker") == "none"):
        bad.append("the execution-permitted bit and primary blocker disagree")
    if scope.get("is_census_of_release_close_commits_reachable_from_head") is not True:
        bad.append("the release-close HEAD-ancestry census bit is not machine-visible")
    if summary.get("status") != ("ready" if activation.get("lawful_execution_permitted") else "blocked"):
        bad.append("the activation summary status and execution-permitted bit disagree")
    if summary.get("reason_code") != blocker.get("primary_blocker"):
        bad.append("the activation summary reason code and primary blocker disagree")
    if summary.get("lawful_pair_count") != len(lawful_pairs):
        bad.append("the activation summary lawful-pair count does not match its pair rows")
    if summary.get("experiment_execution") != "not_executed":
        bad.append("the activation summary claims experiment execution")
    if summary.get("experiment_record_write") != "not_written":
        bad.append("the activation summary claims an experiment record write")
    if summary.get("promotion") != "none":
        bad.append("the activation summary claims a promotion")
    if activation.get("lawful_execution_permitted") is False and lawful_pairs:
        bad.append("execution is forbidden while lawful pair rows are listed")
    if activation.get("lawful_execution_permitted") is True and not lawful_pairs:
        bad.append("execution is permitted but no lawful pair row is machine-visible")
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
        if row.get("runnable") and not row.get("exact_command"):
            bad.append("a runnable historical pair has no exact command")
        if not row.get("discovery"):
            bad.append("a historical pair row does not say which search scope discovered it")
        if row.get("candidate_pair_valid") is False and not row.get("validation_problems"):
            bad.append("an invalid candidate pair carries no validation problem")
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
