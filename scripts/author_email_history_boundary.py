"""Author-e-mail history boundary: hash-only exception ledger and forward control (D377, post hoc).

    uv run python scripts/author_email_history_boundary.py build       # write BOUNDARY.json/md
    uv run python scripts/author_email_history_boundary.py check       # write nothing; fail closed
    uv run python scripts/author_email_history_boundary.py preflight   # identity the next commit would carry
    uv run python scripts/author_email_history_boundary.py preflight --require-noreply

Pushed history carries commits whose author or committer address is not the
service noreply shape. That history is not rewritten. This script fixes the
boundary at the exact wave-28 integrated head and

* records every such commit reachable from the boundary by commit hash and
  address *shape* only -- no address, and no hash of an address, is written;
* records, by commit hash only, the commits whose tracked content changed the
  number of occurrences of such an address (content exposure that stays
  reachable in history), and that the boundary tree itself holds none;
* gives later heads a control: the boundary commit must stay an ancestor of
  HEAD (no rewrite), the ledger must still be what git says, no commit after
  the boundary may introduce an address that the boundary history does not
  already hold, and no tracked file may hold a non-noreply history address.

Which address a future committer *should* use is an owner/operator choice that
this script does not make: `preflight` reports the shape, and refuses only an
address new to history unless `--require-noreply` is asked for.
`preflight` sees only what the git binary resolves; a shell wrapper or tool that
substitutes the identity at commit time is invisible to it, so `check` after the
commit and before the push is the authority.

Everything is read from the local git object store. No network, provider,
model, episode, container, upload, tag, publication or pull request is part of
this script, and it edits no frozen file or sealed result input.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D377"
LANE = "author-email-history-boundary-control"
SCHEMA = "malha-author-email-history-boundary/1"
BOUNDARY_COMMIT = "a7066b25c494e364eba3c0190b08c62b2af612f7"
BOUNDARY_BRANCH = "hillclimb/w28-integrated-malha"
PREVIOUS_INTEGRATED_HEAD = "758b382ee96fedc8392300fed3824c673b568267"
OUT_DIR = ROOT / "results" / "audit" / "author_email_history_boundary"
RECORD = OUT_DIR / "BOUNDARY.json"
DOC = OUT_DIR / "BOUNDARY.md"

NOREPLY_USER = re.compile(r"^\d+\+[A-Za-z0-9-]+@users\.noreply\.github\.com$")
NOREPLY_BOT = re.compile(r"^\d+\+[A-Za-z0-9-]+\[bot\]@users\.noreply\.github\.com$")
SHAPES = ("service_noreply_user", "service_noreply_bot", "not_service_noreply")
OTHER = "not_service_noreply"
EXIT_OK, EXIT_FAIL, EXIT_INCOMPLETE = 0, 1, 3


class HistoryAbsent(RuntimeError):
    """The pinned boundary history is not in this clone: incomplete, neither red nor green."""


def shape(email: str) -> str:
    if NOREPLY_USER.match(email):
        return "service_noreply_user"
    if NOREPLY_BOT.match(email):
        return "service_noreply_bot"
    return OTHER


def git(*args: str, root: Path | None = None, ok_codes: tuple[int, ...] = (0,)) -> str:
    p = subprocess.run(["git", *args], cwd=root or ROOT, capture_output=True, text=True, check=False)
    if p.returncode not in ok_codes:
        raise RuntimeError(f"git {' '.join(args[:3])}: exit {p.returncode}")
    return p.stdout


def git_ok(*args: str, root: Path | None = None) -> bool:
    return subprocess.run(["git", *args], cwd=root or ROOT, capture_output=True, check=False).returncode == 0


def history_missing(boundary: str = BOUNDARY_COMMIT, root: Path | None = None) -> list[str]:
    missing = []
    if not git_ok("cat-file", "-e", f"{boundary}^{{commit}}", root=root):
        missing.append(f"boundary commit {boundary}")
    elif git(  # a shallow clone holds the commit but not what it reaches
            "rev-parse", "--is-shallow-repository", root=root).strip() == "true":
        missing.append("complete history (shallow clone)")
    return missing


def commit_rows(rev_range: str, root: Path | None = None, first_parent: bool = False) -> list[dict]:
    """One row per commit: hash, parents count, author and committer address (in memory only)."""
    args = ["log", "--topo-order", "--format=%H%x00%P%x00%ae%x00%ce"]
    if first_parent:
        args.append("--first-parent")
    rows = []
    for line in git(*args, rev_range, root=root).splitlines():
        commit, parents, author, committer = line.split("\x00")
        rows.append({"commit": commit, "merge": len(parents.split()) > 1,
                     "author": author, "committer": committer})
    return rows


def shape_counts(rows: list[dict]) -> dict:
    out = {"commits": len(rows)}
    for field in ("author", "committer"):
        out[field] = {s: sum(1 for r in rows if shape(r[field]) == s) for s in SHAPES}
    return out


def identity_set(rows: list[dict]) -> set[str]:
    return {r[f] for r in rows for f in ("author", "committer")}


def public_row(row: dict) -> dict:
    return {"commit": row["commit"], "merge": row["merge"],
            "author_shape": shape(row["author"]), "committer_shape": shape(row["committer"])}


def content_exposure(addresses: list[str], boundary: str, root: Path | None = None) -> dict:
    """Commits whose diff changed the occurrence count of a non-noreply history address."""
    commits: set[str] = set()
    tree_files = 0
    for addr in addresses:
        commits.update(git("log", "--format=%H", f"-S{addr}", boundary, root=root).split())
        tree_files += len(git("grep", "-l", "-F", "-e", addr, boundary, "--", ".",
                              root=root, ok_codes=(0, 1)).splitlines())
    ordered = [c for c in git("rev-list", "--topo-order", boundary, root=root).split() if c in commits]
    return {
        "method": "git pickaxe (-S) for each non-noreply history address over the boundary history; "
                  "git grep -F of the boundary tree",
        "commits_changing_occurrence_count": ordered,
        "boundary_tree_files_holding_an_address": tree_files,
        "reading": "an occurrence added by one listed commit and removed by a later one stays readable "
                   "in history at the earlier commit; the boundary tree itself holds none when the "
                   "count is zero",
    }


def build_record(boundary: str = BOUNDARY_COMMIT, previous: str = PREVIOUS_INTEGRATED_HEAD,
                 root: Path | None = None) -> dict:
    missing = history_missing(boundary, root)
    if missing:
        raise HistoryAbsent("; ".join(missing))
    rows = commit_rows(boundary, root)
    idents = identity_set(rows)
    other = sorted(a for a in idents if shape(a) == OTHER)
    exceptions = [public_row(r) for r in rows
                  if OTHER in (shape(r["author"]), shape(r["committer"]))]
    last_wave = commit_rows(f"{previous}..{boundary}", root, first_parent=True) \
        if git_ok("cat-file", "-e", f"{previous}^{{commit}}", root=root) else []
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "post_hoc": True,
        "boundary": {
            "commit": boundary,
            "branch": BOUNDARY_BRANCH,
            "previous_integrated_head": previous,
            "meaning": "every commit reachable from this commit is pushed history and is not rewritten; "
                       "the forward control applies to commits after it",
        },
        "privacy": {
            "addresses_written": 0,
            "address_hashes_written": 0,
            "rule": "commits are named by hash and address shape only",
        },
        "shape_definitions": {
            "service_noreply_user": NOREPLY_USER.pattern,
            "service_noreply_bot": NOREPLY_BOT.pattern,
            "not_service_noreply": "any other address",
        },
        "history_shape_counts": shape_counts(rows),
        "distinct_addresses_by_shape": {s: sum(1 for a in idents if shape(a) == s) for s in SHAPES},
        "exception_commits": {
            "definition": "commits reachable from the boundary whose author or committer address is "
                          "not the service noreply shape",
            "count": len(exceptions),
            "merges": sum(1 for r in exceptions if r["merge"]),
            "rows": exceptions,
        },
        "last_integration_first_parent": {
            "range": f"{previous}..{boundary}",
            "shape_counts": shape_counts(last_wave),
            "mixed_author_shapes": sum(
                1 for s in SHAPES if any(shape(r["author"]) == s for r in last_wave)) > 1,
            "rows": [public_row(r) for r in last_wave],
        },
        "content_exposure": content_exposure(other, boundary, root),
        "forward_control": {
            "command": "uv run python scripts/author_email_history_boundary.py check",
            "fails_when": [
                "the boundary commit is not an ancestor of HEAD (history was rewritten or replaced)",
                "this record or its rendering is not what the script writes from git now",
                ("a commit after the boundary carries an author or committer address that no commit "
                "reachable from the boundary carries"),
                "a tracked file holds a non-noreply address that history carries",
            ],
            "does_not_decide": "which of the addresses already in history a future committer uses; "
                               "post-boundary commits of the not_service_noreply shape are reported, "
                               "not refused, because that policy is an owner/operator choice",
            "incomplete_when": "the boundary history is not in the clone (exit 3; neither red nor green)",
            "new_address_route": "a dated DECISIONS entry and a successor boundary record; never a "
                                 "history rewrite",
            "preflight": "uv run python scripts/author_email_history_boundary.py preflight "
                         "[--require-noreply]",
            "preflight_limit": "preflight reads the identity the git binary resolves from configuration "
                               "and environment; an identity substituted at commit time by a shell "
                               "wrapper or a tool is not visible to it, so the authority is `check` "
                               "after the commit and before the push",
        },
        "not_claimed": [
            "no history is rewritten, filtered, squashed or force-pushed",
            "no owner decision about committer identity is made or implied",
            "no address is removed from git history or from hosting-provider caches",
            "no validation, release, reproduction, publication or closure status changes",
        ],
    }


def render(rec: dict) -> str:
    h = rec["history_shape_counts"]
    w = rec["last_integration_first_parent"]
    ce = rec["content_exposure"]
    lines = [
        "# Author-e-mail history boundary",
        "",
        "Generated by `scripts/author_email_history_boundary.py`; do not edit by hand.",
        "",
        (f"Decision {rec['decision']} (post hoc). Boundary: `{rec['boundary']['commit']}` on "
        f"`{rec['boundary']['branch']}`. {rec['boundary']['meaning'].capitalize()}."),
        "",
        ("No address and no hash of an address is written here; commits are named by hash and "
        "address shape only."),
        "",
        "## Shapes over the boundary history",
        "",
        f"Commits reachable from the boundary: {h['commits']}.",
        "",
        "| Shape | Author | Committer | Distinct addresses |",
        "|---|---:|---:|---:|",
    ]
    for s in SHAPES:
        lines.append(f"| `{s}` | {h['author'][s]} | {h['committer'][s]} | "
                     f"{rec['distinct_addresses_by_shape'][s]} |")
    ex = rec["exception_commits"]
    lines += [
        "",
        "## Exception commits (kept, not rewritten)",
        "",
        (f"{ex['count']} commits ({ex['merges']} merges) carry an author or committer address that is "
        "not the service noreply shape. The full hash list is in `BOUNDARY.json` "
        "(`exception_commits.rows`)."),
        "",
        "## Last integration, first parent",
        "",
        f"Range `{w['range']}`: {w['shape_counts']['commits']} first-parent commits; author shapes "
        + ", ".join(f"`{s}` {w['shape_counts']['author'][s]}" for s in SHAPES)
        + f". Mixed author shapes: {'yes' if w['mixed_author_shapes'] else 'no'}.",
        "",
        "## Content exposure",
        "",
        f"Commits whose tracked content changed the occurrence count of a non-noreply history "
        f"address: {len(ce['commits_changing_occurrence_count'])}"
        + (" (" + ", ".join(f"`{c[:12]}`" for c in ce["commits_changing_occurrence_count"]) + ")"
           if ce["commits_changing_occurrence_count"] else "")
        + f". Boundary-tree files holding such an address: {ce['boundary_tree_files_holding_an_address']}. "
        + ce["reading"].capitalize() + ".",
        "",
        "## Forward control",
        "",
        f"`{rec['forward_control']['command']}` fails when:",
        "",
    ]
    lines += [f"- {x}" for x in rec["forward_control"]["fails_when"]]
    lines += [
        "",
        f"It does not decide {rec['forward_control']['does_not_decide']}.",
        "",
        f"Incomplete, not failed: {rec['forward_control']['incomplete_when']}.",
        "",
        f"A new address is admitted only by {rec['forward_control']['new_address_route']}.",
        "",
        f"Before committing: `{rec['forward_control']['preflight']}`.",
        "",
        f"Limit: {rec['forward_control']['preflight_limit']}.",
        "",
        "## Not claimed",
        "",
    ]
    lines += [f"- {x}" for x in rec["not_claimed"]]
    return "\n".join(lines) + "\n"


def outputs() -> dict[Path, str]:
    rec = build_record()
    return {RECORD: json.dumps(rec, indent=2, sort_keys=True) + "\n", DOC: render(rec)}


def forward_findings(boundary: str = BOUNDARY_COMMIT, head: str = "HEAD",
                     root: Path | None = None, scan_tree: bool = True) -> dict:
    """Read HEAD against the boundary. Addresses stay in memory; findings name hashes and shapes."""
    missing = history_missing(boundary, root)
    if missing:
        raise HistoryAbsent("; ".join(missing))
    known = identity_set(commit_rows(boundary, root))
    ancestor = git_ok("merge-base", "--is-ancestor", boundary, head, root=root)
    later = commit_rows(f"{boundary}..{head}", root)
    novel = [{**public_row(r),
              "novel_fields": [f for f in ("author", "committer") if r[f] not in known]}
             for r in later if r["author"] not in known or r["committer"] not in known]
    tree_files: list[str] = []
    if scan_tree:
        for addr in sorted(a for a in known | identity_set(later) if shape(a) == OTHER):
            tree_files += git("grep", "-l", "-F", "-e", addr, "--", ".",
                              root=root, ok_codes=(0, 1)).splitlines()
    failures = []
    if not ancestor:
        failures.append("boundary_commit_not_an_ancestor_of_head")
    if novel:
        failures.append("post_boundary_commit_with_address_new_to_history")
    if tree_files:
        failures.append("tracked_file_holds_non_noreply_history_address")
    return {
        "boundary_is_ancestor_of_head": ancestor,
        "post_boundary_shape_counts": shape_counts(later),
        "post_boundary_not_service_noreply_commits": [
            public_row(r) for r in later if OTHER in (shape(r["author"]), shape(r["committer"]))],
        "novel_address_commits": novel,
        "tracked_files_holding_address": sorted(set(tree_files)),
        "failures": failures,
    }


def stale_outputs() -> list[str]:
    return [str(p.relative_to(ROOT)) for p, text in outputs().items()
            if not p.exists() or p.read_text() != text]


def preflight(require_noreply: bool, root: Path | None = None,
              boundary: str = BOUNDARY_COMMIT) -> tuple[int, dict]:
    idents = {}
    for field, var in (("author", "GIT_AUTHOR_IDENT"), ("committer", "GIT_COMMITTER_IDENT")):
        m = re.search(r"<([^<>]*)>", git("var", var, root=root))
        idents[field] = m.group(1) if m else ""
    known = None if history_missing(boundary, root) else identity_set(commit_rows(boundary, root))
    report = {f: {"shape": shape(a),
                  "already_in_boundary_history": None if known is None else a in known}
              for f, a in idents.items()}
    failures = []
    if any(r["already_in_boundary_history"] is False for r in report.values()):
        failures.append("configured_address_is_new_to_history")
    if require_noreply and any(r["shape"] == OTHER for r in report.values()):
        failures.append("configured_address_is_not_service_noreply")
    report["failures"] = failures
    report["history_available"] = known is not None
    return (EXIT_FAIL if failures else EXIT_OK), report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    pf = sub.add_parser("preflight")
    pf.add_argument("--require-noreply", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "build":
            for path, text in outputs().items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                print(f"wrote {path.relative_to(ROOT)}")
            return EXIT_OK
        if args.cmd == "check":
            stale = stale_outputs()
            found = forward_findings()
            failures = list(found["failures"]) + (["boundary_record_stale"] if stale else [])
            print(json.dumps({**found, "stale_outputs": stale, "failures": failures},
                             indent=2, sort_keys=True))
            return EXIT_FAIL if failures else EXIT_OK
        code, report = preflight(args.require_noreply)
        print(json.dumps(report, indent=2, sort_keys=True))
        return code
    except HistoryAbsent as exc:
        print(f"INCOMPLETE (neither red nor green): boundary history absent: {exc}", file=sys.stderr)
        return EXIT_INCOMPLETE


if __name__ == "__main__":
    raise SystemExit(main())
