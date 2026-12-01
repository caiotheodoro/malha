"""When did a third party's clock first see the v3 registration text? (D093)

The times inside git objects are written by the machine that makes them. The
hosting service keeps its own log of when each ref was created or moved
(GitHub: GET /repos/{owner}/{repo}/activity), and that clock is not the
authors'. This script reads that log once, finds the first entry whose commit
holds PRE-REGISTRATION-V3.md with the recorded blob identifier, and writes what
it found to results/provenance/prereg_v3_remote_anchor.json.

What such an anchor can be is an upper bound: the text existed no later than
that entry. It is not the registration's date. The file also records whether
the same commit already holds pool manifests and result shards; if it does,
the service's clock orders nothing between the registration and the
measurements, and the generated sentence says so.

    GITHUB_TOKEN=... uv run python scripts/prereg_v3_remote_anchor.py observe --write
    uv run python scripts/prereg_v3_remote_anchor.py check      # offline; part of make provenance-gate

`observe` needs the network and a clone that can fetch from the remote. `check`
needs neither: it re-derives from the clone every fact that git can re-derive
(the blob at the anchored commit, the measurement files in it, the absence of
the registration from the refs that are older in the log) and compares the
generated macro file. In a tree without git or without those commits it checks
the file's internal consistency only and says so. The service's timestamps
themselves can only be re-read from the service.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = "results/v22/prereg_v3_provenance.json"
ANCHOR = "results/provenance/prereg_v3_remote_anchor.json"
MACROS = "paper/tables/prereg_v3_anchor_macros.tex"
PAPER = "paper/malha.tex"
SCHEMA = "malha-prereg-v3-remote-anchor/1"
DEFAULT_REPO = "caiotheodoro/malha"
MEASURED = re.compile(r"^results/v22/(?:pool/.+/POOL_MANIFEST\.json|[^/]+_shards/.+)$")


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    except OSError:
        return 127, ""
    return r.returncode, r.stdout.strip()


UTC = dt.timezone.utc  # noqa: UP017 - datetime.UTC needs 3.11; the runbook's python3 may be older


def _utc(s: str) -> dt.datetime:
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


# ------------------------------------------------------------ facts git can re-derive
def has_commit(root: Path, sha: str) -> bool:
    return _git(root, "cat-file", "-e", f"{sha}^{{commit}}")[0] == 0


def blob_at(root: Path, commit: str, path: str) -> str | None:
    rc, out = _git(root, "rev-parse", "--verify", "--quiet", f"{commit}:{path}")
    return out if rc == 0 and out else None


def measured_files(root: Path, commit: str) -> dict:
    _, out = _git(root, "ls-tree", "-r", "--name-only", commit, "--", "results/v22")
    names = [n for n in out.splitlines() if MEASURED.match(n)]
    return {"pool_manifests": sum(n.endswith("POOL_MANIFEST.json") for n in names),
            "result_shard_files": sum("_shards/" in n for n in names)}


def touches(root: Path, tip: str, path: str) -> int:
    """Commits in the history of `tip` that touch `path` (0: the file was never there)."""
    _, out = _git(root, "log", "--format=%H", tip, "--", path)
    return len(out.split())


# ----------------------------------------------------------------------- the service
def fetch_activity(repo: str, token: str | None) -> list[dict]:
    out, url = [], f"https://api.github.com/repos/{repo}/activity?per_page=100&direction=asc"
    while url:
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "X-GitHub-Api-Version": "2022-11-28",
                                                   "User-Agent": "malha-prereg-v3-remote-anchor"})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=60) as r:
            out += json.loads(r.read())
            m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link") or "")
            url = m.group(1) if m else None
    return [{"timestamp": e["timestamp"], "ref": e["ref"], "activity_type": e["activity_type"],
             "before": e["before"], "after": e["after"]} for e in out]


def observe(root: Path, repo: str, remote: str, token: str | None) -> dict:
    rec = json.loads((root / RECORD).read_text())
    path, want = rec["registration_file"], rec["registration_blob_sha"]
    log = sorted(fetch_activity(repo, token), key=lambda e: e["timestamp"])
    first, earlier, unread = None, {}, []
    for e in log:
        sha = e["after"]
        if set(sha) == {"0"}:                                  # a deletion: no commit to read
            continue
        if not has_commit(root, sha):
            _git(root, "fetch", "--quiet", "--no-tags", remote, sha)
        if not has_commit(root, sha):
            unread.append({k: e[k] for k in ("timestamp", "ref", "after")})
            continue
        if blob_at(root, sha, path) == want:
            first = e
            break
        earlier.setdefault(e["ref"], []).append(e)
    if first is None:
        raise SystemExit(f"no entry of the activity log of {repo} holds {path} as the recorded blob")
    refs = []
    for ref, es in sorted(earlier.items()):
        forced = [e for e in es if e["activity_type"] == "force_push"]
        tips = [es[-1]["after"]] + [e["before"] for e in forced if has_commit(root, e["before"])]
        refs.append({"ref": ref, "entries": len(es), "last_timestamp": es[-1]["timestamp"],
                     "last_after": es[-1]["after"], "force_pushes": len(forced),
                     "commits_touching_registration": sum(touches(root, t, path) for t in tips)})
    a = first["after"]
    return {
        "schema": SCHEMA,
        "what": "The first entry of the hosting service's own ref log whose commit holds the v3 registration "
                "text as the recorded blob. Written by scripts/prereg_v3_remote_anchor.py observe --write; "
                "not edited by hand. The timestamps are the service's; everything else is re-derived from "
                "the clone by `check`.",
        "service": {"name": "GitHub", "repo": repo, "endpoint": f"GET /repos/{repo}/activity",
                    "observed_at_utc": dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "entries_read": len(log), "authenticated": bool(token)},
        "registration": {"file": path, "recorded_blob_sha": want,
                         "recorded_tagger_date": rec.get("tagger_date"), "recorded_pushed": rec.get("pushed")},
        "first_arrival": {"timestamp": first["timestamp"], "ref": first["ref"],
                          "activity_type": first["activity_type"], "commit": a,
                          "blob_at_commit": blob_at(root, a, path),
                          "measured_files_in_same_commit": measured_files(root, a)},
        "earlier_refs": refs,
        "earlier_entries_not_readable": unread,
        "hours_after_recorded_tagger_date": round(
            (_utc(first["timestamp"]) - _utc(rec["tagger_date"])).total_seconds() / 3600, 2),
        "limits": [
            ("An upper bound only: the text existed no later than the first arrival. It is not the date of "
             "the registration and it does not confirm the recorded tagger time."),
            ("The log is read as the service returned it on the observation date, with the access the token "
             "had. A ref the service no longer lists, or another repository, is not covered."),
            ("Earlier refs are checked through the history of their last logged commit and of the commit "
             "before each logged force push."),
            "The timestamps cannot be recomputed from the tree; a reader re-reads them from the service.",
        ],
    }


# ------------------------------------------------------------------------ generated
def orders_nothing(a: dict) -> bool:
    m = a["first_arrival"]["measured_files_in_same_commit"]
    return bool(m["pool_manifests"] or m["result_shard_files"])


def sentence(a: dict, tex: bool = False) -> str:
    f = (lambda s: f"\\path{{{s}}}") if tex else (lambda s: f"`{s}`")
    fa, m = a["first_arrival"], a["first_arrival"]["measured_files_in_same_commit"]
    kind = fa["activity_type"].replace("_", " ")
    s = (f"The only clock here that is not the authors' is the hosting service's ref log ({f(ANCHOR)}): the "
         f"registration text first reached the public remote on {fa['timestamp'][:10]} at "
         f"{fa['timestamp'][11:16]} UTC, in the {kind} of {f(fa['ref'].removeprefix('refs/heads/'))}. ")
    if orders_nothing(a):
        s += (f"The commit that carried it also carried {m['pool_manifests']} pool manifests and "
              f"{m['result_shard_files']} files under the result-shard directories, so that clock bounds the text from above and does not "
              "order it ahead of any measurement.")
    else:
        s += ("That commit holds no pool manifest and no result shard; the clock bounds the text from above "
              "and does not show when it was written.")
    return s


def macros(a: dict) -> str:
    return (f"% auto-generated by scripts/prereg_v3_remote_anchor.py observe --write from {ANCHOR} "
            "-- do not hand-edit\n"
            f"\\newcommand{{\\prvAnchorThree}}{{{sentence(a, tex=True)}}}\n")


def problems(root: Path = ROOT) -> tuple[list[str], list[str]]:
    out, notes = [], []
    f = root / ANCHOR
    if not f.is_file():
        return [f"{ANCHOR}: missing (run observe --write)"], notes
    a = json.loads(f.read_text())
    rec = json.loads((root / RECORD).read_text())
    fa = a.get("first_arrival", {})
    if a.get("schema") != SCHEMA:
        out.append(f"{ANCHOR}: schema is {a.get('schema')!r}")
    if a["registration"]["recorded_blob_sha"] != rec["registration_blob_sha"] or \
            fa.get("blob_at_commit") != rec["registration_blob_sha"]:
        out.append(f"{ANCHOR}: the anchored blob is not the recorded registration blob")
    if a["registration"]["recorded_tagger_date"] != rec.get("tagger_date"):
        out.append(f"{ANCHOR}: recorded tagger time differs from {RECORD}")
    else:
        h = round((_utc(fa["timestamp"]) - _utc(rec["tagger_date"])).total_seconds() / 3600, 2)
        if h != a.get("hours_after_recorded_tagger_date"):
            out.append(f"{ANCHOR}: hours_after_recorded_tagger_date is not what the two times give")
    for r in a.get("earlier_refs", []):
        if r["commits_touching_registration"] or r["last_timestamp"] > fa["timestamp"]:
            out.append(f"{ANCHOR}: {r['ref']} is listed as earlier but holds the registration or is later")
    if a.get("earlier_entries_not_readable"):
        out.append(f"{ANCHOR}: {len(a['earlier_entries_not_readable'])} earlier entries could not be read; "
                   "the first arrival is not established")
    m = root / MACROS
    if not m.is_file() or m.read_text() != macros(a):
        out.append(f"{MACROS}: missing or stale (run observe --write)")
    paper = root / PAPER
    if paper.is_file():
        tex = "\n".join(re.sub(r"(?<!\\)%.*", "", ln) for ln in paper.read_text().splitlines())
        for needle in ("\\input{tables/prereg_v3_anchor_macros}", "\\prvAnchorThree"):
            if needle not in tex:
                out.append(f"{PAPER}: does not use {needle}")
    # what git can re-derive, when the commits are here
    commit = fa.get("commit", "")
    if not has_commit(root, commit):
        notes.append("the anchored commit is not in this tree (no git, or an archive): file consistency only")
        return out, notes
    path = rec["registration_file"]
    if blob_at(root, commit, path) != fa.get("blob_at_commit"):
        out.append(f"{ANCHOR}: {path} at {commit[:12]} is not the blob the file states")
    if measured_files(root, commit) != fa.get("measured_files_in_same_commit"):
        out.append(f"{ANCHOR}: measured files at {commit[:12]} differ from the file")
    if _git(root, "merge-base", "--is-ancestor", commit, "HEAD")[0] == 0:
        notes.append("the anchored commit is an ancestor of HEAD")
    missing = 0
    for r in a.get("earlier_refs", []):
        if not has_commit(root, r["last_after"]):
            missing += 1
        elif touches(root, r["last_after"], path):
            out.append(f"{ANCHOR}: the history of {r['ref']} at {r['last_after'][:12]} holds {path}")
    if missing:
        notes.append(f"{missing} of {len(a.get('earlier_refs', []))} earlier refs are not fetched here; "
                     "their absence of the registration is taken from the file")
    return out, notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("observe")
    o.add_argument("--repo", default=DEFAULT_REPO)
    o.add_argument("--remote", default="origin")
    o.add_argument("--write", action="store_true")
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "observe":
        res = observe(ROOT, a.repo, a.remote, os.environ.get("GITHUB_TOKEN"))
        print(json.dumps(res["first_arrival"], indent=1))
        print(sentence(res))
        if a.write:
            (ROOT / ANCHOR).write_text(json.dumps(res, indent=1) + "\n")
            (ROOT / MACROS).write_text(macros(res))
            print(f"wrote {ANCHOR}\nwrote {MACROS}")
        return 0
    bad, notes = problems(ROOT)
    for n in notes:
        print("note:", n)
    for b in bad:
        print("FAIL", b)
    print("prereg-v3 remote anchor:", "FAIL" if bad else "ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
