"""Are the public remotes still as the committed observation recorded them? (D121)

`release/hf-v2.2/REMOTE_STATE.json` and `UPLOAD_PLAN.json` are an observation of
the dataset repository and of the source repository at one moment (`make
hf-plan`). This command reads both again, without a token, with the builder's
own `remote_state` and `github_state`, and compares:

  - the head, the tags and their targets, and every listed path, by name;
  - the entries under the release's own paths (root index files and v2.2/), by
    content id, so a changed card is seen although its name is the same;
  - the completeness check of the new listing (two listings, two heads);
  - whether the source commit of the committed plan is still reachable from a
    ref of the source repository, and that repository's tags.

It writes nothing unless `--json FILE` is given, uploads nothing and reads no
credential. Exit 0: both remotes read and unchanged. Exit 1: read, and
something moved (the committed plan is about an earlier state; `make hf-plan`
writes a new one, and `make hf-publish` observes again in any case). Exit 2: a
remote could not be read, or the new listing did not pass its own check.

    uv run python scripts/hf_remote_compare.py [--index release/hf-v2.2] [--json FILE]

What it is not: a verdict on the head (`make release-order` is), and not a
statement about the hub beyond the public API's answers at the moment it ran.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hf_artifacts as hf

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-hf-remote-compare/1"
INDEX = "release/hf-v2.2"
EXIT = {"unchanged": 0, "moved": 1, "not_read": 2}


def compare_hub(old: dict, new: dict) -> dict:
    """What differs between two `remote_state` answers. Pure."""
    if not new.get("exists"):
        return {"read": True, "exists": False, "http_status": new.get("http_status"),
                "moved": ["the repository is not there"]}
    a, b = set(old.get("paths") or []), set(new["paths"])
    ea, eb = old.get("release_entries") or {}, new.get("release_entries") or {}
    lc = new.get("listing_check") or {}
    moved = []
    if old.get("sha") != new["sha"]:
        moved.append("head")
    if (old.get("tags"), old.get("tag_targets")) != (new["tags"], new["tag_targets"]):
        moved.append("tags")
    if a != b:
        moved.append("paths")
    if ea != eb:
        moved.append("release entries")
    if old.get("private") != new.get("private"):
        moved.append("visibility")
    return {
        "read": True, "exists": True,
        "head": {"committed": old.get("sha"), "now": new["sha"]},
        "last_modified": {"committed": old.get("last_modified"), "now": new.get("last_modified")},
        "tags": {"committed": old.get("tags"), "now": new["tags"]},
        "tag_targets_now": new["tag_targets"],
        "n_files": {"committed": len(a), "now": len(b)},
        "paths_added": sorted(b - a)[:50], "n_paths_added": len(b - a),
        "paths_removed": sorted(a - b)[:50], "n_paths_removed": len(a - b),
        "release_entries_changed": sorted(k for k in set(ea) | set(eb) if ea.get(k) != eb.get(k))[:50],
        "paths_under_the_release_directory_now": sum(p.startswith(hf.VERSION + "/") for p in b),
        "release_tag_on_remote_now": hf.NEW_TAG in new["tags"],
        "listing_check_now": lc,
        "listing_confirmed": lc.get("same_files") is True and lc.get("head_unchanged") is True,
        "moved": moved,
    }


def compare_github(old: dict | None, new: dict) -> dict:
    if not new.get("observed"):
        return {"read": False, "moved": []}
    old = old or {}
    was, now = old.get("source_commit_reachable_from") or [], new["source_commit_reachable_from"]
    moved = []
    if bool(was) != bool(now):
        moved.append("reachability of the source commit")
    if old.get("tags") != new["tags"]:
        moved.append("tags")
    return {"read": True, "url": new["url"], "source_commit": new["source_commit"],
            "reachable_from": {"committed": was, "now": now},
            "tags": {"committed": old.get("tags"), "now": new["tags"]},
            "n_branches": {"committed": old.get("n_branches"), "now": new["n_branches"]},
            "refs_not_in_this_clone": len(new["refs_not_in_this_clone"]),
            "moved": moved}


def verdict(hub: dict, gh: dict) -> str:
    if not (hub.get("read") and gh.get("read")) or (hub.get("exists") and
                                                    not hub["listing_confirmed"]):
        return "not_read"
    return "moved" if hub["moved"] or gh["moved"] else "unchanged"


def observe(index: Path, repo: Path = ROOT) -> dict:
    old = json.loads((index / "REMOTE_STATE.json").read_text())
    plan = json.loads((index / "UPLOAD_PLAN.json").read_text())
    try:
        new = hf.remote_state(plan["target"]["repo_id"])
        hub = compare_hub(old, new)
    except (urllib.error.URLError, OSError, ValueError) as e:
        hub = {"read": False, "why": type(e).__name__, "moved": []}
    gh = compare_github(plan.get("github"), hf.github_state(plan["source_commit"], repo=repo))
    return {"schema": SCHEMA, "decision": "D121", "uploaded": False,
            "read_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "committed_observation": {"index": index.as_posix(),
                                      "observed_at": old.get("observed_at"),
                                      "plan_source_commit": plan["source_commit"],
                                      "plan_remote_state": plan["remote_state"],
                                      "plan_blockers": len(plan["blockers"])},
            "target": plan["target"], "hub": hub, "github": gh, "verdict": verdict(hub, gh),
            "credentials_present": hf.credentials_present()["present"],
            "note": "public API and `git ls-remote`, no token; nothing was written to a remote"}


def render(r: dict) -> str:
    h, g, c = r["hub"], r["github"], r["committed_observation"]
    out = [(f"committed observation: {c['observed_at']} (plan for {c['plan_source_commit'][:12]}, "
           f"state {c['plan_remote_state']}, {c['plan_blockers']} blockers); read again at "
           f"{r['read_at']}")]
    if not h.get("read"):
        out.append(f"dataset repository: NOT READ ({h.get('why')})")
    elif not h["exists"]:
        out.append(f"dataset repository: not there (HTTP {h.get('http_status')})")
    else:
        lc = h["listing_check_now"]
        out += [(f"dataset repository {r['target']['repo_id']}: head {h['head']['now'][:12]} "
                f"({'as committed' if 'head' not in h['moved'] else 'was ' + str(h['head']['committed'])[:12]}); "
                f"{h['n_files']['now']} files (+{h['n_paths_added']} -{h['n_paths_removed']}); "
                f"tags {h['tags']['now'] or 'none'}; under {hf.VERSION}/: "
                f"{h['paths_under_the_release_directory_now']}; tag {hf.NEW_TAG} "
                f"{'present' if h['release_tag_on_remote_now'] else 'absent'}"),
                (f"  listing check: tree {lc.get('tree_files')}, info {lc.get('info_files')}, "
                f"same files {lc.get('same_files')}, head unchanged {lc.get('head_unchanged')}")]
    if not g.get("read"):
        out.append("source repository: NOT READ")
    else:
        now = g["reachable_from"]["now"]
        out.append(f"source repository: {g['source_commit'][:12]} "
                   + (f"reachable from {', '.join(now)}" if now else "NOT reachable from any ref")
                   + f"; tags {g['tags']['now'] or 'none'}")
    moved = [f"hub {m}" for m in h["moved"]] + [f"source {m}" for m in g["moved"]]
    out.append({"unchanged": "UNCHANGED: both remotes are as the committed observation recorded them",
                "moved": "MOVED: " + ", ".join(moved) + "; the committed plan is about an earlier "
                         "state (`make hf-plan` writes a new one)",
                "not_read": "NOT READ: no comparison was made"}[r["verdict"]])
    out.append("credential on this machine: " + ("present" if r["credentials_present"] else "absent")
               + "; nothing was uploaded and nothing was written to a remote")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--index", default=INDEX)
    ap.add_argument("--json", default=None, help="also write the comparison here")
    a = ap.parse_args(argv)
    r = observe(Path(a.index))
    print(render(r))
    if a.json:
        Path(a.json).write_bytes(hf.dumps(r))
    return EXIT[r["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
