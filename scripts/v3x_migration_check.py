"""Migration checks for the seed-521 overlay x521.1 (docs/DECISIONS.md D110).

D099 left four things unmeasured; this module measures them and writes
results/v3x_seed521/migration/REPORT.json:

  floors     the deterministic floors (`file_as_is`, `flag_everything`,
             `malha_rules`) on overlay worlds, once with the frozen engine and
             once with the engine of the draft patch, world by world
  gate       `migration/gen3_draft/gate.patch`: the precheck and the
             gate-or-delete written for `src/`, applied after `src.patch` to a
             scratch copy, compared with the overlay's `generate()` and run
             through three counterfactuals
  old pools  the patched engine reading worlds of the frozen generator
  episodes   every committed episode row, searched for a citation of J150

and, in a file of its own because it takes the whole suite twice,

  pinned     the test suite run against the patched copy; the failing tests
             are listed in migration/gen3_draft/PINNED_TESTS.json

Nothing under src/ is written. The patches are applied to a copy under
results/generated/ (gitignored) and imported by a child interpreter only.
Worlds are built in scratch and deleted. Nothing here is confirmatory, no
world is a pool world, and no agent or API is called.

  uv run python scripts/v3x_migration_check.py protocol        # once, then commit
  uv run python scripts/v3x_migration_check.py build [--workers 4] [--check]
  uv run python scripts/v3x_migration_check.py build --dev --out <scratch>
  uv run python scripts/v3x_migration_check.py pinned [--check]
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
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "v3x_seed521" / "migration"
OUT = OUT_DIR / "REPORT.json"
PROTOCOL = OUT_DIR / "PROTOCOL.json"
MIG = ROOT / "migration" / "gen3_draft"
SRC_PATCH, GATE_PATCH = MIG / "src.patch", MIG / "gate.patch"
PINNED = MIG / "PINNED_TESTS.json"
SCRATCH = ROOT / "results" / "generated"


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


x = _load("v3x_overlay")
rep = _load("v3x_overlay_report")
d084 = x.d084

D = Decimal
J100_CLASS = x.J100_CLASS
ARMS = ("file_as_is", "flag_everything", "malha_rules")
LOSS_PROFILE = "neutral"
DESIGN_SEEDS = rep.DESIGN_SEEDS                  # 8001-8060, spent by D084
HOLDOUT_SEEDS = rep.HOLDOUT_SEEDS                # 8101-8160, spent by D099
N_SUBTLE = rep.N_SUBTLE
D054_D069_SEEDS = rep.D054_D069_SEEDS
HASHED = ["scripts/v3x_migration_check.py", "scripts/v3x_overlay.py",
          "scripts/v3x_overlay_report.py", "scripts/v3_seed521_design.py",
          "scripts/v3_coverage_design.py", "migration/gen3_draft/src.patch",
          "migration/gen3_draft/gate.patch", "results/v3x_seed521/PROTOCOL.json",
          "results/v3x_seed521/REPORT.json"]

RULES = {
    "M1_same_books": "every held-out world the patched copy writes through generate_gated "
                     "(60 overt and 30 subtle by the class draw, 60 with the J100 break "
                     "alone) is byte-equal to the overlay's, world.json aside, and has the "
                     "same gate reading",
    "M2_engine_blind_floors": "file_as_is and flag_everything have the same tp, fp, fn and "
                              "loss under the frozen and the patched engine in every one "
                              "of those worlds",
    "M3_malha_rules_never_worse": "malha_rules under the patched engine has a loss no "
                                  "higher than under the frozen engine in every one of "
                                  "those worlds",
    "M4_lower_exactly_on_synthetic_rows": "that loss is strictly lower exactly in the "
                                          "worlds whose J100 break is on a synthetic row; "
                                          "there the frozen engine does not match the J100 "
                                          "defect and the patched engine does; at least "
                                          "one such world exists",
    "M5_no_new_false_positive": "malha_rules has the same number of false positives under "
                                "both engines in every one of those worlds",
    "M6_gate_counterfactuals": "in the patched copy: a J100 break forced onto a synthetic "
                               "row with INV-J100-AGG unmapped raises GateFailure and "
                               "leaves nothing on disk; mapped, the same world is written; "
                               "with no rule named for J150 the precheck raises "
                               "CoverageError and leaves nothing on disk",
}
REPORTED_WITHOUT_A_RULE = [
    "priced totals of each floor under each engine",
    ("the patched engine reading worlds of the frozen generator (8001-8060, and the "
     "D054/D069 seeds as a design check)"),
    "the tests that fail when the suite imports the patched copy",
    "citations of J150 in committed episode rows",
    "the same floors on 8001-8060 (development)",
]


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def _files(d: Path) -> dict[str, str]:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file() and p.name != "world.json"}


# --------------------------------------------------------------------------
# protocol
# --------------------------------------------------------------------------
def protocol_doc() -> dict:
    return {
        "_schema": "malha-v3x-seed521-migration-protocol/1",
        "decision": "D110", "status": "exploratory, post hoc, not confirmatory",
        "overlay": x.OVERLAY_ID,
        "seeds": {"held_out_by_D099": [HOLDOUT_SEEDS[0], HOLDOUT_SEEDS[-1]],
                  "development": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]]},
        "what_was_known_when_this_was_written": (
            "D099 built and gated the held-out overlay worlds of the class draw; "
            "results/v3x_seed521/REPORT.json holds those readings and was read. No floor "
            "had been run on any overlay world, no world of the held-out range had been "
            "built with the J100 break alone, and the code below was developed on "
            "8001-8060 only (`build --dev`). The range is therefore held out for the "
            "floor readings and for the J100-alone pool, not for generation. A first "
            "copy of this file, with the same rules, was committed in a work tree that "
            "was lost with a build under way and before any output of it was read; this "
            "is the second writing, from the same code."),
        "pools": {"class_draw_overt": len(HOLDOUT_SEEDS), "class_draw_subtle": N_SUBTLE,
                  "j100_alone_overt": len(HOLDOUT_SEEDS), "scan_noise": "clean"},
        "arms": list(ARMS), "loss_profile": LOSS_PROFILE,
        "pass_rules": RULES,
        "reported_without_a_rule": REPORTED_WITHOUT_A_RULE,
        "if_a_rule_fails": "it is reported as failed in REPORT.json and in the decision "
                           "entry; the range is not replaced and the rule is not reworded",
        "if_the_code_changes_after_this_file": "REPORT.json lists every hashed file whose "
                                               "sha256 differs from the one below",
        "sha256": {p: _sha(p) for p in HASHED},
    }


def protocol_in_head() -> bool:
    rel = PROTOCOL.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True,
                       check=False)
    return r.returncode == 0 and PROTOCOL.exists() and r.stdout == PROTOCOL.read_bytes()


# --------------------------------------------------------------------------
# the patched copy and its child interpreter
# --------------------------------------------------------------------------
def patched_tree(dst: Path, gate: bool = True) -> Path:
    """Copy src/ to `dst`, apply src.patch and then gate.patch. src/ is not written."""
    shutil.copytree(ROOT / "src", dst / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    for p in (SRC_PATCH, GATE_PATCH) if gate else (SRC_PATCH,):
        subprocess.run(["git", "apply", "--whitespace=nowarn", "-p1", str(p)],
                       cwd=dst, check=True, capture_output=True)
    return dst / "src"


_CHILD = r'''
import hashlib, json, sys, tempfile
from decimal import Decimal
from pathlib import Path
import malha
SRC, TD, JOB = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
assert Path(malha.__file__).resolve().is_relative_to(Path(SRC).resolve()), malha.__file__
from malha.eval.arms import evaluate_world
from malha.forge import GEN_VERSION, gate
from malha.forge import defects as fx
from malha.oracle import oracle
J100 = "j100_vs_i155_break"


def files(d):
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file() and p.name != "world.json"}


def arms(d):
    defects = json.loads((d / "defects.json").read_text())
    receita = Decimal(str(json.loads((d / "truth" / "company.json").read_text())
                          ["receita_bruta_periodo"]))
    out = {}
    for arm in JOB["arms"]:
        r = evaluate_world(d, defects, receita, arm, 0, JOB["loss_profile"])
        out[arm] = {"tp": r["tp"], "fp": r["fp"], "fn": r["fn"], "loss": r["expected_loss_brl"],
                    "n_findings": r["n_findings"],
                    "matched_classes": sorted(defects[i]["defect_class"]
                                              for i in r["matched_defects"])}
    return out


def on_synthetic(real):
    def injector(world, rng):
        class Agg:
            @staticmethod
            def choice(seq):
                return next(r for r in seq if r["cod_agl"] == JOB["synthetic_row"])
        return real(world, Agg())
    return injector


res = {"gen_version": GEN_VERSION}
if JOB["mode"] == "gen":
    rows = []
    for seed, classes, profile in JOB["worlds"]:
        with tempfile.TemporaryDirectory(dir=TD) as td:
            d = Path(td) / "w"
            try:
                r = gate.generate_gated(seed, d, defect_classes=classes, lexical_profile=profile)
            except (gate.CoverageError, gate.GateFailure) as e:
                rows.append({"seed": seed, "refused": type(e).__name__,
                             "left_on_disk": len(list(Path(td).iterdir()))})
                continue
            rows.append({"seed": seed, "refused": None, "files": files(d),
                         "gate": [r["total"], r["found"]], "coverage": r["precheck"]["coverage"],
                         "label": r["gen_version"], "arms": arms(d)})
    res["worlds"] = rows
elif JOB["mode"] == "arms":
    res["worlds"] = [{"dir": p, "arms": arms(Path(p))} for p in JOB["dirs"]]
elif JOB["mode"] == "counterfactuals":
    seed = JOB["seed"]
    real = fx.POST_INJECTORS[J100]
    fx.POST_INJECTORS[J100] = on_synthetic(real)
    out = {}
    with tempfile.TemporaryDirectory(dir=TD) as td:
        d = Path(td) / "w"
        mapped = oracle.FINDING_TO_CLASS.pop("INV-J100-AGG")
        try:
            gate.generate_gated(seed, d, defect_classes=[J100])
            out["agg_unmapped"] = {"raised": None}
        except gate.GateFailure as e:
            out["agg_unmapped"] = {"raised": "GateFailure", "missed": e.receipt["missed"]}
        out["agg_unmapped"]["entries_left_on_disk"] = len(list(Path(td).iterdir()))
        oracle.FINDING_TO_CLASS["INV-J100-AGG"] = mapped
        r = gate.generate_gated(seed, d, defect_classes=[J100])
        defect = json.loads((d / "defects.json").read_text())[0]
        out["agg_mapped"] = {"gate": [r["total"], r["found"]], "written": d.is_dir(),
                             "row_broken": defect["params"]["cod_agl"]}
    fx.POST_INJECTORS[J100] = real
    with tempfile.TemporaryDirectory(dir=TD) as td:
        rules = gate.ROW_RULES["J150"]
        gate.ROW_RULES["J150"] = {}
        try:
            gate.generate_gated(seed, Path(td) / "w")
            out["j150_rule_unnamed"] = {"raised": None}
        except gate.CoverageError as e:
            unread = json.loads(str(e).split(": ", 1)[1])["coverage"]["unread"]
            out["j150_rule_unnamed"] = {"raised": "CoverageError", "rows_unread": len(unread),
                                        "all_unread_are_j150": all(
                                            u.startswith("J150:") for u in unread)}
        out["j150_rule_unnamed"]["entries_left_on_disk"] = len(list(Path(td).iterdir()))
        gate.ROW_RULES["J150"] = rules
    res["counterfactuals"] = out
print(json.dumps(res))
'''


def _child(src: Path, td: Path, job: dict) -> dict:
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-c", _CHILD, str(src), str(td), json.dumps(job)],
                       env=env, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"patched child failed:\n{r.stderr[-3000:]}")
    return json.loads(r.stdout)


def _children(src: Path, td: Path, jobs: list[dict], workers: int) -> list[dict]:
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        return list(ex.map(lambda j: _child(src, td, j), jobs))


def _job(mode: str, **kw) -> dict:
    return {"mode": mode, "arms": list(ARMS), "loss_profile": LOSS_PROFILE, **kw}


# --------------------------------------------------------------------------
# the frozen-engine side (this interpreter imports src/ as it is)
# --------------------------------------------------------------------------
def _arms_here(d: Path) -> dict:
    from malha.eval.arms import evaluate_world
    defects = json.loads((d / "defects.json").read_text())
    receita = D(str(json.loads((d / "truth" / "company.json").read_text())
                    ["receita_bruta_periodo"]))
    out = {}
    for arm in ARMS:
        r = evaluate_world(d, defects, receita, arm, 0, LOSS_PROFILE)
        out[arm] = {"tp": r["tp"], "fp": r["fp"], "fn": r["fn"], "loss": r["expected_loss_brl"],
                    "n_findings": r["n_findings"],
                    "matched_classes": sorted(defects[i]["defect_class"]
                                              for i in r["matched_defects"])}
    return out


def _j100_rows(d: Path) -> list[dict]:
    chart = d084.ecd_view((d / "ecd.txt").read_text())["chart"]
    return [{"cod_agl": q["params"]["cod_agl"],
             "kind": chart.get(q["params"]["cod_agl"], {}).get("ind_cta")}
            for q in json.loads((d / "defects.json").read_text())
            if q["defect_class"] == J100_CLASS]


def overlay_side(job: tuple) -> dict:
    """One overlay world (frozen src + overlay), then the floors with the
    frozen engine: outside the `overlay()` block nothing is swapped."""
    seed, classes, profile = job
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521m-", dir=SCRATCH) as td:
        d = Path(td) / "w"
        try:
            r = x.generate(seed, d, classes, profile)
        except (x.CoverageError, x.GateFailure) as e:
            return {"seed": seed, "refused": type(e).__name__}
        return {"seed": seed, "refused": None, "files": _files(d),
                "gate": [r["total"], r["found"]], "label": r["gen_version"],
                "n_defects": r["total"], "j100": _j100_rows(d), "arms": _arms_here(d)}


def frozen_world_side(job: tuple) -> dict:
    """One world of the frozen generator, emitted to `job[3]` and left there
    for the patched child to read; the floors with the frozen engine."""
    seed, classes, profile, where = job
    from malha.forge.generator import emit
    d = Path(where) / f"f{seed}"
    emit(x.build(seed, classes, profile, x.NONE), d, scan_noise="clean")
    return {"seed": seed, "dir": str(d), "j100": _j100_rows(d), "arms": _arms_here(d),
            "gen_version": json.loads((d / "world.json").read_text())["gen_version"]}


# --------------------------------------------------------------------------
# readings
# --------------------------------------------------------------------------
def _sum(rows, side, arm, key="loss"):
    return str(sum((D(str(r[side][arm][key])) for r in rows), D(0)))


def _floor_table(rows: list[dict]) -> dict:
    """`rows`: {"frozen_engine": arms, "patched_engine": arms, "j100": [...]}."""
    out = {}
    for arm in ARMS:
        a = [r["frozen_engine"][arm] for r in rows]
        b = [r["patched_engine"][arm] for r in rows]
        out[arm] = {
            "loss_brl_frozen_engine": _sum(rows, "frozen_engine", arm),
            "loss_brl_patched_engine": _sum(rows, "patched_engine", arm),
            "tp_fp_fn_frozen_engine": [sum(q[k] for q in a) for k in ("tp", "fp", "fn")],
            "tp_fp_fn_patched_engine": [sum(q[k] for q in b) for k in ("tp", "fp", "fn")],
            "worlds_with_any_difference": sum(
                any(p[k] != q[k] for k in ("tp", "fp", "fn", "loss")) for p, q in zip(a, b)),
            "worlds_where_patched_loss_is_lower": sum(
                D(q["loss"]) < D(p["loss"]) for p, q in zip(a, b)),
            "worlds_where_patched_loss_is_higher": sum(
                D(q["loss"]) > D(p["loss"]) for p, q in zip(a, b)),
            "worlds_where_fp_differs": sum(p["fp"] != q["fp"] for p, q in zip(a, b)),
        }
    return out


def _synthetic(r: dict) -> bool:
    return any(j["kind"] == "S" for j in r["j100"])


def _j100_table(rows: list[dict]) -> dict:
    syn = [r for r in rows if _synthetic(r)]
    ana = [r for r in rows if r["j100"] and not _synthetic(r)]

    def matched(rs, side):
        return sum(J100_CLASS in r[side]["malha_rules"]["matched_classes"] for r in rs)

    def lower(rs):
        return sum(D(r["patched_engine"]["malha_rules"]["loss"])
                   < D(r["frozen_engine"]["malha_rules"]["loss"]) for r in rs)
    return {
        "worlds_with_a_j100_break": len(syn) + len(ana),
        "on_a_synthetic_row": {
            "worlds": len(syn), "seeds": [r["seed"] for r in syn],
            "j100_defect_matched_by_malha_rules_frozen_engine": matched(syn, "frozen_engine"),
            "j100_defect_matched_by_malha_rules_patched_engine": matched(syn, "patched_engine"),
            "worlds_where_patched_loss_is_lower": lower(syn),
            "malha_rules_loss_brl_frozen_engine": _sum(syn, "frozen_engine", "malha_rules"),
            "malha_rules_loss_brl_patched_engine": _sum(syn, "patched_engine", "malha_rules")},
        "on_an_analytic_row": {
            "worlds": len(ana),
            "j100_defect_matched_by_malha_rules_frozen_engine": matched(ana, "frozen_engine"),
            "j100_defect_matched_by_malha_rules_patched_engine": matched(ana, "patched_engine"),
            "worlds_where_patched_loss_is_lower": lower(ana)},
        "worlds_without_a_synthetic_row_break_where_patched_loss_is_lower": lower(
            [r for r in rows if not _synthetic(r)]),
    }


def overlay_pool(src: Path, td: Path, seeds: list[int], classes, profile: str,
                 workers: int) -> dict:
    """The same worlds from the overlay (floors with the frozen engine) and
    from the patched copy through `generate_gated` (floors with its engine)."""
    jobs = [(s, classes, profile) for s in seeds]
    mine = d084._map(overlay_side, jobs, workers)
    chunks = [jobs[i::max(1, workers)] for i in range(max(1, workers))]
    theirs = {w["seed"]: w
              for c in _children(src, td, [_job("gen", worlds=ch) for ch in chunks if ch],
                                 workers) for w in c["worlds"]}
    rows, refused = [], []
    for a in mine:
        b = theirs[a["seed"]]
        if a["refused"] or b["refused"]:
            refused.append({"seed": a["seed"], "overlay": a["refused"], "patched": b["refused"],
                            "patched_left_on_disk": b.get("left_on_disk", 0)})
            continue
        rows.append({"seed": a["seed"], "same_files": a["files"] == b["files"],
                     "same_gate": a["gate"] == b["gate"], "n_defects": a["n_defects"],
                     "coverage": b["coverage"], "j100": a["j100"],
                     "frozen_engine": a["arms"], "patched_engine": b["arms"]})
    cov = sorted({json.dumps(r["coverage"], sort_keys=True) for r in rows})
    return {
        "seeds": [seeds[0], seeds[-1]], "lexical_profile": profile,
        "classes": "the class draw" if classes is None else classes,
        "n_worlds": len(jobs), "refused": refused, "worlds_compared": len(rows),
        "defects_total": sum(r["n_defects"] for r in rows),
        "worlds_byte_equal_but_for_world_json": sum(r["same_files"] for r in rows),
        "worlds_with_the_same_gate_reading": sum(r["same_gate"] for r in rows),
        "coverage_statements_of_generate_gated": [json.loads(c) for c in cov],
        "floors": _floor_table(rows), "j100": _j100_table(rows), "_rows": rows,
    }


def old_pools(src: Path, td: Path, worlds: list[tuple], workers: int) -> dict:
    """Worlds of the frozen generator read by the patched engine: what an
    engine arm rerun on a 2.2 pool with the new engine would report."""
    where = Path(tempfile.mkdtemp(prefix="frozen-", dir=td))
    mine = d084._map(frozen_world_side, [(*w, str(where)) for w in worlds], workers)
    theirs = _child(src, td, _job("arms", dirs=[m["dir"] for m in mine]))
    rows = [{"seed": m["seed"], "j100": m["j100"], "frozen_engine": m["arms"],
             "patched_engine": t["arms"]} for m, t in zip(mine, theirs["worlds"])]
    shutil.rmtree(where)
    fp = [r["patched_engine"]["malha_rules"]["fp"] - r["frozen_engine"]["malha_rules"]["fp"]
          for r in rows]
    return {"n_worlds": len(rows),
            "gen_version_of_the_worlds": sorted({m["gen_version"] for m in mine}),
            "engine_of_the_second_reading": theirs["gen_version"],
            "floors": _floor_table(rows), "j100": _j100_table(rows),
            "malha_rules_extra_false_positives_per_world": sorted(set(fp)),
            "worlds_with_an_extra_false_positive": sum(f > 0 for f in fp),
            "_rows": rows}


def d054_d069(src: Path, td: Path, workers: int) -> dict:
    """Design check only (D056): the three diagnosed seeds as the frozen
    generator builds them, read by both engines. Not a rescoring of any arm."""
    designs = {r["seed"]: r for r in d084._design_rows("confirmatory_601_660")}
    worlds = []
    for s in D054_D069_SEEDS:
        r = designs.get(s)
        worlds.append((s, r["defect_classes"] if r else None,
                       r["lexical_profile"] if r else "overt"))
    doc = old_pools(src, td, worlds, workers)
    rows = doc.pop("_rows")
    return {"seeds": D054_D069_SEEDS, "per_seed": {str(r["seed"]): {
        "j100_rows_broken": r["j100"],
        "malha_rules_frozen_engine": {k: r["frozen_engine"]["malha_rules"][k]
                                      for k in ("tp", "fp", "fn", "loss")},
        "malha_rules_patched_engine": {k: r["patched_engine"]["malha_rules"][k]
                                       for k in ("tp", "fp", "fn", "loss")}} for r in rows},
        "status": "worlds rebuilt in memory with the frozen generator; no committed "
                  "episode, floor shard or reported number is read or changed"}


def gate_patch(src: Path, td: Path, seeds: list[int], pools: list[dict]) -> dict:
    changed = sorted(p.relative_to(src).as_posix() for p in src.rglob("*.py")
                     if not (ROOT / "src" / p.relative_to(src)).exists()
                     or p.read_bytes() != (ROOT / "src" / p.relative_to(src)).read_bytes())
    synthetic = sorted(k for k, v in d084.ecd_view(
        d084.book_texts(x.build(seeds[0], []))[0])["chart"].items() if v["ind_cta"] == "S")
    row = next(c for c in synthetic if c.count(".") == 1)
    cf = _child(src, td, _job("counterfactuals", seed=seeds[0], synthetic_row=row))
    return {
        "patches": [SRC_PATCH.relative_to(ROOT).as_posix(),
                    GATE_PATCH.relative_to(ROOT).as_posix()],
        "sha256": {p.name: _sha(p.relative_to(ROOT).as_posix())
                   for p in (SRC_PATCH, GATE_PATCH)},
        "applied_to": "a scratch copy of src/ (src/ itself is not written)",
        "files_changed_or_added_by_the_two_patches": changed,
        "patched_gen_version": cf["gen_version"],
        "worlds_written_through_generate_gated": sum(p["worlds_compared"] for p in pools),
        "worlds_refused": sum(len(p["refused"]) for p in pools),
        "counterfactual_seed": seeds[0], "row_forced": row,
        "counterfactuals": cf["counterfactuals"],
    }


def episodes_j150() -> dict:
    """Every tracked .jsonl under results/ whose rows carry `findings`:
    citations of record J150, and findings whose text names J150. Read only."""
    names = subprocess.run(["git", "ls-files", "results"], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.split()
    files = rows = findings = cites = mentions = 0
    hits = {}
    for rel in sorted(n for n in names if n.endswith(".jsonl")):
        n_rows = n_f = n_c = n_m = 0
        for line in (ROOT / rel).read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if not isinstance(r, dict) or not isinstance(r.get("findings"), list):
                continue
            n_rows += 1
            for f in r["findings"]:
                if not isinstance(f, dict):
                    continue
                n_f += 1
                c = sum(1 for q in f.get("citations") or []
                        if isinstance(q, dict) and q.get("record") == "J150")
                n_c += c
                n_m += int(c == 0 and "J150" in json.dumps(f, ensure_ascii=False))
        if n_rows:
            files, rows, findings = files + 1, rows + n_rows, findings + n_f
            cites, mentions = cites + n_c, mentions + n_m
            if n_c or n_m:
                hits[rel] = {"citations_of_J150": n_c,
                             "other_findings_naming_J150": n_m}
    return {"tracked_jsonl_files_with_finding_rows": files, "rows": rows,
            "findings": findings, "citations_of_record_J150": cites,
            "other_findings_whose_text_names_J150": mentions, "files_with_a_hit": hits,
            "reading": "a count of citations in committed rows; no row is rescored and "
                       "no verdict on any finding is given"}


# --------------------------------------------------------------------------
def _strip(p: dict) -> dict:
    return {k: v for k, v in p.items() if k != "_rows"}


def build_artifact(workers: int, dev: bool) -> dict:
    from malha.forge import GEN_VERSION
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521m-src-", dir=SCRATCH) as tds:
        td = Path(tds)
        src = patched_tree(td)
        doc = {
            "_schema": "malha-v3x-seed521-migration/1",
            "_note": "Exploratory, post hoc (D110). The frozen generator, engine and "
                     "oracle are unchanged and gate every committed result. Worlds are "
                     "built in a scratch directory and deleted; none is a pool world. "
                     "Only scripted floors were run; no agent and no API.",
            "overlay": {"id": x.OVERLAY_ID, "gen_label": x.gen_label(),
                        "gen_version_of_frozen_src": GEN_VERSION},
            "arms": list(ARMS), "loss_profile": LOSS_PROFILE,
            "engines": {"frozen_engine": "src/ as committed, read by this interpreter",
                        "patched_engine": "a scratch copy of src/ with src.patch and "
                                          "gate.patch, read by a child interpreter"},
            "episodes_j150": episodes_j150(),
        }
        n = 6 if dev else len(DESIGN_SEEDS)
        dev_draw = overlay_pool(src, td, DESIGN_SEEDS[:n], None, "overt", workers)
        dev_alone = overlay_pool(src, td, DESIGN_SEEDS[:n], [J100_CLASS], "overt", workers)
        doc["development_range_8001_8060"] = {
            "class_draw_overt": _strip(dev_draw), "j100_alone_overt": _strip(dev_alone),
            "gate_patch": gate_patch(src, td, DESIGN_SEEDS, [dev_draw, dev_alone]),
            "frozen_generator_worlds_read_by_the_patched_engine": _strip(old_pools(
                src, td, [(s, None, "overt") for s in DESIGN_SEEDS[:n]], workers)),
        }
        doc["d054_d069_seeds_design_check"] = d054_d069(src, td, workers)
        if dev:
            return doc
        if not protocol_in_head():
            raise SystemExit("refusing to read 8101-8160: results/v3x_seed521/migration/"
                             "PROTOCOL.json must be committed and unchanged first")
        H = HOLDOUT_SEEDS
        pools = {"class_draw_overt": overlay_pool(src, td, H, None, "overt", workers),
                 "class_draw_subtle": overlay_pool(src, td, H[:N_SUBTLE], None, "subtle",
                                                   workers),
                 "j100_alone_overt": overlay_pool(src, td, H, [J100_CLASS], "overt", workers)}
        gp = gate_patch(src, td, H, list(pools.values()))
    rows = [r for p in pools.values() for r in p["_rows"]]
    syn = [r for r in rows if _synthetic(r)]

    def loss(r, side, arm="malha_rules"):
        return D(r[side][arm]["loss"])

    def same(r, arm):
        return all(r["frozen_engine"][arm][k] == r["patched_engine"][arm][k]
                   for k in ("tp", "fp", "fn", "loss"))
    cf = gp["counterfactuals"]
    verdict = {
        "M1_same_books": all(
            not p["refused"] and p["worlds_compared"] == p["n_worlds"]
            == p["worlds_byte_equal_but_for_world_json"]
            == p["worlds_with_the_same_gate_reading"] for p in pools.values()),
        "M2_engine_blind_floors": all(
            same(r, a) for r in rows for a in ("file_as_is", "flag_everything")),
        "M3_malha_rules_never_worse": all(
            loss(r, "patched_engine") <= loss(r, "frozen_engine") for r in rows),
        "M4_lower_exactly_on_synthetic_rows": bool(syn) and all(
            (loss(r, "patched_engine") < loss(r, "frozen_engine")) == _synthetic(r)
            for r in rows) and all(
            J100_CLASS not in r["frozen_engine"]["malha_rules"]["matched_classes"]
            and J100_CLASS in r["patched_engine"]["malha_rules"]["matched_classes"]
            for r in syn),
        "M5_no_new_false_positive": all(
            r["frozen_engine"]["malha_rules"]["fp"] == r["patched_engine"]["malha_rules"]["fp"]
            for r in rows),
        "M6_gate_counterfactuals": (
            cf["agg_unmapped"]["raised"] == "GateFailure"
            and cf["agg_unmapped"]["missed"] == [J100_CLASS]
            and cf["agg_unmapped"]["entries_left_on_disk"] == 0
            and cf["agg_mapped"]["written"] and cf["agg_mapped"]["gate"] == [1, 1]
            and cf["agg_mapped"]["row_broken"] == gp["row_forced"]
            and cf["j150_rule_unnamed"]["raised"] == "CoverageError"
            and cf["j150_rule_unnamed"]["all_unread_are_j150"]
            and cf["j150_rule_unnamed"]["rows_unread"] > 0
            and cf["j150_rule_unnamed"]["entries_left_on_disk"] == 0),
    }
    doc["held_out_range_8101_8160"] = {
        "seeds": [H[0], H[-1]], **{k: _strip(p) for k, p in pools.items()},
        "all_pools": {"worlds": len(rows), "floors": _floor_table(rows),
                      "j100": _j100_table(rows)},
        "gate_patch": gp}
    proto = json.loads(PROTOCOL.read_text())
    doc["protocol"] = {
        "file": PROTOCOL.relative_to(ROOT).as_posix(),
        "sha256": _sha(PROTOCOL.relative_to(ROOT).as_posix()),
        "hashed_files_changed_since_the_protocol": sorted(
            p for p, h in proto["sha256"].items() if _sha(p) != h),
        "verdict": verdict, "rules_passed": sum(verdict.values()), "rules": len(verdict),
        "confers": "nothing: the patches are drafts applied to a copy, and the range is "
                   "a smoke range of an exploratory path",
    }
    return doc


# --------------------------------------------------------------------------
# the suite against the patched copy
# --------------------------------------------------------------------------
def _junit(path: Path) -> dict:
    out = {"passed": [], "failed": [], "error": [], "skipped": []}
    for tc in ET.parse(path).getroot().iter("testcase"):
        tid = f"{tc.get('classname', '').replace('.', '/')}.py::{tc.get('name')}"
        kind = ("failed" if tc.find("failure") is not None else
                "error" if tc.find("error") is not None else
                "skipped" if tc.find("skipped") is not None else "passed")
        out[kind].append(tid)
    return {k: sorted(v) for k, v in out.items()}


def _suite(pythonpath: Path | None, td: Path, tag: str) -> dict:
    xml = td / f"{tag}.xml"
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if pythonpath:
        env["PYTHONPATH"] = str(pythonpath)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        f"--junitxml={xml}", "-o", "junit_family=xunit1",
                        f"--basetemp={td / (tag + '-tmp')}"],
                       cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    if not xml.exists():
        raise RuntimeError(f"pytest wrote no report ({tag}):\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return _junit(xml)


def pinned_doc() -> dict:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                            text=True, check=True).stdout
    with tempfile.TemporaryDirectory(prefix="x521m-suite-", dir=SCRATCH) as tds:
        td = Path(tds)
        src = patched_tree(td)
        with ThreadPoolExecutor(max_workers=2) as ex:
            fb = ex.submit(_suite, None, td, "frozen")
            fp = ex.submit(_suite, src, td, "patched")
            base, pat = fb.result(), fp.result()
    after = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout
    bad_base = set(base["failed"]) | set(base["error"])
    bad = sorted((set(pat["failed"]) | set(pat["error"])) - bad_base)
    by_file: dict[str, int] = {}
    for t in bad:
        by_file[t.split("::")[0]] = by_file.get(t.split("::")[0], 0) + 1
    return {
        "_schema": "malha-gen3-draft-pinned-tests/1",
        "_note": "D110. The test suite as committed, run twice in this tree: importing "
                 "src/, and importing a scratch copy of src/ with src.patch and "
                 "gate.patch applied. A test listed here passes on the frozen source and "
                 "fails or errors on the patched copy. The list is what adoption would "
                 "have to re-pin or retire; it is not a defect list of the patch, and "
                 "nothing here was changed to make a test pass.",
        "patches_sha256": {p.name: _sha(p.relative_to(ROOT).as_posix())
                           for p in (SRC_PATCH, GATE_PATCH)},
        "frozen_source": {k: len(v) for k, v in base.items()},
        "frozen_source_failures": sorted(bad_base),
        "patched_copy": {k: len(v) for k, v in pat.items()},
        "tests_that_fail_only_on_the_patched_copy": bad,
        "by_file": dict(sorted(by_file.items())),
        "tests_that_fail_on_the_frozen_source_and_pass_on_the_patched_copy": sorted(
            bad_base - set(pat["failed"]) - set(pat["error"])),
        "tests_collected_on_one_side_only": sorted(
            {t for v in base.values() for t in v} ^ {t for v in pat.values() for t in v}),
        "work_tree_changed_by_the_two_runs": before != after,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("protocol")
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=4)
    b.add_argument("--check", action="store_true")
    b.add_argument("--dev", action="store_true")
    b.add_argument("--out", type=Path, default=OUT)
    p = sub.add_parser("pinned")
    p.add_argument("--check", action="store_true")
    p.add_argument("--out", type=Path, default=PINNED)
    a = ap.parse_args(argv)
    if a.cmd == "protocol":
        if PROTOCOL.exists():
            print(f"{PROTOCOL.relative_to(ROOT)} exists; it is written once", file=sys.stderr)
            return 1
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        PROTOCOL.write_text(_dump(protocol_doc()))
        print(f"wrote {PROTOCOL.relative_to(ROOT)}; commit it before `build`")
        return 0
    if a.cmd == "build" and a.dev and a.out == OUT:
        print("--dev needs --out outside results/v3x_seed521", file=sys.stderr)
        return 2
    text = _dump(build_artifact(a.workers, a.dev) if a.cmd == "build" else pinned_doc())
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
