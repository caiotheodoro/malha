"""Legacy v2 seed 521 (D059's failing gate rerun): the root cause, pinned.

These tests characterise a failure; none of them makes it pass. The oracle,
the engine and the generator are imported unmodified. `clean` worlds only, so
no Tesseract is needed.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "results" / "repro" / "legacy_v2_seed521_diagnosis.json"
J100 = "j100_vs_i155_break"


def _load():
    spec = importlib.util.spec_from_file_location(
        "diagnose_legacy_seed521", ROOT / "scripts" / "diagnose_legacy_seed521.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def diag():
    return _load()


@pytest.fixture(scope="module")
def fresh(diag):
    """Seed 521 built now, by the generator in this tree."""
    return diag.probe_seed(521)


@pytest.fixture(scope="module")
def artifact():
    return json.loads(ARTIFACT.read_text())


def _draws(trace):
    return [(d["method"], json.dumps(d["arg"])) for d in trace]


def test_current_generator_fails_the_gate_on_seed_521(fresh):
    """The failure D059 recorded is real and is exactly one unrecovered defect."""
    assert fresh["gate"]["agreement_is_one"] is False
    assert (fresh["gate"]["found"], fresh["gate"]["total"]) == (2, 3)
    assert fresh["gate"]["missed_classes"] == [J100]


def test_the_missed_break_sits_on_a_row_the_invariant_never_reads(fresh):
    (j,) = fresh["j100_defects"]
    assert j["row_is_analytic_account"] is False
    assert j["recovered_by_oracle"] is False
    # INV-J100-I155 only compares J100 rows that are analytic I050 accounts
    assert fresh["engine_inv_j100_i155_keys"] == []
    assert 0 < fresh["n_nonzero_j100_rows_not_analytic"] < fresh["n_nonzero_j100_rows"]


def test_the_break_is_in_the_rendered_file(fresh):
    """The defect was rendered: the aggregate row disagrees with the December
    I155 closings below it by exactly the injected amount. Diagnostic
    recomputation, not an oracle verdict."""
    (j,) = fresh["j100_defects"]
    (m,) = fresh["aggregate_rollup_mismatches"]
    assert m["cod_agl"] == j["cod_agl"]
    assert Decimal(m["abs_gap"]) == Decimal(j["vl_doc"])


def test_committed_legacy_rows_carry_a_different_break(diag, fresh):
    """Same seed, same class, another row: the legacy world had the break on an
    analytic account. The current tree does not regenerate that world."""
    committed = diag.committed_legacy_defects()[521]
    (legacy,) = [d for d in committed if d["defect_class"] == J100]
    (now,) = fresh["j100_defects"]
    assert legacy["params"]["cod_agl"] != now["cod_agl"]
    assert sorted(d["defect_class"] for d in committed) == sorted(fresh["defect_classes"])
    assert fresh["defects"] != committed


def test_one_extra_draw_shifts_the_shared_injection_stream(fresh, artifact):
    """Legacy trees draw randint(2, 8) for the delivery stamp straight after
    the unbalanced-entry draws. The current tree first draws a `choice` among
    the planned canhotos, so every later draw, the J100 row included, reads a
    different part of the same stream."""
    now = _draws(fresh["injection_rng_draws"])
    legacy_traces = {name: _draws(t["injection_rng_draws"])
                     for name, t in artifact["focus"]["by_tree"].items()
                     if name != "worktree"}
    assert legacy_traces
    for name, old in legacy_traces.items():
        assert len(now) == len(old) + 1, name
        i = next(k for k, (a, b) in enumerate(zip(old, now)) if a != b)
        assert now[i][0] == "choice" and old[i] == ("randint", "[2, 8]"), name
        assert now[:i] + now[i + 1:] == old, name
        # the last draw is the J100 row, over the same number of candidates
        assert now[-1] == old[-1] and now[-1][0] == "choice"


def test_artifact_matches_this_tree(fresh, artifact):
    """No transcribed numbers: the committed worktree entry is what the probe
    returns now."""
    committed = artifact["focus"]["by_tree"]["worktree"]
    for key in committed:
        if key == "defects_equal_committed_legacy_rows":
            continue
        assert committed[key] == fresh[key], key


def test_artifact_legacy_trees_reproduce_the_committed_rows(artifact):
    pool = artifact["legacy_pool_501_530"]
    legacy = [n for n in pool if n != "worktree"]
    assert legacy, "artifact built without any historical tree"
    for name in legacy:
        assert pool[name]["seeds"] == 30
        assert pool[name]["seeds_whose_defects_equal_committed_legacy_rows"] == 30, name
        assert pool[name]["gate_failing_seeds"] == [], name
        assert pool[name]["j100_defect_on_non_analytic_row"] == [], name
        assert set(pool[name]["gen_versions"]) <= {"2.0", "2.1"}
    now = pool["worktree"]
    assert now["gen_versions"] == ["2.2"]
    assert now["gate_failing_seeds"] == [521]
    assert now["seeds_whose_defects_equal_committed_legacy_rows"] < 30
    assert 521 in now["seeds_whose_defects_differ_from_committed_legacy_rows"]


def test_artifact_agrees_with_the_two_gate_files(artifact):
    """The passing legacy gate and the failing rerun both stay as committed."""
    assert json.loads((ROOT / "results" / "v2" / "oracle_gate.json").read_text()) == {
        "n_worlds": 90, "n_fail": 0, "failures": []}
    rerun = json.loads((ROOT / "results" / "repro" / "legacy_v2_gate_rerun.json").read_text())
    assert rerun["n_fail"] == 3
    assert {f[1] for f in rerun["failures"]} == {521}
    assert rerun["gen_versions"] == {"2.2": 90}
    assert artifact["inputs"]["regenerated_gate_rerun_failures"] == rerun["failures"]


def test_tracing_proxy_does_not_disturb_the_stream(diag):
    """The observer must not be the cause: a traced build equals a plain one."""
    from malha.forge.generator import build_world
    plain = json.loads(json.dumps(build_world(521, defect_classes=None)["defects"], default=str))
    assert diag.probe_seed(521)["defects"] == plain


def test_historical_tree_regenerates_the_committed_world_defects(diag, tmp_path):
    """Run the gen 2.0 tree (`prereg-v2`) itself. Skipped on a clone without
    the tag; the committed artifact carries the same comparison."""
    commit = diag._resolve("prereg-v2")
    if commit is None:
        pytest.skip("tag prereg-v2 not present in this clone")
    diag._export_src(commit, tmp_path)
    row = diag._run_probe(tmp_path / "src", [521])[521]
    assert row["gen_version"] == "2.0"
    assert row["defects"] == diag.committed_legacy_defects()[521]
    assert row["gate"]["agreement_is_one"] is True
    (j,) = row["j100_defects"]
    assert j["row_is_analytic_account"] and j["recovered_by_oracle"]


def test_probe_cli_emits_one_row():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "diagnose_legacy_seed521.py"),
                        "probe", "--seeds", "521"], capture_output=True, text=True,
                       check=False, cwd=ROOT)
    assert r.returncode == 0 and json.loads(r.stdout)["seed"] == 521


def test_removing_the_extra_draw_from_the_stream_restores_the_legacy_row(diag, fresh, artifact):
    """Causal check, on the observer and not on src/: when the one draw the
    legacy trees do not make is answered from a side stream, the current tree
    picks the legacy J100 row again and the gate recovers it."""
    old = _draws(next(t["injection_rng_draws"]
                      for n, t in artifact["focus"]["by_tree"].items() if n != "worktree"))
    now = _draws(fresh["injection_rng_draws"])
    i = next(k for k, (a, b) in enumerate(zip(old, now)) if a != b)
    cf = diag.probe_seed(521, divert_draw=i)
    (legacy,) = [d for d in diag.committed_legacy_defects()[521] if d["defect_class"] == J100]
    (j,) = cf["j100_defects"]
    assert j["cod_agl"] == legacy["params"]["cod_agl"]
    assert j["vl_doc"] == legacy["params"]["vl_doc"]
    assert j["row_is_analytic_account"] and j["recovered_by_oracle"]
    assert cf["gate"]["agreement_is_one"] is True
    committed = artifact["focus"]["counterfactual_without_the_extra_draw"]
    assert committed["run"] and committed["diverted_draw"] == i
    assert committed["j100_defects"] == cf["j100_defects"]
