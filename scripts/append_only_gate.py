"""Append-only records are held to history by a program (D131).

`docs/DECISIONS.md` opens with "append-only", and every integration report states that
`git diff --numstat` of it against the previous integrated head has no deleted line.
That was read by a person each wave. No command failed on an edited entry: the frozen
gate (`scripts/frozen_base.py`, D111) holds the frozen files and the sealed inputs, and
the decision log is neither. The same was true of two other files that are only ever
added to: the journal of the frontier runs and the list of bases the frozen gate reads.

    uv run python scripts/append_only_gate.py gate     # exit 1 on any failure
    uv run python scripts/append_only_gate.py show     # JSON: what was compared

`make append-only-gate` runs it, and so does `make frozen-gate` (same bases, same need
for history), which is a step of every receipt tier that runs the frozen gate.

What `gate` requires of each record in `RECORDS`, against every base of
`results/provenance/frozen_bases.json` that carries the file:

1. the file in the working tree begins with the file at that base, byte for byte
   (`bytes`), or its list begins with the list at that base (`json_list`);
2. the file at that base ends in a newline, so that what follows is whole lines;
3. the same holds at every commit that descends from the previous integrated head, so
   a change that a later commit restored is seen (the frozen gate's rule 4, for these
   files). A commit of a branch that forked before that head is not read: it never
   held that head's file, and rule 1 holds what its merge left;
4. a base that is not in the clone is a failure, not a skip.

And of the decision log, in the part after the previous integrated head only (the
entries below it are held by rule 1 as they are, whatever their form):

5. every new heading is `## Dnnn`, numbered on from the last one without a gap;
6. it ends with its date, `(YYYY-MM-DD)`;
7. the entry states a reversal;
8. its date is not before the latest date above it, unless the entry is listed in
   `DATE_EXCEPTIONS` with the entry that records why.

What it does not do: it does not read what an entry says, and it cannot tell an
honest append from a dishonest one. A wave's own entries may be rewritten before the
wave's head is listed as a base (the integration renumbers them, D067).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "docs/DECISIONS.md"
JOURNAL = "results/v22/missing_cells/run_journal.jsonl"
BASES = "results/provenance/frozen_bases.json"
RECORDS = [
    {"path": DECISIONS, "kind": "bytes"},
    {"path": JOURNAL, "kind": "bytes"},
    {"path": BASES, "kind": "json_list", "key": "bases"},
]
# heading id -> the entry that records why its date is before the one above it
DATE_EXCEPTIONS = {"D125": "D131"}
HEADING = re.compile(r"^## (.*)$", re.MULTILINE)
ENTRY_ID = re.compile(r"D(\d{3})\b")
DATE_AT_END = re.compile(r"\((\d{4}-\d{2}-\d{2})\)\s*$")


def _frozen_base():
    spec = importlib.util.spec_from_file_location("_malha_frozen_base_ao", ROOT / "scripts/frozen_base.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git_bytes(*args: str, root: Path = ROOT) -> tuple[int, bytes]:
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    return p.returncode, p.stdout


def blob(commit: str, path: str, root: Path = ROOT) -> bytes | None:
    rc, out = git_bytes("show", f"{commit}:{path}", root=root)
    return out if rc == 0 else None


def has_commit(commit: str, root: Path = ROOT) -> bool:
    return git_bytes("rev-parse", "--verify", "-q", f"{commit}^{{commit}}", root=root)[0] == 0


def extends(record: dict, old: bytes, new: bytes) -> str | None:
    """None when `new` is `old` with something added after it; else what is wrong."""
    if record["kind"] == "bytes":
        if not old.endswith(b"\n") and old:
            return "the earlier file does not end in a newline"
        if new.startswith(old):
            return None
        n = next((i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
        return f"differs from line {old[:n].count(b'\n') + 1} of the earlier file"
    try:
        a, b = json.loads(old)[record["key"]], json.loads(new)[record["key"]]
    except (ValueError, KeyError, TypeError):
        return f"no readable `{record['key']}` list"
    if not isinstance(a, list) or not isinstance(b, list):
        return f"`{record['key']}` is not a list"
    if b[:len(a)] == a:
        return None
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return f"entry {n} of `{record['key']}` was changed or removed"


def new_entry_problems(new_part: str, last_id: int | None, last_date: str | None,
                       exceptions: dict[str, str] | None = None) -> tuple[list[str], list[str]]:
    """Problems and notes for the headings of `new_part`, the text after the previous
    integrated head. `last_id` and `last_date` are those of the last `## Dnnn` above it."""
    exceptions = DATE_EXCEPTIONS if exceptions is None else exceptions
    problems, notes = [], []
    heads = list(HEADING.finditer(new_part))
    for i, m in enumerate(heads):
        title = m.group(1)
        body = new_part[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(new_part)]
        idm = ENTRY_ID.match(title)
        if not idm:
            problems.append(f"new heading is not an entry: `## {title[:60]}`")
            continue
        eid, num = f"D{idm.group(1)}", int(idm.group(1))
        if last_id is not None and num != last_id + 1:
            problems.append(f"{eid} follows D{last_id:03d}: entries are numbered on without a gap")
        last_id = num
        dm = DATE_AT_END.search(title)
        if not dm:
            problems.append(f"{eid}: the heading does not end with its date, (YYYY-MM-DD)")
        elif last_date is not None and dm.group(1) < last_date:
            if eid in exceptions:
                notes.append(f"{eid} is dated {dm.group(1)}, before {last_date} above it "
                             f"(declared; see {exceptions[eid]})")
            else:
                problems.append(f"{eid} is dated {dm.group(1)}, before {last_date} above it")
        else:
            last_date = dm.group(1)
        if "reversal" not in body.lower():
            problems.append(f"{eid}: the entry states no reversal")
    return problems, notes


def last_entry(text: str) -> tuple[int | None, str | None]:
    """Number of the last `## Dnnn` heading and the latest date any such heading ends with."""
    last_id, last_date = None, None
    for m in HEADING.finditer(text):
        idm = ENTRY_ID.match(m.group(1))
        if not idm:
            continue
        last_id = int(idm.group(1))
        dm = DATE_AT_END.search(m.group(1))
        if dm and (last_date is None or dm.group(1) > last_date):
            last_date = dm.group(1)
    return last_id, last_date


def gate(rec: dict, root: Path = ROOT, records: list[dict] | None = None,
         decisions: str | None = DECISIONS, exceptions: dict[str, str] | None = None,
         out=print) -> int:
    records = RECORDS if records is None else records
    bases = [(b["ref"], b["commit"]) for b in rec.get("bases") or []]
    if not bases:
        out("append-only gate: FAIL (the record lists no base)")
        return 1
    bad = False
    absent = [(label, sha) for label, sha in bases if not has_commit(sha, root)]
    for label, sha in absent:
        out(f"ABSENT: {label} ({sha[:12]}) is not in this clone; the gate needs full history")
    bad = bad or bool(absent)
    present = [b for b in bases if b not in absent]
    prev_label, prev_sha = bases[-1]
    later: list[str] = []
    if (prev_label, prev_sha) not in absent:
        # --ancestry-path: a branch that forked before the previous head and was merged
        # after it has commits that never held that head's file; they are not rewrites
        rc, raw = git_bytes("rev-list", "--ancestry-path", f"{prev_sha}..HEAD", root=root)
        if rc != 0:
            out(f"git rev-list {prev_sha[:12]}..HEAD failed")
            bad = True
        later = raw.decode().split()
    for r in records:
        path = r["path"]
        now = (root / path).read_bytes() if (root / path).is_file() else None
        carried = 0
        for label, sha in present:
            old = blob(sha, path, root)
            if old is None:
                continue
            carried += 1
            if now is None:
                out(f"REMOVED: {path} is in {label} ({sha[:12]}) and not in the working tree")
                bad = True
                continue
            why = extends(r, old, now)
            if why:
                out(f"REWRITTEN since {label} ({sha[:12]}): {path}: {why}")
                bad = True
        base_now = blob(prev_sha, path, root) if (prev_label, prev_sha) not in absent else None
        if base_now is not None:
            for sha in later:
                mid = blob(sha, path, root)
                why = "removed" if mid is None else extends(r, base_now, mid)
                if why:
                    out(f"REWRITTEN after {prev_label}: commit {sha[:12]}: {path}: {why}")
                    bad = True
        out(f"{path}: compared with {carried} base(s) that carry it")
    notes: list[str] = []
    n_new = 0
    if decisions and (root / decisions).is_file() and (prev_label, prev_sha) not in absent:
        old = blob(prev_sha, decisions, root)
        now = (root / decisions).read_bytes()
        if old is not None and now.startswith(old):
            last_id, last_date = last_entry(old.decode())
            new_part = now[len(old):].decode()
            n_new = sum(1 for m in HEADING.finditer(new_part))
            problems, notes = new_entry_problems(new_part, last_id, last_date, exceptions)
            for p in problems:
                out(f"ENTRY: {p}")
            bad = bad or bool(problems)
    for n in notes:
        out(f"note: {n}")
    out(f"append-only gate: {'FAIL' if bad else 'ok'} ({len(records)} records against "
        f"{len(bases)} bases from {BASES}; {len(later)} commits descending from {prev_label} "
        f"at {prev_sha[:12]} read; {n_new} new decision heading(s) checked)")
    return 1 if bad else 0


def show(rec: dict, root: Path = ROOT) -> dict:
    lines: list[str] = []
    rc = gate(rec, root=root, out=lines.append)
    return {"records": RECORDS, "date_exceptions": DATE_EXCEPTIONS,
            "bases": [b["commit"] for b in rec.get("bases") or []], "exit": rc, "output": lines}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("gate")
    sub.add_parser("show")
    args = ap.parse_args(argv)
    rec = _frozen_base().load()
    if args.cmd == "gate":
        return gate(rec)
    print(json.dumps(show(rec), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
