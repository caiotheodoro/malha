"""Which Tesseract did a validation run use, and may the run be read as evidence
about the pinned build (D376, post hoc).

`make validate` passes with any Tesseract that has `por`: the six scan tests
need an OCR binary, not a particular one. The registered pools, the hosted
workflow and `make tesseract5` use the build `tools/tesseract5-linux-64.lock`
pins. The wave-28 verifier (not blocking 5) found a local validation that ran
on the Tesseract Ubuntu 22.04 ships and was reported beside hosted runs on the
pinned build with nothing in the record to tell them apart. This script makes
the difference a field:

  probe             the binary a validation started here would use (same
                    resolution as src/malha/ocr/tesseract.py), classified.
                    `--require-pinned` exits 3 unless it is the locked install.
  receipt           write the probe as a receipt (default: gitignored).
  check             a receipt reads as what it recorded: the class is recomputed
                    from the observation and the statements must follow from it.
  classify-receipt  read a the CI-validation receipt writer receipt (tools.tesseract and
                    runner) and say what it may be cited as. Changes no receipt.
  ledger            classify-receipt over every tracked validation receipt.
  controls          offline negative controls with fake binaries.

`tests/conftest.py` writes the receipt and prints its one-line reading at the
end of every pytest session, so `make validate` and `uv run pytest` say on
their own terminal which build they ran on.

What this cannot do: it reads what a binary says about itself (the caveat of
the pool-environment probe). The sha256 of the binary is recorded so that two
receipts can be compared; no hash is pinned here. A receipt of this script is
about one machine at one moment: it is never validation evidence, never hosted
evidence, and says nothing about another environment or a later commit.

Nothing here installs anything, runs a test, changes a gate, or writes outside
the path it is given. No frozen file, manifest or receipt slot is touched.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha.validation_environment/1"
DECISION = "D376"
DEFAULT_OUT = ROOT / "results" / "generated" / "validation_environment" / "receipt.json"
EXIT_NOT_PINNED = 3


def _load_pool_env():
    spec = importlib.util.spec_from_file_location(
        "tesseract_environment_probe_for_validation",
        ROOT / "scripts" / "tesseract_environment_probe.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load_pool_env()

# class -> (matches the pinned version, is the locked install, reading)
CLASSES = {
    "locked_install": (
        True,
        True,
        (
            "the install of scripts/install_tesseract5.sh, reporting the version the lock pins, "
            "with `por`: a run on this binary is a run on the pinned build"
        ),
    ),
    "pinned_version_other_install": (
        True,
        False,
        (
            "a binary that reports the version the lock pins, with `por`, and is not the install "
            "of scripts/install_tesseract5.sh: same version by its own banner, not the locked "
            "package set"
        ),
    ),
    "other_version": (
        False,
        False,
        (
            "a Tesseract with `por` that is not the version the lock pins: enough for "
            "`make validate`, and a run on it is NOT evidence about the pinned build"
        ),
    ),
    "unusable": (
        False,
        False,
        (
            "no usable Tesseract with `por` here: the scan tests cannot run, and nothing about "
            "the pinned build can be read from this machine"
        ),
    ),
}
NOT_EVIDENCE = (
    "An environment receipt records which binary one machine would use at one "
    "moment. It is not a validation result, not hosted evidence, and does not "
    "extend to another machine or a later commit."
)


# ------------------------------------------------------------------ live probe


def _sha256(path: str | None) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest() if path else None
    except OSError:
        return None


def observe(env: dict[str, str] | None = None) -> dict:
    env = dict(os.environ if env is None else env)
    cmd, _source = P.resolve(env)
    obs = P.observe(env)
    obs["binary_sha256"] = _sha256(cmd)
    return obs


def classify(obs: dict) -> str:
    """The class, from the observation alone, so a stored receipt can be read again."""
    version, pin = obs.get("version"), obs.get("lock_pin")
    if not obs.get("binary") or not version or P.LANG not in (obs.get("languages") or []):
        return "unusable"
    if not pin or version != pin:
        return "other_version"
    return (
        "locked_install"
        if obs.get("source") == "pinned_install"
        else "pinned_version_other_install"
    )


def statements(cls: str) -> dict:
    matches, locked, reading = CLASSES[cls]
    return {
        "environment_class": cls,
        "matches_pinned_version": matches,
        "is_locked_install": locked,
        "may_be_cited_as_pinned_version_evidence": matches,
        "reading": reading,
    }


def probe(env: dict[str, str] | None = None) -> dict:
    obs = observe(env)
    return {"observation": obs, **statements(classify(obs))}


def one_line(p: dict) -> str:
    o = p["observation"]
    tail = (
        "pinned-version environment"
        if p["may_be_cited_as_pinned_version_evidence"]
        else "NOT pinned-version evidence"
    )
    if o.get("pinned_install_present") and not p["is_locked_install"]:
        # the usual way to run on the wrong build: pytest outside `make`
        tail += (
            "; the locked install is present and was NOT selected (run through `make`, "
            f"or export {P.TESSERACT_ENV})"
        )
    return (
        f"tesseract environment: {p['environment_class']} (version {o.get('version')!r}, "
        f"source {o.get('source')}, lock pins {o.get('lock_pin')!r}) -- {tail}"
    )


def _git(*a: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=False)
    return r.stdout.strip()


def build_receipt(p: dict, env: dict[str, str] | None = None, context: str = "manual") -> dict:
    return {
        "schema": SCHEMA,
        "what": "the Tesseract a validation started in this environment would use, classified "
        "against tools/tesseract5-linux-64.lock; see scripts/validation_environment.py",
        "decision": DECISION,
        "context": context,
        "recorded_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": _git("rev-parse", "HEAD") or None,
        "git_dirty": bool(_git("status", "--porcelain")),
        "runner": P.runner(env),
        "platform": f"{platform.system()} {platform.machine()}",
        "python": platform.python_version(),
        **p,
        "is_validation_evidence": False,
        "extends_to_other_environments": False,
        "extends_to_later_commits": False,
        "not_evidence": NOT_EVIDENCE,
    }


def receipt_problems(r: dict) -> list[str]:
    """Why a receipt cannot be read as it presents itself."""
    if r.get("schema") != SCHEMA:
        return [f"schema is {r.get('schema')!r}, not {SCHEMA!r}"]
    bad: list[str] = []
    obs = r.get("observation")
    if not isinstance(obs, dict):
        return ["no observation"]
    want = statements(classify(obs))
    for key, value in want.items():
        if r.get(key) != value:
            bad.append(f"{key} is {r.get(key)!r}; the observation gives {value!r}")
    for key in (
        "is_validation_evidence",
        "extends_to_other_environments",
        "extends_to_later_commits",
    ):
        if r.get(key) is not False:
            bad.append(f"{key} must be false")
    if r.get("not_evidence") != NOT_EVIDENCE:
        bad.append("the not_evidence sentence is missing or altered")
    if (r.get("runner") or {}).get("kind") not in ("local", "github-actions"):
        bad.append("runner kind is neither local nor github-actions")
    return bad


def write_receipt(out: Path, env: dict[str, str] | None = None, context: str = "manual") -> dict:
    receipt = build_receipt(probe(env), env, context)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(receipt, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, out)
    return receipt


# --------------------------------------------- reading a CI-validation receipt


def classify_validation_receipt(r: dict, pin: str | None = None) -> dict:
    """What a the CI-validation receipt writer receipt may be cited as, from its own fields.
    The version is the banner the receipt stored; nothing is run."""
    pin = P.lock_pin() if pin is None else pin
    banner = (r.get("tools") or {}).get("tesseract")
    m = P.VERSION_RE.search(banner) if isinstance(banner, str) else None
    version = m.group(1) if m else None
    if version is None:
        cls = "no_tesseract_recorded"
    elif pin and version == pin:
        cls = "pinned_version"
    else:
        cls = "other_version"
    kind = r.get("runner")
    kind = kind.get("kind") if isinstance(kind, dict) else kind
    hosted = kind == "github-actions"
    pinned = cls == "pinned_version"
    return {
        "tesseract_banner": banner,
        "tesseract_version": version,
        "lock_pin": pin,
        "tesseract_class": cls,
        "runner": kind,
        # the field says what the process was told; a hosted run is established
        # against the Actions API (the CI-validation receipt writer observe), never here
        "runner_field_says_hosted": hosted,
        "may_be_cited_as_pinned_version_evidence": pinned,
        "may_be_cited_as_hosted_pinned_evidence": pinned and hosted,
        "reading": (
            "recorded on the pinned Tesseract version"
            if pinned
            else "NOT recorded on the pinned Tesseract version: whatever its steps say, "
            "it is not evidence about the pinned build"
        )
        + (
            "; runner field says github-actions" if hosted else "; a local run, not hosted evidence"
        ),
    }


def tracked_validation_receipts() -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--", "results"],
        capture_output=True,
        check=False,
    ).stdout.decode()
    return sorted(p for p in out.split("\0") if p.endswith(".json") and "receipt" in p.lower())


def ledger() -> dict:
    rows, counts = [], {}
    for rel in tracked_validation_receipts():
        try:
            r = json.loads((ROOT / rel).read_text())
        except (OSError, ValueError):
            continue
        if (
            not isinstance(r, dict)
            or not isinstance(r.get("tools"), dict)
            or "tesseract" not in r["tools"]
            or "steps" not in r
        ):
            continue
        c = classify_validation_receipt(r)
        key = f"{c['runner']}/{c['tesseract_class']}/{c['tesseract_version']}"
        counts[key] = counts.get(key, 0) + 1
        rows.append(
            {
                "path": rel,
                "commit": r.get("commit"),
                "tier": r.get("tier"),
                "runner": c["runner"],
                "tesseract_version": c["tesseract_version"],
                "tesseract_class": c["tesseract_class"],
            }
        )
    return {
        "lock_pin": P.lock_pin(),
        "receipts": len(rows),
        "by_runner_class_version": dict(sorted(counts.items())),
        "rows": rows,
    }


# ------------------------------------------------------------ negative controls


def control_cases(tmp: Path) -> list[tuple[str, dict[str, str], str]]:
    """(name, environment, expected class). No case needs a real Tesseract."""
    pin = P.lock_pin() or "5.5.5"
    empty = tmp / "empty_path"
    empty.mkdir(exist_ok=True)

    def on_path(binary: Path) -> dict[str, str]:
        d = tmp / f"path_{binary.name}"
        d.mkdir(exist_ok=True)
        (d / "tesseract").write_bytes(binary.read_bytes())
        (d / "tesseract").chmod(0o755)
        return {"PATH": f"{d}:/usr/bin:/bin"}

    def by_var(binary: Path) -> dict[str, str]:
        return {"PATH": f"{empty}:/usr/bin:/bin", P.TESSERACT_ENV: str(binary)}

    mk = P.fake_tesseract
    return [
        ("nothing on PATH, variable unset", {"PATH": str(empty)}, "unusable"),
        (
            "the 4.1.1 of Ubuntu 22.04 with por, on PATH",
            on_path(mk(tmp / "four", "tesseract 4.1.1", ("eng", "osd", P.LANG))),
            "other_version",
        ),
        (
            "another 5.x with por, through the variable",
            by_var(mk(tmp / "other5", "tesseract 5.3.0", (P.LANG,))),
            "other_version",
        ),
        (
            "the pinned version without por",
            by_var(mk(tmp / "nopor", f"tesseract {pin}", ("eng",))),
            "unusable",
        ),
        (
            "a binary outside the locked install that says it is the pinned version",
            by_var(mk(tmp / "says_pinned", f"tesseract {pin}", (P.LANG,))),
            "pinned_version_other_install",
        ),
    ]


def cmd_controls(_a) -> int:
    failed = 0
    with tempfile.TemporaryDirectory(prefix="validation_env_controls_") as t:
        tmp = Path(t)
        for name, env, want in control_cases(tmp):
            p = probe(env)
            r = build_receipt(p, env, "control")
            ok = p["environment_class"] == want and not receipt_problems(r)
            # a receipt edited to claim the pinned build must not read as one
            if not CLASSES[want][0]:
                forged = {**r, "may_be_cited_as_pinned_version_evidence": True}
                ok = ok and bool(receipt_problems(forged))
            failed += not ok
            print(
                f"{'ok  ' if ok else 'FAIL'} {name}: {p['environment_class']}"
                + ("" if ok else f" (expected {want})")
            )
    pin = P.lock_pin()
    for banner, runner, want in (
        ("tesseract 4.1.1", "local", (False, False)),
        ("tesseract 4.1.1", "github-actions", (False, False)),
        (f"tesseract {pin}", "local", (True, False)),
        (f"tesseract {pin}", "github-actions", (True, True)),
        (None, "local", (False, False)),
    ):
        c = classify_validation_receipt({"tools": {"tesseract": banner}, "runner": runner})
        got = (
            c["may_be_cited_as_pinned_version_evidence"],
            c["may_be_cited_as_hosted_pinned_evidence"],
        )
        failed += got != want
        print(
            f"{'ok  ' if got == want else 'FAIL'} validation receipt {banner!r} on {runner}: "
            f"{c['tesseract_class']}"
        )
    print(
        f"validation_environment controls: {'ok' if not failed else f'{failed} FAILED'} "
        "(fake binaries and invented receipts only; nothing validated)"
    )
    return 1 if failed else 0


# -------------------------------------------------------------------- commands


def cmd_probe(a) -> int:
    p = probe()
    print(json.dumps(p, indent=1, sort_keys=True) if a.json else one_line(p))
    if a.require_pinned and not p["is_locked_install"]:
        print(
            "validation_environment: NOT the locked install; run `make tesseract5` and go "
            "through `make`, or export MALHA_TESSERACT_CMD=$(bash scripts/install_tesseract5.sh "
            "--print)",
            file=sys.stderr,
        )
        return EXIT_NOT_PINNED
    return 0


def cmd_receipt(a) -> int:
    r = write_receipt(Path(a.out), context="manual")
    print(one_line(r))
    print(f"wrote {a.out}")
    return 0


def cmd_check(a) -> int:
    r = json.loads(Path(a.receipt).read_text())
    bad = receipt_problems(r)
    for b in bad:
        print(f"validation_environment check: {b}")
    if bad:
        return 1
    print(one_line(r))
    if a.require_pinned and not r["is_locked_install"]:
        print(
            "validation_environment check: the receipt is consistent and does NOT record "
            "the locked install",
            file=sys.stderr,
        )
        return EXIT_NOT_PINNED
    return 0


def cmd_classify(a) -> int:
    c = classify_validation_receipt(json.loads(Path(a.receipt).read_text()))
    print(json.dumps(c, indent=1, sort_keys=True))
    if a.require_pinned and not c["may_be_cited_as_pinned_version_evidence"]:
        return EXIT_NOT_PINNED
    return 0


def cmd_ledger(a) -> int:
    led = ledger()
    if a.json:
        print(json.dumps(led, indent=1, sort_keys=True))
        return 0
    print(f"lock pins {led['lock_pin']}; {led['receipts']} tracked validation receipts")
    for key, n in led["by_runner_class_version"].items():
        print(f"  {n:4d}  {key}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("probe")
    s.add_argument("--json", action="store_true")
    s.add_argument("--require-pinned", action="store_true")
    s.set_defaults(fn=cmd_probe)
    s = sub.add_parser("receipt")
    s.add_argument("--out", default=str(DEFAULT_OUT), help="default is gitignored")
    s.set_defaults(fn=cmd_receipt)
    s = sub.add_parser("check")
    s.add_argument("--receipt", default=str(DEFAULT_OUT))
    s.add_argument("--require-pinned", action="store_true")
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("classify-receipt")
    s.add_argument("--receipt", required=True)
    s.add_argument("--require-pinned", action="store_true")
    s.set_defaults(fn=cmd_classify)
    s = sub.add_parser("ledger")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_ledger)
    s = sub.add_parser("controls")
    s.set_defaults(fn=cmd_controls)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
