"""POST HOC: the readings of results/v22/frontier_shards/SPEC.md computed on the
rows measured after the freeze (docs/DECISIONS.md D091).

The lane's own program, results/v22/frontier_shards/analyze.py, is the
analysis: this script loads its source unchanged, replaces the one statement
that names the lane's shard files with the post hoc files under
results/v22/missing_cells/measured/frontier_shards/ (the lane file where a
cell has no post hoc file), drops the two statements that write and print, and
executes the rest. Nothing under results/v22/frontier_shards/ is written; the
lane's analysis.json keeps describing the lane as it stopped. The sha256 of
analyze.py and of SPEC.md are recorded in the output.

Writes  results/v22/missing_cells/FRONTIER_POSTHOC.json
        docs/V22_MISSING_CELLS_FRONTIER.md
`--check` exits 1 when either is stale. No model call, no world needed.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LANE = REPO / "results/v22/frontier_shards"
ANALYZE = LANE / "analyze.py"
OUT = REPO / "results/v22/missing_cells/FRONTIER_POSTHOC.json"
DOC = REPO / "docs/V22_MISSING_CELLS_FRONTIER.md"
ARMS = ("agent_v2_ledger+deepseek", "agent_v2_sql+deepseek")


def _mc():
    key = "_malha_fp_mc"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts/v22_missing_cells.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def shard_files() -> list[Path]:
    """One file per frontier cell: the post hoc file when it exists (it starts
    with the lane rows, D081), else the lane file, else nothing."""
    M = _mc()
    out = []
    for cell in M.CELLS:
        if cell.get("launcher") != "frontier":
            continue
        for i, n in cell["shards"]:
            for p in (REPO / M.shard_file(cell, i, n), REPO / M.lane_file(cell, i, n)):
                if p.exists():
                    out.append(p)
                    break
    return out


def run_lane_analysis(files: list[Path]) -> dict:
    """Execute analyze.py with its input statement redirected and its two
    output statements removed. Fails loudly if the file no longer has exactly
    that shape."""
    tree = ast.parse(ANALYZE.read_text())
    body, redirected, dropped = [], 0, 0
    for node in tree.body:
        if (isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple)
                and [getattr(e, "id", None) for e in node.targets[0].elts] == ["fr", "fr_files"]):
            body.append(ast.parse("fr, fr_files = _posthoc_rows()").body[0])
            redirected += 1
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and (
                getattr(node.value.func, "attr", None) == "write_text"
                or getattr(node.value.func, "id", None) == "print"):
            dropped += 1
        else:
            body.append(node)
    if (redirected, dropped) != (1, 2):
        raise SystemExit(f"analyze.py changed shape (redirected={redirected}, dropped={dropped})")
    tree.body = body
    ns: dict = {"__file__": str(ANALYZE), "__name__": "frontier_analyze_posthoc"}

    def _posthoc_rows():
        rows, meta = [], []
        for f in files:
            r, m = ns["rows"](f)
            rows += r
            meta += m
        return rows, meta

    ns["_posthoc_rows"] = _posthoc_rows
    exec(compile(ast.fix_missing_locations(tree), str(ANALYZE), "exec"), ns)  # noqa: S102
    return ns["out"]


def _reading(p: dict) -> str:
    """The SPEC's wording rules, applied mechanically to one paired contrast."""
    if not p.get("n_paired"):
        return "no paired world"
    if not p["complete"]:
        return "incomplete: fewer than 27 paired worlds; no reading"
    lo, hi = p["ci95"]
    if lo > 0:
        return "positive, interval excludes 0"
    if hi < 0:
        return "negative, interval excludes 0"
    return "interval includes 0: no detected effect at this n"


def build() -> dict:
    M = _mc()
    before = hashlib.sha256((LANE / "analysis.json").read_bytes()).hexdigest()
    files = shard_files()
    out = run_lane_analysis(files)
    if hashlib.sha256((LANE / "analysis.json").read_bytes()).hexdigest() != before:
        raise SystemExit("the lane's analysis.json changed: refusing")
    plan = {c["id"]: c for c in M.plan_cells({c["id"] for c in M.CELLS
                                              if c.get("launcher") == "frontier"})}
    contrasts = {k: {**v, "reading": _reading(v)} for k, v in out.items()
                 if isinstance(v, dict) and "n_paired" in v and k != "H2v2_probe"}
    return {
        "schema": "malha-v22-frontier-posthoc-1",
        "generated_by": "scripts/build_v22_frontier_posthoc.py",
        "what": "POST HOC, exploratory: SPEC.md readings of the non-registered frontier lane, "
                "computed by the lane's own analyze.py on rows completed after the freeze; "
                "no registered point, interval, decision or status changes",
        "analysis_program": {"path": str(ANALYZE.relative_to(REPO)),
                             "sha256": hashlib.sha256(ANALYZE.read_bytes()).hexdigest(),
                             "redirected": "the statement that names the lane shard files",
                             "dropped": "the statements that write analysis.json and print"},
        "spec_sha256": out["spec_sha256"],
        "spec_sha256_recorded_by_lane": (LANE / "SPEC.sha256").read_text().split()[0],
        "inputs": out["inputs"], "bootstrap": out["bootstrap"], "seeds": out["seeds"],
        "completeness": {a: {"ok": plan[f"agent/v22/noisy_scan/{a}"]["ok"],
                             "planned": plan[f"agent/v22/noisy_scan/{a}"]["planned"],
                             "complete": plan[f"agent/v22/noisy_scan/{a}"]["complete"]}
                         for a in ARMS},
        "error_rows": {a: {k: len(v) for k, v in sorted(e.items())}
                       for a, e in sorted(out["error_rows"].items())},
        "cells": out["cells"], "contrasts": contrasts, "H2v2_probe": out["H2v2_probe"],
    }


def _num(x) -> str:
    return "-" if x is None else (f"{float(x):,.2f}" if not isinstance(x, int) else f"{x:,}")


def render(d: dict) -> str:
    out = [
        "# Frontier lane after the freeze: POST HOC readings (generated)",
        "",
        ("Generated by `scripts/build_v22_frontier_posthoc.py`; machine-readable form: "
         "`results/v22/missing_cells/FRONTIER_POSTHOC.json`. Do not hand-edit. Decision "
         "record: `docs/DECISIONS.md` D091."),
        "",
        ("**Post hoc and exploratory.** `PRE-REGISTRATION-V3.md` registers no frontier arm. "
         "The readings below were fixed in `results/v22/frontier_shards/SPEC.md` before the "
         "lane's first episode; the lane stopped on a provider usage window and most rows "
         "were drawn later, after the registered analysis had been read. The analysis is the "
         f"lane's own `{d['analysis_program']['path']}` (sha256 "
         f"`{d['analysis_program']['sha256'][:16]}…`), executed unchanged except for where it "
         "reads the frontier rows and with its two output statements removed. Nothing here "
         "is in a sealed file, a table of the paper or a registered reading."),
        "",
        "## Completeness",
        "",
        "| arm | worlds done / planned | complete | error rows in the files |",
        "|---|---|---|---|",
    ]
    for a, c in d["completeness"].items():
        e = d["error_rows"].get(a) or {}
        es = ", ".join(f"{n} {k}" for k, n in e.items()) or "none"
        out.append(f"| `{a}` | {c['ok']} / {c['planned']} | {'yes' if c['complete'] else 'no'} "
                   f"| {es} |")
    out += ["", "## Cells (the lane's 30 worlds, `noisy_scan`, k = 1)", "",
            ("| arm | worlds | mean neutral loss, BRL | TP / FP / FN | FP per episode | "
             "pooled recall | tokens in / out |"), "|---|---|---|---|---|---|---|"]
    for a, c in d["cells"].items():
        if not c.get("n_worlds"):
            out.append(f"| `{a}` | 0 | - | - | - | - | - |")
            continue
        out.append(f"| `{a}` | {c['n_worlds']} | {_num(c['mean_neutral_loss'])} | "
                   f"{c['tp']} / {c['fp']} / {c['fn']} | {c['fp_per_episode']} | "
                   f"{c['recall_pooled']} | {c['prompt_tokens']:,} / {c['completion_tokens']:,} |")
    out += ["", "## Paired contrasts (a minus b over shared worlds)", "",
            ("Bootstrap over worlds, "
             f"{d['bootstrap']['n']:,} resamples, seed {d['bootstrap']['seed']}, "
             f"{d['bootstrap']['interval']} interval, unadjusted. The reading column applies "
             "the SPEC's rule mechanically: fewer than 27 paired worlds is incomplete and "
             "draws nothing; an interval that includes 0 is no detected effect at this n."), "",
            "| contrast | paired worlds | mean difference | 95% interval | a > b / a < b | reading |",
            "|---|---|---|---|---|---|"]
    for k, p in d["contrasts"].items():
        if not p.get("n_paired"):
            out.append(f"| `{k}` | 0 | - | - | - | {p['reading']} |")
            continue
        out.append(f"| `{k}` | {p['n_paired']} | {_num(p['mean_diff'])} | "
                   f"[{_num(p['ci95'][0])}, {_num(p['ci95'][1])}] | "
                   f"{p['worlds_a_gt_b']} / {p['worlds_a_lt_b']} | {p['reading']} |")
    h = d["H2v2_probe"]
    out += ["", "## H2 (`prereg-v2`) probe", "",
            ("The SPEC makes this a test only if `agent_v2_sql+deepseek` averages at least 1.0 "
             "false positives per episode."), ""]
    for k in ("gate_fp_per_episode_sql", "gate_met", "n_paired", "fp_sql", "fp_ledger",
              "fp_reduction", "recall_sql", "recall_ledger", "recall_drop", "reading"):
        if k in h:
            out.append(f"- `{k}`: {h[k]}")
    out += ["", "## Limits", "",
            "- k = 1 episode per world, 30 worlds, one provider route, text only (no pixels).",
            ("- Rows of one arm can come from two sessions: the lane's rows before it stopped "
             "and the post hoc rows; the files and `.runs.jsonl` sidecars carry the "
             "timestamps. The provider may have changed the model behind the route in "
             "between, and nothing here can tell."),
            ("- F2 compares against `agent_v2_fixed+glm-flash` rows drawn earlier; it confounds "
             "tier with model family and with date."),
            "- Intervals are not adjusted for the number of contrasts shown.",
            ("- The worlds were regenerated on the measuring machine and matched the committed "
             "`POOL_MANIFEST.json` hashes before any episode was drawn."), ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    d = build()
    js, doc = json.dumps(d, indent=1, sort_keys=True) + "\n", render(d)
    if a.check:
        stale = [str(p.relative_to(REPO)) for p, t in ((OUT, js), (DOC, doc))
                 if not p.exists() or p.read_text() != t]
        print("stale: " + ", ".join(stale) if stale else "frontier post hoc report is current")
        return 1 if stale else 0
    OUT.write_text(js)
    DOC.write_text(doc)
    print(f"{sum(1 for c in d['completeness'].values() if c['complete'])} of "
          f"{len(d['completeness'])} frontier cells complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
