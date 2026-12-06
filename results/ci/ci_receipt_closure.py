"""Exact current-head CI receipt closure machinery, rehearsed (D270).

    uv run python results/ci/ci_receipt_closure.py plan          # print the ordering; writes nothing
    uv run python results/ci/ci_receipt_closure.py write         # write results/ci/ci_receipt_closure/
    uv run python results/ci/ci_receipt_closure.py check         # byte-check the committed files
    uv run python results/ci/ci_receipt_closure.py fetch-dry-run --branch <branch>  # network; writes nothing

This is not a close, not a validation receipt and not permission to push. It answers the
wave-19 verifier's open CI-layer finding in two pieces:

* `scripts/ci_validate.py --exact-closure` is the real fetch discipline integration now
  gets through `make ci-fetch`: one successful run at the exact local HEAD, both exact
  workflow artifacts in that one run, API zip digests matching the downloaded bytes, green
  receipts for that commit and content hash, transactional installation, replacement only
  of absent/stale/moved slot bytes, and no overwrite of current red evidence; and
* this file rehearses where that fetch sits in the integration/fixed-point order. The
  rehearsal runs no tests, downloads nothing and writes no receipt.

The base case is the wave-19 integrated head reported by the independent verifier. Its
three top-level slot receipts are recomputed here as stale/moved wave-16 bytes. That is a
correct refusal state, not a defect to hide. The exact hosted green run of the wave-19
integration is evidence about that integration tree; it is not wave-17 closure evidence,
and this lane does not install it in the closure slot.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load_script(name: str):
    key = f"_malha_ci_receipt_closure_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


ci = _load_script("ci_validate")
ro = _load_script("release_ordering")

SCHEMA = "malha-ci-receipt-closure/1"
DECISION = "D270"
OUT = HERE / "ci_receipt_closure"
OK, OPEN, REFUSED, BLOCKED = 0, 1, 2, 3

# The exact wave-19 integrated head the independent verifier downloaded hosted receipts
# for. The pin is an identifier, not evidence; the diagnosis below is recomputed from git
# objects. The verifier's artifact hashes are deliberately not copied into this file.
W19_BASE = {
    "branch": "hillclimb/w19-integrated-malha",
    "head": "12434422b230c4c2fd244ee0775c91ddc9e9e42e",
    "hosted_run_id": 47668661655,
    "prior_slot_wave": "w16",
}
CLOSURE_WAVE = "w17"
CLOSURE_BRANCH = "hillclimb/w17-integrated-malha"
DRY_RUN = OUT / "W19_EXACT_FETCH_DRY_RUN.json"

CONTROLS = (
    "exact_local_remote_head_binding",
    "one_successful_run_both_tiers",
    "job_tier_artifact_binding",
    "artifact_zip_digest_binding",
    "receipt_commit_content_green_binding",
    "no_manual_receipt_rewrites",
    "local_receipt_not_fabricated",
    "stale_moved_slots_replaceable",
    "current_red_evidence_preserved",
    "atomic_receipt_commit_before_release_close",
    "hosted_green_not_wave_closure",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)


def blob(repo: Path, rev: str, path: str) -> bytes | None:
    p = git(repo, "show", f"{rev}:{path}")
    return p.stdout if p.returncode == 0 else None


def has_commit(repo: Path, commit: str) -> bool:
    return git(repo, "cat-file", "-e", f"{commit}^{{commit}}").returncode == 0


def receipt_rows_at(commit: str, repo: Path = ROOT) -> list[dict]:
    """The three top-level slot receipts of `commit`, classified by the same predicates
    `ci_validate.py check` and release ordering use. Nothing is read from the worktree."""
    rows = []
    blobs = ci.archive_blobs(repo, rev=commit)
    head_content = ro.content_digest(commit, repo)
    prior = W19_BASE["prior_slot_wave"]
    for rel in ci.RECEIPTS:
        data = blob(repo, commit, rel)
        row = {"path": rel, "present": data is not None}
        if data is None:
            row.update(status="absent", problems=["absent at the base commit"])
            rows.append(row)
            continue
        parsed = json.loads(data)
        provenance = ci.moved_receipt_report(data, repo, blobs=blobs)
        problems = ci.receipt_problems(parsed, head_content)
        payload = ci.receipt_status_payload(rel, parsed, problems, provenance)
        archived = blob(repo, commit, f"{ci.CI_DIR}/{prior}/{Path(rel).name}")
        row.update(payload)
        row.update({
            "sha256": sha256(data),
            "bytes_are_the_prior_wave_archive_copy": archived == data,
            "receipt_content_tree_sha256": parsed.get("content_tree_sha256"),
            "base_content_tree_sha256": head_content,
            "all_steps_passed": parsed.get("all_steps_passed"),
            "problem_count": len(problems) + len(provenance["problems"]),
        })
        rows.append(row)
    return rows


def base_case(repo: Path = ROOT) -> dict:
    """The wave-19 base CI-layer state, recomputed rather than copied from the report."""
    head = W19_BASE["head"]
    problems = []
    if not has_commit(repo, head):
        problems.append(f"{head} is not a commit of this clone")
        rows = []
    else:
        rows = receipt_rows_at(head, repo)
    moved_or_stale = [r["path"] for r in rows
                      if r.get("stale_content") or r.get("provenance_status") in
                      ("moved_archived_receipt", "pre_archive_receipt")]
    green_current = [r["path"] for r in rows if r.get("status") == "current_green_candidate"]
    return {
        "pin": W19_BASE,
        "commit_present": not problems,
        "slot_rows": rows,
        "reading": {
            "all_three_slot_receipts_present": len(rows) == 3 and all(r["present"] for r in rows),
            "all_three_are_prior_wave_byte_copies": len(rows) == 3 and all(
                r.get("bytes_are_the_prior_wave_archive_copy") is True for r in rows),
            "moved_or_stale_paths": moved_or_stale,
            "current_green_candidate_paths": green_current,
            "ci_layer_holds": len(rows) == 3 and len(green_current) == 3 and not moved_or_stale,
        },
        "interpretation": ("OPEN at the CI layer: the slot bytes are real wave-16 evidence but "
                           "stale/moved for the wave-19 tree; they are not rewritten or counted"),
        "problems": problems,
    }


def dry_run_record() -> tuple[dict | None, list[str]]:
    """The committed real dry-run metadata, checked offline as metadata only.

    The file is evidence that the strict fetch controls accepted the real wave-19 artifacts
    in memory. It is not a receipt, does not contain receipt bytes, and is never counted as
    wave closure. It is not regenerated by `write`, because it is an observation.
    """
    if not DRY_RUN.is_file():
        return None, [f"{DRY_RUN.relative_to(ROOT).as_posix()} is absent"]
    try:
        rec = json.loads(DRY_RUN.read_text())
    except ValueError:
        return None, [f"{DRY_RUN.relative_to(ROOT).as_posix()} is not JSON"]
    bad = []
    result = rec.get("result") or {}
    pin = W19_BASE
    if rec.get("schema") != "malha-ci-receipt-closure-dry-run/1":
        bad.append("the dry-run metadata has the wrong schema")
    for key in ("write", "receipt_bytes_written", "receipt_bytes_committed_here", "closure_evidence"):
        if rec.get(key) is not False:
            bad.append(f"the dry-run metadata does not record {key} false")
    if rec.get("branch") != pin["branch"]:
        bad.append("the dry run was not of the wave-19 integrated branch")
    if result.get("run_id") != pin["hosted_run_id"]:
        bad.append("the dry run does not bind the typed wave-19 hosted run pin")
    if result.get("workflow_path") != ci.WORKFLOW_FILE:
        bad.append("the dry run does not bind the exact hosted workflow path")
    if result.get("local_head") != pin["head"] or result.get("remote_head") != pin["head"]:
        bad.append("the dry run is not bound to the exact wave-19 head on both sides")
    if result.get("exact_head_bound") is not True or result.get("problems") != []:
        bad.append("the dry run does not record an exact validated fetch with zero problems")
    if sorted(result.get("tiers") or {}) != sorted(ci.ACTIONS_RECEIPTS):
        bad.append("the dry run does not cover exactly the extended and full hosted tiers")
    for tier, row in sorted((result.get("tiers") or {}).items()):
        expected = ci.expected_hosted_artifacts(pin["head"])[tier]
        if row.get("artifact") != expected["artifact"]:
            bad.append(f"the {tier} dry-run artifact name is not the exact workflow name")
        if row.get("artifact_zip_digest") != "sha256:" + str(row.get("artifact_zip_sha256")):
            bad.append(f"the {tier} dry-run API digest does not match the downloaded zip hash")
        if row.get("receipt_problems") != []:
            bad.append(f"the {tier} dry-run receipt validation has problems")
    for stored in result.get("stored") or []:
        if stored.get("path") == ci.RECEIPT:
            bad.append("the dry run claims the local receipt slot")
        if not str(stored.get("disposition", "")).startswith("would_"):
            bad.append("a dry-run stored row does not say would_")
    return rec, bad


def ordering() -> list[dict]:
    """Where exact receipts enter the integration/fixed-point execution order."""
    return [
        {"n": 1, "id": "do_not_install_the_integration_green_run_as_closure",
         "actor": "integration",
         "action": "Keep the wave-19 exact-head hosted green run as integration evidence only. Do not copy its artifacts into the wave-17 closure slot outside the fixed point.",
         "why": "a green integration branch is not a wave close; the slot is wave-17's and the fixed-point ledger must bind replacements",
         "refusals": ["manual receipt copies or hash edits are not evidence", "hosted green at an integration head does not close the wave"]},
        {"n": 2, "id": "reconcile_into_the_exact_closure_branch",
         "actor": "integration",
         "action": f"Follow the D260 repair endgame into `{CLOSURE_BRANCH}` without force-pushing, then walk `make closure-fixedpoint-run CLOSURE_WAVE={CLOSURE_WAVE}` without `--push` until the pushed-head entry exists at the exact remote head.",
         "why": "the exact fetch binds the remote branch head to local HEAD, so it can run only at the fixed-point stage where those are the same commit",
         "refusals": ["a diverged or dirty checkout is not exact", "a typed or duplicate pushed-head entry refuses"]},
        {"n": 3, "id": "run_the_local_fresh_receipt_once",
         "actor": "integration (heavyweight; not run by this worker lane)",
         "action": "At the exact clean pushed-head entry, run `make fresh-receipt CI_TIER=full` once. This is the only legitimate writer of `results/ci/validation_receipt.json`; copying either hosted artifact there is fabrication.",
         "why": "the local slot is fresh-clone evidence, while the two hosted slots are GitHub Actions evidence; their runner fields and tiers differ",
         "refusals": ["a dirty tree, a rerun merged into one row, or a red result is not a green local receipt"]},
        {"n": 4, "id": "strict_fetch_the_two_hosted_receipts",
         "actor": "integration",
         "action": f"Run `make ci-fetch CI_BRANCH={CLOSURE_BRANCH}`. The exact-closure fetch validates one successful run at the exact local HEAD, the job/tier/artifact-name pairs, the API zip digests, receipt commits, content hashes and greenness before any slot byte is written.",
         "why": "stale or moved wave-16 bytes may be replaced only by real artifact bytes of the current exact head; current red evidence is never overwritten",
         "refusals": ["mixed runs, wrong artifact names, digest mismatch, wrong commit/tier/content, red or pending jobs, and unparseable zips all write nothing"]},
        {"n": 5, "id": "check_all_three_receipts_before_the_atomic_commit",
         "actor": "integration",
         "action": "Run `make ci-receipt-check-all`; only then let the fixed point render the closing record and commit slot, ledger, outcome and record atomically.",
         "why": "the release-ordering CI layer requires the local receipt and both hosted receipts to be green, current and not moved across a wave boundary",
         "refusals": ["an absent, red, stale or moved receipt fails; a partial commit is not closure evidence"]},
        {"n": 6, "id": "only_then_release_close_and_verify_the_wave_fixed_point",
         "actor": "integration",
         "action": f"Let the fixed point run `make release-close` after the atomic receipt commit, validate/export the exact final head, push the tail only when green, observe hosted CI, then run `make closure-verify CLOSURE_WAVE={CLOSURE_WAVE}` and `make closure-fixedpoint-check CLOSURE_WAVE={CLOSURE_WAVE}`.",
         "why": "release ordering is one layer of wave closure, not the whole fixed point",
         "refusals": ["release-close before the atomic receipt commit refuses", "a red or absent exact-head row bars the tail push and verification"]},
    ]


# ---------------------------------------------------------------- state-machine rehearsal


def initial_state() -> dict:
    return {
        "exact_head_aligned": False,
        "local_receipt": "stale_moved_prior_wave",
        "hosted_run_bound": False,
        "artifacts_validated": False,
        "hosted_receipts": "stale_moved_prior_wave",
        "all_receipts_checked": False,
        "receipts_committed_atomically": False,
        "release_order_ci_holds": False,
        "release_closed": False,
        "fixedpoint_tail_completed": False,
        "verified": False,
    }


def refusal(control: str, text: str) -> dict:
    return {"control": control, "problem": text}


def apply_action(state: dict, action: str, quality: str | None = None) -> tuple[dict, dict | None]:
    """One ordering action. Returns (new state, refusal); a refused action changes nothing."""
    s = copy.deepcopy(state)
    always = {
        "manual_rewrite_receipt": ("no_manual_receipt_rewrites", "a receipt is generated or downloaded bytes, never edited"),
        "copy_hosted_receipt_to_local": ("local_receipt_not_fabricated", "the local receipt is written only by fresh_clone_receipt.py"),
        "overwrite_current_red": ("current_red_evidence_preserved", "current red evidence is preserved, not overwritten"),
        "fetch_with_wrong_commit": ("exact_local_remote_head_binding", "the remote head and receipt commit must be the exact local HEAD"),
        "mix_artifacts_across_runs": ("one_successful_run_both_tiers", "both tiers must come from one successful run"),
        "accept_misnamed_artifact": ("job_tier_artifact_binding", "the artifact name must be the exact artifact of the job that runs the tier"),
        "accept_digest_mismatch": ("artifact_zip_digest_binding", "the API zip digest must equal the downloaded zip bytes"),
        "accept_red_or_stale_receipt": ("receipt_commit_content_green_binding", "the receipt must be green and name the exact commit/content hash"),
    }
    if action in always:
        control, problem = always[action]
        return state, refusal(control, problem)
    if action == "align_exact_head":
        s["exact_head_aligned"] = True
    elif action == "run_local_fresh_receipt":
        if not s["exact_head_aligned"]:
            return state, refusal("exact_local_remote_head_binding", "there is no exact clean pushed-head entry")
        if quality == "copied_hosted_artifact":
            return state, refusal("local_receipt_not_fabricated", "a hosted artifact cannot become the local fresh receipt")
        s["local_receipt"] = quality or "green_current"
    elif action == "bind_one_successful_run":
        if not s["exact_head_aligned"]:
            return state, refusal("exact_local_remote_head_binding", "the branch head is not aligned with local HEAD")
        s["hosted_run_bound"] = True
    elif action == "validate_exact_artifacts":
        if not s["hosted_run_bound"]:
            return state, refusal("one_successful_run_both_tiers", "there is no one successful exact-head run")
        s["artifacts_validated"] = True
    elif action == "fetch_hosted_receipts":
        if not s["artifacts_validated"]:
            return state, refusal("artifact_zip_digest_binding", "the artifacts are not validated")
        if quality == "current_red_slot":
            return state, refusal("current_red_evidence_preserved", "the strict fetch refuses to overwrite current red evidence")
        s["hosted_receipts"] = quality or "green_current"
    elif action == "check_all_receipts":
        missing = []
        if s["local_receipt"] != "green_current":
            missing.append("local")
        if s["hosted_receipts"] != "green_current":
            missing.append("hosted")
        if missing:
            return state, refusal("receipt_commit_content_green_binding",
                                  "not green/current: " + ", ".join(missing))
        s["all_receipts_checked"] = True
    elif action == "commit_receipts_atomically":
        if not s["all_receipts_checked"]:
            return state, refusal("atomic_receipt_commit_before_release_close", "the three receipts are not checked")
        s["receipts_committed_atomically"] = True
    elif action == "release_order_ci_layer":
        if not s["receipts_committed_atomically"]:
            return state, refusal("atomic_receipt_commit_before_release_close", "the receipt set is not committed")
        s["release_order_ci_holds"] = True
    elif action == "release_close":
        if not s["release_order_ci_holds"]:
            return state, refusal("atomic_receipt_commit_before_release_close",
                                  "release-close follows the atomic receipt commit and the CI layer")
        s["release_closed"] = True
    elif action == "complete_fixedpoint_tail":
        if not s["release_closed"]:
            return state, refusal("atomic_receipt_commit_before_release_close", "release closure is not present")
        s["fixedpoint_tail_completed"] = True
    elif action == "verify_wave_closure":
        if not s["fixedpoint_tail_completed"]:
            return state, refusal("hosted_green_not_wave_closure",
                                  "exact hosted receipts are one layer; the fixed-point tail is incomplete")
        s["verified"] = True
    else:
        return state, refusal("unknown_action", f"{action} is not an action of this rehearsal")
    return s, None


VALID_SEQUENCE = [
    ("align_exact_head", None),
    ("run_local_fresh_receipt", "green_current"),
    ("bind_one_successful_run", None),
    ("validate_exact_artifacts", None),
    ("fetch_hosted_receipts", "green_current"),
    ("check_all_receipts", None),
    ("commit_receipts_atomically", None),
    ("release_order_ci_layer", None),
    ("release_close", None),
    ("complete_fixedpoint_tail", None),
    ("verify_wave_closure", None),
]


def play(actions: list[tuple[str, str | None]]) -> tuple[dict, list[dict]]:
    state = initial_state()
    events = []
    for n, (action, quality) in enumerate(actions, 1):
        state, bad = apply_action(state, action, quality)
        events.append({"n": n, "action": action, "quality": quality,
                       "refused": bad is not None, "refusal": bad})
        if bad:
            break
    return state, events


def prefix(n: int) -> list[tuple[str, str | None]]:
    return VALID_SEQUENCE[:n]


def rehearsal() -> dict:
    final, events = play(VALID_SEQUENCE)
    valid_ok = final["verified"] and all(not e["refused"] for e in events)
    probes = [
        {"id": "a_wrong_remote_or_receipt_commit_refuses", "prefix": [], "action": "fetch_with_wrong_commit",
         "control": "exact_local_remote_head_binding"},
        {"id": "artifacts_mixed_across_runs_refuse", "prefix": prefix(1), "action": "mix_artifacts_across_runs",
         "control": "one_successful_run_both_tiers"},
        {"id": "a_misnamed_job_artifact_refuses", "prefix": prefix(3), "action": "accept_misnamed_artifact",
         "control": "job_tier_artifact_binding"},
        {"id": "a_zip_digest_mismatch_refuses", "prefix": prefix(3), "action": "accept_digest_mismatch",
         "control": "artifact_zip_digest_binding"},
        {"id": "a_red_or_stale_extracted_receipt_refuses", "prefix": prefix(3), "action": "accept_red_or_stale_receipt",
         "control": "receipt_commit_content_green_binding"},
        {"id": "manual_receipt_rewrite_refuses", "prefix": [], "action": "manual_rewrite_receipt",
         "control": "no_manual_receipt_rewrites"},
        {"id": "a_hosted_artifact_is_not_the_local_receipt", "prefix": prefix(1), "action": "copy_hosted_receipt_to_local",
         "control": "local_receipt_not_fabricated"},
        {"id": "stale_moved_slots_are_the_only_replacements", "prefix": prefix(4), "action": "fetch_hosted_receipts",
         "quality": "green_current", "expect_success": True, "control": "stale_moved_slots_replaceable"},
        {"id": "current_red_evidence_is_not_overwritten", "prefix": prefix(4), "action": "fetch_hosted_receipts",
         "quality": "current_red_slot", "control": "current_red_evidence_preserved"},
        {"id": "release_close_refuses_before_the_atomic_receipt_commit", "prefix": prefix(6), "action": "release_close",
         "control": "atomic_receipt_commit_before_release_close"},
        {"id": "hosted_green_alone_is_not_wave_closure", "prefix": prefix(5), "action": "verify_wave_closure",
         "control": "hosted_green_not_wave_closure"},
    ]
    rows = []
    for p in probes:
        actions = p["prefix"] + [(p["action"], p.get("quality"))]
        state, events = play(actions)
        last = events[-1]
        if p.get("expect_success"):
            as_expected = not last["refused"] and state["hosted_receipts"] == "green_current"
            control = p["control"]
        else:
            as_expected = last["refused"] and (last["refusal"] or {}).get("control") == p["control"] \
                and not state["verified"]
            control = (last["refusal"] or {}).get("control")
        rows.append({"id": p["id"], "prefix_actions": len(p["prefix"]), "action": p["action"],
                     "expected_control": p["control"], "refused": last["refused"],
                     "control": control, "problem": (last["refusal"] or {}).get("problem"),
                     "as_expected": as_expected})
    exercised = sorted({r["expected_control"] for r in rows if r["as_expected"]})
    return {
        "kind": "state-machine integration execution rehearsal only; no validation run, no receipt write, no network",
        "valid_sequence": {"actions": [a for a, _ in VALID_SEQUENCE], "all_as_expected": valid_ok,
                           "final_state": final},
        "negative_controls": rows,
        "control_coverage": {"required": sorted(CONTROLS), "exercised": exercised,
                             "missing": sorted(set(CONTROLS) - set(exercised))},
        "all_as_expected": valid_ok and all(r["as_expected"] for r in rows)
                         and not (set(CONTROLS) - set(exercised)),
    }


def command_text() -> str:
    return f"""# Exact CI-receipt closure operator commands (design; integration executes)

# These commands belong inside the wave-{CLOSURE_WAVE[1:]} fixed point, not on a worker or
# integration branch as a shortcut. This worker lane ran none of the heavyweight or
# mutating commands and installed no receipt.

# 1. Reconcile into the exact closure branch and walk without push permission.
git fetch origin refs/heads/{CLOSURE_BRANCH}:refs/remotes/origin/{CLOSURE_BRANCH}
git switch {CLOSURE_BRANCH}
git status --porcelain --untracked-files=all   # must be empty before the walk
make closure-fixedpoint-run CLOSURE_WAVE={CLOSURE_WAVE} CLOSURE_SESSION=w{CLOSURE_WAVE[1:]}-endgame

# 2. Push only at the fixed point's own `pushed` and `entry_pushed` blocks.
git push origin HEAD:refs/heads/{CLOSURE_BRANCH}   # only at the `pushed` block
make closure-fixedpoint-run CLOSURE_WAVE={CLOSURE_WAVE} CLOSURE_SESSION=w{CLOSURE_WAVE[1:]}-endgame
git push origin HEAD:refs/heads/{CLOSURE_BRANCH}   # only at the `entry_pushed` block

# 3. At the exact clean pushed-head entry, write the local receipt once. Heavyweight;
#    integration runs it, this worker lane did not.
make fresh-receipt CI_TIER=full

# 4. Fetch the two hosted receipts under the exact closure binding. This is transactional:
#    wrong head, mixed runs, wrong job/artifact names, digest mismatch, red/pending jobs,
#    or a wrong receipt commit/tier/content hash writes nothing.
make ci-fetch CI_BRANCH={CLOSURE_BRANCH}
make ci-receipt-check-all

# 5. Let the fixed point, not a person, render and atomically commit the closing pieces.
make closure-fixedpoint-run CLOSURE_WAVE={CLOSURE_WAVE} CLOSURE_SESSION=w{CLOSURE_WAVE[1:]}-endgame

# 6. Only after the atomic receipt commit and release-close, validate/export the exact tail;
#    push it only when green, then observe hosted CI and verify the fixed point.
make final-head-tests-run
make final-head-export OUT=/tmp/{CLOSURE_WAVE}-final-head-rows.json
make final-head-carry-out BUNDLE=/tmp/{CLOSURE_WAVE}-final-head-rows.json
git push origin HEAD:refs/heads/{CLOSURE_BRANCH}   # only after the exact-head row is green
make final-head-tests-observe
make closure-verify CLOSURE_WAVE={CLOSURE_WAVE}
make closure-fixedpoint-check CLOSURE_WAVE={CLOSURE_WAVE}
"""


def build() -> dict:
    base = base_case()
    rehearsed = rehearsal()
    dry, dry_bad = dry_run_record()
    problems = list(base["problems"]) + list(dry_bad)
    if not base["reading"]["all_three_are_prior_wave_byte_copies"]:
        problems.append("the wave-19 base slot receipts are not all byte copies of the wave-16 archive")
    if base["reading"]["ci_layer_holds"]:
        problems.append("the wave-19 base CI layer unexpectedly holds; the open-state premise is false")
    if not rehearsed["all_as_expected"]:
        problems.append("the integration execution rehearsal does not come out as expected")
    dry_summary = None
    if dry is not None:
        result = dry.get("result") or {}
        dry_summary = {
            "path": DRY_RUN.relative_to(ROOT).as_posix(),
            "observed_at_utc": dry.get("observed_at_utc"),
            "run_id": result.get("run_id"),
            "exact_head_bound": result.get("exact_head_bound"),
            "write": dry.get("write"),
            "receipt_bytes_written": dry.get("receipt_bytes_written"),
            "closure_evidence": dry.get("closure_evidence"),
            "receipt_sha256_by_tier": {tier: row.get("receipt_sha256")
                                      for tier, row in sorted((result.get("tiers") or {}).items())},
            "artifact_zip_digest_by_tier": {tier: row.get("artifact_zip_digest")
                                            for tier, row in sorted((result.get("tiers") or {}).items())},
            "slot_dispositions": result.get("stored") or [],
        }
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "depends_on_head": False,
        "what": "exact current-head CI receipt fetch/ordering machinery and an integration execution rehearsal; not a close and not validation evidence",
        "wave19_base_case": base,
        "real_exact_fetch_dry_run": dry_summary,
        "exact_fetch_contract": {
            "production_command": "make ci-fetch CI_BRANCH=<closure-branch>",
            "binding": sorted(CONTROLS[:9]),
            "transactional": True,
            "constructs_or_repairs_receipt_json": False,
            "writes_local_receipt": False,
            "overwrites_current_red_evidence": False,
            "legacy_observational_fetch_still_available_as": "scripts/ci_validate.py observe --fetch-receipt without --exact-closure",
        },
        "integration_order": ordering(),
        "rehearsal": rehearsed,
        "non_claims": [
            "no receipt was run, installed, edited, fabricated or committed by this lane",
            "the real fetch rehearsal downloaded artifact bytes in memory and wrote validation metadata only; it installed no slot byte",
            "no hosted artifact was downloaded by the offline artifact builder or state-machine rehearsal",
            "the wave-19 green integration run is not counted as wave-17 closure evidence",
            "the wave-16 slot bytes remain visible as stale/moved evidence rather than being rewritten",
            "no ledger row, closing record, outcome or release closure is written by this lane",
            "the rehearsal is a model of ordering controls; the real gates remain authoritative",
        ],
        "problems": problems,
    }


def render(rec: dict) -> str:
    base = rec["wave19_base_case"]
    lines = [
        f"# Exact CI-receipt closure machinery and rehearsal ({DECISION})",
        "",
        ("Generated by `results/ci/ci_receipt_closure.py`. This is not a close, not a "
         "validation receipt and not permission to push. Integration executes the real "
         "fixed point. Nothing here rewrites a receipt, ledger row, closing record or archive."),
        "",
        "## Wave-19 base case recomputed from git",
        "",
        f"- branch `{base['pin']['branch']}`, head `{base['pin']['head']}`",
        f"- hosted integration run `{base['pin']['hosted_run_id']}` is a typed verifier-report pin here, integration evidence only and not wave closure",
        f"- reading: **{base['interpretation']}**",
        "",
        "| slot file | status | run commit | prior-wave byte copy | stale content | stored sources |",
        "|---|---|---:|---:|---:|---|",
    ]
    for r in base["slot_rows"]:
        lines.append(f"| `{r['path']}` | `{r.get('status')}` | `{str(r.get('run_commit'))[:12]}` | "
                     f"{r.get('bytes_are_the_prior_wave_archive_copy')} | {r.get('stale_content')} | "
                     f"{len(r.get('stored_sources') or [])} |")
    lines += [
        "",
        ("The correct result at that base is refusal: all three files are green wave-16 receipts "
         "but stale/moved for the wave-19 tree. They are not evidence of the open wave and are not "
         "manually repaired. The exact hosted green run of the integration branch is likewise not "
         "wave-17 closure evidence."),
        "",
    ]
    dry = rec.get("real_exact_fetch_dry_run")
    if dry is not None:
        lines += [
            "## Real exact-fetch dry run (metadata, not a receipt)",
            "",
            (f"`{dry['path']}` records a live dry run at {dry['observed_at_utc']}: run "
             f"`{dry['run_id']}`, exact-head bound **{dry['exact_head_bound']}**, write "
             f"**{dry['write']}**, receipt bytes written **{dry['receipt_bytes_written']}**, "
             f"closure evidence **{dry['closure_evidence']}**."),
            "",
            "| tier | extracted receipt SHA-256 | artifact zip digest | disposition |",
            "|---|---|---|---|",
        ]
        for tier, digest in sorted(dry["artifact_zip_digest_by_tier"].items()):
            disp = next((x["disposition"] for x in dry["slot_dispositions"]
                         if x["artifact"].startswith("validation-receipt-full-") == (tier == "full")), None)
            lines.append(f"| {tier} | `{dry['receipt_sha256_by_tier'][tier]}` | `{digest}` | `{disp}` |")
        lines += [
            "",
            ("The artifacts were downloaded and validated in memory only. This observation does "
             "not install them, does not write the local receipt, and does not count as wave closure."),
            "",
        ]
    lines += [
        "## Exact fetch contract now wired into `make ci-fetch`",
        "",
        "- one completed successful run of `.github/workflows/repro.yml` at the exact local HEAD supplies both tiers;",
        "- `fresh-clone` is the extended tier and `fresh-clone-tex` is the full tier;",
        "- artifact names must be the workflow's exact commit-suffixed names;",
        "- each API artifact zip digest must equal the downloaded zip bytes;",
        ("- each extracted receipt must be unmodified artifact bytes and must be green, clean, "
         "for the exact commit and for the exact content hash;"),
        "- every download and validation succeeds before any slot byte is written;",
        ("- only absent, stale or moved slot bytes are replaced; current red or unparseable "
         "evidence is preserved; and"),
        "- no hosted artifact ever writes `results/ci/validation_receipt.json`.",
        "",
        "## Required integration order",
        "",
    ]
    for st in rec["integration_order"]:
        lines += [f"{st['n']}. **{st['id']}** ({st['actor']}) — {st['action']}",
                  f"   - why: {st['why']}",
                  f"   - refusals: {'; '.join(st['refusals'])}",
                  ""]
    reh = rec["rehearsal"]
    lines += [
        "## Rehearsal",
        "",
        reh["kind"] + ".",
        "",
        f"Valid sequence completes the model close: **{reh['valid_sequence']['all_as_expected']}**.",
        "",
        "| control probe | control exercised | as expected |",
        "|---|---|---:|",
    ]
    for row in reh["negative_controls"]:
        lines.append(f"| {row['id']} | `{row['expected_control']}` | {row['as_expected']} |")
    lines += [
        "",
        "Uncovered controls: " + (", ".join(reh["control_coverage"]["missing"]) or "none"),
        "",
        "## Non-claims",
        "",
    ]
    lines += [f"- {x}." for x in rec["non_claims"]]
    if rec["problems"]:
        lines += ["", "## Problems", ""] + [f"- {x}" for x in rec["problems"]]
    return "\n".join(lines) + "\n"


def paths() -> tuple[Path, Path, Path]:
    return OUT / "CI_RECEIPT_CLOSURE.json", OUT / "README.md", OUT / "OPERATOR_COMMANDS.md"


def outputs() -> dict[Path, str]:
    rec = build()
    j, md, cmds = paths()
    return {j: dumps(rec), md: render(rec), cmds: command_text()}


def write(out=print) -> int:
    files = outputs()
    rec = json.loads(files[paths()[0]])
    if rec["problems"]:
        for p in rec["problems"]:
            out(f"ci receipt closure: REFUSED ({p})")
        out("ci receipt closure: nothing was written")
        return REFUSED
    for p, text in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        out(f"wrote {p.relative_to(ROOT).as_posix()}")
    return OK


def check(out=print) -> int:
    files = outputs()
    rec = json.loads(files[paths()[0]])
    bad = list(rec["problems"])
    for p, text in files.items():
        if not p.is_file():
            bad.append(f"{p.relative_to(ROOT).as_posix()} is absent")
        elif p.read_text() != text:
            bad.append(f"{p.relative_to(ROOT).as_posix()} is not what the script writes now")
    for b in bad:
        out(f"ci receipt closure: {b}")
    if not bad:
        out("ci receipt closure: ok (ordering artifact current; exact-fetch rehearsal controls hold; no receipt or close claimed)")
    return OPEN if bad else OK


def plan(out=print) -> int:
    rec = build()
    out(render(rec))
    return OPEN if rec["problems"] else OK


def fetch_dry_run(branch: str, out=print, out_path: str | None = None) -> int:
    """Validate the strict exact hosted fetch against the live remote without writing.

    This is an integration rehearsal aid, not part of `check`: it needs GITHUB_TOKEN/GH_TOKEN
    and network access. It writes no receipt. With `--out` it writes a small observation of
    the validation itself (run/artifact identifiers, digests and dispositions), never the
    receipt bytes and never as a receipt.
    """
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        out("ci receipt closure fetch dry run: BLOCKED (no GITHUB_TOKEN/GH_TOKEN; nothing queried)")
        return BLOCKED
    observed_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    obs = ci.observe(token, [branch], observed_at)
    if not obs.get("observed"):
        out(f"ci receipt closure fetch dry run: BLOCKED ({obs.get('reason')})")
        return BLOCKED
    local_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout.strip()
    msg, result = ci.strict_fetch_actions_receipt(obs, token, ROOT, local_head=local_head,
                                                  write=False)
    out("ci receipt closure fetch dry run: " + msg)
    out("CI_RECEIPT_CLOSURE_FETCH_DRY_RUN " + json.dumps(result, sort_keys=True))
    if out_path:
        record = {
            "schema": "malha-ci-receipt-closure-dry-run/1",
            "decision": DECISION,
            "what": "a network dry run of the exact closure fetch; validation metadata only, not a receipt",
            "observed_at_utc": observed_at,
            "branch": branch,
            "write": False,
            "receipt_bytes_written": False,
            "receipt_bytes_committed_here": False,
            "closure_evidence": False,
            "result": result,
            "boundary": ("the artifacts were downloaded and validated in memory; no slot byte, local "
                         "receipt, closing record or ledger row was written, and this observation is "
                         "not wave-closure evidence"),
        }
        path = ROOT / out_path
        ci.write_bytes_atomic(path, dumps(record).encode())
        out(f"ci receipt closure fetch dry run: wrote validation metadata {out_path}")
    return OK if not result["problems"] else OPEN


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("plan", "write", "check", "fetch-dry-run"))
    ap.add_argument("--branch", default=CLOSURE_BRANCH)
    ap.add_argument("--out", default=None,
                    help="fetch-dry-run only: write validation metadata here (never receipt bytes)")
    a = ap.parse_args(argv)
    if a.cmd == "write":
        return write()
    if a.cmd == "check":
        return check()
    if a.cmd == "fetch-dry-run":
        return fetch_dry_run(a.branch, out_path=a.out)
    return plan()


if __name__ == "__main__":
    sys.exit(main())
