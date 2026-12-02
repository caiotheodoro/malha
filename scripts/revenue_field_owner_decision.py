"""The owner's package for the revenue-field discrepancy: what is affected,
what may be chosen, and a migration draft that is measured and not applied.

    uv run python scripts/revenue_field_owner_decision.py build      # rebuild package + document
    uv run python scripts/revenue_field_owner_decision.py check      # rebuild in scratch, compare
    uv run python scripts/revenue_field_owner_decision.py check --no-recompute
    uv run python scripts/revenue_field_owner_decision.py decision-template

Why this exists (docs/DECISIONS.md D136). D124 and D125 measured that the
frozen contract names one gross revenue as the fine base and the registered
runner prices on another, and left it declared and not fixed, because
`CONTRACTS.md`, `src/` and the registered rows are frozen. What to do about
it is the owner's choice. This script puts that choice in one generated file.

It measures nothing about the registered worlds again. The affected worlds,
defects, rows, cells and readings are read from the two committed reports
(`results/v22_revenue_field/revenue_field.json`,
`results/v22/posthoc_revenue_base/revenue_base.json`); the rows are then
located in the committed row files by line. What it does measure is the
draft under `migration/revenue_field_draft/`: each option's patches are
applied to a scratch copy of `src/`, the runner and the contract, the one
world the report names is priced through `malha eval` and the registered
runner there, and the draft gate test is run there.

It writes `migration/revenue_field_draft/DECISION_PACKAGE.json` and
`docs/REVENUE_FIELD_OWNER_DECISION.md`. It edits no frozen file, applies no
patch to the tree, rewrites no committed row and writes no owner decision:
`migration/revenue_field_draft/OWNER_DECISION.json` is written by a person.

No number is typed here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/revenue_field_owner_decision.py"
SCHEMA = "malha-revenue-field-owner-decision-1"
DECISION = "D136"            # the lane's number; the integration may renumber
LANE = "revenue-field-owner-decision"
DRAFT = "migration/revenue_field_draft"
PACKAGE = f"{DRAFT}/DECISION_PACKAGE.json"
OWNER_DECISION = f"{DRAFT}/OWNER_DECISION.json"
DOC = "docs/REVENUE_FIELD_OWNER_DECISION.md"
SCRATCH = REPO / "results" / "generated"

FIELD_REPORT = "results/v22_revenue_field/revenue_field.json"
BASE_REPORT = "results/v22/posthoc_revenue_base/revenue_base.json"
ROW_FILES = ("results/v22/episodes_v22.jsonl", "results/v22/episodes_frontier.jsonl")
TOUCHED = ("src/malha/cli.py", "scripts/run_v2_ablation.py", "CONTRACTS.md")
NEW_FILE = "src/malha/eval/revenue.py"
GATE_TEST = "test_revenue_entry_points.py"
MECHANISM = "01_mechanism.patch"
ARMS = ("file_as_is", "flag_everything", "malha_rules")
PIN_ROOTS = ("results", "release", "data", "migration", "paper", "training")

# What each option is. These are statements of design, not measurements; the
# measured columns are computed in `build`.
OPTIONS = {
    "K": {
        "name": "keep and declare",
        "source_patches": [],
        "contract_patch": None,
        "what": "Nothing is applied. The contract, the CLI and the runner stay as they are; "
                "D124, the README, COVERAGE, RED-TEAM and REPRODUCTION keep declaring the "
                "difference.",
        "adoption": ["Nothing to apply. This is the state of the tree."],
    },
    "B": {
        "name": "both fields, named; every default as it is",
        "source_patches": [MECHANISM],
        "contract_patch": "contracts_option_B.patch",
        "what": "One module reads the revenue for every entry point and each takes "
                "`--revenue-field`. Without the flag each prices as before. A row priced "
                "on a field other than its writer's historical one records `receita_field`.",
        "adoption": [
            ("A dated DECISIONS entry by the owner that authorises the edit of `src/`, "
            "`scripts/run_v2_ablation.py` and `CONTRACTS.md`."),
            f"`git apply {DRAFT}/{MECHANISM} {DRAFT}/contracts_option_B.patch`.",
            (f"Copy `{DRAFT}/{GATE_TEST}` to `tests/`; `test_defaults_agree` fails under this "
            "option by design and is removed or inverted with a stated reason."),
            "Advance the frozen base and rebuild every artifact listed under 'pinned by'.",
        ],
    },
    "W": {
        "name": "the pre-injection field prices everywhere",
        "source_patches": [MECHANISM, "02_option_W_defaults.patch"],
        "contract_patch": "contracts_option_W.patch",
        "what": "As B, and every default becomes `world.json` `truth_fields.receita_bruta`: "
                "the field the registered rows were priced on. The contract says so. "
                "`malha eval` and `malha rollout` change their default and say so in "
                "their output.",
        "adoption": [
            ("A dated DECISIONS entry by the owner that authorises the edit of `src/`, "
            "`scripts/run_v2_ablation.py` and `CONTRACTS.md`."),
            (f"`git apply {DRAFT}/{MECHANISM} {DRAFT}/02_option_W_defaults.patch "
            f"{DRAFT}/contracts_option_W.patch`."),
            f"Copy `{DRAFT}/{GATE_TEST}` to `tests/`.",
            "Advance the frozen base and rebuild every artifact listed under 'pinned by'.",
            "Say next to every v1 table that `malha rollout` produced it on the other field.",
        ],
    },
    "C": {
        "name": "the post-injection field prices everywhere",
        "source_patches": [MECHANISM, "02_option_C_defaults.patch"],
        "contract_patch": "contracts_option_C.patch",
        "what": "As B, and every default becomes `truth/company.json` "
                "`receita_bruta_periodo`: the field the contract names today. The runner "
                "changes its default; `--revenue-field world_json` reproduces the "
                "registered rows, which are not repriced.",
        "adoption": [
            ("A dated DECISIONS entry by the owner that authorises the edit of `src/`, "
            "`scripts/run_v2_ablation.py` and `CONTRACTS.md`."),
            (f"`git apply {DRAFT}/{MECHANISM} {DRAFT}/02_option_C_defaults.patch "
            f"{DRAFT}/contracts_option_C.patch`."),
            f"Copy `{DRAFT}/{GATE_TEST}` to `tests/`.",
            "Advance the frozen base and rebuild every artifact listed under 'pinned by'.",
            ("Every script that reproduces a registered row passes `--revenue-field "
            "world_json` or reads the row's own `receita_bruta` (D124, resolution 3)."),
        ],
    },
}
VARIANTS = {"frozen": [], **{k: v["source_patches"] for k, v in OPTIONS.items() if k != "K"}}
OPTION_VARIANT = {"K": "frozen", "B": "B", "W": "W", "C": "C"}

RECOMMENDATION = {
    "status": "the lane's reading, not a ruling; the owner decides",
    "now": "K",
    "at_the_next_edit_of_src": "W",
    "why": [
        ("No option changes a registered number: no committed row is repriced under any of "
        "them, and the committed report keeps every registered reading on either field."),
        ("Every source option edits frozen files, so each needs the owner's dated entry and "
        "a rebuild of every artifact that pins those files. Doing that for this alone is "
        "paid for by nothing measured here; doing it inside an edit that re-pins `src/` "
        "anyway (the generator draft of D110, a later registration) costs one patch more."),
        ("W is the option under which the default of every entry point reproduces the "
        "committed rows. Under C the runner's default stops reproducing the rows the "
        "report lists as moving."),
        ("D124 notes a property of the pre-injection field: the price of a missed "
        "presentation defect does not depend on what else was injected, or on the missed "
        "defect itself."),
    ],
    "against": [
        ("W makes the contract's name `receita_bruta_periodo` point at a field that is not "
        "called that, and prices on sales the filed books may not show. If the fine base "
        "is read as the revenue of the books as filed, C is the option that says so."),
        ("Which field Lei 8.218/1991 art. 12 means is a legal judgment. It is not made here "
        "and no tax professional reviewed this package."),
    ],
}

PROBE = r'''
import hashlib, importlib.util, json, sys
from pathlib import Path
from typer.testing import CliRunner
import malha
from malha.cli import app
pool, seed, arms = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3].split(",")
world = pool / "clean" / f"seed{seed}"
s = importlib.util.spec_from_file_location("_variant_runner", "scripts/run_v2_ablation.py")
r = importlib.util.module_from_spec(s)
sys.modules["_variant_runner"] = r
s.loader.exec_module(r)
has = "revenue_field" in r.RunConfig.__dataclass_fields__
sha = lambda t: hashlib.sha256(t.encode()).hexdigest()
out = {"malha_imported_from_the_variant":
           Path(malha.__file__).resolve().is_relative_to(Path.cwd().resolve()),
       "accepts_revenue_field": has, "malha_eval": {}, "registered_runner": {}}
for f in [None] + (["world_json", "company_json"] if has else []):
    res = CliRunner().invoke(app, ["eval", str(world), "--arms", ",".join(arms)]
                             + (["--revenue-field", f] if f else []))
    if res.exit_code != 0:
        raise SystemExit(f"malha eval failed: {res.output[-400:]}")
    rows = json.loads(res.stdout)
    out["malha_eval"][f or "default"] = {
        "stdout_sha256": sha(res.stdout),
        "loss_brl": {x["arm"]: str(x["expected_loss_brl"]) for x in rows},
        "receita_field_in_rows": sorted({str(x.get("receita_field")) for x in rows})}
    cfg = r.RunConfig(pool_root=pool, **({"revenue_field": f} if f else {}))
    rows = [r._scripted_one({"arm": a, "noise": "clean", "seed": seed, "cfg": cfg}) for a in arms]
    bad = [x for x in rows if "error" in x]
    if bad:
        raise SystemExit(f"runner failed: {bad}")
    out["registered_runner"][f or "default"] = {
        "rows_sha256": sha(json.dumps(rows, default=str)),
        "loss_brl": {x["arm"]: str(x["neutral_loss"]) for x in rows},
        "receita_bruta_in_rows": sorted({x["receita_bruta"] for x in rows}),
        "receita_field_in_rows": sorted({str(x.get("receita_field")) for x in rows})}
print(json.dumps(out))
'''


# ---------------------------------------------------------------------------
# plumbing
# ---------------------------------------------------------------------------

def _sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha(rel: str) -> str:
    return _sha_bytes((REPO / rel).read_bytes())


def _json(rel: str) -> dict:
    return json.loads((REPO / rel).read_text())


def _draft_files() -> list[str]:
    names = {MECHANISM, GATE_TEST}
    for o in OPTIONS.values():
        names.update(o["source_patches"])
        if o["contract_patch"]:
            names.add(o["contract_patch"])
    return sorted(f"{DRAFT}/{n}" for n in names)


def _git_env(ceiling: Path) -> dict:
    return {**os.environ, "GIT_CEILING_DIRECTORIES": str(ceiling), "LC_ALL": "C"}


def _apply(patch: str, cwd: Path, check_only: bool = False) -> tuple[bool, str]:
    cmd = ["git", "apply"] + (["--check"] if check_only else []) + [str(REPO / DRAFT / patch)]
    p = subprocess.run(cmd, cwd=cwd, env=_git_env(cwd.parent), capture_output=True, text=True, check=False)
    return p.returncode == 0, p.stderr.strip()


def patch_paths(patch: str) -> list[str]:
    text = (REPO / DRAFT / patch).read_text()
    return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", text, flags=re.MULTILINE)))


def make_variant(root: Path, patches: list[str], contract_patch: str | None = None) -> Path:
    """A scratch copy of what the draft touches, with `patches` applied."""
    root.mkdir(parents=True)
    shutil.copytree(REPO / "src", root / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    (root / "scripts").mkdir()
    shutil.copy2(REPO / "scripts/run_v2_ablation.py", root / "scripts/run_v2_ablation.py")
    shutil.copy2(REPO / "CONTRACTS.md", root / "CONTRACTS.md")
    (root / "results").symlink_to(REPO / "results")
    (root / "tests").mkdir()
    for p in patches + ([contract_patch] if contract_patch else []):
        ok, err = _apply(p, root)
        if not ok:
            raise RuntimeError(f"{p} does not apply to a copy of the tree: {err}")
    return root


def _py_env(variant: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    return {**env, "PYTHONPATH": str(variant / "src"), "PYTHONDONTWRITEBYTECODE": "1"}


# ---------------------------------------------------------------------------
# 1. what is affected (read from the committed reports, located in the rows)
# ---------------------------------------------------------------------------

def _row_lines() -> list[tuple[str, int, str, dict]]:
    out = []
    for rel in ROW_FILES:
        for i, ln in enumerate((REPO / rel).read_text().splitlines(), start=1):
            if ln.strip():
                out.append((rel, i, ln, json.loads(ln)))
    return out


def part_discrepancy(field: dict) -> dict:
    f = field["F_readers"]
    cli = next(x for x in f["read_company_json_receita_bruta_periodo"]
               if x["file"] == "src/malha/cli.py")
    run = next(x for x in f["read_world_json_truth_fields_receita_bruta"]
               if x["file"] == "scripts/run_v2_ablation.py")
    return {
        "contract": {"file": "CONTRACTS.md", "field": "receita_bruta" + "_periodo",  # not a read
                     "lines": f["contracts_md_lines_naming_receita_bruta_periodo"],
                     "lines_naming_truth_fields": f["contracts_md_lines_naming_truth_fields"]},
        "malha_eval_and_rollout": {"file": cli["file"], "lines": cli["lines"],
                                   "field": "truth/company.json receita_bruta_periodo"},
        "registered_runner": {"file": run["file"], "lines": run["lines"],
                              "field": "world.json truth_fields.receita_bruta"},
        "fields": field["fields"],
    }


def part_affected(field: dict, base: dict) -> dict:
    lines = _row_lines()
    designs = {}
    for name, c in field["C_committed_rows"].items():
        pool = c["pool"]
        a = field["A_fields"][name]
        differing = {w["seed"]: w for w in a["differing_worlds"]}
        in_pool = [(rel, i, ln, r) for rel, i, ln, r in lines if r.get("pool") == pool]
        rows_per_world = {s: 0 for s in differing}
        for _rel, _i, _ln, r in in_pool:
            if r["seed"] in rows_per_world:
                rows_per_world[r["seed"]] += 1
        located = []
        for m in c["moved_rows"]:
            hits = [(rel, i, ln, r) for rel, i, ln, r in in_pool
                    if rel == m["file"] and r["seed"] == m["seed"] and r["noise"] == m["noise"]
                    and r["arm"] == m["arm"] and r.get("episode", 0) == m["episode"]]
            if len(hits) != 1:
                raise RuntimeError(f"moved row not located exactly once: {m} ({len(hits)})")
            rel, i, ln, r = hits[0]
            located.append({
                "file": rel, "line": i, "line_sha256": _sha_bytes(ln.encode()),
                "pool": pool, "seed": m["seed"], "noise": m["noise"], "arm": m["arm"],
                "episode": m["episode"], "world_id": r.get("world_id"),
                "stored_neutral_loss_brl": str(r["neutral_loss"]),
                "stored_receita_bruta": str(r["receita_bruta"]),
                "row_names_its_field": "receita_field" in r,
                "report_stored_loss_brl": m["stored_loss_brl"],
                "report_loss_on_company_json_field_brl": m["on_company_json_field"],
                "company_minus_world_brl": m["company_minus_world_brl"],
                "missed_classes": m["missed_classes"],
            })
        designs[name] = {
            "pool": pool,
            "worlds": a["worlds"],
            "worlds_where_the_fields_differ": [
                {"seed": s, "world_json": w["world_json_truth_fields_receita_bruta"],
                 "company_json": w["company_json_receita_bruta_periodo"],
                 "company_minus_world_brl": w["company_minus_world_brl"],
                 "moved_by_classes": w["moved_by_classes"],
                 "committed_rows_of_this_world": rows_per_world[s]}
                for s, w in sorted(differing.items())],
            "defects_whose_exposure_differs":
                field["B_exposure"][name]["defects_whose_exposure_differs_between_the_fields"],
            "committed_rows": c["committed_rows"],
            "committed_rows_located_here": len(in_pool),
            "rows_whose_stored_revenue_is_not_the_company_json_field":
                sum(rows_per_world.values()),
            "report_rows_of_worlds_where_the_fields_differ":
                c["rows_of_worlds_where_the_fields_differ"],
            "rows_whose_loss_moves": located,
            "report_rows_whose_loss_moves": c["rows_whose_loss_moves_on_the_company_json_field"],
            "cells_whose_summed_loss_moves": c["noise_arm_cells_whose_summed_loss_moves"],
            "cells": c["noise_arm_cells"],
        }
    pools = {d["pool"] for d in designs.values()}
    other: dict[str, int] = {}
    for _rel, _i, _ln, r in lines:
        p = str(r.get("pool"))
        if p not in pools:
            other[p] = other.get(p, 0) + 1
    hyp = base["hypotheses"]
    return {
        "designs": designs,
        "registered_readings": {
            h: {"a": v["a"], "b": v["b"], "noise": v["noise"],
                "same_reading_on_both_fields": v["same_reading_as_registered"],
                "point_moves_by_brl": v["point_moves_by_brl"]}
            for h, v in sorted(hyp.items())},
        "registered_readings_kept": sum(v["same_reading_as_registered"] for v in hyp.values()),
        "registered_readings_total": len(hyp),
        "committed_rows_outside_the_two_designs_by_pool": dict(sorted(other.items())),
        "not_checked": base["limits"],
    }


def part_readers(field: dict) -> dict:
    f = field["F_readers"]
    routed = set()
    for p in patch_paths(MECHANISM):
        routed.add(p)

    def rows(key):
        return [{"file": x["file"], "lines": x["lines"],
                 "routed_by_the_mechanism_patch": x["file"] in routed} for x in f[key]]
    w = rows("read_world_json_truth_fields_receita_bruta")
    c = rows("read_company_json_receita_bruta_periodo")
    return {"read_world_json_field": w, "read_company_json_field": c,
            "readers_the_draft_does_not_route":
                sorted(x["file"] for x in w + c if not x["routed_by_the_mechanism_patch"])}


def part_pinned_by() -> dict:
    """Committed files that hold the current sha256 of a file the draft edits."""
    out = {}
    for rel in TOUCHED:
        p = subprocess.run(["git", "grep", "-l", "-F", _sha(rel), "--", *PIN_ROOTS],
                           cwd=REPO, capture_output=True, text=True, check=False)
        if p.returncode not in (0, 1):
            raise RuntimeError(f"git grep failed: {p.stderr.strip()}")
        out[rel] = sorted(x for x in p.stdout.splitlines() if x and x != PACKAGE)
    return out


# ---------------------------------------------------------------------------
# 2. the draft, measured on scratch copies
# ---------------------------------------------------------------------------

def target(field: dict) -> dict:
    hits = [(n, d["seed"]) for n, part in field["B_exposure"].items()
            for d in part["defects_whose_exposure_differs_between_the_fields"]]
    if not hits:
        raise RuntimeError("the committed report names no world where the field reaches a loss")
    name, seed = hits[0]
    design = _json(f"results/v22/design/{name}.json")
    spec = next(w for w in design["worlds"] if w["seed"] == seed)
    return {"design": name, "pool": field["C_committed_rows"][name]["pool"],
            "slice": design["slice"], **spec}


def emit_target(tgt: dict, pool_root: Path) -> dict:
    if str(REPO / "src") not in sys.path:
        sys.path.insert(0, str(REPO / "src"))
    from malha.forge.generator import build_world, emit, world_hash
    d = pool_root / "clean" / f"seed{tgt['seed']}"
    emit(build_world(tgt["seed"], defect_classes=tgt["defect_classes"],
                     lexical_profile=tgt["lexical_profile"]), d, scan_noise="clean")
    manifest = _json(f"results/v22/pool/{tgt['slice']}/POOL_MANIFEST.json")
    return {"design": tgt["design"], "seed": tgt["seed"], "scan_noise": "clean",
            "defect_classes": tgt["defect_classes"],
            "world_hash_equals_committed_pool_manifest":
                world_hash(d) == manifest["world_hashes"][f"clean/seed{tgt['seed']}"]}


def committed_clean_losses(tgt: dict) -> dict:
    out: dict[str, set] = {a: set() for a in ARMS}
    for _rel, _i, _ln, r in _row_lines():
        if (r.get("pool") == tgt["pool"] and r["seed"] == tgt["seed"] and r["noise"] == "clean"
                and r["arm"] in out and "error" not in r):
            out[r["arm"]].add(str(r["neutral_loss"]))
    return {a: sorted(v) for a, v in out.items()}


def run_gate_test(variant: Path) -> dict:
    shutil.copy2(REPO / DRAFT / GATE_TEST, variant / "tests" / GATE_TEST)
    xml = variant / "gate.xml"
    p = subprocess.run([sys.executable, "-m", "pytest", f"tests/{GATE_TEST}", "-q",
                        "-p", "no:cacheprovider", "--rootdir", str(variant), "-c", os.devnull,
                        f"--junitxml={xml}", "-o", "junit_family=xunit2"],
                       cwd=variant, env=_py_env(variant), capture_output=True, text=True, check=False)
    tests: dict[str, str] = {}
    collected = True
    if xml.exists():
        for case in ET.parse(xml).getroot().iter("testcase"):
            name = case.get("name")
            kinds = {c.tag for c in case}
            if not case.get("classname") or name == GATE_TEST or "collection" in str(name):
                collected = collected and not ({"error", "failure"} & kinds)
            tests[name] = ("error" if "error" in kinds else "failed" if "failure" in kinds
                           else "skipped" if "skipped" in kinds else "passed")
    by = {k: sorted(n for n, v in tests.items() if v == k)
          for k in ("passed", "failed", "error", "skipped")}
    could_run = bool(by["passed"] or by["failed"])
    return {"could_be_collected": could_run and collected,
            "pytest_exit_code": p.returncode,
            "passed": by["passed"] if could_run else [],
            "failed": by["failed"] if could_run else [],
            "errors": len(by["error"]), "skipped": by["skipped"] if could_run else []}


def run_probe(variant: Path, pool_root: Path, seed: int) -> dict:
    p = subprocess.run([sys.executable, "-c", PROBE, str(pool_root), str(seed), ",".join(ARMS)],
                       cwd=variant, env=_py_env(variant), capture_output=True, text=True, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"probe failed in {variant.name}: {(p.stderr or p.stdout)[-800:]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def part_variants(tgt: dict, scratch: Path) -> dict:
    world = emit_target(tgt, scratch / "pool")
    committed = committed_clean_losses(tgt)
    out = {}
    for name, patches in VARIANTS.items():
        v = make_variant(scratch / f"variant_{name}", patches)
        probe = run_probe(v, scratch / "pool", tgt["seed"])
        out[name] = {"patches": patches, **probe, "draft_gate_test": run_gate_test(v)}
    fz = out["frozen"]
    for name, v in out.items():
        e, r = v["malha_eval"]["default"], v["registered_runner"]["default"]
        v["compared"] = {
            "malha_eval_default_output_identical_to_frozen":
                e["stdout_sha256"] == fz["malha_eval"]["default"]["stdout_sha256"],
            "runner_default_rows_identical_to_frozen":
                r["rows_sha256"] == fz["registered_runner"]["default"]["rows_sha256"],
            "entry_points_agree_by_default": e["loss_brl"] == r["loss_brl"],
            "malha_eval_default_arms_not_equal_to_committed":
                sorted(a for a in ARMS if committed[a] != [e["loss_brl"][a]]),
            "runner_default_arms_not_equal_to_committed":
                sorted(a for a in ARMS if committed[a] != [r["loss_brl"][a]]),
            "same_field_same_price_through_both_entry_points": (
                all(v["malha_eval"][f]["loss_brl"] == v["registered_runner"][f]["loss_brl"]
                    for f in ("world_json", "company_json"))
                if v["accepts_revenue_field"] else None),
        }
    return {"world": world, "arms": list(ARMS), "committed_clean_loss_brl": committed,
            "variants": out}


def part_patches(scratch: Path) -> dict:
    out = {}
    for rel in _draft_files():
        name = Path(rel).name
        if not name.endswith(".patch"):
            continue
        out[name] = {"sha256": _sha(rel), "paths": patch_paths(name)}
    # each option's whole patch set against a copy of the tree
    for key, o in OPTIONS.items():
        if key == "K":
            continue
        make_variant(scratch / f"apply_{key}", o["source_patches"], o["contract_patch"])
    for name, p in out.items():
        base = scratch / f"check_{name}"
        need = [MECHANISM] if name.startswith("02_") else []
        make_variant(base, need)
        p["applies_to_a_copy_of_the_tree"] = _apply(name, base, check_only=True)[0]
        text = (REPO / DRAFT / name).read_text()
        p["creates"] = sorted(re.findall(r"^--- /dev/null\n\+\+\+ b/(\S+)", text,
                                         flags=re.MULTILINE))
    return out


def part_options(affected: dict, variants: dict) -> dict:
    moving = sum(len(d["rows_whose_loss_moves"]) for d in affected["designs"].values())
    other_rev = sum(d["rows_whose_stored_revenue_is_not_the_company_json_field"]
                    for d in affected["designs"].values())
    out = {}
    for key, o in OPTIONS.items():
        v = variants["variants"][OPTION_VARIANT[key]]
        c = v["compared"]
        runner_default_on_world = not c["runner_default_arms_not_equal_to_committed"] \
            and c["runner_default_rows_identical_to_frozen"]
        gate = v["draft_gate_test"]
        out[key] = {
            "name": o["name"], "what": o["what"],
            "source_patches": o["source_patches"], "contract_patch": o["contract_patch"],
            "edits_frozen_files": bool(o["source_patches"] or o["contract_patch"]),
            "committed_rows_repriced": 0,
            "entry_points_agree_by_default": c["entry_points_agree_by_default"],
            "malha_eval_default_output_identical_to_frozen":
                c["malha_eval_default_output_identical_to_frozen"],
            "runner_default_rows_identical_to_frozen":
                c["runner_default_rows_identical_to_frozen"],
            "malha_eval_default_arms_not_equal_to_committed":
                c["malha_eval_default_arms_not_equal_to_committed"],
            "runner_default_arms_not_equal_to_committed":
                c["runner_default_arms_not_equal_to_committed"],
            "committed_rows_a_default_runner_rerun_would_not_reproduce":
                0 if runner_default_on_world else moving,
            "committed_rows_whose_stored_revenue_a_default_runner_rerun_would_change":
                0 if runner_default_on_world else other_rev,
            "a_flag_reproduces_the_committed_rows": v["accepts_revenue_field"]
                or runner_default_on_world,
            "draft_gate_test_collects": gate["could_be_collected"],
            "draft_gate_tests_failing": gate["failed"],
            "adoption": o["adoption"],
        }
    return out


# ---------------------------------------------------------------------------
# build, render, check
# ---------------------------------------------------------------------------

def build(scratch: Path | None = None) -> dict:
    field, base = _json(FIELD_REPORT), _json(BASE_REPORT)
    own = scratch is None
    if own:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(prefix="revenue_owner_", dir=SCRATCH))
    try:
        tgt = target(field)
        affected = part_affected(field, base)
        patches = part_patches(scratch / "patches")
        variants = part_variants(tgt, scratch / "measure")
    finally:
        if own:
            shutil.rmtree(scratch, ignore_errors=True)
    return {
        "_schema": SCHEMA,
        "_note": "Generated by scripts/revenue_field_owner_decision.py. Post hoc, not "
                 "registered. Nothing here is applied: no frozen file is edited, no committed "
                 "row is rewritten, and the owner's decision is not in this file.",
        "decision": DECISION, "lane": LANE,
        "builds_on": {"field_report": {"file": FIELD_REPORT, "decision": field["decision"]},
                      "base_report": {"file": BASE_REPORT,
                                      "decision_entry": base["decision_entry"]}},
        "inputs_sha256": {rel: _sha(rel) for rel in
                          (FIELD_REPORT, BASE_REPORT, *ROW_FILES, *TOUCHED, *_draft_files())},
        "owner_decision_file": OWNER_DECISION,
        "discrepancy": part_discrepancy(field),
        "affected": affected,
        "readers": part_readers(field),
        "pinned_by": part_pinned_by(),
        "patches": patches,
        "measured": variants,
        "options": part_options(affected, variants),
        "lane_recommendation": RECOMMENDATION,
    }


def _dump(pkg: dict) -> str:
    return json.dumps(pkg, indent=1, ensure_ascii=False, sort_keys=False) + "\n"


def _yn(b) -> str:
    return "n/a" if b is None else ("yes" if b else "no")


def _n(xs) -> str:
    return ", ".join(f"`{x}`" for x in xs) if xs else "none"


def _lines(xs) -> str:
    return ", ".join(str(x) for x in xs) if xs else "none"


def render(pkg: dict) -> str:
    a, d, m, o = pkg["affected"], pkg["discrepancy"], pkg["measured"], pkg["options"]
    L = [
        f"# The revenue field: what the owner is asked to decide (post hoc, {pkg['decision']})",
        "",
        (f"Generated by `{SCRIPT}` from `{PACKAGE}`. Not edited by hand. Not registered. "
        "Nothing here is applied: no frozen file is edited and no committed row is rewritten."),
        "",
        "## 1. The question",
        "",
        (f"- `{d['contract']['file']}` names the fine base `{d['contract']['field']}` on lines "
        f"{_lines(d['contract']['lines'])} and names `truth_fields` on: "
        f"{_lines(d['contract']['lines_naming_truth_fields'])}."),
        (f"- `{d['malha_eval_and_rollout']['file']}` (`malha eval`, `malha rollout`) reads "
        f"`{d['malha_eval_and_rollout']['field']}` on lines "
        f"{_lines(d['malha_eval_and_rollout']['lines'])}."),
        (f"- `{d['registered_runner']['file']}` (the registered runner) reads "
        f"`{d['registered_runner']['field']}` on line {_lines(d['registered_runner']['lines'])}."),
        f"- {d['fields']['world_json']}",
        f"- {d['fields']['company_json']}",
        "",
        (f"{pkg['builds_on']['field_report']['decision']} declared this and did not fix it. "
        "The owner is asked to choose one of four options (section 4) and to write the choice "
        f"in `{pkg['owner_decision_file']}` (section 7). Until that file exists the tree stays "
        "as it is, which is option K."),
        "",
        "## 2. What is affected",
        "",
        (f"Read from `{FIELD_REPORT}` and `{BASE_REPORT}`; the rows are located in the "
        "committed row files."),
        "",
        ("| design | worlds | fields differ | defects whose miss price differs | committed rows "
        "| rows of a differing world | rows whose loss moves | cells whose sum moves |"),
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, x in a["designs"].items():
        L.append(f"| `{name}` | {x['worlds']} | {len(x['worlds_where_the_fields_differ'])} | "
                 f"{len(x['defects_whose_exposure_differs'])} | {x['committed_rows']} | "
                 f"{x['rows_whose_stored_revenue_is_not_the_company_json_field']} | "
                 f"{len(x['rows_whose_loss_moves'])} | "
                 f"{len(x['cells_whose_summed_loss_moves'])} of {x['cells']} |")
    L += ["",
          ("A row of a differing world stores a revenue that is not the `truth/company.json` "
          "one; its loss moves only if it misses a defect whose price differs."),
          "",
          "Rows whose loss would differ on the other field, by file and line:",
          "",
          ("| file | line | pool | seed | noise | arm | stored loss | on the company.json "
          "field | difference | stored revenue | line sha256 (first 12) |"),
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in a["designs"].values():
        for r in x["rows_whose_loss_moves"]:
            L.append(f"| `{r['file']}` | {r['line']} | `{r['pool']}` | {r['seed']} | {r['noise']} "
                     f"| `{r['arm']}` | {r['stored_neutral_loss_brl']} | "
                     f"{r['report_loss_on_company_json_field_brl']} | "
                     f"{r['company_minus_world_brl']} | {r['stored_receita_bruta']} | "
                     f"`{r['line_sha256'][:12]}` |")
    L += ["", "Worlds where the two fields differ:", "",
          ("| design | seed | world.json | company.json | company - world (BRL) | moved by "
          "| committed rows |"), "|---|---|---|---|---|---|---|"]
    for name, x in a["designs"].items():
        for w in x["worlds_where_the_fields_differ"]:
            L.append(f"| `{name}` | {w['seed']} | {w['world_json']} | {w['company_json']} | "
                     f"{w['company_minus_world_brl']} | {_n(w['moved_by_classes'])} | "
                     f"{w['committed_rows_of_this_world']} |")
    L += ["", "Defects whose miss price differs:", ""]
    for name, x in a["designs"].items():
        for e in x["defects_whose_exposure_differs"]:
            L.append(f"- `{name}` seed {e['seed']}, `{e['defect_class']}` ({e['basis']}): "
                     f"{e['on_world_json_field']} on the world.json field, "
                     f"{e['on_company_json_field']} on the company.json field "
                     f"({e['company_minus_world_brl']}).")
    L += ["", "Cells whose summed loss moves:", "",
          ("| design | noise | arm | rows | sum on world.json field | on company.json field "
          "| difference |"), "|---|---|---|---|---|---|---|"]
    for name, x in a["designs"].items():
        for c in x["cells_whose_summed_loss_moves"]:
            L.append(f"| `{name}` | {c['noise']} | `{c['arm']}` | {c['rows']} | "
                     f"{c['sum_loss_on_world_json_field']} | {c['sum_loss_on_company_json_field']} "
                     f"| {c['company_minus_world_brl']} |")
    L += ["",
          (f"Registered readings that are the same on both fields: "
          f"{a['registered_readings_kept']} of {a['registered_readings_total']} "
          f"({_n(h for h, v in a['registered_readings'].items() if v['same_reading_on_both_fields'])})."),
          "",
          "Committed rows of the same files that belong to neither design, by pool: "
          + (", ".join(f"`{p}` {n}" for p, n in
                       a["committed_rows_outside_the_two_designs_by_pool"].items()) or "none")
          + ". Their second field cannot be rebuilt by the tree's generator; they are not in "
            "any count above.",
          "",
          "Not checked, from the committed report:",
          ""]
    L += [f"- {t}" for t in a["not_checked"]]
    rd = pkg["readers"]
    L += ["", "## 3. Who reads which field, and what the draft routes", "",
          "| field | file | lines | routed by `01_mechanism.patch` |", "|---|---|---|---|"]
    for label, key in (("world.json", "read_world_json_field"),
                       ("company.json", "read_company_json_field")):
        for x in rd[key]:
            L.append(f"| {label} | `{x['file']}` | {_lines(x['lines'])} | "
                     f"{_yn(x['routed_by_the_mechanism_patch'])} |")
    L += ["",
          (f"The draft routes the frozen CLI and the registered runner. The other "
          f"{len(rd['readers_the_draft_does_not_route'])} readers are post-processing, kernel and "
          "post hoc scripts; each keeps its field and is listed for the owner, not migrated."),
          "",
          "## 4. The options",
          "",
          "No option reprices a committed row. K is the tree as it is.",
          ""]
    for k, x in o.items():
        L.append(f"- **{k}: {x['name']}.** {x['what']}")
    L += ["",
          (f"Measured on scratch copies of the source, on `{m['world']['design']}` seed "
          f"{m['world']['seed']} (clean; emitted world hash equals the committed pool manifest: "
          f"{_yn(m['world']['world_hash_equals_committed_pool_manifest'])}), arms "
          f"{_n(m['arms'])}:"),
          "",
          "| | " + " | ".join(o) + " |", "|---|" + "---|" * len(o)]
    rows = [
        ("edits frozen files", lambda x: _yn(x["edits_frozen_files"])),
        ("committed rows repriced", lambda x: str(x["committed_rows_repriced"])),
        ("entry points agree by default", lambda x: _yn(x["entry_points_agree_by_default"])),
        ("`malha eval` default output byte-identical to the frozen source",
         lambda x: _yn(x["malha_eval_default_output_identical_to_frozen"])),
        ("runner default rows byte-identical to the frozen source",
         lambda x: _yn(x["runner_default_rows_identical_to_frozen"])),
        ("arms where the `malha eval` default is not the committed loss",
         lambda x: _n(x["malha_eval_default_arms_not_equal_to_committed"])),
        ("arms where the runner default is not the committed loss",
         lambda x: _n(x["runner_default_arms_not_equal_to_committed"])),
        ("committed rows a default runner rerun would not reproduce",
         lambda x: str(x["committed_rows_a_default_runner_rerun_would_not_reproduce"])),
        ("committed rows whose stored revenue a default runner rerun would change",
         lambda x: str(x["committed_rows_whose_stored_revenue_a_default_runner_rerun_would_change"])),
        ("the committed rows can be reproduced, by default or by a flag",
         lambda x: _yn(x["a_flag_reproduces_the_committed_rows"])),
        ("draft gate test can be collected", lambda x: _yn(x["draft_gate_test_collects"])),
        ("draft gate tests that fail", lambda x: _n(x["draft_gate_tests_failing"])),
    ]
    for label, fn in rows:
        L.append(f"| {label} | " + " | ".join(fn(x) for x in o.values()) + " |")
    L += ["",
          ("The two row-count lines are the committed report's counts carried to the option "
          "whose runner default leaves the field the rows were priced on; no pool was rerun."),
          "",
          "Loss per arm through each entry point (BRL); committed clean rows: "
          + ", ".join(f"`{arm}` {_lines(v)}" for arm, v in m["committed_clean_loss_brl"].items())
          + ".",
          "",
          "| source | entry point | field asked for | " + " | ".join(f"`{x}`" for x in m["arms"])
          + " | row names its field |", "|---|---|---|" + "---|" * (len(m["arms"]) + 1)]
    for name, v in m["variants"].items():
        for ep in ("malha_eval", "registered_runner"):
            for f, p in v[ep].items():
                L.append(f"| {name} | `{ep}` | {f} | "
                         + " | ".join(p["loss_brl"][x] for x in m["arms"])
                         + f" | {_lines(x for x in p['receita_field_in_rows'] if x != 'None')} |")
    L += ["", "## 5. The migration draft", "",
          f"Under `{DRAFT}/`. None of it is applied to the tree.", "",
          "| file | touches | creates | applies to a copy of the tree | sha256 (first 12) |",
          "|---|---|---|---|---|"]
    for name, p in pkg["patches"].items():
        L.append(f"| `{name}` | {_n(p['paths'])} | {_n(p['creates'])} | "
                 f"{_yn(p['applies_to_a_copy_of_the_tree'])} | `{p['sha256'][:12]}` |")
    L += ["",
          ("`02_*` patches apply on top of `01_mechanism.patch`. "
          f"`{GATE_TEST}` is the gate D124 asks a later registration for: one injected world "
          "priced through every entry point on each field. Its outcome on each scratch copy:"),
          "",
          "| source | can be collected | passed | failed |", "|---|---|---|---|"]
    for name, v in m["variants"].items():
        g = v["draft_gate_test"]
        L.append(f"| {name} | {_yn(g['could_be_collected'])} | {len(g['passed'])} | "
                 f"{_n(g['failed'])} |")
    L += ["",
          ("On the frozen source the test cannot be collected, because the module it imports "
          "does not exist there."),
          "",
          "What each option takes to adopt:",
          ""]
    for k, x in o.items():
        L.append(f"**{k}.**")
        L += [f"{i}. {s}" for i, s in enumerate(x["adoption"], start=1)]
        L.append("")
    L += [("Committed files that hold the current sha256 of a file the draft edits, and would "
          "have to be rebuilt or re-pinned:"), ""]
    for rel, files in pkg["pinned_by"].items():
        L.append(f"- `{rel}` ({len(files)}): {_n(files)}")
    L += ["",
          "The list is found by content hash under "
          + ", ".join(f"`{x}/`" for x in PIN_ROOTS)
          + ". The frozen gate compares against commits, not hashes, and is not in it; "
            "neither is a file that pins by another means."]
    r = pkg["lane_recommendation"]
    L += ["", "## 6. The lane's recommendation", "",
          f"Status: {r['status']}.", "",
          (f"Now: **{r['now']}**. At the next edit of `src/` that the owner authorises for "
          f"another reason: **{r['at_the_next_edit_of_src']}**."), ""]
    L += [f"- {t}" for t in r["why"]]
    L += ["", "Against it:", ""]
    L += [f"- {t}" for t in r["against"]]
    L += ["", "## 7. Recording the decision", "",
          (f"`uv run python {SCRIPT} decision-template` prints the file. A person fills in "
          f"`option`, `decided_by` and `date` and saves it as `{pkg['owner_decision_file']}`. "
          "No script writes it. `check` fails if a patch of the draft is found applied to the "
          "tree without that file, or if the file names a package other than the committed "
          "one."),
          "",
          "## 8. What this does not show",
          "",
          "- Which field the statute means.",
          ("- Anything about a pool other than the two registered designs, or a loss profile "
          "other than `neutral`."),
          ("- The effect of an option on a world other than the one priced in section 4. The "
          "row counts of section 4 are the committed report's; no pool was rerun."),
          ("- That the patches are what an adopted edit should finally look like. They are a "
          "draft, measured on a copy; the full suite was not run on a patched copy."),
          ""]
    return "\n".join(L)


def decision_template(pkg_text: str) -> dict:
    return {"_schema": "malha-revenue-field-owner-decision-file-1",
            "_note": "Written by a person. Not valid until option, decided_by and date are "
                     "filled in.",
            "option": None, "options": sorted(OPTIONS),
            "decided_by": "", "date": "",
            "package_sha256": _sha_bytes(pkg_text.encode()),
            "reasons": ""}


def check_owner_decision(pkg_text: str) -> list[str]:
    bad = []
    path = REPO / OWNER_DECISION
    applied = (REPO / NEW_FILE).exists()
    if not path.exists():
        if applied:
            bad.append(f"{NEW_FILE} exists but there is no {OWNER_DECISION}")
        return bad
    dec = json.loads(path.read_text())
    if dec.get("option") not in OPTIONS:
        bad.append(f"{OWNER_DECISION}: option is not one of {sorted(OPTIONS)}")
    for k in ("decided_by", "date"):
        if not str(dec.get(k) or "").strip():
            bad.append(f"{OWNER_DECISION}: {k} is empty")
    if dec.get("package_sha256") != _sha_bytes(pkg_text.encode()):
        bad.append(f"{OWNER_DECISION}: package_sha256 is not the committed package")
    if applied and dec.get("option") == "K":
        bad.append(f"{NEW_FILE} exists but the owner chose K")
    return bad


def check(recompute: bool = True) -> list[str]:
    pkg_path, doc_path = REPO / PACKAGE, REPO / DOC
    if not pkg_path.exists() or not doc_path.exists():
        return [f"missing {PACKAGE} or {DOC}"]
    text = pkg_path.read_text()
    pkg = json.loads(text)
    bad = []
    if doc_path.read_text() != render(pkg):
        bad.append(f"{DOC} is not render({PACKAGE})")
    for rel, h in pkg["inputs_sha256"].items():
        if not (REPO / rel).exists() or _sha(rel) != h:
            bad.append(f"{rel} changed since the package was built")
    bad += check_owner_decision(text)
    if recompute and not bad and text != _dump(build()):
        bad.append(f"{PACKAGE} is not what the script writes now")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["build", "check", "decision-template"])
    ap.add_argument("--no-recompute", action="store_true",
                    help="with check: only document == render(package), input hashes and "
                         "the owner decision file")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        bad = check(recompute=not a.no_recompute)
        for b in bad:
            print("STALE:", b)
        print("revenue-field-owner-check:", "FAIL" if bad else "ok")
        return 1 if bad else 0
    if a.cmd == "decision-template":
        print(json.dumps(decision_template((REPO / PACKAGE).read_text()), indent=1))
        return 0
    pkg = build()
    for rel, text in ((PACKAGE, _dump(pkg)), (DOC, render(pkg))):
        path = REPO / rel
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text)
        tmp.replace(path)
    print(f"wrote {PACKAGE} and {DOC}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
