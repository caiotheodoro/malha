"""Seed 521: what each choice of the owner does to the tree, to the checks and
to the committed rows, walked in a scratch clone (post hoc, exploratory; the
lane `seed521-owner-decision-implementation-readiness`).

D162 wrote the owner's package, D174 a guarded `execute`, D198 the priced blast
radius of the engine rule alone. Three things were left unread, and this script
reads them without adopting anything:

  W  walk      one scratch clone of HEAD. Each option of the package is
               decided there with a scratch owner file and a well-formed
               scratch entry, executed, taken back, and (where a file changes)
               committed and reverted. After every step the same battery of
               read-only checks and single test files is run, the files that
               differ from the base commit are listed, and the work tree is
               compared with the earlier states by its git tree object
  P  pins      for every file an option changes: the tracked files that carry
               its sha256 now, and so refuse or go stale when it changes
  E  engine    the two frozen worlds D198 priced (J100 break on an aggregate
               row) are read by the engine the generator drafts would put under
               src/, in the clone. What that engine adds is compared with the
               payload D198 priced
  O  options   per option: the files, the checks whose exit moves, the pins,
               and the fields of the committed artifacts that say what moves
               among committed rows and registered readings; each figure is a
               pointer (file, path, value) that `check` reads again

Every owner file and entry is written in the clone, signed
`scratch rehearsal; not the owner`, and deleted with it. This tree is not
written, `src/` is imported and never edited here, no committed row is
rescored and no agent is run. The rule is in
`results/v3x_seed521/owner_readiness/PROTOCOL.json`, committed before the build.

  uv run python scripts/v3x_seed521_owner_readiness.py protocol
  uv run python scripts/v3x_seed521_owner_readiness.py build [--check]
  uv run python scripts/v3x_seed521_owner_readiness.py check     # read-only, seconds
  uv run python scripts/v3x_seed521_owner_readiness.py render    # the note, from the report

See docs/V3X_SEED521_OWNER_READINESS.md (generated).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

OUT_DIR = ROOT / "results" / "v3x_seed521" / "owner_readiness"
PROTOCOL = OUT_DIR / "PROTOCOL.json"
REPORT = OUT_DIR / "REPORT.json"
NOTE = ROOT / "docs" / "V3X_SEED521_OWNER_READINESS.md"
SCHEMA = "malha-seed521-owner-readiness-1"
OWN = tuple(p.relative_to(ROOT).as_posix() for p in (REPORT, PROTOCOL, NOTE))
LANE = "seed521-owner-decision-implementation-readiness"
SELF = "scripts/v3x_seed521_owner_readiness.py"
SCRATCH_BY = "scratch rehearsal; not the owner"


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


rh = _load("v3x_seed521_owner_rehearsal")
pk = rh.pk
br = _load("v3x_seed521_blast_radius")
rem = br.rem

OPTIONS = list(pk.OPTIONS)
DECISIONS = rh.DECISIONS
OWNER_FILE = rh.OWNER_FILE
SCRIPT, PATCH = rh.SCRIPT, rh.PATCH
SRC_PATCH, GATE_PATCH = rh.SRC_PATCH, rh.GATE_PATCH
CORRECTED_PROTOCOL = rh.CORRECTED_PROTOCOL
BLAST = "results/v3x_seed521/blast_radius/REPORT.json"
ADOPTION = "results/v3x_seed521/ADOPTION.json"
PACKAGE = rh.PACKAGE
REHEARSAL = "results/v3x_seed521/OWNER_REHEARSAL.json"
SPARSE = rh.SPARSE + ["/tests/", "/docs/", "/results/v22/", "/results/repro/",
                      "/results/revenue_field_deepening/", "/results/v3_overlay/", "/Makefile",
                      "/README.md"]

PY = "tests"  # marks a battery entry that is one test file
BATTERY = {
    "seed521-owner-check": ["scripts/v3x_seed521_owner_package.py", "check"],
    "seed521-rehearsal-check": ["scripts/v3x_seed521_owner_rehearsal.py", "check"],
    "seed521-blast-radius-check": ["scripts/v3x_seed521_blast_radius.py", "check"],
    "seed521-remediation-check": ["scripts/v3x_seed521_remediation.py", "check"],
    "frozen_base gate": ["scripts/frozen_base.py", "gate"],
    "append_only gate": ["scripts/append_only_gate.py", "gate"],
    "decision_metadata gate": ["scripts/decision_metadata.py", "gate"],
    "revenue-field-no-adoption": ["scripts/revenue_field_decision_deepening.py", "execute"],
    "tests/test_v3x_seed521_owner_package.py": [PY],
    "tests/test_v3x_seed521_owner_rehearsal.py": [PY],
    "tests/test_v3x_adoption_lineage.py": [PY],
    "tests/test_v3x_seed521_blast_radius.py": [PY],
    "tests/test_v3x_seed521_adoption.py": [PY],
}
HASHED = [SELF, rh.SELF, pk.SELF, "scripts/v3x_seed521_blast_radius.py",
          "scripts/v3x_seed521_remediation.py", "scripts/frozen_base.py",
          "scripts/append_only_gate.py", "scripts/decision_metadata.py",
          "scripts/revenue_field_decision_deepening.py", SCRIPT, PATCH, SRC_PATCH, GATE_PATCH,
          PACKAGE, REHEARSAL, BLAST, ADOPTION] + sorted(k for k in BATTERY if k.startswith(PY))

# state, option, what is done to reach it (from the state before it in the list, or
# from a reset where the text begins with "reset")
STATES = [
    ("S0_no_decision", None, "reset: the clone at the base commit"),
    ("K1_decided", "K_keep", "reset; a scratch owner file and its entry, one commit"),
    ("K2_executed", "K_keep", "`execute --option K_keep`"),
    ("K3_taken_back", "K_keep", ("the owner file removed and a later scratch entry that "
                                "withdraws the decision, one commit")),
    ("W1_decided", "W_withdraw", "reset; a scratch owner file and its entry, one commit"),
    ("W2_executed", "W_withdraw", "`execute --option W_withdraw`"),
    ("W3_taken_back", "W_withdraw", ("the owner file removed and a later scratch entry, "
                                    "one commit")),
    ("P1_decided", "P_patch", "reset; a scratch owner file and its entry, one commit"),
    ("P2_applied", "P_patch", "`execute --option P_patch`"),
    ("P3_rolled_back", "P_patch", "`execute --option P_patch --rollback`"),
    ("P4_committed", "P_patch", ("`execute` again; the patched script and the protocol "
                                "committed together; no build of record (D174 part J ran one)")),
    ("P5_reverted", "P_patch", "`git revert` of that commit"),
    ("G1_decided", "G_adopt_gen3", "reset; a scratch owner file and its entry, one commit"),
    ("G2_applied", "G_adopt_gen3", "`execute --option G_adopt_gen3`"),
    ("G3_rolled_back", "G_adopt_gen3", "`execute --option G_adopt_gen3 --rollback`"),
    ("G4_committed", "G_adopt_gen3", "`execute` again; every file under src/ committed"),
    ("G5_reverted", "G_adopt_gen3", "`git revert` of that commit"),
    ("X1_K_superseded_by_P", "P_patch", ("reset; K_keep decided and committed, then the owner "
                                        "file replaced by one naming P_patch and a later "
                                        "scratch entry, one commit")),
]
# rollback state -> the state its work tree must equal
RESTORES = {"K2_executed": "K1_decided", "W2_executed": "W1_decided",
            "P3_rolled_back": "P1_decided", "P5_reverted": "P1_decided",
            "G3_rolled_back": "G1_decided", "G5_reverted": "G1_decided"}
DECIDED = {"K_keep": "K1_decided", "W_withdraw": "W1_decided", "P_patch": "P1_decided",
           "G_adopt_gen3": "G1_decided"}
FORWARD = {"K_keep": ["K2_executed"], "W_withdraw": ["W2_executed"],
           "P_patch": ["P2_applied", "P4_committed"],
           "G_adopt_gen3": ["G2_applied", "G4_committed"]}

READINGS = {
    "R1_control_every_check_passes_before_a_decision": (
        "in the clone at the base commit every entry of the battery exits 0"),
    "R2_a_valid_decision_alone_moves_no_check": (
        "for each option the battery of its decided state equals the battery of "
        "S0_no_decision"),
    "R3_keep_and_withdraw_change_two_files": (
        "K2_executed and W2_executed differ from the base commit in the owner file and "
        "docs/DECISIONS.md and nothing else"),
    "R4_every_rollback_restores_the_work_tree": (
        "the git tree object of the work tree in each rollback state equals that of the "
        "decided state it returns to (RESTORES)"),
    "R5_every_rollback_restores_the_battery": (
        "the battery of each rollback state equals that of the decided state it returns to"),
    "R6_a_decision_taken_back_reads_as_no_decision": (
        "K3_taken_back and W3_taken_back report awaiting_owner_decision and their battery "
        "equals that of S0_no_decision"),
    "R7_a_superseding_decision_can_be_executed": (
        "in X1_K_superseded_by_P the preflight of P_patch says go"),
    "R8_the_drafted_engine_adds_the_priced_payload_and_nothing_else": (
        "on each world D198 priced, built by the frozen generator with the signature D198 "
        "records, every engine-reading scripted arm under the engine of the generator "
        "drafts gains exactly the payload D198 priced and loses nothing"),
    "R9_no_battery_entry_writes_the_work_tree": (
        "in every state, the work tree after each battery entry is the work tree before it "
        "(HEAD, `git status` and the bytes of every changed or new file)"),
}
AMENDMENTS = [
    ("A1, after the first build stopped and before any report was written. The first build "
     "(protocol as first committed, the commit before this amendment) read eight states and "
     "stopped at P2_applied: `execute --option P_patch` refused because "
     "scripts/v3x_adoption.py already differed from HEAD in the clone. A probe outside the "
     "script, in a clone with P_patch decided, ran the battery entry by entry and read "
     "`git status` after each: tests/test_v3x_seed521_owner_package.py left the file "
     "modified (its test of `run` calls `run_in_tree` in the tree it is run in, and with a "
     "valid owner file `run` applies the draft); the same probe saw "
     "seed521-remediation-check and four of the five test files exit 1 with P_patch "
     "decided. Changed by this amendment: the battery now compares the work tree before "
     "and after every entry, records what an entry leaves changed and puts the tree back "
     "before the next entry, so that every state is still the state STATES names; R9 is "
     "added. Known when amended: R9 is false and R2 is false for P_patch. No state, "
     "battery entry, reading R1..R8 or rule was changed, and no test or check was edited"),
    ("A2, after the wave-14 closing order and before any wave-15 report. The strong rebuild "
     "drifted at the wave-14 head because a scratch clone inherits the refs of the checkout "
     "it is made from: when that checkout holds a ref named like the wave-14 integrated head, "
     "the first scratch commit makes it a proper ancestor of HEAD, and the frozen-base gate "
     "in the control state reads the committed record, which then ended at wave 13, as stale. "
     "That ref is a property of the checkout's namespace, not of the tree being rehearsed. "
     "Changed by this amendment: immediately after the scratch checkout and before its first "
     "scratch commit, every local or remote ref in the scratch clone whose short name matches "
     "the committed integrated-head pattern is deleted; the control is inside the scratch "
     "clone only, and scripts/frozen_base.py and the real repository's refs are not changed. "
     "Known when amended: in a focused probe with the wave-14 ref present the frozen-base "
     "gate failed for exactly that staleness line, and with integrated-head refs removed it "
     "passed; no state, battery entry, reading R1..R9 or rule is changed, no test, check or "
     "gate is edited to make a reading hold, and no owner option is chosen"),
]


def integrated_ref_rx(pattern: str) -> re.Pattern:
    """The refs `scripts/frozen_base.py` reads as integrated heads, for one pattern."""
    pat = re.escape(pattern).replace(re.escape("{wave}"), r"(\d+)")
    return re.compile(rf"refs/(?:heads|remotes/[^/]+)/({pat})")


def scrub_integrated_refs(cwd: Path, pattern: str) -> list[str]:
    """Delete integrated-head refs in a scratch clone, never in this repository.

    The refs a clone inherits are transport noise for this rehearsal: whether the source
    checkout itself is a lane branch, a detached verification clone, or an integrated-head
    branch must not change what the owner options do to the files. Deleting every ref that
    matches the committed pattern makes that namespace input deterministic. The real
    frozen-base gate is not bypassed here; it still runs in the battery, with zero such
    refs in the scratch clone, and the gate in the real repository is untouched.
    """
    rx = integrated_ref_rx(pattern)
    def git(*args: str) -> str:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                           check=False)
        if r.returncode:
            raise SystemExit(f"scratch ref control failed: git {' '.join(args)}\n"
                             f"{(r.stderr or r.stdout)[-1000:]}")
        return r.stdout
    names = sorted(x for x in git("for-each-ref", "--format=%(refname)",
                                  "refs/heads", "refs/remotes").splitlines() if rx.fullmatch(x))
    for name in names:
        git("update-ref", "-d", name)
    left = sorted(x for x in git("for-each-ref", "--format=%(refname)",
                                 "refs/heads", "refs/remotes").splitlines() if rx.fullmatch(x))
    if left:
        raise SystemExit(f"scratch ref control left integrated-head refs: {left}")
    return names


def _sha(rel: str, root: Path = ROOT) -> str:
    return hashlib.sha256((root / rel).read_bytes()).hexdigest()


def _json(rel: str):
    return json.loads((ROOT / rel).read_text())


def _get(doc, path: str):
    for k in path.split("/"):
        doc = doc[int(k)] if isinstance(doc, list) else doc[k]
    return doc


def _git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True,
                          check=False).stdout


# --------------------------------------------------------------------------
# W. the walk
# --------------------------------------------------------------------------
class Clone(rh.Clone):
    def __init__(self, td: Path):
        """The rehearsal clone, with its integrated-head refs made deterministic.

        This is the initializer of the owner rehearsal with one added control. A plain
        clone inherits every local branch of the checkout it is made from as a remote ref;
        on an integrated-head checkout that makes the frozen-base gate read the transport
        namespace rather than the tree (D211). The control deletes those refs here, in the
        scratch clone only, before the first scratch commit.
        """
        dirty = [x for x in _git("status", "--porcelain", "--", "scripts", "src", "migration",
                                 "results/v3x_seed521", DECISIONS).splitlines()
                 if x[3:] not in (rh.SELF, rh.OUT.relative_to(ROOT).as_posix())]
        if dirty:
            raise SystemExit("refusing: the rehearsal clones HEAD and these paths differ from "
                             "it:\n" + "\n".join(dirty))
        self.dir = td / "clone"
        for cmd in (["git", "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(self.dir)],
                    ["git", "-C", str(self.dir), "sparse-checkout", "set", "--no-cone"] + SPARSE,
                    ["git", "-C", str(self.dir), "checkout", "-q", "--detach", "HEAD"]):
            rc, out = rh._run(cmd, td)
            if rc:
                raise SystemExit(f"{' '.join(cmd[:4])} failed:\n{out[-2000:]}")
        rec = json.loads((self.dir / "results/provenance/frozen_bases.json").read_text())
        scrub_integrated_refs(self.dir, rec["integrated_ref_pattern"])
        (self.dir / rh.SELF).write_text((ROOT / rh.SELF).read_text())
        self.git("add", rh.SELF)
        self.commit("scratch: the rehearsal script as the work tree has it", allow_empty=True)
        self.base = self.git("rev-parse", "HEAD")[1].strip()
        self.idx = td / "index"
        self.today = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")

    def tree(self) -> str:
        """The git tree object of the work tree as it is: tracked and untracked."""
        self.idx.unlink(missing_ok=True)
        env = {**os.environ, "GIT_INDEX_FILE": str(self.idx)}
        subprocess.run(["git", "add", "-A", "--sparse"], cwd=self.dir, env=env, check=True,
                       capture_output=True)
        return subprocess.run(["git", "write-tree"], cwd=self.dir, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def differs(self) -> list[str]:
        st = self.git("diff", "--name-status", self.base)[1].splitlines()
        new = self.git("ls-files", "--others", "--exclude-standard")[1].splitlines()
        return sorted(x.replace("\t", " ") for x in st) + sorted(f"? {x}" for x in new)

    def _entry(self, title: str, lines: list[str]) -> str:
        text = (self.dir / DECISIONS).read_text()
        num = max(int(h) for h in re.findall(r"^## D(\d+)\b", text, re.MULTILINE)) + 1
        (self.dir / DECISIONS).write_text(
            text.rstrip("\n") + f"\n\n## D{num} — SCRATCH REHEARSAL, not a decision: {title}; "
            f"written in a scratch clone by {SELF} ({self.today})\n\n"
            + "\n\n".join(lines) + "\n\nReversal clause: scratch; the clone is deleted.\n")
        return f"D{num}"

    def decide(self, option: str) -> None:       # a well-formed entry, unlike rh's
        text = (self.dir / DECISIONS).read_text()
        num = max(int(h) for h in re.findall(r"^## D(\d+)\b", text, re.MULTILINE)) + 1
        t = pk.decision_template(option, self.sha(PACKAGE))
        t.update(decided_by=SCRATCH_BY, date=self.today, decisions_entry=f"D{num}")
        if option == "G_adopt_gen3":
            t["preconditions_attested"] = {k: "scratch: attested for the rehearsal only"
                                           for k in t["preconditions_attested"]}
        (self.dir / OWNER_FILE).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / OWNER_FILE).write_text(json.dumps(t, indent=1) + "\n")
        shas = {p: self.sha(p) for p in (PATCH, SRC_PATCH, GATE_PATCH)}
        got = self._entry(f"the owner file names {option}", rh.entry_lines(
            option, self.sha(PACKAGE), self.sha(OWNER_FILE), shas))
        assert got == f"D{num}"
        self.git("add", DECISIONS, OWNER_FILE)
        if self.commit(f"scratch: an owner file naming {option} and its entry"):
            raise SystemExit(f"scratch commit failed for {option}")

    def take_back(self) -> None:
        self.git("rm", "-q", OWNER_FILE)
        self._entry("the decision is withdrawn", ["The owner file is removed."])
        self.git("add", DECISIONS)
        if self.commit("scratch: the decision taken back by a later entry"):
            raise SystemExit("scratch commit failed (take back)")

    def run(self, *args: str) -> tuple[int, str]:
        return rh._run([sys.executable, *args], self.dir)

    def must(self, option: str, rollback: bool = False) -> None:
        rc, out = self.tool("execute", option, rollback)
        if rc:
            raise SystemExit(f"execute {option} rollback={rollback} exited {rc}:\n{out[-1500:]}")

    def restore(self, tree: str) -> None:
        """Put the work tree back to a tree object `tree()` returned."""
        env = {**os.environ, "GIT_INDEX_FILE": str(self.idx)}
        self.idx.unlink(missing_ok=True)
        for cmd in (["git", "read-tree", tree], ["git", "checkout-index", "-a", "-f"],
                    ["git", "clean", "-fdq"]):
            subprocess.run(cmd, cwd=self.dir, env=env, check=True, capture_output=True)

    def battery(self, tree: str) -> dict:
        """Every entry, each from the same work tree: an entry that leaves the tree
        changed is recorded and the tree is put back before the next one."""
        out = {}
        head, before, snap = self.git("rev-parse", "HEAD")[1], self.status(), self.snapshot()
        for name, cmd in BATTERY.items():
            if cmd == [PY]:
                rc, text = self.run("-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no",
                                    "-rfE", name)
                bad = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", text, re.MULTILINE)))
                out[name] = {"exit": rc, "failed": bad}
            else:
                rc, text = self.run(*cmd)
                out[name] = {"exit": rc}
                if rc:
                    out[name]["says"] = [_plain(x) for x in text.strip().splitlines()[-6:]]
            if self.snapshot() != snap:
                if self.git("rev-parse", "HEAD")[1] != head:
                    raise SystemExit(f"{name} moved HEAD of the clone")
                out[name]["leaves_the_work_tree_changed"] = sorted(
                    set(self.status()) - set(before)) or ["the bytes of a file that differed"]
                self.restore(tree)
                if self.snapshot() != snap:
                    raise SystemExit(f"the work tree could not be put back after {name}")
        return out

    def read(self, name: str, option: str | None, how: str) -> dict:
        st = json.loads(self.run(pk.SELF, "status")[1] or "{}")
        pre = {}
        if option:
            for rb in (False, True):
                rc, text = self.run(rh.SELF, "preflight", "--option", option,
                                    *(["--rollback"] if rb else []))
                pre["rollback" if rb else "forward"] = {
                    "verdict": json.loads(text)["verdict"] if text.startswith("{") else None,
                    "exit": rc}
        tree = self.tree()
        return {"state": name, "option": option, "reached_by": how,
                "d162_state": (st.get("state") if isinstance(st, dict) else None)
                or _first_state(st),
                "preflight": pre, "differs_from_the_base_commit": self.differs(),
                "_tree": tree, "battery": self.battery(tree)}


def _first_state(st) -> str | None:
    """`status` of the D162 script prints a document; the state is one of its fields."""
    if isinstance(st, dict):
        for v in st.values():
            if isinstance(v, dict) and "state" in v:
                return v["state"]
    return None


def _plain(line: str) -> str:
    """A line of a check's output without what differs from run to run."""
    line = re.sub(r"\b[0-9a-f]{12,64}\b…?", "<hex>", line)
    line = re.sub(r"/[^ ]*?/clone/", "", line)
    line = re.sub(r"\bD\d{3}\b(?= does| is| names|:)", "D<n>", line)
    return re.sub(r"\d{4}-\d{2}-\d{2}", "<date>", line)[:300]


def walk_part(c: Clone) -> tuple[dict, dict]:
    rows = {}
    engine = None
    for name, option, how in STATES:
        if how.startswith("reset"):
            c.reset()
        if name in DECIDED.values():
            c.decide(option)
        elif name in ("K2_executed", "W2_executed", "P2_applied", "G2_applied"):
            c.must(option)
        elif name in ("K3_taken_back", "W3_taken_back"):
            c.take_back()
        elif name in ("P3_rolled_back", "G3_rolled_back"):
            c.must(option, rollback=True)
        elif name == "P4_committed":
            c.must(option)
            c.git("add", SCRIPT, CORRECTED_PROTOCOL)
            c.commit("scratch: the patched script and its protocol")
        elif name == "G4_committed":
            c.must(option)
            c.git("add", "-A", "src")
            c.commit("scratch: the generator drafts under src/")
        elif name in ("P5_reverted", "G5_reverted"):
            if c.git("revert", "--no-edit", "HEAD")[0]:
                raise SystemExit(f"{name}: git revert failed")
        elif name == "X1_K_superseded_by_P":
            c.decide("K_keep")
            c.decide("P_patch")
        rows[name] = c.read(name, option, how)
        if name == "G2_applied":
            engine = engine_part(c.dir / "src")
        print(f"  {name}: {rows[name]['d162_state']}", file=sys.stderr, flush=True)
    c.reset()
    trees = {n: r.pop("_tree") for n, r in rows.items()}
    base = rows["S0_no_decision"]["battery"]
    for n, r in rows.items():
        r["work_tree_equals_that_of"] = sorted(m for m in trees if m != n
                                               and trees[m] == trees[n])
        r["battery_entries_that_differ_from_S0"] = sorted(
            k for k in BATTERY if r["battery"][k] != base[k])
        r["battery_entries_that_write_the_work_tree"] = {
            k: b["leaves_the_work_tree_changed"] for k, b in r["battery"].items()
            if "leaves_the_work_tree_changed" in b}
    return {"where": ("one scratch clone of this repository at HEAD under the system's "
                      "temporary directory, sparse, reset between options and deleted "
                      "afterwards; every local or remote ref of the clone whose short name "
                      "matches the committed integrated-head pattern is deleted before the "
                      "first scratch commit, so the branch namespace of the checkout the "
                      "clone came from is not an input; the owner files and entries are "
                      "scratch, dated the UTC day "
                      f"of the build and signed `{SCRATCH_BY}`; this tree is not written"),
            "battery": {k: ("pytest, this one file" if v == [PY] else " ".join(v))
                        for k, v in BATTERY.items()},
            "restores": RESTORES, "states": rows}, engine


# --------------------------------------------------------------------------
# E. the drafted engine on the worlds D198 priced
# --------------------------------------------------------------------------
PROBE = r"""
import json, sys
from pathlib import Path
from malha.eval.arms import run_arm
from malha.env.env import AuditoriaEnvV2
import malha
d, arms, pps = Path(sys.argv[1]), sys.argv[2].split(","), sys.argv[3].split(",")
dump = lambda fs: [json.loads(json.dumps(f.model_dump(), default=str)) for f in fs]
out = {"src": str(Path(malha.__file__).resolve().parents[1]), "arms": {}, "envs": {}}
for a in arms:
    out["arms"][a] = dump(run_arm(a, d).findings)
for pp in pps:
    env = AuditoriaEnvV2(d, arm="probe", prepass=pp)
    obs = env.reset()
    out["envs"][pp] = {"instruction": obs["instruction"], "result": dump(env.result().findings)}
print(json.dumps(out, sort_keys=True))
"""


def _probe(src: Path, world: Path, pps: list[str]) -> dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(src)}
    r = subprocess.run([sys.executable, "-c", PROBE, str(world), ",".join(rem.ENGINE_ARMS),
                        ",".join(pps)], env=env, capture_output=True, text=True, check=False)
    if r.returncode:
        raise SystemExit(f"probe under {src} failed:\n{r.stderr[-2000:]}")
    doc = json.loads(r.stdout)
    if Path(doc["src"]).resolve() != src.resolve():
        raise SystemExit(f"the probe imported {doc['src']}, not {src}")
    return doc


def _rule(f: dict) -> str:
    return str(f.get("detail", "")).split(":")[0]


def engine_part(draft_src: Path) -> dict:
    """The frozen worlds D198 priced, read by the frozen engine and by the engine of
    the generator drafts (the clone's src/ with both patches applied)."""
    from malha.env.env import PREPASS_RULESETS
    from malha.forge.generator import emit
    if _git("status", "--porcelain", "--", "src").strip():
        raise SystemExit("src/ of this tree differs from HEAD; the frozen side would not be")
    blast = _json(BLAST)
    receita = {}
    for _i, r in br._rows(br.MERGED):
        if r.get("scan_noise") == "clean" and r.get("arm") == "malha_rules":
            receita.setdefault(str(r.get("seed")), r["receita_bruta"])
    c = lambda fs: Counter(json.dumps(f, sort_keys=True) for f in fs)
    worlds = {}
    for seed, spec in br.moved_worlds().items():
        s = str(seed)
        payload = blast["payload"][s]
        with tempfile.TemporaryDirectory(prefix="malha-seed521-readiness-") as td:
            d = Path(td) / "w"
            emit(rem.build(seed, spec["classes"], spec["profile"], "G0_frozen"), d,
                 scan_noise="clean")
            sig = json.loads((d / "world.json").read_text())["signature"]
            defects = json.loads(json.dumps(json.loads((d / "defects.json").read_text()),
                                            default=str))
            fz = _probe(ROOT / "src", d, list(PREPASS_RULESETS))
            dr = _probe(draft_src, d, list(PREPASS_RULESETS))
        arms = {}
        for a in rem.ENGINE_ARMS:
            add = [json.loads(x) for x in sorted((c(dr["arms"][a]) - c(fz["arms"][a])).elements())]
            gone = [json.loads(x) for x in sorted((c(fz["arms"][a]) - c(dr["arms"][a])).elements())]
            arms[a] = {"added": len(add), "removed": len(gone),
                       "the_payload_is_among_the_added": payload in add,
                       "added_beyond_the_payload": [x for x in add if x != payload],
                       "rules_added": sorted(_rule(x) for x in add)}
        envs = {}
        for pp in PREPASS_RULESETS:
            add = [json.loads(x) for x in
                   sorted((c(dr["envs"][pp]["result"]) - c(fz["envs"][pp]["result"])).elements())]
            envs[pp] = {"baseline_rules_added": sorted(_rule(x) for x in add),
                        "baseline_added_is_the_payload": add == [payload],
                        "instruction_is_byte_equal":
                            fz["envs"][pp]["instruction"] == dr["envs"][pp]["instruction"]}
        a0 = "malha_rules"
        worlds[s] = {
            "pool": spec["pool"], "j100_row": spec["cod_agl"],
            "signature_is_the_one_d198_records": sig == blast["moved_worlds"][s]["signature"],
            "arms": arms, "envs": envs,
            "malha_rules_tp_fp_fn_neutral_loss": {
                "frozen_engine": br._score(defects, fz["arms"][a0], receita[s]),
                "frozen_engine_plus_the_d198_payload":
                    br._score(defects, fz["arms"][a0] + [payload], receita[s]),
                "drafted_engine": br._score(defects, dr["arms"][a0], receita[s])},
            "revenue_used": "receita_bruta of the committed clean malha_rules row of the seed "
                            f"in {br.MERGED}",
        }
    exact = bool(worlds) and all(
        w["signature_is_the_one_d198_records"] and all(
            a["the_payload_is_among_the_added"] and not a["added_beyond_the_payload"]
            and not a["removed"] for a in w["arms"].values()) for w in worlds.values())
    return {
        "what": ("clean scans, the frozen generator, two engines in child interpreters: "
                 "src/ of this tree, and src/ of the clone with migration/gen3_draft/src.patch "
                 "and gate.patch applied by `execute`. D198's amended engine is the frozen "
                 "one plus `INV-J100-AGG` in memory"),
        "worlds": worlds,
        "the_drafted_engine_adds_exactly_the_d198_payload": exact,
        "rules_the_drafted_engine_adds_beyond_the_payload": sorted({
            _rule(x) for w in worlds.values() for a in w["arms"].values()
            for x in a["added_beyond_the_payload"]}),
    }


# --------------------------------------------------------------------------
# P. pins
# --------------------------------------------------------------------------
def changed_files() -> dict:
    """The tracked files each option's step edits, read from the patches."""
    gen = sorted(set(pk._patch_files(SRC_PATCH)) | set(pk._patch_files(GATE_PATCH)))
    return {"K_keep": [], "W_withdraw": [], "P_patch": [SCRIPT], "G_adopt_gen3": gen}


def pins_part() -> dict:
    own = OWN
    out = {}
    for opt, files in changed_files().items():
        rows = {}
        for f in files:
            if not (ROOT / f).exists():
                rows[f] = {"exists_now": False, "tracked_files_that_carry_its_sha256": []}
                continue
            hit = _git("grep", "-l", "-F", _sha(f), "--", ".", ":(exclude)results/ci",
                       ":(exclude)docs/DECISIONS.md").splitlines()
            rows[f] = {"exists_now": True, "tracked_files_that_carry_its_sha256":
                       sorted(x for x in hit if x not in own)}
        out[opt] = {"files": rows, "tracked_files_that_pin_a_changed_file": sorted(
            {x for r in rows.values() for x in r["tracked_files_that_carry_its_sha256"]})}
    return {"what": ("`git grep -l -F <sha256 of the file as committed>` over the tracked "
                     "tree; a file listed holds the hash of the file as it is now, so its "
                     "check refuses or its record is stale once the option changes the file. "
                     "docs/DECISIONS.md, which every option appends to, is not searched: "
                     "every dated entry changes it. results/ci/ is not searched either: a "
                     "closing order writes there after every lane check has run, and a "
                     "record that order can stale is the failure the wave-13 verifier "
                     "reported for another lane"),
            "by_option": out}


# --------------------------------------------------------------------------
# O. the options
# --------------------------------------------------------------------------
def _ptr(rel: str, path: str) -> dict:
    return {"file": rel, "path": path, "value": _get(_json(rel), path)}


POINTERS = {
    "all": [(BLAST, "verdict/negative_result_stands"), (BLAST, "verdict/row_transform"),
            (ADOPTION, "decision_by_rule/retroactive_use/verdict"),
            (ADOPTION, "decision_by_rule/src_adoption_now/verdict"),
            (ADOPTION, "decision_by_rule/design_of_record/verdict")],
    "P_patch": [(PACKAGE, "W_whole_designs/cell_by_cell/cells"),
                (PACKAGE, "lane_reading/correction_draft"),
                (REHEARSAL, "J_p_patch_journey/every_step_holds")],
    "G_adopt_gen3": [(ADOPTION, "preconditions"),
                     (ADOPTION, "decision_by_rule/src_adoption_now/preconditions_unmet"),
                     (ADOPTION, "retroactive_readings"),
                     (ADOPTION, "seeds/a_later_registration_must_avoid"),
                     (BLAST, "committed_rows/rows_on_a_moved_world"),
                     (BLAST, "committed_rows/rows_the_transform_touches"),
                     (BLAST, "committed_rows/touched_by_family"),
                     (BLAST, "verdict/registered_readings"),
                     (BLAST, "conditions/T4_the_agent_reads_the_same_instruction"),
                     (BLAST, ("world_changing_candidates/C5_per_class_streams_and_agg_rule/"
                             "agent_episodes_that_would_be_new_provider_runs")),
                     (BLAST, ("world_changing_candidates/C5_per_class_streams_and_agg_rule/"
                             "hypotheses_with_an_agent_cell_on_a_changed_world")),
                     (PACKAGE, "M_migration_rehearsal/not_rehearsed")],
}


def options_part(walk: dict, pins: dict, engine: dict) -> dict:
    st = walk["states"]
    out = {}
    for opt in OPTIONS:
        fwd = FORWARD[opt]
        results = lambda xs: sorted(x for x in xs if x[2:].startswith(("results/v2/",
                                                                         "results/v22/")))
        out[opt] = {
            "files_that_differ_once_decided": st[DECIDED[opt]]["differs_from_the_base_commit"],
            "files_that_differ_once_carried_out": {
                s: st[s]["differs_from_the_base_commit"] for s in fwd},
            "sealed_result_files_that_differ": {
                s: results(st[s]["differs_from_the_base_commit"]) for s in fwd},
            "battery_entries_that_move_once_decided":
                st[DECIDED[opt]]["battery_entries_that_differ_from_S0"],
            "battery_entries_that_move_once_carried_out": {
                s: st[s]["battery_entries_that_differ_from_S0"] for s in fwd},
            "battery_entries_that_write_the_work_tree": {
                s: st[s]["battery_entries_that_write_the_work_tree"]
                for s in [DECIDED[opt]] + fwd},
            "tracked_files_that_pin_a_changed_file":
                pins["by_option"][opt]["tracked_files_that_pin_a_changed_file"],
            "way_back": [s for s, d in RESTORES.items() if d == DECIDED[opt]],
            "read_from_committed_artifacts": [_ptr(f, p) for f, p in
                                              POINTERS["all"] + POINTERS.get(opt, [])],
        }
    out["G_adopt_gen3"]["d198_link"] = {
        "the_drafted_engine_adds_exactly_the_d198_payload":
            engine["the_drafted_engine_adds_exactly_the_d198_payload"],
        "reading": ("D198 priced the aggregate rule alone on committed rows. Where this is "
                    "false the engine of the generator drafts is not that engine on the "
                    "frozen worlds, and the prices of D198 are not the prices of a "
                    "retroactive use of the drafts; `E_engine` lists what it adds"),
    }
    return out


def readings_of(walk: dict, engine: dict) -> dict:
    st = walk["states"]
    bat = lambda n: st[n]["battery"]
    two = sorted([f"A {OWNER_FILE}", f"M {DECISIONS}"])
    return {
        "R1_control_every_check_passes_before_a_decision": all(
            v["exit"] == 0 for v in bat("S0_no_decision").values()),
        "R2_a_valid_decision_alone_moves_no_check": all(
            not st[n]["battery_entries_that_differ_from_S0"] for n in DECIDED.values()),
        "R3_keep_and_withdraw_change_two_files": all(
            st[n]["differs_from_the_base_commit"] == two for n in ("K2_executed", "W2_executed")),
        "R4_every_rollback_restores_the_work_tree": all(
            d in st[n]["work_tree_equals_that_of"] for n, d in RESTORES.items()),
        "R5_every_rollback_restores_the_battery": all(
            bat(n) == bat(d) for n, d in RESTORES.items()),
        "R6_a_decision_taken_back_reads_as_no_decision": all(
            st[n]["d162_state"] == "awaiting_owner_decision"
            and not st[n]["battery_entries_that_differ_from_S0"]
            for n in ("K3_taken_back", "W3_taken_back")),
        "R7_a_superseding_decision_can_be_executed":
            st["X1_K_superseded_by_P"]["preflight"]["forward"]["verdict"] == "go",
        "R8_the_drafted_engine_adds_the_priced_payload_and_nothing_else":
            engine["the_drafted_engine_adds_exactly_the_d198_payload"],
        "R9_no_battery_entry_writes_the_work_tree": not any(
            r["battery_entries_that_write_the_work_tree"] for r in st.values()),
    }


def decide(readings: dict, blast_stands: bool) -> dict:
    """The rule of PROTOCOL.json, as code. No option is chosen by it."""
    return {
        "readings_that_hold": sorted(k for k, v in readings.items() if v),
        "readings_that_do_not_hold": sorted(k for k, v in readings.items() if not v),
        "rehearsal": "usable" if readings["R1_control_every_check_passes_before_a_decision"]
        else "not_usable_the_control_failed",
        "negative_result_stands": bool(blast_stands),
        "option_chosen_here": None,
    }


# --------------------------------------------------------------------------
# protocol, report
# --------------------------------------------------------------------------
def protocol_doc() -> dict:
    return {
        "_schema": SCHEMA + "-protocol", "lane": LANE,
        "_note": ("Written and committed before the build. Post hoc and exploratory: the "
                  "failure, its causes, the package, `execute` and the blast radius were "
                  "known (D054, D056, D059, D069, D110, D162, D174, D182, D198)."),
        "known_when_written": (
            "Read before this file: D162, D174 and D198 with their notes, so that with "
            "P_patch applied the owner check and the lineage check exit 1 (D174, J5) and "
            "that the rule arm of seed 521 gains a false positive under the drafted engine "
            "(D174, L08). Run before this file, in this tree and reading only: each battery "
            "entry once (all exit 0), and one probe of R8 outside the script: the two "
            "worlds were emitted by the frozen generator and read under a scratch copy of "
            "src/ with both generator drafts; every engine-reading arm gained the D198 "
            "payload and one more finding, of the rule INV-J150-I355, and the pre-pass "
            "baselines gained one finding. So R8 was expected to be false when this was "
            "written. Not known: any battery result in a decided, applied, committed, "
            "reverted or taken-back state other than the two exits D174 records; whether "
            "the tree objects agree; R2, R3, R6, R7; the pins as a list; the scores of R8."),
        "amendments": AMENDMENTS,
        "states": [{"state": s, "option": o, "reached_by": h} for s, o, h in STATES],
        "restores": RESTORES,
        "battery": {k: ("pytest, this one file" if v == [PY] else " ".join(v))
                    for k, v in BATTERY.items()},
        "readings": READINGS,
        "rule": {
            "rehearsal": ("usable if R1 holds; otherwise not_usable_the_control_failed and "
                          "the report is still written, with that verdict"),
            "readings": ("each of R2..R9 is reported as it reads. A reading that does not "
                         "hold is a finding for the owner and for a later lane; no check, "
                         "test or gate is changed here to make it hold"),
            "negative_result_stands": (
                "copied from verdict.negative_result_stands of the D198 report; nothing "
                "this script measures can change it: no option makes the failed guard of "
                "the confirmatory pool pass (D054), and retroactive use is rejected on "
                "principle (D056)"),
            "option_chosen_here": "none; the choice is the owner's",
        },
        "not_decided_here": "any option; no owner file or entry is written in this tree",
        "sha256": {p: _sha(p) for p in HASHED},
    }


def protocol_in_head() -> bool:
    rel = PROTOCOL.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True,
                       check=False)
    return r.returncode == 0 and PROTOCOL.exists() and r.stdout == PROTOCOL.read_bytes()


def build_report() -> dict:
    with tempfile.TemporaryDirectory(prefix="malha-seed521-readiness-clone-") as td:
        walk, engine = walk_part(Clone(Path(td)))
    pins = pins_part()
    readings = readings_of(walk, engine)
    proto = json.loads(PROTOCOL.read_text())
    blast = _json(BLAST)
    return {
        "_schema": SCHEMA, "lane": LANE,
        "_note": ("Post hoc, exploratory. Every decision below is a scratch file in a clone "
                  "that was deleted; nothing is adopted, no draft is applied to this tree, "
                  "no committed row is rescored, no agent was run."),
        "protocol": {"file": PROTOCOL.relative_to(ROOT).as_posix(),
                     "sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
                     "hashed_files_changed_since_the_protocol": sorted(
                         p for p, h in proto["sha256"].items() if _sha(p) != h)},
        "W_walk": walk, "P_pins": pins, "E_engine": engine,
        "O_options": options_part(walk, pins, engine),
        "readings": readings,
        "verdict": decide(readings, blast["verdict"]["negative_result_stands"]),
        "in_this_tree": rh.nothing_applied(),
        "not_measured": [
            ("the whole suite in any state: thirteen battery entries, five of them single "
            "test files; migration/gen3_draft/PINNED_TESTS.json is still one run at an "
            "earlier head"),
            ("the checks that rebuild (seed521-lineage-check, revenue-field-lineage-check and "
            "the build-checks): their pins are listed in P, their exits are not read"),
            ("the drafted engine on any world but the two D198 priced; mild_scan and "
            "noisy_scan; any agent; a price of the second finding on committed rows"),
            "a build of record under P_patch (D174 part J ran one in its clone)",
            ("that a real owner entry passes the gates: the scratch entries carry the lines "
            "`entry-lines` prints, the UTC day of the build and a reversal clause"),
            "`execute` in this tree: there is no owner decision",
            ("a repair of what the readings found (the test that applies a draft once an "
             "owner file names it, the gate that reads a reverted commit as a touch, the "
             "test a taken-back decision leaves failing): no test, check or gate is edited "
             "by this lane"),
            ("the pins outside this repository's tracked files and under results/ci/; a "
             "check that recomputes a hash without storing it is not found by a search for "
             "the hash"),
        ],
    }


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------
def _n(xs) -> str:
    xs = list(xs)
    return ", ".join(f"`{x}`" for x in xs) if xs else "none"


def _v(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False) if isinstance(x, (dict, list)) \
        else str(x)


def _states(w: dict) -> list[tuple[str, dict]]:
    """The states in the order the walk reached them (the file is key-sorted)."""
    return [(s, w["states"][s]) for s, _o, _h in STATES]


def render(doc: dict) -> str:
    w, e, o = doc["W_walk"], doc["E_engine"], doc["O_options"]
    L = [("# Seed 521: what each choice of the owner does, walked in a scratch clone "
         "(post hoc)"), "",
         (f"Generated by `{SELF} build` from `{OWN[0]}`; do not "
         "edit. Exploratory. Nothing is adopted, no draft is applied to the tree, and the "
         f"owner's decision is not here: it is `{OWNER_FILE}`, written by a person. "
         "Every owner file and entry used below was written in a scratch clone and deleted."),
         "", "## 1. Readings", "", "| Reading | Says | Holds |", "|---|---|---|"]
    for k, v in ((k, doc["readings"][k]) for k in READINGS):
        L.append(f"| `{k}` | {READINGS[k]} | {'yes' if v else 'no'} |")
    v = doc["verdict"]
    L += ["", (f"Rehearsal: `{v['rehearsal']}`. Negative result stands: "
          f"{v['negative_result_stands']}. Option chosen here: none."), "",
          "## 2. The walk (W)", "", w["where"] + ".", "",
          ("| State | Reached by | D162 state | Preflight forward / rollback | Files that "
          "differ from the base commit | Work tree equals | Battery entries that differ "
          "from `S0_no_decision` |"), "|---|---|---|---|---|---|---|"]
    for n, r in _states(w):
        pre = r["preflight"]
        L.append(f"| `{n}` | {r['reached_by']} | `{r['d162_state']}` | "
                 + (f"{pre['forward']['verdict']} / {pre['rollback']['verdict']}" if pre
                    else "") + f" | {_n(r['differs_from_the_base_commit'])} | "
                 f"{_n(r['work_tree_equals_that_of'])} | "
                 f"{_n(r['battery_entries_that_differ_from_S0'])} |")
    L += ["", "The battery, each entry run in the clone after every step:", ""]
    L += [f"- `{k}`: {v}" for k, v in w["battery"].items()]
    L += ["", "Entries that did not exit 0, by state:", "",
          "| State | Entry | Exit | Failing tests, or the last lines it printed |",
          "|---|---|---|---|"]
    for n, r in _states(w):
        for k, b in r["battery"].items():
            if b["exit"]:
                what = _n(b["failed"]) if "failed" in b else " / ".join(b.get("says", []))
                L.append(f"| `{n}` | `{k}` | {b['exit']} | {what.replace('|', '¦')} |")
    L += ["", ("Entries that left the work tree changed (the tree was put back before the "
               "next entry):"), "", "| State | Entry | What `git status` gained |",
          "|---|---|---|"]
    for n, r in _states(w):
        for k, xs in r["battery_entries_that_write_the_work_tree"].items():
            L.append(f"| `{n}` | `{k}` | {_n(xs)} |")
    L += ["", "## 3. Pins (P)", "", doc["P_pins"]["what"] + ".", "",
          "| Option | File it changes | Tracked files that carry its sha256 now |",
          "|---|---|---|"]
    for opt, p in ((k, doc["P_pins"]["by_option"][k]) for k in OPTIONS):
        if not p["files"]:
            L.append(f"| `{opt}` | none | |")
        for f, r in p["files"].items():
            L.append(f"| `{opt}` | `{f}`" + ("" if r["exists_now"] else " (created)")
                     + f" | {_n(r['tracked_files_that_carry_its_sha256'])} |")
    L += ["", "## 4. The drafted engine on the worlds D198 priced (E)", "", e["what"] + ".",
          "", (f"The drafted engine adds exactly the D198 payload: "
          f"{e['the_drafted_engine_adds_exactly_the_d198_payload']}. Rules it adds beyond "
          f"the payload: {_n(e['rules_the_drafted_engine_adds_beyond_the_payload'])}."), "",
          ("| Seed | J100 row | Signature is D198's | Arm | Added | Removed | Payload among "
          "them | Rules added |"), "|---|---|---|---|---|---|---|---|"]
    for s, x in e["worlds"].items():
        for a, r in x["arms"].items():
            L.append(f"| {s} | `{x['j100_row']}` | {x['signature_is_the_one_d198_records']} | "
                     f"`{a}` | {r['added']} | {r['removed']} | "
                     f"{r['the_payload_is_among_the_added']} | {_n(r['rules_added'])} |")
    L += ["", ("| Seed | Pre-pass rule set | Baseline rules added | Baseline added is the "
          "payload | Instruction byte-equal |"), "|---|---|---|---|---|"]
    for s, x in e["worlds"].items():
        for pp, r in x["envs"].items():
            L.append(f"| {s} | `{pp}` | {_n(r['baseline_rules_added'])} | "
                     f"{r['baseline_added_is_the_payload']} | {r['instruction_is_byte_equal']} |")
    L += ["", "`malha_rules` on those worlds, [tp, fp, fn, neutral loss in BRL]:", "",
          "| Seed | Frozen engine | Frozen engine plus the D198 payload | Drafted engine |",
          "|---|---|---|---|"]
    for s, x in e["worlds"].items():
        m = x["malha_rules_tp_fp_fn_neutral_loss"]
        L.append(f"| {s} | {_v(m['frozen_engine'])} | "
                 f"{_v(m['frozen_engine_plus_the_d198_payload'])} | {_v(m['drafted_engine'])} |")
    L += ["", "## 5. The options (O)", ""]
    for opt, r in ((k, o[k]) for k in OPTIONS):
        L += [f"### `{opt}`", "",
              f"- files that differ once decided: {_n(r['files_that_differ_once_decided'])}"]
        for s, xs in r["files_that_differ_once_carried_out"].items():
            L.append(f"- files that differ at `{s}`: {_n(xs)}")
            L.append(f"- sealed result files among them: "
                     f"{_n(r['sealed_result_files_that_differ'][s])}")
        L.append("- battery entries that move once decided: "
                 f"{_n(r['battery_entries_that_move_once_decided'])}")
        for s, xs in r["battery_entries_that_move_once_carried_out"].items():
            L.append(f"- battery entries that move at `{s}`: {_n(xs)}")
        for s, xs in r["battery_entries_that_write_the_work_tree"].items():
            L.append(f"- battery entries that write the work tree at `{s}`: {_n(xs)}")
        L.append("- tracked files that pin a file it changes: "
                 f"{_n(r['tracked_files_that_pin_a_changed_file'])}")
        L.append(f"- way back, rehearsed: {_n(r['way_back'])}")
        if "d198_link" in r:
            L.append("- link to D198: the drafted engine adds exactly the priced payload: "
                     f"{r['d198_link']['the_drafted_engine_adds_exactly_the_d198_payload']}. "
                     + r["d198_link"]["reading"])
        L += ["", "| Read from | Field | Value |", "|---|---|---|"]
        for p in r["read_from_committed_artifacts"]:
            val = _v(p["value"])
            if p["path"].endswith("cell_by_cell/cells"):
                val = f"{len(p['value'])} cells (listed in the file)"
            L.append(f"| `{p['file']}` | `{p['path']}` | {val.replace('|', '¦')} |")
        L.append("")
    L += ["## 6. Not measured here", ""] + [f"- {x}" for x in doc["not_measured"]] + [""]
    return "\n".join(L)


# --------------------------------------------------------------------------
# check
# --------------------------------------------------------------------------
def check() -> list[str]:
    if not REPORT.exists() or not PROTOCOL.exists():
        return ["the report or its protocol is missing"]
    bad = []
    doc, proto = json.loads(REPORT.read_text()), json.loads(PROTOCOL.read_text())
    if doc["protocol"]["sha256"] != hashlib.sha256(PROTOCOL.read_bytes()).hexdigest():
        bad.append("the report names another protocol than the one on disk")
    rule = {k: v for k, v in protocol_doc().items() if k != "sha256"}
    if rule != {k: v for k, v in proto.items() if k != "sha256"}:
        bad.append("the protocol on disk is not the rule this script states")
    changed = sorted(p for p, h in proto["sha256"].items() if _sha(p) != h)
    if changed != doc["protocol"]["hashed_files_changed_since_the_protocol"]:
        bad.append(f"hashed files changed since the build: {changed}")
    if [p for p in changed if p != SELF]:
        bad.append(f"an input of the walk changed since the protocol: {changed}")
    if readings_of(doc["W_walk"], doc["E_engine"]) != doc["readings"]:
        bad.append("the readings are not what the report's own states give")
    blast = _json(BLAST)
    if decide(doc["readings"], blast["verdict"]["negative_result_stands"]) != doc["verdict"]:
        bad.append("the verdict is not what the rule returns")
    if doc["verdict"]["option_chosen_here"] is not None:
        bad.append("an option is chosen in the report")
    if options_part(doc["W_walk"], doc["P_pins"], doc["E_engine"]) != doc["O_options"]:
        bad.append("the options are not what the walk, the pins and the committed "
                   "artifacts give now (a pointer's value moved, or the report was edited)")
    if pins_part() != doc["P_pins"]:
        bad.append("the pins, searched again now, are not what the report records")
    if set(doc["W_walk"]["states"]) != {s for s, _o, _h in STATES}:
        bad.append("the states are not the protocol's")
    if not NOTE.exists() or NOTE.read_text() != render(doc):
        bad.append(f"{NOTE.relative_to(ROOT).as_posix()} is not the rendering of the report")
    here = rh.nothing_applied()
    if here != doc["in_this_tree"] or any(here.values()):
        bad.append("something is applied or decided in this tree: "
                   + ", ".join(k for k, v in here.items() if v))
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("protocol")
    b = sub.add_parser("build")
    b.add_argument("--check", action="store_true")
    sub.add_parser("check")
    sub.add_parser("render")
    a = ap.parse_args(argv)
    if a.cmd == "render":      # the note from the committed report; no clone, no world
        NOTE.write_text(render(json.loads(REPORT.read_text())))
        print(f"wrote {NOTE.relative_to(ROOT)}")
        return 0
    if a.cmd == "protocol":
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        PROTOCOL.write_text(json.dumps(protocol_doc(), indent=1, sort_keys=True) + "\n")
        print(f"wrote {PROTOCOL.relative_to(ROOT)}")
        return 0
    if a.cmd == "check":
        bad = check()
        for x in bad:
            print(f"FAIL: {x}")
        print("seed521 owner readiness: " + ("ok" if not bad else f"{len(bad)} failure(s)"))
        return 1 if bad else 0
    if not protocol_in_head():
        print("the protocol is not committed as it is on disk: commit it before a build")
        return 2
    doc = build_report()
    text = json.dumps(doc, indent=1, sort_keys=True, default=str) + "\n"
    if a.check:
        same = REPORT.exists() and REPORT.read_text() == text
        print("seed521 owner readiness build-check: " + ("ok" if same else "DRIFT"))
        return 0 if same else 1
    REPORT.write_text(text)
    NOTE.write_text(render(json.loads(text)))
    v = doc["verdict"]
    print(f"wrote {REPORT.relative_to(ROOT)} and {NOTE.relative_to(ROOT)}")
    print(f"rehearsal: {v['rehearsal']}; do not hold: {v['readings_that_do_not_hold']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
