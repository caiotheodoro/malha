"""Local final-head rows as a file a third party can read: export, verify, store, check.

    uv run python results/ci/final_head_export.py export [--commit C] [--from DIR] [--said-by TEXT] [--out FILE]
    uv run python results/ci/final_head_export.py verify FILE [--repo DIR] [--collected FILE]
    uv run python results/ci/final_head_export.py store FILE          # into results/ci/final_head_local/, once
    uv run python results/ci/final_head_export.py check               # every stored bundle, from the tree and git
    uv run python results/ci/final_head_export.py rehearse --write [--collected FILE]   # import and tracked path in scratch clones
    uv run python results/ci/final_head_export.py rehearse --check    # the committed record is what a rerun gives

final_head_tests.py (D168) writes what the test tier did at a commit as rows of
<git dir>/final-head-tests/<commit>.jsonl. The rows are in no tree, so nobody but the
owner of that clone can read them (the wave-12 verifier report, not blocking, 5). This
script gives them a way out of the git directory and does not change what a row is.

`export` reads the rows of one commit and the JUnit report beside them and writes one
JSON file, the bundle, outside the tree (by default <git dir>/final-head-export/). The
bundle holds the rows file byte for byte and, in place of the report, the id and outcome
of every test case in it, sorted (the report itself carries a host name and timings).
The text between the brackets of a parametrised id is replaced by the first 12 hex of
its SHA-256: tests of the privacy and key gates are parametrised with strings shaped
like what those gates refuse, and a tracked file does not carry them. An id collected
elsewhere is masked the same way and compared. The same files give the same bundle
bytes.

`verify` is what a third party runs in any clone that holds the commit. It writes
nothing. It recomputes what can be recomputed without running a test: the rows are the
bytes the bundle hashes, every row names the bundle's commit and tree, git gives that
tree for that commit, the contents hash is the one `git ls-tree` gives, every verdict is
the one the row's fields give, a row that calls itself full has the command of the test
tier and no pytest variable, the case list has the counts and the failing names of the
row it belongs to, and every receipt in the clone's tree about the same contents
collected the same number of tests. With --collected (the output of
`pytest --collect-only -q -o addopts=` in a checkout of the commit) the case ids must be
the ids collected. Exit 0 consistent and green, 1 consistent and red, 2 not consistent,
3 the commit is not in this clone.

What `verify` cannot show is that the run took place. A local row is a statement by
whoever ran `make final-head-tests-run`; a consistent bundle is a statement that fits
the commit in every part that can be recomputed. A hosted row names a run id that can be
read again on GitHub. `verify` prints this each time.

`store` copies a consistent bundle into the tree, results/ci/final_head_local/
<commit>/<first 16 hex of the SHA-256 of the file>.json, and `check` holds the store:

- no self-receipt: the bundle's commit is HEAD or an ancestor of HEAD when it is stored,
  and the commit that adds the file is a strict descendant of it. A row about a commit
  is never in that commit; the commit that carries it is another head with its own rows.
- append-only: a stored file is named by its bytes, and no commit in the history of the
  directory modifies, renames or deletes one. Another export of the same commit (more
  rows, another clone) is another file.
- the gate does not read the store. `make final-head-tests-gate` reads the git directory
  of the clone it runs in and nothing else, and no command here writes there: an
  imported row never opens a gate.

`rehearse` runs the import and the tracked path for every stored bundle in scratch
clones (shared objects, sparse checkout, removed afterwards), with one negative control
per rule, and writes what happened to results/ci/final_head_local/REHEARSAL.json. With
--collected it also records the hash of the ids collected, masked and sorted; without
it the block of the committed record is carried and held to the case lists of the
stored bundles, which anyone can recompute.

The script sits under results/ci/ for the reason final_head_tests.py does: a receipt is
about the tracked tree without this directory. Its tests are source.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

_KEY = "_malha_final_head_export_ft"
if _KEY not in sys.modules:
    _spec = importlib.util.spec_from_file_location(_KEY, HERE / "final_head_tests.py")
    sys.modules[_KEY] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules[_KEY])
ft = sys.modules[_KEY]
ci = ft.ci

SCHEMA = "malha-final-head-export/1"
REHEARSAL_SCHEMA = "malha-final-head-export-rehearsal/1"
STORE = "final_head_local"                       # under results/ci/
EXPORT_DIR = "final-head-export"                 # inside the git directory
REHEARSAL = "REHEARSAL.json"
OK, RED, REFUSED, BLOCKED = 0, 1, 2, 3
BUNDLE_PATH = re.compile(rf"^{re.escape(ci.CI_DIR)}/{STORE}/([0-9a-f]{{40}})/([0-9a-f]{{16}})\.json$")
RECEIPT_NAMES = tuple(Path(p).name for p in ci.RECEIPTS)
OUTCOMES = ("passed", "failed", "error", "skipped")
SLACK_SECONDS = 5                                # between a row's clock and the report's
WHAT = ("rows of <git dir>/final-head-tests/<commit>.jsonl as final_head_tests.py wrote them, "
        "byte for byte, and the id and outcome of every test case of the JUnit report beside "
        "them. A local row is a statement by whoever ran the suite; this file shows that the "
        "statement fits the commit, not that the run took place")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(*args: str, repo: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)


def in_clone(commit: str, repo: Path = ROOT) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}", commit or "")) and \
        _git("cat-file", "-e", f"{commit}^{{commit}}", repo=repo).returncode == 0


def tree_of(commit: str, repo: Path = ROOT) -> str:
    return _git("rev-parse", f"{commit}^{{tree}}", repo=repo).stdout.strip()


def parse_rows(text: str) -> list[dict]:
    """Every line a row, or ValueError: a line cut short is a run that did not end."""
    rows = [json.loads(x) for x in text.splitlines() if x.strip()]
    if not rows or not all(isinstance(r, dict) for r in rows):
        raise ValueError("not rows")
    return rows


def mask(test_id: str) -> str:
    """The id with its parameter text replaced by a hash of it."""
    head, sep, rest = test_id.partition("[")
    return head if not sep else f"{head}[#{sha256(rest.encode())[:12]}]"


def junit_cases(data: bytes) -> tuple[list[str], str | None]:
    """(`outcome<TAB>classname::name` of every case, masked, sorted by id; the report's
    timestamp)."""
    root = ET.fromstring(data)
    cases = []
    for case in root.iter("testcase"):
        kinds = {child.tag for child in case}
        outcome = ("failed" if "failure" in kinds else "error" if "error" in kinds
                   else "skipped" if "skipped" in kinds else "passed")
        cases.append((mask(f"{case.get('classname', '')}::{case.get('name', '')}"), outcome))
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    return [f"{o}\t{i}" for i, o in sorted(cases)], None if suite is None else suite.get("timestamp")


def cases_sha256(cases: list[str]) -> str:
    return sha256("\n".join(cases).encode())


def ids_sha256(ids: list[str]) -> str:
    return sha256("\n".join(sorted(ids)).encode())


def counts_of(cases: list[str]) -> dict:
    """The `tests` block a row has, from a case list."""
    by: dict[str, list[str]] = {o: [] for o in OUTCOMES}
    for line in cases:
        o, _, i = line.partition("\t")
        by.setdefault(o, []).append(i)
    return {"collected": len(cases), "passed": len(by["passed"]), "failed": sorted(by["failed"]),
            "errors": sorted(by["error"]), "skipped": len(by["skipped"])}


def masked_tests(t):
    """The `tests` block of a row with its failing names masked as the case list is."""
    if not isinstance(t, dict):
        return t
    return {**t, "failed": sorted(mask(x) for x in t.get("failed") or []),
            "errors": sorted(mask(x) for x in t.get("errors") or [])}


def _when(text: str | None) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(text or "")
    except ValueError:
        return None
    return t if t.tzinfo else None               # a report without an offset is compared with nothing


def junit_row(rows: list[dict], stamp: str | None) -> tuple[int | None, str | None]:
    """(index of the row the report belongs to, why it is left out). `run` removes the
    report before it starts pytest, so a report is of the last local run that was started."""
    local = [i for i, r in enumerate(rows) if r.get("source") == "local"]
    if not local:
        return None, "no local row: the report is of a run that recorded none"
    i = local[-1]
    t, a, b = _when(stamp), _when(rows[i].get("started_utc")), _when(rows[i].get("finished_utc"))
    if t and a and b:
        slack = dt.timedelta(seconds=SLACK_SECONDS)
        if not a - slack <= t <= b + slack:
            return None, ("the report was started outside the time of the last local row: it is "
                          "of a run that recorded no row")
    return i, None


# ------------------------------------------------------------------ export


def build(rows_text: str, junit: bytes | None, commit: str, repo: Path = ROOT,
          said_by: str | None = None) -> bytes:
    """The bundle bytes, or ft.Refused."""
    try:
        rows = parse_rows(rows_text)
    except ValueError:
        raise ft.Refused([(f"{commit}.jsonl holds no row or a line that is not a row: a run "
                           "was being recorded and did not end; nothing is exported")]) from None
    if not in_clone(commit, repo):
        raise ft.Refused([f"commit {commit} is not in this clone; nothing about it is exported"])
    tree = tree_of(commit, repo)
    bad = [f"row {i + 1} names commit {r.get('commit')} and tree {r.get('tree')}, not {commit} "
           f"with tree {tree}" for i, r in enumerate(rows)
           if r.get("commit") != commit or r.get("tree") != tree]
    if bad:
        raise ft.Refused(bad)
    block = None
    if junit is not None:
        try:
            cases, stamp = junit_cases(junit)
        except ET.ParseError:
            cases, stamp, why = None, None, "the report is not XML: a run was writing it"
        else:
            i, why = junit_row(rows, stamp)
        if why:
            block = {"left_out": why}
        else:
            block = {"of_row": i + 1, "report_sha256": sha256(junit), "report_bytes": len(junit),
                     "report_timestamp": stamp, "cases_sha256": cases_sha256(cases), "cases": cases}
    bundle = {"schema": SCHEMA, "what": WHAT, "commit": commit, "tree": tree,
              "content_tree_sha256": ft.content_tree_sha256(commit, repo),
              "said_by": said_by,
              "rows_file": {"name": f"{commit}.jsonl", "sha256": sha256(rows_text.encode()),
                            "rows": len(rows), "text": rows_text},
              "junit": block}
    return (json.dumps(bundle, indent=1, ensure_ascii=False) + "\n").encode()


def export(commit: str | None = None, source: Path | None = None, dest: Path | None = None,
           repo: Path = ROOT, said_by: str | None = None, out=print) -> int:
    commit = commit or ft.head_of(repo)[0]
    source = source or ft.local_dir(repo)
    rows_file = source / f"{commit}.jsonl"
    if not rows_file.is_file():
        out(f"final head export: REFUSED (no rows of {commit[:12]} in {source.name}/: nothing "
            "was run or observed there for this commit)")
        return REFUSED
    report = source / f"{commit}.junit.xml"
    try:
        data = build(rows_file.read_text(), report.read_bytes() if report.is_file() else None,
                     commit, repo, said_by)
    except ft.Refused as exc:
        for p in exc.problems:
            out(f"final head export: REFUSED ({p})")
        return REFUSED
    if dest is None:
        dest = ft.local_dir(repo).parent / EXPORT_DIR / f"{commit}.{sha256(data)[:16]}.json"
    top = _git("rev-parse", "--show-toplevel", repo=repo).stdout.strip()
    parents = dest.resolve().parents
    if top and Path(top).resolve() in parents \
            and ft.local_dir(repo).parent.resolve() not in parents:
        out("final head export: REFUSED (the bundle is written outside the tree; `store` is "
            "the one way into it)")
        return REFUSED
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    b = json.loads(data)
    out(f"final head export: {b['rows_file']['rows']} row(s) of {commit[:12]}, "
        + ("no JUnit report" if b["junit"] is None else
           f"report left out ({b['junit']['left_out']})" if "left_out" in b["junit"] else
           f"{len(b['junit']['cases'])} case(s) of the report of row {b['junit']['of_row']}")
        + f"; SHA-256 {sha256(data)}; wrote {dest.name}")
    return OK


# ------------------------------------------------------------------ verify


def collected_ids(text: str) -> list[str]:
    """The node ids of `pytest --collect-only -q` as the JUnit report names them."""
    ids = []
    for line in text.splitlines():
        if "::" not in line or line.startswith(("ERROR", "FAILED", " ")):
            continue
        head, sep, rest = line.strip().partition("[")
        parts = head.split("::")
        module = re.sub(r"\.py$", "", parts[0]).replace("/", ".")
        ids.append(mask(".".join([module, *parts[1:-1]]) + f"::{parts[-1]}{sep}{rest}"))
    return sorted(ids)


def receipts_about(content: str, repo: Path = ROOT) -> dict[str, dict]:
    """path -> receipt, for every receipt in the tree at HEAD of the clone that is about
    these contents. Read from git, so a clone without a checkout answers the same."""
    listed = _git("ls-tree", "-r", "--name-only", "HEAD", "--", ci.CI_DIR, repo=repo).stdout
    out = {}
    for p in listed.splitlines():
        if Path(p).name not in RECEIPT_NAMES:
            continue
        try:
            r = json.loads(_git("show", f"HEAD:{p}", repo=repo).stdout)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("content_tree_sha256") == content:
            out[p] = r
    return out


def row_problems(i: int, r: dict, commit: str, tree: str) -> list[str]:
    n, bad = f"row {i + 1}", []
    if r.get("schema") != ft.RUN_SCHEMA:
        bad.append(f"{n} has schema {r.get('schema')}, not {ft.RUN_SCHEMA}")
    if r.get("commit") != commit or r.get("tree") != tree:
        bad.append(f"{n} names commit {r.get('commit')} and tree {r.get('tree')}, not the "
                   "bundle's")
    if r.get("source") not in ("local", "hosted"):
        bad.append(f"{n} has source {r.get('source')}")
        return bad
    try:
        verdict = ft.row_verdict(r)
    except (TypeError, KeyError, AttributeError):
        return bad + [f"{n} has not the fields a verdict is computed from"]
    if r.get("verdict") != verdict:
        bad.append(f"{n} says {r.get('verdict')} and its fields give {verdict}")
    if r.get("source") == "local":
        cmd = r.get("command") or []
        plain = (tuple(cmd[:len(ft.PYTEST)]) == ft.PYTEST and len(cmd) == len(ft.PYTEST) + 1
                 and str(cmd[-1]).startswith("--junitxml=") and not r.get("pytest_environment_set"))
        if bool(r.get("full")) != plain:
            bad.append(f"{n} says full={r.get('full')} and its command and environment say "
                       f"{plain}")
        a, b = _when(r.get("started_utc")), _when(r.get("finished_utc"))
        if not a or not b or b < a:
            bad.append(f"{n} has no interval of time that ends after it starts")
    else:
        h = r.get("hosted") or {}
        tiers = h.get("tiers") or []
        if not isinstance(r.get("run_id"), int):
            bad.append(f"{n} is hosted and names no run")
        for t in tiers:
            if t.get("receipt_stored") and t.get("commit") != commit:
                bad.append(f"{n}: the {t.get('tier')} receipt is of {t.get('commit')}, not of "
                           "the bundle's commit")
        want = ("green" if tiers and all(t.get("green") and t.get("tests_green") for t in tiers)
                and h.get("run_conclusion") == "success" and not h.get("jobs_not_succeeded")
                and not h.get("other_runs_of_the_commit_not_green") and not h.get("failing_tests")
                else "red")
        if h.get("verdict") != want:
            bad.append(f"{n}: the hosted block says {h.get('verdict')} and its tiers, jobs and "
                       f"runs give {want}")
    return bad


def verify(data: bytes, repo: Path = ROOT, collected: str | None = None) -> dict:
    """{state, verdict, problems, notes}. state: consistent, inconsistent, not_in_clone."""
    res = {"state": "inconsistent", "verdict": None, "commit": None, "problems": [], "notes": []}
    bad, notes = res["problems"], res["notes"]
    try:
        b = json.loads(data)
        commit, tree = b["commit"], b["tree"]
        text, said = b["rows_file"]["text"], b["rows_file"]["sha256"]
        block = b["junit"]
        if b["schema"] != SCHEMA or not isinstance(text, str):
            raise KeyError
    except (ValueError, KeyError, TypeError):
        bad.append(f"not a bundle of schema {SCHEMA}")
        return res
    res["commit"] = commit
    if not in_clone(commit, repo):
        res["state"] = "not_in_clone"
        bad.append(f"commit {commit} is not in this clone; nothing about it can be recomputed "
                   "here")
        return res
    if sha256(text.encode()) != said:
        bad.append("the rows are not the bytes the bundle hashes")
    if b["rows_file"].get("name") != f"{commit}.jsonl":
        bad.append(f"the rows file is named {b['rows_file'].get('name')}, not {commit}.jsonl")
    try:
        rows = parse_rows(text)
    except ValueError:
        bad.append("the rows file holds no row or a line that is not a row")
        return res
    if b["rows_file"].get("rows") != len(rows):
        bad.append(f"the bundle counts {b['rows_file'].get('rows')} row(s) and holds {len(rows)}")
    if tree_of(commit, repo) != tree:
        bad.append(f"git gives tree {tree_of(commit, repo)} for {commit[:12]}, the bundle {tree}")
    content = ft.content_tree_sha256(commit, repo)
    if b.get("content_tree_sha256") != content:
        bad.append("the contents hash of the bundle is not the one git gives for the commit")
    for i, r in enumerate(rows):
        bad += row_problems(i, r, commit, tree)
    cases = None
    if block is None:
        notes.append("no JUnit report was exported: the test names behind the counts are in "
                     "no file")
    elif "left_out" in block:
        notes.append(f"the JUnit report was left out at export ({block['left_out']})")
    else:
        cases, i = block.get("cases"), block.get("of_row")
        if not isinstance(cases, list) or not all(
                isinstance(c, str) and c.partition("\t")[0] in OUTCOMES for c in cases):
            bad.append("the case list is not a list of `outcome<TAB>id` lines")
            cases = None
        elif cases_sha256(cases) != block.get("cases_sha256"):
            bad.append("the case list is not the bytes the bundle hashes")
        elif cases != sorted(cases, key=lambda c: c.partition("\t")[::-2]):
            bad.append("the case list is not sorted by id")
        if cases is not None:
            row = rows[i - 1] if isinstance(i, int) and 1 <= i <= len(rows) else None
            j, _ = junit_row(rows, block.get("report_timestamp"))
            if row is None or j != i - 1:
                bad.append(f"the report is said to be of row {i}; by source and time it is "
                           + ("of none" if j is None else f"of row {j + 1}"))
            elif counts_of(cases) != masked_tests(row.get("tests")):
                bad.append(f"the case list counts {_short(counts_of(cases))} and row {i} says "
                           f"{_short(row.get('tests'))}")
    about = receipts_about(content, repo)
    counted = sorted({n for r in rows for n in ft.row_collected(r) if n is not None})
    for p, r in sorted(about.items()):
        n = (ft.tests_of(r) or {}).get("collected")
        for got in counted:
            if got != n:
                bad.append(f"a row collected {got} test(s) and {p}, about these contents, "
                           f"collected {n}: not the same suite")
    notes.append(f"{len(about)} receipt(s) in this clone's tree are about these contents"
                 + (" and collected what the rows collected" if about else
                    ": the number collected was compared with nothing"))
    stored = {sha256(_git("show", f"HEAD:{p}", repo=repo).stdout.encode()) for p in about}
    for i, r in enumerate(rows):
        for t in (r.get("hosted") or {}).get("tiers", []) if r.get("source") == "hosted" else []:
            if t.get("receipt_stored"):
                notes.append(f"row {i + 1}, hosted run {r.get('run_id')}, {t.get('tier')} receipt "
                             f"{str(t.get('sha256'))[:16]}: "
                             + ("these bytes are in this clone's tree" if t.get("sha256") in stored
                                else "not in this clone's tree; the run can be read on GitHub"))
    if collected is not None:
        ids = collected_ids(collected)
        if cases is None:
            bad.append("--collected was given and the bundle holds no case list")
        elif ids != sorted(c.partition("\t")[2] for c in cases):
            mine, theirs = set(ids), {c.partition("\t")[2] for c in cases}
            bad.append(f"the cases are not the ids collected: {len(theirs - mine)} case(s) were "
                       f"not collected and {len(mine - theirs)} collected id(s) are no case"
                       + "".join(f"; e.g. {x}" for x in sorted(theirs ^ mine)[:2]))
        else:
            notes.append(f"the {len(ids)} case ids are the ids collected")
    full = [r for r in rows if r.get("full")]
    if not full:
        bad.append("no row is a full run of the test tier")
    if bad:
        return res
    last = full[-1]
    res.update(state="consistent", verdict=last["verdict"])
    notes.append(f"{len(rows)} row(s), {len(full)} full; last full row: {last.get('source')}, "
                 f"finished {last.get('finished_utc')}, {last['verdict']}"
                 + (f"; {sum(r['verdict'] != 'green' for r in full[:-1])} earlier full row(s) "
                    "were red" if any(r["verdict"] != "green" for r in full[:-1]) else ""))
    if b.get("said_by"):
        notes.append(f"said by: {b['said_by']} (typed at export; nothing checks it)")
    notes.append("consistent means every part that can be recomputed from the commit was, and "
                 "agrees. It does not show that the run took place: a local row is taken as "
                 "written, a hosted row can be read again from the run it names")
    return res


def _short(t) -> str:
    if not isinstance(t, dict):
        return str(t)
    return (f"{t.get('collected')} collected, {t.get('passed')} passed, "
            f"{len(t.get('failed') or [])} failed, {len(t.get('errors') or [])} errored, "
            f"{t.get('skipped')} skipped")


def verify_cmd(path: Path, repo: Path = ROOT, collected: Path | None = None, out=print) -> int:
    res = verify(path.read_bytes(), repo, collected.read_text() if collected else None)
    tag = "final head export verify"
    for p in res["problems"]:
        out(f"{tag}: {'BLOCKED' if res['state'] == 'not_in_clone' else 'REFUSED'} ({p})")
    for n in res["notes"]:
        out(f"{tag}: note ({n})")
    if res["state"] == "consistent":
        out(f"{tag}: consistent, {res['verdict'].upper()} at {res['commit'][:12]} "
            f"(SHA-256 of the bundle {sha256(path.read_bytes())}); nothing was written")
    return exit_of(res)


def exit_of(res: dict) -> int:
    if res["state"] == "not_in_clone":
        return BLOCKED
    if res["state"] != "consistent":
        return REFUSED
    return OK if res["verdict"] == "green" else RED


# ------------------------------------------------------------------ the tracked store


def stored_path(data: bytes, commit: str) -> str:
    return f"{ci.CI_DIR}/{STORE}/{commit}/{sha256(data)[:16]}.json"


def store(path: Path, repo: Path = ROOT, out=print) -> int:
    tag = "final head export store"
    data = path.read_bytes()
    res = verify(data, repo)
    if res["state"] != "consistent":
        for p in res["problems"]:
            out(f"{tag}: REFUSED ({p})")
        out(f"{tag}: nothing was written")
        return exit_of(res)
    commit, head = res["commit"], ft.head_of(repo)[0]
    if commit != head and _git("merge-base", "--is-ancestor", commit, head, repo=repo).returncode:
        out(f"{tag}: REFUSED ({commit[:12]} is neither HEAD nor an ancestor of HEAD: rows of a "
            "commit are stored by a descendant of it); nothing was written")
        return REFUSED
    rel = stored_path(data, commit)
    dest = repo / rel
    if dest.exists():
        same = dest.read_bytes() == data
        out(f"{tag}: " + (f"{rel} already holds these bytes; nothing was written" if same else
                          f"REFUSED ({rel} exists with other bytes; a stored file is not replaced)"))
        return OK if same else REFUSED
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    out(f"{tag}: wrote {rel} ({res['verdict']} at {commit[:12]}); the commit that adds it is a "
        "new head, and nothing here speaks for that head")
    return OK


def stored_files(repo: Path = ROOT) -> list[str]:
    d = repo / ci.CI_DIR / STORE
    return sorted(p.relative_to(repo).as_posix() for p in d.glob("*/*") if p.is_file()) \
        if d.is_dir() else []


def history(repo: Path = ROOT) -> dict[str, list[tuple[str, str]]]:
    """path -> [(commit, status)] oldest first, for every path the directory ever held."""
    log = _git("log", "--reverse", "--no-renames", "--name-status", "--format=commit %H", "--",
               f"{ci.CI_DIR}/{STORE}", repo=repo).stdout
    out: dict[str, list[tuple[str, str]]] = {}
    commit = None
    for line in log.splitlines():
        if line.startswith("commit "):
            commit = line.split()[1]
        elif "\t" in line:
            status, path = line.split("\t", 1)
            out.setdefault(path, []).append((commit, status))
    return out


def check(repo: Path = ROOT, out=print) -> int:
    tag = "final head local"
    rc = OK
    hist = history(repo)
    shallow = _git("rev-parse", "--is-shallow-repository", repo=repo).stdout.strip() == "true"
    files = stored_files(repo)
    for rel in sorted(set(hist) - set(files)):
        if BUNDLE_PATH.match(rel):
            out(f"{tag}: PROBLEM ({rel} was stored and is no longer in the tree: a stored file "
                "is not removed)")
            rc = RED
    by_commit: dict[str, dict[str, str]] = {}
    for rel in files:
        m = BUNDLE_PATH.match(rel)
        data = (repo / rel).read_bytes()
        problems, notes = [], []
        if not m:
            problems.append("not a path <commit>/<16 hex>.json")
        elif m.group(2) != sha256(data)[:16]:
            problems.append("the file is not the bytes its name is the hash of")
        res = verify(data, repo)
        if m and res["commit"] != m.group(1):
            problems.append(f"the bundle is of {res['commit']}, not of the commit its directory "
                            "names")
        if res["state"] == "not_in_clone" and shallow:
            notes.append("the commit is not in this shallow clone; nothing was recomputed")
        elif res["state"] != "consistent":
            problems += res["problems"]
        if m and res["state"] == "consistent":
            added = [c for c, s in hist.get(rel, []) if s == "A"]
            other = [f"{s} in {c[:12]}" for c, s in hist.get(rel, []) if s != "A"]
            if other:
                problems.append(f"the history of the file is not one addition ({', '.join(other)})")
            if not added:
                head = ft.head_of(repo)[0]
                if res["commit"] != head and _git("merge-base", "--is-ancestor", res["commit"],
                                                  head, repo=repo).returncode:
                    problems.append("the bundle's commit is neither HEAD nor an ancestor of HEAD")
                notes.append("not in a commit yet")
            for c in added:
                if c == res["commit"] or _git("merge-base", "--is-ancestor", res["commit"], c,
                                              repo=repo).returncode:
                    problems.append(f"added by {c[:12]}, which is not a descendant of the commit "
                                    "the rows are about")
            block = json.loads(data).get("junit") or {}
            if "cases_sha256" in block:
                by_commit.setdefault(res["commit"], {})[rel] = block["cases_sha256"]
        for p in problems:
            out(f"{tag}: PROBLEM ({rel}: {p})")
        if problems:
            rc = RED
            continue
        out(f"{tag}: {rel}: " + ("; ".join(notes) if res["state"] != "consistent" else
            f"consistent, {res['verdict']} at {res['commit'][:12]}"
            + "".join(f"; {n}" for n in notes)))
    for commit, lists in sorted(by_commit.items()):
        if len(lists) > 1:
            same = len(set(lists.values())) == 1
            out(f"{tag}: {len(lists)} bundles of {commit[:12]} hold a case list and "
                + ("the lists are equal: the same ids with the same outcomes" if same else
                   "the lists DIFFER: the runs did not have the same ids or outcomes"))
    if not files:
        out(f"{tag}: nothing is stored under {ci.CI_DIR}/{STORE}/")
    if shallow:
        out(f"{tag}: note (shallow clone: the history read is the part this clone holds)")
    return rc


# ------------------------------------------------------------------ rehearsal in scratch clones

ID = ("-c", "user.name=rehearsal", "-c", "user.email=rehearsal" + "@" + "example.invalid",
      "-c", "commit.gpgsign=false")
# Dates and names are fixed in the environment, which git reads before any configuration:
# the commits of a scratch clone then have the same names on every machine and under any
# wrapper of git, and the record that quotes them is the same file.
_WHO = {"NAME": "rehearsal", "EMAIL": "rehearsal" + "@" + "example.invalid",
        "DATE": "2000-01-01T00:00:00Z"}
DATES = {f"GIT_{role}_{k}": v for role in ("AUTHOR", "COMMITTER") for k, v in _WHO.items()}


def _sgit(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", *ID, *args], cwd=repo, capture_output=True, text=True, check=False,
                       env={**os.environ, **DATES})
    if p.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip()


def scratch_clone(source: Path, parent: Path, commit: str) -> Path:
    """A clone that shares objects with `source`, on a branch at `commit`, with only the
    store directory checked out."""
    repo = parent / "clone"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(source), str(repo)],
                   check=True, capture_output=True)
    _sgit(repo, "sparse-checkout", "set", "--no-cone", f"/{ci.CI_DIR}/{STORE}/")
    _sgit(repo, "checkout", "-q", "-b", "rehearsal", commit)
    return repo


def _mutations(b: dict, other_commit: str) -> list[tuple[str, dict]]:
    """One bundle per rule of `verify`, each differing from `b` in what the name says and
    re-hashed where a hash would otherwise be the first thing to disagree."""
    def copy():
        return json.loads(json.dumps(b))

    def rows_of(x):
        return [json.loads(line) for line in x["rows_file"]["text"].splitlines() if line.strip()]

    def put(x, rows):
        x["rows_file"]["text"] = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
        x["rows_file"]["sha256"] = sha256(x["rows_file"]["text"].encode())
        return x

    def local(rows):
        return next(r for r in rows if r.get("source") == "local")

    def hosted(rows):
        return next(r for r in rows if r.get("source") == "hosted")

    def tier(rows):
        return hosted(rows)["hosted"]["tiers"][0]

    has = {r.get("source") for r in rows_of(b)}
    out = []
    x = copy()
    x["rows_file"]["text"] = x["rows_file"]["text"].replace('"passed": ', '"passed": 1', 1)
    out.append(("rows edited, hash kept", x))
    if "local" in has:
        x = copy()
        rows = rows_of(x)
        local(rows)["tests"]["passed"] += 1
        local(rows)["tests"]["collected"] += 1
        out.append(("a local row counts one more passed test, rows re-hashed", put(x, rows)))
        x = copy()
        rows = rows_of(x)
        row = local(rows)
        if row.get("verdict") == "green":
            row.update(exit_code=1)
        else:
            # a red row already has the exit code its verdict gives; the same rule is broken
            # from the other side, so a stored red run gets a control that still changes something
            row.update(verdict="green")
        out.append(("a local row exited 1 and still says green, rows re-hashed", put(x, rows)))
        x = copy()
        rows = rows_of(x)
        local(rows)["pytest_environment_set"] = ["PYTEST_ADDOPTS"]
        out.append(("a full local row had a pytest variable set, rows re-hashed", put(x, rows)))
    # D203: a bundle whose rows are all hosted (the local rows of d1f32ae39 were lost with
    # their clones) had no control of its own, and the three above raised on it
    if "hosted" in has and (hosted(rows_of(b)).get("hosted") or {}).get("tiers"):
        x = copy()
        rows = rows_of(x)
        row = hosted(rows)
        h = row["hosted"]
        # The control must construct the stated adversarial case even when the
        # stored bundle itself is red. First make every other hosted field the
        # green one it claims to be, then break exactly the tier flag named by
        # the control. Merely flipping that flag in an already-red row changes
        # nothing and would rehearse a vacuous control.
        row["verdict"] = "green"
        h.update(verdict="green", run_conclusion="success", jobs_not_succeeded=[],
                 other_runs_of_the_commit_not_green=[], failing_tests=[], steps_not_passed=[])
        for t in h.get("tiers") or []:
            tests = t.get("tests")
            if isinstance(tests, dict):
                skipped = tests.get("skipped") or 0
                tests.update(passed=(tests.get("collected") or 0) - skipped, failed=[], errors=[])
            t.update(green=True, tests_green=True, steps_not_passed=[])
        tier(rows)["tests_green"] = False
        out.append((("a hosted row has a tier whose tests are not green and still says green, "
                    "rows re-hashed"), put(x, rows)))
        x = copy()
        rows = rows_of(x)
        hosted(rows)["run_id"] = None
        out.append(("a hosted row names no run, rows re-hashed", put(x, rows)))
        x = copy()
        rows = rows_of(x)
        tier(rows)["commit"] = other_commit
        out.append(("a hosted row holds a receipt of another commit, rows re-hashed",
                    put(x, rows)))
    x = copy()
    rows = rows_of(x)
    for r in rows:
        r["commit"] = other_commit
    x["commit"] = other_commit
    x["rows_file"]["name"] = f"{other_commit}.jsonl"
    out.append(("the rows moved to another commit of the clone, rows re-hashed", put(x, rows)))
    x = copy()
    x["content_tree_sha256"] = sha256(b"other contents")
    out.append(("another contents hash", x))
    x = copy()
    rows = rows_of(x)
    for r in rows:
        r["commit"] = "0" * 40
    x["commit"] = "0" * 40
    x["rows_file"]["name"] = f"{'0' * 40}.jsonl"
    out.append(("a commit that no clone holds, rows re-hashed", put(x, rows)))
    if isinstance(b.get("junit"), dict) and "cases" in b["junit"]:
        x = copy()
        x["junit"]["cases"] = x["junit"]["cases"][1:]
        x["junit"]["cases_sha256"] = cases_sha256(x["junit"]["cases"])
        out.append(("one case removed, cases re-hashed", x))
        x = copy()
        x["junit"]["cases"][0] = "failed\t" + x["junit"]["cases"][0].partition("\t")[2]
        x["junit"]["cases_sha256"] = cases_sha256(x["junit"]["cases"])
        out.append(("one case turned failed, cases re-hashed", x))
        x = copy()
        x["junit"]["cases"][0] = x["junit"]["cases"][0] + "x"
        out.append(("one case renamed, hash kept", x))
    return out


def _dump(b: dict) -> bytes:
    return (json.dumps(b, indent=1, ensure_ascii=False) + "\n").encode()


def rehearse_one(rel: str, source: Path = ROOT) -> dict:
    """Import and tracked path of one stored bundle, in a scratch clone at its commit."""
    data = (source / rel).read_bytes()
    b = json.loads(data)
    commit = b["commit"]
    rec = {"bundle": rel, "sha256": sha256(data), "commit": commit,
           "case_ids_sha256": ids_sha256([c.partition("\t")[2] for c in b["junit"]["cases"]])
           if isinstance(b.get("junit"), dict) and "cases" in b["junit"] else None}
    base = ft.local_dir(source).parent / EXPORT_DIR
    base.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="rehearsal-", dir=base))
    try:
        repo = scratch_clone(source, tmp, commit)
        lines: list[str] = []

        def step(name: str, expected: int, rc: int) -> dict:
            said = next((x for x in lines if "REFUSED" in x or "PROBLEM" in x or "BLOCKED" in x), "")
            s = {"step": name, "expected_exit": expected, "exit": rc, "as_expected": rc == expected,
                 "first_refusal": re.sub(r"^[^(]*\(|\)[^)]*$", "", said)[:240] or None}
            lines.clear()
            return s

        # 1. the import: a third party reads the file in a clone that holds the commit
        res = verify(data, repo)
        want = OK if res["verdict"] == "green" else RED
        rec["import"] = {"expected_exit": want, "exit": exit_of(res), "state": res["state"],
                         "verdict": res["verdict"], "problems": res["problems"],
                         "as_expected": exit_of(res) == want and res["state"] == "consistent"}
        parent = _sgit(repo, "rev-parse", f"{commit}^")
        rec["import_controls"] = []
        for name, x in _mutations(b, parent):
            r = verify(_dump(x), repo)
            expect = BLOCKED if x["commit"] == "0" * 40 else REFUSED
            rec["import_controls"].append(
                {"control": name, "expected_exit": expect, "exit": exit_of(r),
                 "as_expected": exit_of(r) == expect,
                 "first_refusal": (r["problems"] or [None])[0]})
        # 2. the gate of the scratch clone reads its own git directory: an import opens nothing
        problems, _ = ft.gate_problems(repo)
        rec["gate_after_import"] = {"refuses": bool(problems),
                                    "rows_in_the_git_directory": len(ft.rows_of(commit, repo))}
        # 3. the tracked path, from a head that holds no store
        path = []
        f = tmp / "bundle.json"
        f.write_bytes(data)
        path.append(step("store at the commit itself (its child will carry the file)", OK,
                         store(f, repo, out=lines.append)))
        path.append(step("store the same bytes again", OK, store(f, repo, out=lines.append)))
        path.append(step("check before the commit", OK, check(repo, out=lines.append)))
        _sgit(repo, "add", "-A", f"{ci.CI_DIR}/{STORE}")
        _sgit(repo, "commit", "-qm", "store the rows of the parent")
        path.append(step("check after the commit that adds it", OK, check(repo, out=lines.append)))
        child = _sgit(repo, "rev-parse", "HEAD")
        side = _sgit(repo, "commit-tree", f"{commit}^{{tree}}", "-p", commit, "-m", "a side commit")
        x = json.loads(data)
        rows = [json.loads(line) for line in x["rows_file"]["text"].splitlines() if line.strip()]
        for r in rows:
            r["commit"] = side
        x["commit"] = side
        x["rows_file"].update(name=f"{side}.jsonl",
                              text="".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
        x["rows_file"]["sha256"] = sha256(x["rows_file"]["text"].encode())
        g = tmp / "side.json"
        g.write_bytes(_dump(x))
        path.append(step("store rows of a commit that HEAD does not descend from", REFUSED,
                         store(g, repo, out=lines.append)))
        placed = repo / stored_path(g.read_bytes(), side)
        placed.parent.mkdir(parents=True)
        placed.write_bytes(g.read_bytes())
        path.append(step("check with such a file placed by hand", RED,
                         check(repo, out=lines.append)))
        shutil.rmtree(placed.parent)
        stored = repo / stored_path(data, commit)
        stored.write_bytes(data.replace(b"green", b"red", 1) if b"green" in data
                           else data + b" ")
        path.append(step("check after a stored file was edited in place", RED,
                         check(repo, out=lines.append)))
        _sgit(repo, "add", "-A", f"{ci.CI_DIR}/{STORE}")
        _sgit(repo, "commit", "-qm", "edit a stored file")
        stored.write_bytes(data)
        _sgit(repo, "add", "-A", f"{ci.CI_DIR}/{STORE}")
        _sgit(repo, "commit", "-qm", "put the bytes back")
        path.append(step("check after the edit was committed and the bytes put back", RED,
                         check(repo, out=lines.append)))
        _sgit(repo, "reset", "-q", "--hard", child)
        _sgit(repo, "rm", "-q", "-r", f"{ci.CI_DIR}/{STORE}")
        _sgit(repo, "commit", "-qm", "remove a stored file")
        path.append(step("check after a stored file was removed by a commit", RED,
                         check(repo, out=lines.append)))
        rec["tracked_path"] = path
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rec["all_as_expected"] = (rec["import"]["as_expected"]
                              and all(c["as_expected"] for c in rec["import_controls"])
                              and rec["gate_after_import"]["refuses"]
                              and all(s["as_expected"] for s in rec["tracked_path"]))
    return rec


def rehearsal(source: Path = ROOT, collected: str | None = None,
              carried: dict | None = None) -> dict:
    files = [p for p in stored_files(source) if BUNDLE_PATH.match(p)]
    recs = [rehearse_one(p, source) for p in files]
    block = carried
    if collected is not None:
        ids = collected_ids(collected)
        block = {"what": "the node ids `pytest --collect-only -q -o addopts=` printed in a "
                         "checkout of the commit, named as a JUnit report names them, masked "
                         "and sorted; given to `rehearse --write --collected` once and carried "
                         "by later runs. Equal hashes mean the cases of a bundle are the ids "
                         "collected",
                 "commit": sorted({r["commit"] for r in recs}),
                 "ids": len(ids), "ids_sha256": ids_sha256(ids)}
    if block is not None:
        block = {**block, "equal_to_the_case_ids_of": [r["bundle"] for r in recs if
                 r["case_ids_sha256"] == block.get("ids_sha256")]}
        # D203: the ids were collected in a checkout of block["commit"]; a bundle of another
        # commit, or one that holds no case list (hosted rows only), is not compared with
        # them and says so, where it used to be counted as a difference
        of = block.get("commit") or []
        block["not_compared"] = [r["bundle"] for r in recs
                                 if r["case_ids_sha256"] is None or r["commit"] not in of]
        for r in recs:
            if r["bundle"] in block["not_compared"]:
                r["cases_are_the_ids_collected"] = None
                continue
            r["cases_are_the_ids_collected"] = r["bundle"] in block["equal_to_the_case_ids_of"]
            r["all_as_expected"] = r["all_as_expected"] and r["cases_are_the_ids_collected"]
    return {"schema": REHEARSAL_SCHEMA, "collected_ids": block,
            "what": "every stored bundle read in a scratch clone at its commit (shared objects, "
                    "only the store checked out), with one changed copy per rule of `verify`; "
                    "then stored, committed and checked there, with one step per rule of the "
                    "store. Scratch commits carry a fixed date, so a rerun gives these bytes. "
                    "No test is run and no row is written in any git directory",
            "exit_codes": {"0": "consistent and green, or ok", "1": "consistent and red, or a "
                           "problem of the store", "2": "refused", "3": "the commit is not in "
                           "the clone"},
            "bundles": recs,
            "all_as_expected": bool(recs) and all(r["all_as_expected"] for r in recs)}


def rehearse_cmd(mode: str, repo: Path = ROOT, collected: Path | None = None, out=print) -> int:
    f = repo / ci.CI_DIR / STORE / REHEARSAL
    carried = None
    if f.is_file():
        try:
            carried = json.loads(f.read_text()).get("collected_ids")
        except ValueError:
            carried = None
    rec = rehearsal(repo, collected.read_text() if collected else None, carried)
    text = json.dumps(rec, indent=1, ensure_ascii=False) + "\n"
    tag = "final head export rehearsal"
    for r in rec["bundles"]:
        n = 1 + len(r["import_controls"]) + 1 + len(r["tracked_path"])
        out(f"{tag}: {r['bundle']}: {n} step(s), "
            + ("all as expected" if r["all_as_expected"] else "NOT as expected"))
    if not rec["bundles"]:
        out(f"{tag}: nothing is stored, nothing was rehearsed")
    if mode == "--write":
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        out(f"wrote {ci.CI_DIR}/{STORE}/{REHEARSAL}")
    elif not f.is_file() or f.read_text() != text:
        out(f"{tag}: STALE ({ci.CI_DIR}/{STORE}/{REHEARSAL} is not what a rerun gives)")
        have = f.read_text().splitlines() if f.is_file() else []
        for n, (x, y) in enumerate(zip(have, text.splitlines()), 1):
            if x != y:                         # the first lines that differ, to say which step
                out(f"{tag}: line {n}: committed `{x.strip()[:160]}`, rerun `{y.strip()[:160]}`")
                break
        return RED
    return OK if rec["all_as_expected"] else RED


def _opt(args: list[str], name: str) -> str | None:
    return args[args.index(name) + 1] if name in args[:-1] else None


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    repo = Path(_opt(args, "--repo") or ROOT).resolve()
    if cmd == "check":
        return check(repo)
    if cmd == "export":
        src, dest = _opt(args, "--from"), _opt(args, "--out")
        return export(_opt(args, "--commit"), Path(src).resolve() if src else None,
                      Path(dest).resolve() if dest else None, repo, _opt(args, "--said-by"))
    if cmd in ("verify", "store") and len(args) > 1 and not args[1].startswith("--"):
        f = Path(args[1])
        if not f.is_file():
            print(f"final head export: no file {args[1]}")
            return REFUSED
        if cmd == "store":
            return store(f, repo)
        col = _opt(args, "--collected")
        return verify_cmd(f, repo, Path(col) if col else None)
    if cmd == "rehearse" and len(args) > 1 and args[1] in ("--write", "--check"):
        col = _opt(args, "--collected")
        return rehearse_cmd(args[1], repo, Path(col) if col else None)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
