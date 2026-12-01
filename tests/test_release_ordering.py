"""D107: the order in which a release head is closed is fixed, every check in it compares
contents, and a head is `closed` only when all of them hold at one commit."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_ordering as ro
from test_release_packaging import g, make_repo

HF, GH = ro.HF_INDEX, ro.GH_INDEX


def write(repo: Path, rel: str, obj) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=1) + "\n")


def commit(repo: Path, msg: str) -> str:
    g(repo, "add", "-A", "-f")
    g(repo, "commit", "-qm", msg)
    return ro.git("rev-parse", "HEAD", repo=repo)


def step_index(repo: Path, src: str) -> None:
    write(repo, f"{HF}/MANIFEST.json", {"source": {"commit": src}})
    write(repo, f"{GH}/RELEASE.json", {"source": {"commit": src}})
    write(repo, f"{HF}/UPLOAD_PLAN.json", {
        "source_commit": src, "blockers": [],
        "manifest_sha256": ro.sha256((repo / HF / "MANIFEST.json").read_bytes())})
    commit(repo, "index")


def step_preflight(repo: Path, src: str) -> None:
    write(repo, ro.hf.PREFLIGHT_REPORT, {"checks": [{
        "check": "release indexes: files under paper/ that differ",
        "detail": {i: {"source_commit": src, "paper_changed_since": []} for i in ro.INDEXES}}]})
    write(repo, "docs/PAPER_PREFLIGHT.md", "rendered\n")
    commit(repo, "preflight")


def step_cross_gzip(repo: Path, src: str) -> None:
    write(repo, ro.cg.RECEIPT, {"source": {"commit": src}, "committed_index_when_measured": {
        "same_commit": True, "commit_invariant_equal": True}})
    write(repo, ro.cg.NOTE, "rendered\n")
    commit(repo, "cross-gzip receipt")


def step_ci(repo: Path, src: str) -> None:
    head = ro.git("rev-parse", "HEAD", repo=repo)
    for rel, tier in zip(ro.ci.RECEIPTS, ("full", "extended", "full"), strict=True):
        write(repo, rel, {
            "commit": head, "tier": tier, "content_tree_sha256": ro.content_digest("HEAD", repo),
            "tree_clean_before": True, "tree_clean_after": True, "failing_tests": [],
            "all_steps_passed": True, "steps": [{"step": "lint", "status": "passed"}]})
    commit(repo, "ci receipts")


STEPS = {"index": step_index, "preflight": step_preflight, "cross_gzip": step_cross_gzip,
         "ci": step_ci}


@pytest.fixture
def source(tmp_path):
    repo = make_repo(tmp_path, {"docs/x.md": "source\n"})
    g(repo, "rm", "-rq", "release")
    return repo, commit(repo, "source without an index")


@pytest.fixture
def closed(source):
    repo, src = source
    for name in ro.LAYER_NAMES:
        STEPS[name](repo, src)
    return repo, src


def holds(s: dict) -> dict:
    return {r["layer"]: r["holds"] for r in s["layers"]}


def test_content_hash_is_the_one_the_ci_receipts_name():
    assert ro.content_digest("HEAD") == ro.ci.content_tree_sha256("HEAD")


def test_each_derived_path_is_in_exactly_one_layer_and_this_branch_keeps_the_invariants():
    assert ro.invariants() == []
    assert [ro.layer_of(p) for p in ("src/malha/x.py", "docs/DECISIONS.md", "results/v22/a",
                                     "results/release/other.json", "paper/arxiv/MANIFEST.json")] \
        == [None] * 5
    assert ro.layer_of(ro.CLOSURE) == "ci" and all(ro.layer_of(p) == "index" for p in ro.PUBLICATION)
    assert ro.LAYER_NAMES == ("index", "preflight", "cross_gzip", "ci")


def test_walking_the_order_closes_the_head_and_names_the_next_command_on_the_way(source):
    repo, src = source
    assert ro.status(repo)["verdict"] == "broken"            # no index names a commit yet
    digest = ro.source_digest("HEAD", repo)
    for i, name in enumerate(ro.LAYER_NAMES):
        STEPS[name](repo, src)
        s = ro.status(repo)
        assert ro.source_digest("HEAD", repo) == digest      # a layer commit is not a source change
        assert s["source_commit"] == src and s["source_paths_changed_since"] == []
        done = ro.LAYER_NAMES[: i + 1]
        assert [n for n, ok in holds(s).items() if ok] == list(done)
        if name != "ci":
            assert s["verdict"] == "open" and s["next_step"] == ro.LAYERS[i + 1][3]
    assert s["verdict"] == "closed" and s["next_step"] is None
    assert s["head"] != src and s["content_tree_sha256"] == ro.content_digest("HEAD", repo)
    # what D098 could not have: the strict D095 question is still answered, and still says no
    assert ro.hf.freshness(repo / HF, repo=repo)["fresh"] is False


def test_a_source_change_makes_the_head_stale_and_sends_it_back_to_the_index(closed):
    repo, _src = closed
    write(repo, "docs/x.md", "source, edited\n")
    commit(repo, "source moves")
    s = ro.status(repo)
    assert s["verdict"] == "stale" and s["source_paths_changed_since"] == ["docs/x.md"]
    assert s["next_step"] == "make release-refresh"
    assert s["source_digest"]["at_head"] != s["source_digest"]["at_source_commit"]
    assert not holds(s)["ci"]                                 # and the receipts are about another tree


@pytest.mark.parametrize("redo", ["index", "preflight", "cross_gzip"])
def test_redoing_a_layer_reopens_the_receipts_written_after_it(closed, redo):
    repo, src = closed
    rel = {"index": f"{HF}/README.md", "preflight": "docs/PAPER_PREFLIGHT.md",
           "cross_gzip": ro.cg.NOTE}[redo]
    write(repo, rel, "rewritten\n")
    commit(repo, f"{redo} again")
    s = ro.status(repo)
    assert s["verdict"] == "open" and s["source_paths_changed_since"] == []
    assert holds(s) == {"index": True, "preflight": True, "cross_gzip": True, "ci": False}
    step_ci(repo, src)
    assert ro.status(repo)["verdict"] == "closed"


def test_an_index_rebuilt_from_a_later_commit_is_not_covered_by_the_older_receipts(closed):
    repo, _src = closed
    write(repo, "docs/x.md", "source, edited\n")
    later = commit(repo, "source moves")
    step_index(repo, later)
    s = ro.status(repo)
    assert s["source_commit"] == later and s["verdict"] == "open"
    assert holds(s) == {"index": True, "preflight": False, "cross_gzip": False, "ci": False}
    assert s["next_step"] == "make paper-preflight"
    assert any("not from the index's commit" in p for r in s["layers"] for p in r["problems"])


def test_indexes_that_disagree_or_name_a_foreign_commit_are_broken(closed):
    repo, _src = closed
    write(repo, f"{GH}/RELEASE.json", {"source": {"commit": ro.git("rev-parse", "HEAD~1", repo=repo)}})
    commit(repo, "one index rebuilt alone")
    s = ro.status(repo)
    assert s["verdict"] == "broken" and "different commits" in s["layers"][0]["problems"][0]
    for rel, key in ro.INDEXES.items():
        write(repo, f"{rel}/{key}", {"source": {"commit": "0" * 40}})
    commit(repo, "a commit this clone does not have")
    s = ro.status(repo)
    assert s["verdict"] == "broken" and "not in this clone" in s["layers"][0]["problems"][0]


def test_a_plan_for_another_commit_or_with_a_blocker_fails_the_index_layer(closed):
    repo, _src = closed
    plan = json.loads((repo / HF / "UPLOAD_PLAN.json").read_text())
    write(repo, f"{HF}/UPLOAD_PLAN.json", plan | {"blockers": ["the remote has v2.2/ paths"]})
    commit(repo, "blocked plan")
    assert "1 blocker" in ro.status(repo)["layers"][0]["problems"][0]
    write(repo, f"{HF}/UPLOAD_PLAN.json", plan | {"source_commit": "a" * 40})
    commit(repo, "plan of another commit")
    assert "not for the index's commit" in ro.status(repo)["layers"][0]["problems"][0]


def test_a_receipt_that_is_red_missing_or_uncommitted_does_not_close(closed):
    repo, _src = closed
    rel = ro.ci.RECEIPTS[1]
    r = json.loads((repo / rel).read_text())
    write(repo, rel, r | {"steps": [{"step": "test", "status": "failed"}]})
    assert ro.status(repo)["verdict"] == "open"               # uncommitted edit: about HEAD only
    commit(repo, "red receipt")
    s = ro.status(repo)
    assert s["verdict"] == "open" and "step test is failed" in s["layers"][-1]["problems"][0]
    g(repo, "rm", "-q", rel)
    commit(repo, "receipt removed")
    assert f"{rel} is absent" in ro.status(repo)["layers"][-1]["problems"]


def test_a_publish_record_after_the_receipts_keeps_them_and_any_other_path_does_not(closed):
    repo, _src = closed
    record(repo)
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": True})
    write(repo, f"{HF}/REMOTE_STATE.json", {"sha": "after"})
    commit(repo, "what the remote said after the publish")
    s = ro.status(repo)
    assert s["verdict"] == "closed"
    assert s["content_tree_sha256"] != json.loads((repo / ro.ci.RECEIPTS[0]).read_text())[
        "content_tree_sha256"]                                # the strict D080 check would say stale
    assert ro.check(repo) == []                               # and the record is still about it
    write(repo, f"{HF}/README.md", "another card\n")
    commit(repo, "the card changed too")
    assert holds(ro.status(repo))["ci"] is False


def record(repo: Path) -> dict:
    s = ro.status(repo)
    rec = ro.determined(repo, s)
    rec["publish_dry_run"] = ro.dry_run(repo, s["source_commit"], offline=True)
    write(repo, ro.CLOSURE, ro.dumps(rec).decode())
    write(repo, ro.CLOSURE_NOTE, ro.render_record(rec))
    commit(repo, "closure record")
    return rec


def test_the_record_is_about_contents_names_no_commit_of_its_own_and_goes_stale(closed):
    repo, src = closed
    assert "is absent" in ro.check(repo)[0]
    rec = record(repo)
    assert ro.check(repo) == [] and ro.status(repo)["verdict"] == "closed"
    head = ro.git("rev-parse", "HEAD", repo=repo)
    text = (repo / ro.CLOSURE).read_text() + (repo / ro.CLOSURE_NOTE).read_text()
    assert head not in text and src in text
    assert rec["source_commit"] == src and rec["publish_dry_run"]["uploaded"] is False
    assert rec["paths_that_differ_from_the_published_commit"]["ci"] == sorted(ro.ci.RECEIPTS)
    assert ro.CLOSURE not in rec["layer_files_sha256"]["ci"]
    g(repo, "commit", "-q", "--allow-empty", "-m", "same contents, another commit")
    assert ro.check(repo) == []                               # true on any commit with these contents
    write(repo, ro.CLOSURE_NOTE, "edited by hand\n")
    commit(repo, "note edited")
    assert "not what the record renders to" in ro.check(repo)[0]
    write(repo, "docs/PAPER_PREFLIGHT.md", "rewritten\n")
    commit(repo, "preflight again")
    step_ci(repo, src)
    bad = ro.check(repo)
    assert any("`layer_files_sha256` is not what HEAD gives" in b for b in bad)
    assert any("`validated_tree_sha256` is not what HEAD gives" in b for b in bad)


@pytest.mark.parametrize("change, match", [
    ({"head": "a" * 40}, "names a commit of its own"),
    ({"verdict": "open"}, "only a closed head is recorded"),
    ({"publish_dry_run": {"observed": True, "uploaded": True, "source_commit": "x"}},
     "does not record that nothing was uploaded"),
    ({"publish_dry_run": {"observed": True, "uploaded": False, "source_commit": "x"}},
     "another commit than the record's"),
    ({"schema": "other/1"}, "schema is"),
])
def test_a_record_that_claims_more_than_it_can_is_refused(closed, change, match):
    repo, _src = closed
    rec = record(repo)
    assert ro.record_shape_problems(rec) == []
    assert any(match in b for b in ro.record_shape_problems(rec | change))
    write(repo, ro.CLOSURE, ro.dumps(rec | change).decode())
    commit(repo, "forged record")
    assert any(match in b for b in ro.check(repo))
    assert any(match in b for b in ro.invariants(repo))


def test_prose_cannot_say_the_folder_is_published_without_an_upload_receipt(closed):
    repo, _src = closed
    quiet = ("Nothing was uploaded to the Hugging Face repository.\n\n"
             "The folder is published to the hub once a token is present.\n\n"
             "- `make hf-publish` exits 3 without credentials\n")
    write(repo, "README.md", quiet)
    assert ro.claim_problems(repo) == []
    write(repo, "README.md", quiet + "\nThe v2.2 folder was uploaded to\nthe Hugging Face "
          "dataset repository; see the card.\n")
    bad = ro.claim_problems(repo)
    assert len(bad) == 1 and bad[0].startswith("README.md: says the folder is published")
    assert bad[0] in ro.invariants(repo)
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": False})
    assert len(ro.claim_problems(repo)) == 1
    # D110: a receipt that does not name the committed manifest is one left from an
    # earlier index, and backs nothing
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": True})
    assert len(ro.claim_problems(repo)) == 1
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": True, "manifest_sha256": "0" * 64})
    stale = ro.claim_problems(repo)
    assert len(stale) == 1 and "is for another MANIFEST.json" in stale[0]
    now = ro.sha256((repo / HF / "MANIFEST.json").read_bytes())
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": False, "manifest_sha256": now})
    assert len(ro.claim_problems(repo)) == 1
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": True, "manifest_sha256": now})
    assert ro.claim_problems(repo) == []


def test_a_plan_that_read_no_remote_or_another_observation_fails_the_index_layer(closed):
    """D110: `upload --offline` writes a plan with no blocker and leaves an older
    REMOTE_STATE.json beside it; neither may stand for an observation."""
    repo, src = closed
    plan = json.loads((repo / HF / "UPLOAD_PLAN.json").read_text())
    assert ro.index_layer(repo) == (src, [])
    write(repo, f"{HF}/UPLOAD_PLAN.json", {**plan, "remote_observed": True, "remote": {"sha": "a"}})
    write(repo, f"{HF}/REMOTE_STATE.json", {"sha": "a"})
    assert ro.index_layer(repo) == (src, [])
    write(repo, f"{HF}/REMOTE_STATE.json", {"sha": "b"})
    assert any("is not the observation" in b for b in ro.index_layer(repo)[1])
    write(repo, f"{HF}/UPLOAD_PLAN.json", {**plan, "remote_observed": False, "remote": None})
    bad = ro.index_layer(repo)[1]
    assert len(bad) == 1 and "without reading the remote" in bad[0]
    assert ro.status(repo)["verdict"] != "closed"


def test_publish_refuses_a_head_that_is_not_closed_before_anything_is_built(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(ro, "check", lambda: ["release ordering (D107): OPEN; next: make x"])
    monkeypatch.setattr(ro.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or
                        subprocess.CompletedProcess(cmd, 3))
    with pytest.raises(SystemExit, match="not a closed release head"):
        ro.main(["publish"])
    assert calls == [] and "OPEN" in capsys.readouterr().out
    assert ro.main(["publish", "--allow-stale", "--dry-run"]) == 3   # D095's behaviour, on request
    assert calls[0][-2:] == ["--allow-stale", "--dry-run"] and "publish" in calls[0]
    monkeypatch.setattr(ro, "check", list)
    assert ro.main(["publish"]) == 3 and "--dry-run" not in calls[1]


def test_close_writes_nothing_for_an_open_head_and_never_uploads(monkeypatch, tmp_path):
    monkeypatch.setattr(ro, "ROOT", tmp_path)
    monkeypatch.setattr(ro, "status", lambda: {
        "verdict": "open", "head": "h" * 40, "source_commit": "s" * 40, "uncommitted_paths": [],
        "source_paths_changed_since": [], "next_step": "make ci-receipt",
        "layers": [{"layer": "ci", "holds": False, "problems": ["stale"], "step": "x"}]})
    monkeypatch.setattr(ro, "git", lambda *a, **k: "")
    with pytest.raises(SystemExit, match="not closed; no record written"):
        ro.main(["close", "--offline"])
    assert not (tmp_path / ro.CLOSURE).exists()
    src = (ROOT / "scripts/release_ordering.py").read_text()
    body = src[src.index("def dry_run("):src.index("def render_record(")]
    assert '"--dry-run"' in body and "--execute" not in body  # the record's publish cannot upload


def test_makefile_publishes_through_the_closure_check_and_validate_is_untouched():
    mk = (ROOT / "Makefile").read_text()
    recipe = mk[mk.index("\nhf-publish:"):].split("\n\n")[0]
    assert "scripts/release_ordering.py publish" in recipe
    assert "build_hf_artifacts.py publish" not in mk
    for target in ("release-order", "release-order-check", "release-close", "release-closure-check"):
        assert f"\n{target}:" in mk
    assert "validate: lint test privacy-gate provenance-gate" in mk
    assert "build_hf_artifacts.py fresh" in mk               # make hf-fresh keeps D095's question


def test_this_branch_has_a_verdict_and_a_committed_record_is_never_taken_on_trust():
    s = ro.status()
    if s["verdict"] == "broken":
        assert "not in this clone" in s["layers"][0]["problems"][0]   # a shallow clone
        return
    assert s["verdict"] in {"closed", "open", "stale"}
    assert (s["verdict"] == "stale") == bool(s["source_paths_changed_since"])
    rec = ro.read_json(ROOT, ro.CLOSURE)
    if rec is not None:
        assert ro.record_shape_problems(rec) == []
        if not ro.check():                                    # a record about HEAD says so exactly
            assert rec["validated_tree_sha256"] == ro.validated_digest("HEAD")
            assert rec["source_commit"] == s["source_commit"]
