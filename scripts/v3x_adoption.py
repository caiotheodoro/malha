"""Adopt, reject or defer: the seed-521 overlay x521.1 / draft patch against
the registered pool designs (docs/DECISIONS.md, lane `seed521-adoption-decision`).

D084, D094 and D099 designed a generator and oracle change and left it "not
adopted". This module turns that into a decision whose rule is written down
before its measurements (results/v3x_seed521/ADOPTION_PROTOCOL.json) and whose
verdict is computed by `decide()` from the readings, not typed.

Three questions:

  retroactive_use     read, gate or score a committed pool (601-660, 701-730)
                      with the draft engine or the overlay oracle
  src_adoption_now    apply migration/gen3_draft/src.patch under src/ and make
                      it the generator of record
  design_of_record    keep the design as the candidate a later registration
                      may name

What is measured here, and nowhere before: the two REGISTERED POOL DESIGNS
(results/v22/design/*.json: seeds and class lists) built once by the frozen
generator and once by the draft generator, each read by the frozen engine and
by the draft engine. The frozen-on-frozen reading is compared row by row with
the committed floor rows; the other three are counterfactuals.

Nothing under src/ is written. The draft patch is applied to a copy under
results/generated/ (gitignored) and imported by a child interpreter only; the
frozen side runs in a child too, so both sides run the same code path. Worlds
are built in scratch and deleted. No committed row is rewritten, no agent or
API is called, and nothing here is confirmatory: seeds 601-660 and 701-730
are read as a design check (D056), which confers nothing on them.

  uv run python scripts/v3x_adoption.py protocol            # once, then commit
  uv run python scripts/v3x_adoption.py build [--workers 3] [--check]
  uv run python scripts/v3x_adoption.py build --dev --out <scratch file>
  uv run python scripts/v3x_adoption.py status              # live view, writes nothing
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "v3x_seed521"
OUT = OUT_DIR / "ADOPTION.json"
PROTOCOL = OUT_DIR / "ADOPTION_PROTOCOL.json"
D099_REPORT = OUT_DIR / "REPORT.json"
PATCH = ROOT / "migration" / "gen3_draft" / "src.patch"
EPISODES = ROOT / "results" / "v22" / "episodes_v22.jsonl"
SCRATCH = ROOT / "results" / "generated"
LANE = "seed521-adoption-decision"
DECISION = "D110"            # the lane's number; the integration may renumber


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


rep = _load("v3x_overlay_report")
x, d084 = rep.x, rep.d084
D = Decimal
J100_CLASS = x.J100_CLASS

ARMS = ["file_as_is", "flag_everything", "malha_rules", "malha_rules_book4",
        "ocr_rules", "ocr_rules_book4"]
ENGINE_BLIND = ["file_as_is", "flag_everything"]
# design name -> (pool name in the committed rows, lexical profile)
POOLS = {"confirmatory_601_660": ("v22", "overt"),
         "subtle_701_730": ("v22_subtle", "subtle")}
SPENT = {"legacy_501_530": [501, 530], "confirmatory_601_660": [601, 660],
         "subtle_701_730": [701, 730], "overlay_801_860": [801, 860],
         "design_8001_8060": [8001, 8060], "held_out_8101_8160": [8101, 8160]}
HASHED = ["scripts/v3x_adoption.py", "scripts/v3x_overlay.py",
          "scripts/v3x_overlay_report.py", "scripts/v3_seed521_design.py",
          "migration/gen3_draft/src.patch", "results/v3x_seed521/REPORT.json",
          "results/v3x_seed521/PROTOCOL.json",
          "results/v22/design/confirmatory_601_660.json",
          "results/v22/design/subtle_701_730.json",
          "results/v22/episodes_v22.jsonl"] + rep.d094.FROZEN_SOURCES + [
          "src/malha/forge/__init__.py", "src/malha/eval/scorer.py",
          "src/malha/eval/loss.py", "src/malha/eval/arms.py", "src/malha/env/env.py"]

EVIDENCE = {
    "E1_d099_rules_hold": "results/v3x_seed521/REPORT.json is the file hashed below, its "
                          "seven rules are true and no file hashed by its protocol changed",
    "E2_design_pools_pass_the_gate": "the draft generator builds every world of both "
                                     "registered designs (same seeds, same class lists) and "
                                     "the draft oracle recovers every injected defect",
    "E3_no_new_false_positive": "on those draft worlds every arm has the same number of "
                                "false positives under the frozen and the draft engine, "
                                "world by world",
    "E4_floor_moves_only_where_predicted": "on those draft worlds malha_rules under the "
                                           "draft engine never has a higher loss than under "
                                           "the frozen engine, and a lower one exactly in "
                                           "the worlds whose J100 break is on a synthetic row",
    "E5_engine_blind_arms_unmoved": "file_as_is and flag_everything have the same tp, fp, "
                                    "fn and loss under both engines in every world built "
                                    "here, frozen or draft",
}
RETRO = {
    "X1_anchor": "the frozen generator's worlds, read by the frozen engine in this build, "
                 "reproduce the committed clean rows of every scripted arm (world "
                 "signature, tp, fp, fn, neutral loss). If not, the retroactive readings "
                 "are not interpreted",
    "X2_committed_floor_rows_would_change": "number of (world, arm) clean rows of the two "
                                            "registered pools whose tp, fp, fn or loss "
                                            "differs under the draft engine",
    "X3_agent_rows_fed_by_the_frozen_engine": "number of committed agent rows of the two "
                                              "pools whose pre-pass is an arm that X2 shows "
                                              "moving; an agent cannot be re-read under "
                                              "another engine without a new run",
}
PRECONDITIONS = {
    "P1_dated_entry_authorising_the_edit_under_src": (
        False, ("no entry authorises it; this lane's own constraint forbids it. Only the "
               "owner's entry makes this true")),
    "P2_registration_naming_disjoint_seeds": (
        False, "no prereg-v4 exists; prereg-v3 is not pushed (D103)"),
    "P3_noisy_scans_gated": (
        False, ("mild_scan and noisy_scan worlds of the draft generator were never built "
               "(D099 §7); not built here either")),
    "P4_an_agent_measured_on_a_draft_world": (
        False, ("no agent arm has read a draft world; the pre-pass an agent receives "
               "changes with the engine")),
}
RULE = {
    "retroactive_use": "REJECT, on two independent grounds, both reported. (principle) "
                       "D056 rejected re-gating a registered pool with an amended oracle "
                       "and nothing has reversed it. (evidence) reject if X1 holds and "
                       "X2 > 0 or X3 > 0; if X2 = 0 and X3 = 0 the evidence ground is "
                       "'none found' and the principle still rejects",
    "src_adoption_now": "REJECT if any of E1-E5 is measured false. ADOPT only if E1-E5 are "
                        "all true and P1-P4 are all true. Otherwise DEFER, with the unmet "
                        "preconditions and unmeasured evidence listed. P1 and P2 cannot "
                        "become true inside this lane, so ADOPT is not reachable here; the "
                        "open outcomes are REJECT and DEFER",
    "design_of_record": "WITHDRAW if any of E1-E5 is measured false. RETAIN if all are "
                        "true. RETAIN_INCOMPLETE if none is false and one is unmeasured. A "
                        "recommendation to whoever writes the next registration; it binds "
                        "nothing",
}


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


# --------------------------------------------------------------------------
# the rule
# --------------------------------------------------------------------------
def decide(evidence: dict, retro: dict, preconditions: dict) -> dict:
    """The verdicts, from readings only. `evidence` values are True, False or
    None (unmeasured); `preconditions` values are booleans."""
    false = sorted(k for k, v in evidence.items() if v is False)
    unmeasured = sorted(k for k, v in evidence.items() if v is None)
    unmet = sorted(k for k, v in preconditions.items() if not v)
    if false:
        src, design = "reject", "withdraw"
    elif not unmeasured and not unmet:
        src, design = "adopt", "retain"
    else:
        src = "defer"
        design = "retain_incomplete" if unmeasured else "retain"
    if not retro.get("X1_anchor"):
        ground = "not interpreted: the anchor does not hold"
    elif retro.get("X2_committed_floor_rows_would_change", 0) > 0 or \
            retro.get("X3_agent_rows_fed_by_the_frozen_engine", 0) > 0:
        ground = "reject"
    else:
        ground = "none found"
    return {
        "retroactive_use": {"verdict": "reject", "on_principle": "D056",
                            "on_evidence": ground},
        "src_adoption_now": {"verdict": src, "evidence_false": false,
                             "evidence_unmeasured": unmeasured,
                             "preconditions_unmet": unmet},
        "design_of_record": {"verdict": design},
    }


# --------------------------------------------------------------------------
# protocol
# --------------------------------------------------------------------------
def protocol_doc() -> dict:
    return {
        "_schema": "malha-v3x-seed521-adoption-protocol/1",
        "lane": LANE, "decision": DECISION,
        "status": "exploratory, post hoc, not confirmatory",
        "questions": RULE, "evidence": EVIDENCE, "retroactive_readings": RETRO,
        "preconditions": {k: {"holds": v[0], "why": v[1]} for k, v in PRECONDITIONS.items()},
        "worlds_built": {
            "designs": {n: {"seeds": [r["seed"] for r in d084._design_rows(n)][::max(
                len(d084._design_rows(n)) - 1, 1)], "committed_pool": POOLS[n][0],
                "lexical_profile": POOLS[n][1]} for n in POOLS},
            "class_lists": "the committed design rows (results/v22/design/*.json)",
            "generators": ["frozen (src/ as committed)", "draft (src/ copy + src.patch)"],
            "engines": ["frozen", "draft"], "scan_noise": "clean", "arms": ARMS,
            "loss_profile": "neutral",
        },
        "no_new_seed": "every seed built here is in a range already spent: " + ", ".join(
            f"{a}-{b}" for a, b in SPENT.values()),
        "what_this_confers": "nothing on seeds 601-660 and 701-730 (D056): their worlds are "
                             "rebuilt and read as a design check; no committed row, gate "
                             "file or reported number changes",
        "if_a_reading_goes_against_the_design": "it is reported and the verdict follows "
                                                "the rule above; the rule is not reworded "
                                                "and the pools are not replaced",
        "what_was_known_when_this_was_written": (
            "results/v3x_seed521/REPORT.json (D099) was read. The report of the sibling "
            "lane seed521-overlay-implementation (pushed commit 18222fe4, not in this "
            "branch) was read: floors under both engines on 8001-8060 and 8101-8160 by the "
            "class draw, and the D054/D069 seeds. D084 gated the frozen worlds of both "
            "designs with the proposed oracle. Not known: any world of the two designs "
            "built by the draft generator, any floor of either engine on such a world, "
            "the draft engine's reading of the arms other than malha_rules on a frozen "
            "pool world, and the census of committed rows. The code below was run on "
            "three seeds of each design (`build --dev`) before this file was written."),
        "sha256": {p: _sha(p) for p in HASHED},
    }


def protocol_in_head() -> bool:
    rel = PROTOCOL.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True,
                       check=False)
    return r.returncode == 0 and PROTOCOL.exists() and r.stdout == PROTOCOL.read_bytes()


# --------------------------------------------------------------------------
# children: one code path, two source trees
# --------------------------------------------------------------------------
_CHILD = r'''
import json, sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
src, op, root, jobs, arms = sys.argv[1], sys.argv[2], Path(sys.argv[3]), \
    json.loads(sys.argv[4]), json.loads(sys.argv[5])
import malha
assert Path(malha.__file__).resolve().is_relative_to(Path(src).resolve()), malha.__file__
from malha.forge import GEN_VERSION
from malha.forge.generator import build_world, emit, world_hash
from malha.eval.arms import run_arm
from malha.eval.scorer import score
from malha.oracle.oracle import agreement, recompute
out = []
for seed, classes, profile in jobs:
    d = root / f"seed{seed}"
    row = {"seed": seed}
    if op == "build":
        try:
            emit(build_world(seed, defect_classes=classes, lexical_profile=profile), d,
                 scan_noise="clean")
        except Exception as e:                      # a refusal is a reading
            out.append({"seed": seed, "refused": f"{type(e).__name__}: {e}"})
            continue
        row["world_hash"] = world_hash(d)
    if not d.exists():
        out.append({"seed": seed, "absent": True})
        continue
    man = json.loads((d / "world.json").read_text())
    defects = json.loads((d / "defects.json").read_text())
    truth = json.loads((d / "truth" / "company.json").read_text())
    receita = Decimal(str(truth.get("receita_bruta_periodo", truth.get("receita_bruta", "0"))))
    ecd, efd = (d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text()
    post = (d / "postings.jsonl").read_text()
    ocr = {p.stem: json.loads(p.read_text()).get("full_text", "")
           for p in sorted((d / "truth" / "ocr_perfect").glob("*.json"))}
    g = agreement(defects, recompute(ecd, efd, post), efd, post, ocr, lexical_profile=profile)
    row.update(signature=man["signature"], gen_version=man["gen_version"],
               gate=[g["total"], g["found"]],
               missed=sorted(p["defect_class"] for p in g["per_defect"] if not p["found"]),
               arms={})
    for arm in arms:
        res = run_arm(arm, d)
        fs = [f.model_dump() for f in res.findings]
        s = score(defects, fs, receita, "neutral")
        row["arms"][arm] = {"tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
                            "loss": s["expected_loss_brl"], "n_findings": len(fs)}
        if arm == "malha_rules":
            row["rules"] = dict(Counter((f.get("detail") or "").split(":")[0] for f in fs))
    out.append(row)
print(json.dumps({"gen_version": GEN_VERSION, "rows": out}))
'''


def _child(src: Path, op: str, root: Path, jobs: list, arms: list[str]) -> dict:
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-c", _CHILD, str(src), op, str(root),
                        json.dumps(jobs), json.dumps(arms)],
                       env=env, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"child ({src}, {op}) failed:\n{r.stderr[-3000:]}")
    return json.loads(r.stdout)


def _j100(world_dir: Path) -> list[dict]:
    """Rows a J100 break sits on, with the row's kind in the filed chart."""
    if not (world_dir / "defects.json").exists():
        return []
    chart = d084.ecd_view((world_dir / "ecd.txt").read_text())["chart"]
    return [{"cod_agl": df["params"]["cod_agl"],
             "kind": chart.get(df["params"]["cod_agl"], {}).get("ind_cta")}
            for df in json.loads((world_dir / "defects.json").read_text())
            if df["defect_class"] == J100_CLASS]


def _defect_key(world_dir: Path) -> str:
    p = world_dir / "defects.json"
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def measure_pool(name: str, rows: list[dict], patched: Path, td: Path) -> dict:
    """The 2x2 of one design: generator (frozen, draft) x engine (frozen, draft)."""
    profile = POOLS[name][1]
    jobs = [[r["seed"], r["defect_classes"], profile] for r in rows]
    frozen = ROOT / "src"
    wf, wd = td / name / "frozen", td / name / "draft"
    out = {"FF": _child(frozen, "build", wf, jobs, ARMS),
           "FD": _child(patched, "score", wf, jobs, ARMS),
           "DD": _child(patched, "build", wd, jobs, ARMS),
           "DF": _child(frozen, "score", wd, jobs, ARMS)}
    seeds = [j[0] for j in jobs]
    out["j100"] = {g: {s: _j100(d / f"seed{s}") for s in seeds}
                   for g, d in (("frozen", wf), ("draft", wd))}
    out["defects_differ"] = sum(_defect_key(wf / f"seed{s}") != _defect_key(wd / f"seed{s}")
                                for s in seeds)
    return out


# --------------------------------------------------------------------------
# readings
# --------------------------------------------------------------------------
def _sum(vals) -> str:
    return str(sum((D(v) for v in vals), D(0)))


def _compare(a_rows: list[dict], b_rows: list[dict], synth: set[int]) -> dict:
    """Per arm: reading `a` (frozen engine) against `b` (draft engine) on the
    same worlds."""
    a = {r["seed"]: r for r in a_rows if "arms" in r}
    b = {r["seed"]: r for r in b_rows if "arms" in r}
    seeds = sorted(set(a) & set(b))
    out = {}
    for arm in ARMS:
        ra, rb = [a[s]["arms"][arm] for s in seeds], [b[s]["arms"][arm] for s in seeds]
        delta = [D(q["loss"]) - D(p["loss"]) for p, q in zip(ra, rb)]
        lower = [s for s, dl in zip(seeds, delta) if dl < 0]
        out[arm] = {
            "worlds_compared": len(seeds),
            "tp_fp_fn_frozen_engine": [sum(p[k] for p in ra) for k in ("tp", "fp", "fn")],
            "tp_fp_fn_draft_engine": [sum(q[k] for q in rb) for k in ("tp", "fp", "fn")],
            "loss_brl_frozen_engine": _sum(p["loss"] for p in ra),
            "loss_brl_draft_engine": _sum(q["loss"] for q in rb),
            "worlds_with_any_difference": sum(p != q for p, q in zip(ra, rb)),
            "worlds_where_fp_differs": sum(p["fp"] != q["fp"] for p, q in zip(ra, rb)),
            "worlds_where_draft_loss_is_higher": sum(dl > 0 for dl in delta),
            "worlds_where_draft_loss_is_lower": len(lower),
            "seeds_where_draft_loss_is_lower": lower,
            "lower_exactly_where_a_synthetic_row_is_broken": set(lower) == synth,
            "per_world_loss_change_brl_min_max": [str(min(delta, default=D(0))),
                                                  str(max(delta, default=D(0)))],
        }
    return out


def _rules_added(a_rows, b_rows) -> dict:
    a = {r["seed"]: Counter(r.get("rules", {})) for r in a_rows}
    tot: Counter = Counter()
    worlds: Counter = Counter()
    for r in b_rows:
        diff = Counter(r.get("rules", {})) - a.get(r["seed"], Counter())
        tot.update(diff)
        worlds.update(diff.keys())
    return {"findings_added_by_rule": dict(sorted(tot.items())),
            "worlds_with_an_added_finding_by_rule": dict(sorted(worlds.items()))}


def _gate(rows: list[dict]) -> dict:
    ok = [r for r in rows if "gate" in r]
    return {"worlds_generated": len(ok),
            "refused": sorted((r["seed"], r["refused"]) for r in rows if "refused" in r),
            "defects_total": sum(r["gate"][0] for r in ok),
            "defects_recovered": sum(r["gate"][1] for r in ok),
            "failing_seeds": sorted(r["seed"] for r in ok if r["gate"][0] != r["gate"][1]),
            "missed_classes": dict(sorted(Counter(c for r in ok for c in r["missed"]).items()))}


def committed_rows() -> list[dict]:
    return [json.loads(ln) for ln in EPISODES.read_text().splitlines() if ln.strip()]


def _anchor(pool: str, ff_rows: list[dict], committed: list[dict]) -> dict:
    mine = {r["seed"]: r for r in ff_rows if "arms" in r}
    out, total, equal = {}, 0, 0
    for arm in ARMS:
        rows = [c for c in committed if c["pool"] == pool and c["noise"] == "clean"
                and c["arm"] == arm and c["seed"] in mine]
        eq = sum(c["world_signature"] == mine[c["seed"]]["signature"]
                 and [c["tp"], c["fp"], c["fn"], c["neutral_loss"]] == [
                     mine[c["seed"]]["arms"][arm][k] for k in ("tp", "fp", "fn", "loss")]
                 for c in rows)
        out[arm] = {"committed_clean_rows": len(rows), "reproduced": eq}
        total, equal = total + len(rows), equal + eq
    out["all"] = {"committed_clean_rows": total, "reproduced": equal}
    return out


def pool_readings(name: str, m: dict, committed: list[dict]) -> dict:
    pool = POOLS[name][0]

    def synth(side: str) -> set[int]:
        return {s for s, rows in m["j100"][side].items() if any(r["kind"] == "S" for r in rows)}

    def j100(side: str) -> dict:
        j = m["j100"][side]
        return {"worlds_with_a_j100_break": sum(bool(v) for v in j.values()),
                "seeds_with_a_break_on_a_synthetic_row": sorted(synth(side)),
                "rows": sorted({r["cod_agl"] for s in synth(side) for r in j[s]
                                if r["kind"] == "S"})}
    ff = {r["seed"]: r for r in m["FF"]["rows"]}
    dd = {r["seed"]: r for r in m["DD"]["rows"]}
    both = [s for s in ff if "world_hash" in ff[s] and "world_hash" in dd.get(s, {})]
    return {
        "committed_pool": pool, "lexical_profile": POOLS[name][1],
        "n_worlds": len(m["FF"]["rows"]),
        "seeds": [m["FF"]["rows"][0]["seed"], m["FF"]["rows"][-1]["seed"]],
        "frozen_generator_worlds": {
            "gen_version": sorted({r["gen_version"] for r in m["FF"]["rows"] if "arms" in r}),
            "committed_rows_reproduced_by_the_frozen_engine": _anchor(
                pool, m["FF"]["rows"], committed),
            "gate_frozen_oracle": _gate(m["FF"]["rows"]),
            "gate_draft_oracle": _gate(m["FD"]["rows"]),
            "j100": j100("frozen"),
            "arms_frozen_engine_against_draft_engine": _compare(
                m["FF"]["rows"], m["FD"]["rows"], synth("frozen")),
            "malha_rules_under_the_draft_engine": _rules_added(m["FF"]["rows"], m["FD"]["rows"]),
        },
        "draft_generator_worlds": {
            "gen_version": sorted({r["gen_version"] for r in m["DD"]["rows"] if "arms" in r}),
            "worlds_compared_with_the_frozen_generator": len(both),
            "worlds_whose_hash_differs_from_the_frozen_generator": sum(
                ff[s]["world_hash"] != dd[s]["world_hash"] for s in both),
            "worlds_whose_defect_file_differs_from_the_frozen_generator": m["defects_differ"],
            "gate_draft_oracle": _gate(m["DD"]["rows"]),
            "gate_frozen_oracle": _gate(m["DF"]["rows"]),
            "j100": j100("draft"),
            "arms_frozen_engine_against_draft_engine": _compare(
                m["DF"]["rows"], m["DD"]["rows"], synth("draft")),
            "malha_rules_under_the_draft_engine": _rules_added(m["DF"]["rows"], m["DD"]["rows"]),
        },
    }


def census(pools: dict, committed: list[dict]) -> dict:
    """Committed rows of the two pools, by what they owe to the frozen engine."""
    out = {}
    for name, p in pools.items():
        cmp_ = p["frozen_generator_worlds"]["arms_frozen_engine_against_draft_engine"]
        moving = sorted(a for a in ARMS if cmp_[a]["worlds_with_any_difference"])
        rows = [c for c in committed if c["pool"] == p["committed_pool"]]
        fed = [c for c in rows if c.get("prepass") in moving]
        out[name] = {
            "committed_rows": len(rows),
            "scripted_arms_whose_clean_reading_moves_under_the_draft_engine": moving,
            "clean_world_arm_rows_that_move": sum(
                cmp_[a]["worlds_with_any_difference"] for a in ARMS),
            "agent_rows": sum(c["arm_kind"] == "api" for c in rows),
            "agent_rows_whose_prepass_is_such_an_arm": len(fed),
            "agent_arms_fed": dict(sorted(Counter(c["arm"] for c in fed).items())),
            "rows_of_arms_not_read_under_the_draft_engine_here": sum(
                c["arm"] not in ARMS and c["arm_kind"] != "api" for c in rows),
        }
    return out


def evidence_from(doc: dict) -> tuple[dict, dict]:
    d099 = json.loads(D099_REPORT.read_text())
    proto = json.loads(PROTOCOL.read_text()) if PROTOCOL.exists() else {"sha256": {}}
    pools = doc["registered_pool_designs"]
    dr = [p["draft_generator_worlds"] for p in pools.values()]
    fr = [p["frozen_generator_worlds"] for p in pools.values()]
    both = [s["arms_frozen_engine_against_draft_engine"] for s in dr + fr]
    ev = {
        "E1_d099_rules_hold": (
            all(d099["protocol"]["verdict"].values())
            and not d099["protocol"]["hashed_files_changed_since_the_protocol"]
            and proto["sha256"].get("results/v3x_seed521/REPORT.json") == _sha(
                "results/v3x_seed521/REPORT.json")),
        "E2_design_pools_pass_the_gate": all(
            s["gate_draft_oracle"]["worlds_generated"] == p["n_worlds"]
            and not s["gate_draft_oracle"]["refused"]
            and s["gate_draft_oracle"]["defects_recovered"]
            == s["gate_draft_oracle"]["defects_total"]
            for s, p in zip(dr, pools.values())),
        "E3_no_new_false_positive": all(
            c["worlds_where_fp_differs"] == 0
            for s in dr for c in s["arms_frozen_engine_against_draft_engine"].values()),
        "E4_floor_moves_only_where_predicted": all(
            c["malha_rules"]["worlds_where_draft_loss_is_higher"] == 0
            and c["malha_rules"]["lower_exactly_where_a_synthetic_row_is_broken"]
            for c in (s["arms_frozen_engine_against_draft_engine"] for s in dr)),
        "E5_engine_blind_arms_unmoved": all(
            c[a]["worlds_with_any_difference"] == 0 for c in both for a in ENGINE_BLIND),
    }
    cen = doc["committed_rows_census"]
    retro = {
        "X1_anchor": all(
            s["committed_rows_reproduced_by_the_frozen_engine"]["all"]["reproduced"]
            == s["committed_rows_reproduced_by_the_frozen_engine"]["all"]["committed_clean_rows"]
            > 0 for s in fr),
        "X2_committed_floor_rows_would_change": sum(
            c["clean_world_arm_rows_that_move"] for c in cen.values()),
        "X3_agent_rows_fed_by_the_frozen_engine": sum(
            c["agent_rows_whose_prepass_is_such_an_arm"] for c in cen.values()),
    }
    return ev, retro


def build_artifact(workers: int, dev: bool) -> dict:
    if not dev and not protocol_in_head():
        raise SystemExit("refusing to build: results/v3x_seed521/ADOPTION_PROTOCOL.json "
                         "must be committed and unchanged in the work tree first")
    designs = {n: d084._design_rows(n)[:3] if dev else d084._design_rows(n) for n in POOLS}
    for n, rows in designs.items():                 # no seed outside a spent range
        lo, hi = SPENT[n]
        assert all(lo <= r["seed"] <= hi for r in rows), n
    committed = committed_rows()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-adopt-", dir=SCRATCH) as td:
        patched = rep.patched_tree(Path(td) / "patched")
        changed = sorted(p.relative_to(patched).as_posix() for p in patched.rglob("*.py")
                         if p.read_bytes() != (ROOT / "src" / p.relative_to(patched)).read_bytes())
        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(designs)))) as ex:
            raw = dict(zip(designs, ex.map(
                lambda n: measure_pool(n, designs[n], patched, Path(td)), designs)))
    doc = {
        "_schema": "malha-v3x-seed521-adoption/1",
        "_note": "Exploratory, post hoc. Worlds of the two registered pool designs are "
                 "rebuilt in scratch and deleted; the draft patch is applied to a copy of "
                 "src/ and src/ is not written. No committed row, gate file or reported "
                 "number is changed, no agent is run, and nothing is conferred on seeds "
                 "601-660 or 701-730 (D056).",
        "lane": LANE, "decision": DECISION,
        "engines": {"frozen": "src/ as committed, in a child interpreter",
                    "draft": "a scratch copy of src/ with migration/gen3_draft/src.patch, "
                             "in a child interpreter",
                    "draft_gen_version": raw[next(iter(raw))]["DD"]["gen_version"],
                    "frozen_gen_version": raw[next(iter(raw))]["FF"]["gen_version"],
                    "files_changed_by_the_patch": changed},
        "arms": ARMS, "loss_profile": "neutral", "scan_noise": "clean",
        "registered_pool_designs": {n: pool_readings(n, raw[n], committed) for n in raw},
        "seeds": {"spent_ranges": SPENT,
                  "ranges_built_here": sorted(POOLS),
                  "seeds_built_outside_a_spent_range": 0,
                  "a_later_registration_must_avoid": sorted(SPENT.values())},
    }
    doc["committed_rows_census"] = census(doc["registered_pool_designs"], committed)
    ev, retro = evidence_from(doc)
    pre = {k: v[0] for k, v in PRECONDITIONS.items()}
    doc["evidence"], doc["retroactive_readings"], doc["preconditions"] = ev, retro, pre
    doc["decision_by_rule"] = decide(ev, retro, pre)
    if not dev:
        proto = json.loads(PROTOCOL.read_text())
        doc["protocol"] = {
            "file": PROTOCOL.relative_to(ROOT).as_posix(),
            "sha256": _sha(PROTOCOL.relative_to(ROOT).as_posix()),
            "hashed_files_changed_since_the_protocol": sorted(
                p for p, h in proto["sha256"].items() if _sha(p) != h),
        }
    return doc


def status() -> dict:
    """What the tree holds now that the artifact does not record: files another
    lane may have added. Printed, never written."""
    mig = ROOT / "migration" / "gen3_draft"
    rpt = OUT_DIR / "migration" / "REPORT.json"
    out = {"gate_patch_drafted": (mig / "gate.patch").exists(),
           "pinned_tests_listed": (mig / "PINNED_TESTS.json").exists(),
           "migration_report_present": rpt.exists(), "migration_rules": None}
    if rpt.exists():
        out["migration_rules"] = json.loads(rpt.read_text()).get("protocol", {}).get("verdict")
    if OUT.exists():
        out["decision_by_rule"] = json.loads(OUT.read_text())["decision_by_rule"]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("protocol")
    sub.add_parser("status")
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=2)
    b.add_argument("--check", action="store_true")
    b.add_argument("--dev", action="store_true")
    b.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    if a.cmd == "status":
        print(_dump(status()), end="")
        return 0
    if a.cmd == "protocol":
        if PROTOCOL.exists():
            print(f"{PROTOCOL.relative_to(ROOT)} exists; it is written once", file=sys.stderr)
            return 1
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
