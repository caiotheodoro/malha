"""D088: the Hugging Face folder across gzip implementations. The measurement
runs here on a small repository with every compressor this machine has; the
committed receipt is the same measurement on the commit the index names."""
from __future__ import annotations

import copy
import gzip
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_hf_artifacts as hf
import hf_cross_gzip as cg
from test_hf_artifacts import EXTRA
from test_release_packaging import make_repo

STDLIB_OTHERS = {"stdlib-level-1", "stdlib-stored", "stdlib-huffman-only"}


@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cross_gzip")
    # incompressible-looking and repetitive content, so that levels and
    # implementations have something to disagree about
    extra = dict(EXTRA) | {"results/v22/rows.jsonl": "".join(
        json.dumps({"seed": i, "arm": f"arm_{i % 7}", "loss": (i * 2654435761) % 100003}) + "\n"
        for i in range(4000))}
    repo = make_repo(tmp, extra)
    return repo, tmp, cg.measure("HEAD", tmp / "work", repo=repo, jobs=2)  # forked workers


def test_every_available_compressor_leaves_the_commit_determined_part(measured):
    _, tmp, r = measured
    assert r["builds"][0]["name"] == cg.REFERENCE
    names = {b["name"] for b in r["builds"]}
    assert STDLIB_OTHERS < names
    assert names | {a["name"] for a in r["not_measured"]} == {c[0] for c in cg.COMPRESSORS}
    for b in r["builds"]:
        assert cg.row_holds(b) == [], b["name"]
        assert b["commit_invariant_sha256"] == r["commit_determined"]["commit_invariant_sha256"]
    by = {b["name"]: b for b in r["builds"]}
    for n in STDLIB_OTHERS:  # these must be real differences, or the test measures nothing
        assert by[n]["n_archives_differing"] > 0
        assert set(by[n]["files_differing"]) <= set(r["commit_determined"]["compressor_dependent_files"])
        assert {"MANIFEST.json", "README.md", "SHA256SUMS"} < set(by[n]["files_differing"])
        assert by[n]["index_comparison_with_reference"] == "gzip_only"
        assert set(by[n]["release_json_fields_differing"]) <= set(cg.RELEASE_GZIP_FIELDS)
        assert by[n]["release_json_fields_differing"]
    assert by[cg.REFERENCE]["files_differing"] == []
    assert r["summary"]["statement_holds_on_every_build"]
    assert r["summary"]["n_builds_with_other_archive_bytes"] >= len(STDLIB_OTHERS)
    assert not (tmp / "work" / cg.REFERENCE).exists()  # scratch folders are removed


def test_receipt_holds_no_machine_path_and_check_accepts_it(measured, tmp_path):
    repo, tmp, r = measured
    text = cg.dumps(r).decode()
    assert str(tmp) not in text and str(ROOT) not in text and str(repo) not in text
    receipt, note = tmp_path / "r.json", tmp_path / "r.md"
    receipt.write_bytes(cg.dumps(r))
    note.write_text(cg.render(r))
    assert cg.check(receipt, note) == []
    note.write_text(cg.render(r).replace("equal", "equal ", 1))
    assert any("renders" in p for p in cg.check(receipt, note))


def test_a_gzip_dependent_value_in_an_undeclared_file_is_caught(measured, tmp_path, monkeypatch):
    """The defect D079 removed, re-introduced: a file outside the declared list
    that follows the archive bytes. `verify` accepts such a folder (it is
    self-consistent); the cross-gzip row does not."""
    repo, _, _ = measured
    real = hf.render_versions
    monkeypatch.setattr(hf, "render_versions", lambda m: real(m) | {
        "archive_bytes": m["release"]["archive_bytes"]})
    r = cg.measure("HEAD", tmp_path / "work", repo=repo, only={"stdlib-level-1"})
    row = r["builds"][1]
    assert {a["reason"] for a in r["not_measured"]} <= {"not selected for this run",
                                                        "not on this machine"}
    assert row["verify_problems"] == []
    assert "VERSIONS.json" in row["files_differing"]
    assert any("outside the declared gzip-dependent list" in p for p in cg.row_holds(row))
    assert not r["summary"]["statement_holds_on_every_build"]
    receipt, note = tmp_path / "r.json", tmp_path / "r.md"
    receipt.write_bytes(cg.dumps(r))
    note.write_text(cg.render(r))
    assert any("outside the declared gzip-dependent list" in p for p in cg.check(receipt, note))


def _lossy(raw: bytes) -> bytes:
    return gzip.compress(raw[:-1] + bytes([raw[-1] ^ 1]), mtime=0)


def _stamped(raw: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=1, filename="") as gz:
        gz.write(raw)
    return buf.getvalue()


@pytest.mark.parametrize("compress", [_lossy, _stamped])
def test_a_compressor_that_changes_the_stream_or_stamps_the_header_stops_the_build(
        measured, tmp_path, compress):
    repo, _, _ = measured
    bad = ("bad", "a compressor that is not one", lambda: {"x": "y"}, compress)
    with pytest.raises(SystemExit, match="bundles do not verify"):
        cg.measure("HEAD", tmp_path / "work", repo=repo, extra=[bad], only={"bad"})
    assert hf.br.gz_bytes.__name__ == "gz_bytes"  # the release call is restored


MUTATIONS = [
    ("verify_problems", ["x: sha256 differs"], "verify refused"),
    ("tar_sha256_equal_to_reference", False, "tar digest"),
    ("gzip_program_decompresses_to_tar_sha256", False, "gzip program"),
    ("commit_invariant_equal_to_reference", False, "commit_invariant_sha256 differs"),
    ("files_differing", lambda row: row["files_differing"] + ["VERSIONS.json"],
     "outside the declared gzip-dependent list"),
    ("files_differing", lambda row: [p for p in row["files_differing"] if p != "README.md"],
     "did not move with the archives"),
    ("files_differing", lambda row: [p for p in row["files_differing"] if not p.endswith(".tar.gz")],
     "not the archives listed"),
    ("n_archives_differing", 0, "did not move with the archives"),
    ("release_json_fields_differing", ["source.commit"], "outside the declared gzip fields"),
    ("index_comparison_with_reference", "commit_content", "expected gzip_only"),
    ("index_comparison_with_reference", "identical", "expected gzip_only"),
]


@pytest.mark.parametrize("field,value,match", MUTATIONS)
def test_each_recorded_failure_fails_the_row_and_the_check(measured, tmp_path, field, value, match):
    _, _, r = measured
    r = copy.deepcopy(r)
    row = next(b for b in r["builds"] if b["name"] == "stdlib-level-1")
    assert cg.row_holds(row) == []
    row[field] = value(row) if callable(value) else value
    assert any(match in p for p in cg.row_holds(row))
    r["summary"] = cg.summarise(r["builds"])
    receipt, note = tmp_path / "r.json", tmp_path / "r.md"
    receipt.write_bytes(cg.dumps(r))
    note.write_text(cg.render(r))
    assert any(match in p for p in cg.check(receipt, note))


def test_check_refuses_a_forged_summary_stale_builders_and_an_empty_measurement(measured, tmp_path):
    _, _, good = measured
    receipt, note = tmp_path / "r.json", tmp_path / "r.md"

    def problems(r):
        receipt.write_bytes(cg.dumps(r))
        note.write_text(cg.render(r))
        return cg.check(receipt, note)

    r = copy.deepcopy(good)
    r["summary"]["n_builds_with_other_archive_bytes"] += 1
    assert any("summary" in p for p in problems(r))
    r = copy.deepcopy(good)
    r["builders_sha256"]["scripts/build_hf_artifacts.py"] = "0" * 64
    assert any("builder scripts changed" in p for p in problems(r))
    r = copy.deepcopy(good)
    r["builds"] = r["builds"][:1]
    r["summary"] = cg.summarise(r["builds"])
    assert any("nothing was measured" in p for p in problems(r))
    r = copy.deepcopy(good)
    r["builds"][1]["commit_invariant_sha256"] = "0" * 64
    assert any("commit-determined values differ" in p for p in problems(r))
    r = copy.deepcopy(good)
    r["builds"][1]["text_files"]["README.md"]["digits_and_digests_only"] = False
    r["summary"] = cg.summarise(r["builds"])
    assert any("more than digits and digests" in p for p in problems(r))


def test_diff_helpers_tell_a_number_from_a_word():
    a = b"| a.tar.gz | 12,345 | " + b"a" * 64 + b" | bundle |\nsame\n"
    b = b"| a.tar.gz | 9,876 | " + b"b" * 64 + b" | bundle |\nsame\n"
    assert cg.text_diff(a, b) == {"lines_differing": 1, "digits_and_digests_only": True}
    assert not cg.text_diff(a, b.replace(b"bundle", b"other"))["digits_and_digests_only"]
    assert not cg.text_diff(a, b + b"more\n")["digits_and_digests_only"]
    x = {"bundles": [{"bytes": 1, "name": "s"}, {"bytes": 2, "name": "t"}], "source": {"commit": "c"}}
    y = {"bundles": [{"bytes": 3, "name": "s"}, {"bytes": 2, "name": "u"}], "source": {"commit": "c"}}
    assert cg.json_diff_paths(x, y) == {"bundles[].bytes", "bundles[].name"}
    assert cg.json_diff_paths(x, x | {"extra": 1}) == {"extra"}
    assert cg.json_diff_paths(x, x | {"bundles": x["bundles"][:1]}) == {"bundles"}


def test_committed_receipt_holds_and_measured_another_implementation():
    receipt, note = ROOT / cg.RECEIPT, ROOT / cg.NOTE
    assert cg.check(receipt, note) == []
    r = json.loads(receipt.read_text())
    by = {b["name"]: b for b in r["builds"]}
    assert "stdlib-level-1" in by
    # at least one compressor that is not the standard library's zlib wrote other bytes
    assert any(b["n_archives_differing"] for n, b in by.items()
               if n not in STDLIB_OTHERS | {cg.REFERENCE})
    ci = r["committed_index_when_measured"]
    assert ci["same_commit"] and ci["commit_invariant_equal"]
    text = receipt.read_text() + note.read_text()
    assert "/home/" not in text and "/tmp/" not in text
