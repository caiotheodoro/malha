"""The false-positive audit frame (D064): population, sample, sheets, verdict intake
and the post hoc bound, checked against the committed rows and artifacts."""
from __future__ import annotations

import csv
import importlib.util
import json
import random
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "results" / "v22" / "fp_audit"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


A = _load("build_v22_fp_audit")


@pytest.fixture(scope="module")
def rows():
    return A.load_rows()


@pytest.fixture(scope="module")
def pop(rows):
    return A.population(rows, A.H.load_texture()[0])


@pytest.fixture(scope="module")
def sample(pop):
    return A.draw_sample(pop)


@pytest.fixture(scope="module")
def art():
    return json.loads((OUT / "fp_audit.json").read_text())


def test_population_is_the_scorers_count(rows, pop):
    agents = [r for r in rows if r.get("arm_kind") == "api"]
    assert agents
    assert len(pop) == sum(len(A.H.false_positives(r)) for r in agents)
    assert len(pop) == sum(r["fp"] for r in agents)
    assert {x["category"] for x in pop} <= {c for c, _ in A.CATEGORIES}
    assert all(x["prepass_row_found"] for x in pop)


def test_committed_population_matches(pop, sample):
    lines = [json.loads(x) for x in (OUT / "fp_population.jsonl").read_text().splitlines()]
    assert [x["fp_id"] for x in lines] == [x["fp_id"] for x in pop]
    assert {x["fp_id"] for x in lines if x["sampled"]} == set(sample)


def test_sample_ignores_row_order_and_respects_design(pop, sample):
    shuffled = pop[:]
    random.Random(7).shuffle(shuffled)
    assert A.draw_sample(shuffled) == sample
    sizes: dict[str, int] = {}
    for x in pop:
        k = f"{x['cell']}|{x['category']}"
        sizes[k] = sizes.get(k, 0) + 1
    got: dict[str, int] = {}
    for s in sample.values():
        got[s["stratum"]] = got.get(s["stratum"], 0) + 1
    assert set(got) == set(sizes)
    for k, n in sizes.items():
        assert got[k] == A.stratum_n(n)
        assert got[k] == n or got[k] >= A.MIN_PER_STRATUM
    assert sorted(s["audit_order"] for s in sample.values()) == list(range(1, len(sample) + 1))


def test_stratum_n():
    assert [A.stratum_n(n) for n in (0, 1, 10, 11, 33, 34, 100)] == [0, 1, 10, 10, 10, 11, 30]


def test_sheets_are_blind_and_empty(sample):
    for name in ("sheet_primary.csv", "sheet_reliability.csv"):
        text = (OUT / "sheets" / name).read_text()
        rows_ = list(csv.DictReader(text.splitlines()))
        assert list(rows_[0]) == A.SHEET_COLUMNS
        assert not {"arm", "cell", "category", "stratum"} & set(rows_[0])
        assert all(r["verdict"] == r["auditor"] == r["date"] == "" for r in rows_)
        assert {r["fp_id"] for r in rows_} <= set(sample)
        for marker in ("agent_v2", "glm", "deepseek", "inherited_prepass"):
            assert marker not in text, (name, marker)
    primary = list(csv.DictReader((OUT / "sheets/sheet_primary.csv").read_text().splitlines()))
    assert {r["fp_id"] for r in primary} == set(sample)
    key = list(csv.DictReader((OUT / "sheets/key.csv").read_text().splitlines()))
    assert {r["fp_id"] for r in key} == set(sample)


def test_no_verdict_means_not_done(art, sample, tmp_path):
    assert art["hand_audit"]["status"] == "not_done"
    assert art["hand_audit"]["n_verdicts"] == 0
    assert not list((OUT / "verdicts").glob("*.csv"))
    assert A.hand_audit(tmp_path, sample, [])["status"] == "not_done"
    assert "Not done" in (OUT / "REPORT.md").read_text()
    assert "not audited" in (REPO / "paper/tables/v22_fp_audit_cells.tex").read_text()


def _sheet(tmp_path, name, rows_):
    with (tmp_path / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=A.SHEET_COLUMNS)
        w.writeheader()
        for r in rows_:
            w.writerow({c: r.get(c, "") for c in A.SHEET_COLUMNS})


@pytest.mark.parametrize("bad", [
    {"fp_id": "nope", "verdict": "false_claim", "auditor": "x"},
    {"verdict": "looks fine", "auditor": "x"},
    {"verdict": "false_claim", "auditor": ""},
])
def test_bad_verdicts_are_refused(sample, tmp_path, bad):
    _sheet(tmp_path, "x.csv", [{"fp_id": next(iter(sample)), **bad}])
    with pytest.raises(SystemExit):
        A.read_verdicts(tmp_path, sample)


def test_duplicate_verdict_is_refused(sample, tmp_path):
    i = next(iter(sample))
    _sheet(tmp_path, "x.csv", [{"fp_id": i, "verdict": "false_claim", "auditor": "x"}] * 2)
    with pytest.raises(SystemExit):
        A.read_verdicts(tmp_path, sample)


def test_synthetic_verdicts_flow_through_the_estimator(pop, sample, tmp_path):
    """Synthetic sheets in a temp directory exercise the intake; they are not an audit
    and nothing here is written to the repository."""
    cells = sorted({x["cell"] for x in pop})
    ids = sorted(sample)
    _sheet(tmp_path, "one.csv", [{"fp_id": i, "verdict": "false_claim", "auditor": "one"}
                                 for i in ids])
    rel = [i for i in ids if sample[i]["reliability_subsample"]]
    _sheet(tmp_path, "two.csv", [{"fp_id": i, "verdict": "false_claim", "auditor": "two"}
                                 for i in rel[: len(rel) // 2]]
           + [{"fp_id": i, "verdict": ""} for i in rel[len(rel) // 2:]])
    h = A.hand_audit(tmp_path, sample, cells)
    assert h["status"] == "complete" and h["auditors"] == ["one", "two"]
    assert h["by_auditor"]["one"]["n"] == len(sample)
    assert h["by_auditor"]["two"]["n"] == len(rel) // 2
    assert h["by_auditor"]["one"]["counts"] == {"false_claim": len(sample)}
    assert "one|two" in h["agreement"]
    (tmp_path / "two.csv").unlink()
    _sheet(tmp_path, "one.csv", [{"fp_id": ids[0], "verdict": "undecidable", "auditor": "one"}])
    assert A.hand_audit(tmp_path, sample, cells)["status"] == "partial"


def test_bound_starts_at_the_registered_numbers(art):
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())
    fc = art["forgiven_contrasts"]
    assert fc
    for h, e in fc.items():
        assert e["status"] == "post_hoc"
        steps = e["steps"]
        assert [s["q"] for s in steps] == [float(q) for q in A.FORGIVEN_SHARES]
        assert steps[0]["decision"] == reg["hypotheses"][h]["decision_primary"] \
            == e["registered_decision"]
        pts = [s["point"] for s in steps]
        if e["agent_sides"] == ["a"]:
            assert pts == sorted(pts, reverse=True), h
        elif e["agent_sides"] == ["b"]:
            assert pts == sorted(pts), h


def test_paper_uses_both_tables_and_keeps_the_caveat():
    tex = (REPO / "paper/malha.tex").read_text()
    for t in ("v22_fp_audit_cells", "v22_fp_audit_bound"):
        assert f"tables/{t}" in tex
        assert (REPO / "paper/tables" / f"{t}.tex").read_text() \
            == (REPO / "results/v22/tables" / f"{t}.tex").read_text()
    assert tex.count("not audited by hand") >= 2
    assert "no verdict of an auditor enters any number" in " ".join(tex.split())


def test_committed_artifacts_are_current():
    assert A.main(["--check"]) == 0
