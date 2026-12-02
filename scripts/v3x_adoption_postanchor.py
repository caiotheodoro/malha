"""The seed-521 adoption rule read again with the registered runner's revenue
input (docs/DECISIONS.md, lane `seed521-adoption-postanchor`).

`results/v3x_seed521/ADOPTION.json` (lane `seed521-adoption-decision`) reports
`X1_anchor: false`: its frozen-on-frozen reading does not reproduce every
committed clean row. The wave-6 verifier traced that to one input. The lane's
child prices a world with `truth/company.json` `receita_bruta_periodo`; the
registered runner (`scripts/run_v2_ablation.py::_world_ctx`) prices it with
`world.json` `truth_fields.receita_bruta`.

This module does not edit `scripts/v3x_adoption.py`, which the adoption
protocol hashes. It imports it, replaces that one input in the child source
(the replacement is asserted to apply exactly once per line), runs the same
2x2 on the same two registered designs, and passes the readings to the same
`decide()`. The child also prices every arm with the lane's input, so one
build gives both views; the lane-input view is compared with the committed
artifact, which shows whether the input is the only difference.

Nothing under src/ is written. No committed row, gate file or reported number
is changed, no agent or API is called, and nothing here is confirmatory:
seeds 601-660 and 701-730 are read as a design check (D056).

  uv run python scripts/v3x_adoption_postanchor.py protocol     # once, then commit
  uv run python scripts/v3x_adoption_postanchor.py build [--workers 2] [--check]
  uv run python scripts/v3x_adoption_postanchor.py build --dev --out <scratch file>
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results" / "v3x_seed521"
OUT = OUT_DIR / "ADOPTION_POSTANCHOR.json"
PROTOCOL = OUT_DIR / "ADOPTION_POSTANCHOR_PROTOCOL.json"
LANE = "seed521-adoption-postanchor"
DECISION = "D122"            # the lane's number; the integration may renumber
D = Decimal


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


ad = _load("v3x_adoption")
LANE_CHILD = ad._CHILD       # kept: the source the committed artifact was built with

# The lines of the lane's child that are replaced, and what replaces them.
# Nothing else of the child differs.
_LANE_LINE = ('    receita = Decimal(str(truth.get("receita_bruta_periodo", '
              'truth.get("receita_bruta", "0"))))\n')
_REGISTERED_LINES = (
    '    receita_lane = Decimal(str(truth.get("receita_bruta_periodo", '
    'truth.get("receita_bruta", "0"))))\n'
    '    receita = Decimal(man["truth_fields"]["receita_bruta"])\n'
    '    row["receita"] = {"registered": str(receita), "lane": str(receita_lane)}\n'
    '    row["loss_lane"] = {}\n')
_SCORE_LINE = '        s = score(defects, fs, receita, "neutral")\n'
_SCORE_BOTH = (_SCORE_LINE
               + '        row["loss_lane"][arm] = score(defects, fs, receita_lane, "neutral")'
               '["expected_loss_brl"]\n')
REPLACEMENTS = [(_LANE_LINE, _REGISTERED_LINES), (_SCORE_LINE, _SCORE_BOTH)]
INPUTS = {
    "lane": {"file": "truth/company.json", "field": "receita_bruta_periodo",
             "read_by": "scripts/v3x_adoption.py (child source)"},
    "registered": {"file": "world.json", "field": "truth_fields.receita_bruta",
                   "read_by": "scripts/run_v2_ablation.py::_world_ctx"},
}
RUNNER_LINE = 'receita = Decimal(manifest["truth_fields"]["receita_bruta"])'

HASHED = ["scripts/v3x_adoption_postanchor.py", "scripts/v3x_adoption.py",
          "scripts/run_v2_ablation.py",
          "results/v3x_seed521/ADOPTION.json",
          "results/v3x_seed521/ADOPTION_PROTOCOL.json",
          "results/v22/episodes_v22.jsonl"]

CHECKS = {
    "A1_anchor_holds_with_the_registered_input": (
        "with world.json truth_fields.receita_bruta as the revenue, the frozen "
        "generator's worlds read by the frozen engine reproduce every committed clean "
        "row of every scripted arm in both designs (X1 of the adoption protocol)"),
    "A2_the_input_is_the_only_difference": (
        "the same build, priced with the lane's input instead, gives exactly the "
        "`registered_pool_designs` and `committed_rows_census` blocks of the committed "
        "results/v3x_seed521/ADOPTION.json"),
    "A3_design_readings_unchanged": (
        "E1-E5 have the same values under the registered input as in the committed "
        "artifact"),
    "A4_loss_moves_only_where_the_fields_differ": (
        "an arm's loss differs between the two inputs only in worlds whose two revenue "
        "fields differ"),
}


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def registered_child() -> str:
    """The lane's child with the revenue input of the registered runner."""
    src = LANE_CHILD
    for old, new in REPLACEMENTS:
        if src.count(old) != 1:
            raise SystemExit("scripts/v3x_adoption.py no longer has the line this script "
                             f"replaces exactly once: {old.strip()!r}")
        src = src.replace(old, new)
    return src


def runner_reads_the_registered_field() -> bool:
    return RUNNER_LINE in (ROOT / "scripts" / "run_v2_ablation.py").read_text()


# --------------------------------------------------------------------------
# protocol
# --------------------------------------------------------------------------
def protocol_doc() -> dict:
    return {
        "_schema": "malha-v3x-seed521-adoption-postanchor-protocol/1",
        "lane": LANE, "decision": DECISION,
        "status": "exploratory, post hoc, not confirmatory",
        "rule": {
            "source": "scripts/v3x_adoption.py::decide and "
                      "results/v3x_seed521/ADOPTION_PROTOCOL.json, both unchanged; this "
                      "file adds no rule for the three questions and rewords none",
            "adoption_protocol_sha256": _sha("results/v3x_seed521/ADOPTION_PROTOCOL.json"),
        },
        "the_one_change": {
            "inputs": INPUTS,
            "child_source_sha256": {
                "lane": hashlib.sha256(LANE_CHILD.encode()).hexdigest(),
                "registered": hashlib.sha256(registered_child().encode()).hexdigest()},
            "lines_replaced": [{"was": a, "is": b} for a, b in REPLACEMENTS],
        },
        "checks": CHECKS,
        "if_a_check_fails": {
            "A1": "the anchor is still not explained; `retroactive_use.on_evidence` stays "
                  "'not interpreted' and this lane says so",
            "A2": "the committed artifact differs from this build in more than the input; "
                  "the corrected readings are reported but not offered as a replacement "
                  "for it",
            "A3": "the verdicts are what decide() returns on the new readings; a reject "
                  "or withdraw is reported as such",
            "A4": "the difference is listed by seed and arm and left unexplained",
        },
        "what_this_confers": "nothing on seeds 601-660 and 701-730 (D056), and no "
                             "adoption: P1-P4 of the adoption protocol are read as the "
                             "lane wrote them and none can become true here",
        "what_was_known_when_this_was_written": (
            "The committed results/v3x_seed521/ADOPTION.json was read. The wave-6 "
            "verifier's report was read: it names the two fields, says they differ in "
            "some worlds of both designs, and reports that on one confirmatory seed the "
            "frozen scorer returns the committed losses of file_as_is and "
            "flag_everything with the registered field. So A1 and A4 are expected to "
            "hold and were observed by someone else on one seed before this file was "
            "written. Not known: the anchor over all rows with the registered input, "
            "whether the lane-input view of a fresh build equals the committed artifact "
            "(A2), and E1-E5 under the registered input (A3). The code below was run on "
            "three seeds of each design (`build --dev`) before this file was written; "
            "none of those seeds is the one the verifier names."),
        "sha256": {p: _sha(p) for p in HASHED},
    }


def protocol_in_head() -> bool:
    rel = PROTOCOL.relative_to(ROOT).as_posix()
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True,
                       check=False)
    return r.returncode == 0 and PROTOCOL.exists() and r.stdout == PROTOCOL.read_bytes()


# --------------------------------------------------------------------------
# build
# --------------------------------------------------------------------------
def lane_view(raw: dict) -> dict:
    """The same measurement with every arm's loss as the lane's input prices it."""
    out = copy.deepcopy(raw)
    for m in out.values():
        for q in ("FF", "FD", "DD", "DF"):
            for r in m[q]["rows"]:
                for arm, loss in r.get("loss_lane", {}).items():
                    r["arms"][arm]["loss"] = loss
    return out


def revenue_readings(raw: dict) -> dict:
    out = {}
    for name, m in raw.items():
        per_gen = {}
        for gen, quads in (("frozen_generator_worlds", ("FF", "FD")),
                           ("draft_generator_worlds", ("DD", "DF"))):
            rows = [r for r in m[quads[0]]["rows"] if "receita" in r]
            differ = sorted(r["seed"] for r in rows
                            if D(r["receita"]["registered"]) != D(r["receita"]["lane"]))
            moved: dict[str, dict] = {}
            for q in quads:
                for r in m[q]["rows"]:
                    for arm, lane_loss in r.get("loss_lane", {}).items():
                        if D(lane_loss) != D(r["arms"][arm]["loss"]):
                            moved.setdefault(str(r["seed"]), {}).setdefault(arm, {})[
                                "frozen_engine" if q in ("FF", "DF") else "draft_engine"] = {
                                    "registered_input": r["arms"][arm]["loss"],
                                    "lane_input": lane_loss}
            per_gen[gen] = {
                "worlds": len(rows),
                "worlds_whose_two_revenue_fields_differ": len(differ),
                "seeds_whose_two_revenue_fields_differ": differ,
                "revenue_by_seed_where_they_differ": {
                    str(r["seed"]): r["receita"] for r in rows if r["seed"] in differ},
                "worlds_where_an_arm_loss_depends_on_the_input": len(moved),
                "arm_losses_that_depend_on_the_input": dict(
                    sorted(moved.items(), key=lambda kv: int(kv[0]))),
                "every_such_world_has_differing_fields": all(
                    int(s) in differ for s in moved),
            }
        out[name] = per_gen
    return out


def _paths(a, b, at: str = "") -> list[str]:
    """Paths at which two JSON values differ (leaves only)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{at}.{k}" if at else k)
            else:
                out += _paths(a[k], b[k], f"{at}.{k}" if at else k)
        return out
    return [] if a == b else [at]


def migration_files() -> dict:
    """Files of lane `seed521-overlay-implementation`, as the tree holds them.
    Reported; the adoption rule does not count them."""
    mig = ROOT / "migration" / "gen3_draft"
    rpt, pro = OUT_DIR / "migration" / "REPORT.json", OUT_DIR / "migration" / "PROTOCOL.json"
    out = {"gate_patch_drafted": (mig / "gate.patch").exists(),
           "pinned_tests_listed": (mig / "PINNED_TESTS.json").exists(),
           "migration_report_present": rpt.exists(),
           "counted_by_the_rule": False}
    if rpt.exists() and pro.exists():
        out["migration_rules"] = json.loads(rpt.read_text())["protocol"]["verdict"]
        out["files_hashed_by_the_migration_protocol_that_differ_in_this_tree"] = sorted(
            p for p, h in json.loads(pro.read_text())["sha256"].items()
            if not (ROOT / p).exists() or _sha(p) != h)
    return out


def assemble(raw: dict, committed_rows: list[dict]) -> dict:
    """The blocks `scripts/v3x_adoption.py` derives from a measurement."""
    doc = {"registered_pool_designs": {
        n: ad.pool_readings(n, raw[n], committed_rows) for n in raw}}
    doc["committed_rows_census"] = ad.census(doc["registered_pool_designs"], committed_rows)
    ev, retro = ad.evidence_from(doc)
    pre = {k: v[0] for k, v in ad.PRECONDITIONS.items()}
    doc["evidence"], doc["retroactive_readings"], doc["preconditions"] = ev, retro, pre
    doc["decision_by_rule"] = ad.decide(ev, retro, pre)
    return doc


def measure(workers: int, dev: bool) -> dict:
    designs = {n: ad.d084._design_rows(n)[:3] if dev else ad.d084._design_rows(n)
               for n in ad.POOLS}
    for n, rows in designs.items():                 # no seed outside a spent range
        lo, hi = ad.SPENT[n]
        assert all(lo <= r["seed"] <= hi for r in rows), n
    ad.SCRATCH.mkdir(parents=True, exist_ok=True)
    ad._CHILD = registered_child()
    try:
        with tempfile.TemporaryDirectory(prefix="x521-postanchor-", dir=ad.SCRATCH) as td:
            patched = ad.rep.patched_tree(Path(td) / "patched")
            with ThreadPoolExecutor(max_workers=max(1, min(workers, len(designs)))) as ex:
                return dict(zip(designs, ex.map(
                    lambda n: ad.measure_pool(n, designs[n], patched, Path(td)), designs)))
    finally:
        ad._CHILD = LANE_CHILD


def build_artifact(workers: int, dev: bool) -> dict:
    if not dev and not protocol_in_head():
        raise SystemExit("refusing to build: results/v3x_seed521/"
                         "ADOPTION_POSTANCHOR_PROTOCOL.json must be committed and "
                         "unchanged in the work tree first")
    if not runner_reads_the_registered_field():
        raise SystemExit("scripts/run_v2_ablation.py no longer reads "
                         "world.json truth_fields.receita_bruta in _world_ctx")
    raw = measure(workers, dev)
    committed_rows = ad.committed_rows()
    doc = assemble(raw, committed_rows)
    lane = assemble(lane_view(raw), committed_rows)
    before = json.loads(ad.OUT.read_text())
    revenue = revenue_readings(raw)
    blocks = ("registered_pool_designs", "committed_rows_census", "evidence",
              "retroactive_readings", "preconditions", "decision_by_rule")
    lane_diff = [p for b in blocks for p in _paths(before[b], lane[b], b)]
    checks = {
        "A1_anchor_holds_with_the_registered_input":
            bool(doc["retroactive_readings"]["X1_anchor"]),
        "A2_the_input_is_the_only_difference": None if dev else not lane_diff,
        "A3_design_readings_unchanged": doc["evidence"] == before["evidence"],
        "A4_loss_moves_only_where_the_fields_differ": all(
            g["every_such_world_has_differing_fields"]
            for p in revenue.values() for g in p.values()),
    }
    doc.update({
        "_schema": "malha-v3x-seed521-adoption-postanchor/1",
        "_note": "Exploratory, post hoc. The measurement of results/v3x_seed521/"
                 "ADOPTION.json repeated with the revenue input of the registered runner; "
                 "scripts/v3x_adoption.py and its protocol are unchanged and decide() is "
                 "the same function. Worlds are rebuilt in scratch and deleted; src/ is "
                 "not written. No committed row, gate file or reported number is changed, "
                 "no agent is run, nothing is adopted, and nothing is conferred on seeds "
                 "601-660 or 701-730 (D056). ADOPTION.json is not replaced by this file.",
        "lane": LANE, "decision": DECISION,
        "arms": ad.ARMS, "loss_profile": "neutral", "scan_noise": "clean",
        "revenue_input": {
            "used_here": INPUTS["registered"], "used_by_the_committed_artifact": INPUTS["lane"],
            "child_source_sha256": {
                "lane": hashlib.sha256(LANE_CHILD.encode()).hexdigest(),
                "registered": hashlib.sha256(registered_child().encode()).hexdigest()},
            "by_design": revenue,
        },
        "against_the_committed_artifact": {
            "file": ad.OUT.relative_to(ROOT).as_posix(),
            "sha256": _sha(ad.OUT.relative_to(ROOT).as_posix()),
            "lane_input_view_of_this_build": {
                "paths_that_differ_from_the_committed_artifact": lane_diff,
                "decision_by_rule": lane["decision_by_rule"],
                "retroactive_readings": lane["retroactive_readings"],
            },
            "registered_input_against_committed": {
                "paths_that_differ": [p for b in blocks for p in _paths(before[b], doc[b], b)],
                "retroactive_readings": {"committed": before["retroactive_readings"],
                                         "here": doc["retroactive_readings"]},
                "evidence": {"committed": before["evidence"], "here": doc["evidence"]},
                "decision_by_rule": {"committed": before["decision_by_rule"],
                                     "here": doc["decision_by_rule"]},
                "verdicts_changed": sorted(
                    q for q in doc["decision_by_rule"]
                    if doc["decision_by_rule"][q]["verdict"]
                    != before["decision_by_rule"][q]["verdict"]),
            },
        },
        "checks": checks,
        "migration_files_in_this_tree": migration_files(),
        "seeds": {"spent_ranges": ad.SPENT, "ranges_built_here": sorted(ad.POOLS),
                  "seeds_built_outside_a_spent_range": 0},
    })
    if not dev:
        proto = json.loads(PROTOCOL.read_text())
        ap = json.loads(ad.PROTOCOL.read_text())
        doc["protocol"] = {
            "file": PROTOCOL.relative_to(ROOT).as_posix(),
            "sha256": _sha(PROTOCOL.relative_to(ROOT).as_posix()),
            "checks": len(checks), "checks_passed": sum(v is True for v in checks.values()),
            "hashed_files_changed_since_the_protocol": sorted(
                p for p, h in proto["sha256"].items() if _sha(p) != h),
            "files_hashed_by_the_adoption_protocol_that_differ_in_this_tree": sorted(
                p for p, h in ap["sha256"].items() if _sha(p) != h),
        }
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("protocol")
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=2)
    b.add_argument("--check", action="store_true")
    b.add_argument("--dev", action="store_true")
    b.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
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
