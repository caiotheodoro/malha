#!/usr/bin/env python3
"""What the false-positive hand review still needs before a person starts, short of a person.

POST HOC (docs/DECISIONS.md D163). Nobody has judged anything and this script judges nothing.
It adds five things beside the protocol of D116, and edits no file of it:

1. a *return*: one file in which a rater who worked on another machine hands back the sheet,
   the attestation, the session log and the origin guesses, and an import that puts them in
   place only when every check passes (`return-pack`, `return-import`);
2. a *trail* for a real review: the chain of D137, written by the coordinator's steps and
   sealed against the closure (`trail-record`, `trail-seal`, `trail-verify`);
3. an *analysis plan* written before any verdict exists: how `undecidable`, a disagreement,
   an unresolved item and the position of an item in the sheet are read (`ANALYSIS_PLAN.json`),
   with the program that will compute those readings after a closure (`sensitivity`) and a
   count of the disagreements the owner asked an adjudicator to settle (`adjudication`);
4. the *owner's packet*: what is asked, the decision file only the owner completes, and a
   go / no-go reading of the committed records (`preflight`);
5. a *dry run* of all of it on placeholder codes, each rater in a directory of its own, with
   a control for every refusal (`EXECUTION_DRY_RUN.json`).

    uv run python scripts/fp_execution.py            # write results/v22/fp_audit/execution/
    uv run python scripts/fp_execution.py --check    # fail unless those files are current
    uv run python scripts/fp_execution.py preflight  # exit 0 go, 2 no_go, 1 a record is wrong

Placeholder codes are a hash of a fixed string and an item id, written in a temporary
directory under ids that start with `dryrun_`. None is kept and no record here holds one.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import io
import json
import re
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_execution.py"
SCHEMA = "malha-v22-fp-execution-1"
DECISION = "D163"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/execution"
PLAN = f"{OUT_DIR}/ANALYSIS_PLAN.json"
RECORD = f"{OUT_DIR}/EXECUTION_DRY_RUN.json"
RECORD_MD = f"{OUT_DIR}/EXECUTION_DRY_RUN.md"
PACKET = f"{OUT_DIR}/OWNER_PACKET.md"
TEMPLATE = f"{OUT_DIR}/OWNER_DECISION.template.json"
OWNER_DECISION = f"{OUT_DIR}/OWNER_DECISION.json"      # absent until the owner writes it
SENSITIVITY = f"{OUT_DIR}/SENSITIVITY.json"            # absent until a review is closed
README = f"{OUT_DIR}/README.md"
KEY = FP / "sheets" / "key.csv"

LABEL = ("DRY RUN placeholder written by scripts/fp_execution.py; not a verdict, not a "
         "review, no person judged anything")
TRAIL_LABEL = "review trail written by scripts/fp_execution.py; hashes of files, no code"
TRAIL_NAME = "TRAIL.jsonl"
RETURN_SCHEMA = "malha-v22-fp-return-1"
RETURN_ROOT = "return"
RETURN_MANIFEST = "RETURN_MANIFEST.json"
N_PERM = 2000
ID_RE = r"[A-Za-z0-9_.-]+"
POLICIES = ("adjudicate", "leave")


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


def _pin_sha() -> str:
    P = _load("fp_protocol")
    return json.loads((REPO / P.PIN).read_text())["pin_sha256"]


def _manifest() -> dict:
    return json.loads((REPO / _load("fp_protocol").MANIFEST).read_text())


# ---------------------------------------------------------------------------
# 1. the return: a rater's files in one archive, and its import
def return_names(auditor: str) -> dict[str, tuple[str, str]]:
    """member name -> (directory kind, file name)."""
    return {f"verdicts/{auditor}.csv": ("verdicts", f"{auditor}.csv"),
            f"verdicts/{auditor}.attest.json": ("verdicts", f"{auditor}.attest.json"),
            f"verdicts/{auditor}.session.jsonl": ("verdicts", f"{auditor}.session.jsonl"),
            f"blinding/{auditor}.origin_guess.csv": ("blinding", f"{auditor}.origin_guess.csv")}


def _tar(members: dict[str, bytes], out: Path) -> None:
    """Bytes that depend on the names and bytes of the members only."""
    with out.open("wb") as fh, tarfile.open(fileobj=fh, mode="w",
                                            format=tarfile.USTAR_FORMAT) as tf:
        for name in sorted(members):
            ti = tarfile.TarInfo(f"{RETURN_ROOT}/{name}")
            ti.size, ti.mtime, ti.mode = len(members[name]), 0, 0o644
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            tf.addfile(ti, io.BytesIO(members[name]))


def return_manifest(auditor: str, role: str, files: dict[str, bytes],
                    packet_report: dict | None) -> dict:
    P = _load("fp_protocol")
    return {"schema": RETURN_SCHEMA, "kind": "rater_return", "auditor": auditor, "role": role,
            "sheet": P.PACKET_ROLES[role], "protocol_sha256": P.protocol_sha256(),
            "issued_pin_sha256": _pin_sha(),
            "packet": {"verified_by_the_rater": bool(packet_report and packet_report.get("ok")),
                       "sha256_of_listing": (packet_report or {}).get("sha256_of_listing")},
            "files": {k: _sha(v) for k, v in sorted(files.items())},
            "holds": "hashes and ids of files; no code"}


def return_pack(auditor: str, role: str, verdicts: Path, guess_dir: Path, out: Path,
                packet: Path | None = None, packet_report: dict | None = None) -> dict:
    """The rater's side. Refuses to pack what the import would refuse, so the rater hears
    of it before sending. `packet_report` is for the dry run only: what `packet-verify`
    would have said, when no packet was built."""
    P = _load("fp_protocol")
    if role not in P.PACKET_ROLES:
        raise SystemExit(f"role must be one of {sorted(P.PACKET_ROLES)}")
    if out.exists():
        raise SystemExit(f"{out} exists; not overwritten")
    dirs = {"verdicts": verdicts, "blinding": guess_dir}
    files = {}
    for name, (kind, fname) in return_names(auditor).items():
        p = dirs[kind] / fname
        if not p.is_file():
            raise SystemExit(f"{fname} is missing: a return holds the sheet, the attestation, "
                             "the session log and the origin guesses")
        files[name] = p.read_bytes()
    if packet is not None:
        packet_report = P.packet_verify(role, packet)
        if not packet_report["ok"]:
            raise SystemExit("the packet does not verify; say so to the coordinator")
    man = return_manifest(auditor, role, files, packet_report)
    with tempfile.TemporaryDirectory(prefix="fp_return_") as td:
        stage = Path(td)
        for name, data in files.items():
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            (stage / name).write_bytes(data)
        (stage / RETURN_MANIFEST).write_text(_dump(man))
        errs = return_problems(stage, role, auditor, allow_unverified_packet=True)
    if errs:
        raise SystemExit("not packed:\n  " + "\n  ".join(f"{c}: {m}" for c, m in errs))
    _tar({**files, RETURN_MANIFEST: _dump(man).encode()}, out)
    return {"archive": out.name, "sha256": _sha_file(out), "n_members": len(files) + 1,
            "packet_verified_by_the_rater": man["packet"]["verified_by_the_rater"]}


def return_extract(archive: Path, stage: Path, sha256: str | None = None) -> str | None:
    """Unpack into `stage`. Returns why not, or None."""
    if sha256 is not None and _sha_file(archive) != sha256:
        return "I02: the archive is not the one with the stated hash"
    try:
        with tarfile.open(archive, mode="r:") as tf:
            members = tf.getmembers()
            for m in members:
                parts = Path(m.name).parts
                if (not m.isfile() or m.name.startswith("/") or ".." in parts
                        or parts[:1] != (RETURN_ROOT,) or len(parts) < 2):
                    return "I01: a member is not a plain file of the return"
            if len({m.name for m in members}) != len(members):
                return "I01: a member appears twice"
            for m in members:
                dst = stage.joinpath(*Path(m.name).parts[1:])
                dst.parent.mkdir(parents=True, exist_ok=True)
                with tf.extractfile(m) as src, dst.open("wb") as fh:
                    shutil.copyfileobj(src, fh)
    except (tarfile.TarError, EOFError, OSError) as ex:
        return f"I01: not a readable tar file ({type(ex).__name__})"
    return None


def return_problems(stage: Path, role: str, auditor: str, *,
                    allow_unverified_packet: bool = False,
                    as_repo: bool = False) -> list[tuple[str, str]]:
    """Everything wrong with an unpacked return, as (check, text). Reads the files of the
    return and the issued sheets; never the key."""
    P, C, K = _load("fp_protocol"), _load("check_v22_fp_verdicts"), _load("fp_packet_completion")
    B, V = _load("fp_blinding_audit"), _load("fp_blind_view")
    errs: list[tuple[str, str]] = []
    if not re.fullmatch(ID_RE, auditor):
        return [("I05", "the rater id is not letters, digits, dot, dash, underscore")]
    names = return_names(auditor)
    have = sorted(p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file())
    if have != sorted([*names, RETURN_MANIFEST]):
        return [("I01", "the members are not exactly this rater's four files and the manifest")]
    try:
        man = json.loads((stage / RETURN_MANIFEST).read_text())
    except (json.JSONDecodeError, UnicodeDecodeError):
        return [("I03", "the manifest is not JSON")]
    if not isinstance(man, dict) or man.get("schema") != RETURN_SCHEMA:
        return [("I03", "the manifest is not a return manifest")]
    if man.get("auditor") != auditor:
        errs.append(("I05", "the return is not this rater's"))
    if C.looks_like_a_model(auditor):
        errs.append(("I05", "the rater id names a model or a program"))
    if as_repo and auditor.startswith(C.REHEARSAL_PREFIXES):
        errs.append(("I05", "a dry-run or fixture id is not filed in the repository"))
    if man.get("role") != role or man.get("sheet") != P.PACKET_ROLES.get(role):
        errs.append(("I03", f"the return is not a {role} rater's"))
    if man.get("protocol_sha256") != P.protocol_sha256():
        errs.append(("I03", "the rater worked under another protocol hash"))
    if man.get("issued_pin_sha256") != _pin_sha():
        errs.append(("I03", "the rater worked under another issued pin"))
    pk = man.get("packet") if isinstance(man.get("packet"), dict) else {}
    want = _manifest()["packets"].get(role, {}).get("sha256_of_listing")
    if pk.get("verified_by_the_rater") is True:
        if pk.get("sha256_of_listing") != want:
            errs.append(("I03", "the packet the rater verified is not this role's packet"))
    elif not allow_unverified_packet:
        errs.append(("I03", ("the rater did not verify a packet before packing; import with "
                            "--allow-unverified-packet, which the report records")))
    files = man.get("files") if isinstance(man.get("files"), dict) else {}
    if sorted(files) != sorted(names) or any(
            _sha_file(stage / n) != files[n] for n in names if n in files):
        errs.append(("I04", "a file is not the one the manifest names"))
    sheet = stage / f"verdicts/{auditor}.csv"
    try:
        schema_errs = K.sheet_problems(sheet)
        rep = C.check_file(sheet, C.issued_sheets(), C.load_evidence())
    except (KeyError, ValueError, TypeError, UnicodeDecodeError, csv.Error) as ex:
        return [*errs, ("I06", f"the sheet cannot be read ({type(ex).__name__})")]
    if schema_errs or rep["errors"]:
        errs.append(("I06", (f"the sheet fails the schema ({len(schema_errs)}) or the intake "
                            f"check ({len(rep['errors'])})")))
        return errs
    if rep["sheet"] != P.PACKET_ROLES.get(role):
        errs.append(("I06", f"the sheet is not the {role} rater's sheet"))
    judged = rep["verdicts"]
    if not judged:
        errs.append(("I06", "no row is judged"))
    try:
        att = json.loads((stage / f"verdicts/{auditor}.attest.json").read_text())
        _c, rows = C.read_csv(sheet)
        last = max((r["date"].strip() for r in rows if r["verdict"].strip()), default="")
        if str(att.get("signed_on")) < last:
            errs.append(("I07", "the attestation is dated before the last verdict"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        errs.append(("I07", "the attestation is not JSON"))
    try:
        events = [json.loads(x) for x in
                  (stage / f"verdicts/{auditor}.session.jsonl").read_text().splitlines() if x]
        seen = {e["fp_id"] for e in events}
        if set(judged) - seen:
            errs.append(("I08", "a judged item has no event in the session log"))
        if seen - set(rep_ids(sheet)):
            errs.append(("I08", "the session log names an item that is not on the sheet"))
        if any(e.get("claim_view") != V.VIEW for e in events):
            errs.append(("I08", "an item was shown in another view than the blind one"))
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError):
        errs.append(("I08", "the session log is not one JSON object with an item id per line"))
    try:
        with (stage / f"blinding/{auditor}.origin_guess.csv").open(newline="") as f:
            rd = csv.DictReader(f)
            g = list(rd)
        gids = [r.get("fp_id") for r in g]
        if list(rd.fieldnames or []) != B.GUESS_COLUMNS:
            errs.append(("I09", "the guess file's columns are not the issued ones"))
        elif len(set(gids)) != len(gids) or set(gids) != set(judged):
            errs.append(("I09", "the guesses are not one per judged item"))
        elif any(r["origin_guess"] not in B.GUESS_LETTERS.values() or r["auditor"] != auditor
                 for r in g):
            errs.append(("I09", "a guess is not one of the three answers, or not this rater's"))
    except (UnicodeDecodeError, csv.Error):
        errs.append(("I09", "the guess file cannot be read"))
    return errs


def rep_ids(sheet: Path) -> list[str]:
    with sheet.open(newline="") as f:
        return [r["fp_id"] for r in csv.DictReader(f)]


def return_import(archive: Path, role: str, auditor: str, verdicts: Path, guess_dir: Path,
                  recon: Path, sha256: str | None = None,
                  allow_unverified_packet: bool = False) -> dict:
    """The coordinator's side. Files are put in place only when nothing is refused; the
    report holds hashes and counts, never a code. Nothing is overwritten."""
    C = _load("check_v22_fp_verdicts")
    dirs = {"verdicts": verdicts, "blinding": guess_dir}
    rep = {"schema": SCHEMA, "kind": "return_import", "auditor": auditor, "role": role,
           "archive_sha256": _sha_file(archive) if archive.is_file() else None,
           "allowed_unverified_packet": allow_unverified_packet, "refused": [], "placed": {}}
    with tempfile.TemporaryDirectory(prefix="fp_import_") as td:
        stage = Path(td)
        why = return_extract(archive, stage, sha256) if archive.is_file() else \
            "I01: no such archive"
        if why:
            rep["refused"].append(why)
        else:
            rep["refused"] += [f"{c}: {m}" for c, m in return_problems(
                stage, role, auditor, allow_unverified_packet=allow_unverified_packet,
                as_repo=verdicts.resolve() == C.VERDICTS.resolve())]
        names = return_names(auditor) if re.fullmatch(ID_RE, auditor) else {}
        if any((dirs[k] / f).exists() for k, f in names.values()):
            rep["refused"].append("I10: a file of this rater is already in place; an import "
                                  "does not overwrite")
        pairs = [p.name for p in sorted(recon.glob("*.json")) if recon.is_dir()
                 and re.fullmatch(rf"(.*__)?{re.escape(auditor)}(__.*)?\.(lock|closure)\.json",
                                  p.name)]
        if pairs:
            rep["refused"].append(f"I10: {pairs[0]} names this rater; nothing is imported "
                                  "after a lock or a closure")
        if not rep["refused"]:
            man = json.loads((stage / RETURN_MANIFEST).read_text())
            rep["packet_verified_by_the_rater"] = man["packet"]["verified_by_the_rater"]
            for name, (kind, fname) in sorted(names.items()):
                dirs[kind].mkdir(parents=True, exist_ok=True)
                shutil.copyfile(stage / name, dirs[kind] / fname)
                rep["placed"][name] = man["files"][name]
    rep["ok"] = not rep["refused"]
    return rep


# ---------------------------------------------------------------------------
# 2. the trail of a real review
def trail_genesis(label: str = TRAIL_LABEL) -> str:
    M, P = _load("fp_machine_dry_run"), _load("fp_protocol")
    return M.trail_genesis(P.protocol_sha256(), _pin_sha(), label)


def trail_record(verdicts: Path, guess_dir: Path, recon: Path, step: str, a: str,
                 b: str | None, at: str, label: str = TRAIL_LABEL) -> dict:
    """Append what the review's files are after `step`. The lock freezes the independent
    sheets, attestations and guesses; the closure freezes everything it names."""
    M, P = _load("fp_machine_dry_run"), _load("fp_protocol")
    known = {s[0]: s for s in P.STEPS}
    if step not in known and step != "IMPORT":
        raise SystemExit(f"{step!r} is not a step of the protocol, nor IMPORT")
    files = dict(P._review_files(verdicts, recon, guess_dir, a, b))
    closure = recon / P._closure_name(a, b)
    files[f"reconciliation/{closure.name}"] = closure
    files = {k: p for k, p in files.items() if p.is_file()}
    freezes: list[str] = []
    if step == "S10":
        freezes = [k for k in files if k.endswith((".csv", ".attest.json"))
                   and k.startswith(("verdicts/", "blinding/"))]
    if step == "S13":
        if not closure.is_file():
            raise SystemExit("S13 is recorded after the closure is written")
        freezes = sorted(files)
    recon.mkdir(parents=True, exist_ok=True)
    role = "coordinator" if step == "IMPORT" else known[step][1]
    action = "imported a rater's return" if step == "IMPORT" else known[step][2]
    return M.trail_append(recon / TRAIL_NAME, trail_genesis(label), step, role, action, at,
                          files, freezes, label=label)


def _anchor_path(recon: Path, a: str, b: str | None) -> Path:
    return recon / (f"{a}__{b}.trail_anchor.json" if b else f"{a}.trail_anchor.json")


def trail_seal(recon: Path, a: str, b: str | None, label: str = TRAIL_LABEL) -> Path:
    """After the closure: the number of entries and the last hash, with the closure's own
    hash, in a file that is committed with the closure and never rewritten."""
    M, P = _load("fp_machine_dry_run"), _load("fp_protocol")
    closure, out = recon / P._closure_name(a, b), _anchor_path(recon, a, b)
    if out.exists():
        raise SystemExit(f"{out.name} exists; an anchor is not rewritten")
    if not closure.is_file():
        raise SystemExit("no closure: the trail is sealed after `fp_protocol.py close`")
    entries = M.trail_read(recon / TRAIL_NAME)
    errs = M.trail_problems(entries, trail_genesis(label))
    if errs or not entries or entries[-1]["step"] != "S13":
        raise SystemExit("the trail is broken or does not end with the closure; not sealed:\n  "
                         + "\n  ".join(errs))
    out.write_text(_dump({
        "schema": SCHEMA, "kind": "trail_anchor", "decision": DECISION,
        "raters": [a, *([b] if b else [])], **M.trail_anchor(recon / TRAIL_NAME), "closure_sha256": _sha_file(closure),
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": _pin_sha(), "label": label,
        "rule": ("commit this file with the closure. A trail cut at the end or rewritten whole "
                 "verifies on its own; it does not verify against this file.")}))
    return out


def trail_verify(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str | None,
                 label: str = TRAIL_LABEL) -> list[str]:
    M, P = _load("fp_machine_dry_run"), _load("fp_protocol")
    entries = M.trail_read(recon / TRAIL_NAME)
    if not entries:
        return ["there is no trail"]
    ap = _anchor_path(recon, a, b)
    anchor = json.loads(ap.read_text()) if ap.is_file() else None
    errs = M.trail_problems(entries, trail_genesis(label), anchor)
    last: dict[str, str | None] = {}
    for e in entries:
        last.update(e["files"])
    closure = recon / P._closure_name(a, b)
    if closure.is_file():
        c = json.loads(closure.read_text())
        errs += [f"{k}: the closure and the trail name different bytes"
                 for k, h in sorted(c["files"].items()) if h is not None and last.get(k) != h]
        now = dict(P._review_files(verdicts, recon, guess_dir, a, b))
        now[f"reconciliation/{closure.name}"] = closure
        errs += [f"{k}: changed since the trail's last entry" for k, p in sorted(now.items())
                 if k in last and (_sha_file(p) if p.is_file() else None) != last[k]]
        if anchor is None:
            errs.append("the review is closed and the trail is not sealed")
        elif anchor["closure_sha256"] != _sha_file(closure):
            errs.append("the closure is not the one the anchor was sealed against")
    elif anchor is not None:
        errs.append("an anchor without a closure")
    return errs


# ---------------------------------------------------------------------------
# 3. the analysis plan, and what computes it after a closure
def analysis_plan() -> dict:
    A = _load("build_v22_fp_audit")
    K = _load("fp_packet_completion")
    off = json.loads((REPO / K.OFFLINE).read_text())["order"]
    ps = sorted(x["p"] for x in off["association_of_position_with_a_column"])
    m = len(ps)
    holm = min(1.0, m * ps[0])
    return {
        "schema": SCHEMA, "kind": "analysis_plan", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "written_before": ("any verdict: results/v22/fp_audit/verdicts/ holds no sheet and "
                           "fp_audit.json says not_done"),
        "protocol_sha256": _load("fp_protocol").protocol_sha256(),
        "codebook_not_false_accusation": {c: ok for c, (_m, ok) in A.VERDICTS_CODEBOOK.items()},
        "primary": ("the stratum-weighted estimate of D064 from the first rater's sheet as "
                    "filed (scripts/build_v22_fp_audit.py). Nothing here replaces it."),
        "readings": {
            "A1_undecidable": (
                "`undecidable` counts as not defensible in the estimate, as the codebook has "
                "it. Beside it: the same estimate with every `undecidable` counted as "
                "defensible. The two are the range `undecidable` leaves open."),
            "A2_disagreement_bounds": (
                "on an item both raters judged, lower: defensible only if both said so; "
                "upper: defensible if either did. Elsewhere the first rater's code. No item "
                "is dropped."),
            "A3_resolved": (
                "the first rater's codes with the worksheet's resolved code on every resolved "
                "disagreement. Reported beside the estimate; using it as the estimate needs "
                "its own dated entry (D082)."),
            "A4_second_rater": (
                "the first rater's codes with the second rater's on every shared item."),
            "A5_position": (
                "per rater, the estimate from the first and from the second half of the "
                "sheet as issued, and a permutation p for the association of an item's "
                "position with whether its code is defensible, positions exchanged within "
                "an experimental cell. Reported, not gated; no verdict is dropped, moved or "
                "reweighted because of it."),
        },
        "reporting_rule": (
            "wherever a share of defensible false positives is quoted from the hand audit, "
            "the range from the A2 lower bound to the A2 upper bound with A1 applied is "
            "quoted with it, and with one rater the A1 range and the sentence that there is "
            "no agreement statistic. A result unfavourable to the agent arms is reported "
            "the same way."),
        "adjudication": {
            "owner_chooses_before_the_first_verdict": list(POLICIES),
            "adjudicate": ("a disagreement in which one rater's code is defensible and the "
                           "other's is not, and which the two leave unresolved, goes to the "
                           "adjudicator before the closure; `adjudication` exits 1 while one "
                           "is open"),
            "leave": "such an item may stay unresolved; the closure records how many did",
            "never": ("a resolution by one rater alone, by a model, or entered on a rater's "
                      "sheet (the reconciliation check of D082 refuses each)"),
        },
        "position": {
            "what_is_known": ("the issued order is the hash rank of D064 and is not redrawn. "
                              f"{off['n_columns_tested']} columns were tested for association "
                              f"with position ({K.OFFLINE}); "
                              f"{off['n_columns_with_p_below_0_05']} has p below 0.05."),
            "smallest_p": ps[0],
            "smallest_p_holm_adjusted_over_the_columns_tested": round(holm, 4),
            "consequence": "A5 is computed whatever these say",
        },
        "permutations": {"n": N_PERM, "drawn_as": "hash ranks of a fixed string "
                                                  "(fp_packet_completion._perm)"},
        "computed_by": f"{SCRIPT} sensitivity, only on a closed review whose files are "
                       "unchanged since the closure",
    }


def plan_sha256() -> str:
    return _sha(_dump(analysis_plan()).encode())


def read_key(path: Path = KEY) -> tuple[dict[str, dict], list[str]]:
    """item -> stratum, size, cell. The coordinator's read, after a closure."""
    with path.open(newline="") as f:
        sample = {r["fp_id"]: {"stratum": r["stratum"], "stratum_size": int(r["stratum_size"]),
                               "cell": r["cell"]} for r in csv.DictReader(f)}
    return sample, sorted({s["cell"] for s in sample.values()})


def _shares(verdicts: dict[str, str], sample: dict, cells: list[str]) -> dict[str, float | None]:
    est = _load("build_v22_fp_audit").estimate(verdicts, sample, cells)
    return {c: est[c]["estimated_share_not_false_accusation"] for c in cells}


def position_p(order: list[str], verdicts: dict[str, str], sample: dict) -> float | None:
    """Permutation p of |sum over cells of the covariance of position and defensible|,
    the indicator exchanged within a cell."""
    A, K = _load("build_v22_fp_audit"), _load("fp_packet_completion")
    ids = [i for i in order if i in verdicts]
    d = [1.0 if A.VERDICTS_CODEBOOK[verdicts[i]][1] else 0.0 for i in ids]
    groups: dict[str, list[int]] = {}
    for k, i in enumerate(ids):
        groups.setdefault(sample[i]["cell"], []).append(k)
    if len(set(d)) < 2:
        return None
    pos = [float(k) for k in range(len(ids))]
    centred = list(pos)
    for g in groups.values():
        mean = sum(pos[k] for k in g) / len(g)
        for k in g:
            centred[k] = pos[k] - mean

    def stat(x):
        return abs(sum(c * v for c, v in zip(centred, x, strict=True)))

    obs = stat(d)
    ge = 0
    for n in range(N_PERM):
        rank = {k: r for r, k in enumerate(K._perm(len(ids), n))}
        x = list(d)
        for g in groups.values():
            for k, src in zip(g, sorted(g, key=rank.__getitem__), strict=True):
                x[k] = d[src]
        ge += stat(x) >= obs - 1e-9
    return round((1 + ge) / (1 + N_PERM), 4)


def readings(va: dict[str, str], vb: dict[str, str] | None, resolved: dict[str, str],
             order: dict[str, list[str]], sample: dict, cells: list[str]) -> dict:
    """The plan's readings as shares per cell. `order` is rater -> the sheet's item order."""
    A = _load("build_v22_fp_audit")
    ok = {c: flag for c, (_m, flag) in A.VERDICTS_CODEBOOK.items()}
    yes = next(c for c in ok if ok[c])

    def und(v):
        return {i: (yes if c == "undecidable" else c) for i, c in v.items()}

    out = {"filed": _shares(va, sample, cells), "A1_undecidable_as_defensible":
           _shares(und(va), sample, cells)}
    if vb is not None:
        lo, hi = dict(va), dict(va)
        for i in set(va) & set(vb):
            if ok[va[i]] != ok[vb[i]]:
                lo[i] = va[i] if not ok[va[i]] else vb[i]
                hi[i] = va[i] if ok[va[i]] else vb[i]
        out["A2_lower"] = _shares(lo, sample, cells)
        out["A2_upper"] = _shares(hi, sample, cells)
        out["A2_upper_with_A1"] = _shares(und(hi), sample, cells)
        out["A3_resolved"] = _shares({**va, **{i: c for i, c in resolved.items() if i in va}},
                                     sample, cells)
        out["A4_second_rater"] = _shares({**va, **{i: c for i, c in vb.items() if i in va}},
                                         sample, cells)
    pos = {}
    for who, v in (("first", va), ("second", vb)):
        if v is None:
            continue
        ids = [i for i in order[who] if i in v]
        half = len(ids) // 2
        pos[who] = {"n_judged": len(ids),
                    "first_half": _shares({i: v[i] for i in ids[:half]}, sample, cells),
                    "second_half": _shares({i: v[i] for i in ids[half:]}, sample, cells),
                    "p_position_by_defensible_within_cell": position_p(order[who], v, sample)}
    out["A5_position"] = pos
    return out


def _codes_of(path: Path) -> dict[str, str]:
    with path.open(newline="") as f:
        return {r["fp_id"]: r["verdict"].strip() for r in csv.DictReader(f)
                if r["verdict"].strip()}


def closed_review(verdicts: Path, guess_dir: Path, recon: Path, a: str,
                  b: str | None) -> dict:
    """The closure, or SystemExit when there is none or a file it names has changed."""
    P = _load("fp_protocol")
    closure = recon / P._closure_name(a, b)
    if not closure.is_file():
        raise SystemExit("no closure for these raters: the readings are computed after "
                         "`fp_protocol.py close`, never before")
    c = json.loads(closure.read_text())
    now = P._review_files(verdicts, recon, guess_dir, a, b)
    bad = sorted(k for k, h in c["files"].items()
                 if (_sha_file(now[k]) if now[k].is_file() else None) != h)
    if bad:
        raise SystemExit("changed after the closure: " + ", ".join(bad))
    if c["issued_pin_sha256"] != _pin_sha():
        raise SystemExit("closed under another issued pin")
    return c


def sensitivity(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str | None,
                key: Path = KEY) -> dict:
    c = closed_review(verdicts, guess_dir, recon, a, b)
    sample, cells = read_key(key)
    va = _codes_of(verdicts / f"{a}.csv")
    vb = _codes_of(verdicts / f"{b}.csv") if b else None
    resolved = {}
    if b:
        with (recon / f"{a}__{b}.worksheet.csv").open(newline="") as f:
            resolved = {r["fp_id"]: r["resolved_verdict"].strip() for r in csv.DictReader(f)
                        if r["resolved_verdict"].strip()}
    order = {"first": rep_ids(verdicts / f"{a}.csv")}
    if b:
        order["second"] = rep_ids(verdicts / f"{b}.csv")
    return {"schema": SCHEMA, "kind": "sensitivity_readings", "decision": DECISION,
            "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
            "plan_sha256": plan_sha256(), "closure_sha256":
                _sha_file(recon / _load("fp_protocol")._closure_name(a, b)),
            "design": c["design"], "n_resolved_items_used_in_A3": len(resolved),
            "share_defensible_by_cell": readings(va, vb, resolved, order, sample, cells),
            "reading": analysis_plan()["reporting_rule"]}


def adjudication(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str,
                 policy: str, adjudicator: str | None = None) -> dict:
    """Counts of the disagreements by kind, and what the owner's policy still asks for.
    Reads the lock and the worksheet; prints no code and no item."""
    R, A = _load("fp_review"), _load("build_v22_fp_audit")
    if policy not in POLICIES:
        raise SystemExit(f"policy is one of {POLICIES}")
    _lk, errs = R._lock_state(verdicts, a, b, recon, guess_dir)
    ws = recon / f"{a}__{b}.worksheet.csv"
    if not ws.is_file():
        raise SystemExit(f"{ws.name} is missing: run `reconcile open`")
    ok = {c: flag for c, (_m, flag) in A.VERDICTS_CODEBOOK.items()}
    with ws.open(newline="") as f:
        rows = list(csv.DictReader(f))
    across = [r for r in rows if ok.get(r["verdict_a"]) != ok.get(r["verdict_b"])]
    open_ = [r for r in rows if not r["resolved_verdict"].strip()]

    def third(r):
        who = {x for x in re.split(r"[+,;&\s]+", r["resolved_by"].strip()) if x}
        return bool(who - {a, b})

    n_open_across = sum(1 for r in across if not r["resolved_verdict"].strip())
    out = {"schema": SCHEMA, "kind": "adjudication_count", "policy": policy,
           "n_disagreements": len(rows),
           "n_across_the_defensible_boundary": len(across),
           "n_with_undecidable_on_one_side": sum(
               (r["verdict_a"] == "undecidable") != (r["verdict_b"] == "undecidable")
               for r in rows),
           "n_unresolved": len(open_),
           "n_unresolved_across_the_defensible_boundary": n_open_across,
           "n_resolved_by_a_third_person": sum(third(r) for r in rows
                                               if r["resolved_verdict"].strip()),
           "errors": list(errs)}
    if policy == "adjudicate" and n_open_across:
        out["errors"].append(f"{n_open_across} disagreement(s) across the defensible boundary "
                             "are unresolved; the owner's decision sends them to the "
                             "adjudicator before the closure")
    if adjudicator is not None and any(
            third(r) and adjudicator not in re.split(r"[+,;&\s]+", r["resolved_by"].strip())
            for r in rows if r["resolved_verdict"].strip()):
        out["errors"].append("an item was resolved by a third person who is not the "
                             "adjudicator the owner named")
    out["ok"] = not out["errors"]
    return out


# ---------------------------------------------------------------------------
# 4. the owner's decision and the go / no-go reading
def decision_template() -> dict:
    return {
        "schema": SCHEMA, "kind": "owner_decision", "decision_entry": DECISION,
        "protocol_sha256": _load("fp_protocol").protocol_sha256(),
        "decided_by": None, "decided_on": None,
        "design": None, "first_rater_id": None, "second_rater_id": None,
        "adjudicator_id": None, "unresolved_across_the_defensible_boundary": None,
        "every_rater_is_a_person": None,
        "a_rater_has_seen_the_key_or_the_results_by_cell": None,
        "acknowledged": {"no_model_or_program_judges_or_resolves": None,
                         "the_result_is_post_hoc_and_exploratory": None,
                         "an_unfavourable_result_is_reported": None},
        "how_to_fill": (
            "Copy to OWNER_DECISION.json and replace every null. decided_by: who decides, an "
            "id or initials. decided_on: YYYY-MM-DD. design: two_raters or single_rater. "
            "Rater ids: letters, digits, dot, dash, underscore; a pseudonym, not a name or an "
            "address; they become file names. second_rater_id, adjudicator_id and "
            "unresolved_across_the_defensible_boundary stay null with single_rater. "
            "unresolved_across_the_defensible_boundary: adjudicate (needs adjudicator_id) or "
            "leave. every_rater_is_a_person: true or the review does not start. "
            "a_rater_has_seen_the_key_or_the_results_by_cell: true is allowed and is reported "
            "with the audit. Each acknowledgement: true. Do not edit protocol_sha256: a "
            "decision is about the protocol it was taken under."),
    }


def decision_problems(d) -> list[str]:
    C = _load("check_v22_fp_verdicts")
    t = decision_template()
    if not isinstance(d, dict):
        return ["the decision is not a JSON object"]
    errs = []
    if set(d) - set(t) or set(t) - set(d) - {"how_to_fill"}:
        errs.append("the keys are not the template's")
    for k in ("schema", "kind", "decision_entry"):
        if d.get(k) != t[k]:
            errs.append(f"{k} is not the template's")
    if d.get("protocol_sha256") != t["protocol_sha256"]:
        errs.append("taken under another protocol hash; decide again for this one")

    def person(k, need=True):
        v = d.get(k)
        if v is None:
            if need:
                errs.append(f"{k} is not filled")
            return None
        if not isinstance(v, str) or not re.fullmatch(ID_RE, v):
            errs.append(f"{k}: letters, digits, dot, dash, underscore")
        elif C.looks_like_a_model(v):
            errs.append(f"{k} names a model or a program")
        elif v.startswith(C.REHEARSAL_PREFIXES):
            errs.append(f"{k} is a dry-run or fixture id")
        return v

    person("decided_by")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("decided_on"))):
        errs.append("decided_on must be YYYY-MM-DD")
    design = d.get("design")
    if design not in ("two_raters", "single_rater"):
        errs.append("design is two_raters or single_rater")
    two = design == "two_raters"
    ids = [person("first_rater_id"), person("second_rater_id", need=two),
           person("adjudicator_id", need=False)]
    pol = d.get("unresolved_across_the_defensible_boundary")
    if two:
        if pol not in POLICIES:
            errs.append(f"unresolved_across_the_defensible_boundary is one of {POLICIES}")
        if pol == "adjudicate" and ids[2] is None:
            errs.append("adjudicate needs adjudicator_id")
    elif design == "single_rater" and (ids[1] is not None or ids[2] is not None
                                        or pol is not None):
        errs.append("single_rater: second rater, adjudicator and policy stay null")
    named = [i for i in ids if i is not None]
    if len(set(named)) != len(named):
        errs.append("two roles have the same id")
    if d.get("every_rater_is_a_person") is not True:
        errs.append("every_rater_is_a_person must be true")
    if not isinstance(d.get("a_rater_has_seen_the_key_or_the_results_by_cell"), bool):
        errs.append("a_rater_has_seen_the_key_or_the_results_by_cell is true or false")
    ack = d.get("acknowledged") if isinstance(d.get("acknowledged"), dict) else {}
    if set(ack) != set(t["acknowledged"]) or any(v is not True for v in ack.values()):
        errs.append("every acknowledgement must be true")
    return errs


def preflight(decision_path: Path | None = None) -> dict:
    """Go / no-go from the committed records and the owner's decision. Reads; writes nothing."""
    P, M, K = _load("fp_protocol"), _load("fp_machine_dry_run"), _load("fp_packet_completion")
    decision_path = decision_path or REPO / OWNER_DECISION
    rows = []

    def row(i, what, problems, state=None):
        rows.append({"id": i, "what": what, "ok": not problems, "problems": list(problems),
                     **({"state": state} if state else {})})

    row("G1", "every issued file is the pinned one",
        P.pin_problems(json.loads((REPO / P.PIN).read_text())))
    row("G2", "the committed protocol manifest is of the instrument as it is",
        [] if _manifest()["protocol_sha256"] == P.protocol_sha256() else
        ["the protocol hash moved; run make fp-protocol and read what changed"])
    v = P.verify()
    row("G3", "the review's files are in a consistent order", v["errors"], v["state"])
    row("G4", "the machine dry run of D137 reads ok", M.verify_offline())
    st, probs = M.packet_receipt_status()
    row("G5", "both rater packets were built with real scan images and verified",
        probs if st == "present" else ["PACKET_RECEIPT.json is absent"], st)
    row("G6", "the packets' contents and archives were checked (D144)",
        K.live_problems() if (REPO / K.LIVE).is_file() else ["LIVE_PACKET_CHECKS.json is absent"])
    rec = json.loads((REPO / RECORD).read_text()) if (REPO / RECORD).is_file() else None
    row("G7", "the dry run of the return, the trail and the readings reads ok under this "
              "protocol and plan",
        ["EXECUTION_DRY_RUN.json is absent"] if rec is None else
        [m for m, bad in (("the record does not say ok", not rec.get("ok")),
                          ("it is of another protocol hash",
                           rec.get("protocol_sha256") != P.protocol_sha256()),
                          ("it is of another analysis plan",
                           rec.get("plan_sha256") != plan_sha256())) if bad])
    if not decision_path.is_file():
        row("G8", "the owner's decision is written and complete",
            [f"{OWNER_DECISION} is absent"], "awaiting_owner_decision")
    else:
        try:
            dp = decision_problems(json.loads(decision_path.read_text()))
        except json.JSONDecodeError:
            dp = ["the decision file is not JSON"]
        row("G8", "the owner's decision is written and complete", dp,
            "decided" if not dp else "decision_not_valid")
    records_ok = all(r["ok"] for r in rows[:-1])
    go = records_ok and rows[-1]["ok"]
    reason = None if go else ("a_record_is_wrong" if not records_ok else rows[-1]["state"])
    return {"schema": SCHEMA, "kind": "preflight", "decision": DECISION,
            "verdict": "go" if go else "no_go", "reason": reason, "rows": rows,
            "exit_code": 0 if go else 1 if not records_ok else 2,
            "says": ("go means a person may be handed a packet. It is not a verdict about any "
                     "claim, and no program starts the review.")}


# ---------------------------------------------------------------------------
# 5. the dry run
def _one_rater(root: Path, who: str, sheet: str, policy) -> tuple[Path, Path]:
    """A placeholder rater in a directory of its own: review, attestation, guesses."""
    P, R, B, M = (_load("fp_protocol"), _load("fp_review"), _load("fp_blinding_audit"),
                  _load("fp_machine_dry_run"))
    D = P.DRY_DATES
    v, g = root / "verdicts", root / "blinding"
    v.mkdir(parents=True)

    class S(type(M._scripted(who, policy))):
        def ask(self, prompt: str) -> str:
            if prompt.lstrip().startswith("notes") or "Model assistance" in prompt:
                return LABEL
            return super().ask(prompt)

    R.review(S(who), who, sheet, v, None, today=lambda: D["review"],
             now=lambda: D["review"] + "T00:00:00+00:00")
    R.attest(S(who), who, v, today=lambda: D["attest"])
    B.guess(S(who), who, v, g, today=lambda: D["attest"], recon=root / "reconciliation")
    return v, g


def _repack(archive: Path, out: Path, edit, auditor: str, rehash: bool = True) -> None:
    """A copy of a return with one thing changed. With `rehash` the manifest is brought in
    line, so the change is caught by what it is and not by a hash."""
    with tempfile.TemporaryDirectory(prefix="fp_repack_") as td:
        stage = Path(td)
        assert return_extract(archive, stage) is None
        edit(stage)
        files = {p.relative_to(stage).as_posix(): p.read_bytes()
                 for p in sorted(stage.rglob("*")) if p.is_file()}
        mp = RETURN_MANIFEST
        if rehash and mp in files:
            man = json.loads(files[mp])
            man["files"] = {k: _sha(v) for k, v in sorted(files.items()) if k != mp}
            files[mp] = _dump(man).encode()
        _tar(files, out)


def _edit_json(path: Path, fn) -> None:
    o = json.loads(path.read_text())
    fn(o)
    path.write_text(_dump(o))


def _edit_rows(path: Path, fn) -> None:
    with path.open(newline="") as f:
        rd = csv.DictReader(f)
        cols, rows = list(rd.fieldnames), list(rd)
    rows = fn(rows) or rows
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    path.write_text(buf.getvalue())


def _rename(stage: Path, old: str, new: str) -> None:
    """The same return under another rater id, consistently."""
    for p in sorted(stage.rglob("*")):
        if p.is_file() and old in p.name:
            p.write_text(p.read_text().replace(old, new))
            p.rename(p.with_name(p.name.replace(old, new)))
    _edit_json(stage / RETURN_MANIFEST, lambda m: m.update(auditor=new))


def import_attacks(t: Path, arch: dict[str, Path], shas: dict[str, str]) -> list[dict]:
    """Each way a return can be wrong, tried against an empty destination. `detected` means
    refused under the expected check and nothing put in place."""
    P, C = _load("fp_protocol"), _load("check_v22_fp_verdicts")
    a, b = P.DRY_A, P.DRY_B
    other = "0" * 64
    sheet, att = f"verdicts/{a}.csv", f"verdicts/{a}.attest.json"
    log, guess = f"verdicts/{a}.session.jsonl", f"blinding/{a}.origin_guess.csv"
    out: list[dict] = []
    n = [0]

    def attempt(what, expect, archive, *, role="first", auditor=a, sha=None, allow=True,
                prepare=None, as_repo=False):
        n[0] += 1
        dest = t / f"attack_{n[0]}"
        v, g, rc = dest / "verdicts", dest / "blinding", dest / "reconciliation"
        for d in (v, g, rc):
            d.mkdir(parents=True)
        if prepare:
            prepare(v, g, rc)
        before = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
        real = C.VERDICTS
        if as_repo:
            C.VERDICTS = v
        try:
            rep = return_import(archive, role, auditor, v, g, rc, sha256=sha,
                                allow_unverified_packet=allow)
        finally:
            C.VERDICTS = real
        after = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
        out.append({"id": f"X{n[0]:02d}", "what": what, "expected_check": expect,
                    "detected": (not rep["ok"] and after == before
                                 and any(x.startswith(expect) for x in rep["refused"]))})

    def changed(name, edit, rehash=True, auditor=a, src="first"):
        n_ = t / f"changed_{n[0] + 1}_{name}.tar"
        _repack(arch[src], n_, edit, auditor, rehash)
        return n_

    def raw(name, members):
        p = t / f"raw_{name}.tar"
        with tarfile.open(p, mode="w", format=tarfile.USTAR_FORMAT) as tf:
            for mname, kind in members:
                ti = tarfile.TarInfo(mname)
                ti.type = kind
                if kind == tarfile.SYMTYPE:
                    ti.linkname = "/etc/hostname"
                tf.addfile(ti, io.BytesIO(b"") if kind == tarfile.REGTYPE else None)
        return p

    notar = t / "not_a_tar.tar"
    notar.write_bytes(b"not a tar file\n")
    attempt("a file that is not a tar archive", "I01", notar)
    attempt("a member whose path leaves the return", "I01",
            raw("escape", [(f"{RETURN_ROOT}/../outside.csv", tarfile.REGTYPE)]))
    attempt("a member that is a link", "I01",
            raw("link", [(f"{RETURN_ROOT}/verdicts/{a}.csv", tarfile.SYMTYPE)]))
    attempt("the archive is not the one with the stated hash", "I02", arch["first"], sha=other)
    attempt("one more file in the return (the other rater's sheet)", "I01",
            changed("extra", lambda s: (s / f"verdicts/{b}.csv").write_bytes(
                (s / sheet).read_bytes())))
    attempt("a file left out of the return", "I01",
            changed("left_out", lambda s: (s / log).unlink()))
    attempt("a file changed after packing, the manifest as it was", "I04",
            changed("byte", lambda s: (s / log).write_bytes((s / log).read_bytes() + b"\n"),
                    rehash=False))
    attempt("a return made under another protocol hash", "I03",
            changed("protocol", lambda s: _edit_json(
                s / RETURN_MANIFEST, lambda m: m.update(protocol_sha256=other))))
    attempt("a return made under another issued pin", "I03",
            changed("pin", lambda s: _edit_json(
                s / RETURN_MANIFEST, lambda m: m.update(issued_pin_sha256=other))))
    attempt("the rater verified the other role's packet", "I03",
            changed("packet", lambda s: _edit_json(s / RETURN_MANIFEST, lambda m: m[
                "packet"].update(sha256_of_listing=_manifest()["packets"]["second"][
                    "sha256_of_listing"]))))
    attempt("no verified packet, and the coordinator did not allow that", "I03",
            changed("nopacket", lambda s: _edit_json(s / RETURN_MANIFEST, lambda m: m[
                "packet"].update(verified_by_the_rater=False, sha256_of_listing=None))),
            allow=False)
    attempt("a code that is not in the codebook", "I06",
            changed("code", lambda s: _edit_rows(
                s / sheet, lambda rows: rows[0].update(verdict="not_a_code"))))
    attempt("one character added to an issued claim", "I06",
            changed("claim", lambda s: _edit_rows(
                s / sheet, lambda rows: rows[0].update(detail=rows[0]["detail"] + "x"))))
    attempt("two rows exchanged", "I06",
            changed("order", lambda s: _edit_rows(
                s / sheet, lambda rows: [rows[1], rows[0], *rows[2:]])))
    attempt("an attestation that is not signed", "I06",
            changed("unsigned", lambda s: _edit_json(
                s / att, lambda o: o.update(signed_on=None))))
    attempt("an attestation dated before the last verdict", "I07",
            changed("early", lambda s: _edit_json(
                s / att, lambda o: o.update(signed_on="1999-12-31"))))
    attempt("a judged item without an event in the session log", "I08",
            changed("event", lambda s: (s / log).write_text(
                "".join((s / log).read_text().splitlines(keepends=True)[1:]))))
    attempt("a session event that says another view was shown", "I08",
            changed("view", lambda s: (s / log).write_text("".join(
                json.dumps({**json.loads(x), **({"claim_view": "as_issued"} if k == 0 else {})},
                           sort_keys=True) + "\n"
                for k, x in enumerate((s / log).read_text().splitlines())))))
    attempt("a judged item without an origin guess", "I09",
            changed("noguess", lambda s: _edit_rows(s / guess, lambda rows: rows[1:])))
    attempt("an origin guess that is none of the three answers", "I09",
            changed("badguess", lambda s: _edit_rows(
                s / guess, lambda rows: rows[0].update(origin_guess="certainly_a_model"))))
    attempt("the second rater's return imported as the first rater's", "I03", arch["second"],
            auditor=b)
    attempt("a return imported under another rater's id", "I01", arch["first"], auditor=b)
    attempt("a return under an id that names a model", "I05",
            changed("model", lambda s: _rename(s, a, "gpt_rater")), auditor="gpt_rater")
    attempt("a dry-run id, the destination taken to be the repository's", "I05", arch["first"],
            as_repo=True)
    attempt("the rater's sheet is already in place", "I10", arch["first"],
            prepare=lambda v, g, rc: (v / f"{a}.csv").write_text("already here\n"))
    attempt("a lock that names the rater exists", "I10", arch["first"],
            prepare=lambda v, g, rc: (rc / f"{a}__{b}.lock.json").write_text("{}\n"))
    attempt("a closure that names the rater exists", "I10", arch["first"],
            prepare=lambda v, g, rc: (rc / f"{a}.closure.json").write_text("{}\n"))
    return out


def reading_controls(sample: dict, cells: list[str]) -> list[dict]:
    """The readings on codes whose outcome is forced. Placeholder dicts in memory."""
    C, A, P = _load("check_v22_fp_verdicts"), _load("build_v22_fp_audit"), _load("fp_protocol")
    issued = C.issued_sheets()
    prim, rel = issued["primary"]["order"], issued["reliability"]["order"]
    order = {"first": prim, "second": rel}
    ok = {c: flag for c, (_m, flag) in A.VERDICTS_CODEBOOK.items()}
    yes = next(c for c in C.CODES if ok[c])
    no = next(c for c in C.CODES if not ok[c] and c != "undecidable")
    h = {i: C.CODES[P._pick(P.DRY_A, i, len(C.CODES))] for i in prim}
    out = []

    def add(i, what, holds):
        out.append({"id": i, "what": what, "as_expected": bool(holds)})

    def eq(x, y):
        return all(x[c] == y[c] for c in cells)

    def le(x, y):
        return all(x[c] is None or y[c] is None or x[c] <= y[c] + 1e-12 for c in cells)

    r = readings(h, {i: h[i] for i in rel}, {}, order, sample, cells)
    add("R01", "the second rater repeats the first: both bounds, the resolved and the "
               "second-rater reading equal the filed one",
        all(eq(r[k], r["filed"]) for k in ("A2_lower", "A2_upper", "A3_resolved",
                                           "A4_second_rater")))
    r = readings({i: no for i in prim}, {i: yes for i in rel}, {i: yes for i in rel}, order,
                 sample, cells)
    covered = [c for c in cells if r["filed"][c] is not None]
    add("R02", "the first says not defensible everywhere, the second defensible: the lower "
               "bound is the filed share (0), the upper is above it in every cell with a "
               "shared item, and the resolved and second-rater readings equal the upper",
        covered and all(r["filed"][c] == 0 for c in covered) and eq(r["A2_lower"], r["filed"])
        and le(r["filed"], r["A2_upper"]) and any(r["A2_upper"][c] > 0 for c in covered)
        and eq(r["A3_resolved"], r["A2_upper"]) and eq(r["A4_second_rater"], r["A2_upper"]))
    r = readings({i: "undecidable" for i in prim}, None, {}, order, sample, cells)
    add("R03", "every item `undecidable`: the filed share is 0 and the A1 reading is 1 in "
               "every cell, and one rater gives no bound, no resolved and no second reading",
        all(r["filed"][c] == 0 and r["A1_undecidable_as_defensible"][c] == 1 for c in covered)
        and not ({"A2_lower", "A2_upper", "A3_resolved", "A4_second_rater"} & set(r)))
    b = {i: C.CODES[P._pick(P.DRY_B, i, len(C.CODES))] for i in rel}
    r = readings(h, b, {}, order, sample, cells)
    add("R04", "hash codes for both: lower <= filed <= upper <= upper with A1 in every cell",
        le(r["A2_lower"], r["filed"]) and le(r["filed"], r["A2_upper"])
        and le(r["A2_upper"], r["A2_upper_with_A1"])
        and le(r["filed"], r["A1_undecidable_as_defensible"]))
    half = len(prim) // 2
    planted = {i: (yes if k < half else no) for k, i in enumerate(prim)}
    p = position_p(prim, planted, sample)
    add("R05", "defensible in the first half of the sheet and not in the second: the "
               "position p is at its smallest possible value", p == round(1 / (1 + N_PERM), 4))
    add("R06", "one code everywhere: no position p is given",
        position_p(prim, {i: yes for i in prim}, sample) is None)
    r = readings(planted, None, {}, order, sample, cells)["A5_position"]["first"]
    add("R07", "the same planted sheet: the first half reads 1 and the second 0 in every "
               "cell either half covers",
        all(v in (None, 1) for v in r["first_half"].values())
        and all(v in (None, 0) for v in r["second_half"].values())
        and any(v == 1 for v in r["first_half"].values())
        and any(v == 0 for v in r["second_half"].values()))
    return out


def _repo_listing() -> list[str]:
    return sorted(p.relative_to(FP).as_posix() for d in ("verdicts", "reconciliation", "blinding")
                  for p in (FP / d).rglob("*") if p.is_file())


def dry_run() -> dict:
    P, R, C, M = (_load("fp_protocol"), _load("fp_review"), _load("check_v22_fp_verdicts"),
                  _load("fp_machine_dry_run"))
    A = _load("build_v22_fp_audit")
    a, b, third = P.DRY_A, P.DRY_B, P.DRY_C
    D = P.DRY_DATES
    pols = M._policies()["mixed"]
    before = _repo_listing()
    stages: list[dict] = []

    def stage(i, what, holds):
        stages.append({"id": i, "what": what, "ok": bool(holds)})

    with tempfile.TemporaryDirectory(prefix="fp_execution_") as td:
        t = Path(td)
        # each rater on a machine of its own
        va, ga = _one_rater(t / "rater_first", a, "primary", pols["a"])
        vb, gb = _one_rater(t / "rater_second", b, "reliability", pols["b"])
        stage("E01", "each placeholder rater works in a directory that holds no file of the "
                     "other",
              not list((t / "rater_first").rglob(f"*{b}*"))
              and not list((t / "rater_second").rglob(f"*{a}*")))
        man = _manifest()["packets"]
        arch, shas = {}, {}
        for role, who, v, g in (("first", a, va, ga), ("second", b, vb, gb)):
            arch[role] = t / f"{role}.tar"
            rep = return_pack(who, role, v, g, arch[role], packet_report={
                "ok": True, "sha256_of_listing": man[role]["sha256_of_listing"]})
            shas[role] = rep["sha256"]
        again = t / "again.tar"
        return_pack(a, "first", va, ga, again, packet_report={
            "ok": True, "sha256_of_listing": man["first"]["sha256_of_listing"]})
        stage("E02", "a return is one archive whose bytes depend on its files only (packed "
                     "twice, the same hash)", _sha_file(again) == shas["first"])
        stage("E03", "packing refuses a sheet the import would refuse (an unsigned "
                     "attestation)", _pack_refuses(t, a, va, ga))

        attacks = import_attacks(t, arch, shas)

        co = t / "coordinator"
        v, g, rc = co / "verdicts", co / "blinding", co / "reconciliation"
        imports = {role: return_import(arch[role], role, who, v, g, rc, sha256=shas[role])
                   for role, who in (("first", a), ("second", b))}
        stage("E04", "both returns are accepted, and every file in place has the rater's bytes",
              all(r["ok"] for r in imports.values())
              and all(_sha_file(co / n) == _sha_file(src / n) for who, src in
                      ((a, t / "rater_first"), (b, t / "rater_second"))
                      for n in return_names(who)))
        stage("E05", "a second import of an accepted return is refused (I10)",
              any(x.startswith("I10") for x in return_import(
                  arch["first"], "first", a, v, g, rc)["refused"]))
        for _role in imports:
            trail_record(v, g, rc, "IMPORT", a, b, D["attest"], LABEL)
        rep = C.check_dir(v)
        trail_record(v, g, rc, "S09", a, b, D["attest"], LABEL)
        stage("E06", "the intake check finds no error in the imported sheets",
              rep["n_errors"] == 0 and rep["n_files"] == 2)
        R.recon_lock(v, a, b, rc, today=lambda: D["lock"], guess_dir=g)
        trail_record(v, g, rc, "S10", a, b, D["lock"], LABEL)
        stage("E07", "after the lock the same return is refused (I10)",
              any("lock" in x for x in return_import(
                  arch["second"], "second", b, t / "nowhere", t / "nowhere", rc)["refused"]))
        ws = R.recon_open(v, a, b, rc, g)
        trail_record(v, g, rc, "S11", a, b, D["lock"], LABEL)
        ok = {c: flag for c, (_m, flag) in A.VERDICTS_CODEBOOK.items()}
        with ws.open(newline="") as f:
            rows = list(csv.DictReader(f))
        across = [k for k, r in enumerate(rows) if ok[r["verdict_a"]] != ok[r["verdict_b"]]]
        within = [k for k in range(len(rows)) if k not in across]
        blank = ws.read_bytes()

        def fill(skip: set[int], by_third: set[int]):
            ws.write_bytes(blank)

            def edit(rows_):
                for k, r in enumerate(rows_):
                    if k in skip:
                        continue
                    r.update(resolved_verdict=r["verdict_a"] if k % 2 == 0 else r["verdict_b"],
                             resolved_by=third if k in by_third else f"{a}+{b}",
                             resolved_on=D["resolve"], resolution_notes=LABEL)
            _edit_rows(ws, edit)

        stage("E08", "the placeholder sheets disagree across the defensible boundary on some "
                     "items and within it on others, so both kinds are exercised",
              bool(across) and bool(within))
        fill({across[0]}, set())
        adj = adjudication(v, g, rc, a, b, "adjudicate", third)
        adj_leave = adjudication(v, g, rc, a, b, "leave", third)
        stage("E09", "one disagreement across the boundary left open: `adjudicate` stops, "
                     "`leave` does not, and both count it",
              not adj["ok"] and adj_leave["ok"]
              and adj["n_unresolved_across_the_defensible_boundary"] == 1
              and adj_leave["n_unresolved"] == 1
              and adj["n_across_the_defensible_boundary"] == len(across)
              and adj["n_disagreements"] == len(rows))
        fill({within[0]}, set(across))
        adj = adjudication(v, g, rc, a, b, "adjudicate", third)
        stage("E10", "a disagreement within the boundary left open does not stop "
                     "`adjudicate`; the ones across it, settled by the third person, are "
                     "counted as such",
              adj["ok"] and adj["n_unresolved"] == 1
              and adj["n_unresolved_across_the_defensible_boundary"] == 0
              and adj["n_resolved_by_a_third_person"] == len(across))
        stage("E11", "a resolution by a third person who is not the adjudicator the owner "
                     "named is an error",
              not adjudication(v, g, rc, a, b, "adjudicate", "someone_else")["ok"])
        fill(set(), set(across))
        rr = R.recon_check(v, a, b, rc, g)
        (rc / f"{a}__{b}.reconciliation.json").write_text(R._dump(rr))
        trail_record(v, g, rc, "S12", a, b, D["resolve"], LABEL)
        stage("E12", "the reconciliation check of D082 finds no error in the worksheet",
              not rr["errors"] and rr["n_unresolved"] == 0)

        refused_before = M_refused(lambda: sensitivity(v, g, rc, a, b))
        P.close(v, a, b, rc, g, today=lambda: D["close"])
        trail_record(v, g, rc, "S13", a, b, D["close"], LABEL)
        anchor = trail_seal(rc, a, b, LABEL)
        stage("E13", "the review closes, the trail is sealed against the closure, and the "
                     "trail verifies", trail_verify(v, g, rc, a, b, LABEL) == [])
        entries = M.trail_read(rc / TRAIL_NAME)
        trail = {"n_entries": len(entries), "steps": [e["step"] for e in entries],
                 "every_entry_carries_the_dry_run_label": all(e["label"] == LABEL
                                                              for e in entries),
                 "controls": trail_controls(t, co, a, b, anchor)}

        sample, cells = read_key()
        sens = sensitivity(v, g, rc, a, b)
        sh = sens["share_defensible_by_cell"]
        stage("E14", "the readings are refused before the closure and computed after it, "
                     "for every cell of the key, under the committed plan",
              refused_before and sorted(sh["filed"]) == cells
              and sens["plan_sha256"] == plan_sha256()
              and {"A1_undecidable_as_defensible", "A2_lower", "A2_upper", "A2_upper_with_A1",
                   "A3_resolved", "A4_second_rater", "A5_position"} <= set(sh))
        (v / f"{a}.session.jsonl").write_bytes((v / f"{a}.session.jsonl").read_bytes() + b"\n")
        stage("E15", "the readings are refused once a file changed after the closure",
              M_refused(lambda: sensitivity(v, g, rc, a, b)))
        controls = reading_controls(sample, cells)
        n_files = sum(1 for p in t.rglob("*") if p.is_file())
    stage("E16", "the repository's verdict, reconciliation and guess directories are as "
                 "they were, and `verify` says not_started",
          _repo_listing() == before and P.verify()["state"] == "not_started")
    rec = {
        "schema": SCHEMA, "kind": "execution_dry_run", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("the return, the trail, the adjudication count and the plan's readings, run "
                 "by a program on placeholder codes with each rater in a directory of its "
                 "own; says nothing about any claim or arm"),
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": _pin_sha(),
        "plan_sha256": plan_sha256(), "label_on_every_filled_row": LABEL,
        "placeholder_ids": [a, b, third], "pattern": "mixed (D137): " + pols["what"],
        "packet_check_in_the_returns": ("supplied by the dry run as the digest the protocol "
                                        "manifest expects; no packet was built here (the "
                                        "packets with real scan images are D144's record)"),
        "written_in": "a temporary directory, deleted", "n_files_written_there": n_files,
        "stages": stages, "import_attacks": attacks, "trail": trail,
        "reading_controls": controls,
        "holds_a_code_or_an_item": False,
    }
    rec["ok"] = (all(s["ok"] for s in stages) and all(x["detected"] for x in attacks)
                 and all(x["detected"] for x in trail["controls"])
                 and trail["every_entry_carries_the_dry_run_label"]
                 and all(x["as_expected"] for x in controls))
    return rec


def M_refused(fn) -> bool:
    try:
        fn()
    except SystemExit:
        return True
    return False


def _pack_refuses(t: Path, a: str, va: Path, ga: Path) -> bool:
    d = t / "pack_refusal"
    shutil.copytree(va, d / "verdicts")
    shutil.copytree(ga, d / "blinding")
    _edit_json(d / "verdicts" / f"{a}.attest.json", lambda o: o.update(signed_on=None))
    out = t / "pack_refusal.tar"
    return M_refused(lambda: return_pack(a, "first", d / "verdicts", d / "blinding", out)) \
        and not out.exists()


def trail_controls(t: Path, co: Path, a: str, b: str, anchor: Path) -> list[dict]:
    """Each alteration on a copy of the closed, sealed review; `detected` means trail-verify
    names a problem there and none on the untouched copy."""
    M, P = _load("fp_machine_dry_run"), _load("fp_protocol")
    out = []

    def on_copy(i, what, alter, label=LABEL):
        c = t / f"trail_{i}"
        shutil.copytree(co, c)
        v, g, rc = c / "verdicts", c / "blinding", c / "reconciliation"
        clean = trail_verify(v, g, rc, a, b, LABEL) == []
        extra = alter(v, g, rc)
        out.append({"id": i, "what": what,
                    "detected": clean and bool(extra or trail_verify(v, g, rc, a, b, label))})

    def cut(v, g, rc):
        p = rc / TRAIL_NAME
        p.write_text("".join(p.read_text().splitlines(keepends=True)[:-1]))

    def rewrite(v, g, rc):
        p = rc / TRAIL_NAME
        es = M.trail_read(p)
        p.unlink()
        for e in es:
            M.trail_append(p, trail_genesis(LABEL), e["step"], e["role"], e["action"],
                           "2000-02-01", {}, [], label=LABEL)

    def closure_edit(v, g, rc):
        p = rc / P._closure_name(a, b)
        _edit_json(p, lambda o: o.update(closed_on="2000-01-06"))

    on_copy("T01", "a rater's sheet changed after the closure",
            lambda v, g, rc: (v / f"{a}.csv").write_bytes((v / f"{a}.csv").read_bytes() + b"\n"))
    on_copy("T02", "the last entry cut off the trail", cut)
    on_copy("T03", "the trail rewritten whole with every hash recomputed", rewrite)
    on_copy("T04", "the closure edited after the seal", closure_edit)
    on_copy("T05", "the anchor removed from a closed review",
            lambda v, g, rc: (rc / anchor.name).unlink())
    on_copy("T06", "the trail read as a real review's (another starting hash)",
            lambda v, g, rc: None, label=TRAIL_LABEL)
    on_copy("T07", "a second seal is refused",
            lambda v, g, rc: M_refused(lambda: trail_seal(rc, a, b, LABEL)))
    on_copy("T08", "an entry appended after the seal",
            lambda v, g, rc: trail_record(v, g, rc, "S14", a, b, "2000-01-06", LABEL) and None)
    return out


# ---------------------------------------------------------------------------
# pages
def _yes(v, bad="NO") -> str:
    return "yes" if v else bad


def record_md(rec: dict) -> str:
    L = [f"# The return, the trail and the readings on placeholder codes ({DECISION})", "",
         (f"Written by `{SCRIPT}`; do not edit. A program ran every step below on placeholder "
         "codes in a temporary directory, each rater in a directory of its own. It holds no "
         "verdict, no guess and no result about any arm; nobody has judged anything."), "",
         f"- result: {'ok' if rec['ok'] else 'FAIL'}",
         f"- protocol hash: `{rec['protocol_sha256']}`",
         f"- analysis plan: `{rec['plan_sha256']}` (`{PLAN}`)",
         f"- pattern of the placeholder codes: {rec['pattern']}",
         f"- the packet check inside a return: {rec['packet_check_in_the_returns']}", "",
         "## Stages", "", "| | stage | |", "|---|---|---|"]
    L += [f"| {s['id']} | {s['what']} | {'ok' if s['ok'] else 'FAIL'} |" for s in rec["stages"]]
    at = rec["import_attacks"]
    L += ["", "## A return that must be refused", "",
          ("Each is tried against an empty destination. Refused means: under the check named, "
          "and nothing was put in place. "
          f"Refused: {sum(x['detected'] for x in at)} of {len(at)}."), "",
          "| | the return | check | refused |", "|---|---|---|---|"]
    L += [f"| {x['id']} | {x['what']} | {x['expected_check']} | {_yes(x['detected'])} |"
          for x in at]
    tr = rec["trail"]
    L += ["", "## The trail of a review", "",
          f"- entries: {tr['n_entries']}; steps: {', '.join(tr['steps'])}",
          (f"- every entry carries the dry-run label: "
          f"{_yes(tr['every_entry_carries_the_dry_run_label'])}"), "",
          "| | on a copy of the closed and sealed review | reported |", "|---|---|---|"]
    L += [f"| {x['id']} | {x['what']} | {_yes(x['detected'])} |" for x in tr["controls"]]
    L += ["", "## The plan's readings on codes whose outcome is forced", "",
          "| | codes | as expected |", "|---|---|---|"]
    L += [f"| {x['id']} | {x['what']} | {_yes(x['as_expected'])} |"
          for x in rec["reading_controls"]]
    L += ["", "## Limits", "",
          "- The codes are functions of an item id. Nothing here is evidence about a claim.",
          ("- No packet was built: a return's statement that the rater verified a packet is "
          "the rater's, carried in the manifest. The import checks that the digest stated is "
          "the role's; it cannot check that the rater read only the packet."),
          ("- A return shows the files are the ones the rater packed. It does not show who "
          "filled them; that is the attestation."),
          ("- The trail and its anchor are tamper-evident only against a copy kept elsewhere "
          "(the commit that holds the anchor)."),
          ("- The return, the trail, the adjudication count and the readings are not steps of "
          "the protocol of D116: no handout names them and the protocol hash is unchanged. "
          "Making them steps needs its own entry."),
          ("- The readings were run on one pattern of placeholder codes and on forced "
          "patterns. How they behave on a person's codes is not known."), ""]
    return "\n".join(L)


def owner_packet_md(plan: dict, rec: dict) -> str:
    P = _load("fp_protocol")
    man = _manifest()
    pk = man["packets"]
    v = P.verify()
    t = decision_template()
    pos = plan["position"]
    L = [f"# The false-positive hand review: what the owner decides and does ({DECISION})", "",
         (f"Generated by `{SCRIPT}`; do not edit. Nobody has judged anything. This page asks "
         "for a decision and lists the steps; it gives no rule for judging "
         "(`docs/FP_AUDIT_REVIEWER.md`) and it is not a step of the protocol of D116."), "",
         "## Where it stands", "",
         (f"- state of the review, from the files: `{v['state']}`; estimate: "
         f"`{v['estimate_hand_audit_status']}`"),
         f"- protocol hash: `{man['protocol_sha256']}`",
         (f"- machine side: both packets built with real scan images and checked (D137, D144); "
         f"the dry run of this page's tools: {'ok' if rec['ok'] else 'FAIL'} "
         f"(`{RECORD_MD}`)"),
         "- what is missing is people. No program can supply that, and none here tries.", "",
         "## What is asked of people", "",
         "| role | sheet | items to judge | pages in the packet | scan images |",
         "|---|---|---:|---:|---:|"]
    L += [f"| {r} | {pk[r]['sheet']} | {pk[r]['n_pages']} | {pk[r]['n_pages']} | "
          f"{pk[r]['n_scan_images']} |" for r in ("first", "second")]
    L += ["", ("The second rater's items are a subset of the first rater's. An adjudicator is "
          "needed only for disagreements. How long an item takes is not known: nobody has "
          "judged one, and no figure is given here."), "",
          "## The decision", "",
          (f"Copy `{TEMPLATE}` to `{OWNER_DECISION}` and replace every null. "
          "The file is the owner's; no program writes it."), "",
          "| field | choice |", "|---|---|",
          ("| `design` | `two_raters` (an agreement statistic exists) or `single_rater` (none; "
          "the report says so) |"),
          ("| `first_rater_id`, `second_rater_id`, `adjudicator_id` | pseudonyms; they become "
          "file names |"),
          "| `unresolved_across_the_defensible_boundary` | `adjudicate`: "
          + plan["adjudication"]["adjudicate"] + ". `leave`: "
          + plan["adjudication"]["leave"] + " |",
          "| `every_rater_is_a_person` | true, or the review does not start |",
          "| `a_rater_has_seen_the_key_or_the_results_by_cell` | true is allowed and reported |",
          "| `acknowledged` | " + "; ".join(f"`{k}`" for k in t["acknowledged"]) + " |", "",
          "```bash", (f"uv run python {SCRIPT} preflight   # exit 0 go, 2 no_go, 1 a record "
          "is wrong"), "```", "",
          "`go` means a person may be handed a packet. It is not a verdict about any claim.",
          "", "## The steps, in order", "",
          ("The protocol's steps are S01 to S14 (`results/v22/fp_audit/protocol/README.md`); "
          "each person's are on their handout. Beside them, for the coordinator:"), "",
          "| when | command | what it does |", "|---|---|---|",
          "| before S01 | `preflight` | the committed records and this decision, read together |",
          ("| after S02 | `scripts/fp_packet_completion.py archive` (D144) | one file per "
          "packet to hand over, with its hash |"),
          ("| after S08, a rater on another machine | `return-pack --auditor <id> --role "
          "<role> --packet <dir> --out <file>` | the rater's four files in one archive; "
          "refuses what the import would refuse |"),
          ("| before S09 | `return-import --archive <file> --role <role> --auditor <id> "
          "--sha256 <hash>` | puts the files in place only if nothing is refused; never "
          "overwrites; refused after a lock |"),
          ("| after each of S09 to S13 | `trail-record --step <S..> --a <id> [--b <id2>]` | one "
          "line with the hash of every file of the review |"),
          ("| after S11, with `adjudicate` | `adjudication --a <id> --b <id2>` | counts; exits "
          "1 while a disagreement across the boundary is open |"),
          ("| after S13 | `trail-seal --a <id> [--b <id2>]`, then commit | the anchor the "
          "trail is verified against |"),
          ("| after S14 | `sensitivity --a <id> [--b <id2>]` | the plan's readings; refused "
          "before a closure |"), "",
          ("Two raters who share one checkout need no return; the import exists for the case "
          "where they do not, which keeps each from the other's files."), "",
          "## What was fixed before any verdict", "",
          f"`{PLAN}` (hash `{rec['plan_sha256']}`), post hoc and exploratory:", ""]
    L += [f"- **{k}**: {txt}" for k, txt in plan["readings"].items()]
    L += [f"- **reporting rule**: {plan['reporting_rule']}", "",
          "## The order of the items", "",
          (f"{pos['what_is_known']} The smallest p is {pos['smallest_p']}; adjusted for the "
          "number of columns tested (Holm) it is "
          f"{pos['smallest_p_holm_adjusted_over_the_columns_tested']}. The order is not "
          "redrawn. Reading A5 is computed whatever these say."), "",
          "## What stops the review", "",
          "- an issued file that differs from the pin, or a world that does not reproduce;",
          "- a packet that does not verify in the rater's hands;",
          ("- a return that is refused: the rater corrects with `review --item <n>` and packs "
          "again; nobody edits a file by hand;"),
          ("- a rater who turns out to be a program or to have had a model judge: the sheet "
          "is not filed."), "",
          "## What the result can say", "",
          ("A share of the sampled false positives that a person found defensible, per "
          "experimental cell, with the ranges above. It is post hoc. It moves no registered "
          "result. A paper sentence from it needs a dated entry in `docs/DECISIONS.md`."), ""]
    return "\n".join(L)


def readme_md(rec: dict) -> str:
    return "\n".join([
        f"# Before a person starts: return, trail, plan, owner's packet ({DECISION})", "",
        (f"Generated by `{SCRIPT}`. Nobody has judged anything; this directory holds no "
        "verdict, no guess and no reviewer's file."), "",
        "| file | what |", "|---|---|",
        "| `OWNER_PACKET.md` | what the owner decides and does, on one page |",
        "| `OWNER_DECISION.template.json` | the decision file with every answer null |",
        ("| `OWNER_DECISION.json` | absent until the owner writes it; `preflight` is `no_go` "
        "until then |"),
        ("| `ANALYSIS_PLAN.json` | how `undecidable`, disagreements, resolutions and item "
        "position are read; written before any verdict |"),
        ("| `EXECUTION_DRY_RUN.json`, `.md` | every tool of this directory run on placeholder "
        "codes, with a control per refusal |"),
        "| `SENSITIVITY.json` | absent until a review is closed |", "",
        (f"Dry run: {'ok' if rec['ok'] else 'FAIL'}. Analysis plan hash: "
        f"`{rec['plan_sha256']}`."), "",
        "Nothing here is a step of the protocol of D116 and the protocol hash is unchanged.",
        ""])


def files() -> tuple[dict[str, str], dict]:
    plan, rec = analysis_plan(), dry_run()
    return {PLAN: _dump(plan), RECORD: _dump(rec), RECORD_MD: record_md(rec),
            TEMPLATE: _dump(decision_template()), PACKET: owner_packet_md(plan, rec),
            README: readme_md(rec)}, rec


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    """No file of this directory holds an item id or an evidence sheet name; none but the
    plan (which states the codebook) holds a code other than `undecidable`, the word the
    plan's readings are about."""
    C = _load("check_v22_fp_verdicts")
    ids = C.issued_sheets()["primary"]["order"]
    names = {p.name for p in (FP / "evidence" / "sheets").iterdir()}
    d = REPO / OUT_DIR
    if texts is None:
        texts = {f"{OUT_DIR}/{q.name}": q.read_text() for q in sorted(d.iterdir())} \
            if d.is_dir() else {}
    errs = []
    codes = [c for c in C.CODES if c != "undecidable"]      # the plan's pages name that one
    for rel, text in texts.items():
        if rel not in (PLAN, OWNER_DECISION) and any(c in text for c in codes):
            errs.append(f"{rel} holds a code of the codebook")
        if any(i in text for i in ids) or any(n in text for n in names):
            errs.append(f"{rel} holds an item id or names an evidence sheet")
    return errs


# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    C, R = _load("check_v22_fp_verdicts"), _load("fp_review")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="run", choices=[
        "run", "preflight", "return-pack", "return-import", "trail-record", "trail-seal",
        "trail-verify", "adjudication", "sensitivity"])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed file differs")
    ap.add_argument("--auditor")
    ap.add_argument("--role")
    ap.add_argument("--a")
    ap.add_argument("--b")
    ap.add_argument("--step")
    ap.add_argument("--packet", type=Path)
    ap.add_argument("--archive", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--sha256")
    ap.add_argument("--allow-unverified-packet", action="store_true")
    ap.add_argument("--verdicts", type=Path, default=C.VERDICTS)
    ap.add_argument("--guesses", type=Path, default=R.GUESS_DIR)
    ap.add_argument("--recon", type=Path, default=R.RECON_DIR)
    x = ap.parse_args(argv)
    in_repo = x.verdicts.resolve() == C.VERDICTS.resolve()

    def need(*names):
        missing = [n for n in names if getattr(x, n.replace("-", "_")) is None]
        if missing:
            raise SystemExit(f"{x.cmd} needs " + ", ".join(f"--{n}" for n in missing))

    def person(*ids):
        for i in filter(None, ids):
            if C.looks_like_a_model(i) or (in_repo and i.startswith(C.REHEARSAL_PREFIXES)):
                raise SystemExit(f"{i!r} names a model, a program or a dry run; the review "
                                 "is a person's (AGENTS.md rule 7)")

    if x.cmd == "run":
        fs, rec = files()
        bad = not rec["ok"] or bool(leaks(fs))
        for e in leaks(fs):
            print(e)
        stale = [p for p, text in fs.items()
                 if not (REPO / p).is_file() or (REPO / p).read_text() != text]
        if x.check:
            for p in stale:
                print(f"stale: {p}")
            print("fp execution: " + ("FAIL" if stale or bad else "ok"))
            return 1 if stale or bad else 0
        if bad:
            print("fp execution: FAIL; nothing written")
            return 1
        for p, text in fs.items():
            (REPO / p).parent.mkdir(parents=True, exist_ok=True)
            (REPO / p).write_text(text)
        print(f"fp execution: wrote {len(fs)} files ({len(stale)} changed) under {OUT_DIR}")
        return 0
    if x.cmd == "preflight":
        rep = preflight()
        print(_dump(rep), end="")
        print(f"fp execution preflight: {rep['verdict']}"
              + (f" ({rep['reason']})" if rep["reason"] else ""))
        return rep["exit_code"]
    if x.cmd == "return-pack":
        need("auditor", "role", "out")
        person(x.auditor)
        if x.packet is None and not x.allow_unverified_packet:
            raise SystemExit("return-pack needs --packet <the packet you judged from>, or "
                             "--allow-unverified-packet, which the return then states")
        print(_dump(return_pack(x.auditor, x.role, x.verdicts, x.guesses, x.out, x.packet)),
              end="")
        return 0
    if x.cmd == "return-import":
        need("auditor", "role", "archive")
        person(x.auditor)
        rep = return_import(x.archive, x.role, x.auditor, x.verdicts, x.guesses, x.recon,
                            x.sha256, x.allow_unverified_packet)
        print(_dump(rep), end="")
        return 0 if rep["ok"] else 1
    need("a")
    person(x.a, x.b)
    today = dt.date.today().isoformat()
    if x.cmd == "trail-record":
        need("step")
        e = trail_record(x.verdicts, x.guesses, x.recon, x.step, x.a, x.b, today)
        print(f"trail entry {e['seq']} ({e['step']}): {e['entry_sha256']}")
        return 0
    if x.cmd == "trail-seal":
        print(f"wrote {trail_seal(x.recon, x.a, x.b)}; commit it with the closure")
        return 0
    if x.cmd == "trail-verify":
        errs = trail_verify(x.verdicts, x.guesses, x.recon, x.a, x.b)
        for e in errs:
            print(e)
        print("fp trail: " + ("FAIL" if errs else "ok"))
        return 1 if errs else 0
    dp = REPO / OWNER_DECISION
    owner = json.loads(dp.read_text()) if dp.is_file() else None
    if x.cmd == "adjudication":
        need("b")
        if owner is None or decision_problems(owner):
            raise SystemExit(f"{OWNER_DECISION} is absent or not valid: the policy is the "
                             "owner's")
        rep = adjudication(x.verdicts, x.guesses, x.recon, x.a, x.b,
                           owner["unresolved_across_the_defensible_boundary"],
                           owner["adjudicator_id"])
        print(_dump(rep), end="")
        return 0 if rep["ok"] else 1
    rep = sensitivity(x.verdicts, x.guesses, x.recon, x.a, x.b)
    if in_repo:
        (REPO / SENSITIVITY).write_text(_dump(rep))
        print(f"wrote {SENSITIVITY}")
    else:
        print(_dump(rep), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
