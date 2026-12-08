"""The wave-17 post-integration closed-wave lane-check experiment debt (D253).

    uv run python scripts/lane_closedwave_debt.py build   # write the pinned historical record
    uv run python scripts/lane_closedwave_debt.py check   # recompute it from git objects; write nothing

The wave-17 integration left two lane-check targets worker-only because their only
closed-wave experiment evidence was of superseded entry-program bytes. A new experiment
cannot be manufactured from that state: the experiment defined by D202 needs the receipt
commit and the closed head of one closed wave, and wave 17 had not closed at its pushed
integrated head. This script pins that post-integration state by commit, reads immutable git
objects (the pinned head and the older experiment commits its records name), and writes a
historical non-applicability record. It does not run either check, does not promote either
target, and says nothing about whether wave 17 later closed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D253"
LANE = "lane-check-closedwave-experiment-completion"
WAVE = "w17"
INTEGRATED_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
SCHEMA = "malha-lane-closedwave-debt/1"
OUT_DIR = "results/lane_check_tier"
OUT_JSON = f"{OUT_DIR}/W17_CLOSEDWAVE_DEBT.json"
OUT_MD = f"{OUT_DIR}/W17_CLOSEDWAVE_DEBT.md"
TARGETS = ("slot-handover-rehearsal-check", "revenue-field-cascade-check")
OK, REFUSED = 0, 2


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_bytes(args: list[str], root: Path = ROOT) -> bytes | None:
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    return p.stdout if p.returncode == 0 else None


def git_text(args: list[str], root: Path = ROOT) -> str | None:
    data = git_bytes(args, root)
    return data.decode() if data is not None else None


def blob_at(ref: str, rel: str, root: Path = ROOT) -> str | None:
    p = subprocess.run(["git", "rev-parse", "--verify", f"{ref}:{rel}"], cwd=root,
                       capture_output=True, text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 else None


def file_at(ref: str, rel: str, root: Path = ROOT) -> bytes | None:
    return git_bytes(["show", f"{ref}:{rel}"], root)


def make_targets_from_text(text: str) -> dict[str, list[str]]:
    """The Makefile reader of scripts/lane_check_tier.py, copied so this record reads the
    relevant commit's Makefile rather than the moving table in that script."""
    targets: dict[str, list[str]] = {}
    cur = None
    for ln in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):(?!=)(.*)$", ln)
        if m:
            cur = m.group(1)
            targets[cur] = [m.group(2).split("##")[0]]
        elif ln.startswith("\t") and cur:
            targets[cur].append(ln.strip())
        elif ln.strip() and not ln.startswith("#"):
            cur = None
    return targets


def recipe(target: str, targets: dict[str, list[str]]) -> tuple[list[list[str]], str | None]:
    """The leaf recipe as scripts/lane_check_tier.py runs it, or why it cannot run."""
    lines = targets.get(target)
    if lines is None:
        return [], "not a target of the Makefile"
    if lines[0].strip():
        return [], f"has prerequisites (`{lines[0].strip()}`): an aggregate, not a leaf"
    cmds = []
    for ln in lines[1:]:
        ln = re.sub(r"\$\(if [^()]*(?:\([^()]*\)[^()]*)*\)", "", ln.lstrip("@")).strip()
        if "$" in ln or "|" in ln or ";" in ln or "&" in ln:
            return [], f"a recipe line needs a variable or a shell: `{ln[:80]}`"
        m = re.match(r"^uv run python (\S+\.py)\b(.*)$", ln)
        if not m:
            return [], f"a recipe line is not `uv run python <program>`: `{ln[:80]}`"
        cmds.append([m.group(1), *shlex.split(m.group(2))])
    return (cmds, None) if cmds else ([], "has no recipe")


def recipe_at(ref: str, target: str, root: Path = ROOT):
    text = git_text(["show", f"{ref}:Makefile"], root)
    if text is None:
        return [], "the Makefile is not in the commit"
    return recipe(target, make_targets_from_text(text))


def experiment_paths_at(ref: str, root: Path = ROOT) -> list[str]:
    out = git_text(["ls-tree", "-r", "--name-only", ref, "--", OUT_DIR], root) or ""
    return sorted(x for x in out.splitlines()
                  if Path(x).name.startswith("experiment_") and x.endswith(".json"))


def target_record(target: str, pin: str, root: Path = ROOT) -> dict:
    pin_cmds, pin_why = recipe_at(pin, target, root)
    pin_programs = sorted({c[0] for c in pin_cmds})
    rows = []
    applicable_holds = []
    for path in experiment_paths_at(pin, root):
        raw = file_at(pin, path, root)
        if raw is None:
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            continue
        hit = next((t for t in rec.get("targets", []) if t.get("target") == target), None)
        if hit is None:
            continue
        old = rec.get("receipt_commit", "")
        old_cmds, old_why = recipe_at(old, target, root) if old else ([], "no receipt commit")
        old_programs = sorted({c[0] for c in old_cmds})
        programs = []
        for prog in sorted(set(pin_programs) | set(old_programs)):
            old_blob = blob_at(old, prog, root) if old else None
            pin_blob = blob_at(pin, prog, root)
            programs.append({"path": prog, "experiment_receipt_blob": old_blob,
                             "pin_blob": pin_blob, "same_bytes": bool(old_blob and old_blob == pin_blob)})
        recipe_same = not pin_why and not old_why and pin_cmds == old_cmds
        applicable = bool(recipe_same and programs and all(p["same_bytes"] for p in programs))
        why_not = []
        if not recipe_same:
            why_not.append("recipe_differs_or_is_not_a_leaf")
        if programs and not all(p["same_bytes"] for p in programs):
            why_not.append("entry_program_blob_differs")
        row = {"record": path, "record_sha256": sha256(raw), "receipt_commit": old,
               "closed_head": rec.get("closed_head"), "verdict": hit.get("verdict"),
               "applicable_to_pin_entry_bytes": applicable,
               "not_applicable_because": why_not,
               "recipe_same_as_pin": recipe_same, "program_bytes": programs}
        rows.append(row)
        if applicable and hit.get("verdict") == "holds_at_both":
            applicable_holds.append(path)
    return {"target": target,
            "recipe_at_pin": [" ".join(c) for c in pin_cmds],
            "recipe_problem_at_pin": pin_why,
            "entry_programs_at_pin": [{"path": p, "git_blob": blob_at(pin, p, root)}
                                      for p in pin_programs],
            "committed_experiment_rows_at_pin": rows,
            "applicable_holds_at_both_at_pin": applicable_holds,
            "conclusion": ("no_current_byte_closed_wave_experiment_at_pin" if not applicable_holds
                           else "current_byte_closed_wave_experiment_exists_at_pin"),
            "required_future_evidence": (
                "after a wave containing these entry-program bytes closes, run the D202 "
                "two-commit experiment for this target at that wave's receipt commit and closed head; "
                "a wave-16 rerun would measure the superseded bytes again")}


def closure_record_at_pin(pin: str, root: Path = ROOT) -> dict:
    ledger_rel = f"results/ci/walks/{WAVE}.jsonl"
    raw = file_at(pin, ledger_rel, root)
    rows = []
    if raw is not None:
        rows = [json.loads(x) for x in raw.decode().splitlines() if x.strip()]
    closed = [r for r in rows if r.get("event") == "receipts_closed"]
    terminal = rows[-1] if rows else {}
    return {"ledger_path": ledger_rel, "ledger_sha256": sha256(raw) if raw is not None else None,
            "ledger_row_count": len(rows),
            "receipts_closed_events": len(closed),
            "terminal_event": terminal.get("event"), "terminal_seq": terminal.get("seq"),
            "closing_record_present": file_at(pin, f"results/ci/{WAVE.upper()}_CLOSING.md", root) is not None,
            "closing_outcome_present": file_at(pin, f"results/ci/{WAVE.upper()}_CLOSING_OUTCOME.md", root) is not None,
            "closed_wave_pair_available_at_pin": bool(closed)}


def build(root: Path = ROOT) -> dict:
    pin = (git_text(["rev-parse", "--verify", f"{INTEGRATED_HEAD}^{{commit}}"], root) or "").strip()
    if pin != INTEGRATED_HEAD:
        raise SystemExit(f"lane closedwave debt: pinned wave-17 head {INTEGRATED_HEAD} is not in this clone")
    subject = git_text(["show", "-s", "--format=%s", pin], root) or ""
    targets = [target_record(t, pin, root) for t in TARGETS]
    closure = closure_record_at_pin(pin, root)
    no_pair = not closure["closed_wave_pair_available_at_pin"]
    no_applicable = all(not t["applicable_holds_at_both_at_pin"] for t in targets)
    return {"schema": SCHEMA, "decision": DECISION, "lane": LANE, "wave": WAVE,
            "what": ("a pinned historical record that, at the wave-17 pushed integrated head, no closed-wave "
                     "lane-check experiment of the current entry-program bytes existed for the two targets "
                     "left worker-only by D243; it is evidence about that commit, not a live closure gate"),
            "integrated_head": {"commit": pin, "subject": subject.strip()},
            "wave17_closure_at_pin": closure,
            "targets": targets,
            "reading": {
                "kind": "principled_non_applicability",
                "closed_wave_pair_missing_at_pin": no_pair,
                "applicable_current_byte_experiment_missing_at_pin": no_applicable,
                "statement": (
                    "The D202 experiment is defined on the receipt commit and closed head of one closed wave. "
                    "At the pinned wave-17 integrated head, wave 17 had no receipts_closed ledger event and no "
                    "closing record, while the committed holds-at-both rows for these targets were not applicable "
                    "to the entry-program bytes at that head. Re-running the wave-16 pair would measure superseded "
                    "programs, so no focused closed-head experiment could honestly be recorded from this state."),
                "false_promotion_refused": (
                    "this record promotes neither target and is not evidence for any later placement; at the pin "
                    "both targets lacked a current-byte closed-wave experiment. Later suite placement may rest on "
                    "independent suite coverage, while closed-head-tier placement still requires an applicable "
                    "experiment record saying holds_at_both"),
                "future_evidence": (
                    "if a future placement requires D202 closed-head evidence for either target, once a wave "
                    "containing the unchanged entry-program bytes has closed, run "
                    "`make lane-check-tier-experiment RECEIPT_COMMIT=<that wave's receipt commit> "
                    "CLOSED_HEAD=<that wave's closed head> ONLY=\"slot-handover-rehearsal-check "
                    "revenue-field-cascade-check\" MERGE=1`, refresh the lane-tier build, and only then let "
                    "the static promotion rule act")},
            "limits": [
                "This is pinned historical evidence. It does not say wave 17 never closes later.",
                "Only recipes and entry-program blobs are compared; imported modules are outside the comparison, as in D202.",
                "The record runs neither target and is not a validation run of the pinned head.",
                "A future experiment may use a different closed wave if the entry-program bytes are unchanged there."]}


def render(rec: dict) -> str:
    closure = rec["wave17_closure_at_pin"]
    lines = [
        f"# Wave-17 closed-wave lane-check experiment debt ({DECISION})", "",
        ("Generated by `scripts/lane_closedwave_debt.py` from immutable git objects: the pinned wave-17 "
         "integrated head and the older experiment commits its records name. Do not edit; `check` compares "
         "both files. This is a historical non-applicability record, not a live closure gate and not "
         "experiment evidence."), "",
        f"- Pinned head: `{rec['integrated_head']['commit']}` ({rec['integrated_head']['subject']}).",
        (f"- Wave `{rec['wave']}` ledger at the pin: terminal event `{closure['terminal_event']}`, "
         f"`receipts_closed` events {closure['receipts_closed_events']}, closing record present: "
         f"{'yes' if closure['closing_record_present'] else 'no'}."),
        ("- Reading: **principled non-applicability**. A D202 closed-wave experiment needs a closed wave's "
         "receipt commit and closed head. No such wave-17 pair existed at the pin, and the older committed "
         "holds are of superseded entry-program bytes. Re-running that old pair would not measure the current "
         "programs."), "",
        "| target | verdict rows at the pin | applicable current-byte hold | consequence |",
        "|---|---|---|---|"]
    for t in rec["targets"]:
        rows = ", ".join(
            f"`{r['verdict']}` in `{Path(r['record']).name}`"
            for r in t["committed_experiment_rows_at_pin"]) or "none"
        consequence = ("no current-byte closed-wave experiment at the pin" if not t["applicable_holds_at_both_at_pin"]
                       else "promotion evidence exists at the pin")
        lines.append(f"| `{t['target']}` | {rows} | "
                     f"{'yes' if t['applicable_holds_at_both_at_pin'] else 'no'} | {consequence} |")
    lines += ["",
              ("The first future closed wave whose commits contain the unchanged entry-program bytes is the "
               "earliest point at which the focused two-commit experiment can exist. This pinned record does not "
               "freeze later lane placement: independent suite coverage may lawfully move a target to the suite, "
               "while closed-head-tier placement still requires a record saying `holds_at_both` for current bytes."), "",
              "## Limits", ""]
    lines += [f"- {x}" for x in rec["limits"]]
    return "\n".join(lines) + "\n"


def outputs(rec: dict) -> dict[str, str]:
    return {OUT_JSON: dumps(rec), OUT_MD: render(rec)}


def problems_for(rec: dict, written: dict[str, str | None]) -> list[str]:
    bad = []
    want = outputs(rec)
    for rel, text in want.items():
        if written.get(rel) != text:
            bad.append(f"{rel} is not what scripts/lane_closedwave_debt.py writes now: "
                       "run `uv run python scripts/lane_closedwave_debt.py build`")
    closure = rec["wave17_closure_at_pin"]
    if closure["closed_wave_pair_available_at_pin"] or closure["receipts_closed_events"]:
        bad.append("the pinned wave-17 state already has a closed-wave pair: this non-applicability record is false")
    for t in rec["targets"]:
        if t["applicable_holds_at_both_at_pin"]:
            bad.append(f"`{t['target']}` has an applicable hold at the pin: this non-applicability record is false")
        if t["conclusion"] != "no_current_byte_closed_wave_experiment_at_pin":
            bad.append(f"`{t['target']}` does not carry the non-applicability conclusion")
    return bad


def check(root: Path = ROOT, out=print) -> int:
    rec = build(root)
    written = {}
    for rel in outputs(rec):
        f = root / rel
        written[rel] = f.read_text() if f.is_file() else None
    bad = problems_for(rec, written)
    for b in bad:
        out(f"lane closedwave debt: {b}")
    if not bad:
        out(f"lane closedwave debt ({DECISION}): the pinned wave-17 non-applicability record is current; "
            "no target was run or promoted")
    return REFUSED if bad else OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("build", "check"))
    a = ap.parse_args(argv)
    rec = build(ROOT)
    if a.cmd == "build":
        for rel, text in outputs(rec).items():
            f = ROOT / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        print(f"lane closedwave debt: wrote {OUT_JSON} and {OUT_MD}; no experiment was run")
        return OK
    return check(ROOT)


if __name__ == "__main__":
    sys.exit(main())
