"""Which integrated wave has a closing record, where the record is, and where it is not (D171).

    uv run python scripts/release_record_ledger.py build      # write LEDGER.json and LEDGER.md
    uv run python scripts/release_record_ledger.py check      # recompute, compare, run the rules
    uv run python scripts/release_record_ledger.py status     # print the rows, write nothing
    uv run python scripts/release_record_ledger.py observe    # one reading of the remote branches

Two items stay open in every verifier report since wave 7: wave 6 has no closing record,
and the wave-7 record is not on the wave-7 branch. Both are true and both are stated,
each in its own place (`results/ci/README.md`, the record itself, the decision entries).
No file says, wave by wave, from git alone: was a record at the commit that was pushed;
if not, which commit first held it and is that commit on the wave's branch; which remote
branch holds it today. This script computes that, for every integrated wave before the
one this lane branched from.

It reads, writes and decides as follows.

- The typed values are the branch names and pushed heads in `WAVES`. Each head is held to
  `results/ci/INDEX.json` where the index lists the wave, and to the stored reading of
  the remote (`remote_branch_survey.json`). Everything else is recomputed from git.
- `observe` is the only network call: `git ls-remote` of the branches and tags, and for
  each branch head the closing records its tree holds. It writes one file and touches no
  remote. `build` and `check` are offline.
- A wave with no record gets none here. A wave whose record was written after the push
  keeps its branch where it was pushed. What could be done about the branch is listed as
  choices for the owner (`owner_choices` in the ledger), with what git says about each.
  Nothing here pushes, moves a branch, tags, or writes a receipt or a record.
- An owner decision is one file, `OWNER_DECISION.json`, which does not exist until the
  owner writes it. `check` refuses a file that names a choice the ledger does not offer,
  refuses any choice that would add a record or a receipt to a wave that made no closing
  run, and fails when the stored reading shows a wave branch somewhere other than its
  pushed head without a decision that names that commit.
- `check` also reads every prose line of the tree that names a closing record the tree
  does not hold. The line, with the line after it, must say the record is absent, or the
  line must be one of the old sentences pinned in `PINNED_DEFERRALS`, each of which a
  later line of the same file corrects. The rule reads words, not meaning.

Exit codes of `check`: 0 holds, 2 a rule fails or the files are not the rendering,
3 the clone lacks a commit the ledger needs (a shallow clone).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha-release-record-ledger/1"
SURVEY_SCHEMA = "malha-release-record-remote-survey/1"
DECISION_SCHEMA = "malha-release-record-owner-decision/1"
DECISION = "D171"
REPOSITORY = "caiotheodoro/malha"
CI_DIR = "results/ci"
OUT_DIR = "results/audit/release_records"
LEDGER = f"{OUT_DIR}/LEDGER.json"
LEDGER_NOTE = f"{OUT_DIR}/LEDGER.md"
SURVEY = f"{OUT_DIR}/remote_branch_survey.json"
OWNER_DECISION = f"{OUT_DIR}/OWNER_DECISION.json"
INDEX = f"{CI_DIR}/INDEX.json"
DECISIONS = "docs/DECISIONS.md"
MECHANISM = f"{CI_DIR}/closing_record.py"
RECEIPT_NAMES = ("validation_receipt.json", "github_actions_receipt.json",
                 "github_actions_full_receipt.json")
# what the directory of a wave with no closing run may hold (results/ci/receipt_index.py
# RETRO_ALLOWED; tests/test_release_record_ledger.py holds the two equal)
RETRO_ALLOWED = ("README.md", "final_push_observation.json", "final_push")
# the remote branches `observe` reads: every hillclimb branch of a wave up to this one
SURVEY_MAX_WAVE = 10
SURVEY_REF = re.compile(r"^refs/heads/hillclimb/w(\d+)[-/]")

# wave -> the typed identifiers: the integrated branch and the commit that was pushed as
# its head. The ledger is history: the wave this lane branched from is not in it.
WAVES = {
    "w1": ("hillclimb/w1-integrated-malha", "3b2df2f7225ff9fdfdcab2ee9b226ca0f9f42f3d"),
    "w2": ("hillclimb/w2-integrated-malha", "228bb9ba1f6188eb448eed162196e152d4835141"),
    "w3": ("hillclimb/w3-integrated-malha", "556a5f2300a080e75dabcd0ddef6829dfb1ccc2b"),
    "w4": ("hillclimb/w4-integrated-malha", "ea90a7094d9b4981d3ffcbb61bf4dd628ba92110"),
    "w5": ("hillclimb/w5-integrated-malha", "63b2218015b03542151aa6bbfb99f6e7f34398f3"),
    "w6": ("hillclimb/w6-integrated-malha", "771203d0e14e71ac3329ca29db19bd8dd5f75b2d"),
    "w7": ("hillclimb/w7-integrated-malha", "89d2064ef14a4e49a0b0cb8aba317fd4a4b9fe0a"),
    "w8": ("hillclimb/w8-integrated-malha", "105bd1d23a34f2f1c70e3432e164fea6f81a737d"),
    "w9": ("hillclimb/w9-integrated-malha", "5cb5770d2aeb0003cd34e9c4257e9428d1a2300d"),
}

STATUS_MEANING = {
    "before_closing_records": "the pushed head has no closing-record script and no record of "
                              "this wave was ever written; the wave predates the mechanism",
    "record_on_wave_branch": "the pushed head of the wave holds the wave's closing record",
    "record_exists_not_on_wave_branch": "a closing record of the wave exists in later history; "
                                        "the pushed head of the wave does not hold it",
    "no_record_exists": "the pushed head has the closing-record script and no record of this "
                        "wave exists at that head, in this tree or in the history of this tree",
}
# what the owner may choose for a wave, by status. A status that is not a key offers nothing.
CHOICES = {
    "record_exists_not_on_wave_branch": ("leave_branch_as_pushed", "fast_forward_branch"),
    "no_record_exists": ("keep_no_record",),
}
# what no decision file can choose, whatever it says, and the entry that rules it out
REFUSED_CHOICES = {
    "write_record_afterwards": "a closing record written after the fact is not a record of "
                               "a closing run (D130, D134)",
    "add_receipt_afterwards": "a receipt of a run made today is not a receipt of that time "
                              "(D112, D134)",
    "rewrite_branch_history": "a pushed branch is never rebased, amended or force-pushed",
}
# files that pin a pushed head by commit id; a branch that moved would leave them behind
PIN_FILES = (f"{CI_DIR}/closing_record.py", f"{CI_DIR}/receipt_index.py", f"{CI_DIR}/INDEX.json",
             "results/provenance/frozen_bases.json", "scripts/rejected_lane_audit.py")

RECORD_NAME = re.compile(r"\bW(\d+)_CLOSING\.md")
PROSE_GLOBS = ("*.md", "*.tex", "*.txt")
# words that say a record is not there; read in the line that names it and the next line
ABSENCE = re.compile(r"\babsent\b|\bnever written\b|\bdoes not exist\b|\bdid not contain\b|"
                     r"\bnot written\b|\bstill not\b|\bno closing record\b|\bhas no record\b|"
                     r"\bwas never\b|\bis not on\b|\bnot added\b|\bholds no\b|\bno record\b",
                     re.IGNORECASE)
# old sentences that send the reader to a record that was never written. They are in
# files that are not edited (the decision log is append-only; an integration report is the
# report of its day). path -> SHA-256 of each such line, stripped. Each needs a later line
# of the same file that names the record and says it is absent.
PINNED_DEFERRALS = {
    DECISIONS: ("e43d3421b7ce694f20374ba1dd70b47d200d2c0f3b1f3acd806235fc2b720b5c",
                "c216f24306ecf28ecd237edca5f31c3aa5d3d035288167dd7f9202cda95aaec0"),
    "docs/W6_INTEGRATION_REPORT.md":
        ("76e1c34d4b764a0dc8d7c453167bde358f8c2979c5d39a3bfc570b4a9116c84c",),
}


class MissingCommit(LookupError):
    """The clone does not hold a commit the ledger is computed from."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo: Path, *args: str) -> str | None:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)
    return p.stdout.decode("utf-8", "surrogateescape").strip() if p.returncode == 0 else None


def has_commit(repo: Path, commit: str) -> bool:
    return git(repo, "cat-file", "-e", f"{commit}^{{commit}}") is not None


def blob_at(repo: Path, commit: str, path: str) -> str | None:
    return git(repo, "rev-parse", "--verify", "-q", f"{commit}:{path}") or None


def is_ancestor(repo: Path, a: str, b: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=repo,
                          capture_output=True, check=False).returncode == 0


def content_tree_sha256(repo: Path, ref: str) -> str:
    """The hash scripts/ci_validate.py writes into a receipt: `git ls-tree -r` of the
    ref without results/ci/."""
    out = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=repo, capture_output=True,
                         check=True).stdout
    keep = [e for e in out.split(b"\0")
            if e and not e.split(b"\t", 1)[1].startswith(CI_DIR.encode() + b"/")]
    return sha256(b"\0".join(keep))


def record_path(wave: str) -> str:
    return f"{CI_DIR}/{wave.upper()}_CLOSING.md"


def records_in_tree(repo: Path, commit: str) -> dict[str, str]:
    """Closing records a commit holds: file name -> blob id."""
    out = git(repo, "ls-tree", commit, f"{CI_DIR}/") or ""
    found = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        name = path.rsplit("/", 1)[-1]
        if RECORD_NAME.fullmatch(name):
            found[name] = meta.split()[2]
    return dict(sorted(found.items()))


def slot_receipts(repo: Path, commit: str) -> dict:
    """The three top-level receipts at a commit, and whether each is about its contents."""
    content, rows = content_tree_sha256(repo, commit), []
    for name in RECEIPT_NAMES:
        raw = git(repo, "show", f"{commit}:{CI_DIR}/{name}")
        if raw is None:
            rows.append({"receipt": name, "present": False})
            continue
        try:
            r = json.loads(raw)
        except json.JSONDecodeError:
            r = {}
        rows.append({"receipt": name, "present": True, "run_on": r.get("commit"),
                     "about_the_pushed_head": r.get("content_tree_sha256") == content})
    return {"present": sum(r["present"] for r in rows),
            "about_the_pushed_head": sum(bool(r.get("about_the_pushed_head")) for r in rows),
            "expected": len(RECEIPT_NAMES), "receipts": rows}


def ci_only(repo: Path, a: str, b: str) -> bool:
    names = git(repo, "diff", "--name-only", "--no-renames", a, b)
    return names is not None and all(n.startswith(CI_DIR + "/") for n in names.splitlines())


def ci_only_chains(repo: Path, start: str, until: str = "HEAD") -> list[list[str]]:
    """Every maximal run of commits after `start`, towards `until`, in which each commit
    has the one before it as its only parent and changes results/ci/ only."""
    out = git(repo, "rev-list", "--parents", "--ancestry-path", f"{start}..{until}") or ""
    children: dict[str, list[str]] = {}
    for line in out.splitlines():
        commit, *parents = line.split()
        if len(parents) == 1:
            children.setdefault(parents[0], []).append(commit)
    chains, stack = [], [[start]]
    while stack:
        chain = stack.pop()
        nxt = [c for c in sorted(children.get(chain[-1], [])) if ci_only(repo, chain[-1], c)]
        if not nxt and len(chain) > 1:
            chains.append(chain[1:])
        stack.extend(chain + [c] for c in nxt)
    return sorted(chains)


def extension(repo: Path, head: str, path: str, blob_here: str | None) -> dict:
    """Is there one run of results/ci/-only commits from the pushed head that ends at a
    commit holding the record as this tree holds it? That run could be a fast-forward."""
    holding = [c for c in ci_only_chains(repo, head) if blob_at(repo, c[-1], path)]
    if len(holding) != 1:
        return {"exists": False, "runs_that_end_at_a_commit_holding_the_record": len(holding)}
    chain = holding[0]
    tip = chain[-1]
    return {"exists": True, "tip": tip, "commits": len(chain),
            "first_commit_holding_the_record_in_the_run":
                next(c for c in chain if blob_at(repo, c, path)),
            "pushed_head_is_ancestor_of_tip": is_ancestor(repo, head, tip),
            "tip_differs_from_pushed_head_under_results_ci_only": ci_only(repo, head, tip),
            "content_hash_outside_results_ci_equal":
                content_tree_sha256(repo, head) == content_tree_sha256(repo, tip),
            "record_blob_at_tip": blob_at(repo, tip, path),
            "record_at_tip_is_the_record_in_this_tree": blob_at(repo, tip, path) == blob_here,
            "tip_is_ancestor_of_this_history": is_ancestor(repo, tip, "HEAD")}


def files_naming(repo: Path, commit: str, needle: str) -> list[str]:
    out = git(repo, "grep", "-l", "-F", needle, commit, "--") or ""
    return sorted(line.split(":", 1)[1] for line in out.splitlines())


def index_rows(repo: Path) -> dict[str, dict]:
    p = repo / INDEX
    if not p.exists():
        return {}
    return {w["wave"]: w for w in json.loads(p.read_text()).get("waves", [])}


def load_json(repo: Path, rel: str) -> dict | None:
    p = repo / rel
    return json.loads(p.read_text()) if p.exists() else None


def wave_facts(repo: Path, wave: str, survey: dict | None, index: dict[str, dict]) -> dict:
    branch, head = WAVES[wave]
    if not has_commit(repo, head):
        raise MissingCommit(head)
    path = record_path(wave)
    at_head = blob_at(repo, head, path)
    here = repo / path
    blob_here = git(repo, "hash-object", "--no-filters", str(here)) if here.exists() else None
    added = (git(repo, "log", "--diff-filter=A", "--format=%H", "--reverse", "HEAD", "--", path)
             or "").splitlines()
    first = added[0] if added else None
    mechanism = blob_at(repo, head, MECHANISM) is not None
    if at_head:
        status = "record_on_wave_branch"
    elif first or blob_here:
        status = "record_exists_not_on_wave_branch"
    elif mechanism:
        status = "no_record_exists"
    else:
        status = "before_closing_records"
    row = {"wave": wave, "branch": branch, "pushed_head": head,
           "pushed_head_committed_at": git(repo, "log", "-1", "--format=%cI", head),
           "status": status, "status_meaning": STATUS_MEANING[status],
           "closing_record_script_at_pushed_head": mechanism,
           "record": {"path": path, "at_pushed_head": at_head is not None,
                      "blob_at_pushed_head": at_head, "in_this_tree": blob_here is not None,
                      "blob_in_this_tree": blob_here, "first_commit_that_added_it": first,
                      "first_commit_committed_at":
                          git(repo, "log", "-1", "--format=%cI", first) if first else None,
                      "first_commit_is_on_the_wave_branch":
                          is_ancestor(repo, first, head) if first else None,
                      "first_commit_descends_from_pushed_head":
                          is_ancestor(repo, head, first) if first else None},
           "slot_receipts_at_pushed_head": slot_receipts(repo, head)}
    row["files_at_pushed_head_naming_a_record_it_does_not_hold"] = (
        files_naming(repo, head, Path(path).name) if not at_head and mechanism else [])
    if status == "record_exists_not_on_wave_branch":
        row["results_ci_only_run_from_pushed_head"] = extension(repo, head, path, blob_here)
    ix = index.get(wave)
    row["index"] = None if ix is None else {
        "file": INDEX, "kind": ix.get("kind"), "state": ix.get("state"),
        "integrated_head": ix.get("integrated_head"),
        "receipts_about_commit": ix.get("receipts_about_commit"),
        "run_on_pushed_head": (ix.get("final_push_observation") or {}).get("state")}
    if survey is not None:
        refs = {r["ref"]: r for r in survey["branches"]}
        mine = refs.get(f"refs/heads/{branch}")
        name = Path(path).name
        row["remote"] = {
            "file": SURVEY, "observed_at_utc": survey["observed_at_utc"],
            "branch_head": mine["sha"] if mine else None,
            "branch_is_at_pushed_head": bool(mine) and mine["sha"] == head,
            "branch_holds_the_record": bool(mine) and name in mine["records"],
            "branches_read": len(refs),
            "branches_holding_the_record": sum(name in r["records"] for r in refs.values()),
            "blobs_of_the_record_on_the_remote":
                sorted({r["records"][name] for r in refs.values() if name in r["records"]})}
    return row


def owner_choices(repo: Path, row: dict) -> list[dict]:
    """What could be decided about a wave's branch, with what git says about each."""
    wave, head, out = row["wave"], row["pushed_head"], []
    for choice in CHOICES.get(row["status"], ()):
        c: dict = {"wave": wave, "choice": choice}
        if choice == "leave_branch_as_pushed":
            c.update(available=True, changes_a_remote=False,
                     what="the branch stays at the pushed head; the record is read on a later "
                          "integrated branch and this ledger says which commit first held it")
        elif choice == "keep_no_record":
            c.update(available=True, changes_a_remote=False,
                     what="the wave keeps no closing record and no receipt; its retrospective "
                          "stays labelled as one")
        elif choice == "fast_forward_branch":
            ext = row["results_ci_only_run_from_pushed_head"]
            ok = (ext["exists"] and ext["pushed_head_is_ancestor_of_tip"]
                  and ext["tip_differs_from_pushed_head_under_results_ci_only"]
                  and ext["content_hash_outside_results_ci_equal"]
                  and ext["record_at_tip_is_the_record_in_this_tree"]
                  and ext["tip_is_ancestor_of_this_history"])
            c.update(available=bool(ok), changes_a_remote=True,
                     what="the branch is moved forward, without force, to an existing commit "
                          "that descends from the pushed head, differs from it under "
                          "results/ci/ only and holds the record; no commit is made")
            if ok:
                c["target_commit"] = ext["tip"]
                c["commits_the_branch_would_gain"] = ext["commits"]
                c["command_not_run_here"] = (f"git push origin {ext['tip']}:"
                                             f"refs/heads/{row['branch']}")
                c["files_that_pin_the_pushed_head"] = [
                    p for p in PIN_FILES
                    if (repo / p).exists() and head in (repo / p).read_text(errors="replace")]
                c["consequences"] = [
                    "a push starts a hosted run of the target commit; no file here records one",
                    ("the files listed pin the pushed head by commit id and keep doing so; the "
                    "branch head would no longer be the commit they call the pushed head"),
                    "a branch that has moved is not moved back without force",
                ]
            else:
                c["why_not"] = ("no single run of results/ci/-only commits from the pushed "
                                "head ends at a commit that holds the record as this tree does")
        out.append(c)
    return out


def refused_for(row: dict) -> list[dict]:
    if row["status"] != "no_record_exists":
        return []
    return [{"wave": row["wave"], "choice": k, "why": v} for k, v in REFUSED_CHOICES.items()]


# ---- rules ----------------------------------------------------------------------------

def tree_problems(repo: Path, rows: list[dict]) -> list[str]:
    """A wave that has no record has none in the tree, and no receipt under its directory."""
    out = []
    for row in rows:
        wave = row["wave"]
        if row["status"] in ("no_record_exists", "before_closing_records"):
            if (repo / record_path(wave)).exists():
                out.append(f"{record_path(wave)}: exists; wave {wave} made no closing run and "
                           "gets no record afterwards")
            d = repo / CI_DIR / wave
            extra = sorted(p.name for p in d.iterdir() if p.name not in RETRO_ALLOWED) \
                if d.is_dir() else []
            for name in extra:
                out.append(f"{CI_DIR}/{wave}/{name}: a file was added to the directory of a "
                           "wave that made no closing run")
    return out


def index_problems(rows: list[dict]) -> list[str]:
    """The ledger and results/ci/INDEX.json say the same thing where both speak."""
    out = []
    for row in rows:
        ix, wave = row["index"], row["wave"]
        if ix is None:
            continue
        if ix["integrated_head"] != row["pushed_head"]:
            out.append(f"{wave}: {INDEX} names {ix['integrated_head']} as the integrated head, "
                       f"the ledger {row['pushed_head']}")
        if row["status"] == "no_record_exists" and ix["state"] != "not_closed_no_closing_run":
            out.append(f"{wave}: no record exists and {INDEX} gives the state {ix['state']}")
        if ix["state"] == "closed" and row["status"] not in (
                "record_on_wave_branch", "record_exists_not_on_wave_branch"):
            out.append(f"{wave}: {INDEX} says closed and no record exists")
        if ix["state"] == "not_closed_no_closing_run" and row["status"] != "no_record_exists":
            out.append(f"{wave}: {INDEX} says no closing run and the ledger finds a record")
    return out


def validate_decision(doc: dict | None, rows: list[dict], choices: list[dict],
                      headings: set[str]) -> tuple[dict[str, dict], list[str]]:
    """The owner's decisions that hold, by wave, and what is wrong with the file."""
    if doc is None:
        return {}, []
    problems: list[str] = []
    held: dict[str, dict] = {}
    if doc.get("schema") != DECISION_SCHEMA:
        return {}, [f"{OWNER_DECISION}: schema is not {DECISION_SCHEMA}"]
    by_wave = {r["wave"]: r for r in rows}
    offered = {(c["wave"], c["choice"]): c for c in choices}
    entries = doc.get("decisions")
    if not isinstance(entries, list) or not entries:
        return {}, [f"{OWNER_DECISION}: no decision in it"]
    for d in entries:
        wave, choice = d.get("wave"), d.get("choice")
        tag = f"{OWNER_DECISION}: {wave} {choice}"
        if choice in REFUSED_CHOICES:
            problems.append(f"{tag}: refused whoever decides it: {REFUSED_CHOICES[choice]}")
            continue
        if wave not in by_wave:
            problems.append(f"{tag}: the ledger has no such wave")
            continue
        c = offered.get((wave, choice))
        if c is None:
            problems.append(f"{tag}: not a choice the ledger offers for a wave whose status is "
                            f"{by_wave[wave]['status']}")
            continue
        if not c["available"]:
            problems.append(f"{tag}: not available: {c.get('why_not', '')}")
            continue
        if wave in held:
            problems.append(f"{tag}: a second decision for the same wave")
            continue
        if not (isinstance(d.get("decided_by"), str) and d["decided_by"].strip()):
            problems.append(f"{tag}: decided_by is empty")
            continue
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("decided_on", ""))):
            problems.append(f"{tag}: decided_on is not a date")
            continue
        if d.get("decision_entry") not in headings:
            problems.append(f"{tag}: decision_entry {d.get('decision_entry')!r} is not a "
                            f"heading of {DECISIONS}")
            continue
        if choice == "fast_forward_branch" and d.get("target_commit") != c["target_commit"]:
            problems.append(f"{tag}: target_commit is not {c['target_commit']}")
            continue
        if choice != "fast_forward_branch" and d.get("target_commit"):
            problems.append(f"{tag}: names a target commit and moves no branch")
            continue
        held[wave] = d
    return held, problems


def remote_problems(rows: list[dict], held: dict[str, dict]) -> list[str]:
    """A wave branch is where it was pushed, or where a decision on file says it may be."""
    out = []
    for row in rows:
        rem, wave = row.get("remote"), row["wave"]
        if rem is None:
            out.append(f"{wave}: no stored reading of the remote ({SURVEY})")
            continue
        if rem["branch_head"] is None:
            out.append(f"{wave}: the stored reading has no branch {row['branch']}")
            continue
        if rem["branch_is_at_pushed_head"]:
            continue
        d = held.get(wave)
        if d and d["choice"] == "fast_forward_branch" and d["target_commit"] == rem["branch_head"]:
            continue
        out.append(f"{wave}: the stored reading has {row['branch']} at {rem['branch_head']}, "
                   f"not at the pushed head {row['pushed_head']}, and no owner decision on "
                   "file names that commit")
    return out


def classify_mentions(text: str, absent: set[str], pinned: tuple[str, ...]) -> list[dict]:
    """Every line of a prose file that names a record in `absent` (file names), with how
    the line is read: `states_absence`, `pinned_deferral` or `unread`."""
    lines, out = text.splitlines(), []
    for i, line in enumerate(lines):
        names = sorted({m.group(0) for m in RECORD_NAME.finditer(line)} & absent)
        if not names:
            continue
        window = line + " " + (lines[i + 1] if i + 1 < len(lines) else "")
        digest = sha256(line.strip().encode())
        kind = ("pinned_deferral" if digest in pinned
                else "states_absence" if ABSENCE.search(window) else "unread")
        out.append({"line": i + 1, "records": names, "kind": kind, "line_sha256": digest})
    return out


def mention_problems(path: str, mentions: list[dict]) -> list[str]:
    out = []
    for m in mentions:
        if m["kind"] == "unread":
            out.append(f"{path}:{m['line']}: names {', '.join(m['records'])}, which this tree "
                       "does not hold, and neither the line nor the next says it is absent")
        elif m["kind"] == "pinned_deferral" and not any(
                n["kind"] == "states_absence" and n["line"] > m["line"]
                and set(n["records"]) & set(m["records"]) for n in mentions):
            out.append(f"{path}:{m['line']}: a pinned sentence defers to "
                       f"{', '.join(m['records'])} and no later line of the file says the "
                       "record is absent")
    return out


def scan_mentions(repo: Path, rows: list[dict]) -> tuple[dict[str, list[dict]], list[str]]:
    """The prose of the working tree against the records the tree does not hold."""
    absent = {Path(r["record"]["path"]).name for r in rows if not r["record"]["in_this_tree"]}
    listed = git(repo, "grep", "-l", "-E", r"W[0-9]+_CLOSING\.md", "--", *PROSE_GLOBS) or ""
    found, problems = {}, []
    for path in sorted(listed.splitlines()):
        if path == LEDGER_NOTE:
            continue  # this script's own rendering, held byte for byte by `check`
        mentions = classify_mentions((repo / path).read_text(errors="replace"), absent,
                                     PINNED_DEFERRALS.get(path, ()))
        if mentions:
            found[path] = mentions
            problems += mention_problems(path, mentions)
    for path, digests in PINNED_DEFERRALS.items():
        seen = {m["line_sha256"] for m in found.get(path, []) if m["kind"] == "pinned_deferral"}
        for d in digests:
            if d not in seen:
                problems.append(f"{path}: a pinned sentence ({d[:12]}) is no longer in the "
                                "file; the file was edited or the pin is wrong")
    return found, problems


def decision_headings(repo: Path) -> set[str]:
    p = repo / DECISIONS
    return set(re.findall(r"^## (D\d+)\b", p.read_text(), re.MULTILINE)) if p.exists() else set()


# ---- the remote reading -----------------------------------------------------------------

def survey_from_refs(repo: Path, listing: str, now: str) -> dict:
    """`git ls-remote` output -> the survey. A head the clone does not hold is listed as
    not read; its records are not guessed."""
    branches, tags = [], []
    for line in listing.splitlines():
        sha, ref = line.split("\t")
        if ref.startswith("refs/tags/"):
            tags.append({"ref": ref, "sha": sha})
            continue
        m = SURVEY_REF.match(ref)
        if not m or int(m.group(1)) > SURVEY_MAX_WAVE:
            continue
        read = has_commit(repo, sha)
        branches.append({"ref": ref, "sha": sha, "read": read,
                         "records": records_in_tree(repo, sha) if read else {}})
    return {"schema": SURVEY_SCHEMA,
            "what": "one reading of the remote: every hillclimb branch of waves up to "
                    f"w{SURVEY_MAX_WAVE} and every tag, by `git ls-remote`, and for each "
                    "branch head the closing records (results/ci/W<n>_CLOSING.md) its tree "
                    "holds, by blob id. Nothing was written to the remote.",
            "repository": REPOSITORY, "observed_at_utc": now,
            "branches": sorted(branches, key=lambda r: r["ref"]),
            "tags": sorted(tags, key=lambda r: r["ref"])}


def survey_problems(repo: Path, survey: dict) -> tuple[list[str], dict]:
    """Recompute the records of every surveyed head the clone holds."""
    problems, recomputed, not_here, not_read = [], 0, 0, 0
    for r in survey["branches"]:
        if not r["read"]:
            not_read += 1
            if r["records"]:
                problems.append(f"{SURVEY}: {r['ref']} was not read and lists records")
            continue
        if not has_commit(repo, r["sha"]):
            not_here += 1
            continue
        recomputed += 1
        if records_in_tree(repo, r["sha"]) != r["records"]:
            problems.append(f"{SURVEY}: {r['ref']} at {r['sha']} does not hold the records "
                            "the file lists")
    return problems, {"branches": len(survey["branches"]), "recomputed_here": recomputed,
                      "head_not_in_this_clone": not_here, "not_read_when_observed": not_read}


# ---- build, render, check ---------------------------------------------------------------

def build(repo: Path = ROOT) -> dict:
    survey, index = load_json(repo, SURVEY), index_rows(repo)
    rows = [wave_facts(repo, w, survey, index) for w in WAVES]
    choices = [c for r in rows for c in owner_choices(repo, r)]
    decision = load_json(repo, OWNER_DECISION)
    held, _ = validate_decision(decision, rows, choices, decision_headings(repo))
    return {
        "schema": SCHEMA, "decision": DECISION,
        "what": "per integrated wave: whether a closing record exists, whether the commit "
                "that was pushed as the wave's head holds it, which commit first held it, "
                "and where the remote branches stood when they were read. Generated by "
                "scripts/release_record_ledger.py; the branch names and pushed heads are "
                "typed, every other value is recomputed from git, results/ci/INDEX.json and "
                "the stored reading of the remote.",
        "scope": "integrated waves before the one this ledger's lane branched from; the open "
                 "wave is not history and is not listed",
        "statuses": STATUS_MEANING,
        "waves": rows,
        "waves_without_a_record_on_their_branch":
            [r["wave"] for r in rows if r["status"] != "record_on_wave_branch"],
        "owner_choices": choices,
        "refused_whoever_decides": [x for r in rows for x in refused_for(r)],
        "owner_decision": {
            "file": OWNER_DECISION, "on_file": decision is not None,
            "decisions_that_hold": [held[w] for w in sorted(held)],
            "state": "decided" if held else "undecided",
            "meaning_of_undecided": "no branch is moved and no record is added; every wave "
                                    "stays as the rows above describe it"},
        "pinned_deferrals": {p: list(d) for p, d in PINNED_DEFERRALS.items()},
    }


def short(c: str | None) -> str:
    return f"`{c[:12]}`" if c else ""


def yn(v: bool | None) -> str:
    return "" if v is None else ("yes" if v else "no")


def render(led: dict) -> str:
    rows = led["waves"]
    L = [
        ("# Closing records of the integrated waves: where each one is, and where it is not "
        "(generated)"), "",
        (f"Generated by `scripts/release_record_ledger.py build` from git, `{INDEX}` and "
        f"`{SURVEY}`; `check` recomputes it. No figure below is typed. Decision: "
        f"{led['decision']}. Scope: {led['scope']}."), "",
        ("This file closes nothing. It adds no receipt and no record, and it moves no branch. "
        "A wave listed without a record has none, and a later green wave does not give it "
        "one."), "",
        "## Ledger", "",
        ("| wave | pushed head | status | record at the pushed head | record in this tree | "
        "commit that first held it | that commit is on the wave branch | slot receipts about "
        f"the pushed head | state in `{INDEX}` |"),
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        rec, slot = r["record"], r["slot_receipts_at_pushed_head"]
        L.append(f"| {r['wave']} | {short(r['pushed_head'])} | `{r['status']}` | "
                 f"{yn(rec['at_pushed_head'])} | {yn(rec['in_this_tree'])} | "
                 f"{short(rec['first_commit_that_added_it'])} | "
                 f"{yn(rec['first_commit_is_on_the_wave_branch'])} | "
                 f"{slot['about_the_pushed_head']} of {slot['expected']} | "
                 f"{'`' + r['index']['state'] + '`' if r['index'] else 'not listed'} |")
    L.append("")
    L += [f"- `{k}`: {v}." for k, v in led["statuses"].items()]
    L += ["", ("\"Slot receipts about the pushed head\" counts the top-level receipts that were "
              "in the tree of the pushed head and carry its content hash. A wave closed on a "
              f"commit that differs from the pushed head under `{CI_DIR}/` only has that "
              "count too, because the content hash leaves that directory out."), ""]
    if rows and rows[0].get("remote"):
        rem0 = rows[0]["remote"]
        L += ["## The remote, read once", "",
              (f"Read at {rem0['observed_at_utc']} (`{SURVEY}`): {rem0['branches_read']} "
              "branches. The reading is of that time and is not repeated by `check`."), "",
              ("| wave | branch | branch at the pushed head | branch holds the record | "
              "branches that hold the record | distinct blobs of it |"),
              "|---|---|---|---|---|---|"]
        for r in rows:
            rem = r["remote"]
            L.append(f"| {r['wave']} | `{r['branch']}` | {yn(rem['branch_is_at_pushed_head'])} "
                     f"| {yn(rem['branch_holds_the_record'])} | "
                     f"{rem['branches_holding_the_record']} | "
                     f"{len(rem['blobs_of_the_record_on_the_remote'])} |")
        L.append("")
    for r in rows:
        if r["status"] == "record_on_wave_branch":
            continue
        rec = r["record"]
        L += [f"## Wave {r['wave'][1:]}: `{r['status']}`", "",
              (f"- Branch `{r['branch']}`, pushed head `{r['pushed_head']}`, committed "
              f"{r['pushed_head_committed_at']}."),
              f"- `{MECHANISM}` at the pushed head: {yn(r['closing_record_script_at_pushed_head'])}."]
        if rec["first_commit_that_added_it"]:
            L.append(f"- `{rec['path']}` is absent at the pushed head. The commit that first "
                     f"held it is `{rec['first_commit_that_added_it']}`, committed "
                     f"{rec['first_commit_committed_at']}; it descends from the pushed head: "
                     f"{yn(rec['first_commit_descends_from_pushed_head'])}; it is on the wave "
                     f"branch: {yn(rec['first_commit_is_on_the_wave_branch'])}.")
        else:
            L.append(f"- `{rec['path']}` is absent at the pushed head, absent in this tree, "
                     "and no commit in the history of this tree ever added it.")
        named = r["files_at_pushed_head_naming_a_record_it_does_not_hold"]
        if named:
            L.append("- Files of the pushed head that name the record it does not hold: "
                     + ", ".join(f"`{p}`" for p in named) + ". A reader of that branch alone "
                     "is sent to a file the branch does not have.")
        ext = r.get("results_ci_only_run_from_pushed_head")
        if ext and ext["exists"]:
            L.append(f"- A run of {ext['commits']} commits that change `{CI_DIR}/` only leads "
                     f"from the pushed head to `{ext['tip']}`, which holds the record "
                     f"(blob `{ext['record_blob_at_tip']}`; the record in this tree is that "
                     f"blob: {yn(ext['record_at_tip_is_the_record_in_this_tree'])}). The wave "
                     "branch was not moved to it.")
        elif ext:
            L.append(f"- No single run of `{CI_DIR}/`-only commits leads from the pushed head "
                     "to a commit holding the record.")
        if r["index"]:
            L.append(f"- `{INDEX}`: state `{r['index']['state']}`; run on the pushed head: "
                     f"`{r['index']['run_on_pushed_head']}`.")
        L.append("")
    L += ["## Choices for the owner", "",
          ("None is taken here. Each row is what git says about a choice, not a "
          "recommendation."), "",
          "| wave | choice | available | changes a remote | target commit |",
          "|---|---|---|---|---|"]
    for c in led["owner_choices"]:
        L.append(f"| {c['wave']} | `{c['choice']}` | {yn(c['available'])} | "
                 f"{yn(c['changes_a_remote'])} | {short(c.get('target_commit'))} |")
    L.append("")
    for c in led["owner_choices"]:
        L.append(f"- {c['wave']} `{c['choice']}`: {c['what']}."
                 + (f" Not available: {c['why_not']}." if "why_not" in c else ""))
        if "command_not_run_here" in c:
            L.append(f"  - Command, not run by any script here: `{c['command_not_run_here']}`. "
                     f"The branch would gain {c['commits_the_branch_would_gain']} commits.")
            L.append("  - Files that pin the pushed head by commit id: "
                     + ", ".join(f"`{p}`" for p in c["files_that_pin_the_pushed_head"]) + ".")
            L += [f"  - {x}." for x in c["consequences"]]
    L += ["", "Refused whoever decides:", ""]
    L += [f"- {x['wave']} `{x['choice']}`: {x['why']}." for x in led["refused_whoever_decides"]]
    od = led["owner_decision"]
    L += ["", "## Owner decision", "",
          f"- File: `{od['file']}`; on file: {yn(od['on_file'])}; state: `{od['state']}`.",
          f"- While undecided: {od['meaning_of_undecided']}."]
    for d in od["decisions_that_hold"]:
        L.append(f"- {d['wave']}: `{d['choice']}`, {d['decided_by']}, {d['decided_on']}, "
                 f"{d['decision_entry']}" + (f", target `{d['target_commit']}`"
                                              if d.get("target_commit") else "") + ".")
    L += ["",
          ("To decide, the owner writes that file by hand: `schema` "
          f"`{DECISION_SCHEMA}` and a list `decisions`, each with `wave`, `choice`, "
          "`decided_by`, `decided_on` (a date), `decision_entry` (a heading of "
          f"`{DECISIONS}` that states the decision) and, for a fast-forward, `target_commit` "
          "equal to the one above. `check` then holds the file to the choices above and the "
          "stored reading of the remote to the file. No script here writes it."), "",
          "## Old sentences that defer to a record that was never written", "",
          ("These files are not edited. Each line below is pinned by its SHA-256, and `check` "
          "requires a later line of the same file to name the record and say it is absent."),
          ""]
    for p, digests in led["pinned_deferrals"].items():
        L.append(f"- `{p}`: " + ", ".join(f"`{d[:16]}`" for d in digests))
    L += ["", "## Checks", "",
          ("- `make release-records-check`: both files are this rendering; a wave without a "
          "record has no record and no added file in the tree; the ledger and "
          f"`{INDEX}` agree; a decision file, if there is one, is held to the choices; every "
          "wave branch in the stored reading is at its pushed head or where a decision says; "
          "every surveyed head this clone holds has the records the reading lists; every "
          "prose line that names a record the tree does not hold says so or is pinned."),
          ("- `tests/test_release_record_ledger.py`: the same, and the refusals on made-up "
          "inputs."), ""]
    return "\n".join(L)


def dump(obj: dict) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def all_problems(repo: Path, led: dict) -> tuple[list[str], dict]:
    rows = led["waves"]
    problems = tree_problems(repo, rows) + index_problems(rows)
    decision = load_json(repo, OWNER_DECISION)
    held, dp = validate_decision(decision, rows, led["owner_choices"], decision_headings(repo))
    problems += dp + remote_problems(rows, held)
    survey = load_json(repo, SURVEY)
    stats = {}
    if survey is not None:
        sp, stats = survey_problems(repo, survey)
        problems += sp
    found, mp = scan_mentions(repo, rows)
    problems += mp
    kinds: dict[str, int] = {}
    for ms in found.values():
        for m in ms:
            kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    return problems, {"survey": stats, "mentions": kinds, "files_with_mentions": len(found)}


def cmd_build(a: argparse.Namespace) -> int:
    led = build(ROOT)
    (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
    (ROOT / LEDGER).write_text(dump(led))
    (ROOT / LEDGER_NOTE).write_text(render(led))
    print(f"wrote {LEDGER} and {LEDGER_NOTE}")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    try:
        led = build(ROOT)
    except MissingCommit as e:
        print(f"cannot recompute: this clone does not hold commit {e}")
        return 3
    problems, stats = all_problems(ROOT, led)
    for rel, want in ((LEDGER, dump(led)), (LEDGER_NOTE, render(led))):
        p = ROOT / rel
        if not p.exists() or p.read_text() != want:
            problems.append(f"{rel}: not what scripts/release_record_ledger.py build writes")
    for p in problems:
        print(f"FAIL {p}")
    unlisted = sorted(set(index_rows(ROOT)) - set(WAVES))
    if unlisted:
        print(f"note: {INDEX} lists {', '.join(unlisted)}, which the ledger does not "
              "(a wave archived after this ledger's scope)")
    s = stats["survey"]
    print(f"release records: {len(led['waves'])} waves, "
          f"{len(led['waves_without_a_record_on_their_branch'])} without a record on their "
          f"branch ({', '.join(led['waves_without_a_record_on_their_branch'])}); owner "
          f"decision {led['owner_decision']['state']}; surveyed heads recomputed here "
          f"{s.get('recomputed_here')} of {s.get('branches')}; prose lines naming an absent "
          f"record: {stats['mentions']}")
    print("release-records-check: " + ("FAILED" if problems else "ok"))
    return 2 if problems else 0


def cmd_status(a: argparse.Namespace) -> int:
    led = build(ROOT)
    for r in led["waves"]:
        rec = r["record"]
        print(f"{r['wave']:>3} {r['pushed_head'][:12]} {r['status']:<34} "
              f"first held by {str(rec['first_commit_that_added_it'])[:12]}")
    for c in led["owner_choices"]:
        print(f"choice {c['wave']} {c['choice']}: available={c['available']}"
              + (f" target={c['target_commit'][:12]}" if c.get("target_commit") else ""))
    print(f"owner decision: {led['owner_decision']['state']}")
    return 0


def cmd_observe(a: argparse.Namespace) -> int:
    p = subprocess.run(["git", "ls-remote", a.remote, "refs/heads/hillclimb/*", "refs/tags/*"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        print("git ls-remote failed; nothing written")
        return 3
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    survey = survey_from_refs(ROOT, p.stdout, now)
    (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
    (ROOT / SURVEY).write_text(dump(survey))
    unread = sum(not r["read"] for r in survey["branches"])
    print(f"wrote {SURVEY}: {len(survey['branches'])} branches ({unread} not read: head not "
          f"in this clone), {len(survey['tags'])} tags")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").set_defaults(fn=cmd_build)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    o = sub.add_parser("observe")
    o.add_argument("--remote", default="origin")
    o.set_defaults(fn=cmd_observe)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
