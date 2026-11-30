"""The artifact release is a pure function of a commit, and tampering is detected."""
from __future__ import annotations

import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_release as br

ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t" + "@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t" + "@example.invalid",
       "GIT_AUTHOR_DATE": "2026-01-02T03:04:05Z", "GIT_COMMITTER_DATE": "2026-01-02T03:04:05Z",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "PATH": "/usr/bin:/bin"}
FILES = {
    "README.md": "top\n",
    "src/pkg/a.py": "x = 1\n",
    "scripts/run.sh": "#!/bin/sh\n",
    "paper/malha.tex": "\\documentclass{article}\n",
    "training/report.json": "{}\n",
    "results/old.json": "{}\n",
    "results/v2/episodes.jsonl": '{"a": 1}\n',
    "results/v22/episodes.jsonl": '{"a": 2}\n',
    "results/v22/bin.dat": b"\0\1\2\xff",
    "release/v0/RELEASE.json": "{}\n",
}


def g(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=ENV)


def make_repo(tmp: Path, extra: dict | None = None) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    g(repo, "init", "-q", "-b", "main")
    for rel, content in {**FILES, **(extra or {})}.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
    (repo / "scripts/run.sh").chmod(0o755)
    (repo / "results/v22/link.jsonl").symlink_to("../v2/episodes.jsonl")
    g(repo, "add", "-A", "-f")
    g(repo, "commit", "-q", "-m", "c")
    return repo


def tree_bytes(d: Path) -> dict[str, bytes]:
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in sorted(d.rglob("*"))
            if p.is_file() and p.name != "BUILDINFO.json"}


def test_same_commit_gives_identical_bytes_and_ignores_the_working_tree(tmp_path):
    repo = make_repo(tmp_path)
    br.build("HEAD", tmp_path / "a", "t", repo=repo)
    (repo / "README.md").write_text("edited, not committed\n")
    (repo / "untracked.txt").write_text("x\n")
    br.build("HEAD", tmp_path / "b", "t", repo=repo)
    assert tree_bytes(tmp_path / "a") == tree_bytes(tmp_path / "b")
    assert br.verify(tmp_path / "a") == []


def test_every_tracked_file_is_in_exactly_one_bundle(tmp_path):
    repo = make_repo(tmp_path)
    m = br.build("HEAD", tmp_path / "o", "t", repo=repo)
    by = {b["name"]: b for b in m["bundles"]}
    assert {n: (b["n_files"], b["n_symlinks"]) for n, b in by.items()} == {
        "results-v22": (2, 1), "results-v2": (1, 0), "results-v1": (1, 0),
        "paper": (1, 0), "training": (1, 0), "source": (3, 0)}
    listed = [ln.split("  ", 1)[1] for ln in
              (tmp_path / "o/FILES.sha256").read_text().splitlines()]
    assert sorted(listed) == sorted(k for k in FILES if not k.startswith("release/"))
    assert m["symlinks"] == [{"path": "results/v22/link.jsonl",
                              "target": "../v2/episodes.jsonl"}]
    assert m["totals"]["uncompressed_bytes"] == sum(
        len(v if isinstance(v, bytes) else v.encode())
        for k, v in FILES.items() if not k.startswith("release/"))


def test_archives_unpack_to_the_committed_tree(tmp_path):
    repo = make_repo(tmp_path)
    out = tmp_path / "o"
    br.build("HEAD", out, "t", repo=repo)
    x = tmp_path / "x"
    x.mkdir()
    for a in sorted((out / "bundles").iterdir()):
        subprocess.run(["tar", "-xzf", str(a), "-C", str(x)], check=True)
    root = x / "malha-t"
    for rel, content in FILES.items():
        if rel.startswith("release/"):
            assert not (root / rel).exists()
        else:
            want = content if isinstance(content, bytes) else content.encode()
            assert (root / rel).read_bytes() == want
    assert (root / "scripts/run.sh").stat().st_mode & 0o111
    assert (root / "results/v22/link.jsonl").is_symlink()
    r = subprocess.run(["sha256sum", "-c", "--quiet", str(out / "FILES.sha256")], cwd=root,
                       check=False, capture_output=True)
    assert r.returncode == 0, r.stdout
    r = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=out, check=False,
                       capture_output=True)
    assert r.returncode == 0, r.stdout


@pytest.mark.parametrize("path,content,needle", [
    (".env", "KEY=1\n", "path is not releasable"),
    ("docs/private/notes.md", "x\n", "path is not releasable"),
    ("training/adapters.safetensors", "x\n", "path is not releasable"),
    ("results/v22/log.txt", "see wrk_" + "abc123def\n", "workspace_ids=1"),
    ("results/v22/log.txt", "at /home/" + "ubuntu/x\n", "machine_paths=1"),
    ("scripts/k.py", "K = 'hf_" + "a" * 34 + "'\n", "credential_shaped=1"),
    ("scripts/k.py", "K = 'sk-" + "b" * 40 + "'\n", "credential_shaped=1"),
])
def test_privacy_problem_stops_the_build(tmp_path, capsys, path, content, needle):
    repo = make_repo(tmp_path, {path: content})
    with pytest.raises(SystemExit, match="privacy check failed"):
        br.build("HEAD", tmp_path / "o", "t", repo=repo)
    assert needle in capsys.readouterr().out
    assert not (tmp_path / "o").exists()


def test_symlink_out_of_the_tree_stops_the_build(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "results/out").symlink_to("../../elsewhere")
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "l")
    with pytest.raises(SystemExit, match="privacy check failed"):
        br.build("HEAD", tmp_path / "o", "t", repo=repo)


def test_verify_detects_tampering(tmp_path):
    repo = make_repo(tmp_path)
    out = tmp_path / "o"
    m = br.build("HEAD", out, "t", repo=repo)
    assert br.verify(out) == []

    arc = out / m["bundles"][0]["archive"]
    good = arc.read_bytes()
    raw = bytearray(gzip.decompress(good))
    i = raw.index(b'{"a": 2}')
    raw[i + 6] = ord("3")
    arc.write_bytes(br.gz_bytes(bytes(raw)))
    assert any("sha256 differs" in p for p in br.verify(out))
    arc.write_bytes(good)

    rel = out / "RELEASE.json"
    keep = rel.read_text()
    edited = json.loads(keep)
    edited["bundles"][0]["n_files"] += 1
    rel.write_text(json.dumps(edited, indent=1, sort_keys=True) + "\n")
    assert br.verify(out)
    rel.write_text(keep)

    (out / "README.md").write_text((out / "README.md").read_text().replace("files", "filez", 1))
    assert br.verify(out) == ["README.md is not what RELEASE.json renders to"]


def test_committed_index_is_internally_consistent():
    """Each committed release index agrees with itself; no number is typed in."""
    dirs = sorted(p for p in (ROOT / "release").iterdir() if (p / "RELEASE.json").is_file())
    assert dirs, "no committed release index"
    for d in dirs:
        m = json.loads((d / "RELEASE.json").read_text())
        assert (d / "README.md").read_text() == br.render_readme(m)
        sums = dict(reversed(ln.split("  ", 1))
                    for ln in (d / "SHA256SUMS").read_text().splitlines())
        assert sums["RELEASE.json"] == br.sha256((d / "RELEASE.json").read_bytes())
        assert sums["FILES.sha256"] == m["files_listing"]["sha256"]
        assert {b["archive"]: b["sha256"] for b in m["bundles"]} == {
            k: v for k, v in sums.items() if k.startswith("bundles/")}
        assert d.name == m["label"]


def test_committed_index_rebuilds_from_its_commit(tmp_path):
    """Rebuild every committed index from the commit it names; the tar streams,
    file digests and counts must match. Only the gzip bytes may differ, and only
    when this machine's zlib is not the one that built the index."""
    for d in sorted(p for p in (ROOT / "release").iterdir() if (p / "RELEASE.json").is_file()):
        want = json.loads((d / "RELEASE.json").read_text())
        commit = want["source"]["commit"]
        have = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT,
                              check=False, capture_output=True).returncode == 0
        if not have:
            pytest.skip(f"commit {commit[:12]} is not in this clone (shallow?)")
        got = br.build(commit, tmp_path / d.name, want["label"])
        assert br.verify(tmp_path / d.name) == []
        strip = ("bytes", "sha256")
        for a, b in zip(got["bundles"], want["bundles"], strict=True):
            assert {k: v for k, v in a.items() if k not in strip} == \
                   {k: v for k, v in b.items() if k not in strip}
        assert got["files_listing"] == want["files_listing"]
        assert got["source"] == want["source"]
        same_zlib = json.loads((d / "BUILDINFO.json").read_text())["zlib"] == \
            br.zlib.ZLIB_RUNTIME_VERSION
        if same_zlib:
            assert got == want


# ------------------------------------------------- snapshot in the layout (D068)
SLIM_EXTRA = {
    "paper/malha.pdf": b"%PDF-1.4 built",
    "results/v22/vlm_ocr_shards/cache/m/t.json": "{}\n",
    "results/v22/floor_shards/a.log": "ran\n",
}


def snapshot_repo(tmp: Path) -> Path:
    repo = make_repo(tmp, SLIM_EXTRA)
    (repo / "results/v22/cache_link").symlink_to("vlm_ocr_shards/cache")
    g(repo, "add", "-A", "-f")
    g(repo, "commit", "-q", "-m", "slim cases")
    return repo


def members(archive: Path) -> dict[str, bytes | str]:
    import tarfile
    out: dict[str, bytes | str] = {}
    with tarfile.open(archive) as tar:
        for info in tar:
            rel = info.name.split("/", 1)[1]
            out[rel] = info.linkname if info.issym() else tar.extractfile(info).read()
    return out


def test_snapshot_is_the_bundles_minus_the_slim_rules(tmp_path):
    repo = snapshot_repo(tmp_path)
    out = tmp_path / "o"
    m = br.build("HEAD", out, "t", repo=repo)
    assert br.verify(out) == []
    snap = m["snapshot"]
    sm = json.loads((out / snap["manifest"]["path"]).read_text())
    assert {e["path"]: e["rule"] for e in sm["excluded_files"]} == {
        "paper/malha.pdf": "built_pdf",
        "release/v0/RELEASE.json": "release_index",
        "results/v22/cache_link": "dangling_symlink",
        "results/v22/floor_shards/a.log": "lane_shard_logs",
        "results/v22/vlm_ocr_shards/cache/m/t.json": "transcript_cache",
    }
    assert snap["excluded"]["by_rule"]["built_pdf"] == {
        "why": "built from the included source", "files": 1, "bytes": len(b"%PDF-1.4 built")}
    got = members(out / snap["archive"])
    assert json.loads(got.pop(br.MANIFEST_NAME)) == sm
    assert got == {**{k: (v if isinstance(v, bytes) else v.encode()) for k, v in FILES.items()
                      if not k.startswith("release/")},
                   "results/v22/link.jsonl": "../v2/episodes.jsonl"}
    bundled: dict[str, bytes | str] = {}
    for a in (out / "bundles").iterdir():
        bundled |= members(a)
    assert got.items() <= bundled.items()
    assert set(bundled) - set(got) == {e["path"] for e in sm["excluded_files"]} - {
        "release/v0/RELEASE.json"}
    sums = (out / "SHA256SUMS").read_text()
    assert snap["archive"] in sums and snap["manifest"]["path"] in sums
    assert snap["sha256"] in (out / "README.md").read_text()


def test_layout_does_not_depend_on_the_tags_of_the_clone(tmp_path):
    """A registration tag changes what release_gate.py observes, and so BUILDINFO.json
    and the standalone export manifest, but no deterministic file of the layout."""
    repo = snapshot_repo(tmp_path)
    br.build("HEAD", tmp_path / "a", "t", repo=repo)
    before = json.loads((tmp_path / "a/BUILDINFO.json").read_text())
    g(repo, "tag", "prereg-v1")
    br.build("HEAD", tmp_path / "b", "t", repo=repo)
    after = json.loads((tmp_path / "b/BUILDINFO.json").read_text())
    assert tree_bytes(tmp_path / "a") == tree_bytes(tmp_path / "b")
    seen = [{r["tag"]: r["present_in_this_clone"] for r in x["tags_observed_in_build_clone"]}
            for x in (before, after)]
    assert (seen[0]["prereg-v1"], seen[1]["prereg-v1"]) == (False, True)
    sm = json.loads(next((tmp_path / "a/snapshot").glob("*.manifest.json")).read_text())
    assert "tags_as_observed_at_export" not in sm


def test_standalone_export_holds_the_same_files_as_the_layout_snapshot(tmp_path):
    import export_release_snapshot as xs
    repo = snapshot_repo(tmp_path)
    m = br.build("HEAD", tmp_path / "o", "t", repo=repo)
    assert xs.main(["--out", str(tmp_path / "x")], root=repo) == 0
    a = members(tmp_path / "o" / m["snapshot"]["archive"])
    b = members(next((tmp_path / "x").glob("*.tar.gz")))
    ma, mb = json.loads(a.pop(br.MANIFEST_NAME)), json.loads(b.pop(br.MANIFEST_NAME))
    assert a == b
    assert "tags_as_observed_at_export" in mb
    assert {k: v for k, v in mb.items() if not k.startswith("tag")} == ma


def test_verify_detects_snapshot_tampering(tmp_path):
    repo = snapshot_repo(tmp_path)
    out = tmp_path / "o"
    m = br.build("HEAD", out, "t", repo=repo)
    arc = out / m["snapshot"]["archive"]
    good = arc.read_bytes()
    raw = bytearray(gzip.decompress(good))
    i = raw.index(b"x = 1")
    raw[i + 4] = ord("2")
    arc.write_bytes(br.gz_bytes(bytes(raw)))
    assert any("snapshot does not match its manifest" in p for p in br.verify(out))
    arc.write_bytes(good)
    assert br.verify(out) == []
    side = out / m["snapshot"]["manifest"]["path"]
    side.write_text(side.read_text().replace("built_pdf", "built_pdx"))
    assert any("differs from RELEASE.json" in p for p in br.verify(out))


def test_release_gate_scanners_stop_the_build(tmp_path, capsys):
    """The D060 scanners run in the build: a mailbox passes the packaging checks of
    D061 and is still refused, reported without the matched text."""
    box = "someone" + "@" + "corp-mail.invalid"
    repo = make_repo(tmp_path, {"docs/contact.md": f"write to {box}\n"})
    with pytest.raises(SystemExit, match="privacy check failed"):
        br.build("HEAD", tmp_path / "o", "t", repo=repo)
    printed = capsys.readouterr().out
    assert "FOUND docs/contact.md:1 rule=email" in printed and box not in printed
    assert not (tmp_path / "o").exists()


def test_allowlist_is_read_from_the_commit_not_the_working_tree(tmp_path):
    box = "someone" + "@" + "corp-mail.invalid"
    entry = {"path": "docs/contact.md", "rule": "email",
             "sha256_12": br.sha256(box.encode())[:12], "reason": "fixture"}
    allow = json.dumps({"allow": [entry]})
    repo = make_repo(tmp_path, {"docs/contact.md": f"write to {box}\n"})
    (repo / br.G.ALLOWLIST).write_text(allow)  # on disk only: must not help
    with pytest.raises(SystemExit, match="privacy check failed"):
        br.build("HEAD", tmp_path / "o", "t", repo=repo)
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "accept")
    (repo / br.G.ALLOWLIST).unlink()   # removed on disk only: must not hurt
    m = br.build("HEAD", tmp_path / "o", "t", repo=repo)
    assert m["gates"]["privacy"] == {"files_scanned": len(FILES) + 2, "findings": 0,
                                     "allowlisted": 1}
