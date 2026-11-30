"""Generate the numbers the hand-written v2.2 prose in paper/malha.tex is allowed to use.

Owner: paper/. Reads committed artifacts only and writes

  paper/tables/v22_prose_macros.tex   \\newcommand definitions (one per number)
  paper/tables/v22_perworld.tex       per-world split of the H1-H4 and floor-vs-hybrid contrasts
  paper/tables/v22_replication.tex    v2.1 claims next to the same contrast on the regenerated pool
  paper/tables/v22_h5_date_floor.tex  H5 against the post hoc format-tolerant date floor (D065)
  paper/tables/v22_prose_numbers.json everything above, unrounded, for audit

The H5-by-class macros (\\vttHfiveSurface*, \\vttHfiveSem*, \\vttHfiveNoSurf*, ...) are read
from results/v22/h5_decomposition.json (scripts/build_v22_h5.py; docs/DECISIONS.md D058).

The \\vttHfiveDateTol* macros and v22_h5_date_floor.tex are read from
results/v22/posthoc_date_floor/date_floor_counterfactual.json (scripts/posthoc_date_floor.py;
docs/DECISIONS.md D065, cited from the paper by D068). Every such number is post hoc.

Inputs: results/v22/episodes_v22.jsonl, results/v22/registered_analysis.json,
results/v2/analysis.json. Contrasts that the registered analysis does not carry are
computed with scripts/build_v22_registered.py::contrast, i.e. the same scorer, world
means, bootstrap seed and resample count as the registered ones. Nothing here is a
registered contrast unless it is copied from registered_analysis.json; everything
else is post hoc and is labelled so in the paper.

Run from the repository root:  uv run python paper/build_v22_prose.py
"""
from __future__ import annotations

import importlib.util
import json
import statistics
import sys
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "paper" / "tables"
EPISODES = REPO / "results/v22/episodes_v22.jsonl"
REGISTERED = REPO / "results/v22/registered_analysis.json"
LEGACY = REPO / "results/v2/analysis.json"
DATE_FLOOR = REPO / "results/v22/posthoc_date_floor/date_floor_counterfactual.json"
SELF = "paper/build_v22_prose.py"

FLOOR = "ocr_rules_book4"
HYBRID = "agent_v2_vlm_book4+glm-flash"
VLM_AGENT = "agent_v2_vlm+glm-flash"
FIXED_AGENT = "agent_v2_fixed+glm-flash"
VLM_FLOOR = "ocr_rules_book4_vlm"
DESKEW = "ocr_rules_book4_deskew"
REOCR = "ocr_rules_book4_reocr"
NAIVE = "ocr_rules"
ENGINE = "malha_rules"
NOISE = "noisy_scan"
REWORK = Decimal(250)


def _load_registered_module():
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_paper_v22_registered", REPO / "scripts" / "build_v22_registered.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_paper_v22_registered"] = mod
    spec.loader.exec_module(mod)
    return mod


def brl(x: float, sign: bool = True) -> str:
    v = int(Decimal(str(x)).quantize(Decimal(1), rounding="ROUND_HALF_EVEN"))
    s = f"{abs(v):,}".replace(",", "{,}")
    if sign:
        return ("$-$" if v < 0 else "+") + s
    return ("$-$" if v < 0 else "") + s


def ci(c) -> str:
    return f"[{brl(c[0])}, {brl(c[1])}]"


def tt(arm: str) -> str:
    return "\\texttt{" + arm.replace("_", "\\_") + "}"


def main() -> int:
    R = _load_registered_module()
    rows = R.load_pool_rows(EPISODES)["v22"]
    reg = json.loads(REGISTERED.read_text())
    legacy = json.loads(LEGACY.read_text())
    numbers: dict = {"generated_by": SELF,
                     "inputs": [str(p.relative_to(REPO)) for p in (EPISODES, REGISTERED, LEGACY)]}

    def con(a, b, slice_name="all"):
        c = R.contrast(rows, "v22", a, b, NOISE, slice_name, "permissive")
        assert c["status"] == "ok", (a, b, c)
        c["n_tied"] = c["n_worlds"] - c["n_nonzero"]
        return c

    # ---- registered contrasts: copied, and cross-checked against a recomputation
    hyp = {h: reg["hypotheses"][h] for h in ("H1", "H2", "H3", "H4", "H5")}
    for h in ("H1", "H2", "H3", "H4"):
        p = hyp[h]["primary"]
        c = con(p["a"], p["b"], p["slice"])
        assert abs(c["point"] - p["point"]) < 1e-6 and c["n_worlds"] == p["n_worlds"], h
        assert (c["n_positive"], c["n_negative"]) == (p["n_positive"], p["n_negative"]), h

    # ---- per-world rows for the hybrid against each floor
    def by_seed(arm):
        out = {}
        for r in rows:
            if r["arm"] == arm and r["noise"] == NOISE:
                assert r["seed"] not in out, "k=1 expected"
                out[r["seed"]] = r
        return out

    fl, hy = by_seed(FLOOR), by_seed(HYBRID)
    shared = sorted(set(fl) & set(hy))
    h1 = hyp["H1"]["primary"]
    assert len(shared) == h1["n_worlds"]
    d = {s: Decimal(fl[s]["neutral_loss"]) - Decimal(hy[s]["neutral_loss"]) for s in shared}
    assert abs(float(sum(d.values()) / len(d)) - h1["point"]) < 1e-6
    extra_tp = {s: hy[s]["tp"] - fl[s]["tp"] for s in shared}
    extra_fp = {s: hy[s]["fp"] - fl[s]["fp"] for s in shared}
    assert min(extra_tp.values()) >= 0 and min(extra_fp.values()) >= 0
    pos = [s for s in shared if d[s] > 0]
    neg = [s for s in shared if d[s] < 0]
    assert (len(pos), len(neg)) == (h1["n_positive"], h1["n_negative"])
    assert all(extra_tp[s] == 0 for s in neg) and all(extra_tp[s] >= 1 for s in pos)
    # exposure removed by the extra catches, with false positives priced at zero
    miss = lambda r: Decimal(r["neutral_loss"]) - REWORK * r["fp"]
    saved = {s: miss(fl[s]) - miss(hy[s]) for s in shared}
    assert all(saved[s] == 0 for s in shared if extra_tp[s] == 0)
    breakeven = sum(saved.values()) / Decimal(sum(extra_fp.values()))
    ranked = sorted(shared, key=lambda s: abs(d[s]), reverse=True)
    wo_top3 = [d[s] for s in ranked[3:]]
    oracle_failed = set(reg["guards"]["pool"]["oracle_failed_seeds"]) if "pool" in reg["guards"] \
        else set(hyp["H1"]["guards"]["pool"]["oracle_failed_seeds"])
    lost_h = h1["lost_worlds_b"]
    grid = hyp["H1"]["grid"]
    dec = [g["decision"] for g in grid.values()]

    numbers["H1"] = {
        "point": h1["point"], "ci95": h1["ci95"], "ci95_bca": h1["ci95_bca"],
        "n_worlds": h1["n_worlds"], "expected_worlds": h1["expected_worlds"],
        "hybrid_cheaper": len(pos), "floor_cheaper": len(neg),
        "tied": len(shared) - len(pos) - len(neg), "sign_test_p": h1["sign_test_p"],
        "median_delta": float(statistics.median(d.values())),
        "extra_tp_total": sum(extra_tp.values()), "extra_fp_total": sum(extra_fp.values()),
        "extra_fp_min_in_floor_cheaper": min(extra_fp[s] for s in neg),
        "extra_fp_max_in_floor_cheaper": max(extra_fp[s] for s in neg),
        "gain_min_in_hybrid_cheaper": float(min(saved[s] for s in pos)),
        "gain_max_in_hybrid_cheaper": float(max(saved[s] for s in pos)),
        "largest_gain_seed": max(pos, key=lambda s: saved[s]),
        "largest_gain_seed_oracle_failed": max(pos, key=lambda s: saved[s]) in oracle_failed,
        "breakeven_fp_price": float(breakeven),
        "mean_without_3_largest": float(sum(wo_top3) / len(wo_top3)),
        "grid": grid, "grid_supported": dec.count("supported_direction"),
        "grid_opposite": dec.count("opposite_direction"),
        "grid_not_resolved": dec.count("not_resolved"),
        "lost_hybrid_worlds": lost_h,
        "lost_hybrid_worlds_where_floor_misses": [s for s in lost_h if fl[s]["fn"] > 0],
        "verdict": hyp["H1"]["verdict"], "decision_bca": hyp["H1"]["decision_bca"],
    }

    # ---- post hoc contrasts used in prose
    post = {
        "deskew_minus_hybrid": con(DESKEW, HYBRID),
        "vlmfloor_minus_hybrid": con(VLM_FLOOR, HYBRID),
        "naive_minus_vlmagent": con(NAIVE, VLM_AGENT),
        "naive_minus_fixedagent": con(NAIVE, FIXED_AGENT),
        "fixed_minus_vlm_all": con(FIXED_AGENT, VLM_AGENT),
        "engine_minus_vlmagent": con(ENGINE, VLM_AGENT),
        "engine_minus_fixedagent": con(ENGINE, FIXED_AGENT),
        "book4_minus_vlmagent": con(FLOOR, VLM_AGENT),
        "book4_minus_fixedagent": con(FLOOR, FIXED_AGENT),
    }
    regc = {h: con(hyp[h]["primary"]["a"], hyp[h]["primary"]["b"], hyp[h]["primary"]["slice"])
            for h in ("H1", "H2", "H3", "H4")}
    keep = ("a", "b", "slice", "point", "ci95", "ci95_bca", "n_worlds", "n_positive",
            "n_negative", "n_tied", "sign_test_p")
    numbers["post_hoc"] = {k: {x: v[x] for x in keep} for k, v in post.items()}
    numbers["registered_recomputed"] = {k: {x: v[x] for x in keep} for k, v in regc.items()}

    # ---- VLM-transcript floor against the perfect-text ceiling
    def tally(arm, noise):
        sel = [r for r in rows if r["arm"] == arm and r["noise"] == noise]
        return {"worlds": len(sel), "tp": sum(r["tp"] for r in sel), "fp": sum(r["fp"] for r in sel),
                "fn": sum(r["fn"] for r in sel),
                "by_seed": {r["seed"]: r["neutral_loss"] for r in sel}}
    vf, fc = tally(VLM_FLOOR, NOISE), tally(FLOOR, "clean")
    numbers["vlm_floor"] = {
        "noisy": {k: vf[k] for k in ("worlds", "tp", "fp", "fn")},
        "book4_clean": {k: fc[k] for k in ("worlds", "tp", "fp", "fn")},
        "worlds_identical_loss": sum(1 for s in vf["by_seed"] if vf["by_seed"][s] == fc["by_seed"].get(s)),
    }
    assert vf["tp"] + vf["fn"] == reg_total(reg, hyp)

    # ---- legacy (v2.1) claims being re-tested
    numbers["legacy"] = find_legacy(legacy)
    numbers["H5"] = {"status": hyp["H5"]["primary"].get("status"), "verdict": hyp["H5"]["verdict"]}

    write_outputs(numbers, post, regc)
    return 0


def reg_total(reg, hyp):
    g = reg["guards"]["pool"] if "pool" in reg["guards"] else hyp["H1"]["guards"]["pool"]
    return g["oracle_found_total"]["noisy_scan"][1]


LEGACY_KEYS = {
    "naive_minus_vlmagent_noisy": ("contrasts", "ocr_minus_agent_v2_vlm+glm-flash|noisy_scan"),
    "fixed_minus_vlm_scan_noisy": ("scan_slice_contrasts", "fixed_minus_vlm+glm-flash|noisy_scan"),
    "fixed_minus_vlm_all_noisy": ("contrasts", "fixed_minus_vlm+glm-flash|noisy_scan"),
    "engine_minus_vlmagent_noisy": ("contrasts", "rules_minus_agent_v2_vlm+glm-flash|noisy_scan"),
    "book4_minus_vlmagent_noisy": ("contrasts", "book4_minus_agent_v2_vlm+glm-flash|noisy_scan"),
}


def find_legacy(legacy: dict) -> dict:
    """The v2.1 legacy-pool contrasts that v2.2 re-tests, by key in results/v2/analysis.json."""
    out = {}
    for name, (block, key) in LEGACY_KEYS.items():
        c = legacy[block][key]
        out[name] = {"key": f"{block}.{key}", "point": c["point"], "ci95": c["ci95"],
                     "n_worlds": c["n_worlds"]}
    return out


def write_outputs(numbers: dict, post: dict, regc: dict) -> None:
    H = numbers["H1"]
    L = numbers["legacy"]
    P = numbers["post_hoc"]
    Rg = numbers["registered_recomputed"]
    head = (f"% auto-generated by {SELF} from results/v22/episodes_v22.jsonl, "
            "results/v22/registered_analysis.json, results/v2/analysis.json — do not hand-edit\n")
    words = {"not_resolved": "not resolved", "supported_direction": "supported",
             "supported": "supported", "opposite_direction": "opposite direction"}
    m: dict[str, str] = {}
    m["HoneDelta"] = brl(H["point"]); m["HoneCI"] = ci(H["ci95"]); m["HoneBCa"] = ci(H["ci95_bca"])
    m["HoneN"] = str(H["n_worlds"]); m["HoneExpected"] = str(H["expected_worlds"])
    m["HoneVerdict"] = words.get(H["verdict"], H["verdict"].replace("_", " "))
    m["HoneHybridCheaper"] = str(H["hybrid_cheaper"]); m["HoneFloorCheaper"] = str(H["floor_cheaper"])
    m["HoneTied"] = str(H["tied"]); m["HoneNonTied"] = str(H["hybrid_cheaper"] + H["floor_cheaper"])
    m["HoneMedian"] = brl(H["median_delta"])
    m["HoneExtraTP"] = str(H["extra_tp_total"]); m["HoneExtraFP"] = str(H["extra_fp_total"])
    m["HoneFPperTP"] = f"{H['extra_fp_total'] / H['extra_tp_total']:.0f}"
    m["HoneFPmin"] = str(H["extra_fp_min_in_floor_cheaper"])
    m["HoneFPmax"] = str(H["extra_fp_max_in_floor_cheaper"])
    m["HoneGainMin"] = brl(H["gain_min_in_hybrid_cheaper"], sign=False)
    m["HoneGainMax"] = brl(H["gain_max_in_hybrid_cheaper"], sign=False)
    m["HoneBreakEven"] = brl(H["breakeven_fp_price"], sign=False)
    m["HoneWithoutTopThree"] = brl(H["mean_without_3_largest"])
    g = H["grid"]["neutral_r1500"]
    m["HoneHighFPDelta"] = brl(g["point"]); m["HoneHighFPCI"] = ci(g["ci95"])
    m["HoneGridSupported"] = str(H["grid_supported"]); m["HoneGridOpposite"] = str(H["grid_opposite"])
    m["HoneGridUnresolved"] = str(H["grid_not_resolved"])
    m["HoneLost"] = str(len(H["lost_hybrid_worlds"]))
    m["HoneLostFloorMisses"] = str(len(H["lost_hybrid_worlds_where_floor_misses"]))
    for key, pre in (("deskew_minus_hybrid", "DeskewHybrid"), ("vlmfloor_minus_hybrid", "VlmFloorHybrid"),
                     ("naive_minus_vlmagent", "NaiveVlm"), ("naive_minus_fixedagent", "NaiveFixed"),
                     ("fixed_minus_vlm_all", "FixedVlmAll"), ("engine_minus_vlmagent", "EngineVlm"),
                     ("engine_minus_fixedagent", "EngineFixed"),
                     ("book4_minus_vlmagent", "BookVlm"), ("book4_minus_fixedagent", "BookFixed")):
        c = P[key]
        m[pre + "Delta"] = brl(c["point"]); m[pre + "CI"] = ci(c["ci95"]); m[pre + "N"] = str(c["n_worlds"])
        m[pre + "ACheaper"] = str(c["n_negative"]); m[pre + "BCheaper"] = str(c["n_positive"])
        m[pre + "Tied"] = str(c["n_tied"])
    for h, pre in (("H2", "Htwo"), ("H3", "Hthree"), ("H4", "Hfour")):
        c = Rg[h]
        m[pre + "Delta"] = brl(c["point"]); m[pre + "CI"] = ci(c["ci95"]); m[pre + "N"] = str(c["n_worlds"])
        m[pre + "ACheaper"] = str(c["n_negative"]); m[pre + "BCheaper"] = str(c["n_positive"])
        m[pre + "Tied"] = str(c["n_tied"])
    v = numbers["vlm_floor"]
    m["VlmFloorTP"] = str(v["noisy"]["tp"]); m["VlmFloorFP"] = str(v["noisy"]["fp"])
    m["VlmFloorFN"] = str(v["noisy"]["fn"]); m["VlmFloorInjected"] = str(v["noisy"]["tp"] + v["noisy"]["fn"])
    m["VlmFloorSameAsClean"] = str(v["worlds_identical_loss"]); m["VlmFloorWorlds"] = str(v["noisy"]["worlds"])
    m["LegacyEngineVlmDelta"] = brl(L["engine_minus_vlmagent_noisy"]["point"])
    m["LegacyEngineVlmCI"] = ci(L["engine_minus_vlmagent_noisy"]["ci95"])
    m["LegacyNaiveVlmDelta"] = brl(L["naive_minus_vlmagent_noisy"]["point"])
    m["LegacyNaiveVlmCI"] = ci(L["naive_minus_vlmagent_noisy"]["ci95"])
    m["LegacyFixedVlmScanDelta"] = brl(L["fixed_minus_vlm_scan_noisy"]["point"])
    m["LegacyFixedVlmScanCI"] = ci(L["fixed_minus_vlm_scan_noisy"]["ci95"])
    # H5 and the retry sensitivity come straight from the generated artifacts
    reg = json.loads((REPO / "results/v22/registered_analysis.json").read_text())["hypotheses"]
    e5, c5 = reg["H5"], reg["H5"]["primary"]
    if c5["status"] == "ok":
        w5 = json.loads((REPO / "results/v22/analysis_posthoc.json").read_text())[
            "registered_per_world"]["H5"]
        k5 = w5["counts_shared_worlds"]
        cc = e5["companion"]["contrast"]
        gd = [g["decision"] for g in e5["grid"].values()]
        m["HfiveDelta"] = brl(c5["point"]); m["HfiveCI"] = ci(c5["ci95"])
        m["HfiveN"] = str(c5["n_worlds"]); m["HfiveExpected"] = str(c5["expected_worlds"])
        m["HfiveVerdict"] = words.get(e5["verdict"], e5["verdict"].replace("_", " "))
        m["HfiveAgentCheaper"] = str(w5["n_b_cheaper"]); m["HfiveFloorCheaper"] = str(w5["n_a_cheaper"])
        m["HfiveTied"] = str(w5["n_tied"]); m["HfiveMedian"] = brl(w5["median_delta"])
        m["HfiveFloorTP"] = f"{k5['tp_a']:.0f}"; m["HfiveFloorFP"] = f"{k5['fp_a']:.0f}"
        m["HfiveAgentTP"] = f"{k5['tp_b']:.0f}"; m["HfiveAgentFP"] = f"{k5['fp_b']:.0f}"
        m["HfiveInjected"] = f"{k5['tp_a'] + k5['fn_a']:.0f}"
        m["HfiveBreakEven"] = brl(w5["breakeven_fp_rework_brl"], sign=False)
        m["HfiveGridSupported"] = str(gd.count("supported_direction"))
        m["HfiveGridCells"] = str(len(gd))
        m["HfiveGridUnresolved"] = str(gd.count("not_resolved"))
        m["HfiveGridOpposite"] = str(gd.count("opposite_direction"))
        m["HfiveHolm"] = f"{e5['holm']['perm_p_holm']:.3f}"
        m["HfiveSignP"] = f"{c5['sign_test_p']:.2f}"
        m["HfiveCompDelta"] = brl(cc["point"]); m["HfiveCompCI"] = ci(cc["ci95"])
        m["HfiveCompN"] = str(cc["n_worlds"])
        m["HfiveFloorEL"] = brl(c5["mean_a_shared"], sign=False)
        m["HfiveAgentEL"] = brl(c5["mean_b_shared"], sign=False)
    # H5 by class: results/v22/h5_decomposition.json (scripts/build_v22_h5.py, D058)
    h5p = REPO / "results/v22/h5_decomposition.json"
    if c5["status"] == "ok" and h5p.exists():
        d5 = json.loads(h5p.read_text())
        assert abs(d5["contrasts"]["registered_all_classes"]["point"] - c5["point"]) < 1e-6
        g5, k5c, pc5 = d5["groups"], d5["contrasts"], d5["per_class"]
        sur = d5["class_kinds"]["surface_form"][0]
        m["HfiveSurfaceClass"] = tt(sur)
        m["HfiveSurfaceN"] = str(pc5[sur]["defects"])
        m["HfiveSurfaceFloorTP"] = str(pc5[sur]["tp_a"]); m["HfiveSurfaceAgentTP"] = str(pc5[sur]["tp_b"])
        m["HfiveSurfaceShare"] = brl(g5["surface_form"]["contribution_to_delta_per_world"])
        m["HfiveSurfacePct"] = f"{100 * g5['surface_form']['share_of_delta']:.0f}"
        m["HfiveSemTP"] = str(d5["semantic_recall"]["b"][0]); m["HfiveSemN"] = str(d5["semantic_recall"]["b"][1])
        m["HfiveSemFloorTP"] = str(d5["semantic_recall"]["a"][0])
        m["HfiveSemShare"] = brl(g5["semantic"]["contribution_to_delta_per_world"])
        m["HfiveSemFP"] = str(g5["semantic"]["fp_b"])
        m["HfiveOtherShare"] = brl(g5["other"]["contribution_to_delta_per_world"])
        m["HfiveOtherN"] = str(g5["other"]["defects"])
        m["HfiveOtherFloorTP"] = str(g5["other"]["tp_a"]); m["HfiveOtherAgentTP"] = str(g5["other"]["tp_b"])
        m["HfiveOtherAgentFP"] = str(g5["other"]["fp_b"])
        for cls, pre in (("scan_personal_expense", "HfiveRcpt"),
                         ("scan_ineligible_credit_desc", "HfiveDanfe"),
                         ("expense_personal_mixed", "HfiveMixed")):
            m[pre + "TP"] = str(pc5[cls]["tp_b"]); m[pre + "N"] = str(pc5[cls]["defects"])
            m[pre + "Exposure"] = brl(pc5[cls]["exposure_per_world"], sign=False)
        for key, pre in (("without_surface_form_class", "HfiveNoSurf"),
                         ("semantic_classes_only", "HfiveSemOnly"),
                         ("worlds_with_surface_form_defect", "HfiveWith"),
                         ("worlds_without_surface_form_defect", "HfiveWithout")):
            v = k5c[key]
            m[pre + "Delta"] = brl(v["point"]); m[pre + "CI"] = ci(v["ci95"])
            m[pre + "N"] = str(v["n_worlds"]); m[pre + "AgentCheaper"] = str(v["n_b_cheaper"])
            m[pre + "FloorCheaper"] = str(v["n_a_cheaper"]); m[pre + "Tied"] = str(v["n_tied"])
        hi = d5["sensitivity_without_surface_form_class"]["price_grid"]["neutral_r1500"]["without"]
        m["HfiveNoSurfHighFPDelta"] = brl(hi["point"]); m["HfiveNoSurfHighFPCI"] = ci(hi["ci95"])
        wd = d5["sensitivity_without_surface_form_class"]["without_decisions"]
        m["HfiveNoSurfGridSupported"] = str(wd.get("supported_direction", 0))
        m["HfiveNoSurfGridUnresolved"] = str(wd.get("not_resolved", 0))
        m["HfiveNoSurfGridOpposite"] = str(wd.get("opposite_direction", 0))
        cs = d5["companion_cell_per_class"]["per_class"][sur]
        m["HfiveCompSurfaceFloorTP"] = str(cs["tp_a"]); m["HfiveCompSurfaceAgentTP"] = str(cs["tp_b"])
        m["HfiveCompSurfaceN"] = str(cs["defects"])
        tx = d5["texture"]["by_arm_noise"]
        ta, tf = tx[f"{c5['b']}|{c5['noise']}"], tx[f"{c5['a']}|{c5['noise']}"]
        m["HfiveTextureFP"] = str(ta["fp_on_texture_matched_class"])
        m["HfiveTextureFPAny"] = str(ta["fp_on_texture_any_class"])
        m["HfiveTextureFPFloor"] = str(tf["fp_on_texture_matched_class"])
        # the prose says the margin is the date-format class; stop if a rebuild disagrees
        assert g5["surface_form"]["share_of_delta"] > 0.5, "rewrite the H5 prose"
        assert k5c["without_surface_form_class"]["decision"] != "supported_direction", \
            "rewrite the H5 prose"
        assert all(t["fp_on_texture_matched_class"] == 0 for k, t in tx.items()
                   if not k.startswith("agent_")), "a floor has texture false positives: say so"
    # H5 against the format-tolerant date floor: post hoc measurement (D065, cited by D068)
    date_floor_table = None
    if c5["status"] == "ok" and DATE_FLOOR.exists():
        df = json.loads(DATE_FLOOR.read_text())
        assert df["status"] == "post_hoc", "the date-floor artifact must say it is post hoc"
        rg5 = df["registered_h5_frozen_floor_vs_agent"]
        assert abs(rg5["point"] - c5["point"]) < 1e-6, "date-floor artifact is stale"
        arm = df["cell"]["primary_counterfactual_arm"]
        any_arm = df["cell"]["sensitivity_arm"]
        tv, sv = df["variants"][arm], df["variants"][any_arm]
        assert tv["status"] == "post_hoc" and sv["status"] == "post_hoc"
        ta_, dcl = tv["contrasts_vs_agent"]["all_classes"], tv["date_class"]
        par, strict = tv["frozen_floor_minus_date_tolerant_floor"], tv["strict_cap3_vs_agent"]
        gd, orig = tv["grid_decisions"]["date_tolerant_floor"], df["original_wording_pool_no_regression"]
        txf, prox = df["texture_false_positives"][arm], df["d058_proxy_vs_measurement"]
        m["HfiveDateTolArm"] = tt(arm)
        m["HfiveDateTolTP"] = str(dcl["date_tolerant_floor"]["tp"])
        m["HfiveDateTolN"] = str(dcl["date_tolerant_floor"]["defects"])
        m["HfiveDateTolClassFP"] = str(dcl["date_tolerant_floor"]["fp"])
        m["HfiveDateTolBenignFP"] = str(txf["fp_on_benign_canhoto_stamp"])
        m["HfiveDateTolDelta"] = brl(ta_["point"]); m["HfiveDateTolCI"] = ci(ta_["ci95"])
        m["HfiveDateTolWorlds"] = str(ta_["n_worlds"])
        m["HfiveDateTolAgentCheaper"] = str(ta_["n_b_cheaper"])
        m["HfiveDateTolFloorCheaper"] = str(ta_["n_a_cheaper"])
        m["HfiveDateTolTied"] = str(ta_["n_tied"])
        m["HfiveDateTolFloorEL"] = brl(ta_["mean_a"], sign=False)
        m["HfiveDateTolParserDelta"] = brl(par["point"]); m["HfiveDateTolParserCI"] = ci(par["ci95"])
        m["HfiveDateTolStrictDelta"] = brl(strict["point"]); m["HfiveDateTolStrictCI"] = ci(strict["ci95"])
        m["HfiveDateTolGridCells"] = str(sum(gd.values()))
        m["HfiveDateTolGridSupported"] = str(gd.get("supported_direction", 0))
        m["HfiveDateTolGridUnresolved"] = str(gd.get("not_resolved", 0))
        m["HfiveDateTolGridOpposite"] = str(gd.get("opposite_direction", 0))
        m["HfiveDateTolOrigSame"] = str(orig[arm]["worlds_with_identical_findings"])
        m["HfiveDateTolOrigN"] = str(orig["n_worlds"])
        numbers["H5_date_tolerant_floor"] = {
            "source": DATE_FLOOR.relative_to(REPO).as_posix(), "status": df["status"],
            "decision_entry": df["decision_entry"], "arm": arm, "all_classes_vs_agent": ta_,
            "date_class": dcl, "frozen_minus_tolerant": par, "strict_cap3_vs_agent": strict,
            "grid_decisions": gd, "texture_false_positives": txf,
            "original_wording_pool": {"n_worlds": orig["n_worlds"], **orig[arm]},
            "d058_proxy_point_difference": prox["point_difference"], "limits": df["limits"]}
        # what the prose says about this measurement; stop if a rebuild disagrees
        assert ta_["decision"] == "not_resolved" and ta_["point"] < 0, "rewrite the H5 date-floor prose"
        assert ta_["n_a_cheaper"] > ta_["n_b_cheaper"], "rewrite the H5 date-floor prose"
        assert gd.get("supported_direction", 0) == 0, "rewrite the H5 date-floor prose"
        assert strict["decision"] == "not_resolved", "rewrite the H5 date-floor prose"
        assert dcl["date_tolerant_floor"]["tp"] == dcl["date_tolerant_floor"]["defects"]
        assert dcl["date_tolerant_floor"]["fp"] == 0 and txf["fp_on_benign_canhoto_stamp"] == 0
        assert orig[arm]["worlds_with_identical_findings"] == orig["n_worlds"]
        assert abs(prox["point_difference"]) < 1e-6, "the measurement no longer equals the D058 proxy"
        assert sv["contrasts_vs_agent"]["all_classes"]["point"] == ta_["point"], \
            "the day-window sensitivity differs: report it"

        def drow(label, c, status):
            return (f"{label} & {brl(c['point'])} {ci(c['ci95'])} & {c['decision'].replace('_', ' ')} & "
                    f"{c['n_b_cheaper']} / {c['n_a_cheaper']} / {c['n_tied']} & {status} \\\\\n")
        fr_ = dcl["frozen_floor"]
        dt = [f"% auto-generated by {SELF} from {DATE_FLOOR.relative_to(REPO).as_posix()} "
              f"(scripts/posthoc_date_floor.py; D065) — do not hand-edit "
              f"(Delta = EL(floor) - EL(agent); every row but the first is post hoc)\n",
              "\\begin{tabular}{lrlrl}\n\\toprule\n",
              "floor against the text agent & $\\Delta$EL [95\\% CI], BRL & reading & "
              "agent / floor cheaper / tied & status \\\\\n\\midrule\n",
              drow(f"{tt(df['cell']['frozen_floor'])} (frozen; date-format defects "
                   f"{fr_['tp']}/{fr_['defects']})", rg5, "registered H5"),
              drow(f"{tt(arm)} (date-format defects {dcl['date_tolerant_floor']['tp']}/"
                   f"{dcl['date_tolerant_floor']['defects']})", ta_, "post hoc"),
              drow(f"{tt(any_arm)} (no day window)", sv["contrasts_vs_agent"]["all_classes"],
                   "post hoc, sensitivity"),
              drow(f"{tt(arm)}, three semantic classes only",
                   tv["contrasts_vs_agent"]["semantic_classes_only"], "post hoc"),
              drow(f"{tt(arm)}, strict citation reading", strict, "post hoc"),
              "\\midrule\n"]
        for cellk, v in sorted(tv["price_grid_vs_agent"].items()):
            prof, price = cellk.rsplit("_r", 1)
            if cellk == "neutral_r250":
                continue                                  # the second row
            dt.append(drow(f"{tt(arm)}; \\texttt{{{prof}}}, FP R\\${brl(int(price), sign=False)}",
                           v["date_tolerant_floor"], "post hoc"))
        dt.append("\\bottomrule\n\\end{tabular}\n")
        date_floor_table = "".join(dt)
    for h, pre in (("H1", "Hone"), ("H2", "Htwo"), ("H3", "Hthree")):
        rs = reg[h].get("retry_sensitivity")
        if rs:
            (seed, v), = [(k, x) for k, x in rs["without"].items() if k != "all"]
            m[pre + "RetrySeed"] = seed
            m[pre + "NoRetryDelta"] = brl(v["point"]); m[pre + "NoRetryCI"] = ci(v["ci95"])
            m[pre + "NoRetryN"] = str(v["n_worlds"])
            assert v["decision"] == reg[h]["decision_primary"], (
                h, "decision changes without the retried world: rewrite the prose")
    lines = [head, "% Each macro is one number from tables/v22_prose_numbers.json.\n"]
    for k, val in m.items():
        lines.append(f"\\newcommand{{\\vtt{k}}}{{{val}}}\n")
    (OUT / "v22_prose_macros.tex").write_text("".join(lines))

    def row(label, c, status):
        return (f"{label} & {brl(c['point'])} {ci(c['ci95'])} & {c['n_worlds']} & {c['n_positive']} & "
                f"{c['n_negative']} & {c['n_tied']} & {status} \\\\\n")
    t = [head, "\\begin{tabular}{lrrrrrl}\n\\toprule\n",
         "contrast $A-B$ & $\\Delta$EL [95\\% CI], BRL & worlds & $B$ cheaper & $A$ cheaper & tied & status \\\\\n\\midrule\n"]
    for h in ("H1", "H2", "H3", "H4"):
        c = regc[h]
        sl = ", scan-class slice" if c["slice"] != "all" else ""
        t.append(row(f"{h}: {tt(c['a'])} $-$ {tt(c['b'])}{sl}", c, "registered; exploratory"))
    t.append("\\midrule\n")
    for key in ("deskew_minus_hybrid", "vlmfloor_minus_hybrid", "naive_minus_vlmagent",
                "naive_minus_fixedagent", "fixed_minus_vlm_all", "engine_minus_vlmagent",
                "engine_minus_fixedagent", "book4_minus_vlmagent", "book4_minus_fixedagent"):
        c = post[key]
        t.append(row(f"{tt(c['a'])} $-$ {tt(c['b'])}", c, "post hoc"))
    t.append("\\midrule\n")
    t.append(f"\\multicolumn{{7}}{{p{{15.5cm}}}}{{H1 in counts, over the {H['n_worlds']} shared worlds: the hybrid "
             f"adds {H['extra_tp_total']} true positives and {H['extra_fp_total']} false positives to the floor's "
             f"findings; it never has fewer of either. Median per-world $\\Delta$ {brl(H['median_delta'])}; "
             f"mean without the three largest differences {brl(H['mean_without_3_largest'])}; "
             f"false-positive price at which the mean is zero: R\\${brl(H['breakeven_fp_price'], sign=False)} "
             f"(registered prices: R\\$250 and R\\$1{{,}}500).}} \\\\\n")
    t.append("\\bottomrule\n\\end{tabular}\n")
    (OUT / "v22_perworld.tex").write_text("".join(t))

    r = [head, "\\begin{tabular}{p{5.2cm}rrrl}\n\\toprule\n",
         "contrast $A-B$, \\texttt{noisy\\_scan} & legacy pool (v2.1), $k{=}3$ & regenerated pool (v2.2), $k{=}1$ & worlds & $A$ / $B$ cheaper \\\\\n\\midrule\n"]
    for lk, c, extra in (
            ("naive_minus_vlmagent_noisy", post["naive_minus_vlmagent"], "all classes"),
            ("fixed_minus_vlm_scan_noisy", regc["H3"], "scan-class slice (registered H3)"),
            ("fixed_minus_vlm_all_noisy", post["fixed_minus_vlm_all"], "all classes"),
            ("engine_minus_vlmagent_noisy", post["engine_minus_vlmagent"], "all classes"),
            ("book4_minus_vlmagent_noisy", post["book4_minus_vlmagent"], "all classes")):
        a = L[lk]
        r.append(f"{tt(c['a'])} $-$ {tt(c['b'])}, {extra} & {brl(a['point'])} {ci(a['ci95'])} & "
                 f"{brl(c['point'])} {ci(c['ci95'])} & {c['n_worlds']}/60 & "
                 f"{c['n_negative']} / {c['n_positive']} \\\\\n")
    r.append("\\bottomrule\n\\end{tabular}\n")
    (OUT / "v22_replication.tex").write_text("".join(r))
    if date_floor_table:
        (OUT / "v22_h5_date_floor.tex").write_text(date_floor_table)
    (OUT / "v22_prose_numbers.json").write_text(json.dumps(numbers, indent=1, sort_keys=True, default=str) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
