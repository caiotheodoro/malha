"""Build the pool-check container from a commit, run the pool sample (or, only
when explicitly asked, the full pool) inside it with no network, and write a
receipt that says what was built, from which commit, at what scope, and what
the check gave (D201, extended in D216; route B of docs/REPRO_POOL_RUNBOOK.md).

`tools/repro-pool.Dockerfile` installs the Tesseract pinned in
`tools/tesseract5-linux-64.lock` into an image whose files are `git archive` of
one commit. This script is the only writer of a container receipt:

  plan      print the build and run commands for HEAD. Runs no docker and
            writes nothing.
  preflight which of the things the run needs are present (a clone, a clean
            commit, docker, a daemon, an image of this commit). Exit 0 if
            ready, 3 if refused. Builds nothing.
  build     `git archive HEAD | docker build`, the image labelled with the
            commit, its tree and the hashes of the Dockerfile and the lock.
            Needs the network once.
  run       refuse unless the image of HEAD passes the exact labels; start the
            inspected image id (never the mutable tag) with `--network none`
            and the clone's .git mounted read-only; inside, refuse unless git
            finds the image's files exactly the commit; then the scope's
            receipt target. Write one receipt that holds the inner receipt.
  check     read the tracked container receipts and fail unless each outcome
            follows from what it recorded. Runs no docker and no Tesseract.
  controls  offline negative controls: fake `docker` programs, each of which
            must get the verdict written beside it; a refused run must start
            no container.

What a container receipt is: one run, on the machine that wrote it, at the
commit and scope it names. Harness v1/v2 receipts are local-only historical
records. A v3 receipt carries a runner block: `local`, or `github-actions`
when the outer process was handed GitHub's runner variables. That hosted field
is self-reported until the Actions run is observed, and even then it is not
third-party confirmation. A sample receipt is not the whole pool; even a full
receipt is not a statement about any other commit or machine. A refusal is a
receipt too and is not a reproduction.

Nothing here writes under results/v22/, edits a manifest, or pushes an image.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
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
SCHEMA = "malha.repro_pool_container/1"
LANE = "tesseract5-repro-pool-container-harness"
DOCKERFILE_REL = "tools/repro-pool.Dockerfile"
LOCK_REL = "tools/tesseract5-linux-64.lock"
IMAGE_REPO = "malha-repro-pool"
CONTAINER_RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt.json"
SCRATCH = ROOT / "results" / "generated" / "repro_pool_container"  # gitignored
WORKDIR = "/malha"
EXIT_REFUSED = 3
LABELS = ("malha.commit", "malha.tree", "malha.dockerfile_sha256", "malha.lock_sha256")
# The files whose change makes a container receipt earlier-input evidence for a
# later tree. The harness script itself is not one: it writes and reads the
# receipt but is not an input of the worlds being regenerated.
POOL_INPUT_PATHS = (
    "src", "taxonomy.json", "results/v22/design", "results/v22/pool",
    "scripts/verify_pool_repro.py", "scripts/generate_v22_pool.py",
    "scripts/repro_pool_env.py", DOCKERFILE_REL, LOCK_REL, "uv.lock",
    "scripts/install_tesseract5.sh", "scripts/bootstrap.sh",
)

# verdict -> (ready, what to do). `preflight` tests them in this order.
VERDICTS = {
    "not_a_clone": (False, ("the directory has no .git directory of its own (an archive, or a "
                           "linked worktree); the receipt names a commit and the container reads "
                           "it from a mounted .git: use a clone")),
    "no_commit": (False, "git gave no commit for HEAD"),
    "tracked_files_differ": (False, ("tracked files differ from HEAD (or the index does); the "
                                    "image holds the commit, so commit or stash first")),
    "no_docker": (False, ("no `docker` on PATH; install Docker, or use route A "
                         "(`make tesseract5`) or route C (the hosted workflow)")),
    "daemon_unreachable": (False, "`docker version` did not reach a daemon"),
    "no_image": (False, ("no image of this commit; run `make repro-pool-container-build` "
                        "(needs the network once)")),
    "image_of_other_commit": (False, ("the image under this tag is labelled with another commit "
                                     "or tree; build again")),
    "image_of_other_dockerfile": (False, ("the image under this tag is labelled with other "
                                         "hashes of the Dockerfile or the lock; build again")),
    "ready": (True, "an image of this commit is present"),
}
# what `build` needs is less than what `run` needs
BUILD_BLOCKERS = ("not_a_clone", "no_commit", "tracked_files_differ", "no_docker",
                  "daemon_unreachable")

OUTCOMES_V1_2 = {
    "refused_host": "No container was started: the host could not run the container route "
                    "(see the preflight verdict). No world was regenerated. This receipt is not "
                    "a reproduction and is not a failure of the committed hashes.",
    "refused_image": "A container was started and stopped before the pool check: git, inside "
                     "it, did not find the files of the image equal to the commit. No world was "
                     "regenerated. This receipt is not a reproduction.",
    "refused_environment": "The container ran and the pool check refused the Tesseract it found "
                           "inside. No world was regenerated. This receipt is not a "
                           "reproduction and is not a failure of the committed hashes.",
    "reproduced_sample": "Inside a container built from the commit named here, with no network, "
                         "the selected worlds were regenerated and every hash equals the "
                         "committed manifest. The selection is part of each slice, not all of "
                         "it. The run is local: one machine, one image, not a hosted runner.",
    "reproduced_full": "Inside a container built from the commit named here, with no network, "
                       "every world of the selected slices was regenerated and every hash equals "
                       "the committed manifest. The run is local: one machine, one image, not a "
                       "hosted runner.",
    "mismatch": "Inside the container worlds were regenerated and at least one hash differs "
                "from the committed manifest.",
    "error": "The container ran and left no receipt of the pool check; nothing is known from "
             "this run.",
}

# Harness v3 keeps the v1/v2 outcomes unchanged for historical receipts and
# makes the reproduction sentences runner-neutral for new receipts. Whether
# the one machine was local or GitHub-hosted is a field with its own checks,
# not prose baked into the outcome.
OUTCOMES = {
    **{k: v for k, v in OUTCOMES_V1_2.items()
       if k not in ("reproduced_sample", "reproduced_full")},
    "reproduced_sample": "Inside a container built from the commit named here, with no network, "
                         "the selected worlds were regenerated and every hash equals the "
                         "committed manifest. The selection is part of each slice, not all of "
                         "it. The run is one machine and one image; the runner block says "
                         "whether that machine was local or GitHub-hosted. It is not "
                         "third-party confirmation.",
    "reproduced_full": "Inside a container built from the commit named here, with no network, "
                       "every world of the selected slices was regenerated and every hash equals "
                       "the committed manifest. The run is one machine and one image; the "
                       "runner block says whether that machine was local or GitHub-hosted. It "
                       "is not third-party confirmation.",
}


def outcome_readings(version: int) -> dict[str, str]:
    """The fixed outcome sentences of one harness version."""
    return OUTCOMES_V1_2 if version in (1, 2) else OUTCOMES


# The program the D201 container ran. A v1 receipt is read against exactly
# this program: it is historical evidence, not the program a new run uses.
INNER_V1 = r"""
mkdir -p /out
git rev-parse HEAD > /out/commit 2> /out/git_err || true
git status --porcelain --untracked-files=no > /out/status 2>> /out/git_err
echo $? > /out/status_exit
uv --version > /out/uv 2>&1 || true
( . /etc/os-release && echo "$PRETTY_NAME" ) > /out/os 2>&1 || true
.venv/bin/python -c 'import json; from PIL import features as f, __version__ as v; print(json.dumps({"pillow": v, "raqm": bool(f.check("raqm")), "fribidi": f.version("fribidi"), "harfbuzz": f.version("harfbuzz"), "freetype": f.version("freetype2")}))' > /out/text_layout 2> /out/text_layout_err || true
if [ "$(cat /out/commit)" = "$MALHA_EXPECT_COMMIT" ] && [ "$(cat /out/status_exit)" = 0 ] \
   && [ ! -s /out/status ]; then
  make repro-pool-receipt OUT=/out/receipt.json WORKERS="$MALHA_WORKERS"
  echo $? > /out/make_exit
else
  echo "image files are not the commit $MALHA_EXPECT_COMMIT; the pool check was not run" >&2
  echo refused > /out/refused
fi
exit 0
"""

# The program a new container run uses (D216). Besides the D201 comparison of
# tracked files it also refuses a source file git does not track. Ignored
# files are expected: the image holds .venv/ and .tools/, and the pool check
# writes under results/generated/. An extra unignored file under src/ would be
# invisible to `git status --untracked-files=no` and is not.
INNER = r"""
mkdir -p /out
git rev-parse HEAD > /out/commit 2> /out/git_err || true
git status --porcelain --untracked-files=no > /out/status 2>> /out/git_err
echo $? > /out/status_exit
git ls-files --others --exclude-standard > /out/untracked_before 2>> /out/git_err
echo $? > /out/untracked_exit
uv --version > /out/uv 2>&1 || true
( . /etc/os-release && echo "$PRETTY_NAME" ) > /out/os 2>&1 || true
.venv/bin/python -c 'import json; from PIL import features as f, __version__ as v; print(json.dumps({"pillow": v, "raqm": bool(f.check("raqm")), "fribidi": f.version("fribidi"), "harfbuzz": f.version("harfbuzz"), "freetype": f.version("freetype2")}))' > /out/text_layout 2> /out/text_layout_err || true
if [ "$(cat /out/commit)" = "$MALHA_EXPECT_COMMIT" ] && [ "$(cat /out/status_exit)" = 0 ] \
   && [ ! -s /out/status ] && [ "$(cat /out/untracked_exit)" = 0 ] \
   && [ ! -s /out/untracked_before ]; then
  make repro-pool-receipt OUT=/out/receipt.json WORKERS="$MALHA_WORKERS"
  echo $? > /out/make_exit
else
  echo "image files are not exactly the commit $MALHA_EXPECT_COMMIT; the pool check was not run" >&2
  echo refused > /out/refused
fi
exit 0
"""
# The same program with the full-pool receipt target substituted. Keeping it
# separate from the sample program makes the scope a property of the exact
# program hash, not only of prose in the receipt.
INNER_FULL = INNER.replace("make repro-pool-receipt", "make repro-pool-full-receipt")
SCOPES = ("sample", "full")
INNER_PROGRAMS = {"sample": INNER, "full": INNER_FULL}
HARNESS_VERSION = 3


def _env_module():
    name = "repro_pool_env"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(*a: str, binary: bool = False):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, check=False)
    if r.returncode != 0:
        return None
    return r.stdout if binary else r.stdout.decode().strip()


def _at_commit(commit: str, rel: str) -> bytes | None:
    """The bytes of a file at a commit, or None when this clone lacks them."""
    return _git("show", f"{commit}:{rel}", binary=True)


# ----------------------------------------------------------------- the host

def git_state() -> dict:
    """What the harness reads from the clone. The hashes are of the files at
    the commit, not of the working tree: the image is built from the commit."""
    gitdir = ROOT / ".git"
    commit = _git("rev-parse", "HEAD") if gitdir.is_dir() else None
    tree = _git("rev-parse", "HEAD^{tree}") if commit else None
    dirty = (_git("status", "--porcelain", "--untracked-files=no") or "") if commit else ""
    alternates = []
    alt = gitdir / "objects" / "info" / "alternates"
    if gitdir.is_dir() and alt.is_file():
        alternates = [ln.strip() for ln in alt.read_text().splitlines()
                      if ln.strip() and not ln.startswith("#")]
    df = _at_commit(commit, DOCKERFILE_REL) if commit else None
    lk = _at_commit(commit, LOCK_REL) if commit else None
    return {
        "is_clone": gitdir.is_dir(),
        "commit": commit or None,
        "tree": tree or None,
        "tracked_changes": [ln for ln in dirty.splitlines() if ln.strip()],
        "alternates": alternates,
        "dockerfile_sha256": _sha256(df) if df is not None else None,
        "lock_sha256": _sha256(lk) if lk is not None else None,
        "base_image": base_image(df.decode()) if df is not None else None,
    }


def base_image(dockerfile_text: str) -> str | None:
    m = re.search(r"^FROM\s+(\S+)", dockerfile_text, re.MULTILINE)
    return m.group(1) if m else None


def image_tag(commit: str) -> str:
    return f"{IMAGE_REPO}:{commit[:12]}"


def want_labels(state: dict) -> dict[str, str]:
    return {"malha.commit": state["commit"], "malha.tree": state["tree"],
            "malha.dockerfile_sha256": state["dockerfile_sha256"],
            "malha.lock_sha256": state["lock_sha256"]}


def _docker(args: list[str], env: dict[str, str], **kw) -> subprocess.CompletedProcess:
    exe = shutil.which("docker", path=env.get("PATH", ""))
    return subprocess.run([exe or "docker", *args], env=env, check=False, **kw)


def inspect_image(tag: str, env: dict[str, str]) -> dict | None:
    r = _docker(["image", "inspect", tag, "--format", "{{json .}}"], env,
                capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        d = json.loads(r.stdout)
    except json.JSONDecodeError:
        return None
    d = d[0] if isinstance(d, list) and d else d
    if not isinstance(d, dict):
        return None
    return {"id": d.get("Id"), "created": d.get("Created"), "size_bytes": d.get("Size"),
            "architecture": d.get("Architecture"), "os": d.get("Os"),
            "labels": {k: v for k, v in ((d.get("Config") or {}).get("Labels") or {}).items()
                       if k in LABELS}}


def preflight(env: dict[str, str] | None = None, state: dict | None = None,
              for_build: bool = False) -> dict:
    """One verdict, the first that applies. Starts no container and builds
    nothing; with `for_build` it stops before asking for an image."""
    env = dict(os.environ if env is None else env)
    state = git_state() if state is None else state
    docker_bin = shutil.which("docker", path=env.get("PATH", ""))
    server, image = None, None

    def verdict() -> str:
        nonlocal server, image
        if not state["is_clone"]:
            return "not_a_clone"
        if not state["commit"] or not state["tree"] or not state["dockerfile_sha256"]:
            return "no_commit"
        if state["tracked_changes"]:
            return "tracked_files_differ"
        if not docker_bin:
            return "no_docker"
        r = _docker(["version", "--format", "{{.Server.Version}}"], env,
                    capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            return "daemon_unreachable"
        server = r.stdout.strip().splitlines()[-1]
        if for_build:
            return "ready"
        image = inspect_image(image_tag(state["commit"]), env)
        if image is None:
            return "no_image"
        want, got = want_labels(state), image["labels"]
        if any(got.get(k) != want[k] for k in ("malha.commit", "malha.tree")):
            return "image_of_other_commit"
        if any(got.get(k) != want[k] for k in ("malha.dockerfile_sha256", "malha.lock_sha256")):
            return "image_of_other_dockerfile"
        return "ready"

    v = verdict()
    ok, note = VERDICTS[v]
    if for_build and v == "ready":
        note = "the image can be built"
    return {"for": "build" if for_build else "run", "verdict": v, "ready": ok, "note": note,
            "docker_on_path": bool(docker_bin), "docker_server": server,
            "tracked_changes": len(state["tracked_changes"]), "image": image}


# ------------------------------------------------------------- the commands

def build_argv(state: dict) -> list[str]:
    argv = ["docker", "build", "-f", DOCKERFILE_REL, "-t", image_tag(state["commit"])]
    for k, v in want_labels(state).items():
        argv += ["--label", f"{k}={v}"]
    return argv + ["-"]


def run_argv(state: dict, *, cpus: int, workers: int, scope: str = "sample",
             image_id: str | None = None, shown: bool = False) -> list[str]:
    """`docker create` for the run. With `shown`, host paths and the exact
    image reference are written as a receipt may hold them. A real run uses
    the inspected image id, not the mutable tag."""
    if scope not in SCOPES:
        raise ValueError(f"unknown pool scope {scope!r}")
    gitdir = "<clone>/.git" if shown else str(ROOT / ".git")
    image_ref = image_id or ("<inspected-image-id>" if shown else image_tag(state["commit"]))
    argv = ["docker", "create", "--network", "none", "--cpus", str(cpus),
            "-e", "UV_OFFLINE=1", "-e", "GIT_OPTIONAL_LOCKS=0",
            "-e", "GIT_CONFIG_COUNT=1", "-e", "GIT_CONFIG_KEY_0=safe.directory",
            "-e", f"GIT_CONFIG_VALUE_0={WORKDIR}",
            "-e", f"MALHA_EXPECT_COMMIT={state['commit']}", "-e", f"MALHA_WORKERS={workers}",
            "-e", f"MALHA_POOL_SCOPE={scope}",
            "-v", f"{gitdir}:{WORKDIR}/.git:ro"]
    for i, alt in enumerate(state["alternates"]):
        if os.path.isabs(alt):  # a `git clone --shared`: the objects live elsewhere
            argv += ["-v", f"<alternate-objects-{i}>:<same-path>:ro" if shown
                     else f"{alt}:{alt}:ro"]
    program = INNER_PROGRAMS[scope]
    return argv + [image_ref, "bash", "-c", "<INNER>" if shown else program]


def cmd_plan(a) -> int:
    s = git_state()
    if not s["commit"]:
        print("repro_pool_container plan: no commit (not a clone)", file=sys.stderr)
        return EXIT_REFUSED
    scope = "full" if a.full else "sample"
    print(f"commit      {s['commit']}\ntree        {s['tree']}")
    print(f"dockerfile  {DOCKERFILE_REL} sha256 {s['dockerfile_sha256']}")
    print(f"base image  {s['base_image']}")
    print(f"lock        {LOCK_REL} sha256 {s['lock_sha256']}")
    print(f"pool scope  {scope}")
    print("\n# build (needs the network: apt, uv, the Python packages, the pinned Tesseract)")
    print(f"git archive --format=tar {s['commit']} | " + " ".join(build_argv(s)))
    print("\n# run (no network; the clone's .git read-only; the files copied out, then removed)")
    print(" ".join(run_argv(s, cpus=a.cpus, workers=a.workers, scope=scope, shown=True)))
    print("docker start -a <container> ; docker cp <container>:/out/. <scratch> ; "
          "docker rm <container>")
    print("\n# <INNER>, the program the container runs:")
    print(INNER_PROGRAMS[scope].strip())
    boundary = ("every selected world" if scope == "full" else
                "the sample only; it is never evidence of the whole pool")
    print(f"\nplan only: no docker was called, nothing was built, run or written; "
          f"if run, this command would test {boundary} at the commit named above")
    return 0


def cmd_preflight(a) -> int:
    p = preflight(for_build=a.for_build)
    if a.json:
        print(json.dumps(p, indent=1))
    else:
        print(f"docker    {'on PATH' if p['docker_on_path'] else 'absent'}; "
              f"server {p['docker_server']}")
        print(f"verdict   {p['verdict']} (for {p['for']}): {p['note']}")
    return 0 if p["ready"] else EXIT_REFUSED


def cmd_build(a) -> int:
    env = dict(os.environ)
    state = git_state()
    p = preflight(env, state, for_build=True)
    if not p["ready"]:
        print(f"repro_pool_container build: REFUSED ({p['verdict']}): {p['note']}. "
              "Nothing was built.", file=sys.stderr)
        return EXIT_REFUSED
    SCRATCH.mkdir(parents=True, exist_ok=True)
    log = SCRATCH / f"build_{state['commit'][:12]}.log"
    with log.open("wb") as fh:
        arch = subprocess.Popen(["git", "-C", str(ROOT), "archive", "--format=tar",
                                 state["commit"]], stdout=subprocess.PIPE)
        r = _docker(build_argv(state)[1:], env, stdin=arch.stdout, stdout=fh,
                    stderr=subprocess.STDOUT)
        arch.stdout.close()
        arch.wait()
    if r.returncode != 0 or arch.returncode != 0:
        print(f"repro_pool_container build: FAILED (docker exit {r.returncode}, git archive "
              f"exit {arch.returncode}); log at {log}", file=sys.stderr)
        return 1
    img = inspect_image(image_tag(state["commit"]), env)
    print(f"repro_pool_container build: built {image_tag(state['commit'])} "
          f"({(img or {}).get('id')}) from commit {state['commit']}; log at {log}. "
          "An image is not a reproduction: `make repro-pool-container-receipt` runs the check.")
    return 0


def _read(d: Path, name: str) -> str | None:
    f = d / name
    return f.read_text().strip() if f.is_file() else None


def _json(text: str | None):
    try:
        return json.loads(text) if text else None
    except json.JSONDecodeError:
        return None


def run_container(state: dict, env: dict[str, str], *, cpus: int, workers: int,
                  scope: str, image_id: str, log: Path) -> dict:
    """Create, start, copy /out, remove. Returns what the container left."""
    argv = run_argv(state, cpus=cpus, workers=workers, scope=scope, image_id=image_id)
    c = _docker(argv[1:], env, capture_output=True, text=True)
    cid = c.stdout.strip().splitlines()[-1] if c.returncode == 0 and c.stdout.strip() else None
    left = {"created": cid is not None, "container_exit_code": None, "in_container": None,
            "inner_receipt": None}
    if cid is None:
        log.write_text(c.stdout + c.stderr)
        return left
    try:
        with log.open("wb") as fh:
            left["container_exit_code"] = _docker(["start", "-a", cid], env, stdout=fh,
                                                  stderr=subprocess.STDOUT).returncode
        with tempfile.TemporaryDirectory(prefix="repro_pool_container_") as t:
            out = Path(t) / "out"
            _docker(["cp", f"{cid}:/out/.", str(out)], env, capture_output=True)
            if out.is_dir():
                mk = _read(out, "make_exit")
                left["in_container"] = {
                    "commit": _read(out, "commit"),
                    "tracked_status": _read(out, "status"),
                    "status_exit": _read(out, "status_exit"),
                    "untracked_before": _read(out, "untracked_before"),
                    "untracked_exit": _read(out, "untracked_exit"),
                    "git_stderr": _read(out, "git_err"),
                    "uv": _read(out, "uv"),
                    "os": _read(out, "os"),
                    "text_layout": _json(_read(out, "text_layout")),
                    "pool_check_refused_by_image": (out / "refused").is_file(),
                    "make_exit": int(mk) if mk and mk.isdigit() else None,
                }
                rec = out / "receipt.json"
                if rec.is_file():
                    left["inner_receipt"] = json.loads(rec.read_text())
    finally:
        _docker(["rm", "-f", cid], env, capture_output=True)
    return left


def outcome_of(p: dict, left: dict | None) -> str:
    if not p["ready"] or left is None or not left["created"]:
        return "refused_host" if not p["ready"] else "error"
    inside = left["in_container"] or {}
    if inside.get("pool_check_refused_by_image"):
        return "refused_image"
    inner = left["inner_receipt"]
    if inner is None:
        return "error"
    o = inner.get("outcome")
    return o if o in OUTCOMES else "error"


def claim_for(outcome: str, runner_kind: str = "local") -> dict:
    """The boundary a receipt may be cited for, derived from its outcome and
    runner. A sample is never full-pool evidence; no container receipt extends
    to another machine or to a later commit. A GitHub-hosted runner is still
    not third-party confirmation."""
    if runner_kind not in ("local", "github-actions"):
        raise ValueError(f"unknown runner kind {runner_kind!r}")
    return {
        "scope_of_reproduction": ("full" if outcome == "reproduced_full" else
                                  "sample" if outcome == "reproduced_sample" else "none"),
        "full_pool_reproduction": outcome == "reproduced_full",
        "extends_to_later_commits": False,
        "extends_to_other_machines": False,
        "hosted_run": runner_kind == "github-actions",
    }


def build_receipt(state: dict, p: dict, left: dict | None, *, cpus: int, workers: int,
                  scope: str = "sample", runner: dict | None = None) -> dict:
    if scope not in SCOPES:
        raise ValueError(f"unknown pool scope {scope!r}")
    outcome = outcome_of(p, left)
    started = left is not None and left["created"]
    image_id = (p.get("image") or {}).get("id")
    runner = {"kind": "local", "github": None} if runner is None else runner
    target = "repro-pool-full-receipt" if scope == "full" else "repro-pool-receipt"
    program = INNER_PROGRAMS[scope]
    return {
        "schema": SCHEMA,
        "harness_version": HARNESS_VERSION,
        "what": "one call of scripts/repro_pool_container.py run: the host preflight, and only "
                "if it was ready a container of the exact inspected image of this commit, "
                f"without network, running `make {target}`",
        "lane": LANE,
        "recorded_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": state["commit"],
        "git_tree": state["tree"],
        "pool_scope": scope,
        "claim": claim_for(outcome, runner.get("kind")),
        "runner": {"kind": runner.get("kind"), "container": "docker",
                   "github": runner.get("github")},
        "harness_script_sha256": _sha256(Path(__file__).read_bytes()),
        "host": {"platform": platform.platform(), "docker_server": p["docker_server"]},
        "preflight": {k: p[k] for k in ("for", "verdict", "ready", "note", "docker_on_path",
                                        "tracked_changes")},
        "image": None if p["image"] is None else {
            "tag": image_tag(state["commit"]), **p["image"],
            "dockerfile": DOCKERFILE_REL, "dockerfile_sha256": state["dockerfile_sha256"],
            "lock": LOCK_REL, "lock_sha256": state["lock_sha256"],
            "base_image": state["base_image"],
            "base_pinned_by_digest": "@sha256:" in (state["base_image"] or ""),
        },
        "run": None if not started else {
            "argv": run_argv(state, cpus=cpus, workers=workers, scope=scope,
                             image_id=image_id, shown=True),
            "image_reference": image_id,
            "scope": scope,
            "make_target": target,
            "inner_program_sha256": _sha256(program.encode()),
            "network": "none", "cpus": cpus, "workers": workers,
            "container_exit_code": left["container_exit_code"],
            "in_container": left["in_container"],
        },
        "inner_receipt": left["inner_receipt"] if started else None,
        "outcome": outcome,
        "reading": OUTCOMES[outcome],
    }


def receipt_problems(r: dict) -> list[str]:
    """Why a container receipt cannot be read as it presents itself. Reads the
    receipt alone; `repository_problems` compares it with the clone."""
    if r.get("schema") != SCHEMA:
        return [f"schema is {r.get('schema')!r}, not {SCHEMA!r}"]
    bad: list[str] = []
    outcome, p = r.get("outcome"), r.get("preflight") or {}
    image, run, inner = r.get("image"), r.get("run"), r.get("inner_receipt")
    commit = str(r.get("git_commit"))
    version = r.get("harness_version", 1)  # D201 receipts predate the field
    if version not in (1, 2, 3):
        bad.append(f"unknown harness_version {version!r}")
        version = 1
    scope = "sample" if version == 1 else r.get("pool_scope")
    if scope not in SCOPES:
        bad.append(f"unknown pool scope {scope!r}")
        scope = "sample"
    if version == 1 and outcome == "reproduced_full":
        bad.append("the v1 harness ran the sample only and cannot carry a full reproduction")
    runner = r.get("runner") or {}
    if not isinstance(runner, dict):
        bad.append("the runner is not an object")
        runner = {}
    if version == 2 and r.get("claim") != claim_for(outcome):
        bad.append("the claim boundary is not the one the outcome gives")
    if version == 3 and runner.get("kind") in ("local", "github-actions") \
            and r.get("claim") != claim_for(outcome, str(runner.get("kind"))):
        bad.append("the claim boundary is not the one the outcome and runner give")
    readings = outcome_readings(version)
    if outcome not in readings:
        return [f"unknown outcome {outcome!r}"]
    if r.get("reading") != readings[outcome]:
        bad.append("the reading is not the sentence of the outcome for the harness version")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        bad.append("no commit")
    if version in (1, 2):
        if runner.get("kind") != "local" or runner.get("github"):
            bad.append("a v1/v2 container receipt is a local run; this one says otherwise")
    else:
        if runner.get("kind") not in ("local", "github-actions"):
            bad.append(f"unknown runner kind {runner.get('kind')!r}")
        if runner.get("container") != "docker":
            bad.append("the runner does not name docker as the container")
        if runner.get("kind") == "local" and runner.get("github") is not None:
            bad.append("a local runner with a GitHub block")
        if runner.get("kind") == "github-actions":
            gh = runner.get("github") or {}
            if not gh.get("GITHUB_RUN_ID"):
                bad.append("a hosted runner without a GitHub run id")
            if not gh.get("GITHUB_WORKFLOW") or not gh.get("GITHUB_SHA"):
                bad.append("a hosted runner without workflow or sha metadata")
        if not re.fullmatch(r"[0-9a-f]{64}", str(r.get("harness_script_sha256"))):
            bad.append("no harness script hash")
    v = p.get("verdict")
    if v not in VERDICTS or p.get("ready") != VERDICTS[v][0]:
        bad.append(f"preflight verdict {v!r} is unknown or contradicts `ready`")
        return bad
    if v != "ready":
        if outcome != "refused_host":
            bad.append(f"the host was refused ({v}) and the outcome is {outcome!r}")
        if run is not None or inner is not None:
            bad.append("the host was refused and the receipt carries a container run")
        return bad
    if outcome == "refused_host":
        bad.append("a host refusal whose preflight was ready")
    if p.get("tracked_changes"):
        bad.append("preflight was ready with tracked changes")
    if not isinstance(image, dict):
        return bad + ["no image"]
    labels = image.get("labels") or {}
    if labels.get("malha.commit") != commit or labels.get("malha.tree") != r.get("git_tree"):
        bad.append("the image is labelled with another commit or tree than the receipt names")
    if (labels.get("malha.dockerfile_sha256") != image.get("dockerfile_sha256")
            or labels.get("malha.lock_sha256") != image.get("lock_sha256")):
        bad.append("the image's labels and the receipt name different Dockerfile or lock hashes")
    if image.get("base_pinned_by_digest") != ("@sha256:" in str(image.get("base_image"))):
        bad.append("base_pinned_by_digest contradicts the base image reference")
    if not str(image.get("id") or "").startswith("sha256:"):
        bad.append("no image id")
    if not isinstance(run, dict):
        if outcome != "error":
            bad.append(f"outcome {outcome!r} without a container run")
        return bad
    argv = run.get("argv") or []
    net = any(x == "--network" and argv[i + 1:i + 2] == ["none"] for i, x in enumerate(argv))
    if run.get("network") != "none" or not net:
        bad.append("the run does not show `--network none`")
    if version == 1:
        if image.get("tag") not in argv:
            bad.append("the v1 run's command does not name the image tag")
    else:
        image_ref = run.get("image_reference")
        if image_ref != image.get("id"):
            bad.append("the run does not name the exact inspected image id")
        if image_ref not in argv:
            bad.append("the run's command does not use the exact image id")
        if image.get("tag") in argv:
            bad.append("the exact-image run uses the mutable image tag")
        if run.get("scope") != scope:
            bad.append("the run scope and the receipt scope disagree")
        target = "repro-pool-full-receipt" if scope == "full" else "repro-pool-receipt"
        if run.get("make_target") != target:
            bad.append("the make target is not the target of the receipt's scope")
    program = INNER_V1 if version == 1 else INNER_PROGRAMS[scope]
    if run.get("inner_program_sha256") != _sha256(program.encode()):
        bad.append("the program run inside the container is not the one this scope holds")
    inside = run.get("in_container") or {}
    image_refused = bool(inside.get("pool_check_refused_by_image"))
    files_equal = (inside.get("commit") == commit and inside.get("tracked_status") == ""
                   and inside.get("status_exit") == "0")
    if version in (2, 3):
        files_equal = files_equal and inside.get("untracked_before") == "" \
            and inside.get("untracked_exit") == "0"
    if image_refused != (outcome == "refused_image"):
        bad.append("the in-container refusal and the outcome disagree")
    if image_refused and (inner is not None or files_equal):
        bad.append("an image refusal that carries a pool check, or whose files equal the commit")
    if outcome == "reproduced_sample" and scope != "sample":
        bad.append("a sample reproduction under a non-sample scope")
    if outcome == "reproduced_full" and scope != "full":
        bad.append("a full-pool reproduction without a full-pool run")
    if outcome in ("refused_environment", "reproduced_sample", "reproduced_full", "mismatch"):
        if not files_equal:
            bad.append("git inside the container did not find the image's files exactly equal "
                       "to the commit, and the receipt carries a pool check")
        if not isinstance(inner, dict):
            return bad + [f"outcome {outcome!r} without the inner receipt"]
        E = _env_module()
        bad += [f"inner receipt: {b}" for b in E.receipt_problems(inner)]
        if inner.get("outcome") != outcome:
            bad.append(f"the inner receipt's outcome is {inner.get('outcome')!r}")
        if inner.get("git_commit") != commit:
            bad.append("the inner receipt names another commit")
        if inner.get("git_dirty_generator"):
            bad.append("the inner receipt saw changed generator files")
        if (inner.get("runner") or {}).get("kind") != "local":
            bad.append("the inner receipt says it was hosted")
        if outcome in ("reproduced_sample", "reproduced_full"):
            obs = (inner.get("probe") or {}).get("observation") or {}
            if obs.get("source") != "pinned_install":
                bad.append("a container reproduction whose Tesseract is not the pinned install "
                           "of the image")
            if (inside.get("text_layout") or {}).get("raqm") is not True:
                bad.append("a reproduction in a container whose Pillow reports no Raqm layout")
            if inside.get("make_exit") != 0:
                bad.append("a reproduction whose pool-receipt make target did not exit 0")
    elif inner is not None:
        bad.append(f"outcome {outcome!r} carries an inner receipt")
    return bad


def repository_problems(r: dict) -> tuple[list[str], list[str]]:
    """(problems, notes): the receipt against the commit it names, when this
    clone holds that commit. A clone that lacks it gets a note, not a pass of
    this part."""
    bad, notes = [], []
    commit = str(r.get("git_commit"))
    tree = _git("rev-parse", f"{commit}^{{tree}}")
    if tree is None:
        return bad, [(f"commit {commit[:12]} is not in this clone: the tree and the hashes of "
                     "the Dockerfile and the lock were not compared")]
    if tree != r.get("git_tree"):
        bad.append("git_tree is not the tree of git_commit")
    image = r.get("image")
    if isinstance(image, dict):
        for rel_key, sha_key in (("dockerfile", "dockerfile_sha256"), ("lock", "lock_sha256")):
            data = _at_commit(commit, str(image.get(rel_key)))
            if data is None or _sha256(data) != image.get(sha_key):
                bad.append(f"{sha_key} is not the hash of {image.get(rel_key)} at the commit")
        df = _at_commit(commit, str(image.get("dockerfile")))
        if df is not None and base_image(df.decode()) != image.get("base_image"):
            bad.append("base_image is not the FROM line of the Dockerfile at the commit")
    inner = r.get("inner_receipt")
    if isinstance(inner, dict):
        E = _env_module()
        recorded = ((inner.get("probe") or {}).get("observation") or {}).get("manifest_builds")
        now = E.manifest_builds(tuple(recorded or ()) or E.SLICES)
        if recorded != now:
            bad.append(f"the receipt read manifest builds {recorded}; the tree holds {now}")
        rep = (inner.get("pool_check") or {}).get("report") or {}
        for name, sl in (rep.get("slices") or {}).items():
            m = E.POOL / name / "POOL_MANIFEST.json"
            if m.is_file() and json.loads(m.read_text()).get("design_sha256") != sl.get(
                    "design_sha256"):
                bad.append(f"{name}: the report's design is not the committed manifest's")
    head = _git("rev-parse", "HEAD")
    if head and head != commit:
        changed = _git("diff", "--name-only", commit, head, "--", *POOL_INPUT_PATHS)
        if changed:
            notes.append("the receipt is of an earlier commit and these inputs of the run "
                         "changed since: " + ", ".join(changed.splitlines()) + "; it is not "
                         "evidence for the inputs of HEAD")
        else:
            notes.append(f"the receipt is of {commit[:12]}, not of HEAD; no input of the run "
                         "(generator, designs, manifests, Dockerfile, locks, bootstrap) "
                         "changed since. It is current-input evidence for the commit it names, "
                         "not exact final-head evidence, and it never extends to a later commit")
    return bad, notes


def cmd_run(a) -> int:
    env = dict(os.environ)
    state = git_state()
    scope = "full" if a.full else "sample"
    p = preflight(env, state)
    left = None
    if p["ready"]:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        log = SCRATCH / f"run_{scope}_{state['commit'][:12]}.log"
        left = run_container(state, env, cpus=a.cpus, workers=a.workers, scope=scope,
                             image_id=p["image"]["id"], log=log)
        print(f"repro_pool_container run: container output at {log}")
    else:
        print(f"repro_pool_container run: REFUSED ({p['verdict']}): {p['note']}. "
              "No container was started and no world was regenerated.", file=sys.stderr)
    if not state["commit"]:
        return EXIT_REFUSED  # no commit, no receipt
    receipt = build_receipt(state, p, left, cpus=a.cpus, workers=a.workers, scope=scope,
                            runner=_env_module().runner(env))
    bad = receipt_problems(receipt)
    if bad:  # never write a receipt this script would itself reject
        print("repro_pool_container: receipt not written: " + "; ".join(bad), file=sys.stderr)
        return 1
    text = json.dumps(receipt, indent=1) + "\n"
    if "/home/" in text or "/Users/" in text:
        print("repro_pool_container: receipt not written: it would hold a home path",
              file=sys.stderr)
        return 1
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"repro_pool_container: {receipt['outcome']}; receipt at {out}")
    if receipt["outcome"].startswith("refused"):
        return EXIT_REFUSED
    return 0 if receipt["outcome"] in ("reproduced_sample", "reproduced_full") else 1


def check_one(path: Path) -> tuple[list[str], list[str], dict | None]:
    if not path.exists():
        return [f"no receipt at {path}: the container route has no record here"], [], None
    text = path.read_text()
    r = json.loads(text)
    bad = receipt_problems(r)
    more, notes = repository_problems(r) if not bad else ([], [])
    bad += more
    if "/home/" in text or "/Users/" in text:
        bad.append("the receipt holds a home path")
    return bad, notes, r


def tracked_receipts() -> list[Path]:
    """The committed container receipts, old and new. `container_receipt.json`
    is the D201 record; later receipts use `container_receipt_<wave>.json`."""
    d = ROOT / "results" / "repro" / "pool_env"
    return sorted(d.glob("container_receipt*.json"))


def print_check_result(path: Path, r: dict) -> None:
    pc = (r.get("inner_receipt") or {}).get("pool_check") or {}
    scope = r.get("pool_scope") or "sample"
    boundary = ("every selected world" if r["outcome"] == "reproduced_full" else
                "not the whole pool" if r["outcome"] == "reproduced_sample" else
                "no reproduction")
    runner_kind = (r.get("runner") or {}).get("kind")
    runner_note = ("it is not a hosted run" if runner_kind == "local" else
                   "the hosted runner is self-reported and is not third-party confirmation")
    print(f"repro_pool_container check: ok: {path.name} is a {runner_kind} container receipt at "
          f"{r['git_commit'][:12]}, outcome {r['outcome']}, scope {scope} "
          f"({pc.get('worlds_matching', 0)} of {pc.get('worlds_regenerated', 0)} regenerated "
          f"worlds match); {runner_note}; {boundary}")


def cmd_check(a) -> int:
    paths = [Path(a.receipt)] if a.receipt else tracked_receipts()
    if not paths:
        print("repro_pool_container check: no tracked container receipt", file=sys.stderr)
        return 1
    failed = False
    for path in paths:
        bad, notes, r = check_one(path)
        for b in bad:
            print(f"repro_pool_container check: {path.name}: {b}", file=sys.stderr)
        if bad or r is None:
            failed = True
            continue
        for n in notes:
            print(f"repro_pool_container check: {path.name}: note: {n}")
        print_check_result(path, r)
    return 1 if failed else 0


# --------------------------------------------------------- negative controls

def fake_docker(path: Path, *, server: str | None = "29.0.0", image: dict | None = None,
                calls: Path | None = None) -> Path:
    """A shell script named docker. It answers `version` (or fails when
    `server` is None) and `image inspect` (or fails when `image` is None),
    appends every call to `calls`, and fails anything else: a control that
    reaches `build`, `create` or `start` shows in the log and in the exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    log = f'echo "$@" >> "{calls}"\n' if calls else ""
    ver = f'echo "{server}"; exit 0' if server else "echo cannot connect >&2; exit 1"
    if image is None:
        ins = "echo no such image >&2; exit 1"
    else:
        blob = path.parent / f"{path.name}.inspect.json"
        blob.write_text(json.dumps(image))
        ins = f'cat "{blob}"; exit 0'
    path.write_text(f'#!/bin/sh\n{log}'
                    f'if [ "$1" = version ]; then {ver}; fi\n'
                    f'if [ "$1" = image ] && [ "$2" = inspect ]; then {ins}; fi\n'
                    "exit 97\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def control_state() -> dict:
    """A clone as the preflight reads one, invented: no git is called."""
    return {"is_clone": True, "commit": "c" * 40, "tree": "d" * 40, "tracked_changes": [],
            "alternates": [], "dockerfile_sha256": "e" * 64, "lock_sha256": "f" * 64,
            "base_image": "ubuntu:24.04@sha256:" + "0" * 64}


def control_image(state: dict, **labels: str) -> dict:
    lab = {**want_labels(state), **{f"malha.{k}": v for k, v in labels.items()}}
    return {"Id": "sha256:" + "1" * 64, "Created": "2026-01-01T00:00:00Z", "Size": 1,
            "Architecture": "amd64", "Os": "linux", "Config": {"Labels": lab}}


def control_cases(tmp: Path) -> list[tuple[str, dict[str, str], dict, str]]:
    """(name, environment, clone state, expected verdict). No real docker."""
    s = control_state()
    empty = tmp / "empty_path"
    empty.mkdir(exist_ok=True)

    def env_for(name: str, **kw) -> dict[str, str]:
        fake_docker(tmp / name / "docker", **kw)
        return {"PATH": f"{tmp / name}:/usr/bin:/bin"}

    good = env_for("good", image=control_image(s))
    return [
        ("an archive or a linked worktree, not a clone", good, {**s, "is_clone": False},
         "not_a_clone"),
        ("a clone whose HEAD gives no commit", good, {**s, "commit": None}, "no_commit"),
        ("a tracked file changed", good, {**s, "tracked_changes": [" M Makefile"]},
         "tracked_files_differ"),
        ("no docker on PATH", {"PATH": str(empty)}, s, "no_docker"),
        ("docker without a daemon", env_for("nodaemon", server=None), s, "daemon_unreachable"),
        ("a daemon without an image of this commit", env_for("noimage"), s, "no_image"),
        ("an image labelled with another commit",
         env_for("othercommit", image=control_image(s, commit="a" * 40)), s,
         "image_of_other_commit"),
        ("an image labelled with another tree",
         env_for("othertree", image=control_image(s, tree="a" * 40)), s,
         "image_of_other_commit"),
        ("an image without labels (built by hand)",
         env_for("nolabels", image={"Id": "sha256:" + "1" * 64, "Config": {"Labels": None}}), s,
         "image_of_other_commit"),
        ("an image labelled with another Dockerfile hash",
         env_for("otherdockerfile", image=control_image(s, dockerfile_sha256="a" * 64)), s,
         "image_of_other_dockerfile"),
        ("an image labelled with another lock hash",
         env_for("otherlock", image=control_image(s, lock_sha256="a" * 64)), s,
         "image_of_other_dockerfile"),
        ("an image of this commit", good, s, "ready"),
    ]


def cmd_controls(a) -> int:
    failed = 0
    with tempfile.TemporaryDirectory(prefix="repro_pool_container_controls_") as t:
        tmp = Path(t)
        for name, env, state, want in control_cases(tmp):
            got = preflight(env, state)["verdict"]
            failed += got != want
            print(f"{'ok  ' if got == want else 'FAIL'} {name}: {got}"
                  + ("" if got == want else f" (expected {want})"))
        # every refusal ends before a container: the fake docker logs its
        # calls, and none may be build, create, start, run, cp or rm
        calls = tmp / "calls.log"
        s = control_state()
        fake_docker(tmp / "logged" / "docker", calls=calls)  # a daemon, no image
        p = preflight({"PATH": f"{tmp / 'logged'}:/usr/bin:/bin"}, s)
        receipt = build_receipt(s, p, None, cpus=2, workers=2)
        seen = calls.read_text().split("\n") if calls.exists() else []
        started = [c for c in seen if c.split(" ")[0] in ("build", "create", "start", "run",
                                                          "cp", "rm")]
        ok = (p["verdict"] == "no_image" and receipt["outcome"] == "refused_host"
              and receipt["run"] is None and receipt["inner_receipt"] is None
              and not receipt_problems(receipt) and not started)
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} a refused host gives a refusal receipt and starts "
              f"nothing: outcome {receipt['outcome']}, docker calls that build or run: "
              f"{len(started)}")
        # a refusal cannot be relabelled a reproduction
        forged = {**receipt, "outcome": "reproduced_sample",
                  "reading": OUTCOMES["reproduced_sample"]}
        ok = bool(receipt_problems(forged))
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} that receipt relabelled `reproduced_sample` is "
              "rejected")

        # exact-image and scope controls on a synthetic in-memory reproduction.
        # The Tesseract is still fake; no container and no world exists here.
        E = _env_module()
        cases = E.control_cases(tmp)
        _name, env5, _want = next(c for c in cases if c[2] == "manifest_build")
        ep = E.probe(env5)
        version = ep["observation"]["version"]
        report = {"worlds_regenerated": 1, "worlds_matching": 1, "all_selected_match": True,
                  "covers_all_selected_slices_in_full": False, "mismatches": [],
                  "tesseract_version": version}
        inner = E.build_receipt(ep, ["--sample"], 0, report, {})
        inner["git_commit"], inner["git_dirty_generator"] = s["commit"], False
        inner["probe"]["observation"]["source"] = "pinned_install"
        good_env = {"PATH": f"{tmp / 'good'}:/usr/bin:/bin"}
        ready = preflight(good_env, s)
        left = {"created": True, "container_exit_code": 0, "inner_receipt": inner,
                "in_container": {"commit": s["commit"], "tracked_status": "", "status_exit": "0",
                                 "untracked_before": "", "untracked_exit": "0",
                                 "git_stderr": "", "uv": "uv 0", "os": "x",
                                 "text_layout": {"pillow": "0", "raqm": True, "fribidi": "1"},
                                 "pool_check_refused_by_image": False, "make_exit": 0}}
        good_run = build_receipt(s, ready, left, cpus=2, workers=2)
        ok = ready["ready"] and good_run["outcome"] == "reproduced_sample" \
            and not receipt_problems(good_run)
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} a v3 sample reproduction control reads clean "
              f"(image reference {good_run['run']['image_reference']})")

        def clone_receipt(x):
            return json.loads(json.dumps(x))

        mutable = clone_receipt(good_run)
        tag = mutable["image"]["tag"]
        mutable["run"]["image_reference"] = tag
        mutable["run"]["argv"] = [tag if x == mutable["image"]["id"] else x
                                  for x in mutable["run"]["argv"]]
        ok = bool(receipt_problems(mutable))
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} the same receipt using the mutable image tag is "
              "rejected")

        untracked = clone_receipt(good_run)
        untracked["run"]["in_container"]["untracked_before"] = "src/malha/added.py\n"
        ok = bool(receipt_problems(untracked))
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} a reproduction with an unignored extra source file "
              "is rejected")

        full_claim = clone_receipt(good_run)
        full_claim["outcome"] = "reproduced_full"
        full_claim["reading"] = OUTCOMES["reproduced_full"]
        full_claim["claim"] = claim_for("reproduced_full")
        ok = bool(receipt_problems(full_claim))
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} sample evidence relabelled `reproduced_full` is "
              "rejected")
        ok = INNER_FULL != INNER and "make repro-pool-full-receipt" in INNER_FULL \
            and INNER_PROGRAMS["sample"] == INNER and INNER_PROGRAMS["full"] == INNER_FULL
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} the sample and full in-container programs are "
              "distinct and name their own receipt targets")

        github = {"GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1",
                  "GITHUB_WORKFLOW": "repro-pool-container", "GITHUB_JOB": "job",
                  "GITHUB_SHA": s["commit"], "GITHUB_REF": "refs/heads/x",
                  "GITHUB_REPOSITORY": "o/r", "RUNNER_OS": "Linux", "ImageOS": "ubuntu24"}
        hosted = build_receipt(s, ready, left, cpus=2, workers=2,
                               runner={"kind": "github-actions", "github": github})
        ok = hosted["runner"]["kind"] == "github-actions" and hosted["claim"]["hosted_run"] \
            and not receipt_problems(hosted)
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} a v3 GitHub-hosted runner control reads as hosted, "
              "still not third-party or full-pool evidence")
        missing = clone_receipt(hosted)
        missing["runner"]["github"].pop("GITHUB_RUN_ID")
        ok = bool(receipt_problems(missing))
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} a hosted runner without a GitHub run id is rejected")
        relabelled = clone_receipt(hosted)
        relabelled["harness_version"] = 2
        relabelled["reading"] = OUTCOMES_V1_2[relabelled["outcome"]]
        relabelled["claim"] = claim_for(relabelled["outcome"])
        ok = bool(receipt_problems(relabelled))
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} a v2 receipt relabelled as hosted is rejected")
    print(f"repro_pool_container controls: {'ok' if not failed else f'{failed} FAILED'} "
          "(fake docker only; no image built, no container started, nothing reproduced)")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def sizing(s):
        s.add_argument("--cpus", type=int, default=2, help="CPU limit of the container")
        s.add_argument("--workers", type=int, default=2, help="workers of the pool check")

    s = sub.add_parser("plan")
    sizing(s)
    s.add_argument("--full", action="store_true", help="print the full-pool run; still a dry-run")
    s.set_defaults(fn=cmd_plan)
    s = sub.add_parser("preflight")
    s.add_argument("--for-build", action="store_true")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_preflight)
    s = sub.add_parser("build")
    s.set_defaults(fn=cmd_build)
    s = sub.add_parser("run")
    sizing(s)
    s.add_argument("--full", action="store_true",
                   help="regenerate every selected world (minutes); default is the sample")
    s.add_argument("--out", default=str(SCRATCH / "receipt.json"),
                   help="default is gitignored; committed receipts live under "
                        "results/repro/pool_env/container_receipt*.json")
    s.set_defaults(fn=cmd_run)
    s = sub.add_parser("check")
    s.add_argument("--receipt",
                   help="one receipt; default checks every tracked container_receipt*.json")
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("controls")
    s.set_defaults(fn=cmd_controls)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
