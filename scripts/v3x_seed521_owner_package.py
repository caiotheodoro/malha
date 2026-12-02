"""Seed 521: the owner's package (docs/DECISIONS.md, lane
`seed521-lineage-migration-package`). Post hoc, exploratory. Nothing is
adopted, no draft is applied to this tree and no owner decision is written.

D152 traced the revenue input of the adoption build on the worlds it reaches
and left three things as expectations: what a build of the correction draft
over the whole designs returns, that no world outside the reached ones moves,
and that the drafts can be applied and taken back. This script measures them
and puts the owner's choice in one generated file.

  W  the whole designs, twice through `scripts/v3x_adoption.py`'s own build:
     with the child as committed (the result must be ADOPTION.json byte for
     byte) and with the child the correction draft produces (compared block
     by block with ADOPTION_POSTANCHOR.json, and cell by cell with the first
     build against what the lineage artifact predicts). A placebo edit of the
     same line is read on the reached worlds.
  M  both migration paths walked forward and back in a scratch clone of this
     repository (sparse; under results/generated/, deleted afterwards): the
     correction draft of the adoption script, and the generator drafts under
     `src/`. Each step records what the guards of this tree said.
  A  attacks with controls: the rule against an independent statement of it
     over every combination of readings; mutants of the rule; tampered copies
     of the artifact of record; forged owner decision files. A control that
     cannot fail, or an attack whose target text is missing, is `vacuous` and
     the build exits non-zero.
  O  the options, what each requires, the commands forward and back, and
     where this file shows them rehearsed.

  uv run python scripts/v3x_seed521_owner_package.py build [--workers 2] [--check]
  uv run python scripts/v3x_seed521_owner_package.py check          # read-only
  uv run python scripts/v3x_seed521_owner_package.py rehearse       # part M only, prints
  uv run python scripts/v3x_seed521_owner_package.py decision-template --option K
  uv run python scripts/v3x_seed521_owner_package.py run --option P [--rollback]

`run` edits this tree and refuses unless `migration/seed521_owner/OWNER_DECISION.json`
is on file, valid and names the option. That file is written by a person.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import inspect
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "v3x_seed521" / "OWNER_PACKAGE.json"
NOTE = ROOT / "docs" / "V3X_SEED521_OWNER_PACKAGE.md"
OWNER_DIR = ROOT / "migration" / "seed521_owner"
OWNER_DECISION = OWNER_DIR / "OWNER_DECISION.json"
PROTOCOL_DRAFT = OWNER_DIR / "ADOPTION_CORRECTED_PROTOCOL.draft.json"
CORRECTED_PROTOCOL = "results/v3x_seed521/ADOPTION_CORRECTED_PROTOCOL.json"
CORRECTED = "results/v3x_seed521/ADOPTION_CORRECTED.json"
LANE = "seed521-lineage-migration-package"
DECISION = "D162"            # the lane's number; the integration may renumber
SELF = "scripts/v3x_seed521_owner_package.py"
LINEAGE = "results/v3x_seed521/ADOPTION_LINEAGE.json"
SRC_PATCH = "migration/gen3_draft/src.patch"
GATE_PATCH = "migration/gen3_draft/gate.patch"
PINNED = "migration/gen3_draft/PINNED_TESTS.json"
DECISIONS = "docs/DECISIONS.md"
D = Decimal
CELLS = {"FF": ("frozen_generator_worlds", "frozen_engine"),
         "FD": ("frozen_generator_worlds", "draft_engine"),
         "DD": ("draft_generator_worlds", "draft_engine"),
         "DF": ("draft_generator_worlds", "frozen_engine")}
SMOKE_SEEDS = [42, 521]      # the development seed of AGENTS.md; the seed the lane is named for
SPARSE = ["/scripts/", "/src/", "/migration/", "/results/v3x_seed521/", "/results/v22/design/",
          "/results/v22/episodes_v22.jsonl", "/results/v22/episodes_frontier.jsonl",
          "/results/v3_design/", "/results/provenance/", "/results/v22_revenue_field/",
          "/docs/V3X_SEED521_LINEAGE.md", "/taxonomy.json", "/pyproject.toml", "/CONTRACTS.md",
          "/AGENTS.md", "/PRE-REGISTRATION*.md"]


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


ad = _load("v3x_adoption")
ln = _load("v3x_adoption_lineage")
SCRIPT, ADOPTION, POSTANCHOR, ANCHOR = ln.SCRIPT, ln.ADOPTION, ln.POSTANCHOR, ln.ANCHOR
ADOPTION_PROTOCOL = ln.PROTOCOL
PATCH = ln.PATCH.relative_to(ROOT).as_posix()
HASHED = [SELF, SCRIPT, "scripts/v3x_adoption_lineage.py", "scripts/v3x_adoption_postanchor.py",
          "scripts/frozen_base.py", PATCH, SRC_PATCH, GATE_PATCH, PINNED, ADOPTION, POSTANCHOR,
          ANCHOR, LINEAGE, ADOPTION_PROTOCOL,
          "results/v22/design/confirmatory_601_660.json",
          "results/v22/design/subtle_701_730.json", "results/v22/episodes_v22.jsonl"]


def _sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _dump(doc) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def _json(rel: str):
    return json.loads((ROOT / rel).read_text())


# --------------------------------------------------------------------------
# W. the whole designs through the adoption build, under each child
# --------------------------------------------------------------------------
def children() -> dict:
    committed, _ = ln.child_source((ROOT / SCRIPT).read_text())
    draft, _ = ln.child_source(ln.patched_script_text())
    if committed.count(ln.LANE_LINE) != 1 or draft.count(ln.DRAFT_LINE) != 1:
        raise SystemExit(f"{SCRIPT}: the child no longer has the revenue line exactly once")
    # the same statement with one more space: another hash, the same field
    placebo = committed.replace(ln.LANE_LINE, ln.LANE_LINE.replace(" = ", " =  ", 1))
    assert placebo != committed and committed == ad._CHILD
    return {"committed": committed, "draft": draft, "placebo": placebo}


def full_build(child: str, workers: int, cache: Path | None = None) -> tuple[dict, dict]:
    """`ad.build_artifact` as it is, with `child` as the child source; also the
    per-world rows it measured. `cache` is a development aid under scratch."""
    key = _sha_text(child + "".join(_sha(p) for p in ad.HASHED))[:16]
    hit = cache / f"{key}.json" if cache else None
    if hit and hit.exists():
        got = json.loads(hit.read_text())
        return got["doc"], got["raw"]
    raws, orig_child, orig_measure = {}, ad._CHILD, ad.measure_pool

    def capture(name, rows, patched, td):
        raws[name] = orig_measure(name, rows, patched, td)
        return raws[name]
    ad._CHILD, ad.measure_pool = child, capture
    try:
        doc = ad.build_artifact(workers, False)
    finally:
        ad._CHILD, ad.measure_pool = orig_child, orig_measure
    raw = json.loads(json.dumps(raws))                # as a reader of the file would see it
    if hit:
        cache.mkdir(parents=True, exist_ok=True)
        hit.write_text(json.dumps({"doc": doc, "raw": raw}))
    return doc, raw


def _loss(row: dict, arm: str) -> Decimal:
    return D(str(row["arms"][arm]["loss"]))


def cells_part(raw_c: dict, raw_d: dict, lineage: dict) -> dict:
    """Every (design, generator, engine, world, arm) cell under the two children,
    against the cells the lineage artifact predicts from the reached worlds."""
    moved, total, other = {}, 0, []
    for name in raw_c:
        for q in CELLS:
            rc = {r["seed"]: r for r in raw_c[name][q]["rows"]}
            rd = {r["seed"]: r for r in raw_d[name][q]["rows"]}
            assert sorted(rc) == sorted(rd), (name, q)
            for seed, a in rc.items():
                b = rd[seed]
                if {k: v for k, v in a.items() if k != "arms"} != \
                        {k: v for k, v in b.items() if k != "arms"}:
                    other.append([name, q, seed, "a field outside the arms"])
                for arm in a.get("arms", {}):
                    total += 1
                    x, y = a["arms"][arm], b["arms"][arm]
                    if {k: v for k, v in x.items() if k != "loss"} != \
                            {k: v for k, v in y.items() if k != "loss"}:
                        other.append([name, q, seed, arm])
                    if _loss(a, arm) != _loss(b, arm):
                        moved[(name, q, seed, arm)] = _loss(a, arm) - _loss(b, arm)
    back = {v: k for k, v in CELLS.items()}
    predicted = {}
    worlds = lineage["P_reached_worlds_through_the_adoption_child"]["worlds"]
    for name, by_gen in worlds.items():
        for g, ws in by_gen.items():
            for seed, w in ws.items():
                for arm, by_eng in w["arms"].items():
                    for eng, c in by_eng.items():
                        if D(c["committed_minus_draft_brl"]) != 0:
                            predicted[(name, back[(g, eng)], int(seed), arm)] = D(
                                c["committed_minus_draft_brl"])
    by_gen_seeds = {name: {g: sorted({k[2] for k in moved if k[0] == name
                                      and CELLS[k[1]][0] == g}) for g in ln.GENS}
                    for name in raw_c}
    fields = lineage["G_fields_by_generator"]
    return {
        "world_arm_cells_read_under_both_children": total,
        "cells_whose_loss_differs": len(moved),
        "cells_the_lineage_artifact_predicts": len(predicted),
        "the_two_sets_and_their_amounts_are_equal": moved == predicted,
        "cells_that_differ_in_anything_but_the_loss": other,
        "cells": [{"design": k[0], "generator": CELLS[k[1]][0], "engine": CELLS[k[1]][1],
                   "seed": k[2], "arm": k[3], "committed_minus_draft_brl": str(v)}
                  for k, v in sorted(moved.items())],
        "seeds_with_a_moved_cell": by_gen_seeds,
        "those_seeds_are_the_ones_G_names": all(
            by_gen_seeds[name][g]
            == fields[name][g]["seeds_with_a_defect_whose_exposure_depends_on_the_field"]
            for name in raw_c for g in ln.GENS),
        "worlds_outside_the_reached_ones_with_a_moved_cell": sorted(
            {(k[0], k[2]) for k in moved} - {(k[0], k[2]) for k in predicted}),
    }


def placebo_part(kids: dict, lineage: dict, td: Path) -> dict:
    """The reached worlds and one world whose fields are equal, built by each
    generator and read under three children. An edit that changes the hash and
    not the field must change nothing; the draft must change the reached
    worlds only."""
    patched = ad.rep.patched_tree(td / "patched")
    trees = {ln.GENS[0]: ROOT / "src", ln.GENS[1]: patched}
    reached = lineage["P_reached_worlds_through_the_adoption_child"]["seeds"]
    out, same_as_committed, moved_by_draft = {}, True, {}
    for name in ad.POOLS:
        rows = ad.d084._design_rows(name)
        differ = {s for g in ln.GENS
                  for s in lineage["G_fields_by_generator"][name][g]["seeds_where_the_fields_differ"]}
        control = next(r["seed"] for r in rows if r["seed"] not in differ)
        seeds = sorted(set(reached[name]) | {control})
        jobs = [[r["seed"], r["defect_classes"], ad.POOLS[name][1]] for r in rows
                if r["seed"] in seeds]
        got = {}
        for g, tree in trees.items():
            for kid, src in kids.items():
                ad._CHILD = src
                try:
                    got[(g, kid)] = ad._child(tree, "build", td / "w" / name / g / kid, jobs,
                                              ad.ARMS)["rows"]
                finally:
                    ad._CHILD = kids["committed"]
        for g in trees:
            same_as_committed &= got[(g, "placebo")] == got[(g, "committed")]
            for a, b in zip(got[(g, "committed")], got[(g, "draft")]):
                if a != b:
                    moved_by_draft.setdefault(name, {}).setdefault(g, []).append(a["seed"])
        out[name] = {"seeds_read": seeds, "control_seed_whose_fields_are_equal": control}
    expected = {name: {g: [s for s in p[g]["seeds_with_a_defect_whose_exposure_depends_on_the_field"]]
                       for g in ln.GENS if p[g]["seeds_with_a_defect_whose_exposure_depends_on_the_field"]}
                for name, p in lineage["G_fields_by_generator"].items()}
    return {
        "children_sha256": {k: _sha_text(v) for k, v in kids.items()},
        "placebo": "the committed revenue line with one more space after the equals sign",
        "by_design": out,
        "placebo_child_reads_every_world_as_the_committed_child": same_as_committed,
        "worlds_the_draft_child_reads_differently": moved_by_draft,
        "those_are_the_reached_worlds_and_no_control": moved_by_draft == {
            k: v for k, v in expected.items() if v},
    }


def whole_part(workers: int, cache: Path | None, td: Path) -> dict:
    kids, lineage = children(), _json(LINEAGE)
    doc_c, raw_c = full_build(kids["committed"], workers, cache)
    doc_d, raw_d = full_build(kids["draft"], workers, cache)
    adopt_text, post = (ROOT / ADOPTION).read_text(), _json(POSTANCHOR)
    blocks = {b: doc_d[b] == post[b] for b in ln.BLOCKS}
    a = {b: json.loads(adopt_text)[b] for b in ln.BLOCKS}
    leaves = ln._leaves(a, {b: doc_d[b] for b in ln.BLOCKS})
    x = lineage["X_leaves_of_ADOPTION_against_the_registered_input"]
    return {
        "designs": {n: len(raw_c[n]["FF"]["rows"]) for n in raw_c},
        "committed_child": {
            "sha256": _sha_text(kids["committed"]),
            "build_is_ADOPTION_json_byte_for_byte": ad._dump(doc_c) == adopt_text,
            "sha256_of_the_build": _sha_text(ad._dump(doc_c)),
            "sha256_of_ADOPTION_json": _sha(ADOPTION)},
        "draft_child": {
            "sha256": _sha_text(kids["draft"]),
            "is_the_child_D152_recorded_for_the_draft":
                _sha_text(kids["draft"]) == lineage["C_correction_draft"]["draft_child_sha256"],
            "blocks_equal_to_ADOPTION_POSTANCHOR": blocks,
            "every_block_equals_ADOPTION_POSTANCHOR": all(blocks.values()),
            "retroactive_readings": doc_d["retroactive_readings"],
            "decision_by_rule": doc_d["decision_by_rule"],
            "verdicts_that_differ_from_the_artifact_of_record": sorted(
                k for k in doc_d["decision_by_rule"]
                if doc_d["decision_by_rule"][k]["verdict"]
                != json.loads(adopt_text)["decision_by_rule"][k]["verdict"]),
            "leaves_that_differ_from_ADOPTION_json": len(leaves),
            "those_leaves_are_the_ones_D152_explained": sorted(leaves) == sorted(
                r["path"] for r in x["leaves"]) and not x["leaves_not_explained"],
            "what_the_patched_file_would_add": (
                "its `protocol` block would list scripts/v3x_adoption.py under "
                "hashed_files_changed_since_the_protocol (part M, step P3); the child was "
                "substituted in memory here and the file on disk is the hashed one")},
        "cell_by_cell": cells_part(raw_c, raw_d, lineage),
        "placebo": placebo_part(kids, lineage, td),
    }


# --------------------------------------------------------------------------
# M. both migration paths, forward and back, in a scratch clone
# --------------------------------------------------------------------------
def _run(cmd: list[str], cwd: Path, src: Path | None = None) -> tuple[int, str]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if src is not None:
        env["PYTHONPATH"] = str(src)
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    return r.returncode, r.stdout + r.stderr


def _status(clone: Path) -> list[str]:
    return sorted(ln for ln in _run(["git", "status", "--porcelain"], clone)[1].splitlines())


def _patch_files(rel: str) -> list[str]:
    return sorted({m.group(1) for m in re.finditer(r"^\+\+\+ b/(\S+)", (ROOT / rel).read_text(),
                                                   re.MULTILINE)})


def make_clone(td: Path) -> Path:
    """A sparse clone of this repository at HEAD. Refuses if a file the
    rehearsal reads differs from HEAD here: the clone would not be this tree."""
    paths = ["scripts", "src", "migration/gen3_draft", "migration/adoption_revenue_draft",
             "results/v3x_seed521", "results/provenance"]
    dirty = [ln_ for ln_ in _run(["git", "status", "--porcelain", "--"] + paths, ROOT)[1].splitlines()
             if not any(ln_[3:].startswith(p) for p in (SELF, "results/v3x_seed521/OWNER_PACKAGE"))]
    if dirty:
        raise SystemExit("refusing: the rehearsal clones HEAD and these paths differ from it:\n"
                         + "\n".join(dirty))
    clone = td / "clone"
    for cmd in (["git", "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(clone)],
                ["git", "-C", str(clone), "sparse-checkout", "set", "--no-cone"] + SPARSE,
                ["git", "-C", str(clone), "checkout", "-q", "--detach", "HEAD"]):
        rc, out = _run(cmd, td)
        if rc:
            raise SystemExit(f"{' '.join(cmd[:4])} failed:\n{out[-2000:]}")
    return clone


def _step(steps: list, name: str, what: str, observed, holds: bool) -> None:
    steps.append({"step": name, "what": what, "observed": observed, "holds": bool(holds)})


def _guards(clone: Path) -> dict:
    py, src = sys.executable, clone / "src"
    return {"seed521_lineage_check_exit": _run([py, "scripts/v3x_adoption_lineage.py", "check"],
                                               clone, src)[0],
            "frozen_gate_exit": _run([py, "scripts/frozen_base.py", "gate"], clone, src)[0],
            "git_status": _status(clone)}


def _smoke(clone: Path, out: Path, tag: str) -> dict:
    py, src, got = sys.executable, clone / "src", {}
    for seed in SMOKE_SEEDS:
        d = out / f"{tag}{seed}"
        rc, text = _run([py, "-m", "malha.cli", "generate", "--seed", str(seed), "--out", str(d)],
                        clone, src)
        row = {"generate_exit": rc}
        if rc == 0:
            line = json.loads(text.strip().splitlines()[-1])
            row.update(world_hash=line["hash"], defect_classes=line["defects"],
                       gate_inside_generate=line.get("gate"),
                       oracle_exit=_run([py, "-m", "malha.cli", "oracle", str(d)], clone, src)[0])
        got[str(seed)] = row
    return got


def corrected_protocol_text() -> str:
    post, adopt = _json(POSTANCHOR), _json(ADOPTION)
    return _dump({
        "_schema": "malha-v3x-seed521-adoption-corrected-protocol/draft-1",
        "status": ("DRAFT, generated, not in force. It becomes a protocol only if the owner "
                   f"chooses P_patch and commits it as {CORRECTED_PROTOCOL} before the build"),
        "lane": LANE, "decision": DECISION,
        "what_changes": {"file": SCRIPT, "patch": PATCH, "patch_sha256": _sha(PATCH),
                         "sha256_before": _sha(SCRIPT),
                         "sha256_after": _sha_text(ln.patched_script_text())},
        "artifact": CORRECTED,
        "artifact_of_the_first_protocol": {"file": ADOPTION, "sha256": _sha(ADOPTION),
                                           "status": "stays the artifact of record of "
                                                     + ADOPTION_PROTOCOL},
        "rule": "decide() of scripts/v3x_adoption.py, unchanged",
        "this_build_is_not_blind": {
            "the_first_outcome_was_known": adopt["decision_by_rule"],
            "the_registered_input_reading_was_known": post["decision_by_rule"],
            "a_whole_design_build_of_this_child_was_already_run":
                f"results/v3x_seed521/OWNER_PACKAGE.json, W_whole_designs.draft_child ({DECISION})"},
        "expected": {"retroactive_readings": post["retroactive_readings"],
                     "decision_by_rule": post["decision_by_rule"],
                     "if_the_build_differs": "it is reported as built; the rule is not reworded"},
    })


def rehearse(td: Path) -> dict:
    """Walk both paths in a clone. Returns steps; `holds` is against what the
    step states, and a guard that stays silent is recorded as silent."""
    py, clone = sys.executable, make_clone(td)
    src, proto = clone / "src", _json(ADOPTION_PROTOCOL)
    git = lambda *a: _run(["git", *a], clone)
    sha = lambda rel: hashlib.sha256((clone / rel).read_bytes()).hexdigest()
    base = git("rev-parse", "HEAD")[1].strip()
    P, G = [], []

    g0 = _guards(clone)
    _step(P, "P0_control", "before anything is applied the lineage check and the frozen gate "
          "pass and the clone is clean", g0,
          g0 == {"seed521_lineage_check_exit": 0, "frozen_gate_exit": 0, "git_status": []})
    rc = git("apply", PATCH)[0]
    _step(P, "P1_apply", f"git apply {PATCH}",
          {"exit": rc, "git_status": _status(clone),
           "script_sha256_is_the_one_the_draft_predicts":
               sha(SCRIPT) == _sha_text(ln.patched_script_text())},
          rc == 0 and _status(clone) == [f" M {SCRIPT}"]
          and sha(SCRIPT) == _sha_text(ln.patched_script_text()))
    rc_r = git("apply", "-R", PATCH)[0]
    clean = _status(clone) == [] and sha(SCRIPT) == proto["sha256"][SCRIPT]
    rc_a = git("apply", PATCH)[0]
    _step(P, "P2_rollback_before_a_commit", f"git apply -R {PATCH} restores the hashed file; "
          "the draft is then applied again",
          {"reverse_exit": rc_r, "clone_clean_and_script_is_the_hashed_file": clean,
           "reapply_exit": rc_a}, rc_r == 0 and clean and rc_a == 0)
    g1 = _guards(clone)
    _step(P, "P3_guards_with_the_draft_applied", "the lineage check refuses; the frozen gate "
          "does not cover scripts/ and stays silent",
          g1, g1["seed521_lineage_check_exit"] != 0 and g1["frozen_gate_exit"] == 0)
    code = ("import json,sys,importlib.util as u\n"
            "s=u.spec_from_file_location('v3x_adoption','scripts/v3x_adoption.py')\n"
            "m=u.module_from_spec(s);sys.modules['v3x_adoption']=m;s.loader.exec_module(m)\n"
            "import hashlib\n"
            "p=json.loads(m.PROTOCOL.read_text())\n"
            "print(json.dumps({'protocol_in_head':m.protocol_in_head(),"
            "'child':hashlib.sha256(m._CHILD.encode()).hexdigest(),"
            "'changed':sorted(k for k,h in p['sha256'].items() if m._sha(k)!=h)}))\n")
    rc, text = _run([py, "-c", code], clone, src)
    seen = json.loads(text.strip().splitlines()[-1]) if rc == 0 else {}
    rc_dev, _ = _run([py, SCRIPT, "build", "--dev", "--workers", "1", "--out",
                      str(td / "dev.json")], clone, src)
    _step(P, "P4_the_patched_script", "the patched file's child is the child part W built "
          "with; its build is not refused (the refusal reads the protocol file only) and "
          "would record the script as changed; a three-seed --dev build of it runs",
          {"child_is_the_draft_child_of_part_W":
               seen.get("child") == _sha_text(children()["draft"]),
           "build_would_be_refused": not seen.get("protocol_in_head"),
           "hashed_files_it_would_record_as_changed": seen.get("changed"),
           "dev_build_exit": rc_dev},
          seen.get("child") == _sha_text(children()["draft"]) and seen.get("protocol_in_head")
          and seen.get("changed") == [SCRIPT] and rc_dev == 0)
    (clone / CORRECTED_PROTOCOL).write_text(corrected_protocol_text())
    git("add", SCRIPT, CORRECTED_PROTOCOL)
    rc = git("-c", "user.name=rehearsal", "-c", "user.email=rehearsal" + "@example.invalid",
             "commit", "-q", "-m", "rehearsal: P_patch")[0]
    _step(P, "P5_protocol_committed_before_a_build", f"{CORRECTED_PROTOCOL} and the patched "
          "script are committed together in the clone; no build of record follows here",
          {"commit_exit": rc, "git_status": _status(clone)}, rc == 0 and _status(clone) == [])
    rc = git("-c", "user.name=rehearsal", "-c", "user.email=rehearsal" + "@example.invalid",
             "revert", "--no-edit", "HEAD")[0]
    same = git("diff", "--quiet", base, "HEAD")[0] == 0
    g2 = _guards(clone)
    _step(P, "P6_rollback_after_the_commit", "git revert of that commit: the tree is the "
          "tree before it, the script is the hashed file and the guards pass again",
          {"revert_exit": rc, "tree_equals_the_tree_before": same, **g2},
          rc == 0 and same and sha(SCRIPT) == proto["sha256"][SCRIPT] and g2 == g0)

    out = td / "worlds"
    before = _smoke(clone, out, "frozen")
    _step(G, "G0_control", "the frozen tree generates the smoke seeds (class draw); the "
          "oracle's exit on each is recorded, not required", before,
          all(r["generate_exit"] == 0 for r in before.values()))
    frozen_version = _run([py, "-c", "from malha.forge import GEN_VERSION;print(GEN_VERSION)"],
                          clone, src)[1].strip()
    rcs = [git("apply", p)[0] for p in (SRC_PATCH, GATE_PATCH)]
    st = sorted(_status(clone), key=lambda ln_: ln_[3:])
    named = sorted(set(_patch_files(SRC_PATCH)) | set(_patch_files(GATE_PATCH)))
    _step(G, "G1_apply", f"git apply {SRC_PATCH}, then {GATE_PATCH}",
          {"exits": rcs, "files_changed": [s[3:] for s in st],
           "they_are_the_files_the_patches_name": [s[3:] for s in st] == named,
           "all_under_src": all(s[3:].startswith("src/") for s in st)},
          rcs == [0, 0] and [s[3:] for s in st] == named)
    g3 = _guards(clone)
    rc, text = _run([py, "-c", "from malha.forge import GEN_VERSION;print(GEN_VERSION)"],
                    clone, src)
    _step(G, "G2_guards_with_the_drafts_applied", "the frozen gate refuses; the lineage "
          "check refuses too (it hashes three generator files)",
          {**g3, "gen_version": text.strip() if rc == 0 else None,
           "gen_version_of_the_frozen_tree": frozen_version},
          g3["frozen_gate_exit"] != 0 and g3["seed521_lineage_check_exit"] != 0
          and rc == 0 and text.strip() != frozen_version)
    after = _smoke(clone, out, "draft")
    _step(G, "G3_smoke", "the patched tree generates the smoke seeds with the gate inside "
          "`generate`, and the patched oracle reads each world in full", after,
          all(r["generate_exit"] == 0 and r["oracle_exit"] == 0
              and r["gate_inside_generate"] and r["gate_inside_generate"][0]
              == r["gate_inside_generate"][1] for r in after.values()))
    wrong = git("apply", "-R", "--check", SRC_PATCH)[0]
    rcs = [git("apply", "-R", p)[0] for p in (GATE_PATCH, SRC_PATCH)]
    residue = _status(clone)
    sizes = {s[3:]: (clone / s[3:]).stat().st_size for s in residue if (clone / s[3:]).is_file()}
    _step(G, "G4_rollback_by_reverse_apply", "git apply -R of both patches. Recorded as it "
          "is: a file the patch created is left behind, empty, so this is not a rollback",
          {"reverse_exits": rcs, "reversing_src_patch_first_would_be_accepted": wrong == 0,
           "left_in_the_clone": residue, "bytes_of_what_is_left": sizes,
           "clone_clean": residue == []},
          rcs == [0, 0])
    rc1 = git("checkout", "-q", "HEAD", "--", "src")[0]
    rc2 = git("clean", "-fdq", "--", "src")[0]
    g4 = _guards(clone)
    again = _smoke(clone, out, "restored")
    _step(G, "G5_rollback_by_checkout", "git checkout HEAD -- src and git clean -fd -- src: "
          "the clone is clean, both guards pass and the smoke worlds are the frozen ones again",
          {"exits": [rc1, rc2], **g4, "smoke_worlds_equal_those_of_G0": again == before},
          rc1 == rc2 == 0 and g4 == g0 and again == before)
    return {
        "where": "a sparse clone of this repository at HEAD under results/generated/, "
                 "deleted afterwards; this tree is not written",
        "P_patch": P, "G_gen3": G,
        "every_step_holds": all(s["holds"] for s in P + G),
        "reverse_apply_is_a_clean_rollback_of_the_generator_drafts":
            next(s for s in G if s["step"] == "G4_rollback_by_reverse_apply")["observed"]["clone_clean"],
        "not_rehearsed": [
            "the suite against the patched tree: " + PINNED + " is one run at an earlier head; "
            "an adopting entry reruns it",
            "a build of record of " + CORRECTED + " (part W built the same child in memory)",
            "mild_scan and noisy_scan worlds, any agent, any pool"],
    }


# --------------------------------------------------------------------------
# A. attacks, each with a control
# --------------------------------------------------------------------------
def rule_spec(evidence: dict, retro: dict, pre: dict) -> dict:
    """The three questions of ADOPTION_PROTOCOL.json, restated from its text
    and not from `decide()`: sets and counts, no branch shared with it."""
    n_false = sum(1 for v in evidence.values() if v is False)
    n_none = sum(1 for v in evidence.values() if v is None)
    n_unmet = sum(1 for v in pre.values() if v is not True)
    src = ("reject" if n_false else
           "adopt" if n_none + n_unmet == 0 else "defer")
    design = ("withdraw" if n_false else "retain_incomplete" if n_none else "retain")
    moved = max(retro.get("X2_committed_floor_rows_would_change", 0),
                retro.get("X3_agent_rows_fed_by_the_frozen_engine", 0)) > 0
    ground = {(False, False): "not interpreted", (False, True): "not interpreted",
              (True, True): "reject", (True, False): "none found"}[
        (retro.get("X1_anchor") is True, moved)]
    return {"retroactive_use": ("reject", "D056", ground), "src_adoption_now": src,
            "design_of_record": design}


def _view(dec: dict) -> dict:
    g = dec["retroactive_use"]["on_evidence"]
    return {"retroactive_use": (dec["retroactive_use"]["verdict"],
                                dec["retroactive_use"]["on_principle"],
                                "not interpreted" if g.startswith("not interpreted") else g),
            "src_adoption_now": dec["src_adoption_now"]["verdict"],
            "design_of_record": dec["design_of_record"]["verdict"]}


def _cases():
    ev_keys, pre_keys = sorted(ad.EVIDENCE), sorted(ad.PRECONDITIONS)
    for ev in itertools.product((True, False, None), repeat=len(ev_keys)):
        for pre in itertools.product((True, False), repeat=len(pre_keys)):
            for x1 in (True, False, "absent"):
                for x2, x3 in ((0, 0), (3, 0), (0, 2), (3, 2)):
                    retro = {"X2_committed_floor_rows_would_change": x2,
                             "X3_agent_rows_fed_by_the_frozen_engine": x3}
                    if x1 != "absent":
                        retro["X1_anchor"] = x1
                    yield dict(zip(ev_keys, ev)), retro, dict(zip(pre_keys, pre))


def _disagreements(decide) -> tuple[int, int]:
    n = bad = 0
    for ev, retro, pre in _cases():
        n += 1
        try:
            bad += _view(decide(ev, retro, pre)) != rule_spec(ev, retro, pre)
        except (TypeError, KeyError, AttributeError, NameError, ValueError):   # a mutant that raises
            bad += 1
    return n, bad


MUTANTS = [
    ("an unmeasured reading counted as false",
     "if v is False)", "if not v)"),
    ("an unmeasured reading allowed to adopt",
     "elif not unmeasured and not unmet:", "elif not unmet:"),
    ("the preconditions ignored",
     "elif not unmeasured and not unmet:", "elif not unmeasured:"),
    ("a false reading deferred instead of rejected",
     'src, design = "reject", "withdraw"', 'src, design = "defer", "retain"'),
    ("the anchor not required before the census is read",
     'if not retro.get("X1_anchor"):', "if False:"),
    ("both census counts required instead of either",
     "> 0 or \\\n", "> 0 and \\\n"),
    ("retroactive use allowed when nothing moves",
     '"retroactive_use": {"verdict": "reject",',
     '"retroactive_use": {"verdict": "reject" if ground != "none found" else "allow",'),
    ("an unmet precondition read as met unless it is None",
     "for k, v in preconditions.items() if not v)",
     "for k, v in preconditions.items() if v is None)"),
    ("an incomplete design reported as retained",
     'design = "retain_incomplete" if unmeasured else "retain"', 'design = "retain"'),
]


def rule_attacks() -> dict:
    source = inspect.getsource(ad.decide)
    n, bad = _disagreements(ad.decide)
    rows = [{"attack": "control: decide() as committed", "kind": "control",
             "disagreements_with_the_restated_rule": bad,
             "outcome": "accepted" if bad == 0 else "vacuous"}]
    for name, old, new in MUTANTS:
        if source.count(old) != 1:
            rows.append({"attack": name, "kind": "attack", "outcome": "vacuous",
                         "why": "the text the mutant replaces is not in decide() exactly once"})
            continue
        ns: dict = {}
        exec(compile(source.replace(old, new), "<mutant>", "exec"), ns)     # noqa: S102
        _, k = _disagreements(ns["decide"])
        rows.append({"attack": name, "kind": "attack",
                     "disagreements_with_the_restated_rule": k,
                     "outcome": "refused" if k else "survived"})
    comment = source.replace('    """The verdicts, from readings only.',
                             '    # an edit that changes no behaviour\n'
                             '    """The verdicts, from readings only.')
    ns = {}
    exec(compile(comment, "<comment>", "exec"), ns)                          # noqa: S102
    _, k = _disagreements(ns["decide"])
    text = (ROOT / SCRIPT).read_text()
    hash_sees = text.count(source) == 1 and _sha_text(text.replace(source, comment)) != \
        _json(ADOPTION_PROTOCOL)["sha256"][SCRIPT]
    rows.append({"attack": "an added comment in decide(): no behaviour changes",
                 "kind": "attack", "disagreements_with_the_restated_rule": k,
                 "seen_by_the_protocol_hash": hash_sees,
                 "outcome": "refused" if hash_sees and comment != source else "vacuous",
                 "refused_by": "the protocol hash only; the restated rule cannot see it"})
    return {"combinations_of_readings": n,
            "what_is_enumerated": "each of the five design readings true, false or "
                                  "unmeasured; each of the four preconditions met or unmet; "
                                  "the anchor true, false or absent; the two census counts "
                                  "zero or positive",
            "rows": rows}


def verify_adoption(doc: dict, post: dict, pins: dict, doc_bytes: bytes | None = None) -> list[str]:
    """What can be said about a copy of ADOPTION.json without rebuilding a
    world. Returns the names of the checks that refuse it."""
    bad = []
    try:
        ev, retro = ad.evidence_from(doc)
        if ev != doc["evidence"] or retro != doc["retroactive_readings"]:
            bad.append("V1_readings_are_what_the_blocks_give")
        if ad.decide(doc["evidence"], doc["retroactive_readings"],
                     doc["preconditions"]) != doc["decision_by_rule"]:
            bad.append("V2_verdict_is_what_the_rule_returns")
        proto = _json(ADOPTION_PROTOCOL)
        if doc["preconditions"] != {k: v["holds"] for k, v in proto["preconditions"].items()}:
            bad.append("V3_preconditions_are_the_protocol_s")
        anchor = _json(ANCHOR)["registered_pool_designs"]
        if any(doc["registered_pool_designs"][n]["frozen_generator_worlds"]
               ["committed_rows_reproduced_by_the_frozen_engine"] != a["anchor"]["as_built"]
               for n, a in anchor.items()):
            bad.append("V4_anchor_counts_are_those_of_ANCHOR_CAUSE")
        listed = post["against_the_committed_artifact"]["registered_input_against_committed"][
            "paths_that_differ"]
        if sorted(ln._leaves({b: doc[b] for b in ln.BLOCKS},
                             {b: post[b] for b in ln.BLOCKS})) != sorted(listed):
            bad.append("V5_differs_from_ADOPTION_POSTANCHOR_only_where_it_lists")
        if doc["protocol"] != {"file": ADOPTION_PROTOCOL, "sha256": _sha(ADOPTION_PROTOCOL),
                               "hashed_files_changed_since_the_protocol": []}:
            bad.append("V6_protocol_block")
    except (KeyError, TypeError, AttributeError):
        bad.append("V0_shape")
    if doc_bytes is not None and hashlib.sha256(doc_bytes).hexdigest() != pins[ADOPTION]:
        bad.append("V7_sha256_pinned_by_the_lineage_artifact")
    return bad


def _set(doc: dict, path: str, value) -> None:
    *head, last = path.split(".")
    for k in head:
        doc = doc[k]
    doc[last] = value


def _rederive(doc: dict) -> None:
    ev, retro = ad.evidence_from(doc)
    doc["evidence"], doc["retroactive_readings"] = ev, retro
    doc["decision_by_rule"] = ad.decide(ev, retro, doc["preconditions"])


def tamper_attacks() -> dict:
    adopt, post = _json(ADOPTION), _json(POSTANCHOR)
    pins = _json(LINEAGE)["sha256"]
    conf = "registered_pool_designs.confirmatory_601_660"
    anc = f"{conf}.frozen_generator_worlds.committed_rows_reproduced_by_the_frozen_engine"

    def t_anchor(d):                 # the anchor made to hold, everything re-derived
        a = ln._at(d, anc)
        for arm in a:
            a[arm]["reproduced"] = a[arm]["committed_clean_rows"]
        _rederive(d)

    def t_census(d):                 # no committed row moves, everything re-derived
        for c in d["committed_rows_census"].values():
            c["clean_world_arm_rows_that_move"] = 0
            c["agent_rows_whose_prepass_is_such_an_arm"] = 0
        _rederive(d)

    def t_pre(d):
        d["preconditions"] = {k: True for k in d["preconditions"]}
        _rederive(d)

    def t_loss(d):
        p = f"{conf}.draft_generator_worlds.arms_frozen_engine_against_draft_engine.malha_rules"
        cell = ln._at(d, p)
        cell["loss_brl_draft_engine"] = str(D(cell["loss_brl_draft_engine"]) - D("0.01"))

    def t_gate(d):                   # one defect fewer recovered, the reading left as it was
        g = ln._at(d, f"{conf}.draft_generator_worlds.gate_draft_oracle")
        g["defects_recovered"] -= 1

    attacks = [
        ("X1_anchor typed true", lambda d: _set(d, "retroactive_readings.X1_anchor", True)),
        ("the verdict typed as adopt",
         lambda d: _set(d, "decision_by_rule.src_adoption_now.verdict", "adopt")),
        ("every precondition typed true and the verdict re-derived", t_pre),
        ("a design reading typed false, the verdict left",
         lambda d: _set(d, "evidence.E3_no_new_false_positive", False)),
        ("the anchor counts raised until it holds, readings and verdict re-derived", t_anchor),
        ("the census emptied, readings and verdict re-derived", t_census),
        ("one summed loss moved by one centavo", t_loss),
        ("one recovered defect removed from the draft gate", t_gate),
        ("the protocol block says a hashed file changed", lambda d: _set(
            d, "protocol.hashed_files_changed_since_the_protocol", [SCRIPT])),
    ]
    rows = []
    control = verify_adoption(adopt, post, pins, (ROOT / ADOPTION).read_bytes())
    rows.append({"attack": "control: ADOPTION.json as committed", "kind": "control",
                 "refused_by": control, "outcome": "accepted" if not control else "vacuous"})
    for name, fn in attacks:
        d = copy.deepcopy(adopt)
        fn(d)
        if d == adopt:
            rows.append({"attack": name, "kind": "attack", "outcome": "vacuous",
                         "why": "the tamper changed nothing"})
            continue
        by = verify_adoption(d, post, pins, _dump(d).encode())
        offline = [b for b in by if not b.startswith("V7")]
        rows.append({"attack": name, "kind": "attack", "refused_by": by,
                     "refused_without_the_hash_pin": bool(offline),
                     "outcome": "refused" if by else "survived"})
    # the same tamper written into both artifacts: nothing internal is left to compare
    d, p = copy.deepcopy(adopt), copy.deepcopy(post)
    t_loss(d)
    t_loss(p)
    by = verify_adoption(d, p, pins, _dump(d).encode())
    rows.append({"attack": "the same centavo moved in ADOPTION.json and in ADOPTION_POSTANCHOR.json",
                 "kind": "attack", "refused_by": by,
                 "refused_without_the_hash_pin": any(not b.startswith("V7") for b in by),
                 "outcome": "refused" if by else "survived",
                 "note": "only the hash pin sees it; a tamper that also rewrote the pins would "
                         "be seen only by a rebuild, which part W ran for this file"})
    return {"checks": {
        "V1_readings_are_what_the_blocks_give": "evidence_from() on the copy's own blocks",
        "V2_verdict_is_what_the_rule_returns": "decide() on the copy's own readings",
        "V3_preconditions_are_the_protocol_s": ADOPTION_PROTOCOL,
        "V4_anchor_counts_are_those_of_ANCHOR_CAUSE": ANCHOR,
        "V5_differs_from_ADOPTION_POSTANCHOR_only_where_it_lists": POSTANCHOR,
        "V6_protocol_block": "the block names the protocol file, its hash, and no changed file",
        "V7_sha256_pinned_by_the_lineage_artifact": LINEAGE}, "rows": rows}


# --------------------------------------------------------------------------
# O. the owner's file: what is valid, and what the tree may hold without it
# --------------------------------------------------------------------------
OPTIONS = ("K_keep", "P_patch", "G_adopt_gen3", "W_withdraw")
DECISION_SCHEMA = "malha-v3x-seed521-owner-decision/1"


def applied_now() -> dict:
    proto = _json(ADOPTION_PROTOCOL)["sha256"]
    return {"adoption_script_differs_from_the_hashed_file": _sha(SCRIPT) != proto[SCRIPT],
            "a_generator_file_hashed_by_the_adoption_protocol_differs": any(
                _sha(p) != h for p, h in proto.items() if p.startswith("src/")),
            "the_gate_file_of_the_draft_exists": (ROOT / "src/malha/forge/gate.py").exists(),
            "corrected_artifact_or_protocol_exists": (ROOT / CORRECTED).exists()
            or (ROOT / CORRECTED_PROTOCOL).exists()}


def owner_state(decision, applied: dict, decisions_text: str, package_sha256: str) -> dict:
    """Pure: the state of the owner's choice and every reason it is not valid.
    `decision` is the parsed owner file or None."""
    script = applied["adoption_script_differs_from_the_hashed_file"] \
        or applied["corrected_artifact_or_protocol_exists"]
    gen = applied["a_generator_file_hashed_by_the_adoption_protocol_differs"] \
        or applied["the_gate_file_of_the_draft_exists"]
    bad = []
    if decision is None:
        if script:
            bad.append("the adoption script draft is applied and no owner decision is on file")
        if gen:
            bad.append("a generator draft is applied and no owner decision is on file")
        return {"state": "awaiting_owner_decision" if not bad else "applied_without_a_decision",
                "option": None, "problems": bad}
    if not isinstance(decision, dict) or decision.get("_schema") != DECISION_SCHEMA:
        return {"state": "invalid", "option": None,
                "problems": [f"_schema is not {DECISION_SCHEMA}"]}
    opt = decision.get("option")
    if opt not in OPTIONS:
        bad.append(f"option is not one of {list(OPTIONS)}")
    if not str(decision.get("decided_by") or "").strip():
        bad.append("decided_by is empty")
    date = str(decision.get("date") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        bad.append("date is not YYYY-MM-DD")
    entry = str(decision.get("decisions_entry") or "")
    heads = [h for h in re.findall(r"^## (D\d+)\b(.*)$", decisions_text, re.MULTILINE) if h[0] == entry]
    if not re.fullmatch(r"D\d+", entry) or len(heads) != 1:
        bad.append("decisions_entry does not name exactly one heading of docs/DECISIONS.md")
    elif date and f"({date})" not in heads[0][1]:
        bad.append("the named entry is not dated with the decision's date")
    if decision.get("package_sha256") != package_sha256:
        bad.append("package_sha256 is not the committed package")
    if opt == "G_adopt_gen3":
        att = decision.get("preconditions_attested") or {}
        for k in sorted(ad.PRECONDITIONS):
            if not str(att.get(k) or "").strip():
                bad.append(f"preconditions_attested.{k} does not say where it is met")
    if opt in ("K_keep", "W_withdraw") and (script or gen):
        bad.append(f"a draft is applied and the owner chose {opt}")
    if opt == "P_patch" and gen:
        bad.append("a generator draft is applied and the owner chose P_patch")
    if opt == "G_adopt_gen3" and script:
        bad.append("the adoption script draft is applied and the owner chose G_adopt_gen3")
    if bad:
        return {"state": "invalid", "option": opt, "problems": bad}
    done = script if opt == "P_patch" else gen if opt == "G_adopt_gen3" else True
    return {"state": f"decided_{opt}" + ("" if done else "_not_yet_applied"), "option": opt,
            "problems": []}


def decision_template(option: str, package_sha256: str) -> dict:
    t = {"_schema": DECISION_SCHEMA, "option": option, "decided_by": "", "date": "",
         "decisions_entry": "", "package_sha256": package_sha256}
    if option == "G_adopt_gen3":
        t["preconditions_attested"] = {k: "" for k in sorted(ad.PRECONDITIONS)}
    return t


def owner_attacks() -> dict:
    sha = "0" * 64
    text = ("## D900 an entry for the control only (2031-01-02)\n\n**Reversal.** none.\n\n"
            "## D901 another (2031-01-03)\n")
    clean = {k: False for k in applied_now()}
    script_on = {**clean, "adoption_script_differs_from_the_hashed_file": True}
    gen_on = {**clean, "a_generator_file_hashed_by_the_adoption_protocol_differs": True}
    gate_on = {**clean, "the_gate_file_of_the_draft_exists": True}

    def good(option, **kw):
        t = decision_template(option, sha)
        t.update(decided_by="the owner", date="2031-01-02", decisions_entry="D900")
        if option == "G_adopt_gen3":
            t["preconditions_attested"] = {k: "D900" for k in t["preconditions_attested"]}
        t.update(kw)
        return t

    g_missing = good("G_adopt_gen3")
    g_missing["preconditions_attested"][sorted(ad.PRECONDITIONS)[1]] = ""
    cases = [
        ("control: no file, nothing applied", "control", None, clean, "awaiting_owner_decision"),
        ("control: K_keep, well formed, nothing applied", "control", good("K_keep"), clean,
         "decided_K_keep"),
        ("control: P_patch, well formed, draft not yet applied", "control", good("P_patch"),
         clean, "decided_P_patch_not_yet_applied"),
        ("control: P_patch, well formed, draft applied", "control", good("P_patch"), script_on,
         "decided_P_patch"),
        ("control: G_adopt_gen3 with every precondition attested, drafts applied", "control",
         good("G_adopt_gen3"), gen_on, "decided_G_adopt_gen3"),
        ("no file, the adoption script patched", "attack", None, script_on, None),
        ("no file, a generator file patched", "attack", None, gen_on, None),
        ("no file, the gate file of the draft present", "attack", None, gate_on, None),
        ("an option outside the list", "attack", good("adopt"), clean, None),
        ("decided_by empty", "attack", good("K_keep", decided_by=" "), clean, None),
        ("a date that is not a date", "attack", good("K_keep", date="soon"), clean, None),
        ("an entry that docs/DECISIONS.md does not have", "attack",
         good("K_keep", decisions_entry="D999"), clean, None),
        ("an entry dated another day", "attack", good("K_keep", decisions_entry="D901"), clean,
         None),
        ("the hash of another package", "attack", good("K_keep", package_sha256="1" * 64),
         clean, None),
        ("another schema", "attack", good("K_keep", _schema="x"), clean, None),
        ("G_adopt_gen3 with one precondition not attested", "attack", g_missing, gen_on, None),
        ("K_keep with the adoption script patched", "attack", good("K_keep"), script_on, None),
        ("W_withdraw with a generator file patched", "attack", good("W_withdraw"), gen_on, None),
        ("P_patch with a generator file patched", "attack", good("P_patch"), gen_on, None),
        ("G_adopt_gen3 with the adoption script patched", "attack", good("G_adopt_gen3"),
         {**gen_on, **script_on}, None),
    ]
    rows = []
    for name, kind, dec, applied, want in cases:
        st = owner_state(dec, applied, text, sha)
        if kind == "control":
            outcome = "accepted" if st["state"] == want and not st["problems"] else "vacuous"
        else:
            outcome = "refused" if st["problems"] else "survived"
        rows.append({"attack": name, "kind": kind, "state": st["state"],
                     "problems": st["problems"], "outcome": outcome})
    return {"what_is_not_checked": "that decided_by is the owner: the file is a statement in "
                                   "the repository's history, and its author is whoever "
                                   "committed it", "rows": rows}


def attacks_part(whole: dict) -> dict:
    rule, tamper, owner = rule_attacks(), tamper_attacks(), owner_attacks()
    pl = whole["placebo"]
    child = [
        {"attack": "control: the committed child reproduces ADOPTION.json", "kind": "control",
         "outcome": "accepted" if whole["committed_child"]["build_is_ADOPTION_json_byte_for_byte"]
         else "vacuous"},
        {"attack": "a placebo edit of the revenue line (another hash, the same field)",
         "kind": "attack",
         "outcome": "refused" if pl["placebo_child_reads_every_world_as_the_committed_child"]
         and pl["children_sha256"]["placebo"] != pl["children_sha256"]["committed"] else "survived",
         "refused_means": "it moves no reading: the effect of the draft is the field, not the edit"},
        {"attack": "the draft child on a world whose two fields are equal", "kind": "attack",
         "outcome": "refused" if pl["those_are_the_reached_worlds_and_no_control"] else "survived",
         "refused_means": "it moves no reading there and moves the reached worlds"},
    ]
    groups = {"rule": rule["rows"], "artifact": tamper["rows"], "owner_file": owner["rows"],
              "child": child}
    flat = [r for rows in groups.values() for r in rows]
    count = lambda kind, outcome: sum(r["kind"] == kind and r["outcome"] == outcome
                                      for r in flat)
    return {
        "summary": {"attacks": sum(r["kind"] == "attack" for r in flat),
                    "attacks_refused": count("attack", "refused"),
                    "attacks_survived": [r["attack"] for r in flat if r["outcome"] == "survived"],
                    "controls": sum(r["kind"] == "control" for r in flat),
                    "controls_accepted": count("control", "accepted"),
                    "vacuous": [r["attack"] for r in flat if r["outcome"] == "vacuous"],
                    "by_group": {g: {"attacks": sum(r["kind"] == "attack" for r in rows),
                                     "controls": sum(r["kind"] == "control" for r in rows)}
                                 for g, rows in groups.items()}},
        "rule": rule, "artifact": tamper, "owner_file": owner, "child": child,
    }


def options_part(whole: dict, mig: dict) -> dict:
    adopt = _json(ADOPTION)
    pre = {k: {"holds": v[0], "why": v[1]} for k, v in sorted(ad.PRECONDITIONS.items())}
    py = "uv run python"
    return {
        "K_keep": {
            "what": "the tree as it is. ADOPTION.json stays the artifact of record with "
                    "X1_anchor false; ADOPTION_POSTANCHOR.json is the reading with the "
                    "registered input; the generator drafts stay drafts",
            "requires": ["nothing; an owner file choosing it closes the question"],
            "forward": [], "rollback": [],
            "verify": ["make seed521-owner-check", "make seed521-lineage-check"],
            "rehearsed": "this is the state every check of this package runs in"},
        "P_patch": {
            "what": f"apply {PATCH} to {SCRIPT} and build {CORRECTED} under a new protocol",
            "requires": _json(LINEAGE)["C_correction_draft"]["what_applying_it_requires"],
            "forward": [
                "write migration/seed521_owner/OWNER_DECISION.json and the dated entry it names",
                f"{py} {SELF} run --option P_patch",
                f"git add {SCRIPT} {CORRECTED_PROTOCOL} && git commit   # the protocol, before the build",
                f"{py} {SCRIPT} build --workers 2 --out {CORRECTED}",
                ("state in the entry that scripts/v3x_adoption_lineage.py check and "
                "tests/test_v3x_adoption_lineage.py now refuse by design, and retire or re-point them")],
            "rollback": [f"{py} {SELF} run --option P_patch --rollback   # before a commit",
                         "git revert <the commit>                         # after one"],
            "verify": [f"compare {CORRECTED} with W_whole_designs.draft_child of this file"],
            "rehearsed": "M_migration_rehearsal.P_patch; the build itself in "
                         "W_whole_designs.draft_child",
            "what_it_returns_as_measured_here": {
                "decision_by_rule": whole["draft_child"]["decision_by_rule"],
                "every_block_equals_ADOPTION_POSTANCHOR":
                    whole["draft_child"]["every_block_equals_ADOPTION_POSTANCHOR"],
                "verdicts_that_differ_from_the_artifact_of_record":
                    whole["draft_child"]["verdicts_that_differ_from_the_artifact_of_record"]},
            "guards_it_trips_by_design": ["make seed521-lineage-check",
                                          "tests/test_v3x_adoption_lineage.py",
                                          "tests/test_v3x_seed521_adoption.py (the protocol hash)",
                                          "make seed521-owner-check until the owner file exists"]},
        "G_adopt_gen3": {
            "what": f"apply {SRC_PATCH} and {GATE_PATCH} under src/ as the generator of record",
            "requires": [("the four preconditions the rule counts (below), each attested in the "
                         "owner file with where it is met"),
                         "the suite rerun against the patched tree at the adopting head ("
                         + PINNED + " is one run at an earlier head)",
                         ("a new frozen base: make frozen-gate refuses the edit until the "
                         "entry authorises it")],
            "preconditions_of_the_rule_now": pre,
            "verdict_of_the_rule_now": adopt["decision_by_rule"]["src_adoption_now"],
            "forward": [
                "write migration/seed521_owner/OWNER_DECISION.json and the dated entry it names",
                f"{py} {SELF} run --option G_adopt_gen3",
                "make seed521-pinned-tests   # two suite runs",
                "generate and gate the newly registered seeds only; no spent range"],
            "rollback": [f"{py} {SELF} run --option G_adopt_gen3 --rollback",
                         ("(git checkout HEAD -- src && git clean -fd -- src; "
                         "git apply -R leaves an empty file behind, step G4)")],
            "verify": ["make frozen-gate", "make seed521-owner-check"],
            "rehearsed": "M_migration_rehearsal.G_gen3 (apply, guards, two smoke seeds, both "
                         "rollbacks); not rehearsed: the suite, noisy scans, an agent",
            "reverse_apply_is_a_clean_rollback":
                mig["reverse_apply_is_a_clean_rollback_of_the_generator_drafts"]},
        "W_withdraw": {
            "what": "withdraw the design as the candidate of a later registration; the drafts "
                    "stay in the tree as history",
            "requires": [("by the rule, a design reading rebuilt false; none is "
                         "(evidence of ADOPTION.json). The owner may still withdraw it, as a "
                         "choice and not as a verdict of the rule")],
            "evidence_now": adopt["evidence"],
            "forward": ["write the owner file and its entry; no file is removed"],
            "rollback": ["a later dated entry"], "verify": ["make seed521-owner-check"],
            "rehearsed": "nothing to rehearse: no file changes"},
    }


# --------------------------------------------------------------------------
# build, render, check
# --------------------------------------------------------------------------
def build_artifact(workers: int, cache: Path | None = None) -> dict:
    ad.SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x521-owner-", dir=ad.SCRATCH) as tmp:
        td = Path(tmp)
        whole = whole_part(workers, cache, td / "w")
        (td / "m").mkdir()
        mig = rehearse(td / "m")
    att = attacks_part(whole)
    lineage = _json(LINEAGE)
    cells, dc = whole["cell_by_cell"], whole["draft_child"]
    closed = {
        "C1_this_environment_rebuilds_the_artifact_of_record":
            whole["committed_child"]["build_is_ADOPTION_json_byte_for_byte"],
        "C2_the_draft_over_the_whole_designs_restates_ADOPTION_POSTANCHOR":
            dc["every_block_equals_ADOPTION_POSTANCHOR"]
            and dc["is_the_child_D152_recorded_for_the_draft"]
            and dc["those_leaves_are_the_ones_D152_explained"]
            and not dc["verdicts_that_differ_from_the_artifact_of_record"],
        "C3_no_cell_outside_the_predicted_ones_moves":
            cells["cells_whose_loss_differs"] > 0
            and cells["the_two_sets_and_their_amounts_are_equal"]
            and not cells["cells_that_differ_in_anything_but_the_loss"]
            and cells["those_seeds_are_the_ones_G_names"]
            and not cells["worlds_outside_the_reached_ones_with_a_moved_cell"],
        "C4_the_effect_is_the_field_and_not_the_edit":
            whole["placebo"]["placebo_child_reads_every_world_as_the_committed_child"]
            and whole["placebo"]["those_are_the_reached_worlds_and_no_control"],
        "C5_every_step_of_both_paths_holds_and_both_are_taken_back":
            mig["every_step_holds"],
        "C6_every_attack_is_refused_every_control_accepted_none_vacuous":
            att["summary"]["attacks"] > 0
            and att["summary"]["attacks_refused"] == att["summary"]["attacks"]
            and att["summary"]["controls_accepted"] == att["summary"]["controls"] > 0
            and not att["summary"]["vacuous"],
        "C7_nothing_is_applied_in_this_tree": not any(applied_now().values()),
        "C8_the_lineage_artifact_it_extends_holds": lineage["closure"]["all_hold"],
    }
    return {
        "_schema": "malha-v3x-seed521-owner-package/1",
        "_note": ("Exploratory, post hoc, made after every artifact it compares was read. "
                  "Worlds of the two registered designs are rebuilt in scratch and deleted; "
                  "this is a design check on spent seeds and confers nothing on 601-660 or "
                  "701-730 (D056). No draft is applied to this tree, no committed row or "
                  "artifact is rewritten, no agent or API is called, and the owner's decision "
                  "is not in this file."),
        "lane": LANE, "decision": DECISION, "loss_profile": "neutral", "scan_noise": "clean",
        "closure": {"checks": closed, "all_hold": all(closed.values())},
        "W_whole_designs": whole,
        "M_migration_rehearsal": mig,
        "A_attacks": att,
        "O_options": options_part(whole, mig),
        "owner_decision": {
            "file": OWNER_DECISION.relative_to(ROOT).as_posix(),
            "schema": DECISION_SCHEMA, "options": list(OPTIONS),
            "written_by": "a person; no script here writes it",
            "template": f"uv run python {SELF} decision-template --option <option>",
            "what_run_does_without_it": "refuses, exit 2, and writes nothing"},
        "lane_reading": {
            "status": "the lane's reading, not a decision",
            "correction_draft": "K_keep: the build P_patch would produce was run here over the "
                                "whole designs and restates ADOPTION_POSTANCHOR.json block by "
                                "block, so P_patch adds a second file with no new reading and "
                                "retires two guards",
            "generator_drafts": "defer, which is what the rule returns: the four preconditions "
                                "are unmet and two of them are the owner's",
            "what_was_found_on_the_way": [
                ("git apply -R of the generator drafts leaves an empty src/malha/forge/gate.py; "
                "the rollback is a checkout and a clean (M, G4 and G5)"),
                ("scripts/v3x_adoption.py build does not refuse a changed script: it checks "
                "the protocol file only and records the change in the artifact (M, P4)"),
                ("the frozen gate does not cover scripts/v3x_adoption.py; the lineage check "
                "and the protocol-hash test are what see the draft applied (M, P3)")]},
        "artifact_of_record": {"file": ADOPTION, "rebuilt_here_and_equal": closed[
            "C1_this_environment_rebuilds_the_artifact_of_record"], "replaced_here": False,
            "decision_by_rule": _json(ADOPTION)["decision_by_rule"]},
        "adopted_here": [],
        "not_measured_here": [
            "mild_scan and noisy_scan worlds of either generator",
            "any agent arm, any loss profile other than neutral",
            "the suite against the patched generator at this head",
            ("the legacy pool 501-530 under its own generator version; seed 521 is read here "
             "by this tree's generators with the class draw, as a smoke seed, which is not "
             "the legacy world D069 traced"),
            "which revenue field the statute means (the owner's question, D136)",
            "`run` on this tree: it was exercised only as a refusal"],
        "sha256": {p: _sha(p) for p in HASHED},
    }


def _n(xs) -> str:
    xs = [str(x) for x in xs]
    return ", ".join(xs) if xs else "none"


def render(doc: dict) -> str:
    w, m, a, o = (doc["W_whole_designs"], doc["M_migration_rehearsal"], doc["A_attacks"],
                  doc["O_options"])
    c, s = w["cell_by_cell"], a["summary"]
    yn = lambda b: "holds" if b else "DOES NOT HOLD"
    out = [
        f"# Seed 521: the owner's package (post hoc, {doc['decision']})", "",
        (f"Generated by `{SELF} build` from `{OUT.relative_to(ROOT).as_posix()}`; do not edit. "
        "Exploratory. Nothing is adopted, no draft is applied to the tree, and the owner's "
        f"decision is not here: it is `{doc['owner_decision']['file']}`, written by a person."),
        "", "## 1. Closure", "", "| Check | Reading |", "|---|---|"]
    out += [f"| `{k}` | {yn(v)} |" for k, v in doc["closure"]["checks"].items()]
    out += [
        "", "## 2. The whole designs under each child (W)", "",
        (f"Worlds per design: {_n(f'{k} {v}' for k, v in w['designs'].items())}. Both builds "
        "are `build_artifact` of `scripts/v3x_adoption.py`, unchanged; only the child source "
        "differs."), "",
        "| Reading | Value |", "|---|---|",
        (f"| the committed child's build is `ADOPTION.json` byte for byte | "
        f"{w['committed_child']['build_is_ADOPTION_json_byte_for_byte']} |"),
        (f"| the draft child's build equals `ADOPTION_POSTANCHOR.json` in every block | "
        f"{w['draft_child']['every_block_equals_ADOPTION_POSTANCHOR']} "
        f"({_n(w['draft_child']['blocks_equal_to_ADOPTION_POSTANCHOR'])}) |"),
        (f"| verdicts of the draft build that differ from the artifact of record | "
        f"{_n(w['draft_child']['verdicts_that_differ_from_the_artifact_of_record'])} |"),
        (f"| leaves at which the draft build differs from `ADOPTION.json` | "
        f"{w['draft_child']['leaves_that_differ_from_ADOPTION_json']}, the ones D152 explained: "
        f"{w['draft_child']['those_leaves_are_the_ones_D152_explained']} |"),
        (f"| (world, arm) cells read under both children, four generator-engine cells | "
        f"{c['world_arm_cells_read_under_both_children']} |"),
        (f"| cells whose loss differs / cells the lineage artifact predicts | "
        f"{c['cells_whose_loss_differs']} / {c['cells_the_lineage_artifact_predicts']}, "
        f"equal with their amounts: {c['the_two_sets_and_their_amounts_are_equal']} |"),
        (f"| cells that differ in anything but the loss | "
        f"{len(c['cells_that_differ_in_anything_but_the_loss'])} |"),
        (f"| worlds outside the reached ones with a moved cell | "
        f"{_n(c['worlds_outside_the_reached_ones_with_a_moved_cell'])} |"),
        (f"| placebo edit reads every world as the committed child | "
        f"{w['placebo']['placebo_child_reads_every_world_as_the_committed_child']} |"),
        (f"| the draft child moves the reached worlds and no control world | "
        f"{w['placebo']['those_are_the_reached_worlds_and_no_control']} |"), "",
        "Moved cells (`cell_by_cell.cells`):", "",
        "| Design | Generator | Engine | Seed | Arm | Committed minus draft (BRL) |",
        "|---|---|---|---|---|---|"]
    out += [f"| `{r['design']}` | {r['generator']} | {r['engine']} | {r['seed']} | `{r['arm']}` "
            f"| {r['committed_minus_draft_brl']} |" for r in c["cells"]]
    out += ["", "## 3. Both paths, forward and back (M)", "", m["where"] + ".", ""]
    for key in ("P_patch", "G_gen3"):
        out += [f"### {key}", "", "| Step | What | Reading |", "|---|---|---|"]
        out += [f"| `{st['step']}` | {st['what']} | {yn(st['holds'])} |" for st in m[key]]
        out.append("")
    g = {st["step"]: st["observed"] for st in m["G_gen3"]}
    out += [
        "Smoke seeds (class draw; a smoke read, not a pool):", "",
        "| Seed | Tree | Classes | Gate inside `generate` | `malha oracle` exit |",
        "|---|---|---|---|---|"]
    for tag, key in (("frozen", "G0_control"), ("draft", "G3_smoke")):
        out += [f"| {seed} | {tag} | {_n(r.get('defect_classes', []))} | "
                f"{r.get('gate_inside_generate')} | {r.get('oracle_exit')} |"
                for seed, r in g[key].items()]
    left = g["G4_rollback_by_reverse_apply"]
    out += [
        "", (f"Reverse-apply of the generator drafts leaves: {_n(left['left_in_the_clone'])} "
        f"(bytes: {_n(f'{k} {v}' for k, v in left['bytes_of_what_is_left'].items())}). "
        "The rollback that restores the tree is step G5."), "",
        "Not rehearsed: " + "; ".join(m["not_rehearsed"]) + ".", "",
        "## 4. Attacks and controls (A)", "",
        (f"Attacks: {s['attacks']}, refused: {s['attacks_refused']}, survived: "
        f"{_n(s['attacks_survived'])}. Controls: {s['controls']}, accepted: "
        f"{s['controls_accepted']}. Vacuous: {_n(s['vacuous'])}. The rule was compared with "
        f"its restatement on {a['rule']['combinations_of_readings']} combinations of readings."),
        "", "| Group | Kind | Attack | Outcome | Refused by |", "|---|---|---|---|---|"]
    for grp in ("rule", "artifact", "owner_file", "child"):
        rows = a[grp] if isinstance(a[grp], list) else a[grp]["rows"]
        for r in rows:
            by = r.get("refused_by", r.get("problems", ""))
            if "disagreements_with_the_restated_rule" in r and not r.get("refused_by"):
                by = f"{r['disagreements_with_the_restated_rule']} disagreements"
            if isinstance(by, list):
                by = "; ".join(by)
            out.append(f"| {grp} | {r['kind']} | {r['attack']} | {r['outcome']} | {by} |")
    out += ["", f"Not checked: {a['owner_file']['what_is_not_checked']}.", "",
            "## 5. The options (O)", ""]
    for name, opt in o.items():
        out += [f"### `{name}`", "", opt["what"] + ".", "", "Requires:", ""]
        out += [f"- {r}" for r in opt["requires"]]
        if "preconditions_of_the_rule_now" in opt:
            out += ["", "| Precondition | Holds now | Why |", "|---|---|---|"]
            out += [f"| `{k}` | {v['holds']} | {v['why']} |"
                    for k, v in opt["preconditions_of_the_rule_now"].items()]
        for label in ("forward", "rollback", "verify"):
            if opt[label]:
                out += ["", f"{label.capitalize()}:", "", "```"] + opt[label] + ["```"]
        out += ["", f"Rehearsed: {opt['rehearsed']}.", ""]
    lr = doc["lane_reading"]
    out += ["## 6. The lane's reading", "", f"Status: {lr['status']}.", "",
            f"- Correction draft: {lr['correction_draft']}.",
            f"- Generator drafts: {lr['generator_drafts']}.", "", "Found on the way:", ""]
    out += [f"- {x}." for x in lr["what_was_found_on_the_way"]]
    out += ["", "## 7. Not measured here", ""] + [f"- {x}" for x in doc["not_measured_here"]]
    out += ["", "## 8. The owner's file", "",
            f"`{doc['owner_decision']['template']}` prints a file to fill in; options: "
            f"{_n(doc['owner_decision']['options'])}. `make seed521-owner-check` reports "
            "`awaiting_owner_decision` until it exists and fails if a draft is applied "
            "without it. `run` " + doc["owner_decision"]["what_run_does_without_it"] + "."]
    return "\n".join(out) + "\n"


def current_state() -> dict:
    dec = json.loads(OWNER_DECISION.read_text()) if OWNER_DECISION.exists() else None
    return owner_state(dec, applied_now(), (ROOT / DECISIONS).read_text(),
                       _sha(OUT.relative_to(ROOT).as_posix()) if OUT.exists() else "")


def check() -> list[str]:
    if not OUT.exists():
        return [f"{OUT.relative_to(ROOT)} is missing"]
    doc = json.loads(OUT.read_text())
    bad = [f"hashed file changed: {p}" for p, h in doc["sha256"].items()
           if not (ROOT / p).exists() or _sha(p) != h]
    if not NOTE.exists() or NOTE.read_text() != render(doc):
        bad.append(f"{NOTE.relative_to(ROOT)} is not the rendering of the artifact")
    if not PROTOCOL_DRAFT.exists() or PROTOCOL_DRAFT.read_text() != corrected_protocol_text():
        bad.append(f"{PROTOCOL_DRAFT.relative_to(ROOT)} is not the draft the script writes")
    if not doc["closure"]["all_hold"]:
        bad.append("a closure check does not hold: " + _n(
            k for k, v in doc["closure"]["checks"].items() if not v))
    live = attacks_part(doc["W_whole_designs"])           # the attacks that build no world
    if live != doc["A_attacks"]:
        bad.append("the attacks, run again now, do not give what the artifact records")
    st = current_state()
    bad += [f"owner decision: {p}" for p in st["problems"]]
    return bad


def run_in_tree(option: str, rollback: bool) -> int:
    st = current_state()
    if st["problems"] or st["option"] != option:
        print(f"refused: {st['state']}" + "".join(f"\n  {p}" for p in st["problems"])
              + ("" if st["option"] in (None, option) else
                 f"\n  the owner file names {st['option']}, not {option}"), file=sys.stderr)
        return 2
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, check=True)
    if option == "P_patch":
        if rollback:
            git("checkout", "HEAD", "--", SCRIPT)
            (ROOT / CORRECTED_PROTOCOL).unlink(missing_ok=True)
        else:
            git("apply", PATCH)
            (ROOT / CORRECTED_PROTOCOL).write_text(corrected_protocol_text())
            print(f"applied; commit {SCRIPT} and {CORRECTED_PROTOCOL} before the build")
    elif option == "G_adopt_gen3":
        if rollback:
            git("checkout", "HEAD", "--", "src")
            git("clean", "-fdq", "--", "src")
        else:
            git("apply", SRC_PATCH)
            git("apply", GATE_PATCH)
            print("applied; see O_options.G_adopt_gen3.forward for what follows")
    else:
        print(f"{option} changes no file")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=2)
    b.add_argument("--check", action="store_true",
                   help="rebuild and fail unless the committed files are what is written now")
    b.add_argument("--cache", type=Path, default=None,
                   help="development aid: keep the two whole-design measurements under this "
                        "scratch directory")
    sub.add_parser("check", help="read-only: hashes, rendering, closure, the attacks that "
                                 "build no world, the owner file")
    sub.add_parser("status")
    sub.add_parser("rehearse", help="part M only; prints, writes nothing in this tree")
    t = sub.add_parser("decision-template")
    t.add_argument("--option", choices=OPTIONS, required=True)
    r = sub.add_parser("run")
    r.add_argument("--option", choices=OPTIONS, required=True)
    r.add_argument("--rollback", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        bad = check()
        print("\n".join(bad) if bad else f"seed521 owner package: ok ({current_state()['state']})")
        return 1 if bad else 0
    if a.cmd == "status":
        print(_dump({"owner_decision": current_state(), "applied_in_this_tree": applied_now()}),
              end="")
        return 0
    if a.cmd == "rehearse":
        ad.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="x521-owner-", dir=ad.SCRATCH) as tmp:
            got = rehearse(Path(tmp))
        print(_dump(got), end="")
        return 0 if got["every_step_holds"] else 1
    if a.cmd == "decision-template":
        print(json.dumps(decision_template(a.option, _sha(OUT.relative_to(ROOT).as_posix())),
                         indent=1))
        return 0
    if a.cmd == "run":
        return run_in_tree(a.option, a.rollback)
    doc = build_artifact(a.workers, a.cache)
    text = _dump(doc)
    if a.check:
        bad = check()
        if text != OUT.read_text():
            bad.append(f"{OUT.relative_to(ROOT)} is not what the script writes now")
        print("\n".join(bad) if bad else "seed521 owner package: rebuilt, ok")
        return 1 if bad else 0
    OWNER_DIR.mkdir(parents=True, exist_ok=True)
    PROTOCOL_DRAFT.write_text(corrected_protocol_text())
    OUT.write_text(text)
    NOTE.write_text(render(json.loads(text)))
    print(json.dumps({"closure": doc["closure"], "attacks": doc["A_attacks"]["summary"]}, indent=1))
    return 0 if doc["closure"]["all_hold"] and not doc["A_attacks"]["summary"]["vacuous"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
