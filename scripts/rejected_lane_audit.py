"""What a rejected lane branch holds that the integrated head does not (D131).

    uv run python scripts/rejected_lane_audit.py            # write the audit of the lane below
    uv run python scripts/rejected_lane_audit.py --check    # recompute and compare

An integration that rejects a lane says why in prose. This script computes the part of
that reason git can decide, from three commits: the lane's head, the commit it branched
from, and the integrated head that did not merge it. For every path the lane changed it
says which D107 layer the path is in (scripts/release_ordering.py) and what became of
the change:

  identical_at_head   the integrated head has the lane's bytes
  rebuilt_at_head     the integrated head has its own later bytes for the path
  absent_at_head      the integrated head still has the bytes of the branch point

A path is `machinery` when it is code or a build file; for those the lines the lane
added are counted, and how many of them the integrated head has. Nothing here reads a
line for meaning: which added lines are worth taking is a reading, and the reading for
this lane is in docs/DECISIONS.md D131. The three commits are fixed, so the output is
the same at any later head. A clone without one of them cannot recompute it: `--check`
says so and exits 3, and it is not a step of `make validate` for that reason (the lane's
head is not an ancestor of any integrated head).
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_ordering as ro

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-rejected-lane-audit/1"
DECISION = "D131"
OUT_DIR = "results/audit/rejected_lanes"
MACHINERY_SUFFIXES = (".py", ".sh", ".yml", ".yaml", ".toml", ".mk")
MACHINERY_NAMES = ("Makefile",)
# lane -> (branch, lane head, branch point, integrated head that rejected it, where it says so)
LANES = {
    "release-order-w6-closure": {
        "branch": "hillclimb/w7/malha-release-order-w6-closure",
        "rejected": "e5a633fc21d65b6d00f3d603a8f46f70ce1d353d",
        "base": "771203d0e14e71ac3329ca29db19bd8dd5f75b2d",
        "head": "89d2064ef14a4e49a0b0cb8aba317fd4a4b9fe0a",
        "rejected_in": "docs/W7_INTEGRATION_REPORT.md",
    },
}


def git_bytes(repo: Path, *args: str) -> bytes | None:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)
    return p.stdout if p.returncode == 0 else None


def blob_id(repo: Path, ref: str, path: str) -> str | None:
    out = git_bytes(repo, "rev-parse", "--verify", "-q", f"{ref}:{path}")
    return out.decode().strip() if out else None


def is_machinery(path: str) -> bool:
    return path.endswith(MACHINERY_SUFFIXES) or Path(path).name in MACHINERY_NAMES


def added_lines(repo: Path, base: str, rejected: str, path: str) -> list[str]:
    """Non-blank lines the lane added to a path, stripped, in order."""
    out = git_bytes(repo, "diff", "--no-renames", "-U0", base, rejected, "--", path) or b""
    return [ln[1:].strip() for ln in out.decode("utf-8", "replace").splitlines()
            if ln.startswith("+") and not ln.startswith("+++") and ln[1:].strip()]


def audit(repo: Path, lane: str, spec: dict) -> dict:
    base, rej, head = spec["base"], spec["rejected"], spec["head"]
    missing = [c for c in (base, rej, head) if not ro.has_commit(c, repo)]
    if missing:
        raise LookupError(", ".join(missing))
    names = (git_bytes(repo, "diff", "--name-only", "-z", "--no-renames", base, rej) or b"")
    paths = sorted(n.decode("utf-8", "surrogateescape") for n in names.split(b"\0") if n)
    rows = []
    for path in paths:
        b, r, h = (blob_id(repo, c, path) for c in (base, rej, head))
        fate = ("identical_at_head" if r == h else
                "absent_at_head" if h == b else "rebuilt_at_head")
        row = {"path": path, "layer": ro.layer_of(path), "machinery": is_machinery(path),
               "fate": fate, "blob_base": b, "blob_rejected": r, "blob_head": h}
        if not row["machinery"]:
            # a generated file names the commit it was built from; count the branch point's id
            for key, ref in (("rejected", rej), ("head", head)):
                data = git_bytes(repo, "show", f"{ref}:{path}")
                row[f"names_base_commit_in_{key}"] = (None if data is None
                                                      else data.count(base.encode()))
        else:
            added = added_lines(repo, base, rej, path)
            at_head = (git_bytes(repo, "show", f"{head}:{path}") or b"").decode("utf-8", "replace")
            have = {ln.strip() for ln in at_head.splitlines()}
            row["lines_added_by_lane"] = len(added)
            row["lines_added_by_lane_at_head"] = sum(ln in have for ln in added)
        rows.append(row)
    commits = []
    log = git_bytes(repo, "rev-list", "--reverse", f"{base}..{rej}") or b""
    for c in log.decode().split():
        touched = (git_bytes(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z",
                             "--no-renames", c) or b"")
        layers = sorted({ro.layer_of(n.decode("utf-8", "surrogateescape")) or "source"
                         for n in touched.split(b"\0") if n})
        commits.append({"commit": c, "layers": layers,
                        "is_ancestor_of_head": ro.is_ancestor(c, head, repo)})
    by_fate: dict[str, int] = {}
    for row in rows:
        by_fate[row["fate"]] = by_fate.get(row["fate"], 0) + 1
    machinery = [r for r in rows if r["machinery"]]
    return {
        "schema": SCHEMA, "decision": DECISION, "lane": lane, "branch": spec["branch"],
        "rejected_in": spec["rejected_in"],
        "commits": {"rejected": rej, "base": base, "head": head},
        "base_is_merge_base_with_head": (git_bytes(repo, "merge-base", rej, head) or b"")
        .decode().strip() == base,
        "rejected_is_ancestor_of_head": ro.is_ancestor(rej, head, repo),
        "lane_changed_source": ro.source_digest(rej, repo) != ro.source_digest(base, repo),
        "source_digest_base": ro.source_digest(base, repo),
        "source_digest_rejected": ro.source_digest(rej, repo),
        "head_changed_source_since_base": ro.source_digest(head, repo) != ro.source_digest(base, repo),
        "lane_commits": commits,
        "paths_changed_by_lane": len(rows),
        "paths_by_fate": dict(sorted(by_fate.items())),
        "paths_by_layer": {k: sum((r["layer"] or "source") == k for r in rows)
                           for k in sorted({r["layer"] or "source" for r in rows})},
        "machinery_paths": [r["path"] for r in machinery],
        "generated_paths_taken_from_lane": [r["path"] for r in rows if not r["machinery"]
                                            and r["fate"] == "identical_at_head"],
        "generated_paths_not_rebuilt_at_head": [r["path"] for r in rows if not r["machinery"]
                                                and r["fate"] == "absent_at_head"],
        "rows": rows,
    }


def render_md(a: dict) -> str:
    c = a["commits"]
    L = [f"# Rejected lane `{a['lane']}`: what the integrated head does not have (generated)", "",
         (f"Generated by `scripts/rejected_lane_audit.py` from git; `--check` recomputes it "
         f"where the three commits exist. No figure below is typed. Decision: {a['decision']}. "
         f"The reading of these rows is in `docs/DECISIONS.md` {a['decision']}; this file "
         "holds only what git decides."), "",
         f"- Lane branch `{a['branch']}`, head `{c['rejected']}`.",
         f"- Branch point `{c['base']}`; it is "
         + ("" if a["base_is_merge_base_with_head"] else "NOT ")
         + "the merge base with the integrated head.",
         f"- Integrated head that did not merge it: `{c['head']}` (`{a['rejected_in']}`). "
         "The lane head is " + ("" if a["rejected_is_ancestor_of_head"] else "not ")
         + "an ancestor of it.",
         "- The lane " + ("changed" if a["lane_changed_source"] else "changed no")
         + " path outside the D107 layers (source digest at the branch point "
         f"`{a['source_digest_base']}`, at the lane head `{a['source_digest_rejected']}`).",
         "- The integrated head " + ("changed" if a["head_changed_source_since_base"] else "did not change")
         + " the source since the branch point.",
         f"- Paths the lane changed: {a['paths_changed_by_lane']}; by layer: "
         + ", ".join(f"{k} {v}" for k, v in a["paths_by_layer"].items()) + "; by fate: "
         + ", ".join(f"`{k}` {v}" for k, v in a["paths_by_fate"].items()) + ".",
         (f"- Generated files the integrated head took from the lane byte for byte: "
         f"{len(a['generated_paths_taken_from_lane'])}. Generated files the lane rebuilt and "
         f"the integrated head did not: {len(a['generated_paths_not_rebuilt_at_head'])}."), "",
         "## Lane commits", "", "| commit | layers touched | ancestor of the integrated head |",
         "|---|---|---|"]
    for k in a["lane_commits"]:
        L.append(f"| `{k['commit'][:12]}` | {', '.join(k['layers'])} | "
                 f"{'yes' if k['is_ancestor_of_head'] else 'no'} |")
    L += ["", "## Paths", "",
          ("For a generated file the last two columns count how often the file names the branch "
          "point's commit id, in the lane's copy and in the integrated head's."), "",
          "| path | layer | fate | names branch point: lane | integrated head |", "|---|---|---|---|---|"]
    for r in a["rows"]:
        if not r["machinery"]:
            L.append(f"| `{r['path']}` | {r['layer'] or 'source'} | `{r['fate']}` | "
                     f"{r['names_base_commit_in_rejected']} | {r['names_base_commit_in_head']} |")
    L += ["", "## Machinery", "",
          "| path | layer | fate | lines added by the lane | of those, at the integrated head |",
          "|---|---|---|---|---|"]
    for r in a["rows"]:
        if r["machinery"]:
            L.append(f"| `{r['path']}` | {r['layer'] or 'source'} | `{r['fate']}` | "
                     f"{r['lines_added_by_lane']} | {r['lines_added_by_lane_at_head']} |")
    L += ["", ("A line counted as absent is absent as text. Whether what it did is done another "
          "way at a later head is not decided here."), ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lane", default="release-order-w6-closure", choices=sorted(LANES))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    try:
        res = audit(ROOT, a.lane, LANES[a.lane])
    except LookupError as e:
        print(f"rejected-lane audit: cannot be recomputed in this clone (commit {e} is absent); "
              "the committed files were not checked")
        return 3
    files = {f"{OUT_DIR}/{a.lane}.json": ro.dumps(res),
             f"{OUT_DIR}/{a.lane}.md": render_md(res).encode()}
    if a.check:
        bad = [p for p, b in files.items()
               if not (ROOT / p).is_file() or (ROOT / p).read_bytes() != b]
        if bad:
            print("rejected-lane audit: STALE " + ", ".join(bad))
            return 1
        print(f"rejected-lane audit: ok ({', '.join(files)}; sha256 of the JSON "
              f"{hashlib.sha256(files[f'{OUT_DIR}/{a.lane}.json']).hexdigest()})")
        return 0
    for p, b in files.items():
        (ROOT / p).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / p).write_bytes(b)
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
