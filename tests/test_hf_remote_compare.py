"""D129: the comparison of the public remotes with the committed observation. The two
remotes are canned here; nothing in this file opens a socket."""
from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hf_remote_compare as rc

hf = rc.hf
SHA = "a" * 40
OK = {"tree_files": 2, "info_files": 2, "same_files": True, "head_at_info": SHA,
      "head_at_refs": SHA, "head_unchanged": True}


def hub(**over):
    base = {"observed": True, "exists": True, "repo_id": hf.REPO_ID, "repo_type": "dataset",
            "sha": SHA, "last_modified": "t", "private": False, "tags": [], "tag_targets": {},
            "release_entries": {"README.md": {"git_blob": "1"}}, "n_files": 2, "top_level": {},
            "paths": ["README.md", "worlds/w1/ecd.txt"], "listing_check": OK,
            "observed_at": "then"}
    return {**base, **over}


def github(**over):
    base = {"observed": True, "url": "u", "source_commit": "c" * 40, "n_branches": 3,
            "tags": ["prereg-v1"], "source_commit_reachable_from": ["refs/heads/x"],
            "refs_not_in_this_clone": []}
    return {**base, **over}


def test_the_same_answers_are_unchanged_and_each_difference_is_named():
    same = rc.compare_hub(hub(), hub())
    assert same["moved"] == [] and same["listing_confirmed"]
    assert rc.verdict(same, rc.compare_github(github(), github())) == "unchanged"
    for change, word in (
            ({"sha": "b" * 40, "listing_check": {**OK, "head_at_info": "b" * 40,
                                                 "head_at_refs": "b" * 40}}, "head"),
            ({"tags": ["v2.1"], "tag_targets": {"v2.1": SHA}}, "tags"),
            ({"paths": ["README.md", "worlds/w1/ecd.txt", "v2.2/x"]}, "paths"),
            # a card of the same name with other content
            ({"release_entries": {"README.md": {"git_blob": "2"}}}, "release entries"),
            ({"private": True}, "visibility")):
        got = rc.compare_hub(hub(), hub(**change))
        assert got["moved"] == [word], change
        assert rc.verdict(got, rc.compare_github(github(), github())) == "moved"
    got = rc.compare_hub(hub(), hub(paths=["README.md", "v2.2/x"]))
    assert (got["paths_added"], got["paths_removed"]) == (["v2.2/x"], ["worlds/w1/ecd.txt"])
    assert got["paths_under_the_release_directory_now"] == 1
    assert rc.compare_hub(hub(), hub(tags=[hf.NEW_TAG], tag_targets={hf.NEW_TAG: SHA}))[
        "release_tag_on_remote_now"]


def test_a_reading_that_is_not_confirmed_or_did_not_happen_is_not_a_comparison():
    gh = rc.compare_github(github(), github())
    for lc in ({**OK, "same_files": False}, {**OK, "head_unchanged": False}, None):
        got = rc.compare_hub(hub(), hub(listing_check=lc))
        assert got["moved"] == [] and not got["listing_confirmed"]
        assert rc.verdict(got, gh) == "not_read"          # never "unchanged"
    assert rc.verdict({"read": False, "moved": []}, gh) == "not_read"
    off = rc.compare_github(github(), {"observed": False})
    assert rc.verdict(rc.compare_hub(hub(), hub()), off) == "not_read"
    gone = rc.compare_hub(hub(), {"observed": True, "exists": False, "http_status": 404})
    assert rc.verdict(gone, gh) == "moved" and "not there" in gone["moved"][0]


def test_the_source_repository_side():
    assert rc.compare_github(github(), github(source_commit_reachable_from=[]))["moved"] == [
        "reachability of the source commit"]
    # reachable from another ref is still reachable; a new branch is not a move
    assert rc.compare_github(github(), github(source_commit_reachable_from=["refs/heads/y"],
                                              n_branches=9))["moved"] == []
    assert rc.compare_github(github(), github(tags=["prereg-v1", "prereg-v3"]))["moved"] == ["tags"]
    assert rc.compare_github(None, github())["moved"]     # a plan that read no source remote


@pytest.fixture
def index(tmp_path):
    d = tmp_path / "index"
    d.mkdir()
    (d / "REMOTE_STATE.json").write_text(json.dumps(hub()))
    (d / "UPLOAD_PLAN.json").write_text(json.dumps({
        "source_commit": "c" * 40, "remote_state": "not_started", "blockers": [],
        "target": {"repo_id": hf.REPO_ID, "repo_type": "dataset"}, "github": github()}))
    return d


def test_main_reads_with_the_builders_functions_writes_nothing_and_exits_by_verdict(
        index, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(hf, "github_state", lambda commit, **k: github(source_commit=commit))
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": False, "sources": []})
    before = {p.name: p.read_bytes() for p in index.iterdir()}
    for answer, code, word in ((hub(), 0, "UNCHANGED"),
                               (hub(sha="b" * 40), 1, "MOVED: hub head"),
                               (hub(listing_check={**OK, "same_files": False}), 2, "NOT READ")):
        monkeypatch.setattr(hf, "remote_state", lambda rid, a=answer: a)
        assert rc.main(["--index", str(index)]) == code
        out = capsys.readouterr().out
        assert word in out and "nothing was uploaded" in out and "credential on this machine: absent" in out
    assert {p.name: p.read_bytes() for p in index.iterdir()} == before
    assert list(tmp_path.iterdir()) == [index]

    def down(rid):
        raise urllib.error.URLError("no route")
    monkeypatch.setattr(hf, "remote_state", down)
    out = tmp_path / "seen.json"
    assert rc.main(["--index", str(index), "--json", str(out)]) == 2
    seen = json.loads(out.read_text())
    assert seen["verdict"] == "not_read" and seen["uploaded"] is False
    assert seen["hub"] == {"read": False, "why": "URLError", "moved": []}
    assert "NOT READ" in capsys.readouterr().out


def test_the_script_cannot_write_to_a_remote_and_the_makefile_runs_it():
    src = (ROOT / "scripts/hf_remote_compare.py").read_text()
    for word in ("cmd_upload", "cmd_publish", "HF_CLI", "subprocess", "HF_TOKEN", "execute"):
        assert word not in src, word
    mk = (ROOT / "Makefile").read_text()
    assert "\nhf-remote-compare:" in mk and "scripts/hf_remote_compare.py" in mk
    line = next(ln for ln in mk.splitlines() if ln.startswith(".PHONY") or "hf-remote-compare" in ln)
    assert line
