"""The v2.2 Hugging Face folder is a pure function of a commit, keeps v2.1 out,
and its upload step is a dry run unless credentials are already present."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_hf_artifacts as hf
from test_release_packaging import g, make_repo, tree_bytes

SUMMARY = ("# v2.2 results summary (generated)\n\nconvention line\n\n"
           "| H | verdict |\n|---|---|\n| H1 | not resolved |\n\n"
           "## Means\n\nskipped\n\n## Guards\n\n- oracle gate FAIL\n\n## Later\n\nskipped\n")
EXTRA = {
    "LICENSE": "Apache\n",
    "taxonomy.json": "{}\n",
    "docs/DECISIONS.md": "# log\n",
    "results/v22/SUMMARY.md": SUMMARY,
    "results/v22/episodes_v22.jsonl": '{"arm": "a", "seed": 1}\n{"arm": "b", "seed": 2}\n',
    "results/v22/episodes_frontier.jsonl": '{"arm": "f"}\n',
    "results/v22/floor_shards/s.jsonl": '{"x": 1}\n',
    "results/v22/vlm_ocr_shards/t.json": "{}\n",
}


@pytest.fixture
def built(tmp_path):
    repo = make_repo(tmp_path, EXTRA)
    out = tmp_path / "hf"
    m = hf.build("HEAD", out, repo=repo)
    return repo, out, m


def test_same_commit_gives_identical_folder_and_ignores_the_working_tree(built, tmp_path):
    repo, out, _ = built
    (repo / "results/v22/SUMMARY.md").write_text("edited, not committed\n")
    (repo / "results/v22/untracked.json").write_text("{}\n")
    hf.build("HEAD", tmp_path / "again", repo=repo)
    assert tree_bytes(out) == tree_bytes(tmp_path / "again")
    assert hf.verify(out) == []
    r = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=out, check=False,
                       capture_output=True)
    assert r.returncode == 0, r.stdout


def test_layout_everything_of_v22_is_under_its_directory_and_v21_is_absent(built):
    _, out, m = built
    top = sorted(p.name for p in out.iterdir())
    assert top == sorted([*hf.ROOT_FILES, "v2.2"])
    loose = {f["source_path"] for f in m["loose"]["files"]}
    assert loose == {"LICENSE", "taxonomy.json", "docs/DECISIONS.md", "results/v22/SUMMARY.md",
                     "results/v22/episodes_v22.jsonl", "results/v22/episodes_frontier.jsonl",
                     "results/v22/episodes.jsonl", "results/v22/bin.dat"}
    assert not any(p.startswith("results/v2/") for p in loose)  # v2.1 rows only inside a bundle
    assert (out / "v2.2/results/v22/bin.dat").read_bytes() == b"\0\1\2\xff"
    assert m["loose"]["symlinks_not_copied"] == ["results/v22/link.jsonl"]
    assert not (out / "v2.2/results/v22/link.jsonl").exists()
    skipped = {s["prefix"]: (s["n_files"], s["bundle"]) for s in m["loose"]["not_copied"]}
    assert skipped["results/v22/floor_shards/"] == (1, "results-v22")
    assert skipped["results/v22/vlm_ocr_shards/"] == (1, "results-v22")
    assert [(c["name"], c["rows"]) for c in m["configs"]] == [("episodes_v22", 2),
                                                             ("episodes_frontier", 1)]
    v = json.loads((out / "VERSIONS.json").read_text())
    assert v["current"] == "v2.2"
    assert [(x["version"], x["state"]) for x in v["versions"]] == [("v2.2", "current"),
                                                                   ("v2.1", "stale")]
    card = (out / "README.md").read_text()
    assert "| v2.1 | **stale** |" in card and "No v2.2 result is confirmatory" in card
    assert "- oracle gate FAIL" in card and "skipped" not in card  # excerpt copied, not retyped
    assert "path: v2.2/results/v22/episodes_v22.jsonl" in card.split("---")[1]


def test_verify_detects_tampering(built):
    _, out, _ = built
    row = out / "v2.2/results/v22/episodes_v22.jsonl"
    keep = row.read_bytes()
    row.write_bytes(keep.replace(b'"seed": 2', b'"seed": 3'))
    bad = hf.verify(out)
    assert any("sha256 differs from SHA256SUMS" in p for p in bad)
    assert any("differs from the copy in the bundles" in p for p in bad)
    row.write_bytes(keep)

    (out / "v2.1").mkdir()
    (out / "v2.1/old.json").write_text("{}\n")
    assert any("paths outside v2.2/" in p for p in hf.verify(out))
    (out / "v2.1/old.json").unlink()
    (out / "v2.1").rmdir()

    card = out / "README.md"
    card.write_text(card.read_text().replace("**stale**", "current"))
    assert "README.md is not what MANIFEST.json renders to" in hf.verify(out)


@pytest.mark.parametrize("path,content,match", [
    ("results/v22/notes.md", "token hf_" + "a" * 34 + "\n", "gate failed|privacy check failed"),
    ("training/adapters.safetensors", "x\n", "privacy check failed"),
])
def test_unreleasable_content_stops_the_build(tmp_path, path, content, match):
    repo = make_repo(tmp_path, {**EXTRA, path: content})
    with pytest.raises(SystemExit, match=match):
        hf.build("HEAD", tmp_path / "hf", repo=repo)
    assert not (tmp_path / "hf").exists()


def remote(paths, tags=()):
    return {"observed": True, "exists": True, "repo_id": hf.REPO_ID, "repo_type": "dataset",
            "sha": "f" * 40, "last_modified": "t", "private": False, "tags": list(tags),
            "n_files": len(paths), "top_level": {}, "paths": sorted(paths),
            "observed_at": "2026-01-01T00:00:00Z"}


def test_plan_tags_v21_before_writing_and_deletes_nothing(built):
    _, out, _ = built
    p = hf.plan(out, remote(["README.md", "worlds/w1/ecd.txt", "v2/analysis.json"]),
                {"present": False, "sources": []})
    assert p["uploaded"] is False and p["blockers"] == []
    assert p["effect"]["overwritten"] == ["README.md"] and p["effect"]["deleted"] == 0
    assert p["effect"]["remote_paths_left_untouched"] == 2
    cmds = [s["command"] for s in p["steps"]]
    tag_old = next(i for i, c in enumerate(cmds) if f"tag create {hf.REPO_ID} v2.1 " in c)
    up = next(i for i, c in enumerate(cmds) if " upload " in c)
    assert tag_old < up and f"--revision {'f' * 40}" in cmds[tag_old]
    assert not any("--delete" in c or "delete-files" in c for c in cmds)
    assert "Nothing was uploaded" in hf.render_plan(p)

    again = hf.plan(out, remote(["README.md"], tags=["v2.1"]), {"present": False, "sources": []})
    assert not any(" v2.1 " in s["command"] for s in again["steps"])  # tag exists: not recreated


def test_plan_blocks_on_remote_v22_paths_and_foreign_overwrites(built):
    _, out, _ = built
    p = hf.plan(out, remote(["v2.2/LICENSE", "v2.2/old.json"], tags=["v2.2-exploratory"]),
                {"present": True, "sources": ["HF_TOKEN"]})
    assert len(p["blockers"]) == 3 and p["remote_state"] == "blocked"


def test_execute_refuses_without_credentials_and_dry_run_runs_no_command(built, tmp_path,
                                                                         monkeypatch):
    _, out, _ = built
    called = []
    monkeypatch.setattr(hf.subprocess, "run", lambda *a, **k: called.append(a))
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": False, "sources": []})
    args = SimpleNamespace(dir=str(out), index=None, offline=True, execute=True, check_cli=False)
    with pytest.raises(SystemExit, match="none found, nothing uploaded"):
        hf.cmd_upload(args)
    args.execute = False
    assert hf.cmd_upload(args) == 0
    assert called == []
    plan = json.loads((out.parent / "UPLOAD_PLAN.json").read_text())
    assert plan["uploaded"] is False and plan["remote_observed"] is False


def test_credentials_are_detected_without_being_read(tmp_path):
    assert hf.credentials_present({"HF_HOME": str(tmp_path)}) == {"present": False, "sources": []}
    (tmp_path / "token").write_text("x")
    got = hf.credentials_present({"HF_HOME": str(tmp_path), "HF_TOKEN": "y"})
    assert got == {"present": True, "sources": ["HF_TOKEN", "token file"]}


def index_dirs():
    return sorted(p for p in (ROOT / "release").iterdir() if (p / "MANIFEST.json").is_file())


def test_committed_index_is_internally_consistent():
    """No number in the committed card or plan is typed in."""
    dirs = index_dirs()
    assert dirs, "no committed Hugging Face index"
    for d in dirs:
        m = json.loads((d / "MANIFEST.json").read_text())
        assert (d / "README.md").read_text() == hf.render_readme(m)
        assert (d / "VERSIONS.json").read_bytes() == hf.dumps(hf.render_versions(m))
        sums = dict(reversed(ln.split("  ", 1))
                    for ln in (d / "SHA256SUMS").read_text().splitlines())
        for name in ("README.md", "VERSIONS.json", "MANIFEST.json"):
            assert sums[name] == hf.sha256((d / name).read_bytes())
        listed = {f["path"]: f["sha256"] for f in m["loose"]["files"] + m["release"]["files"]}
        assert {k: v for k, v in sums.items() if k not in hf.ROOT_FILES} == listed
        assert m["evidence_status"] == "exploratory" and m["stale"]["in_this_folder"] is False
        plan = json.loads((d / "UPLOAD_PLAN.json").read_text())
        assert plan["uploaded"] is False
        assert plan["source_commit"] == m["source"]["commit"]
        assert plan["remote_observed"] and plan["github"]["observed"]      # read, not assumed
        assert plan["cli_check"]["checked"]
        listing = json.loads((d / "REMOTE_STATE.json").read_text())
        assert listing["sha"] == plan["remote"]["sha"] and listing["n_files"] == len(listing["paths"])
        receipt = d / hf.RECEIPT
        if receipt.is_file():   # only a run that reached the hub writes one
            r = json.loads(receipt.read_text())
            assert r["uploaded"] is True and r["state_after"] == "complete"
            assert r["manifest_sha256"] == sums["MANIFEST.json"]
        else:
            assert plan["remote_state"] in ("not_started", "blocked")
        assert plan["manifest_sha256"] == sums["MANIFEST.json"]
        assert plan["sha256sums_sha256"] == hf.sha256((d / "SHA256SUMS").read_bytes())
        assert (d / "UPLOAD_PLAN.md").read_text() == hf.render_plan(plan)


def test_committed_index_rebuilds_from_its_commit(tmp_path):
    """Rebuild the folder from the commit the index names. Loose files, tar
    streams and counts must match; the gzip bytes only when zlib is the same."""
    for d in index_dirs():
        want = json.loads((d / "MANIFEST.json").read_text())
        commit = want["source"]["commit"]
        have = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT,
                              check=False, capture_output=True).returncode == 0
        if not have:
            pytest.skip(f"commit {commit[:12]} is not in this clone (shallow?)")
        out = tmp_path / d.name
        got = hf.build(commit, out)
        assert hf.verify(out) == []
        for key in ("source", "target", "configs", "summary", "loose", "gates", "stale"):
            assert got[key] == want[key]
        assert [(b["name"], b["n_files"], b["tar_sha256"]) for b in got["release"]["bundles"]] == \
               [(b["name"], b["n_files"], b["tar_sha256"]) for b in want["release"]["bundles"]]
        assert got["release"]["files_listing_sha256"] == want["release"]["files_listing_sha256"]
        if [b["sha256"] for b in got["release"]["bundles"]] == \
                [b["sha256"] for b in want["release"]["bundles"]]:
            for name in ("README.md", "VERSIONS.json"):
                assert (out / name).read_bytes() == (d / name).read_bytes()
            # BUILDINFO.json (D074) records the building clone's checked-out revision, so
            # its size and hash are the one manifest entry that is not a function of the commit
            build_only = "v2.2/release/BUILDINFO.json"
            g = json.loads((out / "MANIFEST.json").read_text())
            assert [f["path"] for f in g["release"]["files"]] == \
                   [f["path"] for f in want["release"]["files"]]
            assert build_only in [f["path"] for f in g["release"]["files"]]
            for m in (g, want):
                m["release"]["files"] = [f for f in m["release"]["files"] if f["path"] != build_only]
            assert g == want
            got_sums = (out / "SHA256SUMS").read_text().splitlines()
            want_sums = (d / "SHA256SUMS").read_text().splitlines()
            differ = {ln.split("  ", 1)[1] for ln in set(got_sums) ^ set(want_sums)}
            assert differ <= {build_only, "MANIFEST.json"}       # the manifest carries that hash


# ----------------------------------------------------------------- D078: executing the plan
FAKE_HF = r"""#!/usr/bin/env python3
# A stand-in for the `hf` CLI that keeps a "hub" in a directory: enough of auth whoami,
# repos tag create, upload and download to run the plan's commands unchanged.
import json, os, shutil, sys
from pathlib import Path
hub = Path(os.environ["FAKE_HUB"]); a = sys.argv[1:]
log = hub / "calls.jsonl"
log.open("a").write(json.dumps(a) + "\n")
if os.environ.get("FAKE_FAIL") and a[:1] == [os.environ["FAKE_FAIL"]]:
    sys.exit("fake hub: connection lost")
state = json.loads((hub / "state.json").read_text())
def opt(name, default=None):
    return a[a.index(name) + 1] if name in a else default
if a[:2] == ["auth", "whoami"]:
    print("user=fake")
elif a[:3] == ["repos", "tag", "create"]:
    if a[4] in state["tags"]:
        sys.exit("fake hub: tag exists")
    state["tags"][a[4]] = opt("--revision", state["sha"])
elif a[0] == "upload":
    assert a[2:4] == [".", "."] and "--delete" not in a
    for p in Path(".").rglob("*"):
        if p.is_file():
            (hub / "files" / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, hub / "files" / p)
    state["sha"] = "%040x" % (int(state["sha"], 16) + 1)
elif a[0] == "download":
    assert opt("--revision") in state["tags"]
    shutil.copytree(hub / "files", opt("--local-dir"))
else:
    sys.exit(2)
(hub / "state.json").write_text(json.dumps(state))
"""


def fake_hub(tmp_path, monkeypatch, v21=("README.md", "worlds/w1/ecd.txt")):
    """A directory that plays the hub, a CLI that writes to it, and a remote_state that reads it."""
    hub = tmp_path / "hub"
    for p in v21:
        (hub / "files" / p).parent.mkdir(parents=True, exist_ok=True)
        (hub / "files" / p).write_text(f"v2.1 {p}\n")
    (hub / "state.json").write_text(json.dumps({"sha": "0" * 39 + "1", "tags": {}}))
    cli = tmp_path / "bin" / "hf"
    cli.parent.mkdir()
    cli.write_text(FAKE_HF)
    cli.chmod(0o755)

    def state(repo_id, repo_type="dataset"):
        st = json.loads((hub / "state.json").read_text())
        files = {p.relative_to(hub / "files").as_posix(): p.read_bytes()
                 for p in (hub / "files").rglob("*") if p.is_file()}
        ours = {k: ({"sha256": hf.sha256(b)} if k.endswith((".gz", ".jsonl")) else
                    {"git_blob": hf.git_blob(b)})        # the hub keeps large files in LFS
                for k, b in files.items() if k in hf.ROOT_FILES or k.startswith("v2.2/")}
        return {"observed": True, "exists": True, "repo_id": repo_id, "repo_type": repo_type,
                "sha": st["sha"], "last_modified": "t", "private": False,
                "tags": sorted(st["tags"]), "tag_targets": st["tags"], "release_entries": ours,
                "n_files": len(files), "top_level": {}, "paths": sorted(files)}

    monkeypatch.setenv("FAKE_HUB", str(hub))
    monkeypatch.setattr(hf, "HF_CLI", str(cli))
    monkeypatch.setattr(hf, "remote_state", state)
    monkeypatch.setattr(hf, "github_state", lambda commit, **k: {
        "observed": True, "url": "u", "source_commit": commit, "n_branches": 1, "tags": [],
        "source_commit_reachable_from": ["refs/heads/main"], "refs_not_in_this_clone": []})
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": True, "sources": ["HF_TOKEN"]})
    return hub


def calls(hub):
    return [json.loads(ln)[:3] for ln in (hub / "calls.jsonl").read_text().splitlines()]


def test_execute_runs_the_plan_end_to_end_against_a_stand_in_hub(built, tmp_path, monkeypatch):
    _, out, _ = built
    hub = fake_hub(tmp_path, monkeypatch)
    v21_card = (hub / "files/README.md").read_bytes()
    args = SimpleNamespace(dir=str(out), index=None, offline=False, execute=True, check_cli=False)
    assert hf.cmd_upload(args) == 0
    st = json.loads((hub / "state.json").read_text())
    assert st["tags"] == {"v2.1": "0" * 39 + "1", "v2.2-exploratory": "0" * 39 + "2"}
    assert [c[0] for c in calls(hub)] == ["auth", "repos", "upload", "repos", "download"]
    # v2.1 is still there, the card is the new one, and the hub holds the folder byte for byte
    assert (hub / "files/worlds/w1/ecd.txt").read_text() == "v2.1 worlds/w1/ecd.txt\n"
    assert (hub / "files/README.md").read_bytes() == (out / "README.md").read_bytes() != v21_card
    for p in out.rglob("*"):
        if p.is_file():
            assert (hub / "files" / p.relative_to(out)).read_bytes() == p.read_bytes()
    r = json.loads((out.parent / hf.RECEIPT).read_text())
    assert r["uploaded"] is True and r["round_trip_checked"] is True
    assert (r["state_before"], r["state_after"]) == ("not_started", "complete")
    assert r["remote_after"]["sha"] == "0" * 39 + "2" and len(r["commands_run"]) == 5
    assert hf.sha256((out / "MANIFEST.json").read_bytes()) == r["manifest_sha256"]

    # a second run finds the release complete: it writes nothing and only re-checks the round trip
    (hub / "calls.jsonl").unlink()
    assert hf.cmd_upload(args) == 0
    assert [c[0] for c in calls(hub)] == ["auth", "download"]
    assert json.loads((hub / "state.json").read_text()) == st


def test_execute_resumes_after_an_upload_that_was_not_tagged(built, tmp_path, monkeypatch):
    _, out, _ = built
    hub = fake_hub(tmp_path, monkeypatch)
    args = SimpleNamespace(dir=str(out), index=None, offline=False, execute=True, check_cli=False)
    monkeypatch.setenv("FAKE_FAIL", "download")      # upload and tag pass, the round trip does not
    with pytest.raises(subprocess.CalledProcessError):
        hf.cmd_upload(args)
    assert not (out.parent / hf.RECEIPT).exists()    # no receipt without a verified round trip
    monkeypatch.delenv("FAKE_FAIL")
    st = json.loads((hub / "state.json").read_text())
    del st["tags"]["v2.2-exploratory"]               # as if the tag step had been the one to fail
    (hub / "state.json").write_text(json.dumps(st))
    args.execute = False
    assert hf.cmd_upload(args) == 0
    p = json.loads((out.parent / "UPLOAD_PLAN.json").read_text())
    assert p["remote_state"] == "uploaded_untagged" and p["blockers"] == []
    assert p["effect"]["already_identical"] == p["local"]["n_files"]
    assert not any(" upload " in s["command"] or " v2.1 " in s["command"] for s in p["steps"])
    args.execute = True
    (hub / "calls.jsonl").unlink()
    assert hf.cmd_upload(args) == 0
    assert [c[0] for c in calls(hub)] == ["auth", "repos", "download"]
    assert json.loads((out.parent / hf.RECEIPT).read_text())["state_before"] == "uploaded_untagged"


def test_a_different_folder_on_the_remote_blocks_and_the_round_trip_catches_a_changed_file(
        built, tmp_path, monkeypatch):
    _, out, _ = built
    hub = fake_hub(tmp_path, monkeypatch)
    args = SimpleNamespace(dir=str(out), index=None, offline=False, execute=True, check_cli=False)
    assert hf.cmd_upload(args) == 0
    row = hub / "files/v2.2/results/v22/episodes_v22.jsonl"
    row.write_bytes(row.read_bytes().replace(b'"seed": 2', b'"seed": 3'))   # the hub's copy changes
    with pytest.raises(SystemExit, match="not this folder"):
        hf.cmd_upload(args)
    p = hf.plan(out, hf.remote_state(hf.REPO_ID), {"present": True, "sources": ["HF_TOKEN"]})
    assert p["remote_state"] == "blocked" and len(p["blockers"]) == 3
    # the last step alone, as the plan writes it, fails on the changed copy
    last = hf.plan(out, None, {"present": True, "sources": []})["steps"][-1]["command"]
    assert subprocess.run(last, shell=True, cwd=out, check=False, capture_output=True).returncode != 0


def test_plan_blocks_when_the_source_commit_is_not_on_github_or_the_cli_rejects(built):
    _, out, _ = built
    gh = {"observed": True, "url": "u", "source_commit": "c", "n_branches": 2, "tags": [],
          "source_commit_reachable_from": [], "refs_not_in_this_clone": ["refs/heads/x"]}
    cli = {"checked": True, "cli": "hf", "endpoint": "e", "cli_version": "v", "all_accepted": False,
           "commands": [{"command": "hf nope", "exit": 2, "arguments_accepted": False}], "note": ""}
    p = hf.plan(out, remote(["README.md"]), {"present": False, "sources": []}, gh, cli)
    assert len(p["blockers"]) == 2 and "push it first" in p["blockers"][0]
    text = hf.render_plan(p)
    assert "**not reachable**" in text and "rejected at least one command" in text


def test_github_state_reads_reachability_from_the_clone(built, tmp_path):
    repo, _, m = built
    bare = tmp_path / "remote.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True)
    seen = hf.github_state(m["source"]["commit"], repo=repo, url=str(bare))
    assert seen["observed"] and seen["source_commit_reachable_from"]
    (repo / "later.txt").write_text("x\n")
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "later")
    later = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True,
                           capture_output=True, text=True).stdout.strip()
    assert hf.github_state(later, repo=repo, url=str(bare))["source_commit_reachable_from"] == []
    assert hf.github_state(later, repo=repo, url=str(tmp_path / "absent"))["observed"] is False


def test_check_cli_tells_a_usage_error_from_a_parsed_command(tmp_path):
    cli = tmp_path / "hf-stub"
    cli.write_text("#!/bin/sh\n[ \"$1\" = bad ] && { echo 'Usage: hf' >&2; exit 2; }\n"
                   "[ -n \"$HF_TOKEN\" ] && exit 9\n[ \"$1\" = version ] && { echo v1; exit 0; }\nexit 1\n")
    cli.chmod(0o755)
    got = hf.check_cli([{"command": f"{cli} upload x . ."},
                        {"command": f"rm -rf y && {cli} bad && cmp a b"}], cli=str(cli))
    assert [c["arguments_accepted"] for c in got["commands"]] == [True, False]
    assert got["all_accepted"] is False and got["cli_version"] == "v1"
    assert got["commands"][1]["command"] == f"{cli} bad"     # only the CLI call is run


def test_freshness_counts_only_commits_outside_release(built, tmp_path):
    repo, out, m = built
    index = repo / "release/hf-v2.2"
    index.mkdir(parents=True)
    for name in hf.INDEX_FILES:
        (index / name).write_bytes((out / name).read_bytes())

    def commit(msg):
        g(repo, "add", "-A")
        g(repo, "commit", "-qm", msg)

    commit("index")
    f = hf.freshness(index, repo=repo)
    assert f["fresh"] and f["source_commit"] == m["source"]["commit"] != f["head"]
    (repo / "docs/DECISIONS.md").write_text("# log\n\nlater\n")
    commit("docs")
    f = hf.freshness(index, repo=repo)
    assert not f["fresh"] and f["paths_changed_outside_release"] == ["docs/DECISIONS.md"]


def test_build_as_of_gives_the_same_folder_whatever_head_is(built, tmp_path):
    """The one-command path builds with the commit's own scripts in a detached worktree, so
    the result does not depend on where the publishing clone's HEAD is."""
    repo, _, _ = built
    scripts = repo / "scripts"
    scripts.mkdir(exist_ok=True)
    for n in ("build_hf_artifacts.py", "build_release.py", "release_gate.py", "scrub_provider_ids.py"):
        (scripts / n).write_bytes((ROOT / "scripts" / n).read_bytes())
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "scripts")
    src = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True,
                         text=True).stdout.strip()
    hf.build_as_of(src, tmp_path / "at-src", repo=repo)
    (repo / "docs/DECISIONS.md").write_text("# log\n\nmoved on\n")
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "later")
    hf.build_as_of(src, tmp_path / "at-later", repo=repo)
    assert tree_bytes(tmp_path / "at-src") == tree_bytes(tmp_path / "at-later")
    assert hf.verify(tmp_path / "at-later") == []
    assert not (tmp_path / "at-later.src").exists()          # the worktree is removed
    assert hf.content_differences(tmp_path / "at-later", tmp_path / "at-src") == []
