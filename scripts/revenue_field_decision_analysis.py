"""POST HOC: the revenue-field choice, measured further than D136 measured it.

    uv run python scripts/revenue_field_decision_analysis.py build   # rebuild the report, the document, the two path drafts
    uv run python scripts/revenue_field_decision_analysis.py check   # recompute, compare with the committed files
    uv run python scripts/revenue_field_decision_analysis.py check --committed-only   # the renderings only; builds nothing

Why this exists (docs/DECISIONS.md, the entry of lane
`revenue-field-decision-analysis`). D124 and D125 measured the two revenue
fields on the two registered pool designs. D136 put the choice to the owner
with four options and a draft, and said what it had not shown: any pool other
than the two registered designs, any loss profile other than `neutral`, and
the effect of an option on a world other than the one it priced. This script
measures those three and nothing else new.

  S  `world.json` `truth_fields.receita_bruta`       (the registered runner)
  L  `truth/company.json` `receita_bruta_periodo`    (`CONTRACTS.md`, `malha eval`)

  1. Worlds. The registered worlds are built in memory by the frozen
     generator. The legacy pool (generator 2.0) is built by the source of the
     tags `prereg-v2` and `v2.1-corrected-artifacts`, read with `git archive`
     into scratch; the two tags must give the same S, L and defects, and the
     rows that carry a world signature must carry the `prereg-v2` one.
  2. Rows. Every committed row that stores its defects, findings and revenue is
     scored by the frozen scorer on S and on L under each loss profile, and
     located by file and line. The difference is also predicted from the
     missed presentation-priced defects alone and the two are compared.
  3. Legacy contrasts. The `contrasts` block of `results/v2/analysis.json` is
     recomputed by the functions of `scripts/build_v2_tables.py`, first on the
     stored revenue (it must reproduce the committed block) and then on L.
  4. The two paths. The D136 draft is applied to scratch copies (W: the
     contract follows the runner; C: the runner follows the contract). Every
     registered world where S and L differ is emitted, held to the committed
     pool manifest, and priced by default through both entry points of each
     copy; the rows are compared with the committed ones.
  5. A path draft per option under `migration/revenue_field_paths/`, and a
     recommendation whose conditions are computed, not asserted.

What it is NOT. Not registered. It edits no frozen file, reprices no
committed row, applies no patch to the tree and calls no provider. It does not
say which field the statute means. It does not write the owner's decision.

No number is typed here.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

SCRIPT = "scripts/revenue_field_decision_analysis.py"
SCHEMA = "malha-revenue-field-decision-analysis-1"
DECISION = "D151"            # the lane's number; the integration may renumber
LANE = "revenue-field-decision-analysis"
BUILDS_ON = ("D124", "D125", "D136")
OUT = "results/revenue_field_decision/decision_analysis.json"
DOC = "docs/REVENUE_FIELD_DECISION_ANALYSIS.md"
PATHS_DIR = "migration/revenue_field_paths"
SCRATCH = REPO / "results" / "generated"
D = Decimal

FIELD_REPORT = "results/v22_revenue_field/revenue_field.json"
BASE_REPORT = "results/v22/posthoc_revenue_base/revenue_base.json"
PACKAGE = "migration/revenue_field_draft/DECISION_PACKAGE.json"
V2_ANALYSIS = "results/v2/analysis.json"
DESIGNS = {"confirmatory_601_660": ("v22", "confirmatory"),
           "subtle_701_730": ("v22_subtle", "subtle")}
LEGACY_POOL = "legacy_v2"
LEGACY_TAGS = ("prereg-v2", "v2.1-corrected-artifacts")     # the first is the one the signatures are held to
V22_FILES = ("results/v22/episodes_v22.jsonl", "results/v22/episodes_frontier.jsonl")
V2_FILES = tuple(f"results/v2/{n}" for n in (
    "episodes_scripted.jsonl", "episodes_api.jsonl", "episodes_8b.jsonl",
    "episodes_v21.jsonl", "episodes_v21_leakfree_curated.jsonl"))   # build_v2_tables.load_rows
PATH_ARMS = ("file_as_is", "flag_everything", "malha_rules")
PATH_VARIANTS = {"frozen": "the tree as it is", "W": "the contract follows the runner",
                 "C": "the runner follows the contract"}
# a key of results/v2/analysis.json `contrasts` -> the reference arm it subtracts from
V2_PREFIX = {"rules": "malha_rules", "ocr": "ocr_rules", "book4": "ocr_rules_book4",
             "sql": "agent_v2_sql", "fixed": "agent_v2_fixed",
             "agentv1postd042": "agent_v1_postd042+glm-flash",
             "agentv1_pred042": "agent_v1+glm-flash"}
V2_SUFFIX_ARM = {"sql": "agent_v2_ledger", "fixed": "agent_v2_vlm"}

INPUTS = (FIELD_REPORT, BASE_REPORT, PACKAGE, V2_ANALYSIS, "CONTRACTS.md",
          "scripts/run_v2_ablation.py", "scripts/build_v2_tables.py",
          "scripts/revenue_field_owner_decision.py", "src/malha/cli.py",
          "src/malha/eval/loss.py", "src/malha/eval/scorer.py",
          "src/malha/forge/generator.py", "src/malha/forge/signatures.py",
          "results/v22/design/confirmatory_601_660.json", "results/v22/design/subtle_701_730.json",
          "results/v22/pool/confirmatory/POOL_MANIFEST.json",
          "results/v22/pool/subtle/POOL_MANIFEST.json") + V22_FILES + V2_FILES

LEGACY_PROBE = r'''
import importlib.util, json, sys
from pathlib import Path
import malha
from malha.forge.generator import build_world          # the tag's generator, before the head script is loaded
from malha.forge import GEN_VERSION
assert Path(malha.__file__).resolve().is_relative_to(Path.cwd().resolve())
s = importlib.util.spec_from_file_location("_d124", sys.argv[2])
F = importlib.util.module_from_spec(s)
s.loader.exec_module(F)                                 # the head's D124 script: it reads both fields
F.build_pair = lambda seed, classes, profile: (build_world(seed, defect_classes=classes),
                                               build_world(seed, defect_classes=[]))
out = {}
for seed in json.loads(sys.argv[1]):
    m = F.measure_world({"seed": seed, "defect_classes": None, "lexical_profile": None})
    out[seed] = {"S": str(m["S"]), "L": str(m["L"]), "signature": m["signature"],
                 "defects": m["defects"],
                 "moved_by": sorted({str(x["defect_class"]) for x in m["moves"]}),
                 "clean_build_fields_equal": m["clean_build_fields_equal"],
                 "gen_version": GEN_VERSION}
assert Path(malha.__file__).resolve().is_relative_to(Path.cwd().resolve())
print(json.dumps(out))
'''

PATH_PROBE = r'''
import importlib.util, json, sys
from pathlib import Path
from typer.testing import CliRunner
import malha
from malha.cli import app
jobs, arms = json.loads(sys.argv[1]), sys.argv[2].split(",")
s = importlib.util.spec_from_file_location("_variant_runner", "scripts/run_v2_ablation.py")
r = importlib.util.module_from_spec(s)
sys.modules["_variant_runner"] = r
s.loader.exec_module(r)
assert Path(malha.__file__).resolve().is_relative_to(Path.cwd().resolve())
out = []
for pool, seed in jobs:
    world = Path(pool) / "clean" / f"seed{seed}"
    res = CliRunner().invoke(app, ["eval", str(world), "--arms", ",".join(arms)])
    if res.exit_code != 0:
        raise SystemExit(f"malha eval failed: {res.output[-400:]}")
    ev = {x["arm"]: str(x["expected_loss_brl"]) for x in json.loads(res.stdout)}
    cfg = r.RunConfig(pool_root=Path(pool))
    rows = [r._scripted_one({"arm": a, "noise": "clean", "seed": seed, "cfg": cfg}) for a in arms]
    bad = [x for x in rows if "error" in x]
    if bad:
        raise SystemExit(f"runner failed: {bad}")
    flag = {}
    if "revenue_field" in r.RunConfig.__dataclass_fields__:
        for f in ("world_json", "company_json"):
            res = CliRunner().invoke(app, ["eval", str(world), "--arms", ",".join(arms),
                                           "--revenue-field", f])
            if res.exit_code != 0:
                raise SystemExit(f"malha eval --revenue-field failed: {res.output[-400:]}")
            cfg2 = r.RunConfig(pool_root=Path(pool), revenue_field=f)
            rows2 = [r._scripted_one({"arm": a, "noise": "clean", "seed": seed, "cfg": cfg2}) for a in arms]
            flag[f] = {"malha_eval_loss": {x["arm"]: str(x["expected_loss_brl"]) for x in json.loads(res.stdout)},
                       "runner": {x["arm"]: {"loss": str(x["neutral_loss"]),
                                             "receita_bruta": x["receita_bruta"]} for x in rows2}}
    out.append({"pool_root": pool, "seed": seed, "malha_eval_loss": ev, "by_flag": flag,
                "runner": {x["arm"]: {"loss": str(x["neutral_loss"]), "receita_bruta": x["receita_bruta"],
                                      "tp_fp_fn": [x["tp"], x["fp"], x["fn"]],
                                      "receita_field": x.get("receita_field")} for x in rows}})
print(json.dumps(out))
'''


# ---------------------------------------------------------------------------
# plumbing
# ---------------------------------------------------------------------------

def _json(rel: str) -> dict:
    return json.loads((REPO / rel).read_text())


def _git(*args: str) -> str:
    p = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip()


def _blob(rel: str) -> str:
    """The git blob id of the working file. Not a sha256 on purpose: D136 finds the
    files that pin a frozen file by its sha256, and this report is not such a pin."""
    return _git("hash-object", rel)


def _load_script(name: str):
    key = f"_rfda_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def _py_env(root: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    return {**env, "PYTHONPATH": str(root / "src"), "PYTHONDONTWRITEBYTECODE": "1"}


def _lines(rel: str):
    for i, ln in enumerate((REPO / rel).read_text().splitlines(), 1):
        if ln.strip():
            yield i, ln, json.loads(ln)


def _money(x) -> str:
    return str(D(str(x)).quantize(D("0.01")))


# ---------------------------------------------------------------------------
# 1. worlds
# ---------------------------------------------------------------------------

def registered_worlds() -> dict[tuple, dict]:
    F = _load_script("posthoc_revenue_field")       # the D124 script reads the two fields
    out = {}
    for name, (pool, _slice) in DESIGNS.items():
        for spec in _json(f"results/v22/design/{name}.json")["worlds"]:
            m = F.measure_world(spec)
            out[(pool, spec["seed"])] = {
                "design": name, "S": m["S"], "L": m["L"], "signature": m["signature"],
                "defects": m["defects"], "spec": spec,
                "moved_by": sorted({str(x["defect_class"]) for x in m["moves"]})}
    return out


def legacy_seeds() -> list[int]:
    seeds = {r["seed"] for rel in V22_FILES for _i, _ln, r in _lines(rel)
             if r.get("pool") == LEGACY_POOL}
    return sorted(seeds)


def legacy_build(tag: str, seeds: list[int], scratch: Path) -> dict[int, dict]:
    root = scratch / f"legacy_{tag}"
    root.mkdir(parents=True)
    tar = subprocess.run(["git", "archive", tag, "src"], cwd=REPO, capture_output=True, check=False)
    if tar.returncode != 0:
        raise RuntimeError(f"tag {tag} cannot be read (git fetch origin 'refs/tags/*:refs/tags/*'): "
                           f"{tar.stderr.decode().strip()}")
    subprocess.run(["tar", "-x", "-C", str(root)], input=tar.stdout, check=True)
    p = subprocess.run([sys.executable, "-c", LEGACY_PROBE, json.dumps(seeds),
                        str(REPO / "scripts" / "posthoc_revenue_field.py")], cwd=root,
                       env=_py_env(root), capture_output=True, text=True, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"legacy build at {tag} failed: {p.stderr[-600:]}")
    return {int(k): v for k, v in json.loads(p.stdout.strip().splitlines()[-1]).items()}


def part_legacy_worlds(scratch: Path) -> tuple[dict, dict[tuple, dict]]:
    seeds = legacy_seeds()
    builds = {t: legacy_build(t, seeds, scratch) for t in LEGACY_TAGS}
    first, *rest = LEGACY_TAGS
    same = all(all(builds[t][s][k] == builds[first][s][k] for k in ("S", "L", "defects", "moved_by"))
               for t in rest for s in seeds)
    sig_rows = Counter()
    for rel in V22_FILES:
        for _i, _ln, r in _lines(rel):
            if r.get("pool") == LEGACY_POOL and "world_signature" in r:
                sig_rows["rows"] += 1
                for t in LEGACY_TAGS:
                    sig_rows[t] += r["world_signature"] == builds[t][r["seed"]]["signature"]
    worlds = {(LEGACY_POOL, s): {"design": LEGACY_POOL, "S": D(b["S"]), "L": D(b["L"]),
                                 "signature": b["signature"], "defects": b["defects"],
                                 "moved_by": b["moved_by"]}
              for s, b in builds[first].items()}
    part = {
        "tags": {t: {"commit": _git("rev-parse", f"{t}^{{commit}}"),
                     "generator_version": sorted({b["gen_version"] for b in builds[t].values()})}
                 for t in LEGACY_TAGS},
        "seeds": [seeds[0], seeds[-1]], "worlds": len(seeds),
        "the_tags_give_the_same_fields_and_defects": same,
        "worlds_where_a_build_without_injection_has_equal_fields":
            sum(b["clean_build_fields_equal"] for b in builds[first].values()),
        "rows_that_carry_a_world_signature": sig_rows["rows"],
        "of_those_rows_whose_signature_is_the_build_of": {t: sig_rows[t] for t in LEGACY_TAGS},
    }
    return part, worlds


def part_worlds(worlds: dict[tuple, dict]) -> dict:
    from malha.eval.loss import (
        CLASS_PRICING,
        INCORRECT_CAP_RATE,
        INCORRECT_RATE,
        PROFILES,
        defect_exposure,
    )
    out: dict[str, dict] = {}
    for (pool, seed), w in sorted(worlds.items()):
        p = out.setdefault(pool, {"worlds": 0, "injected_defects": 0, "by_pricing_basis": Counter(),
                                  "worlds_where_the_fields_differ": 0,
                                  "defects_whose_miss_price_differs": 0,
                                  "of_those_by_pricing_basis": Counter(),
                                  "defects_where_the_cap_binds_on_either_field": 0,
                                  "_headroom": [], "differing_worlds": []})
        p["worlds"] += 1
        rows = []
        for d in w["defects"]:
            basis = CLASS_PRICING.get(d["defect_class"], "presentation")
            p["injected_defects"] += 1
            p["by_pricing_basis"][basis] += 1
            per = {prof: (defect_exposure(d, w["S"], prof), defect_exposure(d, w["L"], prof))
                   for prof in PROFILES}
            differs = any(s != lf for s, lf in per.values())
            if basis.startswith("operation"):
                op = D(d.get("params", {}).get("vl_doc", "0"))
                if op:
                    hr = min(w["S"], w["L"]) * INCORRECT_CAP_RATE / (op * INCORRECT_RATE)
                    p["_headroom"].append(hr)
                    p["defects_where_the_cap_binds_on_either_field"] += hr <= 1
            if differs:
                p["defects_whose_miss_price_differs"] += 1
                p["of_those_by_pricing_basis"][basis] += 1
            rows.append({"defect_class": d["defect_class"], "basis": basis, "differs": differs,
                         "neutral_on_world_json_field": str(per["neutral"][0]),
                         "neutral_on_company_json_field": str(per["neutral"][1]),
                         "company_minus_world_brl": str(per["neutral"][1] - per["neutral"][0]),
                         "same_difference_under_every_profile":
                             len({lf - s for s, lf in per.values()}) == 1})
        if w["S"] != w["L"]:
            p["worlds_where_the_fields_differ"] += 1
            moving = [r for r in rows if r["differs"]]
            p["differing_worlds"].append({
                "seed": seed, "world_json_field": str(w["S"]), "company_json_field": str(w["L"]),
                "company_minus_world_brl": str(w["L"] - w["S"]),
                "injected_classes": [d["defect_class"] for d in w["defects"]],
                "revenue_moved_by": w.get("moved_by"),
                "defects_whose_miss_price_differs": moving,
                "largest_move_of_any_row_brl":
                    str(sum((abs(D(r["company_minus_world_brl"])) for r in moving), D(0))),
                "a_differing_price_is_moved_by_another_defect": (
                    None if w.get("moved_by") is None else
                    any(set(w["moved_by"]) - {r["defect_class"]} for r in moving))})
    for p in out.values():
        hr = p.pop("_headroom")
        p["smallest_cap_to_uncapped_fine_ratio"] = (
            str(min(hr).quantize(D("0.01"))) if hr else None)
        p["by_pricing_basis"] = dict(sorted(p["by_pricing_basis"].items()))
        p["of_those_by_pricing_basis"] = dict(sorted(p["of_those_by_pricing_basis"].items()))
        p["seeds_where_the_fields_differ"] = [w["seed"] for w in p["differing_worlds"]]
        p["seeds_with_a_defect_whose_miss_price_differs"] = [
            w["seed"] for w in p["differing_worlds"] if w["defects_whose_miss_price_differs"]]
    return out


# ---------------------------------------------------------------------------
# 2. rows
# ---------------------------------------------------------------------------

def _pool_of(rel: str, r: dict, legacy: set[int]) -> str | None:
    if "pool" in r:
        return r["pool"]
    return LEGACY_POOL if rel in V2_FILES and r["seed"] in legacy else None


def part_rows(worlds: dict[tuple, dict]) -> dict:
    from malha.eval.loss import CLASS_PRICING, PRESENTATION_RATE, PROFILES, REWORK_COST
    from malha.eval.scorer import score
    legacy = {s for (p, s) in worlds if p == LEGACY_POOL}
    groups: dict[tuple, Counter] = defaultdict(Counter)
    per_world: dict[tuple, dict] = {}
    cells: dict[tuple, list] = {}
    moved = []
    for rel in V22_FILES + V2_FILES:
        for i, ln, r in _lines(rel):
            pool = _pool_of(rel, r, legacy)
            c = groups[(rel, pool)]
            c["lines"] += 1
            if "error" in r or not {"defects", "findings", "receita_bruta"} <= set(r):
                c["lines_without_defects_findings_and_revenue"] += 1
                continue
            w = worlds.get((pool, r["seed"]))
            if w is None:
                c["rows_whose_world_is_not_rebuilt"] += 1
                continue
            c["rows"] += 1
            c["defects_equal_the_rebuilt_world"] += r["defects"] == w["defects"]
            c["store_the_world_json_field"] += D(r["receita_bruta"]) == w["S"]
            c["store_the_company_json_field_of_a_differing_world"] += (
                w["S"] != w["L"] and D(r["receita_bruta"]) == w["L"])
            on = {p: (score(r["defects"], r["findings"], w["S"], p),
                      score(r["defects"], r["findings"], w["L"], p)) for p in PROFILES}
            s, lf = on["neutral"]
            if "neutral_loss" in r:
                c["carry_a_stored_loss"] += 1
                c["stored_loss_reproduced_on_the_world_json_field"] += (
                    _money(s["expected_loss_brl"]) == _money(r["neutral_loss"]))
                c["stored_loss_reproduced_on_the_company_json_field"] += (
                    _money(lf["expected_loss_brl"]) == _money(r["neutral_loss"]))
                ok_s = _money(s["expected_loss_brl"]) == _money(r["neutral_loss"])
                ok_l = _money(lf["expected_loss_brl"]) == _money(r["neutral_loss"])
                c["stored_loss_given_on_the_company_json_field_only"] += ok_l and not ok_s
                if not ok_s:
                    # D028: the head scorer does not count a redundant finding as a false positive
                    c["stored_loss_not_given_on_the_world_json_field"] += 1
                    extra = r["fp"] - s["fp"]
                    c["of_those_off_by_the_rework_price_of_stored_false_positives"] += (
                        extra > 0 and (r["tp"], r["fn"]) == (s["tp"], s["fn"])
                        and D(str(r["neutral_loss"])) - D(str(s["expected_loss_brl"]))
                        == REWORK_COST * extra)
            delta = {p: D(str(b["expected_loss_brl"])) - D(str(a["expected_loss_brl"]))
                     for p, (a, b) in on.items()}
            missed = [d["defect_class"] for k, d in enumerate(r["defects"])
                      if k not in set(s["matched_defects"])]
            n_pres = sum(CLASS_PRICING.get(m, "presentation") == "presentation" for m in missed)
            q = D("0.01")
            predicted = n_pres * ((w["L"] * PRESENTATION_RATE).quantize(q)
                                  - (w["S"] * PRESENTATION_RATE).quantize(q))
            c["difference_equals_the_missed_presentation_defects_alone"] += (
                predicted == delta["neutral"])
            c["same_difference_under_every_profile"] += len(set(delta.values())) == 1
            cell = cells.setdefault((rel, pool, r["noise"], r["arm"]), [0, D(0), D(0)])
            cell[0] += 1
            cell[1] += D(str(s["expected_loss_brl"]))
            cell[2] += D(str(lf["expected_loss_brl"]))
            if w["S"] != w["L"]:
                c["rows_of_a_differing_world"] += 1
            if delta["neutral"]:
                c["rows_whose_loss_moves"] += 1
                pw = per_world.setdefault((rel, pool, r["seed"]),
                                          {"rows": 0, "deltas": [], "arms": set()})
                pw["rows"] += 1
                pw["deltas"].append(delta["neutral"])
                pw["arms"].add(r["arm"])
                moved.append({"file": rel, "line": i, "pool": pool, "seed": r["seed"],
                              "noise": r["noise"], "arm": r["arm"], "episode": r["episode"],
                              "on_world_json_field": _money(s["expected_loss_brl"]),
                              "on_company_json_field": _money(lf["expected_loss_brl"]),
                              "company_minus_world_brl": str(delta["neutral"]),
                              "missed_presentation_classes": [
                                  m for m in missed
                                  if CLASS_PRICING.get(m, "presentation") == "presentation"],
                              "line_sha256": hashlib.sha256(ln.encode()).hexdigest()})
    by_group = []
    for (rel, pool), c in sorted(groups.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        ds = [D(m["company_minus_world_brl"]) for m in moved if (m["file"], m["pool"]) == (rel, pool)]
        mine = {k: v for k, v in cells.items() if k[:2] == (rel, pool)}
        by_group.append({
            "file": rel, "pool": pool, **{k: c[k] for k in (
                "lines", "lines_without_defects_findings_and_revenue",
                "rows_whose_world_is_not_rebuilt", "rows", "defects_equal_the_rebuilt_world",
                "store_the_world_json_field", "store_the_company_json_field_of_a_differing_world",
                "carry_a_stored_loss", "stored_loss_reproduced_on_the_world_json_field",
                "stored_loss_reproduced_on_the_company_json_field",
                "stored_loss_given_on_the_company_json_field_only",
                "stored_loss_not_given_on_the_world_json_field",
                "of_those_off_by_the_rework_price_of_stored_false_positives",
                "rows_of_a_differing_world",
                "rows_whose_loss_moves", "difference_equals_the_missed_presentation_defects_alone",
                "same_difference_under_every_profile")},
            "seeds_of_rows_that_move": sorted({m["seed"] for m in moved
                                               if (m["file"], m["pool"]) == (rel, pool)}),
            "smallest_move_brl": str(min(ds, key=abs)) if ds else None,
            "largest_move_brl": str(max(ds, key=abs)) if ds else None,
            "sum_of_moves_brl": str(sum(ds, D(0))),
            "noise_arm_cells": len(mine),
            "noise_arm_cells_whose_summed_loss_moves": sum(v[1] != v[2] for v in mine.values()),
            "largest_move_of_a_cell_mean_brl": _money(max(
                (abs(v[2] - v[1]) / v[0] for v in mine.values()), default=D(0)))})
    worlds_moved = [{"file": rel, "pool": pool, "seed": seed, "rows_that_move": v["rows"],
                     "arms": len(v["arms"]),
                     "moves_brl": sorted({str(x) for x in v["deltas"]}, key=D)}
                    for (rel, pool, seed), v in sorted(per_world.items(), key=lambda kv: kv[0])]
    return {"by_file_and_pool": by_group, "moved_rows_by_world": worlds_moved, "moved_rows": moved}


def part_agreement(rows: dict, worlds_part: dict) -> dict:
    """The registered-design part of this report against the committed D124 report."""
    rep = _json(FIELD_REPORT)
    theirs = {(m["file"], m["seed"], m["noise"], m["arm"], m["episode"],
               m["company_minus_world_brl"])
              for part in rep["C_committed_rows"].values() for m in part["moved_rows"]}
    pools = {v[0] for v in DESIGNS.values()}
    mine = {(m["file"], m["seed"], m["noise"], m["arm"], m["episode"], m["company_minus_world_brl"])
            for m in rows["moved_rows"] if m["pool"] in pools}
    their_w = {(part["pool"], w["seed"], w["world_json_truth_fields_receita_bruta"],
                w["company_json_receita_bruta_periodo"])
               for part in rep["A_fields"].values() for w in part["differing_worlds"]}
    my_w = {(pool, w["seed"], w["world_json_field"], w["company_json_field"])
            for pool in pools for w in worlds_part[pool]["differing_worlds"]}
    return {"report": FIELD_REPORT,
            "moved_rows_of_the_registered_designs_here": len(mine),
            "moved_rows_in_the_report": len(theirs), "the_same_rows_and_differences": mine == theirs,
            "differing_worlds_here": len(my_w), "differing_worlds_in_the_report": len(their_w),
            "the_same_worlds_and_fields": my_w == their_w}


# ---------------------------------------------------------------------------
# 3. the legacy contrasts
# ---------------------------------------------------------------------------

def _v2_pair(key: str) -> tuple[str, str] | None:
    head, _, tail = key.partition("_minus_")
    if head not in V2_PREFIX or not tail:
        return None
    if head in V2_SUFFIX_ARM:            # "<x>_minus_<y>+<family>|<noise>"
        fam = tail.split("+", 1)[1]
        return f"{V2_PREFIX[head]}+{fam}", f"{V2_SUFFIX_ARM[head]}+{fam}"
    noise = tail.rsplit("|", 1)[1]
    return f"{V2_PREFIX[head]}|{noise}", tail


def part_legacy_contrasts(worlds: dict[tuple, dict]) -> dict:
    T = _load_script("build_v2_tables")
    T.ROOT = REPO / "results" / "v2"
    committed = _json(V2_ANALYSIS)["contrasts"]
    rows = T.load_rows()
    on_l = [{**r, "receita_bruta": str(worlds[(LEGACY_POOL, r["seed"])]["L"])} for r in rows]
    wm = {"stored": T.world_means(rows, "neutral", D(250)),
          "company_json": T.world_means(on_l, "neutral", D(250))}
    out, c = [], Counter()
    for key, was in committed.items():
        pair = _v2_pair(key)
        if pair is None or any(k not in wm["stored"] for k in pair):
            c["not_recomputed"] += 1
            continue
        a, b = pair
        s = T.paired_bootstrap(wm["stored"][a], wm["stored"][b])
        lf = T.paired_bootstrap(wm["company_json"][a], wm["company_json"][b])
        ok = s is not None and s["point"] == was["point"] and s["ci95"] == was["ci95"]
        c["recomputed"] += 1
        c["reproduced_on_the_stored_revenue"] += ok
        moves = lf["point"] != s["point"]
        same = (lf["excludes_zero"] == s["excludes_zero"]
                and (lf["point"] > 0) == (s["point"] > 0))
        c["point_moves"] += moves
        c["same_sign_and_same_interval_reading"] += same
        if moves or not same or not ok:
            out.append({"contrast": key, "a": a, "b": b, "n_worlds": s["n_worlds"],
                        "committed_point": was["point"], "committed_ci95": was["ci95"],
                        "reproduced_on_the_stored_revenue": ok,
                        "on_company_json_field": {k: lf[k] for k in ("point", "ci95", "excludes_zero")},
                        "excludes_zero_committed": was["excludes_zero"],
                        "point_moves_by_brl": lf["point"] - s["point"],
                        "same_sign_and_same_interval_reading": same})
    grid = Counter()
    largest = 0.0
    for cell, by_seed in wm["stored"].items():
        other = wm["company_json"][cell]
        ms, ml = (sum(m.values()) / len(m) for m in (by_seed, other))
        grid["cells"] += 1
        grid["cells_whose_mean_moves"] += ms != ml
        largest = max(largest, abs(float(ml - ms)))
    return {"analysis": V2_ANALYSIS, "block": "contrasts", "profile": "neutral", "rework_brl": "250",
            "rows_loaded": len(rows), "contrasts_in_the_block": len(committed),
            "contrasts_recomputed": c["recomputed"], "contrasts_not_recomputed": c["not_recomputed"],
            "reproduced_on_the_stored_revenue": c["reproduced_on_the_stored_revenue"],
            "contrasts_whose_point_moves_on_the_company_json_field": c["point_moves"],
            "contrasts_with_the_same_sign_and_interval_reading":
                c["same_sign_and_same_interval_reading"],
            "largest_move_of_a_point_brl": max((abs(x["point_moves_by_brl"]) for x in out),
                                               default=0.0),
            "arm_noise_cells": grid["cells"],
            "arm_noise_cells_whose_mean_moves": grid["cells_whose_mean_moves"],
            "largest_move_of_a_cell_mean_brl": largest,
            "contrasts_that_move": out}


# ---------------------------------------------------------------------------
# 4. the two paths, on every registered world where the fields differ
# ---------------------------------------------------------------------------

def part_paths(worlds: dict[tuple, dict], scratch: Path) -> dict:
    from malha.forge.generator import build_world, emit, world_hash
    O = _load_script("revenue_field_owner_decision")
    targets = [(pool, seed, w) for (pool, seed), w in sorted(worlds.items())
               if pool != LEGACY_POOL and w["S"] != w["L"]]
    jobs, hashes_ok = [], 0
    for pool, seed, w in targets:
        slice_ = DESIGNS[w["design"]][1]
        root = scratch / f"pool_{slice_}"
        d = root / "clean" / f"seed{seed}"
        spec = w["spec"]
        emit(build_world(seed, defect_classes=spec["defect_classes"],
                         lexical_profile=spec["lexical_profile"]), d, scan_noise="clean")
        manifest = _json(f"results/v22/pool/{slice_}/POOL_MANIFEST.json")
        hashes_ok += world_hash(d) == manifest["world_hashes"][f"clean/seed{seed}"]
        jobs.append((str(root), seed, pool))
    committed: dict[tuple, dict] = {}
    for rel in V22_FILES:
        for _i, _ln, r in _lines(rel):
            if (r.get("noise") == "clean" and r.get("arm") in PATH_ARMS and "error" not in r
                    and (r.get("pool"), r["seed"]) in {(p, s) for p, s, _w in targets}):
                committed[(r["pool"], r["seed"], r["arm"])] = r
    out = {}
    frozen_eval: dict[tuple, str] = {}
    for name, what in PATH_VARIANTS.items():
        v = O.make_variant(scratch / f"variant_{name}", O.VARIANTS[name])
        p = subprocess.run([sys.executable, "-c", PATH_PROBE,
                            json.dumps([[j[0], j[1]] for j in jobs]), ",".join(PATH_ARMS)],
                           cwd=v, env=_py_env(v), capture_output=True, text=True, check=False)
        if p.returncode != 0:
            raise RuntimeError(f"path probe failed in {name}: {(p.stderr or p.stdout)[-800:]}")
        res = json.loads(p.stdout.strip().splitlines()[-1])
        c = Counter()
        not_rep = []
        for (_root, seed, pool), got in zip(jobs, res, strict=True):
            for arm in PATH_ARMS:
                was, run = committed[(pool, seed, arm)], got["runner"][arm]
                c["rows"] += 1
                loss_ok = _money(run["loss"]) == _money(was["neutral_loss"])
                c["runner_default_gives_the_committed_loss"] += loss_ok
                c["runner_default_gives_the_committed_revenue"] += (
                    run["receita_bruta"] == was["receita_bruta"])
                c["runner_default_gives_the_committed_counts"] += (
                    run["tp_fp_fn"] == [was["tp"], was["fp"], was["fn"]])
                c["malha_eval_default_gives_the_committed_loss"] += (
                    _money(got["malha_eval_loss"][arm]) == _money(was["neutral_loss"]))
                c["entry_points_agree_by_default"] += (
                    _money(got["malha_eval_loss"][arm]) == _money(run["loss"]))
                if name == "frozen":
                    frozen_eval[(pool, seed, arm)] = _money(got["malha_eval_loss"][arm])
                else:
                    fw, fc = got["by_flag"]["world_json"], got["by_flag"]["company_json"]
                    c["runner_with_the_world_json_flag_gives_the_committed_loss_and_revenue"] += (
                        _money(fw["runner"][arm]["loss"]) == _money(was["neutral_loss"])
                        and fw["runner"][arm]["receita_bruta"] == was["receita_bruta"])
                    c["malha_eval_with_the_world_json_flag_gives_the_committed_loss"] += (
                        _money(fw["malha_eval_loss"][arm]) == _money(was["neutral_loss"]))
                    c["malha_eval_with_the_company_json_flag_gives_the_frozen_default"] += (
                        _money(fc["malha_eval_loss"][arm]) == frozen_eval[(pool, seed, arm)])
                    c["entry_points_agree_under_each_flag"] += all(
                        _money(x["malha_eval_loss"][arm]) == _money(x["runner"][arm]["loss"])
                        for x in (fw, fc))
                if not loss_ok:
                    not_rep.append({"pool": pool, "seed": seed, "arm": arm,
                                    "committed_loss": _money(was["neutral_loss"]),
                                    "runner_default_loss": _money(run["loss"])})
        out[name] = {"what": what, "patches": O.VARIANTS[name], **dict(c),
                     "rows_the_runner_default_does_not_reproduce": not_rep}
    return {"worlds": [{"pool": p, "seed": s} for p, s, _w in targets],
            "worlds_emitted": len(targets),
            "emitted_world_hash_equals_the_committed_pool_manifest": hashes_ok,
            "scan_noise": "clean", "arms": list(PATH_ARMS), "variants": out}


# ---------------------------------------------------------------------------
# 5. the decision analysis
# ---------------------------------------------------------------------------

def part_decision(worlds_part: dict, rows: dict, legacy: dict, contrasts: dict, paths: dict) -> dict:
    base = _json(BASE_REPORT)
    groups = rows["by_file_and_pool"]
    hyp = base["hypotheses"]
    cond = {
        "every_rescored_row_stores_the_world_json_field":
            all(g["store_the_world_json_field"] == g["rows"] for g in groups),
        "no_rescored_row_stores_the_company_json_field_of_a_differing_world":
            not any(g["store_the_company_json_field_of_a_differing_world"] for g in groups),
        "every_stored_loss_is_reproduced_on_the_world_json_field":
            all(g["stored_loss_reproduced_on_the_world_json_field"] == g["carry_a_stored_loss"]
                for g in groups),
        "no_stored_loss_is_given_on_the_company_json_field_only":
            not any(g["stored_loss_given_on_the_company_json_field_only"] for g in groups),
        "every_stored_loss_not_reproduced_is_off_by_the_rework_price_of_stored_false_positives":
            all(g["of_those_off_by_the_rework_price_of_stored_false_positives"]
                == g["stored_loss_not_given_on_the_world_json_field"] for g in groups),
        "path_C_reproduces_every_committed_row_priced_with_the_world_json_flag":
            paths["variants"]["C"]["runner_with_the_world_json_flag_gives_the_committed_loss_and_revenue"]
            == paths["variants"]["C"]["rows"],
        "every_difference_is_the_missed_presentation_defects_alone":
            all(g["difference_equals_the_missed_presentation_defects_alone"] == g["rows"]
                for g in groups),
        "the_difference_is_the_same_under_every_profile":
            all(g["same_difference_under_every_profile"] == g["rows"] for g in groups),
        "the_cap_binds_on_no_defect":
            not any(p["defects_where_the_cap_binds_on_either_field"] for p in worlds_part.values()),
        "the_legacy_worlds_are_the_committed_ones":
            legacy["the_tags_give_the_same_fields_and_defects"]
            and legacy["of_those_rows_whose_signature_is_the_build_of"][LEGACY_TAGS[0]]
            == legacy["rows_that_carry_a_world_signature"]
            and all(g["defects_equal_the_rebuilt_world"] == g["rows"] for g in groups),
        "every_registered_reading_is_the_same_on_both_fields":
            all(h["same_reading_as_registered"] for h in hyp.values()),
        "every_legacy_contrast_is_reproduced_on_the_stored_revenue":
            contrasts["reproduced_on_the_stored_revenue"] == contrasts["contrasts_recomputed"],
        "every_legacy_contrast_keeps_its_sign_and_interval_reading":
            contrasts["contrasts_with_the_same_sign_and_interval_reading"]
            == contrasts["contrasts_recomputed"],
        "path_W_default_reproduces_every_committed_row_priced":
            paths["variants"]["W"]["runner_default_gives_the_committed_loss"]
            == paths["variants"]["W"]["rows"]
            and paths["variants"]["W"]["runner_default_gives_the_committed_revenue"]
            == paths["variants"]["W"]["rows"],
        "path_C_default_reproduces_every_committed_row_priced":
            paths["variants"]["C"]["runner_default_gives_the_committed_loss"]
            == paths["variants"]["C"]["rows"]
            and paths["variants"]["C"]["runner_default_gives_the_committed_revenue"]
            == paths["variants"]["C"]["rows"],
        "both_paths_make_the_entry_points_agree_by_default":
            all(paths["variants"][k]["entry_points_agree_by_default"] == paths["variants"][k]["rows"]
                for k in ("W", "C")),
        "on_the_company_json_field_a_miss_price_is_moved_by_another_defect":
            any(w["a_differing_price_is_moved_by_another_defect"]
                for p in worlds_part.values() for w in p["differing_worlds"]),
    }
    measured = [k for k in ("every_rescored_row_stores_the_world_json_field",
                            "no_stored_loss_is_given_on_the_company_json_field_only",
                            "every_stored_loss_not_reproduced_is_off_by_the_rework_price_of_stored_false_positives",
                            "the_legacy_worlds_are_the_committed_ones",
                            "every_legacy_contrast_is_reproduced_on_the_stored_revenue")]
    sound = all(cond[k] for k in measured)
    no_reading_moves = (cond["every_registered_reading_is_the_same_on_both_fields"]
                        and cond["every_legacy_contrast_keeps_its_sign_and_interval_reading"])
    w_only = (cond["path_W_default_reproduces_every_committed_row_priced"]
              and not cond["path_C_default_reproduces_every_committed_row_priced"])
    if not sound:
        rec = {"state": "insufficient",
               "now": None, "at_the_next_authorised_edit_of_src": None,
               "why": "A check this analysis rests on does not hold; see `conditions`."}
    elif w_only:
        rec = {"state": "recommendation", "now": "K", "at_the_next_authorised_edit_of_src": "W",
               "why": "computed conditions; see `conditions` and section 7 of the document"}
    else:
        rec = {"state": "insufficient", "now": "K", "at_the_next_authorised_edit_of_src": None,
               "why": "The measured paths do not separate W from C."}
    return {"conditions": cond, "the_checks_the_analysis_rests_on": measured,
            "the_checks_hold": sound, "no_committed_reading_depends_on_the_field": no_reading_moves,
            "recommendation": rec,
            "status": "the lane's reading, not a ruling; the owner decides (D136, resolution 1)",
            "evidence_that_is_insufficient": [
                ("Which field Lei 8.218/1991 art. 12 means. It is a legal judgment; no tax "
                "professional reviewed this report, and no measurement here bears on it."),
                ("The v1 tables. `malha rollout` wrote them on the company.json field and their "
                "committed files do not store the findings of each episode, so they cannot be "
                "rescored on the other field from the tree."),
                ("The paths on a scan-noise world, on an arm that needs a provider, and on the "
                "legacy pool: the head runner is not the runner that priced the legacy rows."),
                ("Whether a future pool would put a presentation-priced defect in a world whose "
                "revenue an injection moves more often than the committed pools do."),
            ]}


# ---------------------------------------------------------------------------
# build, render, check
# ---------------------------------------------------------------------------

def build(scratch: Path | None = None) -> dict:
    own = scratch is None
    if own:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="rfda_", dir=SCRATCH))
    try:
        worlds = registered_worlds()
        legacy, legacy_worlds = part_legacy_worlds(scratch)
        worlds.update(legacy_worlds)
        worlds_part = part_worlds(worlds)
        rows = part_rows(worlds)
        contrasts = part_legacy_contrasts(worlds)
        paths = part_paths(worlds, scratch)
    finally:
        if own:
            shutil.rmtree(scratch, ignore_errors=True)
    return {
        "_schema": SCHEMA,
        "_note": "generated by " + SCRIPT + "; post hoc, not registered; no frozen file is "
                 "edited, no committed row is repriced, no patch is applied to the tree",
        "decision": DECISION, "lane": LANE, "builds_on": list(BUILDS_ON),
        "fields": {"world_json": "world.json truth_fields.receita_bruta (the registered runner)",
                   "company_json": "truth/company.json receita_bruta_periodo (CONTRACTS.md, "
                                   "malha eval, malha rollout)"},
        "inputs_git_blob": {rel: _blob(rel) for rel in INPUTS},
        "legacy_pool": legacy,
        "worlds": worlds_part,
        "rows": rows,
        "agreement_with_the_committed_report": part_agreement(rows, worlds_part),
        "legacy_contrasts": contrasts,
        "paths": paths,
        "decision_analysis": part_decision(worlds_part, rows, legacy, contrasts, paths),
    }


def _dump(rep: dict) -> str:
    return json.dumps(rep, indent=1, sort_keys=True, default=str) + "\n"


def _yn(b) -> str:
    return "n/a" if b is None else "yes" if b else "no"


def _n(xs) -> str:
    xs = list(xs)
    return ", ".join(f"`{x}`" if isinstance(x, str) else str(x) for x in xs) if xs else "none"


def _brl(x) -> str:
    return f"{float(x):+,.2f}"


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(c) for c in r) + " |" for r in rows)]


def render(rep: dict) -> str:
    w, rows, leg, con, paths, da = (rep["worlds"], rep["rows"], rep["legacy_pool"],
                                    rep["legacy_contrasts"], rep["paths"], rep["decision_analysis"])
    agree = rep["agreement_with_the_committed_report"]
    L = [f"# The revenue field: the decision analysis (post hoc, {rep['decision']})", "",
         (f"Generated by `{SCRIPT}` from `{OUT}`. Not edited by hand. Not registered. Nothing "
          "here is applied: no frozen file is edited, no committed row is repriced, no provider "
          "is called. It deepens " + ", ".join(rep["builds_on"]) + " and does not replace them."),
         "",
         f"- world.json field: {rep['fields']['world_json']}",
         f"- company.json field: {rep['fields']['company_json']}",
         "", "## 1. What was open and what is measured here", "",
         ("D136 said it had not shown: a pool other than the two registered designs, a loss "
          "profile other than `neutral`, and an option on a world other than the one it priced. "
          "Here every committed row that stores its defects, its findings and its revenue is "
          "scored again by the frozen scorer on each field under every loss profile; the legacy "
          "pool is rebuilt from the source of the tags; the legacy contrasts are recomputed on "
          "each field; and the two paths are priced on every registered world where the fields "
          "differ."),
         "", "## 2. The worlds, by pool", ""]
    L += _table(["pool", "worlds", "injected defects", "fields differ (seeds)",
                 "defects whose miss price differs", "of those, pricing basis",
                 "defects where the cap binds", "smallest cap / uncapped fine"],
                [[f"`{pool}`", p["worlds"], p["injected_defects"],
                  f"{p['worlds_where_the_fields_differ']} ({_n(p['seeds_where_the_fields_differ'])})",
                  (f"{p['defects_whose_miss_price_differs']} (seeds "
                  f"{_n(p['seeds_with_a_defect_whose_miss_price_differs'])})"),
                  ", ".join(f"{k} {v}" for k, v in p["of_those_by_pricing_basis"].items()) or "none",
                  p["defects_where_the_cap_binds_on_either_field"],
                  p["smallest_cap_to_uncapped_fine_ratio"]] for pool, p in w.items()])
    L += ["",
          (f"The legacy pool (`{LEGACY_POOL}`, seeds {leg['seeds'][0]} to {leg['seeds'][1]}) is "
           "built by the source of " + " and ".join(
               f"`{t}` (`{v['commit'][:12]}`, generator {_n(v['generator_version'])})"
               for t, v in leg["tags"].items())
           + f". The tags give the same fields and defects: "
           f"{_yn(leg['the_tags_give_the_same_fields_and_defects'])}. Committed rows that carry "
           f"a world signature: {leg['rows_that_carry_a_world_signature']}; of those equal to "
           "the build of " + ", ".join(f"`{t}`: {n}" for t, n in
                                       leg["of_those_rows_whose_signature_is_the_build_of"].items())
           + ". Legacy worlds whose build without injection has equal fields: "
           f"{leg['worlds_where_a_build_without_injection_has_equal_fields']} of {leg['worlds']}."),
          "", "Worlds where a missed defect is priced differently:", ""]
    L += _table(["pool", "seed", "world.json", "company.json", "company - world (BRL)",
                 "revenue moved by", "defect whose miss price differs", "its price moves by (BRL)",
                 "moved by a defect other than itself"],
                [[f"`{pool}`", x["seed"], x["world_json_field"], x["company_json_field"],
                  x["company_minus_world_brl"], _n(x["revenue_moved_by"] or []),
                  _n(d["defect_class"] for d in x["defects_whose_miss_price_differs"]),
                  ", ".join(d["company_minus_world_brl"] for d in x["defects_whose_miss_price_differs"]),
                  _yn(x["a_differing_price_is_moved_by_another_defect"])]
                 for pool, p in w.items() for x in p["differing_worlds"]
                 if x["defects_whose_miss_price_differs"]])
    L += ["", "## 3. The committed rows, scored again on each field", ""]
    L += _table(["file", "pool", "lines", "rows scored", "defects equal the rebuilt world",
                 "store the world.json field", "rows of a differing world", "rows whose loss moves",
                 "seeds", "smallest / largest move (BRL)", "sum of moves (BRL)",
                 "cells whose sum moves", "largest move of a cell mean (BRL)",
                 "same move under every profile", "move = missed presentation defects alone"],
                [[f"`{g['file']}`", f"`{g['pool']}`", g["lines"], g["rows"],
                  g["defects_equal_the_rebuilt_world"], g["store_the_world_json_field"],
                  g["rows_of_a_differing_world"], g["rows_whose_loss_moves"],
                  _n(g["seeds_of_rows_that_move"]),
                  f"{g['smallest_move_brl']} / {g['largest_move_brl']}" if g["rows_whose_loss_moves"] else "none",
                  g["sum_of_moves_brl"],
                  f"{g['noise_arm_cells_whose_summed_loss_moves']} of {g['noise_arm_cells']}",
                  g["largest_move_of_a_cell_mean_brl"], g["same_difference_under_every_profile"],
                  g["difference_equals_the_missed_presentation_defects_alone"]]
                 for g in rows["by_file_and_pool"]])
    L += ["",
          ("Lines not scored carry an error or do not store their defects, findings and revenue. "
           "The legacy rows of `results/v22/episodes_v22.jsonl` are copies of rows that also "
           "sit under `results/v2/`; the files are counted separately and not added."),
          "",
          (f"Against the committed D124 report (`{agree['report']}`), registered designs only: "
           f"rows that move here {agree['moved_rows_of_the_registered_designs_here']}, in the "
           f"report {agree['moved_rows_in_the_report']}, the same rows and differences: "
           f"{_yn(agree['the_same_rows_and_differences'])}; differing worlds here "
           f"{agree['differing_worlds_here']}, in the report {agree['differing_worlds_in_the_report']}, "
           f"the same worlds and fields: {_yn(agree['the_same_worlds_and_fields'])}."),
          "", "Stored losses and the head scorer:", ""]
    L += _table(["file", "pool", "rows with a stored loss", "given on the world.json field",
                 "given on the company.json field", "given on the company.json field only",
                 "not given on the world.json field",
                 "of those, off by the rework price of stored false positives"],
                [[f"`{g['file']}`", f"`{g['pool']}`", g["carry_a_stored_loss"],
                  g["stored_loss_reproduced_on_the_world_json_field"],
                  g["stored_loss_reproduced_on_the_company_json_field"],
                  g["stored_loss_given_on_the_company_json_field_only"],
                  g["stored_loss_not_given_on_the_world_json_field"],
                  g["of_those_off_by_the_rework_price_of_stored_false_positives"]]
                 for g in rows["by_file_and_pool"]])
    L += ["",
          ("D028 stopped counting a redundant finding as a false positive, and episodes store "
           "the loss as it was scored when they were written. The last column counts the rows "
           "where the stored loss is the head loss plus the rework price of the false positives "
           "the stored row counts and the head scorer does not, with the same hits and misses. "
           "The tables of `results/v2/` are built by scoring the rows again, not from the "
           "stored loss (section 4)."),
          "", "Rows that move, by world:", ""]
    L += _table(["file", "pool", "seed", "rows that move", "arms", "move (BRL)"],
                [[f"`{x['file']}`", f"`{x['pool']}`", x["seed"], x["rows_that_move"], x["arms"],
                  ", ".join(x["moves_brl"])] for x in rows["moved_rows_by_world"]])
    L += ["", f"Every row whose loss differs between the fields ({len(rows['moved_rows'])} lines):", ""]
    L += _table(["file", "line", "pool", "seed", "noise", "arm", "episode", "on world.json field",
                 "on company.json field", "difference", "missed presentation class",
                 "line sha256 (first 12)"],
                [[f"`{m['file']}`", m["line"], f"`{m['pool']}`", m["seed"], m["noise"],
                  f"`{m['arm']}`", m["episode"], m["on_world_json_field"],
                  m["on_company_json_field"], m["company_minus_world_brl"],
                  _n(m["missed_presentation_classes"]), f"`{m['line_sha256'][:12]}`"]
                 for m in rows["moved_rows"]])
    L += ["", "## 4. The legacy contrasts on each field", "",
          (f"The `{con['block']}` block of `{con['analysis']}` (profile `{con['profile']}`, "
           f"rework {con['rework_brl']}), recomputed by the functions of "
           f"`scripts/build_v2_tables.py` from {con['rows_loaded']} rows. Contrasts in the block: "
           f"{con['contrasts_in_the_block']}; recomputed: {con['contrasts_recomputed']}; "
           f"reproduced on the stored revenue (point and interval): "
           f"{con['reproduced_on_the_stored_revenue']}; point moves on the company.json field: "
           f"{con['contrasts_whose_point_moves_on_the_company_json_field']}; same sign and same "
           f"reading of the interval against zero: "
           f"{con['contrasts_with_the_same_sign_and_interval_reading']}. Arm-by-noise cells: "
           f"{con['arm_noise_cells']}; cells whose mean moves: "
           f"{con['arm_noise_cells_whose_mean_moves']}; largest move of a cell mean: "
           f"{_brl(con['largest_move_of_a_cell_mean_brl'])} BRL."), ""]
    L += _table(["contrast", "worlds", "committed point", "on company.json field", "moves by (BRL)",
                 "committed interval", "interval on company.json field", "same reading"],
                [[f"`{x['contrast']}`", x["n_worlds"], f"{x['committed_point']:.2f}",
                  f"{x['on_company_json_field']['point']:.2f}", _brl(x["point_moves_by_brl"]),
                  "[" + ", ".join(f"{v:.2f}" for v in x["committed_ci95"]) + "]",
                  "[" + ", ".join(f"{v:.2f}" for v in x["on_company_json_field"]["ci95"]) + "]",
                  _yn(x["same_sign_and_same_interval_reading"])] for x in con["contrasts_that_move"]])
    L += ["", "## 5. The two paths, on every registered world where the fields differ", "",
          (f"Worlds emitted: {paths['worlds_emitted']} ("
           + ", ".join(f"`{x['pool']}` {x['seed']}" for x in paths["worlds"])
           + f"); emitted hash equals the committed pool manifest: "
           f"{paths['emitted_world_hash_equals_the_committed_pool_manifest']}. Scan noise "
           f"`{paths['scan_noise']}`, arms {_n(paths['arms'])}. Each cell is a count of the "
           f"{paths['variants']['frozen']['rows']} world-arm rows."), ""]
    keys = ["runner_default_gives_the_committed_loss", "runner_default_gives_the_committed_revenue",
            "runner_default_gives_the_committed_counts", "malha_eval_default_gives_the_committed_loss",
            "entry_points_agree_by_default",
            "runner_with_the_world_json_flag_gives_the_committed_loss_and_revenue",
            "malha_eval_with_the_world_json_flag_gives_the_committed_loss",
            "malha_eval_with_the_company_json_flag_gives_the_frozen_default",
            "entry_points_agree_under_each_flag"]
    L += _table(["", *(f"{k}: {v['what']}" for k, v in paths["variants"].items())],
                [[k.replace("_", " "), *(v.get(k, "no flag") for v in paths["variants"].values())]
                 for k in keys])
    L += [""]
    for k, v in paths["variants"].items():
        for x in v["rows_the_runner_default_does_not_reproduce"]:
            L.append(f"- {k}: `{x['pool']}` seed {x['seed']} `{x['arm']}`: committed "
                     f"{x['committed_loss']}, runner default {x['runner_default_loss']}.")
    L += ["", (f"The path drafts are `{PATHS_DIR}/PATH_W.md` and `{PATHS_DIR}/PATH_C.md`; the "
               "patches they name are the D136 draft's and are applied to scratch copies only."),
          "", "## 6. The conditions the reading rests on", ""]
    L += _table(["condition", "holds", "the analysis rests on it"],
                [[k.replace("_", " "), _yn(v), "yes" if k in da["the_checks_the_analysis_rests_on"] else ""]
                 for k, v in da["conditions"].items()])
    rec = da["recommendation"]
    L += ["", "## 7. The reading", "", f"Status: {da['status']}.", ""]
    if rec["state"] == "recommendation":
        L += [(f"Now: **{rec['now']}** (the tree as it is). At the next edit of `src/` that the "
               f"owner authorises for another reason: **{rec['at_the_next_authorised_edit_of_src']}**. "
               "This is D136's recommendation. What is added here is that the conditions it "
               "rests on were computed on the legacy pool, under every loss profile and on "
               "every registered world where the fields differ (section 6)."), ""]
    else:
        L += [f"No recommendation: {rec['why']}", ""]
    L += [f"- The checks the analysis rests on hold: {_yn(da['the_checks_hold'])}.",
          ("- No committed reading depends on the field (the five registered readings per the "
           f"committed report, and the sign and interval reading of every legacy contrast): "
           f"{_yn(da['no_committed_reading_depends_on_the_field'])}."),
          ("- The paths differ in one measured respect: which default reproduces the committed "
           "rows (section 5). Under C they are reproduced with the flag."),
          ("- The difference is not negligible in the legacy pool the way it is in the "
           "registered designs (section 3): the size of a move is set by how far an injection "
           "moved the revenue of a world that also carries a presentation-priced defect."),
          "", "Evidence that is insufficient:", ""]
    L += [f"- {x}" for x in da["evidence_that_is_insufficient"]]
    L += ["", "## 8. What this does not show", "",
          "- Which field the statute means.",
          ("- Anything about rows that do not store their findings: the v1 tables, the error "
           "lines and the lines counted as not scored in section 3."),
          ("- The paths on the legacy pool, under scan noise, or on an arm that calls a "
           "provider. The full suite was not run on a patched copy."),
          ("- That the legacy worlds rebuilt here are the directories the legacy rows were "
           "priced on, beyond the signature, the defect list and the stored revenue of each row."),
          ""]
    return "\n".join(L)


def render_path(rep: dict, name: str) -> str:
    pkg = _json(PACKAGE)
    v, opt = rep["paths"]["variants"][name], pkg["options"][name]
    other = "C" if name == "W" else "W"
    default = "world_json" if name == "W" else "company_json"
    off_default = pkg["readers"]["read_company_json_field" if name == "W" else "read_world_json_field"]
    patches = [*opt["source_patches"], opt["contract_patch"]]
    L = [f"# Path {name}: {PATH_VARIANTS[name]} (DRAFT, {rep['decision']})", "",
         (f"Generated by `{SCRIPT}` from `{OUT}` and `{PACKAGE}`. A draft: nothing here is "
          "applied, authorised or decided. The owner decides (D136, resolution 1); the "
          f"alternative is `PATH_{other}.md`."),
         "", "## What changes", "", f"- {opt['what']}",
         f"- Default field of every entry point: `{default}`.",
         "", "## Patches (the D136 draft; not copied here)", ""]
    L += _table(["patch", "touches", "sha256 (first 12)"],
                [[f"`migration/revenue_field_draft/{p}`", _n(pkg["patches"][p]["paths"]),
                  f"`{pkg['patches'][p]['sha256'][:12]}`"] for p in patches])
    L += ["", f"## Measured on scratch copies ({v['rows']} world-arm rows; section 5 of `{DOC}`)", ""]
    L += [f"- {k.replace('_', ' ')}: {x}" for k, x in v.items()
          if isinstance(x, int) and k != "rows"]
    L += [f"- not reproduced by the runner default: `{x['pool']}` seed {x['seed']} `{x['arm']}` "
          f"(committed {x['committed_loss']}, default {x['runner_default_loss']})"
          for x in v["rows_the_runner_default_does_not_reproduce"]]
    L += ["", "## Committed rows this path leaves on the other field", ""]
    if name == "W":
        L += [("None of the rows scored in section 3: every one stores the world.json field. "
               "The v1 tables were written by `malha rollout` on the company.json field and "
               "cannot be scored again from the tree; they would be labelled, not rebuilt.")]
    else:
        L += _table(["file", "pool", "rows that store the world.json field",
                     "rows of a differing world", "rows whose loss a default rerun would move"],
                    [[f"`{g['file']}`", f"`{g['pool']}`", g["store_the_world_json_field"],
                      g["rows_of_a_differing_world"], g["rows_whose_loss_moves"]]
                     for g in rep["rows"]["by_file_and_pool"]])
        L += ["", ("No row is repriced; each stays as committed. The flag `--revenue-field "
                   "world_json` gave the committed loss and revenue on the rows counted above "
                   "under Measured. The other rows were not rerun, and the head runner did not "
                   "write the legacy rows.")]
    L += ["", "## Readers left on the field that is no longer the default (not routed by the draft)", ""]
    L += [f"- `{x['file']}` lines {_n(x['lines'])}" for x in off_default
          if not x["routed_by_the_mechanism_patch"]] or ["- none"]
    L += ["", "## Steps", ""]
    L += [f"{i}. {s}" for i, s in enumerate(opt["adoption"], 1)]
    L += ["", "## Committed files that pin a file this path edits", ""]
    L += [f"- `{rel}`: {_n(xs)}" for rel, xs in pkg["pinned_by"].items()]
    L += ["", "## Draft of the owner's entry (not in `docs/DECISIONS.md`; not authorised)", "",
          (f"> DRAFT. Option {name} of D136 is adopted: {PATH_VARIANTS[name]}. The files named "
           "under Patches are edited by those patches and by nothing else. No committed row is "
           "repriced. The frozen base advances to the commit that applies them, and the files "
           "listed above are rebuilt. Reversal: revert that commit and restore the base; the "
           "tree is option K again."),
          ""]
    return "\n".join(L)


def outputs(rep: dict) -> dict[str, str]:
    return {OUT: _dump(rep), DOC: render(rep),
            f"{PATHS_DIR}/PATH_W.md": render_path(rep, "W"),
            f"{PATHS_DIR}/PATH_C.md": render_path(rep, "C")}


def check(recompute: bool = True) -> list[str]:
    if not (REPO / OUT).exists():
        return [f"missing {OUT}"]
    text = (REPO / OUT).read_text()
    rep = json.loads(text)
    bad = []
    for rel, want in outputs(rep).items():
        if not (REPO / rel).exists() or (REPO / rel).read_text() != want:
            bad.append(f"{rel} is not what the script renders from {OUT}")
    for rel, h in rep["inputs_git_blob"].items():
        if not (REPO / rel).exists() or _blob(rel) != h:
            bad.append(f"{rel} changed since the report was built")
    for rel in ("src/malha/eval/revenue.py", "migration/revenue_field_draft/OWNER_DECISION.json"):
        if (REPO / rel).exists():
            bad.append(f"{rel} exists: a path was applied or decided; this report is of the tree before that")
    if recompute and not bad and text != _dump(build()):
        bad.append(f"{OUT} is not what the script writes now")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["build", "check"])
    ap.add_argument("--committed-only", action="store_true",
                    help="with check: the renderings and the input blobs only; builds nothing")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        bad = check(recompute=not a.committed_only)
        for b in bad:
            print("STALE:", b)
        print("revenue-field-decision-check:", "FAIL" if bad else "ok")
        return 1 if bad else 0
    rep = json.loads(_dump(build()))        # rendered from what is written, as `check` does
    for rel, text in outputs(rep).items():
        path = REPO / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text)
        tmp.replace(path)
    print("wrote " + ", ".join(outputs(rep)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
