"""D140: the committed Hugging Face release files read together, the planned commands
and their credential scope, the stale-release attacks, and the gate that never uploads.
D146: attacks and controls are told apart, a control starts from a state its row reads
otherwise, the attacks on git's answer are seen whether or not the committed proof lags, and a lagging
row says how far.

Nothing here builds the folder, contacts a remote or starts the pinned CLI."""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_hf_artifacts as hf
import hf_readiness as rd

PLAN = f"{rd.HF_INDEX}/UPLOAD_PLAN.json"
MAN = f"{rd.HF_INDEX}/MANIFEST.json"
ROW = "offline_proof_package_commit"
# The attacks of D140, by name. D146 changes how three of them are set up and none of what
# they must show; a name leaving this list is an attack that is no longer made.
D140_ATTACKS = [
    "index_of_another_commit", "plan_of_an_older_manifest", "manifest_rebuilt_after_the_plan",
    "checksums_of_another_build", "plan_page_of_another_plan", "listing_of_another_observation", "offline_plan",
    "plan_says_uploaded", "receipt_of_an_older_release", "cross_gzip_of_an_older_commit",
    "cross_gzip_other_invariant", "cross_gzip_other_tar", "cross_gzip_other_archive",
    "cross_gzip_build_fails_under_a_green_summary", "builder_edited_after_cross_gzip",
    "builder_edited_after_offline_proof", "receipts_of_different_builders",
    "proof_row_fails_under_a_green_summary", "proof_row_edited_to_pass", "proof_leaked_the_token",
    "proof_says_uploaded", "proof_replay_sent_a_credential", "proof_second_build_differed",
    "proof_of_another_line_of_work", "proof_of_an_older_builder", "proof_commit_unknown_to_git",
    "proof_at_the_index_commit_with_another_digest", "upload_to_another_repository",
    "upload_as_a_model_repository", "upload_that_deletes", "upload_to_a_branch", "upload_as_a_pull_request",
    "upload_of_another_folder", "upload_of_another_commit", "token_on_the_command_line", "token_shaped_string",
    "login_step", "unpinned_cli", "old_tag_not_pinned", "old_tag_unpinned", "release_tag_pinned_elsewhere",
    "foreign_tag", "repository_deletion_step", "tag_deletion_step", "second_upload",
    "shell_after_the_round_trip", "piped_command", "round_trip_of_main", "no_account_check",
    "release_tag_before_upload",
]


@pytest.fixture(scope="module")
def files():
    return rd.load(ROOT)


def by_id(rows):
    return {r["id"]: r for r in rows}


def test_committed_files_do_not_contradict_each_other(files):
    """True on every branch: a `fails` row means two committed files cannot both be true.
    `stale` and `lagging` are states of the closing order and are not asserted here."""
    rep = rd.read(ROOT)
    failing = [(r["id"], r["detail"]) for r in rep["rows"] if r["status"] == "fails"]
    assert failing == []
    assert rep["uploaded"] is False and rep["source_commit"]
    assert {r["status"] for r in rep["rows"]} <= set(rd.STATUSES)
    # a row that names a next command is a stale or unchecked one, and only those
    assert all((r["renew"] is not None) == (r["status"] in ("stale", "not_checked")) for r in rep["rows"])


def test_the_committed_plan_stays_inside_its_target(files):
    plan = json.loads(files[PLAN])
    assert rd.command_problems(plan) == []
    cl = rd.classify(plan)
    tgt = plan["target"]
    writes = [c for c in cl if c["credential"] == rd.WRITE]
    assert all(f"{tgt['repo_type']}s/{tgt['repo_id']}" in c["needs"] for c in writes)
    assert all(c["writes"] for c in writes)
    assert [c["kind"] for c in cl if c["credential"] == rd.IDENTITY] == ["auth whoami"]
    assert cl[0]["kind"] == "auth whoami" and cl[-1]["kind"] == "download" and cl[-1]["credential"] == rd.NONE
    assert not any(c["writes"] for c in cl if c["credential"] != rd.WRITE)


def test_the_printed_commands_are_the_plans_and_carry_no_credential(files):
    plan = json.loads(files[PLAN])
    text = rd.render_commands(plan)
    for s in plan["steps"]:
        assert s["command"] in text
    assert "Printed, not run" in text and "every command is inside the plan's target" in text
    assert not rd.TOKEN_SHAPE.search(text) and "auth login" not in text and "--token" not in text
    # the token is given to one process, from a file the operator names; never exported or stored here
    assert 'HF_TOKEN="$(cat "$MALHA_HF_TOKEN_FILE")" make hf-publish' in text
    assert "export HF_TOKEN" not in text
    plan["steps"][2]["command"] += " --delete '*'"
    assert "NOT PASSED; do not run these" in rd.render_commands(plan)


def test_every_stale_release_attack_is_seen(files):
    rows = rd.run_attacks(files)
    assert len(rows) == len(rd.ATTACKS) and len({r["name"] for r in rows}) == len(rows)
    assert [r["name"] for r in rows if r["applicable"] and not r["seen"]] == []
    base = by_id(rd.consistency(files, dict(rd.CLEAN_GIT)))
    attacks = [r for r in rows if r["kind"] == "attack"]
    for r in attacks:
        if not r["applicable"]:
            continue
        assert r["status_before"] == base[r["row"]]["status"], r["name"]
        # where the committed row holds, the attack is what moved it
        if base[r["row"]]["status"] == "holds":
            assert r["seen"] and not r["vacuous"], r["name"]
    seen_rows = {r["row"] for r in attacks if r["seen"] and not r["vacuous"]}
    # every row of the reading has at least one attack that moves it
    assert {i for i, row in base.items() if row["status"] == "holds"} <= seen_rows | {"index_readable"}
    # an attack is a refusal: no attack expects a status the verdict lets through
    assert {r["expected"] for r in attacks} == {"fails", "stale", "not_checked"}


def test_the_attacks_of_d140_are_all_still_made_and_still_refused(files):
    """D146 reclassified one row as a control and added one; it removed no attack."""
    assert len(D140_ATTACKS) == len(set(D140_ATTACKS)) >= 50
    rows = {r["name"]: r for r in rd.run_attacks(files)}
    assert [n for n, r in rows.items() if r["kind"] == "attack"] == D140_ATTACKS
    for n in D140_ATTACKS:
        r = rows[n]
        assert r["applicable"] and r["seen"] and r["observed"] == r["expected"], n
        assert rd.verdict([{"status": r["observed"]}]) != "consistent", n
    assert sorted(rd.CONTROLS) == sorted(n for n, r in rows.items() if r["kind"] == "control")
    assert "proof_older_with_the_same_builder" in rd.CONTROLS


def test_a_control_starts_from_a_refused_state_and_is_never_vacuous(files):
    """The control of D140 changed nothing and expected the status the committed row
    already had, so it showed nothing (the wave-8 verifier's `vacuous`). A control now
    sets up the state its row refuses or reads otherwise, removes the cause, and the row
    must move; that does not depend on what the committed files say."""
    rows = {r["name"]: r for r in rd.run_attacks(files) if r["kind"] == "control"}
    assert set(rows) == set(rd.CONTROLS) and len(rows) >= 2
    for n, r in rows.items():
        assert r["applicable"] and r["seen"] and not r["vacuous"], n
        assert r["status_before"] != r["expected"] and r["row"] == ROW, n
        # what a control ends in is a state the verdict accepts
        assert rd.verdict([{"status": r["observed"]}]) == "consistent", n
    c = rows["proof_older_with_the_same_builder"]
    assert (c["status_before"], c["observed"]) == ("stale", "lagging")
    c = rows["proof_measured_again_at_the_index_commit"]
    assert (c["status_before"], c["observed"]) == ("lagging", "holds")


def test_a_control_that_changes_nothing_is_reported_and_fails_the_command(files, monkeypatch):
    """The form the control had under D140, kept as a fixture: no starting state, no change."""
    old = ("control_that_changes_nothing", "the proof's commit is an ancestor with the same builders",
           lambda f, g: rd._proof_elsewhere(f), ROW, "lagging")
    lagging = dict(files)
    rd._proof_elsewhere(lagging)
    monkeypatch.setattr(rd, "ATTACKS", (old,))
    (r,) = rd.run_attacks(lagging)
    assert r["vacuous"] and r["status_before"] == r["observed"] == "lagging"
    assert not rd.attacks_ok([r]) and "vacuous" in rd.render_attacks([r])
    # a control whose starting state already has the expected status is vacuous too
    monkeypatch.setattr(rd, "ATTACKS", ((*old, lambda f, g: rd._proof_elsewhere(f)),))
    (r,) = rd.run_attacks(files)
    assert r["kind"] == "control" and r["vacuous"] and not rd.attacks_ok([r])
    # and one that is not accepted is not seen
    monkeypatch.setattr(rd, "ATTACKS", ((*old[:4], "holds", rd._git_says(known=False)),))
    (r,) = rd.run_attacks(files)
    assert not r["seen"] and not r["vacuous"] and not rd.attacks_ok([r])
    assert "NOT SEEN" in rd.render_attacks([r])


def _with_the_proof(files, where):
    f = dict(files)
    if where == "at the index commit":
        rd._proof_at_the_index_commit(f, None)
    else:
        rd._proof_elsewhere(f)
    same = json.loads(f[rd.OFFLINE_PROOF])["package"]["source"]["commit"] == json.loads(f[MAN])["source"]["commit"]
    assert same == (where == "at the index commit")
    return f


@pytest.mark.parametrize("where", ["at the index commit", "at an earlier commit"])
def test_attacks_and_controls_are_seen_in_both_states_of_the_committed_proof(files, where):
    """After `make hf-offline-proof` the section names the index's commit and the row holds
    without asking git; after `make release-refresh` it lags. Under D140 the three attacks
    on git's answer and the control were applied without moving the proof, so with a fresh
    receipt none of them could be seen. Each now holds in both states."""
    f = _with_the_proof(files, where)
    base = by_id(rd.consistency(f, dict(rd.CLEAN_GIT)))
    assert base[ROW]["status"] == ("holds" if where == "at the index commit" else "lagging")
    rows = rd.run_attacks(f)
    on_row = [r for r in rows if r["row"] == ROW]
    assert {r["name"] for r in on_row} >= {"proof_of_another_line_of_work", "proof_of_an_older_builder",
                                           "proof_commit_unknown_to_git", *rd.CONTROLS}
    for r in on_row:
        assert r["applicable"] and r["seen"] and not r["vacuous"], (where, r["name"], r["status_before"], r["observed"])
    assert rd.attacks_ok(rows) == rd.attacks_ok(rd.run_attacks(files))
    out = rd.render_attacks(rows)
    assert "\nattacks: " in out and "\ncontrols: " in out and "refused" in out and "accepted" in out


def test_the_attacks_command_exits_zero_only_when_everything_is_seen(files, capsys):
    rows = rd.run_attacks(files)
    assert rd.main(["attacks"]) == (0 if rd.attacks_ok(rows) else 1)
    assert capsys.readouterr().out.strip() == rd.render_attacks(rows)
    for flip in ({"seen": False}, {"vacuous": True}, {"applicable": False}):
        assert not rd.attacks_ok([{"applicable": True, "seen": True, "vacuous": False, **flip}])
    assert rd.attacks_ok([{"applicable": True, "seen": True, "vacuous": False}])


def test_attacks_do_not_touch_the_files_they_are_given(files):
    before = dict(files)
    rd.run_attacks(files)
    assert files == before


def test_the_offline_proof_lags_only_behind_the_same_builder(files):
    """The package section is a source path, so it is about an earlier commit than the
    index. That is `lagging` only for an ancestor with the same builders; a builder that
    changed in between is `stale`, another line of work `fails`, an unknown commit is
    `not_checked`, and none of the three is `consistent`."""
    def status(**facts):
        rows = rd.consistency(files, {**rd.CLEAN_GIT, **facts})
        return by_id(rows)["offline_proof_package_commit"]["status"], rd.verdict(rows)

    proof = json.loads(files[rd.OFFLINE_PROOF])["package"]["source"]["commit"]
    src = json.loads(files[f"{rd.HF_INDEX}/MANIFEST.json"])["source"]["commit"]
    if proof != src:
        assert status()[0] == "lagging"
        assert status(builders_that_differ_between_them=["scripts/build_release.py"])[0] == "stale"
        assert status(proof_commit_is_ancestor_of_source=False) == ("fails", "fails")
        assert status(known=False)[0] == "not_checked"
        assert rd.verdict([{"status": "not_checked"}]) == "stale"
    # and git's own answer for this clone is one of the four
    facts = rd.git_facts(ROOT, proof, src)
    got = by_id(rd.consistency(files, facts))["offline_proof_package_commit"]["status"]
    assert got in ("holds", "lagging", "stale", "not_checked")


def _g(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture()
def history(tmp_path):
    """A scratch repository with the shape of the closing order: P, where the proof is
    measured; S1, which differs from P by the proof's own output and by layer paths only;
    S2, where another source path moved too."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _g(repo, "init", "-q")
    _g(repo, "config", "user.name", "t")           # the scratch repository's own identity (D143)
    _g(repo, "config", "user.email", "t" + "@example.invalid")
    _g(repo, "config", "commit.gpgsign", "false")

    def commit(changes):
        for rel, text in changes.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text)
        _g(repo, "add", "-A")
        _g(repo, "commit", "-q", "-m", "c")
        return _g(repo, "rev-parse", "HEAD")

    builders = {b: "builder\n" for b in rd.BUILD_BUILDERS}
    p = commit({**builders, rd.OFFLINE_PROOF: "{}\n", rd.OFFLINE_PROOF_NOTE: "old\n", "README.md": "a\n",
                f"{rd.HF_INDEX}/MANIFEST.json": "{}\n"})
    s1 = commit({rd.OFFLINE_PROOF: '{"measured": "P"}\n', rd.OFFLINE_PROOF_NOTE: "new\n",
                 f"{rd.HF_INDEX}/MANIFEST.json": '{"names": "P"}\n', "results/ci/receipt.json": "{}\n"})
    s2 = commit({"README.md": "b\n"})
    return repo, p, s1, s2


def test_git_says_which_source_paths_moved_and_layer_paths_do_not_count(history):
    repo, p, s1, s2 = history
    f1 = rd.git_facts(repo, p, s1)
    assert f1["known"] and f1["proof_commit_is_ancestor_of_source"] and f1["builders_that_differ_between_them"] == []
    # release/, results/ci/ and, since D156, the proof's own output are layers of D107, not source
    assert f1["source_paths_that_differ_between_them"] == []
    f2 = rd.git_facts(repo, p, s2)
    assert f2["source_paths_that_differ_between_them"] == ["README.md"]
    assert rd.git_facts(repo, s2, p)["proof_commit_is_ancestor_of_source"] is False
    assert rd.source_paths_moved(repo, p, "0" * 40) is None
    assert rd.git_facts(repo, "0" * 40, s1) == {"known": False}


def test_a_lagging_row_says_how_far_it_lags(files, history):
    """`minimal` only when no source path moved (the proof's own output is a layer since
    D156); anything else is counted and named, and the row says whether the audited folder is the index's."""
    repo, p, s1, s2 = history
    f = _with_the_proof(files, "at an earlier commit")
    g1, g2 = rd.git_facts(repo, p, s1), rd.git_facts(repo, p, s2)
    l1, l2 = rd.lag(f, g1), rd.lag(f, g2)
    assert (l1["kind"], l1["n_other_than_the_proofs_own_output"], l1["commits"]) == ("minimal", 0, "1")
    assert (l2["kind"], l2["n_other_than_the_proofs_own_output"], l2["first_other_paths"], l2["commits"]) == \
        ("source_moved", 1, ["README.md"], "2")
    assert rd.lag(f, dict(rd.CLEAN_GIT))["kind"] == "not_measured" == rd.lag(f, None)["kind"]
    for g, needle in ((g1, "lag minimal"), (g2, "lag not minimal: 1 source paths"), (dict(rd.CLEAN_GIT), "was not read")):
        row = by_id(rd.consistency(f, g))[ROW]
        assert row["status"] == "lagging" and needle in row["detail"] and row["renew"] is None, needle
        assert "audited by `gate`" in row["detail"] and "step 3b" in row["detail"]
    # the two folders are compared by the digest each record carries
    man = json.loads(f[MAN])["commit_invariant_sha256"]
    for digest, same in ((man, True), ("0" * 64, False), (None, None)):
        rd._edit(f, rd.OFFLINE_PROOF, lambda o, d=digest: o["package"].update(commit_invariant_sha256=d))
        assert rd.lag(f, g1)["folder_contents_equal"] is same
        assert ("one commit-invariant digest" in by_id(rd.consistency(f, g1))[ROW]["detail"]) == (same is True)
    # how far a row lags never changes its status: a builder that moved is still stale
    g2["builders_that_differ_between_them"] = ["scripts/build_release.py"]
    assert by_id(rd.consistency(f, g2))[ROW]["status"] == "stale"


def test_the_reading_of_this_clone_reports_a_lag_only_for_a_lagging_row():
    rep = rd.read(ROOT)
    row = by_id(rep["rows"])[ROW]
    if row["status"] == "lagging":
        g = rep["offline_proof_lag"]
        assert g["kind"] in ("minimal", "source_moved", "not_measured")
        assert g["commits"] == rep["git"]["commits_between"]
        assert ("lag minimal" in row["detail"]) == (g["kind"] == "minimal")
        assert ("lag not minimal" in row["detail"]) == (g["kind"] == "source_moved")
    else:
        assert rep["offline_proof_lag"] is None
    if row["status"] == "holds":  # measured from the index's commit: the digests are the manifest's
        pk = json.loads((ROOT / rd.OFFLINE_PROOF).read_text())["package"]
        man = json.loads((ROOT / MAN).read_text())
        assert pk["source"]["commit"] == man["source"]["commit"] == rep["source_commit"]
        assert pk["commit_invariant_sha256"] == man["commit_invariant_sha256"]


def test_the_proofs_own_output_is_a_layer_of_d107_since_d155():
    """Until D156 the receipt and its note were in no layer, so a commit that carried a new
    measurement had another source than the one that was measured and every closed head
    read `lagging`. They are a layer now: a commit that carries a measurement of the
    index's commit leaves the source digest where it was."""
    import hf_offline_proof as op
    import release_ordering as ro
    assert rd.PROOF_OUTPUT == (op.RECEIPT, op.NOTE) == (ro.OFFLINE_PROOF, ro.OFFLINE_PROOF_NOTE)
    assert all(ro.layer_of(p) == "offline_proof" for p in rd.PROOF_OUTPUT)
    assert ro.layer_of(rd.CROSS_GZIP) == "cross_gzip"
    # after the cross-gzip receipt and before the CI receipts, which are about the tree that holds it
    names = ro.LAYER_NAMES
    assert names.index("cross_gzip") < names.index("offline_proof") < names.index("ci")


def test_a_lagging_or_stale_proof_is_what_the_closing_order_refuses(files, history):
    """The verdict of this script accepts a `lagging` row; the layer check of D156 does
    not, so no closed head can carry one. Each refused state is paired with the accepted
    one it was made from."""
    import release_ordering as ro
    repo, p, s1, _s2 = history
    held = json.loads(_with_the_proof(files, "at the index commit")[rd.OFFLINE_PROOF])
    src = held["package"]["source"]["commit"]

    def layer(receipt):
        (repo / rd.OFFLINE_PROOF).write_text(json.dumps(receipt))
        return ro.offline_proof_layer(repo, src)

    assert layer(held) == []                                            # control: accepted
    lagging = json.loads(_with_the_proof(files, "at an earlier commit")[rd.OFFLINE_PROOF])
    assert lagging["package"]["source"]["commit"] != src
    assert by_id(rd.consistency(_with_the_proof(files, "at an earlier commit"),
                                rd.git_facts(repo, p, s1)))[ROW]["status"] == "lagging"
    assert any("not from the index's commit" in x for x in layer(lagging))
    for change, needle in (
            (lambda o: o["package"]["against_the_committed_index"].update(verdict="gzip_only"), "identical"),
            (lambda o: o["package"]["against_the_committed_index"].update(commit_invariant_equal=False), "identical"),
            (lambda o: o.update(uploaded=True), "nothing was uploaded"),
            (lambda o: o.pop("package"), "not from the index's commit")):
        o = json.loads(json.dumps(held))
        change(o)
        assert any(needle in x for x in layer(o)), needle
    (repo / rd.OFFLINE_PROOF).unlink()
    assert ro.offline_proof_layer(repo, src) == [f"{rd.OFFLINE_PROOF} is absent"]


def test_verdict_and_exit_codes():
    assert rd.verdict([{"status": "holds"}, {"status": "lagging"}]) == "consistent"
    assert rd.verdict([{"status": "holds"}, {"status": "stale"}]) == "stale"
    assert rd.verdict([{"status": "stale"}, {"status": "fails"}]) == "fails"
    assert rd.EXIT == {"consistent": 0, "stale": 1, "fails": 2}
    # the gate's exit for "ready, no credential" is the publish command's
    assert rd.GATE_EXIT["ready_no_credential"] == hf.PUBLISH_EXIT["no_credentials"] == 3
    assert rd.GATE_EXIT["ready"] == 0 and rd.GATE_EXIT["not_ready"] == 2


def _gate(tmp_path, env, *, verdict="consistent", closure=(), audit=None, src="s" * 40):
    audit = audit or {"run": True, "commit": src, "n_checks": 1, "n_failed": 0, "audit_ok": True,
                      "against_index": "identical", "failed": []}
    rep = {"verdict": verdict, "source_commit": src,
           "rows": [{"id": "x", "status": "holds" if verdict == "consistent" else verdict, "detail": "", "what": "w"}]}
    return rd.gate(ROOT, tmp_path, env=env, closure=lambda repo: list(closure),
                   audit=lambda repo, folder, index: audit, reader=lambda repo: rep)


def test_gate_is_ready_only_with_everything_and_reads_no_token_value(tmp_path, capsys):
    secret = "marked-token-not-a-credential"
    no_cred = {"HF_HOME": str(tmp_path / "empty")}
    cred = {**no_cred, "HF_TOKEN": secret}
    g = _gate(tmp_path, no_cred)
    assert g["verdict"] == "ready_no_credential" and g["uploaded"] is False and g["reasons"] == []
    g = _gate(tmp_path, cred)
    assert g["verdict"] == "ready" and g["credentials"] == {"present": True, "sources": ["HF_TOKEN"]}
    assert secret not in json.dumps(g) and secret not in rd.render_gate(g)
    assert "cannot" in rd.render_gate(g) and "uploaded nothing" in rd.render_gate(g)
    # a credential never turns a head that is not ready into a ready one
    for kw in ({"verdict": "stale"}, {"verdict": "fails"}, {"closure": ["release ordering: OPEN"]},
               {"audit": {"run": False, "why": "no folder"}},
               {"audit": {"run": True, "commit": "s" * 40, "n_checks": 16, "n_failed": 1, "audit_ok": False,
                          "against_index": "identical", "failed": ["x"]}},
               {"audit": {"run": True, "commit": "s" * 40, "n_checks": 16, "n_failed": 0, "audit_ok": True,
                          "against_index": "gzip_only", "failed": []}},
               {"audit": {"run": True, "commit": "o" * 40, "n_checks": 16, "n_failed": 0, "audit_ok": True,
                          "against_index": "identical", "failed": []}}):
        for env in (cred, no_cred):
            g = _gate(tmp_path, env, **kw)
            assert g["verdict"] == "not_ready" and g["reasons"], kw
            assert "a credential does not change that" in rd.render_gate(g)


def test_gate_without_a_built_folder_says_so_and_does_not_build(tmp_path):
    au = rd.audit_folder(ROOT, tmp_path / "nothing", ROOT / rd.HF_INDEX)
    assert au["run"] is False and "HF_PUBLISH_FLAGS=--dry-run" in au["why"]
    assert not (tmp_path / "nothing").exists()


def _calls(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            yield (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")), node


def test_the_script_has_no_way_to_upload_or_to_obtain_a_credential():
    src = (ROOT / "scripts/hf_readiness.py").read_text()
    tree = ast.parse(src)
    names = {n for n, _ in _calls(tree)}
    # nothing of the builder that plans against a remote, runs the CLI or uploads is called
    assert names & {"cmd_upload", "cmd_publish", "remote_state", "github_state", "check_cli", "urlopen",
                    "getpass", "input", "login", "write_text", "write_bytes", "open"} == set()
    # the only child processes are git
    for name, node in _calls(tree):
        if name == "run":
            assert ast.unparse(node.args[0]).startswith("['git'"), ast.unparse(node)
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not imported & {"urllib", "urllib.request", "http.client", "socket", "requests", "huggingface_hub",
                           "getpass"}
    # a token's value is never read: the environment is passed whole to the builder's presence check
    assert "environ[" not in src and "getenv" not in src and '.get("HF_TOKEN' not in src


def test_makefile_targets_exist_and_none_can_upload():
    mk = (ROOT / "Makefile").read_text()
    phony = mk.split("\n\n")[0]
    for target in ("hf-readiness", "hf-readiness-attacks", "hf-commands", "hf-upload-gate"):
        assert f"\n{target}:" in mk and target in phony, target
        recipe = mk.split(f"\n{target}:")[1].split("\n\n")[0]
        assert "scripts/hf_readiness.py" in recipe
        assert "publish" not in recipe.split("##")[0] and "hf-publish" not in recipe.split("\n", 1)[1]
    # no recipe and no workflow logs in, sets a token or passes one
    texts = {"Makefile": mk} | {p.name: p.read_text() for p in sorted((ROOT / ".github/workflows").glob("*.y*ml"))}
    for name, text in texts.items():
        recipes = "\n".join(ln for ln in text.splitlines() if ln.startswith("\t") or name != "Makefile")
        assert not re.search(r"auth\s+login|--token\b|HF_TOKEN\s*[:=]|HUGGING_FACE_HUB_TOKEN\s*[:=]|secrets\.HF", recipes), name


def test_the_runbook_names_the_commands_and_types_no_figure():
    doc = (ROOT / "docs/HF_UPLOAD_RUNBOOK.md").read_text()
    for needle in ("make hf-readiness", "make hf-readiness-attacks", "make hf-commands", "make hf-upload-gate",
                   "make hf-offline-proof", "make hf-cross-gzip-check", "make release-closure-check",
                   "make hf-remote-compare", "HF_PUBLISH_FLAGS=--dry-run", "MALHA_HF_TOKEN_FILE",
                   "lagging", rd.DECISION, rd.ATTACKS_DECISION, "minimal", "control"):
        assert needle in doc, needle
    # no digest, no commit and no count is typed: they are in the files the commands read
    assert not re.search(r"\b[0-9a-f]{12,}\b", doc)
    assert not re.search(r"\b\d{2,}\s+(?:files|rows|attacks|checks|builds|paths)\b", doc)
    assert not rd.TOKEN_SHAPE.search(doc) and "export HF_TOKEN=" not in doc
    # the runbook does not say the folder is on the hub
    import release_ordering as ro
    assert not [ln for ln in doc.splitlines() if ro.CLAIM.search(ln) and not ro.NOT_A_CLAIM.search(ln)]
