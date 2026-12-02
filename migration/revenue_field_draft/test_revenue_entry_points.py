"""DRAFT (D131, not collected from here): one injected world priced through
every entry point, on each revenue field.

Becomes `tests/test_revenue_entry_points.py` if the owner adopts
`01_mechanism.patch`. It imports `malha.eval.revenue`, so it cannot be
collected on the frozen source. `scripts/revenue_field_owner_decision.py`
runs it against a scratch copy of the source under each option and records
which tests pass; `test_defaults_agree` is the one that tells the options
apart.

No figure is typed. The world is the one `results/v22_revenue_field/
revenue_field.json` names as holding a defect whose exposure differs between
the fields; the committed losses are read from the committed rows.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from malha.eval import revenue

REPO = Path(__file__).resolve().parent.parent
REPORT = REPO / "results/v22_revenue_field/revenue_field.json"
ARMS = ("file_as_is", "flag_everything", "malha_rules")
CHOICES = (None, *revenue.FIELDS)


def _runner():
    key = "_malha_revenue_draft_runner"
    if key not in sys.modules:
        s = importlib.util.spec_from_file_location(key, REPO / "scripts/run_v2_ablation.py")
        mod = importlib.util.module_from_spec(s)
        sys.modules[key] = mod
        s.loader.exec_module(mod)
    return sys.modules[key]


@pytest.fixture(scope="module")
def target() -> dict:
    rep = json.loads(REPORT.read_text())
    hits = [(name, d["seed"]) for name, part in rep["B_exposure"].items()
            for d in part["defects_whose_exposure_differs_between_the_fields"]]
    assert hits, "the committed report names no world where the field reaches a loss"
    name, seed = hits[0]
    design = json.loads((REPO / "results/v22/design" / f"{name}.json").read_text())
    spec = next(w for w in design["worlds"] if w["seed"] == seed)
    return {"design": name, "pool": rep["C_committed_rows"][name]["pool"], **spec}


@pytest.fixture(scope="module")
def pool(target, tmp_path_factory) -> Path:
    """A one-world pool laid out the way the runner reads one."""
    from malha.forge.generator import build_world, emit
    root = tmp_path_factory.mktemp("revenue_entry_points")
    emit(build_world(target["seed"], defect_classes=target["defect_classes"],
                     lexical_profile=target["lexical_profile"]),
         root / "clean" / f"seed{target['seed']}", scan_noise="clean")
    return root


@pytest.fixture(scope="module")
def world(pool, target) -> Path:
    return pool / "clean" / f"seed{target['seed']}"


@pytest.fixture(scope="module")
def priced(pool, world, target) -> dict:
    """{entry point: {field choice: {arm: row}}}; None is the entry point's default."""
    from malha.cli import app
    r = _runner()
    out = {"malha_eval": {}, "registered_runner": {}}
    for f in CHOICES:
        args = ["eval", str(world), "--arms", ",".join(ARMS)]
        res = CliRunner().invoke(app, args + (["--revenue-field", f] if f else []))
        assert res.exit_code == 0, res.output[-400:]
        out["malha_eval"][f] = {row["arm"]: row for row in json.loads(res.stdout)}
        cfg = r.RunConfig(pool_root=pool, revenue_field=f)
        rows = [r._scripted_one({"arm": a, "noise": "clean", "seed": target["seed"], "cfg": cfg})
                for a in ARMS]
        assert not [row for row in rows if "error" in row], rows
        out["registered_runner"][f] = {row["arm"]: row for row in rows}
    return out


def _loss(row: dict) -> str:
    return str(row.get("expected_loss_brl", row.get("neutral_loss")))


def _losses(by_arm: dict) -> dict:
    return {a: _loss(row) for a, row in by_arm.items()}


def test_the_world_carries_two_different_revenues(world):
    assert revenue.read_revenue(world, "world_json") != revenue.read_revenue(world, "company_json")


def test_the_field_reaches_a_loss_in_this_world(priced):
    by = priced["malha_eval"]
    assert _losses(by["world_json"]) != _losses(by["company_json"])


@pytest.mark.parametrize("field", revenue.FIELDS)
def test_same_field_same_price_through_every_entry_point(priced, field):
    assert _losses(priced["malha_eval"][field]) == _losses(priced["registered_runner"][field])


def test_defaults_agree(priced):
    """Holds only when every entry point has the same default field."""
    assert len(set(revenue.DEFAULT.values())) == 1
    assert _losses(priced["malha_eval"][None]) == _losses(priced["registered_runner"][None])


@pytest.mark.parametrize("entry_point", ["malha_eval", "registered_runner"])
def test_the_default_is_the_declared_default(priced, entry_point):
    by = priced[entry_point]
    assert _losses(by[None]) == _losses(by[revenue.DEFAULT[entry_point]])


def test_the_historical_field_reproduces_the_committed_rows(priced, target):
    rows = [json.loads(ln) for rel in ("results/v22/episodes_v22.jsonl",
                                       "results/v22/episodes_frontier.jsonl")
            for ln in (REPO / rel).read_text().splitlines() if ln.strip()]
    hist = revenue.HISTORICAL["registered_runner"]
    for arm, row in priced["registered_runner"][hist].items():
        com = {str(r["neutral_loss"]) for r in rows
               if r.get("pool") == target["pool"] and r["seed"] == target["seed"]
               and r["noise"] == "clean" and r["arm"] == arm and "error" not in r}
        assert com == {_loss(row)}, (arm, com, _loss(row))


@pytest.mark.parametrize("entry_point", ["malha_eval", "registered_runner"])
def test_a_row_names_its_field_exactly_when_it_is_not_the_historical_one(priced, entry_point):
    for choice, by_arm in priced[entry_point].items():
        field = revenue.resolve(entry_point, choice)
        for row in by_arm.values():
            if field == revenue.HISTORICAL[entry_point]:
                assert revenue.ROW_KEY not in row
            else:
                assert row[revenue.ROW_KEY] == field


def test_a_runner_row_stores_the_revenue_it_was_priced_on(priced, world):
    for choice, by_arm in priced["registered_runner"].items():
        field = revenue.resolve("registered_runner", choice)
        for row in by_arm.values():
            assert row["receita_bruta"] == str(revenue.read_revenue(world, field))


def test_rollout_prices_on_the_named_field(target, tmp_path):
    """`malha rollout` builds its own world; its row must equal `malha eval`
    on that world and the same field."""
    from malha.cli import app
    for f in revenue.FIELDS:
        out = tmp_path / f / "rollout.json"
        res = CliRunner().invoke(app, [
            "rollout", "--seeds", str(target["seed"]), "--arms", "file_as_is",
            "--defects", ",".join(target["defect_classes"]), "--out", str(out),
            "--revenue-field", f])
        assert res.exit_code == 0, res.output[-400:]
        rep = json.loads(out.read_text())
        assert rep.get(revenue.ROW_KEY) == revenue.record("malha_rollout", f).get(revenue.ROW_KEY)
        d = out.parent / "generated" / f"seed{target['seed']}"
        ev = CliRunner().invoke(app, ["eval", str(d), "--arms", "file_as_is",
                                      "--revenue-field", f])
        assert ev.exit_code == 0, ev.output[-400:]
        assert [_loss(r) for r in rep["rows"]] == [_loss(r) for r in json.loads(ev.stdout)]


def test_an_unknown_field_is_refused(world):
    from malha.cli import app
    res = CliRunner().invoke(app, ["eval", str(world), "--revenue-field", "ledger"])
    assert res.exit_code != 0
