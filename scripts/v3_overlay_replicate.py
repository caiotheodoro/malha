"""Second episode for the paired overlay run of D078, and the comparison that run
could not make: the same world judged twice (docs/DECISIONS.md D088;
docs/V3_OVERLAY_HARNESS.md).

POST HOC and exploratory, like D078. D078 ran one episode per world, so the
run-to-run variance of the agent sat inside every pair difference and no
same-world comparison existed. This script adds episode 1 on the same worlds,
same cell, same runner, and three readings fixed before any episode-1 row:

  replication  overlay minus control on episode 1 alone (D078's statistic,
               interval and verdict wording, on rows D078 never saw)
  retest       episode 1 minus episode 0 inside each condition: the worlds are
               byte-identical, so a non-zero shift is the agent/provider, not
               the generator
  pooled       overlay minus control on the per-world mean of both episodes

Nothing D078 wrote is edited. Its two shard files are the sealed episode-0
input: `seed` copies them byte for byte to results/v3_overlay/replicate/shards/
and the unchanged runner, asked for two episodes, appends only episode 1 after
them (its resume key includes the episode). Every command verifies that the
replicate shard still begins with the D078 bytes.

  protocol  results/v3_overlay/replicate/PROTOCOL.json; `run` refuses unless it
            is what this script writes and is committed
  plan      budget from the rows D078 measured on these same worlds
  seed      copy the D078 shards as the episode-0 prefix (no model call)
  run       D078's budget-guarded, resume-safe, paired launcher, on episode 1
  status    counts from the replicate shards
  analyze   the three readings; rows that do not exist are never imputed
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/v3_overlay_replicate.py"
SCHEMA = "malha-v3-overlay-replicate-1"
DECISION = "D088"
OUT = Path("results/v3_overlay/replicate")
EPISODE = 1
METRICS = ("fp", "fp_texture", "fp_other", "tp", "fn", "loss")


def _harness():
    key = "_malha_v3_overlay_harness"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / "v3_overlay_harness.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


H = _harness()
D078_SHARD = H.shard_file            # bound before `run` repoints the harness
D078_PROTOCOL = H.OUT / "PROTOCOL.json"
CONDITIONS = H.CONDITIONS


# ------------------------------------------------------------------ files
def shard_file(condition: str) -> Path:
    return OUT / "shards" / CONDITIONS[condition]["pool"] / H.NOISE / H.ARM / "shard-00-of-01.jsonl"


def prefix_problem(condition: str) -> str | None:
    """The replicate shard must begin with the D078 shard, byte for byte."""
    src, dst = REPO / D078_SHARD(condition), REPO / shard_file(condition)
    if not dst.exists():
        return f"{shard_file(condition)} is missing (run `{SCRIPT} seed`)"
    if not dst.read_bytes().startswith(src.read_bytes()):
        return f"{shard_file(condition)} does not begin with the bytes of {D078_SHARD(condition)}"
    return None


def ok_rows(condition: str, episode: int = EPISODE) -> dict[int, dict]:
    """First scored row per seed for one episode index."""
    out: dict[int, dict] = {}
    for r in H.read_rows(REPO / shard_file(condition)):
        if not H.is_error(r) and r.get("arm") == H.ARM and r.get("noise") == H.NOISE \
                and r.get("pool") == CONDITIONS[condition]["pool"] and r.get("episode") == episode:
            out.setdefault(r["seed"], r)
    return out


def new_rows(condition: str) -> list[dict]:
    """Rows written after the D078 prefix: what this decision spent."""
    n = len(H.read_rows(REPO / D078_SHARD(condition)))
    return H.read_rows(REPO / shard_file(condition))[n:]


def runner_argv(condition: str, seeds: list[int], workers: int) -> list[str]:
    c = CONDITIONS[condition]
    return ["-u", "scripts/run_v2_ablation.py", "api",
            "--pool-root", str(H.POOL / c["pool"]), "--pool-label", c["pool"],
            "--seeds", ",".join(str(s) for s in seeds), "--noises", H.NOISE, "--all-noises",
            "--family", H.FAMILY, "--variants", H.VARIANT, "--episodes", str(EPISODE + 1),
            "--expect-gen-version", c["gen_version"],
            "--workers", str(workers), "--quota-breaker", "2",
            "--out", str(shard_file(condition)),
            "--traj-dir", str(H.TRAJ / c["pool"])]


def journal(row: dict) -> None:
    p = REPO / OUT / "run_journal.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        f.write(json.dumps({"ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **row},
                           sort_keys=True) + "\n")


# ------------------------------------------------------------------ protocol
def build_protocol() -> dict:
    d078 = json.loads((REPO / D078_PROTOCOL).read_text())
    return {
        "schema": SCHEMA, "decision": DECISION, "script": SCRIPT,
        "status": ("POST HOC, exploratory. Not a registration; fixed before the first episode-1 "
                   "row by being committed first. Written after the D078 result was seen: the "
                   "choice to replicate was made knowing episode 0. It changes no registered "
                   "hypothesis, pool, row or verdict, and it does not change D078's verdict."),
        "extends": {"decision": "D078", "protocol": str(D078_PROTOCOL),
                    "protocol_sha256": H.sha256(REPO / D078_PROTOCOL)},
        "question": ("Does the D078 difference hold on a second, independent episode, and how "
                     "large is the difference between two episodes on the same world?"),
        "cell": d078["cell"] | {"episodes_per_world": 2, "episode_added": EPISODE},
        "worlds": ("the D078 pool (results/v3_overlay/POOL_MANIFEST.json): same seeds, same "
                   "eligibility, no replacement"),
        "episode_0": ("the D078 shard files, byte for byte, as the prefix of the replicate shard "
                      "files; not rerun, not rescored into a different number"),
        "order": d078["order"],
        "missing": ("a seed enters a reading only when every row that reading needs is scored. "
                    "Error rows are retried by rerunning, never imputed."),
        "stopping": d078["stopping"],
        "bootstrap": d078["primary"]["interval"],
        "min_units": H.MIN_PAIRS,
        "readings": {
            "replication": {
                "statistic": "mean over seeds of fp(overlay, episode 1) - fp(control, episode 1)",
                "verdict": d078["primary"]["verdict"],
                "secondary": "the D078 secondaries on episode 1: texture-linked, other classes, tp, fn, neutral loss",
            },
            "retest": {
                "statistic": ("per condition, mean over seeds of fp(episode 1) - fp(episode 0) on "
                              "the same world"),
                "verdict": {"no_shift_detected": "interval contains 0",
                            "shift_between_episodes": "interval excludes 0",
                            "not_evaluated": f"fewer than {H.MIN_PAIRS} seeds"},
                "reading": ("the two episodes were run in different sessions, so a shift mixes "
                            "agent variance with any provider change between sessions; this is "
                            "why the comparison of conditions is only ever made inside one episode "
                            "index or on both pooled"),
                "also_reported": ("standard deviation and mean absolute value of the same-world "
                                  "difference, beside the standard deviation of the overlay-minus-"
                                  "control difference in each episode; descriptive, no verdict"),
            },
            "pooled": {
                "statistic": ("mean over seeds of mean_e fp(overlay, e) - mean_e fp(control, e), "
                              "e in {0, 1}, seeds with all four rows"),
                "verdict": d078["primary"]["verdict"],
            },
            "stability": {
                "statistic": ("mean over seeds of [fp(overlay,1) - fp(control,1)] - "
                              "[fp(overlay,0) - fp(control,0)]"),
                "verdict": {"no_change_detected": "interval contains 0",
                            "effect_differs_between_episodes": "interval excludes 0",
                            "not_evaluated": f"fewer than {H.MIN_PAIRS} seeds"},
            },
        },
        "attribution_rule": d078["attribution_rule"],
        "limits": [
            "still one model family and one noise level",
            "two episodes estimate run-to-run variance from one difference per world",
            "episode 1 was launched hours after episode 0; only conditions inside an episode are paired in time",
            d078["limits"][2],
        ],
    }


def _git(*a):
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=False)


def protocol_is_frozen() -> tuple[bool, str]:
    p = OUT / "PROTOCOL.json"
    if not (REPO / p).exists() or json.loads((REPO / p).read_text()) != H.jsonable(build_protocol()):
        return False, f"{p} is missing or is not what `{SCRIPT} protocol` writes"
    if _git("ls-files", "--error-unmatch", str(p)).returncode != 0:
        return False, f"{p} is not tracked by git"
    if _git("diff", "--quiet", "HEAD", "--", str(p)).returncode != 0:
        return False, f"{p} differs from the committed version"
    for c in CONDITIONS:
        if _git("diff", "--quiet", "HEAD", "--", str(D078_SHARD(c))).returncode != 0:
            return False, f"{D078_SHARD(c)} differs from the committed version"
        bad = prefix_problem(c)
        if bad:
            return False, bad
    return True, _git("log", "-1", "--format=%H", "--", str(p)).stdout.strip()


# ------------------------------------------------------------------ plan
def measured_usage() -> dict:
    """Per-episode usage D078 recorded on these same worlds (scored rows)."""
    prices = H.token_prices()
    rows = [r for c in CONDITIONS for r in H.read_rows(REPO / D078_SHARD(c)) if not H.is_error(r)]
    tok = [(r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0) for r in rows]
    usd = [H.row_spend([r], prices)[0] for r in rows]
    return {"source": [str(D078_SHARD(c)) for c in CONDITIONS], "n_scored_rows": len(rows),
            "tokens_per_episode": {"mean": sum(tok) / len(tok), "max": max(tok)} if tok else None,
            "list_price_usd_per_episode": {"mean": sum(usd) / len(usd), "max": max(usd)} if usd else None}


def build_plan() -> dict:
    seeds = H.eligible_seeds(H.load_manifest())
    m, ref = measured_usage(), H.reference_usage()
    n = len(seeds) * len(CONDITIONS)
    prior_usd, prior_tok = H.row_spend(
        [r for c in CONDITIONS for r in H.read_rows(REPO / D078_SHARD(c))], H.token_prices())
    guard_usd = ref["list_price_usd_per_episode"]["max"]
    return {"schema": SCHEMA, "decision": DECISION, "script": SCRIPT,
            "episodes_to_add": n, "eligible_pairs": len(seeds),
            "measured_on_these_worlds": m,
            "estimate_usd": {"at_measured_mean": n * m["list_price_usd_per_episode"]["mean"],
                             "at_measured_max": n * m["list_price_usd_per_episode"]["max"],
                             "at_guard_worst_case": n * guard_usd},
            "estimate_tokens_at_measured_mean": n * m["tokens_per_episode"]["mean"],
            "prefix_spend": {"usd": round(prior_usd, 6), "tokens": prior_tok},
            "cap_needed_usd_at_guard_worst_case": prior_usd + n * guard_usd,
            "guard": ("the cap given to `run` is on everything the replicate shard files hold, "
                      "the copied D078 rows included; a block is admitted only if it fits at the "
                      "maximum of the D078 reference cell (seeds 601-660), as in D078")}


def render_plan(p: dict) -> str:
    m = p["measured_on_these_worlds"]
    return "\n".join([
        "# v3 overlay, second episode: plan and budget",
        "",
        f"Generated by `{SCRIPT} plan` ({DECISION}); do not edit. Post hoc, exploratory. Estimates, not results.",
        "",
        f"- Episodes to add: {p['episodes_to_add']} (episode {EPISODE} on {p['eligible_pairs']} eligible pairs, two conditions).",
        f"- Sizing rows: the {m['n_scored_rows']} scored episode-0 rows D078 recorded on these same worlds.",
        "",
        "| per episode | mean | max |",
        "|---|---|---|",
        f"| tokens | {m['tokens_per_episode']['mean']:,.0f} | {m['tokens_per_episode']['max']:,} |",
        f"| list price, USD | {m['list_price_usd_per_episode']['mean']:.4f} | {m['list_price_usd_per_episode']['max']:.4f} |",
        "",
        (f"- Estimate for the added episodes: USD {p['estimate_usd']['at_measured_mean']:.2f} at the measured mean, "
        f"{p['estimate_usd']['at_measured_max']:.2f} at the measured maximum, "
        f"{p['estimate_usd']['at_guard_worst_case']:.2f} at the guard's worst case."),
        f"- Already in the shard files (the D078 rows): USD {p['prefix_spend']['usd']:.2f}, {p['prefix_spend']['tokens']:,} tokens.",
        f"- A cap that admits every block: USD {p['cap_needed_usd_at_guard_worst_case']:.2f}.",
        f"- Guard: {p['guard']}.",
        "",
        "    uv run python scripts/v3_overlay_replicate.py seed",
        f"    uv run python scripts/v3_overlay_replicate.py run --max-usd {math.ceil(p['cap_needed_usd_at_guard_worst_case'])}",
        "",
    ])


# ------------------------------------------------------------------ run
def cmd_seed(_a) -> int:
    for c in CONDITIONS:
        dst = REPO / shard_file(c)
        if dst.exists():
            bad = prefix_problem(c)
            if bad:
                print(bad, file=sys.stderr)
                return H.EXIT_FAIL
            print(f"kept {shard_file(c)}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((REPO / D078_SHARD(c)).read_bytes())
        print(f"wrote {shard_file(c)}")
    return H.EXIT_OK


def cmd_run(a, launch=None, **kw) -> int:
    """D078's launcher with its file, row filter, argv and journal pointed at
    episode 1. Budget, probe, drift check, block loop and exit codes are D078's."""
    seeds = H.eligible_seeds(H.load_manifest())
    for c in CONDITIONS:
        bad = prefix_problem(c)
        missing = [] if bad else [s for s in seeds if s not in ok_rows(c, 0)]
        if bad or missing:
            print(bad or f"{c}: no scored episode-0 row for seeds {missing}; the runner would "
                  "rerun episode 0\nnothing run, nothing written", file=sys.stderr)
            return H.EXIT_USAGE
    saved = {k: getattr(H, k) for k in ("shard_file", "ok_rows", "runner_argv", "journal")}
    H.shard_file, H.ok_rows, H.runner_argv, H.journal = shard_file, ok_rows, runner_argv, journal
    try:
        if launch is not None:
            kw["launch"] = launch
        return H.cmd_run(a, **({"frozen_fn": protocol_is_frozen} | kw))
    finally:
        for k, v in saved.items():
            setattr(H, k, v)


def cmd_status(_a) -> int:
    seeds = H.eligible_seeds(H.load_manifest())
    usd, tok = H.row_spend([r for c in CONDITIONS for r in new_rows(c)], H.token_prices())
    out = {"eligible_pairs": len(seeds), "added_spend_usd": round(usd, 6), "added_spend_tokens": tok,
           "prefix_problems": [p for p in (prefix_problem(c) for c in CONDITIONS) if p]}
    for c in CONDITIONS:
        rows = new_rows(c)
        out[c] = {"episode_0_scored": len(ok_rows(c, 0)), "episode_1_scored": len(ok_rows(c, EPISODE)),
                  "new_rows": len(rows),
                  "new_error_rows_by_kind": dict(Counter(r.get("error_kind") or "error"
                                                         for r in rows if H.is_error(r)))}
    print(json.dumps(out, indent=1))
    return H.EXIT_OK


# ------------------------------------------------------------------ analysis
def row_metrics(r: dict, texture: set, fp_of, score) -> tuple[dict, bool]:
    fps = fp_of(r)
    sc = score(r["defects"], r["findings"], Decimal(r["receita_bruta"]), "neutral")
    consistent = (sc["fp"], sc["tp"], sc["fn"]) == (r["fp"], r["tp"], r["fn"]) and len(fps) == r["fp"]
    cls = Counter(f.get("defect_class") for f in fps)
    return {"fp": r["fp"], "tp": r["tp"], "fn": r["fn"],
            "loss": float(Decimal(sc["expected_loss_brl"])),
            "fp_texture": sum(n for k, n in cls.items() if k in texture),
            "fp_other": sum(n for k, n in cls.items() if k not in texture),
            "fp_classes": dict(sorted(cls.items(), key=lambda kv: str(kv[0])))}, consistent


def summary(diffs: list[float]) -> dict:
    """D078's bootstrap and sign test, with direction-neutral key names."""
    p = H.paired(diffs)
    if not p["n_pairs"]:
        return {"n": 0}
    n, m = p["n_pairs"], p["mean_difference"]
    return {"n": n, "mean_difference": m, "ci95": p["ci95"],
            "lower": p["pairs_lower_on_overlay"], "equal": p["pairs_equal"],
            "higher": p["pairs_higher_on_overlay"], "sign_test_p_two_sided": p["sign_test_p_two_sided"],
            "sd": math.sqrt(sum((d - m) ** 2 for d in diffs) / (n - 1)) if n > 1 else None,
            "mean_abs": sum(abs(d) for d in diffs) / n}


def zero_verdict(s: dict, contains: str, excludes: str) -> str:
    if s.get("n", 0) < H.MIN_PAIRS:
        return "not_evaluated"
    return contains if s["ci95"][0] <= 0 <= s["ci95"][1] else excludes


def direction_verdict(s: dict) -> str:
    return H.verdict({"n_pairs": s.get("n", 0), "ci95": s.get("ci95")})


def build_analysis() -> dict:
    from malha.eval.scorer import score
    fp_of = H._load_script("audit_generator_realism").false_positives
    manifest = H.load_manifest()
    seeds = H.eligible_seeds(manifest)
    texture = set(H.texture_classes())
    sig = {(w["condition"], w["seed"]): w.get("signature") for w in manifest["worlds"]}
    problems = [p for p in (prefix_problem(c) for c in CONDITIONS) if p]
    per: dict = {}
    rows_by = {(c, e): ok_rows(c, e) for c in CONDITIONS for e in (0, EPISODE)}
    for (c, e), rows in rows_by.items():
        for s in seeds:
            if s not in rows:
                continue
            r = rows[s]
            per[(c, e, s)], ok = row_metrics(r, texture, fp_of, score)
            if not ok:
                problems.append(f"{c}/seed{s}/ep{e}: stored counts differ from a rescore")
            if r.get("gen_version") != CONDITIONS[c]["gen_version"]:
                problems.append(f"{c}/seed{s}/ep{e}: gen_version {r.get('gen_version')}")
            if r.get("world_signature") != sig[(c, s)]:
                problems.append(f"{c}/seed{s}/ep{e}: world signature differs from POOL_MANIFEST.json")

    def have(s, cells):
        return all((c, e, s) in per for c, e in cells)

    def effect(e):
        ss = [s for s in seeds if have(s, [("control", e), ("overlay", e)])]
        return ss, {k: summary([per[("overlay", e, s)][k] - per[("control", e, s)][k] for s in ss])
                    for k in METRICS}

    def totals(c, e, ss):
        cls = Counter()
        for s in ss:
            cls.update(per[(c, e, s)]["fp_classes"])
        return {**{k: sum(per[(c, e, s)][k] for s in ss) for k in ("fp", "tp", "fn", "fp_texture", "fp_other")},
                "worlds_with_fp": sum(per[(c, e, s)]["fp"] > 0 for s in ss),
                "fp_classes": dict(sorted(cls.items(), key=lambda kv: str(kv[0])))}

    s1, eff1 = effect(EPISODE)
    all4 = [s for s in seeds if have(s, [(c, e) for c in CONDITIONS for e in (0, EPISODE)])]
    _, eff0 = effect(0)
    retest = {}
    for c in CONDITIONS:
        ss = [s for s in seeds if have(s, [(c, 0), (c, EPISODE)])]
        st = {k: summary([per[(c, EPISODE, s)][k] - per[(c, 0, s)][k] for s in ss]) for k in METRICS}
        retest[c] = {"seeds": len(ss), **st,
                     "verdict": zero_verdict(st["fp"], "no_shift_detected", "shift_between_episodes")}
    pooled = {k: summary([(per[("overlay", 0, s)][k] + per[("overlay", EPISODE, s)][k]) / 2
                          - (per[("control", 0, s)][k] + per[("control", EPISODE, s)][k]) / 2
                          for s in all4]) for k in METRICS}
    stab = summary([(per[("overlay", EPISODE, s)]["fp"] - per[("control", EPISODE, s)]["fp"])
                    - (per[("overlay", 0, s)]["fp"] - per[("control", 0, s)]["fp"]) for s in all4])
    added = [r for c in CONDITIONS for r in new_rows(c)]
    usd, tok = H.row_spend(added, H.token_prices())
    ep1 = [r for c in CONDITIONS for r in rows_by[(c, EPISODE)].values()]
    return {
        "schema": SCHEMA, "decision": DECISION, "script": SCRIPT,
        "evidence": f"post hoc, exploratory ({OUT / 'PROTOCOL.json'})",
        "inputs": {**{f"shard_{c}": {"path": str(shard_file(c)),
                                     "sha256": H.sha256(REPO / shard_file(c)) if (REPO / shard_file(c)).exists() else None,
                                     "d078_prefix_sha256": H.sha256(REPO / D078_SHARD(c)),
                                     "new_rows": len(new_rows(c)),
                                     "new_error_rows": sum(H.is_error(r) for r in new_rows(c))}
                      for c in CONDITIONS},
                   "pool_manifest_sha256": H.sha256(REPO / H.OUT / "POOL_MANIFEST.json"),
                   "protocol_sha256": H.sha256(REPO / OUT / "PROTOCOL.json")},
        "cell": {"arm": H.ARM, "noise": H.NOISE, "episodes": [0, EPISODE]},
        "seeds": {"eligible": len(seeds), "episode_1_pairs": len(s1), "all_four_rows": len(all4),
                  "episode_1_incomplete": [s for s in seeds if s not in s1],
                  "interim": len(s1) < len(seeds)},
        "replication": {"verdict": direction_verdict(eff1["fp"]), **eff1},
        "episode_0_on_same_seeds": eff0,
        "retest": retest,
        "pooled": {"verdict": direction_verdict(pooled["fp"]), **pooled},
        "stability": {"verdict": zero_verdict(stab, "no_change_detected", "effect_differs_between_episodes"),
                      "fp": stab},
        "totals": {c: {f"episode_{e}": totals(c, e, all4) for e in (0, EPISODE)} for c in CONDITIONS},
        "run": {"models": sorted({str(r.get("model")) for r in ep1}),
                "response_models": sorted({m for r in ep1 for m in (r.get("response_models") or [])}),
                "first_row_utc": min((r["ts_utc"] for r in ep1 if r.get("ts_utc")), default=None),
                "last_row_utc": max((r["ts_utc"] for r in ep1 if r.get("ts_utc")), default=None),
                "added_tokens": tok, "added_list_price_usd": round(usd, 6)},
        "problems": problems,
        "per_seed": [{"seed": s, **{f"{c}_ep{e}": {k: per[(c, e, s)][k] for k in METRICS}
                                    for c in CONDITIONS for e in (0, EPISODE) if (c, e, s) in per}}
                     for s in seeds],
    }


def render_report(a: dict) -> str:
    def line(name, d):
        if not d.get("n"):
            return f"| {name} | 0 | — | — | — | — |"
        p = d["sign_test_p_two_sided"]
        return (f"| {name} | {d['n']} | {d['mean_difference']:+.3f} | [{d['ci95'][0]:+.3f}, {d['ci95'][1]:+.3f}] | "
                f"{d['lower']} / {d['equal']} / {d['higher']} | " + ("—" if p is None else f"{p:.3f}") + " |")
    head = ["| per world | seeds | mean difference | 95% bootstrap interval | lower / equal / higher | sign test p |",
            "|---|---|---|---|---|---|"]
    names = {"fp": "false positives (primary)", "fp_texture": "false positives, texture-linked classes",
             "fp_other": "false positives, other classes", "tp": "true positives", "fn": "false negatives",
             "loss": "neutral expected loss, BRL"}
    s = a["seeds"]
    L = [
        "# v3 overlay against agent false positives: second episode",
        "",
        (f"Generated by `{SCRIPT} analyze` ({a['decision']}); do not edit. Post hoc, exploratory: "
         f"readings fixed in `{OUT / 'PROTOCOL.json'}` before any episode-1 row, after the D078 result was known."),
        "",
        (f"Cell `{a['cell']['arm']}` at `{a['cell']['noise']}`. Episode 0 is the D078 run, byte for byte; "
         "episode 1 is new, on the same worlds."),
        "",
        f"- Eligible pairs: {s['eligible']}; pairs with episode 1 in both conditions: {s['episode_1_pairs']}"
        + (" (**interim**: fewer than are eligible)" if s["interim"] and s["episode_1_pairs"] else "")
        + f"; seeds with all four rows: {s['all_four_rows']}.",
    ]
    if not s["episode_1_pairs"]:
        L += ["", ("No episode-1 pair is complete. No episode-1 number is reported because none exists; "
                   "nothing is estimated in its place."), ""]
        return "\n".join(L)
    L += [
        f"- Replication on episode 1 alone: **`{a['replication']['verdict']}`**.",
        f"- Both episodes pooled: **`{a['pooled']['verdict']}`**.",
        (f"- Same world, episode 1 against episode 0: control **`{a['retest']['control']['verdict']}`**, "
        f"overlay **`{a['retest']['overlay']['verdict']}`**."),
        f"- Overlay-minus-control difference, episode 1 against episode 0: **`{a['stability']['verdict']}`**.",
        "",
        "## Replication: overlay minus control, episode 1 only",
        "", *head, *[line(names[k], a["replication"][k]) for k in METRICS],
        "",
        "Episode 0 on the same seeds (the D078 rows), for comparison:",
        "", *head, *[line(names[k], a["episode_0_on_same_seeds"][k]) for k in ("fp", "fp_texture", "fp_other")],
        "",
        "## Retest: episode 1 minus episode 0 on the same world",
        "",
        ("The world is byte-identical between the two episodes. The episodes were run in different "
         "sessions, so a shift mixes agent variance with any provider change between sessions."),
        "", *head,
    ]
    for c in CONDITIONS:
        L += [line(f"{c}: {names[k]}", a["retest"][c][k]) for k in ("fp", "tp", "loss")]

    def f3(x):
        return "—" if x is None else f"{x:.3f}"
    L += [
        "",
        "Spread of false positives per world (descriptive, no verdict):",
        "",
        "| difference | standard deviation | mean absolute value |",
        "|---|---|---|",
        *[f"| same world, episode 1 minus episode 0, {c} | {f3(a['retest'][c]['fp'].get('sd'))} | {f3(a['retest'][c]['fp'].get('mean_abs'))} |"
          for c in CONDITIONS],
        f"| overlay minus control, episode 0 | {f3(a['episode_0_on_same_seeds']['fp'].get('sd'))} | {f3(a['episode_0_on_same_seeds']['fp'].get('mean_abs'))} |",
        f"| overlay minus control, episode 1 | {f3(a['replication']['fp'].get('sd'))} | {f3(a['replication']['fp'].get('mean_abs'))} |",
        "",
        "## Both episodes pooled: overlay minus control on the per-world mean",
        "", *head, *[line(names[k], a["pooled"][k]) for k in METRICS],
        "",
        "## Stability: the overlay-minus-control difference, episode 1 minus episode 0",
        "", *head, line(names["fp"], a["stability"]["fp"]),
        "",
        "## Totals on seeds with all four rows",
        "",
        "| condition | episode | FP | worlds with FP | FP texture-linked | FP other | TP | FN |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c, eps in a["totals"].items():
        for e, t in eps.items():
            L.append(f"| {c} | {e[-1]} | {t['fp']} | {t['worlds_with_fp']} | {t['fp_texture']} | {t['fp_other']} | {t['tp']} | {t['fn']} |")
    classes = sorted({k for eps in a["totals"].values() for t in eps.values() for k in t["fp_classes"]}, key=str)
    L += ["", "False positives by claimed class:", "",
          "| class | control ep 0 | control ep 1 | overlay ep 0 | overlay ep 1 |", "|---|---|---|---|---|"]
    for k in classes:
        L.append(f"| `{k}` | " + " | ".join(str(a["totals"][c][f"episode_{e}"]["fp_classes"].get(k, 0))
                                            for c in CONDITIONS for e in (0, EPISODE)) + " |")
    r = a["run"]
    new_err = sum(a["inputs"][f"shard_{c}"]["new_error_rows"] for c in CONDITIONS)
    L += [
        "",
        "## Run",
        "",
        (f"- Model string requested: {', '.join(r['models']) or 'n/a'}; reported by the provider: "
         f"{', '.join(r['response_models']) or 'not recorded'}."),
        f"- Episode-1 rows written between {r['first_row_utc']} and {r['last_row_utc']} (UTC).",
        (f"- Tokens added by this run: {r['added_tokens']:,}; list price USD {r['added_list_price_usd']:.2f} "
         f"(every new row, error rows included; new error rows: {new_err})."),
        f"- Eligible seeds without an episode-1 pair: {s['episode_1_incomplete'] or 'none'}.",
        f"- Consistency problems found while reading the rows: {a['problems'] or 'none'}.",
        "",
        "## What this does not show",
        "",
        "- Still one model family and one noise level.",
        "- Two episodes give one same-world difference per world; the spread above is an estimate from that.",
        ("- Episode 1 ran hours after episode 0. Conditions are paired in time only inside an episode, "
         "so the retest row is not a clean measure of agent variance."),
        ("- The overlay is not a generator version, its description/treatment split has had no "
         "fiscal review, and no registered number is touched by this run."),
        "",
    ]
    return "\n".join(L)


# ------------------------------------------------------------------ commands
def cmd_protocol(a) -> int:
    return H._write_or_check({OUT / "PROTOCOL.json": H.dumps(build_protocol())}, a.check)


def cmd_plan(a) -> int:
    p = build_plan()
    return H._write_or_check({OUT / "PLAN.json": H.dumps(p), OUT / "PLAN.md": render_plan(p)}, a.check)


def cmd_analyze(a) -> int:
    an = build_analysis()
    return H._write_or_check({OUT / "ANALYSIS.json": H.dumps(an), OUT / "REPORT.md": render_report(an)}, a.check)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("protocol", "plan", "analyze"):
        sub.add_parser(name).add_argument("--check", action="store_true")
    sub.add_parser("seed")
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
    return {"protocol": cmd_protocol, "plan": cmd_plan, "seed": cmd_seed, "status": cmd_status,
            "run": cmd_run, "analyze": cmd_analyze}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
