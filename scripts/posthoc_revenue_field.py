"""POST HOC: the two revenue fields of a world, and which one priced what.

    uv run python scripts/posthoc_revenue_field.py run            # rebuild report + summary
    uv run python scripts/posthoc_revenue_field.py --check        # recompute, compare with the committed files
    uv run python scripts/posthoc_revenue_field.py price <world>  # one world, priced on each field

Why this exists (docs/DECISIONS.md D124). A world carries its gross revenue
twice:

  S  `world.json` `truth_fields.receita_bruta`
     the sum of the simulated monthly sales (`forge/economy.py::simulate`),
     taken BEFORE defect injection. It is one of the fields the world
     signature hashes.
  L  `truth/company.json` `receita_bruta_periodo`
     the net credit on the revenue accounts of the ledger
     (`forge/ledger.py::derive`), recomputed AFTER defect injection
     (`forge/generator.py::rederive`).

The registered runner (`scripts/run_v2_ablation.py::_world_ctx`) prices on S
and stores S in every row. `malha eval` (`src/malha/cli.py`) and
`scripts/v3x_adoption.py` price on L. `CONTRACTS.md` names the fine base
`receita_bruta_periodo`. The wave-6 verifier traced the two unreproduced
anchor rows of `results/v3x_seed521/ADOPTION.json` to this and left the
question to a dated entry.

What this script does. It defines no generator, loss or scorer of its own: it
imports the frozen ones and calls them unchanged.

  A. Fields. Every world of the two registered pool designs is built twice in
     memory by the frozen generator: with its registered class list, and with
     an empty class list (no injection). It records S and L of both, and for
     every world where S and L differ, which ledger entries moved the revenue
     accounts and which injected defect each belongs to.
  B. Exposure. Each injected defect is priced by the frozen
     `loss.defect_exposure` on S and on L. A defect whose exposure differs is
     where the choice of field can reach a loss.
  C. Committed rows. Every committed row of the two pools is rescored by the
     frozen scorer from the findings and defects the row stores, once on S
     and once on L, and both are compared with the stored loss.
  D. Seed 658 through both entry points. The one world found in B is emitted
     to scratch, held to the committed pool manifest hash, and priced by the
     real `malha eval` command and by the registered runner's own
     `_world_ctx`; both are compared with the committed clean rows.
  E. The anchor of ADOPTION.json. The count of committed clean rows of its
     six arms that B and C say move under L is compared with the count that
     file reports as not reproduced.
  F. Readers. Every file under `src/` and `scripts/` that reads either field
     from a world directory, by the field it reads.

What it is NOT. It is not registered and changes no registered number, no
committed row, no file under `src/` and no sealed input. It does not say
which field the statute means. Legacy pool rows (seeds 501-530) are outside
it: their generator version is not the tree's, so their L cannot be rebuilt
here. In part C the findings are the committed ones; no arm is rerun except
the three scripted arms on seed 658 in part D.

No number is typed here.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import sys
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

SCRIPT = "scripts/posthoc_revenue_field.py"
SCHEMA = "malha-v22-posthoc-revenue-field-1"
DECISION = "D124"            # the lane's number; the integration may renumber
LANE = "anchor-revenue-field-rootcause"
OUT_DIR = REPO / "results" / "v22_revenue_field"
OUT = OUT_DIR / "revenue_field.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
SCRATCH = REPO / "results" / "generated"
D = Decimal

# design file -> (pool label in the committed rows, slice directory of the pool manifest)
DESIGNS = {"confirmatory_601_660": ("v22", "confirmatory"),
           "subtle_701_730": ("v22_subtle", "subtle")}
ROW_FILES = ("results/v22/episodes_v22.jsonl", "results/v22/episodes_frontier.jsonl")
ADOPTION = "results/v3x_seed521/ADOPTION.json"
CLI_ARMS = ("file_as_is", "flag_everything", "malha_rules")
FROZEN_SOURCES = ("src/malha/cli.py", "src/malha/forge/generator.py",
                  "src/malha/forge/economy.py", "src/malha/forge/ledger.py",
                  "src/malha/forge/defects.py", "src/malha/forge/signatures.py",
                  "src/malha/eval/loss.py", "src/malha/eval/scorer.py",
                  "src/malha/eval/arms.py")
OTHER_INPUTS = ("CONTRACTS.md", "scripts/run_v2_ablation.py", "scripts/v3x_adoption.py", ADOPTION,
                "results/v22/design/confirmatory_601_660.json",
                "results/v22/design/subtle_701_730.json",
                "results/v22/pool/confirmatory/POOL_MANIFEST.json",
                "results/v22/pool/subtle/POOL_MANIFEST.json") + ROW_FILES
# how a file reads each field from a world directory or a built world
READS_S = re.compile(r"""\[["']truth_fields["']\]\s*\[["']receita_bruta["']\]""")
READS_L = re.compile(r"""["']receita_bruta_periodo["']""")
# the generator and the schema define the fields; they are not readers
DEFINERS = ("src/malha/forge/generator.py", "src/malha/forge/company.py",
            "src/malha/forge/economy.py", SCRIPT)


def _sha(rel: str) -> str:
    return hashlib.sha256((REPO / rel).read_bytes()).hexdigest()


def _load_script(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def _rows() -> list[dict]:
    out = []
    for rel in ROW_FILES:
        for ln in (REPO / rel).read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                r["_file"] = rel
                out.append(r)
    return out


def _designs() -> dict[str, list[dict]]:
    return {n: json.loads((REPO / "results/v22/design" / f"{n}.json").read_text())["worlds"]
            for n in DESIGNS}


# ---------------------------------------------------------------------------
# A. the two fields, world by world
# ---------------------------------------------------------------------------

def _revenue_by_entry(world: dict) -> dict[tuple, Decimal]:
    """Net credit on the revenue accounts per ledger entry, keyed the way a
    defect names an entry. The account set is the one `ledger.derive` uses."""
    rev = {a["cod_cta"] for a in world["coa"] if a["cod_nat"] == "04" and "Receita" in a["cta"]}
    out: dict[tuple, Decimal] = {}
    for lc in world["lctos"]:
        net = sum((ln["vl"] if ln["dc"] == "C" else -ln["vl"])
                  for ln in lc["lines"] if ln["cod_cta"] in rev)
        if net:
            key = (lc["num_lcto"], lc.get("doc_id"))
            out[key] = out.get(key, D(0)) + net
    return out


def _owner(defects: list[dict], num_lcto, doc_id) -> str | None:
    hits = [d["defect_class"] for d in defects
            if (num_lcto and num_lcto in (d["params"].get("num_lcto"),
                                          d["params"].get("dup_num_lcto")))
            or (doc_id and doc_id == d["params"].get("doc_id"))]
    return hits[0] if len(set(hits)) == 1 else None


def build_pair(seed: int, classes: list[str], profile: str) -> tuple[dict, dict]:
    from malha.forge.generator import build_world
    return (build_world(seed, defect_classes=classes, lexical_profile=profile),
            build_world(seed, defect_classes=[], lexical_profile=profile))


def measure_world(spec: dict) -> dict:
    from malha.eval.loss import CLASS_PRICING, defect_exposure
    inj, clean = build_pair(spec["seed"], spec["defect_classes"], spec["lexical_profile"])
    s, lf = D(inj["truth_fields"]["receita_bruta"]), D(inj["company"]["receita_bruta_periodo"])
    s0, l0 = D(clean["truth_fields"]["receita_bruta"]), D(clean["company"]["receita_bruta_periodo"])
    defects = json.loads(json.dumps(inj["defects"], default=str))
    before, after = _revenue_by_entry(clean), _revenue_by_entry(inj)
    moves = []
    for key in sorted(set(before) | set(after), key=str):
        delta = after.get(key, D(0)) - before.get(key, D(0))
        if delta:
            moves.append({"num_lcto": key[0], "doc_id": key[1], "delta_brl": str(delta),
                          "defect_class": _owner(defects, *key)})
    exposure = []
    for d in defects:
        on_s, on_l = defect_exposure(d, s, "neutral"), defect_exposure(d, lf, "neutral")
        exposure.append({"defect_class": d["defect_class"],
                         "basis": CLASS_PRICING.get(d["defect_class"], "presentation"),
                         "on_world_json_field": str(on_s), "on_company_json_field": str(on_l),
                         "differs": on_s != on_l})
    return {"seed": spec["seed"], "signature": inj["signature"], "defects": defects,
            "S": s, "L": lf,
            "clean_build_fields_equal": s0 == l0,
            "world_json_field_same_with_and_without_injection": s == s0,
            "moves": moves, "exposure": exposure}


def part_fields(worlds: dict[str, list[dict]]) -> dict:
    out = {}
    for name, ws in worlds.items():
        diff = [w for w in ws if w["S"] != w["L"]]
        by_class: Counter = Counter()
        rows = []
        for w in diff:
            classes = sorted({m["defect_class"] or "unattributed" for m in w["moves"]})
            by_class.update(classes)
            rows.append({
                "seed": w["seed"],
                "world_json_truth_fields_receita_bruta": str(w["S"]),
                "company_json_receita_bruta_periodo": str(w["L"]),
                "company_minus_world_brl": str(w["L"] - w["S"]),
                "ledger_entries_that_moved_the_revenue_accounts": w["moves"],
                "sum_of_those_moves_brl": str(sum((D(m["delta_brl"]) for m in w["moves"]), D(0))),
                "moved_by_classes": classes,
                "defect_classes_in_the_world": [d["defect_class"] for d in w["defects"]],
            })
        out[name] = {
            "pool": DESIGNS[name][0],
            "worlds": len(ws),
            "worlds_where_a_build_without_injection_has_equal_fields":
                sum(w["clean_build_fields_equal"] for w in ws),
            "worlds_where_injection_leaves_the_world_json_field_unchanged":
                sum(w["world_json_field_same_with_and_without_injection"] for w in ws),
            "worlds_where_the_fields_differ": len(diff),
            "differing_worlds_whose_difference_equals_the_moved_entries":
                sum(r["company_minus_world_brl"] == r["sum_of_those_moves_brl"] for r in rows),
            "differing_worlds_by_class_that_moved_revenue": dict(sorted(by_class.items())),
            "differing_worlds": rows,
        }
    return out


# ---------------------------------------------------------------------------
# B. where the field can reach a loss
# ---------------------------------------------------------------------------

def part_exposure(worlds: dict[str, list[dict]]) -> dict:
    out = {}
    for name, ws in worlds.items():
        basis: Counter = Counter()
        hit = []
        for w in ws:
            for e in w["exposure"]:
                basis[e["basis"]] += 1
                if e["differs"]:
                    hit.append({"seed": w["seed"], **{k: e[k] for k in (
                        "defect_class", "basis", "on_world_json_field", "on_company_json_field")},
                        "company_minus_world_brl": str(D(e["on_company_json_field"])
                                                       - D(e["on_world_json_field"]))})
        presentation_in_diff = sorted(
            w["seed"] for w in ws if w["S"] != w["L"]
            and any(e["basis"] == "presentation" for e in w["exposure"]))
        out[name] = {
            "injected_defects": sum(len(w["exposure"]) for w in ws),
            "injected_defects_by_pricing_basis": dict(sorted(basis.items())),
            "differing_worlds_with_a_presentation_priced_defect": presentation_in_diff,
            "defects_whose_exposure_differs_between_the_fields": hit,
        }
    return out


# ---------------------------------------------------------------------------
# C. the committed rows, rescored on each field
# ---------------------------------------------------------------------------

def part_rows(worlds: dict[str, list[dict]], rows: list[dict]) -> dict:
    from malha.eval.scorer import score
    by = {(DESIGNS[n][0], w["seed"]): w for n, ws in worlds.items() for w in ws}
    out = {}
    for name in worlds:
        pool = DESIGNS[name][0]
        mine = [r for r in rows if r["pool"] == pool and (pool, r["seed"]) in by]
        c: Counter = Counter()
        moved, cells = [], {}
        for r in mine:
            w = by[(pool, r["seed"])]
            c["rows"] += 1
            c["stores_world_json_field"] += D(r["receita_bruta"]) == w["S"]
            if w["S"] != w["L"]:
                c["of_differing_worlds"] += 1
                c["of_differing_worlds_stores_world_json_field"] += D(r["receita_bruta"]) == w["S"]
                c["of_differing_worlds_stores_company_json_field"] += D(r["receita_bruta"]) == w["L"]
            c["carries_signature"] += "world_signature" in r
            c["signature_equals_rebuilt_world"] += r.get("world_signature") == w["signature"]
            c["defects_equal_rebuilt_world"] += r["defects"] == w["defects"]
            on_s = score(r["defects"], r["findings"], w["S"], "neutral")
            on_l = score(r["defects"], r["findings"], w["L"], "neutral")
            c["stored_loss_reproduced_on_world_json_field"] += (
                str(on_s["expected_loss_brl"]) == str(r["neutral_loss"])
                and [on_s[k] for k in ("tp", "fp", "fn")] == [r[k] for k in ("tp", "fp", "fn")])
            c["stored_loss_reproduced_on_company_json_field"] += (
                str(on_l["expected_loss_brl"]) == str(r["neutral_loss"]))
            cell = cells.setdefault((r["noise"], r["arm"]), {"rows": 0, "s": D(0), "l": D(0)})
            cell["rows"] += 1
            cell["s"] += D(str(on_s["expected_loss_brl"]))
            cell["l"] += D(str(on_l["expected_loss_brl"]))
            if on_s["expected_loss_brl"] != on_l["expected_loss_brl"]:
                missed = [d["defect_class"] for i, d in enumerate(r["defects"])
                          if i not in set(on_s["matched_defects"])]
                moved.append({"file": r["_file"], "seed": r["seed"], "noise": r["noise"],
                              "arm": r["arm"], "episode": r["episode"],
                              "stored_loss_brl": str(r["neutral_loss"]),
                              "on_world_json_field": str(on_s["expected_loss_brl"]),
                              "on_company_json_field": str(on_l["expected_loss_brl"]),
                              "company_minus_world_brl": str(D(str(on_l["expected_loss_brl"]))
                                                             - D(str(on_s["expected_loss_brl"]))),
                              "missed_classes": missed})
        moved.sort(key=lambda m: (m["seed"], m["noise"], m["arm"], m["episode"]))
        shifted = [{"noise": n, "arm": a, "rows": v["rows"],
                    "sum_loss_on_world_json_field": str(v["s"]),
                    "sum_loss_on_company_json_field": str(v["l"]),
                    "company_minus_world_brl": str(v["l"] - v["s"])}
                   for (n, a), v in sorted(cells.items()) if v["s"] != v["l"]]
        out[name] = {
            "pool": pool,
            "_clean_sums": {a: (str(v["s"]), str(v["l"])) for (n, a), v in cells.items()
                            if n == "clean"},
            "committed_rows": c["rows"],
            "rows_that_store_the_world_json_field": c["stores_world_json_field"],
            "rows_of_worlds_where_the_fields_differ": c["of_differing_worlds"],
            "of_those_rows_that_store_the_world_json_field":
                c["of_differing_worlds_stores_world_json_field"],
            "of_those_rows_that_store_the_company_json_field":
                c["of_differing_worlds_stores_company_json_field"],
            "rows_that_carry_a_world_signature": c["carries_signature"],
            "rows_whose_signature_is_the_rebuilt_world": c["signature_equals_rebuilt_world"],
            "rows_whose_defects_are_the_rebuilt_world": c["defects_equal_rebuilt_world"],
            "rows_whose_stored_loss_is_reproduced_on_the_world_json_field":
                c["stored_loss_reproduced_on_world_json_field"],
            "rows_whose_stored_loss_is_reproduced_on_the_company_json_field":
                c["stored_loss_reproduced_on_company_json_field"],
            "noise_arm_cells": len(cells),
            "noise_arm_cells_whose_summed_loss_moves": shifted,
            "rows_whose_loss_moves_on_the_company_json_field": len(moved),
            "seeds_of_those_rows": sorted({m["seed"] for m in moved}),
            "arms_of_those_rows": sorted({m["arm"] for m in moved}),
            "moved_rows": moved,
        }
    return out


# ---------------------------------------------------------------------------
# D. one world through both entry points
# ---------------------------------------------------------------------------

def target_worlds(worlds: dict[str, list[dict]]) -> list[tuple[str, dict]]:
    return [(n, w) for n, ws in worlds.items() for w in ws
            if any(e["differs"] for e in w["exposure"])]


def cli_eval(world_dir: Path, arms=CLI_ARMS) -> list[dict]:
    """The real `malha eval` command, in process."""
    from typer.testing import CliRunner

    from malha.cli import app
    res = CliRunner().invoke(app, ["eval", str(world_dir), "--arms", ",".join(arms)])
    if res.exit_code != 0:
        raise RuntimeError(f"malha eval failed: {res.output[-400:]}")
    return json.loads(res.stdout)


def runner_eval(world_dir: Path, arms=CLI_ARMS) -> list[dict]:
    """The registered runner's own world context, then the frozen arm and scorer."""
    from malha.eval.arms import evaluate_world
    defects, receita, _wid, _man = _load_script("run_v2_ablation")._world_ctx(world_dir)
    return [evaluate_world(world_dir, defects, receita, a, 0, "neutral") for a in arms]


def price_world(world_dir: Path, arms=CLI_ARMS) -> dict:
    man = json.loads((world_dir / "world.json").read_text())
    co = json.loads((world_dir / "truth" / "company.json").read_text())
    cli, run = cli_eval(world_dir, arms), runner_eval(world_dir, arms)
    return {
        "world_json_truth_fields_receita_bruta": man["truth_fields"]["receita_bruta"],
        "company_json_receita_bruta_periodo": str(co["receita_bruta_periodo"]),
        "arms": {a: {"malha_eval_loss_brl": str(c["expected_loss_brl"]),
                     "registered_runner_loss_brl": str(r["expected_loss_brl"]),
                     "counts_equal": [c[k] for k in ("tp", "fp", "fn")]
                     == [r[k] for k in ("tp", "fp", "fn")],
                     "tp_fp_fn": [r[k] for k in ("tp", "fp", "fn")]}
                 for a, c, r in zip(arms, cli, run)},
    }


def part_entry_points(worlds: dict[str, list[dict]], rows: list[dict],
                      scratch: Path | None = None) -> dict:
    from malha.forge.generator import build_world, emit, world_hash
    specs = {(n, s["seed"]): s for n, ws in _designs().items() for s in ws}
    out = []
    own = scratch is None
    if own:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="revenue_field_", dir=SCRATCH))
    try:
        for name, w in target_worlds(worlds):
            pool, slice_ = DESIGNS[name]
            spec = specs[(name, w["seed"])]
            d = scratch / f"{name}_seed{w['seed']}"
            emit(build_world(w["seed"], defect_classes=spec["defect_classes"],
                             lexical_profile=spec["lexical_profile"]), d, scan_noise="clean")
            manifest = json.loads(
                (REPO / "results/v22/pool" / slice_ / "POOL_MANIFEST.json").read_text())
            p = price_world(d)
            for arm, v in p["arms"].items():
                com = [r for r in rows if r["pool"] == pool and r["seed"] == w["seed"]
                       and r["noise"] == "clean" and r["arm"] == arm]
                v["committed_clean_rows"] = len(com)
                v["committed_loss_brl"] = sorted({str(r["neutral_loss"]) for r in com})
                v["registered_runner_equals_committed"] = (
                    v["committed_loss_brl"] == [v["registered_runner_loss_brl"]])
                v["malha_eval_equals_committed"] = (
                    v["committed_loss_brl"] == [v["malha_eval_loss_brl"]])
                v["malha_eval_minus_registered_runner_brl"] = str(
                    D(v["malha_eval_loss_brl"]) - D(v["registered_runner_loss_brl"]))
            out.append({"design": name, "seed": w["seed"], "scan_noise": "clean",
                        "world_hash_equals_committed_pool_manifest":
                            world_hash(d) == manifest["world_hashes"][f"clean/seed{w['seed']}"],
                        **p})
    finally:
        if own:
            shutil.rmtree(scratch, ignore_errors=True)
    return {"arms": list(CLI_ARMS), "worlds": out}


# ---------------------------------------------------------------------------
# E. the anchor of ADOPTION.json   F. who reads which field
# ---------------------------------------------------------------------------

def part_anchor(rows_part: dict) -> dict:
    a = json.loads((REPO / ADOPTION).read_text())
    arms = a["arms"]
    out = {"file": ADOPTION, "X1_anchor_in_that_file": a["retroactive_readings"]["X1_anchor"],
           "arms": arms, "designs": {}}
    for name, v in a["registered_pool_designs"].items():
        rep = v["frozen_generator_worlds"]["committed_rows_reproduced_by_the_frozen_engine"]
        moved = [m for m in rows_part[name]["moved_rows"]
                 if m["noise"] == "clean" and m["arm"] in arms]
        per_arm = {}
        for arm in arms:
            not_rep = rep[arm]["committed_clean_rows"] - rep[arm]["reproduced"]
            mine = sum(m["arm"] == arm for m in moved)
            per_arm[arm] = {"not_reproduced_in_that_file": not_rep,
                            "clean_rows_that_move_on_the_company_json_field": mine,
                            "equal": not_rep == mine}
        fz = v["frozen_generator_worlds"]["arms_frozen_engine_against_draft_engine"]
        totals = {}
        for arm in arms:
            on_s, on_l = rows_part[name]["_clean_sums"][arm]
            there = fz[arm]["loss_brl_frozen_engine"]
            totals[arm] = {"summed_loss_in_that_file": there,
                           "committed_rows_summed_on_world_json_field": on_s,
                           "committed_rows_summed_on_company_json_field": on_l,
                           "that_file_equals_world_json_sum": D(there) == D(on_s),
                           "that_file_equals_company_json_sum": D(there) == D(on_l)}
        out["designs"][name] = {
            "pool_totals_clean": totals,
            "arms_whose_total_in_that_file_equals_the_company_json_sum":
                sum(t["that_file_equals_company_json_sum"] for t in totals.values()),
            "arms_whose_total_in_that_file_equals_the_world_json_sum":
                sum(t["that_file_equals_world_json_sum"] for t in totals.values()),
            "committed_clean_rows": rep["all"]["committed_clean_rows"],
            "not_reproduced_in_that_file":
                rep["all"]["committed_clean_rows"] - rep["all"]["reproduced"],
            "clean_rows_that_move_on_the_company_json_field": len(moved),
            "those_rows": [{k: m[k] for k in ("seed", "arm", "stored_loss_brl",
                                              "on_company_json_field")} for m in moved],
            "per_arm": per_arm,
        }
    out["every_unreproduced_row_is_a_row_that_moves_on_the_company_json_field"] = all(
        p["equal"] for d in out["designs"].values() for p in d["per_arm"].values())
    return out


def part_readers() -> dict:
    import subprocess
    files = subprocess.run(["git", "ls-files", "src", "scripts"], cwd=REPO, text=True,
                           capture_output=True, check=True).stdout.split()
    s, lf = [], []
    for rel in sorted(f for f in files if f.endswith(".py") and f not in DEFINERS):
        lines = (REPO / rel).read_text().splitlines()
        hs = [i for i, ln in enumerate(lines, 1) if READS_S.search(ln)]
        hl = [i for i, ln in enumerate(lines, 1) if READS_L.search(ln)]
        if hs:
            s.append({"file": rel, "lines": hs})
        if hl:
            lf.append({"file": rel, "lines": hl})
    contract = (REPO / "CONTRACTS.md").read_text().splitlines()
    return {"definers_not_listed": sorted(DEFINERS),
            "contracts_md_lines_naming_receita_bruta_periodo":
                [i for i, ln in enumerate(contract, 1) if "receita_bruta_periodo" in ln],
            "contracts_md_lines_naming_truth_fields":
                [i for i, ln in enumerate(contract, 1) if "truth_fields" in ln],
            "read_world_json_truth_fields_receita_bruta": s,
            "read_company_json_receita_bruta_periodo": lf}


# ---------------------------------------------------------------------------
# report, summary, check
# ---------------------------------------------------------------------------

def build_report(scratch: Path | None = None) -> dict:
    designs = _designs()
    worlds = {n: [measure_world(s) for s in ws] for n, ws in designs.items()}
    rows = _rows()
    rows_part = part_rows(worlds, rows)
    anchor = part_anchor(rows_part)
    for v in rows_part.values():
        del v["_clean_sums"]
    return {
        "_schema": SCHEMA,
        "_note": "Post hoc, exploratory, not registered. Generated by " + SCRIPT + "; no number "
                 "is typed. The frozen generator, loss, scorer and CLI are imported and called "
                 "unchanged; worlds are built in memory or in scratch and deleted; no committed "
                 "row is rewritten.",
        "decision": DECISION, "lane": LANE, "loss_profile": "neutral",
        "fields": {
            "world_json": "world.json truth_fields.receita_bruta: sum of the simulated monthly "
                          "sales, set before injection; hashed by the world signature",
            "company_json": "truth/company.json receita_bruta_periodo: net credit on the revenue "
                            "accounts of the ledger, recomputed after injection",
        },
        "frozen_sources_sha256": {p: _sha(p) for p in FROZEN_SOURCES},
        "other_inputs_sha256": {p: _sha(p) for p in OTHER_INPUTS},
        "A_fields": part_fields(worlds),
        "B_exposure": part_exposure(worlds),
        "C_committed_rows": rows_part,
        "D_entry_points": part_entry_points(worlds, rows, scratch),
        "E_adoption_anchor": anchor,
        "F_readers": part_readers(),
    }


def _n(xs) -> str:
    xs = [str(x) for x in xs]
    return ", ".join(xs) if xs else "none"


def render(rep: dict) -> str:
    o = [f"# The two revenue fields of a world (post hoc, {rep['decision']})", "",
         (f"Generated by `{SCRIPT}` from `results/v22_revenue_field/revenue_field.json`. "
         "Not edited by hand. Not registered; no registered number or committed row changes."), "",
         "- **world.json field**: " + rep["fields"]["world_json"] + ".",
         "- **company.json field**: " + rep["fields"]["company_json"] + ".", "",
         "## A. Where the two fields differ", "",
         ("| design | worlds | equal when built without injection | world.json field unchanged "
         "by injection | fields differ | difference equals the moved ledger entries |"),
         "|---|---|---|---|---|---|"]
    for n, v in rep["A_fields"].items():
        o.append(f"| `{n}` | {v['worlds']} | "
                 f"{v['worlds_where_a_build_without_injection_has_equal_fields']} | "
                 f"{v['worlds_where_injection_leaves_the_world_json_field_unchanged']} | "
                 f"{v['worlds_where_the_fields_differ']} | "
                 f"{v['differing_worlds_whose_difference_equals_the_moved_entries']} |")
    o += ["", ("Worlds where they differ, and the injected class whose ledger entry moved the "
              "revenue accounts:"), "",
          "| design | seed | world.json | company.json | company - world (BRL) | moved by |",
          "|---|---|---|---|---|---|"]
    for n, v in rep["A_fields"].items():
        for r in v["differing_worlds"]:
            o.append(f"| `{n}` | {r['seed']} | {r['world_json_truth_fields_receita_bruta']} | "
                     f"{r['company_json_receita_bruta_periodo']} | {r['company_minus_world_brl']}"
                     f" | {_n(f'`{c}`' for c in r['moved_by_classes'])} |")
    o += ["", "Differing worlds per class that moved revenue:", ""]
    for n, v in rep["A_fields"].items():
        o.append(f"- `{n}`: " + _n(f"`{k}` {c}" for k, c in
                                   v["differing_worlds_by_class_that_moved_revenue"].items()))
    o += ["", "## B. Where the field can reach a loss", "",
          "Each injected defect priced by the frozen `defect_exposure` on each field.", "",
          ("| design | injected defects | by pricing basis | differing worlds that hold a "
          "presentation-priced defect | defects whose exposure differs |"), "|---|---|---|---|---|"]
    for n, v in rep["B_exposure"].items():
        o.append(f"| `{n}` | {v['injected_defects']} | "
                 + _n(f"{k} {c}" for k, c in v["injected_defects_by_pricing_basis"].items())
                 + f" | {_n(v['differing_worlds_with_a_presentation_priced_defect'])} | "
                 f"{len(v['defects_whose_exposure_differs_between_the_fields'])} |")
    o.append("")
    for n, v in rep["B_exposure"].items():
        for h in v["defects_whose_exposure_differs_between_the_fields"]:
            o.append(f"- `{n}` seed {h['seed']}, `{h['defect_class']}` ({h['basis']}): "
                     f"{h['on_world_json_field']} on the world.json field, "
                     f"{h['on_company_json_field']} on the company.json field "
                     f"({h['company_minus_world_brl']}).")
    o += ["", "## C. Committed rows rescored on each field", "",
          ("| design | committed rows | store the world.json field | rows of worlds where the "
          "fields differ | of those, store the world.json field | of those, store the "
          "company.json field | carry a signature | signature is the rebuilt world's | defects are the "
          "rebuilt world's | stored loss reproduced on world.json field | on company.json field "
          "| rows that move | seeds | arms |"), "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, v in rep["C_committed_rows"].items():
        o.append(f"| `{n}` | {v['committed_rows']} | {v['rows_that_store_the_world_json_field']}"
                 f" | {v['rows_of_worlds_where_the_fields_differ']} | "
                 f"{v['of_those_rows_that_store_the_world_json_field']} | "
                 f"{v['of_those_rows_that_store_the_company_json_field']} | "
                 f"{v['rows_that_carry_a_world_signature']} | "
                 f"{v['rows_whose_signature_is_the_rebuilt_world']} | "
                 f"{v['rows_whose_defects_are_the_rebuilt_world']} | "
                 f"{v['rows_whose_stored_loss_is_reproduced_on_the_world_json_field']} | "
                 f"{v['rows_whose_stored_loss_is_reproduced_on_the_company_json_field']} | "
                 f"{v['rows_whose_loss_moves_on_the_company_json_field']} | "
                 f"{_n(v['seeds_of_those_rows'])} | "
                 f"{_n(f'`{a}`' for a in v['arms_of_those_rows'])} |")
    o += ["", "Rows that move:", "",
          ("| design | seed | noise | arm | stored loss | on company.json field | difference | "
          "missed classes |"), "|---|---|---|---|---|---|---|---|"]
    for n, v in rep["C_committed_rows"].items():
        for m in v["moved_rows"]:
            o.append(f"| `{n}` | {m['seed']} | {m['noise']} | `{m['arm']}` | "
                     f"{m['stored_loss_brl']} | {m['on_company_json_field']} | "
                     f"{m['company_minus_world_brl']} | "
                     f"{_n(f'`{c}`' for c in m['missed_classes'])} |")
    o += ["", ("Noise-by-arm cells whose summed loss moves (the rest of each design's cells do "
              "not):"), "",
          ("| design | cells | noise | arm | rows | sum on world.json field | sum on "
          "company.json field | difference |"), "|---|---|---|---|---|---|---|---|"]
    for n, v in rep["C_committed_rows"].items():
        for c in v["noise_arm_cells_whose_summed_loss_moves"]:
            o.append(f"| `{n}` | {v['noise_arm_cells']} | {c['noise']} | `{c['arm']}` | "
                     f"{c['rows']} | {c['sum_loss_on_world_json_field']} | "
                     f"{c['sum_loss_on_company_json_field']} | {c['company_minus_world_brl']} |")
    o += ["", "## D. One world through both entry points", "",
          ("`malha eval` (`src/malha/cli.py`) against the registered runner's `_world_ctx` "
          "(`scripts/run_v2_ablation.py`), same world directory, same frozen arm and scorer."), ""]
    for w in rep["D_entry_points"]["worlds"]:
        o += [(f"`{w['design']}` seed {w['seed']}, {w['scan_noise']}: emitted world hash equals "
              f"the committed pool manifest: "
              f"{'yes' if w['world_hash_equals_committed_pool_manifest'] else 'NO'}. "
              f"world.json field {w['world_json_truth_fields_receita_bruta']}, company.json "
              f"field {w['company_json_receita_bruta_periodo']}."), "",
              ("| arm | tp/fp/fn | committed loss | registered runner | `malha eval` | "
              "`malha eval` - runner | runner equals committed | `malha eval` equals committed |"),
              "|---|---|---|---|---|---|---|---|"]
        for a, v in w["arms"].items():
            o.append(f"| `{a}` | {'/'.join(str(x) for x in v['tp_fp_fn'])} | "
                     f"{_n(v['committed_loss_brl'])} | {v['registered_runner_loss_brl']} | "
                     f"{v['malha_eval_loss_brl']} | {v['malha_eval_minus_registered_runner_brl']}"
                     f" | {'yes' if v['registered_runner_equals_committed'] else 'no'} | "
                     f"{'yes' if v['malha_eval_equals_committed'] else 'no'} |")
        o.append("")
    e = rep["E_adoption_anchor"]
    o += [f"## E. The anchor of `{e['file']}`", "",
          (f"`X1_anchor` in that file: {str(e['X1_anchor_in_that_file']).lower()}. Its frozen side "
          "was priced on the company.json field. Committed clean rows of its arms "
          f"({_n(f'`{a}`' for a in e['arms'])}):"), "",
          ("| design | committed clean rows | not reproduced in that file | move on the "
          "company.json field here | which |"), "|---|---|---|---|---|"]
    for n, v in e["designs"].items():
        o.append(f"| `{n}` | {v['committed_clean_rows']} | {v['not_reproduced_in_that_file']} | "
                 f"{v['clean_rows_that_move_on_the_company_json_field']} | "
                 + _n(f"seed {t['seed']} `{t['arm']}`" for t in v["those_rows"]) + " |")
    o += ["", ("Per arm and design, the two counts are equal: "
              f"{'yes' if e['every_unreproduced_row_is_a_row_that_moves_on_the_company_json_field'] else 'NO'}."),
          "", ("Summed clean loss per arm: the frozen-generator, frozen-engine total in that file "
              "against the committed rows summed on each field."), "",
          ("| design | arm | in that file | committed rows on world.json field | on company.json "
          "field | file equals world.json sum | file equals company.json sum |"),
          "|---|---|---|---|---|---|---|"]
    for n, v in e["designs"].items():
        for arm, t in v["pool_totals_clean"].items():
            o.append(f"| `{n}` | `{arm}` | {t['summed_loss_in_that_file']} | "
                     f"{t['committed_rows_summed_on_world_json_field']} | "
                     f"{t['committed_rows_summed_on_company_json_field']} | "
                     f"{'yes' if t['that_file_equals_world_json_sum'] else 'no'} | "
                     f"{'yes' if t['that_file_equals_company_json_sum'] else 'no'} |")
    o += [          "", "## F. Who reads which field", ""]
    f = rep["F_readers"]
    for title, key in (("world.json `truth_fields.receita_bruta`",
                        "read_world_json_truth_fields_receita_bruta"),
                       ("truth/company.json `receita_bruta_periodo`",
                        "read_company_json_receita_bruta_periodo")):
        o += [f"{title}:", ""]
        o += [f"- `{r['file']}` (line{'s' if len(r['lines']) > 1 else ''} {_n(r['lines'])})"
              for r in f[key]]
        o.append("")
    o += ["Files that define the fields, or this script, are not listed: "
          + _n(f"`{p}`" for p in f["definers_not_listed"]) + ".", "",
          ("`CONTRACTS.md` names `receita_bruta_periodo` on line"
          f"{'s' if len(f['contracts_md_lines_naming_receita_bruta_periodo']) != 1 else ''} "
          f"{_n(f['contracts_md_lines_naming_receita_bruta_periodo'])} (the world schema and the "
          "fine table) and `truth_fields` on: "
          f"{_n(f['contracts_md_lines_naming_truth_fields'])}."), ""]
    return "\n".join(o)


def _dump(rep: dict) -> str:
    return json.dumps(rep, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def check(recompute: bool = True) -> list[str]:
    bad = []
    if not OUT.exists() or not SUMMARY.exists():
        return [f"missing {OUT.relative_to(REPO)} or {SUMMARY.relative_to(REPO)}"]
    rep = json.loads(OUT.read_text())
    if SUMMARY.read_text() != render(rep):
        bad.append("SUMMARY.md is not render(revenue_field.json)")
    for group in ("frozen_sources_sha256", "other_inputs_sha256"):
        for p, h in rep[group].items():
            if _sha(p) != h:
                bad.append(f"{p} changed since the report was built")
    if recompute and OUT.read_text() != _dump(build_report()):
        bad.append("revenue_field.json is not what the script writes now")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=["run", "price"])
    ap.add_argument("world", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-recompute", action="store_true",
                    help="with --check: only summary == render(report) and the input hashes")
    a = ap.parse_args(argv)
    if a.check:
        bad = check(recompute=not a.no_recompute)
        for b in bad:
            print("STALE:", b)
        print("revenue-field-check:", "FAIL" if bad else "ok")
        return 1 if bad else 0
    if a.cmd == "price":
        if not a.world:
            ap.error("price needs a world directory")
        print(json.dumps(price_world(Path(a.world)), indent=1))
        return 0
    if a.cmd == "run":
        rep = build_report()
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        for path, text in ((OUT, _dump(rep)), (SUMMARY, render(rep))):
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(text)
            tmp.replace(path)
        print(f"wrote {OUT.relative_to(REPO)} and {SUMMARY.relative_to(REPO)}")
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
