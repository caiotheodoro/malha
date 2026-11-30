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
from test_release_packaging import make_repo, tree_bytes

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
    assert len(p["blockers"]) == 3


def test_execute_refuses_without_credentials_and_dry_run_runs_no_command(built, tmp_path,
                                                                         monkeypatch):
    _, out, _ = built
    called = []
    monkeypatch.setattr(hf.subprocess, "run", lambda *a, **k: called.append(a))
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": False, "sources": []})
    args = SimpleNamespace(dir=str(out), index=None, offline=True, execute=True)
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
