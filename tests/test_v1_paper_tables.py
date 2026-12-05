"""The five legacy v1 paper tables are exact copies of a fresh derivation."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "build_v1_paper_tables"
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


def test_committed_v1_tables_and_manifest_are_a_fresh_derivation():
    assert _load().problems() == []


def test_every_derived_copy_is_byte_identical_to_the_paper_copy():
    m = _load()
    tables = m.build_tables()
    assert sorted(tables) == sorted(m.TABLE_NAMES)
    for name, body in tables.items():
        assert (m.OUT / name).read_text() == body
        assert (m.PAPER_TABLES / name).read_text() == body


def test_manifest_hashes_inputs_not_the_whole_append_only_decision_log():
    manifest = json.loads((REPO / "results/v1/table_derivation.json").read_text())
    inputs = manifest["inputs"]
    assert "docs/DECISIONS.md#D018" in inputs
    assert "docs/DECISIONS.md" not in inputs
    assert set(manifest["tables"]) == set(_load().TABLE_NAMES)


def test_check_reports_a_changed_paper_copy(tmp_path, monkeypatch):
    m = _load()
    tables = tmp_path / "tables"
    tables.mkdir()
    for name in m.TABLE_NAMES:
        body = (m.PAPER_TABLES / name).read_text()
        if name == "headline.tex":
            body = body + "% drift\n"
        (tables / name).write_text(body)
    monkeypatch.setattr(m, "PAPER_TABLES", tables)
    assert any("paper/tables/headline.tex" in p for p in m.problems())


def test_a_partial_hydrogen_episode_is_not_silently_reused(monkeypatch):
    """The union row exists only because the committed episodes are binary.

    A middle loss could mean either defect was caught; guessing would invent the
    number the table reports.  The derivation must fail closed instead.
    """
    m = _load()
    import copy
    h = json.loads(m.H2.read_text())
    first_world = h["rows"][0]["world_id"]
    for row in h["rows"]:
        if row["arm"] == "gemini-hydrogen" and row["world_id"] == first_world:
            row["episode_losses"][0] = "1.00"
    original = m.load_json
    monkeypatch.setattr(m, "load_json", lambda path: copy.deepcopy(h) if path == m.H2 else original(path))
    try:
        m.headline()
    except ValueError as e:
        assert "cannot be reconstructed exactly" in str(e)
    else:
        raise AssertionError("a partial episode was silently interpreted")
