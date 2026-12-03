#!/usr/bin/env python3
"""The blind adjudication of the false-positive hand review when the adjudicator does not
return, or returns a file with cells left empty: rehearsed on placeholder codes, with what
either case leaves open in the estimate and in the reveal, before any person judges.

POST HOC (docs/DECISIONS.md D196). Nobody has judged anything and this script judges nothing.
It edits no file of D116, D163, D172 or D181 and adds, beside them:

1. a *recorded withdrawal* (`withdraw`): a sheet that was issued and never came back is
   taken out of the review before the closure, with an entry `ADJ_NO_RETURN` in the sheet's
   own trail and a record that holds no code. Without it a review closed over an unreturned
   sheet has an adjudication trail that neither `adj-verify` of D172 nor `verify` of D181
   passes (observed in `ABSENCE_REHEARSAL.json`);
2. an `apply` that refuses a file arriving after the withdrawal, a `verify` and a `reveal`
   that read a trail with or without a withdrawal, and a `next` that names the withdrawal;
3. a *ledger of receipts* (`chain-add`, `chain-check`): the receipt of D181 after each step,
   kept as a hash chain in a file outside the review's three directories, so that a review
   returned to an earlier state, or a step redone another way, is told from progress;
4. `ABSENCE_REHEARSAL.json`: the absent adjudicator, the abstaining one, the late file, the
   refusals and the ledger, walked on placeholder codes in a temporary directory;
5. `ABSENCE_CONSEQUENCES.json`: what unresolved items leave open, computed from the
   committed sample and thresholds; no verdict is assumed;
6. `OWNER_PACKET.md` and `OWNER_ABSENCE.sh`: each situation, what the files show, the
   commands, and the same walk as commands on a scratch directory.

    uv run python scripts/fp_adjudication_absence.py            # write the directory
    uv run python scripts/fp_adjudication_absence.py --check    # fail unless current
    uv run python scripts/fp_adjudication_absence.py verify     # offline, seconds

With `--root <dir>` a command works on a scratch review outside the repository under
`dryrun_` ids, as in D181. `fill` and `settle` exist only there and stand in for people.
"""
from __future__ import annotations

import argparse
import contextlib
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
from pathlib import Path
from statistics import NormalDist

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_absence.py"
SCHEMA = "malha-v22-fp-adjudication-absence-1"
DECISION = "D196"
OUT_DIR = "results/v22/fp_audit/adjudication_absence"
RECORD = f"{OUT_DIR}/ABSENCE_REHEARSAL.json"
RECORD_MD = f"{OUT_DIR}/ABSENCE_REHEARSAL.md"
CONSEQ = f"{OUT_DIR}/ABSENCE_CONSEQUENCES.json"
CONSEQ_MD = f"{OUT_DIR}/ABSENCE_CONSEQUENCES.md"
PACKET_MD = f"{OUT_DIR}/OWNER_PACKET.md"
STEPS_SH = f"{OUT_DIR}/OWNER_ABSENCE.sh"
README = f"{OUT_DIR}/README.md"
AUDIT_JSON = "results/v22/fp_audit/fp_audit.json"
POWER_JSON = "results/v22/fp_audit/adjudication_design/POWER_DESIGN.json"
LIMITS_JSON = "results/v22/fp_audit/adjudication_rehearsal/SEPARATION_LIMITS.json"

REASONS = ("adjudicator_did_not_return", "adjudicator_declined", "adjudicator_unavailable",
           "owner_withdrew_before_return")
LEDGER_SCHEMA = "malha-v22-fp-review-receipts-1"
LEDGER_STEPS = ("import_first", "import_second", "lock", "open", "issue", "apply", "revert",
                "withdraw", "settle", "close", "seal")
SHEET_SIZES = (10, 20, 40)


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


def _H():
    return _load("fp_adjudication_rehearsal")


# ---------------------------------------------------------------------------
# 1. the recorded withdrawal of an unreturned sheet, and the readings that know it
def paths(recon: Path, a: str, b: str, adj: str) -> dict[str, Path]:
    p = _H().paths(recon, a, b, adj)
    p["noreturn"] = recon / f"{a}__{b}.adjudication.{adj}.noreturn.json"
    return p


def _steps(p: dict[str, Path]) -> list[str]:
    return [e["step"] for e in _load("fp_machine_dry_run").trail_read(p["trail"])]


def withdraw_check(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
                   reason: str, on: str, named: str | None, label: str) -> list[str]:
    """Why an issued sheet is not withdrawn as unreturned."""
    D, M, P, R = (_load("fp_adjudication_design"), _load("fp_machine_dry_run"),
                  _load("fp_protocol"), _load("fp_review"))
    p = paths(recon, a, b, adj)
    errs = list(D.adj_audit(recon, a, b, adj)["errors"])
    if errs:
        return errs
    key = json.loads(p["key"].read_text())
    entries = M.trail_read(p["trail"])
    if M.trail_problems(entries, D._adj_genesis(key["seed"], label)) or not entries:
        errs.append("N01: the adjudication trail is broken or is not this sheet's")
    steps = [e["step"] for e in entries]
    if "ADJ_NO_RETURN" in steps:
        errs.append("N02: this sheet was withdrawn already")
    elif steps != ["ADJ_ISSUE"]:
        errs.append("N02: a file of this sheet was received; a returned sheet is taken back "
                    "with `revert` of D181, not withdrawn as unreturned")
    if (recon / P._closure_name(a, b)).exists() or p["anchor"].exists():
        errs.append("N03: the review is closed or the trail is sealed; nothing is withdrawn "
                    "after the closure")
    if reason not in REASONS:
        errs.append(f"N04: the reason is one of {', '.join(REASONS)}")
    if named is not None and adj != named:
        errs.append("N05: not the adjudicator the owner named")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on) or (entries and on < entries[-1]["at"]):
        errs.append("N06: the date is not YYYY-MM-DD or is before the sheet was issued")
    if p["filled"].exists():
        errs.append("N07: a file of this adjudicator is in place; the sheet is not unreturned")
    if _H()._codes_under(p, adj)[0]:
        errs.append("N08: the worksheet holds a code under the adjudicator's id")
    _lk, lerrs = R._lock_state(verdicts, a, b, recon, guess_dir)
    errs += [f"N09: {e}" for e in lerrs]
    return errs


def withdraw(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
             reason: str, on: str, dry_run: bool, named: str | None, label: str) -> dict:
    """Record that the issued sheet did not come back, or with `dry_run` say what would
    happen and write nothing. The worksheet is not touched. The sheet is void afterwards."""
    D, M = _load("fp_adjudication_design"), _load("fp_machine_dry_run")
    p = paths(recon, a, b, adj)
    errs = withdraw_check(verdicts, guess_dir, recon, a, b, adj, reason, on, named, label)
    rep = {"schema": SCHEMA, "kind": "adjudication_withdrawal", "dry_run": dry_run,
           "refused": errs, "written": False}
    if not errs:
        key = json.loads(p["key"].read_text())
        rep["n_items_on_the_sheet"] = key["n_items"]
        if not dry_run:
            p["noreturn"].write_text(_dump({
                "schema": SCHEMA, "kind": "adjudication_no_return_record",
                "decision": DECISION, "a": a, "b": b, "adjudicator": adj, "reason": reason,
                "withdrawn_on": on, "n_items_on_the_sheet": key["n_items"],
                "sheet_sha256": _sha_file(p["sheet"]),
                "worksheet_sha256": _sha_file(p["worksheet"]),
                "rule": ("no file of this adjudicator was received and none is applied "
                         "afterwards. What the sheet listed goes to the two raters together "
                         "on the worksheet, as D116 has it, or stays unresolved and is "
                         "counted by the closure. It holds no code.")}))
            M.trail_append(
                p["trail"], D._adj_genesis(key["seed"], label), "ADJ_NO_RETURN", "coordinator",
                ("withdrew the issued sheet: no file was received; record "
                 f"{_sha_file(p['noreturn'])}"), on,
                {"sheet": p["sheet"], "worksheet": p["worksheet"]}, [], label=label)
            rep["written"] = True
    rep["ok"] = not errs
    return rep


def apply(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
          filled: Path, on: str, dry_run: bool, named: str | None, label: str) -> dict:
    """`adj-apply` of D172, refused when the sheet was withdrawn as unreturned."""
    D = _load("fp_adjudication_design")
    if "ADJ_NO_RETURN" in _steps(paths(recon, a, b, adj)):
        return {"schema": SCHEMA, "kind": "adjudication_apply", "dry_run": dry_run,
                "ok": False, "written": False,
                "refused": [("N10: this sheet was withdrawn as unreturned; a file that "
                            "arrives afterwards is not applied")]}
    return D.adj_apply(verdicts, guess_dir, recon, a, b, adj, filled, on, dry_run, named,
                       label)


def verify(recon: Path, a: str, b: str, adj: str, label: str) -> list[str]:
    """`verify` of D181 for a trail with or without a withdrawal: with one, the steps are
    issue, withdrawal, close; the record is the one the trail names; no file of the
    adjudicator is in place and the worksheet holds no code under the adjudicator's id."""
    M = _load("fp_machine_dry_run")
    p = paths(recon, a, b, adj)
    errs = _H().verify(recon, a, b, adj, label)
    entries = M.trail_read(p["trail"]) if p["trail"].is_file() else []
    steps = [e["step"] for e in entries]
    gone = "ADJ_NO_RETURN" in steps
    if not gone and not p["noreturn"].is_file():
        return errs
    errs = [e for e in errs if not e.startswith("V03:")]
    want = ["ADJ_ISSUE", "ADJ_NO_RETURN", "ADJ_CLOSE"]
    if steps != want[:len(steps)]:
        errs.append("V03: with a withdrawal the steps are issue, withdrawal, close, in that "
                    "order, and no file is received or applied")
    if gone != p["noreturn"].is_file():
        errs.append("V07: a withdrawal in the trail without its record, or a record without "
                    "the withdrawal")
    elif gone:
        e = next(e for e in entries if e["step"] == "ADJ_NO_RETURN")
        rec = json.loads(p["noreturn"].read_text())
        if (not e["action"].endswith(_sha_file(p["noreturn"]))
                or rec.get("worksheet_sha256") != e["files"].get("worksheet")
                or rec.get("sheet_sha256") != e["files"].get("sheet")
                or rec.get("reason") not in REASONS):
            errs.append("V07: the withdrawal's record is not the one the trail names")
    if p["filled"].exists():
        errs.append("V08: a file of the adjudicator is in place beside a withdrawal")
    return errs


def reveal(recon: Path, a: str, b: str, adj: str, label: str) -> dict:
    """`reveal` of D181; a sheet withdrawn as unreturned is read with `verify` of this
    script and counts nothing."""
    P = _load("fp_protocol")
    p = paths(recon, a, b, adj)
    if "ADJ_NO_RETURN" not in (_steps(p) if p["trail"].is_file() else []):
        return _H().reveal(recon, a, b, adj, label)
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
                   no_return=True, n_answered=0,
                   reading=("the sheet was withdrawn as unreturned: there is no answer to "
                            "read the key against and nothing is counted"))
    return out


def next_step(decision: dict | None, verdicts: Path, guess_dir: Path, recon: Path,
              label: str) -> dict:
    """`next` of D181, with the two things it does not say: while a sheet is out, what the
    owner can do if it does not come back; after a withdrawal, that the rest is the
    raters'."""
    out = _H().next_step(decision, verdicts, guess_dir, recon, label)
    if out["stage"] != "O08" or not decision:
        return out
    a, b, adj = (decision["first_rater_id"], decision["second_rater_id"],
                 decision["adjudicator_id"])
    steps = _steps(paths(recon, a, b, adj))
    ids = f"--a {a} --b {b} --adjudicator {adj}"
    if steps == ["ADJ_ISSUE"]:
        out["if_the_adjudicator_does_not_return"] = {
            "what": ("this reading has no deadline and waits as long as the sheet is out. "
                     "A sheet that will not come back is withdrawn with a record; what it "
                     "listed then goes to the two raters"),
            "commands": [(f"uv run python {SCRIPT} withdraw {ids} --reason "
                         f"{REASONS[0]} --dry-run")]}
    elif "ADJ_NO_RETURN" in steps:
        out["after_the_sheet"] = {
            "sheet": "withdrawn_unreturned", "waits_on": "raters",
            "what": ("no file of this sheet is applied (N10). What it listed is settled by "
                     "the two raters together on the worksheet, as D116 has it, or stays "
                     "unresolved and is counted; then the reconciliation is checked"),
            "commands": [(f"uv run python scripts/fp_review.py reconcile check --a {a} "
                         f"--b {b}"), f"uv run python {SCRIPT} verify {ids}"]}
        out["waits_on"], out["exit_code"] = "raters", 2
    return out


# ---------------------------------------------------------------------------
# 2. the ledger of receipts: a hash chain kept outside the review's directories
def _genesis() -> str:
    return _sha(LEDGER_SCHEMA.encode())


def _canon(o) -> bytes:
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def ledger_read(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            out.append({"unreadable": True})
    return out


def ledger_problems(entries: list[dict], tree: str | None = None,
                    head: str | None = None) -> list[str]:
    """Why the ledger is not an untouched chain of one receipt per step; with `tree`, why
    the review is not in the state the last receipt names; with `head`, why the ledger is
    not the one whose last entry hash was written down elsewhere."""
    errs, prev, seen_steps, seen_trees = [], _genesis(), set(), {}
    for n, e in enumerate(entries):
        body = {k: v for k, v in e.items() if k != "entry_sha256"}
        if e.get("entry_sha256") != _sha(_canon(body)) or e.get("seq") != n \
                or e.get("prev_sha256") != prev or e.get("schema") != LEDGER_SCHEMA:
            errs.append(f"C01: entry {n} is not the next link of the chain")
        prev = e.get("entry_sha256")
        if e.get("step") not in LEDGER_STEPS:
            errs.append(f"C02: entry {n}: the step is not one of the review's")
        elif e["step"] in seen_steps:
            errs.append(f"C03: entry {n}: the step `{e['step']}` has a receipt already; a "
                        "step taken twice is a step that was undone in between")
        seen_steps.add(e.get("step"))
        if e.get("tree_sha256") in seen_trees:
            errs.append(f"C04: entry {n}: the review is in the state of entry "
                        f"{seen_trees[e['tree_sha256']]} again")
        seen_trees.setdefault(e.get("tree_sha256"), n)
    if tree is not None and (not entries or entries[-1].get("tree_sha256") != tree):
        was = seen_trees.get(tree)
        errs.append("C05: the review is not in the state the last receipt names"
                    + (f"; it is in the state after entry {was} (`{entries[was]['step']}`)"
                       if was is not None else ""))
    if head is not None and (not entries or entries[-1].get("entry_sha256") != head):
        errs.append("C06: the ledger's last entry is not the one written down")
    return errs


def ledger_add(path: Path, step: str, on: str, verdicts: Path, guess_dir: Path,
               recon: Path) -> dict:
    """Append the receipt of the review as it stands, for the step just taken."""
    for d in (verdicts, guess_dir, recon):
        if path.resolve().is_relative_to(d.resolve()):
            raise SystemExit("the ledger is kept outside the review's three directories")
    entries = ledger_read(path)
    tree = _H().receipt(verdicts, guess_dir, recon)["tree_sha256"]
    errs = ledger_problems(entries)
    if step not in LEDGER_STEPS:
        errs.append(f"C02: the step is one of {', '.join(LEDGER_STEPS)}")
    elif any(e.get("step") == step for e in entries):
        errs.append(f"C03: the step `{step}` has a receipt already")
    was = next((n for n, e in enumerate(entries) if e.get("tree_sha256") == tree), None)
    if was is not None:
        errs.append(f"C04: the review is in the state of entry {was}; nothing new to record")
    out = {"schema": SCHEMA, "kind": "ledger_add", "refused": errs, "ok": not errs}
    if not errs:
        e = {"schema": LEDGER_SCHEMA, "seq": len(entries),
             "prev_sha256": entries[-1]["entry_sha256"] if entries else _genesis(),
             "step": step, "at": on, "tree_sha256": tree}
        e["entry_sha256"] = _sha(_canon(e))
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n")
        out.update(n_entries=len(entries) + 1, head_sha256=e["entry_sha256"],
                   write_down=("the head hash goes into the commit message of the step, or "
                               "the owner's notes: somewhere this file's holder cannot "
                               "rewrite"))
    return out


def ledger_check(path: Path, verdicts: Path, guess_dir: Path, recon: Path,
                 head: str | None = None) -> dict:
    entries = ledger_read(path)
    tree = _H().receipt(verdicts, guess_dir, recon)["tree_sha256"]
    errs = ledger_problems(entries, tree, head)
    if not entries:
        errs.insert(0, "C00: there is no ledger")
    return {"schema": SCHEMA, "kind": "ledger_check", "n_entries": len(entries),
            "head_sha256": entries[-1].get("entry_sha256") if entries else None,
            "compared_with_a_head_written_down": head is not None,
            "errors": errs, "ok": not errs}


# ---------------------------------------------------------------------------
# 3. the steps of a scratch review
def settle(root: Path, leave_across_open: bool) -> int:
    """`settle` of D181; with `leave_across_open` the placeholder raters settle only the
    disagreements that do not cross the defensible boundary. Stands in for people."""
    H = _H()
    if not leave_across_open:
        return H.settle(root)
    D, E, P, R = (_load("fp_adjudication_design"), _load("fp_execution"),
                  _load("fp_protocol"), _load("fp_review"))
    a, b, _adj = H._ids()
    v, g, rc = H._dirs(root)
    ws = rc / f"{a}__{b}.worksheet.csv"
    n = sum(not r["resolved_verdict"] and not D._across(r) for r in D._ws_rows(ws))
    E._edit_rows(ws, lambda rs: [
        r if r["resolved_verdict"] or D._across(r) else {
            **r, "resolved_verdict": r["verdict_a"], "resolved_by": f"{a}+{b}",
            "resolved_on": P.DRY_DATES["resolve"], "resolution_notes": H.LABEL}
        for r in rs])
    rr = R.recon_check(v, a, b, rc, g)
    if rr["errors"]:
        raise SystemExit("\n".join(rr["errors"]))
    (rc / f"{a}__{b}.reconciliation.json").write_text(R._dump(rr))
    E.trail_record(v, g, rc, "S12", a, b, P.DRY_DATES["resolve"], H.LABEL)
    return n


def do(root: Path, name: str, **kw) -> dict:
    """One step of a scratch review: the steps of D181, and the ones added here."""
    H, E, P = _H(), _load("fp_execution"), _load("fp_protocol")
    a, b, adj = H._ids()
    v, g, rc = H._dirs(root)
    if root.resolve().is_relative_to(REPO):
        raise SystemExit("--root is a scratch directory outside the repository")
    on = P.DRY_DATES["resolve"]
    if name == "withdraw":
        return withdraw(v, g, rc, a, b, adj, kw["reason"], on, bool(kw.get("dry_run")), adj,
                        H.LABEL)
    if name == "apply":
        return apply(v, g, rc, a, b, adj, kw["filled"], on, bool(kw.get("dry_run")), adj,
                     H.LABEL)
    if name == "settle" and kw.get("leave_across_open"):
        return {"ok": True, "n_settled_by_the_placeholder_raters": settle(root, True),
                "label": H.LABEL}
    if name == "verify":
        errs = E.trail_verify(v, g, rc, a, b, H.LABEL)
        if paths(rc, a, b, adj)["sheet"].is_file():
            errs += verify(rc, a, b, adj, H.LABEL)
        return {"ok": not errs, "errors": errs}
    if name == "reveal":
        return reveal(rc, a, b, adj, H.LABEL)
    if name == "next":
        out = next_step(H._decision(), v, g, rc, H.LABEL)
        return {**out, "ok": out["exit_code"] == 0}
    if name == "count":
        return E.adjudication(v, g, rc, a, b, kw.get("policy") or E.POLICIES[0], adj)
    if name == "chain-add":
        return ledger_add(kw.get("ledger") or root / "RECEIPTS.jsonl", kw["step"],
                          P.DRY_DATES["close"], v, g, rc)
    if name == "chain-check":
        return ledger_check(kw.get("ledger") or root / "RECEIPTS.jsonl", v, g, rc,
                            kw.get("head"))
    return H.do(root, name, **{k: w for k, w in kw.items()
                               if k in ("role", "archive", "sha256", "scope", "out", "policy",
                                        "leave_open", "reason", "dry_run")})


def _seen_by(root: Path) -> list[str]:
    """`_seen_by` of D181 with the adjudication trail read by `verify` of this script."""
    H = _H()
    a, b, adj = H._ids()
    out = [x for x in H._seen_by(root) if x != "adjudication_trail"]
    if verify(H._dirs(root)[2], a, b, adj, H.LABEL):
        out.append("adjudication_trail")
    return sorted(out)


# ---------------------------------------------------------------------------
# 4. the rehearsal
LEDGER_WALK = ("import_first", "import_second", "lock", "open", "issue", "apply", "settle",
               "close", "seal")


def rehearsal() -> dict:
    H = _H()
    D, E, P = _load("fp_adjudication_design"), _load("fp_execution"), _load("fp_protocol")
    a, b, adj = H._ids()
    before = E._repo_listing()
    rows: list[dict] = []

    def row(group: str, i: str, what: str, holds, **more) -> None:
        rows.append({"group": group, "id": i, "what": what, "ok": bool(holds), **more})

    def codes(rep: dict) -> list[str]:
        return sorted({x.split(":")[0] for x in rep.get("refused", rep.get("errors", []))})

    with tempfile.TemporaryDirectory(prefix="fp_adj_absence_") as td:
        t = Path(td)
        H.scratch(t / "s")
        co = t / "s" / "review"
        ledger = t / "s" / "RECEIPTS.jsonl"
        shas = {r: (t / "s" / f"{r}.sha256").read_text().strip() for r in ("first", "second")}
        filled = t / "filled.csv"
        snaps = [t / "snap_0"]
        shutil.copytree(co, snaps[0])
        todo = [lambda: do(co, "import", role="first", archive=t / "s" / "first.tar",
                           sha256=shas["first"]),
                lambda: do(co, "import", role="second", archive=t / "s" / "second.tar",
                           sha256=shas["second"]),
                lambda: do(co, "lock"), lambda: do(co, "open"), lambda: do(co, "issue"),
                lambda: (do(co, "fill", out=filled), do(co, "apply", filled=filled))[1],
                lambda: do(co, "settle"), lambda: do(co, "close"), lambda: do(co, "seal")]
        heads, added = [], []
        for step, fn in zip(LEDGER_WALK, todo, strict=True):
            fn()
            added.append(do(co, "chain-add", step=step, ledger=ledger))
            heads.append(added[-1].get("head_sha256"))
            snaps.append(t / f"snap_{len(snaps)}")
            shutil.copytree(co, snaps[-1])
        full = ledger.read_text().splitlines(keepends=True)
        n_items = json.loads(paths(H._dirs(co)[2], a, b, adj)["key"].read_text())["n_items"]

        def at(n: int, name: str) -> Path:
            c = t / name
            shutil.copytree(snaps[n], c)
            return c

        def pz(c: Path) -> dict[str, Path]:
            return paths(H._dirs(c)[2], a, b, adj)

        def finish(c: Path, leave: bool = False) -> None:
            do(c, "settle", leave_across_open=leave)
            do(c, "close")
            do(c, "seal")

        # -- the adjudicator does not return
        c = at(5, "missing_bare")
        nx = do(c, "next")
        row("missing", "M01", "while the sheet is out the reading waits on the adjudicator "
                              "with no deadline, and says what the owner can do if the "
                              "sheet does not come back",
            nx["stage"] == "O08" and nx["waits_on"] == "adjudicator" and nx["exit_code"] == 2
            and "if_the_adjudicator_does_not_return" in nx)
        finish(c)
        bare = {"d172": bool(D.adj_verify(H._dirs(c)[2], a, b, adj, H.LABEL)),
                "d181": bool(H.verify(H._dirs(c)[2], a, b, adj, H.LABEL)),
                "here": codes({"errors": verify(H._dirs(c)[2], a, b, adj, H.LABEL)}),
                "reveal": codes(H.reveal(H._dirs(c)[2], a, b, adj, H.LABEL))}
        row("missing", "M02", "FINDING: the two raters settle everything and the review is "
                              "closed and sealed over the unreturned sheet with no "
                              "withdrawal: the closure is written, and the adjudication "
                              "trail then fails `adj-verify` of D172, `verify` of D181 and "
                              "`verify` here, and the reveal is refused. A closed review "
                              "cannot be repaired",
            bare["d172"] and bare["d181"] and bare["here"] == ["V03"]
            and bare["reveal"] == ["L02"], observed=bare)

        c = at(5, "missing")
        v, g, rc = H._dirs(c)
        r0 = H.receipt(v, g, rc)["tree_sha256"]
        dry = do(c, "withdraw", reason=REASONS[0], dry_run=True)
        row("missing", "M03", "a dry run of the withdrawal accepts, names the number of "
                              "items on the sheet and writes nothing",
            dry["ok"] and not dry["written"] and dry["n_items_on_the_sheet"] == n_items
            and H.receipt(v, g, rc)["tree_sha256"] == r0)
        ws0 = _sha_file(pz(c)["worksheet"])
        real = do(c, "withdraw", reason=REASONS[0])
        row("missing", "M04", "the withdrawal writes its record and one trail entry, leaves "
                              "the worksheet's bytes alone and puts no file of the "
                              "adjudicator in place",
            real["ok"] and real["written"] and _sha_file(pz(c)["worksheet"]) == ws0
            and pz(c)["noreturn"].is_file() and not pz(c)["filled"].exists()
            and _steps(pz(c)) == ["ADJ_ISSUE", "ADJ_NO_RETURN"])
        row("missing", "M05", "the open review with a withdrawal verifies here; `adj-verify` "
                              "of D172 and `verify` of D181, which know no withdrawal, do "
                              "not pass it",
            verify(rc, a, b, adj, H.LABEL) == [] and bool(D.adj_verify(rc, a, b, adj, H.LABEL))
            and bool(H.verify(rc, a, b, adj, H.LABEL)))
        nx = do(c, "next")
        row("missing", "M06", "the reading then sends what the sheet listed to the two "
                              "raters and names no import",
            nx["stage"] == "O08" and nx["waits_on"] == "raters" and nx["exit_code"] == 2
            and nx["after_the_sheet"]["sheet"] == "withdrawn_unreturned")
        late = at(5, "late")
        do(late, "withdraw", reason=REASONS[0])
        do(c, "fill", out=t / "late.csv")
        row("missing", "M07", "a file that arrives after the withdrawal is refused here "
                              "(N10), with and without writing",
            H._refused(lambda d: do(late, "apply", filled=t / "late.csv", dry_run=d), "N10",
                       pz(late)["worksheet"]))
        vl, gl, rl = H._dirs(late)
        raw = D.adj_apply(vl, gl, rl, a, b, adj, t / "late.csv", P.DRY_DATES["resolve"],
                          False, adj, H.LABEL)
        row("missing", "M08", "FINDING: `adj-apply` of D172, called directly, knows no "
                              "withdrawal and applies the late file; `verify` here then "
                              "refuses the trail (V03, V08). After a withdrawal the import "
                              "is this script's `apply`",
            raw["ok"] and raw["written"]
            and {"V03", "V08"} <= set(codes({"errors": verify(rl, a, b, adj, H.LABEL)})),
            d172_apply_accepted_the_late_file=bool(raw["ok"] and raw["written"]))
        finish(c)
        cnt = E.adjudication(v, g, rc, a, b, "adjudicate", adj)
        rvl = reveal(rc, a, b, adj, H.LABEL)
        row("missing", "M09", "settled by the two raters, the review closes, both trails "
                              "verify, no row is resolved by a third person and the "
                              "readings of D163 are computed",
            _seen_by(c) == [] and cnt["ok"] and cnt["n_resolved_by_a_third_person"] == 0
            and bool(E.sensitivity(v, g, rc, a, b)["share_defensible_by_cell"]))
        row("missing", "M10", "the reveal of a withdrawn sheet runs after the seal and "
                              "counts nothing",
            rvl["ok"] and rvl["void"] and rvl["no_return"] and "n" not in rvl)
        done = t / "missing_done"
        shutil.copytree(c, done)

        c = at(5, "missing_left")
        do(c, "withdraw", reason=REASONS[1])
        finish(c, leave=True)
        v, g, rc = H._dirs(c)
        pol = {p_: E.adjudication(v, g, rc, a, b, p_, adj) for p_ in E.POLICIES}
        closure = json.loads((rc / P._closure_name(a, b)).read_text())
        row("missing", "M11", "FINDING: when the raters leave what the sheet listed "
                              "unresolved, the closure of D116 is written all the same and "
                              "records how many stayed open; it does not read the owner's "
                              "policy. The count of D163 is what says so: it fails under "
                              "`adjudicate` and passes under `leave`",
            _seen_by(c) == [] and not pol["adjudicate"]["ok"] and pol["leave"]["ok"]
            and closure["reconciliation"]["n_unresolved"] == n_items
            and pol["leave"]["n_unresolved_across_the_defensible_boundary"] == n_items,
            closure_written_with_open_items_under_adjudicate=True)

        # -- withdrawals out of place
        def refusal(i, what, code, n=5, alter=None, **kw):
            c2 = at(n, f"ref_{i}")
            if alter:
                alter(c2)
            v2, g2, r2 = H._dirs(c2)
            row("withdrawal_refused", i, what, H._refused(lambda d: withdraw(
                v2, g2, r2, a, b, adj, kw.get("reason", REASONS[0]),
                kw.get("on", P.DRY_DATES["resolve"]), d, kw.get("named", adj), H.LABEL),
                code, pz(c2)["worksheet"]), expected_check=code)

        refusal("N-A", "a file was received and applied: that is a reversal (D181), not a "
                       "withdrawal", "N02", n=6)
        refusal("N-B", "the review is closed and sealed", "N03", n=9)
        refusal("N-C", "a reason that is not on the list", "N04", reason="because")
        refusal("N-D", "an adjudicator the owner did not name", "N05", named="someone_else")
        refusal("N-E", "a date before the sheet was issued", "N06", on="1999-12-31")
        refusal("N-F", "a file of the adjudicator is in place", "N07",
                alter=lambda c2: shutil.copyfile(filled, pz(c2)["filled"]))
        refusal("N-G", "a rater's verdict file changed after the lock", "N09",
                alter=lambda c2: (H._dirs(c2)[0] / f"{a}.csv").write_bytes(
                    (H._dirs(c2)[0] / f"{a}.csv").read_bytes() + b"\n"))
        refusal("N-H", "the adjudication trail removed", "N01",
                alter=lambda c2: pz(c2)["trail"].unlink())
        refusal("N-I", "withdrawn already", "N02",
                alter=lambda c2: do(c2, "withdraw", reason=REASONS[0]))

        def tamper(i, what, alter):
            c2 = t / f"tam_{i}"
            shutil.copytree(done, c2)
            alter(pz(c2))
            row("withdrawal_altered", i, what, "adjudication_trail" in _seen_by(c2))

        tamper("T-A", "the closed review: the withdrawal's record removed",
               lambda p: p["noreturn"].unlink())
        tamper("T-B", "the closed review: the reason in the record changed",
               lambda p: E._edit_json(p["noreturn"], lambda r: r.update(reason=REASONS[2])))
        tamper("T-C", "the closed review: the withdrawal cut out of the trail",
               lambda p: p["trail"].write_text("".join(
                   ln for ln in p["trail"].read_text().splitlines(keepends=True)
                   if '"ADJ_NO_RETURN"' not in ln)))
        tamper("T-D", "the closed review: a file of the adjudicator put in place",
               lambda p: shutil.copyfile(filled, p["filled"]))

        # -- the adjudicator abstains
        abst = []
        for name, k in (("every_cell_empty", n_items), ("one_cell_answered", n_items - 1),
                        ("half_the_cells_empty", n_items // 2), ("one_cell_empty", 1)):
            c = at(5, f"abst_{name}")
            v, g, rc = H._dirs(c)
            f = t / f"{name}.csv"
            do(c, "fill", out=f, leave_open=k)
            dry = do(c, "apply", filled=f, dry_run=True)
            ap = do(c, "apply", filled=f)
            nx = do(c, "next")
            again = H._refused(lambda d, c=c: do(c, "apply", filled=filled, dry_run=d),
                               "K03", pz(c)["worksheet"])
            finish(c)
            cnt = E.adjudication(v, g, rc, a, b, "adjudicate", adj)
            rvl = reveal(rc, a, b, adj, H.LABEL)
            abst.append({
                "case": name, "n_items_on_the_sheet": n_items, "n_left_empty": k,
                "dry_run_names_the_empty_cells":
                    dry["ok"] and dry["n_left_open_by_the_adjudicator"] == k,
                "applied": ap["ok"] and ap["n_answered"] == n_items - k,
                "reading_then_waits_on": nx["waits_on"],
                "a_second_file_is_refused": again,
                "closed_and_verifies": _seen_by(c) == [],
                "n_resolved_by_a_third_person": cnt["n_resolved_by_a_third_person"],
                "reveal_n_answered": rvl.get("n_answered"),
                "reveal_has_a_p_value": rvl.get(
                    "p_two_sided_binomial_shown_first_against_shown_second") is not None,
                "ok": (dry["ok"] and dry["n_left_open_by_the_adjudicator"] == k and ap["ok"]
                       and ap["n_answered"] == n_items - k and nx["waits_on"] == "raters"
                       and again and _seen_by(c) == [] and cnt["ok"]
                       and cnt["n_resolved_by_a_third_person"] == n_items - k
                       and rvl["ok"] and rvl["n_answered"] == n_items - k)})
        row("abstain", "B01", "a file with cells left empty is applied as it is: the empty "
                              "cells stay empty, the count of rows a third person resolved "
                              "is the number answered, and the reveal counts only those",
            all(x["ok"] for x in abst))
        row("abstain", "B02", "FINDING: a file with every cell empty is accepted by the "
                              "import and uses the sheet up: a second file is refused, the "
                              "reveal has no p value. An empty file is not a withdrawal; "
                              "the dry run of the import says how many cells are empty "
                              "before anything is written",
            abst[0]["applied"] and abst[0]["a_second_file_is_refused"]
            and not abst[0]["reveal_has_a_p_value"])
        c = at(5, "abst_revert")
        v, g, rc = H._dirs(c)
        do(c, "fill", out=t / "empty.csv", leave_open=n_items)
        do(c, "apply", filled=t / "empty.csv")
        rv = do(c, "revert", reason=H.REASONS[1])
        row("abstain", "B03", "an empty file applied by mistake is taken back with the "
                              "reversal of D181, which takes back no item; the sheet is "
                              "void either way and is not issued again",
            rv["ok"] and rv["written"] and rv["n_items_taken_back"] == 0
            and H._refused(lambda d: do(c, "apply", filled=filled, dry_run=d), "K0",
                           pz(c)["worksheet"]),
            n_items_taken_back=rv.get("n_items_taken_back"))
        c = at(5, "abst_left")
        v, g, rc = H._dirs(c)
        do(c, "fill", out=t / "half.csv", leave_open=n_items // 2)
        do(c, "apply", filled=t / "half.csv")
        finish(c, leave=True)
        pol = {p_: E.adjudication(v, g, rc, a, b, p_, adj) for p_ in E.POLICIES}
        row("abstain", "B04", "cells left empty by the adjudicator and then by the raters "
                              "stay unresolved in the closed review; the count fails under "
                              "`adjudicate`, passes under `leave`, and names their number",
            _seen_by(c) == [] and not pol["adjudicate"]["ok"] and pol["leave"]["ok"]
            and pol["leave"]["n_unresolved_across_the_defensible_boundary"] == n_items // 2)

        # -- the ledger of receipts
        row("ledger", "C01", "a receipt is added after each of the nine steps, the head "
                             "differs every time, and the ledger agrees with the closed "
                             "review",
            all(x["ok"] for x in added) and len(set(heads)) == len(heads)
            and do(co, "chain-check", ledger=ledger)["ok"])
        back, cut_bare, cut_head = [], [], []
        for k in range(len(LEDGER_WALK)):          # the review as it was after k steps
            c = at(k, f"back_{k}")
            lg = t / f"back_{k}.jsonl"
            lg.write_text("".join(full))
            back.append(codes(do(c, "chain-check", ledger=lg)) == ["C05"])
            lg.write_text("".join(full[:k]))
            cut_bare.append(do(c, "chain-check", ledger=lg)["ok"] if k else None)
            cut_head.append("C06" in codes(do(c, "chain-check", ledger=lg, head=heads[-1])))
        row("ledger", "C02", "the review returned whole to the state after any earlier "
                             "step, the ledger kept: the check says so every time (C05)",
            all(back), n_states=len(back))
        row("ledger", "C03", "NOT SEEN: the review and the ledger returned together to an "
                             "earlier step: the shorter ledger is a whole chain and agrees "
                             "with the review. Nothing in the two files tells",
            all(x for x in cut_bare if x is not None), n_states=len(cut_bare) - 1)
        row("ledger", "C04", "the same, compared with the head hash written down outside "
                             "the files after the last step: seen every time (C06)",
            all(cut_head), n_states=len(cut_head))
        c = at(5, "redo")
        lg = t / "redo.jsonl"
        lg.write_text("".join(full))
        do(c, "fill", out=t / "other.csv", policy="shown_first")
        do(c, "apply", filled=t / "other.csv")
        chk = codes(do(c, "chain-check", ledger=lg))
        add = codes(do(c, "chain-add", step="apply", ledger=lg))
        lg.write_text("".join(full[:5]))
        quiet = do(c, "chain-add", step="apply", ledger=lg)
        row("ledger", "C05", "a step undone and taken again another way (another file "
                             "applied to the sheet as issued), the ledger kept: the check "
                             "says the state is not the recorded one (C05) and a second "
                             "receipt for the step is refused (C03)",
            chk == ["C05"] and add == ["C03"])
        row("ledger", "C06", "NOT SEEN without the head written down: with the ledger cut "
                             "back as well, the other file's receipt is added and the "
                             "chain is whole; its head is not the head written down after "
                             "the first import",
            quiet["ok"] and quiet["head_sha256"] != heads[5]
            and "C06" in codes(do(c, "chain-check", ledger=lg, head=heads[5])))

        def damaged(i, what, edit, code):
            lg2 = t / f"lg_{i}.jsonl"
            lg2.write_text("".join(edit(list(full))))
            row("ledger_altered", i, what,
                code in codes(do(co, "chain-check", ledger=lg2)), expected_check=code)

        damaged("L-A", "an entry removed from the middle", lambda ls: ls[:3] + ls[4:], "C01")
        damaged("L-B", "two entries exchanged", lambda ls: [ls[1], ls[0], *ls[2:]], "C01")
        damaged("L-C", "the state hash of an entry changed",
                lambda ls: [ls[0].replace(json.loads(ls[0])["tree_sha256"], "0" * 64),
                            *ls[1:]], "C01")
        damaged("L-D", "the last entry removed", lambda ls: ls[:-1], "C05")
        c = at(6, "ledger_revert")
        lg = t / "ledger_revert.jsonl"
        lg.write_text("".join(full[:6]))
        do(c, "revert", reason=H.REASONS[1])
        r1 = do(c, "chain-add", step="revert", ledger=lg)
        c2 = at(5, "ledger_withdraw")
        lg2 = t / "ledger_withdraw.jsonl"
        lg2.write_text("".join(full[:5]))
        do(c2, "withdraw", reason=REASONS[0])
        r2 = do(c2, "chain-add", step="withdraw", ledger=lg2)
        row("ledger", "C07", "a reversal of D181 and a withdrawal, both taken in the open, "
                             "are steps with a receipt of their own and leave the chain "
                             "whole",
            r1["ok"] and r2["ok"] and do(c, "chain-check", ledger=lg)["ok"]
            and do(c2, "chain-check", ledger=lg2)["ok"])
        try:
            inside = ledger_add(H._dirs(c)[2] / "RECEIPTS.jsonl", "settle", "2000-01-05",
                                *H._dirs(c))["ok"]
        except SystemExit:
            inside = False
        row("ledger", "C08", "a ledger inside one of the review's directories is refused",
            not inside)
        cli = cli_walk(t / "cli")
    row("repository", "Z01", "the repository's verdict, reconciliation and guess "
                             "directories are as they were, and `verify` says not_started",
        E._repo_listing() == before and P.verify()["state"] == "not_started")
    rec = {
        "schema": SCHEMA, "kind": "adjudication_absence_rehearsal", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("the blind adjudication on placeholder codes when the adjudicator does not "
                 "return, returns late, or leaves cells empty; the withdrawal and its "
                 "refusals; the ledger of receipts against a review returned to an earlier "
                 "state. Says nothing about any claim, arm or model"),
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": E._pin_sha(),
        "label_on_every_filled_row": H.LABEL, "placeholder_ids": [a, b, adj],
        "written_in": "a temporary directory, deleted",
        "n_items_on_the_placeholder_sheet": n_items,
        "abstentions": abst, "rows": rows, "commands": cli,
        "holds_a_code_or_an_item": False,
        "findings": [r["id"] for r in rows if r["what"].startswith("FINDING")],
        "not_seen": [r["id"] for r in rows if r["what"].startswith("NOT SEEN")],
    }
    rec["ok"] = (all(x["ok"] for x in rows) and all(x["ok"] for x in abst)
                 and all(x["ok"] for x in cli))
    return rec


# ---------------------------------------------------------------------------
# 5. the same walk as commands
ME = f"$PY {SCRIPT}"
CLI = [  # (arguments, expected exit code, what a person does at this point)
    ("scratch --out $T", 0, "two placeholder raters and an empty review"),
    (("import --root $T/review --role first --archive $T/first.tar "
      "--sha256 $(cat $T/first.sha256)"), 0, None),
    ("chain-add --root $T/review --step import_first", 0,
     "after each step: a receipt, its head hash written down outside the files"),
    (("import --root $T/review --role second --archive $T/second.tar "
      "--sha256 $(cat $T/second.sha256)"), 0, None),
    ("chain-add --root $T/review --step import_second", 0, None),
    ("lock --root $T/review", 0, None),
    ("chain-add --root $T/review --step lock", 0, None),
    ("open --root $T/review", 0, None),
    ("chain-add --root $T/review --step open", 0, None),
    ("issue --root $T/review", 0, None),
    ("chain-add --root $T/review --step issue", 0, None),
    ("chain-check --root $T/review", 0, None),
    ("next --root $T/review", 2, "the sheet is out; the reading waits on the adjudicator"),
    ("!cp -r $T/review $T/abstains", 0, "a copy, for the adjudicator who leaves cells empty"),
    ("withdraw --root $T/review --reason adjudicator_did_not_return --dry-run", 0,
     "the sheet does not come back"),
    ("withdraw --root $T/review --reason adjudicator_did_not_return", 0, None),
    ("chain-add --root $T/review --step withdraw", 0, None),
    ("verify --root $T/review", 0, "an open review with a withdrawal verifies"),
    ("next --root $T/review", 2, "the rest is the two raters'"),
    ("fill --root $T/review --out $T/late.csv", 0,
     "stands in for a file that arrives late: placeholder codes"),
    ("apply --root $T/review --filled $T/late.csv", 1, "refused: the sheet was withdrawn"),
    ("settle --root $T/review", 0, "stands in for the two raters: placeholder codes"),
    ("chain-add --root $T/review --step settle", 0, None),
    ("count --root $T/review --policy adjudicate", 0, "nothing across the boundary is open"),
    ("close --root $T/review", 0, None),
    ("chain-add --root $T/review --step close", 0, None),
    ("withdraw --root $T/review --reason adjudicator_did_not_return", 1, "refused: closed"),
    ("seal --root $T/review", 0, None),
    ("chain-add --root $T/review --step seal", 0, None),
    ("verify --root $T/review", 0, None),
    ("reveal --root $T/review", 0, "withdrawn: counts nothing"),
    ("chain-check --root $T/review", 0, None),
    ("fill --root $T/abstains --out $T/half.csv --leave-open 16", 0,
     "stands in for an adjudicator who leaves cells empty"),
    ("apply --root $T/abstains --filled $T/half.csv --dry-run", 0,
     "the dry run says how many cells are empty"),
    ("apply --root $T/abstains --filled $T/half.csv", 0, None),
    ("chain-check --root $T/abstains", 1,
     "the copied ledger has no receipt of this import: the check says so"),
    ("withdraw --root $T/abstains --reason adjudicator_declined", 1,
     "refused: a file was received"),
    ("settle --root $T/abstains --leave-across-open", 0,
     "the raters leave the empty cells unresolved"),
    ("count --root $T/abstains --policy adjudicate", 1,
     "the owner's policy asks for an adjudicator: the count fails"),
    ("count --root $T/abstains --policy leave", 0, None),
    ("close --root $T/abstains", 0, "the closure itself does not read the policy"),
    ("seal --root $T/abstains", 0, None),
    ("verify --root $T/abstains", 0, None),
    ("reveal --root $T/abstains", 0, "counts the answered cells only"),
]


def steps_sh() -> str:
    out = ["#!/usr/bin/env bash",
           (f"# {DECISION}: the absent and the abstaining adjudicator as commands, on "
            "placeholder codes in a"),
           (f"# scratch directory. Generated by {SCRIPT}; do not edit. Writes nothing in "
            "the"),
           ("# repository. `fill` and `settle` stand in for people; nothing here is a "
            "verdict."),
           "# Exit 0: every command ended as expected.",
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
    out += [('if [ "$bad" = 0 ]; then echo "fp adjudication absence as commands: ok"; '
             'else echo "fp adjudication absence as commands: NOT OK"; fi'), "exit $bad", ""]
    return "\n".join(out)


def cli_walk(t: Path) -> list[dict]:
    """Every line of `OWNER_ABSENCE.sh` through `main`, in this process."""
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
# 6. what unresolved items leave open: the committed sample, no verdict
def _moved(s: dict, N: int) -> float:
    """The share of the cell that one sampled item of the stratum stands for."""
    return s["size"] / s["sampled"] / N


def placement(strata: list[dict], u: int, widest: bool) -> list[int]:
    """`u` unresolved items among the ones both raters judge, placed in the strata where
    one item moves the share most (or least) first."""
    N = sum(s["size"] for s in strata)
    order = sorted(range(len(strata)), key=lambda i: (_moved(strata[i], N), i),
                   reverse=widest)
    out = [0] * len(strata)
    for i in order:
        out[i] = min(u, strata[i]["reliability"])
        u -= out[i]
    if u:
        raise ValueError("more unresolved items than items both raters judge")
    return out


def adverse_reading(strata: list[dict], us: list[int], z: float, level: float,
                    bracket: tuple[float, float]) -> list[dict]:
    """For each scenario share of D172, every sample the design can draw, with the
    unresolved items counted against the side being placed: all not defensible when the
    share is placed on the changed side (the lower reading), all defensible when it is
    placed on the unchanged side (the upper reading)."""
    D, H = _load("fp_adjudication_design"), _H()
    N = sum(s["size"] for s in strata)
    open_ = sum(s["sampled"] < s["size"] for s in strata)
    bounds = [H.exact_bounds(s["size"], s["sampled"], (1 - level) / max(open_, 1))
              for s in strata]
    samples = []
    for ks in itertools.product(*(range(s["sampled"] + 1) for s in strata)):
        lo = tuple(max(0, k - u) for k, u in zip(ks, us, strict=True))
        hi = tuple(min(s["sampled"], k + u) for k, u, s in zip(ks, us, strata, strict=True))
        samples.append((ks, D.interval(strata, lo, z)[1], D.interval(strata, hi, z)[2],
                        sum(bounds[i][k][0] for i, k in enumerate(lo)) / N,
                        sum(bounds[i][k][1] for i, k in enumerate(hi)) / N))
    out = []
    for q in D.SHARE_GRID:
        Ks = D.scenario_counts(strata, q)
        pm = [D._hyper(s["size"], K, s["sampled"]) for s, K in zip(strata, Ks, strict=True)]
        acc = dict.fromkeys(("an", "bn", "ae", "be"), 0.0)
        for ks, nlo, nhi, elo, ehi in samples:
            pr = math.prod(pm[i][k] for i, k in enumerate(ks))
            if pr == 0.0:
                continue
            acc["an"] += pr * (nlo >= bracket[1] - 1e-12)
            acc["bn"] += pr * (nhi <= bracket[0] + 1e-12)
            acc["ae"] += pr * (elo >= bracket[1] - 1e-12)
            acc["be"] += pr * (ehi <= bracket[0] + 1e-12)
        out.append({"scenario_share": float(q),
                    "normal": {"p_on_the_changed_side": _r(acc["an"]),
                               "p_on_the_unchanged_side": _r(acc["bn"])},
                    "exact_bounds": {"p_on_the_changed_side": _r(acc["ae"]),
                                     "p_on_the_unchanged_side": _r(acc["be"])}})
    return out


def _placed(grid: list[dict], kind: str, power: float) -> dict:
    up = [g["scenario_share"] for g in grid if g[kind]["p_on_the_changed_side"] >= power]
    down = [g["scenario_share"] for g in grid if g[kind]["p_on_the_unchanged_side"] >= power]
    return {"smallest_scenario_share_placed_on_the_changed_side": min(up) if up else None,
            "largest_scenario_share_placed_on_the_unchanged_side": max(down) if down else None,
            "n_scenario_shares_not_placed_on_either_side":
                sum(g["scenario_share"] not in up and g["scenario_share"] not in down
                    for g in grid)}


def consequences() -> dict:
    D, H = _load("fp_adjudication_design"), _H()
    audit = json.loads((REPO / AUDIT_JSON).read_text())
    power = json.loads((REPO / POWER_JSON).read_text())
    z = NormalDist().inv_cdf(0.5 + D.LEVEL / 2)
    dom = D._domains(audit)
    cells = {}
    for cell, d in dom.items():
        st = d["all"]
        N = sum(s["size"] for s in st)
        per = [_moved(s, N) for s in st if s["reliability"]]
        cells[cell] = {
            "n_false_positives": N, "n_sampled": sum(s["sampled"] for s in st),
            "n_items_both_raters_judge": sum(s["reliability"] for s in st),
            "share_one_unresolved_item_leaves_open": {"smallest": _r(min(per)),
                                                      "largest": _r(max(per))},
            "share_left_open_if_every_shared_item_is_unresolved":
                _r(sum(s["reliability"] * _moved(s, N) for s in st))}
    contrasts = {}
    for h, c in sorted(power["contrasts"].items()):
        if c["reading"] != "decision_moves_inside_a_bracket":
            contrasts[h] = {"reading": c["reading"]}
            continue
        st = dom[c["cell"]]["agent_originated"]
        N = sum(s["size"] for s in st)
        br = (c["threshold"]["decision_kept_up_to_q"], c["threshold"]["decision_changed_from_q"])
        most = sum(s["reliability"] for s in st)
        by_u = []
        for u in range(most + 1):
            one = {"n_unresolved": u}
            for name, widest in (("where_one_item_moves_the_share_most", True),
                                 ("where_one_item_moves_the_share_least", False)):
                us = placement(st, u, widest)
                grid = adverse_reading(st, us, z, D.LEVEL, br)
                one[name] = {
                    "per_stratum": us,
                    "share_left_open": _r(sum(x * _moved(s, N)
                                              for x, s in zip(us, st, strict=True))),
                    "normal": _placed(grid, "normal", D.POWER_AT),
                    "exact_bounds": _placed(grid, "exact_bounds", D.POWER_AT)}
            by_u.append(one)

        def first(kind: str, side: str, name: str, by_u=by_u):
            return next((x["n_unresolved"] for x in by_u if x[name][kind][side] is None), None)

        contrasts[h] = {
            "reading": c["reading"], "cell": c["cell"], "bracket": list(br),
            "bracket_width": _r(br[1] - br[0]),
            "strata": [{k: s[k] for k in ("category", "size", "sampled", "reliability")}
                       for s in st],
            "n_items_both_raters_judge": most,
            "smallest_n_unresolved_at_which_the_share_left_open_is_wider_than_the_bracket": {
                name: next((x["n_unresolved"] for x in by_u
                            if x[name]["share_left_open"] > br[1] - br[0] + 1e-12), None)
                for name in ("where_one_item_moves_the_share_most",
                             "where_one_item_moves_the_share_least")},
            "smallest_n_unresolved_at_which_no_scenario_share_is_placed": {
                f"{kind}|{side_name}|{name}": first(kind, side, name)
                for kind in ("normal", "exact_bounds")
                for side_name, side in (
                    ("changed_side", "smallest_scenario_share_placed_on_the_changed_side"),
                    ("unchanged_side",
                     "largest_scenario_share_placed_on_the_unchanged_side"))
                for name in ("where_one_item_moves_the_share_most",
                             "where_one_item_moves_the_share_least")},
            "by_n_unresolved": by_u}
    n_rel = audit["sampling"]["n_reliability"]
    rp = H.reveal_power(n_rel)
    reveal_rows = []
    for r in rp["preferences"]:
        need = r["smallest_n_from_which_the_power_stays_at_or_above_it"]
        reveal_rows.append({
            "preference": r["preference"], "answered_items_needed": need,
            "empty_cells_a_sheet_can_carry": {
                str(m): (m - need if need is not None and m >= need else None)
                for m in (*SHEET_SIZES, n_rel)}})
    return {
        "schema": SCHEMA, "kind": "absence_consequences", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("properties of the committed audit sample and of an adjudication sheet "
                 "when items stay unresolved. No verdict exists and none is assumed; no "
                 "figure here is about any claim, arm or model, and none is an expectation "
                 "of how many items a person will leave open"),
        "inputs": {AUDIT_JSON: _sha_file(REPO / AUDIT_JSON),
                   POWER_JSON: _sha_file(REPO / POWER_JSON)},
        "hand_audit_status_when_written": audit["hand_audit"]["status"],
        "level": D.LEVEL, "power": D.POWER_AT,
        "definitions": {
            "unresolved": ("a disagreement across the defensible boundary that neither the "
                           "adjudicator nor the two raters together resolved. It can only "
                           "be an item both raters judge"),
            "share_left_open": ("the distance between the lower and the upper disagreement "
                                "bound of D163 (reading A2) that the unresolved items "
                                "alone account for: each stands for size / sampled false "
                                "positives of its stratum"),
            "adverse_reading": ("the unresolved items are counted against the side being "
                                "placed: as not defensible for the changed side, as "
                                "defensible for the unchanged side. The resolved count is "
                                "the one a complete adjudication would give under the "
                                "scenario of D172 (the same share in every stratum), from "
                                "which up to that many are taken or to which they are "
                                "added, within the sample's range"),
            "placed": ("the interval of the adverse reading lies wholly on that side with "
                       "at least the stated power"),
            "limit": ("two placements of the unresolved items per count, not every "
                      "placement; one spread of the share over the strata, not the three "
                      "of D181. With no unresolved item the row is the reading of D181 for "
                      "that spread")},
        "computed": ("every sample the design can draw is enumerated with its probability; "
                     "nothing is simulated"),
        "cells": cells, "contrasts": contrasts,
        "reveal": {"alpha": rp["alpha"], "power": rp["power"],
                   "smallest_n_at_which_any_outcome_is_below_alpha":
                       rp["smallest_n_at_which_any_outcome_is_below_alpha"],
                   "n_items_both_raters_judge": n_rel, "rows": reveal_rows,
                   "what": ("the reveal counts answered cells only. `answered items "
                            "needed` is the reading of D181; the other columns are a "
                            "sheet of that many items less that number, empty where the "
                            "sheet is too short even when every cell is answered. A sheet "
                            "withdrawn as unreturned has none")},
    }


# ---------------------------------------------------------------------------
# 7. the pages
def _yes(v, bad="NO") -> str:
    return "yes" if v else bad


def _head(title: str, src: str) -> list[str]:
    return [f"# {title} ({DECISION})", "",
            (f"Generated by `{SCRIPT}`{src}; do not edit. POST HOC, exploratory. Nobody has "
             "judged anything. No figure or row here is about a claim, an arm or a model."),
            ""]


def record_md(rec: dict) -> str:
    out = _head("The adjudicator who does not return, or leaves cells empty: the rehearsal",
                " on placeholder codes in a temporary directory")
    out += [(f"Overall: **{_yes(rec['ok'], 'NOT OK')}**. Placeholder sheet of "
            f"{rec['n_items_on_the_placeholder_sheet']} items; that number is the "
            "placeholder pattern's and says nothing about a real sheet."), "",
            ("Rows that start with FINDING hold when the gap they describe is observed; "
            "rows that start with NOT SEEN hold when the thing is indeed not noticed. "
            "Both are limits, recorded as limits."), ""]
    titles = {"missing": "The sheet does not come back",
              "withdrawal_refused": "Withdrawals out of place, each refused under its check",
              "withdrawal_altered": "A closed review with a withdrawal, altered",
              "abstain": "The adjudicator leaves cells empty",
              "ledger": "The ledger of receipts against a review returned to an earlier state",
              "ledger_altered": "The ledger altered", "repository": "The repository"}
    for g, title in titles.items():
        out += [f"## {title}", "", "| id | what | holds |", "|---|---|---|"]
        out += [f"| {r['id']} | {r['what']}"
                + (f" (`{r['expected_check']}`)" if "expected_check" in r else "")
                + f" | {_yes(r['ok'])} |" for r in rec["rows"] if r["group"] == g]
        out.append("")
        if g == "abstain":
            out += [("| case | cells left empty | applied | then waits on | second file "
                    "refused | closes and verifies | rows a third person resolved | reveal "
                    "counts | reveal has a p value |"), "|---|---:|---|---|---|---|---:|---:|---|"]
            out += [f"| `{x['case']}` | {x['n_left_empty']} | {_yes(x['applied'])} | "
                    f"{x['reading_then_waits_on']} | {_yes(x['a_second_file_is_refused'])} | "
                    f"{_yes(x['closed_and_verifies'])} | {x['n_resolved_by_a_third_person']} "
                    f"| {x['reveal_n_answered']} | {_yes(x['reveal_has_a_p_value'], 'no')} |"
                    for x in rec["abstentions"]]
            out.append("")
    out += ["## The same as commands", "",
            f"`{STEPS_SH}`; each line was run through the script's entry point.", "",
            "| command | exit | expected |", "|---|---:|---:|"]
    out += [f"| `{c['command']}` | {c['exit']} | {c['expected_exit']} |"
            for c in rec["commands"]]
    return "\n".join(out) + "\n"


def conseq_md(con: dict) -> str:
    out = _head("What unresolved items leave open, before any verdict",
                f" from `{AUDIT_JSON}` and the thresholds of `{POWER_JSON}`")
    out += [(f"`hand_audit.status`: `{con['hand_audit_status_when_written']}`. Level "
            f"{con['level']}, power {con['power']}. {con['computed'].capitalize()}."), ""]
    out += [f"- `{k}`: {v}" for k, v in sorted(con["definitions"].items())]
    out += ["", "## Per cell: the share one unresolved item stands for", "",
            ("| cell | false positives | sampled | items both raters judge | one item, "
            "smallest | largest | every shared item unresolved |"),
            "|---|---:|---:|---:|---:|---:|---:|"]
    for cell, c in con["cells"].items():
        s = c["share_one_unresolved_item_leaves_open"]
        out.append(f"| `{cell.replace('|', ' / ')}` | {c['n_false_positives']} | "
                   f"{c['n_sampled']} | {c['n_items_both_raters_judge']} | {s['smallest']} | "
                   f"{s['largest']} | {c['share_left_open_if_every_shared_item_is_unresolved']} |")
    out += ["", "## Registered contrasts: how many unresolved items the placement survives",
            ""]
    for h, c in con["contrasts"].items():
        if c["reading"] != "decision_moves_inside_a_bracket":
            out.append(f"- **{h}**: no share on the committed grid of D064 moves the "
                       "decision (D172); nothing to place.")
            continue
        w = c["smallest_n_unresolved_at_which_the_share_left_open_is_wider_than_the_bracket"]
        out += [(f"- **{h}**: cell `{c['cell']}`, the decision changes between q = "
                f"{c['bracket'][0]} and q = {c['bracket'][1]} (D172), a bracket "
                f"{c['bracket_width']} wide; {c['n_items_both_raters_judge']} items of the "
                "domain are judged by both raters. The share the unresolved items leave "
                "open is wider than the bracket from "
                f"{w['where_one_item_moves_the_share_most']} unresolved item(s) placed "
                "where one moves the share most, and from "
                f"{w['where_one_item_moves_the_share_least']} placed where it moves least."),
                "", ("  Smallest number of unresolved items at which no scenario share is "
                    "placed any more (`None`: some share is placed at every count):"), "",
                "  | interval | side | items placed where one moves the share most | least |",
                "  |---|---|---:|---:|"]
        f = c["smallest_n_unresolved_at_which_no_scenario_share_is_placed"]
        for kind in ("normal", "exact_bounds"):
            for side in ("changed_side", "unchanged_side"):
                out.append(f"  | {kind} | {side} | "
                           f"{f[f'{kind}|{side}|where_one_item_moves_the_share_most']} | "
                           f"{f[f'{kind}|{side}|where_one_item_moves_the_share_least']} |")
        out += ["", ("  With the unresolved items placed where one moves the share most "
                    "(normal interval | exact bounds):"), "",
                ("  | unresolved | share left open | changed side from | unchanged side up "
                "to | shares not placed | changed side from | unchanged side up to | shares "
                "not placed |"), "  |---:|---:|---:|---:|---:|---:|---:|---:|"]
        for x in c["by_n_unresolved"]:
            m = x["where_one_item_moves_the_share_most"]
            cols = [m[k][j] for k in ("normal", "exact_bounds") for j in (
                "smallest_scenario_share_placed_on_the_changed_side",
                "largest_scenario_share_placed_on_the_unchanged_side",
                "n_scenario_shares_not_placed_on_either_side")]
            out.append(f"  | {x['n_unresolved']} | {m['share_left_open']} | "
                       + " | ".join(str(v) for v in cols) + " |")
        out.append("")
    rv = con["reveal"]
    sizes = list(rv["rows"][0]["empty_cells_a_sheet_can_carry"])
    out += ["", "## The reveal: how many empty cells a sheet can carry", "", rv["what"] + ".",
            "", (f"Exact two-sided binomial test at {rv['alpha']}, power {rv['power']}. Below "
            f"{rv['smallest_n_at_which_any_outcome_is_below_alpha']} answered items no "
            "outcome is below the level."), "",
            "| preference | answered items needed | "
            + " | ".join(f"sheet of {m}" for m in sizes) + " |",
            "|---:|---:|" + "---:|" * len(sizes)]
    out += [f"| {r['preference']} | {r['answered_items_needed']} | "
            + " | ".join(str(r["empty_cells_a_sheet_can_carry"][m]) for m in sizes) + " |"
            for r in rv["rows"]]
    return "\n".join(out) + "\n"


SITUATIONS = [
    ("The sheet is out and nothing has come back",
     "`next` says O08, waits on the adjudicator, exit 2, for as long as the sheet is out",
     ("wait, or withdraw the sheet with a reason; then the two raters settle what it listed "
     "on the worksheet, or leave it unresolved"),
     ["{me} withdraw {ids} --reason adjudicator_did_not_return --dry-run",
      "{me} withdraw {ids} --reason adjudicator_did_not_return",
      "{me} verify {ids}"], "M01-M06, M09-M10"),
    ("A file arrives after the withdrawal",
     "the trail holds `ADJ_NO_RETURN`",
     ("it is not applied. Use `apply` of this script, which refuses it; `adj-apply` of D172 "
     "called directly would apply it and the trail would then not verify"),
     ["{me} apply {ids} --filled <file> --dry-run"], "M07, M08"),
    ("The file has empty cells",
     "the dry run of the import prints `n_left_open_by_the_adjudicator`",
     ("apply it as it is; the empty cells go to the two raters. The sheet is used up by one "
     "file, an empty one included: read the dry run first"),
     ["{me} apply {ids} --filled <file> --dry-run", "{me} apply {ids} --filled <file>",
      "uv run python scripts/fp_review.py reconcile check --a <id> --b <id2>"],
     "B01-B03"),
    ("Items stay unresolved after the adjudicator and the raters",
     "`fp_execution.py adjudication` exits 1 under the policy `adjudicate`",
     ("the closure of D116 does not read the policy and would be written: run the count "
     "before `close`. Closing with such items open under `adjudicate` departs from the "
     "owner's decision and needs a dated entry; `ABSENCE_CONSEQUENCES.md` says what the "
     "open items cost"),
     ["uv run python scripts/fp_execution.py adjudication --a <id> --b <id2>"],
     "M11, B04"),
    ("The wrong file was applied, or the adjudicator was not blind",
     "the trail holds `ADJ_APPLY`", "the recorded reversal of D181, before the closure",
     [("uv run python scripts/fp_adjudication_rehearsal.py revert {ids} --reason "
      "wrong_file_applied --dry-run")], "B03; D181"),
    ("After every step, whatever it was",
     "nothing in the review's files tells a review returned whole to an earlier state",
     ("add a receipt to a ledger kept outside the review's directories and put the head "
     "hash it prints into the commit message of the step; check it before the next step"),
     ["{me} chain-add --ledger <file> --step <step>",
      "{me} chain-check --ledger <file> --head <hash written down>"], "C01-C08"),
    ("After the closure and the seal",
     "`next` says O12 or O13",
     "read the key against the answers; a withdrawn sheet counts nothing",
     ["{me} verify {ids}", "{me} reveal {ids}"], "M10, B01"),
]


def packet_md(rec: dict, con: dict) -> str:
    me, ids = f"uv run python {SCRIPT}", "--a <id> --b <id2> --adjudicator <id3>"
    out = _head("The owner's packet for an adjudicator who is absent or abstains", "")
    out += [("Nothing here starts a review, names a person or changes the owner's decision "
            "file. Each situation was walked on placeholder codes "
            f"(`ABSENCE_REHEARSAL.md`: {_yes(rec['ok'], 'NOT OK')}); the last column names "
            "the rows. `<id>`, `<id2>`, `<id3>` are the ids of the owner's decision."), ""]
    for n, (title, shows, does, cmds, rows_) in enumerate(SITUATIONS, 1):
        out += [f"## {n}. {title}", "", f"- The files show: {shows}.", f"- What to do: {does}.",
                f"- Rehearsed in: {rows_}.", ""]
        out += [f"      {c.format(me=me, ids=ids)}" for c in cmds] + [""]
    out += ["## Reasons a withdrawal takes", ""] + [f"- `{r}`" for r in REASONS]
    out += ["", "## Steps a receipt takes", "", ", ".join(f"`{s}`" for s in LEDGER_STEPS), "",
            "## What the rehearsal found and did not repair", ""]
    out += [f"- {r['id']}: {r['what']}" for r in rec["rows"] if r["id"] in
            (*rec["findings"], *rec["not_seen"])]
    h1 = [(h, c) for h, c in con["contrasts"].items() if "bracket" in c]
    out += ["", "## What an unresolved item costs", "",
            "`ABSENCE_CONSEQUENCES.md` has the tables. In short, from the committed sample:",
            ""]
    for h, c in h1:
        w = c["smallest_n_unresolved_at_which_the_share_left_open_is_wider_than_the_bracket"]
        out.append(f"- {h}: the bracket in which the decision moves is {c['bracket_width']} "
                   "wide; the share left open by unresolved items is wider than that from "
                   f"{w['where_one_item_moves_the_share_most']} item(s) in the stratum where "
                   "one item moves the share most.")
    out += [(f"- The reveal needs at least "
            f"{con['reveal']['smallest_n_at_which_any_outcome_is_below_alpha']} answered "
            "cells before any outcome differs from a coin; empty cells are not answers."), "",
            "## Try it", "", f"    bash {STEPS_SH}      # scratch directory, placeholder codes",
            f"    {me} verify      # offline, seconds", ""]
    return "\n".join(out)


def readme_md(rec: dict, con: dict) -> str:
    return "\n".join([
        f"# The adjudicator who is absent or abstains ({DECISION})", "",
        (f"Generated by `{SCRIPT}`. Nobody has judged anything; this directory holds no "
        "verdict, no guess and no reviewer's file."), "",
        "| file | what |", "|---|---|",
        "| `OWNER_PACKET.md` | each situation, what the files show, the commands |",
        ("| `ABSENCE_REHEARSAL.json`, `.md` | the walk on placeholder codes: the sheet that "
        "does not come back, the late file, empty cells, the ledger of receipts |"),
        ("| `ABSENCE_CONSEQUENCES.json`, `.md` | what unresolved items leave open in the "
        "estimate and the reveal; no verdict is assumed |"),
        ("| `OWNER_ABSENCE.sh` | the walk as commands on a scratch directory; writes nothing "
        "in the repository |"), "",
        (f"Rehearsal: {_yes(rec['ok'], 'NOT OK')}. Estimate when written: "
        f"`{con['hand_audit_status_when_written']}`."), "",
        ("Nothing here is a step of the protocol of D116 and the protocol hash is unchanged. "
        "`withdraw`, `apply`, `verify`, `reveal`, `chain-add` and `chain-check` also run on "
        "the real review; `fill` and `settle` do not exist there."), ""])


def files() -> tuple[dict[str, str], dict]:
    rec, con = (json.loads(_dump(x)) for x in (rehearsal(), consequences()))
    return {RECORD: _dump(rec), RECORD_MD: record_md(rec), CONSEQ: _dump(con),
            CONSEQ_MD: conseq_md(con), PACKET_MD: packet_md(rec, con), STEPS_SH: steps_sh(),
            README: readme_md(rec, con)}, rec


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
    row of it holds, the consequences are what the committed sample gives and agree with
    D181 where no item is unresolved, and the pages are the renderings of the records."""
    P, E = _load("fp_protocol"), _load("fp_execution")
    try:
        rec = json.loads((REPO / RECORD).read_text())
        con = json.loads((REPO / CONSEQ).read_text())
    except (OSError, json.JSONDecodeError):
        return ["a record of the directory is absent or not JSON"]
    errs = []
    if not rec.get("ok"):
        errs.append("the rehearsal record does not say ok")
    if (rec.get("protocol_sha256"), rec.get("issued_pin_sha256")) != (
            P.protocol_sha256(), E._pin_sha()):
        errs.append("the rehearsal record is of another protocol hash or pin")
    if not all(rec.get(g) and all(x.get("ok") for x in rec[g])
               for g in ("rows", "abstentions", "commands")):
        errs.append("a row of the rehearsal record does not hold")
    if [x.get("command") for x in rec.get("commands", [])] != [c[0].lstrip("!") for c in CLI]:
        errs.append("the commands of the record are not the ones the script lists")
    if _dump(consequences()) != (REPO / CONSEQ).read_text():
        errs.append("the consequences are not what the committed sample and thresholds give")
    errs += agrees_with_d181(con)
    errs += leaks()
    for rel, text in ((RECORD_MD, record_md(rec)), (CONSEQ_MD, conseq_md(con)),
                      (PACKET_MD, packet_md(rec, con)), (STEPS_SH, steps_sh()),
                      (README, readme_md(rec, con))):
        if not (REPO / rel).is_file() or (REPO / rel).read_text() != text:
            errs.append(f"{rel} is not the rendering of the records")
    return errs


def agrees_with_d181(con: dict) -> list[str]:
    """With no unresolved item the placement is the one D181 committed for the same spread."""
    lim = json.loads((REPO / LIMITS_JSON).read_text())
    errs = []
    for h, c in con["contrasts"].items():
        if "by_n_unresolved" not in c:
            continue
        zero = c["by_n_unresolved"][0]["where_one_item_moves_the_share_most"]
        for kind in ("normal", "exact_bounds"):
            ref = lim["contrasts"][h]["placed"][f"{kind}|same_share_in_every_stratum"]
            if any(zero[kind][k] != ref[k] for k in (
                    "smallest_scenario_share_placed_on_the_changed_side",
                    "largest_scenario_share_placed_on_the_unchanged_side")) or \
                    zero[kind]["n_scenario_shares_not_placed_on_either_side"] != len(
                        ref["scenario_shares_not_placed_on_either_side"]):
                errs.append(f"{h}, {kind}: with no unresolved item the placement is not "
                            "the one of D181")
    return errs


OWN = ("withdraw", "apply", "verify", "reveal", "chain-add", "chain-check")
SCRATCH_ONLY = ("import", "lock", "open", "issue", "audit", "fill", "settle", "check", "close",
                "seal", "next", "count", "revert", "receipt")


def main(argv: list[str] | None = None) -> int:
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
            s.add_argument("--policy", choices=_H().FILL_POLICIES)
            s.add_argument("--leave-open", type=int)
        if name == "settle":
            s.add_argument("--leave-across-open", action="store_true")
        if name == "count":
            s.add_argument("--policy", choices=_load("fp_execution").POLICIES)
        if name == "apply":
            s.add_argument("--filled", type=Path, required=True)
        if name in ("apply", "withdraw", "revert"):
            s.add_argument("--dry-run", action="store_true")
        if name == "withdraw":
            s.add_argument("--reason", choices=REASONS, required=True)
        if name == "revert":
            s.add_argument("--reason", choices=_H().REASONS, required=True)
        if name.startswith("chain-"):
            s.add_argument("--ledger", type=Path)
        if name == "chain-add":
            s.add_argument("--step", choices=LEDGER_STEPS, required=True)
        if name == "chain-check":
            s.add_argument("--head")
    a = ap.parse_args(argv)
    if a.cmd == "scratch":
        print(_dump(_H().scratch(a.out)), end="")
        print("fp adjudication absence scratch: ok")
        return 0
    if a.cmd and a.root is not None:
        kw = {k: v for k, v in vars(a).items() if k not in ("cmd", "root", "check")}
        out = do(a.root, a.cmd, **kw)
        print(_dump(out), end="")
        print(f"fp adjudication absence {a.cmd}: "
              + (out.get("stage") or ("ok" if out["ok"] else "refused")))
        return out["exit_code"] if a.cmd == "next" else 0 if out["ok"] else 1
    if a.cmd == "verify" and not (a.a or a.b or a.adjudicator):
        errs = verify_offline()
        print("\n".join(errs) if errs else "fp adjudication absence verify: ok")
        return 1 if errs else 0
    if a.cmd in OWN:
        D, E, R, C = (_load("fp_adjudication_design"), _load("fp_execution"),
                      _load("fp_review"), _load("check_v22_fp_verdicts"))
        v, g, rc = C.VERDICTS, R.GUESS_DIR, R.RECON_DIR
        today = dt.date.today().isoformat()
        if a.cmd.startswith("chain-"):
            if a.ledger is None:
                raise SystemExit("--ledger <file outside the review's directories> is needed")
            out = ledger_add(a.ledger, a.step, today, v, g, rc) if a.cmd == "chain-add" \
                else ledger_check(a.ledger, v, g, rc, a.head)
        else:
            if not (a.a and a.b and a.adjudicator):
                raise SystemExit("--a, --b and --adjudicator are needed")
            D._ids_ok(a.a, a.b, a.adjudicator)
            dp = REPO / E.OWNER_DECISION
            named = json.loads(dp.read_text()).get("adjudicator_id") if dp.is_file() else ""
            ids = (rc, a.a, a.b, a.adjudicator)
            if a.cmd == "verify":
                errs = verify(*ids, D.ADJ_LABEL)
                out = {"errors": errs, "ok": not errs}
            elif a.cmd == "reveal":
                out = reveal(*ids, D.ADJ_LABEL)
            elif a.cmd == "apply":
                out = apply(v, g, *ids, a.filled, today, a.dry_run, named or "", D.ADJ_LABEL)
            else:
                out = withdraw(v, g, *ids, a.reason, today, a.dry_run, named or "",
                               D.ADJ_LABEL)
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
    print(f"fp adjudication absence: {'ok' if rec['ok'] and not bad else 'NOT OK'}")
    return 0 if rec["ok"] and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
