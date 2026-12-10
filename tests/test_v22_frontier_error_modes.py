"""The post hoc frontier error-mode breakdown (docs/DECISIONS.md D091).

No model call. The artifact is mechanical evidence decomposition, never a hand
audit verdict or a registered reading.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    key = f"_malha_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


E = _load("build_v22_frontier_error_modes")


def test_committed_error_mode_report_is_what_the_builder_writes():
    d = E.build()
    assert json.loads(E.OUT.read_text()) == json.loads(json.dumps(d))
    assert E.DOC.read_text() == E.render(d)


def test_inputs_are_tracked_and_hashed_and_the_scorer_control_is_clean():
    d = json.loads(E.OUT.read_text())
    tracked = set(
        subprocess.run(
            ["git", "ls-files", "results/v22"], cwd=REPO, text=True, capture_output=True, check=True
        ).stdout.split()
    )
    for item in d["inputs"]:
        assert item["path"] in tracked
        assert hashlib.sha256((REPO / item["path"]).read_bytes()).hexdigest() == item["sha256"]
    assert d["scorer_control"]["stored_tp_fp_fn_mismatches"] == []
    assert d["scorer_control"]["rows_selected"] > 0


def test_tables_are_internally_consistent_and_sql_is_not_promoted():
    d = json.loads(E.OUT.read_text())
    for row in d["arms"].values():
        assert row["episodes"] > 0
        assert row["tp"] + row["fn"] == sum(
            cell["total"] for cell in row["recall_by_defect_class"].values()
        )
        assert sum(row["false_positive_by_claimed_class"].values()) == row["fp"]
        assert sum(row["missed_by_defect_class"].values()) == row["fn"]
    sql = d["arms"]["agent_v2_sql+deepseek"]
    assert sql["complete_under_frontier_spec"] is False
    doc = E.DOC.read_text()
    assert "not a hand audit" in doc and "not a registered reading" in doc
    assert "incomplete SQL+deepseek cell" in doc
    for path in ("paper/malha.tex", "README.md"):
        assert "FRONTIER_ERROR_MODES" not in (REPO / path).read_text()


def test_the_small_matcher_uses_class_and_anchor_not_class_alone():
    row = {
        "defects": [
            {
                "defect_class": "scan_value_alteration",
                "anchors": [{"file": "x", "record": "C100", "key": "1"}],
                "params": {},
            }
        ],
        "findings": [
            {
                "defect_class": "scan_value_alteration",
                "citations": [{"file": "x", "record": "C100", "key": "2"}],
            }
        ],
    }
    matched, fp = E.match_row(row)
    assert matched == set() and fp == [0]
    row["findings"][0]["citations"][0]["key"] = "1"
    matched, fp = E.match_row(row)
    assert matched == {0} and fp == []
