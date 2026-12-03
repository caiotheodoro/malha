"""Which tests can change their result when only results/ci/ changes, and a run of them (D166).

A CI receipt names the tree without results/ci/ (D080). The D107 closing order ends with
two commits that change only results/ci/ (the receipts, then the step-5 record), and the
order reads the full tier of the commit before them as the full tier of the head it
pushes. That inference holds for a test that reads nothing under results/ci/ and for no
other. Wave 10 was pushed with it broken: results/ci/skip_profile/README.md lists the
receipts of the slot, the closing commit replaced the slot, the committed rendering went
stale, two tests failed at the pushed head, and `closure-fixedpoint-check`,
`closure-verify` and `release-order` all passed there (wave-10 verifier report, B1).

This script does not repair that file. It makes the inference checkable for every file.

  REACH       Static. A test file is in the tier when its source, or a program it names
              (an import, a `*.py` file name, a hyphenated make target beside the word
              `make`), names results/ci/. Followed transitively. `reach` prints the tier
              with the chain that puts each file in it. A test file that a committed
              probe record saw open a file under results/ci/ is in the tier as well.
  TIER        `tier` runs pytest on the tier at HEAD and exits with pytest's code. It
              writes nothing in the tree. It is a gate of a closed head
              (`closure_runbook.VERIFY`, `make closure-verify`): the head is not verified
              while a test that can read the replaced slot is red on it.
  EXPERIMENT  `experiment --commit X --slot-from Y` replaces the slot files of X by those
              of Y in a scratch clone, as one commit, and runs every `*check*` target of
              the Makefile whose program reaches results/ci/ in both clones. A gate that
              passes on X and fails after the replacement is a slot-dependent gate. The
              record is about the commits it names, never about HEAD.
  PROBE       `probe FILE...` runs each test file in its own pytest process with an audit
              hook in that process and in every Python child, and lists the files under
              results/ci/ that were opened. A file that opened one with no chain of
              names is one the static rule misses (a program that walks the tree):
              `--record` writes the record that puts it in the tier; without it, exit 2.

    uv run python scripts/slot_guard.py reach                    # the tier, printed
    uv run python scripts/slot_guard.py tier [FILE...]           # run it (make slot-tier)
    uv run python scripts/slot_guard.py experiment --commit X --slot-from Y
    uv run python scripts/slot_guard.py probe FILE... [--record] # the dynamic control
    uv run python scripts/slot_guard.py --check                  # the static gate (make slot-guard-check)

`--check` runs no test and builds no clone, and does not depend on the head or on the
slot: the rendering is the rendering of the records, every gate an experiment found
slot-dependent is run by a test file of the tier, no probed file opened results/ci/
outside the tier, and the tier is a gate of `closure-verify`.

What the static rule does not see, and says so: a program that reaches results/ci/ only
by walking the whole tree (the experiment and the probe are the controls for that), a
non-Python reader, and a path assembled from pieces no source line spells. No receipt,
test or frozen file is changed; nothing here is a validation run of a head.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D166"
SCHEMA_EXPERIMENT = "malha-slot-guard-experiment/1"
SCHEMA_PROBE = "malha-slot-guard-probe/1"
CI_DIR = "results/ci"
OUT_DIR = f"{CI_DIR}/slot_guard"
RENDERING = f"{OUT_DIR}/README.md"
# the top-level files a closing run replaces (results/ci/README.md, "slot"); a test holds
# this to the names scripts/ci_validate.py and scripts/fresh_clone_receipt.py use
SLOT = ("validation_receipt.json", "github_actions_receipt.json",
        "github_actions_full_receipt.json", "github_observation.json", "fresh_clone_run.json")
SEED = re.compile(r"results/ci|[\"']results[\"']\s*[/,]\s*[\"']ci[\"']")
WALKS = re.compile(r"ls-files|rglob\(|os\.walk\(")
MAKE = "make:"
TIER_GATE = ["make", "slot-tier"]
RUNBOOK = f"{CI_DIR}/closure_runbook.py"
SCRUBBED_ENV = ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "GIT_DIR", "GIT_WORK_TREE",
                "GITHUB_TOKEN", "GH_TOKEN", "PYTEST_CURRENT_TEST")
GATE_TIMEOUT = 900
PROBE_TIMEOUT = 900
ENV_ROOT, ENV_LOG = "SLOT_GUARD_ROOT", "SLOT_GUARD_LOG"
# installed as `sitecustomize` in the pytest process of a probe and, through PYTHONPATH,
# in every Python process it starts: one line per file opened under results/ci/
HOOK = r'''
import os, sys
_root, _log = os.environ.get("SLOT_GUARD_ROOT"), os.environ.get("SLOT_GUARD_LOG")
if _root and _log:
    _prefix = os.path.join(_root, "results", "ci") + os.sep
    def _slot_guard_hook(event, args, _state={"fd": None, "busy": False}):
        if event != "open" or _state["busy"]:
            return
        p = args[0]
        if not isinstance(p, (str, bytes, os.PathLike)):
            return
        try:
            a = os.path.abspath(os.fsdecode(p))
        except Exception:
            return
        if not a.startswith(_prefix):
            return
        _state["busy"] = True
        try:
            if _state["fd"] is None:
                _state["fd"] = os.open(_log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            test = os.environ.get("PYTEST_CURRENT_TEST", "")
            os.write(_state["fd"], (a[len(_root) + 1:] + "\t" + test.split(" (")[0] + "\n").encode())
        finally:
            _state["busy"] = False
    sys.addaudithook(_slot_guard_hook)
'''


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def git(*args: str, cwd: Path = ROOT, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip() if p.returncode == 0 else ""


def content_digest(ref: str, root: Path = ROOT) -> str:
    """The hash a receipt names: `git ls-tree -r` of the ref without results/ci/
    (scripts/ci_validate.py `content_tree_sha256`; a test holds the two equal)."""
    out = subprocess.run(["git", "ls-tree", "-r", "-z", ref], cwd=root, capture_output=True, check=True).stdout
    keep = [e for e in out.split(b"\0")
            if e and not e.split(b"\t", 1)[1].decode("utf-8", "surrogateescape").startswith(CI_DIR + "/")]
    return hashlib.sha256(b"\0".join(keep)).hexdigest()


# ------------------------------------------------------------------ reach
def tracked_sources(root: Path = ROOT) -> dict[str, str]:
    """Every tracked Python file with its text, as the working tree has it."""
    out = {}
    for rel in git("ls-files", "--", "*.py", cwd=root).splitlines():
        f = root / rel
        if f.is_file():
            out[rel] = f.read_text(errors="replace")
    return out


def make_targets(root: Path = ROOT) -> dict[str, list[str]]:
    """target -> [the rule line without its `##` help, recipe lines...]."""
    f = root / "Makefile"
    targets: dict[str, list[str]] = {}
    cur = None
    for ln in (f.read_text().splitlines() if f.is_file() else []):
        m = re.match(r"^([A-Za-z0-9_-]+):(?!=)(.*)$", ln)
        if m:
            cur = m.group(1)
            targets[cur] = [m.group(2).split("##")[0]]
        elif ln.startswith("\t") and cur:
            targets[cur].append(ln.strip())
        elif ln.strip() and not ln.startswith("#"):
            cur = None
    return targets


def _imports(text: str) -> set[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set(re.findall(r"^\s*(?:import|from)\s+([\w.]+)", text, re.MULTILINE))
    names: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            names.add(n.module or "")
            names |= {f"{n.module or ''}.{a.name}" for a in n.names}
    return names


def graph(root: Path = ROOT) -> dict:
    """Nodes are tracked Python files and make targets. An edge A -> B: A names B."""
    src = tracked_sources(root)
    targets = make_targets(root)
    by_name, by_stem = defaultdict(list), defaultdict(list)
    for rel in src:
        p = Path(rel)
        by_name[p.name].append(rel)
        if p.name != "__init__.py":
            by_stem[p.stem].append(rel)
    edges: dict[str, set[str]] = defaultdict(set)
    for rel, text in src.items():
        for n in set(re.findall(r"[\w-]+\.py\b", text)):
            edges[rel].update(g for g in by_name.get(n, []) if g != rel)
        for d in _imports(text):
            edges[rel].update(g for g in by_stem.get(d.split(".")[-1], []) if g != rel)
        if re.search(r"\bmake\b", text):
            words = set(re.findall(r"[A-Za-z0-9_-]+", text))
            edges[rel].update(MAKE + t for t in targets if "-" in t and t in words)
    for t, lines in targets.items():
        body = "\n".join(lines)
        for n in set(re.findall(r"[\w-]+\.py\b", body)):
            edges[MAKE + t].update(by_name.get(n, []))
        called = set(re.findall(r"[A-Za-z0-9_-]+", lines[0])) | set(
            re.findall(r"(?:\$\(MAKE\)|\bmake)\s+([A-Za-z0-9_-]+)", body))
        edges[MAKE + t].update(MAKE + w for w in called if w in targets and w != t)
    return {"sources": src, "targets": targets, "edges": {k: sorted(v) for k, v in edges.items()},
            "seeds": sorted(rel for rel, text in src.items() if SEED.search(text))}


def chains(g: dict) -> dict[str, list[str]]:
    """node -> a shortest chain of names from it to a file that names results/ci/."""
    rev = defaultdict(list)
    for a, bs in g["edges"].items():
        for b in bs:
            rev[b].append(a)
    chain = {s: [s] for s in g["seeds"]}
    frontier = list(g["seeds"])
    while frontier:
        nxt = []
        for x in frontier:
            for y in sorted(rev[x]):
                if y not in chain:
                    chain[y] = [y, *chain[x]]
                    nxt.append(y)
        frontier = nxt
    return chain


def is_test_file(rel: str) -> bool:
    return rel.startswith("tests/") and Path(rel).name.startswith("test_") and rel.endswith(".py")


def static_tier(root: Path = ROOT, g: dict | None = None) -> dict[str, list[str]]:
    """test file -> the chain of names that reaches results/ci/."""
    g = g or graph(root)
    if any(Path(rel).name == "conftest.py" for rel in chains(g)):
        # a conftest that reaches results/ci/ runs for every test below it
        return {rel: ["(a conftest.py reaches results/ci/)"] for rel in sorted(g["sources"]) if is_test_file(rel)}
    return {rel: c for rel, c in sorted(chains(g).items()) if is_test_file(rel)}


def observed_readers(root: Path = ROOT) -> dict[str, list[str]]:
    """test file -> the committed probe record in which it opened a file under results/ci/.
    The text does not show how such a file gets there (it walks the tree); the record does."""
    seen: dict[str, list[str]] = {}
    for p in record_paths(root, "probe"):
        for f in json.loads(p.read_text())["files"]:
            if f["opened_under_results_ci"] and (root / f["file"]).is_file():
                seen.setdefault(f["file"], [f["file"], f"{OUT_DIR}/{p.name}"])
    return seen


def tier(root: Path = ROOT, g: dict | None = None) -> dict[str, list[str]]:
    """test file -> why it is in the tier: a chain of names, or a probe record that saw it read."""
    named = static_tier(root, g)
    return dict(sorted({**observed_readers(root), **named}.items()))


def tree_walkers(root: Path = ROOT, g: dict | None = None) -> list[str]:
    """Test files outside the tier that reach a program which walks a tree. Printed and
    recorded, not run: whether the tree walked holds results/ci/ is not decidable from the
    text, and `probe` decides it for a file by running it."""
    g = g or graph(root)
    walk = dict(g, seeds=sorted(rel for rel, text in g["sources"].items() if WALKS.search(text)))
    inside = tier(root, g)
    return sorted(rel for rel in chains(walk) if is_test_file(rel) and rel not in inside)


def tests_reaching(node: str, g: dict) -> list[str]:
    """Test files of the tier that name `node` (a file or `make:target`), transitively."""
    rev = defaultdict(list)
    for a, bs in g["edges"].items():
        for b in bs:
            rev[b].append(a)
    seen, todo = {node}, [node]
    while todo:
        for y in rev[todo.pop()]:
            if y not in seen:
                seen.add(y)
                todo.append(y)
    inside = tier(g=g)
    return sorted(rel for rel in seen if rel in inside)


# ------------------------------------------------------------------ the tier, run
def child_env(root: Path, extra: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in SCRUBBED_ENV}
    env["PYTHONPATH"] = str(root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra or {})
    return env


def run_tier(root: Path = ROOT, only: list[str] | None = None, python: str = sys.executable,
             out=print) -> int:
    """pytest on the tier at the working tree of `root`. Writes nothing there."""
    inside = tier(root)
    files = sorted(inside)
    if only:
        outside = [f for f in only if f not in inside]
        if outside:
            out(f"slot guard: refused: not in the tier: {', '.join(outside)}")
            return 2
        files = sorted(only)
    if not files:
        out(f"slot guard: no test file reaches {CI_DIR}/: nothing to run")
        return 0
    head = git("rev-parse", "HEAD", cwd=root, check=False)
    out(f"slot guard ({DECISION}): {len(files)} of {len(inside)} tier test files at {head[:12] or 'no commit'}, "
        f"content {content_digest('HEAD', root)[:12] if head else 'n/a'}")
    with tempfile.TemporaryDirectory(prefix="slot-guard-") as tmp:
        rc = subprocess.run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={tmp}/t",
                             *files], cwd=root, env=child_env(root), check=False).returncode
    out(f"slot guard: tier {'green' if rc == 0 else 'RED'} (pytest exit {rc}): "
        + ("every test that can read the slot passes on this head" if rc == 0 else
           f"a test that can read {CI_DIR}/ fails on this head; the receipts of an earlier commit do not "
           "cover it, and the head is not verified"))
    return rc


# ------------------------------------------------------------------ the experiment
def gates(root: Path, g: dict) -> list[dict]:
    """Every make target with `check` in its name whose recipe is Python calls of a
    program that reaches results/ci/. A recipe this cannot run as written is listed."""
    reach = chains(g)
    found = []
    for t, lines in sorted(g["targets"].items()):
        if "check" not in t or not lines[1:]:
            continue
        cmds, why = [], None
        for ln in lines[1:]:
            ln = re.sub(r"\$\(if [^()]*(?:\([^()]*\)[^()]*)*\)", "", ln.lstrip("@")).strip()
            m = re.match(r"^uv run python (\S+\.py)\b(.*)$", ln)
            if not m:
                why = "a recipe line is not `uv run python <program>`"
            elif "$" in ln:
                why = "a recipe line needs a make or shell variable"
            else:
                cmds.append([m.group(1), *m.group(2).split()])
        programs = sorted({c[0] for c in cmds})
        if not any(p in reach for p in programs) and MAKE + t not in reach:
            continue
        found.append({"target": t, "commands": cmds, "programs": programs, "not_run": why})
    return found


def _says(text: str, hide: list[str]) -> list[str]:
    for h in hide:
        text = text.replace(h, "<clone>")
    return [ln.rstrip()[:240] for ln in text.splitlines() if ln.strip()][:3]


def run_gate(gate: dict, clone: Path, python: str, hide: list[str]) -> dict:
    said, rc = [], 0
    for cmd in gate["commands"]:
        try:
            p = subprocess.run([python, *cmd], cwd=clone, env=child_env(clone), capture_output=True,
                               text=True, check=False, timeout=GATE_TIMEOUT)
        except subprocess.TimeoutExpired:
            return {"exit_code": None, "timed_out": True, "says": said}
        said += _says(p.stdout + p.stderr, hide)
        if p.returncode != 0:
            rc = p.returncode
            break
    return {"exit_code": rc, "timed_out": False, "says": said[:3]}


def blob(commit: str, rel: str, root: Path) -> str:
    return git("rev-parse", "--verify", "-q", f"{commit}:{rel}", cwd=root, check=False)


def verdict(a: dict, b: dict) -> str:
    if a["timed_out"] or b["timed_out"]:
        return "timed_out"
    return {(True, True): "passes_in_both", (True, False): "flips_to_fail",
            (False, True): "flips_to_pass", (False, False): "fails_in_both"}[
                (a["exit_code"] == 0, b["exit_code"] == 0)]


def experiment(commit: str, slot_from: str, root: Path = ROOT, python: str = sys.executable,
               workdir: Path | None = None, branch: str | None = None, only: list[str] | None = None) -> dict:
    commit, slot_from = (git("rev-parse", f"{c}^{{commit}}", cwd=root) for c in (commit, slot_from))
    tmp = Path(workdir or tempfile.mkdtemp(prefix="slot-guard-")).resolve()
    tmp.mkdir(parents=True, exist_ok=True)
    clones = {}
    ident = ["-c", "user.name=slot guard", "-c", "user.email=slot-guard@" + "example.invalid"]
    for name in ("committed", "replaced"):
        c = tmp / name
        if c.exists():
            shutil.rmtree(c)
        git("clone", "-q", "--shared", "--no-checkout", str(root), str(c), cwd=tmp)
        git("checkout", "-q", "-B", branch or "slot-guard", commit, cwd=c)
        clones[name] = c
    slot = []
    for name in SLOT:
        rel = f"{CI_DIR}/{name}"
        was, now = blob(commit, rel, root), blob(slot_from, rel, root)
        slot.append({"file": rel, "blob_at_commit": was or None, "blob_at_slot_from": now or None,
                     "replaced": was != now})
        f = clones["replaced"] / rel
        if now:
            f.write_bytes(subprocess.run(["git", "cat-file", "blob", now], cwd=root, capture_output=True,
                                         check=True).stdout)
        elif f.exists():
            f.unlink()
    if any(s["replaced"] for s in slot):
        git("add", "-A", "--", CI_DIR, cwd=clones["replaced"])
        git(*ident, "commit", "-q", "-m", f"slot guard: the slot files of {slot_from[:12]}", cwd=clones["replaced"])
    g = graph(clones["committed"])
    hide = [str(c) for c in clones.values()] + [str(tmp), python]
    rows = []
    for gate in gates(clones["committed"], g):
        if only and gate["target"] not in only:
            continue
        row = {"target": gate["target"], "commands": [" ".join(c) for c in gate["commands"]],
               "tier_tests_that_reach_it": sorted(set(tests_reaching(MAKE + gate["target"], g))
                                                  | {t for p in gate["programs"] for t in tests_reaching(p, g)})}
        if gate["not_run"]:
            rows.append(row | {"verdict": "not_run", "why": gate["not_run"]})
            continue
        res = {name: run_gate(gate, clones[name], python, hide) for name in ("committed", "replaced")}
        rows.append(row | res | {"verdict": verdict(res["committed"], res["replaced"])})
    files = [{"file": rel, "kind": kind_of(rel)}
             for rel in git("ls-tree", "-r", "--name-only", commit, "--", CI_DIR, cwd=root).splitlines()]
    v = subprocess.run([python, "-c", ("import sys, platform; print(platform.python_implementation(), "
                        "platform.python_version())")], capture_output=True, text=True, check=False).stdout.strip()
    rec = {
        "schema": SCHEMA_EXPERIMENT, "decision": DECISION,
        "what": ("the slot files of one commit replaced by those of another in a scratch clone, as one commit, "
                 f"and every `*check*` make target whose program reaches {CI_DIR}/ run in both clones; about "
                 "the commits named, not about HEAD; not a validation run"),
        "commit": commit, "slot_from": slot_from,
        "content_tree_sha256": {"commit": content_digest(commit, root), "slot_from": content_digest(slot_from, root)},
        "same_contents_outside_results_ci": content_digest(commit, root) == content_digest(slot_from, root),
        "branch_in_the_clones": branch or "slot-guard",
        "slot": slot, "gates": rows, "gates_selected": only,
        "files_under_results_ci": {"n": len(files),
                                   "by_kind": {k: sum(1 for f in files if f["kind"] == k)
                                               for k in sorted({f["kind"] for f in files})},
                                   "not_slot_not_archive": [f for f in files if f["kind"] not in ("slot", "archive")]},
        "tier_at_commit": sorted(tier(clones["committed"], g)),
        "tree_walkers_outside_the_tier_at_commit": tree_walkers(clones["committed"], g),
        "limits": [
            ("The clones are made from this repository's objects and have it as their only remote; a gate "
            "that asks origin is answered by that stand-in, the same in both clones."),
            ("Only the slot files are replaced. The other files a closing commit writes (the closing record, "
            "the outcome, a ledger row) stay as the commit has them."),
            ("A gate is read by its exit code. `says` is the first lines it printed, kept to show which file "
            "it names."),
            ("The gates are make targets with `check` in their name. A test that reads the slot and has no "
            "such target is not among them; the tier runs it."),
        ],
        "tools": {"python": v, "git": git("--version")},
    }
    if workdir is None:
        shutil.rmtree(tmp, ignore_errors=True)
    return rec


def kind_of(rel: str) -> str:
    """A file under results/ci/ by what its path says of it."""
    parts = Path(rel).parts[2:]
    if len(parts) == 1:
        if parts[0] in SLOT:
            return "slot"
        if parts[0].endswith(".py"):
            return "program"
        if re.fullmatch(r"W\d+_CLOSING(_OUTCOME)?\.md", parts[0]):
            return "closing_record"
        return "generated_top_level"
    if re.fullmatch(r"w\d+", parts[0]) or parts[0] == "final_head":
        return "archive"
    if parts[0] == "walks":
        return "ledger"
    return "generated_directory"


# ------------------------------------------------------------------ the probe
def probe(files: list[str], root: Path = ROOT, python: str = sys.executable, out=print) -> dict:
    inside = static_tier(root)
    rows = []
    with tempfile.TemporaryDirectory(prefix="slot-guard-") as tmp:
        hook = Path(tmp) / "hook"
        hook.mkdir()
        (hook / "sitecustomize.py").write_text(HOOK)
        for i, rel in enumerate(sorted(files)):
            log = Path(tmp) / f"{i}.log"
            env = child_env(root, {ENV_ROOT: str(root.resolve()), ENV_LOG: str(log)})
            env["PYTHONPATH"] = f"{hook}{os.pathsep}{env['PYTHONPATH']}"
            try:
                p = subprocess.run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                    f"--basetemp={tmp}/t{i}", rel], cwd=root, env=env, capture_output=True,
                                   text=True, check=False, timeout=PROBE_TIMEOUT)
                rc, tail = p.returncode, (p.stdout.strip().splitlines() or [""])[-1]
            except subprocess.TimeoutExpired:
                rc, tail = None, "timed out"
            opened = defaultdict(set)
            for ln in (log.read_text().splitlines() if log.is_file() else []):
                path, _, test = ln.partition("\t")
                opened[path].add(test or "(outside a test: import or collection)")
            row = {"file": rel, "in_static_tier": rel in inside, "pytest_exit_code": rc,
                   "pytest_last_line": re.sub(r" in [0-9.]+s.*$", "", tail)[:160],
                   "opened_under_results_ci": sorted(opened),
                   "tests_that_opened": sorted({t for ts in opened.values() for t in ts})}
            row["static_rule_unsound_here"] = bool(opened) and not row["in_static_tier"]
            rows.append(row)
            out(f"  {rel}: tier {'yes' if row['in_static_tier'] else 'no'}, opened {len(opened)} files under "
                f"{CI_DIR}/, pytest exit {rc}" + ("  <-- READS IT WITHOUT NAMING IT" if row["static_rule_unsound_here"] else ""))
    return {"schema": SCHEMA_PROBE, "decision": DECISION,
            "what": (f"each test file run alone under an audit hook that lists the files under {CI_DIR}/ opened "
                     "by the pytest process and by every Python process it started; a control of the static "
                     "tier, not a validation run"),
            "commit": git("rev-parse", "HEAD", cwd=root, check=False) or None,
            "uncommitted_paths": len(git("status", "--porcelain", cwd=root, check=False).splitlines()),
            "files": rows,
            "limits": ["A reader that is not a Python process (git, grep, a shell) is not seen.",
                       "A pytest exit code other than 0 is recorded and is not this record's subject.",
                       "Files not listed were not probed."]}


# ------------------------------------------------------------------ records, rendering, gate
def record_paths(root: Path = ROOT, kind: str = "experiment") -> list[Path]:
    return sorted((root / OUT_DIR).glob(f"{kind}_*.json"))


def load_records(root: Path = ROOT) -> tuple[list[dict], list[dict]]:
    return ([json.loads(p.read_text()) for p in record_paths(root, "experiment")],
            [json.loads(p.read_text()) for p in record_paths(root, "probe")])


def experiment_name(rec: dict) -> str:
    return f"experiment_{rec['commit'][:12]}_{rec['slot_from'][:12]}.json"


def render(experiments: list[dict], probes: list[dict]) -> str:
    L = ["# Gates and tests that depend on the receipt slot (generated)", "",
         (f"Generated by `scripts/slot_guard.py` ({DECISION}) from the `experiment_*.json` and `probe_*.json` "
          "files beside it; `--check` re-renders it. No figure below is typed. Each record is about the "
          "commits it names. Nothing here is read from HEAD or from the slot, so a closing commit does not "
          "make this file stale."), ""]
    for rec in experiments:
        rows = rec["gates"]
        by = lambda v, rows=rows: [r for r in rows if r["verdict"] == v]
        k = rec["files_under_results_ci"]
        L += [f"## Slot of `{rec['slot_from'][:12]}` put into `{rec['commit'][:12]}`", "",
              (f"Contents outside `{CI_DIR}/` equal at the two commits: "
               f"{'yes' if rec['same_contents_outside_results_ci'] else 'NO'}. Slot files replaced: "
               f"{sum(1 for s in rec['slot'] if s['replaced'])} of {len(rec['slot'])}. Tracked files under "
               f"`{CI_DIR}/` at the commit: {k['n']} ("
               + ", ".join(f"{n} `{kind}`" for kind, n in k["by_kind"].items()) + "). "
               f"Gates found: {len(rows)}; run in both clones: {len(rows) - len(by('not_run'))}."
               + (f" Only these were asked for: {', '.join('`' + t + '`' for t in rec['gates_selected'])}."
                  if rec.get("gates_selected") else "")), "",
              (f"Passed before and after the replacement: {len(by('passes_in_both'))}. Passed before and failed "
               f"after: {len(by('flips_to_fail'))}. Failed before and passed after: {len(by('flips_to_pass'))}. "
               f"Failed in both: {len(by('fails_in_both'))}. Timed out: {len(by('timed_out'))}. Not run: "
               f"{len(by('not_run'))}."), "",
              "| make target | slot of the commit | slot replaced | verdict | tier test files that reach it |",
              "|---|---|---|---|---|"]
        for r in rows:
            if r["verdict"] == "not_run":
                L.append(f"| `{r['target']}` | | | not run: {r['why']} | {len(r['tier_tests_that_reach_it'])} |")
                continue
            ex = lambda s: "timed out" if s["timed_out"] else f"exit {s['exit_code']}"
            L.append(f"| `{r['target']}` | {ex(r['committed'])} | {ex(r['replaced'])} | `{r['verdict']}` | "
                     f"{len(r['tier_tests_that_reach_it'])} |")
        for r in by("flips_to_fail") + by("flips_to_pass"):
            side = "after the replacement" if r["verdict"] == "flips_to_fail" else "with the slot of the commit"
            L += ["", f"**`{r['target']}`** (`{r['verdict']}`), where it failed, {side}:", ""]
            L += [f"    {ln}" for ln in (r["replaced"]["says"] if r["verdict"] == "flips_to_fail"
                                         else r["committed"]["says"])] or ["    (printed nothing)"]
            L += ["", "Run by: " + (", ".join(f"`{t}`" for t in r["tier_tests_that_reach_it"]) or "NO TIER TEST") + "."]
        for r in by("fails_in_both"):
            L += ["", f"`{r['target']}` fails in both clones, so the replacement decides nothing for it here:", ""]
            L += [f"    {ln}" for ln in r["committed"]["says"]] or ["    (printed nothing)"]
        L += ["", (f"Files at the commit that are neither a slot file nor in an archive directory "
                  f"({len(k['not_slot_not_archive'])}):"), ""]
        L += [f"- `{f['file']}` ({f['kind']})" for f in k["not_slot_not_archive"]]
        L += ["", (f"Tier at the commit: {len(rec['tier_at_commit'])} test files. Test files outside it that "
                  f"reach a program which walks a tree: {len(rec['tree_walkers_outside_the_tier_at_commit'])} "
                  "(listed in the record; not decided by the text)."), "", "Limits of this record:", ""]
        L += [f"- {x}" for x in rec["limits"]]
        L += [f"- Run with {rec['tools']['python']}, {rec['tools']['git']}."]
    if not experiments:
        L += ["No experiment is recorded.", ""]
    for rec in probes:
        fs = rec["files"]
        L += ["", f"## Probe at `{str(rec['commit'])[:12]}`", "",
              (f"{len(fs)} test files, each run alone under the audit hook; uncommitted paths in the tree it "
               f"ran in: {rec['uncommitted_paths']}. In the static tier: {sum(1 for f in fs if f['in_static_tier'])}. "
               f"Opened a file under `{CI_DIR}/`: {sum(1 for f in fs if f['opened_under_results_ci'])}. Opened "
               f"one with no chain of names that reaches it: {sum(1 for f in fs if f['static_rule_unsound_here'])}; "
               "these are in the tier by this record."), "",
              "| test file | in the static tier | files opened under results/ci/ | of them slot files | pytest exit |",
              "|---|---|---|---|---|"]
        L += [f"| `{f['file']}` | {'yes' if f['in_static_tier'] else 'no'} | {len(f['opened_under_results_ci'])} | "
              f"{sum(1 for p in f['opened_under_results_ci'] if Path(p).parent.as_posix() == CI_DIR and Path(p).name in SLOT)}"
              f" | {'timed out' if f['pytest_exit_code'] is None else f['pytest_exit_code']} |" for f in fs]
        L += ["", "Limits of this record:", ""] + [f"- {x}" for x in rec["limits"]]
    L += ["", "## What this does not say", "",
          "- It does not say a head validates. The tier is run by `make slot-tier` where the head is read.",
          ("- A gate that passes in both clones is not shown to be independent of the slot for every slot, "
           "only for this replacement."),
          "- No hosted job was rerun and GitHub was not read.", ""]
    return "\n".join(L)


def wiring_problems(root: Path = ROOT) -> list[str]:
    """The tier is a gate of a closed head, and the make targets exist."""
    bad = []
    f = root / RUNBOOK
    m = re.search(r"^VERIFY = \((.*?)^\s*$", f.read_text(), re.MULTILINE | re.DOTALL) if f.is_file() else None
    if not m or '["make", "slot-tier"]' not in m.group(1):
        bad.append(f"{RUNBOOK}: VERIFY does not hold {json.dumps(TIER_GATE)}: `make closure-verify` would pass "
                   f"at a head whose tests that read {CI_DIR}/ fail")
    targets = make_targets(root)
    for t, needle in (("slot-tier", "slot_guard.py tier"), ("slot-guard-check", "slot_guard.py --check")):
        if not any(needle in ln for ln in targets.get(t, [])[1:]):
            bad.append(f"Makefile: target `{t}` does not run `{needle}`")
    return bad


def check(root: Path = ROOT) -> tuple[list[str], dict]:
    g = graph(root)
    inside = tier(root, g)
    experiments, probes = load_records(root)
    bad = wiring_problems(root)
    if not inside:
        bad.append(f"no test file reaches {CI_DIR}/: the tier is empty")
    for p, rec in zip(record_paths(root, "experiment"), experiments):
        if p.name != experiment_name(rec):
            bad.append(f"{p.name}: not named after its commits")
        for r in rec["gates"]:
            if r["verdict"] in ("flips_to_fail", "flips_to_pass"):
                progs = {c.split()[0] for c in r["commands"]}
                runs = set(tests_reaching(MAKE + r["target"], g)) | {t for q in progs for t in tests_reaching(q, g)}
                if not runs:
                    bad.append(f"{p.name}: `{r['target']}` depends on the slot and no test file of the tier "
                               "reaches it: a closing commit can make it stale with the tier green")
    for p, rec in zip(record_paths(root, "probe"), probes):
        if p.name != f"probe_{str(rec['commit'])[:12]}.json":
            bad.append(f"{p.name}: not named after its commit")
        if rec.get("uncommitted_paths"):
            bad.append(f"{p.name}: made on a tree with uncommitted paths, so it is about no commit")
        for f in rec["files"]:
            # by construction of `tier`; held here so that a change to `tier` cannot drop it
            if f["opened_under_results_ci"] and f["file"] not in inside and (root / f["file"]).is_file():
                bad.append(f"{p.name}: {f['file']} opened {f['opened_under_results_ci'][0]} and is not in the tier")
    if not experiments:
        bad.append(f"{OUT_DIR}/: no experiment record")
    f = root / RENDERING
    if not f.is_file() or f.read_text() != render(experiments, probes):
        bad.append(f"{RENDERING}: not the rendering of the records (uv run python scripts/slot_guard.py render)")
    return bad, {"tier": len(inside), "experiments": len(experiments), "probes": len(probes),
                 "tree_walkers": len(tree_walkers(root, g))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", nargs="?", choices=("reach", "tier", "experiment", "probe", "render"))
    ap.add_argument("files", nargs="*")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--commit")
    ap.add_argument("--slot-from")
    ap.add_argument("--branch", help="experiment: the branch name the clones check out")
    ap.add_argument("--gate", action="append", help="experiment: run only this make target (repeatable)")
    ap.add_argument("--workdir", help="experiment: keep the clones here")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--record", action="store_true", help="probe: write the record and the rendering")
    a = ap.parse_args(argv)
    if a.check:
        bad, stats = check()
        for b in bad:
            print(f"slot guard: {b}")
        if not bad:
            print(f"slot guard ({DECISION}): ok: {stats['tier']} test files can read {CI_DIR}/ and are a gate "
                  f"of closure-verify; {stats['experiments']} experiment and {stats['probes']} probe records "
                  f"hold; {stats['tree_walkers']} test files outside the tier reach a tree walk (not decided)")
        return 2 if bad else 0
    if a.cmd == "reach":
        g = graph()
        inside = tier(g=g)
        for rel, chain in inside.items():
            print(f"{rel}\n    " + " -> ".join(chain))
        print(f"{len(inside)} test files reach {CI_DIR}/; {len(tree_walkers(g=g))} others reach a tree walk")
        return 0
    if a.cmd == "tier":
        return run_tier(only=a.files or None, python=a.python)
    if a.cmd == "experiment":
        if not a.commit or not a.slot_from:
            ap.error("experiment needs --commit and --slot-from")
        rec = experiment(a.commit, a.slot_from, python=a.python, workdir=Path(a.workdir) if a.workdir else None,
                         branch=a.branch, only=a.gate)
        (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
        (ROOT / OUT_DIR / experiment_name(rec)).write_text(dumps(rec))
    elif a.cmd == "probe":
        if not a.files:
            ap.error("probe needs test files")
        rec = probe(a.files, python=a.python)
        unsound = [f["file"] for f in rec["files"] if f["static_rule_unsound_here"]]
        if a.record and rec["commit"]:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            (ROOT / OUT_DIR / f"probe_{rec['commit'][:12]}.json").write_text(dumps(rec))
        if not a.record:
            return 2 if unsound else 0
    elif a.cmd != "render":
        ap.error("a command or --check")
    (ROOT / RENDERING).write_text(render(*load_records()))
    print(f"slot guard: wrote {RENDERING}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
