"""Seed 521: candidate root-cause corrections, one cause at a time, each built
in memory OUTSIDE `src/` and measured for what it would move (post hoc,
exploratory; the lane `seed521-rootcause-remediation-prototype`).

D069 gives two causes: (1) one shared injection stream, one draw longer in
gen 2.2, so the J100 break of seed 521 lands on another row; (2) that row is
an aggregate and the frozen `INV-J100-I155` reads analytic rows only. D084 to
D174 composed ONE draft that changes both, the ledger and a J150 rule at once
(`migration/gen3_draft/`), and D110/D122 measured that draft. What nobody
measured is each cause's correction ALONE: which of them recovers seed 521,
which worlds each one changes, and which committed rows each one would move.

  candidate                           what is swapped, in memory, and restored
  K0_frozen                           nothing: the reproduction
  C1a_agg_rule_in_the_oracle_only     `INV-J100-AGG` (D084) added to the gate's
                                      findings; the engine the arms read is frozen
  C1b_agg_rule_in_the_engine          the same rule inside `engine.invariants.run`
  C2_injector_analytic_rows_only      the J100 injector draws among analytic rows
  C3_cutoff_pick_on_a_side_stream     gen 2.2's extra draw of the cutoff injector
                                      answered from its own stream (D069's check)
  C4_per_class_streams                D084's streams, frozen oracle
  C5_per_class_streams_and_agg_rule   D084's two proposals, nothing else
  C6_relocate_break_transform         a transform of the built world: a break on
                                      an aggregate is undone and put on the first
                                      analytic row below it; no generator change

Nothing here is adopted, no world of a pool is written, no committed row is
rescored and `src/` is imported, never edited. The verdict rule is in
`results/v3x_seed521/remediation/PROTOCOL.json`, committed before the build.

  uv run python scripts/v3x_seed521_remediation.py protocol
  uv run python scripts/v3x_seed521_remediation.py build [--workers 2] [--check]
  uv run python scripts/v3x_seed521_remediation.py check     # read-only, seconds
  uv run python scripts/v3x_seed521_remediation.py world --seed 521 [--candidate ...]

See docs/V3X_SEED521_REMEDIATION.md (generated).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import random
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v3_seed521_design as d084

OUT_DIR = ROOT / "results" / "v3x_seed521" / "remediation"
PROTOCOL = OUT_DIR / "PROTOCOL.json"
REPORT = OUT_DIR / "REPORT.json"
NOTE = ROOT / "docs" / "V3X_SEED521_REMEDIATION.md"
SCHEMA = "malha-seed521-remediation-1"
LANE = "seed521-rootcause-remediation-prototype"

D = Decimal
J100 = d084.J100_CLASS
RULE_AGG = d084.RULE_AGG
CUTOFF = "scan_cutoff_delivery"
FOCUS = 521
IN_TURN_SEEDS = [521, 635, 647]

GENERATORS = ["G0_frozen", "G1_injector_analytic_rows_only",
              "G2_cutoff_pick_on_a_side_stream", "G3_per_class_streams",
              "G4_relocate_break_transform"]
# candidate -> (generator, where the aggregate rule lives)
CANDIDATES = {
    "K0_frozen": ("G0_frozen", "nowhere"),
    "C1a_agg_rule_in_the_oracle_only": ("G0_frozen", "oracle"),
    "C1b_agg_rule_in_the_engine": ("G0_frozen", "engine"),
    "C2_injector_analytic_rows_only": ("G1_injector_analytic_rows_only", "nowhere"),
    "C3_cutoff_pick_on_a_side_stream": ("G2_cutoff_pick_on_a_side_stream", "nowhere"),
    "C4_per_class_streams": ("G3_per_class_streams", "nowhere"),
    "C5_per_class_streams_and_agg_rule": ("G3_per_class_streams", "engine"),
    "C6_relocate_break_transform": ("G4_relocate_break_transform", "nowhere"),
}
CAUSE = {
    "K0_frozen": "none",
    "C1a_agg_rule_in_the_oracle_only": "second (the row is not read), at the gate",
    "C1b_agg_rule_in_the_engine": "second (the row is not read), in the engine",
    "C2_injector_analytic_rows_only": "second (the row is not read), at the injector",
    "C3_cutoff_pick_on_a_side_stream": "first (the stream is one draw longer), undone",
    "C4_per_class_streams": "first (one shared stream), replaced",
    "C5_per_class_streams_and_agg_rule": "both",
    "C6_relocate_break_transform": "second, on the built world instead of the generator",
}
ENGINE_ARMS = ["malha_rules", "malha_rules_book4", "ocr_rules", "ocr_rules_book4"]
ENGINE_BLIND = {"file_as_is", "flag_everything", "stratified_random"}
# pool name -> (design file or None for the class draw, label of its committed rows)
POOLS = {
    "seeds_501_530_gen22_class_draw": (None, None),
    "confirmatory_601_660": ("results/v22/design/confirmatory_601_660.json", "v22"),
    "subtle_701_730": ("results/v22/design/subtle_701_730.json", "v22_subtle"),
    "overlay_control_801_860": ("results/v3_overlay/design_801_860.json", "v3ov_control"),
}
REGISTERED = ["confirmatory_601_660", "subtle_701_730"]
ANCHOR_ROWS = "results/v22/episodes_v22.jsonl"
HASHED = ["scripts/v3x_seed521_remediation.py", "scripts/v3_seed521_design.py",
          "results/v22/design/confirmatory_601_660.json",
          "results/v22/design/subtle_701_730.json",
          "results/v3_overlay/design_801_860.json", ANCHOR_ROWS,
          "results/repro/legacy_v2_seed521_diagnosis.json",
          "results/v3_design/seed521_design.json",
          "results/v3x_seed521/ADOPTION_POSTANCHOR.json",
          "src/malha/forge/defects.py", "src/malha/forge/generator.py",
          "src/malha/forge/ledger.py", "src/malha/engine/invariants.py",
          "src/malha/oracle/oracle.py", "src/malha/env/env.py",
          "src/malha/eval/arms.py", "src/malha/eval/scorer.py", "src/malha/eval/loss.py"]

RETRO = {
    "H1_seed_521_passes_the_gate": "the gen 2.2 class-draw world of seed 521 built under "
                                   "the candidate has every injected defect recovered",
    "H2_registered_gates_at_100": "every world of both registered designs (601-660, "
                                  "701-730) built under the candidate passes the gate",
    "H3_no_registered_world_changes": "books (ecd, efd, postings) and defect list of every "
                                      "world of both registered designs are byte-equal to "
                                      "the frozen generator's",
    "H4_no_committed_row_moves": "no committed row is on a world the candidate changes, and "
                                 "no engine-reading arm has another tp, fp, fn or loss on a "
                                 "clean world of the pools built here",
    "H5_not_a_gate_amended_after_the_failure": "NOT MEASURED, a prior decision: D056 "
                                               "rejected re-gating a pool with an oracle "
                                               "amended after its failure was seen, and D110 "
                                               "returns reject for retroactive use. False for "
                                               "every candidate that changes what the gate "
                                               "reads or what it is run on, which is all of "
                                               "them but K0",
}
PROSP = {
    "P1_seed_521_passes_the_gate": RETRO["H1_seed_521_passes_the_gate"],
    "P2_every_pool_built_here_at_100": "every world of the four pools built under the "
                                       "candidate passes the gate",
    "P3_no_finding_on_a_row_nobody_broke": "the J100 rules in force under the candidate cite "
                                           "no row outside the injected ones, in any world",
    "P4_the_class_of_failure_is_removed": "for seeds 521, 635 and 647, every row the "
                                          "candidate's J100 injector can reach, broken in "
                                          "turn, is recovered by the candidate's gate. A "
                                          "candidate that only moves this seed's break "
                                          "fails here",
}


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _h(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _plain(x):
    return json.loads(json.dumps(x, default=str, sort_keys=True))


# --------------------------------------------------------------------------
# the candidates: swaps of frozen module attributes, restored on exit
# --------------------------------------------------------------------------
class _Rng:
    """Hands every call to `rng` except `choice`, which `choose` answers."""

    def __init__(self, rng, choose):
        self._rng, self.choice = rng, choose

    def __getattr__(self, name):
        return getattr(self._rng, name)


def _kinds(world: dict) -> dict[str, str]:
    return {a["cod_cta"]: a["ind_cta"] for a in world["coa"]}


def _analytic_only(real):
    def injector(world, rng):
        kinds = _kinds(world)

        def choose(rows):
            rows = [r for r in rows if kinds.get(r["cod_agl"]) == "A"]
            if not rows:
                raise ValueError("j100_vs_i155_break: no analytic row to break")
            return rng.choice(rows)
        return real(world, _Rng(rng, choose))
    return injector


def _forced_row(real, cod: str):
    def injector(world, rng):
        return real(world, _Rng(rng, lambda rows: next(r for r in rows
                                                       if r["cod_agl"] == cod)))
    return injector


def _side_pick(real):
    def injector(world, rng):
        side = random.Random(f"{world['seed']}:inject:{CUTOFF}:pick")
        return real(world, _Rng(rng, side.choice))
    return injector


def relocate(world: dict) -> list[dict]:
    """C6. A J100 break on an aggregate row is undone and put, by the frozen
    injector's own arithmetic, on the first analytic row below it that the
    scaling moves. No draw. Returns what it did; the world is edited in place."""
    kinds, rows, done = _kinds(world), {r["cod_agl"]: r for r in world["j100"]}, []
    for df in world["defects"]:
        if df["defect_class"] != J100 or kinds.get(df["params"]["cod_agl"]) != "S":
            continue
        cod = df["params"]["cod_agl"]
        below = [r for c, r in rows.items() if c.startswith(cod + ".")
                 and kinds.get(c) == "A" and D(str(r["vl"])) != 0
                 and (D(str(r["vl"])) * D("0.91")).quantize(D("0.01")) != D(str(r["vl"]))]
        if not below:
            done.append({"from": cod, "to": None})
            continue
        rows[cod]["vl"] = D(str(rows[cod]["vl"])) + D(df["params"]["vl_doc"])
        leaf = below[0]
        old = D(str(leaf["vl"]))
        leaf["vl"] = (old * D("0.91")).quantize(D("0.01"))
        df["anchors"] = [{"file": "ecd.txt", "record": "J100", "key": leaf["cod_agl"]}]
        df["params"] = {"cod_agl": leaf["cod_agl"], "vl_doc": str(abs(old - leaf["vl"]))}
        done.append({"from": cod, "to": leaf["cod_agl"]})
    return done


@contextlib.contextmanager
def generator(name: str, force_row: str | None = None):
    import malha.forge.defects as fx
    saved = (fx.POST_INJECTORS[J100], fx.INJECTORS[CUTOFF])
    try:
        if name == "G1_injector_analytic_rows_only":
            fx.POST_INJECTORS[J100] = _analytic_only(saved[0])
        if name == "G2_cutoff_pick_on_a_side_stream":
            fx.INJECTORS[CUTOFF] = _side_pick(saved[1])
        if force_row is not None:
            fx.POST_INJECTORS[J100] = _forced_row(saved[0], force_row)
        with d084.stream_mode("per_class" if name == "G3_per_class_streams" else "frozen"):
            yield
    finally:
        fx.POST_INJECTORS[J100], fx.INJECTORS[CUTOFF] = saved


def build(seed: int, classes: list[str] | None, profile: str, gen: str,
          force_row: str | None = None) -> dict:
    from malha.forge.generator import build_world
    with generator(gen, force_row):
        world = build_world(seed, defect_classes=classes, lexical_profile=profile)
    if gen == "G4_relocate_break_transform":
        world["_relocated"] = relocate(world)
    return world


def _engine_shape(f: dict) -> dict:
    return {k: f[k] for k in ("rule_id", "file", "line", "record", "key", "detail")}


@contextlib.contextmanager
def agg_in_engine():
    """C1b: the engine every arm and every pre-pass reads gains the rule."""
    import malha.engine.invariants as inv
    import malha.oracle.oracle as orc
    real = inv.run
    inv.run = lambda ecd: real(ecd) + [_engine_shape(f) for f in d084.aggregate_findings(ecd)]
    orc.FINDING_TO_CLASS[RULE_AGG] = J100
    try:
        yield
    finally:
        inv.run = real
        del orc.FINDING_TO_CLASS[RULE_AGG]


# --------------------------------------------------------------------------
# one world under every generator
# --------------------------------------------------------------------------
def _gate(defects, findings, efd, post, ocr, profile) -> list:
    from malha.oracle.oracle import agreement
    g = agreement(defects, findings, efd, post, ocr, lexical_profile=profile)
    return [g["total"], g["found"],
            sorted(p["defect_class"] for p in g["per_defect"] if not p["found"])]


def _read(world: dict, profile: str, arms: bool) -> dict:
    """Emit one world to a scratch directory, gate it both ways, run the
    engine-reading scripted arms under the frozen and the amended engine."""
    from malha.eval.arms import run_arm
    from malha.eval.scorer import score
    from malha.forge.generator import emit
    from malha.oracle.oracle import recompute
    with tempfile.TemporaryDirectory(prefix="malha-seed521-remediation-") as td:
        d = Path(td) / "w"
        emit(world, d, scan_noise="clean")
        man = json.loads((d / "world.json").read_text())
        defects = json.loads((d / "defects.json").read_text())
        ecd, efd = (d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text()
        post = (d / "postings.jsonl").read_text()
        ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
               for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
        frozen, agg = recompute(ecd, efd, post), d084.aggregate_findings(ecd)
        broken = {x["params"]["cod_agl"] for x in defects if x["defect_class"] == J100}
        out = {
            "signature": man["signature"],
            "gate_frozen": _gate(defects, frozen, efd, post, ocr, profile),
            "gate_agg": _gate(defects, frozen + agg, efd, post, ocr, profile),
            "j100_findings_not_on_an_injected_row": {
                "frozen_rule": sorted(f["key"] for f in frozen
                                      if f.get("defect_class") == J100
                                      and f["key"] not in broken),
                "agg_rule": sorted(f["key"] for f in agg if f["key"] not in broken)},
        }
        if arms:
            receita = D(man["truth_fields"]["receita_bruta"])
            out["receita_bruta"] = str(receita)

            def run() -> dict:
                got = {}
                for arm in ENGINE_ARMS:
                    fs = [f.model_dump() for f in run_arm(arm, d).findings]
                    s = score(defects, fs, receita, "neutral")
                    got[arm] = [s["tp"], s["fp"], s["fn"], s["expected_loss_brl"]]
                return got
            out["arms_frozen_engine"] = run()
            with agg_in_engine():
                out["arms_agg_engine"] = run()
    return out


def measure(job: tuple) -> dict:
    pool, seed, classes, profile = job
    row = {"pool": pool, "seed": seed, "generators": {}}
    base = None
    for gen in GENERATORS:
        try:
            world = build(seed, classes, profile, gen)
        except (ValueError, IndexError, StopIteration) as e:   # a refusal is a reading
            row["generators"][gen] = {"refused": f"{type(e).__name__}: {e}"}
            continue
        books = d084.book_texts(world)
        kinds = _kinds(world)
        defects = _plain(world["defects"])
        g = {"books_sha256": _h("\x00".join(books)),
             "defects_sha256": _h(json.dumps(defects, sort_keys=True)),
             "defect_classes": [x["defect_class"] for x in defects],
             "j100": [{"cod_agl": x["params"]["cod_agl"],
                       "kind": kinds.get(x["params"]["cod_agl"]),
                       "vl_doc": x["params"]["vl_doc"]}
                      for x in defects if x["defect_class"] == J100]}
        if gen == "G4_relocate_break_transform":
            g["relocated"] = world["_relocated"]
        if gen == "G0_frozen":
            nz = [r["cod_agl"] for r in world["j100"] if D(str(r["vl"])) != 0]
            g["nonzero_j100_rows"] = len(nz)
            g["nonzero_j100_rows_on_aggregates"] = sum(kinds.get(c) == "S" for c in nz)
            g["chart_sha256"] = _h(json.dumps(sorted(kinds.items())))
            g.update(_read(world, profile, arms=True))
            base = g
            row["defects_frozen"] = defects
        else:
            g["same_as_frozen"] = (g["books_sha256"] == base["books_sha256"]
                                   and g["defects_sha256"] == base["defects_sha256"])
            if g["same_as_frozen"]:
                for k in ("gate_frozen", "gate_agg", "j100_findings_not_on_an_injected_row"):
                    g[k] = base[k]
            else:
                g.update(_read(world, profile, arms=False))
                moved = Counter()
                for a, b in zip(row["defects_frozen"], defects):
                    if a != b:
                        moved[a["defect_class"]] += 1
                g["defects_that_differ_from_frozen_by_class"] = dict(sorted(moved.items()))
        row["generators"][gen] = g
    del row["defects_frozen"]
    return row


def in_turn(seed_job: tuple) -> dict:
    """Every non-zero J100 row of one world broken in turn by the frozen
    injector (books only: the class needs no scan), read by both gates."""
    from malha.oracle.oracle import agreement, recompute
    seed, profile = seed_job
    clean = build(seed, [], profile, "G0_frozen")
    kinds = _kinds(clean)
    rows = []
    for r in clean["j100"]:
        if D(str(r["vl"])) == 0:
            continue
        w = build(seed, [J100], profile, "G0_frozen", force_row=r["cod_agl"])
        ecd, efd, post = d084.book_texts(w)
        fz, ag = recompute(ecd, efd, post), d084.aggregate_findings(ecd)
        defects = _plain(w["defects"])
        rows.append({"cod_agl": r["cod_agl"], "kind": kinds[r["cod_agl"]],
                     "changed_the_row": D(defects[0]["params"]["vl_doc"]) != 0,
                     "frozen_gate": agreement(defects, fz)["found"] == 1,
                     "agg_gate": agreement(defects, fz + ag)["found"] == 1})
    an = [x for x in rows if x["kind"] == "A"]
    return {"seed": seed, "rows": rows,
            "rows_reachable": len(rows),
            "rows_reachable_analytic": len(an),
            "recovered_by_the_frozen_gate": sum(x["frozen_gate"] for x in rows),
            "recovered_by_the_agg_gate": sum(x["agg_gate"] for x in rows),
            "analytic_rows_recovered_by_the_frozen_gate": sum(x["frozen_gate"] for x in an),
            "breaks_that_changed_nothing": sum(not x["changed_the_row"] for x in rows)}


# --------------------------------------------------------------------------
# committed rows
# --------------------------------------------------------------------------
def _arm_family(row: dict) -> str:
    if row.get("arm_kind") == "api" or row.get("model"):
        return "agent"
    return "engine_blind" if row.get("arm") in ENGINE_BLIND else "engine_reading"


def census(kinds: dict[str, str]) -> dict:
    """Every committed .jsonl row under results/ that carries a defect list:
    which have a J100 break, and on which kind of row."""
    files, synth_rows = {}, []
    for path in sorted((ROOT / "results").rglob("*.jsonl")):
        rel = path.relative_to(ROOT).as_posix()
        if "/generated/" in rel:
            continue
        n = j = s = 0
        for i, line in enumerate(path.read_text().splitlines(), 1):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or not isinstance(row.get("defects"), list) \
                    or "seed" not in row:
                continue
            n += 1
            js = [x for x in row["defects"] if isinstance(x, dict)
                  and x.get("defect_class") == J100]
            j += bool(js)
            for x in js:
                cod = x.get("params", {}).get("cod_agl")
                if kinds.get(cod) != "S":
                    continue
                s += 1
                cited = any(f.get("defect_class") == J100 and any(
                    c.get("key") == cod for c in f.get("citations", []))
                    for f in row.get("findings") or [] if isinstance(f, dict))
                synth_rows.append({
                    "file": rel, "line": i, "pool": row.get("pool"), "seed": row["seed"],
                    "arm": row.get("arm"), "noise": row.get("scan_noise", row.get("noise")),
                    "family": _arm_family(row), "cod_agl": cod,
                    "gen_version": row.get("gen_version"),
                    "the_row_cites_the_broken_row": cited})
        if n:
            files[rel] = {"rows_with_a_defect_list": n, "rows_with_a_j100_break": j,
                          "rows_with_a_j100_break_on_an_aggregate": s}
    by = Counter((r["file"], r["family"]) for r in synth_rows)
    return {
        "files_read": len(files), "by_file": {k: v for k, v in files.items()
                                              if v["rows_with_a_j100_break"]},
        "rows_with_a_defect_list": sum(v["rows_with_a_defect_list"] for v in files.values()),
        "rows_with_a_j100_break_on_an_aggregate": len(synth_rows),
        "worlds": sorted({(r["pool"] or "", r["seed"], r["cod_agl"]) for r in synth_rows}),
        "seeds": sorted({r["seed"] for r in synth_rows}),
        "rows_of_seed_521": sum(r["seed"] == FOCUS for r in synth_rows),
        "by_file_and_family": [{"file": f, "family": fam, "rows": n}
                               for (f, fam), n in sorted(by.items())],
        "by_family": dict(sorted(Counter(r["family"] for r in synth_rows).items())),
        "agent_rows_that_cite_the_broken_row": sum(
            r["family"] == "agent" and r["the_row_cites_the_broken_row"] for r in synth_rows),
        "agent_rows": sum(r["family"] == "agent" for r in synth_rows),
        "rows": synth_rows,
    }


def committed_by_pool() -> dict:
    """Rows of the merged registered file, by pool label and seed."""
    out: dict[str, Counter] = {}
    for line in (ROOT / ANCHOR_ROWS).read_text().splitlines():
        r = json.loads(line)
        out.setdefault(r["pool"], Counter())[r["seed"]] += 1
    return out


def anchor(rows: list[dict]) -> dict:
    """Do the frozen worlds built here, read by the frozen engine, give the
    committed clean rows of the engine-reading scripted arms?"""
    committed = {}
    for line in (ROOT / ANCHOR_ROWS).read_text().splitlines():
        r = json.loads(line)
        if r["scan_noise"] == "clean" and r["arm"] in ENGINE_ARMS:
            committed[(r["pool"], r["seed"], r["arm"])] = (
                r["world_signature"], r["tp"], r["fp"], r["fn"], D(r["neutral_loss"]))
    out = {}
    for pool in REGISTERED:
        label, n, ok, bad = POOLS[pool][1], 0, 0, []
        for row in rows:
            if row["pool"] != pool:
                continue
            g = row["generators"]["G0_frozen"]
            for arm, (tp, fp, fn, loss) in g["arms_frozen_engine"].items():
                c = committed.get((label, row["seed"], arm))
                if c is None:
                    continue
                n += 1
                if c == (g["signature"], tp, fp, fn, D(loss)):
                    ok += 1
                else:
                    bad.append([row["seed"], arm])
        out[pool] = {"committed_clean_rows": n, "reproduced": ok, "not_reproduced": bad}
    return out


# --------------------------------------------------------------------------
# the report
# --------------------------------------------------------------------------
def _jobs() -> list[tuple]:
    jobs = []
    for pool, (design, _label) in POOLS.items():
        if design is None:
            jobs += [(pool, s, None, "overt") for s in range(501, 531)]
        else:
            jobs += [(pool, w["seed"], w["defect_classes"], w["lexical_profile"])
                     for w in json.loads((ROOT / design).read_text())["worlds"]]
    return jobs


def _gate_key(where: str) -> str:
    return "gate_frozen" if where == "nowhere" else "gate_agg"


def _candidate(name: str, rows: list[dict], turns: list[dict], by_pool: dict,
               cen: dict) -> dict:
    gen, where = CANDIDATES[name]
    gk = _gate_key(where)
    pools = {}
    for pool in POOLS:
        prs = [r for r in rows if r["pool"] == pool]
        gs = [(r["seed"], r["generators"][gen]) for r in prs]
        built = [(s, g) for s, g in gs if "refused" not in g]
        changed = [s for s, g in built if g.get("same_as_frozen") is False]
        label = POOLS[pool][1]
        arm_moves = []
        if where == "engine" and gen == "G0_frozen":
            arm_moves = [[s, arm] for s, g in built for arm in ENGINE_ARMS
                         if g["arms_frozen_engine"][arm] != g["arms_agg_engine"][arm]]
        extra = sorted({(s, k) for s, g in built for rule, ks in
                        g["j100_findings_not_on_an_injected_row"].items()
                        if rule == "frozen_rule" or where != "nowhere" for k in ks})
        pools[pool] = {
            "worlds": len(gs), "refused": [s for s, g in gs if "refused" in g],
            "defects_total": sum(g[gk][0] for _s, g in built),
            "defects_recovered": sum(g[gk][1] for _s, g in built),
            "failing_seeds": {str(s): g[gk][2] for s, g in built if g[gk][2]},
            "worlds_that_differ_from_frozen": len(changed), "seeds_that_differ": changed,
            "defects_that_differ_by_class": dict(sorted(sum(
                (Counter(g.get("defects_that_differ_from_frozen_by_class", {}))
                 for _s, g in built), Counter()).items())),
            "j100_breaks": sum(len(g["j100"]) for _s, g in built),
            "j100_breaks_on_aggregates": [[s, x["cod_agl"]] for s, g in built
                                          for x in g["j100"] if x["kind"] == "S"],
            "j100_findings_not_on_an_injected_row": [list(x) for x in extra],
            "clean_arm_readings_that_move": arm_moves,
            "committed_rows_on_changed_worlds": (
                sum(by_pool.get(label, {}).get(s, 0) for s in changed) if label else 0),
        }
    focus = next(r for r in rows if r["seed"] == FOCUS)["generators"][gen]
    # P4: what the candidate's injector can reach, against what its gate reads
    reach = "rows_reachable_analytic" if gen == "G1_injector_analytic_rows_only" \
        else "rows_reachable"
    if gen == "G1_injector_analytic_rows_only":
        rec = "analytic_rows_recovered_by_the_frozen_gate"
    else:
        rec = "recovered_by_the_frozen_gate" if where == "nowhere" \
            else "recovered_by_the_agg_gate"
    p4 = {str(t["seed"]): [t[rec], t[reach]] for t in turns}
    # committed rows whose reading would move
    synth = cen["rows"]
    if gen == "G0_frozen" and where == "engine":
        fam = Counter(r["family"] for r in synth if r["family"] != "engine_blind")
        rows_moved = {"engine_reading_scripted_rows": fam.get("engine_reading", 0),
                      "agent_rows_whose_pre_pass_changes": fam.get("agent", 0)}
    else:
        rows_moved = {"engine_reading_scripted_rows": 0, "agent_rows_whose_pre_pass_changes": 0}
    rows_moved["rows_on_worlds_the_candidate_changes"] = sum(
        p["committed_rows_on_changed_worlds"] for p in pools.values())
    rows_moved["total"] = sum(rows_moved.values())
    reg = [pools[p] for p in REGISTERED]
    allp = list(pools.values())
    h = {
        "H1_seed_521_passes_the_gate": "refused" not in focus and not focus[gk][2],
        "H2_registered_gates_at_100": all(
            not p["refused"] and p["defects_recovered"] == p["defects_total"] for p in reg),
        "H3_no_registered_world_changes": all(
            p["worlds_that_differ_from_frozen"] == 0 for p in reg),
        "H4_no_committed_row_moves": rows_moved["total"] == 0 and not any(
            p["clean_arm_readings_that_move"] for p in allp),
        "H5_not_a_gate_amended_after_the_failure": name == "K0_frozen",
    }
    p = {
        "P1_seed_521_passes_the_gate": h["H1_seed_521_passes_the_gate"],
        "P2_every_pool_built_here_at_100": all(
            not q["refused"] and q["defects_recovered"] == q["defects_total"] for q in allp),
        "P3_no_finding_on_a_row_nobody_broke": not any(
            q["j100_findings_not_on_an_injected_row"] for q in allp),
        "P4_the_class_of_failure_is_removed": all(a == b for a, b in p4.values()),
    }
    return {
        "generator": gen, "aggregate_rule": where, "cause_addressed": CAUSE[name],
        "seed_521": {"j100_row": [x["cod_agl"] for x in focus.get("j100", [])],
                     "row_kind": [x["kind"] for x in focus.get("j100", [])],
                     "gate": focus.get(gk), "world_differs_from_frozen":
                         focus.get("same_as_frozen") is False},
        "pools": pools,
        "every_reachable_row_broken_in_turn_recovered_over_reachable": p4,
        "committed_rows_whose_reading_would_move": rows_moved,
        "worlds_changed_in_the_registered_designs": sum(
            q["worlds_that_differ_from_frozen"] for q in reg),
        "retroactive": h, "prospective": p,
        "verdict": decide(h, p),
    }


def decide(h: dict, p: dict) -> dict:
    """The rule of PROTOCOL.json, as code."""
    measured = [k for k in h if k != "H5_not_a_gate_amended_after_the_failure"]
    return {
        "retroactive": "honest_retroactive_fix" if all(h.values())
        else "not_a_retroactive_fix",
        "retroactive_conditions_measured_that_hold": sum(h[k] for k in measured),
        "retroactive_conditions_measured": len(measured),
        "prospective": "candidate_for_a_later_registration" if all(p.values())
        else "not_a_candidate",
    }


def overall(cands: dict) -> dict:
    fixes = sorted(k for k, c in cands.items() if k != "K0_frozen"
                   and c["verdict"]["retroactive"] == "honest_retroactive_fix")
    pros = [k for k, c in cands.items()
            if c["verdict"]["prospective"] == "candidate_for_a_later_registration"]
    order = sorted(pros, key=lambda k: (
        cands[k]["worlds_changed_in_the_registered_designs"],
        cands[k]["committed_rows_whose_reading_would_move"]["total"], k))
    return {
        "honest_retroactive_fixes": fixes,
        "negative_result_stands": not fixes,
        "prospective_candidates_by_blast_radius": order,
        "candidates_that_pass_the_four_measured_retroactive_conditions": sorted(
            k for k, c in cands.items() if k != "K0_frozen"
            and c["verdict"]["retroactive_conditions_measured_that_hold"]
            == c["verdict"]["retroactive_conditions_measured"]),
        "the_frozen_tree_reproduces_the_failure": (
            not cands["K0_frozen"]["retroactive"]["H1_seed_521_passes_the_gate"]),
    }


def protocol_doc() -> dict:
    return {
        "_schema": SCHEMA + "-protocol", "lane": LANE,
        "_note": ("Written and committed before any build over a pool. Post hoc and "
                  "exploratory: the failure, both causes and the composed draft were known "
                  "(D059, D069, D084, D094, D099, D110, D121, D122, D152, D162, D174)."),
        "known_when_written": (
            "D084: the frozen gate plus INV-J100-AGG recovers every injected defect on five "
            "pools, with no J100 finding on a row nobody broke. D110/D122: the composed "
            "draft engine moves every engine-reading clean row of both registered designs "
            "(its J150 rule cites every 2.2 world). D069: with the extra draw answered from "
            "a side stream seed 521 picks the legacy row. Run before this file: seeds 521 "
            "and 635 through the frozen generator, to time the build. Not known: the gate "
            "of any pool under C2, C3, C4 or C6; which worlds each candidate changes; the "
            "arms under the aggregate rule alone; the census of committed rows; the split "
            "between the rule at the gate and the rule in the engine."),
        "candidates": {k: {"generator": g, "aggregate_rule": w, "cause_addressed": CAUSE[k]}
                       for k, (g, w) in CANDIDATES.items()},
        "pools": {k: {"design": v[0] or "class draw, seeds 501-530, overt",
                      "committed_rows_label": v[1]} for k, v in POOLS.items()},
        "pool_notes": (
            "seeds_501_530_gen22_class_draw are worlds of THIS tree (gen 2.2); the committed "
            "legacy_v2 rows were measured on gen 2.0 worlds (D069) and are read by the "
            "census only. Every range built here was already spent (D084, D110)."),
        "retroactive_conditions": RETRO, "prospective_conditions": PROSP,
        "rule": {
            "retroactive": "honest_retroactive_fix if H1..H5 all hold, else "
                           "not_a_retroactive_fix. H5 is a prior decision and is false for "
                           "every candidate but K0, so this verdict was foreseeable; the "
                           "readings that could have gone either way are H1..H4, and the "
                           "report says which candidates pass all four",
            "prospective": "candidate_for_a_later_registration if P1..P4 all hold, else "
                           "not_a_candidate",
            "order": "prospective candidates are listed by worlds changed in the registered "
                     "designs, then by committed rows whose reading would move",
            "overall": "negative_result_stands if no candidate is an honest_retroactive_fix: "
                       "the failing rerun (D059), the diagnosis (D069) and the failing guard "
                       "on 601-660 (D054) stay as committed",
        },
        "not_decided_here": "adoption of anything; D056, D110 and the owner's package (D162, "
                            "D174) are untouched",
        "sha256": {p: _sha(p) for p in HASHED},
    }


def protocol_in_head() -> bool:
    rel = PROTOCOL.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True,
                       check=False)
    return r.returncode == 0 and PROTOCOL.exists() and r.stdout == PROTOCOL.read_bytes()


def build_report(workers: int) -> dict:
    jobs = _jobs()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(measure, jobs, chunksize=4))
    else:
        rows = [measure(j) for j in jobs]
    turns = [in_turn((s, "overt")) for s in IN_TURN_SEEDS]
    charts = {r["generators"]["G0_frozen"]["chart_sha256"] for r in rows}
    kinds = _kinds(build(FOCUS, None, "overt", "G0_frozen"))
    cen = census(kinds)
    by_pool = committed_by_pool()
    v3ov = Counter()
    for path in sorted((ROOT / "results" / "v3_overlay").rglob("*.jsonl")):
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("pool") == "v3ov_control" and "seed" in r:
                v3ov[r["seed"]] += 1
    by_pool["v3ov_control"] = v3ov
    cands = {k: _candidate(k, rows, turns, by_pool, cen) for k in CANDIDATES}
    proto = json.loads(PROTOCOL.read_text())
    g0 = [r["generators"]["G0_frozen"] for r in rows]
    return {
        "_schema": SCHEMA, "lane": LANE,
        "_note": ("Post hoc, exploratory. Every world was built in memory with frozen "
                  "module attributes swapped and restored; clean scans only; neutral loss; "
                  "no agent. Nothing is adopted and no committed row is rescored."),
        "protocol": {"file": PROTOCOL.relative_to(ROOT).as_posix(),
                     "sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
                     "hashed_files_changed_since_the_protocol": sorted(
                         p for p, h in proto["sha256"].items() if _sha(p) != h)},
        "exposure": {
            "chart_is_the_same_in_every_world_built": len(charts) == 1,
            "worlds": len(g0),
            "nonzero_j100_rows": sum(g["nonzero_j100_rows"] for g in g0),
            "nonzero_j100_rows_on_aggregates": sum(
                g["nonzero_j100_rows_on_aggregates"] for g in g0),
            "note": "rows the frozen injector draws among, after the world's own defects; "
                    "the frozen rule reads the analytic ones only",
        },
        "anchor_frozen_worlds_reproduce_the_committed_clean_rows": anchor(rows),
        "every_row_broken_in_turn": turns,
        "committed_rows_census": cen,
        "candidates": cands,
        "overall": overall(cands),
        "not_measured": [
            ("mild_scan and noisy_scan worlds: the counts of committed rows under those "
            "noises are read from the committed rows, the arms were not rerun there"),
            ("any agent: an agent row whose pre-pass would change cannot be re-read "
            "without a new run"),
            "any loss profile but neutral",
            "the legacy gen 2.0 world of seed 521 (D069 rebuilt it from the tags)",
            "the ledger change and the J150 rule of the composed draft (D099, D121)",
            "a suite run with any candidate applied under src/: none was applied",
        ],
    }


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------
def _yn(b: bool) -> str:
    return "yes" if b else "no"


def render(doc: dict) -> str:
    c, o, cen = doc["candidates"], doc["overall"], doc["committed_rows_census"]
    ex = doc["exposure"]
    L = [
        "# Seed 521: candidate corrections, one cause at a time (post hoc, exploratory)",
        "",
        ("Generated by `scripts/v3x_seed521_remediation.py build` from "
        "`results/v3x_seed521/remediation/REPORT.json`; do not edit. The rule is "
        "`results/v3x_seed521/remediation/PROTOCOL.json`, committed before the build. "
        "Nothing under `src/` changed and nothing is adopted. Worlds were built in memory, "
        "clean scans, neutral loss, no agent."),
        "",
        "## 1. Verdict by the rule",
        "",
        f"- honest retroactive fixes: {', '.join(o['honest_retroactive_fixes']) or 'none'}",
        f"- the negative result stands: {_yn(o['negative_result_stands'])}",
        (f"- the frozen tree reproduces the failure: "
        f"{_yn(o['the_frozen_tree_reproduces_the_failure'])}"),
        ("- candidates that pass the four measured retroactive conditions (H5 is a prior "
        "decision, not a measurement): "
        f"{', '.join(o['candidates_that_pass_the_four_measured_retroactive_conditions']) or 'none'}"),
        ("- candidates for a later registration, smallest blast radius first: "
        f"{', '.join(o['prospective_candidates_by_blast_radius']) or 'none'}"),
        "",
        "## 2. The candidates",
        "",
        ("| Candidate | Cause addressed | Seed 521 row | Seed 521 gate | H1 | H2 | H3 | H4 | H5 "
        "| P1 | P2 | P3 | P4 | Retroactive | Prospective |"),
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for k, v in c.items():
        h, p, s = v["retroactive"], v["prospective"], v["seed_521"]
        gate = f"{s['gate'][1]}/{s['gate'][0]}" if s["gate"] else "refused"
        L.append(f"| `{k}` | {v['cause_addressed']} | "
                 f"{', '.join(f'{a} ({b})' for a, b in zip(s['j100_row'], s['row_kind']))} "
                 f"| {gate} | " + " | ".join(_yn(x) for x in h.values()) + " | "
                 + " | ".join(_yn(x) for x in p.values())
                 + f" | {v['verdict']['retroactive']} | {v['verdict']['prospective']} |")
    L += ["", "Conditions:", ""]
    L += [f"- `{k}`: {t}" for k, t in {**RETRO, **PROSP}.items()]
    L += [
        "",
        "## 3. Blast radius",
        "",
        ("| Candidate | Registered worlds changed | Worlds changed, all pools built "
        "| Clean arm readings that move | Committed scripted rows that move "
        "| Committed agent rows whose pre-pass changes | Committed rows on changed worlds |"),
        "|---|---|---|---|---|---|---|",
    ]
    for k, v in c.items():
        m = v["committed_rows_whose_reading_would_move"]
        L.append(
            f"| `{k}` | {v['worlds_changed_in_the_registered_designs']} | "
            f"{sum(p['worlds_that_differ_from_frozen'] for p in v['pools'].values())} | "
            f"{sum(len(p['clean_arm_readings_that_move']) for p in v['pools'].values())} | "
            f"{m['engine_reading_scripted_rows']} | {m['agent_rows_whose_pre_pass_changes']} "
            f"| {m['rows_on_worlds_the_candidate_changes']} |")
    L += [
        "",
        "Committed rows are counted in every `.jsonl` under `results/` that carries a "
        "defect list; shard files repeat rows of the merged files and are counted where "
        "they are (`committed_rows_census.by_file_and_family`). Rows on changed worlds are "
        "rows of `" + ANCHOR_ROWS + "` and of the overlay control shards on the seeds "
        "whose world differs.",
        "",
        "## 4. Gates, pool by pool",
        "",
        ("| Candidate | Pool | Recovered / injected | Failing seeds | Worlds that differ "
        "| J100 breaks on aggregates | Refused |"),
        "|---|---|---|---|---|---|---|",
    ]
    for k, v in c.items():
        for pn, p in v["pools"].items():
            L.append(f"| `{k}` | {pn} | {p['defects_recovered']}/{p['defects_total']} | "
                     f"{', '.join(p['failing_seeds']) or 'none'} | "
                     f"{p['worlds_that_differ_from_frozen']} of {p['worlds']} | "
                     f"{len(p['j100_breaks_on_aggregates'])} of {p['j100_breaks']} | "
                     f"{len(p['refused'])} |")
    L += [
        "",
        "## 5. Why the failure is a class, not a seed",
        "",
        (f"- non-zero J100 rows the frozen injector draws among, over the {ex['worlds']} "
        f"worlds built: {ex['nonzero_j100_rows']}; on aggregate rows, which the frozen rule "
        f"does not read: {ex['nonzero_j100_rows_on_aggregates']}"),
        (f"- the chart is the same in every world built: "
        f"{_yn(ex['chart_is_the_same_in_every_world_built'])}"),
        "",
        ("| Seed | Rows reachable | Analytic | Recovered by the frozen gate "
        "| Recovered with `INV-J100-AGG` | Breaks that changed nothing |"),
        "|---|---|---|---|---|---|",
    ]
    for t in doc["every_row_broken_in_turn"]:
        L.append(f"| {t['seed']} | {t['rows_reachable']} | {t['rows_reachable_analytic']} | "
                 f"{t['recovered_by_the_frozen_gate']} | {t['recovered_by_the_agg_gate']} | "
                 f"{t['breaks_that_changed_nothing']} |")
    L += [
        "",
        "## 6. Committed rows that carry a J100 break on an aggregate",
        "",
        (f"- files read: {cen['files_read']}; rows with a defect list: "
        f"{cen['rows_with_a_defect_list']}; rows with such a break: "
        f"{cen['rows_with_a_j100_break_on_an_aggregate']}"),
        (f"- seeds: {', '.join(str(s) for s in cen['seeds']) or 'none'}; rows of seed 521: "
        f"{cen['rows_of_seed_521']} (the failing world of seed 521 is a rerun, D059; no "
        "committed episode was measured on it)"),
        f"- by family: {json.dumps(cen['by_family'], sort_keys=True)}",
        (f"- agent rows that cite the broken row themselves: "
        f"{cen['agent_rows_that_cite_the_broken_row']} of {cen['agent_rows']}"),
        "",
        "| File | Family | Rows |",
        "|---|---|---|",
    ]
    L += [f"| `{r['file']}` | {r['family']} | {r['rows']} |" for r in cen["by_file_and_family"]]
    L += ["", "## 7. The anchor", "",
          "| Design | Committed clean rows of the engine-reading arms | Reproduced here |",
          "|---|---|---|"]
    for pn, a in doc["anchor_frozen_worlds_reproduce_the_committed_clean_rows"].items():
        L.append(f"| {pn} | {a['committed_clean_rows']} | {a['reproduced']} |")
    L += ["", "## 8. Not measured", ""]
    L += [f"- {x}" for x in doc["not_measured"]]
    L += ["", "Files hashed by the protocol that changed since: "
          + (", ".join(doc["protocol"]["hashed_files_changed_since_the_protocol"]) or "none"),
          ""]
    return "\n".join(L)


def _dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, sort_keys=True, default=str) + "\n"


def check() -> list[str]:
    """Read-only, seconds: the committed files agree with each other, the
    rule gives the stored verdicts, and seed 521 reads as the report says."""
    bad = []
    if not REPORT.exists() or not PROTOCOL.exists():
        return ["report or protocol missing"]
    doc = json.loads(REPORT.read_text())
    if doc["protocol"]["sha256"] != hashlib.sha256(PROTOCOL.read_bytes()).hexdigest():
        bad.append("the report names another protocol file")
    changed = sorted(p for p, h in json.loads(PROTOCOL.read_text())["sha256"].items()
                     if _sha(p) != h)
    if changed != doc["protocol"]["hashed_files_changed_since_the_protocol"]:
        bad.append(f"hashed files changed since the report: {changed}")
    if not NOTE.exists() or NOTE.read_text() != render(doc):
        bad.append("docs/V3X_SEED521_REMEDIATION.md is not the rendering of the report")
    for k, c in doc["candidates"].items():
        if decide(c["retroactive"], c["prospective"]) != c["verdict"]:
            bad.append(f"{k}: the stored verdict is not what the rule returns")
    if overall(doc["candidates"]) != doc["overall"]:
        bad.append("the overall block is not what the rule returns")
    row = measure(("seeds_501_530_gen22_class_draw", FOCUS, None, "overt"))
    for k, (gen, where) in CANDIDATES.items():
        g, s = row["generators"][gen], doc["candidates"][k]["seed_521"]
        if [x["cod_agl"] for x in g.get("j100", [])] != s["j100_row"] \
                or g.get(_gate_key(where)) != s["gate"]:
            bad.append(f"{k}: seed 521 built now does not read as the report says")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("protocol")
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=2)
    b.add_argument("--check", action="store_true")
    sub.add_parser("check")
    w = sub.add_parser("world")
    w.add_argument("--seed", type=int, default=FOCUS)
    a = ap.parse_args(argv)
    if a.cmd == "protocol":
        if REPORT.exists():
            print("refused: a report exists; the protocol is not rewritten after a build",
                  file=sys.stderr)
            return 2
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        PROTOCOL.write_text(_dump(protocol_doc()))
        print(f"wrote {PROTOCOL.relative_to(ROOT)}; commit it before `build`")
        return 0
    if a.cmd == "world":
        row = measure(("one_world_class_draw", a.seed, None, "overt"))
        for k, (gen, where) in CANDIDATES.items():
            g = row["generators"][gen]
            print(k, [(x["cod_agl"], x["kind"]) for x in g.get("j100", [])],
                  g.get(_gate_key(where), g.get("refused")))
        return 0
    if a.cmd == "check":
        bad = check()
        for x in bad:
            print(f"FAIL: {x}", file=sys.stderr)
        if not bad:
            o = json.loads(REPORT.read_text())["overall"]
            print("seed521-remediation-check: ok; negative result stands: "
                  f"{o['negative_result_stands']}; nothing is adopted")
        return 1 if bad else 0
    if not protocol_in_head():
        print("refused: results/v3x_seed521/remediation/PROTOCOL.json must be committed, "
              "unchanged, before a build", file=sys.stderr)
        return 2
    doc = build_report(a.workers)
    text = _dump(doc)
    note = render(json.loads(text))
    if a.check:
        ok = REPORT.exists() and REPORT.read_text() == text \
            and NOTE.exists() and NOTE.read_text() == note
        print("seed521-remediation build --check:", "ok" if ok else "DRIFT")
        return 0 if ok else 1
    REPORT.write_text(text)
    NOTE.write_text(note)
    print(f"wrote {REPORT.relative_to(ROOT)} and {NOTE.relative_to(ROOT)}")
    print(json.dumps(doc["overall"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
