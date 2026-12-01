"""The owner's package for the unpushed `prereg-v3` tag: what there is, what may be chosen,
and the checks before and after a push. It pushes nothing.

D083, D093 and D103 left one thing to a person: whether the recorded tag object goes to the
public remote. The evidence for that choice was spread over a proof, an object bundle, a
closure, a ref-log reading and a runbook. This script puts it in one generated file with
one hash list, names the choices, and turns the runbook's "check first" and "after any
step" into programs that read and never write to a remote.

  build        Recompute the package from the tree (standard library, no git, no network).
               `--write` writes the package file and the generated document.
  check        Offline gate. The package and the document are what `build` gives; an owner
               decision file, if present, is valid for the findings in force; an
               observation file, if present, is consistent; a tag reported on the remote
               has an owner decision behind it.
  decision-template
               Print the decision file the owner fills in. The printed file is not valid
               until a person has put a name and a date in it; nobody else writes it.
  preflight    Before a push. Reads the remote (`git ls-remote`), reruns the proof and the
               closure gates, rebuilds the tag in a scratch directory and compares it with
               the recorded object. Prints go or no-go and, on go, the owner's command.
  postflight   After a push, or at any time. Reads the remote again: is the tag there, is
               it the recorded object, did any other ref move.
  bundle       Write (or verify) one tar file of the evidence with its hash list.

No command here runs `git push`, creates, moves or deletes a tag in any repository other
than a scratch directory it made, or sets a date. The times in the recorded objects are the
authors' clock and stay that; a push would add the day the remote received the tag, which
is after the measurements.

    uv run python scripts/prereg_v3_owner_package.py build --write
    uv run python scripts/prereg_v3_owner_package.py check
    uv run python scripts/prereg_v3_owner_package.py preflight --remote origin
    uv run python scripts/prereg_v3_owner_package.py postflight --remote origin
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "prereg-v3"
REF = f"refs/tags/{TAG}"
PACKAGE = "results/provenance/prereg_v3_owner_package.json"
DECISION = "results/provenance/prereg_v3_owner_decision.json"
PREFLIGHT = "results/provenance/prereg_v3_owner_preflight.json"
POSTFLIGHT = "results/provenance/prereg_v3_owner_postflight.json"
DOC = "docs/PREREG_V3_OWNER_PACKAGE.md"
AUDIT = "results/provenance/tag_audit.json"
SCHEMA = "malha-prereg-v3-owner-package/1"
DECISION_SCHEMA = "malha-prereg-v3-owner-decision/1"
OBS_SCHEMA = "malha-prereg-v3-owner-observation/1"
PUSH_DECISIONS = {"owner_waiver_required": "push_with_waiver", "gate_clean": "push_gate_clean"}
DECISIONS = ("push_with_waiver", "push_gate_clean", "decline_push")
DATE_ENV = ("GIT_COMMITTER_DATE", "GIT_AUTHOR_DATE", "FAKETIME")
UTC = dt.timezone.utc  # noqa: UP017 - the owner's python3 may be older than 3.11


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


K = _load("prereg_v3_closure")
P = K.P
A = _load("prereg_v3_remote_anchor")


def _git(root: Path, *args: str) -> tuple[int, bytes]:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)
    except OSError:
        return 127, b""
    return r.returncode, r.stdout


def _json(root: Path, rel: str):
    f = root / rel
    return json.loads(f.read_text()) if f.is_file() else None


def _canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


# ---------------------------------------------------------------------- the package
def evidence_files(c: dict) -> list[str]:
    """The files a reader needs to recompute everything the package says. The runbook, the
    tag statement and this script's own outputs are left out: they are renderings, and the
    first two change with every decision entry."""
    files = [
        P.RECORD, "PRE-REGISTRATION-V3.md", "results/v22/prereg_v3_contrasts.json",
        f"{P.DESIGN_DIR}/confirmatory_601_660.json", f"{P.DESIGN_DIR}/smoke_101_105.json",
        f"{P.DESIGN_DIR}/subtle_701_730.json",
        f"{P.POOL_DIR}/confirmatory/POOL_MANIFEST.json", f"{P.POOL_DIR}/subtle/POOL_MANIFEST.json",
        P.REGEN_REPORT, P.GEN_STATE, P.PROOF, P.OBJECTS, K.CLOSURE, A.ANCHOR, AUDIT,
        "scripts/prereg_v3_proof.py", "scripts/prereg_v3_closure.py", "scripts/prereg_v3_remote_anchor.py",
    ]
    files += sorted(f"{c['blob_dir']}/{s}" for s, b in c["blobs"].items() if b["embedded"])
    return files


def manifest(root: Path, c: dict) -> dict:
    rows, missing = [], []
    for rel in evidence_files(c):
        f = root / rel
        if not f.is_file():
            missing.append(rel)
            continue
        data = f.read_bytes()
        rows.append({"path": rel, "bytes": len(data), "sha256": P.sha256(data), "git_blob": P.blob_sha(data)})
    listing = "".join(f"{r['sha256']}  {r['path']}\n" for r in rows)
    return {"what": ("SHA-256 of every evidence file. `listing_sha256` is the SHA-256 of the lines "
                     "`<sha256>  <path>` in this order, which is the file `sha256sum -c` reads."),
            "files": rows, "missing": missing, "n_files": len(rows), "bytes": sum(r["bytes"] for r in rows),
            "listing_sha256": P.sha256(listing.encode()),
            "not_in_the_list": [
                {"path": K.RUNBOOK, "why": "a rendering with generated blocks; changes with the decision log"},
                {"path": "results/provenance/tag_statement.json", "why": "derived from the tag audit; names the "
                 "last decision entry and so changes with every entry"},
                {"path": "scripts/release_gate.py", "why": "the gate scanners; shared with the release and "
                 "checked by `make privacy-gate`"},
                {"path": f"{PACKAGE}, {DOC}", "why": "a file cannot hold its own hash"}]}


def findings(c: dict) -> list[dict]:
    out = []
    for f in sorted(c["gate_scan"]["file_findings"], key=lambda x: (x["path"], x["rule"], x["sha256_12"])):
        loc = c["blobs"][f["blob"]].get("public_locator") or {}
        out.append({"path": f["path"], "rule": f["rule"], "occurrences": f["occurrences"],
                    "value_digest_prefix": f["sha256_12"], "blob": f["blob"],
                    "already_public": K.is_public(c["blobs"][f["blob"]]),
                    "public_commit": loc.get("commit"), "public_refs": loc.get("refs", [])})
    return out


def findings_digest(c: dict) -> str:
    """What an owner decision binds to: the tag object, the verdict and the findings. A
    decision made for other findings is not a decision for these."""
    return P.sha256(_canon({"tag_object": c["tag"]["object"], "verdict": c["push"]["verdict"],
                            "findings": [{k: f[k] for k in ("path", "rule", "occurrences",
                                                            "value_digest_prefix", "blob")}
                                         for f in findings(c)],
                            "message_findings": len(c["gate_scan"]["message_findings"]),
                            "identity_ok": c["gate_scan"]["identity_lines_are_service_noreply"]}))


def acceptance_sentence(c: dict, decision: str) -> str:
    fs = findings(c)
    named = "; ".join(f"rule {f['rule']} in {f['path']}" for f in fs)
    obj = c["tag"]["object"]
    if decision == "push_with_waiver":
        return (f"I am the owner of this repository. I have read the push verdict {c['push']['verdict']} for "
                f"the recorded tag object {obj} and its reasons. I accept that pushing it keeps these "
                f"findings of the release gates reachable under the tag: {named}. No new tag object was "
                "made and no date was set by hand. The push dates nothing before the day the remote "
                "receives it.")
    if decision == "push_gate_clean":
        return (f"I am the owner of this repository. I have read the push verdict {c['push']['verdict']} for "
                f"the recorded tag object {obj}. No new tag object was made and no date was set by hand. "
                "The push dates nothing before the day the remote receives it.")
    return (f"I am the owner of this repository. I have read the push verdict {c['push']['verdict']} for the "
            f"recorded tag object {obj} and I decline to push it. The registration stays without a ref on "
            "the remote, and the paper keeps the limitation as it is written.")


def chronology(rec: dict, c: dict, anchor: dict | None) -> dict:
    d = c["derived"]
    events = [{"event": f"committer time of commit {x['sha'][:12]}"
               + (" (the tagged commit)" if x["sha"] == rec["commit_sha"] else " (its parent, a root commit)"),
               "time_utc": x["committer_time_utc"], "clock": "authors' machine", "source": K.CLOSURE}
              for x in reversed(d["commits"])]
    events.append({"event": "tagger time of the recorded tag object", "time_utc": d["tagger_time_utc"],
                   "clock": "authors' machine", "source": K.CLOSURE})
    out: dict = {"events": events}
    if anchor:
        fa = anchor["first_arrival"]
        events.append({"event": (f"the hosting service logs the {fa['activity_type'].replace('_', ' ')} of "
                                 f"{fa['ref']}, the first ref whose commit holds the registration text"),
                       "time_utc": fa["timestamp"], "clock": "hosting service", "source": A.ANCHOR,
                       "commit": fa["commit"],
                       "measurement_files_in_that_commit": fa["measured_files_in_same_commit"]})
        out["service_clock_orders_registration_ahead_of_a_measurement"] = not A.orders_nothing(anchor)
        out["hours_between_recorded_tagger_time_and_first_arrival"] = anchor["hours_after_recorded_tagger_date"]
    else:
        out["service_clock_orders_registration_ahead_of_a_measurement"] = False
    out["independent_clocks_before_the_measurements"] = 0
    out["limitation"] = [
        ("Every time earlier than the first arrival on the hosting service was written by the authors' machine. "
        "A git object carries whatever time its maker's clock gave it, and its identifier covers that time "
        "without confirming it."),
        "The one clock that is not the authors' is an upper bound. The commit it names also carries "
        "measurement files, so it places the text no earlier than the measurements."
        if anchor and A.orders_nothing(anchor) else
        "The one clock that is not the authors' is an upper bound on when the text existed.",
        ("Order in time between the registration and the pools is therefore the authors' statement. Nothing in "
        "this package, and no choice it offers, turns it into something a reader can check."),
        ("A push made now would add one more service time, the day the remote receives the tag. That day is "
        "after the measurements. The same holds for an attestation tag and for a deposit."),
        ("What is shown instead is content: the recorded identifiers are hashes over this registration text, "
        "these contrasts and these designs, and the committed content of the tagged history holds no "
        "generator-2.2 pool, shard, trajectory or episode file."),
    ]
    return out


PREFLIGHT_CHECKS = [
    ("proof_level", "the proof recomputed from the tree is at `recorded_objects_verified`"),
    ("proof_gate", ("`prereg_v3_proof.py verify --check` has no problem, including a tag of that name in this "
                   "clone that is not the recorded object")),
    ("closure_gate", ("`prereg_v3_closure.py check` has no problem: every object hashes to its identifier and "
                     "the gate findings and the verdict are what the bytes give")),
    ("verdict_allows_push", "the push verdict is not `blocked_new_disclosure`"),
    ("owner_decision", f"`{DECISION}` exists, is valid for the findings in force and is a decision to push"),
    ("no_date_in_environment", "no variable that sets a git date or a false clock is set: "
                               + ", ".join(DATE_ENV)),
    ("remote_read", "the remote's refs could be read (`git ls-remote`)"),
    ("remote_has_no_tag", f"the remote has no `{REF}`"),
    ("findings_still_public", ("every file with a gate finding is still reachable from the public ref the "
                              "closure names, so the push publishes no match that is not already public")),
    ("source_is_recorded_object", ("the repository the push would be made from holds the recorded tag object, "
                                  "byte for byte, with the recorded commit, the object count of the closure "
                                  "and a clean `git fsck --strict`")),
]
POSTFLIGHT_CHECKS = [
    ("remote_read", "the remote's refs could be read (`git ls-remote`)"),
    ("tag_is_recorded_or_absent", (f"`{REF}` on the remote is the recorded tag object and peels to the recorded "
                                  "commit, or is absent")),
    ("registration_tags_unchanged", "the earlier registration tags are where the committed tag audit saw them"),
    ("no_ref_rewritten", ("every ref of the preflight snapshot is unchanged or was advanced by a fast-forward "
                         "(needs `--before`)")),
    ("fetched_objects_are_recorded", ("the tag fetched from the remote into a scratch repository has the bytes "
                                     "of the closure, its object count and a clean `git fsck --strict` (only "
                                     "when the tag is on the remote)")),
    ("owner_decision", f"a tag on the remote has a valid decision to push in `{DECISION}`"),
]
FORBIDDEN = [
    "Do not create a tag named `prereg-v3`, with `-f` or without. A tag made today is another object.",
    "Do not set a date by hand for any tag or commit that speaks about a registration.",
    "Do not sign the recorded tag. A signature is part of the object and gives it another identifier.",
    ("Do not rewrite history, on the remote or in the tagged commits, to make the gates pass or to make the "
    "recorded commit an ancestor. A rewritten commit is another object and the recorded tag does not name it."),
    ("Do not delete or move the public ref that already holds the files with findings in order to change the "
    "verdict. The verdict is about what the tag itself reaches."),
    ("Do not edit the record. Its `pushed: false` was true when it was written and the file is sealed; a push "
    "is reported in a new decision entry and observed by the tag audit."),
]


def choices(c: dict, level: str) -> list[dict]:
    v = c["push"]["verdict"]
    fs = findings(c)
    post = [("uv run python scripts/prereg_v3_owner_package.py postflight --remote origin "
            "--before /tmp/prereg-v3-refs-before.json --write"),
            "git fetch --tags origin",
            "uv run python scripts/release_gate.py tags --remote origin --write",
            "uv run python scripts/provenance_consistency.py build",
            "uv run python scripts/prereg_v3_proof.py verify --write",
            "uv run python scripts/prereg_v3_owner_package.py build --write",
            "make provenance-gate"]
    push = {
        "id": "push", "title": "Push the recorded tag object",
        "available": v in PUSH_DECISIONS,
        "decision_value": PUSH_DECISIONS.get(v),
        "needs_waiver_of_gate_findings": v == "owner_waiver_required",
        "findings_accepted_by_choosing_it": [{"path": f["path"], "rule": f["rule"]} for f in fs],
        "adds": ["the remote holds the recorded object under the registered name, and a clone can fetch it",
                 "the tag audit reports the tag as present, outside this history"],
        "does_not_add": ["a date: the remote records the day it received the tag",
                         f"a higher evidence level: it stays `{level}`, which does not depend on a remote"],
        "discloses": ("the tagged commit and its parent with all their files; "
                      + ("no gate finding" if not fs else
                         "the files with gate findings are already on a public ref, so no new match is "
                         "published, and the tag keeps them reachable for as long as it exists")),
        "can_it_be_undone": ("a tag can be deleted from the remote, but a clone or a fork made meanwhile keeps "
                             "it; treat the push as permanent"),
        "commands_before": [
            ("uv run python scripts/prereg_v3_owner_package.py decision-template --decision "
            f"{PUSH_DECISIONS.get(v, 'push_with_waiver')} > {DECISION}   # then fill in decided_by and decided_on"),
            "uv run python scripts/prereg_v3_owner_package.py check",
            ("uv run python scripts/prereg_v3_owner_package.py preflight --remote origin "
            "--rebuild-into /tmp/prereg-v3-rebuilt --snapshot /tmp/prereg-v3-refs-before.json")],
        "owner_command": f"git -C /tmp/prereg-v3-rebuilt push <public remote> {REF}:{REF}",
        "commands_after": post,
    } if v in PUSH_DECISIONS else {
        "id": "push", "title": "Push the recorded tag object", "available": False,
        "why_not": "the verdict is `blocked_new_disclosure`: the push would publish a gate finding that is on "
                   "no public ref"}
    decline = {
        "id": "decline", "title": "Do not push; keep the limitation", "available": True,
        "decision_value": "decline_push", "needs_waiver_of_gate_findings": False,
        "adds": ["an owner decision on file, so the open item is closed as a limitation and not left pending"],
        "does_not_add": ["anything on the remote"],
        "discloses": "nothing",
        "can_it_be_undone": "yes: replace the decision file and run the push choice",
        "commands_before": [
            (f"uv run python scripts/prereg_v3_owner_package.py decision-template --decision decline_push > "
            f"{DECISION}   # then fill in decided_by and decided_on")],
        "owner_command": None,
        "commands_after": ["uv run python scripts/prereg_v3_owner_package.py build --write",
                           "uv run python scripts/prereg_v3_owner_package.py postflight --remote origin --write",
                           "make provenance-gate"],
    }
    attest = {
        "id": "attest", "title": "A present-day attestation tag under another name (with either choice above)",
        "available": True, "decision_value": None, "needs_waiver_of_gate_findings": False,
        "adds": [("a statement, dated by the day it is made, that names the registration hash and the recorded "
                 "tag object; signed if the owner signs it")],
        "does_not_add": ["a date for the registration; an upper bound from that day on only"],
        "discloses": "the commit it is made on, which is already public when made on a pushed head",
        "can_it_be_undone": "as for any pushed tag",
        "commands_before": ["uv run python scripts/prereg_v3_proof.py attest-message > /tmp/attest.txt"],
        "owner_command": ('git tag -s "prereg-v3-attest-$(date -u +%Y%m%d)" -F /tmp/attest.txt HEAD && '
                          'git push origin "refs/tags/prereg-v3-attest-$(date -u +%Y%m%d)"'),
        "commands_after": ["uv run python scripts/prereg_v3_proof.py verify --write",
                           "uv run python scripts/prereg_v3_owner_package.py postflight --remote origin --write"],
    }
    return [push, decline, attest]


def decision_problems(root: Path, c: dict) -> tuple[dict | None, list[str]]:
    d = _json(root, DECISION)
    if d is None:
        return None, []
    bad = []
    if d.get("schema") != DECISION_SCHEMA:
        bad.append(f"schema is {d.get('schema')!r}")
    dec = d.get("decision")
    if dec not in DECISIONS:
        bad.append(f"decision is {dec!r}, not one of {', '.join(DECISIONS)}")
        return d, [f"{DECISION}: {b}" for b in bad]
    v = c["push"]["verdict"]
    if dec != "decline_push" and PUSH_DECISIONS.get(v) != dec:
        bad.append(f"decision {dec} does not fit the verdict in force ({v})")
    if d.get("tag_object") != c["tag"]["object"]:
        bad.append("tag_object is not the recorded tag object")
    if d.get("push_verdict") != v:
        bad.append(f"push_verdict is {d.get('push_verdict')!r}; the verdict in force is {v}")
    if d.get("findings_digest") != findings_digest(c):
        bad.append("findings_digest is not the digest of the findings in force (the closure changed after "
                   "the decision was written; decide again)")
    want = [{"path": f["path"], "rule": f["rule"]} for f in findings(c)] if dec == "push_with_waiver" else []
    if d.get("accepted_findings") != want:
        bad.append("accepted_findings is not the list of findings in force" if want else
                   "accepted_findings must be empty for this decision")
    if d.get("statement") != acceptance_sentence(c, dec):
        bad.append("statement is not the sentence the template printed")
    who = d.get("decided_by")
    if not isinstance(who, str) or not who.strip() or "<" in who:
        bad.append("decided_by is empty: the owner's name goes here, written by the owner")
    when = d.get("decided_on")
    if not isinstance(when, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
        bad.append("decided_on is not a date (YYYY-MM-DD)")
    if dec != "decline_push" and (d.get("no_new_tag_object") is not True or d.get("no_date_set_by_hand") is not True):
        bad.append("no_new_tag_object and no_date_set_by_hand must both be true for a push")
    return d, [f"{DECISION}: {b}" for b in bad]


def decision_template(c: dict, decision: str) -> dict:
    return {"schema": DECISION_SCHEMA,
            "what": ("The repository owner's decision about pushing the recorded prereg-v3 tag object. Printed "
                     "by scripts/prereg_v3_owner_package.py decision-template; decided_by and decided_on are "
                     "filled in by the owner and by nobody else. A program cannot tell who wrote this file; "
                     "the commit that adds it is the owner's."),
            "decision": decision, "tag_object": c["tag"]["object"], "push_verdict": c["push"]["verdict"],
            "findings_digest": findings_digest(c),
            "accepted_findings": ([{"path": f["path"], "rule": f["rule"]} for f in findings(c)]
                                  if decision == "push_with_waiver" else []),
            "statement": acceptance_sentence(c, decision),
            "no_new_tag_object": True, "no_date_set_by_hand": True,
            "decided_by": None, "decided_on": None}


def build(root: Path = ROOT) -> dict:
    rec = _json(root, P.RECORD)
    c = _json(root, K.CLOSURE)
    anchor = _json(root, A.ANCHOR)
    audit = _json(root, AUDIT) or {"tags": []}
    proof = P.build_proof(root)
    w = K.walk(K._objects(c), c["tag"]["object"])
    msg = K.message_findings(w)
    ident_ok = all(K.NOREPLY.match(ln) for ln in K.identity_lines(w))
    v, reasons = K.verdict(c["blobs"], c["gate_scan"]["file_findings"], msg, ident_ok)
    arow = next((t for t in audit["tags"] if t.get("tag") == TAG), {})
    dec, dec_bad = decision_problems(root, c)
    return {
        "schema": SCHEMA,
        "what": ("One file for the repository owner: the identifiers and hashes of the recorded prereg-v3 "
                 "registration, the choices about its unpushed tag, what each choice adds and does not add, "
                 "and the checks to run before and after. Generated by scripts/prereg_v3_owner_package.py "
                 "build --write from the files in `evidence`; not edited by hand. Nothing here is a date, "
                 "and nothing was pushed, tagged or signed to produce it."),
        "tag": TAG,
        "recorded": {"file": P.RECORD, "tag_object": rec["tag_object_sha"], "commit": rec["commit_sha"],
                     "tree": rec["tree_sha"], "parent": rec["parent_sha"],
                     "registration_file": rec["registration_file"],
                     "registration_sha256": rec["registration_sha256"],
                     "registration_git_blob": rec["registration_blob_sha"],
                     "contrasts_git_blob": rec["contrasts_blob_sha"],
                     "design_sha256": rec["design_sha256"],
                     "tagger_time_utc_authors_clock": rec["tagger_date"],
                     "pushed_when_the_record_was_written": rec["pushed"]},
        "evidence_level": proof["evidence_level"],
        "evidence_levels": list(P.LEVELS),
        "shown": proof["shown"], "not_shown": proof["not_shown"],
        "closure": {"file": K.CLOSURE, "objects": c["derived"]["objects"],
                    "distinct_files": c["derived"]["distinct_files"],
                    "generator_2_2_measurement_files_in_tagged_history":
                        sum(len(x["generator_2_2_measurement_files"]) for x in c["derived"]["commits"])},
        "push": {"verdict": v, "verdicts": list(K.VERDICTS), "reasons": reasons,
                 "verdict_in_closure_file": c["push"]["verdict"],
                 "findings": findings(c), "findings_digest": findings_digest(c),
                 "message_findings": len(msg), "identity_lines_are_service_noreply": ident_ok},
        "remote_as_last_audited": {"file": AUDIT, "remote": audit.get("remote"),
                                   "tag_present_on_remote": arow.get("present_on_remote"),
                                   "tag_status": arow.get("status")},
        "chronology": chronology(rec, c, anchor),
        "choices": choices(c, proof["evidence_level"]),
        "forbidden": FORBIDDEN,
        "owner_decision": {"file": DECISION, "present": dec is not None,
                           "decision": dec.get("decision") if dec and not dec_bad else None,
                           "valid": (not dec_bad) if dec is not None else None},
        "preflight_checks": [{"id": i, "what": t} for i, t in PREFLIGHT_CHECKS],
        "postflight_checks": [{"id": i, "what": t} for i, t in POSTFLIGHT_CHECKS],
        "decision_entry_must_say": [
            "which choice was made and by whom, pointing to the decision file",
            ("the push verdict in force on that day and, for a push under `owner_waiver_required`, each "
            "finding by rule and file and the sentence that they were accepted"),
            "the evidence level before and after, as the proof file states them",
            ("that no new tag object was made, nothing was signed into the recorded object and no date was "
            "set by hand"),
            "that the push, if any, dates nothing before the day the remote received it",
            "the preflight and postflight observation files"],
        "evidence": manifest(root, c),
    }


# ------------------------------------------------------------------------ the remote
def remote_slug(root: Path, remote: str) -> str:
    rc, url = _git(root, "remote", "get-url", remote)
    m = re.search(r"github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", (url.decode().strip() if rc == 0 else remote))
    return f"github.com/{m.group(1)}/{m.group(2)}" if m else "unrecognised-remote"


def ls_remote(root: Path, remote: str) -> dict[str, str] | None:
    rc, out = _git(root, "ls-remote", remote)
    if rc:
        return None
    refs = {}
    for ln in out.decode().splitlines():
        sha, _, name = ln.partition("\t")
        if name and name != "HEAD":
            refs[name] = sha
    return refs


def _head(root: Path) -> str | None:
    rc, out = _git(root, "rev-parse", "HEAD")
    return out.decode().strip() if rc == 0 else None


def _row(cid: str, ok: bool | None, detail: str) -> dict:
    return {"id": cid, "ok": ok, "detail": detail}


def tag_state(refs: dict[str, str], rec: dict) -> tuple[str, str]:
    obj, peeled = refs.get(REF), refs.get(REF + "^{}")
    if obj is None:
        return "not_pushed", f"the remote has no {REF}"
    if obj == rec["tag_object_sha"] and peeled == rec["commit_sha"]:
        return "pushed_recorded_object", f"{REF} is the recorded tag object and peels to the recorded commit"
    return "another_object_under_the_name", (f"{REF} on the remote is {obj} (peeled {peeled}), which is NOT the "
                                             "recorded object: a tag made later under the registered name")


def check_source(source: Path, c: dict, rec: dict) -> tuple[bool, str]:
    objs = K._objects(c)
    rc, got = _git(source, "rev-parse", "--verify", "--quiet", REF)
    if rc or got.decode().strip() != rec["tag_object_sha"]:
        return False, f"{REF} there is {got.decode().strip() or 'absent'}, not the recorded tag object"
    for sha in (rec["tag_object_sha"], rec["commit_sha"], rec["parent_sha"]):
        kind = objs[sha][0]
        rc, body = _git(source, "cat-file", kind, sha)
        if rc or body != objs[sha][1]:
            return False, f"{kind} {sha} there does not have the bytes of the closure"
    rc, n = _git(source, "rev-list", "--objects", "--count", rec["tag_object_sha"])
    want = len(c["objects"]) + len(c["blobs"])
    if rc or int(n.decode().strip() or 0) != want:
        return False, f"objects reachable from the tag: {n.decode().strip() or '?'}; the closure has {want}"
    rc, _ = _git(source, "fsck", "--strict", "--no-dangling", "--no-progress")
    if rc:
        return False, "git fsck --strict fails there"
    return True, f"recorded tag object, recorded commit and parent byte for byte; {want} objects; fsck clean"


def findings_public(root: Path, c: dict, refs: dict[str, str]) -> tuple[bool, str]:
    fs = findings(c)
    if not fs:
        return True, "no file has a gate finding"
    notes = []
    for f in fs:
        hit = None
        for name in f["public_refs"]:
            for full in (f"refs/heads/{name}", f"refs/tags/{name}"):
                tip = refs.get(full + "^{}") or refs.get(full)
                if tip is None:
                    continue
                if tip == f["public_commit"]:
                    hit = f"{full} is at the commit the closure names"
                elif _git(root, "merge-base", "--is-ancestor", f["public_commit"], tip)[0] == 0:
                    hit = f"{full} descends from the commit the closure names"
                elif _git(root, "rev-parse", "--verify", "--quiet", f"{tip}:{f['path']}")[1].decode().strip() \
                        == f["blob"]:
                    hit = f"the tip of {full} holds the same file"
        if hit is None:
            return False, (f"{f['path']}: none of the public refs the closure names "
                           f"({', '.join(f['public_refs']) or 'none'}) can be shown here to still hold it; the "
                           "push could publish a match that is no longer public")
        notes.append(f"{f['path']}: {hit}")
    return True, "; ".join(notes)


def preflight(root: Path = ROOT, remote: str = "origin", source: Path | None = None,
              rebuild_into: Path | None = None, refs: dict[str, str] | None = None,
              env: dict | None = None, fetch_refs: bool = True) -> dict:
    rec, c = _json(root, P.RECORD), _json(root, K.CLOSURE)
    env = os.environ if env is None else env
    rows = []
    proof = P.build_proof(root)
    rows.append(_row("proof_level", proof["evidence_level"] == "recorded_objects_verified", proof["evidence_level"]))
    pb = P.problems(root, live=True)
    rows.append(_row("proof_gate", not pb, "; ".join(pb[:3]) or "no problem"))
    kb, _notes, stats = K.problems(root)
    rows.append(_row("closure_gate", not kb, "; ".join(kb[:3]) or "no problem"))
    v = stats.get("verdict", c["push"]["verdict"])
    rows.append(_row("verdict_allows_push", v in PUSH_DECISIONS, v))
    d, db = decision_problems(root, c)
    if d is None:
        rows.append(_row("owner_decision", False, f"{DECISION} does not exist: no owner decision is on file"))
    elif db:
        rows.append(_row("owner_decision", False, "; ".join(db)))
    else:
        rows.append(_row("owner_decision", d["decision"] != "decline_push",
                         f"{d['decision']} by {d['decided_by']} on {d['decided_on']}"))
    set_ = [k for k in DATE_ENV if env.get(k)]
    rows.append(_row("no_date_in_environment", not set_, ", ".join(set_) + " set" if set_ else "none set"))
    if refs is None:
        refs = ls_remote(root, remote)
    rows.append(_row("remote_read", refs is not None,
                     f"{len(refs)} refs" if refs is not None else "git ls-remote failed"))
    state = None
    if refs is None:
        rows.append(_row("remote_has_no_tag", None, "not checked: the remote could not be read"))
        rows.append(_row("findings_still_public", None, "not checked: the remote could not be read"))
    else:
        state, why = tag_state(refs, rec)
        rows.append(_row("remote_has_no_tag", state == "not_pushed",
                         why + ("; nothing to push, run postflight" if state == "pushed_recorded_object" else "")))
        if fetch_refs:
            for f in findings(c):
                for name in f["public_refs"]:
                    if _git(root, "cat-file", "-e", f["public_commit"])[0]:
                        _git(root, "fetch", "--quiet", "--no-tags", remote, f"refs/heads/{name}")
        ok, why = findings_public(root, c, refs)
        rows.append(_row("findings_still_public", ok, why))
    tmp = None
    if source is None:
        if rebuild_into is None:
            tmp = tempfile.TemporaryDirectory(prefix="prereg-v3-rebuilt-")
            rebuild_into = Path(tmp.name) / "repo"
        rc, log = K.reconstruct(root, rebuild_into)
        if rc:
            rows.append(_row("source_is_recorded_object", False, "reconstruct: " + " | ".join(log)[:400]))
        else:
            source = rebuild_into
    if source is not None:
        ok, why = check_source(source, c, rec)
        rows.append(_row("source_is_recorded_object", ok, why))
    kept = None if tmp else str(source) if source else None
    if tmp:
        tmp.cleanup()
    go = all(r["ok"] is True for r in rows)
    return {"schema": OBS_SCHEMA, "kind": "preflight", "tag": TAG, "recorded_tag_object": rec["tag_object_sha"],
            "push_verdict": v, "findings_digest": findings_digest(c), "remote_tag_state": state,
            "checks": rows, "go": go,
            "push_command": f"git -C {kept or '<the rebuilt repository>'} push <public remote> {REF}:{REF}"
            if go else None,
            "refs": refs,
            "nothing_was_written_to_the_remote": True}


def postflight(root: Path = ROOT, remote: str = "origin", before: dict[str, str] | None = None,
               refs: dict[str, str] | None = None, fetch: bool = True, scratch: Path | None = None) -> dict:
    rec, c = _json(root, P.RECORD), _json(root, K.CLOSURE)
    audit = _json(root, AUDIT) or {"tags": []}
    rows = []
    if refs is None:
        refs = ls_remote(root, remote)
    rows.append(_row("remote_read", refs is not None,
                     f"{len(refs)} refs" if refs is not None else "git ls-remote failed"))
    state = None
    if refs is not None:
        state, why = tag_state(refs, rec)
        rows.append(_row("tag_is_recorded_or_absent", state != "another_object_under_the_name", why))
        moved = []
        for t in audit["tags"]:
            if t.get("tag") == TAG or not t.get("present_on_remote"):
                continue
            name = f"refs/tags/{t['tag']}"
            now = refs.get(name + "^{}") or refs.get(name)
            if now != t.get("commit_sha"):
                moved.append(f"{name}: {now or 'absent'}, audited at {t.get('commit_sha')}")
        rows.append(_row("registration_tags_unchanged", not moved, "; ".join(moved) or "as audited"))
        if before is None:
            rows.append(_row("no_ref_rewritten", None, "not checked: no preflight snapshot was given (--before)"))
        else:
            bad, ff, new = [], 0, sorted(set(refs) - set(before))
            for name, old in sorted(before.items()):
                now = refs.get(name)
                if now == old:
                    continue
                if now is None:
                    bad.append(f"{name}: deleted")
                elif name.startswith("refs/heads/") and _git(root, "merge-base", "--is-ancestor", old, now)[0] == 0:
                    ff += 1
                else:
                    bad.append(f"{name}: {old[:12]} -> {now[:12]}, not shown here to be a fast-forward "
                               "(fetch both and rerun)")
            unexpected = [n for n in new if n not in (REF, REF + "^{}")]
            rows.append(_row("no_ref_rewritten", not bad,
                             ("; ".join(bad) if bad else f"{len(before)} refs of the snapshot unchanged or "
                              f"advanced ({ff} fast-forwards)")
                             + (f"; refs new since the snapshot other than the tag: {', '.join(unexpected)}"
                                if unexpected else "")))
        if state == "pushed_recorded_object" and fetch:
            tmp = tempfile.TemporaryDirectory(prefix="prereg-v3-fetched-") if scratch is None else None
            into = Path(tmp.name) if tmp else scratch
            into.mkdir(parents=True, exist_ok=True)
            rc0, url = _git(root, "remote", "get-url", remote)
            src = url.decode().strip() if rc0 == 0 else remote
            ok, why = False, "git fetch of the tag failed"
            if _git(into, "init", "--bare", "--quiet", ".")[0] == 0 and \
                    _git(into, "fetch", "--quiet", "--no-tags", src, f"{REF}:{REF}")[0] == 0:
                ok, why = check_source(into, c, rec)
            rows.append(_row("fetched_objects_are_recorded", ok, why))
            if tmp:
                tmp.cleanup()
        else:
            rows.append(_row("fetched_objects_are_recorded", None,
                             "not checked: the tag is not on the remote" if state == "not_pushed"
                             else "not checked"))
    d, db = decision_problems(root, c)
    if state == "pushed_recorded_object":
        ok = d is not None and not db and d["decision"] != "decline_push"
        rows.append(_row("owner_decision", ok, f"{d['decision']} by {d['decided_by']} on {d['decided_on']}" if ok
                         else f"the tag is on the remote and {DECISION} holds no valid decision to push"))
    else:
        rows.append(_row("owner_decision", None if d is None else not db,
                         "no decision on file; none is needed while the tag is not on the remote" if d is None
                         else ("; ".join(db) or f"{d['decision']} by {d['decided_by']} on {d['decided_on']}")))
    return {"schema": OBS_SCHEMA, "kind": "postflight", "tag": TAG, "recorded_tag_object": rec["tag_object_sha"],
            "remote_tag_state": state, "checks": rows, "ok": all(r["ok"] is not False for r in rows),
            "before_snapshot_given": before is not None, "refs": refs,
            "follow_up": ([] if state != "pushed_recorded_object" else
                          ["git fetch --tags origin", "scripts/release_gate.py tags --remote origin --write",
                           "scripts/provenance_consistency.py build", "scripts/prereg_v3_proof.py verify --write",
                           "a dated entry in docs/DECISIONS.md (see decision_entry_must_say in the package)"]),
            "nothing_was_written_to_the_remote": True}


def stamp(root: Path, obs: dict, remote: str) -> dict:
    """An observation as committed: when, where from, and a digest of the refs in place of
    the list (the list is the remote's and changes with every push of any branch)."""
    refs = obs.pop("refs", None)
    head = {"observed_at_utc": dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "observed_at_utc_note": "the clock of the machine that ran the check; an observation, not evidence "
                                    "about the registration",
            "remote": remote_slug(root, remote), "observed_from_head": _head(root)}
    if refs is not None:
        head["remote_refs"] = {"n": len(refs), "sha256": P.sha256(_canon(refs)),
                               "tags": {k: v for k, v in sorted(refs.items()) if k.startswith("refs/tags/")}}
    return {**{k: obs[k] for k in ("schema", "kind", "tag")}, **head,
            **{k: v for k, v in obs.items() if k not in ("schema", "kind", "tag")}}


def observation_problems(root: Path, rel: str, kind: str, c: dict) -> tuple[dict | None, list[str]]:
    o = _json(root, rel)
    if o is None:
        return None, []
    bad = []
    if o.get("schema") != OBS_SCHEMA or o.get("kind") != kind:
        bad.append("schema or kind is not what this script writes")
    if o.get("recorded_tag_object") != c["tag"]["object"]:
        bad.append("names another tag object than the recorded one")
    want = [i for i, _ in (PREFLIGHT_CHECKS if kind == "preflight" else POSTFLIGHT_CHECKS)]
    got = [r.get("id") for r in o.get("checks", [])]
    if any(i not in want for i in got) or (kind == "preflight" and got != want):
        bad.append("the list of checks is not the one this script runs")
    if kind == "preflight" and o.get("go") != all(r.get("ok") is True for r in o.get("checks", [])):
        bad.append("`go` is not what its checks give")
    if kind == "preflight" and bool(o.get("push_command")) != bool(o.get("go")):
        bad.append("a push command is printed without a go, or a go without one")
    if kind == "postflight" and o.get("ok") != all(r.get("ok") is not False for r in o.get("checks", [])):
        bad.append("`ok` is not what its checks give")
    tags = (o.get("remote_refs") or {}).get("tags")
    if tags is not None:
        rec = _json(root, P.RECORD)
        if tag_state(tags, rec)[0] != o.get("remote_tag_state"):
            bad.append("remote_tag_state is not what the listed tags give")
    if o.get("nothing_was_written_to_the_remote") is not True:
        bad.append("does not carry the statement that nothing was written to the remote")
    return o, [f"{rel}: {b}" for b in bad]


# ----------------------------------------------------------------------- the document
def status(pkg: dict, pre: dict | None, post: dict | None) -> tuple[str, str]:
    on_remote = pkg["remote_as_last_audited"]["tag_present_on_remote"] or (
        post is not None and post.get("remote_tag_state") == "pushed_recorded_object")
    d = pkg["owner_decision"]
    if on_remote:
        return "pushed", "the recorded tag object is on the remote"
    if not d["present"]:
        return "awaiting_owner_decision", "no owner decision is on file and the tag is not on the remote"
    if not d["valid"]:
        return "owner_decision_invalid", "an owner decision file is present and is not valid"
    if d["decision"] == "decline_push":
        return "declined", "the owner declined the push; the limitation stands"
    return "decided_not_pushed", "the owner decided to push and the tag is not on the remote yet"


def _obs_lines(name: str, rel: str, o: dict | None, verdict_key: str) -> list[str]:
    if o is None:
        return [f"- {name}: no observation file (`{rel}`)."]
    out = [(f"- {name} (`{rel}`), observed {o['observed_at_utc']} on the checking machine's clock, remote "
           f"`{o['remote']}`: state of the tag on the remote `{o['remote_tag_state']}`; "
           f"`{verdict_key}`: **{str(o[verdict_key]).lower()}**.")]
    for r in o["checks"]:
        mark = {True: "ok", False: "NO", None: "not checked"}[r["ok"]]
        out.append(f"  - `{r['id']}`: {mark}. {r['detail'].removeprefix('not checked: ')}")
    return out


def render(pkg: dict, pre: dict | None, post: dict | None) -> str:
    r, p, ch, ev = pkg["recorded"], pkg["push"], pkg["chronology"], pkg["evidence"]
    st, st_why = status(pkg, pre, post)
    L = [
        "# prereg-v3: the owner's package",
        "",
        (f"<!-- Generated by scripts/prereg_v3_owner_package.py build --write from {PACKAGE} and the "
        "observation files. Do not edit by hand; `check` compares it. -->"),
        "",
        ("This is for the repository owner. It is one page for one decision: whether the recorded `prereg-v3` "
        "tag object goes to the public remote. Everything on it is read from generated files; the numbers are "
        f"theirs. `{K.RUNBOOK}` is the longer text with the reasons; this page is the choice, the hashes and "
        "the checks. Nothing was pushed, tagged, signed or dated by hand to produce it, and the script behind "
        "it has no command that does any of those."),
        "",
        "## 1. Where it stands",
        "",
        f"Status: **`{st}`** ({st_why}).",
        "",
        f"- Evidence level: `{pkg['evidence_level']}` (levels: {', '.join(f'`{x}`' for x in pkg['evidence_levels'])}).",
        f"- Push verdict: `{p['verdict']}` (one of: {', '.join(f'`{x}`' for x in p['verdicts'])}).",
        (f"- The committed tag audit (`{pkg['remote_as_last_audited']['file']}`) has the tag on the remote: "
        f"{'yes' if pkg['remote_as_last_audited']['tag_present_on_remote'] else 'no'} "
        f"(`{pkg['remote_as_last_audited']['tag_status']}`)."),
        f"- Owner decision (`{pkg['owner_decision']['file']}`): "
        + ("none on file." if not pkg["owner_decision"]["present"] else
           f"`{pkg['owner_decision']['decision']}`." if pkg["owner_decision"]["valid"] else "present and NOT valid."),
    ]
    L += _obs_lines("Last preflight", PREFLIGHT, pre, "go")
    L += _obs_lines("Last postflight", POSTFLIGHT, post, "ok")
    L += [
        "",
        ("A preflight that says no-go for want of an owner decision is the expected state until the owner "
        "writes one. An observation is a reading of the remote on one day by one machine; rerun it."),
        "",
        "## 2. Identifiers and hashes",
        "",
        "| What | Value |", "|---|---|",
        f"| recorded tag object | `{r['tag_object']}` |",
        f"| recorded commit | `{r['commit']}` |",
        f"| its tree | `{r['tree']}` |",
        f"| its parent (a root commit) | `{r['parent']}` |",
        f"| `{r['registration_file']}`, SHA-256 | `{r['registration_sha256']}` |",
        f"| `{r['registration_file']}`, git blob | `{r['registration_git_blob']}` |",
        f"| registered contrasts, git blob | `{r['contrasts_git_blob']}` |",
    ]
    L += [f"| design `{k}`, digest | `{v}` |" for k, v in sorted(r["design_sha256"].items())]
    L += [
        f"| findings digest (what an owner decision binds to) | `{p['findings_digest']}` |",
        f"| evidence list, SHA-256 of the `sha256sum` listing | `{ev['listing_sha256']}` |",
        "",
        (f"The tag reaches {pkg['closure']['objects']['commit']} commits and {pkg['closure']['objects']['tree']} "
        f"trees with {pkg['closure']['distinct_files']['files']} distinct files; files of generator-2.2 pools, "
        f"shards, trajectories or episodes among them: "
        f"{pkg['closure']['generator_2_2_measurement_files_in_tagged_history']}."),
        "",
        "## 3. The limitation on order in time",
        "",
        "| Event | Time (UTC) | Whose clock |", "|---|---|---|",
    ]
    L += [f"| {e['event']} | {e['time_utc']} | {e['clock']} |" for e in ch["events"]]
    L += ["", (f"Clocks other than the authors' that are earlier than the measurements: "
              f"{ch['independent_clocks_before_the_measurements']}."), ""]
    L += [f"- {x}" for x in ch["limitation"]]
    L += ["", "Not shown, at this level and at any level a choice below can reach:", ""]
    L += [f"- {x}" for x in pkg["not_shown"]]
    L += ["", "## 4. The choices", ""]
    for x in pkg["choices"]:
        L += [f"### `{x['id']}`: {x['title']}", ""]
        if not x["available"]:
            L += [f"Not available: {x['why_not']}.", ""]
            continue
        if x.get("decision_value"):
            L.append(f"- Value in the decision file: `{x['decision_value']}`.")
        if x.get("needs_waiver_of_gate_findings"):
            L.append("- Needs the owner to accept these findings of the release gates on the tagged history:")
            for f in p["findings"]:
                where = ", ".join(f"`{n}`" for n in f["public_refs"]) or "no public ref"
                L.append(f"  - `{f['path']}`: rule `{f['rule']}`, {f['occurrences']} occurrences of one value "
                         f"(digest prefix `{f['value_digest_prefix']}`); already public on {where}.")
        L += [f"- Adds: {'; '.join(x['adds'])}.", f"- Does not add: {'; '.join(x['does_not_add'])}.",
              f"- Discloses: {x['discloses']}.", f"- Can it be undone: {x['can_it_be_undone']}.", "",
              "Before:", "", "```bash", *x["commands_before"], "```", ""]
        if x["owner_command"]:
            L += ["The owner's own command, which no script here runs:", "", "```bash", x["owner_command"], "```", ""]
        L += ["After:", "", "```bash", *x["commands_after"], "```", ""]
    L += ["Reasons for the verdict, from the closure:", ""]
    L += [f"- {x}." for x in p["reasons"]] or ["- none."]
    L += ["", "## 5. What must not be done", ""]
    L += [f"{i}. {x}" for i, x in enumerate(pkg["forbidden"], 1)]
    L += ["", "## 6. The checks", "",
          "`preflight` exits 0 on go, 2 on no-go. It reads the remote and writes nothing to it.", "",
          "| Preflight check | Passes when |", "|---|---|"]
    L += [f"| `{x['id']}` | {x['what']} |" for x in pkg["preflight_checks"]]
    L += ["", "`postflight` exits 0 unless a check fails. A tag that is absent is a state, not a failure.", "",
          "| Postflight check | Passes when |", "|---|---|"]
    L += [f"| `{x['id']}` | {x['what']} |" for x in pkg["postflight_checks"]]
    L += ["", ("Limits of the checks. They read refs and objects; they cannot tell who ran a command or who wrote "
              "the decision file. A date variable that is unset when preflight runs can be set afterwards; the "
              "recorded object carries its own times and a push does not make a new one, so there is nothing "
              "for such a variable to change in it. Whether a moved branch was a fast-forward is decided from "
              "the commits this clone holds."), "",
          "## 7. The decision entry", "",
          "After either choice, a dated entry in `docs/DECISIONS.md` says:", ""]
    L += [f"- {x}" for x in pkg["decision_entry_must_say"]]
    L += ["", "## 8. The evidence, with hashes", "",
          (f"{ev['n_files']} files, {ev['bytes']} bytes. `bundle --out FILE` writes them into one tar file with "
          "the listing as `MANIFEST.sha256`; `bundle --verify FILE` compares such a file with this list. The "
          f"files under `{K.BLOB_DIR}/` are in the package file and are summed in one row here."), "",
          "| File | Bytes | SHA-256 |", "|---|---|---|"]
    emb = [f for f in ev["files"] if f["path"].startswith(K.BLOB_DIR + "/")]
    L += [f"| `{f['path']}` | {f['bytes']} | `{f['sha256']}` |" for f in ev["files"] if f not in emb]
    if emb:
        dig = P.sha256("".join(f"{f['sha256']}  {f['path']}\n" for f in emb).encode())
        L.append(f"| `{K.BLOB_DIR}/` ({len(emb)} files; SHA-256 of their listing lines) | "
                 f"{sum(f['bytes'] for f in emb)} | `{dig}` |")
    L += ["", "Not in the list, and why:", ""]
    L += [f"- `{x['path']}`: {x['why']}." for x in ev["not_in_the_list"]]
    return "\n".join(L) + "\n"


def generated(root: Path = ROOT) -> dict[str, str]:
    pkg = build(root)
    return {PACKAGE: json.dumps(pkg, indent=1) + "\n",
            DOC: render(pkg, _json(root, PREFLIGHT), _json(root, POSTFLIGHT))}


def problems(root: Path = ROOT) -> list[str]:
    c = _json(root, K.CLOSURE)
    if c is None or _json(root, P.RECORD) is None:
        return [f"{K.CLOSURE} or {P.RECORD}: missing"]
    out = []
    pre, pb = observation_problems(root, PREFLIGHT, "preflight", c)
    post, qb = observation_problems(root, POSTFLIGHT, "postflight", c)
    out += pb + qb
    if pb or qb:
        return out
    for rel, body in generated(root).items():
        f = root / rel
        if not f.is_file():
            out.append(f"{rel}: missing (run build --write)")
        elif f.read_text() != body:
            out.append(f"{rel}: stale (run build --write)")
    pkg = build(root)
    if pkg["evidence"]["missing"]:
        out.append(f"{PACKAGE}: evidence files missing: {', '.join(pkg['evidence']['missing'])}")
    if pkg["push"]["verdict"] != pkg["push"]["verdict_in_closure_file"]:
        out.append(f"{K.CLOSURE}: the push verdict in the file is not what its findings give")
    d, db = decision_problems(root, c)
    out += db
    pushing = d is not None and not db and d["decision"] != "decline_push"
    states = [("the tag audit", pkg["remote_as_last_audited"]["tag_present_on_remote"] is True),
              (POSTFLIGHT, post is not None and post.get("remote_tag_state") == "pushed_recorded_object")]
    for who, on in states:
        if on and not pushing:
            out.append(f"{who} has {TAG} on the remote and {DECISION} holds no valid decision to push: a push "
                       "without the owner's decision on file")
    for o, rel in ((pre, PREFLIGHT), (post, POSTFLIGHT)):
        if o is not None and o.get("remote_tag_state") == "another_object_under_the_name":
            out.append(f"{rel}: a tag named {TAG} that is not the recorded object was seen on the remote")
    if pre is not None and pre.get("go") and not pushing:
        out.append(f"{PREFLIGHT}: says go and {DECISION} holds no valid decision to push")
    out += P.wording_problems(root, [DOC])
    return out


# ----------------------------------------------------------------------------- bundle
def bundle_bytes(root: Path = ROOT) -> bytes:
    pkg = build(root)
    rows = pkg["evidence"]["files"]
    listing = "".join(f"{r['sha256']}  {r['path']}\n" for r in rows).encode()
    members = [(r["path"], (root / r["path"]).read_bytes()) for r in rows]
    members += [("MANIFEST.sha256", listing), (PACKAGE, (json.dumps(pkg, indent=1) + "\n").encode())]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for name, data in sorted(members):
            ti = tarfile.TarInfo(f"prereg-v3-evidence/{name}")
            ti.size, ti.mtime, ti.mode, ti.uid, ti.gid, ti.uname, ti.gname = len(data), 0, 0o644, 0, 0, "", ""
            tar.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def bundle_problems(data: bytes, root: Path = ROOT) -> list[str]:
    pkg = _json(root, PACKAGE)
    want = {r["path"]: r["sha256"] for r in pkg["evidence"]["files"]}
    got = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r") as tar:
        for m in tar.getmembers():
            if m.isfile():
                got[m.name.removeprefix("prereg-v3-evidence/")] = tar.extractfile(m).read()
    out = [f"{p}: not in the bundle" for p in want if p not in got]
    out += [f"{p}: SHA-256 differs from the package" for p in want if p in got and P.sha256(got[p]) != want[p]]
    out += [f"{p}: in the bundle and not in the package" for p in got if p not in want
            and p not in ("MANIFEST.sha256", PACKAGE)]
    if "MANIFEST.sha256" not in got or P.sha256(got["MANIFEST.sha256"]) != pkg["evidence"]["listing_sha256"]:
        out.append("MANIFEST.sha256: missing or not the listing the package names")
    return out


# --------------------------------------------------------------------------- commands
def _print(obs: dict, key: str) -> None:
    for r in obs["checks"]:
        mark = {True: "ok  ", False: "NO  ", None: "--  "}[r["ok"]]
        print(f"  {mark}{r['id']}: {r['detail']}")
    print(f"state of {REF} on the remote: {obs['remote_tag_state']}")
    print(f"{obs['kind']}: {key} = {str(obs[key]).lower()}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--write", action="store_true")
    sub.add_parser("check")
    t = sub.add_parser("decision-template")
    t.add_argument("--decision", required=True, choices=DECISIONS)
    pf = sub.add_parser("preflight")
    pf.add_argument("--remote", default="origin")
    pf.add_argument("--source", help="the repository the push would be made from (default: rebuild one)")
    pf.add_argument("--rebuild-into", help="rebuild the tag into this empty directory and keep it")
    pf.add_argument("--snapshot", help="write the remote's refs here, for postflight --before")
    pf.add_argument("--write", action="store_true", help=f"write {PREFLIGHT}")
    qf = sub.add_parser("postflight")
    qf.add_argument("--remote", default="origin")
    qf.add_argument("--before", help="the refs snapshot preflight wrote")
    qf.add_argument("--no-fetch", action="store_true")
    qf.add_argument("--write", action="store_true", help=f"write {POSTFLIGHT}")
    bu = sub.add_parser("bundle")
    g = bu.add_mutually_exclusive_group(required=True)
    g.add_argument("--out")
    g.add_argument("--verify")
    a = ap.parse_args(argv)

    if a.cmd == "build":
        gen = generated(ROOT)
        pkg = json.loads(gen[PACKAGE])
        st, why = status(pkg, _json(ROOT, PREFLIGHT), _json(ROOT, POSTFLIGHT))
        print(f"{TAG}: evidence level {pkg['evidence_level']}; push verdict {pkg['push']['verdict']}; "
              f"status {st} ({why}); {pkg['evidence']['n_files']} evidence files, listing "
              f"{pkg['evidence']['listing_sha256'][:16]}")
        if a.write:
            for rel, body in gen.items():
                (ROOT / rel).write_text(body)
            print(f"wrote {PACKAGE} and {DOC}")
        return 0
    if a.cmd == "check":
        bad = problems(ROOT)
        for x in bad:
            print("FAIL", x)
        print("prereg-v3 owner package:", "FAIL" if bad else "ok")
        return 1 if bad else 0
    if a.cmd == "decision-template":
        c = _json(ROOT, K.CLOSURE)
        if a.decision != "decline_push" and PUSH_DECISIONS.get(c["push"]["verdict"]) != a.decision:
            print(f"refusing: {a.decision} does not fit the verdict in force ({c['push']['verdict']})",
                  file=sys.stderr)
            return 1
        print(json.dumps(decision_template(c, a.decision), indent=1))
        return 0
    if a.cmd == "preflight":
        obs = preflight(ROOT, a.remote, Path(a.source).resolve() if a.source else None,
                        Path(a.rebuild_into).resolve() if a.rebuild_into else None)
        _print(obs, "go")
        if a.snapshot and obs["refs"] is not None:
            Path(a.snapshot).write_text(json.dumps(obs["refs"], indent=1, sort_keys=True) + "\n")
            print(f"wrote the remote's refs to {a.snapshot}")
        if obs["go"]:
            print("nothing was pushed. The owner's command:")
            print("  " + obs["push_command"])
        else:
            print("NO-GO. Nothing was pushed and no push command is printed.")
        if a.write:
            (ROOT / PREFLIGHT).write_text(json.dumps(stamp(ROOT, obs, a.remote), indent=1) + "\n")
            print(f"wrote {PREFLIGHT}; run build --write")
        return 0 if obs["go"] else 2
    if a.cmd == "postflight":
        before = json.loads(Path(a.before).read_text()) if a.before else None
        obs = postflight(ROOT, a.remote, before, fetch=not a.no_fetch)
        _print(obs, "ok")
        for x in obs["follow_up"]:
            print("  next:", x)
        if a.write:
            (ROOT / POSTFLIGHT).write_text(json.dumps(stamp(ROOT, obs, a.remote), indent=1) + "\n")
            print(f"wrote {POSTFLIGHT}; run build --write")
        return 0 if obs["ok"] else 1
    if a.out:
        Path(a.out).write_bytes(bundle_bytes(ROOT))
        print(f"wrote {a.out}: sha256 {hashlib.sha256(Path(a.out).read_bytes()).hexdigest()}")
        return 0
    bad = bundle_problems(Path(a.verify).read_bytes(), ROOT)
    for x in bad:
        print("FAIL", x)
    print("prereg-v3 evidence bundle:", "FAIL" if bad else "ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
