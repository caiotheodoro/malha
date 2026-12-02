"""End to end, through real processes, with no model call (docs/DECISIONS.md D091).

`scripts/v22_missing_cells_cloud.sh` is run with bash in a temporary tree that
holds the real `scripts/v22_missing_cells.py`, the real wrapper and the real
committed lane files (linked read-only), and three stand-ins:

  uv, scripts/install_tesseract5.sh   record that they were called;
  scripts/verify_pool_repro.py        makes empty world directories, exit 0;
  scripts/run_v2_ablation.py          a runner that appends rows the way the
                                      real one does and can be told to meet a
                                      closed usage window (exit 75) or to be
                                      killed in the middle of a line.

So the wrapper's six steps, the subprocess launch, the exit codes, the journal
and the resume are exercised as one program. The cell is one the lane never
started, counted from the sealed lane directory, so the test does not move
when a cell is measured later. The credential is a sentinel that must appear
nowhere."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CELL = "agent/v22/noisy_scan/agent_v2_sql+deepseek"
SENTINEL = "sentinel-not-a-key-5f1c"
SEEDS = list(range(601, 660, 2))  # shard 0/2 of 601-660

RUNNER = r'''
import importlib.util, json, os, signal, sys
from pathlib import Path
here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("mc", here / "v22_missing_cells.py")
M = importlib.util.module_from_spec(spec); sys.modules["mc"] = M; spec.loader.exec_module(M)
a = sys.argv[1:]
assert a[0] == "api", a
arg = lambda k: a[a.index(k) + 1]
assert os.environ.get("OPENCODE_API_KEY"), "runner launched without the credential"
out = Path(arg("--out")); i, n = (int(x) for x in arg("--shard").split("/"))
batch = int(arg("--max-jobs")); mode = os.environ.get("STUB_MODE", "ok")
tokens = int(os.environ.get("STUB_TOKENS", "1000"))
assert Path(arg("--pool-root"), arg("--noises")).is_dir(), "pool not on disk"
done = {r["seed"] for r in M.read_rows(out) if not M.is_error(r)}
todo = [s for s in M.shard_seeds(M.parse_seeds(arg("--seeds")), i, n) if s not in done][:batch]
out.parent.mkdir(parents=True, exist_ok=True)
with open(out.parent / "launches.log", "a") as f:
    f.write(json.dumps({"mode": mode, "batch": batch}) + "\n")
txt = out.read_text() if out.exists() else ""
with out.open("a") as f:
    if txt and not txt.endswith("\n"):
        f.write("\n")  # the real runner repairs a torn tail before appending
    for k, s in enumerate(todo):
        row = {"seed": s, "episode": 0, "family": arg("--family"), "arm": "stub",
               "prompt_tokens": tokens - 100, "completion_tokens": 100}
        if mode == "quota" and k >= 1:
            row = {"seed": s, "episode": 0, "error": "HTTP 429", "error_kind": "quota"}
        if mode == "kill" and k == 1:
            f.write(json.dumps(row)[:25]); f.flush()
            os.kill(os.getppid(), signal.SIGKILL)   # the guard dies without an end row
            os.kill(os.getpid(), signal.SIGKILL)
        f.write(json.dumps(row) + "\n")
sys.exit(75 if mode == "quota" and len(todo) > 1 else 0)
'''

# Loaded by every python the wrapper starts (PYTHONPATH). With STUB_PROBE set it
# replaces urllib's urlopen, so the real probe code of the guard runs against a
# provider answer that is fixed here and no request leaves the machine (D118).
SITE = r'''
import io, os, urllib.error, urllib.request
_mode = os.environ.get("STUB_PROBE")
if _mode:
    def _fake(req, timeout=None):
        with open(os.environ["STUB_PROBE_LOG"], "a") as f:
            f.write(req.full_url + "\n")
        if _mode == "open":
            class R:
                status = 200
                def __enter__(self): return self
                def __exit__(self, *a): return False
            return R()
        msg = ("OpenCode Go usage limit reached (weekly, resets in 5d 13h). Turn on Extra "
               "Usage at https://x/console/acct-ACCOUNTID5f1c/go.")
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {},
                                     io.BytesIO(msg.encode()))
    urllib.request.urlopen = _fake
'''
ACCOUNT = "ACCOUNTID5f1c"

VERIFY = r'''
import sys
from pathlib import Path
a = sys.argv[1:]
arg = lambda k: a[a.index(k) + 1]
(Path(arg("--pool")) / arg("--slice") / arg("--noise") / "seed601").mkdir(parents=True)
'''


@pytest.fixture
def cloud(tmp_path):
    t = tmp_path / "tree"
    (t / "scripts").mkdir(parents=True)
    for name in ("v22_missing_cells_cloud.sh", "v22_missing_cells.py", "build_v2_tables.py"):
        shutil.copy(REPO / "scripts" / name, t / "scripts" / name)
    (t / "scripts/run_v2_ablation.py").write_text(RUNNER)
    (t / "scripts/verify_pool_repro.py").write_text(VERIFY)
    (t / "scripts/install_tesseract5.sh").write_text(
        '#!/usr/bin/env bash\necho "tess $*" >> "$(dirname "$0")/../calls.log"\n'
        '[ "${1:-}" = "--print" ] && echo /nonexistent/tesseract\nexit 0\n')
    (t / "site").mkdir()
    (t / "site/sitecustomize.py").write_text(SITE)
    (t / "bin").mkdir()
    (t / "bin/uv").write_text('#!/usr/bin/env bash\necho "uv $*" >> "$(dirname "$0")/../calls.log"\n')
    (t / ".venv/bin").mkdir(parents=True)
    (t / ".venv/bin/python").write_text(f'#!/usr/bin/env bash\nexec "{sys.executable}" "$@"\n')
    for f in (t / "bin/uv", t / ".venv/bin/python"):
        f.chmod(0o755)
    # the committed lane files and inventory, read-only inputs of the count
    (t / "results/v22/merged").mkdir(parents=True)
    (t / "results/v22/pool/confirmatory").mkdir(parents=True)
    (t / "docs").mkdir()
    for d in ("glm_agent_shards", "frontier_shards", "vlm_ocr_shards", "merged/SCAN_INVENTORY.json"):
        (t / "results/v22" / d).symlink_to(REPO / "results/v22" / d)

    def run(*extra, mode="ok", tokens=1000, key=SENTINEL, probe=None):
        env = {k: v for k, v in os.environ.items()
               if k not in ("OPENCODE_API_KEY", "MALHA_TESSERACT_CMD", "STUB_PROBE")}
        env.update(PATH=f"{t / 'bin'}:{env['PATH']}", STUB_MODE=mode, STUB_TOKENS=str(tokens))
        if key:
            env["OPENCODE_API_KEY"] = key
        if probe:  # the wrapper's own probe step and the run's probe, against a fixed answer
            env.update(STUB_PROBE=probe, STUB_PROBE_LOG=str(t / "probes.log"),
                       PYTHONPATH=str(t / "site"))
        return subprocess.run(
            ["bash", str(t / "scripts/v22_missing_cells_cloud.sh"), "--cells", CELL,
             *([] if probe else ["--no-probe"]), *extra], env=env, capture_output=True,
            text=True, check=False, cwd=tmp_path)
    return t, run


def _rows(t: Path) -> list[dict]:
    p = (t / "results/v22/missing_cells/measured/frontier_shards/v22/noisy_scan"
         / "agent_v2_sql+deepseek/shard-00-of-02.jsonl")
    out = []
    for line in p.read_text().splitlines() if p.exists() else []:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def _journal(t: Path) -> list[dict]:
    p = t / "results/v22/missing_cells/run_journal.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def _no_secret(t: Path, *results) -> None:
    for r in results:
        assert SENTINEL not in r.stdout and SENTINEL not in r.stderr
    for f in t.rglob("*"):
        if f.is_file() and not f.is_symlink() and "frontier_shards" not in f.parts[-6:-1]:
            assert SENTINEL.encode() not in f.read_bytes(), f


def test_wrapper_runs_all_six_steps_and_completes_the_cell(cloud):
    t, run = cloud
    r = run("--max-tokens", "40000000", "--canary")
    assert r.returncode == 0, r.stdout + r.stderr
    steps = [ln.split("  ", 1)[1] for ln in r.stdout.splitlines() if ln.startswith("#####")]
    assert [s.split(" ")[0] for s in steps] == ["2/6", "3/6", "4/6", "5/6", "6/6"]
    calls = (t / "calls.log").read_text().splitlines()
    assert calls[0] == "uv sync --locked --extra dev --extra api"
    assert calls[1:] == ["tess ", "tess --print"]
    pool = t / "results/v22/pool/confirmatory/noisy_scan"
    assert pool.is_symlink() and "every regenerated world matches" in r.stdout
    assert "DRY-RUN" in r.stdout and "admit 30 of 30 episodes" in r.stdout
    rows = _rows(t)
    assert sorted(x["seed"] for x in rows) == SEEDS and not any("error" in x for x in rows)
    j = _journal(t)
    assert j[0]["event"] == "start" and j[0]["canary"] is True and j[0]["max_tokens"] == 40000000
    assert j[-1]["event"] == "end" and j[-1]["exit"] == 0 and j[-1]["open_after"] == {CELL: 0}
    assert j[-1]["overshoot_tokens"] == 0 and j[-1]["spent_tokens"] == 30 * 1000
    assert [b["batch"] for b in j if "batch" in b][:2] == [1, 4]
    plan = json.loads((t / "results/v22/missing_cells/PLAN.json").read_text())
    cell = next(c for c in plan["cells"] if c["id"] == CELL)
    assert cell["complete"] and cell["missing"] == 0
    assert (t / "docs/V22_MISSING_CELLS.md").exists()
    assert "every chosen cell is complete" in r.stdout
    _no_secret(t, r)
    # nothing was written into the sealed lane directory through the link
    assert subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--",
                           "results/v22/frontier_shards", "results/v22/glm_agent_shards",
                           "results/v22/vlm_ocr_shards"], capture_output=True, text=True,
                          check=False).stdout == ""


def test_closed_window_is_exit_75_and_the_same_command_resumes(cloud):
    t, run = cloud
    r1 = run("--max-tokens", "40000000", mode="quota")
    assert r1.returncode == 75 and "provider usage window closed (exit 75)" in r1.stdout
    rows = _rows(t)
    assert [x["seed"] for x in rows if "error" not in x] == [601]
    assert {x["error_kind"] for x in rows if "error" in x} == {"quota"}
    j = _journal(t)
    assert j[-1]["event"] == "end" and j[-1]["exit"] == 75 and j[-1]["outcomes"] == {CELL: "quota"}
    assert len([b for b in j if "batch" in b]) == 1  # no second launch inside a closed window
    assert j[-1]["open_after"] == {CELL: 29}
    r2 = run("--max-tokens", "40000000")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    ok = [x["seed"] for x in _rows(t) if "error" not in x]
    assert sorted(ok) == SEEDS and len(ok) == len(set(ok))
    assert (t / "calls.log").read_text().count("uv sync") == 2
    assert r2.stdout.count("linked") == 0  # the pool was already on disk: not rebuilt
    _no_secret(t, r1, r2)


def test_token_cap_is_exit_5_with_spend_under_the_cap_then_resumes(cloud):
    t, run = cloud
    # every stub episode costs the reference maximum, so a cap of three
    # reference batches admits exactly three launches
    plan = subprocess.run(
        [sys.executable, str(t / "scripts/v22_missing_cells.py"), "run", "--dry-run",
         "--cells", CELL, "--max-tokens", "1"], capture_output=True, text=True, check=False)
    assert "admit 0 of 30" in plan.stdout and not _journal(t)
    import importlib.util
    s = importlib.util.spec_from_file_location("_mc_e2e", t / "scripts/v22_missing_cells.py")
    m = importlib.util.module_from_spec(s)
    sys.modules["_mc_e2e"] = m
    s.loader.exec_module(m)
    ref_max = next(c for c in m.plan_cells({CELL}))["reference"]["tokens_per_episode"]["max"]
    cap = int(ref_max * 4 * 3 + 1)
    r = run("--max-tokens", str(cap), tokens=int(ref_max))
    assert r.returncode == 5 and "budget reached (exit 5)" in r.stdout
    j = _journal(t)
    assert len([b for b in j if "batch" in b]) == 3 and len(_rows(t)) == 12
    assert j[-1]["spent_tokens"] <= cap and j[-1]["overshoot_tokens"] == 0
    assert j[-1]["open_after"] == {CELL: 18}
    r2 = run("--max-tokens", "40000000")
    assert r2.returncode == 0 and sorted(x["seed"] for x in _rows(t)) == SEEDS
    _no_secret(t, r, r2)


def test_stop_file_is_exit_6_with_an_end_row_then_the_same_command_resumes(cloud):
    """D104: the stop the D091 runs lacked. The wrapper still recounts."""
    t, run = cloud
    stop = t / "results/generated/missing_cells.STOP"
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    r1 = run("--max-tokens", "40000000")
    assert r1.returncode == 6 and "stopped between launches (exit 6" in r1.stdout
    j = _journal(t)
    assert j[-1]["event"] == "end" and j[-1]["exit"] == 6
    assert j[-1]["outcomes"] == {CELL: "stop_file"} and not _rows(t)
    assert stop.exists()
    stop.unlink()
    r2 = run("--max-tokens", "40000000")
    assert r2.returncode == 0 and sorted(x["seed"] for x in _rows(t)) == SEEDS
    _no_secret(t, r1, r2)


def test_guard_killed_mid_line_leaves_a_run_without_end_and_resumes(cloud):
    t, run = cloud
    r1 = run("--max-tokens", "40000000", mode="kill")
    assert r1.returncode not in (0, 5, 75)
    j = _journal(t)
    assert j[0]["event"] == "start" and not any(x.get("event") == "end" for x in j)
    assert [x["seed"] for x in _rows(t)] == [601]  # one whole row and a torn line
    chk = subprocess.run([sys.executable, str(t / "scripts/v22_missing_cells.py"), "journal",
                          "--check"], capture_output=True, text=True, check=False)
    assert chk.returncode == 1 and "unfinished" in chk.stderr
    r2 = run("--max-tokens", "40000000")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    ok = [x["seed"] for x in _rows(t)]
    assert sorted(ok) == SEEDS and len(ok) == len(set(ok))
    runs = json.loads(subprocess.run(
        [sys.executable, str(t / "scripts/v22_missing_cells.py"), "journal"],
        capture_output=True, text=True, check=False).stdout)
    assert [x["finished"] for x in runs] == [False, True]
    _no_secret(t, r1, r2)


def test_closed_window_is_met_before_any_pool_is_built_and_costs_one_request(cloud):
    """D118: the wrapper asks the provider before `prepare`. Inside a closed
    window it regenerates no pool, launches nothing, journals what the provider
    said (not the body) and recounts; the same command then runs to the end."""
    t, run = cloud
    r1 = run("--max-tokens", "40000000", probe="weekly")
    assert r1.returncode == 75, r1.stdout + r1.stderr
    steps = [ln.split("  ", 1)[1].split(" ")[0] for ln in r1.stdout.splitlines()
             if ln.startswith("#####")]
    assert steps == ["2/6", "2b/6"]
    assert "no pool built, nothing launched" in r1.stdout
    assert not (t / "results/v22/pool/confirmatory/noisy_scan").exists() and not _rows(t)
    assert len((t / "probes.log").read_text().splitlines()) == 1  # one request, not retried
    j = _journal(t)
    assert len(j) == 1 and j[0]["event"] == "window_probe" and j[0]["probe_http"] == 429
    assert j[0]["probe_kind"] == "usage_window" and j[0]["cells"] == [CELL]
    assert j[0]["probe_reset_hint"] == {"window": "weekly", "resets_in": "5d 13h",
                                        "resets_in_s": 5 * 86400 + 13 * 3600,
                                        "resolution_s": 3600}
    plan = json.loads((t / "results/v22/missing_cells/PLAN.json").read_text())
    w = plan["provider_window_state"]
    assert w["state"] == "closed_as_of_last_statement"
    assert w["last_statement"]["source"] == "results/v22/missing_cells/run_journal.jsonl"
    assert "What the provider last said" in (t / "docs/V22_MISSING_CELLS.md").read_text()
    chk = subprocess.run([sys.executable, str(t / "scripts/v22_missing_cells.py"), "journal",
                          "--check"], capture_output=True, text=True, check=False)
    assert chk.returncode == 0  # a probe is not an unfinished run
    for f in t.rglob("*"):
        if f.is_file() and not f.is_symlink() and "site" not in f.relative_to(t).parts[:1]:
            assert ACCOUNT.encode() not in f.read_bytes(), f
    assert ACCOUNT not in r1.stdout + r1.stderr
    # journal timestamps have a resolution of one second and the state compares them
    # strictly; on a fast machine both runs fell in one second and the answered probe
    # read as not later than the refusal (hosted run on a wave-7 lane head). Wait out
    # the second; no assertion is changed.
    time.sleep(1.1)
    r2 = run("--max-tokens", "40000000", probe="open")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    steps = [ln.split("  ", 1)[1].split(" ")[0] for ln in r2.stdout.splitlines()
             if ln.startswith("#####")]
    assert steps == ["2/6", "2b/6", "3/6", "4/6", "5/6", "6/6"]
    assert sorted(x["seed"] for x in _rows(t)) == SEEDS
    j = _journal(t)
    assert [x.get("probe_kind") for x in j if "probe_http" in x] == ["usage_window", "ok", "ok"]
    plan = json.loads((t / "results/v22/missing_cells/PLAN.json").read_text())
    assert plan["provider_window_state"]["state"] == "succeeded_after_last_statement"
    _no_secret(t, r1, r2)


def test_no_credential_means_no_install_no_pool_no_row(cloud):
    t, run = cloud
    r = run("--max-tokens", "40000000", key=None)
    assert r.returncode == 2 and r.stdout == ""
    assert not (t / "calls.log").exists() and not _journal(t) and not _rows(t)
    assert not (t / "results/v22/pool/confirmatory/noisy_scan").exists()


def test_wait_bound_makes_the_wrapper_send_no_request_inside_a_stated_closed_window(
        cloud, monkeypatch):
    """D128: with WINDOW_WAIT_MAX_MIN the wrapper reads the provider's last
    journalled statement first. While it says the window stays closed for
    longer than the bound, the second attempt sends no request at all, builds
    no pool and adds no journal row, even though the provider would answer."""
    t, run = cloud
    r1 = run("--max-tokens", "40000000", probe="weekly")
    assert r1.returncode == 75
    assert len((t / "probes.log").read_text().splitlines()) == 1
    monkeypatch.setenv("WINDOW_WAIT_MAX_MIN", "1")
    r2 = run("--max-tokens", "40000000", probe="open")
    assert r2.returncode == 75, r2.stdout + r2.stderr
    assert '"asked": false' in r2.stdout and "no pool built, nothing launched" in r2.stdout
    assert len((t / "probes.log").read_text().splitlines()) == 1  # still the one request
    assert len(_journal(t)) == 1 and not _rows(t)
    assert not (t / "results/v22/pool/confirmatory/noisy_scan").exists()
    monkeypatch.delenv("WINDOW_WAIT_MAX_MIN")
    # the same one-second resolution as in the test above: since D138 a real run reads
    # the journalled statement first, and a probe answered in the second of the refusal
    # does not read as later than it (the fresh-clone run of the wave-8 closing order
    # failed here once). Wait out the second; no assertion is changed (D142).
    time.sleep(1.1)
    r3 = run("--max-tokens", "40000000", probe="open")  # without the bound it asks, as before
    assert r3.returncode == 0, r3.stdout + r3.stderr
    assert sorted(x["seed"] for x in _rows(t)) == SEEDS
    _no_secret(t, r1, r2, r3)
