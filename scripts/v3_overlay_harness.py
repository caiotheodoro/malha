"""Measurement harness for the claim D068 left untested: do agents raise fewer
false positives on worlds built with the v3 realism overlay than on generator
2.2 worlds? (docs/DECISIONS.md D078; docs/V3_OVERLAY_HARNESS.md.)

POST HOC and exploratory. Not a registration, not a generator version, and no
registered number, pool, episode row or verdict is read into a claim or changed.
Nothing under `src/` is edited: the frozen generator is imported and, inside one
context manager, patched on the module object the way D068 does.

  design    Seeds 801-860 with the defect lists of the registered confirmatory
            design, row by row (arithmetic; no world built).
  generate  Every seed twice, same seed and same defect list:
              control  generator 2.2 as it is            (gen_version 2.2)
              overlay  C1-C4 of scripts/v3_realism_overlay.py plus an
                       anchor-preserving C5               (gen_version 2.2+v3ov1)
            Each world goes through the frozen oracle gate and two deterministic
            floors. Worlds are written under results/generated/ (not committed);
            their hashes are in results/v3_overlay/POOL_MANIFEST.json.
            `generate --check [--sample N]` rebuilds and compares the hashes.
  protocol  Writes results/v3_overlay/PROTOCOL.json: endpoint, statistic,
            verdict wording, stopping and missing-data rules. `run` refuses
            unless that file is what this script writes AND is committed.
  plan      No model call. Tokens and list-price cost per episode from measured
            rows of the reference cell; what a budget admits.
  run       Budget-guarded, resume-safe, paired in time: launches the unchanged
            runner (scripts/run_v2_ablation.py api) on both conditions of the
            same block of seeds at once. Writes no episode row itself. Without a
            credential, a budget, the pool or the committed protocol: exit 2,
            nothing written.
  status    Counts from the shard files.
  analyze   The protocol's statistics from the shard files only. With too few
            complete pairs the verdict is `not_evaluated`; a row that does not
            exist is never imputed.
"""
from __future__ import annotations

import argparse
import bisect
import contextlib
import hashlib
import importlib.util
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
for _p in (str(REPO / "src"), str(REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

SCRIPT = "scripts/v3_overlay_harness.py"
SCHEMA = "malha-v3-overlay-harness-1"
DECISION = "D078"
OUT = Path("results/v3_overlay")
POOL = Path("results/generated/v3_overlay_pool")      # regenerable, not committed
TRAJ = Path("results/generated/v3_overlay_traj")      # trajectories stay local (D054)
REFERENCE_ROWS = Path("results/v22/episodes_v22.jsonl")
REFERENCE_CELL = {"pool": "v22", "noise": "clean", "arm": "agent_v2_fixed+glm-flash"}

SEEDS = list(range(801, 861))
NOISE = "clean"
VARIANT, FAMILY = "agent_v2_fixed", "glm-flash"
ARM = f"{VARIANT}+{FAMILY}"
KEY_ENV = "OPENCODE_API_KEY"
OVERLAY_GEN_VERSION = "2.2+v3ov1"
CONDITIONS = {
    "control": {"pool": "v3ov_control", "gen_version": "2.2"},
    "overlay": {"pool": "v3ov_overlay", "gen_version": OVERLAY_GEN_VERSION},
}
FLOORS = ["malha_rules", "ocr_rules_book4"]
MIN_PAIRS = 20
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = "malha-v3-overlay:bootstrap:1"
NUM_PARAM_KEYS = ("num_lcto", "dup_num_lcto", "missing_num_lcto", "renumbered_to")
PROVIDER_KINDS = ("quota", "transient")
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_LOCKED, EXIT_ERRORS, EXIT_BUDGET, EXIT_QUOTA = 0, 1, 2, 3, 4, 5, 75


def _load_script(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dumps(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def jsonable(x):
    return json.loads(json.dumps(x, default=str))


def generator_sha256() -> str:
    """One hash over the frozen generator package and the overlay script."""
    h = hashlib.sha256()
    files = sorted((REPO / "src" / "malha").rglob("*.py")) + [REPO / "scripts" / "v3_realism_overlay.py"]
    for p in files:
        h.update(p.relative_to(REPO).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


# ------------------------------------------------------------------ design
def build_design() -> dict:
    """The registered confirmatory defect lists, re-keyed onto 801-860. Same
    stratification as the pool the reference cell was measured on; a different
    economy per seed. No world is built here."""
    g = _load_script("generate_v22_pool")
    rows = g.design_confirmatory()
    assert len(rows) == len(SEEDS)
    registered = {s for name in g.REGISTERED for s in g.SLICES[name]["seeds"]}
    assert not registered & set(SEEDS) and not set(g.SLICES["smoke"]["seeds"]) & set(SEEDS)
    worlds = [{"seed": s, "source_seed": r["seed"], "lexical_profile": "overt",
               "defect_classes": r["defect_classes"], "scan_classes": r["scan_classes"],
               "book_classes": r["book_classes"]} for s, r in zip(SEEDS, rows, strict=True)]
    body = {"schema": SCHEMA, "decision": DECISION, "evidence": "post hoc, exploratory",
            "source": "scripts/generate_v22_pool.py::design_confirmatory, row by row",
            "noise": NOISE, "worlds": worlds,
            "worlds_per_class": dict(sorted(Counter(
                c for w in worlds for c in w["defect_classes"]).items()))}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    body["design_sha256"] = hashlib.sha256(canon).hexdigest()
    return body


def load_design() -> dict:
    p = REPO / OUT / "design_801_860.json"
    if not p.exists() or json.loads(p.read_text()) != build_design():
        raise SystemExit(f"DESIGN DRIFT: {p} is missing or does not match the script")
    return json.loads(p.read_text())


# ------------------------------------------------------------------ worlds
def close_collateral_gaps(world: dict, defects: list[dict], before: list[tuple]) -> int:
    """C5 for worlds with more than one defect. `unrecorded_nfe` deletes
    lançamentos and leaves their numbers vacant; this closes exactly those
    vacancies and moves every later number, and every reference a defect label
    holds to a number, by the same amount. A `sequence_gap` defect keeps its one
    vacant number. (`v3_realism_overlay.renumber_world` renumbers 1..N, which is
    right only when `unrecorded_nfe` is the world's sole defect: it would close
    an injected gap and leave anchors pointing at the old numbers.)
    Returns how many numbers were closed."""
    gone_docs = {d["params"]["doc_id"] for d in defects if d["defect_class"] == "unrecorded_nfe"}
    removed = sorted(int(n) for n, doc in before if doc in gone_docs and str(n).isdigit())
    if not removed:
        return 0

    def shift(s):
        if not (isinstance(s, str) and s.isdigit()):
            return s
        new = int(s) - bisect.bisect_left(removed, int(s))
        return f"{new:0{len(s)}d}" if s.startswith("0") else str(new)

    for lc in world["lctos"]:
        lc["num_lcto"] = shift(lc["num_lcto"])
    for d in defects:
        for a in d.get("anchors", []):
            if a.get("file") == "ecd.txt" and a.get("record") in ("I200", "I250") and "key" in a:
                a["key"] = shift(a["key"])
        for k in NUM_PARAM_KEYS:
            if k in d.get("params", {}):
                d["params"][k] = shift(d["params"][k])
        if "num_lcto" in (d.get("file_op") or {}):
            d["file_op"]["num_lcto"] = shift(d["file_op"]["num_lcto"])
    return len(removed)


@contextlib.contextmanager
def overlay_condition():
    """Inside the block `forge.generator.build_world` builds overlay worlds:
    C1-C4 through `v3_realism_overlay.overlay`, C5 through
    `close_collateral_gaps`, and a `gen_version` that is not 2.2, so no runner,
    merge or reader that expects a 2.2 world accepts one. Everything patched is
    restored on exit."""
    import v3_realism_overlay as ov

    from malha import forge
    from malha.forge import generator
    orig_inject, orig_version = generator.inject, forge.GEN_VERSION

    def inject(world, classes, rng, rederive_fn=None):
        before = [(lc["num_lcto"], lc.get("doc_id")) for lc in world["lctos"]]
        w, defects = orig_inject(world, classes, rng, rederive_fn=rederive_fn)
        w["_collateral_closed"] = close_collateral_gaps(w, defects, before)
        return w, defects

    with ov.overlay():
        generator.inject, forge.GEN_VERSION = inject, OVERLAY_GEN_VERSION
        try:
            yield
        finally:
            generator.inject, forge.GEN_VERSION = orig_inject, orig_version


def build_condition_world(seed: int, classes: list[str], condition: str) -> dict:
    from malha.forge.generator import build_world
    if condition == "overlay":
        with overlay_condition():
            return build_world(seed, defect_classes=list(classes))
    if condition != "control":
        raise ValueError(condition)
    return build_world(seed, defect_classes=list(classes))


def world_dir(condition: str, seed: int, pool_root: Path | None = None) -> Path:
    return (pool_root or REPO / POOL) / CONDITIONS[condition]["pool"] / NOISE / f"seed{seed}"


def _gate(d: Path) -> dict:
    """The frozen oracle on an emitted world, as scripts/audit_generator_realism.py runs it."""
    from malha.oracle.oracle import agreement, recompute
    ecd, efd, post = ((d / n).read_text() for n in ("ecd.txt", "efd_contrib.txt", "postings.jsonl"))
    findings = recompute(ecd, efd, post)
    ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
           for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
    defects = json.loads((d / "defects.json").read_text())
    g = agreement(defects, findings, efd, post, ocr, lexical_profile="overt")
    return {"oracle_agreement": g["agreement"], "engine_findings": len(findings)}


def _emit_one(job: tuple) -> dict:
    condition, seed, classes, pool_root = job
    from malha.eval.arms import run_arm
    from malha.eval.scorer import score
    from malha.forge.generator import emit, world_hash
    out = {"condition": condition, "seed": seed, "defect_classes": list(classes)}
    try:
        w = build_condition_world(seed, classes, condition)
    except Exception as e:  # noqa: BLE001 — an injector that cannot run on this economy is a reported failure
        return {**out, "build_error": f"{type(e).__name__}: {str(e)[:200]}"}
    d = world_dir(condition, seed, Path(pool_root))
    tmp = d.with_name(d.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    emit(w, tmp, scan_noise=NOISE)
    shutil.rmtree(d, ignore_errors=True)
    tmp.rename(d)
    defects = jsonable(w["defects"])
    rb = Decimal(str(w["stats"]["receita_bruta"]))
    floors = {}
    for arm in FLOORS:
        s = score(defects, jsonable([f.model_dump() for f in run_arm(arm, d).findings]), rb)
        floors[arm] = {k: s[k] for k in ("tp", "fp", "fn")}
    return {**out, "world_hash": world_hash(d), "signature": w["signature"],
            "gen_version": w["gen_version"], "n_defects": len(defects),
            "n_lctos": len(w["lctos"]),
            "collateral_numbers_closed": w.get("_collateral_closed", 0),
            **_gate(d), "floors": floors}


def emit_pool(seeds: list[int], pool_root: Path, workers: int) -> list[dict]:
    design = {w["seed"]: w for w in load_design()["worlds"]}
    jobs = [(c, s, design[s]["defect_classes"], str(pool_root)) for s in seeds for c in CONDITIONS]
    if workers <= 1:
        return [_emit_one(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_emit_one, jobs, chunksize=2))


def pair_table(results: list[dict]) -> list[dict]:
    by = {(r["condition"], r["seed"]): r for r in results}
    pairs = []
    for s in sorted({r["seed"] for r in results}):
        reasons = []
        for c in CONDITIONS:
            r = by[(c, s)]
            if "build_error" in r:
                reasons.append(f"{c}: build error")
            else:
                if r["oracle_agreement"] != 1.0:
                    reasons.append(f"{c}: oracle agreement {r['oracle_agreement']}")
                if r["gen_version"] != CONDITIONS[c]["gen_version"]:
                    reasons.append(f"{c}: gen_version {r['gen_version']}")
        pairs.append({"seed": s, "eligible": not reasons, "reasons": reasons})
    return pairs


def build_manifest(results: list[dict]) -> dict:
    pairs = pair_table(results)
    ok = [r for r in results if "build_error" not in r]
    return {
        "schema": SCHEMA, "decision": DECISION, "script": SCRIPT,
        "evidence": "post hoc, exploratory; the overlay is not a generator version",
        "design_sha256": load_design()["design_sha256"],
        "generator_sha256": generator_sha256(), "noise": NOISE,
        "conditions": CONDITIONS, "floors": FLOORS,
        "pairs": pairs,
        "summary": {
            "seeds": len(pairs), "eligible_pairs": sum(p["eligible"] for p in pairs),
            "ineligible_pairs": [p["seed"] for p in pairs if not p["eligible"]],
            "by_condition": {c: {
                "worlds_built": sum(r["condition"] == c for r in ok),
                "build_errors": sum(r["condition"] == c and "build_error" in r for r in results),
                "oracle_agreement_worlds": sum(r["condition"] == c and r["oracle_agreement"] == 1.0
                                               for r in ok),
                "collateral_numbers_closed": sum(r["collateral_numbers_closed"] for r in ok
                                                 if r["condition"] == c),
                "floors": {a: {k: sum(r["floors"][a][k] for r in ok if r["condition"] == c)
                               for k in ("tp", "fp", "fn")} for a in FLOORS},
            } for c in CONDITIONS},
        },
        "worlds": sorted(results, key=lambda r: (r["seed"], r["condition"])),
    }


def load_manifest() -> dict:
    p = REPO / OUT / "POOL_MANIFEST.json"
    if not p.exists():
        raise SystemExit(f"missing {p}: run `{SCRIPT} generate`")
    return json.loads(p.read_text())


def eligible_seeds(manifest: dict) -> list[int]:
    return [p["seed"] for p in manifest["pairs"] if p["eligible"]]


# ------------------------------------------------------------------ protocol
def texture_classes() -> list[str]:
    """The finding classes D068 ties to the five texture mechanisms; read from the audit."""
    return sorted(_load_script("audit_generator_realism").CLASS_TO_MECH)


def build_protocol() -> dict:
    return {
        "schema": SCHEMA, "decision": DECISION,
        "status": "POST HOC, exploratory pilot. Not a registration; fixed before the first "
                  "agent row on these worlds by being committed first. It changes no "
                  "registered hypothesis, pool, row or verdict.",
        "question": "On worlds that differ only by the v3 overlay, does the agent raise fewer "
                    "false positives?",
        "cell": {"arm": ARM, "noise": NOISE, "episodes_per_world": 1,
                 "runner": "scripts/run_v2_ablation.py api, unchanged",
                 "prompt_tools_budget": "those of the arm in src/ (frozen)"},
        "conditions": CONDITIONS,
        "unit": "the seed: one control world and one overlay world built from the same seed "
                "and the same defect list",
        "seeds": [SEEDS[0], SEEDS[-1]],
        "eligibility": "both worlds built, both at oracle agreement 1.0, decided at generation "
                       "(POOL_MANIFEST.json) before any agent row; no replacement seeds",
        "order": "seeds ascending, in blocks; both conditions of a block are launched together",
        "primary": {
            "endpoint": "false positives per world as the frozen scorer counts them (row field fp)",
            "statistic": "mean over complete pairs of fp(overlay) - fp(control)",
            "interval": f"95% percentile bootstrap over pairs, {BOOTSTRAP_REPS} resamples, "
                        f"random.Random({BOOTSTRAP_SEED!r})",
            "also_reported": "two-sided exact sign test on non-zero differences",
            "verdict": {
                "not_evaluated": f"fewer than {MIN_PAIRS} complete pairs",
                "fewer_false_positives_on_overlay": "interval entirely below 0",
                "more_false_positives_on_overlay": "interval entirely above 0",
                "inconclusive": "interval contains 0",
            },
        },
        "secondary": {
            "texture_linked_fp": "the same difference restricted to false positives whose claimed "
                                 "class is one D068 ties to a texture mechanism",
            "texture_linked_classes": texture_classes(),
            "other_fp": "the same difference on every other class (if the overlay acts through "
                        "the texture, this one should not move)",
            "tp_fn_loss": "paired differences in tp, fn and neutral expected loss, so a recall or "
                          "price cost of the overlay is visible next to the false positives",
            "floors": "malha_rules and ocr_rules_book4 on the same worlds, from POOL_MANIFEST.json",
        },
        "attribution_rule": "by claimed class only; no reading of finding text, no rule chosen "
                            "after the rows exist",
        "stopping": "a run stops on the budget, on a provider usage window, or when every "
                    "eligible pair is complete; never on a look at the result. A report on fewer "
                    "pairs than are eligible is labelled interim.",
        "missing": "a pair is complete when both conditions have a scored row. Error rows are "
                   "retried by rerunning, counted as incomplete, never imputed.",
        "limits": [
            ("one model family, one noise level, k=1: episode-to-episode variance is inside the "
            "pair difference and is not separated from it"),
            ("the reference cell on seeds 601-660 was run earlier, under a possibly different "
            "provider build; it is not a control here and is not compared"),
            "the overlay's description/treatment split (C2) has had no fiscal review (D068)",
        ],
    }


def protocol_is_frozen() -> tuple[bool, str]:
    p = OUT / "PROTOCOL.json"
    if not (REPO / p).exists() or json.loads((REPO / p).read_text()) != jsonable(build_protocol()):
        return False, f"{p} is missing or is not what `{SCRIPT} protocol` writes"

    def git(*a):
        return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=False)
    if git("ls-files", "--error-unmatch", str(p)).returncode != 0:
        return False, f"{p} is not tracked by git"
    if git("diff", "--quiet", "HEAD", "--", str(p)).returncode != 0:
        return False, f"{p} differs from the committed version"
    return True, git("log", "-1", "--format=%H", "--", str(p)).stdout.strip()


# ------------------------------------------------------------------ rows
def read_rows(path: Path) -> list[dict]:
    """Complete JSON lines only; a torn final line is skipped, as every reader does."""
    if not Path(path).exists():
        return []
    rows = []
    for line in Path(path).read_text().splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(r, dict):
            rows.append(r)
    return rows


def is_error(r: dict) -> bool:
    return "error" in r or "findings" not in r


def shard_file(condition: str) -> Path:
    return OUT / "shards" / CONDITIONS[condition]["pool"] / NOISE / ARM / "shard-00-of-01.jsonl"


def ok_rows(condition: str) -> dict[int, dict]:
    """First scored row per seed: the runner never reruns a completed cell."""
    out: dict[int, dict] = {}
    for r in read_rows(REPO / shard_file(condition)):
        if not is_error(r) and r.get("arm") == ARM and r.get("noise") == NOISE \
                and r.get("pool") == CONDITIONS[condition]["pool"] and r.get("episode") == 0:
            out.setdefault(r["seed"], r)
    return out


def token_prices() -> dict:
    return dict(_load_script("build_v2_tables").TOKEN_PRICES)


def row_spend(rows: list[dict], prices: dict) -> tuple[float, int]:
    usd, tok = 0.0, 0
    for r in rows:
        p, c = r.get("prompt_tokens") or 0, r.get("completion_tokens") or 0
        tok += p + c
        if r.get("cost_usd") is not None:
            usd += r["cost_usd"]
        elif FAMILY in prices:
            usd += (p * prices[FAMILY][0] + c * prices[FAMILY][1]) / 1e6
    return usd, tok


def recorded_spend() -> tuple[float, int]:
    """Every row either condition has written, error rows included."""
    prices = token_prices()
    rows = [r for c in CONDITIONS for r in read_rows(REPO / shard_file(c))]
    return row_spend(rows, prices)


def runner_argv(condition: str, seeds: list[int], workers: int) -> list[str]:
    c = CONDITIONS[condition]
    return ["-u", "scripts/run_v2_ablation.py", "api",
            "--pool-root", str(POOL / c["pool"]), "--pool-label", c["pool"],
            "--seeds", ",".join(str(s) for s in seeds), "--noises", NOISE, "--all-noises",
            "--family", FAMILY, "--variants", VARIANT, "--episodes", "1",
            "--expect-gen-version", c["gen_version"],
            "--workers", str(workers), "--quota-breaker", "2",
            "--out", str(shard_file(condition)),
            "--traj-dir", str(TRAJ / c["pool"])]


# ------------------------------------------------------------------ plan
def _stats(vals: list[float]) -> dict | None:
    if not vals:
        return None
    return {"n": len(vals), "mean": sum(vals) / len(vals), "min": min(vals), "max": max(vals)}


def reference_usage() -> dict:
    prices = token_prices()
    rows = [r for r in read_rows(REPO / REFERENCE_ROWS)
            if all(r.get(k) == v for k, v in REFERENCE_CELL.items()) and not is_error(r)]
    tok = [(r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0) for r in rows]
    usd = [row_spend([r], prices)[0] for r in rows]
    return {"cell": REFERENCE_CELL, "file": str(REFERENCE_ROWS),
            "caveat": "same arm and noise on the registered 2.2 pool (seeds 601-660); a "
                      "sizing reference only, never a control",
            "n_ok_rows": len(rows), "models": sorted({str(r.get("model")) for r in rows if r.get("model")}),
            "tokens_per_episode": _stats(tok), "list_price_usd_per_episode": _stats(usd),
            "wall_s_per_episode": _stats([r["wall_s"] for r in rows if r.get("wall_s") is not None]),
            "price_usd_per_1m_tokens_in_out": list(prices.get(FAMILY, [])) or None}


def build_plan() -> dict:
    manifest = load_manifest()
    ref = reference_usage()
    n = len(eligible_seeds(manifest))
    episodes = 2 * n
    t, u = ref["tokens_per_episode"], ref["list_price_usd_per_episode"]
    return {
        "schema": SCHEMA, "decision": DECISION, "script": SCRIPT,
        "note": "Estimates from a reference cell. They are never written into an episode "
                "file, a table or the paper.",
        "cell": {"arm": ARM, "noise": NOISE, "episodes_per_world": 1, "key_env": KEY_ENV},
        "pool": {"design_sha256": manifest["design_sha256"],
                 "generator_sha256": manifest["generator_sha256"],
                 "seeds": manifest["summary"]["seeds"], "eligible_pairs": n,
                 "ineligible_pairs": manifest["summary"]["ineligible_pairs"]},
        "reference": ref,
        "estimate": {
            "episodes": episodes, "minimum_pairs_for_a_verdict": MIN_PAIRS,
            "tokens_at_reference_mean": None if not t else round(episodes * t["mean"]),
            "tokens_at_reference_max": None if not t else episodes * t["max"],
            "list_price_usd_at_reference_mean": None if not u else round(episodes * u["mean"], 4),
            "list_price_usd_at_reference_max": None if not u else round(episodes * u["max"], 4),
            "list_price_usd_for_minimum_pairs_at_reference_max":
                None if not u else round(2 * MIN_PAIRS * u["max"], 4),
        },
        "guard": "run takes --max-usd and/or --max-tokens as a cap on everything the two shard "
                 "files have ever recorded, error rows included, so a resumed run counts earlier "
                 "spend. A block is admitted only if it fits at the reference maximum; a block "
                 "that costs more than that can pass the cap by the difference.",
        "commands": {c: "uv run python " + " ".join(runner_argv(c, eligible_seeds(manifest)[:4], 4)[1:])
                     for c in CONDITIONS},
    }


def render_plan(plan: dict) -> str:
    ref, est = plan["reference"], plan["estimate"]

    def num(x, nd=0):
        return "n/a" if x is None else (f"{x:,.{nd}f}")
    t, u, w = ref["tokens_per_episode"], ref["list_price_usd_per_episode"], ref["wall_s_per_episode"]
    L = [
        "# v3 overlay agent run: plan and budget",
        "",
        f"Generated by `{SCRIPT} plan` ({plan['decision']}); do not edit. Post hoc, exploratory.",
        "Estimates only: nothing here is a measurement on overlay worlds.",
        "",
        (f"- Cell: `{plan['cell']['arm']}` at `{plan['cell']['noise']}`, one episode per world, "
        "two worlds per seed (control and overlay)."),
        f"- Pool: {plan['pool']['seeds']} seeds, {plan['pool']['eligible_pairs']} eligible pairs"
        + (f"; ineligible: {plan['pool']['ineligible_pairs']}" if plan['pool']['ineligible_pairs'] else "")
        + f" (`{OUT}/POOL_MANIFEST.json`).",
        (f"- Episodes for every eligible pair: {est['episodes']}. A verdict needs "
        f"{est['minimum_pairs_for_a_verdict']} complete pairs."),
        "",
        "## Reference cell",
        "",
        (f"`{ref['cell']['pool']}` / `{ref['cell']['noise']}` / `{ref['cell']['arm']}` in "
        f"`{ref['file']}`: {ref['n_ok_rows']} scored rows. {ref['caveat'][0].upper()}{ref['caveat'][1:]}."),
        "",
        "| per episode | mean | min | max |",
        "|---|---|---|---|",
        f"| tokens (prompt + completion) | {num(t and t['mean'])} | {num(t and t['min'])} | {num(t and t['max'])} |",
        f"| list price, USD | {num(u and u['mean'], 4)} | {num(u and u['min'], 4)} | {num(u and u['max'], 4)} |",
        f"| wall time, s | {num(w and w['mean'], 1)} | {num(w and w['min'], 1)} | {num(w and w['max'], 1)} |",
        "",
        (f"List price per 1M tokens (input, output): {ref['price_usd_per_1m_tokens_in_out']}, from "
        "`scripts/build_v2_tables.py::TOKEN_PRICES`. Cache discounts and plan quotas are not modelled."),
        "",
        "## Estimate for the whole pool",
        "",
        "| | at the reference mean | at the reference maximum |",
        "|---|---|---|",
        f"| tokens | {num(est['tokens_at_reference_mean'])} | {num(est['tokens_at_reference_max'])} |",
        (f"| list price, USD | {num(est['list_price_usd_at_reference_mean'], 2)} | "
        f"{num(est['list_price_usd_at_reference_max'], 2)} |"),
        "",
        (f"The {est['minimum_pairs_for_a_verdict']} pairs a verdict needs, at the reference maximum: "
        f"USD {num(est['list_price_usd_for_minimum_pairs_at_reference_max'], 2)}."),
        "",
        "## Guard",
        "",
        plan["guard"],
        "",
        "## What `run` launches",
        "",
        "One block of seeds, both conditions at once (first block shown):",
        "",
        *[f"    {cmd}" for cmd in plan["commands"].values()],
        "",
    ]
    return "\n".join(L)


# ------------------------------------------------------------------ run
class Budget:
    def __init__(self, max_usd: float | None, max_tokens: int | None, usd: float, tokens: int):
        self.max_usd, self.max_tokens, self.usd, self.tokens = max_usd, max_tokens, usd, tokens

    def allows(self, usd: float | None, tokens: float) -> bool:
        if self.max_tokens is not None and self.tokens + tokens > self.max_tokens:
            return False
        if self.max_usd is not None:
            if usd is None:
                return self.max_tokens is not None
            return self.usd + usd <= self.max_usd
        return True


def journal(row: dict) -> None:
    p = REPO / OUT / "run_journal.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(json.dumps({"ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **row},
                           sort_keys=True) + "\n")


def probe() -> int:
    """One 1-token request; the HTTP status only (the body can carry account ids)."""
    import urllib.error
    import urllib.request

    from malha.model.api import ARMS
    cfg = ARMS[FAMILY]
    body = json.dumps({"model": cfg["model"], "max_tokens": 1,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    req = urllib.request.Request(
        cfg["base_url"].rstrip("/") + "/chat/completions", data=body,
        headers={"Authorization": f"Bearer {os.environ[KEY_ENV]}", **cfg.get("headers", {}),
                 "content-type": "application/json", "user-agent": "curl/8.5.0"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:  # noqa: BLE001
        return 0


def _launch_pair(argvs: dict[str, list[str]]) -> dict[str, int]:
    """Both conditions of one block at the same time."""
    procs = {c: subprocess.Popen([sys.executable, *argv], cwd=REPO) for c, argv in argvs.items()}
    return {c: p.wait() for c, p in procs.items()}


def pending_by_seed(seeds: list[int]) -> dict[int, list[str]]:
    done = {c: ok_rows(c) for c in CONDITIONS}
    out = {s: [c for c in CONDITIONS if s not in done[c]] for s in seeds}
    return {s: v for s, v in out.items() if v}


def pool_drift(manifest: dict, seeds: list[int]) -> list[str]:
    from malha.forge.generator import world_hash
    want = {(w["condition"], w["seed"]): w.get("world_hash") for w in manifest["worlds"]}
    bad = []
    for s in seeds:
        for c in CONDITIONS:
            d = world_dir(c, s)
            if not (d / "world.json").exists():
                bad.append(f"{c}/seed{s}: missing")
            elif world_hash(d) != want[(c, s)]:
                bad.append(f"{c}/seed{s}: hash differs from POOL_MANIFEST.json")
    return bad


def api_client_installed() -> bool:
    """The runner imports `openai` inside each episode; without it every episode
    becomes a fatal error row (seen on the first block of this lane, kept)."""
    return importlib.util.find_spec("openai") is not None


def cmd_run(a, launch=_launch_pair, probe_fn=probe, frozen_fn=protocol_is_frozen,
            client_fn=None) -> int:
    def refuse(msg: str) -> int:
        print(f"{msg}\nnothing run, nothing written", file=sys.stderr)
        return EXIT_USAGE
    if a.max_usd is None and a.max_tokens is None:
        return refuse("run needs an explicit budget: --max-usd and/or --max-tokens")
    manifest = load_manifest()
    seeds = eligible_seeds(manifest)
    if a.pairs is not None:
        seeds = seeds[:a.pairs]
    pending = pending_by_seed(seeds)
    todo = [s for s in seeds if s in pending]
    ref = reference_usage()
    if not ref["n_ok_rows"]:
        return refuse(f"no reference rows in {REFERENCE_ROWS}: no worst case to guard with")
    worst_tok = ref["tokens_per_episode"]["max"]
    worst_usd = ref["list_price_usd_per_episode"]["max"] if ref["price_usd_per_1m_tokens_in_out"] else None
    if worst_usd is None and a.max_tokens is None:
        return refuse(f"{FAMILY} has no list price: give --max-tokens")
    usd0, tok0 = recorded_spend()
    budget = Budget(a.max_usd, a.max_tokens, usd0, tok0)
    blocks = [todo[i:i + a.block] for i in range(0, len(todo), a.block)]
    if a.dry_run:
        admitted = 0
        for b in blocks:
            n = sum(len(pending[s]) for s in b)
            if not budget.allows(None if worst_usd is None else n * worst_usd, n * worst_tok):
                break
            budget.usd += (worst_usd or 0) * n
            budget.tokens += worst_tok * n
            admitted += n
        print(json.dumps({"dry_run": True, "pending_episodes": sum(len(v) for v in pending.values()),
                          "admitted_at_reference_max": admitted,
                          "recorded_spend_usd": round(usd0, 6), "recorded_spend_tokens": tok0,
                          "first_block": {c: " ".join(runner_argv(c, blocks[0], a.workers))
                                          for c in CONDITIONS} if blocks else None}, indent=1))
        return EXIT_OK
    if not os.environ.get(KEY_ENV):
        return refuse(f"{KEY_ENV} is not set")
    if not (client_fn or api_client_installed)():
        return refuse("the runner's API client is not installed (`uv sync --extra api`)")
    ok, why = frozen_fn()
    if not ok:
        return refuse(f"protocol not frozen: {why}")
    drift = pool_drift(manifest, todo)
    if drift:
        return refuse("pool is not the one in POOL_MANIFEST.json (run `generate`):\n  "
                      + "\n  ".join(drift[:8]))
    if not todo:
        print("every eligible pair is complete")
        return EXIT_OK
    if not a.no_probe:
        http = probe_fn()
        journal({"event": "probe", "http": http})
        if http != 200:
            print(f"probe returned HTTP {http}: stopping before any episode")
            return EXIT_QUOTA if http == 429 else EXIT_ERRORS
    prices = token_prices()
    code, errors = EXIT_OK, False
    for b in blocks:
        argvs, n = {}, 0
        for c in CONDITIONS:
            cs = [s for s in b if c in pending[s]]
            if cs:
                argvs[c] = runner_argv(c, cs, a.workers)
                n += len(cs)
        if not budget.allows(None if worst_usd is None else n * worst_usd, n * worst_tok):
            code = EXIT_BUDGET
            break
        before = {c: len(read_rows(REPO / shard_file(c))) for c in argvs}
        rcs = launch(argvs)
        new = {c: read_rows(REPO / shard_file(c))[before[c]:] for c in argvs}
        usd, tok = row_spend([r for rows in new.values() for r in rows], prices)
        budget.usd += usd
        budget.tokens += tok
        kinds = sorted({r.get("error_kind") or "error" for rows in new.values() for r in rows if is_error(r)})
        journal({"event": "block", "seeds": b, "protocol_commit": why, "rc": rcs,
                 "new_ok": {c: sum(not is_error(r) for r in rows) for c, rows in new.items()},
                 "new_error_kinds": kinds, "recorded_spend_usd": round(budget.usd, 6),
                 "recorded_spend_tokens": budget.tokens})
        if EXIT_QUOTA in rcs.values():
            code = EXIT_QUOTA
            break
        if EXIT_LOCKED in rcs.values():
            code = EXIT_LOCKED
            break
        if any(rc not in (EXIT_OK, EXIT_ERRORS) for rc in rcs.values()):
            code = EXIT_ERRORS
            break
        if pending_by_seed(b):
            errors = True
            if any(k not in PROVIDER_KINDS for k in kinds):
                break       # a non-provider error is not healed by going on: stop and disclose
    if code == EXIT_OK and errors:
        code = EXIT_ERRORS
    print(json.dumps({"exit": code, "recorded_spend_usd": round(budget.usd, 6),
                      "recorded_spend_tokens": budget.tokens,
                      "pairs_complete": len(seeds) - len(pending_by_seed(seeds)),
                      "pairs_wanted": len(seeds)}, indent=1))
    return code


# ------------------------------------------------------------------ analysis
def sign_test_p(neg: int, pos: int) -> float | None:
    n = neg + pos
    if not n:
        return None
    k = min(neg, pos)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def paired(diffs: list[float]) -> dict:
    n = len(diffs)
    if not n:
        return {"n_pairs": 0}
    rng = random.Random(BOOTSTRAP_SEED)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(BOOTSTRAP_REPS))
    neg, pos = sum(d < 0 for d in diffs), sum(d > 0 for d in diffs)
    return {"n_pairs": n, "mean_difference": sum(diffs) / n,
            "ci95": [means[int(0.025 * BOOTSTRAP_REPS)], means[int(0.975 * BOOTSTRAP_REPS) - 1]],
            "pairs_lower_on_overlay": neg, "pairs_higher_on_overlay": pos,
            "pairs_equal": n - neg - pos, "sign_test_p_two_sided": sign_test_p(neg, pos)}


def verdict(primary: dict) -> str:
    if primary["n_pairs"] < MIN_PAIRS:
        return "not_evaluated"
    lo, hi = primary["ci95"]
    if hi < 0:
        return "fewer_false_positives_on_overlay"
    if lo > 0:
        return "more_false_positives_on_overlay"
    return "inconclusive"


def build_analysis() -> dict:
    from malha.eval.scorer import score
    fp_of = _load_script("audit_generator_realism").false_positives
    manifest = load_manifest()
    seeds = eligible_seeds(manifest)
    texture = set(texture_classes())
    rows = {c: ok_rows(c) for c in CONDITIONS}
    all_rows = {c: read_rows(REPO / shard_file(c)) for c in CONDITIONS}
    hashes = {(w["condition"], w["seed"]): w.get("signature") for w in manifest["worlds"]}
    complete = [s for s in seeds if all(s in rows[c] for c in CONDITIONS)]
    problems = []
    per = {c: {} for c in CONDITIONS}
    for c in CONDITIONS:
        for s in complete:
            r = rows[c][s]
            fps = fp_of(r)
            sc = score(r["defects"], r["findings"], Decimal(r["receita_bruta"]), "neutral")
            if (sc["fp"], sc["tp"], sc["fn"]) != (r["fp"], r["tp"], r["fn"]) or len(fps) != r["fp"]:
                problems.append(f"{c}/seed{s}: stored counts differ from a rescore")
            if r.get("gen_version") != CONDITIONS[c]["gen_version"]:
                problems.append(f"{c}/seed{s}: gen_version {r.get('gen_version')}")
            if r.get("world_signature") != hashes[(c, s)]:
                problems.append(f"{c}/seed{s}: world signature differs from POOL_MANIFEST.json")
            cls = Counter(f.get("defect_class") for f in fps)
            per[c][s] = {"fp": r["fp"], "tp": r["tp"], "fn": r["fn"],
                         "loss": float(Decimal(sc["expected_loss_brl"])),
                         "fp_texture": sum(n for k, n in cls.items() if k in texture),
                         "fp_other": sum(n for k, n in cls.items() if k not in texture),
                         "fp_classes": dict(sorted(cls.items(), key=lambda kv: str(kv[0])))}

    def diff(key):
        return [per["overlay"][s][key] - per["control"][s][key] for s in complete]

    def totals(c):
        cls = Counter()
        for s in complete:
            cls.update(per[c][s]["fp_classes"])
        return {**{k: sum(per[c][s][k] for s in complete) for k in ("fp", "tp", "fn", "fp_texture", "fp_other")},
                "worlds_with_fp": sum(per[c][s]["fp"] > 0 for s in complete),
                "fp_classes": dict(sorted(cls.items(), key=lambda kv: str(kv[0])))}

    primary = paired(diff("fp"))
    wm = {(w["condition"], w["seed"]): w for w in manifest["worlds"]}
    usd, tok = recorded_spend()
    return {
        "schema": SCHEMA, "decision": DECISION, "script": SCRIPT,
        "evidence": "post hoc, exploratory pilot (results/v3_overlay/PROTOCOL.json)",
        "inputs": {**{f"shard_{c}": {"path": str(shard_file(c)),
                                     "sha256": sha256(REPO / shard_file(c))
                                     if (REPO / shard_file(c)).exists() else None,
                                     "rows": len(all_rows[c]),
                                     "error_rows": sum(is_error(r) for r in all_rows[c])}
                      for c in CONDITIONS},
                   "pool_manifest_sha256": sha256(REPO / OUT / "POOL_MANIFEST.json"),
                   "protocol_sha256": sha256(REPO / OUT / "PROTOCOL.json")},
        "cell": {"arm": ARM, "noise": NOISE},
        "pairs": {"seeds_in_design": manifest["summary"]["seeds"], "eligible": len(seeds),
                  "complete": len(complete),
                  "incomplete_seeds": [s for s in seeds if s not in complete],
                  "interim": len(complete) < len(seeds)},
        "verdict": verdict(primary),
        "primary_fp_per_world": primary,
        "secondary": {"fp_texture_linked": paired(diff("fp_texture")),
                      "fp_other_classes": paired(diff("fp_other")),
                      "tp": paired(diff("tp")), "fn": paired(diff("fn")),
                      "neutral_loss_brl": paired(diff("loss"))},
        "totals_on_complete_pairs": {c: totals(c) for c in CONDITIONS},
        "floors_on_complete_pairs": {c: {a: {k: sum(wm[(c, s)]["floors"][a][k] for s in complete)
                                             for k in ("tp", "fp", "fn")} for a in FLOORS}
                                     for c in CONDITIONS},
        "run": {"models": sorted({str(r.get("model")) for c in CONDITIONS for r in rows[c].values()}),
                "response_models": sorted({m for c in CONDITIONS for r in rows[c].values()
                                           for m in (r.get("response_models") or [])}),
                "first_row_utc": min((r["ts_utc"] for c in CONDITIONS for r in rows[c].values()
                                      if r.get("ts_utc")), default=None),
                "last_row_utc": max((r["ts_utc"] for c in CONDITIONS for r in rows[c].values()
                                     if r.get("ts_utc")), default=None),
                "recorded_tokens": tok, "recorded_list_price_usd": round(usd, 6)},
        "problems": problems,
        "per_pair": [{"seed": s, **{c: per[c][s] for c in CONDITIONS}} for s in complete],
    }


def render_report(a: dict) -> str:
    p, pr = a["pairs"], a["primary_fp_per_world"]

    def line(name, d):
        if not d.get("n_pairs"):
            return f"| {name} | — | — | — | — |"
        return (f"| {name} | {d['mean_difference']:+.3f} | [{d['ci95'][0]:+.3f}, {d['ci95'][1]:+.3f}] | "
                f"{d['pairs_lower_on_overlay']} / {d['pairs_equal']} / {d['pairs_higher_on_overlay']} | "
                + ("—" if d["sign_test_p_two_sided"] is None else f"{d['sign_test_p_two_sided']:.3f}") + " |")
    L = [
        "# v3 overlay against agent false positives: paired run",
        "",
        (f"Generated by `{SCRIPT} analyze` ({a['decision']}); do not edit. Post hoc, exploratory: "
        "a pilot under `results/v3_overlay/PROTOCOL.json`, not a registered analysis."),
        "",
        (f"Cell `{a['cell']['arm']}` at `{a['cell']['noise']}`, one episode per world. Each seed is "
        "built twice from the same defect list: generator 2.2 (control) and 2.2 with the v3 overlay."),
        "",
        f"- Seeds in the design: {p['seeds_in_design']}; eligible pairs: {p['eligible']}; "
        f"complete pairs: {p['complete']}" + (" (**interim**: fewer than are eligible)" if p["interim"] and p["complete"] else "") + ".",
        f"- Verdict under the protocol's wording: **`{a['verdict']}`**.",
    ]
    if not p["complete"]:
        L += ["", ("No pair is complete. No agent row on overlay worlds is reported here because "
              "none exists; nothing is estimated in its place."), ""]
        return "\n".join(L)
    if a["verdict"] == "not_evaluated":
        L += [(f"- Fewer than {MIN_PAIRS} complete pairs: the numbers below are descriptive and "
              "carry no verdict.")]
    L += [
        "",
        "## Paired differences, overlay minus control",
        "",
        "| per world | mean difference | 95% bootstrap interval | pairs lower / equal / higher on overlay | sign test p |",
        "|---|---|---|---|---|",
        line("false positives (primary)", pr),
        line("false positives, texture-linked classes", a["secondary"]["fp_texture_linked"]),
        line("false positives, other classes", a["secondary"]["fp_other_classes"]),
        line("true positives", a["secondary"]["tp"]),
        line("false negatives", a["secondary"]["fn"]),
        line("neutral expected loss, BRL", a["secondary"]["neutral_loss_brl"]),
        "",
        "## Totals on the complete pairs",
        "",
        "| condition | FP | worlds with FP | FP texture-linked | FP other | TP | FN |",
        "|---|---|---|---|---|---|---|",
    ]
    for c, t in a["totals_on_complete_pairs"].items():
        L.append(f"| {c} | {t['fp']} | {t['worlds_with_fp']} | {t['fp_texture']} | {t['fp_other']} | {t['tp']} | {t['fn']} |")
    L += ["", "False positives by claimed class:", "", "| class | control | overlay |", "|---|---|---|"]
    tc, to = (a["totals_on_complete_pairs"][c]["fp_classes"] for c in ("control", "overlay"))
    for k in sorted(set(tc) | set(to), key=str):
        L.append(f"| `{k}` | {tc.get(k, 0)} | {to.get(k, 0)} |")
    L += ["", "Deterministic floors on the same worlds (no model):", "",
          "| condition | floor | TP | FP | FN |", "|---|---|---|---|---|"]
    for c, fl in a["floors_on_complete_pairs"].items():
        for arm, t in fl.items():
            L.append(f"| {c} | `{arm}` | {t['tp']} | {t['fp']} | {t['fn']} |")
    r = a["run"]
    L += [
        "",
        "## Run",
        "",
        (f"- Model string requested: {', '.join(r['models']) or 'n/a'}; reported by the provider: "
        f"{', '.join(r['response_models']) or 'not recorded'}."),
        f"- Rows written between {r['first_row_utc']} and {r['last_row_utc']} (UTC).",
        (f"- Recorded tokens: {r['recorded_tokens']:,}; list price USD {r['recorded_list_price_usd']:.2f} "
        "(every row, error rows included)."),
        f"- Incomplete eligible seeds: {p['incomplete_seeds'] or 'none'}.",
        f"- Consistency problems found while reading the rows: {a['problems'] or 'none'}.",
        "",
        "## What this does not show",
        "",
        ("- One model family, one noise level, one episode per world. Run-to-run variance of the "
        "agent is inside every pair difference."),
        "- The texture-linked split is by the class a finding claims, not by reading it.",
        ("- The overlay is not a generator version, its description/treatment split has had no "
        "fiscal review, and no registered number is touched by this run."),
        "",
    ]
    return "\n".join(L)


# ------------------------------------------------------------------ commands
def _write_or_check(files: dict[Path, str], check: bool) -> int:
    stale = [str(p) for p, text in files.items()
             if not (REPO / p).exists() or (REPO / p).read_text() != text]
    if check:
        for p in stale:
            print(f"STALE: {p}", file=sys.stderr)
        print("stale" if stale else "current")
        return EXIT_FAIL if stale else EXIT_OK
    for p, text in files.items():
        (REPO / p).parent.mkdir(parents=True, exist_ok=True)
        (REPO / p).write_text(text)
        print(f"wrote {p}")
    return EXIT_OK


def cmd_design(a) -> int:
    return _write_or_check({OUT / "design_801_860.json": dumps(build_design())}, a.check)


def cmd_generate(a) -> int:
    design = load_design()
    seeds = [w["seed"] for w in design["worlds"]]
    if a.check:
        committed = load_manifest()
        if committed["generator_sha256"] != generator_sha256():
            print("STALE: generator or overlay source changed since POOL_MANIFEST.json", file=sys.stderr)
            return EXIT_FAIL
        sample = seeds if a.sample is None else seeds[:: max(1, len(seeds) // a.sample)][:a.sample]
        want = {(w["condition"], w["seed"]): w for w in committed["worlds"]}
        # results/generated/ is ignored, so a fresh clone does not have it
        (REPO / POOL).parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=(REPO / POOL).parent) as tmp:
            got = emit_pool(sample, Path(tmp), a.workers)
        bad = [f"{r['condition']}/seed{r['seed']}" for r in got
               if jsonable(r) != want[(r["condition"], r["seed"])]]
        print(json.dumps({"worlds_rebuilt": len(got), "differ": bad}))
        return EXIT_FAIL if bad else EXIT_OK
    (REPO / POOL).mkdir(parents=True, exist_ok=True)
    manifest = build_manifest(emit_pool(seeds, REPO / POOL, a.workers))
    rc = _write_or_check({OUT / "POOL_MANIFEST.json": dumps(manifest)}, False)
    print(json.dumps(manifest["summary"], indent=1))
    return rc


def cmd_protocol(a) -> int:
    return _write_or_check({OUT / "PROTOCOL.json": dumps(build_protocol())}, a.check)


def cmd_plan(a) -> int:
    plan = build_plan()
    return _write_or_check({OUT / "PLAN.json": dumps(plan), OUT / "PLAN.md": render_plan(plan)}, a.check)


def cmd_status(_a) -> int:
    manifest = load_manifest()
    seeds = eligible_seeds(manifest)
    usd, tok = recorded_spend()
    out = {"eligible_pairs": len(seeds), "pairs_complete": len(seeds) - len(pending_by_seed(seeds)),
           "recorded_spend_usd": round(usd, 6), "recorded_spend_tokens": tok}
    for c in CONDITIONS:
        rows = read_rows(REPO / shard_file(c))
        out[c] = {"rows": len(rows), "scored_seeds": len(ok_rows(c)),
                  "error_rows_by_kind": dict(Counter(r.get("error_kind") or "error"
                                                     for r in rows if is_error(r)))}
    print(json.dumps(out, indent=1))
    return EXIT_OK


def cmd_analyze(a) -> int:
    an = build_analysis()
    return _write_or_check({OUT / "ANALYSIS.json": dumps(an), OUT / "REPORT.md": render_report(an)}, a.check)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("design", "protocol", "plan", "analyze"):
        sub.add_parser(name).add_argument("--check", action="store_true")
    g = sub.add_parser("generate")
    g.add_argument("--check", action="store_true")
    g.add_argument("--sample", type=int, default=None, help="with --check: rebuild N seeds, spread over the design")
    g.add_argument("--workers", type=int, default=4)
    sub.add_parser("status")
    r = sub.add_parser("run")
    r.add_argument("--max-usd", type=float, default=None)
    r.add_argument("--max-tokens", type=int, default=None)
    r.add_argument("--pairs", type=int, default=None, help="only the first N eligible seeds")
    r.add_argument("--block", type=int, default=4, help="seeds per paired launch")
    r.add_argument("--workers", type=int, default=4, help="runner threads per condition")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--no-probe", action="store_true")
    a = ap.parse_args(argv)
    os.chdir(REPO)
    return {"design": cmd_design, "generate": cmd_generate, "protocol": cmd_protocol,
            "plan": cmd_plan, "status": cmd_status, "run": cmd_run, "analyze": cmd_analyze}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
