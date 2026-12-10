"""D107: the order in which a release head is closed is fixed, every check in it compares
contents, and a head is `closed` only when all of them hold at one commit."""
from __future__ import annotations

import json
import re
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


def proof_receipt(src: str, **package) -> dict:
    return {"uploaded": False, "package": {
        "source": {"commit": src},
        "against_the_committed_index": {"verdict": "identical", "commit_invariant_equal": True},
        **package}}


def step_offline_proof(repo: Path, src: str) -> None:
    write(repo, ro.OFFLINE_PROOF, proof_receipt(src))
    write(repo, ro.OFFLINE_PROOF_NOTE, "rendered\n")
    commit(repo, "offline proof")


def step_ci(repo: Path, src: str) -> None:
    head = ro.git("rev-parse", "HEAD", repo=repo)
    for rel, tier in zip(ro.ci.RECEIPTS, ("full", "extended", "full"), strict=True):
        write(repo, rel, {
            "commit": head, "tier": tier, "content_tree_sha256": ro.content_digest("HEAD", repo),
            "tree_clean_before": True, "tree_clean_after": True, "failing_tests": [],
            "all_steps_passed": True, "steps": [{"step": "lint", "status": "passed"}]})
    commit(repo, "ci receipts")


STEPS = {"index": step_index, "preflight": step_preflight, "cross_gzip": step_cross_gzip,
         "offline_proof": step_offline_proof, "ci": step_ci}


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
                                     "results/release/other.json", "paper/arxiv/MANIFEST.json",
                                     "docs/LANE_CHECK_TIER.md",
                                     "results/lane_check_tier/PROBE.json")] == [None] * 7
    assert ro.layer_of(ro.CLOSURE) == "ci" and all(ro.layer_of(p) == "index" for p in ro.PUBLICATION)
    assert ro.LAYER_NAMES == ("index", "preflight", "cross_gzip", "offline_proof", "ci")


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


@pytest.mark.parametrize("redo", ["index", "preflight", "cross_gzip", "offline_proof"])
def test_redoing_a_layer_reopens_the_receipts_written_after_it(closed, redo):
    repo, src = closed
    rel = {"index": f"{HF}/README.md", "preflight": "docs/PAPER_PREFLIGHT.md",
           "cross_gzip": ro.cg.NOTE, "offline_proof": ro.OFFLINE_PROOF_NOTE}[redo]
    write(repo, rel, "rewritten\n")
    commit(repo, f"{redo} again")
    s = ro.status(repo)
    assert s["verdict"] == "open" and s["source_paths_changed_since"] == []
    assert holds(s) == {"index": True, "preflight": True, "cross_gzip": True,
                        "offline_proof": True, "ci": False}
    step_ci(repo, src)
    assert ro.status(repo)["verdict"] == "closed"


def test_release_derived_evidence_is_visible_but_is_not_source_movement(closed, tmp_path):
    """D283: the downstream evidence exclusion must not hide a path, and must not become
    a way to keep a closed verdict after content the CI receipts hash has moved."""
    repo, _src = closed
    rel = ro.PROOF_DOWNSTREAM[0]
    write(repo, rel, {"regenerated": "after the proof layer"})
    commit(repo, "release-derived evidence regenerated")
    s = ro.status(repo)
    assert s["source_paths_changed_since"] == []
    assert s["downstream_evidence_paths_changed_since"] == [rel]
    assert "not source movement" in s["downstream_evidence_semantics"]
    assert s["verdict"] == "open" and holds(s)["ci"] is False
    assert "release-derived evidence path" in ro.render_status(s)
    f = ro.fresh(repo, env=no_credential(tmp_path))
    assert f["answer"] == "current" and f["authority"]["verdict"] == "open"
    assert f["downstream_evidence_paths_changed_since"] == [rel]
    assert f["strict_d095"]["downstream_evidence_paths_it_counts"] == [rel]
    assert f["strict_d095"]["fresh"] is False
    rec = ro.determined(repo, s)
    assert rec["paths_that_differ_from_the_published_commit"][ro.DOWNSTREAM_EVIDENCE] == [rel]
    rec["publish_dry_run"] = {"observed": False, "why": "a rendering control, not a publish run"}
    assert "Release-derived evidence is not a D107 layer" in ro.render_record(rec)


def test_every_d369_follower_output_is_release_derived_downstream_evidence():
    import d369_follower_fixedpoint as d369

    stage_outputs = {path for stage in d369.STAGES.values() for path in stage["outputs"]}
    missing = stage_outputs - set(ro.PROOF_DOWNSTREAM)
    assert missing == set()
    assert "results/d369_follower_fixedpoint/FIXEDPOINT.json" in ro.PROOF_DOWNSTREAM


def test_every_w29_owner_packet_output_is_release_derived_downstream_evidence():
    import w29_owner_decision_packets as packets

    outputs = {packets.REPORT_REL, packets.DOC_REL, packets.README_REL}
    assert outputs - set(ro.PROOF_DOWNSTREAM) == set()


def test_release_dependent_audit_outputs_are_release_derived_downstream_evidence():
    import w19_ready_verifier_audit as w19
    import w29_releaseordering_wave16_receipts_endgame as w29

    outputs = {
        w19.RECORD,
        w19.DOC,
        str(w29.PACKET.relative_to(w29.ROOT)),
        str(w29.NOTE.relative_to(w29.ROOT)),
    }
    assert outputs - set(ro.PROOF_DOWNSTREAM) == set()


def test_an_index_rebuilt_from_a_later_commit_is_not_covered_by_the_older_receipts(closed):
    repo, _src = closed
    write(repo, "docs/x.md", "source, edited\n")
    later = commit(repo, "source moves")
    step_index(repo, later)
    s = ro.status(repo)
    assert s["source_commit"] == later and s["verdict"] == "open"
    assert holds(s) == {"index": True, "preflight": False, "cross_gzip": False,
                        "offline_proof": False, "ci": False}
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


def test_a_slot_receipt_whose_bytes_are_stored_under_a_wave_directory_does_not_close(closed):
    """Release closure asks the provenance question itself; it does not rely on a later
    slot gate to notice cross-wave reuse."""
    repo, _src = closed
    data = (repo / ro.ci.RECEIPT).read_bytes()
    archived = repo / "results/ci/w1" / Path(ro.ci.RECEIPT).name
    archived.parent.mkdir(parents=True)
    archived.write_bytes(data)
    commit(repo, "the same bytes appear under a wave archive")
    s = ro.status(repo)
    assert s["verdict"] == "open" and holds(s)["ci"] is False
    assert any("stored receipt moved or left in the slot" in p
               for p in s["layers"][-1]["problems"]), s["layers"][-1]["problems"]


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
    # D114: a receipt that does not name the committed manifest is one left from an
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
    """D114: `upload --offline` writes a plan with no blocker and leaves an older
    REMOTE_STATE.json beside it; neither may stand for an observation."""
    repo, src = closed
    plan = json.loads((repo / HF / "UPLOAD_PLAN.json").read_text())
    assert ro.index_layer(repo) == (src, [])
    ok = {"same_files": True, "head_unchanged": True}
    write(repo, f"{HF}/UPLOAD_PLAN.json", {**plan, "remote_observed": True,
                                           "remote": {"sha": "a", "listing_check": ok}})
    write(repo, f"{HF}/REMOTE_STATE.json", {"sha": "a"})
    assert ro.index_layer(repo) == (src, [])
    # D129: an observation whose listing was not checked for completeness, or whose two
    # listings or two heads disagreed, does not close the index layer either
    write(repo, f"{HF}/UPLOAD_PLAN.json", {**plan, "remote_observed": True, "remote": {"sha": "a"}})
    bad = ro.index_layer(repo)[1]
    assert len(bad) == 1 and "checked for completeness" in bad[0]
    for k in ok:
        write(repo, f"{HF}/UPLOAD_PLAN.json", {**plan, "remote_observed": True, "remote": {
            "sha": "a", "listing_check": {**ok, k: False}}})
        bad = ro.index_layer(repo)[1]
        assert len(bad) == 1 and "disagreed" in bad[0], k
    write(repo, f"{HF}/UPLOAD_PLAN.json", {**plan, "remote_observed": True,
                                           "remote": {"sha": "a", "listing_check": ok}})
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
    fresh = mk[mk.index("\nhf-fresh:"):].split("\n\n")[0]    # D113: D095's question, read by layers
    assert "scripts/release_ordering.py fresh" in fresh and "build_hf_artifacts.py" not in fresh
    refresh = mk[mk.index("\nrelease-refresh:"):].split("\n\n")[0]
    assert "scripts/lane_check_tier.py --check" in refresh
    assert refresh.index("scripts/lane_check_tier.py --check") < refresh.index("release-index")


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


# ---------------------------------------------------------------- D113: one authority

def no_credential(tmp_path) -> dict:
    return {"HF_HOME": str(tmp_path / "no-hf-home")}


def test_fresh_is_current_at_a_closed_head_while_the_first_reading_still_says_no(closed, tmp_path):
    repo, src = closed
    f = ro.fresh(repo, env=no_credential(tmp_path))
    assert f["answer"] == "current" and f["reasons"] == [] and f["source_commit"] == src
    assert f["authority"] == {"command": "make release-order", "verdict": "closed", "next_step": None}
    assert set(f["later_layer_paths_changed_since"]) == {"cross_gzip", "offline_proof", "ci"}
    st = f["strict_d095"]                                     # D095's first reading, kept and labelled
    assert st["fresh"] is False and st["is_a_verdict"] is False
    assert st["later_layer_paths_it_counts"] == sorted(
        p for v in f["later_layer_paths_changed_since"].values() for p in v)
    assert st["fresh"] == ro.hf.freshness(repo / HF, repo=repo)["fresh"]
    text = ro.render_fresh(f)
    assert "CURRENT" in text and "STALE" not in text and "CLOSED" in text
    assert "is not a verdict" in text and "credential on this machine: ABSENT" in text


def test_fresh_and_the_verdict_agree_at_every_step_of_the_order(source, tmp_path):
    repo, src = source
    env = no_credential(tmp_path)
    assert ro.fresh(repo, env=env)["answer"] == "broken"
    for name in ro.LAYER_NAMES:
        STEPS[name](repo, src)
        f, s = ro.fresh(repo, env=env), ro.status(repo)
        assert f["authority"]["verdict"] == s["verdict"] != "stale"
        # current from the preflight on: the layers after it never make the index stale
        assert f["answer"] == ("stale" if name == "index" else "current")
        # the first reading holds until a later layer is committed, and never after
        assert f["strict_d095"]["fresh"] == (name == "preflight")
        if f["strict_d095"]["fresh"]:
            assert f["answer"] == "current"                  # the first reading implies the answer
    assert s["verdict"] == "closed" and f["answer"] == "current"


@pytest.mark.parametrize("rel", ["docs/x.md", "results/release/other.json", "scripts/new.py",
                                 "results/v22/SUMMARY.md", "paper/arxiv/MANIFEST.json"])
def test_negative_control_a_source_path_makes_fresh_stale_whatever_the_receipts_say(closed, rel, tmp_path):
    repo, _src = closed
    write(repo, rel, "moved\n")
    commit(repo, "a path that is in no layer")
    f = ro.fresh(repo, env=no_credential(tmp_path))
    assert f["answer"] == "stale" and f["source_paths_changed_since"] == [rel]
    assert f["authority"]["verdict"] == "stale" and f["strict_d095"]["fresh"] is False
    assert "STALE" in ro.render_fresh(f) and "CURRENT" not in ro.render_fresh(f)


def test_negative_control_a_later_layer_never_makes_fresh_stale_and_never_closes_the_head(closed, tmp_path):
    """The other direction: fresh exiting 0 certifies nothing about the receipts."""
    repo, _src = closed
    r = ro.read_json(repo, ro.ci.RECEIPTS[0])
    write(repo, ro.ci.RECEIPTS[0], r | {"all_steps_passed": False})
    write(repo, ro.cg.NOTE, "rewritten\n")
    commit(repo, "a red receipt and a rewritten note")
    f = ro.fresh(repo, env=no_credential(tmp_path))
    assert f["answer"] == "current"
    assert f["authority"]["verdict"] == "open" and "OPEN" in ro.render_fresh(f)
    assert ro.check(repo) != []                               # and nothing publishes from here


def test_negative_control_a_preflight_about_another_commit_is_stale(closed, tmp_path):
    repo, _src = closed
    rep = ro.read_json(repo, ro.hf.PREFLIGHT_REPORT)
    for q in rep["checks"][0]["detail"].values():
        q["source_commit"] = "0" * 40
    write(repo, ro.hf.PREFLIGHT_REPORT, rep)
    commit(repo, "preflight quotes another commit")
    f = ro.fresh(repo, env=no_credential(tmp_path))
    assert f["answer"] == "stale" and f["source_paths_changed_since"] == []
    assert any("make paper-preflight" in r for r in f["reasons"])
    assert f["authority"]["verdict"] == "open"


def test_negative_control_indexes_that_disagree_or_name_a_foreign_commit_are_broken(closed, tmp_path):
    repo, _src = closed
    env = no_credential(tmp_path)
    write(repo, f"{GH}/RELEASE.json", {"source": {"commit": "1" * 40}})
    commit(repo, "one index renamed")
    f = ro.fresh(repo, env=env)
    assert f["answer"] == "broken" and f["strict_d095"] is None and "BROKEN" in ro.render_fresh(f)
    for rel, key in ro.INDEXES.items():
        write(repo, f"{rel}/{key}", {"source": {"commit": "1" * 40}})
    commit(repo, "both name a commit that is not here")
    f = ro.fresh(repo, env=env)
    assert f["answer"] == "broken" and f["authority"]["verdict"] == "broken"


def test_fresh_exit_codes_and_the_strict_switch(closed, monkeypatch, capsys, tmp_path):
    repo, _src = closed
    env = no_credential(tmp_path)
    monkeypatch.setattr(ro, "fresh", lambda f=ro.fresh: f(repo, env=env))
    out = tmp_path / "fresh.json"
    assert ro.main(["fresh", "--json", str(out)]) == 0
    assert json.loads(out.read_text())["schema"] == ro.FRESH_SCHEMA
    assert ro.main(["fresh", "--strict"]) == 1               # D095's first reading, on request
    assert "not a verdict" in capsys.readouterr().out
    write(repo, "docs/x.md", "source, edited\n")
    commit(repo, "source moves")
    assert ro.main(["fresh"]) == 1 and ro.main(["fresh", "--strict"]) == 1


def test_an_absent_credential_and_an_absent_receipt_are_said_and_a_token_is_never_printed(closed, tmp_path):
    repo, _src = closed
    absent = ro.publication(repo, env=no_credential(tmp_path))
    assert absent == {"upload_receipt": f"{HF}/{ro.hf.RECEIPT}", "upload_receipt_present": False,
                      "recorded_as_uploaded": False, "credentials_present": False,
                      "credential_sources": []}
    line = ro.render_publication(absent)
    assert "nothing is recorded as uploaded" in line and "ABSENT" in line and "exit 3" in line
    secret = "hf_" + "x" * 30                                 # not a token; the shape only
    env = no_credential(tmp_path) | {"HF_TOKEN": secret}
    present = ro.publication(repo, env=env)
    assert present["credentials_present"] and present["credential_sources"] == ["HF_TOKEN"]
    assert present["recorded_as_uploaded"] is False          # a credential is not an upload
    text = ro.render_fresh(ro.fresh(repo, env=env)) + json.dumps(ro.fresh(repo, env=env))
    assert secret not in text and "present (HF_TOKEN)" in text
    assert "nothing is recorded as uploaded" in text
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": False})   # a receipt that does not say so
    assert ro.publication(repo, env=env)["recorded_as_uploaded"] is False
    write(repo, f"{HF}/{ro.hf.RECEIPT}", {"uploaded": True})
    assert "records an upload" in ro.render_publication(ro.publication(repo, env=env))


def test_allow_stale_cannot_upload_and_a_credential_does_not_open_the_gate(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(ro.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or
                        subprocess.CompletedProcess(cmd, 0))
    monkeypatch.setattr(ro, "check", lambda: ["release ordering (D107): STALE; next: make x"])
    secret = "hf_" + "y" * 30
    monkeypatch.setenv("HF_TOKEN", secret)                    # a credential is present
    with pytest.raises(SystemExit, match="accepted with --dry-run only"):
        ro.main(["publish", "--allow-stale"])                # the path D107 left open
    with pytest.raises(SystemExit, match="not a closed release head"):
        ro.main(["publish"])                                  # stale head, credential or not
    with pytest.raises(SystemExit, match="not a closed release head"):
        ro.main(["publish", "--dry-run"])
    out = capsys.readouterr().out
    assert calls == [] and secret not in out and "present (HF_TOKEN)" in out
    assert ro.main(["publish", "--allow-stale", "--dry-run"]) == 0
    assert len(calls) == 1 and "--dry-run" in calls[0] and "--execute" not in calls[0]


def test_no_target_or_workflow_runs_the_commands_this_consolidation_replaced():
    mk = (ROOT / "Makefile").read_text()
    texts = {"Makefile": mk} | {p.relative_to(ROOT).as_posix(): p.read_text()
                                for p in sorted((ROOT / ".github/workflows").glob("*.y*ml"))}
    for name, text in texts.items():
        for gone in ("build_hf_artifacts.py fresh", "build_hf_artifacts.py publish",
                     "HF_PUBLISH_FLAGS=--allow-stale"):
            assert gone not in text, (name, gone)
        hf_publish = re.search(r"^hf-publish:.*?(?=^\S)", text, re.MULTILINE | re.DOTALL)
        if hf_publish:
            assert "--execute" not in hf_publish.group(0), (name, "hf-publish --execute")
    doc = (ROOT / "docs/RELEASE_ORDERING.md").read_text()
    assert "## Which command decides what" in doc and "D113" in doc
    assert "`make hf-fresh` (D095) is unchanged" not in doc


def test_on_this_branch_fresh_is_derived_from_the_verdict():
    s, f = ro.status(), ro.fresh()
    assert f["authority"]["verdict"] == s["verdict"]
    if s["verdict"] == "broken":
        assert f["answer"] == "broken"
        return
    assert (s["verdict"] == "stale") == bool(f["source_paths_changed_since"])
    if s["verdict"] == "stale":
        assert f["answer"] == "stale"
    if s["verdict"] == "closed":
        assert f["answer"] == "current" and f["strict_d095"]["fresh"] is False
    receipt = ro.read_json(ROOT, f"{HF}/{ro.hf.RECEIPT}")       # an upload is what a receipt says
    assert f["publication"]["recorded_as_uploaded"] == bool(receipt and receipt.get("uploaded") is True)
