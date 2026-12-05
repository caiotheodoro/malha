"""The execution pack for the unpushed `prereg-v3` tag: what the owner runs, in order, and
what refuses anything else. It pushes nothing.

D117 gave the owner a package: the evidence, the choices, a decision file, and a preflight
and a postflight that read the remote. Four things were still prose or missing. The check
that a repository holds *the* recorded tag object needed git and a rebuild. The owner's
command had a placeholder where the remote goes and no rehearsal. Nothing said which
records of the tree change after a push and which have. Nothing said how a push is taken
back, and what taking it back does not undo. And the only thing between a tag made today
and the public remote was a sentence in a runbook.

  build        Recompute the pack from the tree (standard library, no git, no network).
               `--write` writes the pack file and the generated document.
  check        Offline gate. The pack and the document are what `build` gives; the recorded
               objects hash to their identifiers; no program in the tree runs a push or
               makes a tag outside the declared scratch sites; the records do not disagree
               about where the tag is.
  verify-object
               The recorded tag object, byte for byte, without git. With `--repo DIR`, the
               same comparison against what a git repository holds under the name.
  stage        Preflight (D117), the tag rebuilt into an empty directory, the guard
               installed there as its `pre-push` hook, the remote's refs written next to
               it. Prints the owner's two commands only on go.
  guard        The hook. Reads what git is about to send and refuses the registered name
               unless it is the recorded object, alone, with the owner's decision on file.
  install-guard
               The same hook for the clone this script is in (a local file, not tracked).
  lint-command Says whether a command line has the shape of the owner's command.
  verify-rollback
               After the owner has taken the tag back: the name is gone from the remote
               and no other ref of the snapshot was deleted or rewritten.

No command here runs a push, creates, moves or deletes a tag, or sets a date. `stage`
writes into a directory it has just made; `install-guard` writes one hook file.

    uv run python scripts/prereg_v3_execution_pack.py build --write
    uv run python scripts/prereg_v3_execution_pack.py check
    uv run python scripts/prereg_v3_execution_pack.py verify-object
    uv run python scripts/prereg_v3_execution_pack.py stage --into /tmp/prereg-v3-staged
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import shlex
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = "results/provenance/prereg_v3_execution_pack.json"
DOC = "docs/PREREG_V3_EXECUTION_PACK.md"
STATEMENT = "results/provenance/tag_statement.json"
DECISIONS_LOG = "docs/DECISIONS.md"
SCHEMA = "malha-prereg-v3-execution-pack/1"
STAGED = "/tmp/prereg-v3-staged"
ROLLBACK_ENV = "MALHA_PREREG_V3_ROLLBACK"
ZERO = "0" * 40
SCAN_ROOTS = ("Makefile", "scripts", ".github", "src")
RUNNERS = {"_git", "git", "run", "call", "check_call", "check_output", "Popen", "system", "popen"}
# A ref written by a program, and why it is not a write to a repository anyone uses.
DECLARED_SITES = {
    ("scripts/prereg_v3_closure.py", "reconstruct", "ref_write"):
        "points refs/tags/prereg-v3 at the recorded object in a bare repository it has just "
        "initialised in an empty directory; it refuses a directory that is not empty",
    # wave-11 lane revenue-field-migration-rehearsal (D173), declared at the integration (D176):
    # all three run in the repository the rehearsal has just initialised under a temporary
    # directory, which has no remote and borrows this clone's objects read-only
    ("scripts/revenue_field_migration_rehearsal.py", "__init__", "ref_write"):
        "points the one branch of the scratch repository it has just initialised under a temporary "
        "directory at this clone's HEAD; that repository has no remote",
    ("scripts/revenue_field_migration_rehearsal.py", "list_head", "ref_write"):
        "names the scratch repository's HEAD as a made-up next integrated head, in that scratch "
        "repository only, so that the frozen-base tool can list it there",
    ("scripts/revenue_field_migration_rehearsal.py", "drop_added_refs", "ref_write"):
        "deletes the made-up integrated-head branches of the scratch repository again",
    # wave-15 lane seed521-owner-readiness-drift-repair (D214): the same confinement as
    # the rehearsal above. The function is called only with `self.dir`, the scratch clone
    # the readiness walk has just made; it never names this repository.
    ("scripts/v3x_seed521_owner_readiness.py", "scrub_integrated_refs", "ref_write"):
        "deletes inherited integrated-head refs inside the scratch clone the readiness walk "
        "has just initialised under a temporary directory; that repository has no remote",
}
STATES = ("not_started", "decision_invalid", "declined", "decided_preflight_pending", "ready_to_push",
          "pushed_records_pending", "pushed_records_migrated", "inconsistent")


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


O = _load("prereg_v3_owner_package")
K, P = O.K, O.P
TAG, REF = O.TAG, O.REF


def _sha256_file(root: Path, rel: str) -> str | None:
    f = root / rel
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None


# ------------------------------------------------------- the recorded object, by hand
def object_facts(c: dict, rec: dict) -> dict:
    """The tag object and what it names, recomputed from the bytes in the closure."""
    objs = K._objects(c)
    tag_sha = c["tag"]["object"]
    kind, body = objs.get(tag_sha, ("", b""))
    th = P.parse_headers(body) if kind == "tag" else {}
    commit = th.get("object", [""])[0]
    ckind, cbody = objs.get(commit, ("", b""))
    ch = P.parse_headers(cbody) if ckind == "commit" else {}
    parents = ch.get("parent", [])
    pkind, pbody = objs.get(parents[0], ("", b"")) if parents else ("", b"")
    tagger = th.get("tagger", [""])[0]
    m = re.search(r" (\d+) ([+-]\d{4})$", tagger)
    wrong = sorted(s for s, (k, b) in objs.items() if P.object_sha(k, b) != s)
    rows = [
        ("tag_bytes_hash_to_recorded_identifier", kind == "tag" and P.object_sha("tag", body) == tag_sha
         == rec["tag_object_sha"]),
        ("tag_names_recorded_commit", commit == rec["commit_sha"] and th.get("type", [""])[0] == "commit"),
        ("tag_name_is_registered_name", th.get("tag", [""])[0] == TAG),
        ("commit_bytes_hash_to_identifier", ckind == "commit" and P.object_sha("commit", cbody) == commit),
        ("commit_has_recorded_tree_and_parent", ch.get("tree", [""])[0] == rec["tree_sha"]
         and parents == [rec["parent_sha"]]),
        ("parent_is_a_root_commit", pkind == "commit" and not P.parse_headers(pbody).get("parent")),
        ("tag_and_commits_are_unsigned", b"-----BEGIN" not in body and "gpgsig" not in ch),
        ("every_closure_object_hashes_to_its_identifier", not wrong),
    ]
    return {
        "tag_object": tag_sha, "tag_object_bytes": len(body),
        "tag_object_sha256": hashlib.sha256(body).hexdigest(),
        "names": {"object": commit, "type": th.get("type", [""])[0], "tag": th.get("tag", [""])[0]},
        "tagger_time_epoch_authors_clock": int(m.group(1)) if m else None,
        "tagger_timezone": m.group(2) if m else None,
        "message_sha256": hashlib.sha256(body.split(b"\n\n", 1)[-1]).hexdigest(),
        "commit": commit, "commit_bytes": len(cbody), "commit_sha256": hashlib.sha256(cbody).hexdigest(),
        "tree": ch.get("tree", [""])[0], "parents": parents,
        "objects_reachable": len(c["objects"]) + len(c["blobs"]),
        "checks": [{"id": i, "ok": bool(ok)} for i, ok in rows],
        "ok": all(ok for _, ok in rows),
    }


def repo_problems(repo: Path, c: dict, rec: dict) -> list[str]:
    """A git repository against the recorded object. Reads; writes nothing there."""
    facts = object_facts(c, rec)
    rc, got = O._git(repo, "rev-parse", "--verify", "--quiet", REF)
    have = got.decode().strip()
    if rc or not have:
        return [f"{repo}: no {REF} there"]
    if have != facts["tag_object"]:
        return [(f"{repo}: {REF} is {have}, not the recorded tag object {facts['tag_object']}: a tag made "
                "later under the registered name is another object")]
    rc, body = O._git(repo, "cat-file", "tag", have)
    if rc or hashlib.sha256(body).hexdigest() != facts["tag_object_sha256"]:
        return [f"{repo}: the tag object there does not have the recorded bytes"]
    ok, why = O.check_source(repo, c, rec)
    return [] if ok else [f"{repo}: {why}"]


# ---------------------------------------------------------------- the owner's command
def public_url(audit: dict) -> str | None:
    slug = audit.get("remote") or ""
    return f"https://{slug}.git" if re.fullmatch(r"github\.com/[\w.-]+/[\w.-]+", slug) else None


def push_argv(url: str, staged: str = STAGED, dry_run: bool = False, delete: bool = False) -> list[str]:
    return ["git", "-C", staged, "push", *(["--dry-run"] if dry_run else []), "--porcelain",
            "--no-follow-tags", url, f":{REF}" if delete else f"{REF}:{REF}"]


def command_problems(cmd: str, url: str | None, delete: bool = False) -> list[str]:
    """Is this the owner's command and nothing more: one remote, one refspec, no option
    that sends another ref or overwrites one."""
    try:
        argv = shlex.split(cmd)
    except ValueError as e:
        return [f"not a command line: {e}"]
    while argv and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", argv[0]):
        name = argv.pop(0).split("=", 1)[0]
        if name != ROLLBACK_ENV or not delete:
            return [f"sets {name}: no variable belongs in front of this command"]
    if argv[:1] != ["git"] or "push" not in argv:
        return ["not a git push"]
    i = argv.index("push")
    if [a for a in argv[1:i] if a != "-C"] != argv[2:i] or len(argv[1:i]) not in (0, 2):
        return ["options before `push` other than -C <directory>"]
    opts = [a for a in argv[i + 1:] if a.startswith("-")]
    rest = [a for a in argv[i + 1:] if not a.startswith("-")]
    bad = [f"option {o} is not allowed" for o in opts
           if o not in ("--dry-run", "--porcelain", "--no-follow-tags")]
    if len(rest) != 2:
        return bad + [f"needs exactly one remote and one refspec; got {len(rest)} arguments"]
    remote, spec = rest
    if spec != (f":{REF}" if delete else f"{REF}:{REF}"):
        bad.append(f"refspec is {spec!r}: " + ("a forced update" if spec.startswith("+") else
                                              "not the registered name on both sides"))
    if url and remote != url:
        bad.append(f"remote is {remote!r}, not the audited public remote {url}")
    return bad


# ------------------------------------------------------------------------- the guard
def guard_problems(lines: list[str], root: Path = ROOT, env: dict | None = None) -> list[str]:
    """What a pre-push hook is given on standard input, one ref per line. An empty list
    lets the push through. Pushes that do not touch the registered name are not judged."""
    env = os.environ if env is None else env
    rows = [ln.split() for ln in lines if ln.strip()]
    mine = [r for r in rows if len(r) == 4 and r[2] == REF]
    if not mine:
        return []
    rec, c = O._json(root, P.RECORD), O._json(root, K.CLOSURE)
    if rec is None or c is None:
        return [f"{P.RECORD} or {K.CLOSURE} is missing: the recorded object cannot be read"]
    want = rec["tag_object_sha"]
    out = []
    if len(rows) != 1:
        out.append(f"{REF} must go alone; this push carries {len(rows)} refs")
    _local_ref, local, _remote_ref, remote = mine[0]
    if local == ZERO:
        if remote != want:
            out.append(f"deleting {REF}: what the remote holds under the name is {remote}, not the "
                       "recorded object; that is not this pack's rollback")
        if env.get(ROLLBACK_ENV) != want:
            out.append(f"deleting {REF} is the rollback and is the owner's: set {ROLLBACK_ENV} to the "
                       "recorded tag object to say so")
        return out
    if local != want:
        out.append(f"the object offered as {REF} is {local}; the recorded tag object is {want}. A tag made "
                   "later under the registered name is another object and is not pushed")
    if remote != ZERO:
        out.append(f"the remote already has {REF} ({remote}); a tag is not moved")
    d, bad = O.decision_problems(root, c)
    if d is None:
        out.append(f"no owner decision is on file ({O.DECISION})")
    elif bad:
        out += bad
    elif d["decision"] == "decline_push":
        out.append("the owner decision on file is decline_push")
    set_ = [k for k in O.DATE_ENV if env.get(k)]
    if set_:
        out.append(f"{', '.join(set_)} set: no date is set by hand around this tag")
    return out


def hook_text(root: Path, python: str | None = None) -> str:
    return ("#!/bin/sh\n"
            "# prereg-v3 guard (scripts/prereg_v3_execution_pack.py install-guard / stage).\n"
            "# Refuses refs/tags/prereg-v3 unless it is the recorded object, alone, with the owner's\n"
            "# decision on file. A local hook: `--no-verify` skips it. It stops an accident.\n"
            f"exec {shlex.quote(python or sys.executable)} "
            f"{shlex.quote(str(root / 'scripts' / 'prereg_v3_execution_pack.py'))} guard\n")


def install_hook(git_dir: Path, root: Path = ROOT) -> tuple[bool, str]:
    hooks = git_dir / "hooks"
    f = hooks / "pre-push"
    body = hook_text(root)
    if f.exists() and f.read_text() != body:
        return False, f"{f} exists and is another hook; not replaced"
    hooks.mkdir(parents=True, exist_ok=True)
    f.write_text(body)
    f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return True, str(f)


# ------------------------------------------------------- what the tree's programs run
class _Calls(ast.NodeVisitor):
    def __init__(self) -> None:
        self.stack: list[str] = []
        self.hits: list[tuple[int, str, str]] = []

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        if name in RUNNERS:
            words, texts = [], []
            for a in node.args:
                for x in (a.elts if isinstance(a, (ast.List, ast.Tuple)) else [a]):
                    if isinstance(x, ast.Constant) and isinstance(x.value, str):
                        words.append(x.value)
                        texts.append(x.value)
                    elif isinstance(x, ast.JoinedStr):
                        texts.append("".join(v.value for v in x.values
                                             if isinstance(v, ast.Constant) and isinstance(v.value, str)))
            kind = _kind(words, texts)
            if kind:
                self.hits.append((node.lineno, self.stack[-1] if self.stack else "<module>", kind))
        self.generic_visit(node)


def _kind(words: list[str], texts: list[str]) -> str | None:
    shell = " ".join(t for t in texts if " " in t)
    if "push" in words or re.search(r"\bgit\b[^\n]*\bpush\b", shell):
        return "push"
    if "update-ref" in words or re.search(r"\bgit\b[^\n]*\bupdate-ref\b", shell):
        return "ref_write"
    if ("tag" in words and not {"-l", "--list", "-v", "--points-at", "--contains", "cat-file"} & set(words)
            and ("git" in words or len(words) > 1)) or re.search(r"\bgit\b[^\n]*\btag\s+-[asfdm]", shell):
        return "tag_write"
    return None


def scan_tree(root: Path = ROOT) -> dict:
    """Every place a program of the tree could send a ref or write one: argv calls and
    shell lines. Tests are not read: they push to scratch repositories on disk."""
    files: list[Path] = []
    for r in SCAN_ROOTS:
        p = root / r
        files += [p] if p.is_file() else sorted(q for q in p.rglob("*") if q.is_file()) if p.is_dir() else []
    hits, n = [], 0
    for f in files:
        rel = f.relative_to(root).as_posix()
        if f.suffix == ".py":
            n += 1
            try:
                v = _Calls()
                v.visit(ast.parse(f.read_text()))
            except (SyntaxError, UnicodeDecodeError):
                hits.append({"file": rel, "line": 0, "where": "<unparsed>", "kind": "unparsed"})
                continue
            hits += [{"file": rel, "line": ln, "where": fn, "kind": k} for ln, fn, k in v.hits]
        elif f.name == "Makefile" or f.suffix in (".sh", ".yml", ".yaml", ".mk"):
            n += 1
            for i, ln in enumerate(f.read_text(errors="replace").splitlines(), 1):
                s = ln.strip()
                if s.startswith("#") or (f.name == "Makefile" and not ln.startswith("\t")):
                    continue
                k = _kind([], [s + " "])
                if k:
                    hits.append({"file": rel, "line": i, "where": "<line>", "kind": k})
    for h in hits:
        h["declared"] = DECLARED_SITES.get((h["file"], h["where"], h["kind"]))
    return {"files_read": n, "hits": hits, "undeclared": [h for h in hits if not h["declared"]]}


# ------------------------------------------------------------ where the records stand
def migration(root: Path = ROOT) -> dict:
    """Which records say the tag is on the remote, which have been rewritten after a push,
    and what is next. Read from the tree; the remote is not read here."""
    c = O._json(root, K.CLOSURE)
    pkg = O.build(root)
    pre, post = O._json(root, O.PREFLIGHT), O._json(root, O.POSTFLIGHT)
    d, bad = O.decision_problems(root, c)
    valid = d is not None and not bad
    pushing = valid and d["decision"] != "decline_push"
    audit_on = pkg["remote_as_last_audited"]["tag_present_on_remote"] is True
    stmt = O._json(root, STATEMENT) or {}
    srow = next((t for t in stmt.get("tags", []) if t.get("tag") == TAG), {})
    stmt_current = stmt.get("source_sha256") == _sha256_file(root, O.AUDIT)
    seen_on = post is not None and post.get("remote_tag_state") == "pushed_recorded_object"
    other = [rel for o, rel in ((pre, O.PREFLIGHT), (post, O.POSTFLIGHT))
             if o is not None and o.get("remote_tag_state") == "another_object_under_the_name"]
    dsha = _sha256_file(root, O.DECISION)
    log = (root / DECISIONS_LOG).read_text() if (root / DECISIONS_LOG).is_file() else ""
    entry = bool(dsha) and dsha in log
    pkg_status = O.status(pkg, pre, post)[0]
    f = root / O.PACKAGE
    pkg_current = f.is_file() and f.read_text() == json.dumps(pkg, indent=1) + "\n"
    steps = [
        {"id": "owner_decision_on_file", "by": "owner", "writes_to_remote": False,
         "how": f"decision-template, then a name and a date, in {O.DECISION}",
         "done": valid, "state": "none" if d is None else "invalid" if bad else d["decision"]},
        {"id": "preflight_go", "by": "program", "writes_to_remote": False,
         "how": "scripts/prereg_v3_execution_pack.py stage --into <empty directory> --write",
         "done": bool(pre and pre.get("go")),
         "state": "no observation" if pre is None else f"go={str(pre.get('go')).lower()} observed "
                                                       f"{pre.get('observed_at_utc')}"},
        {"id": "tag_on_remote", "by": "owner", "writes_to_remote": True,
         "how": "the owner's command (section 3)", "done": seen_on or audit_on,
         "state": "no observation" if post is None else f"{post.get('remote_tag_state')} observed "
                                                        f"{post.get('observed_at_utc')}"},
        {"id": "postflight_recorded", "by": "program", "writes_to_remote": False,
         "how": "scripts/prereg_v3_owner_package.py postflight --remote origin --before <snapshot> --write",
         "done": seen_on and post.get("ok") is True, "state": "no observation" if post is None
         else f"ok={str(post.get('ok')).lower()}"},
        {"id": "tag_audit_rewritten", "by": "program", "writes_to_remote": False,
         "how": "git fetch --tags origin; scripts/release_gate.py tags --remote origin --write",
         "done": audit_on, "state": str(pkg["remote_as_last_audited"]["tag_status"])},
        {"id": "tag_statement_rebuilt", "by": "program", "writes_to_remote": False,
         "how": "scripts/provenance_consistency.py build",
         "done": srow.get("present_on_remote") is True and stmt_current,
         "state": f"{srow.get('status')}; built from the committed audit: {str(stmt_current).lower()}"},
        {"id": "owner_package_rebuilt", "by": "program", "writes_to_remote": False,
         "how": "scripts/prereg_v3_proof.py verify --write; scripts/prereg_v3_owner_package.py build --write; "
                "scripts/prereg_v3_execution_pack.py build --write",
         "done": pkg_status == "pushed" and pkg_current,
         "state": f"{pkg_status}; the committed package is {'current' if pkg_current else 'stale'}"},
        {"id": "decision_entry_written", "by": "owner", "writes_to_remote": False,
         "how": f"a dated entry in {DECISIONS_LOG} that quotes the SHA-256 of the decision file and says "
                "what the package's list asks for",
         "done": entry, "state": "no decision file" if dsha is None else
         "quoted" if entry else "the log does not quote the decision file's hash"},
    ]
    done = {s["id"]: s["done"] for s in steps}
    if other:
        state, why = "inconsistent", f"a tag of that name that is not the recorded object was seen ({other[0]})"
    elif (seen_on or audit_on) and not pushing:
        state, why = "inconsistent", "a record has the tag on the remote and no valid decision to push is on file"
    elif d is None:
        state, why = "not_started", "no owner decision is on file and no record has the tag on the remote"
    elif bad:
        state, why = "decision_invalid", "an owner decision file is present and is not valid"
    elif not pushing:
        state, why = "declined", "the owner declined; the limitation stands and nothing goes to the remote"
    elif not (seen_on or audit_on):
        state, why = (("ready_to_push", "a decision to push is on file and the last preflight says go")
                      if done["preflight_go"] else
                      ("decided_preflight_pending", "a decision to push is on file; no preflight says go"))
    elif all(done.values()):
        state, why = "pushed_records_migrated", "the tag is on the remote and every record says so"
    else:
        state, why = "pushed_records_pending", "the tag is on the remote; records still describe it as absent"
    order = [s["id"] for s in steps]
    if state == "declined":
        order = ["owner_decision_on_file", "decision_entry_written"]
        pend = [i for i in order if not done[i]] + ([] if pkg_current else ["owner_package_rebuilt"])
    else:
        pend = [i for i in order if not done[i]]
    return {"state": state, "states": list(STATES), "why": why, "steps": steps, "pending": pend,
            "next": pend[0] if pend and state != "inconsistent" else None,
            "decision_file_sha256": dsha}


# ---------------------------------------------------------------------------- rollback
def rollback(url: str | None, want: str) -> list[dict]:
    u = url or "<public remote>"
    env = f"{ROLLBACK_ENV}={want} "
    return [
        {"from": "not_started", "undo": [], "remote": "untouched",
         "note": "nothing was done; there is nothing to take back"},
        {"from": "decided_preflight_pending / ready_to_push",
         "undo": [f"rm -rf {STAGED} {STAGED}.refs.json   # the scratch directory and the snapshot",
                  (f"# replace {O.DECISION} (decision-template --decision decline_push, a name, a date), or "
                  "remove it in a new commit"),
                  "uv run python scripts/prereg_v3_owner_package.py build --write",
                  "uv run python scripts/prereg_v3_execution_pack.py build --write"],
         "remote": "untouched",
         "note": "a decision that was committed stays in the history; it is superseded, not erased"},
        {"from": "pushed_records_pending",
         "undo": [env + shlex.join(push_argv(u, delete=True)) + "   # the owner's, run by no script",
                  ("uv run python scripts/prereg_v3_execution_pack.py verify-rollback --remote origin "
                  f"--before {STAGED}.refs.json"),
                  "uv run python scripts/prereg_v3_owner_package.py postflight --remote origin --write",
                  "# then as for a decision not yet executed"],
         "remote": f"{REF} deleted; no other ref touched",
         "note": "see what a rollback does not undo"},
        {"from": "pushed_records_migrated",
         "undo": ["# as for pushed_records_pending, then:",
                  ("git revert <the commit that rewrote the tag audit, the statement, the proof and the "
                  "packages>   # a new commit; history is not rewritten"),
                  "uv run python scripts/release_gate.py tags --remote origin --write",
                  "uv run python scripts/provenance_consistency.py build",
                  "make provenance-gate",
                  (f"# a dated entry in {DECISIONS_LOG}: the push was withdrawn, on which day, and why; the "
                  "entry that reported the push is not edited")],
         "remote": f"{REF} deleted; no other ref touched",
         "note": "the paper and the release indexes that quoted the tag as present are rebuilt by their own "
                 "targets after the revert"},
    ]


NOT_UNDONE = [
    ("A clone, a fork or a mirror made while the tag was on the remote keeps the tag and every object it "
    "reaches. Deleting the name does not reach them."),
    "The hosting service may go on serving the objects by identifier after the name is gone.",
    ("The day the remote received the tag, and the day it was deleted, stay in the service's event log. A "
    "second push gets a later day, not the first one."),
    "The decision file, once committed, stays in the history. A rollback supersedes it.",
    ("Nothing about the registration changes in either direction: the evidence level does not depend on a "
    "remote, before the push, after it, or after it is taken back."),
]
NEVER = [
    "a push with --force, --force-with-lease, --tags, --follow-tags, --mirror, --all or a `+` refspec",
    f"a tag named {TAG} made or moved in any clone; the recorded object is rebuilt from bytes, never made",
    "do not sign the recorded tag: a signature is part of the object and gives it another identifier",
    "a rewrite of any public ref, to roll forward or to roll back",
    "a deletion of any ref other than the registered name",
    "a date set by hand (" + ", ".join(O.DATE_ENV) + ")",
    "`--no-verify` on the owner's command: it skips the guard",
]
GUARD_RULES = [
    f"a push that does not name {REF} is not judged and goes through",
    f"{REF} goes alone: any other ref in the same push refuses it",
    "the object offered under the name is the recorded tag object, or the push is refused",
    "the remote has no tag of that name yet, or the push is refused",
    f"{O.DECISION} is valid for the findings in force and is a decision to push, or the push is refused",
    "no variable that sets a git date is set, or the push is refused",
    (f"a deletion of the name is refused unless {ROLLBACK_ENV} holds the recorded tag object and the "
    "remote holds that object under the name"),
]


# ------------------------------------------------------------------------ the pack
def build(root: Path = ROOT) -> dict:
    rec, c = O._json(root, P.RECORD), O._json(root, K.CLOSURE)
    audit = O._json(root, O.AUDIT) or {}
    url = public_url(audit)
    u = url or "<public remote>"
    facts = object_facts(c, rec)
    scan = scan_tree(root)
    v = c["push"]["verdict"]
    return {
        "schema": SCHEMA,
        "what": ("What the repository owner runs to put the recorded prereg-v3 tag object on the public "
                 "remote, or to take it back, and what refuses anything else. Generated by "
                 "scripts/prereg_v3_execution_pack.py build --write from the tree; not edited by hand. "
                 "Nothing here is a date, and nothing was pushed, tagged or signed to produce it."),
        "tag": TAG,
        "inputs": {rel: _sha256_file(root, rel) for rel in
                   (P.RECORD, K.CLOSURE, O.PACKAGE, O.AUDIT, O.PREFLIGHT, O.POSTFLIGHT, O.DECISION)},
        "object_verification": {
            **facts,
            "by_hand": [
                {"run": f"git -C <repository> rev-parse {REF}", "prints": facts["tag_object"]},
                {"run": f"git -C <repository> rev-parse '{REF}^{{commit}}'", "prints": facts["commit"]},
                {"run": f"git -C <repository> cat-file tag {facts['tag_object']} | sha256sum",
                 "prints": facts["tag_object_sha256"]},
                {"run": f"git -C <repository> rev-list --objects --count {facts['tag_object']}",
                 "prints": str(facts["objects_reachable"])},
            ]},
        "push": {
            "verdict": v, "available": v in O.PUSH_DECISIONS,
            "decision_needed": O.PUSH_DECISIONS.get(v),
            "public_remote": url, "public_remote_from": O.AUDIT, "refspec": f"{REF}:{REF}",
            "staged_repository": STAGED,
            "stage": f"uv run python scripts/prereg_v3_execution_pack.py stage --into {STAGED} --write",
            "dry_run": shlex.join(push_argv(u, dry_run=True)),
            "command": shlex.join(push_argv(u)),
            "prints_on_success": f"*\t{REF}:{REF}\t[new tag]",
            "remote_then_lists": [f"{facts['tag_object']}\t{REF}", f"{facts['commit']}\t{REF}^{{}}"],
            "remote_listing": f"git ls-remote {u} {REF} '{REF}^{{}}'",
            "command_problems": command_problems(shlex.join(push_argv(u)), url),
        },
        "guard": {"hook": "pre-push", "rules": GUARD_RULES, "rollback_variable": ROLLBACK_ENV,
                  "installed_by": ["stage (into the staged repository)",
                                   "install-guard (into the clone this script is in)"],
                  "limits": [("a hook is a local file: `--no-verify`, another clone or another machine is "
                             "not stopped by it"),
                             "it cannot tell who wrote the decision file",
                             ("what stops a tag that reached the remote some other way is the postflight "
                             "and the tag audit, after the fact")]},
        "tree_scan": {"roots": list(SCAN_ROOTS), "not_read": ["tests/"],
                      "hits": [{k: v for k, v in h.items() if k != "line"} for h in scan["hits"]],
                      "undeclared": len(scan["undeclared"])},
        "migration": migration(root),
        "rollback": rollback(url, facts["tag_object"]),
        "rollback_does_not_undo": NOT_UNDONE,
        "never": NEVER,
    }


def render(p: dict) -> str:
    ov, pu, mg = p["object_verification"], p["push"], p["migration"]
    mark = {True: "yes", False: "no", None: "n/a"}
    L = [
        "# prereg-v3: the execution pack", "",
        (f"<!-- Generated by scripts/prereg_v3_execution_pack.py build --write from {PACK}. Do not edit by "
        "hand; `check` compares it. -->"), "",
        (f"For the repository owner, after `{O.DOC}` has been read and a choice made. That page is the "
        "decision; this one is the execution: the object, the two commands, where the records stand, and "
        "the way back. Every value is read from a generated file. Nothing was pushed, tagged, signed or "
        "dated by hand to produce it. A push does not date the registration: the remote records the day "
        "it receives the tag, and that day is after the measurements."), "",
        "## 1. Where it stands", "",
        f"Migration state: **`{mg['state']}`** ({mg['why']}).", "",
        f"States: {', '.join(f'`{s}`' for s in mg['states'])}.", "",
        "| Step | By | Writes to the remote | Done | As recorded in the tree |", "|---|---|---|---|---|",
        *[f"| `{s['id']}` | {s['by']} | {mark[s['writes_to_remote']]} | {mark[bool(s['done'])]} | "
          f"{s['state']} |" for s in mg["steps"]], "",
        f"Next: {('`' + mg['next'] + '`') if mg['next'] else 'nothing; resolve the inconsistency first' if mg['state'] == 'inconsistent' else 'nothing'}.",
        "", "How each step is done:", "",
        *[f"- `{s['id']}`: {s['how']}." for s in mg["steps"]], "",
        ("The table is read from committed files. It does not read the remote; `stage` and `postflight` do, "
        "and what they saw is in the observation files, each with the day and the machine that read it."), "",
        "## 2. The object", "",
        "| What | Value |", "|---|---|",
        f"| recorded tag object | `{ov['tag_object']}` |",
        f"| its bytes | {ov['tag_object_bytes']} |",
        f"| SHA-256 of those bytes | `{ov['tag_object_sha256']}` |",
        f"| names | object `{ov['names']['object']}`, type `{ov['names']['type']}`, tag `{ov['names']['tag']}` |",
        (f"| tagger time in the object (the authors' clock) | epoch {ov['tagger_time_epoch_authors_clock']} "
        f"{ov['tagger_timezone']} |"),
        f"| SHA-256 of the tag message | `{ov['message_sha256']}` |",
        f"| commit | `{ov['commit']}` ({ov['commit_bytes']} bytes, SHA-256 `{ov['commit_sha256']}`) |",
        f"| tree | `{ov['tree']}` |",
        f"| parents | {', '.join(f'`{x}`' for x in ov['parents'])} |",
        f"| objects reachable from the tag | {ov['objects_reachable']} |", "",
        ("Recomputed from the bytes in the closure, without git "
        "(`scripts/prereg_v3_execution_pack.py verify-object`):"), "",
        *[f"- `{r['id']}`: {'ok' if r['ok'] else 'NO'}" for r in ov["checks"]], "",
        ("The same, by hand, in any repository said to hold the tag "
        "(`verify-object --repo <repository>` runs them):"), "",
        "| Run | Prints |", "|---|---|",
        *[f"| `{r['run'].replace('|', chr(92) + '|')}` | `{r['prints']}` |" for r in ov["by_hand"]], "",
        ("An identifier that differs in one character is another object. A tag made today on the recorded "
        "commit, with the recorded message and the recorded second set by hand, differs."), "",
        "## 3. The owner's commands", "",
        (f"Push verdict in force: `{pu['verdict']}`; a push is "
        f"{'available with the decision `' + str(pu['decision_needed']) + '`' if pu['available'] else 'not available'}. "
        f"The remote is the one the committed tag audit read (`{pu['public_remote_from']}`)."), "",
        ("Stage. This reads the remote, rebuilds the tag into an empty directory, installs the guard there "
        "and writes the remote's refs beside it. It pushes nothing, and prints the commands below only "
        "on go:"), "",
        "```bash", pu["stage"], "```", "",
        "Rehearse. Nothing is sent:", "",
        "```bash", pu["dry_run"], "```", "",
        "Push. The owner's own command, which no script here runs:", "",
        "```bash", pu["command"], "```", "",
        (f"On success git prints `{pu['prints_on_success'].replace(chr(9), '<TAB>')}`. Then "
        f"`{pu['remote_listing']}` lists exactly:"), "",
        "```", *pu["remote_then_lists"], "```", "",
        "After:", "",
        "```bash",
        f"uv run python scripts/prereg_v3_owner_package.py postflight --remote origin --before {STAGED}.refs.json --write",
        "git fetch --tags origin",
        "uv run python scripts/release_gate.py tags --remote origin --write",
        "uv run python scripts/provenance_consistency.py build",
        "uv run python scripts/prereg_v3_proof.py verify --write",
        "uv run python scripts/prereg_v3_owner_package.py build --write",
        "uv run python scripts/prereg_v3_execution_pack.py build --write",
        "make provenance-gate", "```", "",
        "## 4. What refuses anything else", "",
        f"The guard is a `{p['guard']['hook']}` hook, installed by: {'; '.join(p['guard']['installed_by'])}.",
        "", *[f"- {r}." for r in p["guard"]["rules"]], "",
        "Its limits:", "", *[f"- {r}." for r in p["guard"]["limits"]], "",
        (f"Programs of the tree that could send a ref or write one (read: {', '.join(f'`{r}`' for r in p['tree_scan']['roots'])}; "
        f"not read: {', '.join(f'`{r}`' for r in p['tree_scan']['not_read'])}, which push to scratch "
        f"repositories on disk). Sites found: {len(p['tree_scan']['hits'])}; not declared: "
        f"{p['tree_scan']['undeclared']}."), "",
        *([f"- `{h['file']}`, `{h['where']}`, `{h['kind']}`: "
           f"{h['declared'] or 'NOT DECLARED'}." for h in p["tree_scan"]["hits"]] or ["- none."]), "",
        "Never, forward or back:", "", *[f"- {r}." for r in p["never"]], "",
        "## 5. Rollback", "",
        *[x for r in p["rollback"] for x in (
            f"### From `{r['from']}`", "", f"Remote: {r['remote']}. {r['note'][0].upper()}{r['note'][1:]}.", "",
            *(["```bash", *r["undo"], "```", ""] if r["undo"] else []))],
        "What a rollback does not undo:", "", *[f"- {r}" for r in p["rollback_does_not_undo"]], "",
        "## 6. Inputs", "",
        "| File | SHA-256 |", "|---|---|",
        *[f"| `{k}` | {('`' + v + '`') if v else 'not in the tree'} |" for k, v in p["inputs"].items()], "",
    ]
    return "\n".join(L)


def generated(root: Path = ROOT) -> dict[str, str]:
    p = build(root)
    return {PACK: json.dumps(p, indent=1) + "\n", DOC: render(p)}


def problems(root: Path = ROOT) -> list[str]:
    if O._json(root, K.CLOSURE) is None or O._json(root, P.RECORD) is None:
        return [f"{K.CLOSURE} or {P.RECORD}: missing"]
    out = []
    gen = generated(root)
    for rel, body in gen.items():
        f = root / rel
        if not f.is_file():
            out.append(f"{rel}: missing (run build --write)")
        elif f.read_text() != body:
            out.append(f"{rel}: stale (run build --write)")
    p = json.loads(gen[PACK])
    out += [f"{K.CLOSURE}: {r['id']} does not hold" for r in p["object_verification"]["checks"] if not r["ok"]]
    out += [f"{PACK}: the owner's command is not of the allowed shape: {x}" for x in p["push"]["command_problems"]]
    if p["push"]["public_remote"] is None:
        out.append(f"{O.AUDIT}: names no remote the owner's command can be written for")
    for h in scan_tree(root)["undeclared"]:
        out.append(f"{h['file']}:{h['line']}: a program of the tree runs a {h['kind']} ({h['where']}) that "
                   "is not a declared scratch site")
    if p["migration"]["state"] == "inconsistent":
        out.append(f"migration: {p['migration']['why']}")
    out += P.wording_problems(root, [DOC])
    return out


# ---------------------------------------------------------------------------- staging
def stage(root: Path, into: Path, remote: str = "origin", **kw) -> tuple[dict, list[str]]:
    """Preflight with the tag rebuilt into `into`, the guard installed there, the refs of
    the remote written beside it. Writes nothing to the remote."""
    obs = O.preflight(root, remote, rebuild_into=into, **kw)
    log = []
    if (into / "HEAD").is_file():
        ok, where = install_hook(into, root)
        log.append(f"guard {'installed at' if ok else 'NOT installed:'} {where}")
        bad = repo_problems(into, O._json(root, K.CLOSURE), O._json(root, P.RECORD))
        log += bad or [f"{into}: holds the recorded tag object, byte for byte"]
    if obs.get("refs") is not None:
        snap = Path(str(into) + ".refs.json")
        snap.write_text(json.dumps(obs["refs"], indent=1, sort_keys=True) + "\n")
        log.append(f"wrote the remote's refs to {snap}")
    return obs, log


def verify_rollback(root: Path, remote: str, before: dict[str, str] | None, refs: dict | None = None) -> dict:
    post = O.postflight(root, remote, before, refs=refs, fetch=False)
    rows = {r["id"]: r for r in post["checks"]}
    bad = []
    if post["remote_tag_state"] != "not_pushed":
        bad.append(f"the remote still has {REF}: {post['remote_tag_state']}")
    for i in ("registration_tags_unchanged", "no_ref_rewritten"):
        if i in rows and rows[i]["ok"] is False:
            bad.append(f"{i}: {rows[i]['detail']}")
    if before is None:
        bad.append("no snapshot given (--before): that no other ref changed is not shown")
    return {"remote_tag_state": post["remote_tag_state"], "problems": bad, "ok": not bad,
            "nothing_was_written_to_the_remote": True}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--write", action="store_true")
    sub.add_parser("check")
    vo = sub.add_parser("verify-object")
    vo.add_argument("--repo")
    st = sub.add_parser("stage")
    st.add_argument("--into", required=True, help="an empty or absent directory")
    st.add_argument("--remote", default="origin")
    st.add_argument("--write", action="store_true", help=f"write {O.PREFLIGHT}")
    sub.add_parser("guard").add_argument("rest", nargs="*")
    sub.add_parser("install-guard")
    lc = sub.add_parser("lint-command")
    lc.add_argument("command")
    lc.add_argument("--rollback", action="store_true")
    vr = sub.add_parser("verify-rollback")
    vr.add_argument("--remote", default="origin")
    vr.add_argument("--before")
    a = ap.parse_args(argv)

    if a.cmd == "build":
        gen = generated(ROOT)
        p = json.loads(gen[PACK])
        print(f"{TAG}: migration state {p['migration']['state']}; next: {p['migration']['next']}; object "
              f"checks {'ok' if p['object_verification']['ok'] else 'FAIL'}; push sites not declared: "
              f"{p['tree_scan']['undeclared']}")
        if a.write:
            for rel, body in gen.items():
                (ROOT / rel).write_text(body)
            print(f"wrote {PACK} and {DOC}")
        return 0
    if a.cmd == "check":
        bad = problems(ROOT)
        for x in bad:
            print("FAIL", x)
        print("prereg-v3 execution pack:", "FAIL" if bad else "ok")
        return 1 if bad else 0
    rec, c = O._json(ROOT, P.RECORD), O._json(ROOT, K.CLOSURE)
    if a.cmd == "verify-object":
        facts = object_facts(c, rec)
        for r in facts["checks"]:
            print(f"  {'ok ' if r['ok'] else 'NO '} {r['id']}")
        print(f"recorded tag object {facts['tag_object']}; SHA-256 of its {facts['tag_object_bytes']} bytes "
              f"{facts['tag_object_sha256']}")
        bad = [] if facts["ok"] else ["the closure does not give the recorded object"]
        if a.repo:
            rb = repo_problems(Path(a.repo).resolve(), c, rec)
            print(f"{a.repo}: " + ("the recorded tag object, byte for byte" if not rb else "NOT the recorded object"))
            bad += rb
        for x in bad:
            print("FAIL", x)
        return 2 if bad else 0
    if a.cmd == "stage":
        into = Path(a.into).resolve()
        obs, log = stage(ROOT, into, a.remote)
        O._print(obs, "go")
        for x in log:
            print(x)
        if obs["go"]:
            url = public_url(O._json(ROOT, O.AUDIT) or {}) or "<public remote>"
            print("nothing was pushed. The owner's commands, a rehearsal and then the push:")
            print("  " + shlex.join(push_argv(url, str(into), dry_run=True)))
            print("  " + shlex.join(push_argv(url, str(into))))
        else:
            print("NO-GO. Nothing was pushed and no push command is printed. The guard in the staged "
                  "repository refuses the tag as long as this holds.")
        if a.write:
            (ROOT / O.PREFLIGHT).write_text(json.dumps(O.stamp(ROOT, obs, a.remote), indent=1) + "\n")
            print(f"wrote {O.PREFLIGHT}; run both builds with --write")
        return 0 if obs["go"] else 2
    if a.cmd == "guard":
        bad = guard_problems(sys.stdin.read().splitlines(), ROOT)
        for x in bad:
            print(f"prereg-v3 guard: REFUSED: {x}", file=sys.stderr)
        return 1 if bad else 0
    if a.cmd == "install-guard":
        rc, out = O._git(ROOT, "rev-parse", "--git-common-dir")
        if rc:
            print("not a git clone", file=sys.stderr)
            return 1
        ok, where = install_hook((ROOT / out.decode().strip()).resolve(), ROOT)
        print(("installed " if ok else "NOT installed: ") + where)
        return 0 if ok else 1
    if a.cmd == "lint-command":
        bad = command_problems(a.command, public_url(O._json(ROOT, O.AUDIT) or {}), delete=a.rollback)
        for x in bad:
            print("FAIL", x)
        print("the owner's command:", "FAIL" if bad else "ok")
        return 1 if bad else 0
    before = json.loads(Path(a.before).read_text()) if a.before else None
    res = verify_rollback(ROOT, a.remote, before)
    for x in res["problems"]:
        print("FAIL", x)
    print(f"rollback: {'ok' if res['ok'] else 'FAIL'}; {REF} on the remote: {res['remote_tag_state']}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
