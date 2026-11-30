"""Release hygiene gates, tag audit and the archive exporter (docs/DECISIONS.md D060).

Key-shaped fixtures are assembled at run time so this file holds no such string.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


G = _load("release_gate")
X = _load("export_release_snapshot")

R = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0"  # random-looking filler, not a key
FAKE = {
    "openai_style_sk": "s" + "k-" + R[:32],
    "openai_style_sk/proj": "s" + "k-proj-" + R,
    "openai_style_sk/ant": "s" + "k-ant-" + "api03-" + R,
    "aws_access_key_id": "AK" + "IA" + "Z7Q2M4X9B1C3D5E6",
    "github_token": "gh" + "p_" + R[:36],
    "github_fine_grained": "github" + "_pat_" + R[:30],
    "huggingface_token": "h" + "f_" + R[:34],
    "google_api_key": "AI" + "za" + R[:35],
    "slack_token": "xo" + "xb-" + "1234567890-" + R[:16],
    "groq_key": "gs" + "k_" + R + R[:12],
    "modal_token": "a" + "k-" + R[:24],
    "kaggle_token": "KG" + "AT_" + R[:32],
    "zhipu_style_key": "0123456789abcdef" * 2 + "." + R[:16],
    "jwt": "ey" + "J" + R[:20] + "." + "ey" + "J" + R[:20] + "." + R[:20],
    "private_key_block": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "bearer_literal": "Authorization: Bea" + "rer " + R,
    "url_userinfo": "https://user:" + "hunter2secret" + "@example.invalid/x",
}


@pytest.mark.parametrize("rule", sorted(FAKE))
def test_key_shapes_are_caught(rule):
    text = f"line one\nvalue = {FAKE[rule]}\n".encode()
    found = G.scan_keys("f.txt", text)
    assert rule.split("/")[0] in {f["rule"] for f in found}, found
    assert all(f["line"] == 2 for f in found)


def test_credential_assignment_and_what_it_ignores():
    hit = ("DEEPSEEK_API_" + "KEY=" + R[:30] + "\n").encode()
    assert [f["rule"] for f in G.scan_keys(".env", hit)] == ["credential_assignment"]
    quiet = "\n".join([
        "api_key = os.environ['OPENAI_API_KEY']",
        'API_KEY: "${secret:org:API_KEY}"',
        "token=<your-token-here-0000000000000000>",
        "max_tokens=4096",
        "secret_sha = " + "0123456789abcdef" * 4,
        "tokens_path = results/v22/merged/external_normalized_2026.jsonl",
        "password: REDACTED_REDACTED_REDACTED_1234",
    ]).encode()
    assert G.scan_keys("x.py", quiet) == []


def test_findings_never_carry_the_matched_text():
    secret = FAKE["openai_style_sk/proj"]
    found = G.scan_keys("a/b.txt", f"k={secret}".encode())
    assert found and secret not in json.dumps(found)
    assert found[0]["sha256_12"] == G.digest(secret.encode())[:12]


def test_prefixed_shapes_are_found_in_binary_files():
    blob = b"\0\1\2" * 4000 + FAKE["github_token"].encode() + b"\0"
    assert not G.is_text(blob)
    assert [f["rule"] for f in G.scan_keys("x.png", blob)] == ["github_token"]


def test_privacy_scan():
    mail = "someone" + "@" + "example.org"
    text = "\n".join([f"contact {mail}", "/Us" + "ers/jane/malha/x", "/ho" + "me/jane/x",
                      "wr" + "k_abc123DEF", "wrk_REDACTED", "/home/<user>/x",
                      "git@github.com:o/r.git is not a mailbox: git@github.com/x"]).encode()
    rules = sorted(f["rule"] for f in G.scan_privacy("notes.md", text))
    assert rules == ["email", "home_path", "home_path", "workspace_id"], rules


@pytest.mark.parametrize("path,rule", [
    (".env", "dotenv"), ("a/.env.local", "dotenv"), ("docs/private/n.md", "private_dir"),
    ("k/id_rsa", "key_file"), ("x/server.pem", "key_file"), ("kaggle.json", "credentials_file"),
    ("training/a/adapters.safetensors", "model_weights"),
    ("results/v22/traj/e1.json", "trajectory_store"), ("results/v2/pool/clean/seed501/world.json",
                                                       "trajectory_store"),
])
def test_forbidden_tracked_paths(path, rule):
    assert [f["rule"] for f in G.scan_privacy(path, b"x")] == [f"forbidden_path:{rule}"]


def test_allowed_paths_are_not_forbidden():
    for path in (".env.template", "results/v22/pool/confirmatory/POOL_MANIFEST.json",
                 "docs/PROVENANCE.md", "src/malha/data/fonts/DEJAVU-LICENSE.txt"):
        assert G.scan_privacy(path, b"x") == [], path


def test_allowlist_is_keyed_by_digest_not_by_path_alone():
    secret = FAKE["huggingface_token"].encode()
    f = G.scan_keys("a.txt", secret)[0]
    files = [("a.txt", secret)]
    assert len(G.run_scan(files, G.scan_keys, {})[0]) == 1
    allow = {("a.txt", f["rule"], f["sha256_12"]): "fixture"}
    bad, accepted, _ = G.run_scan(files, G.scan_keys, allow)
    assert bad == [] and len(accepted) == 1
    other = [("a.txt", ("h" + "f_" + R[4:38]).encode())]
    assert len(G.run_scan(other, G.scan_keys, allow)[0]) == 1


def test_remote_slug_drops_credentials_and_proxies():
    for url in ("https://x:tok" + "@github.com/o/r.git", "git@github.com:o/r.git",
                "https://proxy.example/proxy/github.com/o/r"):
        assert G._remote_slug(url) == "github.com/o/r"
    assert G._remote_slug("/srv/git/r.git") == "unrecognised-remote"


# ---------------------------------------------------------------- the tree
def test_tracked_tree_passes_both_gates():
    allow = G.load_allowlist()
    files = list(G.worktree_files(untracked=False))
    assert len(files) > 400
    for scanner in (G.scan_keys, G.scan_privacy):
        bad, _, _ = G.run_scan(files, scanner, allow)
        assert bad == [], bad[:5]


def test_committed_audit_matches_tree_hashes_and_doc_block():
    audit = json.loads((REPO / G.AUDIT).read_text())
    assert G.render_block(audit) in (REPO / G.PROVENANCE_DOC).read_text()
    live = {r["tag"]: r for r in G.audit_tags(REPO)["tags"]}
    assert set(live) == {r["tag"] for r in audit["tags"]} == {t["tag"] for t in G.TAGS}
    for r in live.values():
        assert r["status"] not in G.HARD_FAIL, r
        # a tag this clone holds must carry the frozen text unchanged
        if r["present_in_this_clone"] and r["registration_file"]:
            assert r["frozen_text_identical_to_tag"], r["tag"]
    # tag-independent content checks: true in any clone, tags fetched or not
    rec = live["prereg-v3"]["recorded_provenance"]
    assert rec["registration_blob_matches_record"] and rec["registration_sha256_matches_record"]
    assert rec["contrasts_blob_matches_record"]
    assert rec["design_digests_match_record"] and all(rec["design_digests_match_record"].values())


def test_docs_do_not_assert_a_tag_the_audit_records_as_absent():
    audit = json.loads((REPO / G.AUDIT).read_text())
    absent = [r["tag"] for r in audit["tags"] if not r["present_in_this_clone"]]
    doc = (REPO / G.PROVENANCE_DOC).read_text()
    for tag in absent:
        assert f"`{tag}`: tag ABSENT" in doc
    assert "authors' statement" in " ".join(doc.split())
    llms = (REPO / "llms.txt").read_text()
    assert "results/provenance/tag_audit.json" in llms
    assert "tag `prereg-v3` in this repository" not in llms
    d60 = (REPO / "docs/DECISIONS.md").read_text().split("\n## D060")[1]
    assert "Reversal clause" in d60 and "Not done" in d60


# --------------------------------------------------- tag audit on a toy repo
def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t" + "@t.invalid",
                           "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
                          cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _toy(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "results/v22/design").mkdir(parents=True)
    _git(tmp_path, "init", "-q", "-b", "main", "repo")
    for name in ("PRE-REGISTRATION.md", "PRE-REGISTRATION-V2.md", "PRE-REGISTRATION-V3.md"):
        (root / name).write_text(f"frozen {name}\n")
    body = {"slice": "smoke", "worlds": [1, 2]}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    design_sha = G.digest(canon)
    (root / "results/v22/design/smoke.json").write_text(
        json.dumps({**body, "design_sha256": design_sha}))
    (root / "results/v22/prereg_v3_contrasts.json").write_text("{}\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "freeze")
    return root


def _record(root: Path, **over) -> None:
    reg = root / "PRE-REGISTRATION-V3.md"
    design = json.loads((root / "results/v22/design/smoke.json").read_text())["design_sha256"]
    rec = {"tag": "prereg-v3", "commit_sha": "0" * 40, "tag_object_sha": "1" * 40,
           "tagger_date": "2026-01-01T00:00:00Z", "pushed": False,
           "registration_blob_sha": _git(root, "rev-parse", "HEAD:PRE-REGISTRATION-V3.md"),
           "registration_sha256": G.digest(reg.read_bytes()),
           "contrasts_file": "results/v22/prereg_v3_contrasts.json",
           "contrasts_blob_sha": _git(root, "rev-parse", "HEAD:results/v22/prereg_v3_contrasts.json"),
           "design_sha256": {"smoke.json": design}} | over
    (root / "results/v22/prereg_v3_provenance.json").write_text(json.dumps(rec))


def _statuses(root: Path) -> dict[str, str]:
    return {r["tag"]: r["status"] for r in G.audit_tags(root)["tags"]}


def test_audit_states_on_a_toy_repo(tmp_path):
    root = _toy(tmp_path)
    _git(root, "tag", "prereg-v1")
    _git(root, "tag", "-a", "prereg-v2", "-m", "v2")
    _record(root)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "record")
    s = _statuses(root)
    assert s == {"prereg-v1": "tag_present_in_history", "prereg-v2": "tag_present_in_history",
                 "prereg-v3": "tag_absent_content_hash_only",
                 "v2.1-corrected-artifacts": "tag_absent"}
    rows = {r["tag"]: r for r in G.audit_tags(root)["tags"]}
    assert rows["prereg-v1"]["tag_kind"] == "lightweight"
    assert rows["prereg-v2"]["tag_kind"] == "annotated"
    assert rows["prereg-v3"]["recorded_provenance"]["recorded_commit_object_in_this_clone"] is False

    # editing a frozen text after the tag is caught where the tag exists ...
    (root / "PRE-REGISTRATION.md").write_text("edited\n")
    _git(root, "commit", "-qam", "edit frozen text")
    assert _statuses(root)["prereg-v1"] == "tag_present_text_differs"
    # ... and where it does not, through the recorded hashes
    (root / "PRE-REGISTRATION-V3.md").write_text("edited\n")
    _git(root, "commit", "-qam", "edit v3")
    assert _statuses(root)["prereg-v3"] == "tag_absent_record_mismatch"


def test_audit_design_drift_and_disjoint_history(tmp_path):
    root = _toy(tmp_path)
    _record(root)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "record")
    _git(root, "tag", "prereg-v2")
    # an orphan history that carries the same frozen text, like a snapshot branch
    _git(root, "checkout", "-q", "--orphan", "snap")
    _git(root, "commit", "-q", "-m", "snapshot")
    rows = {r["tag"]: r for r in G.audit_tags(root)["tags"]}
    assert rows["prereg-v2"]["status"] == "tag_present_outside_history"
    assert rows["prereg-v2"]["frozen_text_identical_to_tag"] is True
    assert rows["prereg-v2"]["ancestor_of_head"] is False
    block = G.render_block(G.audit_tags(root))
    assert "dates a different history" in block and "tag ABSENT" in block

    d = root / "results/v22/design/smoke.json"
    body = json.loads(d.read_text())
    body["worlds"] = [1, 2, 3]  # embedded digest left stale
    d.write_text(json.dumps(body))
    assert _statuses(root)["prereg-v3"] == "tag_absent_record_mismatch"


# ------------------------------------------------------------------ exporter
def _export_repo(tmp_path: Path) -> Path:
    root = _toy(tmp_path)
    (root / "src").mkdir()
    (root / "src/a.py").write_text("print('a')\n")
    (root / "paper").mkdir()
    (root / "paper/malha.pdf").write_bytes(b"%PDF-1.4 built")
    (root / "results/v22/vlm_ocr_shards/cache/x").mkdir(parents=True)
    (root / "results/v22/vlm_ocr_shards/cache/x/t.json").write_text("{}")
    (root / "run.sh").write_text("#!/bin/sh\n")
    (root / "run.sh").chmod(0o755)
    (root / ".gitignore").write_text(".env\ndist/\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "content")
    return root


def _names(tarball: Path) -> set[str]:
    with tarfile.open(tarball) as tar:
        return {m.name.split("/", 1)[1] for m in tar}


def test_export_reads_the_commit_not_the_working_directory(tmp_path):
    root = _export_repo(tmp_path)
    # none of these are committed; none may be archived
    (root / ".env").write_text("X_API_" + "KEY=" + FAKE["openai_style_sk/proj"] + "\n")
    (root / "docs/private").mkdir(parents=True)
    (root / "docs/private/notes.md").write_text("private\n")
    (root / "src/untracked.py").write_text("x = 1\n")
    (root / "src/a.py").write_text("print('uncommitted edit')\n")
    out = tmp_path / "out"
    assert X.main(["--out", str(out)], root=root) == 0
    tarball = next(out.glob("*.tar.gz"))
    names = _names(tarball)
    assert {"src/a.py", "run.sh", "PRE-REGISTRATION-V3.md", X.MANIFEST_NAME} <= names
    assert not names & {".env", "docs/private/notes.md", "src/untracked.py"}
    assert "paper/malha.pdf" not in names
    assert "results/v22/vlm_ocr_shards/cache/x/t.json" not in names
    with tarfile.open(tarball) as tar:
        prefix = tar.getnames()[0].split("/")[0]
        assert tar.extractfile(f"{prefix}/src/a.py").read() == b"print('a')\n"
        assert tar.getmember(f"{prefix}/run.sh").mode == 0o755
        manifest = json.loads(tar.extractfile(f"{prefix}/{X.MANIFEST_NAME}").read())
    assert manifest["commit"] == _git(root, "rev-parse", "HEAD")
    excluded = {e["path"]: e for e in manifest["excluded_files"]}
    assert excluded["paper/malha.pdf"]["rule"] == "built_pdf"
    assert excluded["paper/malha.pdf"]["sha256"] == X.sha256(b"%PDF-1.4 built")
    assert manifest["excluded"]["by_rule"]["transcript_cache"]["files"] == 1
    tags = {t["tag"]: t for t in manifest["tags_as_observed_at_export"]}
    assert tags["prereg-v3"]["present_in_this_clone"] is False
    assert json.loads(next(out.glob("*.manifest.json")).read_text()) == manifest
    recorded = next(out.glob("*.sha256")).read_text().split()[0]
    assert recorded == X.sha256(tarball.read_bytes())


def test_export_is_byte_deterministic_and_full_profile_keeps_everything(tmp_path):
    root = _export_repo(tmp_path)
    a, b, full = tmp_path / "a", tmp_path / "b", tmp_path / "full"
    assert X.main(["--out", str(a)], root=root) == 0
    assert X.main(["--out", str(b)], root=root) == 0
    ta, tb = next(a.glob("*.tar.gz")), next(b.glob("*.tar.gz"))
    assert ta.read_bytes() == tb.read_bytes()
    assert X.main(["--out", str(full), "--profile", "full"], root=root) == 0
    names = _names(next(full.glob("*.tar.gz")))
    tracked = set(_git(root, "ls-files").splitlines())
    assert names == tracked | {X.MANIFEST_NAME}


def test_export_refuses_a_commit_that_holds_a_key(tmp_path, capsys):
    root = _export_repo(tmp_path)
    secret = FAKE["github_token"]
    (root / "src/conf.py").write_text(f'TOKEN = "{secret}"\n')
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "oops")
    out = tmp_path / "out"
    assert X.main(["--out", str(out)], root=root) == 1
    assert not out.exists()
    printed = capsys.readouterr().out
    assert "src/conf.py:1" in printed and secret not in printed
    # the previous commit is still exportable by revision
    assert X.main(["--out", str(out), "--rev", "HEAD~1"], root=root) == 0


def test_export_check_writes_nothing(tmp_path):
    root = _export_repo(tmp_path)
    out = tmp_path / "out"
    assert X.main(["--out", str(out), "--check"], root=root) == 0
    assert not out.exists()


def test_slim_plan_of_this_repo_keeps_frozen_and_registered_inputs():
    p = X.plan("HEAD", "slim")
    kept = {f["path"] for f in p["included"]}
    dropped = {f["path"] for f in p["excluded"]}
    for must in ("PRE-REGISTRATION.md", "PRE-REGISTRATION-V2.md", "PRE-REGISTRATION-V3.md",
                 "CONTRACTS.md", "taxonomy.json", "docs/DECISIONS.md", "LICENSE",
                 "results/v22/prereg_v3_provenance.json", "results/v22/prereg_v3_contrasts.json",
                 "results/v22/episodes_v22.jsonl", "results/v22/registered_analysis.json",
                 "paper/malha.tex"):
        assert must in kept, must
    assert not any(p.startswith(("src/", "tests/", "scripts/", "results/v22/design/"))
                   for p in dropped)
    assert kept.isdisjoint(dropped)
    assert len(kept) + len(dropped) == len(X.tree_files(p["commit"]))


def test_frozen_gate(tmp_path, capsys):
    root = _toy(tmp_path)
    (root / "taxonomy.json").write_text("{}\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "tag", "base")

    def run(base: str, sealed: bool = False, require: bool = False) -> int:
        import argparse
        return G.cmd_frozen(argparse.Namespace(base=base, sealed=sealed, require_base=require), root)

    assert run("base", sealed=True) == 0
    assert "SKIPPED" not in capsys.readouterr().out
    assert run("no-such-ref") == 0
    assert "SKIPPED" in capsys.readouterr().out
    assert run("no-such-ref", require=True) == 1
    (root / "taxonomy.json").write_text('{"x": 1}\n')
    assert run("base") == 1                                    # uncommitted
    _git(root, "commit", "-qam", "touch frozen")
    assert run("base") == 1                                    # committed
    assert "CHANGED since base: taxonomy.json" in capsys.readouterr().out
