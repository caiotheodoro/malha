"""The post hoc report of cells measured after the freeze (docs/DECISIONS.md D081).

No model call. The committed report must be what the builder writes from the
committed rows, the rows must sit outside the sealed inputs and the lane
directories, and nothing in it may read as a registered decision."""
from __future__ import annotations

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


B = _load("build_v22_missing_cells_measured")
M = B.M


def test_committed_report_is_what_the_builder_writes():
    d = B.build()
    assert json.loads(B.OUT.read_text()) == json.loads(json.dumps(d))
    assert B.DOC.read_text() == B.render(d)


def test_post_hoc_rows_are_tracked_and_outside_sealed_inputs_and_lanes():
    tracked = set(subprocess.run(["git", "ls-files", "results/v22"], cwd=REPO, text=True,
                                 capture_output=True, check=True).stdout.split())
    d = json.loads(B.OUT.read_text())
    sealed = (REPO / "results/v22/episodes_v22.jsonl").read_text()
    for c in d["cells"]:
        for f in c["post_hoc_rows"].get("files", []):
            assert f.startswith("results/v22/missing_cells/measured/") and f in tracked
        if c["post_hoc_rows"].get("seeded_from_lane"):
            continue
        # the sealed merged file holds no row of a cell that was measured post hoc
        for ln in sealed.splitlines():
            if c["arm"] in ln and f'"{c["noise"]}"' in ln:
                r = json.loads(ln)
                assert not (r["arm"] == c["arm"] and r["noise"] == c["noise"]
                            and r["pool"] == c["pool"])


def test_report_draws_no_decision_and_matches_the_ledger():
    d = json.loads(B.OUT.read_text())
    plan = {c["id"]: c for c in json.loads((REPO / M.PLAN).read_text())["cells"]}
    for c in d["cells"]:
        assert (c["ok"], c["planned"], c["complete"]) == (
            plan[c["id"]]["ok"], plan[c["id"]]["planned"], plan[c["id"]]["complete"])
        assert c["n_worlds_scored"] <= c["planned"]
    for c in d["contrasts"]:
        assert c["evidential_status"].startswith("post hoc")
        assert not {"decision", "supported", "holm", "p_holm"} & set(c)
    doc = B.DOC.read_text()
    assert "post hoc and secondary" in doc and "no decision is drawn" in doc
    # the paper and the README do not cite the post hoc report as a result
    for p in ("paper/malha.tex", "README.md"):
        assert "V22_MISSING_CELLS_MEASURED" not in (REPO / p).read_text()
