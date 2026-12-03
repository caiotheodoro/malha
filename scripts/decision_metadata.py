"""The number and the date in a decision heading are held to the log and to git (D166).

`docs/DECISIONS.md` is append-only and the append-only gate (`scripts/append_only_gate.py`,
D135) holds its bytes, its numbering and the presence of a date in each new heading. It
prints a new entry dated before the latest date above it as a note and passes. The
wave-10 head carries such an entry: D163 is dated one day after D164 and D165, which
follow it. This script reads how that came about from the commits, records it without
editing an entry, and fails where D135 notes.

    uv run python scripts/decision_metadata.py build     # write the audit and its rendering
    uv run python scripts/decision_metadata.py check     # rebuild from the pinned commit; write nothing
    uv run python scripts/decision_metadata.py gate      # the working tree; exit 1 on any failure
    uv run python scripts/decision_metadata.py order REF [REF ...]   # an order of merges that keeps the dates

**The audit** (`build`, `check`) is post hoc and about one commit that never changes:
the wave-10 integrated head, `AS_OF_COMMIT`. It reads the log at that commit and, with
`git blame`, the commit that last wrote each heading line. It is not about the tree it
sits in, so a later entry does not make it stale. Findings, by kind:

- `undated`             a `## Dnnn` heading that does not end with `(YYYY-MM-DD)`;
- `not_a_date`          the date is not a day of the calendar;
- `number_not_next`     the number is not the one above it plus one;
- `dated_before_above`  the date is before the latest date of any entry above it;
- `dated_after_commit`  the date is after the UTC day of the commit that last wrote the
                        heading line (its committer time). For such an entry, and for a
                        `dated_before_above` one, the commit that first carried the
                        heading's text is looked up as well.

**The gate** reads the working tree:

1. the log begins with the bytes the audit was made of (length and SHA-256, no git);
2. the first four kinds, over the whole log: above the audited length the findings are
   exactly the audit's (a known finding is history, and history is not edited); below
   it, each finding fails;
3. below the audited length, `dated_after_commit` fails. A heading that is not committed
   yet is compared with today's UTC day. Without history the gate fails; it does not skip.

The date of an entry is therefore the UTC day of the commit that writes its heading, or
an earlier day that is not before the latest date above it. An integration that renumbers
a lane's entry on a preparation commit (D067) writes the heading again, and may set the
date there when the gate refuses it, saying so in its own entry; the entries of a head
that is a listed base are never touched (D135). `order` prints the merge order of lane
refs that keeps the dates from decreasing, and names a lane no order can place.

What it does not do: it does not read what an entry says, it cannot tell a true date
from a plausible one, and a commit's time is whatever clock made the commit.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "docs/DECISIONS.md"
AUDIT = "results/provenance/decision_metadata.json"
RENDERING = "docs/DECISION_METADATA.md"
AS_OF_REF = "hillclimb/w10-integrated-malha"
AS_OF_COMMIT = "4a2db80b694dd805957937721182a8b0f09c7719"
LANE = "decision-ordering-metadata-consistency"

HEADING = re.compile(r"^## D(\d{3})\b(.*)$")
BOLD = re.compile(r"^\*\*D(\d{3}) — (\d{4}-\d{2}-\d{2}) — (.*)$")
DATE_AT_END = re.compile(r"\((\d{4}-\d{2}-\d{2})\)\s*$")
TEXT_KINDS = ("undated", "not_a_date", "number_not_next", "dated_before_above")
GIT_KIND = "dated_after_commit"
UNCOMMITTED = "0" * 40
KIND_SAYS = {
    "undated": "the heading does not end with its date, (YYYY-MM-DD)",
    "not_a_date": "the date is not a day of the calendar",
    "number_not_next": "the number is not the one above it plus one",
    "dated_before_above": "dated before the latest date above it",
    GIT_KIND: "dated after the UTC day of the commit that last wrote the heading",
}


# ------------------------------------------------------------------ the log as text
def parse(text: str) -> list[dict]:
    """Every entry of the log in file order: `## Dnnn` headings and the bold first form."""
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        m = HEADING.match(line)
        if m:
            d = DATE_AT_END.search(line)
            out.append({"entry": f"D{m.group(1)}", "line": n, "form": "heading",
                        "date": d.group(1) if d else None, "tail": m.group(2)})
            continue
        m = BOLD.match(line)
        if m:
            out.append({"entry": f"D{m.group(1)}", "line": n, "form": "bold",
                        "date": m.group(2), "tail": f" — {m.group(2)} — {m.group(3)}"})
    return out


def is_day(date: str) -> bool:
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        return False
    return True


def text_findings(entries: list[dict]) -> list[dict]:
    """The findings that need no history. The latest date is carried down the file, so
    an entry after a late one is held to the late one, as in D135."""
    out = []
    last_num, latest, latest_of = None, None, None
    for e in entries:
        num = int(e["entry"][1:])
        if last_num is not None and num != last_num + 1:
            out.append({"entry": e["entry"], "line": e["line"], "kind": "number_not_next",
                        "above": f"D{last_num:03d}"})
        last_num = num
        if e["date"] is None:
            out.append({"entry": e["entry"], "line": e["line"], "kind": "undated"})
            continue
        if not is_day(e["date"]):
            out.append({"entry": e["entry"], "line": e["line"], "kind": "not_a_date", "date": e["date"]})
            continue
        if latest is not None and e["date"] < latest:
            out.append({"entry": e["entry"], "line": e["line"], "kind": "dated_before_above",
                        "date": e["date"], "latest_above": latest, "latest_above_entry": latest_of})
        elif latest is None or e["date"] > latest:
            latest, latest_of = e["date"], e["entry"]
    return out


def latest_date(entries: list[dict]) -> tuple[str | None, str | None]:
    """The latest date of the log and the first entry that carries it."""
    latest, of = None, None
    for e in entries:
        if e["date"] and is_day(e["date"]) and (latest is None or e["date"] > latest):
            latest, of = e["date"], e["entry"]
    return latest, of


# ------------------------------------------------------------------ git
def git(*args: str, root: Path = ROOT) -> tuple[int, bytes]:
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    return p.returncode, p.stdout


def utc(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def blame(rev: str | None, path: str, root: Path = ROOT) -> dict[int, tuple[str, int | None]] | None:
    """Line number -> (commit that last wrote the line, its committer time). `rev` None
    blames the working tree, where a line not committed yet has the all-zero id."""
    args = ["blame", "--porcelain"] + ([rev] if rev else []) + ["--", path]
    rc, raw = git(*args, root=root)
    if rc != 0:
        return None
    times: dict[str, int] = {}
    lines: dict[int, tuple[str, int | None]] = {}
    sha = None
    for row in raw.split(b"\n"):
        if row.startswith(b"\t"):
            continue
        parts = row.split(b" ")
        if len(parts) >= 3 and len(parts[0]) == 40 and parts[1].isdigit() and parts[2].isdigit():
            sha = parts[0].decode()
            lines[int(parts[2])] = (sha, None)
        elif parts[0] == b"committer-time" and sha:
            times[sha] = int(parts[1])
    return {n: (s, times.get(s)) for n, (s, _) in lines.items()}


def first_commit(rev: str, path: str, needle: str, root: Path = ROOT) -> tuple[str, int] | None:
    """The oldest commit reachable from `rev` that changed how often `needle` occurs."""
    rc, raw = git("log", "--format=%H %ct", f"-S{needle}", rev, "--", path, root=root)
    rows = [r.split() for r in raw.decode().splitlines() if r.strip()]
    if rc != 0 or not rows:
        return None
    sha, ts = min(rows, key=lambda r: int(r[1]))
    return sha, int(ts)


def git_findings(entries: list[dict], blamed: dict[int, tuple[str, int | None]],
                 today: str | None = None) -> tuple[list[dict], list[str]]:
    """`dated_after_commit` for `entries`; the second list names what could not be read."""
    out, unread = [], []
    for e in entries:
        if e["date"] is None or not is_day(e["date"]):
            continue
        sha, ts = blamed.get(e["line"], (None, None))
        if sha is None or (ts is None and sha != UNCOMMITTED):
            unread.append(f"{e['entry']}: no commit read for line {e['line']}")
            continue
        if sha == UNCOMMITTED:
            day = today or dt.datetime.now(dt.UTC).strftime("%Y-%m-%d")
            if e["date"] > day:
                out.append({"entry": e["entry"], "line": e["line"], "kind": GIT_KIND, "date": e["date"],
                            "heading_commit": None, "heading_commit_time": None, "compared_with": day})
            continue
        if e["date"] > utc(ts)[:10]:
            out.append({"entry": e["entry"], "line": e["line"], "kind": GIT_KIND, "date": e["date"],
                        "heading_commit": sha, "heading_commit_time": utc(ts), "compared_with": utc(ts)[:10]})
    return out, unread


# ------------------------------------------------------------------ the audit of the pinned commit
def audit(root: Path = ROOT, commit: str = AS_OF_COMMIT, ref: str = AS_OF_REF,
          path: str = DECISIONS) -> dict:
    rc, raw = git("show", f"{commit}:{path}", root=root)
    if rc != 0:
        raise SystemExit(f"decision metadata: {commit[:12]} or its {path} is not in this clone; "
                         "the audit needs full history")
    blamed = blame(commit, path, root)
    if blamed is None:
        raise SystemExit(f"decision metadata: git blame of {path} at {commit[:12]} failed")
    entries = parse(raw.decode())
    findings = text_findings(entries)
    after, unread = git_findings(entries, blamed)
    if unread:
        raise SystemExit("decision metadata: " + "; ".join(unread))
    findings += after
    by_entry = {e["entry"] + ":" + str(e["line"]): e for e in entries}
    for f in findings:
        e = by_entry[f["entry"] + ":" + str(f["line"])]
        sha, ts = blamed[e["line"]]
        f.setdefault("heading_commit", sha)
        f.setdefault("heading_commit_time", utc(ts))
        if f["kind"] in ("dated_before_above", GIT_KIND):
            fc = first_commit(commit, path, e["tail"], root)
            f["first_commit"] = fc[0] if fc else None
            f["first_commit_time"] = utc(fc[1]) if fc else None
    findings.sort(key=lambda f: (f["line"], f["kind"]))
    rows = []
    for e in entries:
        sha, ts = blamed[e["line"]]
        rows.append({"entry": e["entry"], "line": e["line"], "form": e["form"], "date": e["date"],
                     "heading_commit": sha[:12], "heading_commit_day": utc(ts)[:10]})
    latest, latest_of = latest_date(entries)
    counts = {k: sum(1 for f in findings if f["kind"] == k) for k in (*TEXT_KINDS, GIT_KIND)}
    return {
        "what": "numbers and dates of the decision headings at one pinned commit, read against the "
                "log itself and against the commits that wrote the headings (scripts/decision_metadata.py)",
        "post_hoc": True,
        "lane": LANE,
        "as_of": {"ref": ref, "commit": commit, "path": path, "log_bytes": len(raw),
                  "log_lines": raw.count(b"\n"), "log_sha256": hashlib.sha256(raw).hexdigest()},
        "kinds": KIND_SAYS,
        "entries_read": len(entries),
        "latest_date": latest,
        "latest_date_first_carried_by": latest_of,
        "finding_counts": counts,
        "findings": findings,
        "entries": rows,
    }


def dump(rec: dict) -> str:
    return json.dumps(rec, indent=1, ensure_ascii=False) + "\n"


def render(rec: dict) -> str:
    a = rec["as_of"]
    L = [
        "# Decision headings: numbers and dates against the log and the commits",
        "",
        (f"Generated by `scripts/decision_metadata.py build` from `{a['path']}` at "
        f"`{a['commit'][:12]}` (`{a['ref']}`); do not edit. Post hoc. The record is "
        f"`{AUDIT}`; `make decision-metadata-check` rebuilds both from that commit and "
        "compares bytes. No entry of the log is edited by it."),
        "",
        (f"Entries read: {rec['entries_read']}. Latest date in the log: {rec['latest_date']}, "
        f"first carried by {rec['latest_date_first_carried_by']}. A new entry dated before it "
        "fails `make decision-metadata-gate`."),
        "",
        "| kind | what it says | findings |",
        "|---|---|---|",
    ]
    for k, says in rec["kinds"].items():
        L.append(f"| `{k}` | {says} | {rec['finding_counts'][k]} |")
    L += ["", "## Findings", "",
          ("The commit time is the committer time in UTC. \"Heading last written\" is what "
          "`git blame` names for the heading line; \"text first carried\" is the oldest commit "
          "that holds the heading's text without its number, looked up for the two date kinds "
          "(an integration renumbers a lane's heading on a later commit, D067)."),
          "",
          "| entry | line | kind | date | compared with | heading last written | text first carried |",
          "|---|---|---|---|---|---|---|"]
    for f in rec["findings"]:
        if f["kind"] == "dated_before_above":
            cmp_ = f"{f['latest_above']} ({f['latest_above_entry']})"
        elif f["kind"] == GIT_KIND:
            cmp_ = f["compared_with"]
        elif f["kind"] == "number_not_next":
            cmp_ = f["above"]
        else:
            cmp_ = ""
        first = f"`{f['first_commit'][:12]}` {f['first_commit_time']}" if f.get("first_commit") else ""
        L.append(f"| {f['entry']} | {f['line']} | `{f['kind']}` | {f.get('date') or ''} | {cmp_} | "
                 f"`{f['heading_commit'][:12]}` {f['heading_commit_time']} | {first} |")
    L += ["", "## Every entry", "",
          "| entry | line | form | date | heading last written | on (UTC day) |",
          "|---|---|---|---|---|---|"]
    for e in rec["entries"]:
        L.append(f"| {e['entry']} | {e['line']} | {e['form']} | {e['date'] or ''} | "
                 f"`{e['heading_commit']}` | {e['heading_commit_day']} |")
    return "\n".join(L) + "\n"


def check(root: Path = ROOT, out=print) -> int:
    rec = audit(root)
    bad = False
    for path, want in ((AUDIT, dump(rec)), (RENDERING, render(rec))):
        have = (root / path).read_text() if (root / path).is_file() else None
        if have != want:
            out(f"{path}: {'missing' if have is None else 'not what the script writes from the pinned commit'}")
            bad = True
    out(f"decision metadata check: {'FAIL' if bad else 'ok'} ({rec['entries_read']} entries of "
        f"{rec['as_of']['commit'][:12]}, {len(rec['findings'])} findings)")
    return 1 if bad else 0


# ------------------------------------------------------------------ the gate on the working tree
def _key(f: dict) -> tuple:
    return (f["entry"], f["line"], f["kind"], f.get("date"), f.get("latest_above"), f.get("above"))


def gate(root: Path = ROOT, audit_path: str = AUDIT, path: str = DECISIONS,
         today: str | None = None, out=print) -> int:
    def fail(msg: str) -> int:
        out(msg)
        out("decision metadata gate: FAIL")
        return 1

    try:
        rec = json.loads((root / audit_path).read_text())
        a = rec["as_of"]
        known = {_key(f) for f in rec["findings"] if f["kind"] in TEXT_KINDS}
        n_bytes, n_lines, digest = a["log_bytes"], a["log_lines"], a["log_sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return fail(f"{audit_path}: no readable audit; `make decision-metadata` writes it")
    if not (root / path).is_file():
        return fail(f"{path}: not in the working tree")
    now = (root / path).read_bytes()
    if hashlib.sha256(now[:n_bytes]).hexdigest() != digest:
        return fail(f"{path}: does not begin with the {n_bytes} bytes the audit was made of "
                    f"({a['commit'][:12]}); an entry above the audited length was edited, or the audit was")
    entries = parse(now.decode())
    found = text_findings(entries)
    old = {_key(f) for f in found if f["line"] <= n_lines}
    bad = False
    for k in sorted(old - known, key=str):
        out(f"AUDIT: {k[0]} (line {k[1]}) is `{k[2]}` in the log and not in {audit_path}")
        bad = True
    for k in sorted(known - old, key=str):
        out(f"AUDIT: {audit_path} lists {k[0]} (line {k[1]}) as `{k[2]}` and the log does not show it")
        bad = True
    new_entries = [e for e in entries if e["line"] > n_lines]
    for f in found:
        if f["line"] <= n_lines:
            continue
        bad = True
        if f["kind"] == "dated_before_above":
            out(f"ENTRY: {f['entry']} is dated {f['date']}, before {f['latest_above']} "
                f"({f['latest_above_entry']}) above it. Merge lanes in the order of their dates "
                "(`scripts/decision_metadata.py order`), or set the date on the commit that "
                "renumbers the entry and say so in the integration entry")
        elif f["kind"] == "number_not_next":
            out(f"ENTRY: {f['entry']} follows {f['above']}: {KIND_SAYS[f['kind']]}")
        else:
            out(f"ENTRY: {f['entry']}: {KIND_SAYS[f['kind']]}" + (f" ({f['date']})" if f.get("date") else ""))
    blamed = blame(None, path, root) if new_entries else {}
    if blamed is None:
        out(f"HISTORY: git blame of {path} failed; the gate needs a git clone with history")
        bad = True
    else:
        after, unread = git_findings(new_entries, blamed, today=today)
        for u in unread:
            out(f"HISTORY: {u}")
        for f in after:
            where = (f"commit {f['heading_commit'][:12]} ({f['heading_commit_time']})" if f["heading_commit"]
                     else f"today's UTC day ({f['compared_with']}); the heading is not committed")
            out(f"ENTRY: {f['entry']} is dated {f['date']}, after {where}: the date of an entry is "
                "not later than the UTC day of the commit that writes its heading")
        bad = bad or bool(unread) or bool(after)
        pending = [e["entry"] for e in new_entries if blamed.get(e["line"], (None,))[0] == UNCOMMITTED]
        if pending:
            out(f"note: {', '.join(pending)} not committed yet; compared with today's UTC day")
    latest, latest_of = latest_date(entries)
    out(f"decision metadata gate: {'FAIL' if bad else 'ok'} ({len(entries)} entries; {len(known)} "
        f"known findings above line {n_lines}, the log as {a['commit'][:12]} left it; "
        f"{len(new_entries)} entries below it held to the latest date above them and to their commits; "
        f"latest date {latest}, first carried by {latest_of})")
    return 1 if bad else 0


# ------------------------------------------------------------------ an order of merges
def order(refs: list[str], root: Path = ROOT, path: str = DECISIONS, out=print) -> int:
    """Lanes sorted by the date of what each adds to the log HEAD holds. A lane whose
    first added entry is dated before the latest date of HEAD's log cannot be placed."""
    rc, head_raw = git("show", f"HEAD:{path}", root=root)
    if rc != 0:
        out(f"order: HEAD has no {path}")
        return 1
    floor, floor_of = latest_date(parse(head_raw.decode()))
    rows, bad = [], False
    for i, ref in enumerate(refs):
        rc, raw = git("show", f"{ref}:{path}", root=root)
        rc2, mb = git("merge-base", "HEAD", ref, root=root)
        rc3, base_raw = git("show", f"{mb.decode().strip()}:{path}", root=root) if rc2 == 0 else (1, b"")
        if rc != 0 or rc3 != 0 or not raw.startswith(base_raw):
            out(f"UNREAD: {ref}: no {path}, no merge base with HEAD, or its log does not begin with the base's")
            bad = True
            continue
        base_lines = base_raw.count(b"\n")
        added = [e for e in parse(raw.decode()) if e["line"] > base_lines]
        dates = [e["date"] for e in added if e["date"] and is_day(e["date"])]
        if len(dates) != len(added) or dates != sorted(dates):
            out(f"REFUSED: {ref}: an added entry has no date, or its own entries are not in date order")
            bad = True
            continue
        if not added:
            rows.append(("", "", i, ref, "adds no entry"))
            continue
        why = ""
        if floor and dates[0] < floor:
            why = f"dated {dates[0]}, before {floor} ({floor_of}) at HEAD: no order places it"
            bad = True
        rows.append((dates[0], dates[-1], i, ref, why))
    for first, last, _, ref, why in sorted(rows):
        out(f"{first or '-':10}  {ref}" + (f"  [{why}]" if why else ""))
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "check", "gate"):
        sub.add_parser(name)
    o = sub.add_parser("order")
    o.add_argument("refs", nargs="+")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        rec = audit()
        (ROOT / AUDIT).write_text(dump(rec))
        (ROOT / RENDERING).write_text(render(rec))
        print(f"wrote {AUDIT} and {RENDERING}: {rec['entries_read']} entries, {len(rec['findings'])} findings")
        return 0
    if args.cmd == "check":
        return check()
    if args.cmd == "gate":
        return gate()
    return order(args.refs)


if __name__ == "__main__":
    sys.exit(main())
