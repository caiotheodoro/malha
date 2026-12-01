"""D116: the machine side of the false-positive review protocol. Pin, handouts, packets,
dry run, closure. Every sheet, guess, lock and closure here is a placeholder in a temporary
directory; no test judges a claim and the repository holds no reviewer's file."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "results" / "v22" / "fp_audit"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("fp_protocol")
C = _load("check_v22_fp_verdicts")
R = _load("fp_review")
V = _load("fp_blind_view")


@pytest.fixture(scope="module")
def run():
    """One dry run for the module: the record and the files it would write."""
    files, rec = P.dry_run_files()
    return files, rec


# ---------------------------------------------------------------- pin
def test_committed_protocol_files_are_current_and_the_pin_holds():
    files, problems = P.build()
    assert problems == []
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, f"stale: {rel}"
    pin = json.loads((REPO / P.PIN).read_text())
    assert P.pin_problems(pin) == [] and pin["history"] == []
    assert set(pin["files"]) == set(P.ISSUED_FILES) and set(pin["trees"]) == set(P.ISSUED_TREES)


def test_pinned_blob_ids_are_those_of_the_commit_the_pin_names():
    pin = json.loads((REPO / P.PIN).read_text())
    got = subprocess.run(["git", "ls-tree", "-r", pin["pinned_at_commit"], "--", *P.ISSUED_FILES],
                         cwd=REPO, capture_output=True, text=True, check=False)
    if got.returncode != 0 or not got.stdout.strip():
        pytest.skip("the pinned commit is not in this clone")
    there = {line.split("\t")[1]: line.split()[2] for line in got.stdout.splitlines()}
    assert there == {rel: f["git_blob"] for rel, f in pin["files"].items()}


def test_build_does_not_move_a_pin_without_a_decision(monkeypatch, tmp_path):
    pin = json.loads((REPO / P.PIN).read_text())
    rel = P.ISSUED_FILES[0]
    moved = json.loads(json.dumps(pin))
    moved["files"][rel]["sha256"] = "0" * 64                  # as if the file had changed
    fake = tmp_path / "ISSUED_PIN.json"
    fake.write_text(P._dump(moved))
    monkeypatch.setattr(P, "PIN", str(fake.relative_to(tmp_path)))
    monkeypatch.setattr(P, "REPO", tmp_path)
    monkeypatch.setattr(P, "issued_now", lambda root=REPO: {"files": pin["files"],
                                                            "trees": pin["trees"]})
    text, problems = P.build_pin()
    assert text == fake.read_text() and problems == [f"{rel}: differs from the pin"]
    with pytest.raises(SystemExit, match="--reissue needs"):
        P.build_pin("D999")
    new = json.loads(P.build_pin("D999", "test")[0])
    assert new["decision"] == "D999" and new["files"] == pin["files"]
    assert new["history"][0]["files"][rel]["sha256"] == "0" * 64
    assert new["history"][0]["moved"] == [f"{rel}: differs from the pin"]


def test_protocol_script_never_parses_the_key():
    src = (REPO / "scripts" / "fp_protocol.py").read_text()
    assert "KEY" not in src and "key.csv\")" not in src      # named in lists and prose only


# ---------------------------------------------------------------- handouts
@pytest.mark.parametrize("role", P.ROLES)
def test_handouts_hold_no_wrapper_word_no_arm_and_no_code(role):
    text = (REPO / P.OUT_DIR / f"HANDOUT_{role}.md").read_text()
    assert text == P.handout(role)
    assert not V.scan(text)
    assert not any(t.casefold() in text.casefold() for t in R._arm_tokens())
    assert not any(c in text for c in C.CODES)


def test_every_step_has_an_owner_and_every_rater_step_is_on_a_handout():
    ids = [s[0] for s in P.STEPS]
    assert ids == sorted(set(ids))
    on = {r: {sid for sid, _t in P._HANDOUTS[r][2]} for r in P.ROLES}
    for sid, who, *_ in P.STEPS:
        for role in (w.strip() for w in who.split(",")):
            assert sid in on[role], f"{sid} is {role}'s and not on that handout"
    assert not on["first"] & {"S06"} and not on["second"] & {"S05"}
    assert not (on["first"] | on["second"] | on["adjudicator"]) & {"S14"}     # raters never estimate


def test_committed_files_hold_no_code_and_no_item_id():
    ids = C.issued_sheets()["primary"]["order"]
    for p in sorted((REPO / P.OUT_DIR).iterdir()):
        text = p.read_text()
        assert not any(c in text for c in C.CODES), p.name
        assert not any(i in text for i in ids), p.name


# ---------------------------------------------------------------- packets
def _stub_packet(tmp_path, role):
    """A packet written by the real writer over stand-in image files (no world is
    regenerated here), so image hashes differ from the evidence and pages do not."""
    E = _load("build_v22_fp_evidence")
    pool, out = tmp_path / "pool", tmp_path / f"packet_{role}"
    for e in P.role_evidence(role):
        for im in R.images_of(e):
            p = E.world_dir(pool, e["pool"], e["noise"], int(e["seed"])) / im["file"]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"stand-in")
    return P.write_packet(role, pool, out), out


def test_second_raters_packet_holds_the_reliability_items_only(tmp_path):
    rel = C.issued_sheets()["reliability"]["order"]
    man = json.loads((REPO / P.MANIFEST).read_text())["packets"]
    assert man["second"]["n_pages"] == len(rel) < man["first"]["n_pages"]
    rep, out = _stub_packet(tmp_path, "second")
    pages = sorted(p.stem.split("_", 1)[1] for p in out.glob("[0-9]*.html"))
    assert pages == sorted(rel)
    assert (out / "HANDOUT.md").read_text() == P.handout("second")
    # the only thing wrong with it is the stand-in images
    assert not rep["ok"] and rep["files_missing"] == rep["files_not_expected"] == []
    assert rep["files_differing"] and all(k.startswith("scans/") for k in rep["files_differing"])
    assert rep["files_with_a_wrapper_word"] == rep["files_naming_an_arm_or_model"] == []


def test_packet_verify_finds_a_changed_page_a_missing_page_and_a_forbidden_file(tmp_path):
    _rep, out = _stub_packet(tmp_path, "second")
    base = P.packet_verify("second", out)
    page, gone = sorted(out.glob("[0-9]*.html"))[:2]
    page.write_text(page.read_text() + "x")
    gone.unlink()
    (out / "key.csv").write_text("x\n")
    rep = P.packet_verify("second", out)
    assert page.name in rep["files_differing"] and gone.name in rep["files_missing"]
    assert rep["forbidden_files"] == ["key.csv"] == rep["files_not_expected"]
    assert rep["sha256_of_listing"] != base["sha256_of_listing"]
    assert P.packet_verify("first", out)["ok"] is False            # not the other role's packet


def test_expected_packet_is_the_blind_view_and_the_recorded_images():
    want = P.expected_packet("second")
    evs = P.role_evidence("second")
    for e in evs:
        for im in R.images_of(e):
            assert want[P._scan_dst(e, im["file"])] == im["sha256"]
    man = json.loads((REPO / P.MANIFEST).read_text())["packets"]["second"]
    assert man["sha256_of_listing"] == P.digest(want)
    assert man["n_pages"] + man["n_scan_images"] + 2 == man["n_files"]    # index and handout


# ---------------------------------------------------------------- dry run
def test_dry_run_passes_and_the_committed_record_is_current(run):
    files, rec = run
    assert rec["ok"] and rec["n_stages_ok"] == rec["n_stages"] == len(rec["stages"])
    assert rec["n_refused"] == rec["n_refusals_expected"] == len(rec["refusals"])
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, f"stale: {rel}"
    assert rec["rows_taken_through_the_loop"] == {
        k: len(s["order"]) for k, s in C.issued_sheets().items()}


def test_dry_run_record_holds_no_code_tally_or_statistic(run):
    files, rec = run
    text = "".join(files.values())
    assert not any(c in text for c in C.CODES)
    for word in ("kappa", "by_auditor", "counts", "bang_index", "n_defensible"):
        assert f'"{word}"' not in text
    assert "not a review" in rec["evidential_status"]


def test_dry_run_leaves_the_repository_without_a_reviewers_file(run):
    assert sorted(p.name for p in (OUT / "verdicts").iterdir()) == ["README.md"]
    assert sorted(p.name for p in (OUT / "reconciliation").iterdir()) == ["README.md"]
    assert not list((OUT / "blinding").glob("*.origin_guess.csv"))
    rep = P.verify()
    assert rep["ok"] and rep["state"] == "not_started"
    assert rep["estimate_hand_audit_status"] == "not_done"


def test_dry_run_ids_are_refused_in_the_repository_directory(tmp_path, monkeypatch):
    C.write_template(P.DRY_A, "primary", tmp_path)
    assert not any("dry run" in e for f in C.check_dir(tmp_path)["files"] for e in f["errors"])
    monkeypatch.setattr(C, "VERDICTS", tmp_path)
    errs = [e for f in C.check_dir(tmp_path)["files"] for e in f["errors"]]
    assert any("dry run" in e for e in errs)
    aj = tmp_path / "fp_audit.json"
    aj.write_text(json.dumps({"hand_audit": {"status": "not_done"}}))
    rep = P.verify(tmp_path, tmp_path / "recon", tmp_path / "g", aj)
    assert any("dry-run or fixture files" in e for e in rep["errors"])


# ---------------------------------------------------------------- closure of one rater
class _Yes:
    """Scripted terminal for the fixture below; it is not a reviewer."""

    def __init__(self, answers):
        self.answers = list(answers)

    def say(self, text=""):
        pass

    def ask(self, prompt):
        return self.answers.pop(0)


def _single(tmp_path, n=3):
    v, rc, g = tmp_path / "verdicts", tmp_path / "recon", tmp_path / "guesses"
    v.mkdir()
    who = "fixture_single"
    C.write_template(who, "primary", v)
    _cols, rows = C.read_csv(v / f"{who}.csv")
    for k, r in enumerate(rows[:n]):
        r.update(verdict=sorted(C.CODES)[k % len(C.CODES)], auditor=who, date="2000-01-01",
                 evidence_checked="fixture", notes="fixture")
    R._write_csv(v / f"{who}.csv", rows)
    R.attest(_Yes(["y", "n", "none", "n"]), who, v, today=lambda: "2000-01-02")
    return who, v, rc, g


def test_single_rater_closure_needs_a_guess_and_says_there_is_no_agreement(tmp_path):
    who, v, rc, g = _single(tmp_path)
    with pytest.raises(SystemExit, match="no origin guess"):
        P.close(v, who, None, rc, g)
    B = _load("fp_blinding_audit")
    B.guess(_Yes(["d", "d", "d"]), who, v, g, today=lambda: "2000-01-02", recon=rc)
    path = P.close(v, who, None, rc, g, today=lambda: "2000-01-03")
    c = json.loads(path.read_text())
    assert c["design"] == "single_rater" and c["agreement_statistic"].startswith("none")
    assert c["lock"] is None and c["reconciliation"] is None
    assert c["per_rater"][who]["n_judged"] == c["per_rater"][who]["n_origin_guesses"] == 3
    assert c["per_rater"][who]["n_judged_without_a_session_event"] == 3   # CSV filled by hand
    assert c["files"][f"verdicts/{who}.session.jsonl"] is None
    assert not any(code in path.read_text() for code in C.CODES)
    with pytest.raises(SystemExit, match="not rewritten"):
        P.close(v, who, None, rc, g)


def test_closure_is_refused_when_the_attestation_predates_a_verdict_or_the_pin_moved(
        tmp_path, monkeypatch):
    who, v, rc, g = _single(tmp_path)
    g.mkdir()
    (g / f"{who}.origin_guess.csv").write_text("audit_order,fp_id,origin_guess,auditor,date\n")
    att = v / f"{who}.attest.json"
    keep = att.read_text()
    att.write_text(json.dumps({**json.loads(keep), "signed_on": "1999-12-31"}))
    with pytest.raises(SystemExit, match="dated before the last verdict"):
        P.close(v, who, None, rc, g)
    att.write_text(keep)
    monkeypatch.setattr(P, "pin_problems", lambda pin, now=None: ["x: differs from the pin"])
    with pytest.raises(SystemExit, match="differs from the pin"):
        P.close(v, who, None, rc, g)
    assert not list(rc.glob("*")) if rc.is_dir() else True


def test_verify_states_and_the_estimate_gate(tmp_path):
    who, v, rc, g = _single(tmp_path)
    g.mkdir()
    (g / f"{who}.origin_guess.csv").write_text("audit_order,fp_id,origin_guess,auditor,date\n")
    aj = tmp_path / "fp_audit.json"
    aj.write_text(json.dumps({"hand_audit": {"status": "not_done", "auditors": []}}))
    assert P.verify(v, rc, g, aj)["state"] == "in_progress"
    aj.write_text(json.dumps({"hand_audit": {"status": "partial", "auditors": [who]}}))
    rep = P.verify(v, rc, g, aj)
    assert not rep["ok"] and any("no closure covers" in e for e in rep["errors"])
    P.close(v, who, None, rc, g, today=lambda: "2000-01-03")
    rep = P.verify(v, rc, g, aj)
    assert rep["ok"] and rep["state"] == "closed" and rep["n_sheets_not_closed"] == 0
    shutil.copy(v / f"{who}.csv", tmp_path / "keep.csv")
    (v / f"{who}.csv").write_text((v / f"{who}.csv").read_text() + "\n")
    rep = P.verify(v, rc, g, aj)
    assert not rep["ok"] and any("changed after the closure" in e for e in rep["errors"])
