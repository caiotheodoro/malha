"""The v2.2 analysis scripts: contrast list, registered verdict logic, post hoc
companion, integration helpers and the generated text. Real committed rows are
used where a number is checked, at the registered bootstrap seed and count
(the v2 bootstrap indexes its 10,000 resamples directly and cannot be shortened)."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
V22 = REPO / "results" / "v22"
HYBRID = "agent_v2_vlm_book4+glm-flash"
VLM = "agent_v2_vlm+glm-flash"
FIXED = "agent_v2_fixed+glm-flash"
FLOOR = "ocr_rules_book4"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


C = _load("build_v22_contrasts")
R = _load("build_v22_registered")
P = _load("build_v22_posthoc")
I = _load("integrate_v22")
W = _load("build_v22_paper")
H = _load("build_v22_h5")
T = R.T


@pytest.fixture(scope="module")
def noisy_rows():
    keep = {FLOOR, HYBRID, VLM, FIXED, "ocr_rules", "ocr_rules_book4_vlm"}
    rows = [r for r in R.load_pool_rows(V22 / "episodes_v22.jsonl")["v22"]
            if r["noise"] == "noisy_scan" and r["arm"] in keep]
    assert rows
    return rows


def _drop(rows, arm, seeds):
    """The measurement is complete; the incomplete-cell rules are exercised by
    removing worlds from a copy of the rows."""
    return [r for r in rows if not (r["arm"] == arm and r["seed"] in seeds)]


def _committed(name: str) -> dict:
    return json.loads((V22 / name).read_text())


# ------------------------------------------------------------ contrast list
def test_contrast_list_keeps_the_registered_block_and_labels_the_rest():
    reg = _committed("prereg_v3_contrasts.json")
    doc = C.build(reg)
    n = len(reg["contrasts"])
    assert doc["contrasts"][:n] == reg["contrasts"] and doc["n_registered"] == n
    rest = doc["contrasts"][n:]
    assert rest and all(c["registered"] is False and c["post_hoc"] is True
                        and "hypothesis" not in c for c in rest)
    pairs = [(c["a"], c["b"]) for c in doc["contrasts"]]
    assert len(set(pairs)) == len(pairs)                     # one spec per analysis.json key
    assert not {(b, a) for a, b in pairs} & set(pairs)
    assert {("ocr_rules", VLM), ("ocr_rules", FIXED), ("ocr_rules", HYBRID)} <= set(pairs)
    assert doc["added_over"][:len(reg["added_over"])] == reg["added_over"]


def test_contrast_list_refuses_a_post_hoc_copy_of_a_registered_pair(monkeypatch):
    reg = _committed("prereg_v3_contrasts.json")
    monkeypatch.setattr(C, "POST_HOC", [(FLOOR, HYBRID, "shadow of H1", "x")])
    with pytest.raises(SystemExit):
        C.build(reg)
    monkeypatch.setattr(C, "POST_HOC", [(HYBRID, FLOOR, "H1 reversed", "x")])
    with pytest.raises(SystemExit):
        C.build(reg)
    bad = {**reg, "contrasts": [{**reg["contrasts"][0], "registered": False}]}
    with pytest.raises(SystemExit):
        C.build(bad)


def test_contrast_list_on_disk_is_current(tmp_path):
    assert C.main(["--check"]) == 0
    stale = tmp_path / "c.json"
    stale.write_text("{}\n")
    assert C.main(["--check", "--out", str(stale)]) == 1
    assert stale.read_text() == "{}\n"                        # --check writes nothing


# ------------------------------------------------------- registered analysis
def test_decide_reads_one_sided_and_two_sided_intervals():
    assert R.decide("H1", {"ci95": [1.0, 2.0]}) == "supported_direction"
    assert R.decide("H1", {"ci95": [-2.0, -1.0]}) == "opposite_direction"
    assert R.decide("H1", {"ci95": [-1.0, 1.0]}) == "not_resolved"
    assert R.decide("H4", {"ci95": [-2.0, -1.0]}) == "effect_detected"
    assert R.decide("H4", {"ci95": [-1.0, 1.0]}) == "not_resolved"
    assert R.decide("H1", None) == "no_data" and R.decide("H1", {"ci95": None}) == "no_data"
    assert R.decide("H1", {"ci95": [0.0, 1.0], "ci95_bca": [0.5, 1.0]},
                    "ci95_bca") == "supported_direction"


def test_registered_contrast_counts_lost_worlds_and_matches_the_artifact(noisy_rows):
    want = _committed("registered_analysis.json")["hypotheses"]["H1"]["primary"]
    c = R.contrast(noisy_rows, "v22", FLOOR, HYBRID, "noisy_scan", "all", "permissive")
    assert c["status"] == "ok"
    for k in ("point", "n_worlds", "n_positive", "n_negative", "sign_test_p",
              "lost_worlds_a", "lost_worlds_b", "loo_range"):
        assert c[k] == want[k], k
    assert c["n_worlds"] + len(c["lost_worlds_b"]) == c["expected_worlds"] == 60
    assert c["n_worlds"] == 60 and c["lost_worlds_a"] == c["lost_worlds_b"] == []
    cut = R.contrast(_drop(noisy_rows, HYBRID, {633, 643, 658}), "v22", FLOOR, HYBRID,
                     "noisy_scan", "all", "permissive")
    assert cut["n_worlds"] == 57 and cut["lost_worlds_b"] == [633, 643, 658]   # never imputed
    ex = R.contrast(noisy_rows, "v22", FLOOR, HYBRID, "noisy_scan", "all", "permissive",
                    exclude={635, 647})
    assert ex["expected_worlds"] == 58 and ex["n_worlds"] <= c["n_worlds"]
    nr = R.contrast(noisy_rows, "v22", FLOOR, "agent_never_run", "noisy_scan", "all",
                    "permissive")
    assert nr["status"] == "not_run" and nr["missing_arms"] == ["agent_never_run"]
    few = [r for r in noisy_rows if r["seed"] < 604]
    assert R.contrast(few, "v22", FLOOR, HYBRID, "noisy_scan", "all",
                      "permissive")["status"] == "too_few_worlds"


def test_registered_analysis_applies_guards_completeness_and_holm(noisy_rows, tmp_path):
    ep = tmp_path / "episodes.jsonl"
    ep.write_text("".join(json.dumps(r) + "\n" for r in noisy_rows)
                  + json.dumps({"error": "x", "pool": "v22"}) + "\n")
    res = R.analyse(ep, V22 / "prereg_v3_contrasts.json")
    assert res["hypotheses"]["H2"]["completeness"]["within_limit"] is True     # 60 of 60
    assert not any("completeness" in r
                   for r in res["hypotheses"]["H2"]["exploratory_reasons"])
    assert res["hypotheses"]["H2"]["evidential_status"] == "exploratory"       # guard, still
    assert "retry_sensitivity" not in res["hypotheses"]["H2"]                  # no checks file
    lost = {605, 611, 633, 643, 658}
    ep.write_text("".join(json.dumps(r) + "\n" for r in _drop(noisy_rows, VLM, lost)))
    res = R.analyse(ep, V22 / "prereg_v3_contrasts.json")
    hyp = res["hypotheses"]
    assert set(hyp) == {"H1", "H2", "H3", "H4", "H5"}
    assert res["guards"]["v22"]["oracle_pass"] is False
    assert res["guards"]["v22"]["oracle_failed_seeds"] == [635, 647]
    for h in ("H1", "H2", "H3"):
        assert hyp[h]["evidential_status"] == "exploratory"     # failed guard 6.1
        assert any("guard 6.1" in r for r in hyp[h]["exploratory_reasons"])
        assert hyp[h]["excluding_oracle_failed_worlds"]["post_hoc"] is True
        assert len(hyp[h]["grid"]) == 6
    assert "holm" not in hyp["H1"]                              # H1 is tested alone
    assert hyp["H2"]["holm"]["family_size"] == 4                # empty slots stay in
    assert hyp["H2"]["holm"]["perm_p_holm"] >= hyp["H2"]["holm"]["perm_p"]
    assert hyp["H2"]["completeness"]["within_limit"] is False   # 5 lost > 3
    assert any("completeness" in r for r in hyp["H2"]["exploratory_reasons"])
    for h in ("H4", "H5"):                                      # arms not in this file
        assert hyp[h]["verdict"] == "not_run" and hyp[h]["evidential_status"] == "not_run"
    assert "confirmatory" not in {e["evidential_status"] for e in hyp.values()}


# ----------------------------------------------------------------- post hoc
def test_pair_detail_adds_the_per_world_picture_without_moving_the_point(noisy_rows):
    c = P.pair_detail(noisy_rows, "v22", FLOOR, HYBRID, "noisy_scan", per_world=True)
    base = R.contrast(noisy_rows, "v22", FLOOR, HYBRID, "noisy_scan", "all", "permissive")
    assert c["point"] == base["point"] and c["ci95"] == base["ci95"]
    assert c["n_b_cheaper"] + c["n_a_cheaper"] + c["n_tied"] == c["n_worlds"]
    assert len(c["per_world"]) == c["n_worlds"]
    d = [w["delta"] for w in c["per_world"]]
    assert sum(d) / len(d) == pytest.approx(c["point"])
    assert c["n_b_cheaper"] == sum(x > 0 for x in d)
    assert c["sign_test_p"] == T.sign_test_p(c["n_b_cheaper"], c["n_a_cheaper"])
    k = c["counts_shared_worlds"]
    assert k["tp_a"] + k["fn_a"] == k["tp_b"] + k["fn_b"]      # same defects, shared worlds
    assert c["extra_fp_of_b_per_world"] == pytest.approx((k["fp_b"] - k["fp_a"]) / len(d))
    # the loss is linear in the rework price: at the break-even price the mean is zero
    be = c["breakeven_fp_rework_brl"]
    assert be is not None and be > 0
    at = R.contrast(noisy_rows, "v22", FLOOR, HYBRID, "noisy_scan", "all", "permissive",
                    rework=Decimal(str(be)))
    assert at["point"] == pytest.approx(0.0, abs=0.01)
    hi = R.contrast(noisy_rows, "v22", FLOOR, HYBRID, "noisy_scan", "all", "permissive",
                    rework=Decimal(1500))
    assert hi["point"] == pytest.approx(
        c["delta_from_misses_alone"] - 1500 * c["extra_fp_of_b_per_world"])
    # lost worlds are bounded by the arm that ran, never imputed into the estimate
    m = c["missing_worlds"]
    assert m["only_a"] == base["lost_worlds_b"] and not m["only_b"] and not m["neither"]
    assert m["point_lower_bound_all_planned"] is None
    assert not m["only_a"] and m["point_upper_bound_all_planned"] is None   # complete cell
    cut = _drop(noisy_rows, HYBRID, {633, 643, 658})
    c2 = P.pair_detail(cut, "v22", FLOOR, HYBRID, "noisy_scan")
    m = c2["missing_worlds"]
    assert m["only_a"] == [633, 643, 658] and c2["n_worlds"] == 57
    assert m["point_lower_bound_all_planned"] is None
    assert m["point_upper_bound_all_planned"] >= c2["point"]


def test_missing_bound_and_direction_and_replication_words():
    am = {1: Decimal(10), 2: Decimal(0), 3: Decimal(30)}
    bm = {1: Decimal(4), 2: Decimal(2)}
    m = P.missing_bound(am, bm, {1, 2, 3}, [6.0, -2.0])
    assert m["only_a"] == [3] and m["point_upper_bound_all_planned"] == pytest.approx(34 / 3)
    assert m["point_lower_bound_all_planned"] is None
    m = P.missing_bound(bm, am, {1, 2, 3}, [-6.0, 2.0])
    assert m["only_b"] == [3] and m["point_lower_bound_all_planned"] == pytest.approx(-34 / 3)
    m = P.missing_bound(bm, bm, {1, 2, 3}, [0.0, 0.0])
    assert m["neither"] == [3] and m["point_upper_bound_all_planned"] is None
    m = P.missing_bound(am, am, {1, 2, 3}, [0.0, 0.0, 0.0])
    assert m["point_upper_bound_all_planned"] is None           # nothing is missing
    assert P.direction({"ci95": [1, 2]}) == "b_cheaper"
    assert P.direction({"ci95": [-2, -1]}) == "a_cheaper"
    assert P.direction({"ci95": [-1, 1]}) == "not_resolved" and P.direction(None) == "no_data"
    ok = {"status": "ok"}
    st = P.replication_status
    assert st({**ok, "point": 5.0}, {**ok, "point": 3.0, "excludes_zero": True}) == "replicated"
    assert st({**ok, "point": 5.0}, {**ok, "point": -3.0, "excludes_zero": True}) == "reversed"
    assert st({**ok, "point": 5.0},
              {**ok, "point": -3.0, "excludes_zero": False}) == "not_resolved_sign_changed"
    assert st({**ok, "point": 5.0},
              {**ok, "point": 3.0, "excludes_zero": False}) == "not_resolved_same_sign"
    assert st(ok, {"status": "not_run"}) == "regenerated_not_run"
    assert st({"status": "not_run"}, ok) == "legacy_not_run"


def test_two_sample_bootstrap_is_seeded_and_sees_a_shift():
    old = [float(x) for x in range(10)]
    new = [x + 100.0 for x in old]
    d = P.two_sample_diff(new, old)
    assert d["point"] == pytest.approx(100.0) and d["excludes_zero"]
    assert d == P.two_sample_diff(new, old)
    assert P.two_sample_diff(old, old)["excludes_zero"] is False
    assert P.two_sample_diff(old[:4], old) is None


def test_floor_table_ladder_completeness_and_cost(noisy_rows):
    by_pool = {"v22": noisy_rows}
    fva = P.floor_vs_agent(by_pool)
    cell = fva[f"v22|noisy_scan|{HYBRID}"]
    assert set(cell["by_floor"]) == {"ocr_rules", FLOOR, "ocr_rules_book4_vlm"}
    groups = (cell["floors_agent_is_cheaper_than"] + cell["floors_cheaper_than_agent"]
              + cell["floors_not_resolved"])
    assert sorted(groups) == sorted(cell["by_floor"])           # every floor is reported
    assert cell["cheapest_floor_on_shared_worlds"] == "ocr_rules_book4_vlm"
    lad = P.ladder(by_pool)["v22|noisy_scan"]
    assert set(lad["agents_in_cell"]) == {FIXED, VLM, HYBRID}
    assert lad["n_common_worlds"] == 60                         # every cell is complete
    by_pool = {"v22": _drop(noisy_rows, HYBRID, {633, 643, 658})}
    fva = P.floor_vs_agent(by_pool)
    cell = fva[f"v22|noisy_scan|{HYBRID}"]
    lad = P.ladder(by_pool)["v22|noisy_scan"]
    assert lad["n_common_worlds"] == 57
    assert all(a["n_common"] == lad["n_common_worlds"] for a in lad["arms"].values())
    assert lad["rank_on_common_worlds"][0] == "ocr_rules_book4_vlm"

    reg = _committed("prereg_v3_contrasts.json")
    # built in two pieces: a literal id-shaped string would trip `make privacy-gate`
    secret = "RateLimitError https://provider.example/console/wrk" + "_ACCOUNT"
    man = {"unresolved_errors": [
        {"cell": ["v22", HYBRID, "noisy_scan", 633, 0], "error": secret,
         "error_kind": "quota"}]}
    other = {"unresolved_errors": [
        {"cell": ["v22", "agent_x+other", "noisy_scan", 601, 0], "error": secret}]}
    comp = P.completeness(by_pool, reg, {"episodes_v22": man, "episodes_frontier": other},
                          {"vlm_cells": {"v22|mild_scan": {
                              "n_worlds": 60, "n_scans": 1200, "n_transcripts_ok": 569,
                              "n_transcripts_bad": 0, "complete": False, "rows_ingested": 0,
                              "backend_dirs": ["x"]}}})
    hy = comp["cells"][f"v22|{HYBRID}|noisy_scan"]
    assert hy["n_worlds"] == 57 and hy["missing_seeds"] == [633, 643, 658]
    assert hy["missing_seed_reasons"] == {"633": "quota", "643": "no_row", "658": "no_row"}
    assert comp["cells"][f"v22|{FLOOR}|noisy_scan"]["complete"] is True
    assert "v22|agent_x+other|noisy_scan" not in comp["cells"]  # other lane, other file
    assert comp["unresolved_error_kinds"] == {"episodes_v22": {"quota": 1},
                                              "episodes_frontier": {"unknown": 1}}
    assert "wrk_" not in json.dumps(comp)                       # kinds only, no provider text
    h5 = comp["registered_cells"]["H5"]["cells"]
    assert [c["n_worlds"] for c in h5 if c["arm"] == FIXED] == [0, 0]
    assert comp["vlm_transcript_cells"]["v22|mild_scan"]["complete"] is False

    cost = P.cost(by_pool, fva, {"cells": {"confirmatory|noisy_scan": {
        "complete": True, "cache": {"n_worlds": 60}, "list_price_cost_usd": 0.6,
        "billed_requests": 1200, "prompt_tokens": 1, "completion_tokens": 1}}})
    e = cost["agents"][f"v22|{HYBRID}|noisy_scan"]
    rows = [r for r in by_pool["v22"] if r["arm"] == HYBRID]
    pin, pout = T.B.TOKEN_PRICES["glm-flash"]
    usd = sum(r["prompt_tokens"] * pin + r["completion_tokens"] * pout for r in rows) / 1e6
    assert e["usd_total"] == pytest.approx(usd, abs=1e-4) and e["n_worlds"] == 57
    assert e["against_floors"][FLOOR]["delta_el_brl_per_world"] == \
        cell["by_floor"][FLOOR]["point"]
    assert cost["transcription"]["v22|noisy_scan"]["usd_per_world"] == pytest.approx(0.01)


def test_committed_post_hoc_artifact_agrees_with_the_registered_one():
    post, reg, an = (_committed(n) for n in (
        "analysis_posthoc.json", "registered_analysis.json", "analysis.json"))
    assert post["inputs"]["episodes"][0]["sha256"] == reg["inputs"]["episodes"]["sha256"]
    for h, e in reg["hypotheses"].items():
        c, p = e["primary"], post["registered_per_world"][h]
        assert p["status"] == c["status"]
        if c["status"] == "ok":
            for k in ("point", "ci95", "n_worlds", "n_positive", "n_negative", "sign_test_p"):
                assert p[k] == c[k], (h, k)
    # the same floor-minus-agent contrast, three artifacts, one number
    k = f"ocr_rules_minus_{VLM}|noisy_scan"
    a = an["pools"]["v22"]["contrasts"][k]
    f = post["floor_vs_agent"][f"v22|noisy_scan|{VLM}"]["by_floor"]["ocr_rules"]
    r = post["replication_v21"]["ocr_rules_minus_vlm_agent|noisy_scan"]
    assert a["registered"] is False
    assert a["point"] == f["point"] == r["regenerated"]["point"]
    assert a["ci95"] == f["ci95"] and a["n_positive"] == f["n_b_cheaper"]
    # the v2.1 figure is recomputed from the legacy rows, not copied
    assert r["legacy_recomputed"]["point"] == pytest.approx(r["v21_printed"]["point"])
    assert r["legacy_recomputed"]["ci95"] == pytest.approx(r["v21_printed"]["ci95"])
    text = (V22 / "analysis_posthoc.json").read_text()
    assert "wrk_" not in text and "RateLimitError" not in text
    h5 = an["pools"]["v22_subtle"]["contrasts"][f"{FLOOR}_minus_{FIXED}|clean"]
    assert h5["hypothesis"] == "H5" and h5["registered"] is True   # not shadowed post hoc


# -------------------------------------------------------------- integration
def test_vlm_cache_cell_recounts_transcripts_against_the_scans(tmp_path, monkeypatch):
    pool, cache = tmp_path / "pool", tmp_path / "cache"
    monkeypatch.setitem(I.POOL_ROOTS, "v22", pool)
    for seed, docs in ((601, ["A", "B"]), (602, ["C"])):
        d = pool / "noisy_scan" / f"seed{seed}" / "docs" / "scans"
        d.mkdir(parents=True)
        for doc in docs:
            (d / f"{doc}.png").write_bytes(b"")

    def put(seed, doc, row):
        f = cache / "vlm_m" / "noisy_scan" / f"seed{seed}" / f"{doc}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(row))

    put(601, "A", {"full_text": "x"})
    put(601, "B", {"text": "y", "status": "ok"})
    c = I.vlm_cache_cell(cache, "v22", "noisy_scan", inventory={})
    assert (c["n_worlds"], c["n_scans"], c["n_transcripts_ok"], c["complete"]) == \
        (2, 3, 2, False)                                        # one scan never transcribed
    put(602, "C", {"full_text": "   "})
    c = I.vlm_cache_cell(cache, "v22", "noisy_scan", inventory={})
    assert c["n_transcripts_bad"] == 1 and c["complete"] is False   # empty text is not a pass
    put(602, "C", {"full_text": "z", "status": "error"})
    assert I.vlm_cache_cell(cache, "v22", "noisy_scan", inventory={})["complete"] is False
    put(602, "C", {"full_text": "z"})
    c = I.vlm_cache_cell(cache, "v22", "noisy_scan", inventory={})
    assert c["complete"] is True and c["backend_dirs"] == ["vlm_m"]
    assert c["scan_list_source"] == "pool_worlds"
    # no worlds and no committed inventory: fatal, never "a cell with zero scans"
    with pytest.raises(SystemExit, match="completeness cannot be checked"):
        I.vlm_cache_cell(cache, "v22", "mild_scan", inventory={})
    # a clone has no worlds: the committed inventory carries the same scan list
    inv = {"v22|noisy_scan": I.scans_on_disk("v22", "noisy_scan")}
    assert inv["v22|noisy_scan"] == {"601": ["A", "B"], "602": ["C"]}
    monkeypatch.setitem(I.POOL_ROOTS, "v22", tmp_path / "absent")
    c = I.vlm_cache_cell(cache, "v22", "noisy_scan", inventory=inv)
    assert (c["complete"], c["n_scans"], c["scan_list_source"]) == \
        (True, 3, "committed_inventory")
    inv["v22|noisy_scan"]["602"].append("D")                    # one more scan listed
    assert I.vlm_cache_cell(cache, "v22", "noisy_scan", inventory=inv)["complete"] is False
    # worlds on disk that disagree with the committed inventory stop the merge
    monkeypatch.setitem(I.POOL_ROOTS, "v22", pool)
    with pytest.raises(SystemExit, match="differs from the worlds"):
        I.vlm_cache_cell(cache, "v22", "noisy_scan", inventory=inv)


def test_committed_scan_inventory_covers_every_transcript_cell():
    inv = json.loads((V22 / "merged" / "SCAN_INVENTORY.json").read_text())["cells"]
    cells = _committed("merged/INTEGRATION_CHECKS.json")["vlm_cells"]
    assert set(inv) == set(cells)
    for key, c in cells.items():
        assert len(inv[key]) == c["n_worlds"]
        assert sum(len(v) for v in inv[key].values()) == c["n_scans"]
        assert c["n_transcripts_ok"] <= c["n_scans"]
        assert c["complete"] == (c["n_transcripts_ok"] == c["n_scans"]
                                 and c["n_transcripts_bad"] == 0)


def test_retries_after_a_non_provider_error_are_listed_and_shown_both_ways(
        noisy_rows, tmp_path):
    shards = tmp_path / "shards"
    shards.mkdir()
    base = {"pool": "v22", "noise": "noisy_scan", "episode": 0}
    rows = [
        {**base, "arm": VLM, "seed": 621, "error": "ValidationError: 1 validation error",
         "error_kind": "fatal", "ts_utc": "t0"},
        {**base, "arm": VLM, "seed": 622, "error": "RateLimitError: x",
         "error_kind": "quota", "ts_utc": "t0"},                 # provider: retried by rule
        {**base, "arm": VLM, "seed": 623, "error": "ValueError: y",
         "error_kind": "fatal", "ts_utc": "t0"},                 # never succeeded: not a retry
    ]
    (shards / "a.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    ok = {("v22", VLM, "noisy_scan", 621, 0), ("v22", VLM, "noisy_scan", 622, 0)}
    got = I.retried_cells([shards], ok)
    assert [(e["arm"], e["seed"]) for e in got] == [(VLM, 621)]
    assert got[0]["failed_attempts"][0]["error_type"] == "ValidationError"
    assert "validation error" not in json.dumps(got)            # the type, not the message

    ep = tmp_path / "episodes.jsonl"
    ep.write_text("".join(json.dumps(r) + "\n" for r in noisy_rows))
    checks = tmp_path / "checks.json"
    checks.write_text(json.dumps({"retried_after_non_provider_error": got}))
    hyp = R.analyse(ep, V22 / "prereg_v3_contrasts.json", checks)["hypotheses"]
    assert "retry_sensitivity" not in hyp["H1"]                 # the hybrid arm is untouched
    for h in ("H2", "H3"):
        rs = hyp[h]["retry_sensitivity"]
        w, wo = rs["with_retried_worlds"], rs["without"]["621"]
        assert rs["post_hoc"] is True and wo["excluded_seeds"] == [621]
        assert w["point"] == hyp[h]["primary"]["point"]         # the registered number keeps it
        assert w["n_worlds"] == 60 and wo["n_worlds"] == 59
        assert wo["point"] != w["point"]
        want = R.contrast(noisy_rows, "v22", hyp[h]["primary"]["a"], hyp[h]["primary"]["b"],
                          "noisy_scan", hyp[h]["primary"]["slice"], "permissive",
                          exclude={621})
        assert wo["point"] == want["point"] and wo["ci95"] == want["ci95"]


def test_committed_artifacts_disclose_the_retried_worlds_and_h5():
    reg = _committed("registered_analysis.json")
    checks = _committed("merged/INTEGRATION_CHECKS.json")
    listed = {(e["arm"], e["seed"]) for e in checks["retried_after_non_provider_error"]}
    assert (VLM, 621) in listed                                 # D054: disclosed, both ways
    assert reg["retried_after_non_provider_error"] == checks["retried_after_non_provider_error"]
    hyp = reg["hypotheses"]
    for h in ("H2", "H3"):
        rs = hyp[h]["retry_sensitivity"]
        assert "621" in rs["without"] and rs["without"]["621"]["n_worlds"] == 59
    for arm, seed in listed:                                    # every retry reaches a reading
        assert any(r["seed"] == seed and r["arm"] == arm
                   for e in hyp.values()
                   for r in e.get("retry_sensitivity", {}).get("retried", []))
    summary = (V22 / "SUMMARY.md").read_text()
    assert "world 621" in summary and "Without it (post hoc)" in summary
    verdicts = (REPO / "paper" / "tables" / "v22_verdicts.tex").read_text()
    assert "World 621" in verdicts
    # every registered cell is complete; the status is exploratory for the guard alone
    for h, e in hyp.items():
        c = e["primary"]
        assert c["status"] == "ok" and c["n_worlds"] == c["expected_worlds"], h
        assert e["completeness"]["within_limit"] is True
        assert e["evidential_status"] == "exploratory"
        assert e["exploratory_reasons"] and all("guard" in r for r in e["exploratory_reasons"])
    h5 = hyp["H5"]
    assert h5["primary"]["pool"] == "v22_subtle" and h5["primary"]["n_worlds"] == 30
    assert h5["companion"]["contrast"]["n_worlds"] == 60
    assert "not run" not in verdicts and "not run" not in summary.split("## Completeness")[0]


def test_result_signature_ignores_bookkeeping_and_sees_findings():
    r = {"findings": [{"defect_class": "a"}], "defects": [], "receita_bruta": "1.00",
         "ts_utc": "x", "source_file": "p"}
    assert I.result_sig(r) == I.result_sig({**r, "ts_utc": "y", "source_file": "q"})
    assert I.result_sig(r) != I.result_sig({**r, "findings": []})
    assert I.result_sig(r) != I.result_sig({**r, "receita_bruta": "2.00"})
    assert I.POOL_OF_TAG["confirmatory"] == "v22" and I.POOL_OF_TAG["legacy_v21"] == "legacy_v2"
    assert not (I.TESS_EXTERNAL | I.VLM_EXTERNAL) & I.REFERENCE


def test_merged_episode_file_matches_its_manifest_and_checks():
    man = _committed("episodes_v22.jsonl.manifest.json")
    assert I.sha256_file(V22 / "episodes_v22.jsonl") == man["out_sha256"]
    assert not man["conflicts"] and not man["provenance_problems"]
    chk = _committed("merged/INTEGRATION_CHECKS.json")
    for c in list(chk["reference_arm_check"].values()) + list(chk["tess_copy_check"].values()):
        assert c["compared"] == c["identical"]
    for cell in chk["vlm_cells"].values():                      # no row from a partial cache
        assert cell["complete"] or cell["rows_ingested"] == 0


# ----------------------------------------------------------- generated text
def test_generated_sentences_state_the_split_and_the_opposite_cells():
    assert W.pval(0.25) == "0.250" and W.pval(None) == "--"
    assert W.pval(2.04e-6) == "$2\\times10^{-6}$"
    c = {"n_positive": 9, "n_negative": 43, "n_worlds": 57, "n_nonzero": 52,
         "sign_test_p": 2.04e-6, "point": 728.0}
    assert W.signs(c).startswith("9 / 43 / 5 (")
    s = W.world_sentence(c)
    assert "cheaper in 9, the first in 43, tied in 5" in s
    assert "mean favours the second arm and the count of worlds favours the first" in s
    assert "carry the mean" not in W.world_sentence({**c, "n_positive": 43, "n_negative": 9})
    e = {"decision_primary": "not_resolved", "grid": {
        str(i): {"decision": d} for i, d in enumerate(
            ["not_resolved"] * 3 + ["opposite_direction"] * 2 + ["supported_direction"])}}
    g = W.grid_sentence(e)
    assert "holds in 3 of 6" in g and "2 exclude zero with the first arm cheaper" in g
    assert "1 exclude zero with the second arm cheaper" in g
    same = {"decision_primary": "x", "grid": {"a": {"decision": "x"}}}
    assert "same in every cell" in W.grid_sentence(same)


def test_generated_tables_are_single_tabulars_that_name_their_source():
    post, reg, an = (_committed(n) for n in (
        "analysis_posthoc.json", "registered_analysis.json", "analysis.json"))
    made = {"v22_signs.tex": W.signs_table(post), "v22_floor_matrix.tex": W.floor_matrix(post),
            "v22_repl_v21.tex": W.replication_table(post),
            "v22_completeness.tex": W.completeness_table(post),
            "v22_cost_detail.tex": W.cost_detail(post),
            "v22_contrasts.tex": W.contrasts(an, reg)}
    for name, text in made.items():
        assert text.startswith("% auto-generated by scripts/build_v22_paper.py from "), name
        assert text.count("\\begin{tabular}") == 1, name
        body = [ln for ln in text.splitlines() if ln.endswith("\\\\")]
        assert len({ln.count(" & ") for ln in body if "multicolumn" not in ln}) == 1, name
        assert (V22 / "tables" / name).read_text() == text, name   # committed copy is current
        assert (REPO / "paper" / "tables" / name).read_text() == text, name
    h5 = post["registered_per_world"]["H5"]                    # H5 is a row, not an omission
    assert (f"{h5['n_b_cheaper']} / {h5['n_a_cheaper']} / {h5['n_tied']} of {h5['n_worlds']}"
            in made["v22_signs.tex"])
    assert "not run" not in made["v22_signs.tex"]
    assert "not started" not in made["v22_completeness.tex"]    # every registered cell ran
    sub = W.floor_matrix(post, "v22_subtle", "clean")
    assert (REPO / "paper" / "tables" / "v22_floor_matrix_subtle.tex").read_text() == sub
    assert "not run" not in sub and "ocr\\_rules\\_book4" in sub
    assert "sign changed, not resolved" in made["v22_repl_v21.tex"]
    assert "pair, outside its registered cell or slice" in made["v22_contrasts.tex"]
    assert W.floor_matrix(post, pool="v22_subtle").count("not run") == 1
    summ = W.summary_md(an, reg, post, _committed("h5_decomposition.json"))
    # the rest of the file is the post hoc section of D072 (tests/test_v22_posthoc_digest.py)
    digest = W._load("build_v22_posthoc_digest")
    assert (V22 / "SUMMARY.md").read_text().split(digest.SUMMARY_HEAD)[0] == summ
    assert "## H5 by defect class" in summ
    assert "## v2.1 contrasts on the regenerated pool (post hoc)" in summ


def test_paper_prose_numbers_agree_with_the_post_hoc_artifact():
    """paper/build_v22_prose.py and scripts/build_v22_posthoc.py compute the same
    per-world splits independently; the paper must not carry a number the analysis
    artifact does not."""
    prose = json.loads((REPO / "paper/tables/v22_prose_numbers.json").read_text())
    post = _committed("analysis_posthoc.json")
    h1p, h1a = prose["H1"], post["registered_per_world"]["H1"]
    assert h1p["n_worlds"] == h1a["n_worlds"]
    assert h1p["hybrid_cheaper"] == h1a["n_b_cheaper"]
    assert h1p["floor_cheaper"] == h1a["n_a_cheaper"]
    assert h1p["tied"] == h1a["n_tied"]
    assert abs(h1p["point"] - h1a["point"]) < 1e-6
    assert abs(h1p["breakeven_fp_price"] - h1a["breakeven_fp_rework_brl"]) < 1e-6
    assert h1p["lost_hybrid_worlds"] == h1a["lost_worlds_b"]
    cells = {}
    for key, fa in post["floor_vs_agent"].items():
        if key.startswith("v22|noisy_scan|"):
            for c in fa["by_floor"].values():
                cells[(c["a"], c["b"])] = c
    checked = 0
    for c in prose["post_hoc"].values():
        ref = cells.get((c["a"], c["b"]))
        if ref is None or c.get("slice", "all") != "all":
            continue
        checked += 1
        assert c["n_worlds"] == ref["n_worlds"], (c["a"], c["b"])
        assert abs(c["point"] - ref["point"]) < 1e-6, (c["a"], c["b"])
        assert c["n_positive"] == ref["n_positive"] and c["n_negative"] == ref["n_negative"]
        assert all(abs(x - y) < 1e-6 for x, y in zip(c["ci95"], ref["ci95"], strict=True))
    assert checked >= 6


def test_readme_v22_figures_are_printed_in_the_generated_summary():
    """AGENTS.md rule 3: a number in a doc comes from a committed artifact. Every
    interval and BRL price the README's v2.2 section quotes must appear, as written,
    in the generated results/v22/SUMMARY.md."""
    import re

    readme = (REPO / "README.md").read_text()
    start = readme.index("## v2.2 status")
    section = readme[start:readme.index("\n## ", start + 1)]
    summary = (REPO / "results/v22/SUMMARY.md").read_text()
    quoted = re.findall(r"[+-][\d,]+ \[[+-][\d,]+, [+-][\d,]+\]", section)
    assert len(quoted) >= 6
    for q in quoted:
        assert q in summary, q
    for price in re.findall(r"R\$\d(?:[\d,]*\d)?", section):
        if price != "R$250":
            assert price in summary, price
    h1 = _committed("analysis_posthoc.json")["registered_per_world"]["H1"]
    assert (f"cheaper in {h1['n_b_cheaper']}, dearer in {h1['n_a_cheaper']} "
            f"and tied in {h1['n_tied']}") in section
    assert f"over {h1['n_worlds']} of {h1['expected_worlds']} worlds" in section
    assert "incomplete" not in section.split("\n")[0]            # the cells are complete
    h5 = _committed("analysis_posthoc.json")["registered_per_world"]["H5"]
    k = h5["counts_shared_worlds"]
    assert f"over {h5['n_worlds']} of {h5['expected_worlds']} worlds" in section
    assert (f"cheaper in {h5['n_b_cheaper']} worlds and the floor in {h5['n_a_cheaper']}"
            in section)
    assert (f"{k['tp_b']:.0f}/{k['fp_b']:.0f} against the floor's "
            f"{k['tp_a']:.0f}/{k['fp_a']:.0f}") in section
    assert f"all {k['tp_a'] + k['fn_a']:.0f} injected defects" in section
    assert "frozen before the subtle wording was written" in section   # registration 9.2
    reg = _committed("registered_analysis.json")["hypotheses"]
    for h in ("H1", "H2", "H3"):                                 # D054: both ways, in the README
        for seed, v in reg[h]["retry_sensitivity"]["without"].items():
            assert f"world {seed}" in section
            assert (f"{v['point']:+,.0f} [{v['ci95'][0]:+,.0f}, {v['ci95'][1]:+,.0f}]"
                    in section), (h, seed)


# ---------------------------------------------------------------------------
# H5 by defect class (scripts/build_v22_h5.py; docs/DECISIONS.md D058)
# ---------------------------------------------------------------------------
def _h5_analyse(**kw) -> dict:
    h = H.analyse(V22 / "episodes_v22.jsonl", V22 / "registered_analysis.json", **kw)
    h.pop("_texture_source")
    return json.loads(json.dumps(h, sort_keys=True, default=str))   # through JSON, like the build


def test_h5_decomposition_artifact_is_current_and_reconciles_with_the_registered_reading(tmp_path):
    h = _committed("h5_decomposition.json")
    assert h == _h5_analyse()                                 # worlds if on disk, else the list
    assert h == _h5_analyse(worlds_root=tmp_path / "none")    # a clone: the committed list
    p = _committed("registered_analysis.json")["hypotheses"]["H5"]["primary"]
    r = h["contrasts"]["registered_all_classes"]
    assert r["point"] == pytest.approx(p["point"]) and r["ci95"] == p["ci95"]
    assert r["n_worlds"] == p["n_worlds"] and r["status"] == "registered (H5)"
    # the class rows add up to the registered point estimate, and so do the three groups
    total = sum(v["contribution_to_delta_per_world"] for v in h["per_class"].values())
    assert total == pytest.approx(p["point"], abs=1e-6)
    g = h["groups"]
    assert sum(g[k]["contribution_to_delta_per_world"] for k in
               ("surface_form", "semantic", "other")) == pytest.approx(p["point"], abs=1e-6)
    # counts agree with the per-world artifact
    post = _committed("analysis_posthoc.json")["registered_per_world"]["H5"]
    k = post["counts_shared_worlds"]
    assert (g["all"]["tp_a"], g["all"]["fp_a"], g["all"]["tp_b"], g["all"]["fp_b"]) == (
        k["tp_a"], k["fp_a"], k["tp_b"], k["fp_b"])
    assert (r["n_b_cheaper"], r["n_a_cheaper"], r["n_tied"]) == (
        post["n_b_cheaper"], post["n_a_cheaper"], post["n_tied"])
    # slices that partition the classes add up too (the loss is additive over classes)
    c = h["contrasts"]
    assert (c["surface_form_class_only"]["point"] + c["without_surface_form_class"]["point"]
            == pytest.approx(p["point"], abs=1e-6))
    assert c["surface_form_class_only"]["point"] == pytest.approx(
        g["surface_form"]["contribution_to_delta_per_world"], abs=1e-6)
    assert c["semantic_classes_only"]["point"] == pytest.approx(
        g["semantic"]["contribution_to_delta_per_world"], abs=1e-6)
    n_with = c["worlds_with_surface_form_defect"]["n_worlds"]
    n_without = c["worlds_without_surface_form_defect"]["n_worlds"]
    assert n_with + n_without == p["n_worlds"]
    assert (c["worlds_with_surface_form_defect"]["point"] * n_with
            + c["worlds_without_surface_form_defect"]["point"] * n_without
            ) / p["n_worlds"] == pytest.approx(p["point"], abs=1e-6)


def test_h5_semantic_aggregate_follows_registration_9_1_and_post_hoc_rows_say_so():
    h = _committed("h5_decomposition.json")
    reg_text = (REPO / "PRE-REGISTRATION-V3.md").read_text()
    kinds = h["class_kinds"]
    assert kinds["surface_form"] == ["scan_cutoff_delivery"]
    assert sorted(kinds["semantic"]) == ["expense_personal_mixed", "scan_ineligible_credit_desc",
                                         "scan_personal_expense"]
    for cls in kinds["surface_form"] + kinds["semantic"]:     # named by the registration
        assert f"`{cls}`" in reg_text
    assert "scan_cutoff_delivery" not in h["groups"]["semantic"]["classes"]
    sem = h["groups"]["semantic"]
    assert h["semantic_recall"]["b"] == [sem["tp_b"], sem["defects"]]
    assert sem["defects"] == sum(h["per_class"][c]["defects"] for c in kinds["semantic"])
    for name, c in h["contrasts"].items():                    # one registered row only
        assert (c["status"] == "registered (H5)") == (name == "registered_all_classes"), name
        assert c["status"] in ("registered (H5)", "post_hoc")
    assert h["sensitivity_without_surface_form_class"]["post_hoc"] is True
    assert set(h["sensitivity_without_surface_form_class"]["price_grid"]) == {
        f"{p}_r{r}" for p in T.PROFILES for r in T.REWORKS}
    # every arm of the slice has a texture count; a false positive on texture is a false positive
    rows = R.load_pool_rows(V22 / "episodes_v22.jsonl")["v22_subtle"]
    assert set(h["texture"]["by_arm_noise"]) == {f"{r['arm']}|{r['noise']}" for r in rows}
    for v in h["texture"]["by_arm_noise"].values():
        assert v["fp_on_texture_matched_class"] <= v["fp_on_texture_any_class"] <= v["fp_total"]
        assert sum(v["fp_by_claimed_class"].values()) == v["fp_total"]
    assert h["texture"]["named_in_9_3"] == ["decoy_receipt", "paraphrased_purchase_danfe",
                                            "benign_narration_suffix"]


def test_h5_class_filter_and_false_positive_helpers_use_the_repo_scorer():
    rows = R.load_pool_rows(V22 / "episodes_v22.jsonl")["v22_subtle"]
    cell = [r for r in rows if r["arm"] == "agent_v2_fixed+glm-flash" and r["noise"] == "clean"]
    assert cell
    for r in cell[:5]:
        fps = H.false_positives(r)
        assert len(fps) == r["fp"]                 # the stored scorer count of the episode
        classes = {d["defect_class"] for d in r["defects"]} | {
            f["defect_class"] for f in r["findings"]}
        parts = [H.class_tally([r], c) for c in classes]
        assert sum(t["tp"] for t in parts) == r["tp"] and sum(t["fp"] for t in parts) == r["fp"]
        assert sum(t["fn"] for t in parts) == r["fn"]
    # a finding citing a texture scan is counted, one citing something else is not
    tex = {"decoy_receipt": ["r1"], "paraphrased_purchase_danfe": ["d1"],
           "benign_canhoto_stamp": [], "benign_narration_suffix": ["77"]}
    assert H.cited_texture({"citations": [{"file": "docs/scans/d1.png"}]}, tex) == {
        "paraphrased_purchase_danfe"}
    assert H.cited_texture({"citations": [{"file": "ecd.txt", "key": "77"}]}, tex) == {
        "benign_narration_suffix"}
    assert H.cited_texture({"citations": [{"file": "efd_contrib.txt", "key": "77"},
                                          {"file": "docs/scans/zz.png"}]}, tex) == set()


def test_h5_texture_inventory_rule_matches_the_scan_inventory_rule(tmp_path):
    inv = json.loads(H.TEXTURE.read_text())
    assert set(map(int, inv["seeds"])) == set(R.EXPECTED["v22_subtle"])
    for w in inv["seeds"].values():
        assert set(w) == set(H.TEXTURE_KINDS)
    tex, source = H.load_texture(H.TEXTURE, tmp_path / "no-worlds")     # a clone: no worlds
    assert source == "committed_inventory" and tex == inv["seeds"]
    with pytest.raises(SystemExit):                                     # neither: stop
        H.load_texture(tmp_path / "missing.json", tmp_path / "no-worlds")
    if any(H.SUBTLE_WORLDS.glob("seed*")):
        assert H.texture_on_disk() == inv["seeds"]                      # worlds are authoritative


def test_h5_tables_are_current_and_carry_the_registered_rows():
    h = _committed("h5_decomposition.json")
    made = {"v22_h5_classes.tex": H.classes_table(h), "v22_h5_contrasts.tex": H.contrasts_table(h),
            "v22_h5_texture_fp.tex": H.texture_table(h)}
    for name, text in made.items():
        assert text.startswith("% auto-generated by scripts/build_v22_h5.py from "), name
        assert text.count("\\begin{tabular}") == 1, name
        body = [ln for ln in text.splitlines() if ln.endswith("\\\\")]
        assert len({ln.count(" & ") for ln in body}) == 1, name
        assert (V22 / "tables" / name).read_text() == text, name
        assert (REPO / "paper" / "tables" / name).read_text() == text, name
    cls = made["v22_h5_classes.tex"]
    for c in ("scan\\_cutoff\\_delivery", "expense\\_personal\\_mixed",
              "scan\\_personal\\_expense", "scan\\_ineligible\\_credit\\_desc"):
        assert f"\\texttt{{{c}}}" in cls
    assert "date format (surface form)" in cls and "semantic classes, total" in cls
    con = made["v22_h5_contrasts.tex"]
    n_rows = len([ln for ln in con.splitlines() if ln.endswith("\\\\")]) - 1
    assert con.count("& registered \\\\") == 1 and con.count("& post hoc \\\\") == n_rows - 1
    # the subtle table has the fourth lexical class and names the date-format column
    sub = (REPO / "paper/tables/v22_subtle.tex").read_text()
    assert "expense\\_personal\\_mixed} (sem.)" in sub and "cutoff\\_delivery} (date)" in sub
    assert sub == (V22 / "tables" / "v22_subtle.tex").read_text()
    pc = h["per_class"]["expense_personal_mixed"]
    agent = next(ln for ln in sub.splitlines()
                 if ln.startswith("\\texttt{agent\\_v2\\_fixed+glm-flash} & clean"))
    assert f"& {pc['tp_b']}/{pc['defects']} &" in agent


def test_h5_is_not_described_as_a_wording_result_anywhere():
    """D058: the registered reading stays; the margin is the date-format class."""
    h = _committed("h5_decomposition.json")
    sur, sem, c = h["groups"]["surface_form"], h["semantic_recall"]["b"], h["contrasts"]
    assert sur["share_of_delta"] > 0.5                       # what the prose says
    assert c["without_surface_form_class"]["decision"] != "supported_direction"
    readme = (REPO / "README.md").read_text()
    assert f"{sem[0]} of {sem[1]} defects" in readme and f"{sem[0]}/{sem[1]}" in readme
    assert "date format" in readme and "D058" in readme
    wo = c["without_surface_form_class"]
    assert (f"{wo['point']:+,.0f} [{wo['ci95'][0]:+,.0f}, {wo['ci95'][1]:+,.0f}]") in readme
    assert f"agent cheaper in {wo['n_b_cheaper']} worlds, floor in {wo['n_a_cheaper']}" in readme
    ta = h["texture"]["by_arm_noise"]["agent_v2_fixed+glm-flash|clean"]
    assert (f"{ta['fp_on_texture_matched_class']} of the {ta['fp_total']} take a benign texture "
            f"item for the defect it imitates, {ta['fp_on_texture_any_class']} cite one") in readme
    tex = (REPO / "paper/malha.tex").read_text()
    stale = ["the one cell where the agent is ahead", "the one place where an agent beats",
             "is the regime where an agent could earn its cost",
             "the same inexpensive agent is cheaper than\nevery frozen floor. That cell",
             "because no agent was run on clean scans there",
             "a deterministic pipeline carries the floor", "D001--D056",
             "the one thing it adds"]
    for phrase in stale:
        assert phrase not in tex, phrase
    for macro in ("\\vttHfiveSurfaceShare", "\\vttHfiveSemTP", "\\vttHfiveNoSurfDelta",
                  "\\vttHfiveTextureFP", "\\vttHfiveWithoutDelta"):
        assert macro in tex, macro
    macros = (REPO / "paper/tables/v22_prose_macros.tex").read_text()
    for name in set(re.findall(r"\\vtt[A-Za-z]+", tex)):      # no macro the generator lacks
        assert f"\\newcommand{{{name}}}" in macros, name
    for label in ("tab:v22h5classes", "tab:v22h5contrasts", "tab:v22h5texture"):
        assert f"\\label{{{label}}}" in tex and f"\\ref{{{label}}}" in tex
    for doc in ("paper/blog.md", "CITATION.cff", ".zenodo.json", "llms.txt"):
        text = " ".join((REPO / doc).read_text().split())
        assert "date format" in text, doc
    decisions = (REPO / "docs/DECISIONS.md").read_text()
    d58 = " ".join(decisions[decisions.index("\n## D058"):].split())
    assert "Reversal clause" in d58 and "post hoc" in d58 and "h5_decomposition.json" in d58
    assert not re.search(r"[+-]\d,\d{3} \[", d58)              # D058 points, it does not quote
    # which tags are present is the tag audit's observation, not a typed sentence (D073);
    # the sentence this test used to require is the one the audit contradicts
    assert "are not present in this one" not in tex
    assert "\\provTagState" in tex and "{tables/provenance_tags}" in tex
