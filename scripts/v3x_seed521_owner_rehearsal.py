"""Seed 521: the lineage as one ledger, the owner's `run` executed and attacked
in scratch clones, and a guarded `execute` (post hoc, lane
`seed521-rootcause-owner-rehearsal`).

D162 left an owner package whose `run` had been exercised only as a refusal.
This script does three things and adopts nothing:

L. Reads the committed seed-521 artifacts, oldest first, as one chain from the
   legacy gate failure to the owner package. Each link is a relation between
   fields of two committed files, and each has a control: a copy of the files
   with one field changed, on which the link must stop holding.
E. Makes a scratch clone, writes a scratch owner file and a scratch dated
   entry there (never here), and calls `run` of
   `scripts/v3x_seed521_owner_package.py` and `execute` of this script on the
   same cases: controls that must go through and attacks that must not. What
   `run` lets through is recorded as it is.
J. Walks `P_patch` to its end in the clone: `execute`, the protocol committed,
   the build of record by the patched file on disk, the comparison with the
   registered-input reading, and the rollback by `git revert`.

    uv run python scripts/v3x_seed521_owner_rehearsal.py build [--workers 2] [--check]
    uv run python scripts/v3x_seed521_owner_rehearsal.py check
    uv run python scripts/v3x_seed521_owner_rehearsal.py entry-lines --option <option>
    uv run python scripts/v3x_seed521_owner_rehearsal.py preflight --option <option> [--rollback]
    uv run python scripts/v3x_seed521_owner_rehearsal.py execute --option <option> [--rollback]

`preflight` writes nothing and exits 0 (`go`) or 2 (`no_go`). `execute` is
`preflight`, then `run_in_tree` of the D162 script (for `P_patch` forward the
same two actions with the protocol text taken first), then a reading of what
the tree holds. No generator, loss, scorer or rule is defined here.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "v3x_seed521" / "OWNER_REHEARSAL.json"
NOTE = ROOT / "docs" / "V3X_SEED521_OWNER_REHEARSAL.md"
LANE = "seed521-rootcause-owner-rehearsal"
DECISION = "D166"            # the lane's number; the integration may renumber
SELF = "scripts/v3x_seed521_owner_rehearsal.py"
SCRATCH_DATE = "2031-01-02"  # the date of every scratch entry; no real entry carries it
SCRATCH_BY = "scratch rehearsal; not the owner"
FOCUS = "521"


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


pk = _load("v3x_seed521_owner_package")
ad, ln = pk.ad, pk.ln
PACKAGE = pk.OUT.relative_to(ROOT).as_posix()
OWNER_FILE = pk.OWNER_DECISION.relative_to(ROOT).as_posix()
SCRIPT, PATCH, SRC_PATCH, GATE_PATCH = pk.SCRIPT, pk.PATCH, pk.SRC_PATCH, pk.GATE_PATCH
DECISIONS, CORRECTED, CORRECTED_PROTOCOL = pk.DECISIONS, pk.CORRECTED, pk.CORRECTED_PROTOCOL
GATE_FILE = "src/malha/forge/gate.py"
LEGACY = "results/repro/legacy_v2_seed521_diagnosis.json"
DESIGN = "results/v3_design/seed521_design.json"
OVERLAY = "results/v3x_seed521/REPORT.json"
MIGRATION = "results/v3x_seed521/migration/REPORT.json"
CHAIN = [LEGACY, DESIGN, OVERLAY, MIGRATION, pk.ADOPTION, pk.ANCHOR, pk.POSTANCHOR, pk.LINEAGE,
         PACKAGE]
HASHED = [SELF, pk.SELF, SCRIPT, "scripts/v3x_adoption_lineage.py", "scripts/frozen_base.py",
          PATCH, SRC_PATCH, GATE_PATCH, pk.ADOPTION_PROTOCOL,
          pk.PROTOCOL_DRAFT.relative_to(ROOT).as_posix()] + CHAIN
SPARSE = pk.SPARSE + ["/docs/DECISIONS.md", "/docs/V3X_SEED521_OWNER_PACKAGE.md"]
J100 = "j100_vs_i155_break"

_sha, _sha_text, _dump, _json = pk._sha, pk._sha_text, pk._dump, pk._json


# --------------------------------------------------------------------------
# L. the lineage as one ledger over the committed artifacts
# --------------------------------------------------------------------------
def _get(doc, path: str):
    for k in path.split("/"):
        doc = doc[int(k)] if isinstance(doc, list) else doc[k]
    return doc


def _put(doc, path: str, value) -> None:
    keys = path.split("/")
    for k in keys[:-1]:
        doc = doc[int(k)] if isinstance(doc, list) else doc[k]
    doc[int(keys[-1]) if isinstance(doc, list) else keys[-1]] = value


def _legacy_trees(leg: dict) -> list[str]:
    return sorted(t for t in leg["focus"]["by_tree"] if t != "worktree")


def _l1(d):
    f = d[LEGACY]["focus"]["by_tree"]
    rows = d[LEGACY]["focus"]["committed_legacy_rows"]["j100_cod_agl"]
    return all(f[t]["gate"]["agreement_is_one"] and f[t]["defects_equal_committed_legacy_rows"]
               and [j["cod_agl"] for j in f[t]["j100_defects"]] == rows
               and all(j["row_is_analytic_account"] and j["recovered_by_oracle"]
                       for j in f[t]["j100_defects"]) for t in _legacy_trees(d[LEGACY]))


def _l2(d):
    w = d[LEGACY]["focus"]["by_tree"]["worktree"]
    return (not w["gate"]["agreement_is_one"] and w["gate"]["missed_classes"] == [J100]
            and len(w["j100_defects"]) == 1 and not w["j100_defects"][0]["row_is_analytic_account"]
            and not w["j100_defects"][0]["recovered_by_oracle"]
            and [m["cod_agl"] for m in w["aggregate_rollup_mismatches"]]
            == [w["j100_defects"][0]["cod_agl"]]
            and d[LEGACY]["legacy_pool_501_530"]["worktree"]["gate_failing_seeds"] == [int(FOCUS)])


def _l3(d):
    f = d[LEGACY]["focus"]
    c = f["counterfactual_without_the_extra_draw"]
    at = {f["by_tree"][t]["first_rng_divergence_from_worktree"]["draw"]
          for t in _legacy_trees(d[LEGACY])}
    return (c["run"] and at == {c["diverted_draw"]} and c["gate"]["agreement_is_one"]
            and c["j100_cod_agl_equals_committed_legacy_rows"]
            and len(f["by_tree"]["worktree"]["injection_rng_draws"])
            == 1 + len(f["by_tree"][_legacy_trees(d[LEGACY])[0]]["injection_rng_draws"]))


def _l4(d):
    s = d[DESIGN]["per_class_streams"]["focus_seed_521"]
    w = d[LEGACY]["focus"]["by_tree"]["worktree"]
    return (s["classes"] == w["defect_classes"]
            and s["shared_stream"]["j100_row"] == w["j100_defects"][0]["cod_agl"]
            and s["per_class_streams"]["j100_row"] == s["per_class_streams"]["j100_row_after_edit"]
            and s["per_class_streams"]["j100_row"] != s["shared_stream"]["j100_row"])


def _l5(d):
    g = d[DESIGN]["aggregate_invariant"]["gates"]
    return (all(v["proposed_oracle"]["failing_seeds"] == [] for v in g.values())
            and any(v["frozen_oracle"]["failing_seeds"] for v in g.values())
            and d[DESIGN]["aggregate_invariant"]["maps_to_class"] == J100)


def _l6(d):
    o = d[OVERLAY]["d054_d069_seeds_design_check"]
    w = d[LEGACY]["focus"]["by_tree"]["worktree"]["j100_defects"][0]
    u = o["seed_521_under_the_overlay"]
    s = d[DESIGN]["per_class_streams"]["focus_seed_521"]
    return (o[FOCUS]["frozen_generator_row"] == w["cod_agl"]
            and not o[FOCUS]["frozen_oracle"]["j100_break_recovered"]
            and o[FOCUS]["overlay_oracle"]["j100_break_recovered"]
            and o[FOCUS]["overlay_oracle"]["j100_findings"]
            == [f"{d[DESIGN]['aggregate_invariant']['rule_id']}:{w['cod_agl']}"]
            and u["j100_row"] == u["j100_row_after_edit"] == s["per_class_streams"]["j100_row"]
            and u["classes_of_the_frozen_world_passed_explicitly"] == s["classes"])


def _l7(d):
    v = d[OVERLAY]["protocol"]
    return (v["rules"] == v["rules_passed"] == len(v["verdict"]) and all(v["verdict"].values())
            and v["hashed_files_changed_since_the_protocol"] == [])


def _l8(d):
    m = d[MIGRATION]["d054_d069_seeds_design_check"]["per_seed"][FOCUS]
    w = d[LEGACY]["focus"]["by_tree"]["worktree"]["j100_defects"][0]
    return ([r["cod_agl"] for r in m["j100_rows_broken"]] == [w["cod_agl"]]
            and m["malha_rules_patched_engine"]["tp"] == m["malha_rules_frozen_engine"]["tp"] + 1
            and m["malha_rules_patched_engine"]["fn"] == m["malha_rules_frozen_engine"]["fn"] - 1
            and sorted(d[MIGRATION]["d054_d069_seeds_design_check"]["seeds"])
            == sorted(int(k) for k in d[OVERLAY]["d054_d069_seeds_design_check"] if k.isdigit()))


def _l9(d):
    a = d[pk.ADOPTION]
    return (all(a["evidence"].values()) and a["retroactive_readings"]["X1_anchor"] is False
            and a["decision_by_rule"]["src_adoption_now"]["verdict"] == "defer"
            and a["decision_by_rule"]["retroactive_use"]["verdict"] == "reject"
            and a["decision_by_rule"] == ad.decide(a["evidence"], a["retroactive_readings"],
                                                   a["preconditions"])
            and not any(a["seeds"]["spent_ranges"][n][0] <= int(FOCUS)
                        <= a["seeds"]["spent_ranges"][n][1]
                        for n in a["seeds"]["ranges_built_here"])
            and any(lo <= int(FOCUS) <= hi for lo, hi in a["seeds"]["spent_ranges"].values()))


def _l10(d):
    c, a = d[pk.ANCHOR], d[pk.ADOPTION]
    return (c["cause_established_as_the_revenue_field"] and c["X1_anchor"]["with_the_registered_field"]
            and c["X1_anchor"]["recorded_in_the_adoption_artifact"]
            == a["retroactive_readings"]["X1_anchor"] == c["X1_anchor"]["as_built_here"]
            and c["artifact_of_record"]["decision_by_rule"] == a["decision_by_rule"])


def _l11(d):
    p, a, c = d[pk.POSTANCHOR], d[pk.ADOPTION], d[pk.ANCHOR]
    return (p["retroactive_readings"]["X1_anchor"] is True and p["evidence"] == a["evidence"]
            and p["decision_by_rule"] == c["rule_on_the_registered_field_reading"]["decision_by_rule"]
            and {k: v["verdict"] for k, v in p["decision_by_rule"].items()}
            == {k: v["verdict"] for k, v in a["decision_by_rule"].items()})


def _l12(d):
    x = d[pk.LINEAGE]
    leaves = x["X_leaves_of_ADOPTION_against_the_registered_input"]
    return (x["closure"]["all_hold"] and all(x["closure"]["checks"].values())
            and x["adopted_here"] == [] and leaves["leaves_not_explained"] == []
            and leaves["leaves_that_differ"] == leaves["leaves_explained"] > 0)


def _l13(d):
    k, x = d[PACKAGE], d[pk.LINEAGE]
    w = k["W_whole_designs"]
    return (k["closure"]["all_hold"] and all(k["closure"]["checks"].values())
            and w["committed_child"]["build_is_ADOPTION_json_byte_for_byte"]
            and w["draft_child"]["every_block_equals_ADOPTION_POSTANCHOR"]
            and w["draft_child"]["decision_by_rule"] == d[pk.POSTANCHOR]["decision_by_rule"]
            and w["draft_child"]["leaves_that_differ_from_ADOPTION_json"]
            == x["X_leaves_of_ADOPTION_against_the_registered_input"]["leaves_that_differ"]
            and w["cell_by_cell"]["worlds_outside_the_reached_ones_with_a_moved_cell"] == []
            and k["adopted_here"] == [])


# name, what it says, the files it reads, the function, the control: (file, path, value)
LINKS = [
    ("L01_legacy_trees_put_the_break_on_an_analytic_row_and_pass_the_gate",
     ("under every legacy source tree seed 521 carries the committed defects, its J100 break "
     "sits on an analytic account and the oracle recovers it"), [LEGACY], _l1,
     (LEGACY, "focus/committed_legacy_rows/j100_cod_agl/0", "1")),
    ("L02_this_tree_puts_it_on_an_aggregate_row_the_frozen_oracle_does_not_read",
     ("under this tree's generator the same seed and classes put the break on a row that is "
     "not an analytic account, the oracle misses that class only, and 521 is the one seed of "
     "501-530 that fails"), [LEGACY], _l2,
     (LEGACY, "focus/by_tree/worktree/j100_defects/0/row_is_analytic_account", True)),
    ("L03_first_cause_one_more_draw_on_the_shared_stream",
     ("every legacy tree first differs from this tree at the same draw, this tree takes one "
     "draw more, and with that draw removed the legacy row and a passing gate come back"),
     [LEGACY], _l3,
     (LEGACY, "focus/counterfactual_without_the_extra_draw/gate/agreement_is_one", False)),
    ("L04_the_design_reproduces_the_row_and_per_class_streams_remove_the_dependence",
     ("the D084 design reads the same classes and the same shared-stream row, and its "
     "per-class streams give a row that an edit of another class does not move"),
     [LEGACY, DESIGN], _l4,
     (DESIGN, "per_class_streams/focus_seed_521/shared_stream/j100_row", "1.01.02")),
    ("L05_second_cause_the_oracle_reads_no_aggregate_row_and_the_proposed_rule_does",
     ("the frozen oracle fails seeds of the design pools on this class and the proposed "
     "aggregate rule fails none"), [DESIGN], _l5,
     (DESIGN, "aggregate_invariant/gates/confirmatory_601_660/proposed_oracle/failing_seeds",
      [635])),
    ("L06_the_overlay_recovers_the_break_on_the_row_the_diagnosis_names",
     ("the D099 overlay finds the break of seed 521 on the row the diagnosis names, with the "
     "rule the design names, and its own streams give the design's row"),
     [LEGACY, DESIGN, OVERLAY], _l6,
     (OVERLAY, "d054_d069_seeds_design_check/521/frozen_generator_row", "1.01")),
    ("L07_the_overlay_passed_every_rule_of_its_protocol",
     "every rule of the overlay's protocol passed and no hashed file changed", [OVERLAY], _l7,
     (OVERLAY, "protocol/verdict/R5_draw_isolation", False)),
    ("L08_the_drafted_patch_recovers_it_in_the_engine",
     ("under the drafted engine the rule arm finds one defect more of seed 521 and misses one "
     "fewer, on the same row, for the seeds the overlay checked"), [LEGACY, OVERLAY, MIGRATION],
     _l8, (MIGRATION, "d054_d069_seeds_design_check/per_seed/521/malha_rules_patched_engine/tp",
           1)),
    ("L09_the_adoption_rule_defers_and_its_anchor_reads_false",
     ("the adoption artifact's evidence holds, its verdicts are what decide() returns, its "
     "anchor reads false, and seed 521 is in a spent range it does not build"), [pk.ADOPTION], _l9,
     (pk.ADOPTION, "retroactive_readings/X1_anchor", True)),
    ("L10_the_false_anchor_is_the_revenue_field",
     ("the anchor is false as built and true with the registered field, and the cause record "
     "quotes the artifact of record"), [pk.ADOPTION, pk.ANCHOR], _l10,
     (pk.ANCHOR, "X1_anchor/with_the_registered_field", False)),
    ("L11_with_the_registered_input_no_verdict_moves",
     ("the registered-input reading has the anchor true, the same evidence and the same three "
     "verdicts"), [pk.ADOPTION, pk.ANCHOR, pk.POSTANCHOR], _l11,
     (pk.POSTANCHOR, "decision_by_rule/src_adoption_now/verdict", "adopt")),
    ("L12_every_leaf_that_differs_is_explained",
     "the D152 lineage closes and explains every leaf at which the two readings differ",
     [pk.LINEAGE], _l12,
     (pk.LINEAGE, "X_leaves_of_ADOPTION_against_the_registered_input/leaves_not_explained", ["x"])),
    ("L13_the_whole_design_build_restates_it_and_nothing_is_adopted",
     ("the D162 package closes, rebuilt the artifact of record, and its draft build is the "
     "registered-input reading with the leaf count D152 explains"),
     [pk.POSTANCHOR, pk.LINEAGE, PACKAGE], _l13,
     (PACKAGE, "W_whole_designs/cell_by_cell/worlds_outside_the_reached_ones_with_a_moved_cell",
      [601])),
]


def _held(fn, docs) -> bool:
    try:
        return bool(fn(docs))
    except (KeyError, IndexError, TypeError, ValueError):
        return False


def ledger_part() -> dict:
    docs = {f: _json(f) for f in CHAIN}
    rows = []
    for name, what, files, fn, (cf, cpath, cval) in LINKS:
        holds = _held(fn, docs)
        mutated = copy.deepcopy(docs)
        before = _get(mutated[cf], cpath)
        _put(mutated[cf], cpath, cval)
        stops = holds and before != cval and not _held(fn, mutated)
        rows.append({"link": name, "what": what, "reads": files, "holds": holds,
                     "control": {"file": cf, "field": cpath,
                                 "the_link_stops_holding_when_it_is_changed": stops}})
    leg, w = docs[LEGACY]["focus"], docs[LEGACY]["focus"]["by_tree"]["worktree"]
    return {
        "what": "relations between fields of committed artifacts; no world is built here and "
                "every figure below is read from the file named",
        "artifacts": [{"file": f, "sha256": _sha(f)} for f in CHAIN],
        "links": rows,
        "every_link_holds": all(r["holds"] for r in rows),
        "every_control_stops_its_link": all(
            r["control"]["the_link_stops_holding_when_it_is_changed"] for r in rows),
        "seed_521_read_from_the_artifacts": {
            "classes": w["defect_classes"],
            "row_under_the_legacy_trees": leg["committed_legacy_rows"]["j100_cod_agl"],
            "legacy_trees": _legacy_trees(docs[LEGACY]),
            "row_under_this_tree": [j["cod_agl"] for j in w["j100_defects"]],
            "draw_at_which_the_streams_first_differ":
                leg["counterfactual_without_the_extra_draw"]["diverted_draw"],
            "row_under_per_class_streams":
                docs[DESIGN]["per_class_streams"]["focus_seed_521"]["per_class_streams"]["j100_row"],
            "rule_that_recovers_it": docs[DESIGN]["aggregate_invariant"]["rule_id"],
            "rule_arm_frozen_engine":
                docs[MIGRATION]["d054_d069_seeds_design_check"]["per_seed"][FOCUS]
                ["malha_rules_frozen_engine"],
            "rule_arm_drafted_engine":
                docs[MIGRATION]["d054_d069_seeds_design_check"]["per_seed"][FOCUS]
                ["malha_rules_patched_engine"]},
        "two_causes_and_one_side_finding": [
            ("first cause (L03): the frozen generator draws classes and every injector from one "
            "stream, and gen 2.2 takes one draw more than the legacy trees, so the J100 "
            "injector of seed 521 lands on another row"),
            ("second cause (L05): that row is an aggregate, and the frozen oracle's J100 rule "
            "reads analytic rows only; the break is in the books and is not recovered"),
            ("side finding (L10): the false anchor of the adoption build is neither; it is the "
            "revenue field the build's child read (D124, D152)")],
        "what_the_ledger_does_not_show": [
            ("that an artifact is what its script writes now: each has its own check target, "
            "named in the rendering; this ledger reads the committed bytes"),
            "anything under mild_scan or noisy_scan, any agent arm, any profile but neutral",
            ("that the legacy world of seed 521 can be rebuilt on this platform; the diagnosis "
            "artifact is read, not rebuilt")],
    }


# --------------------------------------------------------------------------
# The guarded reading: facts of a tree, and a pure judgement of them
# --------------------------------------------------------------------------
def _git(*a: str, cwd: Path = ROOT) -> tuple[int, str]:
    r = subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=False)
    return r.returncode, r.stdout


def entry_body(text: str, entry: str) -> str | None:
    m = [m for m in re.finditer(r"^## (D\d+)\b.*$", text, re.MULTILINE)]
    hit = [i for i, h in enumerate(m) if h.group(1) == entry]
    if len(hit) != 1:
        return None
    end = m[hit[0] + 1].start() if hit[0] + 1 < len(m) else len(text)
    return text[m[hit[0]].end():end]


def entry_lines(option: str, package_sha256: str, owner_sha256: str, shas: dict) -> list[str]:
    """The lines the owner's dated entry must carry, each a line of its own."""
    out = [(f"Seed-521 owner decision: {option}; package {package_sha256}; "
           f"owner file {owner_sha256}")]
    if option == "P_patch":
        out.append(f"Hashed file that changes: {SCRIPT}; patch {shas[PATCH]}")
    if option == "G_adopt_gen3":
        out.append(f"Authorises the edit under src/: {SRC_PATCH} {shas[SRC_PATCH]}; "
                   f"{GATE_PATCH} {shas[GATE_PATCH]}")
    return out


def facts() -> dict:
    """What this tree holds. Reads files and asks git; writes nothing."""
    owner = ROOT / OWNER_FILE
    dec = None
    if owner.exists():
        try:
            dec = json.loads(owner.read_text())
        except ValueError:
            dec = "unreadable"
    text = (ROOT / DECISIONS).read_text()
    proto = _json(pk.ADOPTION_PROTOCOL)["sha256"]
    pins = _json(PACKAGE)["sha256"] if (ROOT / PACKAGE).exists() else {}
    patches = [PATCH, SRC_PATCH, GATE_PATCH]
    head = lambda rel: _git("show", f"HEAD:{rel}")
    dirty = lambda *rel: [x for x in _git("status", "--porcelain", "--untracked-files=all", "--",
                                          *rel)[1].splitlines() if x]
    src_files = sorted(set(pk._patch_files(SRC_PATCH)) | set(pk._patch_files(GATE_PATCH)))
    return {
        "d162_state": pk.owner_state(dec if isinstance(dec, dict) or dec is None else {},
                                     pk.applied_now(), text,
                                     _sha(PACKAGE) if (ROOT / PACKAGE).exists() else ""),
        "applied": pk.applied_now(),
        "owner_file_sha256": _sha(OWNER_FILE) if owner.exists() else None,
        "owner_file_differs_from_head": bool(dirty(OWNER_FILE)) or head(OWNER_FILE)[0] != 0,
        "decisions_differ_from_head": bool(dirty(DECISIONS)),
        "entry_body": entry_body(text, str(dec.get("decisions_entry") or ""))
        if isinstance(dec, dict) else None,
        "package_sha256": _sha(PACKAGE) if (ROOT / PACKAGE).exists() else None,
        "package_differs_from_head": bool(dirty(PACKAGE)),
        "patch_sha256": {p: _sha(p) if (ROOT / p).exists() else None for p in patches},
        "patch_sha256_pinned_by_the_package": {p: pins.get(p) for p in patches},
        "apply_check_exit": {p: subprocess.run(["git", "apply", "--check", p], cwd=ROOT,
                                               capture_output=True, check=False).returncode
                             for p in patches},
        "script_status": dirty(SCRIPT),
        "head_script_is_the_hashed_file":
            _sha_text(head(SCRIPT)[1]) == proto[SCRIPT] if head(SCRIPT)[0] == 0 else False,
        "head_has_the_corrected_protocol_or_artifact":
            head(CORRECTED_PROTOCOL)[0] == 0 or head(CORRECTED)[0] == 0,
        "src_status": dirty("src"),
        "files_the_generator_drafts_name": src_files,
        "head_src_is_the_hashed_src": all(
            head(p)[0] == 0 and _sha_text(head(p)[1]) == h for p, h in proto.items()
            if p.startswith("src/")) and head(GATE_FILE)[0] != 0,
    }


def judge(f: dict, option: str, rollback: bool) -> list[str]:
    """Pure. Every reason `execute` does not go; empty means go."""
    bad = [f"D162 rule: {p}" for p in f["d162_state"]["problems"]]
    st = f["d162_state"]
    if st["option"] != option:
        bad.append("no owner decision is on file" if st["option"] is None and not bad else
                   f"the owner file names {st['option']}, not {option}")
    if f["owner_file_sha256"] is None:
        return bad or ["no owner decision is on file"]
    if f["owner_file_differs_from_head"]:
        bad.append(f"{OWNER_FILE} is not committed as it is: the decision must be in the "
                   "history before anything is applied")
    if f["decisions_differ_from_head"]:
        bad.append(f"{DECISIONS} differs from HEAD: the entry must be committed")
    if f["package_differs_from_head"]:
        bad.append(f"{PACKAGE} differs from HEAD")
    shas = f["patch_sha256"]
    used = {"P_patch": [PATCH], "G_adopt_gen3": [SRC_PATCH, GATE_PATCH]}.get(option, [])
    for p in used:
        if shas[p] is None or shas[p] != f["patch_sha256_pinned_by_the_package"][p]:
            bad.append(f"{p} is not the file the package pins")
    body = f["entry_body"]
    if body is None:
        bad.append("the named entry is not in docs/DECISIONS.md exactly once")
    elif all(shas[p] for p in used):
        have = {x.strip() for x in body.splitlines()}
        for line in entry_lines(option, f["package_sha256"] or "", f["owner_file_sha256"], shas):
            if line not in have:
                bad.append("the named entry does not carry the line: " + line)
    script_on = bool(f["script_status"]) or f["applied"]["corrected_artifact_or_protocol_exists"] \
        or f["applied"]["adoption_script_differs_from_the_hashed_file"]
    src_on = bool(f["src_status"])
    if option in ("K_keep", "W_withdraw"):
        if rollback:
            bad.append(f"{option} changes no file; it is taken back by a later dated entry")
        return bad
    if option == "P_patch":
        if not f["head_script_is_the_hashed_file"] or f["head_has_the_corrected_protocol_or_artifact"]:
            bad.append(f"the draft is committed: HEAD's {SCRIPT} is not the hashed file or HEAD "
                       "holds the corrected protocol; the way back is `git revert <commit>`, "
                       "the way forward is the build")
        elif rollback:
            extra = [x for x in f["script_status"] if x[3:] != SCRIPT]
            if not script_on:
                bad.append("nothing is applied; there is nothing to roll back")
            if extra:
                bad.append("not the state `execute` leaves: " + ", ".join(extra))
        else:
            if script_on:
                bad.append(f"{SCRIPT} differs from HEAD or a corrected file exists: the draft "
                           "is applied already, or the file carries another change")
            elif f["apply_check_exit"][PATCH] != 0:
                bad.append(f"git apply --check {PATCH} fails")
            if src_on:
                bad.append("src/ differs from HEAD: " + ", ".join(f["src_status"]))
    if option == "G_adopt_gen3":
        named = set(f["files_the_generator_drafts_name"])
        other = [x for x in f["src_status"] if x[3:] not in named]
        if not f["head_src_is_the_hashed_src"]:
            bad.append("the generator drafts are committed: HEAD's src/ is not the hashed one; "
                       "the way back is `git revert <commit>`")
        elif rollback:
            if not src_on:
                bad.append("nothing is applied; there is nothing to roll back")
            if other:
                bad.append("the rollback is a checkout and a clean of src/ and would delete "
                           "work the drafts do not name: " + ", ".join(other))
        else:
            if src_on:
                bad.append("src/ differs from HEAD: the drafts are applied already, or it "
                           "carries other work: " + ", ".join(f["src_status"]))
            else:
                bad += [f"git apply --check {p} fails" for p in (SRC_PATCH, GATE_PATCH)
                        if f["apply_check_exit"][p] != 0]
            if script_on:
                bad.append(f"{SCRIPT} differs from HEAD or a corrected file exists")
    return bad


def after(f: dict, option: str, rollback: bool, plan: tuple[str, str] | None = None) -> list[str]:
    """What is wrong with the tree `execute` left; empty means as stated.
    `plan` is the protocol text and the patched script's hash, computed before
    the draft was applied."""
    bad, st = [], f["d162_state"]
    if st["problems"]:
        bad += [f"D162 rule: {p}" for p in st["problems"]]
    want = f"decided_{option}" + ("_not_yet_applied" if rollback and option in
                                  ("P_patch", "G_adopt_gen3") else "")
    if st["state"] != want:
        bad.append(f"the state is {st['state']}, not {want}")
    paths = sorted(x[3:] for x in f["script_status"] + f["src_status"])
    if option == "P_patch" and not rollback:
        if paths != [SCRIPT] or plan is None or not (ROOT / CORRECTED_PROTOCOL).exists() \
                or (ROOT / CORRECTED_PROTOCOL).read_text() != plan[0] or _sha(SCRIPT) != plan[1]:
            bad.append("the tree is not the hashed script patched plus the protocol draft")
    elif option == "G_adopt_gen3" and not rollback:
        if paths != f["files_the_generator_drafts_name"]:
            bad.append("the files that differ under src/ are not the files the drafts name")
    elif paths or f["applied"]["corrected_artifact_or_protocol_exists"]:
        bad.append("files differ from HEAD: " + ", ".join(paths))
    return bad


def preflight(option: str, rollback: bool) -> dict:
    f = facts()
    bad = judge(f, option, rollback)
    return {"option": option, "rollback": rollback, "verdict": "no_go" if bad else "go",
            "reasons": bad, "state": f["d162_state"]["state"]}


def execute(option: str, rollback: bool) -> int:
    pre = preflight(option, rollback)
    if pre["reasons"]:
        print(_dump(pre), end="", file=sys.stderr)
        return 2
    plan = None
    if option == "P_patch" and not rollback:
        # `run_in_tree` applies the draft and then asks the lineage script for the protocol
        # text, which that script can no longer give once the file is patched (E, the
        # control `P_patch decided, forward`). The text is taken first here.
        plan = (pk.corrected_protocol_text(), _sha_text(ln.patched_script_text()))
        rc = subprocess.run(["git", "apply", PATCH], cwd=ROOT, check=False).returncode
        if rc == 0:
            (ROOT / CORRECTED_PROTOCOL).write_text(plan[0])
    else:
        rc = pk.run_in_tree(option, rollback)
    bad = after(facts(), option, rollback, plan) if rc == 0 else [f"the step exited {rc}"]
    print(_dump({**pre, "run_exit": rc, "after": bad or "as stated",
                 "state_after": pk.current_state()["state"]}), end="")
    return 1 if bad else 0


# --------------------------------------------------------------------------
# E. `run` and `execute` on the same cases, in a scratch clone
# --------------------------------------------------------------------------
def _run(cmd: list[str], cwd: Path) -> tuple[int, str]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(cwd / "src")}
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    return r.returncode, r.stdout + r.stderr


class Clone:
    """A sparse clone of HEAD with this script as the work tree has it. Every
    owner file and entry is written here, never in the repository."""

    def __init__(self, td: Path):
        dirty = [x for x in _git("status", "--porcelain", "--", "scripts", "src", "migration",
                                 "results/v3x_seed521", DECISIONS)[1].splitlines()
                 if x[3:] not in (SELF, OUT.relative_to(ROOT).as_posix())]
        if dirty:
            raise SystemExit("refusing: the rehearsal clones HEAD and these paths differ from "
                             "it:\n" + "\n".join(dirty))
        self.dir = td / "clone"
        for cmd in (["git", "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(self.dir)],
                    ["git", "-C", str(self.dir), "sparse-checkout", "set", "--no-cone"] + SPARSE,
                    ["git", "-C", str(self.dir), "checkout", "-q", "--detach", "HEAD"]):
            rc, out = _run(cmd, td)
            if rc:
                raise SystemExit(f"{' '.join(cmd[:4])} failed:\n{out[-2000:]}")
        (self.dir / SELF).write_text((ROOT / SELF).read_text())
        self.git("add", SELF)
        self.commit("scratch: the rehearsal script as the work tree has it", allow_empty=True)
        self.base = self.git("rev-parse", "HEAD")[1].strip()

    def git(self, *a: str) -> tuple[int, str]:
        return _run(["git", "-c", "user.name=rehearsal",
                     "-c", "user.email=rehearsal" + "@example.invalid", *a], self.dir)

    def commit(self, msg: str, allow_empty: bool = False) -> int:
        return self.git("commit", "-q", "-m", msg, *(["--allow-empty"] if allow_empty else []))[0]

    def reset(self) -> None:
        self.git("reset", "-q", "--hard", self.base)
        self.git("clean", "-fdq")

    def snapshot(self) -> str:
        """HEAD, what differs from it, and the bytes of every changed or new file."""
        st = self.git("status", "--porcelain", "--untracked-files=all")[1]
        h = hashlib.sha256((self.git("rev-parse", "HEAD")[1] + st).encode())
        for x in sorted(st.splitlines()):
            p = self.dir / x[3:]
            h.update(p.read_bytes() if p.is_file() else b"<absent>")
        return h.hexdigest()

    def status(self) -> list[str]:
        return sorted(self.git("status", "--porcelain", "--untracked-files=all")[1].splitlines())

    def tool(self, tool: str, option: str, rollback: bool = False) -> tuple[int, str]:
        script, verb = (pk.SELF, "run") if tool == "run" else (SELF, "execute")
        return _run([sys.executable, script, verb, "--option", option]
                    + (["--rollback"] if rollback else []), self.dir)

    def sha(self, rel: str) -> str:
        return hashlib.sha256((self.dir / rel).read_bytes()).hexdigest()

    def decide(self, option: str, entry: str = "scratch", commit_file: bool = True,
               line_option: str | None = None, drop_second_line: bool = False,
               lines: bool = True) -> None:
        """A scratch owner file and its entry. `entry`: 'scratch' appends a dated
        entry; 'unrelated' names the last entry the clone already has."""
        text = (self.dir / DECISIONS).read_text()
        heads = re.findall(r"^## (D\d+)\b.*\((\d{4}-\d{2}-\d{2})\)\s*$", text, re.MULTILINE)
        t = pk.decision_template(option, self.sha(PACKAGE))
        if entry == "unrelated":
            num, date = heads[-1]
        else:
            num, date = f"D{max(int(h[1:]) for h, _ in heads) + 1}", SCRATCH_DATE
        t.update(decided_by=SCRATCH_BY, date=date, decisions_entry=num)
        if option == "G_adopt_gen3":
            t["preconditions_attested"] = {k: "scratch: attested for the rehearsal only"
                                           for k in t["preconditions_attested"]}
        (self.dir / OWNER_FILE).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / OWNER_FILE).write_text(json.dumps(t, indent=1) + "\n")
        if entry == "scratch":
            shas = {p: self.sha(p) for p in (PATCH, SRC_PATCH, GATE_PATCH)}
            want = entry_lines(line_option or option, self.sha(PACKAGE), self.sha(OWNER_FILE),
                               shas) if lines else []
            if drop_second_line:
                want = want[:1]
            (self.dir / DECISIONS).write_text(
                text.rstrip("\n") + f"\n\n## {num} — SCRATCH REHEARSAL, not a decision: written "
                f"in a scratch clone by {SELF} ({date})\n\n" + "\n\n".join(want) + "\n")
            self.git("add", DECISIONS)
        if commit_file:
            self.git("add", OWNER_FILE)
        self.commit("scratch: an owner file and its entry", allow_empty=True)


def _forward(c: Clone, option: str) -> None:
    """The applied state both tools are then asked about: a scratch decision,
    applied by `execute`."""
    c.decide(option)
    rc, out = c.tool("execute", option)
    if rc:
        raise SystemExit(f"setup: execute {option} did not go forward:\n{out[-1500:]}")


def _tamper_patch(c: Clone) -> None:
    p = c.dir / GATE_PATCH
    text = p.read_text()
    assert text.count("NOT RELEASED") == 1
    p.write_text(text.replace("NOT RELEASED", "RELEASED NOW"))


def _commit_p(c: Clone) -> None:
    c.git("add", SCRIPT, CORRECTED_PROTOCOL)
    c.commit("scratch: the patched script and its protocol, before the build")


def _stray_src(c: Clone) -> None:
    (c.dir / "src/malha/eval/scorer.py").open("a").write("# unrelated work in progress\n")
    (c.dir / "src/malha/notes_in_progress.txt").write_text("unrelated, not committed\n")


def _dirty_script(c: Clone) -> None:
    (c.dir / SCRIPT).open("a").write("# another local change\n")


# name, kind, setup(clone, tool), option asked, rollback
CASES = [
    ("control: K_keep decided, nothing applied", "control",
     lambda c, t: c.decide("K_keep"), "K_keep", False),
    ("control: W_withdraw decided, nothing applied", "control",
     lambda c, t: c.decide("W_withdraw"), "W_withdraw", False),
    ("control: P_patch decided, forward", "control",
     lambda c, t: c.decide("P_patch"), "P_patch", False),
    ("control: P_patch applied, back before a commit", "control",
     lambda c, t: _forward(c, "P_patch"), "P_patch", True),
    ("control: G_adopt_gen3 decided, forward", "control",
     lambda c, t: c.decide("G_adopt_gen3"), "G_adopt_gen3", False),
    ("control: G_adopt_gen3 applied, back", "control",
     lambda c, t: _forward(c, "G_adopt_gen3"), "G_adopt_gen3", True),
    ("no owner file", "attack", lambda c, t: None, "P_patch", False),
    ("the owner file names P_patch, G_adopt_gen3 is asked", "attack",
     lambda c, t: c.decide("P_patch"), "G_adopt_gen3", False),
    ("the package file changed after the owner file pinned it", "attack",
     lambda c, t: (c.decide("P_patch"),
                   (c.dir / PACKAGE).open("a").write("\n")), "P_patch", False),
    ("the owner file names an entry the repository already had, of that entry's date", "attack",
     lambda c, t: c.decide("G_adopt_gen3", entry="unrelated"), "G_adopt_gen3", False),
    ("the owner file is written and not committed", "attack",
     lambda c, t: c.decide("P_patch", commit_file=False), "P_patch", False),
    ("a dated entry that does not say what was decided", "attack",
     lambda c, t: c.decide("P_patch", lines=False), "P_patch", False),
    ("the entry records K_keep, the owner file says G_adopt_gen3", "attack",
     lambda c, t: c.decide("G_adopt_gen3", line_option="K_keep"), "G_adopt_gen3", False),
    ("G_adopt_gen3 with no line authorising the edit under src/", "attack",
     lambda c, t: c.decide("G_adopt_gen3", drop_second_line=True), "G_adopt_gen3", False),
    ("P_patch forward a second time", "attack",
     lambda c, t: _forward(c, "P_patch"), "P_patch", False),
    ("P_patch `--rollback` after the script and the protocol are committed", "attack",
     lambda c, t: (_forward(c, "P_patch"), _commit_p(c)), "P_patch", True),
    ("P_patch forward on a script that carries another local change", "attack",
     lambda c, t: (c.decide("P_patch"), _dirty_script(c)), "P_patch", False),
    ("G_adopt_gen3 `--rollback` with unrelated uncommitted work under src/", "attack",
     lambda c, t: (_forward(c, "G_adopt_gen3"), _stray_src(c)), "G_adopt_gen3", True),
    ("G_adopt_gen3 forward with the draft's gate file already in the tree", "attack",
     lambda c, t: (c.decide("G_adopt_gen3"),
                   (c.dir / GATE_FILE).write_text("# left by an earlier attempt\n")),
     "G_adopt_gen3", False),
    ("G_adopt_gen3 forward with a patch file edited after the package pinned it", "attack",
     lambda c, t: (c.decide("G_adopt_gen3"), _tamper_patch(c)), "G_adopt_gen3", False),
]


def cases_part(c: Clone) -> dict:
    rows = []
    for name, kind, setup, option, rollback in CASES:
        row = {"case": name, "kind": kind, "option": option, "rollback": rollback}
        for tool in ("run", "execute"):
            c.reset()
            setup(c, tool)
            before, st_before = c.snapshot(), c.status()
            rc, out = c.tool(tool, option, rollback)
            changed = c.snapshot() != before
            if kind == "control":
                ok = rc == 0 and (changed or option in ("K_keep", "W_withdraw"))
                outcome = "accepted" if ok else "did_not_go_through"
            elif rc == 2 and not changed:
                outcome = "refused"
            elif rc == 0:
                outcome = "survived"
            else:
                outcome = "stopped_without_a_refusal"
            reasons = []
            if tool == "execute" and rc == 2:
                try:
                    reasons = json.loads(out[out.index("{"):])["reasons"]
                except ValueError:
                    reasons = ["unreadable refusal"]
            row[tool] = {"exit": rc, "outcome": outcome, "the_command_changed_the_tree": changed,
                         "differs_from_head_before": st_before, "differs_from_head_after": c.status(),
                         **({"reasons": reasons} if tool == "execute" and kind == "attack" else {}),
                         **({"traceback": "Traceback" in out} if tool == "run" else {})}
        rows.append(row)
    c.reset()
    att = [r for r in rows if r["kind"] == "attack"]
    con = [r for r in rows if r["kind"] == "control"]
    count = lambda tool, o, rs: sum(r[tool]["outcome"] == o for r in rs)
    return {
        "where": "one sparse clone of this repository at HEAD under results/generated/, reset "
                 "before every case and deleted afterwards; the owner files and the entries "
                 f"are scratch, dated {SCRATCH_DATE} and signed `{SCRATCH_BY}`; this tree is "
                 "not written",
        "outcomes": {"refused": "exit 2 and the tree is byte for byte what it was",
                     "survived": "exit 0: the command went through",
                     "stopped_without_a_refusal": "another exit: the command stopped on an "
                                                  "error of its own, not on a rule",
                     "accepted": "a control: exit 0 and the tree changed where it should",
                     "did_not_go_through": "a control the tool could not complete"},
        "rows": rows,
        "summary": {
            tool: {"controls": len(con), "controls_accepted": count(tool, "accepted", con),
                   "controls_that_did_not_go_through":
                       [r["case"] for r in con if r[tool]["outcome"] != "accepted"],
                   "attacks": len(att), "attacks_refused": count(tool, "refused", att),
                   "attacks_survived": [r["case"] for r in att if r[tool]["outcome"] == "survived"],
                   "attacks_stopped_without_a_refusal":
                       [r["case"] for r in att
                        if r[tool]["outcome"] == "stopped_without_a_refusal"],
                   "stopped_or_survived_leaving_the_tree_changed":
                       [r["case"] for r in att if r[tool]["outcome"] != "refused"
                        and r[tool]["the_command_changed_the_tree"]]}
            for tool in ("run", "execute")},
    }


# --------------------------------------------------------------------------
# J. P_patch to its end in the clone: the build of record and the way back
# --------------------------------------------------------------------------
def journey_part(c: Clone, workers: int) -> dict:
    steps, post, pkg = [], _json(pk.POSTANCHOR), _json(PACKAGE)
    step = lambda name, what, observed, holds: steps.append(
        {"step": name, "what": what, "observed": observed, "holds": bool(holds)})
    guards = lambda: {
        "seed521_lineage_check_exit": _run([sys.executable, "scripts/v3x_adoption_lineage.py",
                                            "check"], c.dir)[0],
        "seed521_owner_check_exit": _run([sys.executable, pk.SELF, "check"], c.dir)[0],
        "frozen_gate_exit": _run([sys.executable, "scripts/frozen_base.py", "gate"], c.dir)[0]}
    c.reset()
    g0 = guards()
    step("J0_control", "before a decision the three guards pass in the clone", g0,
         set(g0.values()) == {0})
    c.decide("P_patch")
    rc_pre, _ = _run([sys.executable, SELF, "preflight", "--option", "P_patch"], c.dir)
    rc, _ = c.tool("execute", "P_patch")
    step("J1_execute", "a scratch decision is committed; `preflight` says go and `execute` "
         "applies the draft and writes the protocol",
         {"preflight_exit": rc_pre, "execute_exit": rc, "differs_from_head": c.status()},
         rc_pre == 0 and rc == 0 and c.status() == sorted([f" M {SCRIPT}",
                                                           f"?? {CORRECTED_PROTOCOL}"]))
    _commit_p(c)
    patch_commit = c.git("rev-parse", "HEAD")[1].strip()
    rc_again, _ = c.tool("execute", "P_patch")
    rc_back, _ = c.tool("execute", "P_patch", True)
    step("J2_protocol_committed_before_the_build", "the patched script and the protocol are "
         "one commit; after it `execute` refuses both directions and names `git revert`",
         {"differs_from_head": c.status(), "execute_again_exit": rc_again,
          "execute_rollback_exit": rc_back},
         c.status() == [] and rc_again == 2 and rc_back == 2)
    rc, _ = _run([sys.executable, SCRIPT, "build", "--workers", str(workers), "--out",
                  CORRECTED], c.dir)
    built = json.loads((c.dir / CORRECTED).read_text()) if rc == 0 else {}
    blocks = {b: built.get(b) == post[b] for b in ln.BLOCKS}
    draft = pkg["W_whole_designs"]["draft_child"]
    proto = json.loads((c.dir / CORRECTED_PROTOCOL).read_text())
    seen = {
        "build_exit": rc,
        "blocks_equal_to_ADOPTION_POSTANCHOR": blocks,
        "decision_by_rule_is_the_one_the_package_recorded_for_the_draft_child":
            built.get("decision_by_rule") == draft["decision_by_rule"],
        "retroactive_readings_are_those_the_package_recorded":
            built.get("retroactive_readings") == draft["retroactive_readings"],
        "it_is_what_the_committed_protocol_expects":
            built.get("decision_by_rule") == proto["expected"]["decision_by_rule"]
            and built.get("retroactive_readings") == proto["expected"]["retroactive_readings"],
        "verdicts": {k: v["verdict"] for k, v in (built.get("decision_by_rule") or {}).items()},
        "verdicts_that_differ_from_the_artifact_of_record": sorted(
            k for k, v in (built.get("decision_by_rule") or {}).items()
            if v["verdict"] != _json(pk.ADOPTION)["decision_by_rule"][k]["verdict"]),
        "protocol_block_of_the_build": built.get("protocol"),
        "sha256_of_the_build": c.sha(CORRECTED) if rc == 0 else None,
        "the_artifact_of_record_is_untouched": c.sha(pk.ADOPTION) == _sha(pk.ADOPTION),
    }
    step("J3_build_of_record", f"`{SCRIPT} build --out {CORRECTED}` by the patched file on "
         "disk, over both whole designs", seen,
         rc == 0 and all(blocks.values())
         and seen["decision_by_rule_is_the_one_the_package_recorded_for_the_draft_child"]
         and seen["retroactive_readings_are_those_the_package_recorded"]
         and seen["it_is_what_the_committed_protocol_expects"]
         and not seen["verdicts_that_differ_from_the_artifact_of_record"]
         and seen["the_artifact_of_record_is_untouched"])
    names = (built.get("protocol") or {}).get("file")
    step("J4_which_protocol_the_build_names", "recorded as it is: the build's protocol block "
         "names the first protocol and lists the script as changed; the new protocol file is "
         "named by nothing the build writes",
         {"protocol_file_named_by_the_build": names,
          "is_the_first_protocol": names == pk.ADOPTION_PROTOCOL,
          "hashed_files_changed_since_the_protocol":
              (built.get("protocol") or {}).get("hashed_files_changed_since_the_protocol"),
          "the_new_protocol_is_named_in_the_build": CORRECTED_PROTOCOL in json.dumps(built)},
         names == pk.ADOPTION_PROTOCOL and (built.get("protocol") or {}).get(
             "hashed_files_changed_since_the_protocol") == [SCRIPT])
    g1 = guards()
    step("J5_guards_with_the_path_taken", "the lineage check refuses by design (the package "
         "says to retire or re-point it); the owner check and the frozen gate are recorded",
         g1, g1["seed521_lineage_check_exit"] != 0 and g1["frozen_gate_exit"] == 0)
    rc = c.git("revert", "--no-edit", patch_commit)[0]
    (c.dir / CORRECTED).unlink(missing_ok=True)
    g2 = guards()
    proto_sha = _json(pk.ADOPTION_PROTOCOL)["sha256"][SCRIPT]
    rc_re, _ = _run([sys.executable, SELF, "preflight", "--option", "P_patch"], c.dir)
    step("J6_rollback_by_revert", "`git revert` of the commit and the untracked build "
         "removed: the script is the hashed file, the guards pass, and `preflight` says go "
         "again (the scratch decision is still on file)",
         {"revert_exit": rc, "script_is_the_hashed_file": c.sha(SCRIPT) == proto_sha,
          "differs_from_head": c.status(), "preflight_exit": rc_re, **g2},
         rc == 0 and c.sha(SCRIPT) == proto_sha and c.status() == []
         and set(g2.values()) == {0} and rc_re == 0)
    c.reset()
    return {"where": "the same clone; nothing is written in this tree and no file named "
                     "ADOPTION_CORRECTED exists here",
            "steps": steps, "every_step_holds": all(s["holds"] for s in steps),
            "this_build_is_not_blind": "it is a rehearsal of a build whose outcome the D162 "
                                       "package had already measured in memory; it confers "
                                       "nothing and is deleted with the clone"}


# --------------------------------------------------------------------------
# the artifact
# --------------------------------------------------------------------------
def nothing_applied() -> dict:
    return {**pk.applied_now(), "an_owner_file_exists": (ROOT / OWNER_FILE).exists(),
            "an_entry_dated_as_the_scratch_entries_exists":
                f"({SCRATCH_DATE})" in (ROOT / DECISIONS).read_text()}


def build_artifact(workers: int) -> dict:
    ledger = ledger_part()
    ad.SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-rehearsal-", dir=ad.SCRATCH) as tmp:
        clone = Clone(Path(tmp))
        cases = cases_part(clone)
        journey = journey_part(clone, workers)
    s = cases["summary"]
    here = nothing_applied()
    checks = {
        "C1_every_link_of_the_lineage_holds_and_every_control_stops_its_link":
            ledger["every_link_holds"] and ledger["every_control_stops_its_link"],
        "C2_every_control_goes_through_under_execute":
            s["execute"]["controls_accepted"] == s["execute"]["controls"] > 0,
        "C3_execute_refuses_every_attack_and_leaves_the_tree_as_it_was":
            s["execute"]["attacks_refused"] == s["execute"]["attacks"] > 0,
        "C4_the_attacks_are_not_vacuous_run_lets_some_through":
            len(s["run"]["attacks_survived"]) + len(s["run"]["attacks_stopped_without_a_refusal"])
            > 0,
        "C5_the_P_patch_journey_holds_at_every_step": journey["every_step_holds"],
        "C6_nothing_is_applied_or_decided_in_this_tree": not any(here.values()),
    }
    return {
        "_schema": "malha-v3x-seed521-owner-rehearsal/1",
        "_note": "Exploratory, post hoc. Nothing is adopted, no draft is applied to this "
                 "tree, no owner file is written here and no committed artifact is rewritten. "
                 "Worlds of the two registered designs are rebuilt in a scratch clone and "
                 "deleted; that confers nothing on 601-660 or 701-730 (D056).",
        "lane": LANE, "decision": DECISION, "builds_on": ["D152", pk.DECISION],
        "loss_profile": "neutral", "scan_noise": "clean",
        "L_lineage_ledger": ledger, "E_run_and_execute": cases, "J_p_patch_journey": journey,
        "in_this_tree": here,
        "owner": {
            "file": OWNER_FILE,
            "state_now": pk.current_state()["state"],
            "the_command_to_use": f"uv run python {SELF} execute --option <option> [--rollback]",
            "before_it": [
                (f"uv run python {pk.SELF} decision-template --option <option>   # fill in, "
                f"save as {OWNER_FILE}"),
                (f"uv run python {SELF} entry-lines --option <option>   # the lines the dated "
                "entry must carry; they name the owner file by hash, so write the file first"),
                "commit the owner file and the entry together",
                (f"uv run python {SELF} preflight --option <option>   # go / no_go, writes "
                "nothing")],
            "why_not_run": "`run` of the D162 script goes through on the cases E lists as "
                           "survived and cannot complete the controls E lists; `execute` "
                           "refuses the first and completes the second",
            "controls_run_does_not_complete": s["run"]["controls_that_did_not_go_through"],
            "not_checked": "that the person named in decided_by wrote the file; that the "
                           "preconditions attested for G_adopt_gen3 are met where the file "
                           "says: the attestations are read as text"},
        "closure": {"checks": checks, "all_hold": all(checks.values())},
        "not_measured_here": [
            ("G_adopt_gen3 beyond apply and rollback: no suite, no noisy scan, no agent, no "
            "pool; D162 step G3 is the only smoke of the patched tree"),
            "mild_scan and noisy_scan worlds, any agent arm, any loss profile but neutral",
            ("`execute` in this tree: there is no owner decision, so it was run in the clone "
            "only"),
            "a rebuild of the artifacts the ledger reads"],
        "sha256": {p: _sha(p) for p in sorted(set(HASHED))},
    }


def _n(xs) -> str:
    xs = list(xs)
    return ", ".join(str(x) for x in xs) if xs else "none"


def render(doc: dict) -> str:
    L, E, J = doc["L_lineage_ledger"], doc["E_run_and_execute"], doc["J_p_patch_journey"]
    s = E["summary"]
    out = [(f"# Seed 521: lineage ledger, `run` under attack, and a guarded `execute` "
           f"(post hoc, {doc['decision']})"), "",
           (f"Generated by `{SELF} build` from `{OUT.relative_to(ROOT).as_posix()}`; do not "
           "edit. Exploratory. Nothing is adopted, no draft is applied to the tree, and the "
           f"owner's decision is not here: it is `{OWNER_FILE}`, written by a person. Every "
           "owner file and entry used below was written in a scratch clone and deleted."), "",
           "## 1. Closure", "", "| Check | Reading |", "|---|---|"]
    out += [f"| `{k}` | {'holds' if v else 'DOES NOT HOLD'} |"
            for k, v in doc["closure"]["checks"].items()]
    r = L["seed_521_read_from_the_artifacts"]
    out += ["", "## 2. The lineage of seed 521 as one ledger (L)", "", L["what"] + ".", "",
            "| Link | Says | Holds | Its control stops it |", "|---|---|---|---|"]
    out += [f"| `{x['link']}` | {x['what']} | {'yes' if x['holds'] else 'NO'} | "
            f"{'yes' if x['control']['the_link_stops_holding_when_it_is_changed'] else 'NO'} "
            f"(`{x['control']['file']}`: `{x['control']['field']}`) |" for x in L["links"]]
    out += ["", "Seed 521 as the artifacts give it:", "",
            f"- classes: {_n(r['classes'])}",
            (f"- J100 row under the legacy trees ({_n(r['legacy_trees'])}): "
            f"{_n(r['row_under_the_legacy_trees'])}; under this tree: "
            f"{_n(r['row_under_this_tree'])}; under per-class streams: "
            f"{r['row_under_per_class_streams']}"),
            (f"- draw at which the streams first differ: "
            f"{r['draw_at_which_the_streams_first_differ']}"),
            (f"- rule that recovers it: `{r['rule_that_recovers_it']}`; rule arm under the "
            f"frozen engine {json.dumps(r['rule_arm_frozen_engine'], sort_keys=True)}, under "
            f"the drafted engine {json.dumps(r['rule_arm_drafted_engine'], sort_keys=True)}"), ""]
    out += [f"- {x}" for x in L["two_causes_and_one_side_finding"]]
    out += ["", ("Files read (each has its own rebuild check; this ledger reads committed "
            "bytes):"), ""]
    out += [f"- `{a['file']}` `{a['sha256'][:16]}`" for a in L["artifacts"]]
    out += ["", "Not shown by the ledger:", ""] + [f"- {x}" for x in L["what_the_ledger_does_not_show"]]
    out += ["", "## 3. `run` and `execute` on the same cases (E)", "", E["where"] + ".", "",
            ("| Tool | Controls accepted | Attacks refused | Survived | Stopped without a "
            "refusal | Of those, left the tree changed |"), "|---|---|---|---|---|---|"]
    out += [f"| `{t}` | {s[t]['controls_accepted']} of {s[t]['controls']} | "
            f"{s[t]['attacks_refused']} of {s[t]['attacks']} | "
            f"{len(s[t]['attacks_survived'])} | "
            f"{len(s[t]['attacks_stopped_without_a_refusal'])} | "
            f"{len(s[t]['stopped_or_survived_leaving_the_tree_changed'])} |"
            for t in ("run", "execute")]
    out += ["", "| Case | Kind | `run` (D162) | `execute` | `execute` refuses because |",
            "|---|---|---|---|---|"]
    for x in E["rows"]:
        why = "; ".join(x["execute"].get("reasons", []))
        why = re.sub(r"[0-9a-f]{64}", lambda m: m.group(0)[:12] + "…", why)
        out.append(f"| {x['case']} | {x['kind']} | {x['run']['outcome']} (exit "
                   f"{x['run']['exit']}{', traceback' if x['run'].get('traceback') else ''}"
                   f"{', tree changed' if x['kind'] == 'attack' and x['run']['the_command_changed_the_tree'] else ''}) | "
                   f"{x['execute']['outcome']} (exit {x['execute']['exit']}) | {why} |")
    out += ["", "Outcomes: " + "; ".join(f"`{k}`: {v}" for k, v in E["outcomes"].items()) + ".",
            "", "## 4. `P_patch` to its end, and back (J)", "", J["where"] + ". "
            + J["this_build_is_not_blind"] + ".", "", "| Step | What | Reading |", "|---|---|---|"]
    out += [f"| `{x['step']}` | {x['what']} | {'holds' if x['holds'] else 'DOES NOT HOLD'} |"
            for x in J["steps"]]
    b = next(x for x in J["steps"] if x["step"] == "J3_build_of_record")["observed"]
    p = next(x for x in J["steps"] if x["step"] == "J4_which_protocol_the_build_names")["observed"]
    g = next(x for x in J["steps"] if x["step"] == "J5_guards_with_the_path_taken")["observed"]
    out += ["", (f"- blocks of the build equal to `{pk.POSTANCHOR}`: "
            f"{_n(k for k, v in b['blocks_equal_to_ADOPTION_POSTANCHOR'].items() if v)}; not "
            f"equal: {_n(k for k, v in b['blocks_equal_to_ADOPTION_POSTANCHOR'].items() if not v)}"),
            (f"- verdicts: {json.dumps(b['verdicts'], sort_keys=True)}; differing from the "
            f"artifact of record: {_n(b['verdicts_that_differ_from_the_artifact_of_record'])}"),
            (f"- the build names `{p['protocol_file_named_by_the_build']}` as its protocol and "
            f"lists as changed: {_n(p['hashed_files_changed_since_the_protocol'] or [])}; the "
            f"new protocol file is named in the build: "
            f"{p['the_new_protocol_is_named_in_the_build']}"),
            (f"- with the path taken: lineage check exit {g['seed521_lineage_check_exit']}, "
            f"owner check exit {g['seed521_owner_check_exit']}, frozen gate exit "
            f"{g['frozen_gate_exit']}"),
            "", "## 5. What the owner runs", "",
            f"State now: `{doc['owner']['state_now']}`.", "", "```"]
    out += doc["owner"]["before_it"] + [doc["owner"]["the_command_to_use"], "```", "",
                                        doc["owner"]["why_not_run"] + ".", "",
                                        "Not checked: " + doc["owner"]["not_checked"] + ".",
                                        "", "## 6. Not measured here", ""]
    out += [f"- {x}" for x in doc["not_measured_here"]]
    return "\n".join(out) + "\n"


def check() -> list[str]:
    if not OUT.exists():
        return [f"{OUT.relative_to(ROOT)} is missing"]
    doc = json.loads(OUT.read_text())
    bad = [f"hashed file changed: {p}" for p, h in doc["sha256"].items()
           if not (ROOT / p).exists() or _sha(p) != h]
    if not NOTE.exists() or NOTE.read_text() != render(doc):
        bad.append(f"{NOTE.relative_to(ROOT)} is not the rendering of the artifact")
    if not doc["closure"]["all_hold"]:
        bad.append("a closure check does not hold: " + _n(
            k for k, v in doc["closure"]["checks"].items() if not v))
    if ledger_part() != doc["L_lineage_ledger"]:
        bad.append("the lineage ledger, read again now, is not what the artifact records")
    here = nothing_applied()
    if here["an_owner_file_exists"]:
        bad += [f"owner decision: {r}" for r in
                judge(facts(), str(pk.current_state()["option"]), False)
                if "applied already" not in r and "is committed" not in r]
    elif any(here.values()):
        bad.append("applied or left in this tree without an owner decision: " + _n(
            k for k, v in here.items() if v))
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=2)
    b.add_argument("--check", action="store_true")
    sub.add_parser("check", help="read-only: hashes, rendering, closure, the ledger read again")
    for name in ("entry-lines", "preflight", "execute"):
        p = sub.add_parser(name)
        p.add_argument("--option", choices=pk.OPTIONS, required=True)
        if name != "entry-lines":
            p.add_argument("--rollback", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        bad = check()
        print("\n".join(bad) if bad else
              f"seed521 owner rehearsal: ok ({pk.current_state()['state']})")
        return 1 if bad else 0
    if a.cmd == "entry-lines":
        f = facts()
        if f["owner_file_sha256"] is None:
            print(f"write {OWNER_FILE} first: the lines name it by hash", file=sys.stderr)
            return 2
        print("\n\n".join(entry_lines(a.option, f["package_sha256"], f["owner_file_sha256"],
                                      f["patch_sha256"])))
        return 0
    if a.cmd == "preflight":
        pre = preflight(a.option, a.rollback)
        print(_dump(pre), end="")
        return 2 if pre["reasons"] else 0
    if a.cmd == "execute":
        return execute(a.option, a.rollback)
    text = _dump(build_artifact(a.workers))
    if a.check:
        bad = check()
        if text != OUT.read_text():
            bad.append(f"{OUT.relative_to(ROOT)} is not what the script writes now")
        print("\n".join(bad) if bad else "seed521 owner rehearsal: rebuilt, ok")
        return 1 if bad else 0
    OUT.write_text(text)
    NOTE.write_text(render(json.loads(text)))
    doc = json.loads(text)
    print(json.dumps({"closure": doc["closure"], "summary": doc["E_run_and_execute"]["summary"]},
                     indent=1))
    return 0 if doc["closure"]["all_hold"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
