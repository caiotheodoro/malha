"""Is the post hoc H5 decomposition (D126) a governed step of the v2.2 rebuild, end to end?

    uv run python scripts/check_h5_depth_chain.py             # read-only, under a second
    uv run python scripts/check_h5_depth_chain.py --rebuild   # also rebuild it in memory and compare

docs/DECISIONS.md D131. `scripts/posthoc_h5_depth.py` was written in wave 7 outside
`scripts/rebuild_v22.sh`; only its own `--check` kept its five outputs current. It is a
step of the rebuild now. This program checks the chain around that step and writes
nothing:

  1. the script is one step of the rebuild script, without `--check`;
  2. every input the committed artifact names is the file in the tree now (sha256), and
     the names are the paths the script reads;
  3. every input a rebuild step writes is written by a step before this one, and no
     later step writes it; an input no step writes must be declared in `COMMITTED_ROWS`
     below with the reason, and must be tracked by git;
  4. `results/v22/WRITERS.json` (D106) is about this rebuild script, its verdict is ok,
     and it names this script as the one writer of each of the five outputs, leaving the
     committed bytes;
  5. the paper reads the three generated tables.

`--rebuild` adds the script's own `--check` (about half a minute): the outputs are what
the committed inputs give now.

Since docs/DECISIONS.md D150 the same five links are held for a second step,
`scripts/posthoc_h5_counterfactual.py` (two outputs, no paper table; it reads the D126
artifact, so it runs after the D126 step). `--step` picks one; the default is both.

What this is not. It runs no rebuild step other than, on request, the last one. That
every step run alone leaves the committed bytes is `make writers-check`; that the whole
rebuild is byte-identical is `make repro-v22`. No number is read, typed or judged here.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/check_h5_depth_chain.py"
STEP = "scripts/posthoc_h5_depth.py"
DECISION = "D131"

# Inputs of the step that no step of the rebuild writes. Adding a line is a decision.
COMMITTED_ROWS = {
    "results/v22/posthoc_date_floor/episodes_date_floor.jsonl": (
        "the rows of the date-tolerant floor (D065). `scripts/posthoc_date_floor.py run` "
        "wrote them from the scratch pool; the rebuild runs only its `build`, which reads "
        "them. They are committed rows, like the episode shards."),
}


# The steps this program holds. `outputs` and `reads` are attributes of the step's own
# module, so the check follows the script and not a list typed here. `paper_tables` is
# how many of the outputs (the last ones) paper/malha.tex must read.
SPECS: dict[str, dict] = {
    "depth": {
        "step": STEP, "module": "posthoc_h5_depth", "decision": DECISION,
        "make": "h5-depth", "paper_tables": 3, "rows": COMMITTED_ROWS,
        "outputs": lambda m: (m.OUT, m.SUMMARY, m.TABLE_LEDGER, m.TABLE_SWAP, m.MACROS),
        "reads": lambda m: (m.EPISODES, m.REGISTERED, m.H5_ART, m.DATE_ROWS, m.DATE_ART)},
    "counterfactual": {
        "step": "scripts/posthoc_h5_counterfactual.py", "module": "posthoc_h5_counterfactual",
        "decision": "D150", "make": "h5-counterfactual", "paper_tables": 0,
        "rows": COMMITTED_ROWS,
        "outputs": lambda m: (m.OUT, m.SUMMARY),
        "reads": lambda m: tuple(path for _name, path in m.INPUTS)},
}


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tracked(repo: Path, names: list[str]) -> set[str]:
    r = subprocess.run(["git", "ls-files", "-z", "--", *names], cwd=repo, check=False,
                       capture_output=True, text=True)
    return {n for n in r.stdout.split("\0") if n}


def check(repo: Path = REPO, committed_rows: dict[str, str] | None = None,
          spec: str = "depth") -> dict:
    """The findings for one step of `SPECS`, as data. `problems` empty means the chain
    holds."""
    sp = SPECS[spec]
    STEP, DECISION = sp["step"], sp["decision"]          # this step's, not the module's
    rows = sp["rows"] if committed_rows is None else committed_rows
    A = _load("audit_v22_writers")
    P = _load(sp["module"])
    problems: list[str] = []
    rel = lambda p: p.relative_to(REPO).as_posix()
    outputs = [rel(p) for p in sp["outputs"](P)]
    reads = sorted(rel(p) for p in sp["reads"](P))

    # 1. one step of the rebuild, and it writes
    text = (repo / A.REBUILD).read_text()
    steps = A.parse_steps(text)
    scripts = [s[0] for s in steps]
    mine = [i for i, s in enumerate(steps, 1) if s[0] == STEP]
    if len(mine) != 1:
        problems.append(f"{STEP} is a step of {A.REBUILD} {len(mine)} times, expected once")
    elif steps[mine[0] - 1] != [STEP]:
        problems.append(f"the step is `{' '.join(steps[mine[0] - 1])}`; it must write, "
                        "so it takes no argument")
    at = mine[0] if mine else None

    # 2. the artifact's inputs are the files in the tree
    art_path = repo / outputs[0]
    inputs: dict[str, dict] = {}
    if not art_path.is_file():
        problems.append(f"{outputs[0]} is missing")
    else:
        inputs = json.loads(art_path.read_text())["inputs"]
        named = sorted(e["path"] for e in inputs.values())
        if named != reads:
            problems.append(f"the artifact names inputs {named}; the script reads {reads}")
        for name, e in sorted(inputs.items()):
            f = repo / e["path"]
            if not f.is_file():
                problems.append(f"input {e['path']} is missing")
            elif sha(f) != e["sha256"]:
                problems.append(f"input {e['path']} is not the file the artifact was built "
                                f"from: rerun `make {sp['make']}` ({name})")

    # 4. the writers report is about this rebuild script and gives each output one writer
    rep_path = repo / A.OUT
    rep: dict = {}
    if not rep_path.is_file():
        problems.append(f"{A.OUT} is missing: run `make writers-audit`")
    else:
        rep = json.loads(rep_path.read_text())
        if rep.get("rebuild_script_sha256") != hashlib.sha256(text.encode()).hexdigest() \
                or [s["script"] for s in rep.get("steps", [])] != scripts:
            problems.append(f"{A.OUT} is about another {A.REBUILD}: run `make writers-audit`")
            rep = {}
        elif rep.get("verdict") != "ok":
            problems.append(f"{A.OUT} verdict is {rep.get('verdict')!r}")
    writes = rep.get("writes", {})
    if rep:
        for n in outputs:
            w = writes.get(n, [])
            if [x["script"] for x in w] != [STEP] or not all(x["leaves_committed_bytes"] for x in w):
                problems.append(f"{A.OUT}: {n} is not written once, by {STEP}, to the "
                                f"committed bytes (writers: {[x['script'] for x in w]})")
        others = sorted(n for n, w in writes.items()
                        if n not in outputs and any(x["script"] == STEP for x in w))
        if others:
            problems.append(f"{A.OUT}: {STEP} also writes {others}")

    # 3. each input is written before the step and not after, or is declared committed rows
    order = []
    for n in reads:
        w = writes.get(n, [])
        entry = {"path": n, "written_by": [{"step": x["step"], "script": x["script"]} for x in w]}
        if w:
            if n in rows:
                problems.append(f"{n} is declared committed rows but step(s) "
                                f"{[x['step'] for x in w]} write it")
            if at is not None and any(x["step"] >= at for x in w):
                problems.append(f"{n} is written at step(s) {[x['step'] for x in w]}, "
                                f"not before step {at} ({STEP}) which reads it")
        elif rep:
            entry["committed_rows"] = n in rows
            if n not in rows:
                problems.append(f"{n} is an input no rebuild step writes and is not "
                                "declared in COMMITTED_ROWS")
        order.append(entry)
    not_tracked = sorted(set(reads) - tracked(repo, reads))
    if not_tracked:
        problems.append(f"inputs not tracked by git: {not_tracked}")
    unused = sorted(n for n in rows if n not in reads)
    if unused:
        problems.append(f"COMMITTED_ROWS names files the step does not read: {unused}")

    # 5. the paper reads the generated tables (a step may have none)
    tables = outputs[len(outputs) - sp["paper_tables"]:]
    tex = (repo / "paper" / "malha.tex").read_text() if tables else ""
    for n in tables:
        stem = n.removeprefix("paper/").removesuffix(".tex")
        if f"{{{stem}}}" not in tex:
            problems.append(f"paper/malha.tex does not read {stem}")

    return {"checked_by": SCRIPT, "decision": DECISION, "spec": spec, "step": STEP,
            "step_number": at,
            "n_steps": len(steps), "outputs": outputs, "inputs": order, "problems": problems}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--step", choices=[*SPECS, "all"], default="all",
                    help="which step's chain to check (default: every one)")
    ap.add_argument("--rebuild", action="store_true",
                    help="also run each step's `--check` (about half a minute each)")
    ap.add_argument("--json", action="store_true", help="print the findings as JSON")
    a = ap.parse_args(argv)
    found = []
    for name in (SPECS if a.step == "all" else [a.step]):
        res = check(spec=name)
        if a.rebuild and not res["problems"]:
            r = subprocess.run([sys.executable, str(REPO / res["step"]), "--check"], cwd=REPO,
                               check=False, capture_output=True, text=True)
            if r.returncode != 0:
                res["problems"].append(f"`{res['step']} --check` exited {r.returncode}: "
                                       f"{(r.stdout + r.stderr).strip()[-400:]}")
            res["rebuilt_and_compared"] = r.returncode == 0
        found.append(res)
    if a.json:
        print(json.dumps(found[0] if a.step != "all" else found, indent=1, sort_keys=True))
    bad = False
    for res in found:
        for p in res["problems"]:
            print(f"h5 {res['spec']} chain: {p}", file=sys.stderr)
        bad = bad or bool(res["problems"])
        if not res["problems"] and not a.json:
            print(f"h5 {res['spec']} chain: ok; step {res['step_number']} of {res['n_steps']}, "
                  f"{len(res['outputs'])} outputs with one writer, {len(res['inputs'])} inputs "
                  f"current" + (", outputs rebuilt and equal" if a.rebuild else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
