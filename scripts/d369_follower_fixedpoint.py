#!/usr/bin/env python3
"""POST HOC (docs/DECISIONS.md D378): the generated followers of the D369 packet, to a fixed point.

    uv run python scripts/d369_follower_fixedpoint.py plan    # read only: derived order, stale stages
    uv run python scripts/d369_follower_fixedpoint.py run     # regenerate to a fixed point, prove it, write the record
    uv run python scripts/d369_follower_fixedpoint.py check   # read only: the record and the tree are that fixed point

The D369 external-decision precondition packet pins the bytes of generated
files that pin other generated files. After an upstream byte moves (a merged
lane, a Makefile target, a refreshed paper preflight report) every follower
on the path is stale, and the wave-28 integration brought them back by
choosing a builder order by hand over several commits. This runner removes
the hand order.

The registry below is a set, not a sequence: it names each owning program,
its write command, its check command and the files it writes. The order is
derived on every round from the committed outputs themselves. An edge A -> B
exists when a JSON output of B holds a pin record (a path next to a 64-hex
value, or a path used as the key of one) that names an output of A. A pin
record is read by its path, so the edge is seen whether or not the pinned
hash is current. Ties are broken by stage name; the order of the registry
has no effect, and a cycle is refused rather than broken.

A fixed point is claimed only when all of the following were observed:

  1. one sweep in the derived order in which every stage check exits 0 and
     no builder is run;
  2. every builder then run once more, in the derived order, changes no byte
     of its declared outputs and writes nothing else;
  3. every stage check exits 0 again after that;
  4. every pin record between two registered stages names the current bytes,
     and every such hash coincidence is one of the derived edges, so the
     derivation missed no dependency that the bytes show.

The runner never writes a follower. Only the owning programs do, and a
builder that changes a file outside its declared outputs stops the run. The
record holds names, exit codes and counts and no hash: a record that printed
pin material would become a pinner of the files it orders.

Scope. The stages are the D369 packet and the generated files it pins,
directly or through another stage, whose owning program writes and checks in
seconds. Producers further upstream are not regenerated here: the Hugging
Face builder cascade is read through its own check and the run is refused
when it is stale; the paper preflight report, the revenue-field cascade and
the other pinned inputs are boundary inputs taken at their current bytes and
named by path in the record. The fixed point is therefore relative to those
bytes. Nothing here is a validation run, an owner decision, a label, an
attestation, an upload or a publication, and no frozen file is read for
writing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/d369_follower_fixedpoint.py"
SCHEMA = "malha-d369-follower-fixedpoint/1"
DECISION = "D378"
LANE = "regeneration-order-d369-hashcycle-target"
TARGET_DECISION = "D369"
OUT_REL = "results/d369_follower_fixedpoint/FIXEDPOINT.json"
MAX_ROUNDS = 4
HEX64 = re.compile(r"[0-9a-f]{64}\Z")

_DOSSIER_DIR = "results/owner_decision_execution_dossier"

# A set of owning programs keyed by name. Insertion order carries no meaning.
STAGES: dict[str, dict] = {
    "owner_fp_externaldecision_preconditions": {
        "build": ["scripts/owner_fp_externaldecision_preconditions.py"],
        "check": ["scripts/owner_fp_externaldecision_preconditions.py", "--check"],
        "outputs": [
            "results/v28_owner_fp_externaldecision_preconditions/EXTERNALDECISION_PRECONDITIONS.json",
            "results/v28_owner_fp_externaldecision_preconditions/OPERATOR_PRECONDITION_CHECKS.sh",
            "results/v28_owner_fp_externaldecision_preconditions/README.md",
            "docs/OWNER_FP_EXTERNALDECISION_PRECONDITIONS.md",
        ],
    },
    "owner_fp_endgame_orchestration": {
        "build": ["scripts/owner_fp_endgame_orchestration.py"],
        "check": ["scripts/owner_fp_endgame_orchestration.py", "--check"],
        "outputs": [
            "results/v27_owner_fp_endgame_orchestration/ENDGAME_ORCHESTRATION.json",
            "results/v27_owner_fp_endgame_orchestration/OPERATOR_PACKET_CHECKS.sh",
            "results/v27_owner_fp_endgame_orchestration/README.md",
            "docs/OWNER_FP_ENDGAME_ORCHESTRATION.md",
        ],
    },
    "owner_fp_execution_barrier": {
        "build": ["scripts/owner_fp_execution_barrier_harness.py"],
        "check": ["scripts/owner_fp_execution_barrier_harness.py", "--check"],
        "outputs": [
            "results/v26_owner_fp_execution_barrier/EXECUTION_BARRIER_HARNESS.json",
            "results/v26_owner_fp_execution_barrier/README.md",
            "docs/OWNER_FP_EXECUTION_BARRIER_HARNESS.md",
        ],
    },
    "owner_fp_hf_endgame": {
        "build": ["scripts/owner_fp_hf_endgame.py"],
        "check": ["scripts/owner_fp_hf_endgame.py", "--check"],
        "outputs": [
            "results/v25_owner_fp_hf_endgame/ENDGAME_BINDER.json",
            "results/v25_owner_fp_hf_endgame/README.md",
            "docs/OWNER_FP_HF_ENDGAME.md",
        ],
    },
    "owner_external_evidence_deepening": {
        "build": ["scripts/owner_external_evidence_deepening.py"],
        "check": ["scripts/owner_external_evidence_deepening.py", "--check"],
        "outputs": [
            f"{_DOSSIER_DIR}/EXTERNAL_EVIDENCE_DEEPENING.json",
            "docs/OWNER_EXTERNAL_EVIDENCE_DEEPENING.md",
        ],
    },
    "owner_operator_evidence_packet": {
        "build": ["scripts/owner_operator_evidence_packet.py"],
        "check": ["scripts/owner_operator_evidence_packet.py", "--check"],
        "outputs": [
            f"{_DOSSIER_DIR}/OPERATOR_EVIDENCE_PACKET.json",
            "docs/OWNER_OPERATOR_EVIDENCE_PACKET.md",
        ],
    },
    "owner_decision_execution_dossier": {
        "build": ["scripts/owner_decision_execution_dossier.py"],
        "check": ["scripts/owner_decision_execution_dossier.py", "--check"],
        "outputs": [
            f"{_DOSSIER_DIR}/DOSSIER.json",
            f"{_DOSSIER_DIR}/FIXEDPOINT_REHEARSAL.json",
            f"{_DOSSIER_DIR}/FIXEDPOINT_REHEARSAL.md",
            "docs/OWNER_DECISION_EXECUTION_DOSSIER.md",
        ],
    },
    "release_exact_finalhead_alignment": {
        "build": ["scripts/release_exact_finalhead_alignment.py", "build"],
        "check": ["scripts/release_exact_finalhead_alignment.py", "check"],
        "outputs": [
            "results/release/exact_finalhead_alignment.json",
            "docs/EXACT_FINALHEAD_ALIGNMENT.md",
        ],
    },
    "w26_exactfinalhead_arxiv_residual": {
        "build": ["scripts/w26_exactfinalhead_arxiv_residual.py", "build"],
        "check": ["scripts/w26_exactfinalhead_arxiv_residual.py", "check"],
        "outputs": [
            "results/release/w26_exactfinalhead_arxiv_residual.json",
            "docs/W26_EXACTFINALHEAD_ARXIV_RESIDUAL.md",
        ],
    },
}

# Upstream producers this runner reads and never runs. A failing guard refuses the run.
UPSTREAM_GUARDS: dict[str, dict] = {
    "hf_builder_cascade": {
        "check": ["scripts/hf_builder_cascade.py", "check"],
        "owning_runner": "uv run python scripts/hf_builder_cascade.py run",
    },
}

# Upstream producers whose own check is a build of minutes; named, not run here.
UPSTREAM_NOT_CHECKED: dict[str, str] = {
    "paper/arxiv/PREFLIGHT.json": "make paper-preflight (check: make paper-preflight-check)",
    "results/revenue_field_execution/execution.json":
        "uv run python scripts/revenue_field_cascade_fixedpoint.py run",
}


class OrderError(Exception):
    """No trusted order can be derived from the tree."""


def _sha(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def registry_problems(stages: dict[str, dict]) -> list[str]:
    problems: list[str] = []
    owner: dict[str, str] = {}
    for name in sorted(stages):
        st = stages[name]
        for key in ("build", "check", "outputs"):
            if not st.get(key):
                problems.append(f"{name}: no {key}")
        if st.get("build") == st.get("check"):
            problems.append(f"{name}: the check command is the build command")
        for rel in st.get("outputs", []):
            if rel in owner:
                problems.append(f"{rel}: written by both {owner[rel]} and {name}")
            owner[rel] = name
    return problems


def owners(stages: dict[str, dict]) -> dict[str, str]:
    return {rel: name for name, st in stages.items() for rel in st["outputs"]}


def _pin_records(obj, found: list[tuple[str, str]]) -> None:
    """(path, hash) for every dict that holds a string next to a 64-hex string, or keys one by path."""
    if isinstance(obj, dict):
        hexes = [v for v in obj.values() if isinstance(v, str) and HEX64.match(v)]
        for key, val in obj.items():
            if isinstance(val, str) and HEX64.match(val):
                found.append((key, val))
            elif isinstance(val, str):
                for h in hexes:
                    found.append((val, h))
            _pin_records(val, found)
    elif isinstance(obj, list):
        for item in obj:
            _pin_records(item, found)


def pin_records(root: Path, stages: dict[str, dict]) -> dict[str, list[tuple[str, str]]]:
    """stage -> the (path, hash) records its JSON outputs hold, any path, current or not."""
    out: dict[str, list[tuple[str, str]]] = {}
    for name in sorted(stages):
        found: list[tuple[str, str]] = []
        for rel in stages[name]["outputs"]:
            if not rel.endswith(".json"):
                continue
            try:
                _pin_records(json.loads((root / rel).read_text()), found)
            except (OSError, json.JSONDecodeError) as exc:
                raise OrderError(f"{rel}: not readable JSON ({type(exc).__name__})") from exc
        out[name] = found
    return out


def derive_edges(root: Path, stages: dict[str, dict]) -> list[tuple[str, str]]:
    """(upstream, follower) for every pin record of a follower that names an upstream output."""
    own = owners(stages)
    edges: set[tuple[str, str]] = set()
    for name, records in pin_records(root, stages).items():
        for path, _hash in records:
            up = own.get(path)
            if up is not None and up != name:
                edges.add((up, name))
    return sorted(edges)


def derive_order(names, edges) -> list[str]:
    """Kahn's algorithm with the stage name as the only tie-break; a cycle is refused."""
    names = sorted(names)
    preds = {n: set() for n in names}
    for up, down in edges:
        preds[down].add(up)
    order: list[str] = []
    done: set[str] = set()
    while len(order) < len(names):
        ready = [n for n in names if n not in done and preds[n] <= done]
        if not ready:
            raise OrderError("pin cycle among: " + ", ".join(n for n in names if n not in done))
        order.append(ready[0])
        done.add(ready[0])
    return order


def _head_sha(root: Path, rel: str) -> str | None:
    got = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=root, capture_output=True, check=False)
    return hashlib.sha256(got.stdout).hexdigest() if got.returncode == 0 else None


def pin_audit(root: Path, stages: dict[str, dict]) -> dict:
    """What the bytes say at rest: byte pins between stages are current and are all derived edges.

    A record is a byte pin when its hash is the hash of the named output now or at HEAD; a hash
    that sits next to a path for another reason (a rule or statement hash) is neither. A pin of
    bytes older than HEAD is not seen here; the check of the owning program is what refuses it.
    """
    own = owners(stages)
    edges = set(derive_edges(root, stages))
    current = {rel: _sha(root / rel) for rel in own}
    at_head = {rel: _head_sha(root, rel) for rel in own}
    stale: list[str] = []
    count = 0
    for name, records in pin_records(root, stages).items():
        for path, pinned in set(records):
            if path not in own or own[path] == name:
                continue
            if pinned == current[path]:
                count += 1
            elif pinned == at_head[path]:
                stale.append(f"{name} pins {path} at the bytes of HEAD, not the bytes on disk")
    by_hash: dict[str, set[str]] = {}
    for rel, digest in current.items():
        if digest:
            by_hash.setdefault(digest, set()).add(own[rel])
    underived: list[str] = []
    for name in sorted(stages):
        text = ""
        for rel in stages[name]["outputs"]:
            try:
                text += (root / rel).read_text(errors="replace")
            except OSError:
                pass
        for digest, ups in by_hash.items():
            if digest in text:
                for up in sorted(ups):
                    if up != name and (up, name) not in edges:
                        underived.append(f"{name} holds the hash of an output of {up} with no derived edge")
    return {
        "current_inter_stage_byte_pin_count": count,
        "stale_inter_stage_pins": sorted(set(stale)),
        "hash_coincidences_without_derived_edge": sorted(set(underived)),
    }


def boundary_inputs(root: Path, stages: dict[str, dict]) -> list[str]:
    """Pinned paths no registered stage writes: taken at their current bytes, named only."""
    own = owners(stages)
    seen: set[str] = set()
    for records in pin_records(root, stages).values():
        for path, _hash in records:
            if path not in own and "/" in path and (root / path).is_file():
                seen.add(path)
    return sorted(seen)


def _run(argv: list[str], root: Path) -> int:
    return subprocess.run([sys.executable, *argv], cwd=root, capture_output=True, text=True,
                          check=False).returncode


def _worktree_state(root: Path) -> dict[str, str | None]:
    """Every path git reports as changed or untracked, with the digest of its bytes."""
    raw = subprocess.run(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"],
        cwd=root, capture_output=True, text=True, check=True).stdout
    return {entry[3:]: _sha(root / entry[3:]) for entry in raw.split("\0") if entry}


def _build(name: str, stages: dict[str, dict], root: Path) -> dict:
    declared = set(stages[name]["outputs"])
    digests = {rel: _sha(root / rel) for rel in declared}
    before = _worktree_state(root)
    code = _run(stages[name]["build"], root)
    after = _worktree_state(root)
    touched = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
    return {
        "stage": name,
        "command": ["python", *stages[name]["build"]],
        "exit_code": code,
        "declared_outputs_changed": sorted(rel for rel in declared if _sha(root / rel) != digests[rel]),
        "undeclared_paths_changed": sorted(touched - declared),
        "output_bytes_committed": False,
    }


def sweep(order: list[str], stages: dict[str, dict], root: Path) -> dict[str, int]:
    return {name: _run(stages[name]["check"], root) for name in order}


def guards(root: Path, upstream: dict[str, dict]) -> dict[str, int]:
    return {name: _run(upstream[name]["check"], root) for name in sorted(upstream)}


def plan(root: Path = ROOT, stages: dict[str, dict] = STAGES, upstream: dict[str, dict] = UPSTREAM_GUARDS) -> dict:
    problems = registry_problems(stages)
    edges = derive_edges(root, stages)
    order = derive_order(stages, edges)
    exits = sweep(order, stages, root)
    return {
        "registry_problems": problems,
        "derived_edges": [list(e) for e in edges],
        "derived_order": order,
        "stale_stages": [n for n in order if exits[n]],
        "upstream_guard_exit_codes": guards(root, upstream),
        "boundary_inputs": boundary_inputs(root, stages),
    }


def run_fixedpoint(root: Path = ROOT, stages: dict[str, dict] = STAGES,
                   upstream: dict[str, dict] = UPSTREAM_GUARDS, max_rounds: int = MAX_ROUNDS) -> tuple[dict, int]:
    rounds: list[dict] = []
    invocations: list[dict] = []
    proof: dict = {"attempted": False}
    stopped = None
    order: list[str] = []
    edges: list[tuple[str, str]] = []

    problems = registry_problems(stages)
    guard_exits = guards(root, upstream)
    if problems:
        stopped = "registry problem: " + "; ".join(problems)
    elif any(guard_exits.values()):
        bad = [n for n, c in guard_exits.items() if c]
        stopped = "upstream guard not holding: " + ", ".join(
            f"{n} (run first: {upstream[n]['owning_runner']})" for n in bad)

    def stop_on(got: dict) -> str | None:
        if got["exit_code"]:
            return f"builder failed: {got['stage']}"
        if got["undeclared_paths_changed"]:
            return f"builder wrote outside its declared outputs: {got['stage']}"
        return None

    clean = False
    if stopped is None:
        for number in range(1, max_rounds + 1):
            try:
                edges = derive_edges(root, stages)
                order = derive_order(stages, edges)
            except OrderError as exc:
                stopped = f"no trusted order: {exc}"
                break
            row = {"round": number, "derived_order": order, "stale_stages": [], "rebuilt_stages": []}
            rounds.append(row)
            for name in order:
                if _run(stages[name]["check"], root) == 0:
                    continue
                row["stale_stages"].append(name)
                got = _build(name, stages, root)
                got["round"] = number
                got["phase"] = "regeneration"
                invocations.append(got)
                stopped = stop_on(got)
                if stopped is None and _run(stages[name]["check"], root) != 0:
                    stopped = f"check still failing after its builder ran: {name}"
                if stopped:
                    break
                row["rebuilt_stages"].append(name)
            if stopped:
                break
            if not row["stale_stages"]:
                clean = True
                break
        else:
            stopped = f"no clean sweep within {max_rounds} rounds"

    if clean and stopped is None:
        proof = {"attempted": True, "idempotent_rebuild": [], "order_at_proof": order}
        for name in order:
            got = _build(name, stages, root)
            got["phase"] = "fixed_point_proof"
            invocations.append(got)
            stopped = stop_on(got)
            if stopped is None and got["declared_outputs_changed"]:
                stopped = f"builder changed bytes at the claimed fixed point: {name}"
            if stopped:
                break
            proof["idempotent_rebuild"].append(name)
        if stopped is None:
            exits = sweep(order, stages, root)
            proof["final_check_exit_codes"] = exits
            if any(exits.values()):
                stopped = "a check fails after the idempotent rebuild"
        if stopped is None:
            try:
                audit = pin_audit(root, stages)
                same = derive_order(stages, derive_edges(root, stages)) == order
            except OrderError as exc:
                stopped = f"no trusted order at the proof: {exc}"
            else:
                proof["pin_audit"] = audit
                proof["order_unchanged_after_proof"] = same
                if audit["stale_inter_stage_pins"] or audit["hash_coincidences_without_derived_edge"]:
                    stopped = "the pin audit found a dependency the derived order does not explain"
                elif not same:
                    stopped = "the derived order moved during the proof"

    fixed = stopped is None and clean
    record = {
        "_schema": SCHEMA,
        "_note": (f"Generated by {SCRIPT} run. Post hoc, not registered. Only owning programs wrote "
                  "followers; no hash or generated byte was edited by hand and no order was typed."),
        "decision": DECISION,
        "lane": LANE,
        "target_decision": TARGET_DECISION,
        "method": {
            "registry": "a set of owning programs with write command, check command and declared outputs",
            "order_rule": ("edge A -> B when a JSON output of B holds a pin record naming an output of A; "
                           "topological order, ties by stage name; a cycle is refused"),
            "execution_rule": ("per round, in derived order: run the stage check; on a non-zero exit run its "
                               "builder, refuse writes outside its declared outputs, require the check to pass; "
                               "re-derive the order and repeat until a sweep rebuilds nothing"),
            "fixed_point_rule": ("a clean sweep, then every builder run once more changes no declared output and "
                                 "nothing else, every check exits 0 again, every inter-stage pin is current and "
                                 "every inter-stage hash coincidence is a derived edge"),
            "hash_discipline": "this record holds no hash and the runner writes no follower",
        },
        "stages": {name: {"build": ["python", *stages[name]["build"]],
                          "check": ["python", *stages[name]["check"]],
                          "outputs": sorted(stages[name]["outputs"])} for name in sorted(stages)},
        "derived_edges": [list(e) for e in edges],
        "derived_order": order,
        "upstream_guard_exit_codes": guard_exits,
        "upstream_not_checked_here": dict(sorted(UPSTREAM_NOT_CHECKED.items())) if stages is STAGES else {},
        "boundary_inputs_taken_at_current_bytes": boundary_inputs(root, stages) if order else [],
        "rounds": rounds,
        "builder_invocations": invocations,
        "fixed_point_proof": proof,
        "fixed_point_reached": fixed,
        "stopped_reason": stopped,
        "max_rounds": max_rounds,
        "hand_ordered": False,
        "not_validation": True,
        "no_owner_decision_written": True,
        "no_network_or_provider_called": True,
    }
    return record, 0 if fixed else 2


def write_record(record: dict, root: Path = ROOT, out_rel: str = OUT_REL) -> None:
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def check(root: Path = ROOT, stages: dict[str, dict] = STAGES, upstream: dict[str, dict] = UPSTREAM_GUARDS,
          out_rel: str = OUT_REL) -> list[str]:
    """Read only. The committed record is a reached fixed point and the tree is still one."""
    problems = registry_problems(stages)
    try:
        record = json.loads((root / out_rel).read_text())
    except OSError:
        return problems + [f"{out_rel} is missing"]
    except json.JSONDecodeError:
        return problems + [f"{out_rel} is not JSON"]
    if record.get("_schema") != SCHEMA or record.get("decision") != DECISION or record.get("lane") != LANE:
        problems.append(f"{out_rel}: wrong schema, decision or lane")
    if record.get("fixed_point_reached") is not True or record.get("stopped_reason") is not None:
        problems.append(f"{out_rel}: does not record a reached fixed point")
    if record.get("hand_ordered") is not False:
        problems.append(f"{out_rel}: does not deny a hand order")
    proof = record.get("fixed_point_proof") or {}
    if sorted(proof.get("idempotent_rebuild", [])) != sorted(stages):
        problems.append(f"{out_rel}: the idempotent rebuild does not cover every stage")
    if any((proof.get("final_check_exit_codes") or {"": 1}).values()):
        problems.append(f"{out_rel}: the proof records a failing check")
    for row in record.get("builder_invocations", []):
        if row.get("exit_code") or row.get("undeclared_paths_changed"):
            problems.append(f"{out_rel}: a builder failed or wrote outside its outputs: {row.get('stage')}")
        if row.get("phase") == "fixed_point_proof" and row.get("declared_outputs_changed"):
            problems.append(f"{out_rel}: the proof rebuild changed bytes: {row.get('stage')}")
    if re.search(r"[0-9a-f]{64}", json.dumps(record)):
        problems.append(f"{out_rel}: holds hash-shaped material")
    expected = {name: {"build": ["python", *stages[name]["build"]],
                       "check": ["python", *stages[name]["check"]],
                       "outputs": sorted(stages[name]["outputs"])} for name in sorted(stages)}
    if record.get("stages") != expected:
        problems.append(f"{out_rel}: the recorded registry is not the registry of {SCRIPT}")
    try:
        edges = derive_edges(root, stages)
        order = derive_order(stages, edges)
    except OrderError as exc:
        return problems + [f"no trusted order: {exc}"]
    if record.get("derived_edges") != [list(e) for e in edges]:
        problems.append(f"{out_rel}: the recorded edges are not the edges the tree shows now")
    if record.get("derived_order") != order:
        problems.append(f"{out_rel}: the recorded order is not the order derived now")
    for name, code in sweep(order, stages, root).items():
        if code:
            problems.append(f"stage check exits {code}: {name} (run: make d369-follower-fixedpoint)")
    for name, code in guards(root, upstream).items():
        if code:
            problems.append(f"upstream guard exits {code}: {name} (run first: {upstream[name]['owning_runner']})")
    audit = pin_audit(root, stages)
    problems += audit["stale_inter_stage_pins"] + audit["hash_coincidences_without_derived_edge"]
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("plan", "run", "check"))
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        try:
            rep = plan()
        except OrderError as exc:
            print(f"FAIL: no trusted order: {exc}")
            return 2
        print(json.dumps(rep, indent=1, sort_keys=True))
        blocked = rep["registry_problems"] or any(rep["upstream_guard_exit_codes"].values())
        return 2 if blocked else (1 if rep["stale_stages"] else 0)
    if args.cmd == "run":
        record, code = run_fixedpoint()
        write_record(record)
        print(json.dumps({
            "fixed_point_reached": record["fixed_point_reached"],
            "stopped_reason": record["stopped_reason"],
            "derived_order": record["derived_order"],
            "rounds": [{"round": r["round"], "rebuilt_stages": r["rebuilt_stages"]} for r in record["rounds"]],
            "record": OUT_REL,
        }, indent=1, sort_keys=True))
        return code
    problems = check()
    for problem in problems:
        print("FAIL:", problem)
    print(f"d369-follower-fixedpoint-check: {len(problems)} problem(s)")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
