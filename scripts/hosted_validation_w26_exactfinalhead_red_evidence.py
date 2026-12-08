"""Intake for the red ordinary-validation run of the wave-26 exact final head (D351).

    uv run python scripts/hosted_validation_w26_exactfinalhead_red_evidence.py collect
    uv run python scripts/hosted_validation_w26_exactfinalhead_red_evidence.py write
    uv run python scripts/hosted_validation_w26_exactfinalhead_red_evidence.py check

`collect` is the only network/download command. It uses the existing final-head
receipt intake machinery to read the completed `repro` workflow run of the exact
wave-26 integrated final head, validates artifact zip digests and receipt
commit/content pins, and stores the uploaded validation receipt files that exist
byte-for-byte. The result is exact-final-head red hosted validation evidence
only. It is not container reproduction evidence, not third-party or independent
execution, not evidence for any other commit, not release-order closure, and not
publication, upload, tag or owner-decision evidence. Nothing is uploaded, tagged,
published or decided.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D351"
LANE = "hfexactfinalhead-arxivpreflight-residual-endgame"
BRANCH = "hillclimb/w26-integrated-malha"
EXACT_FINAL_HEAD = "537ea1fefc3de9433682fb43659dba851e30799f"
RUN_ID = 48109241008
PIN = {"branch": BRANCH, "final_head": EXACT_FINAL_HEAD, "run_id": RUN_ID, "disclosed_in": DECISION}
OUT_DIR = ROOT / "results" / "repro" / "hosted_validation_w26_exactfinalhead_red"
OBS = OUT_DIR / "final_push_observation.json"
RECEIPT_DIR = OUT_DIR / "final_push"
BINDING = OUT_DIR / "EXACTFINALHEAD_RED_VALIDATION_BINDING.json"
README = OUT_DIR / "README.md"
SCHEMA = "malha-hosted-validation-w26-exactfinalhead-red/1"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FT = _load("final_head_tests_for_w26_exactfinalhead_red", ROOT / "results" / "ci" / "final_head_tests.py")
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


def gh_api(path: str):
    endpoint = path.lstrip("/")
    r = subprocess.run(["gh", "api", endpoint], capture_output=True, check=False)
    if r.returncode:
        raise RuntimeError("gh api failed for " + endpoint + ": " + r.stderr.decode(errors="replace").strip())
    return json.loads(r.stdout.decode())


def gh_download(artifact_id: int) -> bytes:
    r = subprocess.run(["gh", "api", f"repos/{CI.REPO}/actions/artifacts/{artifact_id}/zip"],
                       capture_output=True, check=False)
    if r.returncode:
        raise RuntimeError(f"gh artifact download failed for {artifact_id}: " + r.stderr.decode(errors="replace").strip())
    return r.stdout


def receipt_files() -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(RECEIPT_DIR.glob("*.json"))}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def judged() -> tuple[dict, dict[str, bytes], str, dict]:
    obs = load_json(OBS)
    files = receipt_files()
    content = CI.content_tree_sha256(EXACT_FINAL_HEAD)
    return obs, files, content, FT.judge(obs.get("runs") or [], files, PIN, content)


def build_binding() -> dict:
    obs, files, content, j = judged()
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    tiers = []
    for row in j.get("tiers") or []:
        name = row.get("file")
        meta = stored.get(name) or {}
        tiers.append({**row,
                      "stored_receipt_sha256": sha256(files[name]) if name in files else None,
                      "artifact_zip_digest": meta.get("artifact_zip_digest"),
                      "artifact_name": meta.get("artifact")})
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline binding of the ordinary repro workflow's completed red hosted validation run at the exact wave-26 integrated final head",
        "generator": {"path": "scripts/hosted_validation_w26_exactfinalhead_red_evidence.py",
                      "sha256": sha256((ROOT / "scripts" / "hosted_validation_w26_exactfinalhead_red_evidence.py").read_bytes())},
        "observation": {
            "path": str(OBS.relative_to(ROOT)), "sha256": sha256(OBS.read_bytes()),
            "observed_at_utc": obs.get("observed_at_utc"),
            "remote_head_of_branch_at_observation": obs.get("remote_head_of_branch_at_observation"),
        },
        "run": {"id": RUN_ID, "commit": EXACT_FINAL_HEAD, "branch": BRANCH,
                "workflow_file": CI.WORKFLOW_FILE,
                "conclusion": j.get("run_conclusion")},
        "content_tree_sha256_at_exact_final_head": content,
        "verdict": j.get("verdict"),
        "tests_verdict": j.get("tests_verdict"),
        "jobs_not_succeeded": j.get("jobs_not_succeeded"),
        "other_runs_of_the_commit_not_green": j.get("other_runs_of_the_commit_not_green"),
        "failing_tests": j.get("failing_tests"),
        "steps_not_passed": j.get("steps_not_passed"),
        "tiers": tiers,
        "counts_as": {
            "completed_hosted_validation_run_evidence_at_exact_final_head": True,
            "green_validation_evidence": False,
            "red_validation_evidence": j.get("verdict") == "red",
            "container_reproduction_evidence": False,
            "exact_final_head_publication_evidence_for_release_artifacts": False,
            "evidence_for_any_other_commit": False,
            "independent_or_third_party_execution": False,
            "release_order_closure": False,
            "upload_tag_publication_or_owner_decision": False,
        },
        "evidence_boundary": {
            "red_evidence_is_not_container_reproduction_evidence": True,
            "red_evidence_does_not_move_release_source_or_index_bytes": True,
            "red_evidence_is_not_exact_final_head_publication_evidence": True,
            "red_evidence_does_not_close_release_ordering_or_any_wave": True,
            "point_in_time_remote_head_observation_is_not_a_current_branch_claim": True,
        },
        "reading": [
            "This is byte-stored hosted red validation evidence of the exact wave-26 integrated final head, not a container reproduction, third-party or independent execution.",
            "The red validation of this exact head does not make the release/HF artifacts exact-final-head publication evidence: they still name the ancestor source commit and no rebuild, upload, tag or owner act occurred.",
            "Red validation is not release-order closure, not wave-17 closure and not evidence for any other commit; the wave-24 red evidence remains red and preserved.",
        ],
    }


def render_md(binding: dict) -> str:
    lines = [
        "# Red ordinary-validation evidence at the wave-26 exact final head", "",
        "Generated by `scripts/hosted_validation_w26_exactfinalhead_red_evidence.py`; do not edit by hand.", "",
        "This is red hosted validation evidence of the exact wave-26 integrated final head only. It is not container reproduction evidence, not third-party or independent execution, not release-order closure, not exact-final-head publication evidence for the release/HF artifacts, and not evidence for any other commit. No upload, tag, publication or owner decision occurred.", "",
        "| field | value |", "|---|---|",
        f"| run | `{binding['run']['id']}` |",
        f"| commit | `{binding['run']['commit']}` |",
        f"| conclusion | `{binding['run']['conclusion']}` |",
        f"| verdict | `{binding['verdict']}` |",
        f"| tests verdict | `{binding['tests_verdict']}` |",
        f"| jobs not succeeded | `{len(binding['jobs_not_succeeded'])}` |",
        f"| failing tests | `{len(binding['failing_tests'])}` |",
        f"| steps not passed | `{len(binding['steps_not_passed'])}` |",
        "| red validation evidence | `true` |",
        "| exact-final-head publication evidence | `false` |",
        "", "## Tier outcomes", "",
    ]
    for t in binding["tiers"]:
        if t["receipt_stored"]:
            lines.append(
                f"- `{t['tier']}`: tests green `{str(t['tests_green']).lower()}`, "
                f"{t['tests']['passed']} passed, {t['tests']['skipped']} skipped, "
                f"{t['steps']} steps, receipt `{t['sha256']}`"
            )
        else:
            lines.append(f"- `{t['tier']}`: no uploaded validation receipt is stored")
    lines += ["", "The counts and names are recomputed from the stored receipt bytes; none is transcribed by hand.", ""]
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
        return [f"stored red validation evidence cannot be read or judged: {exc}"]
    if binding.get("schema") != SCHEMA or binding.get("decision") != DECISION:
        bad.append("binding schema or decision mismatch")
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), None)
    bad += FT.run_integrity(run, PIN)
    if not run or run.get("conclusion") != "failure":
        bad.append("the pinned ordinary repro run is not completed failure evidence")
    if obs.get("commit") != EXACT_FINAL_HEAD or obs.get("pinned_run_id") != RUN_ID:
        bad.append("the observation does not pin the exact final-head commit and run")
    if obs.get("remote_head_of_branch_at_observation") != EXACT_FINAL_HEAD:
        bad.append("the observation was not made while the integrated branch pointed at the exact final head")
    full_name = Path(CI.ACTIONS_RECEIPTS["full"]).name
    if set(files) != {full_name}:
        bad.append("the stored receipt files are not exactly the full hosted validation receipt")
    for tier, dest in CI.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        if name in files:
            bad += FT.receipt_integrity(tier, files[name], PIN, content)
    if j.get("verdict") != "red" or binding.get("verdict") != "red":
        bad.append("the recomputed ordinary validation verdict is not red")
    if not j.get("failing_tests"):
        bad.append("the red validation evidence carries no failing test")
    if not j.get("jobs_not_succeeded"):
        bad.append("the red run shows no hosted validation job not succeeding")
    if not j.get("steps_not_passed"):
        bad.append("the red validation evidence carries no step not passed")
    tiers = {t.get("tier"): t for t in j.get("tiers") or []}
    if tiers.get("extended", {}).get("receipt_stored") is not False:
        bad.append("the extended tier unexpectedly has a stored receipt")
    if tiers.get("full", {}).get("receipt_stored") is not True:
        bad.append("the full tier does not have a stored receipt")
    if tiers.get("full", {}).get("tests_green") is not False:
        bad.append("the full-tier stored receipt is not test-red")
    counts = binding.get("counts_as") or {}
    for key, want in (
        ("completed_hosted_validation_run_evidence_at_exact_final_head", True),
        ("green_validation_evidence", False),
        ("red_validation_evidence", True),
        ("container_reproduction_evidence", False),
        ("exact_final_head_publication_evidence_for_release_artifacts", False),
        ("evidence_for_any_other_commit", False),
        ("independent_or_third_party_execution", False),
        ("release_order_closure", False),
        ("upload_tag_publication_or_owner_decision", False),
    ):
        if counts.get(key) is not want:
            bad.append(f"counts_as does not keep {key} {want}")
    boundary = binding.get("evidence_boundary") or {}
    for key in ("red_evidence_is_not_container_reproduction_evidence",
                "red_evidence_does_not_move_release_source_or_index_bytes",
                "red_evidence_is_not_exact_final_head_publication_evidence",
                "red_evidence_does_not_close_release_ordering_or_any_wave",
                "point_in_time_remote_head_observation_is_not_a_current_branch_claim"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    return sorted(set(bad))


def artifact_problems() -> list[str]:
    bad = []
    for path, label in ((OBS, "run observation"), (BINDING, "binding"), (README, "README")):
        if not path.is_file():
            bad.append(f"missing {label} at {path.relative_to(ROOT)}")
    full_path = RECEIPT_DIR / Path(CI.ACTIONS_RECEIPTS["full"]).name
    extended_path = RECEIPT_DIR / Path(CI.ACTIONS_RECEIPTS["extended"]).name
    if not full_path.is_file():
        bad.append(f"missing stored full-tier receipt at {full_path.relative_to(ROOT)}")
    if extended_path.exists():
        bad.append("an extended-tier receipt is present although the red intake state says none was uploaded")
    if bad:
        return bad
    try:
        expected = build_binding()
        got = load_json(BINDING)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"the red validation binding cannot be read or rebuilt: {exc}"]
    if got != expected:
        bad.append("EXACTFINALHEAD_RED_VALIDATION_BINDING.json is not the deterministic rendering of the stored inputs")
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
        bad.append("a red validation evidence artifact holds a home path")
    if EMAIL_RE.search(combined):
        bad.append("a red validation evidence artifact holds an unredacted e-mail address")
    return sorted(set(bad))


def cmd_collect(a) -> int:
    try:
        branch = gh_api(f"/repos/{CI.REPO}/branches/{BRANCH}")
        remote_head = ((branch.get("commit") or {}).get("sha"))
        obs, files = FT.collect(PIN, gh_api, gh_download, remote_head, utcnow(), wave=None)
        content = CI.content_tree_sha256(EXACT_FINAL_HEAD)
        j = FT.judge(obs["runs"], files, PIN, content)
        if j["verdict"] != "red":
            print("collect: refused: the pinned ordinary validation run is not completed red evidence", file=sys.stderr)
            return 2
    except (FT.Refused, RuntimeError, json.JSONDecodeError) as exc:
        problems = exc.problems if isinstance(exc, FT.Refused) else [str(exc)]
        for p in problems:
            print("collect: refused: " + p, file=sys.stderr)
        print("collect: nothing was written", file=sys.stderr)
        return 3
    obs = privacy_sanitized(obs)
    obs["privacy_redaction"] = "e-mail addresses in this selected API observation are redacted; validation receipt files themselves are stored byte-for-byte"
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
    print(f"collect: stored red ordinary-validation evidence of run {RUN_ID} at {EXACT_FINAL_HEAD[:12]}; never container, publication, closure or owner evidence")
    return 0


def cmd_write(a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING} and {README}; no network or validation run")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for x in bad:
        print("hosted_validation_w26_exactfinalhead_red_evidence check: " + x, file=sys.stderr)
    if bad:
        return 1
    print("hosted_validation_w26_exactfinalhead_red_evidence check: ok: completed ordinary hosted validation "
          f"run {RUN_ID} is byte-stored red evidence at {EXACT_FINAL_HEAD[:12]} with the full-tier receipt stored and the extended receipt absent; "
          "never container, publication, release-closure, other-commit or owner evidence")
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
