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

g = git_in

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
    """Rebuild the folder from the commit the index names (D079). The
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


# ---------------------------------------------------------- determinism (D079)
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
    """The blocker of D079, as a test: a tag in the building clone, a different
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


# ----------------------------------------------------------------- D095: executing the plan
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


def test_freshness_does_not_count_the_reports_written_from_an_index(built):
    """The paper preflight quotes the index's commit, so it is written after the index; a
    commit that changes it is not a change of what the index describes. Nothing else under
    paper/ or docs/ is excused, and a commit that is not an ancestor is never fresh."""
    repo, out, _ = built
    index = repo / "release/hf-v2.2"
    index.mkdir(parents=True)
    for name in hf.INDEX_FILES:
        (index / name).write_bytes((out / name).read_bytes())
    for p in hf.INDEX_DERIVED_FILES:
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text("written from the index\n")
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "index and its reports")
    assert hf.freshness(index, repo=repo)["fresh"]
    (repo / "paper/arxiv/MANIFEST.json").write_text("{}\n")
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "paper")
    f = hf.freshness(index, repo=repo)
    assert not f["fresh"] and f["paths_changed_outside_release"] == ["paper/arxiv/MANIFEST.json"]
    g(repo, "checkout", "-q", "--orphan", "elsewhere")
    g(repo, "commit", "-qm", "unrelated history")
    f = hf.freshness(index, repo=repo)
    assert f["source_commit_in_this_clone"] and not f["source_is_ancestor_of_head"] and not f["fresh"]
    m2 = json.loads((index / "MANIFEST.json").read_text())
    m2["source"]["commit"] = "0" * 40
    (index / "MANIFEST.json").write_text(json.dumps(m2))
    f = hf.freshness(index, repo=repo)
    assert not f["source_commit_in_this_clone"] and not f["fresh"]


def preflight_report(repo, detail):
    p = repo / hf.PREFLIGHT_REPORT
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"checks": [
        {"check": "something else", "detail": 1},
        {"check": "release indexes: files under paper/ that differ", "detail": detail}]}))


def test_preflight_agreement_catches_a_report_older_than_the_index(built):
    """The wave-3 verifier's finding, as a check that needs no TeX: the committed paper
    preflight must quote the commit each committed index was built from, and list the
    paper files git lists."""
    repo, out, m = built
    src = m["source"]["commit"]
    index = repo / "release/hf-v2.2"
    index.mkdir(parents=True)
    for name in hf.INDEX_FILES:
        (index / name).write_bytes((out / name).read_bytes())
    idx = {"release/hf-v2.2": "MANIFEST.json"}
    assert hf.preflight_agreement(idx, repo=repo)["checked"] is False        # no report at all
    preflight_report(repo, {"release/hf-v2.2": {"source_commit": src, "paper_changed_since": []}})
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "index and report")
    assert hf.preflight_agreement(idx, repo=repo) == {
        "checked": True, "report": hf.PREFLIGHT_REPORT, "agrees": True, "problems": []}
    (repo / "paper/malha.tex").write_text("changed\n")                      # the paper moves on
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "paper")
    got = hf.preflight_agreement(idx, repo=repo)
    assert not got["agrees"] and "git lists 1" in got["problems"][0]
    preflight_report(repo, {"release/hf-v2.2": {"source_commit": "a" * 40,   # an older index
                                                "paper_changed_since": ["paper/malha.tex"]}})
    got = hf.preflight_agreement(idx, repo=repo)
    assert not got["agrees"] and "quotes aaaaaaaaaaaa" in got["problems"][0]
    preflight_report(repo, {})
    assert "does not mention" in hf.preflight_agreement(idx, repo=repo)["problems"][0]


# ------------------------------------------------- D095: the one command, with the D079 gate
def publishable(built, monkeypatch, tmp_path, gzip_level=None):
    """A repository whose HEAD is: source commit (with the builder scripts) + an index commit.
    With gzip_level, the committed index is written by a build whose gzip output differs."""
    repo, _, _ = built
    (repo / "scripts").mkdir(exist_ok=True)
    for n in ("build_hf_artifacts.py", "build_release.py", "release_gate.py", "scrub_provider_ids.py"):
        (repo / "scripts" / n).write_bytes((ROOT / "scripts" / n).read_bytes())
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "source")
    usual = hf.br.GZIP_LEVEL
    if gzip_level is not None:
        assert gzip_level != usual
        monkeypatch.setattr(hf.br, "GZIP_LEVEL", gzip_level)
    hf.build("HEAD", tmp_path / "first", repo=repo)
    monkeypatch.setattr(hf.br, "GZIP_LEVEL", usual)
    index = repo / "release/hf-v2.2"
    index.mkdir(parents=True)
    for name in hf.INDEX_FILES:
        (index / name).write_bytes((tmp_path / "first" / name).read_bytes())
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "index")
    monkeypatch.setattr(hf, "check_cli", lambda steps, cli=None: {
        "checked": True, "cli": "stand-in", "endpoint": "none", "cli_version": "stand-in",
        "all_accepted": True, "commands": [], "note": "stubbed in the test"})
    # D121: an upload asks scripts/release_ordering.py whether HEAD is closed. This fixture
    # has no layer but the index, so the answer is stubbed as "closed" here; the tests that
    # are about the question (test_no_command_uploads_from_a_head_that_is_not_closed and the
    # ones after it) remove or replace the stub.
    monkeypatch.setattr(hf, "closure_problems", lambda repo=None: [])
    return repo, index, SimpleNamespace(index=str(index), dir=str(tmp_path / "pub" / "malha-v2.2"),
                                        dry_run=False, allow_stale=False)


def test_publish_without_credentials_checks_everything_and_exits_3(built, tmp_path, monkeypatch):
    repo, index, args = publishable(built, monkeypatch, tmp_path)
    hub = fake_hub(tmp_path, monkeypatch)
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": False, "sources": []})
    assert hf.cmd_publish(args, repo=repo) == 3
    assert not (hub / "calls.jsonl").exists()                # no command reached the hub
    plan = json.loads((index / "UPLOAD_PLAN.json").read_text())
    assert plan["uploaded"] is False and plan["blockers"] == [] and plan["remote_state"] == "not_started"
    assert plan["credentials"] == {"present": False, "sources": []}
    assert not (index / hf.RECEIPT).exists()
    assert hf.verify(Path(args.dir), index) == []            # what was rebuilt is the index, exactly


def test_publish_with_credentials_uploads_the_indexed_bytes_and_writes_the_receipt(
        built, tmp_path, monkeypatch):
    repo, index, args = publishable(built, monkeypatch, tmp_path)
    hub = fake_hub(tmp_path, monkeypatch)
    args.dry_run = True
    assert hf.cmd_publish(args, repo=repo) == 0
    assert not (hub / "calls.jsonl").exists() and not (index / hf.RECEIPT).exists()
    args.dry_run = False
    assert hf.cmd_publish(args, repo=repo) == 0
    r = json.loads((index / hf.RECEIPT).read_text())
    assert r["uploaded"] is True and (r["state_before"], r["state_after"]) == ("not_started", "complete")
    for name in hf.INDEX_FILES:                              # the hub's root files are the committed ones
        assert (hub / "files" / name).read_bytes() == (index / name).read_bytes()
    assert r["manifest_sha256"] == hf.sha256((index / "MANIFEST.json").read_bytes())
    assert hf.cmd_publish(args, repo=repo) == 0              # rerun: complete, nothing written
    assert [c[0] for c in calls(hub)][-2:] == ["auth", "download"]


def test_publish_refuses_other_gzip_bytes_and_rewrites_nothing(built, tmp_path, monkeypatch):
    """The gate is D079's: equal commit-determined content with other archive bytes is not
    publishable from this machine, and no committed file is rewritten to make it so."""
    repo, index, args = publishable(built, monkeypatch, tmp_path, gzip_level=1)
    hub = fake_hub(tmp_path, monkeypatch)
    before = {p.name: p.read_bytes() for p in index.iterdir()}
    with pytest.raises(SystemExit, match="other archive bytes"):
        hf.cmd_publish(args, repo=repo)
    assert {p.name: p.read_bytes() for p in index.iterdir()} == before
    assert not (hub / "calls.jsonl").exists()
    assert subprocess.run(["git", "status", "--porcelain"], cwd=repo, check=True,
                          capture_output=True, text=True).stdout == ""


def test_publish_refuses_a_stale_index_and_changed_content(built, tmp_path, monkeypatch):
    repo, index, args = publishable(built, monkeypatch, tmp_path)
    hub = fake_hub(tmp_path, monkeypatch)
    (repo / "docs/DECISIONS.md").write_text("# log\n\nmoved on\n")
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "later")
    with pytest.raises(SystemExit, match="make release-refresh"):
        hf.cmd_publish(args, repo=repo)
    args.allow_stale = True                                  # publish the commit the index names
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": False, "sources": []})
    assert hf.cmd_publish(args, repo=repo) == 3
    m = json.loads((index / "MANIFEST.json").read_text())    # an index that is not its commit's build
    m["loose"]["files"][0]["sha256"] = "0" * 64
    m["commit_invariant_sha256"] = hf.commit_invariant_sha256(m)
    (index / "MANIFEST.json").write_bytes(hf.dumps(m))
    with pytest.raises(SystemExit, match="not the one the committed index describes"):
        hf.cmd_publish(args, repo=repo)
    assert not (hub / "calls.jsonl").exists()


def test_committed_index_names_a_commit_in_the_history_of_head():
    """An index may lag HEAD (`make hf-fresh` says by how much); it may not describe a
    commit that HEAD does not descend from."""
    for d, key in [(p, "MANIFEST.json") for p in index_dirs()] + \
            [(p, "RELEASE.json") for p in sorted((ROOT / "release").iterdir())
             if (p / "RELEASE.json").is_file()]:
        f = hf.freshness(d, key=key)
        if not f["source_commit_in_this_clone"]:
            pytest.skip(f"commit {f['source_commit'][:12]} is not in this clone (shallow?)")
        assert f["source_is_ancestor_of_head"], d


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
    assert "at-later.src" not in subprocess.run(["git", "worktree", "list"], cwd=repo, check=True,
                                                capture_output=True, text=True).stdout


# ------------------------------------------------------------------ D121


def test_no_command_uploads_from_a_head_that_is_not_closed(built, tmp_path, monkeypatch):
    """`publish`, with or without --allow-stale, and `upload --execute` on the command line
    ask the closure check last, with a credential present; a dry run does not need it."""
    repo, index, args = publishable(built, monkeypatch, tmp_path)
    hub = fake_hub(tmp_path, monkeypatch)
    asked = []
    monkeypatch.setattr(hf, "closure_problems",
                        lambda repo=None: asked.append(repo) or ["verdict: open"])
    args.dry_run = True
    assert hf.cmd_publish(args, repo=repo) == 0 and asked == []     # a rehearsal is not gated
    args.dry_run = False
    # without a credential the answer is exit 3 as before, and the question is not reached
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": False, "sources": []})
    assert hf.cmd_publish(args, repo=repo) == 3 and asked == []
    monkeypatch.setattr(hf, "credentials_present", lambda: {"present": True, "sources": ["HF_TOKEN"]})
    for stale in (False, True):
        args.allow_stale = stale
        with pytest.raises(SystemExit, match="not a closed release head"):
            hf.cmd_publish(args, repo=repo)
    assert asked == [repo, repo]
    assert not (hub / "calls.jsonl").exists() and not (index / hf.RECEIPT).exists()
    # the low-level command, from the command line
    monkeypatch.setattr(hf, "cmd_upload", lambda a: pytest.fail("reached the upload"))
    with pytest.raises(SystemExit, match="not a closed release head"):
        hf.main(["upload", "--dir", args.dir, "--index", str(index), "--execute"])
    assert asked[-1] == hf.ROOT and not (hub / "calls.jsonl").exists()


def test_closure_problems_is_the_verdict_of_release_ordering(built, monkeypatch, tmp_path):
    """The real function, on a fixture that has an index and nothing else: not closed."""
    repo, _, _ = publishable(built, monkeypatch, tmp_path)
    monkeypatch.undo()
    bad = hf.closure_problems(repo)
    assert bad and not any("closed over" in b for b in bad)


def listing_remote(**over):
    base = {"observed": True, "exists": True, "repo_id": hf.REPO_ID, "repo_type": "dataset",
            "sha": "a" * 40, "last_modified": "t", "private": False, "tags": [],
            "tag_targets": {}, "release_entries": {}, "n_files": 1, "top_level": {},
            "paths": ["worlds/w1/ecd.txt"],
            "listing_check": {"tree_files": 1, "info_files": 1, "same_files": True,
                              "head_at_info": "a" * 40, "head_at_refs": "a" * 40,
                              "head_unchanged": True}}
    return {**base, **over}


CREDS = {"present": True, "sources": ["HF_TOKEN"]}


def test_plan_blocks_on_a_listing_that_was_not_confirmed(built):
    _, out, _ = built
    assert hf.plan(out, listing_remote(), CREDS)["blockers"] == []
    lc = listing_remote()["listing_check"]
    for change, word in (({"same_files": False, "info_files": 9}, "names 9"),
                         ({"same_files": False}, "names other files"),
                         ({"same_files": False, "info_files": None}, "gave no file list"),
                         ({"head_unchanged": False, "head_at_refs": "b" * 40}, "not one observation")):
        p = hf.plan(out, listing_remote(listing_check={**lc, **change}), CREDS)
        assert p["remote_state"] == "blocked" and len(p["blockers"]) == 1, change
        assert word in p["blockers"][0], change
        assert p["remote"]["listing_check"] == {**lc, **change}       # the plan records it


def test_plan_blocks_on_a_v21_tag_that_is_behind_the_head_until_the_release_is_there(built):
    _, out, _ = built
    at_head = listing_remote(tags=["v2.1"], tag_targets={"v2.1": "a" * 40})
    p = hf.plan(out, at_head, CREDS)
    assert p["blockers"] == [] and not any(" v2.1 " in s["command"] for s in p["steps"])
    behind = listing_remote(tags=["v2.1"], tag_targets={"v2.1": "9" * 40})
    p = hf.plan(out, behind, CREDS)
    assert p["remote_state"] == "blocked" and len(p["blockers"]) == 1
    assert "the head moved after the freeze" in p["blockers"][0]
    assert hf.plan(out, listing_remote(tags=["v2.1"], tag_targets={}), CREDS)["blockers"]


def test_remote_state_lists_twice_and_reads_the_head_twice(monkeypatch):
    """`remote_state` itself, on canned answers: the paged tree against the info's file
    list, and the head of the info against the head of the refs."""
    def hub(siblings, pages, main="a" * 40):
        def get(url):
            if url.endswith("/refs"):
                return {"tags": [], "branches": [{"name": "main", "targetCommit": main}]}, ""
            if "/tree/" in url:
                i = int(url.rsplit("cursor=", 1)[1]) if "cursor=" in url else 0
                nxt = f'<{url.split("&cursor=")[0]}&cursor={i + 1}>; rel="next"'
                return ([{"type": "file", "path": p, "oid": "0" * 40, "size": 1}
                         for p in pages[i]], nxt if i + 1 < len(pages) else "")
            info = {"sha": "a" * 40, "lastModified": "t", "private": False}
            if siblings is not None:
                info["siblings"] = [{"rfilename": p} for p in siblings]
            return info, ""
        monkeypatch.setattr(hf, "_get", get)
        return hf.remote_state(hf.REPO_ID)["listing_check"]

    ok = hub(["a", "b", "c"], [["a", "b"], ["c"]])
    assert ok == {"tree_files": 3, "info_files": 3, "same_files": True, "head_at_info": "a" * 40,
                  "head_at_refs": "a" * 40, "head_unchanged": True}
    assert hub(["a", "b", "c"], [["a", "b"]])["same_files"] is False          # a page is missing
    assert hub(["a", "b", "x"], [["a", "b"], ["c"]])["same_files"] is False   # same count, other files
    none = hub(None, [["a"]])
    assert none["same_files"] is False and none["info_files"] is None         # absent is not agreement
    moved = hub(["a"], [["a"]], main="b" * 40)
    assert moved["same_files"] is True and moved["head_unchanged"] is False
