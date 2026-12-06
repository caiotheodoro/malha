"""D268: dependency-aware regeneration of the builder-pinned Hugging Face proofs."""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hf_builder_cascade as bc
import hf_offline_proof as op


def fake_scan(*, cross_stale=(), offline_stale=(), cross_bad=(), offline_bad=()) -> dict:
    rows = []
    for spec in bc.node_specs():
        stale = {"cross_gzip": tuple(cross_stale), "offline_proof": tuple(offline_stale)}[spec["name"]]
        bad = {"cross_gzip": list(cross_bad), "offline_proof": list(offline_bad)}[spec["name"]]
        rows.append({
            "name": spec["name"],
            "outputs_sha256": {p: "0" * 64 for p in (spec["receipt"], spec["note"])},
            "missing_outputs": [],
            "builders_sha256_now": {p: "1" * 64 for p in spec["builders"]},
            "builders_sha256_pinned": {p: "1" * 64 for p in spec["builders"]},
            "stale_builders": list(stale),
            "native_bad": bad,
            "depends_on": spec["depends_on"],
            "index_source_commit": None,
            "measured_source_commit": None,
        })
    return {"schema": bc.SCAN_SCHEMA, "decision": bc.DECISION,
            "inputs_sha256": {p: "2" * 64 for p in bc.INPUTS},
            "node_specs": bc.node_specs(), "nodes": rows}


def test_the_graph_is_small_ordered_and_dependency_explicit():
    assert [n["name"] for n in bc.node_specs()] == ["cross_gzip", "offline_proof"]
    cross, proof = bc.node_specs()
    assert cross["depends_on"] == []
    assert proof["depends_on"] == ["cross_gzip"]
    assert "scripts/release_ordering.py" in proof["builders"]
    assert "scripts/release_ordering.py" not in cross["builders"]
    assert proof["measure"][:3] == ["python", "scripts/hf_offline_proof.py", "measure"]
    assert proof["measure"][-2:] == ["--jobs", "2"]


def test_a_changed_cross_gzip_builder_cascades_downstream():
    pl = bc.plan_from_scan(fake_scan(cross_stale=("scripts/build_hf_artifacts.py",)))
    assert [n["name"] for n in pl["nodes"]] == ["cross_gzip", "offline_proof"]
    assert pl["dirty"]["cross_gzip"] == ["a pinned builder changed"]
    assert pl["dirty"]["offline_proof"] == [
        "downstream of `cross_gzip`, which is being regenerated"]


def test_a_release_ordering_change_selects_only_the_offline_proof():
    pl = bc.plan_from_scan(fake_scan(offline_stale=("scripts/release_ordering.py",)))
    assert [n["name"] for n in pl["nodes"]] == ["offline_proof"]
    assert pl["dirty"]["offline_proof"] == ["a pinned builder changed"]


def test_a_clean_scan_is_already_the_fixed_point():
    pl = bc.plan_from_scan(fake_scan())
    assert pl == {"fixed_point": True, "nodes": [], "dirty": {}}


def test_a_package_measurement_of_another_source_commit_is_dirty_and_cascades():
    sc = fake_scan()
    for row in sc["nodes"]:
        row["index_source_commit"] = "a" * 40
        row["measured_source_commit"] = "b" * 40
    pl = bc.plan_from_scan(sc)
    assert [n["name"] for n in pl["nodes"]] == ["cross_gzip", "offline_proof"]
    assert pl["dirty"]["cross_gzip"] == [
        "the real package measurement is not of the committed index's source commit"]
    assert pl["dirty"]["offline_proof"] == [
        "the real package measurement is not of the committed index's source commit",
        "downstream of `cross_gzip`, which is being regenerated"]


def test_the_loop_runs_dependency_order_and_rescans_to_a_fixed_point():
    state = {"cross_stale": True}

    def scan_fn(root):
        return fake_scan(cross_stale=("scripts/build_hf_artifacts.py",) if state["cross_stale"] else ())

    def measure_fn(root, spec):
        if spec["name"] == "cross_gzip":
            state["cross_stale"] = False
        return {"node": spec["name"], "command": spec["measure"], "exit": 0,
                "stdout_tail": "", "stderr_tail": ""}

    r = bc.run_cascade(Path("/unused"), scan_fn=scan_fn, measure_fn=measure_fn)
    assert r["fixed_point"] is True and r["error"] is None
    assert [a["node"] for a in r["actions"]] == ["cross_gzip", "offline_proof"]
    assert r["manual_hash_edits"] == 0 and r["uploaded"] is False
    assert r["final_plan"]["fixed_point"] is True


def test_a_failed_measurement_stops_before_downstream_and_writes_no_success():
    calls = []

    def scan_fn(root):
        return fake_scan(cross_stale=("scripts/build_hf_artifacts.py",))

    def measure_fn(root, spec):
        calls.append(spec["name"])
        return {"node": spec["name"], "command": spec["measure"],
                "exit": 1 if spec["name"] == "cross_gzip" else 0,
                "stdout_tail": "", "stderr_tail": "failed"}

    r = bc.run_cascade(Path("/unused"), scan_fn=scan_fn, measure_fn=measure_fn)
    assert calls == ["cross_gzip"]
    assert r["fixed_point"] is False and "exited 1" in r["error"]
    assert "stops rather than editing a hash" in r["error"]


def test_offline_proof_measurement_accepts_a_bounded_attack_row_worker_count():
    sig = inspect.signature(op.measure)
    assert "jobs" in sig.parameters
    assert inspect.signature(op.attack_rows).parameters["jobs"].default == 4


def test_committed_cascade_receipt_is_the_current_fixed_point():
    assert bc.receipt_problems(ROOT) == []
    r = json.loads((ROOT / bc.RECEIPT).read_text())
    assert r["fixed_point"] is True and r["manual_hash_edits"] == 0 and r["uploaded"] is False
    assert [a["exit"] for a in r["actions"]] == [0] * len(r["actions"])
    assert all(a["command"][0] == "python" for a in r["actions"])
    assert "stdout_tail" not in json.dumps(r) and str(ROOT) not in json.dumps(r)
