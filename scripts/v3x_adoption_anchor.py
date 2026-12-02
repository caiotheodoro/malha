"""Why the anchor of results/v3x_seed521/ADOPTION.json reads false (lane
`d110-anchor-contradiction-correction`, docs/DECISIONS.md).

`scripts/v3x_adoption.py` prices each rebuilt world with
`truth/company.json` `receita_bruta_periodo`. The registered runner
(`scripts/run_v2_ablation.py`, `_world_ctx`) prices with `world.json`
`truth_fields.receita_bruta`, and every committed row carries the revenue it
was priced with (`receita_bruta`). This module rebuilds the frozen-generator
worlds of the two registered designs once, reads both fields, runs the six
scripted arms once and scores their findings under each field with the frozen
scorer. The frozen-on-frozen anchor is then counted twice with the unchanged
`_anchor()` of `scripts/v3x_adoption.py`: once as that script priced it, once
as the registered runner prices it.

What this is not. `scripts/v3x_adoption.py` is hashed by
results/v3x_seed521/ADOPTION_PROTOCOL.json and is NOT edited; ADOPTION.json is
NOT rebuilt and stays the artifact of record, with its anchor false and its
evidence ground "not interpreted". The reading here is post hoc, made after
that outcome was seen, and replaces nothing. Nothing under src/ is written, no
committed row is rewritten, no agent or API is called, no seed outside a spent
range is built, and nothing is conferred on seeds 601-660 or 701-730 (D056).

  uv run python scripts/v3x_adoption_anchor.py build [--workers 2] [--check]
  uv run python scripts/v3x_adoption_anchor.py build --seeds 658 --out <scratch file>
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "v3x_seed521" / "ANCHOR_CAUSE.json"
LANE = "d110-anchor-contradiction-correction"
CORRECTS = "seed521-adoption-decision"          # the lane whose entry is corrected

# name of the reading -> where the revenue comes from
FIELDS = {
    "as_built": "truth/company.json receita_bruta_periodo "
                "(scripts/v3x_adoption.py; src/malha/cli.py `eval`)",
    "registered": "world.json truth_fields.receita_bruta "
                  "(scripts/run_v2_ablation.py `_world_ctx`; the committed rows)",
}
# (file, text that must be in it): the three readers named above, checked on the tree
READERS = {
    "scripts/v3x_adoption.py": ('truth.get("receita_bruta_periodo"', "as_built"),
    "src/malha/cli.py": ('truth.get("receita_bruta_periodo"', "as_built"),
    "scripts/run_v2_ablation.py": ('manifest["truth_fields"]["receita_bruta"]', "registered"),
}


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


ad = _load("v3x_adoption")                       # imported, never edited

_CHILD = r'''
import json, sys
from decimal import Decimal
from pathlib import Path
src, root, jobs, arms = sys.argv[1], Path(sys.argv[2]), json.loads(sys.argv[3]), \
    json.loads(sys.argv[4])
import malha
assert Path(malha.__file__).resolve().is_relative_to(Path(src).resolve()), malha.__file__
from malha.forge import GEN_VERSION
from malha.forge.generator import build_world, emit
from malha.eval.arms import run_arm
from malha.eval.scorer import score
out = []
for seed, classes, profile in jobs:
    d = root / f"seed{seed}"
    emit(build_world(seed, defect_classes=classes, lexical_profile=profile), d,
         scan_noise="clean")
    man = json.loads((d / "world.json").read_text())
    defects = json.loads((d / "defects.json").read_text())
    truth = json.loads((d / "truth" / "company.json").read_text())
    rev = {"as_built": str(truth.get("receita_bruta_periodo", truth.get("receita_bruta", "0"))),
           "registered": str(man["truth_fields"]["receita_bruta"])}
    row = {"seed": seed, "signature": man["signature"], "gen_version": man["gen_version"],
           "defects": defects, "revenue": rev, "arms": {k: {} for k in rev}}
    for arm in arms:
        fs = [f.model_dump() for f in run_arm(arm, d).findings]
        for k, v in rev.items():
            s = score(defects, fs, Decimal(v), "neutral")
            row["arms"][k][arm] = {"tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
                                   "loss": s["expected_loss_brl"]}
    out.append(row)
print(json.dumps({"gen_version": GEN_VERSION, "rows": out}))
'''


def _child(root: Path, jobs: list) -> list[dict]:
    src = ROOT / "src"
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-c", _CHILD, str(src), str(root),
                        json.dumps(jobs), json.dumps(ad.ARMS)],
                       env=env, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"child failed:\n{r.stderr[-3000:]}")
    return json.loads(r.stdout)["rows"]


def measure(name: str, seeds: set[int] | None, workers: int, td: Path) -> list[dict]:
    profile = ad.POOLS[name][1]
    jobs = [[r["seed"], r["defect_classes"], profile] for r in ad.d084._design_rows(name)
            if seeds is None or r["seed"] in seeds]
    lo, hi = ad.SPENT[name]
    assert all(lo <= j[0] <= hi for j in jobs), name    # no seed outside a spent range
    n = max(1, min(workers, len(jobs)))
    chunks = [jobs[i::n] for i in range(n)]
    with ThreadPoolExecutor(max_workers=n) as ex:
        rows = [r for part in ex.map(lambda c: _child(td / name, c), chunks) for r in part]
    return sorted(rows, key=lambda r: r["seed"])


def _view(rows: list[dict], field: str) -> list[dict]:
    """Rows in the shape `ad._anchor` reads, priced with one field."""
    return [{"seed": r["seed"], "signature": r["signature"], "arms": r["arms"][field]}
            for r in rows]


def _unreproduced(pool: str, rows: list[dict], field: str, committed: list[dict]) -> list:
    mine = {r["seed"]: r for r in rows}
    out = []
    for c in committed:
        if c["pool"] != pool or c["noise"] != "clean" or c["arm"] not in ad.ARMS \
                or c["seed"] not in mine:
            continue
        m = mine[c["seed"]]
        got = [m["arms"][field][c["arm"]][k] for k in ("tp", "fp", "fn", "loss")]
        if c["world_signature"] != m["signature"] or \
                [c["tp"], c["fp"], c["fn"], c["neutral_loss"]] != got:
            out.append({"seed": c["seed"], "arm": c["arm"],
                        "world_signature_equal": c["world_signature"] == m["signature"],
                        "tp_fp_fn_equal": [c["tp"], c["fp"], c["fn"]] == got[:3],
                        "loss_equal": c["neutral_loss"] == got[3]})
    return sorted(out, key=lambda x: (x["seed"], x["arm"]))


def pool_readings(name: str, rows: list[dict], committed: list[dict], adoption: dict) -> dict:
    pool = ad.POOLS[name][0]
    clean = [c for c in committed if c["pool"] == pool and c["noise"] == "clean"
             and c["arm"] in ad.ARMS]
    by_seed = {r["seed"]: r for r in rows}
    seen = [c for c in clean if c["seed"] in by_seed]
    differ = [r["seed"] for r in rows if r["revenue"]["as_built"] != r["revenue"]["registered"]]
    moved = sorted((r["seed"], arm) for r in rows for arm in ad.ARMS
                   if r["arms"]["as_built"][arm] != r["arms"]["registered"][arm])
    anchors = {f: ad._anchor(pool, _view(rows, f), committed) for f in FIELDS}
    unrep = {f: _unreproduced(pool, rows, f, committed) for f in FIELDS}
    recorded = adoption["registered_pool_designs"][name]["frozen_generator_worlds"][
        "committed_rows_reproduced_by_the_frozen_engine"]
    return {
        "committed_pool": pool, "n_worlds": len(rows),
        "seeds": [rows[0]["seed"], rows[-1]["seed"]],
        "gen_version": sorted({r["gen_version"] for r in rows}),
        "committed_clean_rows_compared": len(seen),
        "committed_rows_whose_world_signature_is_rebuilt": sum(
            c["world_signature"] == by_seed[c["seed"]]["signature"] for c in seen),
        "committed_rows_whose_defect_list_is_rebuilt": sum(
            c["defects"] == by_seed[c["seed"]]["defects"] for c in seen),
        "committed_rows_whose_revenue_is_the_field": {
            f: sum(c["receita_bruta"] == by_seed[c["seed"]]["revenue"][f] for c in seen)
            for f in FIELDS},
        "worlds_where_the_two_fields_differ": len(differ),
        "seeds_where_the_two_fields_differ": differ,
        "world_arm_rows_whose_score_differs_between_the_fields": [
            {"seed": s, "arm": a} for s, a in moved],
        "anchor": anchors,
        "anchor_as_built_equals_the_adoption_artifact": anchors["as_built"] == recorded,
        "rows_not_reproduced": unrep,
        "rows_not_reproduced_as_built_are_exactly_the_rows_the_field_moves":
            [(u["seed"], u["arm"]) for u in unrep["as_built"]] == moved,
    }


def _whole(a: dict) -> bool:
    return a["all"]["reproduced"] == a["all"]["committed_clean_rows"] > 0


def cause_established(whole: bool, x1: dict, pools: dict) -> bool:
    """The cause is called established only on the whole designs, and only if
    every link holds: this build repeats the recorded count, the registered
    field reproduces every row, and the rows lost as built are the rows the
    field moves."""
    return bool(whole and pools and not x1["as_built"] and x1["registered"] and all(
        p["anchor_as_built_equals_the_adoption_artifact"]
        and p["rows_not_reproduced_as_built_are_exactly_the_rows_the_field_moves"]
        and p["committed_rows_whose_world_signature_is_rebuilt"]
        == p["committed_rows_whose_defect_list_is_rebuilt"]
        == p["committed_rows_whose_revenue_is_the_field"]["registered"]
        == p["committed_clean_rows_compared"] for p in pools.values()))


def build_artifact(workers: int, seeds: set[int] | None) -> dict:
    committed = ad.committed_rows()
    adoption = json.loads(ad.OUT.read_text())
    proto = json.loads(ad.PROTOCOL.read_text())
    ad.SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-anchor-", dir=ad.SCRATCH) as td:
        raw = {n: measure(n, seeds, workers, Path(td)) for n in ad.POOLS}
    pools = {n: pool_readings(n, rows, committed, adoption) for n, rows in raw.items() if rows}
    whole = seeds is None
    x1 = {f: all(_whole(p["anchor"][f]) for p in pools.values()) for f in FIELDS}
    established = cause_established(whole, x1, pools)
    rec = adoption["decision_by_rule"]
    alt = ad.decide(adoption["evidence"],
                    {**adoption["retroactive_readings"], "X1_anchor": x1["registered"]},
                    adoption["preconditions"])
    return {
        "_schema": "malha-v3x-seed521-anchor-cause/1",
        "_note": "Exploratory, post hoc, made after ADOPTION.json was read. Frozen-generator "
                 "worlds of the two registered designs are rebuilt in scratch and deleted. "
                 "scripts/v3x_adoption.py and ADOPTION.json are not changed; ADOPTION.json "
                 "stays the artifact of record. No committed row or reported number is "
                 "changed, no agent is run, src/ is not written, and nothing is conferred "
                 "on seeds 601-660 or 701-730 (D056).",
        "lane": LANE, "corrects_entry_of_lane": CORRECTS,
        "whole_designs_built": whole,
        "arms": ad.ARMS, "loss_profile": "neutral", "scan_noise": "clean",
        "revenue_fields": FIELDS,
        "readers_on_this_tree": {
            f: {"reads": k, "text_found": s in (ROOT / f).read_text()}
            for f, (s, k) in sorted(READERS.items())},
        "registered_pool_designs": pools,
        "X1_anchor": {
            "recorded_in_the_adoption_artifact": adoption["retroactive_readings"]["X1_anchor"],
            "as_built_here": x1["as_built"],
            "with_the_registered_field": x1["registered"],
        },
        "cause_established_as_the_revenue_field": established,
        "artifact_of_record": {
            "file": ad.OUT.relative_to(ROOT).as_posix(),
            "sha256": ad._sha(ad.OUT.relative_to(ROOT).as_posix()),
            "rebuilt_here": False,
            "decision_by_rule": rec,
            "protocol_sha256": ad._sha(ad.PROTOCOL.relative_to(ROOT).as_posix()),
            "hashed_files_changed_since_the_protocol": sorted(
                p for p, h in proto["sha256"].items() if ad._sha(p) != h),
        },
        "rule_on_the_registered_field_reading": {
            "status": "post hoc; not the artifact of record; what the unchanged decide() "
                      "returns when X1 is the reading above and every other reading is "
                      "the adoption artifact's",
            "decision_by_rule": alt,
            "verdicts_that_differ_from_the_artifact_of_record": sorted(
                q for q in rec if rec[q]["verdict"] != alt[q]["verdict"]),
            "fields_that_differ_from_the_artifact_of_record": sorted(
                f"{q}.{k}" for q in rec for k in rec[q] if rec[q][k] != alt[q].get(k)),
        },
        "not_measured_here": [
            ("the three other cells of the adoption build (frozen worlds under the draft "
             "engine, draft worlds under either engine): their losses were priced with the "
             "as-built field in ADOPTION.json and are not repriced"),
            "any world outside the two registered designs",
            "mild_scan and noisy_scan",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=2)
    b.add_argument("--check", action="store_true")
    b.add_argument("--seeds", type=str, default=None,
                   help="comma-separated subset (development); needs --out elsewhere")
    b.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    seeds = {int(s) for s in a.seeds.split(",")} if a.seeds else None
    if seeds is not None and a.out == OUT:
        print("--seeds needs --out outside results/v3x_seed521", file=sys.stderr)
        return 2
    text = ad._dump(build_artifact(a.workers, seeds))
    if a.check:
        if not a.out.exists() or a.out.read_text() != text:
            print(f"DRIFT: {a.out} is not what this script writes now", file=sys.stderr)
            return 1
        print(f"ok: {a.out} rebuilt identically")
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(text)
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
