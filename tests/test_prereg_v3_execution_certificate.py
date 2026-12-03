"""The push / no-push certificate for the unpushed prereg-v3 tag: the six sections it
recomputes without the scripts that wrote the records, the verdict, and what each kind of
damage does to it. No test makes, moves or sends a tag, in the tree or in a scratch
repository; git is asked to hash bytes and to list refs, and where a repository that holds
a tag is needed its answers are given by a stand-in. The owner decisions used here are
fixtures written into temporary directories and say so."""
from __future__ import annotations

import ast
import base64
import copy
import importlib.util
import json
import shutil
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


C = _load("prereg_v3_execution_certificate")
RECORD = json.loads((REPO / C.RECORD).read_text())
WANT = RECORD["tag_object_sha"]
COMMITTED = json.loads((REPO / C.CERT).read_text())


def _edit(root: Path, rel: str, fn) -> None:
    d = json.loads((root / rel).read_text())
    fn(d)
    (root / rel).write_text(json.dumps(d, indent=1) + "\n")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """What the certificate reads, in a directory with no git and no owner decision."""
    t = C.Tree(REPO)
    tagged = C.tree_files(t.objs, RECORD["tree_sha"])
    rels = [r for r in (*C.INPUTS, C.STATEMENT, C.CERT, C.DOC) if (REPO / r).is_file()]
    rels += [p for p in tagged if C.FROZEN.fullmatch(p) or p.startswith("results/v22/")]
    rels += [f"scripts/{f.name}" for f in (REPO / "scripts").glob("*.py")]
    for rel in rels:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    shutil.copytree(REPO / t.closure["blob_dir"], tmp_path / t.closure["blob_dir"])
    assert not (tmp_path / C.DECISION).exists()
    return tmp_path


def _fails(c: dict) -> set[str]:
    return {b for b in c["blocking"] if not b.startswith("authorisation.")}


# ------------------------------------------------------------- the committed certificate
def test_committed_certificate_is_what_the_tree_gives():
    assert C.problems(REPO, live=False) == []
    assert C.certificate_problems(COMMITTED, REPO) == []
    assert [s["id"] for s in COMMITTED["sections"]] == list(C.SECTIONS)
    assert COMMITTED["sections_ok"] and all(s["ok"] for s in COMMITTED["sections"])
    assert COMMITTED["recorded"]["tag_object"] == WANT
    assert COMMITTED["recorded"]["commit"] == RECORD["commit_sha"]
    assert COMMITTED["recorded"]["registration_blob"] == RECORD["registration_blob_sha"]


def test_verdict_follows_the_records_and_no_decision_means_no_push():
    c = COMMITTED
    assert (c["verdict"] == "push") == (c["verdict_class"] == "push_permitted")
    assert (c["permitted_command"] is not None) == (c["verdict"] == "push")
    if not (REPO / C.DECISION).is_file():
        assert c["verdict"] == "no_push" and c["verdict_class"] == "awaiting_owner_decision"
        assert "authorisation.owner_decision_to_push_on_file" in c["blocking"]
        assert all(b.startswith("authorisation.") for b in c["blocking"])
        assert c["inputs"][C.DECISION] is None


def test_gate_exit_codes_on_the_committed_tree(capsys):
    assert C.main(["check"]) == 0
    want = 0 if COMMITTED["verdict"] == "push" else 2
    assert C.main(["gate"]) == want
    assert C.main(["verify", str(REPO / C.CERT)]) == want
    assert COMMITTED["verdict"] in capsys.readouterr().out


def test_the_script_reads_the_records_without_the_scripts_that_wrote_them():
    src = (REPO / "scripts" / "prereg_v3_execution_certificate.py").read_text()
    mods = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add((node.module or "").split(".")[0])
    assert mods <= {"__future__", "argparse", "base64", "datetime", "hashlib", "json", "re", "shlex",
                    "shutil", "subprocess", "sys", "pathlib"}
    assert "spec_from_file_location" not in src and "__import__" not in src


def test_the_packs_scan_finds_no_push_or_tag_call_in_the_script():
    E = _load("prereg_v3_execution_pack")
    hits = [h for h in E.scan_tree(REPO)["hits"] if h["file"].endswith("prereg_v3_execution_certificate.py")]
    assert hits == []
    assert E.scan_tree(REPO)["undeclared"] == []


def test_the_document_passes_the_registration_wording_gate():
    P = _load("prereg_v3_proof")
    assert P.wording_problems(REPO, [C.DOC]) == []
    doc = (REPO / C.DOC).read_text()
    assert f"**`{COMMITTED['verdict']}`**" in doc and COMMITTED["certificate_sha256"] in doc


def test_git_hashes_the_recorded_bytes_to_the_recorded_identifiers():
    x = C.git_crosscheck(REPO)
    assert x["state"] in ("agrees", "git_unavailable"), x
    if shutil.which("git"):
        assert x["state"] == "agrees" and x["n"] == 4
    lying = C.git_crosscheck(REPO, run=lambda *a, **k: (0, "0" * 40))
    assert lying["state"] in ("disagrees", "git_unavailable")


# ------------------------------------------------------------------ the copy in a scratch root
def test_a_copy_of_the_inputs_gives_the_committed_certificate(root):
    assert C.build(root) == COMMITTED
    assert C.problems(root, live=False) == []


def test_an_edited_certificate_is_not_valid(root, monkeypatch):
    c = copy.deepcopy(COMMITTED)
    c["verdict"], c["verdict_class"], c["blocking"] = "push", "push_permitted", []
    c["permitted_command"] = c["sections"][5]["command"]
    assert any("edited" in p for p in C.certificate_problems(c, root))
    c["certificate_sha256"] = C._sha256(C._canon({k: v for k, v in c.items() if k != "certificate_sha256"}))
    assert C.certificate_problems(c, root) == ["the certificate is not what the tree gives"]
    (root / C.CERT).write_text(json.dumps(c, indent=1) + "\n")
    monkeypatch.setattr(C, "ROOT", root)
    assert C.main(["gate"]) == 1
    assert C.main(["check"]) == 1


def test_a_changed_input_makes_the_certificate_stale(root):
    _edit(root, C.PREFLIGHT, lambda d: d.update(observed_at_utc="2026-12-02T07:17:49Z"))
    assert any("stale" in p for p in C.certificate_problems(COMMITTED, root))
    assert any("stale" in p for p in C.problems(root, live=False))


def _flip_tag_byte(d):
    o = d["objects"][WANT]
    b = bytearray(base64.b64decode(o["b64"]))
    b[-2] ^= 1
    o["b64"] = base64.b64encode(bytes(b)).decode()


def _pack_cmd(fn):
    def go(d):
        d["push"]["command"] = fn(d["push"]["command"])
    return go


def _rollback_line(fn):
    def go(d):
        r = next(r for r in d["rollback"] if r["from"] == "pushed_records_pending")
        r["undo"] = fn(r["undo"])
    return go


def _audit_on(d):
    next(t for t in d["tags"] if t["tag"] == C.TAG)["present_on_remote"] = True


def _obs_other(d):
    d["remote_refs"]["tags"][C.REF] = "f" * 40
    d["remote_tag_state"] = "another_object_under_the_name"


DAMAGE = [
    ("closure_tag_byte", C.CLOSURE, _flip_tag_byte, "tag_object.bytes_hash_to_recorded_identifier"),
    ("bundle_tag_byte", C.BUNDLE, _flip_tag_byte, "tag_object.object_bundle_holds_the_same_bytes"),
    ("record_tag", C.RECORD, lambda d: d.update(tag_object_sha="1" * 40),
     "tag_object.bytes_hash_to_recorded_identifier"),
    ("record_commit", C.RECORD, lambda d: d.update(commit_sha="2" * 40),
     "target_commit.tag_names_the_recorded_commit"),
    ("record_tree", C.RECORD, lambda d: d.update(tree_sha="3" * 40), "target_commit.tree_is_the_recorded_tree"),
    ("record_parent", C.RECORD, lambda d: d.update(parent_sha="4" * 40),
     "target_commit.one_parent_the_recorded_one"),
    ("record_tagger_time", C.RECORD, lambda d: d.update(tagger_date="2026-11-29T06:19:23Z"),
     "tag_object.tagger_time_is_the_recorded_one"),
    ("package_names_another", C.PACKAGE, lambda d: d["recorded"].update(tag_object="5" * 40),
     "tag_object.every_record_names_this_object"),
    ("record_registration_blob", C.RECORD, lambda d: d.update(registration_blob_sha="6" * 40),
     "frozen_text.registration_is_in_the_tagged_tree"),
    ("pack_force", C.PACK, _pack_cmd(lambda c: c.replace("--porcelain", "--porcelain --force")),
     "push_command.no_forbidden_word"),
    ("pack_plus_refspec", C.PACK, _pack_cmd(lambda c: c.replace(f" {C.REF}:", f" +{C.REF}:")),
     "push_command.command_is_the_one_shape"),
    ("pack_all_tags", C.PACK, _pack_cmd(lambda c: c + " refs/tags/*:refs/tags/*"),
     "push_command.one_refspec_the_registered_name_on_both_sides"),
    ("pack_other_remote", C.PACK, _pack_cmd(lambda c: c.replace("caiotheodoro/malha", "someone/else")),
     "push_command.command_is_the_one_shape"),
    ("pack_no_verify", C.PACK, _pack_cmd(lambda c: c.replace("push ", "push --no-verify ")),
     "push_command.no_forbidden_word"),
    ("pack_env_in_front", C.PACK, _pack_cmd(lambda c: "GIT_COMMITTER_DATE=2026-11-30 " + c),
     "push_command.command_is_the_one_shape"),
    ("pack_staged_is_the_clone", C.PACK, lambda d: d["push"].update(staged_repository="relative/dir"),
     "push_command.staged_directory_is_not_this_clone"),
    ("pack_lists_another_object", C.PACK, lambda d: d["push"].update(remote_then_lists=["x", "y"]),
     "push_command.remote_then_lists_the_recorded_object_and_commit"),
    ("pack_undeclared_site", C.PACK, lambda d: d["tree_scan"].update(undeclared=1),
     "push_command.pack_found_no_program_that_sends_or_makes_a_tag"),
    ("rollback_deletes_another_ref", C.PACK,
     _rollback_line(lambda u: [u[0].replace(f":{C.REF}", ":refs/tags/prereg-v2"), *u[1:]]),
     "rollback.exactly_one_line_writes_to_the_remote"),
    ("rollback_second_push", C.PACK, _rollback_line(lambda u: [*u, "git push origin :refs/heads/main"]),
     "rollback.exactly_one_line_writes_to_the_remote"),
    ("rollback_force", C.PACK, _rollback_line(lambda u: [*u, "git push --force origin main"]),
     "rollback.no_forbidden_word"),
    ("rollback_without_variable", C.PACK, _rollback_line(lambda u: [u[0].split(" ", 1)[1], *u[1:]]),
     "rollback.that_line_deletes_the_registered_name_only"),
    ("rollback_without_reading", C.PACK, _rollback_line(lambda u: u[:1]),
     "rollback.the_deletion_is_followed_by_a_reading_of_the_remote"),
    ("rollback_rewrites_history", C.PACK, lambda d: d["rollback"][-1].update(undo=["git reset --hard HEAD~1"]),
     "rollback.history_is_reverted_not_rewritten"),
    ("pack_state_ahead_of_the_records", C.PACK, lambda d: d["migration"].update(state="ready_to_push"),
     "migration_state.pack_state_agrees_with_this_reading"),
    ("pack_second_remote_writer", C.PACK, lambda d: d["migration"]["steps"][1].update(writes_to_remote=True),
     "migration_state.one_step_writes_to_the_remote_and_it_is_the_owners"),
    ("audit_has_the_tag_without_a_decision", C.AUDIT, _audit_on, "migration_state.records_are_consistent"),
    ("a_reading_saw_another_object", C.OBSERVATION, _obs_other, "migration_state.records_are_consistent"),
    ("a_reading_of_another_remote", C.OBSERVATION, lambda d: d.update(remote="github.com/someone/else"),
     "migration_state.all_readings_are_of_one_remote"),
    ("a_reading_that_misstates_its_tags", C.POSTFLIGHT,
     lambda d: d.update(remote_tag_state="pushed_recorded_object"),
     "migration_state.each_reading_states_what_its_tags_give"),
]


@pytest.mark.parametrize("rel,fn,want", [d[1:] for d in DAMAGE], ids=[d[0] for d in DAMAGE])
def test_damage_fails_a_section_and_the_verdict_is_no_push(root, rel, fn, want):
    _edit(root, rel, fn)
    c = C.build(root)
    assert want in _fails(c), sorted(_fails(c))
    assert c["verdict"] == "no_push" and c["verdict_class"] == "integrity_failed"
    assert c["permitted_command"] is None and not c["sections_ok"]
    assert any(want in p for p in C.problems(root, live=False))


@pytest.mark.parametrize("rel,want", [
    ("PRE-REGISTRATION-V3.md", "frozen_text.registration_in_this_tree_is_that_blob"),
    ("PRE-REGISTRATION-V3.md", "frozen_text.registration_sha256_is_the_recorded_one"),
    ("src/malha/cli.py", "frozen_text.frozen_files_of_the_tagged_tree_unchanged"),
    ("CONTRACTS.md", "frozen_text.frozen_files_of_the_tagged_tree_unchanged"),
    ("results/v22/prereg_v3_contrasts.json", "frozen_text.contrasts_file_is_the_tagged_blob"),
    ("results/v22/design/confirmatory_601_660.json", "frozen_text.recorded_designs_are_the_tagged_blobs"),
])
def test_one_byte_added_to_a_frozen_file_fails_the_frozen_text(root, rel, want):
    with (root / rel).open("ab") as f:
        f.write(b"\n")
    c = C.build(root)
    assert want in _fails(c)
    assert c["verdict_class"] == "integrity_failed"


def test_a_missing_frozen_file_and_a_missing_input(root):
    (root / "taxonomy.json").unlink()
    assert "frozen_text.frozen_files_of_the_tagged_tree_unchanged" in _fails(C.build(root))
    (root / C.CLOSURE).unlink()
    c = C.build(root)
    assert c["verdict"] == "no_push" and c["verdict_class"] == "certificate_inputs_missing"
    assert c["blocking"] == [f"missing:{C.CLOSURE}"]


def test_an_embedded_blob_that_is_not_its_name_fails(root):
    d = root / json.loads((root / C.CLOSURE).read_text())["blob_dir"]
    f = min(d.iterdir())
    f.write_bytes(f.read_bytes() + b"x")
    assert "tag_object.every_closure_object_hashes_to_its_identifier" in _fails(C.build(root))


# ------------------------------------------------------------------------ the push path
def _decide(root: Path, decision: str = "push_with_waiver", **over) -> None:
    pre = json.loads((root / C.PREFLIGHT).read_text())
    d = {"schema": C.DECISION_SCHEMA, "what": "TEST FIXTURE. Not an owner decision; written by a test into "
         "a temporary directory.", "decision": decision, "tag_object": WANT,
         "push_verdict": "owner_waiver_required", "findings_digest": pre["findings_digest"],
         "accepted_findings": [], "statement": "TEST FIXTURE.",     # D190: the template's keys, all of them
         "no_new_tag_object": True, "no_date_set_by_hand": True,
         "decided_by": "TEST FIXTURE (not a person)", "decided_on": "2026-12-02", **over}
    (root / C.DECISION).write_text(json.dumps(d, indent=1) + "\n")


def _go(d):
    for r in d["checks"]:
        r["ok"] = True
    d["go"] = True


def _ready(root: Path) -> None:
    _decide(root)
    _edit(root, C.PREFLIGHT, _go)
    _edit(root, C.PACK, lambda d: d["migration"].update(state="ready_to_push", next="tag_on_remote"))


def test_push_is_permitted_only_with_decision_preflight_and_an_empty_remote(root, monkeypatch):
    _ready(root)
    c = C.build(root)
    assert c["blocking"] == []
    assert (c["verdict"], c["verdict_class"]) == ("push", "push_permitted")
    pack = json.loads((root / C.PACK).read_text())
    assert c["permitted_command"] == pack["push"]["command"]
    assert c["permitted_command"].endswith(f" {C.REF}:{C.REF}") and "--force" not in c["permitted_command"]
    assert c["inputs"][C.DECISION] is not None
    for rel, body in C.generated(root).items():
        (root / rel).write_text(body)
    monkeypatch.setattr(C, "ROOT", root)
    assert C.main(["gate"]) == 0
    assert C.main(["verify", str(root / C.CERT)]) == 0
    assert C.main(["verify", str(REPO / C.CERT)]) == 1      # the committed one is not this tree's


def test_a_decision_without_a_go_is_not_a_push(root):
    _decide(root)
    _edit(root, C.PACK, lambda d: d["migration"].update(state="decided_preflight_pending", next="preflight_go"))
    c = C.build(root)
    assert (c["verdict"], c["verdict_class"]) == ("no_push", "awaiting_preflight")
    assert "authorisation.preflight_says_go" in c["blocking"] and c["sections_ok"]


def test_a_go_older_than_the_decision_is_not_a_push(root):
    _ready(root)
    _decide(root, decided_on="2026-12-03")
    c = C.build(root)
    assert c["verdict"] == "no_push"
    assert c["blocking"] == ["authorisation.preflight_is_not_older_than_the_decision"]


def test_a_go_with_a_failed_check_is_not_a_push(root):
    _ready(root)
    _edit(root, C.PREFLIGHT, lambda d: d["checks"][0].update(ok=False))
    assert "authorisation.preflight_says_go" in C.build(root)["blocking"]


def test_a_reading_with_the_tag_already_there_is_not_a_push(root):
    _ready(root)

    def there(d):
        d["remote_refs"]["tags"].update({C.REF: WANT, C.REF + "^{}": RECORD["commit_sha"]})
        d["remote_tag_state"] = "pushed_recorded_object"
    _edit(root, C.OBSERVATION, there)
    c = C.build(root)
    assert c["verdict"] == "no_push"
    assert c["blocking"] == ["authorisation.last_reading_of_the_remote_has_no_such_tag"]
    _edit(root, C.POSTFLIGHT, there)
    _edit(root, C.PACK, lambda d: d["migration"].update(state="pushed_records_pending"))
    c = C.build(root)
    assert (c["verdict"], c["verdict_class"]) == ("no_push", "already_on_remote")


def test_declined_and_invalid_decisions_are_no_push(root):
    _decide(root, "decline_push")
    _edit(root, C.PACK, lambda d: d["migration"].update(state="declined"))
    c = C.build(root)
    assert (c["verdict"], c["verdict_class"], c["sections_ok"]) == ("no_push", "declined_by_owner", True)
    for over in ({"tag_object": "7" * 40}, {"decided_by": "<owner>"}, {"decided_on": None},
                 {"decision": "push_gate_clean"}, {"no_date_set_by_hand": False}, {"schema": "x"}):
        _decide(root, **over)
        _edit(root, C.PACK, lambda d: d["migration"].update(state="decision_invalid"))
        c = C.build(root)
        assert (c["verdict"], c["verdict_class"]) == ("no_push", "awaiting_owner_decision"), over
        assert "authorisation.owner_decision_to_push_on_file" in c["blocking"]


def test_a_decision_the_pack_has_not_seen_is_an_inconsistency(root):
    _decide(root)                       # the pack in the copy still says not_started
    c = C.build(root)
    assert "migration_state.pack_state_agrees_with_this_reading" in _fails(c)
    assert c["verdict_class"] == "integrity_failed"


# ------------------------------------------------------- readings: a clone and the remote
def _fake(answers: dict):
    def run(cwd, *args, data=None):
        return answers.get(args[0], (1, ""))
    return run


def test_local_tag_states_without_any_tag_being_made():
    fmt = "for-each-ref"
    assert C.local_tag(REPO, RECORD, _fake({fmt: (0, "")}))[0] == "absent"
    assert C.local_tag(REPO, RECORD, _fake({}))[0] == "unreadable"
    good = f"{WANT} tag {RECORD['commit_sha']}"
    ok = _fake({fmt: (0, good), "rev-parse": (0, RECORD["registration_blob_sha"])})
    assert C.local_tag(REPO, RECORD, ok)[0] == "recorded_object"
    for line in (f"{'8' * 40} tag {RECORD['commit_sha']}", f"{RECORD['commit_sha']} commit ",
                 f"{WANT} tag {'9' * 40}"):
        state, why = C.local_tag(REPO, RECORD, _fake({fmt: (0, line), "rev-parse": (0, "x")}))
        assert state == "another_object" and "NOT the recorded object" in why
    edited = _fake({fmt: (0, good), "rev-parse": (0, "a" * 40)})
    assert C.local_tag(REPO, RECORD, edited)[0] == "another_object"


def test_this_clone_has_no_other_object_under_the_registered_name():
    if shutil.which("git") and (REPO / ".git").exists():
        assert C.local_tag(REPO, RECORD)[0] in ("absent", "recorded_object")


def test_observe_reads_tags_and_states_what_they_give():
    url = "https://proxy.example/proxy/github.com/caiotheodoro/malha.git"
    assert C.remote_slug(url) == "github.com/caiotheodoro/malha"
    assert C.remote_slug("git@github.com:caiotheodoro/malha.git") == "github.com/caiotheodoro/malha"
    assert C.remote_slug("/some/dir") is None
    listing = "8a531f4d346ef300845828744dcf0dfd003b493d\trefs/tags/prereg-v1"
    run = _fake({"remote": (0, url), "ls-remote": (0, listing), "rev-parse": (0, "h" * 40)})
    o = C.observe(REPO, run=run, now="2026-12-02T00:00:00Z")
    assert o["remote_tag_state"] == "not_pushed" and o["remote_refs"]["n_tags"] == 1
    assert o["remote"] == "github.com/caiotheodoro/malha" and "proxy" not in json.dumps(o)
    there = listing + f"\n{WANT}\t{C.REF}\n{RECORD['commit_sha']}\t{C.REF}^{{}}"
    run = _fake({"remote": (0, url), "ls-remote": (0, there), "rev-parse": (0, "h" * 40)})
    assert C.observe(REPO, run=run)["remote_tag_state"] == "pushed_recorded_object"
    other = listing + f"\n{'b' * 40}\t{C.REF}"
    run = _fake({"remote": (0, url), "ls-remote": (0, other), "rev-parse": (0, "h" * 40)})
    assert C.observe(REPO, run=run)["remote_tag_state"] == "another_object_under_the_name"
    assert C.observe(REPO, run=_fake({})) is None


def test_the_committed_observation_is_well_formed_and_an_edited_one_is_not(root):
    o, bad = C.observation_problems(REPO)
    assert bad == [] and o is not None and o["nothing_was_written_to_the_remote"] is True
    assert C.REF not in o["remote_refs"]["tags"] or o["remote_tag_state"] != "not_pushed"
    _edit(root, C.OBSERVATION, lambda d: d.update(remote_tag_state="pushed_recorded_object"))
    assert any("not what the listed tags give" in b for b in C.observation_problems(root)[1])
    _edit(root, C.OBSERVATION, lambda d: d.update(nothing_was_written_to_the_remote=False))
    assert len(C.observation_problems(root)[1]) == 2


# ------------------------------------------------------------------ D190: earlier tags
V2 = "refs/tags/prereg-v2"


def _mig(c: dict) -> dict:
    return next(x for x in c["sections"] if x["id"] == "migration_state")


def _tags(root: Path, rel: str, fn) -> None:
    _edit(root, rel, lambda d: fn(d["remote_refs"]["tags"]))


@pytest.mark.parametrize("rel", [C.PREFLIGHT, C.POSTFLIGHT, C.OBSERVATION])
@pytest.mark.parametrize("how,row", [
    ("moved", "earlier_tags_are_where_the_audit_saw_them"),
    ("gone", "earlier_tags_are_where_the_audit_saw_them"),
    ("made_again", "earlier_tags_are_where_the_audit_saw_them"),
    ("new_name", "no_registration_name_the_audit_has_not_seen")])
def test_a_reading_with_an_earlier_tag_elsewhere_is_never_a_push(root, rel, how, row):
    _ready(root)
    assert C.build(root)["verdict"] == "push"

    def change(tags):
        if how == "moved":
            tags[V2] = "0" * 39 + "1"
        elif how == "gone":
            del tags[V2]
        elif how == "made_again":       # a tag object under the name, peeled to the audited commit
            tags[V2 + "^{}"], tags[V2] = tags[V2], "0" * 39 + "2"
        else:
            tags["refs/tags/prereg-v4"] = "0" * 39 + "3"
    _tags(root, rel, change)
    c = C.build(root)
    assert (c["verdict"], c["verdict_class"], c["permitted_command"]) == ("no_push", "integrity_failed", None)
    assert f"migration_state.{row}" in c["blocking"]


@pytest.mark.parametrize("rel", [C.PREFLIGHT, C.POSTFLIGHT, C.OBSERVATION])
@pytest.mark.parametrize("how", ["no_listing", "no_file"])
def test_a_reading_that_lists_no_tags_is_not_a_push(root, rel, how):
    _ready(root)
    if how == "no_file":
        (root / rel).unlink()
    else:
        _edit(root, rel, lambda d: d["remote_refs"].pop("tags"))
    c = C.build(root)
    assert c["verdict"] == "no_push" and c["permitted_command"] is None
    assert "authorisation.every_reading_is_there_and_lists_the_tags_it_read" in c["blocking"]


def test_a_decision_file_with_a_key_twice_or_a_key_of_its_own_is_not_a_decision(root):
    _ready(root)
    text = (root / C.DECISION).read_text()
    (root / C.DECISION).write_text(text.replace("{\n", '{\n "decision": "decline_push",\n', 1))
    assert json.loads((root / C.DECISION).read_text())["decision"] == "push_with_waiver"   # what json keeps
    c = C.build(root)
    assert c["verdict"] == "no_push"
    assert any("twice" in b for b in _mig(c)["owner_decision"]["problems"])
    (root / C.DECISION).write_text(text)
    assert C.build(root)["verdict"] == "push"
    _edit(root, C.DECISION, lambda d: d.update(force=True))
    c = C.build(root)
    assert c["verdict"] == "no_push" and any("force" in b for b in _mig(c)["owner_decision"]["problems"])


def test_the_committed_readings_have_every_audited_tag_where_the_audit_saw_it():
    assert C.earlier_tags(C.Tree(REPO)) == ([], [])
    rows = {r["id"]: r for r in _mig(COMMITTED)["checks"]}
    assert rows["earlier_tags_are_where_the_audit_saw_them"]["ok"]
    assert rows["no_registration_name_the_audit_has_not_seen"]["ok"]
