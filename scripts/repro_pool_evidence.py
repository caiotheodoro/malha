"""A machine-readable matrix of the tracked container evidence for one reference commit.

    uv run python scripts/repro_pool_evidence.py write --reference-commit <commit> \
        --out results/repro/pool_env/container_evidence_matrix_w16.json
    uv run python scripts/repro_pool_evidence.py check

The container receipts already carry their own scope claims. This artifact puts those
claims beside the two distinctions a receipt alone cannot settle for a reader: whether
the receipt's commit is the reference commit itself, and whether the inputs of the pool
run changed between the receipt's commit and that reference. It is generated from the
tracked receipts and git objects, carries no timestamp, and is checked byte-for-byte by
recomputing it.

The matrix is deliberately narrow. It is about tracked container receipts. A sample
row is never full-pool reproduction; a same-input row is not exact-reference execution;
a GitHub-hosted row is never third-party evidence by itself, and any Actions API
corroboration is outside this matrix. Absence fields mean absence from the tracked container
receipts in this tree, not proof that no other evidence exists anywhere.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha.repro_pool_container_evidence/1"
MATRIX = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w16.json"
RECEIPT_GLOB = "container_receipt*.json"

_spec = importlib.util.spec_from_file_location(
    "repro_pool_container_for_evidence", ROOT / "scripts" / "repro_pool_container.py"
)
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)

FULL = "full_pool_reproduction"
LATER = "commits_later_than_the_receipt"
OTHER_MACHINE = "other_machines"
HOSTED = "hosted_execution"
THIRD_PARTY = "third_party_execution"


def _git(*args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    return r.stdout.decode().strip() if r.returncode == 0 else None


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hex40(x) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}", str(x)))


def input_changes(commit: str, reference: str) -> list[str] | None:
    """The pool-input paths differing between two commits, or None when either is absent."""
    if not (_hex40(commit) and _hex40(reference)):
        return None
    if _git("cat-file", "-e", f"{commit}^{{commit}}") is None:
        return None
    if _git("cat-file", "-e", f"{reference}^{{commit}}") is None:
        return None
    changed = _git("diff", "--name-only", commit, reference, "--", *C.POOL_INPUT_PATHS)
    return sorted(x for x in (changed or "").splitlines() if x)


def receipt_paths() -> list[Path]:
    d = ROOT / "results" / "repro" / "pool_env"
    return sorted(d.glob(RECEIPT_GLOB))


def _scope_and_effect(r: dict) -> tuple[str, str]:
    requested = r.get("pool_scope") or "sample"  # the D201/v1 receipt predates the field
    effective = requested if r.get("outcome") in (
        "reproduced_sample", "reproduced_full", "mismatch") else "none"
    return requested, effective


def _evidence_class(outcome: str, scope: str, relation: str, runner_kind: str = "local") -> str:
    if outcome == "mismatch":
        return "mismatch_not_reproduction"
    if outcome not in ("reproduced_sample", "reproduced_full"):
        return "no_reproduction"
    kind = "full" if outcome == "reproduced_full" and scope == "full" else "sample"
    runner = "hosted" if runner_kind == "github-actions" else "local"
    if relation == "exact_reference_commit":
        return f"exact_reference_{kind}_{runner}_container"
    if relation == "same_inputs_as_reference":
        return f"current_input_{kind}_{runner}_container"
    return f"historical_{kind}_{runner}_container"


def _never_evidence_for(r: dict, effective_scope: str) -> list[str]:
    never = [LATER, OTHER_MACHINE]
    if (r.get("runner") or {}).get("kind") == "local":
        never.append(HOSTED)
    never.append(THIRD_PARTY)
    if not (r.get("outcome") == "reproduced_full" and effective_scope == "full"):
        never.insert(0, FULL)
    return never


def receipt_row(path: Path, reference: str) -> dict:
    data = path.read_bytes()
    r = json.loads(data.decode())
    commit = str(r.get("git_commit"))
    outcome = str(r.get("outcome"))
    requested, effective = _scope_and_effect(r)
    changes = input_changes(commit, reference)
    exact = commit == reference
    if exact:
        relation = "exact_reference_commit"
    elif changes is None:
        relation = "commit_missing_from_clone"
    elif not changes:
        relation = "same_inputs_as_reference"
    else:
        relation = "inputs_changed_since_receipt"
    inner = r.get("inner_receipt") or {}
    pc = inner.get("pool_check") or {}
    run = r.get("run") or {}
    image = r.get("image") or {}
    full = outcome == "reproduced_full" and effective == "full"
    reproduced = outcome in ("reproduced_sample", "reproduced_full")
    runner_kind = (r.get("runner") or {}).get("kind")
    klass = _evidence_class(outcome, effective, relation, runner_kind)
    may = [] if not reproduced else [klass]
    if reproduced and relation == "exact_reference_commit":
        runner = "hosted" if runner_kind == "github-actions" else "local"
        may.append(f"current_input_{'full' if full else 'sample'}_{runner}_container")
    return {
        "file": str(path.relative_to(ROOT)),
        "receipt_sha256": _sha256(data),
        "receipt_problems": C.receipt_problems(r),
        "git_commit": commit,
        "harness_version": r.get("harness_version", 1),
        "outcome": outcome,
        "requested_scope": requested,
        "effective_scope": effective,
        "runner_kind": runner_kind,
        "worlds_regenerated": pc.get("worlds_regenerated", 0),
        "worlds_matching": pc.get("worlds_matching", 0),
        "exact_inspected_image_reference": bool(
            run and image.get("id") and run.get("image_reference") == image.get("id")
        ),
        "counts_as_full_pool_reproduction": full,
        "reference_relation": relation,
        "exact_reference_commit": exact,
        "inputs_current_at_reference": bool(exact or changes == []),
        "input_changes_at_reference": changes,
        "evidence_class": klass,
        "may_be_cited_as": may,
        "never_evidence_for": _never_evidence_for(r, effective),
    }


def _any(rows: list[dict], *, exact: bool | None, outcome: str, runner: str | None = "local") -> bool:
    return any(
        row["outcome"] == outcome and (runner is None or row["runner_kind"] == runner)
        and (exact is None or row["exact_reference_commit"] is exact)
        for row in rows
    )


def build_matrix(reference_commit: str, reference_label: str = "the reference commit") -> dict:
    """The deterministic rendering. Raises ValueError when the reference is absent or a
    tracked receipt does not pass the container receipt reader."""
    reference_commit = reference_commit.strip()
    tree = _git("rev-parse", f"{reference_commit}^{{tree}}") if _hex40(reference_commit) else None
    if not tree:
        raise ValueError(f"reference commit {reference_commit!r} is not in this clone")
    rows = [receipt_row(p, reference_commit) for p in receipt_paths()]
    problems = [(r["file"], r["receipt_problems"]) for r in rows if r["receipt_problems"]]
    if problems:
        detail = "; ".join(f"{f}: {', '.join(p)}" for f, p in problems)
        raise ValueError(f"tracked container receipt problems: {detail}")

    exact_sample_local = _any(rows, exact=True, outcome="reproduced_sample", runner="local")
    exact_sample_hosted = _any(rows, exact=True, outcome="reproduced_sample", runner="github-actions")
    exact_full_local = _any(rows, exact=True, outcome="reproduced_full", runner="local")
    exact_full_hosted = _any(rows, exact=True, outcome="reproduced_full", runner="github-actions")
    exact_full_any = _any(rows, exact=True, outcome="reproduced_full", runner=None)
    current_full_local = any(
        r["outcome"] == "reproduced_full" and r["inputs_current_at_reference"]
        and r["runner_kind"] == "local" for r in rows)
    current_full_hosted = any(
        r["outcome"] == "reproduced_full" and r["inputs_current_at_reference"]
        and r["runner_kind"] == "github-actions" for r in rows)
    current_full_any = any(
        r["outcome"] == "reproduced_full" and r["inputs_current_at_reference"] for r in rows)
    any_full = any(r["outcome"] == "reproduced_full" for r in rows)
    hosted_repro = any(
        r["outcome"] in ("reproduced_sample", "reproduced_full")
        and r["runner_kind"] == "github-actions" for r in rows)
    absent = []
    if not exact_full_any:
        absent.append("full_pool_container_reproduction")
    if not hosted_repro:
        absent.append("hosted_execution")
    absent.append("third_party_execution")
    return {
        "schema": SCHEMA,
        "what": "tracked container receipts classified against one reference commit; scope, "
                "input currency and exactness are separate claims",
        "reference": {
            "label": reference_label,
            "commit": reference_commit,
            "tree": tree,
        },
        "input_paths": list(C.POOL_INPUT_PATHS),
        "rows": rows,
        "claims": {
            "exact_reference_sample_local_container_reproduction": exact_sample_local,
            "exact_reference_sample_hosted_container_reproduction": exact_sample_hosted,
            "exact_reference_full_pool_local_container_reproduction": exact_full_local,
            "exact_reference_full_pool_hosted_container_reproduction": exact_full_hosted,
            "exact_reference_full_pool_container_reproduction_any_runner": exact_full_any,
            "current_input_full_pool_local_container_reproduction_at_reference": current_full_local,
            "current_input_full_pool_hosted_container_reproduction_at_reference": current_full_hosted,
            "current_input_full_pool_container_reproduction_at_reference_any_runner": current_full_any,
            "any_tracked_full_pool_container_reproduction": any_full,
            "hosted_container_reproduction_in_tracked_container_receipts": hosted_repro,
            "third_party_container_reproduction_in_tracked_container_receipts": False,
            "sample_rows_counted_as_full_pool": sum(
                1 for r in rows
                if r["effective_scope"] != "full" and r["counts_as_full_pool_reproduction"]),
            "tracked_container_evidence_absent_at_reference": absent,
        },
        "reading": [
            "A sample row is never full-pool reproduction, however many sampled worlds match.",
            ("Same inputs means none of input_paths differs between the receipt commit and the "
             "reference; it does not mean the container was built or run at the reference commit."),
            ("Exact reference evidence requires the receipt's git_commit to equal the reference "
             "commit; a current-input receipt of an earlier commit is not exact evidence."),
            ("Exact and current-input full-pool aggregates are runner-specific; an any-runner "
             "aggregate never reattributes hosted execution as local or local execution as hosted."),
            ("Hosted and third-party fields here describe container evidence in the tracked "
             "container receipts. They do not judge Actions API corroboration, which the "
             "D321, D336, D342, D356 and D368 bindings handle separately."),
            ("The matrix does not judge non-container pool reports or hosted validation receipts; "
             "its full-pool absence is specifically the absence of full-pool container evidence."),
        ],
    }


def semantic_problems(m: dict) -> list[str]:
    """Invariants that must remain true even if the renderer is changed later."""
    bad = []
    rows = m.get("rows") or []
    claims = m.get("claims") or {}
    for row in rows:
        outcome = row.get("outcome")
        scope = row.get("effective_scope")
        full = outcome == "reproduced_full" and scope == "full"
        if row.get("counts_as_full_pool_reproduction") != full:
            bad.append(f"{row.get('file')}: the full-pool bit does not follow from outcome+scope")
        if outcome == "reproduced_sample" and row.get("counts_as_full_pool_reproduction"):
            bad.append(f"{row.get('file')}: a sample row is counted as full-pool evidence")
        if outcome == "reproduced_sample" and FULL not in row.get("never_evidence_for", []):
            bad.append(f"{row.get('file')}: a sample row does not exclude full-pool evidence")
        if THIRD_PARTY not in row.get("never_evidence_for", []):
            bad.append(f"{row.get('file')}: a container row does not exclude third-party execution")
        if row.get("runner_kind") == "local" and HOSTED not in row.get("never_evidence_for", []):
            bad.append(f"{row.get('file')}: a local row does not exclude hosted execution")
        if row.get("exact_reference_commit"):
            if row.get("reference_relation") != "exact_reference_commit":
                bad.append(f"{row.get('file')}: exactness and its relation disagree")
            if row.get("inputs_current_at_reference") is not True:
                bad.append(f"{row.get('file')}: an exact reference row is not input-current")
        elif "exact_reference" in str(row.get("evidence_class")):
            bad.append(f"{row.get('file')}: non-exact evidence uses an exact-reference class")
        if outcome in ("reproduced_sample", "reproduced_full"):
            if row.get("runner_kind") == "github-actions" and \
                    "_hosted_container" not in str(row.get("evidence_class")):
                bad.append(f"{row.get('file')}: a hosted reproduction does not use a hosted class")
            if row.get("runner_kind") == "local" and \
                    "_local_container" not in str(row.get("evidence_class")):
                bad.append(f"{row.get('file')}: a local reproduction does not use a local class")
    if claims.get("sample_rows_counted_as_full_pool") != 0:
        bad.append("at least one sample row is counted as full-pool evidence")
    hosted_repro = any(
        r.get("outcome") in ("reproduced_sample", "reproduced_full")
        and r.get("runner_kind") == "github-actions" for r in rows)
    if claims.get("hosted_container_reproduction_in_tracked_container_receipts") != hosted_repro:
        bad.append("the hosted-reproduction aggregate does not follow from the rows")
    def exact_full(runner: str | None) -> bool:
        return any(
            r.get("exact_reference_commit") and r.get("outcome") == "reproduced_full"
            and r.get("effective_scope") == "full"
            and (runner is None or r.get("runner_kind") == runner) for r in rows)

    def current_full(runner: str | None) -> bool:
        return any(
            r.get("outcome") == "reproduced_full" and r.get("inputs_current_at_reference")
            and (runner is None or r.get("runner_kind") == runner) for r in rows)

    def exact_sample(runner: str | None) -> bool:
        return any(
            r.get("exact_reference_commit") and r.get("outcome") == "reproduced_sample"
            and (runner is None or r.get("runner_kind") == runner) for r in rows)

    exact_aggregates = (
        ("exact_reference_sample_local_container_reproduction", exact_sample("local")),
        ("exact_reference_sample_hosted_container_reproduction", exact_sample("github-actions")),
        ("exact_reference_full_pool_local_container_reproduction", exact_full("local")),
        ("exact_reference_full_pool_hosted_container_reproduction", exact_full("github-actions")),
        ("exact_reference_full_pool_container_reproduction_any_runner", exact_full(None)),
    )
    for key, want in exact_aggregates:
        if claims.get(key) is not want:
            bad.append(f"the {key} aggregate does not follow from the rows")
    current_aggregates = (
        ("current_input_full_pool_local_container_reproduction_at_reference", current_full("local")),
        ("current_input_full_pool_hosted_container_reproduction_at_reference", current_full("github-actions")),
        ("current_input_full_pool_container_reproduction_at_reference_any_runner", current_full(None)),
    )
    for key, want in current_aggregates:
        if claims.get(key) is not want:
            bad.append(f"the {key} aggregate does not follow from the rows")
    if exact_full(None) and "full_pool_container_reproduction" in claims.get(
            "tracked_container_evidence_absent_at_reference", []):
        bad.append("full-pool evidence is both present and listed absent")
    return bad


def render(m: dict) -> str:
    return json.dumps(m, indent=1) + "\n"


def check_matrix(path: Path) -> list[str]:
    if not path.exists():
        return [f"no matrix at {path}"]
    text = path.read_text()
    try:
        m = json.loads(text)
    except json.JSONDecodeError as exc:
        return [f"the matrix is not JSON: {exc}"]
    if m.get("schema") != SCHEMA:
        return [f"schema is {m.get('schema')!r}, not {SCHEMA!r}"]
    reference = str((m.get("reference") or {}).get("commit"))
    try:
        expected = build_matrix(reference, str((m.get("reference") or {}).get("label")))
    except ValueError as exc:
        return [str(exc)]
    bad = [] if expected == m else [("the matrix is not the deterministic rendering of the "
                                     "tracked receipts and git objects at its reference commit")]
    bad += semantic_problems(m)
    if "/home/" in text or "/Users/" in text:
        bad.append("the matrix holds a home path")
    return bad


def cmd_write(a) -> int:
    try:
        m = build_matrix(a.reference_commit, a.reference_label)
    except ValueError as exc:
        print(f"repro_pool_evidence write: REFUSED: {exc}", file=sys.stderr)
        return 3
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(m))
    exact = m["claims"]["exact_reference_sample_local_container_reproduction"]
    full_local = m["claims"]["exact_reference_full_pool_local_container_reproduction"]
    full_hosted = m["claims"]["exact_reference_full_pool_hosted_container_reproduction"]
    print(f"repro_pool_evidence: wrote {out}; exact-reference local sample {exact}, "
          f"exact-reference full-pool local {full_local}, hosted {full_hosted}; "
          "sample is not counted as full-pool evidence")
    return 0


def cmd_check(a) -> int:
    if a.matrix:
        paths = [Path(a.matrix)]
    else:
        paths = sorted((ROOT / "results" / "repro" / "pool_env").glob("container_evidence_matrix*.json"))
    if not paths:
        print("repro_pool_evidence check: no tracked evidence matrix", file=sys.stderr)
        return 1
    failed = False
    for path in paths:
        bad = check_matrix(path)
        for b in bad:
            print(f"repro_pool_evidence check: {path.name}: {b}", file=sys.stderr)
        if bad:
            failed = True
            continue
        m = json.loads(path.read_text())
        c = m["claims"]
        print(f"repro_pool_evidence check: ok: {path.name}; reference "
              f"{m['reference']['commit'][:12]}; exact-reference local sample "
              f"{c['exact_reference_sample_local_container_reproduction']}, exact-reference "
              f"full-pool local {c['exact_reference_full_pool_local_container_reproduction']}, "
              f"hosted {c['exact_reference_full_pool_hosted_container_reproduction']}; "
              "no sample row counts as full-pool reproduction")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.add_argument("--reference-commit", required=True)
    w.add_argument("--reference-label", default="the reference commit")
    w.add_argument("--out", default=str(MATRIX))
    w.set_defaults(fn=cmd_write)
    c = sub.add_parser("check")
    c.add_argument("--matrix", help="one matrix; default checks every tracked container_evidence_matrix*.json")
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
