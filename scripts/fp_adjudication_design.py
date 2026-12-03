#!/usr/bin/env python3
"""What the false-positive hand review can and cannot show, and a blind adjudication, before
any person judges.

POST HOC (docs/DECISIONS.md D166). Nobody has judged anything and this script judges nothing.
It adds four things beside the protocol of D116 and the tools of D163, and edits no file of
either:

1. a *design reading* (`POWER_DESIGN.json`): from the committed sample alone, how wide the
   audit's interval is for a share of defensible false positives, how often that interval
   holds the share it is about, how far a share must lie from the point at which a
   registered decision changes for the audit to place it on one side, how much weight the
   second rater's items carry, and how precisely 85 shared items measure agreement. Every
   figure is a property of the sample and of stated scenarios, not of any verdict;
2. an *adjudication sheet*: the open disagreements in an order and with a side assignment
   that are functions of the lock, so the adjudicator is not told which code is whose
   (`adj-issue`), a check that the order and the sides are those functions
   (`adj-audit`), an import of the adjudicator's answers that can be run without writing
   (`adj-apply --dry-run`), and a chain over its files (`adj-seal`, `adj-verify`);
3. a *reading of a rater's return that places nothing* (`import-check`), and what the
   import says of a sheet damaged at the level of bytes;
4. the *owner's next step* (`owner-next`): the stage the review is in, from the files, who
   it waits on and the command, with `OWNER_PACKET.sh`, which runs every offline check.

    uv run python scripts/fp_adjudication_design.py            # write the directory
    uv run python scripts/fp_adjudication_design.py --check    # fail unless it is current
    uv run python scripts/fp_adjudication_design.py verify     # offline, seconds
    uv run python scripts/fp_adjudication_design.py owner-next # exit 0 / 2 / 1

Placeholder codes are a hash of a fixed string and an item id, written in a temporary
directory under ids that start with `dryrun_`. None is kept and no record here holds one.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import io
import itertools
import json
import math
import re
import shutil
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from statistics import NormalDist

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/fp_adjudication_design.py"
SCHEMA = "malha-v22-fp-adjudication-design-1"
DECISION = "D166"
FP = REPO / "results" / "v22" / "fp_audit"
OUT_DIR = "results/v22/fp_audit/adjudication_design"
POWER = f"{OUT_DIR}/POWER_DESIGN.json"
POWER_MD = f"{OUT_DIR}/POWER_DESIGN.md"
RECORD = f"{OUT_DIR}/ADJUDICATION_DRY_RUN.json"
RECORD_MD = f"{OUT_DIR}/ADJUDICATION_DRY_RUN.md"
RUNBOOK = f"{OUT_DIR}/OWNER_RUNBOOK.md"
PACKET_SH = f"{OUT_DIR}/OWNER_PACKET.sh"
README = f"{OUT_DIR}/README.md"
AUDIT_JSON = "results/v22/fp_audit/fp_audit.json"

LABEL = ("DRY RUN placeholder written by scripts/fp_adjudication_design.py; not a verdict, "
         "not a review, no person judged anything")
ADJ_LABEL = ("adjudication trail written by scripts/fp_adjudication_design.py; hashes of "
             "files, no code")
ADJ_SCHEMA = "malha-v22-fp-adjudication-1"
SCOPES = ("across_boundary", "all_unresolved")
SHEET_COLUMNS = ["adj_order", "fp_id", "audit_order", "world_id", "noise", "claimed_class",
                 "citations", "code_x", "notes_x", "code_y", "notes_y",
                 "resolved_verdict", "resolution_notes"]
FILL = ["resolved_verdict", "resolution_notes"]
N_PERM = 2000

# The design reading. Scenarios, not expectations: nobody knows any of these shares.
LEVEL = 0.95
POWER_AT = 0.8
SHARE_GRID = [Decimal(k) / Decimal(20) for k in range(21)]
THRESHOLD_STEP = Decimal("0.025")
KAPPA_PREVALENCE = (0.2, 0.5)
KAPPA_TRUE = (0.4, 0.6, 0.8)
OWN_EXCLUDES = "inherited_prepass"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _dump(o) -> str:
    return json.dumps(o, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str:
    return _sha(p.read_bytes())


def _h(*parts) -> str:
    return _sha("\x1f".join(str(p) for p in parts).encode())


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


# ---------------------------------------------------------------------------
# 1. the design reading: what the committed sample can show, whatever is found
def _hyper(N: int, K: int, n: int) -> list[float]:
    """P(k defensible among the n drawn), k = 0..n, drawing without replacement."""
    tot = math.comb(N, n)
    return [math.comb(K, k) * math.comb(N - K, n - k) / tot for k in range(n + 1)]


def scenario_counts(strata: list[dict], share: Decimal) -> list[int]:
    """The scenario: the same share in every stratum, rounded half up to a whole count."""
    return [min(s["size"], int(share * s["size"] + Decimal("0.5"))) for s in strata]


def interval(strata: list[dict], ks: tuple[int, ...], z: float) -> tuple[float, float, float]:
    """The share and its normal interval from the variance formula of D064
    (`build_v22_fp_audit.estimate`) applied to the indicator `not_false_accusation`."""
    N = sum(s["size"] for s in strata)
    est = var = 0.0
    for s, k in zip(strata, ks, strict=True):
        n = s["sampled"]
        p = k / n
        est += s["size"] * p
        if n > 1:
            var += s["size"] ** 2 * (1 - n / s["size"]) * p * (1 - p) / (n - 1)
    se = math.sqrt(var) / N
    return est / N, est / N - z * se, est / N + z * se


def exact_reading(strata: list[dict], share: Decimal, z: float,
                  bracket: tuple[float, float] | None = None) -> dict:
    """Every sample the design can draw under the scenario, with its probability."""
    Ks = scenario_counts(strata, share)
    N = sum(s["size"] for s in strata)
    truth = sum(Ks) / N
    pm = [_hyper(s["size"], K, s["sampled"]) for s, K in zip(strata, Ks, strict=True)]
    m1 = m2 = cover = width = above = below = degenerate = 0.0
    for ks in itertools.product(*(range(s["sampled"] + 1) for s in strata)):
        pr = math.prod(pm[i][k] for i, k in enumerate(ks))
        if pr == 0.0:
            continue
        e, lo, hi = interval(strata, ks, z)
        m1 += pr * e
        m2 += pr * e * e
        width += pr * (hi - lo)
        cover += pr * (lo - 1e-12 <= truth <= hi + 1e-12)
        degenerate += pr * (hi - lo < 1e-12)
        if bracket:
            above += pr * (lo >= bracket[1] - 1e-12)
            below += pr * (hi <= bracket[0] + 1e-12)
    out = {"scenario_share": float(share), "share_in_the_scenario": _r(truth),
           "sd_of_the_estimate": _r(math.sqrt(max(0.0, m2 - m1 * m1))),
           "bias_of_the_estimate": _r(m1 - truth, 6),
           "mean_half_width": _r(width / 2), "coverage": _r(cover),
           "p_interval_of_zero_width": _r(degenerate)}
    if bracket:
        out["p_interval_at_or_above_the_changed_side"] = _r(above)
        out["p_interval_at_or_below_the_unchanged_side"] = _r(below)
    return out


def _domains(audit: dict) -> dict[str, dict[str, list[dict]]]:
    out: dict[str, dict[str, list[dict]]] = {}
    for name, s in sorted(audit["sampling"]["strata"].items()):
        cell, cat = name.rsplit("|", 1)
        d = out.setdefault(cell, {"all": [], "agent_originated": []})
        d["all"].append({"category": cat, **s})
        if cat != OWN_EXCLUDES:
            d["agent_originated"].append({"category": cat, **s})
    return out


def refine_thresholds(audit: dict) -> dict:
    """For each registered contrast whose decision changes on the committed grid of D064,
    the same computation (`build_v22_fp_audit.forgiven_contrasts`, unedited) on a finer grid
    between the last step that keeps the decision and the first that changes it."""
    A = _load("build_v22_fp_audit")
    out = {}
    moving = {h: c for h, c in audit["forgiven_contrasts"].items()
              if c["decision_changes_at_q"] is not None}
    if not moving:
        return out
    rows = A.load_rows()
    texture, _src = A.H.load_texture()
    pop = A.population(rows, texture)
    reg = json.loads((A.V22 / "registered_analysis.json").read_text())
    for h, c in sorted(moving.items()):
        hi = Decimal(str(c["decision_changes_at_q"]))
        lo = max(Decimal(str(s["q"])) for s in c["steps"] if Decimal(str(s["q"])) < hi)
        grid = [Decimal(0)]
        q = lo
        while q <= hi:
            if q > 0:
                grid.append(q)
            q += THRESHOLD_STEP
        keep = A.FORGIVEN_SHARES
        A.FORGIVEN_SHARES = grid
        try:
            fine = A.forgiven_contrasts(rows, pop, {**reg, "hypotheses": {
                h: reg["hypotheses"][h]}})[h]
        finally:
            A.FORGIVEN_SHARES = keep
        first = fine["decision_changes_at_q"]
        last = max(s["q"] for s in fine["steps"] if s["q"] < first)
        out[h] = {"committed_grid_bracket": [float(lo), float(hi)],
                  "step": float(THRESHOLD_STEP),
                  "decision_kept_up_to_q": last, "decision_changed_from_q": first,
                  "decision_kept": c["registered_decision"],
                  "decision_changed_to": next(s["decision"] for s in fine["steps"]
                                              if s["q"] == first),
                  "steps": [{"q": s["q"], "decision": s["decision"]} for s in fine["steps"]]}
    return out


def kappa_reading(n: int) -> list[dict]:
    """The exact sampling distribution of Cohen's kappa on `n` items for two codes
    (defensible or not), both raters with the same prevalence. Every table of `n` items is
    enumerated; the items are taken as exchangeable, which the stratified subsample is not."""
    tabs, logc = [], []
    lg = math.lgamma
    for a in range(n + 1):
        for b in range(n - a + 1):
            for c in range(n - a - b + 1):
                d = n - a - b - c
                po = (a + d) / n
                pe = ((a + b) * (a + c) + (c + d) * (b + d)) / n ** 2
                tabs.append((a, b, c, d, None if pe == 1 else (po - pe) / (1 - pe)))
                logc.append(lg(n + 1) - lg(a + 1) - lg(b + 1) - lg(c + 1) - lg(d + 1))
    order = sorted((k for k in range(len(tabs)) if tabs[k][4] is not None),
                   key=lambda k: tabs[k][4])
    out = []
    for prev in KAPPA_PREVALENCE:
        for kap in KAPPA_TRUE:
            off = (1 - kap) * prev * (1 - prev)
            lp = [math.log(x) for x in (prev * prev + kap * prev * (1 - prev), off, off,
                                        (1 - prev) ** 2 + kap * prev * (1 - prev))]
            pr = [math.exp(logc[k] + sum(t * lp[i] for i, t in enumerate(tabs[k][:4])))
                  for k in range(len(tabs))]
            defined = sum(pr[k] for k in order)
            m1 = sum(pr[k] * tabs[k][4] for k in order) / defined
            m2 = sum(pr[k] * tabs[k][4] ** 2 for k in order) / defined
            qs, acc, want = {}, 0.0, [0.025, 0.975]
            for k in order:
                acc += pr[k] / defined
                while want and acc >= want[0] - 1e-12:
                    qs[want.pop(0)] = tabs[k][4]
            out.append({"prevalence_of_defensible": prev, "kappa_in_the_scenario": kap,
                        "mean_of_kappa_hat": _r(m1), "sd_of_kappa_hat": _r(math.sqrt(m2 - m1 * m1)),
                        "central_95_percent_of_kappa_hat": [_r(qs[0.025]), _r(qs[0.975])],
                        "p_kappa_undefined": _r(1 - defined, 6)})
    return out


def power_design(thresholds: dict | None = None) -> dict:
    audit = json.loads((REPO / AUDIT_JSON).read_text())
    z = NormalDist().inv_cdf(0.5 + LEVEL / 2)
    zb = NormalDist().inv_cdf(POWER_AT)
    thresholds = refine_thresholds(audit) if thresholds is None else thresholds
    dom = _domains(audit)
    cells = {}
    for cell, d in dom.items():
        c = {}
        for name, strata in d.items():
            N, n = sum(s["size"] for s in strata), sum(s["sampled"] for s in strata)
            grid = [exact_reading(strata, q, z) for q in SHARE_GRID]
            inner = [g for g in grid if 0 < g["share_in_the_scenario"] < 1]
            worst = max(grid, key=lambda g: g["sd_of_the_estimate"])
            low = min(inner, key=lambda g: g["coverage"]) if inner else None
            c[name] = {
                "n_false_positives": N, "n_sampled": n,
                "n_strata": len(strata),
                "n_strata_judged_in_full": sum(s["sampled"] == s["size"] for s in strata),
                "share_of_the_false_positives_in_strata_judged_in_full": _r(
                    sum(s["size"] for s in strata if s["sampled"] == s["size"]) / N),
                "largest_sd_of_the_estimate": worst["sd_of_the_estimate"],
                "at_scenario_share": worst["scenario_share"],
                "half_width_at_that_sd": _r(z * worst["sd_of_the_estimate"]),
                "lowest_coverage": low and low["coverage"],
                "lowest_coverage_at_scenario_share": low and low["scenario_share"],
                "grid": grid}
        rel = d["all"]
        c["second_rater"] = {
            "n_items": sum(s["reliability"] for s in rel),
            "largest_distance_between_the_A2_bounds": _r(sum(
                s["size"] * s["reliability"] / s["sampled"] for s in rel)
                / sum(s["size"] for s in rel)),
            "what": ("the share of the cell's estimate carried by items both raters judge: "
                     "the A2 bounds of the plan of D163 differ by this much if the two "
                     "disagreed across the defensible boundary on every one, and by less "
                     "otherwise")}
        cells[cell] = c
    pairs = {}
    names = sorted(cells)
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            sd = math.hypot(cells[x]["all"]["largest_sd_of_the_estimate"],
                            cells[y]["all"]["largest_sd_of_the_estimate"])
            pairs[f"{x} vs {y}"] = {
                "sd_of_the_difference_at_most": _r(sd),
                "smallest_difference_found_with_the_stated_power": _r((z + zb) * sd)}
    contrasts = {}
    for h, c in sorted(audit["forgiven_contrasts"].items()):
        sides = {s: f"{c['pool']}|{c['noise']}|{c[s]}" for s in c["agent_sides"]}
        e = {"label": c["label"], "registered_decision": c["registered_decision"],
             "slice": c["slice"], "agent_cells": sides,
             "decision_changes_on_the_committed_grid_at_q": c["decision_changes_at_q"]}
        if h not in thresholds:
            e["reading"] = "decision_does_not_move"
            e["what"] = ("no share on the committed grid of D064 changes the registered "
                         "decision, the whole of the agent-originated false positives "
                         "included: under that reading the hand audit cannot move it, "
                         "whatever a person finds")
        else:
            t = thresholds[h]
            br = (t["decision_kept_up_to_q"], t["decision_changed_from_q"])
            (side, cell), = sides.items()
            strata = dom[cell]["agent_originated"]
            if c["slice"] != "all":
                raise SystemExit(f"{h}: a slice of classes is not a set of sampling strata")
            grid = [exact_reading(strata, q, z, br) for q in SHARE_GRID]
            up = [g for g in grid
                  if g["p_interval_at_or_above_the_changed_side"] >= POWER_AT]
            down = [g for g in grid
                    if g["p_interval_at_or_below_the_unchanged_side"] >= POWER_AT]
            e.update({
                "reading": "decision_moves_inside_a_bracket",
                "threshold": t, "agent_side": side, "cell": cell,
                "n_agent_originated": sum(s["size"] for s in strata),
                "n_sampled_agent_originated": sum(s["sampled"] for s in strata),
                "smallest_scenario_share_placed_on_the_changed_side": (
                    min(g["scenario_share"] for g in up) if up else None),
                "largest_scenario_share_placed_on_the_unchanged_side": (
                    max(g["scenario_share"] for g in down) if down else None),
                "scenario_shares_not_placed_on_either_side": [
                    g["scenario_share"] for g in grid if g not in up and g not in down],
                "grid": grid,
                "what": ("for each scenario share of defensible agent-originated false "
                         "positives in the cell, the probability that the audit's interval "
                         "lies wholly on the side where the decision has changed, or wholly "
                         "on the side where it has not. `placed` means that probability is "
                         "at least the stated power")})
        contrasts[h] = e
    return {
        "schema": SCHEMA, "kind": "power_design", "decision": DECISION, "generated_by": SCRIPT,
        "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("properties of the committed audit sample under stated scenarios. No "
                 "verdict exists and none is assumed; no figure here is about any claim, "
                 "arm or model"),
        "inputs": {AUDIT_JSON: _sha_file(REPO / AUDIT_JSON),
                   **({k: v for k, v in sorted(audit["inputs"].items()) if k != "texture"}
                      if thresholds else {})},
        "hand_audit_status_when_written": audit["hand_audit"]["status"],
        "level": LEVEL, "power": POWER_AT,
        "scenario": ("the same share of defensible false positives in every stratum of a "
                     "cell, rounded half up to a whole count per stratum. A share that "
                     "differs by stratum is not a scenario here"),
        "interval": ("the stratum-weighted share with a normal interval from the variance "
                     "formula of D064 applied to the indicator `not_false_accusation`. "
                     "D064 prints a standard error per code and no interval for the share; "
                     "this one is this entry's reading and replaces nothing. Its coverage "
                     "is computed, not assumed: see `lowest_coverage`"),
        "forgiveness": ("a decision is read on the uniform scale of D064: a share q of the "
                        "agent-originated false positives of every world unpriced. The "
                        "audit's verdicts are per item; a contrast with the items a person "
                        "upheld unpriced is not computed here and may differ"),
        "computed": ("every sample the design can draw is enumerated with its probability "
                     "(drawing without replacement in each stratum); nothing is simulated. "
                     "The pair table alone uses a normal approximation"),
        "cells": cells, "pairs_of_cells": pairs, "contrasts": contrasts,
        "agreement": {"n_shared_items": audit["sampling"]["n_reliability"],
                      "codes": "two (defensible or not); the report's kappa is on five codes",
                      "scenarios": kappa_reading(audit["sampling"]["n_reliability"])},
    }


# ---------------------------------------------------------------------------
# 2. the adjudication sheet: order and sides are functions of the lock
def _ids_ok(*ids: str) -> None:
    C = _load("check_v22_fp_verdicts")
    for i in ids:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", i or ""):
            raise SystemExit("an id is letters, digits, dot, dash, underscore")
        if C.looks_like_a_model(i):
            raise SystemExit(f"{i!r} names a model or a program; an adjudicator is a person")


def adj_paths(recon: Path, a: str, b: str, adj: str) -> dict[str, Path]:
    base = f"{a}__{b}.adjudication.{adj}"
    return {"sheet": recon / f"{base}.sheet.csv", "key": recon / f"{base}.key.json",
            "filled": recon / f"{base}.filled.csv", "trail": recon / f"{base}.trail.jsonl",
            "anchor": recon / f"{base}.anchor.json",
            "lock": recon / f"{a}__{b}.lock.json", "worksheet": recon / f"{a}__{b}.worksheet.csv"}


def adj_seed(lock_sha256: str, a: str, b: str, adj: str, scope: str) -> str:
    P, E = _load("fp_protocol"), _load("fp_execution")
    return _sha(_dump({"schema": ADJ_SCHEMA, "protocol_sha256": P.protocol_sha256(),
                       "issued_pin_sha256": E._pin_sha(), "lock_sha256": lock_sha256,
                       "a": a, "b": b, "adjudicator": adj, "scope": scope}).encode())


def adj_arrange(seed: str, ids: list[str]) -> tuple[list[str], dict[str, str]]:
    """The order and, per item, which rater's code is shown as x."""
    order = sorted(ids, key=lambda i: _h(seed, "order", i))
    return order, {i: "ab"[int(_h(seed, "side", i)[:8], 16) & 1] for i in ids}


def _ws_rows(ws: Path) -> list[dict]:
    with ws.open(newline="") as f:
        return list(csv.DictReader(f))


def _across(r: dict) -> bool:
    ok = {c: f for c, (_m, f) in _load("build_v22_fp_audit").VERDICTS_CODEBOOK.items()}
    return ok.get(r["verdict_a"]) != ok.get(r["verdict_b"])


def adj_sheet_text(rows: list[dict], order: list[str], sides: dict[str, str]) -> str:
    by = {r["fp_id"]: r for r in rows}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(SHEET_COLUMNS)
    for n, i in enumerate(order, 1):
        r, x = by[i], sides[i]
        y = "b" if x == "a" else "a"
        w.writerow([n, i, r["audit_order"], r["world_id"], r["noise"], r["claimed_class"],
                    r["citations"], r[f"verdict_{x}"], r[f"notes_{x}"], r[f"verdict_{y}"],
                    r[f"notes_{y}"], "", ""])
    return buf.getvalue()


def _adj_genesis(seed: str, label: str) -> str:
    M, P, E = _load("fp_machine_dry_run"), _load("fp_protocol"), _load("fp_execution")
    return M.trail_genesis(P.protocol_sha256(), E._pin_sha(), f"{label} | seed {seed}")


def _adj_record(p: dict[str, Path], seed: str, step: str, at: str, label: str,
                names: list[str], freezes: list[str]) -> None:
    M = _load("fp_machine_dry_run")
    M.trail_append(p["trail"], _adj_genesis(seed, label), step, "coordinator",
                   {"ADJ_ISSUE": "issued the adjudication sheet",
                    "ADJ_RETURN": "received the adjudicator's file",
                    "ADJ_APPLY": "copied the adjudicator's codes into the worksheet",
                    "ADJ_CLOSE": "the review was closed"}[step], at,
                   {n: p[n] for n in names}, freezes, label=label)


def adj_issue(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
              scope: str, at: str, label: str = ADJ_LABEL) -> dict:
    """Write the sheet the adjudicator is handed and the key the coordinator keeps. The key
    holds which rater is x on each item and no code."""
    R, C = _load("fp_review"), _load("check_v22_fp_verdicts")
    _ids_ok(a, b, adj)
    if scope not in SCOPES:
        raise SystemExit(f"scope is one of {SCOPES}")
    if adj in (a, b):
        raise SystemExit("a rater does not adjudicate")
    if adj.startswith(C.REHEARSAL_PREFIXES) and recon.resolve() == R.RECON_DIR.resolve():
        raise SystemExit("a dry-run or fixture id is not used in the repository")
    p = adj_paths(recon, a, b, adj)
    rr = R.recon_check(verdicts, a, b, recon, guess_dir)
    if rr["errors"]:
        raise SystemExit("not issued:\n  " + "\n  ".join(rr["errors"]))
    if any(p[k].exists() for k in ("sheet", "key", "trail")):
        raise SystemExit("an adjudication sheet of this adjudicator exists; not rewritten")
    rows = _ws_rows(p["worksheet"])
    ids = [r["fp_id"] for r in rows if not r["resolved_verdict"].strip()
           and (scope == "all_unresolved" or _across(r))]
    if not ids:
        return {"schema": SCHEMA, "kind": "adjudication_issue", "n_items": 0, "issued": False}
    seed = adj_seed(_sha_file(p["lock"]), a, b, adj, scope)
    order, sides = adj_arrange(seed, ids)
    p["sheet"].write_text(adj_sheet_text(rows, order, sides))
    p["key"].write_text(_dump({
        "schema": ADJ_SCHEMA, "kind": "adjudication_key", "decision": DECISION, "a": a, "b": b,
        "adjudicator": adj, "scope": scope, "seed": seed, "issued_on": at,
        "lock_sha256": _sha_file(p["lock"]),
        "worksheet_sha256_at_issue": _sha_file(p["worksheet"]),
        "sheet_sha256": _sha_file(p["sheet"]), "n_items": len(ids),
        "x_is": dict(sorted(sides.items())),
        "rule": ("the coordinator keeps this file and does not show it to the adjudicator "
                 "before the closure. Order and sides are functions of the seed; the seed "
                 "is a function of the lock, the protocol, the pin, the three ids and the "
                 "scope. It holds no code.")}))
    _adj_record(p, seed, "ADJ_ISSUE", at, label, ["lock", "worksheet", "sheet", "key"],
                ["lock", "sheet", "key"])
    return {"schema": SCHEMA, "kind": "adjudication_issue", "n_items": len(ids),
            "issued": True, "sheet": p["sheet"].name, "sheet_sha256": _sha_file(p["sheet"])}


def _binom_two_sided(k: int, n: int) -> float | None:
    if not n:
        return None
    pm = [math.comb(n, j) / 2 ** n for j in range(n + 1)]
    return min(1.0, sum(x for x in pm if x <= pm[k] * (1 + 1e-9)))


def _order_p(xs: list[int]) -> float | None:
    """Permutation p for the rank correlation of the sheet's order with the order of the
    issued audit sheet; permutations are hash ranks of a fixed string."""
    n = len(xs)
    if n < 3:
        return None
    rk = {v: k for k, v in enumerate(sorted(xs))}
    r = [rk[v] for v in xs]

    def stat(perm):
        return abs(sum(k * perm[k] for k in range(n)) - n * ((n - 1) / 2) ** 2)

    obs, hits = stat(r), 0
    for t in range(N_PERM):
        perm = sorted(range(n), key=lambda k: _h("fp-adjudication-order-perm", t, k))
        hits += stat(perm) >= obs - 1e-9
    return (hits + 1) / (N_PERM + 1)


def adj_audit(recon: Path, a: str, b: str, adj: str) -> dict:
    """Is the issued sheet the one the lock determines. Reads the sheet, the key, the lock
    and the worksheet; prints counts."""
    p = adj_paths(recon, a, b, adj)
    errs: list[str] = []
    out = {"schema": SCHEMA, "kind": "adjudication_randomization_audit", "errors": errs}
    try:
        key = json.loads(p["key"].read_text())
        sides, scope = dict(key["x_is"]), key["scope"]
        rows = _ws_rows(p["worksheet"])
        sheet = p["sheet"].read_text()
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError):
        errs.append("A01: the sheet, the key or the worksheet cannot be read")
        out["ok"] = False
        return out
    if (key.get("a"), key.get("b"), key.get("adjudicator")) != (a, b, adj):
        errs.append("A01: the key is of another pair or adjudicator")
    if not p["lock"].is_file() or key.get("lock_sha256") != _sha_file(p["lock"]):
        errs.append("A02: the lock is not the one the sheet was issued under")
    elif scope not in SCOPES or key.get("seed") != adj_seed(key["lock_sha256"], a, b, adj,
                                                            scope):
        errs.append("A02: the seed is not the function of the lock, the protocol, the pin, "
                    "the ids and the scope")
    by = {r["fp_id"]: r for r in rows}
    if set(sides) - set(by) or any(v not in ("a", "b") for v in sides.values()):
        errs.append("A03: the key names an item that is not a disagreement of the worksheet")
    else:
        if scope == "across_boundary" and not all(_across(by[i]) for i in sides):
            errs.append("A03: an item of the sheet is not across the defensible boundary")
        order, want = adj_arrange(str(key.get("seed")), sorted(sides))
        if want != sides:
            errs.append("A04: the sides are not the ones the seed gives")
        if sheet != adj_sheet_text(rows, order, want):
            errs.append("A05: the sheet is not the one the seed, the key and the worksheet "
                        "give (order, sides or an issued cell)")
        if key.get("sheet_sha256") != _sha(sheet.encode()):
            errs.append("A05: the sheet is not the one the key names")
        n = len(sides)
        k = sum(v == "a" for v in sides.values())
        out.update({"n_items": n, "n_first_rater_shown_as_x": k,
                    "p_two_sided_binomial_for_the_sides": _r(_binom_two_sided(k, n)),
                    "p_permutation_for_order_against_the_issued_order": _r(_order_p(
                        [int(by[i]["audit_order"]) for i in order])),
                    "reading": ("the two p values describe one draw and are not a gate: a "
                                "draw fixed by the lock is what it is. The gate is that "
                                "sheet, sides and order are recomputed from the lock")})
    out["ok"] = not errs
    return out


def adj_check(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
              filled: Path, on: str, named: str | None = None,
              label: str = ADJ_LABEL) -> tuple[list[str], dict[str, dict]]:
    """Why the adjudicator's file is not copied into the worksheet, and what would be."""
    R, C, M = _load("fp_review"), _load("check_v22_fp_verdicts"), _load("fp_machine_dry_run")
    p = adj_paths(recon, a, b, adj)
    errs = list(adj_audit(recon, a, b, adj)["errors"])
    if errs:
        return errs, {}
    key = json.loads(p["key"].read_text())
    if C.looks_like_a_model(adj) or adj in (a, b):
        errs.append("K08: the adjudicator is a rater, a model or a program")
    if named is not None and adj != named:
        errs.append("K08: not the adjudicator the owner named")
    lk, lerrs = R._lock_state(verdicts, a, b, recon, guess_dir)
    errs += [f"K06: {e}" for e in lerrs]
    entries = M.trail_read(p["trail"])
    if (M.trail_problems(entries, _adj_genesis(key["seed"], label)) or not entries
            or entries[0]["step"] != "ADJ_ISSUE"
            or entries[0]["files"].get("sheet") != key["sheet_sha256"]):
        errs.append("K10: the adjudication trail is broken or is not this sheet's")
    if any(e["step"] == "ADJ_APPLY" for e in entries):
        errs.append("K07: this sheet was applied; it is not applied twice")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on) or on < lk["locked_on"]:
        errs.append("K09: the date is not YYYY-MM-DD or is before the lock")
    try:
        with filled.open(newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            got, cols = list(rd), list(rd.fieldnames or [])
    except (OSError, UnicodeDecodeError, csv.Error):
        return [*errs, "K03: the adjudicator's file cannot be read"], {}
    want = list(csv.DictReader(io.StringIO(p["sheet"].read_text(), newline="")))
    if cols != SHEET_COLUMNS or len(got) != len(want) or any(
            g[c] != w[c] for g, w in zip(got, want, strict=False)
            for c in SHEET_COLUMNS if c not in FILL):
        return [*errs, "K03: the columns, the rows or an issued cell are not the issued ones"], {}
    ws = {r["fp_id"]: r for r in _ws_rows(p["worksheet"])}
    writes: dict[str, dict] = {}
    for n, g in enumerate(got, 2):
        v, note = g["resolved_verdict"].strip(), g["resolution_notes"].strip()
        if not v:
            if note:
                errs.append(f"K05: line {n}: notes without a code")
            continue
        if v not in C.CODES:
            errs.append(f"K04: line {n}: the code is not in the codebook")
        elif not note:
            errs.append(f"K05: line {n}: a resolution needs notes")
        elif ws[g["fp_id"]]["resolved_verdict"].strip():
            errs.append(f"K07: line {n}: the worksheet already holds a resolution; not "
                        "overwritten")
        else:
            writes[g["fp_id"]] = {"resolved_verdict": v, "resolved_by": adj,
                                  "resolved_on": on, "resolution_notes": g["resolution_notes"]}
    return errs, writes


def adj_apply(verdicts: Path, guess_dir: Path, recon: Path, a: str, b: str, adj: str,
              filled: Path, on: str, dry_run: bool, named: str | None = None,
              label: str = ADJ_LABEL) -> dict:
    """Copy the adjudicator's codes into the worksheet, or with `dry_run` say what would
    happen and write nothing. A cell the adjudicator left empty stays empty."""
    R, E = _load("fp_review"), _load("fp_execution")
    p = adj_paths(recon, a, b, adj)
    errs, writes = adj_check(verdicts, guess_dir, recon, a, b, adj, filled, on, named, label)
    rep = {"schema": SCHEMA, "kind": "adjudication_apply", "dry_run": dry_run,
           "refused": errs, "n_items": None, "n_answered": len(writes), "written": False}
    if p["key"].is_file() and not any(e.startswith("A0") for e in errs):
        rep["n_items"] = json.loads(p["key"].read_text())["n_items"]
        rep["n_left_open_by_the_adjudicator"] = rep["n_items"] - len(writes)
    if p["filled"].exists() and filled.is_file() and (
            filled.resolve() != p["filled"].resolve()
            and _sha_file(filled) != _sha_file(p["filled"])):
        errs.append("K03: another file of this adjudicator is already in place")
    if not errs and not dry_run:
        before = p["worksheet"].read_bytes()
        placed = not p["filled"].exists()
        if placed:
            shutil.copyfile(filled, p["filled"])
        E._edit_rows(p["worksheet"], lambda rows: [
            {**r, **writes.get(r["fp_id"], {})} for r in rows])
        rr = R.recon_check(verdicts, a, b, recon, guess_dir)
        if rr["errors"]:
            p["worksheet"].write_bytes(before)
            if placed:
                p["filled"].unlink()
            errs += [f"K11: {e}" for e in rr["errors"]]
        else:
            seed = json.loads(p["key"].read_text())["seed"]
            _adj_record(p, seed, "ADJ_RETURN", on, label, ["filled", "worksheet"], ["filled"])
            _adj_record(p, seed, "ADJ_APPLY", on, label, ["filled", "worksheet"], [])
            rep["written"] = True
            rep["worksheet_sha256"] = _sha_file(p["worksheet"])
    rep["ok"] = not errs
    return rep


def adj_seal(recon: Path, a: str, b: str, adj: str, at: str, label: str = ADJ_LABEL) -> Path:
    P, M, E = _load("fp_protocol"), _load("fp_machine_dry_run"), _load("fp_execution")
    p = adj_paths(recon, a, b, adj)
    closure = recon / P._closure_name(a, b)
    if p["anchor"].exists():
        raise SystemExit("an anchor is not rewritten")
    if not closure.is_file():
        raise SystemExit("no closure: the adjudication trail is sealed after the closure")
    seed = json.loads(p["key"].read_text())["seed"]
    _adj_record(p, seed, "ADJ_CLOSE", at, label, ["filled", "worksheet"], ["worksheet"])
    p["anchor"].write_text(_dump({
        "schema": ADJ_SCHEMA, "kind": "adjudication_anchor", "decision": DECISION,
        **M.trail_anchor(p["trail"]), "closure_sha256": _sha_file(closure),
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": E._pin_sha(),
        "rule": ("commit this file with the closure. A trail cut at the end or rewritten "
                 "whole verifies on its own; it does not verify against this file.")}))
    return p["anchor"]


def adj_verify(recon: Path, a: str, b: str, adj: str, label: str = ADJ_LABEL) -> list[str]:
    """The chain, the files it names, the draw, and that every code the worksheet holds
    under the adjudicator's id is the code of the adjudicator's file, and the reverse."""
    P, M = _load("fp_protocol"), _load("fp_machine_dry_run")
    p = adj_paths(recon, a, b, adj)
    errs = list(adj_audit(recon, a, b, adj)["errors"])
    if errs:
        return errs
    key = json.loads(p["key"].read_text())
    entries = M.trail_read(p["trail"])
    anchor = json.loads(p["anchor"].read_text()) if p["anchor"].is_file() else None
    errs += [f"V01: {e}" for e in M.trail_problems(
        entries, _adj_genesis(key["seed"], label), anchor)]
    if not entries:
        return [*errs, "V01: there is no adjudication trail"]
    last: dict[str, str | None] = {}
    for e in entries:
        last.update(e["files"])
    errs += [f"V02: {k} changed since the trail's last entry" for k in sorted(last)
             if (_sha_file(p[k]) if p[k].is_file() else None) != last[k]]
    steps = [e["step"] for e in entries]
    want = ["ADJ_ISSUE", "ADJ_RETURN", "ADJ_APPLY", "ADJ_CLOSE"]
    if steps != want[:len(steps)]:
        errs.append("V03: the steps are not issue, return, apply, close in that order")
    closure = recon / P._closure_name(a, b)
    if closure.is_file():
        if anchor is None:
            errs.append("V04: the review is closed and the adjudication trail is not sealed")
        elif anchor.get("closure_sha256") != _sha_file(closure):
            errs.append("V04: the closure is not the one the anchor was sealed against")
        elif json.loads(closure.read_text())["files"].get(
                f"reconciliation/{p['worksheet'].name}") != last.get("worksheet"):
            errs.append("V04: the closure and the trail name different worksheets")
    elif anchor is not None:
        errs.append("V04: an anchor without a closure")
    mine = {r["fp_id"]: r["resolved_verdict"].strip() for r in _ws_rows(p["worksheet"])
            if adj in re.split(r"[+,;&\s]+", r["resolved_by"].strip())}
    theirs = {}
    if p["filled"].is_file():
        with p["filled"].open(newline="") as f:
            theirs = {r["fp_id"]: r["resolved_verdict"].strip() for r in csv.DictReader(f)
                      if r["resolved_verdict"].strip()}
    if mine != theirs:
        errs.append("V05: the worksheet holds a code under the adjudicator's id that is not "
                    "in the adjudicator's file, or lacks one that is")
    return errs


# ---------------------------------------------------------------------------
# 3. a rater's return, read without placing anything
def _tree(*dirs: Path) -> str:
    return _sha(_dump([[d.name, sorted((q.relative_to(d).as_posix(), _sha_file(q))
                                       for q in d.rglob("*") if q.is_file())]
                       for d in dirs if d.is_dir()]).encode())


def import_check(archive: Path, role: str, auditor: str, verdicts: Path, guess_dir: Path,
                 recon: Path, sha256: str | None = None,
                 allow_unverified_packet: bool = False) -> dict:
    """What `fp_execution.py return-import` would say, from the import itself run against a
    scratch destination that holds an empty file for every file already in place. Nothing
    is written under the destination; the report says so from its hashes."""
    E, C = _load("fp_execution"), _load("check_v22_fp_verdicts")
    before = _tree(verdicts, guess_dir, recon)
    with tempfile.TemporaryDirectory(prefix="fp_import_check_") as td:
        mv, mg = Path(td) / "verdicts", Path(td) / "blinding"
        for src, dst in ((verdicts, mv), (guess_dir, mg)):
            dst.mkdir()
            for q in sorted(src.glob("*")) if src.is_dir() else []:
                if q.is_file():
                    (dst / q.name).touch()
        real = C.VERDICTS
        if verdicts.resolve() == real.resolve():
            C.VERDICTS = mv
        try:
            rep = E.return_import(archive, role, auditor, mv, mg, recon, sha256=sha256,
                                  allow_unverified_packet=allow_unverified_packet)
        finally:
            C.VERDICTS = real
    return {"schema": SCHEMA, "kind": "return_import_check", "auditor": auditor, "role": role,
            "archive_sha256": rep["archive_sha256"], "would_import": rep["ok"],
            "refused": rep["refused"], "n_files_it_would_place": len(rep["placed"]),
            "destination_unchanged": _tree(verdicts, guess_dir, recon) == before,
            "placed": False}


def byte_controls(t: Path, archive: Path, auditor: str) -> list[dict]:
    """The first rater's return with its sheet damaged below the level of cells. `must`
    is what the entry holds the import to; `reported` rows are observed and not held."""
    E = _load("fp_execution")
    sheet = f"verdicts/{auditor}.csv"

    def edit_bytes(fn):
        return lambda s: (s / sheet).write_bytes(fn((s / sheet).read_bytes()))

    def lines(fn):
        return edit_bytes(lambda b: b"".join(fn(b.splitlines(keepends=True))))

    code = _load("check_v22_fp_verdicts").CODES[0].encode()
    cases = [
        ("B01", "a byte-order mark before the header", "refuse",
         edit_bytes(lambda b: b"\xef\xbb\xbf" + b)),
        ("B02", "every line ending a carriage return and a line feed", "report",
         edit_bytes(lambda b: b.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))),
        ("B03", "a byte that is not UTF-8 in a cell", "refuse",
         lines(lambda ls: [ls[0], ls[1].replace(b",", b"\xff,", 1), *ls[2:]])),
        ("B04", "a row twice", "refuse", lines(lambda ls: [*ls[:2], ls[1], *ls[2:]])),
        ("B05", "the last row cut off", "refuse", lines(lambda ls: ls[:-1])),
        ("B06", "one more column", "refuse",
         lines(lambda ls: [x.rstrip(b"\n") + b",\n" for x in ls])),
        ("B07", "the first code of the codebook in capitals wherever it stands", "refuse",
         edit_bytes(lambda b: b.replace(b"," + code + b",", b"," + code.upper() + b","))),
        ("B08", "a space after the first code of the codebook wherever it stands", "report",
         edit_bytes(lambda b: b.replace(b"," + code + b",", b"," + code + b" ,"))),
        ("B09", "the file empty", "refuse", edit_bytes(lambda b: b"")),
        ("B10", "the header alone", "refuse", lines(lambda ls: ls[:1])),
    ]
    out = []
    for i, what, must, edit in cases:
        arch = t / f"byte_{i}.tar"
        E._repack(archive, arch, edit, auditor)
        d = t / f"byte_{i}"
        for k in ("verdicts", "blinding", "reconciliation"):
            (d / k).mkdir(parents=True)
        rep = import_check(arch, "first", auditor, d / "verdicts", d / "blinding",
                           d / "reconciliation", allow_unverified_packet=True)
        refused = not rep["would_import"]
        out.append({"id": i, "what": what, "held_to": must, "refused": refused,
                    "refused_under": sorted({x.split(":")[0] for x in rep["refused"]}),
                    "nothing_placed": rep["destination_unchanged"],
                    "as_held": rep["destination_unchanged"] and (must == "report" or refused)})
    return out


# ---------------------------------------------------------------------------
# 4. the owner's next step, from the files
ME = "uv run python scripts/fp_adjudication_design.py"
EX = "uv run python scripts/fp_execution.py"
STAGES = {
    "O00": ("coordinator", "a committed record or the order of the review's files is wrong",
            [f"{EX} preflight", "uv run python scripts/fp_protocol.py verify"]),
    "O01": ("owner", "the owner has not decided",
            [("cp results/v22/fp_audit/execution/OWNER_DECISION.template.json "
             "results/v22/fp_audit/execution/OWNER_DECISION.json"),
             "(the owner replaces every null)", f"{EX} preflight"]),
    "O02": ("owner", "the decision file is not complete or not valid", [f"{EX} preflight"]),
    "O03": ("coordinator", "go: build and hand over the packets (S01, S02)",
            ["make fp-protocol-check fp-readiness fp-blind-view",
             ("uv run python scripts/fp_protocol.py packet --role first --pool <scratch> "
             "--out <dir>")]),
    "O04": ("raters", ("a rater's sheet, attestation, session log or guesses are not in place "
                      "(S03 to S08)"),
            [f"{ME} import-check --archive <file> --role <role> --auditor <id> --sha256 <hash>",
             (f"{EX} return-import --archive <file> --role <role> --auditor <id> "
             "--sha256 <hash>")]),
    "O05": ("coordinator", "both raters' files are in place: intake check and lock (S09, S10)",
            ["uv run python scripts/check_v22_fp_verdicts.py --strict",
             "uv run python scripts/fp_review.py reconcile lock --a {a} --b {b}"]),
    "O06": ("coordinator", "locked: open the worksheet (S11)",
            ["uv run python scripts/fp_review.py reconcile open --a {a} --b {b}"]),
    "O07": ("coordinator", ("disagreements across the defensible boundary are open and the "
                           "owner chose `adjudicate`: issue the adjudication sheet"),
            [f"{ME} adj-issue --a {{a}} --b {{b}} --adjudicator {{adj}}",
             f"{ME} adj-audit --a {{a}} --b {{b}} --adjudicator {{adj}}"]),
    "O08": ("adjudicator", ("the adjudication sheet is with the adjudicator, or items of it "
                           "are still open"),
            [(f"{ME} adj-apply --a {{a}} --b {{b}} --adjudicator {{adj}} --filled <file> "
             "--dry-run"),
             f"{ME} adj-apply --a {{a}} --b {{b}} --adjudicator {{adj}} --filled <file>"]),
    "O09": ("coordinator", ("check the reconciliation (S12); the two raters may first settle "
                           "what is left of the worksheet together"),
            ["uv run python scripts/fp_review.py reconcile check --a {a} --b {b}"]),
    "O10": ("coordinator", "close the review and seal the trails (S13)",
            ["uv run python scripts/fp_protocol.py close --a {a} --b {b}",
             f"{EX} trail-seal --a {{a}} --b {{b}}",
             (f"{ME} adj-seal --a {{a}} --b {{b}} --adjudicator {{adj}}   # if a sheet was "
             "issued")]),
    "O11": ("coordinator", "one rater's files are in place: intake check and closure",
            ["uv run python scripts/check_v22_fp_verdicts.py --strict",
             "uv run python scripts/fp_protocol.py close --a {a}"]),
    "O12": ("coordinator", "closed: estimate and the plan's readings (S14)",
            ["uv run python scripts/build_v22_fp_audit.py",
             f"{EX} sensitivity --a {{a}} --b {{b}}"]),
    "O13": ("nobody", "closed and estimated", []),
}


def owner_next(decision: dict | None, problems: list[str], verdicts: Path, guess_dir: Path,
               recon: Path, records_ok: bool = True, label: str = ADJ_LABEL) -> dict:
    """The stage, who it waits on, and the commands. Reads; writes nothing. It names a
    step; it does not take one, and no stage is a verdict about any claim."""
    P, E, M = _load("fp_protocol"), _load("fp_execution"), _load("fp_machine_dry_run")

    def at(stage: str, **more) -> dict:
        who, what, cmds = STAGES[stage]
        ids = {"a": (decision or {}).get("first_rater_id") or "<id>",
               "b": (decision or {}).get("second_rater_id") or "<id2>",
               "adj": (decision or {}).get("adjudicator_id") or "<id3>"}
        return {"schema": SCHEMA, "kind": "owner_next", "stage": stage, "waits_on": who,
                "what": what, "commands": [c.format(**ids) for c in cmds],
                "exit_code": 1 if stage == "O00" else 0 if who in ("coordinator", "nobody")
                else 2, **more,
                "says": ("a stage names the next step; it takes none and is not a verdict "
                         "about any claim")}

    if not records_ok:
        return at("O00")
    if decision is None:
        return at("O01")
    if problems:
        return at("O02", problems=problems)
    v = P.verify(verdicts, recon, guess_dir)
    if v["errors"]:
        return at("O00", problems=v["errors"])
    a, b, adj = (decision["first_rater_id"], decision.get("second_rater_id"),
                 decision.get("adjudicator_id"))
    dirs = {"verdicts": verdicts, "blinding": guess_dir}

    def have(who: str) -> bool:
        return all((dirs[k] / f).is_file() for k, f in E.return_names(who).values())

    if (recon / P._closure_name(a, b)).is_file():
        return at("O13" if v["estimate_hand_audit_status"] not in (None, "not_done")
                  else "O12")
    missing = [w for w in filter(None, (a, b)) if not have(w)]
    if missing:
        return at("O04" if v["state"] != "not_started" else "O03",
                  n_raters_without_files=len(missing))
    if not b:
        return at("O11")
    p = adj_paths(recon, a, b, adj or "none")
    if not p["lock"].is_file():
        return at("O05")
    if not p["worksheet"].is_file():
        return at("O06")
    rows = _ws_rows(p["worksheet"])
    n_open = sum(not r["resolved_verdict"].strip() and _across(r) for r in rows)
    more = {"n_open_across_the_defensible_boundary": n_open,
            "n_open": sum(not r["resolved_verdict"].strip() for r in rows)}
    if decision.get("unresolved_across_the_defensible_boundary") == "adjudicate" and n_open:
        if not p["sheet"].is_file():
            return at("O07", **more)
        applied = any(e["step"] == "ADJ_APPLY" for e in M.trail_read(p["trail"]))
        return at("O08", sheet_applied=applied, **more)
    if not (recon / f"{a}__{b}.reconciliation.json").is_file():
        return at("O09", **more)
    return at("O10", **more)


def owner_next_here() -> dict:
    E, R, C = _load("fp_execution"), _load("fp_review"), _load("check_v22_fp_verdicts")
    pre = E.preflight()
    dp = REPO / E.OWNER_DECISION
    decision, problems = None, []
    if dp.is_file():
        try:
            decision = json.loads(dp.read_text())
            problems = E.decision_problems(decision)
        except json.JSONDecodeError:
            decision, problems = {}, ["the decision file is not JSON"]
    out = owner_next(decision, problems, C.VERDICTS, R.GUESS_DIR, R.RECON_DIR,
                     records_ok=all(r["ok"] for r in pre["rows"][:-1]))
    out["preflight"] = {"verdict": pre["verdict"], "reason": pre["reason"]}
    return out


PACKET_SH_TEXT = """\
#!/usr/bin/env bash
# Generated by scripts/fp_adjudication_design.py (docs/DECISIONS.md {decision}); do not edit.
# Every offline check of the false-positive hand review, in order, then the owner's next
# step. It reads; it writes nothing, judges nothing and starts nothing.
# Exit: 0 the coordinator has a command to run; 2 the review waits on a person;
#       1 a committed record is wrong (the failing check is the last one printed).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
PY=${{PYTHON:-uv run python}}
run() {{ echo "== $*"; $PY "$@" || {{ echo "FAILED: $*"; exit 1; }}; }}
run scripts/fp_protocol.py verify
run scripts/fp_machine_dry_run.py verify
run scripts/fp_packet_completion.py verify
run scripts/fp_adjudication_design.py verify
echo "== scripts/fp_execution.py preflight"
$PY scripts/fp_execution.py preflight | tail -n 1
echo "== scripts/fp_adjudication_design.py owner-next"
$PY scripts/fp_adjudication_design.py owner-next
"""


# ---------------------------------------------------------------------------
# 5. the dry run
def _fill_adj(sheet: Path, out: Path, only=None, code=None) -> None:
    """A placeholder adjudicator: one of the two shown codes by a hash of the item id."""
    E = _load("fp_execution")
    shutil.copyfile(sheet, out)

    def edit(rows):
        for k, r in enumerate(rows):
            if only is not None and k not in only:
                continue
            pick = "code_x" if int(_h("fp-adjudication-dry-run", r["fp_id"])[:8], 16) & 1 \
                else "code_y"
            r.update(resolved_verdict=code or r[pick], resolution_notes=LABEL)
    E._edit_rows(out, edit)


def dry_run() -> dict:
    E, P, R, M = (_load("fp_execution"), _load("fp_protocol"), _load("fp_review"),
                  _load("fp_machine_dry_run"))
    C = _load("check_v22_fp_verdicts")
    a, b, adj = P.DRY_A, P.DRY_B, P.DRY_C
    D = P.DRY_DATES
    pols = M._policies()["mixed"]
    before = E._repo_listing()
    stages: list[dict] = []
    walk: list[dict] = []
    dec = {"first_rater_id": a, "second_rater_id": b, "adjudicator_id": adj,
           "unresolved_across_the_defensible_boundary": "adjudicate"}

    def stage(i, what, holds):
        stages.append({"id": i, "what": what, "ok": bool(holds)})

    with tempfile.TemporaryDirectory(prefix="fp_adjudication_") as td:
        t = Path(td)
        co = t / "coordinator"
        v, g, rc = co / "verdicts", co / "blinding", co / "reconciliation"
        for d in (v, g, rc):
            d.mkdir(parents=True)

        def step(want, decision=dec, problems=(), where=None):
            vv, gg, rr = where or (v, g, rc)
            got = owner_next(decision, list(problems), vv, gg, rr, label=LABEL)
            walk.append({"expected": want, "stage": got["stage"], "waits_on": got["waits_on"],
                         "exit_code": got["exit_code"], "ok": got["stage"] == want})

        step("O01", decision=None)
        step("O02", problems=["design is two_raters or single_rater"])
        step("O03")
        va, ga = E._one_rater(t / "rater_first", a, "primary", pols["a"])
        vb, gb = E._one_rater(t / "rater_second", b, "reliability", pols["b"])
        man = E._manifest()["packets"]
        arch, shas = {}, {}
        for role, who, vv, gg in (("first", a, va, ga), ("second", b, vb, gb)):
            arch[role] = t / f"{role}.tar"
            shas[role] = E.return_pack(who, role, vv, gg, arch[role], packet_report={
                "ok": True, "sha256_of_listing": man[role]["sha256_of_listing"]})["sha256"]
        ic = {role: import_check(arch[role], role, who, v, g, rc, sha256=shas[role])
              for role, who in (("first", a), ("second", b))}
        stage("D01", "the reading of a return says it would be imported and puts nothing in "
                     "place", all(x["would_import"] and x["destination_unchanged"]
                                  and not any(v.iterdir()) for x in ic.values()))
        bad = import_check(arch["first"], "first", a, v, g, rc, sha256="0" * 64)
        stage("D02", "the reading refuses what the import refuses (another archive hash) "
                     "and puts nothing in place",
              not bad["would_import"] and bad["destination_unchanged"])
        E.return_import(arch["first"], "first", a, v, g, rc, sha256=shas["first"])
        step("O04")
        again = import_check(arch["first"], "first", a, v, g, rc, sha256=shas["first"])
        stage("D03", "once a rater's files are in place the reading says a second import "
                     "would be refused",
              not again["would_import"] and any(x.startswith("I10") for x in again["refused"]))
        E.return_import(arch["second"], "second", b, v, g, rc, sha256=shas["second"])
        byte = byte_controls(t, arch["first"], a)
        step("O05")
        R.recon_lock(v, a, b, rc, today=lambda: D["lock"], guess_dir=g)
        step("O06")
        ws = R.recon_open(v, a, b, rc, g)
        rows = _ws_rows(ws)
        across = [r["fp_id"] for r in rows if _across(r)]
        within = [r["fp_id"] for r in rows if not _across(r)]
        stage("D04", "the placeholder sheets disagree across the defensible boundary on "
                     "several items and within it on others",
              len(across) >= 4 and bool(within))
        step("O07")
        step("O09", decision={**dec, "unresolved_across_the_defensible_boundary": "leave"})
        base = t / "base"
        shutil.copytree(co, base)
        iss = adj_issue(v, g, rc, a, b, adj, "across_boundary", D["lock"], LABEL)
        p = adj_paths(rc, a, b, adj)
        key = json.loads(p["key"].read_text())
        aud = adj_audit(rc, a, b, adj)
        stage("D05", "the sheet holds exactly the open disagreements across the boundary, "
                     "and the audit recomputes order and sides from the lock",
              iss["n_items"] == len(across) and sorted(key["x_is"]) == sorted(across)
              and aud["ok"])
        sheet_text = p["sheet"].read_text()
        stage("D06", "the sheet names neither rater, and the key holds no code",
              a not in sheet_text and b not in sheet_text
              and not any(c in p["key"].read_text() for c in C.CODES))
        twice = t / "twice"
        shutil.copytree(base, twice)
        adj_issue(twice / "verdicts", twice / "blinding", twice / "reconciliation", a, b, adj,
                  "across_boundary", D["lock"], LABEL)
        stage("D07", "issued twice from the same lock, the sheet and the key are the same "
                     "bytes; a second issue beside the first is refused",
              all(_sha_file(adj_paths(twice / "reconciliation", a, b, adj)[k])
                  == _sha_file(p[k]) for k in ("sheet", "key"))
              and E.M_refused(lambda: adj_issue(v, g, rc, a, b, adj, "across_boundary",
                                                D["lock"], LABEL)))
        step("O08")
        filled = t / "adjudicator_returns.csv"
        _fill_adj(p["sheet"], filled, only=set(range(1, len(across))))
        ws_before = _sha_file(ws)
        dry = adj_apply(v, g, rc, a, b, adj, filled, D["resolve"], True, adj, LABEL)
        stage("D08", "the dry run of the import accepts the file, counts one item left "
                     "open, and writes nothing",
              dry["ok"] and not dry["written"] and dry["n_answered"] == len(across) - 1
              and dry["n_left_open_by_the_adjudicator"] == 1 and _sha_file(ws) == ws_before
              and not p["filled"].exists())
        ready = t / "ready"
        shutil.copytree(co, ready)
        app = adj_apply(v, g, rc, a, b, adj, filled, D["resolve"], False, adj, LABEL)
        got = {r["fp_id"]: r for r in _ws_rows(ws)}
        with filled.open(newline="") as f:
            theirs = {r["fp_id"]: r["resolved_verdict"] for r in csv.DictReader(f)}
        stage("D09", "the import writes the adjudicator's code on each answered item and "
                     "nothing on the item left open or on any other row",
              app["ok"] and app["written"]
              and all(got[i]["resolved_verdict"] == theirs[i] for i in across)
              and sum(bool(r["resolved_verdict"]) for r in got.values()) == len(across) - 1
              and all(r["resolved_by"] in ("", adj) for r in got.values()))
        step("O08")
        stage("D10", "with one item across the boundary left open by the adjudicator, the "
                     "count of D163 still stops under `adjudicate`",
              not E.adjudication(v, g, rc, a, b, "adjudicate", adj)["ok"])
        attacks = adj_attacks(t, ready, filled, a, b, adj)
        # the two raters settle the rest together, as D116 has it
        E._edit_rows(ws, lambda rs: [
            r if r["resolved_verdict"] else {**r, "resolved_verdict": r["verdict_a"],
                                             "resolved_by": f"{a}+{b}",
                                             "resolved_on": D["resolve"],
                                             "resolution_notes": LABEL} for r in rs])
        step("O09")
        rr = R.recon_check(v, a, b, rc, g)
        (rc / f"{a}__{b}.reconciliation.json").write_text(R._dump(rr))
        step("O10")
        P.close(v, a, b, rc, g, today=lambda: D["close"])
        anchor = adj_seal(rc, a, b, adj, D["close"], LABEL)
        stage("D11", "the reconciliation check of D082 finds no error, the review closes, "
                     "and the sealed adjudication trail verifies",
              not rr["errors"] and adj_verify(rc, a, b, adj, LABEL) == [])
        step("O12")
        chain = chain_controls(t, co, a, b, adj, anchor)
        rand = randomization_controls(t, base, a, b, adj)
        entries = M.trail_read(p["trail"])
        counts = {"n_disagreements": len(rows), "n_across_the_defensible_boundary": len(across),
                  "n_items_on_the_sheet": iss["n_items"],
                  "n_first_rater_shown_as_x": aud["n_first_rater_shown_as_x"],
                  "p_two_sided_binomial_for_the_sides": aud[
                      "p_two_sided_binomial_for_the_sides"],
                  "p_permutation_for_order_against_the_issued_order": aud[
                      "p_permutation_for_order_against_the_issued_order"],
                  "trail_steps": [e["step"] for e in entries]}
    stage("D12", "the repository's verdict, reconciliation and guess directories are as "
                 "they were, and `verify` says not_started",
          E._repo_listing() == before and P.verify()["state"] == "not_started")
    rec = {
        "schema": SCHEMA, "kind": "adjudication_dry_run", "decision": DECISION,
        "generated_by": SCRIPT, "status": "post_hoc", "evidential_status": "exploratory",
        "what": ("the reading of a return, the adjudication sheet, its import and its trail, "
                 "and the owner's next step, run by a program on placeholder codes; says "
                 "nothing about any claim or arm"),
        "protocol_sha256": P.protocol_sha256(), "issued_pin_sha256": E._pin_sha(),
        "label_on_every_filled_row": LABEL, "placeholder_ids": [a, b, adj],
        "pattern": "mixed (D137): " + pols["what"],
        "written_in": "a temporary directory, deleted",
        "counts_of_the_placeholder_pattern": counts,
        "stages": stages, "owner_walk": walk, "byte_controls": byte,
        "apply_attacks": attacks, "chain_controls": chain, "randomization_controls": rand,
        "holds_a_code_or_an_item": False,
    }
    rec["ok"] = (all(s["ok"] for s in stages) and all(w["ok"] for w in walk)
                 and all(x["as_held"] for x in byte) and all(x["detected"] for x in attacks)
                 and all(x["as_expected"] for x in chain)
                 and all(x["detected"] for x in rand))
    return rec


def adj_attacks(t: Path, ready: Path, filled: Path, a: str, b: str, adj: str) -> list[dict]:
    """Each way the adjudicator's file or the state can be wrong, on a copy of the review
    as it was before the import. `detected`: refused under the expected check, in a dry run
    and in a real run, and the worksheet's bytes unchanged."""
    E, P = _load("fp_execution"), _load("fp_protocol")
    D = P.DRY_DATES
    out = []

    def attempt(i, what, expect, edit=None, prepare=None, who=adj, named=adj, on=D["resolve"]):
        c = t / f"adj_{i}"
        shutil.copytree(ready, c)
        v, g, rc = c / "verdicts", c / "blinding", c / "reconciliation"
        f = c / "filled.csv"
        shutil.copyfile(filled, f)
        if edit:
            edit(f)
        if prepare:
            prepare(v, g, rc)
        ws = adj_paths(rc, a, b, adj)["worksheet"]
        h = _sha_file(ws)
        reps = []
        for dry in (True, False):
            try:
                reps.append(adj_apply(v, g, rc, a, b, who, f, on, dry, named, LABEL))
            except SystemExit as ex:
                reps.append({"ok": False, "refused": [f"{expect}: {ex}"]})
        out.append({"id": i, "what": what, "expected_check": expect,
                    "detected": all(not r["ok"] and any(x.startswith(expect)
                                                        for x in r["refused"]) for r in reps)
                    and _sha_file(ws) == h})

    def rows(fn):
        return lambda f: E._edit_rows(f, fn)

    def swap(rs):
        k = next(k for k, r in enumerate(rs) if r["code_x"] != r["code_y"])
        rs[k]["code_x"], rs[k]["code_y"] = rs[k]["code_y"], rs[k]["code_x"]

    def paths(rc):
        return adj_paths(rc, a, b, adj)

    attempt("J01", "a code that is not in the codebook", "K04",
            rows(lambda rs: rs[1].update(resolved_verdict="not_a_code")))
    attempt("J02", "a code without notes", "K05",
            rows(lambda rs: rs[1].update(resolution_notes="")))
    attempt("J03", "notes without a code", "K05",
            rows(lambda rs: rs[0].update(resolution_notes="x")))
    attempt("J04", "the two shown codes of an item exchanged in the returned file", "K03", rows(swap))
    attempt("J05", "two rows exchanged", "K03", rows(lambda rs: [rs[1], rs[0], *rs[2:]]))
    attempt("J06", "a row left out", "K03", rows(lambda rs: rs[1:]))
    attempt("J07", "one character added to a rater's note", "K03",
            rows(lambda rs: rs[0].update(notes_x=rs[0]["notes_x"] + "x")))
    attempt("J08", "a file that is not UTF-8 text", "K03",
            lambda f: f.write_bytes(b"\xff\xfe" + f.read_bytes()))
    attempt("J09", "the issued sheet edited after the issue", "A05",
            prepare=lambda v, g, rc: paths(rc)["sheet"].write_text(
                paths(rc)["sheet"].read_text() + "\n"))
    attempt("J10", "the key edited: one item's side exchanged", "A04",
            prepare=lambda v, g, rc: E._edit_json(paths(rc)["key"], lambda k: k["x_is"].update(
                {i: "b" if s == "a" else "a" for i, s in list(k["x_is"].items())[:1]})))
    attempt("J11", "a rater's sheet changed after the lock", "A02",
            prepare=lambda v, g, rc: E._edit_json(paths(rc)["lock"],
                                                  lambda k: k.update(locked_on="2000-01-09")))
    attempt("J12", "a rater's verdict file changed after the lock", "K06",
            prepare=lambda v, g, rc: (v / f"{a}.csv").write_bytes(
                (v / f"{a}.csv").read_bytes() + b"\n"))
    attempt("J13", "the adjudication trail removed", "K10",
            prepare=lambda v, g, rc: paths(rc)["trail"].unlink())
    attempt("J14", "the file applied by someone who is not the adjudicator the owner named",
            "K08", named="someone_else")
    attempt("J15", "a date before the lock", "K09", on="1999-12-31")
    attempt("J16", "the worksheet already holds a resolution of an answered item", "K07",
            prepare=lambda v, g, rc: E._edit_rows(paths(rc)["worksheet"], lambda rs: [
                {**r, "resolved_verdict": r["verdict_a"], "resolved_by": f"{a}+{b}",
                 "resolved_on": D["resolve"], "resolution_notes": LABEL} for r in rs]))
    attempt("J17", "an issued cell of the worksheet altered on an item of the sheet", "A05",
            prepare=lambda v, g, rc: E._edit_rows(paths(rc)["worksheet"], lambda rs: next(
                r for r in rs if _across(r)).update(claimed_class="x")))
    attempt("J18", "an adjudicator whose id names a model", "A01", who="gpt_adjudicator")
    # the import cannot make a verdict: an untouched sheet resolves nothing
    c = t / "adj_blank"
    shutil.copytree(ready, c)
    rc = c / "reconciliation"
    h = _sha_file(paths(rc)["worksheet"])
    rep = adj_apply(c / "verdicts", c / "blinding", rc, a, b, adj, paths(rc)["sheet"],
                    D["resolve"], False, adj, LABEL)
    out.append({"id": "J19", "what": ("the sheet returned as issued, no cell filled: accepted, "
                                      "no row of the worksheet resolved"),
                "expected_check": "none",
                "detected": rep["ok"] and rep["n_answered"] == 0
                and all(not r["resolved_verdict"] for r in _ws_rows(paths(rc)["worksheet"]))
                and _sha_file(paths(rc)["worksheet"]) == h})
    return out


def chain_controls(t: Path, co: Path, a: str, b: str, adj: str, anchor: Path) -> list[dict]:
    """Alterations of the closed, sealed review. `seen` is what `adj-verify` says; where
    the entry expects an alteration to pass without the anchor, the record says so."""
    E, M = _load("fp_execution"), _load("fp_machine_dry_run")
    out = []

    def on_copy(i, what, alter, expect_seen=True, label=LABEL):
        c = t / f"chain_{i}"
        shutil.copytree(co, c)
        rc = c / "reconciliation"
        clean = adj_verify(rc, a, b, adj, LABEL) == []
        alter(adj_paths(rc, a, b, adj))
        seen = bool(adj_verify(rc, a, b, adj, label))
        out.append({"id": i, "what": what, "expected_seen": expect_seen, "seen": seen,
                    "as_expected": clean and seen == expect_seen})

    def cut(p):
        p["trail"].write_text("".join(p["trail"].read_text().splitlines(keepends=True)[:-1]))

    def rewrite(p, drop_anchor=False):
        es = M.trail_read(p["trail"])
        seed = json.loads(p["key"].read_text())["seed"]
        p["trail"].unlink()
        for e in es:
            M.trail_append(p["trail"], _adj_genesis(seed, LABEL), e["step"], e["role"],
                           e["action"], "2000-02-01", {k: p[k] for k in e["files"]},
                           e["freezes"], label=LABEL)
        if drop_anchor:
            p["anchor"].unlink()
            (p["anchor"].parent / _load("fp_protocol")._closure_name(a, b)).unlink()

    def one_code(p):
        def edit(rs):
            r = next(r for r in rs if r["resolved_by"] == adj)
            r["resolved_verdict"] = (r["verdict_b"] if r["resolved_verdict"] == r["verdict_a"]
                                     else r["verdict_a"])
        E._edit_rows(p["worksheet"], edit)

    def claim(p):
        def edit(rs):
            r = next(r for r in rs if r["resolved_by"] != adj)
            r["resolved_by"] = adj
        E._edit_rows(p["worksheet"], edit)

    on_copy("C01", "a code the adjudicator gave, changed in the worksheet after the closure",
            one_code)
    on_copy("C02", "a row the two raters settled, relabelled as the adjudicator's", claim)
    on_copy("C03", "the adjudicator's file changed after the import",
            lambda p: p["filled"].write_bytes(p["filled"].read_bytes() + b"\n"))
    on_copy("C04", "the last entry cut off the trail", cut)
    on_copy("C05", "the trail rewritten whole with every hash recomputed, the anchor kept",
            rewrite)
    on_copy("C06", "the same rewriting with the anchor and the closure removed: not seen, "
                   "which is why the anchor is committed with the closure",
            lambda p: rewrite(p, True), expect_seen=False)
    on_copy("C07", "the anchor removed from a closed review", lambda p: p["anchor"].unlink())
    def exchange(p):
        ls = p["trail"].read_text().splitlines(keepends=True)
        p["trail"].write_text("".join([ls[1], ls[0], *ls[2:]]))

    on_copy("C08", "two entries of the trail exchanged", exchange)
    on_copy("C09", "the trail read as a real review's (another starting hash)",
            lambda p: None, label=ADJ_LABEL)
    on_copy("C10", "the key replaced by one whose sides are all the first rater's",
            lambda p: E._edit_json(p["key"], lambda k: k.update(
                x_is={i: "a" for i in k["x_is"]})))
    on_copy("C11", "nothing altered", lambda p: None, expect_seen=False)
    return out


def randomization_controls(t: Path, base: Path, a: str, b: str, adj: str) -> list[dict]:
    """Sheets a coordinator could have arranged by hand, each with a key that describes it
    truthfully. `detected`: the audit refuses it although the sheet and its key agree."""
    P = _load("fp_protocol")
    out = []

    def forged(i, what, arrange, seed_of=None):
        c = t / f"rand_{i}"
        shutil.copytree(base, c)
        rc = c / "reconciliation"
        adj_issue(c / "verdicts", c / "blinding", rc, a, b, adj, "across_boundary",
                  P.DRY_DATES["lock"], LABEL)
        p = adj_paths(rc, a, b, adj)
        key = json.loads(p["key"].read_text())
        rows = _ws_rows(p["worksheet"])
        true_order, _s = adj_arrange(key["seed"], sorted(key["x_is"]))
        order, sides = arrange(true_order, dict(key["x_is"]), {r["fp_id"]: r for r in rows})
        text = adj_sheet_text(rows, order, sides)
        p["sheet"].write_text(text)
        key.update(x_is=dict(sorted(sides.items())), sheet_sha256=_sha(text.encode()))
        if seed_of:
            key["seed"] = seed_of
        p["key"].write_text(_dump(key))
        aud = adj_audit(rc, a, b, adj)
        out.append({"id": i, "what": what, "detected": not aud["ok"],
                    "refused_under": sorted({e.split(":")[0] for e in aud["errors"]})})

    forged("N01", "the first rater's code always shown as x",
           lambda o, s, by: (o, {i: "a" for i in s}))
    forged("N02", "the defensible code always shown as x",
           lambda o, s, by: (o, {i: "a" if _load("build_v22_fp_audit").VERDICTS_CODEBOOK[
               by[i]["verdict_a"]][1] else "b" for i in s}))
    forged("N03", "the items in the order of the issued audit sheet",
           lambda o, s, by: (sorted(o, key=lambda i: int(by[i]["audit_order"])), s))
    forged("N04", "the seed's order reversed", lambda o, s, by: (o[::-1], s))
    forged("N05", "one item's side exchanged",
           lambda o, s, by: (o, {**s, o[0]: "b" if s[o[0]] == "a" else "a"}))
    forged("N06", "an order and sides drawn from a seed the coordinator chose",
           lambda o, s, by: adj_arrange("0" * 64, sorted(s)), seed_of="0" * 64)
    return out


# ---------------------------------------------------------------------------
# pages
def _yes(v, bad="NO") -> str:
    return "yes" if v else bad


def _cell(name: str) -> str:
    return name.replace("|", " / ")


def power_md(pw: dict) -> str:
    L = [f"# What the audit sample can show, before any verdict ({DECISION})", "",
         ("Generated by `scripts/fp_adjudication_design.py` from `" + AUDIT_JSON + "`; do "
          "not edit. POST HOC, exploratory. Nobody has judged anything "
          f"(`hand_audit.status`: `{pw['hand_audit_status_when_written']}`). Every figure "
          "is a property of the committed sample under a stated scenario. None is about a "
          "claim, an arm or a model, and none is an expectation of what a person will "
          "find."), "",
         f"- scenario: {pw['scenario']}", f"- interval: {pw['interval']}",
         f"- how: {pw['computed']}", f"- level {pw['level']}, power {pw['power']}", "",
         "## Per cell: the widest the estimate gets, and whether the interval holds", "",
         ("| cell | false positives | sampled | share in strata judged in full | largest sd "
          "| half-width at it | lowest coverage | at share | A2 bounds at most apart |"),
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for cell, c in pw["cells"].items():
        x = c["all"]
        L.append(f"| `{_cell(cell)}` | {x['n_false_positives']} | {x['n_sampled']} | "
                 f"{x['share_of_the_false_positives_in_strata_judged_in_full']} | "
                 f"{x['largest_sd_of_the_estimate']} | {x['half_width_at_that_sd']} | "
                 f"{x['lowest_coverage']} | {x['lowest_coverage_at_scenario_share']} | "
                 f"{c['second_rater']['largest_distance_between_the_A2_bounds']} |")
    L += ["", ("`lowest coverage` is the smallest probability, over the scenario shares "
               "strictly between none and all, that the interval holds the share it is "
               "about. Where it is below the level, the interval is too narrow there: it "
               "collapses when a sampled stratum is unanimous. A share quoted from the "
               "audit with this interval is quoted with this column."), "",
          "## Registered contrasts: can the audit place a share on one side", "",
          f"{pw['forgiveness']}.", ""]
    for h, c in pw["contrasts"].items():
        if c["reading"] == "decision_does_not_move":
            L.append(f"- **{h}** ({c['label']}; registered `{c['registered_decision']}`): "
                     f"{c['what']}.")
            continue
        t = c["threshold"]
        L += [(f"- **{h}** ({c['label']}; registered `{c['registered_decision']}`): on a "
              f"grid of step {t['step']} the decision is `{t['decision_kept']}` up to "
              f"q = {t['decision_kept_up_to_q']} and `{t['decision_changed_to']}` from "
              f"q = {t['decision_changed_from_q']}. Cell `{c['cell']}`, "
              f"{c['n_sampled_agent_originated']} of {c['n_agent_originated']} "
              "agent-originated false positives sampled."), "",
              ("  | scenario share | sd | coverage | P(interval on the changed side) | "
               "P(interval on the unchanged side) |"), "  |---:|---:|---:|---:|---:|"]
        L += [f"  | {g['scenario_share']} | {g['sd_of_the_estimate']} | {g['coverage']} | "
              f"{g['p_interval_at_or_above_the_changed_side']} | "
              f"{g['p_interval_at_or_below_the_unchanged_side']} |" for g in c["grid"]]
        L += ["", f"  Placed on the changed side with the stated power from a scenario share "
              f"of {c['smallest_scenario_share_placed_on_the_changed_side']}; on the "
              f"unchanged side up to {c['largest_scenario_share_placed_on_the_unchanged_side']}"
              "; not placed on either side at: "
              + ", ".join(str(x) for x in c["scenario_shares_not_placed_on_either_side"])
              + ". In that band the audit as sampled is expected to leave the decision "
              "where it is: unresolved by the audit."]
    L += ["", "## Two cells compared", "",
          ("Normal approximation, each cell at its largest sd: the smallest difference "
           "between two cells' shares found with the stated power."), "",
          "| pair | sd of the difference at most | smallest difference |", "|---|---:|---:|"]
    L += [f"| `{_cell(k)}` | {v['sd_of_the_difference_at_most']} | "
          f"{v['smallest_difference_found_with_the_stated_power']} |"
          for k, v in pw["pairs_of_cells"].items()]
    ag = pw["agreement"]
    L += ["", f"## Agreement on {ag['n_shared_items']} shared items", "",
          (f"Codes: {ag['codes']}. Every table is enumerated; the items are taken as "
          "exchangeable, which the stratified subsample is not."), "",
          "| prevalence | kappa in the scenario | mean | sd | central 95% of the statistic |",
          "|---:|---:|---:|---:|---|"]
    L += [f"| {s['prevalence_of_defensible']} | {s['kappa_in_the_scenario']} | "
          f"{s['mean_of_kappa_hat']} | {s['sd_of_kappa_hat']} | "
          f"{s['central_95_percent_of_kappa_hat'][0]} to "
          f"{s['central_95_percent_of_kappa_hat'][1]} |" for s in ag["scenarios"]]
    return "\n".join(L) + "\n"


def record_md(rec: dict) -> str:
    c = rec["counts_of_the_placeholder_pattern"]
    L = [(f"# Dry run of the adjudication, the return reading and the owner's steps "
         f"({DECISION})"), "",
         ("Generated by `scripts/fp_adjudication_design.py`; do not edit. Run by a program "
          "on placeholder codes in a temporary directory, deleted. It says nothing about "
          "any claim or arm; the counts are of the placeholder pattern."), "",
         f"Result: **{'ok' if rec['ok'] else 'NOT OK'}**. Placeholder disagreements: "
         f"{c['n_disagreements']}, across the boundary {c['n_across_the_defensible_boundary']}"
         f", on the sheet {c['n_items_on_the_sheet']}; first rater shown as x on "
         f"{c['n_first_rater_shown_as_x']} (two-sided binomial p "
         f"{c['p_two_sided_binomial_for_the_sides']}; order against the issued order, "
         f"permutation p {c['p_permutation_for_order_against_the_issued_order']}). Trail: "
         + ", ".join(c["trail_steps"]) + ".", "", "## Stages", "", "| id | what | holds |",
         "|---|---|---|"]
    L += [f"| {s['id']} | {s['what']} | {_yes(s['ok'])} |" for s in rec["stages"]]
    L += ["", "## The owner's next step along the review", "",
          "| expected | read | waits on | exit | as expected |", "|---|---|---|---:|---|"]
    L += [f"| {w['expected']} | {w['stage']} | {w['waits_on']} | {w['exit_code']} | "
          f"{_yes(w['ok'])} |" for w in rec["owner_walk"]]
    L += ["", "## A return damaged below the level of cells", "",
          "| id | what | held to | refused | under | nothing placed |", "|---|---|---|---|---|---|"]
    L += [f"| {x['id']} | {x['what']} | {x['held_to']} | {_yes(x['refused'], 'no')} | "
          f"{', '.join(x['refused_under']) or '-'} | {_yes(x['nothing_placed'])} |"
          for x in rec["byte_controls"]]
    L += ["", "## The adjudicator's file", "", "| id | what | check | as it should be |",
          "|---|---|---|---|"]
    L += [f"| {x['id']} | {x['what']} | {x['expected_check']} | {_yes(x['detected'])} |"
          for x in rec["apply_attacks"]]
    L += ["", "## Hand-arranged sheets with a truthful key", "",
          "| id | what | refused | under |", "|---|---|---|---|"]
    L += [f"| {x['id']} | {x['what']} | {_yes(x['detected'])} | "
          f"{', '.join(x['refused_under'])} |" for x in rec["randomization_controls"]]
    L += ["", "## The sealed trail", "", "| id | what | seen | expected | as expected |",
          "|---|---|---|---|---|"]
    L += [f"| {x['id']} | {x['what']} | {_yes(x['seen'], 'no')} | "
          f"{_yes(x['expected_seen'], 'no')} | {_yes(x['as_expected'])} |"
          for x in rec["chain_controls"]]
    return "\n".join(L) + "\n"


def runbook_md(nxt: dict) -> str:
    L = [f"# The owner's next step ({DECISION})", "",
         ("Generated by `scripts/fp_adjudication_design.py`; do not edit. A stage names the "
          "next step and who it waits on. It takes no step and judges nothing."), "",
         "```bash",
         f"bash {PACKET_SH}        # every offline check, then the stage: exit 0, 2 or 1",
         f"{ME} owner-next", "```", "",
         (f"As committed: stage `{nxt['stage']}`, waits on **{nxt['waits_on']}**: "
         f"{nxt['what']}. Preflight of D163: `{nxt['preflight']['verdict']}` "
         f"(`{nxt['preflight']['reason']}`)."), "",
         "| stage | waits on | what | commands |", "|---|---|---|---|"]
    ids = {"a": "<id>", "b": "<id2>", "adj": "<id3>"}
    L += [f"| {k} | {who} | {what} | " + "<br>".join(f"`{c.format(**ids)}`" for c in cmds)
          + " |" for k, (who, what, cmds) in STAGES.items()]
    L += ["", "## The adjudication sheet", "",
          ("With `adjudicate`, the open disagreements across the defensible boundary go to "
           "the adjudicator on a sheet whose order and whose sides (which rater's code is "
           "`code_x`) are functions of the lock. The adjudicator is handed the sheet and "
           "the evidence, not the key, the worksheet or the raters' files. A cell left "
           "empty stays open; the import copies and never chooses. The raters' notes are "
           "shown as written and may say who wrote them. The seed depends on the "
           "adjudicator's id, so the id is the one the owner named before the lock."), "",
          "## What the sample can show", "",
          (f"`{POWER_MD}`. Read it before deciding how many people to ask: it says where "
          "the audit as sampled is expected to leave a registered decision unmoved.")]
    return "\n".join(L) + "\n"


def readme_md(rec: dict, pw: dict) -> str:
    return "\n".join([
        f"# Design reading, blind adjudication, return reading, owner's steps ({DECISION})",
        "",
        ("Generated by `scripts/fp_adjudication_design.py`. Nobody has judged anything; this "
         "directory holds no verdict, no guess and no reviewer's file."), "",
        "| file | what |", "|---|---|",
        ("| `POWER_DESIGN.json`, `.md` | what the committed sample can show under stated "
        "scenarios; no verdict is assumed |"),
        ("| `ADJUDICATION_DRY_RUN.json`, `.md` | every tool of this directory on placeholder "
        "codes, with its controls |"),
        "| `OWNER_RUNBOOK.md` | the stages of the review, who each waits on, the commands |",
        "| `OWNER_PACKET.sh` | every offline check, then the stage; writes nothing |", "",
        (f"Dry run: {'ok' if rec['ok'] else 'NOT OK'}. Estimate when written: "
        f"`{pw['hand_audit_status_when_written']}`."), "",
        "Nothing here is a step of the protocol of D116 and the protocol hash is unchanged.",
    ]) + "\n"


def files(thresholds: dict | None = None) -> tuple[dict[str, str], dict]:
    pw, rec = power_design(thresholds), dry_run()
    return {POWER: _dump(pw), POWER_MD: power_md(pw), RECORD: _dump(rec),
            RECORD_MD: record_md(rec), RUNBOOK: runbook_md(owner_next_here()),
            PACKET_SH: PACKET_SH_TEXT.format(decision=DECISION),
            README: readme_md(rec, pw)}, rec


def leaks(texts: dict[str, str] | None = None) -> list[str]:
    """No file of this directory holds a code of the codebook, an item id or the name of an
    evidence sheet (the check of D163, on this directory)."""
    d = REPO / OUT_DIR
    if texts is None:
        texts = {f"{OUT_DIR}/{q.name}": q.read_text() for q in sorted(d.iterdir())} \
            if d.is_dir() else {}
    errs = _load("fp_execution").leaks(texts)
    return errs + [f"{rel} holds the code `undecidable`" for rel, text in texts.items()
                   if "undecidable" in text]


def verify_offline() -> list[str]:
    """Seconds, no dry run and no episode row: the committed record says ok under this
    protocol, the design reading is of the committed sample and is recomputed with the
    committed thresholds, and the pages are the renderings of the two records."""
    P = _load("fp_protocol")
    errs = []
    try:
        rec = json.loads((REPO / RECORD).read_text())
        pw = json.loads((REPO / POWER).read_text())
    except (OSError, json.JSONDecodeError):
        return ["a record of the directory is absent or not JSON"]
    if not rec.get("ok"):
        errs.append("the dry-run record does not say ok")
    if rec.get("protocol_sha256") != P.protocol_sha256():
        errs.append("the dry-run record is of another protocol hash")
    groups = (("stages", "ok"), ("owner_walk", "ok"), ("byte_controls", "as_held"),
              ("apply_attacks", "detected"), ("chain_controls", "as_expected"),
              ("randomization_controls", "detected"))
    if not all(rec.get(g) and all(x.get(k) for x in rec[g]) for g, k in groups):
        errs.append("a stage or a control of the dry-run record does not hold")
    if pw.get("inputs", {}).get(AUDIT_JSON) != _sha_file(REPO / AUDIT_JSON):
        errs.append("the design reading is of another fp_audit.json")
    else:
        th = {h: c["threshold"] for h, c in pw["contrasts"].items() if "threshold" in c}
        if _dump(power_design(th)) != (REPO / POWER).read_text():
            errs.append("the design reading is not what the committed sample gives")
    errs += leaks()
    for rel, text in ((POWER_MD, power_md(pw)), (RECORD_MD, record_md(rec)),
                      (PACKET_SH, PACKET_SH_TEXT.format(decision=DECISION)),
                      (README, readme_md(rec, pw))):
        if not (REPO / rel).is_file() or (REPO / rel).read_text() != text:
            errs.append(f"{rel} is not the rendering of the records")
    return errs


def main(argv: list[str] | None = None) -> int:
    R, C, E = _load("fp_review"), _load("check_v22_fp_verdicts"), _load("fp_execution")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("verify")
    sub.add_parser("owner-next")
    for name in ("adj-issue", "adj-audit", "adj-apply", "adj-seal", "adj-verify"):
        s = sub.add_parser(name)
        s.add_argument("--a", required=True)
        s.add_argument("--b", required=True)
        s.add_argument("--adjudicator", required=True)
        if name == "adj-issue":
            s.add_argument("--scope", choices=SCOPES, default=SCOPES[0])
        if name == "adj-apply":
            s.add_argument("--filled", type=Path, required=True)
            s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("import-check")
    s.add_argument("--archive", type=Path, required=True)
    s.add_argument("--role", required=True)
    s.add_argument("--auditor", required=True)
    s.add_argument("--sha256")
    s.add_argument("--allow-unverified-packet", action="store_true")
    a = ap.parse_args(argv)
    v, g, rc = C.VERDICTS, R.GUESS_DIR, R.RECON_DIR
    today = dt.date.today().isoformat()
    if a.cmd == "verify":
        errs = verify_offline()
        print("\n".join(errs) if errs else "fp adjudication design verify: ok")
        return 1 if errs else 0
    if a.cmd == "owner-next":
        out = owner_next_here()
        print(_dump(out), end="")
        print(f"fp owner-next: {out['stage']} (waits on {out['waits_on']})")
        return out["exit_code"]
    if a.cmd == "import-check":
        out = import_check(a.archive, a.role, a.auditor, v, g, rc, a.sha256,
                           a.allow_unverified_packet)
        print(_dump(out), end="")
        return 0 if out["would_import"] and out["destination_unchanged"] else 1
    if a.cmd and a.cmd.startswith("adj-"):
        dp = REPO / E.OWNER_DECISION
        named = json.loads(dp.read_text()).get("adjudicator_id") if dp.is_file() else None
        if a.cmd == "adj-issue":
            if named != a.adjudicator:
                raise SystemExit("not the adjudicator the owner's decision names")
            out = adj_issue(v, g, rc, a.a, a.b, a.adjudicator, a.scope, today)
        elif a.cmd == "adj-audit":
            out = adj_audit(rc, a.a, a.b, a.adjudicator)
        elif a.cmd == "adj-apply":
            out = adj_apply(v, g, rc, a.a, a.b, a.adjudicator, a.filled, today, a.dry_run,
                            named or "")
        elif a.cmd == "adj-seal":
            out = {"anchor": adj_seal(rc, a.a, a.b, a.adjudicator, today).name, "ok": True}
        else:
            errs = adj_verify(rc, a.a, a.b, a.adjudicator)
            out = {"errors": errs, "ok": not errs}
        print(_dump(out), end="")
        return 0 if out.get("ok", True) else 1
    fs, rec = files()
    leaked = leaks(fs)
    if leaked:
        print("\n".join(leaked))
        return 1
    bad = [rel for rel, text in fs.items()
           if not (REPO / rel).is_file() or (REPO / rel).read_text() != text]
    if a.check:
        for rel in bad:
            print(f"{rel}: not what scripts/fp_adjudication_design.py produces")
    else:
        for rel, text in fs.items():
            (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
            (REPO / rel).write_text(text)
        (REPO / PACKET_SH).chmod(0o755)
        bad = []
    print(f"fp adjudication design: {'ok' if rec['ok'] and not bad else 'NOT OK'}")
    return 0 if rec["ok"] and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
