"""Byte-stored terminal-red exact-head validation evidence, bound to the open CI receipt layer (D351).

    uv run python scripts/release_ci_exacthead_red_binding.py collect
    uv run python scripts/release_ci_exacthead_red_binding.py write
    uv run python scripts/release_ci_exacthead_red_binding.py check

`collect` is the only network/download command. It uses the existing final-head
receipt intake machinery to read the completed `repro` workflow run pinned below,
validates artifact zip digests and receipt commit/content pins, and stores the
uploaded validation receipt bytes that exist. `write` and `check` are offline.

The evidence is deliberately narrow and negative: run 48109241008 is terminal red
hosted validation evidence of commit 537ea1fefc3de9433682fb43659dba851e30799f
and its exact tree only. The full-tier receipt is stored byte-for-byte. The
extended tier has no stored validation receipt in this evidence because its job
did not produce one; this artifact does not invent or infer a project validation
result for that tier. Nothing here is an active receipt slot, a slot transfer,
release-order closure, wave closure, green validation, validation of a descendant,
or third-party reproduction. Red evidence stays visible as failure evidence.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D351"
LANE = "releaseci-receiptlayer-staleopen-endgame"
BRANCH = "hillclimb/w26-integrated-malha"
SUBJECT_COMMIT = "537ea1fefc3de9433682fb43659dba851e30799f"
RUN_ID = 48109241008
PIN = {"branch": BRANCH, "final_head": SUBJECT_COMMIT, "run_id": RUN_ID, "disclosed_in": DECISION}
OUT_DIR = ROOT / "results" / "ci" / "release_ci_exacthead_red"
OBS = OUT_DIR / "terminal_red_observation.json"
RECEIPT_DIR = OUT_DIR / "hosted_receipts"
BINDING = OUT_DIR / "TERMINAL_RED_BINDING.json"
README = OUT_DIR / "README.md"
SCHEMA = "malha-release-ci-exacthead-red-binding/1"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FT = _load("final_head_tests_for_exacthead_red", ROOT / "results" / "ci" / "final_head_tests.py")
CI = FT.ci
EXTENDED_RECEIPT = Path(CI.ACTIONS_RECEIPTS["extended"]).name
FULL_RECEIPT = Path(CI.ACTIONS_RECEIPTS["full"]).name


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def privacy_sanitized(obj):
    if isinstance(obj, str):
        return EMAIL_RE.sub("[redacted-email]", obj)
    if isinstance(obj, list):
        return [privacy_sanitized(x) for x in obj]
    if isinstance(obj, dict):
        return {k: privacy_sanitized(v) for k, v in obj.items()}
    return obj


def token() -> str:
    value = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not value:
        raise RuntimeError("no GITHUB_TOKEN/GH_TOKEN; nothing was queried and nothing is written")
    return value


def gh_api(path: str):
    return CI.api(path, token())


def gh_download(artifact_id: int) -> bytes:
    return CI.download_artifact(artifact_id, token())


def receipt_files() -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(RECEIPT_DIR.glob("*.json"))}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def judged() -> tuple[dict, dict[str, bytes], str, dict]:
    obs = load_json(OBS)
    files = receipt_files()
    content = CI.content_tree_sha256(SUBJECT_COMMIT)
    return obs, files, content, FT.judge(obs.get("runs") or [], files, PIN, content)


def other_run_rows(obs: dict) -> list[dict]:
    """Job-aware rows for non-pinned runs of the subject commit."""
    rows = []
    for r in obs.get("runs") or []:
        if r.get("id") == RUN_ID or r.get("head_sha") != SUBJECT_COMMIT:
            continue
        state = FT.run_job_state(r)
        rows.append({"id": r.get("id"),
                     "workflow_file": r.get("path"),
                     "name": r.get("name"),
                     "status": r.get("status"),
                     "conclusion": r.get("conclusion"),
                     "job_rows_stored": len(r.get("jobs") or []),
                     "classification": {"green": "green_by_stored_job_detail",
                                        "not_green": "not_green_by_stored_job_detail_or_conclusion",
                                        "jobs_unobserved": "job_detail_not_stored"}[state]})
    return sorted(rows, key=lambda row: row.get("id") or 0)


def other_run_semantics(obs: dict) -> dict:
    rows = other_run_rows(obs)

    def ids(*classes: str) -> list[int]:
        return [r["id"] for r in rows if r["classification"] in classes]

    return {
        "semantics": "job-aware conservative classification; absence of stored job detail is not positive green proof",
        "observed_not_green": ids("not_green_by_stored_job_detail_or_conclusion"),
        "job_detail_not_stored": ids("job_detail_not_stored"),
        "green_by_stored_job_detail": ids("green_by_stored_job_detail"),
        "rows": rows,
    }


def build_binding() -> dict:
    obs, files, content, j = judged()
    stored_meta = {x.get("path"): x for x in obs.get("receipts") or []}
    tiers = []
    for row in j.get("tiers") or []:
        name = row.get("file")
        meta = stored_meta.get(name) or {}
        receipt = json.loads(files[name]) if name in files else {}
        tiers.append({**row,
                      "stored_receipt_sha256": sha256(files[name]) if name in files else None,
                      "artifact_zip_digest": meta.get("artifact_zip_digest"),
                      "artifact_name": meta.get("artifact"),
                      "receipt_all_steps_passed": receipt.get("all_steps_passed") if receipt else None,
                      "receipt_tree_clean_before": receipt.get("tree_clean_before") if receipt else None,
                      "receipt_tree_clean_after": receipt.get("tree_clean_after") if receipt else None,
                      "artifact_absent_or_unusable": name not in files})
    missing = sorted(set(CI.ACTIONS_RECEIPTS) - {t["tier"] for t in tiers if t.get("receipt_stored")})
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": ("offline binding of the terminal red hosted validation run at the exact "
                 "wave-26 integrated head, with receipt/open-layer non-transfer semantics"),
        "generator": {"path": "scripts/release_ci_exacthead_red_binding.py",
                      "sha256": sha256((ROOT / "scripts" / "release_ci_exacthead_red_binding.py").read_bytes())},
        "observation": {
            "path": str(OBS.relative_to(ROOT)), "sha256": sha256(OBS.read_bytes()),
            "observed_at_utc": obs.get("observed_at_utc"),
            "remote_head_of_branch_at_observation": obs.get("remote_head_of_branch_at_observation"),
        },
        "run": {"id": RUN_ID, "commit": SUBJECT_COMMIT, "branch": BRANCH,
                "workflow_file": CI.WORKFLOW_FILE,
                "conclusion": j.get("run_conclusion")},
        "content_tree_sha256_at_subject_commit": content,
        "verdict": j.get("verdict"),
        "tests_verdict": j.get("tests_verdict"),
        "jobs_not_succeeded": j.get("jobs_not_succeeded"),
        "other_runs_of_the_commit": other_run_semantics(obs),
        "failing_tests": j.get("failing_tests"),
        "steps_not_passed": j.get("steps_not_passed"),
        "tiers": tiers,
        "receipt_tier_completeness": {
            "full_receipt_stored": FULL_RECEIPT in files,
            "extended_receipt_stored": EXTENDED_RECEIPT in files,
            "tiers_without_stored_validation_receipt": missing,
            "extended_tier_project_validation_evidence_present_in_this_binding": EXTENDED_RECEIPT in files,
            "absent_extended_receipt_is_not_a_pass_and_not_a_project_validation_result": True,
        },
        "receipt_openlayer_diagnosis": {
            "terminal_red_exact_head_evidence_present_for_subject_commit": j.get("verdict") == "red",
            "green_exact_head_evidence_present_for_subject_commit": False,
            "active_receipt_slots_written_by_this_evidence": False,
            "active_receipt_slots_credited_by_this_evidence": False,
            "release_ordering_ci_layer_satisfied_by_this_evidence": False,
            "release_ordering_closure_satisfied_by_this_evidence": False,
            "wave_closed_by_this_evidence": False,
            "source_or_index_refreshed_by_this_evidence": False,
            "wave17_tail_evidence_satisfied_by_this_evidence": False,
            "green_exact_head_validation_would_not_by_itself_transfer_slots_or_close_a_wave": True,
            "slot_receipt_credit_still_requires_all": [
                "content_fresh_for_current_contents",
                "green_clean_complete_for_its_recorded_run",
                "open_wave_provenance",
                "run_not_before_last_archive",
                "not_byte_identical_to_stored_evidence",
            ],
            "why_exact_head_evidence_does_not_repair_the_open_layer": (
                "the CI layer reads the three active slot receipt files and their content freshness, "
                "open-wave provenance, post-archive timing and byte provenance; external exact-head "
                "evidence writes none of those files. Green exact-head evidence would not transfer slot "
                "credit or close a wave by itself, and red exact-head evidence is preserved failure "
                "evidence rather than a repair"),
        },
        "counts_as": {
            "completed_hosted_validation_run_evidence_at_subject_commit": True,
            "red_validation_evidence_at_subject_commit": j.get("verdict") == "red",
            "green_validation_evidence_at_subject_commit": False,
            "full_tier_receipt_evidence": FULL_RECEIPT in files,
            "extended_tier_project_validation_evidence": False,
            "active_slot_receipt": False,
            "slot_transfer": False,
            "release_order_closure": False,
            "wave_closure": False,
            "wave17_tail_evidence": False,
            "validation_of_any_descendant_or_other_commit": False,
            "third_party_or_independent_reproduction": False,
        },
        "evidence_boundary": {
            "red_exact_head_evidence_is_real_scoped_failure_evidence": True,
            "red_exact_head_evidence_is_not_green_validation": True,
            "red_exact_head_evidence_is_not_slot_credit": True,
            "red_exact_head_evidence_is_not_release_or_wave_closure": True,
            "green_exact_head_evidence_at_another_commit_does_not_validate_this_commit": True,
            "green_exact_head_evidence_would_not_transfer_slots_or_close_a_wave_by_itself": True,
            "moved_or_archived_slot_bytes_remain_non_evidence_for_the_open_wave": True,
            "absent_extended_receipt_remains_absent_evidence_not_a_pass": True,
            "point_in_time_remote_head_observation_is_not_a_current_branch_claim": True,
        },
        "reading": [
            "The pinned hosted run is terminal red validation evidence of the exact commit and content hash named here.",
            "The stored full-tier receipt recomputes to failing tests; the extended tier has no stored project validation receipt in this binding.",
            "This evidence neither writes nor credits any active receipt slot, and it does not close release ordering or any wave.",
            "Even a later green exact-head row would be scoped validation evidence only; it would not by itself transfer receipt slots or close a wave.",
        ],
    }


def render_md(binding: dict) -> str:
    lines = [
        "# Terminal red exact-head validation binding (generated)", "",
        "Generated by `scripts/release_ci_exacthead_red_binding.py`; do not edit by hand.", "",
        ("This artifact stores terminal red hosted validation evidence of one exact commit and tree. "
         "It is not green validation, not an active receipt slot, not a slot transfer, not release-order "
         "closure, not wave closure, not wave-17 tail evidence and not validation of any descendant or "
         "other commit."), "",
        "| field | value |", "|---|---|",
        f"| run | `{binding['run']['id']}` |",
        f"| commit | `{binding['run']['commit']}` |",
        f"| branch at observation | `{binding['run']['branch']}` |",
        f"| conclusion | `{binding['run']['conclusion']}` |",
        f"| verdict | `{binding['verdict']}` |",
        f"| tests verdict | `{binding['tests_verdict']}` |",
        f"| content hash outside `results/ci/` | `{binding['content_tree_sha256_at_subject_commit']}` |",
        f"| jobs not succeeded | `{len(binding['jobs_not_succeeded'])}` |",
        f"| failing tests | `{len(binding['failing_tests'])}` |",
        f"| steps not passed | `{len(binding['steps_not_passed'])}` |",
        "| active slot write effect | `none` |",
        "| release-order closure effect | `none_by_itself` |",
        "", "## Hosted receipt tiers", "",
        "| tier | receipt stored | green | tests green | steps not passed |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in binding["tiers"]:
        steps = row["steps_not_passed"]
        lines.append(f"| `{row['tier']}` | `{str(row['receipt_stored']).lower()}` | "
                     f"`{str(row['green']).lower()}` | `{str(row['tests_green']).lower()}` | "
                     f"`{len(steps) if steps is not None else 'no receipt'}` |")
    lines += [
        "", "## Failing tests recomputed from the stored full-tier receipt", "",
    ]
    lines += [f"- `{x}`" for x in binding["failing_tests"]]
    lines += [
        "", "## Open-layer diagnosis", "",
        ("The release-order CI layer reads the three active slot receipt files. Slot credit requires "
         "content freshness, green/clean/completed recorded-run status, open-wave provenance, post-archive "
         "timing and non-copy byte provenance together. This external exact-head evidence writes no slot "
         "file and therefore cannot cure moved archived bytes, stale receipt contents or absent open-wave "
         "provenance. Green exact-head evidence would not transfer slots or close a wave by itself either."), "",
        ("The lawful repair performed here is byte-preserving negative-evidence binding plus machine-readable "
         "non-transfer semantics. No active receipt byte is copied forward, overwritten, edited, credited, "
         "deleted or closed over."), "",
    ]
    return "\n".join(lines)


def write_outputs() -> None:
    binding = build_binding()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BINDING.write_text(json_text(binding))
    README.write_text(render_md(binding))


def semantic_problems(binding: dict) -> list[str]:
    bad = []
    try:
        obs, files, content, j = judged()
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"stored exact-head red evidence cannot be read or judged: {exc}"]
    if binding.get("schema") != SCHEMA or binding.get("decision") != DECISION:
        bad.append("binding schema or decision mismatch")
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), None)
    bad += FT.run_integrity(run, PIN)
    if not run or run.get("conclusion") != "failure":
        bad.append("the pinned ordinary repro run is not completed failure evidence")
    if obs.get("commit") != SUBJECT_COMMIT or obs.get("pinned_run_id") != RUN_ID:
        bad.append("the observation does not pin the exact subject commit and run")
    if obs.get("remote_head_of_branch_at_observation") != SUBJECT_COMMIT:
        bad.append("the observation was not made while the integrated branch pointed at the subject commit")
    if set(files) != {FULL_RECEIPT}:
        bad.append("the stored receipt files are not exactly the one hosted validation receipt known to exist")
    if EXTENDED_RECEIPT in files:
        bad.append("the absent extended-tier project validation receipt is treated as stored")
    if FULL_RECEIPT in files:
        bad += FT.receipt_integrity("full", files[FULL_RECEIPT], PIN, content)
    if j.get("verdict") != "red" or binding.get("verdict") != "red":
        bad.append("the recomputed exact-head validation verdict is not red")
    if j.get("tests_verdict") != "red":
        bad.append("the recomputed exact-head test verdict is not red")
    if not j.get("failing_tests"):
        bad.append("the red full-tier receipt has no failing tests")
    if "test" not in (j.get("steps_not_passed") or []):
        bad.append("the red evidence does not record the test step as not passed")
    if set(j.get("jobs_not_succeeded") or []) != {"fresh-clone", "fresh-clone-tex"}:
        bad.append("the red run does not show both hosted validation jobs not succeeding")
    rows = binding.get("tiers") or []
    full = next((r for r in rows if r.get("tier") == "full"), {})
    extended = next((r for r in rows if r.get("tier") == "extended"), {})
    if not (full.get("receipt_stored") is True and full.get("tests_green") is False):
        bad.append("the full tier is not stored and test-red")
    if not (extended.get("receipt_stored") is False and extended.get("artifact_absent_or_unusable") is True):
        bad.append("the extended tier absence is not explicit")
    completeness = binding.get("receipt_tier_completeness") or {}
    if completeness.get("full_receipt_stored") is not True or \
            completeness.get("extended_receipt_stored") is not False or \
            completeness.get("extended_tier_project_validation_evidence_present_in_this_binding") is not False:
        bad.append("receipt-tier completeness does not preserve the full-present/extended-absent boundary")
    if binding.get("other_runs_of_the_commit") != other_run_semantics(obs):
        bad.append("the other-runs block is not the job-aware rendering of the stored observation")
    diag = binding.get("receipt_openlayer_diagnosis") or {}
    for key in ("terminal_red_exact_head_evidence_present_for_subject_commit",
                "green_exact_head_validation_would_not_by_itself_transfer_slots_or_close_a_wave"):
        if diag.get(key) is not True:
            bad.append(f"open-layer diagnosis does not keep {key} true")
    for key in ("green_exact_head_evidence_present_for_subject_commit",
                "active_receipt_slots_written_by_this_evidence",
                "active_receipt_slots_credited_by_this_evidence",
                "release_ordering_ci_layer_satisfied_by_this_evidence",
                "release_ordering_closure_satisfied_by_this_evidence",
                "wave_closed_by_this_evidence",
                "source_or_index_refreshed_by_this_evidence",
                "wave17_tail_evidence_satisfied_by_this_evidence"):
        if diag.get(key) is not False:
            bad.append(f"open-layer diagnosis does not keep {key} false")
    if len(diag.get("slot_receipt_credit_still_requires_all") or []) != 5:
        bad.append("the five-axis slot-credit contract is absent or weakened")
    counts = binding.get("counts_as") or {}
    for key, want in (
        ("completed_hosted_validation_run_evidence_at_subject_commit", True),
        ("red_validation_evidence_at_subject_commit", True),
        ("green_validation_evidence_at_subject_commit", False),
        ("full_tier_receipt_evidence", True),
        ("extended_tier_project_validation_evidence", False),
        ("active_slot_receipt", False),
        ("slot_transfer", False),
        ("release_order_closure", False),
        ("wave_closure", False),
        ("wave17_tail_evidence", False),
        ("validation_of_any_descendant_or_other_commit", False),
        ("third_party_or_independent_reproduction", False),
    ):
        if counts.get(key) is not want:
            bad.append(f"counts_as does not keep {key} {want}")
    boundary = binding.get("evidence_boundary") or {}
    for key in ("red_exact_head_evidence_is_real_scoped_failure_evidence",
                "red_exact_head_evidence_is_not_green_validation",
                "red_exact_head_evidence_is_not_slot_credit",
                "red_exact_head_evidence_is_not_release_or_wave_closure",
                "green_exact_head_evidence_at_another_commit_does_not_validate_this_commit",
                "green_exact_head_evidence_would_not_transfer_slots_or_close_a_wave_by_itself",
                "moved_or_archived_slot_bytes_remain_non_evidence_for_the_open_wave",
                "absent_extended_receipt_remains_absent_evidence_not_a_pass",
                "point_in_time_remote_head_observation_is_not_a_current_branch_claim"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    return sorted(set(bad))


def artifact_problems() -> list[str]:
    bad = []
    for path, label in ((OBS, "run observation"), (BINDING, "binding"), (README, "README"),
                        (RECEIPT_DIR / FULL_RECEIPT, "stored full-tier receipt")):
        if not path.is_file():
            bad.append(f"missing {label} at {path.relative_to(ROOT)}")
    if bad:
        return bad
    try:
        expected = build_binding()
        got = load_json(BINDING)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"the exact-head red binding cannot be read or rebuilt: {exc}"]
    if got != expected:
        bad.append("TERMINAL_RED_BINDING.json is not the deterministic rendering of the stored inputs")
    if README.read_text() != render_md(expected):
        bad.append("README.md is not the deterministic rendering of the binding")
    obs = load_json(OBS)
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    for name, data in receipt_files().items():
        meta = stored.get(name) or {}
        if meta.get("sha256") != sha256(data):
            bad.append(f"{name} is not the byte file whose hash is pinned in the observation")
        if not str(meta.get("artifact_zip_digest") or "").startswith("sha256:"):
            bad.append(f"{name} lacks the artifact zip digest recorded at intake")
    bad += semantic_problems(expected)
    combined = "".join(p.read_text() for p in [OBS, BINDING, README] + sorted(RECEIPT_DIR.glob("*.json")))
    if "/home/" in combined or "/Users/" in combined:
        bad.append("an exact-head red evidence artifact holds a home path")
    if EMAIL_RE.search(combined):
        bad.append("an exact-head red evidence artifact holds an unredacted e-mail address")
    return sorted(set(bad))


def cmd_collect(_a) -> int:
    try:
        branch = gh_api(f"/repos/{CI.REPO}/branches/{BRANCH}")
        remote_head = ((branch.get("commit") or {}).get("sha"))
        obs, files = FT.collect(PIN, gh_api, gh_download, remote_head, utcnow(), wave=None)
        content = CI.content_tree_sha256(SUBJECT_COMMIT)
        j = FT.judge(obs["runs"], files, PIN, content)
        if j["verdict"] != "red":
            print("collect: refused: the pinned ordinary validation run is not terminal red evidence", file=sys.stderr)
            return 2
        if set(files) != {FULL_RECEIPT}:
            print("collect: refused: the evidence does not have exactly the full-tier receipt with the extended-tier receipt absent", file=sys.stderr)
            return 2
    except (FT.Refused, RuntimeError, json.JSONDecodeError) as exc:
        problems = exc.problems if isinstance(exc, FT.Refused) else [str(exc)]
        for p in problems:
            print("collect: refused: " + p, file=sys.stderr)
        print("collect: nothing was written", file=sys.stderr)
        return 3
    obs = privacy_sanitized(obs)
    obs["privacy_redaction"] = ("e-mail addresses in this selected API observation are redacted; "
                                "validation receipt files themselves are stored byte-for-byte")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    OBS.write_text(json_text(obs))
    for name, data in files.items():
        (RECEIPT_DIR / name).write_bytes(data)
    write_outputs()
    bad = artifact_problems()
    if bad:
        for x in bad:
            print("collect: installed evidence does not check: " + x, file=sys.stderr)
        return 1
    print(f"collect: stored terminal red exact-head evidence of run {RUN_ID} at {SUBJECT_COMMIT[:12]}; "
          "failure evidence only, no slot transfer or closure")
    return 0


def cmd_write(_a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING} and {README}; no network or validation run")
    return 0


def cmd_check(_a) -> int:
    bad = artifact_problems()
    for x in bad:
        print("release_ci_exacthead_red_binding check: " + x, file=sys.stderr)
    if bad:
        return 1
    binding = load_json(BINDING)
    print("release_ci_exacthead_red_binding check: ok: completed hosted validation "
          f"run {RUN_ID} is byte-stored red evidence at {SUBJECT_COMMIT[:12]} "
          f"({len(binding['failing_tests'])} failing tests; extended receipt absent); "
          "no slot transfer, closure or green-validation claim")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect").set_defaults(fn=cmd_collect)
    sub.add_parser("write").set_defaults(fn=cmd_write)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
