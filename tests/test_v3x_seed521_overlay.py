"""Seed-521 overlay x521.1 (D099): an exploratory generation path outside
src/. The tests pin that the frozen tree is left as found, that each switch
does what the note says and nothing else, the counterfactuals, the gate
inside `generate`, the draft patch against a scratch copy of src/, and that
the committed report carries the readings the note cites.

Only development seeds (8001-8060, spent by D084) and the D054/D069 seeds are
built here. The held-out range 8101-8160 is read from the report, never built.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "results" / "v3x_seed521" / "REPORT.json"
PROTO = ROOT / "results" / "v3x_seed521" / "PROTOCOL.json"


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


x = _load("v3x_overlay")
rep = _load("v3x_overlay_report")
d084 = x.d084
D = Decimal
J100 = x.J100_CLASS


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


def _frozen_state():
    import malha.forge.defects as fx
    import malha.forge.generator as gen
    from malha.forge import ledger
    return (gen.inject, ledger.j100_rows, ledger.j150_rows,
            dict(fx.INJECTORS), dict(fx.POST_INJECTORS))


# ---- the frozen tree is left as found --------------------------------------
def test_frozen_modules_are_restored_also_after_an_error():
    from malha.forge.generator import build_world
    before = _frozen_state()
    books = d084.book_texts(build_world(8001))
    x.build(8001, None, edit=("unbalanced_entry", "leading"))
    with pytest.raises(ValueError), x.overlay():
        build_world(8001, defect_classes=["no_such_class"])
    with pytest.raises(ValueError), x.overlay({"not_a_switch"}):
        pass
    assert _frozen_state() == before
    assert d084.book_texts(build_world(8001)) == books


@pytest.mark.parametrize("seed", [521, 635, 8003])
def test_no_switch_is_the_frozen_generator(seed):
    from malha.forge import GEN_VERSION
    from malha.forge.generator import build_world
    a, b = build_world(seed), x.build(seed, None, switches=x.NONE)
    assert d084.book_texts(a) == d084.book_texts(b)
    assert d084._plain(a["defects"]) == d084._plain(b["defects"])
    assert b["gen_version"] == GEN_VERSION


def test_overlay_world_never_carries_a_generator_version():
    from malha.forge import GEN_VERSION
    w = x.build(8004, None)
    assert w["gen_version"] == x.gen_label() != GEN_VERSION
    assert x.gen_label().startswith(GEN_VERSION + "+")


# ---- each switch alone ------------------------------------------------------
def test_noop_guard_alone_changes_no_development_world():
    for seed in (8001, 8002, 8016):
        a = x.build(seed, None, switches=x.NONE)
        b = x.build(seed, None, switches=frozenset(["j100_noop_guard"]))
        assert d084.book_texts(a) == d084.book_texts(b)


def test_ledger_switch_alone_changes_only_the_j150_top_row():
    a = x.build(8001, [], switches=x.NONE)
    b = x.build(8001, [], switches=frozenset(["ledger_debit_positive"]))
    assert a["j100"] == b["j100"]
    diff = [r["cod_agl"] for r, s in zip(a["j150"], b["j150"]) if r != s]
    assert diff == ["4"]
    rows = {r["cod_agl"]: r for r in b["j150"]}
    assert rows["4"]["vl"] == abs(rows["4.01"]["vl"] - rows["4.02"]["vl"] - rows["4.03"]["vl"])
    frozen = {r["cod_agl"]: r for r in a["j150"]}
    assert frozen["4"]["vl"] == frozen["4.01"]["vl"] + frozen["4.02"]["vl"] + frozen["4.03"]["vl"]


def test_j150_flag_follows_the_sign():
    from malha.forge.company import chart_of_accounts
    acc = chart_of_accounts()
    loss = {"4.01.01": D("100.00"), "4.02.01": D("250.00")}
    rows = {r["cod_agl"]: r for r in x.j150_rows_debit_positive(acc, loss)}
    assert (rows["4"]["vl"], rows["4"]["ind_vl"]) == (D("150.00"), "D")
    assert (rows["4.01"]["vl"], rows["4.01"]["ind_vl"]) == (D("100.00"), "R")
    assert (rows["4.02"]["vl"], rows["4.02"]["ind_vl"]) == (D("250.00"), "D")


def test_streams_switch_is_d084s_scheme():
    a = x.build(8005, None, switches=frozenset(["per_class_streams"]))
    b = d084.build(8005, None, "per_class")
    assert d084._plain(a["defects"]) == d084._plain(b["defects"])
    assert d084.book_texts(a) == d084.book_texts(b)


# ---- the oracle -------------------------------------------------------------
def test_frozen_j150_top_row_is_caught_and_overlay_row_is_not():
    frozen = d084.book_texts(x.build(8001, [], switches=x.NONE))[0]
    assert [f["key"] for f in x.j150_findings(frozen)] == ["4"]
    assert x.j150_findings(d084.book_texts(x.build(8001, []))[0]) == []


def test_recompute_without_the_rule_is_the_frozen_recompute():
    from malha.oracle.oracle import recompute
    ecd, efd, post = d084.book_texts(x.build(8002, [J100]))
    assert x.recompute(ecd, efd, post, switches=x.NONE) == recompute(ecd, efd, post)
    extra = [f for f in x.recompute(ecd, efd, post) if f not in recompute(ecd, efd, post)]
    assert {f["rule_id"] for f in extra} <= {x.RULE_AGG, x.RULE_J150}


def test_every_candidate_row_of_one_overlay_world_is_cited_once():
    r = rep.rows_one(8003)
    kinds = {row["kind"] for row in r["rows"]}
    assert kinds == {"A", "S"}
    assert all(row["once"] and not row["noop"] and row["gap_ok"] for row in r["rows"])
    assert all(row["frozen"] == (row["kind"] == "A") for row in r["rows"])


def test_contra_account_world_is_silent_under_the_overlay_and_not_without_the_ledger():
    c = rep.contra_world()
    assert c["inv_j100_agg_findings"] == 0 and c["inv_j150_i355_findings"] == 0
    assert c["findings"] == []
    assert d084.contra_account()["aggregate_findings"]      # D084: frozen ledger, rule fires


def test_coverage_names_a_row_no_rule_reads():
    ecd = d084.book_texts(x.build(8001, []))[0]
    assert x.coverage(ecd)["unread"] == []
    lines = ecd.splitlines()
    i = next(n for n, ln in enumerate(lines) if ln.startswith("|J100|1.01|"))
    lines[i] = lines[i].replace("|J100|1.01|", "|J100|9.99|")
    assert x.coverage("\n".join(lines) + "\n")["unread"] == ["9.99"]


# ---- the no-op guard --------------------------------------------------------
def test_noop_guard_never_picks_a_row_the_break_would_not_move():
    import malha.forge.defects as fx
    base = x.build(8001, [])
    base["j100"].insert(0, {"cod_agl": "1.01.99", "nivel": 3, "ind_grp": "A",
                            "descr": "centavos", "vl": D("0.03"), "ind_dc": "D"})

    class First:
        @staticmethod
        def choice(seq):
            return seq[0]
    frozen = fx.POST_INJECTORS[J100](copy.deepcopy(base), First())
    assert frozen["params"] == {"cod_agl": "1.01.99", "vl_doc": "0.00"}
    with x.overlay():
        guarded = fx.POST_INJECTORS[J100](copy.deepcopy(base), First())
        only = copy.deepcopy(base)
        only["j100"] = only["j100"][:1]
        with pytest.raises(ValueError):
            fx.POST_INJECTORS[J100](only, First())
    assert guarded["params"]["cod_agl"] != "1.01.99" and D(guarded["params"]["vl_doc"]) > 0


# ---- per-injector streams: what they isolate and what they do not ----------
def test_a_trailing_draw_in_one_injector_moves_no_other_class():
    classes = ["unbalanced_entry", "duplicate_posting", "scan_cutoff_delivery", J100,
               "apuracao_vs_dre"]
    base = d084._by_class(x.build(8007, classes)["defects"])
    for cls in classes:
        got = d084._by_class(x.build(8007, classes, edit=(cls, "trailing"))["defects"])
        assert got == base, cls


def test_a_leading_draw_moves_only_through_the_world_not_through_the_stream():
    """The edited injector may pick differently; another class moves only if
    its candidate list changed. The J100 break draws after rederive from rows
    no posting-level pick removes, so here it stays."""
    classes = ["scan_cutoff_delivery", J100]
    base = d084._by_class(x.build(521, classes)["defects"])
    got = d084._by_class(x.build(521, classes, edit=("scan_cutoff_delivery", "leading"))
                         ["defects"])
    assert got[J100][0]["params"]["cod_agl"] == base[J100][0]["params"]["cod_agl"]


def test_second_injection_of_a_class_has_its_own_stream():
    one = x.build(8009, ["unbalanced_entry"])["defects"]
    two = x.build(8009, ["unbalanced_entry", "unbalanced_entry"])["defects"]
    assert d084._plain(two[0]) == d084._plain(one[0])
    assert d084._plain(two[1]) != d084._plain(two[0])


# ---- generation with the gate inside ---------------------------------------
def test_generate_writes_a_gated_labelled_world_and_is_deterministic(tmp_path):
    from malha.forge.generator import world_hash
    a = x.generate(8002, tmp_path / "a")
    b = x.generate(8002, tmp_path / "b")
    assert a["found"] == a["total"] > 0
    assert a["world_hash"] == b["world_hash"] == world_hash(tmp_path / "a")
    man = json.loads((tmp_path / "a" / "world.json").read_text())
    assert man["gen_version"] == x.gen_label()
    assert not (tmp_path / "a.ungated").exists()


def test_generate_refuses_and_leaves_nothing_when_the_gate_misses(tmp_path):
    """Counterfactual: the overlay generator with the frozen oracle as its
    gate. A break forced onto an aggregate row is the D054/D069 miss; the
    world must not survive it."""
    import malha.forge.defects as fx
    sw = x.ALL - {"agg_rule"}
    real = fx.POST_INJECTORS[J100]

    def on_aggregate(world, rng):
        class Agg:
            @staticmethod
            def choice(seq):
                return next(r for r in seq if r["cod_agl"] == "1.01")
        return real(world, Agg())

    fx.POST_INJECTORS[J100] = on_aggregate
    try:
        with pytest.raises(x.GateFailure) as e:
            x.generate(8001, tmp_path / "w", [J100], switches=sw)
        assert e.value.receipt["missed"] == [J100]
        assert list(tmp_path.iterdir()) == []
        ok = x.generate(8001, tmp_path / "w", [J100])        # full overlay: recovered
        assert ok["j100_findings"] == [f"{x.RULE_AGG}:1.01"]
    finally:
        fx.POST_INJECTORS[J100] = real


def test_precheck_refuses_a_seed_whose_defect_free_world_is_not_silent():
    """With the frozen ledger and the overlay rules, every seed's defect-free
    world has a wrong J150 top row: the precheck stops before injection."""
    with pytest.raises(x.CoverageError):
        x.precheck(8001, switches=x.ALL - {"ledger_debit_positive"})
    assert x.precheck(8001)["findings_on_defect_free_world"] == []


# ---- the draft patch --------------------------------------------------------
def test_patch_applies_to_a_scratch_copy_and_src_is_untouched(tmp_path):
    before = subprocess.run(["git", "status", "--porcelain", "--", "src"], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout
    src = rep.patched_tree(tmp_path)
    changed = sorted(p.relative_to(src).as_posix() for p in src.rglob("*.py")
                     if p.read_bytes() != (ROOT / "src" / p.relative_to(src)).read_bytes())
    assert changed == ["malha/engine/invariants.py", "malha/forge/__init__.py",
                       "malha/forge/defects.py", "malha/forge/generator.py",
                       "malha/forge/ledger.py", "malha/oracle/oracle.py"]
    after = subprocess.run(["git", "status", "--porcelain", "--", "src"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout
    assert before == after


def test_patched_src_writes_the_overlay_world():
    r = rep.patched_src([8002], workers=1)
    assert r["patched_gen_version"] == "3.0-draft" != x.gen_label()
    for k in ("worlds_with_every_file_but_world_json_byte_equal",
              "worlds_with_equal_world_json_but_for_gen_version",
              "worlds_with_the_same_gate", "worlds_with_the_same_engine_findings"):
        assert r[k] == 1, k


# ---- protocol and report ----------------------------------------------------
def test_held_out_range_is_disjoint_from_every_other_range():
    held = set(rep.HOLDOUT_SEEDS)
    for lo, hi in ((501, 530), (601, 660), (701, 730), (801, 860), (8001, 8060)):
        assert not held & set(range(lo, hi + 1))
    proto = json.loads(PROTO.read_text())
    assert proto["held_out_seeds"] == [rep.HOLDOUT_SEEDS[0], rep.HOLDOUT_SEEDS[-1]]
    assert proto["pass_rules"] == rep.RULES


def test_protocol_was_committed_before_the_report():
    def first(path):
        out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H", "--", path],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        return out[-1] if out else None
    p, r = first("results/v3x_seed521/PROTOCOL.json"), first("results/v3x_seed521/REPORT.json")
    if p is None or r is None:
        pytest.skip("history not available (shallow or uncommitted)")
    assert p != r
    assert subprocess.run(["git", "merge-base", "--is-ancestor", p, r], cwd=ROOT,
                          check=False).returncode == 0


def test_report_verdict_is_what_the_readings_say(art):
    v = art["protocol"]["verdict"]
    assert set(v) == set(rep.RULES)
    assert art["protocol"]["rules_passed"] == sum(v.values())
    assert art["protocol"]["sha256"] == rep._sha("results/v3x_seed521/PROTOCOL.json")
    h = art["held_out_range_8101_8160"]
    for p in h["generation"].values():
        assert v["R1_generation_gate"] == (
            p["worlds_generated"] == p["n_worlds"]
            and p["defects_recovered_by_overlay_gate"] == p["defects_total"]) or \
            not v["R1_generation_gate"]
        assert p["gen_version_labels"] == [x.gen_label()]
        assert p["refused_worlds_left_on_disk"] == 0
    assert h["generation"]["overt"]["n_worlds"] == len(rep.HOLDOUT_SEEDS)
    assert v["R5_draw_isolation"] == (
        h["isolation"]["one_injector_takes_one_more_draw_after_its_work"]["moved"] == 0)
    assert v["R6_determinism"] == h["generated_twice"]["equal_world_hashes"]
    assert h["patched_src"]["patch_sha256"] == rep._sha("migration/gen3_draft/src.patch")


def test_report_carries_the_readings_the_note_cites(art):
    dev = art["development_range_8001_8060"]
    sw = dev["each_switch_alone_against_the_frozen_generator"]
    assert sw["no_switch_is_the_frozen_generator"] == sw["n_worlds"]
    assert sw["j100_noop_guard"]["worlds_whose_books_differ_from_frozen"] == 0
    assert sw["ledger_debit_positive"]["worlds_whose_books_differ_from_frozen"] == sw["n_worlds"]
    j = art["frozen_generator_j150"]
    assert j["rows_cited"] == ["4"]
    for cell in j["by_pool"].values():
        assert cell["worlds_where_inv_j150_i355_fires"] == cell["n_worlds"] \
            == cell["worlds_where_row_4_is_revenue_plus_costs"]
    for seed in ("521", "635", "647"):
        c = art["d054_d069_seeds_design_check"][seed]
        assert not c["frozen_oracle"]["j100_break_recovered"]
        assert c["overlay_oracle"]["j100_break_recovered"]
        assert c["overlay_oracle"]["j100_findings"] == [
            f"{x.RULE_AGG}:{c['frozen_generator_row']}"]
    s = art["d054_d069_seeds_design_check"]["seed_521_under_the_overlay"]
    assert s["j100_row"] == s["j100_row_after_edit"]
