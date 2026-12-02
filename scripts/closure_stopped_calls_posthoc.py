"""POST HOC (D155): the calls of the wave-9 closing run that stopped and are in no ledger row.

    uv run python scripts/closure_stopped_calls_posthoc.py write --logs DIR   # DIR holds fp-run-<n>.log
    uv run python scripts/closure_stopped_calls_posthoc.py check [--logs DIR]

The wave-9 closing run was three calls of results/ci/closure_fixedpoint.py. Two exited 2.
Neither is a row of results/ci/walks/w9.jsonl, because the script as it was wrote a row
only for a command that exited non-zero, so results/ci/W9_CLOSING_OUTCOME.md says "Walks
with a failed step: 0" and says nothing of them. The ledger of a closed wave is not
appended to: the step-5 record of wave 9 names it by hash.

This script reads the integrator's captured output of each call (files that are outside
the repository, in the git directory of the integrator's clone) and writes what they say
about how each call ended: the exit code the capture ends with, the step that was next,
and the lines the script printed when it stopped. Nothing is typed: every field is read
from a log, and the log is named by its SHA-256 and size. The logs are not committed
(they hold paths of the machine); so `check` without `--logs` shows only that the record
is well formed, and says so. With `--logs` it derives the record again and compares.

What the record is not: it is not a row of the ledger, it changes no receipt and no
outcome file, and it is not evidence that the captures are complete. A call that was
not captured is not in it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = "results/closure_posthoc/w9_stopped_calls.json"
SCHEMA = "malha-closure-stopped-calls-posthoc/1"
WAVE = "w9"
NAME = re.compile(r"fp-run-(\d+)\.log")
RC = re.compile(r"FP_RC=(\d+)")
NEXT = re.compile(r"\s+\[NEXT\] (\w+)")
REFUSED_AT = re.compile(r"closure fixed point: refused at `(\w+)`")
STILL = re.compile(r"closure fixed point: refused: step `(\w+)` ran and still does not hold")
HOME = re.compile(r"/(?:home|Users|root|tmp)/[^\s'\"`]*")


def read_call(path: Path) -> dict:
    raw = path.read_bytes()
    lines = raw.decode("utf-8", "replace").splitlines()
    codes = [int(m.group(1)) for x in lines if (m := RC.fullmatch(x.strip()))]
    nexts = [m.group(1) for x in lines if (m := NEXT.match(x))]
    stop, said = None, []
    for i, x in enumerate(lines):
        m, k = REFUSED_AT.fullmatch(x.strip()), STILL.fullmatch(x.strip())
        if m or k:
            stop = {"step": (m or k).group(1), "kind": "refused" if m else "not_holding_after_run"}
            said = [HOME.sub("<path>", y.rstrip())[:300] for y in lines[i:]
                    if y.strip() and not RC.fullmatch(y.strip())][:8]
    return {"call": int(NAME.fullmatch(path.name).group(1)), "log": path.name,
            "log_sha256": hashlib.sha256(raw).hexdigest(), "log_bytes": len(raw),
            "exit_code": codes[-1] if codes else None, "last_next_step": nexts[-1] if nexts else None,
            "stopped": stop, "printed_when_it_stopped": said,
            "would_be_a_row_now": bool(stop) and stop["step"] not in ("guards", "ledger", "report", "walk")}


def derive(logs: Path) -> dict:
    calls = sorted((read_call(p) for p in logs.iterdir() if NAME.fullmatch(p.name)), key=lambda c: c["call"])
    ledger = (ROOT / f"results/ci/walks/{WAVE}.jsonl").read_bytes()
    return {"schema": SCHEMA, "wave": WAVE, "post_hoc": True, "decision": "D155",
            "what": ("how each captured call of results/ci/closure_fixedpoint.py in the wave-9 closing "
                     "run ended, read from the integrator's captures; not a ledger row, not a receipt"),
            "ledger": {"path": f"results/ci/walks/{WAVE}.jsonl", "sha256": hashlib.sha256(ledger).hexdigest(),
                       "rows": len(ledger.splitlines()),
                       "events": [json.loads(x)["event"] for x in ledger.decode().splitlines()]},
            "calls": calls,
            "calls_captured": len(calls),
            "calls_that_stopped": sum(1 for c in calls if c["stopped"]),
            "stops_in_the_ledger": 0 if not any(
                json.loads(x)["event"] in ("step_failed", "call_stopped") for x in ledger.decode().splitlines())
            else None}


def problems(rec: dict) -> list[str]:
    bad = []
    if rec.get("schema") != SCHEMA or rec.get("post_hoc") is not True or rec.get("wave") != WAVE:
        bad.append("not a post hoc record of this schema and wave")
    calls = rec.get("calls") or []
    if [c.get("call") for c in calls] != list(range(1, len(calls) + 1)):
        bad.append("the calls are not numbered 1..n")
    for c in calls:
        if not re.fullmatch(r"[0-9a-f]{64}", str(c.get("log_sha256"))):
            bad.append(f"call {c.get('call')}: the capture is not named by a SHA-256")
        if bool(c.get("stopped")) != bool(c.get("printed_when_it_stopped")):
            bad.append(f"call {c.get('call')}: a stop without the lines printed, or lines without a stop")
        if c.get("stopped") and c.get("exit_code") == 0:
            bad.append(f"call {c.get('call')}: stopped and exit code 0")
        if HOME.search(json.dumps(c)):
            bad.append(f"call {c.get('call')}: a path of a machine is in the record")
    if rec.get("calls_captured") != len(calls) or rec.get("calls_that_stopped") != sum(
            1 for c in calls if c.get("stopped")):
        bad.append("the counts are not the counts of the calls")
    led = rec.get("ledger") or {}
    p = ROOT / str(led.get("path"))
    if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() != led.get("sha256"):
        bad.append(f"{led.get('path')} is not the ledger the record was derived beside")
    return bad


def dumps(rec: dict) -> str:
    return json.dumps(rec, indent=1, sort_keys=True) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("write", "check"))
    ap.add_argument("--logs", type=Path, default=None)
    a = ap.parse_args(argv)
    out = ROOT / OUT
    if a.cmd == "write":
        if a.logs is None or not a.logs.is_dir():
            print("stopped calls (post hoc): refused: `write` needs --logs DIR with the captures")
            return 2
        rec = derive(a.logs)
        bad = problems(rec)
        if bad or not rec["calls"]:
            print("stopped calls (post hoc): refused: " + "; ".join(bad or ["no capture found"]))
            return 2
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(dumps(rec))
        print(f"wrote {OUT}: {rec['calls_captured']} calls captured, {rec['calls_that_stopped']} stopped")
        return 0
    if not out.is_file():
        print(f"stopped calls (post hoc): {OUT} is absent")
        return 1
    rec = json.loads(out.read_text())
    bad = problems(rec)
    if not bad and a.logs is not None and (
            not a.logs.is_dir() or dumps(derive(a.logs)) != out.read_text()):
        bad.append("the captures do not derive the committed record")
    for x in bad:
        print(f"stopped calls (post hoc): {x}")
    if not bad:
        print(f"stopped calls (post hoc): ok; {rec['calls_captured']} calls, {rec['calls_that_stopped']} "
              "stopped, " + ("derived again from the captures and equal" if a.logs is not None else
                             "well formed; the captures are outside the repository and were not read"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
