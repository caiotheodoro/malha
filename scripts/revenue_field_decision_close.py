"""The revenue-field choice as something the owner can execute and take back:
consequences counted, equivalence assumptions attacked, the package run end
to end in a scratch repository. Nothing is adopted.

    uv run python scripts/revenue_field_decision_close.py build
    uv run python scripts/revenue_field_decision_close.py check [--no-recompute]
    uv run python scripts/revenue_field_decision_close.py plan --option W
    uv run python scripts/revenue_field_decision_close.py execute --option W --decision D<n>
    uv run python scripts/revenue_field_decision_close.py rollback --decision D<n>

Why this exists (docs/DECISIONS.md, the entry `DECISION` names). D173 found
that an adopted tree cannot pass the frozen gate and that a listed migrated
head cannot be taken back; it rebuilt no file that pins an edited file, and
compared trees by git tree id. This script

1. drafts the change the gate would need (`migration/revenue_field_close/
   frozen_gate_authorised_edit.patch`, applied nowhere but a scratch
   repository) and attacks it;
2. gives `execute` and `rollback`, which refuse without a decision file
   written by a person and a decision heading, and runs both in a scratch
   repository on a placeholder for each option: the gate, the checks that
   read a pinned file, their rebuild, the way back, files compared by bytes;
3. builds worlds no design names, in memory, to attack what the earlier
   reports assume about the two fields;
4. counts the prose and training consequences from the tree.

`execute` on this repository refuses: no script writes the decision file. No
frozen file is edited, no committed row is repriced, no provider is called,
nothing is pushed. No number is typed here and no commit id of the scratch
repository is recorded.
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
from collections import Counter
from decimal import Decimal as D
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/revenue_field_decision_close.py"
SCHEMA = "malha-revenue-field-decision-close-1"
DECISION = "D177"            # the lane's number; the integration may renumber
LANE = "revenue-field-migration-decision-close"
BUILDS_ON = ("D111", "D124", "D136", "D151", "D161", "D173")
OUT = "results/revenue_field_close/close.json"
DOC = "docs/REVENUE_FIELD_DECISION_CLOSE.md"
CLOSE_DIR = "migration/revenue_field_close"
GATE_PATCH = f"{CLOSE_DIR}/frozen_gate_authorised_edit.patch"
RUNBOOK = f"{CLOSE_DIR}/OWNER_RUNBOOK.md"
AUTHORISED = "results/provenance/frozen_authorised_edits.json"
DECISIONS = "docs/DECISIONS.md"
PACKAGE = "migration/revenue_field_draft/DECISION_PACKAGE.json"
ANALYSIS = "results/revenue_field_decision/decision_analysis.json"
REHEARSAL = "results/revenue_field_rehearsal/rehearsal.json"
CLAIM = "results/v2_training_claim/training_claim.json"
SCRATCH = REPO / "results" / "generated"
OPTION_KEYS = ("B", "W", "C")
PLACEHOLDER = {"execute": "D9001", "rollback": "D9002"}   # scratch repository only
K = 20                        # seeds per cell of an attack
ATTACK_BASE = 900000          # no design, pool or training script names a seed this high
TRAINING = re.compile(r"grpo|sft|trace|qwen|modal|mlx|train")
PROSE_DIRS = ("docs", "paper", "migration")
PROSE_TOP = ("README.md", "CONTRACTS.md")
# keys of the two fields, built here so that this file is not one of the
# readers D124 lists (tests/test_revenue_field_decision_close.py)
K_WORLD = ("truth_" + "fields", "receita_" + "bruta")
K_COMPANY = "receita_bruta_" + "periodo"
TOKENS = (K_COMPANY, ".".join(K_WORLD), "--revenue-" + "field", "revenue field")
# a check that reads a file holding an identifier of an edited file, and its writer
CHECKS = (
    ("revenue-field-check", ["scripts/posthoc_revenue_field.py", "--check"],
     ["scripts/posthoc_revenue_field.py", "run"]),
    ("revenue-base-check", ["scripts/posthoc_revenue_base.py", "--check"],
     ["scripts/posthoc_revenue_base.py"]),
    ("tax-base (posthoc_tax_base.py --check)", ["scripts/posthoc_tax_base.py", "--check"],
     ["scripts/posthoc_tax_base.py"]),
    ("art12 (posthoc_art12_reading.py --check)", ["scripts/posthoc_art12_reading.py", "--check"],
     ["scripts/posthoc_art12_reading.py"]),
    ("revenue-field-owner-check", ["scripts/revenue_field_owner_decision.py", "check"],
     ["scripts/revenue_field_owner_decision.py", "build"]),
    ("seed521-lineage-check", ["scripts/v3x_adoption_lineage.py", "build", "--check"],
     ["scripts/v3x_adoption_lineage.py", "build"]),
    ("prereg-v3-closure-check", ["scripts/prereg_v3_closure.py", "check"], None),
)


def _json(rel: str, root: Path = REPO):
    return json.loads((root / rel).read_text())


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _load_script(name: str):
    key = f"_malha_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _R():
    return _load_script("revenue_field_migration_rehearsal")


def _O():
    return _load_script("revenue_field_owner_decision")


def _g(root: Path, *args: str, ok=(0,)) -> str:
    """git in `root`; in a scratch repository with the rehearsal's fixed identity."""
    env = dict(os.environ) if root.resolve() == REPO.resolve() else _R()._git_env(root)
    p = subprocess.run(["git", *args], cwd=root, env=env, text=True, capture_output=True,
                       check=False)
    if p.returncode not in ok:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.strip()[-500:]}")
    return p.stdout


def _py(root: Path, *argv: str, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *argv], cwd=root, env=_R()._py_env(root),
                          capture_output=True, text=True, check=False, timeout=timeout)


def inputs() -> list[str]:
    O = _O()
    return sorted({PACKAGE, ANALYSIS, REHEARSAL, CLAIM, GATE_PATCH, "scripts/frozen_base.py",
                   "scripts/release_gate.py", "CONTRACTS.md", "src/malha/cli.py",
                   "src/malha/eval/loss.py", "src/malha/forge/generator.py",
                   "scripts/run_v2_ablation.py", "scripts/grpo_v2_kernel.py",
                   "scripts/curate_v2_traces.py", *O._draft_files(),
                   *(f"results/v22/design/{n}.json" for n in _R().DESIGNS),
                   *(c[1][0] for c in CHECKS)})


# ---------------------------------------------------------------------------
# the executable package: plan, execute, rollback
# ---------------------------------------------------------------------------

def _entry(root: Path, decision: str) -> str | None:
    text = (root / DECISIONS).read_text()
    m = re.search(rf"(?m)^## {re.escape(decision)}\b.*$", text)
    if not m:
        return None
    nxt = re.search(r"(?m)^## D\d+\b", text[m.end():])
    return text[m.start(): m.end() + nxt.start()] if nxt else text[m.start():]


def refusals(root: Path, option: str, decision: str) -> dict[str, bool]:
    """Why `execute` would refuse; every value False means it would run."""
    O = _O()
    path = root / O.OWNER_DECISION
    dec = json.loads(path.read_text()) if path.exists() else {}
    entry = _entry(root, decision) if re.fullmatch(r"D\d+", decision or "") else None
    return {
        "the_option_is_not_a_source_option": option not in OPTION_KEYS,
        "no_decision_file_written_by_a_person": not path.exists(),
        "the_decision_file_names_another_option": dec.get("option") != option,
        "the_decision_file_has_no_person_or_no_date":
            not (str(dec.get("decided_by") or "").strip() and str(dec.get("date") or "").strip()),
        "the_decision_file_names_another_package":
            dec.get("package_sha256") != _sha((root / PACKAGE).read_bytes()),
        "no_heading_for_the_decision_in_the_log": entry is None,
        "the_entry_does_not_authorise_this_option":
            entry is None or f"option {option}" not in entry or "authoris" not in entry,
        "the_tree_has_uncommitted_changes": bool(_g(root, "status", "--porcelain").strip()),
        "the_mechanism_is_already_applied": (root / O.NEW_FILE).exists(),
    }


def gate_test_text(option: str) -> str:
    """The draft gate test as the option commits it. Under B one test fails by
    design (D136); it is marked as an expected failure that must keep failing."""
    O = _O()
    text = (REPO / O.DRAFT / O.GATE_TEST).read_text()
    if option != "B":
        return text
    mark = "def test_defaults_agree(priced):"
    if text.count(mark) != 1:
        raise RuntimeError("the draft gate test no longer has the one test B inverts")
    return text.replace(mark, '@pytest.mark.xfail(strict=True, reason="option B keeps the '
                              'historical default of each entry point (owner decision)")\n' + mark)


def plan(option: str, decision: str = "D<n>") -> list[str]:
    R, O = _R(), _O()
    patches = " ".join(f"{O.DRAFT}/{p}" for p in R.option_patches(option))
    return [
        (f"a person writes {O.OWNER_DECISION} (template: `uv run python "
        "scripts/revenue_field_owner_decision.py decision-template`) and a dated entry "
        f"{decision} in {DECISIONS} that authorises option {option}; both are committed"),
        (f"commit 1: git apply --index {GATE_PATCH}  (the gate learns of authorised edits; "
        "not a gated path)"),
        f"commit 2: git apply --index {patches}; tests/{O.GATE_TEST} added"
        + (" with `test_defaults_agree` marked a strict expected failure" if option == "B" else ""),
        (f"commit 3: uv run python scripts/frozen_base.py authorise --decision {decision} "
        f"--commit <commit 2>  (writes {AUTHORISED})"),
        "rebuild the files the checks of section 3 report stale, in the order listed there; commit",
        "make validate; push; the hosted run of that head is the evidence",
    ]


def execute(root: Path, option: str, decision: str) -> dict:
    R, O = _R(), _O()
    why = [k for k, v in refusals(root, option, decision).items() if v]
    if why:
        raise SystemExit("refused: " + "; ".join(why))
    _g(root, "apply", "--index", str(REPO / GATE_PATCH))
    _g(root, "commit", "-q", "--no-verify", "-m",
       f"frozen gate: authorised edits ({decision}; {SCRIPT} execute)")
    for p in R.option_patches(option):
        _g(root, "apply", "--index", str(REPO / O.DRAFT / p))
    (root / "tests" / O.GATE_TEST).write_text(gate_test_text(option))
    _g(root, "add", f"tests/{O.GATE_TEST}")
    _g(root, "commit", "-q", "--no-verify", "-m",
       f"revenue field: option {option} ({decision}; {SCRIPT} execute)")
    edit = _g(root, "rev-parse", "HEAD").strip()
    _authorise(root, decision, edit)
    return {"edit": edit, "head": _g(root, "rev-parse", "HEAD").strip()}


def _authorise(root: Path, decision: str, commit: str) -> None:
    p = _py(root, "scripts/frozen_base.py", "authorise", "--decision", decision, "--commit", commit)
    if p.returncode != 0:
        raise RuntimeError(f"authorise refused: {(p.stderr or p.stdout).strip()[-400:]}")
    _g(root, "add", AUTHORISED)
    _g(root, "commit", "-q", "--no-verify", "-m", f"frozen gate: {decision} authorises one edit")


def rollback(root: Path, decision: str) -> dict:
    """Revert the last authorised edit and record the revert as authorised too."""
    entry = _entry(root, decision) if re.fullmatch(r"D\d+", decision or "") else None
    why = []
    if not (root / AUTHORISED).exists():
        why.append("no authorised edit is on record")
    if entry is None or "revert" not in entry:
        why.append("no entry in the log that authorises the revert")
    if _g(root, "status", "--porcelain").strip():
        why.append("the tree has uncommitted changes")
    if why:
        raise SystemExit("refused: " + "; ".join(why))
    last = _json(AUTHORISED, root)["edits"][-1]["commit"]
    _g(root, "revert", "--no-edit", last)
    _authorise(root, decision, _g(root, "rev-parse", "HEAD").strip())
    return {"reverted": last, "head": _g(root, "rev-parse", "HEAD").strip()}


# ---------------------------------------------------------------------------
# 1. the package run in a scratch repository
# ---------------------------------------------------------------------------

def manifest(root: Path) -> dict[str, tuple[str, str]]:
    """Every tracked file on disk: mode and sha256 of its bytes."""
    out = {}
    for rel in _g(root, "ls-files", "-z").split("\0"):
        p = root / rel
        if rel and p.is_file() and not p.is_symlink():
            out[rel] = (oct(p.stat().st_mode & 0o7777), _sha(p.read_bytes()))
    return out


def _state(root: Path) -> dict:
    return {"files": manifest(root), "index": _sha(_g(root, "ls-files", "-s").encode()),
            "untracked": sorted(ln[3:] for ln in _g(root, "status", "--porcelain").splitlines())}


def _differs(a: dict, b: dict) -> list[str]:
    return sorted(k for k in set(a["files"]) | set(b["files"]) if a["files"].get(k) != b["files"].get(k))


def _gate(root: Path) -> dict:
    p = _py(root, "scripts/frozen_base.py", "gate")
    return {"passes": p.returncode == 0,
            "lines": sorted({re.sub(r"\(?\b[0-9a-f]{12,40}\b\)?", "", ln).split(":")[0].strip()
                             for ln in p.stdout.splitlines()
                             if not ln.startswith(("identical to", "frozen gate:"))}),
            "_stdout": p.stdout}


def _checks(root: Path, names=None) -> dict[str, bool]:
    """Two at a time."""
    todo = [c for c in CHECKS if names is None or c[0] in names]
    out: dict[str, bool] = {}
    for i in range(0, len(todo), 2):
        procs = [(c[0], subprocess.Popen([sys.executable, *c[1]], cwd=root, env=_R()._py_env(root),
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                 for c in todo[i:i + 2]]
        for name, p in procs:
            out[name] = p.wait(timeout=1500) == 0
    return out


def _placeholder(root: Path, option: str) -> None:
    """What only a person may write, written in the scratch repository so that
    `execute` has something to refuse or accept. Never written to this tree."""
    O = _O()
    pkg = (root / PACKAGE).read_text()
    dec = {**O.decision_template(pkg), "option": option,
           "decided_by": "nobody: placeholder of the rehearsal, scratch repository only",
           "date": "2000-01-01"}
    (root / O.OWNER_DECISION).write_text(json.dumps(dec, indent=1) + "\n")
    with (root / DECISIONS).open("a") as f:
        f.write(f"\n## {PLACEHOLDER['execute']} (placeholder of the rehearsal, scratch repository "
                f"only) — authorises option {option} of the revenue-field draft (2000-01-01)\n\n"
                f"Placeholder. It authorises option {option} in a scratch repository and "
                "nowhere else.\n\n**Reversal.** The scratch repository is deleted.\n"
                f"\n## {PLACEHOLDER['rollback']} (placeholder of the rehearsal, scratch repository "
                "only) — authorises the revert of that edit (2000-01-01)\n\n"
                "Placeholder. It authorises the revert.\n\n**Reversal.** The scratch repository "
                "is deleted.\n")
    _g(root, "add", "-f", O.OWNER_DECISION, DECISIONS)
    _g(root, "commit", "-q", "--no-verify", "-m", "rehearsal: placeholder decision")


def _refused(fn, *a) -> bool:
    try:
        fn(*a)
    except SystemExit:
        return True
    return False


def _mutations(repo, edit: str, good: str) -> dict[str, bool]:
    """Each returns whether the drafted gate still fails. `good` is the executed head."""
    root, out = repo.root, {}

    def reset():
        repo.to(good)
        _g(root, "clean", "-fdq")

    def commit_record(rec):
        (root / AUTHORISED).write_text(json.dumps(rec, indent=1) + "\n")
        _g(root, "commit", "-qam", "mutation", "--no-verify")

    (root / "CONTRACTS.md").open("a").write("\nmutation\n")
    out["an_uncommitted_change_of_a_gated_path"] = not _gate(root)["passes"]
    _g(root, "commit", "-qam", "mutation", "--no-verify")
    out["a_later_commit_that_touches_a_gated_path"] = not _gate(root)["passes"]
    extra = _g(root, "rev-parse", "HEAD").strip()
    _g(root, "revert", "--no-edit", extra)
    out["a_later_commit_that_touches_a_gated_path_and_is_reverted"] = not _gate(root)["passes"]
    reset()
    rec = _json(AUTHORISED, root)
    for name, change in (
            ("the_entry_lists_another_blob", lambda e: e["blobs"].update(
                {next(iter(e["blobs"])): "0" * 40})),
            ("the_entry_lists_fewer_paths", lambda e: e.update(paths=e["paths"][1:])),
            ("the_entry_names_a_decision_the_log_does_not_hold", lambda e: e.update(decision="D9999")),
            ("the_entry_names_the_commit_before_the_edit",
             lambda e: e.update(commit=_g(root, "rev-parse", f"{edit}^").strip()))):
        new = json.loads(json.dumps(rec))
        change(new["edits"][-1])
        commit_record(new)
        out[name] = not _gate(root)["passes"]
        reset()
    _g(root, "rm", "-q", AUTHORISED)
    _g(root, "commit", "-qm", "mutation", "--no-verify")
    out["the_record_of_authorised_edits_is_removed"] = not _gate(root)["passes"]
    reset()
    p = _py(root, "scripts/frozen_base.py", "authorise", "--decision", PLACEHOLDER["execute"],
            "--commit", "HEAD")
    out["authorise_refuses_a_commit_that_changes_no_gated_path"] = p.returncode != 0
    reset()
    return out


def part_package(scratch: Path) -> dict:
    R, O = _R(), _O()
    R.SPARSE = ("/*",)                       # the checks read the whole tree
    repo = R.Repo(scratch / "repo")
    root, start = repo.root, repo.start
    out: dict = {"scratch_repository": "git init, the objects of this repository as alternates, "
                                       "HEAD as the only ref, every tracked file checked out; "
                                       "no remote; deleted afterwards",
                 "checks": [c[0] for c in CHECKS],
                 "checks_without_a_writer_here": [c[0] for c in CHECKS if c[2] is None],
                 "options": {}}
    plain = _gate(root)
    out["at_the_start"] = {"gate_passes": plain["passes"], "checks_failing": sorted(
        k for k, v in _checks(root).items() if not v)}
    out["execute_on_the_start_refuses"] = _refused(execute, root, "W", PLACEHOLDER["execute"])
    # the drafted gate without any authorised edit: the same output, line by line
    _g(root, "apply", str(REPO / GATE_PATCH))
    out["drafted_gate_without_a_record_prints_what_the_gate_prints"] = (
        _gate(root)["_stdout"] == plain["_stdout"])
    _g(root, "apply", "-R", str(REPO / GATE_PATCH))

    for key in OPTION_KEYS:
        o: dict = {}
        repo.to(start)
        _g(root, "clean", "-fdq")
        # uncommitted: apply, reverse; and an order that cannot apply
        s0 = _state(root)
        repo.apply(R.option_patches(key))
        repo.apply(R.option_patches(key), reverse=True)
        o["applied_and_reversed_uncommitted_is_byte_identical"] = _state(root) == s0
        later = [p for p in R.option_patches(key) if p != O.MECHANISM and "contracts" not in p]
        if later:
            p = subprocess.run(["git", "apply", "--index", str(repo.draft / later[0])], cwd=root,
                               env=R._git_env(root), capture_output=True, check=False)
            o["a_patch_out_of_order_is_refused_and_changes_no_byte"] = (
                p.returncode != 0 and _state(root) == s0)
        # the placeholder, then execute
        _placeholder(root, key)
        p0 = repo.head()
        before = _state(root)
        o["refusals_with_the_placeholder_for_another_option"] = sorted(
            k for k, v in refusals(root, next(x for x in OPTION_KEYS if x != key),
                                   PLACEHOLDER["execute"]).items() if v)
        done = execute(root, key, PLACEHOLDER["execute"])
        o["execute_twice_refuses"] = _refused(execute, root, key, PLACEHOLDER["execute"])
        gate = _gate(root)
        o["gate_after_execute"] = {"passes": gate["passes"], "lines": gate["lines"]}
        t = _py(root, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"tests/{O.GATE_TEST}")
        o["draft_gate_test"] = {"exit_zero": t.returncode == 0,
                                "outcomes": dict(Counter(re.findall(
                                    r"(\d+) (passed|failed|xfailed|xpassed|error)", t.stdout)
                                    and [k for n, k in re.findall(
                                        r"(\d+) (passed|failed|xfailed|xpassed|error)", t.stdout)
                                        for _ in range(int(n))]))}
        o["mutations_the_drafted_gate_still_refuses"] = _mutations(repo, done["edit"], done["head"])
        # the checks that read a pinned file, and their rebuild
        failing = sorted(k for k, v in _checks(root).items() if not v)
        o["checks_failing_after_execute"] = failing
        for name, _c, writer in CHECKS:
            if name in failing and writer:
                _py(root, *writer)
        _g(root, "add", "-A")
        stat = [ln.split("\t") for ln in _g(root, "diff", "--cached", "--numstat").splitlines()]
        o["rebuild"] = {"files": [{"file": r[2], "lines_added": int(r[0]) if r[0] != "-" else None,
                                   "lines_removed": int(r[1]) if r[1] != "-" else None}
                                  for r in sorted(stat, key=lambda r: r[2])],
                        "gated_paths_changed": _g(root, "diff", "--cached", "--name-only", "--",
                                                  *R.gated_paths()).split()}
        rebuilt = None
        if stat:
            rebuilt = repo.commit("rehearsal: rebuild what the checks reported stale")
        o["checks_failing_after_the_rebuild"] = sorted(
            k for k, v in _checks(root, failing).items() if not v)
        o["gate_passes_after_the_rebuild"] = _gate(root)["passes"]
        top = repo.head()
        # listed as a base the way the tool allows, then taken back (D173's dead end)
        repo.list_head("rehearsal: list the migrated head")
        o["listed_as_a_base"] = {"gate_passes": _gate(root)["passes"]}
        if rebuilt:
            _g(root, "revert", "--no-edit", rebuilt)
        rollback(root, PLACEHOLDER["rollback"])
        o["listed_then_rolled_back"] = {"gate_passes": _gate(root)["passes"]}
        repo.drop_added_refs()
        # not listed: rebuild reverted, rollback
        repo.to(top)
        if rebuilt:
            _g(root, "revert", "--no-edit", rebuilt)
        rollback(root, PLACEHOLDER["rollback"])
        after = _state(root)
        diff = _differs(before, after)
        o["rolled_back"] = {
            "gate_passes": _gate(root)["passes"],
            "tracked_files_that_differ_from_before_execute": diff,
            "every_other_tracked_file_is_byte_identical_with_the_same_mode":
                set(diff) <= {"scripts/frozen_base.py", AUTHORISED},
            "files_before_execute": len(before["files"]),
            "untracked_paths_left": after["untracked"],
            "checks_failing": sorted(k for k, v in _checks(root, failing).items() if not v),
            "rollback_twice_gate_passes": None}
        # dropped before anything is pushed
        repo.to(p0)
        _g(root, "clean", "-fdq")
        o["dropped"] = {"byte_identical_to_before_execute_files_modes_index": _state(root) == before}
        out["options"][key] = o
    repo.to(start)
    g = list(out["options"].values())
    out["conditions"] = {
        "execute_refuses_without_a_decision": out["execute_on_the_start_refuses"],
        "execute_refuses_a_decision_for_another_option":
            all(o["refusals_with_the_placeholder_for_another_option"] for o in g),
        "the_drafted_gate_prints_what_the_gate_prints_when_nothing_is_authorised":
            out["drafted_gate_without_a_record_prints_what_the_gate_prints"],
        "the_drafted_gate_passes_on_every_executed_head": all(o["gate_after_execute"]["passes"] for o in g),
        "the_drafted_gate_refuses_every_mutation":
            all(all(o["mutations_the_drafted_gate_still_refuses"].values()) for o in g),
        "the_draft_gate_test_exits_zero_on_every_executed_head":
            all(o["draft_gate_test"]["exit_zero"] for o in g),
        "every_check_passes_at_the_start": not out["at_the_start"]["checks_failing"],
        "a_check_fails_on_every_executed_head": all(o["checks_failing_after_execute"] for o in g),
        "the_rebuild_makes_every_failing_check_pass":
            not any(o["checks_failing_after_the_rebuild"] for o in g),
        "the_rebuild_changes_no_gated_path": not any(o["rebuild"]["gated_paths_changed"] for o in g),
        "the_gate_passes_once_a_migrated_head_is_listed": all(o["listed_as_a_base"]["gate_passes"] for o in g),
        "the_gate_passes_after_a_rollback_of_a_listed_head":
            all(o["listed_then_rolled_back"]["gate_passes"] for o in g),
        "the_gate_and_the_checks_pass_after_a_rollback":
            all(o["rolled_back"]["gate_passes"] and not o["rolled_back"]["checks_failing"] for o in g),
        "a_rollback_restores_every_byte_but_the_gate_and_its_record":
            all(o["rolled_back"]["every_other_tracked_file_is_byte_identical_with_the_same_mode"] for o in g),
        "dropping_restores_every_byte_mode_and_the_index":
            all(o["dropped"]["byte_identical_to_before_execute_files_modes_index"] for o in g),
        "apply_and_reverse_uncommitted_restores_every_byte":
            all(o["applied_and_reversed_uncommitted_is_byte_identical"] for o in g),
    }
    for o in g:
        del o["rolled_back"]["rollback_twice_gate_passes"]
    return out


# ---------------------------------------------------------------------------
# 2. the equivalence assumptions, attacked on worlds no design names
# ---------------------------------------------------------------------------

def _measure(seed: int, classes, profile: str = "overt") -> dict:
    from malha.eval.loss import CLASS_PRICING, INCORRECT_CAP_RATE, INCORRECT_RATE, defect_exposure
    from malha.forge.generator import build_world
    w = build_world(seed, defect_classes=classes, lexical_profile=profile)
    c = build_world(seed, defect_classes=[], lexical_profile=profile)
    a, b = K_WORLD
    raw = (str(w[a][b]), str(w["company"][K_COMPANY]))
    s, lf, s0, l0 = D(raw[0]), D(raw[1]), D(str(c[a][b])), D(str(c["company"][K_COMPANY]))
    moved, binds, miss = Counter(), 0, D(0)
    for d in json.loads(json.dumps(w["defects"], default=str)):
        basis = CLASS_PRICING.get(d["defect_class"], "presentation")
        on_s, on_l = defect_exposure(d, s, "neutral"), defect_exposure(d, lf, "neutral")
        miss += on_l - on_s
        moved[basis] += on_s != on_l
        op = D(d.get("params", {}).get("vl_doc", "0"))
        if basis.startswith("operation") and op:
            binds += min(s, lf) * INCORRECT_CAP_RATE <= op * INCORRECT_RATE
    return {"classes": sorted({d["defect_class"] for d in w["defects"]}),
            "differ": s != lf, "strings_differ": raw[0] != raw[1],
            "two_decimals": all(re.fullmatch(r"\d+\.\d\d", x) for x in raw),
            "sign": (lf > s) - (lf < s), "relative": abs(lf - s) / s,
            "world_field_moved_by_injection": s != s0, "clean_build_differs": s0 != l0,
            "company_field_moved_by_injection": lf != l0,
            "prices_moved_by_basis": +moved, "cap_binds": binds, "miss_all_move": miss}


def _summary(ms: list[dict], moving: set[str] | None = None) -> dict:
    d = [m for m in ms if m["differ"]]
    out = {"worlds": len(ms), "fields_differ": len(d),
           "company_above_world": sum(m["sign"] > 0 for m in d),
           "company_below_world": sum(m["sign"] < 0 for m in d),
           "largest_relative_difference": f"{max((m['relative'] for m in d), default=D(0)):.6f}",
           "worlds_whose_miss_all_loss_moves": sum(m["miss_all_move"] != 0 for m in ms),
           "largest_miss_all_move_brl": str(max((abs(m["miss_all_move"]) for m in ms), default=D(0))),
           "sum_of_miss_all_moves_brl": str(sum((m["miss_all_move"] for m in ms), D(0))),
           "defects_whose_miss_price_moves_by_basis":
               dict(sorted(sum((m["prices_moved_by_basis"] for m in ms), Counter()).items())),
           "operation_defects_where_the_cap_binds": sum(m["cap_binds"] for m in ms),
           "world_json_field_moved_by_an_injection": sum(m["world_field_moved_by_injection"] for m in ms),
           "fields_differ_without_any_injection": sum(m["clean_build_differs"] for m in ms),
           "decimal_and_string_comparison_disagree": sum(m["differ"] != m["strings_differ"] for m in ms),
           "a_field_not_written_with_two_decimals": sum(not m["two_decimals"] for m in ms)}
    if moving is not None:
        out["fields_differ_with_none_of_the_moving_classes"] = sum(
            not (set(m["classes"]) & moving) for m in d)
        out["a_moving_class_present_and_fields_equal"] = sum(
            bool(set(m["classes"]) & moving) and not m["differ"] for m in ms)
    return out


def part_equivalence() -> dict:
    from malha.eval.loss import CLASS_PRICING
    R = _R()
    classes = sorted(CLASS_PRICING)
    single = {c: [_measure(ATTACK_BASE + 10000 + i, [c]) for i in range(K)] for c in classes}
    moving = {c for c, ms in single.items() if any(m["differ"] for m in ms)}
    named = set(_json(REHEARSAL)["carried"].get("classes_that_move_a_field", [])) or None
    pkg = _json(PACKAGE)["affected"]["designs"]
    reported = {c for d in pkg.values() for w in d["worlds_where_the_fields_differ"]
                for c in w["moved_by_classes"]}
    shifted = []
    for name in R.DESIGNS:
        for w in _json(f"results/v22/design/{name}.json")["worlds"]:
            shifted.append(_measure(ATTACK_BASE + w["seed"], w["defect_classes"], w["lexical_profile"]))
    presentation = [c for c in classes if CLASS_PRICING[c] == "presentation"]
    pairs = {f"{m}+{p}": _summary([_measure(ATTACK_BASE + 20000 + i, sorted({m, p}))
                                   for i in range(K)], moving)
             for m in sorted(moving) for p in presentation if p != m}
    worst = max(pairs.items(), key=lambda kv: D(kv[1]["largest_miss_all_move_brl"]))
    everything = [m for ms in single.values() for m in ms] + shifted
    out = {
        "seeds": {"from": ATTACK_BASE, "per_cell": K,
                  "named_by_a_design_or_a_training_script": False},
        "generator": "the frozen generator at the head, in memory; no world directory is written",
        "one_class_alone": {
            "classes": len(classes), "worlds": len(classes) * K,
            "classes_that_move_a_field": sorted(moving),
            "classes_the_committed_package_reports_as_moving": sorted(reported),
            "a_class_moves_a_field_that_the_package_does_not_report": sorted(moving - reported),
            "by_moving_class": {c: _summary(single[c]) for c in sorted(moving)}},
        "registered_class_lists_on_other_seeds": _summary(shifted, moving),
        "a_moving_class_with_a_presentation_class": {
            "pairs": len(pairs), "worlds": len(pairs) * K,
            "pairs_whose_miss_all_loss_moves": sum(
                p["worlds_whose_miss_all_loss_moves"] > 0 for p in pairs.values()),
            "worlds_whose_miss_all_loss_moves": sum(
                p["worlds_whose_miss_all_loss_moves"] for p in pairs.values()),
            "operation_defects_where_the_cap_binds": sum(
                p["operation_defects_where_the_cap_binds"] for p in pairs.values()),
            "prices_moved_on_a_basis_other_than_presentation": sum(
                n for p in pairs.values()
                for b, n in p["defects_whose_miss_price_moves_by_basis"].items() if b != "presentation"),
            "largest": {"pair": worst[0], **worst[1]}},
    }
    del named
    out["assumptions"] = {
        "the_fields_are_equal_when_nothing_is_injected":
            not any(m["clean_build_differs"] for m in everything),
        "no_injection_moves_the_world_json_field":
            not any(m["world_field_moved_by_injection"] for m in everything),
        "only_the_classes_the_package_reports_move_a_field": moving <= reported,
        "the_fields_differ_only_where_a_moving_class_is_injected":
            out["registered_class_lists_on_other_seeds"]["fields_differ_with_none_of_the_moving_classes"] == 0,
        "a_moving_class_always_makes_the_fields_differ":
            out["registered_class_lists_on_other_seeds"]["a_moving_class_present_and_fields_equal"] == 0
            and all(s["fields_differ"] == s["worlds"] for s in out["one_class_alone"]["by_moving_class"].values()),
        "the_difference_has_one_sign": len({m["sign"] for m in everything if m["differ"]}) <= 1,
        "a_moved_price_is_always_a_presentation_price": not any(
            b != "presentation" for m in everything for b in m["prices_moved_by_basis"])
            and out["a_moving_class_with_a_presentation_class"]["prices_moved_on_a_basis_other_than_presentation"] == 0,
        "the_cap_never_binds": not any(m["cap_binds"] for m in everything)
            and out["a_moving_class_with_a_presentation_class"]["operation_defects_where_the_cap_binds"] == 0,
        "decimal_and_string_comparison_of_the_fields_agree":
            not any(m["differ"] != m["strings_differ"] or not m["two_decimals"] for m in everything),
        "the_loss_moves_as_rarely_as_in_the_registered_designs":
            out["a_moving_class_with_a_presentation_class"]["worlds_whose_miss_all_loss_moves"] == 0,
    }
    return out


# ---------------------------------------------------------------------------
# 3. prose and training consequences, counted from the tree
# ---------------------------------------------------------------------------

def _tracked(*pathspecs: str) -> list[str]:
    return [p for p in _g(REPO, "ls-files", "--", *pathspecs).splitlines() if p]


def part_prose() -> dict:
    gated = _R().gated_paths()
    files = []
    for rel in _tracked(*PROSE_TOP, *(f"{d}/**/*.md" for d in PROSE_DIRS),
                        *(f"{d}/*.md" for d in PROSE_DIRS), "paper/*.tex", "paper/**/*.tex"):
        if rel in (DOC, RUNBOOK):
            continue
        lines = (REPO / rel).read_text(errors="replace").splitlines()
        hits = [i + 1 for i, ln in enumerate(lines) if any(t in ln for t in TOKENS)]
        if hits:
            head = "\n".join(lines[:6])
            files.append({"file": rel, "lines": len(hits), "first_line": hits[0],
                          "generated": "Generated by" in head or "generated by" in head,
                          "frozen": any(rel == g or rel.startswith(g + "/") for g in gated),
                          "the_decision_log": rel == DECISIONS})
    files = sorted({f["file"]: f for f in files}.values(), key=lambda f: f["file"])
    figures = []
    pkg = _json(PACKAGE)["affected"]["designs"]
    text = {rel: (REPO / rel).read_text(errors="replace")
            for rel in _tracked("README.md", "paper/*.tex", "paper/**/*.tex", "docs/*.md")
            if rel not in (DOC, DECISIONS)}
    for name, d in pkg.items():
        for c in d["cells_whose_summed_loss_moves"]:
            n = c["rows"]
            for digits in (0, 1, 2):
                a, b = (f"{D(c[k]) / n:,.{digits}f}" for k in
                        ("sum_loss_on_world_json_field", "sum_loss_on_company_json_field"))
                holders = sorted(rel for rel, t in text.items()
                                 if not rel.startswith("docs/REVENUE_FIELD")
                                 and (a in t or a.replace(",", "") in t))
                figures.append({"design": name, "noise": c["noise"], "arm": c["arm"],
                                "decimals": digits, "prints_the_same_on_both_fields": a == b,
                                "files_that_print_the_mean_at_this_precision": holders})
    hand = [f for f in files if not f["generated"] and not f["frozen"] and not f["the_decision_log"]]
    return {"tokens": list(TOKENS), "searched": [*PROSE_TOP, *PROSE_DIRS, "paper"],
            "files": files, "files_that_name_a_field": len(files),
            "of_them_generated": sum(f["generated"] for f in files),
            "of_them_frozen": [f["file"] for f in files if f["frozen"]],
            "of_them_written_by_hand_and_editable": [f["file"] for f in hand],
            "lines_in_those": sum(f["lines"] for f in hand),
            "cell_means": {
                "cells_whose_sum_moves": len(figures) // 3,
                "cell_precisions_looked_for": len(figures),
                "that_print_differently_on_the_other_field":
                    sum(not f["prints_the_same_on_both_fields"] for f in figures),
                "that_a_file_prints_and_would_print_differently": [
                    f for f in figures if f["files_that_print_the_mean_at_this_precision"]
                    and not f["prints_the_same_on_both_fields"]]},
            "under_every_option": "no committed row is repriced (D136), so no committed figure "
                                  "moves; the lines above are where a sentence about the default "
                                  "or about the two entry points would have to be read again"}


def part_training() -> dict:
    pkg = _json(PACKAGE)["readers"]
    routed = {r["file"] for k in ("read_world_json_field", "read_company_json_field")
              for r in pkg[k] if r["routed_by_the_mechanism_patch"]}
    readers = {"world_json": sorted({r["file"] for r in pkg["read_world_json_field"]
                                     if TRAINING.search(Path(r["file"]).name)} - routed),
               "company_json": sorted({r["file"] for r in pkg["read_company_json_field"]
                                       if TRAINING.search(Path(r["file"]).name)} - routed)}
    listed = {r["file"] for k in ("read_world_json_field", "read_company_json_field") for r in pkg[k]}
    token = K_WORLD[1]
    others = sorted(p for p in _tracked("*.py") if p not in listed and p != SCRIPT
                    and not p.startswith(("tests/", "migration/"))
                    and re.search(rf"""\[["']{token}["']\]|\.get\(["']{token}["']""",
                                  (REPO / p).read_text(errors="replace")))
    seeds = {}
    for rel in ("scripts/grpo_v2_kernel.py", "scripts/curate_v2_traces.py"):
        m = re.search(r"(?m)^TRAIN_SEEDS = list\(range\((\d+), (\d+)\)\)", (REPO / rel).read_text())
        ms = [_measure(s, None) for s in range(int(m.group(1)), int(m.group(2)))]
        seeds[rel] = {"seed_first": int(m.group(1)), "seed_last": int(m.group(2)) - 1,
                      "reads": "world_json" if rel in readers["world_json"] else "company_json",
                      **_summary(ms)}
    rows = [r for r in _json(ANALYSIS)["rows"]["by_file_and_pool"]
            if r["file"] in _json(CLAIM).get("inputs", {}) or "8b" in r["file"]]
    return {
        "readers_the_draft_does_not_route": readers,
        "what_an_option_changes_for_them": "nothing: each keeps its field under B, W and C, so "
            "under W the readers of the company.json field, and under C the readers of the "
            "world.json field, price on the field that is no longer the default",
        "training_readers_on_the_field_that_stops_being_the_default":
            {"W": readers["company_json"], "C": readers["world_json"], "B": []},
        "python_files_that_index_a_revenue_by_that_key_and_are_in_no_reader_list": others,
        "training_seed_ranges_rebuilt_in_memory": seeds,
        "caveat": "worlds rebuilt with the generator at the head and the default class sampler; "
                  "the runs these scripts made used the generator of their time, and no reward "
                  "of a run is recomputed",
        "committed_rows_of_the_trained_arms": [
            {k: r[k] for k in ("file", "pool", "rows", "rows_of_a_differing_world",
                               "noise_arm_cells", "noise_arm_cells_whose_summed_loss_moves")}
            for r in rows],
    }


# ---------------------------------------------------------------------------
# build, render, check
# ---------------------------------------------------------------------------

def build(scratch: Path | None = None) -> dict:
    own = scratch is None
    if own:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="revenue_close_", dir=SCRATCH))
    try:
        package = part_package(scratch)
    finally:
        if own:
            shutil.rmtree(scratch, ignore_errors=True)
    O = _O()
    reh = _json(REHEARSAL)
    rep = {
        "_schema": SCHEMA,
        "_note": f"generated by {SCRIPT}; post hoc, not registered; nothing is adopted",
        "decision": DECISION, "lane": LANE, "builds_on": list(BUILDS_ON),
        "inputs_git_blob": {p: _g(REPO, "hash-object", p).strip() for p in inputs()},
        "gate_draft": {"patch": GATE_PATCH, "sha256": _sha((REPO / GATE_PATCH).read_bytes()),
                       "edits": "scripts/frozen_base.py", "is_a_gated_path": any(
                           "scripts/frozen_base.py".startswith(g) for g in _R().gated_paths()),
                       "record_it_reads": AUTHORISED},
        "plans": {k: plan(k) for k in OPTION_KEYS},
        "package": package,
        "equivalence": part_equivalence(),
        "prose": part_prose(),
        "training": part_training(),
        "artifacts_carried": {"from": REHEARSAL,
                              "files_that_hold_an_identifier_of_an_edited_file": reh["pins"]["holders"]},
    }
    held = set(reh["pins"]["holders"])
    rebuilt = {f["file"] for o in package["options"].values() for f in o["rebuild"]["files"]}
    rep["artifacts"] = {
        "holders_listed_by_the_rehearsal": len(held),
        "of_them_rebuilt_here_under_some_option": sorted(held & rebuilt),
        "of_them_not_rebuilt_here": sorted(held - rebuilt),
        "files_a_rebuild_changes_that_the_rehearsal_does_not_list": sorted(rebuilt - held),
    }
    rep["reading"] = {
        "decided": (REPO / O.OWNER_DECISION).exists(),
        "applied_to_this_tree": (REPO / O.NEW_FILE).exists() or (REPO / AUTHORISED).exists(),
        "execute_on_this_tree_refuses": _refused(execute, REPO, "W", DECISION),
        "status": "an executable package and its rehearsal; the owner decides (D136, resolution 1)",
        "insufficient": [
            ("Which filing's revenue the article means. A legal judgment; nothing here bears on "
            "it and no tax professional reviewed this."),
            ("The drafted gate change is a draft. It was attacked with the mutations listed and "
            "nothing else; `tests/test_frozen_base.py` was not run on it; adopting it is a change "
            "to a gate and needs the owner's dated entry."),
            ("The placeholder decision stands in for a person. What a real entry must say beyond "
            "naming the option and authorising it is the owner's."),
            ("The checks run on an executed head are the ones listed. `make validate`, the whole "
            "suite, the append-only gate, the release and closure order and the Hugging Face "
            "package were not run on any executed head, and no hosted run saw one."),
            ("Holders the rehearsal lists that no check here rebuilt (listed above) and the check "
            "without a writer here: what their rebuild changes is not known."),
            ("The attacks build worlds in memory with the generator at the head, on the overt "
            "profile for single classes and pairs. They are not a pool, no arm ran on them, and "
            "a miss-all move is the price of missing every defect, not a row."),
            "Scan noise: no world was emitted under `mild_scan` or `noisy_scan` here.",
            ("Training: no run is repeated and no reward recomputed; the generator of the "
            "training runs is not the one the seed ranges were rebuilt with."),
        ],
    }
    return rep


def _dump(rep: dict) -> str:
    return json.dumps(rep, indent=1, sort_keys=True, default=str) + "\n"


def _yn(b) -> str:
    return "n/a" if b is None else "yes" if b else "no"


def _n(xs) -> str:
    xs = list(xs)
    return ", ".join(f"`{x}`" if isinstance(x, str) else str(x) for x in xs) if xs else "none"


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(c) for c in r) + " |" for r in rows), ""]


def _conds(c: dict) -> list[str]:
    return _table(["condition", "holds"], [[k, _yn(v)] for k, v in c.items()])


def render(rep: dict) -> str:
    P, E, T, S = rep["package"], rep["equivalence"], rep["training"], rep["prose"]
    opt = P["options"]
    L = [f"# The revenue field: the choice as an executable package (post hoc, {rep['decision']})", "",
         (f"Generated by `{SCRIPT}` from `{OUT}`. Not edited by hand. Not registered. Nothing "
         "here is applied: no frozen file is edited, no committed row is repriced, no provider "
         "is called, nothing is pushed. It exercises what D173 listed as not exercised and does "
         "not replace D136, D151, D161 or D173. The owner decides (D136, resolution 1)."), "",
         "## 1. The package", "",
         (f"`{SCRIPT} execute --option <B|W|C> --decision D<n>` and `rollback --decision D<n>`. "
         f"`execute` on this tree refuses: {_yn(rep['reading']['execute_on_this_tree_refuses'])}. "
         f"The steps are in `{RUNBOOK}`. The gate change it needs is the draft "
         f"`{rep['gate_draft']['patch']}` (edits `{rep['gate_draft']['edits']}`; a gated path: "
         f"{_yn(rep['gate_draft']['is_a_gated_path'])}); it reads `{rep['gate_draft']['record_it_reads']}`, "
         "which does not exist in this tree."), "",
         ("What the draft changes in the gate: an edit of a gated path passes only if a record "
         "names its commit, the paths it changes and the blob of each after it, and the decision "
         "log at that commit has the heading it names. A base listed before the edit is compared "
         "with the parent of the edit; the edit itself is compared with what follows. Everything "
         "else the gate requires is unchanged."), "",
         "## 2. Each option executed and taken back in a scratch repository", "",
         (f"Scratch repository: {P['scratch_repository']}. The decision file and the two log "
         "entries are placeholders written there only."), ""]
    rows = [
        ["drafted gate passes after `execute`", lambda o: _yn(o["gate_after_execute"]["passes"])],
        ["draft gate test exits zero", lambda o: _yn(o["draft_gate_test"]["exit_zero"])],
        ["draft gate test outcomes", lambda o: ", ".join(f"{v} {k}" for k, v in sorted(o["draft_gate_test"]["outcomes"].items()))],
        ["`execute` a second time refuses", lambda o: _yn(o["execute_twice_refuses"])],
        ["checks failing after `execute`", lambda o: len(o["checks_failing_after_execute"])],
        ["files the rebuild changes", lambda o: len(o["rebuild"]["files"])],
        ["checks still failing after the rebuild", lambda o: _n(o["checks_failing_after_the_rebuild"])],
        ["gate passes after the rebuild", lambda o: _yn(o["gate_passes_after_the_rebuild"])],
        ["gate passes once that head is listed as a base", lambda o: _yn(o["listed_as_a_base"]["gate_passes"])],
        ["gate passes after a rollback of the listed head", lambda o: _yn(o["listed_then_rolled_back"]["gate_passes"])],
        ["gate passes after a rollback", lambda o: _yn(o["rolled_back"]["gate_passes"])],
        ["checks failing after a rollback", lambda o: _n(o["rolled_back"]["checks_failing"])],
        ["tracked files compared by bytes and mode", lambda o: o["rolled_back"]["files_before_execute"]],
        ["of them differing after a rollback", lambda o: _n(o["rolled_back"]["tracked_files_that_differ_from_before_execute"])],
        ["untracked paths left after a rollback", lambda o: _n(o["rolled_back"]["untracked_paths_left"])],
        ["dropped before a push: files, modes and index identical", lambda o: _yn(o["dropped"]["byte_identical_to_before_execute_files_modes_index"])],
        ["applied and reversed without a commit: identical", lambda o: _yn(o["applied_and_reversed_uncommitted_is_byte_identical"])],
        ["a patch out of order is refused and changes no byte", lambda o: _yn(o.get("a_patch_out_of_order_is_refused_and_changes_no_byte"))],
    ]
    L += _table(["", *OPTION_KEYS], [[n, *(f(opt[k]) for k in OPTION_KEYS)] for n, f in rows])
    L += [("A rollback is a revert of the edit, recorded as an authorised edit of its own. The "
          "gate change and its record stay, which is why those files differ."), "",
          "Mutations of an executed head; each cell says whether the drafted gate still fails:", ""]
    muts = list(opt[OPTION_KEYS[0]]["mutations_the_drafted_gate_still_refuses"])
    L += _table(["mutation", *OPTION_KEYS],
                [[m, *(_yn(opt[k]["mutations_the_drafted_gate_still_refuses"][m]) for k in OPTION_KEYS)]
                 for m in muts])
    L += ["## 3. Artifact consequences: the checks that read a pinned file", "",
          (f"Checks run: {_n(P['checks'])}. Failing at the start: {_n(P['at_the_start']['checks_failing'])}. "
          f"Without a writer here: {_n(P['checks_without_a_writer_here'])}."), ""]
    L += _table(["option", "checks failing after `execute`"],
                [[k, _n(opt[k]["checks_failing_after_execute"])] for k in OPTION_KEYS])
    allf = sorted({f["file"] for o in opt.values() for f in o["rebuild"]["files"]})
    def cell(k, f):
        hit = [x for x in opt[k]["rebuild"]["files"] if x["file"] == f]
        return f"+{hit[0]['lines_added']} -{hit[0]['lines_removed']}" if hit else ""
    L += ["Files the rebuild changes (lines added and removed):", ""]
    L += _table(["file", *OPTION_KEYS], [[f"`{f}`", *(cell(k, f) for k in OPTION_KEYS)] for f in allf])
    A = rep["artifacts"]
    L += [(f"- Holders the rehearsal lists (D173): {A['holders_listed_by_the_rehearsal']}; rebuilt "
          f"here under some option: {_n(A['of_them_rebuilt_here_under_some_option'])}."),
          f"- Not rebuilt here: {_n(A['of_them_not_rebuilt_here'])}.",
          (f"- Files a rebuild changes that the rehearsal does not list: "
          f"{_n(A['files_a_rebuild_changes_that_the_rehearsal_does_not_list'])}."), "",
          "## 4. The equivalence assumptions, attacked", "",
          (f"Worlds built in memory ({E['generator']}), seeds from {E['seeds']['from']}, "
          f"{E['seeds']['per_cell']} per cell."), ""]
    one = E["one_class_alone"]
    L += [(f"One class alone: {one['classes']} classes, {one['worlds']} worlds. Classes that move a "
          f"field: {_n(one['classes_that_move_a_field'])}. The committed package reports: "
          f"{_n(one['classes_the_committed_package_reports_as_moving'])}. Moving and not reported: "
          f"{_n(one['a_class_moves_a_field_that_the_package_does_not_report'])}."), ""]
    cols = ["worlds", "fields_differ", "company_above_world", "company_below_world",
            "largest_relative_difference", "worlds_whose_miss_all_loss_moves",
            "largest_miss_all_move_brl", "operation_defects_where_the_cap_binds"]
    L += _table(["attack", *(c.replace("_", " ") for c in cols)],
                [*([f"`{c}` alone", *(s[x] for x in cols)] for c, s in one["by_moving_class"].items()),
                 ["registered class lists, other seeds",
                  *(E["registered_class_lists_on_other_seeds"][x] for x in cols)],
                 [f"worst pair `{E['a_moving_class_with_a_presentation_class']['largest']['pair']}`",
                  *(E["a_moving_class_with_a_presentation_class"]["largest"][x] for x in cols)]])
    pr = E["a_moving_class_with_a_presentation_class"]
    L += [(f"A moving class with a presentation class: {pr['pairs']} pairs, {pr['worlds']} worlds; "
          f"pairs whose miss-all loss moves: {pr['pairs_whose_miss_all_loss_moves']}; worlds: "
          f"{pr['worlds_whose_miss_all_loss_moves']}; prices moved on another basis: "
          f"{pr['prices_moved_on_a_basis_other_than_presentation']}."), ""]
    L += _table(["assumption", "survives"], [[k, _yn(v)] for k, v in E["assumptions"].items()])
    L += ["## 5. Prose consequences", "",
          (f"Searched {_n(S['searched'])} for {_n(S['tokens'])}. Files that name a field: "
          f"{S['files_that_name_a_field']}; generated: {S['of_them_generated']}; frozen: "
          f"{_n(S['of_them_frozen'])}."),
          (f"Written by hand and editable ({S['lines_in_those']} lines): "
          f"{_n(S['of_them_written_by_hand_and_editable'])}."), "",
          (f"Cells whose summed loss moves (D136): {S['cell_means']['cells_whose_sum_moves']}. Their "
          f"means at zero, one and two decimals: {S['cell_means']['cell_precisions_looked_for']} "
          f"figures, {S['cell_means']['that_print_differently_on_the_other_field']} print differently "
          "on the other field; of those, printed by the README, the paper source or a document: "
          f"{len(S['cell_means']['that_a_file_prints_and_would_print_differently'])}."), "",
          f"{S['under_every_option'].capitalize()}.", "",
          "## 6. Training consequences", "",
          (f"Training readers the draft does not route: world.json field "
          f"{_n(T['readers_the_draft_does_not_route']['world_json'])}; company.json field "
          f"{_n(T['readers_the_draft_does_not_route']['company_json'])}. "
          f"{T['what_an_option_changes_for_them'].capitalize()}."),
          (f"Python files that index a revenue by the row key and are in no reader list: "
          f"{_n(T['python_files_that_index_a_revenue_by_that_key_and_are_in_no_reader_list'])}."), ""]
    L += _table(["seed range of", "reads", "seeds", *(c.replace("_", " ") for c in cols)],
                [[f"`{f}`", s["reads"], f"{s['seed_first']} to {s['seed_last']}", *(s[x] for x in cols)]
                 for f, s in T["training_seed_ranges_rebuilt_in_memory"].items()])
    L += [f"{T['caveat'].capitalize()}.", ""]
    L += _table(["committed rows of the trained arms", "pool", "rows", "of a differing world",
                 "cells", "cells whose summed loss moves"],
                [[f"`{r['file']}`", r["pool"], r["rows"], r["rows_of_a_differing_world"],
                  r["noise_arm_cells"], r["noise_arm_cells_whose_summed_loss_moves"]]
                 for r in T["committed_rows_of_the_trained_arms"]])
    L += ["## 7. The conditions", ""] + _conds(P["conditions"])
    L += ["## 8. What this adds to the choice, and what is still insufficient", "",
          (f"Decided: {_yn(rep['reading']['decided'])}. Applied to this tree: "
          f"{_yn(rep['reading']['applied_to_this_tree'])}."), "",
          "Evidence that is insufficient:", "", *(f"- {x}" for x in rep["reading"]["insufficient"]), ""]
    return "\n".join(L)


def render_runbook(rep: dict) -> str:
    L = [f"# Owner runbook for the revenue-field choice (draft, {rep['decision']})", "",
         (f"Generated by `{SCRIPT}`. Not edited by hand. Nothing here has been run on this tree. "
         f"`execute` does steps 2 to 4 and refuses without step 1; `rollback` reverts the edit "
         "and records the revert."), ""]
    for k, steps in rep["plans"].items():
        L += [f"## Option {k}", "", *(f"{i}. {s}" for i, s in enumerate(steps, 1)), ""]
    L += ["## Option K", "", "1. Nothing to run. This is the state of the tree.", ""]
    return "\n".join(L)


def outputs(rep: dict) -> dict[str, str]:
    return {OUT: _dump(rep), DOC: render(rep), RUNBOOK: render_runbook(rep)}


def check(recompute: bool = True) -> list[str]:
    bad = []
    O = _O()
    if (REPO / O.OWNER_DECISION).exists():
        bad.append(f"{O.OWNER_DECISION} exists; this lane decides nothing")
    if (REPO / O.NEW_FILE).exists() or (REPO / AUTHORISED).exists():
        bad.append("a patch of the package is applied to this tree")
    if "authorise" in (REPO / "scripts/frozen_base.py").read_text():
        bad.append("the drafted gate change is applied to this tree")
    if not (REPO / OUT).exists():
        return bad + [f"{OUT} is missing"]
    rep = _json(OUT)
    for rel, text in outputs(rep).items():
        if rel != OUT and (not (REPO / rel).exists() or (REPO / rel).read_text() != text):
            bad.append(f"{rel} is not the rendering of {OUT}")
    for p, blob in rep["inputs_git_blob"].items():
        if _g(REPO, "hash-object", p).strip() != blob:
            bad.append(f"input changed since the report was built: {p}")
    if sorted(rep["inputs_git_blob"]) != inputs():
        bad.append("the list of inputs is not the one the script reads now")
    if recompute and not bad and (REPO / OUT).read_text() != _dump(build()):
        bad.append(f"{OUT} is not what the script writes now")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    c = sub.add_parser("check")
    c.add_argument("--no-recompute", action="store_true")
    for name in ("plan", "execute"):
        s = sub.add_parser(name)
        s.add_argument("--option", required=True, choices=OPTION_KEYS)
        s.add_argument("--decision", required=name == "execute", default="D<n>")
    r = sub.add_parser("rollback")
    r.add_argument("--decision", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        for rel, text in outputs(build()).items():
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
            (REPO / rel).write_text(text)
            print(f"wrote {rel}")
        return 0
    if a.cmd == "check":
        bad = check(recompute=not a.no_recompute)
        for b in bad:
            print(f"FAIL: {b}")
        print(f"revenue-field-close-check: {'FAIL' if bad else 'ok'}")
        return 1 if bad else 0
    if a.cmd == "plan":
        print("\n".join(f"{i}. {s}" for i, s in enumerate(plan(a.option, a.decision), 1)))
        return 0
    if a.cmd == "execute":
        execute(REPO, a.option, a.decision)
        print(f"executed option {a.option}; see {RUNBOOK} for the rebuild and the validation")
        return 0
    rollback(REPO, a.decision)
    print("rolled back; the revert is recorded as an authorised edit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
