"""The frontier lane's SPEC readings on post hoc rows (docs/DECISIONS.md D091).

No model call. The analysis must be the lane's own program, the lane directory
must keep its bytes, and an incomplete cell must draw no reading."""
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
        s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(s)
        sys.modules[key] = mod
        s.loader.exec_module(mod)
    return sys.modules[key]


F = _load("build_v22_frontier_posthoc")


def test_committed_report_is_what_the_builder_writes_and_the_lane_keeps_its_bytes():
    d = F.build()
    assert json.loads(F.OUT.read_text()) == json.loads(json.dumps(d))
    assert F.DOC.read_text() == F.render(d)
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "results/v22/frontier_shards"],
                           cwd=REPO, text=True, capture_output=True, check=True).stdout
    assert dirty == ""


def test_the_analysis_is_the_lanes_program_and_spec():
    d = json.loads(F.OUT.read_text())
    assert d["analysis_program"]["sha256"] == hashlib.sha256(F.ANALYZE.read_bytes()).hexdigest()
    assert d["spec_sha256"] == hashlib.sha256((F.LANE / "SPEC.md").read_bytes()).hexdigest()
    assert d["spec_sha256"] == d["spec_sha256_recorded_by_lane"]
    assert d["bootstrap"] == {"n": 10_000, "seed": 11, "interval": "percentile"}


def test_on_the_lane_files_alone_it_reproduces_the_lanes_own_analysis():
    """Pointed at the lane's shard file, the redirected program gives the
    frontier cells and contrasts of the committed analysis.json (the glm-flash
    reference cell finished after that file was written and is not compared)."""
    lane = json.loads((F.LANE / "analysis.json").read_text())
    files = sorted((F.LANE / "v22/noisy_scan").glob("*/shard-00-of-02.jsonl"))
    out = F.run_lane_analysis(files)
    for k in ("agent_v2_ledger+deepseek", "agent_v2_sql+deepseek", "ocr_rules_book4",
              "malha_rules"):
        assert out["cells"][k] == lane["cells"][k]
    for k in ("F1_book4_minus_ledger_deepseek", "context_malha_rules_minus_ledger_deepseek",
              "H2v2_sql_minus_ledger_loss", "H2v2_probe"):
        assert out[k] == lane[k]
    assert out["error_rows"] == lane["error_rows"]


def test_inputs_are_tracked_and_post_hoc_rows_start_with_the_lane_rows():
    d = json.loads(F.OUT.read_text())
    tracked = set(subprocess.run(["git", "ls-files", "results/v22"], cwd=REPO, text=True,
                                 capture_output=True, check=True).stdout.split())
    M = F._mc()
    for i in d["inputs"]:
        assert i["path"] in tracked
        assert hashlib.sha256((REPO / i["path"]).read_bytes()).hexdigest() == i["sha256"]
    for cell in M.CELLS:
        if cell.get("launcher") != "frontier":
            continue
        for s in cell["shards"]:
            post, lane = REPO / M.shard_file(cell, *s), REPO / M.lane_file(cell, *s)
            if post.exists() and lane.exists():
                assert post.read_bytes().startswith(lane.read_bytes())


def test_readings_follow_the_spec_rule_and_claim_nothing_registered():
    d = json.loads(F.OUT.read_text())
    for p in d["contrasts"].values():
        if p.get("n_paired", 0) < 27:
            assert "no reading" in p["reading"] or p["reading"] == "no paired world"
        else:
            lo, hi = p["ci95"]
            assert ("excludes 0" in p["reading"]) == (lo > 0 or hi < 0)
    assert F._reading({"n_paired": 26, "complete": False, "ci95": [1, 2]}).startswith("incomplete")
    assert F._reading({"n_paired": 30, "complete": True, "ci95": [-1, 2]}).startswith("interval inc")
    assert F._reading({"n_paired": 30, "complete": True, "ci95": [1, 2]}).startswith("positive")
    doc = F.DOC.read_text()
    assert "Post hoc and exploratory" in doc and "registers no frontier arm" in doc
    for p in ("paper/malha.tex", "README.md"):
        assert "V22_MISSING_CELLS_FRONTIER" not in (REPO / p).read_text()
