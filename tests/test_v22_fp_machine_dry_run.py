"""D137: the second machine dry run of the false-positive review. Six patterns of
placeholder codes, a hash-chained trail, what the steps open, and the controls that show
each of those checks can fail. Every sheet, guess, lock and closure is a placeholder in a
temporary directory; no test judges a claim and the repository holds no reviewer's file."""
from __future__ import annotations

import importlib.util
import inspect
import json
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


M = _load("fp_machine_dry_run")
P = _load("fp_protocol")
C = _load("check_v22_fp_verdicts")
A = _load("build_v22_fp_audit")


def _record() -> dict:
    return json.loads((REPO / M.RECORD).read_text())


def _genesis() -> str:
    pin = json.loads((REPO / P.PIN).read_text())["pin_sha256"]
    return M.trail_genesis(P.protocol_sha256(), pin, M.LABEL)


@pytest.fixture(scope="module")
def run():
    """One run for the module: the files it would write and the record."""
    return M.files_of_run()


# ---------------------------------------------------------------- the committed record
def test_offline_verify_passes_and_the_packet_receipt_is_present_and_current():
    """Until D144 the receipt was absent and this test said so. It was then written by one
    run with the pinned Tesseract; the page must say which of the two states holds."""
    assert M.verify_offline() == []
    status, problems = M.packet_receipt_status()
    assert (status, problems) == ("present", [])
    rec = json.loads((REPO / M.PACKETS).read_text())
    assert rec["ok"] and rec["observed_on"]["tesseract_version"].startswith("5.")
    for r in rec["roles"].values():
        assert r["n_damage"] == r["n_damage_refused"] >= 10
        assert r["n_worlds"] == r["n_worlds_equal_to_committed_manifest"] > 0
    readme = (REPO / M.README).read_text()
    assert "still open" not in readme and "no reviewer has one" in readme


def test_the_page_says_the_receipt_is_absent_when_it_is(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "REPO", tmp_path)
    assert M.packet_receipt_status() == ("absent", [])
    assert "still open" in M.readme_md() and "no reviewer has one" not in M.readme_md()


def test_run_passes_and_the_committed_files_are_what_it_produces(run):
    files, rec = run
    assert rec["ok"] and M.record_problems(rec) == []
    assert sorted(files) == sorted([M.RECORD, M.RECORD_MD, M.TRAIL, M.README])
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, f"stale: {rel}"
    # the estimator's verdict-free steps were computed once, and its functions put back
    e = rec["estimator_reuse"]
    assert set(e["n_computed"].values()) == {1} and min(e["n_calls"].values()) > 1
    assert all(getattr(A, n).__module__ == A.__name__ for n in M.ESTIMATOR_REUSED)


def test_run_leaves_the_repository_without_a_reviewers_file(run):
    assert sorted(p.name for p in (OUT / "verdicts").iterdir()) == ["README.md"]
    assert sorted(p.name for p in (OUT / "reconciliation").iterdir()) == ["README.md"]
    assert not list((OUT / "blinding").glob("*.origin_guess.csv"))
    rep = P.verify()
    assert rep["ok"] and rep["state"] == "not_started"
    assert rep["estimate_hand_audit_status"] == "not_done"


def test_committed_files_hold_no_code_item_id_evidence_name_or_statistic():
    ids = C.issued_sheets()["primary"]["order"]
    names = [p.name for p in (OUT / "evidence" / "sheets").iterdir()]
    for p in sorted((REPO / M.OUT_DIR).iterdir()):
        text = p.read_text()
        assert not any(c in text for c in C.CODES), p.name
        assert not any(i in text for i in ids), p.name
        assert not any(n in text for n in names), p.name
        for word in ("kappa", "by_auditor", "bang_index", "n_defensible", "n_disagree",
                     "raw_agreement", "estimated_share_not_false_accusation"):
            assert f'"{word}"' not in text, (p.name, word)
    rec = _record()
    assert "not a review" in rec["evidential_status"] and rec["status"] == "post_hoc"
    assert all(w.startswith(C.REHEARSAL_PREFIXES) for w in rec["placeholders"]["raters"])


def test_record_covers_every_branch_and_is_under_the_committed_protocol():
    rec = _record()
    assert sorted(rec["scenarios"]) == sorted(M._policies()) and len(rec["scenarios"]) == 6
    assert rec["protocol_sha256"] == P.protocol_sha256()
    assert rec["protocol_sha256"] == json.loads((REPO / P.MANIFEST).read_text())["protocol_sha256"]
    assert rec["decision"] == M.DECISION
    assert f"## {M.DECISION} " in (REPO / "docs" / "DECISIONS.md").read_text()
    x = rec["cross_pattern_control"]
    assert x["n_pairings"] == 20 == x["n_rejected"]            # five two-rater patterns


@pytest.mark.parametrize("edit, needle", [
    (lambda r: r.update(ok=False), "did not pass"),
    (lambda r: r["scenarios"]["agree"]["checks"][0].update(ok=False), "failing check"),
    (lambda r: r.update(n_checks=r["n_checks"] + 1), "totals"),
    (lambda r: r["trail"]["alterations"][5].update(differs_from_the_original=False),
     "leaves the trail as it was"),
    (lambda r: r["trail"]["alterations"][5].update(caught_with_the_anchor=False), "not caught"),
    (lambda r: r["files_opened"]["by_phase"]["closure"].update(
        n_forbidden_files_opened_any_other_way=1), "other than to hash it"),
    (lambda r: r["files_opened"]["by_phase"]["rater"].update(
        n_forbidden_files_hashed_as_bytes_by_the_pin_check=1), "during a rater's steps"),
    (lambda r: r["files_opened"].update(estimate_was_seen_opening_the_episode_rows=False),
     "shows nothing"),
    (lambda r: r["files_opened"]["controls"][0].update(observed="not seen"), "trace control C01"),
    (lambda r: r["cross_pattern_control"]["pairings_not_rejected"].append("x on y"),
     "another pattern's outcome"),
    (lambda r: r["packet_check_controls"]["roles"]["first"].update(n_damage_reported=0),
     "a damage was not reported"),
    (lambda r: r.update(repository_left_as_it_was=False), "as it was"),
    (lambda r: r["scenarios"].pop("single"), "not the patterns of the script"),
])
def test_a_record_edited_by_hand_does_not_pass(edit, needle):
    rec = _record()
    assert M.record_problems(rec) == []
    edit(rec)
    assert any(needle in e for e in M.record_problems(rec))


def test_the_wave7_record_would_be_refused():
    """What the rejected record said: T06 not caught, and the coordinator's steps opening
    the key with nothing told apart."""
    rec = _record()
    rec["trail"]["alterations"][5].update(differs_from_the_original=False,
                                          caught_with_the_anchor=False)
    rec["files_opened"]["by_phase"]["closure"]["n_forbidden_files_opened_any_other_way"] = 2
    rec["ok"] = False
    assert len(M.record_problems(rec)) >= 4


# ---------------------------------------------------------------- the trail
def _trail() -> tuple[str, list[dict], dict]:
    text = (REPO / M.TRAIL).read_text()
    return text, M.trail_read(REPO / M.TRAIL), _record()["trail"]["anchor"]


def test_committed_trail_is_a_chain_from_the_protocol_and_pin_to_the_recorded_head():
    text, es, anchor = _trail()
    assert M.trail_problems(es, _genesis(), anchor) == []
    assert all(e["label"] == M.LABEL for e in es) and not any(c in text for c in C.CODES)
    steps = [e["step"] for e in es]
    assert steps[0] == "S05" and steps[-2:] == ["S13", "S14"] and "S10" in steps


def test_every_alteration_changes_the_trail_and_is_caught_with_the_anchor():
    text, _es, _anchor = _trail()
    got = {x["id"]: x for x in M.trail_attacks(text, _genesis())}
    assert sorted(got) == [f"T0{n}" for n in range(1, 10)]
    for x in got.values():
        assert x["differs_from_the_original"] and x["caught_with_the_anchor"], x["id"]
    assert got == {x["id"]: x for x in _record()["trail"]["alterations"]}
    # the limits the record states: what the file alone cannot show
    assert not got["T08"]["caught_from_the_file_alone"]
    assert not got["T09"]["caught_from_the_file_alone"]
    assert got["T06"]["caught_from_the_file_alone"]
    assert not got["T06"]["caught_without_the_starting_hash"]


def test_a_trail_restarted_from_another_protocol_is_refused_only_with_the_starting_hash():
    """Wave 7's T06: the helper put the right starting hash back, so nothing was altered."""
    _text, es, anchor = _trail()
    other = M.trail_genesis("0" * 64, "0" * 64, M.LABEL)
    prev = other
    for n, e in enumerate(es):
        e = {k: v for k, v in e.items() if k != "entry_sha256"}
        e["prev_sha256"] = prev
        e["entry_sha256"] = prev = M._sha(M._canon(e))
        es[n] = e
    assert es != _trail()[1]
    assert M.trail_problems(es, None) == []                    # a chain, of something else
    assert M.trail_problems(es, other) == []
    assert any("does not start from this protocol and pin" in x
               for x in M.trail_problems(es, _genesis()))
    assert M.trail_problems(es, _genesis(), anchor)


def test_append_refuses_a_broken_trail_and_a_frozen_file_cannot_change(tmp_path):
    g = M.trail_genesis("a" * 64, "b" * 64, M.LABEL)
    t, f = tmp_path / "trail.jsonl", tmp_path / "sheet.csv"
    f.write_text("one\n")
    M.trail_append(t, g, "S05", "first", "judged", "2000-01-01", {"sheet.csv": f})
    M.trail_append(t, g, "S10", "coordinator", "froze", "2000-01-03", {"sheet.csv": f},
                   freezes=["sheet.csv"])
    f.write_text("two\n")
    M.trail_append(t, g, "S13", "coordinator", "closed", "2000-01-05", {"sheet.csv": f})
    assert any("differs from the bytes frozen earlier" in x
               for x in M.trail_problems(M.trail_read(t), g))
    lines = t.read_text().splitlines()
    t.write_text("\n".join([lines[0].replace("judged", "judged differently"), *lines[1:]]) + "\n")
    with pytest.raises(SystemExit, match="the trail is broken"):
        M.trail_append(t, g, "S14", "coordinator", "estimated", "2000-01-05", {})
    assert len(M.trail_read(t)) == 3


def test_trail_verify_command(capsys):
    _text, _es, anchor = _trail()
    args = ["trail-verify", str(REPO / M.TRAIL)]
    assert M.main(args) == 0
    assert "no anchor given" in capsys.readouterr().out
    assert M.main([*args, "--entries", str(anchor["n_entries"]),
                   "--head", anchor["head_sha256"]]) == 0
    assert M.main([*args, "--entries", str(anchor["n_entries"] - 1),
                   "--head", anchor["head_sha256"]]) == 1
    assert M.main([*args, "--entries", str(anchor["n_entries"]), "--head", "0" * 64]) == 1


# ---------------------------------------------------------------- what the steps open
def test_hash_only_is_the_pin_check_and_nothing_else():
    ok = {"file": M.KEY, "mode": "r", "callers": ["fp_protocol.issued_now",
                                                    "fp_protocol.pin_problems"]}
    assert M.hash_only(ok)
    assert not M.hash_only({**ok, "mode": "w"})
    assert not M.hash_only({**ok, "callers": ["fp_protocol.sha256_file", "fp_protocol.issued_now"]})
    assert not M.hash_only({**ok, "callers": []})
    assert not M.hash_only({**ok, "file": "results/v22/fp_audit/fp_audit.json"})
    assert not M.hash_only({**ok, "file": M.episode_files()[0]})


def test_the_pin_check_only_hashes_what_it_reads():
    """The trace shows which function took the bytes of the key, not what it did with them.
    This is the function, pinned as text: the bytes go to two hashes and a length."""
    src = inspect.getsource(P.issued_now)
    assert "b = (root / rel).read_bytes()" in src
    assert ('files[rel] = {"sha256": sha256_bytes(b), "git_blob": git_blob(b), '
            '"n_bytes": len(b)}') in src
    assert src.count("b)") == 3 and "decode" not in src and "csv" not in src
    assert "json" not in src and "splitlines" not in src


def test_forbidden_list_names_the_key_population_episodes_estimate_and_truth():
    for rel in (M.KEY, M.POPULATION, *M.episode_files(), "results/v22/fp_audit/fp_audit.json",
                "results/v22/fp_audit/REPORT.md", "x/truth/company.json", "x/defects.json",
                "pool/world.json", "results/v22/fp_audit/blinding/BLINDING_AUDIT.json"):
        assert M.forbidden(rel), rel
    for rel in ("results/v22/fp_audit/evidence/evidence.jsonl",
                "results/v22/fp_audit/blind_view/sheet_primary.csv", "docs/FP_AUDIT.md"):
        assert not M.forbidden(rel), rel
    assert len(M.episode_files()) == len(A.EPISODES) > 0


def test_trace_flags_planted_opens_and_lets_the_pin_check_through():
    t = M._Trace()
    got = {c["id"]: c for c in M.trace_controls(t)}
    assert {k: c["observed"] for k, c in got.items()} == {
        "C01": "flagged", "C02": "flagged", "C03": "flagged",
        "C04": "let through as hashed bytes"}
    assert all(c["ok"] for c in got.values())
    # a phase that is off records nothing, and the summary keeps no path below a directory
    t.on(None)
    P.sha256_file(REPO / M.KEY)
    assert not [ph for ph in t.seen if not ph.startswith("control_")]
    s = M.phase_summary(t, "control_C04")
    assert s["n_forbidden_files_hashed_as_bytes_by_the_pin_check"] == len(M.HASH_ONLY_FILES)
    assert all(not d.endswith((".html", ".csv", ".json", ".jsonl"))
               for d in s["n_files_opened_by_directory"])
    t.on(None)


def test_record_says_which_phase_hashed_the_key_and_that_no_rater_step_did():
    a = _record()["files_opened"]
    assert a["rater_opened_no_forbidden_file_in_any_way"]
    assert a["no_step_before_the_estimate_opened_one_other_than_to_hash_it"]
    assert a["phases_in_which_the_pin_check_hashed_the_key"] == ["closure"]
    rows = a["by_phase"]["closure"]["forbidden_files_hashed_as_bytes_by_the_pin_check"]
    assert {r["file"] for r in rows} == M.HASH_ONLY_FILES
    assert all(r["opened_from"].startswith("fp_protocol.issued_now < ") for r in rows)
    assert a["estimate_was_seen_opening_the_episode_rows"]


# ---------------------------------------------------------------- patterns
def test_forced_expectations_tell_the_patterns_apart():
    pol = M._policies()
    facts = {
        "mixed": {"n_shared": 10, "n_disagree": 4, "agreement": 0.6, "kappa": 0.3, "shares": [0.5]},
        "agree": {"n_shared": 10, "n_disagree": 0, "agreement": 1.0, "kappa": 1.0, "shares": [0.5]},
        "oppose": {"n_shared": 10, "n_disagree": 10, "agreement": 0.0, "kappa": -0.1,
                   "shares": [0.5]},
        "one_code_defensible": {"n_shared": 10, "n_disagree": 0, "agreement": 1.0, "kappa": None,
                                "shares": [1.0, None]},
        "one_code_not_defensible": {"n_shared": 10, "n_disagree": 0, "agreement": 1.0,
                                    "kappa": None, "shares": [0.0, None]},
        "single": None,
    }
    for name, f in facts.items():
        if f is not None:
            assert M.forced_holds(pol[name]["forced"], f), name
    x = M.cross_pattern_control(pol, facts)
    assert x["ok"] and x["n_pairings"] == 20 == x["n_rejected"]
    # an expectation too weak to tell two patterns apart is reported, not passed over
    weak = {**pol, "agree": {**pol["agree"], "forced": {"disagree": "none",
                                                         "kappa_undefined": True}}}
    y = M.cross_pattern_control(weak, facts)
    assert not y["ok"] and any(q.startswith("agree on the outcome of one_code")
                               for q in y["pairings_not_rejected"])


def test_placeholder_codes_depend_on_the_item_id_only():
    pol = M._policies()
    ids = C.issued_sheets()["reliability"]["order"]
    for name, p in pol.items():
        for who in ("a", "b"):
            if p[who] is None:
                continue
            assert all(p[who](i) in C.CODES for i in ids), name
            assert [p[who](i) for i in ids] == [p[who](i) for i in ids], name
    assert all(pol["agree"]["a"](i) == pol["agree"]["b"](i) for i in ids)
    assert all(pol["oppose"]["a"](i) != pol["oppose"]["b"](i) for i in ids)
    src = (REPO / M.SCRIPT).read_text()
    assert "defects.json\")" not in src and "read_text()).get(\"truth" not in src


def test_estimator_reuse_computes_once_per_input_and_restores_the_functions():
    real = {n: getattr(A, n) for n in M.ESTIMATOR_REUSED}
    calls = []
    try:
        for n in M.ESTIMATOR_REUSED:
            setattr(A, n, lambda *a, _n=n: calls.append((_n, a)) or {"n": _n, "args": list(a)})
        with M._Reuse() as r:
            assert A.cell_stats([1], [2], {"k": 3}) == {"n": "cell_stats", "args": [[1], [2],
                                                                                    {"k": 3}]}
            A.cell_stats([1], [2], {"k": 3})
            A.cell_stats([1], [2], {"k": 4})                   # another input is computed
            A.forgiven_contrasts([1], [2], {})
        assert r.calls == {"cell_stats": 3, "forgiven_contrasts": 1}
        assert r.computed == {"cell_stats": 2, "forgiven_contrasts": 1} and len(calls) == 3
    finally:
        for n, f in real.items():
            setattr(A, n, f)
    assert all(getattr(A, n) is real[n] for n in M.ESTIMATOR_REUSED)


# ---------------------------------------------------------------- packets
def test_packet_controls_report_every_damage_on_stand_in_packets():
    k = _record()["packet_check_controls"]
    assert sorted(k["roles"]) == sorted(P.PACKET_ROLES) and "stand-in" in k["images"]
    for role, r in k["roles"].items():
        ids = [d["id"] for d in r["damage"]]
        assert ids == ["K01", "K03", "K04", "K05", "K06", "K07", "K08", "K09", "K10"], role
        assert all(d["reported"] for d in r["damage"]) and r["ok"], role
        assert r["only_the_stand_in_images_are_wrong"]
    assert len(k["not_run"]) == 1 and k["not_run"][0].startswith("K02")


def test_a_packet_receipt_that_is_stale_or_failing_is_an_error(tmp_path, monkeypatch):
    man = json.loads((REPO / P.MANIFEST).read_text())
    roles = {role: {"sha256_of_listing": w["sha256_of_listing"], "n_files_present": w["n_files"],
                    "n_scan_images": w["n_scan_images"], "n_damage": 10, "n_damage_refused": 10}
             for role, w in man["packets"].items()}
    good = {"schema": M.SCHEMA, "kind": "role_packet_receipt", "ok": True,
            "protocol_sha256": man["protocol_sha256"], "roles": roles}
    monkeypatch.setattr(M, "REPO", tmp_path)
    for rel in (P.MANIFEST,):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(json.dumps(man))
    (tmp_path / M.OUT_DIR).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(P, "REPO", tmp_path)
    monkeypatch.setattr(M, "packets_md", lambda rec: "page\n")
    (tmp_path / M.PACKETS_MD).write_text("page\n")

    def problems(rec):
        (tmp_path / M.PACKETS).write_text(json.dumps(rec))
        return M.packet_receipt_status()

    assert problems(good) == ("present", [])
    assert any("did not pass" in e for e in problems({**good, "ok": False})[1])
    assert any("stale" in e for e in problems({**good, "protocol_sha256": "0" * 64})[1])
    bad = json.loads(json.dumps(good))
    bad["roles"]["first"]["n_damage_refused"] = 9
    assert any("was not refused" in e for e in problems(bad)[1])
    bad = json.loads(json.dumps(good))
    bad["roles"]["second"]["sha256_of_listing"] = "0" * 64
    assert any("not the packet the manifest expects" in e for e in problems(bad)[1])
