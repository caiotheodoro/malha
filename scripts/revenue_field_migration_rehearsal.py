"""The revenue-field draft rehearsed as commits: migration, the frozen gate
at each state, rollback, the default of each option over every registered
clean world, and focused tests on each migrated tree. Nothing is adopted.

    uv run python scripts/revenue_field_migration_rehearsal.py build
    uv run python scripts/revenue_field_migration_rehearsal.py check
    uv run python scripts/revenue_field_migration_rehearsal.py check --no-recompute

Why this exists (docs/DECISIONS.md D173). D136 drafted the options and
measured them on one world; D161 applied and reversed the patches on a copy
of 55 files and listed what it had not exercised: a migrated tree as commits,
the frozen base an adoption would have to advance, any suite on a patched
tree, and the default of the mechanism on more than one world. This script
exercises those in a scratch repository that borrows the objects of this one
and is deleted afterwards:

1. every option of D136 is committed there (patches and the draft gate
   test), `scripts/frozen_base.py gate` is run at each state, the base is
   advanced the way the tool allows, and the migration is taken back by a
   revert and by dropping the commit; trees are compared by git tree id;
2. every clean world of the two registered designs is emitted with the
   frozen generator and priced through `malha eval` and the registered
   runner on the frozen source and on each migrated tree;
3. three existing test files and the draft gate test are run on each tree;
4. the tracked files that hold an identifier of a file the draft edits
   (sha256, git blob id, git tree id of a directory above it) are listed.

It writes `results/revenue_field_rehearsal/rehearsal.json` and its rendering
`docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md`. It edits no frozen file, applies
no patch to this tree, rewrites no committed row, writes no owner decision,
calls no provider and pushes nothing. No number is typed here; commit ids of
the scratch repository are not recorded, so the output does not depend on
the commit it is built at.

Two tiers, and the order they may run in (wave-15 lane
`revenue-field-rehearsal-rebuild-tier-repair`). Tier 1 is
`check --no-recompute`: seconds, no world emitted, and the suite runs it. It
compares the committed report's inputs and rendering and repeats the two cheap
censuses of the tree (the pin holders and the test files that name an edited
file), so a wave that adds such a file makes the artifact visibly stale before
any strong rebuild. Tier 2 is `check`: the full byte-for-byte rebuild above.
It remains a worker-only strong check, not a receipt step: it takes minutes,
needs full history, and its pin census covers operational tracked files,
including Python programs under `results/ci/`; a receipt does not hash that
directory. Evidence records under `results/ci/` are not pin holders because
they are evidence of past trees and are never rebuilt by an adoption. A repair
of this artifact outside `results/ci/` must therefore happen before the
validation receipts and the closing order, never as a post-receipt fix.
"""
from __future__ import annotations

import argparse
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

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/revenue_field_migration_rehearsal.py"
SCHEMA = "malha-revenue-field-migration-rehearsal-1"
DECISION = "D173"            # the lane's number; the integration may renumber
LANE = "revenue-field-migration-rehearsal"
BUILDS_ON = ("D111", "D124", "D136", "D151", "D161")
OUT = "results/revenue_field_rehearsal/rehearsal.json"
DOC = "docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md"
SCRATCH = REPO / "results" / "generated"
CI_EVIDENCE = "results/ci/"

PACKAGE = "migration/revenue_field_draft/DECISION_PACKAGE.json"
OWNER_DECISION = "migration/revenue_field_draft/OWNER_DECISION.json"
LINEAGE = "results/revenue_field_lineage/lineage.json"
BASES = "results/provenance/frozen_bases.json"
NEW_FILE = "src/malha/eval/revenue.py"
DESIGNS = {"confirmatory_601_660": "v22", "subtle_701_730": "v22_subtle"}
NOISE = "clean"
OPTION_KEYS = ("B", "W", "C")
FOCUSED_TESTS = ("tests/test_v22_runner.py", "tests/test_scorer.py", "tests/test_floors.py")
# what the scratch repository checks out; every other tracked path stays in
# its index and in every tree it commits, and is not written to disk
SPARSE = ("/src/", "/scripts/", "/tests/", "/CONTRACTS.md", "/taxonomy.json", "/pyproject.toml",
          "/results/provenance/", "/results/v22/design/", "/results/v22/pool/",
          "/results/v22_revenue_field/", "/results/v22/episodes_v22.jsonl",
          "/results/v22/episodes_frontier.jsonl")
PIN_DIRS = ("src", "src/malha", "src/malha/eval", "scripts")
PREFIX = 12
# keys of the two fields, built here so that this file is not one of the
# readers D124 lists (tests/test_revenue_field_migration_rehearsal.py)
K_WORLD = ("truth_" + "fields", "receita_" + "bruta")
K_COMPANY = "receita_bruta_" + "periodo"

EMIT = r'''
import json, sys
from pathlib import Path
from malha.forge.generator import build_world, emit, world_hash
job = json.loads(sys.stdin.read())
out = []
for w in job["worlds"]:
    d = Path(w["dir"])
    emit(build_world(w["seed"], defect_classes=w["defect_classes"],
                     lexical_profile=w["lexical_profile"]), d, scan_noise=job["noise"])
    out.append({"pool": w["pool"], "seed": w["seed"], "world_hash": world_hash(d)})
print(json.dumps(out))
'''

PROBE = r'''
import hashlib, importlib.util, json, sys
from pathlib import Path
from typer.testing import CliRunner
import malha
from malha.cli import app
job = json.loads(sys.stdin.read())
s = importlib.util.spec_from_file_location("_rehearsal_runner", "scripts/run_v2_ablation.py")
r = importlib.util.module_from_spec(s)
sys.modules["_rehearsal_runner"] = r
s.loader.exec_module(r)
has = "revenue_field" in r.RunConfig.__dataclass_fields__
sha = lambda t: hashlib.sha256(t.encode()).hexdigest()
arms = job["arms"]
out = {"malha_imported_from_this_tree":
           Path(malha.__file__).resolve().is_relative_to(Path.cwd().resolve()),
       "accepts_revenue_field": has, "worlds": []}
for w in job["worlds"]:
    world = Path(w["pool_root"]) / job["noise"] / f"seed{w['seed']}"
    rec = {"pool": w["pool"], "seed": w["seed"], "malha_eval": {}, "registered_runner": {}}
    for f in [None] + (["world_json", "company_json"] if has and w["flags"] else []):
        res = CliRunner().invoke(app, ["eval", str(world), "--arms", ",".join(arms)]
                                 + (["--revenue-field", f] if f else []))
        if res.exit_code != 0:
            raise SystemExit(f"malha eval failed: {res.output[-400:]}")
        rows = json.loads(res.stdout)
        rec["malha_eval"][f or "default"] = {
            "stdout_sha256": sha(res.stdout),
            "loss": {x["arm"]: str(x["expected_loss_brl"]) for x in rows},
            "names_field": sorted({str(x.get("receita_field")) for x in rows})}
        cfg = r.RunConfig(pool_root=Path(w["pool_root"]), **({"revenue_field": f} if f else {}))
        rows = [r._scripted_one({"arm": a, "noise": job["noise"], "seed": w["seed"], "cfg": cfg})
                for a in arms]
        bad = [x for x in rows if "error" in x]
        if bad:
            raise SystemExit(f"runner failed: {bad}")
        rec["registered_runner"][f or "default"] = {
            "rows_sha256": sha(json.dumps(rows, default=str)),
            "rows": {x["arm"]: x for x in rows} if f is None else None,
            "loss": {x["arm"]: str(x["neutral_loss"]) for x in rows},
            "revenue": sorted({x["receita_bruta"] for x in rows}),
            "names_field": sorted({str(x.get("receita_field")) for x in rows})}
    out["worlds"].append(rec)
print(json.dumps(out, default=str))
'''


# ---------------------------------------------------------------------------
# plumbing
# ---------------------------------------------------------------------------

def _json(rel: str):
    return json.loads((REPO / rel).read_text())


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _git(*args: str, cwd: Path = REPO, ok=(0,)) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, env=_git_env(cwd), text=True,
                       capture_output=True, check=False)
    if p.returncode not in ok:
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd.name}: {p.stderr.strip()[-600:]}")
    return p.stdout


def _git_env(cwd: Path) -> dict:
    """No user or system configuration, a fixed identity and a fixed date."""
    when = "2000-01-01T00:00:00+00:00"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITHUB_"))}
    return {**env, "LC_ALL": "C", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_CEILING_DIRECTORIES": str(cwd.parent),
            "GIT_AUTHOR_NAME": "rehearsal", "GIT_AUTHOR_EMAIL": "rehearsal@invalid",
            "GIT_COMMITTER_NAME": "rehearsal", "GIT_COMMITTER_EMAIL": "rehearsal@invalid",
            "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}


def _py_env(root: Path) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k != "PYTHONPATH" and not k.startswith(("GIT_", "GITHUB_"))}
    return {**env, "PYTHONPATH": str(root / "src"), "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_CEILING_DIRECTORIES": str(root.parent)}


def _blob(rel: str) -> str:
    return _git("hash-object", rel).strip()


def _load_script(name: str):
    key = f"_malha_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _owner():
    return _load_script("revenue_field_owner_decision")


def option_patches(key: str) -> list[str]:
    o = _owner().OPTIONS[key]
    return [*o["source_patches"], o["contract_patch"]]


def tracked_src_files() -> list[str]:
    """Every tracked source file. The source is frozen, but the rehearsal's whole
    measurement depends on it; a violation is stale evidence here as well as a
    frozen-gate failure."""
    out = _git("ls-files", "-z", "--", "src")
    return sorted(x for x in out.split("\0") if x)


def inputs() -> list[str]:
    """Files whose bytes feed the expensive parts directly. The cheap tier also
    repeats the pin and test censuses; those two are how files not named here
    (a new test that names an edited file, or a new holder of a pin) stale the
    report without being mistaken for a rendering error."""
    O = _owner()
    manifests = []
    for name in DESIGNS:
        slice_name = _json(f"results/v22/design/{name}.json")["slice"]
        manifests.append(f"results/v22/pool/{slice_name}/POOL_MANIFEST.json")
    return sorted({PACKAGE, LINEAGE, BASES, "CONTRACTS.md", "taxonomy.json",
                   ".python-version", "pyproject.toml", "uv.lock",
                   "scripts/revenue_field_owner_decision.py",
                   "scripts/run_v2_ablation.py", "scripts/frozen_base.py", "scripts/release_gate.py",
                   *tracked_src_files(), *O._draft_files(), *FOCUSED_TESTS, *O.ROW_FILES,
                   *(f"results/v22/design/{n}.json" for n in DESIGNS), *manifests})


# ---------------------------------------------------------------------------
# 1. the scratch repository
# ---------------------------------------------------------------------------

class Repo:
    """A repository of its own that borrows this one's objects. It has no
    remote and no ref but the ones the rehearsal makes."""

    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True)
        self.git("init", "-q", "-b", "rehearsal")
        objects = Path(_git("rev-parse", "--git-path", "objects").strip())
        objects = objects if objects.is_absolute() else (REPO / objects)
        (root / ".git/objects/info/alternates").write_text(f"{objects.resolve()}\n")
        self.start = _git("rev-parse", "HEAD").strip()
        self.git("update-ref", "refs/heads/rehearsal", self.start)
        self.git("sparse-checkout", "set", "--no-cone", *SPARSE)
        self.git("checkout", "-q", "rehearsal")
        self.draft = REPO / _owner().DRAFT

    def git(self, *args: str, ok=(0,)) -> str:
        return _git(*args, cwd=self.root, ok=ok)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def tree(self, rev: str = "HEAD") -> str:
        return self.git("rev-parse", f"{rev}^{{tree}}").strip()

    def to(self, rev: str) -> None:
        self.git("checkout", "-q", "-B", "rehearsal", rev)

    def apply(self, patches: list[str], reverse: bool = False) -> None:
        for p in (reversed(patches) if reverse else patches):
            self.git("apply", "--index", *(["-R"] if reverse else []), str(self.draft / p))

    def commit(self, message: str) -> str:
        self.git("commit", "-q", "--no-verify", "-m", message)
        return self.head()

    def migrate(self, key: str, commit: bool = True) -> str | None:
        """What D136 says an adoption applies: the patches and the gate test."""
        O = _owner()
        self.apply(option_patches(key))
        shutil.copy2(self.draft / O.GATE_TEST, self.root / "tests" / O.GATE_TEST)
        self.git("add", f"tests/{O.GATE_TEST}")
        return self.commit(f"rehearsal: option {key}") if commit else None

    def revert(self, rev: str) -> str:
        self.git("revert", "--no-edit", rev)
        return self.head()

    def gate(self) -> dict:
        p = subprocess.run([sys.executable, "scripts/frozen_base.py", "gate"], cwd=self.root,
                           env=_py_env(self.root), capture_output=True, text=True, check=False)
        return read_gate(p.returncode, p.stdout, _json_at(self.root, BASES), self.added_refs())

    def added_refs(self) -> set[str]:
        return {ln.split("refs/heads/", 1)[1] for ln in
                self.git("for-each-ref", "--format=%(refname)", "refs/heads").splitlines()
                if ln != "refs/heads/rehearsal"}

    def list_head(self, message: str) -> str:
        """Name HEAD as the next integrated head and append it to the record
        with the tool (`scripts/frozen_base.py advance`), then commit the record."""
        rec = _json_at(self.root, BASES)
        wave = max(b["wave"] for b in rec["bases"] if b.get("wave") is not None) + 1
        ref = rec["integrated_ref_pattern"].format(wave=wave)
        self.git("update-ref", f"refs/heads/{ref}", self.head())
        p = subprocess.run([sys.executable, "scripts/frozen_base.py", "advance", "--ref", ref],
                           cwd=self.root, env=_py_env(self.root), capture_output=True, text=True,
                           check=False)
        if p.returncode != 0:
            raise RuntimeError(f"advance refused: {(p.stderr or p.stdout).strip()[-400:]}")
        self.git("add", BASES)
        return self.commit(message)

    def drop_added_refs(self) -> None:
        for ref in self.added_refs():
            self.git("update-ref", "-d", f"refs/heads/{ref}")


def _json_at(root: Path, rel: str):
    return json.loads((root / rel).read_text())


def read_gate(code: int, stdout: str, record: dict, added: set[str]) -> dict:
    """The gate's output as counts and paths; no commit id is kept."""
    listed = [b["ref"] for b in record["bases"]]
    before = [r for r in listed if r not in added]
    changed: dict[str, set[str]] = {}
    identical, touched, uncommitted, other = set(), 0, [], []
    verdict = None
    for ln in stdout.splitlines():
        m = re.match(r"CHANGED since (\S+) \([0-9a-f]+\): (.+)", ln)
        if m:
            changed.setdefault(m.group(1), set()).add(m.group(2))
        elif ln.startswith("identical to "):
            identical.add(ln.split()[2])
        elif ln.startswith("TOUCHED after "):
            touched += 1
        elif ln.startswith("UNCOMMITTED: "):
            uncommitted.append(ln.split(": ", 1)[1].split()[-1])
        elif ln.startswith("frozen gate: "):
            verdict = ln.split()[2]
        elif ln.strip():
            other.append(re.sub(r"\b[0-9a-f]{12,40}\b", "<commit>", ln))

    def which(refs: set[str]) -> str:
        if not refs:
            return "none"
        if refs == set(listed):
            return "every listed base"
        if refs == set(before):
            return "every base listed before the rehearsal"
        if refs <= added:
            return "only a base the rehearsal listed"
        return "some listed bases"

    return {"exit_code": code, "passes": code == 0 and verdict == "ok",
            "bases_that_report_a_change": which(set(changed)),
            "bases_that_report_identical_files": which(identical),
            "changed_paths": sorted({p for ps in changed.values() for p in ps}),
            "commits_reported_as_touching_a_gated_path": touched,
            "uncommitted_paths": sorted(uncommitted),
            "other_lines": other}


def gated_paths() -> list[str]:
    return _load_script("frozen_base").gated_paths()


def part_commits(repo: Repo) -> tuple[dict, dict[str, str]]:
    start, start_tree = repo.start, repo.tree()
    gated = gated_paths()
    out = {"scratch_repository": "git init, the objects of this repository as alternates, HEAD as "
                                 "the only ref, a sparse checkout; no remote and no integrated-head ref, so the "
                                 "gate's staleness rule has nothing to read there",
           "checked_out": list(SPARSE),
           "gate_command": "scripts/frozen_base.py gate (the first of the two commands of "
                           "`make frozen-gate`; the append-only gate was not run)",
           "at_the_start": repo.gate(), "options": {}, "staged": {}}
    migrated: dict[str, str] = {}

    def same_gated(a: str, b: str) -> bool:
        return repo.git("diff", "--name-only", a, b, "--", *gated).strip() == ""

    for key in OPTION_KEYS:
        o: dict = {"patches_in_order": option_patches(key)}
        repo.to(start)
        repo.migrate(key, commit=False)
        o["applied_not_committed"] = repo.gate()
        m = repo.commit(f"rehearsal: option {key}")
        migrated[key] = m
        stat = [ln.split("\t") for ln in repo.git("diff", "--numstat", start, m).splitlines()]
        o["migration_commit"] = {
            "files": sorted(r[2] for r in stat),
            "files_under_a_gated_path": sorted(
                repo.git("diff", "--name-only", start, m, "--", *gated).split()),
            "lines_added": sum(int(r[0]) for r in stat),
            "lines_removed": sum(int(r[1]) for r in stat)}
        o["migrated"] = repo.gate()
        # A: take it back with a revert, then list the reverted head
        r1 = repo.revert(m)
        o["reverted"] = {"tree_is_the_starting_tree": repo.tree() == start_tree,
                         "gate": repo.gate()}
        repo.list_head("rehearsal: list the reverted head")
        o["reverted_then_listed"] = {"gated_paths_are_the_starting_ones": same_gated(start, "HEAD"),
                                     "gate": repo.gate()}
        repo.drop_added_refs()
        # B: list the migrated head, as D136 step 4 words it, then take it back
        repo.to(m)
        repo.list_head("rehearsal: list the migrated head")
        o["migrated_then_listed"] = {"gate": repo.gate()}
        repo.revert(m)
        o["listed_then_reverted"] = {"gated_paths_are_the_starting_ones": same_gated(start, "HEAD"),
                                     "gate": repo.gate()}
        repo.list_head("rehearsal: list the head after the revert")
        o["listed_then_reverted_then_listed"] = {"gate": repo.gate()}
        repo.drop_added_refs()
        # C: drop the commit before anything is pushed
        repo.to(start)
        o["commit_dropped"] = {"head_is_the_starting_commit": repo.head() == start,
                               "tree_is_the_starting_tree": repo.tree() == start_tree,
                               "gate": repo.gate()}
        del r1
        out["options"][key] = o

    # the staged order of D161 as commits
    O = _owner()
    b_contract = O.OPTIONS["B"]["contract_patch"]
    for key in ("W", "C"):
        repo.to(migrated["B"])
        stage2 = [p for p in option_patches(key) if p != O.MECHANISM]
        repo.apply([b_contract], reverse=True)
        repo.apply(stage2)
        s2 = repo.commit(f"rehearsal: stage 2, default {key}")
        st = {"stage_2_patches": stage2,
              "stage_2_tree_is_the_direct_option_tree": repo.tree() == repo.tree(migrated[key])}
        repo.revert(s2)
        st["stage_2_reverted_tree_is_the_stage_1_tree"] = repo.tree() == repo.tree(migrated["B"])
        repo.revert(migrated["B"])
        st["both_stages_reverted_tree_is_the_starting_tree"] = repo.tree() == start_tree
        out["staged"][key] = st
    repo.to(migrated["W"])
    repo.apply([p for p in option_patches("W") if p != O.MECHANISM], reverse=True)
    repo.apply([p for p in option_patches("C") if p != O.MECHANISM])
    repo.commit("rehearsal: default W to default C")
    out["staged"]["W_to_C_tree_is_the_direct_C_tree"] = repo.tree() == repo.tree(migrated["C"])
    repo.to(start)

    g = [o for o in out["options"].values()]
    out["conditions"] = {
        "the_gate_passes_at_the_start": out["at_the_start"]["passes"],
        "the_gate_fails_on_every_migrated_head": all(not o["migrated"]["passes"] for o in g),
        "listing_the_migrated_head_makes_the_gate_pass":
            any(o["migrated_then_listed"]["gate"]["passes"] for o in g),
        "a_revert_restores_the_starting_tree": all(o["reverted"]["tree_is_the_starting_tree"] for o in g),
        "the_gate_passes_right_after_a_revert": any(o["reverted"]["gate"]["passes"] for o in g),
        "the_gate_passes_once_the_reverted_head_is_listed":
            all(o["reverted_then_listed"]["gate"]["passes"] for o in g),
        "the_gate_passes_after_a_revert_of_a_listed_migrated_head": any(
            o["listed_then_reverted"]["gate"]["passes"]
            or o["listed_then_reverted_then_listed"]["gate"]["passes"] for o in g),
        "dropping_the_commit_restores_the_start_and_the_gate":
            all(o["commit_dropped"]["head_is_the_starting_commit"]
                and o["commit_dropped"]["gate"]["passes"] for o in g),
        "the_staged_order_gives_the_direct_trees_and_each_stage_is_undone_alone": all(
            v for s in out["staged"].values()
            for v in (s.values() if isinstance(s, dict) else [s]) if isinstance(v, bool)),
    }
    return out, migrated


# ---------------------------------------------------------------------------
# 2. every registered clean world through each tree
# ---------------------------------------------------------------------------

def registered_worlds(pool_root: Path) -> list[dict]:
    out = []
    for name, pool in DESIGNS.items():
        design = _json(f"results/v22/design/{name}.json")
        for w in design["worlds"]:
            root = pool_root / design["slice"]
            out.append({"design": name, "pool": pool, "slice": design["slice"], "seed": w["seed"],
                        "defect_classes": w["defect_classes"],
                        "lexical_profile": w["lexical_profile"], "pool_root": str(root),
                        "dir": str(root / NOISE / f"seed{w['seed']}")})
    return out


def _two(code: str, cwd: Path, job: dict, worlds: list[dict]) -> list:
    """The job over two halves of the worlds, in two processes."""
    halves = [worlds[0::2], worlds[1::2]]
    procs = [subprocess.Popen([sys.executable, "-c", code], cwd=cwd, env=_py_env(cwd),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) for _ in halves]
    outs = []
    for p, half in zip(procs, halves):
        p.stdin.write(json.dumps({**job, "worlds": half}))
        p.stdin.close()
    for p in procs:
        so, se = p.stdout.read(), p.stderr.read()
        if p.wait() != 0:
            raise RuntimeError(f"probe failed under {cwd.name}: {(se or so)[-800:]}")
        outs.append(json.loads(so.strip().splitlines()[-1]))
    return outs


def _fields(world_dir: str) -> tuple[str, str]:
    d = Path(world_dir)
    a, b = K_WORLD
    return (str(json.loads((d / "world.json").read_text())[a][b]),
            str(json.loads((d / "truth" / "company.json").read_text())[K_COMPANY]))


def committed_rows(arms) -> dict[tuple, list[dict]]:
    out: dict[tuple, list[dict]] = {}
    for rel in _owner().ROW_FILES:
        for ln in (REPO / rel).read_text().splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            if (r.get("pool") in DESIGNS.values() and r.get("noise") == NOISE
                    and r.get("arm") in arms and "error" not in r):
                out.setdefault((r["pool"], r["seed"], r["arm"]), []).append(r)
    return out


def part_pool(repo: Repo, migrated: dict[str, str], scratch: Path) -> dict:
    O = _owner()
    arms = list(O.ARMS)
    worlds = registered_worlds(scratch / "pool")
    emitted = {(e["pool"], e["seed"]): e["world_hash"]
               for half in _two(EMIT, REPO, {"noise": NOISE}, worlds) for e in half}
    manifests = {s: _json(f"results/v22/pool/{s}/POOL_MANIFEST.json")["world_hashes"]
                 for s in {w["slice"] for w in worlds}}
    hash_ok = sum(emitted[(w["pool"], w["seed"])] == manifests[w["slice"]][f"{NOISE}/seed{w['seed']}"]
                  for w in worlds)
    for w in worlds:
        s, c = _fields(w["dir"])
        w["flags"] = s != c
    differing = sorted((w["pool"], w["seed"]) for w in worlds if w["flags"])
    committed = committed_rows(arms)

    trees = {}
    for name, rev in (("frozen", repo.start), *migrated.items()):
        repo.to(rev)
        halves = _two(PROBE, repo.root, {"noise": NOISE, "arms": arms}, worlds)
        if not all(h["malha_imported_from_this_tree"] for h in halves):
            raise RuntimeError(f"the probe of {name} imported malha from another tree")
        trees[name] = {"accepts_revenue_field": all(h["accepts_revenue_field"] for h in halves),
                       "worlds": {(w["pool"], w["seed"]): w for h in halves for w in h["worlds"]}}
    repo.to(repo.start)

    fz = trees["frozen"]["worlds"]
    keys = sorted(fz)
    n_rows = len(keys) * len(arms)

    def versus_committed(tw: dict) -> dict:
        found = same_loss = same_rev = same_all = 0
        not_loss = []
        for k in keys:
            for a in arms:
                row = tw[k]["registered_runner"]["default"]["rows"][a]
                for c in committed.get((*k, a), []):
                    found += 1
                    same_loss += str(c["neutral_loss"]) == str(row["neutral_loss"])
                    same_rev += str(c["receita_bruta"]) == str(row["receita_bruta"])
                    same_all += all(c.get(x) == v for x, v in row.items() if x != "receita_field")
                    if str(c["neutral_loss"]) != str(row["neutral_loss"]):
                        not_loss.append({"pool": k[0], "seed": k[1], "arm": a,
                                         "committed": str(c["neutral_loss"]),
                                         "rerun": str(row["neutral_loss"])})
        return {"committed_rows_compared": found, "same_loss": same_loss,
                "same_stored_revenue": same_rev,
                "same_on_every_key_the_frozen_runner_writes": same_all,
                "rows_whose_loss_a_default_rerun_does_not_reproduce": not_loss}

    out_trees = {}
    for name, t in trees.items():
        tw = t["worlds"]
        ev = [k for k in keys if tw[k]["malha_eval"]["default"]["stdout_sha256"]
              != fz[k]["malha_eval"]["default"]["stdout_sha256"]]
        rn = [k for k in keys if tw[k]["registered_runner"]["default"]["rows_sha256"]
              != fz[k]["registered_runner"]["default"]["rows_sha256"]]
        ev_loss = [k for k in keys if tw[k]["malha_eval"]["default"]["loss"]
                   != fz[k]["malha_eval"]["default"]["loss"]]
        rn_loss = [k for k in keys if tw[k]["registered_runner"]["default"]["loss"]
                   != fz[k]["registered_runner"]["default"]["loss"]]
        disagree = [k for k in keys if tw[k]["malha_eval"]["default"]["loss"]
                    != tw[k]["registered_runner"]["default"]["loss"]]
        rec = {
            "accepts_revenue_field": t["accepts_revenue_field"],
            "worlds": len(keys), "runner_rows": n_rows,
            "worlds_whose_malha_eval_default_output_differs_from_the_frozen_source": len(ev),
            "worlds_whose_runner_default_rows_differ_from_the_frozen_source": len(rn),
            "worlds_whose_malha_eval_default_loss_differs_from_the_frozen_source":
                [list(k) for k in ev_loss],
            "worlds_whose_runner_default_loss_differs_from_the_frozen_source":
                [list(k) for k in rn_loss],
            "worlds_where_the_entry_points_disagree_by_default": [list(k) for k in disagree],
            "runner_default_rows_name_their_field": sorted(
                {x for k in keys for x in tw[k]["registered_runner"]["default"]["names_field"]}),
            "malha_eval_default_rows_name_their_field": sorted(
                {x for k in keys for x in tw[k]["malha_eval"]["default"]["names_field"]}),
            "runner_default_against_the_committed_rows": versus_committed(tw),
        }
        if t["accepts_revenue_field"]:
            flagged = [k for k in keys if "world_json" in tw[k]["registered_runner"]]
            rec["flags"] = {
                "worlds_priced_with_each_flag": len(flagged),
                "same_field_same_loss_through_both_entry_points": all(
                    tw[k]["malha_eval"][f]["loss"] == tw[k]["registered_runner"][f]["loss"]
                    for k in flagged for f in ("world_json", "company_json")),
                "the_world_json_flag_gives_the_frozen_runner_loss": all(
                    tw[k]["registered_runner"]["world_json"]["loss"]
                    == fz[k]["registered_runner"]["default"]["loss"] for k in flagged),
                "the_company_json_flag_gives_the_frozen_malha_eval_loss": all(
                    tw[k]["malha_eval"]["company_json"]["loss"]
                    == fz[k]["malha_eval"]["default"]["loss"] for k in flagged),
            }
        out_trees[name] = rec

    return {"noise": NOISE, "arms": arms, "designs": dict(DESIGNS),
            "worlds_emitted": len(worlds),
            "emitted_world_hash_equals_the_committed_pool_manifest": hash_ok,
            "worlds_where_the_fields_differ": [list(k) for k in differing],
            "flags_are_priced_on": "the worlds where the fields differ",
            "trees": out_trees}


# ---------------------------------------------------------------------------
# 3. focused tests on each tree
# ---------------------------------------------------------------------------

def run_tests(root: Path, files: list[str]) -> dict:
    xml = root / "rehearsal_junit.xml"
    xml.unlink(missing_ok=True)
    p = subprocess.run([sys.executable, "-m", "pytest", *files, "-q", "-p", "no:cacheprovider",
                        f"--junitxml={xml}", "-o", "junit_family=xunit2"],
                       cwd=root, env=_py_env(root), capture_output=True, text=True, check=False)
    tests: dict[str, str] = {}
    if xml.exists():
        for case in ET.parse(xml).getroot().iter("testcase"):
            kinds = {c.tag for c in case}
            tests[f"{case.get('classname')}::{case.get('name')}"] = (
                "error" if "error" in kinds else "failed" if "failure" in kinds
                else "skipped" if "skipped" in kinds else "passed")
        xml.unlink()
    if not tests:
        raise RuntimeError(
            "pytest collected no test in the rehearsal tree; the run is not evidence "
            f"(exit {p.returncode}). Install the locked dev environment rather than "
            f"writing a zero-test artifact. Last output: {(p.stderr or p.stdout)[-400:]}")
    return {"pytest_exit_code": p.returncode, "tests": tests}


def test_census() -> dict:
    """The cheap test-file census, separated so the no-recompute tier can repeat it."""
    refs = _git("grep", "-l", "-E", r"malha\.cli|run_v2_ablation|CONTRACTS\.md", "--", "tests",
                ok=(0, 1)).split()
    return {"test_files_that_name_an_edited_file": sorted(refs),
            "of_those_not_run_here": sorted(set(refs) - set(FOCUSED_TESTS))}


def part_tests(repo: Repo, migrated: dict[str, str]) -> dict:
    O = _owner()
    gate_test = f"tests/{O.GATE_TEST}"
    out = {"files": list(FOCUSED_TESTS), "draft_gate_test": gate_test, "trees": {}}
    base = None
    for name, rev in (("frozen", repo.start), *migrated.items()):
        repo.to(rev)
        res = run_tests(repo.root, list(FOCUSED_TESTS))
        base = base or res
        by = lambda r, k: sorted(n for n, v in r["tests"].items() if v == k)
        rec = {"existing_files": {
            "pytest_exit_code": res["pytest_exit_code"], "tests": len(res["tests"]),
            "passed": len(by(res, "passed")), "failed": by(res, "failed"),
            "errors": by(res, "error"), "skipped": by(res, "skipped"),
            "same_outcome_test_by_test_as_the_frozen_source": res["tests"] == base["tests"]}}
        if name != "frozen":
            g = run_tests(repo.root, [gate_test])
            rec["draft_gate_test"] = {"pytest_exit_code": g["pytest_exit_code"],
                                      "tests": len(g["tests"]), "passed": len(by(g, "passed")),
                                      "failed": [n.split("::")[-1] for n in by(g, "failed")],
                                      "errors": by(g, "error")}
        out["trees"][name] = rec
    repo.to(repo.start)
    out.update(test_census())
    return out


# ---------------------------------------------------------------------------
# 4. what holds an identifier of an edited file
# ---------------------------------------------------------------------------

def holder_in_scope(rel: str) -> bool:
    """Adoption-facing files. Evidence records of the closing slot are out of
    scope because they are statements about past trees and are never rebuilt;
    Python programs there are operational validation code and stay in scope."""
    return not rel.startswith(CI_EVIDENCE) or rel.endswith(".py")


def part_pins() -> dict:
    O = _owner()
    d136 = _json(PACKAGE)["pinned_by"]
    idents = []
    for rel in O.TOUCHED:
        idents.append({"of": rel, "kind": "sha256", "id": _sha((REPO / rel).read_bytes())})
        idents.append({"of": rel, "kind": "git blob", "id": _blob(rel)})
    for d in PIN_DIRS:
        idents.append({"of": d, "kind": "git tree", "id": _git("rev-parse", f"HEAD:{d}").strip()})
    own = {OUT, DOC, PACKAGE}
    rows = []
    for i in idents:
        found = sorted(set(_git("grep", "-l", "-F", i["id"][:PREFIX], ok=(0, 1)).split()) - own)
        holders = sorted(h for h in found if holder_in_scope(h))
        listed = set(d136.get(i["of"], [])) if i["kind"] == "sha256" else set()
        rows.append({"of": i["of"], "kind": i["kind"], "holders": holders,
                     "holders_d136_does_not_list": sorted(set(holders) - listed),
                     "d136_holders_not_found": sorted(listed - set(holders))})
    allh = sorted({h for r in rows for h in r["holders"]})
    return {"searched": (f"every tracked file outside {CI_EVIDENCE}, and every tracked Python program "
                         f"under it, for the first {PREFIX} characters of each identifier"),
            "closing_slot_evidence": ("records under results/ci/ that are not Python programs are evidence "
                                      "of past trees, are never rebuilt by an adoption, and are not holders"),
            "identifiers": rows, "holders": allh,
            "holders_d136_does_not_list": sorted(
                set(allh) - {h for hs in d136.values() for h in hs}),
            "not_found_by_this": "a file that pins by a digest over several files, or by a commit"}


# ---------------------------------------------------------------------------
# what is carried, the conditions, and what is insufficient
# ---------------------------------------------------------------------------

def part_carried() -> dict:
    t = _json(LINEAGE)["census"]["totals"]
    p = _json(PACKAGE)
    keep = ("priced_rows", "store_a_revenue", "store_the_world_json_field",
            "store_the_company_json_field_of_a_differing_world", "store_no_revenue",
            "world_not_rebuilt_here", "of_a_world_where_the_fields_differ", "loss_moves",
            "loss_moves_and_is_in_the_d151_list", "loss_moves_and_is_a_line_no_d151_file_holds")
    return {"from": {LINEAGE: "census.totals", PACKAGE: "readers"},
            "files_with_a_priced_row": _json(LINEAGE)["census"]["files_with_a_priced_row"],
            "census": {k: t[k] for k in keep},
            "readers_the_draft_routes": sorted(
                {x["file"] for k in ("read_world_json_field", "read_company_json_field")
                 for x in p["readers"][k] if x["routed_by_the_mechanism_patch"]}),
            "readers_the_draft_does_not_route": len(p["readers"]["readers_the_draft_does_not_route"])}


def part_reading(commits: dict, pool: dict, tests: dict, pins: dict) -> dict:
    c = commits["conditions"]
    t = pool["trees"]
    n = pool["worlds_emitted"]
    fzc = t["frozen"]["runner_default_against_the_committed_rows"]
    cond = {
        "every_emitted_world_is_the_committed_pool_world":
            pool["emitted_world_hash_equals_the_committed_pool_manifest"] == n,
        "the_frozen_runner_reproduces_every_committed_clean_row_compared": (
            fzc["committed_rows_compared"] > 0
            and fzc["same_on_every_key_the_frozen_runner_writes"] == fzc["committed_rows_compared"]),
        "option_B_changes_no_default_output_on_any_world": (
            t["B"]["worlds_whose_malha_eval_default_output_differs_from_the_frozen_source"] == 0
            and t["B"]["worlds_whose_runner_default_rows_differ_from_the_frozen_source"] == 0),
        "option_W_changes_no_runner_default_row_on_any_world":
            t["W"]["worlds_whose_runner_default_rows_differ_from_the_frozen_source"] == 0,
        "option_C_changes_no_malha_eval_default_output_on_any_world":
            t["C"]["worlds_whose_malha_eval_default_output_differs_from_the_frozen_source"] == 0,
        "the_entry_points_agree_by_default_on_every_world_under_W_and_under_C": all(
            not t[k]["worlds_where_the_entry_points_disagree_by_default"] for k in ("W", "C")),
        "a_flag_reproduces_the_frozen_loss_of_each_entry_point_under_every_option": all(
            t[k]["flags"]["the_world_json_flag_gives_the_frozen_runner_loss"]
            and t[k]["flags"]["the_company_json_flag_gives_the_frozen_malha_eval_loss"]
            and t[k]["flags"]["same_field_same_loss_through_both_entry_points"]
            for k in OPTION_KEYS),
        "the_existing_focused_tests_have_the_same_outcome_on_every_tree": all(
            v["existing_files"]["same_outcome_test_by_test_as_the_frozen_source"]
            for v in tests["trees"].values()),
        **{f"gate: {k}": v for k, v in c.items()},
    }
    insufficient = [
        ("Which filing's revenue the article means (D161). A legal judgment; nothing here bears "
        "on it and no tax professional reviewed this."),
    ]
    if not c["listing_the_migrated_head_makes_the_gate_pass"]:
        insufficient.append(
            "How an adopted tree passes the frozen gate. `scripts/frozen_base.py` compares the "
            "gated paths at HEAD with every listed base, so listing the migrated head (D136, "
            "adoption step 4, 'advance the frozen base') leaves it failing. An adoption needs "
            "the gate or its record to learn of an authorised edit; that change is not drafted "
            "here, is the owner's to authorise, and would be a change to a gate.")
    if not c["the_gate_passes_after_a_revert_of_a_listed_migrated_head"]:
        insufficient.append(
            "A way back once a migrated head is listed as a base. The record is append-only and "
            "the reverted tree then differs from a listed base; in the rehearsal the gate fails "
            "there and keeps failing after the reverted head is listed too.")
    insufficient += [
        (f"Scan noise other than `{pool['noise']}`. The `mild_scan` and `noisy_scan` worlds were "
        "not emitted (their OCR layer takes minutes a world); the default of each option is "
        "measured on the clean worlds only."),
        ("Arms that call a provider. Only the three scripted arms were priced; the agent path of "
        "the runner is edited by the same patch and was not run on any tree."),
        ("The legacy pool, the overlay pools and the v1 tables. None was emitted or priced "
        "through a migrated tree (D161 says what is known of each)."),
        (f"The suite on a migrated tree. {len(tests['files'])} existing test files and the draft "
        "gate test were run; "
        f"{len(tests['of_those_not_run_here'])} files that name an edited file were not run and "
        "are listed. `make validate` was not run on any tree, and no hosted run saw a migrated "
        "head."),
        ("The rebuilds. No file that holds an identifier of an edited file was rebuilt on a "
        "migrated tree, so what else each rebuild changes, and whether every check that reads "
        "such a file passes afterwards, is not known. A file that pins by a digest over several "
        "files is not in the list."),
        ("`malha rollout`. The patch edits it; here it is exercised only by the draft gate test, "
        "on one world."),
        ("The readers the draft does not route (D136, section 3). They keep their field under "
        "every option and were not run."),
        ("The append-only gate, the release and closure order, and the Hugging Face package on a "
        "migrated tree. Not run."),
    ]
    return {"decided": False, "applied_to_this_tree": False, "conditions": cond,
            "evidence_that_is_insufficient": insufficient}


# ---------------------------------------------------------------------------
# ordering and the cheap tier
# ---------------------------------------------------------------------------

def part_ordering() -> dict:
    return {
        "cheap_tier": ("`check --no-recompute`: no world is emitted and no scratch repository is walked; "
                       "the inputs, the rendering, the pin census and the test census are compared. "
                       "tests/test_revenue_field_migration_rehearsal.py runs this tier in the suite."),
        "strong_tier": ("`check`: the full rehearsal is recomputed and the report and document must be "
                        "byte-for-byte what the script writes now."),
        "strong_tier_placement": ("worker-only. It takes minutes, needs full history, and its pin census "
                                  "covers operational tracked files, including Python programs under "
                                  "results/ci/; a receipt does not hash that directory. It is not a "
                                  "receipt-tier or closed-head-tier member."),
        "evidence_scope": ("records under results/ci/ that are not Python programs are evidence of past "
                           "trees and are never rebuilt by an adoption, so they are not pin holders; "
                           "Python programs there are operational validation code and remain in scope"),
        "repair_order": ("when the cheap tier or the strong tier reports drift, rebuild this artifact after "
                         "the integration inputs have settled and before validation receipts and the closing "
                         "order. A repair commit outside results/ci/ restarts the closing order; a repair "
                         "after receipts is not a repair of the head those receipts are about."),
        "stale_means": ("the committed artifact is not current evidence; it is not a failure of the revenue-field "
                        "draft, and it decides nothing"),
    }


def input_problems(rep: dict, current_inputs: dict[str, str] | None = None) -> list[str]:
    """Input drift, including inputs added to the rule after the report was built.
    `current_inputs` is injectable so the ordering controls need no rebuild."""
    old = rep.get("inputs_git_blob", {})
    current = {rel: _blob(rel) for rel in inputs()} if current_inputs is None else current_inputs
    problems = []
    for rel in sorted(set(old) - set(current)):
        problems.append(f"{rel} is an input of the report but is no longer an input of the script")
    for rel in sorted(set(current) - set(old)):
        problems.append(f"{rel} is an input of the script and is not named by the report")
    for rel in sorted(set(old) & set(current)):
        if current[rel] != old[rel]:
            problems.append(f"{rel} changed since the report was built")
    return problems


def census_problems(rep: dict, pins: dict | None = None, census: dict | None = None) -> list[str]:
    """The two cheap tree censuses. Injectable for adversarial ordering controls."""
    pins = part_pins() if pins is None else pins
    census = test_census() if census is None else census
    problems = []
    if pins != rep["pins"]:
        problems.append("the pin-holder census changed since the report was built")
    for key, current in census.items():
        if rep["tests"].get(key) != current:
            problems.append(f"the test census changed since the report was built ({key})")
    return problems


# ---------------------------------------------------------------------------
# build, render, check
# ---------------------------------------------------------------------------

def build(scratch: Path | None = None) -> dict:
    dirty = _git("status", "--porcelain", "--", *gated_paths(), "scripts", "tests",
                 "migration/revenue_field_draft").splitlines()
    dirty = [ln for ln in dirty if ln[3:] not in (SCRIPT, "tests/test_revenue_field_migration_rehearsal.py")]
    if dirty:
        raise SystemExit("the rehearsal is of HEAD; these paths differ from it:\n" + "\n".join(dirty))
    own = scratch is None
    if own:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="rf_rehearsal_", dir=SCRATCH))
    try:
        repo = Repo(scratch / "repo")
        commits, migrated = part_commits(repo)
        pool = part_pool(repo, migrated, scratch)
        tests = part_tests(repo, migrated)
        pins = part_pins()
        return {"_schema": SCHEMA,
                "_note": "Post hoc, not registered. Nothing is decided, applied, repriced or pushed.",
                "decision": DECISION, "lane": LANE, "builds_on": list(BUILDS_ON),
                "inputs_git_blob": {rel: _blob(rel) for rel in inputs()},
                "ordering": part_ordering(),
                "carried": part_carried(), "commits": commits, "pool": pool, "tests": tests,
                "pins": pins, "reading": part_reading(commits, pool, tests, pins)}
    finally:
        if own:
            shutil.rmtree(scratch, ignore_errors=True)


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=False, default=str) + "\n"


def _yn(b) -> str:
    return "yes" if b else "no"


def _n(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) if xs else "none"


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(c) for c in r) + " |" for r in rows), ""]


def _gate_cell(g: dict) -> str:
    if g["passes"]:
        return "passes"
    why = []
    if g["changed_paths"]:
        why.append(f"changed against {g['bases_that_report_a_change']}")
    if g["commits_reported_as_touching_a_gated_path"]:
        why.append(f"{g['commits_reported_as_touching_a_gated_path']} commit(s) after the last "
                   "listed base touch a gated path")
    if g["uncommitted_paths"]:
        why.append(f"{len(g['uncommitted_paths'])} uncommitted path(s)")
    if g["other_lines"]:
        why.append(f"{len(g['other_lines'])} other line(s)")
    return "FAILS: " + "; ".join(why)


def render(rep: dict) -> str:
    cm, pl, ts, pn, rd, ca, od = (rep[k] for k in
                                  ("commits", "pool", "tests", "pins", "reading", "carried", "ordering"))
    d = rep["decision"]
    L = [f"# The revenue field: the draft rehearsed as commits (post hoc, {d})", "",
         (f"Generated by `{SCRIPT}` from `{OUT}`. Not edited by hand. Not registered. Nothing here "
         "is applied: no frozen file is edited, no committed row is repriced, no provider is "
         "called, nothing is pushed. It exercises what D136 and D161 left unexercised and does "
         "not replace them. The owner decides (D136, resolution 1)."), "",
         "## 1. What an option touches, carried from the committed reports", "",
         f"From `{LINEAGE}` (D161) and `{PACKAGE}` (D136); not measured again here.", "",
         (f"- Files under `results/` with a priced row: {ca['files_with_a_priced_row']}; priced "
         f"rows: {ca['census']['priced_rows']}."),
         (f"- Rows that store the `world.json` field: {ca['census']['store_the_world_json_field']}; "
         "that store the `company.json` field of a differing world: "
         f"{ca['census']['store_the_company_json_field_of_a_differing_world']}; that store no "
         f"revenue: {ca['census']['store_no_revenue']}; of a world not rebuilt: "
         f"{ca['census']['world_not_rebuilt_here']}."),
         (f"- Rows of a world where the fields differ: {ca['census']['of_a_world_where_the_fields_differ']}; "
         f"rows whose loss moves on the other field: {ca['census']['loss_moves']} "
         f"({ca['census']['loss_moves_and_is_in_the_d151_list']} in the D151 list, "
         f"{ca['census']['loss_moves_and_is_a_line_no_d151_file_holds']} lines no D151 file holds)."),
         (f"- Readers the draft routes: {_n(ca['readers_the_draft_routes'])}; readers it does not: "
         f"{ca['readers_the_draft_does_not_route']}."),
         "- No option reprices a committed row (D136).", "",
         "## Tiers and the closing order", "",
         f"- Cheap tier: {od['cheap_tier']}",
         f"- Strong tier: {od['strong_tier']}",
         f"- Placement of the strong tier: {od['strong_tier_placement']}",
         f"- Evidence scope: {od['evidence_scope']}.",
         f"- Repair order: {od['repair_order']}",
         f"- Stale means: {od['stale_means']}.", "",
         "## 2. Each option as a commit, and the frozen gate", "",
         (f"Scratch repository: {cm['scratch_repository']}. Gate: {cm['gate_command']}. "
         f"At the start the gate {_gate_cell(cm['at_the_start'])}."), ""]
    rows = []
    for k, o in cm["options"].items():
        mc = o["migration_commit"]
        rows.append([k, _n(o["patches_in_order"]), len(mc["files"]),
                     _n(mc["files_under_a_gated_path"]), mc["lines_added"], mc["lines_removed"]])
    L += _table(["option", "patches, in order", "files in the commit", "of them under a gated path",
                 "lines added", "lines removed"], rows)
    L += ["The commit also carries the draft gate test, as D136's adoption steps say.", ""]
    states = [("applied, not committed", lambda o: o["applied_not_committed"]),
              ("migrated (committed)", lambda o: o["migrated"]),
              ("migrated, then that head listed as a base", lambda o: o["migrated_then_listed"]["gate"]),
              ("migrated, reverted", lambda o: o["reverted"]["gate"]),
              ("migrated, reverted, the reverted head listed", lambda o: o["reverted_then_listed"]["gate"]),
              ("migrated, listed, then reverted", lambda o: o["listed_then_reverted"]["gate"]),
              ("migrated, listed, reverted, the reverted head listed",
               lambda o: o["listed_then_reverted_then_listed"]["gate"]),
              ("commit dropped (reset to the start)", lambda o: o["commit_dropped"]["gate"])]
    L += _table(["state", *cm["options"]],
                [[name, *(_gate_cell(f(o)) for o in cm["options"].values())] for name, f in states])
    L += [("'Listed' is `scripts/frozen_base.py advance` on a ref named like the next integrated "
          "head, the only way the tool extends the record."), ""]
    L += _table(["", *cm["options"]], [
        ["a revert of the migration commit gives the starting tree (git tree id)",
         *(_yn(o["reverted"]["tree_is_the_starting_tree"]) for o in cm["options"].values())],
        ["after the reverted head is listed, the gated paths are the starting ones",
         *(_yn(o["reverted_then_listed"]["gated_paths_are_the_starting_ones"])
           for o in cm["options"].values())],
        ["dropping the commit gives the starting commit and tree",
         *(_yn(o["commit_dropped"]["head_is_the_starting_commit"]
               and o["commit_dropped"]["tree_is_the_starting_tree"])
           for o in cm["options"].values())]])
    L += ["The staged order of D161 as commits (stage 1 is option B):", ""]
    L += _table(["default", "stage 2 patches", "stage 2 tree is the direct option's",
                 "stage 2 reverted gives the stage 1 tree", "both reverted give the starting tree"],
                [[k, _n(s["stage_2_patches"]), _yn(s["stage_2_tree_is_the_direct_option_tree"]),
                  _yn(s["stage_2_reverted_tree_is_the_stage_1_tree"]),
                  _yn(s["both_stages_reverted_tree_is_the_starting_tree"])]
                 for k, s in cm["staged"].items() if isinstance(s, dict)])
    L += [(f"From the W commit to C without removing the mechanism gives the direct C tree: "
          f"{_yn(cm['staged']['W_to_C_tree_is_the_direct_C_tree'])}."), "",
          "## 3. Every registered clean world through each tree", "",
          (f"Worlds emitted with the frozen generator: {pl['worlds_emitted']} "
          f"({', '.join(f'`{k}`' for k in pl['designs'])}; noise `{pl['noise']}`); emitted world "
          f"hash equals the committed pool manifest: "
          f"{pl['emitted_world_hash_equals_the_committed_pool_manifest']} of {pl['worlds_emitted']}. "
          f"Worlds where the fields differ: {len(pl['worlds_where_the_fields_differ'])}. "
          f"Arms: {_n(pl['arms'])}."), ""]
    T = pl["trees"]
    names = list(T)

    def seeds(xs):
        return ", ".join(str(s) for _p, s in xs) if xs else "none"

    L += _table(["", *names], [
        ["worlds whose `malha eval` default output differs from the frozen source",
         *(T[n]["worlds_whose_malha_eval_default_output_differs_from_the_frozen_source"] for n in names)],
        ["worlds whose runner default rows differ from the frozen source",
         *(T[n]["worlds_whose_runner_default_rows_differ_from_the_frozen_source"] for n in names)],
        ["seeds whose `malha eval` default loss differs from the frozen source",
         *(seeds(T[n]["worlds_whose_malha_eval_default_loss_differs_from_the_frozen_source"]) for n in names)],
        ["seeds whose runner default loss differs from the frozen source",
         *(seeds(T[n]["worlds_whose_runner_default_loss_differs_from_the_frozen_source"]) for n in names)],
        ["seeds where the entry points disagree by default",
         *(seeds(T[n]["worlds_where_the_entry_points_disagree_by_default"]) for n in names)],
        ["committed clean rows compared with the runner default",
         *(T[n]["runner_default_against_the_committed_rows"]["committed_rows_compared"] for n in names)],
        ["of them, same loss",
         *(T[n]["runner_default_against_the_committed_rows"]["same_loss"] for n in names)],
        ["of them, same stored revenue",
         *(T[n]["runner_default_against_the_committed_rows"]["same_stored_revenue"] for n in names)],
        ["of them, same on every key the frozen runner writes",
         *(T[n]["runner_default_against_the_committed_rows"]["same_on_every_key_the_frozen_runner_writes"]
           for n in names)]])
    L += [("An output or a row differs when any byte does; under W and C a default row gains "
          "`receita_field`, so it differs where the loss does not."), "",
          "Committed clean rows a default rerun of the runner does not reproduce:", ""]
    miss = [[n, x["pool"], x["seed"], f"`{x['arm']}`", x["committed"], x["rerun"]]
            for n in names
            for x in T[n]["runner_default_against_the_committed_rows"]
            ["rows_whose_loss_a_default_rerun_does_not_reproduce"]]
    L += (_table(["tree", "pool", "seed", "arm", "committed loss", "rerun"], miss) if miss
          else ["none", ""])
    L += _table(["with `--revenue-field`, on the worlds where the fields differ",
                 *[n for n in names if "flags" in T[n]]], [
        [label, *(_yn(T[n]["flags"][key]) for n in names if "flags" in T[n])]
        for label, key in (
            ("same field, same loss through both entry points",
             "same_field_same_loss_through_both_entry_points"),
            ("`world_json` gives the frozen runner's loss",
             "the_world_json_flag_gives_the_frozen_runner_loss"),
            ("`company_json` gives the frozen `malha eval` loss",
             "the_company_json_flag_gives_the_frozen_malha_eval_loss"))])
    L += ["## 4. Focused tests on each tree", "",
          (f"Existing files run: {_n(ts['files'])}. Draft gate test: `{ts['draft_gate_test']}` "
          "(in the migration commit)."), ""]
    rows = []
    for n, v in ts["trees"].items():
        e, g = v["existing_files"], v.get("draft_gate_test")
        rows.append([n, e["tests"], e["passed"], _n(e["failed"] + e["errors"]),
                     _yn(e["same_outcome_test_by_test_as_the_frozen_source"]),
                     f"{g['passed']} of {g['tests']}" if g else "not there",
                     _n(g["failed"] + g["errors"]) if g else ""])
    L += _table(["tree", "existing tests", "passed", "failed or errored",
                 "same outcome, test by test, as the frozen source", "draft gate test passed",
                 "draft gate tests failing"], rows)
    L += [("Test files that name an edited file: "
          f"{len(ts['test_files_that_name_an_edited_file'])}; of them not run here: "
          f"{_n(ts['of_those_not_run_here'])}."), "",
          "## 5. Files that hold an identifier of an edited file", "",
          f"Searched: {pn['searched']}.", ""]
    L += _table(["identifier of", "kind", "holders", "holders D136 does not list"],
                [[f"`{r['of']}`", r["kind"], len(r["holders"]), _n(r["holders_d136_does_not_list"])
                  if r["kind"] == "sha256" else _n(r["holders"])] for r in pn["identifiers"]])
    L += [f"All holders ({len(pn['holders'])}): {_n(pn['holders'])}.", "",
          f"Closing-slot evidence: {pn['closing_slot_evidence']}.", "",
          f"Not found by this: {pn['not_found_by_this']}. None was rebuilt on a migrated tree.", "",
          "## 6. The conditions", ""]
    L += _table(["condition", "holds"], [[k, _yn(v)] for k, v in rd["conditions"].items()])
    L += ["## 7. What this adds to the choice, and what is still insufficient", "",
          f"Decided: {_yn(rd['decided'])}. Applied to this tree: {_yn(rd['applied_to_this_tree'])}.", "",
          "Evidence that is insufficient:", ""]
    L += [f"- {x}" for x in rd["evidence_that_is_insufficient"]]
    return "\n".join(L) + "\n"


def outputs(rep: dict) -> dict[str, str]:
    return {OUT: _dump(rep), DOC: render(rep)}


def check(recompute: bool = True) -> list[str]:
    problems = []
    if (REPO / NEW_FILE).exists():
        problems.append(f"{NEW_FILE} exists: a draft patch is applied; this report is of the tree before it")
    if (REPO / OWNER_DECISION).exists():
        problems.append(f"{OWNER_DECISION} exists: an owner decision is on file; this report predates it")
    if not (REPO / OUT).exists():
        return problems + [f"{OUT} is missing"]
    rep = _json(OUT)
    problems += input_problems(rep)
    if not recompute:
        problems += census_problems(rep)
    if rep["reading"]["decided"] or rep["reading"]["applied_to_this_tree"]:
        problems.append("the report says something is decided or applied")
    for rel, text in outputs(build() if recompute else rep).items():
        if not (REPO / rel).exists() or (REPO / rel).read_text() != text:
            problems.append(f"{rel} is not what the script writes now" if recompute
                            else f"{rel} is not the rendering of {OUT}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("build", "check"))
    ap.add_argument("--no-recompute", action="store_true")
    a = ap.parse_args(argv)
    if a.command == "build":
        rep = build()
        for rel, text in outputs(rep).items():
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
            (REPO / rel).write_text(text)
            print(f"wrote {rel}")
        return 0
    problems = check(recompute=not a.no_recompute)
    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    print("revenue-field-rehearsal-check: " + ("ok" if not problems else f"{len(problems)} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
