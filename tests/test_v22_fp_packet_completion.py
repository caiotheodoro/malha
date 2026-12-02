"""D144: the blinded packet completed on the machine side. The answer sheet's schema against
the intake check, the order of the items, the redaction's consistency, a scan image's bytes
and the one-file archive. Every sheet here is a placeholder in a temporary directory; no
test judges a claim and the repository holds no reviewer's file."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import tarfile
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


K = _load("fp_packet_completion")
P = _load("fp_protocol")
C = _load("check_v22_fp_verdicts")
M = _load("fp_machine_dry_run")


@pytest.fixture(scope="module")
def built():
    return K.offline_files()


def _png(extra: bytes = b"") -> bytes:
    ihdr = (1).to_bytes(4, "big") * 2 + bytes([8, 0, 0, 0, 0])
    return (K.PNG_SIG + K._png_chunk(b"IHDR", ihdr)
            + K._png_chunk(b"IDAT", zlib.compress(b"\0\0")) + extra + K._png_chunk(b"IEND", b""))


# ---------------------------------------------------------------- the committed files
def test_the_committed_offline_files_are_what_the_script_produces(built):
    files, rec = built
    assert rec["ok"] and K.offline_ok(rec)
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel


def test_no_committed_file_holds_an_item_id_a_sheet_name_or_a_code():
    assert K.leaks() == []
    ids = C.issued_sheets()["primary"]["order"]
    for p in (REPO / K.OUT_DIR).iterdir():
        assert not any(i in p.read_text() for i in ids), p.name


def test_the_verdict_directory_still_holds_no_sheet():
    assert sorted(p.name for p in C.VERDICTS.iterdir()) == ["README.md"]


def test_no_instrument_or_issued_file_moved():
    man = json.loads((REPO / P.MANIFEST).read_text())
    assert man["protocol_sha256"] == P.protocol_sha256()
    assert P.pin_problems(json.loads((REPO / P.PIN).read_text())) == []
    assert K.SCRIPT not in P.INSTRUMENT_FILES


# ---------------------------------------------------------------- the answer sheet
def test_the_schema_is_built_from_the_checkers_constants():
    s = K.answer_sheet_schema()
    assert s["properties"]["columns"]["const"] == C.SHEET_COLUMNS
    assert s["$defs"]["attestation"]["required"] == C.ATTEST_KEYS
    for code in C.CODES:
        assert code in s["$defs"]["row_judged"]["properties"]["verdict"]["pattern"]
    assert json.loads((REPO / K.SHEET_SCHEMA).read_text()) == s


def test_every_defect_is_refused_by_the_schema_and_by_the_intake_check(built):
    a = built[1]["answer_sheet"]
    assert sorted(a["sheets"]) == sorted(C.SHEETS)
    for s in a["sheets"].values():
        assert all(x["schema_accepts"] and x["intake_check_accepts"] for x in s["accepted"])
        assert s["n_defects"] == len(K._sheet_defects()) >= 20
        assert all(d["schema_refuses"] and d["intake_check_refuses"] for d in s["defects"])


def test_a_placeholder_sheet_passes_elsewhere_and_is_refused_in_the_verdict_directory(
        tmp_path, monkeypatch):
    p, _att = K._placeholder(tmp_path, "reliability")
    assert K.sheet_problems(p) == []
    assert all(K.LABEL in line for line in p.read_text().splitlines()[1:] if line.strip())
    monkeypatch.setattr(C, "VERDICTS", tmp_path)
    assert any("dry-run" in e for e in K.sheet_problems(p))


def test_the_schema_reader_refuses_a_keyword_it_does_not_implement():
    with pytest.raises(ValueError):
        K.schema_errors("x", {"minLength": 3}, {})
    s = K.answer_sheet_schema()
    row = dict.fromkeys(C.SHEET_COLUMNS, "")
    assert K.schema_errors(row, s["$defs"]["row"], s) == []
    assert K.schema_errors({**row, "verdict": "plausible"}, s["$defs"]["row"], s)
    assert K.schema_errors({**row, "origin": ""}, s["$defs"]["row"], s)


def test_an_offline_record_with_an_unrefused_defect_does_not_pass(built):
    rec = json.loads(json.dumps(built[1]))
    assert K.offline_ok(rec)
    rec["answer_sheet"]["sheets"]["primary"]["n_defects_refused_by_both"] -= 1
    assert not K.offline_ok(rec)
    rec = json.loads(json.dumps(built[1]))
    rec["order"]["structure"]["no_item_twice"] = False
    assert not K.offline_ok(rec)
    rec = json.loads(json.dumps(built[1]))
    rec["redaction"]["controls"][0]["detected"] = False
    assert not K.offline_ok(rec)


# ---------------------------------------------------------------- the order
def test_the_order_is_the_hash_rank_and_the_p_values_are_not_a_gate(built):
    o = built[1]["order"]
    assert all(o["structure"].values()) and all(c["detected"] for c in o["structure_controls"])
    cols = {x["column"] for x in o["association_of_position_with_a_column"]}
    assert cols == set(K.ISSUED_COLS) | set(K.KEY_COLS)
    assert "not gated" in o["p_values_are"]
    for x in o["association_of_position_with_a_column"]:
        if x["p"] is not None:
            assert 0 < x["p"] <= 1 and x["control_detected"]


def test_the_association_statistic_sees_a_sorted_order_and_not_a_shuffled_one():
    vals = ["a"] * 30 + ["b"] * 30
    assert K.association(list(range(1, 61)), vals, False)["p"] < 0.01
    mixed = [p + 1 for p in K._perm(60, 10 ** 6)]
    assert K.association(mixed, vals, False)["p"] > 0.01
    assert K.association(list(range(1, 61)), ["a"] * 60, False)["p"] is None
    assert sorted(K._perm(50, 3)) == list(range(50)) and K._perm(50, 3) != K._perm(50, 4)


# ---------------------------------------------------------------- images and text
def test_a_scan_image_with_metadata_a_name_a_path_or_a_bad_checksum_is_reported():
    toks = ["some_arm+model"]
    assert K.png_report(_png(), toks)["problems"] == []
    assert "a text, time or EXIF chunk" in K.png_report(
        K.png_with_text(_png(), b"anything"), toks)["problems"]
    assert "an arm or model name in the bytes" in K.png_report(
        K.png_with_text(_png(), b"some_arm+model"), toks)["problems"]
    assert "a local path in the bytes" in K.png_report(
        K.png_with_text(_png(), b"/home/someone/x"), toks)["problems"]
    bad = bytearray(_png())
    bad[bad.index(b"IDAT") + 8] ^= 1
    assert "a chunk checksum is wrong" in K.png_report(bytes(bad), toks)["problems"]
    assert "bytes after the end of the image" in K.png_report(_png() + b"x", toks)["problems"]
    assert "a chunk type outside the allowed list" in K.png_report(
        _png(K._png_chunk(b"prVt", b"x")), toks)["problems"]
    assert K.png_report(b"GIF89a", toks)["problems"] == ["not a PNG"]


def test_a_text_with_a_wrapper_a_key_value_or_a_local_path_is_reported():
    vals = K.key_values()
    assert vals and K.text_report("a claim about an invoice", vals, []) == []
    assert K.text_report(f"x {vals[0]} y", vals, []) == ["a value of the key"]
    assert K.text_report("see /home/someone/pool", vals, []) == ["a local path"]
    assert K.text_report("MALHA-X1 says", vals, []) == ["a wrapper word"]


# ---------------------------------------------------------------- the archive
def test_the_archive_depends_on_names_and_bytes_only(tmp_path):
    import os
    a, b = tmp_path / "a", tmp_path / "b"
    for d, names in ((a, ["x.html", "scans/w/1.png"]), (b, ["scans/w/1.png", "x.html"])):
        for n in names:
            (d / n).parent.mkdir(parents=True, exist_ok=True)
            (d / n).write_bytes(n.encode())
    os.utime(b / "x.html", (10 ** 9, 10 ** 9))
    ra, rb = K.write_archive(a, tmp_path / "a.tar"), K.write_archive(b, tmp_path / "b.tar")
    assert ra == rb and ra["n_members"] == 2
    (b / "x.html").write_bytes(b"other")
    assert K.write_archive(b, tmp_path / "c.tar")["sha256"] != ra["sha256"]


def test_unpack_refuses_an_escaping_member_a_link_a_wrong_hash_and_a_packet_that_is_not_one(
        tmp_path):
    def refused(name, data, **kw):
        (tmp_path / name).write_bytes(data)
        r = K.unpack_archive("first", tmp_path / name, tmp_path / (name + "_out"), **kw)
        return not r["ok"], r["refused"]

    assert refused("esc.tar", K._tar_with("packet/../../escaped")) == (
        True, "a member is not a plain file of the packet")
    assert not (tmp_path.parent / "escaped").exists()
    assert refused("out.tar", K._tar_with("elsewhere/x"))[0]
    assert refused("link.tar", K._tar_with("packet/l", tarfile.SYMTYPE))[0]
    assert refused("junk.tar", b"not a tar file")[0]
    ok = K._tar_with("packet/x.html")
    assert refused("hash.tar", ok, sha256="0" * 64) == (
        True, "the archive is not the one with the stated hash")
    # well formed, but one file is not a packet
    assert refused("small.tar", ok) == (True, "the unpacked packet does not verify")
    buf = io.BytesIO(ok)
    with tarfile.open(fileobj=buf) as tf:
        assert [m.name for m in tf.getmembers()] == ["packet/x.html"]


# ---------------------------------------------------------------- the live records
def test_the_live_record_and_the_packet_receipt_are_present_current_and_ok():
    assert K.live_problems() == [] and (REPO / K.LIVE).is_file()
    rec = json.loads((REPO / K.LIVE).read_text())
    man = json.loads((REPO / P.MANIFEST).read_text())
    assert rec["ok"] and K.live_ok(rec) and rec["protocol_sha256"] == man["protocol_sha256"]
    for role, r in rec["roles"].items():
        assert r["packet_check"]["sha256_of_listing"] == man["packets"][role]["sha256_of_listing"]
        assert r["content"]["n_scan_images"] == man["packets"][role]["n_scan_images"]
        assert not r["content"]["n_images_with"] and not r["content"]["n_text_files_with"]
        assert {c["id"] for c in r["content_controls"]} == {f"C0{n}" for n in range(9)}
        assert {c["id"] for c in r["archive_controls"]} == {f"A0{n}" for n in range(9)}
    assert M.packet_receipt_status() == ("present", [])
    pr = json.loads((REPO / M.PACKETS).read_text())
    assert pr["observed_on"]["tesseract_version"].startswith("5.")
    assert K.verify() == ([], "present")


@pytest.mark.parametrize("edit, needle", [
    (lambda r: r.update(protocol_sha256="0" * 64), "protocol hash"),
    (lambda r: r.update(issued_pin_sha256="0" * 64), "issued pin"),
    (lambda r: r.update(ok=False), "did not pass"),
    (lambda r: r["roles"].pop("second"), "both roles"),
    (lambda r: r["roles"]["first"]["content_controls"][0].update(reported=False), "first"),
    (lambda r: r["roles"]["first"]["content_controls"][-1].update(reported=True), "first"),
    (lambda r: r["roles"]["second"]["archive_controls"][3].update(refused=False), "second"),
    (lambda r: r["roles"]["second"]["archive_controls"].pop(), "second"),
    (lambda r: r["roles"]["first"]["content"]["n_images_with"].update(x=1) or
     r["roles"]["first"]["content"].update(ok=False), "first"),
    (lambda r: r["roles"]["first"]["packet_check"].update(sha256_of_listing="0" * 64), "first"),
    (lambda r: r["roles"]["first"]["archive"].update(sha256="?"), "archive hash"),
    (lambda r: r["roles"]["first"]["archive"].update(unpacked_again_it_verifies=False), "first"),
    (lambda r: r["a_file_in_both_packets"].update(n_with_different_bytes=1), "did not pass"),
    (lambda r: r.update(schema="other"), "unknown schema"),
])
def test_an_edited_live_record_is_refused(tmp_path, monkeypatch, edit, needle):
    rec = json.loads((REPO / K.LIVE).read_text())
    edit(rec)
    monkeypatch.setattr(K, "LIVE", str(tmp_path / "live.json"))
    monkeypatch.setattr(K, "LIVE_MD", str(tmp_path / "live.md"))
    (tmp_path / "live.json").write_text(json.dumps(rec))
    try:
        page = K.live_md(rec)
    except (KeyError, IndexError, TypeError):
        page = ""
    (tmp_path / "live.md").write_text(page)
    errs = K.live_problems()
    assert any(needle in e for e in errs), errs


def test_a_live_page_that_is_not_the_rendering_is_refused(tmp_path, monkeypatch):
    rec = json.loads((REPO / K.LIVE).read_text())
    monkeypatch.setattr(K, "LIVE", str(tmp_path / "live.json"))
    monkeypatch.setattr(K, "LIVE_MD", str(tmp_path / "live.md"))
    (tmp_path / "live.json").write_text(json.dumps(rec))
    (tmp_path / "live.md").write_text(K.live_md(rec) + "edited\n")
    assert any("rendering" in e for e in K.live_problems())
