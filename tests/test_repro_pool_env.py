"""The Tesseract probe of the pool check, its refusal and its receipts (D193).

Everything here is offline and needs no real Tesseract: the binaries are shell
scripts written into tmp_path. One test regenerates one noisy world through a
binary that lies about its build; every other test regenerates nothing."""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "repro_pool_env.py"


def _load():
    spec = importlib.util.spec_from_file_location("repro_pool_env_t", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


E = _load()


def _env(extra: dict[str, str]) -> dict[str, str]:
    """The caller's environment without its Tesseract and without GitHub's
    variables, so the tests read the same on a laptop and on a hosted runner."""
    env = {k: v for k, v in os.environ.items()
           if k != E.TESSERACT_ENV and not k.startswith("GITHUB_")}
    env.update(extra)
    return env


def _cases(tmp_path):
    return E.control_cases(tmp_path)


# ------------------------------------------------------------------ the probe

def test_every_refusal_and_every_pass_has_a_control(tmp_path):
    cases = _cases(tmp_path)
    seen = {want for _n, _e, want in cases}
    assert seen == set(E.VERDICTS) - {"not_needed"}
    for name, env, want in cases:
        p = E.probe(env)
        assert p["verdict"] == want, name
        assert p["can_run"] is (want not in E.REFUSALS), name


def test_the_probe_resolves_the_binary_as_the_generator_does(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "src"))
    from malha.ocr import tesseract as gen
    for _name, env, _want in _cases(tmp_path):
        monkeypatch.delenv(E.TESSERACT_ENV, raising=False)
        monkeypatch.setenv("PATH", env["PATH"])
        if E.TESSERACT_ENV in env:
            monkeypatch.setenv(E.TESSERACT_ENV, env[E.TESSERACT_ENV])
        cmd, _source = E.resolve(env)
        assert cmd == gen.tesseract_cmd()
        banner = E.observe(env)["version"]
        assert banner == gen.binary_version()


def test_the_variable_wins_over_path_and_a_dead_variable_is_not_rescued_by_path(tmp_path):
    cases = {n: e for n, e, _w in _cases(tmp_path)}
    four = cases["the 4.1.1 of Ubuntu 22.04, on PATH"]
    exact = cases["a binary that says it is the manifest build, with por"]
    both = {"PATH": four["PATH"], E.TESSERACT_ENV: exact[E.TESSERACT_ENV]}
    assert E.probe(both)["verdict"] == "manifest_build"
    dead = {"PATH": four["PATH"], E.TESSERACT_ENV: str(tmp_path / "gone")}
    p = E.probe(dead)
    assert p["verdict"] == "env_points_nowhere" and p["observation"]["binary"] is None


def test_clean_worlds_need_no_tesseract(tmp_path):
    _name, env, _ = _cases(tmp_path)[0]
    p = E.probe(env, noises=("clean",))
    assert p["verdict"] == "not_needed" and p["can_run"]
    assert E.probe(env, noises=("clean", "mild_scan"))["verdict"] == "no_binary"


def test_the_manifest_build_is_read_from_the_manifests_and_agrees_with_the_lock():
    builds = E.manifest_builds()
    assert set(builds) == set(E.SLICES)
    for name, b in builds.items():
        m = json.loads((ROOT / "results/v22/pool" / name / "POOL_MANIFEST.json").read_text())
        assert b == m["tesseract_versions"] and b
        assert E.lock_pin() in b


def test_a_pinned_install_left_unselected_is_named_in_the_hint(tmp_path, monkeypatch):
    clone = tmp_path / "clone"
    (clone / ".tools/tesseract5/bin").mkdir(parents=True)
    E.fake_tesseract(clone / E.PINNED_REL, "tesseract 5.5.5", ("por",))
    monkeypatch.setattr(E, "ROOT", clone)
    _name, env, _ = _cases(tmp_path)[3]  # 4.1.1 on PATH, variable unset
    p = E.probe(env)
    assert p["verdict"] == "not_5x" and p["observation"]["pinned_install_present"]
    assert "was not selected" in p["note"] and "--print" in p["note"]
    chosen = E.probe({"PATH": env["PATH"], E.TESSERACT_ENV: str(clone / E.PINNED_REL)})
    assert chosen["observation"]["source"] == "pinned_install"
    assert chosen["observation"]["binary"] == f"<clone>/{E.PINNED_REL}"


# ------------------------------------------------- the pool check under each

def _verify(args, env, tmp_path):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_pool_repro.py"), *args],
                          capture_output=True, text=True, check=False, cwd=ROOT,
                          env={**env, "HOME": str(tmp_path)})


@pytest.mark.parametrize("index", range(6))
def test_the_pool_check_refuses_with_exit_3_and_writes_nothing(tmp_path, index):
    name, env, want = _cases(tmp_path)[index]
    assert want in E.REFUSALS
    pool, out = tmp_path / "pool", tmp_path / "report.json"
    r = _verify(["--sample", "--pool", str(pool), "--out", str(out)], env, tmp_path)
    assert r.returncode == E.EXIT_REFUSED, name + r.stderr
    assert f"REFUSED ({want})" in r.stderr and "No world was regenerated" in r.stderr
    assert "Tesseract 5.x" in r.stderr
    assert not pool.exists() and not out.exists()
    assert "ok" not in r.stdout and "match" not in r.stdout


def test_a_binary_that_lies_about_its_build_passes_the_probe_and_fails_the_hashes(tmp_path):
    """The limit of the probe, shown: the banner is what the binary says. The
    comparison is what catches it, as a mismatch (exit 1), not as a refusal."""
    liar = E.fake_tesseract(tmp_path / "liar", "tesseract 5.5.5", ("por",), tsv=True)
    env = _env({E.TESSERACT_ENV: str(liar)})
    assert E.probe(env)["verdict"] == "manifest_build"
    out = tmp_path / "report.json"
    r = _verify(["--slice", "confirmatory", "--noise", "noisy_scan", "--seeds", "601-601",
                 "--workers", "1", "--pool", str(tmp_path / "pool"), "--out", str(out)],
                env, tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    rep = json.loads(out.read_text())
    assert rep["worlds_regenerated"] == 1 and rep["worlds_matching"] == 0
    assert rep["tesseract_probe_verdict"] == "manifest_build"
    assert rep["tesseract_source"] == "caller_env"
    assert "MISMATCH confirmatory noisy_scan/seed601" in r.stderr
    p = E.probe(env, noises=("noisy_scan",), slices=("confirmatory",))
    receipt = E.build_receipt(p, [], 1, rep, env)
    assert receipt["outcome"] == "mismatch" and not E.receipt_problems(receipt)


# ----------------------------------------------------------------- receipts

def _report(n=18, m=18, full=False, version="5.5.5"):
    return {"worlds_regenerated": n, "worlds_matching": m, "all_selected_match": n == m,
            "covers_all_selected_slices_in_full": full, "mismatches": [] if n == m else [{}],
            "tesseract_version": version}


def _refused(tmp_path):
    _n, env, _w = _cases(tmp_path)[3]
    return E.build_receipt(E.probe(env), ["--sample"], None, None, _env({}))


def _reproduced(tmp_path, full=False, env=None):
    _n, tess, _w = _cases(tmp_path)[7]
    return E.build_receipt(E.probe(tess), ["--sample"], 0,
                           _report(270 if full else 18, 270 if full else 18, full),
                           _env({}) if env is None else env)


def test_a_refusal_receipt_says_nothing_was_regenerated(tmp_path):
    r = _refused(tmp_path)
    assert r["outcome"] == "refused_environment" and not E.receipt_problems(r)
    assert r["pool_check"] == {"called": False, "arguments": ["--sample"], "exit_code": None,
                               "worlds_regenerated": 0, "worlds_matching": 0, "report": None}
    assert "not a reproduction" in r["reading"] and r["runner"] == {"kind": "local",
                                                                    "github": None}


def test_sample_full_and_mismatch_are_three_outcomes(tmp_path):
    assert _reproduced(tmp_path)["outcome"] == "reproduced_sample"
    assert _reproduced(tmp_path, full=True)["outcome"] == "reproduced_full"
    _n, tess, _w = _cases(tmp_path)[7]
    bad = E.build_receipt(E.probe(tess), [], 1, _report(18, 17), _env({}))
    assert bad["outcome"] == "mismatch" and not E.receipt_problems(bad)
    lost = E.build_receipt(E.probe(tess), [], 1, None, _env({}))
    assert lost["outcome"] == "error"


def test_hosted_and_local_receipts_differ_and_neither_can_sit_in_the_other_s_place(tmp_path):
    hosted_env = _env({"GITHUB_ACTIONS": "true", "GITHUB_RUN_ID": "1", "GITHUB_SHA": "a" * 40,
                       "RUNNER_OS": "Linux"})
    hosted = _reproduced(tmp_path, env=hosted_env)
    local = _reproduced(tmp_path)
    assert hosted["runner"]["kind"] == "github-actions"
    assert hosted["runner"]["github"]["GITHUB_RUN_ID"] == "1"
    assert local["runner"] == {"kind": "local", "github": None}
    assert not E.receipt_problems(hosted) and not E.receipt_problems(local, slot="local")
    assert any("says it was hosted" in b for b in E.receipt_problems(hosted, slot="local"))
    relabelled = copy.deepcopy(local)
    relabelled["runner"]["kind"] = "github-actions"
    assert any("without a run id" in b for b in E.receipt_problems(relabelled))
    half = copy.deepcopy(hosted)
    half["runner"]["kind"] = "local"
    assert any("GitHub block" in b for b in E.receipt_problems(half))


TAMPERINGS = [
    ("a refusal presented as a reproduction",
     lambda r: r.update(outcome="reproduced_sample", reading=E.OUTCOMES["reproduced_sample"])),
    ("a refusal with worlds", lambda r: r["pool_check"].update(worlds_regenerated=18,
                                                               worlds_matching=18)),
    ("a refusal with a report", lambda r: r["pool_check"].update(report=_report())),
    ("a refusal whose verdict was rewritten",
     lambda r: r["probe"].update(verdict="manifest_build", can_run=True)),
    ("a refusal whose version was rewritten and the verdict left",
     lambda r: r["probe"]["observation"].update(version="5.5.5")),
    ("the reading of another outcome", lambda r: r.update(reading=E.OUTCOMES["reproduced_full"])),
    ("an outcome that does not exist", lambda r: r.update(outcome="reproduced")),
    ("no commit", lambda r: r.update(git_commit="")),
]


@pytest.mark.parametrize("name,change", TAMPERINGS, ids=[n for n, _ in TAMPERINGS])
def test_a_tampered_refusal_is_rejected(tmp_path, name, change):
    r = _refused(tmp_path)
    change(r)
    assert E.receipt_problems(r), name


def test_a_tampered_reproduction_is_rejected(tmp_path):
    for change in (
        lambda r: r.update(outcome="reproduced_full", reading=E.OUTCOMES["reproduced_full"]),
        lambda r: r["pool_check"]["report"].update(worlds_matching=17),
        lambda r: r["pool_check"].update(worlds_regenerated=270, worlds_matching=270),
        lambda r: r["pool_check"].update(exit_code=1),
        lambda r: r["pool_check"]["report"].update(tesseract_version="5.3.0"),
        lambda r: r["pool_check"].update(report=None),
    ):
        r = _reproduced(tmp_path)
        assert not E.receipt_problems(r)
        change(r)
        assert E.receipt_problems(r)


# ----------------------------------------------------- the commands, end to end

def _cli(args, env, tmp_path):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          check=False, cwd=ROOT, env={**env, "HOME": str(tmp_path)})


def test_run_under_a_refused_binary_writes_a_refusal_receipt_and_exits_3(tmp_path):
    _n, env, _w = _cases(tmp_path)[3]
    out, pool = tmp_path / "receipt.json", tmp_path / "pool"
    r = _cli(["run", "--sample", "--pool", str(pool), "--out", str(out)], env, tmp_path)
    assert r.returncode == E.EXIT_REFUSED and "REFUSED (not_5x)" in r.stderr
    receipt = json.loads(out.read_text())
    assert receipt["outcome"] == "refused_environment" and not pool.exists()
    assert receipt["probe"]["observation"]["version"] == "4.1.1"
    c = _cli(["check", "--receipt", str(out)], env, tmp_path)
    assert c.returncode == 0 and "0 worlds regenerated" in c.stdout
    receipt["outcome"], receipt["reading"] = "reproduced_sample", E.OUTCOMES["reproduced_sample"]
    out.write_text(json.dumps(receipt))
    c = _cli(["check", "--receipt", str(out)], env, tmp_path)
    assert c.returncode == 1 and "the probe refused" in c.stderr


def test_probe_command_exit_codes(tmp_path):
    cases = _cases(tmp_path)
    assert _cli(["probe"], cases[3][1], tmp_path).returncode == E.EXIT_REFUSED
    assert _cli(["probe", "--noise", "clean"], cases[0][1], tmp_path).returncode == 0
    ok = _cli(["probe", "--json"], cases[7][1], tmp_path)
    assert ok.returncode == 0 and json.loads(ok.stdout)["verdict"] == "manifest_build"


def test_controls_command_passes_on_any_machine(tmp_path):
    r = _cli(["controls"], _env({}), tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "nothing reproduced" in r.stdout


# ------------------------------------------------------- the tracked records

def test_the_tracked_local_receipt_is_a_refusal_and_reads_as_one():
    r = json.loads(E.LOCAL_RECEIPT.read_text())
    assert not E.receipt_problems(r, slot="local")
    assert r["outcome"] == "refused_environment" and r["runner"]["kind"] == "local"
    assert r["pool_check"]["worlds_regenerated"] == 0 and r["pool_check"]["report"] is None
    assert r["probe"]["observation"]["manifest_builds"] == E.manifest_builds()
    text = E.LOCAL_RECEIPT.read_text()
    assert "/home/" not in text and "/Users/" not in text
    c = subprocess.run([sys.executable, str(SCRIPT), "check"], capture_output=True, text=True,
                       check=False, cwd=ROOT)
    assert c.returncode == 0, c.stderr


def test_status_labels_each_tracked_record_hosted_or_local():
    rows = {r["file"]: r for r in E.status_rows()}
    for rel, row in rows.items():
        if rel.startswith("results/ci/"):
            src = json.loads((ROOT / rel).read_text())
            assert row["runner"] == src["runner"] and row["commit"] == src["commit"]
            assert row["scope"] == "sample"
    assert rows["results/repro/pool_env/local_receipt.json"]["runner"] == "local"
    assert rows["results/repro/pool_env/local_receipt.json"]["scope"] == "none"
    assert rows["results/repro/pool_env/local_receipt.json"][
        "counts_as_full_pool_reproduction"] is False
    assert rows["results/repro/pool_env/container_receipt.json"][
        "counts_as_full_pool_reproduction"] is False
    assert rows["results/repro/pool_repro_report.json"]["runner"].startswith("not recorded")
    assert rows["results/repro/pool_repro_report.json"][
        "counts_as_full_pool_reproduction"] is True


def test_runbook_makefile_and_container_file_agree_with_the_script():
    mk = (ROOT / "Makefile").read_text()
    for target in ("repro-pool-probe", "repro-pool-receipt", "repro-pool-full-receipt",
                   "repro-pool-env-check", "repro-pool-controls", "repro-pool-status"):
        assert re.search(rf"^\.PHONY:.*(?:\\\n.*)*\b{target}\b", mk, re.MULTILINE), target
        assert re.search(rf"^{target}:", mk, re.MULTILINE), target
    book = (ROOT / "docs" / "REPRO_POOL_RUNBOOK.md").read_text()
    for verdict in E.VERDICTS:
        assert f"`{verdict}`" in book, verdict
    for outcome in E.OUTCOMES:
        assert f"`{outcome}`" in book, outcome
    # what was built from the container file is read from its receipt (D201),
    # not typed into the runbook
    assert "results/repro/pool_env/container_receipt.json" in book
    docker = (ROOT / "tools" / "repro-pool.Dockerfile").read_text()
    assert "scripts/bootstrap.sh --with-tesseract" in docker
    # the container takes Tesseract from the pinned lock, never from apt
    assert not re.search(r"apt-get install[^\n]*tesseract", docker)
