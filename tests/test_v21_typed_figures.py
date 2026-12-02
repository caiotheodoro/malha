"""The v2.1 figures typed in README.md and in the paper's abstract (D149).

The v2.2 section of the README is held to results/v22/SUMMARY.md by
tests/test_v22_analysis_scripts.py. The v2.1 block above it and the second paragraph of
the abstract carry BRL figures typed by hand, and no test read them. Each one is read
here against results/v2/analysis.json, the file scripts/build_v2_tables.py writes the
legacy tables from. Nothing is rebuilt: a figure that the file does not hold fails.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
A = json.loads((REPO / "results/v2/analysis.json").read_text())
GRID = A["grid"]["neutral_r250"]
NOISES = ("clean", "mild_scan", "noisy_scan")


def brl(x: float) -> str:
    return f"{round(x):,}"


def triple(arm: str) -> list[str]:
    return [brl(GRID[f"{arm}|{n}"]["mean_loss"]) for n in NOISES]


def readme_block() -> str:
    text = (REPO / "README.md").read_text()
    return text[text.index("### v2.1, legacy pool only"):text.index("## Deterministic floors matter")]


def abstract() -> str:
    tex = (REPO / "paper/malha.tex").read_text()
    body = tex[tex.index(r"\begin{abstract}"):tex.index(r"\end{abstract}")]
    return body.replace("{,}", ",").replace(r"\$", "$")


def amounts(text: str) -> list[str]:
    return re.findall(r"R\$([0-9][0-9,]*)", text)


def test_every_brl_amount_of_the_readme_v21_block_is_a_figure_of_the_analysis_file():
    c = A["contrasts"]["agentv1postd042_minus_agent_v2_vlm+glm-flash|clean"]
    v1 = brl(GRID["agent_v1_postd042+glm-flash|clean"]["mean_loss"])
    floor, agent = triple("ocr_rules_book4"), triple("agent_v2_vlm+glm-flash")
    block = readme_block()
    assert f"**R${' / R$'.join(floor)}**" in block
    assert f"**R${' / R$'.join(agent)}**" in block
    assert f"**R${v1}/world** versus **R${agent[0]}**" in block
    lo, hi = (brl(x) for x in c["ci95"])
    assert f"**+R${brl(c['point'])} [+{lo}, +{hi}]**" in block
    assert c["n_worlds"] == GRID["agent_v1_postd042+glm-flash|clean"]["n_worlds"] == 30
    # no amount in the block that the lines above did not account for
    assert sorted(set(amounts(block))) == sorted({*floor, *agent, v1, brl(c["point"])})
    assert f"**{A['n_rows']:,} scored episodes** in `results/v2/analysis.json`" in block


def test_the_abstract_quotes_the_same_legacy_figures():
    floor, agent = triple("ocr_rules_book4"), triple("agent_v2_vlm+glm-flash")
    text = " ".join(abstract().split())
    assert f"prices at R${'/R$'.join(floor)} across clean/mild/noisy versus R${'/R$'.join(agent)}" in text
    assert f"({A['n_rows']:,} scored episodes)" in text
    # the abstract's other figures are macros a generator writes; a typed BRL amount that
    # is not one of the six would be a figure no file is named for
    assert set(amounts(text)) <= {*floor, *agent}


def test_negative_control_a_changed_digit_is_not_a_figure_of_the_file():
    floor = triple("ocr_rules_book4")
    wrong = readme_block().replace(f"R${floor[2]}", "R$4,938")
    assert f"**R${' / R$'.join(floor)}**" not in wrong
    assert "4,938" in amounts(wrong) and "4,938" not in {brl(v["mean_loss"]) for v in GRID.values()}
