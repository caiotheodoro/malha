"""POST HOC: the revenue-field owner-decision execution package, deepened.

    uv run python scripts/revenue_field_execution_deepening.py build    # rebuild report + document
    uv run python scripts/revenue_field_execution_deepening.py check    # same build, write nothing, compare
    uv run python scripts/revenue_field_execution_deepening.py cascade-build     # rebuild the cascade detector report
    uv run python scripts/revenue_field_execution_deepening.py cascade-check     # the detector, write nothing
    uv run python scripts/revenue_field_execution_deepening.py cascade-controls  # print the scratch rehearsal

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
rebuilds none of the four artifacts the cascade detector watches: every
rebuild step is named, not run. It does not say
which field the statute means, and it does not recommend an option.

No number is typed here: every figure in the document is computed at build
time from the committed artifacts named in INPUTS or measured in scratch.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/revenue_field_execution_deepening.py"
SCHEMA = "malha-revenue-field-execution-deepening-1"
DECISION = "D220"            # the lane's number; the integration may renumber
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

CASCADE_OUT = "results/revenue_field_cascade/cascade.json"
CASCADE_SCHEMA = "malha-revenue-field-cascade-2"
CASCADE_HARDENING_DECISION = "D234"
PIN_HEX_LENGTH = {"git_blob": 40, "sha256": 64}
# The generated documents are not markdown inputs to the cascade report: this
# registry is the boundary of what a merge can make stale. The statute excerpt
# is deliberately absent from lineage outputs: `build` reads it, while
# `fetch-statute` is the only command that writes it.
CASCADE_STAGES = {
    "lineage": {
        "report": "results/revenue_field_lineage/lineage.json",
        "pin_field": "inputs_git_blob",
        "pin_kind": "git_blob",
        "expected_schema": "malha-revenue-field-lineage-2",
        "expected_decision": "D161",
        "expected_lane": "revenue-field-owner-decision-deepening",
        "builder_target": "revenue-field-lineage",
        "check_target": "revenue-field-lineage-check",
        "outputs": [
            "results/revenue_field_lineage/lineage.json",
            "docs/REVENUE_FIELD_LINEAGE.md",
            "migration/revenue_field_staged/STAGED_DRAFT.md",
            "migration/revenue_field_staged/FIELD_LABELS.draft.json",
        ],
    },
    "rehearsal": {
        "report": "results/revenue_field_rehearsal/rehearsal.json",
        "pin_field": "inputs_git_blob",
        "pin_kind": "git_blob",
        "expected_schema": "malha-revenue-field-migration-rehearsal-1",
        "expected_decision": "D173",
        "expected_lane": "revenue-field-migration-rehearsal",
        "builder_target": "revenue-field-rehearsal",
        "check_target": "revenue-field-rehearsal-check",
        "outputs": [
            "results/revenue_field_rehearsal/rehearsal.json",
            "docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md",
        ],
    },
    "deepening": {
        "report": "results/revenue_field_deepening/deepening.json",
        "pin_field": "inputs_sha256",
        "pin_kind": "sha256",
        "expected_schema": "malha-revenue-field-decision-deepening-1",
        "expected_decision": "D197",
        "expected_lane": "revenue-field-migration-decision-deepening",
        "builder_target": "revenue-field-deepening",
        "check_target": "revenue-field-deepening-check",
        "outputs": [
            "results/revenue_field_deepening/deepening.json",
            "migration/revenue_field_no_adoption/NO_ADOPTION_PACKAGE.json",
            "docs/REVENUE_FIELD_DECISION_DEEPENING.md",
        ],
    },
    "execution": {
        "report": "results/revenue_field_execution/execution.json",
        "pin_field": "inputs_sha256",
        "pin_kind": "sha256",
        "expected_schema": "malha-revenue-field-execution-deepening-1",
        "expected_decision": "D220",
        "expected_lane": "revenue-field-owner-decision-package-deepening",
        "builder_target": "revenue-field-execution",
        "check_target": "revenue-field-execution-check",
        "outputs": [
            "results/revenue_field_execution/execution.json",
            "docs/REVENUE_FIELD_EXECUTION_DEEPENING.md",
        ],
    },
    # D244: the seed-521 owner-decision chain is part of the same revenue-field
    # consequence surface. The first stage pins its inputs by repository path
    # already. The second keeps its original logical input names for the D239
    # reader and, for this detector, also publishes the same pins by path.
    "seed521_decision_consequence": {
        "report": "results/v3x_seed521/decision_consequence/REPORT.json",
        "pin_field": "inputs_sha256",
        "pin_kind": "sha256",
        "expected_schema": "malha-seed521-decision-consequence-1",
        "expected_decision": "D230",
        "expected_lane": "seed521-decision-consequence-science",
        "builder_target": "seed521-decision-consequence",
        "check_target": "seed521-decision-consequence-check",
        "outputs": [
            "results/v3x_seed521/decision_consequence/REPORT.json",
            "docs/V3X_SEED521_DECISION_CONSEQUENCE.md",
        ],
    },
    "seed521_execution_readiness": {
        "report": "results/v3x_seed521/execution_readiness/REPORT.json",
        "pin_field": "inputs_sha256_by_path",
        "pin_kind": "sha256",
        "expected_schema": "malha-seed521-execution-readiness-1",
        "expected_decision": "D239",
        "expected_lane": "seed521-owner-implementation-readiness",
        "builder_target": "seed521-execution-readiness",
        "check_target": "seed521-execution-readiness-check",
        "outputs": [
            "results/v3x_seed521/execution_readiness/REPORT.json",
            "docs/V3X_SEED521_EXECUTION_READINESS.md",
        ],
    },
}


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


# ---------------------------------------------------------------------------
# cascade freshness automation (D229)
# ---------------------------------------------------------------------------


def _blob_bytes(data: bytes) -> str:
    """The git blob id of bytes, without asking git to hash a file."""
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def _pin_digest(data: bytes, kind: str) -> str:
    if kind == "git_blob":
        return _blob_bytes(data)
    if kind == "sha256":
        return hashlib.sha256(data).hexdigest()
    raise ValueError(f"unknown pin kind {kind}")


def _cascade_dump(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def _topological_order(nodes: list[str], edges: list[dict]) -> tuple[list[str], list[str]]:
    """A deterministic upstream-before-downstream order, and the nodes left
    in a cycle when no such order exists."""
    index = {k: i for i, k in enumerate(nodes)}
    adj = {k: [] for k in nodes}
    indegree = {k: 0 for k in nodes}
    for e in edges:
        up, down = e["upstream"], e["downstream"]
        if up in adj and down in indegree:
            adj[up].append(down)
            indegree[down] += 1
    ready = sorted((k for k in nodes if not indegree[k]), key=index.get)
    out = []
    while ready:
        k = ready.pop(0)
        out.append(k)
        for down in sorted(adj[k], key=index.get):
            indegree[down] -= 1
            if not indegree[down]:
                ready.append(down)
                ready.sort(key=index.get)
    cyclic = sorted((k for k in nodes if indegree[k]), key=index.get)
    return out, cyclic


def _conflict_marker_lines(data: bytes) -> list[int]:
    """Line numbers of git merge-conflict structure, without copying content.

    A bare line of seven equals is also a Markdown underline, so it is treated
    as conflict structure only when an opening or closing conflict marker is
    present in the same file."""
    lines = data.splitlines()
    outer = [i for i, ln in enumerate(lines, 1)
             if ln.startswith((b"<<<<<<<", b">>>>>>>", b"|||||||"))]
    if not outer:
        return []
    middle = [i for i, ln in enumerate(lines, 1) if ln == b"======="]
    return sorted(set(outer + middle))


def _pin_path_problem(rel: str) -> str | None:
    if not rel or rel.startswith(("/", "\\")) or "\\" in rel:
        return "not_a_relative_repository_path"
    parts = rel.split("/")
    if any(x in ("", ".", "..") for x in parts):
        return "escapes_or_is_not_normalized"
    return None


def _pin_digest_problem(digest: str, kind: str) -> str | None:
    want = PIN_HEX_LENGTH[kind]
    if len(digest) != want:
        return "wrong_length"
    if not re.fullmatch(r"[0-9a-f]+", digest):
        return "not_lowercase_hex"
    return None


def _snapshot_file_bytes(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def evaluate_cascade(root: Path = REPO, stages: dict | None = None,
                     extra_stale: dict[str, list[str]] | None = None) -> dict:
    """Evaluate the declared pins of the cascade artifacts against the bytes
    now on disk. No timestamp, commit id, file time or artifact-written verdict
    is an input. The returned `pin_material` is internal redaction evidence and
    is never copied into the public report."""
    stages = stages or CASCADE_STAGES
    extra_stale = extra_stale or {}
    keys = list(stages)
    info: dict[str, dict] = {}
    pins_by: dict[str, set[str]] = {}
    pin_material: set[str] = set()
    for key in keys:
        spec = stages[key]
        report_rel = spec["report"]
        outputs = list(spec["outputs"])
        rec = {
            "report": report_rel,
            "pin_field": spec["pin_field"],
            "pin_kind": spec["pin_kind"],
            "builder_target": spec["builder_target"],
            "check_target": spec["check_target"],
            "outputs": outputs,
            "report_present": False,
            "report_valid": False,
            "invalid_reason": None,
            "schema_valid": False,
            "schema_findings": [],
            "pin_shape_findings": [],
            "input_file_type_findings": [],
            "output_file_type_findings": [],
            "report_merge_conflict_marker_lines": [],
            "merge_conflict_marker_inputs": [],
            "merge_conflict_marker_outputs": [],
            "dependency_inference_compromised": False,
            "declared_input_count": 0,
            "missing_inputs": [],
            "unreadable_inputs": [],
            "changed_inputs": [],
            "output_files_missing": [rel for rel in outputs if not (root / rel).is_file()],
            "direct_self_references": [],
        }
        pins: dict[str, str] = {}
        rp = root / report_rel
        if rp.exists() or rp.is_symlink():
            rec["report_present"] = True
            if rp.is_symlink() or not rp.is_file():
                rec["invalid_reason"] = "report_is_not_a_regular_file"
            else:
                try:
                    report_bytes = rp.read_bytes()
                    rec["report_merge_conflict_marker_lines"] = _conflict_marker_lines(report_bytes)
                    rep = json.loads(report_bytes)
                    if not isinstance(rep, dict):
                        raise json.JSONDecodeError("top level is not an object", "", 0)
                    for field, want in (("_schema", spec.get("expected_schema")),
                                        ("decision", spec.get("expected_decision")),
                                        ("lane", spec.get("expected_lane"))):
                        if want is not None and rep.get(field) != want:
                            rec["schema_findings"].append(f"{field}_is_not_the_registered_value")
                    rec["schema_valid"] = not rec["schema_findings"]
                    raw = rep.get(spec["pin_field"])
                    if not isinstance(raw, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in raw.items()):
                        rec["invalid_reason"] = f"{spec['pin_field']} is not a string-to-string object"
                    else:
                        pins = dict(raw)
                        rec["report_valid"] = True
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    rec["invalid_reason"] = type(exc).__name__
        for rel in outputs:
            out = root / rel
            if out.is_symlink() or (out.exists() and not out.is_file()):
                rec["output_file_type_findings"].append({"file": rel, "kind": "not_a_regular_file"})
            elif out.is_file():
                try:
                    markers = _conflict_marker_lines(out.read_bytes())
                except OSError:
                    markers = []
                if markers:
                    rec["merge_conflict_marker_outputs"].append({"file": rel, "lines": markers})
        missing, unreadable, changed = [], [], []
        for rel, recorded in sorted(pins.items()):
            pin_material.add(recorded)
            path_problem = _pin_path_problem(rel)
            digest_problem = _pin_digest_problem(recorded, spec["pin_kind"])
            if path_problem:
                rec["pin_shape_findings"].append({"input": rel, "problem": path_problem})
                continue
            if digest_problem:
                rec["pin_shape_findings"].append({"input": rel, "problem": f"pin_{digest_problem}"})
                continue
            f = root / rel
            if not f.exists():
                missing.append(rel)
                continue
            if f.is_symlink() or not f.is_file():
                rec["input_file_type_findings"].append({"input": rel, "kind": "not_a_regular_file"})
                unreadable.append(rel)
                continue
            try:
                data = f.read_bytes()
                actual = _pin_digest(data, spec["pin_kind"])
            except OSError:
                unreadable.append(rel)
                continue
            markers = _conflict_marker_lines(data)
            if markers:
                rec["merge_conflict_marker_inputs"].append({"input": rel, "lines": markers})
            pin_material.add(actual)
            if actual != recorded:
                changed.append(rel)
        rec["declared_input_count"] = len(pins)
        rec["missing_inputs"] = missing
        rec["unreadable_inputs"] = unreadable
        rec["changed_inputs"] = changed
        rec["direct_self_references"] = sorted(set(pins) & set(outputs))
        rec["dependency_inference_compromised"] = bool(
            rec["invalid_reason"] or rec["schema_findings"] or rec["pin_shape_findings"])
        info[key] = rec
        pins_by[key] = set(pins)

    edges = []
    dependencies = {k: [] for k in keys}
    for up in keys:
        for down in keys:
            if up == down:
                continue
            evidence = sorted(set(stages[up]["outputs"]) & pins_by.get(down, set()))
            if evidence:
                edges.append({"upstream": up, "downstream": down, "upstream_outputs_pinned": evidence})
                dependencies[down].append(up)
    for rows in dependencies.values():
        rows.sort(key=keys.index)
    order, cyclic = _topological_order(keys, edges)
    walk = order or keys

    direct_reasons: dict[str, list[str]] = {}
    for key in keys:
        rec = info[key]
        reasons = []
        if not rec["report_present"]:
            reasons.append("report_missing")
        elif not rec["report_valid"]:
            reasons.append("report_invalid")
        if rec["schema_findings"]:
            reasons.append("artifact_schema_or_provenance_mismatch")
        if rec["pin_shape_findings"]:
            reasons.append("pin_shape_invalid")
        if rec["input_file_type_findings"] or rec["output_file_type_findings"]:
            reasons.append("not_a_regular_file")
        if (rec["report_merge_conflict_marker_lines"] or rec["merge_conflict_marker_inputs"]
                or rec["merge_conflict_marker_outputs"]):
            reasons.append("merge_conflict_structure_present")
        if rec["missing_inputs"]:
            reasons.append("declared_input_missing")
        if rec["unreadable_inputs"]:
            reasons.append("declared_input_unreadable")
        if rec["changed_inputs"]:
            reasons.append("declared_input_changed")
        if rec["output_files_missing"]:
            reasons.append("registered_output_missing")
        reasons += list(extra_stale.get(key, []))
        direct_reasons[key] = reasons

    required = {k: bool(direct_reasons[k]) for k in keys}
    inherited = {k: [] for k in keys}
    for up in walk:
        if not required.get(up):
            continue
        for e in edges:
            if e["upstream"] != up:
                continue
            down = e["downstream"]
            if up not in inherited[down]:
                inherited[down].append(up)
            required[down] = True
    conservative_fallback = []
    for i, up in enumerate(walk):
        if not (required.get(up) and info[up]["dependency_inference_compromised"]):
            continue
        # A conflicted, substituted or malformed report cannot prove what it
        # pins. In that failure mode the registry order is used only as a
        # conservative suffix: never earlier than the compromised artifact,
        # never silent, and never presented as pin inference.
        for down in walk[i + 1:]:
            if up not in inherited[down]:
                inherited[down].append(up)
            required[down] = True
            conservative_fallback.append({"upstream": up, "downstream": down,
                                          "reason": "dependency_inference_compromised"})
    self_referential = any(info[key]["direct_self_references"] for key in keys)
    rebuild_order_valid = not cyclic and not self_referential
    rebuild_order = [k for k in walk if required.get(k)] if rebuild_order_valid else []
    findings = []
    for key in keys:
        if info[key]["direct_self_references"]:
            findings.append(f"{key} declares one of its own outputs as an input")
    if cyclic:
        findings.append("the inferred dependency graph has a cycle: " + ", ".join(cyclic))
    if any(CASCADE_OUT in pins_by.get(k, set()) for k in keys):
        findings.append(f"{CASCADE_OUT} is a declared input of the cascade it reports")

    public_stages = {}
    for key in keys:
        rec = dict(info[key])
        rec["upstream_dependencies"] = dependencies[key]
        rec["direct_rebuild_required"] = bool(direct_reasons[key])
        rec["direct_rebuild_reasons"] = direct_reasons[key]
        rec["rebuild_required_inherited_from"] = inherited[key]
        rec["rebuild_required"] = required[key]
        if (rec["changed_inputs"] or rec["missing_inputs"] or rec["unreadable_inputs"]
                or rec["schema_findings"] or rec["pin_shape_findings"]
                or rec["input_file_type_findings"] or rec["output_file_type_findings"]
                or rec["report_merge_conflict_marker_lines"] or rec["merge_conflict_marker_inputs"]
                or rec["merge_conflict_marker_outputs"]):
            rec["input_state"] = "stale"
        elif not rec["report_present"]:
            rec["input_state"] = "missing_report"
        elif not rec["report_valid"]:
            rec["input_state"] = "invalid_report"
        else:
            rec["input_state"] = "current"
        public_stages[key] = rec
    return {
        "stage_details": public_stages,
        "edges": edges,
        "dependency_order": order,
        "cyclic_nodes": cyclic,
        "direct_rebuild_required": {k: bool(direct_reasons[k]) for k in keys},
        "rebuild_required": required,
        "rebuild_order_valid": rebuild_order_valid,
        "rebuild_order": rebuild_order,
        "control_findings": findings,
        "conservative_inference_fallback": conservative_fallback,
        "pin_material": pin_material,
        "declared_inputs": {k: sorted(pins_by.get(k, set())) for k in keys},
    }


def _write_json_at(root: Path, rel: str, obj) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, sort_keys=True) + "\n")


def _synthetic_cascade(root: Path) -> dict:
    """A miniature four-stage cascade in a scratch directory. The names mirror
    the real dependency shape; none of the real artifacts is copied."""
    keys = ["lineage", "rehearsal", "deepening", "execution"]
    specs = {}
    for key in keys:
        report = f"artifacts/{key}.json"
        specs[key] = {
            "report": report,
            "pin_field": "inputs_sha256",
            "pin_kind": "sha256",
            "expected_schema": f"synthetic-{key}",
            "expected_decision": "synthetic",
            "expected_lane": "synthetic",
            "builder_target": f"build-{key}",
            "check_target": f"check-{key}",
            "outputs": [report],
        }
    inputs = {
        "lineage": ["inputs/base.txt"],
        "rehearsal": ["artifacts/lineage.json", "inputs/rehearsal.txt"],
        "deepening": ["artifacts/rehearsal.json", "inputs/deepening.txt"],
        "execution": ["artifacts/deepening.json", "inputs/execution.txt"],
    }
    for rel in sorted({x for rows in inputs.values() for x in rows if x.startswith("inputs/")}):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"scratch input {rel}\n")
    for key in keys:
        spec = specs[key]
        pins = {}
        for rel in inputs[key]:
            pins[rel] = _pin_digest((root / rel).read_bytes(), "sha256")
        _write_json_at(root, spec["report"], {
            "_schema": spec["expected_schema"], "decision": spec["expected_decision"],
            "lane": spec["expected_lane"], "inputs_sha256": pins})
    return specs


def _synthetic_seed521_cascade(root: Path) -> dict:
    """A two-stage scratch cascade with the seed-521 dependency shape.

    The readiness input is not copied from the repository. Its only role is to
    move as bytes: the consequence report must be directly stale when it moves,
    and the execution-readiness report must follow because it pins the
    consequence report by path."""
    keys = ["seed521_decision_consequence", "seed521_execution_readiness"]
    specs = {}
    for key in keys:
        report = f"artifacts/{key}.json"
        specs[key] = {
            "report": report,
            "pin_field": "inputs_sha256",
            "pin_kind": "sha256",
            "expected_schema": f"synthetic-{key}",
            "expected_decision": "synthetic",
            "expected_lane": "synthetic",
            "builder_target": f"build-{key}",
            "check_target": f"check-{key}",
            "outputs": [report],
        }
    inputs = {
        "seed521_decision_consequence": ["inputs/owner_readiness.txt"],
        "seed521_execution_readiness": [
            "artifacts/seed521_decision_consequence.json",
            "inputs/owner_readiness.txt",
        ],
    }
    readiness = root / "inputs/owner_readiness.txt"
    readiness.parent.mkdir(parents=True, exist_ok=True)
    readiness.write_text("scratch owner readiness bytes\n")
    for key in keys:
        spec = specs[key]
        pins = {rel: _pin_digest((root / rel).read_bytes(), "sha256")
                for rel in inputs[key] if (root / rel).exists()}
        _write_json_at(root, spec["report"], {
            "_schema": spec["expected_schema"], "decision": spec["expected_decision"],
            "lane": spec["expected_lane"], "inputs_sha256": pins})
    return specs


def _patch_created_files(patch: Path) -> list[str]:
    created = []
    lines = patch.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if line.startswith("--- /dev/null") and i + 1 < len(lines) and lines[i + 1].startswith("+++ b/"):
            created.append(lines[i + 1][len("+++ b/"):])
    return sorted(set(created))


def _cascade_workspace_paths() -> list[str]:
    """Every file byte the cascade evaluator can ask for, plus the files the
    owner-option patches touch. Copying this small closure is what lets the
    integration consequences be measured rather than typed."""
    rels = set()
    for spec in CASCADE_STAGES.values():
        rels.update(spec["outputs"])
        rp = REPO / spec["report"]
        if rp.is_file():
            try:
                rep = json.loads(rp.read_text())
                raw = rep.get(spec["pin_field"], {})
                if isinstance(raw, dict):
                    rels.update(k for k in raw if isinstance(k, str) and not _pin_path_problem(k))
            except (OSError, json.JSONDecodeError):
                pass
    pkg = json.loads((REPO / PACKAGE).read_text())
    for spec in pkg["options"].values():
        for name in list(spec["source_patches"]) + ([spec["contract_patch"]] if spec.get("contract_patch") else []):
            text = (REPO / DRAFT / name).read_text(encoding="utf-8")
            for line in text.splitlines():
                if line.startswith("--- a/"):
                    rels.add(line[len("--- a/"):])
                elif line.startswith("+++ b/") and not line.startswith("+++ b/dev/null"):
                    rels.add(line[len("+++ b/"):])
    rels.add(f"{DRAFT}/test_revenue_entry_points.py")
    return sorted(rels)


def _copy_cascade_workspace(scratch: Path) -> dict:
    copied, missing, not_regular = [], [], []
    for rel in _cascade_workspace_paths():
        src, dst = REPO / rel, scratch / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink() or (src.exists() and not src.is_file()):
            not_regular.append(rel)
        elif src.is_file():
            shutil.copyfile(src, dst)
            copied.append(rel)
        else:
            missing.append(rel)
    return {"files_copied": len(copied), "missing_at_head": missing, "not_regular_at_head": not_regular}


def owner_choice_cascade_consequences(options: dict) -> dict:
    """Measure, in scratch byte workspaces, what each owner choice does to the
    cascade. This is an integration consequence rehearsal, not an adoption:
    the patches are applied only to copies, reversed, and the workspace is
    deleted. No artifact builder is run and no owner file is written."""
    execution = json.loads((REPO / "results/revenue_field_execution/execution.json").read_text())
    transcripts = execution["execution_transcripts"]
    h5_interaction = execution["h5_sensitivity"]["wording_interaction"]
    per_option = {}
    for opt in ("K", "B", "W", "C"):
        spec = options[opt]
        patches = list(spec["source_patches"]) + ([spec["contract_patch"]] if spec.get("contract_patch") else [])
        with tempfile.TemporaryDirectory(prefix="rf_owner_choice_") as td:
            scratch = Path(td)
            workspace = _copy_cascade_workspace(scratch)
            before = _snapshot_file_bytes(scratch)
            forward = []
            forward_ok = True
            for name in patches:
                r = _apply(scratch, REPO / DRAFT / name)
                forward_ok = forward_ok and r.returncode == 0
                forward.append({"patch": name, "applied": r.returncode == 0})
            gate_copy = scratch / "tests/test_revenue_entry_points.py"
            gate_test_copied = opt != "K"
            if gate_test_copied:
                gate_copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(REPO / DRAFT / "test_revenue_entry_points.py", gate_copy)
            created_by_patches = sorted({x for name in patches
                                         for x in _patch_created_files(REPO / DRAFT / name)})
            new_python = sorted({x for x in created_by_patches if x.endswith(".py")}
                                | ({"tests/test_revenue_entry_points.py"} if gate_test_copied else set()))
            extra = {"deepening": ["adoption_adds_tracked_python_files_to_the_census"]} if new_python else {}
            ev = evaluate_cascade(scratch, extra_stale=extra)
            reverse_ok = True
            for name in reversed(patches):
                r = _apply(scratch, REPO / DRAFT / name, reverse=True)
                reverse_ok = reverse_ok and r.returncode == 0
            if gate_test_copied and gate_copy.exists():
                gate_copy.unlink()
            after = _snapshot_file_bytes(scratch)
            direct = {k: r["direct_rebuild_reasons"] for k, r in ev["stage_details"].items()
                      if r["direct_rebuild_required"]}
            per_option[opt] = {
                "option": opt,
                "name": spec["name"],
                "owner_decision_entry_and_file_required": opt != "K",
                "frozen_edit_authorization_required": bool(spec["edits_frozen_files"]),
                "frozen_gate_authorization_required": opt != "K",
                "patches_in_order": patches,
                "created_by_patches": created_by_patches,
                "draft_gate_test_copied": gate_test_copied,
                "new_python_files_that_move_the_deepening_census": new_python,
                "committed_rows_repriced": spec["committed_rows_repriced"],
                "entry_points_agree_by_default": spec["entry_points_agree_by_default"],
                "malha_eval_default_output_identical_to_frozen": spec["malha_eval_default_output_identical_to_frozen"],
                "runner_default_rows_identical_to_frozen": spec["runner_default_rows_identical_to_frozen"],
                "a_flag_reproduces_the_committed_rows": spec["a_flag_reproduces_the_committed_rows"],
                "draft_gate_tests_failing": spec["draft_gate_tests_failing"],
                "h5_wording_interaction": h5_interaction,
                "forward_patch_application_in_scratch": {"steps": forward, "every_forward_applied": forward_ok},
                "cascade_directly_stale_stages": direct,
                "cascade_rebuild_order": ev["rebuild_order"],
                "cascade_rebuild_order_valid": ev["rebuild_order_valid"],
                "execution_package_artifact_rebuild_order": (
                    [] if opt == "K" else transcripts["artifact_rebuild_order"]),
                "reverse_patch_application_in_reverse_order": reverse_ok,
                "copied_gate_test_removed_during_rollback": gate_test_copied,
                "workspace_bytes_after_rollback_equal_before": after == before,
                "workspace": workspace,
                "no_adoption_package_must_be_replaced": opt != "K",
                "adopted_here": False,
                "owner_decision_written_here": False,
            }
    return {
        "method": ("the cascade input/output closure is copied to scratch; each option's patches are applied "
                   "there in package order, the evaluator is rerun on those bytes, the patches are reversed, "
                   "the copied gate test is removed, and the workspace is compared byte for byte"),
        "options_compared": ["K", "B", "W", "C"],
        "per_option": per_option,
        "no_option_recommended": True,
        "no_patch_applied_to_this_tree": True,
    }


def rehearse_cascade_ordering() -> dict:
    """Rehearse the detector and its ordering in temporary scratch directories.
    The mutations imitate merge-time input changes; no real artifact or builder
    is run. Each expected order is fixed here as a control, then compared with
    the detector's order."""
    cases = []
    all_passed = True
    with tempfile.TemporaryDirectory(prefix="rf_cascade_") as tmp:
        base = Path(tmp)
        mutations = [
            ("clean", None, [], None),
            ("lineage_input_changed_after_merge", "inputs/base.txt",
             ["lineage", "rehearsal", "deepening", "execution"], None),
            ("rehearsal_input_changed_after_merge", "inputs/rehearsal.txt",
             ["rehearsal", "deepening", "execution"], None),
            ("deepening_input_changed_after_merge", "inputs/deepening.txt",
             ["deepening", "execution"], None),
            ("execution_input_changed_after_merge", "inputs/execution.txt", ["execution"], None),
            # a merge can add a file a census reads without changing any
            # declared pin: the cheap freshness check is the detector, and
            # the same downstream suffix must follow
            ("deepening_census_changed_after_merge", None,
             ["deepening", "execution"], {"deepening": ["cheap_freshness_check_reports_drift"]}),
        ]
        for name, mutate, expected, extra in mutations:
            root = base / name
            specs = _synthetic_cascade(root)
            if mutate:
                with (root / mutate).open("a") as f:
                    f.write("merge-time change\n")
            got = evaluate_cascade(root, specs, extra_stale=extra)["rebuild_order"]
            passed = got == expected
            all_passed &= passed
            cases.append({"case": name, "mutated_input": mutate,
                          "expected_rebuild_order": expected, "rebuild_order": got,
                          "passed": passed})

        root = base / "seed521_owner_readiness_changed_after_merge"
        specs = _synthetic_seed521_cascade(root)
        with (root / "inputs/owner_readiness.txt").open("a") as f:
            f.write("merge-time readiness change\n")
        ev = evaluate_cascade(root, specs)
        expected = ["seed521_decision_consequence", "seed521_execution_readiness"]
        consequence = ev["stage_details"]["seed521_decision_consequence"]
        execution = ev["stage_details"]["seed521_execution_readiness"]
        passed = (ev["rebuild_order"] == expected
                  and consequence["changed_inputs"] == ["inputs/owner_readiness.txt"]
                  and consequence["direct_rebuild_required"]
                  and "seed521_decision_consequence" in execution["rebuild_required_inherited_from"])
        all_passed &= passed
        cases.append({"case": "seed521_owner_readiness_changed_after_merge",
                      "mutated_input": "inputs/owner_readiness.txt",
                      "expected_rebuild_order": expected,
                      "rebuild_order": ev["rebuild_order"], "passed": passed})

        root = base / "simultaneous_merge_inputs"
        specs = _synthetic_cascade(root)
        for rel in ("inputs/rehearsal.txt", "inputs/execution.txt"):
            with (root / rel).open("a") as f:
                f.write("one side of the merge\n")
        ev = evaluate_cascade(root, specs)
        expected = ["rehearsal", "deepening", "execution"]
        passed = ev["rebuild_order"] == expected
        all_passed &= passed
        cases.append({"case": "simultaneous_merge_inputs_take_the_union_in_order",
                      "mutated_input": "inputs/rehearsal.txt+inputs/execution.txt",
                      "expected_rebuild_order": expected,
                      "rebuild_order": ev["rebuild_order"], "passed": passed})

        root = base / "merge_conflicted_input"
        specs = _synthetic_cascade(root)
        conflicted = root / "inputs/deepening.txt"
        conflicted.write_text("<<<<<<< ours\nbase\n=======\nmerged\n>>>>>>> theirs\n")
        ev = evaluate_cascade(root, specs)
        expected = ["deepening", "execution"]
        detail = ev["stage_details"]["deepening"]
        passed = (ev["rebuild_order"] == expected and detail["merge_conflict_marker_inputs"]
                  and "merge_conflict_structure_present" in detail["direct_rebuild_reasons"])
        all_passed &= passed
        cases.append({"case": "merge_conflicted_input_is_localised_and_order_survives",
                      "mutated_input": "inputs/deepening.txt",
                      "expected_rebuild_order": expected,
                      "rebuild_order": ev["rebuild_order"], "passed": passed})

        root = base / "merge_conflicted_reports"
        specs = _synthetic_cascade(root)
        for key in ("deepening", "execution"):
            (root / specs[key]["report"]).write_text("<<<<<<< ours\n{}\n=======\n{}\n>>>>>>> theirs\n")
        ev = evaluate_cascade(root, specs)
        expected = ["deepening", "execution"]
        passed = (ev["rebuild_order"] == expected
                  and bool(ev["stage_details"]["deepening"]["report_merge_conflict_marker_lines"])
                  and bool(ev["stage_details"]["deepening"]["dependency_inference_compromised"])
                  and bool(ev["conservative_inference_fallback"]))
        all_passed &= passed
        cases.append({"case": "merge_conflicted_reports_use_the_conservative_suffix",
                      "mutated_input": "artifacts/deepening.json+artifacts/execution.json",
                      "expected_rebuild_order": expected,
                      "rebuild_order": ev["rebuild_order"], "passed": passed})

        root = base / "malformed_pin_shape"
        specs = _synthetic_cascade(root)
        report = specs["rehearsal"]["report"]
        obj = json.loads((root / report).read_text())
        first = min(obj["inputs_sha256"])
        obj["inputs_sha256"][first] = "not-a-pin"
        _write_json_at(root, report, obj)
        ev = evaluate_cascade(root, specs)
        expected = ["rehearsal", "deepening", "execution"]
        detail = ev["stage_details"]["rehearsal"]
        passed = (ev["rebuild_order"] == expected and detail["pin_shape_findings"]
                  and "pin_shape_invalid" in detail["direct_rebuild_reasons"])
        all_passed &= passed
        cases.append({"case": "malformed_pin_shape_is_refused",
                      "mutated_input": report, "expected_rebuild_order": expected,
                      "rebuild_order": ev["rebuild_order"], "passed": passed})

        root = base / "schema_substitution"
        specs = _synthetic_cascade(root)
        report = specs["execution"]["report"]
        obj = json.loads((root / report).read_text())
        obj["_schema"] = "substituted"
        _write_json_at(root, report, obj)
        ev = evaluate_cascade(root, specs)
        detail = ev["stage_details"]["execution"]
        passed = (ev["rebuild_order"] == ["execution"] and detail["schema_findings"]
                  and "artifact_schema_or_provenance_mismatch" in detail["direct_rebuild_reasons"])
        all_passed &= passed
        cases.append({"case": "schema_substitution_is_refused",
                      "mutated_input": report, "expected_rebuild_order": ["execution"],
                      "rebuild_order": ev["rebuild_order"], "passed": passed})

        root = base / "direct_self_reference"
        specs = _synthetic_cascade(root)
        report = specs["execution"]["report"]
        obj = json.loads((root / report).read_text())
        obj["inputs_sha256"][report] = "0" * 64
        _write_json_at(root, report, obj)
        ev = evaluate_cascade(root, specs)
        passed = bool(ev["stage_details"]["execution"]["direct_self_references"]) and bool(ev["control_findings"])
        all_passed &= passed
        cases.append({"case": "direct_self_reference_is_a_control_failure",
                      "mutated_input": report, "expected_rebuild_order": None,
                      "rebuild_order": ev["rebuild_order"], "passed": passed})

        root = base / "dependency_cycle"
        specs = {
            "first": {"report": "a.json", "pin_field": "inputs_sha256", "pin_kind": "sha256",
                      "builder_target": "build-a", "check_target": "check-a", "outputs": ["a.json"]},
            "second": {"report": "b.json", "pin_field": "inputs_sha256", "pin_kind": "sha256",
                       "builder_target": "build-b", "check_target": "check-b", "outputs": ["b.json"]},
        }
        root.mkdir(parents=True, exist_ok=True)
        _write_json_at(root, "a.json", {"inputs_sha256": {"b.json": "0" * 64}})
        _write_json_at(root, "b.json", {"inputs_sha256": {"a.json": "0" * 64}})
        ev = evaluate_cascade(root, specs)
        passed = bool(ev["cyclic_nodes"]) and any("cycle" in x for x in ev["control_findings"])
        all_passed &= passed
        cases.append({"case": "dependency_cycle_is_a_control_failure",
                      "mutated_input": None, "expected_rebuild_order": None,
                      "rebuild_order": ev["rebuild_order"], "passed": passed})
    return {"temporary_scratch_directories_removed": True,
            "cases": cases, "all_cases_passed": all_passed,
            "ordering_rule": "a stage is never ordered before an upstream stage whose output it pins"}


def _load_cascade_script(rel: str):
    key = "_malha_cascade_" + rel.rsplit("/", 1)[-1].removesuffix(".py")
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def _redact_pin_like(text: str) -> str:
    """A diagnostic with pin-shaped hexadecimal material removed. The cascade
    report may say that a check failed, but may not become a pin holder itself."""
    return re.sub(r"[0-9a-f]{12,}", "<pin-like-hex>", text)


def cheap_freshness_checks() -> dict:
    """The seconds-level freshness checks the four artifacts already have.

    Lineage, rehearsal and deepening expose their census tier as
    `check(recompute=False)`. Execution has no separate census tier because
    its whole check is seconds; it is still a check, not a builder target, and
    writes nothing. An exception is evidence of failure, never a pass."""
    scripts = {
        "lineage": "scripts/revenue_field_lineage.py",
        "rehearsal": "scripts/revenue_field_migration_rehearsal.py",
        "deepening": "scripts/revenue_field_decision_deepening.py",
    }
    out = {}
    for key, rel in scripts.items():
        try:
            problems = _load_cascade_script(rel).check(recompute=False)
            out[key] = {"command": "check --no-recompute", "passed": not problems,
                        "problem_count": len(problems),
                        "problem_samples_redacted": [_redact_pin_like(x[:240]) for x in problems[:3]]}
        except Exception as exc:  # noqa: BLE001 — the detector reports any check failure and fails closed
            out[key] = {"command": "check --no-recompute", "passed": False, "problem_count": None,
                        "problem_samples_redacted": [], "exception_type": type(exc).__name__}
    try:
        problems = check()
        out["execution"] = {"command": "check", "passed": not problems,
                            "problem_count": len(problems),
                            "problem_samples_redacted": [_redact_pin_like(x[:240]) for x in problems[:3]]}
    except Exception as exc:  # noqa: BLE001 — the detector reports any check failure and fails closed
        out["execution"] = {"command": "check", "passed": False, "problem_count": None,
                            "problem_samples_redacted": [], "exception_type": type(exc).__name__}
    seed521_scripts = {
        "seed521_decision_consequence": "scripts/v3x_seed521_decision_consequence.py",
        "seed521_execution_readiness": "scripts/v3x_seed521_execution_readiness.py",
    }
    for key, rel in seed521_scripts.items():
        try:
            problems = _load_cascade_script(rel).check()
            out[key] = {"command": "check", "passed": not problems,
                        "problem_count": len(problems),
                        "problem_samples_redacted": [_redact_pin_like(x[:240]) for x in problems[:3]]}
        except Exception as exc:  # noqa: BLE001 — the detector reports any check failure and fails closed
            out[key] = {"command": "check", "passed": False, "problem_count": None,
                        "problem_samples_redacted": [], "exception_type": type(exc).__name__}
    return out


def build_cascade() -> dict:
    cheap = cheap_freshness_checks()
    extra = {k: ["cheap_freshness_check_reports_drift"] for k, r in cheap.items() if not r["passed"]}
    ev = evaluate_cascade(REPO, extra_stale=extra)
    for key, rec in ev["stage_details"].items():
        rec["cheap_freshness_check"] = cheap.get(key, {"passed": False, "problem_count": None,
                                                       "problem_samples_redacted": [],
                                                       "exception_type": "missing_check_result"})
    rehearsal = rehearse_cascade_ordering()
    package = json.loads((REPO / PACKAGE).read_text())
    owner_consequences = owner_choice_cascade_consequences(package["options"])
    make_text = (REPO / "Makefile").read_text(encoding="utf-8")
    target_lines = make_text.splitlines()
    violations = list(ev["control_findings"])
    for key, rec in ev["stage_details"].items():
        for kind in ("builder_target", "check_target"):
            target = rec[kind]
            present = any(ln.startswith(target + ":") for ln in target_lines)
            rec[f"{kind}_declared_in_makefile"] = present
            if not present:
                violations.append(f"{key}: `{target}` is not a Makefile target")
    if not rehearsal["all_cases_passed"]:
        violations.append("the scratch ordering rehearsal has a failed case")
    for opt, row in owner_consequences["per_option"].items():
        if not row["forward_patch_application_in_scratch"]["every_forward_applied"]:
            violations.append(f"owner option {opt}: a patch does not apply in the scratch consequence rehearsal")
        if not row["reverse_patch_application_in_reverse_order"]:
            violations.append(f"owner option {opt}: reverse patch application fails in the scratch consequence rehearsal")
        if not row["workspace_bytes_after_rollback_equal_before"]:
            violations.append(f"owner option {opt}: the scratch consequence workspace does not roll back byte-identically")
        if not row["cascade_rebuild_order_valid"]:
            violations.append(f"owner option {opt}: the scratch consequence cascade produces no trusted rebuild order")
    required = ev["rebuild_required"]
    order = ev["rebuild_order"]
    rep = {
        "_schema": CASCADE_SCHEMA,
        "_note": ("Generated by scripts/revenue_field_execution_deepening.py cascade-build. "
                  "Post hoc, not registered. This is a freshness detector and ordering rehearsal: "
                  "it runs no artifact builder, applies no patch to this tree, edits no frozen file, "
                  "rewrites no committed row, writes no owner decision, calls no provider and no network."),
        "decision": "D229",
        "lane": "revenue-field-cascade-automation",
        "hardening": {
            "decision": CASCADE_HARDENING_DECISION,
            "lane": "revenue-field-automation-integration-hardening",
            "no_adoption": True,
        },
        "builds_on": ["D161", "D173", "D197", "D220", "D230", "D239"],
        "detection_rule": {
            "compares": "each digest declared by a committed artifact with the digest recomputed from current file bytes",
            "uses_file_bytes_not_file_times": True,
            "uses_no_commit_id_or_timestamp": True,
            "propagation": "conservative: when an upstream artifact is stale, every downstream artifact that pins one of its outputs is rebuilt after it even before the upstream bytes are known; when a report cannot prove its pins, the registry suffix is used only as a labelled conservative fallback",
        },
        "adversarial_freshness_controls": {
            "artifact_schema_decision_and_lane_are_exact": True,
            "pin_paths_must_be_normalized_relative_repository_paths": True,
            "pin_digests_must_have_the_registered_length_and_lowercase_hex_form": True,
            "symlinks_and_non_regular_files_are_refused": True,
            "merge_conflict_structure_is_localized_by_file_and_line_without_copying_content": True,
            "conflicted_or_substituted_reports_use_only_the_labelled_conservative_suffix": True,
            "pin_material_is_never_printed_even_when_a_control_fails": True,
        },
        "stages": ev["stage_details"],
        "dependencies": ev["edges"],
        "dependency_order": ev["dependency_order"],
        "conservative_inference_fallback": ev["conservative_inference_fallback"],
        "owner_choice_consequences": owner_consequences,
        "rebuild_required": required,
        "rebuild_order_valid": ev["rebuild_order_valid"],
        "rebuild_order": order,
        "rebuild_commands": [f"make {ev['stage_details'][k]['builder_target']}" for k in order],
        "scratch_rehearsal": rehearsal,
        "self_reference_resistance": {
            "direct_output_self_reference_free": not any(
                r["direct_self_references"] for r in ev["stage_details"].values()),
            "dependency_graph_acyclic": not ev["cyclic_nodes"],
            "cascade_output_is_not_a_declared_input": not any(
                CASCADE_OUT in rows for rows in ev["declared_inputs"].values()),
            "cascade_output_is_not_python_or_censused_prose": not CASCADE_OUT.endswith(
                (".py", ".md", ".tex", ".txt", ".cff")),
            "cascade_output_carries_no_priced_row_list": None,
            "raw_pin_material_absent_from_this_report": None,
            "raw_pin_material_in_output_count": None,
            "hex_like_material_absent_from_this_report": None,
            "hex_like_material_in_output_count": None,
            "violations": violations,
        },
    }
    # The lineage census reads a JSON document as priced rows only when the
    # document itself is a list or its top-level `rows` is one. Mirror that
    # shape exactly, using the lineage script's loss keys rather than a copy.
    lin = _load_cascade_script("scripts/revenue_field_lineage.py")
    rows = rep if isinstance(rep, list) else rep.get("rows") if isinstance(rep, dict) else None
    carries_priced_rows = isinstance(rows, list) and any(
        isinstance(r, dict) and any(k in r for k in lin.LOSS_KEYS) for r in rows)
    rep["self_reference_resistance"]["cascade_output_carries_no_priced_row_list"] = not carries_priced_rows
    if carries_priced_rows:
        rep["self_reference_resistance"]["violations"].append(
            "the cascade report itself has the JSON shape of priced rows")
    # Redaction is controlled against the bytes that will be committed, after
    # every path and count is present. Raw pin material is deliberately not
    # printed even when this control fails; printing it would create the pin
    # the control exists to prevent.
    # Scan to a fixed point: the count and boolean fields are themselves part
    # of the serialized report. In practice one rewrite reaches the fixed
    # point because those fields are small decimal integers and booleans, but
    # the loop is the control rather than the assumption.
    ctrl = rep["self_reference_resistance"]
    fixed = False
    for _ in range(3):
        body = _cascade_dump(rep)
        leaks = 0
        for digest in ev["pin_material"]:
            if digest and (digest in body or (len(digest) >= 12 and digest[:12] in body)):
                leaks += 1
        hex_like = len(re.findall(r"[0-9a-f]{12,}", body))
        want = (leaks, leaks == 0, hex_like, hex_like == 0)
        have = (ctrl["raw_pin_material_in_output_count"],
                ctrl["raw_pin_material_absent_from_this_report"],
                ctrl["hex_like_material_in_output_count"],
                ctrl["hex_like_material_absent_from_this_report"])
        if want == have:
            fixed = True
            break
        (ctrl["raw_pin_material_in_output_count"],
         ctrl["raw_pin_material_absent_from_this_report"],
         ctrl["hex_like_material_in_output_count"],
         ctrl["hex_like_material_absent_from_this_report"]) = want
    if not fixed:
        ctrl["violations"].append("the pin-material scan of the cascade report did not reach a fixed point")
    if ctrl["raw_pin_material_in_output_count"]:
        ctrl["violations"].append(
            "raw pin material would be embedded in the cascade report")
    if ctrl["hex_like_material_in_output_count"]:
        ctrl["violations"].append(
            "pin-shaped hexadecimal material would be embedded in the cascade report")
    return rep


def check_cascade() -> list[str]:
    rep = build_cascade()
    problems = []
    committed = REPO / CASCADE_OUT
    if not committed.exists():
        problems.append(f"{CASCADE_OUT} is not committed")
    elif committed.read_text() != _cascade_dump(rep):
        problems.append(f"{CASCADE_OUT} is not what the script writes now")
    if rep["rebuild_order"]:
        problems.append("cascade artifacts require rebuild in this order: " + ", ".join(rep["rebuild_order"]))
    violations = rep["self_reference_resistance"]["violations"]
    if violations:
        problems.append("self-reference controls fail: " + "; ".join(violations))
    if not rep["scratch_rehearsal"]["all_cases_passed"]:
        problems.append("the scratch ordering rehearsal has a failed case")
    return problems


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
    ap.add_argument("cmd", choices=("build", "check", "cascade-build", "cascade-check", "cascade-controls"))
    args = ap.parse_args(argv)
    if args.cmd == "build":
        rep = build()
        out = REPO / OUT
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
        (REPO / DOC).write_text(render(rep))
        print(f"wrote {OUT} and {DOC}")
        return 0
    if args.cmd == "cascade-build":
        rep = build_cascade()
        out = REPO / CASCADE_OUT
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(_cascade_dump(rep))
        print(f"wrote {CASCADE_OUT}")
        return 0
    if args.cmd == "cascade-controls":
        rehearsal = rehearse_cascade_ordering()
        print(json.dumps(rehearsal, indent=1, sort_keys=True))
        return 0 if rehearsal["all_cases_passed"] else 1
    if args.cmd == "cascade-check":
        problems = check_cascade()
        for p in problems:
            print("FAIL:", p)
        print(f"revenue-field-cascade-check: {len(problems)} problem(s)")
        return 2 if problems else 0
    problems = check()
    for p in problems:
        print("FAIL:", p)
    print(f"revenue-field-execution-check: {len(problems)} problem(s)")
    return 2 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
