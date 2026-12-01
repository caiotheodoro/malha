"""Seed-521 overlay x521.1: the D084/D094 gen 3.0 design as ONE executable,
EXPLORATORY generation path, written OUTSIDE `src/` (docs/DECISIONS.md D099).

Nothing here is the oracle or the generator. `src/malha/` is frozen at
GEN_VERSION 2.2; it is imported, never edited. D084 and D094 prototyped four
changes one at a time and measured each. This module composes them, adds the
two things those entries named without prototyping (`j150_rows`, a J150
check), and puts the oracle gate where D084 §6 says a later registration must
have it: at generation, per world, before anything else can read the world.

  switch                  what it replaces, in memory, inside `overlay()`
  ----------------------  ---------------------------------------------------
  per_class_streams       `forge.generator.inject` -> D084's orchestrator with
                          Random(f"{seed}:inject:classes") for the class draw
                          and Random(f"{seed}:inject:{class}:{k}") per injector
  ledger_debit_positive   `forge.ledger.j100_rows` / `j150_rows` -> aggregates
                          add debit-positive balances (D094; J150 is new here)
  j100_noop_guard         `POST_INJECTORS["j100_vs_i155_break"]` draws among
                          the rows the 0.91 scaling would move (D094)
  agg_rule                not a swap: `recompute()` below returns the frozen
                          findings plus `INV-J100-AGG` (D084) and
                          `INV-J150-I355` (new here, mapped to no class)

A world written by `generate()` carries `gen_version` = GEN_LABEL, which is
not a generator version and names no registered pool. No committed pool
world, episode row or registered result is produced or changed by it.

Status: exploratory, post hoc, not adopted. See docs/V3X_SEED521_OVERLAY.md.
"""
from __future__ import annotations

import contextlib
import importlib.util
import json
import shutil
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


d084 = _load("v3_seed521_design")     # INV-J100-AGG, the stream orchestrator
d094 = _load("v3_coverage_design")    # debit-positive j100_rows, `_moves`

D = Decimal
OVERLAY_ID = "x521.1"
SWITCHES = ("agg_rule", "per_class_streams", "ledger_debit_positive", "j100_noop_guard")
ALL = frozenset(SWITCHES)
NONE: frozenset = frozenset()
J100_CLASS = d084.J100_CLASS
RULE_AGG = d084.RULE_AGG
RULE_J150 = "INV-J150-I355"


def gen_label() -> str:
    """What `world.json` says instead of a generator version."""
    from malha.forge import GEN_VERSION
    return f"{GEN_VERSION}+{OVERLAY_ID}"


class CoverageError(RuntimeError):
    """The defect-free world of a seed is not one the overlay oracle reads in
    full, or not one it is silent on. Raised before the defective world is
    built."""


class GateFailure(RuntimeError):
    """An injected defect was not recovered. The world directory is removed."""

    def __init__(self, receipt: dict):
        super().__init__(f"seed {receipt['seed']}: missed {receipt['missed']}")
        self.receipt = receipt


# --------------------------------------------------------------------------
# ledger: debit-positive aggregates
# --------------------------------------------------------------------------
def j150_rows_debit_positive(accounts: list, closing: dict) -> list[dict]:
    """PROPOSED `forge.ledger.j150_rows`. A row adds the debit-positive
    balances of the analytic accounts at or below it and states the sum in its
    own nature; the flag flips when the sum is against that nature. Frozen:
    nature-signed balances are added as they are, so the row over revenue and
    cost accounts is their sum, and the flag never flips."""
    def dp(a, v):
        return v if a.ind_dc_default == "D" else -v

    rows = []
    for a in accounts:
        if a.cod_nat != "04":
            continue
        if a.ind_cta == "A":
            vl = closing.get(a.cod_cta, D(0))
        else:
            leaves = [x for x in accounts
                      if x.ind_cta == "A" and x.cod_cta.startswith(a.cod_cta + ".")]
            vl = dp(a, sum((dp(x, closing.get(x.cod_cta, D(0))) for x in leaves), D(0)))
        credit = (a.ind_dc_default == "C") == (vl >= 0)
        rows.append({"cod_agl": a.cod_cta, "nivel": a.nivel, "descr": a.cta,
                     "vl": abs(vl), "ind_vl": "R" if credit else "D"})
    return rows


# --------------------------------------------------------------------------
# oracle: frozen findings + the two overlay rules (ecd.txt only)
# --------------------------------------------------------------------------
def j150_findings(ecd_text: str) -> list[dict]:
    """`INV-J150-I355`. Every J150 row equals the debit-positive roll-up of
    the I355 balances of the analytic accounts at or below its account. No
    injector targets J150; the finding maps to no defect class. It is the
    generator's own check, and it is what makes every J150 row a row some rule
    reads."""
    from malha.records import parse_file
    recs = parse_file(ecd_text)
    chart = d084.ecd_view(ecd_text)["chart"]
    i355: dict[str, Decimal] = {}
    for r in recs:
        if r.reg == "I355" and len(r.fields) > 3:
            v = d084._dec(r.fields[2])
            i355[r.fields[0]] = v if r.fields[3] == "D" else -v
    out = []
    for r in recs:
        if r.reg != "J150" or len(r.fields) < 5:
            continue
        cod = r.fields[0]
        kind = chart.get(cod, {}).get("ind_cta")
        if kind is None:
            continue                       # counted by `coverage`, not here
        v = d084._dec(r.fields[3])
        signed = v if r.fields[4] == "D" else -v
        below = [cod] if kind == "A" else d084.analytic_below(chart, cod)
        rollup = sum((i355.get(a, D(0)) for a in below), D(0))
        if rollup != signed:
            out.append({"rule_id": RULE_J150, "file": "ecd.txt", "line": r.line,
                        "record": "J150", "key": cod,
                        "detail": f"J150 {cod}={signed} vs I355 roll-up {rollup}",
                        "gap": str(abs(rollup - signed)),
                        "layer": "L2-overlay", "defect_class": None})
    return out


def recompute(ecd: str, efd: str, postings: str, xml_texts: dict | None = None,
              switches=ALL) -> list[dict]:
    """The overlay oracle's findings. With `agg_rule` off this is the frozen
    `oracle.recompute`."""
    from malha.oracle.oracle import recompute as frozen
    out = frozen(ecd, efd, postings, xml_texts)
    if "agg_rule" in switches:
        out = out + d084.aggregate_findings(ecd) + j150_findings(ecd)
    return out


def coverage(ecd_text: str) -> dict:
    """Which J100/J150 rows a named rule reads. `unread` must be empty."""
    from malha.records import parse_file
    chart = d084.ecd_view(ecd_text)["chart"]
    j100 = d084.j100_coverage(ecd_text)
    j150 = [r.fields[0] for r in parse_file(ecd_text) if r.reg == "J150"]
    return {"j100_rows": j100["rows"],
            "j100_read_by_INV-J100-I155": j100["read_by_frozen_leaf_invariant"],
            "j100_read_by_INV-J100-AGG": j100["read_by_proposed_aggregate_invariant"],
            "j150_rows": len(j150),
            "j150_read_by_INV-J150-I355": sum(c in chart for c in j150),
            "unread": sorted(j100["unread"]) + sorted(c for c in j150 if c not in chart)}


# --------------------------------------------------------------------------
# the overlay context
# --------------------------------------------------------------------------
def _guarded_j100_break(real):
    def injector(world, rng):
        class Among:
            @staticmethod
            def choice(seq):
                rows = [r for r in seq if d094._moves(r)]
                if not rows:
                    raise ValueError("j100_vs_i155_break: no row the break would move")
                return rng.choice(rows)
        return real(world, Among())
    return injector


@contextlib.contextmanager
def overlay(switches=ALL):
    """Within the block the frozen generator builds overlay worlds. Module
    attributes are swapped in memory and restored on exit (test-enforced); no
    file under src/ changes."""
    unknown = set(switches) - ALL
    if unknown:
        raise ValueError(f"unknown overlay switch: {sorted(unknown)}")
    import malha.forge.defects as fx
    import malha.forge.generator as gen
    from malha.forge import ledger
    saved = (gen.inject, ledger.j100_rows, ledger.j150_rows, fx.POST_INJECTORS[J100_CLASS])
    try:
        if "per_class_streams" in switches:
            def inject(world, classes, _shared, rederive_fn=None):
                seed = world["seed"]
                return d084.inject_streams(
                    world, classes, lambda c, k: d084.class_stream(seed, c, k),
                    d084.class_draw_stream(seed), rederive_fn)
            gen.inject = inject
        if "ledger_debit_positive" in switches:
            ledger.j100_rows = d094.j100_rows_debit_positive
            ledger.j150_rows = j150_rows_debit_positive
        if "j100_noop_guard" in switches:
            fx.POST_INJECTORS[J100_CLASS] = _guarded_j100_break(saved[3])
        yield
    finally:
        gen.inject, ledger.j100_rows, ledger.j150_rows = saved[:3]
        fx.POST_INJECTORS[J100_CLASS] = saved[3]


def build(seed: int, classes: list[str] | None = None, profile: str = "overt",
          switches=ALL, edit: tuple[str, str] | None = None) -> dict:
    """One overlay world, in memory. `edit` is D084's counterfactual: one
    injector takes one more draw before (`leading`) or after (`trailing`)."""
    from malha.forge.generator import build_world
    with overlay(switches), d084.extra_draw(*(edit or (None, ""))):
        w = build_world(seed, defect_classes=classes, lexical_profile=profile)
    if switches:
        w["gen_version"] = gen_label()
    return w


# --------------------------------------------------------------------------
# generation with the gate inside it
# --------------------------------------------------------------------------
def precheck(seed: int, profile: str = "overt", switches=ALL) -> dict:
    """Before any defect: every J100/J150 row of the seed's defect-free world
    is read by a named rule, and the overlay oracle says nothing about it."""
    base = build(seed, [], profile, switches)
    ecd, efd, post = d084.book_texts(base)
    cov = coverage(ecd)
    noise = [f for f in recompute(ecd, efd, post, switches=switches)
             if f["layer"] in ("L1", "L2", "L3", "L2-proposed", "L2-overlay")]
    out = {"coverage": cov, "findings_on_defect_free_world":
           sorted(f"{f['rule_id']}:{f.get('key', '')}" for f in noise)}
    if cov["unread"] or noise:
        raise CoverageError(f"seed {seed}: {json.dumps(out, sort_keys=True)}")
    return out


def gate_dir(world_dir: Path, profile: str, switches=ALL) -> dict:
    """The committed gates' reading of one emitted world (book files and the
    perfect OCR text), under the overlay oracle."""
    from malha.oracle.oracle import agreement
    d = Path(world_dir)
    ecd, efd = (d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text()
    post = (d / "postings.jsonl").read_text()
    defects = json.loads((d / "defects.json").read_text())
    ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
           for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
    findings = recompute(ecd, efd, post, switches=switches)
    g = agreement(defects, findings, efd, post, ocr, lexical_profile=profile)
    j100 = [f for f in findings if f.get("defect_class") == J100_CLASS]
    broken = {x["params"]["cod_agl"] for x in defects if x["defect_class"] == J100_CLASS}
    return {"total": g["total"], "found": g["found"],
            "missed": [p["defect_class"] for p in g["per_defect"] if not p["found"]],
            "defect_classes": [x["defect_class"] for x in defects],
            "j100_rows_broken": sorted(broken),
            "j100_findings": sorted(f"{f['rule_id']}:{f['key']}" for f in j100),
            "j100_findings_not_on_an_injected_row": sorted(
                f"{f['rule_id']}:{f['key']}" for f in j100 if f["key"] not in broken),
            "j150_findings": sorted(f["key"] for f in findings if f["rule_id"] == RULE_J150),
            "noop_j100_breaks": sum(1 for x in defects if x["defect_class"] == J100_CLASS
                                    and D(x["params"]["vl_doc"]) == 0)}


def generate(seed: int, out_dir: Path, classes: list[str] | None = None,
             profile: str = "overt", scan_noise: str = "clean", switches=ALL) -> dict:
    """Precheck, build, emit, gate. Returns the receipt. On a coverage or gate
    failure nothing is left at `out_dir` and the exception carries the reason:
    a failing world stops the caller before any arm could see it."""
    from malha.forge.generator import emit, world_hash
    out_dir = Path(out_dir)
    pre = precheck(seed, profile, switches)
    world = build(seed, classes, profile, switches)
    tmp = out_dir.with_name(out_dir.name + ".ungated")
    shutil.rmtree(tmp, ignore_errors=True)
    emit(world, tmp, scan_noise=scan_noise)
    receipt = {"seed": seed, "lexical_profile": profile, "scan_noise": scan_noise,
               "gen_version": world["gen_version"], "overlay": OVERLAY_ID,
               "switches": sorted(switches), "precheck": pre,
               **gate_dir(tmp, profile, switches)}
    if receipt["found"] != receipt["total"]:
        shutil.rmtree(tmp)
        raise GateFailure(receipt)
    receipt["world_hash"] = world_hash(tmp)
    shutil.rmtree(out_dir, ignore_errors=True)
    tmp.rename(out_dir)
    return receipt


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["generate"])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--profile", default="overt")
    ap.add_argument("--scan-noise", default="clean")
    ap.add_argument("--classes", default=None,
                    help="comma-separated; omitted = the overlay's class draw")
    a = ap.parse_args(argv)
    classes = None if a.classes is None else [c for c in a.classes.split(",") if c]
    try:
        r = generate(a.seed, a.out, classes, a.profile, a.scan_noise)
    except (CoverageError, GateFailure) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    print(json.dumps(r, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
