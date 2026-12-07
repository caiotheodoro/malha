"""Tracking of exact-final-head local-row exports and their transport evidence (D238).

    uv run python results/ci/final_head_export_tracking.py write
    uv run python results/ci/final_head_export_tracking.py check [--require-local]

The wave-16 verifier found that the exact-final-head local rows were still only in the
clone that ran them. This program does not recreate those rows: a row cannot be evidence
of a run merely because a later file says so. It tracks what can be recomputed now:

- the append-only tracked export store (`final_head_export.py`), with local and hosted
  rows counted separately and red rows counted rather than hidden;
- the content-addressed transport observations (`final_head_transport.py`), including
  rows with transport or verification problems;
- whether the exact local-row evidence needed for the verifier finding is present.

A hosted row is real hosted evidence, but it is not a local row. A tracking record that
says `open` is a correct negative result, not a failed rendering. D307 adds a second
negative state: `closed_as_non_evidence` closes only the provenance-recovery question for
the original wave-16 row while exact-head local evidence remains absent. Neither negative
state satisfies `--require-local`. `check` fails when the committed record is stale or
internally inconsistent. `--require-local` is the stricter evidence gate and exits 2 while
no consistent tracked bundle holds a local row.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load(name: str):
    key = f"_malha_final_head_export_tracking_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


fx = _load("final_head_export")
tr = _load("final_head_transport")

SCHEMA = "malha-final-head-export-tracking/2"
OUT_DIR = HERE / "final_head_export_tracking"
OK, RED, REFUSED = 0, 1, 2

# The exact head this lane is responsible for. Typing the pin here is like typing a
# final-head pin in final_head_evidence.py: every evidence fact below is recomputed,
# and the pin itself names no result. No local row is typed or reconstructed.
TRACKED_FINAL_HEADS = {
    "w16": {"branch": "hillclimb/w16-integrated-malha",
            "final_head": "b881778410975b6e172cf2c6d17b8ab668ac1cb4",
            "finding": "wave-16 verifier nonblocking finding 4"},
}

# D307: provenance-recovery inputs for the wave-16 row. The scan is machine-local
# evidence and the witness files are redacted excerpts of contemporaneous workflow
# reports. Neither is primary row evidence; this reporting layer reads them and never
# manufactures the missing row.
PROVENANCE_REL = Path("results/ci/final_head_export_tracking/provenance")
W16_PROVENANCE_SCAN_REL = PROVENANCE_REL / "w16_machine_scan.json"
W16_WITNESS_RELS = (
    PROVENANCE_REL / "w16_witness_integrator.json",
    PROVENANCE_REL / "w16_witness_verifier.json",
)
PROVENANCE_DIR = OUT_DIR / "provenance"
W16_PROVENANCE_SCAN = PROVENANCE_DIR / "w16_machine_scan.json"
W16_WITNESSES = (
    PROVENANCE_DIR / "w16_witness_integrator.json",
    PROVENANCE_DIR / "w16_witness_verifier.json",
)

STATUS = {
    "tracked_local_rows_present": "a consistent tracked bundle holds at least one local row",
    "tracked_export_present_without_local_row": "a consistent tracked bundle exists, but every row in it is hosted or otherwise non-local",
    "inconsistent_tracked_export_present": "a tracked bundle names the head but is not consistent; its problems are kept",
    "transport_refs_present_without_tracked_local_row": "transport observations name the head, but no consistent tracked bundle holds a local row",
    "no_export_or_transport_evidence": "no tracked bundle or pinned transport ref names the head",
}


def dumps(x: dict) -> str:
    return json.dumps(x, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def bundle_fact(rel: str, repo: Path = ROOT) -> dict:
    data = (repo / rel).read_bytes()
    res = fx.verify(data, repo)
    rows = []
    bundle = None
    try:
        bundle = json.loads(data)
        rows = fx.parse_rows(bundle["rows_file"]["text"])
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    local = [r for r in rows if r.get("source") == "local"]
    hosted = [r for r in rows if r.get("source") == "hosted"]
    full = [r for r in rows if r.get("full")]
    block = bundle.get("junit") if isinstance(bundle, dict) else None
    return {"path": rel, "sha256": fx.sha256(data), "verification_state": res["state"],
            "verdict": res["verdict"], "rows": len(rows), "full_rows": len(full),
            "local_rows": len(local), "full_local_rows": sum(bool(r.get("full")) for r in local),
            "hosted_rows": len(hosted), "red_rows": sum(r.get("verdict") == "red" for r in rows),
            "junit_cases_exported": bool(isinstance(block, dict) and block.get("cases")),
            "problems": res["problems"]}


def tracked_bundles(commit: str, repo: Path = ROOT) -> list[dict]:
    prefix = f"{fx.ci.CI_DIR}/{fx.STORE}/{commit}/"
    return [bundle_fact(p, repo) for p in fx.stored_files(repo) if p.startswith(prefix)]


def transport_rows(commit: str, repo: Path = ROOT) -> tuple[list[dict], dict | None]:
    rows, latest = [], None
    observations = []
    for path in tr.pinned_files(repo):
        try:
            obs = json.loads(path.read_text())
        except ValueError:
            continue
        if not isinstance(obs, dict) or obs.get("schema") != tr.SCHEMA:
            continue
        observations.append((path, obs))
    observations.sort(key=tr.observation_key)
    for path, obs in observations:
        for row in obs.get("refs", []):
            if not isinstance(row, dict):
                continue
            if commit not in (row.get("commit_in_name"), row.get("bundle_commit")):
                continue
            rows.append({"observation": path.name, "observed_utc": obs.get("observed_utc"),
                         "ref": row.get("ref"), "object": row.get("object"),
                         "verification_state": row.get("verification_state"),
                         "verdict": row.get("verdict"),
                         "archived_in_tree": row.get("archived_in_tree"),
                         "problems": row.get("problems") or []})
    if observations:
        path, obs = observations[-1]
        latest = {"observation": path.name, "observed_utc": obs.get("observed_utc"),
                  "refs_for_final_head": sum(
                      isinstance(r, dict) and commit in (r.get("commit_in_name"), r.get("bundle_commit"))
                      for r in obs.get("refs", []))}
    return rows, latest


def _json_file(path: Path) -> tuple[dict | None, str | None]:
    try:
        rec = json.loads(path.read_text())
    except (OSError, ValueError):
        return None, "not readable JSON"
    if not isinstance(rec, dict):
        return None, "not a JSON object"
    return rec, None


def witness_fact(path: Path, final_head: str, repo: Path = ROOT) -> dict:
    """One contemporaneous witness excerpt as evidence about provenance, never as a row."""
    rel = path.relative_to(repo).as_posix() if path.is_absolute() else path.as_posix()
    rec, why = _json_file(path)
    fact = {"path": rel, "role": None, "excerpts": 0, "mentions_final_head": False,
            "states_local_row_observed_or_claimed": False,
            "states_clone_local_boundary": False,
            "states_not_proof_or_not_rereadable": False,
            "records_row_or_junit_byte_hash": False,
            "source_sha256": None, "problems": []}
    if why:
        fact["problems"].append(f"{rel}: {why}")
        return fact
    if rec.get("schema") != "malha-w16-localrow-witness-excerpt/1":
        fact["problems"].append(f"{rel}: not a witness excerpt of the registered schema")
    excerpts = rec.get("excerpts")
    if not isinstance(excerpts, list) or not all(isinstance(x, dict) for x in excerpts):
        fact["problems"].append(f"{rel}: excerpts are not a list of objects")
        excerpts = []
    text = "\n".join(str(x.get("text") or "") for x in excerpts)
    source = rec.get("source") if isinstance(rec.get("source"), dict) else {}
    fact.update({
        "role": source.get("role"),
        "source_sha256": source.get("sha256_of_unredacted_file_as_read"),
        "excerpts": len(excerpts),
        "mentions_final_head": final_head in text,
        "states_local_row_observed_or_claimed": any(p in text for p in (
            "contains a local row for the exact commit", "completed green locally")),
        "states_clone_local_boundary": any(p in text for p in (
            "clone-local", "git directory of this clone", "pre-existing files")),
        "states_not_proof_or_not_rereadable": any(p in text for p in (
            "not proof", "not independently re-readable", "only the hosted exact-head evidence is independently re-readable")),
        "records_row_or_junit_byte_hash": "sha256" in text.lower() or "SHA-256" in text,
    })
    for key, want in (("mentions_final_head", True),
                      ("states_local_row_observed_or_claimed", True),
                      ("states_clone_local_boundary", True)):
        if fact[key] is not want:
            fact["problems"].append(f"{rel}: witness excerpt does not carry the expected {key} boundary")
    return fact


def same_content_receipt_fact(final_head: str, repo: Path = ROOT) -> dict:
    """The wave-16 local fresh-clone receipt, with exactness and substitution kept apart."""
    rel = "results/ci/w16/fresh_clone_run.json"
    rec, why = _json_file(repo / rel)
    problems = []
    if why:
        problems.append(f"{rel}: {why}")
        rec = {}
    rec = rec or {}
    try:
        final_content = fx.ft.content_tree_sha256(final_head, repo)
    except (subprocess.CalledProcessError, TypeError):
        final_content = None
        problems.append(f"the content hash of {final_head[:12]} without results/ci/ cannot be recomputed")
    receipt_content = rec.get("receipt_content_tree_sha256")
    commit = rec.get("commit")
    return {"path": rel,
            "commit": commit,
            "is_exact_final_head": commit == final_head,
            "receipt_content_tree_sha256": receipt_content,
            "final_head_content_tree_sha256_without_results_ci": final_content,
            "same_content_outside_results_ci": bool(final_content and receipt_content == final_content),
            "receipt_all_steps_passed": rec.get("receipt_all_steps_passed"),
            "substitute_for_exact_head_local_row": False,
            "boundary": ("a green local fresh-clone receipt of the receipt commit is evidence of that "
                         "commit; content equality outside results/ci/ is not an exact-final-head local "
                         "row and does not recover the missing row"),
            "problems": problems}


def provenance_recovery_fact(wave: str, final_head: str, local_rows: int, refs: list[dict],
                             repo: Path = ROOT) -> dict | None:
    """The wave-16 recovery question, closed only as non-evidence when every negative input holds."""
    if wave != "w16":
        return None
    scan_path = repo / W16_PROVENANCE_SCAN_REL
    scan, why = _json_file(scan_path)
    witnesses = [witness_fact(repo / p, final_head, repo) for p in W16_WITNESS_RELS]
    same_content_receipt = same_content_receipt_fact(final_head, repo)
    problems = [p for w in witnesses for p in w["problems"]] + list(same_content_receipt["problems"])
    if why:
        problems.append(f"{scan_path.relative_to(repo).as_posix()}: {why}")
        scan = {}
    scan = scan or {}
    if scan.get("schema") != "malha-w16-localrow-machine-scan/1":
        problems.append("the machine scan is not of the registered schema")
    if scan.get("final_head") != final_head:
        problems.append("the machine scan names another final head")
    presence = scan.get("original_checkout_presence") if isinstance(scan.get("original_checkout_presence"), dict) else {}
    searches = scan.get("pathname_searches") if isinstance(scan.get("pathname_searches"), list) else []
    content = scan.get("scoped_content_scan") if isinstance(scan.get("scoped_content_scan"), dict) else {}
    objs = scan.get("object_store_scan") if isinstance(scan.get("object_store_scan"), dict) else {}
    witness_authentication = {
        "witness_excerpts": len(witnesses),
        "witnesses_say_local_row_was_seen_or_claimed": all(
            w["states_local_row_observed_or_claimed"] for w in witnesses) if witnesses else False,
        "witnesses_record_row_or_junit_byte_hash": any(
            w["records_row_or_junit_byte_hash"] for w in witnesses),
        "byte_identity_authentication_possible": any(
            w["records_row_or_junit_byte_hash"] for w in witnesses),
    }
    negative_inputs = {
        "original_integrator_checkout_absent": presence.get("original_integrator_checkout_present") is False,
        "original_verifier_checkout_absent": presence.get("original_verifier_checkout_present") is False,
        "canonical_pathname_matches_zero": bool(searches) and all(s.get("matches") == 0 for s in searches),
        "scoped_exact_head_local_files_zero": content.get("errors") == 0 and
            content.get("exact_head_files_with_local_source_marker") == 0,
        "object_scan_exact_head_local_objects_zero": objs.get("exit_code") == 0 and objs.get("errors") == 0 and
            objs.get("objects_with_exact_head_and_local_source_marker") == 0,
        "witnesses_record_no_row_or_junit_byte_hash":
            not witness_authentication["witnesses_record_row_or_junit_byte_hash"],
        "no_tracked_local_row": local_rows == 0,
        "no_pinned_transport_ref_for_final_head": len(refs) == 0,
    }
    inputs_open = [k for k, holds in negative_inputs.items() if not holds]
    if local_rows:
        state = "superseded_by_tracked_local_row"
    elif problems or inputs_open:
        state = "open"
    else:
        state = "closed_as_non_evidence"
    return {"state": state,
            "meaning": ("the recovery investigation is permanently closed negatively: the original local row is "
                        "non-evidence for third-party validation and no backfill is fabricated" if state == "closed_as_non_evidence"
                        else "the recovery investigation is not closed as non-evidence"),
            "witnesses": witnesses,
            "witness_authentication": witness_authentication,
            "machine_scan": {"path": scan_path.relative_to(repo).as_posix(),
                             "created_utc": scan.get("created_utc"),
                             "pathname_searches": searches,
                             "scoped_content_scan": content,
                             "object_store_scan": objs,
                             "evidential_status": scan.get("evidential_status")},
            "negative_inputs": negative_inputs,
            "inputs_open": inputs_open,
            "input_problems": problems,
            "same_content_local_receipt": same_content_receipt,
            "boundary": ("the contemporaneous reports are secondary witness statements, not the row; "
                         "neither excerpt records a SHA-256 of the row or JUnit bytes, so a later file "
                         "cannot be authenticated as the original bytes rather than a reconstruction"),
            "conclusion": ("no consistent tracked local row, pinned transport ref, canonical machine-local "
                           "copy, scoped content copy, or object-database copy of the exact-head local row "
                           "is visible in the committed recovery inputs; provenance cannot be lawfully "
                           "reconstructed or authenticated, and the original row is permanently closed as "
                           "non-evidence rather than backfilled")}


def classify(bundles: list[dict], refs: list[dict]) -> str:
    consistent = [b for b in bundles if b["verification_state"] == "consistent"]
    if any(b["local_rows"] for b in consistent):
        return "tracked_local_rows_present"
    if consistent:
        return "tracked_export_present_without_local_row"
    if bundles:
        return "inconsistent_tracked_export_present"
    if refs:
        return "transport_refs_present_without_tracked_local_row"
    return "no_export_or_transport_evidence"


def wave_fact(wave: str, pin: dict, repo: Path = ROOT) -> dict:
    commit = pin["final_head"]
    bundles = tracked_bundles(commit, repo)
    refs, latest = transport_rows(commit, repo)
    status = classify(bundles, refs)
    consistent = [b for b in bundles if b["verification_state"] == "consistent"]
    local_rows = sum(b["local_rows"] for b in consistent)
    red_rows = sum(b["red_rows"] for b in bundles) + sum(r["verdict"] == "red" for r in refs)
    problem_rows = sum(bool(b["problems"]) for b in bundles) + sum(bool(r["problems"]) for r in refs)
    provenance = provenance_recovery_fact(wave, commit, local_rows, refs, repo)
    if local_rows:
        finding_state = "closed"
        open_reason = None
        non_evidence_close_reason = None
    elif provenance and provenance["state"] == "closed_as_non_evidence":
        finding_state = "closed_as_non_evidence"
        open_reason = None
        non_evidence_close_reason = (
            "the original clone-local row is unrecovered and cannot be authenticated as primary "
            "evidence; the recovery investigation is permanently closed negatively without backfill")
    else:
        finding_state = "open"
        open_reason = ("no consistent tracked bundle holds a local row of the exact final head; "
                       "the original clone-local row is not reconstructed")
        non_evidence_close_reason = None
    return {"wave": wave, "branch": pin["branch"], "finding": pin["finding"],
            "final_head": commit,
            "final_head_in_clone": fx.in_clone(commit, repo),
            "tracked_store": {"bundles": bundles,
                              "consistent_bundles": len(consistent),
                              "local_rows_in_consistent_bundles": local_rows,
                              "hosted_rows_in_consistent_bundles": sum(b["hosted_rows"] for b in consistent)},
            "transport": {"pinned_rows_for_final_head": refs, "latest_observation": latest},
            "status": status, "status_meaning": STATUS[status],
            "verifier_finding_state": finding_state,
            "exact_head_local_evidence_state": "present" if local_rows else "absent",
            "open_reason": open_reason,
            "non_evidence_close_reason": non_evidence_close_reason,
            "provenance_recovery": provenance,
            "red_rows_kept": red_rows, "rows_with_problems_kept": problem_rows,
            "boundary": "absence of an exported local row is not evidence that no local run occurred"}


def summary_for(waves: list[dict]) -> dict:
    return {"waves": len(waves),
            "closed": sum(w["verifier_finding_state"] == "closed" for w in waves),
            "closed_as_non_evidence": sum(w["verifier_finding_state"] == "closed_as_non_evidence" for w in waves),
            "open": sum(w["verifier_finding_state"] == "open" for w in waves),
            "exact_head_local_evidence_absent": sum(w["exact_head_local_evidence_state"] == "absent" for w in waves),
            "red_rows_kept": sum(w["red_rows_kept"] for w in waves),
            "rows_with_problems_kept": sum(w["rows_with_problems_kept"] for w in waves)}


def build(repo: Path = ROOT) -> dict:
    waves = [wave_fact(w, pin, repo) for w, pin in sorted(TRACKED_FINAL_HEADS.items())]
    return {"schema": SCHEMA,
            "what": "the current tracking view of exact-final-head local-row exports: derived "
                    "from the append-only tracked bundle store and content-addressed transport pins",
            "waves": waves,
            "summary": summary_for(waves),
            "limits": [("A local row is a statement by whoever ran the suite; tracking it does not "
                        "show that the run took place."),
                       "A hosted row can be read again from the run it names, but it is not a local row.",
                       ("This record is a current view. The durable evidence is the append-only bundle "
                        "store and the content-addressed transport observations it names.")]}


def render(rec: dict) -> str:
    L = ["# Exact-final-head local-row export tracking", "",
         ("Generated by `results/ci/final_head_export_tracking.py write`; `check` re-renders it. "
          "No count below is typed."), "",
         "| wave | final head | status | verifier finding | exact-head local evidence | local rows in consistent tracked bundles | hosted rows in consistent tracked bundles | pinned transport rows | red rows kept | problem rows kept |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for w in rec["waves"]:
        L.append(f"| `{w['wave']}` | `{w['final_head'][:12]}` | `{w['status']}` | "
                 f"**{w['verifier_finding_state']}** | **{w['exact_head_local_evidence_state']}** | "
                 f"{w['tracked_store']['local_rows_in_consistent_bundles']} | "
                 f"{w['tracked_store']['hosted_rows_in_consistent_bundles']} | "
                 f"{len(w['transport']['pinned_rows_for_final_head'])} | "
                 f"{w['red_rows_kept']} | {w['rows_with_problems_kept']} |")
    L += ["", "## Reading", ""]
    for w in rec["waves"]:
        L.append(f"- `{w['wave']}`: {w['status_meaning']}. {w['boundary']}.")
        if w["open_reason"]:
            L.append(f"  Open because {w['open_reason']}.")
        if w["non_evidence_close_reason"]:
            L.append(f"  Closed as non-evidence because {w['non_evidence_close_reason']}. "
                     "The exact-head local-evidence state remains **absent**; this is a negative "
                     "provenance closure, not evidence that the local run occurred and not a substitute row.")
        p = w.get("provenance_recovery")
        if p:
            scan = p["machine_scan"]
            obj = scan.get("object_store_scan") or {}
            content = scan.get("scoped_content_scan") or {}
            searches = scan.get("pathname_searches") or []
            L.append(f"  Provenance recovery `{p['state']}`: "
                     f"{len(p['witnesses'])} witness excerpt file(s), "
                     f"{sum(int(s.get('matches', 0)) for s in searches)} canonical pathname match(es), "
                     f"{content.get('exact_head_files_with_local_source_marker', 'missing')} scoped exact-head "
                     f"file(s) with a local-source marker, and "
                     f"{obj.get('objects_with_exact_head_and_local_source_marker', 'missing')} object(s) "
                     "with both the exact head and a local-source marker in the scanned object database. "
                     f"{p['boundary']}.")
            receipt = p.get("same_content_local_receipt") or {}
            L.append(f"  The archived local fresh-clone receipt is of `{str(receipt.get('commit'))[:12]}`; "
                     f"exact final head: **{str(receipt.get('is_exact_final_head')).lower()}**, same content "
                     f"outside `results/ci/`: **{str(receipt.get('same_content_outside_results_ci')).lower()}**, "
                     "substitute for the exact-head local row: **false**.")
    L += ["", ("A hosted row is not a local row. Closing the recovery question as non-evidence does not "
                "satisfy exact-head local evidence; it records that the missing original row cannot lawfully "
                "be reconstructed or authenticated and must not be backfilled. Red rows and rows with problems are counted "
                "here because they are kept in the underlying evidence, not because tracking "
                "makes them green."), ""]
    return "\n".join(L)


def paths(wave: str) -> tuple[Path, Path]:
    return OUT_DIR / f"{wave.upper()}_EXPORT_TRACKING.json", OUT_DIR / f"{wave.upper()}_EXPORT_TRACKING.md"


def write(repo: Path = ROOT, out=print) -> int:
    rec = build(repo)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for w in rec["waves"]:
        pj, pm = paths(w["wave"])
        one = {**rec, "waves": [w], "summary": summary_for([w])}
        pj.write_text(dumps(one))
        pm.write_text(render({**rec, "waves": [w]}))
        out(f"final head export tracking: wrote {pj.relative_to(repo).as_posix()} and "
            f"{pm.relative_to(repo).as_posix()} ({w['wave']}: {w['verifier_finding_state']})")
    return OK


def evidence_layer_problems(repo: Path = ROOT) -> list[str]:
    """Problems of the immutable evidence layers this tracking view reads."""
    bad = []
    for label, fn in (("tracked export store", fx.check), ("transport pins", tr.check)):
        lines: list[str] = []
        rc = fn(repo, out=lines.append)
        if rc != OK:
            first = next((x for x in lines if "PROBLEM" in x), lines[0] if lines else "no output")
            bad.append(f"the {label} check fails: {first}")
    return bad


def check(repo: Path = ROOT, require_local: bool = False, out=print) -> int:
    rec = build(repo)
    bad = evidence_layer_problems(repo)
    for w in rec["waves"]:
        pj, pm = paths(w["wave"])
        one = {**rec, "waves": [w], "summary": summary_for([w])}
        if not pj.is_file() or pj.read_text() != dumps(one):
            bad.append(f"{pj.relative_to(repo).as_posix()} is not the current tracking record")
        if not pm.is_file() or pm.read_text() != render({**rec, "waves": [w]}):
            bad.append(f"{pm.relative_to(repo).as_posix()} is not the current rendering")
        if not w["final_head_in_clone"]:
            bad.append(f"{w['wave']}: final head {w['final_head'][:12]} is not in this clone")
        state = w["verifier_finding_state"]
        out(f"final head export tracking {w['wave']}: {state.upper()} ({w['status_meaning']}; "
            f"{w['tracked_store']['local_rows_in_consistent_bundles']} local row(s) in consistent "
            "tracked bundles; red and problem rows are kept)")
        if require_local and state != "closed":
            bad.append(f"{w['wave']}: no consistent tracked bundle holds a local row of the exact final head")
    for p in bad:
        out(f"final head export tracking: PROBLEM ({p})")
    if not bad:
        out("final head export tracking: the committed tracking record is current; open evidence "
            "states are shown, not hidden")
    return REFUSED if bad else OK


def main() -> int:
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    if cmd == "write":
        return write()
    if cmd == "check":
        return check(require_local="--require-local" in args)
    print(__doc__.split("\n\n")[0])
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
