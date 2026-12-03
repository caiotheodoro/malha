#!/usr/bin/env python3
"""The blind adjudication of the false-positive hand review, walked forward and taken back
on placeholder codes, with what the reveal can separate, before any person judges.

POST HOC (docs/DECISIONS.md D177). Nobody has judged anything and this script judges nothing.
It edits no file of D116, D163 or D172 and adds, beside them:

1. a *recorded reversal* (`revert`): the adjudicator's codes are taken back out of the
   worksheet with an entry in the sheet's own trail. The adjudicator's file stays in place,
   frozen, and the sheet is void afterwards: it is not applied again;
2. a *reveal* (`reveal`): after the closure and the seal, and never before, how often the
   adjudicator's code was the one shown first and how often it was the first rater's.
   Counts only;
3. a `verify` that reads a trail with or without a reversal, and a `receipt` (one hash of
   the review's three directories) to be written down outside the files after each step;
4. a *rehearsal* (`REHEARSAL.json`): the whole review on placeholder codes in a temporary
   directory with a copy kept after every step, so that what each step writes, what notices
   a step undone, and what does not, are observed rather than asserted;
5. *separation limits* (`SEPARATION_LIMITS.json`): shares that differ by stratum, an
   interval whose coverage is guaranteed, and how many items the reveal needs;
6. `OWNER_REHEARSAL.sh`: the same walk as commands, on a scratch directory.

    uv run python scripts/fp_adjudication_rehearsal.py            # write the directory
    uv run python scripts/fp_adjudication_rehearsal.py --check    # fail unless current
    uv run python scripts/fp_adjudication_rehearsal.py verify     # offline, seconds

With `--root <dir>` a command works on a scratch review outside the repository, under ids
that start with `dryrun_`, with the dry-run label in every trail, so that nothing written
there verifies as a real review. `fill` and `settle` exist only there: they stand in for
people and write placeholder codes that are a hash of a fixed string and an item id.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import hashlib
import importlib.util
import io
import itertools
import json
import math
import re
import shutil
import sys
import tempfile
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_rehearsal.py"
SCHEMA = "malha-v22-fp-adjudication-rehearsal-1"
DECISION = "D177"
OUT_DIR = "results/v22/fp_audit/adjudication_rehearsal"
RECORD = f"{OUT_DIR}/REHEARSAL.json"
RECORD_MD = f"{OUT_DIR}/REHEARSAL.md"
LIMITS = f"{OUT_DIR}/SEPARATION_LIMITS.json"
LIMITS_MD = f"{OUT_DIR}/SEPARATION_LIMITS.md"
STEPS_SH = f"{OUT_DIR}/OWNER_REHEARSAL.sh"
README = f"{OUT_DIR}/README.md"
AUDIT_JSON = "results/v22/fp_audit/fp_audit.json"
POWER_JSON = "results/v22/fp_audit/adjudication_design/POWER_DESIGN.json"

LABEL = ("DRY RUN placeholder written by scripts/fp_adjudication_rehearsal.py; not a "
         "verdict, not a review, no person judged anything")
REASONS = ("adjudicator_not_blind", "wrong_file_applied", "owner_withdrew_adjudication",
           "other")
REVEAL_ALPHA = 0.05
PREFERENCES = (0.6, 0.7, 0.8, 0.9, 1.0)
FILL_POLICIES = ("hash", "shown_first", "first_rater", "neither")


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str:
    return _sha(p.read_bytes())


def _r(x, nd: int = 4):
    return None if x is None else round(float(x), nd)


def _split(s: str) -> list[str]:
    return [x for x in re.split(r"[+,;&\s]+", s.strip()) if x]


# ---------------------------------------------------------------------------
# 1. the recorded reversal, the extended verification, the reveal, the receipt
def paths(recon: Path, a: str, b: str, adj: str) -> dict[str, Path]:
    D = _load("fp_adjudication_design")
    p = D.adj_paths(recon, a, b, adj)
    p["revert"] = recon / f"{a}__{b}.adjudication.{adj}.revert.json"
    return p


def _steps(p: dict[str, Path]) -> list[str]:
    return [e["step"] for e in _load("fp_machine_dry_run").trail_read(p["trail"])]


def _codes_under(p: dict[str, Path], adj: str) -> tuple[dict[str, str], dict[str, str]]:
    """The codes the worksheet holds under the adjudicator's id, and the codes of the
    adjudicator's file."""
    D = _load("fp_adjudication_design")
    mine = {r["fp_id"]: r["resolved_verdict"].strip() for r in D._ws_rows(p["worksheet"])
            if adj in _split(r["resolved_by"])}
    theirs: dict[str, str] = {}
    if p["filled"].is_file():
        with p["filled"].open(newline="") as f:
            theirs = {r["fp_id"]: r["resolved_verdict"].strip() for r in csv.DictReader(f)
                      if r["resolved_verdict"].strip()}
    return mine, theirs


def revert_check(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
                 reason: str, on: str, named: str | None, label: str) -> tuple[list[str], list[str]]:
    """Why the adjudicator's codes are not taken back, and which items would be."""
    D, M, P, R = (_load("fp_adjudication_design"), _load("fp_machine_dry_run"),
                  _load("fp_protocol"), _load("fp_review"))
    p = paths(recon, a, b, adj)
    errs = list(D.adj_audit(recon, a, b, adj)["errors"])
    if errs:
        return errs, []
    key = json.loads(p["key"].read_text())
    entries = M.trail_read(p["trail"])
    if M.trail_problems(entries, D._adj_genesis(key["seed"], label)) or not entries:
        errs.append("X01: the adjudication trail is broken or is not this sheet's")
    steps = [e["step"] for e in entries]
    if "ADJ_REVERT" in steps:
        errs.append("X02: this sheet's codes were taken back already")
    elif steps != ["ADJ_ISSUE", "ADJ_RETURN", "ADJ_APPLY"]:
        errs.append("X02: nothing of this sheet is in the worksheet, or the trail is closed")
    if (recon / P._closure_name(a, b)).exists() or p["anchor"].exists():
        errs.append("X03: the review is closed or the trail is sealed; nothing is taken "
                    "back after the closure")
    if reason not in REASONS:
        errs.append(f"X04: the reason is one of {', '.join(REASONS)}")
    if named is not None and adj != named:
        errs.append("X05: not the adjudicator the owner named")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on) or (entries and on < entries[-1]["at"]):
        errs.append("X06: the date is not YYYY-MM-DD or is before the import")
    last: dict[str, str | None] = {}
    for e in entries:
        last.update(e["files"])
    if not p["filled"].is_file() or last.get("filled") != _sha_file(p["filled"]):
        errs.append("X07: the adjudicator's file is not the one the trail names")
    mine, theirs = _codes_under(p, adj)
    if mine != theirs:
        errs.append("X07: the worksheet's codes under the adjudicator's id are not the codes "
                    "of the adjudicator's file")
    _lk, lerrs = R._lock_state(verdicts, a, b, recon, guess_dir)
    errs += [f"X08: {e}" for e in lerrs]
    return errs, sorted(theirs)


def revert(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
           reason: str, on: str, dry_run: bool, named: str | None, label: str) -> dict:
    """Take the adjudicator's codes back out of the worksheet, or with `dry_run` say what
    would happen and write nothing. The adjudicator's file stays where it is. The sheet is
    void afterwards."""
    D, E, M, R = (_load("fp_adjudication_design"), _load("fp_execution"),
                  _load("fp_machine_dry_run"), _load("fp_review"))
    p = paths(recon, a, b, adj)
    errs, ids = revert_check(verdicts, guess_dir, recon, a, b, adj, reason, on, named, label)
    rep = {"schema": SCHEMA, "kind": "adjudication_revert", "dry_run": dry_run,
           "refused": errs, "n_items_taken_back": len(ids), "written": False}
    if not errs and not dry_run:
        before = p["worksheet"].read_bytes()
        blank = dict.fromkeys(("resolved_verdict", "resolved_by", "resolved_on",
                               "resolution_notes"), "")
        E._edit_rows(p["worksheet"], lambda rows: [
            {**r, **blank} if r["fp_id"] in ids else r for r in rows])
        rr = R.recon_check(verdicts, a, b, recon, guess_dir)
        if rr["errors"]:
            p["worksheet"].write_bytes(before)
            errs += [f"X09: {e}" for e in rr["errors"]]
        else:
            key = json.loads(p["key"].read_text())
            after = _sha_file(p["worksheet"])
            p["revert"].write_text(_dump({
                "schema": SCHEMA, "kind": "adjudication_revert_record", "decision": DECISION,
                "a": a, "b": b, "adjudicator": adj, "reason": reason, "reverted_on": on,
                "n_items_taken_back": len(ids), "filled_sha256": _sha_file(p["filled"]),
                "worksheet_sha256_before": _sha(before), "worksheet_sha256_after": after,
                "worksheet_is_as_issued": after == key["worksheet_sha256_at_issue"],
                "rule": ("the adjudicator's file stays in place and is not replaced. The "
                         "sheet is void: it is not applied again. What it left open goes "
                         "to the two raters together on the worksheet, as D116 has it. "
                         "It holds no code.")}))
            M.trail_append(
                p["trail"], D._adj_genesis(key["seed"], label), "ADJ_REVERT", "coordinator",
                ("took the adjudicator's codes back out of the worksheet; revert record "
                 f"{_sha_file(p['revert'])}"), on,
                {"filled": p["filled"], "worksheet": p["worksheet"]}, [], label=label)
            rep.update(written=True, worksheet_sha256=after,
                       worksheet_is_as_issued=after == key["worksheet_sha256_at_issue"])
    rep["ok"] = not errs
    return rep


def verify(recon: Path, a: str, b: str, adj: str, label: str) -> list[str]:
    """`adj-verify` of D172 for a trail with or without a reversal: the chain, the files it
    names, the draw, the order of the steps, the reversal's record, and that the worksheet
    holds under the adjudicator's id exactly the codes of the adjudicator's file, or none
    of them after a reversal."""
    D, M, P = _load("fp_adjudication_design"), _load("fp_machine_dry_run"), _load("fp_protocol")
    p = paths(recon, a, b, adj)
    errs = list(D.adj_audit(recon, a, b, adj)["errors"])
    if errs:
        return errs
    key = json.loads(p["key"].read_text())
    entries = M.trail_read(p["trail"])
    anchor = json.loads(p["anchor"].read_text()) if p["anchor"].is_file() else None
    errs += [f"V01: {e}" for e in M.trail_problems(
        entries, D._adj_genesis(key["seed"], label), anchor)]
    if not entries:
        return [*errs, "V01: there is no adjudication trail"]
    last: dict[str, str | None] = {}
    for e in entries:
        last.update(e["files"])
    errs += [f"V02: {k} changed since the trail's last entry" for k in sorted(last)
             if k not in p or (_sha_file(p[k]) if p[k].is_file() else None) != last[k]]
    steps = [e["step"] for e in entries]
    reverted = "ADJ_REVERT" in steps
    want = ["ADJ_ISSUE", "ADJ_RETURN", "ADJ_APPLY", *(["ADJ_REVERT"] if reverted else []),
            "ADJ_CLOSE"]
    if steps != want[:len(steps)]:
        errs.append("V03: the steps are not issue, return, apply, at most one reversal, "
                    "close, in that order")
    if reverted != p["revert"].is_file():
        errs.append("V06: a reversal in the trail without its record, or a record without "
                    "the reversal")
    elif reverted:
        e = next(e for e in entries if e["step"] == "ADJ_REVERT")
        rec = json.loads(p["revert"].read_text())
        if (not e["action"].endswith(_sha_file(p["revert"]))
                or rec.get("worksheet_sha256_after") != e["files"].get("worksheet")
                or rec.get("filled_sha256") != e["files"].get("filled")
                or rec.get("reason") not in REASONS):
            errs.append("V06: the reversal's record is not the one the trail names")
    closure = recon / P._closure_name(a, b)
    if closure.is_file():
        if anchor is None:
            errs.append("V04: the review is closed and the adjudication trail is not sealed")
        elif anchor.get("closure_sha256") != _sha_file(closure):
            errs.append("V04: the closure is not the one the anchor was sealed against")
        elif json.loads(closure.read_text())["files"].get(
                f"reconciliation/{p['worksheet'].name}") != last.get("worksheet"):
            errs.append("V04: the closure and the trail name different worksheets")
    elif anchor is not None:
        errs.append("V04: an anchor without a closure")
    mine, theirs = _codes_under(p, adj)
    if "ADJ_APPLY" not in steps or reverted:
        theirs = {}
    if mine != theirs:
        errs.append("V05: the worksheet holds a code under the adjudicator's id that is not "
                    "in the adjudicator's file, lacks one that is, or holds one after a "
                    "reversal")
    return errs


def reveal(recon: Path, a: str, b: str, adj: str, label: str) -> dict:
    """After the closure and the seal: whose code the adjudicator's was, by position on the
    sheet and by rater. Counts and two descriptive p values; no code and no item."""
    D, P = _load("fp_adjudication_design"), _load("fp_protocol")
    A = _load("build_v22_fp_audit")
    p = paths(recon, a, b, adj)
    out = {"schema": SCHEMA, "kind": "adjudication_reveal", "refused": []}
    if not (recon / P._closure_name(a, b)).is_file() or not p["anchor"].is_file():
        out["refused"].append("L01: the key is read against the answers only after the "
                              "closure and the seal")
    else:
        out["refused"] += [f"L02: {e}" for e in verify(recon, a, b, adj, label)]
    out["ok"] = not out["refused"]
    if not out["ok"]:
        return out
    key = json.loads(p["key"].read_text())
    out.update(n_items_on_the_sheet=key["n_items"], scope=key["scope"],
               void="ADJ_REVERT" in _steps(p))
    if out["void"]:
        out["reading"] = ("the sheet's codes were taken back before the closure: none of "
                          "them is in the worksheet and nothing is counted")
        return out
    ok = {c: flag for c, (_m, flag) in A.VERDICTS_CODEBOOK.items()}
    n = dict.fromkeys(("shown_first", "shown_second", "neither_shown_code", "first_rater",
                       "second_rater", "defensible_as_first_rater",
                       "defensible_as_second_rater", "defensible_as_both_or_neither"), 0)
    answered = 0
    with p["filled"].open(newline="") as f:
        for r in csv.DictReader(f):
            v = r["resolved_verdict"].strip()
            if not v:
                continue
            answered += 1
            x = key["x_is"][r["fp_id"]]
            code = {x: r["code_x"], "b" if x == "a" else "a": r["code_y"]}
            pos = "shown_first" if v == r["code_x"] else "shown_second" if v == r["code_y"] \
                else "neither_shown_code"
            n[pos] += 1
            if v == code["a"]:
                n["first_rater"] += 1
            elif v == code["b"]:
                n["second_rater"] += 1
            same = [ok.get(v) == ok.get(code[s]) for s in "ab"]
            n["defensible_as_first_rater" if same == [True, False] else
              "defensible_as_second_rater" if same == [False, True] else
              "defensible_as_both_or_neither"] += 1
    out.update({
        "n_answered": answered, "n_left_open_by_the_adjudicator": key["n_items"] - answered,
        "n": n,
        "p_two_sided_binomial_shown_first_against_shown_second": _r(D._binom_two_sided(
            n["shown_first"], n["shown_first"] + n["shown_second"])),
        "p_two_sided_binomial_first_rater_against_second_rater": _r(D._binom_two_sided(
            n["first_rater"], n["first_rater"] + n["second_rater"])),
        "reading": ("two descriptive p values of one adjudication; neither is a gate and "
                    "neither is about any claim, arm or model. A preference for the code "
                    "shown first is about the sheet; a preference for one rater is about "
                    "the raters. `SEPARATION_LIMITS.md` says how many items either needs")})
    return out


def receipt(verdicts: Path, guess_dir: Path, recon: Path) -> dict:
    """One hash of every file of the review's three directories. Written down outside the
    files (a commit message, the owner's notes) after a step, it is what a later return to
    an earlier state is compared with."""
    D = _load("fp_adjudication_design")
    return {"schema": SCHEMA, "kind": "review_receipt",
            "n_files": sum(1 for d in (verdicts, guess_dir, recon) if d.is_dir()
                           for q in d.rglob("*") if q.is_file()),
            "tree_sha256": D._tree(verdicts, guess_dir, recon)}


def next_step(decision: dict | None, verdicts: Path, guess_dir: Path, recon: Path,
              label: str, problems: tuple[str, ...] = ()) -> dict:
    """`owner-next` of D172, with what it does not say: once a sheet was applied or taken
    back, the import it names is refused, and what is open goes to the two raters."""
    D = _load("fp_adjudication_design")
    out = D.owner_next(decision, list(problems), verdicts, guess_dir, recon, label=label)
    if out["stage"] == "O08" and decision:
        a, b, adj = (decision["first_rater_id"], decision["second_rater_id"],
                     decision["adjudicator_id"])
        steps = _steps(paths(recon, a, b, adj))
        if "ADJ_APPLY" in steps:
            out["after_the_sheet"] = {
                "sheet": "void" if "ADJ_REVERT" in steps else "applied",
                "waits_on": "raters",
                "what": ("this sheet is not applied a second time (K07). What it left open "
                         "is settled by the two raters together on the worksheet, as D116 "
                         "has it; then the reconciliation is checked"),
                "commands": [(f"uv run python scripts/fp_review.py reconcile check --a {a} "
                             f"--b {b}")]}
            out["waits_on"], out["exit_code"] = "raters", 2
    return out


# ---------------------------------------------------------------------------
# 2. the steps of a scratch review; what `--root` runs and what the rehearsal walks
def _ids() -> tuple[str, str, str]:
    P = _load("fp_protocol")
    return P.DRY_A, P.DRY_B, P.DRY_C


def _decision(single: bool = False) -> dict:
    a, b, adj = _ids()
    if single:
        return {"first_rater_id": a, "second_rater_id": None, "adjudicator_id": None}
    return {"first_rater_id": a, "second_rater_id": b, "adjudicator_id": adj,
            "unresolved_across_the_defensible_boundary": "adjudicate"}


def _dirs(root: Path) -> tuple[Path, Path, Path]:
    return root / "verdicts", root / "blinding", root / "reconciliation"


def scratch(out: Path) -> dict:
    """Two placeholder raters, each in a directory of its own, their returns packed the way
    D163 packs a return, and an empty review beside them."""
    E, M = _load("fp_execution"), _load("fp_machine_dry_run")
    a, b, _adj = _ids()
    if out.resolve().is_relative_to(REPO):
        raise SystemExit("a scratch review is not written inside the repository")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    pols = M._policies()["mixed"]
    man = E._manifest()["packets"]
    shas = {}
    for role, who, sheet, pol in (("first", a, "primary", pols["a"]),
                                  ("second", b, "reliability", pols["b"])):
        v, g = E._one_rater(out / f"rater_{role}", who, sheet, pol)
        shas[role] = E.return_pack(who, role, v, g, out / f"{role}.tar", packet_report={
            "ok": True, "sha256_of_listing": man[role]["sha256_of_listing"]})["sha256"]
        (out / f"{role}.sha256").write_text(shas[role] + "\n")
    for d in _dirs(out / "review"):
        d.mkdir(parents=True)
    return {"schema": SCHEMA, "kind": "scratch_review", "ok": True, "label": LABEL,
            "returns": sorted(shas)}


def fill(sheet: Path, out: Path, policy: str = "hash", key: Path | None = None,
         leave_open: int = 0) -> None:
    """A placeholder adjudicator. `hash`: one of the two shown codes by a hash of the item
    id. `shown_first`: always the code shown first. `first_rater`: always the first rater's
    code, which needs the key a real adjudicator is not handed. `neither`: a code neither
    rater gave. `leave_open` leaves that many rows at the top unanswered."""
    D, E, C = (_load("fp_adjudication_design"), _load("fp_execution"),
               _load("check_v22_fp_verdicts"))
    if policy not in FILL_POLICIES:
        raise SystemExit(f"policy is one of {FILL_POLICIES}")
    sides = json.loads(key.read_text())["x_is"] if key else {}
    shutil.copyfile(sheet, out)

    def edit(rows):
        for k, r in enumerate(rows):
            if k < leave_open:
                continue
            if policy == "hash":
                v = r["code_x" if int(D._h("fp-adjudication-rehearsal", r["fp_id"])[:8], 16)
                      & 1 else "code_y"]
            elif policy == "shown_first":
                v = r["code_x"]
            elif policy == "first_rater":
                v = r["code_x" if sides[r["fp_id"]] == "a" else "code_y"]
            else:
                v = next(c for c in sorted(C.CODES) if c not in (r["code_x"], r["code_y"]))
            r.update(resolved_verdict=v, resolution_notes=LABEL)
    E._edit_rows(out, edit)


def settle(root: Path) -> int:
    """Placeholder raters settle together whatever the worksheet still has open, with the
    first rater's code, and the reconciliation report is written. Stands in for people."""
    D, E, P, R = (_load("fp_adjudication_design"), _load("fp_execution"),
                  _load("fp_protocol"), _load("fp_review"))
    a, b, _adj = _ids()
    v, g, rc = _dirs(root)
    ws = rc / f"{a}__{b}.worksheet.csv"
    n = sum(not r["resolved_verdict"] for r in D._ws_rows(ws))
    E._edit_rows(ws, lambda rs: [
        r if r["resolved_verdict"] else {**r, "resolved_verdict": r["verdict_a"],
                                         "resolved_by": f"{a}+{b}",
                                         "resolved_on": P.DRY_DATES["resolve"],
                                         "resolution_notes": LABEL} for r in rs])
    rr = R.recon_check(v, a, b, rc, g)
    if rr["errors"]:
        raise SystemExit("\n".join(rr["errors"]))
    (rc / f"{a}__{b}.reconciliation.json").write_text(R._dump(rr))
    E.trail_record(v, g, rc, "S12", a, b, P.DRY_DATES["resolve"], LABEL)
    return n


def do(root: Path, name: str, **kw) -> dict:
    """One step of a scratch review, by the functions the real commands call."""
    D, E, P, R = (_load("fp_adjudication_design"), _load("fp_execution"),
                  _load("fp_protocol"), _load("fp_review"))
    C = _load("check_v22_fp_verdicts")
    a, b, adj = _ids()
    dates = P.DRY_DATES
    v, g, rc = _dirs(root)
    if root.resolve().is_relative_to(REPO):
        raise SystemExit("--root is a scratch directory outside the repository")
    if name == "import":
        role = kw["role"]
        who = {"first": a, "second": b}[role]
        out = E.return_import(kw["archive"], role, who, v, g, rc, sha256=kw.get("sha256"))
        if out["ok"]:
            E.trail_record(v, g, rc, "IMPORT", a, None if kw.get("single") else b,
                           dates["attest"], LABEL)
        return out
    if name == "lock":
        rep = C.check_dir(v)
        if rep["n_errors"]:
            raise SystemExit("the intake check finds errors; not locked")
        E.trail_record(v, g, rc, "S09", a, b, dates["attest"], LABEL)
        R.recon_lock(v, a, b, rc, today=lambda: dates["lock"], guess_dir=g)
        E.trail_record(v, g, rc, "S10", a, b, dates["lock"], LABEL)
        return {"ok": True}
    if name == "open":
        R.recon_open(v, a, b, rc, g)
        E.trail_record(v, g, rc, "S11", a, b, dates["lock"], LABEL)
        return {"ok": True}
    if name == "issue":
        out = D.adj_issue(v, g, rc, a, b, adj, kw.get("scope") or D.SCOPES[0], dates["lock"],
                          LABEL)
        return {**out, "ok": out["issued"]}
    if name == "audit":
        return D.adj_audit(rc, a, b, adj)
    if name == "fill":
        p = paths(rc, a, b, adj)
        fill(p["sheet"], kw["out"], kw.get("policy") or "hash", p["key"],
             kw.get("leave_open") or 0)
        return {"ok": True, "label": LABEL}
    if name == "apply":
        return D.adj_apply(v, g, rc, a, b, adj, kw["filled"], dates["resolve"],
                           bool(kw.get("dry_run")), adj, LABEL)
    if name == "revert":
        return revert(v, g, rc, a, b, adj, kw["reason"], dates["resolve"],
                      bool(kw.get("dry_run")), adj, LABEL)
    if name == "settle":
        return {"ok": True, "n_settled_by_the_placeholder_raters": settle(root),
                "label": LABEL}
    if name == "check":
        rr = R.recon_check(v, a, b, rc, g)
        return {"ok": not rr["errors"], "errors": rr["errors"]}
    if name == "close":
        if kw.get("single"):
            E.trail_record(v, g, rc, "S09", a, None, dates["attest"], LABEL)
        P.close(v, a, None if kw.get("single") else b, rc, g, today=lambda: dates["close"])
        E.trail_record(v, g, rc, "S13", a, None if kw.get("single") else b, dates["close"],
                       LABEL)
        return {"ok": True}
    if name == "seal":
        E.trail_seal(rc, a, None if kw.get("single") else b, LABEL)
        if not kw.get("single") and paths(rc, a, b, adj)["sheet"].is_file():
            D.adj_seal(rc, a, b, adj, dates["close"], LABEL)
        return {"ok": True}
    if name == "verify":
        errs = E.trail_verify(v, g, rc, a, None if kw.get("single") else b, LABEL)
        if not kw.get("single") and paths(rc, a, b, adj)["sheet"].is_file():
            errs += verify(rc, a, b, adj, LABEL)
        return {"ok": not errs, "errors": errs}
    if name == "reveal":
        return reveal(rc, a, b, adj, LABEL)
    if name == "receipt":
        return {**receipt(v, g, rc), "ok": True}
    if name == "next":
        out = next_step(_decision(bool(kw.get("single"))), v, g, rc, LABEL)
        return {**out, "ok": out["exit_code"] == 0}
    raise SystemExit(f"{name!r} is not a step")


# ---------------------------------------------------------------------------
# 3. the rehearsal: forward with a copy after every step, then back
WALK = [("W01", "the first rater's return is imported", "O04"),
        ("W02", "the second rater's return is imported", "O05"),
        ("W03", "intake check and lock", "O06"),
        ("W04", "the worksheet is opened", "O07"),
        ("W05", "the adjudication sheet is issued", "O08"),
        ("W06", "the adjudicator's file is applied", "O09"),
        ("W07", "the two raters settle the rest; the reconciliation is checked", "O10"),
        ("W08", "the review is closed", "O12"),
        ("W09", "both trails are sealed", "O12")]
MUTABLE = ("worksheet.csv", "TRAIL.jsonl", ".trail.jsonl")


def _listing(d: Path) -> dict[str, str]:
    return {q.relative_to(d).as_posix(): _sha_file(q) for q in sorted(d.rglob("*"))
            if q.is_file()}


def _seen_by(root: Path, single: bool = False) -> list[str]:
    """Which of the committed checks say something is wrong with the review under `root`.
    A check that cannot read what it needs counts as saying so."""
    E, P, R = _load("fp_execution"), _load("fp_protocol"), _load("fp_review")
    a, b, adj = _ids()
    b = None if single else b
    v, g, rc = _dirs(root)

    def closed():
        try:
            E.closed_review(v, g, rc, a, b)
        except SystemExit as ex:
            return [str(ex)]
        return []

    checks = {"protocol": lambda: P.verify(v, rc, g)["errors"],
              "review_trail": lambda: E.trail_verify(v, g, rc, a, b, LABEL),
              "closure": closed}
    if not single:
        checks["adjudication_trail"] = lambda: verify(rc, a, b, adj, LABEL)
        checks["reconciliation"] = lambda: R.recon_check(v, a, b, rc, g)["errors"]
    out = []
    for name, fn in checks.items():
        try:
            bad = bool(fn())
        except (SystemExit, OSError, KeyError, ValueError, TypeError):
            bad = True
        if bad:
            out.append(name)
    return out


def _refused(fn, code: str, ws: Path) -> bool:
    """Refused under `code` with and without writing, the worksheet's bytes unchanged."""
    h = _sha_file(ws) if ws.is_file() else None
    reps = []
    for dry in (True, False):
        try:
            reps.append(fn(dry))
        except SystemExit as ex:
            reps.append({"ok": False, "refused": [f"{code}: {ex}"]})
    return (all(not r["ok"] and any(x.startswith(code) for x in r["refused"]) for r in reps)
            and (_sha_file(ws) if ws.is_file() else None) == h)


def _finish(root: Path) -> None:
    for name in ("settle", "close", "seal"):
        do(root, name)


def rehearsal() -> dict:
    D, E, P = _load("fp_adjudication_design"), _load("fp_execution"), _load("fp_protocol")
    a, b, adj = _ids()
    dates = P.DRY_DATES
    before = E._repo_listing()
    rows: list[dict] = []

    def row(group: str, i: str, what: str, holds, **more) -> None:
        rows.append({"group": group, "id": i, "what": what, "ok": bool(holds), **more})

    with tempfile.TemporaryDirectory(prefix="fp_adj_rehearsal_") as td:
        t = Path(td)
        scratch(t / "s")
        co = t / "s" / "review"
        shas = {r: (t / "s" / f"{r}.sha256").read_text().strip() for r in ("first", "second")}
        filled = t / "filled.csv"
        snaps, lists, receipts, stages = [t / "snap_0"], [], [], []
        shutil.copytree(co, snaps[0])
        lists.append(_listing(co))
        receipts.append(receipt(*_dirs(co))["tree_sha256"])
        todo = [lambda: do(co, "import", role="first", archive=t / "s" / "first.tar",
                           sha256=shas["first"]),
                lambda: do(co, "import", role="second", archive=t / "s" / "second.tar",
                           sha256=shas["second"]),
                lambda: do(co, "lock"), lambda: do(co, "open"), lambda: do(co, "issue"),
                lambda: (do(co, "fill", out=filled), do(co, "apply", filled=filled))[1],
                lambda: do(co, "settle"), lambda: do(co, "close"), lambda: do(co, "seal")]
        forward = []
        for (i, what, want), fn in zip(WALK, todo, strict=True):
            rep = fn()
            snaps.append(t / f"snap_{len(snaps)}")
            shutil.copytree(co, snaps[-1])
            lists.append(_listing(co))
            receipts.append(receipt(*_dirs(co))["tree_sha256"])
            stage = do(co, "next")["stage"]
            stages.append(stage)
            was, now = lists[-2], lists[-1]
            forward.append({
                "id": i, "what": what, "ok": bool(rep["ok"]) and stage == want,
                "stage_after": stage, "expected_stage_after": want,
                "adds": sorted(set(now) - set(was)),
                "changes": sorted(k for k in now if k in was and now[k] != was[k]),
                "removes": sorted(set(was) - set(now))})
        final = snaps[-1]
        p = paths(_dirs(co)[2], a, b, adj)
        n_items = json.loads(p["key"].read_text())["n_items"]
        row("forward", "F01", "every step is accepted and leaves the review at the stage "
                              "the owner's reading names", all(f["ok"] for f in forward))
        row("forward", "F02", "no step removes a file, and the only files a later step "
                              "changes are the worksheet and the two trails",
            all(not f["removes"] and all(c.endswith(MUTABLE) for c in f["changes"])
                for f in forward))
        row("forward", "F03", "the closed and sealed review passes every check",
            _seen_by(final) == [])
        row("forward", "F04", "the receipt differs after every step",
            len(set(receipts)) == len(receipts))

        # one step undone inside the closed review, everything after it left in place
        undone = []
        for k, f in enumerate(forward, 1):
            c = t / f"undo_{k}"
            shutil.copytree(final, c)
            for rel in f["adds"]:
                (c / rel).unlink()
            for rel in f["changes"]:
                shutil.copyfile(snaps[k - 1] / rel, c / rel)
            seen = _seen_by(c)
            undone.append({"id": f["id"], "what": f["what"], "seen_by": seen,
                           "ok": bool(seen)})
        # the whole review returned to the state before a step
        rolled = []
        keep = [q for q in final.rglob("*") if q.name.endswith(
            (".closure.json", ".anchor.json", ".trail_anchor.json"))]
        for k, f in enumerate(forward, 1):
            c = t / f"roll_{k}"
            shutil.copytree(snaps[k - 1], c)
            same = receipt(*_dirs(c))["tree_sha256"] == receipts[k - 1]
            for q in keep:
                (c / q.relative_to(final)).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(q, c / q.relative_to(final))
            seen = _seen_by(c)
            rolled.append({
                "id": f["id"], "what": f["what"],
                "the_files_are_those_of_the_earlier_state_byte_for_byte": same,
                "receipt_differs_from_the_one_after_the_step":
                    receipts[k - 1] != receipts[k],
                "seen_with_the_closure_and_the_anchors_kept_by": seen,
                "ok": same and receipts[k - 1] != receipts[k] and bool(seen)})

        # the recorded reversal
        def at(n: int, name: str) -> Path:
            c = t / name
            shutil.copytree(snaps[n], c)
            return c

        def rv(c: Path, dry: bool, **kw) -> dict:
            v, g, rc = _dirs(c)
            return revert(v, g, rc, a, b, kw.get("who", adj), kw.get("reason", REASONS[1]),
                          kw.get("on", dates["resolve"]), dry, kw.get("named", adj), LABEL)

        def ws(c: Path) -> Path:
            return paths(_dirs(c)[2], a, b, adj)["worksheet"]

        c = at(6, "rev")
        v, g, rc = _dirs(c)
        pc = paths(rc, a, b, adj)
        r0 = receipt(v, g, rc)["tree_sha256"]
        dry = rv(c, True)
        row("reversal", "R01", "a dry run of the reversal accepts, counts every answered "
                               "item and writes nothing",
            dry["ok"] and not dry["written"] and dry["n_items_taken_back"] == n_items
            and receipt(v, g, rc)["tree_sha256"] == r0)
        real = rv(c, False)
        row("reversal", "R02", "the reversal leaves the worksheet byte for byte as it was "
                               "when the sheet was issued, and the adjudicator's file in "
                               "place with its bytes",
            real["ok"] and real["written"] and real["worksheet_is_as_issued"]
            and _sha_file(pc["worksheet"]) == lists[5][f"reconciliation/{pc['worksheet'].name}"]
            and _sha_file(pc["filled"]) == lists[6][f"reconciliation/{pc['filled'].name}"])
        row("reversal", "R03", "the trail with the reversal verifies here, and `adj-verify` "
                               "of D172, which knows no reversal, does not pass it",
            verify(rc, a, b, adj, LABEL) == [] and bool(D.adj_verify(rc, a, b, adj, LABEL)))
        row("reversal", "R04", "a second reversal is refused (X02)",
            _refused(lambda d: rv(c, d), "X02", pc["worksheet"]))
        row("reversal", "R05", "the sheet is void: its file is not applied again (K07)",
            _refused(lambda d: do(c, "apply", filled=filled, dry_run=d), "K07",
                     pc["worksheet"]))
        nx = do(c, "next")
        row("reversal", "R06", "the reading sends what is open to the two raters and names "
                               "no import",
            nx["stage"] == "O08" and nx["after_the_sheet"]["sheet"] == "void"
            and nx["waits_on"] == "raters" and nx["exit_code"] == 2)
        _finish(c)
        cnt = E.adjudication(v, g, rc, a, b, "adjudicate", adj)
        row("reversal", "R07", "settled by the two raters, the review closes, both trails "
                               "verify, no row is resolved by a third person, and the "
                               "readings of D163 are computed",
            _seen_by(c) == [] and cnt["ok"] and cnt["n_resolved_by_a_third_person"] == 0
            and bool(E.sensitivity(v, g, rc, a, b)["share_defensible_by_cell"]))
        rvl = reveal(rc, a, b, adj, LABEL)
        row("reversal", "R08", "the reveal of a sheet taken back counts nothing",
            rvl["ok"] and rvl["void"] and "n" not in rvl)
        done = t / "rev_done"
        shutil.copytree(c, done)

        def refusal(i, what, code, n=6, alter=None, **kw):
            c2 = at(n, f"ref_{i}")
            if alter:
                alter(c2)
            row("reversal_refused", i, what, _refused(lambda d: rv(c2, d, **kw), code, ws(c2)),
                expected_check=code)

        def pz(c2):
            return paths(_dirs(c2)[2], a, b, adj)

        refusal("X-A", "nothing was applied yet", "X02", n=5)
        refusal("X-B", "the review is closed and sealed", "X03", n=9)
        refusal("X-C", "a reason that is not on the list", "X04", reason="because")
        refusal("X-D", "an adjudicator the owner did not name", "X05", named="someone_else")
        refusal("X-E", "a date before the import", "X06", on="1999-12-31")
        refusal("X-F", "the adjudicator's file changed after the import", "X07",
                alter=lambda c2: pz(c2)["filled"].write_bytes(
                    pz(c2)["filled"].read_bytes() + b"\n"))
        refusal("X-G", "a code under the adjudicator's id changed in the worksheet", "X07",
                alter=lambda c2: E._edit_rows(pz(c2)["worksheet"], lambda rs: next(
                    r for r in rs if r["resolved_by"] == adj).update(
                        resolved_verdict=next(x for x in sorted(_load(
                            "check_v22_fp_verdicts").CODES) if x not in (
                                next(r for r in rs if r["resolved_by"] == adj)[
                                    "resolved_verdict"],)))))
        refusal("X-H", "a rater's verdict file changed after the lock", "X08",
                alter=lambda c2: (_dirs(c2)[0] / f"{a}.csv").write_bytes(
                    (_dirs(c2)[0] / f"{a}.csv").read_bytes() + b"\n"))
        refusal("X-I", "the adjudication trail removed", "X01",
                alter=lambda c2: pz(c2)["trail"].unlink())
        refusal("X-J", "the key edited: every side the first rater's", "A04",
                alter=lambda c2: E._edit_json(pz(c2)["key"], lambda k: k.update(
                    x_is={i: "a" for i in k["x_is"]})))

        def tamper(i, what, alter, expect=True):
            c2 = t / f"tam_{i}"
            shutil.copytree(done, c2)
            alter(pz(c2))
            seen = _seen_by(c2)
            row("reversal_altered", i, what, bool(seen) == expect, seen_by=seen)

        def put_back(q):
            src = {r["fp_id"]: r for r in D._ws_rows(ws(snaps[6]))}
            one = next(i for i, r in src.items() if r["resolved_by"] == adj)
            E._edit_rows(q["worksheet"], lambda rs: [src[one] if r["fp_id"] == one else r
                                                     for r in rs])

        def cut_revert(q):
            ls = q["trail"].read_text().splitlines(keepends=True)
            q["trail"].write_text("".join(x for x in ls if '"ADJ_REVERT"' not in x))

        tamper("T-A", "the reason in the reversal's record changed to another on the list",
               lambda q: E._edit_json(q["revert"], lambda o: o.update(reason=REASONS[0])))
        tamper("T-B", "the reversal's record removed", lambda q: q["revert"].unlink())
        tamper("T-C", "the reversal's entry cut out of the trail", cut_revert)
        tamper("T-D", "one of the adjudicator's codes put back into the worksheet", put_back)
        tamper("T-E", "nothing altered", lambda q: None, expect=False)

        # the reveal
        row("reveal", "L-A", "before the closure the reveal is refused (L01)",
            any(x.startswith("L01") for x in reveal(_dirs(snaps[7])[2], a, b, adj,
                                                    LABEL)["refused"]))
        row("reveal", "L-B", "closed but not sealed, the reveal is refused (L01)",
            any(x.startswith("L01") for x in reveal(_dirs(snaps[8])[2], a, b, adj,
                                                    LABEL)["refused"]))
        base = reveal(_dirs(final)[2], a, b, adj, LABEL)
        direct = sum(r["resolved_verdict"] == r["verdict_a"]
                     for r in D._ws_rows(ws(final)) if r["resolved_by"] == adj)
        row("reveal", "L-C", "closed and sealed, every answered item is counted once by "
                             "position and once by rater, and the count by rater is the "
                             "one read directly off the worksheet",
            base["ok"] and base["n_answered"] == n_items
            and base["n"]["shown_first"] + base["n"]["shown_second"] == n_items
            and base["n"]["first_rater"] + base["n"]["second_rater"] == n_items
            and base["n"]["first_rater"] == direct)
        c2 = at(9, "rev_key")
        E._edit_json(pz(c2)["key"], lambda k: k.update(
            x_is={i: "b" if s == "a" else "a" for i, s in k["x_is"].items()}))
        row("reveal", "L-D", "with every side of the key exchanged the reveal is refused "
                             "(L02): a key that does not belong to the sheet counts nothing",
            any(x.startswith("L02") for x in reveal(_dirs(c2)[2], a, b, adj,
                                                    LABEL)["refused"]))
        planted = {}
        for pol, field in (("shown_first", "shown_first"), ("first_rater", "first_rater"),
                           ("neither", "neither_shown_code")):
            c2 = at(5, f"plant_{pol}")
            f2 = t / f"filled_{pol}.csv"
            do(c2, "fill", out=f2, policy=pol)
            do(c2, "apply", filled=f2)
            _finish(c2)
            rep = reveal(_dirs(c2)[2], a, b, adj, LABEL)
            planted[pol] = rep.get("n")
            row("reveal", f"L-{pol}", f"a placeholder adjudicator that always answers "
                                      f"`{pol}` is counted as such on every item",
                rep["ok"] and rep["n"][field] == n_items and _seen_by(c2) == []
                and (pol != "neither" or rep["n"]["first_rater"]
                     + rep["n"]["second_rater"] == 0))

        # an item left open by the adjudicator
        c2 = at(5, "open_item")
        f2 = t / "filled_open.csv"
        do(c2, "fill", out=f2, leave_open=1)
        ap = do(c2, "apply", filled=f2)
        raw = D.owner_next(_decision(), [], *_dirs(c2), label=LABEL)
        nx = do(c2, "next")
        full = t / "filled_full.csv"
        do(c2, "fill", out=full)
        again = _refused(lambda d: do(c2, "apply", filled=full, dry_run=d), "K07", ws(c2))
        row("open_item", "N01", "with one item left open by the adjudicator, the reading of "
                                "D172 still names the import and the adjudicator, and that "
                                "import is refused (K07): a finding about the reading",
            ap["ok"] and ap["n_left_open_by_the_adjudicator"] == 1 and raw["stage"] == "O08"
            and raw["waits_on"] == "adjudicator" and again)
        row("open_item", "N02", "the reading here names the two raters and the worksheet",
            nx["after_the_sheet"]["sheet"] == "applied" and nx["waits_on"] == "raters")
        _finish(c2)
        cnt = E.adjudication(*_dirs(c2), a, b, "adjudicate", adj)
        row("open_item", "N03", "settled by the two raters, the review closes and every "
                                "check passes; the count of D163 shows the rows a third "
                                "person resolved",
            _seen_by(c2) == [] and cnt["ok"]
            and cnt["n_resolved_by_a_third_person"] == n_items - 1)

        # one rater
        s1 = t / "single"
        for d in _dirs(s1):
            d.mkdir(parents=True)
        st = [do(s1, "next", single=True)["stage"]]
        do(s1, "import", role="first", archive=t / "s" / "first.tar", sha256=shas["first"],
           single=True)
        st.append(do(s1, "next", single=True)["stage"])
        do(s1, "close", single=True)
        st.append(do(s1, "next", single=True)["stage"])
        do(s1, "seal", single=True)
        row("single_rater", "S01", "one rater: the reading goes O03, O11, O12, the review "
                                   "closes and its trail is sealed and verifies",
            st == ["O03", "O11", "O12"] and _seen_by(s1, single=True) == [],
            stages=st)
        cli = cli_walk(t / "cli")
    row("repository", "Z01", "the repository's verdict, reconciliation and guess "
                             "directories are as they were, and `verify` says not_started",
        E._repo_listing() == before and P.verify()["state"] == "not_started")
    rec = {
        "schema": SCHEMA, "kind": "adjudication_rehearsal", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("the review with a blind adjudication walked forward on placeholder codes "
                 "with a copy after every step, then taken back in three ways; the reveal; "
                 "one rater; the same walk as commands. Says nothing about any claim, arm "
                 "or model"),
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": E._pin_sha(),
        "label_on_every_filled_row": LABEL, "placeholder_ids": [a, b, adj],
        "written_in": "a temporary directory, deleted",
        "counts_of_the_placeholder_pattern": {
            "n_items_on_the_sheet": n_items, "reveal": base.get("n"),
            "reveal_of_the_planted_adjudicators": planted},
        "forward": forward, "one_step_undone_in_the_closed_review": undone,
        "whole_review_returned_to_before_a_step": rolled, "rows": rows,
        "commands": cli, "holds_a_code_or_an_item": False,
        "not_seen": ("a review returned whole to an earlier state, with the closure and "
                     "the anchors removed as well, is that earlier state byte for byte: "
                     "nothing computed from the files can tell. What tells is something "
                     "kept outside them: the commit of each step, or a receipt written "
                     "down after it"),
    }
    rec["ok"] = (all(x["ok"] for x in rows) and all(x["ok"] for x in forward)
                 and all(x["ok"] for x in undone) and all(x["ok"] for x in rolled)
                 and all(x["ok"] for x in cli))
    return rec


# ---------------------------------------------------------------------------
# 4. the same walk as commands
ME = "$PY scripts/fp_adjudication_rehearsal.py"
CLI = [  # (arguments, expected exit code, what a person does at this point)
    ("scratch --out $T", 0, "two placeholder raters and an empty review"),
    ("next --root $T/review", 0, None),
    (("import --root $T/review --role first --archive $T/first.tar "
     "--sha256 $(cat $T/first.sha256)"), 0, "a rater returns an archive"),
    ("next --root $T/review", 2, None),
    (("import --root $T/review --role second --archive $T/second.tar "
     "--sha256 $(cat $T/second.sha256)"), 0, None),
    ("lock --root $T/review", 0, None),
    ("open --root $T/review", 0, None),
    ("next --root $T/review", 0, None),
    ("issue --root $T/review", 0, None),
    ("audit --root $T/review", 0, None),
    ("receipt --root $T/review", 0, "the owner writes the hash down outside the files"),
    ("next --root $T/review", 2, None),
    ("fill --root $T/review --out $T/filled.csv", 0,
     "stands in for the adjudicator: placeholder codes"),
    ("apply --root $T/review --filled $T/filled.csv --dry-run", 0, None),
    ("apply --root $T/review --filled $T/filled.csv", 0, None),
    ("!cp -r $T/review $T/taken_back", 0, "a copy, to take the import back on"),
    ("settle --root $T/review", 0, "stands in for the two raters: placeholder codes"),
    ("check --root $T/review", 0, None),
    ("close --root $T/review", 0, None),
    ("reveal --root $T/review", 1, "refused: closed, not sealed"),
    ("seal --root $T/review", 0, None),
    ("verify --root $T/review", 0, None),
    ("reveal --root $T/review", 0, None),
    ("revert --root $T/review --reason wrong_file_applied", 1, "refused: closed"),
    ("revert --root $T/taken_back --reason wrong_file_applied --dry-run", 0, None),
    ("revert --root $T/taken_back --reason wrong_file_applied", 0, None),
    ("verify --root $T/taken_back", 0, "an open review with a reversal verifies"),
    ("apply --root $T/taken_back --filled $T/filled.csv", 1, "refused: the sheet is void"),
    ("next --root $T/taken_back", 2, None),
    ("settle --root $T/taken_back", 0, None),
    ("close --root $T/taken_back", 0, None),
    ("seal --root $T/taken_back", 0, None),
    ("verify --root $T/taken_back", 0, None),
    ("reveal --root $T/taken_back", 0, "void: counts nothing"),
]


def steps_sh() -> str:
    out = ["#!/usr/bin/env bash",
           (f"# {DECISION}: the blind adjudication as commands, on placeholder codes in a "
           "scratch directory."),
           (f"# Generated by {SCRIPT}; do not edit. Writes nothing in the repository. `fill` "
           "and `settle`"),
           ("# stand in for people; nothing here is a verdict. Exit 0: every command ended "
           "as expected."),
           "set -u",
           'cd "$(dirname "$0")/../../../.."',
           'PY="${PYTHON:-uv run python}"',
           'TOP="$(mktemp -d)"',
           'T="$TOP/s"',
           "trap 'rm -rf \"$TOP\"' EXIT",
           "bad=0",
           ("step() { want=$1; shift; echo \"+ $*\"; \"$@\" >\"$TOP/out.txt\" 2>&1; got=$?; "
           "tail -n 1 \"$TOP/out.txt\"; "
           "if [ \"$got\" != \"$want\" ]; then echo \"  exit $got, expected $want\"; "
           "bad=1; fi; }")]
    for args, want, note in CLI:
        if note:
            out.append(f"# {note}")
        out.append(f"step {want} {args[1:]}" if args.startswith("!")
                   else f"step {want} {ME} {args}")
    out += [('if [ "$bad" = 0 ]; then echo "fp adjudication rehearsal as commands: ok"; '
            'else echo "fp adjudication rehearsal as commands: NOT OK"; fi'), "exit $bad", ""]
    return "\n".join(out)


def cli_walk(t: Path) -> list[dict]:
    """Every line of `OWNER_REHEARSAL.sh` through `main`, in this process."""
    out = []
    for args, want, _note in CLI:
        words = [w.replace("$T", str(t)) for w in args.split()]
        k = 0
        while k < len(words):                 # $(cat file)
            if words[k].startswith("$(cat"):
                words[k:k + 2] = [Path(words[k + 1].rstrip(")")).read_text().strip()]
            k += 1
        if args.startswith("!cp"):
            shutil.copytree(words[2], words[3])
            got = 0
        else:
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    got = main(words)
                except SystemExit as ex:
                    got = ex.code if isinstance(ex.code, int) else 1
        out.append({"command": args.lstrip("!"), "expected_exit": want, "exit": got,
                    "ok": got == want})
    return out


# ---------------------------------------------------------------------------
# 5. separation limits: properties of the committed sample and of the sheet, no verdict
def _var_terms(s: dict, N: int) -> list[Fraction]:
    """The exact variance the stratum adds to the weighted share, for each count K."""
    Nh, n = s["size"], s["sampled"]
    if Nh == n:
        return [Fraction(0)] * (Nh + 1)
    f = Fraction(Nh, N) ** 2 * Fraction(Nh - n, Nh - 1) / n
    return [f * Fraction(K, Nh) * (1 - Fraction(K, Nh)) for K in range(Nh + 1)]


def allocation(strata: list[dict], total: int, largest: bool) -> list[int]:
    """The counts per stratum, summing to `total`, under which the estimate's exact
    variance is smallest or largest. Exact arithmetic; ties go to the first stratum."""
    N = sum(s["size"] for s in strata)
    best: dict[int, tuple[Fraction, list[int]]] = {0: (Fraction(0), [])}
    for s in strata:
        terms, nxt = _var_terms(s, N), {}
        for got, (var, ks) in sorted(best.items()):
            for K, v in enumerate(terms):
                if got + K > total:
                    break
                cand = var + v
                old = nxt.get(got + K)
                if old is None or (cand > old[0] if largest else cand < old[0]):
                    nxt[got + K] = (cand, [*ks, K])
        best = nxt
    return best[total][1]


def exact_bounds(Nh: int, n: int, alpha: float) -> list[tuple[int, int]]:
    """For each count seen among the n drawn, the counts in the stratum that neither tail
    rejects at alpha/2 each. A stratum judged in full has no uncertainty."""
    D = _load("fp_adjudication_design")
    if Nh == n:
        return [(k, k) for k in range(n + 1)]
    pm = [D._hyper(Nh, K, n) for K in range(Nh + 1)]
    out = []
    for k in range(n + 1):
        ok = [K for K in range(Nh + 1) if sum(pm[K][k:]) > alpha / 2
              and sum(pm[K][:k + 1]) > alpha / 2]
        out.append((min(ok), max(ok)))
    return out


def reading(strata: list[dict], Ks: list[int], z: float, level: float,
            bracket: tuple[float, float] | None = None) -> dict:
    """Every sample the design can draw under the counts `Ks`, with its probability: the
    normal interval of D172 and the interval built from exact bounds per stratum."""
    D = _load("fp_adjudication_design")
    N = sum(s["size"] for s in strata)
    truth = sum(Ks) / N
    open_ = sum(s["sampled"] < s["size"] for s in strata)
    bounds = [exact_bounds(s["size"], s["sampled"], (1 - level) / max(open_, 1))
              for s in strata]
    pm = [D._hyper(s["size"], K, s["sampled"]) for s, K in zip(strata, Ks, strict=True)]
    acc = dict.fromkeys(("m1", "m2", "cn", "wn", "ce", "we", "an", "bn", "ae", "be"), 0.0)
    for ks in itertools.product(*(range(s["sampled"] + 1) for s in strata)):
        pr = math.prod(pm[i][k] for i, k in enumerate(ks))
        if pr == 0.0:
            continue
        e, lo, hi = D.interval(strata, ks, z)
        el = sum(bounds[i][k][0] for i, k in enumerate(ks)) / N
        eh = sum(bounds[i][k][1] for i, k in enumerate(ks)) / N
        acc["m1"] += pr * e
        acc["m2"] += pr * e * e
        acc["cn"] += pr * (lo - 1e-12 <= truth <= hi + 1e-12)
        acc["wn"] += pr * (hi - lo)
        acc["ce"] += pr * (el - 1e-12 <= truth <= eh + 1e-12)
        acc["we"] += pr * (eh - el)
        if bracket:
            acc["an"] += pr * (lo >= bracket[1] - 1e-12)
            acc["bn"] += pr * (hi <= bracket[0] + 1e-12)
            acc["ae"] += pr * (el >= bracket[1] - 1e-12)
            acc["be"] += pr * (eh <= bracket[0] + 1e-12)
    out = {"counts_per_stratum": list(Ks), "share": _r(truth),
           "sd_of_the_estimate": _r(math.sqrt(max(0.0, acc["m2"] - acc["m1"] ** 2))),
           "normal": {"coverage": _r(acc["cn"]), "mean_half_width": _r(acc["wn"] / 2)},
           "exact_bounds": {"coverage": _r(acc["ce"]), "mean_half_width": _r(acc["we"] / 2)}}
    if bracket:
        out["normal"].update(p_on_the_changed_side=_r(acc["an"]),
                             p_on_the_unchanged_side=_r(acc["bn"]))
        out["exact_bounds"].update(p_on_the_changed_side=_r(acc["ae"]),
                                   p_on_the_unchanged_side=_r(acc["be"]))
    return out


SPREADS = ("same_share_in_every_stratum", "least_variable", "most_variable")


def _grid(strata: list[dict], z: float, level: float, bracket=None) -> list[dict]:
    D = _load("fp_adjudication_design")
    out = []
    for q in D.SHARE_GRID:
        uni = D.scenario_counts(strata, q)
        tot = sum(uni)
        out.append({"scenario_share": float(q), **{
            name: reading(strata, Ks, z, level, bracket) for name, Ks in zip(
                SPREADS, (uni, allocation(strata, tot, False), allocation(strata, tot, True)),
                strict=True)}})
    return out


def reveal_power(n_max: int) -> dict:
    """The exact two-sided binomial test of the reveal: how many answered items it needs to
    tell a preference from a coin."""
    D = _load("fp_adjudication_design")
    reject = {n: [k for k in range(n + 1) if D._binom_two_sided(k, n) < REVEAL_ALPHA]
              for n in range(1, n_max + 1)}

    def power(n: int, th: float) -> float:
        return sum(math.comb(n, k) * th ** k * (1 - th) ** (n - k) for k in reject[n])

    rows = []
    for th in PREFERENCES:
        pw = {n: power(n, th) for n in reject}
        stays = next((n for n in sorted(pw) if all(pw[m] >= D.POWER_AT - 1e-12
                                                   for m in pw if m >= n)), None)
        rows.append({"preference": th,
                     "smallest_n_from_which_the_power_stays_at_or_above_it": stays,
                     "power_at": {str(n): _r(pw[n]) for n in (5, 10, 20, 40, n_max)
                                  if n <= n_max}})
    return {"alpha": REVEAL_ALPHA, "power": D.POWER_AT, "n_at_most": n_max,
            "smallest_n_at_which_any_outcome_is_below_alpha": next(
                (n for n in sorted(reject) if reject[n]), None),
            "preferences": rows,
            "what": ("n is the number of answered items on the adjudication sheet: the "
                     "disagreements across the defensible boundary, which nobody knows "
                     "before two people have judged. It is at most the number of items "
                     "both raters judge. `preference` is the probability, per item, of "
                     "the favoured side: the code shown first, or one rater's code")}


def limits() -> dict:
    D = _load("fp_adjudication_design")
    audit = json.loads((REPO / AUDIT_JSON).read_text())
    power = json.loads((REPO / POWER_JSON).read_text())
    z = NormalDist().inv_cdf(0.5 + D.LEVEL / 2)
    dom = D._domains(audit)
    cells = {}
    for cell, d in dom.items():
        grid = _grid(d["all"], z, D.LEVEL)
        inner = [(g["scenario_share"], s, g[s]) for g in grid for s in SPREADS
                 if 0 < g[s]["share"] < 1]

        def low(kind, inner=inner):
            q, s, r = min(inner, key=lambda x: x[2][kind]["coverage"])
            return {"coverage": r[kind]["coverage"], "at_scenario_share": q, "spread": s}

        cells[cell] = {
            "n_false_positives": sum(s["size"] for s in d["all"]),
            "n_sampled": sum(s["sampled"] for s in d["all"]),
            "sd_of_the_estimate_largest": {s: max(g[s]["sd_of_the_estimate"] for g in grid)
                                           for s in SPREADS},
            "lowest_coverage": {k: low(k) if inner else None
                                for k in ("normal", "exact_bounds")},
            "mean_half_width_largest": {
                k: max(g[s][k]["mean_half_width"] for g in grid for s in SPREADS)
                for k in ("normal", "exact_bounds")},
            "grid": grid}
    contrasts = {}
    for h, c in sorted(power["contrasts"].items()):
        if c["reading"] != "decision_moves_inside_a_bracket":
            contrasts[h] = {"reading": c["reading"]}
            continue
        br = (c["threshold"]["decision_kept_up_to_q"], c["threshold"]["decision_changed_from_q"])
        grid = _grid(dom[c["cell"]]["agent_originated"], z, D.LEVEL, br)
        placed = {}
        for kind in ("normal", "exact_bounds"):
            for s in SPREADS:
                up = [g["scenario_share"] for g in grid
                      if g[s][kind]["p_on_the_changed_side"] >= D.POWER_AT]
                down = [g["scenario_share"] for g in grid
                        if g[s][kind]["p_on_the_unchanged_side"] >= D.POWER_AT]
                placed[f"{kind}|{s}"] = {
                    "interval": kind, "spread": s,
                    "smallest_scenario_share_placed_on_the_changed_side":
                        min(up) if up else None,
                    "largest_scenario_share_placed_on_the_unchanged_side":
                        max(down) if down else None,
                    "scenario_shares_not_placed_on_either_side": [
                        g["scenario_share"] for g in grid
                        if g["scenario_share"] not in up and g["scenario_share"] not in down]}
        contrasts[h] = {"reading": c["reading"], "cell": c["cell"], "bracket": list(br),
                        "placed": placed, "grid": grid}
    return {
        "schema": SCHEMA, "kind": "separation_limits", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("properties of the committed audit sample and of an adjudication sheet "
                 "under stated scenarios. No verdict exists and none is assumed; no figure "
                 "here is about any claim, arm or model"),
        "inputs": {AUDIT_JSON: _sha_file(REPO / AUDIT_JSON),
                   POWER_JSON: _sha_file(REPO / POWER_JSON)},
        "hand_audit_status_when_written": audit["hand_audit"]["status"],
        "level": D.LEVEL, "power": D.POWER_AT,
        "spreads": {
            "same_share_in_every_stratum": "the scenario of D172",
            "least_variable": ("the same number of defensible false positives in the cell, "
                               "placed in the strata where the estimate's exact variance "
                               "is smallest"),
            "most_variable": "the same number, placed where that variance is largest",
            "limit": ("three placements per share, not every placement: the lowest "
                      "coverage over all of them is not computed")},
        "intervals": {
            "normal": "the interval of D172 (variance formula of D064)",
            "exact_bounds": ("per stratum not judged in full, the counts that neither tail "
                             "of the hypergeometric distribution rejects, at the level "
                             "split evenly over those strata; the bounds are added. Its "
                             "coverage is at least the level by construction and is "
                             "computed here as well. It is wider on most scenarios, "
                             "not on all")},
        "computed": ("every sample the design can draw is enumerated with its probability; "
                     "the placements are found in exact arithmetic; nothing is simulated"),
        "cells": cells, "contrasts": contrasts,
        "reveal": reveal_power(audit["sampling"]["n_reliability"]),
    }


# ---------------------------------------------------------------------------
# 6. the pages
def _yes(v, bad="NO") -> str:
    return "yes" if v else bad


def record_md(rec: dict) -> str:
    L = [f"# The blind adjudication walked forward and taken back ({DECISION})", "",
         (f"Generated by `{SCRIPT}`; do not edit. POST HOC, exploratory. Run by a program on "
         "placeholder codes in a temporary directory that is deleted. Nobody has judged "
         "anything; nothing here is a verdict, a review or an estimate, and no count below "
         "is about any claim, arm or model."), "",
         f"Record: **{'ok' if rec['ok'] else 'NOT OK'}**.", "",
         "## Forward: what each step writes", "",
         "| step | what | stage after | adds | changes | ok |", "|---|---|---|---|---|---|"]
    for f in rec["forward"]:
        L.append(f"| {f['id']} | {f['what']} | {f['stage_after']} | "
                 + "<br>".join(f"`{x}`" for x in f["adds"]) + " | "
                 + "<br>".join(f"`{x}`" for x in f["changes"]) + f" | {_yes(f['ok'])} |")
    L += ["", "No step removes a file.", "",
          "## One step undone inside the closed review", "",
          ("The files a step added are removed and the files it changed are put back, with "
          "everything written after it left in place. `seen by` lists the committed checks "
          "that then say something is wrong."), "",
          "| step undone | seen by | seen |", "|---|---|---|"]
    for u in rec["one_step_undone_in_the_closed_review"]:
        L.append(f"| {u['id']} {u['what']} | {', '.join(u['seen_by']) or 'nothing'} | "
                 f"{_yes(u['ok'])} |")
    L += ["", "## The whole review returned to the state before a step", "",
          rec["not_seen"] + ".", "",
          ("| returned to before | byte for byte the earlier state | receipt differs | with "
          "the closure and the anchors kept, seen by |"), "|---|---|---|---|"]
    for u in rec["whole_review_returned_to_before_a_step"]:
        L.append(f"| {u['id']} | "
                 f"{_yes(u['the_files_are_those_of_the_earlier_state_byte_for_byte'])} | "
                 f"{_yes(u['receipt_differs_from_the_one_after_the_step'])} | "
                 f"{', '.join(u['seen_with_the_closure_and_the_anchors_kept_by']) or 'nothing'}"
                 " |")
    titles = {"forward": "The forward walk", "reversal": "The recorded reversal (`revert`)",
              "reversal_refused": "Reversals that are refused",
              "reversal_altered": "A closed review with a reversal, altered",
              "reveal": "The reveal", "open_item": "An item the adjudicator left open",
              "single_rater": "One rater", "repository": "The repository"}
    for group, title in titles.items():
        L += ["", f"## {title}", "", "| id | what | holds |", "|---|---|---|"]
        L += [f"| {x['id']} | {x['what']} | {_yes(x['ok'])} |"
              for x in rec["rows"] if x["group"] == group]
    c = rec["counts_of_the_placeholder_pattern"]
    L += ["", "## Counts of the placeholder pattern", "",
          ("Hashes of a fixed string and an item id, not judgments. Printed so that the "
          "reveal's arithmetic can be read."), "",
          ("| placeholder adjudicator | items | shown first | shown second | neither shown "
          "code | first rater's | second rater's |"), "|---|---:|---:|---:|---:|---:|---:|"]
    for name, n in (("hash", c["reveal"]),
                    *sorted(c["reveal_of_the_planted_adjudicators"].items())):
        L.append(f"| `{name}` | {c['n_items_on_the_sheet']} | {n['shown_first']} | "
                 f"{n['shown_second']} | {n['neither_shown_code']} | {n['first_rater']} | "
                 f"{n['second_rater']} |")
    L += ["", "## The same walk as commands", "",
          f"`{STEPS_SH}` holds these lines; each was run through the script's entry point.",
          "", "| command | exit | expected | ok |", "|---|---:|---:|---|"]
    L += [f"| `{x['command']}` | {x['exit']} | {x['expected_exit']} | {_yes(x['ok'])} |"
          for x in rec["commands"]]
    return "\n".join(L) + "\n"


def limits_md(lim: dict) -> str:
    L = [f"# What the sample and the sheet can separate, before any verdict ({DECISION})", "",
         (f"Generated by `{SCRIPT}` from `{AUDIT_JSON}` and the thresholds of `{POWER_JSON}`; "
         "do not edit. POST HOC, exploratory. Nobody has judged anything "
         f"(`hand_audit.status`: `{lim['hand_audit_status_when_written']}`). Every figure "
         "is a property of the committed sample or of a sheet of n items under a stated "
         "scenario. None is about a claim, an arm or a model, and none is an expectation "
         "of what a person will find."), "",
         f"- level {lim['level']}, power {lim['power']}"]
    L += [f"- spread `{k}`: {v}" for k, v in lim["spreads"].items()]
    L += [f"- interval `{k}`: {v}" for k, v in lim["intervals"].items()]
    L += [f"- how: {lim['computed']}", "",
          "## Per cell: a share that differs by stratum, and an interval that holds", "",
          ("| cell | largest sd, same share | least variable | most variable | lowest "
          "coverage, normal | at share, spread | lowest coverage, exact bounds | largest "
          "mean half-width, normal | exact bounds |"),
          "|---|---:|---:|---:|---:|---|---:|---:|---:|"]
    for cell, c in lim["cells"].items():
        sd, lo, hw = (c["sd_of_the_estimate_largest"], c["lowest_coverage"],
                      c["mean_half_width_largest"])
        n, e = lo["normal"], lo["exact_bounds"]
        L.append(f"| `{cell.replace('|', ' / ')}` | {sd[SPREADS[0]]} | {sd[SPREADS[1]]} | "
                 f"{sd[SPREADS[2]]} | {n['coverage'] if n else ''} | "
                 + (f"{n['at_scenario_share']}, `{n['spread']}`" if n else "")
                 + f" | {e['coverage'] if e else ''} | {hw['normal']} | "
                 f"{hw['exact_bounds']} |")
    L += ["", ("Where the normal interval's lowest coverage is below the level, a share "
              "quoted with it is quoted with that column. The interval from exact bounds "
              "holds at the level on every scenario computed; the last two columns "
              "say what it costs in width."), "",
          "## Registered contrasts: where a share is placed, by interval and by spread", ""]
    for h, c in lim["contrasts"].items():
        if "placed" not in c:
            L.append(f"- **{h}**: no share on the committed grid of D064 moves the "
                     "decision (D172); nothing to place.")
            continue
        L += [(f"- **{h}**: cell `{c['cell']}`, the decision changes between q = "
              f"{c['bracket'][0]} and q = {c['bracket'][1]} (D172)."), "",
              ("  | interval | spread | placed on the unchanged side up to | placed on the "
              "changed side from | not placed at |"), "  |---|---|---:|---:|---|"]
        for p in c["placed"].values():
            L.append(
                f"  | {p['interval']} | `{p['spread']}` | "
                f"{p['largest_scenario_share_placed_on_the_unchanged_side']} | "
                f"{p['smallest_scenario_share_placed_on_the_changed_side']} | "
                + ", ".join(str(q) for q in p["scenario_shares_not_placed_on_either_side"])
                + " |")
        L += ["", ("  `placed`: the interval lies wholly on that side with at least the "
                  "stated power. `None`: no scenario share is placed on that side. In the "
                  "band that is not placed the audit as sampled is expected to leave the "
                  "decision where it is.")]
    rv = lim["reveal"]
    ns = sorted(rv["preferences"][0]["power_at"], key=int)
    L += ["", "## The reveal: how many items tell a preference from a coin", "",
          rv["what"] + ".", "",
          (f"Exact two-sided binomial test at {rv['alpha']}; n at most {rv['n_at_most']}. "
          "Below n = "
          f"{rv['smallest_n_at_which_any_outcome_is_below_alpha']} no outcome is below the "
          "level, an adjudicator who always takes the same side included."), "",
          "| preference | smallest n from which the power stays at or above "
          f"{rv['power']} | " + " | ".join(f"power at n = {n}" for n in ns) + " |",
          "|---:|---:|" + "---:|" * len(rv["preferences"][0]["power_at"])]
    for r in rv["preferences"]:
        L.append(f"| {r['preference']} | "
                 f"{r['smallest_n_from_which_the_power_stays_at_or_above_it']} | "
                 + " | ".join(str(r["power_at"][n]) for n in ns) + " |")
    return "\n".join(L) + "\n"


def readme_md(rec: dict, lim: dict) -> str:
    return "\n".join([
        f"# The blind adjudication rehearsed, and what it can separate ({DECISION})", "",
        (f"Generated by `{SCRIPT}`. Nobody has judged anything; this directory holds no "
        "verdict, no guess and no reviewer's file."), "",
        "| file | what |", "|---|---|",
        ("| `REHEARSAL.json`, `.md` | the review with a blind adjudication on placeholder "
        "codes: what each step writes, what notices a step undone, the recorded reversal, "
        "the reveal, one rater, the walk as commands |"),
        ("| `SEPARATION_LIMITS.json`, `.md` | shares that differ by stratum, an interval "
        "whose coverage holds, how many items the reveal needs; no verdict is assumed |"),
        ("| `OWNER_REHEARSAL.sh` | the walk as commands on a scratch directory; writes "
        "nothing in the repository |"), "",
        (f"Rehearsal: {'ok' if rec['ok'] else 'NOT OK'}. Estimate when written: "
        f"`{lim['hand_audit_status_when_written']}`."), "",
        ("Nothing here is a step of the protocol of D116 and the protocol hash is unchanged. "
        "`revert`, `reveal`, `verify` and `receipt` also run on the real review; `fill` and "
        "`settle` do not exist there."), ""])


def files() -> tuple[dict[str, str], dict]:
    # the pages are rendered from the records as they read back from disk
    rec, lim = (json.loads(_dump(x)) for x in (rehearsal(), limits()))
    return {RECORD: _dump(rec), RECORD_MD: record_md(rec), LIMITS: _dump(lim),
            LIMITS_MD: limits_md(lim), STEPS_SH: steps_sh(), README: readme_md(rec, lim)}, rec


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    """No file of this directory holds a code of the codebook, an item id or the name of an
    evidence sheet."""
    d = REPO / OUT_DIR
    if texts is None:
        texts = {f"{OUT_DIR}/{q.name}": q.read_text() for q in sorted(d.iterdir())} \
            if d.is_dir() else {}
    errs = _load("fp_execution").leaks(texts)
    return errs + [f"{rel} holds the code `undecidable`" for rel, text in texts.items()
                   if "undecidable" in text]


def verify_offline() -> list[str]:
    """Seconds, no walk: the committed record says ok under this protocol and pin, every
    row of it holds, the limits are what the committed sample gives, and the pages are the
    renderings of the two records."""
    P, E = _load("fp_protocol"), _load("fp_execution")
    try:
        rec = json.loads((REPO / RECORD).read_text())
        lim = json.loads((REPO / LIMITS).read_text())
    except (OSError, json.JSONDecodeError):
        return ["a record of the directory is absent or not JSON"]
    errs = []
    if not rec.get("ok"):
        errs.append("the rehearsal record does not say ok")
    if (rec.get("protocol_sha256"), rec.get("issued_pin_sha256")) != (
            P.protocol_sha256(), E._pin_sha()):
        errs.append("the rehearsal record is of another protocol hash or pin")
    groups = ("forward", "one_step_undone_in_the_closed_review",
              "whole_review_returned_to_before_a_step", "rows", "commands")
    if not all(rec.get(g) and all(x.get("ok") for x in rec[g]) for g in groups):
        errs.append("a row of the rehearsal record does not hold")
    if [x.get("command") for x in rec.get("commands", [])] != [c[0].lstrip("!") for c in CLI]:
        errs.append("the commands of the record are not the ones the script lists")
    if _dump(limits()) != (REPO / LIMITS).read_text():
        errs.append("the limits are not what the committed sample and thresholds give")
    errs += leaks()
    for rel, text in ((RECORD_MD, record_md(rec)), (LIMITS_MD, limits_md(lim)),
                      (STEPS_SH, steps_sh()), (README, readme_md(rec, lim))):
        if not (REPO / rel).is_file() or (REPO / rel).read_text() != text:
            errs.append(f"{rel} is not the rendering of the records")
    return errs


SCRATCH_ONLY = ("import", "lock", "open", "issue", "audit", "fill", "apply", "settle", "check",
                "close", "seal", "next")
BOTH = ("verify", "revert", "reveal", "receipt")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("scratch")
    s.add_argument("--out", type=Path, required=True)
    for name in (*SCRATCH_ONLY, *BOTH):
        s = sub.add_parser(name)
        s.add_argument("--root", type=Path, required=name in SCRATCH_ONLY)
        s.add_argument("--single", action="store_true")
        if name in BOTH:
            s.add_argument("--a")
            s.add_argument("--b")
            s.add_argument("--adjudicator")
        if name == "import":
            s.add_argument("--archive", type=Path, required=True)
            s.add_argument("--role", choices=("first", "second"), required=True)
            s.add_argument("--sha256")
        if name == "issue":
            s.add_argument("--scope")
        if name == "fill":
            s.add_argument("--out", type=Path, required=True)
            s.add_argument("--policy", choices=FILL_POLICIES)
            s.add_argument("--leave-open", type=int)
        if name == "apply":
            s.add_argument("--filled", type=Path, required=True)
        if name in ("apply", "revert"):
            s.add_argument("--dry-run", action="store_true")
        if name == "revert":
            s.add_argument("--reason", choices=REASONS, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "scratch":
        print(_dump(scratch(a.out)), end="")
        print("fp adjudication rehearsal scratch: ok")
        return 0
    if a.cmd and a.root is not None:
        kw = {k: v for k, v in vars(a).items() if k not in ("cmd", "root", "check")}
        out = do(a.root, a.cmd, **kw)
        print(_dump(out), end="")
        print(f"fp adjudication rehearsal {a.cmd}: "
              + (out.get("stage") or ("ok" if out["ok"] else "refused")))
        return out["exit_code"] if a.cmd == "next" else 0 if out["ok"] else 1
    if a.cmd == "verify" and not (a.a or a.b or a.adjudicator):
        errs = verify_offline()
        print("\n".join(errs) if errs else "fp adjudication rehearsal verify: ok")
        return 1 if errs else 0
    if a.cmd in BOTH:
        D, E, R, C = (_load("fp_adjudication_design"), _load("fp_execution"),
                      _load("fp_review"), _load("check_v22_fp_verdicts"))
        v, g, rc = C.VERDICTS, R.GUESS_DIR, R.RECON_DIR
        if a.cmd == "receipt":
            out = {**receipt(v, g, rc), "ok": True}
        else:
            if not (a.a and a.b and a.adjudicator):
                raise SystemExit("--a, --b and --adjudicator are needed")
            D._ids_ok(a.a, a.b, a.adjudicator)
            dp = REPO / E.OWNER_DECISION
            named = json.loads(dp.read_text()).get("adjudicator_id") if dp.is_file() else ""
            if a.cmd == "verify":
                errs = verify(rc, a.a, a.b, a.adjudicator, D.ADJ_LABEL)
                out = {"errors": errs, "ok": not errs}
            elif a.cmd == "reveal":
                out = reveal(rc, a.a, a.b, a.adjudicator, D.ADJ_LABEL)
            else:
                out = revert(v, g, rc, a.a, a.b, a.adjudicator, a.reason,
                             dt.date.today().isoformat(), a.dry_run, named or "", D.ADJ_LABEL)
        print(_dump(out), end="")
        return 0 if out["ok"] else 1
    fs, rec = files()
    leaked = leaks(fs)
    if leaked:
        print("\n".join(leaked))
        return 1
    bad = [rel for rel, text in fs.items()
           if not (REPO / rel).is_file() or (REPO / rel).read_text() != text]
    if a.check:
        for rel in bad:
            print(f"{rel}: not what {SCRIPT} produces")
    else:
        for rel, text in fs.items():
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
            (REPO / rel).write_text(text)
        (REPO / STEPS_SH).chmod(0o755)
        bad = []
    print(f"fp adjudication rehearsal: {'ok' if rec['ok'] and not bad else 'NOT OK'}")
    return 0 if rec["ok"] and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
