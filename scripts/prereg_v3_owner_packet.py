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
CHECKLIST = "docs/PREREG_V3_OPERATOR_CHECKLIST.md"
SCHEMA = "malha-prereg-v3-owner-execution-packet/2"
# D190. A go is a reading of the remote at one moment. The gate, which has a clock, does not
# permit a push on a go older than this. The number is a convention of this script.
MAX_GO_AGE_HOURS = 24
CLOCK_SKEW_MINUTES = 5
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
# Controls of D190 that the gate let through (exit code 0) as D180 left it, and the
# conditions that only the gate applies.
D190_CONTROLS = ("prereg_v2_reissued_as_a_tag_object_of_the_same_commit", "registration_name_the_audit_has_not_seen",
                 "near_name_of_the_registered_tag", "postflight_without_a_tag_listing",
                 "preflight_without_a_tag_listing", "postflight_removed", "last_observation_removed",
                 "decision_key_twice", "decision_key_not_in_the_template",
                 "packet_says_push_and_calls_itself_not_valid")
GATE_ONLY = ("go_dated_after_the_gate_runs", "go_older_than_the_limit", "no_observation_after_the_go",
             "go_from_a_commit_not_in_this_history", "records_not_committed", "no_git_to_ask")
# Every class the gate can print, with its exit code and what the operator does next.
CLASSES = {
    "push_permitted": (0, "the owner may run the dry run and then the owner's command, and nobody else"),
    "awaiting_owner_decision": (2, "the owner writes the decision file, or does not. Nothing is pushed"),
    "awaiting_preflight": (2, ("run `stage`, then `make prereg-v3-observe`, rebuild the records, commit, "
                              "run the gate again")),
    "declined_by_owner": (2, "nothing is pushed. The checklist ends"),
    "already_on_remote": (2, "nothing to push. Go on with the postflight and the records"),
    "go_is_stale": (2, "run `stage` again into an empty directory, observe, rebuild, commit"),
    "no_observation_after_the_go": (2, "run `make prereg-v3-observe`, rebuild the records, commit"),
    "go_from_another_history": (2, "run `stage` again from the history that holds the records"),
    "records_not_committed": (2, "commit the rebuilt records, then run the gate again"),
    "no_git_to_ask": (2, "run the gate in a clone, with git installed"),
    "registration_tag_moved": (1, ("stop. Push nothing. Find out who moved the tag; the audit is rewritten "
                                  "only after that is known and written in a decision entry")),
    "unaudited_registration_name": (1, ("stop. Push nothing. A `prereg-*` name is on the remote that the "
                                       "audit has not seen")),
    "records_not_valid": (1, "stop. Run the four checks; the first one that fails names the record"),
    "packet_not_valid": (1, ("stop. Run `make prereg-v3-packet-check`; rebuild the packet only if the "
                            "records it reads are the committed ones")),
    "reading_dated_after_now": (1, "stop. A reading carries a time that has not come: read the remote again"),
    "reading_without_a_time": (1, "stop. A reading carries no time: read the remote again"),
}
NEVER = [
    ("make, move, delete or sign a tag by hand, in any clone: the object is rebuilt by `stage` from the "
    "recorded bytes and is the only one that may go out"),
    ("add an option to the owner's command (`--force`, `--tags`, `--follow-tags`, `--mirror`, `--all`, "
    "`--no-verify`), or push from a clone other than the staged directory"),
    "set a git date variable around any command of this list",
    "write, complete or edit the decision file for the owner: a program or an agent stops at step B",
    "rebuild a record to make a check pass without knowing why it failed",
    "push when the gate printed anything but exit code 0 on the commit that holds the rebuilt records",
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
    t = C.Tree(root)
    if not isinstance(t.audit, dict):
        return [f"{C.AUDIT}: missing"]
    return C.earlier_tags(t)[0]


def unseen_names(root: Path) -> list[str]:
    """Names of the registration family in a committed reading that the audit has no row
    for (D190)."""
    t = C.Tree(root)
    return C.earlier_tags(t)[1] if isinstance(t.audit, dict) else []


def unread(root: Path) -> list[str]:
    """Committed readings that are not there or carry no tag listing (D190). The check for
    a moved tag has nothing to read in them."""
    return [rel for rel in (O.PREFLIGHT, O.POSTFLIGHT, C.OBSERVATION) if C._listing(_json(root, rel)) is None]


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
    extra += [f"a registration name the audit has not seen: {m}" for m in unseen_names(root)]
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
        # The certificate reads the earlier tags too since D190, so a moved tag stops both.
        tags_only = not pkg_bad and not pack_bad
        cls = ("registration_tag_moved" if tags_only and any("registration tag" in x for x in extra)
               else "unaudited_registration_name" if tags_only and any("registration name" in x for x in extra)
               else "records_not_valid")
        verdict, code = "stop", 1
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


# ----------------------------------------------------------------------- the gate
def _when(x) -> dt.datetime | None:
    try:
        return dt.datetime.strptime(str(x), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def live_conditions(root: Path, now: dt.datetime, run) -> list[tuple[int, str, str]]:
    """(exit code, class, why): what a permitted push needs beyond the records (D190). The
    records cannot hold these: they need the clock of the machine or an answer of git.
    `run` is the certificate's way of calling git, or None where there is no repository."""
    out = []
    docs = {rel: _json(root, rel) or {} for rel in (O.PREFLIGHT, O.POSTFLIGHT, C.OBSERVATION)}
    times = {rel: _when(d.get("observed_at_utc")) for rel, d in docs.items()}
    go, last = times[O.PREFLIGHT], times[C.OBSERVATION]
    late = now + dt.timedelta(minutes=CLOCK_SKEW_MINUTES)
    for rel, t in times.items():
        if t is None:
            out.append((1, "reading_without_a_time", f"{rel}: observed_at_utc is not a UTC time"))
        elif t > late:
            out.append((1, "reading_dated_after_now", (f"{rel}: observed {docs[rel].get('observed_at_utc')}, "
                        f"which is after the clock of this machine")))
    if go and now - go > dt.timedelta(hours=MAX_GO_AGE_HOURS):
        out.append((2, "go_is_stale", f"the go is older than {MAX_GO_AGE_HOURS} hours: run `stage` again"))
    if go and last and last < go:
        out.append((2, "no_observation_after_the_go", ("the last observation of the remote is older than "
                    "the go: run `make prereg-v3-observe` and rebuild the records")))
    if run is None:
        out.append((2, "no_git_to_ask", ("not a git repository, or git is not installed: whether the go's "
                    "commit is in this history and whether the records are committed cannot be asked")))
        return out
    head = docs[O.PREFLIGHT].get("observed_from_head")
    if not head or run(root, "merge-base", "--is-ancestor", str(head), "HEAD")[0] != 0:
        out.append((2, "go_from_another_history", (f"the go was observed from {head}, which is not an "
                    "ancestor of the commit checked out: run `stage` again from this history")))
    rc, text = run(root, "status", "--porcelain", "--", *MANIFEST, PACKET, DOC, CHECKLIST)
    if rc != 0 or text.strip():
        out.append((2, "records_not_committed", "a record of the packet is changed and not committed: "
                    + " ".join(text.split())[:160]))
    return out


def gate_decision(root: Path, p, now: dt.datetime | None = None, run="ask") -> dict:
    """The gate as a function: exit code, class and the lines to print. The packet is
    never taken at its word: its state is compared with what the records give now."""
    bad = [f"{PACKET}: missing"] if p is None else packet_problems(p, root)
    st = (p or {}).get("state") or {} if isinstance(p, dict) else {}
    if not bad and st.get("class") == "packet_not_valid":
        bad.append("the packet says of itself that it is not valid (run `check` for the reason)")
    if not bad:
        ev = evaluate(root, live=True)
        if (ev["verdict"], ev["class"], ev["exit"]) != (st.get("verdict"), st.get("class"), st.get("exit")):
            bad.append("the packet's state is not what the records give now "
                       f"(packet: {st.get('verdict')}, {st.get('class')}; records: {ev['verdict']}, {ev['class']})")
    if bad:
        return {"exit": 1, "class": "packet_not_valid", "verdict": "stop", "lines": bad, "command": None}
    if st["exit"] != 0:
        return {"exit": st["exit"], "class": st["class"], "verdict": st["verdict"], "lines": [], "command": None}
    if run == "ask":
        run = C._git if shutil.which("git") and (root / ".git").exists() else None
    conds = live_conditions(root, now or dt.datetime.now(dt.UTC).replace(tzinfo=None), run)
    if conds:
        code = 1 if any(c[0] == 1 for c in conds) else 2
        first = next(c for c in conds if c[0] == code)
        return {"exit": code, "class": first[1], "verdict": "stop" if code == 1 else "no_push",
                "lines": [c[2] for c in conds], "command": None}
    return {"exit": 0, "class": "push_permitted", "verdict": "push", "lines": [],
            "command": st.get("permitted_command")}


# ----------------------------------------------------------------------- the rule
def expected(decision: str, preflight: str, remote: str) -> dict:
    """The rule, written without reading any record: what one combination must give."""
    pushing = decision == "push"
    go = preflight != "no_go"
    if remote in ("another_object", "earlier_tag_moved"):
        # D190: the certificate reads the earlier tags; before it, this rule expected the
        # certificate's class of the decision and the preflight here, with exit code 1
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
    return {"certificate_class": cls, "exit": code,
            "guard_lets_the_push_through": pushing and remote in ("no_such_tag", "earlier_tag_moved")}


# The same matrix as a table an operator can read: rules in order, the first that fits
# decides. `None` is any value. `run_matrix` holds it to every cell and to the records.
ORDERED_RULES = [
    {"id": "R01", "owner_decision": None, "preflight": None, "remote_reading": ("another_object",), "exit": 1,
     "then": "stop: another object holds the registered name on the remote. Push nothing, delete nothing"},
    {"id": "R02", "owner_decision": None, "preflight": None, "remote_reading": ("earlier_tag_moved",), "exit": 1,
     "then": "stop: an earlier registration tag is not where the audit saw it. Push nothing"},
    {"id": "R03", "owner_decision": ("push",), "preflight": None, "remote_reading": ("recorded_object",),
     "exit": 2, "then": "nothing to push: the recorded object is on the remote. Go on with the postflight"},
    {"id": "R04", "owner_decision": None, "preflight": None, "remote_reading": ("recorded_object",), "exit": 1,
     "then": "stop: the object is on the remote and no decision to push is on file"},
    {"id": "R05", "owner_decision": ("template_not_completed", "names_another_object"), "preflight": None,
     "remote_reading": None, "exit": 1, "then": "stop: the decision file is not valid. The owner corrects it"},
    {"id": "R06", "owner_decision": ("none", "decline"), "preflight": ("go", "go_older_than_the_decision"),
     "remote_reading": None, "exit": 1,
     "then": "stop: a go is on file with no decision to push behind it. Run the preflight again"},
    {"id": "R07", "owner_decision": ("none",), "preflight": None, "remote_reading": None, "exit": 2,
     "then": "no push: the owner has not decided"},
    {"id": "R08", "owner_decision": ("decline",), "preflight": None, "remote_reading": None, "exit": 2,
     "then": "no push: the owner declined. The checklist ends here"},
    {"id": "R09", "owner_decision": ("push",), "preflight": ("no_go",), "remote_reading": None, "exit": 2,
     "then": "no push yet: run the preflight (`stage`)"},
    {"id": "R10", "owner_decision": ("push",), "preflight": ("go_older_than_the_decision",),
     "remote_reading": None, "exit": 2, "then": "no push yet: the go is older than the decision. Run `stage` again"},
    {"id": "R11", "owner_decision": ("push",), "preflight": ("go",), "remote_reading": ("no_such_tag",), "exit": 0,
     "then": "a push by the owner is permitted by the records, if the gate's own conditions hold too"},
]


def table_row(decision: str, preflight: str, remote: str) -> dict | None:
    for r in ORDERED_RULES:
        if all(r[k] is None or v in r[k] for k, v in (("owner_decision", decision), ("preflight", preflight),
                                                      ("remote_reading", remote))):
            return r
    return None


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
    used: dict[str, int] = {}
    table_bad = []
    for c in cells:
        r = table_row(c["owner_decision"], c["preflight"], c["remote_reading"])
        c["table_rule"] = r["id"] if r else None
        if r is None or r["exit"] != c["exit"]:
            table_bad.append(f"{c['owner_decision']} / {c['preflight']} / {c['remote_reading']}: the table gives "
                             f"{r['exit'] if r else 'no rule'}, the records give {c['exit']}")
        elif r:
            used[r["id"]] = used.get(r["id"], 0) + 1
    table_bad += [f"rule {r['id']} is the first match of no cell" for r in ORDERED_RULES if r["id"] not in used]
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
            c["exit"] == 0 or c["certificate_verdict"] != "push" for c in cells),
            "no cell has a push verdict of the certificate and another exit code than 0 (D190: the "
            "certificate reads the earlier tags)"),
        C._row("the_ordered_table_gives_every_cell", not table_bad,
               "; ".join(table_bad[:3]) or f"{len(ORDERED_RULES)} rules, first match, {len(cells)} cells; "
               "every rule is the first match of at least one cell"),
    ]
    by_exit = {str(k): sum(c["exit"] == k for c in cells) for k in (0, 1, 2)}
    return {"axes": AXES, "n_cells": len(cells), "cells": cells, "invariants": inv,
            "ordered_rules": [{**{k: list(v) if isinstance(v, tuple) else v for k, v in r.items()},
                               "n_cells": used.get(r["id"], 0)} for r in ORDERED_RULES],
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
        ("prereg_v2_reissued_as_a_tag_object_of_the_same_commit", "moved_tag", "ready",
         ("the remote has a tag object under `prereg-v2` that peels to the commit the audit saw: "
          "the name was deleted and made again"),
         lambda: s.read_remote({**s.tags, v2: _made_up("prereg-v2 made again"), v2 + "^{}": s.tags[v2]}), True),
        ("corrected_artifacts_tag_moved", "moved_tag", "ready",
         "a reading lists `v2.1-corrected-artifacts`, which the audit saw, at another identifier",
         _moved(s, "refs/tags/v2.1-corrected-artifacts", _made_up("corrected artifacts moved")), True),
        ("registration_name_the_audit_has_not_seen", "moved_tag", "ready",
         "a reading lists `prereg-v4`, a name the audit has no row for",
         _moved(s, "refs/tags/prereg-v4", _made_up("prereg-v4")), True),
        ("near_name_of_the_registered_tag", "moved_tag", "ready",
         "a reading lists `prereg-v3-final` at the recorded tag object",
         lambda: s.read_remote({**s.tags, REF + "-final": want, REF + "-final^{}": commit}), True),
        ("audit_and_readings_moved_together", "moved_tag", "ready",
         "the audit and every reading are edited to name the same other commit for `prereg-v2`",
         lambda: (s.edit(C.AUDIT, lambda d: [a.update(commit_sha=_made_up("prereg-v2 moved"))
                                             for a in d["tags"] if a["tag"] == "prereg-v2"]),
                  s.read_remote({**s.tags, v2: _made_up("prereg-v2 moved")},
                                (O.PREFLIGHT, O.POSTFLIGHT, C.OBSERVATION))), True),
        ("postflight_without_a_tag_listing", "reading", "ready",
         "the postflight has no list of tags, so a moved tag cannot be read in it",
         lambda: s.edit(O.POSTFLIGHT, lambda d: d["remote_refs"].pop("tags")), True),
        ("preflight_without_a_tag_listing", "reading", "ready",
         "the preflight that says go has no list of tags",
         lambda: s.edit(O.PREFLIGHT, lambda d: d["remote_refs"].pop("tags")), True),
        ("postflight_removed", "reading", "ready", "the postflight file is removed",
         lambda: (s.root / O.POSTFLIGHT).unlink(), True),
        ("last_observation_removed", "reading", "ready", "the last observation file is removed",
         lambda: (s.root / C.OBSERVATION).unlink(), True),
        ("decision_key_twice", "decision_file", "ready",
         ("the decision file has `decision` twice: `decline_push` first, the push after it, which is "
          "the one a JSON reader keeps"),
         lambda: (s.root / O.DECISION).write_text((s.root / O.DECISION).read_text().replace(
             "{\n", '{\n "decision": "decline_push",\n', 1)), True),
        ("decision_key_not_in_the_template", "decision_file", "ready",
         "the decision file has a key the template does not have (`force`)",
         lambda: s.edit(O.DECISION, lambda d: d.update(force=True)), True),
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
    gate_rows, gate_base = gate_controls(s, ready)
    local += gate_rows
    return {"baseline": {"what": "a scratch copy with a completed fixture decision to push, a go and "
                                 "no tag of the name in any reading", "exit": base["exit"],
                         "class": base["class"]},
            "gate_baseline": gate_base,
            "on_the_records": rows, "by_stand_in": local,
            "n": len(rows) + len(local), "n_caught": sum(r["caught"] for r in rows + local),
            "by_group": {g: sum(r["group"] == g for r in rows + local)
                         for g in sorted({r["group"] for r in rows + local})},
            "ok": base["exit"] == 0 and gate_base["exit"] == 0 and all(r["caught"] for r in rows + local)}


def _stand_in_packet(root: Path, state: dict | None = None, manifest: dict | None = None) -> dict:
    """A packet with a manifest and a state and nothing else: what `gate` reads. The state
    is what the records of `root` give unless one is handed in."""
    if state is None:
        ev = evaluate(root)
        state = {"verdict": ev["verdict"], "class": ev["class"], "exit": ev["exit"],
                 "permitted_command": ((_json(root, E.PACK) or {}).get("push") or {}).get("command")
                 if ev["exit"] == 0 else None}
    body = {"schema": SCHEMA, "state": state,
            "manifest": manifest or {rel: C._file_sha256(root, rel) for rel in MANIFEST}}
    return {**body, "packet_sha256": _sha256(_canon(body))}


def gate_controls(s: Scratch, ready: dict[str, bytes]) -> tuple[list[dict], dict]:
    """The gate itself, called as a function on scratch copies: a packet that is not what
    the records give, and the conditions that need a clock or git. git's answers and the
    time are given by the control; no repository is asked."""
    def put_ready():
        s.reset()
        for rel, body in ready.items():
            (s.root / rel).write_bytes(body)

    def git(status: str = "", ancestor: int = 0):
        return lambda cwd, *a, data=None: {"merge-base": (ancestor, ""), "status": (0, status)}.get(a[0], (1, ""))
    put_ready()
    go = dt.datetime.strptime(_json(s.root, O.PREFLIGHT)["observed_at_utc"], "%Y-%m-%dT%H:%M:%SZ")
    last = dt.datetime.strptime(_json(s.root, C.OBSERVATION)["observed_at_utc"], "%Y-%m-%dT%H:%M:%SZ")
    soon = max(go, last) + dt.timedelta(hours=1)
    cmd = _json(s.root, E.PACK)["push"]["command"]
    forged = {"verdict": "push", "class": "push_permitted", "exit": 0, "permitted_command": cmd}
    base = gate_decision(s.root, _stand_in_packet(s.root), now=soon, run=git())
    committed_manifest = {rel: _sha256(s.saved[rel]) if rel in s.saved else C._file_sha256(s.root, rel)
                          for rel in MANIFEST}

    def earlier_observation():
        s.edit(C.OBSERVATION, lambda d: d.update(
            observed_at_utc=(go - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")))
        s.rebuild()
    cases = [
        ("packet_says_push_and_calls_itself_not_valid", "package_mismatch", "committed",
         ("the packet's state is edited to `push` with exit code 0 and the class `packet_not_valid`, "
          "digest recomputed: before D190 the gate did not compare such a packet with the records"),
         None, lambda: _stand_in_packet(s.root, {**forged, "class": "packet_not_valid"}), soon, git()),
        ("packet_says_push_over_records_that_do_not", "package_mismatch", "committed",
         "the packet's state is edited to `push`, digest recomputed, over the records as committed",
         None, lambda: _stand_in_packet(s.root, forged), soon, git()),
        ("packet_of_another_state", "package_mismatch", "ready",
         "the packet built before the decision is left in place after the records were rebuilt",
         None, lambda: _stand_in_packet(s.root, None, committed_manifest), soon, git()),
        ("go_dated_after_the_gate_runs", "reading", "ready",
         "the go carries a time later than the clock of the gate",
         None, None, go - dt.timedelta(days=1), git()),
        ("go_older_than_the_limit", "reading", "ready",
         f"the gate runs more than {MAX_GO_AGE_HOURS} hours after the go",
         None, None, go + dt.timedelta(hours=MAX_GO_AGE_HOURS + 1), git()),
        ("no_observation_after_the_go", "reading", "ready",
         "the last observation of the remote is older than the go: the reading after `stage` was skipped",
         earlier_observation, None, soon, git()),
        ("go_from_a_commit_not_in_this_history", "reading", "ready",
         "git says the commit the go was observed from is not an ancestor of the commit checked out",
         None, None, soon, git(ancestor=1)),
        ("records_not_committed", "package_mismatch", "ready",
         "git lists a record of the packet as changed and not committed",
         None, None, soon, git(status=f" M {C.CERT}")),
        ("no_git_to_ask", "reading", "ready", "the gate runs in a directory that is not a git repository",
         None, None, soon, None),
    ]
    rows = []
    for cid, group, start, what, change, packet, now, run in cases:
        put_ready() if start == "ready" else s.reset()
        if change:
            change()
        g = gate_decision(s.root, packet() if packet else _stand_in_packet(s.root), now=now, run=run)
        rows.append({"id": cid, "group": group, "from": start, "what": what,
                     "how": "packet.gate_decision, with a stand-in for the clock and for git's answers",
                     "state": f"exit {g['exit']} ({g['class']})", "exit": g["exit"], "class": g["class"],
                     "caught": g["exit"] != 0})
    s.reset()
    return rows, {"what": "the gate on the scratch copy in which a push is permitted, one hour after its "
                          "last reading, with git answering that the go's commit is in history and "
                          "nothing is uncommitted", "exit": base["exit"], "class": base["class"]}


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
                  "0. D180 found one, a moved earlier registration tag; since D190 the certificate "
                  "reads the earlier tags itself and the count is expected to be 0")},
        {"id": "controls_stopped_by_the_packet_condition_only", "n": len(only_packet), "controls": only_packet,
         "what": ("negative controls that the package, the pack and the certificate all pass. D180 "
                  "listed four; since D190 the certificate stops them too")},
        {"id": "controls_the_certificate_let_through_before_d190", "n": len(D190_CONTROLS),
         "controls": list(D190_CONTROLS),
         "what": ("controls added by D190 for which the gate exited 0 as D180 left it: the certificate "
                  "said `push` and the packet added nothing. They are stopped now; the exit codes "
                  "before the change are in the decision entry, not rebuilt here")},
        {"id": "conditions_only_the_gate_has", "n": len(GATE_ONLY), "controls": list(GATE_ONLY),
         "what": ("conditions that need a clock or git and are in no record: the gate applies them "
                  "when the records permit a push, and `check` does not")},
    ]
    known_ids = {r["id"] for r in ctl["on_the_records"] + ctl["by_stand_in"]}
    rows.append(C._row("every_control_named_in_a_finding_was_run",
                       set(D190_CONTROLS) | set(GATE_ONLY) <= known_ids,
                       f"{len(set(D190_CONTROLS) | set(GATE_ONLY))} controls"))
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
        "checklist": checklist(steps, {
            "stage": push.get("stage"), "dry_run": push.get("dry_run"), "push": push.get("command"),
            "prints_on_success": push.get("prints_on_success"), "remote_listing": push.get("remote_listing"),
            "remote_then_lists": push.get("remote_then_lists"),
            "rollback": next((x["deletion_command"] for x in (_json(root, C.CERT) or {}).get("sections", [])
                              if x.get("id") == "rollback"), None)}, templates),
        "never": NEVER,
        "classes": {k: {"exit": v[0], "then": v[1]} for k, v in CLASSES.items()},
        "gate_conditions": {"max_go_age_hours": MAX_GO_AGE_HOURS, "clock_skew_minutes": CLOCK_SKEW_MINUTES,
                            "what": ("applied by `gate` when the records permit a push; they need a clock "
                                     "or git and are in no record. The age limit is a convention")},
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
    gb = ctl["gate_baseline"]
    out += ["", (f"By stand-in, with no repository that holds a tag. The gate controls start from "
                 f"{gb['what']} (exit {gb['exit']}, `{gb['class']}`):"), "",
            "| Control | How | Result | Stopped |", "|---|---|---|---|"]
    out += [f"| `{x['id']}`: {x['what']} | {x['how']} | `{x['state']}` | {_yn(x['caught'])} |"
            for x in ctl["by_stand_in"]]
    gc = p["gate_conditions"]
    out += ["", "## The gate's own conditions", "",
            ("`gate` does not take the packet at its word: the state in the file is compared with what "
             "the records give when it runs. When they permit a push it asks what no record can hold, "
             "because it needs a clock or git"
             f": no reading carries a time later than the clock (with {gc['clock_skew_minutes']} minutes "
             f"allowed), the go is not older than {gc['max_go_age_hours']} hours (a convention), the "
             "last observation is not older than the go, the commit the go was observed from is an "
             "ancestor of the commit checked out, and no record of the packet is changed and not "
             f"committed. The order of work is in `{CHECKLIST}`."), "",
            "| Class | Exit code | Then |", "|---|---|---|"]
    out += [f"| `{c}` | {v['exit']} | {v['then']} |" for c, v in p["classes"].items()]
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


def checklist(steps: list[dict], cm: dict, templates: dict) -> list[dict]:
    """The operator's list, in order. Each item has who does it, what is run, what it must
    give, and what to do otherwise. Commands are quoted from the pack and the certificate."""
    step = {s["id"]: s for s in steps}

    def targets(sid: str, key: str) -> list[str]:
        return (step.get(sid) or {}).get(key) or []
    pushing = next((d for d in templates if d != "decline_push"), None)
    tmpl = "uv run python scripts/prereg_v3_owner_package.py decision-template --decision "
    return [
        {"phase": "A", "title": "Before anyone decides", "by": "anyone", "items": [
            {"do": ["git status --porcelain"], "expect": "prints nothing", "else": "commit or discard first"},
            {"do": targets("owner_decision_on_file", "before"), "expect": "each exits 0",
             "else": "stop: " + str((step.get("owner_decision_on_file") or {}).get("stop_if"))},
            {"do": ["uv run python scripts/prereg_v3_execution_certificate.py verify-local --repo ."],
             "expect": "exits 2 (no tag of the name in this clone) or 0 (the recorded object)",
             "else": "exit 1: this clone holds another object under the name. Stop; do not push from "
                     "it and do not delete it before it is understood"},
            {"do": ["make prereg-v3-packet-gate"], "expect": "exits 2, `awaiting_owner_decision`",
             "else": "read the class in the table of classes"}]},
        {"phase": "B", "title": "The decision", "by": "the owner, and nobody else", "items": [
            {"do": [tmpl + d for d in ([pushing] if pushing else []) + ["decline_push"]],
             "expect": f"one of the two templates, saved as `{O.DECISION}` with `decided_by` and "
                       "`decided_on` filled in by the owner and nothing else changed",
             "else": "no file: the state stays `awaiting_owner_decision`, which is a valid place to stay"},
            {"do": targets("owner_decision_on_file", "after") + ["make prereg-v3-packet-check"],
             "expect": "each exits 0; then commit the decision file and the rebuilt records in one commit",
             "else": "stop: the decision file is not valid; the check names the field"},
            {"do": ["make prereg-v3-packet-gate"],
             "expect": "exits 2: `awaiting_preflight` after a decision to push, `declined_by_owner` "
                       "after a decline (the list ends there)",
             "else": "read the class in the table of classes"}]},
        {"phase": "C", "title": "The preflight", "by": "anyone, after a decision to push", "items": [
            {"do": [cm.get("stage")], "expect": "exits 0 (go); the staged directory did not exist or was empty",
             "else": "exit 2 is no-go: stop, read the row that failed, push nothing"},
            {"do": targets("preflight_go", "after")[:-1] + ["make prereg-v3-packet-check"],
             "expect": "each exits 0; then commit the readings and the rebuilt records",
             "else": "stop"},
            {"do": ["make prereg-v3-packet-gate"],
             "expect": f"exits 0, `push_permitted`, within {MAX_GO_AGE_HOURS} hours of the go, on the "
                       "commit that holds the rebuilt records",
             "else": "any other code: no push. Read the class in the table of classes"}]},
        {"phase": "D", "title": "The push", "by": "the owner, and nobody else; the one step that writes "
                                                  "to the remote", "items": [
            {"do": [cm.get("dry_run")], "expect": f"prints `{cm.get('prints_on_success')}` and nothing "
                                                  "else about a ref",
             "else": "stop: " + str((step.get("tag_on_remote") or {}).get("stop_if"))},
            {"do": [cm.get("push")], "expect": f"prints `{cm.get('prints_on_success')}`",
             "else": "a refusal by the guard or by the remote is a stop, not something to retry with "
                     "another option"},
            {"do": [cm.get("remote_listing")],
             "expect": "prints the two lines: " + " ; ".join(cm.get("remote_then_lists") or []),
             "else": "another identifier under the name: use the way back below, once, and stop"}]},
        {"phase": "E", "title": "After a push", "by": "anyone; the last entry is the owner's", "items": [
            {"do": [str(step[sid]["how"])] + targets(sid, "after"),
             "expect": f"step `{sid}` of the pack is done", "else": "stop: " + str(step[sid]["stop_if"])}
            for sid in ("postflight_recorded", "tag_audit_rewritten", "tag_statement_rebuilt",
                        "owner_package_rebuilt", "decision_entry_written") if sid in step]},
        {"phase": "F", "title": "The way back", "by": "the owner; after a push only", "items": [
            {"do": [cm.get("rollback")],
             "expect": "the registered name is gone from the remote; then the rollback section of the "
                       "pack for the state the records are in",
             "else": "it does not undo a clone or a fetch somebody already made"}]},
    ]


def render_checklist(p: dict) -> str:
    st, m = p["state"], p["matrix"]
    out = ["# prereg-v3: operator checklist", "",
           (f"<!-- Generated by scripts/prereg_v3_owner_packet.py build --write from {PACKET}. "
            "Do not edit by hand; `check` compares it. -->"), "",
           ("One page for whoever sits at the keyboard. The reasons are in "
            f"`{DOC}`; this page is the order of work. Nothing was pushed, tagged, signed or decided "
            "to produce it, and no step of it is run by a program of this repository: steps B and D "
            "are the owner's and nobody else's."), "",
           (f"Where it stands: **`{st['verdict']}`** (`{st['class']}`); `make prereg-v3-packet-gate` exits "
           f"{st['exit']}. Next step: `{st['next_step']}`, by the {st['next_step_by']}."), "",
           "## Never", ""]
    out += [f"- Never {n}." for n in p["never"]]
    out += ["", "## The list", ""]
    for ph in p["checklist"]:
        out += [f"### {ph['phase']}. {ph['title']} (by {ph['by']})", ""]
        for it in ph["items"]:
            for cmd in it["do"]:
                out.append(f"- [ ] `{cmd}`")
            out += [f"  - must give: {it['expect']}", f"  - otherwise: {it['else']}", ""]
    out += ["## Push or no push: the table", "",
            (f"The {m['n_cells']} combinations of the packet's matrix as rules in order; the first that "
             "fits decides. `any` is any value of that column. Every rule was held to every cell it "
             "is the first match of, in scratch copies with fixture decisions."), "",
            "| Rule | Owner decision | Preflight | Remote reading | Gate | Cells | Then |",
            "|---|---|---|---|---|---|---|"]

    def vals(v):
        return "any" if v is None else ", ".join(f"`{x}`" for x in v)
    out += [f"| {r['id']} | {vals(r['owner_decision'])} | {vals(r['preflight'])} | {vals(r['remote_reading'])} "
            f"| {r['exit']} | {r['n_cells']} | {r['then']} |" for r in m["ordered_rules"]]
    out += ["", ("Exit code 0 of the table is the records' permission. The gate then asks what no record "
                 "can hold, and each of these turns a 0 into another code:"), ""]
    out += [f"- `{c}`: {p['classes'][c]['then']} (exit {p['classes'][c]['exit']})."
            for c in ("go_is_stale", "no_observation_after_the_go", "go_from_another_history",
                      "records_not_committed", "no_git_to_ask", "reading_dated_after_now",
                      "reading_without_a_time")]
    out += ["", "## What the gate prints, and what to do", "",
            "| Class | Exit code | Then |", "|---|---|---|"]
    out += [f"| `{c}` | {v['exit']} | {v['then']} |" for c, v in p["classes"].items()]
    ctl = p["controls"]
    out += ["", "## What was tried against it", "",
            (f"{ctl['n_caught']} of {ctl['n']} negative controls are stopped: "
             + ", ".join(f"{n} of group `{g}`" for g, n in sorted(ctl["by_group"].items()))
             + f". They are listed in `{DOC}`. Each is a fixture in a scratch directory or a stand-in "
             "for git's answers; no control ran git against a repository that holds a tag, and none "
             "read the remote."), "",
            f"SHA-256 of the packet's body this page was written from: `{p['packet_sha256']}`", ""]
    return "\n".join(out)


def generated(root: Path = ROOT) -> dict[str, str]:
    p = build(root)
    return {PACKET: json.dumps(p, indent=1) + "\n", DOC: render(p), CHECKLIST: render_checklist(p)}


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
    out += P.wording_problems(root, [DOC, CHECKLIST])
    unknown = sorted({r["class"] for r in p["matrix"]["cells"] + p["controls"]["on_the_records"]
                      + [x for x in p["controls"]["by_stand_in"] if "class" in x]} - set(CLASSES))
    out += [f"class `{c}` has no line in the table of classes" for c in unknown]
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
    g = gate_decision(ROOT, _json(ROOT, PACKET))
    if g["class"] == "packet_not_valid":
        for b in g["lines"]:
            print(f"prereg-v3 owner packet: NOT VALID: {b}", file=sys.stderr)
        return 1
    print(f"prereg-v3 owner packet: {g['verdict']} ({g['class']})")
    st = _json(ROOT, PACKET)["state"]
    for n in st["stopped_by"]:
        print(f"  stopped by: {n}")
    for b in st["certificate"]["blocking"]:
        print(f"  blocking: {b}")
    for b in g["lines"]:
        print(f"  the gate's own condition: {b}")
    if g["class"] in CLASSES:
        print(f"  then: {CLASSES[g['class']][1]}")
    if g["exit"] == 0:
        print(f"  permitted, for the owner: {g['command']}")
    return g["exit"]


if __name__ == "__main__":
    sys.exit(main())
