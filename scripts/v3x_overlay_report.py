"""Measurements of the seed-521 overlay x521.1 (docs/DECISIONS.md D099).

`scripts/v3x_overlay.py` is the overlay; this module measures it and writes
results/v3x_seed521/REPORT.json. Two seed ranges are read:

  8001-8060  the range D084 spent shaping the design (development; any
             reading on it is a design check)
  8101-8160  a range no script had built before `results/v3x_seed521/
             PROTOCOL.json` was committed. The protocol names the readings and
             the pass rules; `build` refuses to touch the range unless the
             protocol file in the work tree is the one in HEAD.

Nothing here is confirmatory. The range is a held-out smoke range for an
overlay of a generator that does not exist; passing it adopts nothing.

  uv run python scripts/v3x_overlay_report.py protocol          # once, then commit
  uv run python scripts/v3x_overlay_report.py build [--workers 4]
  uv run python scripts/v3x_overlay_report.py build --check
  uv run python scripts/v3x_overlay_report.py build --dev --out <scratch>   # 8001-8060 only
"""
from __future__ import annotations

import argparse
import copy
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
OUT_DIR = ROOT / "results" / "v3x_seed521"
OUT = OUT_DIR / "REPORT.json"
PROTOCOL = OUT_DIR / "PROTOCOL.json"
PATCH = ROOT / "migration" / "gen3_draft" / "src.patch"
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
d084, d094 = x.d084, x.d094

D = Decimal
J100_CLASS = x.J100_CLASS
DESIGN_SEEDS = d084.DESIGN_SEEDS                 # 8001-8060, spent by D084
HOLDOUT_SEEDS = list(range(8101, 8161))          # spent by D099
N_SUBTLE, N_ALONE, N_TWICE, N_PATCH = 30, 20, 6, 6
FROZEN_POOLS = {"legacy_501_530": list(range(501, 531)),
                "confirmatory_601_660": list(range(601, 661)),
                "subtle_701_730": list(range(701, 731)),
                "design_8001_8060": DESIGN_SEEDS}
D054_D069_SEEDS = [521, 635, 647]
HASHED = ["scripts/v3x_overlay.py", "scripts/v3x_overlay_report.py",
          "scripts/v3_seed521_design.py", "scripts/v3_coverage_design.py",
          "migration/gen3_draft/src.patch"] + d094.FROZEN_SOURCES + [
          "src/malha/forge/__init__.py"]

RULES = {
    "R1_generation_gate": "every held-out world (60 overt, 30 subtle; the overlay's class "
                          "draw; clean) passes the precheck and the gate inside generate()",
    "R2_nothing_extra": "in those worlds: no J100 finding on a row nobody broke, no J150 "
                        "finding, no J100 break that changed nothing",
    "R3_every_row_once": "every candidate J100 row of every held-out defect-free world, "
                         "broken in turn, is cited by exactly one J100 finding",
    "R4_silence": "no INV-J100-AGG and no INV-J150-I355 finding on a held-out defect-free "
                  "world, on every other class injected alone (first 20 seeds), or on the "
                  "contra-account world",
    "R5_draw_isolation": "on the held-out seeds, one more draw taken by an injector after "
                         "its work moves no other class's defect",
    "R6_determinism": "the first 6 held-out worlds generated twice have equal world hashes",
    "R7_patched_src": "the draft patch applied to a scratch copy of src/ writes the first 6 "
                      "held-out worlds byte for byte, the gen_version label aside, and "
                      "recovers the same defects with the same J100/J150 findings",
}
REPORTED_WITHOUT_A_RULE = [
    "the frozen oracle's gate on the same overlay worlds",
    "how many breaks landed on a synthetic row",
    "other-class defects moved by a leading draw and by removing a class (state coupling)",
    "how each switch alone changes 8001-8060 worlds",
    "the J150 top row in worlds of the frozen generator",
]


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def _map(fn, jobs, workers):
    return d084._map(fn, list(jobs), workers)


# --------------------------------------------------------------------------
# protocol
# --------------------------------------------------------------------------
def protocol_doc() -> dict:
    return {
        "_schema": "malha-v3x-seed521-protocol/1",
        "decision": "D099", "status": "exploratory, post hoc, not confirmatory",
        "overlay": x.OVERLAY_ID, "gen_label": x.gen_label(),
        "held_out_seeds": [HOLDOUT_SEEDS[0], HOLDOUT_SEEDS[-1]],
        "held_out_claim": "no script in this repository built a world of these seeds "
                          "before this file was committed; the overlay was developed on "
                          "8001-8060 and on the D054/D069 seeds",
        "development_seeds": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]],
        "profile_and_noise": {"overt": len(HOLDOUT_SEEDS), "subtle": N_SUBTLE,
                              "scan_noise": "clean"},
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
# generation gate (full emit, clean)
# --------------------------------------------------------------------------
def gen_one(job: tuple) -> dict:
    seed, profile = job
    from malha.oracle.oracle import agreement, recompute
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-", dir=SCRATCH) as td:
        d = Path(td) / "w"
        try:
            r = x.generate(seed, d, None, profile)
        except x.CoverageError as e:
            return {"seed": seed, "profile": profile, "refused": "coverage", "why": str(e)}
        except x.GateFailure as e:
            return {"seed": seed, "profile": profile, "refused": "gate",
                    "missed": e.receipt["missed"], "left_on_disk": d.exists()}
        ecd, efd = (d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text()
        post = (d / "postings.jsonl").read_text()
        defects = json.loads((d / "defects.json").read_text())
        ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
               for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
        g0 = agreement(defects, recompute(ecd, efd, post), efd, post, ocr,
                       lexical_profile=profile)
        label = json.loads((d / "world.json").read_text())["gen_version"]
        chart = d084.ecd_view(ecd)["chart"]
    return {"seed": seed, "profile": profile, "refused": None,
            "total": r["total"], "found": r["found"], "classes": r["defect_classes"],
            "frozen_found": g0["found"],
            "frozen_missed": [p["defect_class"] for p in g0["per_defect"] if not p["found"]],
            "j100_broken": r["j100_rows_broken"],
            "j100_broken_synthetic": [c for c in r["j100_rows_broken"]
                                      if chart.get(c, {}).get("ind_cta") == "S"],
            "j100_findings": r["j100_findings"],
            "stray": r["j100_findings_not_on_an_injected_row"],
            "j150": r["j150_findings"], "noop": r["noop_j100_breaks"],
            "label": label, "world_hash": r["world_hash"]}


def gen_pool(seeds: list[int], profile: str, workers: int) -> dict:
    rows = _map(gen_one, [(s, profile) for s in seeds], workers)
    ok = [r for r in rows if not r["refused"]]
    return {
        "seeds": [seeds[0], seeds[-1]], "lexical_profile": profile, "n_worlds": len(rows),
        "refused_by_precheck": [r["seed"] for r in rows if r["refused"] == "coverage"],
        "refused_by_gate": {str(r["seed"]): r["missed"] for r in rows
                            if r["refused"] == "gate"},
        "refused_worlds_left_on_disk": sum(bool(r.get("left_on_disk")) for r in rows),
        "worlds_generated": len(ok),
        "defects_total": sum(r["total"] for r in ok),
        "defects_recovered_by_overlay_gate": sum(r["found"] for r in ok),
        "frozen_oracle_on_the_same_worlds": {
            "defects_recovered": sum(r["frozen_found"] for r in ok),
            "failing_seeds": [r["seed"] for r in ok if r["frozen_missed"]]},
        "defects_by_class": dict(sorted(
            {c: sum(r["classes"].count(c) for r in ok)
             for c in {c for r in ok for c in r["classes"]}}.items())),
        "j100_breaks": sum(len(r["j100_broken"]) for r in ok),
        "j100_breaks_on_synthetic_rows": [
            {"seed": r["seed"], "cod_agl": c} for r in ok for c in r["j100_broken_synthetic"]],
        "j100_breaks_cited_by_exactly_one_finding": sum(
            1 for r in ok for c in r["j100_broken"]
            if sum(f.split(":")[1] == c for f in r["j100_findings"]) == 1),
        "j100_findings_not_on_an_injected_row": sum(len(r["stray"]) for r in ok),
        "j150_findings": sum(len(r["j150"]) for r in ok),
        "j100_breaks_that_changed_nothing": sum(r["noop"] for r in ok),
        "gen_version_labels": sorted({r["label"] for r in ok}),
        "world_hashes_sha256": hashlib.sha256(
            "".join(f"{r['seed']}:{r['world_hash']}\n" for r in ok).encode()).hexdigest(),
        "_hashes": {r["seed"]: r["world_hash"] for r in ok},
    }


# --------------------------------------------------------------------------
# book-only readings
# --------------------------------------------------------------------------
def rows_one(seed: int) -> dict:
    """Break every candidate J100 row of one defect-free overlay world in turn."""
    from malha.forge import defects as fx
    from malha.oracle.oracle import recompute
    base = x.build(seed, [])
    cands = [r for r in base["j100"] if D(str(r["vl"])) != 0]
    stuck = [r["cod_agl"] for r in cands if not d094._moves(r)]
    rows = []
    with x.overlay():
        for i in range(len(cands) - len(stuck)):
            w = copy.deepcopy(base)
            d = fx.POST_INJECTORS[J100_CLASS](w, d084.PickIndex(i))
            w["defects"] = [d]
            ecd, efd, post = d084.book_texts(w)
            cod = d["params"]["cod_agl"]
            j = [f for f in x.recompute(ecd, efd, post) if f.get("defect_class") == J100_CLASS]
            rows.append({
                "kind": d084.ecd_view(ecd)["chart"][cod]["ind_cta"],
                "noop": D(d["params"]["vl_doc"]) == 0,
                "frozen": any(f["key"] == cod for f in recompute(ecd, efd, post)
                              if f.get("defect_class") == J100_CLASS),
                "once": len(j) == 1 and j[0]["key"] == cod,
                "gap_ok": all(D(f["gap"]) == D(d["params"]["vl_doc"])
                              for f in j if f["rule_id"] == x.RULE_AGG)})
    return {"seed": seed, "rows": rows, "stuck": stuck}


def every_row(seeds: list[int], workers: int) -> dict:
    per = _map(rows_one, seeds, workers)
    rows = [r for p in per for r in p["rows"]]

    def cell(kind):
        rs = [r for r in rows if r["kind"] == kind]
        return {"breaks": len(rs), "cited_by_frozen_oracle": sum(r["frozen"] for r in rs),
                "cited_by_exactly_one_overlay_finding_on_that_row": sum(r["once"] for r in rs)}
    return {"seeds": [seeds[0], seeds[-1]], "n_worlds": len(per),
            "candidate_rows_broken": len(rows),
            "candidate_rows_excluded_by_the_noop_guard": sum(len(p["stuck"]) for p in per),
            "breaks_that_change_nothing": sum(r["noop"] for r in rows),
            "analytic_rows": cell("A"), "synthetic_rows": cell("S"),
            "aggregate_gap_equals_injected_amount": all(r["gap_ok"] for r in rows)}


def silent_one(job: tuple) -> dict:
    seed, classes, profile = job
    w = x.build(seed, classes, profile)
    ecd, efd, post = d084.book_texts(w)
    f = x.recompute(ecd, efd, post)
    return {"classes": classes, "agg": sum(g["rule_id"] == x.RULE_AGG for g in f),
            "j150": sum(g["rule_id"] == x.RULE_J150 for g in f),
            "frozen": sum(g["layer"] in ("L1", "L2", "L3") for g in f),
            "unread": x.coverage(ecd)["unread"]}


def contra_world() -> dict:
    """D084's legitimate depreciation entry, under the overlay ledger."""
    from malha.forge.company import chart_of_accounts
    from malha.forge.generator import rederive
    seed, vl = DESIGN_SEEDS[0], D("1000.00")
    with x.overlay():
        w = x.build(seed, [])
        num = f"{max(int(lc['num_lcto']) for lc in w['lctos']) + 1:06d}"
        line = {"vl": vl, "cod_part": "", "num_arq": "", "hist": "Depreciação do exercício"}
        w["lctos"].append({
            "num_lcto": num, "dt_lcto": w["periodo"]["dt_fin"], "ind_lcto": "N",
            "doc_id": None, "vl_lcto": vl,
            "lines": [{"cod_cta": "4.02.05", "dc": "D", **line},
                      {"cod_cta": "1.02.02", "dc": "C", **line}]})
        rederive(w, chart_of_accounts(), w["periodo"]["dt_fin"].year, 12)
    ecd, efd, post = d084.book_texts(w)
    f = x.recompute(ecd, efd, post)
    return {"seed": seed, "entry": {"debit": "4.02.05", "credit": "1.02.02", "vl": str(vl)},
            "findings": sorted(f"{g['rule_id']}:{g.get('key', '')}" for g in f),
            "inv_j100_agg_findings": sum(g["rule_id"] == x.RULE_AGG for g in f),
            "inv_j150_i355_findings": sum(g["rule_id"] == x.RULE_J150 for g in f)}


def silence(seeds: list[int], workers: int) -> dict:
    from malha.forge import defects as fx
    clean = _map(silent_one, [(s, [], p) for p in ("overt", "subtle") for s in seeds], workers)
    others = [c for c, v in fx.REGISTRY.items() if v["implemented"] and c != J100_CLASS]
    alone = _map(silent_one, [(s, [c], "overt") for c in others for s in seeds[:N_ALONE]],
                 workers)
    return {
        "defect_free_worlds": {
            "n_worlds": len(clean), "profiles": ["overt", "subtle"],
            "inv_j100_agg_findings": sum(r["agg"] for r in clean),
            "inv_j150_i355_findings": sum(r["j150"] for r in clean),
            "frozen_l1_l2_l3_findings": sum(r["frozen"] for r in clean),
            "worlds_with_an_unread_j100_or_j150_row": sum(bool(r["unread"]) for r in clean)},
        "each_other_class_alone": {
            "classes": len(others), "n_worlds": len(alone),
            "inv_j100_agg_findings": sum(r["agg"] for r in alone),
            "inv_j150_i355_findings_by_class": {
                c: sum(r["j150"] for r in alone if r["classes"] == [c]) for c in others},
            "inv_j150_i355_findings": sum(r["j150"] for r in alone)},
        "contra_account_world": contra_world(),
    }


def iso_one(seed: int) -> dict:
    """D084's three counterfactuals on one overlay world."""
    classes = [d["defect_class"] for d in x.build(seed, None)["defects"]]
    base = d084._by_class(x.build(seed, classes)["defects"])
    cells = {"trailing": [0, 0], "leading": [0, 0], "removal": [0, 0]}
    for where in ("trailing", "leading"):
        for cls in classes:
            got = d084._by_class(x.build(seed, classes, edit=(cls, where))["defects"])
            for other in base:
                if other != cls:
                    cells[where][0] += got[other] != base[other]
                    cells[where][1] += 1
    if len(classes) > 1:
        for cls in classes:
            kept = [c for c in classes if c != cls]
            got = d084._by_class(x.build(seed, kept)["defects"])
            for other in kept:
                cells["removal"][0] += got[other] != base[other]
                cells["removal"][1] += 1
    return cells


def isolation(seeds: list[int], workers: int) -> dict:
    per = _map(iso_one, seeds, workers)

    def tot(k):
        return {"other_class_defects_compared": sum(p[k][1] for p in per),
                "moved": sum(p[k][0] for p in per)}
    return {"seeds": [seeds[0], seeds[-1]],
            "one_injector_takes_one_more_draw_after_its_work": tot("trailing"),
            "one_injector_takes_one_more_draw_before_its_work": tot("leading"),
            "one_class_removed_from_the_list": tot("removal")}


# --------------------------------------------------------------------------
# readings on the development range and on frozen worlds
# --------------------------------------------------------------------------
def switch_one(seed: int) -> dict:
    frozen = x.build(seed, None, switches=x.NONE)
    out = {}
    for sw in ("per_class_streams", "ledger_debit_positive", "j100_noop_guard"):
        w = x.build(seed, None, switches=frozenset([sw]))
        out[sw] = [d084.book_texts(w) != d084.book_texts(frozen),
                   d084._plain(w["defects"]) != d084._plain(frozen["defects"])]
    from malha.forge.generator import build_world
    out["none_equals_frozen"] = (
        d084.book_texts(frozen) == d084.book_texts(build_world(seed))
        and frozen["gen_version"] != x.gen_label())
    return out


def switches_alone(workers: int) -> dict:
    per = _map(switch_one, DESIGN_SEEDS, workers)
    out = {"seeds": [DESIGN_SEEDS[0], DESIGN_SEEDS[-1]], "n_worlds": len(per),
           "class_draw": "the generator's (shared stream, or the overlay's with "
                         "per_class_streams)",
           "no_switch_is_the_frozen_generator": sum(p["none_equals_frozen"] for p in per)}
    for sw in ("per_class_streams", "ledger_debit_positive", "j100_noop_guard"):
        out[sw] = {"worlds_whose_books_differ_from_frozen": sum(p[sw][0] for p in per),
                   "worlds_whose_defects_differ_from_frozen": sum(p[sw][1] for p in per)}
    return out


def j150_one(job: tuple) -> dict:
    name, seed = job
    frozen = x.build(seed, [], "subtle" if name.startswith("subtle") else "overt", x.NONE)
    ecd = d084.book_texts(frozen)[0]
    f = x.j150_findings(ecd)
    rows = {r["cod_agl"]: r for r in frozen["j150"]}
    return {"pool": name, "keys": sorted(g["key"] for g in f),
            "top_is_sum": rows["4"]["vl"] == rows["4.01"]["vl"] + rows["4.02"]["vl"]
            + rows["4.03"]["vl"]}


def j150_frozen(workers: int) -> dict:
    per = _map(j150_one, [(n, s) for n, ss in FROZEN_POOLS.items() for s in ss], workers)
    return {
        "what": "defect-free worlds of the FROZEN generator, rebuilt in memory; only the "
                "J150 rows and I355 are read",
        "by_pool": {n: {"n_worlds": sum(p["pool"] == n for p in per),
                        "worlds_where_inv_j150_i355_fires": sum(
                            p["pool"] == n and bool(p["keys"]) for p in per),
                        "worlds_where_row_4_is_revenue_plus_costs": sum(
                            p["pool"] == n and p["top_is_sum"] for p in per)}
                    for n in FROZEN_POOLS},
        "rows_cited": sorted({k for p in per for k in p["keys"]}),
    }


def d054_d069() -> dict:
    """Design check only (D056): the frozen worlds of the three diagnosed
    seeds, read by the frozen and by the overlay oracle; and seed 521 as the
    overlay builds it, before and after a one-draw edit of another injector."""
    from malha.oracle.oracle import agreement
    designs = {r["seed"]: r for n in ("confirmatory_601_660",)
               for r in d084._design_rows(n)}
    out = {}
    for seed in D054_D069_SEEDS:
        r = designs.get(seed)
        w = x.build(seed, r["defect_classes"] if r else None,
                    r["lexical_profile"] if r else "overt", x.NONE)
        ecd, efd, post = d084.book_texts(w)
        defects = d084._plain([d for d in w["defects"] if d["defect_class"] == J100_CLASS])
        cell = {}
        for name, sw in (("frozen_oracle", x.NONE), ("overlay_oracle", x.ALL)):
            f = x.recompute(ecd, efd, post, switches=sw)
            g = agreement(defects, f, efd, post, {})
            cell[name] = {"j100_break_recovered": g["found"] == g["total"] == 1,
                          "j100_findings": sorted(f"{h['rule_id']}:{h['key']}" for h in f
                                                  if h.get("defect_class") == J100_CLASS)}
        out[str(seed)] = {"frozen_generator_row": defects[0]["params"]["cod_agl"], **cell}
    edit = ("scan_cutoff_delivery", "leading")
    cls = [d["defect_class"] for d in x.build(521, None, switches=x.NONE)["defects"]]

    def row(e=None):
        ds = d084._by_class(x.build(521, cls, edit=e)["defects"])
        return ds[J100_CLASS][0]["params"]["cod_agl"] if J100_CLASS in ds else None
    out["seed_521_under_the_overlay"] = {
        "classes_of_the_frozen_world_passed_explicitly": cls,
        "edit": {"class": edit[0], "where": edit[1]},
        "j100_row": row(), "j100_row_after_edit": row(edit)}
    return out


# --------------------------------------------------------------------------
# the draft patch, applied to a scratch copy of src/
# --------------------------------------------------------------------------
_CHILD = r'''
import hashlib, json, sys, tempfile
from pathlib import Path
import malha
from malha.forge import GEN_VERSION
from malha.forge.generator import build_world, emit
from malha.oracle.oracle import agreement, recompute
assert Path(malha.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()), malha.__file__
out = []
for seed in json.loads(sys.argv[3]):
    w = build_world(seed)
    with tempfile.TemporaryDirectory(dir=sys.argv[2]) as td:
        d = Path(td) / "w"
        emit(w, d, scan_noise="clean")
        files = {}
        for p in sorted(d.rglob("*")):
            if p.is_file() and p.name != "world.json":
                files[p.relative_to(d).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
        man = json.loads((d / "world.json").read_text())
        ecd, efd = (d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text()
        post = (d / "postings.jsonl").read_text()
        defects = json.loads((d / "defects.json").read_text())
        ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
               for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
    f = recompute(ecd, efd, post)
    g = agreement(defects, f, efd, post, ocr)
    label = man.pop("gen_version")
    out.append({"seed": seed, "files": files, "manifest": man, "label": label,
                "gate": [g["total"], g["found"]],
                "findings": sorted([h["rule_id"], str(h.get("key")), h.get("defect_class")]
                                   for h in f)})
print(json.dumps({"gen_version": GEN_VERSION, "worlds": out}))
'''


def _overlay_side(seed: int) -> dict:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-", dir=SCRATCH) as td:
        d = Path(td) / "w"
        r = x.generate(seed, d)
        files = {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in sorted(d.rglob("*")) if p.is_file() and p.name != "world.json"}
        man = json.loads((d / "world.json").read_text())
        f = x.recompute((d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text(),
                        (d / "postings.jsonl").read_text())
    label = man.pop("gen_version")
    return {"seed": seed, "files": files, "manifest": man, "label": label,
            "gate": [r["total"], r["found"]],
            "findings": sorted([h["rule_id"], str(h.get("key")), h.get("defect_class")]
                               for h in f)}


def patched_tree(dst: Path) -> Path:
    """Copy src/ to `dst` and apply the draft patch there. src/ is not written."""
    shutil.copytree(ROOT / "src", dst / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    subprocess.run(["git", "apply", "--whitespace=nowarn", "-p1", str(PATCH)],
                   cwd=dst, check=True, capture_output=True)
    return dst / "src"


def patched_src(seeds: list[int], workers: int) -> dict:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-src-", dir=SCRATCH) as td:
        src = patched_tree(Path(td))
        changed = sorted(
            p.relative_to(src).as_posix() for p in src.rglob("*.py")
            if p.read_bytes() != (ROOT / "src" / p.relative_to(src)).read_bytes())
        env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, "-c", _CHILD, str(src), td, json.dumps(seeds)],
                           env=env, capture_output=True, text=True, check=False)
        if r.returncode != 0:
            raise RuntimeError(f"patched src child failed:\n{r.stderr[-2000:]}")
        theirs = json.loads(r.stdout)
    mine = _map(_overlay_side, seeds, workers)
    rows = []
    for a, b in zip(mine, theirs["worlds"]):
        rows.append({"seed": a["seed"], "files": a["files"] == b["files"],
                     "manifest": a["manifest"] == b["manifest"], "gate": a["gate"] == b["gate"],
                     "findings": a["findings"] == b["findings"],
                     "n_files": len(a["files"]) + 1})
    return {
        "patch": PATCH.relative_to(ROOT).as_posix(), "patch_sha256": _sha(
            PATCH.relative_to(ROOT).as_posix()),
        "applied_to": "a scratch copy of src/ (src/ itself is not written)",
        "files_changed_by_the_patch": changed,
        "patched_gen_version": theirs["gen_version"],
        "overlay_gen_label": sorted({a["label"] for a in mine}),
        "seeds": seeds, "class_draw": "each side's own (same streams)",
        "files_per_world": sorted({r["n_files"] for r in rows}),
        "worlds_with_every_file_but_world_json_byte_equal": sum(r["files"] for r in rows),
        "worlds_with_equal_world_json_but_for_gen_version": sum(r["manifest"] for r in rows),
        "worlds_with_the_same_gate": sum(r["gate"] for r in rows),
        "worlds_with_the_same_engine_findings": sum(r["findings"] for r in rows),
    }


# --------------------------------------------------------------------------
def held_out(workers: int) -> tuple[dict, dict]:
    H = HOLDOUT_SEEDS
    overt = gen_pool(H, "overt", workers)
    subtle = gen_pool(H[:N_SUBTLE], "subtle", workers)
    twice = gen_pool(H[:N_TWICE], "overt", workers)
    rows, sil, iso = every_row(H, workers), silence(H, workers), isolation(H, workers)
    pat = patched_src(H[:N_PATCH], workers)
    first = {str(s): overt["_hashes"].get(s) for s in H[:N_TWICE]}
    again = {str(s): twice["_hashes"].get(s) for s in H[:N_TWICE]}
    pools = {"overt": overt, "subtle": subtle}
    for p in (overt, subtle, twice):
        p.pop("_hashes")
    trail = iso["one_injector_takes_one_more_draw_after_its_work"]
    verdict = {
        "R1_generation_gate": all(
            p["worlds_generated"] == p["n_worlds"]
            and p["defects_recovered_by_overlay_gate"] == p["defects_total"]
            for p in pools.values()),
        "R2_nothing_extra": all(
            p["j100_findings_not_on_an_injected_row"] == 0 and p["j150_findings"] == 0
            and p["j100_breaks_that_changed_nothing"] == 0 for p in pools.values()),
        "R3_every_row_once": (
            rows["breaks_that_change_nothing"] == 0 and rows["candidate_rows_broken"] > 0
            and all(rows[k]["cited_by_exactly_one_overlay_finding_on_that_row"]
                    == rows[k]["breaks"] for k in ("analytic_rows", "synthetic_rows"))),
        "R4_silence": (
            sil["defect_free_worlds"]["inv_j100_agg_findings"] == 0
            and sil["defect_free_worlds"]["inv_j150_i355_findings"] == 0
            and sil["each_other_class_alone"]["inv_j100_agg_findings"] == 0
            and sil["each_other_class_alone"]["inv_j150_i355_findings"] == 0
            and sil["contra_account_world"]["inv_j100_agg_findings"] == 0
            and sil["contra_account_world"]["inv_j150_i355_findings"] == 0),
        "R5_draw_isolation": (trail["moved"] == 0
                              and trail["other_class_defects_compared"] > 0),
        "R6_determinism": first == again and None not in first.values(),
        "R7_patched_src": all(
            pat[k] == len(pat["seeds"]) for k in (
                "worlds_with_every_file_but_world_json_byte_equal",
                "worlds_with_equal_world_json_but_for_gen_version",
                "worlds_with_the_same_gate", "worlds_with_the_same_engine_findings")),
    }
    return ({"seeds": [H[0], H[-1]], "generation": pools,
             "generated_twice": {"seeds": H[:N_TWICE], "equal_world_hashes": first == again},
             "every_candidate_row_broken_in_turn": rows, "silence": sil,
             "isolation": iso, "patched_src": pat}, verdict)


def build_artifact(workers: int, dev: bool) -> dict:
    from malha.forge import GEN_VERSION
    doc = {
        "_schema": "malha-v3x-seed521-report/1",
        "_note": "Exploratory, post hoc (D099). An overlay outside src/; the frozen "
                 "generator and oracle are unchanged and gate every committed result. "
                 "Worlds are built in a scratch directory and deleted; none is a pool "
                 "world. No arm, floor or agent was run on any of them.",
        "overlay": {"id": x.OVERLAY_ID, "gen_label": x.gen_label(),
                    "switches": list(x.SWITCHES), "gen_version_of_frozen_src": GEN_VERSION},
        "development_range_8001_8060": {
            "generation": {"overt": gen_pool(DESIGN_SEEDS, "overt", workers)},
            "each_switch_alone_against_the_frozen_generator": switches_alone(workers)},
        "frozen_generator_j150": j150_frozen(workers),
        "d054_d069_seeds_design_check": d054_d069(),
    }
    doc["development_range_8001_8060"]["generation"]["overt"].pop("_hashes")
    if dev:
        doc["development_range_8001_8060"]["patched_src"] = patched_src(
            DESIGN_SEEDS[:3], workers)
        doc["development_range_8001_8060"]["isolation"] = isolation(DESIGN_SEEDS[:12], workers)
        doc["development_range_8001_8060"]["every_row"] = every_row(DESIGN_SEEDS[:6], workers)
        doc["development_range_8001_8060"]["silence"] = silence(DESIGN_SEEDS[:6], workers)
        return doc
    if not protocol_in_head():
        raise SystemExit("refusing to build 8101-8160: results/v3x_seed521/PROTOCOL.json "
                         "must be committed and unchanged in the work tree first")
    proto = json.loads(PROTOCOL.read_text())
    doc["held_out_range_8101_8160"], verdict = held_out(workers)
    doc["protocol"] = {
        "file": PROTOCOL.relative_to(ROOT).as_posix(),
        "sha256": _sha(PROTOCOL.relative_to(ROOT).as_posix()),
        "hashed_files_changed_since_the_protocol": sorted(
            p for p, h in proto["sha256"].items() if _sha(p) != h),
        "verdict": verdict, "rules_passed": sum(verdict.values()), "rules": len(verdict),
        "confers": "nothing: the overlay is not the engine, and the range is a smoke "
                   "range of an exploratory path",
    }
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("protocol")
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=4)
    b.add_argument("--check", action="store_true")
    b.add_argument("--dev", action="store_true")
    b.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    if a.cmd == "protocol":
        if PROTOCOL.exists():
            print(f"{PROTOCOL.relative_to(ROOT)} exists; it is written once", file=sys.stderr)
            return 1
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        PROTOCOL.write_text(_dump(protocol_doc()))
        print(f"wrote {PROTOCOL.relative_to(ROOT)}; commit it before `build`")
        return 0
    if a.dev and a.out == OUT:
        print("--dev needs --out outside results/v3x_seed521", file=sys.stderr)
        return 2
    text = _dump(build_artifact(a.workers, a.dev))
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
