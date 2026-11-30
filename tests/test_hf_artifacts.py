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
from test_release_packaging import g as git_in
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
    """Rebuild the folder from the commit the index names (D078). The
    commit-invariant view must match on any machine, with no entry excepted; the
    four index files must match byte for byte whenever gzip gives the same
    archives, whatever the Python, the zlib version string, the checked-out
    revision or the tags of this clone are."""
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
        assert hf.commit_invariant(got) == hf.commit_invariant(want)
        assert got["commit_invariant_sha256"] == want["commit_invariant_sha256"] == \
            hf.commit_invariant_sha256(want)
        assert (out / "VERSIONS.json").read_bytes() == (d / "VERSIONS.json").read_bytes()
        same_gzip = [b["sha256"] for b in got["release"]["bundles"]] == \
                    [b["sha256"] for b in want["release"]["bundles"]]
        differing = {n for n in hf.INDEX_FILES if (out / n).read_bytes() != (d / n).read_bytes()}
        if same_gzip:
            assert differing == set()
            assert hf.verify(out, d) == []
        else:  # another gzip implementation: every gzip-dependent index file moves, no other
            assert differing == set(hf.COMPRESSOR_DEPENDENT_ROOT)
            assert any("differ only in gzip-dependent bytes" in p for p in hf.verify(out, d))


# ---------------------------------------------------------- determinism (D078)
def folder_listing(d: Path) -> set[str]:
    return {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()}


def test_folder_holds_no_build_metadata_and_it_is_written_beside_it(built):
    _, out, m = built
    assert not [p for p in folder_listing(out) if p.endswith(hf.BUILDINFO)]
    assert "BUILDINFO" not in (out / "SHA256SUMS").read_text()
    assert not any(hf.BUILDINFO in f["path"] for f in m["release"]["files"])
    assert m["determinism"]["build_metadata_in_this_folder"] is False
    side = json.loads(hf.buildinfo_path(out).read_text())
    assert {"python", "zlib", "platform", "tags_observed_in_build_clone"} <= set(side)
    assert hf.buildinfo_path(out).parent == out.parent and out not in hf.buildinfo_path(out).parents


def test_clone_state_and_build_machine_do_not_change_a_byte(built, tmp_path, monkeypatch):
    """The blocker of D078, as a test: a tag in the building clone, a different
    checked-out revision, and a build machine that reports another Python and
    another zlib version string (same gzip output) all change BUILDINFO.json.
    None may change a byte of the folder."""
    repo, out, m = built
    commit = m["source"]["commit"]
    before_info = hf.buildinfo_path(out).read_bytes()
    git_in(repo, "tag", "prereg-v3")
    (repo / "later.txt").write_text("a later commit is checked out\n")
    git_in(repo, "add", "later.txt")
    git_in(repo, "commit", "-q", "-m", "later")
    monkeypatch.setattr(hf.br.platform, "python_version", lambda: "9.99.999-other")
    monkeypatch.setattr(hf.br.zlib, "ZLIB_RUNTIME_VERSION", "0.0.0-another-version-string")
    again = tmp_path / "again"
    m2 = hf.build(commit, again, repo=repo)
    assert hf.buildinfo_path(again).read_bytes() != before_info  # the mutation did happen
    assert len(hf.buildinfo_path(again).read_bytes()) != len(before_info)
    assert tree_bytes(again) == tree_bytes(out) and folder_listing(again) == folder_listing(out)
    assert m2 == m
    assert hf.plan(again, None, {"present": False, "sources": []})["local"] == \
        hf.plan(out, None, {"present": False, "sources": []})["local"]
    assert hf.verify(again, out) == []  # `out` stands in for a committed index


def test_other_gzip_output_moves_exactly_the_declared_bytes(built, tmp_path, monkeypatch):
    """A machine whose gzip writes other bytes, simulated with another level:
    the files that change are exactly the ones the manifest declares, the
    commit-invariant digest holds, and a comparison with the index still fails,
    naming the kind of difference."""
    repo, out, m = built
    monkeypatch.setattr(hf.br, "GZIP_LEVEL", 1)
    other = tmp_path / "other"
    m2 = hf.build("HEAD", other, repo=repo)
    monkeypatch.undo()
    a, b = tree_bytes(out), tree_bytes(other)
    assert set(a) == set(b)
    changed = sorted(p for p in a if a[p] != b[p])
    assert [x for x in changed if x.endswith(".tar.gz")], "the mutation changed no archive"
    assert changed == m["determinism"]["compressor_dependent_files"] == \
        m2["determinism"]["compressor_dependent_files"]
    assert m2 != m
    assert m2["commit_invariant_sha256"] == m["commit_invariant_sha256"]
    assert hf.commit_invariant(m2) == hf.commit_invariant(m)
    assert [x["tar_sha256"] for x in m2["release"]["bundles"]] == \
        [x["tar_sha256"] for x in m["release"]["bundles"]]
    bad = hf.verify(other, out)
    assert any("differs from the built" in p for p in bad)
    assert any("differ only in gzip-dependent bytes" in p for p in bad)


def test_commit_content_moves_the_invariant_digest(built, tmp_path):
    """The invariant view is not a view that ignores content: one changed byte
    in one committed file, loose or bundled only, gives another digest."""
    repo, out, m = built
    seen = {m["commit_invariant_sha256"]}
    for i, path in enumerate(("results/v22/episodes_v22.jsonl", "results/v22/floor_shards/s.jsonl")):
        with (repo / path).open("a") as f:
            f.write('{"x": 9}\n')
        git_in(repo, "commit", "-q", "-am", f"edit {i}")
        m2 = hf.build("HEAD", tmp_path / f"e{i}", repo=repo)
        assert m2["commit_invariant_sha256"] not in seen
        seen.add(m2["commit_invariant_sha256"])
        bad = hf.verify(tmp_path / f"e{i}", out)
        assert "the index and the folder differ in commit-determined content" in bad


@pytest.mark.parametrize("field", [
    "source.commit", "loose.files.0.sha256", "loose.bytes", "configs.0.rows", "gates.privacy.files_scanned",
    "release.bundles.0.tar_sha256", "release.bundles.0.n_files", "release.files_listing_sha256",
    "release.n_files", "totals.n_files", "summary.sha256", "target.repo_id",
])
def test_invariant_view_covers_every_commit_determined_field(built, field):
    _, _, m = built
    mutated = json.loads(json.dumps(m))
    node, *path = mutated, *field.split(".")
    for k in path[:-1]:
        node = node[int(k)] if isinstance(node, list) else node[k]
    last = path[-1]
    node[last] = node[last] + 1 if isinstance(node[last], int) else str(node[last]) + "x"
    assert hf.commit_invariant_sha256(mutated) != m["commit_invariant_sha256"]


def test_invariant_view_drops_only_the_declared_gzip_fields(built):
    _, _, m = built
    view = hf.commit_invariant(m)
    dropped_files = {f["path"] for f in view["release"]["files"] if set(f) == {"path"}}
    assert dropped_files | set(hf.COMPRESSOR_DEPENDENT_ROOT) == \
        set(m["determinism"]["compressor_dependent_files"])
    kept = [f for f in view["release"]["files"] if set(f) != {"path"}]
    assert kept and all({"bytes", "sha256"} <= set(f) for f in kept)
    assert view["loose"] == m["loose"] and view["configs"] == m["configs"]
    assert set(m["release"]) - set(view["release"]) == {"archive_bytes", "release_json_sha256"}
    assert set(m["totals"]) - set(view["totals"]) == {"bytes"}
    assert all(set(b0) - set(b1) == {"bytes", "sha256"}
               for b0, b1 in zip(m["release"]["bundles"], view["release"]["bundles"], strict=True))


def test_verify_refuses_build_metadata_and_a_forged_invariant(built):
    _, out, m = built
    keep = {n: (out / n).read_bytes() for n in ("MANIFEST.json", "SHA256SUMS")}

    def rewrite(manifest):
        (out / "MANIFEST.json").write_bytes(hf.dumps(manifest))
        (out / "README.md").write_text(hf.render_readme(manifest))
        paths = sorted(folder_listing(out) - {"SHA256SUMS"}, key=str.encode)
        (out / "SHA256SUMS").write_text(
            "".join(f"{hf.sha256((out / p).read_bytes())}  {p}\n" for p in paths))

    # 1. the file comes back, with manifest, card and checksums all rewritten to agree
    info = out / "v2.2/release" / hf.BUILDINFO
    info.write_bytes(hf.buildinfo_path(out).read_bytes())
    forged = json.loads(json.dumps(m))
    forged["release"]["files"].append({"path": "v2.2/release/" + hf.BUILDINFO,
                                       "bytes": info.stat().st_size,
                                       "sha256": hf.sha256(info.read_bytes())})
    forged["release"]["files"].sort(key=lambda f: f["path"])
    forged["totals"]["n_files"] += 1
    forged["totals"]["bytes"] += info.stat().st_size
    forged["commit_invariant_sha256"] = hf.commit_invariant_sha256(forged)
    rewrite(forged)
    bad = hf.verify(out)
    assert len(bad) == 1 and "build metadata inside the folder" in bad[0]
    info.unlink()

    # 2. a manifest whose invariant digest was not recomputed after an edit
    forged = json.loads(json.dumps(m))
    forged["loose"]["files"][0]["git_blob"] = "0" * 40
    rewrite(forged)
    assert any("commit_invariant_sha256 is not the digest" in p for p in hf.verify(out))

    # 3. byte totals that are not the sum of the listed files (what the old BUILDINFO did)
    forged = json.loads(json.dumps(m))
    forged["totals"]["bytes"] += 7
    forged["commit_invariant_sha256"] = hf.commit_invariant_sha256(forged)
    rewrite(forged)
    assert any("totals are not the sum" in p for p in hf.verify(out))

    # 4. an old-schema folder is refused outright
    forged = json.loads(json.dumps(m))
    forged["schema"] = "malha-hf/1"
    rewrite(forged)
    assert hf.verify(out) == ["MANIFEST.json schema is 'malha-hf/1', expected 'malha-hf/2'"]

    rewrite(m)
    assert {n: (out / n).read_bytes() for n in keep} == keep and hf.verify(out) == []


def test_committed_index_carries_no_build_metadata_in_its_checked_files():
    for d in index_dirs():
        m = json.loads((d / "MANIFEST.json").read_text())
        assert m["schema"] == "malha-hf/2"
        for name in hf.INDEX_FILES:
            assert hf.BUILDINFO not in (d / name).read_text().replace(
                "lists a `BUILDINFO.json`, which", "")
        assert m["commit_invariant_sha256"] == hf.commit_invariant_sha256(m)
        assert m["totals"]["bytes"] == sum(
            f["bytes"] for f in m["loose"]["files"] + m["release"]["files"])
        assert json.loads((d / hf.BUILDINFO).read_text())["zlib"]  # beside the index, not in it
