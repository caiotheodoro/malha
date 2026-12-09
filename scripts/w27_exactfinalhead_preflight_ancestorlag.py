"""Wave-27 exact-final-head/release, arXiv-preflight and ancestor-lag binding (D362).

This generator reads only committed local bytes and immutable git objects.  It
joins three measurements without turning any of them into publication evidence:

* the release/HF indexes stored at the exact wave-27 integrated head still name
  the ancestor source commit;
* the terminal hosted validation evidence of that head is green in both tiers,
  byte-stored by the D362 intake, and scoped to that commit only; and
* the arXiv preflight residual observations are dispositioned as intentional
  packaging/provenance boundaries, a repaired machine-measurement defect, or
  the still-visible hyphen/minus cosmetic defect.

It rebuilds nothing, uploads nothing, tags nothing, submits nothing and makes
no owner decision.  The network intake of the hosted evidence is a separate
command implemented by `scripts/hosted_validation_w27_exactfinalhead_green_evidence.py`;
this script itself contacts no network.

    uv run python scripts/w27_exactfinalhead_preflight_ancestorlag.py build
    uv run python scripts/w27_exactfinalhead_preflight_ancestorlag.py check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_exact_finalhead_alignment as aln

SCRIPT = "scripts/w27_exactfinalhead_preflight_ancestorlag.py"
SCHEMA = "malha-w27-exactfinalhead-preflight-ancestorlag/1"
DECISION = "D362"
LANE = "hfexacthead-preflight-ancestorlag-endgame"
W27_HEAD = "758b382ee96fedc8392300fed3824c673b568267"
EXPECTED_SOURCE = "ff47424db0b703f8fad47f864426ba9cdaf36010"
GREEN_REL = "results/repro/hosted_validation_w27_exactfinalhead_green/EXACTFINALHEAD_GREEN_VALIDATION_BINDING.json"
PREFLIGHT_REL = "paper/arxiv/PREFLIGHT.json"
REPORT_REL = "results/release/w27_exactfinalhead_preflight_ancestorlag.json"
DOC_REL = "docs/W27_EXACTFINALHEAD_PREFLIGHT_ANCESTORLAG.md"
REPORT = ROOT / REPORT_REL
DOC = ROOT / DOC_REL
SECRET_SHAPE = re.compile(
    r"\bhf_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)

LINK_CHECK = "PDF link annotations: object-stream-aware scan finds hyperlinks (pdfTeX would warn of a missing destination, and the log has no warning)"
MACRO_CHECK = "generated macros defined and not used by the source (they print nothing; the arXiv package omits them)"
RELEASE_CHECK = "release indexes: files under paper/ that differ from the commit each index was built from (an index describes its own commit; a non-empty list means the paper bundle it hashes is not this paper)"
HYPHEN_CHECK = "typography: negative numbers set with a hyphen instead of a minus sign, by page (all inside generated tables; the prose macros use a minus)"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj: Any) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


def load_json(rel: str) -> dict[str, Any]:
    return json.loads((ROOT / rel).read_text())


def file_fact(rel: str) -> dict[str, Any]:
    data = (ROOT / rel).read_bytes()
    return {"path": rel, "sha256": sha256(data), "bytes": len(data)}


def scan_secrets(obj: Any) -> list[str]:
    text = obj if isinstance(obj, str) else json.dumps(obj, sort_keys=True, ensure_ascii=False)
    return sorted(set(SECRET_SHAPE.findall(text)))


def preflight_state() -> dict[str, Any]:
    report = load_json(PREFLIGHT_REL)
    rows = {row["check"]: row for row in report.get("checks") or []}
    triage = {row["check"]: row for row in (report.get("facts") or {}).get("observation_triage") or []}
    missing = [check for check in (LINK_CHECK, MACRO_CHECK, RELEASE_CHECK, HYPHEN_CHECK) if check not in rows or check not in triage]
    if missing:
        raise SystemExit("preflight is missing expected residual rows: " + ", ".join(missing))

    def row_state(check: str) -> dict[str, Any]:
        row = rows[check]
        tr = triage[check]
        detail = row.get("detail")
        if check == LINK_CHECK:
            detail_summary = {
                "link_annotations": (detail or {}).get("link_annotations"),
                "object_streams_seen": (detail or {}).get("object_streams_seen"),
                "compressed_objects_scanned": (detail or {}).get("compressed_objects_scanned"),
                "object_stream_errors": (detail or {}).get("object_stream_errors"),
            }
        elif check == HYPHEN_CHECK:
            detail_summary = {
                "hyphen": (detail or {}).get("hyphen"),
                "minus": (detail or {}).get("minus"),
                "pages_with_hyphen_digits": sorted((detail or {}).get("by_page") or {}),
            }
        elif check == RELEASE_CHECK:
            detail_summary = {
                "indexes": sorted(detail or {}),
                "source_commits": sorted({((detail or {}).get(index) or {}).get("source_commit") for index in (detail or {})}),
                "nonempty_diffs": {index: bool(((detail or {}).get(index) or {}).get("paper_changed_since")) for index in (detail or {})},
            }
        elif check == MACRO_CHECK:
            detail_summary = {
                "defined": (detail or {}).get("defined"),
                "unused": (detail or {}).get("unused"),
                "files": sorted((detail or {}).get("by_file") or {}),
            }
        else:
            detail_summary = detail
        return {
            "check": check,
            "status": row.get("status"),
            "classification": tr.get("classification"),
            "defect": tr.get("defect"),
            "current_status_in_triage": tr.get("current_status"),
            "detail_summary": detail_summary,
        }

    observations = [row.get("check") for row in report.get("checks") or [] if row.get("status") == "note"]
    return {
        **file_fact(PREFLIGHT_REL),
        "pass_count": len([row for row in report.get("checks") or [] if row.get("status") == "pass"]),
        "fail_count": len([row for row in report.get("checks") or [] if row.get("status") == "FAIL"]),
        "observation_count": len(observations),
        "observations": observations,
        "link_annotation_measurement": row_state(LINK_CHECK),
        "unused_macro_observation": row_state(MACRO_CHECK),
        "release_index_observation": row_state(RELEASE_CHECK),
        "hyphen_minus_observation": row_state(HYPHEN_CHECK),
    }


def green_state() -> dict[str, Any]:
    binding = load_json(GREEN_REL)
    counts = binding.get("counts_as") or {}
    tiers = []
    for row in binding.get("tiers") or []:
        tests = row.get("tests") or {}
        tiers.append({
            "tier": row.get("tier"),
            "receipt_stored": row.get("receipt_stored"),
            "tests_green": row.get("tests_green"),
            "tests_passed": tests.get("passed"),
            "tests_failed_count": len(tests.get("failed") or []) + len(tests.get("errors") or []),
            "receipt_sha256": row.get("sha256"),
        })
    return {
        **file_fact(GREEN_REL),
        "schema": binding.get("schema"),
        "decision": binding.get("decision"),
        "run": binding.get("run"),
        "verdict": binding.get("verdict"),
        "tests_verdict": binding.get("tests_verdict"),
        "failing_tests": binding.get("failing_tests"),
        "steps_not_passed": binding.get("steps_not_passed"),
        "jobs_not_succeeded": binding.get("jobs_not_succeeded"),
        "tiers": tiers,
        "counts_as": counts,
    }


def alignment_state() -> dict[str, Any]:
    measurement = aln.build(W27_HEAD, include_wave24_cascade=False, include_wave25_cascade=False)
    rel = measurement["relation"]
    reading = measurement["artifact_source_reading"]
    return {
        "exact_final_head": measurement["exact_final_head"]["commit"],
        "exact_final_head_tree": measurement["exact_final_head"]["tree"],
        "artifact_source_commit": reading["source_commit"],
        "github_and_hf_indexes_name_same_source": reading["github_and_hf_indexes_name_same_source"],
        "indexes_read_from_exact_final_head_git_object": reading["indexes_are_read_from_the_exact_final_head_git_object"],
        "source_is_ancestor": rel["source_is_ancestor_of_exact_final_head"],
        "commit_count_from_source_to_exact_final_head": rel["commit_count_from_source_to_exact_final_head"],
        "d107_source_digest_equal": rel["d107_source_digest"]["equal"],
        "packaged_tree_digest_equal": rel["packaged_tree_digest"]["equal"],
        "alignment_state": rel["alignment_state"],
        "changed_path_count": rel["changed_path_count"],
        "changed_path_count_by_release_order_class": rel["changed_path_count_by_release_order_class"],
        "source_movement_count": len(rel["unclassified_source_movements"]),
        "exact_final_head_publication_evidence": measurement["evidence_meaning"]["exact_final_head_publication_evidence"],
        "hypothetical_exact_head_rebuild_byte_equality": measurement["evidence_meaning"]["hypothetical_exact_head_rebuild_byte_equality"],
        "claim_statuses": {key: row.get("status") for key, row in (measurement.get("claim_boundary") or {}).items()},
    }


def build() -> dict[str, Any]:
    green = green_state()
    preflight = preflight_state()
    alignment = alignment_state()
    report = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "generated_artifact": True,
        "post_hoc": True,
        "network_and_credential_boundary": {
            "network_contacted_by_this_generator": False,
            "credential_read_by_this_generator": False,
            "credential_embedded": False,
            "remote_written": False,
            "hosted_evidence_was_read_only_intake_by_its_owning_script": True,
        },
        "wave27_exact_finalhead_release_alignment": alignment,
        "wave27_terminal_green_validation": green,
        "arxiv_preflight_residual": preflight,
        "repair_ledger": {
            "repaired_real_machine_or_provenance_defects": [
                "the terminal green run id, artifact digests and both validation receipt byte files of the exact wave-27 head are now committed intake evidence rather than existing only in expiring GitHub artifact storage"
            ],
            "exacthead_preflight_provenance_repairs_bound_here": 1,
            "intentionally_not_rewritten": [
                "complete generated macro families in the paper tree, because the arXiv package already omits unused definitions by output-invariant pruning",
                "the ancestor-source release-index state, because the fixed-point design and the negative wave-27 alignment measurement make it a publication-evidence boundary rather than a current-package defect",
                "hyphen-for-minus bytes in generated numeric tables, because the paper/table byte-copy relation to frozen result trees is a provenance control and this lane makes no post-hoc table regeneration authorization beyond machine/provenance repair"
            ],
            "still_visible_real_cosmetic_defect": "hyphen/minus typography in generated numeric tables remains visible and non-scientific; it is not hidden or reclassified as repaired",
            "not_repairs": [
                "no release or HF artifact was rebuilt",
                "no upload, tag, publication, arXiv submission, pull request or owner decision occurred",
                "no red validation result was converted into green evidence or hidden"
            ],
        },
        "claim_boundary": {
            "release_hf_artifacts_are_exact_wave27_finalhead_publication_evidence": False,
            "release_hf_artifacts_still_name_ancestor_source": alignment["artifact_source_commit"] == EXPECTED_SOURCE,
            "wave27_exact_head_has_terminal_green_validation_evidence": green["verdict"] == "green",
            "wave27_exact_head_has_terminal_red_validation_evidence": False,
            "evidence_validates_this_later_worker_commit": False,
            "release_order_or_any_wave_closed": False,
            "owner_action_authorized": False,
            "upload_tag_publication_or_arxiv_action_occurred": False,
        },
    }
    errors = validate_report(report)
    if errors:
        raise SystemExit("generated invalid residual report:\n" + "\n".join(errors))
    return report


def validate_report(report: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if report.get("schema") != SCHEMA:
        errors.append("schema mismatch")
    if report.get("decision") != DECISION or report.get("lane") != LANE:
        errors.append("decision or lane mismatch")
    alignment = report.get("wave27_exact_finalhead_release_alignment") or {}
    if alignment.get("exact_final_head") != W27_HEAD:
        errors.append("the alignment is not of the exact wave-27 head")
    if alignment.get("artifact_source_commit") != EXPECTED_SOURCE:
        errors.append("the release/HF artifact source is not the pinned ff474 ancestor")
    if alignment.get("github_and_hf_indexes_name_same_source") is not True:
        errors.append("the GitHub and HF indexes do not agree on the ancestor source")
    if alignment.get("indexes_read_from_exact_final_head_git_object") is not True:
        errors.append("the indexes were not read from immutable exact-head git objects")
    if alignment.get("source_is_ancestor") is not True:
        errors.append("the ff474 source is not reported as an ancestor")
    if alignment.get("alignment_state") != "not_aligned_as_measured_here":
        errors.append("the wave-27 negative alignment state is not reported")
    if alignment.get("d107_source_digest_equal") is not False:
        errors.append("the negative wave-27 D107 digest state is hidden")
    if alignment.get("source_movement_count", 0) <= 0:
        errors.append("source movement behind the negative wave-27 alignment is absent")
    if alignment.get("exact_final_head_publication_evidence") is not False:
        errors.append("the alignment claims exact-final-head publication evidence")
    statuses = alignment.get("claim_statuses") or {}
    for key in (
        "release_artifacts_are_exact_final_head_publication_evidence",
        "a_hypothetical_exact_final_head_rebuild_would_have_the_same_bytes",
        "alignment_evidence_closes_the_release_order",
        "owner_action_or_upload_is_authorized",
    ):
        if statuses.get(key) != "contradicted":
            errors.append(f"alignment claim {key} is not contradicted")

    green = report.get("wave27_terminal_green_validation") or {}
    if (green.get("run") or {}).get("id") != 48192175921 or (green.get("run") or {}).get("commit") != W27_HEAD:
        errors.append("the green binding does not pin the terminal wave-27 run and commit")
    if green.get("verdict") != "green" or green.get("tests_verdict") != "green":
        errors.append("terminal wave-27 validation is not reported green")
    if green.get("failing_tests") or green.get("steps_not_passed") or green.get("jobs_not_succeeded"):
        errors.append("terminal green detail carries failing tests, failed steps or unsuccessful jobs")
    tiers = {row.get("tier"): row for row in green.get("tiers") or []}
    for tier in ("full", "extended"):
        if tiers.get(tier, {}).get("receipt_stored") is not True or tiers.get(tier, {}).get("tests_green") is not True:
            errors.append(f"the {tier} tier is not byte-stored test-green evidence")
    counts = green.get("counts_as") or {}
    for key, want in (
        ("green_validation_evidence", True),
        ("red_validation_evidence", False),
        ("exact_final_head_publication_evidence_for_release_artifacts", False),
        ("release_order_closure", False),
        ("upload_tag_publication_or_owner_decision", False),
    ):
        if counts.get(key) is not want:
            errors.append(f"green binding counts_as {key} is not {want}")

    pf = report.get("arxiv_preflight_residual") or {}
    link = pf.get("link_annotation_measurement") or {}
    if link.get("status") != "pass" or link.get("classification") != "machine_measurement_repaired":
        errors.append("the object-stream-aware link measurement is not a passing repaired machine check")
    if (link.get("detail_summary") or {}).get("link_annotations", 0) <= 0:
        errors.append("the repaired link measurement found no link annotations")
    if (link.get("detail_summary") or {}).get("object_stream_errors") != []:
        errors.append("the repaired link measurement carries object-stream decode errors")
    macros = pf.get("unused_macro_observation") or {}
    if macros.get("status") != "note" or macros.get("classification") != "intentional_generated_bytes":
        errors.append("unused generated macros are not left as intentional generated bytes")
    release = pf.get("release_index_observation") or {}
    if release.get("status") != "note" or release.get("classification") != "intentional_evidence_boundary":
        errors.append("release-index lag is not left as an intentional evidence boundary")
    hyphen = pf.get("hyphen_minus_observation") or {}
    if hyphen.get("status") != "note" or hyphen.get("classification") != "real_cosmetic_defect_unrepaired":
        errors.append("hyphen/minus typography is not left visible as a real cosmetic defect")
    if (hyphen.get("detail_summary") or {}).get("hyphen", 0) <= 0:
        errors.append("hyphen/minus typography is hidden rather than reported")

    boundary = report.get("claim_boundary") or {}
    for key, want in (
        ("release_hf_artifacts_are_exact_wave27_finalhead_publication_evidence", False),
        ("release_hf_artifacts_still_name_ancestor_source", True),
        ("wave27_exact_head_has_terminal_green_validation_evidence", True),
        ("wave27_exact_head_has_terminal_red_validation_evidence", False),
        ("evidence_validates_this_later_worker_commit", False),
        ("release_order_or_any_wave_closed", False),
        ("owner_action_authorized", False),
        ("upload_tag_publication_or_arxiv_action_occurred", False),
    ):
        if boundary.get(key) is not want:
            errors.append(f"claim boundary {key} is not {want}")
    ledger = report.get("repair_ledger") or {}
    if ledger.get("exacthead_preflight_provenance_repairs_bound_here") != 1:
        errors.append("the repair ledger does not count exactly the one bound exact-head provenance repair")
    if not any("hyphen" in row and "provenance control" in row for row in ledger.get("intentionally_not_rewritten") or []):
        errors.append("the reason hyphen/minus bytes were not rewritten is absent")
    if scan_secrets(report):
        errors.append("credential-shaped material appears in the report")
    return errors


def fmt_bool(value: Any) -> str:
    return "yes" if value else "no"


def render(report: dict[str, Any]) -> str:
    alignment = report["wave27_exact_finalhead_release_alignment"]
    green = report["wave27_terminal_green_validation"]
    pf = report["arxiv_preflight_residual"]
    hyphen = pf["hyphen_minus_observation"]["detail_summary"]
    link = pf["link_annotation_measurement"]["detail_summary"]
    lines = [
        "# Wave-27 exact-final-head, preflight and ancestor-lag binding",
        "",
        f"Generated by `{SCRIPT}`; do not edit. Nothing was rebuilt, uploaded, tagged, submitted or decided.",
        "",
        "## Exact-final-head release/HF provenance",
        "",
        "| measurement | value |",
        "|---|---|",
        f"| exact wave-27 final head | `{alignment['exact_final_head']}` |",
        f"| ancestor source named by both release indexes | `{alignment['artifact_source_commit']}` |",
        f"| source is ancestor | {fmt_bool(alignment['source_is_ancestor'])} |",
        f"| D107 source digests equal | {fmt_bool(alignment['d107_source_digest_equal'])} |",
        f"| packaged-tree digests equal | {fmt_bool(alignment['packaged_tree_digest_equal'])} |",
        f"| alignment state | `{alignment['alignment_state']}` |",
        f"| source movements under D107 | {alignment['source_movement_count']} |",
        f"| exact-final-head publication evidence | {fmt_bool(alignment['exact_final_head_publication_evidence'])} |",
        "",
        "The negative alignment state is reported rather than hidden: the committed release/HF artifacts still name the ancestor source, and they are not exact-final-head publication evidence.",
        "",
        "## Terminal green wave-27 hosted validation evidence",
        "",
        "| measurement | value |",
        "|---|---|",
        f"| run | `{(green['run'] or {})['id']}` |",
        f"| conclusion | `{(green['run'] or {})['conclusion']}` |",
        f"| verdict | `{green['verdict']}` |",
        f"| tests verdict | `{green['tests_verdict']}` |",
        f"| failing tests | {len(green['failing_tests'])} |",
        f"| steps not passed | {len(green['steps_not_passed'])} |",
        f"| jobs not succeeded | {len(green['jobs_not_succeeded'])} |",
        "",
        "This green evidence is scoped to the exact wave-27 commit only. It is not evidence for this later worker commit, not container reproduction, not release-order closure and not publication evidence.",
        "",
        "## arXiv preflight residual endgame",
        "",
        "| row | state | disposition |",
        "|---|---|---|",
        f"| PDF link annotations | pass | object-stream-aware machine measurement repaired; {link['link_annotations']} Link annotations, {link['compressed_objects_scanned']} compressed objects scanned |",
        "| generated unused macros | note | intentional generated bytes; the package pruning is separately gated |",
        "| release-index ancestor-source diff | note | intentional evidence boundary, not a current-package defect |",
        f"| hyphen/minus typography | note | still-visible cosmetic defect: {hyphen['hyphen']} hyphen digits against {hyphen['minus']} minus signs; not rewritten because the frozen byte-copy provenance relation is a control |",
        "",
        f"Preflight rows: {pf['pass_count']} pass, {pf['fail_count']} fail, {pf['observation_count']} observations.",
        "",
        "## Boundary",
        "",
        "No release or Hugging Face artifact was rebuilt; no GitHub release or tag, Hugging Face upload or tag, arXiv submission, pull request or owner decision occurred. The artifact does not close release ordering or any wave and does not validate the later worker commit that carries it.",
    ]
    return "\n".join(lines) + "\n"


def write_outputs() -> None:
    report = build()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_bytes(dumps(report))
    DOC.write_text(render(report))


def check() -> list[str]:
    if not REPORT.is_file() or not DOC.is_file():
        return ["generated residual artifacts are absent"]
    try:
        committed = json.loads(REPORT.read_text())
        rebuilt = build()
    except (OSError, json.JSONDecodeError, SystemExit) as exc:
        return [f"residual artifacts cannot be read or rebuilt: {exc}"]
    errors = validate_report(committed)
    if committed != rebuilt:
        errors.append("committed JSON is not the deterministic output of the owning script")
    if DOC.read_text() != render(committed):
        errors.append("Markdown is not the rendering of the committed JSON")
    if scan_secrets(DOC.read_text()):
        errors.append("credential-shaped material appears in the Markdown")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    args = parser.parse_args(argv)
    if args.command == "build":
        write_outputs()
        print(f"wrote {REPORT_REL} and {DOC_REL}; nothing uploaded or decided")
        return 0
    errors = check()
    if errors:
        for error in errors:
            print(f"FAIL {error}", file=sys.stderr)
        return 1
    print("wave-27 exact-final-head/arXiv residual binding current; no publication, upload or owner action")
    return 0


if __name__ == "__main__":
    sys.exit(main())
