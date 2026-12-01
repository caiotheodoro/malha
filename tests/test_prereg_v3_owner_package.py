"""The owner's package for the unpushed prereg-v3 tag: one hash list, the choices, a
decision only a person can complete, and preflight and postflight checks that read a
remote and never write to one. The push itself is exercised here against a scratch
repository on disk, by the test, never against a real remote."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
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


O = _load("prereg_v3_owner_package")
K, P = O.K, O.P
CLOSURE = json.loads((REPO / K.CLOSURE).read_text())
RECORD = json.loads((REPO / P.RECORD).read_text())
PKG = json.loads((REPO / O.PACKAGE).read_text())
HAVE_GIT = shutil.which("git") is not None and (REPO / ".git").exists()
SRC = (REPO / "scripts" / "prereg_v3_owner_package.py").read_text()


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout.strip()


def _copy(tmp: Path) -> Path:
    """What `build` and `check` read, in a directory with no git."""
    rels = [*O.evidence_files(CLOSURE), O.PACKAGE, O.DOC, O.PREFLIGHT, O.POSTFLIGHT]
    for rel in rels:
        if (REPO / rel).is_file():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / rel, tmp / rel)
    return tmp


def _filled(kind: str, **over) -> dict:
    d = O.decision_template(CLOSURE, kind)
    d.update({"decided_by": "A. Owner (test fixture, not a real decision)", "decided_on": "2026-12-02"})
    d.update(over)
    return d


def _write_decision(root: Path, d: dict) -> None:
    (root / O.DECISION).write_text(json.dumps(d, indent=1) + "\n")


# ------------------------------------------------------------------ the committed state
def test_committed_package_and_document_are_what_the_tree_gives():
    assert O.problems(REPO) == []
    assert PKG["recorded"]["tag_object"] == RECORD["tag_object_sha"]
    assert PKG["push"]["verdict"] == CLOSURE["push"]["verdict"]


def test_nothing_is_reported_as_pushed_and_no_decision_was_written_for_the_owner():
    """This lane decides nothing. The record, the audit and both observations say the tag
    is not on the remote, and a decision file, if one is ever tracked, must be valid."""
    assert RECORD["pushed"] is False
    assert PKG["remote_as_last_audited"]["tag_present_on_remote"] is False
    for rel in (O.PREFLIGHT, O.POSTFLIGHT):
        o = json.loads((REPO / rel).read_text())
        assert o["remote_tag_state"] == "not_pushed"
        assert f"refs/tags/{O.TAG}" not in o["remote_refs"]["tags"]
        assert o["nothing_was_written_to_the_remote"] is True
    pre = json.loads((REPO / O.PREFLIGHT).read_text())
    d, bad = O.decision_problems(REPO, CLOSURE)
    assert bad == []
    if d is None:
        assert pre["go"] is False and pre["push_command"] is None
        assert O.status(PKG, pre, None)[0] == "awaiting_owner_decision"


def test_the_script_has_no_command_that_writes_to_a_remote_or_makes_a_tag():
    calls = re.findall(r"_git\(((?:[^()]|\([^()]*\))*)\)", SRC)
    assert calls
    verbs = {m for c in calls for m in re.findall(r'"([a-z][a-z-]+)"', c)}
    assert verbs <= {"remote", "get-url", "ls-remote", "rev-parse", "cat-file", "rev-list", "fsck", "fetch",
                     "merge-base", "init"}, verbs
    assert "subprocess.run([\"git\", \"-C\", str(root), *args]" in SRC
    assert SRC.count("subprocess.") == 1


def test_hash_list_is_the_sha256_of_the_files_and_of_its_own_listing():
    ev = PKG["evidence"]
    assert ev["missing"] == [] and ev["n_files"] == len(ev["files"])
    for r in ev["files"]:
        data = (REPO / r["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == r["sha256"]
        assert len(data) == r["bytes"]
    listing = "".join(f"{r['sha256']}  {r['path']}\n" for r in ev["files"])
    assert hashlib.sha256(listing.encode()).hexdigest() == ev["listing_sha256"]
    paths = {r["path"] for r in ev["files"]}
    assert {P.RECORD, "PRE-REGISTRATION-V3.md", K.CLOSURE, P.OBJECTS, P.PROOF} <= paths
    # the two files the privacy gate refuses to track are not carried by the package either
    assert not any(p.startswith("results/v2/episodes_v21") for p in paths)


def test_chronology_claims_no_independent_clock_ahead_of_the_measurements():
    ch = PKG["chronology"]
    assert ch["independent_clocks_before_the_measurements"] == 0
    assert ch["service_clock_orders_registration_ahead_of_a_measurement"] is False
    clocks = [e["clock"] for e in ch["events"]]
    assert clocks.count("hosting service") == 1 and clocks[-1] == "hosting service"
    assert all(e["time_utc"] <= ch["events"][-1]["time_utc"] for e in ch["events"])
    assert PKG["not_shown"] == json.loads((REPO / P.PROOF).read_text())["not_shown"]
    assert P.wording_problems(REPO, [O.DOC]) == []


def test_choices_follow_the_verdict():
    by = {c["id"]: c for c in PKG["choices"]}
    assert set(by) == {"push", "decline", "attest"}
    assert by["push"]["decision_value"] == O.PUSH_DECISIONS[CLOSURE["push"]["verdict"]]
    assert by["push"]["needs_waiver_of_gate_findings"] is (CLOSURE["push"]["verdict"] == "owner_waiver_required")
    assert [f["path"] for f in by["push"]["findings_accepted_by_choosing_it"]] == \
        sorted(f["path"] for f in CLOSURE["gate_scan"]["file_findings"])
    blocked = json.loads(json.dumps(CLOSURE))
    blocked["push"]["verdict"] = "blocked_new_disclosure"
    assert O.choices(blocked, "recorded_objects_verified")[0]["available"] is False
    for c in PKG["choices"]:
        assert all("push" not in x.split("#")[0].replace("push_", "").replace("--decision", "")
                   or "decision-template" in x for x in c.get("commands_before", []) + c.get("commands_after", []))


def test_makefile_runs_the_check_in_the_provenance_gate():
    mk = (REPO / "Makefile").read_text()
    gate = mk[mk.index("provenance-gate:"):]
    gate = gate[:gate.index("\n\n")]
    assert "scripts/prereg_v3_owner_package.py check" in gate


# ------------------------------------------------------------------------- the decision
def test_template_is_not_a_decision_until_a_person_completes_it(tmp_path):
    root = _copy(tmp_path)
    for dec in ("push_with_waiver", "decline_push"):
        _write_decision(root, O.decision_template(CLOSURE, dec))
        _, bad = O.decision_problems(root, CLOSURE)
        assert any("decided_by" in b for b in bad) and any("decided_on" in b for b in bad)
        _write_decision(root, _filled(dec))
        assert O.decision_problems(root, CLOSURE)[1] == []
    assert O.main(["decision-template", "--decision", "push_gate_clean"]) == 1


@pytest.mark.parametrize("over, needle", [
    ({"findings_digest": "0" * 64}, "findings_digest"),
    ({"accepted_findings": []}, "accepted_findings"),
    ({"statement": "I accept."}, "statement"),
    ({"tag_object": "0" * 40}, "tag_object"),
    ({"decision": "push_gate_clean"}, "does not fit the verdict"),
    ({"decision": "push_now"}, "not one of"),
    ({"no_date_set_by_hand": False}, "no_date_set_by_hand"),
    ({"decided_by": "<owner>"}, "decided_by"),
])
def test_altered_decision_is_refused(tmp_path, over, needle):
    root = _copy(tmp_path)
    _write_decision(root, _filled("push_with_waiver", **over))
    _, bad = O.decision_problems(root, CLOSURE)
    assert any(needle in b for b in bad), bad
    assert any(needle in b for b in O.problems(root))


def test_a_decision_for_other_findings_does_not_carry_over():
    other = json.loads(json.dumps(CLOSURE))
    other["gate_scan"]["file_findings"][0]["occurrences"] += 1
    assert O.findings_digest(other) != O.findings_digest(CLOSURE)
    assert O.acceptance_sentence(CLOSURE, "push_with_waiver").count("workspace_id") == \
        len(CLOSURE["gate_scan"]["file_findings"])


# --------------------------------------------------------------------- the offline gate
def test_valid_decision_makes_the_package_stale_until_rebuilt(tmp_path):
    root = _copy(tmp_path)
    assert O.problems(root) == []
    _write_decision(root, _filled("decline_push"))
    assert any("stale" in b for b in O.problems(root))
    for rel, body in O.generated(root).items():
        (root / rel).write_text(body)
    assert O.problems(root) == []
    pkg = json.loads((root / O.PACKAGE).read_text())
    assert O.status(pkg, None, None)[0] == "declined"


def _edit(root: Path, rel: str, fn) -> None:
    o = json.loads((root / rel).read_text())
    fn(o)
    (root / rel).write_text(json.dumps(o, indent=1) + "\n")


def test_a_tag_reported_on_the_remote_without_an_owner_decision_fails(tmp_path):
    root = _copy(tmp_path)

    def pushed(o):
        o["remote_tag_state"] = "pushed_recorded_object"
        o["remote_refs"]["tags"][O.REF] = RECORD["tag_object_sha"]
        o["remote_refs"]["tags"][O.REF + "^{}"] = RECORD["commit_sha"]
    _edit(root, O.POSTFLIGHT, pushed)
    assert any("without the owner's decision" in b for b in O.problems(root))
    _write_decision(root, _filled("decline_push"))
    assert any("without the owner's decision" in b for b in O.problems(root))
    _write_decision(root, _filled("push_with_waiver"))
    assert not any("without the owner's decision" in b for b in O.problems(root))


def test_tampered_observations_fail(tmp_path):
    root = _copy(tmp_path)
    _edit(root, O.PREFLIGHT, lambda o: o.update(go=True, push_command="git push"))
    assert any("`go` is not what its checks give" in b for b in O.problems(root))
    root2 = _copy(tmp_path / "b")
    _edit(root2, O.POSTFLIGHT, lambda o: o["remote_refs"]["tags"].update({O.REF: "1" * 40}))
    assert any("remote_tag_state is not what the listed tags give" in b for b in O.problems(root2))
    root3 = _copy(tmp_path / "c")
    _edit(root3, O.POSTFLIGHT, lambda o: (o["remote_refs"]["tags"].update({O.REF: "1" * 40}),
                                          o.update(remote_tag_state="another_object_under_the_name")))
    assert any("not the recorded object was seen on the remote" in b for b in O.problems(root3))


def test_altered_evidence_file_makes_the_package_stale(tmp_path):
    root = _copy(tmp_path)
    f = root / "scripts/prereg_v3_remote_anchor.py"
    f.write_text(f.read_text() + "\n# changed\n")
    assert any(O.PACKAGE in b and "stale" in b for b in O.problems(root))


def test_tag_states():
    rec = RECORD
    assert O.tag_state({}, rec)[0] == "not_pushed"
    good = {O.REF: rec["tag_object_sha"], O.REF + "^{}": rec["commit_sha"]}
    assert O.tag_state(good, rec)[0] == "pushed_recorded_object"
    # a lightweight tag on the recorded commit is not the recorded annotated object
    assert O.tag_state({O.REF: rec["commit_sha"]}, rec)[0] == "another_object_under_the_name"
    assert O.tag_state({O.REF: "1" * 40, O.REF + "^{}": rec["commit_sha"]}, rec)[0] == \
        "another_object_under_the_name"


# ------------------------------------------------------------------------------ bundle
def test_bundle_is_reproducible_and_verified_against_the_package(tmp_path):
    a, b = O.bundle_bytes(REPO), O.bundle_bytes(REPO)
    assert a == b
    assert O.bundle_problems(a, REPO) == []
    i = a.index((REPO / "PRE-REGISTRATION-V3.md").read_bytes()[:40])
    assert any("PRE-REGISTRATION-V3.md" in x for x in O.bundle_problems(a[:i] + b"X" + a[i + 1:], REPO))


# ------------------------------------------------- preflight and postflight, with git
needs_git = pytest.mark.skipif(not HAVE_GIT, reason="needs git and a clone")


@pytest.fixture(scope="module")
def rebuilt(tmp_path_factory):
    """The recorded tag rebuilt once from the tree. Skips where the two files that live
    only on a public ref are not fetched."""
    into = tmp_path_factory.mktemp("rebuilt") / "repo"
    rc, log = K.reconstruct(REPO, into)
    if rc == 3:
        pytest.skip("the public ref that holds two files of the closure is not fetched here")
    assert rc == 0, log
    return into


@pytest.fixture(scope="module")
def gates():
    return K.problems(REPO)


@pytest.fixture()
def fast(monkeypatch, gates, tmp_path):
    """The closure gate is run once for the module; the decision file is looked for in a
    scratch path so that no test writes one into the tree."""
    monkeypatch.setattr(K, "problems", lambda root, use_git=True: gates)
    monkeypatch.setattr(O, "DECISION", str(tmp_path / "decision.json"))
    return tmp_path / "decision.json"


def _public_refs() -> dict[str, str]:
    refs = {f"refs/tags/{t['tag']}": t["commit_sha"]
            for t in json.loads((REPO / O.AUDIT).read_text())["tags"] if t.get("present_on_remote")}
    for f in O.findings(CLOSURE):
        for name in f["public_refs"]:
            refs[f"refs/heads/{name}"] = f["public_commit"]
    return refs


def _by(obs: dict) -> dict:
    return {r["id"]: r for r in obs["checks"]}


@needs_git
def test_preflight_is_no_go_without_a_decision_and_go_with_one(rebuilt, fast):
    refs = _public_refs()
    obs = O.preflight(REPO, source=rebuilt, refs=refs, env={}, fetch_refs=False)
    rows = _by(obs)
    assert obs["go"] is False and obs["push_command"] is None
    assert [k for k, r in rows.items() if r["ok"] is not True] == ["owner_decision"]
    fast.write_text(json.dumps(_filled("decline_push")))
    obs = O.preflight(REPO, source=rebuilt, refs=refs, env={}, fetch_refs=False)
    assert obs["go"] is False and _by(obs)["owner_decision"]["ok"] is False
    fast.write_text(json.dumps(_filled("push_with_waiver")))
    obs = O.preflight(REPO, source=rebuilt, refs=refs, env={}, fetch_refs=False)
    assert obs["go"] is True and obs["push_command"].endswith(f"{O.REF}:{O.REF}")
    assert [r["id"] for r in obs["checks"]] == [i for i, _ in O.PREFLIGHT_CHECKS]


@needs_git
def test_preflight_refuses_a_set_date_a_tag_already_there_and_a_finding_no_longer_public(rebuilt, fast):
    fast.write_text(json.dumps(_filled("push_with_waiver")))
    refs = _public_refs()
    obs = O.preflight(REPO, source=rebuilt, refs=refs, env={"GIT_COMMITTER_DATE": "2026-11-01T00:00:00Z"},
                      fetch_refs=False)
    assert obs["go"] is False and _by(obs)["no_date_in_environment"]["ok"] is False
    there = dict(refs, **{O.REF: RECORD["tag_object_sha"], O.REF + "^{}": RECORD["commit_sha"]})
    obs = O.preflight(REPO, source=rebuilt, refs=there, env={}, fetch_refs=False)
    assert obs["go"] is False and _by(obs)["remote_has_no_tag"]["ok"] is False
    gone = {k: v for k, v in refs.items() if not k.startswith("refs/heads/")}
    obs = O.preflight(REPO, source=rebuilt, refs=gone, env={}, fetch_refs=False)
    assert obs["go"] is False and _by(obs)["findings_still_public"]["ok"] is False


@needs_git
def test_preflight_refuses_a_source_whose_tag_is_another_object(rebuilt, fast, tmp_path):
    """A tag made today under the registered name, on the recorded commit, with a date set
    by hand to the recorded second: still another object, and refused."""
    fast.write_text(json.dumps(_filled("push_with_waiver")))
    fake = tmp_path / "fake"
    shutil.copytree(rebuilt, fake)
    _git(fake, "update-ref", "-d", O.REF)
    env = {"GIT_COMMITTER_DATE": RECORD["tagger_date"], "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x",
           "PATH": __import__("os").environ["PATH"]}
    subprocess.run(["git", "-C", str(fake), "tag", "-a", O.TAG, "-m", "prereg-v3", RECORD["commit_sha"]],
                   check=True, env=env, capture_output=True)
    assert _git(fake, "rev-parse", O.REF) != RECORD["tag_object_sha"]
    obs = O.preflight(REPO, source=fake, refs=_public_refs(), env={}, fetch_refs=False)
    assert obs["go"] is False and _by(obs)["source_is_recorded_object"]["ok"] is False


@needs_git
def test_postflight_after_a_push_to_a_scratch_remote(rebuilt, fast, tmp_path):
    """The whole path on disk: go, the owner's command run by the test against a scratch
    bare repository, postflight reads it back and fetches the recorded bytes."""
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "--bare", "--quiet", str(remote))
    before = _public_refs()
    post = O.postflight(REPO, str(remote), before=before, refs=dict(before))
    assert post["remote_tag_state"] == "not_pushed" and post["ok"] is True and post["follow_up"] == []
    fast.write_text(json.dumps(_filled("push_with_waiver")))
    assert O.preflight(REPO, source=rebuilt, refs=before, env={}, fetch_refs=False)["go"] is True
    _git(rebuilt, "push", "--quiet", str(remote), f"{O.REF}:{O.REF}")
    listed = O.ls_remote(REPO, str(remote))
    assert listed == {O.REF: RECORD["tag_object_sha"], O.REF + "^{}": RECORD["commit_sha"]}
    post = O.postflight(REPO, str(remote), before=before, refs={**before, **listed})
    rows = _by(post)
    assert post["remote_tag_state"] == "pushed_recorded_object" and post["ok"] is True
    assert rows["fetched_objects_are_recorded"]["ok"] is True and rows["no_ref_rewritten"]["ok"] is True
    assert rows["owner_decision"]["ok"] is True and post["follow_up"]
    # the same remote state with no decision on file is a failure, not a pass
    fast.unlink()
    post = O.postflight(REPO, str(remote), before=before, refs={**before, **listed}, fetch=False)
    assert post["ok"] is False and _by(post)["owner_decision"]["ok"] is False


@needs_git
def test_postflight_sees_a_moved_ref_a_deleted_ref_and_another_object_under_the_name(fast):
    before = _public_refs()
    name = next(k for k in before if k.startswith("refs/heads/"))
    moved = dict(before, **{name: "2" * 40})
    post = O.postflight(REPO, "unused", before=before, refs=moved)
    assert post["ok"] is False and "not shown here to be a fast-forward" in _by(post)["no_ref_rewritten"]["detail"]
    post = O.postflight(REPO, "unused", before=before, refs={k: v for k, v in before.items() if k != name})
    assert post["ok"] is False and "deleted" in _by(post)["no_ref_rewritten"]["detail"]
    tag = next(k for k in before if k.startswith("refs/tags/"))
    post = O.postflight(REPO, "unused", before=before, refs=dict(before, **{tag: "3" * 40}))
    assert post["ok"] is False and _by(post)["registration_tags_unchanged"]["ok"] is False
    post = O.postflight(REPO, "unused", before=before, refs=dict(before, **{O.REF: "4" * 40}))
    assert post["ok"] is False and post["remote_tag_state"] == "another_object_under_the_name"
