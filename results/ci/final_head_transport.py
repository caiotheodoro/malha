"""Pinned observations of the mutable refs that carry final-head export bundles (D227).

    uv run python results/ci/final_head_transport.py observe [--remote origin] [--out FILE]
    uv run python results/ci/final_head_transport.py pin FILE
    uv run python results/ci/final_head_transport.py check [--remote origin]
    uv run python results/ci/final_head_transport.py scope --write | --check

`slot_handover.py` carries a bundle under `refs/malha/final-head-local/<commit>/<16 hex>`.
The name binds the commit and the first 16 hex of the bundle's SHA-256, but the ref itself
is transport: it is not a commit, not a tag signed by anyone, and not part of the fixed
point. A host or a clone can move it to another object or delete it after a verifier has
read it. This script separates the three things a reader needs:

- the mutable advertisement: exactly what refs a remote advertised when observed;
- the immutable blob: the git object id and SHA-256 of the bytes that object then held,
  with the bundle re-verified by `final_head_export.py`;
- the durable archive: the same bytes in `results/ci/final_head_local/`, whose store is
  append-only and whose history is checked independently.

`observe` writes one observation outside the tree (or to `--out`). It fetches the
advertised refs only into the object store/FETCH_HEAD; it does not update a branch or a
transport ref of this clone. A ref that is malformed, unfetchable, not a blob, not its
name, or not a consistent bundle is kept as a row with its problems. Rows are never
dropped because they are red.

`pin` copies an observation into `results/ci/final_head_transport/observations/` under
the first 16 hex of the SHA-256 of its own bytes. It does not require the observation to
be green: a red observation is evidence too. Because `CLOSURE_SCOPE.md` is a generated
consequence of the pinned observations, the same `pin` write cascade regenerates it; an
already-present pin also rewrites a stale rendering rather than leaving the cascade half
applied. `check` recomputes the pinned rows from git and the tracked store, holds the
observation directory append-only, requires the committed scope rendering to be exactly
what the pins render to, compares successive observations for refs that moved or stopped
being advertised, and with `--remote` makes the same comparison against a fresh live
advertisement. Movement detection is conservative and one-sided: it can prove a difference
between two readings, never that a host did not move a ref and later move it back.

The scope rendering states what `closure-fixedpoint-check` does and does not close over.
It is generated so that the pinned-observation table in it cannot be transcribed.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str):
    key = f"_malha_final_head_transport_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


fx = _load("final_head_export")
ft = fx.ft
ci = fx.ci

SCHEMA = "malha-final-head-transport-observation/1"
OUT_DIR = HERE / "final_head_transport"
OBS_DIR = OUT_DIR / "observations"
SCOPE = OUT_DIR / "CLOSURE_SCOPE.md"
STORE_REL = f"{ci.CI_DIR}/final_head_transport/observations"
SCOPE_REL = f"{ci.CI_DIR}/final_head_transport/CLOSURE_SCOPE.md"
REF_PREFIX = "refs/malha/final-head-local"
REF = re.compile(rf"^{re.escape(REF_PREFIX)}/([0-9a-f]{{40}})/([0-9a-f]{{16}})$")
OBS_NAME = re.compile(r"^([0-9a-f]{16})\.json$")
SHA1 = re.compile(r"[0-9a-f]{40}$")
SHA256 = re.compile(r"[0-9a-f]{64}$")
OK, RED, REFUSED = 0, 1, 2


# ------------------------------------------------------------------ git plumbing


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str, repo: Path = ROOT, data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, input=data, capture_output=True, check=False)


def text(p: subprocess.CompletedProcess) -> str:
    return p.stdout.decode(errors="replace").strip()


def object_exists(obj: str, repo: Path = ROOT) -> bool:
    return bool(SHA1.fullmatch(obj)) and git("cat-file", "-e", obj, repo=repo).returncode == 0


def object_type(obj: str, repo: Path = ROOT) -> str | None:
    p = git("cat-file", "-t", obj, repo=repo)
    return text(p) if p.returncode == 0 else None


def object_bytes(obj: str, repo: Path = ROOT) -> bytes | None:
    p = git("cat-file", "blob", obj, repo=repo)
    return p.stdout if p.returncode == 0 else None


def object_hash(data: bytes, repo: Path = ROOT) -> str:
    return text(git("hash-object", "--no-filters", "--stdin", repo=repo, data=data))


def head_of(repo: Path = ROOT) -> str:
    return text(git("rev-parse", "HEAD", repo=repo))


# ------------------------------------------------------------------ observations


def advertise(remote: str, repo: Path = ROOT) -> tuple[list[tuple[str, str]], str | None]:
    """(object, ref) pairs exactly as `git ls-remote` printed them, or a transport error."""
    pattern = f"{REF_PREFIX}/*"
    p = git("ls-remote", remote, pattern, repo=repo)
    if p.returncode:
        err = p.stderr.decode(errors="replace").strip() or f"git ls-remote exited {p.returncode}"
        return [], err
    pairs = []
    for line in p.stdout.decode(errors="replace").splitlines():
        obj, sep, ref = line.partition("\t")
        pairs.append((obj, ref if sep else line))
    return sorted(pairs, key=lambda x: x[1]), None


def fetch_advertised(remote: str, refs: list[str], repo: Path = ROOT) -> str | None:
    """Fetch the advertised refs without updating any local ref. FETCH_HEAD is written."""
    if not refs:
        return None
    p = git("fetch", "--no-tags", remote, *refs, repo=repo)
    if p.returncode:
        return p.stderr.decode(errors="replace").strip() or f"git fetch exited {p.returncode}"
    return None


def _stored_path(data: bytes, commit: str | None) -> str | None:
    if not commit or not re.fullmatch(r"[0-9a-f]{40}", commit):
        return None
    return fx.stored_path(data, commit)


def assess(ref: str, obj: str, data: bytes | None, repo: Path = ROOT) -> dict:
    """One transport row, recomputed from the ref name, the object id and the blob bytes."""
    row = {"ref": ref, "object": obj, "problems": []}
    m = REF.match(ref)
    row["commit_in_name"] = m.group(1) if m else None
    row["sha256_16_in_name"] = m.group(2) if m else None
    if not m:
        row["problems"].append("not a ref <commit>/<16 hex> under the transport prefix")
    if not SHA1.fullmatch(obj or ""):
        row["problems"].append("the advertisement does not name a 40-hex git object id")
    if data is None:
        row.update(object_type=None, blob_sha256=None, bundle_commit=None, verdict=None,
                   verification_state="object_not_read", verification_problems=[],
                   stored_path=None, archived_in_tree=False)
        if SHA1.fullmatch(obj or ""):
            row["problems"].append("the object is not readable as a blob in this clone")
        return row

    actual_kind = object_type(obj, repo)
    got = object_hash(data, repo)
    # When the bytes hash to the advertised object id they are the content of that blob even
    # in a clone that has not fetched the object: the tracked archive is enough to recompute
    # the binding. If they do not hash to it, the local type is diagnostic only.
    kind = "blob" if got == obj else actual_kind
    row["object_type"] = kind
    if kind != "blob":
        row["problems"].append(f"the object is a {kind}, not a blob")
    if got != obj:
        row["problems"].append(f"git hashes the blob bytes as {got[:12]}, not the advertised "
                               f"object {obj[:12]}")
    digest = sha256(data)
    row["blob_sha256"] = digest
    if m and digest[:16] != m.group(2):
        row["problems"].append("the blob is not the bytes the ref name hashes")
    verdict = fx.verify(data, repo)
    row["bundle_commit"] = verdict["commit"]
    row["verdict"] = verdict["verdict"]
    row["verification_state"] = verdict["state"]
    row["verification_problems"] = verdict["problems"]
    if verdict["state"] != "consistent":
        row["problems"] += [f"bundle verification: {p}" for p in verdict["problems"]]
    if m and verdict["commit"] != m.group(1):
        row["problems"].append(f"the bundle is of {verdict['commit']}, not the commit the ref names")
    rel = _stored_path(data, verdict["commit"])
    row["stored_path"] = rel
    row["archived_in_tree"] = bool(rel and (repo / rel).is_file()
                                   and (repo / rel).read_bytes() == data)
    return row


def inspect(ref: str, obj: str, repo: Path = ROOT) -> dict:
    kind = object_type(obj, repo)
    row = assess(ref, obj, object_bytes(obj, repo) if kind == "blob" else None, repo)
    if kind != "blob":
        row["object_type"] = kind
        if kind is not None:
            row["problems"].append(f"the object is a {kind}, not a blob")
    local = git("rev-parse", "--verify", "--quiet", ref, repo=repo)
    row["local_ref_object"] = text(local) if local.returncode == 0 else None
    row["local_ref_state"] = ("same object" if row["local_ref_object"] == obj else
                              "different object" if row["local_ref_object"] else "not present")
    return row


def observe(remote: str = "origin", repo: Path = ROOT, now: str | None = None) -> dict:
    pairs, transport_error = advertise(remote, repo)
    refs = [ref for _, ref in pairs]
    fetch_error = None if transport_error else fetch_advertised(remote, refs, repo)
    rows = [inspect(ref, obj, repo) for obj, ref in pairs]
    stamp = now or dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    red = sum(bool(r["problems"]) for r in rows)
    red_verdicts = sum(r.get("verdict") == "red" for r in rows)
    red_kept = sum(bool(r["problems"]) or r.get("verdict") == "red" for r in rows)
    return {
        "schema": SCHEMA,
        "what": "one reading of the mutable transport refs a remote advertised, with the "
                "immutable object id and blob hash of each row recomputed where the object "
                "could be read. It is evidence of that reading only; it is not proof that "
                "the remote still advertises the same objects",
        "observed_utc": stamp,
        "remote": {"name": remote, "pattern": f"{REF_PREFIX}/*",
                   "transport_error": transport_error,
                   "fetch_error": fetch_error},
        "observer": {"head": head_of(repo),
                     "tree": text(git("rev-parse", "HEAD^{tree}", repo=repo)),
                     "worktree_clean": text(git("status", "--porcelain", repo=repo)) == ""},
        "refs": rows,
        "summary": {"advertised": len(rows), "rows_with_problems": red,
                    "consistent_bundles": sum(r["verification_state"] == "consistent" for r in rows),
                    "archived_in_tree": sum(bool(r["archived_in_tree"]) for r in rows),
                    "red_verdict_rows": red_verdicts,
                    "problem_rows_kept": red,
                    "red_rows_kept": red_kept},
        "limits": [
            ("a later observation can prove movement or disappearance; nothing can prove that "
             "a host never moved a ref back to the same object"),
            "the object id and SHA-256 bind bytes, not the fact that the test run took place",
            ("fetching the objects writes FETCH_HEAD and objects in this clone; no branch or "
             "transport ref is updated"),
        ],
    }


def dump(obs: dict) -> bytes:
    return (json.dumps(obs, indent=1, ensure_ascii=False) + "\n").encode()


def observe_problems(obs: dict) -> list[str]:
    bad = []
    if obs["remote"].get("transport_error"):
        bad.append(f"transport: {obs['remote']['transport_error']}")
    if obs["remote"].get("fetch_error"):
        bad.append(f"fetch: {obs['remote']['fetch_error']}")
    for row in obs.get("refs", []):
        bad += [f"{row['ref']}: {p}" for p in row.get("problems", [])]
    return bad


def observe_cmd(remote: str, out_path: Path | None, repo: Path = ROOT, out=print) -> int:
    obs = observe(remote, repo)
    data = dump(obs)
    if out_path is None:
        base = ft.local_dir(repo).parent / "final-head-transport"
        base.mkdir(parents=True, exist_ok=True)
        out_path = base / f"observation-{sha256(data)[:16]}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    tag = "final head transport observe"
    problems = observe_problems(obs)
    for p in problems:
        out(f"{tag}: PROBLEM ({p})")
    out(f"{tag}: {len(obs['refs'])} ref row(s), {obs['summary']['problem_rows_kept']} with "
        f"problems and {obs['summary']['red_verdict_rows']} red-verdict row(s) kept; SHA-256 "
        f"{sha256(data)}; wrote {out_path}")
    return RED if problems else OK


# ------------------------------------------------------------------ pinned observations


def pinned_name(data: bytes) -> str:
    return f"{sha256(data)[:16]}.json"


def pinned_files(repo: Path = ROOT) -> list[Path]:
    return sorted(OBS_DIR.glob("*.json")) if repo == ROOT else sorted(
        (repo / STORE_REL).glob("*.json"))


def pin(path: Path, repo: Path = ROOT, out=print) -> int:
    tag = "final head transport pin"
    data = path.read_bytes()
    try:
        obs = json.loads(data)
    except ValueError:
        out(f"{tag}: REFUSED (not a JSON observation); nothing was written")
        return REFUSED
    if not isinstance(obs, dict) or obs.get("schema") != SCHEMA:
        out(f"{tag}: REFUSED (not an observation of schema {SCHEMA}); nothing was written")
        return REFUSED
    dest = repo / STORE_REL / pinned_name(data)
    if dest.exists():
        same = dest.read_bytes() == data
        if not same:
            out(f"{tag}: REFUSED (the content-addressed path holds other bytes)")
            return REFUSED
        scope = write_scope(repo)
        out(f"{tag}: {dest.relative_to(repo)} already holds these bytes; regenerated "
            f"{scope.relative_to(repo).as_posix()} so the pin cascade is not left half applied")
        return OK
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    scope = write_scope(repo)
    summary = obs.get("summary", {})
    red = summary.get("problem_rows_kept", 0)
    red_verdicts = summary.get("red_verdict_rows", 0)
    out(f"{tag}: wrote {dest.relative_to(repo).as_posix()} ({len(obs.get('refs', []))} ref row(s), "
        f"{red} with problems and {red_verdicts} red-verdict row(s) kept) and regenerated "
        f"{scope.relative_to(repo).as_posix()}; the commit that adds them is the archive")
    return OK


def history(repo: Path = ROOT) -> dict[str, list[tuple[str, str]]]:
    log = git("log", "--reverse", "--no-renames", "--name-status", "--format=commit %H", "--",
              STORE_REL, repo=repo).stdout.decode(errors="replace")
    out: dict[str, list[tuple[str, str]]] = {}
    commit = None
    for line in log.splitlines():
        if line.startswith("commit "):
            commit = line.split()[1]
        elif "\t" in line and commit:
            status, path = line.split("\t", 1)
            out.setdefault(path, []).append((commit, status))
    return out


def blob_for_validation(row: dict, repo: Path) -> tuple[bytes | None, str | None]:
    """Bytes for a pinned row: the tracked archive first, then the object store."""
    rel = row.get("stored_path")
    digest = row.get("blob_sha256")
    if isinstance(rel, str) and (repo / rel).is_file():
        data = (repo / rel).read_bytes()
        if digest == sha256(data):
            return data, "tracked store"
    obj = row.get("object") or ""
    if object_type(obj, repo) == "blob":
        data = object_bytes(obj, repo)
        if data is not None and digest == sha256(data):
            return data, "object store"
    return None, None


SCALARS = ("ref", "object", "commit_in_name", "sha256_16_in_name", "object_type",
           "blob_sha256", "bundle_commit", "verdict", "verification_state",
           "verification_problems", "stored_path", "archived_in_tree", "problems")


def validate_row(row: dict, repo: Path = ROOT) -> list[str]:
    bad = []
    if not isinstance(row, dict):
        return ["a ref row is not an object"]
    data, source = blob_for_validation(row, repo)
    if data is None:
        return [(f"{row.get('ref')}: the pinned blob bytes are in neither the tracked store nor "
                 "this clone's object store")]
    recomputed = assess(str(row.get("ref")), str(row.get("object")), data, repo)
    for key in SCALARS:
        if key == "archived_in_tree":
            continue
        if row.get(key) != recomputed.get(key):
            bad.append(f"{row.get('ref')}: field `{key}` is not what the pinned bytes recompute to")
    if row.get("verification_state") == "consistent":
        if recomputed.get("archived_in_tree") is not True:
            bad.append(f"{row.get('ref')}: the consistent bundle bytes are not archived in the "
                       "tracked store now")
        elif source != "tracked store":
            bad.append(f"{row.get('ref')}: the bytes validate only from the mutable object store")
    return bad


def validate_observation(data: bytes, repo: Path = ROOT) -> tuple[dict | None, list[str]]:
    try:
        obs = json.loads(data)
    except ValueError:
        return None, ["not JSON"]
    if not isinstance(obs, dict) or obs.get("schema") != SCHEMA:
        return None, [f"not an observation of schema {SCHEMA}"]
    bad = []
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", str(obs.get("observed_utc"))):
        bad.append("observed_utc is not an ISO UTC second")
    head = str((obs.get("observer") or {}).get("head"))
    if not SHA1.fullmatch(head):
        bad.append("the observer head is not a commit id")
    elif not fx.in_clone(head, repo):
        bad.append(f"the observer head {head[:12]} is not in this clone")
    elif (obs.get("observer") or {}).get("tree") != fx.tree_of(head, repo):
        bad.append("the observer tree is not the tree git gives for the observer head")
    rows = obs.get("refs")
    if not isinstance(rows, list):
        bad.append("refs is not a list")
        rows = []
    for row in rows:
        bad += validate_row(row, repo)
    summary = obs.get("summary") or {}
    red = sum(bool(isinstance(r, dict) and r.get("problems")) for r in rows)
    if summary.get("advertised") != len(rows):
        bad.append("the summary does not count the ref rows kept in the file")
    if summary.get("rows_with_problems") != red or summary.get("problem_rows_kept") != red:
        bad.append("the summary does not count the problem rows kept in the file")
    if summary.get("consistent_bundles") != sum(
            isinstance(r, dict) and r.get("verification_state") == "consistent" for r in rows):
        bad.append("the summary does not count the consistent bundles")
    if summary.get("archived_in_tree") != sum(
            bool(isinstance(r, dict) and r.get("archived_in_tree")) for r in rows):
        bad.append("the summary does not count the rows archived in the tree when observed")
    red_verdicts = sum(isinstance(r, dict) and r.get("verdict") == "red" for r in rows)
    if summary.get("red_verdict_rows") != red_verdicts:
        bad.append("the summary does not count the rows whose bundle verdict is red")
    red_kept = sum(bool(isinstance(r, dict) and r.get("problems"))
                   or isinstance(r, dict) and r.get("verdict") == "red" for r in rows)
    if summary.get("red_rows_kept") != red_kept:
        bad.append("the summary does not count every red row kept in the file")
    return obs, bad


def snapshot(obs: dict) -> dict[str, str]:
    return {r["ref"]: r["object"] for r in obs.get("refs", [])
            if isinstance(r, dict) and isinstance(r.get("ref"), str) and isinstance(r.get("object"), str)}


def movement(snaps: list[tuple[str, dict[str, str]]]) -> tuple[list[str], list[str]]:
    """(problems, notes) of a chronological sequence of ref -> object snapshots."""
    seen: dict[str, dict] = {}
    problems, notes = [], []
    for label, snap in snaps:
        for ref, obj in sorted(snap.items()):
            if ref not in seen:
                seen[ref] = {"object": obj, "first": label, "missing": False}
                notes.append(f"{ref}: first advertised as {obj[:12]} in {label}")
                continue
            old = seen[ref]
            if obj != old["object"]:
                problems.append(f"{ref} moved from {old['object'][:12]} to {obj[:12]} at {label}")
                old["object"] = obj
                old["missing"] = False
            elif old["missing"]:
                notes.append(f"{ref} reappeared at {label} with the same object {obj[:12]}")
                old["missing"] = False
        for ref, old in sorted(seen.items()):
            if ref not in snap and not old["missing"]:
                problems.append(f"{ref} was advertised as {old['object'][:12]} in {old['first']} "
                                f"and is not advertised in {label} (moved, deleted or hidden)")
                old["missing"] = True
    return problems, notes


def observation_key(item: tuple[Path, dict]) -> tuple[str, str]:
    return str(item[1].get("observed_utc")), item[0].name


def check(repo: Path = ROOT, remote: str | None = None, out=print) -> int:
    tag = "final head transport"
    problems, notes = [], []
    files = pinned_files(repo)
    hist = history(repo)
    present = {f"{STORE_REL}/{p.name}" for p in files}
    for rel in sorted(set(hist) - present):
        problems.append(f"{rel} was pinned and is no longer in the tree: a red or green row "
                        "is not deleted")
    observations = []
    for path in files:
        rel = f"{STORE_REL}/{path.name}"
        data = path.read_bytes()
        m = OBS_NAME.match(path.name)
        if not m or pinned_name(data) != path.name:
            problems.append(f"{rel} is not named by the SHA-256 of its bytes")
        obs, bad = validate_observation(data, repo)
        problems += [f"{rel}: {p}" for p in bad]
        statuses = [s for _, s in hist.get(rel, [])]
        if any(s != "A" for s in statuses):
            problems.append(f"{rel} was modified or removed in history ({', '.join(statuses)})")
        elif not statuses:
            notes.append(f"{rel} is not in a commit yet")
        if obs:
            observations.append((path, obs))
            red = sum(bool(isinstance(r, dict) and r.get("problems")) for r in obs.get("refs", []))
            if red:
                notes.append(f"{rel} keeps {red} row(s) with transport or verification problems")
    observations.sort(key=observation_key)
    scope_file = scope_path(repo)
    rendered_scope = scope_text(observations)
    if not scope_file.is_file() or scope_file.read_text() != rendered_scope:
        problems.append(f"{SCOPE_REL} is not what the pinned observations render to")
    snaps = [(str(o.get("observed_utc")), snapshot(o)) for _, o in observations]
    moved, move_notes = movement(snaps)
    problems += moved
    notes += move_notes
    if remote:
        live = observe(remote, repo)
        live_bad = observe_problems(live)
        problems += [f"live {remote}: {p}" for p in live_bad]
        if not live["remote"].get("transport_error"):
            moved, live_notes = movement([*snaps, (f"live {live['observed_utc']}", snapshot(live))])
            problems += [p for p in moved if p not in problems]
            added = sorted(set(snapshot(live)) - set().union(*(set(s) for _, s in snaps))) if snaps \
                else sorted(snapshot(live))
            notes += live_notes + [f"live observation adds unpinned ref {r}" for r in added]
    if not files:
        notes.append("no observation is pinned")
    for p in problems:
        out(f"{tag}: PROBLEM ({p})")
    for n in notes:
        out(f"{tag}: note ({n})")
    if not problems:
        out(f"{tag}: {len(files)} pinned observation(s) hold; every consistent row is archived "
            "in the tracked store, the closure-scope rendering is current, and no advertised ref "
            "moved across the observations read")
    return RED if problems else OK


# ------------------------------------------------------------------ closure scope rendering


def scope_text(observations: list[tuple[Path, dict]] | None = None) -> str:
    observations = observations or []
    L = [
        "# What final-head transport pinning does, and what closure does not close over",
        "",
        ("Generated by `results/ci/final_head_transport.py scope --write` or the `pin` write "
         "cascade; `scope --check` compares it. The table is derived from the pinned "
         "observations, not typed."),
        "",
        "## The fixed point closes over",
        "",
        "- the ordered closing steps of one wave as `closure_runbook.py` judges them;",
        ("- the walk ledger's hash chain, committed prefix history, named failed-evidence byte "
         "copies and declared event schemas;"),
        ("- the derived pushed-head entry, the outcome file rendered from that ledger, the "
         "release-close record of `results/ci/`, and the branch tip origin held when checked;"),
        ("- the contents identity rule for receipts: a receipt of another commit is evidence "
         "for the head only when the trees are identical outside `results/ci/`."),
        "",
        "## The fixed point does not close over",
        "",
        ("- mutable transport refs under `refs/malha/final-head-local/`: they are neither "
         "branches nor tracked files, can move or disappear without a commit, and are not read "
         "by `closure-fixedpoint-check`;"),
        ("- rows still sitting in one clone's git directory before export, or an export that "
         "was never stored or carried;"),
        ("- what a remote advertises after the fixed-point check, GitHub's later state for a "
         "hosted run, or any host's retention of objects;"),
        ("- whether a local test run truly took place: bundle verification recomputes fit to "
         "the commit, while hosted rows can be read again from the run they name;"),
        "- scientific claims outside the evidence chain, registered or otherwise.",
        "",
        "## What this layer adds",
        "",
        ("An observation pins one remote advertisement to immutable object ids and blob "
         "SHA-256 values at its observation time. The durable copy is the append-only tracked "
         "store of bundles. Comparing pinned observations, or a pinned observation with a live "
         "advertisement, detects a ref that moved or stopped being advertised. It cannot prove "
         "that a host never moved a ref and later restored the same object. Malformed, "
         "unfetchable, inconsistent and red rows are kept in the observation with their "
         "problems; deleting a pinned observation is itself a check failure."),
        "",
        "## Pinned observations",
        "",
        "| file | observed UTC | ref rows | rows with problems kept | red-verdict rows | consistent bundles | archived in tree |",
        "|---|---|---|---|---|---|---|",
    ]
    for path, obs in observations:
        s = obs.get("summary") or {}
        L.append(f"| `{path.name}` | `{obs.get('observed_utc')}` | {s.get('advertised')} | "
                 f"{s.get('rows_with_problems')} | {s.get('red_verdict_rows')} | "
                 f"{s.get('consistent_bundles')} | {s.get('archived_in_tree')} |")
    if not observations:
        L.append("| none | — | 0 | 0 | 0 | 0 | 0 |")
    L += ["", ("The transport layer is evidence plumbing only. It writes no final-head row, "
                "opens no test gate, moves no branch, and changes no frozen file or result input."), ""]
    return "\n".join(L)


def scope_path(repo: Path = ROOT) -> Path:
    return repo / SCOPE_REL


def scope_observations(repo: Path = ROOT) -> list[tuple[Path, dict]]:
    observations = []
    for path in pinned_files(repo):
        try:
            obs = json.loads(path.read_text())
        except ValueError:
            continue
        if isinstance(obs, dict) and obs.get("schema") == SCHEMA:
            observations.append((path, obs))
    observations.sort(key=observation_key)
    return observations


def write_scope(repo: Path = ROOT) -> Path:
    path = scope_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(scope_text(scope_observations(repo)))
    return path


def scope_cmd(mode: str, repo: Path = ROOT, out=print) -> int:
    text = scope_text(scope_observations(repo))
    tag = "final head transport scope"
    path = scope_path(repo)
    if mode == "--write":
        path = write_scope(repo)
        out(f"{tag}: wrote {path.relative_to(repo).as_posix()}")
        return OK
    if not path.is_file() or path.read_text() != text:
        out(f"{tag}: STALE ({path.relative_to(repo).as_posix()} is not what the pinned "
            "observations render to)")
        return RED
    out(f"{tag}: the closure-scope rendering is current")
    return OK


def _opt(args: list[str], name: str) -> str | None:
    return args[args.index(name) + 1] if name in args[:-1] else None


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    if cmd == "observe":
        out_arg = _opt(args, "--out")
        return observe_cmd(_opt(args, "--remote") or "origin",
                           Path(out_arg).resolve() if out_arg else None)
    if cmd == "pin" and len(args) > 1 and Path(args[1]).is_file():
        return pin(Path(args[1]))
    if cmd == "check":
        return check(remote=_opt(args, "--remote"))
    if cmd == "scope" and len(args) > 1 and args[1] in ("--write", "--check"):
        return scope_cmd(args[1])
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
