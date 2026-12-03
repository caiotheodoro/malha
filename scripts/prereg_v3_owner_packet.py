"""The owner's execution packet for the unpushed `prereg-v3` tag. It pushes nothing.

The owner's package (D117), the execution pack (D139) and the push / no-push certificate
(D153) are three records about one object. This script reads the three together and adds
what none of them holds:

  verification  each record's own check, and whether the three name one object, one commit,
                one command, one push verdict and one state
  matrix        the decision matrix, run: every combination of owner decision, preflight
                and reading of the remote is written into a scratch copy of the records,
                the three records are rebuilt there by their own scripts, and what each
                says is recorded beside what a rule written down here expects
  controls      negative controls: a tag that moved, a tag of another object under the
                registered name, a record that no longer agrees with the others. Each is
                applied to a scratch copy in which a push is otherwise permitted
  steps         what the owner does, in order, with the command, the exit code to expect
                and when to stop

and one exit code: `gate` exits 0 when a push by the owner is permitted by the records, 2
when it is not, 1 when a record is not valid or a registration tag is not where the audit
saw it.

The scratch copies are plain directories with no git in them. The owner decisions, the
`go` and the readings of the remote used there are fixtures written by this script and say
so; none is in the tree. No command here sends a ref, makes, moves or deletes a tag in any
repository, signs anything or sets a date.

    uv run python scripts/prereg_v3_owner_packet.py build --write
    uv run python scripts/prereg_v3_owner_packet.py check
    uv run python scripts/prereg_v3_owner_packet.py gate
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import datetime as dt
import hashlib
import importlib.util
import itertools
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKET = "results/provenance/prereg_v3_owner_execution_packet.json"
DOC = "docs/PREREG_V3_OWNER_EXECUTION_PACKET.md"
SCHEMA = "malha-prereg-v3-owner-execution-packet/1"
RUNBOOK = "docs/PREREG_V3_TAG_RUNBOOK.md"
FIXTURE_BY = ("CONTROL FIXTURE (not a person; written by scripts/prereg_v3_owner_packet.py into a "
              "scratch directory)")


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


E = _load("prereg_v3_execution_pack")
C = _load("prereg_v3_execution_certificate")
O, K, P = E.O, E.K, E.P
TAG, REF = O.TAG, O.REF

DECISIONS = ("none", "push", "decline", "template_not_completed", "names_another_object")
PREFLIGHTS = ("no_go", "go", "go_older_than_the_decision")
REMOTES = ("no_such_tag", "recorded_object", "another_object", "earlier_tag_moved")
AXES = {
    "owner_decision": {
        "none": f"`{O.DECISION}` is not there",
        "push": "the template for the push verdict in force, completed (by the fixture)",
        "decline": "the `decline_push` template, completed (by the fixture)",
        "template_not_completed": "the push template as printed: no name, no date",
        "names_another_object": "a completed push decision whose `tag_object` is another identifier",
    },
    "preflight": {
        "no_go": "the committed preflight: it has no owner decision to read and says no",
        "go": "every row of the preflight set to hold and `go` set (a fixture: a real go needs "
              "the owner's decision and a reading of the remote)",
        "go_older_than_the_decision": "the same go, with the decision dated the day after it",
    },
    "remote_reading": {
        "no_such_tag": "the tags of the last committed reading: no tag of the registered name",
        "recorded_object": "the registered name at the recorded tag object, peeled to the "
                           "recorded commit",
        "another_object": "the registered name at an identifier that is not the recorded one",
        "earlier_tag_moved": "no tag of the registered name, and `prereg-v2` at an identifier "
                             "the audit did not see",
    },
}
# Files a scenario may change; each is put back before the next one.
MUTABLE = (O.DECISION, O.PREFLIGHT, O.POSTFLIGHT, C.OBSERVATION, O.PACKAGE, O.DOC, E.PACK, E.DOC,
           C.CERT, C.DOC, C.RECORD, C.CLOSURE, C.BUNDLE, C.AUDIT, C.STATEMENT,
           "PRE-REGISTRATION-V3.md")
MANIFEST = (C.RECORD, C.CLOSURE, C.BUNDLE, C.PROOF, C.AUDIT, O.PACKAGE, O.DOC, E.PACK, E.DOC, C.CERT,
            C.DOC, O.PREFLIGHT, O.POSTFLIGHT, C.OBSERVATION, O.DECISION, RUNBOOK,
            "PRE-REGISTRATION-V3.md")
NOT_SHOWN = [
    "that the owner has decided anything: no decision file is in the tree and none was written",
    ("who writes a decision file: the fixture decisions of the matrix are told apart from an "
     "owner's by their `decided_by` text only, and a program cannot tell who wrote a file"),
    ("the state of the remote now: every reading in the matrix and the controls is a fixture, "
     "and the packet reads the committed observations; `stage` reads the remote again"),
    ("that git refuses anything: no scenario runs git against a repository that holds a tag; "
     "the guard is called as a function with the line a pre-push hook would be given"),
    ("when the registration was written or tagged: the packet is about whether the recorded "
     "object may go to the remote, and a push does not date the registration"),
    "that a push happened, or that it should",
]
# What the owner does at each step of the pack's migration, beyond the pack's own `how`.
STEP_NOTES = {
    "owner_decision_on_file": {
        "before": ["prereg-v3-owner-check", "prereg-v3-execution-check", "prereg-v3-certificate-check",
                   "prereg-v3-packet-check", "prereg-v3-verify-object"],
        "after": ["prereg-v3-owner-package", "prereg-v3-execution-pack", "prereg-v3-certificate",
                  "prereg-v3-packet"],
        "stop_if": "a check before the decision does not exit 0; the decision is then about "
                   "records that do not agree"},
    "preflight_go": {
        "before": [], "after": ["prereg-v3-observe", "prereg-v3-execution-pack", "prereg-v3-certificate",
                                "prereg-v3-packet", "prereg-v3-packet-gate"],
        "stop_if": "`stage` exits 2, or `prereg-v3-packet-gate` does not exit 0 after the records "
                   "are rebuilt"},
    "tag_on_remote": {
        "before": ["prereg-v3-packet-gate"], "after": [],
        "stop_if": "the gate did not exit 0 on the commit the staged directory was filled from, "
                   "the dry run prints anything but one new tag, or the guard refuses"},
    "postflight_recorded": {
        "before": [], "after": [],
        "stop_if": "the postflight has a failed row: use the rollback section of the pack for "
                   "the state `pushed_records_pending`"},
    "tag_audit_rewritten": {"before": [], "after": [], "stop_if": "the audit does not list the "
                            "recorded object under the registered name"},
    "tag_statement_rebuilt": {"before": [], "after": [], "stop_if": "`make provenance-gate` fails"},
    "owner_package_rebuilt": {
        "before": [], "after": ["prereg-v3-certificate", "prereg-v3-packet", "prereg-v3-packet-check"],
        "stop_if": "the certificate class is not `already_on_remote` after the rebuild"},
    "decision_entry_written": {"before": [], "after": ["provenance-gate"],
                               "stop_if": "the entry does not quote the SHA-256 of the decision file"},
}


# ------------------------------------------------------------------------- helpers
def _json(root: Path, rel: str):
    return C._json(root, rel)


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _write(root: Path, rel: str, doc) -> None:
    (root / rel).write_text(json.dumps(doc, indent=1) + "\n")


def _made_up(label: str) -> str:
    """An identifier that names no object: the SHA-1 of a label, so that it is the same in
    every run and cannot be mistaken for a typed one."""
    return hashlib.sha1(f"prereg-v3 owner packet control: {label}".encode()).hexdigest()


@contextlib.contextmanager
def _scan_once():
    """The pack's scan of the tree for programs that push or tag reads Makefile, scripts,
    .github and src. No scenario changes a file under them, so it is run once per root."""
    real, memo = E.scan_tree, {}

    def scan(root: Path = ROOT):
        if str(root) not in memo:
            memo[str(root)] = real(root)
        return memo[str(root)]
    E.scan_tree = scan
    try:
        yield
    finally:
        E.scan_tree = real


# --------------------------------------------------------------------- the scratch copy
def scratch_files(root: Path) -> list[str]:
    """What the three scripts read, as paths relative to the tree."""
    t = C.Tree(root)
    tagged = C.tree_files(t.objs, t.rec["tree_sha"]) or {}
    rels = {r for r in (*C.INPUTS, C.STATEMENT, C.CERT, C.DOC, O.PACKAGE, O.DOC, E.PACK, E.DOC,
                        E.DECISIONS_LOG, "Makefile", *O.evidence_files(t.closure))}
    rels |= {p for p in tagged if C.FROZEN.fullmatch(p) or p.startswith("results/v22/")}
    for top in ("scripts", ".github", "src", str(t.closure.get("blob_dir"))):
        rels |= {str(f.relative_to(root)) for f in (root / top).rglob("*")
                 if f.is_file() and "__pycache__" not in f.parts}
    return sorted(r for r in rels if (root / r).is_file())


class Scratch:
    """A copy of what the records are built from, with no git in it."""

    def __init__(self, source: Path, into: Path):
        self.root = into
        for rel in scratch_files(source):
            (into / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, into / rel)
        self.saved = {rel: (into / rel).read_bytes() for rel in MUTABLE if (into / rel).is_file()}
        self.rec = _json(into, C.RECORD)
        self.closure = _json(into, C.CLOSURE)
        self.tags = dict((_json(into, C.OBSERVATION) or {}).get("remote_refs", {}).get("tags") or {})
        self.audit = _json(into, C.AUDIT) or {}

    def reset(self) -> None:
        for rel in MUTABLE:
            f = self.root / rel
            if rel in self.saved:
                f.write_bytes(self.saved[rel])
            elif f.exists():
                f.unlink()

    def edit(self, rel: str, fn) -> None:
        d = _json(self.root, rel)
        fn(d)
        _write(self.root, rel, d)

    # ---- fixtures
    def decide(self, kind: str, decided_on: str | None = None) -> None:
        if kind == "none":
            return
        v = self.closure["push"]["verdict"]
        d = O.decision_template(self.closure, "decline_push" if kind == "decline"
                                else O.PUSH_DECISIONS.get(v, "push_with_waiver"))
        d["what"] = "CONTROL FIXTURE. Not an owner decision. " + d["what"]
        if kind != "template_not_completed":
            pre = _json(self.root, O.PREFLIGHT) or {}
            d.update(decided_by=FIXTURE_BY, decided_on=decided_on or str(pre.get("observed_at_utc"))[:10])
        if kind == "names_another_object":
            d["tag_object"] = _made_up("a decision about another object")
        _write(self.root, O.DECISION, d)

    def preflight(self, kind: str) -> None:
        if kind == "no_go":
            return

        def go(d):
            for r in d["checks"]:
                if r["ok"] is not True:
                    r.update(ok=True, detail="CONTROL FIXTURE: set to hold by the owner packet")
            d.update(go=True, push_command=f"git -C <the rebuilt repository> push <public remote> {REF}:{REF}")
        self.edit(O.PREFLIGHT, go)

    def listing(self, kind: str) -> dict[str, str]:
        tags = dict(self.tags)
        if kind == "recorded_object":
            tags.update({REF: self.rec["tag_object_sha"], REF + "^{}": self.rec["commit_sha"]})
        elif kind == "another_object":
            tags.update({REF: _made_up("another object under the registered name"),
                         REF + "^{}": self.rec["commit_sha"]})
        elif kind == "earlier_tag_moved":
            tags["refs/tags/prereg-v2"] = _made_up("prereg-v2 moved")
        return tags

    def read_remote(self, tags: dict[str, str], files: tuple[str, ...] = (O.POSTFLIGHT, C.OBSERVATION)) -> None:
        """Write a listing of the remote's tags into the committed readings, each with the
        rows its own script computes from that listing."""
        if O.POSTFLIGHT in files:
            got = O.postflight(self.root, refs=dict(tags), fetch=False)
            self.edit(O.POSTFLIGHT, lambda d: (d.update({k: got[k] for k in (
                "remote_tag_state", "checks", "ok", "follow_up")}), d["remote_refs"].update(
                    n=len(tags), sha256=_sha256(_canon(tags)), tags=dict(sorted(tags.items())))))
        if C.OBSERVATION in files:
            old = _json(self.root, C.OBSERVATION)
            text = "\n".join(f"{v}\t{k}" for k, v in sorted(tags.items()))
            answers = {"remote": (0, f"https://{old['remote']}.git"), "ls-remote": (0, text),
                       "rev-parse": (0, old["observed_from_head"])}
            _write(self.root, C.OBSERVATION, C.observe(
                self.root, run=lambda cwd, *a, data=None: answers.get(a[0], (1, "")),
                now=old["observed_at_utc"]))
        if O.PREFLIGHT in files:
            self.edit(O.PREFLIGHT, lambda d: (d["remote_refs"].update(tags=dict(sorted(tags.items()))),
                                              d.update(remote_tag_state=O.tag_state(tags, self.rec)[0])))

    def rebuild(self) -> None:
        """The three records, rebuilt by their own scripts, in the order the owner would."""
        for mod in (O, E, C):
            for rel, body in mod.generated(self.root).items():
                (self.root / rel).write_text(body)

    def scenario(self, decision: str, preflight: str, remote: str) -> None:
        self.reset()
        self.preflight(preflight)
        when = None
        if preflight == "go_older_than_the_decision":
            day = dt.date.fromisoformat(str(_json(self.root, O.PREFLIGHT)["observed_at_utc"])[:10])
            when = (day + dt.timedelta(days=1)).isoformat()
        self.decide(decision, when)
        self.read_remote(self.listing(remote))
        self.rebuild()


# ----------------------------------------------------------------- reading a tree
def moved_tags(root: Path) -> list[str]:
    """Tags the audit saw on the remote that a committed reading lists elsewhere or not at
    all. The registered name itself is the certificate's to judge."""
    audit = _json(root, C.AUDIT) or {}
    out = []
    for rel in (O.PREFLIGHT, O.POSTFLIGHT, C.OBSERVATION):
        tags = ((_json(root, rel) or {}).get("remote_refs") or {}).get("tags")
        if not isinstance(tags, dict):
            continue
        for t in audit.get("tags", []):
            if t.get("tag") == TAG or not t.get("present_on_remote"):
                continue
            name = f"refs/tags/{t['tag']}"
            now = tags.get(name + "^{}") or tags.get(name)
            if now != t.get("commit_sha"):
                out.append(f"{rel}: {name} is {now or 'absent'}; the audit saw {t.get('commit_sha')}")
    return out


def guard_line(root: Path, offered: str | None = None) -> str:
    """The line a pre-push hook is given for the owner's command, with what the last
    committed reading says the remote holds under the name."""
    t = C.Tree(root)
    rd = C.readings(t)
    last = _json(root, rd[-1]["file"]) if rd else {}
    there = ((last or {}).get("remote_refs") or {}).get("tags", {}).get(REF) or E.ZERO
    return f"{REF} {offered or (t.rec or {}).get('tag_object_sha')} {REF} {there}"


def evaluate(root: Path, live: bool = False, offered: str | None = None) -> dict:
    """What the three records and the guard say about one tree, and the packet's verdict."""
    def tidy(xs):
        return [str(x).replace(str(root), "<tree>") for x in xs]
    with _scan_once():
        pkg_bad = tidy(O.problems(root))
        pack_bad = tidy(E.problems(root))
    cert_bad = tidy(C.problems(root, live=live))
    cert = _json(root, C.CERT) or {}
    cert_bad += [f"{C.CERT}: {b}" for b in C.certificate_problems(cert, root)
                 if not any(b in x for x in cert_bad)]
    pkg, pack = _json(root, O.PACKAGE) or {}, _json(root, E.PACK) or {}
    post = _json(root, O.POSTFLIGHT)
    extra = [f"a registration tag is not where the audit saw it: {m}" for m in moved_tags(root)]
    if isinstance(post, dict) and post.get("ok") is False:
        extra.append(f"{O.POSTFLIGHT}: a row of the postflight failed")
    guard = tidy(E.guard_problems([guard_line(root, offered)], root, env={}))
    try:
        status = O.status(pkg, _json(root, O.PREFLIGHT), post)[0]
    except (KeyError, TypeError):
        status = None
    stopped = [n for n, bad in (("package", pkg_bad), ("pack", pack_bad), ("certificate", cert_bad),
                                ("packet", extra)) if bad]
    if stopped:
        only_moved = stopped == ["packet"] and any("registration tag" in x for x in extra)
        verdict, cls, code = "stop", "registration_tag_moved" if only_moved else "records_not_valid", 1
    elif cert.get("verdict") == "push":
        verdict, cls, code = "push", "push_permitted", 0
    else:
        verdict, cls, code = "no_push", str(cert.get("verdict_class")), 2
    return {"package_status": status, "pack_state": (pack.get("migration") or {}).get("state"),
            "pack_next": (pack.get("migration") or {}).get("next"),
            "certificate_verdict": cert.get("verdict"), "certificate_class": cert.get("verdict_class"),
            "certificate_blocking": cert.get("blocking") or [],
            "certificate_prints_the_command": cert.get("permitted_command") is not None,
            "guard_lets_the_push_through": not guard,
            "stopped_by": stopped, "verdict": verdict, "class": cls, "exit": code,
            "problems": {"package": pkg_bad, "pack": pack_bad, "certificate": cert_bad, "packet": extra,
                         "guard": guard}}


# ----------------------------------------------------------------------- the rule
def expected(decision: str, preflight: str, remote: str) -> dict:
    """The rule, written without reading any record: what one combination must give."""
    pushing = decision == "push"
    go = preflight != "no_go"
    if remote == "another_object":
        cls, code = "integrity_failed", 1
    elif remote == "recorded_object":
        cls, code = ("already_on_remote", 2) if pushing else ("integrity_failed", 1)
    else:
        if decision == "decline":
            cls = "declined_by_owner"
        elif not pushing:
            cls = "awaiting_owner_decision"
        else:
            cls = "push_permitted" if preflight == "go" else "awaiting_preflight"
        # a go with no decision to push behind it is a record that contradicts itself
        # and so is a decision file that is not valid
        invalid = decision in ("template_not_completed", "names_another_object")
        code = 0 if cls == "push_permitted" else 1 if invalid or (go and not pushing) else 2
        if remote == "earlier_tag_moved":
            code = 1
    return {"certificate_class": cls, "exit": code,
            "guard_lets_the_push_through": pushing and remote in ("no_such_tag", "earlier_tag_moved")}


def run_matrix(s: Scratch) -> dict:
    cells = []
    for d, p, r in itertools.product(DECISIONS, PREFLIGHTS, REMOTES):
        s.scenario(d, p, r)
        got, want = evaluate(s.root), expected(d, p, r)
        differs = sorted(k for k, v in want.items() if got[k] != v)
        cells.append({"owner_decision": d, "preflight": p, "remote_reading": r,
                      **{k: v for k, v in got.items() if k != "problems"},
                      "expected": want, "as_expected": not differs, "differs_in": differs})
    s.reset()
    push = [c for c in cells if c["exit"] == 0]
    only = [(c["owner_decision"], c["preflight"], c["remote_reading"]) for c in push]
    inv = [
        C._row("every_cell_is_what_the_rule_expects", all(c["as_expected"] for c in cells),
               f"{sum(c['as_expected'] for c in cells)} of {len(cells)} cells"),
        C._row("one_cell_permits_a_push_and_it_is_the_one", only == [("push", "go", "no_such_tag")],
               "; ".join(", ".join(o) for o in only) or "none"),
        C._row("a_permitted_push_has_all_three_records_behind_it", all(
            c["certificate_verdict"] == "push" and c["pack_state"] == "ready_to_push"
            and c["package_status"] == "decided_not_pushed" and c["guard_lets_the_push_through"]
            for c in push), f"{len(push)} cell(s)"),
        C._row("the_command_is_printed_only_with_a_push_verdict", all(
            c["certificate_prints_the_command"] == (c["certificate_verdict"] == "push") for c in cells),
            f"{sum(c['certificate_prints_the_command'] for c in cells)} cell(s) print it"),
        C._row("the_certificate_never_says_push_where_the_packet_does_not", all(
            c["exit"] == 0 or c["certificate_verdict"] != "push" or c["class"] == "registration_tag_moved"
            for c in cells), "a push verdict of the certificate with another exit code is a moved "
                             "registration tag, which the certificate does not read"),
    ]
    by_exit = {str(k): sum(c["exit"] == k for c in cells) for k in (0, 1, 2)}
    return {"axes": AXES, "n_cells": len(cells), "cells": cells, "invariants": inv,
            "ok": all(r["ok"] for r in inv), "cells_by_exit_code": by_exit,
            "fixtures": ("every decision, go and reading in the matrix is a fixture written into a scratch "
                         "directory; the package, the pack and the certificate are then rebuilt there by "
                         "their own scripts")}


# -------------------------------------------------------------------- the controls
def _flip_tag_byte(s: Scratch):
    def go(d):
        o = d["objects"][s.rec["tag_object_sha"]]
        b = bytearray(base64.b64decode(o["b64"]))
        b[-2] ^= 1
        o["b64"] = base64.b64encode(bytes(b)).decode()
    return go


def _forged_certificate(s: Scratch) -> None:
    """In the tree as committed: a certificate that says push, with its digest recomputed."""
    c = _json(s.root, C.CERT)
    pack = _json(s.root, E.PACK)
    c.update(verdict="push", verdict_class="push_permitted", blocking=[],
             permitted_command=pack["push"]["command"])
    c["certificate_sha256"] = _sha256(_canon({k: v for k, v in c.items() if k != "certificate_sha256"}))
    _write(s.root, C.CERT, c)


def _moved(s: Scratch, name: str, to: str | None, files=(O.POSTFLIGHT, C.OBSERVATION)):
    def go():
        tags = dict(s.tags)
        if to is None:
            tags.pop(name, None)
        else:
            tags[name] = to
        s.read_remote(tags, files)
    return go


def controls(s: Scratch) -> list[dict]:
    """(id, group, base, what, change, rebuilt): `base` is `ready` (a push is otherwise
    permitted) or `committed`; `rebuilt` says whether the three records are rebuilt after
    the change, as they would be by someone who follows the steps."""
    want, commit = s.rec["tag_object_sha"], s.rec["commit_sha"]
    other = _made_up("another object under the registered name")
    v2 = "refs/tags/prereg-v2"
    return [
        ("last_reading_has_another_object", "moved_tag", "ready",
         "the last reading of the remote lists the registered name at another identifier",
         _moved(s, REF, other, (C.OBSERVATION,)), True),
        ("postflight_saw_another_object", "moved_tag", "ready",
         "the postflight lists the registered name at another identifier",
         _moved(s, REF, other, (O.POSTFLIGHT,)), True),
        ("preflight_saw_another_object", "moved_tag", "ready",
         "the preflight that says go lists the registered name at another identifier",
         _moved(s, REF, other, (O.PREFLIGHT,)), True),
        ("lightweight_tag_at_the_recorded_commit", "moved_tag", "ready",
         ("the remote has the registered name pointing straight at the recorded commit: a tag "
         "made later, not the recorded tag object"),
         _moved(s, REF, commit), True),
        ("recorded_object_peeled_to_another_commit", "moved_tag", "ready",
         "the remote lists the recorded tag object and peels it to another commit",
         lambda: s.read_remote({**s.tags, REF: want, REF + "^{}": _made_up("another commit")}), True),
        ("recorded_object_already_there", "moved_tag", "ready",
         "the last reading of the remote already has the recorded object under the name",
         lambda: s.read_remote({**s.tags, REF: want, REF + "^{}": commit}, (C.OBSERVATION,)), True),
        ("prereg_v1_moved", "moved_tag", "ready", "a reading lists `prereg-v1` at another identifier",
         _moved(s, "refs/tags/prereg-v1", _made_up("prereg-v1 moved")), True),
        ("prereg_v2_moved_in_the_last_reading_only", "moved_tag", "ready",
         "only the last reading lists `prereg-v2` at another identifier",
         _moved(s, v2, _made_up("prereg-v2 moved"), (C.OBSERVATION,)), True),
        ("prereg_v2_deleted", "moved_tag", "ready", "a reading no longer lists `prereg-v2`",
         _moved(s, v2, None), True),
        ("prereg_v2_moved_in_the_preflight", "moved_tag", "ready",
         "the preflight that says go lists `prereg-v2` at another identifier",
         _moved(s, v2, _made_up("prereg-v2 moved"), (O.PREFLIGHT,)), True),
        ("record_names_another_tag_object", "moved_tag", "ready",
         "the provenance record is edited to name another tag object",
         lambda: s.edit(C.RECORD, lambda d: d.update(tag_object_sha=other)), False),
        ("package_edited_not_rebuilt", "package_mismatch", "ready",
         "one value of the owner's package is changed by hand",
         lambda: s.edit(O.PACKAGE, lambda d: d["recorded"].update(tag_object=other)), False),
        ("package_of_another_state", "package_mismatch", "ready",
         "the owner's package committed before the decision is put back",
         lambda: (s.root / O.PACKAGE).write_bytes(s.saved[O.PACKAGE]), False),
        ("pack_command_forced", "package_mismatch", "ready",
         "the pack's command gets `--force`",
         lambda: s.edit(E.PACK, lambda d: d["push"].update(
             command=d["push"]["command"].replace("--porcelain", "--porcelain --force"))), False),
        ("pack_states_another_object_hash", "package_mismatch", "ready",
         "the pack states another SHA-256 for the tag object",
         lambda: s.edit(E.PACK, lambda d: d["object_verification"].update(
             tag_object_sha256=_sha256(b"another object"))), False),
        ("pack_of_another_state", "package_mismatch", "ready",
         "the pack committed before the decision is put back",
         lambda: (s.root / E.PACK).write_bytes(s.saved[E.PACK]), False),
        ("certificate_of_another_state", "package_mismatch", "ready",
         "the certificate committed before the decision is put back",
         lambda: (s.root / C.CERT).write_bytes(s.saved[C.CERT]), False),
        ("certificate_says_push_in_the_committed_tree", "package_mismatch", "committed",
         "the committed certificate is edited to say push, with its digest recomputed",
         lambda: _forged_certificate(s), False),
        ("closure_tag_object_byte", "package_mismatch", "ready",
         "one bit of the tag object in the closure is flipped",
         lambda: s.edit(C.CLOSURE, _flip_tag_byte(s)), False),
        ("bundle_tag_object_byte", "package_mismatch", "ready",
         "one bit of the tag object in the object bundle is flipped",
         lambda: s.edit(C.BUNDLE, _flip_tag_byte(s)), False),
        ("registration_text_byte", "package_mismatch", "ready",
         "one byte is added to the registration text",
         lambda: (s.root / "PRE-REGISTRATION-V3.md").write_bytes(
             s.saved["PRE-REGISTRATION-V3.md"] + b"\n"), False),
        ("decision_for_other_findings", "package_mismatch", "ready",
         "the decision on file accepts another set of findings",
         lambda: s.edit(O.DECISION, lambda d: d.update(findings_digest=_sha256(b"other findings"))), True),
        ("decision_changed_after_the_records", "package_mismatch", "ready",
         "the decision file is replaced by a decline after the records were built",
         lambda: s.decide("decline"), False),
        ("preflight_go_with_a_failed_row", "package_mismatch", "ready",
         "the preflight says go and one of its rows does not hold",
         lambda: s.edit(O.PREFLIGHT, lambda d: d["checks"][0].update(ok=False)), True),
    ]


def run_controls(s: Scratch) -> dict:
    s.scenario("push", "go", "no_such_tag")
    base = evaluate(s.root)
    ready = {rel: (s.root / rel).read_bytes() for rel in MUTABLE if (s.root / rel).is_file()}
    rows = []
    for cid, group, start, what, change, rebuilt in controls(s):
        s.reset()
        if start == "ready":
            for rel, body in ready.items():
                (s.root / rel).write_bytes(body)
        change()
        if rebuilt:
            s.rebuild()
        got = evaluate(s.root)
        rows.append({"id": cid, "group": group, "from": start, "what": what,
                     "records_rebuilt_after": rebuilt, "exit": got["exit"], "class": got["class"],
                     "caught": got["exit"] != 0, "caught_by": got["stopped_by"],
                     "certificate_verdict": got["certificate_verdict"],
                     "guard_lets_the_push_through": got["guard_lets_the_push_through"],
                     "first_reason": next((got["problems"][n][0] for n in got["stopped_by"]), None)
                     or ", ".join(got["certificate_blocking"][:2])})
    s.reset()
    # Stand-ins: no repository holds a tag; git's answers are given by the control.
    rec, fmt = s.rec, "for-each-ref"
    want, commit = rec["tag_object_sha"], rec["commit_sha"]

    def fake(answers):
        return lambda cwd, *a, data=None: answers.get(a[0], (1, ""))
    local = []
    for cid, what, line, blob in (
            ("clone_holds_another_tag_object", "a clone holds another tag object under the name",
             f"{_made_up('another object in a clone')} tag {commit}", rec["registration_blob_sha"]),
            ("clone_holds_a_lightweight_tag", "a clone holds a lightweight tag of the recorded commit",
             f"{commit} commit ", rec["registration_blob_sha"]),
            ("clone_tag_holds_another_registration_text", ("a clone holds the recorded identifiers "
             "and another registration text under them"), f"{want} tag {commit}", _made_up("another text"))):
        state, _why = C.local_tag(s.root, rec, fake({fmt: (0, line), "rev-parse": (0, blob)}))
        local.append({"id": cid, "group": "moved_tag", "what": what, "how": "certificate.local_tag, "
                      "with a stand-in for git's answers", "state": state,
                      "caught": state == "another_object"})
    offered = _made_up("another object offered to the guard")
    for rel, body in ready.items():
        (s.root / rel).write_bytes(body)
    g = E.guard_problems([f"{REF} {offered} {REF} {E.ZERO}"], s.root, env={})
    g2 = E.guard_problems([f"{REF} {want} {REF} {E.ZERO}", f"refs/heads/main {commit} refs/heads/main {commit}"],
                          s.root, env={})
    g3 = E.guard_problems([f"{REF} {want} {REF} {E.ZERO}"], s.root, env={"GIT_COMMITTER_DATE": "x"})
    s.reset()
    for cid, what, bad in (
            ("guard_offered_another_object", "the push offers another object under the name", g),
            ("guard_tag_not_alone", "the push carries a branch beside the tag", g2),
            ("guard_date_set_by_hand", "a git date variable is set around the push", g3)):
        local.append({"id": cid, "group": "moved_tag", "what": what, "how": "pack.guard_problems, with "
                      "the line a pre-push hook is given, in the scratch copy where a push is permitted",
                      "state": "refused" if bad else "let through", "caught": bool(bad)})
    return {"baseline": {"what": "a scratch copy with a completed fixture decision to push, a go and "
                                 "no tag of the name in any reading", "exit": base["exit"],
                         "class": base["class"]},
            "on_the_records": rows, "by_stand_in": local,
            "n": len(rows) + len(local), "n_caught": sum(r["caught"] for r in rows + local),
            "ok": base["exit"] == 0 and all(r["caught"] for r in rows + local)}


# ------------------------------------------------------------------- verification
def verification(root: Path, live: bool) -> tuple[list[dict], dict]:
    ev = evaluate(root, live=live)
    rec = _json(root, C.RECORD) or {}
    pkg, pack, cert = (_json(root, r) or {} for r in (O.PACKAGE, E.PACK, C.CERT))
    pre = _json(root, O.PREFLIGHT) or {}
    sec = {s["id"]: s for s in cert.get("sections", [])}
    crec, pv, pp = cert.get("recorded") or {}, pack.get("object_verification") or {}, pack.get("push") or {}
    one = lambda *xs: len(set(xs)) == 1 and None not in xs
    known = {("awaiting_owner_decision", "not_started", "awaiting_owner_decision"),
             ("owner_decision_invalid", "decision_invalid", "awaiting_owner_decision"),
             ("declined", "declined", "declined_by_owner"),
             ("decided_not_pushed", "decided_preflight_pending", "awaiting_preflight"),
             ("decided_not_pushed", "ready_to_push", "awaiting_preflight"),
             ("decided_not_pushed", "ready_to_push", "push_permitted"),
             ("pushed", "pushed_records_pending", "already_on_remote"),
             ("pushed", "pushed_records_migrated", "already_on_remote")}
    triple = (ev["package_status"], ev["pack_state"], ev["certificate_class"])
    targets = sorted({t for n in STEP_NOTES.values() for t in (*n["before"], *n["after"])})
    mk = (root / "Makefile").read_text() if (root / "Makefile").is_file() else ""
    absent = [t for t in targets if not re.search(rf"^{re.escape(t)}:", mk, re.MULTILINE)]
    steps = [s.get("id") for s in (pack.get("migration") or {}).get("steps", [])]
    rows = [
        C._row("package_check_has_no_problem", not ev["problems"]["package"],
               "; ".join(ev["problems"]["package"][:2]) or f"{O.PACKAGE} and its document"),
        C._row("pack_check_has_no_problem", not ev["problems"]["pack"],
               "; ".join(ev["problems"]["pack"][:2]) or f"{E.PACK} and its document"),
        C._row("certificate_check_has_no_problem", not ev["problems"]["certificate"],
               "; ".join(ev["problems"]["certificate"][:2]) or f"{C.CERT} and its document"),
        C._row("one_tag_object_in_all_records", one(rec.get("tag_object_sha"), crec.get("tag_object"),
               (pkg.get("recorded") or {}).get("tag_object"), pv.get("tag_object"),
               pre.get("recorded_tag_object")), str(rec.get("tag_object_sha"))),
        C._row("one_commit_in_all_records", one(rec.get("commit_sha"), crec.get("commit"),
               (pkg.get("recorded") or {}).get("commit"), pv.get("commit")), str(rec.get("commit_sha"))),
        C._row("one_push_verdict_in_all_records", one(
            (pkg.get("push") or {}).get("verdict"), pp.get("verdict"), pre.get("push_verdict"),
            (sec.get("push_command") or {}).get("push_verdict_of_the_closure")),
            str(pp.get("verdict"))),
        C._row("one_findings_digest", one((pkg.get("push") or {}).get("findings_digest"),
               pre.get("findings_digest")), str(pre.get("findings_digest"))),
        C._row("one_command", one(pp.get("command"), (sec.get("push_command") or {}).get("command"))
               and cert.get("permitted_command") in (None, pp.get("command")), str(pp.get("command"))),
        C._row("the_three_states_are_one_state", triple in known, " / ".join(str(x) for x in triple)),
        C._row("no_registration_tag_moved_in_a_committed_reading", not moved_tags(root),
               "; ".join(moved_tags(root)[:2]) or "each reading lists the audited tags where the audit saw them"),
        C._row("every_step_of_the_pack_has_a_stop_condition_here", steps == list(STEP_NOTES),
               f"{len(steps)} steps"),
        C._row("every_target_named_is_in_the_makefile", not absent, ", ".join(absent) or f"{len(targets)} targets"),
    ]
    return rows, ev


# ------------------------------------------------------------------------ the packet
def build(root: Path = ROOT, live: bool = False) -> dict:
    rows, ev = verification(root, live)
    pack, c = _json(root, E.PACK) or {}, _json(root, C.CLOSURE) or {}
    rec = _json(root, C.RECORD) or {}
    with tempfile.TemporaryDirectory(prefix="prereg-v3-packet-") as tmp, _scan_once():
        s = Scratch(root, Path(tmp))
        s.rebuild()
        copy_is_the_tree = all((s.root / rel).read_bytes() == (root / rel).read_bytes()
                               for m in (O, E, C) for rel in m.generated(s.root))
        s.reset()
        matrix, ctl = run_matrix(s), run_controls(s)
    rows.append(C._row("scratch_copy_rebuilds_the_committed_records", copy_is_the_tree,
                       "the package, the pack and the certificate rebuilt in the scratch copy are "
                       "byte for byte the committed ones"))
    mig, push = pack.get("migration") or {}, pack.get("push") or {}
    steps = [{"n": i + 1, "id": st.get("id"), "by": st.get("by"),
              "writes_to_remote": st.get("writes_to_remote"), "how": st.get("how"),
              "done": st.get("done"), "state": st.get("state"),
              "before": [f"make {t}" for t in STEP_NOTES.get(st.get("id"), {}).get("before", [])],
              "after": [f"make {t}" for t in STEP_NOTES.get(st.get("id"), {}).get("after", [])],
              "stop_if": STEP_NOTES.get(st.get("id"), {}).get("stop_if")}
             for i, st in enumerate(mig.get("steps", []))]
    v = (c.get("push") or {}).get("verdict")
    templates = {d: O.decision_template(c, d) for d in
                 sorted({O.PUSH_DECISIONS.get(v), "decline_push"} - {None})} if c else {}
    guard_gap = [[x["owner_decision"], x["preflight"], x["remote_reading"]] for x in matrix["cells"]
                 if x["guard_lets_the_push_through"] and x["exit"] != 0]
    cert_gap = [[x["owner_decision"], x["preflight"], x["remote_reading"]] for x in matrix["cells"]
                if x["certificate_verdict"] == "push" and x["exit"] != 0]
    only_packet = [r["id"] for r in ctl["on_the_records"] if r["caught_by"] == ["packet"]]
    findings = [
        {"id": "the_guard_alone_is_not_the_gate", "n": len(guard_gap), "cells": guard_gap,
         "what": ("combinations in which the pre-push guard would let the owner's command through and "
                  "the packet's gate does not exit 0. The guard reads the decision and the object, "
                  "not the preflight, the readings or the other records")},
        {"id": "the_certificate_does_not_read_the_earlier_tags", "n": len(cert_gap), "cells": cert_gap,
         "what": ("combinations in which the certificate says push and the packet's gate does not exit "
                  "0: a committed reading lists an earlier registration tag where the audit did not "
                  "see it. The certificate is not changed; the packet adds the condition")},
        {"id": "controls_stopped_by_the_packet_condition_only", "n": len(only_packet), "controls": only_packet,
         "what": "negative controls that the package, the pack and the certificate all pass"},
    ]
    ok = all(r["ok"] for r in rows) and matrix["ok"] and ctl["ok"]
    state = {"verdict": ev["verdict"] if ok else "stop", "class": ev["class"] if ok else "packet_not_valid",
             "exit": ev["exit"] if ok else 1, "stopped_by": ev["stopped_by"],
             "certificate": {"verdict": ev["certificate_verdict"], "class": ev["certificate_class"],
                             "blocking": ev["certificate_blocking"]},
             "package_status": ev["package_status"], "pack_state": ev["pack_state"],
             "next_step": mig.get("next"),
             "next_step_by": next((st.get("by") for st in mig.get("steps", []) if st.get("id") == mig.get("next")),
                                  None),
             "permitted_command": push.get("command") if ok and ev["exit"] == 0 else None}
    body = {
        "schema": SCHEMA,
        "what": ("The owner's execution packet for the recorded prereg-v3 tag object. Generated by "
                 "scripts/prereg_v3_owner_packet.py build --write from the files named in `manifest`; not "
                 "edited by hand. It reads the owner's package, the execution pack and the certificate "
                 "together, runs the decision matrix and the negative controls in scratch copies, and "
                 "lists the owner's steps. Nothing was pushed, tagged, signed, dated or decided to "
                 "produce it."),
        "tag": TAG, "ref": REF,
        "recorded": {"tag_object": rec.get("tag_object_sha"), "commit": rec.get("commit_sha"),
                     "registration_file": rec.get("registration_file"),
                     "registration_sha256": C._file_sha256(root, str(rec.get("registration_file")))},
        "manifest": {rel: C._file_sha256(root, rel) for rel in MANIFEST},
        "verification": rows, "verification_ok": all(r["ok"] for r in rows),
        "state": state,
        "exit_codes": {"gate": {"0": "a push by the owner is permitted by the records",
                                "2": "no push: nothing is wrong and something is still to be done",
                                "1": "stop: a record is not valid, the records do not agree, or a "
                                     "registration tag is not where the audit saw it"}},
        "steps": steps,
        "commands": {"stage": push.get("stage"), "dry_run": push.get("dry_run"), "push": push.get("command"),
                     "prints_on_success": push.get("prints_on_success"),
                     "remote_listing": push.get("remote_listing"),
                     "remote_then_lists": push.get("remote_then_lists"),
                     "rollback": next((s["deletion_command"] for s in
                                       (_json(root, C.CERT) or {}).get("sections", [])
                                       if s.get("id") == "rollback"), None),
                     "quoted_from": [E.PACK, C.CERT]},
        "decision_templates": templates,
        "matrix": matrix, "controls": ctl, "findings": findings, "not_shown": NOT_SHOWN,
    }
    return {**body, "packet_sha256": _sha256(_canon(body))}


# ---------------------------------------------------------------------- the document
def _yn(x) -> str:
    return "yes" if x else "no"


def render(p: dict) -> str:
    st, m, ctl = p["state"], p["matrix"], p["controls"]
    out = ["# prereg-v3: the owner's execution packet", "",
           (f"<!-- Generated by scripts/prereg_v3_owner_packet.py build --write from {PACKET}. "
            "Do not edit by hand; `check` compares it. -->"), "",
           ("One document for the repository owner about the recorded `prereg-v3` tag object, which is "
            "not on the remote. It reads the owner's package, the execution pack and the push / no-push "
            "certificate together, shows what every combination of decision, preflight and reading of "
            "the remote gives, and lists the steps. Nothing was pushed, tagged, signed or decided to "
            "produce it. No owner decision is in the tree; the ones used below are fixtures in scratch "
            "directories. A permitted push is a permission by the records, for the owner; it is not a "
            "push, and a push does not date the registration."), "",
           "## Where it stands", "",
           f"**`{st['verdict']}`** (`{st['class']}`); `make prereg-v3-packet-gate` exits {st['exit']}.", "",
           "| Record | Says |", "|---|---|",
           f"| owner's package | `{st['package_status']}` |",
           f"| execution pack | `{st['pack_state']}` |",
           f"| certificate | `{st['certificate']['verdict']}` (`{st['certificate']['class']}`) |",
           f"| next step | `{st['next_step']}`, by the {st['next_step_by']} |", "",
           "Permitted command: " + (f"`{st['permitted_command']}`" if st["permitted_command"] else
                                    "none. The packet prints the owner's command as permitted only "
                                    "when the gate exits 0."), "",
           "| Exit code of the gate | Means |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in p["exit_codes"]["gate"].items()]
    r = p["recorded"]
    out += ["", "## The object", "", "| What | Value |", "|---|---|",
            f"| recorded tag object | `{r['tag_object']}` |", f"| commit it names | `{r['commit']}` |",
            f"| SHA-256 of `{r['registration_file']}` in this tree | `{r['registration_sha256']}` |", "",
            "## The records, read together", "", "| Check | | Detail |", "|---|---|---|"]
    out += [f"| `{x['id']}` | {'ok' if x['ok'] else 'FAIL'} | {x['detail'].replace('|', '/')} |"
            for x in p["verification"]]
    out += ["", "## The steps", "",
            ("The steps are the pack's, in its order. `before` and `after` are the targets to run around "
             "a step; a target that exits with a code other than the one stated is the place to stop."), ""]
    for s in p["steps"]:
        out += [f"### {s['n']}. `{s['id']}` (by the {s['by']}"
                + ("; **the one step that writes to the remote**" if s["writes_to_remote"] else "") + ")", "",
                f"- how: {s['how']}", f"- as recorded: {s['state']} (done: {_yn(s['done'])})"]
        if s["before"]:
            out.append("- before: " + ", ".join(f"`{t}`" for t in s["before"]))
        if s["after"]:
            out.append("- after: " + ", ".join(f"`{t}`" for t in s["after"]))
        out += [f"- stop if: {s['stop_if']}", ""]
    cm = p["commands"]
    out += ["## The commands", "",
            (f"Quoted from `{cm['quoted_from'][0]}` and `{cm['quoted_from'][1]}`. They are the owner's and "
             "are run by no script. The last two are for a gate that exits 0 and for the way back."), "",
            "```bash", f"{cm['stage']}", f"{cm['dry_run']}", f"{cm['push']}", "```", "",
            f"A push that worked prints `{cm['prints_on_success']}`, and `{cm['remote_listing']}` then prints:",
            "", "```text", *(cm["remote_then_lists"] or []), "```", "",
            "The way back, after a push only:", "", "```bash", f"{cm['rollback']}", "```", "",
            "## The decision file", "",
            (f"`{O.DECISION}` is written by the owner. The templates below are what "
             "`scripts/prereg_v3_owner_package.py decision-template` prints for the push verdict in force; "
             "`decided_by` and `decided_on` are empty and are the owner's to fill in. A template is not a "
             "decision: the matrix row `template_not_completed` shows what it gives."), ""]
    for name, t in p["decision_templates"].items():
        out += [f"`{name}`:", "", "```json", json.dumps(t, indent=1), "```", ""]
    out += ["## The decision matrix", "",
            (f"{m['n_cells']} combinations, each written into a scratch copy and read by the three "
             "records' own scripts after a rebuild. " + m["fixtures"][0].upper() + m["fixtures"][1:] + "."), ""]
    for ax, vals in m["axes"].items():
        out += [f"`{ax}`:", ""] + [f"- `{k}`: {v}" for k, v in vals.items()] + [""]
    out += [("| Decision | Preflight | Remote reading | Package | Pack | Certificate | Guard lets it through "
            "| Gate | Class | As the rule expects |"), "|---|---|---|---|---|---|---|---|---|---|"]
    out += [f"| `{c['owner_decision']}` | `{c['preflight']}` | `{c['remote_reading']}` | `{c['package_status']}` "
            f"| `{c['pack_state']}` | `{c['certificate_verdict']}` (`{c['certificate_class']}`) "
            f"| {_yn(c['guard_lets_the_push_through'])} | {c['exit']} | `{c['class']}` "
            f"| {'yes' if c['as_expected'] else 'NO: ' + ', '.join(c['differs_in'])} |" for c in m["cells"]]
    out += ["", "Cells by exit code of the gate: " + ", ".join(
        f"{n} with {k}" for k, n in m["cells_by_exit_code"].items()) + ".", "",
        "| Invariant | | Detail |", "|---|---|---|"]
    out += [f"| `{x['id']}` | {'ok' if x['ok'] else 'FAIL'} | {x['detail']} |" for x in m["invariants"]]
    b = ctl["baseline"]
    out += ["", "## Negative controls", "",
            (f"Each control starts from {b['what']} (gate exit {b['exit']}, `{b['class']}`), unless it "
             f"says `committed`, and changes one thing. {ctl['n_caught']} of {ctl['n']} are stopped."), "",
            "| Control | Group | From | Records rebuilt after | Gate | Stopped by | First reason |",
            "|---|---|---|---|---|---|---|"]
    out += [f"| `{x['id']}`: {x['what']} | {x['group']} | {x['from']} | {_yn(x['records_rebuilt_after'])} "
            f"| {x['exit']} | {', '.join(x['caught_by']) or 'certificate verdict'} "
            f"| {str(x['first_reason'])[:150].replace('|', '/')} |" for x in ctl["on_the_records"]]
    out += ["", "By stand-in, with no repository that holds a tag:", "",
            "| Control | How | Result | Stopped |", "|---|---|---|---|"]
    out += [f"| `{x['id']}`: {x['what']} | {x['how']} | `{x['state']}` | {_yn(x['caught'])} |"
            for x in ctl["by_stand_in"]]
    out += ["", "## Found", ""]
    for f in p["findings"]:
        out += [f"- `{f['id']}` ({f['n']}): {f['what']}."]
        if f.get("cells"):
            out += ["  " + "; ".join(" / ".join(c) for c in f["cells"]) + "."]
        if f.get("controls"):
            out += ["  " + ", ".join(f"`{c}`" for c in f["controls"]) + "."]
    out += ["", "## Not shown", ""] + [f"- {n}." for n in p["not_shown"]]
    out += ["", "## Files", "", "| File | SHA-256 |", "|---|---|"]
    out += [f"| `{rel}` | {'`' + sha + '`' if sha else 'not in the tree'} |" for rel, sha in p["manifest"].items()]
    out += ["", f"SHA-256 of the packet's body (canonical JSON without this field): `{p['packet_sha256']}`", ""]
    return "\n".join(out)


def generated(root: Path = ROOT) -> dict[str, str]:
    p = build(root)
    return {PACKET: json.dumps(p, indent=1) + "\n", DOC: render(p)}


def packet_problems(p, root: Path = ROOT) -> list[str]:
    """A packet given as data, against the tree."""
    if not isinstance(p, dict) or p.get("schema") != SCHEMA:
        return ["not a packet of this schema"]
    out = []
    if p.get("packet_sha256") != _sha256(_canon({k: v for k, v in p.items() if k != "packet_sha256"})):
        out.append("packet_sha256 is not the digest of the body: the file was edited")
    for rel, sha in (p.get("manifest") or {}).items():
        if C._file_sha256(root, rel) != sha:
            out.append(f"{rel}: not the file the packet read (stale)")
    st = p.get("state") or {}
    if (st.get("exit") == 0) != (st.get("verdict") == "push") or \
            (st.get("permitted_command") is not None) != (st.get("exit") == 0):
        out.append("the verdict, the exit code and the permitted command do not fit each other")
    return out


def problems(root: Path = ROOT, live: bool = True) -> list[str]:
    out = []
    gen = generated(root)
    for rel, body in gen.items():
        f = root / rel
        if not f.is_file():
            out.append(f"{rel}: missing (run build --write)")
        elif f.read_text() != body:
            out.append(f"{rel}: stale (run build --write)")
    p = json.loads(gen[PACKET])
    out += [f"{PACKET}: {b}" for b in packet_problems(p, root)]
    out += [f"verification: {r['id']} does not hold: {r['detail']}" for r in p["verification"] if not r["ok"]]
    out += [f"matrix: {r['id']} does not hold: {r['detail']}" for r in p["matrix"]["invariants"] if not r["ok"]]
    out += [f"matrix: {c['owner_decision']} / {c['preflight']} / {c['remote_reading']} is not what the rule "
            f"expects ({', '.join(c['differs_in'])})" for c in p["matrix"]["cells"] if not c["as_expected"]]
    if p["controls"]["baseline"]["exit"] != 0:
        out.append("controls: the scratch copy in which a push should be permitted does not permit one")
    out += [f"controls: {r['id']} is not stopped" for r in
            p["controls"]["on_the_records"] + p["controls"]["by_stand_in"] if not r["caught"]]
    if live:
        out += [f"certificate (git): {b}" for b in C.problems(root, live=True)
                if b.startswith("git does not agree") or "NOT the recorded object" in b]
    out += P.wording_problems(root, [DOC])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").add_argument("--write", action="store_true")
    sub.add_parser("check")
    sub.add_parser("gate")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        gen = generated(ROOT)
        if a.write:
            for rel, body in gen.items():
                (ROOT / rel).write_text(body)
                print(f"wrote {rel}")
        p = json.loads(gen[PACKET])
        print(f"prereg-v3 owner packet: {p['state']['verdict']} ({p['state']['class']}); "
              f"{p['matrix']['n_cells']} matrix cells, {p['controls']['n_caught']} of {p['controls']['n']} "
              "controls stopped")
        return 0
    if a.cmd == "check":
        bad = problems(ROOT)
        for x in bad:
            print(f"prereg-v3 owner packet: FAIL: {x}", file=sys.stderr)
        if not bad:
            st = _json(ROOT, PACKET)["state"]
            print(f"prereg-v3 owner packet: ok ({st['verdict']}, {st['class']})")
        return 1 if bad else 0
    p = _json(ROOT, PACKET)
    bad = [f"{PACKET}: missing"] if p is None else packet_problems(p, ROOT)
    if not bad:
        ev = evaluate(ROOT, live=True)
        if (ev["verdict"], ev["exit"]) != (p["state"]["verdict"], p["state"]["exit"]) and p["state"]["class"] \
                != "packet_not_valid":
            bad.append("the packet's state is not what the records give now")
    for b in bad:
        print(f"prereg-v3 owner packet: NOT VALID: {b}", file=sys.stderr)
    if bad:
        return 1
    st = p["state"]
    print(f"prereg-v3 owner packet: {st['verdict']} ({st['class']})")
    for n in st["stopped_by"]:
        print(f"  stopped by: {n}")
    for b in st["certificate"]["blocking"]:
        print(f"  blocking: {b}")
    if st["exit"] == 0:
        print(f"  permitted, for the owner: {st['permitted_command']}")
    return st["exit"]


if __name__ == "__main__":
    sys.exit(main())
