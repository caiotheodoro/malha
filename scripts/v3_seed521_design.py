"""Gen 3.0 design prototype for the two changes the seed-521 diagnosis asks for
(docs/DECISIONS.md D056, D069), written OUTSIDE `src/`.

Nothing here is the oracle or the generator. `src/malha/` is frozen at
GEN_VERSION 2.2 and is imported, never edited. This module holds

  1. a PROPOSED oracle invariant, `INV-J100-AGG`: a J100 row whose code is a
     synthetic I050 account must equal the signed sum of the December I155
     closings of the analytic accounts below it. The frozen `INV-J100-I155`
     reads only J100 rows that are analytic accounts; the injector draws among
     all non-zero rows. The reference is I155, not the J100 rows below, so one
     broken row yields one finding.
  2. a PROPOSED injection scheme, one RNG stream per (seed, class, occurrence)
     and one for the class draw, applied through an orchestrator that mirrors
     the frozen `forge.defects.inject` line for line and calls the frozen
     injectors unchanged.

and the counterfactual measurements that say what each proposal does and does
not buy. `build` writes results/v3_design/seed521_design.json; `build --check`
rebuilds and fails on drift. No pool world, no episode row and no registered
result is produced or changed. Worlds built here are scratch worlds; the ones
built with per-class streams are worlds of a generator that does not exist.

  uv run python scripts/v3_seed521_design.py build [--workers 4]
  uv run python scripts/v3_seed521_design.py build --check

See docs/V3_SEED521_DESIGN.md.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "v3_design" / "seed521_design.json"
DESIGN_DIR = ROOT / "results" / "v22" / "design"
COMMITTED_GATES = {"confirmatory_601_660": DESIGN_DIR / "oracle_gate_confirmatory.json",
                   "subtle_701_730": DESIGN_DIR / "oracle_gate_subtle.json"}
DESIGN_FILES = {"confirmatory_601_660": DESIGN_DIR / "confirmatory_601_660.json",
                "subtle_701_730": DESIGN_DIR / "subtle_701_730.json"}

RULE_AGG = "INV-J100-AGG"
J100_CLASS = "j100_vs_i155_break"
FOCUS_SEED = 521
LEGACY_SEEDS = list(range(501, 531))
# Scratch range used to shape this design. It has been looked at and is
# therefore spent: no later registration may draw confirmatory seeds from it.
DESIGN_SEEDS = list(range(8001, 8061))
ALONE_SEEDS = DESIGN_SEEDS[:20]
FROZEN_SOURCES = ["src/malha/forge/defects.py", "src/malha/forge/generator.py",
                  "src/malha/forge/ledger.py", "src/malha/engine/invariants.py",
                  "src/malha/oracle/oracle.py"]

D = Decimal


# --------------------------------------------------------------------------
# 1. proposed invariant: read from the rendered ecd.txt only
# --------------------------------------------------------------------------
def _dec(s: str) -> Decimal:
    return D((s or "0").replace(",", "."))


def ecd_view(ecd_text: str) -> dict:
    """I050 chart, December I155 closings (debit-positive) and J100 rows, with
    the field positions `engine.invariants` uses."""
    from malha.records import parse_file
    recs = parse_file(ecd_text)
    chart: dict[str, dict] = {}
    for r in recs:
        if r.reg == "I050" and len(r.fields) > 5:
            chart[r.fields[4]] = {"ind_cta": r.fields[2], "sup": r.fields[5]}
    dec_close: dict[str, Decimal] = {}
    in_dec = False
    for r in recs:
        if r.reg == "I150":
            in_dec = len(r.fields) > 1 and r.fields[1][2:4] == "12"
        if r.reg == "I155" and in_dec:
            v = _dec(r.fields[6])
            ind = r.fields[7] if len(r.fields) > 7 else "D"
            dec_close[r.fields[0]] = v if ind == "D" else -v
    j100 = []
    for r in recs:
        if r.reg != "J100":
            continue
        v = _dec(r.fields[4]) if len(r.fields) > 4 else D(0)
        ind = r.fields[5] if len(r.fields) > 5 else "D"
        j100.append({"cod_agl": r.fields[0], "signed": v if ind == "D" else -v,
                     "line": r.line})
    return {"chart": chart, "dec_close": dec_close, "j100": j100}


def analytic_below(chart: dict[str, dict], cod: str) -> list[str]:
    """Analytic accounts whose COD_CTA_SUP chain reaches `cod`. The chain is
    followed as filed; the dotted shape of the code is not used."""
    out = []
    for acc, meta in chart.items():
        if meta["ind_cta"] != "A":
            continue
        cur, hops = meta["sup"], 0
        while cur and hops <= len(chart):
            if cur == cod:
                out.append(acc)
                break
            cur, hops = chart.get(cur, {}).get("sup", ""), hops + 1
    return sorted(out)


def aggregate_findings(ecd_text: str) -> list[dict]:
    """PROPOSED `INV-J100-AGG`. One finding per J100 row on a synthetic account
    whose value differs from the roll-up of the December I155 closings."""
    view = ecd_view(ecd_text)
    chart = view["chart"]
    out = []
    for row in view["j100"]:
        cod = row["cod_agl"]
        if chart.get(cod, {}).get("ind_cta") != "S":
            continue
        rollup = sum((view["dec_close"].get(a, D(0)) for a in analytic_below(chart, cod)),
                     D(0))
        if rollup != row["signed"]:
            out.append({"rule_id": RULE_AGG, "file": "ecd.txt", "line": row["line"],
                        "record": "J100", "key": cod,
                        "detail": f"J100 {cod}={row['signed']} vs I155 roll-up {rollup}",
                        "gap": str(abs(rollup - row["signed"])),
                        "layer": "L2-proposed", "defect_class": J100_CLASS})
    return out


def j100_coverage(ecd_text: str) -> dict:
    """How many J100 rows each invariant reads. A row in `unread` is one no
    invariant would compare with anything."""
    view = ecd_view(ecd_text)
    kinds = [view["chart"].get(r["cod_agl"], {}).get("ind_cta") for r in view["j100"]]
    return {"rows": len(kinds), "read_by_frozen_leaf_invariant": kinds.count("A"),
            "read_by_proposed_aggregate_invariant": kinds.count("S"),
            "unread": sorted(r["cod_agl"] for r, k in zip(view["j100"], kinds)
                             if k not in ("A", "S"))}


def recompute_proposed(ecd: str, efd: str, postings: str) -> list[dict]:
    """Frozen findings plus the proposed aggregate findings."""
    from malha.oracle.oracle import recompute
    return recompute(ecd, efd, postings) + aggregate_findings(ecd)


# --------------------------------------------------------------------------
# 2. proposed injection streams
# --------------------------------------------------------------------------
def class_stream(seed: int, cls: str, occurrence: int = 0) -> random.Random:
    """String-seeded, like the generator's `f"{seed}:scan-plan"` stream."""
    return random.Random(f"{seed}:inject:{cls}:{occurrence}")


def class_draw_stream(seed: int) -> random.Random:
    return random.Random(f"{seed}:inject:classes")


def inject_streams(world: dict, classes: list[str] | None, rng_for, draw_rng,
                   rederive_fn=None) -> tuple[dict, list[dict]]:
    """`forge.defects.inject`, with the stream of each injector supplied by
    `rng_for(cls, occurrence)` and the class draw by `draw_rng`. Passing the
    same Random for both reproduces the frozen function (test-enforced)."""
    from malha.forge import defects as fx
    w = copy.deepcopy(world)
    if classes is None:
        impl = [k for k, v in fx.REGISTRY.items() if v["implemented"]]
        classes = draw_rng.sample(impl, k=draw_rng.randint(1, min(3, len(impl))))
    for cls in classes:
        if cls not in fx.INJECTORS and cls not in fx.POST_INJECTORS:
            raise ValueError(f"defect class '{cls}' is registered but not implemented")
    seen: dict[str, int] = {}

    def rng(cls: str) -> random.Random:
        k = seen.get(cls, 0)
        seen[cls] = k + 1
        return rng_for(cls, k)

    defects = []
    w["_touched_docs"], w["_touched_lctos"] = set(), set()
    ordered = ([c for c in classes if c in fx.INJECTORS and c not in fx.SCAN_CLASSES]
               + [c for c in classes if c in fx.SCAN_CLASSES])
    for cls in ordered:
        d = fx.INJECTORS[cls](w, rng(cls))
        defects.append(d)
        params = d.get("params", {})
        if params.get("doc_id"):
            w["_touched_docs"].add(params["doc_id"])
        for k in ("num_lcto", "dup_num_lcto"):
            if params.get(k):
                w["_touched_lctos"].add(params[k])
    del w["_touched_docs"], w["_touched_lctos"]
    if rederive_fn is not None:
        rederive_fn(w)
    for cls in classes:
        if cls in fx.POST_INJECTORS:
            defects.append(fx.POST_INJECTORS[cls](w, rng(cls)))
    return w, defects


@contextlib.contextmanager
def stream_mode(mode: str):
    """Within the block `forge.generator.build_world` injects with `mode`:
    `frozen` (the function under src/, untouched), `shared_mirror` (this
    module's orchestrator fed the one shared stream) or `per_class`. The
    module attribute is swapped in memory and restored; no file changes."""
    import malha.forge.generator as gen
    if mode == "frozen":
        yield
        return
    real = gen.inject

    def patched(world, classes, shared_rng, rederive_fn=None):
        if mode == "shared_mirror":
            return inject_streams(world, classes, lambda *_: shared_rng, shared_rng,
                                  rederive_fn)
        seed = world["seed"]
        return inject_streams(world, classes, lambda c, k: class_stream(seed, c, k),
                              class_draw_stream(seed), rederive_fn)

    gen.inject = patched
    try:
        yield
    finally:
        gen.inject = real


@contextlib.contextmanager
def extra_draw(cls: str | None, where: str):
    """Counterfactual edit of ONE injector: it consumes one more draw from the
    stream it is handed, before (`leading`) or after (`trailing`) its own
    work. A trailing draw leaves that injector's own defect as it was."""
    from malha.forge import defects as fx
    if cls is None:
        yield
        return
    table = fx.INJECTORS if cls in fx.INJECTORS else fx.POST_INJECTORS
    real = table[cls]

    def edited(world, rng):
        if where == "leading":
            rng.random()
        d = real(world, rng)
        if where == "trailing":
            rng.random()
        return d

    table[cls] = edited
    try:
        yield
    finally:
        table[cls] = real


def build(seed: int, classes: list[str] | None, mode: str = "frozen",
          profile: str = "overt", edit: tuple[str, str] | None = None) -> dict:
    from malha.forge.generator import build_world
    with stream_mode(mode), extra_draw(*(edit or (None, ""))):
        return build_world(seed, defect_classes=classes, lexical_profile=profile)


def book_texts(world: dict) -> tuple[str, str, str]:
    """ecd.txt, efd_contrib.txt and postings.jsonl as `generator.emit` writes
    them (test-enforced), without rendering the scan layer."""
    from malha.forge.defects import apply_file_ops
    from malha.forge.render import render_ecd, render_efd_contrib, render_postings_jsonl
    return (apply_file_ops(render_ecd(world), world["defects"], "ecd"),
            apply_file_ops(render_efd_contrib(world), world["defects"], "efd"),
            render_postings_jsonl(world["lctos"]))


def _plain(x):
    return json.loads(json.dumps(x, default=str))


def _by_class(defects: list[dict]) -> dict[str, list]:
    out: dict[str, list] = {}
    for d in _plain(defects):
        out.setdefault(d["defect_class"], []).append(d)
    return out


# --------------------------------------------------------------------------
# gate on one emitted world, frozen and proposed
# --------------------------------------------------------------------------
def gate_world(job: tuple) -> dict:
    seed, classes, profile, mode = job
    from malha.forge.generator import emit
    from malha.oracle.oracle import agreement, recompute
    world = build(seed, classes, mode, profile)
    with tempfile.TemporaryDirectory(prefix="malha-v3design-") as td:
        d = Path(td) / "w"
        emit(world, d, scan_noise="clean")
        ecd = (d / "ecd.txt").read_text()
        efd = (d / "efd_contrib.txt").read_text()
        post = (d / "postings.jsonl").read_text()
        defects = json.loads((d / "defects.json").read_text())
        ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
               for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
    frozen = recompute(ecd, efd, post)
    agg = aggregate_findings(ecd)
    g0 = agreement(defects, frozen, efd, post, ocr, lexical_profile=profile)
    g1 = agreement(defects, frozen + agg, efd, post, ocr, lexical_profile=profile)
    chart = ecd_view(ecd)["chart"]
    j100 = []
    for dft in defects:
        if dft["defect_class"] != J100_CLASS:
            continue
        cod = dft["params"]["cod_agl"]
        hits = [f for f in frozen + agg
                if f.get("defect_class") == J100_CLASS and f.get("key") == cod]
        j100.append({"cod_agl": cod, "account_kind": chart.get(cod, {}).get("ind_cta"),
                     "vl_doc": dft["params"]["vl_doc"],
                     "rules_citing_the_row": sorted(f["rule_id"] for f in hits),
                     "aggregate_gap_equals_vl_doc": (
                         None if not any(f["rule_id"] == RULE_AGG for f in hits) else
                         all(D(f["gap"]) == D(dft["params"]["vl_doc"])
                             for f in hits if f["rule_id"] == RULE_AGG))})
    broken = {r["cod_agl"] for r in j100}
    j100_findings = [f for f in frozen + agg if f.get("defect_class") == J100_CLASS]
    return {
        "seed": seed, "defect_classes": [x["defect_class"] for x in defects],
        "total": g0["total"],
        "frozen_found": g0["found"],
        "frozen_missed": [p["defect_class"] for p in g0["per_defect"] if not p["found"]],
        "proposed_found": g1["found"],
        "proposed_missed": [p["defect_class"] for p in g1["per_defect"] if not p["found"]],
        "j100_defects": j100,
        "j100_findings_not_on_an_injected_row": sorted(
            f"{f['rule_id']}:{f['key']}" for f in j100_findings if f["key"] not in broken),
        "n_j100_findings": len(j100_findings),
        "unread_j100_rows": j100_coverage(ecd)["unread"],
    }


def _pool_summary(rows: list[dict]) -> dict:
    j = [(r["seed"], x) for r in rows for x in r["j100_defects"]]
    return {
        "n_worlds": len(rows),
        "defects_total": sum(r["total"] for r in rows),
        "frozen_oracle": {"defects_found": sum(r["frozen_found"] for r in rows),
                          "failing_seeds": [r["seed"] for r in rows if r["frozen_missed"]],
                          "missed": {str(r["seed"]): r["frozen_missed"]
                                     for r in rows if r["frozen_missed"]}},
        "proposed_oracle": {"defects_found": sum(r["proposed_found"] for r in rows),
                            "failing_seeds": [r["seed"] for r in rows if r["proposed_missed"]],
                            "missed": {str(r["seed"]): r["proposed_missed"]
                                       for r in rows if r["proposed_missed"]}},
        "j100_defects": len(j),
        "j100_defects_on_synthetic_rows": [
            {"seed": s, "cod_agl": x["cod_agl"], "vl_doc": x["vl_doc"],
             "aggregate_gap_equals_vl_doc": x["aggregate_gap_equals_vl_doc"]}
            for s, x in j if x["account_kind"] == "S"],
        "j100_defects_cited_by_exactly_one_rule": sum(
            1 for _s, x in j if len(x["rules_citing_the_row"]) == 1),
        "j100_findings_in_pool": sum(r["n_j100_findings"] for r in rows),
        "j100_findings_not_on_an_injected_row": sum(
            len(r["j100_findings_not_on_an_injected_row"]) for r in rows),
        "worlds_with_unread_j100_rows": [r["seed"] for r in rows if r["unread_j100_rows"]],
    }


def _map(fn, jobs: list, workers: int) -> list:
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            return list(ex.map(fn, jobs, chunksize=1))
    return [fn(j) for j in jobs]


def _design_rows(name: str) -> list[dict]:
    return json.loads(DESIGN_FILES[name].read_text())["worlds"]


def _committed_clean_gate(name: str) -> dict:
    g = json.loads(COMMITTED_GATES[name].read_text())["clean"]
    return {str(w["seed"]): [w["total"], w["found"], sorted(w["missed"])] for w in g["worlds"]}


def gates(workers: int) -> dict:
    pools = {
        "legacy_seeds_501_530_gen22_class_draw": [
            (s, None, "overt", "frozen") for s in LEGACY_SEEDS],
        "confirmatory_601_660": [
            (r["seed"], r["defect_classes"], r["lexical_profile"], "frozen")
            for r in _design_rows("confirmatory_601_660")],
        "subtle_701_730": [
            (r["seed"], r["defect_classes"], r["lexical_profile"], "frozen")
            for r in _design_rows("subtle_701_730")],
        "design_8001_8060_frozen_streams_class_draw": [
            (s, None, "overt", "frozen") for s in DESIGN_SEEDS],
        "design_8001_8060_per_class_streams_class_draw": [
            (s, None, "overt", "per_class") for s in DESIGN_SEEDS],
    }
    out = {}
    for name, jobs in pools.items():
        rows = _map(gate_world, jobs, workers)
        summ = _pool_summary(rows)
        if name in COMMITTED_GATES:
            mine = {str(r["seed"]): [r["total"], r["frozen_found"], sorted(r["frozen_missed"])]
                    for r in rows}
            summ["frozen_gate_equals_committed_clean_gate_per_world"] = (
                mine == _committed_clean_gate(name))
        if name.startswith("legacy"):
            summ["focus_seed"] = next(r for r in rows if r["seed"] == FOCUS_SEED)
        out[name] = summ
        print(f"gate {name}: frozen {summ['frozen_oracle']['defects_found']}"
              f"/{summ['defects_total']} proposed "
              f"{summ['proposed_oracle']['defects_found']}/{summ['defects_total']}",
              file=sys.stderr)
    return out


# --------------------------------------------------------------------------
# book-only measurements of the invariant
# --------------------------------------------------------------------------
class PickIndex:
    """Stands in for the injection stream of `_post_j100_break` so that every
    candidate row can be broken in turn by the frozen injector."""

    def __init__(self, i: int):
        self.i = i
        self.n = None

    def choice(self, seq):
        self.n = len(seq)
        return seq[self.i]


def forced_rows_one(seed: int) -> dict:
    """Break each non-zero J100 row of one defect-free world, one at a time."""
    from malha.forge import defects as fx
    from malha.oracle.oracle import recompute
    base = build(seed, [])
    n = sum(1 for r in base["j100"] if D(str(r["vl"])) != 0)
    rows = []
    for i in range(n):
        w = copy.deepcopy(base)
        d = fx._post_j100_break(w, PickIndex(i))
        w["defects"] = [d]
        ecd, efd, post = book_texts(w)
        cod = d["params"]["cod_agl"]
        frozen = [f for f in recompute(ecd, efd, post) if f.get("defect_class") == J100_CLASS]
        agg = aggregate_findings(ecd)
        rows.append({"cod_agl": cod, "kind": ecd_view(ecd)["chart"][cod]["ind_cta"],
                     "noop": D(d["params"]["vl_doc"]) == 0,
                     "frozen_cites_row": any(f["key"] == cod for f in frozen),
                     "proposed_cites_row": any(f["key"] == cod for f in frozen + agg),
                     "findings": len(frozen) + len(agg),
                     "gap_ok": all(D(f["gap"]) == D(d["params"]["vl_doc"]) for f in agg)})
    return {"seed": seed, "rows": rows}


def forced_rows(workers: int) -> dict:
    per = _map(forced_rows_one, DESIGN_SEEDS, workers)
    rows = [r for p in per for r in p["rows"]]
    real = [r for r in rows if not r["noop"]]

    def cell(kind: str) -> dict:
        rs = [r for r in real if r["kind"] == kind]
        return {"breaks": len(rs),
                "cited_by_frozen_oracle": sum(r["frozen_cites_row"] for r in rs),
                "cited_by_proposed_oracle": sum(r["proposed_cites_row"] for r in rs),
                "with_exactly_one_j100_finding": sum(r["findings"] == 1 for r in rs)}
    return {
        "seeds": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]], "n_worlds": len(per),
        "candidate_rows_broken": len(rows),
        "candidate_rows_per_world": sorted({len(p["rows"]) for p in per}),
        "breaks_that_change_nothing": sum(r["noop"] for r in rows),
        "analytic_rows": cell("A"), "synthetic_rows": cell("S"),
        "share_of_candidate_rows_that_are_synthetic": [
            sum(r["kind"] == "S" for r in rows), len(rows)],
        "aggregate_gap_equals_injected_amount_on_every_aggregate_finding":
            all(r["gap_ok"] for r in real),
    }


def silent_one(job: tuple) -> dict:
    seed, classes = job
    from malha.oracle.oracle import recompute
    w = build(seed, classes)
    ecd, efd, post = book_texts(w)
    return {"seed": seed, "classes": classes,
            "aggregate_findings": len(aggregate_findings(ecd)),
            "frozen_findings": len([f for f in recompute(ecd, efd, post)
                                    if f["layer"] in ("L1", "L2", "L3")]),
            "unread": j100_coverage(ecd)["unread"], "coverage": j100_coverage(ecd)}


def silence(workers: int) -> dict:
    """The proposed invariant must say nothing where no J100 row was broken:
    defect-free worlds, and every other class injected alone."""
    from malha.forge import defects as fx
    clean = _map(silent_one, [(s, []) for s in DESIGN_SEEDS], workers)
    others = [c for c, v in fx.REGISTRY.items() if v["implemented"] and c != J100_CLASS]
    alone = _map(silent_one, [(s, [c]) for c in others for s in ALONE_SEEDS], workers)
    cov = clean[0]["coverage"]
    return {
        "defect_free_worlds": {
            "n_worlds": len(clean),
            "aggregate_findings": sum(r["aggregate_findings"] for r in clean),
            "frozen_l1_l2_l3_findings": sum(r["frozen_findings"] for r in clean),
            "worlds_with_unread_j100_rows": sum(bool(r["unread"]) for r in clean),
            "j100_rows_read": {k: sorted({r["coverage"][k] for r in clean})
                               for k in cov if k != "unread"}},
        "each_other_class_alone": {
            "classes": len(others), "seeds": [ALONE_SEEDS[0], ALONE_SEEDS[-1]],
            "n_worlds": len(alone),
            "aggregate_findings_by_class": {
                c: sum(r["aggregate_findings"] for r in alone if r["classes"] == [c])
                for c in others},
            "aggregate_findings": sum(r["aggregate_findings"] for r in alone)},
    }


def contra_account() -> dict:
    """A legitimate world the 2.2 economy never produces: one balanced December
    depreciation entry (Dr 4.02.05, Cr 1.02.02). `ledger.j100_rows` adds the
    nature-signed balances of the accounts below an aggregate, so a contra
    account is added where it should be subtracted."""
    from malha.forge.company import chart_of_accounts
    from malha.forge.generator import rederive
    from malha.oracle.oracle import recompute
    seed = DESIGN_SEEDS[0]
    w = build(seed, [])
    year = w["periodo"]["dt_fin"].year
    vl = D("1000.00")
    num = f"{max(int(lc['num_lcto']) for lc in w['lctos']) + 1:06d}"
    w["lctos"].append({
        "num_lcto": num, "dt_lcto": w["periodo"]["dt_fin"], "ind_lcto": "N",
        "doc_id": None, "vl_lcto": vl,
        "lines": [{"cod_cta": "4.02.05", "dc": "D", "vl": vl, "cod_part": "",
                   "num_arq": "", "hist": "Depreciação do exercício"},
                  {"cod_cta": "1.02.02", "dc": "C", "vl": vl, "cod_part": "",
                   "num_arq": "", "hist": "Depreciação do exercício"}]})
    rederive(w, chart_of_accounts(), year, 12)
    ecd, efd, post = book_texts(w)
    view = ecd_view(ecd)
    agg = aggregate_findings(ecd)
    return {
        "seed": seed, "entry": {"debit": "4.02.05", "credit": "1.02.02", "vl": str(vl)},
        "frozen_l1_l2_l3_findings": len([f for f in recompute(ecd, efd, post)
                                         if f["layer"] in ("L1", "L2", "L3")]),
        "i155_december_closing_1_02_02_debit_positive": str(view["dec_close"].get("1.02.02")),
        "j100_rows": {r["cod_agl"]: str(r["signed"]) for r in view["j100"]
                      if r["cod_agl"] in ("1", "1.02", "1.02.02")},
        "aggregate_findings": [{"key": f["key"], "gap": f["gap"]} for f in agg],
    }


# --------------------------------------------------------------------------
# stream measurements (no world is emitted)
# --------------------------------------------------------------------------
def streams_one(seed: int) -> dict:
    """One seed. The class list is the one the frozen generator draws, passed
    explicitly in both modes so both inject the same classes. (With an explicit
    list the shared stream is not advanced by the class draw, so these
    shared-stream worlds are not the `defect_classes=None` worlds of the legacy
    runner; the focus-seed block below uses those.)"""
    base_frozen = build(seed, None, "frozen")
    classes = [d["defect_class"] for d in base_frozen["defects"]]
    mirror = build(seed, None, "shared_mirror")
    out = {"seed": seed, "classes": classes,
           "mirror_equals_frozen": (_plain(mirror["defects"]) == _plain(base_frozen["defects"])
                                    and book_texts(mirror) == book_texts(base_frozen)),
           "per_class_deterministic": (
               book_texts(build(seed, None, "per_class"))
               == book_texts(build(seed, None, "per_class")))}
    for mode in ("frozen", "per_class"):
        base = _by_class(build(seed, classes, mode)["defects"])
        cells = {"trailing": [0, 0], "leading": [0, 0], "removal": [0, 0]}
        for where in ("trailing", "leading"):
            for cls in classes:
                got = _by_class(build(seed, classes, mode, edit=(cls, where))["defects"])
                for other in base:
                    if other != cls:
                        cells[where][0] += got[other] != base[other]
                        cells[where][1] += 1
        if len(classes) > 1:
            for cls in classes:
                kept = [c for c in classes if c != cls]
                got = _by_class(build(seed, kept, mode)["defects"])
                for other in kept:
                    cells["removal"][0] += got[other] != base[other]
                    cells["removal"][1] += 1
        out[mode] = cells
    return out


def streams(workers: int) -> dict:
    seeds = LEGACY_SEEDS + DESIGN_SEEDS
    per = _map(streams_one, seeds, workers)

    def tot(mode: str, key: str) -> dict:
        moved = sum(p[mode][key][0] for p in per)
        n = sum(p[mode][key][1] for p in per)
        return {"other_class_defects_compared": n, "moved": moved}

    focus = next(p for p in per if p["seed"] == FOCUS_SEED)
    fclasses = focus["classes"]

    def j100_row(mode: str, edit=None) -> str | None:
        # shared stream: the world of D069, classes drawn from the stream
        ds = _by_class(build(FOCUS_SEED, None if mode == "frozen" else fclasses, mode,
                             edit=edit)["defects"])
        return ds[J100_CLASS][0]["params"]["cod_agl"] if J100_CLASS in ds else None

    edit = ("scan_cutoff_delivery", "leading")
    return {
        "scheme": {"injector_stream": "random.Random(f'{seed}:inject:{class}:{occurrence}')",
                   "class_draw_stream": "random.Random(f'{seed}:inject:classes')",
                   "frozen_scheme": "one random.Random(seed ^ 0xDEFE) for the class "
                                    "draw and every injector"},
        "seeds": {"legacy": [LEGACY_SEEDS[0], LEGACY_SEEDS[-1]],
                  "design": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]], "n": len(seeds)},
        "worlds_with_two_or_more_classes": sum(len(p["classes"]) > 1 for p in per),
        "orchestrator_fed_the_shared_stream_equals_frozen_inject": {
            "seeds": len(per), "equal": sum(p["mirror_equals_frozen"] for p in per)},
        "per_class_same_seed_same_books": {
            "seeds": len(per), "equal": sum(p["per_class_deterministic"] for p in per)},
        "one_injector_takes_one_more_draw_after_its_work": {
            "shared_stream": tot("frozen", "trailing"),
            "per_class_streams": tot("per_class", "trailing")},
        "one_injector_takes_one_more_draw_before_its_work": {
            "shared_stream": tot("frozen", "leading"),
            "per_class_streams": tot("per_class", "leading")},
        "one_class_removed_from_the_list": {
            "shared_stream": tot("frozen", "removal"),
            "per_class_streams": tot("per_class", "removal")},
        "focus_seed_521": {
            "classes": fclasses,
            "edit": {"class": edit[0], "where": edit[1]},
            "shared_stream": {"j100_row": j100_row("frozen"),
                              "j100_row_after_edit": j100_row("frozen", edit)},
            "per_class_streams": {"j100_row": j100_row("per_class"),
                                  "j100_row_after_edit": j100_row("per_class", edit)},
        },
    }


# --------------------------------------------------------------------------
def build_artifact(workers: int) -> dict:
    from malha.forge import GEN_VERSION
    return {
        "what": "Design measurements for two proposed gen 3.0 changes (aggregate-row "
                "oracle invariant, per-injector RNG streams). Post hoc, outside src/. "
                "No registered result; worlds built with per-class streams belong to "
                "no existing generator.",
        "inputs": {
            "gen_version": GEN_VERSION,
            "frozen_sources_sha256": {
                p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                for p in FROZEN_SOURCES},
            "design_files_sha256": {
                k: hashlib.sha256(p.read_bytes()).hexdigest()
                for k, p in DESIGN_FILES.items()},
            "scan_noise": "clean",
            "design_seed_range_spent": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]],
        },
        "aggregate_invariant": {
            "rule_id": RULE_AGG, "maps_to_class": J100_CLASS,
            "gates": gates(workers),
            "every_candidate_row_broken_in_turn": forced_rows(workers),
            "silence": silence(workers),
            "contra_account_counterfactual": contra_account(),
        },
        "per_class_streams": streams(workers),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    text = json.dumps(build_artifact(a.workers), indent=1, sort_keys=True) + "\n"
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"DRIFT: {OUT.relative_to(ROOT)} is not what this script writes now")
            return 1
        print(f"ok: {OUT.relative_to(ROOT)} reproduces")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
