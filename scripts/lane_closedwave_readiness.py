"""Closed-wave lane-check completion readiness, without promotion (D263).

    uv run python scripts/lane_closedwave_readiness.py build   # pinned readiness artifact
    uv run python scripts/lane_closedwave_readiness.py check   # byte-check that artifact
    uv run python scripts/lane_closedwave_readiness.py scan    # live read-only scan; writes nothing

The pinned artifact is about the wave-18 integrated head. It separates two kinds of
worker-only checks that are easy to add together incorrectly: minutes-long strong
checks covered by aggregate members, and closing-layer checks that cannot honestly
join the closed-head tier until a closed-wave experiment of their current entry-program
bytes exists. The live `scan` evaluates a candidate receipt-commit/closed-head pair and
prints the experiment command only when the pair and the byte-applicability premises
hold. It never edits the lane-tier table and never promotes a check.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D263"
LANE = "lane-tier-closedwave-debt-completion"
WAVE = "w17"
PIN = "911a404e1a251889a5eb555436d31235933eef99"
PIN_LABEL = "wave-18 integrated head"
SCHEMA = "malha-lane-closedwave-readiness/1"
SCAN_SCHEMA = "malha-lane-closedwave-readiness-scan/1"
OUT_DIR = "results/lane_check_tier"
OUT_JSON = f"{OUT_DIR}/W17_CLOSEDWAVE_READINESS.json"
OUT_MD = f"{OUT_DIR}/W17_CLOSEDWAVE_READINESS.md"
OK, REFUSED = 0, 2
RECEIPT_FILES = ("validation_receipt.json", "github_actions_receipt.json",
                 "github_actions_full_receipt.json")
DEBT_TARGETS = ("slot-transition-check", "slot-handover-rehearsal-check", "run-attempts-check",
                "revenue-field-cascade-check")


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


lt = _load("scripts/lane_check_tier.py", "_lane_closedwave_readiness_tier")
cd = _load("scripts/lane_closedwave_debt.py", "_lane_closedwave_readiness_debt")
SG = lt.SG


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_text(args: list[str], root: Path = ROOT) -> str | None:
    return cd.git_text(args, root)


def file_at(ref: str, rel: str, root: Path = ROOT) -> bytes | None:
    return cd.file_at(ref, rel, root)


def pinned_coverage(pin: str, root: Path = ROOT) -> dict:
    raw = file_at(pin, lt.COVERAGE, root)
    if raw is None:
        raise SystemExit(f"lane closedwave readiness: {lt.COVERAGE} is not in {pin}")
    return json.loads(raw)


def worker_check_census_at_pin(pin: str, root: Path = ROOT) -> dict:
    cov = pinned_coverage(pin, root)
    rows = cov["worker_only"]["check_rows"]
    awaiting = [r["target"] for r in rows if r.get("kind") == lt.AWAITING_CLOSED_EXPERIMENT]
    covered = [r["target"] for r in rows if r.get("kind") == lt.COVERED_STRONG_CHECK]
    other = [r for r in rows if r.get("kind") not in (lt.AWAITING_CLOSED_EXPERIMENT, lt.COVERED_STRONG_CHECK)]
    return {"coverage_path": lt.COVERAGE,
            "coverage_sha256_at_pin": sha256(raw) if (raw := file_at(pin, lt.COVERAGE, root)) else None,
            "worker_only_checks": len(rows),
            "awaiting_closed_experiment": awaiting,
            "covered_strong_check": covered,
            "other_kind_rows": other,
            "reading": ("only the awaiting_closed_experiment rows are closed-wave experiment debt; "
                        "covered strong checks are deliberate worker-only recomputations, not missing aggregation")}


def completion_contract(targets: list[str]) -> dict:
    return {"automatic_promotion": False,
            "completion_means_zero_worker_only_checks": False,
            "targets": list(targets),
            "runner_temporal_scope": ("the lane-closedwave-experiment target is current D274 machinery, not a "
                                      "claim that the target existed at the pinned wave-18 head"),
            "covered_strong_checks": ("remain worker-only by design while their covering aggregate rows remain "
                                      "in force; they are not closed-wave debt"),
            "required_before_promotion": [
                "a real wave close supplies a receipt commit and closed head of the same closed wave",
                "the candidate pair validates: ancestry, same contents outside results/ci, terminal receipts_closed row, receipts naming the receipt commit, and release closure of the outcome bytes",
                "the recipe and every entry-program blob at the receipt commit are the bytes this tree has",
                "the D274 runner also requires every entry-program blob to be the same at the receipt commit and the closed head",
                "the focused two-commit experiment is run and committed, and the row for the target says holds_at_both",
                "only then is the lane-tier table edited for that target, with the worker-only justification removed"],
            "experiment_command_template": (
                "make lane-closedwave-experiment CLOSEDWAVE_WAVE=w17 "
                "RECEIPT_COMMIT=<validated receipt commit> "
                "CLOSED_HEAD=<validated closed head of the same wave>"),
            "after_experiment": [
                "inspect the experiment record; rows that do not say holds_at_both are not promoted",
                "move each evidenced row to closed_head_tier and remove only that row's worker-only justification",
                "run `make lane-check-tier-build` and `make lane-check-tier-check`",
                "run the focused lane-tier and closed-wave tests; broad validation remains integration-scope"],
            "false_promotion_refused": ("neither this script nor the scan edits scripts/lane_check_tier.py; "
                                        "the existing static gate is the mechanism that refuses stale worker-only "
                                        "rows once evidence exists")}


def build_report(root: Path = ROOT) -> dict:
    pin = (git_text(["rev-parse", "--verify", f"{PIN}^{{commit}}"], root) or "").strip()
    if pin != PIN:
        raise SystemExit(f"lane closedwave readiness: pinned wave-18 head {PIN} is not in this clone")
    subject = (git_text(["show", "-s", "--format=%s", pin], root) or "").strip()
    census = worker_check_census_at_pin(pin, root)
    targets = [cd.target_record(t, pin, root) for t in census["awaiting_closed_experiment"]]
    closure = cd.closure_record_at_pin(pin, root)
    pair_missing = not closure["closed_wave_pair_available_at_pin"]
    missing_current = [t["target"] for t in targets if not t["applicable_holds_at_both_at_pin"]]
    return {"schema": SCHEMA, "decision": DECISION, "lane": LANE,
            "what": ("pinned closed-wave lane-check completion readiness at the wave-18 integrated head: "
                     "which worker-only checks are deliberate covered recomputations, which are closed-wave "
                     "experiment debt, and the exact non-promoting evidence contract; not experiment evidence"),
            "reference": {"label": PIN_LABEL, "commit": pin, "subject": subject},
            "wave": WAVE,
            "wave17_closure_at_pin": closure,
            "worker_check_census_at_pin": census,
            "targets_at_pin": targets,
            "state_at_pin": {
                "kind": "waiting_for_closed_wave_pair" if pair_missing else "closed_pair_present_at_pin",
                "closed_wave_pair_missing_at_pin": pair_missing,
                "targets_without_applicable_current_byte_hold_at_pin": missing_current,
                "promoted_targets_at_pin": [],
                "statement": ("No closed wave-17 pair existed at the pinned head, and no applicable current-byte "
                              "holds-at-both experiment existed for the awaiting rows. The truthful state is "
                              "readiness for a later close, not completion.")},
            "completion_contract": completion_contract(census["awaiting_closed_experiment"]),
            "scan_interface": {
                "command": f"uv run python scripts/lane_closedwave_readiness.py scan --wave {WAVE}",
                "explicit_candidate": (f"uv run python scripts/lane_closedwave_readiness.py scan --wave {WAVE} "
                                       "--receipt-commit <commit> --closed-head <commit>"),
                "writes_nothing": True,
                "uses_current_table_only_to_report": True},
            "limits": [
                "This is pinned historical readiness, not a live closure gate and not a validation run.",
                "The scan is read-only operator machinery; a scan exit of zero means the evaluation completed, not that the debt is complete.",
                "Only recipes and entry-program blobs are byte-compared; imported modules remain outside the comparison, as in D202.",
                "A future wave close can make the experiment possible; it cannot make an unrun experiment into evidence.",
                "The covered strong checks are intentionally outside the tiers even after the closed-wave debt is complete."]}


def render(report: dict) -> str:
    census = report["worker_check_census_at_pin"]
    closure = report["wave17_closure_at_pin"]
    state = report["state_at_pin"]
    lines = [
        f"# Wave-17 closed-wave lane-check completion readiness ({DECISION})", "",
        ("Generated by `scripts/lane_closedwave_readiness.py` from immutable git objects at the pinned "
         "wave-18 integrated head. Do not edit; `check` compares both files. This is readiness machinery "
         "and a historical state record, not experiment evidence and not a promotion."), "",
        f"- Pinned reference: `{report['reference']['commit']}` ({report['reference']['label']}).",
        (f"- Wave `{report['wave']}` at the pin: terminal event `{closure['terminal_event']}`, "
         f"`receipts_closed` events {closure['receipts_closed_events']}, closing record present: "
         f"{'yes' if closure['closing_record_present'] else 'no'}."),
        f"- State at the pin: **{state['kind']}**. No target is promoted by this record.", "",
        "## Worker-only checks are not one kind of debt", "",
        (f"At the pin there are `{census['worker_only_checks']}` worker-only checks. "
         f"`{len(census['awaiting_closed_experiment'])}` are awaiting a closed-wave experiment of current bytes; "
         f"`{len(census['covered_strong_check'])}` are deliberate covered strong recomputations. Completion of "
         "the closed-wave debt therefore does not mean zero worker-only checks."), "",
        "| kind | targets | truthful reading |",
        "|---|---|---|",
        (f"| `awaiting_closed_experiment` | {', '.join(f'`{t}`' for t in census['awaiting_closed_experiment'])} | "
         "closed-wave experiment evidence is still owed before promotion |"),
        (f"| `covered_strong_check` | {', '.join(f'`{t}`' for t in census['covered_strong_check'])} | "
         "worker-only by design because a covering aggregate check is in force |"), "",
        "## Closed-wave debt rows at the pin", "",
        "| target | committed holds at the pin | applicable to pinned bytes | consequence |",
        "|---|---|---|---|"]
    for t in report["targets_at_pin"]:
        rows = ", ".join(f"`{r['verdict']}` in `{Path(r['record']).name}`"
                         for r in t["committed_experiment_rows_at_pin"]) or "none"
        lines.append(f"| `{t['target']}` | {rows} | "
                     f"{'yes' if t['applicable_holds_at_both_at_pin'] else 'no'} | remains worker-only |")
    contract = report["completion_contract"]
    lines += ["", "## Completion contract", ""]
    lines += [f"- {x}" for x in contract["required_before_promotion"]]
    lines += ["", f"Experiment command template: `{contract['experiment_command_template']}`", "",
              f"Runner temporal scope: {contract['runner_temporal_scope']}.", ""]
    lines += ["After the experiment:"]
    lines += [f"- {x}" for x in contract["after_experiment"]]
    lines += ["", "## Live scan", "",
              (f"`{report['scan_interface']['command']}` evaluates the current checkout read-only. With explicit "
               "commits it validates the candidate pair before printing any experiment command. It writes nothing, "
               "edits no table and promotes nothing."), "",
              "## Limits", ""]
    lines += [f"- {x}" for x in report["limits"]]
    return "\n".join(lines) + "\n"


def outputs(report: dict) -> dict[str, str]:
    return {OUT_JSON: dumps(report), OUT_MD: render(report)}


def problems_for(report: dict, written: dict[str, str | None]) -> list[str]:
    bad = []
    for rel, text in outputs(report).items():
        if written.get(rel) != text:
            bad.append(f"{rel} is not what scripts/lane_closedwave_readiness.py writes now: "
                       "run `uv run python scripts/lane_closedwave_readiness.py build`")
    state = report["state_at_pin"]
    if not state["closed_wave_pair_missing_at_pin"]:
        bad.append("the pinned state has a closed-wave pair: the waiting-for-closure reading is false")
    if state["promoted_targets_at_pin"]:
        bad.append("the pinned readiness record names a promoted target: false promotion")
    census = report["worker_check_census_at_pin"]
    if census["other_kind_rows"]:
        bad.append("a worker-only check at the pin is neither covered strong nor awaiting closed experiment")
    if report["completion_contract"]["automatic_promotion"]:
        bad.append("the completion contract permits automatic promotion")
    for target in census["awaiting_closed_experiment"]:
        row = next((t for t in report["targets_at_pin"] if t["target"] == target), None)
        if row is None:
            bad.append(f"no pinned target row for `{target}`")
        elif row["applicable_holds_at_both_at_pin"]:
            bad.append(f"`{target}` already has an applicable hold at the pin: readiness is not debt")
    return bad


# ------------------------------------------------------------------ live scan machinery

def ledger_rows_at(ref: str, wave: str, root: Path = ROOT) -> tuple[list[dict], str | None]:
    raw = file_at(ref, f"results/ci/walks/{wave}.jsonl", root)
    if raw is None:
        return [], "the ledger is absent at the candidate closed head"
    rows = []
    for n, line in enumerate(raw.decode().splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            return [], f"ledger row {n} is not JSON"
    return rows, None


def validate_candidate_pair(wave: str, receipt_commit: str, closed_head: str,
                            root: Path = ROOT) -> dict:
    """Validate that two commits are the receipt commit and closed head of one closed wave.

    The checks are evidence-shape checks only. They do not rerun receipts and do not say
    that any lane check held; they decide whether the pair is even the kind of pair the
    D202 experiment is defined on.
    """
    problems = []
    a = (git_text(["rev-parse", "--verify", f"{receipt_commit}^{{commit}}"], root) or "").strip()
    b = (git_text(["rev-parse", "--verify", f"{closed_head}^{{commit}}"], root) or "").strip()
    if not a or not b:
        return {"receipt_commit": receipt_commit, "closed_head": closed_head, "valid": False,
                    "problems": ["a candidate commit is not in this clone"], "facts": {}}
    facts = {"receipt_commit": a, "closed_head": b}
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=root,
                              check=False).returncode == 0
    facts["closed_head_descends_from_receipt_commit"] = ancestor
    if not ancestor:
        problems.append("the closed head does not descend from the receipt commit")
    try:
        da, db = SG.content_digest(a, root), SG.content_digest(b, root)
    except subprocess.CalledProcessError:
        da = db = None
        problems.append("a content digest could not be computed")
    facts["content_tree_sha256"] = {"receipt_commit": da, "closed_head": db}
    facts["same_contents_outside_results_ci"] = da == db
    if da != db:
        problems.append("the two commits do not have the same contents outside results/ci")
    changed = (git_text(["diff", "--name-only", a, b], root) or "").splitlines()
    outside = [p for p in changed if not p.startswith("results/ci/")]
    facts["paths_changed_outside_results_ci"] = outside
    if outside:
        problems.append("a file outside results/ci differs between the candidate commits")
    rows, why = ledger_rows_at(b, wave, root)
    if why:
        problems.append(why)
    closed_rows = [r for r in rows if r.get("event") == "receipts_closed"]
    terminal = rows[-1] if rows else {}
    facts["ledger_rows_at_closed_head"] = len(rows)
    facts["terminal_event"] = terminal.get("event")
    facts["receipts_closed_events"] = len(closed_rows)
    if terminal.get("event") != "receipts_closed":
        problems.append("the ledger at the candidate closed head does not terminate in receipts_closed")
    elif da and terminal.get("content_tree_sha256") != da:
        problems.append("the terminal receipts_closed row is about other contents")
    elif not isinstance(terminal.get("files"), dict):
        problems.append("the terminal receipts_closed row does not bind a file set")
    else:
        mismatched = []
        for path, want in sorted(terminal["files"].items()):
            raw = file_at(b, path, root)
            if raw is None or sha256(raw) != want or not path.startswith("results/ci/"):
                mismatched.append(path)
        facts["receipts_closed_files_binding_holds"] = not mismatched
        if mismatched:
            problems.append("the terminal receipts_closed row does not bind the bytes at the candidate closed head: "
                            + ", ".join(mismatched[:3]))
    upper = wave.upper()
    for rel in (f"results/ci/{upper}_CLOSING.md", f"results/ci/{upper}_CLOSING_OUTCOME.md"):
        present = file_at(b, rel, root) is not None
        facts[f"{rel}_present"] = present
        if not present:
            problems.append(f"{rel} is absent at the candidate closed head")
    for name in RECEIPT_FILES:
        raw = file_at(b, f"results/ci/{name}", root)
        if raw is None:
            problems.append(f"results/ci/{name} is absent at the candidate closed head")
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            problems.append(f"results/ci/{name} is not JSON at the candidate closed head")
            continue
        facts[f"{name}_commit"] = rec.get("commit")
        facts[f"{name}_content_tree_sha256"] = rec.get("content_tree_sha256")
        facts[f"{name}_all_steps_passed"] = rec.get("all_steps_passed")
        if rec.get("commit") != a:
            problems.append(f"results/ci/{name} does not name the candidate receipt commit")
        if da and rec.get("content_tree_sha256") != da:
            problems.append(f"results/ci/{name} is about other contents")
        if rec.get("all_steps_passed") is not True:
            problems.append(f"results/ci/{name} is not a green receipt at the candidate closed head")
    raw_outcome = file_at(b, f"results/ci/{upper}_CLOSING_OUTCOME.md", root)
    raw_release = file_at(b, "results/ci/RELEASE_CLOSURE.json", root)
    if raw_release is None:
        problems.append("results/ci/RELEASE_CLOSURE.json is absent at the candidate closed head")
    else:
        try:
            release = json.loads(raw_release)
        except json.JSONDecodeError:
            release = None
            problems.append("results/ci/RELEASE_CLOSURE.json is not JSON at the candidate closed head")
        if release is not None:
            facts["release_closure_verdict"] = release.get("verdict")
            facts["release_layers_hold"] = release.get("layers_hold")
            key = f"results/ci/{upper}_CLOSING_OUTCOME.md"
            pinned = ((release.get("layer_files_sha256") or {}).get("ci") or {}).get(key)
            facts["release_closure_names_wave_outcome_bytes"] = bool(
                raw_outcome and pinned == sha256(raw_outcome))
            layers = release.get("layers_hold")
            if (release.get("verdict") != "closed" or not isinstance(layers, dict) or not layers
                    or not all(layers.values())):
                problems.append("the release closure at the candidate closed head is not a closed all-layers record")
            if not facts["release_closure_names_wave_outcome_bytes"]:
                problems.append("the release closure does not name the wave outcome bytes at the candidate closed head")
    return {"receipt_commit": a, "closed_head": b, "valid": not problems,
            "problems": problems, "facts": facts}


def current_debt_targets(root: Path = ROOT) -> list[str]:
    """Live closed-wave debt rows, plus historical rows whose closed placement needs auditing.

    DEBT_TARGETS is the pinned wave-18 census, not a freeze of every row's present placement.
    A row lawfully repaired into the suite is no longer closed-wave debt. A row moved into the
    closed-head tier stays in the scan so a missing current-byte hold is named as a false
    promotion rather than silently dropped.
    """
    rows = []
    for target in DEBT_TARGETS:
        row = next((r for r in lt.TABLE if r["target"] == target), None)
        if row is None:
            continue
        kind = (lt.WORKER_JUSTIFICATIONS.get(target) or {}).get("kind")
        if row["placement"] == lt.CLOSED or (row["placement"] == lt.WORKER
                                             and kind == lt.AWAITING_CLOSED_EXPERIMENT):
            rows.append(target)
    for r in lt.TABLE:
        if (r["target"] not in rows and r["placement"] == lt.WORKER
                and (lt.WORKER_JUSTIFICATIONS.get(r["target"]) or {}).get("kind") == lt.AWAITING_CLOSED_EXPERIMENT):
            rows.append(r["target"])
    return rows


def current_byte_facts(target: str, receipt_commit: str, root: Path = ROOT) -> dict:
    now_targets = SG.make_targets(root)
    now_cmds, now_why = lt.recipe(target, now_targets)
    old_cmds, old_why = cd.recipe_at(receipt_commit, target, root)
    now_programs = sorted({c[0] for c in now_cmds})
    old_programs = sorted({c[0] for c in old_cmds})
    programs = []
    for prog in sorted(set(now_programs) | set(old_programs)):
        now_blob = lt.blob_of(prog, root)
        old_blob = cd.blob_at(receipt_commit, prog, root)
        programs.append({"path": prog, "receipt_commit_blob": old_blob, "current_blob": now_blob,
                         "same_bytes": bool(now_blob and now_blob == old_blob)})
    recipe_same = not now_why and not old_why and now_cmds == old_cmds
    applicable = bool(recipe_same and programs and all(p["same_bytes"] for p in programs))
    return {"target": target, "recipe_same_as_receipt_commit": recipe_same,
            "recipe_problem_now": now_why, "recipe_problem_at_receipt_commit": old_why,
            "program_bytes": programs, "applicable_to_current_entry_bytes": applicable}


def target_scan(target: str, pair: dict | None, root: Path = ROOT) -> dict:
    row = next((r for r in lt.TABLE if r["target"] == target), None)
    placement = row["placement"] if row else "missing_from_table"
    wanted = row.get("wanted") if row else None
    current, _superseded = lt.experiment_verdicts(root)
    current_holds = [name for verdict, name in current.get(target, []) if verdict == "holds_at_both"]
    out = {"target": target, "placement": placement, "wanted": wanted,
           "current_byte_holds_at_both_records": current_holds,
           "promotion_action_taken": "none"}
    if row is None:
        out["state"] = "missing_from_lane_table"
        return out
    if placement == lt.CLOSED and not current_holds:
        out["state"] = "false_promotion_no_current_byte_hold"
        return out
    if placement == lt.CLOSED:
        out["state"] = "complete_in_closed_head_tier"
        return out
    if current_holds:
        out["state"] = "evidence_exists_manual_table_transition_required"
        return out
    if pair is None or not pair.get("valid"):
        out["state"] = "waiting_for_validated_closed_wave_pair"
        return out
    facts = current_byte_facts(target, pair["receipt_commit"], root)
    out["current_byte_facts"] = facts
    same_pair = []
    for exp in lt.experiments(root):
        if (exp.get("receipt_commit") == pair["receipt_commit"]
                and exp.get("closed_head") == pair["closed_head"]):
            hit = next((t for t in exp.get("targets", []) if t.get("target") == target), None)
            if hit:
                same_pair.append(hit.get("verdict"))
    out["verdicts_in_candidate_pair_records"] = same_pair
    if not facts["applicable_to_current_entry_bytes"]:
        out["state"] = "blocked_candidate_pair_is_of_other_entry_bytes"
    elif "holds_at_both" in same_pair:
        out["state"] = "evidence_exists_manual_table_transition_required"
    elif same_pair:
        out["state"] = "experiment_ran_and_did_not_hold"
    else:
        out["state"] = "ready_to_run_closed_wave_experiment"
    return out


def live_closure_state(wave: str, root: Path = ROOT) -> dict:
    f = root / "results" / "ci" / "walks" / f"{wave}.jsonl"
    rows = []
    if f.is_file():
        rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    terminal = rows[-1] if rows else {}
    return {"ledger_path": str(f.relative_to(root)) if f.is_file() else None,
            "ledger_rows": len(rows), "terminal_event": terminal.get("event"),
            "receipts_closed_events": sum(1 for r in rows if r.get("event") == "receipts_closed"),
            "closed_wave_pair_visible_in_worktree": terminal.get("event") == "receipts_closed"}


def inferred_candidate(wave: str, root: Path = ROOT) -> tuple[dict | None, str | None]:
    state = live_closure_state(wave, root)
    if not state["closed_wave_pair_visible_in_worktree"]:
        return None, None
    receipt_file = root / "results" / "ci" / "validation_receipt.json"
    if not receipt_file.is_file():
        return None, "the ledger is closed but the local validation receipt is absent"
    receipt = json.loads(receipt_file.read_text()).get("commit")
    head = git_text(["rev-parse", "HEAD"], root)
    if not receipt or not head:
        return None, "the receipt commit or HEAD could not be read"
    return {"receipt_commit": receipt, "closed_head": head,
            "inference": "current worktree terminal closure plus HEAD as the candidate closed head"}, None


def scan(wave: str = WAVE, receipt_commit: str | None = None, closed_head: str | None = None,
         root: Path = ROOT) -> dict:
    problems = []
    inference = None
    if bool(receipt_commit) != bool(closed_head):
        problems.append("--receipt-commit and --closed-head must be given together")
    pair = None
    if receipt_commit and closed_head:
        pair = validate_candidate_pair(wave, receipt_commit, closed_head, root)
        inference = "explicit_candidate"
    else:
        inferred, why = inferred_candidate(wave, root)
        if why:
            problems.append(why)
        if inferred:
            inference = inferred["inference"]
            pair = validate_candidate_pair(wave, inferred["receipt_commit"], inferred["closed_head"], root)
    targets = [target_scan(t, pair, root) for t in current_debt_targets(root)]
    ready = [t["target"] for t in targets if t["state"] == "ready_to_run_closed_wave_experiment"]
    false = [t["target"] for t in targets if t["state"] == "false_promotion_no_current_byte_hold"]
    command = None
    if pair and pair["valid"] and ready:
        command = ("make lane-closedwave-experiment "
                   f"CLOSEDWAVE_WAVE={wave} RECEIPT_COMMIT={pair['receipt_commit']} "
                   f"CLOSED_HEAD={pair['closed_head']}")
    states = {}
    for t in targets:
        states[t["state"]] = states.get(t["state"], 0) + 1
    return {"schema": SCAN_SCHEMA, "decision": DECISION, "lane": LANE, "wave": wave,
            "what": ("a read-only live scan of closed-wave lane-check debt; zero exit means the scan completed, "
                     "not that the debt is complete"),
            "evaluated_at_head": (git_text(["rev-parse", "HEAD"], root) or "").strip(),
            "live_closure_state": live_closure_state(wave, root),
            "candidate_inference": inference,
            "candidate_pair": pair,
            "scan_input_problems": problems,
            "targets": targets,
            "states": dict(sorted(states.items())),
            "false_promotions": false,
            "experiment_command": command,
            "non_promotion": ("no table row, placement, worker justification, experiment record or artifact is "
                              "written or changed by scan")}


def build(root: Path = ROOT) -> int:
    report = build_report(root)
    for rel, text in outputs(report).items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    print(f"lane closedwave readiness: wrote {OUT_JSON} and {OUT_MD}; no experiment was run")
    return OK


def check(root: Path = ROOT, out=print) -> int:
    report = build_report(root)
    written = {}
    for rel in outputs(report):
        f = root / rel
        written[rel] = f.read_text() if f.is_file() else None
    bad = problems_for(report, written)
    for b in bad:
        out(f"lane closedwave readiness: {b}")
    if not bad:
        out(f"lane closedwave readiness ({DECISION}): the pinned readiness record is current; "
            "no target was run or promoted")
    return REFUSED if bad else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "check", "scan"))
    ap.add_argument("--wave", default=WAVE)
    ap.add_argument("--receipt-commit")
    ap.add_argument("--closed-head")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        return build(ROOT)
    if a.cmd == "check":
        return check(ROOT)
    rec = scan(a.wave, a.receipt_commit, a.closed_head, ROOT)
    print(dumps(rec), end="")
    return REFUSED if rec["scan_input_problems"] else OK


if __name__ == "__main__":
    sys.exit(main())
