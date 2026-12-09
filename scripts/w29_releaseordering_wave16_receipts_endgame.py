"""Operator/machine endgame packet: release ordering STALE/OPEN with wave-16 receipts in the active slot (D379, post hoc).

    uv run python scripts/w29_releaseordering_wave16_receipts_endgame.py          # write the packet
    uv run python scripts/w29_releaseordering_wave16_receipts_endgame.py --check  # write nothing; fail if stale

The wave-28 verifier left release ordering STALE/OPEN with the three top-level receipt
slots holding wave-16 archive bytes. This packet lays the lawful repair choices next to
each other for the operator, with what each one writes, what it may claim and what it
does not do. Nothing in it is typed by hand:

  * the pinned state is recomputed from git objects of the pinned wave-28 integrated head
    (never the working tree): the commit the indexes name, the source digests, and the
    slot machine's own row for each receipt;
  * the ordered repair sequence and its non-effects are `release_ordering.LAYERS`,
    `STEP_EFFECTS` and `STEP_NON_EFFECTS` (D370);
  * the choices are the D354 open-layer model's `lawful_integration_moves`, read from the
    committed MODEL.json, and the wave-17 blocker is the committed D285/D355 artifacts.

It chooses nothing. It runs no validation, starts no hosted workflow, opens no network
connection, writes or transfers no receipt, pushes no branch and closes no ordering or wave.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_ordering as ro

SCHEMA = "malha-w29-releaseordering-wave16-receipts-endgame/1"
DECISION = "D379"
PIN = {"branch": "hillclimb/w28-integrated-malha",
       "head": "a7066b25c494e364eba3c0190b08c62b2af612f7"}
OUT = ROOT / "results/release_ordering_endgame"
PACKET = OUT / "W29_WAVE16_RECEIPTS_PACKET.json"
NOTE = OUT / "W29_WAVE16_RECEIPTS_PACKET.md"
MODEL = "results/ci/release_ci_openlayer/MODEL.json"
ADMISSION = "results/closure_posthoc/w17_execution_resume_admission.json"
CANDIDATE_PUSH = "results/closure_posthoc/w17_candidate_push_endgame.json"
INPUTS = (MODEL, ADMISSION, CANDIDATE_PUSH)
# A move of the D354 model that is not available as a choice now, and the reading that says so.
UNAVAILABLE = ("blocked_now", "not_lawful_now", "forbidden_in_this_tree")
BOUNDARY = {
    "makes_owner_or_release_decision": False, "chooses_among_the_choices": False,
    "runs_validation": False, "starts_or_fetches_a_hosted_run": False,
    "writes_or_transfers_a_receipt": False, "pushes_a_branch": False,
    "closes_release_ordering": False, "closes_a_wave": False,
    "tags_uploads_or_publishes": False,
}


def _crc():
    name = "_malha_w29_ci_receipt_closure"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "results/ci/ci_receipt_closure.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def dumps(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def pinned_state(repo: Path = ROOT) -> dict:
    """The state of the pinned head, from its git objects only."""
    crc = _crc()
    head = PIN["head"]
    if not ro.has_commit(head, repo):
        return {"pin": PIN, "commit_present": False,
                "problems": [f"{head} is not a commit of this clone"]}
    named = {}
    for rel, key in ro.INDEXES.items():
        data = crc.blob(repo, head, f"{rel}/{key}")
        named[rel] = json.loads(data)["source"]["commit"] if data is not None else None
    commits = set(named.values())
    src = next(iter(commits)) if len(commits) == 1 else None
    problems = []
    if src is None or not ro.has_commit(src, repo):
        problems.append("the indexes of the pinned head do not name one commit of this clone")
        moved = None
    else:
        moved = ro.source_digest(head, repo) != ro.source_digest(src, repo)
    rows = crc.receipt_rows_at(head, repo)
    return {
        "pin": PIN, "commit_present": True, "problems": problems,
        "index_source_commit": named,
        "source_moved_since_index": moved,
        "verdict_basis": "source_movement" if moved else None,
        "slot_rows": rows,
        "slot_reading": {
            "status_counts": {st: sum(1 for r in rows if r.get("status") == st)
                              for st in sorted({str(r.get("status")) for r in rows})},
            "stored_waves": sorted({w for r in rows for w in r.get("stored_waves", [])}),
            "all_are_stored_archive_byte_copies": bool(rows) and all(
                "byte_identical_to_stored_receipt" in r.get("codes", []) for r in rows),
            "run_commits": sorted({str(r.get("run_commit")) for r in rows}),
            "none_is_red_or_incomplete": all(r.get("red_or_incomplete") is False for r in rows),
        },
    }


def repair_sequence() -> list[dict]:
    """The D370 sequence from a source-movement verdict: every layer, in the closing order."""
    return [{"order": i + 1, "layer": name, "command": step,
             "effect": ro.STEP_EFFECTS[name], "does_not": ro.STEP_NON_EFFECTS[name]}
            for i, (name, _, _, step, _) in enumerate(ro.LAYERS)]


def build(repo: Path = ROOT) -> dict:
    model = json.loads((repo / MODEL).read_text())
    adm = json.loads((repo / ADMISSION).read_text())
    cand = json.loads((repo / CANDIDATE_PUSH).read_text())
    moves = model["lawful_integration_moves"]
    blocker = cand["exact_machine_visible_blocker"]
    seq = repair_sequence()
    slot_move = next(m for m in moves if m["id"] == "transfer_active_slot")
    return {
        "schema": SCHEMA, "decision": DECISION, "boundary": BOUNDARY,
        "inputs": {rel: hashlib.sha256((repo / rel).read_bytes()).hexdigest() for rel in INPUTS},
        "pinned_state": pinned_state(repo),
        "live_verdict_command": "make release-order",
        "repair_sequence": seq,
        "repair_sequence_slot_dependency": {
            "layer": "ci",
            "command": seq[-1]["command"],
            "writes_slot_files": model["one_slot_contract"]["receipt_files"],
            "governed_by_move": slot_move["id"],
            "move_status": slot_move["status"],
            "preconditions_all": slot_move["preconditions_all"],
            "replacement_rule": model["one_slot_contract"]["replacement_rule"],
            "open_wave": model["one_slot_contract"]["open_wave"],
            "open_wave_branch": model["one_slot_contract"]["open_wave_branch"],
        },
        "choices": [{**m, "available_now": m["status"] not in UNAVAILABLE} for m in moves],
        "wave17_blocker": {
            "admission_verdict": adm["admission"]["verdict"],
            "resume_now": adm["admission"]["resume_now"],
            "first_unheld_precondition": adm["admission"]["first_unheld_precondition"],
            "ordered_lawful_gate": adm["admission"]["ordered_lawful_gate"],
            "ref": blocker["ref"],
            "observed_sha_pinned_not_live": blocker["observed_sha"],
            "required_sha_for_fixedpoint_resume": blocker["required_sha_for_fixedpoint_resume"],
            "blocking_command_not_run": blocker["blocking_command_not_run"],
            "integration_executable_next_step": blocker["integration_executable_next_step"],
            "worker_executable_next_step": blocker["worker_executable_next_step"],
            "worker_checkout_head_command_lawful":
                blocker["literal_head_push_source_exactness"]["worker_checkout_head_command_lawful"],
            "candidate_push_if_performed": {
                k: v for k, v in cand["facts"]["candidate_push_if_performed"].items()
                if not isinstance(v, (dict, list))},
        },
        "non_claims": [
            "the pinned state is of the pinned commit; the live verdict is `make release-order` at HEAD",
            "the wave-17 remote ref is the pinned D285/D355 observation, not a live reading",
            ("no choice is recommended, taken or decided here; an unavailable choice is listed so "
            "that its absence is not read as permission"),
            ("green validation of the pinned head or of any other head credits no slot, closes "
            "no ordering and closes no wave"),
        ],
    }


def problems(rec: dict) -> list[str]:
    """Negative controls: what makes a packet unusable whatever the tree is."""
    bad = []
    if rec.get("schema") != SCHEMA:
        return [f"packet schema is {rec.get('schema')!r}"]
    if rec.get("boundary") != BOUNDARY or any(rec["boundary"].values()):
        bad.append("the boundary claims an action this packet never takes")
    st = rec.get("pinned_state") or {}
    bad += list(st.get("problems") or [])
    if st.get("commit_present"):
        if st.get("verdict_basis") != "source_movement":
            bad.append("the pinned head is not STALE by source movement")
        reading = st.get("slot_reading") or {}
        if reading.get("status_counts") != {"stale_moved_archived_receipt": len(ro.ci.RECEIPTS)}:
            bad.append("the pinned slot rows are not all stale moved archived receipts")
        if reading.get("stored_waves") != ["w16"]:
            bad.append("the pinned slot bytes are not the wave-16 archive's")
    seq = rec.get("repair_sequence") or []
    if [s.get("command") for s in seq] != [step for _, _, _, step, _ in ro.LAYERS]:
        bad.append("the repair sequence is not the closing order")
    for s in seq:
        if s.get("does_not") != ro.STEP_NON_EFFECTS.get(s.get("layer")):
            bad.append(f"repair step {s.get('layer')} lost its machine-fixed non-effect")
    dep = rec.get("repair_sequence_slot_dependency") or {}
    by_id = {c.get("id"): c for c in rec.get("choices") or []}
    slot = by_id.get(dep.get("governed_by_move")) or {}
    if dep.get("move_status") != slot.get("status") or slot.get("probe_can_authorize") is not False:
        bad.append("the ci step is not bound to the slot-transfer move as the model has it")
    for c in by_id.values():
        if c.get("available_now") != (c.get("status") not in UNAVAILABLE):
            bad.append(f"choice {c.get('id')} is offered against its model status")
        if not c.get("claim_forbidden"):
            bad.append(f"choice {c.get('id')} lost its forbidden claim")
    w17 = rec.get("wave17_blocker") or {}
    if w17.get("resume_now") is False and by_id.get("resume_wave17_fixedpoint_closure", {}).get("available_now"):
        bad.append("wave-17 resume is offered while its admission is blocked")
    if w17.get("worker_checkout_head_command_lawful") is not False:
        bad.append("the packet lets a worker checkout push the wave-17 branch")
    return bad


def render(rec: dict) -> str:
    st, w17, dep = rec["pinned_state"], rec["wave17_blocker"], rec["repair_sequence_slot_dependency"]
    o = [
        "# Release ordering STALE/OPEN with wave-16 receipts in the active slot — operator packet (D379)",
        "",
        "Machine-generated by `scripts/w29_releaseordering_wave16_receipts_endgame.py`; do not edit.",
        "The machine-readable packet is `W29_WAVE16_RECEIPTS_PACKET.json` beside this file.",
        "",
        "**This packet decides nothing.** It runs no validation, writes or transfers no receipt,",
        "pushes no branch, and closes no ordering and no wave. Which choice to take, if any, is",
        "an owner/integration decision that is not made here.",
        "",
        "## Pinned state (git objects of the pinned head, not the working tree)",
        "",
        f"- branch `{st['pin']['branch']}`, head `{st['pin']['head']}`",
    ]
    if not st["commit_present"]:
        o.append("- the pinned commit is not in this clone; nothing below it is recomputed")
    else:
        for rel, c in sorted(st["index_source_commit"].items()):
            o.append(f"- `{rel}` names source commit `{c}`")
        o += [(f"- source moved since the indexes: `{st['source_moved_since_index']}`; "
              f"verdict basis `{st['verdict_basis']}`"),
              "",
              "| slot file | status | stored source | run commit | red or incomplete |",
              "|---|---|---|---|---|"]
        for r in st["slot_rows"]:
            o.append(f"| `{r['path']}` | `{r['status']}` | "
                     f"{', '.join(f'`{s}`' for s in r.get('stored_sources', []))} | "
                     f"`{r.get('run_commit')}` | `{r.get('red_or_incomplete')}` |")
        o += ["", f"Slot action, in the slot machine's words: {st['slot_rows'][0]['action']}."]
    o += ["", f"The live verdict at any head is `{rec['live_verdict_command']}`.", "",
          "## The ordered repair sequence (D370) and what each step does not do", "",
          "| # | layer | command | effect | does not |", "|---|---|---|---|---|"]
    for s in rec["repair_sequence"]:
        o.append(f"| {s['order']} | `{s['layer']}` | `{s['command']}` | {s['effect']} | {s['does_not']} |")
    o += ["",
          (f"The `{dep['layer']}` step writes the active slot, so it is governed by the model move "
          f"`{dep['governed_by_move']}`, whose status is `{dep['move_status']}`: it needs all of "
          f"{', '.join(f'`{p}`' for p in dep['preconditions_all'])}. The slot is owned by open wave "
          f"`{dep['open_wave']}` (`{dep['open_wave_branch']}`). Rule: {dep['replacement_rule']}."),
          "", "## Choices (D354 model moves), in the model's order", ""]
    for c in rec["choices"]:
        o += [f"### `{c['id']}` — `{c['status']}` — available now: `{c['available_now']}`", ""]
        if c.get("blocked_by"):
            o.append(f"- blocked by: `{c['blocked_by']}`")
        if c.get("preconditions_all"):
            o.append("- needs all of: " + ", ".join(f"`{p}`" for p in c["preconditions_all"]))
        if c.get("missing"):
            o.append("- missing: " + "; ".join(c["missing"]))
        if c.get("runs"):
            o.append("- runs: " + "; ".join(f"`{r}`" for r in c["runs"]))
        o.append("- writes: " + ("; ".join(f"`{w}`" for w in c["writes"]) if c.get("writes") else "nothing"))
        if c.get("does_not_write"):
            o.append("- does not write: " + "; ".join(f"`{w}`" for w in c["does_not_write"]))
        o += [f"- may claim: {c['claim_permitted']}", f"- may not claim: {c['claim_forbidden']}",
              f"- why: {c['why']}", ""]
    o += ["## The wave-17 blocker (pinned D285/D355 evidence, not a live reading)", "",
          (f"- admission: `{w17['admission_verdict']}`, resume now `{w17['resume_now']}`, first unheld "
          f"precondition `{w17['first_unheld_precondition']}`"),
          (f"- `{w17['ref']}` was observed at `{w17['observed_sha_pinned_not_live']}`; resume requires "
          f"`{w17['required_sha_for_fixedpoint_resume']}`"),
          f"- command not run: `{w17['blocking_command_not_run']}`",
          (f"- integration next step: `{w17['integration_executable_next_step']}`; worker next step: "
          f"`{w17['worker_executable_next_step']}`; lawful from a worker checkout: "
          f"`{w17['worker_checkout_head_command_lawful']}`"),
          "- ordered gate:"]
    o += [f"  {i}. {g}" for i, g in enumerate(w17["ordered_lawful_gate"], 1)]
    o += ["- if the candidate push were performed: " + ", ".join(
        f"`{k}` = `{v}`" for k, v in sorted(w17["candidate_push_if_performed"].items())),
          "", "## Non-claims", ""]
    o += [f"- {n}" for n in rec["non_claims"]]
    return "\n".join(o) + "\n"


def outputs(repo: Path = ROOT) -> dict[Path, str]:
    rec = build(repo)
    return {PACKET: dumps(rec), NOTE: render(rec)}


def check(out=print) -> int:
    rec = build()
    bad = problems(rec)
    if not rec["pinned_state"]["commit_present"]:
        # A shallow clone cannot recompute the pin; the committed packet is then held to
        # its own controls only, and this is said rather than passed off as a recomputation.
        out("w29-releaseordering-endgame: pinned commit absent; byte comparison not possible")
        committed = json.loads(PACKET.read_text()) if PACKET.is_file() else {}
        bad = problems(committed) if committed else ["the packet is absent"]
    else:
        for path, text in outputs().items():
            if not path.is_file() or path.read_text() != text:
                bad.append(f"{path.relative_to(ROOT).as_posix()} is stale; rerun without --check")
    for b in bad:
        out(f"w29-releaseordering-endgame: {b}")
    if not bad:
        out("w29-releaseordering-endgame: ok")
    return 1 if bad else 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--check"]:
        return check()
    if argv:
        print(__doc__)
        return 2
    rec = build()
    bad = problems(rec)
    for b in bad:
        print(f"w29-releaseordering-endgame: {b}")
    if bad:
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    for path, text in outputs().items():
        path.write_text(text)
        print(f"wrote {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
