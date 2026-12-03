"""Which tests a clone skips is a function of what the clone fetched; this replays it (D158).

scripts/skip_reconciliation.py (D127, D147) puts each recorded skip under a declared cause
and reconciles the receipts of one content hash against each other. Two things it leaves
open are closed here.

  REACH    A receipt's skip is matched to a declared site by file and reason text. Here
           each declared site is followed through the test file (fixture arguments,
           decorators, names a function loads) to the tests it can skip. A site that
           reaches no test is a dead declaration; a recorded skip of a test its site does
           not reach is not explained by that site.
  REPLAY   The receipts say a fresh clone made on the closing machine skipped tests a
           hosted job did not. The independent verifier's run (an ordinary clone) skipped
           none and left no receipt. `replay` builds each kind of clone from the objects
           of this repository, asks each one whether the git objects the skipping tests
           need are there, runs exactly the tests the sites of the replayed cause reach, and records
           what was skipped. Nothing is typed: the record is what git and pytest returned.

The three profiles, each made the way its original is made:

  commit_base_tags   scripts/fresh_clone_receipt.py `make_clone`, called as is: the commit,
                     the frozen base and the tags. The local receipt's clone.
  hosted_checkout    what actions/checkout does with `fetch-depth: 0`: every branch of the
                     remote under refs/remotes/origin/, the tags, a detached checkout.
  plain_clone        `git clone` of the remote, then a checkout of the commit. The clone an
                     outside reader (the verifier) makes.

"The remote" is a stand-in built in a scratch directory from the branches this clone last
fetched from its remote (refs/remotes/origin/*) and its tags; the network is not read.

    uv run python scripts/skip_profile.py replay --commit SHA   # write the record and its rendering
    uv run python scripts/skip_profile.py --check               # the gate (make skip-profile-check)
    uv run python scripts/skip_profile.py reach                 # every site with the tests it reaches
    uv run python scripts/skip_profile.py predict --commit SHA  # the prediction alone, printed

`--check` runs no test and builds no clone. It fails when a declared site reaches no test,
when a recorded skip of any receipt under results/ci/ is a test its site does not reach,
when a record's replayed skips are not the predicted ones, when a profile's object probe
contradicts its skips, when a receipt run on the replayed commit skipped another set of
the replayed tests than its profile did, when the prediction recomputed from git differs
from the recorded one, or when the rendering is stale.

The rendering lists the archived receipts (results/ci/<wave>/) and never the top-level
slot (D166). The closing order rewrites the slot after the receipts of a head are written,
so a committed file that listed the slot was stale at the head the order pushed, and the
suite failed there. `--check` still reads the slot: a slot receipt run on a replayed
commit is held to the record like any other; it is only not a row of the file.

No receipt, test or frozen file is changed. The records are under results/ci/, which the
content hash leaves out, and are about the commit they name, never about HEAD.
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D158"
SLOT_DECISION = "D166"      # the rendering lists no receipt of the top-level slot
SCHEMA = "malha-skip-profile-replay/1"
OUT_DIR = "results/ci/skip_profile"
RENDERING = f"{OUT_DIR}/README.md"
REPLAY_AXIS = "clone"
# the causes with a rule in `predict`; the replay runs the tests their sites reach and no other.
# The other clone-axis causes (history_absent, tag_absent) have no rule here, no receipt of the
# replayed commit records them, and their tests include rebuilds that are not this script's to run
REPLAY_CAUSES = ("closure_object_not_fetched",)
# receipt profile (skip_reconciliation.clone_of) -> the replayed profile that stands for it
RECEIPT_PROFILE = {"local_fresh_clone": "commit_base_tags", "hosted": "hosted_checkout"}
PROFILES = {
    "commit_base_tags": {
        "made_by": "`scripts/fresh_clone_receipt.py` `make_clone`, called as is: `git init`, then one "
                   "fetch of the commit, of the frozen base and of `refs/tags/*`",
        "stands_for": "the clone the local receipt was written in",
    },
    "hosted_checkout": {
        "made_by": "`git init`, then one fetch of `+refs/heads/*:refs/remotes/origin/*` and of "
                   "`refs/tags/*`, then a detached checkout of the commit",
        "stands_for": "`actions/checkout` with `fetch-depth: 0`, the checkout of the hosted jobs",
    },
    "plain_clone": {
        "made_by": "`git clone` of the remote, then a detached checkout of the commit",
        "stands_for": "the clone an outside reader makes; the independent verifier's run, which left no receipt",
    },
}
SCRUBBED_ENV = ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "GIT_DIR", "GIT_WORK_TREE")


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load("_skip_profile_reconciliation", "scripts/skip_reconciliation.py")


def git(*args: str, cwd: Path = ROOT, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip() if p.returncode == 0 else ""


def git_rc(*args: str, cwd: Path = ROOT) -> int:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False).returncode


def has_commit(sha: str, cwd: Path = ROOT) -> bool:
    return bool(sha) and git_rc("cat-file", "-e", f"{sha}^{{commit}}", cwd=cwd) == 0


# ------------------------------------------------------------------ reach
def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _is_autouse(fn: ast.AST) -> bool:
    return any(isinstance(d, ast.Call) and any(k.arg == "autouse" and isinstance(k.value, ast.Constant)
                                               and k.value.value is True for k in d.keywords)
               for d in fn.decorator_list)


def reach_in_source(source: str) -> dict:
    """For one test file: which module-level names each test depends on, transitively.

    A test depends on a name when it is one of its arguments (a fixture), is in one of its
    decorators (a marker), or is loaded anywhere in its body (a helper); and on whatever
    those depend on. `pytestmark` and autouse fixtures apply to every test. This is the
    set of tests a skip raised under that name can stop, not the set it does stop.
    Tests inside classes are not modelled and are listed."""
    tree = ast.parse(source)
    uses: dict[str, set[str]] = {}
    owner: dict[str, str] = {}          # a nested function -> the module-level name holding it
    tests, in_classes, every = [], [], set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            args = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}
            uses[node.name] = (args | _names(node)) - {node.name}
            for inner in ast.walk(node):
                if inner is not node and isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    owner.setdefault(inner.name, node.name)
            if node.name.startswith("test"):
                tests.append(node.name)
            elif _is_autouse(node):
                every.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    uses[t.id] = uses.get(t.id, set()) | (_names(node.value) - {t.id})
                    if t.id == "pytestmark":
                        every.add(t.id)
        elif isinstance(node, ast.ClassDef):
            in_classes += [f"{node.name}::{x.name}" for x in node.body
                           if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name.startswith("test")]
    closure: dict[str, set[str]] = {}
    for t in tests:
        seen, todo = set(), [t, *sorted(every)]
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            todo += sorted(uses.get(n, ()))
        closure[t] = seen
    return {"tests": tests, "closure": closure, "owner": owner, "tests_in_classes": in_classes}


def reach_of(model: dict, scope: str) -> list[str]:
    """The tests of the file a skip raised in `scope` can stop."""
    name = model["owner"].get(scope, scope) if scope not in model["closure"] else scope
    return sorted(t for t, deps in model["closure"].items() if name in deps)


def _source_at(commit: str | None, rel: str, root: Path = ROOT) -> str | None:
    if commit is None:
        f = root / rel
        return f.read_text() if f.is_file() else None
    p = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=root, capture_output=True, check=False)
    return p.stdout.decode() if p.returncode == 0 else None


def site_reach(commit: str | None = None, root: Path = ROOT, sites=None) -> list[dict]:
    """Every declared site with the tests it reaches, in the tree (commit None) or at a commit."""
    out, models = [], {}
    for file, scope, reason, cause in (S.SITES if sites is None else sites):
        if file not in models:
            src = _source_at(commit, file, root)
            models[file] = reach_in_source(src) if src is not None else None
        m = models[file]
        out.append({"file": file, "scope": scope, "reason": reason, "cause": cause,
                    "axis": S.CAUSES[cause]["axis"], "file_present": m is not None,
                    "tests": reach_of(m, scope) if m else []})
    return out


def test_id(file: str, name: str) -> str:
    return f"{file[:-3].replace('/', '.')}::{name}"


def reach_problems(root: Path = ROOT) -> list[str]:
    out = [f"{r['file']}: the declared site `{r['scope']}` ({r['cause']}) reaches no test of the file"
           for r in site_reach(None, root) if r["file_present"] and not r["tests"]]
    return out


def receipt_reach_problems(receipts: list[dict], root: Path = ROOT) -> tuple[list[str], dict]:
    """Each recorded skip must be a test its declared site reaches, in the test file of the
    commit the receipt ran on. Undecidable where that commit is not in the clone."""
    bad, stats, cache = [], {"skips": 0, "reached": 0, "commit_not_here": 0}, {}
    for r in receipts:
        for s in r["skipped"]:
            stats["skips"] += 1
            if not s["cause"]:
                continue                      # skip_reconciliation reports the undeclared skip
            if not has_commit(r["commit"], root):
                stats["commit_not_here"] += 1
                continue
            module, _, name = s["test"].partition("::")
            file = module.replace(".", "/") + ".py"
            key = (r["commit"], file)
            if key not in cache:
                src = _source_at(r["commit"], file, root)
                cache[key] = reach_in_source(src) if src is not None else None
            m = cache[key]
            fn = name.split("[")[0]
            if m is not None and any(fn in reach_of(m, scope) for scope in s["sites"]):
                stats["reached"] += 1
            else:
                bad.append(f"{r['file']}: `{s['test']}` is recorded as skipped under {s['cause']}, but no "
                           f"site declared for that reason ({', '.join(s['sites'])}) reaches it at "
                           f"`{r['commit'][:12]}`")
    return bad, stats


# ------------------------------------------------------------------ prediction from git
def closure_holders(commit: str, root: Path = ROOT) -> dict | None:
    """The commits that hold the files the `closure_object_not_fetched` tests need, as the
    closure committed at `commit` names them. None when that commit has no such file."""
    p = subprocess.run(["git", "show", f"{commit}:{S.CLOSURE}"], cwd=root, capture_output=True, check=False)
    if p.returncode != 0:
        return None
    c = json.loads(p.stdout)
    refused = sorted({f["blob"] for f in c["gate_scan"]["file_findings"]})
    blobs = [c["blobs"][b] for b in refused]
    return {"blobs": refused,
            "in_tree_or_embedded": any(b.get("in_tree_at_export") or b.get("embedded") for b in blobs),
            "holding_commits": sorted({(b.get("public_locator") or {}).get("commit") or "" for b in blobs}),
            "public_refs": sorted({r for b in blobs for r in (b.get("public_locator") or {}).get("refs", [])})}


def remote_view(root: Path = ROOT) -> dict:
    """The branches this clone last fetched from its remote and its tags: what stands for the remote."""
    heads = {}
    for line in git("for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes/origin", cwd=root).splitlines():
        ref, sha = line.split()
        name = ref[len("refs/remotes/origin/"):]
        if name != "HEAD":
            heads[name] = sha
    tags = {}
    for line in git("for-each-ref", "--format=%(refname:short) %(objectname) %(*objectname)", "refs/tags",
                    cwd=root).splitlines():
        parts = line.split()
        tags[parts[0]] = parts[2] if len(parts) > 2 else parts[1]      # the commit a tag peels to
    listing = "".join(f"{k} {v}\n" for k, v in sorted(heads.items())) + \
              "".join(f"tag {k} {v}\n" for k, v in sorted(tags.items()))
    return {"heads": heads, "tags": tags, "digest": S.sha256(listing.encode())}


def profile_tips(profile: str, commit: str, base: str | None, view: dict) -> list[str]:
    tips = {commit, *view["tags"].values()}
    if profile == "commit_base_tags":
        tips |= {base} if base else set()
    else:
        tips |= set(view["heads"].values())
    return sorted(tips)


def predict(commit: str, base: str | None, view: dict, root: Path = ROOT) -> dict:
    """Per profile, whether each cause of the replayed axis is active, from ancestry alone.
    `None` is not decided here: the declared cause has no rule, and the replay measures it."""
    hold = closure_holders(commit, root)
    out = {}
    for profile in PROFILES:
        tips = profile_tips(profile, commit, base, view)
        if not all(has_commit(t, root) for t in tips):
            out[profile] = {"decidable": False, "closure_object_not_fetched": None}
            continue
        anc = set(git("rev-list", *tips, cwd=root).split())
        if hold is None or hold["in_tree_or_embedded"] or not all(hold["holding_commits"]):
            active = None if hold is None or not all(hold["holding_commits"]) else False
        else:
            active = not all(h in anc for h in hold["holding_commits"])
        out[profile] = {"decidable": True, "tips": len(tips), "closure_object_not_fetched": active}
    return {"closure": hold, "profiles": out}


def predicted_skips(reach: list[dict], pred: dict, profile: str) -> dict:
    """skip: tests reached by a site whose cause is predicted active. undecided: tests reached
    only by sites of causes with no rule. Every other selected test is predicted to run."""
    active = {c for c, v in pred["profiles"][profile].items() if v is True}
    decided = {c for c, v in pred["profiles"][profile].items() if isinstance(v, bool)}
    skip, undecided = set(), set()
    for r in reach:
        if r["cause"] not in REPLAY_CAUSES:
            continue
        ids = {test_id(r["file"], t) for t in r["tests"]}
        if r["cause"] in active:
            skip |= ids
        elif r["cause"] not in decided:
            undecided |= ids
    return {"skip": sorted(skip), "undecided": sorted(undecided - skip)}


# ------------------------------------------------------------------ replay
def build_remote(standin: Path, root: Path = ROOT) -> None:
    """A bare repository whose branches are the ones `root` holds for its remote, with its tags."""
    src = "file://" + git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=root)
    git("init", "-q", "--bare", str(standin))
    git("-c", "protocol.file.allow=always", "fetch", "-q", src,
        "+refs/remotes/origin/*:refs/heads/*", "^refs/remotes/origin/HEAD",
        "+refs/tags/*:refs/tags/*", cwd=standin)
    main = "refs/heads/main" if git_rc("rev-parse", "-q", "--verify", "refs/heads/main", cwd=standin) == 0 else None
    if main:
        git("symbolic-ref", "HEAD", main, cwd=standin)


def make_profile(profile: str, clone: Path, standin: Path, commit: str, base: str | None) -> None:
    url = "file://" + str(standin)
    if profile == "commit_base_tags":
        F = _load("_skip_profile_fresh_clone", "scripts/fresh_clone_receipt.py")
        F.make_clone(clone, commit, base, None, source=standin)
    elif profile == "hosted_checkout":
        git("init", "-q", str(clone))
        git("remote", "add", "origin", url, cwd=clone)
        git("-c", "protocol.file.allow=always", "fetch", "-q", "--no-tags", "--prune", "origin",
            "+refs/heads/*:refs/remotes/origin/*", "+refs/tags/*:refs/tags/*", cwd=clone)
        git("checkout", "-q", "--detach", commit, cwd=clone)
    elif profile == "plain_clone":
        git("-c", "protocol.file.allow=always", "clone", "-q", "--no-local", url, str(clone))
        git("checkout", "-q", "--detach", commit, cwd=clone)
    else:
        raise ValueError(profile)


def probe(clone: Path, hold: dict | None) -> dict:
    """What the clone holds, asked of git in the clone."""
    out = {"refs": len(git("for-each-ref", "--format=%(refname)", cwd=clone).splitlines()),
           "shallow": git("rev-parse", "--is-shallow-repository", cwd=clone) == "true",
           "tracked_files": len(git("ls-files", cwd=clone).splitlines()),
           "clean_after_checkout": git("status", "--porcelain", "--untracked-files=all", cwd=clone) == ""}
    if hold is not None:
        present = [b for b in hold["blobs"] if git_rc("cat-file", "-e", b, cwd=clone) == 0]
        out["closure_files_in_object_store"] = len(present)
        out["closure_files_needed"] = len(hold["blobs"])
        out["holding_commits_present"] = all(has_commit(h, clone) for h in hold["holding_commits"])
    return out


def run_tests(clone: Path, node_ids: list[str], python: str, tmp: Path) -> dict:
    """One pytest process on exactly `node_ids`, in the clone, importing the clone's src/."""
    V = _load("_skip_profile_ci_validate", "scripts/ci_validate.py")
    junit = tmp / "junit.xml"
    env = {k: v for k, v in os.environ.items() if k not in SCRUBBED_ENV}
    env.update({"PYTHONPATH": str(clone / "src"), "TMPDIR": str(tmp), "PYTHONDONTWRITEBYTECODE": "1"})
    p = subprocess.run([python, "-m", "pytest", "-p", "no:cacheprovider", f"--junitxml={junit}", *node_ids],
                       cwd=clone, env=env, capture_output=True, text=True, check=False)
    (tmp / "pytest.log").write_text(p.stdout + p.stderr)
    if not junit.is_file():
        return {"exit_code": p.returncode, "junit_written": False}
    t = V.parse_junit(junit)
    return {"exit_code": p.returncode, "junit_written": True, "collected": t["collected"],
            "passed": t["passed"], "failed": t["failed"], "errors": t["errors"], "skipped": t["skipped"],
            "clean_after_tests": git("status", "--porcelain", "--untracked-files=all", cwd=clone) == ""}


def frozen_base_at(commit: str, root: Path = ROOT) -> str | None:
    """The last base of the list committed at `commit`: what the receipts of that commit name."""
    p = subprocess.run(["git", "show", f"{commit}:results/provenance/frozen_bases.json"], cwd=root,
                       capture_output=True, check=False)
    if p.returncode != 0:
        return None
    bases = json.loads(p.stdout).get("bases") or []
    return bases[-1].get("commit") if bases else None


def tool_versions(python: str) -> dict:
    def v(*cmd):
        p = subprocess.run(list(cmd), capture_output=True, text=True, check=False)
        return (p.stdout or p.stderr).strip().splitlines()[0] if p.returncode == 0 else None
    return {"python": v(python, "--version"), "pytest": v(python, "-m", "pytest", "--version"),
            "git": v("git", "--version"), "platform": platform.system()}


def replay(commit: str, base: str | None, python: str, workdir: Path | None, root: Path = ROOT,
           sites=None, keep: bool = False) -> dict:
    commit = git("rev-parse", f"{commit}^{{commit}}", cwd=root)
    base = git("rev-parse", f"{base}^{{commit}}", cwd=root) if base else frozen_base_at(commit, root)
    view = remote_view(root)
    reach = site_reach(commit, root, sites)
    selected = sorted({(r["file"], t) for r in reach if r["cause"] in REPLAY_CAUSES for t in r["tests"]})
    node_ids = [f"{f}::{t}" for f, t in selected]
    pred = predict(commit, base, view, root)
    work = Path(tempfile.mkdtemp(prefix="skip-profile-", dir=workdir))
    profiles = {}
    try:
        standin = work / "remote.git"
        build_remote(standin, root)
        pushed = bool(git("branch", "--contains", commit, "--format=%(refname:short)", cwd=standin))
        for name in PROFILES:
            if name != "commit_base_tags" and not pushed:
                profiles[name] = {"made": False, "why": "no branch of the remote reaches the commit"}
                continue
            clone, tmp = work / name / "malha", work / name / "tmp"
            tmp.mkdir(parents=True)
            print(f"== {name}: clone, probe, {len(node_ids)} tests", flush=True)
            make_profile(name, clone, standin, commit, base)
            profiles[name] = {"made": True, "probe": probe(clone, pred["closure"]),
                              "predicted": predicted_skips(reach, pred, name),
                              "tests": run_tests(clone, node_ids, python, tmp)}
    finally:
        if keep:
            print(f"clones and logs kept in {work}", flush=True)
        else:
            shutil.rmtree(work, ignore_errors=True)
    hold = pred["closure"]
    return {
        "schema": SCHEMA, "decision": DECISION,
        "what": ("three kinds of clone of one commit, built from this repository's objects by "
                 "scripts/skip_profile.py; in each, what git holds and which of the tests reached by a "
                 "skip site of the replayed causes were skipped; about the commit named here, not about HEAD"),
        "commit": commit,
        "content_tree_sha256": _load("_skip_profile_ci_validate", "scripts/ci_validate.py").content_tree_sha256(commit)
        if root == ROOT else None,
        "frozen_base_commit": base,
        "remote_stand_in": {
            "what": "the branches this clone last fetched from its remote and its tags; the network was not read",
            "branches": len(view["heads"]), "tags": sorted(view["tags"]), "digest_sha256": view["digest"],
            "public_refs_the_closure_names": {r: view["heads"].get(r) for r in (hold or {}).get("public_refs", [])},
        },
        "closure": hold,
        "replayed_axis": REPLAY_AXIS, "replayed_causes": list(REPLAY_CAUSES),
        "clone_axis_sites_not_replayed": sum(1 for r in reach if r["axis"] == REPLAY_AXIS
                                             and r["cause"] not in REPLAY_CAUSES),
        "sites": [r for r in reach if r["cause"] in REPLAY_CAUSES],
        "selected_tests": [test_id(f, t) for f, t in selected],
        "prediction": pred["profiles"],
        "profile_definitions": PROFILES,
        "profiles": profiles,
        "tools": tool_versions(python),
        "limits": [
            ("Only the tests reached by a site of the replayed causes were run: this is not a validation run "
            "and says nothing about the other tests, those of the other clone-axis causes included."),
            ("The interpreter is the one the replay was given, not the locked one of the receipts; a skip "
            "under the clone axis does not depend on it, a pass or a failure may."),
            ("The stand-in remote has the branches of the last fetch. A branch deleted from or added to the "
            "remote since is not seen."),
        ],
    }


# ------------------------------------------------------------------ the gate
def record_paths(root: Path = ROOT) -> list[Path]:
    return sorted((root / OUT_DIR).glob("replay_*.json"))


def all_receipts(root: Path = ROOT) -> list[dict]:
    """Every receipt under results/ci/, the top-level slot included: what the gate reads."""
    return [S.load_receipt(p, root) for p in S.archived_receipts(root) + S.slot_receipts(root)]


def rendered_receipts(root: Path = ROOT) -> list[dict]:
    """The receipts the rendering lists: the archived ones, never the top-level slot (D166).

    The slot is rewritten by the closing order (the receipts of the head being closed, then
    `commit_receipts`), after the receipts of that head were written. A committed file that
    lists the slot is therefore stale at the head the order pushes, with no step left to
    render it and no receipt that ran the test that says so. An archive directory is written
    once, in a source commit, before any receipt of the head that holds it."""
    return [S.load_receipt(p, root) for p in S.archived_receipts(root)]


def record_problems(rec: dict, receipts: list[dict], root: Path = ROOT, recompute: bool = True) -> list[str]:
    """Internal consistency of one record, then the record against the receipts run on its
    commit (pass `all_receipts`: the slot is held too), then (where the commit is in the clone) against what git says today."""
    bad: list[str] = []
    tag = f"replay of {str(rec.get('commit'))[:12]}"
    if rec.get("schema") != SCHEMA:
        return [f"{tag}: schema is not {SCHEMA}"]
    selected = set(rec["selected_tests"])
    if selected != {test_id(s["file"], t) for s in rec["sites"] for t in s["tests"]}:
        bad.append(f"{tag}: the selected tests are not the tests its sites reach")
    if set(rec["profiles"]) != set(PROFILES):
        bad.append(f"{tag}: profiles are not {', '.join(PROFILES)}")
    observed: dict[str, dict[str, str]] = {}
    for name, p in rec["profiles"].items():
        if not p.get("made"):
            bad.append(f"{tag}, {name}: the clone was not made ({p.get('why')})")
            continue
        t, pr = p["tests"], p["probe"]
        if not t.get("junit_written"):
            bad.append(f"{tag}, {name}: pytest wrote no result file (exit {t.get('exit_code')})")
            continue
        if t["failed"] or t["errors"] or t["exit_code"] != 0:
            bad.append(f"{tag}, {name}: {len(t['failed'])} failed, {len(t['errors'])} errors, exit {t['exit_code']}")
        if t["collected"] != len(selected) or t["passed"] + len(t["skipped"]) + len(t["failed"]) + len(t["errors"]) \
                != t["collected"]:
            bad.append(f"{tag}, {name}: collected {t['collected']} tests, selected {len(selected)}")
        if not (pr["clean_after_checkout"] and t.get("clean_after_tests")) or pr["shallow"]:
            bad.append(f"{tag}, {name}: the clone was shallow or not clean")
        got = {s["test"].split("[")[0]: s["reason"] for s in t["skipped"]}
        observed[name] = got
        want, undecided = set(p["predicted"]["skip"]), set(p["predicted"]["undecided"])
        if not want <= set(got):
            bad.append(f"{tag}, {name}: predicted to skip and ran: {', '.join(sorted(want - set(got)))}")
        if set(got) - want - undecided:
            bad.append(f"{tag}, {name}: skipped and predicted to run: {', '.join(sorted(set(got) - want - undecided))}")
        cls = {k: S.classify(k, v) for k, v in got.items()}
        if any(c["cause"] not in REPLAY_CAUSES for c in cls.values()):
            bad.append(f"{tag}, {name}: a replayed skip is not under a replayed cause")
        active = rec["prediction"][name].get("closure_object_not_fetched")
        if "closure_files_needed" in pr:
            absent = pr["closure_files_in_object_store"] < pr["closure_files_needed"]
            says = any(c["cause"] == "closure_object_not_fetched" for c in cls.values())
            if absent != says or (active is not None and active != absent):
                bad.append(f"{tag}, {name}: the object store holds {pr['closure_files_in_object_store']} of "
                           f"{pr['closure_files_needed']} closure files, the prediction says "
                           f"{'absent' if active else 'present'}, and the tests "
                           f"{'skipped' if says else 'did not skip'} for it")
    # the receipts run on the replayed commit, wherever they are filed
    matched = {}
    for r in receipts:
        if r["commit"] != rec["commit"] or not r["tests_recorded"]:
            continue
        name = RECEIPT_PROFILE.get(r["clone"]["profile"])
        if name not in observed:
            continue
        matched.setdefault(name, []).append(r["file"])
        theirs = {s["test"].split("[")[0]: s["reason"] for s in r["skipped"]}
        inside = {k: v for k, v in theirs.items() if k in selected}
        if inside != observed[name]:
            bad.append(f"{tag}: `{r['file']}` ({r['clone']['profile']}) skipped "
                       f"{len(inside)} of the replayed tests, the profile {name} skipped {len(observed[name])}, "
                       "or the reasons differ")
        outside = sorted(s["test"] for s in r["skipped"] if s["test"].split("[")[0] not in selected
                         and s["axis"] == REPLAY_AXIS)
        if outside:
            bad.append(f"{tag}: `{r['file']}` records a {REPLAY_AXIS}-axis skip the replay did not select: "
                       + ", ".join(outside))
    if recompute and has_commit(rec["commit"], root):
        reach = [r for r in site_reach(rec["commit"], root) if r["cause"] in REPLAY_CAUSES]
        if reach != rec["sites"]:
            bad.append(f"{tag}: the declared sites reach other tests at that commit than the record lists")
        if closure_holders(rec["commit"], root) != rec["closure"]:
            bad.append(f"{tag}: the closure at that commit names other files or holders than the record")
    return bad


def receipts_of(rec: dict, receipts: list[dict]) -> list[dict]:
    return [r for r in receipts if r["commit"] == rec["commit"] and r["tests_recorded"]]


def render(records: list[dict], receipts: list[dict]) -> str:
    """The rendering for `receipts`. The committed file is `render(records, rendered_receipts())`;
    given the slot's receipts too, this lists them, which is what went stale (D166)."""
    L = ["# Skips by kind of clone, replayed (generated)", "",
         (f"Generated by `scripts/skip_profile.py` ({DECISION}) from the `replay_*.json` files beside it and "
          "from the archived receipts under `results/ci/<wave>/`; `--check` re-renders it. No figure below is "
          "typed. Each record is about the commit it names, not about HEAD. The receipts of the top-level "
          f"slot `results/ci/` are not listed ({SLOT_DECISION})."), "",
         "## The kinds of clone", "", "| profile | how it is made | what it stands for |", "|---|---|---|"]
    L += [f"| `{n}` | {v['made_by']} | {v['stands_for']} |" for n, v in PROFILES.items()]
    for rec in records:
        hold, rs = rec["closure"], receipts_of(rec, receipts)
        L += ["", f"## Commit `{rec['commit'][:12]}`", "",
              (f"Frozen base `{str(rec['frozen_base_commit'])[:12]}`. The remote is stood in for by "
               f"{rec['remote_stand_in']['branches']} branches and {len(rec['remote_stand_in']['tags'])} tags "
               "of the last fetch; the network was not read. "
               f"{len(rec['sites'])} declared skip sites are under "
               f"{', '.join('`' + c + '`' for c in rec['replayed_causes'])} (axis `{rec['replayed_axis']}`) and "
               f"reach {len(rec['selected_tests'])} tests; only those tests were run. "
               f"{rec['clone_axis_sites_not_replayed']} other sites of that axis were not replayed."), ""]
        if hold:
            refs = ", ".join(f"`{r}`" for r in hold["public_refs"]) or "none"
            L += [(f"The closure committed there needs {len(hold['blobs'])} files that are not in the tree; "
                   f"they are in commit {', '.join('`' + h[:12] + '`' for h in hold['holding_commits'])}, "
                   f"which the closure places on the public ref {refs}."), ""]
        L += [("| profile | closure files in the object store | predicted: holding commit fetched | tests run | "
              "passed | skipped | failed | skips equal the prediction |"), "|---|---|---|---|---|---|---|---|"]
        for n in PROFILES:
            p = rec["profiles"][n]
            if not p.get("made") or not p["tests"].get("junit_written"):
                L.append(f"| `{n}` | not made | | | | | | |")
                continue
            t, pr = p["tests"], p["probe"]
            act = rec["prediction"][n].get("closure_object_not_fetched")
            got = {s["test"].split("[")[0] for s in t["skipped"]}
            eq = set(p["predicted"]["skip"]) <= got and not (got - set(p["predicted"]["skip"])
                                                               - set(p["predicted"]["undecided"]))
            L.append(f"| `{n}` | {pr.get('closure_files_in_object_store', 'n/a')} of "
                     f"{pr.get('closure_files_needed', 'n/a')} | "
                     f"{ {True: 'no', False: 'yes', None: 'not decided'}[act]} | {t['collected']} | {t['passed']} | "
                     f"{len(t['skipped'])} | {len(t['failed']) + len(t['errors'])} | {'yes' if eq else 'NO'} |")
        L += ["", "Archived receipts run on this commit, against the profile that stands for their clone:", "",
              "| receipt | runner | clone | skipped in all | of the replayed tests | profile | profile skipped | same tests and reasons |",
              "|---|---|---|---|---|---|---|---|"]
        sel = set(rec["selected_tests"])
        for r in sorted(rs, key=lambda r: r["file"]):
            n = RECEIPT_PROFILE.get(r["clone"]["profile"])
            theirs = {s["test"].split("[")[0]: s["reason"] for s in r["skipped"] if s["test"].split("[")[0] in sel}
            p = rec["profiles"].get(n) if n else None
            if not p or not p.get("made") or not p["tests"].get("junit_written"):
                L.append(f"| `{r['file']}` | {r['runner']} | `{r['clone']['profile']}` | {r['n_skipped']} | "
                         f"{len(theirs)} | none | | not compared |")
                continue
            ours = {s["test"].split("[")[0]: s["reason"] for s in p["tests"]["skipped"]}
            L.append(f"| `{r['file']}` | {r['runner']} | `{r['clone']['profile']}` | {r['n_skipped']} | "
                     f"{len(theirs)} | `{n}` | {len(ours)} | {'yes' if theirs == ours else 'NO'} |")
        if not rs:
            L.append("| none archived in this tree | | | | | | | |")
        skipped = sorted({(s["test"], s["reason"], n) for n in PROFILES if rec["profiles"][n].get("made")
                          and rec["profiles"][n]["tests"].get("junit_written")
                          for s in rec["profiles"][n]["tests"]["skipped"]})
        if skipped:
            L += ["", "Tests skipped in the replay:", ""]
            for test in sorted({s[0] for s in skipped}):
                where = ", ".join(f"`{n}`" for t, _, n in skipped if t == test)
                reason = next(r for t, r, _ in skipped if t == test)
                L.append(f"- `{test}` in {where}: {reason}")
        L += ["", "Limits of this record:", ""] + [f"- {x}" for x in rec["limits"]]
        v = rec["tools"]
        L += [f"- Run with {v['python']}, {v['pytest']}, {v['git']}."]
    if not records:
        L += ["", "No replay is recorded."]
    L += ["", "## What this does not say", "",
          ("- `plain_clone` has no receipt to compare with: the independent verifier's run left none. The "
          "replay shows what such a clone skips; it is not that run."),
          ("- A skipped test is a check that did not run in that clone. The replay does not make the local "
          "receipt run it; a hosted receipt of the same contents did."),
          "- The hosted jobs were not rerun and GitHub was not read.",
          ("- The top-level slot `results/ci/` is not listed. The closing order rewrites it after the receipts "
          "of a head are written, so a file that listed it was stale at the head the order pushed "
          f"({SLOT_DECISION}). A receipt of a replayed commit that is only in the slot has no row here until "
          "its wave is archived; `--check` holds it to the record all the same."), ""]
    return "\n".join(L)


def check(root: Path = ROOT) -> tuple[list[str], dict]:
    receipts = all_receipts(root)           # the gate reads the slot; the rendering does not
    bad = reach_problems(root)
    rbad, stats = receipt_reach_problems(receipts, root)
    bad += rbad
    records = [json.loads(p.read_text()) for p in record_paths(root)]
    for p, rec in zip(record_paths(root), records):
        if p.name != f"replay_{str(rec.get('commit'))[:12]}.json":
            bad.append(f"{p.name}: not named after its commit")
        bad += record_problems(rec, receipts, root)
    if not records:
        bad.append(f"{OUT_DIR}/: no replay record (make skip-profile-replay COMMIT=...)")
    f = root / RENDERING
    if not f.is_file() or f.read_text() != render(records, rendered_receipts(root)):
        bad.append(f"{RENDERING}: not the rendering of the records and the archived receipts "
                   "(make skip-profile-render)")
    stats.update({"sites": len(S.SITES), "records": len(records), "receipts": len(receipts)})
    return bad, stats


def write_rendering(root: Path = ROOT) -> None:
    records = [json.loads(p.read_text()) for p in record_paths(root)]
    (root / RENDERING).write_text(render(records, rendered_receipts(root)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    rp = sub.add_parser("replay")
    rp.add_argument("--commit", required=True)
    rp.add_argument("--frozen-base", default=None, help="default: the last base of the list committed at the commit")
    rp.add_argument("--python", default=sys.executable, help="interpreter with pytest and the project's dependencies")
    rp.add_argument("--workdir", default=None, help="where the scratch clones go (default: the system's)")
    rp.add_argument("--keep", action="store_true")
    pp = sub.add_parser("predict")
    pp.add_argument("--commit", required=True)
    sub.add_parser("reach")
    sub.add_parser("render")
    a = ap.parse_args()
    if a.cmd == "replay":
        rec = replay(a.commit, a.frozen_base, a.python, Path(a.workdir).resolve() if a.workdir else None,
                     keep=a.keep)
        out = ROOT / OUT_DIR / f"replay_{rec['commit'][:12]}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(S.dumps(rec))
        write_rendering()
        bad = record_problems(rec, all_receipts())
        print("\n".join(bad) if bad else f"wrote {out.relative_to(ROOT)} and {RENDERING}: consistent")
        return 1 if bad else 0
    if a.cmd == "predict":
        commit = git("rev-parse", f"{a.commit}^{{commit}}")
        pred = predict(commit, frozen_base_at(commit), remote_view())
        reach = site_reach(commit)
        for n in PROFILES:
            ps = predicted_skips(reach, pred, n)
            print(f"{n}: closure_object_not_fetched "
                  f"{ {True: 'ACTIVE', False: 'no', None: 'not decided'}[pred['profiles'][n]['closure_object_not_fetched']]}"
                  f"; predicted to skip {len(ps['skip'])}, not decided {len(ps['undecided'])}")
            for t in ps["skip"]:
                print(f"  - {t}")
        return 0
    if a.cmd == "reach":
        for r in site_reach():
            print(f"{r['file']} `{r['scope']}` ({r['cause']}, {r['axis']}): {len(r['tests'])} test(s)")
            for t in r["tests"]:
                print(f"    {t}")
        bad = reach_problems()
        print("\n".join(bad))
        return 1 if bad else 0
    if a.cmd == "render":
        write_rendering()
        print(f"wrote {RENDERING}")
        return 0
    if a.check:
        bad, st = check()
        print("\n".join(bad) if bad else
              f"skip profile: ok ({st['sites']} sites each reach a test; {st['reached']} of {st['skips']} recorded "
              f"skips of {st['receipts']} receipts are tests their site reaches, {st['commit_not_here']} not "
              f"decidable in this clone; {st['records']} replay record(s) consistent with their receipts)")
        return 1 if bad else 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
