"""Human-packet custody/access operational controls (D323).

The tests use fixture aliases and temporary directory trees only. They create no verdict,
origin guess, adjudication answer, owner decision or review file in the repository.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "results" / "v24_fp_adjudication_humanpacket_ops"


def _load(name: str):
    key = f"_malha_test_humanpacket_ops_{name}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load("fp_adjudication_humanpacket_ops")


def test_committed_artifacts_are_byte_current_and_verify_clean():
    fs, obj = M.files()
    assert obj["rehearsal"]["ok"]
    assert obj["cascade"]["current_state"] == "no_human_review_started"
    for rel, text in fs.items():
        assert (REPO / rel).read_text(encoding="utf-8") == text, f"stale: {rel}"
    assert M.verify_committed() == []


def test_custody_event_contract_accepts_hash_only_fixture_chain():
    chain = M._valid_chain()
    assert len(chain) == 4
    assert [e["custody_event_type"] for e in chain] == ["issue", "acknowledge", "return", "retire"]
    reports = [M.validate_custody_event(e) for e in chain]
    assert all(r["ok"] and r["exit_code"] == 0 and r["writes"] == [] for r in reports)
    chain_report = M.validate_custody_chain(chain)
    assert chain_report["ok"] and chain_report["problems"] == []
    blob = json.dumps(chain)
    assert "w24-fixture" not in blob
    assert "verdict" not in blob and "owner_decision" not in blob


def test_custody_cli_event_file_accepts_single_event_or_chain_array(tmp_path):
    chain = M._valid_chain()
    single = tmp_path / "single.json"
    single.write_text(json.dumps(chain[0]), encoding="utf-8")
    array = tmp_path / "chain.json"
    array.write_text(json.dumps(chain), encoding="utf-8")
    assert M.main(["validate-custody-event", "--event", str(single)]) == 0
    assert M.main(["validate-custody-event", "--event", str(array)]) == 0
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([chain[1], chain[0]]), encoding="utf-8")
    assert M.main(["validate-custody-event", "--event", str(bad)]) == 1


def test_custody_event_contract_refuses_raw_ids_dates_judgments_and_broken_chains():
    chain = M._valid_chain()
    raw = dict(chain[0])
    raw["recipient_alias_sha256"] = "fixture-first-rater"
    raw_report = M.validate_custody_event(raw)
    assert not raw_report["ok"]
    assert "C09" in {p["code"] for p in raw_report["problems"]}

    bad_date = dict(chain[0])
    bad_date["occurred_on"] = "2000-02-31"
    date_report = M.validate_custody_event(bad_date)
    assert not date_report["ok"]
    assert "C11" in {p["code"] for p in date_report["problems"]}
    missing_date = dict(chain[0])
    del missing_date["occurred_on"]
    missing_report = M.validate_custody_event(missing_date)
    assert not missing_report["ok"]
    assert {p["code"] for p in missing_report["problems"]} >= {"C03", "C11"}

    labelled = dict(chain[0])
    labelled["verdict"] = "temporary placeholder"
    label_report = M.validate_custody_event(labelled)
    assert not label_report["ok"]
    assert {p["code"] for p in label_report["problems"]} >= {"C02", "C04"}

    reordered = [chain[1], chain[0], chain[2], chain[3]]
    order_report = M.validate_custody_chain(reordered)
    assert not order_report["ok"]
    assert {p["code"] for p in order_report["problems"]} & {"H03", "H07"}

    revoked_then_returned = [chain[0]]
    revoke = M._event("revoke", "first", chain[0]["packet_digest"],
                      prior=M._sha_bytes(M._canon(chain[0])))
    returned = M._event("return", "first", chain[0]["packet_digest"],
                        prior=M._sha_bytes(M._canon(revoke)), channel="return_sealed")
    revoked_report = M.validate_custody_chain(revoked_then_returned + [revoke, returned])
    assert not revoked_report["ok"]
    assert "H05" in {p["code"] for p in revoked_report["problems"]}

    post_retire = chain + [dict(chain[-1])]
    post_retire_report = M.validate_custody_chain(post_retire)
    assert not post_retire_report["ok"]
    assert {p["code"] for p in post_retire_report["problems"]} & {"H08", "H09"}

    non_object_report = M.validate_custody_chain([chain[0], "not-an-event"])
    assert not non_object_report["ok"]
    assert "H01" in {p["code"] for p in non_object_report["problems"]}


def test_packet_path_scanner_is_role_specific_and_reads_no_content():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        clean = root / "clean"
        for rel in ("index.html", "adjudication_sheet.csv", "items/001_fixture.html", "scans/fixture.png"):
            M._touch(clean, rel)
        clean_report = M.scan_packet_tree(clean, "adjudicator")
        assert clean_report["ok"] and clean_report["n_files"] == 4
        assert clean_report["reads_file_content"] is False

        dirty = root / "dirty"
        for rel in ("index.html", "truth/defects.json", "reconciliation/a__b.lock.json"):
            M._touch(dirty, rel)
        dirty_report = M.scan_packet_tree(dirty, "adjudicator")
        assert not dirty_report["ok"]
        assert {p["code"] for p in dirty_report["problems"]} >= {"P02", "P03", "P06", "P07"}

        rater = root / "rater"
        for rel in ("index.html", "adjudication.key.json", "reconciliation/a__b.worksheet.csv"):
            M._touch(rater, rel)
        rater_report = M.scan_packet_tree(rater, "first")
        assert not rater_report["ok"]
        assert {p["code"] for p in rater_report["problems"]} >= {"P04", "P05"}


def test_access_matrix_binds_preflight_before_semantic_verification():
    access = M.access_matrix()
    assert access["scan_is_before_not_instead_of_semantic_verification"] is True
    assert set(access["roles"]) == {"first", "second", "adjudicator"}
    for row in access["roles"].values():
        assert "key.csv" in row["must_not_receive"]
        assert "defects.json" in row["must_not_receive"]
        assert "packet-verify" in row["semantic_verifier"]
    assert "independent verdict CSVs" in access["roles"]["adjudicator"]["must_not_receive"]
    assert "adjudication_sheet.csv" in access["roles"]["first"]["must_not_receive"]


def test_cascade_controls_are_mapped_monotonic_and_nonwriting():
    cascade = M.cascade_controls()
    assert cascade["ok"] and cascade["writes"] == []
    assert cascade["current_state"] == "no_human_review_started"
    assert cascade["n_present_triggers"] == 0
    assert cascade["ungrouped_trigger_keys"] == []
    counts = [r["n_obligations"] for r in cascade["fixture_state_simulations"]]
    assert counts == sorted(counts)
    assert counts[0] == 0 and counts[-1] > counts[0]
    assert any("registered H5" in x for x in cascade["scientific_consequences_never_automatic"])
    assert "scripts/fp_adjudication_owner_cascade.py refresh" in cascade["refresh_command"]
    assert "scripts/fp_adjudication_humanpacket_ops.py" in cascade["then_rebuild_this_layer"]


def test_runbook_is_exact_but_makes_no_owner_action():
    obj = M.build_objects()
    runbook = obj["runbook"]
    assert runbook["ok"] and runbook["current_state"] == "no_human_review_started"
    assert len(runbook["operational_sequence"]) == 9
    assert runbook["operational_sequence"][0]["actor"] == "owner"
    assert "writes the owner decision" in runbook["first_owner_action"]
    assert "validate-custody-event" in runbook["validation_commands"]["custody_event"]
    assert "scan-packet-tree" in runbook["validation_commands"]["packet_path_scan"]
    assert any("do not fill the owner decision" in x for x in runbook["explicit_non_actions"])
    assert any("model output" in x for x in runbook["explicit_non_actions"])
    text = (OUT / "HUMAN_PACKET_RUNBOOK.md").read_text(encoding="utf-8")
    assert "custody shape as proof of authorship" in text
    assert "cp results/v22/fp_audit/execution/OWNER_DECISION.template.json" not in text


def test_export_packet_writes_only_operations_card_files(tmp_path):
    out = tmp_path / "export"
    report = M.export_packet(out)
    assert report["ok"] and report["contains_no_label_adjudication_or_owner_decision"] is True
    names = sorted(p.name for p in out.iterdir())
    assert "HUMANPACKET_EXPORT_MANIFEST.json" in names
    assert "HUMAN_PACKET_RUNBOOK.md" in names
    assert "PACKET_CUSTODY_CONTRACT.json" in names
    assert all(not p.name.endswith((".csv", ".lock.json", ".key.json")) for p in out.iterdir())
    text = (out / "HUMANPACKET_EXPORT_MANIFEST.json").read_text(encoding="utf-8")
    assert "w24-fixture" not in text
    manifest = json.loads(text)
    assert manifest["contains_no_label_adjudication_or_owner_decision"] is True


def test_generated_pack_has_no_item_ids_fixture_aliases_or_review_files():
    assert M.leaks() == []
    rehearsal = json.loads((OUT / "REHEARSAL_CONTROLS.json").read_text())
    assert rehearsal["ok"]
    assert rehearsal["fixture_boundary"]["repository_review_files_written"] == 0
    assert rehearsal["fixture_boundary"]["aliases_hashed_before_use"] is True
    fp_root = REPO / "results/v22/fp_audit"
    assert not list((fp_root / "verdicts").glob("*.csv"))
    assert not list((fp_root / "reconciliation").glob("*.lock.json"))
    assert not list((fp_root / "reconciliation").glob("*.adjudication.*"))
    assert not (fp_root / "execution/OWNER_DECISION.json").exists()
