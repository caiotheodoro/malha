"""The revenue input of the seed-521 adoption build, traced end to end
(docs/DECISIONS.md, lane `seed521-adoption-rootcause`).

`results/v3x_seed521/ADOPTION.json` has `X1_anchor` false. Earlier entries
(lanes `seed521-adoption-postanchor`, `d110-anchor-contradiction-correction`,
`anchor-revenue-field-rootcause`) traced that to the revenue the adoption
child passes to the scorer, each on the frozen generator's worlds. This module
adds what they left open and holds their artifacts against each other:

  L  the lineage as lines of source: where each revenue field is written,
     where each entry point reads one, and the scorer call it reaches;
  G  the draft generator's worlds of both registered designs (the half no
     earlier entry attributed): which injected entry moves the ledger
     revenue, and which defect's exposure then depends on the field;
  P  the worlds that hold such a defect, run through the adoption child as
     committed and through the correction draft, in all four cells;
  X  every leaf at which ADOPTION.json differs from its registered-input
     reading, put against what P predicts;
  R  the four committed artifacts held against each other, and the committed
     rows of the reached world rescored on each field;
  C  a correction draft for `scripts/v3x_adoption.py`, generated and checked
     on a scratch copy, NOT applied: the script is hashed by its protocol.

Nothing under src/ is written. `scripts/v3x_adoption.py` and every committed
artifact are read, never edited. No agent or API is called, no committed row
is rewritten, no reported number changes. Seeds 601-660 and 701-730 are
rebuilt in scratch as a design check and deleted (D056); nothing is adopted.

  uv run python scripts/v3x_adoption_lineage.py build [--check]
  uv run python scripts/v3x_adoption_lineage.py patch      # print the draft patch
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "v3x_seed521" / "ADOPTION_LINEAGE.json"
NOTE = ROOT / "docs" / "V3X_SEED521_LINEAGE.md"
DRAFT = ROOT / "migration" / "adoption_revenue_draft"
PATCH = DRAFT / "v3x_adoption.patch"
LANE = "seed521-adoption-rootcause"
DECISION = "D144"            # the lane's number; the integration may renumber
D = Decimal
ADOPTION = "results/v3x_seed521/ADOPTION.json"
POSTANCHOR = "results/v3x_seed521/ADOPTION_POSTANCHOR.json"
ANCHOR = "results/v3x_seed521/ANCHOR_CAUSE.json"
FIELD = "results/v22_revenue_field/revenue_field.json"
PROTOCOL = "results/v3x_seed521/ADOPTION_PROTOCOL.json"
SCRIPT = "scripts/v3x_adoption.py"
ROW_FILES = ("results/v22/episodes_v22.jsonl", "results/v22/episodes_frontier.jsonl")
GENS = ("frozen_generator_worlds", "draft_generator_worlds")
HASHED = ["scripts/v3x_adoption_lineage.py", SCRIPT, "scripts/v3x_adoption_postanchor.py",
          "scripts/v3x_adoption_anchor.py", "scripts/posthoc_revenue_field.py",
          "scripts/run_v2_ablation.py", "migration/gen3_draft/src.patch",
          ADOPTION, POSTANCHOR, ANCHOR, FIELD, PROTOCOL, *ROW_FILES,
          "results/v22/design/confirmatory_601_660.json",
          "results/v22/design/subtle_701_730.json",
          "src/malha/cli.py", "src/malha/forge/generator.py", "src/malha/forge/economy.py",
          "src/malha/forge/ledger.py", "src/malha/eval/loss.py", "src/malha/eval/scorer.py"]

# The one line of the adoption child the draft replaces, and its replacement:
# the expression of scripts/run_v2_ablation.py::_world_ctx on the child's names.
LANE_LINE = ('    receita = Decimal(str(truth.get("receita_bruta_periodo", '
             'truth.get("receita_bruta", "0"))))\n')
DRAFT_LINE = '    receita = Decimal(man["truth_fields"]["receita_bruta"])\n'

# L. Each hop: (id, file, text that must occur exactly once in the file, what it is).
HOPS = [
    ("S1", "src/malha/forge/economy.py", '"receita_bruta": sum(monthly_sales, D(0)),',
     "the simulated monthly sales are summed (before any injection)"),
    ("S2", "src/malha/forge/generator.py",
     '"receita_bruta": str(world["stats"]["receita_bruta"]),',
     "that sum is written to world.json truth_fields.receita_bruta"),
    ("S3", "scripts/run_v2_ablation.py",
     'receita = Decimal(manifest["truth_fields"]["receita_bruta"])',
     "the registered runner's _world_ctx reads it"),
    ("L1", "src/malha/forge/ledger.py", '"receita": receita,',
     "the net credit on the revenue accounts of the ledger is derived"),
    ("L2", "src/malha/forge/generator.py",
     '"company": {**vars(profile), "receita_bruta_periodo": str(derived["receita"])},',
     "written to the company record when the world is built"),
    ("L3", "src/malha/forge/generator.py",
     'world["company"]["receita_bruta_periodo"] = str(d["receita"])',
     "and written again from the ledger after injection (truth/company.json)"),
    ("L4", SCRIPT, LANE_LINE.strip(), "the adoption child reads it"),
    ("L5", "src/malha/cli.py",
     ('receita = Decimal(str(truth.get("receita_bruta_periodo", '
     'truth.get("receita_bruta", "0"))))'), "`malha eval` reads it"),
]
# The calls through which a revenue reaches the frozen loss, by file.
SINKS = {"scripts/run_v2_ablation.py": ("score",), SCRIPT: ("score",),
         "src/malha/cli.py": ("evaluate_world", "run_arms")}


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def _json(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def _leaves(a, b, at: str = "") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        return [p for k in sorted(set(a) | set(b)) for p in (
            _leaves(a[k], b[k], f"{at}.{k}" if at else k) if k in a and k in b
            else [f"{at}.{k}" if at else k])]
    return [] if a == b else [at]


def _at(doc, path: str):
    for k in path.split("."):
        doc = doc[k]
    return doc


# --------------------------------------------------------------------------
# L. the lineage, as lines
# --------------------------------------------------------------------------
def child_source(script_text: str) -> tuple[str, int]:
    """The `_CHILD` string of an adoption script and the line it starts on."""
    for node in ast.parse(script_text).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "_CHILD" for t in node.targets):
            return ast.literal_eval(node.value), node.lineno
    raise SystemExit("no _CHILD assignment found")


def _calls(source: str, names: tuple, offset: int = 0) -> list[dict]:
    out = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in names:
            out.append({"line": node.lineno + offset, "call": node.func.id,
                        "arguments": [ast.unparse(x) for x in node.args]})
    return sorted(out, key=lambda c: c["line"])


def lineage() -> dict:
    hops = []
    for hid, rel, text, what in HOPS:
        lines = (ROOT / rel).read_text().splitlines()
        at = [i + 1 for i, ln in enumerate(lines) if text in ln]
        hops.append({"hop": hid, "file": rel, "lines": at, "found_exactly_once": len(at) == 1,
                     "text": text, "what": what})
    sinks = {}
    for rel, names in SINKS.items():
        text = (ROOT / rel).read_text()
        if rel == SCRIPT:
            src, line0 = child_source(text)
            sinks[rel] = _calls(src, names, line0 - 1)
        else:
            sinks[rel] = _calls(text, names)
    return {"hops": hops, "every_hop_found_exactly_once":
            all(h["found_exactly_once"] for h in hops),
            "calls_that_take_the_revenue_to_the_loss": sinks,
            "chain_of_the_registered_rows": ["S1", "S2", "S3"],
            "chain_of_the_adoption_build_and_of_malha_eval":
                {"adoption_build": ["L1", "L2", "L3", "L4"], "malha_eval": ["L1", "L2", "L3", "L5"]}}


# --------------------------------------------------------------------------
# C. the correction draft (generated; never applied here)
# --------------------------------------------------------------------------
def patched_script_text() -> str:
    text = (ROOT / SCRIPT).read_text()
    if text.count(LANE_LINE) != 1:
        raise SystemExit(f"{SCRIPT} no longer has the line the draft replaces exactly once")
    return text.replace(LANE_LINE, DRAFT_LINE)


def patch_text() -> str:
    old = (ROOT / SCRIPT).read_text().splitlines(keepends=True)
    new = patched_script_text().splitlines(keepends=True)
    return "".join(difflib.unified_diff(old, new, f"a/{SCRIPT}", f"b/{SCRIPT}", n=3))


def correction(td: Path) -> dict:
    pa = _load("v3x_adoption_postanchor")
    (td / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / SCRIPT, td / SCRIPT)
    (td / "draft.patch").write_text(patch_text())
    r = subprocess.run(["git", "apply", "--whitespace=nowarn", "-p1", "draft.patch"], cwd=td,
                       capture_output=True, check=False)
    applied = r.returncode == 0 and (td / SCRIPT).read_text() == patched_script_text()
    draft_child, _ = child_source(patched_script_text())
    # the child ADOPTION_POSTANCHOR.json was built with, minus its second (lane) view
    measured = pa.registered_child()
    for extra in pa._REGISTERED_LINES.splitlines(keepends=True) + \
            pa._SCORE_BOTH.splitlines(keepends=True):
        if extra not in (DRAFT_LINE, pa._SCORE_LINE):
            assert measured.count(extra) == 1, extra
            measured = measured.replace(extra, "")
    post, proto = _json(POSTANCHOR), _json(PROTOCOL)
    sha_new = hashlib.sha256(patched_script_text().encode()).hexdigest()
    return {
        "file": PATCH.relative_to(ROOT).as_posix(),
        "status": "draft; generated; not applied",
        "replaces": LANE_LINE.strip(), "with": DRAFT_LINE.strip(),
        "lines_changed": sum(1 for ln in patch_text().splitlines()
                             if ln.startswith("+") and not ln.startswith("+++")),
        "applies_to_a_scratch_copy": applied,
        "applied_in_this_tree": _sha(SCRIPT) != proto["sha256"][SCRIPT],
        "script_sha256": {"hashed_by_the_adoption_protocol": proto["sha256"][SCRIPT],
                          "in_this_tree": _sha(SCRIPT), "with_the_draft_applied": sha_new},
        "the_draft_changes_a_file_the_protocol_hashes": sha_new != proto["sha256"][SCRIPT],
        "draft_child_sha256": hashlib.sha256(draft_child.encode()).hexdigest(),
        "draft_child_is_the_child_ADOPTION_POSTANCHOR_was_built_with_minus_its_lane_view":
            draft_child == measured,
        "child_sha256_recorded_in_ADOPTION_POSTANCHOR": post["revenue_input"]["child_source_sha256"],
        "that_child_is_the_one_this_tree_derives":
            hashlib.sha256(pa.registered_child().encode()).hexdigest()
            == post["revenue_input"]["child_source_sha256"]["registered"],
        "what_a_build_of_the_draft_is_expected_to_return": {
            "status": "expected from the equality above; not built",
            "source": POSTANCHOR,
            "retroactive_readings": post["retroactive_readings"],
            "decision_by_rule": post["decision_by_rule"]},
        "what_applying_it_requires": [
            ("a dated entry of the owner naming scripts/v3x_adoption.py as the hashed file that "
            "changes (D123, reason 1)"),
            ("a new protocol file committed before the rebuild that states the first outcome and "
            "the registered-input reading were both known (D123, reason 2)"),
            ("the rebuilt artifact under a new name; results/v3x_seed521/ADOPTION.json stays the "
            "artifact of record of the first protocol")],
        "options": {
            "K_keep": "the tree as it is: the artifact of record keeps X1 false, "
                      "ADOPTION_POSTANCHOR.json is the reading with the registered input",
            "P_patch": "apply the draft under the three requirements above; by the equality "
                       "above the rebuild is expected to restate ADOPTION_POSTANCHOR.json"},
        "lane_recommendation": "K_keep (a recommendation, not a decision): P_patch is expected "
                               "to add no reading and cannot be a blind build",
    }


# --------------------------------------------------------------------------
# children
# --------------------------------------------------------------------------
_FIELDS_CHILD = r'''
import importlib.util, json, sys
from pathlib import Path
src, script, specs = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
import malha
assert Path(malha.__file__).resolve().is_relative_to(Path(src).resolve()), malha.__file__
spec = importlib.util.spec_from_file_location("prf", script)
prf = importlib.util.module_from_spec(spec); sys.modules["prf"] = prf
spec.loader.exec_module(prf)
out = []
for s in specs:
    w = prf.measure_world(s)
    w["S"], w["L"] = str(w["S"]), str(w["L"])
    w["defects"] = [{"defect_class": d["defect_class"], "num_lcto": d["params"].get("num_lcto"),
                     "doc_id": d["params"].get("doc_id")} for d in w["defects"]]
    out.append(w)
print(json.dumps(out))
'''

_MATCH_CHILD = r'''
import json, sys
from decimal import Decimal
from pathlib import Path
src, root, seeds, arms = sys.argv[1], Path(sys.argv[2]), json.loads(sys.argv[3]), \
    json.loads(sys.argv[4])
import malha
assert Path(malha.__file__).resolve().is_relative_to(Path(src).resolve()), malha.__file__
from malha.eval.arms import run_arm
from malha.eval.scorer import score
out = {}
for seed in seeds:
    d = root / f"seed{seed}"
    defects = json.loads((d / "defects.json").read_text())
    out[seed] = {}
    for arm in arms:
        fs = [f.model_dump() for f in run_arm(arm, d).findings]
        out[seed][arm] = score(defects, fs, Decimal("1"), "neutral")["matched_defects"]
print(json.dumps(out))
'''


def _run(src: Path, code: str, *args: str):
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-c", code, str(src), *args], env=env,
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"child ({src}) failed:\n{r.stderr[-3000:]}")
    return json.loads(r.stdout)


# --------------------------------------------------------------------------
# G. both generators, both designs: the two fields, attributed
# --------------------------------------------------------------------------
def measure_fields(trees: dict) -> dict:
    prf = _load("posthoc_revenue_field")
    ad = _load("v3x_adoption")
    out = {}
    for name, specs in prf._designs().items():
        lo, hi = ad.SPENT[name]
        assert all(lo <= s["seed"] <= hi for s in specs), name   # no seed outside a spent range
        out[name] = {g: _run(trees[g], _FIELDS_CHILD, str(ROOT / "scripts/posthoc_revenue_field.py"),
                             json.dumps(specs)) for g in GENS}
    return out


def fields_part(worlds: dict) -> dict:
    prf = _load("posthoc_revenue_field")
    post, d124 = _json(POSTANCHOR), _json(FIELD)
    out = {}
    for name, by_gen in worlds.items():
        typed = {g: [{**w, "S": D(w["S"]), "L": D(w["L"])} for w in ws]
                 for g, ws in by_gen.items()}
        per = {}
        for g, ws in typed.items():
            a = prf.part_fields({name: ws})[name]
            b = prf.part_exposure({name: ws})[name]
            rec = post["revenue_input"]["by_design"][name][g]
            rev = {str(r["seed"]): {"lane": r["company_json_receita_bruta_periodo"],
                                    "registered": r["world_json_truth_fields_receita_bruta"]}
                   for r in a["differing_worlds"]}
            per[g] = {
                "fields": a, "exposure": b,
                "seeds_where_the_fields_differ": sorted(int(s) for s in rev),
                "seeds_and_revenues_equal_those_recorded_in_ADOPTION_POSTANCHOR":
                    rev == rec["revenue_by_seed_where_they_differ"]
                    and sorted(int(s) for s in rev) == rec["seeds_whose_two_revenue_fields_differ"],
                "every_difference_is_the_sum_of_attributed_entries":
                    a["differing_worlds_whose_difference_equals_the_moved_entries"]
                    == a["worlds_where_the_fields_differ"]
                    and "unattributed" not in a["differing_worlds_by_class_that_moved_revenue"],
                "seeds_with_a_defect_whose_exposure_depends_on_the_field": sorted(
                    {h["seed"] for h in b["defects_whose_exposure_differs_between_the_fields"]}),
                "worlds_recorded_in_ADOPTION_POSTANCHOR_as_having_an_input_dependent_arm_loss":
                    sorted(int(s) for s in rec["arm_losses_that_depend_on_the_input"]),
            }
        f, dr = per[GENS[0]], per[GENS[1]]
        fz = {w["seed"]: w for w in typed[GENS[0]]}
        dz = {w["seed"]: w for w in typed[GENS[1]]}
        only = sorted(set(f["seeds_where_the_fields_differ"]) ^ set(dr["seeds_where_the_fields_differ"]))
        out[name] = {
            **per,
            "frozen_side_equals_the_committed_D124_report":
                f["fields"] == d124["A_fields"][name] and f["exposure"] == d124["B_exposure"][name],
            "worlds_whose_world_json_field_is_the_same_under_both_generators":
                sum(fz[s]["S"] == dz[s]["S"] for s in fz),
            "worlds_whose_company_json_field_is_the_same_under_both_generators":
                sum(fz[s]["L"] == dz[s]["L"] for s in fz),
            "worlds": len(fz),
            "seeds_where_the_fields_differ_under_one_generator_only": [
                {"seed": s, **{g: {"fields_differ": z[s]["S"] != z[s]["L"],
                                   "ledger_entries_that_moved_the_revenue_accounts": z[s]["moves"],
                                   "injected": z[s]["defects"]}
                               for g, z in ((GENS[0], fz), (GENS[1], dz))}} for s in only],
        }
    return out


# --------------------------------------------------------------------------
# P. the reached worlds through the adoption child, as committed and as drafted
# --------------------------------------------------------------------------
def reached(fields: dict) -> dict[str, list[int]]:
    return {n: sorted({s for g in GENS
                       for s in p[g]["seeds_with_a_defect_whose_exposure_depends_on_the_field"]})
            for n, p in fields.items()}


def measure_cells(trees: dict, seeds: dict, td: Path) -> dict:
    """Each reached seed, built by each generator and read by each engine,
    through the adoption child as committed and with the draft line."""
    ad = _load("v3x_adoption")
    children = {"committed_child": child_source((ROOT / SCRIPT).read_text())[0],
                "draft_child": child_source(patched_script_text())[0]}
    assert children["committed_child"] == ad._CHILD
    out = {}
    for name, ss in seeds.items():
        if not ss:
            continue
        rows = {r["seed"]: r for r in ad.d084._design_rows(name)}
        jobs = json.dumps([[s, rows[s]["defect_classes"], ad.POOLS[name][1]] for s in ss])
        arms = json.dumps(ad.ARMS)
        out[name] = {}
        for g in GENS:
            wd = str(td / name / g)
            _run(trees[g], children["committed_child"], "build", wd, jobs, arms)
            out[name][g] = {
                ("frozen_engine" if eng == GENS[0] else "draft_engine"): {
                    **{label: _run(trees[eng], code, "score", wd, jobs, arms)["rows"]
                       for label, code in children.items()},
                    "matched": _run(trees[eng], _MATCH_CHILD, wd, json.dumps(ss), arms)}
                for eng in GENS}
    return out


def cells_part(raw: dict, fields: dict) -> dict:
    ad = _load("v3x_adoption")
    post = _json(POSTANCHOR)
    out, ok_pred, ok_rec, n = {}, 0, 0, 0
    for name, by_gen in raw.items():
        out[name] = {}
        for g, cell in by_gen.items():
            hits = fields[name][g]["exposure"]["defects_whose_exposure_differs_between_the_fields"]
            rec = post["revenue_input"]["by_design"][name][g]["arm_losses_that_depend_on_the_input"]
            worlds = {}
            for eng, c in cell.items():
                for lane_row, draft_row in zip(c["committed_child"], c["draft_child"]):
                    seed = lane_row["seed"]
                    world_hits = [h for h in hits if h["seed"] == seed]
                    w = worlds.setdefault(str(seed), {
                        "defects_whose_exposure_depends_on_the_field": world_hits, "arms": {}})
                    for arm in ad.ARMS:
                        la, dr = lane_row["arms"][arm], draft_row["arms"][arm]
                        missed = any(i not in c["matched"][str(seed)][arm]
                                     for i in _hit_indexes(world_hits, fields[name][g], seed))
                        predicted = sum((D(h["company_minus_world_brl"]) for h in world_hits),
                                        D(0)) if missed else D(0)
                        observed = D(la["loss"]) - D(dr["loss"])
                        r = rec.get(str(seed), {}).get(arm, {}).get(eng)
                        as_recorded = (r == {"lane_input": la["loss"], "registered_input": dr["loss"]}
                                       if r else observed == 0)
                        n += 1
                        ok_pred += observed == predicted
                        ok_rec += as_recorded
                        w["arms"].setdefault(arm, {})[eng] = {
                            "loss_committed_child": la["loss"], "loss_draft_child": dr["loss"],
                            "committed_minus_draft_brl": str(observed),
                            "arm_misses_such_a_defect": missed,
                            "predicted_brl": str(predicted),
                            "counts_equal": all(la[k] == dr[k] for k in ("tp", "fp", "fn")),
                            "equals_the_two_inputs_recorded_in_ADOPTION_POSTANCHOR": as_recorded}
            out[name][g] = worlds
    return {"worlds": out, "world_arm_engine_cells": n,
            "cells_where_the_difference_is_the_predicted_one": ok_pred,
            "cells_that_agree_with_ADOPTION_POSTANCHOR": ok_rec}


def _hit_indexes(world_hits: list, fpart: dict, seed: int) -> list[int]:
    """Positions, in the world's defect list, of the defects whose exposure
    depends on the field (the list order is the one the scorer indexes)."""
    classes = next((r["defect_classes_in_the_world"] for r in fpart["fields"]["differing_worlds"]
                    if r["seed"] == seed), [])
    want = [h["defect_class"] for h in world_hits]
    return [i for i, c in enumerate(classes) if c in want]


# --------------------------------------------------------------------------
# X. ADOPTION.json against its registered-input reading, leaf by leaf
# --------------------------------------------------------------------------
BLOCKS = ("registered_pool_designs", "committed_rows_census", "evidence",
          "retroactive_readings", "preconditions", "decision_by_rule")


def leaves_part(cells: dict) -> dict:
    ad = _load("v3x_adoption")
    adopt, post = _json(ADOPTION), _json(POSTANCHOR)
    a, b = {k: adopt[k] for k in BLOCKS}, {k: post[k] for k in BLOCKS}
    paths = _leaves(a, b)
    delta = {}                                    # (design, generator, arm, engine) -> BRL
    for name, by_gen in cells["worlds"].items():
        for g, worlds in by_gen.items():
            for w in worlds.values():
                for arm, by_eng in w["arms"].items():
                    for eng, c in by_eng.items():
                        k = (name, g, arm, eng)
                        delta[k] = delta.get(k, D(0)) + D(c["committed_minus_draft_brl"])
    flipped = ad.decide(adopt["evidence"], {**adopt["retroactive_readings"], "X1_anchor": True},
                        adopt["preconditions"])
    rows, kinds = [], {}
    for p in paths:
        parts = p.split(".")
        va, vb = _at(a, p), _at(b, p)
        kind, explained = "other", False
        if parts[0] == "registered_pool_designs" and parts[-1].startswith("loss_brl_"):
            kind = "summed loss of an arm"
            eng = parts[-1].removeprefix("loss_brl_")
            explained = D(va) - D(vb) == delta.get((parts[1], parts[2], parts[4], eng))
        elif "committed_rows_reproduced_by_the_frozen_engine" in parts and parts[-1] == "reproduced":
            kind = "anchor count"
            arms = ad.ARMS if parts[-2] == "all" else [parts[-2]]
            explained = vb - va == sum(
                delta.get((parts[1], GENS[0], arm, "frozen_engine"), D(0)) != 0 for arm in arms)
        elif p == "retroactive_readings.X1_anchor":
            kind, explained = "X1", va is False and vb is True
        elif p == "decision_by_rule.retroactive_use.on_evidence":
            kind = "ground of the rejection"
            explained = flipped == post["decision_by_rule"]
        kinds[kind] = kinds.get(kind, 0) + 1
        rows.append({"path": p, "in_ADOPTION": va, "with_the_registered_input": vb,
                     "kind": kind, "explained": explained})
    return {"blocks_compared": list(BLOCKS), "leaves_that_differ": len(rows),
            "by_kind": dict(sorted(kinds.items())),
            "leaves_explained": sum(r["explained"] for r in rows),
            "leaves_not_explained": [r["path"] for r in rows if not r["explained"]],
            "leaves_equal_those_ADOPTION_POSTANCHOR_lists": sorted(paths) == sorted(
                post["against_the_committed_artifact"]["registered_input_against_committed"]
                ["paths_that_differ"]),
            "leaves": rows,
            "rule_on_ADOPTION_readings_with_only_X1_flipped_is_the_registered_verdict":
                flipped == post["decision_by_rule"]}


# --------------------------------------------------------------------------
# R. the committed artifacts against each other; the committed rows
# --------------------------------------------------------------------------
def rows_part(fields: dict) -> dict:
    from malha.eval.scorer import score
    prf = _load("posthoc_revenue_field")
    d124 = _json(FIELD)
    out = {}
    for name, p in fields.items():
        pool = prf.DESIGNS[name][0]
        f = p[GENS[0]]
        rev = {r["seed"]: D(r["company_json_receita_bruta_periodo"])
               for r in f["fields"]["differing_worlds"]}
        hit = set(f["seeds_with_a_defect_whose_exposure_depends_on_the_field"])
        rows = [r for r in prf._rows() if r.get("pool") == pool]
        moved, by_kind = [], {}
        for r in rows:
            if r["seed"] not in rev:
                continue
            on_l = score(r["defects"], r["findings"], rev[r["seed"]], "neutral")["expected_loss_brl"]
            on_s = score(r["defects"], r["findings"], D(r["receita_bruta"]), "neutral")["expected_loss_brl"]
            k = by_kind.setdefault(r.get("arm_kind") or "unknown", {"rows": 0, "rows_that_move": 0})
            k["rows"] += 1
            if D(on_l) != D(on_s):
                k["rows_that_move"] += 1
                moved.append({"file": r["_file"], "seed": r["seed"], "noise": r.get("noise"),
                              "arm": r["arm"], "episode": r.get("episode"),
                              "stored_loss_brl": r["neutral_loss"], "on_company_json_field": on_l,
                              "company_minus_world_brl": str(D(on_l) - D(on_s))})
        key = ("file", "seed", "noise", "arm", "episode")
        rec = d124["C_committed_rows"][name]
        out[name] = {
            "pool": pool, "committed_rows": len(rows),
            "rows_of_worlds_where_the_fields_differ": sum(r["seed"] in rev for r in rows),
            "rows_of_worlds_with_a_defect_whose_exposure_depends_on_the_field":
                sum(r["seed"] in hit for r in rows),
            "of_the_rows_of_differing_worlds_by_arm_kind": dict(sorted(by_kind.items())),
            "rows_that_move": len(moved), "moved_rows": moved,
            "every_moved_row_is_in_a_world_with_such_a_defect": all(m["seed"] in hit for m in moved),
            "every_moved_row_stores_the_loss_on_the_world_json_field": all(
                D(m["stored_loss_brl"]) + D(m["company_minus_world_brl"])
                == D(m["on_company_json_field"]) for m in moved),
            "moved_rows_equal_those_of_the_committed_D124_report":
                sorted(tuple(m[k] for k in key) for m in moved)
                == sorted(tuple(m[k] for k in key) for m in rec["moved_rows"])
                and len(rows) == rec["committed_rows"],
        }
    return out


def reconcile(fields: dict) -> dict:
    adopt, post, anchor, d124 = (_json(p) for p in (ADOPTION, POSTANCHOR, ANCHOR, FIELD))
    lane = post["against_the_committed_artifact"]["lane_input_view_of_this_build"]
    checks = {}
    for name in fields:
        seeds = fields[name][GENS[0]]["seeds_where_the_fields_differ"]
        an, e = anchor["registered_pool_designs"][name], d124["E_adoption_anchor"]["designs"][name]
        pa_rows = post["revenue_input"]["by_design"][name][GENS[0]]
        unrep = adopt["registered_pool_designs"][name][GENS[0]][
            "committed_rows_reproduced_by_the_frozen_engine"]["all"]
        moved = sorted((int(s), arm) for s, arms in
                       pa_rows["arm_losses_that_depend_on_the_input"].items()
                       for arm, engs in arms.items() if "frozen_engine" in engs)
        checks[name] = {
            "seeds_where_the_fields_differ_are_the_same_in_four_places":
                seeds == pa_rows["seeds_whose_two_revenue_fields_differ"]
                == an["seeds_where_the_two_fields_differ"]
                == sorted(r["seed"] for r in d124["A_fields"][name]["differing_worlds"]),
            "rows_ADOPTION_does_not_reproduce_are_the_rows_the_field_moves_in_three_places":
                unrep["committed_clean_rows"] - unrep["reproduced"]
                == len(an["rows_not_reproduced"]["as_built"]) == e["not_reproduced_in_that_file"]
                == len(moved)
                and sorted((r["seed"], r["arm"]) for r in an["rows_not_reproduced"]["as_built"])
                == sorted((r["seed"], r["arm"]) for r in e["those_rows"]) == moved,
            "with_the_registered_field_every_committed_clean_row_is_reproduced_in_two_places":
                an["rows_not_reproduced"]["registered"] == []
                and all(v["committed_clean_rows"] == v["reproduced"] for v in post[
                    "registered_pool_designs"][name][GENS[0]][
                    "committed_rows_reproduced_by_the_frozen_engine"].values()),
        }
    x = ("X2_committed_floor_rows_would_change", "X3_agent_rows_fed_by_the_frozen_engine")
    return {
        "by_design": checks,
        "all_hold": all(v for c in checks.values() for v in c.values()),
        "the_rejection_does_not_depend_on_the_field": {
            "readings": {k: {"in_ADOPTION": adopt["retroactive_readings"][k],
                             "with_the_registered_input": post["retroactive_readings"][k],
                             "lane_input_view_of_the_second_build": lane["retroactive_readings"][k]}
                         for k in x},
            "X2_and_X3_equal_under_both_inputs": all(
                adopt["retroactive_readings"][k] == post["retroactive_readings"][k]
                == lane["retroactive_readings"][k] for k in x),
            "census_equal_under_both_inputs":
                adopt["committed_rows_census"] == post["committed_rows_census"],
            "design_readings_equal_under_both_inputs": adopt["evidence"] == post["evidence"],
            "verdicts": {k: {"in_ADOPTION": adopt["decision_by_rule"][k]["verdict"],
                             "with_the_registered_input": post["decision_by_rule"][k]["verdict"]}
                         for k in adopt["decision_by_rule"]},
            "ground_on_evidence": {
                "in_ADOPTION": adopt["decision_by_rule"]["retroactive_use"]["on_evidence"],
                "with_the_registered_input":
                    post["decision_by_rule"]["retroactive_use"]["on_evidence"]},
        },
    }


# --------------------------------------------------------------------------
# the artifact
# --------------------------------------------------------------------------
def build_artifact() -> dict:
    ad = _load("v3x_adoption")
    ad.SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-lineage-", dir=ad.SCRATCH) as tmp:
        td = Path(tmp)
        trees = {GENS[0]: ROOT / "src", GENS[1]: ad.rep.patched_tree(td / "patched")}
        fields = fields_part(measure_fields(trees))
        seeds = reached(fields)
        cells = cells_part(measure_cells(trees, seeds, td / "worlds"), fields)
        draft = correction(td / "draft")
    leaves, rec, rows = leaves_part(cells), reconcile(fields), rows_part(fields)
    closed = {
        "C1_every_hop_of_the_lineage_is_one_line_of_this_tree":
            lineage()["every_hop_found_exactly_once"],
        "C2_frozen_side_is_the_committed_D124_report":
            all(p["frozen_side_equals_the_committed_D124_report"] for p in fields.values()),
        "C3_draft_side_is_what_ADOPTION_POSTANCHOR_recorded_and_is_attributed":
            all(p[GENS[1]]["seeds_and_revenues_equal_those_recorded_in_ADOPTION_POSTANCHOR"]
                and p[GENS[1]]["every_difference_is_the_sum_of_attributed_entries"]
                and p[GENS[1]]["seeds_with_a_defect_whose_exposure_depends_on_the_field"]
                == p[GENS[1]]["worlds_recorded_in_ADOPTION_POSTANCHOR_as_having_an_input_dependent_arm_loss"]
                for p in fields.values()),
        "C4_every_cell_of_the_reached_worlds_is_predicted_and_agrees_with_ADOPTION_POSTANCHOR":
            cells["world_arm_engine_cells"] > 0
            and cells["world_arm_engine_cells"] == cells["cells_where_the_difference_is_the_predicted_one"]
            == cells["cells_that_agree_with_ADOPTION_POSTANCHOR"],
        "C5_every_leaf_that_differs_is_explained":
            leaves["leaves_that_differ"] > 0 and not leaves["leaves_not_explained"]
            and leaves["leaves_equal_those_ADOPTION_POSTANCHOR_lists"],
        "C6_the_committed_artifacts_agree": rec["all_hold"] and all(
            r["moved_rows_equal_those_of_the_committed_D124_report"] for r in rows.values()),
        "C7_the_draft_is_the_measured_child_and_is_not_applied":
            draft["applies_to_a_scratch_copy"] and not draft["applied_in_this_tree"]
            and draft["draft_child_is_the_child_ADOPTION_POSTANCHOR_was_built_with_minus_its_lane_view"]
            and draft["that_child_is_the_one_this_tree_derives"],
    }
    adopt = _json(ADOPTION)
    return {
        "_schema": "malha-v3x-seed521-adoption-lineage/1",
        "_note": ("Exploratory, post hoc, made after ADOPTION.json, ADOPTION_POSTANCHOR.json, "
                  "ANCHOR_CAUSE.json and the D124 report were read. Worlds of the two "
                  "registered designs are rebuilt in scratch and deleted; this is a design "
                  "check on spent seeds and confers nothing on 601-660 or 701-730 (D056). No "
                  "file is adopted, no committed row or artifact is rewritten, and the "
                  "correction draft is not applied."),
        "lane": LANE, "decision": DECISION, "loss_profile": "neutral", "scan_noise": "clean",
        "closure": {"checks": closed, "all_hold": all(closed.values())},
        "L_lineage": lineage(),
        "G_fields_by_generator": fields,
        "P_reached_worlds_through_the_adoption_child": {"seeds": seeds, **cells},
        "X_leaves_of_ADOPTION_against_the_registered_input": leaves,
        "R_committed_artifacts": {**rec, "committed_rows": rows},
        "C_correction_draft": draft,
        "artifact_of_record": {
            "file": ADOPTION, "rebuilt_here": False,
            "retroactive_readings": adopt["retroactive_readings"],
            "decision_by_rule": adopt["decision_by_rule"]},
        "adopted_here": [],
        "not_measured_here": [
            "mild_scan and noisy_scan worlds of either generator",
            "any agent arm, any loss profile other than neutral",
            "a build of the correction draft over the whole designs (expected, not built)",
            ("the legacy pool 501-530, seed 521 included: its generator version is not this "
            "tree's, so its second revenue field cannot be rebuilt here (D124)"),
            "which revenue field the statute means (the owner's question, D136)"],
        "sha256": {p: _sha(p) for p in HASHED},
    }


def _n(xs) -> str:
    return ", ".join(str(x) for x in xs) if xs else "none"


def render(doc: dict) -> str:
    L, G, P = doc["L_lineage"], doc["G_fields_by_generator"], \
        doc["P_reached_worlds_through_the_adoption_child"]
    X, R, C = doc["X_leaves_of_ADOPTION_against_the_registered_input"], \
        doc["R_committed_artifacts"], doc["C_correction_draft"]
    o = ["# The revenue input of the seed-521 adoption build, end to end", "",
         (f"Generated by `scripts/v3x_adoption_lineage.py build` from "
         f"`{OUT.relative_to(ROOT).as_posix()}` ({doc['decision']}, lane `{doc['lane']}`). "
         "Do not edit: `make seed521-lineage-check` compares it with the artifact."), "",
         doc["_note"], "",
         "## 1. Closure", "",
         "| check | holds |", "|---|---|"]
    o += [f"| `{k}` | {'yes' if v else '**no**'} |" for k, v in doc["closure"]["checks"].items()]
    o += ["", "## 2. Lineage (L)", "", "| hop | file | line | what |", "|---|---|---|---|"]
    o += [f"| {h['hop']} | `{h['file']}` | {_n(h['lines'])} | {h['what']} |" for h in L["hops"]]
    o += ["", (f"Registered rows: {' -> '.join(L['chain_of_the_registered_rows'])}. "
          f"Adoption build: {' -> '.join(L['chain_of_the_adoption_build_and_of_malha_eval']['adoption_build'])}. "
          f"`malha eval`: {' -> '.join(L['chain_of_the_adoption_build_and_of_malha_eval']['malha_eval'])}."),
          "", "Calls through which the revenue reaches the frozen loss:", ""]
    for rel, calls in L["calls_that_take_the_revenue_to_the_loss"].items():
        o += [f"- `{rel}`: " + "; ".join(
            f"line {c['line']} `{c['call']}({', '.join(c['arguments'])})`" for c in calls)]
    o += ["", "## 3. The two fields under each generator (G)", "",
          ("| design | generator | worlds | fields differ (seeds) | moved by class | "
          "exposure depends on the field (seed, class, BRL) |"), "|---|---|---|---|---|---|"]
    for name, p in G.items():
        for g in GENS:
            hits = p[g]["exposure"]["defects_whose_exposure_differs_between_the_fields"]
            o += [f"| {name} | {g.split('_')[0]} | {p[g]['fields']['worlds']} | "
                  f"{_n(p[g]['seeds_where_the_fields_differ'])} | "
                  + _n(f"{k}: {v}" for k, v in p[g]['fields'][
                      'differing_worlds_by_class_that_moved_revenue'].items()) + " | "
                  + _n(f"{h['seed']}, {h['defect_class']}, {h['company_minus_world_brl']}"
                       for h in hits) + " |"]
    for name, p in G.items():
        o += ["", f"{name}: the `world.json` field is the same under both generators in "
              f"{p['worlds_whose_world_json_field_is_the_same_under_both_generators']} of "
              f"{p['worlds']} worlds, the `truth/company.json` field in "
              f"{p['worlds_whose_company_json_field_is_the_same_under_both_generators']}. "
              "Seeds where the fields differ under one generator only: "
              + _n(r["seed"] for r in p["seeds_where_the_fields_differ_under_one_generator_only"])
              + "."]
        for r in p["seeds_where_the_fields_differ_under_one_generator_only"]:
            for g in GENS:
                mv = r[g]["ledger_entries_that_moved_the_revenue_accounts"]
                o += [f"  - seed {r['seed']}, {g.split('_')[0]}: " + (_n(
                    f"{m['defect_class']} on {m['doc_id'] or m['num_lcto']} ({m['delta_brl']})"
                    for m in mv) if mv else "no revenue entry moved; injected "
                    + _n(f"{d['defect_class']} on {d['doc_id'] or d['num_lcto']}"
                         for d in r[g]["injected"]))]
    o += ["", "## 4. The reached worlds through the adoption child (P)", "",
          (f"Seeds: {json.dumps(P['seeds'])}. Cells (world, arm, engine): "
          f"{P['world_arm_engine_cells']}; difference between the committed child and the "
          f"draft child equals the prediction in {P['cells_where_the_difference_is_the_predicted_one']}; "
          f"both losses agree with `{POSTANCHOR}` in {P['cells_that_agree_with_ADOPTION_POSTANCHOR']}."),
          "", ("| design | generator | seed | arm | engine | committed child | draft child | "
          "difference | predicted |"), "|---|---|---|---|---|---|---|---|---|"]
    for name, by_gen in P["worlds"].items():
        for g, worlds in by_gen.items():
            for seed, w in worlds.items():
                for arm, by_eng in w["arms"].items():
                    for eng, c in by_eng.items():
                        if D(c["committed_minus_draft_brl"]) or D(c["predicted_brl"]):
                            o += [(f"| {name} | {g.split('_')[0]} | {seed} | {arm} | "
                                  f"{eng.split('_')[0]} | {c['loss_committed_child']} | "
                                  f"{c['loss_draft_child']} | {c['committed_minus_draft_brl']} | "
                                  f"{c['predicted_brl']} |")]
    o += ["", "Cells not listed have no difference and none predicted.", "",
          "## 5. `ADOPTION.json` against its registered-input reading (X)", "",
          f"Leaves that differ: {X['leaves_that_differ']}; explained: {X['leaves_explained']}; "
          f"not explained: {_n(X['leaves_not_explained'])}. By kind: "
          + _n(f"{k}: {v}" for k, v in X["by_kind"].items()) + ".", "",
          "| leaf | in ADOPTION.json | registered input | kind |", "|---|---|---|---|"]
    o += [f"| `{r['path']}` | {json.dumps(r['in_ADOPTION'])} | "
          f"{json.dumps(r['with_the_registered_input'])} | {r['kind']} |" for r in X["leaves"]]
    inv = R["the_rejection_does_not_depend_on_the_field"]
    o += ["", "## 6. The committed artifacts against each other (R)", ""]
    for name, c in R["by_design"].items():
        o += [f"- {name}: " + "; ".join(f"`{k}` {'holds' if v else '**fails**'}"
                                        for k, v in c.items())]
    o += ["", "The rejection of retroactive use, under each input:", "",
          "| reading | ADOPTION.json | registered input |", "|---|---|---|"]
    o += [f"| `{k}` | {v['in_ADOPTION']} | {v['with_the_registered_input']} |"
          for k, v in inv["readings"].items()]
    o += [f"| verdict `{k}` | {v['in_ADOPTION']} | {v['with_the_registered_input']} |"
          for k, v in inv["verdicts"].items()]
    o += [(f"| ground on evidence | {inv['ground_on_evidence']['in_ADOPTION']} | "
          f"{inv['ground_on_evidence']['with_the_registered_input']} |"), "",
          "Committed rows of the registered pools, rescored here on each field:", "",
          ("| design | rows | of worlds where the fields differ | of worlds with a "
          "field-dependent exposure | rows that move | by arm kind (rows/moving) |"),
          "|---|---|---|---|---|---|"]
    for name, r in R["committed_rows"].items():
        o += [f"| {name} | {r['committed_rows']} | {r['rows_of_worlds_where_the_fields_differ']} | "
              f"{r['rows_of_worlds_with_a_defect_whose_exposure_depends_on_the_field']} | "
              f"{r['rows_that_move']} | " + _n(
                  f"{k}: {v['rows']}/{v['rows_that_move']}"
                  for k, v in r["of_the_rows_of_differing_worlds_by_arm_kind"].items()) + " |"]
    o += ["", "## 7. The correction draft (C)", "",
          f"`{C['file']}`: {C['status']}. It replaces", "", f"    {C['replaces']}", "", "with", "",
          f"    {C['with']}", "",
          (f"- applies to a scratch copy: {C['applies_to_a_scratch_copy']}; applied in this tree: "
          f"{C['applied_in_this_tree']}"),
          (f"- changes a file the adoption protocol hashes: "
          f"{C['the_draft_changes_a_file_the_protocol_hashes']}"),
          ("- its child is the child `ADOPTION_POSTANCHOR.json` was built with, minus that "
          "child's second view: "
          f"{C['draft_child_is_the_child_ADOPTION_POSTANCHOR_was_built_with_minus_its_lane_view']}"),
          "", "Applying it requires:", ""]
    o += [f"- {x}" for x in C["what_applying_it_requires"]]
    o += ["", "Options:", ""] + [f"- `{k}`: {v}" for k, v in C["options"].items()]
    o += ["", f"Lane recommendation: {C['lane_recommendation']}.", "",
          "## 8. Not measured here", ""] + [f"- {x}" for x in doc["not_measured_here"]]
    return "\n".join(o) + "\n"


def check() -> list[str]:
    bad = []
    if not OUT.exists():
        return [f"{OUT.relative_to(ROOT)} is missing"]
    doc = json.loads(OUT.read_text())
    bad += [f"hashed file changed: {p}" for p, h in doc["sha256"].items() if _sha(p) != h]
    if NOTE.read_text() != render(doc):
        bad.append(f"{NOTE.relative_to(ROOT)} is not the rendering of the artifact")
    if not PATCH.exists() or PATCH.read_text() != patch_text():
        bad.append(f"{PATCH.relative_to(ROOT)} is not the patch the script writes")
    if _sha(SCRIPT) != _json(PROTOCOL)["sha256"][SCRIPT]:
        bad.append(f"{SCRIPT} differs from the file its protocol hashes: the draft, or "
                   "another edit, was applied")
    if not doc["closure"]["all_hold"]:
        bad.append("a closure check does not hold: " + _n(
            k for k, v in doc["closure"]["checks"].items() if not v))
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--check", action="store_true",
                   help="rebuild and fail unless the committed files are what is written now")
    sub.add_parser("patch")
    sub.add_parser("check", help="read-only: hashes, rendering, patch, closure; builds nothing")
    a = ap.parse_args(argv)
    if a.cmd == "patch":
        sys.stdout.write(patch_text())
        return 0
    if a.cmd == "check":
        bad = check()
        print("\n".join(bad) if bad else "seed521 lineage: ok")
        return 1 if bad else 0
    text = _dump(build_artifact())
    if a.check:
        bad = check()
        if text != OUT.read_text():
            bad.append(f"{OUT.relative_to(ROOT)} is not what the script writes now")
        print("\n".join(bad) if bad else "seed521 lineage: rebuilt, ok")
        return 1 if bad else 0
    DRAFT.mkdir(parents=True, exist_ok=True)
    PATCH.write_text(patch_text())
    OUT.write_text(text)
    NOTE.write_text(render(json.loads(text)))
    doc = json.loads(text)
    print(json.dumps(doc["closure"], indent=1))
    return 0 if doc["closure"]["all_hold"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
