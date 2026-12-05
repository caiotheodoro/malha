"""Which Tesseract would `make repro-pool` use on this machine, is it one the
pool check can run with, and what did a given machine actually do (D193).

`scripts/verify_pool_repro.py` regenerates v2.2 pool worlds and compares their
hashes with the committed manifests. The noisy worlds go through Tesseract, and
the committed manifests name the build that wrote them. The wave-12 verifier
could not run the check on its VM: the binary on PATH there is the one Ubuntu
22.04 ships, and the check stops on it. This script makes that stop precise and
keeps it apart from a reproduction:

  probe     read the binary the generator would use (same resolution as
            src/malha/ocr/tesseract.py), its banner and its languages, and
            classify. Exit 0 if the check can run, 3 if it is refused.
  run       probe, and only if not refused call verify_pool_repro.py; write a
            receipt that says which of the two happened and on what runner.
  check     read a committed receipt and fail unless its outcome follows from
            what it recorded. Contacts nothing, runs no Tesseract.
  status    list the committed records that speak about the pool check, each
            labelled hosted or local, sample or full, with its commit.
  controls  offline negative controls: fake binaries in a temporary directory,
            each of which must get the verdict written beside it.

What the probe cannot do: it reads what a binary says about itself. A binary
that prints the manifest's version and lists `por` passes the probe; whether
it writes the committed bytes is what the hash comparison measures, and
`controls` shows such a binary failing there, not here.

Nothing here installs anything, writes under results/v22/ or edits a manifest.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha.repro_pool_env/1"
POOL = ROOT / "results" / "v22" / "pool"
SLICES = ("confirmatory", "subtle")
LOCK = ROOT / "tools" / "tesseract5-linux-64.lock"
PINNED_REL = ".tools/tesseract5/bin/tesseract"
LOCAL_RECEIPT = ROOT / "results" / "repro" / "pool_env" / "local_receipt.json"
CONTAINER_RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt.json"
TESSERACT_ENV = "MALHA_TESSERACT_CMD"
LANG = "por"
EXIT_REFUSED = 3  # verify_pool_repro.py: 0 match, 1 mismatch, 3 environment refused

# verdict -> (can the check run, what to do). The order of the tests in
# `classify` is the order of this table.
VERDICTS = {
    "not_needed": (True, "only clean worlds were selected; they do not go through Tesseract"),
    "env_points_nowhere": (False, (f"{TESSERACT_ENV} is set and is not a file; unset it or point "
                                  "it at a Tesseract 5.x binary")),
    "no_binary": (False, (f"no tesseract on PATH and {TESSERACT_ENV} is unset; "
                         "run `bash scripts/install_tesseract5.sh` (linux-64, no sudo)")),
    "version_unreadable": (False, ("the binary did not print a version; it is not a usable "
                                  "Tesseract")),
    "not_5x": (False, ("the binary is not 5.x (PRE-REGISTRATION-V3 section 6.5); run "
                      "`bash scripts/install_tesseract5.sh` (linux-64, no sudo) or set "
                      f"{TESSERACT_ENV}")),
    "por_missing": (False, ("the binary does not list the `por` language; install the Portuguese "
                           "traineddata or use `bash scripts/install_tesseract5.sh`")),
    "other_5x_build": (True, ("a 5.x build other than the one the committed manifests name: "
                             "allowed by the registration, not known to write the same bytes; "
                             "a mismatch on it is a difference of build, and the comparison is "
                             "the test")),
    "manifest_build": (True, "the build the committed manifests name, with `por`"),
}
REFUSALS = tuple(k for k, (ok, _) in VERDICTS.items() if not ok)

VERSION_RE = re.compile(r"tesseract\s+v?(\d+\.\d+(?:\.\d+)?)")  # as src/malha/ocr/tesseract.py
LEPT_RE = re.compile(r"leptonica-(\d+\.\d+(?:\.\d+)?)")


# ---------------------------------------------------------------- observation

def resolve(env: dict[str, str]) -> tuple[str | None, str]:
    """(binary, where it came from) exactly as the generator resolves it: the
    variable if set (None when it is not a file), else `tesseract` on PATH."""
    cmd = env.get(TESSERACT_ENV)
    if cmd:
        if not Path(cmd).is_file():
            return None, "env_not_a_file"
        pinned = (ROOT / PINNED_REL).resolve()
        return cmd, "pinned_install" if Path(cmd).resolve() == pinned else "caller_env"
    found = shutil.which("tesseract", path=env.get("PATH", ""))
    return (found, "path") if found else (None, "absent")


def _out(cmd: list[str], env: dict[str, str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout + r.stderr


def manifest_builds(slices=SLICES) -> dict[str, list[str]]:
    return {s: list(json.loads((POOL / s / "POOL_MANIFEST.json").read_text())
                    .get("tesseract_versions", [])) for s in slices}


def lock_pin() -> str | None:
    m = re.search(r"/tesseract-(\d+\.\d+\.\d+)-", LOCK.read_text()) if LOCK.exists() else None
    return m.group(1) if m else None


def _shown(path: str | None) -> str | None:
    """A path as it may be committed: relative to the clone, or to HOME."""
    if path is None:
        return None
    p = Path(path)
    for base, label in ((ROOT, "<clone>"), (Path.home(), "<home>")):
        try:
            return f"{label}/{p.resolve().relative_to(base.resolve())}"
        except ValueError:
            continue
    return str(p)


def observe(env: dict[str, str] | None = None, slices=SLICES) -> dict:
    """Everything `classify` reads, and nothing it does not."""
    env = dict(os.environ if env is None else env)
    cmd, source = resolve(env)
    banner = _out([cmd, "--version"], env) if cmd else ""
    langs_out = _out([cmd, "--list-langs"], env) if cmd else ""
    v = VERSION_RE.search(banner)
    lept = LEPT_RE.search(banner)
    return {
        "resolution": f"${TESSERACT_ENV} if set, else `tesseract` on PATH "
                      "(src/malha/ocr/tesseract.py)",
        "source": source,
        "env_var_set": bool(env.get(TESSERACT_ENV)),
        "binary": _shown(cmd),
        "version": v.group(1) if v else None,
        "leptonica": lept.group(1) if lept else None,
        "languages": sorted(ln.strip() for ln in langs_out.splitlines()[1:] if ln.strip()),
        "manifest_builds": manifest_builds(slices),
        "lock_pin": lock_pin(),
        # a pinned install that exists but was not chosen: the usual case of
        # calling the script outside `make` without exporting the variable
        "pinned_install_present": (ROOT / PINNED_REL).is_file(),
    }


def classify(obs: dict, noises=("clean", "mild_scan", "noisy_scan")) -> str:
    """The verdict, from the observation alone (so a committed receipt can be
    classified again without the machine that wrote it)."""
    if all(n == "clean" for n in noises):
        return "not_needed"
    if obs["source"] == "env_not_a_file":
        return "env_points_nowhere"
    if obs["source"] == "absent" or not obs.get("binary"):
        return "no_binary"
    version = obs.get("version")
    if not version:
        return "version_unreadable"
    if not version.startswith("5."):
        return "not_5x"
    if LANG not in obs.get("languages", []):
        return "por_missing"
    builds = obs.get("manifest_builds") or {}
    if builds and all(version in b for b in builds.values()):
        return "manifest_build"
    return "other_5x_build"


def probe(env: dict[str, str] | None = None, noises=("clean", "mild_scan", "noisy_scan"),
          slices=SLICES) -> dict:
    obs = observe(env, slices)
    verdict = classify(obs, noises)
    ok, note = VERDICTS[verdict]
    hint = note
    if not ok and obs["pinned_install_present"] and obs["source"] != "pinned_install":
        hint += (f"; a pinned install is present at {PINNED_REL} and was not selected: run "
                 f"through `make`, or export {TESSERACT_ENV}=$(bash scripts/install_tesseract5.sh "
                 "--print)")
    return {"noises": list(noises), "observation": obs, "verdict": verdict,
            "can_run": ok, "note": hint}


def refusal_message(p: dict) -> str:
    o = p["observation"]
    named = sorted({b for v in o["manifest_builds"].values() for b in v})
    return (f"verify_pool_repro: REFUSED ({p['verdict']}): noisy worlds need Tesseract 5.x with "
            f"por; found version {o['version']!r} at {o['binary']!r} (source: {o['source']}; "
            f"the committed manifests name {named}). What to do: {p['note']}; or pass "
            "--noise clean. No world was regenerated.")


# -------------------------------------------------------------------- receipt

def runner(env: dict[str, str] | None = None) -> dict:
    """Hosted or local, from the variables GitHub sets on its runners. A local
    shell can set them too: the field says what the process was told, and a
    hosted run is checked against the Actions API, not against this field."""
    env = os.environ if env is None else env
    if env.get("GITHUB_ACTIONS") == "true":
        keys = ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_WORKFLOW", "GITHUB_JOB",
                "GITHUB_SHA", "GITHUB_REF", "GITHUB_REPOSITORY", "RUNNER_OS", "ImageOS")
        return {"kind": "github-actions", "github": {k: env.get(k) for k in keys}}
    return {"kind": "local", "github": None}


def _git(*a: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=False)
    return r.stdout.strip()


OUTCOMES = {
    "refused_environment": "No world was regenerated on this machine: the pool check stopped on "
                           "the Tesseract it found. This receipt is not a reproduction and is "
                           "not a failure of the committed hashes.",
    "reproduced_sample": "The selected worlds were regenerated on this machine and every hash "
                         "equals the committed manifest. The selection is part of each slice, "
                         "not all of it.",
    "reproduced_full": "Every world of the selected slices was regenerated on this machine and "
                       "every hash equals the committed manifest.",
    "mismatch": "Worlds were regenerated on this machine and at least one hash differs from the "
                "committed manifest.",
    "error": "The pool check started and ended without a report; nothing is known from this run.",
}


def outcome_of(p: dict, exit_code: int | None, report: dict | None) -> str:
    if not p["can_run"]:
        return "refused_environment"
    if report is None:
        return "refused_environment" if exit_code == EXIT_REFUSED else "error"
    if not report.get("all_selected_match"):
        return "mismatch"
    return "reproduced_full" if report.get("covers_all_selected_slices_in_full") \
        else "reproduced_sample"


def build_receipt(p: dict, args_run: list[str], exit_code: int | None,
                  report: dict | None, env: dict[str, str] | None = None) -> dict:
    outcome = outcome_of(p, exit_code, report)
    return {
        "schema": SCHEMA,
        "what": "one call of scripts/repro_pool_env.py run: the Tesseract probe, and the pool "
                "check only if the probe did not refuse",
        "decision": "D193",
        "recorded_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty_generator": bool(_git("status", "--porcelain", "--", "src", "taxonomy.json",
                                         "results/v22/design", "scripts/verify_pool_repro.py",
                                         "scripts/generate_v22_pool.py")),
        "runner": runner(env),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "probe": p,
        "pool_check": {
            "called": exit_code is not None,
            "arguments": args_run,
            "exit_code": exit_code,
            "worlds_regenerated": (report or {}).get("worlds_regenerated", 0),
            "worlds_matching": (report or {}).get("worlds_matching", 0),
            "report": report,
        },
        "outcome": outcome,
        "reading": OUTCOMES[outcome],
    }


def receipt_problems(r: dict, *, slot: str | None = None) -> list[str]:
    """Why a receipt cannot be read as it presents itself. `slot` is "local" for
    the tracked local receipt: a hosted run does not belong in that file."""
    bad: list[str] = []
    if r.get("schema") != SCHEMA:
        return [f"schema is {r.get('schema')!r}, not {SCHEMA!r}"]
    p, pc, outcome = r.get("probe") or {}, r.get("pool_check") or {}, r.get("outcome")
    obs = p.get("observation") or {}
    if outcome not in OUTCOMES:
        bad.append(f"unknown outcome {outcome!r}")
    elif r.get("reading") != OUTCOMES[outcome]:
        bad.append("the reading is not the sentence of the outcome")
    again = classify(obs, tuple(p.get("noises") or ())) if obs and p.get("noises") else None
    if again != p.get("verdict"):
        bad.append(f"verdict {p.get('verdict')!r} does not follow from the observation "
                   f"(it gives {again!r})")
    if p.get("verdict") in VERDICTS and p.get("can_run") != VERDICTS[p["verdict"]][0]:
        bad.append("can_run contradicts the verdict")
    report = pc.get("report")
    if p.get("verdict") in REFUSALS:
        if outcome != "refused_environment":
            bad.append(f"the probe refused ({p['verdict']}) and the outcome is {outcome!r}")
        if pc.get("called") or pc.get("worlds_regenerated") or report is not None:
            bad.append("the probe refused and the receipt carries a pool check")
    if outcome == "refused_environment" and (pc.get("worlds_regenerated") or report is not None):
        bad.append("a refusal that regenerated worlds")
    if outcome in ("reproduced_sample", "reproduced_full"):
        if report is None or pc.get("exit_code") != 0:
            bad.append("a reproduction without a report and exit 0")
        else:
            n, m = report.get("worlds_regenerated", 0), report.get("worlds_matching", 0)
            if not (n > 0 and n == m and report.get("all_selected_match")
                    and not report.get("mismatches")):
                bad.append("a reproduction whose report does not show every world matching")
            if (pc.get("worlds_regenerated"), pc.get("worlds_matching")) != (n, m):
                bad.append("the counts of the receipt are not the counts of its report")
            full = bool(report.get("covers_all_selected_slices_in_full"))
            if full != (outcome == "reproduced_full"):
                bad.append("sample and full are confused")
            if p.get("verdict") != "not_needed" and report.get("tesseract_version") != obs.get(
                    "version"):
                bad.append("the report and the probe name different Tesseract versions")
    if outcome == "mismatch" and (report is None or report.get("all_selected_match")):
        bad.append("a mismatch without a report that shows one")
    run = r.get("runner") or {}
    if run.get("kind") not in ("local", "github-actions"):
        bad.append(f"unknown runner kind {run.get('kind')!r}")
    if run.get("kind") == "local" and run.get("github") is not None:
        bad.append("a local runner with a GitHub block")
    if run.get("kind") == "github-actions" and not (run.get("github") or {}).get("GITHUB_RUN_ID"):
        bad.append("a hosted runner without a run id")
    if slot == "local" and run.get("kind") != "local":
        bad.append("the tracked local receipt holds a run that says it was hosted")
    if not re.fullmatch(r"[0-9a-f]{40}", str(r.get("git_commit"))):
        bad.append("no commit")
    return bad


# ------------------------------------------------------------------- commands

def cmd_probe(a) -> int:
    p = probe(noises=tuple(a.noise))
    if a.json:
        print(json.dumps(p, indent=1))
    else:
        o = p["observation"]
        print(f"binary     {o['binary']} (source: {o['source']})")
        print(f"version    {o['version']}  leptonica {o['leptonica']}  "
              f"por {'yes' if LANG in o['languages'] else 'no'}")
        print(f"manifests  {o['manifest_builds']}  lock pin {o['lock_pin']}")
        print(f"verdict    {p['verdict']}: {p['note']}")
    return 0 if p["can_run"] else EXIT_REFUSED


def cmd_run(a) -> int:
    p = probe(noises=tuple(a.noise))
    passed = ["--noise", *a.noise, "--workers", str(a.workers)] + (["--sample"] if a.sample else [])
    exit_code, report = None, None
    if p["can_run"]:
        with tempfile.TemporaryDirectory(prefix="repro_pool_env_") as tmp:
            rep = Path(tmp) / "report.json"
            pool = a.pool or str(ROOT / "results" / "generated" / "repro_pool")
            exit_code = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "verify_pool_repro.py"), *passed,
                 "--pool", pool, "--out", str(rep)], cwd=ROOT, check=False).returncode
            if rep.exists():
                report = json.loads(rep.read_text())
    else:
        print(refusal_message(p), file=sys.stderr)
    receipt = build_receipt(p, passed, exit_code, report)
    bad = receipt_problems(receipt)
    if bad:  # never write a receipt this script would itself reject
        print("repro_pool_env: receipt not written: " + "; ".join(bad), file=sys.stderr)
        return 1
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=1) + "\n")
    print(f"repro_pool_env: {receipt['outcome']} on a {receipt['runner']['kind']} runner; "
          f"receipt at {out}")
    if receipt["outcome"] == "refused_environment":
        return EXIT_REFUSED
    return 0 if receipt["outcome"].startswith("reproduced") else 1


def commit_problems(r: dict, slot: str | None, in_history=None) -> list[str]:
    """The tracked receipt names a commit of this history (wave 14). `receipt_problems`
    asks for forty hex digits and nothing more, so a receipt typed by hand about a commit
    no clone holds read as well as one a machine wrote. This does not show that the run
    took place: a receipt is a statement by whoever committed it, and stays one."""
    commit = str(r.get("git_commit"))
    if slot != "local" or not re.fullmatch(r"[0-9a-f]{40}", commit):
        return []
    if in_history is None:
        def in_history(c: str) -> bool:
            return subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", c, "HEAD"],
                                  capture_output=True, check=False).returncode == 0
    if not in_history(commit):
        return [(f"the tracked receipt names commit {commit[:12]}, which is not in the history "
                "of HEAD: it is about no tree this clone can show")]
    return []


def cmd_check(a) -> int:
    path = Path(a.receipt)
    if not path.exists():
        print(f"repro_pool_env check: no receipt at {path}", file=sys.stderr)
        return 1
    r = json.loads(path.read_text())
    slot = "local" if path.resolve() == LOCAL_RECEIPT.resolve() else None
    bad = receipt_problems(r, slot=slot)
    recorded = ((r.get("probe") or {}).get("observation") or {}).get("manifest_builds") or {}
    now = manifest_builds(tuple(recorded) or SLICES)
    if recorded != now:
        bad.append(f"the receipt read manifest builds {recorded}; the tree holds {now}")
    bad += commit_problems(r, slot)
    for b in bad:
        print(f"repro_pool_env check: {b}", file=sys.stderr)
    if bad:
        return 1
    print(f"repro_pool_env check: ok: {path.name} is a {r['runner']['kind']} receipt at "
          f"{r['git_commit'][:12]}, outcome {r['outcome']} "
          f"({r['pool_check']['worlds_regenerated']} worlds regenerated)")
    return 0


def status_rows() -> list[dict]:
    """The committed records that say something about the pool check."""
    head = _git("rev-parse", "HEAD")
    rows = []

    def add(rel, kind, scope, outcome, commit, tess, note=""):
        full = scope == "full" and outcome in ("reproduced_full", "passed")
        rows.append({"file": rel, "runner": kind, "scope": scope, "outcome": outcome,
                     "commit": commit, "is_head": bool(commit) and commit == head,
                     "counts_as_full_pool_reproduction": full,
                     "tesseract": tess, "note": note})

    for rel in ("results/ci/github_actions_receipt.json",
                "results/ci/github_actions_full_receipt.json",
                "results/ci/validation_receipt.json"):
        f = ROOT / rel
        if not f.exists():
            continue
        r = json.loads(f.read_text())
        step = next((s for s in r.get("steps", []) if s.get("step") == "repro_pool_sample"), None)
        add(rel, r.get("runner"), "sample", (step or {}).get("status", "step absent"),
            r.get("commit"), (r.get("tools") or {}).get("tesseract"),
            f"scripts/ci_validate.py, {r.get('tier')} tier, step repro_pool_sample")
    f = ROOT / "results/repro/pool_repro_report.json"
    if f.exists():
        r = json.loads(f.read_text())
        add("results/repro/pool_repro_report.json", "not recorded (no runner field)",
            "full" if r.get("covers_all_selected_slices_in_full") else "partial",
            "passed" if r.get("all_selected_match") else "mismatch", r.get("git_commit"),
            r.get("tesseract_version"),
            f"{r.get('worlds_matching')}/{r.get('worlds_regenerated')} worlds; "
            f"platform {r.get('platform')}")
    if LOCAL_RECEIPT.exists():
        r = json.loads(LOCAL_RECEIPT.read_text())
        o = r["probe"]["observation"]
        add(str(LOCAL_RECEIPT.relative_to(ROOT)), r["runner"]["kind"],
            "none" if not r["pool_check"]["called"] else "see receipt", r["outcome"],
            r["git_commit"], o.get("version"),
            f"verdict {r['probe']['verdict']}; {r['pool_check']['worlds_regenerated']} worlds")
    # written by scripts/repro_pool_container.py: container_receipt.json is
    # the D201 record, container_receipt_<wave>.json later ones (D212)
    for f in sorted((ROOT / "results" / "repro" / "pool_env").glob("container_receipt*.json")):
        r = json.loads(f.read_text())
        inner = r.get("inner_receipt") or {}
        pc = inner.get("pool_check") or {}
        requested = r.get("pool_scope") or "sample"  # the D201 receipt predates the field
        scope = requested if r["outcome"] in ("reproduced_sample", "reproduced_full", "mismatch") \
            else "none"
        add(str(f.relative_to(ROOT)), r["runner"]["kind"], scope,
            r["outcome"], r["git_commit"],
            ((inner.get("probe") or {}).get("observation") or {}).get("version"),
            f"docker container without network, image {(r.get('image') or {}).get('tag')}; "
            f"{pc.get('worlds_matching', 0)}/{pc.get('worlds_regenerated', 0)} worlds")
    return rows


def cmd_status(a) -> int:
    rows = status_rows()
    if a.json:
        print(json.dumps(rows, indent=1))
        return 0
    for r in rows:
        print(f"{r['file']}\n    runner {r['runner']}; scope {r['scope']}; outcome {r['outcome']}; "
              f"commit {str(r['commit'])[:12]}{' (HEAD)' if r['is_head'] else ''}; "
              f"counts as full-pool reproduction: "
              f"{'yes' if r['counts_as_full_pool_reproduction'] else 'no'}; "
              f"tesseract {r['tesseract']}; {r['note']}")
    if not any(r["is_head"] and r["runner"] == "github-actions" for r in rows):
        print("no tracked hosted record is of HEAD: a hosted run of this commit is read from the "
              "Actions run of the commit (docs/REPRO_POOL_RUNBOOK.md), not from the tree")
    return 0


# --------------------------------------------------------- negative controls

def fake_tesseract(path: Path, banner: str, langs: tuple[str, ...] = (),
                   tsv: bool = False) -> Path:
    """A shell script that answers --version and --list-langs as told. With
    `tsv` it also answers an OCR call the way pytesseract asks for one, with a
    table of one invented word: a binary that lies about its build."""
    listing = "".join(f"echo {x}\n" for x in ("List of available languages:", *langs))
    ocr = ("if [ $# -ge 2 ]; then printf "
           "'level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop\\twidth"
           "\\theight\\tconf\\ttext\\n5\\t1\\t1\\t1\\t1\\t1\\t0\\t0\\t9\\t9\\t90\\tx\\n' > \"$2.tsv\"; exit 0; fi\n") if tsv else ""
    path.write_text("#!/bin/sh\n"
                    f'if [ "$1" = --version ]; then echo "{banner}"; exit 0; fi\n'
                    f'if [ "$1" = --list-langs ]; then\n{listing}exit 0; fi\n'
                    f"{ocr}exit 1\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def control_cases(tmp: Path) -> list[tuple[str, dict[str, str], str]]:
    """(name, environment, expected verdict). No case needs a real Tesseract."""
    builds = sorted({b for v in manifest_builds().values() for b in v})
    exact = builds[0] if builds else "5.5.5"
    major, minor, _patch = (exact.split(".") + ["0"])[:3]
    other = f"{major}.{int(minor) - 1 if int(minor) else int(minor) + 1}.0"
    empty = tmp / "empty_path"
    empty.mkdir(exist_ok=True)

    def env_for(binary: Path | None, on_path: bool = False) -> dict[str, str]:
        if binary is None:
            return {"PATH": str(empty)}
        if on_path:
            d = tmp / f"path_{binary.name}"
            d.mkdir(exist_ok=True)
            shutil.copy2(binary, d / "tesseract")
            return {"PATH": f"{d}:/usr/bin:/bin"}
        return {"PATH": f"{empty}:/usr/bin:/bin", TESSERACT_ENV: str(binary)}

    mk = fake_tesseract
    return [
        ("nothing on PATH, variable unset", env_for(None), "no_binary"),
        ("variable points at a file that is absent",
         {"PATH": str(empty), TESSERACT_ENV: str(tmp / "absent")}, "env_points_nowhere"),
        ("a binary that prints no version", env_for(mk(tmp / "silent", "hello", (LANG,))),
         "version_unreadable"),
        ("the 4.1.1 of Ubuntu 22.04, on PATH",
         env_for(mk(tmp / "four", "tesseract 4.1.1", ("eng", "osd", LANG)), on_path=True),
         "not_5x"),
        ("a 3.x through the variable", env_for(mk(tmp / "three", "tesseract 3.05.02", (LANG,))),
         "not_5x"),
        ("the manifest build without por", env_for(mk(tmp / "nopor", f"tesseract {exact}",
                                                      ("eng", "osd"))), "por_missing"),
        ("another 5.x with por", env_for(mk(tmp / "other", f"tesseract {other}", (LANG,))),
         "other_5x_build"),
        ("a binary that says it is the manifest build, with por",
         env_for(mk(tmp / "exact", f"tesseract v{exact}", ("eng", LANG))), "manifest_build"),
    ]


def cmd_controls(a) -> int:
    failed = 0
    with tempfile.TemporaryDirectory(prefix="repro_pool_controls_") as t:
        tmp = Path(t)
        for name, env, want in control_cases(tmp):
            got = probe(env)["verdict"]
            failed += got != want
            print(f"{'ok  ' if got == want else 'FAIL'} {name}: {got}"
                  + ("" if got == want else f" (expected {want})"))
        # the refusal reaches the pool check itself, with its own exit code, and
        # leaves no scratch world behind
        name, env, _ = control_cases(tmp)[3]
        pool = tmp / "pool"
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_pool_repro.py"),
                            "--sample", "--pool", str(pool)], capture_output=True, text=True,
                           check=False, cwd=ROOT, env={**env, "HOME": str(tmp)})
        ok = r.returncode == EXIT_REFUSED and "REFUSED (not_5x)" in r.stderr and not pool.exists()
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} verify_pool_repro.py --sample under \"{name}\": "
              f"exit {r.returncode}, scratch pool {'absent' if not pool.exists() else 'PRESENT'}")
    print(f"repro_pool_env controls: {'ok' if not failed else f'{failed} FAILED'} "
          "(fake binaries only; no world regenerated, nothing reproduced)")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    noises = ("clean", "mild_scan", "noisy_scan")
    s = sub.add_parser("probe")
    s.add_argument("--noise", nargs="+", default=list(noises), choices=noises)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_probe)
    s = sub.add_parser("run")
    s.add_argument("--noise", nargs="+", default=list(noises), choices=noises)
    s.add_argument("--sample", action="store_true")
    s.add_argument("--workers", type=int, default=2)
    s.add_argument("--pool")
    s.add_argument("--out", default=str(ROOT / "results" / "generated" / "repro_pool_env"
                                        / "receipt.json"),
                   help="default is gitignored; the tracked local receipt is "
                        "results/repro/pool_env/local_receipt.json")
    s.set_defaults(fn=cmd_run)
    s = sub.add_parser("check")
    s.add_argument("--receipt", default=str(LOCAL_RECEIPT))
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("controls")
    s.set_defaults(fn=cmd_controls)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
