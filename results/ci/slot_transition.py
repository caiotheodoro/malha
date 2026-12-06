"""The slot of results/ci/ changes hands: one wave is archived before the next has a record (D190).

    uv run python results/ci/slot_transition.py archive --wave w11   # byte copies of the slot at its commit; refuses a later record
    uv run python results/ci/slot_transition.py write                # results/ci/slot_transition/TRANSITION.json and README.md
    uv run python results/ci/slot_transition.py --check              # the record is what git gives; nothing here is about HEAD
    uv run python results/ci/slot_transition.py gate                 # the tree read: order of archive and records, the open slot; exit 0 or 2

results/ci/ has one slot (five top-level files) and every closing run overwrites it. The
rule for a later wave (results/ci/README.md) is to copy the slot, unchanged, to
results/ci/<wave>/ first. Until D190 the copy was made by hand at each integration and
three things were held by no program.

  - The order. Nothing said that the archive was committed before a record of a later
    wave existed. A record written first and an archive reconstructed afterwards from
    history has the same bytes and reads the same.
  - Moved contents. A receipt is about the tracked tree without results/ci/ (D080). The
    commit that archives a wave changes results/ci/ only, so at that commit, and at every
    later one that changes nothing outside the directory, the receipts the archived wave
    left in the slot are green and about HEAD for `ci-receipt-check-all`, and a record of
    the next wave rendered from them says yes. They are the archived wave's run under a
    second name. `closing_record.moved_receipt_problems` refuses them by bytes and by the
    commit they name; the runbook's receipt steps do not hold on them.
  - Wave 12. Its integrated head is the last commit of wave 11's closing order (D186):
    the wave-11 receipts are about its contents and there is no wave-12 slot, ledger or
    record. `closing_record.CLOSED_BY_EARLIER_ORDER` states it and this script recomputes
    it; a W12_CLOSING.md, a results/ci/w12/ or a ledger of that wave fails the gate.

`archive` writes results/ci/<wave>/<file> from the git objects of the wave's slot commit
(receipt_index.ARCHIVE, typed before it is called), never from the working tree, and
copies the stored run of the pushed head beside them only when each stored file is the
same bytes as the blob of HEAD (uncommitted or edited evidence is refused). It refuses when the tree holds a
closing record of a later wave, when a destination exists with other bytes, and when the
wave's own record is not in the slot commit. It edits no table and renders nothing.

The record (TRANSITION.json) holds, for each archived wave, what git says of the commit
that added its archive: which commit, that every archived file is the blob of the slot
commit there, whether the slot itself still held those blobs in its parent (a copy made
in place, not a reconstruction), and which closing records of later waves that commit's
tree held. Waves archived before D190 are recorded as they are and not required to
hold. The record does not depend on HEAD: it names commits. What does depend on the tree
is printed by `gate` and committed nowhere, because the closing run of the open wave
changes it: that every later record in the tree was added by a descendant of the archive
commit, that no wave closed by an earlier order has files of its own, and that no
receipt in the slot is a moved one. The gate also prints one parseable
`RECEIPT_STATUS` JSON row per slot receipt, for a pass and for a missing, red, stale or
moved row alike, plus an ACTION line when the safe repair is to run the open wave's
receipt commands rather than copy or delete old bytes.

The script sits under results/ci/ for the reason closing_record.py does. Its tests are
source (tests/test_slot_transition.py).
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

_spec = importlib.util.spec_from_file_location("_malha_slot_transition_index", HERE / "receipt_index.py")
ri = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ri)
cr, ci = ri.cr, ri.ci

OUT_DIR = HERE / "slot_transition"
RECORD, NOTE = OUT_DIR / "TRANSITION.json", OUT_DIR / "README.md"
# the first wave archived under this rule; earlier ones are recorded, not required
REQUIRED_FROM = 11
STORES = ("final_head", "final_head_tests")     # where the run of a pushed head is stored
OK, REFUSED = 0, 2


def git(*args: str, repo: Path = ROOT) -> str | None:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 else None


def num(wave: str) -> int:
    return int(wave[1:])


def record_name(wave: str) -> str:
    return f"{wave.upper()}_CLOSING.md"


def later_records(tree: list[str], wave: str) -> list[str]:
    """Closing records of a wave after `wave` among the file names of a results/ci/ tree."""
    out = []
    for name in tree:
        m = re.fullmatch(r"W(\d+)_CLOSING\.md", name)
        if m and int(m.group(1)) > num(wave):
            out.append(name)
    return sorted(out, key=lambda n: int(re.search(r"\d+", n).group()))


def tree_names(commit: str, repo: Path = ROOT) -> list[str]:
    return (git("ls-tree", "--name-only", f"{commit}:{ci.CI_DIR}", repo=repo) or "").splitlines()


def added_by(path: str, repo: Path = ROOT) -> str | None:
    """The oldest commit in the history of HEAD that added the path."""
    out = git("log", "--format=%H", "--diff-filter=A", "--full-history", "--", path, repo=repo)
    return out.splitlines()[-1] if out else None


# ------------------------------------------------------------------ archive


def archive(wave: str, ci_dir: Path = HERE, repo: Path = ROOT, table: dict | None = None,
            out=print) -> int:
    """Write the archive directory of `wave` from the objects of its slot commit."""
    a = (ri.ARCHIVE if table is None else table).get(wave)
    if a is None:
        out(f"slot transition: refused: receipt_index.ARCHIVE holds no {wave}; type its branch, "
            "integrated head and slot commit first")
        return REFUSED
    slot = a["slot_commit"]
    bad = []
    late = later_records([p.name for p in ci_dir.iterdir()], wave)
    if late:
        bad.append(f"{', '.join(late)} exist(s): a wave is archived before a record of a later "
                   "wave exists, and an archive made afterwards is not added")
    if git("cat-file", "-e", f"{slot}:{ci.CI_DIR}/{record_name(wave)}", repo=repo) is None:
        bad.append(f"{slot[:12]} holds no {ci.CI_DIR}/{record_name(wave)}: the slot commit of a "
                   "wave is a commit that holds its record")
    todo: dict[Path, bytes] = {}
    for name in a["files"]:
        p = subprocess.run(["git", "cat-file", "blob", f"{slot}:{ci.CI_DIR}/{name}"], cwd=repo,
                           capture_output=True, check=False)
        if p.returncode != 0:
            bad.append(f"{slot[:12]} holds no {ci.CI_DIR}/{name}")
            continue
        todo[ci_dir / wave / name] = p.stdout
    for store in STORES:                # the stored run of the pushed head, byte copies
        d = ci_dir / store / wave
        if (d / ri.FINAL_OBS).is_file():
            copied = [d / ri.FINAL_OBS] + sorted((d / ri.FINAL_DIR).glob("*.json"))
            for src in copied:
                data = src.read_bytes()
                rel = src.relative_to(repo).as_posix()
                committed = subprocess.run(["git", "cat-file", "blob", f"HEAD:{rel}"], cwd=repo,
                                           capture_output=True, check=False)
                if committed.returncode != 0:
                    bad.append(f"{rel} is not a blob of HEAD: a stored run is committed before "
                               "the archive is made")
                    continue
                if committed.stdout != data:
                    bad.append(f"{rel} differs from HEAD: a stored run is copied from the commit, "
                               "not from uncommitted bytes")
                    continue
                todo[ci_dir / wave / src.relative_to(d).as_posix()] = data
    for dest, data in todo.items():
        if dest.is_file() and dest.read_bytes() != data:
            bad.append(f"{dest.relative_to(ci_dir).as_posix()} exists with other bytes: an "
                       "archived file is never rewritten")
    if bad:
        out("slot transition: refused\n  - " + "\n  - ".join(bad))
        return REFUSED
    wrote = 0
    for dest, data in todo.items():
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            wrote += 1
    out(f"slot transition: {wave}: {len(todo)} file(s) are the bytes of {slot[:12]} and of the "
        f"stored run; {wrote} written, {len(todo) - wrote} already there")
    return OK


# ------------------------------------------------------------------ the record


def wave_facts(wave: str, repo: Path = ROOT, table: dict | None = None) -> dict:
    """What git says about the commit that added the archive of a wave. Names commits only."""
    a = (ri.ARCHIVE if table is None else table)[wave]
    slot = a["slot_commit"]
    paths = [f"{ci.CI_DIR}/{wave}/{n}" for n in a["files"]]
    adds = {p: added_by(p, repo) for p in paths}
    commits = sorted({c for c in adds.values() if c})
    e: dict = {"wave": wave, "slot_commit": slot, "files": len(paths),
               "commits_that_added_the_archive": commits, "required": num(wave) >= REQUIRED_FROM}
    problems = [f"{p} was added by no commit in this history" for p, c in adds.items() if c is None]
    if len(commits) == 1:
        at = commits[0]
        parent = git("rev-parse", "--verify", "--quiet", f"{at}^", repo=repo)
        rows = []
        for name in a["files"]:
            want = git("rev-parse", "--verify", "--quiet", f"{slot}:{ci.CI_DIR}/{name}", repo=repo)
            rows.append({
                "file": name, "blob_at_the_slot_commit": want,
                "archived_as_that_blob": want is not None and want == git(
                    "rev-parse", "--verify", "--quiet", f"{at}:{ci.CI_DIR}/{wave}/{name}", repo=repo),
                "slot_still_that_blob_in_the_parent": want is not None and parent is not None
                and want == git("rev-parse", "--verify", "--quiet", f"{parent}:{ci.CI_DIR}/{name}",
                                repo=repo)})
        late = later_records(tree_names(at, repo), wave)
        e.update({
            "archive_commit": at,
            "slot_commit_is_an_ancestor_of_it": subprocess.run(
                ["git", "merge-base", "--is-ancestor", slot, at], cwd=repo, check=False).returncode == 0,
            "rows": rows,
            "every_file_is_the_blob_of_the_slot_commit": all(r["archived_as_that_blob"] for r in rows),
            "copied_in_place_from_an_unchanged_slot": all(r["slot_still_that_blob_in_the_parent"]
                                                         for r in rows),
            "own_record_in_the_tree_of_the_archive_commit": record_name(wave) in tree_names(at, repo),
            "records_of_later_waves_in_the_tree_of_the_archive_commit": late})
        if not e["every_file_is_the_blob_of_the_slot_commit"]:
            problems.append(f"{wave}: a file was archived as another blob than the slot commit's")
        if not e["copied_in_place_from_an_unchanged_slot"]:
            problems.append(f"{wave}: the slot no longer held the archived blobs when the archive "
                            "was committed; the copy was reconstructed from history")
        if late:
            problems.append(f"{wave}: {', '.join(late)} existed when the archive was committed")
        if not e["slot_commit_is_an_ancestor_of_it"]:
            problems.append(f"{wave}: the slot commit is not an ancestor of the archive commit")
    elif commits:
        problems.append(f"{wave}: the archive was added by {len(commits)} commits, not by one")
    e["holds"] = not problems
    e["what_does_not_hold"] = problems
    return e


def covered_facts(wave: str, repo: Path = ROOT) -> dict:
    """A wave closed by an earlier wave's order: recomputed, nothing typed but the pairing."""
    by = cr.CLOSED_BY_EARLIER_ORDER[wave]
    a = ri.ARCHIVE.get(by, {})
    branch, head = f"hillclimb/{wave}-integrated-malha", a.get("integrated_head")
    ref = cr.WAVES[by][1] if by in cr.WAVES else None
    e = {"wave": wave, "closed_by_the_order_of": by, "branch": branch,
         "order_of_that_wave_was_ended_on_this_branch": cr.branch_of(by) == branch
         and a.get("branch") == branch,
         "integrated_head": head, "receipts_of_that_wave_were_run_on": ref,
         "head_has_the_contents_the_receipts_are_about": bool(head and ref) and by in cr.ARCHIVED
         and ci.content_tree_sha256(head) == ci.content_tree_sha256(ref),
         "record_of_that_head": f"{ci.CI_DIR}/{record_name(by)}"}
    e["holds"] = bool(e["order_of_that_wave_was_ended_on_this_branch"]
                      and e["head_has_the_contents_the_receipts_are_about"])
    return e


def build(repo: Path = ROOT) -> dict:
    waves = [wave_facts(w, repo) for w in sorted(ri.ARCHIVE, key=num)]
    covered = [covered_facts(w, repo) for w in sorted(cr.CLOSED_BY_EARLIER_ORDER, key=num)]
    problems = [p for w in waves if w["required"] for p in w["what_does_not_hold"]]
    problems += [f"{c['wave']}: its head is not shown to be the end of the order of "
                 f"{c['closed_by_the_order_of']}" for c in covered if not c["holds"]]
    return {"schema": "malha-slot-transition/1", "decision": "D190", "depends_on_head": False,
            "what": "for each archived wave, the commit that added its archive and what that "
                    "commit's tree held; generated by results/ci/slot_transition.py from git "
                    "objects, every value recomputed",
            "required_from_wave": REQUIRED_FROM, "waves": waves,
            "closed_by_an_earlier_order": covered, "problems": problems}


def _yn(v) -> str:
    return "yes" if v else "no"


def render(t: dict) -> str:
    L = ["# results/ci/slot_transition/: how the slot changed hands (generated)", "",
         ("Generated by `results/ci/slot_transition.py write` from git objects; `--check` "
          "re-renders it. No figure below is typed. It names commits and does not depend on "
          "HEAD. What depends on the tree you read is printed by `make slot-transition-gate` "
          "and is committed nowhere."), "",
         (f"A wave from wave {t['required_from_wave']} on must hold every column; earlier waves "
         "were archived before the rule existed and are recorded as they are."), "",
         ("| wave | slot commit | archive commit | files | each is the slot commit's blob | "
         "slot unchanged in the parent | later records in that tree | required | holds |"),
         "|---|---|---|---|---|---|---|---|---|"]
    for w in t["waves"]:
        if "archive_commit" not in w:
            L.append(f"| {w['wave']} | `{w['slot_commit'][:12]}` | "
                     f"{len(w['commits_that_added_the_archive'])} commits | {w['files']} | | | | "
                     f"{_yn(w['required'])} | {_yn(w['holds'])} |")
            continue
        late = w["records_of_later_waves_in_the_tree_of_the_archive_commit"]
        L.append(f"| {w['wave']} | `{w['slot_commit'][:12]}` | `{w['archive_commit'][:12]}` | "
                 f"{w['files']} | {_yn(w['every_file_is_the_blob_of_the_slot_commit'])} | "
                 f"{_yn(w['copied_in_place_from_an_unchanged_slot'])} | "
                 f"{', '.join(f'`{x}`' for x in late) or 'none'} | {_yn(w['required'])} | "
                 f"{_yn(w['holds'])} |")
    L.append("")
    for w in t["waves"]:
        for p in w["what_does_not_hold"]:
            L.append(f"- {'PROBLEM' if w['required'] else 'recorded, not required'}: {p}.")
    L += ["", "## Waves with no slot of their own", ""]
    for c in t["closed_by_an_earlier_order"]:
        L += [(f"- Wave {num(c['wave'])} (`{c['branch']}`, head `{c['integrated_head']}`): closed by "
              f"the order of wave {num(c['closed_by_the_order_of'])}, which was ended on this "
              f"branch: {_yn(c['order_of_that_wave_was_ended_on_this_branch'])}. The head has "
              f"the contents the wave-{num(c['closed_by_the_order_of'])} receipts (run on "
              f"`{str(c['receipts_of_that_wave_were_run_on'])[:12]}`) are about: "
              f"{_yn(c['head_has_the_contents_the_receipts_are_about'])}. The record of that "
              f"head is `{c['record_of_that_head']}`; `{ci.CI_DIR}/{record_name(c['wave'])}`, "
              f"`{ci.CI_DIR}/{c['wave']}/` and a ledger of that wave do not exist and are not "
              "added.")]
    L.append("")
    return "\n".join(L)


def outputs(repo: Path = ROOT) -> tuple[dict, dict[Path, str]]:
    t = build(repo)
    return t, {RECORD: json.dumps(t, indent=1) + "\n", NOTE: render(t)}


# ------------------------------------------------------------------ the gate (reads the tree)


def tree_problems(ci_dir: Path = HERE, repo: Path = ROOT, record: dict | None = None) -> list[str]:
    """What must hold in the tree read, whatever HEAD is. Never committed."""
    bad = []
    names = sorted(p.name for p in ci_dir.iterdir())
    # the last wave archived, read from the tree, and the commit the committed record names for it
    if record is None:
        record = json.loads((ci_dir / "slot_transition" / "TRANSITION.json").read_text())
    by_wave = {w["wave"]: w for w in record["waves"]}
    for wave, w in by_wave.items():
        if not w["required"]:
            continue
        at = w.get("archive_commit")
        for name in later_records(names, wave):
            first = added_by(f"{ci.CI_DIR}/{name}", repo)
            if first is None:
                bad.append(f"{name} is in the tree and in no commit; {wave} was archived by "
                           f"{str(at)[:12]} and the record of a later wave is added by a commit "
                           "after it")
            elif at is None or first == at or subprocess.run(
                    ["git", "merge-base", "--is-ancestor", at, first], cwd=repo,
                    check=False).returncode != 0:
                bad.append(f"{name} was added by {first[:12]}, which does not come after the "
                           f"commit that archived {wave} ({str(at)[:12]})")
    for wave, by in cr.CLOSED_BY_EARLIER_ORDER.items():
        for rel in (record_name(wave), f"{wave.upper()}_CLOSING_OUTCOME.md", wave,
                    f"walks/{wave}.jsonl"):
            if (ci_dir / rel).exists():
                bad.append(f"{ci.CI_DIR}/{rel} exists: wave {num(wave)} was closed by the order of "
                           f"wave {num(by)} and has no slot, ledger or record of its own")
        if wave in cr.WAVES:
            bad.append(f"closing_record.WAVES holds {wave}, which CLOSED_BY_EARLIER_ORDER says "
                       "has no record")
    for p in ci.RECEIPTS:
        f = ci_dir / Path(p).name
        if f.is_file():
            bad += [f"{p}: {x}" for x in cr.moved_receipt_problems(f.read_bytes(), repo)]
    return bad


def slot_receipt_statuses(ci_dir: Path = HERE, repo: Path = ROOT) -> list[dict]:
    """Machine-readable state of every top-level receipt in the slot.

    A row exists for a missing, invalid, red, stale, moved and current receipt alike. The
    status `stale_moved_archived_receipt` is therefore distinguishable from both a fresh
    red run of the open wave and a merely stale hash: it is the wave-17 failure mode in
    which green wave-16 bytes were left in the wave-17 slot.
    """
    rows = []
    head_content = ci.content_tree_sha256("HEAD")
    blobs = ci.archive_blobs(repo)
    open_wave = cr.open_wave()
    for p in ci.RECEIPTS:
        f = ci_dir / Path(p).name
        if not f.is_file():
            rows.append({"schema": "malha-slot-receipt-status/1", "path": p,
                         "status": "missing_receipt", "codes": ["missing_receipt"],
                         "open_wave": open_wave, "action": "run the open wave's receipt commands"})
            continue
        data = f.read_bytes()
        try:
            r = json.loads(data)
            problems = ci.receipt_problems(r, head_content)
        except ValueError:
            r = {}
            problems = ["the receipt is not a JSON object"]
        provenance = cr.moved_receipt_report(data, repo, blobs=blobs)
        row = ci.receipt_status_payload(p, r, problems, provenance)
        row["open_wave"] = open_wave
        rows.append(row)
    return rows


def gate(out=print) -> int:
    """Exit 0 when the slot holds nothing moved. A receipt the archived wave left in the
    slot is a refusal: it is what the tree holds until the closing run replaces it, and
    the gate is asked at a closed head (`make closure-verify`)."""
    bad = tree_problems()
    rows = slot_receipt_statuses()
    for row in rows:
        out("slot transition gate: RECEIPT_STATUS " + json.dumps(row, sort_keys=True))
    for p in bad:
        out(f"slot transition gate: REFUSED ({p})")
    if bad:
        moved = [r for r in rows if r.get("provenance_status") in ("moved_archived_receipt",
                                                                   "pre_archive_receipt")]
        if moved:
            out("slot transition gate: ACTION (leave every stale/moved row visible; do not cite, "
                "copy, delete or rewrite it as evidence of the open wave. Replace the slot only "
                "by running the open wave's receipt commands at its current pushed-head entry, "
                "then rerun make slot-transition-gate and make evidence-atomicity-gate.)")
    if not bad:
        opened = [w for w in cr.WAVES if w not in cr.ARCHIVED]
        out("slot transition gate: ok (no receipt in the slot is a stored or archived one, "
            "each was run on a commit that held the last archive, every record of a later "
            f"wave was added after it; open: {', '.join(opened)})")
    return REFUSED if bad else OK


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "--check"
    if cmd == "archive":
        wave = args[args.index("--wave") + 1] if "--wave" in args[:-1] else None
        if wave is None:
            print("slot transition: archive needs --wave")
            return REFUSED
        return archive(wave)
    if cmd == "gate":
        return gate()
    t, texts = outputs()
    if cmd == "write":
        OUT_DIR.mkdir(exist_ok=True)
        for p, text in texts.items():
            p.write_text(text)
            print(f"wrote {p.relative_to(ROOT).as_posix()}")
    elif cmd == "--check":
        stale = [p.relative_to(ROOT).as_posix() for p, text in texts.items()
                 if not p.is_file() or p.read_text() != text]
        for p in stale:
            print(f"slot transition: STALE ({p} is not what git gives)")
        if stale:
            return 1
    else:
        print(__doc__.split("\n\n")[0])
        return REFUSED
    for p in t["problems"]:
        print(f"slot transition: PROBLEM ({p})")
    if not t["problems"] and cmd == "--check":
        req = [w["wave"] for w in t["waves"] if w["required"]]
        print(f"slot transition: ok ({len(texts)} files equal the rendering; archived under the "
              f"rule and holding: {', '.join(req) or 'none'}; recorded as they are: "
              f"{', '.join(w['wave'] for w in t['waves'] if not w['required'])})")
    return 1 if t["problems"] else OK


if __name__ == "__main__":
    sys.exit(main())
