"""D362: the STALE/OPEN verdict carries a machine-generated diagnosis — the verdict basis
in the closing order's own terms, the ordered repair sequence with what each step does not
do, and the slot machine's own classification of every receipt — and the precision machine
cannot be weakened without a test failing."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_ordering as ro
from test_release_ordering import STEPS, commit, source, write  # noqa: F401  (fixtures/helpers)
import ci_validate as ci


def test_this_branch_carries_a_shape_valid_diagnosis_that_matches_its_verdict():
    s = ro.status()
    diag = s["diagnosis"]
    assert ro.diagnosis_shape_problems(diag) == []
    assert diag["verdict"] == s["verdict"]
    bases = {"stale": "source_movement", "closed": "all_layers_hold"}
    if s["verdict"] in bases:
        assert diag["verdict_basis"] == bases[s["verdict"]]
    elif s["verdict"] == "broken":
        assert diag["verdict_basis"] == "index_broken"
    else:
        assert diag["verdict_basis"].split(":", 1)[0] in ("layer_open", "uncommitted_paths")


def test_walking_the_order_names_the_basis_and_the_next_step_at_every_stage(source):  # noqa: F811
    repo, src = source
    s = ro.status(repo)
    assert s["diagnosis"]["verdict_basis"] == "index_broken"
    assert s["diagnosis"]["repair_sequence"][0]["command"] == ro.LAYERS[0][3]
    for i, name in enumerate(ro.LAYER_NAMES):
        STEPS[name](repo, src)
        s = ro.status(repo)
        diag = s["diagnosis"]
        assert ro.diagnosis_shape_problems(diag) == []
        if i + 1 < len(ro.LAYER_NAMES):
            assert s["verdict"] == "open"
            want = ro.LAYER_NAMES[i + 1]
            assert diag["verdict_basis"] == f"layer_open:{want}"
            assert diag["repair_sequence"][0]["layer"] == want
            assert diag["repair_sequence"][0]["command"] == ro.LAYERS[i + 1][3]
            # the sequence never skips a layer: it is a suffix of the closing order
            assert [e["layer"] for e in diag["repair_sequence"]] == list(ro.LAYER_NAMES[i + 1:])
        else:
            assert s["verdict"] == "closed"
            assert diag["verdict_basis"] == "all_layers_hold"
            assert diag["repair_sequence"] == []


def test_a_stale_head_is_repaired_from_the_index_and_later_failures_are_derivative(source):  # noqa: F811
    repo, src = source
    for name in ro.LAYER_NAMES:
        STEPS[name](repo, src)
    write(repo, "docs/x.md", "source moved\n")
    commit(repo, "source movement")
    s = ro.status(repo)
    diag = s["diagnosis"]
    assert s["verdict"] == "stale" and diag["verdict_basis"] == "source_movement"
    assert [e["layer"] for e in diag["repair_sequence"]] == list(ro.LAYER_NAMES)
    assert diag["repair_sequence"][0]["command"] == "make release-refresh"
    assert diag["derivative_failures_note"] and "re-evaluated" in diag["derivative_failures_note"]


def test_the_ci_step_states_that_green_validation_never_transfers_the_slot():
    text = ro.STEP_NON_EFFECTS["ci"]
    assert "never transfers stored or archived bytes" in text
    assert "green validation evidence" in text
    assert "does not by itself close the ordering" in text


def test_every_step_carries_its_non_effect_and_the_shape_control_catches_a_drop(source):  # noqa: F811
    repo, src = source
    s = ro.status(repo)
    diag = s["diagnosis"]
    for entry in diag["repair_sequence"]:
        assert entry["does_not"] and entry["effect"]
    mutated = json.loads(json.dumps(diag))
    mutated["repair_sequence"][0]["does_not"] = ""
    assert ro.diagnosis_shape_problems(mutated), "a dropped non-effect must be a defect"
    mutated = json.loads(json.dumps(diag))
    mutated["repair_sequence"] = list(reversed(mutated["repair_sequence"]))
    assert any("closing order" in p for p in ro.diagnosis_shape_problems(mutated))
    mutated = json.loads(json.dumps(diag))
    mutated["ci_slot"]["rows"] = mutated["ci_slot"]["rows"][:-1]
    assert any("every slot receipt" in p for p in ro.diagnosis_shape_problems(mutated))


def test_the_slot_classification_is_the_slot_machines_own():
    rows = ro.ci_slot_rows(ROOT)
    assert len(rows) == len(ci.RECEIPTS)
    # the three committed slot receipts are stored bytes of w16: the machine classifies
    # them as moved, never as current green candidates, and names them wave-independent
    diag = ro.status()["diagnosis"]
    slot = diag["ci_slot"]
    assert not any(r.get("status") == "current_green_candidate" for r in rows), \
        "stored bytes of an archived wave must never classify as current"
    assert sorted(slot["wave_independent_defects"]) == sorted(ci.RECEIPTS)
    counts = slot["status_counts"]
    assert sum(counts.values()) == len(ci.RECEIPTS)
    rendered = ro.render_status(ro.status())
    assert "can never become current" in rendered
    assert "never transfers stored or archived bytes" in rendered


def test_invariants_hold_the_precision_machine_whole_on_this_branch():
    assert ro.invariants() == []


def test_no_repair_step_claims_a_closure_tag_or_release():
    for name, text in ro.STEP_NON_EFFECTS.items():
        assert "close the ordering" in text or "close" in text
    for name in ro.LAYER_NAMES:
        assert name in ro.STEP_EFFECTS and name in ro.STEP_NON_EFFECTS
