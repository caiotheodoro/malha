"""The paper's date line is not earlier than a decision the paper cites (D149).

At the wave-8 head the line ended with 30 November 2026 while the text cited D101 and
D126 by number, entries dated 1 and 2 December, and CITATION.cff and .zenodo.json
carried the same earlier date. scripts/paper_preflight.py holds that the three dates
are equal; nothing held them to the text. This reads the source only: it compiles
nothing and does not say the committed PDF was rebuilt (make arxiv-check does).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")


def last_date(line: str) -> str:
    d, m, y = re.findall(r"(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})", line)[-1]
    return f"{y}-{MONTHS.index(m) + 1:02d}-{int(d):02d}"


def date_line(tex: str) -> str:
    return re.search(r"^\\date\{(.*)\}\s*$", tex, re.MULTILINE).group(1)


def decision_dates() -> dict[str, str]:
    heads = re.findall(r"^## (D\d{3})\b.*\((\d{4}-\d{2}-\d{2})\)\s*$",
                       (REPO / "docs/DECISIONS.md").read_text(), re.MULTILINE)
    return dict(heads)


def cited(tex: str) -> set[str]:
    return set(re.findall(r"\bD\d{3}\b", tex))


def latest_cited(tex: str) -> tuple[str, str]:
    dates = decision_dates()
    return max((dates[d], d) for d in cited(tex) if d in dates)


def test_the_date_line_is_not_earlier_than_the_newest_decision_the_text_cites():
    tex = (REPO / "paper/malha.tex").read_text()
    newest, entry = latest_cited(tex)
    assert last_date(date_line(tex)) >= newest, (entry, newest, date_line(tex))


def test_the_citation_metadata_carries_the_same_date():
    iso = last_date(date_line((REPO / "paper/malha.tex").read_text()))
    cff = re.search(r"^date-released: (\S+)$", (REPO / "CITATION.cff").read_text(), re.MULTILINE).group(1)
    assert cff == iso
    assert json.loads((REPO / ".zenodo.json").read_text())["publication_date"] == iso


def test_negative_control_the_line_of_the_wave_8_head_is_earlier_than_what_it_cited():
    tex = (REPO / "paper/malha.tex").read_text()
    old = "First version 25 November 2026; corrected draft 30 November 2026"
    assert last_date(old) == "2026-11-30" < latest_cited(tex)[0]
    assert {"D101", "D126"} <= cited(tex)
