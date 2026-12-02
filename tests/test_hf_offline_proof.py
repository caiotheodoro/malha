"""D114: what is shown about the Hugging Face release without a credential. The
comparison, the independent audit and the stale-state rows are run here on a
fixture; the committed receipt must hold and its rows must be the ones this
checkout gives."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hf_offline_proof as op

hf = op.hf


@pytest.fixture(scope="module")
def fixture(tmp_path_factory):
    work = tmp_path_factory.mktemp("offline-proof")
    return work, op.make_fixture(work / "fixture")


@pytest.fixture(scope="module")
def rows(tmp_path_factory):
    return op.attack_rows(tmp_path_factory.mktemp("attacks"))[0]


def copy(src: str, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


def test_compare_tells_identical_from_gzip_only_from_content(fixture, tmp_path, monkeypatch):
    _, fix = fixture
    a = Path(fix["folder_a"])
    assert op.compare(a, copy(fix["folder_a"], tmp_path / "same"))["verdict"] == "identical"
    monkeypatch.setattr(hf.br, "GZIP_LEVEL", 1)
    hf.build(fix["a"], tmp_path / "gz", repo=Path(fix["repo"]))
    monkeypatch.undo()
    r = op.compare(a, tmp_path / "gz")
    assert r["verdict"] == "gzip_only" and r["n_differing"] > 0
    assert not r["differing_not_declared_gzip_dependent"] and r["commit_invariant_equal"]
    assert not r["archives_whose_tar_stream_differs"]
    r = op.compare(a, Path(fix["folder_b"]))
    assert r["verdict"] == "content_differs" and r["differing_not_declared_gzip_dependent"]
    extra = copy(fix["folder_a"], tmp_path / "extra")
    (extra / "v2.2/left.txt").write_text("x\n")
    r = op.compare(a, extra)
    assert (r["verdict"], r["only_in_second"]) == ("content_differs", ["v2.2/left.txt"])
    # against an index: only the four root files, and the same three verdicts
    index = tmp_path / "index"
    index.mkdir()
    for n in hf.INDEX_FILES:
        shutil.copyfile(a / n, index / n)
    assert op.compare(a, index) | {"scope": 0} == op.compare(a, index) | {"scope": 0}
    assert (op.compare(a, index)["verdict"], op.compare(a, index)["n_compared"]) == ("identical", 4)
    assert op.compare(tmp_path / "gz", index)["verdict"] == "gzip_only"
    assert op.compare(Path(fix["folder_b"]), index)["verdict"] == "content_differs"
    assert [op.main(["compare", str(a), str(x)]) for x in (index, tmp_path / "gz", extra)] == [0, 1, 2]


def test_audit_accepts_the_build_and_shares_no_verdict_with_verify(fixture, tmp_path):
    _, fix = fixture
    repo = Path(fix["repo"])
    r = op.audit(Path(fix["folder_a"]), repo)
    assert r["ok"] and r["n_failed"] == 0 and r["compared_with_git"] and r["commit"] == fix["a"]
    alone = op.audit(Path(fix["folder_a"]), None)
    assert alone["ok"] and not alone["compared_with_git"] and alone["n_checks"] < r["n_checks"]
    assert [c["check"] for c in alone["checks"] if c.get("skipped")]

    def failed(d: Path) -> set[str]:
        return {c["check"] for c in op.audit(d, repo)["checks"] if not c["ok"]}

    # a loose file changed and every index of the folder rewritten to agree with it: the
    # folder is consistent with itself, and the audit still finds it against git
    forged = copy(fix["folder_a"], tmp_path / "forged")
    rel = "v2.2/results/v22/episodes_frontier.jsonl"
    (forged / rel).write_text('{"arm": "g"}\n')
    sums = "".join(f"{op.sha256((forged / p).read_bytes())}  {p}\n"
                   for p in sorted(op.listing(forged), key=str.encode) if p != "SHA256SUMS")
    (forged / "SHA256SUMS").write_text(sums)
    bad = failed(forged)
    assert "every loose copy is the git blob of its path at the source commit" in bad
    assert "every loose copy equals the bundle member of the same path" in bad
    assert "coreutils sha256sum accepts SHA256SUMS" not in bad
    # D121: the same lines in another order, and the same manifest with its keys in another
    # order: every checksum still verifies, and the audit says the order is not the build's
    shuffled = copy(fix["folder_a"], tmp_path / "shuffled")
    lines = (shuffled / "SHA256SUMS").read_text().splitlines()
    (shuffled / "SHA256SUMS").write_text("\n".join(reversed(lines)) + "\n")
    bad = failed(shuffled)
    assert "SHA256SUMS and FILES.sha256 are in byte order of path and name no path twice" in bad
    assert "coreutils sha256sum accepts SHA256SUMS" not in bad
    inner = shuffled / "v2.2/release/SHA256SUMS"
    assert not any("release/SHA256SUMS names" in c for c in bad)
    inner.write_text("\n".join(reversed(inner.read_text().splitlines())) + "\n")
    assert any("release/SHA256SUMS names" in c for c in failed(shuffled))
    rekeyed = copy(fix["folder_a"], tmp_path / "rekeyed")
    doc = json.loads((rekeyed / "VERSIONS.json").read_text())
    (rekeyed / "VERSIONS.json").write_text(
        json.dumps(dict(reversed(doc.items())), indent=1, ensure_ascii=False) + "\n")
    assert "the JSON index files are their own sorted-key serialisation, byte for byte" \
        in failed(rekeyed)
    # a folder that names another commit than the one its bundles hold
    renamed = copy(fix["folder_a"], tmp_path / "renamed")
    m = json.loads((renamed / "MANIFEST.json").read_text())
    m["source"]["commit"] = fix["b"]
    (renamed / "MANIFEST.json").write_text(json.dumps(m))
    assert "the bundles hold the tree of the source commit, blob for blob and mode for mode" \
        in failed(renamed)
    # one byte, one stray file, one stale build description
    for name, change in (("byte", lambda d: (d / "VERSIONS.json").write_text("{}\n")),
                         ("stray", lambda d: (d / "v2.1.txt").write_text("x\n")),
                         ("meta", lambda d: (d / "v2.2/release/BUILDINFO.json").write_text("{}\n"))):
        d = copy(fix["folder_a"], tmp_path / name)
        change(d)
        assert failed(d), name
    assert op.main(["audit", fix["folder_a"], "--no-git"]) == 0
    assert op.main(["audit", str(forged), "--no-git"]) == 1


def test_every_attack_row_is_observed_as_expected_and_the_residual_is_listed(rows):
    assert [r["name"] for r in rows] == [a[0] for a in op.ATTACKS]
    assert {r["name"]: op.row_problems(r) for r in rows if op.row_problems(r)} == {}
    s = op.summarise(rows)
    assert s["all_hold"] and s["rows_with_the_marked_token"] == 0
    assert set(s["by_class"]) == set(op.CLASSES) and all(s["by_class"].values())
    # D121: the two rows D114 left open are refused before a write, and the residual list
    # is the two states the new checks cannot tell apart
    by = {r["name"]: r for r in rows}
    for name in ("stale_v21_tag", "truncated_listing", "info_without_file_list",
                 "head_moves_during_read"):
        assert by[name]["class"] == "caught_before_write"
        assert by[name]["observed"]["cli_calls"] == [] and not by[name]["observed"]["hub_changed"]
    assert s["not_caught"] == ["listing_short_in_both_reads", "v21_tag_made_after_the_head_moved"]


def test_dry_runs_send_only_unauthenticated_reads_and_start_no_cli(rows):
    by = {r["name"]: r for r in rows}
    off = by["offline_dry_run"]["observed"]
    assert off["requests"]["n"] == 0 and off["sockets_opened_by_this_process"] == 0
    assert off["programs_started"] == [] and off["cli_calls"] == []
    assert [Path(f).name for f in off["files_written_by_this_process"]] == [
        "UPLOAD_PLAN.json", "UPLOAD_PLAN.md"]
    on = by["online_dry_run"]["observed"]
    assert on["requests"]["methods"] == ["GET"] and on["requests"]["with_authorization"] == 0
    assert on["requests"]["with_body"] == 0 and on["tree_pages"] > 1 and on["listing_complete"]
    assert not by["offline_syntax_check"]["observed"]["token_in_syntax_env"]
    # nothing that is refused before a write reaches the stand-in CLI beyond `auth whoami`
    for r in rows:
        if r["class"] == "caught_before_write" and "cli_calls" in r["observed"]:
            assert r["observed"]["cli_calls"] in ([], ["auth"]), r["name"]
            assert r["observed"].get("hub_changed", False) is False, r["name"]
    # nothing that wrote and failed leaves a receipt that says uploaded for that run
    assert by["race_inside_execute"]["observed"]["receipt"]["uploaded"] is False
    assert by["upload_does_nothing"]["observed"]["receipt"] is None


def test_a_row_that_does_not_hold_or_leaks_the_token_is_a_problem(rows):
    r = json.loads(json.dumps(rows[0]))
    assert op.row_problems(r) == []
    assert "not the expected one" in " ".join(op.row_problems(
        {**r, "observed": {**r["observed"], "exits": [1]}}))
    assert "marked token" in " ".join(op.row_problems({**r, "marked_token_in_output_or_files": True}))
    assert "`holds`" in " ".join(op.row_problems({**r, "holds": False}))
    assert "unknown class" in " ".join(op.row_problems({**r, "class": "fine"}))


def test_committed_receipt_holds_and_its_rows_are_the_ones_this_checkout_gives(rows):
    receipt, note = ROOT / op.RECEIPT, ROOT / op.NOTE
    assert op.check(receipt, note, rows) == []
    r = json.loads(receipt.read_text())
    assert r["uploaded"] is False and r["package"]["audit"]["compared_with_git"]
    assert r["package"]["rebuild_elsewhere"]["verdict"] == "identical"
    assert r["package"]["against_the_committed_index"]["verdict"] == "identical"
    assert str(ROOT) not in receipt.read_text() and "/home/" not in receipt.read_text()
    assert op.MARK not in receipt.read_text() + note.read_text()


def test_check_refuses_a_forged_receipt_stale_builders_and_a_dropped_residual(rows, tmp_path,
                                                                             monkeypatch):
    r = json.loads((ROOT / op.RECEIPT).read_text())
    note = tmp_path / "note.md"

    def problems(change) -> str:
        x = json.loads(json.dumps(r))
        change(x)
        (tmp_path / "r.json").write_bytes(op.dumps(x))
        note.write_text(op.render(x))
        return " | ".join(op.check(tmp_path / "r.json", note))

    assert problems(lambda x: None) == ""
    assert "nothing was uploaded" in problems(lambda x: x.update(uploaded=True))
    assert "summary is not" in problems(
        lambda x: x["attacks"]["summary"].update(n_rows_that_hold=0))
    assert "not the expected one" in problems(
        lambda x: x["attacks"]["rows"][0]["observed"].update(exits=[1]))
    assert "class or expectation is not the script's" in problems(
        lambda x: x["attacks"]["rows"][-1].update(**{"class": "caught_before_write"}))
    assert "not the script's attack list" in problems(lambda x: x["attacks"]["rows"].pop())
    assert "independent audit of the folder" in problems(
        lambda x: x["package"]["audit"]["checks"][0].update(ok=False))
    assert "rebuild_elsewhere: not identical" in problems(
        lambda x: x["package"]["rebuild_elsewhere"].update(verdict="gzip_only"))
    assert "dry-run replay" in problems(
        lambda x: x["package"]["dry_run_replay"]["requests"].update(with_authorization=1))
    assert "builder scripts changed" in problems(
        lambda x: x["builders_sha256"].update({op.BUILDERS[1]: "0" * 64}))
    assert "fresh run of the attack rows differs" in " | ".join(op.check(
        ROOT / op.RECEIPT, ROOT / op.NOTE, [{**rows[0], "holds": False}, *rows[1:]]))
    note.write_text("edited\n")
    assert "is not what the receipt renders to" in " | ".join(op.check(ROOT / op.RECEIPT, note))


def test_makefile_has_the_targets_and_the_proof_cannot_upload():
    mk = (ROOT / "Makefile").read_text()
    for target in ("hf-offline-proof:", "hf-offline-proof-check:"):
        assert target in mk
    src = (ROOT / "scripts/hf_offline_proof.py").read_text()
    # the only upload call is the builder's, through the stand-in CLI and the modelled hub
    assert "hf.HF_CLI = str(c.cli)" in src and "install_opener" in src
    assert "huggingface_hub" not in src and "cmd_publish" not in src


def test_operator_steps_name_the_directory_the_plan_downloads_to():
    """D121: the note said dist/hf-roundtrip; the plan's last step, run from the built
    folder, downloads to dist/hf/hf-roundtrip. The path is derived, and the Makefile's
    default output folder is the one the steps name."""
    mk = (ROOT / "Makefile").read_text()
    assert f"HF_OUT ?= {op.BUILT_DIR}" in mk
    assert op.ROUNDTRIP_DIR == "dist/hf/hf-roundtrip"
    assert (Path(op.BUILT_DIR) / hf.ROUNDTRIP).resolve() == Path(op.ROUNDTRIP_DIR).resolve()
    note = (ROOT / op.NOTE).read_text()
    assert f"audit {op.ROUNDTRIP_DIR} --no-git" in note and "dist/hf-roundtrip" not in note
    assert "make hf-remote-compare" in note and "HF_PUBLISH_FLAGS=--dry-run" in note
