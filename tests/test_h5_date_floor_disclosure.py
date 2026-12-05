"""The post hoc date-tolerant floor (D065) is disclosed wherever H5 is summarised.

Ported at the wave-2 integration from lane `adversarial-readiness`. The numbers
and the paper paragraph/table come from the D072 digest
(tests/test_v22_posthoc_digest.py); this file keeps the documents a reader opens
first from again denying a measurement the repository holds.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ARTIFACT = REPO / "results/v22/posthoc_date_floor/date_floor_counterfactual.json"
DOCS = ["paper/malha.tex", "README.md", "docs/HANDOFF.md", "llms.txt", "paper/blog.md"]
DENIALS = [
    r"floor with (that|a second date) pattern was not (written or )?run",
    r"no floor with a second date pattern was run",
    r"floor with a second date pattern[^.]{0,80}were not built",
    r"nearest available reading of it, not a measurement",
]


def _flat(path: str) -> str:
    return " ".join((REPO / path).read_text().split())


def test_no_document_denies_a_measurement_the_repository_holds():
    assert ARTIFACT.exists()
    for doc in DOCS:
        text = _flat(doc).lower()
        for pat in DENIALS:
            assert not re.search(pat, text), (doc, pat)
        assert "post hoc" in text, doc


def test_artifact_still_says_what_the_prose_says():
    df = json.loads(ARTIFACT.read_text())
    arm = df["cell"]["primary_counterfactual_arm"]
    v = df["variants"][arm]
    c = v["contrasts_vs_agent"]["all_classes"]
    assert df["status"] == "post_hoc" and v["status"] == "post_hoc"
    assert c["decision"] == "not_resolved" and c["point"] < 0
    assert c["ci95"][0] < 0 < c["ci95"][1]
    assert c["n_a_cheaper"] > c["n_b_cheaper"]
    assert v["grid_decisions"]["date_tolerant_floor"].get("supported_direction", 0) == 0
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    h5 = reg["hypotheses"]["H5"]["primary"]
    assert abs(df["registered_h5_frozen_floor_vs_agent"]["point"] - h5["point"]) < 1e-6
    assert df["registered_h5_frozen_floor_vs_agent"]["decision"] == "supported_direction"


def test_paper_front_matter_carries_the_post_hoc_reading():
    flat = _flat("paper/malha.tex")
    abstract = flat[flat.index("\\begin{abstract}"):flat.index("\\end{abstract}")]
    assert "\\vphDateTolDelta" in abstract and "post hoc" in abstract
    for m in re.finditer(r"\\vphDateTolDelta", flat):
        window = flat[max(0, m.start() - 1500):m.end() + 300]
        assert "post hoc" in window, window[-200:]
    assert ("against a floor that parses that format, run post hoc, the contrast is not "
            "resolved in either direction (\\vphDateTolDelta{}") in flat   # contribution list
    assert "H5 is supported as registered" in flat


def test_rebuild_covers_the_cited_artifact():
    sh = (REPO / "scripts/rebuild_v22.sh").read_text()
    assert sh.index("posthoc_date_floor.py build") < sh.index("build_v22_posthoc_digest.py")
    assert sh.index("build_v22_posthoc_digest.py") < sh.index("paper/build_v22_prose.py")
