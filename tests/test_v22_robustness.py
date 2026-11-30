"""Post hoc robustness artifacts (scripts/build_v22_robustness.py): the committed
files are what the script writes from the committed rows, they agree with the
registered artifact where they overlap, and the interval helpers do what their
names say."""
from __future__ import annotations

import importlib.util
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
V22 = REPO / "results" / "v22"
OUT = V22 / "robustness"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


S = _load("build_v22_robustness")


@pytest.fixture(scope="module")
def rebuilt() -> dict:
    return S.analyse(V22 / "episodes_v22.jsonl", V22 / "prereg_v3_contrasts.json",
                     V22 / "registered_analysis.json")


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads((OUT / "robustness.json").read_text())


def test_committed_artifacts_are_current(rebuilt):
    assert (OUT / "robustness.json").read_text() == S.render(rebuilt)
    assert (OUT / "ROBUSTNESS.md").read_text() == S.markdown(rebuilt)


def test_figures_are_committed():
    names = {p.name for p in (OUT / "figures").iterdir()}
    for stem in ("figR1_world_deltas", "figR2_jackknife_influence", "figR3_interval_methods",
                 "figR4_price_sensitivity", "figR5_price_decision_map", "figR6_trimming_paths"):
        assert {f"{stem}.pdf", f"{stem}.png"} <= names


def test_registered_numbers_are_carried_not_recomputed_differently(committed):
    reg = json.loads((V22 / "registered_analysis.json").read_text())["hypotheses"]
    assert set(committed["contrasts"]) == {*reg, "H5_companion"}
    for h, e in reg.items():
        c = committed["contrasts"][h]
        assert c["post_hoc"] if "post_hoc" in c else committed["post_hoc"]
        assert c["registered"]["point"] == pytest.approx(e["primary"]["point"], abs=1e-4)
        assert c["registered"]["ci95"] == pytest.approx(e["primary"]["ci95"], abs=1e-4)
        assert c["registered"]["ci95_bca"] == pytest.approx(e["primary"]["ci95_bca"], abs=1e-4)
        assert c["registered"]["decision_percentile"] == e["decision_primary"]
        assert c["registered"]["decision_bca"] == e["decision_bca"]
        assert c["n_worlds"] == e["primary"]["n_worlds"] == len(c["worlds"])
        # leave-one-out range and sign change are the registered ones
        assert c["jackknife"]["loo_point_range"] == pytest.approx(e["primary"]["loo_range"],
                                                                  abs=1e-4)
        assert c["jackknife"]["loo_sign_change"] == e["loo_sign_change"]
        # price points: same point estimate as the registered grid, to the cent
        ga = c["price"]["registered_grid_agreement"]
        assert ga["n"] == len(e["grid"]) == ga["n_same_point"]


def test_world_rows_reproduce_the_point(committed):
    for c in committed["contrasts"].values():
        d = [w["delta"] for w in c["worlds"]]
        assert sum(d) / len(d) == pytest.approx(c["registered"]["point"], abs=1e-3)
        assert all(w["delta"] == pytest.approx(w["el_a"] - w["el_b"], abs=1e-3)
                   for w in c["worlds"])
        dist = c["distribution"]
        assert dist["n_positive"] + dist["n_negative"] + dist["n_zero"] == len(d)


def test_trimming_path_is_consistent(committed):
    for c in committed["contrasts"].values():
        for side in ("against", "toward"):
            t = c["trimming"][side]
            path = t["path"]
            assert path[0]["k_removed"] == 0 and path[0]["n_worlds"] == c["n_worlds"]
            assert path[0]["point"] == pytest.approx(c["registered"]["point"], abs=1e-3)
            assert [p["n_worlds"] for p in path] == [c["n_worlds"] - p["k_removed"] for p in path]
        sgn = 1 if c["trimming"]["observed_sign"] == "+" else -1
        ag = [p["point"] * sgn for p in c["trimming"]["against"]["path"]]
        to = [p["point"] * sgn for p in c["trimming"]["toward"]["path"]]
        assert all(a >= b - 1e-6 for a, b in itertools.pairwise(ag))
        assert all(a <= b + 1e-6 for a, b in itertools.pairwise(to))
        k = c["trimming"]["against"]["k_to_flip_sign"]
        if k is not None and k <= len(ag) - 1:
            assert ag[k] < 0 <= ag[k - 1]


def test_price_curve_is_a_line_through_the_registered_points(committed):
    for c in committed["contrasts"].values():
        grid = c["price"]["rework_grid"]
        for cur in c["price"]["by_mode_profile"].values():
            a, b = cur["intercept_mean"], cur["slope_mean_fp_difference"]
            assert cur["point"] == pytest.approx([a + b * r for r in grid], abs=0.5)
            assert all(lo <= p <= hi for lo, p, hi in
                       zip(cur["ci_lo"], cur["point"], cur["ci_hi"], strict=True))
            runs = cur["decision_runs"]
            assert runs[0]["rework_from"] == grid[0] and runs[-1]["rework_to"] == grid[-1]
        pm = c["price"]["p_autuacao_map"]
        # affine in P(autuacao) up to cent rounding of each defect's exposure
        assert pm["interpolation_residual_at_neutral_max_abs_brl"] < 1.0
        assert len(pm["decision"]) == len(pm["p_grid"])


def test_negative_and_fragile_results_stay_visible(committed):
    """What the artifact shows must not be softer than the registered file."""
    reg = json.loads((V22 / "registered_analysis.json").read_text())["hypotheses"]
    for h, e in reg.items():
        iv = committed["contrasts"][h]["intervals"]
        agree = e["decision_bca"] == e["decision_primary"]
        assert iv["percentile_vs_bca_registered_agree"] == agree
    text = (OUT / "ROBUSTNESS.md").read_text()
    assert "post hoc" in text and "registered_analysis.json" in text


# ---- helpers ---------------------------------------------------------------
def test_jackknife_matches_closed_form():
    d = np.array([1.0, 2.0, 4.0, 8.0, 16.0, -3.0])
    jk = S.jackknife(d)
    assert jk["se"] == pytest.approx(d.std(ddof=1) / np.sqrt(len(d)))
    assert jk["loo"][0] == pytest.approx((d.sum() - 1.0) / 5)
    sym = S.jackknife(np.array([-2.0, -1.0, 0.0, 1.0, 2.0]))
    assert sym["acc"] == pytest.approx(0.0, abs=1e-12)


def test_intervals_on_a_known_sample():
    rng = np.random.default_rng(0)
    d = rng.normal(5.0, 1.0, size=200)
    iv = S.all_intervals(d, 3)
    se = d.std(ddof=1) / np.sqrt(len(d))
    for m in ("percentile", "bca", "basic", "studentized", "normal_jackknife_se"):
        lo, hi = iv[m]
        assert lo < d.mean() < hi
        assert hi - lo == pytest.approx(2 * 1.96 * se, rel=0.1)
    # basic is the percentile interval reflected about the point
    assert iv["basic"][0] == pytest.approx(2 * d.mean() - iv["percentile"][1])
    assert S.all_intervals(d, 3) == iv           # deterministic per seed
    assert S.all_intervals(d, 4) != iv


def test_bca_shifts_towards_the_long_tail():
    d = np.array([0.0] * 40 + [1.0] * 15 + [50.0, 80.0, 120.0, 200.0, 400.0])
    means, _ = S.boot_means(d, 1)
    pc, bc = S.percentile_ci(means), S.bca_ci(d, means)
    assert S.jackknife(d)["acc"] > 0
    assert bc[0] > pc[0] and bc[1] > pc[1]


def test_decide_uses_the_registered_rule():
    assert S.decide("H1", [1.0, 2.0]) == "supported_direction"
    assert S.decide("H1", [-1.0, 2.0]) == "not_resolved"
    assert S.decide("H1", [-2.0, -1.0]) == "opposite_direction"
    assert S.decide("H4", [-2.0, -1.0]) == "effect_detected"
    assert S.decide("H1", None) == "no_data"
