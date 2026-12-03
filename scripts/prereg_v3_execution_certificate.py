"""A push / no-push certificate for the unpushed `prereg-v3` tag. It pushes nothing.

The owner's package (D117) and the execution pack (D139) say what the owner decides and
runs. Both are written by programs that share their code: the pack imports the package,
the package imports the closure and the proof. This script is a second reader. It imports
none of them. It reads the committed files with the standard library and recomputes six
things on its own:

  tag_object       the recorded tag object, from its bytes
  target_commit    the commit it names, its tree and its parent
  frozen_text      the registration text and the frozen files of the tagged tree against
                   the files in this tree
  migration_state  where the records stand, against what the pack says
  rollback         the way back the pack prints, line by line
  push_command     the owner's command the pack prints, word by word

and one verdict: `push` or `no_push`, with every reason for a `no_push` by name. A `push`
verdict says a push by the owner is permitted by the records of the tree. It is not a push,
it does not say the owner should push, and it does not date the registration.

  build      Recompute the certificate from the tree. `--write` writes it and its document.
  check      Offline gate: the committed certificate is what `build` gives, and no section
             fails. The verdict may be `no_push`; that is not a failure. Where git and a
             clone are there, git's own hashing must agree and a tag of the registered
             name in the clone must be the recorded object.
  gate       Exit 0 on `push`, 2 on `no_push`, 1 when the certificate is not valid.
  verify     The same three exits for a certificate file given by path, against this tree.
  observe    Read the tags of the remote (a read; nothing is sent). `--write` records it.
  verify-local --repo DIR
             Does a git repository hold the recorded object under the registered name:
             exit 0 it does, 2 it has no such tag, 1 it has another object under the name.

No command here sends a ref, makes, moves or deletes a tag, signs anything or sets a date.

    uv run python scripts/prereg_v3_execution_certificate.py build --write
    uv run python scripts/prereg_v3_execution_certificate.py check
    uv run python scripts/prereg_v3_execution_certificate.py gate
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "prereg-v3"
REF = f"refs/tags/{TAG}"
SCHEMA = "malha-prereg-v3-execution-certificate/1"
OBS_SCHEMA = "malha-prereg-v3-certificate-observation/1"
CERT = "results/provenance/prereg_v3_execution_certificate.json"
DOC = "docs/PREREG_V3_EXECUTION_CERTIFICATE.md"
OBSERVATION = "results/provenance/prereg_v3_certificate_observation.json"
RECORD = "results/v22/prereg_v3_provenance.json"
CLOSURE = "results/provenance/prereg_v3_closure.json"
BUNDLE = "results/provenance/prereg_v3_objects.json"
PROOF = "results/provenance/prereg_v3_proof.json"
PACKAGE = "results/provenance/prereg_v3_owner_package.json"
PACK = "results/provenance/prereg_v3_execution_pack.json"
AUDIT = "results/provenance/tag_audit.json"
STATEMENT = "results/provenance/tag_statement.json"
PREFLIGHT = "results/provenance/prereg_v3_owner_preflight.json"
POSTFLIGHT = "results/provenance/prereg_v3_owner_postflight.json"
DECISION = "results/provenance/prereg_v3_owner_decision.json"
# Hashed into the certificate. The tag statement is read too and is not hashed: it quotes the
# last entry of the decision log and is rebuilt with every new entry; what the certificate
# takes from it is in the certificate, and `check` recomputes that.
INPUTS = (RECORD, CLOSURE, BUNDLE, PROOF, PACKAGE, PACK, AUDIT, PREFLIGHT, POSTFLIGHT, OBSERVATION,
          DECISION)
DECISION_SCHEMA = "malha-prereg-v3-owner-decision/1"
PUSH_DECISIONS = {"owner_waiver_required": "push_with_waiver", "gate_clean": "push_gate_clean"}
# The keys of a decision file, as the package's template prints them (D190). Typed here because
# this script imports none of the others; a test compares the two.
DECISION_KEYS = ("schema", "what", "decision", "tag_object", "push_verdict", "findings_digest",
                 "accepted_findings", "statement", "no_new_tag_object", "no_date_set_by_hand",
                 "decided_by", "decided_on")
REGISTRATION_NAME = re.compile(r"refs/tags/(prereg-[^^]*)")
ROLLBACK_ENV = "MALHA_PREREG_V3_ROLLBACK"
# Files of the tagged tree that the project treats as frozen (AGENTS.md, rule 2).
FROZEN = re.compile(r"PRE-REGISTRATION[^/]*\.md|CONTRACTS\.md|AGENTS\.md|taxonomy\.json|src/.+")
# Words that must not appear in a command the owner is told to run, forward or back.
FORBIDDEN = ("--force", "--force-with-lease", "-f", "--tags", "--follow-tags", "--mirror", "--all",
             "--no-verify", "--delete", "-d", "--prune", "--signed", "--atomic", "--set-upstream", "-u",
             "filter-branch", "filter-repo", "rebase", "--amend", "update-ref")
# The pack's migration states, and the phase each one belongs to as this script reads it.
PHASE_OF = {"not_started": "no_decision", "decision_invalid": "decision_invalid", "declined": "declined",
            "decided_preflight_pending": "decided", "ready_to_push": "decided",
            "pushed_records_pending": "on_remote", "pushed_records_migrated": "on_remote",
            "inconsistent": "inconsistent"}
SECTIONS = ("tag_object", "target_commit", "frozen_text", "migration_state", "rollback", "push_command")
NOT_SHOWN = [
    "when the registration was written, tagged or committed: the times in the objects are the authors' clock",
    "who wrote an owner decision file: a program cannot tell",
    ("the state of the remote now: the certificate reads the observations committed in the tree, each "
     "with the time and the machine of its reading; `stage` reads the remote again before the owner's "
     "command is printed"),
    ("that the release gates pass on the tagged history: the push verdict of the closure is quoted, "
     "not recomputed"),
    "that a push happened, or that it should: the verdict is a permission by the records, nothing more",
]


# ------------------------------------------------------------------------- reading
def _json(root: Path, rel: str):
    f = root / rel
    try:
        return json.loads(f.read_text()) if f.is_file() else None
    except (ValueError, UnicodeDecodeError):
        return None


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _file_sha256(root: Path, rel: str) -> str | None:
    f = root / rel
    return _sha256(f.read_bytes()) if f.is_file() else None


def git_id(kind: str, body: bytes) -> str:
    """The identifier git gives an object: SHA-1 over `<type> <length>NUL<bytes>`."""
    return hashlib.sha1(f"{kind} {len(body)}\0".encode() + body).hexdigest()


def _canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _objects(doc: dict | None) -> dict[str, tuple[str, bytes]]:
    out = {}
    for sha, o in ((doc or {}).get("objects") or {}).items():
        try:
            out[sha] = (o["type"], base64.b64decode(o["b64"], validate=True))
        except (KeyError, TypeError, ValueError):
            out[sha] = ("", b"")
    return out


def headers(body: bytes) -> list[tuple[str, str]]:
    """Header lines of a tag or commit object, in order, up to the blank line."""
    out = []
    for ln in body.split(b"\n\n", 1)[0].decode("utf-8", "replace").split("\n"):
        if ln.startswith(" ") and out:
            out[-1] = (out[-1][0], out[-1][1] + "\n" + ln[1:])
        else:
            k, _, v = ln.partition(" ")
            out.append((k, v))
    return out


def _first(h: list[tuple[str, str]], key: str) -> str | None:
    return next((v for k, v in h if k == key), None)


def _epoch_utc(line: str | None) -> str | None:
    m = re.search(r" (\d+) [+-]\d{4}$", line or "")
    return (dt.datetime.fromtimestamp(int(m.group(1)), dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            if m else None)


def tree_files(objs: dict, sha: str, prefix: str = "") -> dict[str, str] | None:
    """path -> blob identifier for a tree, walked through the closure. None if a tree is missing."""
    kind, body = objs.get(sha, ("", b""))
    if kind != "tree":
        return None
    out, i = {}, 0
    while i < len(body):
        try:
            j = body.index(b" ", i)
            k = body.index(b"\0", j)
        except ValueError:
            return None
        mode, name, oid = body[i:j], body[j + 1:k].decode("utf-8", "replace"), body[k + 1:k + 21].hex()
        i = k + 21
        if mode == b"40000":
            sub = tree_files(objs, oid, prefix + name + "/")
            if sub is None:
                return None
            out.update(sub)
        else:
            out[prefix + name] = oid
    return out


def _row(cid: str, ok: bool, detail: str) -> dict:
    return {"id": cid, "ok": bool(ok), "detail": detail}


def _section(sid: str, rows: list[dict], **extra) -> dict:
    return {"id": sid, "ok": all(r["ok"] for r in rows), "checks": rows, **extra}


def _tag_row(doc: dict | None) -> dict:
    return next((t for t in (doc or {}).get("tags", []) if t.get("tag") == TAG), {})


class Tree:
    """The committed files this script reads, loaded once."""

    def __init__(self, root: Path):
        self.root = root
        for name, rel in (("rec", RECORD), ("closure", CLOSURE), ("bundle", BUNDLE), ("proof", PROOF),
                          ("pkg", PACKAGE), ("pack", PACK), ("audit", AUDIT), ("stmt", STATEMENT),
                          ("pre", PREFLIGHT), ("post", POSTFLIGHT), ("obs", OBSERVATION),
                          ("decision", DECISION)):
            setattr(self, name, _json(root, rel))
        self.objs = _objects(self.closure)
        self.bobjs = _objects(self.bundle)
        self.missing = [rel for rel, v in ((RECORD, self.rec), (CLOSURE, self.closure), (BUNDLE, self.bundle),
                                           (PROOF, self.proof), (PACKAGE, self.pkg), (PACK, self.pack),
                                           (AUDIT, self.audit), (STATEMENT, self.stmt)) if not isinstance(v, dict)]


# --------------------------------------------------------------------- 1. tag object
def tag_object(t: Tree) -> dict:
    rec = t.rec
    want = rec.get("tag_object_sha")
    kind, body = t.objs.get(want, ("", b""))
    h = headers(body)
    named = {
        RECORD: want, CLOSURE: (t.closure.get("tag") or {}).get("object"),
        PACKAGE: (t.pkg.get("recorded") or {}).get("tag_object"),
        PACK: (t.pack.get("object_verification") or {}).get("tag_object"),
        PROOF: (t.proof.get("record") or {}).get("recorded_tag_object_sha"),
        AUDIT: (_tag_row(t.audit).get("recorded_provenance") or {}).get("recorded_tag_object_sha"),
    }
    for rel, o in ((PREFLIGHT, t.pre), (POSTFLIGHT, t.post), (OBSERVATION, t.obs)):
        if isinstance(o, dict):
            named[rel] = o.get("recorded_tag_object")
    differ = sorted(rel for rel, v in named.items() if v != want)
    wrong = sorted(s for s, (k, b) in t.objs.items() if not k or git_id(k, b) != s)
    blob_dir = t.root / str(t.closure.get("blob_dir") or "")
    emb = sorted(s for s, b in (t.closure.get("blobs") or {}).items() if b.get("embedded"))
    bad_blobs = [s for s in emb if not (blob_dir / s).is_file()
                 or git_id("blob", (blob_dir / s).read_bytes()) != s]
    pv = t.pack.get("object_verification") or {}
    rows = [
        _row("bytes_hash_to_recorded_identifier", kind == "tag" and bool(want) and git_id("tag", body) == want,
             f"{len(body)} bytes; SHA-1 over `tag <length>NUL<bytes>`"),
        _row("header_is_object_type_tag_tagger", [k for k, _ in h] == ["object", "type", "tag", "tagger"],
             ", ".join(k for k, _ in h) or "no header"),
        _row("names_the_registered_tag", _first(h, "tag") == TAG and rec.get("tag") == TAG,
             str(_first(h, "tag"))),
        _row("is_an_annotated_tag_of_a_commit", _first(h, "type") == "commit" and rec.get("tag_type") == "tag",
             str(_first(h, "type"))),
        _row("unsigned", b"-----BEGIN" not in body, "no signature block in the object"),
        _row("tagger_time_is_the_recorded_one", _epoch_utc(_first(h, "tagger")) == rec.get("tagger_date"),
             f"{_epoch_utc(_first(h, 'tagger'))} in the object (the authors' clock)"),
        _row("object_bundle_holds_the_same_bytes", t.bobjs.get(want) == ("tag", body) and bool(body),
             f"{BUNDLE} against {CLOSURE}"),
        _row("pack_states_the_same_sha256", pv.get("tag_object_sha256") == _sha256(body)
             and pv.get("tag_object_bytes") == len(body), f"{PACK}"),
        _row("every_record_names_this_object", not differ,
             f"{len(named)} files" if not differ else "differ: " + ", ".join(differ)),
        _row("every_closure_object_hashes_to_its_identifier", not wrong and not bad_blobs,
             f"{len(t.objs)} tag, commit and tree objects; {len(emb)} blob files"
             if not wrong and not bad_blobs else "wrong: " + ", ".join((wrong + bad_blobs)[:4])),
    ]
    return _section("tag_object", rows, tag_object=want, bytes=len(body), sha256=_sha256(body),
                    message_sha256=_sha256(body.split(b"\n\n", 1)[-1]))


# ------------------------------------------------------------------ 2. target commit
def target_commit(t: Tree) -> dict:
    rec = t.rec
    _, tbody = t.objs.get(rec.get("tag_object_sha"), ("", b""))
    commit = _first(headers(tbody), "object")
    kind, body = t.objs.get(commit, ("", b""))
    h = headers(body)
    parents = [v for k, v in h if k == "parent"]
    pkind, pbody = t.objs.get(parents[0], ("", b"")) if parents else ("", b"")
    files = tree_files(t.objs, _first(h, "tree") or "")
    listed = next((c for c in (t.closure.get("derived") or {}).get("commits", []) if c.get("sha") == commit), {})
    named = {
        RECORD: rec.get("commit_sha"), PACKAGE: (t.pkg.get("recorded") or {}).get("commit"),
        PACK: (t.pack.get("object_verification") or {}).get("commit"),
        PROOF: (t.proof.get("record") or {}).get("recorded_commit_sha"),
        AUDIT: (_tag_row(t.audit).get("recorded_provenance") or {}).get("recorded_commit_sha"),
    }
    differ = sorted(rel for rel, v in named.items() if v != commit)
    rows = [
        _row("tag_names_the_recorded_commit", bool(commit) and commit == rec.get("commit_sha"), str(commit)),
        _row("bytes_hash_to_its_identifier", kind == "commit" and git_id("commit", body) == commit,
             f"{len(body)} bytes"),
        _row("tree_is_the_recorded_tree", _first(h, "tree") == rec.get("tree_sha") and bool(rec.get("tree_sha")),
             str(_first(h, "tree"))),
        _row("one_parent_the_recorded_one", parents == [rec.get("parent_sha")], ", ".join(parents) or "none"),
        _row("parent_is_a_root_commit", pkind == "commit" and git_id("commit", pbody) == parents[0]
             and not [1 for k, _ in headers(pbody) if k == "parent"] if parents else False,
             "the tagged history is two commits and reaches nothing else"),
        _row("unsigned", "gpgsig" not in [k for k, _ in h] and b"-----BEGIN" not in body,
             "no signature header in the commit"),
        _row("committer_time_is_the_recorded_one", _epoch_utc(_first(h, "committer")) == rec.get("commit_date"),
             f"{_epoch_utc(_first(h, 'committer'))} in the object (the authors' clock)"),
        _row("tree_walks_to_the_listed_files", files is not None and len(files) == listed.get("files"),
             f"{len(files) if files is not None else 'no'} files under the tree"),
        _row("object_bundle_holds_the_same_bytes", t.bobjs.get(commit) == ("commit", body) and bool(body),
             f"{BUNDLE} against {CLOSURE}"),
        _row("every_record_names_this_commit", not differ,
             f"{len(named)} files" if not differ else "differ: " + ", ".join(differ)),
    ]
    return _section("target_commit", rows, commit=commit, bytes=len(body), sha256=_sha256(body),
                    tree=_first(h, "tree"), parents=parents)


# -------------------------------------------------------------------- 3. frozen text
def frozen_text(t: Tree) -> dict:
    rec = t.rec
    files = tree_files(t.objs, rec.get("tree_sha") or "") or {}
    reg, con = rec.get("registration_file") or "", rec.get("contrasts_file") or ""
    f = t.root / reg
    data = f.read_bytes() if reg and f.is_file() else None
    frozen = sorted(p for p in files if FROZEN.fullmatch(p))
    changed = [p for p in frozen
               if not (t.root / p).is_file() or git_id("blob", (t.root / p).read_bytes()) != files[p]]
    cf = t.root / con
    designs = rec.get("design_sha256") or {}
    dbad = sorted(n for n in designs for p in [f"results/v22/design/{n}"]
                  if not (t.root / p).is_file() or p not in files
                  or git_id("blob", (t.root / p).read_bytes()) != files[p])
    rows = [
        _row("registration_is_in_the_tagged_tree", bool(reg) and files.get(reg) == rec.get("registration_blob_sha")
             and bool(files.get(reg)), f"{reg} at {files.get(reg)}"),
        _row("registration_in_this_tree_is_that_blob", data is not None and git_id("blob", data) == files.get(reg),
             "git blob identifier of the file in the tree" if data is not None else f"{reg}: missing"),
        _row("registration_sha256_is_the_recorded_one", data is not None
             and _sha256(data) == rec.get("registration_sha256"), "SHA-256 of the same bytes"),
        _row("contrasts_file_is_the_tagged_blob", bool(con) and cf.is_file()
             and git_id("blob", cf.read_bytes()) == files.get(con) == rec.get("contrasts_blob_sha"), con),
        _row("recorded_designs_are_the_tagged_blobs", bool(designs) and not dbad,
             f"{len(designs)} design files" if not dbad else "differ: " + ", ".join(dbad)),
        _row("frozen_files_of_the_tagged_tree_unchanged", bool(frozen) and not changed,
             f"{len(frozen)} frozen files of the tagged tree are byte-identical in this tree"
             if not changed else "changed or missing: " + ", ".join(changed[:6])),
    ]
    return _section("frozen_text", rows, registration_file=reg, registration_blob=files.get(reg),
                    registration_sha256=_sha256(data) if data is not None else None,
                    frozen_files_compared=len(frozen),
                    frozen_pattern=FROZEN.pattern)


# ---------------------------------------------------------------- 4. migration state
def remote_state(tags: dict | None, rec: dict) -> str | None:
    if not isinstance(tags, dict):
        return None
    obj, peeled = tags.get(REF), tags.get(REF + "^{}")
    if obj is None:
        return "not_pushed"
    if obj == rec.get("tag_object_sha") and peeled in (rec.get("commit_sha"), None):
        return "pushed_recorded_object"
    return "another_object_under_the_name"


def _listing(o) -> dict | None:
    tags = (o.get("remote_refs") or {}).get("tags") if isinstance(o, dict) and isinstance(
        o.get("remote_refs"), dict) else None
    return tags if isinstance(tags, dict) else None


def readings(t: Tree) -> list[dict]:
    """Every committed reading of the remote, oldest first."""
    out = []
    for rel, o in ((PREFLIGHT, t.pre), (POSTFLIGHT, t.post), (OBSERVATION, t.obs)):
        if isinstance(o, dict):
            tags = _listing(o)
            out.append({"file": rel, "observed_at_utc": o.get("observed_at_utc"), "remote": o.get("remote"),
                        "state": o.get("remote_tag_state"), "state_from_listed_tags": remote_state(tags, t.rec),
                        "lists_tags": tags is not None})
    return sorted(out, key=lambda r: (str(r["observed_at_utc"]), r["file"]))


def earlier_tags(t: Tree) -> tuple[list[str], list[str]]:
    """(moved, unseen), D190. `moved`: a tag the audit saw on the remote that a committed
    reading lists at another identifier, as another kind of ref, or not at all. A lightweight
    tag is its commit and has no peeled line; a tag object put under the name later peels to
    the same commit and is still another ref. `unseen`: a name of the registration family
    (`prereg-*`) in a reading that the audit has no row for. The registered name itself is
    judged by the readings' own state and is left out of `moved`."""
    moved, unseen = [], []
    rows = {a.get("tag"): a for a in t.audit.get("tags", []) if isinstance(a, dict)}
    for rel, o in ((PREFLIGHT, t.pre), (POSTFLIGHT, t.post), (OBSERVATION, t.obs)):
        tags = _listing(o)
        if tags is None:
            continue
        for name, a in rows.items():
            if name == TAG or a.get("present_on_remote") is not True:
                continue
            ref = f"refs/tags/{name}"
            got, peeled = tags.get(ref), tags.get(ref + "^{}")
            if a.get("tag_kind") == "lightweight":
                same = got == a.get("commit_sha") and peeled is None
            else:
                same = got is not None and (peeled or got) == a.get("commit_sha")
            if not same:
                now = "absent" if got is None else got + (f" peeled to {peeled}" if peeled else "")
                moved.append(f"{rel}: {ref} is {now}; the audit saw {a.get('tag_kind')} {a.get('commit_sha')}")
        for ref in sorted(tags):
            m = REGISTRATION_NAME.fullmatch(ref)
            if m and m.group(1) not in rows:
                unseen.append(f"{rel}: {ref}")
    return moved, unseen


def _pairs(text: str) -> tuple[list[str], list[str]]:
    """(keys of the top object in file order, keys that appear twice in one object)."""
    twice, top = [], []

    def hook(pairs):
        keys = [k for k, _ in pairs]
        twice.extend(sorted({k for k in keys if keys.count(k) > 1}))
        top[:] = keys
        return dict(pairs)
    try:
        json.loads(text, object_pairs_hook=hook)
    except ValueError:
        return [], []
    return top, twice


def decision_reading(t: Tree) -> dict:
    """The owner decision as this script reads it. The package's own validation is stricter
    (it rebuilds the sentence the owner signs); the pack's state carries its outcome."""
    d = t.decision
    if not (t.root / DECISION).is_file():
        return {"present": False, "kind": "none", "problems": []}
    if not isinstance(d, dict):
        return {"present": True, "kind": "invalid", "problems": ["not a JSON object"]}
    verdict = (t.closure.get("push") or {}).get("verdict")
    dec, bad = d.get("decision"), []
    # D190: `json` keeps the last of two equal keys and says nothing, so a file can show a
    # reader one decision and a program another; and a key the template does not have is
    # something no record reads.
    keys, twice = _pairs((t.root / DECISION).read_text())
    if twice:
        bad.append("a key is there twice: " + ", ".join(twice))
    if sorted(keys) != sorted(DECISION_KEYS):
        odd = sorted(set(keys) ^ set(DECISION_KEYS))
        bad.append("keys are not the template's" + (": " + ", ".join(odd) if odd else ""))
    if d.get("schema") != DECISION_SCHEMA:
        bad.append("schema")
    if dec not in (*PUSH_DECISIONS.values(), "decline_push"):
        bad.append("decision")
    elif dec != "decline_push" and PUSH_DECISIONS.get(verdict) != dec:
        bad.append("decision does not fit the push verdict in force")
    if d.get("tag_object") != t.rec.get("tag_object_sha"):
        bad.append("tag_object")
    if d.get("push_verdict") != verdict:
        bad.append("push_verdict")
    if not isinstance(d.get("decided_by"), str) or not d["decided_by"].strip() or "<" in d["decided_by"]:
        bad.append("decided_by")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("decided_on"))):
        bad.append("decided_on")
    if dec != "decline_push" and not (d.get("no_new_tag_object") is True and d.get("no_date_set_by_hand") is True):
        bad.append("no_new_tag_object / no_date_set_by_hand")
    if isinstance(t.pre, dict) and t.pre.get("go") and d.get("findings_digest") != t.pre.get("findings_digest"):
        bad.append("findings_digest is not the one the preflight saw")
    kind = "invalid" if bad else "decline" if dec == "decline_push" else "push"
    return {"present": True, "kind": kind, "problems": bad}


def migration_state(t: Tree) -> dict:
    rd, dr = readings(t), decision_reading(t)
    arow, srow = _tag_row(t.audit), _tag_row(t.stmt)
    audit_on, stmt_on = arow.get("present_on_remote") is True, srow.get("present_on_remote") is True
    states = [r["state"] for r in rd]
    other = "another_object_under_the_name" in states
    on = audit_on or (isinstance(t.post, dict) and t.post.get("remote_tag_state") == "pushed_recorded_object")
    if other or (on and dr["kind"] != "push") or (stmt_on and not audit_on):
        phase = "inconsistent"
    elif on:
        phase = "on_remote"
    else:
        phase = {"none": "no_decision", "invalid": "decision_invalid", "decline": "declined",
                 "push": "decided"}[dr["kind"]]
    m = t.pack.get("migration") or {}
    steps = m.get("steps") or []
    writers = [s.get("id") for s in steps if s.get("writes_to_remote")]
    by = {s.get("id"): s.get("by") for s in steps}
    slugs = {r["remote"] for r in rd} | {t.audit.get("remote"), t.stmt.get("audit_remote")}
    mism = [r["file"] for r in rd if r["state_from_listed_tags"] not in (None, r["state"])]
    moved, unseen = earlier_tags(t)
    rows = [
        _row("pack_state_is_a_known_state", m.get("state") in PHASE_OF and m.get("states") == list(PHASE_OF),
             str(m.get("state"))),
        _row("pack_state_agrees_with_this_reading", PHASE_OF.get(m.get("state")) == phase,
             f"pack `{m.get('state')}`; read here as `{phase}`"),
        _row("records_are_consistent", phase != "inconsistent",
             "no record has the tag on the remote without a decision to push, and none saw another object"),
        _row("audit_and_statement_agree", audit_on == stmt_on and t.stmt.get("source_sha256")
             == _file_sha256(t.root, AUDIT), f"present_on_remote: audit {audit_on}, statement {stmt_on}; "
             "the statement is built from the committed audit"),
        _row("each_reading_states_what_its_tags_give", not mism,
             f"{len(rd)} readings" if not mism else "differ: " + ", ".join(mism)),
        _row("all_readings_are_of_one_remote", len(slugs) == 1 and None not in slugs,
             ", ".join(sorted(str(s) for s in slugs))),
        _row("earlier_tags_are_where_the_audit_saw_them", not moved,
             "; ".join(moved[:2]) or "every reading lists each tag the audit saw on the remote at the "
             "same identifier and as the same kind of ref"),
        _row("no_registration_name_the_audit_has_not_seen", not unseen,
             "; ".join(unseen[:3]) or "no `prereg-*` name in a reading without a row in the audit"),
        _row("one_step_writes_to_the_remote_and_it_is_the_owners", writers == ["tag_on_remote"]
             and by.get("tag_on_remote") == "owner" and by.get("owner_decision_on_file") == "owner",
             ", ".join(str(w) for w in writers) or "none"),
        _row("pack_next_step_fits_the_phase", {
            "no_decision": m.get("next") == "owner_decision_on_file",
            "decision_invalid": m.get("next") == "owner_decision_on_file",
            "inconsistent": m.get("next") is None}.get(phase, True), f"next: {m.get('next')}"),
    ]
    return _section("migration_state", rows, phase=phase, pack_state=m.get("state"), pack_next=m.get("next"),
                    owner_decision=dr, remote_readings=rd,
                    tag_audit_status=arow.get("status"))


# -------------------------------------------------------------------- shared lints
def public_url(t: Tree) -> str | None:
    slug = t.audit.get("remote") or ""
    return f"https://{slug}.git" if re.fullmatch(r"github\.com/[\w.-]+/[\w.-]+", slug) else None


def _split(line: str) -> tuple[list[str], list[str]] | None:
    """A printed command line as (variables set in front, words), comment removed."""
    try:
        words = shlex.split(line, comments=True)
    except ValueError:
        return None
    env = []
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
        env.append(words.pop(0))
    return env, words


def _forbidden(words: list[str]) -> list[str]:
    return sorted({w for w in words if w in FORBIDDEN or w.split("=", 1)[0] in FORBIDDEN} |
                  {w for w in words if w.startswith("+") and "refs/" in w})


def _sends(words: list[str]) -> bool:
    return words[:1] == ["git"] and "push" in words


# ----------------------------------------------------------------------- 5. rollback
def rollback(t: Tree) -> dict:
    rb = t.pack.get("rollback") or []
    url, want = public_url(t), t.rec.get("tag_object_sha")
    staged = (t.pack.get("push") or {}).get("staged_repository")
    delete = ["git", "-C", str(staged), "push", "--porcelain", "--no-follow-tags", str(url), f":{REF}"]
    covered = {s.strip() for r in rb for s in str(r.get("from", "")).split("/")}
    lines = [(str(r.get("from")), ln) for r in rb for ln in r.get("undo", [])]
    parsed = [(frm, ln, _split(ln)) for frm, ln in lines]
    unparsed = [ln for _, ln, p in parsed if p is None]
    cmds = [(frm, env, w) for frm, _, p in parsed if p and p[1] for env, w in [p]]
    bad_words = sorted({x for _, _, w in cmds for x in _forbidden(w)})
    sends = [(frm, env, w) for frm, env, w in cmds if _sends(w)]
    before = [frm for frm, _, _ in sends if PHASE_OF.get(frm.split("/")[0].strip()) != "on_remote"]
    untouched = [str(r.get("from")) for r in rb
                 if PHASE_OF.get(str(r.get("from", "")).split("/")[0].strip()) != "on_remote"
                 and r.get("remote") != "untouched"]
    exact = [(frm, env, w) for frm, env, w in sends if w == delete and env == [f"{ROLLBACK_ENV}={want}"]]
    after = [w for frm, _, w in cmds if frm == "pushed_records_pending"]
    scripts = sorted({w[i + 1] for _, _, w in cmds for i, x in enumerate(w[:-1])
                      if x == "python" and w[i + 1].startswith("scripts/")})
    gone = [s for s in scripts if not (t.root / s).is_file()]
    nots = t.pack.get("rollback_does_not_undo") or []
    rows = [
        _row("a_section_for_each_state_that_can_be_left",
             {"not_started", "decided_preflight_pending", "ready_to_push", "pushed_records_pending",
              "pushed_records_migrated"} <= covered, ", ".join(sorted(covered))),
        _row("every_line_reads_as_a_command_or_a_comment", not unparsed, f"{len(lines)} lines"),
        _row("no_forbidden_word", not bad_words, "none of: " + " ".join(FORBIDDEN)
             if not bad_words else "found: " + ", ".join(bad_words)),
        _row("nothing_is_sent_before_a_push", not before and not untouched,
             "the sections for states before the push leave the remote untouched"),
        _row("exactly_one_line_writes_to_the_remote", len(sends) == 1 and len(exact) == 1,
             f"{len(sends)} line(s) with a git push"),
        _row("that_line_deletes_the_registered_name_only", len(exact) == 1 and bool(url),
             f"`:{REF}` to the audited remote, with {ROLLBACK_ENV} holding the recorded tag object"),
        _row("the_deletion_is_followed_by_a_reading_of_the_remote",
             any("verify-rollback" in w for w in after) and any("postflight" in w for w in after),
             "verify-rollback and postflight"),
        _row("history_is_reverted_not_rewritten",
             any(w[:2] == ["git", "revert"] for frm, _, w in cmds if frm == "pushed_records_migrated"),
             "the section after the records were migrated uses git revert"),
        _row("every_script_named_is_in_the_tree", bool(scripts) and not gone, ", ".join(scripts)),
        _row("states_what_a_rollback_does_not_undo", len(nots) >= 3 and any("clone" in n for n in nots),
             f"{len(nots)} sentences"),
    ]
    return _section("rollback", rows, deletion_command=shlex.join([f"{ROLLBACK_ENV}={want}", *delete]),
                    states_without_a_section=sorted(set(PHASE_OF) - covered))


# ------------------------------------------------------------------- 6. push command
def push_command(t: Tree) -> dict:
    p = t.pack.get("push") or {}
    url, rec = public_url(t), t.rec
    staged = str(p.get("staged_repository"))
    want = ["git", "-C", staged, "push", "--porcelain", "--no-follow-tags", str(url), f"{REF}:{REF}"]
    dry = want[:4] + ["--dry-run"] + want[4:]
    got, gdry = _split(str(p.get("command"))), _split(str(p.get("dry_run")))
    words = got[1] if got else []
    verdict = (t.closure.get("push") or {}).get("verdict")
    scan = t.pack.get("tree_scan") or {}
    hits = scan.get("hits") or []
    never = " ".join(t.pack.get("never") or [])
    rows = [
        _row("remote_is_the_audited_public_remote", bool(url) and p.get("public_remote") == url, str(url)),
        _row("command_is_the_one_shape", got is not None and got[0] == [] and words == want,
             shlex.join(want)),
        _row("one_refspec_the_registered_name_on_both_sides", words[-1:] == [f"{REF}:{REF}"]
             and sum(1 for w in words if "refs/" in w) == 1 and p.get("refspec") == f"{REF}:{REF}",
             f"{REF}:{REF}"),
        _row("no_forbidden_word", bool(words) and not _forbidden(words), "none of: " + " ".join(FORBIDDEN)),
        _row("rehearsal_differs_by_dry_run_only", gdry is not None and gdry[0] == [] and gdry[1] == dry,
             "--dry-run"),
        _row("staged_directory_is_not_this_clone", staged.startswith("/") and Path(staged) != t.root
             and t.root not in Path(staged).parents and str(p.get("stage", "")).endswith("--write")
             and f"--into {staged}" in str(p.get("stage")),
             f"{staged}, filled by `stage`"),
        _row("remote_then_lists_the_recorded_object_and_commit", p.get("remote_then_lists")
             == [f"{rec.get('tag_object_sha')}\t{REF}", f"{rec.get('commit_sha')}\t{REF}^{{}}"],
             "what `git ls-remote` must print after a push"),
        _row("push_verdict_is_quoted_from_the_closure", p.get("verdict") == verdict
             and p.get("decision_needed") == PUSH_DECISIONS.get(verdict)
             and p.get("available") is (verdict in PUSH_DECISIONS), str(verdict)),
        _row("pack_found_no_program_that_sends_or_makes_a_tag", scan.get("undeclared") == 0
             and all(h.get("declared") for h in hits) and not [h for h in hits if h.get("kind") == "push"],
             f"{len(hits)} declared site(s), none a push; read: {', '.join(scan.get('roots') or [])}"),
        _row("pack_forbids_force_tag_making_signing_and_dates",
             all(w in never for w in ("--force", "--no-verify", "sign", "date")), "the pack's list of nevers"),
    ]
    return _section("push_command", rows, command=p.get("command"), dry_run=p.get("dry_run"),
                    remote=url, refspec=f"{REF}:{REF}", push_verdict_of_the_closure=verdict)


# ----------------------------------------------------------------------- the verdict
def authorisation(t: Tree, mig: dict) -> list[dict]:
    """What a `push` verdict needs beyond the six sections. Every row is about a record."""
    dr, rd = mig["owner_decision"], mig["remote_readings"]
    verdict = (t.closure.get("push") or {}).get("verdict")
    pre = t.pre if isinstance(t.pre, dict) else {}
    pre_ok = (pre.get("go") is True and all(r.get("ok") is True for r in pre.get("checks", []))
              and bool(pre.get("checks")) and pre.get("recorded_tag_object") == t.rec.get("tag_object_sha")
              and pre.get("push_verdict") == verdict)
    last = rd[-1] if rd else {}
    decided = (t.decision or {}).get("decided_on") if isinstance(t.decision, dict) else None
    unread = [rel for rel, o in ((PREFLIGHT, t.pre), (POSTFLIGHT, t.post), (OBSERVATION, t.obs))
              if _listing(o) is None]
    return [
        _row("push_verdict_allows_a_push", verdict in PUSH_DECISIONS, str(verdict)),
        _row("owner_decision_to_push_on_file", dr["kind"] == "push",
             {"none": f"{DECISION} is not in the tree", "invalid": "a decision file is present and not valid: "
              + ", ".join(dr["problems"]), "decline": "the owner declined", "push": "a decision to push"}[dr["kind"]]),
        _row("pack_state_is_ready_to_push", mig["pack_state"] == "ready_to_push", str(mig["pack_state"])),
        _row("preflight_says_go", pre_ok, f"go={str(pre.get('go')).lower()} observed {pre.get('observed_at_utc')}"
             if pre else "no preflight in the tree"),
        _row("preflight_is_not_older_than_the_decision", pre_ok and bool(decided)
             and str(pre.get("observed_at_utc"))[:10] >= str(decided),
             f"preflight {str(pre.get('observed_at_utc'))[:10]}, decision {decided}"),
        _row("last_reading_of_the_remote_has_no_such_tag", last.get("state") == "not_pushed"
             and all(r["state"] == "not_pushed" for r in rd),
             f"{last.get('state')} observed {last.get('observed_at_utc')} ({last.get('file')})"
             if last else "no reading in the tree"),
        _row("every_reading_is_there_and_lists_the_tags_it_read", not unread,
             "no tag listing in: " + ", ".join(unread) if unread else
             "the preflight, the postflight and the last observation each list the tags they read"),
    ]


def build(root: Path = ROOT) -> dict:
    t = Tree(root)
    inputs = {rel: _file_sha256(root, rel) for rel in INPUTS}
    head = {"schema": SCHEMA,
            "what": ("A push / no-push certificate for the recorded prereg-v3 tag object. Generated by "
                     "scripts/prereg_v3_execution_certificate.py build --write from the files named in "
                     "`inputs`; not edited by hand. Recomputed with the standard library and without the "
                     "scripts that wrote those files. `push` means a push by the owner is permitted by the "
                     "records of the tree; it is not a push and it dates nothing."),
            "tag": TAG, "ref": REF, "inputs": inputs}
    if t.missing:
        body = {**head, "sections": [], "sections_ok": False, "authorisation": [], "verdict": "no_push",
                "verdict_class": "certificate_inputs_missing",
                "blocking": [f"missing:{rel}" for rel in t.missing], "permitted_command": None,
                "not_shown": NOT_SHOWN}
        return {**body, "certificate_sha256": _sha256(_canon(body))}
    secs = [tag_object(t), target_commit(t), frozen_text(t), migration_state(t), rollback(t), push_command(t)]
    mig = secs[3]
    ok = all(s["ok"] for s in secs)
    auth = authorisation(t, mig)
    blocking = [f"{s['id']}.{r['id']}" for s in secs for r in s["checks"] if not r["ok"]]
    blocking += [f"authorisation.{r['id']}" for r in auth if not r["ok"]]
    if not ok:
        cls = "integrity_failed"
    elif mig["phase"] == "on_remote":
        cls = "already_on_remote"
    elif mig["phase"] == "declined":
        cls = "declined_by_owner"
    elif mig["phase"] in ("no_decision", "decision_invalid"):
        cls = "awaiting_owner_decision"
    elif all(r["ok"] for r in auth):
        cls = "push_permitted"
    else:
        cls = "awaiting_preflight"
    push = cls == "push_permitted" and not blocking
    body = {**head,
            "recorded": {"tag_object": secs[0]["tag_object"], "tag_object_sha256": secs[0]["sha256"],
                         "commit": secs[1]["commit"], "tree": secs[1]["tree"],
                         "registration_blob": secs[2]["registration_blob"],
                         "registration_sha256": secs[2]["registration_sha256"]},
            "sections": secs, "sections_ok": ok, "authorisation": auth,
            "verdict": "push" if push else "no_push",
            "verdicts": ["push", "no_push"], "verdict_class": cls,
            "verdict_classes": ["push_permitted", "awaiting_owner_decision", "awaiting_preflight",
                                "declined_by_owner", "already_on_remote", "integrity_failed",
                                "certificate_inputs_missing"],
            "blocking": blocking,
            "permitted_command": secs[5]["command"] if push else None,
            "exit_codes": {"gate": {"0": "push", "2": "no_push", "1": "the certificate is not valid"}},
            "not_shown": NOT_SHOWN}
    return {**body, "certificate_sha256": _sha256(_canon(body))}


# ---------------------------------------------------------------------- the document
def render(c: dict) -> str:
    out = ["# prereg-v3: the push / no-push certificate", "",
           (f"<!-- Generated by scripts/prereg_v3_execution_certificate.py build --write from {CERT}. "
           "Do not edit by hand; `check` compares it. -->"), "",
           ("A second reading of the records about the recorded `prereg-v3` tag object, by a script that "
            "imports none of the scripts that wrote them. Every value is read from a generated file. "
            "Nothing was pushed, tagged, signed or dated to produce it. A `push` verdict is a permission "
            "by the records of the tree, for the owner; it is not a push, and a push does not date the "
            "registration."), "",
           "## Verdict", "",
           f"**`{c['verdict']}`** (`{c['verdict_class']}`).", ""]
    if c["blocking"]:
        out += ["What stands between the records and a `push` verdict:", ""]
        out += [f"- `{b}`" for b in c["blocking"]] + [""]
    out += ["Permitted command: " + (f"`{c['permitted_command']}`" if c["permitted_command"] else
                                     "none. The certificate prints the owner's command only with a `push` verdict."),
            "", ("Read by a program: `scripts/prereg_v3_execution_certificate.py gate` exits 0 on `push`, 2 on "
            "`no_push`, 1 when the certificate is not the one the tree gives."), ""]
    if c.get("recorded"):
        r = c["recorded"]
        out += ["## The object", "", "| What | Value |", "|---|---|",
                f"| recorded tag object | `{r['tag_object']}` |",
                f"| SHA-256 of its bytes | `{r['tag_object_sha256']}` |",
                f"| commit it names | `{r['commit']}` |", f"| tree | `{r['tree']}` |",
                f"| registration text in that tree (git blob) | `{r['registration_blob']}` |",
                f"| SHA-256 of the registration text in this tree | `{r['registration_sha256']}` |", ""]
    for s in c["sections"]:
        out += [f"## `{s['id']}`: {'holds' if s['ok'] else 'FAILS'}", "", "| Check | | Detail |", "|---|---|---|"]
        out += [f"| `{r['id']}` | {'ok' if r['ok'] else 'FAIL'} | {r['detail'].replace('|', '/')} |"
                for r in s["checks"]]
        out.append("")
        if s["id"] == "migration_state":
            out += [(f"Phase as read here: `{s['phase']}`. State in the pack: `{s['pack_state']}`; its next "
                    f"step: `{s['pack_next']}`. Owner decision: `{s['owner_decision']['kind']}`."), "",
                    "Readings of the remote in the tree, oldest first:", ""]
            out += [f"- `{r['file']}`: `{r['state']}`, observed {r['observed_at_utc']} on {r['remote']}"
                    for r in s["remote_readings"]] + [""]
        if s["id"] == "rollback":
            out += ["The one line that writes to the remote on the way back, the owner's, run by no script:",
                    "", "```bash", s["deletion_command"], "```", "",
                    "Pack states with no rollback section of their own: "
                    + (", ".join(f"`{x}`" for x in s["states_without_a_section"]) or "none")
                    + ". In none of them has anything gone to the remote.", ""]
        if s["id"] == "push_command":
            out += [("The owner's command as the pack prints it, quoted here for comparison and permitted "
                    "only by a `push` verdict:"), "", "```bash", str(s["command"]), "```", ""]
    if c["authorisation"]:
        out += ["## What a `push` verdict needs beyond the sections", "", "| Condition | | As recorded |",
                "|---|---|---|"]
        out += [f"| `{r['id']}` | {'yes' if r['ok'] else 'no'} | {r['detail'].replace('|', '/')} |"
                for r in c["authorisation"]]
        out.append("")
    out += ["## Not shown", ""] + [f"- {n}." for n in c["not_shown"]] + [""]
    out += ["## Inputs", "", "| File | SHA-256 |", "|---|---|"]
    out += [f"| `{rel}` | {'`' + sha + '`' if sha else 'not in the tree'} |" for rel, sha in c["inputs"].items()]
    out += ["", (f"SHA-256 of the certificate's body (canonical JSON without this field): "
            f"`{c['certificate_sha256']}`"), ""]
    return "\n".join(out)


def generated(root: Path = ROOT) -> dict[str, str]:
    c = build(root)
    return {CERT: json.dumps(c, indent=1) + "\n", DOC: render(c)}


# --------------------------------------------------------------------------- checks
def certificate_problems(c, root: Path = ROOT) -> list[str]:
    """A certificate given as data, against the tree: self-digest, inputs, and equality
    with what `build` gives."""
    if not isinstance(c, dict) or c.get("schema") != SCHEMA:
        return ["not a certificate of this schema"]
    out = []
    body = {k: v for k, v in c.items() if k != "certificate_sha256"}
    if c.get("certificate_sha256") != _sha256(_canon(body)):
        out.append("certificate_sha256 is not the digest of the body: the file was edited")
    for rel, sha in (c.get("inputs") or {}).items():
        if _file_sha256(root, rel) != sha:
            out.append(f"{rel}: not the file the certificate read (stale)")
    if not out and c != build(root):
        out.append("the certificate is not what the tree gives")
    if c.get("verdict") == "push" and (c.get("blocking") or not c.get("permitted_command")
                                       or c.get("verdict_class") != "push_permitted"):
        out.append("a push verdict with a blocking reason, or without the command")
    if c.get("verdict") != "push" and c.get("permitted_command"):
        out.append("a command is printed without a push verdict")
    return out


def _git(cwd: Path, *args: str, data: bytes | None = None) -> tuple[int, str]:
    r = subprocess.run(["git", "-C", str(cwd), *args], input=data, capture_output=True, check=False)
    return r.returncode, r.stdout.decode("utf-8", "replace").strip()


def git_crosscheck(root: Path = ROOT, run=_git) -> dict:
    """git's own hashing of the recorded bytes. Nothing is written to any object store."""
    if shutil.which("git") is None:
        return {"state": "git_unavailable", "disagree": []}
    t = Tree(root)
    rec = t.rec or {}
    want = [(s, *t.objs.get(s, ("", b""))) for s in (rec.get("tag_object_sha"), rec.get("commit_sha"),
                                                     rec.get("parent_sha"))]
    f = root / str(rec.get("registration_file"))
    if f.is_file():
        want.append((rec.get("registration_blob_sha"), "blob", f.read_bytes()))
    bad = []
    for sha, kind, body in want:
        rc, got = run(root, "hash-object", "-t", kind, "--stdin", data=body) if kind else (1, "")
        if rc or got != sha:
            bad.append(f"{kind or 'object'} {sha}: git says {got or 'nothing'}")
    return {"state": "disagrees" if bad else "agrees", "n": len(want), "disagree": bad}


def local_tag(repo: Path, rec: dict, run=_git) -> tuple[str, str]:
    """What a repository holds under the registered name. Reads; writes nothing there."""
    rc, obj = run(repo, "for-each-ref", "--format=%(objectname) %(objecttype) %(*objectname)", REF)
    if rc:
        return "unreadable", f"{repo}: not a git repository git can read"
    if not obj:
        return "absent", f"{repo} has no {REF}"
    name, kind, peeled = (obj.split(" ") + ["", ""])[:3]
    if (name, kind, peeled) != (rec.get("tag_object_sha"), "tag", rec.get("commit_sha")):
        return "another_object", (f"{REF} in {repo} is {kind} {name} (peeled {peeled or 'nothing'}), which is "
                                  "NOT the recorded object")
    rc, blob = run(repo, "rev-parse", f"{name}:{rec.get('registration_file')}")
    if rc or blob != rec.get("registration_blob_sha"):
        return "another_object", f"the registration text under the tag in {repo} is not the recorded blob"
    return "recorded_object", f"{REF} in {repo} is the recorded tag object and peels to the recorded commit"


def problems(root: Path = ROOT, live: bool = True) -> list[str]:
    out = []
    gen = generated(root)
    for rel, body in gen.items():
        f = root / rel
        if not f.is_file():
            out.append(f"{rel}: missing (run build --write)")
        elif f.read_text() != body:
            out.append(f"{rel}: stale (run build --write)")
    c = json.loads(gen[CERT])
    out += [f"{CERT}: {b} does not hold" for b in c["blocking"] if not b.startswith("authorisation.")]
    _o, ob = observation_problems(root)
    out += ob
    if live and shutil.which("git") and (root / ".git").exists():
        x = git_crosscheck(root)
        out += [f"git does not agree: {b}" for b in x["disagree"]]
        state, why = local_tag(root, _json(root, RECORD) or {})
        if state == "another_object":
            out.append(why)
    return out


# ----------------------------------------------------------------------- observation
def remote_slug(url: str) -> str | None:
    m = re.search(r"(github\.com)[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


def observe(root: Path = ROOT, remote: str = "origin", run=_git, now: str | None = None) -> dict | None:
    rec = _json(root, RECORD) or {}
    rc, url = run(root, "remote", "get-url", remote)
    rc2, text = run(root, "ls-remote", "--tags", remote)
    if rc or rc2:
        return None
    tags = dict(sorted((ln.split("\t")[1], ln.split("\t")[0]) for ln in text.splitlines() if "\t" in ln))
    rc3, head = run(root, "rev-parse", "HEAD")
    return {"schema": OBS_SCHEMA, "kind": "certificate_observation", "tag": TAG,
            "observed_at_utc": now or dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "observed_at_utc_note": ("the clock of the machine that ran the reading; an observation, not "
                                     "evidence about the registration"),
            "remote": remote_slug(url), "observed_from_head": head if not rc3 else None,
            "how": "git ls-remote --tags <remote>: a read; nothing was sent",
            "remote_refs": {"n_tags": len([k for k in tags if not k.endswith("^{}")]), "tags": tags},
            "recorded_tag_object": rec.get("tag_object_sha"),
            "remote_tag_state": remote_state(tags, rec),
            "nothing_was_written_to_the_remote": True}


def observation_problems(root: Path = ROOT) -> tuple[dict | None, list[str]]:
    if not (root / OBSERVATION).is_file():
        return None, []
    o, rec = _json(root, OBSERVATION), _json(root, RECORD) or {}
    if not isinstance(o, dict):
        return None, [f"{OBSERVATION}: not a JSON object"]
    bad = []
    if o.get("schema") != OBS_SCHEMA or o.get("tag") != TAG:
        bad.append("schema or tag is not what this script writes")
    if o.get("recorded_tag_object") != rec.get("tag_object_sha"):
        bad.append("names another tag object than the recorded one")
    if remote_state((o.get("remote_refs") or {}).get("tags"), rec) != o.get("remote_tag_state"):
        bad.append("remote_tag_state is not what the listed tags give")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", str(o.get("observed_at_utc"))):
        bad.append("observed_at_utc is not a UTC time")
    if o.get("remote") != (_json(root, AUDIT) or {}).get("remote"):
        bad.append("is a reading of another remote than the audited one")
    if o.get("nothing_was_written_to_the_remote") is not True:
        bad.append("does not carry the statement that nothing was written to the remote")
    return o, [f"{OBSERVATION}: {b}" for b in bad]


# ------------------------------------------------------------------------------ main
def _gate(c: dict, bad: list[str]) -> int:
    for b in bad:
        print(f"prereg-v3 certificate: NOT VALID: {b}", file=sys.stderr)
    if bad:
        return 1
    print(f"prereg-v3 certificate: {c['verdict']} ({c['verdict_class']})")
    for b in c["blocking"]:
        print(f"  blocking: {b}")
    if c["verdict"] == "push":
        print(f"  permitted, for the owner: {c['permitted_command']}")
    return 0 if c["verdict"] == "push" else 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--write", action="store_true")
    sub.add_parser("check")
    sub.add_parser("gate")
    v = sub.add_parser("verify")
    v.add_argument("certificate", type=Path)
    o = sub.add_parser("observe")
    o.add_argument("--remote", default="origin")
    o.add_argument("--write", action="store_true")
    lo = sub.add_parser("verify-local")
    lo.add_argument("--repo", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        gen = generated(ROOT)
        if a.write:
            for rel, body in gen.items():
                (ROOT / rel).write_text(body)
                print(f"wrote {rel}")
        c = json.loads(gen[CERT])
        print(f"prereg-v3 certificate: {c['verdict']} ({c['verdict_class']}); "
              f"{sum(s['ok'] for s in c['sections'])} of {len(c['sections'])} sections hold")
        return 0
    if a.cmd == "check":
        bad = problems(ROOT)
        for x in bad:
            print(f"prereg-v3 certificate: FAIL: {x}", file=sys.stderr)
        if not bad:
            c = _json(ROOT, CERT)
            print(f"prereg-v3 certificate: ok ({c['verdict']}, {c['verdict_class']})")
        return 1 if bad else 0
    if a.cmd == "gate":
        c = _json(ROOT, CERT)
        return _gate(c or {}, certificate_problems(c, ROOT) if c else [f"{CERT}: missing"])
    if a.cmd == "verify":
        try:
            c = json.loads(a.certificate.read_text())
        except (OSError, ValueError) as e:
            return _gate({}, [f"{a.certificate}: {e}"])
        return _gate(c, certificate_problems(c, ROOT))
    if a.cmd == "observe":
        obs = observe(ROOT, a.remote)
        if obs is None:
            print("prereg-v3 certificate: the remote could not be read", file=sys.stderr)
            return 1
        if a.write:
            (ROOT / OBSERVATION).write_text(json.dumps(obs, indent=1) + "\n")
            print(f"wrote {OBSERVATION}")
        print(f"{obs['remote']}: {obs['remote_tag_state']} at {obs['observed_at_utc']} "
              f"({obs['remote_refs']['n_tags']} tags)")
        return 0
    state, why = local_tag(a.repo, _json(ROOT, RECORD) or {})
    print(why)
    return {"recorded_object": 0, "absent": 2}.get(state, 1)


if __name__ == "__main__":
    sys.exit(main())
