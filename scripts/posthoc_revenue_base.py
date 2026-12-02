"""POST HOC: which gross revenue the registered v2.2 rows are priced on.

    uv run python scripts/posthoc_revenue_base.py            # write the artifact
    uv run python scripts/posthoc_revenue_base.py --check    # fail if stale

Why this exists (docs/DECISIONS.md, lane `adversarial-paper-provenance-review`).
The paper's loss model and the frozen contract name the revenue of the fine
table `receita_bruta_periodo`. A world carries two revenue figures:

  * `world.json` `truth_fields.receita_bruta`: the sales the generator
    simulated, fixed BEFORE defect injection;
  * `truth/company.json` `receita_bruta_periodo`: the revenue re-derived from
    the ledger AFTER injection, i.e. what the defective books show.

The registered runner (`scripts/run_v2_ablation.py`) prices with the first.
`malha eval` and `malha rollout` (frozen `src/malha/cli.py`) price with the
second, and so did `scripts/v3x_adoption.py`. The wave-6 verifier found that
this, not non-determinism, is why two rows of that script's anchor did not
reproduce. Nothing in the tree measured how far the two figures are apart on
the registered worlds or whether a registered reading depends on the choice.

What is done. The 90 registered worlds of v2.2 (60 confirmatory, 30 subtle;
seeds and class lists from `results/v22/design/*.json`) are rebuilt in memory by
the frozen generator. No file of a world is written and no scan is rendered:
both figures and the defect list are fields of the built world. Each world must
equal the committed rows on signature, generator version, defect list and the
revenue the rows carry, or the build fails. Every committed row of the two
regenerated pools is then priced on both figures with the registered matching
(`posthoc_tax_base.Scored`) and the frozen `defect_exposure`, and the five
registered primary contrasts are recomputed with `build_v22_tables.paired_stats`.

What it is NOT. Not a registered reading and not a corrected loss model. Which
figure the article means (the revenue of the period, or the revenue the filed
books state) is a legal judgment not made here and not reviewed by a tax
professional. The legacy pool (generator 2.0; the v2 and v2.1 tables and the
legacy rows of v2.2) is priced by the same runner and is not rebuilt here. The
v1 tables came from `malha rollout`, which reads the other figure; they are not
repriced either. No frozen file is edited; the frozen sources are read to check
that they still say what this docstring says.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from malha.eval import loss as LOSS
from malha.forge.generator import build_world

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/posthoc_revenue_base.py"
SCHEMA = "malha-v22-posthoc-revenue-base-1"
LANE = "adversarial-paper-provenance-review"
V22 = REPO / "results" / "v22"
OUT_DIR = V22 / "posthoc_revenue_base"
OUT = OUT_DIR / "revenue_base.json"
SUMMARY = OUT_DIR / "SUMMARY.md"
MACROS = REPO / "paper" / "tables" / "v22_revenue_base_macros.tex"
EPISODES = V22 / "episodes_v22.jsonl"
REGISTERED = V22 / "registered_analysis.json"
ADOPTION = REPO / "results" / "v3x_seed521" / "ADOPTION.json"
ADOPTION_POOLS = {"v22": "confirmatory_601_660", "v22_subtle": "subtle_701_730"}
DESIGNS = {"v22": V22 / "design" / "confirmatory_601_660.json",
           "v22_subtle": V22 / "design" / "subtle_701_730.json"}
D = Decimal
ZERO = D(0)
HYPS = ["H1", "H2", "H3", "H4", "H5"]
PROFILE = "neutral"
REG_FIELD = "world.json truth_fields.receita_bruta"
ALT_FIELD = "truth/company.json receita_bruta_periodo"

# What each source says, as substrings that must be present in it. The files
# are read, never written.
SOURCE_FACTS = {
    "registered_runner_reads_the_pre_injection_figure": (
        "scripts/run_v2_ablation.py",
        'receita = Decimal(manifest["truth_fields"]["receita_bruta"])'),
    "cli_eval_reads_the_post_injection_figure": (
        "src/malha/cli.py",
        ('receita = Decimal(str(truth.get("receita_bruta_periodo", '
         'truth.get("receita_bruta", "0"))))')),
    "cli_rollout_reads_the_post_injection_figure": (
        "src/malha/cli.py", '["receita_bruta_periodo"])) for d in dirs}'),
    "generator_fixes_truth_fields_from_the_simulated_sales": (
        "src/malha/forge/generator.py",
        '"receita_bruta": str(world["stats"]["receita_bruta"]),'),
    "generator_rederives_the_company_figure_after_injection": (
        "src/malha/forge/generator.py",
        'world["company"]["receita_bruta_periodo"] = str(d["receita"])'),
    "contract_names_the_company_figure_in_the_fine_table": (
        "CONTRACTS.md", "| presentation | 0.5% × receita_bruta_periodo |"),
}


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def rel(p: Path) -> str:
    return str(p.relative_to(REPO))


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _canon(x) -> str:
    return json.dumps(x, sort_keys=True, default=str)


def source_facts() -> dict:
    out = {}
    for key, (path, needle) in SOURCE_FACTS.items():
        text = (REPO / path).read_text()
        assert needle in text, f"{path} no longer says: {needle!r}"
        line = next(i for i, ln in enumerate(text.splitlines(), 1)
                    if needle.splitlines()[0] in ln)
        out[key] = {"file": path, "line": line, "text": needle,
                    "sha256": sha256_file(REPO / path)}
    return out


def rebuild_worlds(by_pool: dict[str, list[dict]]) -> dict[str, dict[int, dict]]:
    """pool -> seed -> the two revenue figures of the world the frozen generator
    builds, after checking that it is the world the committed rows describe."""
    out: dict[str, dict[int, dict]] = {}
    for pool, design_path in DESIGNS.items():
        design = json.loads(design_path.read_text())
        first: dict[int, dict] = {}
        for r in by_pool[pool]:
            first.setdefault(r["seed"], r)
        assert sorted(first) == [w["seed"] for w in design["worlds"]], pool
        out[pool] = {}
        for w in design["worlds"]:
            seed = w["seed"]
            world = build_world(seed, defect_classes=w["defect_classes"],
                                lexical_profile=w["lexical_profile"])
            row = first[seed]
            reg = D(world["truth_fields"]["receita_bruta"])
            alt = D(world["company"]["receita_bruta_periodo"])
            assert world["signature"] == row["world_signature"], (pool, seed, "signature")
            assert world["gen_version"] == row["gen_version"], (pool, seed, "gen_version")
            assert _canon(world["defects"]) == _canon(row["defects"]), (pool, seed, "defects")
            for r in by_pool[pool]:
                if r["seed"] == seed:
                    assert D(r["receita_bruta"]) == reg, (pool, seed, "committed revenue")
            out[pool][seed] = {"registered": reg, "post_injection": alt,
                               "defect_classes": list(w["defect_classes"])}
    return out


def analyse(episodes: Path = EPISODES, registered: Path = REGISTERED) -> dict:
    TB = _load("posthoc_tax_base")
    R = _load("build_v22_registered")
    T, B = R.T, R.B
    all_pools = R.load_pool_rows(episodes)
    by_pool = {p: all_pools[p] for p in DESIGNS}
    reg = json.loads(registered.read_text())
    sc = TB.Scored(B, T)
    rework = T.PRIMARY_REWORK
    facts = source_facts()
    worlds = rebuild_worlds(by_pool)

    def base(pool: str, row: dict, which: str) -> Decimal:
        return worlds[pool][row["seed"]][which]

    def row_loss(pool: str, row: dict, classes, which: str) -> Decimal:
        missed, fp, _ = sc.parts(row, classes)
        rb = base(pool, row, which)
        return sum((LOSS.defect_exposure(d, rb, PROFILE) for d in missed), ZERO) + rework * fp

    # ---- the worlds ----
    world_out = {}
    for pool, ws in worlds.items():
        differing = []
        for seed, w in sorted(ws.items()):
            if w["registered"] != w["post_injection"]:
                differing.append({
                    "seed": seed, "registered": str(w["registered"]),
                    "post_injection": str(w["post_injection"]),
                    "post_injection_minus_registered": str(w["post_injection"] - w["registered"]),
                    "relative": float((w["post_injection"] - w["registered"]) / w["registered"]),
                    "defect_classes": w["defect_classes"]})
        rels = [abs(x["relative"]) for x in differing]
        world_out[pool] = {
            "design": rel(DESIGNS[pool]),
            "worlds_rebuilt": len(ws),
            "worlds_equal_to_the_committed_rows": len(ws),
            "worlds_where_the_two_figures_differ": len(differing),
            "of_those_post_injection_is_lower": sum(
                D(x["post_injection_minus_registered"]) < 0 for x in differing),
            "largest_relative_difference": max(rels) if rels else 0.0,
            "differing_worlds": differing}

    # ---- the injected defects ----
    defect_out = {}
    for pool, ws in worlds.items():
        first: dict[int, dict] = {}
        for r in by_pool[pool]:
            first.setdefault(r["seed"], r)
        n = moved = 0
        by_basis: dict[str, int] = defaultdict(int)
        largest = ZERO
        tot_reg = tot_alt = ZERO
        for seed, r in sorted(first.items()):
            for d in r["defects"]:
                a = LOSS.defect_exposure(d, ws[seed]["registered"], PROFILE)
                b = LOSS.defect_exposure(d, ws[seed]["post_injection"], PROFILE)
                n += 1
                tot_reg += a
                tot_alt += b
                if a != b:
                    moved += 1
                    by_basis[LOSS.CLASS_PRICING.get(d["defect_class"], "presentation")] += 1
                    largest = max(largest, abs(b - a))
        defect_out[pool] = {
            "defects": n, "defects_whose_miss_price_moves": moved,
            "moved_by_pricing_basis": dict(sorted(by_basis.items())),
            "largest_move_brl": str(largest),
            "injected_exposure_registered_brl": str(tot_reg),
            "injected_exposure_post_injection_brl": str(tot_alt)}

    # ---- the committed rows ----
    row_out = {}
    for pool, rows in by_pool.items():
        cells: dict[tuple[str, str], dict] = {}
        n_moved = 0
        largest = ZERO
        seeds_moved: set[int] = set()
        for r in rows:
            a = row_loss(pool, r, None, "registered")
            assert a == sc.parts(r, None)[2], (pool, r["arm"], r["seed"], "registered loss")
            assert a == D(r["neutral_loss"]), (pool, r["arm"], r["seed"], "committed loss")
            b = row_loss(pool, r, None, "post_injection")
            c = cells.setdefault((r["arm"], r["noise"]), {"rows": 0, "rows_that_move": 0,
                                                          "seeds": set()})
            c["rows"] += 1
            if a != b:
                c["rows_that_move"] += 1
                c["seeds"].add(r["seed"])
                n_moved += 1
                seeds_moved.add(r["seed"])
                largest = max(largest, abs(b - a))
        row_out[pool] = {
            "rows": len(rows), "rows_whose_loss_moves": n_moved,
            "worlds_with_a_row_that_moves": sorted(seeds_moved),
            "largest_move_brl": str(largest),
            "by_arm_and_noise": [
                {"arm": arm, "noise": noise, "rows": c["rows"],
                 "rows_that_move": c["rows_that_move"], "seeds": sorted(c["seeds"])}
                for (arm, noise), c in sorted(cells.items())]}

    # ---- the anchor of the seed-521 adoption build (D110) ----
    # scripts/v3x_adoption.py priced its rebuilt clean rows on the post-injection
    # figure and compared them with the committed rows. If the revenue field is
    # the whole cause of its unreproduced rows, the clean rows of its arms that
    # move here are, arm by arm, as many as the rows it did not reproduce.
    adoption = json.loads(ADOPTION.read_text())
    anchor_out = {}
    for pool, key in ADOPTION_POOLS.items():
        rec = adoption["registered_pool_designs"][key]["frozen_generator_worlds"][
            "committed_rows_reproduced_by_the_frozen_engine"]
        per_arm = {}
        for arm, v in sorted(rec.items()):
            if arm == "all":
                continue
            moved = [c for c in row_out[pool]["by_arm_and_noise"]
                     if c["arm"] == arm and c["noise"] == "clean"]
            n_moved = moved[0]["rows_that_move"] if moved else 0
            per_arm[arm] = {
                "adoption_rows_not_reproduced": v["committed_clean_rows"] - v["reproduced"],
                "clean_rows_that_move_with_the_revenue_field": n_moved,
                "seeds": moved[0]["seeds"] if moved else []}
        anchor_out[pool] = {
            "adoption_artifact": rel(ADOPTION), "adoption_design": key,
            "adoption_reproduced": rec["all"],
            "per_arm": per_arm,
            "counts_equal_arm_by_arm": all(
                a["adoption_rows_not_reproduced"]
                == a["clean_rows_that_move_with_the_revenue_field"] for a in per_arm.values())}

    # ---- the registered contrasts ----
    hyp_out = {}
    for h in HYPS:
        p = reg["hypotheses"][h]["primary"]
        classes = frozenset(T.SCAN_CLASSES) if p["slice"] == "scan_classes" else None
        assert p["slice"] in ("all", "scan_classes") and p["mode"] == "permissive", (h, p)
        pool, noise = p["pool"], p["noise"]
        assert pool in DESIGNS, (h, pool)
        strata = {sd: v for (nz, sd), v in T.world_strata(by_pool[pool]).items() if nz == noise}

        def contrast(which: str, h=h, p=p, pool=pool, noise=noise, classes=classes,
                     strata=strata) -> dict:
            means = []
            for arm in (p["a"], p["b"]):
                cells: dict[int, list[Decimal]] = defaultdict(list)
                for r in by_pool[pool]:
                    if r["arm"] == arm and r["noise"] == noise:
                        cells[r["seed"]].append(row_loss(pool, r, classes, which))
                means.append({s: sum(v, ZERO) / len(v) for s, v in cells.items()})
            st = T.paired_stats(means[0], means[1], strata)
            assert st is not None, h
            return {"point": st["point"], "ci95": st["ci95"], "n_worlds": st["n_worlds"],
                    "n_b_cheaper": st["n_positive"], "n_a_cheaper": st["n_negative"],
                    "decision": R.decide(h, st)}

        as_reg = contrast("registered")
        assert abs(as_reg["point"] - p["point"]) < 1e-6 and as_reg["ci95"] == p["ci95"], h
        assert as_reg["decision"] == R.decide(h, p), h
        alt = contrast("post_injection")
        hyp_out[h] = {
            "a": p["a"], "b": p["b"], "pool": pool, "noise": noise, "slice": p["slice"],
            "registered": as_reg, "post_injection": alt,
            "point_moves_by_brl": alt["point"] - as_reg["point"],
            "same_reading_as_registered": alt["decision"] == as_reg["decision"],
            "same_per_world_counts": (alt["n_b_cheaper"], alt["n_a_cheaper"])
            == (as_reg["n_b_cheaper"], as_reg["n_a_cheaper"])}

    return {
        "schema": SCHEMA, "generated_by": SCRIPT, "status": "post_hoc",
        "decision_entry": f"docs/DECISIONS.md, lane `{LANE}`",
        "not_a_registered_reading": (
            "No registered point, interval or decision is changed "
            "(registered_analysis.json). The comparison was chosen after the registered "
            "results were seen; it reprices committed rows and runs no episode."),
        "inputs": {
            "episodes": {"path": rel(episodes), "sha256": sha256_file(episodes)},
            "registered_analysis": {"path": rel(registered), "sha256": sha256_file(registered)},
            "seed521_adoption": {"path": rel(ADOPTION), "sha256": sha256_file(ADOPTION)},
            "designs": {pool: {"path": rel(p), "sha256": sha256_file(p)}
                        for pool, p in DESIGNS.items()},
            "frozen_loss": {"path": "src/malha/eval/loss.py",
                            "sha256": sha256_file(REPO / "src/malha/eval/loss.py")}},
        "the_two_figures": {
            "registered": {"field": REG_FIELD,
                           "what": "sales the generator simulated, fixed before injection"},
            "post_injection": {"field": ALT_FIELD,
                               "what": "revenue re-derived from the ledger after injection"}},
        "sources": facts,
        "worlds": world_out,
        "injected_defects": defect_out,
        "committed_rows": row_out,
        "committed_neutral_loss_reproduced_on_the_registered_figure": sum(
            x["rows"] for x in row_out.values()),
        "seed521_adoption_anchor": anchor_out,
        "hypotheses": hyp_out,
        "limits": [
            "Post hoc: chosen after the registered results were seen.",
            ("Which figure the article means is a legal judgment not made here. Neither "
             "pricing is called correct; not reviewed by a tax professional."),
            ("Only the two regenerated pools are rebuilt. The legacy pool (generator 2.0; "
             "the v2 and v2.1 tables and the legacy rows of v2.2) is priced by the same "
             "runner on the same field and was not checked."),
            ("The v1 tables were produced by `malha rollout`, which reads the "
             "post-injection figure. They were not repriced on the other one."),
            ("The worlds are rebuilt in memory and compared with the committed rows on "
             "signature, generator version, defect list and revenue. No world directory is "
             "written, so `truth/company.json` is read as the field `emit` writes to it."),
            ("Only the five registered primary contrasts are recomputed. Loss levels in "
             "the per-arm tables move by the row counts given here and were not rebuilt."),
        ],
    }


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def totals(h: dict) -> dict:
    w, r, d = h["worlds"], h["committed_rows"], h["injected_defects"]
    return {
        "worlds": sum(x["worlds_rebuilt"] for x in w.values()),
        "worlds_differ": sum(x["worlds_where_the_two_figures_differ"] for x in w.values()),
        "largest_rel": max(x["largest_relative_difference"] for x in w.values()),
        "rows": sum(x["rows"] for x in r.values()),
        "rows_move": sum(x["rows_whose_loss_moves"] for x in r.values()),
        "worlds_with_moved_row": sum(len(x["worlds_with_a_row_that_moves"]) for x in r.values()),
        "largest_row_move": max(D(x["largest_move_brl"]) for x in r.values()),
        "defects": sum(x["defects"] for x in d.values()),
        "defects_move": sum(x["defects_whose_miss_price_moves"] for x in d.values()),
        "readings_kept": sum(x["same_reading_as_registered"] for x in h["hypotheses"].values()),
        "largest_point_move": max(abs(x["point_moves_by_brl"]) for x in h["hypotheses"].values()),
    }


def summary_md(h: dict) -> str:
    TB = _load("posthoc_tax_base")
    t = totals(h)
    f = h["the_two_figures"]
    L = [
        "# Post hoc: which gross revenue the registered v2.2 rows are priced on",
        "",
        (f"Generated by `{SCRIPT}`. The registered worlds are rebuilt in memory by the frozen "
         "generator and checked against the committed rows; no episode is run. Nothing here "
         "is a registered reading."),
        "",
        "## Two figures, two readers",
        "",
        "| figure | field | what it is |",
        "|---|---|---|",
        f"| registered | `{f['registered']['field']}` | {f['registered']['what']} |",
        f"| post-injection | `{f['post_injection']['field']}` | {f['post_injection']['what']} |",
        "",
        "| what the source says | file | line |",
        "|---|---|---|"]
    for key, s in h["sources"].items():
        L.append(f"| {key.replace('_', ' ')} | `{s['file']}` | {s['line']} |")
    L += ["", "## The registered worlds", "",
          ("| pool | worlds rebuilt | equal to the committed rows | figures differ "
           "| post-injection lower | largest relative difference |"),
          "|---|---|---|---|---|---|"]
    for pool, w in h["worlds"].items():
        L.append(f"| `{pool}` | {w['worlds_rebuilt']} | {w['worlds_equal_to_the_committed_rows']} "
                 f"| {w['worlds_where_the_two_figures_differ']} "
                 f"| {w['of_those_post_injection_is_lower']} "
                 f"| {w['largest_relative_difference'] * 100:.2f}% |")
    L += ["", "| pool | seed | registered, BRL | post-injection, BRL | difference | injected classes |",
          "|---|---|---|---|---|---|"]
    for pool, w in h["worlds"].items():
        for x in w["differing_worlds"]:
            L.append(f"| `{pool}` | {x['seed']} | {x['registered']} | {x['post_injection']} "
                     f"| {x['post_injection_minus_registered']} "
                     f"| {', '.join(f'`{c}`' for c in x['defect_classes'])} |")
    L += ["", "## What moves", "",
          ("| pool | injected defects | miss price moves | by pricing basis | largest move, BRL "
           "| committed rows | loss moves | worlds with such a row | largest move, BRL |"),
          "|---|---|---|---|---|---|---|---|---|"]
    for pool in h["worlds"]:
        d, r = h["injected_defects"][pool], h["committed_rows"][pool]
        basis = ", ".join(f"{k} {v}" for k, v in d["moved_by_pricing_basis"].items()) or "none"
        L.append(f"| `{pool}` | {d['defects']} | {d['defects_whose_miss_price_moves']} | {basis} "
                 f"| {d['largest_move_brl']} | {r['rows']} | {r['rows_whose_loss_moves']} "
                 f"| {', '.join(map(str, r['worlds_with_a_row_that_moves'])) or 'none'} "
                 f"| {r['largest_move_brl']} |")
    L += ["", "Rows that move, by arm and noise:", "",
          "| pool | arm | noise | rows | rows that move | seeds |", "|---|---|---|---|---|---|"]
    for pool, r in h["committed_rows"].items():
        for c in r["by_arm_and_noise"]:
            if c["rows_that_move"]:
                L.append(f"| `{pool}` | `{c['arm']}` | {c['noise']} | {c['rows']} "
                         f"| {c['rows_that_move']} | {', '.join(map(str, c['seeds']))} |")
    L += ["", "## The anchor of the seed-521 adoption build (D110)", "",
          (f"Every one of the {h['committed_neutral_loss_reproduced_on_the_registered_figure']} "
           "committed rows of the two pools is reproduced to the cent on the registered "
           "figure. `scripts/v3x_adoption.py` priced its rebuilt clean rows on the "
           "post-injection figure. Its unreproduced rows against the clean rows that move "
           "here:"), "",
          "| pool | arm | adoption: rows not reproduced | rows that move with the revenue field | seeds |",
          "|---|---|---|---|---|"]
    for pool, a in h["seed521_adoption_anchor"].items():
        for arm, v in a["per_arm"].items():
            L.append(f"| `{pool}` | `{arm}` | {v['adoption_rows_not_reproduced']} "
                     f"| {v['clean_rows_that_move_with_the_revenue_field']} "
                     f"| {', '.join(map(str, v['seeds'])) or 'none'} |")
    L += ["", ("Equal arm by arm in every pool: "
               + ("yes" if all(a["counts_equal_arm_by_arm"]
                               for a in h["seed521_adoption_anchor"].values()) else "NO")
               + ". This is a count match, not a row-by-row replay of that build. It is "
               "consistent with the revenue field being the only cause; the direct evidence "
               "is the wave-6 verifier's replay of seed 658, which this file does not repeat."),
          "", "## The registered contrasts on each figure", "",
          "Delta = EL(a) - EL(b), BRL per world; positive means b is cheaper.", "",
          "| hypothesis | a - b | registered | post-injection | point moves by, BRL | same reading |",
          "|---|---|---|---|---|---|"]
    for x, c in h["hypotheses"].items():
        L.append(f"| {x} | `{c['a']}` - `{c['b']}` ({c['noise']}) "
                 f"| {TB._ci(c['registered'])} {TB._dec(c['registered']['decision'])} "
                 f"| {TB._ci(c['post_injection'])} {TB._dec(c['post_injection']['decision'])} "
                 f"| {c['point_moves_by_brl']:+.4f} "
                 f"| {'yes' if c['same_reading_as_registered'] else 'NO'} |")
    L += ["",
          (f"In total: {t['worlds_differ']} of {t['worlds']} worlds carry two different "
           f"figures, {t['defects_move']} of {t['defects']} injected defects have a miss price "
           f"that depends on the choice, {t['rows_move']} of {t['rows']} committed rows move, "
           f"and {t['readings_kept']} of {len(h['hypotheses'])} registered readings are kept."),
          "", "## Limits", ""] + [f"- {x}" for x in h["limits"]] + [""]
    return "\n".join(L)


def macros_tex(h: dict) -> str:
    t = totals(h)
    mm = {
        "NWorlds": t["worlds"], "NWorldsDiffer": t["worlds_differ"],
        "LargestRelPct": f"{t['largest_rel'] * 100:.1f}",
        "NDefects": t["defects"], "NDefectsMove": t["defects_move"],
        "NRows": f"{t['rows']:,}".replace(",", "{,}"), "NRowsMove": t["rows_move"],
        "LargestRowMove": f"{t['largest_row_move']:.2f}",
        "NReadingsKept": t["readings_kept"], "NReadings": len(h["hypotheses"]),
    }
    lines = [(f"% auto-generated by {SCRIPT} from {rel(OUT)} — do not hand-edit "
              f"(one macro per figure; all post hoc, lane {LANE})")]
    lines += [f"\\newcommand{{\\vrb{k}}}{{{v}}}" for k, v in mm.items()]
    return "\n".join(lines) + "\n"


def guards(h: dict) -> list[str]:
    """What the prose in the paper, the README and DECISIONS says in words. A
    rebuilt artifact that no longer supports a sentence fails here."""
    t = totals(h)
    bad = []
    if not t["worlds_differ"]:
        bad.append("the two figures no longer differ on any registered world")
    if t["readings_kept"] != len(h["hypotheses"]):
        bad.append("a registered reading changes with the revenue figure")
    if not all(c["same_per_world_counts"] for c in h["hypotheses"].values()):
        bad.append("a per-world count of a registered contrast changes with the revenue figure")
    if not 0 < t["rows_move"] < t["rows"] / 100:
        bad.append("the rows that move are no longer a non-empty set under 1% of the rows")
    if t["largest_rel"] >= 0.01:
        bad.append("the two figures are 1% or more apart on some world")
    if not all(a["counts_equal_arm_by_arm"] for a in h["seed521_adoption_anchor"].values()):
        bad.append("the revenue field no longer accounts, arm by arm, for the rows the "
                   "seed-521 adoption build did not reproduce")
    if h["committed_neutral_loss_reproduced_on_the_registered_figure"] != t["rows"]:
        bad.append("a committed loss is not reproduced on the registered figure")
    if t["largest_row_move"] >= D(10):
        bad.append("a committed row moves by R$10 or more")
    return bad


def outputs() -> dict[Path, str]:
    h = analyse()
    bad = guards(h)
    if bad:
        raise SystemExit("prose guard: " + "; ".join(bad))
    text = json.dumps(h, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    h = json.loads(text)        # render from what is written, in the order it is written
    return {OUT: text, SUMMARY: summary_md(h), MACROS: macros_tex(h)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a committed output differs")
    a = ap.parse_args(argv)
    outs = outputs()
    if a.check:
        stale = [rel(p) for p, s in outs.items() if not p.exists() or p.read_text() != s]
        if stale:
            print("stale: " + ", ".join(stale))
            return 1
        print("posthoc revenue base: committed outputs are current")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p, s in outs.items():
        p.write_text(s)
        print(f"wrote {rel(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
