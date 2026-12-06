"""POST HOC: dependency-aware regeneration of the revenue-field artifact cascade.

    uv run python scripts/revenue_field_cascade_fixedpoint.py run     # regenerate to a fixed point
    uv run python scripts/revenue_field_cascade_fixedpoint.py check   # committed run record and current cascade

This is the repair lane for the integration failure in which a merge moved
inputs to the migration rehearsal, decision-deepening and execution-package
artifacts while their downstream generated evidence was not rebuilt. The
script does not repair bytes by hand. It asks the cascade detector which
stages are stale, runs only the canonical Makefile builder target declared
by each stale stage in dependency order, then repeats the detector. When no
stage is stale it rebuilds the cascade detector report through its own
canonical target and requires the detector check to pass.

The fixed-point run record contains stage names, target names, exit codes
and problem counts. It deliberately contains no input or output hash: a
run record that printed pin material would itself become a pinner and move
the very closure it is meant to repair. It applies no patch, edits no frozen
file, writes no owner decision, calls no provider and uses no network. It is
not broad validation and does not claim one.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/revenue_field_cascade_fixedpoint.py"
OUT = "results/revenue_field_cascade_fixedpoint/fixedpoint.json"
SCHEMA = "malha-revenue-field-cascade-fixedpoint-1"
DECISION = "D281"
LANE = "revenue-field-generated-cascade-fixedpoint"
CASCADE_TARGET = "revenue-field-cascade"
MAX_ROUNDS = 4


def _load_execution():
    key = "_malha_revenue_field_execution_deepening"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts/revenue_field_execution_deepening.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def _public_plan(rep: dict, round_number: int) -> dict:
    """The part of a cascade evaluation this runner is allowed to print."""
    stages = rep["stages"]
    return {
        "round": round_number,
        "dependency_order": list(rep["dependency_order"]),
        "directly_stale_stages": [
            key for key in rep["dependency_order"]
            if stages[key]["direct_rebuild_required"]
        ],
        "stale_by_inheritance_only": [
            key for key in rep["dependency_order"]
            if stages[key]["rebuild_required"] and not stages[key]["direct_rebuild_required"]
        ],
        "rebuild_order": list(rep["rebuild_order"]),
        "rebuild_order_valid": rep["rebuild_order_valid"],
        "control_problem_count": len(rep["self_reference_resistance"]["violations"]),
        "scratch_ordering_rehearsal_passed": rep["scratch_rehearsal"]["all_cases_passed"],
    }


def _run_make(target: str) -> dict:
    """Run one canonical builder target. Output is intentionally not committed:
    builder output can contain pin-shaped material or large generated listings."""
    proc = subprocess.run(
        ["make", target], cwd=REPO, capture_output=True, text=True, check=False)
    return {
        "target": target,
        "command": ["make", target],
        "exit_code": proc.returncode,
        "stdout_line_count": len(proc.stdout.splitlines()),
        "stderr_line_count": len(proc.stderr.splitlines()),
        "output_bytes_committed": False,
    }


def run_fixedpoint() -> tuple[dict, int]:
    E = _load_execution()
    rounds: list[dict] = []
    invocations: list[dict] = []
    stopped_reason = None

    for round_number in range(1, MAX_ROUNDS + 1):
        plan_rep = E.build_cascade()
        plan = _public_plan(plan_rep, round_number)
        rounds.append(plan)
        if not plan["rebuild_order_valid"]:
            stopped_reason = "the cascade detector produced no trusted rebuild order"
            break
        if plan["control_problem_count"] or not plan["scratch_ordering_rehearsal_passed"]:
            stopped_reason = "a cascade self-reference or ordering control failed before regeneration"
            break
        order = list(plan["rebuild_order"])
        if not order:
            break
        failed = False
        for stage in order:
            target = plan_rep["stages"][stage]["builder_target"]
            got = _run_make(target)
            got["round"] = round_number
            got["stage"] = stage
            invocations.append(got)
            if got["exit_code"]:
                stopped_reason = f"canonical builder target failed: {target}"
                failed = True
                break
        if failed:
            break
    else:
        stopped_reason = f"no fixed point after {MAX_ROUNDS} detector rounds"

    cascade_invocation = None
    problems: list[str] = []
    if stopped_reason is None:
        # The detector report is itself generated evidence. Rebuild it only
        # after every artifact it watches has reached the detector's order.
        cascade_invocation = _run_make(CASCADE_TARGET)
        invocations.append(cascade_invocation)
        if cascade_invocation["exit_code"]:
            stopped_reason = f"canonical builder target failed: {CASCADE_TARGET}"
        else:
            problems = E.check_cascade()
            if problems:
                stopped_reason = "the cascade detector still reports problems after regeneration"

    fixed = stopped_reason is None and not problems
    rep = {
        "_schema": SCHEMA,
        "_note": (
            "Generated by scripts/revenue_field_cascade_fixedpoint.py run. "
            "Post hoc, not registered. Canonical builder targets regenerated "
            "the artifacts; no hash or generated byte was edited by hand."),
        "decision": DECISION,
        "lane": LANE,
        "method": {
            "planner": "scripts/revenue_field_execution_deepening.py build_cascade()",
            "execution_rule": "run only detector-declared Makefile builder targets, in detector order, then re-plan",
            "fixed_point_rule": "no stage requires rebuild, the cascade report is rebuilt by its canonical target, and cascade-check is empty",
            "hash_discipline": "this runner never writes a watched artifact directly and never prints pin material",
        },
        "rounds": rounds,
        "builder_invocations": invocations,
        "cascade_builder_target": CASCADE_TARGET,
        "cascade_builder_invoked": cascade_invocation is not None,
        "final_cascade_check_problem_count": len(problems),
        "final_cascade_check_problems": problems,
        "fixed_point_reached": fixed,
        "stopped_reason": stopped_reason,
        "max_detector_rounds": MAX_ROUNDS,
        "not_validation": True,
        "no_owner_decision_written": True,
        "no_patch_applied_to_this_tree": True,
        "no_network_or_provider_called": True,
    }
    return rep, 0 if fixed else 2


def write_report(rep: dict) -> None:
    out = REPO / OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")


def check() -> list[str]:
    E = _load_execution()
    problems = []
    path = REPO / OUT
    if not path.exists():
        problems.append(f"{OUT} is not committed")
    else:
        try:
            rep = json.loads(path.read_text())
        except json.JSONDecodeError:
            problems.append(f"{OUT} is not JSON")
        else:
            if rep.get("_schema") != SCHEMA:
                problems.append(f"{OUT} has the wrong schema")
            if rep.get("decision") != DECISION or rep.get("lane") != LANE:
                problems.append(f"{OUT} has the wrong decision or lane")
            if not rep.get("fixed_point_reached"):
                problems.append(f"{OUT} does not record a reached fixed point")
            if rep.get("final_cascade_check_problem_count") != 0:
                problems.append(f"{OUT} records cascade-check problems")
            if any(row.get("exit_code") for row in rep.get("builder_invocations", [])):
                problems.append(f"{OUT} records a failed canonical builder invocation")
    problems += E.check_cascade()
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=("run", "check", "plan"))
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        E = _load_execution()
        print(json.dumps(_public_plan(E.build_cascade(), 0), indent=1, sort_keys=True))
        return 0
    if args.cmd == "run":
        rep, code = run_fixedpoint()
        write_report(rep)
        print(json.dumps({
            "fixed_point_reached": rep["fixed_point_reached"],
            "stopped_reason": rep["stopped_reason"],
            "builder_invocation_count": len(rep["builder_invocations"]),
            "final_cascade_check_problem_count": rep["final_cascade_check_problem_count"],
            "report": OUT,
        }, indent=1, sort_keys=True))
        return code
    problems = check()
    for problem in problems:
        print("FAIL:", problem)
    print(f"revenue-field-cascade-fixedpoint-check: {len(problems)} problem(s)")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
