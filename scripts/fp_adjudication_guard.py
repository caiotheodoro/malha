#!/usr/bin/env python3
"""The four gaps of the false-positive adjudication tools that D196 recorded and did not
repair (M02, M08, M11, B02), each closed by a refusal at a guarded entry point or by a
recorded take-back, and rehearsed on placeholder codes.

POST HOC (docs/DECISIONS.md D201). Nobody has judged anything and this script judges nothing.
It edits no file of D116, D163, D172, D181 or D196: `scripts/fp_protocol.py` is part of the
protocol hash and is not touched. It adds, beside them:

1. `close`: the closure of D116 behind three refusals. G01: a sheet is out, no file came
   back and it was not withdrawn (M02). G02: a file was applied after the withdrawal and
   not taken back (M08). G03: the owner's policy is `adjudicate` and disagreements across
   the defensible boundary are unresolved (M11). `make fp-close` calls it;
2. `apply`: the import of D196, which refuses a file after a withdrawal (N10), and here
   also a file with every cell empty (G04, B02), before anything is written, so that the
   sheet is not used up;
3. `take-back`: a file that `adj-apply` of D172, called directly, applied after a
   withdrawal is taken back out of the worksheet before the closure, with a record and one
   entry `ADJ_LATE_REVERT` in the sheet's trail; `verify` and `reveal` read such a trail;
4. `audit`: reads a review, open or closed, and names each gap it is in, and whether a
   command still repairs it. It writes nothing;
5. `GUARD_REHEARSAL.json`: all of it on placeholder codes in a temporary directory, with
   what is still not prevented when the tools of D116 and D172 are called directly.

    uv run python scripts/fp_adjudication_guard.py            # write the directory
    uv run python scripts/fp_adjudication_guard.py --check    # fail unless current
    uv run python scripts/fp_adjudication_guard.py verify     # offline, seconds

With `--root <dir>` a command works on a scratch review outside the repository under
`dryrun_` ids, as in D181 and D196. `fill` and `settle` exist only there and stand in for
people.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import hashlib
import importlib.util
import io
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_guard.py"
SCHEMA = "malha-v22-fp-adjudication-guard-1"
DECISION = "D201"
OUT_DIR = "results/v22_fp_adjudication_guard"
RECORD = f"{OUT_DIR}/GUARD_REHEARSAL.json"
RECORD_MD = f"{OUT_DIR}/GUARD_REHEARSAL.md"
STEPS_SH = f"{OUT_DIR}/OWNER_GUARD.sh"
README = f"{OUT_DIR}/README.md"
ABSENCE_RECORD = "results/v22/fp_audit/adjudication_absence/ABSENCE_REHEARSAL.json"

LATE = "ADJ_LATE_REVERT"
# the finding of D196 each check answers
ANSWERS = {"G01": "M02", "G02": "M08", "G03": "M11", "G04": "B02"}
UNDECIDED = "undecided"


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


def _A():
    return _load("fp_adjudication_absence")


def _H():
    return _load("fp_adjudication_rehearsal")


# ---------------------------------------------------------------------------
# 1. what a review's files say about the four gaps
def paths(recon: Path, a: str, b: str, adj: str) -> dict[str, Path]:
    p = _A().paths(recon, a, b, adj)
    p["late"] = recon / f"{a}__{b}.adjudication.{adj}.late_revert.json"
    return p


def _steps(p: dict[str, Path]) -> list[str]:
    if not p["trail"].is_file():
        return []
    return [e["step"] for e in _load("fp_machine_dry_run").trail_read(p["trail"])]


def sheet_ids(recon: Path, a: str, b: str) -> list[str]:
    """The adjudicators a sheet of this pair was issued to, from the file names."""
    pre, post = f"{a}__{b}.adjudication.", ".sheet.csv"
    return sorted(q.name[len(pre):-len(post)] for q in recon.glob(f"{pre}*{post}"))


def _answered(filled: Path) -> int | None:
    """How many cells of an adjudicator's file hold an answer; None when the file is not
    read as a sheet (the import of D172 says why)."""
    try:
        with filled.open(newline="") as f:
            rows = list(csv.DictReader(f))
    except (OSError, UnicodeDecodeError, csv.Error):
        return None
    if not rows or any("resolved_verdict" not in r or r["resolved_verdict"] is None
                       for r in rows):
        return None
    return sum(bool(r["resolved_verdict"].strip()) for r in rows)


def gaps(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str | None,
         policy: str | None, label: str) -> dict:
    """Which of the four gaps the review is in. `refused`: why a closure is not written
    now, or, for a closed review, what was closed over. `notices`: what does not stop a
    closure. Reads only."""
    E, P = _load("fp_execution"), _load("fp_protocol")
    me = f"uv run python {SCRIPT}"
    out = {"schema": SCHEMA, "kind": "adjudication_gaps", "refused": [], "notices": [],
           "sheets": [], "policy": policy}
    if not b:
        out.update(closed=(recon / P._closure_name(a, None)).is_file(), ok=True)
        return out
    closed = (recon / P._closure_name(a, b)).is_file()
    out["closed"] = closed
    for adj in sheet_ids(recon, a, b):
        p = paths(recon, a, b, adj)
        core = [s for s in _steps(p) if s != "ADJ_CLOSE"]
        ids = f"--a {a} --b {b} --adjudicator {adj}"
        state = "returned"
        if not core:
            state = "no_trail"
            out["refused"].append("G00: a sheet without its trail")
        elif core == ["ADJ_ISSUE"]:
            state = "out_unreturned"
            out["refused"].append(
                "G01: closed over a sheet that did not come back and was not withdrawn; "
                "its trail verifies under no tool and a closed review is not repaired"
                if closed else
                "G01: a sheet is out: no file came back and it was not withdrawn. A "
                "closure over it leaves a trail no verification passes. Withdraw it with "
                f"a reason first (`uv run python scripts/fp_adjudication_absence.py "
                f"withdraw {ids} --reason <reason>`), or apply the file that came back")
        elif "ADJ_NO_RETURN" in core and "ADJ_APPLY" in core and LATE not in core:
            state = "late_file_applied"
            out["refused"].append(
                "G02: closed with a file applied after the sheet was withdrawn and not "
                "taken back; a closed review is not repaired"
                if closed else
                "G02: a file was applied after the sheet was withdrawn. Take it back "
                f"first (`{me} take-back {ids} --dry-run`)")
        elif "ADJ_NO_RETURN" in core:
            state = "late_file_taken_back" if LATE in core else "withdrawn_unreturned"
        elif "ADJ_REVERT" in core:
            state = "reverted"
        elif "ADJ_APPLY" in core:
            mine, theirs = _H()._codes_under(p, adj)
            if not mine and not theirs:
                state = "empty_file_applied"
                out["notices"].append(
                    "G04: the file applied for this sheet has every cell empty; it "
                    "resolved nothing and used the sheet up"
                    + ("" if closed else
                       ". It can be taken back with `revert` of D181, which takes back "
                       "no item; the sheet is void either way"))
        out["sheets"].append({"state": state, "steps": core,
                              "verifies_here": not verify(recon, a, b, adj, label)})
    if policy is None:
        out["notices"].append("G03 not evaluated: no owner's decision names a policy for "
                              "what stays unresolved across the defensible boundary")
    elif policy == "adjudicate" and (recon / f"{a}__{b}.worksheet.csv").is_file():
        try:
            n = E.adjudication(verdicts, guess_dir, recon, a, b, policy)[
                "n_unresolved_across_the_defensible_boundary"]
        except SystemExit as ex:
            n = 0
            out["notices"].append(f"G03 not evaluated: {ex}")
        out["n_unresolved_across_the_defensible_boundary"] = n
        if n:
            out["refused"].append(
                f"G03: {n} disagreement(s) across the defensible boundary are unresolved "
                "and the owner's decision is `adjudicate`"
                + ("; the closure departs from that decision and no dated entry is read "
                   "here" if closed else
                   ". The closure of D116 does not read the decision and would be "
                   "written. Resolve them, or change the decision in the open (a dated "
                   "entry and `leave` in the owner's decision file) before closing"))
    out["ok"] = not out["refused"]
    out["a_command_still_repairs_it"] = None if out["ok"] else not closed
    return out


# ---------------------------------------------------------------------------
# 2. the guarded steps
def close(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str | None,
          policy: str | None, label: str, dry_run: bool = False, closer=None) -> dict:
    """The closure of D116, written only when `gaps` refuses nothing. `closer` is what
    writes it (the scratch step of D181, which also records the trail); by default
    `fp_protocol.close`."""
    P = _load("fp_protocol")
    g = gaps(verdicts, guess_dir, recon, a, b, policy, label)
    rep = {"schema": SCHEMA, "kind": "guarded_close", "dry_run": dry_run,
           "refused": list(g["refused"]), "notices": g["notices"], "written": False}
    if g.get("closed"):
        rep["refused"].insert(0, "G05: the review is closed; a closure is not rewritten")
    if not rep["refused"] and not dry_run:
        if closer is None:
            rep["closure"] = P.close(verdicts, a, b, recon, guess_dir).name
        else:
            closer()
        rep["written"] = True
    rep["ok"] = not rep["refused"]
    return rep


def apply(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
          filled: Path, on: str, dry_run: bool, named: str | None, label: str) -> dict:
    """`apply` of D196 (which refuses a file after a withdrawal), refused as well when
    every cell of the file is empty. Nothing is written by a refusal."""
    if "ADJ_NO_RETURN" not in _steps(paths(recon, a, b, adj)) and _answered(filled) == 0:
        return {"schema": SCHEMA, "kind": "adjudication_apply", "dry_run": dry_run,
                "ok": False, "written": False, "n_answered": 0,
                "refused": [("G04: every cell of the file is empty. Applied, it would "
                            "resolve nothing and use the sheet up. An empty file is not "
                            "a withdrawal: withdraw the sheet with a reason "
                            "(`scripts/fp_adjudication_absence.py withdraw`), or apply "
                            "the file once it holds an answer")]}
    return _A().apply(verdicts, guess_dir, recon, a, b, adj, filled, on, dry_run, named,
                      label)


def take_back_check(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
                    on: str, named: str | None, label: str) -> tuple[list[str], list[str]]:
    """Why a file applied after a withdrawal is not taken back, and which items would be."""
    D, M, P, R = (_load("fp_adjudication_design"), _load("fp_machine_dry_run"),
                  _load("fp_protocol"), _load("fp_review"))
    p = paths(recon, a, b, adj)
    errs = list(D.adj_audit(recon, a, b, adj)["errors"])
    if errs:
        return errs, []
    key = json.loads(p["key"].read_text())
    entries = M.trail_read(p["trail"])
    if M.trail_problems(entries, D._adj_genesis(key["seed"], label)) or not entries:
        errs.append("U01: the adjudication trail is broken or is not this sheet's")
    steps = [e["step"] for e in entries]
    if LATE in steps:
        errs.append("U02: the late file was taken back already")
    elif steps != ["ADJ_ISSUE", "ADJ_NO_RETURN", "ADJ_RETURN", "ADJ_APPLY"]:
        errs.append("U02: this is not a sheet that was withdrawn and then had a file "
                    "applied; a file applied to a sheet that was not withdrawn is taken "
                    "back with `revert` of D181")
    if (recon / P._closure_name(a, b)).exists() or p["anchor"].exists():
        errs.append("U03: the review is closed or the trail is sealed; nothing is taken "
                    "back after the closure")
    if named is not None and adj != named:
        errs.append("U05: not the adjudicator the owner named")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on) or (entries and on < entries[-1]["at"]):
        errs.append("U06: the date is not YYYY-MM-DD or is before the import")
    last: dict[str, str | None] = {}
    for e in entries:
        last.update(e["files"])
    if not p["filled"].is_file() or last.get("filled") != _sha_file(p["filled"]):
        errs.append("U07: the adjudicator's file is not the one the trail names")
    mine, theirs = _H()._codes_under(p, adj)
    if mine != theirs:
        errs.append("U07: the worksheet's codes under the adjudicator's id are not the codes "
                    "of the adjudicator's file")
    if not p["noreturn"].is_file():
        errs.append("U07: the withdrawal's record is absent")
    try:
        _lk, lerrs = R._lock_state(verdicts, a, b, recon, guess_dir)
    except SystemExit as ex:
        lerrs = [str(ex)]
    errs += [f"U08: {e}" for e in lerrs]
    return errs, sorted(theirs)


def take_back(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
              on: str, dry_run: bool, named: str | None, label: str) -> dict:
    """Take a file applied after a withdrawal back out of the worksheet, or with `dry_run`
    say what would happen and write nothing. The file stays where it is, as the record of
    what arrived. The withdrawal stands."""
    D, E, M, R = (_load("fp_adjudication_design"), _load("fp_execution"),
                  _load("fp_machine_dry_run"), _load("fp_review"))
    p = paths(recon, a, b, adj)
    errs, ids = take_back_check(verdicts, guess_dir, recon, a, b, adj, on, named, label)
    rep = {"schema": SCHEMA, "kind": "adjudication_late_take_back", "dry_run": dry_run,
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
            errs += [f"U09: {e}" for e in rr["errors"]]
        else:
            key = json.loads(p["key"].read_text())
            after = _sha_file(p["worksheet"])
            was = json.loads(p["noreturn"].read_text()).get("worksheet_sha256")
            p["late"].write_text(_dump({
                "schema": SCHEMA, "kind": "adjudication_late_take_back_record",
                "decision": DECISION, "a": a, "b": b, "adjudicator": adj,
                "taken_back_on": on, "n_items_taken_back": len(ids),
                "filled_sha256": _sha_file(p["filled"]),
                "worksheet_sha256_before": _sha(before), "worksheet_sha256_after": after,
                "worksheet_is_as_at_the_withdrawal": after == was,
                "rule": ("a file applied after the withdrawal is not an adjudication: the "
                         "sheet was void when it arrived. The file stays in place and is "
                         "not replaced or applied again. What the sheet listed goes to "
                         "the two raters together on the worksheet, as D116 has it, or "
                         "stays unresolved and is counted. It holds no code.")}))
            M.trail_append(
                p["trail"], D._adj_genesis(key["seed"], label), LATE, "coordinator",
                ("took a file applied after the withdrawal back out of the worksheet; "
                 f"record {_sha_file(p['late'])}"), on,
                {"filled": p["filled"], "worksheet": p["worksheet"]}, [], label=label)
            rep.update(written=True, worksheet_sha256=after,
                       worksheet_is_as_at_the_withdrawal=after == was)
    rep["ok"] = not errs
    return rep


def verify(recon: Path, a: str, b: str, adj: str, label: str) -> list[str]:
    """`verify` of D196 for a trail with or without a late file taken back: with one, the
    steps are issue, withdrawal, return, apply, take-back, close; both records are the
    ones the trail names; the worksheet holds no code under the adjudicator's id."""
    A, H, M = _A(), _H(), _load("fp_machine_dry_run")
    p = paths(recon, a, b, adj)
    entries = M.trail_read(p["trail"]) if p["trail"].is_file() else []
    steps = [e["step"] for e in entries]
    if LATE not in steps and not p["late"].is_file():
        return A.verify(recon, a, b, adj, label)
    errs = [e for e in H.verify(recon, a, b, adj, label)
            if not e.startswith(("V03:", "V05:"))]
    want = ["ADJ_ISSUE", "ADJ_NO_RETURN", "ADJ_RETURN", "ADJ_APPLY", LATE, "ADJ_CLOSE"]
    if steps != want[:len(steps)]:
        errs.append("V03: with a late file taken back the steps are issue, withdrawal, "
                    "return, apply, take-back, close, in that order")
    if (LATE in steps) != p["late"].is_file():
        errs.append("V09: a take-back in the trail without its record, or a record "
                    "without the take-back")
    elif LATE in steps:
        e = next(e for e in entries if e["step"] == LATE)
        rec = json.loads(p["late"].read_text())
        if (not e["action"].endswith(_sha_file(p["late"]))
                or rec.get("worksheet_sha256_after") != e["files"].get("worksheet")
                or rec.get("filled_sha256") != e["files"].get("filled")):
            errs.append("V09: the take-back's record is not the one the trail names")
    if ("ADJ_NO_RETURN" in steps) != p["noreturn"].is_file():
        errs.append("V07: a withdrawal in the trail without its record, or a record without "
                    "the withdrawal")
    elif "ADJ_NO_RETURN" in steps:
        e = next(e for e in entries if e["step"] == "ADJ_NO_RETURN")
        rec = json.loads(p["noreturn"].read_text())
        if (not e["action"].endswith(_sha_file(p["noreturn"]))
                or rec.get("worksheet_sha256") != e["files"].get("worksheet")
                or rec.get("sheet_sha256") != e["files"].get("sheet")
                or rec.get("reason") not in A.REASONS):
            errs.append("V07: the withdrawal's record is not the one the trail names")
    if p["worksheet"].is_file() and H._codes_under(p, adj)[0]:
        errs.append("V05: the worksheet holds a code under the adjudicator's id after the "
                    "late file was taken back")
    return errs


def reveal(recon: Path, a: str, b: str, adj: str, label: str) -> dict:
    """`reveal` of D196; a withdrawn sheet whose late file was taken back is read with
    `verify` of this script and counts nothing."""
    P = _load("fp_protocol")
    p = paths(recon, a, b, adj)
    if LATE not in _steps(p):
        return _A().reveal(recon, a, b, adj, label)
    out = {"schema": SCHEMA, "kind": "adjudication_reveal", "refused": []}
    if not (recon / P._closure_name(a, b)).is_file() or not p["anchor"].is_file():
        out["refused"].append("L01: the key is read against the answers only after the "
                              "closure and the seal")
    else:
        out["refused"] += [f"L02: {e}" for e in verify(recon, a, b, adj, label)]
    out["ok"] = not out["refused"]
    if out["ok"]:
        key = json.loads(p["key"].read_text())
        out.update(n_items_on_the_sheet=key["n_items"], scope=key["scope"], void=True,
                   no_return=True, late_file_taken_back=True, n_answered=0,
                   reading=("the sheet was withdrawn as unreturned and a file applied "
                            "afterwards was taken back: nothing of it is in the "
                            "worksheet and nothing is counted"))
    return out


# ---------------------------------------------------------------------------
# 3. the steps of a scratch review
def do(root: Path, name: str, **kw) -> dict:
    """One step of a scratch review: the steps of D196, with `close` and `apply` guarded,
    and `take-back` and `audit`. `policy` stands in for the owner's decision file."""
    A, H, E, P = _A(), _H(), _load("fp_execution"), _load("fp_protocol")
    a, b, adj = H._ids()
    v, g, rc = H._dirs(root)
    if root.resolve().is_relative_to(REPO):
        raise SystemExit("--root is a scratch directory outside the repository")
    on = P.DRY_DATES["resolve"]
    pol = kw.get("policy") or H._decision()["unresolved_across_the_defensible_boundary"]
    pol = None if pol == UNDECIDED else pol
    dry = bool(kw.get("dry_run"))
    if name == "close":
        return close(v, g, rc, a, b, pol, H.LABEL, dry, closer=lambda: H.do(root, "close"))
    if name == "apply":
        return apply(v, g, rc, a, b, adj, kw["filled"], on, dry, adj, H.LABEL)
    if name == "take-back":
        return take_back(v, g, rc, a, b, adj, kw.get("on") or on, dry,
                         kw.get("named", adj), H.LABEL)
    if name == "audit":
        return gaps(v, g, rc, a, b, pol, H.LABEL)
    if name == "verify":
        errs = E.trail_verify(v, g, rc, a, b, H.LABEL)
        for who in sheet_ids(rc, a, b):
            errs += verify(rc, a, b, who, H.LABEL)
        return {"ok": not errs, "errors": errs}
    if name == "reveal":
        return reveal(rc, a, b, adj, H.LABEL)
    return A.do(root, name, **{k: w for k, w in kw.items() if k != "named"})


def _tree(root: Path) -> str:
    H = _H()
    return H.receipt(*H._dirs(root))["tree_sha256"]


def _refused(fn, code: str, root: Path) -> bool:
    """Refused under `code` with and without writing, and no file of the review changed."""
    h = _tree(root)
    reps = []
    for dry in (True, False):
        try:
            reps.append(fn(dry))
        except SystemExit as ex:
            reps.append({"ok": False, "refused": [f"{code}: {ex}"]})
    return (all(not r["ok"] and any(x.startswith(code) for x in r["refused"]) for r in reps)
            and _tree(root) == h)


# ---------------------------------------------------------------------------
# 4. the rehearsal
def rehearsal() -> dict:
    A, H = _A(), _H()
    D, E, P = _load("fp_adjudication_design"), _load("fp_execution"), _load("fp_protocol")
    a, b, adj = H._ids()
    before = E._repo_listing()
    rows: list[dict] = []
    on = P.DRY_DATES["resolve"]

    def row(group: str, i: str, what: str, holds, **more) -> None:
        rows.append({"group": group, "id": i, "what": what, "ok": bool(holds), **more})

    def codes(rep: dict) -> list[str]:
        return sorted({x.split(":")[0] for x in rep.get("refused", rep.get("errors", []))})

    with tempfile.TemporaryDirectory(prefix="fp_adj_guard_") as td:
        t = Path(td)
        H.scratch(t / "s")
        co = t / "s" / "review"
        shas = {r: (t / "s" / f"{r}.sha256").read_text().strip() for r in ("first", "second")}
        do(co, "import", role="first", archive=t / "s" / "first.tar", sha256=shas["first"])
        do(co, "import", role="second", archive=t / "s" / "second.tar",
           sha256=shas["second"])
        for name in ("lock", "open", "issue"):
            do(co, name)
        issued = t / "issued"                 # the review with the sheet out
        shutil.copytree(co, issued)
        n_items = json.loads(paths(H._dirs(co)[2], a, b, adj)["key"].read_text())["n_items"]
        full, empty, one = t / "full.csv", t / "empty.csv", t / "one.csv"
        do(co, "fill", out=full)
        do(co, "fill", out=empty, leave_open=n_items)
        do(co, "fill", out=one, leave_open=n_items - 1)

        def at(name: str, src: Path = issued) -> Path:
            c = t / name
            shutil.copytree(src, c)
            return c

        def pz(c: Path) -> dict[str, Path]:
            return paths(H._dirs(c)[2], a, b, adj)

        def raw_close(c: Path) -> None:       # the closure of D116, called directly
            H.do(c, "close")
            do(c, "seal")

        def raw_apply(c: Path, f: Path) -> dict:   # `adj-apply` of D172, called directly
            return D.adj_apply(*H._dirs(c), a, b, adj, f, on, False, adj, H.LABEL)

        def closed_ok(c: Path) -> bool:
            return do(c, "verify")["ok"] and do(c, "audit")["ok"]

        # -- M02: a closure over a sheet that did not come back
        c = at("m02")
        do(c, "settle")
        row("unreturned", "R01", "the two raters settle everything while the sheet is out "
                                 "and was not withdrawn: the guarded closure is refused "
                                 "(G01) with and without writing, and no file of the "
                                 "review changes",
            _refused(lambda d: do(c, "close", dry_run=d), "G01", c)
            and not (H._dirs(c)[2] / P._closure_name(a, b)).exists(), answers="M02")
        au = do(c, "audit")
        row("unreturned", "R02", "the audit of the open review names the gap, says a "
                                 "command still repairs it, and writes nothing",
            codes(au) == ["G01"] and au["a_command_still_repairs_it"] is True
            and au["sheets"][0]["state"] == "out_unreturned", answers="M02")
        wd = do(c, "withdraw", reason=A.REASONS[0])
        cl = do(c, "close")
        do(c, "seal")
        rv = do(c, "reveal")
        row("unreturned", "R03", "after the withdrawal the guarded closure is written, "
                                 "both trails verify, the audit refuses nothing and the "
                                 "reveal counts nothing",
            wd["ok"] and cl["ok"] and cl["written"] and closed_ok(c) and rv["ok"]
            and rv["void"] and rv["n_answered"] == 0, answers="M02")
        c = at("m02_direct")
        do(c, "settle")
        raw_close(c)
        au = do(c, "audit")
        row("unreturned", "R04", "NOT PREVENTED: the closure of D116 called directly, "
                                 "without the guard, is still written over the unreturned "
                                 "sheet. The audit of that closed review names it (G01), "
                                 "says no command repairs it, and the trail does not "
                                 "verify here",
            codes(au) == ["G01"] and au["closed"] and au["a_command_still_repairs_it"] is False
            and not au["sheets"][0]["verifies_here"] and not do(c, "verify")["ok"],
            answers="M02")

        # -- M08: a file applied after the withdrawal
        c = at("m08")
        do(c, "withdraw", reason=A.REASONS[0])
        withdrawn = at("withdrawn", c)
        ws_at_withdrawal = _sha_file(pz(c)["worksheet"])
        row("late_file", "R05", "the guarded import refuses a file that arrives after the "
                                "withdrawal (N10) with and without writing, and no file of "
                                "the review changes",
            _refused(lambda d: do(c, "apply", filled=full, dry_run=d), "N10", c),
            answers="M08")
        raw = raw_apply(c, full)
        au = do(c, "audit")
        row("late_file", "R06", "NOT PREVENTED: `adj-apply` of D172 called directly, "
                                "without the guard, still applies the late file. The audit "
                                "names it (G02) and says a command still repairs it",
            raw["ok"] and raw["written"] and "G02" in codes(au)
            and au["a_command_still_repairs_it"] is True
            and au["sheets"][0]["state"] == "late_file_applied", answers="M08")
        late = at("late_applied", c)
        do(c, "settle")
        row("late_file", "R07", "with the late file in the worksheet the guarded closure "
                                "is refused (G02) with and without writing",
            _refused(lambda d: do(c, "close", dry_run=d), "G02", c), answers="M08")
        c = at("m08_back", late)
        h0 = _tree(c)
        dry = do(c, "take-back", dry_run=True)
        row("late_file", "R08", "a dry run of the take-back accepts, names how many items "
                                "it would take back and writes nothing",
            dry["ok"] and not dry["written"] and dry["n_items_taken_back"] == n_items
            and _tree(c) == h0, answers="M08")
        tb = do(c, "take-back")
        row("late_file", "R09", "the take-back writes its record and one trail entry, "
                                "leaves the adjudicator's file in place, and the "
                                "worksheet is byte for byte what it was at the withdrawal",
            tb["ok"] and tb["written"] and tb["worksheet_is_as_at_the_withdrawal"]
            and _sha_file(pz(c)["worksheet"]) == ws_at_withdrawal
            and pz(c)["late"].is_file() and pz(c)["filled"].is_file()
            and _steps(pz(c)) == ["ADJ_ISSUE", "ADJ_NO_RETURN", "ADJ_RETURN", "ADJ_APPLY",
                                  LATE], answers="M08")
        rc_ = H._dirs(c)[2]
        row("late_file", "R10", "the open review then verifies here and the audit refuses "
                                "nothing for the sheet; `verify` of D172, D181 and D196, "
                                "which know no take-back, do not pass it",
            verify(rc_, a, b, adj, H.LABEL) == []
            and do(c, "audit")["sheets"][0]["state"] == "late_file_taken_back"
            and bool(D.adj_verify(rc_, a, b, adj, H.LABEL))
            and bool(H.verify(rc_, a, b, adj, H.LABEL))
            and bool(A.verify(rc_, a, b, adj, H.LABEL)), answers="M08")
        row("late_file", "R11", "a second file, and the same file again, are refused "
                                "after the take-back (N10)",
            _refused(lambda d: do(c, "apply", filled=full, dry_run=d), "N10", c)
            and _refused(lambda d: do(c, "apply", filled=one, dry_run=d), "N10", c),
            answers="M08")
        do(c, "settle")
        cl = do(c, "close")
        do(c, "seal")
        rv = do(c, "reveal")
        cnt = E.adjudication(*H._dirs(c), a, b, "adjudicate", adj)
        row("late_file", "R12", "settled by the two raters, the guarded closure is "
                                "written, both trails verify, no row is resolved by a "
                                "third person and the reveal counts nothing",
            cl["ok"] and closed_ok(c) and cnt["ok"]
            and cnt["n_resolved_by_a_third_person"] == 0 and rv["ok"] and rv["void"]
            and rv["late_file_taken_back"] and rv["n_answered"] == 0, answers="M08")
        taken = at("taken_closed", c)
        c = at("m08_direct", late)
        do(c, "settle")
        raw_close(c)
        au = do(c, "audit")
        row("late_file", "R13", "NOT PREVENTED: the closure of D116 called directly over a "
                                "late file that was not taken back is written. The audit "
                                "names it (G02) and says no command repairs it; the "
                                "take-back is refused after the closure (U03)",
            "G02" in codes(au) and au["a_command_still_repairs_it"] is False
            and _refused(lambda d: do(c, "take-back", dry_run=d), "U03", c), answers="M08")

        def refusal(i, what, code, src, alter=None, **kw):
            c2 = at(f"ref_{i}", src)
            if alter:
                alter(c2)
            row("take_back_refused", i, what,
                _refused(lambda d: do(c2, "take-back", dry_run=d, **kw), code, c2),
                expected_check=code)

        normal = at("normal_applied")
        do(normal, "apply", filled=full)
        refusal("U-A", "a file applied to a sheet that was not withdrawn: that is the "
                       "reversal of D181", "U02", normal)
        refusal("U-B", "a withdrawn sheet with no file applied", "U02", withdrawn)
        refusal("U-C", "taken back already", "U02", late,
                alter=lambda c2: do(c2, "take-back"))
        refusal("U-D", "an adjudicator the owner did not name", "U05", late,
                named="someone_else")
        refusal("U-E", "a date before the import", "U06", late, on="1999-12-31")
        refusal("U-F", "the adjudicator's file changed since it was applied", "U07", late,
                alter=lambda c2: pz(c2)["filled"].write_bytes(
                    pz(c2)["filled"].read_bytes() + b"\n"))
        refusal("U-G", "the withdrawal's record removed", "U07", late,
                alter=lambda c2: pz(c2)["noreturn"].unlink())
        refusal("U-H", "the adjudication trail removed", "U0", late,
                alter=lambda c2: pz(c2)["trail"].unlink())

        def tamper(i, what, alter):
            c2 = at(f"tam_{i}", taken)
            alter(pz(c2))
            row("take_back_altered", i, what, not do(c2, "verify")["ok"])

        tamper("X-A", "the closed review: the take-back's record removed",
               lambda p: p["late"].unlink())
        tamper("X-B", "the closed review: the take-back's record changed",
               lambda p: E._edit_json(p["late"], lambda r: r.update(n_items_taken_back=0)))
        tamper("X-C", "the closed review: the take-back cut out of the trail",
               lambda p: p["trail"].write_text("".join(
                   ln for ln in p["trail"].read_text().splitlines(keepends=True)
                   if f'"{LATE}"' not in ln)))
        tamper("X-D", "the closed review: the adjudicator's file removed",
               lambda p: p["filled"].unlink())

        # -- M11: the closure and the owner's policy
        c = at("m11", withdrawn)
        do(c, "settle", leave_across_open=True)
        left = at("left_open", c)
        row("policy", "R14", "what the withdrawn sheet listed is left unresolved by the "
                             "raters: under the owner's policy `adjudicate` the guarded "
                             "closure is refused (G03) with and without writing",
            _refused(lambda d: do(c, "close", dry_run=d), "G03", c)
            and do(c, "audit")["n_unresolved_across_the_defensible_boundary"] == n_items,
            answers="M11")
        cl = do(c, "close", policy="leave")
        do(c, "seal")
        row("policy", "R15", "under the policy `leave` the same review is closed, both "
                             "trails verify and the audit refuses nothing",
            cl["ok"] and cl["written"] and do(c, "verify")["ok"]
            and do(c, "audit", policy="leave")["ok"], answers="M11")
        au = do(c, "audit")
        row("policy", "R16", "the same closed review read under `adjudicate`: the audit "
                             "names the departure (G03) and says no command repairs it",
            codes(au) == ["G03"] and au["a_command_still_repairs_it"] is False,
            answers="M11")
        c = at("m11_half")
        do(c, "fill", out=t / "half.csv", leave_open=n_items // 2)
        ap = do(c, "apply", filled=t / "half.csv")
        do(c, "settle", leave_across_open=True)
        row("policy", "R17", "cells left empty by the adjudicator and then by the raters: "
                             "the import is accepted, and the guarded closure is refused "
                             "under `adjudicate` (G03)",
            ap["ok"] and _refused(lambda d: do(c, "close", dry_run=d), "G03", c),
            answers="M11")
        c = at("m11_undecided", left)
        dry = do(c, "close", policy=UNDECIDED, dry_run=True)
        row("policy", "R18", "with no owner's decision to read, the policy is not "
                             "evaluated: the closure is not refused for it and the "
                             "notice says so",
            dry["ok"] and any(x.startswith("G03 not evaluated") for x in dry["notices"]),
            answers="M11")
        c = at("m11_direct", left)
        raw_close(c)
        row("policy", "R19", "NOT PREVENTED: the closure of D116 called directly, without "
                             "the guard, is still written with items open under "
                             "`adjudicate`; the audit names it (G03)",
            codes(do(c, "audit")) == ["G03"] and do(c, "verify")["ok"], answers="M11")

        # -- B02: a file with every cell empty
        c = at("b02")
        row("empty_file", "R20", "the guarded import refuses a file with every cell empty "
                                 "(G04) with and without writing; no file of the "
                                 "adjudicator is in place and the trail holds the issue "
                                 "alone",
            _refused(lambda d: do(c, "apply", filled=empty, dry_run=d), "G04", c)
            and not pz(c)["filled"].exists() and _steps(pz(c)) == ["ADJ_ISSUE"],
            answers="B02")
        c2 = at("b02_then_file", c)
        ap = do(c2, "apply", filled=full)
        c3 = at("b02_then_withdraw", c)
        wd = do(c3, "withdraw", reason=A.REASONS[1])
        row("empty_file", "R21", "the sheet is not used up by the refused file: a file "
                                 "with answers is applied afterwards, or the sheet is "
                                 "withdrawn with a reason",
            ap["ok"] and ap["written"] and ap["n_answered"] == n_items and wd["ok"]
            and wd["written"], answers="B02")
        c = at("b02_one")
        ap = do(c, "apply", filled=one)
        row("empty_file", "R22", "a file with one cell answered is applied as it is",
            ap["ok"] and ap["written"] and ap["n_answered"] == 1, answers="B02")
        c = at("b02_direct")
        raw = raw_apply(c, empty)
        au = do(c, "audit")
        rvt = do(c, "revert", reason=H.REASONS[1])
        row("empty_file", "R23", "NOT PREVENTED: `adj-apply` of D172 called directly still "
                                 "applies the empty file and uses the sheet up. The audit "
                                 "says so in a notice (it does not stop a closure) and the "
                                 "reversal of D181 takes it back",
            raw["ok"] and raw["written"] and "G04" not in codes(au)
            and any(x.startswith("G04") for x in au["notices"])
            and au["sheets"][0]["state"] == "empty_file_applied" and rvt["ok"]
            and do(c, "audit")["sheets"][0]["state"] == "reverted", answers="B02")

        # -- nothing is written by a reading, and a walk returned to an earlier state
        h0 = _tree(taken)
        for name in ("audit", "verify", "reveal"):
            do(taken, name)
        do(taken, "close", dry_run=True)
        row("rollback", "R24", "the audit, the verification, the reveal and a dry run of "
                               "the closure write nothing in a closed review",
            _tree(taken) == h0)
        c = at("replay", withdrawn)           # the review returned to the withdrawal
        raw_apply(c, full)
        do(c, "take-back")
        do(c, "settle")
        do(c, "close")
        do(c, "seal")
        row("rollback", "R25", "the review returned whole to the state after the "
                               "withdrawal and walked again (late file, take-back, "
                               "settle, close, seal) ends in the same files as the first "
                               "walk",
            _tree(c) == h0)
        lg = t / "ledger.jsonl"
        c = at("ledger", withdrawn)
        r1 = do(c, "chain-add", step="withdraw", ledger=lg)
        raw_apply(c, full)
        r2 = do(c, "chain-add", step="apply", ledger=lg)
        do(c, "take-back")
        r3 = do(c, "chain-add", step="revert", ledger=lg)
        back = at("ledger_back", late)
        row("rollback", "R26", "in the ledger of D196 the late import and the take-back "
                               "are receipts of their own (`apply`, `revert`) and the "
                               "chain is whole; the review returned to the state with the "
                               "late file applied is told from it (C05)",
            r1["ok"] and r2["ok"] and r3["ok"] and do(c, "chain-check", ledger=lg)["ok"]
            and codes(do(back, "chain-check", ledger=lg)) == ["C05"])
        cli = cli_walk(t / "cli")
    row("repository", "Z01", "the repository's verdict, reconciliation and guess "
                             "directories are as they were, and `verify` says not_started",
        E._repo_listing() == before and P.verify()["state"] == "not_started")
    absence = json.loads((REPO / ABSENCE_RECORD).read_text())
    rec = {
        "schema": SCHEMA, "kind": "adjudication_guard_rehearsal", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("the four gaps D196 recorded in the adjudication tools, each walked on "
                 "placeholder codes against the guarded closure and import, the take-back "
                 "and the audit. Says nothing about any claim, arm or model"),
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": E._pin_sha(),
        "label_on_every_filled_row": H.LABEL, "placeholder_ids": [a, b, adj],
        "written_in": "a temporary directory, deleted",
        "n_items_on_the_placeholder_sheet": n_items,
        "findings_of_d196": absence["findings"],
        "answered": {f: sorted(r["id"] for r in rows if r.get("answers") == f)
                     for f in absence["findings"]},
        "rows": rows, "commands": cli, "holds_a_code_or_an_item": False,
        "not_prevented": [r["id"] for r in rows if r["what"].startswith("NOT PREVENTED")],
    }
    rec["ok"] = (all(x["ok"] for x in rows) and all(x["ok"] for x in cli)
                 and all(rec["answered"][f] for f in absence["findings"]))
    return rec


# ---------------------------------------------------------------------------
# 5. the same walk as commands
ME = f"$PY {SCRIPT}"
CLI = [  # (arguments, expected exit code, what a person does at this point)
    ("scratch --out $T", 0, "two placeholder raters and an empty review"),
    (("import --root $T/review --role first --archive $T/first.tar "
      "--sha256 $(cat $T/first.sha256)"), 0, None),
    (("import --root $T/review --role second --archive $T/second.tar "
      "--sha256 $(cat $T/second.sha256)"), 0, None),
    ("lock --root $T/review", 0, None),
    ("open --root $T/review", 0, None),
    ("issue --root $T/review", 0, None),
    ("!cp -r $T/review $T/empty", 0, "a copy, for the file with every cell empty"),
    ("!cp -r $T/review $T/left", 0, "a copy, for the items the raters leave unresolved"),
    ("settle --root $T/review", 0, "stands in for the two raters: placeholder codes"),
    ("close --root $T/review --dry-run", 1,
     "M02, refused (G01): the sheet is out and was not withdrawn"),
    ("audit --root $T/review", 1, "the audit names the gap and writes nothing"),
    ("withdraw --root $T/review --reason adjudicator_did_not_return", 0, None),
    ("audit --root $T/review", 0, None),
    ("fill --root $T/review --out $T/late.csv", 0,
     "stands in for a file that arrives late: placeholder codes"),
    ("apply --root $T/review --filled $T/late.csv", 1,
     "M08, refused (N10): the sheet was withdrawn"),
    ("close --root $T/review", 0, None),
    ("seal --root $T/review", 0, None),
    ("verify --root $T/review", 0, None),
    ("reveal --root $T/review", 0, "withdrawn: counts nothing"),
    ("fill --root $T/empty --out $T/empty.csv --leave-open 33", 0,
     "stands in for an adjudicator who answers nothing"),
    ("apply --root $T/empty --filled $T/empty.csv --dry-run", 1,
     "B02, refused (G04): every cell is empty"),
    ("apply --root $T/empty --filled $T/empty.csv", 1, None),
    ("take-back --root $T/empty --dry-run", 1,
     "refused (U02): nothing was applied after a withdrawal"),
    ("withdraw --root $T/empty --reason adjudicator_declined", 0,
     "the sheet was not used up: it is withdrawn with a reason"),
    ("verify --root $T/empty", 0, None),
    ("withdraw --root $T/left --reason adjudicator_unavailable", 0, None),
    ("settle --root $T/left --leave-across-open", 0,
     "the raters leave what the sheet listed unresolved"),
    ("close --root $T/left --dry-run", 1,
     "M11, refused (G03): the owner's policy is `adjudicate`"),
    ("close --root $T/left", 1, None),
    ("close --root $T/left --policy leave", 0,
     "`--policy` stands in for the owner's decision file, changed in the open"),
    ("seal --root $T/left", 0, None),
    ("verify --root $T/left", 0, None),
    ("audit --root $T/left --policy leave", 0, None),
]


def steps_sh() -> str:
    out = ["#!/usr/bin/env bash",
           (f"# {DECISION}: the guarded closure and import as commands, on placeholder "
            "codes in a"),
           (f"# scratch directory. Generated by {SCRIPT}; do not edit. Writes nothing in "
            "the"),
           ("# repository. `fill` and `settle` stand in for people; nothing here is a "
            "verdict."),
           "# Exit 0: every command ended as expected.",
           "set -u",
           'cd "$(dirname "$0")/../.."',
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
    out += [('if [ "$bad" = 0 ]; then echo "fp adjudication guard as commands: ok"; '
             'else echo "fp adjudication guard as commands: NOT OK"; fi'), "exit $bad", ""]
    return "\n".join(out)


def cli_walk(t: Path) -> list[dict]:
    """Every line of `OWNER_GUARD.sh` through `main`, in this process."""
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
# 6. the pages
def _yes(v, bad="NO") -> str:
    return "yes" if v else bad


GROUPS = [
    ("unreturned", "M02: a closure over a sheet that did not come back"),
    ("late_file", "M08: a file applied after the withdrawal"),
    ("take_back_refused", "Take-backs out of place, each refused under its check"),
    ("take_back_altered", "A closed review with a take-back, altered"),
    ("policy", "M11: the closure and the owner's policy"),
    ("empty_file", "B02: a file with every cell empty"),
    ("rollback", "Readings that write nothing, and a walk returned to an earlier state"),
    ("repository", "The repository"),
]
REPAIRS = [
    ("M02", "`close` here refuses (G01) until the sheet is withdrawn or its file applied",
     ("`scripts/fp_protocol.py close` called directly; `audit` then names a closed review "
     "that no command repairs")),
    ("M08", ("`apply` here refuses the late file (N10); a late file applied all the same "
            "is taken back with `take-back` before the closure, and `close` here refuses "
            "(G02) until it is"),
     ("`scripts/fp_adjudication_design.py adj-apply` called directly; after the take-back "
     "the trail verifies here and not under D172, D181 or D196")),
    ("M11", ("`close` here reads the owner's decision and refuses (G03) under `adjudicate` "
            "while items across the defensible boundary are unresolved"),
     ("`scripts/fp_protocol.py close` called directly; with no owner's decision file the "
     "policy is not evaluated and a notice says so")),
    ("B02", ("`apply` here refuses a file with every cell empty (G04) and writes nothing, "
            "so the sheet can still be withdrawn or take a file with answers"),
     ("`adj-apply` of D172 called directly; `audit` then says so in a notice, and the "
     "reversal of D181 takes the empty file back")),
]


def record_md(rec: dict) -> str:
    out = [f"# The four adjudication tool gaps of D196, guarded: the rehearsal ({DECISION})",
           "",
           (f"Generated by `{SCRIPT}` on placeholder codes in a temporary directory; do not "
            "edit. POST HOC, exploratory. Nobody has judged anything. No figure or row "
            "here is about a claim, an arm or a model."), "",
           (f"Overall: **{_yes(rec['ok'], 'NOT OK')}**. Placeholder sheet of "
            f"{rec['n_items_on_the_placeholder_sheet']} items; that number is the "
            "placeholder pattern's and says nothing about a real sheet."), "",
           ("Rows that start with NOT PREVENTED hold when the thing is indeed still "
            "possible through a tool of an earlier entry called directly. They are limits "
            "of the repair, recorded as limits: the earlier tools are not edited, "
            "`scripts/fp_protocol.py` because the protocol hash covers it."), "",
           "## Each finding of D196 and what answers it", "",
           "| finding | repaired by | rows | still possible through |", "|---|---|---|---|"]
    for f, how, limit in REPAIRS:
        out.append(f"| {f} | {how} | {', '.join(rec['answered'].get(f, []))} | {limit} |")
    for g, title in GROUPS:
        out += ["", f"## {title}", "", "| id | what | holds |", "|---|---|---|"]
        for r in rec["rows"]:
            if r["group"] == g:
                chk = f" (`{r['expected_check']}`)" if "expected_check" in r else ""
                out.append(f"| {r['id']} | {r['what']}{chk} | {_yes(r['ok'])} |")
    out += ["", "## The same as commands", "",
            f"`{STEPS_SH}`; each line was run through the script's entry point.", "",
            "| command | exit | expected |", "|---|---:|---:|"]
    out += [f"| `{c['command']}` | {c['exit']} | {c['expected_exit']} |"
            for c in rec["commands"]]
    return "\n".join(out) + "\n"


def readme_md(rec: dict) -> str:
    return "\n".join([
        f"# The four adjudication tool gaps of D196, guarded ({DECISION})", "",
        (f"Generated by `{SCRIPT}`. Nobody has judged anything; this directory holds no "
         "verdict, no guess and no reviewer's file."), "",
        "| file | what |", "|---|---|",
        ("| `GUARD_REHEARSAL.json`, `.md` | each gap walked on placeholder codes: what the "
         "guarded step refuses, what the take-back restores, what a direct call of an "
         "earlier tool still does |"),
        ("| `OWNER_GUARD.sh` | the walk as commands on a scratch directory; writes nothing "
         "in the repository |"), "",
        f"Rehearsal: {_yes(rec['ok'], 'NOT OK')}.", "",
        "## On a real review", "",
        "`<id>`, `<id2>`, `<id3>` are the ids of the owner's decision.", "",
        f"    make fp-close A=<id> B=<id2>      # the guarded closure: {SCRIPT} close",
        f"    uv run python {SCRIPT} close --a <id> --b <id2> --dry-run",
        f"    uv run python {SCRIPT} audit --a <id> --b <id2>",
        (f"    uv run python {SCRIPT} apply --a <id> --b <id2> --adjudicator <id3> "
         "--filled <file> --dry-run"),
        (f"    uv run python {SCRIPT} take-back --a <id> --b <id2> --adjudicator <id3> "
         "--dry-run"),
        f"    uv run python {SCRIPT} verify --a <id> --b <id2> --adjudicator <id3>",
        f"    uv run python {SCRIPT} reveal --a <id> --b <id2> --adjudicator <id3>", "",
        ("Nothing here is a step of the protocol of D116 and the protocol hash is "
         "unchanged. The tools of D116 and D172 are not edited and, called directly, still "
         "do what D196 found (rows NOT PREVENTED: "
         f"{', '.join(rec['not_prevented'])}); `audit` reads what they left. `fill` and "
         "`settle` exist on a scratch review only."), ""])


def files() -> tuple[dict[str, str], dict]:
    rec = json.loads(_dump(rehearsal()))
    return {RECORD: _dump(rec), RECORD_MD: record_md(rec), STEPS_SH: steps_sh(),
            README: readme_md(rec)}, rec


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
    row of it holds, every finding of D196 has a row that answers it, and the pages are
    the renderings of the record."""
    P, E = _load("fp_protocol"), _load("fp_execution")
    try:
        rec = json.loads((REPO / RECORD).read_text())
        absence = json.loads((REPO / ABSENCE_RECORD).read_text())
    except (OSError, json.JSONDecodeError):
        return ["a record is absent or not JSON"]
    errs = []
    if not rec.get("ok"):
        errs.append("the rehearsal record does not say ok")
    if (rec.get("protocol_sha256"), rec.get("issued_pin_sha256")) != (
            P.protocol_sha256(), E._pin_sha()):
        errs.append("the rehearsal record is of another protocol hash or pin")
    if not all(rec.get(g) and all(x.get("ok") for x in rec[g]) for g in ("rows", "commands")):
        errs.append("a row of the rehearsal record does not hold")
    if [x.get("command") for x in rec.get("commands", [])] != [c[0].lstrip("!") for c in CLI]:
        errs.append("the commands of the record are not the ones the script lists")
    ids = {r.get("id") for r in rec.get("rows", [])}
    if rec.get("findings_of_d196") != absence.get("findings") or sorted(
            ANSWERS.values()) != sorted(absence.get("findings", [])):
        errs.append("the findings are not the ones the record of D196 lists")
    if any(not rec.get("answered", {}).get(f) or not set(rec["answered"][f]) <= ids
           for f in absence.get("findings", [])):
        errs.append("a finding of D196 has no row that answers it")
    errs += leaks()
    for rel, text in ((RECORD_MD, record_md(rec)), (STEPS_SH, steps_sh()),
                      (README, readme_md(rec))):
        if not (REPO / rel).is_file() or (REPO / rel).read_text() != text:
            errs.append(f"{rel} is not the rendering of the record")
    return errs


OWN = ("close", "apply", "take-back", "verify", "reveal", "audit")
SCRATCH_ONLY = ("import", "lock", "open", "issue", "fill", "settle", "check", "seal", "next",
                "count", "revert", "receipt", "withdraw", "chain-add", "chain-check")


def main(argv: list[str] | None = None) -> int:
    A, H, E = _A(), _H(), _load("fp_execution")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("scratch")
    s.add_argument("--out", type=Path, required=True)
    for name in (*SCRATCH_ONLY, *OWN):
        s = sub.add_parser(name)
        s.add_argument("--root", type=Path, required=name in SCRATCH_ONLY)
        if name in OWN:
            s.add_argument("--a")
            s.add_argument("--b")
            s.add_argument("--adjudicator")
        if name == "import":
            s.add_argument("--archive", type=Path, required=True)
            s.add_argument("--role", choices=("first", "second"), required=True)
            s.add_argument("--sha256")
        if name == "fill":
            s.add_argument("--out", type=Path, required=True)
            s.add_argument("--policy", choices=H.FILL_POLICIES)
            s.add_argument("--leave-open", type=int)
        if name == "settle":
            s.add_argument("--leave-across-open", action="store_true")
        if name == "count":
            s.add_argument("--policy", choices=E.POLICIES)
        if name in ("close", "audit"):
            s.add_argument("--policy", choices=(*E.POLICIES, UNDECIDED),
                           help="with --root only: stands in for the owner's decision file")
        if name == "apply":
            s.add_argument("--filled", type=Path, required=True)
        if name in ("apply", "withdraw", "revert", "close", "take-back"):
            s.add_argument("--dry-run", action="store_true")
        if name == "withdraw":
            s.add_argument("--reason", choices=A.REASONS, required=True)
        if name == "revert":
            s.add_argument("--reason", choices=H.REASONS, required=True)
        if name.startswith("chain-"):
            s.add_argument("--ledger", type=Path)
        if name == "chain-add":
            s.add_argument("--step", choices=A.LEDGER_STEPS, required=True)
        if name == "chain-check":
            s.add_argument("--head")
    a = ap.parse_args(argv)
    if a.cmd == "scratch":
        print(_dump(H.scratch(a.out)), end="")
        print("fp adjudication guard scratch: ok")
        return 0
    if a.cmd and a.root is not None:
        kw = {k: v for k, v in vars(a).items()
              if k not in ("cmd", "root", "check", "a", "b", "adjudicator")}
        out = do(a.root, a.cmd, **kw)
        print(_dump(out), end="")
        print(f"fp adjudication guard {a.cmd}: "
              + (out.get("stage") or ("ok" if out["ok"] else "refused")))
        return out["exit_code"] if a.cmd == "next" else 0 if out["ok"] else 1
    if a.cmd == "verify" and not (a.a or a.b or a.adjudicator):
        errs = verify_offline()
        print("\n".join(errs) if errs else "fp adjudication guard verify: ok")
        return 1 if errs else 0
    if a.cmd in OWN:
        D, R, C = (_load("fp_adjudication_design"), _load("fp_review"),
                   _load("check_v22_fp_verdicts"))
        v, g, rc = C.VERDICTS, R.GUESS_DIR, R.RECON_DIR
        today = dt.date.today().isoformat()
        if getattr(a, "policy", None):
            raise SystemExit("--policy goes with --root; on the real review the policy is "
                             "the owner's decision file's")
        dp = REPO / E.OWNER_DECISION
        dec = json.loads(dp.read_text()) if dp.is_file() else {}
        named = dec.get("adjudicator_id")
        pol = dec.get("unresolved_across_the_defensible_boundary")
        if a.cmd in ("close", "audit"):
            if not a.a:
                raise SystemExit("--a is needed, and --b when there are two raters")
            out = close(v, g, rc, a.a, a.b, pol, D.ADJ_LABEL, a.dry_run) \
                if a.cmd == "close" else gaps(v, g, rc, a.a, a.b, pol, D.ADJ_LABEL)
        else:
            if not (a.a and a.b and a.adjudicator):
                raise SystemExit("--a, --b and --adjudicator are needed")
            D._ids_ok(a.a, a.b, a.adjudicator)
            ids = (rc, a.a, a.b, a.adjudicator)
            if a.cmd == "verify":
                errs = verify(*ids, D.ADJ_LABEL)
                out = {"errors": errs, "ok": not errs}
            elif a.cmd == "reveal":
                out = reveal(*ids, D.ADJ_LABEL)
            elif a.cmd == "apply":
                out = apply(v, g, *ids, a.filled, today, a.dry_run, named or "", D.ADJ_LABEL)
            else:
                out = take_back(v, g, *ids, today, a.dry_run, named or "", D.ADJ_LABEL)
        print(_dump(out), end="")
        print(f"fp adjudication guard {a.cmd}: " + ("ok" if out["ok"] else "refused"))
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
    print(f"fp adjudication guard: {'ok' if rec['ok'] and not bad else 'NOT OK'}")
    return 0 if rec["ok"] and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
