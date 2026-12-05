"""POST HOC (D223): machine-readable completion semantics of `step_failed` ledger rows.

    uv run python scripts/closure_step_semantics.py write --wave w15   # render the migration artifact
    uv run python scripts/closure_step_semantics.py check --wave w15   # the artifact is this rendering
    uv run python scripts/closure_step_semantics.py print --wave w15   # the reading, nothing written

The wave-15 verifier's non-blocking finding 3: the two stopped-early local-receipt rows of
`results/ci/walks/w15.jsonl` are bare `step_failed` rows, so a reader of the ledger alone
could mistake them for completed red validation runs. The ledger is append-only and the
closed outcome is hash-named; neither is rewritten here.

This reader migrates old rows in memory instead. For every `step_failed` row it re-reads
the evidence the row names and derives the same `completion_evidence` value that
`results/ci/closure_fixedpoint.py` now writes into new rows:

  - `red_receipt_evidence` is the only value that is positive evidence of a completed red
    validation run: the failed command left a local receipt whose bytes read as red;
  - `no_receipt_evidence` means the row names no local-receipt bytes at all. It does not
    prove why the command stopped, but it is not a completed-red receipt row;
  - `receipt_evidence_not_read_red`, `unparseable_receipt_evidence` and
    `receipt_evidence_unavailable` are likewise not positive completed-red evidence;
  - `not_a_receipt_step` is used for the other steps of the order.

A row written after the repair carries its own `completion_evidence` field. That field is
an explanatory claim, never the authority: when the evidence bytes are available this
script recomputes the value and a contradiction is a problem; when they are unavailable the
claim is marked unverified and positive completed-red evidence is still false. A bare
`step_failed` event, an exit code, or a hand-written field is never enough for the reader
to say `completed_red`.

`write` refuses when the ledger is malformed, the evidence copies do not have the bytes the
rows name, or a row contradicts its evidence. The JSON artifact is the machine-readable
migration; the Markdown artifact is only a rendering of it. No receipt, frozen file,
registered result, ledger row or closing outcome is changed.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D223"
SCHEMA = "malha-closure-step-semantics/1"
DEFAULT_WAVE = "w15"
UNAVAILABLE = "receipt_evidence_unavailable"
OK, FAILED, REFUSED = 0, 1, 2


def load_fx(root: Path = ROOT):
    key = "_malha_closure_fixedpoint_for_step_semantics"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, root / "results/ci/closure_fixedpoint.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


fx = load_fx()
VALUES = (*fx.COMPLETION_EVIDENCE, UNAVAILABLE)


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def out_json(wave: str) -> str:
    return f"results/closure_semantics/{wave}_step_failed_semantics.json"


def out_md(wave: str) -> str:
    return f"results/closure_semantics/{wave}_step_failed_semantics.md"


def receipt_entries(row: dict) -> list[dict]:
    return [e for e in row.get("evidence", []) if e.get("path") == fx.ci.RECEIPT]


def receipt_bytes(repo: Path, row: dict) -> tuple[bytes | None, str, list[str]]:
    """The exact local-receipt bytes a row names, when they are content-addressed and readable."""
    entries = receipt_entries(row)
    if not entries:
        return None, "no_evidence_entry", []
    if len(entries) != 1:
        return None, "ambiguous", [f"row {row.get('seq')}: {len(entries)} evidence entries name {fx.ci.RECEIPT}"]
    e = entries[0]
    problems = []
    copy = e.get("copy")
    if copy is not None:
        blob = fx.rb.committed(repo, copy)
        if blob is None:
            problems.append(f"row {row.get('seq')}: evidence copy {copy} is not committed")
        elif sha256(blob) != e.get("sha256") or len(blob) != e.get("bytes"):
            problems.append(f"row {row.get('seq')}: evidence copy {copy} is not the bytes the row names")
        else:
            return blob, "committed_copy", []
    # A copy can be absent because the file was too large. The slot bytes are still exact
    # evidence when their digest and size are the ones the row names; content, not location,
    # is what is being interpreted.
    p = repo / e.get("path", "")
    try:
        blob = p.read_bytes()
    except OSError:
        blob = None
    if blob is not None and sha256(blob) == e.get("sha256") and len(blob) == e.get("bytes"):
        return blob, "slot_bytes_matching_row", problems
    return None, "unavailable", problems


def observed_completion(repo: Path, row: dict) -> tuple[str, str, list[str]]:
    """(completion evidence, evidence location, problems), derived rather than trusted."""
    if row.get("step") != "local_receipt":
        return "not_a_receipt_step", "not_applicable", []
    blob, where, problems = receipt_bytes(repo, row)
    if where == "no_evidence_entry":
        return "no_receipt_evidence", where, problems
    if blob is None:
        return UNAVAILABLE, where, problems
    return fx.completion_evidence("local_receipt", {fx.ci.RECEIPT: blob}), where, problems


def reader_verdict(step: str, completion: str) -> str:
    if step != "local_receipt":
        return "not_a_receipt_step"
    return ("completed_red_positive_evidence" if completion == "red_receipt_evidence"
            else "no_positive_completed_red_evidence")


def semantic_row(repo: Path, row: dict) -> tuple[dict, list[str]]:
    observed, where, problems = observed_completion(repo, row)
    claim = row.get("completion_evidence") if "completion_evidence" in row else None
    legacy = "completion_evidence" not in row
    verification = "recomputed_from_evidence"
    if claim is not None and observed != UNAVAILABLE and claim != observed:
        problems.append(f"row {row.get('seq')}: completion_evidence is `{claim}` and the evidence "
                        f"bytes read as `{observed}`")
    elif claim is not None and observed == UNAVAILABLE:
        verification = "row_claim_not_recomputable_evidence_unavailable"
    positive = observed == "red_receipt_evidence"
    out = {
        "seq": row.get("seq"),
        "row_sha256": sha256(fx.canonical(row).encode()),
        "walk": row.get("walk"),
        "step": row.get("step"),
        "exit_code": row.get("exit_code"),
        "command": row.get("command"),
        "completion_evidence": observed,
        "completion_evidence_in_row": claim,
        "completion_evidence_verification": verification,
        "evidence_location": where,
        "migration": {
            "legacy_row_migrated_in_memory": legacy,
            "ledger_row_rewritten": False,
            "rule": ("the absent field is derived from the evidence the row names" if legacy
                     else "the row field is recomputed from the evidence the row names"),
        },
        "positive_completed_red_evidence": positive,
        "reader_verdict": reader_verdict(str(row.get("step")), observed),
        "stopped_or_interrupted_reading": (
            "not_applicable" if row.get("step") != "local_receipt"
            else "positive_completed_red_evidence" if positive
            else "compatible_but_not_proven"),
        "evidence": row.get("evidence", []),
    }
    return out, problems


def derive(repo: Path = ROOT, wave: str = DEFAULT_WAVE) -> dict:
    rows, problems = fx.read_ledger(repo, wave)
    if not problems:
        problems += fx.evidence_problems(repo, wave, rows)
    semantic, rows_problems = [], []
    for row in rows:
        if row.get("event") != "step_failed":
            continue
        out, bad = semantic_row(repo, row)
        semantic.append(out)
        rows_problems += bad
    ledger_bytes = (repo / fx.ledger_path(wave)).read_bytes() if (repo / fx.ledger_path(wave)).is_file() else b""
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "post_hoc": True,
        "wave": wave,
        "what": ("machine-readable completion semantics of step_failed closure-ledger rows; "
                 "legacy rows migrated in memory from their evidence, new explanatory row fields "
                 "recomputed against that evidence; no ledger row or outcome is rewritten"),
        "ledger": {
            "path": fx.ledger_path(wave),
            "sha256": sha256(ledger_bytes),
            "rows": len(rows),
            "step_failed_rows": len(semantic),
        },
        "reader_rules": {
            "bare_step_failed_is_not_completed_red_evidence": True,
            "exit_code_is_not_completed_red_evidence": True,
            "row_field_is_a_claim_recomputed_when_bytes_are_available": True,
            "only_positive_completed_red_value": "red_receipt_evidence",
            "completion_values": list(VALUES),
        },
        "rows": semantic,
        "rows_with_positive_completed_red_evidence": sum(
            1 for r in semantic if r["positive_completed_red_evidence"]),
        "rows_without_positive_completed_red_evidence": sum(
            1 for r in semantic if not r["positive_completed_red_evidence"]),
        "problems": problems + rows_problems,
        "limits": [
            "`no_receipt_evidence` does not prove why a command stopped; it proves only that the row names no local-receipt bytes.",
            "A receipt left in the slot is interpreted as JSON evidence, not revalidated as a receipt of any head.",
            "When evidence bytes are unavailable, a row's own completion field is unverified and is not positive evidence.",
            "This artifact is a migration reading beside the append-only ledger, not a ledger event and not a receipt.",
        ],
    }


def artifact_problems(rec: dict, wave: str) -> list[str]:
    bad = []
    if rec.get("schema") != SCHEMA or rec.get("post_hoc") is not True or rec.get("wave") != wave:
        bad.append("not a post hoc step-semantics artifact of this schema and wave")
    rows = rec.get("rows")
    if not isinstance(rows, list):
        return bad + ["rows is not a list"]
    for r in rows:
        if not isinstance(r, dict):
            bad.append("a row is not an object")
            continue
        if r.get("completion_evidence") not in VALUES:
            bad.append(f"row {r.get('seq')}: unknown completion evidence `{r.get('completion_evidence')}`")
        if not isinstance(r.get("row_sha256"), str) or len(r.get("row_sha256", "")) != 64:
            bad.append(f"row {r.get('seq')}: the row is not named by SHA-256")
        if r.get("positive_completed_red_evidence") is not (r.get("completion_evidence") == "red_receipt_evidence"):
            bad.append(f"row {r.get('seq')}: the positive-evidence flag does not follow the completion value")
        migration = r.get("migration")
        if not isinstance(migration, dict) or migration.get("ledger_row_rewritten") is not False:
            bad.append(f"row {r.get('seq')}: a migration claims a ledger row was rewritten")
        if r.get("reader_verdict") == "completed_red_positive_evidence" and not r.get("positive_completed_red_evidence"):
            bad.append(f"row {r.get('seq')}: completed red without positive evidence")
    if rec.get("rows_with_positive_completed_red_evidence") != sum(
            1 for r in rows if isinstance(r, dict) and r.get("positive_completed_red_evidence")):
        bad.append("the positive-evidence count is not the count of the rows")
    if rec.get("rows_without_positive_completed_red_evidence") != sum(
            1 for r in rows if isinstance(r, dict) and not r.get("positive_completed_red_evidence")):
        bad.append("the no-positive-evidence count is not the count of the rows")
    return bad


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True) + "\n"


def render_md(rec: dict) -> str:
    wave = rec["wave"]
    lines = [
        f"# Wave-{wave.lstrip('w')} step-failure completion semantics",
        "",
        (f"Generated by `scripts/closure_step_semantics.py` ({DECISION}) from "
         f"`{rec['ledger']['path']}`. This is a migration reading, not a ledger row, not a "
         "receipt, and not a rewritten closing outcome. A bare `step_failed` row or exit "
         "code is never positive evidence of a completed red validation run; only "
         "`red_receipt_evidence` is."),
        "",
        "| ledger row | walk | step | completion evidence | positive completed-red evidence | reading |",
        "|---:|---:|---|---|---|---|",
    ]
    for r in rec["rows"]:
        lines.append(
            f"| {r['seq']} | {r['walk']} | `{r['step']}` | `{r['completion_evidence']}` | "
            f"{'yes' if r['positive_completed_red_evidence'] else 'no'} | `{r['reader_verdict']}` |")
    lines += [
        "",
        ("`compatible_but_not_proven` means the row is compatible with a stopped, interrupted or "
         "otherwise incomplete run and also with other causes; it is not a claim that the run was stopped."),
    ]
    return "\n".join(lines) + "\n"


def write(repo: Path, wave: str, out=print) -> int:
    rec = derive(repo, wave)
    bad = artifact_problems(rec, wave) + rec["problems"]
    if bad:
        out("closure step semantics: refused: " + "; ".join(bad[:8]))
        return REFUSED
    for rel, text in ((out_json(wave), dumps(rec)), (out_md(wave), render_md(rec))):
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        out(f"wrote {rel}")
    return OK


def check(repo: Path, wave: str, out=print) -> int:
    paths = [repo / out_json(wave), repo / out_md(wave)]
    if not all(p.is_file() for p in paths):
        out(f"closure step semantics: {out_json(wave)} or {out_md(wave)} is absent")
        return FAILED
    rec = derive(repo, wave)
    want = [dumps(rec), render_md(rec)]
    bad = artifact_problems(rec, wave) + rec["problems"]
    bad += [f"{p.relative_to(repo)} is not the rendering of the ledger and evidence"
            for p, w in zip(paths, want) if p.read_text() != w]
    try:
        stored = json.loads(paths[0].read_text())
    except ValueError:
        stored = {}
    bad += artifact_problems(stored, wave)
    for x in dict.fromkeys(bad):
        out(f"closure step semantics: {x}")
    if not bad:
        n = len(rec["rows"])
        positive = rec["rows_with_positive_completed_red_evidence"]
        out(f"closure step semantics: ok; wave {wave}, {n} step_failed rows read, "
            f"{positive} with positive completed-red evidence")
    return FAILED if bad else OK


def print_reading(repo: Path, wave: str, out=print) -> int:
    rec = derive(repo, wave)
    out(dumps(rec), end="")
    return REFUSED if rec["problems"] else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("write", "check", "print"))
    ap.add_argument("--wave", default=DEFAULT_WAVE)
    a = ap.parse_args(argv)
    if a.cmd == "write":
        return write(ROOT, a.wave)
    if a.cmd == "check":
        return check(ROOT, a.wave)
    return print_reading(ROOT, a.wave)


if __name__ == "__main__":
    sys.exit(main())
