"""The safe endgame order for closing a wave whose first pushed head is red, rehearsed (D244).

    uv run python results/ci/closure_endgame.py plan --wave w17       # print the ordering; writes nothing
    uv run python results/ci/closure_endgame.py write --wave w17      # write results/ci/closure_endgame/w17/
    uv run python results/ci/closure_endgame.py check --wave w17      # the committed files are what this writes

This is an ordering design and a machine-checked rehearsal, not a closing run and not a
validation receipt. The wave-17 verifier found the open state this starts from: the
ledger ends at `pushed_head_entry`, no closing record exists, the slot still holds the
archived wave-16 receipts, and the fixed-point, slot-transition, evidence-atomicity and
release-closure gates correctly refuse. The exact hosted run of that pushed head was red.

The endgame is safe only if the red attempt is disclosed before the close, the source is
repaired before a new walk, the archived receipts are replaced by receipts of the new
contents rather than read as evidence, and the tail is not pushed until the whole suite
has been run on the exact candidate head. The fixed-point script already enforces much
of the ledger and receipt discipline. What this file adds is the order around it, with
the two manual push points made explicit so `--push` is not used blindly and the tail is
withheld until exact-head validation is green.

The rehearsal below is a state-machine rehearsal of the ordering controls. It exercises
the valid order and the wrong orders that must refuse. It runs no test suite, downloads
no artifact, writes no receipt and closes nothing. The integration remains the executor
of the real close. The typed pin is the verifier-reported red hosted run of the first
pushed head; it is an allegation to be discharged by `run_attempts.py fetch`, which stores
the API observation and artifact bytes once and never replaces them.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str):
    key = f"_malha_closure_endgame_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


fx = _load("closure_fixedpoint")
ra = _load("run_attempts")
rb, ro, ci, fc = fx.rb, fx.ro, fx.ci, fx.fc

SCHEMA = "malha-closure-endgame/1"
DECISION = "D244"
OUT = HERE / "closure_endgame"
OK, OPEN, REFUSED = 0, 1, 2

# wave -> the red open state this endgame is designed from. The commit and run id are
# identifiers reported by the wave-17 independent verifier; every fact derived from the
# commit is recomputed from git below, and the run id is evidence only once the API
# observation and artifacts are stored by results/ci/run_attempts.py.
RED_OPEN = {
    "w17": {
        "branch": "hillclimb/w17-integrated-malha",
        "red_open_head": "f1caac4fde598019c4f8f1ccfe5b17b289c3f495",
        "pushed_head_entry": "e44338c7d63ab3253dd8aafa3130e16eafca61b7",
        "red_run_id": 47609288235,
        "prior_slot_wave": "w16",
    }
}

CONTROLS = (
    "red_run_disclosure_before_verification",
    "red_run_disclosure_append_only",
    "ledger_append_only",
    "no_manual_receipt_rewrites",
    "failed_receipt_evidence_preserved",
    "exact_branch_and_nonforce_push",
    "source_changes_reopen_walk",
    "archived_slot_receipts_not_evidence",
    "receipt_replacement_after_entry",
    "hosted_red_run_not_counted",
    "atomic_receipt_commit_before_release_close",
    "exact_head_green_before_tail_push",
    "exact_head_row_exported_before_tail_push",
    "hosted_exact_head_green_before_verification",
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


def rows_from(raw: bytes | None) -> tuple[list[dict], str | None]:
    if raw is None:
        return [], "absent"
    rows = []
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            return [], "a row is not JSON"
        if not isinstance(row, dict):
            return [], "a row is not an object"
        rows.append(row)
    return rows, None


def receipt_info(repo: Path, start: str, rel: str, prior_wave: str) -> dict:
    data = blob(repo, start, rel)
    out = {"path": rel, "present": data is not None}
    if data is None:
        return out
    out["sha256"] = sha256(data)
    try:
        obj = json.loads(data)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        for key in ("commit", "content_tree_sha256", "all_steps_passed"):
            if key in obj:
                out[key] = obj.get(key)
    archived = blob(repo, start, f"{ci.CI_DIR}/{prior_wave}/{Path(rel).name}")
    out["bytes_are_the_prior_wave_archive_copy"] = archived == data
    return out


def inspect_start(wave: str, repo: Path = ROOT) -> dict:
    """The verifier-reported red open state, recomputed from git objects of its commit."""
    pin = RED_OPEN[wave]
    start = pin["red_open_head"]
    problems = []
    if not has_commit(repo, start):
        return {"commit": start, "problems": [f"{start} is not a commit of this clone"]}
    content = ro.content_digest(start, repo)
    ledger_rel = fx.ledger_path(wave)
    rows, parse_problem = rows_from(blob(repo, start, ledger_rel))
    last = rows[-1] if rows else {}
    entry = last.get("entry") if last.get("event") == "pushed_head_entry" else None
    closing_rel = f"{ci.CI_DIR}/{wave.upper()}_CLOSING.md"
    outcome_rel = fx.outcome_path(wave)
    closing_present = blob(repo, start, closing_rel) is not None
    outcome_present = blob(repo, start, outcome_rel) is not None
    receipts = [receipt_info(repo, start, rel, pin["prior_slot_wave"]) for rel in ci.RECEIPTS]
    other_slot = [receipt_info(repo, start, rel, pin["prior_slot_wave"])
                  for rel in (ci.OBSERVATION, fc.RECORD)]
    run_commits = sorted({str(r.get("commit")) for r in receipts if r.get("commit")})
    closure_raw = blob(repo, start, ro.CLOSURE)
    closure = None
    if closure_raw is not None:
        try:
            closure = json.loads(closure_raw)
        except ValueError:
            closure = None
    validated = ro.validated_digest(start, repo)
    release_closure_stale = closure is not None and closure.get("validated_tree_sha256") != validated
    red_attempt_store = f"{ci.CI_DIR}/{ra.STORE}/{wave}/{ra.OBS}"
    red_disclosure_present_at_start = blob(repo, start, red_attempt_store) is not None

    if parse_problem or not rows:
        problems.append(f"{ledger_rel} at the red open head is absent or unreadable")
    elif last.get("event") != "pushed_head_entry":
        problems.append(f"the last ledger row is `{last.get('event')}`, not `pushed_head_entry`")
    if entry != pin["pushed_head_entry"]:
        problems.append(f"the pushed-head entry is {entry}, not {pin['pushed_head_entry']}")
    if closing_present:
        problems.append(f"{closing_rel} exists at the red open head")
    if outcome_present:
        problems.append(f"{outcome_rel} exists at the red open head")
    if len(run_commits) != 1:
        problems.append("the three slot receipts do not name one run commit")
    elif run_commits[0] == start:
        problems.append("the slot receipts already name the red open head, contrary to the open state")
    for r in receipts + other_slot:
        if not r.get("present"):
            problems.append(f"{r['path']} is absent from the slot at the red open head")
        elif not r.get("bytes_are_the_prior_wave_archive_copy"):
            problems.append(f"{r['path']} is not the byte copy archived for {pin['prior_slot_wave']}")
    if closure is None:
        problems.append(f"{ro.CLOSURE} is absent or unreadable at the red open head")
    elif not release_closure_stale:
        problems.append(f"{ro.CLOSURE} still validates the red open head, so the open-state premise is false")
    if red_disclosure_present_at_start:
        problems.append("the red hosted attempt was already stored at the red open head")

    return {
        "commit": start,
        "branch": pin["branch"],
        "content_tree_sha256": content,
        "validated_tree_sha256": validated,
        "ledger": {"path": ledger_rel, "rows": len(rows), "last_event": last.get("event"),
                   "walk": last.get("walk"), "pushed_head_entry": entry,
                   "entry_content_tree_sha256": last.get("content_tree_sha256")},
        "closing_record_present": closing_present,
        "closing_outcome_present": outcome_present,
        "slot_receipts": receipts,
        "other_slot_files": other_slot,
        "slot_run_commits": run_commits,
        "release_closure": {"path": ro.CLOSURE, "present": closure is not None,
                            "validated_tree_sha256": None if closure is None else closure.get("validated_tree_sha256"),
                            "stale_for_the_red_open_head": release_closure_stale},
        "red_hosted_run": {"run_id": pin["red_run_id"], "commit": start,
                           "pin_is_typed_until_fetched": True,
                           "stored_observation": red_attempt_store,
                           "stored_at_the_red_open_head": red_disclosure_present_at_start},
        "expected_refusals": [
            "closure-fixedpoint-check: the ledger is not closed, no outcome/release closure of this wave holds, and the exact branch/ref must be inspected",
            "slot-transition-gate: the slot still holds archived wave-16 receipt bytes",
            "evidence-atomicity-gate: the ledger has no receipts_closed row binding the evidence",
            "release-closure-check: the committed release closure is for earlier contents",
        ],
        "problems": problems,
    }


def ordering(wave: str) -> list[dict]:
    pin = RED_OPEN[wave]
    branch = pin["branch"]
    return [
        {"n": 1, "id": "disclose_the_red_attempt",
         "action": f"Store every attempt of hosted run {pin['red_run_id']} once with `make run-attempts RUN_ATTEMPTS_WAVE={wave}`, commit only `results/ci/run_attempts/{wave}/`, and run `make run-attempts-check`.",
         "why": "the red pushed-head run is disclosed as red evidence before any green close is attempted; a pending run would block, not fail, the walk",
         "may_write": [f"results/ci/run_attempts/{wave}/"],
         "refusals": ["an existing observation is never replaced", "an attempt, job, artifact or receipt of another commit or branch refuses the store"]},
        {"n": 2, "id": "finish_source_repairs",
         "action": "Merge and commit every repair of the red logical failures before opening the endgame walk. After this point a source edit reopens the walk.",
         "why": "the red head is not patched by editing receipts or the ledger",
         "may_write": ["source paths, by the repair lanes and integration merges"],
         "refusals": ["a receipt or ledger edit is not a repair"]},
        {"n": 3, "id": "clean_exact_checkout",
         "action": f"Check out `{branch}` exactly, fetch the ref, remove or commit every unrelated change, clear stashes and take the fixed-point lease in one integrator session.",
         "why": "the fixed point is exact about local branch, origin ref, ancestry and a single integrator",
         "may_write": [],
         "refusals": ["a diverged origin is never force-pushed", "a stash or another lease holder stops the call"]},
        {"n": 4, "id": "open_the_new_walk_without_push_permission",
         "action": f"Run `make closure-fixedpoint-run CLOSURE_WAVE={wave} CLOSURE_SESSION=<session>` without `CLOSURE_FLAGS=--push`. Let it open the next walk and rebuild index, preflight, cross-gzip and offline-proof layers.",
         "why": "withholding push permission is what creates the two deliberate manual review points",
         "may_write": ["release/", "paper/arxiv/", "results/release/", "docs/HF_CROSS_GZIP.md", "docs/HF_OFFLINE_PROOF.md", f"results/ci/walks/{wave}.jsonl"],
         "refusals": ["a failed layer command is a step_failed row; its evidence is kept and the walk is not continued"]},
        {"n": 5, "id": "push_the_rebuilt_contents_once",
         "action": f"When the fixed point blocks at `pushed`, inspect HEAD and run exactly `git push origin HEAD:refs/heads/{branch}`; rerun the same fixed-point command without `--push`.",
         "why": "the hosted jobs must see the repaired contents, but no later tail is pushed in this operation",
         "may_write": [],
         "refusals": ["never force-push", "never push a dirty or diverged tree"]},
        {"n": 6, "id": "enter_and_push_the_new_pushed_head",
         "action": "Let the fixed point derive and commit the new pushed-head entry. When it blocks at `entry_pushed`, inspect that commit and push exactly HEAD once, then rerun without `--push`.",
         "why": "the hosted jobs are red on a head without the entry; the entry is derived, never typed",
         "may_write": ["results/ci/closing_record.py", f"results/ci/walks/{wave}.jsonl"],
         "refusals": ["a duplicate entry, an entry of other contents, or an entry already entered refuses"]},
        {"n": 7, "id": "replace_the_local_receipt",
         "action": "Let the fixed point run `make fresh-receipt CI_TIER=full`. This overwrites the archived wave-16 slot copy only after the archive comparison has been made and only for the new contents.",
         "why": "the old slot bytes are moved evidence, never wave-17 evidence",
         "may_write": ["results/ci/validation_receipt.json", "results/ci/fresh_clone_run.json"],
         "refusals": ["if the command fails, the failed bytes are copied under the walk as failed evidence; they are not committed as the slot receipt and are not hidden"]},
        {"n": 8, "id": "replace_the_hosted_receipts",
         "action": f"Let the fixed point run `make ci-fetch CI_BRANCH={branch}`. A pending hosted run is blocked; a completed red run is a step_failed row, never a receipt.",
         "why": "the hosted artifacts must be of a successful run at the exact branch head the observation read",
         "may_write": ["results/ci/github_actions_receipt.json", "results/ci/github_actions_full_receipt.json", "results/ci/github_observation.json"],
         "refusals": ["artifacts of a red or pending run do not count", "a receipt of another commit or contents refuses"]},
        {"n": 9, "id": "render_record_outcome_and_atomic_receipt_commit",
         "action": "Let the fixed point render the closing record, append `receipts_closed`, render the outcome, and commit the slot, ledger, outcome and closing record together.",
         "why": "the pieces name each other by bytes; committing them separately would present partial evidence as a close",
         "may_write": ["results/ci/"],
         "refusals": ["a verdict other than yes is left uncommitted", "a receipt byte that moved after the ledger row refuses the outcome"]},
        {"n": 10, "id": "release_close_after_the_receipt_commit",
         "action": "Let the fixed point run `make release-close` only after the receipt commit exists, then commit the closure record.",
         "why": "the release closure names the receipt/outcome/ledger bytes by hash",
         "may_write": ["results/ci/RELEASE_CLOSURE.json", "results/ci/RELEASE_CLOSURE.md"],
         "refusals": ["a head whose layers do not hold is not closed"]},
        {"n": 11, "id": "exact_head_validation_before_tail_push",
         "action": "When `tail_pushed` is the only open fixed-point step, do not push yet. Run `make final-head-tests-run` once on the exact clean candidate HEAD. Export the row with `make final-head-export OUT=<file>` and carry it out locally with `make final-head-carry-out BUNDLE=<file>`. If the row is red, stop: do not push the tail, keep the exported row, and repair source instead.",
         "why": "receipts of an ancestor do not run the suite against closing writes under results/ci/; exact-head validation must happen before the candidate becomes the pushed final head",
         "may_write": ["files in the git directory only"],
         "refusals": ["a dirty tree refuses the run", "a red exact-head row bars the tail push", "a missing row is not a green row"]},
        {"n": 12, "id": "push_the_tail_once",
         "action": f"Only after the exact-head row is green, push exactly `git push origin HEAD:refs/heads/{branch}` and rerun the fixed point without `--push`.",
         "why": "the fixed point is not a fact until origin holds HEAD itself",
         "may_write": [],
         "refusals": ["never force-push", "do not push before step 11 is green"]},
        {"n": 13, "id": "observe_the_hosted_exact_head",
         "action": "After hosted CI at the pushed final head completes, run `make final-head-tests-observe`. A red hosted observation stops the close and is disclosed; it is not overwritten by the local green row.",
         "why": "local and hosted exact-head evidence are separate rows, and a later red row is never hidden",
         "may_write": ["files in the git directory only"],
         "refusals": ["a hosted run of another commit, a pending run or a red last full row refuses the gate"]},
        {"n": 14, "id": "verify_the_closed_fixed_point",
         "action": f"Run `make closure-verify CLOSURE_WAVE={wave}` and `make closure-fixedpoint-check CLOSURE_WAVE={wave}`; then preserve the exact run/attempt evidence for the hand-over.",
         "why": "these are the gates that decide closure; this design does not decide it",
         "may_write": [],
         "refusals": ["any open fixed-point step, stale slot byte, non-closing write after a run commit, or red exact-head row fails the close"]},
    ]


# ---------------------------------------------------------------- state-machine rehearsal

def initial_state() -> dict:
    return {
        "red_disclosure_stored": False,
        "source_final": False,
        "walk_open": False,
        "layers_rebuilt": False,
        "contents_pushed": False,
        "entry_written": False,
        "entry_pushed": False,
        "local_receipt": "archived_prior_wave",
        "hosted_receipts": "archived_prior_wave",
        "closing_record": False,
        "outcome_ledger": False,
        "receipts_committed": False,
        "release_closed": False,
        "exact_head_row": None,
        "exact_head_exported": False,
        "tail_pushed": False,
        "hosted_exact_head": None,
        "verified": False,
    }


def refusal(control: str, text: str) -> dict:
    return {"control": control, "problem": text}


def apply_action(state: dict, action: str, quality: str | None = None) -> tuple[dict, dict | None]:
    """One ordering action. Returns (new state, refusal); a refused action changes nothing."""
    s = copy.deepcopy(state)
    always = {
        "rewrite_ledger_row": ("ledger_append_only", "ledger rows are append-only evidence"),
        "manual_rewrite_receipt": ("no_manual_receipt_rewrites", "a receipt is generated evidence, never edited"),
        "discard_failed_receipt_copy": ("failed_receipt_evidence_preserved", "failed evidence stays as the failed command left it"),
        "force_push": ("exact_branch_and_nonforce_push", "the exact branch ref is pushed without force only"),
        "count_archived_slot_receipt": ("archived_slot_receipts_not_evidence", "archived prior-wave slot bytes are moved evidence"),
        "count_hosted_red_as_evidence": ("hosted_red_run_not_counted", "a completed red hosted run is failure evidence, not a receipt"),
        "continue_old_walk_after_source_edit": ("source_changes_reopen_walk", "a source change opens the next walk"),
    }
    if action in always:
        control, problem = always[action]
        return state, refusal(control, problem)
    if action == "verify_closure" and not s["red_disclosure_stored"]:
        return state, refusal("red_run_disclosure_before_verification",
                              "the red first pushed-head run is not stored")
    if action == "store_red_disclosure":
        if s["red_disclosure_stored"]:
            return state, refusal("red_run_disclosure_append_only", "the stored red-run observation is not replaced")
        s["red_disclosure_stored"] = True
    elif action == "finish_source_repairs":
        s["source_final"] = True
    elif action == "open_new_walk":
        if not s["source_final"]:
            return state, refusal("source_changes_reopen_walk", "there is no final repaired source to open a walk over")
        s["walk_open"] = True
    elif action == "rebuild_release_layers":
        if not s["walk_open"]:
            return state, refusal("source_changes_reopen_walk", "release layers are rebuilt inside the open walk")
        s["layers_rebuilt"] = True
    elif action == "push_contents":
        if not s["layers_rebuilt"]:
            return state, refusal("exact_branch_and_nonforce_push", "the rebuilt layer commits are not present to push")
        s["contents_pushed"] = True
    elif action == "write_pushed_head_entry":
        if not s["contents_pushed"]:
            return state, refusal("receipt_replacement_after_entry", "there is no pushed repaired head to enter")
        s["entry_written"] = True
    elif action == "push_entry":
        if not s["entry_written"]:
            return state, refusal("exact_branch_and_nonforce_push", "the entry commit does not exist")
        s["entry_pushed"] = True
    elif action == "replace_local_receipt":
        if not s["entry_pushed"]:
            return state, refusal("receipt_replacement_after_entry",
                                  "the archived slot may not be replaced before the new pushed-head entry is pushed")
        if quality == "archived_prior_wave":
            return state, refusal("archived_slot_receipts_not_evidence",
                                  "the replacement still has the archived prior-wave bytes")
        s["local_receipt"] = quality or "green_current"
    elif action == "fetch_hosted_receipts":
        if s["local_receipt"] != "green_current":
            return state, refusal("receipt_replacement_after_entry", "the local receipt is not green current evidence")
        s["hosted_receipts"] = quality or "green_current"
    elif action == "write_closing_record":
        if s["local_receipt"] != "green_current" or s["hosted_receipts"] != "green_current":
            return state, refusal("archived_slot_receipts_not_evidence",
                                  "the closing record would be rendered from stale or red receipts")
        s["closing_record"] = True
    elif action == "write_outcome_ledger":
        if not s["closing_record"]:
            return state, refusal("ledger_append_only", "there is no yes closing record for the ledger row to name")
        s["outcome_ledger"] = True
    elif action == "commit_receipts_atomically":
        if not s["outcome_ledger"]:
            return state, refusal("atomic_receipt_commit_before_release_close",
                                  "the outcome and ledger row do not exist")
        s["receipts_committed"] = True
    elif action == "release_close":
        if not s["receipts_committed"]:
            return state, refusal("atomic_receipt_commit_before_release_close",
                                  "release-close names the committed receipt set by hash and cannot precede that commit")
        s["release_closed"] = True
    elif action == "run_exact_head":
        if not s["release_closed"] or s["tail_pushed"]:
            return state, refusal("exact_head_green_before_tail_push",
                                  "the exact-head suite belongs after release-close and before the tail push")
        s["exact_head_row"] = quality or "green"
    elif action == "export_exact_head_row":
        if s["exact_head_row"] is None:
            return state, refusal("exact_head_row_exported_before_tail_push", "there is no exact-head row to export")
        s["exact_head_exported"] = True
    elif action == "push_tail":
        if s["exact_head_row"] != "green":
            return state, refusal("exact_head_green_before_tail_push",
                                  "the last exact-head row is absent or red")
        if not s["exact_head_exported"]:
            return state, refusal("exact_head_row_exported_before_tail_push",
                                  "the exact-head row is not exported before the only copy can be left behind")
        s["tail_pushed"] = True
    elif action == "observe_hosted_head":
        if not s["tail_pushed"]:
            return state, refusal("exact_branch_and_nonforce_push", "there is no pushed final head to observe")
        s["hosted_exact_head"] = quality or "green"
    elif action == "verify_closure":
        missing = []
        if not s["receipts_committed"] or not s["release_closed"]:
            missing.append("the receipt commit and release closure are incomplete")
        if not s["tail_pushed"]:
            missing.append("origin does not hold the final head")
        if s["exact_head_row"] != "green":
            missing.append("the exact-head local row is not green")
        if s["hosted_exact_head"] != "green":
            return state, refusal("hosted_exact_head_green_before_verification",
                                  "the hosted exact-head observation is absent or red")
        if missing:
            return state, refusal("atomic_receipt_commit_before_release_close", "; ".join(missing))
        s["verified"] = True
    elif action == "replace_red_disclosure":
        if s["red_disclosure_stored"]:
            return state, refusal("red_run_disclosure_append_only", "the stored red-run observation is not replaced")
    else:
        return state, refusal("unknown_action", f"{action} is not an action of the endgame")
    return s, None


VALID_SEQUENCE = [
    ("store_red_disclosure", None),
    ("finish_source_repairs", None),
    ("open_new_walk", None),
    ("rebuild_release_layers", None),
    ("push_contents", None),
    ("write_pushed_head_entry", None),
    ("push_entry", None),
    ("replace_local_receipt", "green_current"),
    ("fetch_hosted_receipts", "green_current"),
    ("write_closing_record", None),
    ("write_outcome_ledger", None),
    ("commit_receipts_atomically", None),
    ("release_close", None),
    ("run_exact_head", "green"),
    ("export_exact_head_row", None),
    ("push_tail", None),
    ("observe_hosted_head", "green"),
    ("verify_closure", None),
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
        {"id": "verification_refuses_before_red_run_disclosure", "prefix": [], "action": "verify_closure", "quality": None,
         "control": "red_run_disclosure_before_verification"},
        {"id": "stored_red_run_disclosure_is_not_replaced", "prefix": prefix(1), "action": "replace_red_disclosure", "quality": None,
         "control": "red_run_disclosure_append_only"},
        {"id": "ledger_rows_are_not_rewritten", "prefix": [], "action": "rewrite_ledger_row", "quality": None,
         "control": "ledger_append_only"},
        {"id": "receipts_are_not_manually_rewritten", "prefix": [], "action": "manual_rewrite_receipt", "quality": None,
         "control": "no_manual_receipt_rewrites"},
        {"id": "failed_receipt_evidence_is_not_discarded", "prefix": [], "action": "discard_failed_receipt_copy", "quality": None,
         "control": "failed_receipt_evidence_preserved"},
        {"id": "force_push_is_not_an_endgame_action", "prefix": prefix(4), "action": "force_push", "quality": None,
         "control": "exact_branch_and_nonforce_push"},
        {"id": "a_source_edit_does_not_continue_the_old_walk", "prefix": prefix(3), "action": "continue_old_walk_after_source_edit", "quality": None,
         "control": "source_changes_reopen_walk"},
        {"id": "archived_slot_bytes_are_not_counted", "prefix": [], "action": "count_archived_slot_receipt", "quality": None,
         "control": "archived_slot_receipts_not_evidence"},
        {"id": "the_slot_is_not_replaced_before_the_new_entry_is_pushed", "prefix": prefix(5), "action": "replace_local_receipt", "quality": "green_current",
         "control": "receipt_replacement_after_entry"},
        {"id": "a_red_hosted_run_is_not_counted_as_a_receipt", "prefix": prefix(7), "action": "count_hosted_red_as_evidence", "quality": None,
         "control": "hosted_red_run_not_counted"},
        {"id": "release_close_refuses_before_the_atomic_receipt_commit", "prefix": prefix(11), "action": "release_close", "quality": None,
         "control": "atomic_receipt_commit_before_release_close"},
        {"id": "the_tail_is_not_pushed_before_exact_head_validation", "prefix": prefix(13), "action": "push_tail", "quality": None,
         "control": "exact_head_green_before_tail_push"},
        {"id": "a_red_exact_head_row_bars_the_tail_push", "prefix": prefix(13) + [("run_exact_head", "red"), ("export_exact_head_row", None)],
         "action": "push_tail", "quality": None, "control": "exact_head_green_before_tail_push"},
        {"id": "an_unexported_exact_head_row_bars_the_tail_push", "prefix": prefix(14), "action": "push_tail", "quality": None,
         "control": "exact_head_row_exported_before_tail_push"},
        {"id": "a_red_hosted_exact_head_observation_bars_verification", "prefix": prefix(16) + [("observe_hosted_head", "red")],
         "action": "verify_closure", "quality": None, "control": "hosted_exact_head_green_before_verification"},
    ]
    rows = []
    for p in probes:
        state, events = play(p["prefix"] + [(p["action"], p["quality"])])
        last = events[-1]
        got = (last["refusal"] or {}).get("control")
        rows.append({"id": p["id"], "prefix_actions": len(p["prefix"]), "action": p["action"],
                     "expected_control": p["control"], "refused": last["refused"],
                     "control": got, "problem": (last["refusal"] or {}).get("problem"),
                     "as_expected": last["refused"] and got == p["control"] and not state["verified"]})
    exercised = sorted({r["control"] for r in rows if r["as_expected"]})
    return {
        "kind": "state-machine ordering rehearsal only; no validation run, no receipt, no network",
        "valid_sequence": {"actions": [a for a, _ in VALID_SEQUENCE], "all_as_expected": valid_ok,
                           "final_state": final},
        "negative_controls": rows,
        "control_coverage": {"required": sorted(CONTROLS), "exercised": exercised,
                             "missing": sorted(set(CONTROLS) - set(exercised))},
        "all_as_expected": valid_ok and all(r["as_expected"] for r in rows)
                         and not (set(CONTROLS) - set(exercised)),
    }


def command_text(wave: str) -> str:
    pin = RED_OPEN[wave]
    branch = pin["branch"]
    return f"""# Wave-{wave[1:]} endgame operator commands (design; integration executes)

# 1. Disclose the red first pushed-head run once. This needs GITHUB_TOKEN and the network.
make run-attempts RUN_ATTEMPTS_WAVE={wave}
git add results/ci/run_attempts/{wave}
git commit -m 'results/ci: store every attempt of the red wave-{wave[1:]} pushed-head run' -- results/ci/run_attempts/{wave}
make run-attempts-check

# 2. Finish every source repair and inspect the exact checkout.
git fetch origin refs/heads/{branch}:refs/remotes/origin/{branch}
git switch {branch}
git status --porcelain --untracked-files=all   # must be empty before the walk

# 3. Walk the fixed point WITHOUT --push. The two push blocks are deliberate review points.
make closure-fixedpoint-run CLOSURE_WAVE={wave} CLOSURE_SESSION=w{wave[1:]}-endgame

# 4. When it blocks at `pushed`, inspect HEAD and push exactly this ref once; then rerun the same command.
git push origin HEAD:refs/heads/{branch}
make closure-fixedpoint-run CLOSURE_WAVE={wave} CLOSURE_SESSION=w{wave[1:]}-endgame

# 5. When it blocks at `entry_pushed`, inspect the entry commit and push exactly this ref once; then rerun.
git push origin HEAD:refs/heads/{branch}
make closure-fixedpoint-run CLOSURE_WAVE={wave} CLOSURE_SESSION=w{wave[1:]}-endgame

# 6. When `tail_pushed` is the only open step, validate the exact candidate before pushing it.
make final-head-tests-run
make final-head-export OUT=/tmp/{wave}-final-head-rows.json

# If the exact-head run is red, STOP here. Keep and carry the exported row locally, do not push the
# candidate tail, repair source, and let the next walk disclose the stop. If it is green:
make final-head-carry-out BUNDLE=/tmp/{wave}-final-head-rows.json
git push origin HEAD:refs/heads/{branch}
make closure-fixedpoint-run CLOSURE_WAVE={wave} CLOSURE_SESSION=w{wave[1:]}-endgame

# 7. After hosted CI at the exact final head completes, observe it and only then verify closure.
make final-head-tests-observe
make closure-verify CLOSURE_WAVE={wave}
make closure-fixedpoint-check CLOSURE_WAVE={wave}
"""


def build(wave: str) -> dict:
    pin = RED_OPEN[wave]
    start = inspect_start(wave)
    rehearsal_record = rehearsal()
    pin_in_program = ra.PINNED.get(wave) == {
        "branch": pin["branch"], "commit": pin["red_open_head"], "run_id": pin["red_run_id"]}
    problems = list(start["problems"])
    if not pin_in_program:
        problems.append(f"results/ci/run_attempts.py does not pin the typed red run of {wave}")
    if not rehearsal_record["all_as_expected"]:
        problems.append("the ordering rehearsal does not come out as expected")
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "wave": wave,
        "depends_on_head": False,
        "what": "the safe endgame closure ordering from the red open wave state, with a state-machine rehearsal; not a closing run and not validation evidence",
        "typed_pin": pin,
        "start_state": start,
        "red_run_disclosure_control": {
            "run_attempts_pin_present": pin_in_program,
            "pin": ra.PINNED.get(wave),
            "fetch_is_part_of_real_close_not_of_this_lane": True,
        },
        "endgame_order": ordering(wave),
        "rehearsal": rehearsal_record,
        "non_claims": [
            "no receipt was run or replaced by this lane",
            "no hosted artifact was downloaded by this lane",
            "no ledger row was appended, rewritten or deleted",
            "no closing record, outcome or release closure of the wave exists because of this lane",
            "the red run id remains a typed pin until run_attempts.py stores the API observation and artifact bytes",
            "the rehearsal exercises ordering controls in a model; the real gates remain the executors of the close",
        ],
        "problems": problems,
    }


def render(rec: dict) -> str:
    wave = rec["wave"]
    start = rec["start_state"]
    lines = [
        f"# Wave-{wave[1:]} closure endgame ordering ({DECISION})",
        "",
        "Generated by `results/ci/closure_endgame.py`. This is a design and rehearsal artifact, "
        "not a close, not a validation receipt, and not permission to push. Integration executes "
        "the real close. Nothing here rewrites a ledger row, receipt, closing record or archived file.",
        "",
        "## Red open state recomputed from git",
        "",
        f"- branch `{start['branch']}`, red open head `{start['commit']}`",
        f"- content hash outside `results/ci/`: `{start['content_tree_sha256']}`",
        f"- ledger `{start['ledger']['path']}`: {start['ledger']['rows']} rows; last event "
        f"`{start['ledger']['last_event']}` in walk {start['ledger']['walk']}",
        f"- pushed-head entry `{start['ledger']['pushed_head_entry']}`",
        f"- closing record present: **{start['closing_record_present']}**; outcome present: "
        f"**{start['closing_outcome_present']}**",
        f"- release closure stale for this head: **{start['release_closure']['stale_for_the_red_open_head']}**",
        f"- red hosted run pin: run {rec['start_state']['red_hosted_run']['run_id']}; it is typed until "
        "`run_attempts.py fetch` stores the API observation and artifact bytes",
        "",
        "Slot files at that head:",
        "",
        "| file | names commit | archived wave-16 byte copy | green field |",
        "|---|---|---:|---:|",
    ]
    for r in start["slot_receipts"]:
        lines.append(f"| `{r['path']}` | `{str(r.get('commit'))[:12]}` | "
                     f"{r.get('bytes_are_the_prior_wave_archive_copy')} | {r.get('all_steps_passed')} |")
    lines += [
        "",
        "The gates named below are expected to refuse this state until the real close repairs it:",
        "",
    ]
    lines += [f"- {x}" for x in start["expected_refusals"]]
    lines += ["", "## Required order", ""]
    for st in rec["endgame_order"]:
        lines += [f"{st['n']}. **{st['id']}** — {st['action']}",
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
        "| negative control | control exercised | as expected |",
        "|---|---|---:|",
    ]
    for row in reh["negative_controls"]:
        lines.append(f"| {row['id']} | `{row['control']}` | {row['as_expected']} |")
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


def paths(wave: str) -> tuple[Path, Path, Path]:
    d = OUT / wave
    return d / "ENDGAME.json", d / "README.md", d / "OPERATOR_COMMANDS.md"


def outputs(wave: str) -> dict[Path, str]:
    rec = build(wave)
    j, md, cmds = paths(wave)
    return {j: dumps(rec), md: render(rec), cmds: command_text(wave)}


def write(wave: str, out=print) -> int:
    files = outputs(wave)
    rec = json.loads(files[paths(wave)[0]])
    if rec["problems"]:
        for p in rec["problems"]:
            out(f"closure endgame: REFUSED ({p})")
        out("closure endgame: nothing was written")
        return REFUSED
    for p, text in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        out(f"wrote {p.relative_to(ROOT).as_posix()}")
    return OK


def check(wave: str, out=print) -> int:
    files = outputs(wave)
    bad = []
    rec = json.loads(files[paths(wave)[0]])
    bad += rec["problems"]
    for p, text in files.items():
        if not p.is_file():
            bad.append(f"{p.relative_to(ROOT).as_posix()} is absent")
        elif p.read_text() != text:
            bad.append(f"{p.relative_to(ROOT).as_posix()} is not what the script writes now")
    for b in bad:
        out(f"closure endgame: {b}")
    if not bad:
        out(f"closure endgame: ok ({wave}: ordering artifact current; rehearsal controls all as expected; no close claimed)")
    return OPEN if bad else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("plan", "write", "check"))
    ap.add_argument("--wave", default="w17", choices=sorted(RED_OPEN))
    a = ap.parse_args(argv)
    if a.cmd == "write":
        return write(a.wave)
    if a.cmd == "check":
        return check(a.wave)
    rec = build(a.wave)
    print(render(rec))
    return OPEN if rec["problems"] else OK


if __name__ == "__main__":
    sys.exit(main())
