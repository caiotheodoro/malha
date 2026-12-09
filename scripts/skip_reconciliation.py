"""Why two receipts of the same tree can skip a different number of tests (D127).

A receipt of scripts/ci_validate.py names each skipped test and the reason pytest gave.
The count alone is not comparable between receipts: a skip can depend on the committed
contents, on a file under results/ci/ (which the content hash leaves out), on which git
objects the clone fetched, or on a tool of the machine. The wave-5 closing receipts differ
for two of those reasons at once; the counts are in the generated files, not here.

This script keeps three things apart:

  SITES   every place under tests/ that can skip, each with the cause it is declared
          under. The scan of tests/ must equal this list: a new skip needs a cause.
  CAUSES  what each cause depends on (its axis) and whether two receipts with the same
          content hash may differ in it.
  the reconciliation of the archived receipts (results/ci/<wave>/), written to
          results/ci/SKIP_RECONCILIATION.json and .md. Every count, set difference and
          evidence line is computed from the receipts and from git; nothing is typed.

    uv run python scripts/skip_reconciliation.py                  # write the two files
    uv run python scripts/skip_reconciliation.py --check          # the gate (make skip-reconcile-check)
    uv run python scripts/skip_reconciliation.py explain A.json [B.json ...]   # any receipts, printed
    uv run python scripts/skip_reconciliation.py probe            # which causes are active in this clone

The gate fails when a skip site is undeclared, when a receipt under results/ci/ (slot
included) has a skip no declared site explains, when receipts of one content hash differ
in a skip whose cause is the committed contents, when the evidence computed from git
contradicts what a receipt recorded, or when the committed files are not this rendering.

Since D147 the gate also fails when a test is skipped in every archived receipt of one
content hash under a cause that may differ between receipts: a difference is explained by
its cause, but a skip no receipt differs in was not run by anyone on that content, and the
reconciliation of differences never sees it. The slot is not held to this (the local
receipt is committed before the hosted ones exist); `explain` prints it for any receipts.

The committed files are about the archive only. Like results/ci/INDEX.json they do not
depend on HEAD or on the slot; the slot is checked where it is read and never rendered.
No receipt, record or test is changed by this script, and it is no step of ci_validate.py:
the gate runs inside the test suite (tests/test_skip_reconciliation.py).
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D127"
SCHEMA = "malha-skip-reconciliation/1"
CI_DIR = "results/ci"
OUT_JSON = f"{CI_DIR}/SKIP_RECONCILIATION.json"
OUT_MD = f"{CI_DIR}/SKIP_RECONCILIATION.md"
RECEIPT_NAMES = ("validation_receipt.json", "github_actions_receipt.json",
                 "github_actions_full_receipt.json")
FRESH_RECORD = "fresh_clone_run.json"
FRESH_RECORD_PATH = f"{CI_DIR}/{FRESH_RECORD}"
CLOSURE = "results/provenance/prereg_v3_closure.json"
WORKFLOW = ".github/workflows/repro.yml"

# axis -> (what it depends on, may two receipts with one content hash differ in it)
AXES = {
    "content": ("a tracked file the content hash covers", False),
    "ci_layer": (f"a file under {CI_DIR}/, which the content hash leaves out", True),
    "clone": ("which commits, tags and other objects the clone fetched", True),
    "machine": ("a tool installed on the machine", True),
}

CAUSES = {
    "fresh_clone_record_absent": {
        "axis": "ci_layer",
        "what": f"`{FRESH_RECORD_PATH}` is not in the tree. It is written about a commit after "
                "the run on that commit, so the commit a closing receipt names never has it "
                "unless an earlier wave left one, and the commit after it does.",
        "hosted": "skips on the commit the receipts were run on; runs on the commit that carries the record",
        "local_fresh_clone": "the same: it depends on the tree, not on the clone",
    },
    "closure_object_not_fetched": {
        "axis": "clone",
        "what": "two files the recorded `prereg-v3` tag reaches are neither in the tree nor "
                f"embedded (`{CLOSURE}`, `public_locator`); they are in a commit that only another "
                "public branch reaches. A clone that fetched that branch resolves them from git.",
        "hosted": "does not skip: `actions/checkout` with `fetch-depth: 0` fetches every branch",
        "local_fresh_clone": "skips: `scripts/fresh_clone_receipt.py` fetches the commit, the frozen "
                             "base and the tags, and the holding commit is an ancestor of neither",
    },
    "history_absent": {
        "axis": "clone",
        "what": "a commit a committed file names is not in the clone (shallow clone, or a "
                "commit no fetched ref reaches)",
        "hosted": "does not skip (`fetch-depth: 0`)",
        "local_fresh_clone": "does not skip when the named commits are ancestors of the commit or of the frozen base",
    },
    "tag_absent": {
        "axis": "clone",
        "what": "a tag a test reads is not in the clone",
        "hosted": "does not skip for a pushed tag; a tag that is not on the remote is absent there",
        "local_fresh_clone": "depends on the tags of the source repository",
    },
    "git_absent": {
        "axis": "machine",
        "what": "no `git` binary, or the tree is not a clone",
        "hosted": "does not skip",
        "local_fresh_clone": "does not skip",
    },
    "tesseract_absent": {
        "axis": "machine",
        "what": "no Tesseract with the `por` language data",
        "hosted": "does not skip: the bootstrap installs the pinned build",
        "local_fresh_clone": "does not skip: the same bootstrap runs in the clone",
    },
    "artifact_not_committed": {
        "axis": "content",
        "what": "a generated file the content hash covers is not committed yet",
        "hosted": "the same on every runner: it depends on the tree",
        "local_fresh_clone": "the same on every runner",
    },
    # added at the wave-14 integration (D211) for two sites of the D207 lane's tests
    "pdftotext_absent": {
        "axis": "machine",
        "what": "no `pdftotext` binary (poppler-utils), so a committed PDF is not read as text",
        "hosted": "the `fresh-clone-tex` job installs poppler-utils and does not skip; the `fresh-clone` "
                  "job installs none and skips unless its image carries one",
        "local_fresh_clone": "depends on the machine: the bootstrap does not install poppler-utils",
    },
    # added at the wave-27 integration (D361) for one site of the D347 lane's tests
    "pdffonts_absent": {
        "axis": "machine",
        "what": "no `pdffonts` binary (poppler-utils), so the fonts of a committed PDF are not read",
        "hosted": "the `fresh-clone-tex` job installs poppler-utils and does not skip; the `fresh-clone` "
                  "job installs none and skips unless its image carries one",
        "local_fresh_clone": "depends on the machine: the bootstrap does not install poppler-utils",
    },
    # added at the wave-7 integration (D130) for one site of the D122 lane's tests
    "artifact_names_no_case": {
        "axis": "content",
        "what": "a committed artifact lists no case of the kind the test needs to pick one from",
        "hosted": "the same on every runner: it depends on the tree",
        "local_fresh_clone": "the same on every runner",
    },
}

# (file, enclosing function or assigned name, reason with `*` for each formatted part, cause)
SITES = (
    ("tests/test_floors_ocr.py", "needs_tesseract", "tesseract binary with por traineddata not found",
     "tesseract_absent"),
    ("tests/test_fresh_clone_receipt.py", "test_committed_record_matches_the_committed_local_receipt",
     "no fresh-clone record is committed", "fresh_clone_record_absent"),
    ("tests/test_frozen_base.py", "test_committed_record_against_this_clone",
     "shallow clone: a listed base is absent (the frozen_gate step fails there)", "history_absent"),
    ("tests/test_hf_artifacts.py", "test_committed_index_rebuilds_from_its_commit", "commit * is not in this clone (shallow?)", "history_absent"),
    ("tests/test_hf_artifacts.py", "test_committed_index_names_a_commit_in_the_history_of_head",
     "commit * is not in this clone (shallow?)", "history_absent"),
    ("tests/test_legacy_seed521_diagnosis.py",
     "test_historical_tree_regenerates_the_committed_world_defects", "tag prereg-v2 not present in this clone",
     "tag_absent"),
    ("tests/test_prereg_v3_closure.py", "test_dropping_a_finding_is_caught_when_the_file_is_resolvable",
     "no git: the gate-refused files are not resolvable", "git_absent"),
    ("tests/test_prereg_v3_closure.py", "test_dropping_a_finding_is_caught_when_the_file_is_resolvable",
     "the public ref that holds the gate-refused files is not fetched here", "closure_object_not_fetched"),
    ("tests/test_prereg_v3_closure.py", "test_reconstruct_rebuilds_the_recorded_tag_object_and_pushes_nothing",
     "no git", "git_absent"),
    ("tests/test_prereg_v3_owner_package.py", "needs_git", "needs git and a clone", "git_absent"),
    ("tests/test_prereg_v3_owner_package.py", "rebuilt",
     "the public ref that holds two files of the closure is not fetched here", "closure_object_not_fetched"),
    # the wave-8 execution pack (lane `preregv3-owner-execution-pack`): the same two causes
    ("tests/test_prereg_v3_execution_pack.py", "needs_git", "needs git and a clone", "git_absent"),
    ("tests/test_prereg_v3_execution_pack.py", "test_guarded_push_and_rollback_against_a_scratch_remote",
     "the public ref that holds two files of the closure is not fetched here", "closure_object_not_fetched"),
    ("tests/test_prereg_v3_proof.py", "test_hand_computed_blob_identifiers_are_gits",
     "needs the git binary and a clone", "git_absent"),
    ("tests/test_prereg_v3_proof.py", "test_object_code_on_real_tags_of_this_clone",
     "needs the git binary and a clone", "git_absent"),
    ("tests/test_prereg_v3_proof.py", "test_object_code_on_real_tags_of_this_clone", "* is not in this clone",
     "tag_absent"),
    ("tests/test_prereg_v3_proof.py", "needs_git", "needs the git binary", "git_absent"),
    ("tests/test_receipt_archive.py", "needs_history", "the archived commits are not in this clone",
     "history_absent"),
    ("tests/test_receipt_archive.py", "later", "the archived commits are not in this clone", "history_absent"),
    # wave-13 lane w12-closure-slot-archive-design (D190)
    ("tests/test_slot_transition.py", "pytestmark", "the archived commits are not in this clone", "history_absent"),
    # wave-13 lane fp-blind-adjudication-owner-packet (D196), declared at the integration (D200):
    # the test compares with the remote-tracking ref of the wave-12 branch, which a clone of
    # one branch does not fetch
    ("tests/test_v22_fp_adjudication_absence.py", "test_nothing_of_d116_d163_d172_or_d181_is_edited",
     "the wave-12 integrated head is not in this clone", "history_absent"),
    # wave-11 lane w6-w7-release-record-reconciliation (D171), declared at the integration (D176)
    ("tests/test_release_record_ledger.py", "pytestmark",
     "a shallow clone does not hold the pushed heads of the earlier waves", "history_absent"),
    ("tests/test_release_packaging.py", "test_committed_index_rebuilds_from_its_commit", "commit * is not in this clone (shallow?)", "history_absent"),
    ("tests/test_skip_reconciliation.py", "committed",
     "a commit the reconciliation names is not in this clone", "history_absent"),
    ("tests/test_v22_fp_protocol.py",
     "test_pinned_blob_ids_are_those_of_the_commit_the_pin_names", "the pinned commit is not in this clone", "history_absent"),
    ("tests/test_v22_table_writers.py",
     "test_committed_writers_report_is_about_this_rebuild_script_and_is_clean", "* is not committed: run `make writers-audit` (D106)",
     "artifact_not_committed"),
    ("tests/test_v3x_seed521_adoption.py", "art", "results/v3x_seed521/ADOPTION.json is not built yet",
     "artifact_not_committed"),
    ("tests/test_v3x_seed521_adoption.py", "test_protocol_was_committed_before_the_artifact", "history not available (shallow or uncommitted)",
     "history_absent"),
    ("tests/test_v3x_seed521_overlay.py", "test_protocol_was_committed_before_the_report", "history not available (shallow or uncommitted)",
     "history_absent"),
    # sites of the D121/D122 lane's tests, declared at the wave-7 integration (D130): the
    # lane that wrote them and the lane that wrote this list did not see each other
    ("tests/test_v3x_migration_check.py", "test_protocol_was_committed_before_the_report",
     "history not available (shallow or uncommitted)", "history_absent"),
    ("tests/test_h5_wording_qualification.py", "test_the_committed_pdf_carries_the_qualification",
     ("pdftotext is not on this machine: the PDF is not read here; make arxiv-check compares "
      "the committed PDF with the source"), "pdftotext_absent"),
    ("tests/test_h5_wording_qualification.py",
     "test_negative_control_a_pdf_phrase_that_is_not_in_the_pdf_is_reported",
     "pdftotext is not on this machine", "pdftotext_absent"),
    ("tests/test_paper_preflight.py", "test_figure_5_pdf_has_embedded_truetype_outlines_and_no_type3_font",
     ("pdffonts is not on this machine: the figure fonts are not read here; "
      "make paper-preflight-check reads them where poppler-utils is installed"), "pdffonts_absent"),
    ("tests/test_w13_adversarial_audit.py", "pytestmark", "the audited head is not in this clone",
     "history_absent"),
    ("tests/test_w14_adversarial_audit.py", "pytestmark", "the audited head is not in this clone",
     "history_absent"),
    ("tests/test_w15_adversarial_audit.py", "pytestmark", "the audited head is not in this clone",
     "history_absent"),
    ("tests/test_w16_adversarial_audit.py", "pytestmark", "the audited head is not in this clone",
     "history_absent"),
    ("tests/test_w17_adversarial_audit.py", "pytestmark", "the audited head is not in this clone",
     "history_absent"),
    # wave-28 lane checkoutshape-brittle-tests-repair: the rebuild of the wave-25 audit
    # reads historical commits, their ancestry and the wave-25 remote-tracking ref; the
    # rest of that test module still runs when a partial clone does not fetch them
    ("tests/test_w25_ready_verifier_integration_audit.py", "rebuilt",
     "the wave-25 audit history or remote branch ref is not in this clone: *", "history_absent"),
    # added at the wave-28 integration (D371) for one site of the D366 lane's tests
    ("tests/test_w27_findings110_mapping_repair.py",
     "test_wave28_direct_execution_manifest_is_conformant_hash_only_evidence_when_present",
     "first recorder bootstrap run has not written the manifest yet", "artifact_not_committed"),
    # wave-29 lane author-email-history-boundary-control (D377): the ledger rebuild and
    # the forward control read the commits the pinned boundary reaches; the synthetic
    # controls of that module still run when a partial clone does not hold them
    ("tests/test_author_email_history_boundary.py", "rebuilt",
     "the author-e-mail boundary history is not in this clone: *", "history_absent"),
    # wave-29 lane releaseordering-wave16-receipts-endgame (D379): the packet is rebuilt
    # against the pinned wave-28 integrated head; declared at the wave-29 integration (D381)
    ("tests/test_w29_releaseordering_wave16_receipts_endgame.py", "rec",
     "the pinned wave-28 head is not in this clone", "history_absent"),
    ("tests/test_v3x_migration_check.py", "test_pinned_tests_file_is_for_the_committed_patches",
     "migration/gen3_draft/PINNED_TESTS.json not built", "artifact_not_committed"),
    ("tests/test_v3x_seed521_postanchor.py", "art",
     "results/v3x_seed521/ADOPTION_POSTANCHOR.json is not built yet", "artifact_not_committed"),
    ("tests/test_v3x_seed521_postanchor.py", "test_protocol_was_committed_before_the_artifact",
     "history not available (shallow or uncommitted)", "history_absent"),
    ("tests/test_v3x_seed521_postanchor.py", "test_one_world_the_artifact_names_is_priced_by_both_inputs",
     "the artifact names no frozen world whose loss depends on the input", "artifact_names_no_case"),
    ("tests/test_v3x_seed521_postanchor.py", "test_overlay_files_equal_the_blobs_of_the_merged_branch",
     "history not available (shallow, or the merge was flattened)", "history_absent"),
)


# ------------------------------------------------------------------ small helpers
def dumps(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str, root: Path = ROOT) -> tuple[int, bytes]:
    if shutil.which("git") is None:
        return 127, b""
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    return p.returncode, p.stdout


def has_commit(sha: str, root: Path = ROOT) -> bool:
    return git("cat-file", "-e", f"{sha}^{{commit}}", root=root)[0] == 0


def reason_regex(template: str) -> re.Pattern:
    return re.compile(".*".join(re.escape(part) for part in template.split("*")) + r"\Z", re.DOTALL)


# ------------------------------------------------------------------ the skip sites
def _reason(node: ast.expr | None) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "*" for v in node.values)
    return "*"


def _dotted(node: ast.expr) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


SKIP_CALLS = {"pytest.skip": "skip", "pytest.importorskip": "importorskip", "pytest.mark.skipif": "skipif",
              "pytest.mark.skip": "mark.skip", "pytest.xfail": "xfail", "pytest.mark.xfail": "mark.xfail",
              "unittest.skip": "unittest.skip", "unittest.skipIf": "unittest.skipIf",
              "unittest.skipUnless": "unittest.skipUnless"}

# Names that can hold the skip machinery itself. The scan is deliberately conservative
# about simple aliases: a name bound to one of these anywhere in a test file is read as
# that object throughout the file. Dynamic Python can always hide behind more machinery
# than a static scan can model; the ordinary rename forms are not allowed to disappear.
ALIAS_OBJECTS = set(SKIP_CALLS) | {"pytest", "pytest.mark", "unittest"}
PYTEST_EXPORTS = {"skip": "pytest.skip", "importorskip": "pytest.importorskip",
                  "xfail": "pytest.xfail", "mark": "pytest.mark"}
UNITTEST_EXPORTS = {"skip": "unittest.skip", "skipIf": "unittest.skipIf",
                    "skipUnless": "unittest.skipUnless"}


def _canonical_dotted(node: ast.expr, aliases: dict[str, str]) -> str:
    """The fully qualified object a simple dotted name or literal `getattr` can mean."""
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) >= 2 \
                and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
            base = _canonical_dotted(node.args[0], aliases)
            return f"{base}.{node.args[1].value}" if base else ""
        return ""
    raw = _dotted(node)
    if not raw:
        return ""
    first, *rest = raw.split(".")
    if first in aliases:
        return ".".join([aliases[first], *rest])
    return raw


def _alias_map(tree: ast.Module) -> dict[str, str]:
    """Imports and simple assignments that rename pytest/unittest or their skip members."""
    aliases = {"pytest": "pytest", "unittest": "unittest"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name in ("pytest", "unittest"):
                    aliases[a.asname or a.name] = a.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            exports = {"pytest": PYTEST_EXPORTS, "unittest": UNITTEST_EXPORTS}.get(node.module, {})
            for a in node.names:
                if a.name == "*":
                    aliases.update({name: canon for name, canon in exports.items()})
                elif a.name in exports:
                    aliases[a.asname or a.name] = exports[a.name]
    for _ in range(8):      # alias chains: pt = pytest; skip_it = pt.skip
        changed = False
        for node in ast.walk(tree):
            target, value = None, None
            if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                    and isinstance(node.targets[0], ast.Name):
                target, value = node.targets[0].id, node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
                target, value = node.target.id, node.value
            if target:
                canon = _canonical_dotted(value, aliases)
                if canon in ALIAS_OBJECTS and aliases.get(target) != canon:
                    aliases[target] = canon
                    changed = True
        if not changed:
            break
    return aliases


def scan_file(path: Path, rel: str) -> list[dict]:
    """Every call under one test file that can make pytest report a test as not run."""
    tree = ast.parse(path.read_text(), filename=rel)
    aliases = _alias_map(tree)
    out: list[dict] = []

    def visit(node: ast.AST, scope: str | None) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in node.decorator_list:
                kind = SKIP_CALLS.get(_canonical_dotted(d, aliases)) \
                    if isinstance(d, (ast.Attribute, ast.Name)) else None
                if kind:      # a bare `@pytest.mark.skip`: an attribute, not a call
                    out.append({"file": rel, "scope": node.name, "kind": kind, "reason": "*",
                                "line": d.lineno})
                visit(d, node.name)
            for child in node.body:
                visit(child, node.name)
            return
        if isinstance(node, ast.Assign) and scope is None and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            scope_here = node.targets[0].id
            visit(node.value, scope_here)
            return
        if isinstance(node, ast.Call):
            kind = SKIP_CALLS.get(_canonical_dotted(node.func, aliases))
            if kind:
                kw = {k.arg: k.value for k in node.keywords}
                arg = kw.get("reason") or kw.get("msg")
                if arg is None and kind in ("skip", "xfail", "unittest.skip") and node.args:
                    arg = node.args[0]
                if arg is None and kind in ("skipif", "unittest.skipIf", "unittest.skipUnless") \
                        and len(node.args) > 1:
                    arg = node.args[1]
                out.append({"file": rel, "scope": scope or "<module>", "kind": kind,
                            "reason": _reason(arg), "line": node.lineno})
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree, None)
    return out


def scan_sites(root: Path = ROOT) -> list[dict]:
    out: list[dict] = []
    for p in sorted((root / "tests").rglob("*.py")):
        out += scan_file(p, p.relative_to(root).as_posix())
    return out


def site_problems(root: Path = ROOT) -> list[str]:
    """The scan of tests/ against SITES, both ways. Line numbers are not compared."""
    out: list[str] = []
    for c in sorted({s[3] for s in SITES} - set(CAUSES)):
        out.append(f"SITES names the cause `{c}`, which CAUSES does not define")
    for c, v in CAUSES.items():
        if v["axis"] not in AXES:
            out.append(f"cause `{c}` has the unknown axis `{v['axis']}`")
    declared = {(f, s, r) for f, s, r, _ in SITES}
    if len(declared) != len(SITES):
        out.append("SITES lists one site twice")
    found = scan_sites(root)
    counts = Counter((s["file"], s["scope"], s["reason"]) for s in found)
    for key, n in sorted(counts.items()):
        if n > 1:
            f, scope, reason = key
            lines = ", ".join(str(s["line"]) for s in found
                              if (s["file"], s["scope"], s["reason"]) == key)
            out.append(f"{f}: `{scope}` has {n} skip sites with the reason \"{reason}\" "
                       f"(lines {lines}); one declared site cannot cover a hidden duplicate: "
                       "split the scopes or make the reasons distinct")
    seen = set(counts)
    for s in found:
        if (s["file"], s["scope"], s["reason"]) not in declared:
            out.append(f"{s['file']}:{s['line']}: `{s['kind']}` in `{s['scope']}` with the reason "
                       f"\"{s['reason']}\" is not in SITES of scripts/skip_reconciliation.py: "
                       "declare the cause it skips for")
    for f, s, r in sorted(declared - seen):
        out.append(f"SITES lists {f} `{s}` \"{r}\", which the scan of tests/ does not find")
    return out


def classify(test: str, reason: str) -> dict:
    """The declared site a receipt's skip belongs to: same test file, same reason text."""
    module = test.split("::")[0]
    file = module.replace(".", "/") + ".py"
    hits = sorted({(s, c) for f, s, r, c in SITES if f == file and reason_regex(r).match(reason)})
    causes = sorted({c for _, c in hits})
    if len(causes) != 1:
        return {"cause": None, "axis": None, "sites": [s for s, _ in hits],
                "problem": "no declared site in that file has this reason" if not causes
                else "sites with different causes share this reason"}
    return {"cause": causes[0], "axis": CAUSES[causes[0]]["axis"], "sites": [s for s, _ in hits]}


# ------------------------------------------------------------------ receipts
def load_receipt(path: Path, root: Path = ROOT) -> dict:
    data = path.read_bytes()
    r = json.loads(data)
    test_step = next((s for s in r.get("steps", []) if s.get("step") == "test" and s.get("tests")), None)
    tests = test_step["tests"] if test_step else None
    skipped = sorted(({"test": s["test"], "reason": s["reason"], **classify(s["test"], s["reason"])}
                      for s in (tests["skipped"] if tests else [])), key=lambda s: s["test"])
    try:
        rel = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        rel = path.name
    out = {"file": rel, "sha256": sha256(data), "runner": r.get("runner"), "tier": r.get("tier"),
           "commit": r.get("commit"), "content_tree_sha256": r.get("content_tree_sha256"),
           "frozen_base_commit": (r.get("frozen_base") or {}).get("commit"),
           "tests_recorded": tests is not None,
           "collected": tests["collected"] if tests else None,
           "passed": tests["passed"] if tests else None,
           "not_passed": len(tests["failed"]) + len(tests["errors"]) if tests else None,
           "n_skipped": len(skipped), "skipped": skipped}
    out["clone"] = clone_of(path, out, data)
    return out


def clone_of(path: Path, rec: dict, data: bytes) -> dict:
    """How the tree the receipt ran in was obtained, from files, never from the runner's word alone."""
    if rec["runner"] == "github-actions":
        rc, wf = git("show", f"{rec['commit']}:{WORKFLOW}") if rec["commit"] else (1, b"")
        if rc != 0:
            return {"profile": "hosted", "workflow_read": False}
        depths = re.findall(r"^\s*fetch-depth:\s*(\S+)\s*$", wf.decode(), re.MULTILINE)
        checkouts = len(re.findall(r"uses:\s*actions/checkout@", wf.decode()))
        return {"profile": "hosted", "workflow_read": True, "workflow": f"{rec['commit'][:12]}:{WORKFLOW}",
                "checkout_steps": checkouts, "fetch_depth": depths,
                "every_checkout_fetches_all_refs": checkouts > 0 and depths == ["0"] * checkouts}
    record = path.parent / FRESH_RECORD
    if record.is_file():
        fr = json.loads(record.read_text())
        if fr.get("receipt_sha256") == sha256(data):
            return {"profile": "local_fresh_clone", "record": FRESH_RECORD,
                    "record_is_about_this_receipt": True, "method": fr.get("clone", {}).get("method")}
    return {"profile": "local_unrecorded_clone"}


# ------------------------------------------------------------------ evidence from git
def _ancestors(commits: list[str]) -> set[str] | None:
    if not commits or not all(has_commit(c) for c in commits):
        return None
    rc, out = git("rev-list", *commits)
    return set(out.decode().split()) if rc == 0 else None


def evidence(cause: str, rec: dict, skipped: bool) -> dict:
    """What git says the receipt should have recorded for this cause; `agrees` is None when
    nothing here can tell. Computed only from commits the receipt names, so the answer is
    the same in any clone that holds them."""
    commit = rec["commit"]
    if not commit or not has_commit(commit):
        return {"agrees": None, "why": "the receipt's commit is not in this clone"}
    if cause == "fresh_clone_record_absent":
        present = git("cat-file", "-e", f"{commit}:{FRESH_RECORD_PATH}")[0] == 0
        return {"agrees": skipped == (not present), "expected_skip": not present,
                "why": f"`{FRESH_RECORD_PATH}` is {'in' if present else 'not in'} the tree of `{commit[:12]}`"}
    if cause == "closure_object_not_fetched":
        rc, raw = git("show", f"{commit}:{CLOSURE}")
        if rc != 0:
            return {"agrees": None, "why": f"`{CLOSURE}` is not in the tree of `{commit[:12]}`"}
        c = json.loads(raw)
        refused = sorted({f["blob"] for f in c["gate_scan"]["file_findings"]})
        blobs = [c["blobs"][b] for b in refused]
        if any(b.get("in_tree_at_export") or b.get("embedded") for b in blobs):
            return {"agrees": None, "why": "a gate-refused file is in the tree or embedded at that commit"}
        holders = sorted({(b.get("public_locator") or {}).get("commit") or "" for b in blobs})
        refs = sorted({r for b in blobs for r in (b.get("public_locator") or {}).get("refs", [])})
        base = {"gate_refused_files": len(refused), "holding_commits": [h[:12] for h in holders],
                "public_refs_the_closure_names": refs}
        profile = rec["clone"]["profile"]
        if profile == "hosted":
            if not rec["clone"].get("workflow_read"):
                return {**base, "agrees": None, "why": "the workflow of that commit is not readable here"}
            fetched = rec["clone"]["every_checkout_fetches_all_refs"] and bool(refs) and all(holders)
            return {**base, "agrees": skipped == (not fetched), "expected_skip": not fetched,
                    "why": (f"`{rec['clone']['workflow']}` checks out with `fetch-depth: "
                            f"{', '.join(rec['clone']['fetch_depth']) or 'default'}`, which "
                            f"{'fetches' if rec['clone']['every_checkout_fetches_all_refs'] else 'does not fetch'} "
                            f"every branch; the closure names the public ref(s) {', '.join(refs) or 'none'} "
                            "for the holding commit")}
        if profile == "local_fresh_clone":
            wanted = [commit] + ([rec["frozen_base_commit"]] if rec["frozen_base_commit"] else [])
            anc = _ancestors(wanted)
            if anc is None:
                return {**base, "agrees": None, "why": "the frozen base of the run is not in this clone"}
            reached = all(h in anc for h in holders)
            return {**base, "agrees": skipped == (not reached), "expected_skip": not reached,
                    "tags_not_evaluated": "the tag set of a clone is not determined by a commit",
                    "why": (f"the fresh clone fetched `{commit[:12]}`"
                            + (f", the frozen base `{rec['frozen_base_commit'][:12]}`"
                               if rec["frozen_base_commit"] else "")
                            + f" and the tags; the holding commit is "
                              f"{'an ancestor of one of them' if reached else 'an ancestor of neither'}")}
        return {**base, "agrees": None, "why": "no record says how this clone was made"}
    return {"agrees": None, "why": "no evidence rule for this cause; the declared cause is the explanation"}


# ------------------------------------------------------------------ reconciliation
def reconcile(receipts: list[dict]) -> dict:
    """Receipts grouped by content hash; inside a group every test that some receipts skip
    and others do not is a difference, and each difference needs a cause that may differ."""
    problems: list[str] = []
    for r in receipts:
        for s in r["skipped"]:
            if s["cause"] is None:
                problems.append(f"{r['file']}: skipped `{s['test']}` (\"{s['reason']}\"): {s['problem']}")
    groups: dict[str, list[dict]] = {}
    for r in receipts:
        if r["tests_recorded"]:
            groups.setdefault(r["content_tree_sha256"] or "none", []).append(r)
    out_groups = []
    for content in sorted(groups, key=lambda c: min(r["file"] for r in groups[c])):
        rs = sorted(groups[content], key=lambda r: r["file"])
        by_test: dict[str, dict] = {}
        for r in rs:
            for s in r["skipped"]:
                by_test.setdefault(s["test"], {})[r["file"]] = s
        diffs = []
        for test in sorted(by_test):
            if len(by_test[test]) == len(rs):
                continue
            causes = sorted({s["cause"] or "undeclared" for s in by_test[test].values()})
            cause = causes[0] if len(causes) == 1 else None
            axis = CAUSES[cause]["axis"] if cause in CAUSES else None
            per = []
            for r in rs:
                skipped = r["file"] in by_test[test]
                ev = evidence(cause, r, skipped) if cause in CAUSES else {"agrees": None, "why": "no declared cause"}
                per.append({"receipt": r["file"], "skipped": skipped, "evidence": ev})
            may = bool(axis) and AXES[axis][1]
            agrees = [p["evidence"]["agrees"] for p in per]
            if not may:
                verdict = "unexplained"
                problems.append(f"content {content[:12]}: `{test}` is skipped in "
                                f"{len(by_test[test])} of {len(rs)} receipts and its cause "
                                f"({cause or 'undeclared'}) may not differ between receipts of one content hash")
            elif False in agrees:
                verdict = "contradicted"
                problems.append(f"content {content[:12]}: `{test}`: git does not agree with "
                                + ", ".join(p["receipt"] for p in per if p["evidence"]["agrees"] is False))
            elif all(a is True for a in agrees):
                verdict = "explained_and_every_receipt_agrees_with_git"
            else:
                verdict = "explained_by_declared_cause"
            diffs.append({"test": test, "cause": cause, "axis": axis, "verdict": verdict, "receipts": per})
        content_sets = {r["file"]: sorted(s["test"] for s in r["skipped"] if s["axis"] == "content") for r in rs}
        out_groups.append({
            "content_tree_sha256": content,
            "commits": sorted({r["commit"] for r in rs}),
            "receipts": [{"file": r["file"], "runner": r["runner"], "tier": r["tier"], "commit": r["commit"],
                          "clone_profile": r["clone"]["profile"], "collected": r["collected"],
                          "passed": r["passed"], "n_skipped": r["n_skipped"],
                          "skipped_by_axis": {a: sum(1 for s in r["skipped"] if s["axis"] == a) for a in AXES}}
                         for r in rs],
            "skip_counts_differ": len({r["n_skipped"] for r in rs}) > 1,
            "skips_the_content_decides_are_equal": len({tuple(v) for v in content_sets.values()}) == 1,
            "differences": diffs,
            "every_difference_explained": all(d["verdict"].startswith("explained") for d in diffs),
        })
    commits_needed = sorted({r["commit"] for g in out_groups if g["differences"]
                             for r in receipts if r["file"] in {x["file"] for x in g["receipts"]}}
                            | {r["frozen_base_commit"] for g in out_groups if g["differences"]
                               for r in receipts if r["file"] in {x["file"] for x in g["receipts"]}
                               and r["frozen_base_commit"] and r["clone"]["profile"] == "local_fresh_clone"})
    return {"groups": out_groups, "problems": problems, "commits_needed": commits_needed}


def execution_cover(receipts: list[dict]) -> list[dict]:
    """Per content hash, each test some receipt skipped, with how many receipts of that
    content ran it (D147). A receipt lists its skipped tests by name and the others by
    count, so `ran` means collected by a receipt that does not list the test as skipped;
    it does not mean passed. `unexecuted` is a test every receipt of the content skipped."""
    groups: dict[str, list[dict]] = {}
    for r in receipts:
        if r["tests_recorded"]:
            groups.setdefault(r["content_tree_sha256"] or "none", []).append(r)
    out = []
    for content in sorted(groups, key=lambda c: min(r["file"] for r in groups[c])):
        rs = sorted(groups[content], key=lambda r: r["file"])
        by_test: dict[str, list[dict]] = {}
        for r in rs:
            for s in r["skipped"]:
                by_test.setdefault(s["test"], []).append({"receipt": r["file"], **s})
        for test in sorted(by_test):
            hits = by_test[test]
            axes = sorted({h["axis"] or "undeclared" for h in hits})
            ran_in = [r["file"] for r in rs if r["file"] not in {h["receipt"] for h in hits}]
            out.append({"content_tree_sha256": content, "test": test,
                        "causes": sorted({h["cause"] or "undeclared" for h in hits}), "axes": axes,
                        "receipts": len(rs), "skipped_in": [h["receipt"] for h in hits],
                        "ran_in": ran_in, "unexecuted": not ran_in,
                        # a skip the content decides is the same everywhere by definition;
                        # one on another axis could have been run by another clone or machine
                        "avoidable": any(a != "content" for a in axes)})
    return out


def cover_problems(receipts: list[dict]) -> list[str]:
    return [f"content {c['content_tree_sha256'][:12]}: `{c['test']}` is skipped in every one of "
            f"the {c['receipts']} receipt(s) of that content under {', '.join(c['causes'])} "
            f"(axis {', '.join(c['axes'])}): no receipt ran it"
            for c in execution_cover(receipts) if c["unexecuted"] and c["avoidable"]]


def archived_receipts(root: Path = ROOT) -> list[Path]:
    """Receipts under results/ci/<wave>/ at any depth; never the top-level slot."""
    ci = root / CI_DIR
    return sorted(p for name in RECEIPT_NAMES for p in ci.glob(f"*/**/{name}"))


def slot_receipts(root: Path = ROOT) -> list[Path]:
    return [p for name in RECEIPT_NAMES if (p := root / CI_DIR / name).is_file()]


def build(root: Path = ROOT) -> dict:
    receipts = [load_receipt(p, root) for p in archived_receipts(root)]
    rec = reconcile(receipts)
    used = sorted({s["cause"] for r in receipts for s in r["skipped"] if s["cause"]})
    return {
        "schema": SCHEMA, "decision": DECISION,
        "what": ("why the archived receipts skip different numbers of tests; generated by "
                 "scripts/skip_reconciliation.py from the receipts under results/ci/<wave>/ and from git; "
                 "not about HEAD and not about the top-level slot"),
        "axes": {a: {"depends_on": d, "may_differ_between_receipts_of_one_content_hash": m}
                 for a, (d, m) in AXES.items()},
        "causes_seen": {c: CAUSES[c] for c in used},
        "declared": {"sites": len(SITES), "causes": len(CAUSES),
                     "sites_by_cause": {c: sum(1 for s in SITES if s[3] == c) for c in sorted(CAUSES)}},
        "receipts": [{k: v for k, v in r.items() if k != "clone"} | {"clone": r["clone"]} for r in receipts],
        "groups": rec["groups"], "commits_needed": rec["commits_needed"],
        "problems": rec["problems"] + cover_problems(receipts),
    }


# ------------------------------------------------------------------ rendering
def render(idx: dict) -> str:
    L = ["# Skip counts of the archived receipts, reconciled (generated)", "",
         (f"Generated by `scripts/skip_reconciliation.py` ({idx['decision']}) from the receipts under "
         f"`{CI_DIR}/<wave>/` and from git; `--check` re-renders it. No figure below is typed. "
         f"The same data is in `{Path(OUT_JSON).name}`. It is about the archive, not about HEAD or the slot."), "",
         "## How to read a skip count", "",
         ("A count is comparable between two receipts only after each skip is put under its cause. "
         "A cause has an axis, and only one axis is fixed by the content hash a receipt names."), "",
         "| axis | a skip under it depends on | may differ between receipts of one content hash |",
         "|---|---|---|"]
    L += [f"| `{a}` | {v['depends_on']} | {'yes' if v['may_differ_between_receipts_of_one_content_hash'] else 'no'} |"
          for a, v in idx["axes"].items()]
    L += ["", (f"Declared in the script: {idx['declared']['sites']} skip sites under `tests/`, "
              f"{idx['declared']['causes']} causes. The causes the archived receipts recorded:"), ""]
    for c, v in idx["causes_seen"].items():
        L += [f"- `{c}` (axis `{v['axis']}`): {v['what']}", f"  - hosted job: {v['hosted']}",
              f"  - local fresh clone: {v['local_fresh_clone']}"]
    if not idx["causes_seen"]:
        L.append("- none: no archived receipt has a skip")
    for g in idx["groups"]:
        L += ["", f"## Content `{g['content_tree_sha256'][:12]}`", "",
              (f"Commits: {', '.join('`' + c[:12] + '`' for c in g['commits'])}. "
              f"Skip counts differ: {'yes' if g['skip_counts_differ'] else 'no'}. "
              f"Skips the content decides are the same in every receipt: "
              f"{'yes' if g['skips_the_content_decides_are_equal'] else 'NO'}. "
              f"Every difference explained: {'yes' if g['every_difference_explained'] else 'NO'}."), "",
              "| receipt | runner | tier | run on | clone | collected | passed | skipped | "
              + " | ".join(f"`{a}`" for a in idx["axes"]) + " |",
              "|---|---|---|---|---|---|---|---|" + "---|" * len(idx["axes"])]
        L += [f"| `{r['file']}` | {r['runner']} | {r['tier']} | `{r['commit'][:12]}` | `{r['clone_profile']}` | "
              f"{r['collected']} | {r['passed']} | {r['n_skipped']} | "
              + " | ".join(str(r["skipped_by_axis"][a]) for a in idx["axes"]) + " |" for r in g["receipts"]]
        for d in g["differences"]:
            L += ["", f"**`{d['test']}`**: cause `{d['cause']}`, axis `{d['axis']}`, `{d['verdict']}`.", "",
                  "| receipt | skipped | git says it should skip | because |", "|---|---|---|---|"]
            for p in d["receipts"]:
                e = p["evidence"]
                exp = {True: "yes", False: "no", None: "not decidable here"}[e.get("expected_skip")]
                L.append(f"| `{p['receipt']}` | {'yes' if p['skipped'] else 'no'} | {exp} | {e['why']} |")
    L += ["", "## Problems", ""]
    L += [f"- {p}" for p in idx["problems"]] or ["None."]
    L += ["", "## What this does not say", "",
          "- It does not say a skipped test would have passed. A skip is a check that did not run in that receipt.",
          ("- The hosted rows rest on the workflow file of the commit and on the public ref the closure names; "
          "the remote is not read."),
          "- The local rows do not evaluate tags: which tags a clone holds is not determined by a commit.",
          "- A receipt outside the archive is not in this file; `explain` prints the same reading for any receipt.",
          ""]
    return "\n".join(L)


def outputs(idx: dict) -> dict[str, str]:
    return {OUT_JSON: dumps(idx), OUT_MD: render(idx)}


# ------------------------------------------------------------------ commands
def check(root: Path = ROOT) -> list[str]:
    bad = site_problems(root)
    idx = build(root)
    bad += idx["problems"]
    missing = [c for c in idx["commits_needed"] if not has_commit(c)]
    if missing:
        bad.append("cannot recompute the evidence here: not in this clone: " + ", ".join(c[:12] for c in missing))
    else:
        for rel, text in outputs(idx).items():
            f = root / rel
            if not f.is_file():
                bad.append(f"{rel}: missing (run `make skip-reconcile`)")
            elif f.read_text() != text:
                bad.append(f"{rel}: not the rendering of the archived receipts (run `make skip-reconcile`)")
    slot = slot_receipts(root)
    if slot:
        bad += [f"slot: {p}" for p in reconcile([load_receipt(p, root) for p in slot])["problems"]]
    return bad


def cmd_explain(paths: list[str]) -> int:
    receipts = [load_receipt(Path(p).resolve()) for p in paths]
    rec = reconcile(receipts)
    for r in receipts:
        print(f"{r['file']}: runner {r['runner']}, tier {r['tier']}, commit {str(r['commit'])[:12]}, "
              f"clone {r['clone']['profile']}: collected {r['collected']}, skipped {r['n_skipped']}")
        for s in r["skipped"]:
            print(f"  - {s['test']}\n      reason: {s['reason']}\n      cause: {s['cause'] or 'UNDECLARED'}"
                  f" (axis {s['axis']})")
    for g in rec["groups"]:
        for d in g["differences"]:
            print(f"difference in content {g['content_tree_sha256'][:12]}: {d['test']}: {d['cause']} -> {d['verdict']}")
            for p in d["receipts"]:
                print(f"    {p['receipt']}: skipped={p['skipped']}; {p['evidence']['why']}")
    for c in execution_cover(receipts):
        where = (f"ran in {len(c['ran_in'])} of {c['receipts']} receipt(s) of content "
                 f"{c['content_tree_sha256'][:12]}")
        print(f"cover: {c['test']}: {where}"
              + ("" if c["ran_in"] else
                 ": NOT RUN by any of these receipts" if c["avoidable"] else
                 ": not run; the content decides this skip"))
    for p in rec["problems"]:
        print(f"PROBLEM: {p}")
    return 1 if rec["problems"] else 0


def cmd_probe() -> int:
    """Which causes are active in the clone this is run in. Prints; writes nothing."""
    have_git = shutil.which("git") is not None and (ROOT / ".git").exists()
    print(f"git_absent: {'ACTIVE' if not have_git else 'no'}")
    print(f"fresh_clone_record_absent: {'ACTIVE' if not (ROOT / FRESH_RECORD_PATH).is_file() else 'no'}")
    if have_git:
        shallow = git("rev-parse", "--is-shallow-repository")[1].decode().strip() == "true"
        print(f"history_absent: {'ACTIVE (shallow clone)' if shallow else 'not shallow; a named commit can still be unfetched'}")
        c = json.loads((ROOT / CLOSURE).read_text())
        refused = sorted({f["blob"] for f in c["gate_scan"]["file_findings"]})
        absent = [b for b in refused if git("cat-file", "-e", b)[0] != 0]
        print(f"closure_object_not_fetched: {'ACTIVE' if absent else 'no'} "
              f"({len(refused) - len(absent)} of {len(refused)} gate-refused files are in the object store)")
        tags = git("tag", "--list")[1].decode().split()
        print(f"tag_absent: tags here: {', '.join(tags) or 'none'}")
    print("tesseract_absent: see `make doctor`; tests/test_floors_ocr.py decides it with the pinned build")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    ex = sub.add_parser("explain")
    ex.add_argument("receipts", nargs="+")
    sub.add_parser("probe")
    sub.add_parser("sites")
    a = ap.parse_args()
    if a.cmd == "explain":
        return cmd_explain(a.receipts)
    if a.cmd == "probe":
        return cmd_probe()
    if a.cmd == "sites":
        bad = site_problems()
        print("\n".join(bad) if bad else f"skip sites: {len(SITES)} declared, the scan of tests/ finds the same")
        return 1 if bad else 0
    if a.check:
        bad = check()
        print("\n".join(bad) if bad else
              f"skip reconciliation: ok ({len(SITES)} sites declared; archive rendering current; slot explained)")
        return 1 if bad else 0
    idx = build()
    missing = [c for c in idx["commits_needed"] if not has_commit(c)]
    if missing:
        print("refusing to write: not in this clone: " + ", ".join(c[:12] for c in missing))
        return 2
    for rel, text in outputs(idx).items():
        (ROOT / rel).write_text(text)
        print(f"wrote {rel}")
    for p in idx["problems"]:
        print(f"PROBLEM: {p}")
    return 1 if idx["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
