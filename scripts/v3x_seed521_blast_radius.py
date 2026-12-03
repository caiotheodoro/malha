"""Seed 521: the priced blast radius of the engine-level correction (C1b of
D182) on committed rows and on the registered readings, by a row transform
that is validated where it can be and bracketed where it cannot (post hoc,
exploratory; the lane `seed521-remediation-negative-result-deepening`).

D182 counted the committed rows whose reading would move if the aggregate rule
`INV-J100-AGG` (D084) lived in the engine: scripted rows that read the engine
and agent rows whose locked pre-pass comes from it. It did not say by how much,
under which loss profile or scan noise, or whether a registered reading moves.
This script measures that without editing `src/`, without running an agent and
without writing a committed row:

  payload      the finding the amended engine adds on each world where the
               J100 break is on an aggregate row: the frozen world is built in
               memory, the four in-world scripted arms are run under the frozen
               and the amended engine, and the difference is taken
  transform    T: a committed row of such a world gains the payload; nothing
               else in the row is touched; done on copies in memory
  validation   T on a committed clean row gives the rerun under the amended
               engine (finding for finding); the locked pre-pass of the agent
               environment gains the payload and nothing else; every row T
               touches already holds the frozen engine's findings
  limit        the agent's instruction lists the locked pre-pass, so an agent
               row under the amended engine is another prompt; T cannot give
               it. The agent rows are therefore bracketed, not transformed:
               S1 leaves them as committed, S2 adds the locked finding and
               holds the agent's own findings fixed
  readings     `scripts/build_v22_registered.py analyse` on scratch copies of
               the merged file under S0 (as committed; must give the committed
               record), S1 and S2; every moved row priced under every loss
               profile and rework cost of the registered grid
  remediation  for the candidates of D182 that change worlds: how many
               committed agent episodes sit on the changed worlds of the
               registered designs. Those cannot be transformed or replayed;
               they would be new provider runs on spent seeds

Nothing is adopted. The verdict rule is in
`results/v3x_seed521/blast_radius/PROTOCOL.json`, committed before the build.

  uv run python scripts/v3x_seed521_blast_radius.py protocol
  uv run python scripts/v3x_seed521_blast_radius.py build [--check]
  uv run python scripts/v3x_seed521_blast_radius.py check    # read-only, no world

See docs/V3X_SEED521_BLAST_RADIUS.md (generated).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v3x_seed521_remediation as rem

OUT_DIR = ROOT / "results" / "v3x_seed521" / "blast_radius"
PROTOCOL = OUT_DIR / "PROTOCOL.json"
REPORT = OUT_DIR / "REPORT.json"
NOTE = ROOT / "docs" / "V3X_SEED521_BLAST_RADIUS.md"
SCHEMA = "malha-seed521-blast-radius-1"
LANE = "seed521-remediation-negative-result-deepening"

D = Decimal
J100 = rem.J100
MERGED = "results/v22/episodes_v22.jsonl"
FRONTIER = "results/v22/episodes_frontier.jsonl"
REGISTERED = "results/v22/registered_analysis.json"
CONTRASTS = "results/v22/prereg_v3_contrasts.json"
CHECKS = "results/v22/merged/INTEGRATION_CHECKS.json"
D182_REPORT = "results/v3x_seed521/remediation/REPORT.json"
DESIGNS = {"v22": "results/v22/design/confirmatory_601_660.json",
           "v22_subtle": "results/v22/design/subtle_701_730.json"}
D182_POOL = {"v22": "confirmatory_601_660", "v22_subtle": "subtle_701_730"}
SCENARIOS = {
    "S0_committed": "the merged file as committed; the anchor",
    "S1_scripted_rows_only": "every engine-reading scripted row of a moved world gains the "
                             "payload; agent rows as committed. No engine produces this "
                             "state: it is one end of a bracket",
    "S2_first_order": "S1, and every agent row of a moved world gains the payload as the "
                      "locked pre-pass finding it would be; the agent's own findings are "
                      "held as committed, which no run has shown",
}
HASHED = ["scripts/v3x_seed521_blast_radius.py", "scripts/v3x_seed521_remediation.py",
          "scripts/v3_seed521_design.py", "scripts/build_v22_registered.py",
          "scripts/build_v22_tables.py", "scripts/build_v2_tables.py",
          MERGED, FRONTIER, REGISTERED, CONTRASTS, CHECKS, D182_REPORT,
          DESIGNS["v22"], DESIGNS["v22_subtle"],
          "src/malha/engine/invariants.py", "src/malha/oracle/oracle.py",
          "src/malha/env/env.py", "src/malha/eval/arms.py", "src/malha/eval/scorer.py",
          "src/malha/eval/loss.py", "src/malha/forge/generator.py",
          "src/malha/forge/defects.py"]

CONDITIONS = {
    "T1_the_transform_gives_the_rerun_on_clean_scripted_rows": (
        "for every committed clean row of malha_rules, malha_rules_book4, ocr_rules and "
        "ocr_rules_book4 on a moved world, the frozen rerun gives the committed findings "
        "and T(row) gives the findings of the rerun under the amended engine, as multisets, "
        "with the same tp, fp, fn and neutral loss"),
    "T2_every_row_the_transform_touches_holds_the_frozen_engine_findings": (
        "each engine-reading scripted row and each agent row of a moved world, in every "
        "file and under every scan noise, already carries every finding the frozen "
        "malha_rules arm gives on that world (class, record, key), and its defect list is "
        "the built world's"),
    "T3_the_locked_pre_pass_gains_the_payload_and_nothing_else": (
        "for each pre-pass rule set of a committed agent row, the baseline of "
        "AuditoriaEnvV2.reset() under the amended engine is the frozen baseline plus the "
        "payload"),
    "T4_the_agent_reads_the_same_instruction": (
        "the instruction text reset() returns is byte-equal under both engines, for each "
        "such rule set and moved world. Expected false from reading env.py: the "
        "instruction lists the baseline"),
    "T5_not_a_reading_amended_after_the_failure": (
        "NOT MEASURED, a prior decision (D056, D110; H5 of D182): false for any engine "
        "that is not the frozen one"),
}
READINGS = {
    "R1_registered_verdicts_unchanged": "verdict and evidential_status of H1..H5 under the "
                                        "scenario equal the committed ones",
    "R2_registered_decisions_unchanged": "decision_primary, decision_strict_cap3, "
                                         "decision_bca, the Holm rejection, the companion "
                                         "condition and every decision of the profile x "
                                         "rework grid equal the committed ones",
    "R3_registered_numbers_unchanged": "point, ci95 and perm_p of the primary contrast and "
                                       "of the companion equal the committed ones",
}


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def _rows(rel: str) -> list[tuple[int, dict]]:
    out = []
    for i, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append((i, r))
    return out


def _canon(findings: list[dict]) -> list[str]:
    return sorted(json.dumps(f, sort_keys=True, default=str) for f in findings)


def _sig(f: dict) -> list[tuple]:
    return [(f.get("defect_class"), c.get("record"), c.get("key") or "")
            for c in f.get("citations", [])]


# --------------------------------------------------------------------------
# the transform
# --------------------------------------------------------------------------
def family(row: dict) -> str:
    return rem._arm_family(row)


def transform(row: dict, payload: dict, scenario: str) -> dict:
    """T. Returns the row itself when the scenario leaves it alone, else a
    copy with the payload of its world appended to `findings`."""
    if scenario == "S0_committed" or "error" in row:
        return row
    add = payload.get(str(row.get("seed")))
    fam = family(row)
    if add is None or fam == "engine_blind" or (
            fam == "agent" and scenario != "S2_first_order"):
        return row
    if not any(x.get("defect_class") == J100 for x in row.get("defects", [])):
        return row
    out = copy.deepcopy(row)
    out["findings"] = list(out.get("findings") or []) + [copy.deepcopy(add)]
    return out


def price(row: dict) -> dict:
    """tp, fp, fn and the loss under every profile and rework of the
    registered grid, by the scoring path of the registered analysis."""
    B = _load("build_v2_tables")
    out = {}
    for p in B.PROFILES:
        for rw in B.REWORKS:
            loss, s = B._score_row(row, p, rw)
            out[f"{p}_r{rw}"] = str(loss)
            out["counts"] = [s["tp"], s["fp"], s["fn"]]
    return out


# --------------------------------------------------------------------------
# worlds: payload and validation
# --------------------------------------------------------------------------
def moved_worlds() -> dict[int, dict]:
    """Design worlds of the registered pools whose J100 break is on an
    aggregate row, read from the committed defect lists and the frozen chart."""
    kinds = rem._kinds(rem.build(rem.FOCUS, None, "overt", "G0_frozen"))
    design = {}
    for pool, rel in DESIGNS.items():
        for w in json.loads((ROOT / rel).read_text())["worlds"]:
            design[w["seed"]] = (pool, w)
    out = {}
    for _i, r in _rows(MERGED):
        if r.get("seed") in design and r["seed"] not in out:
            for x in r.get("defects", []):
                if x["defect_class"] == J100 and kinds.get(x["params"]["cod_agl"]) == "S":
                    pool, w = design[r["seed"]]
                    out[r["seed"]] = {"pool": pool, "cod_agl": x["params"]["cod_agl"],
                                      "classes": w["defect_classes"],
                                      "profile": w["lexical_profile"]}
    return dict(sorted(out.items()))


def world_reading(seed: int, spec: dict, prepasses: list[str]) -> dict:
    """One moved world, clean scans: the arms and the environment's reset under
    both engines."""
    from malha.env.env import AuditoriaEnvV2
    from malha.eval.arms import run_arm
    from malha.forge.generator import emit
    world = rem.build(seed, spec["classes"], spec["profile"], "G0_frozen")
    with tempfile.TemporaryDirectory(prefix="malha-seed521-blast-") as td:
        d = Path(td) / "w"
        emit(world, d, scan_noise="clean")
        man = json.loads((d / "world.json").read_text())
        defects = json.loads((d / "defects.json").read_text())

        def run() -> dict:
            arms = {a: [f.model_dump() for f in run_arm(a, d).findings]
                    for a in rem.ENGINE_ARMS}
            envs = {}
            for pp in prepasses:
                env = AuditoriaEnvV2(d, arm="probe", prepass=pp)
                obs = env.reset()
                envs[pp] = {"instruction": obs["instruction"],
                            "result": [f.model_dump() for f in env.result().findings]}
            return {"arms": arms, "envs": envs}
        frozen = run()
        with rem.agg_in_engine():
            amended = run()
    added = {}
    for a in rem.ENGINE_ARMS:
        fz, am = Counter(_canon(frozen["arms"][a])), Counter(_canon(amended["arms"][a]))
        added[a] = {"added": sorted((am - fz).elements()),
                    "removed": sorted((fz - am).elements())}
    payloads = {json.dumps(v, sort_keys=True) for v in added.values()}
    one = len(payloads) == 1 and len(added[rem.ENGINE_ARMS[0]]["added"]) == 1 \
        and not added[rem.ENGINE_ARMS[0]]["removed"]
    envs = {}
    for pp in prepasses:
        fz, am = frozen["envs"][pp], amended["envs"][pp]
        cf, ca = Counter(_canon(fz["result"])), Counter(_canon(am["result"]))
        lf, la = fz["instruction"].splitlines(), am["instruction"].splitlines()
        envs[pp] = {
            "baseline_findings_frozen": len(fz["result"]),
            "baseline_added": sorted((ca - cf).elements()),
            "baseline_removed": sorted((cf - ca).elements()),
            "instruction_is_byte_equal": fz["instruction"] == am["instruction"],
            "instruction_lines_added": sorted((Counter(la) - Counter(lf)).elements()),
            "instruction_lines_removed": sorted((Counter(lf) - Counter(la)).elements()),
            "instruction_sha256": {
                "frozen": hashlib.sha256(fz["instruction"].encode()).hexdigest(),
                "amended": hashlib.sha256(am["instruction"].encode()).hexdigest()},
        }
    return {
        "seed": seed, "pool": spec["pool"], "cod_agl": spec["cod_agl"],
        "signature": man["signature"], "receita_bruta": man["truth_fields"]["receita_bruta"],
        "defects": json.loads(json.dumps(defects, default=str)),
        "payload_is_one_finding_and_the_same_for_every_arm": one,
        "payload": json.loads(added[rem.ENGINE_ARMS[0]]["added"][0]) if one else None,
        "added_by_arm": added,
        "arms_frozen": frozen["arms"], "arms_amended": amended["arms"],
        "frozen_engine_signatures": sorted({s for f in frozen["arms"]["malha_rules"]
                                            for s in _sig(f)}),
        "envs": envs,
    }


def _score(defects, findings, receita) -> list:
    from malha.eval.scorer import score
    s = score(defects, findings, D(str(receita)), "neutral")
    return [s["tp"], s["fp"], s["fn"], s["expected_loss_brl"]]


def validate_clean(worlds: dict, payload: dict) -> dict:
    """T1. Committed clean rows of the in-world scripted arms, against both reruns."""
    rows, bad_anchor, bad_t = 0, [], []
    for i, r in _rows(MERGED):
        w = worlds.get(str(r.get("seed")))
        if w is None or r.get("scan_noise") != "clean" or r.get("arm") not in rem.ENGINE_ARMS:
            continue
        rows += 1
        if _canon(r["findings"]) != _canon(w["arms_frozen"][r["arm"]]) \
                or r["world_signature"] != w["signature"]:
            bad_anchor.append([i, r["seed"], r["arm"]])
        t = transform(r, payload, "S1_scripted_rows_only")
        rerun = w["arms_amended"][r["arm"]]
        if t is r or _canon(t["findings"]) != _canon(rerun) or \
                _score(r["defects"], t["findings"], r["receita_bruta"]) != \
                _score(w["defects"], rerun, w["receita_bruta"]):
            bad_t.append([i, r["seed"], r["arm"]])
    return {"committed_clean_rows": rows,
            "frozen_rerun_gives_the_committed_row": rows - len(bad_anchor),
            "transform_gives_the_amended_rerun": rows - len(bad_t),
            "anchor_failures": bad_anchor, "transform_failures": bad_t}


# --------------------------------------------------------------------------
# committed rows: census and prices
# --------------------------------------------------------------------------
def priced_census(worlds: dict, payload: dict) -> dict:
    """Every committed .jsonl row under results/ on a moved world: what T does
    to it under S2 (the widest scenario) and what that costs."""
    B = _load("build_v2_tables")
    keys = [f"{p}_r{rw}" for p in B.PROFILES for rw in B.REWORKS]
    rows, files = [], 0
    for path in sorted((ROOT / "results").rglob("*.jsonl")):
        rel = path.relative_to(ROOT).as_posix()
        if "/generated/" in rel or "/v3x_seed521/" in rel:
            continue
        hit = False
        for i, r in _rows(rel):
            w = worlds.get(str(r.get("seed")))
            if w is None or not isinstance(r.get("defects"), list) \
                    or not isinstance(r.get("findings"), list) or "receita_bruta" not in r:
                continue
            if not any(x.get("defect_class") == J100
                       and x.get("params", {}).get("cod_agl") == w["cod_agl"]
                       for x in r["defects"]):
                continue
            hit = True
            fam = family(r)
            have = {s for f in r["findings"] for s in _sig(f)}
            t = transform(r, payload, "S2_first_order")
            before, after = price(r), price(t)
            rows.append({
                "file": rel, "line": i, "seed": r["seed"], "arm": r.get("arm"),
                "noise": r.get("scan_noise", r.get("noise")), "family": fam,
                "prepass": r.get("prepass"),
                "touched": t is not r,
                "defects_are_the_built_world_s": json.loads(
                    json.dumps(r["defects"], default=str)) == w["defects"],
                "holds_the_frozen_engine_findings": all(
                    tuple(s) in have for s in w["frozen_engine_signatures"]),
                "already_cites_the_broken_row": (J100, "J100", w["cod_agl"]) in have,
                "counts_before": before["counts"], "counts_after": after["counts"],
                "loss_before": {k: before[k] for k in keys},
                "loss_delta": {k: str(D(after[k]) - D(before[k])) for k in keys},
            })
        files += hit
    touched = [r for r in rows if r["touched"]]

    def total(sel: list[dict]) -> dict:
        return {"rows": len(sel),
                "rows_whose_counts_move": sum(r["counts_before"] != r["counts_after"]
                                              for r in sel),
                "loss_delta_sum": {k: str(sum((D(r["loss_delta"][k]) for r in sel), D(0)))
                                   for k in keys}}
    by = {}
    for r in touched:
        by.setdefault((r["file"], r["family"], r["noise"] or ""), []).append(r)
    merged = [r for r in touched if r["file"] == MERGED]
    cells = {}
    for r in merged:
        cells.setdefault((r["arm"], r["noise"]), []).append(r)
    return {
        "files_with_a_row_on_a_moved_world": files,
        "rows_on_a_moved_world": len(rows),
        "by_family": dict(sorted(Counter(r["family"] for r in rows).items())),
        "rows_the_transform_touches": len(touched),
        "touched_by_family": dict(sorted(Counter(r["family"] for r in touched).items())),
        "touched_rows_whose_defects_are_not_the_built_world_s": [
            [r["file"], r["line"]] for r in touched if not r["defects_are_the_built_world_s"]],
        "touched_rows_that_do_not_hold_the_frozen_engine_findings": [
            [r["file"], r["line"]] for r in touched
            if not r["holds_the_frozen_engine_findings"]],
        "touched_rows_that_already_cite_the_broken_row": [
            [r["file"], r["line"]] for r in touched if r["already_cites_the_broken_row"]],
        "prepass_rule_sets_of_the_agent_rows": sorted({r["prepass"] for r in touched
                                                       if r["family"] == "agent"
                                                       and r["prepass"]}),
        "price_keys": keys,
        "total_by_family": {f: total([r for r in touched if r["family"] == f])
                            for f in sorted({r["family"] for r in touched})},
        "by_file_family_noise": [{"file": f, "family": fam, "noise": nz, **total(sel)}
                                 for (f, fam, nz), sel in sorted(by.items())],
        "merged_file_cells": [
            {"arm": a, "noise": nz, "family": sel[0]["family"], "worlds_moved": len(sel),
             "loss_delta_sum": total(sel)["loss_delta_sum"]}
            for (a, nz), sel in sorted(cells.items())],
        "rows": rows,
    }


# --------------------------------------------------------------------------
# the registered analysis under each scenario
# --------------------------------------------------------------------------
def _hyp_view(e: dict) -> dict:
    c = e["primary"]
    comp = e.get("companion")
    return {
        "verdict": e["verdict"], "evidential_status": e["evidential_status"],
        "decisions": {
            "primary": e["decision_primary"], "strict_cap3": e["decision_strict_cap3"],
            "bca": e["decision_bca"],
            "holm_rejects": (e.get("holm") or {}).get("rejects_at_0.05"),
            "companion_holds": comp["holds"] if comp else None,
            "grid": {k: v["decision"] for k, v in sorted(e.get("grid", {}).items())}},
        "numbers": {
            "point": c.get("point"), "ci95": c.get("ci95"), "perm_p": c.get("perm_p"),
            "n_worlds": c.get("n_worlds"),
            "companion_point": comp["contrast"].get("point") if comp else None,
            "companion_ci95": comp["contrast"].get("ci95") if comp else None},
        "excluding_oracle_failed_worlds": e.get("excluding_oracle_failed_worlds"),
    }


def registered_under(payload: dict) -> dict:
    REG = _load("build_v22_registered")
    committed = json.loads((ROOT / REGISTERED).read_text())
    src = _rows(MERGED)
    out = {}
    import os
    here = os.getcwd()
    os.chdir(ROOT)          # the analysis reads its guard files by relative path
    try:
        for sc in SCENARIOS:
            with tempfile.TemporaryDirectory(prefix="malha-seed521-blast-") as td:
                p = Path(td) / "episodes.jsonl"
                moved = 0
                with p.open("w") as fh:
                    for _i, r in src:
                        t = transform(r, payload, sc)
                        moved += t is not r
                        fh.write(json.dumps(t) + "\n")
                res = REG.analyse(p, Path(CONTRASTS), Path(CHECKS))
            res = json.loads(json.dumps(res, default=str))
            out[sc] = {"rows_moved_in_the_merged_file": moved,
                       "hypotheses": {h: _hyp_view(e) for h, e in res["hypotheses"].items()}}
            if sc == "S0_committed":
                out[sc]["hypotheses_equal_the_committed_record"] = (
                    res["hypotheses"] == committed["hypotheses"]
                    and res["guards"] == committed["guards"])
    finally:
        os.chdir(here)
    base = out["S0_committed"]["hypotheses"]
    for sc in SCENARIOS:
        hy = out[sc]["hypotheses"]
        out[sc]["readings"] = {
            "R1_registered_verdicts_unchanged": all(
                hy[h]["verdict"] == base[h]["verdict"]
                and hy[h]["evidential_status"] == base[h]["evidential_status"] for h in hy),
            "R2_registered_decisions_unchanged": all(
                hy[h]["decisions"] == base[h]["decisions"] for h in hy),
            "R3_registered_numbers_unchanged": all(
                hy[h]["numbers"] == base[h]["numbers"] for h in hy),
        }
        out[sc]["hypotheses_whose_numbers_move"] = sorted(
            h for h in hy if hy[h]["numbers"] != base[h]["numbers"])
        out[sc]["hypotheses_whose_decisions_move"] = sorted(
            h for h in hy if hy[h]["decisions"] != base[h]["decisions"]
            or hy[h]["verdict"] != base[h]["verdict"])
    return out


# --------------------------------------------------------------------------
# candidates that change worlds: what could not be replayed
# --------------------------------------------------------------------------
def remediation_cost() -> dict:
    d182 = json.loads((ROOT / D182_REPORT).read_text())
    reg = json.loads((ROOT / CONTRASTS).read_text())
    rows = [r for rel in (MERGED, FRONTIER) for _i, r in _rows(rel) if "error" not in r]
    out = {}
    for name, c in d182["candidates"].items():
        changed = {pool: set(c["pools"][D182_POOL[pool]]["seeds_that_differ"])
                   for pool in DESIGNS}
        on = [r for r in rows if r.get("seed") in changed.get(r.get("pool"), ())]
        cells = {}
        for spec in reg["contrasts"]:
            pools = [(spec["pool"], spec["noise"])] + (
                [(spec["companion"]["pool"], spec["companion"]["noise"])]
                if spec.get("companion") else [])
            cells[spec["hypothesis"]] = [
                {"pool": pool, "noise": nz, "arm": arm,
                 "family": "agent" if "+" in arm else "scripted",
                 "worlds_on_changed_seeds": len({
                     r["seed"] for r in on if r["pool"] == pool and r["arm"] == arm
                     and r.get("scan_noise", r.get("noise")) == nz})}
                for pool, nz in pools for arm in (spec["a"], spec["b"])]
        out[name] = {
            "registered_worlds_changed": {p: len(s) for p, s in changed.items()},
            "committed_rows_on_changed_worlds": dict(sorted(
                Counter(family(r) for r in on).items())),
            "agent_episodes_that_would_be_new_provider_runs": sum(
                family(r) == "agent" for r in on),
            "registered_cells": cells,
            "hypotheses_with_an_agent_cell_on_a_changed_world": sorted(
                h for h, cs in cells.items()
                if any(x["family"] == "agent" and x["worlds_on_changed_seeds"] for x in cs)),
        }
    return out


# --------------------------------------------------------------------------
# the rule
# --------------------------------------------------------------------------
def decide(cond: dict, readings: dict) -> dict:
    """The rule of PROTOCOL.json, as code."""
    measured = [k for k in cond if not k.startswith("T5_")]
    return {
        "row_transform": "honest_retroactive_row_transform" if all(cond.values())
        else "not_a_retroactive_fix",
        "conditions_measured_that_hold": sorted(k for k in measured if cond[k]),
        "conditions_measured_that_fail": sorted(k for k in measured if not cond[k]),
        "negative_result_stands": not all(cond.values()),
        "registered_readings": {
            sc: ("no_registered_reading_moves" if all(r.values())
                 else "decisions_hold_numbers_move"
                 if r["R1_registered_verdicts_unchanged"]
                 and r["R2_registered_decisions_unchanged"]
                 else "a_registered_decision_moves")
            for sc, r in readings.items()},
    }


def protocol_doc() -> dict:
    return {
        "_schema": SCHEMA + "-protocol", "lane": LANE,
        "_note": ("Written and committed before the build. Post hoc and exploratory: the "
                  "failure, its causes and the candidates were known (D054, D056, D059, "
                  "D069, D084, D110, D182)."),
        "known_when_written": (
            "D182: which committed rows carry a J100 break on an aggregate row (seeds 635 "
            "and 647 of the confirmatory design), their count by file and family, and that "
            "the four in-world scripted arms move on those clean worlds under the amended "
            "engine. Read before this file: src/malha/env/env.py (the locked baseline is "
            "part of the episode result and is listed in the instruction, so T3 was "
            "expected to hold and T4 to fail), the tp, fp and fn of the eight committed "
            "agent rows of those seeds in the merged file, and one run of "
            "scripts/build_v22_registered.py on the committed file into a scratch path, to "
            "time it; its output was byte-equal to the committed record. Not known: the "
            "payload, any loss delta, any reading of the registered analysis on a "
            "transformed file, the counts of agent episodes on the worlds the other "
            "candidates change."),
        "scenarios": SCENARIOS,
        "conditions": CONDITIONS, "readings": READINGS,
        "rule": {
            "row_transform": (
                "honest_retroactive_row_transform if T1..T5 all hold, else "
                "not_a_retroactive_fix. T5 is a prior decision and is false, and T4 was "
                "expected to fail, so this verdict was foreseeable; what could have gone "
                "either way is T1, T2, T3, every price, and R1..R3 under S1 and S2"),
            "registered_readings": (
                "per scenario: no_registered_reading_moves if R1, R2 and R3 hold; "
                "decisions_hold_numbers_move if R1 and R2 hold; else "
                "a_registered_decision_moves. Whatever the reading, the committed record "
                "stays the registered one: guard 6.1 failed on the confirmatory pool "
                "(D054) and a scenario does not pass it"),
            "anchor": ("the build refuses to write a report unless S0 gives the hypotheses "
                       "and guards of the committed registered record"),
            "overall": "negative_result_stands unless the row transform verdict is honest",
        },
        "not_decided_here": "adoption of anything; no option of the owner's package (D162, "
                            "D174) is chosen or added; no committed row is rewritten",
        "sha256": {p: _sha(p) for p in HASHED},
    }


def protocol_in_head() -> bool:
    rel = PROTOCOL.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True,
                       check=False)
    return r.returncode == 0 and PROTOCOL.exists() and r.stdout == PROTOCOL.read_bytes()


# --------------------------------------------------------------------------
# the report
# --------------------------------------------------------------------------
def conditions_of(worlds: dict, clean: dict, cen: dict) -> dict:
    pps = cen["prepass_rule_sets_of_the_agent_rows"]
    envs = [w["envs"][pp] for w in worlds.values() for pp in pps]
    return {
        "T1_the_transform_gives_the_rerun_on_clean_scripted_rows": (
            clean["committed_clean_rows"] > 0
            and clean["frozen_rerun_gives_the_committed_row"] == clean["committed_clean_rows"]
            and clean["transform_gives_the_amended_rerun"] == clean["committed_clean_rows"]),
        "T2_every_row_the_transform_touches_holds_the_frozen_engine_findings": (
            cen["rows_the_transform_touches"] > 0
            and not cen["touched_rows_that_do_not_hold_the_frozen_engine_findings"]
            and not cen["touched_rows_whose_defects_are_not_the_built_world_s"]),
        "T3_the_locked_pre_pass_gains_the_payload_and_nothing_else": bool(envs) and all(
            w["payload"] is not None
            and [json.loads(x) for x in w["envs"][pp]["baseline_added"]] == [w["payload"]]
            and not w["envs"][pp]["baseline_removed"]
            for w in worlds.values() for pp in pps),
        "T4_the_agent_reads_the_same_instruction": bool(envs) and all(
            e["instruction_is_byte_equal"] for e in envs),
        "T5_not_a_reading_amended_after_the_failure": False,
    }


def build_report() -> dict:
    specs = moved_worlds()
    agent_pps = sorted({r.get("prepass") for rel in (MERGED,) for _i, r in _rows(rel)
                        if r.get("seed") in specs and family(r) == "agent"
                        and r.get("prepass")})
    from malha.env.env import PREPASS_RULESETS
    worlds = {str(s): world_reading(s, spec, list(PREPASS_RULESETS))
              for s, spec in specs.items()}
    if not all(w["payload_is_one_finding_and_the_same_for_every_arm"]
               for w in worlds.values()):
        raise SystemExit("blast radius: the payload is not one finding per world; "
                         f"{ {s: w['added_by_arm'] for s, w in worlds.items()} }")
    payload = {s: w["payload"] for s, w in worlds.items()}
    clean = validate_clean(worlds, payload)
    cen = priced_census(worlds, payload)
    reg = registered_under(payload)
    if not reg["S0_committed"]["hypotheses_equal_the_committed_record"]:
        raise SystemExit("blast radius: S0 does not give the committed registered record; "
                         "no report is written")
    cond = conditions_of(worlds, clean, cen)
    readings = {sc: reg[sc]["readings"] for sc in SCENARIOS if sc != "S0_committed"}
    d182 = json.loads((ROOT / D182_REPORT).read_text())["committed_rows_census"]
    proto = json.loads(PROTOCOL.read_text())
    for w in worlds.values():      # the reruns are compared above; the report keeps counts
        w["arm_findings"] = {a: [len(w["arms_frozen"][a]), len(w["arms_amended"][a])]
                             for a in rem.ENGINE_ARMS}
        del w["arms_frozen"], w["arms_amended"], w["defects"]
    return {
        "_schema": SCHEMA, "lane": LANE,
        "_note": ("Post hoc, exploratory. The engine was amended in memory and restored; "
                  "clean scans only for the worlds built; no agent was run; every "
                  "transformed row is a copy in memory or in a scratch file. Nothing is "
                  "adopted, no committed row is rescored and the committed registered "
                  "record is not rewritten."),
        "protocol": {"file": PROTOCOL.relative_to(ROOT).as_posix(),
                     "sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
                     "hashed_files_changed_since_the_protocol": sorted(
                         p for p, h in proto["sha256"].items() if _sha(p) != h)},
        "moved_worlds": worlds,
        "payload": payload,
        "prepass_rule_sets_of_the_agent_rows_in_the_merged_file": agent_pps,
        "clean_validation": clean,
        "committed_rows": cen,
        "agrees_with_the_census_of_d182": {
            "rows_on_a_moved_world": [cen["rows_on_a_moved_world"],
                                      d182["rows_with_a_j100_break_on_an_aggregate"]],
            "by_family": [cen["by_family"], d182["by_family"]],
            "holds": cen["rows_on_a_moved_world"]
            == d182["rows_with_a_j100_break_on_an_aggregate"]
            and cen["by_family"] == d182["by_family"]},
        "registered_analysis": reg,
        "world_changing_candidates": remediation_cost(),
        "conditions": cond,
        "verdict": decide(cond, readings),
        "not_measured": [
            ("an agent under the amended engine: its instruction differs "
             "(`moved_worlds.*.envs.*.instruction_lines_added`), so its own findings on "
             "those worlds are unknown; S1 and S2 bracket the locked finding only"),
            ("the scripted arms that read an external OCR cache, and any arm under "
             "mild_scan or noisy_scan, were not rerun: their rows are transformed, and T2 "
             "is the check that they hold the engine's findings; the books do not depend "
             "on the scan noise (src/malha/forge/generator.py `emit`)"),
            "results/v22/analysis.json, the tables and the paper: not rebuilt on a scenario",
            ("the legacy gen 2.0 world of seed 521, the ledger change and the J150 rule of "
             "the composed draft (D099, D121): as in D182"),
            "any candidate applied under src/: none was",
        ],
    }


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------
def _yn(b) -> str:
    return "yes" if b else "no"


def _f(x) -> str:
    return "n/a" if x is None else f"{float(x):+.2f}"


def _ci(ci) -> str:
    return "n/a" if not ci else f"[{_f(ci[0])}, {_f(ci[1])}]"


def render(doc: dict) -> str:
    v, cen, reg = doc["verdict"], doc["committed_rows"], doc["registered_analysis"]
    keys = cen["price_keys"]
    L = [
        ("# Seed 521: the priced blast radius of the engine-level correction "
        "(post hoc, exploratory)"),
        "",
        ("Generated by `scripts/v3x_seed521_blast_radius.py build` from "
         "`results/v3x_seed521/blast_radius/REPORT.json`; do not edit. The rule is "
         "`results/v3x_seed521/blast_radius/PROTOCOL.json`, committed before the build. "
         "Nothing under `src/` changed, no agent was run, no committed row was rewritten "
         "and nothing is adopted. Amounts are BRL of expected loss; a negative delta is a "
         "lower loss under the amended engine."),
        "",
        "## 1. Verdict by the rule",
        "",
        f"- the row transform: {v['row_transform']}",
        f"- the negative result stands: {_yn(v['negative_result_stands'])}",
        ("- measured conditions that hold: "
         f"{', '.join(v['conditions_measured_that_hold']) or 'none'}"),
        ("- measured conditions that fail: "
         f"{', '.join(v['conditions_measured_that_fail']) or 'none'}"),
    ]
    L += [f"- registered readings under `{sc}`: {r}"
          for sc, r in v["registered_readings"].items()]
    L += ["", "Conditions:", ""]
    L += [f"- `{k}` ({_yn(doc['conditions'][k])}): {t}" for k, t in CONDITIONS.items()]
    L += ["", "Scenarios:", ""]
    L += [f"- `{k}`: {t}" for k, t in SCENARIOS.items()]
    L += [
        "",
        "## 2. The moved worlds and the payload",
        "",
        ("| Seed | Pool | Broken J100 row | Finding the amended engine adds | Same for every "
        "in-world scripted arm |"),
        "|---|---|---|---|---|",
    ]
    for s, w in doc["moved_worlds"].items():
        p = w["payload"]
        L.append(f"| {s} | {w['pool']} | {w['cod_agl']} | `{p['defect_class']}` citing "
                 f"{p['citations'][0]['record']} `{p['citations'][0]['key']}` | "
                 f"{_yn(w['payload_is_one_finding_and_the_same_for_every_arm'])} |")
    c = doc["clean_validation"]
    L += [
        "",
        (f"- committed clean rows of the four in-world scripted arms on these worlds: "
        f"{c['committed_clean_rows']}; the frozen rerun gives the committed row: "
        f"{c['frozen_rerun_gives_the_committed_row']}; the transform gives the rerun under "
        f"the amended engine: {c['transform_gives_the_amended_rerun']}"),
        "",
        "## 3. What an agent would read",
        "",
        ("| Seed | Pre-pass rule set | Locked findings, frozen | Added | Removed | Instruction "
        "byte-equal | Instruction lines added |"),
        "|---|---|---|---|---|---|---|",
    ]
    for s, w in doc["moved_worlds"].items():
        for pp, e in w["envs"].items():
            L.append(f"| {s} | {pp} | {e['baseline_findings_frozen']} | "
                     f"{len(e['baseline_added'])} | {len(e['baseline_removed'])} | "
                     f"{_yn(e['instruction_is_byte_equal'])} | "
                     f"{len(e['instruction_lines_added'])} |")
    L += [
        "",
        ("An agent episode under the amended engine starts from another instruction. The "
         "transform cannot give that episode; `S2_first_order` adds the locked finding and "
         "holds everything the agent did as committed."),
        "",
        "## 4. Committed rows, priced",
        "",
        (f"- files with a row on a moved world: {cen['files_with_a_row_on_a_moved_world']}; "
        f"rows: {cen['rows_on_a_moved_world']} ({json.dumps(cen['by_family'])}); agrees "
        f"with the census of D182: {_yn(doc['agrees_with_the_census_of_d182']['holds'])}"),
        (f"- rows the transform touches: {cen['rows_the_transform_touches']} "
        f"({json.dumps(cen['touched_by_family'])})"),
        ("- touched rows that do not hold the frozen engine's findings: "
         f"{len(cen['touched_rows_that_do_not_hold_the_frozen_engine_findings'])}; whose "
         "defect list is not the built world's: "
         f"{len(cen['touched_rows_whose_defects_are_not_the_built_world_s'])}; that already "
         "cite the broken row: "
         f"{len(cen['touched_rows_that_already_cite_the_broken_row'])}"),
        "",
        ("Sum of the loss deltas over the touched rows, by family (shard files repeat rows "
        "of the merged files, so these sums are over files, not over episodes):"),
        "",
        "| Family | Rows | Rows whose tp, fp or fn move | " + " | ".join(keys) + " |",
        "|---|---|---|" + "---|" * len(keys),
    ]
    for fam, t in cen["total_by_family"].items():
        L.append(f"| {fam} | {t['rows']} | {t['rows_whose_counts_move']} | "
                 + " | ".join(t["loss_delta_sum"][k] for k in keys) + " |")
    L += [
        "",
        (f"Cells of `{MERGED}` (one row per world and cell; divide by the worlds of the "
        "pool for the move of a cell mean):"),
        "",
        "| Arm | Noise | Family | Worlds moved | " + " | ".join(keys) + " |",
        "|---|---|---|---|" + "---|" * len(keys),
    ]
    for x in cen["merged_file_cells"]:
        L.append(f"| `{x['arm']}` | {x['noise']} | {x['family']} | {x['worlds_moved']} | "
                 + " | ".join(x["loss_delta_sum"][k] for k in keys) + " |")
    L += [
        "",
        "By file:",
        "",
        "| File | Family | Noise | Rows | neutral_r250 delta, summed |",
        "|---|---|---|---|---|",
    ]
    for x in cen["by_file_family_noise"]:
        L.append(f"| `{x['file']}` | {x['family']} | {x['noise'] or 'n/a'} | {x['rows']} | "
                 f"{x['loss_delta_sum'].get('neutral_r250', 'n/a')} |")
    L += [
        "",
        "## 5. The registered analysis under each scenario",
        "",
        ("`scripts/build_v22_registered.py analyse` on a scratch copy of the merged file. "
         "`S0_committed` gives the committed record: "
         f"{_yn(reg['S0_committed']['hypotheses_equal_the_committed_record'])}. The "
         "committed record stays the registered one; guard 6.1 failed on the confirmatory "
         "pool (D054) and no scenario passes it."),
        "",
        ("| Hypothesis | Scenario | Rows moved | Verdict | Status | Point | CI 95% | perm p | "
        "Companion point | Decisions equal S0 | Numbers equal S0 |"),
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    base = reg["S0_committed"]["hypotheses"]
    for h in base:
        for sc in SCENARIOS:
            e = reg[sc]["hypotheses"][h]
            n = e["numbers"]
            p = "n/a" if n["perm_p"] is None else f"{n['perm_p']:.4f}"
            L.append(
                f"| {h} | `{sc}` | {reg[sc]['rows_moved_in_the_merged_file']} | "
                f"{e['verdict']} | {e['evidential_status']} | {_f(n['point'])} | "
                f"{_ci(n['ci95'])} | {p} | {_f(n['companion_point'])} | "
                f"{_yn(e['decisions'] == base[h]['decisions'] and e['verdict'] == base[h]['verdict'])} | "
                f"{_yn(e['numbers'] == base[h]['numbers'])} |")
    L += ["", "Decisions that differ from `S0_committed` (the verdict is in the table):", ""]
    moved = [f"- {h}, `{sc}`: `{k}` {json.dumps(base[h]['decisions'][k])} -> "
             f"{json.dumps(reg[sc]['hypotheses'][h]['decisions'][k])}"
             for h in base for sc in SCENARIOS for k in base[h]["decisions"]
             if reg[sc]["hypotheses"][h]["decisions"][k] != base[h]["decisions"][k]]
    L += moved or ["- none"]
    L += ["", ("The committed record's own reading without the worlds where the guard "
          "failed (`excluding_oracle_failed_worlds`, post hoc, D054), for comparison:"), "",
          "| Hypothesis | Seeds excluded | Point | CI 95% | Decision |", "|---|---|---|---|---|"]
    for h, e in base.items():
        x = e["excluding_oracle_failed_worlds"]
        if x:
            L.append(f"| {h} | {', '.join(map(str, x['excluded_seeds']))} | "
                     f"{_f(x['point'])} | {_ci(x['ci95'])} | {x['decision']} |")
    L += [
        "",
        "## 6. The candidates that change worlds: what could not be replayed",
        "",
        ("For each candidate of D182, the committed rows of the two merged files on the "
         "registered worlds it changes. A scripted row can be rebuilt by a program; an "
         "agent row cannot: it would be a new provider run on a spent seed."),
        "",
        ("| Candidate | Worlds changed (601-660 / 701-730) | Scripted rows, engine-reading | "
        "Scripted rows, engine-blind | Agent episodes | Hypotheses with an agent cell on a "
        "changed world |"),
        "|---|---|---|---|---|---|",
    ]
    for k, x in doc["world_changing_candidates"].items():
        r = x["committed_rows_on_changed_worlds"]
        L.append(f"| `{k}` | {x['registered_worlds_changed']['v22']} / "
                 f"{x['registered_worlds_changed']['v22_subtle']} | "
                 f"{r.get('engine_reading', 0)} | {r.get('engine_blind', 0)} | "
                 f"{x['agent_episodes_that_would_be_new_provider_runs']} | "
                 f"{', '.join(x['hypotheses_with_an_agent_cell_on_a_changed_world']) or 'none'} |")
    L += ["", "## 7. Not measured", ""]
    L += [f"- {x}" for x in doc["not_measured"]]
    ch = doc["protocol"]["hashed_files_changed_since_the_protocol"]
    L += ["", f"Files hashed by the protocol that changed since: {', '.join(ch) or 'none'}", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------
# check (read-only, no world is built)
# --------------------------------------------------------------------------
def check() -> list[str]:
    bad = []
    if not REPORT.exists() or not PROTOCOL.exists():
        return ["the report or its protocol is missing"]
    doc, proto = json.loads(REPORT.read_text()), json.loads(PROTOCOL.read_text())
    if doc["protocol"]["sha256"] != hashlib.sha256(PROTOCOL.read_bytes()).hexdigest():
        bad.append("the report names another protocol than the one on disk")
    rule = {k: v for k, v in protocol_doc().items() if k != "sha256"}
    if rule != {k: v for k, v in proto.items() if k != "sha256"}:
        bad.append("the protocol on disk is not the rule this script states")
    changed = sorted(p for p, h in proto["sha256"].items() if _sha(p) != h)
    if changed != doc["protocol"]["hashed_files_changed_since_the_protocol"]:
        bad.append(f"hashed files changed since the build: {changed}")
    if [p for p in changed if not p.startswith("scripts/v3x_seed521_blast_radius")]:
        bad.append(f"an input of the measurement changed since the protocol: {changed}")
    readings = {sc: doc["registered_analysis"][sc]["readings"]
                for sc in SCENARIOS if sc != "S0_committed"}
    if decide(doc["conditions"], readings) != doc["verdict"]:
        bad.append("the verdict is not what the rule returns on the report's conditions")
    if doc["verdict"]["row_transform"] != "not_a_retroactive_fix" \
            and doc["conditions"]["T5_not_a_reading_amended_after_the_failure"]:
        bad.append("T5 is a prior decision and cannot hold")
    if not doc["registered_analysis"]["S0_committed"]["hypotheses_equal_the_committed_record"]:
        bad.append("the anchor does not hold")
    # the committed rows, transformed and priced again from the report's payload
    cen = doc["committed_rows"]
    cache: dict[str, list] = {}
    for r in cen["rows"]:
        lines = cache.setdefault(r["file"], (ROOT / r["file"]).read_text().splitlines())
        row = json.loads(lines[r["line"] - 1])
        t = transform(row, doc["payload"], "S2_first_order")
        before, after = price(row), price(t)
        if (t is not row) != r["touched"] or before["counts"] != r["counts_before"] \
                or after["counts"] != r["counts_after"] or any(
                    str(D(after[k]) - D(before[k])) != r["loss_delta"][k]
                    for k in cen["price_keys"]):
            bad.append(f"{r['file']}:{r['line']} is not priced as the report says")
            break
    if NOTE.read_text() != render(doc):
        bad.append("docs/V3X_SEED521_BLAST_RADIUS.md is not the rendering of the report")
    import malha.engine.invariants as inv
    if rem.RULE_AGG in (ROOT / "src/malha/engine/invariants.py").read_text() \
            or inv.run.__module__ != "malha.engine.invariants":
        bad.append("the aggregate rule is in the engine: something was applied")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("protocol")
    b = sub.add_parser("build")
    b.add_argument("--check", action="store_true")
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "protocol":
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        PROTOCOL.write_text(json.dumps(protocol_doc(), indent=1, sort_keys=True) + "\n")
        print(f"wrote {PROTOCOL.relative_to(ROOT)}")
        return 0
    if a.cmd == "check":
        bad = check()
        for x in bad:
            print(f"FAIL: {x}")
        print("seed521 blast radius: " + ("ok" if not bad else f"{len(bad)} failure(s)"))
        return 1 if bad else 0
    if not protocol_in_head():
        print("the protocol is not committed as it is on disk: commit it before a build")
        return 2
    doc = build_report()
    text = json.dumps(doc, indent=1, sort_keys=True, default=str) + "\n"
    if a.check:
        same = REPORT.exists() and REPORT.read_text() == text
        print("seed521 blast radius build-check: " + ("ok" if same else "DRIFT"))
        return 0 if same else 1
    REPORT.write_text(text)
    NOTE.write_text(render(json.loads(text)))
    v = doc["verdict"]
    print(f"wrote {REPORT.relative_to(ROOT)} and {NOTE.relative_to(ROOT)}")
    print(f"row transform: {v['row_transform']}; registered readings: "
          f"{v['registered_readings']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
