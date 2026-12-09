"""The machine-readable container-evidence matrix (wave-17 deepening of D224).

These tests are offline. They read tracked receipts and git objects; they build no image,
start no container and regenerate no world.
"""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V = _load("repro_pool_evidence_t", ROOT / "scripts" / "repro_pool_evidence.py")
C = V.C
W16_HEAD = "b881778410975b6e172cf2c6d17b8ab668ac1cb4"
W15_INTEGRATED_HEAD = "00df87dc626cf1664900e883d12614b96ff67a0e"
W17_INTEGRATED_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"


def _matrix():
    return json.loads(V.MATRIX.read_text())


def _rows(m):
    return {r["file"]: r for r in m["rows"]}


def test_the_pool_input_path_list_is_the_one_the_container_checker_uses():
    assert C.POOL_INPUT_PATHS == (
        "src", "taxonomy.json", "results/v22/design", "results/v22/pool",
        "scripts/verify_pool_repro.py", "scripts/generate_v22_pool.py",
        "scripts/repro_pool_env.py", "tools/repro-pool.Dockerfile",
        "tools/tesseract5-linux-64.lock", "uv.lock", "scripts/install_tesseract5.sh",
        "scripts/bootstrap.sh",
    )
    assert V.MATRIX.name == "container_evidence_matrix_w16.json"


def test_the_tracked_matrix_is_current_and_separates_exactness_input_currency_and_scope():
    assert V.check_matrix(V.MATRIX) == []
    m = _matrix()
    assert m["schema"] == V.SCHEMA
    assert m["reference"]["commit"] == W16_HEAD
    assert m["reference"]["label"] == "wave-16 integrated final head"
    rows = _rows(m)

    w17 = rows["results/repro/pool_env/container_receipt_w17.json"]
    assert w17["git_commit"] == W16_HEAD
    assert w17["outcome"] == "reproduced_sample"
    assert w17["reference_relation"] == "exact_reference_commit"
    assert w17["exact_reference_commit"] is True
    assert w17["inputs_current_at_reference"] is True
    assert w17["evidence_class"] == "exact_reference_sample_local_container"
    assert "current_input_sample_local_container" in w17["may_be_cited_as"]
    assert w17["counts_as_full_pool_reproduction"] is False
    assert "full_pool_reproduction" in w17["never_evidence_for"]
    assert "hosted_execution" in w17["never_evidence_for"]
    assert "third_party_execution" in w17["never_evidence_for"]

    w16 = rows["results/repro/pool_env/container_receipt_w16.json"]
    assert w16["git_commit"] == W15_INTEGRATED_HEAD
    assert w16["reference_relation"] == "same_inputs_as_reference"
    assert w16["exact_reference_commit"] is False
    assert w16["inputs_current_at_reference"] is True
    assert w16["evidence_class"] == "current_input_sample_local_container"
    assert "exact_reference_sample_local_container" not in w16["may_be_cited_as"]

    for name in ("results/repro/pool_env/container_receipt.json",
                 "results/repro/pool_env/container_receipt_w15.json"):
        row = rows[name]
        assert row["reference_relation"] == "inputs_changed_since_receipt"
        assert row["inputs_current_at_reference"] is False
        assert row["input_changes_at_reference"]
        assert row["evidence_class"] == "historical_sample_local_container"

    w22 = rows["results/repro/pool_env/container_receipt_w22_operator_full.json"]
    assert w22["outcome"] == "reproduced_full"
    assert w22["reference_relation"] == "same_inputs_as_reference"
    assert w22["exact_reference_commit"] is False
    assert w22["inputs_current_at_reference"] is True
    assert w22["evidence_class"] == "current_input_full_local_container"
    assert w22["counts_as_full_pool_reproduction"] is True

    w24 = rows["results/repro/pool_env/container_receipt_w24_hosted_sample.json"]
    assert w24["outcome"] == "reproduced_sample"
    assert w24["runner_kind"] == "github-actions"
    assert w24["reference_relation"] == "same_inputs_as_reference"
    assert w24["exact_reference_commit"] is False
    assert w24["inputs_current_at_reference"] is True
    assert w24["evidence_class"] == "current_input_sample_hosted_container"
    assert w24["counts_as_full_pool_reproduction"] is False
    assert "hosted_execution" not in w24["never_evidence_for"]
    assert "third_party_execution" in w24["never_evidence_for"]

    claims = m["claims"]
    assert claims["exact_reference_sample_local_container_reproduction"] is True
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["current_input_full_pool_local_container_reproduction_at_reference"] is True
    assert claims["any_tracked_full_pool_container_reproduction"] is True
    assert claims["hosted_container_reproduction_in_tracked_container_receipts"] is True
    assert claims["third_party_container_reproduction_in_tracked_container_receipts"] is False
    assert claims["sample_rows_counted_as_full_pool"] == 0
    assert "full_pool_container_reproduction" in claims["tracked_container_evidence_absent_at_reference"]
    assert "hosted_execution" not in claims["tracked_container_evidence_absent_at_reference"]
    assert "third_party_execution" in claims["tracked_container_evidence_absent_at_reference"]


def test_the_wave17_reference_matrix_keeps_current_input_and_exactness_separate():
    path = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w17.json"
    assert V.check_matrix(path) == []
    m = json.loads(path.read_text())
    assert m["reference"]["commit"] == W17_INTEGRATED_HEAD
    rows = _rows(m)
    w17 = rows["results/repro/pool_env/container_receipt_w17.json"]
    assert w17["git_commit"] == W16_HEAD
    assert w17["reference_relation"] == "same_inputs_as_reference"
    assert w17["exact_reference_commit"] is False
    assert w17["inputs_current_at_reference"] is True
    assert w17["evidence_class"] == "current_input_sample_local_container"
    assert w17["counts_as_full_pool_reproduction"] is False
    w22 = rows["results/repro/pool_env/container_receipt_w22_operator_full.json"]
    assert w22["reference_relation"] == "same_inputs_as_reference"
    assert w22["exact_reference_commit"] is False
    assert w22["evidence_class"] == "current_input_full_local_container"

    claims = m["claims"]
    assert claims["exact_reference_sample_local_container_reproduction"] is False
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["current_input_full_pool_local_container_reproduction_at_reference"] is True
    assert claims["hosted_container_reproduction_in_tracked_container_receipts"] is True
    assert claims["third_party_container_reproduction_in_tracked_container_receipts"] is False
    assert "full_pool_container_reproduction" in claims["tracked_container_evidence_absent_at_reference"]
    assert "hosted_execution" not in claims["tracked_container_evidence_absent_at_reference"]
    assert "third_party_execution" in claims["tracked_container_evidence_absent_at_reference"]
    w24 = rows["results/repro/pool_env/container_receipt_w24_hosted_sample.json"]
    assert w24["runner_kind"] == "github-actions"
    assert w24["evidence_class"] == "current_input_sample_hosted_container"
    assert w24["counts_as_full_pool_reproduction"] is False


def test_the_wave23_reference_matrix_makes_the_hosted_row_input_current_but_not_exact():
    path = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w23.json"
    m = json.loads(path.read_text())
    assert m["reference"]["commit"] == "811a912bd6594648034bf5be738e4c2973ff6bb4"
    rows = {r["file"]: r for r in m["rows"]}
    w24 = rows["results/repro/pool_env/container_receipt_w24_hosted_sample.json"]
    assert w24["reference_relation"] == "same_inputs_as_reference"
    assert w24["input_changes_at_reference"] == []
    assert w24["inputs_current_at_reference"] is True
    assert w24["exact_reference_commit"] is False
    assert w24["evidence_class"] == "current_input_sample_hosted_container"
    assert w24["counts_as_full_pool_reproduction"] is False
    claims = m["claims"]
    assert claims["exact_reference_sample_local_container_reproduction"] is False
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["hosted_container_reproduction_in_tracked_container_receipts"] is True
    assert claims["third_party_container_reproduction_in_tracked_container_receipts"] is False


def test_the_wave24_reference_matrix_makes_the_hosted_full_row_exact_without_making_it_local_or_independent():
    path = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w24.json"
    assert V.check_matrix(path) == []
    m = json.loads(path.read_text())
    assert m["reference"]["commit"] == "b19087098e62f84b787a640edf77c242f09b812b"
    rows = {r["file"]: r for r in m["rows"]}
    row = rows["results/repro/pool_env/container_receipt_w24_hosted_full.json"]
    assert row["reference_relation"] == "exact_reference_commit"
    assert row["exact_reference_commit"] is True
    assert row["inputs_current_at_reference"] is True
    assert row["runner_kind"] == "github-actions"
    assert row["effective_scope"] == "full"
    assert row["evidence_class"] == "exact_reference_full_hosted_container"
    assert row["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in row["never_evidence_for"]
    assert "other_machines" in row["never_evidence_for"]
    claims = m["claims"]
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["exact_reference_full_pool_hosted_container_reproduction"] is True
    assert claims["exact_reference_full_pool_container_reproduction_any_runner"] is True
    assert claims["current_input_full_pool_hosted_container_reproduction_at_reference"] is True
    assert "full_pool_container_reproduction" not in claims["tracked_container_evidence_absent_at_reference"]
    assert "third_party_execution" in claims["tracked_container_evidence_absent_at_reference"]

    misattributed = copy.deepcopy(m)
    misattributed["claims"]["exact_reference_full_pool_local_container_reproduction"] = True
    assert V.semantic_problems(misattributed)
    hidden = copy.deepcopy(m)
    hidden["claims"]["exact_reference_full_pool_hosted_container_reproduction"] = False
    assert V.semantic_problems(hidden)


def test_the_wave25_reference_matrix_makes_the_wave25_hosted_full_row_exact_and_the_wave24_row_nonexact():
    path = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w25.json"
    assert V.check_matrix(path) == []
    m = json.loads(path.read_text())
    assert m["reference"]["commit"] == "888beb69f653aeb1b3b4a30112df14af17df563c"
    rows = {r["file"]: r for r in m["rows"]}
    row = rows["results/repro/pool_env/container_receipt_w25_hosted_full.json"]
    assert row["reference_relation"] == "exact_reference_commit"
    assert row["exact_reference_commit"] is True
    assert row["inputs_current_at_reference"] is True
    assert row["runner_kind"] == "github-actions"
    assert row["effective_scope"] == "full"
    assert row["evidence_class"] == "exact_reference_full_hosted_container"
    assert row["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in row["never_evidence_for"]
    assert "other_machines" in row["never_evidence_for"]
    prior = rows["results/repro/pool_env/container_receipt_w24_hosted_full.json"]
    assert prior["reference_relation"] == "same_inputs_as_reference"
    assert prior["exact_reference_commit"] is False
    assert prior["evidence_class"] == "current_input_full_hosted_container"
    claims = m["claims"]
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["exact_reference_full_pool_hosted_container_reproduction"] is True
    assert claims["exact_reference_full_pool_container_reproduction_any_runner"] is True
    assert claims["current_input_full_pool_hosted_container_reproduction_at_reference"] is True
    assert "full_pool_container_reproduction" not in claims["tracked_container_evidence_absent_at_reference"]
    assert "third_party_execution" in claims["tracked_container_evidence_absent_at_reference"]


def test_the_wave26_reference_matrix_makes_the_wave26_hosted_full_row_exact_and_the_wave25_row_nonexact():
    path = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w26.json"
    assert V.check_matrix(path) == []
    m = json.loads(path.read_text())
    assert m["reference"]["commit"] == "537ea1fefc3de9433682fb43659dba851e30799f"
    rows = {r["file"]: r for r in m["rows"]}
    row = rows["results/repro/pool_env/container_receipt_w26_hosted_full.json"]
    assert row["reference_relation"] == "exact_reference_commit"
    assert row["exact_reference_commit"] is True
    assert row["inputs_current_at_reference"] is True
    assert row["runner_kind"] == "github-actions"
    assert row["effective_scope"] == "full"
    assert row["evidence_class"] == "exact_reference_full_hosted_container"
    assert row["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in row["never_evidence_for"]
    assert "other_machines" in row["never_evidence_for"]
    prior = rows["results/repro/pool_env/container_receipt_w25_hosted_full.json"]
    assert prior["reference_relation"] == "same_inputs_as_reference"
    assert prior["exact_reference_commit"] is False
    assert prior["evidence_class"] == "current_input_full_hosted_container"
    claims = m["claims"]
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["exact_reference_full_pool_hosted_container_reproduction"] is True
    assert claims["exact_reference_full_pool_container_reproduction_any_runner"] is True
    assert claims["current_input_full_pool_hosted_container_reproduction_at_reference"] is True
    assert "full_pool_container_reproduction" not in claims["tracked_container_evidence_absent_at_reference"]
    assert "third_party_execution" in claims["tracked_container_evidence_absent_at_reference"]


def test_the_wave27_reference_matrix_makes_the_wave27_hosted_full_row_exact_and_the_wave26_row_historical():
    path = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w27.json"
    assert V.check_matrix(path) == []
    m = json.loads(path.read_text())
    assert m["reference"]["commit"] == "758b382ee96fedc8392300fed3824c673b568267"
    rows = {r["file"]: r for r in m["rows"]}
    row = rows["results/repro/pool_env/container_receipt_w27_hosted_full.json"]
    assert row["reference_relation"] == "exact_reference_commit"
    assert row["exact_reference_commit"] is True
    assert row["inputs_current_at_reference"] is True
    assert row["runner_kind"] == "github-actions"
    assert row["effective_scope"] == "full"
    assert row["evidence_class"] == "exact_reference_full_hosted_container"
    assert row["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in row["never_evidence_for"]
    assert "other_machines" in row["never_evidence_for"]
    prior = rows["results/repro/pool_env/container_receipt_w26_hosted_full.json"]
    assert prior["reference_relation"] == "inputs_changed_since_receipt"
    assert prior["exact_reference_commit"] is False
    assert prior["input_changes_at_reference"] == [
        "scripts/install_tesseract5.sh", "tools/repro-pool.Dockerfile"]
    assert prior["evidence_class"] == "historical_full_hosted_container"
    claims = m["claims"]
    assert claims["exact_reference_full_pool_local_container_reproduction"] is False
    assert claims["exact_reference_full_pool_hosted_container_reproduction"] is True
    assert claims["exact_reference_full_pool_container_reproduction_any_runner"] is True
    assert claims["current_input_full_pool_hosted_container_reproduction_at_reference"] is True
    assert "full_pool_container_reproduction" not in claims["tracked_container_evidence_absent_at_reference"]
    assert "third_party_execution" in claims["tracked_container_evidence_absent_at_reference"]


def test_the_wave28_reference_matrix_makes_the_wave28_local_full_row_exact_and_never_hosted_or_third_party():
    path = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w28.json"
    assert V.check_matrix(path) == []
    m = json.loads(path.read_text())
    assert m["reference"]["commit"] == "a7066b25c494e364eba3c0190b08c62b2af612f7"
    rows = {r["file"]: r for r in m["rows"]}
    row = rows["results/repro/pool_env/container_receipt_w28_local_full.json"]
    assert row["reference_relation"] == "exact_reference_commit"
    assert row["exact_reference_commit"] is True
    assert row["runner_kind"] == "local"
    assert row["effective_scope"] == "full"
    assert row["evidence_class"] == "exact_reference_full_local_container"
    assert row["counts_as_full_pool_reproduction"] is True
    assert row["exact_inspected_image_reference"] is True
    assert row["receipt_problems"] == []
    for never in ("hosted_execution", "third_party_execution", "other_machines",
                  "commits_later_than_the_receipt"):
        assert never in row["never_evidence_for"]
    prior = rows["results/repro/pool_env/container_receipt_w27_hosted_full.json"]
    assert prior["exact_reference_commit"] is False
    assert prior["evidence_class"] != "exact_reference_full_hosted_container"
    claims = m["claims"]
    assert claims["exact_reference_full_pool_local_container_reproduction"] is True
    assert claims["exact_reference_full_pool_hosted_container_reproduction"] is False
    assert claims["third_party_container_reproduction_in_tracked_container_receipts"] is False
    assert "third_party_execution" in claims["tracked_container_evidence_absent_at_reference"]


def test_a_hosted_reproduction_row_is_not_local_or_third_party_and_is_aggregated():
    m = copy.deepcopy(_matrix())
    row = _rows(m)["results/repro/pool_env/container_receipt_w17.json"]
    row["runner_kind"] = "github-actions"
    row["evidence_class"] = "exact_reference_sample_hosted_container"
    row["may_be_cited_as"] = ["exact_reference_sample_hosted_container",
                              "current_input_sample_hosted_container"]
    row["never_evidence_for"].remove("hosted_execution")
    row["never_evidence_for"].remove("third_party_execution")
    assert V.semantic_problems(m)  # a self-hosted row still cannot drop the third-party exclusion

    row["never_evidence_for"].append("third_party_execution")
    m["claims"]["exact_reference_sample_local_container_reproduction"] = False
    m["claims"]["exact_reference_sample_hosted_container_reproduction"] = True
    m["claims"]["hosted_container_reproduction_in_tracked_container_receipts"] = True
    assert V.semantic_problems(m) == []
    m["claims"]["hosted_container_reproduction_in_tracked_container_receipts"] = False
    assert V.semantic_problems(m)
    row["evidence_class"] = "exact_reference_sample_local_container"
    m["claims"]["hosted_container_reproduction_in_tracked_container_receipts"] = True
    assert V.semantic_problems(m)


def test_the_renderer_is_deterministic_and_the_semantic_guards_reject_promotion():
    m = V.build_matrix(W16_HEAD, "wave-16 integrated final head")
    assert m == _matrix()
    assert V.semantic_problems(m) == []

    promoted = copy.deepcopy(m)
    row = _rows(promoted)["results/repro/pool_env/container_receipt_w17.json"]
    row["counts_as_full_pool_reproduction"] = True
    assert V.semantic_problems(promoted)

    exact_full = copy.deepcopy(m)
    exact_full["claims"]["exact_reference_full_pool_local_container_reproduction"] = True
    assert V.semantic_problems(exact_full)

    exact_by_name = copy.deepcopy(m)
    row = _rows(exact_by_name)["results/repro/pool_env/container_receipt_w16.json"]
    row["evidence_class"] = "exact_reference_sample_local_container"
    assert V.semantic_problems(exact_by_name)

    hosted = copy.deepcopy(m)
    row = _rows(hosted)["results/repro/pool_env/container_receipt_w17.json"]
    row["never_evidence_for"].remove("hosted_execution")
    assert V.semantic_problems(hosted)


def test_a_stale_or_edited_matrix_is_rejected(tmp_path):
    stale = copy.deepcopy(_matrix())
    stale["claims"]["exact_reference_sample_local_container_reproduction"] = False
    path = tmp_path / "matrix.json"
    path.write_text(json.dumps(stale, indent=1) + "\n")
    bad = V.check_matrix(path)
    assert bad
    assert any("not the deterministic rendering" in b for b in bad)

    absent = copy.deepcopy(_matrix())
    absent["reference"]["commit"] = "0" * 40
    path.write_text(json.dumps(absent, indent=1) + "\n")
    assert V.check_matrix(path)
