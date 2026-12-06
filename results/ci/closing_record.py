"""Render the closing record of an integrated head from the receipts and the observation.

    uv run python results/ci/closing_record.py --check           # the archived wave-5 record
    uv run python results/ci/closing_record.py --wave w4 --check # the archived wave-4 record
    uv run python results/ci/closing_record.py --wave <new>      # write the record of a wave whose ref is HEAD

An integration report is part of the tree the receipts are about, so it defers its
validation outcome to a file under results/ci/ (docs/W4_INTEGRATION_REPORT.md to
W4_CLOSING.md, docs/W5_INTEGRATION_REPORT.md to W5_CLOSING.md). This script writes that
file. Every count, hash, version and run id in a record is read from a JSON file in
this directory or recomputed from git; none is typed here. The script sits under
results/ci/ and not under scripts/ because a receipt is about the tracked tree without
results/ci/ (D080, D090): a file added anywhere else would make the receipts stale.

The wave-4 record was written by the wave-5 lane `ci-receipt-close` from the receipts of
the wave-4 head, which were then in this directory. The wave-5 integration moved those
three files, unchanged, to results/ci/w4/ when it wrote the receipts of its own head
here; `--wave w4` renders from there, against the contents of the wave-4 commit, and
gives the same bytes as before the move.

Both records are archived (results/ci/receipt_index.py, results/ci/README.md). Each is
rendered against the contents of a named commit, never against HEAD, so `--check` gives
the same answer at every later head: the wave-5 record from byte copies of its five
files in results/ci/w5/, against the commit its receipts were run on. A record says what
was true of that commit's contents; it says nothing about the tree it is read in. An
archived record is checked and never rewritten: without `--check` the script refuses.
A later wave adds its own entry to WAVES with ref "HEAD" and its own header text.

A receipt in the slot of the open wave is also asked where it comes from (D190,
moved_receipt_problems): the bytes of a stored receipt, or a run of a commit that did not
yet hold the last archive, is marked MOVED in the verdict block and the verdict is no.

The header of the open wave's record says nothing typed about who wrote it or when
(D132). An earlier header said "written by the wave-N integration, in the commit that
adds the receipts"; the wave-6 and wave-7 integrated heads were both pushed without a
record, so that sentence would have been false in any record written for them later.
What the header says instead is computed from git where it is rendered: whether the
pushed integrated head (PUSHED_HEAD) contained the record, how many slot receipts at
that commit were about its contents, and whether the tree the record is rendered on
differs from that commit under results/ci/ only. A receipt left in the slot by an
earlier closing run is named as that, with the archive file that has its bytes.

It imports scripts/ci_validate.py for the content hash and the receipt rules and changes
nothing in it. It imports nothing else from scripts/: it has to run in a checkout that
holds results/ci/ and that one script (tests/test_receipt_archive.py). `--check` is not a gate of `make validate`; `make ci-receipt-check-all` is
the gate, and the record repeats its output.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
W4_HEAD = "ea90a7094d9b4981d3ffcbb61bf4dd628ba92110"
# the commit the wave-5 receipts were run on; the pushed wave-5 head differs from it
# under results/ci/ only (results/ci/receipt_index.py recomputes that)
W5_RECEIPT_COMMIT = "7f03ebcfab18b065f997f6f8ed59137708de341d"
# the commit the wave-7 receipts were run on: the wave-7 integrated head as it was pushed
W7_RECEIPT_COMMIT = "89d2064ef14a4e49a0b0cb8aba317fd4a4b9fe0a"
# the commit the wave-8 receipts were run on: the pushed-head entry commit of the third
# walk; the wave-8 integrated head 105bd1d23 differs from it under results/ci/ only
# (results/ci/receipt_index.py recomputes that)
W8_RECEIPT_COMMIT = "029239cb5d842ed4b3ce1172f6a96c2b0b9735e6"
# the commit the wave-9 receipts were run on: the pushed-head entry commit of walk 1;
# the wave-9 integrated head 5cb5770d2 differs from it under results/ci/ only
# (results/ci/receipt_index.py recomputes that)
W9_RECEIPT_COMMIT = "c928b7f80f1f18e8f579fa797df057c929ec61fd"
# the commit the wave-10 receipts were run on: the pushed-head entry commit of walk 1;
# the wave-10 integrated head 4a2db80b6 differs from it under results/ci/ only
# (results/ci/receipt_index.py recomputes that). The suite ran green on this commit and
# red on the integrated head: a rendering under results/ci/ went stale in between (D166),
# and the red run of the head is stored as red (D168, results/ci/final_head_tests/w10/)
W10_RECEIPT_COMMIT = "c51f9cbf88afc0f1fb92c7c50c647500baaf8afc"
# the commit the wave-11 receipts were run on: the pushed-head entry commit of walk 5 of
# the order, on `hillclimb/w12-integrated-malha` (CLOSING_BRANCH); the head of that branch,
# 62cec51bc, differs from it under results/ci/ only (results/ci/receipt_index.py recomputes
# that). The head pushed as `hillclimb/w11-integrated-malha`, bdb6ac6ef, has no receipt and
# stays unclosed (D179)
W11_RECEIPT_COMMIT = "12d631593b2feff3a1918ca2d09d915ad5261846"
# the commit the wave-13 receipts were run on: the pushed-head entry commit of walk 1 of
# the order, on the wave's own branch; the head of that branch, d1f32ae39, differs from it
# under results/ci/ only (results/ci/receipt_index.py recomputes that)
W13_RECEIPT_COMMIT = "2f202d1a53289e0239cdbecf6a88aedb70e7ad91"
# the commit the wave-14 receipts were run on: the pushed-head entry commit of the
# order; the head of that branch, fb33f4917, differs from it under results/ci/ only
W14_RECEIPT_COMMIT = "d4d3ef33229c861fa656a378eaaec3330cb6c675"
# the commit the wave-15 receipts were run on after the additive closure repairs of
# the order; the head of that branch, 00df87dc6, differs from it under results/ci/ only
W15_RECEIPT_COMMIT = "57c2f6fb82a3c56dffca7fe673281702362a4f3f"
# the commit the wave-16 receipts were run on after the additive closure repairs of
# the order; the head of that branch, b88177841, differs from it under results/ci/ only
W16_RECEIPT_COMMIT = "0d78a2977afaf09c48485dce5662f7580710f746"
# wave -> (directory of its receipts, ref whose contents they should be about, output)
WAVES = {"w4": (HERE / "w4", W4_HEAD, HERE / "W4_CLOSING.md"),
         "w5": (HERE / "w5", W5_RECEIPT_COMMIT, HERE / "W5_CLOSING.md"),
         # wave 7: closed after the fact. Its integrated head was pushed with steps 1 to 3
         # of D107 walked and no receipt; the closing run was made during the wave-8
         # integration, on commits that change results/ci/ only, and its files are archived
         # in w7/ (results/ci/receipt_index.py). The record is about W7_RECEIPT_COMMIT.
         # Wave 6 has no entry: no receipt was written for the wave-6 head and
         # results/ci/W6_CLOSING.md does not exist (D130, D134).
         "w7": (HERE / "w7", W7_RECEIPT_COMMIT, HERE / "W7_CLOSING.md"),
         # wave 8: closed by its own integration (results/ci/closure_runbook.py, third walk)
         # and archived in w8/ at the wave-9 integration (D154). The record is about
         # W8_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w8": (HERE / "w8", W8_RECEIPT_COMMIT, HERE / "W8_CLOSING.md"),
         # wave 9: closed by its own integration (results/ci/closure_fixedpoint.py, walk 1)
         # and archived in w9/ at the wave-10 integration (D165). The record is about
         # W9_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w9": (HERE / "w9", W9_RECEIPT_COMMIT, HERE / "W9_CLOSING.md"),
         # wave 10: closed by its own integration (results/ci/closure_fixedpoint.py, walk 1)
         # and archived in w10/ at the wave-11 integration (D176). The record is about
         # W10_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w10": (HERE / "w10", W10_RECEIPT_COMMIT, HERE / "W10_CLOSING.md"),
         # wave 11: closed by the wave-12 integration on the wave-12 branch (CLOSING_BRANCH,
         # D186; results/ci/closure_fixedpoint.py, walk 5) and archived in w11/ by the
         # wave-13 lane `w12-closure-slot-archive-design` (D190). The record is about
         # W11_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w11": (HERE / "w11", W11_RECEIPT_COMMIT, HERE / "W11_CLOSING.md"),
         # wave 12 has no entry and gets none (CLOSED_BY_EARLIER_ORDER below).
         # wave 13: closed by its own integration (results/ci/closure_fixedpoint.py, walk 1)
         # and archived in w13/ at the wave-14 integration (D211), in the order
         # the hand-over plan prints (D203). The record is about
         # W13_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w13": (HERE / "w13", W13_RECEIPT_COMMIT, HERE / "W13_CLOSING.md"),
         # wave 14: closed by its own integration and archived in w14/ at the wave-15
         # integration, in the order the hand-over plan prints (D217). The record is about
         # W14_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w14": (HERE / "w14", W14_RECEIPT_COMMIT, HERE / "W14_CLOSING.md"),
         # wave 15: closed by its own integration and archived in w15/ at the wave-16
         # integration, in the order the hand-over plan prints (D217). The record is about
         # W15_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w15": (HERE / "w15", W15_RECEIPT_COMMIT, HERE / "W15_CLOSING.md"),
         # wave 16: closed by its own integration and archived in w16/ at the wave-17
         # integration, in the order the hand-over plan prints (D217). The record is about
         # W16_RECEIPT_COMMIT, the commit the three receipts were run on.
         "w16": (HERE / "w16", W16_RECEIPT_COMMIT, HERE / "W16_CLOSING.md"),
         # wave 17: the open wave. The receipts are the top-level slot and the record is
         # about HEAD until a later wave archives them (results/ci/README.md, rules for a
         # later wave). One slot serves one wave: results/ci/closure_runbook.py refuses a
         # wave while the record of an earlier one exists and that wave is not archived,
         # and a receipt left in the slot by the archived wave is never this wave's
         # (moved_receipt_problems below, results/ci/slot_transition.py).
         "w17": (HERE, "HEAD", HERE / "W17_CLOSING.md")}
# wave with no slot, ledger or record of its own -> the wave whose closing order ended on
# its integrated head (D186, D190). Wave 12: `hillclimb/w12-integrated-malha` was pushed as
# the last commit of wave 11's order, so the wave-11 receipts are about its contents and
# the wave-11 record is the only record of that head. A W12_CLOSING.md would be rendered
# from the same receipts a second time; results/ci/slot_transition.py fails while one
# exists. Nothing here is typed about that head: slot_transition.py recomputes it.
CLOSED_BY_EARLIER_ORDER: dict[str, str] = {"w12": "w11"}
# open wave -> the branch its closing order is walked on, when that is not the wave's own.
# Wave 11: its integrated head was pushed with the order stopped inside `local_receipt`
# (walk 1, the wave-11 verifier's finding B1). The wave-12 lanes were merged on top of it and
# the order was walked again, to its end, on the wave-12 integrated branch (D186). The slot,
# the ledger and this record stay wave 11's: one closing run, begun there and ended here.
CLOSING_BRANCH: dict[str, str] = {"w11": "hillclimb/w12-integrated-malha"}


def branch_of(wave: str) -> str:
    """The branch the closing order of a wave is walked on and origin holds its head as."""
    return CLOSING_BRANCH.get(wave, f"hillclimb/{wave}-integrated-malha")


# a record whose ref is a commit is history: --check only
ARCHIVED = frozenset(w for w, (_, ref, _) in WAVES.items() if ref != "HEAD")
# open wave -> the integrated head as it was pushed and as its verifier read it (D132).
# The record is compared with this commit; nothing about it is typed in the record.
PUSHED_HEAD: dict[str, str] = {"w17": "e44338c7d63ab3253dd8aafa3130e16eafca61b7"}
# archived wave -> the same commit for a record that was rendered with those sentences
# while its wave was open. They are recomputed against the commit the record is pinned
# to, so they do not move with HEAD (D141). Waves 4 and 5 have no such sentences.
PUSHED_AT_ARCHIVE = {"w7": W7_RECEIPT_COMMIT, "w8": "9d4f89ef00fab37254ec9d22082d8cf58195f513",
                     "w9": "69cf1706f6123795d9c47a64776025e4200bcde6",
                     "w10": "71dc70bfc43e9290b0621c2eb9737e20b8dd9938",
                     "w11": "075271eb1df637e8bcb7204e699ab3cc27bd9b32",
                     "w13": "fe531334ee4c11c762bb1167de840c987bf85330",
                     "w14": "aca2d70ab98ce57fc15ed98840548b101731d55e",
                     "w15": "2d1f81303c4a8173d2a3fe06b9c4a9696a528d9e",
                     "w16": "72cba693eaccd793ceb9b9eef2d9d5a4cbc3ff49"}

spec = importlib.util.spec_from_file_location("ci_validate", ROOT / "scripts/ci_validate.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)

LABEL = {ci.RECEIPT: "local", ci.ACTIONS_RECEIPTS["extended"]: "hosted `fresh-clone`",
         ci.ACTIONS_RECEIPTS["full"]: "hosted `fresh-clone-tex`"}


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False)


def pushed_head_facts(wave: str, ref: str) -> dict | None:
    """What git says about the pushed integrated head of an open wave and the tree the
    record is rendered on (D132). None for a wave with no PUSHED_HEAD entry. Every value
    is recomputed where the record is rendered or checked; none is typed."""
    pushed = PUSHED_HEAD.get(wave)
    if pushed is None:
        return None
    return _head_facts(wave, pushed, ref)


def archived_head_facts(wave: str) -> dict:
    """The same facts for an archived record that carries the sentences, against the
    commit the record is pinned to and never against HEAD (D141)."""
    return _head_facts(wave, PUSHED_AT_ARCHIVE[wave], WAVES[wave][1])


def _head_facts(wave: str, pushed: str, ref: str) -> dict:
    path = WAVES[wave][2]
    # a record rendered outside the repository (a scratch rendering, as a test makes) is
    # in no commit: it is named by its own path, and git answers that no commit holds it
    out = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()
    facts: dict = {"pushed_head": pushed, "record": out, "in_clone": False}
    if _git("cat-file", "-e", f"{pushed}^{{commit}}").returncode != 0:
        return facts
    facts["in_clone"] = True
    facts["record_at_pushed_head"] = _git("cat-file", "-e", f"{pushed}:{out}").returncode == 0
    pushed_content = ci.content_tree_sha256(pushed)
    present = about = 0
    for p in ci.RECEIPTS:
        blob = _git("show", f"{pushed}:{p}")
        if blob.returncode != 0:
            continue
        present += 1
        try:
            about += json.loads(blob.stdout).get("content_tree_sha256") == pushed_content
        except ValueError:
            pass
    facts["receipts_expected"] = len(ci.RECEIPTS)
    facts["receipts_at_pushed_head"] = present
    facts["receipts_about_pushed_head"] = about
    facts["pushed_content"] = pushed_content
    facts["same_content"] = ci.content_tree_sha256(ref) == pushed_content
    facts["pushed_is_ancestor"] = _git("merge-base", "--is-ancestor", pushed, ref).returncode == 0
    names = _git("diff", "--name-only", "-z", "--no-renames", pushed, ref).stdout.split(b"\0")
    outside = sorted(n.decode("utf-8", "surrogateescape") for n in names
                     if n and not n.startswith(ci.CI_DIR.encode() + b"/"))
    facts["paths_differing_outside_ci"] = outside
    return facts


def pushed_head_sentences(facts: dict) -> str:
    """The header sentences about the pushed integrated head, from pushed_head_facts."""
    head = f"`{facts['pushed_head']}`"
    if not facts["in_clone"]:
        return (f"The integrated head as pushed ({head}) is not in the clone this file was "
                "rendered in, so whether it contained this record, and whether the tree this "
                "file was rendered on has its contents, could not be computed.")
    s = [f"The integrated head as pushed ({head}) "
         + ("contained" if facts["record_at_pushed_head"] else "did not contain")
         + f" `{facts['record']}`; of {facts['receipts_expected']} expected receipts, "
         f"{facts['receipts_at_pushed_head']} were in the slot at that commit and "
         f"{facts['receipts_about_pushed_head']} of those were about its contents."]
    if not facts["record_at_pushed_head"]:
        s.append("This record was therefore written after that push; which commit added it is "
                 f"what `git log --diff-filter=A -- {facts['record']}` prints, and it is not "
                 "typed here.")
    if facts["same_content"]:
        s.append("The tree this file was rendered on has the contents of that commit outside "
                 f"`{ci.CI_DIR}/` (content hash `{facts['pushed_content']}` at both), so a "
                 "receipt about this tree is about the pushed head's contents too.")
    else:
        n = facts["paths_differing_outside_ci"]
        shown = ", ".join(f"`{x}`" for x in n[:5]) + (" and others" if len(n) > 5 else "")
        s.append("The tree this file was rendered on does NOT have the contents of that commit: "
                 f"{len(n)} path(s) outside `{ci.CI_DIR}/` differ ({shown}); that commit "
                 + ("is" if facts["pushed_is_ancestor"] else "is not")
                 + " an ancestor of it. The receipts below are about this tree and say nothing "
                 "of the integrated head as pushed.")
    return " ".join(s)


def stale_slot_lines(src: Path, head_content: str) -> list[str]:
    """One bullet per receipt in the open slot that names other contents than the tree the
    record is rendered on: it is a leftover of an earlier closing run, not a run of this
    tree. Whether an archive directory holds the same bytes is compared, not typed."""
    lines = []
    for p in ci.RECEIPTS:
        f = src / Path(p).name
        if not f.is_file():
            continue
        r = json.loads(f.read_text())
        if r.get("content_tree_sha256") == head_content:
            continue
        same = sorted(a.relative_to(ROOT).as_posix() for a in HERE.glob(f"w*/{f.name}")
                      if a.read_bytes() == f.read_bytes())
        where = ("its bytes are those of " + ", ".join(f"`{a}`" for a in same) if same
                 else "no archive directory holds a file with its bytes")
        lines.append(f"- `{f.name}` is marked `stale` in the verdict block: it was run on "
                     f"`{str(r.get('commit'))[:12]}`, for other contents than this tree, and "
                     f"{where}. It is a receipt of an earlier closing run still in the slot, "
                     "not a failed run of this tree and not a run of this tree at all; the "
                     "verdict says no while it is there.")
    return lines


def _archive_blobs(repo: Path) -> dict[str, str]:
    """Tracked path under results/ci/<directory>/ -> blob id, from the index of `repo`.
    The top-level files of results/ci/ (the slot, the records, the programs) are not in it."""
    p = subprocess.run(["git", "ls-files", "-s", "-z", "--", ci.CI_DIR + "/"], cwd=repo,
                       capture_output=True, check=False)
    out = {}
    for row in p.stdout.split(b"\0"):
        if b"\t" not in row:
            continue
        meta, path = row.split(b"\t", 1)
        path = path.decode("utf-8", "surrogateescape")
        if path.count("/") >= 3:
            out[path] = meta.split()[1].decode()
    return out


def last_archived_files(repo: Path = ROOT) -> tuple[str | None, dict[str, str]]:
    """The archive directory results/ci/w<N>/ with the largest N that holds a receipt, and
    its own files (path -> blob id), read from the tree and from no table."""
    names = {Path(p).name for p in ci.RECEIPTS}
    blobs = _archive_blobs(repo)
    waves = {}
    for path in blobs:
        parts = path.split("/")
        if len(parts) == 4 and parts[3] in names and parts[2][:1] == "w" and parts[2][1:].isdigit():
            waves[int(parts[2][1:])] = parts[2]
    if not waves:
        return None, {}
    wave = waves[max(waves)]
    prefix = f"{ci.CI_DIR}/{wave}/"
    return wave, {p: b for p, b in blobs.items()
                  if p.startswith(prefix) and "/" not in p[len(prefix):] and p != prefix + "README.md"}


def moved_receipt_problems(data: bytes, repo: Path = ROOT) -> list[str]:
    """Why a receipt found in the top-level slot is not a receipt of the open wave (D190).

    A receipt is about the tracked tree without results/ci/ (D080), so archiving a wave
    changes no content hash: on a head that differs from the archived run's commit under
    results/ci/ only, the receipts the archived wave left in the slot, or a copy of any
    stored receipt put back there, are green and about the head for every hash gate. Two
    rules, both read from the tree and from git objects, with no table:

      - the bytes are not those of a file tracked under a directory of results/ci/ (an
        archive, a stored run of a pushed head, evidence of a walk of an archived wave);
      - the commit the receipt names holds the last archive directory, file for file, as
        the tree does: the run was made after the archive, on a tree that had it.

    Nothing is asked when the tree holds no archive directory."""
    blobs = _archive_blobs(repo)
    if not blobs:
        return []
    bad = []
    mine = subprocess.run(["git", "hash-object", "--no-filters", "--stdin"], cwd=repo, input=data,
                          capture_output=True, check=False).stdout.decode().strip()
    wave, files = last_archived_files(repo)
    # a copy the open wave's own walk keeps of a receipt a killed call left (D185,
    # results/ci/closure_fixedpoint.py) is a copy of this wave's run, not a stored one: the
    # walks of waves after the last archived one are not asked. Failed evidence there is
    # not green and is refused for that.
    last = int(wave[1:]) if wave else -1
    own = re.compile(re.escape(ci.CI_DIR) + r"/walks/w(\d+)/")
    same = sorted(p for p, b in blobs.items() if b == mine
                  and not ((m := own.match(p)) and int(m.group(1)) > last))
    if same:
        bad.append("its bytes are those of " + ", ".join(f"`{p}`" for p in same[:3])
                   + (" and others" if len(same) > 3 else "")
                   + ": a stored receipt moved or left in the slot, not a run of the open wave")
    try:
        commit = json.loads(data).get("commit")
    except ValueError:
        commit = None
    if wave is not None and isinstance(commit, str):
        missing = [p for p, b in sorted(files.items())
                   if subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{commit}:{p}"],
                                     cwd=repo, capture_output=True, check=False
                                     ).stdout.decode().strip() != b]
        if missing:
            bad.append(f"the commit it names, `{commit[:12]}`, does not hold the archive of {wave} "
                       f"as this tree does ({len(missing)} of {len(files)} file(s), first "
                       f"`{missing[0]}`): the run was not made after that wave was archived")
    return bad


def tests_of(r: dict) -> dict | None:
    return next((s.get("tests") for s in r["steps"] if s["step"] == "test"), None)


def check_output(src: Path, ref: str) -> tuple[int, str]:
    """What `ci_validate.py check --require-all` says, without the dirty-tree clause:
    the record is rendered before it is committed, and the gate itself is run after."""
    head = ci.content_tree_sha256(ref)
    lines, rc = [], 0
    for p in ci.RECEIPTS:
        f = src / Path(p).name
        if not f.is_file():
            rc = 1
            lines.append(f"MISSING {p}")
            continue
        problems = ci.receipt_problems(json.loads(f.read_text()), head)
        # D190: only the slot of an open wave is asked; an archived record is rendered from
        # its own directory against its own commit and keeps its bytes
        moved = moved_receipt_problems(f.read_bytes()) if ref == "HEAD" else []
        rc = rc or bool(problems or moved)
        lines.append(f"{'NOT CURRENT/GREEN' if problems else 'MOVED' if moved else 'ok'} {p}"
                     + "".join(f"\n  - {x}" for x in problems + moved))
    return int(rc), "\n".join(lines)


def render(wave: str = "w5") -> str:
    src, ref, _ = WAVES[wave]
    head_content = ci.content_tree_sha256(ref)
    receipts = {p: json.loads((src / Path(p).name).read_text())
                for p in ci.RECEIPTS if (src / Path(p).name).is_file()}
    obs = json.loads((src / Path(ci.OBSERVATION).name).read_text())
    rc, verdicts = check_output(src, ref)
    commits = sorted({r["commit"] for r in receipts.values()})
    L: list[str] = []
    w = L.append
    if wave == "w4":
        w("# Wave-4 closing record")
        w("")
        w("Generated by `results/ci/closing_record.py` from the JSON files in this directory; "
          "`--check` re-renders it. No figure below is typed.")
        w("")
        w("`docs/W4_INTEGRATION_REPORT.md` defers the outcome of its closing run to this file. "
          "The wave-4 integrated head did not contain it, and the receipts committed there were "
          "about another tree; the wave-4 verifier listed both as blocking. This record and the "
          "receipts beside it were written afterwards by the wave-5 lane `ci-receipt-close`, not "
          "by the integration. The commits that add them change `results/ci/` only.")
        w("")
    elif wave == "w7":
        w("# Wave-7 closing record")
        w("")
        w("Generated by `results/ci/closing_record.py --wave w7` from the JSON files in this "
          "directory; `--check --wave w7` re-renders it. No figure below is typed.")
        w("")
        w("`docs/W7_INTEGRATION_REPORT.md` and `docs/DECISIONS.md` D130 defer the outcome of the "
          f"closing run of `hillclimb/w7-integrated-malha` to this file. "
          f"{pushed_head_sentences(pushed_head_facts(wave, ref) or archived_head_facts(wave))} "
          "The records of the wave-4 "
          f"and wave-5 heads are archived (`{ci.CI_DIR}/README.md`). Wave 6 has no record: "
          "its integrated head was pushed without receipts and none is added afterwards.")
        w("")
    elif wave != "w5":
        n = int(wave[1:])
        # an earlier wave has no record when it was never listed here or is still open
        gone = [k for k in range(6, n) if f"w{k}" not in ARCHIVED
                and f"w{k}" not in CLOSED_BY_EARLIER_ORDER]
        # D190: a wave whose integrated head is the last commit of an earlier wave's order
        covered = [(int(k[1:]), int(v[1:])) for k, v in sorted(CLOSED_BY_EARLIER_ORDER.items(),
                                                              key=lambda kv: int(kv[0][1:]))
                   if int(k[1:]) < n]
        # an archived record keeps its sentences against the commit it is pinned to (D141)
        facts = pushed_head_facts(wave, ref) or (archived_head_facts(wave)
                                                 if wave in PUSHED_AT_ARCHIVE else None)
        w(f"# Wave-{n} closing record")
        w("")
        w(f"Generated by `results/ci/closing_record.py --wave {wave}` from the JSON files in "
          f"this directory; `--check --wave {wave}` re-renders it. No figure below is typed.")
        w("")
        own = f"hillclimb/{wave}-integrated-malha"
        w(f"This is the outcome of the closing run of `{own}` "
          "(D107, step 4), walked by `results/ci/closure_runbook.py`."
          + ("" if branch_of(wave) == own else
             f" The order was not finished on that branch: it was walked to its end on "
             f"`{branch_of(wave)}`, which holds that head and the commits made after it, "
             f"and that is the branch the receipts and the pushed head below are of.")
          + ("" if facts is None else " " + pushed_head_sentences(facts))
          + f" Records of earlier heads are archived (`{ci.CI_DIR}/README.md`)."
          + ("" if not gone else " No record exists for wave" + ("s " if len(gone) > 1 else " ")
             + " and ".join(str(k) for k in gone) + ": "
             + ("each of those integrated heads" if len(gone) > 1 else "that integrated head")
             + " was pushed without receipts and none is added afterwards.")
          + "".join(f" Wave {k} has no record of its own: its integrated head is the last "
                    f"commit of the closing order of wave {v}, and the wave-{v} record is the "
                    "record of that head." for k, v in covered))
        w("")
    else:
        w("# Wave-5 closing record")
        w("")
        w("Generated by `results/ci/closing_record.py` from the JSON files in this directory; "
          "`--check` re-renders it. No figure below is typed.")
        w("")
        w("`docs/W5_INTEGRATION_REPORT.md` and `docs/DECISIONS.md` D109 defer the outcome of the "
          "closing run of `hillclimb/w5-integrated-malha` to this file. It was written by the "
          "wave-5 integration, in the commit that adds the receipts; that commit changes "
          f"`{ci.CI_DIR}/` only. The record of the wave-4 head is `W4_CLOSING.md`, and the "
          f"receipts it was rendered from are in `{ci.CI_DIR}/w4/`.")
        w("")
    w("## Verdict")
    w("")
    w(f"- Receipts present: {len(receipts)} of {len(ci.RECEIPTS)}.")
    w(f"- Commit the receipts were run on: {', '.join(f'`{c}`' for c in commits)}.")
    w(f"- Content hash of the tracked tree without `{ci.CI_DIR}/` at the commit this file "
      f"was rendered on: `{head_content}`.")
    w(f"- Every receipt green and about that content: **{'yes' if rc == 0 else 'no'}**.")
    w("")
    w("```")
    w(verdicts)
    w("```")
    w("")
    w("The gate is `make ci-receipt-check-all`; it also requires a clean working tree, "
      "which a file cannot say about itself.")
    w("")
    w("## Receipts")
    w("")
    w("| receipt | job | tier | platform | steps passed | tests collected | passed | failed "
      "or errored | skipped | tree clean before / after | frozen base |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for p, r in receipts.items():
        t = tests_of(r) or {}
        ok = sum(s["status"] == "passed" for s in r["steps"])
        fb = r["frozen_base"]
        w(f"| `{Path(p).name}` | {LABEL[p]} | {r['tier']} | {r['platform']} | "
          f"{ok} of {len(r['steps'])} | {t.get('collected')} | {t.get('passed')} | "
          f"{len(t.get('failed', [])) + len(t.get('errors', []))} | {len(t.get('skipped', []))} | "
          f"{str(r['tree_clean_before']).lower()} / {str(r['tree_clean_after']).lower()} | "
          f"`{fb['ref']}` at `{str(fb['commit'])[:12]}` |")
    w("")
    for p, r in receipts.items():
        w(f"### `{Path(p).name}` ({LABEL[p]})")
        w("")
        w(f"Content hash in the receipt: `{r['content_tree_sha256']}`. Tools: "
          + "; ".join(f"{k}: {v if v else 'absent'}" for k, v in r["tools"].items()) + ".")
        w("")
        w("| step | status | exit | seconds |")
        w("|---|---|---|---|")
        for s in r["steps"]:
            w(f"| `{s['step']}` | {s['status']} | "
              f"{'' if s['exit_code'] is None else s['exit_code']} | {s['seconds']} |")
        w("")
    w("## Hosted run")
    w("")
    w(f"Read through the GitHub REST API at {obs['observed_at_utc']} "
      f"(`{Path(ci.OBSERVATION).name}`).")
    w("")
    for b in obs.get("branches", []):
        w(f"- Branch `{b['branch']}`, remote head `{b['remote_head']}`: `{b['verdict']}`.")
        for run in b["runs_at_remote_head"]:
            w(f"  - Run {run['id']} ({run['event']}): {run['status']}, {run['conclusion']}. "
              f"{run['html_url']}")
            for j in run["jobs"]:
                done = sum(st["conclusion"] == "success" for st in j["steps"])
                w(f"    - Job `{j['name']}` on `{j['runner_os_label']}`: {j['conclusion']}, "
                  f"{done} of {len(j['steps'])} workflow steps succeeded.")
    for s in obs.get("actions_receipts", []):
        w(f"- Stored byte for byte: `{s['path']}` from run {s['run_id']}, artifact "
          f"`{s['artifact']}`, file SHA-256 `{s['sha256']}`.")
    for p in obs.get("actions_receipts_missing", []):
        w(f"- No receipt stored for `{p}`.")
    w("")
    w("## What this record does and does not show")
    w("")
    if wave == "w4":
        w("- The local receipt, when present, is one invocation of `scripts/ci_validate.py run --tier full` in "
          "a clone of the wave-4 head on a shared machine, with the frozen base named in the "
          "table. It is not the integrator's run: the wave-4 verifier's report says that run was "
          "terminated before it wrote a receipt.")
        w("- The two hosted receipts and the observation were committed while the local run was "
          f"still in progress. That commit changes `{ci.CI_DIR}/` only, which the content hash "
          "and the run's own clean-tree test both leave out; the local receipt names the commit "
          "it started on.")
        w("- When the table above has no local row, the local run had not finished when this "
          "file was rendered, and the verdict says no for that reason.")
        w("- The hosted jobs compare frozen paths with the base named in their rows, which is "
          "the workflow's default and not the previous integrated head. The local row names the "
          "base it used.")
        w("- A step is what its command checks and no more. `tectonic` is absent from both "
          "hosted machines (see the tools lines); no tier runs `make hf-fresh`, which reports "
          "the release indexes stale at a closed head by design (D098), nor "
          "`make seed521-design-check` or the overlay checks.")
        w("- The receipts are about file contents, not about a commit id. They hold at the "
          "commit that adds this file and at no later commit that changes a file outside "
          f"`{ci.CI_DIR}/`; `make ci-receipt-check-all` says which is the case where you read this.")
        w("- The workflow runs again on the commit that adds this file. That run is not fetched "
          "here; it validates the same contents outside this directory.")
        w("- Wave-3 verifier residual 2 (`make ci-receipt-check` red at the integrated head) is "
          "closed by this commit if and only if the verdict above is yes.")
    elif wave != "w5":
        fresh = src / "fresh_clone_run.json"
        if fresh.is_file():
            fr = json.loads(fresh.read_text())
            w("- The local receipt is the file one fresh-clone run wrote (D108; "
              "`fresh_clone_run.json`, commit `" + str(fr.get("commit"))[:12] + "`): a clone "
              "of that commit with history in an empty directory, bootstrapped there, validated "
              "there once. It is fresh in its files, not in its machine.")
        else:
            w("- No `fresh_clone_run.json` is beside the receipts: a local receipt, when "
              "present, is not shown to come from a fresh clone.")
        w("- When the table above has no row for a receipt, that run had not finished or had "
          "not been fetched when this file was rendered, and the verdict says no for that reason.")
        L.extend(stale_slot_lines(src, head_content))
        w("- Each row names the frozen base its run compared with (D111: the previous "
          "integrated head from `results/provenance/frozen_bases.json` unless a base was "
          "passed).")
        w("- A step is what its command checks and no more; the tools lines say which engines "
          "each machine had. The step tables above are the list of what ran; a check that is "
          "not a step there was not run by these receipts.")
        w("- The receipts are about file contents, not about a commit id. They hold at the "
          "commit that adds this file and at no later commit that changes a file outside "
          f"`{ci.CI_DIR}/`; `make ci-receipt-check-all` says which is the case where you read this.")
        w("- The workflow runs again on the commit that adds this file. That run is not fetched "
          "here; it validates the same contents outside this directory.")
    else:
        fresh = src / "fresh_clone_run.json"
        if fresh.is_file():
            fr = json.loads(fresh.read_text())
            w("- The local receipt is the file one fresh-clone run wrote (D108; "
              "`fresh_clone_run.json`, commit `" + str(fr.get("commit"))[:12] + "`): a clone "
              "of that commit with history in an empty directory, bootstrapped there, validated "
              "there once. It is fresh in its files, not in its machine.")
        else:
            w("- The local receipt, when present, is one invocation of "
              "`scripts/ci_validate.py run` in the integration's working tree, not in a fresh "
              "clone: no `fresh_clone_run.json` is beside it.")
        w("- When the table above has no row for a receipt, that run had not finished or had "
          "not been fetched when this file was rendered, and the verdict says no for that reason.")
        w("- The hosted jobs compare frozen paths with the base named in their rows, which is "
          "the workflow's default and not the previous integrated head. The local row names the "
          "base it used.")
        w("- A step is what its command checks and no more; the tools lines say which engines "
          "each machine had. No tier runs `make hf-fresh`, `make release-order`, "
          "`make writers-check`, `make seed521-design-check`, `make seed521-overlay-check` or "
          "the overlay checks.")
        w("- The receipts are about file contents, not about a commit id. They hold at the "
          "commit that adds this file and at no later commit that changes a file outside "
          f"`{ci.CI_DIR}/`; `make ci-receipt-check-all` says which is the case where you read this.")
        w("- The workflow runs again on the commit that adds this file. That run is not fetched "
          "here; it validates the same contents outside this directory.")
        w("- Wave-4 verifier blocking finding 1 (`make ci-receipt-check` red at the integrated "
          "head, local receipt absent) is closed at this head if and only if the verdict above "
          "is yes and all three receipts are present.")
    return "\n".join(L) + "\n"


def main() -> int:
    args = sys.argv[1:]
    wave = args[args.index("--wave") + 1] if "--wave" in args else "w5"
    if wave not in WAVES:
        print(f"closing record: no wave {wave!r}; known: {', '.join(sorted(WAVES))}")
        return 2
    out = WAVES[wave][2]
    with contextlib.redirect_stdout(io.StringIO()):
        text = render(wave)
    if "--check" in args:
        if not out.is_file() or out.read_text() != text:
            print(f"closing record: STALE ({out.relative_to(ROOT)} is not what the receipts render)")
            return 1
        print(f"closing record: ok ({out.relative_to(ROOT)} equals the rendering of the receipts)")
        return 0
    if wave in ARCHIVED:
        print(f"closing record: {out.relative_to(ROOT)} is archived and is not rewritten; "
              f"use --check (results/ci/README.md)")
        return 2
    out.write_text(text)
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
