"""The hand-over of the slot and of the final-head rows of a closed wave, planned and rehearsed (D203).

    uv run python results/ci/slot_handover.py plan                 # what the archive of the open wave needs, in order, and what is done; writes nothing
    uv run python results/ci/slot_handover.py carry-out FILE       # a bundle as a blob under refs/malha/final-head-local/ of this clone; no commit, no branch moves
    uv run python results/ci/slot_handover.py carry-in [--fetch] [--store]   # read every such ref; --fetch takes them from origin first, moving no branch
    uv run python results/ci/slot_handover.py rehearse --write     # the hand-over in scratch clones, results/ci/slot_handover/
    uv run python results/ci/slot_handover.py rehearse --check     # the committed record is what a rerun gives

Two things about a closed head are in no tree when it is closed and both need a later
commit: the slot of results/ci/ must be archived before the next wave has a record (D190),
and the rows `final_head_tests.py` wrote about the head are in the git directory of the
clone that made them (D168, D192). The wave-13 verifier report, not blocking, 6, names
both for the wave-13 head. This script does neither in the tree. It gives the order, and
shows on scratch clones that the order can be walked and that each wrong order is seen.

What happened while this was written is the reason for the second half. The local rows of
the wave-13 head were in the git directories of two clones (LOST below). Both clones were
removed from the machine before any commit stored a bundle of them. What is stored for
that head is the hosted run, read again through the API. A row that waits in a git
directory for the next commit is lost with the directory; `carry-out` puts the bundle
under a ref of its own, which can be pushed to any remote without a commit and without
moving a branch, and `carry-in` reads it in another clone, by the rules of
`final_head_export.py verify`, and stores it there. In D203 whether a host accepted such
a ref was not observed; the transport does not depend on a host's keeping it, because a
consistent bundle can be carried again or stored in the tree.

`plan` reads the tree and git and is committed nowhere, because the hand-over changes it.
What is typed is HANDOVER (the pushed head of each wave) and LOST. The table entry the
integration types into receipt_index.ARCHIVE is printed from git: the commit the slot
receipts name, and that the pushed head differs from it under results/ci/ only.

`rehearse` works at the pushed head of the wave, in clones that share objects and check
out results/ci/ only, with fixed names and dates, so the record names the same commits
on every machine and does not move with HEAD. It moves when a bundle of that head is
stored, as REHEARSAL.json of D192 does. Wave 13 keeps the two files written before the
record became wave-specific; wave 14 and later waves write under a directory of their
own. Since D217 the rehearsal also exercises the archive's copy of the stored hosted
row with small fixture files marked as fixtures: the real observation is evidence and
is never invented. `carry-in --fetch` fetches the transport refs without moving a
branch; a ref is transport, not evidence, and the tracked store is the durable hand-over.
Nothing here is a validation run, and no test is run. The script sits under results/ci/
for the reason slot_transition.py does.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str):
    key = f"_malha_slot_handover_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


st = _load("slot_transition")
fx = _load("final_head_export")
ri, cr, ci, ft = st.ri, st.cr, st.ci, fx.ft

SCHEMA = "malha-slot-handover/1"
OUT_DIR = HERE / "slot_handover"
# wave 13 was rehearsed before the record became wave-specific; keep its two files where
# that lane wrote them. Wave 14 and later waves have a directory of their own, so a later
# rehearsal never rewrites the record of an earlier hand-over.
RECORD, NOTE = OUT_DIR / "HANDOVER.json", OUT_DIR / "README.md"


def record_paths(wave: str) -> tuple[Path, Path]:
    if wave == "w13":
        return RECORD, NOTE
    return OUT_DIR / wave / "HANDOVER.json", OUT_DIR / wave / "README.md"
SCRATCH_DIR = "slot-handover"                    # inside the git directory
REF_PREFIX = "refs/malha/final-head-local"
REF = re.compile(rf"^{re.escape(REF_PREFIX)}/([0-9a-f]{{40}})/([0-9a-f]{{16}})$")
SLOT_FILES = [*ri.RECEIPT_NAMES, ri.OBSERVATION_NAME, "fresh_clone_run.json"]
OK, RED, REFUSED = 0, 1, 2
# wave -> the head origin held when the wave was closed, as its verifier read it. Typed.
HANDOVER = {"w13": {"pushed_head": "d1f32ae390174cd88bc20e8ccc47d1e0128515a8"},
            # the head of hillclimb/w14-integrated-malha as the wave-14 verifier read it;
            # its slot receipts were run on an ancestor and differ under results/ci/ only
            "w14": {"pushed_head": "fb33f4917dcae57e57dde80903ae62dcb063365a"},
            # the head of hillclimb/w15-integrated-malha as the wave-15 verifier read it;
            # its slot receipts were run on an ancestor and differ under results/ci/ only
            "w15": {"pushed_head": "00df87dc626cf1664900e883d12614b96ff67a0e"},
            # the head of hillclimb/w16-integrated-malha as the wave-16 verifier read it;
            # its slot receipts were run on an ancestor and differ under results/ci/ only
            "w16": {"pushed_head": "b881778410975b6e172cf2c6d17b8ab668ac1cb4"}}
# Bundles that were named and are held by no file this lane could read. Typed: the names
# were listed by this lane with `ls` in the git directories of the two clones on the
# shared machine, and the directory that held both clones was gone at the next command.
# A name is <commit>.<first 16 hex of the SHA-256 of the file>: a file with these bytes,
# should one be found, stores under exactly this name and needs nobody's word.
LOST = [
    {"commit": "d1f32ae390174cd88bc20e8ccc47d1e0128515a8", "sha256_16": "3bbc2346d9bef05e",
     "of": "the wave-13 verifier's clone (a local run of the whole suite)",
     "named_by": "the wave-13 verifier report, not blocking, 6"},
    {"commit": "d1f32ae390174cd88bc20e8ccc47d1e0128515a8", "sha256_16": "df6adcc6dcb064c0",
     "of": "the wave-13 integrator's clone, exported before its hosted row was appended",
     "named_by": "a listing of that clone's git directory by this lane"},
]


def git(*args: str, repo: Path = ROOT, data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, input=data, check=False)


def out_of(*args: str, repo: Path = ROOT) -> str | None:
    p = git(*args, repo=repo)
    return p.stdout.decode().strip() if p.returncode == 0 else None


def open_wave() -> str:
    return next(w for w in cr.WAVES if w not in cr.ARCHIVED)


# ------------------------------------------------------------------ what the table entry is


def proposed(wave: str, repo: Path = ROOT) -> dict:
    """The entry of receipt_index.ARCHIVE for `wave`, from the typed pushed head and git."""
    head = HANDOVER[wave]["pushed_head"]
    problems = []
    named = {}
    for name in ri.RECEIPT_NAMES:
        p = git("cat-file", "blob", f"{head}:{ci.CI_DIR}/{name}", repo=repo)
        try:
            named[name] = json.loads(p.stdout).get("commit") if p.returncode == 0 else None
        except ValueError:
            named[name] = None
    commits = sorted({c for c in named.values() if c})
    if len(commits) != 1 or None in named.values():
        problems.append(f"the receipts in the slot at {head[:12]} do not name one commit "
                        f"({', '.join(c[:12] for c in commits) or 'none'})")
    run_on = commits[0] if len(commits) == 1 else None
    same = bool(run_on) and fx.in_clone(run_on, repo) and \
        ft.content_tree_sha256(run_on, repo) == ft.content_tree_sha256(head, repo)
    if run_on and not same:
        problems.append(f"{head[:12]} does not have the contents of {run_on[:12]} outside "
                        f"{ci.CI_DIR}/")
    missing = [n for n in SLOT_FILES + [st.record_name(wave)]
               if out_of("rev-parse", "--verify", "--quiet", f"{head}:{ci.CI_DIR}/{n}",
                         repo=repo) is None]
    if missing:
        problems.append(f"{head[:12]} holds no {', '.join(missing)}")
    return {"wave": wave, "receipts_were_run_on": run_on,
            "pushed_head_differs_from_it_under_results_ci_only": same,
            "entry": {"branch": cr.branch_of(wave), "integrated_head": head, "slot_commit": head,
                      "files": list(SLOT_FILES), "gap_closed_by": None},
            "problems": problems}


def table(wave: str, repo: Path = ROOT) -> dict:
    return {**ri.ARCHIVE, wave: proposed(wave, repo)["entry"]}


# ------------------------------------------------------------------ plan (reads the tree)


def plan(wave: str | None = None, repo: Path = ROOT, ci_dir: Path | None = None) -> dict:
    """The steps of the hand-over in the order they must be committed, and which hold in
    the tree read. Never committed: the hand-over itself changes every answer."""
    wave = wave or open_wave()
    ci_dir = ci_dir or repo / ci.CI_DIR
    if wave not in HANDOVER:
        return {"wave": wave, "steps": [], "problems": [f"no pushed head is typed for {wave}"]}
    pr = proposed(wave, repo)
    head = pr["entry"]["integrated_head"]
    names = sorted(p.name for p in ci_dir.iterdir())
    late = st.later_records(names, wave)
    stores = [s for s in st.STORES if (ci_dir / s / wave / ri.FINAL_OBS).is_file()]
    bundles = sorted(p.name for p in (ci_dir / fx.STORE / head).glob("*.json")) \
        if (ci_dir / fx.STORE / head).is_dir() else []
    sources: dict[str, list[str]] = {}
    for b in bundles:
        try:
            rows = fx.parse_rows(json.loads((ci_dir / fx.STORE / head / b).read_text())
                                 ["rows_file"]["text"])
        except (ValueError, KeyError, TypeError):
            rows = []
        sources[b] = sorted({str(r.get("source")) for r in rows})
    lost = [x for x in LOST if x["commit"] == head and f"{x['sha256_16']}.json" not in bundles]
    archived = (ci_dir / wave).is_dir()
    typed = wave in ri.ARCHIVE
    steps = [
        {"n": 1, "what": f"the hosted run of the pushed head {head[:12]} is stored "
                         f"({ci.CI_DIR}/final_head/{wave}/ when green, final_head_tests/{wave}/ "
                         "when red): `make ci-final-head FINAL_HEAD_WAVE=" + wave + "` with "
                         "its pin in final_head_evidence.FINAL_HEADS; D157 lets no wave be archived without it",
         "done": bool(stores), "found": stores},
        {"n": 2, "what": f"every bundle of rows about {head[:12]} that still exists is in "
                         f"{ci.CI_DIR}/{fx.STORE}/: `make final-head-export-store BUNDLE=<file>`, "
                         "or `make final-head-carry-in FETCH=1 STORE=1` for ones carried "
                         "under refs; then `make final-head-export-rehearsal`",
         "done": bool(bundles), "found": sources,
         "named_and_held_by_no_file": [f"{x['commit'][:12]}.{x['sha256_16']}" for x in lost],
         "local_row_stored": any("local" in s for s in sources.values())},
        {"n": 3, "what": f"the tree holds no closing record of a wave after {wave}; the archive "
                         "is committed before one is written",
         "done": not late, "found": late},
        {"n": 4, "what": f"receipt_index.ARCHIVE holds {wave} as printed below; "
                         f"closing_record.WAVES pins {wave} to the commit its receipts were run "
                         "on and names the next open wave; PUSHED_HEAD moves to PUSHED_AT_ARCHIVE",
         "done": typed, "found": pr["entry"] if not typed else ri.ARCHIVE[wave]},
        {"n": 5, "what": f"`slot_transition.py archive --wave {wave}` and one commit that adds "
                         f"{ci.CI_DIR}/{wave}/ and changes nothing in the slot (steps 4 and 5 "
                         "are one commit; it changes results/ci/ only)",
         "done": archived, "found": sorted(p.name for p in (ci_dir / wave).iterdir())
         if archived else []},
        {"n": 6, "what": "`slot_transition.py write`, `receipt_index.py` re-rendered; then "
                         "`make slot-transition-check ci-archive-check ci-final-head-check "
                         "final-head-local-check`. `make slot-transition-gate` refuses the tree "
                         "from here until the closing run of the next wave replaces the slot",
         "done": archived and typed and not st.build(repo)["problems"]
         and wave in {w["wave"] for w in st.build(repo)["waves"] if w.get("holds")},
         "found": None},
    ]
    problems = list(pr["problems"])
    if archived and not typed:
        problems.append(f"{ci.CI_DIR}/{wave}/ exists and receipt_index.ARCHIVE holds no {wave}")
    if archived and not stores:
        problems.append(f"{wave} is archived and the hosted run of its pushed head is not stored")
    return {"wave": wave, "pushed_head": head, "receipts_were_run_on": pr["receipts_were_run_on"],
            "steps": steps, "next": next((s["n"] for s in steps if not s["done"]), None),
            "problems": problems}


def plan_cmd(wave: str | None = None, out=print) -> int:
    p = plan(wave)
    tag = "slot handover plan"
    for s in p["steps"]:
        out(f"{tag}: {s['n']}. [{'done' if s['done'] else 'OPEN'}] {s['what']}")
        if s["n"] == 2:
            for b, src in s["found"].items():
                out(f"{tag}:      stored {b}: rows from {', '.join(src) or 'nothing readable'}")
            for x in s["named_and_held_by_no_file"]:
                out(f"{tag}:      NOT HELD {x}.json: named, and in no file this tree or lane holds")
            if s["done"] and not s["local_row_stored"]:
                out(f"{tag}:      no local row of {p['pushed_head'][:12]} is stored")
        if s["n"] == 4 and not s["done"]:
            out(f"{tag}:      \"{p['wave']}\": " + json.dumps(s["found"]))
            out(f"{tag}:      receipts were run on {p['receipts_were_run_on']}")
    for x in p["problems"]:
        out(f"{tag}: PROBLEM ({x})")
    if not p["problems"] and p["steps"]:
        out(f"{tag}: {p['wave']}: " + ("every step holds" if p["next"] is None else
                                      f"the next step is {p['next']}; nothing was written"))
    return RED if p["problems"] else OK


# ------------------------------------------------------------------ carry (git directory only)


def ref_of(data: bytes, commit: str) -> str:
    return f"{REF_PREFIX}/{commit}/{fx.sha256(data)[:16]}"


def carry_out(path: Path, repo: Path = ROOT, out=print) -> int:
    """The bundle as a blob of this clone under a ref named by its commit and its bytes."""
    tag = "slot handover carry-out"
    data = path.read_bytes()
    res = fx.verify(data, repo)
    if res["state"] != "consistent":
        for p in res["problems"]:
            out(f"{tag}: REFUSED ({p})")
        return REFUSED
    ref = ref_of(data, res["commit"])
    blob = git("hash-object", "-w", "--no-filters", "--stdin", repo=repo, data=data).stdout.decode().strip()
    have = out_of("rev-parse", "--verify", "--quiet", ref, repo=repo)
    if have and have != blob:
        out(f"{tag}: REFUSED ({ref} points at other bytes; a carried bundle is not replaced)")
        return REFUSED
    if git("update-ref", ref, blob, repo=repo).returncode:
        out(f"{tag}: REFUSED (git did not take {ref})")
        return REFUSED
    out(f"{tag}: {ref} is blob {blob[:12]} ({res['verdict']} at {res['commit'][:12]}); no commit "
        f"was made and no branch moved. `git push <remote> {ref}` carries it")
    return OK


def carried(repo: Path = ROOT) -> list[dict]:
    """Every ref under REF_PREFIX of the clone, read by the rules of `verify`."""
    listed = out_of("for-each-ref", "--format=%(refname) %(objectname) %(objecttype)",
                    REF_PREFIX + "/", repo=repo) or ""
    res = []
    for line in listed.splitlines():
        ref, obj, kind = line.split()
        e = {"ref": ref, "problems": [], "verdict": None, "data": None}
        m = REF.match(ref)
        if not m:
            e["problems"].append("not a ref <commit>/<16 hex>")
        if kind != "blob":
            e["problems"].append(f"points at a {kind}, not at a blob")
        else:
            data = git("cat-file", "blob", obj, repo=repo).stdout
            v = fx.verify(data, repo)
            if m and fx.sha256(data)[:16] != m.group(2):
                e["problems"].append("the blob is not the bytes the ref is named by")
            if m and v["commit"] != m.group(1):
                e["problems"].append(f"the bundle is of {v['commit']}, not of the commit the ref "
                                     "names")
            if v["state"] != "consistent":
                e["problems"] += v["problems"]
            e.update(verdict=v["verdict"], data=data, commit=v["commit"])
        res.append(e)
    return res


def fetch_carried(repo: Path = ROOT, remote: str = "origin", out=print) -> int:
    """Fetch every carried bundle ref, moving no branch and writing nothing in the tree."""
    tag = "slot handover carry-in"
    refspec = f"{REF_PREFIX}/*:{REF_PREFIX}/*"
    p = git("fetch", "--no-tags", remote, refspec, repo=repo)
    if p.returncode:
        out(f"{tag}: REFUSED (git fetch {remote} {refspec} exited {p.returncode}: "
            f"{p.stderr.decode(errors='replace').strip()[:200]})")
        return REFUSED
    out(f"{tag}: fetched {refspec} from {remote}; no branch moved and nothing in the tree was written")
    return OK


def carry_in(repo: Path = ROOT, store: bool = False, fetch: bool = False,
             remote: str = "origin", out=print) -> int:
    tag = "slot handover carry-in"
    rc = OK
    if fetch:
        rc = fetch_carried(repo, remote, out)
        if rc:
            return rc
    found = carried(repo)
    for e in found:
        for p in e["problems"]:
            out(f"{tag}: REFUSED ({e['ref']}: {p})")
        if e["problems"]:
            rc = REFUSED
            continue
        out(f"{tag}: {e['ref']}: consistent, {e['verdict']} at {e['commit'][:12]}")
        if store:
            tmp = Path(tempfile.mkdtemp(prefix="carry-in-", dir=_scratch_base(repo)))
            try:
                f = tmp / "bundle.json"
                f.write_bytes(e["data"])
                rc = max(rc, fx.store(f, repo, out=out))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    if not found:
        out(f"{tag}: this clone holds no ref under {REF_PREFIX}/")
    return rc


def _scratch_base(repo: Path) -> Path:
    base = ft.local_dir(repo).parent / SCRATCH_DIR
    base.mkdir(parents=True, exist_ok=True)
    return base


# ------------------------------------------------------------------ rehearsal in scratch clones


def _clone(source: Path, parent: Path, name: str, commit: str) -> Path:
    repo = parent / name
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(source), str(repo)],
                   check=True, capture_output=True)
    fx._sgit(repo, "sparse-checkout", "set", "--no-cone", f"/{ci.CI_DIR}/")
    fx._sgit(repo, "checkout", "-q", "-b", name, commit)
    return repo


def _commit(repo: Path, msg: str) -> str:
    fx._sgit(repo, "add", "-A", ci.CI_DIR)
    fx._sgit(repo, "commit", "-qm", msg)
    return fx._sgit(repo, "rev-parse", "HEAD")


def _facts(wave: str, repo: Path, tbl: dict) -> dict:
    w = st.wave_facts(wave, repo, tbl)
    return {k: w.get(k) for k in (
        "archive_commit", "slot_commit_is_an_ancestor_of_it",
        "every_file_is_the_blob_of_the_slot_commit", "copied_in_place_from_an_unchanged_slot",
        "own_record_in_the_tree_of_the_archive_commit",
        "records_of_later_waves_in_the_tree_of_the_archive_commit", "holds", "what_does_not_hold")}


def rehearse_archive(wave: str, source: Path, tmp: Path) -> dict:
    """The archive of `wave` walked in a clone at its pushed head, and each wrong order."""
    tbl = table(wave, source)
    head = tbl[wave]["slot_commit"]
    nxt = f"W{st.num(wave) + 1}_CLOSING.md"
    repo = _clone(source, tmp, "archive", head)
    cdir = repo / ci.CI_DIR
    # Step 1 of the plan ends in a commit that stores the hosted run under final_head/<wave>/.
    # That commit is the integration's and does not exist yet for the open wave. The archive
    # mechanism copies bytes and judges nothing about them, so exercise that copy with a
    # fixture plainly marked as one; nothing here is evidence about the wave's run.
    fixture = {
        ri.FINAL_OBS: (json.dumps({"fixture": "byte-copy rehearsal only, not a hosted observation",
                                   "wave": wave}, sort_keys=True) + "\n").encode(),
        f"{ri.FINAL_DIR}/github_actions_receipt.json":
            b"{\"fixture\": \"byte-copy rehearsal only, extended\"}\n",
        f"{ri.FINAL_DIR}/github_actions_full_receipt.json":
            b"{\"fixture\": \"byte-copy rehearsal only, full\"}\n",
    }
    for rel, data in sorted(fixture.items()):
        f = cdir / "final_head" / wave / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    fixture_commit = _commit(repo, "store the hosted-run copy fixture")
    lines: list[str] = []
    steps = []

    def step(name: str, expected: int, rc: int, **more) -> None:
        said = next((x for x in lines if "refused" in x.lower()), "")
        steps.append({"step": name, "expected_exit": expected, "exit": rc,
                      "as_expected": rc == expected and all(v is not False for v in more.values()),
                      "said": re.sub(r"\s+", " ", said)[:200] or None, **more})
        lines.clear()

    (cdir / nxt).write_text("a record of the next wave, written first\n")
    step(f"archive while the tree holds {nxt}", REFUSED,
         st.archive(wave, cdir, repo, tbl, out=lines.append), nothing_written=not (cdir / wave).exists())
    (cdir / nxt).unlink()
    other = {**tbl, wave: {**tbl[wave], "slot_commit": ri.ARCHIVE["w11"]["slot_commit"]}}
    step("archive from a slot commit that does not hold the wave's record", REFUSED,
         st.archive(wave, cdir, repo, other, out=lines.append),
         nothing_written=not (cdir / wave).exists())
    (cdir / wave).mkdir()
    (cdir / wave / SLOT_FILES[0]).write_text("{}\n")
    step("archive over a destination that holds other bytes", REFUSED,
         st.archive(wave, cdir, repo, tbl, out=lines.append),
         nothing_else_written=sorted(p.name for p in (cdir / wave).iterdir()) == [SLOT_FILES[0]])
    shutil.rmtree(cdir / wave)
    rc = st.archive(wave, cdir, repo, tbl, out=lines.append)
    blobs = {n: fx._sgit(repo, "hash-object", "--no-filters", f"{ci.CI_DIR}/{wave}/{n}")
             == fx._sgit(repo, "rev-parse", f"{head}:{ci.CI_DIR}/{n}") for n in SLOT_FILES}
    copied = {rel: (cdir / wave / rel).is_file() and (cdir / wave / rel).read_bytes() == data
              for rel, data in fixture.items()}
    step("archive", OK, rc, files=len(blobs), each_is_the_blob_of_the_pushed_head=all(blobs.values()),
         stored_run_of_the_pushed_head_copied=all(copied.values()))
    step("archive again", OK, st.archive(wave, cdir, repo, tbl, out=lines.append),
         tree_unchanged=fx._sgit(repo, "status", "--porcelain", "--", ci.CI_DIR).count("\n") == 0)
    at = _commit(repo, f"archive {wave}")
    good = _facts(wave, repo, tbl)
    moved = {n: bool(cr.moved_receipt_problems((cdir / n).read_bytes(), repo))
             for n in ri.RECEIPT_NAMES}
    # the gate of D190 on the scratch tree, with the record this table gives
    rec = {"waves": [st.wave_facts(wave, repo, tbl)]}
    gate = st.tree_problems(cdir, repo, rec)
    # a wrong order: the slot is overwritten first, the archive reconstructed afterwards
    late = _clone(source, tmp, "reconstructed", head)
    ldir = late / ci.CI_DIR
    (ldir / SLOT_FILES[0]).write_text("{\"a receipt of the next wave\": true}\n")
    _commit(late, "the next wave overwrites the slot")
    step("archive after the slot was overwritten (from the objects of the pushed head)", OK,
         st.archive(wave, ldir, late, tbl, out=lines.append))
    _commit(late, f"archive {wave}, reconstructed")
    recon = _facts(wave, late, tbl)
    # a wrong order: the record of the next wave is committed first, the archive placed by hand
    first = _clone(source, tmp, "record-first", head)
    fdir = first / ci.CI_DIR
    (fdir / nxt).write_text("a record of the next wave, written first\n")
    _commit(first, "the record of the next wave")
    step("archive after the record of the next wave was committed", REFUSED,
         st.archive(wave, fdir, first, tbl, out=lines.append))
    (fdir / wave).mkdir()
    for n in SLOT_FILES:
        (fdir / wave / n).write_bytes(git("cat-file", "blob", f"{head}:{ci.CI_DIR}/{n}",
                                          repo=first).stdout)
    _commit(first, f"archive {wave}, by hand, after the record")
    after = _facts(wave, first, tbl)
    after_gate = st.tree_problems(fdir, first, {"waves": [st.wave_facts(wave, first, tbl)]})
    return {
        "wave": wave, "at": head, "table_entry": tbl[wave], "steps": steps,
        "hosted_row_copy_fixture": {
            "what": "three small files under results/ci/final_head/<wave>/ in the scratch clone, "
                    "committed there before the archive; they exercise the byte-copy path of "
                    "slot_transition.archive and are not a hosted observation",
            "commit": fixture_commit,
            "files": {rel: {"sha256": fx.sha256(data), "copied_byte_for_byte": copied[rel]}
                      for rel, data in sorted(fixture.items())}},
        "in_order": {**good, "archive_commit_changes_results_ci_only":
                     ft.content_tree_sha256(at, repo) == ft.content_tree_sha256(head, repo)},
        "receipts_left_in_the_slot_are_refused_as_the_next_wave_s": moved,
        "gate_of_the_scratch_tree_refuses": bool(gate), "gate_first_refusal": (gate or [None])[0],
        "reconstructed_after_the_slot_was_overwritten": recon,
        "placed_after_the_record_of_the_next_wave": {
            **after, "gate_names_the_record": any(nxt in p for p in after_gate)},
        "all_as_expected": all(s["as_expected"] for s in steps) and good["holds"] is True
        and all(moved.values()) and bool(gate) and recon["holds"] is False
        and recon["copied_in_place_from_an_unchanged_slot"] is False
        and after["holds"] is False
        and after["records_of_later_waves_in_the_tree_of_the_archive_commit"] == [nxt]
        and any(nxt in p for p in after_gate)}


def rehearse_carry(rel: str, source: Path, tmp: Path, n: int) -> dict:
    """One stored bundle carried from a clone that is then removed to a clone that never
    held it, through a bare repository, with no commit in the first clone."""
    data = (source / rel).read_bytes()
    commit = json.loads(data)["commit"]
    rec = {"bundle": rel, "sha256": fx.sha256(data), "commit": commit, "ref": ref_of(data, commit)}
    lines: list[str] = []
    a = _clone(source, tmp, f"maker-{n}", commit)
    remote = tmp / f"remote-{n}.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, capture_output=True)
    f = tmp / f"bundle-{n}.json"
    f.write_bytes(data)
    before = fx._sgit(a, "rev-parse", "HEAD")
    rc = carry_out(f, a, out=lines.append)
    rec["carry_out"] = {"exit": rc, "head_of_the_clone_unchanged": fx._sgit(a, "rev-parse", "HEAD") == before,
                        "tree_of_the_clone_clean": fx._sgit(a, "status", "--porcelain") == ""}
    fx._sgit(a, "push", "-q", str(remote), rec["ref"])
    edited = data.replace(b"green", b"red", 1) if b"green" in data else data + b" "
    blob = git("hash-object", "-w", "--stdin", repo=a, data=edited).stdout.decode().strip()
    bad_ref = f"{REF_PREFIX}/{commit}/{'0' * 16}"
    fx._sgit(a, "update-ref", bad_ref, blob)
    fx._sgit(a, "push", "-q", str(remote), bad_ref)
    rec["remote_holds"] = {"refs": len(fx._sgit(remote, "for-each-ref", REF_PREFIX + "/").splitlines()),
                           "branches": len(fx._sgit(remote, "for-each-ref", "refs/heads/").splitlines())}
    shutil.rmtree(a)                             # the clone that made the bundle is gone
    b = _clone(source, tmp, f"reader-{n}", commit)
    fx._sgit(b, "fetch", "-q", str(remote), f"{REF_PREFIX}/*:{REF_PREFIX}/*")
    found = {e["ref"]: e for e in carried(b)}
    rec["carry_in"] = {
        "refs_read": len(found),
        "the_bundle": {"problems": found[rec["ref"]]["problems"], "verdict": found[rec["ref"]]["verdict"],
                       "bytes_equal": found[rec["ref"]]["data"] == data},
        "control_a_ref_whose_blob_is_not_its_name": {
            "refused": bool(found[bad_ref]["problems"]),
            "first_refusal": (found[bad_ref]["problems"] or [None])[0]}}
    rc_all = carry_in(b, store=True, out=lines.append)
    stored = b / fx.stored_path(data, commit)
    rec["store_in_the_reader"] = {
        "exit_with_the_refused_ref_present": rc_all, "stored": stored.is_file()
        and stored.read_bytes() == data,
        "nothing_stored_for_the_refused_ref": sorted(p.name for p in stored.parent.iterdir())
        == sorted({stored.name} | {Path(p).name for p in fx.stored_files(source)
                                   if p.startswith(f"{ci.CI_DIR}/{fx.STORE}/{commit}/")
                                   and (b / p).is_file()}),
        "check_before_the_commit": fx.check(b, out=lines.append)}
    _commit(b, "store the carried rows")
    rec["store_in_the_reader"]["check_after_the_commit"] = fx.check(b, out=lines.append)
    problems, _ = ft.gate_problems(b)
    rec["gate_of_the_reader_stays_shut"] = bool(problems)
    rec["all_as_expected"] = (
        rec["carry_out"] == {"exit": OK, "head_of_the_clone_unchanged": True, "tree_of_the_clone_clean": True}
        and rec["remote_holds"]["branches"] == 0 and rec["remote_holds"]["refs"] == 2
        and rec["carry_in"]["the_bundle"] == {"problems": [], "verdict": rec["carry_in"]["the_bundle"]["verdict"],
                                              "bytes_equal": True}
        and rec["carry_in"]["control_a_ref_whose_blob_is_not_its_name"]["refused"]
        and rc_all == REFUSED and rec["store_in_the_reader"]["stored"]
        and rec["store_in_the_reader"]["nothing_stored_for_the_refused_ref"]
        and rec["store_in_the_reader"]["check_before_the_commit"] == OK
        and rec["store_in_the_reader"]["check_after_the_commit"] == OK
        and rec["gate_of_the_reader_stays_shut"])
    return rec


def rehearsal(wave: str | None = None, source: Path = ROOT) -> dict:
    wave = wave or open_wave()
    head = HANDOVER[wave]["pushed_head"]
    pr = proposed(wave, source)
    tmp = Path(tempfile.mkdtemp(prefix="rehearsal-", dir=_scratch_base(source)))
    try:
        arch = rehearse_archive(wave, source, tmp)
        files = [p for p in fx.stored_files(source)
                 if p.startswith(f"{ci.CI_DIR}/{fx.STORE}/{head}/") and fx.BUNDLE_PATH.match(p)]
        carries = [rehearse_carry(p, source, tmp, i) for i, p in enumerate(files)]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    held = {Path(p).stem for p in files}
    lost = [{**x, "held_now": x["sha256_16"] in held} for x in LOST if x["commit"] == head]
    return {
        "schema": SCHEMA, "decision": "D203", "depends_on_head": False, "wave": wave,
        "what": "the hand-over of the slot and of the final-head rows of the wave, walked in "
                "scratch clones at its pushed head (shared objects, results/ci/ checked out, "
                "fixed names and dates) by results/ci/slot_handover.py. Nothing in the tree "
                "was archived, no test was run, no ref was pushed to a host",
        "pushed_head": head, "receipts_were_run_on": pr["receipts_were_run_on"],
        "pushed_head_differs_from_it_under_results_ci_only":
            pr["pushed_head_differs_from_it_under_results_ci_only"],
        "proposal_problems": pr["problems"],
        "archive": arch,
        "carried_bundles": carries,
        "named_and_held_by_no_file": lost,
        "what_is_typed": "the pushed head, and the names under `named_and_held_by_no_file` "
                         "with who named them; every other value is recomputed",
        "all_as_expected": not pr["problems"] and arch["all_as_expected"] and bool(carries)
        and all(c["all_as_expected"] for c in carries)}


def _yn(v) -> str:
    return "yes" if v else "no"


def render(r: dict) -> str:
    a, w, n = r["archive"], r["wave"], st.num(r["wave"])
    L = [f"# results/ci/slot_handover/: the hand-over of wave {n}, rehearsed (generated)", "",
         ("Generated by `results/ci/slot_handover.py rehearse --write`; `--check` runs it again. "
          "No figure below is typed except the commits and names the last section says are. "
          "Nothing here was done in the tree: the archive of the wave and the entries of its "
          "tables are the integration's, in the order `make slot-handover-plan` prints."), "",
         (f"- Pushed head of wave {n}: `{r['pushed_head']}`. Its slot receipts were run on "
         f"`{r['receipts_were_run_on']}`; the head differs from that commit under `results/ci/` "
         f"only: {_yn(r['pushed_head_differs_from_it_under_results_ci_only'])}."),
         f"- Everything below came out as expected: **{_yn(r['all_as_expected'])}**.", "",
         "## The archive, in a clone at the pushed head", "",
         "| step | expected exit | exit | as expected | said |", "|---|---|---|---|---|"]
    for s in a["steps"]:
        L.append(f"| {s['step']} | {s['expected_exit']} | {s['exit']} | {_yn(s['as_expected'])} | "
                 f"{(s['said'] or '').replace('|', '/')} |")
    L += ["", ("What `slot_transition.wave_facts` says of the commit that added the archive, with "
          "the table entry this script prints:"), "",
          ("| order | every file is the pushed head's blob | slot unchanged in the parent | "
          "later records in that tree | holds |"), "|---|---|---|---|---|"]
    for name, f in (("archive first, slot untouched", a["in_order"]),
                    ("slot overwritten first, archive reconstructed",
                     a["reconstructed_after_the_slot_was_overwritten"]),
                    ("record of the next wave first, archive placed by hand",
                     a["placed_after_the_record_of_the_next_wave"])):
        late = f["records_of_later_waves_in_the_tree_of_the_archive_commit"]
        L.append(f"| {name} | {_yn(f['every_file_is_the_blob_of_the_slot_commit'])} | "
                 f"{_yn(f['copied_in_place_from_an_unchanged_slot'])} | "
                 f"{', '.join(f'`{x}`' for x in late) or 'none'} | {_yn(f['holds'])} |")
    moved = a["receipts_left_in_the_slot_are_refused_as_the_next_wave_s"]
    L += ["", (f"- The commit that adds the archive changes `results/ci/` only: "
          f"{_yn(a['in_order']['archive_commit_changes_results_ci_only'])}. So the receipts the "
          f"wave left in the slot are still about the contents of that commit; each of the "
          f"{len(moved)} is refused as a receipt of the next wave (`moved_receipt_problems`): "
          f"{_yn(all(moved.values()))}. The gate of D190 refuses that tree: "
          f"{_yn(a['gate_of_the_scratch_tree_refuses'])}."),
          ]
    if a.get("hosted_row_copy_fixture"):
        L += [("- The stored hosted run of the pushed head is copied beside the archive when "
              f"`results/ci/final_head/{w}/` exists. The real stored run is step 1 of the plan and "
              "is the integration's. The rehearsal exercises the byte-copy path with the fixture "
              "the next section names, never with evidence."), "",
              "## The hosted-row copy path, with a fixture", "",
              ("The real hosted observation and receipts are stored by `make ci-final-head` and "
               "are evidence. The rehearsal may not invent them, so the scratch clone commits three "
               "small files marked as a byte-copy fixture under `results/ci/final_head/<wave>/` "
               "before archiving. `slot_transition.archive` is then asked whether each fixture byte "
               "reappears beside the archived slot."), "",
              "| fixture file | SHA-256 | copied byte for byte |", "|---|---|---|"]
        for rel, x in sorted(a["hosted_row_copy_fixture"]["files"].items()):
            L.append(f"| `{rel}` | `{x['sha256']}` | {_yn(x['copied_byte_for_byte'])} |")
    else:
        L += [("- The stored hosted run of the pushed head is copied beside the archive when "
              f"`results/ci/final_head/{w}/` exists. At the pushed head it does not, so the "
              "rehearsal copied none; storing it is step 1 of the plan.")]
    L += ["",
          "## Bundles carried out of a clone without a commit", "",
          ("Each bundle stored for the pushed head is put under a ref of a scratch clone, the "
           "ref is pushed to a bare repository, the clone is removed, and a clone that never "
           "held the bundle fetches the ref, reads it by the rules of `verify`, stores it and "
           "commits. A second ref whose blob is not the bytes it is named by goes the same way."), "",
          ("| bundle | head and tree of the maker unchanged | branches in the bare repository | "
          "read as | bytes equal | wrong ref refused | stored, checked after the commit | "
          "reader's gate stays shut |"), "|---|---|---|---|---|---|---|---|"]
    for c in r["carried_bundles"]:
        L.append(f"| `{Path(c['bundle']).name}` of `{c['commit'][:12]}` | "
                 f"{_yn(c['carry_out']['head_of_the_clone_unchanged'] and c['carry_out']['tree_of_the_clone_clean'])} | "
                 f"{c['remote_holds']['branches']} | {c['carry_in']['the_bundle']['verdict']} | "
                 f"{_yn(c['carry_in']['the_bundle']['bytes_equal'])} | "
                 f"{_yn(c['carry_in']['control_a_ref_whose_blob_is_not_its_name']['refused'])} | "
                 f"{_yn(c['store_in_the_reader']['stored'] and c['store_in_the_reader']['check_after_the_commit'] == 0)} | "
                 f"{_yn(c['gate_of_the_reader_stays_shut'])} |")
    carry_note = ("This rehearsal pushed no ref to a host; the bare repository above is local. "
                  "A hosted remote is not part of the negative control.") \
        if a.get("hosted_row_copy_fixture") else \
        "Not shown: that a host accepts a ref under `refs/malha/`. None was pushed to one."
    L += ["", carry_note, "", "## Named, and held by no file (typed)", ""]
    for x in r["named_and_held_by_no_file"]:
        L.append(f"- `{x['commit']}.{x['sha256_16']}.json`: {x['of']}; named by {x['named_by']}. "
                 + ("A file of that name is now stored." if x["held_now"] else
                    "Not stored. The directory that held the clone was removed from the machine "
                    "before a commit could carry the file. The name is the commit and the first "
                    "16 hex of the SHA-256 of the file, so a copy found later stores under this "
                    "name by `make final-head-export-store` and is checked like any other."))
    if not r["named_and_held_by_no_file"]:
        L.append("- none")
    L += ["", (f"What is stored for `{r['pushed_head'][:12]}` is under "
          f"`results/ci/final_head_local/{r['pushed_head']}/`; `make slot-handover-plan` says "
          "from which sources its rows are."), ""]
    return "\n".join(L)


def outputs(wave: str | None = None, source: Path = ROOT) -> tuple[dict, dict[Path, str]]:
    r = rehearsal(wave, source)
    record, note = record_paths(r["wave"])
    return r, {record: json.dumps(r, indent=1, ensure_ascii=False) + "\n", note: render(r)}


def rehearse_cmd(mode: str, wave: str | None = None, out=print) -> int:
    tag = "slot handover rehearsal"
    r, texts = outputs(wave)
    out(f"{tag}: {r['wave']} at {r['pushed_head'][:12]}: archive "
        f"{'as expected' if r['archive']['all_as_expected'] else 'NOT as expected'}; "
        f"{len(r['carried_bundles'])} bundle(s) carried, "
        f"{sum(c['all_as_expected'] for c in r['carried_bundles'])} as expected; "
        f"{sum(not x['held_now'] for x in r['named_and_held_by_no_file'])} named bundle(s) held "
        "by no file")
    if mode == "--write":
        OUT_DIR.mkdir(exist_ok=True)
        for p, text in texts.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
            out(f"wrote {p.relative_to(ROOT).as_posix()}")
    else:
        stale = [p.relative_to(ROOT).as_posix() for p, text in texts.items()
                 if not p.is_file() or p.read_text() != text]
        for p in stale:
            out(f"{tag}: STALE ({p} is not what a rerun gives)")
        if stale:
            return RED
    return OK if r["all_as_expected"] else RED


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "plan"
    if cmd == "plan":
        return plan_cmd(fx._opt(args, "--wave"))
    if cmd == "carry-out" and len(args) > 1 and Path(args[1]).is_file():
        return carry_out(Path(args[1]))
    if cmd == "carry-in":
        return carry_in(store="--store" in args, fetch="--fetch" in args)
    if cmd == "rehearse" and len(args) > 1 and args[1] in ("--write", "--check"):
        wave = fx._opt(args, "--wave") or open_wave()
        if wave not in HANDOVER:
            print(f"slot handover rehearsal: no pushed head is typed for {wave}; the "
                  "committed record is of an archived wave and is not rerun")
            return OK
        return rehearse_cmd(args[1], wave)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
