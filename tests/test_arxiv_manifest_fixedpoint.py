"""Mutation and ordering controls for the arXiv-manifest dependency fixed point."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "arxiv_manifest_fixedpoint"
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


def test_scratch_mutations_catch_the_two_stale_modes_and_the_positive_fixed_point():
    m = _load()
    rehearsal = m.mutation_rehearsal()
    assert rehearsal["all_pass"] is True
    by_id = {r["id"]: r for r in rehearsal["rows"]}
    assert by_id["valid_fixture_is_a_static_fixed_point"]["pass"] is True
    assert by_id["used_macro_movement_names_file_and_pruning_record"]["pass"] is True
    assert by_id["pruning_record_movement_is_named_without_a_file_staleness"]["pass"] is True
    assert by_id["independent_pruning_recomputation_is_byte_stable"]["pass"] is True


def test_refresh_invokes_downstream_steps_only_after_upstream_is_committed(monkeypatch):
    m = _load()
    calls = []

    def pdf():
        calls.append("pdf")

    def runner(cmd, cwd=REPO):
        calls.append("verify")
        class R:
            returncode = 0
            stdout = ""
            stderr = ""
        return R()

    monkeypatch.setattr(m, "upstream_problems", lambda: ["paper sources are uncommitted"])
    assert m.refresh(runner=runner, pdf_builder=pdf) == 2
    assert calls == []

    monkeypatch.setattr(m, "upstream_problems", list)
    monkeypatch.setattr(m, "static_in", lambda paper: (0, "ok"))
    assert m.refresh(runner=runner, pdf_builder=pdf) == 0
    assert calls == ["pdf", "verify"]


def test_dependency_order_places_provenance_then_pdf_then_manifest_then_preflight():
    m = _load()
    order = [r["step"] for r in m.dependency_order()]
    assert order == ["provenance_source_commit", "paper_pdf", "arxiv_manifest",
                     "paper_preflight_and_release_layers"]
    assert "never by hand-editing hashes" in order_text(m)


def order_text(m) -> str:
    return "\n".join(r["must_be"] for r in m.dependency_order())


def test_report_records_no_volatile_downstream_byte_pins():
    report = _load().build_report()
    assert report["current_state"]["volatile_byte_pins"] == []
    assert "sha256" not in report["current_state"]


def test_committed_fixedpoint_report_is_current_and_passes():
    assert _load().check_report() == []
