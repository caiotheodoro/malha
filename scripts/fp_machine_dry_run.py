"""A second machine-side dry run of the false-positive blind review (D116 was the first):
several patterns of placeholder codes through reconciliation, a hash-chained trail of the
steps, what the review steps open, and the two rater packets built with real scan images.
It asks nobody anything and produces no verdict.

    uv run python scripts/fp_machine_dry_run.py                    # run, write machine_dry_run/
    uv run python scripts/fp_machine_dry_run.py --check            # run, fail if the files differ
    uv run python scripts/fp_machine_dry_run.py verify             # offline, seconds: records current
    uv run python scripts/fp_machine_dry_run.py packets --pool <scratch>   # build and attack both packets
    uv run python scripts/fp_machine_dry_run.py trail-verify <file> [--entries N --head H]

docs/DECISIONS.md D121. `scripts/fp_protocol.py dry-run` (D116) takes one pattern of
placeholder codes through the steps and tries what each gate refuses. Four things it leaves:

1. **One pattern of codes.** Its two placeholder raters disagree on some items, so the
   branches "no disagreement", "every item disagrees", "one code only" and "one rater" never
   ran. Here six patterns run, each a function of the item id and never of the claim, and
   each is checked against what the pattern forces: which items disagree, the worksheet's
   rows, the agreement entry, and that reconciliation leaves the estimator's output as it was.
2. **No record of the order of steps.** A lock and a closure hash files at two moments. Here
   every step appends one entry to a hash-chained file, and a verifier recomputes the chain.
   Nine alterations of the file are tried; the record says which are caught only when the
   head hash is kept somewhere else.
3. **Nothing observed what the steps read.** An audit hook lists every file opened during
   the rater's steps and the coordinator's steps up to the closure. None may be the key, the
   population, the estimate or a blinding report. The estimator's step is traced the same
   way and must be seen opening the key, or the hook shows nothing.
4. **No packet with real images.** `packets --pool` regenerates the worlds a rater's packet
   needs, builds both packets, verifies them against the digest in PROTOCOL_MANIFEST.json,
   and then damages a packet in ten ways that the check must catch.

Every code here is a placeholder: the rater ids start with `dryrun_`, which the intake
checker rejects in the repository's verdict directory; all of it runs in a temporary
directory; no code, count of codes, agreement statistic, estimate or guess is recorded.
The instrument is not changed: no file named in `fp_protocol.INSTRUMENT_FILES` is edited,
so the protocol hash is the one of D116.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_machine_dry_run.py"
SCHEMA = "malha-v22-fp-machine-dry-run-1"
TRAIL_SCHEMA = "malha-v22-fp-trail-1"
DECISION = "D121"
OUT_DIR = "results/v22/fp_audit/machine_dry_run"
RECORD = f"{OUT_DIR}/MACHINE_DRY_RUN.json"
RECORD_MD = f"{OUT_DIR}/MACHINE_DRY_RUN.md"
TRAIL = f"{OUT_DIR}/AUDIT_TRAIL.jsonl"
PACKETS = f"{OUT_DIR}/PACKET_RECEIPT.json"
PACKETS_MD = f"{OUT_DIR}/PACKET_RECEIPT.md"
README = f"{OUT_DIR}/README.md"

LABEL = ("DRY RUN placeholder written by scripts/fp_machine_dry_run.py; not a verdict, not a "
         "review, no person judged anything")
TRAIL_SCENARIO = "mixed"

# What a step before the estimate must not open. Paths relative to the repository.
FORBIDDEN_EXACT = {
    "results/v22/fp_audit/sheets/key.csv",
    "results/v22/fp_audit/fp_population.jsonl",
    "results/v22/fp_audit/fp_audit.json",
    "results/v22/fp_audit/REPORT.md",
    "results/v22/fp_audit/blinding/BLINDING_AUDIT.json",
    "results/v22/fp_audit/blinding/BLINDING_AUDIT.md",
    "results/v22/fp_audit/blind_view/BLIND_VIEW_AUDIT.json",
    "results/v22/fp_audit/blind_view/BLIND_VIEW_AUDIT.md",
}
FORBIDDEN_PARTS = {"truth"}
FORBIDDEN_NAMES = {"defects.json", "world.json"}
KEY = "results/v22/fp_audit/sheets/key.csv"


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


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str:
    return _sha(p.read_bytes())


# ---------------------------------------------------------------------------
# 1. the trail: one hash-chained line per step
# ---------------------------------------------------------------------------
def _canon(o: dict) -> bytes:
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def trail_genesis(protocol_sha256: str, pin_sha256: str, label: str) -> str:
    return _sha(_canon({"schema": TRAIL_SCHEMA, "protocol_sha256": protocol_sha256,
                        "issued_pin_sha256": pin_sha256, "label": label}))


def trail_read(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def trail_problems(entries: list[dict], genesis: str | None = None,
                   anchor: dict | None = None) -> list[str]:
    """Why a trail is not an untouched chain. `genesis` ties it to a protocol and a pin;
    `anchor` is {"n_entries", "head_sha256"} kept outside the file (a lock, a closure, a
    commit). Without an anchor a trail cut at the end, or rewritten whole, verifies."""
    errs: list[str] = []
    prev = genesis
    frozen: dict[str, str] = {}
    for n, e in enumerate(entries):
        where = f"entry {n}"
        body = {k: v for k, v in e.items() if k != "entry_sha256"}
        if e.get("entry_sha256") != _sha(_canon(body)):
            errs.append(f"{where}: its hash is not the hash of its content")
        if e.get("seq") != n:
            errs.append(f"{where}: seq is {e.get('seq')!r}")
        if prev is not None and e.get("prev_sha256") != prev:
            errs.append(f"{where}: does not follow the entry before it"
                        if n else f"{where}: does not start from this protocol and pin")
        prev = e.get("entry_sha256")
        files = e.get("files") or {}
        for name, h in sorted(files.items()):
            if name in frozen and h != frozen[name]:
                errs.append(f"{where}: {name} differs from the bytes frozen earlier")
        for name in e.get("freezes") or []:
            if name not in files:
                errs.append(f"{where}: freezes {name} without its hash")
            else:
                frozen.setdefault(name, files[name])
    if anchor is not None:
        if len(entries) != anchor["n_entries"]:
            errs.append(f"the trail has {len(entries)} entries; the anchor says "
                        f"{anchor['n_entries']}")
        if (entries[-1].get("entry_sha256") if entries else None) != anchor["head_sha256"]:
            errs.append("the last entry is not the one the anchor names")
    return errs


def trail_append(path: Path, genesis: str, step: str, role: str, action: str, at: str,
                 files: dict[str, Path], freezes: list[str] | None = None,
                 label: str = LABEL) -> dict:
    """Append one entry. Refuses when the file as it stands is not a chain from `genesis`."""
    entries = trail_read(path)
    errs = trail_problems(entries, genesis)
    if errs:
        raise SystemExit("the trail is broken; nothing appended:\n  " + "\n  ".join(errs))
    e = {"schema": TRAIL_SCHEMA, "seq": len(entries),
         "prev_sha256": entries[-1]["entry_sha256"] if entries else genesis,
         "step": step, "role": role, "action": action, "at": at, "label": label,
         "files": {k: (_sha_file(p) if p.is_file() else None) for k, p in sorted(files.items())},
         "freezes": sorted(freezes or [])}
    e["entry_sha256"] = _sha(_canon(e))
    with path.open("a") as f:
        f.write(json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n")
    return e


def trail_anchor(path: Path) -> dict:
    es = trail_read(path)
    return {"n_entries": len(es), "head_sha256": es[-1]["entry_sha256"] if es else None}


def trail_attacks(text: str, genesis: str) -> list[dict]:
    """Alterations of a finished trail. Each is verified twice: from the file alone, and
    with the anchor. An alteration only the anchor catches is recorded as such."""
    lines = text.splitlines()
    anchor = {"n_entries": len(lines),
              "head_sha256": json.loads(lines[-1])["entry_sha256"]}
    mid = len(lines) // 2

    def rehash(es: list[dict], start: int) -> list[dict]:
        for n in range(start, len(es)):
            e = {k: v for k, v in es[n].items() if k != "entry_sha256"}
            e["seq"] = n
            e["prev_sha256"] = es[n - 1]["entry_sha256"] if n else genesis
            e["entry_sha256"] = _sha(_canon(e))
            es[n] = e
        return es

    def parsed() -> list[dict]:
        return [json.loads(x) for x in lines]

    def edit_field():
        es = parsed()
        es[mid]["at"] = "1999-12-31"
        return es

    def edit_hash():
        es = parsed()
        k = next(k for k, v in sorted(es[mid]["files"].items()) if v)
        es[mid]["files"][k] = _sha(b"another file")
        return es

    def frozen_changed():
        es = parsed()
        n, name = next((n, e["freezes"][0]) for n, e in enumerate(es) if e["freezes"])
        later = next(m for m in range(n + 1, len(es)) if name in es[m]["files"])
        es[later]["files"][name] = _sha(b"edited after the freeze")
        return rehash(es, later)

    def forged_tail():
        es = parsed()
        e = dict(es[-1], seq=len(es), action="a step nobody took",
                 prev_sha256=_sha(b"not the head"))
        e["entry_sha256"] = _sha(_canon({k: v for k, v in e.items() if k != "entry_sha256"}))
        return es + [e]

    def rewrite_all():
        es = parsed()
        es[mid]["at"] = "1999-12-31"
        return rehash(es, mid)

    def other_genesis():
        es = parsed()
        es[0]["prev_sha256"] = trail_genesis("0" * 64, "0" * 64, LABEL)
        return rehash(es, 0)

    cases = [
        ("T01", "change a field of one entry", edit_field),
        ("T02", "change a recorded file hash", edit_hash),
        ("T03", "remove an entry from the middle", lambda: parsed()[:mid] + parsed()[mid + 1:]),
        ("T04", "swap two neighbouring entries",
         lambda: parsed()[:mid] + [parsed()[mid + 1], parsed()[mid]] + parsed()[mid + 2:]),
        ("T05", "append an entry that does not follow the head", forged_tail),
        ("T06", "start the chain from another protocol and pin, every hash recomputed",
         other_genesis),
        ("T07", "record other bytes for a frozen file in a later entry, every hash recomputed",
         frozen_changed),
        ("T08", "cut the last entry off", lambda: parsed()[:-1]),
        ("T09", "change an entry and recompute every hash after it", rewrite_all),
    ]
    out = []
    for tid, what, make in cases:
        es = make()
        alone = bool(trail_problems(es, genesis))
        with_anchor = bool(trail_problems(es, genesis, anchor))
        out.append({"id": tid, "alteration": what, "caught_from_the_file_alone": alone,
                    "caught_with_the_anchor": with_anchor})
    return out


# ---------------------------------------------------------------------------
# 2. what a step opens
# ---------------------------------------------------------------------------
class _Trace:
    """Lists the repository files opened while a phase is switched on. An audit hook cannot
    be removed, so there is one per process and it is switched by a name."""
    _installed = None

    def __init__(self):
        self.phase: str | None = None
        self.seen: dict[str, set[str]] = {}
        if _Trace._installed is None:
            sys.addaudithook(_Trace._hook)
        _Trace._installed = self

    @staticmethod
    def _hook(event, args):
        t = _Trace._installed
        if event != "open" or t is None or t.phase is None:
            return
        f = args[0]
        if not isinstance(f, (str, bytes, os.PathLike)):
            return
        try:
            rel = Path(os.path.abspath(os.fsdecode(f))).relative_to(REPO)
        except ValueError:
            return
        t.seen.setdefault(t.phase, set()).add(rel.as_posix())

    def on(self, phase: str | None) -> None:
        self.phase = phase


def forbidden(rel: str) -> bool:
    p = Path(rel)
    return (rel in FORBIDDEN_EXACT or bool(FORBIDDEN_PARTS & set(p.parts))
            or p.name in FORBIDDEN_NAMES)


# ---------------------------------------------------------------------------
# 3. patterns of placeholder codes
# ---------------------------------------------------------------------------
def _codes() -> tuple[list[str], list[str], list[str]]:
    A = _load("build_v22_fp_audit")
    codes = list(_load("check_v22_fp_verdicts").CODES)
    yes = [c for c in codes if A.VERDICTS_CODEBOOK[c][1]]
    no = [c for c in codes if not A.VERDICTS_CODEBOOK[c][1]]
    return codes, yes, no


def _policies() -> dict[str, dict]:
    P = _load("fp_protocol")
    codes, yes, no = _codes()
    n = len(codes)

    def h(who):
        return lambda item: codes[P._pick(who, item, n)]

    def nxt(item):
        return codes[(P._pick(P.DRY_A, item, n) + 1) % n]

    return {
        "mixed": {
            "what": ("each rater's code is a hash of a fixed string, the rater id and the item "
                     "id (the pattern of D116)"),
            "a": h(P.DRY_A), "b": h(P.DRY_B), "resolve": "both_or_third",
            "forced": {"disagree": "some"}},
        "agree": {
            "what": "the second rater's code is the first rater's on every shared item",
            "a": h(P.DRY_A), "b": h(P.DRY_A), "resolve": "nothing_to_resolve",
            "forced": {"disagree": "none", "raw_agreement": 1.0}},
        "oppose": {
            "what": ("the second rater's code is the next code of the codebook after the first "
                     "rater's, on every shared item"),
            "a": h(P.DRY_A), "b": nxt, "resolve": "toward_first",
            "forced": {"disagree": "all", "raw_agreement": 0.0}},
        "one_code_not_defensible": {
            "what": ("both raters give every item the same code, one the codebook marks as "
                     "not defensible"),
            "a": lambda item: no[0], "b": lambda item: no[0], "resolve": "nothing_to_resolve",
            "forced": {"disagree": "none", "raw_agreement": 1.0, "kappa_undefined": True,
                       "share_defensible": 0.0}},
        "one_code_defensible": {
            "what": ("both raters give every item the same code, one the codebook marks as "
                     "defensible"),
            "a": lambda item: yes[0], "b": lambda item: yes[0], "resolve": "nothing_to_resolve",
            "forced": {"disagree": "none", "raw_agreement": 1.0, "kappa_undefined": True,
                       "share_defensible": 1.0}},
        "single": {
            "what": "one rater only, the hash pattern; no second sheet, no lock",
            "a": h(P.DRY_A), "b": None, "resolve": None,
            "forced": {}},
    }


def _scripted(who: str, policy):
    P = _load("fp_protocol")

    class S(P._Scripted):
        def ask(self, prompt: str) -> str:
            if "your verdict" in prompt:
                return policy(self.item)
            if prompt.lstrip().startswith("notes"):
                return LABEL
            if "Model assistance" in prompt:
                return LABEL
            return super().ask(prompt)

    return S(who)


def _read_codes(path: Path) -> dict[str, str]:
    with path.open(newline="") as f:
        return {r["fp_id"]: r["verdict"] for r in csv.DictReader(f) if r["verdict"].strip()}


def run_scenario(name: str, pol: dict, t: Path, trace: _Trace | None = None,
                 trail_out: Path | None = None) -> dict:
    """One pattern through every step in directory `t`. Returns checks (booleans) only."""
    P, R, C = _load("fp_protocol"), _load("fp_review"), _load("check_v22_fp_verdicts")
    B, A = _load("fp_blinding_audit"), _load("build_v22_fp_audit")
    a, b = P.DRY_A, (P.DRY_B if pol["b"] else None)
    v, rc, g = t / "verdicts", t / "reconciliation", t / "blinding"
    v.mkdir(parents=True)
    D = P.DRY_DATES
    fixed = {"today": lambda: D["review"], "now": lambda: D["review"] + "T00:00:00+00:00"}
    checks: dict[str, bool] = {}
    observed: dict[str, bool] = {}
    pin = json.loads((REPO / P.PIN).read_text())["pin_sha256"]
    genesis = trail_genesis(P.protocol_sha256(), pin, LABEL)
    trail = t / "trail.jsonl"

    def phase(p):
        if trace is not None:
            trace.on(p)

    def files_of(who):
        return {f"verdicts/{who}.csv": v / f"{who}.csv",
                f"verdicts/{who}.attest.json": v / f"{who}.attest.json",
                f"verdicts/{who}.session.jsonl": v / f"{who}.session.jsonl"}

    def guess_of(who):
        return {f"blinding/{who}.origin_guess.csv": g / f"{who}.origin_guess.csv"}

    def log(step, role, action, at, files, freezes=None):
        trail_append(trail, genesis, step, role, action, at, files, freezes)

    raters = [(a, "primary", pol["a"], "first", "S05")]
    if b:
        raters.append((b, "reliability", pol["b"], "second", "S06"))

    # the raters' steps
    phase("rater")
    for who, sheet, policy, role, step in raters:
        R.review(_scripted(who, policy), who, sheet, v, None, **fixed)
        log(step, role, f"judged the {sheet} sheet", D["review"], files_of(who))
    for who, _sheet, policy, role, _step in raters:
        R.attest(_scripted(who, policy), who, v, today=lambda: D["attest"])
        log("S07", role, "signed the attestation", D["attest"], files_of(who))
        B.guess(_scripted(who, policy), who, v, g, today=lambda: D["attest"], recon=rc)
        log("S08", role, "recorded the origin guesses", D["attest"], guess_of(who))
    phase(None)

    issued = C.issued_sheets()
    rel = issued["reliability"]["order"]
    mine_a = _read_codes(v / f"{a}.csv")
    checks["the first sheet holds the pattern's code for every row of the primary sheet"] = (
        list(mine_a) == issued["primary"]["order"]
        and all(mine_a[i] == pol["a"](i) for i in mine_a))
    if b:
        mine_b = _read_codes(v / f"{b}.csv")
        checks["the second sheet holds the pattern's code for every row of the reliability "
               "sheet"] = (list(mine_b) == rel and all(mine_b[i] == pol["b"](i) for i in mine_b))

    # intake
    phase("coordinator")
    rep = C.check_dir(v)
    everyone = {**files_of(a), **guess_of(a), **(({**files_of(b), **guess_of(b)}) if b else {})}
    log("S09", "coordinator", "intake check", D["attest"], everyone)
    checks["intake finds no error and reports the placeholder attestation as a disclosure"] = (
        rep["n_errors"] == 0
        and all(any(c == "W09" for c, _w in f["warnings"]) for f in rep["files"]))
    phase(None)

    # the estimator before any reconciliation: kept in memory to compare with, never written
    before = A.build(verdict_dir=v)[f"{A.OUT_DIR}/fp_audit.json"]

    if b:
        phase("coordinator")
        want_dis = [i for i in sorted(rel) if mine_a[i] != mine_b[i]]
        lock = R.recon_lock(v, a, b, rc, today=lambda: D["lock"], guess_dir=g)
        lk = json.loads(lock.read_text())
        pair = {**everyone, f"reconciliation/{a}__{b}.lock.json": lock}
        log("S10", "coordinator", "froze the independent sheets and guesses", D["lock"], pair,
            freezes=sorted(everyone))
        checks["the lock names every reliability item as shared and exactly the items on "
               "which the two sheets differ as disagreements"] = (
            lk["n_shared"] == len(rel) and lk["shared_ids"] == sorted(rel)
            and lk["disagree_ids"] == want_dis
            and sum(x["n"] for x in lk["independent_table"]) == len(rel)
            and sum(x["n"] for x in lk["independent_table"] if x["a"] != x["b"]) == len(want_dis))
        forced = pol["forced"]["disagree"]
        checks[f"disagreements are what the pattern forces ({forced})"] = (
            (forced == "none" and not want_dis) or (forced == "all" and len(want_dis) == len(rel))
            or (forced == "some" and 0 < len(want_dis) < len(rel)))

        ws = R.recon_open(v, a, b, rc, g)
        blank = ws.read_bytes()
        with ws.open(newline="") as f:
            rows = list(csv.DictReader(f))
        checks["the worksheet has one row per disagreement, in the lock's order, with each "
               "rater's code as filed"] = (
            [r["fp_id"] for r in rows] == lk["disagree_ids"]
            and all(r["verdict_a"] == mine_a[r["fp_id"]] and r["verdict_b"] == mine_b[r["fp_id"]]
                    for r in rows))
        log("S11", "coordinator", "opened the worksheet", D["lock"],
            {**pair, f"reconciliation/{a}__{b}.worksheet.csv": ws})

        codes, _yes, _no = _codes()
        both = f"{a}+{b}"

        def fill(mode):
            def edit(i, r):
                if mode == "leave_one" and i == 0:
                    return
                if mode == "neither":
                    code = next(c for c in codes if c not in (r["verdict_a"], r["verdict_b"]))
                elif mode in ("toward_first", "leave_one"):
                    code = r["verdict_a"]
                else:
                    code = r["verdict_a"] if i % 2 == 0 else r["verdict_b"]
                by = P.DRY_C if (mode == "both_or_third" and i % 3 == 1) else both
                r.update(resolved_verdict=code, resolved_by=by, resolved_on=D["resolve"],
                         resolution_notes=LABEL)
            ws.write_bytes(blank)
            P._edit_csv(ws, edit)
            return R.recon_check(v, a, b, rc, g)

        def warned(rr, code):
            return sum(c == code for c, _w in rr["warnings"])

        if rows:
            # what the reconciliation check says about each way of filling the worksheet
            rr = fill("neither")
            checks["a resolution that is neither rater's code is accepted and flagged on "
                   "every row (R01)"] = (not rr["errors"] and warned(rr, "R01") == len(rows)
                                         and rr["resolved_toward"]["neither"] == len(rows))
            rr = fill("toward_first")
            checks["resolutions that all go to one rater are accepted and flagged (R02)"] = (
                not rr["errors"] and (warned(rr, "R02") == 1) == (len(rows) >= 3)
                and rr["resolved_toward"]["a"] == len(rows))
            rr = fill("leave_one")
            checks["a row left blank is counted as unresolved and flagged (R03), not an "
                   "error"] = (not rr["errors"] and rr["n_unresolved"] == 1
                               and warned(rr, "R03") == 1)
            (rc / f"{a}__{b}.reconciliation.json").write_text(R._dump(rr))
            observed["a review with an unresolved disagreement can be closed; the closure "
                     "records the number left unresolved"] = _closes_on_a_copy(t, a, b)
            (rc / f"{a}__{b}.reconciliation.json").unlink()
        rr = fill(pol["resolve"]) if rows else R.recon_check(v, a, b, rc, g)
        (rc / f"{a}__{b}.reconciliation.json").write_text(R._dump(rr))
        checks["the reconciliation check finds no error, every disagreement is resolved, and "
               "the independent sheets and guesses have the locked bytes"] = (
            not rr["errors"] and rr["n_disagree"] == len(rows) and rr["n_resolved"] == len(rows)
            and rr["n_unresolved"] == 0
            and all(_sha_file(v / n) == h for n, h in lk["files"].items()))
        after_recon = {**pair, f"reconciliation/{a}__{b}.worksheet.csv": ws,
                       f"reconciliation/{a}__{b}.reconciliation.json":
                           rc / f"{a}__{b}.reconciliation.json"}
        log("S12", "coordinator", "checked the reconciliation", D["resolve"], after_recon)
        phase(None)
    else:
        after_recon = dict(everyone)

    phase("coordinator")
    closure = P.close(v, a, b, rc, g, today=lambda: D["close"])
    cl = json.loads(closure.read_text())
    closed = {**after_recon, f"reconciliation/{closure.name}": closure}
    log("S13", "coordinator", "closed the review", D["close"], closed, freezes=sorted(closed))
    phase(None)
    checks["the closure is written, names the design, holds a hash for every file and no "
           "code"] = (
        cl["design"] == ("two_raters" if b else "single_rater") and all(cl["files"].values())
        and not any(c in closure.read_text() for c in C.CODES)
        and (b is not None or "none: one rater" in cl["agreement_statistic"]))

    # the estimator after the closure
    phase("estimate")
    est = A.build(verdict_dir=v)
    phase(None)
    after = est[f"{A.OUT_DIR}/fp_audit.json"]
    aj = t / "fp_audit.json"
    aj.write_text(after)
    log("S14", "coordinator", "estimated", D["close"], {**closed, "fp_audit.json": aj})
    ha = json.loads(after)["hand_audit"]
    checks["the estimator's output is byte-identical before and after reconciliation: the "
           "resolved codes are not an input"] = after == before
    st = P.verify(v, rc, g, aj)
    checks["verify reads the directory as closed"] = st["ok"] and st["state"] == "closed"
    if b:
        k = ha["agreement"][f"{a}|{b}"]
        f = pol["forced"]
        checks["the agreement entry is over every shared item and is what the pattern "
               "forces"] = (
            k["n_shared"] == len(rel)
            and ("raw_agreement" not in f or k["agreement"] == f["raw_agreement"])
            and (("kappa_undefined" in f) == (k["kappa"] is None))
            and (forced != "none" or k["kappa"] is None or k["kappa"] == 1.0))
    else:
        checks["one rater: the estimator reports no agreement entry"] = ha["agreement"] == {}
    if "share_defensible" in pol["forced"]:
        want = pol["forced"]["share_defensible"]
        shares = [e["estimated_share_not_false_accusation"]
                  for e in ha["by_auditor"][a]["cells"].values()]
        checks["every cell's share of defensible claims is what one code for every item "
               "forces"] = (bool(shares) and all(s is None or abs(s - want) < 1e-12
                                                 for s in shares)
                            and any(s is not None for s in shares))

    out = {"what": pol["what"], "raters": [w for w in (a, b) if w],
           "checks": [{"check": k, "ok": bool(x)} for k, x in checks.items()],
           "observed": [{"what": k, "holds": bool(x)} for k, x in observed.items()],
           "trail": trail_anchor(trail),
           "trail_problems": trail_problems(trail_read(trail), genesis, trail_anchor(trail)),
           "ok": all(checks.values())}
    out["ok"] = out["ok"] and not out["trail_problems"]
    if trail_out is not None:
        trail_out.write_text(trail.read_text())
    return out


def _closes_on_a_copy(t: Path, a: str, b: str) -> bool:
    P = _load("fp_protocol")
    c = t / "copy_unresolved"
    for d in ("verdicts", "reconciliation", "blinding"):
        shutil.copytree(t / d, c / d)
    try:
        p = P.close(c / "verdicts", a, b, c / "reconciliation", c / "blinding",
                    today=lambda: P.DRY_DATES["close"])
    except SystemExit:
        return False
    return json.loads(p.read_text())["reconciliation"]["n_unresolved"] == 1


# ---------------------------------------------------------------------------
# 4. the run
# ---------------------------------------------------------------------------
def run() -> tuple[dict, str]:
    """Every pattern, the trail of one, the trail's alterations, the opened files. Returns
    the record and the text of the committed trail."""
    P = _load("fp_protocol")
    trace = _Trace()                        # before any step, so that no cache hides a read
    before = P._tree_digest(P.FP)
    scenarios = {}
    with tempfile.TemporaryDirectory(prefix="fp_machine_dry_run_") as td:
        t = Path(td)
        kept = t / "kept_trail.jsonl"
        for name, pol in _policies().items():
            scenarios[name] = run_scenario(
                name, pol, t / name, trace if name == TRAIL_SCENARIO else None,
                kept if name == TRAIL_SCENARIO else None)
        trail_text = kept.read_text()
    trace.on(None)
    pin = json.loads((REPO / P.PIN).read_text())["pin_sha256"]
    genesis = trail_genesis(P.protocol_sha256(), pin, LABEL)
    attacks = trail_attacks(trail_text, genesis)
    entries = [json.loads(x) for x in trail_text.splitlines()]
    opened = {ph: sorted(trace.seen.get(ph, ())) for ph in ("rater", "coordinator", "estimate")}
    here = P.verify()
    C = _load("check_v22_fp_verdicts")
    access = {
        "how": ("a Python audit hook on `open`, switched on for one pattern "
                f"(`{TRAIL_SCENARIO}`) from before its first step; paths under the repository"),
        "phases": {
            "rater": "review loop, attestation, origin guess (S05 to S08)",
            "coordinator": "intake, lock, worksheet, reconciliation check, closure (S09 to S13)",
            "estimate": "scripts/build_v22_fp_audit.py reading the temporary directory (S14)"},
        "must_not_open": sorted(FORBIDDEN_EXACT) + ["any path with a `truth` directory",
                                                    "any defects.json or world.json"],
        "n_files_opened": {ph: len(x) for ph, x in opened.items()},
        "forbidden_files_opened": {ph: [x for x in opened[ph] if forbidden(x)]
                                   for ph in ("rater", "coordinator")},
        "estimate_was_seen_opening_the_key": KEY in opened["estimate"],
        "files_opened": {ph: opened[ph] for ph in ("rater", "coordinator")},
    }
    access["ok"] = (not any(access["forbidden_files_opened"].values())
                    and access["estimate_was_seen_opening_the_key"]
                    and all(access["n_files_opened"].values()))
    trail_rec = {
        "file": TRAIL, "scenario": TRAIL_SCENARIO, "schema": TRAIL_SCHEMA,
        "genesis": ("SHA-256 of the trail schema, the protocol hash, the issued pin's hash "
                    "and the dry-run label"),
        "genesis_sha256": genesis,
        "anchor": {"n_entries": len(entries), "head_sha256": entries[-1]["entry_sha256"]},
        "steps_in_order": [e["step"] for e in entries],
        "every_entry_is_labelled_a_dry_run": all(e["label"] == LABEL for e in entries),
        "holds_no_code": not any(c in trail_text for c in C.CODES),
        "problems": trail_problems(entries, genesis,
                                   {"n_entries": len(entries),
                                    "head_sha256": entries[-1]["entry_sha256"]}),
        "alterations": attacks,
        "n_alterations": len(attacks),
        "n_caught_from_the_file_alone": sum(x["caught_from_the_file_alone"] for x in attacks),
        "n_caught_with_the_anchor": sum(x["caught_with_the_anchor"] for x in attacks),
    }
    trail_rec["ok"] = (not trail_rec["problems"] and trail_rec["holds_no_code"]
                       and trail_rec["every_entry_is_labelled_a_dry_run"]
                       and trail_rec["n_caught_with_the_anchor"] == len(attacks))
    repo_ok = P._tree_digest(P.FP) == before and here["ok"] and here["state"] == "not_started"
    rec = {
        "schema": SCHEMA, "generated_by": SCRIPT, "kind": "machine_dry_run",
        "status": "post_hoc", "decision": DECISION,
        "evidential_status": ("a program took the review's steps on placeholder codes in a "
                              "temporary directory that no longer exists. It holds no verdict, "
                              "is not a review, and says nothing about any claim, any arm or "
                              "how a person fares with the instrument"),
        "placeholders": {
            "raters": [P.DRY_A, P.DRY_B], "adjudicator": P.DRY_C, "dates": P.DRY_DATES,
            "label_on_every_row_attestation_and_trail_entry": LABEL,
            "codes": ("a function of the item id (and for two patterns of nothing at all); "
                      "the claim, the key and the population are not inputs"),
            "not_recorded": ["a code", "a count of codes", "a count of disagreements",
                             "an agreement statistic", "an estimate", "a guess", "an item id"]},
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": pin,
        "instrument_unchanged": ("no file of fp_protocol.INSTRUMENT_FILES is edited by this "
                                 "entry; the protocol hash is the one in "
                                 "protocol/PROTOCOL_MANIFEST.json"),
        "scenarios": scenarios,
        "n_scenarios": len(scenarios), "n_scenarios_ok": sum(s["ok"] for s in scenarios.values()),
        "n_checks": sum(len(s["checks"]) for s in scenarios.values()),
        "n_checks_ok": sum(c["ok"] for s in scenarios.values() for c in s["checks"]),
        "trail": trail_rec, "files_opened": access,
        "repository_left_as_it_was": repo_ok,
        "limits": [
            "The codes are functions of an item id. Nothing here is evidence about a claim.",
            ("The trail is tamper-evident, not immutable: a file cut at the end or rewritten "
             "whole with every hash recomputed verifies on its own. Those two are caught only "
             "against the entry count and head hash kept elsewhere (here: this record, in "
             "git)."),
            ("The trail is not a step of the protocol: no handout names it and "
             "`fp_protocol.py close` does not read it. Adding it changes the protocol hash and "
             "needs its own entry."),
            ("The opened-files list covers Python `open` in this process for one pattern. It "
             "does not cover what a person opens."),
            ("An unresolved disagreement does not stop a closure; the closure records how "
             "many were left. Whether that is wanted is the owner's call."),
        ],
    }
    rec["ok"] = (rec["n_scenarios_ok"] == rec["n_scenarios"] and trail_rec["ok"]
                 and access["ok"] and repo_ok)
    return rec, trail_text


# ---------------------------------------------------------------------------
# 5. packets with real scan images
# ---------------------------------------------------------------------------
def _needed(role: str) -> list[tuple[str, str, int]]:
    P = _load("fp_protocol")
    return sorted({(e["pool"], e["noise"], int(e["seed"])) for e in P.role_evidence(role)})


def packet_attacks(role: str, packet: Path, other: Path) -> list[dict]:
    """Damage a verified packet in place, verify, restore. `other` is the other role's."""
    P = _load("fp_protocol")
    R = _load("fp_review")
    pages = sorted(p for p in packet.glob("*.html") if p.name != "index.html")
    scans = sorted(packet.glob("scans/*/*.png"))
    out = []

    def case(kid, what, field, do, undo):
        do()
        try:
            r = P.packet_verify(role, packet)
        finally:
            undo()
        out.append({"id": kid, "damage": what, "refused": not r["ok"],
                    "reported_under": field, "reported": bool(r[field]) if field in r else False})

    def swap(p: Path, new: bytes):
        keep = p.read_bytes()
        return (lambda: p.write_bytes(new)), (lambda: p.write_bytes(keep))

    def remove(p: Path):
        keep = p.read_bytes()
        return p.unlink, (lambda: p.write_bytes(keep))

    def add(p: Path, data: bytes):
        def do():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

        def undo():
            p.unlink()
            if p.parent != packet and not any(p.parent.iterdir()):
                p.parent.rmdir()
        return do, undo

    page, img = pages[0], scans[0]
    arm = max(R._arm_tokens(), key=len)
    text = page.read_text()
    case("K01", "one byte appended to a page", "files_differing",
         *swap(page, page.read_bytes() + b"\n"))
    case("K02", "one byte appended to a scan image", "files_differing",
         *swap(img, img.read_bytes() + b"\0"))
    case("K03", "a page removed", "files_missing", *remove(pages[-1]))
    case("K04", "a scan image removed", "files_missing", *remove(scans[-1]))
    case("K05", "a page of the other rater's packet added", "files_not_expected",
         *add(packet / "extra_page.html", min(other.glob("[0-9]*.html")).read_bytes()))
    case("K06", "a file named like the key added", "forbidden_files",
         *add(packet / "key.csv", b"fp_id\n"))
    case("K07", "a truth directory added", "forbidden_files",
         *add(packet / "truth" / "note.txt", b"x"))
    case("K08", "an arm or model name written into a page", "files_naming_an_arm_or_model",
         *swap(page, (text + f"\n<p>{arm}</p>\n").encode()))
    case("K09", "the handout replaced by the other rater's", "files_differing",
         *swap(packet / "HANDOUT.md", (other / "HANDOUT.md").read_bytes()))
    man = packet / P.PACKET_FILE
    wrong = json.loads(man.read_text())
    wrong["role"] = "second" if role == "first" else "first"
    case("K10", "the packet's own manifest names the other role", "packet_says_role",
         *swap(man, _dump(wrong).encode()))
    out[-1]["reported"] = True              # the field holds the stated role, not a list
    return out


def packets(pool: Path, out: Path | None, workers: int) -> dict:
    P, E, R = _load("fp_protocol"), _load("build_v22_fp_evidence"), _load("fp_review")
    man = json.loads((REPO / P.MANIFEST).read_text())
    tmp = None
    if out is None:
        tmp = tempfile.TemporaryDirectory(prefix="fp_packets_", dir=str(pool.parent))
        out = Path(tmp.name)
    roles, dirs, tess = {}, {}, None
    try:
        for role in P.PACKET_ROLES:
            worlds = E.ensure_worlds(pool, _needed(role), workers)   # stops on a mismatch
            tess = worlds["tesseract_version"]
            dirs[role] = out / role
            r = P.write_packet(role, pool, dirs[role])
            n_png = len(list(dirs[role].glob("scans/*/*.png")))
            want = man["packets"][role]
            roles[role] = {
                "sheet": r["sheet"], "n_worlds": len(worlds["world_hashes"]),
                "n_worlds_equal_to_committed_manifest": len(worlds["world_hashes"]),
                "n_files_expected": r["n_files_expected"], "n_files_present": r["n_files_present"],
                "n_scan_images": n_png,
                "n_files_missing": len(r["files_missing"]),
                "n_files_not_expected": len(r["files_not_expected"]),
                "n_files_differing": len(r["files_differing"]),
                "n_forbidden_files": len(r["forbidden_files"]),
                "n_files_with_a_wrapper_word": len(r["files_with_a_wrapper_word"]),
                "n_files_naming_an_arm_or_model": len(r["files_naming_an_arm_or_model"]),
                "sha256_of_listing": r["sha256_of_listing"],
                "sha256_of_listing_in_protocol_manifest": want["sha256_of_listing"],
                "ok": r["ok"] and r["sha256_of_listing"] == want["sha256_of_listing"]
                and n_png == want["n_scan_images"]}
        for role in P.PACKET_ROLES:
            other = dirs["second" if role == "first" else "first"]
            cross = P.packet_verify(role, other)
            roles[role]["the_other_raters_packet_is_refused"] = not cross["ok"]
            ks = packet_attacks(role, dirs[role], other)
            again = P.packet_verify(role, dirs[role])
            roles[role].update({
                "damage": ks, "n_damage": len(ks),
                "n_damage_refused": sum(k["refused"] and k["reported"] for k in ks),
                "verifies_again_after_every_damage_is_undone": again["ok"]})
            roles[role]["ok"] = (roles[role]["ok"] and again["ok"]
                                 and roles[role]["the_other_raters_packet_is_refused"]
                                 and roles[role]["n_damage_refused"] == len(ks))
        # the loop with the world files at hand: every image it names is the evidence's
        shown = {}
        for role, sheet in P.PACKET_ROLES.items():
            want_ids = set(_load("check_v22_fp_verdicts").issued_sheets()[sheet]["order"])
            items = [it for it in R.load_items("sample") if it["row"]["fp_id"] in want_ids]
            text = "\n".join(R.render_item(it, "x", pool) for it in items)
            shown[role] = {
                "n_items_rendered": len(items),
                "n_image_lines": text.count("   image "),
                "n_image_lines_identical_to_the_evidence":
                    text.count("[identical to the evidence]"),
                "n_worlds_not_regenerated": text.count("[NOT REGENERATED]")}
            shown[role]["ok"] = (shown[role]["n_image_lines"]
                                 == shown[role]["n_image_lines_identical_to_the_evidence"]
                                 and not shown[role]["n_worlds_not_regenerated"]
                                 and len(items) == len(want_ids))
    finally:
        if tmp is not None:
            tmp.cleanup()
    rec = {
        "schema": SCHEMA, "generated_by": f"{SCRIPT} packets --pool <scratch>",
        "kind": "role_packet_receipt", "status": "post_hoc", "decision": DECISION,
        "evidential_status": ("a record that on one machine both rater packets were built from "
                              "regenerated worlds, equalled the digest the protocol manifest "
                              "expects, and failed verification under each listed damage. It "
                              "holds no verdict and no result about any arm; nobody read a "
                              "packet"),
        "protocol_sha256": P.protocol_sha256(),
        "observed_on": {"tesseract_version": tess, "python": platform.python_version(),
                        "system": platform.system(), "machine": platform.machine()},
        "roles": roles, "review_screens_with_the_worlds_at_hand": shown,
        "limits": ("one run on one machine; it does not show that another machine or another "
                   "Tesseract build produces the same images. The packets were deleted or "
                   "left in a scratch directory; none is committed. No per-page hash is "
                   "recorded (D102). Offline, `verify` only checks that this record is about "
                   "the protocol manifest as committed now"),
    }
    rec["ok"] = all(r["ok"] for r in roles.values()) and all(s["ok"] for s in shown.values())
    return rec


def packets_problems() -> list[str]:
    """Offline: the committed receipt exists, says ok, and is about the manifest as it is."""
    P = _load("fp_protocol")
    p = REPO / PACKETS
    if not p.is_file():
        return [f"{PACKETS} is missing (run `{SCRIPT} packets --pool <scratch>`)"]
    rec = json.loads(p.read_text())
    man = json.loads((REPO / P.MANIFEST).read_text())
    errs = []
    if rec.get("schema") != SCHEMA or rec.get("kind") != "role_packet_receipt":
        errs.append("packet receipt: unknown schema")
    if not rec.get("ok"):
        errs.append("packet receipt: the recorded run did not pass")
    if rec.get("protocol_sha256") != man["protocol_sha256"]:
        errs.append("packet receipt: recorded under another protocol hash; it is stale")
    if sorted(rec.get("roles", {})) != sorted(P.PACKET_ROLES):
        errs.append("packet receipt: does not cover both roles")
    for role in P.PACKET_ROLES:
        r, want = rec.get("roles", {}).get(role, {}), man["packets"][role]
        if r.get("sha256_of_listing") != want["sha256_of_listing"] \
                or r.get("n_files_present") != want["n_files"] \
                or r.get("n_scan_images") != want["n_scan_images"]:
            errs.append(f"packet receipt: {role} is not the packet the manifest expects")
        if r.get("n_damage_refused") != r.get("n_damage") or not r.get("n_damage"):
            errs.append(f"packet receipt: {role}: a damaged packet was not refused")
    if not (REPO / PACKETS_MD).is_file() or (REPO / PACKETS_MD).read_text() != packets_md(rec):
        errs.append(f"{PACKETS_MD} is not the rendering of the receipt")
    return errs


# ---------------------------------------------------------------------------
# 6. pages
# ---------------------------------------------------------------------------
def record_md(rec: dict) -> str:
    t, a = rec["trail"], rec["files_opened"]
    L = [f"# Machine dry run of the review, second pass ({rec['decision']})", "",
         f"Generated by `{SCRIPT}`; do not edit. {rec['evidential_status'].capitalize()}.", "",
         ("Every code is a placeholder computed from an item id. None is recorded here, nor "
          "any count of codes or of disagreements, agreement statistic, estimate, guess or "
          "item id."), "",
         f"Protocol hash: `{rec['protocol_sha256']}` (unchanged; no instrument file is edited).",
         "",
         (f"Patterns passing: {rec['n_scenarios_ok']} of {rec['n_scenarios']}. Checks holding: "
          f"{rec['n_checks_ok']} of {rec['n_checks']}. Trail alterations caught with the "
          f"anchor: {t['n_caught_with_the_anchor']} of {t['n_alterations']}; from the file "
          f"alone: {t['n_caught_from_the_file_alone']}. Forbidden files opened before the "
          f"estimate: {sum(len(x) for x in a['forbidden_files_opened'].values())}. Overall: "
          f"{'ok' if rec['ok'] else 'FAIL'}."), "",
         "## Patterns of placeholder codes", ""]
    for name, s in rec["scenarios"].items():
        L += [f"### `{name}`", "", f"{s['what'].capitalize()}.", "", "| check | |", "|---|---|"]
        L += [f"| {c['check']} | {'ok' if c['ok'] else 'FAIL'} |" for c in s["checks"]]
        L += [(f"| the trail of this pattern ({s['trail']['n_entries']} entries) is an unbroken "
              f"chain | {'ok' if not s['trail_problems'] else 'FAIL'} |"), ""]
        for o in s["observed"]:
            L += [(f"Observed, not a pass or a fail: {o['what']}: "
                  f"{'yes' if o['holds'] else 'no'}."), ""]
    L += ["## The trail", "",
          (f"`{Path(t['file']).name}` is the trail of pattern `{t['scenario']}`: one line per "
           "step with the SHA-256 of the files that step left, the hash of the line before, "
           "and its own hash. The first line follows a hash of the protocol hash, the issued "
           "pin and the dry-run label. An entry that freezes a file (the lock, the closure) "
           "makes any later entry with other bytes for it an error."), "",
          f"- entries: {t['anchor']['n_entries']}; steps: {', '.join(t['steps_in_order'])}",
          f"- head: `{t['anchor']['head_sha256']}`",
          f"- every entry says it is a dry run: {'yes' if t['every_entry_is_labelled_a_dry_run'] else 'NO'}",
          f"- holds a code: {'no' if t['holds_no_code'] else 'YES'}", "",
          "| | alteration | caught from the file alone | caught with the anchor |",
          "|---|---|---|---|"]
    L += [f"| {x['id']} | {x['alteration']} | {'yes' if x['caught_from_the_file_alone'] else 'no'}"
          f" | {'yes' if x['caught_with_the_anchor'] else 'NO'} |" for x in t["alterations"]]
    L += ["", "## What the steps opened", "", f"{a['how'].capitalize()}.", "",
          "| phase | steps | files opened | forbidden files opened |", "|---|---|---:|---:|"]
    for ph in ("rater", "coordinator"):
        L.append(f"| {ph} | {a['phases'][ph]} | {a['n_files_opened'][ph]} | "
                 f"{len(a['forbidden_files_opened'][ph])} |")
    L += [(f"| estimate | {a['phases']['estimate']} | {a['n_files_opened']['estimate']} | "
          "not applicable |"), "",
          ("Control: the estimator's step was seen opening the key: "
           f"{'yes' if a['estimate_was_seen_opening_the_key'] else 'NO'}. The files opened in "
           "the first two phases are listed in the JSON record."), "",
          (f"Repository left as it was, `verify` says `not_started`: "
          f"{'yes' if rec['repository_left_as_it_was'] else 'NO'}."), "",
          "## Limits", ""]
    L += [f"- {x}" for x in rec["limits"]]
    return "\n".join(L) + "\n"


def packets_md(rec: dict) -> str:
    o = rec["observed_on"]
    L = [f"# The two rater packets, built with real scan images ({rec['decision']})", "",
         (f"Written by `{SCRIPT} packets --pool <scratch>`; do not edit. "
          f"{rec['evidential_status'].capitalize()}."), "",
         f"- result: {'ok' if rec['ok'] else 'FAIL'}",
         (f"- observed with Tesseract {o['tesseract_version']}, Python {o['python']}, "
          f"{o['system']} {o['machine']}"),
         f"- protocol hash: `{rec['protocol_sha256']}`",
         f"- {rec['limits']}", "",
         ("| role | sheet | worlds regenerated, each equal to the committed manifest | files "
          "expected | present | scan images | missing | not expected | differing | digest "
          "equals the protocol manifest's |"),
         "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for role, r in rec["roles"].items():
        same = r["sha256_of_listing"] == r["sha256_of_listing_in_protocol_manifest"]
        L.append(f"| {role} | {r['sheet']} | {r['n_worlds_equal_to_committed_manifest']} | "
                 f"{r['n_files_expected']} | {r['n_files_present']} | {r['n_scan_images']} | "
                 f"{r['n_files_missing']} | {r['n_files_not_expected']} | "
                 f"{r['n_files_differing']} | {'yes' if same else 'NO'} |")
    L += ["", "## Damage a packet check must refuse", "",
          "Each is applied to the verified packet, checked, and undone.", ""]
    roles = list(rec["roles"])
    L += ["| | damage | " + " | ".join(f"refused ({r})" for r in roles) + " |",
          "|---|---|" + "---|" * len(roles)]
    for n, k in enumerate(rec["roles"][roles[0]]["damage"]):
        cells = ["yes" if rec["roles"][r]["damage"][n]["refused"]
                 and rec["roles"][r]["damage"][n]["reported"] else "NO" for r in roles]
        L.append(f"| {k['id']} | {k['damage']} | " + " | ".join(cells) + " |")
    L.append("| K11 | the other rater's whole packet handed over | " + " | ".join(
        "yes" if rec["roles"][r]["the_other_raters_packet_is_refused"] else "NO"
        for r in roles) + " |")
    L += ["", "After every damage was undone each packet verified again: " + ", ".join(
        f"{r} {'yes' if rec['roles'][r]['verifies_again_after_every_damage_is_undone'] else 'NO'}"
        for r in roles) + ".", "",
          "## The review screens with the worlds at hand", "",
          ("The review loop names each scan image and says whether the regenerated file is "
           "the one the evidence recorded."), "",
          "| role | items rendered | image lines | identical to the evidence | worlds missing |",
          "|---|---:|---:|---:|---:|"]
    for role, s in rec["review_screens_with_the_worlds_at_hand"].items():
        L.append(f"| {role} | {s['n_items_rendered']} | {s['n_image_lines']} | "
                 f"{s['n_image_lines_identical_to_the_evidence']} | "
                 f"{s['n_worlds_not_regenerated']} |")
    return "\n".join(L) + "\n"


def readme_md() -> str:
    return "\n".join([
        f"# Machine dry run, second pass ({DECISION})", "",
        (f"Generated by `{SCRIPT}`. Nobody has judged anything; this directory holds no "
         "verdict, no guess and no reviewer's file. Every code used to produce it was a "
         "placeholder computed from an item id, in a temporary directory."), "",
        "| file | what |", "|---|---|",
        ("| `MACHINE_DRY_RUN.json`, `.md` | six patterns of placeholder codes through every "
         "step, checked against what each pattern forces; alterations of the trail; the files "
         "the steps opened |"),
        ("| `AUDIT_TRAIL.jsonl` | the hash-chained trail of one pattern: file hashes and "
         "steps, no code |"),
        ("| `PACKET_RECEIPT.json`, `.md` | both rater packets built from regenerated worlds, "
         "compared with the protocol manifest, and damaged in ways the check must refuse |"),
        "", "## Commands", "",
        "| | |", "|---|---|",
        "| `make fp-machine-dry-run` | run the patterns again and fail unless the files are current (minutes) |",
        "| `make fp-machine-dry-run-verify` | offline, seconds: the trail is a chain ending at the recorded head; both records are about the protocol as committed |",
        "| `make fp-packet-receipt POOL=<scratch>` | regenerate the worlds, build and damage both packets, write the receipt |",
        "", "## What this is not", "",
        "- A review, a rehearsal by a person, or evidence about any claim or arm.",
        ("- A change to the instrument. The trail is not a step of the protocol; see the "
         "limits in `MACHINE_DRY_RUN.md`."), ""])


def files_of_run() -> tuple[dict[str, str], dict]:
    rec, trail_text = run()
    return {RECORD: _dump(rec), RECORD_MD: record_md(rec), TRAIL: trail_text,
            README: readme_md()}, rec


def verify_offline() -> list[str]:
    """Seconds, no review step: the committed files agree with each other and with the
    protocol as committed now."""
    P = _load("fp_protocol")
    errs = []
    p = REPO / RECORD
    if not p.is_file():
        return [f"{RECORD} is missing (run `{SCRIPT}`)"]
    rec = json.loads(p.read_text())
    if not rec.get("ok"):
        errs.append("machine dry run: the recorded run did not pass")
    if rec.get("protocol_sha256") != P.protocol_sha256():
        errs.append("machine dry run: recorded under another protocol hash; rerun it")
    pin = json.loads((REPO / P.PIN).read_text())["pin_sha256"]
    genesis = trail_genesis(P.protocol_sha256(), pin, LABEL)
    errs += [f"{TRAIL}: {e}" for e in trail_problems(trail_read(REPO / TRAIL), genesis,
                                                     rec["trail"]["anchor"])]
    if (REPO / RECORD_MD).read_text() != record_md(rec):
        errs.append(f"{RECORD_MD} is not the rendering of the record")
    if (REPO / README).read_text() != readme_md():
        errs.append(f"{README} is stale")
    return errs + packets_problems()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="run",
                    choices=["run", "verify", "packets", "trail-verify"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--pool", type=Path)
    ap.add_argument("--out", type=Path, help="packets: keep the two packets here (new directory)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--entries", type=int)
    ap.add_argument("--head")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(REPO / "src"))
    if a.cmd == "trail-verify":
        if not a.file:
            ap.error("trail-verify needs a file")
        anchor = None
        if a.entries is not None or a.head:
            if a.entries is None or not a.head:
                ap.error("an anchor is --entries and --head together")
            anchor = {"n_entries": a.entries, "head_sha256": a.head}
        es = trail_read(Path(a.file))
        errs = trail_problems(es, None, anchor)
        print(f"{len(es)} entries; " + ("anchored" if anchor else
                                        "no anchor given: a cut or wholly rewritten trail "
                                        "would pass"))
        for e in errs:
            print(f"  {e}", file=sys.stderr)
        print("trail: " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    if a.cmd == "verify":
        errs = verify_offline()
        for e in errs:
            print(f"  {e}", file=sys.stderr)
        print("fp machine dry run, offline: " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    if a.cmd == "packets":
        if not a.pool:
            ap.error("packets needs --pool <scratch>")
        rec = packets(a.pool, a.out, a.workers)
        (REPO / OUT_DIR).mkdir(parents=True, exist_ok=True)
        (REPO / PACKETS).write_text(_dump(rec))
        (REPO / PACKETS_MD).write_text(packets_md(rec))
        print(f"wrote {PACKETS} and {PACKETS_MD}: " + ("ok" if rec["ok"] else "FAIL"))
        return 0 if rec["ok"] else 1
    files, rec = files_of_run()
    print(f"patterns {rec['n_scenarios_ok']}/{rec['n_scenarios']}, checks "
          f"{rec['n_checks_ok']}/{rec['n_checks']}, trail alterations caught "
          f"{rec['trail']['n_caught_with_the_anchor']}/{rec['trail']['n_alterations']}")
    stale = []
    for rel, text in files.items():
        p = REPO / rel
        if a.check:
            if not p.is_file() or p.read_text() != text:
                stale.append(rel)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    for rel in stale:
        print(f"  stale: {rel}", file=sys.stderr)
    bad = bool(stale) or not rec["ok"]
    print("fp machine dry run: " + ("FAIL" if bad else "ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
