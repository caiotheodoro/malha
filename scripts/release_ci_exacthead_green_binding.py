"""Byte-stored green exact-head validation evidence, bound to the open CI receipt layer (D338).

    uv run python scripts/release_ci_exacthead_green_binding.py collect
    uv run python scripts/release_ci_exacthead_green_binding.py write
    uv run python scripts/release_ci_exacthead_green_binding.py check

`collect` is the only network/download command. It uses the existing final-head
receipt intake machinery to read the completed `repro` workflow run pinned below,
validates artifact zip digests and receipt commit/content pins, and stores the two
uploaded validation receipt files byte-for-byte. `write` and `check` are offline.

The evidence is deliberately narrow: run 48049938119 is terminal green hosted
validation evidence of commit 888beb69f653aeb1b3b4a30112df14af17df563c and its
exact tree only. It is not an active receipt slot, not a slot transfer, not a
release-order closure record, not wave closure, not wave-17 tail evidence, not
validation of a descendant commit, and not third-party reproduction. The repair
here is machine-readable binding and scoping; no receipt byte in the active slot
is copied, edited, replaced or credited.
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
DECISION = "D338"
LANE = "releaseci-receiptlayer-staleopen-endgame"
BRANCH = "hillclimb/w25-integrated-malha"
SUBJECT_COMMIT = "888beb69f653aeb1b3b4a30112df14af17df563c"
RUN_ID = 48049938119
PIN = {"branch": BRANCH, "final_head": SUBJECT_COMMIT, "run_id": RUN_ID, "disclosed_in": DECISION}
OUT_DIR = ROOT / "results" / "ci" / "release_ci_exacthead_green"
OBS = OUT_DIR / "terminal_green_observation.json"
RECEIPT_DIR = OUT_DIR / "hosted_receipts"
BINDING = OUT_DIR / "TERMINAL_GREEN_BINDING.json"
README = OUT_DIR / "README.md"
SCHEMA = "malha-release-ci-exacthead-green-binding/1"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FT = _load("final_head_tests_for_exacthead_green", ROOT / "results" / "ci" / "final_head_tests.py")
CI = FT.ci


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


def build_binding() -> dict:
    obs, files, content, j = judged()
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    tiers = []
    for row in j.get("tiers") or []:
        name = row.get("file")
        meta = stored.get(name) or {}
        receipt = json.loads(files[name]) if name in files else {}
        tiers.append({**row,
                      "stored_receipt_sha256": sha256(files[name]) if name in files else None,
                      "artifact_zip_digest": meta.get("artifact_zip_digest"),
                      "artifact_name": meta.get("artifact"),
                      "receipt_all_steps_passed": receipt.get("all_steps_passed"),
                      "receipt_tree_clean_before": receipt.get("tree_clean_before"),
                      "receipt_tree_clean_after": receipt.get("tree_clean_after")})
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": ("offline binding of the terminal green hosted validation run at the exact "
                 "wave-25 integrated head, with exact receipt/open-layer non-transfer semantics"),
        "generator": {"path": "scripts/release_ci_exacthead_green_binding.py",
                      "sha256": sha256((ROOT / "scripts" / "release_ci_exacthead_green_binding.py").read_bytes())},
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
        "other_runs_of_the_commit_not_green": j.get("other_runs_of_the_commit_not_green"),
        "failing_tests": j.get("failing_tests"),
        "steps_not_passed": j.get("steps_not_passed"),
        "tiers": tiers,
        "receipt_openlayer_diagnosis": {
            "terminal_green_exact_head_evidence_present_for_subject_commit": j.get("verdict") == "green",
            "active_receipt_slots_written_by_this_evidence": False,
            "active_receipt_slots_credited_by_this_evidence": False,
            "release_ordering_ci_layer_satisfied_by_this_evidence": False,
            "release_ordering_closure_satisfied_by_this_evidence": False,
            "wave_closed_by_this_evidence": False,
            "source_or_index_refreshed_by_this_evidence": False,
            "wave17_tail_evidence_satisfied_by_this_evidence": False,
            "slot_receipt_credit_still_requires_all": [
                "content_fresh_for_current_contents",
                "green_clean_complete_for_its_recorded_run",
                "open_wave_provenance",
                "run_not_before_last_archive",
                "not_byte_identical_to_stored_evidence",
            ],
            "why_green_exact_evidence_does_not_repair_the_open_layer": (
                "the CI layer reads the three active slot receipt files and their content freshness, "
                "open-wave provenance, post-archive timing and byte provenance; an external exact-head "
                "run writes none of those files and cannot cure moved archived bytes or stale slot contents"),
        },
        "counts_as": {
            "completed_hosted_validation_run_evidence_at_subject_commit": True,
            "green_validation_evidence_at_subject_commit": j.get("verdict") == "green",
            "active_slot_receipt": False,
            "slot_transfer": False,
            "release_order_closure": False,
            "wave_closure": False,
            "wave17_tail_evidence": False,
            "validation_of_any_descendant_or_other_commit": False,
            "third_party_or_independent_reproduction": False,
        },
        "evidence_boundary": {
            "green_exact_head_evidence_is_real_scoped_evidence": True,
            "green_exact_head_evidence_is_not_slot_credit": True,
            "green_exact_head_evidence_is_not_release_or_wave_closure": True,
            "moved_or_archived_slot_bytes_remain_non_evidence_for_the_open_wave": True,
            "red_exact_head_rows_remain_failure_evidence_where_present": True,
            "point_in_time_remote_head_observation_is_not_a_current_branch_claim": True,
        },
        "reading": [
            "The pinned hosted run is terminal green validation evidence of the exact commit and content hash named here.",
            "That evidence advances exact-head evidence only. It neither writes nor credits any active receipt slot.",
            "Release ordering remains free to report STALE/OPEN until the owning release-order cascade and wave-owned slot preconditions lawfully hold.",
        ],
    }


def render_md(binding: dict) -> str:
    lines = [
        "# Terminal green exact-head validation binding (generated)", "",
        "Generated by `scripts/release_ci_exacthead_green_binding.py`; do not edit by hand.", "",
        ("This artifact stores terminal green hosted validation evidence of one exact commit and tree. "
         "It is not an active receipt slot, not a slot transfer, not release-order closure, not wave "
         "closure, not wave-17 tail evidence and not validation of any descendant or other commit."), "",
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
        lines.append(f"| `{row['tier']}` | `{str(row['receipt_stored']).lower()}` | "
                     f"`{str(row['green']).lower()}` | `{str(row['tests_green']).lower()}` | "
                     f"`{len(row['steps_not_passed'])}` |")
    lines += [
        "", "## Open-layer diagnosis", "",
        ("The release-order CI layer reads the three active slot receipt files. Slot credit requires "
         "content freshness, green/clean/completed recorded-run status, open-wave provenance, post-archive "
         "timing and non-copy byte provenance together. The green exact-head run satisfies none of those "
         "slot-file requirements because it is external scoped evidence and writes no slot file. It "
         "therefore cannot cure moved archived bytes, stale receipt contents or absent open-wave provenance."), "",
        ("The lawful repair performed here is evidence binding plus machine-readable non-transfer semantics. "
         "No active receipt byte is copied forward, overwritten, edited, credited or closed over."), "",
        "Receipt hashes and test/step facts in the JSON are recomputed from the stored bytes; none is transcribed by hand.", "",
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
        return [f"stored exact-head green evidence cannot be read or judged: {exc}"]
    if binding.get("schema") != SCHEMA or binding.get("decision") != DECISION:
        bad.append("binding schema or decision mismatch")
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), None)
    bad += FT.run_integrity(run, PIN)
    if not run or run.get("conclusion") != "success":
        bad.append("the pinned ordinary repro run is not completed success evidence")
    if obs.get("commit") != SUBJECT_COMMIT or obs.get("pinned_run_id") != RUN_ID:
        bad.append("the observation does not pin the exact subject commit and run")
    if obs.get("remote_head_of_branch_at_observation") != SUBJECT_COMMIT:
        bad.append("the observation was not made while the integrated branch pointed at the subject commit")
    expected = {Path(dest).name for dest in CI.ACTIONS_RECEIPTS.values()}
    if set(files) != expected:
        bad.append("the stored receipt files are not exactly the extended and full hosted validation receipts")
    for tier, dest in CI.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        if name in files:
            bad += FT.receipt_integrity(tier, files[name], PIN, content)
    if j.get("verdict") != "green" or binding.get("verdict") != "green":
        bad.append("the recomputed exact-head validation verdict is not green")
    if j.get("tests_verdict") != "green":
        bad.append("the recomputed exact-head test verdict is not green")
    if j.get("jobs_not_succeeded") or j.get("failing_tests") or j.get("steps_not_passed"):
        bad.append("green evidence contains a non-success job, failing test or unpassed step")
    if j.get("other_runs_of_the_commit_not_green"):
        bad.append("another run of the subject commit is recorded as not green")
    if len(j.get("tiers") or []) != 2 or not all(t.get("receipt_stored") and t.get("green") and t.get("tests_green")
                                                for t in j.get("tiers") or []):
        bad.append("both hosted receipt tiers are not stored, green and test-green")
    diag = binding.get("receipt_openlayer_diagnosis") or {}
    for key in ("terminal_green_exact_head_evidence_present_for_subject_commit",):
        if diag.get(key) is not True:
            bad.append(f"open-layer diagnosis does not keep {key} true")
    for key in ("active_receipt_slots_written_by_this_evidence",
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
        ("green_validation_evidence_at_subject_commit", True),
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
    for key in ("green_exact_head_evidence_is_real_scoped_evidence",
                "green_exact_head_evidence_is_not_slot_credit",
                "green_exact_head_evidence_is_not_release_or_wave_closure",
                "moved_or_archived_slot_bytes_remain_non_evidence_for_the_open_wave",
                "red_exact_head_rows_remain_failure_evidence_where_present",
                "point_in_time_remote_head_observation_is_not_a_current_branch_claim"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    return sorted(set(bad))


def artifact_problems() -> list[str]:
    bad = []
    for path, label in ((OBS, "run observation"), (BINDING, "binding"), (README, "README")):
        if not path.is_file():
            bad.append(f"missing {label} at {path.relative_to(ROOT)}")
    for dest in CI.ACTIONS_RECEIPTS.values():
        path = RECEIPT_DIR / Path(dest).name
        if not path.is_file():
            bad.append(f"missing stored receipt at {path.relative_to(ROOT)}")
    if bad:
        return bad
    try:
        expected = build_binding()
        got = load_json(BINDING)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"the exact-head green binding cannot be read or rebuilt: {exc}"]
    if got != expected:
        bad.append("TERMINAL_GREEN_BINDING.json is not the deterministic rendering of the stored inputs")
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
        bad.append("an exact-head green evidence artifact holds a home path")
    if EMAIL_RE.search(combined):
        bad.append("an exact-head green evidence artifact holds an unredacted e-mail address")
    return sorted(set(bad))


def cmd_collect(_a) -> int:
    try:
        branch = gh_api(f"/repos/{CI.REPO}/branches/{BRANCH}")
        remote_head = ((branch.get("commit") or {}).get("sha"))
        obs, files = FT.collect(PIN, gh_api, gh_download, remote_head, utcnow(), wave=None)
        content = CI.content_tree_sha256(SUBJECT_COMMIT)
        j = FT.judge(obs["runs"], files, PIN, content)
        if j["verdict"] != "green":
            print("collect: refused: the pinned ordinary validation run is not terminal green evidence", file=sys.stderr)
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
    print(f"collect: stored terminal green exact-head evidence of run {RUN_ID} at {SUBJECT_COMMIT[:12]}; "
          "no slot transfer or closure")
    return 0


def cmd_write(_a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING} and {README}; no network or validation run")
    return 0


def cmd_check(_a) -> int:
    bad = artifact_problems()
    for x in bad:
        print("release_ci_exacthead_green_binding check: " + x, file=sys.stderr)
    if bad:
        return 1
    binding = load_json(BINDING)
    print("release_ci_exacthead_green_binding check: ok: terminal green hosted validation run "
          f"{RUN_ID} is byte-stored exact evidence at {SUBJECT_COMMIT[:12]} "
          f"({len(binding['tiers'])} tiers green); no slot transfer, slot credit or closure")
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
