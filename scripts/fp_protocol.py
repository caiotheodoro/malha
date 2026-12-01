"""The machine side of the false-positive blind review, closed: what is issued and may not
move, what each person is handed, a dry run of every step, and the record that closes a
finished review. It asks nobody anything and produces no verdict.

    uv run python scripts/fp_protocol.py                      # write results/v22/fp_audit/protocol/
    uv run python scripts/fp_protocol.py --check              # fail if a committed file is stale
    uv run python scripts/fp_protocol.py dry-run [--check]    # every step in a temporary directory
    uv run python scripts/fp_protocol.py packet --role first|second --pool <scratch> --out <dir>
    uv run python scripts/fp_protocol.py packet-verify --role first|second --packet <dir>
    uv run python scripts/fp_protocol.py close --a <id> [--b <id2>]
    uv run python scripts/fp_protocol.py verify               # where the review stands; fails on a broken order

docs/DECISIONS.md D116. The pieces a review needs exist since D064, D071, D082, D092 and
D102: sheets, evidence, the review loop, the intake check, the blind view, the lock and the
reconciliation check. Four things were not held by a program.

1. **Nothing said which bytes a review is about.** `ISSUED_PIN.json` records the SHA-256
   and the git blob id of every issued file (sheets, key, population, evidence, practice
   set, checklists, blind view, live image record). The build refuses to move a pin; only
   `--reissue <decision>` does, and it keeps the old pin in the file. The key is hashed as
   bytes and never parsed here.
2. **A reviewer could not show that the packet they read is the packet.** The pages of a
   packet are a function of committed files, and the scan images have recorded hashes, so
   the expected content of each role's packet is known without regenerating a world.
   `PROTOCOL_MANIFEST.json` holds one digest per role; `packet-verify` recomputes it from
   a local packet. A second rater's packet holds the reliability items only.
3. **The steps were tested one at a time.** `dry-run` takes two placeholder raters through
   review, attestation, origin guess, intake, lock, worksheet, reconciliation check,
   closure and the estimator, in a temporary directory, and tries what each gate must
   refuse. The codes are drawn from a hash of a fixed string and the item id. They are not
   judgments and none is written to `DRY_RUN.json`, which records which steps completed
   and which attempts were refused. The intake checker rejects the dry-run rater ids in
   the repository's verdict directory.
4. **Nothing closed a review.** `close` writes one record per rater pair (or per single
   rater) with the hash of every file the review produced, after rechecking each gate. It
   is never rewritten. `verify` fails when the committed estimate holds verdicts that no
   closure covers, so an estimate cannot precede the origin guesses and the lock.

Nobody has judged anything: `verify` prints `not_started`.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import importlib.util
import io
import json
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_protocol.py"
SCHEMA = "malha-v22-fp-protocol-1"
DECISION = "D116"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/protocol"
PIN = f"{OUT_DIR}/ISSUED_PIN.json"
MANIFEST = f"{OUT_DIR}/PROTOCOL_MANIFEST.json"
DRY_RUN = f"{OUT_DIR}/DRY_RUN.json"

# The commit the pin was taken at: the wave-5 integrated head, where every issued file below
# already had the bytes pinned here (tests/test_v22_fp_protocol.py compares with `git
# ls-tree` wherever that commit is in the clone).
PINNED_AT_COMMIT = "63b2218015b03542151aa6bbfb99f6e7f34398f3"

# Issued: what a review is about. A change to any of these after a reviewer has started
# makes the sheets filed before and after it sheets about different things.
ISSUED_FILES = [
    "results/v22/fp_audit/sheets/sheet_primary.csv",
    "results/v22/fp_audit/sheets/sheet_reliability.csv",
    "results/v22/fp_audit/sheets/key.csv",
    "results/v22/fp_audit/fp_population.jsonl",
    "results/v22/fp_audit/evidence/evidence.jsonl",
    "results/v22/fp_audit/evidence/EVIDENCE_MANIFEST.json",
    "results/v22/fp_audit/evidence/INDEX.md",
    "results/v22/fp_audit/rehearsal/REHEARSAL_MANIFEST.json",
    "results/v22/fp_audit/rehearsal/evidence.jsonl",
    "results/v22/fp_audit/rehearsal/sheet_rehearsal.csv",
    "results/v22/fp_audit/instrument/checklists.jsonl",
    "results/v22/fp_audit/instrument/LIVE_IMAGE_CHECK.json",
    "results/v22/fp_audit/blind_view/sheet_primary.csv",
    "results/v22/fp_audit/blind_view/sheet_reliability.csv",
    "results/v22/fp_audit/blind_view/sheet_rehearsal.csv",
    "results/v22/fp_audit/blind_view/BLIND_VIEW_MANIFEST.json",
]
ISSUED_TREES = ["results/v22/fp_audit/evidence/sheets", "results/v22/fp_audit/rehearsal/sheets"]

# In force: the programs and pages that say how a review is done. They may change; the
# protocol hash changes with them and a closure records the hash it was closed under.
INSTRUMENT_FILES = [
    "scripts/build_v22_fp_audit.py", "scripts/build_v22_fp_evidence.py",
    "scripts/build_v22_fp_rehearsal.py", "scripts/check_v22_fp_verdicts.py",
    "scripts/fp_review.py", "scripts/fp_blind_view.py", "scripts/fp_blinding_audit.py",
    "scripts/fp_blind_view_audit.py", SCRIPT,
    "docs/FP_AUDIT.md", "docs/FP_AUDIT_REVIEWER.md", "docs/FP_AUDIT_INSTRUMENT.md",
]
ROLES = ["first", "second", "adjudicator", "coordinator"]
PACKET_ROLES = {"first": "primary", "second": "reliability"}
PACKET_FILE = "PACKET_MANIFEST.json"

# The dry run. Ids, dates and the note are placeholders that cannot be taken for a review.
DRY_A, DRY_B, DRY_C = "dryrun_first", "dryrun_second", "dryrun_third"
DRY_SEED = "malha-fp-protocol-dry-run-1"
DRY_NOTE = "DRY RUN placeholder written by scripts/fp_protocol.py; not a verdict"
DRY_DATES = {"review": "2000-01-01", "attest": "2000-01-02", "lock": "2000-01-03",
             "resolve": "2000-01-04", "close": "2000-01-05"}
DRY_ASSISTANCE = ("DRY RUN: every answer in this file was produced by scripts/fp_protocol.py; "
                  "no person judged anything")


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def git_blob(b: bytes) -> str:
    """The id git gives these bytes, so a pin can be compared with `git ls-tree -r <commit>`."""
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def digest(pairs: dict[str, str]) -> str:
    """One hash for a set of files: SHA-256 over `<path>  <sha256>` lines in path order."""
    return sha256_bytes("".join(f"{k}  {v}\n" for k, v in sorted(pairs.items())).encode())


# ---------------------------------------------------------------------------
# 1. the pin: issued files do not move
# ---------------------------------------------------------------------------
def issued_now(root: Path = REPO) -> dict:
    files = {}
    for rel in ISSUED_FILES:
        b = (root / rel).read_bytes()
        files[rel] = {"sha256": sha256_bytes(b), "git_blob": git_blob(b), "n_bytes": len(b)}
    trees = {}
    for rel in ISSUED_TREES:
        inside = {str(p.relative_to(root / rel)): sha256_file(p)
                  for p in sorted((root / rel).rglob("*")) if p.is_file()}
        trees[rel] = {"n_files": len(inside), "sha256_of_listing": digest(inside)}
    return {"files": files, "trees": trees}


def pin_problems(pin: dict, now: dict | None = None) -> list[str]:
    now = issued_now() if now is None else now
    out = []
    for kind, what in (("files", "sha256"), ("trees", "sha256_of_listing")):
        for rel in sorted(set(pin[kind]) | set(now[kind])):
            a, b = pin[kind].get(rel), now[kind].get(rel)
            if a is None or b is None:
                out.append(f"{rel}: {'not pinned' if a is None else 'pinned and now absent'}")
            elif a[what] != b[what]:
                out.append(f"{rel}: differs from the pin")
    return out


def build_pin(reissue: str | None = None, reason: str | None = None) -> tuple[str, list[str]]:
    """The pin file's text. An existing pin is kept byte for byte unless `reissue` names the
    DECISIONS entry that authorises moving it; the pin it replaces stays in `history`."""
    path, now = REPO / PIN, issued_now()
    if path.is_file():
        old = json.loads(path.read_text())
        moved = pin_problems(old, now)
        if not moved:
            return path.read_text(), []
        if not reissue:
            return path.read_text(), moved
        if not re.fullmatch(r"D\d{3,}", reissue) or not (reason or "").strip():
            raise SystemExit("--reissue needs a DECISIONS entry (D###) and --reason")
        C = _load("check_v22_fp_verdicts")
        history = old["history"] + [{
            "replaced_by": reissue, "reason": reason.strip(), "moved": moved,
            "n_sheets_filed_when_replaced": len(list(C.VERDICTS.glob("*.csv"))),
            "pin_sha256": old["pin_sha256"], "files": old["files"], "trees": old["trees"]}]
        decision, at = reissue, None
    else:
        history, decision, at = [], DECISION, PINNED_AT_COMMIT
    return _dump({
        "schema": SCHEMA, "generated_by": SCRIPT, "kind": "issued_pin", "status": "post_hoc",
        "decision": decision,
        "evidential_status": ("hashes of the files a hand review is about. It holds no "
                              "verdict and is not a result about any arm"),
        "what": ("SHA-256 and git blob id of every issued file of the false-positive audit, "
                 "and one hash per directory of evidence sheets. scripts/fp_protocol.py does "
                 "not rewrite an entry that differs; --reissue <decision> does, and keeps "
                 "the entry it replaces under `history`"),
        "pinned_at_commit": at,
        "pinned_at_commit_note": (
            "every file has, at that commit, the git blob id listed here; compare with "
            "`git ls-tree -r <commit>`" if at else
            "reissued: see `decision`; compare the blob ids with the commit of that entry"),
        "key_is_hashed_not_read": "sheets/key.csv and fp_population.jsonl are hashed as bytes",
        "files": now["files"], "trees": now["trees"],
        "pin_sha256": sha256_bytes(_dump({"files": now["files"], "trees": now["trees"]}).encode()),
        "history": history,
    }), []


# ---------------------------------------------------------------------------
# 2. roles: who does what, in which order, and what each is handed
# ---------------------------------------------------------------------------
# (id, role, what, command, writes, the gate a program holds before or at this step)
STEPS = [
    ("S01", "coordinator", "Check that the instrument is the committed one",
     "make fp-protocol-check fp-readiness fp-blind-view",
     "nothing", "issued pin, readiness, blind view; any failure stops the review"),
    ("S02", "coordinator", "Regenerate the worlds and build each rater's packet",
     ("scripts/build_v22_fp_evidence.py --pool <scratch> --check; "
     "scripts/fp_protocol.py packet --role <role> --pool <scratch> --out <dir>"),
     "a local packet per rater (not committed)",
     ("a world that does not reproduce stops the build; the packet is checked against the "
     "digest in PROTOCOL_MANIFEST.json")),
    ("S03", "first, second", "Verify the packet you were handed",
     "scripts/fp_protocol.py packet-verify --role <role> --packet <dir>",
     "nothing", "fails if a page, an image or the handout is not the expected one"),
    ("S04", "first, second", "Practise on items outside the sample",
     "scripts/fp_review.py rehearse --pool <scratch>",
     "a local log (gitignored)", "no verdict is asked; an answer holding a code is refused"),
    ("S05", "first", "Judge the primary sheet",
     "scripts/fp_review.py review --auditor <id> --pool <scratch>",
     "verdicts/<id>.csv, <id>.session.jsonl",
     "needs a terminal; refuses a model or program name; no default code"),
    ("S06", "second", "Judge the reliability sheet without seeing the first rater's",
     "scripts/fp_review.py review --auditor <id2> --sheet reliability --pool <scratch>",
     "verdicts/<id2>.csv, <id2>.session.jsonl", "as S05; `status` prints counts only"),
    ("S07", "first, second", "Sign the attestation",
     "scripts/fp_review.py attest --auditor <id>",
     "verdicts/<id>.attest.json", "an unanswered attestation is an intake error"),
    ("S08", "first, second", "Say which origin you believed each claim had",
     "scripts/fp_blinding_audit.py guess --auditor <id>",
     "blinding/<id>.origin_guess.csv", "refused before the attestation and after a lock"),
    ("S09", "coordinator", "Intake check",
     "scripts/check_v22_fp_verdicts.py --strict",
     "nothing", "errors make a sheet unusable; warnings are questions for the rater"),
    ("S10", "coordinator", "Freeze the independent sheets and guesses",
     "scripts/fp_review.py reconcile lock --a <id> --b <id2>",
     "reconciliation/<id>__<id2>.lock.json",
     "refuses intake errors, a missing guess, incomplete coverage; never rewritten"),
    ("S11", "first, second, adjudicator", "Discuss the disagreements",
     "scripts/fp_review.py reconcile open --a <id> --b <id2>; fill the worksheet",
     "reconciliation/<id>__<id2>.worksheet.csv",
     "only after the lock; the independent sheets are not edited"),
    ("S12", "coordinator", "Check the reconciliation",
     "scripts/fp_review.py reconcile check --a <id> --b <id2>",
     "reconciliation/<id>__<id2>.reconciliation.json",
     "fails if a sheet or a guess changed after the lock, or a resolution is one rater's"),
    ("S13", "coordinator", "Close the review",
     "scripts/fp_protocol.py close --a <id> --b <id2>",
     "reconciliation/<id>__<id2>.closure.json",
     "rechecks S01 and S09 to S12; records the hash of every file; never rewritten"),
    ("S14", "coordinator", "Estimate",
     ("scripts/build_v22_fp_audit.py; scripts/fp_blinding_audit.py; "
     "scripts/fp_blind_view_audit.py; scripts/fp_protocol.py verify"),
     "fp_audit.json, REPORT.md, the two blinding reports",
     "`verify` fails if the committed estimate holds verdicts no closure covers"),
]

_COMMON = """\
This page is generated by `scripts/fp_protocol.py` (docs/DECISIONS.md {decision}). It lists
your steps in order. It gives no rule for judging: those are in
`docs/FP_AUDIT_REVIEWER.md`, which you read first. Nobody has judged anything yet.

Run every command from the repository root as `uv run python <command>`.
"""
_RATER_RULES = """\
## What you do not do

- Do not open `results/v22/fp_audit/sheets/key.csv`, `fp_population.jsonl`, a world's
  `defects.json`, `truth/` or `world.json` before the coordinator tells you the review is
  closed. If you did, keep going and say so when you attest.
- Do not read a claim in a CSV or in the committed evidence sheets. Read it in the review
  tool or in your packet. If you did, answer yes to the last attestation question.
- Do not run the estimator (`scripts/build_v22_fp_audit.py`), `make fp-blinding` or
  `make fp-blind-view-audit`, and do not read `results/v22/fp_audit/REPORT.md` again,
  between your first verdict and the closure. They print results by experimental cell.
- Do not discuss an item with the other rater, or look at their files, before the
  coordinator tells you the sheets are locked. `scripts/fp_review.py status` prints
  counts only and you may run it.
- Do not ask a model to judge, summarise or pre-screen an item. If a model was used for
  anything, say what when you attest.
- Do not change a verdict to make a warning go away. A warning is a question; a note is
  an answer.
"""
_HANDOUTS = {
    "first": ("First rater", "You judge every item of the primary sheet.", [
        ("S03", "Check the packet the coordinator gave you. Stop if it fails."),
        ("S04", "Practise. The practice items are not in the sample and no verdict is asked."),
        ("S05", "Judge, in the issued order. `q` stops and a later run resumes."),
        ("S07", "Sign the attestation after your last verdict."),
        ("S08", ("Answer the origin question for each item. Answer what you believed while "
                "judging and look nothing up. Do this before you talk to the other rater.")),
        ("S11", ("After the coordinator says the sheets are locked: go through the "
                "disagreements with the second rater and fill the worksheet together. Your "
                "own sheet stays as it is.")),
    ]),
    "second": ("Second rater", ("You judge the reliability sheet, a part of the primary one, "
               "without seeing the first rater's verdicts."), [
        ("S03", "Check the packet the coordinator gave you. It holds your items only."),
        ("S04", "Practise. The practice items are not in the sample and no verdict is asked."),
        ("S06", "Judge, in the issued order. `q` stops and a later run resumes."),
        ("S07", "Sign the attestation after your last verdict."),
        ("S08", ("Answer the origin question for each item. Answer what you believed while "
                "judging and look nothing up. Do this before you talk to the first rater.")),
        ("S11", ("After the coordinator says the sheets are locked: go through the "
                "disagreements with the first rater and fill the worksheet together. Your "
                "own sheet stays as it is.")),
    ]),
    "adjudicator": ("Adjudicator", ("A third person who settles a disagreement the two raters "
                    "could not. You are needed only if they ask."), [
        ("S11", ("Read the item in the first rater's packet and both notes on the worksheet. "
                "Enter the resolved code, your id in `resolved_by`, the date and a note. "
                "You judge by the same guide and the same decision order as the raters.")),
    ]),
    "coordinator": ("Coordinator", ("You run the steps a program checks. You judge nothing, "
                    "and you do not tell a rater what the other entered."), [
        ("S01", "Before anyone starts. Stop on any failure."),
        ("S02", "One packet per rater. The second rater's holds the reliability items only."),
        ("S09", "When both attestations and both guess files exist."),
        ("S10", "Before the raters talk. Then tell them the sheets are locked."),
        ("S12", "When the worksheet is filled. An item may stay unresolved."),
        ("S13", "Then tell the raters the review is closed."),
        ("S14", "Only after the closure."),
    ]),
}
_ADJ_RULES = """\
## What you do not do

- Do not open the key, the population file or a world's truth files.
- Do not edit either rater's sheet. Your code goes on the worksheet only.
- Do not resolve an item by asking a model.
- You may leave an item unresolved; the check reports it and that is not an error.
"""
_COORD_RULES = """\
## What you do not do

- Do not run S14 before S13. The estimate reads every sheet under `verdicts/` and prints
  results by experimental cell; a rater who sees it before guessing is no longer blind.
- Do not edit a sheet, an attestation, a guess file or a lock. If a rater must correct a
  verdict before the lock, they do it with `review --item <n>`, which logs the revision.
- Do not commit a packet, a practice log or anything from a dry run.
- With one rater there is no lock and no worksheet: run `close --a <id>` after S09, and
  say in the report that there is no agreement statistic.
"""


def handout(role: str) -> str:
    title, lead, steps = _HANDOUTS[role]
    by_id = {s[0]: s for s in STEPS}
    L = [f"# {title}: the false-positive hand review", "", lead, "",
         _COMMON.format(decision=DECISION), "## Your steps", ""]
    for n, (sid, text) in enumerate(steps, 1):
        cmds = [c.strip() for c in by_id[sid][3].split(";")]
        L += [f"{n}. **{by_id[sid][2]}** ({sid}). {text}", ""]
        L += [f"   - `{c}`" if c.split()[0].startswith(("scripts/", "make")) else f"   - {c}"
              for c in cmds]
        L += [""]
    L += [{"first": _RATER_RULES, "second": _RATER_RULES, "adjudicator": _ADJ_RULES,
           "coordinator": _COORD_RULES}[role]]
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 3. packets: one per rater, checkable without the worlds
# ---------------------------------------------------------------------------
def role_evidence(role: str) -> list[dict]:
    E = _load("build_v22_fp_evidence")
    C = _load("check_v22_fp_verdicts")
    want = set(C.issued_sheets()[PACKET_ROLES[role]]["order"])
    evs = [json.loads(x) for x in (FP / "evidence" / "evidence.jsonl").read_text().splitlines()]
    out = [e for e in evs if e["fp_id"] in want]
    if {e["fp_id"] for e in out} != want:
        raise SystemExit(f"{role}: an item of the sheet has no evidence record; run readiness")
    return sorted(out, key=lambda e: E.sheet_name(e))


def _scan_dst(ev: dict, rel: str) -> str:
    return f"scans/{ev['pool']}_{ev['noise']}_seed{ev['seed']}/{Path(rel).name}"


def _write_pages(out: Path, pool: Path, role: str) -> int:
    E = _load("build_v22_fp_evidence")
    V = _load("fp_blind_view")
    evs = role_evidence(role)
    pages = V.shown_sheets("sample")
    files = {f"{E.OUT_DIR}/sheets/{E.sheet_name(e)}": pages[E.sheet_name(e)] for e in evs}
    n = E.write_packet(out, pool, evs, files)
    (out / "HANDOUT.md").write_text(handout(role))
    return n


def expected_packet(role: str) -> dict[str, str]:
    """relative path -> SHA-256 of every file a role's packet must hold, computed from
    committed files only. Pages are rendered by the packet writer itself against stand-in
    image files; an image's expected hash is the one the evidence recorded."""
    R = _load("fp_review")
    E = _load("build_v22_fp_evidence")
    evs = role_evidence(role)
    with tempfile.TemporaryDirectory() as td:
        pool, out = Path(td) / "pool", Path(td) / "packet"
        for e in evs:
            for im in R.images_of(e):
                p = E.world_dir(pool, e["pool"], e["noise"], int(e["seed"])) / im["file"]
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"")
        _write_pages(out, pool, role)
        want = {str(p.relative_to(out)): sha256_file(p) for p in sorted(out.rglob("*"))
                if p.is_file() and p.suffix != ".png"}
    for e in evs:
        for im in R.images_of(e):
            dst = _scan_dst(e, im["file"])
            if want.setdefault(dst, im["sha256"]) != im["sha256"]:
                raise SystemExit(f"{dst}: two evidence records name different images")
    return want


def packet_summary(role: str) -> dict:
    want = expected_packet(role)
    pages = {k: v for k, v in want.items() if k.endswith(".html") and k != "index.html"}
    scans = {k: v for k, v in want.items() if k.startswith("scans/")}
    return {"sheet": PACKET_ROLES[role], "n_pages": len(pages), "n_scan_images": len(scans),
            "n_files": len(want), "sha256_of_listing": digest(want),
            "pages_sha256_of_listing": digest(pages), "scans_sha256_of_listing": digest(scans),
            "handout_sha256": want["HANDOUT.md"], "index_sha256": want["index.html"]}


def write_packet(role: str, pool: Path, out: Path) -> dict:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; a packet is written to a new directory")
    n = _write_pages(out, pool, role)
    files = {str(p.relative_to(out)): sha256_file(p) for p in sorted(out.rglob("*")) if p.is_file()}
    (out / PACKET_FILE).write_text(_dump({
        "schema": SCHEMA, "kind": "role_packet", "role": role, "sheet": PACKET_ROLES[role],
        "view": _load("fp_blind_view").VIEW, "protocol_sha256": protocol_sha256(),
        "n_scan_images_copied": n, "sha256_of_listing": digest(files), "files": files,
        "note": "local reading copy; not evidence, not committed, holds no verdict"}))
    return packet_verify(role, out)


def packet_verify(role: str, packet: Path) -> dict:
    R = _load("fp_review")
    V = _load("fp_blind_view")
    want = expected_packet(role)
    have = {str(p.relative_to(packet)): p for p in sorted(packet.rglob("*"))
            if p.is_file() and p.name != PACKET_FILE} if packet.is_dir() else {}
    missing = sorted(set(want) - set(have))
    extra = sorted(set(have) - set(want))
    differs = sorted(k for k in set(want) & set(have) if sha256_file(have[k]) != want[k])
    forbidden = sorted(k for k, p in have.items()
                       if p.name in R.PACKET_FORBIDDEN or "truth" in p.parts)
    toks = [t.casefold() for t in R._arm_tokens()]
    wrapper, names = [], []
    for k, p in have.items():
        if p.suffix in (".html", ".md"):
            text = html.unescape(p.read_text())
            if V.scan(text):
                wrapper.append(k)
            if any(t in text.casefold() for t in toks):
                names.append(k)
    rec = packet / PACKET_FILE
    stated = json.loads(rec.read_text()).get("role") if rec.is_file() else None
    ok = not (missing or extra or differs or forbidden or wrapper or names) and stated in (None, role)
    return {"role": role, "sheet": PACKET_ROLES[role], "n_files_expected": len(want),
            "n_files_present": len(have), "files_missing": missing, "files_not_expected": extra,
            "files_differing": differs, "forbidden_files": forbidden,
            "files_with_a_wrapper_word": wrapper, "files_naming_an_arm_or_model": names,
            "packet_says_role": stated,
            "sha256_of_listing": digest({k: sha256_file(p) for k, p in have.items()}),
            "sha256_of_listing_expected": digest(want), "ok": ok}


# ---------------------------------------------------------------------------
# the committed protocol files
# ---------------------------------------------------------------------------
def instrument_now(handouts: dict[str, str]) -> dict[str, str]:
    out = {rel: sha256_file(REPO / rel) for rel in INSTRUMENT_FILES}
    out.update({f"{OUT_DIR}/HANDOUT_{r}.md": sha256_bytes(t.encode()) for r, t in handouts.items()})
    return dict(sorted(out.items()))


def protocol_sha256() -> str:
    """One hash for the protocol in force: the issued files as they are now and the
    instrument. Computed from the working tree, not read from the manifest."""
    now = issued_now()
    return sha256_bytes(_dump({"issued": {"files": now["files"], "trees": now["trees"]},
                               "instrument": instrument_now({r: handout(r) for r in ROLES})}
                              ).encode())


def readme_md(man: dict) -> str:
    L = ["# The review protocol, machine side (" + DECISION + ")", "",
         ("Generated by `scripts/fp_protocol.py`. Nobody has judged anything; this directory "
         "holds no verdict, no guess and no reviewer's file."), "",
         "| file | what |", "|---|---|",
         ("| `ISSUED_PIN.json` | SHA-256 and git blob id of every issued file; not rewritten "
         "when one differs |"),
         ("| `PROTOCOL_MANIFEST.json` | the pin's hash, the instrument's hashes, the steps, "
         "one digest per rater packet, and the hash of all of it |"),
         "| `HANDOUT_<role>.md` | each person's steps in order and what they must not do |",
         ("| `DRY_RUN.json`, `DRY_RUN.md` | every step run by a program on placeholder codes "
         "in a temporary directory, and what each gate refused |"), "",
         (f"Protocol hash: `{man['protocol_sha256']}`. A closure record states the hash it "
         "was closed under."), "",
         "## Steps", "", "| | who | step | command | writes | held by a program |",
         "|---|---|---|---|---|---|"]
    for s in man["steps"]:
        cmd = "<br>".join(f"`{c.strip()}`" if c.strip().split()[0].startswith(("scripts/", "make"))
                          else c.strip() for c in s["command"].split(";"))
        L.append(f"| {s['id']} | {s['who']} | {s['what']} | {cmd} | {s['writes']} | {s['gate']} |")
    L += ["", "## Packets", "",
          "| role | sheet | pages | scan images | digest of the expected file listing |",
          "|---|---|---|---|---|"]
    for r, p in man["packets"].items():
        L.append(f"| {r} | {p['sheet']} | {p['n_pages']} | {p['n_scan_images']} | "
                 f"`{p['sha256_of_listing']}` |")
    L += ["", ("The digest is over `<path>  <sha256>` lines of every file but "
          f"`{PACKET_FILE}`. It is computed from committed files: a page is the evidence "
          "sheet in the blind view, an image's hash is the one the evidence recorded. No "
          "per-page hash is written (D102: a list of changed pages would be a list of "
          "origins)."), "",
          "## Limits", "",
          "- A pin shows that a file changed. It does not show who read what.",
          ("- The packet digest shows a packet holds the expected bytes. Whether a rater read "
          "only the packet is the rater's statement in the attestation."),
          ("- The dry run shows the steps connect and the gates refuse what they should. Its "
          "codes come from a hash; it says nothing about any claim and nothing about how the "
          "instrument works in a person's hands."),
          ("- `close` and `verify` hold an order between files. They cannot tell whether the "
          "raters talked before the lock."), ""]
    return "\n".join(L)


def build(reissue: str | None = None, reason: str | None = None) -> tuple[dict[str, str], list[str]]:
    pin_text, moved = build_pin(reissue, reason)
    handouts = {r: handout(r) for r in ROLES}
    V = _load("fp_blind_view")
    problems = [f"issued file moved: {m}" for m in moved]
    problems += [f"HANDOUT_{r}.md carries a wrapper word" for r, t in handouts.items() if V.scan(t)]
    man = {
        "schema": SCHEMA, "generated_by": SCRIPT, "kind": "protocol_manifest",
        "status": "post_hoc", "decision": DECISION,
        "evidential_status": ("a description of the review procedure and the hashes it rests "
                              "on. It holds no verdict and is not a result about any arm"),
        "issued_pin": {"file": PIN, "pin_sha256": json.loads(pin_text)["pin_sha256"]},
        "instrument": instrument_now(handouts),
        "protocol_sha256": protocol_sha256(),
        "view": V.VIEW,
        "roles": ROLES,
        "steps": [dict(zip(("id", "who", "what", "command", "writes", "gate"), s, strict=True))
                  for s in STEPS],
        "packets": {r: packet_summary(r) for r in PACKET_ROLES},
        "not_written": ["a verdict, a guess or a code", "a per-item or per-page hash",
                        "an arm, a category or an origin"],
    }
    files = {PIN: pin_text, MANIFEST: _dump(man), f"{OUT_DIR}/README.md": readme_md(man)}
    files.update({f"{OUT_DIR}/HANDOUT_{r}.md": t for r, t in handouts.items()})
    return files, problems


# ---------------------------------------------------------------------------
# 4. closing a review
# ---------------------------------------------------------------------------
def _closure_name(a: str, b: str | None) -> str:
    return f"{a}__{b}.closure.json" if b else f"{a}.closure.json"


def _review_files(verdicts: Path, recon: Path, guess_dir: Path, a: str, b: str | None) -> dict:
    out = {}
    for who in filter(None, (a, b)):
        out[f"verdicts/{who}.csv"] = verdicts / f"{who}.csv"
        out[f"verdicts/{who}.attest.json"] = verdicts / f"{who}.attest.json"
        out[f"verdicts/{who}.session.jsonl"] = verdicts / f"{who}.session.jsonl"
        out[f"blinding/{who}.origin_guess.csv"] = guess_dir / f"{who}.origin_guess.csv"
    if b:
        for ext in ("lock.json", "worksheet.csv", "reconciliation.json"):
            out[f"reconciliation/{a}__{b}.{ext}"] = recon / f"{a}__{b}.{ext}"
    return out


def close(verdicts: Path, a: str, b: str | None, recon: Path, guess_dir: Path,
          today=lambda: dt.date.today().isoformat()) -> Path:
    """Write the closure record of a finished review. Every gate is rechecked first; any
    failure stops and nothing is written. A closure is never rewritten."""
    R = _load("fp_review")
    C = _load("check_v22_fp_verdicts")
    path = recon / _closure_name(a, b)
    if path.exists():
        raise SystemExit(f"{path.name} exists; a closure is not rewritten")
    pin = json.loads((REPO / PIN).read_text())
    moved = pin_problems(pin)
    if moved:
        raise SystemExit("an issued file differs from the pin; the review cannot be closed:\n  "
                         + "\n  ".join(moved))
    rep = C.check_dir(verdicts)
    files = {f["auditor"]: f for f in rep["files"]}
    raters = [w for w in (a, b) if w]
    for who in raters:
        if who not in files:
            raise SystemExit(f"no sheet {who}.csv under {verdicts}")
        if files[who]["errors"]:
            raise SystemExit(f"{who}.csv has {len(files[who]['errors'])} intake errors")
        if not files[who]["n_judged"]:
            raise SystemExit(f"{who}.csv has no judged row")
    others = sorted(set(files) - set(raters))
    paths = _review_files(verdicts, recon, guess_dir, a, b)
    recon_rep = None
    if b:
        recon_rep = R.recon_check(verdicts, a, b, recon, guess_dir)     # needs the lock
        if recon_rep["errors"]:
            raise SystemExit("reconciliation check fails:\n  " + "\n  ".join(recon_rep["errors"]))
        rj = paths[f"reconciliation/{a}__{b}.reconciliation.json"]
        if not rj.is_file() or json.loads(rj.read_text()) != json.loads(_dump(recon_rep)):
            raise SystemExit(f"{rj.name} is missing or not the current result of "
                             "`reconcile check`; run it")
        lk = json.loads(paths[f"reconciliation/{a}__{b}.lock.json"].read_text())
    else:
        locks = [p.name for p in sorted(recon.glob("*.lock.json"))
                 if a in (json.loads(p.read_text()).get(k) for k in ("a", "b"))]
        if locks:
            raise SystemExit(f"{locks[0]} names {a}: close the pair, not one rater")
        lk = None
    per = {}
    for who in raters:
        f = files[who]
        log = paths[f"verdicts/{who}.session.jsonl"]
        seen = {json.loads(x)["fp_id"] for x in log.read_text().splitlines()} if log.is_file() \
            else set()
        guess = paths[f"blinding/{who}.origin_guess.csv"]
        n_guess = len(list(csv.DictReader(guess.open(newline="")))) if guess.is_file() else None
        att = json.loads(paths[f"verdicts/{who}.attest.json"].read_text())
        _cols, rows = C.read_csv(paths[f"verdicts/{who}.csv"])
        last = max(r["date"].strip() for r in rows if r["verdict"].strip())
        if str(att["signed_on"]) < last:
            raise SystemExit(f"{who}: the attestation is dated before the last verdict")
        if lk is None and n_guess is None:
            raise SystemExit(f"{who}: no origin guess recorded; guess first "
                             "(scripts/fp_blinding_audit.py guess)")
        per[who] = {
            "sheet": f["sheet"], "n_rows": f["n_rows"], "n_judged": f["n_judged"],
            "n_judged_without_a_session_event": len(set(f["verdicts"]) - seen),
            "n_origin_guesses": n_guess,
            "warnings_by_code": dict(sorted(Counter(c for c, _w in f["warnings"]).items())),
            "disclosed": {
                "opened_key_or_truth_before_finishing":
                    att["opened_key_or_truth_before_finishing"],
                "model_assistance_other_than_none":
                    str(att["model_assistance"]).strip().casefold() != "none",
                "read_a_claim_outside_the_blind_view":
                    att["read_a_claim_outside_the_blind_view"]},
            "attested_on": att["signed_on"]}
    recon.mkdir(parents=True, exist_ok=True)
    path.write_text(_dump({
        "schema": SCHEMA, "kind": "review_closure", "decision": DECISION,
        "raters": raters, "design": "two_raters" if b else "single_rater",
        "closed_on": today(),
        "protocol_sha256": protocol_sha256(), "issued_pin_sha256": pin["pin_sha256"],
        "files": {k: (sha256_file(p) if p.is_file() else None) for k, p in sorted(paths.items())},
        "per_rater": per,
        "other_sheets_in_the_directory": others,
        "lock": None if lk is None else {
            "locked_on": lk["locked_on"], "n_shared": lk["n_shared"],
            "n_disagree": len(lk["disagree_ids"]),
            "n_reliability_items_not_judged_by_both": lk["n_reliability_items_not_judged_by_both"],
            "locked_without_an_origin_guess_by": lk.get("locked_without_an_origin_guess_by", [])},
        "reconciliation": None if recon_rep is None else {
            "n_resolved": recon_rep["n_resolved"], "n_unresolved": recon_rep["n_unresolved"],
            "warnings_by_code": dict(sorted(Counter(c for c, _w in recon_rep["warnings"]).items()))},
        "agreement_statistic": ("computed by scripts/build_v22_fp_audit.py from the "
                                "independent sheets as locked" if b else
                                "none: one rater; say so wherever the estimate is quoted"),
        "rule": ("the files named here are the review. `scripts/fp_protocol.py verify` fails "
                 "if one of them changes, and if the committed estimate holds verdicts of a "
                 "rater no closure names. This record holds no code."),
    }))
    return path


def verify(verdicts: Path | None = None, recon: Path | None = None,
           guess_dir: Path | None = None, audit_json: Path | None = None) -> dict:
    """Where the review stands, from the files. Errors are a broken order or a changed file."""
    C = _load("check_v22_fp_verdicts")
    R = _load("fp_review")
    verdicts = verdicts or C.VERDICTS
    recon = recon or R.RECON_DIR
    guess_dir = guess_dir or R.GUESS_DIR
    audit_json = audit_json or FP / "fp_audit.json"
    errs = [f"issued file moved: {m}" for m in pin_problems(json.loads((REPO / PIN).read_text()))]
    sheets = sorted(p.stem for p in verdicts.glob("*.csv")) if verdicts.is_dir() else []
    guesses = sorted(p.name[:-len(".origin_guess.csv")]
                     for p in guess_dir.glob("*.origin_guess.csv")) if guess_dir.is_dir() else []
    locks = sorted(p.name for p in recon.glob("*.lock.json")) if recon.is_dir() else []
    closed: set[str] = set()
    closures = []
    for p in sorted(recon.glob("*.closure.json")) if recon.is_dir() else []:
        c = json.loads(p.read_text())
        a, b = c["raters"][0], (c["raters"][1] if len(c["raters"]) > 1 else None)
        now = _review_files(verdicts, recon, guess_dir, a, b)
        bad = sorted(k for k, h in c["files"].items()
                     if (sha256_file(now[k]) if now[k].is_file() else None) != h)
        errs += [f"{p.name}: {k} changed after the closure" for k in bad]
        if c["issued_pin_sha256"] != json.loads((REPO / PIN).read_text())["pin_sha256"]:
            errs.append(f"{p.name}: closed under another issued pin")
        closures.append(p.name)
        if not bad:
            closed |= set(c["raters"])
    rehearsal = sorted(w for w in set(sheets) | set(guesses)
                       if w.startswith(C.REHEARSAL_PREFIXES))
    if rehearsal and verdicts.resolve() == C.VERDICTS.resolve():
        errs.append(f"dry-run or fixture files in the repository: {', '.join(rehearsal)}")
    ha = json.loads(audit_json.read_text())["hand_audit"] if audit_json.is_file() else {}
    uncovered = sorted(set(ha.get("auditors", [])) - closed)
    if uncovered:
        errs.append("the committed estimate holds verdicts of " + ", ".join(uncovered)
                    + ", whom no closure covers: close the review before estimating")
    open_ = sorted(set(sheets) - closed)
    state = ("not_started" if not (sheets or guesses or locks or closures) else
             "closed" if sheets and not open_ else "in_progress")
    return {"state": state, "n_sheets": len(sheets), "n_sheets_not_closed": len(open_),
            "n_guess_files": len(guesses), "n_locks": len(locks), "closures": closures,
            "estimate_hand_audit_status": ha.get("status"), "errors": errs, "ok": not errs}


# ---------------------------------------------------------------------------
# 5. the dry run
# ---------------------------------------------------------------------------
def _pick(who: str, fp_id: str, n: int, salt: str = "") -> int:
    return int(sha256_bytes(f"{DRY_SEED}|{salt}|{who}|{fp_id}".encode())[:8], 16) % n


class _Scripted:
    """A terminal answered by a program. It is the dry run's stand-in, not a reviewer."""

    def __init__(self, who: str):
        self.who, self.item, self.shown = who, None, []
        self.codes = _load("check_v22_fp_verdicts").CODES
        self.letters = sorted(_load("fp_blinding_audit").GUESS_LETTERS)

    def say(self, text: str = "") -> None:
        self.shown.append(text)
        m = re.search(r"^Item .*?   id (\S+)   world ", text, re.MULTILINE) or re.search(
            r"^--- item \d+ `([^`]+)`", text, re.MULTILINE)
        if m:
            self.item = m.group(1)

    page = say

    def ask(self, prompt: str) -> str:
        if "done? y/n" in prompt:
            return "y"
        if "your verdict" in prompt:
            return self.codes[_pick(self.who, self.item, len(self.codes))]
        if prompt.lstrip().startswith("record `"):
            return "y"
        if "Enter to keep it" in prompt:
            return ""
        if "what did you open" in prompt:
            return "dry run"
        if prompt.lstrip().startswith("notes"):
            return DRY_NOTE
        if prompt.startswith("r / m / d / q"):
            return self.letters[_pick(self.who, self.item, len(self.letters), "guess")]
        if "Model assistance" in prompt:
            return DRY_ASSISTANCE
        if "Did you, a person" in prompt:
            return "y"                     # the pipeline needs it; DRY_ASSISTANCE says what it is
        if prompt.rstrip().endswith("y/n >"):
            return "n"
        raise AssertionError(f"dry run: unexpected prompt: {prompt!r}")


def _refused(fn, needle: str | None = None) -> bool:
    try:
        fn()
    except SystemExit as ex:
        return needle is None or needle in str(ex)
    return False


def _tree_digest(root: Path) -> str:
    return digest({str(p.relative_to(root)): sha256_file(p)
                   for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts})


def _edit_csv(path: Path, edit) -> None:
    with path.open(newline="") as f:
        rd = csv.DictReader(f)
        rows, cols = list(rd), list(rd.fieldnames)
    rows = [r for i, r in enumerate(rows) if edit(i, r) is not False]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    path.write_text(buf.getvalue())


def dry_run() -> dict:
    """Every step of the protocol on placeholder codes, in a temporary directory, with the
    attempts each gate must refuse. Returns the record; no code or tally of codes is in it."""
    R, C = _load("fp_review"), _load("check_v22_fp_verdicts")
    B, V = _load("fp_blinding_audit"), _load("fp_blind_view")
    A, BV = _load("build_v22_fp_audit"), _load("fp_blind_view_audit")
    before = _tree_digest(FP)
    stages: list[dict] = []
    probes: list[dict] = []

    def stage(sid: str, what: str, ok: bool) -> None:
        stages.append({"id": sid, "what": what, "ok": bool(ok)})

    def probe(pid: str, what: str, refused: bool) -> None:
        probes.append({"id": pid, "attempt": what, "refused": bool(refused)})

    with tempfile.TemporaryDirectory(prefix="fp_dry_run_") as td:
        t = Path(td)
        v, rc, g = t / "verdicts", t / "reconciliation", t / "blinding"
        v.mkdir()
        fixed = {"today": lambda: DRY_DATES["review"],
                 "now": lambda: DRY_DATES["review"] + "T00:00:00+00:00"}

        # preconditions
        _files, problems = build()
        ready = R.readiness("sample")
        view_files, view_problems = V.build()
        stage("D01", "issued pin holds; protocol files, readiness and blind view are current",
              not problems and ready["ready"]
              and not view_problems
              and all((REPO / p).read_text() == x for p, x in view_files.items()))

        # review
        probe("P01", "start a sheet under a model's name",
              _refused(lambda: C.write_template("gpt_reviewer", "primary", t / "p01")))
        ios = {}
        for who, sheet in ((DRY_A, "primary"), (DRY_B, "reliability")):
            ios[who] = _Scripted(who)
            R.review(ios[who], who, sheet, v, None, **fixed)
        toks = [x.casefold() for x in R._arm_tokens()]
        shown = [x for io_ in ios.values() for x in io_.shown]
        logs = "".join((v / f"{w}.session.jsonl").read_text() for w in (DRY_A, DRY_B))
        issued = C.issued_sheets()
        rep = C.check_dir(v)
        by = {f["auditor"]: f for f in rep["files"]}
        stage("D02", "both placeholder raters went through the review loop for every row of "
                     "their sheet; no screen showed a wrapper word or an arm or model name; "
                     "the session logs hold no code",
              by[DRY_A]["n_judged"] == len(issued["primary"]["order"])
              and by[DRY_B]["n_judged"] == len(issued["reliability"]["order"])
              and not any(V.scan(x) for x in shown)
              and not any(k in x.casefold() for x in shown for k in toks)
              and not any(c in logs for c in C.CODES))
        probe("P02", "file a judged sheet with an unanswered attestation",
              any("attest" in e for e in by[DRY_A]["errors"]))
        probe("P03", "record an origin guess before the attestation is signed",
              _refused(lambda: B.guess(_Scripted(DRY_A), DRY_A, v, g, recon=rc), "not signed"))

        # attestation, guess
        for who in (DRY_A, DRY_B):
            R.attest(_Scripted(who), who, v, today=lambda: DRY_DATES["attest"])
            B.guess(_Scripted(who), who, v, g, today=lambda: DRY_DATES["attest"], recon=rc)
        rep = C.check_dir(v)
        by = {f["auditor"]: f for f in rep["files"]}
        _c, rows_a = C.read_csv(v / f"{DRY_A}.csv")
        stage("D03", "both attested and guessed; the intake check finds no error; every filed "
                     "row has the issued columns unchanged; the attestation's own text says "
                     "it is a dry run and the checker reports that as a disclosure",
              rep["n_errors"] == 0
              and all(r[c] == issued["primary"]["rows"][r["fp_id"]][c]
                      for r in rows_a for c in C.ISSUED)
              and all(any(c == "W09" for c, _w in by[w]["warnings"]) for w in (DRY_A, DRY_B))
              and set(B.read_guesses(g)) == {DRY_A, DRY_B})

        # what intake must refuse, each on a copy
        def intake_probe(pid, what, mutate, needle):
            c = t / pid
            shutil.copytree(v, c)
            mutate(c)
            errs = [e for f in C.check_dir(c)["files"] for e in f["errors"]]
            probe(pid, what, any(needle in e for e in errs))

        intake_probe("P04", "alter the claim text of a filed row",
                     lambda c: _edit_csv(c / f"{DRY_A}.csv", lambda i, r: r.update(
                         detail=r["detail"] + " x") if i == 0 else None), "issued column")
        intake_probe("P05", "file a code outside the codebook",
                     lambda c: _edit_csv(c / f"{DRY_A}.csv", lambda i, r: r.update(
                         verdict="looks_fine") if i == 0 else None), "not in the codebook")
        intake_probe("P06", "remove a row from a filed sheet",
                     lambda c: _edit_csv(c / f"{DRY_A}.csv", lambda i, r: i != 0), "rows are not")
        intake_probe("P07", "file a row under another auditor's name",
                     lambda c: _edit_csv(c / f"{DRY_A}.csv", lambda i, r: r.update(
                         auditor="someone_else") if i == 0 else None), "is not the file name")

        def not_a_person(c):
            p = c / f"{DRY_A}.attest.json"
            p.write_text(json.dumps({**json.loads(p.read_text()), "judged_by_a_person": False}))
        intake_probe("P08", "file a sheet whose attestation says no person judged",
                     not_a_person, "judged_by_a_person must be true")
        real = C.VERDICTS
        try:
            C.VERDICTS = v                 # as if the dry-run sheets sat in the repository
            errs = [e for f in C.check_dir(v)["files"] for e in f["errors"]]
        finally:
            C.VERDICTS = real
        probe("P09", "place a dry-run sheet in the repository's verdict directory",
              sum("dry run" in e for e in errs) == 2)

        # lock
        probe("P10", "lock without an origin guess",
              _refused(lambda: R.recon_lock(v, DRY_A, DRY_B, t / "p10", guess_dir=t / "none"),
                       "no origin guess"))
        lock = R.recon_lock(v, DRY_A, DRY_B, rc, today=lambda: DRY_DATES["lock"], guess_dir=g)
        lk = json.loads(lock.read_text())
        probe("P11", "lock a second time",
              _refused(lambda: R.recon_lock(v, DRY_A, DRY_B, rc, guess_dir=g), "not rewritten"))
        probe("P12", "record an origin guess after the lock",
              _refused(lambda: B.guess(_Scripted(DRY_A), DRY_A, v, g, recon=rc), "lock"))
        probe("P13", "close before the worksheet exists",
              _refused(lambda: close(v, DRY_A, DRY_B, rc, g)))
        stage("D04", "the lock froze both sheets, both attestations and both guess files; the "
                     "raters share every reliability item and disagree on some",
              lk["n_reliability_items_not_judged_by_both"] == 0 and bool(lk["disagree_ids"])
              and all(lk["origin_guess_files"].values()))

        def after_lock(pid, what, path, needle):
            keep = path.read_bytes()
            path.write_bytes(keep + b"\n")
            try:
                errs = R.recon_check(v, DRY_A, DRY_B, rc, g)["errors"]
            finally:
                path.write_bytes(keep)
            probe(pid, what, any(needle in e for e in errs))

        after_lock("P14", "edit an independent sheet after the lock", v / f"{DRY_B}.csv",
                   "changed after the lock")
        after_lock("P15", "change an origin-guess file after the lock",
                   g / f"{DRY_A}.origin_guess.csv", "after the lock")

        # worksheet
        ws = R.recon_open(v, DRY_A, DRY_B, rc, g)
        blank = ws.read_bytes()

        def fill(i, r, by_=f"{DRY_A}+{DRY_B}", on=DRY_DATES["resolve"]):
            r.update(resolved_verdict=r["verdict_a"] if i % 2 == 0 else r["verdict_b"],
                     resolved_by=DRY_C if i == 1 else by_, resolved_on=on,
                     resolution_notes=DRY_NOTE)

        def ws_probe(pid, what, edit, needle):
            ws.write_bytes(blank)
            _edit_csv(ws, edit)
            probe(pid, what, any(needle in e for e in
                                 R.recon_check(v, DRY_A, DRY_B, rc, g)["errors"]))

        ws_probe("P16", "resolve a disagreement by one rater alone",
                 lambda i, r: fill(i, r, by_=DRY_A), "one rater alone")
        ws_probe("P17", "resolve a disagreement in a model's name",
                 lambda i, r: fill(i, r, by_="gpt_helper"), "names a model")
        ws_probe("P18", "date a resolution before the lock",
                 lambda i, r: fill(i, r, on=DRY_DATES["review"]), "before the lock")
        ws_probe("P19", "alter an issued column of the worksheet",
                 lambda i, r: (fill(i, r), r.update(verdict_a=r["verdict_b"])), "issued column")
        ws.write_bytes(blank)
        _edit_csv(ws, fill)
        rr = R.recon_check(v, DRY_A, DRY_B, rc, g)
        (rc / f"{DRY_A}__{DRY_B}.reconciliation.json").write_text(R._dump(rr))
        stage("D05", "the worksheet was opened after the lock, every disagreement resolved by "
                     "both raters or the third placeholder, and the reconciliation check "
                     "finds no error; the independent sheets still have the locked hashes",
              not rr["errors"] and rr["n_resolved"] == rr["n_disagree"] and rr["n_unresolved"] == 0
              and all(sha256_file(v / n) == h for n, h in lk["files"].items()))

        # closure
        probe("P20", "close one rater of a locked pair alone",
              _refused(lambda: close(v, DRY_A, None, rc, g), "close the pair"))
        closure = close(v, DRY_A, DRY_B, rc, g, today=lambda: DRY_DATES["close"])
        cl = json.loads(closure.read_text())
        probe("P21", "close a second time",
              _refused(lambda: close(v, DRY_A, DRY_B, rc, g), "not rewritten"))
        aj = t / "fp_audit.json"
        files_est = A.build(verdict_dir=v)
        aj.write_text(files_est[f"{A.OUT_DIR}/fp_audit.json"])
        ok_closed = verify(v, rc, g, aj)
        keep = (v / f"{DRY_A}.csv").read_bytes()
        (v / f"{DRY_A}.csv").write_bytes(keep + b"\n")
        try:
            broken = verify(v, rc, g, aj)
        finally:
            (v / f"{DRY_A}.csv").write_bytes(keep)
        probe("P22", "change a sheet after the closure",
              any("changed after the closure" in e for e in broken["errors"]))
        cdir = t / "no_closure"
        cdir.mkdir()
        probe("P23", "commit an estimate that holds verdicts before any closure",
              any("no closure covers" in e for e in verify(v, cdir, g, aj)["errors"]))
        stage("D06", "the closure records a hash for every file of the review and holds no "
                     "code; verify reads the directory as closed",
              all(cl["files"].values()) and ok_closed["ok"] and ok_closed["state"] == "closed"
              and not any(c in closure.read_text() for c in C.CODES)
              and cl["per_rater"][DRY_A]["n_judged_without_a_session_event"] == 0)

        # estimator and the two blinding reports, reading the temporary directory
        ha = json.loads(files_est[f"{A.OUT_DIR}/fp_audit.json"])["hand_audit"]
        same_issue = all(files_est[rel] == (REPO / rel).read_text()
                         for rel in files_est if "/sheets/" in rel or rel.endswith(".jsonl"))
        items = B.load()
        gs = B.read_guesses(g)
        stage("D07", "the estimator reads both sheets, reports the audit complete with an "
                     "agreement entry for the pair, and issues the same sheets, key and "
                     "population as committed; the reviewers' guesses are scored and the "
                     "table of verdicts by identified origin is filled",
              ha["status"] == "complete" and ha["auditors"] == [DRY_A, DRY_B]
              and list(ha["agreement"]) == [f"{DRY_A}|{DRY_B}"] and same_issue
              and B.score_guesses(items, gs)["status"] == "recorded"
              and BV.verdicts_by_guess(items, v, gs)["status"] == "recorded")
        n_rows = {"primary": by[DRY_A]["n_rows"], "reliability": by[DRY_B]["n_rows"]}

    here = verify()
    stage("D08", "the repository is as it was: the fp_audit tree has the same bytes, it holds "
                 "no sheet, guess, lock or closure, and verify says not_started",
          _tree_digest(FP) == before and here["ok"] and here["state"] == "not_started")
    return {
        "schema": SCHEMA, "generated_by": f"{SCRIPT} dry-run", "kind": "protocol_dry_run",
        "status": "post_hoc", "decision": DECISION,
        "evidential_status": ("a program took the review's steps on placeholder codes in a "
                              "temporary directory that no longer exists. It holds no "
                              "verdict, is not a review, and says nothing about any claim, "
                              "any arm or how a person fares with the instrument"),
        "placeholders": {
            "raters": [DRY_A, DRY_B], "adjudicator": DRY_C,
            "codes": ("for each item, SHA-256 of a fixed string, the rater id and the item id, "
                      "modulo the number of codes; the claim is not an input"),
            "origin_guesses": "the same, modulo the three answers",
            "dates": DRY_DATES, "note_on_every_row": DRY_NOTE,
            "attestation_model_assistance": DRY_ASSISTANCE,
            "not_recorded": ["a code", "a count of codes", "an agreement statistic",
                             "an estimate", "a guess"]},
        "protocol_sha256": protocol_sha256(),
        "rows_taken_through_the_loop": n_rows,
        "stages": stages, "refusals": probes,
        "n_stages": len(stages), "n_stages_ok": sum(s["ok"] for s in stages),
        "n_refusals_expected": len(probes), "n_refused": sum(p["refused"] for p in probes),
        "ok": all(s["ok"] for s in stages) and all(p["refused"] for p in probes),
    }


def dry_run_md(rec: dict) -> str:
    L = ["# Dry run of the review protocol (" + DECISION + ")", "",
         "Generated by `scripts/fp_protocol.py dry-run`. " + rec["evidential_status"] + ".", "",
         ("Codes and origin guesses are drawn from a hash of a fixed string and the item id. "
         "None is recorded here, nor any count of them, agreement statistic or estimate."), "",
         f"Protocol hash: `{rec['protocol_sha256']}`.", "",
         (f"Stages completed: {rec['n_stages_ok']} of {rec['n_stages']}. Attempts refused: "
         f"{rec['n_refused']} of {rec['n_refusals_expected']}. Overall: "
         f"{'ok' if rec['ok'] else 'FAIL'}."), "",
         "## Stages", "", "| | what was checked | |", "|---|---|---|"]
    L += [f"| {s['id']} | {s['what']} | {'ok' if s['ok'] else 'FAIL'} |" for s in rec["stages"]]
    L += ["", "## Attempts a gate must refuse", "", "| | attempt | refused |", "|---|---|---|"]
    L += [f"| {p['id']} | {p['attempt']} | {'yes' if p['refused'] else 'NO'} |"
          for p in rec["refusals"]]
    L += ["", "## What this does not show", "",
          "- That a person can use the instrument, or that it does not steer a verdict.",
          "- That two people kept apart: the lock and the closure are hashes of files.",
          "- Anything about a claim. The placeholder codes do not depend on one.",
          ("- That a packet with scan images builds on a given machine: the dry run does not "
          "regenerate a world. `packet` and `packet-verify` do that part."), ""]
    return "\n".join(L)


def dry_run_files() -> tuple[dict[str, str], dict]:
    rec = dry_run()
    return {DRY_RUN: _dump(rec), f"{OUT_DIR}/DRY_RUN.md": dry_run_md(rec)}, rec


# ---------------------------------------------------------------------------
def _write_or_check(files: dict[str, str], check: bool, label: str, bad: bool) -> int:
    stale = [p for p, x in files.items() if not (REPO / p).is_file() or (REPO / p).read_text() != x]
    if check:
        for p in stale:
            print(f"stale: {p}")
        print(f"{label}: " + ("FAIL" if stale or bad else "ok"))
        return 1 if stale or bad else 0
    if bad:
        print(f"{label}: FAIL; nothing written")
        return 1
    for p, x in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(x)
    print(f"{label}: wrote {len(files)} files ({len(stale)} changed) under {OUT_DIR}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="build",
                    choices=["build", "dry-run", "packet", "packet-verify", "close", "verify"])
    ap.add_argument("--check", action="store_true", help="write nothing; fail if stale")
    ap.add_argument("--reissue", metavar="D###", help="build: move the pin under this decision")
    ap.add_argument("--reason", help="with --reissue: why")
    ap.add_argument("--role", choices=sorted(PACKET_ROLES))
    ap.add_argument("--pool", help="packet: the regenerated worlds")
    ap.add_argument("--out", help="packet: a new directory")
    ap.add_argument("--packet", help="packet-verify: the packet")
    ap.add_argument("--a", help="close: the first rater")
    ap.add_argument("--b", help="close: the second rater, if there is one")
    ap.add_argument("--verdicts")
    ap.add_argument("--dir", help="the reconciliation directory")
    ap.add_argument("--guesses")
    a = ap.parse_args(argv)
    C, R = _load("check_v22_fp_verdicts"), _load("fp_review")
    vd = Path(a.verdicts) if a.verdicts else C.VERDICTS
    rc = Path(a.dir) if a.dir else R.RECON_DIR
    gd = Path(a.guesses) if a.guesses else R.GUESS_DIR
    if a.cmd == "build":
        files, problems = build(a.reissue, a.reason)
        for p in problems:
            print(f"PROBLEM {p}")
        return _write_or_check(files, a.check, "fp protocol", bool(problems))
    if a.cmd == "dry-run":
        files, rec = dry_run_files()
        for s in rec["stages"]:
            if not s["ok"]:
                print(f"FAIL {s['id']}: {s['what']}")
        for p in rec["refusals"]:
            if not p["refused"]:
                print(f"NOT REFUSED {p['id']}: {p['attempt']}")
        print(f"stages {rec['n_stages_ok']}/{rec['n_stages']}, refusals "
              f"{rec['n_refused']}/{rec['n_refusals_expected']}")
        return _write_or_check(files, a.check, "fp protocol dry run", not rec["ok"])
    if a.cmd in ("packet", "packet-verify"):
        if not a.role:
            ap.error(f"{a.cmd} needs --role")
        if a.cmd == "packet":
            if not (a.pool and a.out):
                ap.error("packet needs --pool <scratch> --out <dir>")
            rep = write_packet(a.role, Path(a.pool), Path(a.out))
        else:
            if not a.packet:
                ap.error("packet-verify needs --packet <dir>")
            rep = packet_verify(a.role, Path(a.packet))
        print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in rep.items()},
                         indent=1, sort_keys=True))
        print(f"fp {a.role} packet: " + ("ok" if rep["ok"] else "FAIL"))
        return 0 if rep["ok"] else 1
    if a.cmd == "close":
        if not a.a:
            ap.error("close needs --a <id>")
        print(f"wrote {close(vd, a.a, a.b, rc, gd)}")
        return 0
    rep = verify(vd, rc, gd)
    for e in rep["errors"]:
        print(f"ERROR {e}")
    print(json.dumps({k: v for k, v in rep.items() if k != "errors"}, indent=1, sort_keys=True))
    print("fp protocol verify: " + ("ok" if rep["ok"] else "FAIL"))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
