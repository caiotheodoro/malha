"""Terminal-green wave-25 validation evidence and successor-report cascade control (D338).

    uv run python scripts/terminalgreen_validation_cascade.py collect
    uv run python scripts/terminalgreen_validation_cascade.py write
    uv run python scripts/terminalgreen_validation_cascade.py check
    uv run python scripts/terminalgreen_validation_cascade.py validate-doc --document READY.md

`collect` is the only network/download command. It stores the completed green `repro`
workflow run `48049938119` of the exact wave-25 integration head byte-for-byte through the
existing final-head intake rules. `write`/`check` are offline. `validate-doc` is the
successor-report control: a readiness, closure or successor-validation document that uses
this evidence must cite the terminal binding and must not present the integration report's
cutoff-pending state as the current state.

This is exact-head hosted validation evidence only. It does not close wave 17 or wave 25,
does not transfer receipt slots, does not repair release ordering, and is not container,
third-party, independent-operator, owner, adjudication, publication or upload evidence.
The external wave-25 integration report is copied only as a normalized evidence input and
is never edited in place.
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
DECISION = "D338"
LANE = "terminalgreen-integration-report-cascade-update"
BRANCH = "hillclimb/w25-integrated-malha"
FINAL_HEAD = "888beb69f653aeb1b3b4a30112df14af17df563c"
RUN_ID = 48049938119
PIN = {"branch": BRANCH, "final_head": FINAL_HEAD, "run_id": RUN_ID, "disclosed_in": DECISION}
OUT_DIR = ROOT / "results" / "repro" / "terminal_validation_w25_green"
OBS = OUT_DIR / "final_push_observation.json"
RECEIPT_DIR = OUT_DIR / "final_push"
BINDING = OUT_DIR / "TERMINAL_GREEN_VALIDATION_BINDING.json"
CONTROL = OUT_DIR / "TERMINAL_VALIDATION_CASCADE_CONTROL.json"
README = OUT_DIR / "README.md"
ADDENDUM = ROOT / "docs" / "W25_TERMINAL_GREEN_VALIDATION_CASCADE.md"
SOURCE_DIR = OUT_DIR / "sources"
W25_INTEGRATION = SOURCE_DIR / "w25_integration.normalized.md"
W25_VERIFIER = SOURCE_DIR / "w25_verifier.normalized.md"
BINDING_REPO_PATH = "results/repro/terminal_validation_w25_green/TERMINAL_GREEN_VALIDATION_BINDING.json"
CONTROL_REPO_PATH = "results/repro/terminal_validation_w25_green/TERMINAL_VALIDATION_CASCADE_CONTROL.json"
BINDING_SCHEMA = "malha-terminal-green-validation-w25/1"
CONTROL_SCHEMA = "malha-terminal-validation-cascade-control/1"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME_PATH_RE = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\?Users\\?)[A-Za-z0-9._\-]+")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FT = _load("final_head_tests_for_terminalgreen_w25", ROOT / "results" / "ci" / "final_head_tests.py")
CI = FT.ci


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256(path.read_bytes())


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def privacy_sanitized(obj):
    if isinstance(obj, str):
        return EMAIL_RE.sub("[redacted-email]", obj)
    if isinstance(obj, list):
        return [privacy_sanitized(x) for x in obj]
    if isinstance(obj, dict):
        return {k: privacy_sanitized(v) for k, v in obj.items()}
    return obj


def normalize_report_text(text: str) -> str:
    text = HOME_PATH_RE.sub("<normalized-home>", text)
    return EMAIL_RE.sub("[email-redacted]", text)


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


def judged() -> tuple[dict, dict[str, bytes], str, dict]:
    obs = load_json(OBS)
    files = receipt_files()
    content = CI.content_tree_sha256(FINAL_HEAD)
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
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), {})
    return {
        "schema": BINDING_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "what": "offline binding of the terminal green ordinary repro validation run at the exact wave-25 integration head",
        "generator": {"path": "scripts/terminalgreen_validation_cascade.py",
                      "sha256": sha256((ROOT / "scripts" / "terminalgreen_validation_cascade.py").read_bytes())},
        "observation": {
            "path": rel(OBS), "sha256": sha256_file(OBS),
            "observed_at_utc": obs.get("observed_at_utc"),
            "remote_head_of_branch_at_observation": obs.get("remote_head_of_branch_at_observation"),
        },
        "run": {"id": RUN_ID, "commit": FINAL_HEAD, "branch": BRANCH,
                "workflow_file": CI.WORKFLOW_FILE,
                "status": run.get("status"), "conclusion": run.get("conclusion"),
                "created_at": run.get("created_at"), "updated_at": run.get("updated_at"),
                "jobs": [{"name": job.get("name"), "conclusion": job.get("conclusion")}
                         for job in run.get("jobs", [])]},
        "content_tree_sha256_at_final_head": content,
        "verdict": j.get("verdict"),
        "tests_verdict": j.get("tests_verdict"),
        "jobs_not_succeeded": j.get("jobs_not_succeeded"),
        "other_runs_of_the_commit_not_green": j.get("other_runs_of_the_commit_not_green"),
        "failing_tests": j.get("failing_tests"),
        "steps_not_passed": j.get("steps_not_passed"),
        "tiers": tiers,
        "counts_as": {
            "terminal_exact_head_hosted_validation_evidence": True,
            "green_validation_evidence": j.get("verdict") == "green",
            "red_validation_evidence": False,
            "evidence_only_for_the_named_commit_and_content_hash": True,
            "wave17_closure_evidence": False,
            "wave25_closure_evidence": False,
            "release_ordering_or_receipt_slot_transfer_evidence": False,
            "container_reproduction_evidence": False,
            "third_party_or_independent_operator_evidence": False,
            "owner_decision_or_adjudication_evidence": False,
            "publication_upload_or_release_evidence": False,
        },
        "evidence_boundary": {
            "terminal_green_replaces_only_the_cutoff_pending_validation_state": True,
            "the_original_cutoff_report_remains_unchanged_and_historically_accurate": True,
            "green_validation_is_not_wave_closure": True,
            "green_validation_is_not_container_or_third_party_reproduction": True,
            "point_in_time_remote_head_observation_is_not_a_current_branch_claim": True,
        },
        "reading": [
            "The exact wave-25 integration head has terminal green hosted validation evidence in both tiers.",
            "This supersedes only a current-status reading of the original report's cutoff-pending validation paragraph; it does not revise that report or make it retroactively false.",
            "Every unrelated openness boundary remains exactly as narrow as the evidence it names.",
        ],
    }


# --------------------------------------------------------------- successor-document control

PENDING_PATTERNS = [
    re.compile(r"\b(?:is|are|remains?|still|currently)\s+(?:in\s+progress|pending|queued|running)\b", re.IGNORECASE),
    re.compile(r"\bvalidation\s+(?:is\s+|remains?\s+|still\s+)?(?:pending|in\s+progress)\b", re.IGNORECASE),
    re.compile(r"\bno\s+terminal\s+(?:green\s+or\s+red\s+|green\s+|red\s+)?claim\s+is\s+made\b", re.IGNORECASE),
    re.compile(r"\bterminal\s+exact\s+validation\s+remains?\s+required\b", re.IGNORECASE),
    re.compile(r"\bawaiting\s+(?:terminal\s+)?validation\b", re.IGNORECASE),
]
HISTORICAL_MARKERS = (
    "cutoff", "initial writing", "original wave-25 integration report", "original report",
    "external report", "historical", "was accurate", "postdates", "superseded",
    "no longer current", "2026-12-08T11:46:07Z",
)
OVERCLAIM_PATTERNS = [
    ("wave17_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+17\b|\bwave[-\s]+17\s+is\s+closed\b", re.IGNORECASE)),
    ("wave25_closure_overclaim", re.compile(r"\b(?:closes?|closed)\s+wave[-\s]+25\b|\bwave[-\s]+25\s+is\s+closed\b", re.IGNORECASE)),
    ("release_closure_overclaim", re.compile(r"\brelease\s+(?:ordering\s+)?is\s+closed\b|\brelease\s+closure\s+(?:is\s+)?(?:done|complete)\b", re.IGNORECASE)),
    ("third_party_overclaim", re.compile(r"\bthird[- ]party\s+(?:validation|execution|replication)\s+(?:evidence\s+)?(?:exists|is\s+established)\b", re.IGNORECASE)),
    ("independent_operator_overclaim", re.compile(r"\bindependent[- ]operator\s+evidence\s+exists\b", re.IGNORECASE)),
]


def markdown_lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def negated_near(line: str, start: int) -> bool:
    prefix = line[max(0, start - 48):start].lower()
    return bool(re.search(r"\b(?:no|not|never|does\s+not|did\s+not|without)\b", prefix))


def stale_pending_lines(text: str) -> list[str]:
    bad = []
    for line in markdown_lines(text):
        lower = line.lower()
        historical = any(marker in lower for marker in HISTORICAL_MARKERS)
        for pattern in PENDING_PATTERNS:
            if pattern.search(line) and not historical:
                bad.append(line)
                break
    return bad


def overclaim_lines(text: str) -> list[dict]:
    bad = []
    for line in markdown_lines(text):
        for label, pattern in OVERCLAIM_PATTERNS:
            m = pattern.search(line)
            if m and not negated_near(line, m.start()):
                bad.append({"problem": label, "line": line})
    return bad


def validate_readiness_document(text: str) -> dict:
    """Lint one successor readiness/closure document against the terminal-green cascade.

    This is a reporting control, not a scientific adjudicator. A document that uses the
    wave-25 exact-head validation state must name the exact run and commit, cite the
    terminal binding, state completion/success, and keep the original cutoff-pending text
    explicitly historical. It must not turn validation green into wave closure, release
    closure, third-party or independent-operator evidence.
    """
    problems = []
    names_subject = str(RUN_ID) in text or FINAL_HEAD in text
    if not names_subject:
        problems.append("successor_document_does_not_name_terminal_run_or_exact_head")
    if str(RUN_ID) not in text:
        problems.append("terminal_run_id_missing")
    if FINAL_HEAD not in text:
        problems.append("exact_head_missing")
    if BINDING_REPO_PATH not in text:
        problems.append("terminal_green_binding_not_cited")
    lower = text.lower()
    if "terminal green" not in lower and not ("completed" in lower and "success" in lower):
        problems.append("terminal_completed_success_state_missing")
    if "both" in lower and "tier" in lower and "success" not in lower:
        problems.append("both_tier_success_state_malformed")
    stale = stale_pending_lines(text)
    if stale:
        problems.append("cutoff_pending_state_repeated_as_current")
    overclaims = overclaim_lines(text)
    if overclaims:
        problems += sorted({row["problem"] for row in overclaims})
    return {
        "schema": "malha-terminal-validation-readiness-doc-lint/1",
        "subject": {"run_id": RUN_ID, "final_head": FINAL_HEAD, "binding": BINDING_REPO_PATH},
        "stale_pending_lines": stale,
        "overclaim_lines": overclaims,
        "problems": sorted(set(problems)),
        "holds": not problems,
    }


def heading_section(text: str, needle: str) -> str:
    lines = text.splitlines()
    start = None
    level = 0
    wanted = needle.lower()
    for i, line in enumerate(lines):
        if line.startswith("#") and wanted in line.lower():
            start = i + 1
            level = len(line) - len(line.lstrip("#"))
            break
    if start is None:
        return ""
    end = len(lines)
    for i in range(start, len(lines)):
        if lines[i].startswith("#"):
            here = len(lines[i]) - len(lines[i].lstrip("#"))
            if here <= level:
                end = i
                break
    return "\n".join(lines[start:end])


def parse_numbered_findings(text: str) -> dict[int, str]:
    section = heading_section(text, "## Nonblocking findings")
    rows = {}
    current = None
    for line in section.splitlines():
        m = re.match(r"^(\d+)\.\s+(.*\S)\s*$", line)
        if m:
            current = int(m.group(1))
            rows[current] = m.group(2).strip()
        elif current is not None and line.startswith((" ", "\t")) and line.strip():
            rows[current] += " " + line.strip()
    return rows


def source_rows() -> dict:
    return {
        "wave25_integration_report_normalized_copy": {"path": rel(W25_INTEGRATION), "sha256": sha256_file(W25_INTEGRATION)},
        "wave25_verifier_report_normalized_copy": {"path": rel(W25_VERIFIER), "sha256": sha256_file(W25_VERIFIER)},
    }


def render_addendum(binding: dict) -> str:
    tiers = binding["tiers"]
    lines = [
        "# Wave-25 terminal-green validation cascade",
        "",
        "Generated by `scripts/terminalgreen_validation_cascade.py`; do not edit by hand.",
        "",
        "## Terminal evidence successor state",
        "",
        (f"Hosted validation run `{RUN_ID}` of exact wave-25 integration head `{FINAL_HEAD}` "
         "is terminal green: the run is completed with conclusion success, and both hosted "
         "tiers are successful. The machine-readable binding is "
         f"`{BINDING_REPO_PATH}`; the successor-document control is `{CONTROL_REPO_PATH}`."),
        "",
        "| tier | tests collected | passed | skipped | failed or errored | steps not passed |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for tier in tiers:
        t = tier.get("tests") or {}
        failed = len(t.get("failed", [])) + len(t.get("errors", []))
        lines.append(
            f"| {tier.get('tier')} | {t.get('collected')} | {t.get('passed')} | {t.get('skipped')} | "
            f"{failed} | {len(tier.get('steps_not_passed') or [])} |"
        )
    lines += [
        "",
        "The counts above are rendered from the stored receipt bytes by the binding program; none is transcribed into this document by hand.",
        "",
        "## Relation to the original integration report",
        "",
        ("The external wave-25 integration report remains unchanged. Its validation paragraph was "
         "accurate at its explicit cutoff: the run had not terminated then. That cutoff-pending "
         "state is historical evidence about the report timestamp, not the current validation "
         "state. A successor readiness, closure or integration document must therefore cite the "
         "terminal binding above rather than repeat the old cutoff state as current."),
        "",
        "## Mandatory successor-document contract",
        "",
        f"- name run `{RUN_ID}` and exact head `{FINAL_HEAD}`;",
        f"- cite `{BINDING_REPO_PATH}`;",
        "- state that the run completed successfully / is terminal green;",
        "- quote the original cutoff-pending wording only with explicit historical cutoff attribution in the same sentence or row;",
        "- do not claim wave-17 closure, wave-25 closure, release closure, receipt-slot transfer, container reproduction, third-party execution, independent-operator evidence, owner adjudication, publication or upload from this validation evidence.",
        "",
        "Run the lint before citing this state in a successor document:",
        "",
        "```sh",
        "uv run python scripts/terminalgreen_validation_cascade.py validate-doc --document PATH",
        "```",
        "",
        "The machine lint is deliberately narrow. It detects missing citations, missing terminal-success facts, unmarked current-pending wording and several explicit overclaims; a person still judges whether surrounding prose is substantively accurate. It is a successor-document rule, not a retroactive judgment that the original cutoff report was false.",
        "",
        "## Boundary",
        "",
        ("This terminal-green evidence is exact-head hosted validation evidence only. It does not close "
         "wave 17 or wave 25, does not transfer receipt slots or release ordering, does not erase "
         "wave-24 red evidence, and is not container, third-party, independent-operator, owner, "
         "adjudication, publication, tag or upload evidence. No external report was edited in place."),
    ]
    return "\n".join(lines) + "\n"


def synthetic_successor_document() -> str:
    return (
        f"Successor validation note: run `{RUN_ID}` of `{FINAL_HEAD}` is terminal green; "
        f"it completed with conclusion success. Evidence: `{BINDING_REPO_PATH}`.\n"
    )


def negative_controls(positive_text: str) -> dict:
    minimal = synthetic_successor_document()
    stale = minimal + "\nExact validation is still in progress and no terminal green claim is made.\n"
    missing_citation = minimal.replace(BINDING_REPO_PATH, "results/repro/terminal_validation_w25_green/ABSENT.json")
    missing_success = minimal.replace("terminal green; it completed with conclusion success", "terminal validation evidence")
    wrong_head = minimal.replace(FINAL_HEAD, "0" * 40)
    closure = minimal + "\nThis closes wave 17.\n"
    rows = {
        "current_pending_wording_is_refused": validate_readiness_document(stale),
        "missing_binding_citation_is_refused": validate_readiness_document(missing_citation),
        "missing_terminal_success_is_refused": validate_readiness_document(missing_success),
        "wrong_or_missing_exact_head_is_refused": validate_readiness_document(wrong_head),
        "wave17_closure_overclaim_is_refused": validate_readiness_document(closure),
    }
    return {
        "rows": rows,
        "holds": (
            "cutoff_pending_state_repeated_as_current" in rows["current_pending_wording_is_refused"]["problems"]
            and "terminal_green_binding_not_cited" in rows["missing_binding_citation_is_refused"]["problems"]
            and "terminal_completed_success_state_missing" in rows["missing_terminal_success_is_refused"]["problems"]
            and "exact_head_missing" in rows["wrong_or_missing_exact_head_is_refused"]["problems"]
            and "wave17_closure_overclaim" in rows["wave17_closure_overclaim_is_refused"]["problems"]
        ),
    }


def build_control(binding: dict, addendum_text: str) -> dict:
    integration = W25_INTEGRATION.read_text()
    verifier = W25_VERIFIER.read_text()
    validation_section = heading_section(integration, "### Exact validation rerun")
    findings = parse_numbered_findings(verifier)
    positive = validate_readiness_document(addendum_text)
    control = {
        "schema": CONTROL_SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": "scripts/terminalgreen_validation_cascade.py",
        "status": "post_hoc_terminal_validation_reporting_control",
        "what": "terminal-green wave-25 validation evidence plus a machine lint that stops successor readiness documents from repeating the original cutoff-pending state as current",
        "inputs": source_rows(),
        "terminal_evidence_binding": {
            "path": BINDING_REPO_PATH,
            "sha256": sha256(json_text(binding).encode()),
            "schema": binding.get("schema"),
            "run_id": RUN_ID,
            "final_head": FINAL_HEAD,
            "verdict": binding.get("verdict"),
            "tests_verdict": binding.get("tests_verdict"),
        },
        "original_wave25_integration_report_reading": {
            "exact_validation_rerun_section_present": bool(validation_section),
            "mentions_run_id": str(RUN_ID) in validation_section,
            "mentions_report_cutoff": "2026-12-08T11:46:07Z" in validation_section,
            "mentions_jobs_still_in_progress_at_cutoff": "were still in progress" in validation_section,
            "makes_no_terminal_claim_at_cutoff": "No terminal green or red claim is made" in validation_section,
            "exact_cutoff_section_excerpt": validation_section,
            "edited_in_place": False,
        },
        "wave25_verifier_reading": {
            "terminal_green_section_present": bool(heading_section(verifier, "## Exact final-head validation is now terminal green")),
            "nonblocking_finding_10_exact_text": findings.get(10),
            "finding_10_requires_successor_terminal_state": "must use the terminal green run" in (findings.get(10) or ""),
        },
        "successor_document_contract": {
            "validator": "scripts/terminalgreen_validation_cascade.py validate-doc --document PATH",
            "required_citation": BINDING_REPO_PATH,
            "required_run_id": RUN_ID,
            "required_final_head": FINAL_HEAD,
            "pending_wording_must_be_explicitly_historical": True,
            "machine_does_not_judge_substantive_readiness": True,
        },
        "generated_addendum_positive_control": positive,
        "negative_controls": negative_controls(addendum_text),
        "execution_boundary": {
            "network_or_download_during_write_or_check": False,
            "network_or_download_during_validate_doc": False,
            "collect_is_the_only_network_command": True,
            "episode_run": False,
            "world_built": False,
            "model_or_provider_called": False,
            "frozen_file_or_sealed_input_edited": False,
            "original_wave25_integration_report_edited_in_place": False,
            "owner_decision_made": False,
            "wave17_or_wave25_closed": False,
            "release_tag_upload_publication_or_pull_request": False,
        },
        "limits": [
            "the document lint is a reporting tripwire, not a verdict that a readiness document is substantively correct",
            "the terminal green run is exact-head hosted validation evidence only and does not close any wave or release boundary",
            "normalized report copies are evidence inputs; the external originals are not edited",
        ],
    }
    guards = [
        ("terminal_binding_is_green_exact_head_evidence",
         binding.get("verdict") == "green" and binding.get("run", {}).get("commit") == FINAL_HEAD
         and binding.get("run", {}).get("id") == RUN_ID,
         "the stored receipts and Actions observation recompute to terminal green at the exact wave-25 integration head"),
        ("original_report_cutoff_pending_state_is_machine_visible",
         all(control["original_wave25_integration_report_reading"][k] for k in (
             "exact_validation_rerun_section_present", "mentions_run_id", "mentions_report_cutoff",
             "mentions_jobs_still_in_progress_at_cutoff", "makes_no_terminal_claim_at_cutoff")),
         "the original pending state is preserved as historical cutoff evidence rather than rewritten"),
        ("verifier_nonblocking_10_is_machine_visible",
         bool(control["wave25_verifier_reading"]["nonblocking_finding_10_exact_text"])
         and control["wave25_verifier_reading"]["finding_10_requires_successor_terminal_state"],
         "the verifier's successor-terminal-state instruction is anchored in an exact input copy"),
        ("generated_addendum_passes_the_successor_document_lint",
         positive["holds"] is True,
         "the generated successor guidance itself cites the terminal binding and does not present cutoff-pending wording as current"),
        ("negative_controls_refuse_stale_missing_or_overclaiming_documents",
         control["negative_controls"]["holds"] is True,
         "current-pending, missing-citation, missing-terminal-success, wrong-head and closure-overclaim mutations fail"),
    ]
    control["guards"] = {
        "report": [{"id": gid, "holds": bool(holds), "what": what} for gid, holds, what in guards],
        "route": "a failed guard requires a dated decision entry and regeneration, not silent prose repair",
    }
    return control


def render_readme(binding: dict) -> str:
    lines = [
        "# Terminal green validation evidence at the wave-25 integration head", "",
        "Generated by `scripts/terminalgreen_validation_cascade.py`; do not edit by hand.", "",
        "This is terminal green exact-head hosted validation evidence only. It is not wave closure, release closure, container reproduction, third-party execution, independent-operator evidence, owner adjudication, publication or upload evidence.", "",
        "| field | value |", "|---|---|",
        f"| run | `{binding['run']['id']}` |",
        f"| commit | `{binding['run']['commit']}` |",
        f"| status | `{binding['run']['status']}` |",
        f"| conclusion | `{binding['run']['conclusion']}` |",
        f"| verdict | `{binding['verdict']}` |",
        f"| tests verdict | `{binding['tests_verdict']}` |",
        f"| jobs not succeeded | `{len(binding['jobs_not_succeeded'])}` |",
        f"| failing tests | `{len(binding['failing_tests'])}` |",
        f"| binding | `{BINDING_REPO_PATH}` |",
        f"| cascade control | `{CONTROL_REPO_PATH}` |",
        "", "## Tier facts recomputed from stored receipts", "",
        "| tier | collected | passed | skipped | failed/errors | steps not passed |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for tier in binding["tiers"]:
        t = tier.get("tests") or {}
        lines.append(f"| {tier.get('tier')} | {t.get('collected')} | {t.get('passed')} | {t.get('skipped')} | "
                     f"{len(t.get('failed', [])) + len(t.get('errors', []))} | {len(tier.get('steps_not_passed') or [])} |")
    lines += ["", "The original wave-25 integration report's cutoff-pending paragraph remains unchanged and historical; successor readiness documents must use this terminal state.", ""]
    return "\n".join(lines)


def write_outputs() -> None:
    binding = build_binding()
    addendum = render_addendum(binding)
    control = build_control(binding, addendum)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BINDING.write_text(json_text(binding))
    CONTROL.write_text(json_text(control))
    README.write_text(render_readme(binding))
    ADDENDUM.write_text(addendum)


# --------------------------------------------------------------- checking


def semantic_problems(binding: dict) -> list[str]:
    bad = []
    try:
        obs, files, content, j = judged()
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"stored terminal green evidence cannot be read or judged: {exc}"]
    if binding.get("schema") != BINDING_SCHEMA or binding.get("decision") != DECISION:
        bad.append("binding schema or decision mismatch")
    run = next((r for r in obs.get("runs") or [] if r.get("id") == RUN_ID), None)
    bad += FT.run_integrity(run, PIN)
    if not run or run.get("conclusion") != "success":
        bad.append("the pinned repro run is not completed success evidence")
    if obs.get("commit") != FINAL_HEAD or obs.get("pinned_run_id") != RUN_ID:
        bad.append("the observation does not pin the exact wave-25 integration head and terminal run")
    if obs.get("remote_head_of_branch_at_observation") != FINAL_HEAD:
        bad.append("the observation was not made while the wave-25 integration branch pointed at the exact head")
    expected = {Path(dest).name for dest in CI.ACTIONS_RECEIPTS.values()}
    if set(files) != expected:
        bad.append("the stored receipt files are not exactly the extended and full hosted validation receipts")
    for tier, dest in CI.ACTIONS_RECEIPTS.items():
        name = Path(dest).name
        if name in files:
            bad += FT.receipt_integrity(tier, files[name], PIN, content)
    if j.get("verdict") != "green" or binding.get("verdict") != "green":
        bad.append("the recomputed ordinary validation verdict is not green")
    if j.get("tests_verdict") != "green" or binding.get("tests_verdict") != "green":
        bad.append("the recomputed test verdict is not green")
    if j.get("failing_tests"):
        bad.append("terminal green evidence has failing tests")
    if j.get("steps_not_passed"):
        bad.append("terminal green evidence has a step not passed")
    if set(j.get("jobs_not_succeeded") or []):
        bad.append("a hosted validation job did not succeed")
    counts = binding.get("counts_as") or {}
    for key, want in (
        ("terminal_exact_head_hosted_validation_evidence", True),
        ("green_validation_evidence", True),
        ("red_validation_evidence", False),
        ("evidence_only_for_the_named_commit_and_content_hash", True),
        ("wave17_closure_evidence", False),
        ("wave25_closure_evidence", False),
        ("release_ordering_or_receipt_slot_transfer_evidence", False),
        ("container_reproduction_evidence", False),
        ("third_party_or_independent_operator_evidence", False),
        ("owner_decision_or_adjudication_evidence", False),
        ("publication_upload_or_release_evidence", False),
    ):
        if counts.get(key) is not want:
            bad.append(f"counts_as does not keep {key} {want}")
    boundary = binding.get("evidence_boundary") or {}
    for key in ("terminal_green_replaces_only_the_cutoff_pending_validation_state",
                "the_original_cutoff_report_remains_unchanged_and_historically_accurate",
                "green_validation_is_not_wave_closure",
                "green_validation_is_not_container_or_third_party_reproduction",
                "point_in_time_remote_head_observation_is_not_a_current_branch_claim"):
        if boundary.get(key) is not True:
            bad.append(f"evidence boundary does not keep {key} true")
    return sorted(set(bad))


def artifact_problems() -> list[str]:
    bad = []
    for path, label in ((OBS, "run observation"), (BINDING, "binding"), (CONTROL, "cascade control"),
                        (README, "README"), (ADDENDUM, "addendum"),
                        (W25_INTEGRATION, "normalized integration report copy"),
                        (W25_VERIFIER, "normalized verifier report copy")):
        if not path.is_file():
            bad.append(f"missing {label} at {path.relative_to(ROOT)}")
    for dest in CI.ACTIONS_RECEIPTS.values():
        path = RECEIPT_DIR / Path(dest).name
        if not path.is_file():
            bad.append(f"missing stored receipt at {path.relative_to(ROOT)}")
    if bad:
        return bad
    try:
        expected_binding = build_binding()
        expected_addendum = render_addendum(expected_binding)
        expected_control = build_control(expected_binding, expected_addendum)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        return [f"the terminal green cascade cannot be read or rebuilt: {exc}"]
    if load_json(BINDING) != expected_binding:
        bad.append("TERMINAL_GREEN_VALIDATION_BINDING.json is not the deterministic rendering of the stored inputs")
    if load_json(CONTROL) != expected_control:
        bad.append("TERMINAL_VALIDATION_CASCADE_CONTROL.json is not the deterministic rendering of the stored inputs")
    if README.read_text() != render_readme(expected_binding):
        bad.append("README.md is not the deterministic rendering of the binding")
    if ADDENDUM.read_text() != expected_addendum:
        bad.append("the docs cascade addendum is not the deterministic rendering of the binding")
    obs = load_json(OBS)
    stored = {x.get("path"): x for x in obs.get("receipts") or []}
    for name, data in receipt_files().items():
        meta = stored.get(name) or {}
        if meta.get("sha256") != sha256(data):
            bad.append(f"{name} is not the byte file whose hash is pinned in the observation")
        if not str(meta.get("artifact_zip_digest") or "").startswith("sha256:"):
            bad.append(f"{name} lacks the artifact zip digest recorded at intake")
    bad += semantic_problems(expected_binding)
    for row in expected_control.get("guards", {}).get("report", []):
        if not row.get("holds"):
            bad.append(f"cascade guard does not hold: {row.get('id')}")
    combined = "".join(p.read_text() for p in [OBS, BINDING, CONTROL, README, ADDENDUM,
                                               W25_INTEGRATION, W25_VERIFIER]
                       + sorted(RECEIPT_DIR.glob("*.json")))
    if "/home/" in combined or "/Users/" in combined:
        bad.append("a terminal validation cascade artifact holds a home path")
    if EMAIL_RE.search(combined):
        bad.append("a terminal validation cascade artifact holds an unredacted e-mail address")
    return sorted(set(bad))


# --------------------------------------------------------------- commands


def cmd_ingest_sources(a) -> int:
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    W25_INTEGRATION.write_text(normalize_report_text(a.integration_report.read_text()))
    W25_VERIFIER.write_text(normalize_report_text(a.verifier_report.read_text()))
    print("ingest-sources: normalized evidence copies written; originals at external paths were not edited")
    return 0


def cmd_collect(a) -> int:
    try:
        branch = gh_api(f"/repos/{CI.REPO}/branches/{BRANCH}")
        remote_head = ((branch.get("commit") or {}).get("sha"))
        obs, files = FT.collect(PIN, gh_api, gh_download, remote_head, utcnow(), wave=None)
        content = CI.content_tree_sha256(FINAL_HEAD)
        j = FT.judge(obs["runs"], files, PIN, content)
        if j["verdict"] != "green":
            print("collect: refused: the pinned validation run is not terminal green", file=sys.stderr)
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
    print(f"collect: stored terminal green validation evidence of run {RUN_ID} at {FINAL_HEAD[:12]}; never closure/container/third-party evidence")
    return 0


def cmd_write(a) -> int:
    write_outputs()
    print(f"write: wrote {BINDING}, {CONTROL}, {README} and {ADDENDUM}; no network or validation run")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for x in bad:
        print("terminalgreen_validation_cascade check: " + x, file=sys.stderr)
    if bad:
        return 1
    binding = load_json(BINDING)
    print("terminalgreen_validation_cascade check: ok: terminal green exact-head hosted validation "
          f"run {RUN_ID} is byte-stored at {FINAL_HEAD[:12]}; "
          f"{len(binding['failing_tests'])} failing tests; successor-report pending-state control current")
    return 0


def cmd_validate_doc(a) -> int:
    result = validate_readiness_document(a.document.read_text())
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["holds"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ing = sub.add_parser("ingest-sources", help="write privacy-normalized evidence copies of the external wave-25 reports")
    ing.add_argument("--integration-report", type=Path, required=True)
    ing.add_argument("--verifier-report", type=Path, required=True)
    ing.set_defaults(fn=cmd_ingest_sources)
    sub.add_parser("collect", help="download/store the terminal green run and receipts; network").set_defaults(fn=cmd_collect)
    sub.add_parser("write", help="rerender binding/control/docs offline").set_defaults(fn=cmd_write)
    sub.add_parser("check", help="offline byte and semantic check").set_defaults(fn=cmd_check)
    val = sub.add_parser("validate-doc", help="lint one successor readiness/closure document")
    val.add_argument("--document", type=Path, required=True)
    val.set_defaults(fn=cmd_validate_doc)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
