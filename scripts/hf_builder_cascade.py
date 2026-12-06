"""Dependency-aware regeneration of the builder-pinned Hugging Face proofs (D268).

The D089 cross-gzip receipt and the D114 offline-proof receipt byte-pin the builder
scripts they were measured with. A repair to one of those scripts does not merely make
one JSON row old: every downstream artifact measured by that builder has to be written
again by its own measurement command, in dependency order, until a scan finds nothing
left to regenerate. Editing `builders_sha256` by hand is not a repair and this program
has no code path that does it.

    uv run python scripts/hf_builder_cascade.py scan   # read-only: which proof artifacts are stale
    uv run python scripts/hf_builder_cascade.py plan   # the regeneration order; exit 1 when not empty
    uv run python scripts/hf_builder_cascade.py run    # regenerate to a fixed point and write the receipt
    uv run python scripts/hf_builder_cascade.py check  # the committed receipt is about this fixed point

The graph is deliberately small and explicit. `cross_gzip` is upstream of
`offline_proof` because both measure the same Hugging Face folder and the D107 closing
order places the cross-gzip receipt first. A dirty upstream node therefore cascades to
the downstream node even when the downstream node's own builder pins did not change.
The fixed-point loop rescans after each pass rather than assuming that a command had
the intended effect. This is evidence infrastructure only: it uploads nothing, submits
nothing, contacts no remote, runs no test suite and does not close the D107 release
order. In particular it is not a substitute for `make release-refresh`, the paper or
arXiv lanes, CI receipts, or the closure fixed point.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hf_cross_gzip as cg
import hf_offline_proof as op

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-hf-builder-cascade/1"
SCAN_SCHEMA = "malha-hf-builder-cascade-scan/1"
DECISION = "D268"
RECEIPT = "results/release/hf_builder_cascade.json"
NOTE = "docs/HF_BUILDER_CASCADE.md"
MAX_PASSES = 3


@dataclass(frozen=True)
class Node:
    """One artifact whose committed receipt byte-pins the builders it was measured with."""

    name: str
    receipt: str
    note: str
    builders: tuple[str, ...]
    measure: tuple[str, ...]
    depends_on: tuple[str, ...] = ()


NODES = (
    Node(
        "cross_gzip",
        cg.RECEIPT,
        cg.NOTE,
        tuple(cg.BUILDERS),
        ("python", "scripts/hf_cross_gzip.py", "measure", "--jobs", "1"),
    ),
    Node(
        "offline_proof",
        op.RECEIPT,
        op.NOTE,
        tuple(op.BUILDERS),
        ("python", "scripts/hf_offline_proof.py", "measure", "--jobs", "2"),
        ("cross_gzip",),
    ),
)
NODE = {n.name: n for n in NODES}
INPUTS = tuple(sorted({p for n in NODES for p in n.builders} | {"scripts/hf_builder_cascade.py"}))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def file_hash(root: Path, rel: str) -> str | None:
    try:
        return sha256((root / rel).read_bytes())
    except OSError:
        return None


def index_source_commit(root: Path = ROOT) -> str | None:
    """The source commit the committed Hugging Face index describes."""
    try:
        return (json.loads((root / "release/hf-v2.2/MANIFEST.json").read_text()).get("source") or {}).get("commit")
    except (OSError, ValueError):
        return None


def measured_source_commit(name: str, receipt: Path) -> str | None:
    """The commit a proof artifact says its real package measurement is of."""
    try:
        r = json.loads(receipt.read_text())
    except (OSError, ValueError):
        return None
    if name == "cross_gzip":
        return (r.get("source") or {}).get("commit")
    if name == "offline_proof":
        return ((r.get("package") or {}).get("source") or {}).get("commit")
    return None


def node_specs() -> list[dict]:
    return [
        {
            "name": n.name,
            "receipt": n.receipt,
            "note": n.note,
            "builders": list(n.builders),
            "measure": list(n.measure),
            "depends_on": list(n.depends_on),
        }
        for n in NODES
    ]


def native_problems(name: str, receipt: Path, note: Path) -> list[str]:
    """The artifact's own static check. This does not rerun attack rows or rebuild."""
    try:
        if name == "cross_gzip":
            return cg.check(receipt, note)
        if name == "offline_proof":
            return op.check(receipt, note)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        return [f"the committed receipt cannot be checked ({e.__class__.__name__}: {e})"]
    return [f"unknown node {name!r}"]


def scan(root: Path = ROOT) -> dict:
    """A read-only scan of the two artifacts and every builder input they pin."""
    rows = []
    inputs = {p: file_hash(root, p) for p in INPUTS}
    index_source = index_source_commit(root)
    for n in NODES:
        receipt, note = root / n.receipt, root / n.note
        outputs = {p: file_hash(root, p) for p in (n.receipt, n.note)}
        missing = sorted(p for p, h in outputs.items() if h is None)
        pinned = {}
        if receipt.is_file():
            try:
                pinned = json.loads(receipt.read_text()).get("builders_sha256") or {}
            except ValueError:
                pinned = {}
        now = {p: inputs.get(p) for p in n.builders}
        stale = sorted(p for p in n.builders if pinned.get(p) != now[p])
        rows.append({
            "name": n.name,
            "outputs_sha256": outputs,
            "missing_outputs": missing,
            "builders_sha256_now": now,
            "builders_sha256_pinned": {p: pinned.get(p) for p in n.builders},
            "stale_builders": stale,
            "native_bad": [] if missing else native_problems(n.name, receipt, note),
            "depends_on": list(n.depends_on),
            "index_source_commit": index_source,
            "measured_source_commit": measured_source_commit(n.name, receipt),
        })
    return {"schema": SCAN_SCHEMA, "decision": DECISION, "inputs_sha256": inputs,
            "node_specs": node_specs(), "nodes": rows}


def plan_from_scan(sc: dict) -> dict:
    """The topological regeneration plan. A dirty upstream artifact cascades downstream."""
    rows = {r["name"]: r for r in sc["nodes"]}
    dirty: dict[str, list[str]] = {}
    for spec in sc["node_specs"]:
        name = spec["name"]
        row = rows[name]
        reasons = []
        if row["missing_outputs"]:
            reasons.append("an output is absent")
        if row["stale_builders"]:
            reasons.append("a pinned builder changed")
        other_bad = [p for p in row["native_bad"]
                     if not p.startswith("builder scripts changed since the measurement:")]
        if other_bad:
            reasons.append("the artifact's own check does not hold")
        if row.get("index_source_commit") is not None and row.get("measured_source_commit") != row.get("index_source_commit"):
            reasons.append("the real package measurement is not of the committed index's source commit")
        for dep in spec["depends_on"]:
            if dep in dirty:
                reasons.append(f"downstream of `{dep}`, which is being regenerated")
        if reasons:
            dirty[name] = reasons
    ordered = [{"name": spec["name"], "reasons": dirty[spec["name"]],
                "measure": spec["measure"]}
               for spec in sc["node_specs"] if spec["name"] in dirty]
    return {"fixed_point": not ordered, "nodes": ordered,
            "dirty": {k: dirty[k] for k in sorted(dirty)}}


def measure_node(root: Path, spec: dict) -> dict:
    """Run exactly the measurement command of one node. No hash file is edited here."""
    logical = list(spec["measure"])
    cmd = [sys.executable, *logical[1:]]
    p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, errors="replace",
                       check=False)
    return {"node": spec["name"], "command": logical, "exit": p.returncode,
            "stdout_tail": p.stdout[-1200:], "stderr_tail": p.stderr[-1200:]}


def run_cascade(root: Path = ROOT, *, max_passes: int = MAX_PASSES,
                scan_fn=scan, measure_fn=measure_node) -> dict:
    """Regenerate dirty nodes in dependency order and rescan until nothing is dirty."""
    initial = scan_fn(root)
    actions = []
    final = initial
    error = None
    for pass_number in range(1, max_passes + 1):
        before = scan_fn(root)
        final = before
        pl = plan_from_scan(before)
        if pl["fixed_point"]:
            break
        for spec in before["node_specs"]:
            if spec["name"] not in pl["dirty"]:
                continue
            action = measure_fn(root, spec)
            action["pass"] = pass_number
            actions.append(action)
            if action["exit"] != 0:
                error = (f"{spec['name']}: measurement command exited {action['exit']}; "
                         "the cascade stops rather than editing a hash")
                break
        if error:
            break
    final = scan_fn(root)
    final_plan = plan_from_scan(final)
    fixed = error is None and final_plan["fixed_point"]
    if error is None and not fixed:
        error = (f"no fixed point after {max_passes} regeneration pass(es): the scan still "
                 "names dirty nodes")
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "fixed_point": fixed,
        "error": error,
        "max_passes": max_passes,
        "initial_scan": initial,
        "actions": actions,
        "final_scan": final,
        "final_plan": final_plan,
        "node_specs": node_specs(),
        "manual_hash_edits": 0,
        "uploaded": False,
        "limits": [
            "the receipt records regeneration evidence; it is not proof that a person could not edit files",
            "the graph covers the two builder-pinned Hugging Face proof artifacts, not the whole D107 close",
            "the artifact checks are re-read statically here; each measurement command remains the evidence for its own artifact",
        ],
    }


def public_action(a: dict) -> dict:
    """The action fields committed in the receipt: no machine paths or command output."""
    return {"node": a["node"], "command": a["command"], "exit": a["exit"], "pass": a["pass"]}


def public_receipt(r: dict) -> dict:
    return {**r, "actions": [public_action(a) for a in r["actions"]]}


def write_outputs(root: Path, receipt: dict) -> None:
    r = public_receipt(receipt)
    (root / RECEIPT).parent.mkdir(parents=True, exist_ok=True)
    (root / RECEIPT).write_bytes(dumps(r))
    (root / NOTE).write_text(render(r))


def _fmt_list(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) if xs else "none"


def render(r: dict) -> str:
    initial = plan_from_scan(r["initial_scan"])
    lines = [
        "# Hugging Face builder regeneration cascade (generated)", "",
        f"Written by `scripts/hf_builder_cascade.py run` from `{RECEIPT}`; do not edit by hand.",
        "Post hoc engineering evidence (D268). It concerns release-proof regeneration only: no",
        "episode, score or registered quantity is involved. Nothing was uploaded or submitted.", "",
        "## Fixed point", "",
        (f"Fixed point reached: **{'yes' if r['fixed_point'] else 'NO'}**. "
         f"Manual hash edits: {r['manual_hash_edits']}."), "",
    ]
    if r["error"]:
        lines += [f"Error: `{r['error']}`.", ""]
    lines += [
        "## Dependency graph and initial state", "",
        "| node | upstream artifact dependencies | initially dirty because | regeneration command |",
        "|---|---|---|---|",
    ]
    initial_dirty = initial["dirty"]
    for spec in r["node_specs"]:
        lines.append(
            f"| `{spec['name']}` | {_fmt_list(spec['depends_on'])} | "
            f"{'; '.join(initial_dirty.get(spec['name'], ['not dirty']))} | "
            f"`{' '.join(spec['measure'])}` |")
    lines += ["", "## Actions", "", "| pass | node | command | exit |", "|---|---|---|---|"]
    for a in r["actions"]:
        lines.append(f"| {a['pass']} | `{a['node']}` | `{' '.join(a['command'])}` | {a['exit']} |")
    if not r["actions"]:
        lines.append("| — | none | the scan was already at the fixed point | — |")
    lines += [
        "", "## Boundary", "",
        "This cascade covers the cross-gzip receipt and the offline-proof receipt. It does not refresh",
        "the release indexes, paper or arXiv evidence, CI receipts, or the wave-closing ledger, and it does",
        "not weaken those gates. The fixed-point claim is the final scan recorded in the JSON receipt;",
        "the artifact-specific measurement receipts remain the evidence for the artifacts themselves.", "",
    ]
    return "\n".join(lines)


def receipt_problems(root: Path = ROOT) -> list[str]:
    path = root / RECEIPT
    if not path.is_file():
        return [f"{RECEIPT} is absent"]
    try:
        r = json.loads(path.read_text())
    except ValueError:
        return [f"{RECEIPT} is not JSON"]
    bad = []
    if r.get("schema") != SCHEMA:
        return [f"{RECEIPT}: schema is {r.get('schema')!r}"]
    if r.get("decision") != DECISION:
        bad.append(f"decision is {r.get('decision')!r}, not {DECISION}")
    if r.get("node_specs") != node_specs():
        bad.append("the dependency graph in the receipt is not the script's graph")
    if r.get("manual_hash_edits") != 0:
        bad.append("the receipt does not state zero manual hash edits")
    if r.get("uploaded") is not False:
        bad.append("the receipt must state that nothing was uploaded")
    if any(a.get("exit") != 0 for a in r.get("actions", [])):
        bad.append("an action in the committed receipt exited nonzero")
    if not r.get("fixed_point"):
        bad.append("the committed receipt is not a fixed point")
    now = scan(root)
    if r.get("final_scan") != now:
        bad.append("the final scan is stale: builders, proof artifacts, this cascade script or their checks moved")
    if r.get("final_plan") != plan_from_scan(now):
        bad.append("the final plan is not what the current scan gives")
    note = root / NOTE
    if not note.is_file() or note.read_text() != render(r):
        bad.append(f"{NOTE} is not what the receipt renders to")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan", help="print the read-only scan")
    sub.add_parser("plan", help="print the regeneration plan; exit 1 when it is not empty")
    rn = sub.add_parser("run", help="regenerate to a fixed point and write the committed evidence")
    rn.add_argument("--max-passes", type=int, default=MAX_PASSES)
    sub.add_parser("check", help="the committed cascade receipt is the current fixed point")
    args = ap.parse_args(argv)

    if args.cmd == "scan":
        print(dumps(scan()).decode(), end="")
        return 0
    if args.cmd == "plan":
        pl = plan_from_scan(scan())
        print(dumps(pl).decode(), end="")
        return 0 if pl["fixed_point"] else 1
    if args.cmd == "run":
        result = run_cascade(max_passes=args.max_passes)
        write_outputs(ROOT, result)
        for a in result["actions"]:
            print(f"pass {a['pass']} {a['node']}: exit {a['exit']} ({' '.join(a['command'])})")
        if result["fixed_point"]:
            print(f"{RECEIPT}: fixed point reached; no manual hash edits; nothing uploaded")
            return 0
        print(result["error"] or "no fixed point")
        return 2 if not result["error"] or "measurement command exited" not in result["error"] else 1
    bad = receipt_problems()
    print("\n".join(bad) or f"{RECEIPT}: current fixed point")
    return 0 if not bad else 2


if __name__ == "__main__":
    raise SystemExit(main())
