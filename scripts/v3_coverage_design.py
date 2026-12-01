"""Gen 3.0 design, second part (docs/DECISIONS.md D088), written OUTSIDE `src/`.

D084 found one place where the frozen oracle reads fewer rows than an injector
can break (aggregate J100 rows) and proposed that a later registration state
"every target an injector may pick is read by a named rule" for every class.
It named three things without prototyping them. This module prototypes them:

  1. a TARGET-COVERAGE SWEEP for every implemented defect class. The frozen
     injector is run alone on a scratch world with its first target draw
     forced to each candidate in turn (or, for an injector that draws no
     target, with several streams), and the frozen gate is asked whether it
     recovers the defect. Also recorded: runs where the injection changed no
     byte the gate reads, runs the injector refused, and findings the frozen
     engine attributes to a class that was not injected.
  2. a PROPOSED `ledger.j100_rows` whose aggregates add debit-positive
     balances, so a contra account subtracts (D084's first limit), with the
     check that no 2.2 world's books change and that the D084 contra-account
     counterfactual goes silent.
  3. a PROPOSED no-op guard for the J100 break: the candidate list excludes
     rows whose value the 0.91 scaling would not move.

Nothing here is the oracle or the generator. `src/malha/` is imported, never
edited; module attributes swapped in memory are restored (test-enforced). No
pool world, episode row or registered result is produced or changed.

  uv run python scripts/v3_coverage_design.py build [--workers 4]
  uv run python scripts/v3_coverage_design.py build --check

See docs/V3_COVERAGE_DESIGN.md.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import importlib.util
import json
import random
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "v3_design" / "coverage_sweep.json"

_spec = importlib.util.spec_from_file_location(
    "v3_seed521_design", ROOT / "scripts" / "v3_seed521_design.py")
base = sys.modules.get("v3_seed521_design")
if base is None:
    base = importlib.util.module_from_spec(_spec)
    sys.modules["v3_seed521_design"] = base
    _spec.loader.exec_module(base)

D = Decimal
J100_CLASS = base.J100_CLASS
# The scratch range D084 already spent. Nothing new is spent here.
DESIGN_SEEDS = base.DESIGN_SEEDS
BOOK_SEEDS = DESIGN_SEEDS[:6]       # sweep, classes the gate reads from the books
SCAN_SEEDS = DESIGN_SEEDS[:3]       # sweep, classes the gate reads from the scan text
BOOK_CAP = 12                       # forced targets per (class, world), evenly spaced
SCAN_CAP = 4
REPLICAS = 4                        # streams per world for an injector with no target draw
LEDGER_POOLS = {"legacy_501_530": list(range(501, 531)),
                "confirmatory_601_660": list(range(601, 661)),
                "subtle_701_730": list(range(701, 731)),
                "design_8001_8060": DESIGN_SEEDS}
FROZEN_SOURCES = base.FROZEN_SOURCES + ["src/malha/engine/layout.py",
                                        "src/malha/engine/malha.py"]


# --------------------------------------------------------------------------
# 1. target-coverage sweep
# --------------------------------------------------------------------------
class ForcedFirst(random.Random):
    """A stream whose FIRST draw, if it is `choice` or `shuffle`, is forced to
    candidate `index` (shuffle: the real shuffle, then that element moved to
    the front). Every later draw is the stream's own. `index=None` forces
    nothing. `first`/`n` record what the first draw was and over how many."""

    def __init__(self, key: str, index: int | None):
        super().__init__(key)
        self.index, self.first, self.n = index, None, None

    def choice(self, seq):
        if self.first is None:
            self.first, self.n = "choice", len(seq)
            if self.index is not None:
                return seq[self.index % len(seq)]
        return super().choice(seq)

    def shuffle(self, x):
        if self.first is None:
            self.first, self.n = "shuffle", len(x)
            super().shuffle(x)
            if self.index is not None and x:
                x.insert(0, x.pop(self.index % len(x)))
            return
        super().shuffle(x)

    def getrandbits(self, k):
        if self.first is None:
            self.first = "other"
        return super().getrandbits(k)

    def random(self):
        if self.first is None:
            self.first = "other"
        return super().random()


@contextlib.contextmanager
def injected_with(rng: random.Random):
    """Within the block `forge.generator.build_world` hands `rng` to every
    injector, through D084's orchestrator (the frozen `inject` with the stream
    a parameter). Restored on exit."""
    import malha.forge.generator as gen
    real = gen.inject

    def patched(world, classes, _shared, rederive_fn=None):
        return base.inject_streams(world, classes, lambda *_: rng, rng, rederive_fn)

    gen.inject = patched
    try:
        yield
    finally:
        gen.inject = real


def _gate_inputs(world: dict, scan: bool) -> tuple[str, str, str, dict]:
    """What the gate reads. Book classes: the three book files as `emit`
    writes them. Scan classes: the world is emitted `clean` and the perfect
    OCR text read back, as the committed gates do."""
    if not scan:
        return (*base.book_texts(world), {})
    from malha.forge.generator import emit
    with tempfile.TemporaryDirectory(prefix="malha-v3cov-") as td:
        d = Path(td) / "w"
        emit(world, d, scan_noise="clean")
        ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
               for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
        return ((d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text(),
                (d / "postings.jsonl").read_text(), ocr)


def run_forced(seed: int, cls: str, index: int | None, replica: int,
               clean_inputs: tuple | None, scan: bool) -> tuple[dict, ForcedFirst]:
    from malha.forge.generator import build_world
    from malha.oracle.oracle import agreement, recompute
    rng = ForcedFirst(f"{seed}:coverage:{cls}:{replica}", index)
    row: dict = {"seed": seed, "index": index, "replica": replica}
    try:
        with injected_with(rng):
            world = build_world(seed, defect_classes=[cls])
    except (ValueError, IndexError) as e:  # the injector (or the scan-inventory guard) refused
        row["refused"] = type(e).__name__
        return row, rng
    defects = base._plain(world["defects"])
    ecd, efd, post, ocr = _gate_inputs(world, scan)
    frozen = recompute(ecd, efd, post)
    agg = base.aggregate_findings(ecd)
    g0 = agreement(defects, frozen, efd, post, ocr)
    g1 = agreement(defects, frozen + agg, efd, post, ocr)
    engine = [f for f in frozen if f["layer"] in ("L1", "L2", "L3")]
    row.update({
        "anchors": defects[0].get("anchors", []),
        "params": {k: v for k, v in sorted(defects[0].get("params", {}).items())
                   if isinstance(v, (str, int)) and len(str(v)) <= 40},
        "frozen_found": g0["found"] == g0["total"] == 1,
        "proposed_found": g1["found"] == g1["total"] == 1,
        "changed_nothing_the_gate_reads": (ecd, efd, post, ocr) == clean_inputs,
        "other_class_findings": sorted({f["defect_class"] for f in engine
                                        if f.get("defect_class") not in (None, cls)}),
        "unmapped_engine_findings": sum(f.get("defect_class") is None for f in engine),
        "own_class_engine_findings": sum(f.get("defect_class") == cls for f in engine),
    })
    return row, rng


def sweep_one(job: tuple) -> dict:
    seed, cls, scan = job
    from malha.forge.generator import build_world
    clean = _gate_inputs(build_world(seed, defect_classes=[]), scan)
    first, rng = run_forced(seed, cls, 0, 0, clean, scan)
    cap = SCAN_CAP if scan else BOOK_CAP
    rows = [first]
    if rng.first in ("choice", "shuffle") and rng.n:
        n = rng.n
        idx = list(range(n)) if n <= cap else sorted({(k * n) // cap for k in range(cap)})
        rows += [run_forced(seed, cls, i, 0, clean, scan)[0] for i in idx if i != 0]
    else:
        n = None
        rows[0]["index"] = None
        rows += [run_forced(seed, cls, None, r, clean, scan)[0] for r in range(1, REPLICAS)]
    return {"seed": seed, "class": cls, "first_draw": rng.first, "candidates": n,
            "rows": rows}


def _class_summary(cls: str, per: list[dict]) -> dict:
    rows = [r for p in per for r in p["rows"]]
    done = [r for r in rows if "refused" not in r]
    real = [r for r in done if not r["changed_nothing_the_gate_reads"]]
    missed = [r for r in real if not r["frozen_found"]]
    other: dict[str, int] = {}
    for r in done:
        for c in r["other_class_findings"]:
            other[c] = other.get(c, 0) + 1
    refused: dict[str, int] = {}
    for r in rows:
        if "refused" in r:
            refused[r["refused"]] = refused.get(r["refused"], 0) + 1
    return {
        "worlds": len(per),
        "first_draw": sorted({str(p["first_draw"]) for p in per}),
        "candidates_per_world": ([min(c), max(c)] if (c := [p["candidates"] for p in per
                                                           if p["candidates"]]) else None),
        "runs": len(rows),
        "refused_by_injector": refused,
        "distinct_defects_by_anchor_and_params": len({json.dumps([r["seed"], r["anchors"], r["params"]], sort_keys=True)
                                 for r in done}),
        "changed_nothing_the_gate_reads": len(done) - len(real),
        "injections_that_changed_something": len(real),
        "recovered_by_frozen_gate": sum(r["frozen_found"] for r in real),
        "recovered_by_frozen_plus_inv_j100_agg": sum(r["proposed_found"] for r in real),
        "missed_by_frozen_gate": len(missed),
        "missed_examples": [{"seed": r["seed"], "index": r["index"], "anchors": r["anchors"],
                             "params": r["params"]} for r in missed[:8]],
        "runs_where_engine_cites_a_class_not_injected": sum(
            bool(r["other_class_findings"]) for r in done),
        "classes_cited_without_being_injected": dict(sorted(other.items())),
        "runs_with_unmapped_engine_findings": sum(
            r["unmapped_engine_findings"] > 0 for r in done),
        "runs_with_no_engine_finding_of_the_injected_class": sum(
            r["own_class_engine_findings"] == 0 for r in real),
    }


def sweep(workers: int) -> dict:
    from malha.forge import defects as fx
    from malha.oracle import oracle
    classes = [c for c, v in fx.REGISTRY.items() if v["implemented"]]
    jobs = [(s, c, c in fx.SCAN_CLASSES) for c in classes
            for s in (SCAN_SEEDS if c in fx.SCAN_CLASSES else BOOK_SEEDS)]
    per = base._map(sweep_one, jobs, workers)
    by = {c: _class_summary(c, [p for p in per if p["class"] == c]) for c in classes}
    return {
        "method": {
            "forced_draw": "first choice()/shuffle() of the injector's stream",
            "book_seeds": [BOOK_SEEDS[0], BOOK_SEEDS[-1]], "scan_seeds": [SCAN_SEEDS[0], SCAN_SEEDS[-1]],
            "forced_targets_cap_per_world": {"book": BOOK_CAP, "scan": SCAN_CAP},
            "streams_per_world_when_no_target_draw": REPLICAS,
            "profile": "overt", "scan_noise": "clean",
            "gate": "oracle.agreement over oracle.recompute, as the committed gates",
            "gate_path_by_class": {
                c: ("oracle_check_scan" if c in oracle.SCAN_SUBSTANTIVE else
                    "oracle_check" if c in oracle.SUBSTANTIVE else "engine finding on an anchor")
                for c in classes},
        },
        "by_class": by,
        "classes": len(classes),
        "runs": sum(v["runs"] for v in by.values()),
        "classes_with_a_target_the_frozen_gate_misses": sorted(
            c for c, v in by.items() if v["missed_by_frozen_gate"]),
        "classes_still_missed_with_inv_j100_agg": sorted(
            c for c, v in by.items()
            if v["recovered_by_frozen_plus_inv_j100_agg"] < v["injections_that_changed_something"]),
        "classes_with_an_injection_that_changed_nothing": sorted(
            c for c, v in by.items() if v["changed_nothing_the_gate_reads"]),
        "classes_whose_injector_refused_a_target": sorted(
            c for c, v in by.items() if v["refused_by_injector"]),
        "classes_whose_injection_makes_the_engine_cite_another_class": sorted(
            c for c, v in by.items() if v["runs_where_engine_cites_a_class_not_injected"]),
    }


# --------------------------------------------------------------------------
# 2. proposed ledger aggregates (debit-positive roll-up)
# --------------------------------------------------------------------------
def j100_rows_debit_positive(accounts: list, closing: dict) -> list[dict]:
    """PROPOSED `forge.ledger.j100_rows`. Analytic rows as frozen. An
    aggregate adds the DEBIT-POSITIVE balances of the analytic accounts below
    it and states the sum in its own nature, so an account whose nature is
    opposite to its aggregate's subtracts. Frozen: the nature-signed balances
    are added as they are."""
    def dp(a, v):
        return v if a.ind_dc_default == "D" else -v

    def flip(dc):
        return "C" if dc == "D" else "D"

    rows = []
    for a in accounts:
        if a.cod_nat not in ("01", "02", "03"):
            continue
        if a.ind_cta == "A":
            vl = closing.get(a.cod_cta, D(0))
        else:
            leaves = [x for x in accounts
                      if x.ind_cta == "A" and x.cod_cta.startswith(a.cod_cta + ".")]
            vl = dp(a, sum((dp(x, closing.get(x.cod_cta, D(0))) for x in leaves), D(0)))
        rows.append({"cod_agl": a.cod_cta, "nivel": a.nivel,
                     "ind_grp": "A" if a.cod_nat == "01" else "D", "descr": a.cta,
                     "vl": abs(vl),
                     "ind_dc": a.ind_dc_default if vl >= 0 else flip(a.ind_dc_default)})
    return rows


@contextlib.contextmanager
def ledger_mode(mode: str):
    from malha.forge import ledger
    if mode == "frozen":
        yield
        return
    real = ledger.j100_rows
    ledger.j100_rows = j100_rows_debit_positive
    try:
        yield
    finally:
        ledger.j100_rows = real


def ledger_identity_one(job: tuple) -> dict:
    name, seed, classes, profile = job
    from malha.forge.generator import build_world
    a = build_world(seed, defect_classes=classes, lexical_profile=profile)
    with ledger_mode("proposed"):
        b = build_world(seed, defect_classes=classes, lexical_profile=profile)
    return {"pool": name, "seed": seed,
            "same_books": base.book_texts(a) == base.book_texts(b),
            "same_defects": base._plain(a["defects"]) == base._plain(b["defects"])}


def contra_world(mode: str) -> dict:
    """D084's counterfactual (one December depreciation entry, Dr 4.02.05,
    Cr 1.02.02) with the ledger in `mode`."""
    from malha.forge.company import chart_of_accounts
    from malha.forge.generator import rederive
    from malha.oracle.oracle import recompute
    seed = DESIGN_SEEDS[0]
    vl = D("1000.00")
    with ledger_mode(mode):
        w = base.build(seed, [])
        num = f"{max(int(lc['num_lcto']) for lc in w['lctos']) + 1:06d}"
        w["lctos"].append({
            "num_lcto": num, "dt_lcto": w["periodo"]["dt_fin"], "ind_lcto": "N",
            "doc_id": None, "vl_lcto": vl,
            "lines": [{"cod_cta": "4.02.05", "dc": "D", "vl": vl, "cod_part": "",
                       "num_arq": "", "hist": "Depreciação do exercício"},
                      {"cod_cta": "1.02.02", "dc": "C", "vl": vl, "cod_part": "",
                       "num_arq": "", "hist": "Depreciação do exercício"}]})
        rederive(w, chart_of_accounts(), w["periodo"]["dt_fin"].year, 12)
    ecd, efd, post = base.book_texts(w)
    view = base.ecd_view(ecd)
    return {
        "frozen_engine_l1_l2_l3_findings": len([f for f in recompute(ecd, efd, post)
                                                if f["layer"] in ("L1", "L2", "L3")]),
        "inv_j100_agg_findings": [{"key": f["key"], "gap": f["gap"]}
                                  for f in base.aggregate_findings(ecd)],
        "j100_rows_debit_positive": {r["cod_agl"]: str(r["signed"]) for r in view["j100"]
                                     if r["cod_agl"] in ("1", "1.02", "1.02.02")},
    }


def ledger(workers: int) -> dict:
    jobs = [(name, s, [], "subtle" if name.startswith("subtle") else "overt")
            for name, seeds in LEDGER_POOLS.items() for s in seeds]
    jobs += [("design_8001_8060_class_draw", s, None, "overt") for s in DESIGN_SEEDS]
    per = base._map(ledger_identity_one, jobs, workers)
    pools = {}
    for name in dict.fromkeys(j[0] for j in jobs):
        rs = [r for r in per if r["pool"] == name]
        pools[name] = {"n_worlds": len(rs),
                       "worlds_whose_books_differ": sorted(
                           r["seed"] for r in rs if not r["same_books"]),
                       "worlds_whose_defects_differ": sorted(
                           r["seed"] for r in rs if not r["same_defects"])}
    return {
        "proposal": "aggregate = sum of debit-positive balances below it, stated in its own nature",
        "books_under_proposed_ledger_vs_frozen": pools,
        "no_world_changes": all(not p["worlds_whose_books_differ"]
                                and not p["worlds_whose_defects_differ"]
                                for p in pools.values()),
        "contra_account_counterfactual": {
            "seed": DESIGN_SEEDS[0],
            "entry": {"debit": "4.02.05", "credit": "1.02.02", "vl": "1000.00"},
            "frozen_ledger": contra_world("frozen"),
            "proposed_ledger": contra_world("proposed")},
    }


# --------------------------------------------------------------------------
# 3. proposed no-op guard for the J100 break
# --------------------------------------------------------------------------
def _moves(row: dict) -> bool:
    old = D(str(row["vl"]))
    return (old * D("0.91")).quantize(D("0.01")) != old


class GuardedChoice(random.Random):
    """PROPOSED guard, expressed on the stream so the frozen injector runs
    unchanged: the candidate list handed to `choice` is first reduced to the
    rows the break would move. With no such row excluded, the draw is the
    frozen draw."""

    def choice(self, seq):
        return super().choice([r for r in seq if _moves(r)])


class _Pick:
    def __init__(self, i: int, guard: bool):
        self.i, self.guard, self.n = i, guard, None

    def choice(self, seq):
        seq = [r for r in seq if _moves(r)] if self.guard else list(seq)
        self.n = len(seq)
        return seq[self.i] if self.i < len(seq) else None


def noop_one(seed: int) -> dict:
    from malha.forge import defects as fx
    w0 = base.build(seed, [])
    cands = [r for r in w0["j100"] if D(str(r["vl"])) != 0]
    stuck = [r["cod_agl"] for r in cands if not _moves(r)]
    noops = 0
    for i in range(len(cands) - len(stuck)):
        w = copy.deepcopy(w0)
        d = fx._post_j100_break(w, _Pick(i, guard=True))
        noops += D(d["params"]["vl_doc"]) == 0
    key = f"{seed}:inject:{J100_CLASS}:0"
    a = fx._post_j100_break(copy.deepcopy(w0), random.Random(key))
    b = fx._post_j100_break(copy.deepcopy(w0), GuardedChoice(key))
    return {"seed": seed, "candidates": len(cands), "stuck": stuck,
            "guarded_noops": noops, "same_pick": a == b,
            "frozen_pick_is_noop": D(a["params"]["vl_doc"]) == 0,
            "guarded_pick_is_noop": D(b["params"]["vl_doc"]) == 0}


def noop_guard(workers: int) -> dict:
    per = base._map(noop_one, DESIGN_SEEDS, workers)
    with_stuck = [p for p in per if p["stuck"]]
    without = [p for p in per if not p["stuck"]]
    return {
        "seeds": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]], "n_worlds": len(per),
        "candidate_rows": sum(p["candidates"] for p in per),
        "candidate_rows_the_break_would_not_move": sum(len(p["stuck"]) for p in per),
        "worlds_with_such_a_row": len(with_stuck),
        "codes_of_such_rows": sorted({c for p in per for c in p["stuck"]}),
        "guarded_every_candidate_broken_in_turn": {
            "breaks": sum(p["candidates"] - len(p["stuck"]) for p in per),
            "breaks_that_change_nothing": sum(p["guarded_noops"] for p in per)},
        "same_stream_same_pick": {
            "worlds_without_such_a_row": [sum(p["same_pick"] for p in without), len(without)],
            "worlds_with_such_a_row": [sum(p["same_pick"] for p in with_stuck), len(with_stuck)]},
        "picks_that_change_nothing": {
            "frozen_candidate_list": sum(p["frozen_pick_is_noop"] for p in per),
            "guarded_candidate_list": sum(p["guarded_pick_is_noop"] for p in per)},
    }


# --------------------------------------------------------------------------
def build_artifact(workers: int) -> dict:
    from malha.forge import GEN_VERSION
    return {
        "_schema": "malha-v3-coverage-design/1",
        "_note": "Design measurements, post hoc (D088). Nothing under src/ is edited; no "
                 "pool world, episode row or registered result is produced or changed. "
                 "The sweep samples targets (cap per world) on scratch seeds; a class "
                 "with no miss here is not thereby proved to have none.",
        "inputs": {
            "gen_version_of_frozen_src": GEN_VERSION,
            "frozen_sources_sha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                                      for p in FROZEN_SOURCES},
            "d084_prototype_sha256": hashlib.sha256(
                (ROOT / "scripts" / "v3_seed521_design.py").read_bytes()).hexdigest(),
            "scratch_seed_range_already_spent_by_d084": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]],
            "new_seeds_spent": [],
        },
        "target_coverage_sweep": sweep(workers),
        "ledger_debit_positive_aggregates": ledger(workers),
        "j100_noop_guard": noop_guard(workers),
    }


def _dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=4)
    b.add_argument("--check", action="store_true")
    b.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    text = _dump(build_artifact(a.workers))
    if a.check:
        if not a.out.exists() or a.out.read_text() != text:
            print(f"DRIFT: {a.out} is not what this script writes now", file=sys.stderr)
            return 1
        print(f"ok: {a.out} rebuilt identically")
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(text)
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
