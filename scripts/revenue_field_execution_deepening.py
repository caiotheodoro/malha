"""POST HOC: the revenue-field owner-decision execution package, deepened.

    uv run python scripts/revenue_field_execution_deepening.py build    # rebuild report + document
    uv run python scripts/revenue_field_execution_deepening.py check    # same build, write nothing, compare

Why this exists (the lane `revenue-field-owner-decision-package-deepening`).
D136 put the revenue-field choice to the owner and listed what each option
touches; D161, D173 and D197 measured the lineage, rehearsed the migration
and executed the decision in force, which is that nothing is adopted. What
those entries still leave open is the execution package itself, and this
script takes it up without deciding anything:

  1. Freshness, exactly. Which committed files pin a hash of a file the
     draft edits, found by scanning every tracked file for those hashes at
     HEAD rather than by trusting the D136 list; which files pin the
     pinners; which make target rebuilds each of them; and in which order a
     rebuild would have to run. This is the list an adoption would invalidate
     all at once, and it is also the list that decays while no adoption
     happens: every artifact in it goes stale when the file it pins changes
     for any other reason.
  2. The freshness of the draft itself. Each patch is applied to a scratch
     copy of exactly the files it touches and taken back; the forward and
     reverse application, the byte-identical rollback and the sensitivity to
     patch order are measured at HEAD, because a draft that no longer applies
     is not an executable option.
  3. Sensitivity to the unresolved H5 wording. H5 is `not_resolved` on one
     post-hoc reading and the public wording of that is a documented debt.
     Whether the revenue-field choice can move that reading at all is
     computed from the committed rows: which pool, noise and arm every moved
     row belongs to, and which cells the H5 readings are computed on.
  4. The implementation rehearsal. The exact ordered transcript an adoption
     of each option would follow is generated from the measured data, and
     the executable steps of it (patch application order, rollback, the
     refusal of the decision in force) are run in scratch copies. No
     artifact is rebuilt: the rebuild steps are listed, not executed.

What it is NOT. It is not registered and moves no registered number. It
applies no patch to the tree, edits no frozen file, rewrites no committed
row, writes no owner decision, calls no provider and no network, and
rebuilds no artifact: every rebuild step is named, not run. It does not say
which field the statute means, and it does not recommend an option.

No number is typed here: every figure in the document is computed at build
time from the committed artifacts named in INPUTS or measured in scratch.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/revenue_field_execution_deepening.py"
SCHEMA = "malha-revenue-field-execution-deepening-1"
DECISION = "D212"            # the lane's number; the integration may renumber
LANE = "revenue-field-owner-decision-package-deepening"
OUT = "results/revenue_field_execution/execution.json"
DOC = "docs/REVENUE_FIELD_EXECUTION_DEEPENING.md"

PACKAGE = "migration/revenue_field_draft/DECISION_PACKAGE.json"
NO_ADOPTION = "migration/revenue_field_no_adoption/NO_ADOPTION_PACKAGE.json"
FIELD_REPORT = "results/v22_revenue_field/revenue_field.json"
H5 = "results/v22/h5_decomposition.json"
WORDING = "results/audit/h5_first_read_wording/wording.json"
DRAFT = "migration/revenue_field_draft"
OWNER_DECISION = f"{DRAFT}/OWNER_DECISION.json"
TOUCHED = ("src/malha/cli.py", "scripts/run_v2_ablation.py", "CONTRACTS.md")
CREATED = ("src/malha/eval/revenue.py", "tests/test_revenue_entry_points.py")
INPUTS = (PACKAGE, NO_ADOPTION, FIELD_REPORT, H5, WORDING,
          "results/revenue_field_deepening/deepening.json")

# A file larger than this is not a pinner of record in this tree's practice
# and is not scanned.
SCAN_LIMIT = 40 * 1024 * 1024

# What the scan does not read, and why:
#  - results/ci/: the D107 closing order writes its records there after every
#    lane check has run, so a census that counted them could not be current at
#    any closed head (the argument of the wave-14 lane
#    revenue-field-deepening-census-fix, applied here to the pin scan). A
#    closing record is an observation of a past closing, never an artifact an
#    adoption would rebuild.
#  - this report and its document: a scan that read them could not be stable,
#    because they print the short hashes they report.
SCAN_EXCLUDE_PREFIXES = ("results/ci/", "results/revenue_field_execution/")
SCAN_EXCLUDE_FILES = {"docs/REVENUE_FIELD_EXECUTION_DEEPENING.md"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args],
                          capture_output=True, text=True, check=True).stdout


def _tracked() -> list[str]:
    return _git("ls-files").split()


def scan_pins(needles: dict[str, str], short: bool = True) -> dict[str, list[dict]]:
    """Every tracked file that embeds the full hash of a needle file, and
    separately every one that embeds the first twelve characters only.

    The scan is of committed bytes, not of files on disk that differ from
    them: the tree is required to be clean for the scanned files by the
    caller's honesty, and `git ls-files` is the file list, never `ls`."""
    out: dict[str, list[dict]] = {k: [] for k in needles}
    shorts = {k: v[:12] for k, v in needles.items()}
    for rel in _tracked():
        if rel.startswith(SCAN_EXCLUDE_PREFIXES) or rel in SCAN_EXCLUDE_FILES:
            continue
        p = REPO / rel
        try:
            if p.stat().st_size > SCAN_LIMIT:
                continue
            data = p.read_bytes()
        except OSError:
            continue
        for name, digest in needles.items():
            kind = None
            if digest.encode() in data:
                kind = "full"
            elif short and shorts[name].encode() in data:
                kind = "short12"
            if kind:
                out[name].append({"file": rel, "hash_kind": kind})
    for rows in out.values():
        rows.sort(key=lambda r: (r["file"], r["hash_kind"]))
    return out


def pin_closure(touched: tuple[str, ...]) -> dict:
    """First-order pinners of each edited file, and second-order dependents:
    tracked files that embed the full hash of a first-order pinner. The
    closure is stated as exact at HEAD for these two levels; deeper levels
    are not computed and the report says so."""
    digests = {}
    for rel in touched:
        p = REPO / rel
        digests[rel] = _sha(p) if p.exists() else None
    live = {k: v for k, v in digests.items() if v}
    first = scan_pins(live)
    first_files = sorted({r["file"] for rows in first.values() for r in rows})
    second_needles = {}
    for rel in first_files:
        p = REPO / rel
        if p.exists() and rel not in live:
            second_needles[rel] = _sha(p)
    second = scan_pins(second_needles, short=False) if second_needles else {}
    second_files = sorted({r["file"] for rows in second.values() for r in rows
                           if r["file"] not in first_files})
    return {
        "edited_file_hashes": {k: (v[:12] if v else None) for k, v in digests.items()},
        "first_order": first,
        "first_order_files": first_files,
        "second_order_files": second_files,
        "levels_computed": 2,
    }


def rebuild_targets(artifacts: list[str]) -> dict[str, list[str]]:
    """Which make target rebuilds an artifact, read from the Makefile by
    blocks: a target line and its recipe are one block, and an artifact is
    held to be rebuilt by a target whose block names the artifact or the
    directory it sits in. `-check` targets are not rebuilds. An artifact no
    target names is a rebuild the transcript cannot delegate to make and is
    said so."""
    blocks: list[tuple[str, str]] = []
    name, buf = None, []
    for line in (REPO / "Makefile").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith(("\t", " ", "#", ".")) and ":" in line \
                and "=" not in line.split(":")[0]:
            if name:
                blocks.append((name, "\n".join(buf)))
            name = line.split(":")[0].strip()
            buf = [line]
        elif name and line.startswith("\t"):
            buf.append(line)
        elif not line.strip():
            if name:
                blocks.append((name, "\n".join(buf)))
            name, buf = None, []
    if name:
        blocks.append((name, "\n".join(buf)))
    targets = {}
    for art in artifacts:
        parent = str(Path(art).parent) + "/"
        # a parent directory is evidence only when it is specific: `docs/` or
        # `migration/` is named by blocks that have nothing to do with the
        # artifact, `results/v22_revenue_field/` is not
        parent_specific = parent.count("/") >= 2
        full_hits, parent_hits = [], []
        for tname, body in blocks:
            if " " in tname:
                continue
            # a `-check` target that names the artifact is evidence for its
            # build sibling of the same stem: the pair is this tree's idiom
            name = tname.removesuffix("-check")
            if tname.endswith("-check") and name not in {b for b, _ in blocks}:
                continue
            if art in body:
                full_hits.append(name)
            elif parent_specific and (parent in body or parent.rstrip("/") in body):
                parent_hits.append(name)
        targets[art] = sorted(set(full_hits)) or sorted(set(parent_hits))
    return targets


def rebuild_scripts(artifacts: list[str], targets: dict[str, list[str]]) -> dict[str, list[str]]:
    """For an artifact no make target names, which committed script writes
    it: the script that names the artifact path or its directory in its own
    source. Evidence by mention, no stronger claim."""
    out = {}
    scripts = sorted((REPO / "scripts").glob("*.py"))
    for art in artifacts:
        if targets.get(art):
            continue
        parent = str(Path(art).parent) + "/"
        hits = []
        for s in scripts:
            try:
                text = s.read_text(encoding="utf-8")
            except OSError:
                continue
            if art in text or parent in text or (
                    # the tree's scripts build paths from parts: the directory
                    # name and the file name in one script is evidence too
                    Path(art).name in text and Path(art).parent.name in text
            ):
                hits.append(f"scripts/{s.name}")
        out[art] = hits
    return out


def _copy_touched(scratch: Path, patches: list[str]) -> None:
    """Copy into scratch exactly the files the named patches touch, at the
    relative paths the patches expect, so `git apply` runs outside a
    repository."""
    files: set[str] = set()
    for patch in patches:
        for line in (REPO / DRAFT / patch).read_text(encoding="utf-8").splitlines():
            if line.startswith("--- a/"):
                files.add(line[len("--- a/"):])
            elif line.startswith("+++ b/") and not line.startswith("+++ b/dev/null"):
                files.add(line[len("+++ b/"):])
    for rel in files:
        src = REPO / rel
        dst = scratch / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            dst.write_bytes(src.read_bytes())


def _apply(scratch: Path, patch: Path, reverse: bool = False, check: bool = False) -> subprocess.CompletedProcess:
    cmd = ["git", "apply", "--whitespace=nowarn"]
    if reverse:
        cmd.append("--reverse")
    if check:
        cmd.append("--check")
    cmd.append(str(patch))
    return subprocess.run(cmd, cwd=scratch, capture_output=True, text=True, check=False)


def rehearse_patches(options: dict) -> dict:
    """Each option's patches are applied to a scratch copy of exactly the
    files they touch, in the order the package states, then reversed in the
    opposite order. Measured: the forward application applies, the reverse
    applies, the bytes after reversal are the bytes before, and whether a
    defaults patch can be applied without the mechanism (it must not:
    `src/malha/eval/revenue.py` does not exist before it)."""
    per_option = {}
    ordering = {}
    for opt in ("B", "W", "C"):
        spec = options[opt]
        patches = list(spec["source_patches"]) + ([spec["contract_patch"]] if spec.get("contract_patch") else [])
        with tempfile.TemporaryDirectory() as td:
            scratch = Path(td)
            _copy_touched(scratch, patches)
            before = {str(p.relative_to(scratch)): p.read_bytes()
                      for p in sorted(scratch.rglob("*")) if p.is_file()}
            steps = []
            ok = True
            for patch in patches:
                r = _apply(scratch, REPO / DRAFT / patch)
                steps.append({"patch": patch, "applied": r.returncode == 0,
                              "stderr_first_line": (r.stderr.strip().splitlines() or [""])[0][:120]})
                ok = ok and r.returncode == 0
            mid = {str(p.relative_to(scratch)): p.read_bytes()
                   for p in sorted(scratch.rglob("*")) if p.is_file()}
            rev_ok = True
            for patch in reversed(patches):
                r = _apply(scratch, REPO / DRAFT / patch, reverse=True)
                rev_ok = rev_ok and r.returncode == 0
            after = {str(p.relative_to(scratch)): p.read_bytes()
                     for p in sorted(scratch.rglob("*")) if p.is_file()}
            per_option[opt] = {
                "patches_in_order": patches,
                "forward_steps": steps,
                "every_forward_applied": ok,
                "created_files_present_after_forward": sorted(set(mid) - set(before)),
                "reverse_applied_in_reverse_order": rev_ok,
                "bytes_after_reversal_equal_bytes_before": after == before,
                "no_file_created_by_the_draft_survives_the_reversal":
                    not (set(after) - set(before)),
            }
    # order sensitivity: each option's second source patch without the first
    for opt in ("W", "C"):
        spec = options[opt]
        if len(spec["source_patches"]) < 2:
            continue
        with tempfile.TemporaryDirectory() as td:
            scratch = Path(td)
            second = spec["source_patches"][1]
            _copy_touched(scratch, spec["source_patches"][:1])
            # remove the file the mechanism would create, so the copy is the
            # tree as it is: no src/malha/eval/revenue.py
            victim = scratch / "src/malha/eval/revenue.py"
            if victim.exists():
                victim.unlink()
            r = _apply(scratch, REPO / DRAFT / second)
            ordering[f"{second}_without_{spec['source_patches'][0]}"] = {
                "applied": r.returncode == 0,
                "must_not_apply": True,
                "as_expected": r.returncode != 0,
            }
    return {"per_option": per_option, "patch_ordering": ordering,
            "method": "git apply on a scratch copy of exactly the files each patch touches; no repository, no build, nothing written outside scratch"}


def h5_sensitivity(field_report: dict, h5: dict, wording: dict) -> dict:
    """Whether the revenue-field choice can move any H5 reading at all.

    H5's contrasts are computed on named pool/noise/arm cells. The rows whose
    loss moves on the other field are named by the committed field report.
    If no moved row is in a cell an H5 reading is computed on, the choice is
    invariant for H5: it can neither resolve the `not_resolved` readings nor
    make the wording debt worse, and a correction of the H5 wording does not
    interact with the execution order of an adoption."""
    cells = []
    cell = h5.get("cell", {})
    if cell:
        cells.append({"role": "registered_cell", "pool": cell.get("pool"),
                      "noise": cell.get("noise"),
                      "arms": sorted({cell.get("a"), cell.get("b")} - {None})})
    comp = h5.get("companion_cell_per_class", {})
    if comp:
        arms = set()
        for row in comp.get("per_class", {}).values():
            arms.update(k for k in row if k.startswith("tp_"))
        cells.append({"role": "companion_cell_per_class", "pool": comp.get("pool"),
                      "noise": comp.get("noise"),
                      "arms": sorted({cell.get("a"), cell.get("b")} - {None})})
    moved = []
    for design, block in field_report["C_committed_rows"].items():
        for row in block.get("noise_arm_cells_whose_summed_loss_moves", []):
            moved.append({"design": design, "pool": block["pool"],
                          "noise": row["noise"], "arm": row["arm"],
                          "company_minus_world_brl": row["company_minus_world_brl"],
                          "sum_on_world_json_field": row["sum_loss_on_world_json_field"]})
    overlap = []
    for c in cells:
        for m in moved:
            if m["pool"] == c["pool"] and m["noise"] == c["noise"] and m["arm"] in c["arms"]:
                overlap.append({"cell": c["role"], "moved": m})
    # the relative size of the largest movement in any moved cell
    rel = []
    for m in moved:
        total = float(m["sum_on_world_json_field"])
        delta = abs(float(m["company_minus_world_brl"]))
        rel.append(delta / total if total else 0.0)
    wfields = wording.get("fields", {})
    unresolved = sorted(k for k, v in wfields.items() if v.get("decision") == "not_resolved")
    return {
        "h5_cells": cells,
        "moved_cells": moved,
        "moved_rows_in_any_h5_cell": overlap,
        "h5_readings_the_choice_can_move": len(overlap),
        "not_resolved_h5_fields": unresolved,
        "largest_relative_cell_movement": max(rel) if rel else 0.0,
        "wording_interaction": (
            "none" if not overlap else
            "the choice moves rows inside an H5 cell and the wording would have to be recomputed"),
    }


def transcripts(options: dict, closure: dict, targets: dict) -> dict:
    """The ordered execution transcript of each adopting option, generated
    from the measured closure: what is applied, in which order, and what is
    rebuilt afterwards, in an order in which no artifact is rebuilt before
    an artifact it pins. Nothing in the transcript is executed here."""
    first_order = closure["first_order_files"]
    # a simple topological order: artifacts that pin another first-order
    # artifact come after it
    order = []
    remaining = list(first_order)
    deps = {}
    for art in first_order:
        p = REPO / art
        deps[art] = set()
        if p.exists():
            data = p.read_bytes() if p.stat().st_size <= SCAN_LIMIT else b""
            for other in first_order:
                if other != art and (REPO / other).exists():
                    h = _sha(REPO / other).encode()
                    if h in data:
                        deps[art].add(other)
    while remaining:
        ready = [a for a in remaining if not (deps[a] & set(remaining))]
        if not ready:
            ready = remaining[:]  # a cycle: the order is then stated as unordered
        for a in sorted(ready):
            order.append(a)
            remaining.remove(a)
    out = {}
    for opt in ("B", "W", "C"):
        spec = options[opt]
        steps = [
            {"step": 1, "kind": "owner_decision_entry",
             "what": "a dated DECISIONS entry by the owner authorising the edit of the frozen files, and a filled-in migration/revenue_field_draft/OWNER_DECISION.json written by a person"},
            {"step": 2, "kind": "frozen_gate_authorization",
             "what": "the frozen gate must learn of the authorised edit; D173 records that listing the migrated head does not make it pass"},
        ]
        n = 3
        for patch in list(spec["source_patches"]) + ([spec["contract_patch"]] if spec.get("contract_patch") else []):
            steps.append({"step": n, "kind": "apply_patch",
                          "what": f"git apply {DRAFT}/{patch}"})
            n += 1
        steps.append({"step": n, "kind": "gate_test",
                      "what": f"copy {DRAFT}/test_revenue_entry_points.py to tests/ and state what happens to test_defaults_agree under this option"})
        n += 1
        for art in order:
            tgt = targets.get(art) or []
            how = (" or ".join(f"make {t}" for t in tgt)) if tgt else \
                "no make target names it: rebuilt by the script that writes it"
            steps.append({"step": n, "kind": "rebuild_artifact",
                          "what": f"rebuild {art} ({how})",
                          "artifact": art, "make_targets": tgt})
            n += 1
        steps.append({"step": n, "kind": "replace_no_adoption_package",
                      "what": "the D197 package refuses every tree on which a draft file is applied: it is replaced by a new package in the same entry, not edited"})
        out[opt] = {"option": opt, "name": spec["name"], "steps": steps,
                    "rebuild_count": len(order)}
    return {"artifact_rebuild_order": order, "per_option": out,
            "note": "K has no transcript: it is the state of the tree and nothing is applied or rebuilt"}


def decision_in_force() -> dict:
    """The D197 decision executed on this tree, imported rather than
    reimplemented, so this report cannot drift from what it reports."""
    spec = importlib.util.spec_from_file_location(
        "_malha_deepening_for_execution", REPO / "scripts" / "revenue_field_decision_deepening.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_malha_deepening_for_execution"] = mod
    spec.loader.exec_module(mod)
    pkg = json.loads((REPO / NO_ADOPTION).read_text())
    got = mod.execute(pkg)
    return {"outcome": got["outcome"], "exit": got["exit"], "findings": got["findings"],
            "executed_by": "scripts/revenue_field_decision_deepening.py execute, imported"}


def build() -> dict:
    pkg = json.loads((REPO / PACKAGE).read_text())
    field_report = json.loads((REPO / FIELD_REPORT).read_text())
    h5 = json.loads((REPO / H5).read_text())
    wording = json.loads((REPO / WORDING).read_text())
    closure = pin_closure(TOUCHED)
    # compare the measured first-order pinners with the list D136 wrote; the
    # decision package pins the hashes itself in its inputs_sha256, by design,
    # and is reported apart rather than as a pin the list missed
    d136 = pkg.get("pinned_by", {})
    comparison = {}
    for rel in TOUCHED:
        measured = sorted(r["file"] for r in closure["first_order"].get(rel, []) if r["hash_kind"] == "full")
        external = sorted(f for f in measured if f != PACKAGE)
        comparison[rel] = {
            "d136_list": sorted(d136.get(rel, [])),
            "measured_now": measured,
            "package_pins_itself_by_design": PACKAGE in measured,
            "measured_outside_the_package": external,
            "d136_list_still_complete": sorted(d136.get(rel, [])) == external,
        }
    artifacts = closure["first_order_files"]
    targets = rebuild_targets(artifacts)
    scripts_for = rebuild_scripts(artifacts, targets)
    rep = {
        "_schema": SCHEMA,
        "_note": ("Generated by scripts/revenue_field_execution_deepening.py. Post hoc, not "
                  "registered. Nothing here is applied, adopted, rebuilt or decided: no frozen "
                  "file is edited, no committed row is rewritten, no artifact is rebuilt, no "
                  "owner decision is written, and no provider or network is called."),
        "decision": DECISION,
        "lane": LANE,
        "builds_on": ["D124", "D136", "D151", "D161", "D173", "D197", "D206", "D207"],
        "inputs_sha256": {rel: _sha(REPO / rel) for rel in INPUTS if (REPO / rel).exists()},
        "edited_files": list(TOUCHED),
        "created_files": list(CREATED),
        "created_files_absent_at_head": {rel: not (REPO / rel).exists() for rel in CREATED},
        "freshness_closure": closure,
        "d136_pinned_by_comparison": comparison,
        "rebuild_targets": targets,
        "rebuild_scripts_for_untargeted": scripts_for,
        "draft_rehearsal": rehearse_patches(pkg["options"]),
        "h5_sensitivity": h5_sensitivity(field_report, h5, wording),
        "execution_transcripts": transcripts(pkg["options"], closure, targets),
        "decision_in_force": decision_in_force(),
        "owner_decision_file_present": (REPO / OWNER_DECISION).exists(),
        "decided": False,
        "applied_to_this_tree": False,
    }
    return rep


def render(rep: dict) -> str:
    L = []
    a = L.append
    a(f"# The revenue-field execution package, deepened: freshness, rollback, H5 sensitivity and the transcripts (post hoc, {rep['decision']})")
    a("")
    a(f"Generated by `scripts/revenue_field_execution_deepening.py` from `{OUT}`. Not edited by hand. Not registered. Nothing here is applied, adopted, rebuilt or decided: no frozen file is edited, no committed row is rewritten, no artifact is rebuilt, no owner decision is written. It adds to D124, D136, D151, D161, D173 and D197 and replaces none of them. The owner decides (D136); the decision in force is that nothing is adopted (D197).")
    a("")
    dif = rep["decision_in_force"]
    a("## 1. The decision in force, executed")
    a("")
    a(f"`scripts/revenue_field_decision_deepening.py execute` on this tree, imported and run by this build: **{dif['outcome']}**, exit {dif['exit']}, findings: {len(dif['findings'])}. An adoption is not an outcome of that package; it is a new dated entry and a new package.")
    a("")
    a("## 2. Exact artifact freshness requirements")
    a("")
    a("Every tracked file was scanned for the sha256 of each file the draft edits. What an adoption of B, W or C invalidates at once — and what decays while none happens, because each of these artifacts pins a file hash that any later change for any reason invalidates:")
    a("")
    a("| edited file | sha256 (first 12) | committed files that pin it |")
    a("|---|---|---|")
    cl = rep["freshness_closure"]
    for rel in rep["edited_files"]:
        rows = cl["first_order"].get(rel, [])
        full = sorted(r["file"] for r in rows if r["hash_kind"] == "full")
        a(f"| `{rel}` | `{cl['edited_file_hashes'][rel]}` | {len(full)} |")
    a("")
    a("First-order pinners (full hash) and short-hash mentions, and the make target that rebuilds each:")
    a("")
    a("| artifact | kind | rebuild target |")
    a("|---|---|---|")
    kind_of = {}
    for rel, rows in cl["first_order"].items():
        for r in rows:
            kind_of.setdefault(r["file"], set()).add(r["hash_kind"])
    for art in cl["first_order_files"]:
        tgts = rep["rebuild_targets"].get(art) or []
        kinds = ", ".join(sorted(kind_of.get(art, {"full"})))
        if tgts:
            how = " or ".join(f"`make {t}`" for t in tgts)
        else:
            scr = rep["rebuild_scripts_for_untargeted"].get(art) or []
            how = "no make target names it" + (("; named by " + ", ".join(f"`{x}`" for x in scr)) if scr else "; no script names it either")
        a(f"| `{art}` | {kinds} | {how} |")
    a("")
    comp = rep["d136_pinned_by_comparison"]
    a("The list D136 wrote, checked against the scan at HEAD (the decision package pins the hashes in its own `inputs_sha256` by design and is not a pin the list missed):")
    a("")
    for rel, c in comp.items():
        state = "still exact" if c["d136_list_still_complete"] else "no longer exact"
        extra = sorted(set(c["measured_outside_the_package"]) - set(c["d136_list"]))
        missing = sorted(set(c["d136_list"]) - set(c["measured_outside_the_package"]))
        line = f"- `{rel}`: {state} outside the package itself."
        if extra:
            line += " Pinners the list does not name: " + ", ".join(f"`{e}`" for e in extra) + "."
        if missing:
            line += " Listed files that no longer pin it: " + ", ".join(f"`{e}`" for e in missing) + "."
        # (f-strings throughout; no percent formatting)
        a(line)
    a("")
    mentions = {}
    for rel in rep["edited_files"]:
        m = sorted(r["file"] for r in cl["first_order"].get(rel, []) if r["hash_kind"] == "short12")
        if m:
            mentions[rel] = m
    if mentions:
        a("Short-hash mentions (the first twelve characters, as prose prints them; mentions, not pins of record):")
        a("")
        for rel, files in mentions.items():
            for f in files:
                a(f"- `{f}` mentions `{rel}`")
        a("")
    so = cl["second_order_files"]
    a(f"Second-order dependents (tracked files that pin a first-order pinner): {len(so)}. The closure is computed to two levels and no deeper; a deeper level, if one exists, is not claimed.")
    if so:
        for f in so:
            a(f"- `{f}`")
    a("")
    kinds = sorted({r["hash_kind"] for rows in cl["first_order"].values() for r in rows})
    a(f"Hash kinds found: {', '.join(kinds)}. A short-hash mention (first 12 characters, as prose documents print them) is reported as a mention, not a pin of record.")
    a("")
    a("## 3. The freshness of the draft itself, rehearsed at HEAD")
    a("")
    a("Each option's patches were applied to a scratch copy of exactly the files they touch, in the package's order, and taken back in reverse order. Nothing was built; no artifact was rebuilt.")
    a("")
    a("| option | forward applies | created files after forward | reverse applies | bytes after reversal identical | nothing created survives |")
    a("|---|---|---|---|---|---|")
    for opt, r in sorted(rep["draft_rehearsal"]["per_option"].items()):
        a(f"| {opt} | {'yes' if r['every_forward_applied'] else 'no'} | {len(r['created_files_present_after_forward'])} | {'yes' if r['reverse_applied_in_reverse_order'] else 'no'} | {'yes' if r['bytes_after_reversal_equal_bytes_before'] else 'no'} | {'yes' if r['no_file_created_by_the_draft_survives_the_reversal'] else 'no'} |")
    a("")
    a("Patch ordering, measured:")
    a("")
    for name, r in sorted(rep["draft_rehearsal"]["patch_ordering"].items()):
        a(f"- `{name}`: applied {'yes' if r['applied'] else 'no'} — as expected: {'yes' if r['as_expected'] else 'no'}. A defaults patch edits the file the mechanism creates; out of order it must not apply.")
    a("")
    a("## 4. Sensitivity to the unresolved H5 wording")
    a("")
    h = rep["h5_sensitivity"]
    unresolved = ", ".join(f"`{k}`" for k in h['not_resolved_h5_fields']) or "none"
    a(f"H5 readings that are `not_resolved` in the committed wording artifact: {unresolved}. The public wording of that is a documented debt (the wave-14 verifier's non-blocking finding 2).")
    a("")
    a(f"Rows whose loss moves on the other field: in pool(s) {sorted({m['pool'] for m in h['moved_cells']})}, arm(s) {sorted({m['arm'] for m in h['moved_cells']})}. H5's cells use arm(s) {sorted({ar for c in h['h5_cells'] for ar in c['arms']})} in pool(s) {sorted({c['pool'] for c in h['h5_cells']})}.")
    a("")
    a(f"**Moved rows inside any cell an H5 reading is computed on: {len(h['moved_rows_in_any_h5_cell'])}.** The interaction of the revenue-field choice with the H5 wording is therefore: {h['wording_interaction']}. The choice can neither resolve the `not_resolved` readings nor make the wording debt worse, and the correction of that wording does not belong in any adoption's execution order. The largest relative movement in any moved cell is {h['largest_relative_cell_movement']:.6f} of the cell's summed loss — the choice is small where it binds at all, and it does not bind where H5 reads.")
    a("")
    a("## 5. The implementation transcripts")
    a("")
    a(f"Generated, not executed. The artifact rebuild order (an artifact is never rebuilt before an artifact it pins): {len(rep['execution_transcripts']['artifact_rebuild_order'])} artifacts.")
    a("")
    for i, art in enumerate(rep["execution_transcripts"]["artifact_rebuild_order"], 1):
        a(f"{i}. `{art}`")
    a("")
    for opt, tr in sorted(rep["execution_transcripts"]["per_option"].items()):
        a(f"### Option {opt} — {tr['name']} ({len(tr['steps'])} steps)")
        a("")
        for s in tr["steps"]:
            a(f"{s['step']}. *{s['kind']}*: {s['what']}")
        a("")
    a("Option K has no transcript: it is the state of the tree and nothing is applied or rebuilt.")
    a("")
    a("## 6. What this does not do")
    a("")
    a("- It decides nothing and recommends nothing. `decided` is false and `applied_to_this_tree` is false in the report.")
    a("- No artifact is rebuilt: the transcripts name the rebuild steps and do not run them. The freshness closure is a measurement of what an adoption would invalidate, not a rebuild.")
    a("- The closure is exact for two levels of pinning at HEAD; deeper levels are not computed.")
    a("- The rehearsal applies the patches to copies of the files they touch, not to a clone of the tree: D161 and D173 rehearsed the whole-tree application and the migration, and this does not repeat them.")
    a("- Which figure the statute means is a legal judgment not made here, and no option is called correct.")
    a("")
    return "\n".join(L)


def check() -> list[str]:
    rep = build()
    problems = []
    committed = REPO / OUT
    if not committed.exists():
        problems.append(f"{OUT} is not committed")
    else:
        got = json.loads(committed.read_text())
        if got != rep:
            problems.append(f"{OUT} is not what the script writes now")
    doc = REPO / DOC
    if not doc.exists():
        problems.append(f"{DOC} is not committed")
    elif doc.read_text() != render(rep):
        problems.append(f"{DOC} is not what the script writes now")
    if (REPO / OWNER_DECISION).exists():
        problems.append(f"{OWNER_DECISION} exists: the owner's decision is not this script's to read into a passing check")
    for rel in CREATED:
        if (REPO / rel).exists():
            problems.append(f"{rel} exists in the tree: a draft file is applied")
    if rep["decision_in_force"]["outcome"] != "no_adoption":
        problems.append(f"the decision in force is {rep['decision_in_force']['outcome']}, not no_adoption")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=("build", "check"))
    args = ap.parse_args(argv)
    if args.cmd == "build":
        rep = build()
        out = REPO / OUT
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
        (REPO / DOC).write_text(render(rep))
        print(f"wrote {OUT} and {DOC}")
        return 0
    problems = check()
    for p in problems:
        print("FAIL:", p)
    print(f"revenue-field-execution-check: {len(problems)} problem(s)")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
