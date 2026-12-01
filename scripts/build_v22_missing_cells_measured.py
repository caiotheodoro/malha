"""POST HOC report of the v2.2 cells measured after the freeze (docs/DECISIONS.md D081,
D091, D104).

Reads only: the rows under results/v22/missing_cells/measured/ (written by the
unchanged runner through scripts/v22_missing_cells.py run), the sealed
results/v22/episodes_v22.jsonl for the floor rows of the same pool and noise,
and results/v22/prereg_v3_contrasts.json for the arm pairs. It writes
  results/v22/missing_cells/MEASURED.json
  docs/V22_MISSING_CELLS_MEASURED.md
and nothing else: no sealed file, table, paper macro or registered artifact is
touched, and no decision is drawn. Scores are recomputed from findings and
defects by the functions of scripts/build_v22_registered.py (the stored
per-row loss is not read). The arm pairs are the registered confirmatory
noisy_scan pairs applied to the subtle slice, where PRE-REGISTRATION-V3 s.3/s.8
makes these cells secondary: reported in full, never used to declare support.
`--check` exits 1 when either output is stale.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
V22 = REPO / "results" / "v22"
OUT = V22 / "missing_cells" / "MEASURED.json"
DOC = REPO / "docs" / "V22_MISSING_CELLS_MEASURED.md"


def _load(name: str):
    key = f"_malha_mcm_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


M = _load("v22_missing_cells")
R = _load("build_v22_registered")


def measured_rows(cell: dict) -> tuple[list[dict], dict]:
    """Successful post hoc rows of one agent cell (first success per world and
    episode, in file order) and what the files hold."""
    ok: dict[tuple, dict] = {}
    errs: dict[str, int] = {}
    files = []
    for i, n in cell["shards"]:
        p = M.REPO / M.shard_file(cell, i, n)
        if not p.exists():
            continue
        files.append(str(M.shard_file(cell, i, n)))
        lane = M.read_rows(M.REPO / M.lane_file(cell, i, n))
        rows = M.read_rows(p)
        for r in rows[len(lane):] if rows[:len(lane)] == lane else rows:
            if M.is_error(r):
                k = r.get("error_kind") or "error"
                errs[k] = errs.get(k, 0) + 1
            else:
                ok.setdefault((r["seed"], r.get("episode", 0)), r)
    rows = [ok[k] for k in sorted(ok)]
    ts = sorted(r["ts_utc"] for r in rows if r.get("ts_utc"))
    return rows, {
        "files": files, "ok_rows": len(rows), "error_rows_by_kind": dict(sorted(errs.items())),
        "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in rows),
        "completion_tokens": sum(r.get("completion_tokens") or 0 for r in rows),
        "ts_utc_range": [ts[0], ts[-1]] if ts else None,
        "response_models": sorted({m for r in rows for m in (r.get("response_models") or [])}),
        "gen_versions": sorted({str(r.get("gen_version")) for r in rows}),
        "runner_versions": sorted({str(r.get("runner_version")) for r in rows}),
        "tp": sum(r.get("tp") or 0 for r in rows), "fp": sum(r.get("fp") or 0 for r in rows),
        "fn": sum(r.get("fn") or 0 for r in rows),
    }


VLM_ARMS = ("ocr_rules_vlm", "ocr_rules_book4_vlm")
SAME = ("arm", "noise", "seed", "episode", "tp", "fp", "fn", "neutral_loss", "findings", "defects")


def vlm_floor_rows(cell: dict, sealed: list[dict]) -> tuple[dict[str, list[dict]], dict]:
    """Rows of the stateless VLM-OCR floors scored (no model call) from the post
    hoc transcript cache by `scripts/run_vlm_ocr_floor.py eval`, and how the
    reference arms scored in the same pass compare with the sealed rows."""
    p = M.REPO / M.MEASURED_VLM / f"episodes_{cell['tag']}.jsonl"
    rows = [dict(r, pool=cell["pool"]) for r in M.read_rows(p) if r["noise"] == cell["noise"]]
    old = {(r["arm"], r["seed"]): r for r in sealed if r["noise"] == cell["noise"]}
    same = diff = 0
    for r in rows:
        o = old.get((r["arm"], r["seed"]))
        if r["arm"] in VLM_ARMS or o is None:
            continue
        if all(r.get(k) == o.get(k) for k in SAME):
            same += 1
        else:
            diff += 1
    usage = M.read_rows(M.REPO / M.MEASURED_VLM / f"usage_{cell['tag']}.jsonl")
    info = {"episodes_file": str(M.MEASURED_VLM / f"episodes_{cell['tag']}.jsonl"),
            "post_hoc_requests": len(usage),
            "prompt_tokens": sum(u.get("prompt_tokens") or 0 for u in usage),
            "completion_tokens": sum(u.get("completion_tokens") or 0 for u in usage),
            "reference_arm_rows_identical_to_sealed": same,
            "reference_arm_rows_different_from_sealed": diff}
    return {a: [r for r in rows if r["arm"] == a] for a in VLM_ARMS}, info


def build() -> dict:
    spec = json.loads((V22 / "prereg_v3_contrasts.json").read_text())
    modes = [spec["primary_scorer_mode"], spec["robustness_scorer_mode"]]
    sealed = R.load_pool_rows(V22 / "episodes_v22.jsonl")
    plan = {c["id"]: c for c in M.plan_cells()}
    cells, by_cell = [], {}
    for cell in M.CELLS:
        if cell["kind"] != "agent":
            continue
        rows, info = measured_rows(cell)
        if not info["files"]:
            continue
        p = plan[cell["id"]]
        arm = p["arm"]
        entry = {"id": cell["id"], "pool": cell["pool"], "noise": cell["noise"], "arm": arm,
                 "role": cell["role"], "planned": p["planned"], "ok": p["ok"],
                 "complete": p["complete"], "post_hoc_rows": info}
        for mode in modes:
            wm = R.cell_means(rows, arm, cell["noise"], mode, "all") if rows else {}
            entry[f"mean_loss_{mode}"] = (
                float(sum(wm.values()) / len(wm)) if wm else None)
            entry["n_worlds_scored"] = len(wm)
        cells.append(entry)
        by_cell[(cell["pool"], cell["noise"], arm)] = (rows, p["complete"])
    vlm = []
    for cell in M.CELLS:
        if cell["kind"] != "vlm" or cell["pool"] not in sealed:
            continue
        p = plan[cell["id"]]
        if not (M.REPO / M.MEASURED_VLM / "cache" / cell["tag"]).exists():
            continue
        entry = {"id": cell["id"], "pool": cell["pool"], "noise": cell["noise"],
                 "images_cached": p["ok"], "images_planned": p["planned"],
                 "complete": p["complete"], "floors": []}
        if p["complete"]:
            rows_by_arm, info = vlm_floor_rows(cell, sealed[cell["pool"]])
            entry.update(info)
            for arm, rows in rows_by_arm.items():
                if not rows:
                    continue
                f = {"arm": arm, "n_worlds_scored": len({r["seed"] for r in rows}),
                     "tp": sum(r["tp"] for r in rows), "fp": sum(r["fp"] for r in rows),
                     "fn": sum(r["fn"] for r in rows)}
                for mode in modes:
                    wm = R.cell_means(rows, arm, cell["noise"], mode, "all")
                    f[f"mean_loss_{mode}"] = float(sum(wm.values()) / len(wm)) if wm else None
                entry["floors"].append(f)
                by_cell[(cell["pool"], cell["noise"], arm)] = (rows, True)
        vlm.append(entry)
    contrasts = []
    for pool, noise in sorted({(k[0], k[1]) for k in by_cell}):
        if pool not in R.EXPECTED or pool not in sealed:
            continue
        base = [r for r in sealed[pool] if r["noise"] == noise]
        have = {r["arm"] for r in base}
        new = [r for (p, n, _a), (rows, _c) in by_cell.items() if (p, n) == (pool, noise)
               for r in rows]
        new_arms = {a for (p, n, a) in by_cell if (p, n) == (pool, noise)}
        clash = have & new_arms
        if clash:
            raise SystemExit(f"post hoc arm already in the sealed file for {pool}/{noise}: {clash}")
        seen = set()
        for c in spec["contrasts"]:
            pair = (c["a"], c["b"], c.get("slice", "all"))
            if c["noise"] != "noisy_scan" or c["pool"] != "v22" or pair in seen:
                continue
            seen.add(pair)
            if not ({c["a"], c["b"]} & new_arms) or not {c["a"], c["b"]} <= (have | new_arms):
                continue
            complete = all(by_cell[(pool, noise, a)][1] for a in (c["a"], c["b"]) if a in new_arms)
            for mode in modes:
                st = R.contrast(base + new, pool, c["a"], c["b"], noise, pair[2], mode)
                keep = {k: st.get(k) for k in (
                    "a", "b", "pool", "noise", "slice", "mode", "status", "expected_worlds",
                    "n_worlds", "n_worlds_a", "n_worlds_b", "lost_worlds_a", "lost_worlds_b",
                    "point", "ci95", "mean_a_shared", "mean_b_shared", "n_positive",
                    "n_negative") if k in st}
                contrasts.append({**keep, "pair_taken_from": c.get("hypothesis") or c["label"],
                                  "both_cells_complete": complete,
                                  "evidential_status": "post hoc, secondary (s.8); no decision"})
    return {
        "schema": "malha-v22-missing-cells-measured-1",
        "generated_by": "scripts/build_v22_missing_cells_measured.py",
        "what": "POST HOC: cells measured after the freeze, kept outside the sealed episode "
                "files; no registered point, interval, decision or status changes",
        "convention": spec["convention"], "scorer_modes": modes,
        "cells": cells, "vlm_cells": vlm, "contrasts": contrasts,
    }


def _brl(x) -> str:
    return "-" if x is None else f"{x:,.2f}"


def render(d: dict) -> str:
    m0, m1 = d["scorer_modes"]
    out = [
        "# v2.2 cells measured after the freeze: POST HOC report (generated)",
        "",
        ("Generated by `scripts/build_v22_missing_cells_measured.py` from the rows under "
         "`results/v22/missing_cells/measured/`; machine-readable form: "
         "`results/v22/missing_cells/MEASURED.json`. Do not hand-edit. Decision records: "
         "`docs/DECISIONS.md` D081, D091, D104."),
        "",
        ("**Everything here is post hoc and secondary.** These rows were drawn after the "
         "registered analysis was read. They are not in `results/v22/episodes_v22.jsonl`, in "
         "any table of the paper or in any registered reading, and no decision is drawn from "
         "them. An incomplete cell shows its count and a mean over the worlds it has, and "
         "that mean is not a pool mean."),
        "",
        "## Cells",
        "",
        (f"| cell | worlds done / planned | complete | mean loss, BRL (`{m0}`) | mean loss, BRL "
         f"(`{m1}`) | TP / FP / FN | tokens in / out | drawn (UTC) |"),
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in d["cells"]:
        i = c["post_hoc_rows"]
        ts = " to ".join(i["ts_utc_range"]) if i["ts_utc_range"] else "-"
        out.append(
            f"| `{c['id']}` | {c['ok']} / {c['planned']} | {'yes' if c['complete'] else 'no'} | "
            f"{_brl(c[f'mean_loss_{m0}'])} | {_brl(c[f'mean_loss_{m1}'])} | "
            f"{i['tp']} / {i['fp']} / {i['fn']} | {i['prompt_tokens']:,} / "
            f"{i['completion_tokens']:,} | {ts} |")
    if not d["cells"]:
        out.append("| (no post hoc row exists) | | | | | | | |")
    out += ["", "## Stateless VLM-OCR floors scored from post hoc transcripts", "",
            ("The floors are programs: `scripts/run_vlm_ocr_floor.py eval` scores them from "
             "the transcript cache with no model call, and only from a complete cache. The "
             "same pass re-scores the reference floors on the regenerated worlds; the last "
             "column compares those rows with the sealed ones."), "",
            (f"| cell | images cached / planned | floor | worlds | mean loss, BRL (`{m0}`) | "
             f"mean loss, BRL (`{m1}`) | TP / FP / FN | post hoc requests | reference rows "
             "identical / different |"), "|---|---|---|---|---|---|---|---|---|"]
    for v in d["vlm_cells"]:
        head = f"| `{v['id']}` | {v['images_cached']} / {v['images_planned']} | "
        if not v["floors"]:
            out.append(head + "(cache incomplete: not scored) | | | | | | |")
        for f in v["floors"]:
            out.append(
                head + f"`{f['arm']}` | {f['n_worlds_scored']} | {_brl(f[f'mean_loss_{m0}'])} | "
                f"{_brl(f[f'mean_loss_{m1}'])} | {f['tp']} / {f['fp']} / {f['fn']} | "
                f"{v['post_hoc_requests']} | {v['reference_arm_rows_identical_to_sealed']} / "
                f"{v['reference_arm_rows_different_from_sealed']} |")
    if not d["vlm_cells"]:
        out.append("| (no post hoc transcript exists) | | | | | | | | |")
    out += ["", "## Paired contrasts on the same worlds", "",
            (f"Convention: {d['convention']}. The pairs are the registered confirmatory "
             "`noisy_scan` pairs, applied here to the slice and noise of the measured cell; the floor "
             "rows come from the sealed episode file. Intervals are the paired world "
             "bootstrap of `scripts/build_v22_registered.py`, unadjusted. A row whose cells "
             "are not both complete is shown for completeness only."), "",
            ("| a | b | pool / noise / classes | mode | worlds | mean a | mean b | a - b | "
             "95% interval | both complete | pair from |"), "|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in d["contrasts"]:
        ci = c.get("ci95")
        out.append(
            f"| `{c['a']}` | `{c['b']}` | {c['pool']} / {c['noise']} / {c['slice']} | `{c['mode']}` | "
            f"{c.get('n_worlds', '-')} of {c['expected_worlds']} | {_brl(c.get('mean_a_shared'))} "
            f"| {_brl(c.get('mean_b_shared'))} | {_brl(c.get('point'))} | "
            f"{'[' + _brl(ci[0]) + ', ' + _brl(ci[1]) + ']' if ci else c['status']} | "
            f"{'yes' if c['both_cells_complete'] else 'no'} | {c['pair_taken_from']} |")
    if not d["contrasts"]:
        out.append("| (none) | | | | | | | | | | |")
    out += ["", "## Limits", "",
            "- k = 1 episode per world; one provider, one model route, one draw per world.",
            ("- The cells were drawn on a later date than the registered cells of the same "
             "arms, through the same runner and model route; the provider may have changed "
             "the model behind the route in between, and nothing here can tell."),
            ("- The slices are small (the worlds column of each row). The intervals are wide "
             "and are not adjusted for the number of pairs shown."),
            ("- The `deepseek` cells are a non-registered lane with its own readings, fixed in "
             "`results/v22/frontier_shards/SPEC.md`; those are in "
             "`docs/V22_MISSING_CELLS_FRONTIER.md`. A cell that the lane had started holds "
             "rows from two sessions."),
            ("- The worlds were regenerated on the measuring machine and each matched the "
             "committed `POOL_MANIFEST.json` hash before any episode was drawn "
             "(`scripts/v22_missing_cells.py prepare`)."), ""]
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
        print("stale: " + ", ".join(stale) if stale else "post hoc measured-cells report is current")
        return 1 if stale else 0
    OUT.write_text(js)
    DOC.write_text(doc)
    print(f"{len(d['cells'])} measured cell(s), {len(d['contrasts'])} contrast row(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
