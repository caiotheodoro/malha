"""The complete closure of the recorded prereg-v3 tag (D099): every identifier recomputed,
every file resolved, the release gates rerun over the tagged history, and a push verdict
that a program derives and a tampered file cannot change."""
from __future__ import annotations

import base64
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(key: str):
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


C = _load("prereg_v3_closure")
P = C.P
CLOSURE = json.loads((REPO / C.CLOSURE).read_text())
RECORD = json.loads((REPO / C.RECORD).read_text())
HAVE_GIT = shutil.which("git") is not None and (REPO / ".git").exists()


def _copy(tmp: Path, closure: dict | None = None) -> Path:
    """The closure, the record, the runbook, the D093 bundle and the embedded files, in a
    directory with no git: the situation of an extracted archive."""
    for rel in (C.CLOSURE, C.RECORD, C.RUNBOOK, P.OBJECTS):
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp / rel)
    shutil.copytree(REPO / C.BLOB_DIR, tmp / C.BLOB_DIR)
    for b in CLOSURE["blobs"].values():
        for p in b["paths"]:
            if (REPO / p).is_file() and not (tmp / p).exists():
                (tmp / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(REPO / p, tmp / p)
    if closure is not None:
        (tmp / C.CLOSURE).write_text(json.dumps(closure, indent=1) + "\n")
    return tmp


def test_committed_closure_passes_without_git_and_is_the_recorded_tag(tmp_path):
    bad, notes, stats = C.problems(_copy(tmp_path), use_git=False)
    assert bad == []
    assert CLOSURE["tag"]["object"] == RECORD["tag_object_sha"]
    top = CLOSURE["derived"]["commits"][0]
    assert (top["sha"], top["tree"], top["parents"]) == (
        RECORD["commit_sha"], RECORD["tree_sha"], [RECORD["parent_sha"]])
    assert top["committer_time_utc"] == RECORD["commit_date"]
    assert CLOSURE["derived"]["tagger_time_utc"] == RECORD["tagger_date"]
    # without git, the files the privacy gate refuses to track are the only ones not resolved
    n_only = CLOSURE["derived"]["public_ref_only"]["files"]
    assert stats["resolved"].get("unresolved", 0) <= n_only
    assert stats["verdict"] == CLOSURE["push"]["verdict"]
    assert stats["resolved"].get("unresolved", 0) == 0 or any("not resolvable here" in n for n in notes)


def test_every_object_hashes_to_its_identifier_and_the_d093_bundle_is_a_subset():
    objs = C._objects(CLOSURE)
    assert all(P.object_sha(kind, body) == sha for sha, (kind, body) in objs.items())
    bundle = P.load_bundle((REPO / P.OBJECTS).read_bytes())
    assert bundle and all(objs.get(sha) == o for sha, o in bundle.items())
    w = C.walk(objs, CLOSURE["tag"]["object"])
    assert w["missing"] == [] and w["used"] == set(objs)
    assert set(C.blob_index(w["commits"])) == set(CLOSURE["blobs"])


def test_no_generator_22_measurement_file_is_in_either_commit_and_the_pattern_would_see_one():
    for c in CLOSURE["derived"]["commits"]:
        assert c["generator_2_2_measurement_files"] == []
    for p in ("results/v22/pool/confirmatory/POOL_MANIFEST.json", "results/v22/frontier_shards/a.jsonl",
              "results/v22/episodes_v22.jsonl", "results/v22/traj/x.json"):
        assert C.MEASURED.match(p)
    for p in ("results/v22/design/confirmatory_601_660.json", "results/v22/prereg_v3_contrasts.json",
              "results/v2/episodes_v21.jsonl"):
        assert not C.MEASURED.match(p)
    # the pattern is exercised on the tree of today, which does hold measurements
    tracked = [p.relative_to(REPO).as_posix() for p in (REPO / "results/v22").rglob("*") if p.is_file()]
    assert any(C.MEASURED.match(p) for p in tracked)


def test_registration_contrasts_and_designs_are_files_of_the_tagged_commit_with_the_bytes_of_this_tree():
    w = C.walk(C._objects(CLOSURE), CLOSURE["tag"]["object"])
    files = w["commits"][0]["files"]
    paths = [RECORD["registration_file"], RECORD["contrasts_file"]] + [
        f"results/v22/design/{n}" for n in RECORD["design_sha256"]]
    for p in paths:
        assert files[p][1] == P.blob_sha((REPO / p).read_bytes())
    added = CLOSURE["derived"]["changed_by_tagged_commit"]["added"]
    assert RECORD["registration_file"] in added and RECORD["contrasts_file"] in added


def test_embedded_files_are_gate_clean_and_only_gate_refused_files_are_left_to_the_remote():
    for sha, b in CLOSURE["blobs"].items():
        f = REPO / C.BLOB_DIR / sha
        if b["embedded"]:
            data = f.read_bytes()
            assert P.blob_sha(data) == sha and len(data) == b["size"]
            assert all(C.scan(p, data) == [] for p in b["paths"])
        else:
            assert not f.exists()
            # not embedded: either it is a file of this tree, or the gates refuse it
            assert b["in_tree_at_export"] or any(x["blob"] == sha for x in CLOSURE["gate_scan"]["file_findings"])
    assert {p.name for p in (REPO / C.BLOB_DIR).iterdir()} == {s for s, b in CLOSURE["blobs"].items() if b["embedded"]}


def test_verdict_is_derived_and_states_the_gate_failure_on_the_tagged_history():
    g, blobs = CLOSURE["gate_scan"], CLOSURE["blobs"]
    v, reasons = C.verdict(blobs, g["file_findings"], g["message_findings"],
                           g["identity_lines_are_service_noreply"])
    assert (v, reasons) == (CLOSURE["push"]["verdict"], CLOSURE["push"]["reasons"])
    # as committed: the gates fail on the tagged history, on files already public elsewhere
    assert g["file_findings"] and v == "owner_waiver_required"
    assert all(C.is_public(blobs[f["blob"]]) for f in g["file_findings"])
    assert not any(f["rule"].startswith("forbidden_path") for f in g["file_findings"])
    # the three branches
    assert C.verdict(blobs, [], [], True)[0] == "gate_clean"
    novel = next(s for s, b in blobs.items() if not C.is_public(b))
    f = {"blob": novel, "path": "x", "rule": "email", "sha256_12": "0" * 12, "occurrences": 1}
    assert C.verdict(blobs, [f], [], True)[0] == "blocked_new_disclosure"
    assert C.verdict(blobs, [], [dict(f, path="<tag>")], True)[0] == "blocked_new_disclosure"
    assert C.verdict(blobs, [], [], False)[0] == "blocked_new_disclosure"


def test_identity_lines_are_the_service_noreply_address_only():
    w = C.walk(C._objects(CLOSURE), CLOSURE["tag"]["object"])
    lines = C.identity_lines(w)
    assert lines and all(C.NOREPLY.match(ln) for ln in lines)
    assert not C.NOREPLY.match("A Person <person" + "@" + "example.org> 1700000000 +0000")
    assert C.message_findings(w) == []


def test_runbook_block_is_generated_and_carries_the_verdict_and_no_date_claim():
    text = (REPO / C.RUNBOOK).read_text()
    blk = C.block(CLOSURE)
    assert blk in text and f"`{CLOSURE['push']['verdict']}`" in blk
    assert P.wording_problems(REPO, [C.RUNBOOK]) == [] or C.RUNBOOK not in P.CLAIM_FILES
    assert "date" in CLOSURE["what"] and "Nothing here is a date" in CLOSURE["what"]


@pytest.mark.parametrize("case", ["flip_verdict", "drop_finding", "edit_tree", "edit_embedded", "extra_file",
                                  "foreign_tag", "stale_block", "derived"])
def test_tampering_is_refused(tmp_path, case):
    c = json.loads(json.dumps(CLOSURE))
    root = _copy(tmp_path)
    if case == "flip_verdict":
        c["push"] = {"verdict": "gate_clean", "reasons": []}
    elif case == "drop_finding":
        c["gate_scan"]["file_findings"] = []
        c["push"] = {"verdict": "gate_clean", "reasons": []}
    elif case == "edit_tree":
        sha = next(s for s, o in c["objects"].items() if o["type"] == "tree")
        c["objects"][sha]["b64"] = base64.b64encode(base64.b64decode(c["objects"][sha]["b64"])[:-1] + b"\0").decode()
    elif case == "edit_embedded":
        sha = next(s for s, b in c["blobs"].items() if b["embedded"])
        (root / C.BLOB_DIR / sha).write_bytes(b"not the file\n")
    elif case == "extra_file":
        (root / C.BLOB_DIR / ("0" * 40)).write_bytes(b"x")
    elif case == "foreign_tag":
        c["tag"]["object"] = "0" * 40
    elif case == "stale_block":
        (root / C.RUNBOOK).write_text((root / C.RUNBOOK).read_text().replace("Push verdict: **`", "Push verdict: `"))
    elif case == "derived":
        c["derived"]["commits"][0]["files"] += 1
    (root / C.CLOSURE).write_text(json.dumps(c, indent=1) + "\n")
    bad, _notes, _stats = C.problems(root, use_git=False)
    assert bad, case


def test_dropping_a_finding_is_caught_when_the_file_is_resolvable(tmp_path):
    """With the gate-refused files at hand, the scan is rerun and a closure that hides
    their findings fails on the scan itself, not only on the derived verdict."""
    if not HAVE_GIT:
        pytest.skip("no git: the gate-refused files are not resolvable")
    refused = {f["blob"] for f in CLOSURE["gate_scan"]["file_findings"]}
    if any(C.resolve(REPO, CLOSURE, s)[1] is None for s in refused):
        pytest.skip("the public ref that holds the gate-refused files is not fetched here")
    for sha in refused:
        data = C.resolve(REPO, CLOSURE, sha)[1]
        assert [dict(x, blob=sha) for p in CLOSURE["blobs"][sha]["paths"] for x in C.scan(p, data)] == [
            f for f in CLOSURE["gate_scan"]["file_findings"] if f["blob"] == sha]


def test_reconstruct_rebuilds_the_recorded_tag_object_and_pushes_nothing(tmp_path):
    if not HAVE_GIT:
        pytest.skip("no git")
    into = tmp_path / "rebuilt"
    rc, log = C.reconstruct(REPO, into)
    assert rc in (0, 3), log            # 3: the gate-refused files are not fetched here
    got = subprocess.run(["git", "-C", str(into), "rev-parse", f"refs/tags/{C.TAG}", f"{C.TAG}^{{commit}}",
                          f"{C.TAG}^{{tree}}"], capture_output=True, text=True, check=True).stdout.split()
    assert got == [RECORD["tag_object_sha"], RECORD["commit_sha"], RECORD["tree_sha"]]
    body = subprocess.run(["git", "-C", str(into), "cat-file", "tag", C.TAG], capture_output=True,
                          check=True).stdout
    assert body == C._objects(CLOSURE)[RECORD["tag_object_sha"]][1]
    remotes = subprocess.run(["git", "-C", str(into), "remote"], capture_output=True, text=True,
                             check=False).stdout
    assert remotes.strip() == ""
    if rc == 0:
        assert any("fsck --strict: ok" in ln for ln in log)
        assert any("nothing was pushed" in ln for ln in log)
    # a second run into the same directory refuses
    assert C.reconstruct(REPO, into)[0] == 1


def test_the_script_runs_no_git_command_that_pushes_tags_commits_or_sets_a_date():
    import re
    src = (REPO / "scripts" / "prereg_v3_closure.py").read_text()
    verbs = set(re.findall(r'_git\(\s*\w+,\s*"([a-z-]+)"', src))
    assert verbs and verbs <= {"rev-parse", "rev-list", "cat-file", "log", "ls-tree", "for-each-ref", "merge-base",
                               "init", "hash-object", "update-ref", "fsck"}
    # the only writing verbs act on the scratch repository of `reconstruct`
    for verb in ("init", "hash-object", "update-ref"):
        assert all(m == "into" for m in re.findall(rf'_git\((\w+),\s*"{verb}"', src))
    code = src.split('"""', 2)[2]
    assert "GIT_COMMITTER_DATE" not in code and "GIT_AUTHOR_DATE" not in code and "subprocess.run([\"git\"" in code
    assert code.count("subprocess.run(") == 1


def test_gate_runs_the_closure_check():
    mk = (REPO / "Makefile").read_text()
    gate = mk.split("provenance-gate:", 1)[1].split("\n\n", 1)[0]
    assert "scripts/prereg_v3_closure.py check" in gate
