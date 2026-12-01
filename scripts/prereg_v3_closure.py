"""The complete object closure of the recorded `prereg-v3` tag, and whether it may be pushed.

`results/provenance/prereg_v3_objects.json` (D093) holds the tag, the commit and the
trees on the paths to five files. This script takes the rest: every commit, tree and
file the recorded tag object reaches. It answers three questions, none of which is a
date.

  1. Is the recorded tag reproducible without the machine that made it? Every commit,
     tree and tag object is in `results/provenance/prereg_v3_closure.json`, filed
     under its identifier; every file is either a tracked file of this tree at the
     same path, a file under `results/provenance/prereg_v3_closure_blobs/`, or (for
     files the privacy gate refuses to track) a blob named by a commit and path on
     the public remote. `reconstruct` rebuilds the tag in an empty repository from
     those and git checks it.
  2. What does the tagged history hold? The complete file list of both commits, the
     files the registration commit changed, and whether any pool, shard or episode
     file of generator 2.2 is in either.
  3. May the tag be pushed? The release gates (`release_gate.py` key shapes and
     privacy) are run over every file of every commit the push would publish.

  export       OWNER SIDE. Read the closure from the repository that holds the tag.
               Read-only there: rev-parse, rev-list and cat-file. `--write` writes the
               closure, the embedded files and the generated block of the runbook.
  check        Offline. Recompute every identifier with the standard library, walk the
               graph, resolve every file, rerun the gates on the bytes that are here,
               re-derive the verdict, compare the generated block. Git, when present,
               is used only to resolve files that are not in the tree.
  reconstruct  Rebuild the tag object in an empty bare repository and let git verify
               it. Pushes nothing; this script has no command that pushes.

The verdict is one of

  gate_clean              no finding in anything the push would publish
  owner_waiver_required   findings, all of them in files that are already on the
                          public remote under another ref
  blocked_new_disclosure  a finding in a file, message or identity line that is not
                          on the public remote

    python3 scripts/prereg_v3_closure.py export --repo <repository with the tag> --write
    uv run python scripts/prereg_v3_closure.py check
    uv run python scripts/prereg_v3_closure.py reconstruct --into /tmp/prereg-v3-rebuilt
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "prereg-v3"
RECORD = "results/v22/prereg_v3_provenance.json"
CLOSURE = "results/provenance/prereg_v3_closure.json"
BLOB_DIR = "results/provenance/prereg_v3_closure_blobs"
RUNBOOK = "docs/PREREG_V3_TAG_RUNBOOK.md"
SCHEMA = "malha-prereg-v3-closure/1"
BEGIN = "<!-- BEGIN GENERATED: prereg_v3_closure -->"
END = "<!-- END GENERATED: prereg_v3_closure -->"
VERDICTS = ("gate_clean", "owner_waiver_required", "blocked_new_disclosure")
# Files a generator-2.2 measurement leaves behind. A commit that holds none of them was
# committed without a pool, a shard or an episode file; that is content, not a date.
MEASURED = re.compile(r"^results/v22/(?:pool/|[^/]*traj[^/]*/|[^/]+_shards/|episodes_)")
NOREPLY = re.compile(r"^[^<>]+ <\d+\+[A-Za-z0-9-]+@users\.noreply\.github\.com> \d+ [+-]\d{4}$")


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


P = _load("prereg_v3_proof")
G = _load("release_gate")


def _git(root: Path, *args: str, data: bytes | None = None) -> tuple[int, bytes]:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], input=data, capture_output=True, check=False)
    except OSError:
        return 127, b""
    return r.returncode, r.stdout


# --------------------------------------------------------------------- the graph
def walk(objects: dict[str, tuple[str, bytes]], tag_sha: str) -> dict:
    """Follow the tag by hand: tag -> commit -> parents, and every tree of every commit.

    `objects` holds tag, commit and tree objects. Returns the commits in the order they
    are reached, each with its complete file list, and the identifiers that were needed
    and are missing."""
    missing: list[str] = []
    used: set[str] = {tag_sha}
    kind, body = objects.get(tag_sha, (None, b""))
    if kind != "tag":
        return {"commits": [], "missing": [tag_sha], "used": used, "tag": {}}
    th = P.parse_headers(body)
    tag = {"object": th.get("object", [""])[0], "type": th.get("type", [""])[0], "name": th.get("tag", [""])[0],
           "tagger": th.get("tagger", [""])[0], "message": body.split(b"\n\n", 1)[-1]}
    commits, queue, seen = [], [tag["object"]], set()
    while queue:
        sha = queue.pop(0)
        if sha in seen:
            continue
        seen.add(sha)
        kind, body = objects.get(sha, (None, b""))
        if kind != "commit":
            missing.append(sha)
            continue
        used.add(sha)
        h = P.parse_headers(body)
        files: dict[str, tuple[str, str]] = {}
        stack = [("", h["tree"][0])]
        while stack:
            prefix, tsha = stack.pop()
            tk, tb = objects.get(tsha, (None, b""))
            if tk != "tree":
                missing.append(tsha)
                continue
            used.add(tsha)
            for name, (mode, esha) in P.parse_tree(tb).items():
                if mode == "40000":
                    stack.append((f"{prefix}{name}/", esha))
                else:
                    files[f"{prefix}{name}"] = (mode, esha)
        commits.append({"sha": sha, "tree": h["tree"][0], "parents": h.get("parent", []),
                        "author": h.get("author", [""])[0], "committer": h.get("committer", [""])[0],
                        "message": body.split(b"\n\n", 1)[-1], "files": files})
        queue += h.get("parent", [])
    return {"commits": commits, "missing": missing, "used": used, "tag": tag}


def blob_index(commits: list[dict]) -> dict[str, list[str]]:
    out: dict[str, set[str]] = {}
    for c in commits:
        for path, (_mode, sha) in c["files"].items():
            out.setdefault(sha, set()).add(path)
    return {k: sorted(v) for k, v in sorted(out.items())}


def changes(commits: list[dict]) -> dict:
    """What the tagged commit changed against its first parent (paths only)."""
    by = {c["sha"]: c for c in commits}
    top = commits[0]
    base = by.get(top["parents"][0], {"files": {}})["files"] if top["parents"] else {}
    a, b = base, top["files"]
    return {"added": sorted(set(b) - set(a)), "deleted": sorted(set(a) - set(b)),
            "modified": sorted(p for p in set(a) & set(b) if a[p] != b[p])}


# ------------------------------------------------------------------ the gates
def scan(path: str, data: bytes) -> list[dict]:
    """Key-shape and privacy findings of one file, grouped: no matched text, only the
    rule, the digest prefix of what matched and how many times."""
    out: dict[tuple[str, str], int] = {}
    for f in G.scan_keys(path, data) + G.scan_privacy(path, data):
        k = (f["rule"], f["sha256_12"])
        out[k] = out.get(k, 0) + 1
    return [{"path": path, "rule": r, "sha256_12": d, "occurrences": n} for (r, d), n in sorted(out.items())]


def identity_lines(w: dict) -> list[str]:
    return sorted({ln for c in w["commits"] for ln in (c["author"], c["committer"])} | {w["tag"].get("tagger", "")})


def message_findings(w: dict) -> list[dict]:
    out = scan(f"<tag {TAG}>", w["tag"].get("message", b""))
    for c in w["commits"]:
        out += scan(f"<commit {c['sha'][:12]}>", c["message"])
    return out


def is_public(b: dict) -> bool:
    """Was this file on the public remote before the closure was written?"""
    return bool(b.get("in_tree_at_export") or b.get("public_locator"))


def verdict(blobs: dict, findings: list[dict], msg: list[dict], ident_ok: bool) -> tuple[str, list[str]]:
    reasons = []
    new = [f for f in findings if not is_public(blobs[f["blob"]])]
    if new:
        reasons.append(f"{len(new)} gate findings in files that are on no public ref")
    if msg:
        reasons.append(f"{len(msg)} gate findings in commit or tag messages")
    if not ident_ok:
        reasons.append("an author, committer or tagger line is not the hosting service's no-reply address")
    if reasons:
        return "blocked_new_disclosure", reasons
    if findings:
        files = sorted({f["path"] for f in findings})
        rules = sorted({f["rule"] for f in findings})
        return "owner_waiver_required", [
            (f"the release privacy and key-shape gates fail on the tagged history: {len(findings)} distinct "
            f"findings (rules: {', '.join(rules)}) in {len(files)} files ({', '.join(files)})"),
            ("every one of those files is already on the public remote under another ref, so the push would "
            "publish no new match; it would add a tag that keeps them reachable")]
    return "gate_clean", []


# ----------------------------------------------------------------- owner side
def _cat_batch(repo: Path, ids: list[str]) -> dict[str, tuple[str, bytes]]:
    rc, out = _git(repo, "cat-file", "--batch", data=("\n".join(ids) + "\n").encode())
    if rc:
        raise SystemExit(f"git cat-file failed in {repo}")
    res, i = {}, 0
    for _ in ids:
        nl = out.index(b"\n", i)
        head = out[i:nl].decode().split()
        if len(head) != 3:
            raise SystemExit(f"object {head[0]} is not in {repo}")
        size = int(head[2])
        res[head[0]] = (head[1], out[nl + 1:nl + 1 + size])
        i = nl + 1 + size + 1
    return res


def locate(root: Path, sha: str) -> dict | None:
    """A commit and path on the public remote that hold this blob, outside the embedded
    directory. The oldest such commit; `refs` names the remote branches that contain it."""
    _rc, out = _git(root, "log", "--remotes=origin", "--format=%ct %H", f"--find-object={sha}",
                   "--", ".", f":(exclude){BLOB_DIR}")
    cands = sorted(tuple(ln.split()) for ln in out.decode().splitlines() if ln.strip())
    for _ct, commit in sorted(cands, key=lambda x: (int(x[0]), x[1])):
        _, ls = _git(root, "ls-tree", "-r", commit)
        for ln in ls.decode().splitlines():
            meta, path = ln.split("\t", 1)
            if meta.split()[2] == sha and not path.startswith(BLOB_DIR + "/"):
                _, refs = _git(root, "for-each-ref", "--contains", commit, "--format=%(refname)",
                               "refs/remotes/origin")
                names = sorted(r.removeprefix("refs/remotes/origin/") for r in refs.decode().split()
                               if not r.endswith("/HEAD"))
                anc = _git(root, "merge-base", "--is-ancestor", commit, "HEAD")[0] == 0
                return {"commit": commit, "path": path, "ancestor_of_head": anc,
                        "refs": [] if anc else names}
    return None


def export(repo: Path, root: Path = ROOT) -> tuple[dict, dict[str, bytes]]:
    rec = json.loads((root / RECORD).read_text())
    rc, ref = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{TAG}")
    ref_sha = ref.decode().strip()
    if rc or ref_sha != rec["tag_object_sha"]:
        raise SystemExit(f"refusing: refs/tags/{TAG} in {repo} is {ref_sha or 'absent'}, the record says "
                         f"{rec['tag_object_sha']}. Do not recreate the tag; see {RUNBOOK}.")
    rc, out = _git(repo, "rev-list", "--objects", ref_sha)
    ids = sorted({ln.split()[0] for ln in out.decode().splitlines() if ln.strip()} | {ref_sha})
    raw = _cat_batch(repo, ids)
    for sha, (kind, body) in raw.items():
        if P.object_sha(kind, body) != sha:
            raise SystemExit(f"refusing: object {sha} in {repo} does not hash to its identifier")
    graph = {s: o for s, o in raw.items() if o[0] != "blob"}
    w = walk(graph, ref_sha)
    idx = blob_index(w["commits"])
    if w["missing"] or w["used"] != set(graph) or set(idx) != {s for s, o in raw.items() if o[0] == "blob"}:
        raise SystemExit("refusing: the walk from the tag and git's own list of reachable objects differ")
    blobs: dict[str, dict] = {}
    findings: list[dict] = []
    embedded: dict[str, bytes] = {}
    for sha, paths in idx.items():
        data = raw[sha][1]
        here = [p for p in paths if (root / p).is_file() and not (root / p).is_symlink()
                and P.blob_sha((root / p).read_bytes()) == sha]
        found = [dict(f, blob=sha) for p in paths for f in scan(p, data)]
        findings += found
        loc = None if here else locate(root, sha)
        embed = not here and not found
        blobs[sha] = {"size": len(data), "paths": paths, "in_tree_at_export": bool(here),
                      "embedded": embed, "public_locator": loc}
        if embed:
            embedded[sha] = data
    msg = message_findings(w)
    idents = identity_lines(w)
    ident_ok = all(NOREPLY.match(ln) for ln in idents)
    v, reasons = verdict(blobs, findings, msg, ident_ok)
    closure = {
        "schema": SCHEMA,
        "what": "Every object the recorded prereg-v3 tag reaches, written by scripts/prereg_v3_closure.py "
                "export --write from the repository that holds the tag; not edited by hand. Tag, commit and "
                "tree objects are here in full, each filed under its identifier. Files are named by "
                "identifier and resolved from this tree, from the embedded directory or from a commit on the "
                "public remote. The gate scan is the release key-shape and privacy scan over every file of "
                "every commit; it holds no matched text. Nothing here is a date: the times in the objects "
                "were written by the machine that made them.",
        "tag": {"name": TAG, "object": ref_sha},
        "blob_dir": BLOB_DIR,
        "objects": {s: {"type": k, "b64": base64.b64encode(b).decode()} for s, (k, b) in sorted(graph.items())},
        "blobs": blobs,
        "gate_scan": {"scanners": ["release_gate.scan_keys", "release_gate.scan_privacy"],
                      "file_findings": findings, "message_findings": msg,
                      "identity_lines_are_service_noreply": ident_ok},
        "push": {"verdict": v, "reasons": reasons},
    }
    closure["derived"] = derive(closure)
    return closure, embedded


# ------------------------------------------------------------------- derived
def _objects(c: dict) -> dict[str, tuple[str, bytes]]:
    return {s: (o["type"], base64.b64decode(o["b64"])) for s, o in c["objects"].items()}


def derive(c: dict) -> dict:
    """Everything that follows from the objects and the file table; `check` recomputes it."""
    w = walk(_objects(c), c["tag"]["object"])
    blobs = c["blobs"]
    kinds = [o["type"] for o in c["objects"].values()]

    def tot(sel) -> dict:
        xs = [b for b in blobs.values() if sel(b)]
        return {"files": len(xs), "bytes": sum(b["size"] for b in xs)}

    return {
        "objects": {k: kinds.count(k) for k in ("tag", "commit", "tree")},
        "commits": [{"sha": x["sha"], "tree": x["tree"], "parents": x["parents"],
                     "committer_time_utc": P.ident_utc(x["committer"]), "files": len(x["files"]),
                     "generator_2_2_measurement_files": sorted(p for p in x["files"] if MEASURED.match(p))}
                    for x in w["commits"]],
        "tagger_time_utc": P.ident_utc(w["tag"].get("tagger", "")),
        "changed_by_tagged_commit": changes(w["commits"]) if w["commits"] else {},
        "distinct_files": tot(lambda b: True),
        "in_tree_at_export": tot(lambda b: b["in_tree_at_export"]),
        "embedded": tot(lambda b: b["embedded"]),
        "on_no_public_ref": tot(lambda b: not is_public(b)),
        "public_ref_only": tot(lambda b: not b["in_tree_at_export"] and not b["embedded"]),
    }


def block(c: dict) -> str:
    d, p, g = c["derived"], c["push"], c["gate_scan"]
    top = d["commits"][0]
    ch = d["changed_by_tagged_commit"]
    n_meas = sum(len(x["generator_2_2_measurement_files"]) for x in d["commits"])
    only = sorted(p_ for b in c["blobs"].values() if not b["in_tree_at_export"] and not b["embedded"]
                  for p_ in b["paths"])
    lines = [
        BEGIN, "",
        f"Written by `scripts/prereg_v3_closure.py export --write` from `{CLOSURE}`.", "",
        f"Push verdict: **`{p['verdict']}`** (one of: " + ", ".join(f"`{v}`" for v in VERDICTS) + ").", "",
        (f"- The tag reaches {d['objects']['commit']} commits and {d['objects']['tree']} trees; with the tag "
        f"object, all are in the closure file and each hashes to its identifier."),
        (f"- The tagged commit `{top['sha'][:12]}` holds {top['files']} files; it added {len(ch['added'])}, "
        f"changed {len(ch['modified'])} and deleted {len(ch['deleted'])} against its parent."),
        f"- Files of generator-2.2 pools, shards, trajectories or episodes in either commit: {n_meas}.",
        (f"- The two commits hold {d['distinct_files']['files']} distinct files: "
        f"{d['in_tree_at_export']['files']} were tracked files of this tree at the same path when the closure "
        f"was written, {d['embedded']['files']} are under `{c['blob_dir']}/` ({d['embedded']['bytes']} bytes), "
        f"and {d['public_ref_only']['files']} are resolved only from a commit on the public remote."),
        (f"- Files that were on no public ref before this package: {d['on_no_public_ref']['files']} "
        f"({d['on_no_public_ref']['bytes']} bytes); gate findings in them: "
        f"{sum(1 for f in g['file_findings'] if not is_public(c['blobs'][f['blob']]))}."),
        (f"- Gate findings over every file of both commits: {len(g['file_findings'])}; in messages: "
        f"{len(g['message_findings'])}; identity lines are the hosting service's no-reply address: "
        f"{'yes' if g['identity_lines_are_service_noreply'] else 'NO'}."),
    ]
    for f in g["file_findings"]:
        loc = c["blobs"][f["blob"]].get("public_locator") or {}
        where = ", ".join(f"`{r}`" for r in loc.get("refs", [])) or (
            "this history" if is_public(c["blobs"][f["blob"]]) else "no public ref")
        lines.append(f"  - `{f['path']}`: rule `{f['rule']}`, {f['occurrences']} occurrences of one value "
                     f"(digest prefix `{f['sha256_12']}`); already public on {where}.")
    if only:
        lines.append("- Not tracked here because the privacy gate refuses them; `reconstruct` reads them "
                     "from the public ref: " + ", ".join(f"`{x}`" for x in only) + ".")
    lines += [""] + [f"Reason: {r}." for r in p["reasons"]]
    lines += ["", END]
    return "\n".join(lines)


# ----------------------------------------------------------------- resolving files
def resolve(root: Path, c: dict, sha: str, use_git: bool = True) -> tuple[str, bytes | None]:
    """(how, bytes) for one file of the closure. Tree file at the same path first, then
    the embedded copy, then git's object store."""
    b = c["blobs"][sha]
    for p in b["paths"]:
        f = root / p
        if f.is_file() and not f.is_symlink():
            data = f.read_bytes()
            if P.blob_sha(data) == sha:
                return "tree", data
    f = root / c["blob_dir"] / sha
    if f.is_file():
        data = f.read_bytes()
        if P.blob_sha(data) == sha:
            return "embedded", data
    if use_git:
        rc, data = _git(root, "cat-file", "blob", sha)
        if rc == 0 and P.blob_sha(data) == sha:
            return "git", data
    return "unresolved", None


def problems(root: Path = ROOT, use_git: bool = True) -> tuple[list[str], list[str], dict]:
    out: list[str] = []
    notes: list[str] = []
    stats: dict = {}
    f = root / CLOSURE
    if not f.is_file():
        return [f"{CLOSURE}: missing (run export --write on the repository that holds the tag)"], notes, stats
    c = json.loads(f.read_text())
    rec = json.loads((root / RECORD).read_text())
    if c.get("schema") != SCHEMA:
        out.append(f"{CLOSURE}: schema is {c.get('schema')!r}")
    if c["tag"]["object"] != rec["tag_object_sha"]:
        out.append(f"{CLOSURE}: the tag object is not the recorded one")
    objs = _objects(c)
    for sha, (kind, body) in objs.items():
        if P.object_sha(kind, body) != sha:
            out.append(f"{CLOSURE}: object {sha} does not hash to its identifier")
    w = walk(objs, c["tag"]["object"])
    if w["missing"]:
        out.append(f"{CLOSURE}: {len(w['missing'])} objects the tag reaches are not in the file")
    if w["used"] != set(objs):
        out.append(f"{CLOSURE}: {len(set(objs) - w['used'])} objects are in the file and not reached by the tag")
    if not w["commits"]:
        return out + [f"{CLOSURE}: no commit could be read"], notes, stats
    top = w["commits"][0]
    if w["tag"]["name"] != TAG or top["sha"] != rec["commit_sha"] or top["tree"] != rec["tree_sha"] \
            or top["parents"] != [rec["parent_sha"]]:
        out.append(f"{CLOSURE}: tag name, commit, tree or parent differ from {RECORD}")
    for key, ident in (("tagger_date", w["tag"]["tagger"]), ("commit_date", top["committer"])):
        if P.ident_utc(ident) != rec.get(key):
            out.append(f"{CLOSURE}: {key} in the object differs from {RECORD}")
    idx = blob_index(w["commits"])
    if set(idx) != set(c["blobs"]) or any(c["blobs"][s]["paths"] != idx[s] for s in idx if s in c["blobs"]):
        out.append(f"{CLOSURE}: the file table is not the file list of the commits")
        return out, notes, stats
    # the bundle of D093 is a subset of this closure, byte for byte
    bundle = root / P.OBJECTS
    if bundle.is_file():
        for sha, (kind, body) in P.load_bundle(bundle.read_bytes()).items():
            if objs.get(sha) != (kind, body):
                out.append(f"{P.OBJECTS}: object {sha} is not in the closure with the same bytes")
    # resolve every file; rerun the gates on what is here
    how: dict[str, int] = {}
    findings: list[dict] = []
    rescanned = 0
    for sha, b in c["blobs"].items():
        kind, data = resolve(root, c, sha, use_git)
        how[kind] = how.get(kind, 0) + 1
        emb = root / c["blob_dir"] / sha
        if b["embedded"] and (not emb.is_file() or P.blob_sha(emb.read_bytes()) != sha):
            out.append(f"{c['blob_dir']}/{sha}: missing or not the file it is named after")
        if data is None:
            findings += [x for x in c["gate_scan"]["file_findings"] if x["blob"] == sha]
            continue
        if len(data) != b["size"]:
            out.append(f"{CLOSURE}: size of {sha} differs")
        rescanned += 1
        findings += [dict(x, blob=sha) for p in b["paths"] for x in scan(p, data)]
    extra = sorted(p.name for p in (root / c["blob_dir"]).glob("*")
                   if p.name not in c["blobs"] or not c["blobs"][p.name]["embedded"]) \
        if (root / c["blob_dir"]).is_dir() else []
    if extra:
        out.append(f"{c['blob_dir']}: {len(extra)} files the closure does not list as embedded")
    key = lambda x: (x["blob"], x["path"], x["rule"], x["sha256_12"])
    if sorted(findings, key=key) != sorted(c["gate_scan"]["file_findings"], key=key):
        out.append(f"{CLOSURE}: the gate findings recomputed here differ from the file")
    if any(x["blob"] in c["blobs"] and c["blobs"][x["blob"]]["embedded"] for x in findings):
        out.append(f"{c['blob_dir']}: an embedded file has a gate finding")
    msg = message_findings(w)
    ident_ok = all(NOREPLY.match(ln) for ln in identity_lines(w))
    if msg != c["gate_scan"]["message_findings"] or ident_ok != c["gate_scan"]["identity_lines_are_service_noreply"]:
        out.append(f"{CLOSURE}: message findings or identity check differ from the file")
    v, reasons = verdict(c["blobs"], c["gate_scan"]["file_findings"], msg, ident_ok)
    if (v, reasons) != (c["push"]["verdict"], c["push"]["reasons"]):
        out.append(f"{CLOSURE}: the push verdict is not what the findings give ({v})")
    if derive(c) != c.get("derived"):
        out.append(f"{CLOSURE}: the derived section is not what the objects give")
    else:
        for x in c["derived"]["commits"]:
            if x["generator_2_2_measurement_files"]:
                notes.append(f"commit {x['sha'][:12]} holds {len(x['generator_2_2_measurement_files'])} "
                             "generator-2.2 measurement files")
        rb = root / RUNBOOK
        if not rb.is_file() or block(c) not in rb.read_text():
            out.append(f"{RUNBOOK}: the generated closure block is missing or stale (run export --write, or "
                       "`check --write-block` when the closure file itself is unchanged)")
    # a tag of that name on this clone with a verdict that is not clean: say so, loudly
    rc, ref = _git(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{TAG}") if use_git else (1, b"")
    if rc == 0 and ref.decode().strip() == c["tag"]["object"] and v != "gate_clean":
        notes.append(f"a tag {TAG} is in this clone and is the recorded object, while the push verdict is {v}: "
                     f"if it is on the remote, a dated entry in docs/DECISIONS.md must say who accepted that")
    # locators, where git can answer
    unfetched = 0
    for sha, b in c["blobs"].items():
        loc = b.get("public_locator")
        if not loc or not use_git:
            continue
        rc, got = _git(root, "rev-parse", "--verify", "--quiet", f"{loc['commit']}:{loc['path']}")
        if rc:
            unfetched += 1
        elif got.decode().strip() != sha:
            out.append(f"{CLOSURE}: {loc['commit'][:12]}:{loc['path']} is not {sha}")
    if unfetched:
        notes.append(f"{unfetched} public locators name commits that are not fetched here")
    if how.get("unresolved"):
        notes.append(f"{how['unresolved']} of {len(c['blobs'])} files are not resolvable here (a clone without "
                     f"the public refs that hold them, or an archive); their identifiers and sizes are in the "
                     f"closure and their gate findings are taken from it")
    stats = {"resolved": how, "rescanned": rescanned, "verdict": v, "objects": len(objs), "files": len(c["blobs"])}
    return out, notes, stats


# ---------------------------------------------------------------- reconstruct
def reconstruct(root: Path, into: Path) -> tuple[int, list[str]]:
    log: list[str] = []
    c = json.loads((root / CLOSURE).read_text())
    if into.exists() and any(into.iterdir()):
        return 1, [f"refusing: {into} exists and is not empty"]
    into.mkdir(parents=True, exist_ok=True)
    if _git(into, "init", "--bare", "--quiet", ".")[0]:
        return 1, ["git init failed (is git installed?)"]
    missing = []
    for sha in c["blobs"]:
        _how, data = resolve(root, c, sha)
        if data is None:
            missing.append(sha)
            continue
        rc, got = _git(into, "hash-object", "-w", "-t", "blob", "--stdin", data=data)
        if rc or got.decode().strip() != sha:
            return 1, [f"git stored {sha} under another identifier"]
    for sha, (kind, body) in sorted(_objects(c).items(), key=lambda x: ("tree", "commit", "tag").index(x[1][0])):
        # --literally: store the bytes as they are; fsck below is the check
        rc, got = _git(into, "hash-object", "-w", "--literally", "-t", kind, "--stdin", data=body)
        if rc or got.decode().strip() != sha:
            return 1, [f"git stored {kind} {sha} under another identifier"]
    tag = c["tag"]["object"]
    if _git(into, "update-ref", f"refs/tags/{TAG}", tag)[0]:
        return 1, ["git update-ref failed"]
    _, got = _git(into, "rev-parse", f"refs/tags/{TAG}")
    _, commit = _git(into, "rev-parse", f"{TAG}^{{commit}}")
    log.append(f"refs/tags/{TAG} -> {got.decode().strip()} (commit {commit.decode().strip()})")
    if missing:
        loc = sorted({r for s in missing for r in (c["blobs"][s].get("public_locator") or {}).get("refs", [])})
        log.append(f"{len(missing)} files are not in this clone; the tag, commit and tree objects are rebuilt and "
                   f"identical, the repository is incomplete. Fetch one of: {', '.join(loc) or 'n/a'}")
        return 3, log
    rc, _ = _git(into, "fsck", "--strict", "--no-dangling", "--no-progress")
    _, n = _git(into, "rev-list", "--objects", "--count", tag)
    want = len(c["objects"]) + len(c["blobs"])
    log.append(f"git fsck --strict: {'ok' if rc == 0 else 'FAIL'}; objects reachable from the tag: "
               f"{n.decode().strip()} (closure: {want})")
    if rc or int(n.decode().strip() or 0) != want:
        return 1, log
    log.append(f"push verdict in {CLOSURE}: {c['push']['verdict']}")
    log.append("nothing was pushed. The owner's command, after reading the verdict and its reasons "
               f"({RUNBOOK}, section A2):")
    log.append(f"  git -C {into} push <public remote> refs/tags/{TAG}:refs/tags/{TAG}")
    return 0, log


# -------------------------------------------------------------------- commands
def _write_block(root: Path, c: dict) -> None:
    rb = root / RUNBOOK
    doc = rb.read_text()
    i, j = doc.index(BEGIN), doc.index(END) + len(END)
    rb.write_text(doc[:i] + block(c) + doc[j:])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--repo", required=True)
    e.add_argument("--write", action="store_true")
    k = sub.add_parser("check")
    k.add_argument("--no-git", action="store_true", help="resolve files from the tree and the embedded copies only")
    k.add_argument("--write-block", action="store_true")
    r = sub.add_parser("reconstruct")
    r.add_argument("--into", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "export":
        closure, embedded = export(Path(a.repo).resolve())
        d = closure["derived"]
        print(f"{TAG}: {d['objects']['commit']} commits, {d['objects']['tree']} trees, "
              f"{d['distinct_files']['files']} distinct files; embedded {len(embedded)}; "
              f"push verdict {closure['push']['verdict']}")
        for x in closure["push"]["reasons"]:
            print("  reason:", x)
        if a.write:
            bd = ROOT / BLOB_DIR
            bd.mkdir(parents=True, exist_ok=True)
            for old in bd.glob("*"):
                if old.name not in embedded:
                    old.unlink()
            for sha, data in embedded.items():
                (bd / sha).write_bytes(data)
            (ROOT / CLOSURE).write_text(json.dumps(closure, indent=1) + "\n")
            _write_block(ROOT, closure)
            print(f"wrote {CLOSURE}, {len(embedded)} files under {BLOB_DIR}/ and the generated block of {RUNBOOK}")
        return 0
    if a.cmd == "reconstruct":
        rc, log = reconstruct(ROOT, Path(a.into).resolve())
        for ln in log:
            print(ln)
        return rc
    if a.write_block:
        _write_block(ROOT, json.loads((ROOT / CLOSURE).read_text()))
    bad, notes, stats = problems(ROOT, use_git=not a.no_git)
    for n in notes:
        print("note:", n)
    for b in bad:
        print("FAIL", b)
    if stats:
        print(f"  {stats['objects']} objects and {stats['files']} files; resolved: "
              + ", ".join(f"{k} {v}" for k, v in sorted(stats["resolved"].items()))
              + f"; gates rerun on {stats['rescanned']}; push verdict {stats['verdict']}")
    print("prereg-v3 closure:", "FAIL" if bad else "ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
