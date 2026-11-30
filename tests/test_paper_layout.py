"""The paper source keeps its cross-references and generated-table hooks consistent."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "check_paper_layout"
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


def test_paper_source_has_no_static_layout_problem():
    m = _load()
    tex = m.uncommented((REPO / "paper" / "malha.tex").read_text())
    assert m.static_problems(tex) == []


def test_column_count_reads_wrapped_and_plain_columns():
    m = _load()
    assert m.columns("L{215pt}R{103pt}rR{90pt}l") == 5
    assert m.columns("@{}lrr@{\\hspace{2pt}}p{3cm}@{}") == 4


def test_a_hook_that_drops_a_column_is_reported():
    m = _load()
    tex = "\\vtwotwotable[lr]{tables/v22_contrasts}{x}"
    assert any("columns" in p for p in m.static_problems(tex))
