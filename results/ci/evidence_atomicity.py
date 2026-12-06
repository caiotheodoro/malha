"""Which commit each piece of closing evidence is about, and what was committed after it (D178).

    uv run python results/ci/evidence_atomicity.py read --rev SHA --wave w10   # one head, printed; reads git objects only
    uv run python results/ci/evidence_atomicity.py gate [--wave w12]           # HEAD of the open wave; exit 0 or 2; reads only
    uv run python results/ci/evidence_atomicity.py graph                       # the dependency graph, printed
    uv run python results/ci/evidence_atomicity.py write                       # the record of the archived closed waves
    uv run python results/ci/evidence_atomicity.py --check                     # the record is what git gives; the graph holds

The D107 closing order runs the receipts on one commit and then adds commits. A closed
head therefore always cites evidence of an ancestor, and every closing gate accepts
that through one comparison: the hash of the tracked tree without results/ci/ (D080) is
the same at the head and in the receipt. The comparison says nothing about three things.

  - Which commit. A receipt names the commit it was run on. No gate asked whether that
    commit exists, is in the history of the head, or has the contents the receipt's own
    hash field states. A receipt of a commit on another line of history with equal
    contents outside results/ci/, and a receipt whose hash field was written for another
    commit than the one it names, both read as evidence of the head.
  - What was committed in between. results/ci/ holds programs, renderings, archives and
    records that the validation steps and the suite read (D166, D167). The hash leaves
    all of it out, so a commit after the receipts that changes any of it is invisible to
    every hash gate; wave 10 was pushed that way with its suite red (D168). D167 runs the
    tests that can read the directory and D168 asks for a run of the suite at the head.
    Neither says which bytes moved, and the other steps of a tier are not run again.
  - Whether the pieces are about each other. The record of the fresh clone names the
    local receipt by hash, the observation names the hosted receipts, the ledger row
    names the receipts and the closing record, the step-5 record names every file. Each
    is held by a different program, at HEAD, from the working tree. Nothing reads them
    as one graph from the objects of a commit, so nothing could be said about a head
    that is not checked out.

The rule this script holds. Evidence run on a commit R is evidence of a head H when R is
H or an ancestor of H, the hash R's receipt states is the hash of R and of H, the slot
bytes are not a stored or archived receipt moved across a wave boundary, and every
commit after R up to H has one parent and changes nothing but the closing writes of the
wave: the five slot files, the closing record, the outcome, the ledger, failed evidence
of the wave's walks, and the step-5 record with its rendering. Then the bytes that
differ between the tree a step ran on and the head are exactly the files the closing
order itself writes, and what reads those is the business of D167 and D168. A commit in
between that changes any other path, under results/ci/ or not, changed back later or
not, means the head cites a run of a tree it is not: the receipts are run again.

Receipts may name different commits (a row written to the ledger between the push and
the local run moves HEAD and not origin). That is reported and is not a failure: each
run commit is held to the rule on its own, so two run commits differ in closing writes
only.

RULES below are the checks; GRAPH is what depends on what, each edge with the rule or
the function of another program that holds it. `--check` fails when an edge names a
rule or a function that does not exist, when the graph has a cycle, or when a piece
depends on one that a later step of the order writes.

Everything is read from git objects of the commit given, never from the working tree,
so a head can be read where it is not checked out and the record of an archived wave
does not move with HEAD. Nothing is typed but the names of paths, rules and steps. The
record lists the waves `results/ci/INDEX.json` holds as archived and closed, each at
its integrated head. It is no receipt and validates no tree: it says which commit the
evidence of a closed head is about and what was committed after it.

The script sits under results/ci/ for the reason closing_record.py does: a receipt is
about the tracked tree without this directory. Its tests are source.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fresh_clone_receipt as fc  # noqa: E402
import release_ordering as ro  # noqa: E402

ci = ro.ci
DECISION = "D178"
SCHEMA = "malha-evidence-atomicity/1"
CI = ci.CI_DIR + "/"
RECORD = f"{CI}evidence_atomicity/ATOMICITY.json"
NOTE = f"{CI}evidence_atomicity/README.md"
INDEX = f"{CI}INDEX.json"
SHA = re.compile(r"[0-9a-f]{40}")
OK, REFUSED = 0, 2
HOSTED = tuple(ci.ACTIONS_RECEIPTS.values())

RULES = {
    "evidence_present": "every file of the closing evidence is in the commit",
    "run_commit_known": "a receipt names a commit this repository holds",
    "run_commit_on_history": "the commit a receipt was run on is the head or an ancestor of it",
    "receipt_hash_is_of_its_commit": "the content hash a receipt states is the hash of the commit "
                                     "it names, and of the head",
    "slot_receipt_not_moved": "a receipt in the slot is neither byte-identical to stored evidence "
                              "nor a run made before the latest archived wave",
    "closing_writes_only": "every commit after a run commit, up to the head, has one parent and "
                           "changes only the closing writes of the wave",
    "fresh_run_binds_local": "the fresh-clone record names the local receipt by its bytes and its commit",
    "observation_binds_hosted": "the observation names each hosted receipt by its bytes, its commit "
                                "and a successful run at the branch head it read",
    "ledger_binds_slot": "the last row of the ledger is `receipts_closed`, about the head's contents, "
                         "and names the receipts and the closing record by their bytes",
    "entry_precedes_runs": "the pushed-head entry of the ledger is a strict ancestor of every run "
                           "commit and has the head's contents",
    "closure_names_evidence": "the step-5 record says closed and names every other file of the "
                              "evidence by its bytes",
}

# piece of evidence -> the step of the order that writes it (results/ci/closure_fixedpoint.py ORDER)
WRITTEN_BY = {
    "pushed_head_entry": "pushed_head_entry",
    "local_receipt": "local_receipt",
    "fresh_clone_run": "local_receipt",
    "hosted_receipts": "hosted_receipts",
    "observation": "hosted_receipts",
    "closing_record": "closing_record",
    "ledger_row": "outcome",
    "outcome": "outcome",
    "closure_record": "release_close",
}
# (piece, what it depends on, how the dependency is stated, who holds it)
# a holder is a rule of this script, or "file.py:function" of another program
GRAPH = (
    ("local_receipt", "pushed_head_entry", "run on a descendant of the entry", "entry_precedes_runs"),
    ("hosted_receipts", "pushed_head_entry", "run on a descendant of the entry", "entry_precedes_runs"),
    ("fresh_clone_run", "local_receipt", "SHA-256 of the receipt, commit", "fresh_run_binds_local"),
    ("observation", "hosted_receipts", "SHA-256 of each receipt, commit, run", "observation_binds_hosted"),
    ("closing_record", "local_receipt", "rendered from the receipt", "results/ci/closing_record.py:render"),
    ("closing_record", "hosted_receipts", "rendered from the receipts", "results/ci/closing_record.py:render"),
    ("closing_record", "observation", "rendered from the observation", "results/ci/closing_record.py:render"),
    ("ledger_row", "local_receipt", "SHA-256", "ledger_binds_slot"),
    ("ledger_row", "hosted_receipts", "SHA-256", "ledger_binds_slot"),
    ("ledger_row", "closing_record", "SHA-256", "ledger_binds_slot"),
    ("outcome", "ledger_row", "rendered from the ledger",
     "results/ci/closure_fixedpoint.py:outcome_problems"),
    ("closure_record", "local_receipt", "SHA-256", "closure_names_evidence"),
    ("closure_record", "fresh_clone_run", "SHA-256", "closure_names_evidence"),
    ("closure_record", "hosted_receipts", "SHA-256", "closure_names_evidence"),
    ("closure_record", "observation", "SHA-256", "closure_names_evidence"),
    ("closure_record", "closing_record", "SHA-256", "closure_names_evidence"),
    ("closure_record", "ledger_row", "SHA-256", "closure_names_evidence"),
    ("closure_record", "outcome", "SHA-256", "closure_names_evidence"),
)
# what every piece that names a run commit owes the head, whatever else it depends on
TO_THE_HEAD = ("run_commit_known", "run_commit_on_history", "receipt_hash_is_of_its_commit",
               "slot_receipt_not_moved", "closing_writes_only")


def branch_of(wave: str) -> str:
    # the branch the wave's order is walked on (closing_record.CLOSING_BRANCH, D186)
    return _load("closing_record").branch_of(wave)


def record_path(wave: str) -> str:
    return f"{CI}{wave.upper()}_CLOSING.md"


def outcome_path(wave: str) -> str:
    return f"{CI}{wave.upper()}_CLOSING_OUTCOME.md"


def ledger_path(wave: str) -> str:
    return f"{CI}walks/{wave}.jsonl"


def closing_writes(wave: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(exact paths, prefixes): what a commit of the order may change after the receipts ran."""
    return ((*ci.RECEIPTS, ci.OBSERVATION, fc.RECORD, record_path(wave), outcome_path(wave),
             ledger_path(wave), ro.CLOSURE, ro.CLOSURE_NOTE),
            (f"{CI}walks/{wave}/",))


def is_closing_write(path: str, wave: str) -> bool:
    exact, prefixes = closing_writes(wave)
    return path in exact or any(path.startswith(p) for p in prefixes)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)


def blob(repo: Path, rev: str, path: str) -> bytes | None:
    p = _git(repo, "show", f"{rev}:{path}")
    return p.stdout if p.returncode == 0 else None


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _json(b: bytes | None):
    try:
        return None if b is None else json.loads(b)
    except ValueError:
        return None


def commits_after(repo: Path, base: str, head: str) -> list[dict]:
    """Every commit reachable from head and not from base, oldest first, with its parents
    and the paths it changes against its first parent."""
    out = _git(repo, "rev-list", "--reverse", "--parents", f"{base}..{head}").stdout.decode()
    rows = []
    for line in out.splitlines():
        sha, *parents = line.split()
        names = _git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--root",
                     *( [parents[0], sha] if parents else [sha] )).stdout
        rows.append({"commit": sha, "parents": len(parents),
                     "paths": sorted(n.decode("utf-8", "surrogateescape") for n in names.split(b"\0") if n)})
    return rows


def read(repo: Path, rev: str, wave: str) -> dict:
    """The evidence of one head as a graph of facts, with every rule that does not hold."""
    head = _git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}").stdout.decode().strip()
    if not SHA.fullmatch(head):
        raise SystemExit(f"evidence atomicity: `{rev}` is not a commit of this repository")
    bad: list[dict] = []

    def no(rule: str, text: str) -> None:
        assert rule in RULES, rule
        bad.append({"rule": rule, "problem": text})

    head_content = ro.content_digest(head, repo)
    exact, _ = closing_writes(wave)
    blobs = {p: blob(repo, head, p) for p in exact}
    ledger_at_head = blobs[ledger_path(wave)] is not None
    optional = (ro.CLOSURE_NOTE, ledger_path(wave), outcome_path(wave))
    for p in exact:
        if blobs[p] is None and (p not in optional or (p == outcome_path(wave) and ledger_at_head)):
            no("evidence_present", f"{p} is not in the commit")

    # which commit each receipt was run on, and whether the slot bytes are a fresh run of
    # this wave rather than stored evidence moved across a wave boundary. The archive is
    # read from the tree of `head`, not from the checkout: reading an old head cannot be
    # contaminated by a later archive, and reading HEAD cannot be contaminated by the
    # working tree.
    cr = _load("closing_record")
    archived_blobs = ci.archive_blobs(repo, rev=head)
    provenance: dict[str, dict] = {}
    receipts = {p: _json(blobs[p]) for p in ci.RECEIPTS}
    runs: dict[str, str] = {}
    for p, r in receipts.items():
        if blobs[p] is None:
            continue
        provenance[p] = cr.moved_receipt_report(blobs[p], repo, blobs=archived_blobs)
        provenance[p]["open_wave"] = wave
        for problem in provenance[p]["problems"]:
            no("slot_receipt_not_moved", f"{p}: {problem}")
        c = (r or {}).get("commit")
        if not isinstance(c, str) or not SHA.fullmatch(c):
            no("run_commit_known", f"{p} names no commit")
            continue
        runs[p] = c
    distinct = sorted(set(runs.values()))
    after: dict[str, list[dict]] = {}
    for c in distinct:
        named_by = ", ".join(p for p in runs if runs[p] == c)
        if not ro.has_commit(c, repo):
            no("run_commit_known", f"{c[:12]} ({named_by}) is not a commit of this repository")
            continue
        if c != head and not ro.is_ancestor(c, head, repo):
            no("run_commit_on_history", f"{c[:12]} ({named_by}) is not the head {head[:12]} and not an "
                                        "ancestor of it")
            continue
        own = ro.content_digest(c, repo)
        for p in runs:
            if runs[p] != c:
                continue
            stated = receipts[p].get("content_tree_sha256")
            if stated != own:
                no("receipt_hash_is_of_its_commit",
                   f"{p} names {c[:12]} and states a content hash that is not that commit's")
            if stated != head_content:
                no("receipt_hash_is_of_its_commit",
                   f"{p} states a content hash that is not the head's")
        after[c] = commits_after(repo, c, head)
        for row in after[c]:
            if row["parents"] != 1:
                no("closing_writes_only", f"{row['commit'][:12]}, after the run commit {c[:12]}, has "
                                          f"{row['parents']} parents")
            other = [p for p in row["paths"] if not is_closing_write(p, wave)]
            if other:
                no("closing_writes_only",
                   f"{row['commit'][:12]}, after the run commit {c[:12]}, changes "
                   f"{', '.join(other[:4])}{' and more' if len(other) > 4 else ''}: not a closing "
                   f"write of wave {wave}")

    # the fresh-clone record and the local receipt
    fresh = _json(blobs[fc.RECORD])
    if blobs[fc.RECORD] is not None and blobs[ci.RECEIPT] is not None:
        if (fresh or {}).get("receipt_sha256") != sha256(blobs[ci.RECEIPT]):
            no("fresh_run_binds_local", f"{fc.RECORD} names a receipt with other bytes than {ci.RECEIPT}")
        if (fresh or {}).get("commit") != runs.get(ci.RECEIPT):
            no("fresh_run_binds_local", f"{fc.RECORD} and {ci.RECEIPT} name different commits")

    # the observation and the hosted receipts
    obs = _json(blobs[ci.OBSERVATION]) or {}
    if blobs[ci.OBSERVATION] is not None:
        br = next((b for b in obs.get("branches") or [] if b.get("branch") == branch_of(wave)), None)
        green = {r.get("id") for r in (br or {}).get("runs_at_remote_head") or []
                 if r.get("status") == "completed" and r.get("conclusion") == "success"}
        named = {a.get("path"): a for a in obs.get("actions_receipts") or []}
        if br is None:
            no("observation_binds_hosted", f"{ci.OBSERVATION} holds no branch `{branch_of(wave)}`")
        for p in HOSTED:
            if blobs[p] is None:
                continue
            a = named.get(p)
            if a is None:
                no("observation_binds_hosted", f"{ci.OBSERVATION} names no artifact for {p}")
                continue
            if a.get("sha256") != sha256(blobs[p]):
                no("observation_binds_hosted", f"{ci.OBSERVATION} names other bytes for {p}")
            if p in runs and not str(a.get("artifact", "")).endswith(runs[p]):
                no("observation_binds_hosted",
                   f"the artifact named for {p} is not of the commit the receipt names")
            if br is not None and p in runs and br.get("remote_head") != runs[p]:
                no("observation_binds_hosted",
                   f"{p} was run on {runs[p][:12]}; the observation read `{branch_of(wave)}` at "
                   f"{str(br.get('remote_head'))[:12]}")
            if br is not None and a.get("run_id") not in green:
                no("observation_binds_hosted",
                   f"run {a.get('run_id')} named for {p} is not a completed success at the branch "
                   "head the observation read")

    # the ledger: the last row and the pushed-head entry
    entry = None
    rows = None
    if ledger_at_head:
        try:
            rows = [json.loads(ln) for ln in blobs[ledger_path(wave)].decode().splitlines() if ln.strip()]
        except ValueError:
            rows = []
        last = rows[-1] if rows else {}
        if last.get("event") != "receipts_closed":
            no("ledger_binds_slot", f"the last row of {ledger_path(wave)} is not `receipts_closed`")
        else:
            if last.get("content_tree_sha256") != head_content:
                no("ledger_binds_slot", "the `receipts_closed` row is about other contents than the head's")
            files = last.get("files") or {}
            for p in (*ci.RECEIPTS, record_path(wave)):
                if p not in files:
                    no("ledger_binds_slot", f"the `receipts_closed` row does not name {p}")
                elif blobs[p] is not None and files[p] != sha256(blobs[p]):
                    no("ledger_binds_slot", f"the `receipts_closed` row names other bytes for {p}")
            walk = last.get("walk")
            entry = next((r.get("entry") for r in reversed(rows)
                          if r.get("event") == "pushed_head_entry" and r.get("walk") == walk), None)
            if not isinstance(entry, str) or not ro.has_commit(entry, repo):
                no("entry_precedes_runs", f"walk {walk} of the ledger holds no pushed-head entry that "
                                          "is a commit of this repository")
                entry = None
            else:
                if ro.content_digest(entry, repo) != head_content:
                    no("entry_precedes_runs", f"the pushed-head entry {entry[:12]} has other contents "
                                              "than the head")
                for c in distinct:
                    if ro.has_commit(c, repo) and (c == entry or not ro.is_ancestor(entry, c, repo)):
                        no("entry_precedes_runs",
                           f"the run commit {c[:12]} is not a descendant of the pushed-head entry "
                           f"{entry[:12]}: it does not carry the entry")

    # the step-5 record
    closure = _json(blobs[ro.CLOSURE]) or {}
    if blobs[ro.CLOSURE] is not None:
        if closure.get("verdict") != "closed":
            no("closure_names_evidence", f"{ro.CLOSURE} does not say closed")
        named = (closure.get("layer_files_sha256") or {}).get("ci") or {}
        for p in exact:
            if p in (ro.CLOSURE, ro.CLOSURE_NOTE) or blobs[p] is None:
                continue
            if named.get(p) != sha256(blobs[p]):
                no("closure_names_evidence",
                   f"{ro.CLOSURE} " + ("does not name" if p not in named else "names other bytes for") + f" {p}")

    known = [c for c in distinct if c in after]
    return {
        "wave": wave, "head": head, "content_tree_sha256": head_content,
        "run_commits": {p: runs.get(p) for p in ci.RECEIPTS},
        "slot_receipt_provenance": {
            p: {k: v for k, v in provenance[p].items() if k != "problems"}
            for p in provenance},
        "distinct_run_commits": len(distinct),
        "pushed_head_entry": entry,
        "ledger_at_the_head": ledger_at_head,
        "rules_not_applicable": ([] if ledger_at_head else ["ledger_binds_slot", "entry_precedes_runs"]),
        "commits_after_each_run_commit": {
            c: [{"commit": r["commit"], "parents": r["parents"], "paths": r["paths"]} for r in after[c]]
            for c in known},
        "paths_changed_after_the_earliest_run": sorted({p for c in known for r in after[c] for p in r["paths"]}),
        "problems": bad,
        "rules_not_held": sorted({b["rule"] for b in bad}),
        "verdict": "atomic" if not bad else "not_atomic",
    }


def graph_problems(order: tuple[str, ...] | None = None, holders=None) -> list[str]:
    """The graph is a statement about the order; this is what makes it one."""
    bad = []
    pieces = set(WRITTEN_BY)
    for a, b, _, holder in GRAPH:
        for x in (a, b):
            if x not in pieces:
                bad.append(f"graph: `{x}` is written by no step")
        if holder not in RULES and ":" not in holder:
            bad.append(f"graph: edge {a} -> {b} is held by `{holder}`, which is no rule")
    for r in TO_THE_HEAD:
        if r not in RULES:
            bad.append(f"graph: `{r}` is no rule")
    used = {h for *_, h in GRAPH} | set(TO_THE_HEAD) | {"evidence_present"}
    bad += [f"graph: rule `{r}` holds no edge" for r in RULES if r not in used]
    # no cycle: repeatedly remove the pieces that depend on nothing left
    left = {(a, b) for a, b, *_ in GRAPH}
    nodes = set(pieces)
    while True:
        free = {n for n in nodes if not any(a == n for a, _ in left)}
        if not free:
            break
        nodes -= free
        left = {(a, b) for a, b in left if b not in free}
    if nodes:
        bad.append(f"graph: a cycle among {', '.join(sorted(nodes))}")
    if order is None:
        order = _load("closure_fixedpoint").ORDER
    for piece, step in WRITTEN_BY.items():
        if step not in order:
            bad.append(f"graph: `{piece}` is written by `{step}`, which is no step of the order")
    for a, b, *_ in GRAPH:
        sa, sb = WRITTEN_BY.get(a), WRITTEN_BY.get(b)
        if sa in order and sb in order and order.index(sb) > order.index(sa):
            bad.append(f"graph: `{a}` (step `{sa}`) depends on `{b}`, which the later step `{sb}` writes")
    for *_, holder in GRAPH:
        if ":" in holder:
            f, fn = holder.split(":")
            mod = (holders or _load)(Path(f).stem) if (ROOT / f).is_file() else None
            if mod is None or not callable(getattr(mod, fn, None)):
                bad.append(f"graph: the holder `{holder}` does not exist")
    return bad


def _load(name: str):
    key = f"_malha_evidence_atomicity_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def render_graph() -> str:
    lines = ["| piece | written by step | depends on | stated as | held by |", "|---|---|---|---|---|"]
    for a, b, how, holder in GRAPH:
        lines.append(f"| `{a}` | `{WRITTEN_BY[a]}` | `{b}` | {how} | `{holder}` |")
    return "\n".join(lines)


def archived_closed(repo: Path) -> list[dict]:
    idx = json.loads((repo / INDEX).read_text())
    return [w for w in idx["waves"] if w.get("kind") == "archived" and w.get("state") == "closed"]


def build(repo: Path = ROOT) -> dict:
    waves = []
    for w in archived_closed(repo):
        head, about = w["integrated_head"], w.get("receipts_about_commit")
        slot = {(_json(blob(repo, head, p)) or {}).get("commit") for p in ci.RECEIPTS}
        if slot != {about}:
            # closed after the fact: the closing run is not at the integrated head, and the
            # slot there is another wave's; reading it would be reading that wave
            waves.append({"wave": w["wave"], "head": head, "verdict": "not_read",
                          "index_names_the_run_commit": about,
                          "why": "the slot at the integrated head does not hold three receipts of "
                                 "the commit the index names for the wave: the closing run of this "
                                 "wave is not in its integrated head"})
            continue
        f = read(repo, head, w["wave"])
        f["index_names_the_run_commit"] = about
        waves.append(f)
    return {
        "schema": SCHEMA, "decision": DECISION,
        "what": "for each wave results/ci/INDEX.json holds as archived and closed: which commit each "
                "receipt at the integrated head was run on, every commit between that commit and the "
                "head with the paths it changes, and the rules of results/ci/evidence_atomicity.py "
                "that do not hold; read from git objects of the integrated head, not from HEAD",
        "is_not": "a receipt, a validation of any tree, or a statement about the open wave",
        "rules": RULES,
        "closing_writes": "the three receipts, the observation, the fresh-clone record, the closing "
                          "record, the outcome, the ledger and failed evidence of the wave's walks, "
                          "and the step-5 record with its rendering",
        "waves": waves,
    }


def render(rec: dict) -> str:
    out = ["# Evidence atomicity of the closed heads (generated)", "",
           f"Generated by `results/ci/evidence_atomicity.py write` ({rec['decision']}) from "
           f"`{RECORD}`, which is read from git objects of each integrated head. No figure is typed; "
           "`--check` renders it again. It is not a receipt and validates no tree. It says which "
           "commit the evidence of a closed head is about and what was committed after that commit.",
           "", "## The rule", "",
           "Evidence run on a commit is evidence of a head when that commit is the head or an "
           "ancestor of it, the hash the receipt states is the hash of both, the slot bytes are "
           "not a stored or archived receipt moved across a wave boundary, and every commit in "
           "between has one parent and changes only the closing writes of the wave: "
           + rec["closing_writes"] + ".", "",
           "| rule | what it holds |", "|---|---|"]
    out += [f"| `{k}` | {v} |" for k, v in rec["rules"].items()]
    out += ["", "## Waves", "",
            "| wave | integrated head | run commits | commits after the earliest run | paths changed after it | verdict | rules not held |",
            "|---|---|---|---|---|---|---|"]
    for w in rec["waves"]:
        if w["verdict"] == "not_read":
            out.append(f"| {w['wave']} | `{w['head'][:12]}` | | | | `not_read` | |")
            continue
        runs = sorted({c for c in w["run_commits"].values() if c})
        n = max((len(v) for v in w["commits_after_each_run_commit"].values()), default=0)
        out.append(f"| {w['wave']} | `{w['head'][:12]}` | {', '.join(f'`{c[:12]}`' for c in runs) or 'none'} "
                   f"| {n} | {len(w['paths_changed_after_the_earliest_run'])} | `{w['verdict']}` "
                   f"| {', '.join(f'`{r}`' for r in w['rules_not_held']) or 'none'} |")
    for w in rec["waves"]:
        out += ["", f"### Wave {w['wave'][1:]}: `{w['verdict']}`", ""]
        if w["verdict"] == "not_read":
            out.append(f"- Integrated head `{w['head']}`. Not read: {w['why']}.")
            continue
        out.append(f"- Integrated head `{w['head']}`, contents `{w['content_tree_sha256']}`.")
        for p, c in w["run_commits"].items():
            out.append(f"- `{p}` was run on `{c}`." if c else f"- `{p}` names no run commit.")
        out.append("- The ledger is not in this commit, so the two rules about it do not apply: "
                   + ", ".join(f"`{r}`" for r in w["rules_not_applicable"]) + "."
                   if w["rules_not_applicable"] else
                   f"- Pushed-head entry of the last walk: `{w['pushed_head_entry']}`.")
        for c, rows in w["commits_after_each_run_commit"].items():
            out.append(f"- After `{c[:12]}`: {len(rows)} commit(s).")
            out += [f"  - `{r['commit'][:12]}` ({r['parents']} parent(s)): "
                    + ", ".join(f"`{p}`" for p in r["paths"]) for r in rows]
        if w["problems"]:
            out.append("- Not held:")
            out += [f"  - `{b['rule']}`: {b['problem']}" for b in w["problems"]]
        else:
            out.append("- Every rule that applies holds.")
    out += ["", "## The dependency graph", "",
            "Each piece of evidence, the step of the order that writes it, what it depends on and "
            "who holds the dependency: a rule above, or a function of another program.", "",
            render_graph(), "",
            "Every piece that names a run commit also owes the head: "
            + ", ".join(f"`{r}`" for r in TO_THE_HEAD) + ".", ""]
    return "\n".join(out)


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True) + "\n"


def check(repo: Path = ROOT) -> list[str]:
    bad = graph_problems()
    want = build(repo)
    have = (repo / RECORD).read_text() if (repo / RECORD).is_file() else None
    if have is None:
        bad.append(f"{RECORD} is absent")
    elif have != dumps(want):
        bad.append(f"{RECORD} is not what git gives (run `make evidence-atomicity-write`)")
    note = (repo / NOTE).read_text() if (repo / NOTE).is_file() else None
    if note != render(want):
        bad.append(f"{NOTE} is not the rendering of the record")
    return bad


def open_wave() -> str | None:
    cr = _load("closing_record")
    waves = sorted((w for w in cr.WAVES if w not in cr.ARCHIVED), key=lambda w: int(w[1:]))
    return waves[-1] if waves else None


def gate(repo: Path = ROOT, wave: str | None = None, out=print) -> int:
    """HEAD, for the open wave. Reads only."""
    wave = wave or open_wave()
    if wave is None:
        out("evidence atomicity: REFUSED: closing_record.py holds no open wave")
        return REFUSED
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", CI],
                            cwd=repo, capture_output=True, text=True, check=True).stdout
    if status.strip():
        out(f"evidence atomicity: REFUSED: {CI} differs from HEAD in the working tree; the evidence "
            "is read from the commit")
        return REFUSED
    f = read(repo, "HEAD", wave)
    receipt_rows = {
        p: {"status": q["status"], "codes": q["codes"], "stored_sources": q["stored_sources"],
            "last_archive": q["last_archive"], "run_before_last_archive": q["run_before_last_archive"]}
        for p, q in f["slot_receipt_provenance"].items()}
    if f["problems"]:
        out(f"evidence atomicity ({DECISION}): NOT ATOMIC: wave {wave}, HEAD {f['head'][:12]}")
        payload = {"schema": "malha-evidence-atomicity-gate/1", "wave": wave, "head": f["head"],
                   "verdict": "not_atomic", "rules_not_held": f["rules_not_held"],
                   "slot_receipts": receipt_rows,
                   "action": ("do not close or cite this head from these receipts. Leave red, stale "
                              "and moved rows visible; run the open wave's receipt steps at its "
                              "current pushed-head entry, regenerate downstream closing artifacts "
                              "in order, then rerun make slot-transition-gate and make "
                              "evidence-atomicity-gate")}
        out("evidence atomicity: GATE_STATUS " + json.dumps(payload, sort_keys=True))
        for b in f["problems"]:
            out(f"  - {b['rule']}: {b['problem']}")
        out("  the head cites evidence it is not shown to be the tree of; nothing was written")
        return REFUSED
    runs = sorted({c[:12] for c in f["run_commits"].values() if c})
    payload = {"schema": "malha-evidence-atomicity-gate/1", "wave": wave, "head": f["head"],
               "verdict": "atomic", "rules_not_held": [], "slot_receipts": receipt_rows}
    out("evidence atomicity: GATE_STATUS " + json.dumps(payload, sort_keys=True))
    out(f"evidence atomicity ({DECISION}): ok: wave {wave}, HEAD {f['head'][:12]}; receipts run on "
        f"{', '.join(runs)}; {len(f['paths_changed_after_the_earliest_run'])} path(s) changed after the "
        "earliest run, each a closing write")
    return OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", nargs="?", choices=("read", "gate", "graph", "write"))
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--wave")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        bad = check()
        for b in bad:
            print(f"evidence atomicity: {b}")
        if not bad:
            rec = json.loads((ROOT / RECORD).read_text())
            print(f"evidence atomicity ({DECISION}): ok: the record is what git gives for "
                  + ", ".join(f"{w['wave']} {w['verdict']}" for w in rec["waves"])
                  + "; the graph has no cycle and follows the order")
        return REFUSED if bad else OK
    if a.command == "gate":
        return gate(wave=a.wave)
    if a.command == "graph":
        print(render_graph())
        bad = graph_problems()
        for b in bad:
            print(f"evidence atomicity: {b}")
        return REFUSED if bad else OK
    if a.command == "write":
        rec = build()
        (ROOT / RECORD).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / RECORD).write_text(dumps(rec))
        (ROOT / NOTE).write_text(render(rec))
        print(f"evidence atomicity: wrote {RECORD} and {NOTE}")
        return OK
    if a.command == "read":
        f = read(ROOT, a.rev, a.wave or open_wave())
        print(json.dumps(f, indent=1, sort_keys=True))
        return OK if not f["problems"] else REFUSED
    ap.print_usage()
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
