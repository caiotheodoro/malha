"""D177: the blind adjudication walked forward and taken back on placeholder codes, the
reveal, and what the sample and the sheet can separate. Offline; placeholder codes in
temporary directories only."""
from __future__ import annotations

import importlib.util
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load("fp_adjudication_rehearsal")
D = _load("fp_adjudication_design")
P = _load("fp_protocol")
E = _load("fp_execution")
C = _load("check_v22_fp_verdicts")


@pytest.fixture(scope="module")
def built():
    return H.files()


@pytest.fixture(scope="module")
def lim():
    return json.loads((REPO / H.LIMITS).read_text())


def test_committed_files_are_what_the_script_writes(built):
    files, rec = built
    assert rec["ok"]
    for rel, text in files.items():
        assert (REPO / rel).read_text() == text, rel
    assert H.leaks(files) == []
    assert os.access(REPO / H.STEPS_SH, os.X_OK)


def test_every_group_of_the_rehearsal_is_there_and_holds(built):
    _files, rec = built
    assert [f["id"] for f in rec["forward"]] == [w[0] for w in H.WALK]
    assert all(not f["removes"] for f in rec["forward"])
    for g in ("one_step_undone_in_the_closed_review",
              "whole_review_returned_to_before_a_step"):
        assert len(rec[g]) == len(H.WALK) and all(x["ok"] for x in rec[g])
    assert all(x["seen_by"] for x in rec["one_step_undone_in_the_closed_review"])
    groups = {x["group"] for x in rec["rows"]}
    assert groups == {"forward", "reversal", "reversal_refused", "reversal_altered", "reveal",
                      "open_item", "single_rater", "repository"}
    assert all(x["ok"] for x in rec["rows"])
    assert {x["expected_check"] for x in rec["rows"] if x["group"] == "reversal_refused"} == {
        "X01", "X02", "X03", "X04", "X05", "X06", "X07", "X08", "A04"}
    assert all(x["ok"] for x in rec["commands"])
    assert {x["exit"] for x in rec["commands"]} == {0, 1, 2}


def test_the_record_and_the_pages_hold_no_verdict(built):
    files, rec = built
    assert rec["holds_a_code_or_an_item"] is False
    assert all(i.startswith(C.REHEARSAL_PREFIXES) for i in rec["placeholder_ids"])
    assert rec["protocol_sha256"] == P.protocol_sha256()
    for text in files.values():
        assert not any(c in text for c in C.CODES)
    assert E._repo_listing() == sorted(
        p.relative_to(E.FP).as_posix() for d in ("verdicts", "reconciliation", "blinding")
        for p in (E.FP / d).rglob("*") if p.is_file())
    assert P.verify()["state"] == "not_started"


def test_verify_offline_and_what_it_refuses(tmp_path, monkeypatch):
    assert H.verify_offline() == []
    rec = json.loads((REPO / H.RECORD).read_text())
    lim = json.loads((REPO / H.LIMITS).read_text())
    for edit, word in (
            (lambda r, l: r["rows"][0].update(ok=False), "does not hold"),
            (lambda r, l: r.update(protocol_sha256="0" * 64), "another protocol"),
            (lambda r, l: r["commands"].pop(), "commands"),
            (lambda r, l: l["reveal"].update(alpha=0.5), "limits")):
        r, l = json.loads(json.dumps(rec)), json.loads(json.dumps(lim))
        edit(r, l)
        (tmp_path / "r.json").write_text(H._dump(r))
        (tmp_path / "l.json").write_text(H._dump(l))
        real = Path.read_text

        def fake(self, *a, _real=real, **k):
            if self == REPO / H.RECORD:
                return _real(tmp_path / "r.json")
            if self == REPO / H.LIMITS:
                return _real(tmp_path / "l.json")
            return _real(self, *a, **k)

        monkeypatch.setattr(Path, "read_text", fake)
        errs = H.verify_offline()
        monkeypatch.undo()
        assert any(word in e for e in errs), (word, errs)


def test_scratch_steps_refuse_the_repository(tmp_path):
    with pytest.raises(SystemExit):
        H.scratch(REPO / "results" / "generated" / "x")
    with pytest.raises(SystemExit):
        H.do(E.FP, "lock")
    with pytest.raises(SystemExit):
        H.main(["fill", "--out", str(tmp_path / "f.csv")])      # no --root: no such command
    with pytest.raises(SystemExit):
        H.main(["revert", "--a", "x", "--b", "y", "--adjudicator", "gpt_4", "--reason",
                H.REASONS[0]])


def test_revert_and_reveal_on_the_repository_find_no_review():
    v, g, rc = C.VERDICTS, _load("fp_review").GUESS_DIR, _load("fp_review").RECON_DIR
    rep = H.revert(v, g, rc, "p1", "p2", "p3", H.REASONS[0], "2026-12-03", False, "p3",
                   D.ADJ_LABEL)
    assert not rep["ok"] and not rep["written"]
    out = H.reveal(rc, "p1", "p2", "p3", D.ADJ_LABEL)
    assert not out["ok"] and out["refused"][0].startswith("L01") and "n" not in out


def test_exact_bounds_hold_the_count_at_their_level():
    for Nh, n in ((28, 10), (103, 31), (12, 10), (19, 10)):
        alpha = 0.05 / 3
        b = H.exact_bounds(Nh, n, alpha)
        assert all(lo <= hi for lo, hi in b)
        for K in range(Nh + 1):
            pm = D._hyper(Nh, K, n)
            assert sum(p for k, p in enumerate(pm) if b[k][0] <= K <= b[k][1]) >= 1 - alpha - 1e-9
    assert H.exact_bounds(7, 7, 0.01) == [(k, k) for k in range(8)]


def test_allocation_is_the_extreme_of_the_exact_variance():
    strata = [{"size": 6, "sampled": 3}, {"size": 5, "sampled": 2}, {"size": 4, "sampled": 4}]
    N = 15
    terms = [H._var_terms(s, N) for s in strata]
    for total in range(N + 1):
        every = [(sum(terms[i][k] for i, k in enumerate(ks)), ks) for ks in itertools.product(
            *(range(s["size"] + 1) for s in strata)) if sum(ks) == total]
        for largest in (False, True):
            ks = H.allocation(strata, total, largest)
            assert sum(ks) == total
            got = sum(terms[i][k] for i, k in enumerate(ks))
            assert got == (max if largest else min)(v for v, _ in every)


def test_limits_same_share_spread_is_the_reading_of_d172(lim):
    pw = json.loads((REPO / D.POWER).read_text())
    assert lim["inputs"][H.POWER_JSON] == H._sha_file(REPO / D.POWER)
    for cell, c in lim["cells"].items():
        for g, g0 in zip(c["grid"], pw["cells"][cell]["all"]["grid"], strict=True):
            mine = g["same_share_in_every_stratum"]
            assert mine["sd_of_the_estimate"] == g0["sd_of_the_estimate"]
            assert mine["normal"]["coverage"] == g0["coverage"]
            assert mine["normal"]["mean_half_width"] == g0["mean_half_width"]
            assert (g["least_variable"]["sd_of_the_estimate"] <= mine["sd_of_the_estimate"]
                    <= g["most_variable"]["sd_of_the_estimate"])
            for s in H.SPREADS:
                assert g[s]["share"] == mine["share"]
                assert g[s]["exact_bounds"]["coverage"] >= lim["level"] - 1e-4


def test_limits_contrasts_follow_d172(lim):
    pw = json.loads((REPO / D.POWER).read_text())
    assert set(lim["contrasts"]) == set(pw["contrasts"])
    for h, c in lim["contrasts"].items():
        c0 = pw["contrasts"][h]
        assert c["reading"] == c0["reading"]
        if "placed" not in c:
            continue
        p = c["placed"]["normal|same_share_in_every_stratum"]
        for k in ("smallest_scenario_share_placed_on_the_changed_side",
                  "largest_scenario_share_placed_on_the_unchanged_side",
                  "scenario_shares_not_placed_on_either_side"):
            assert p[k] == c0[k]
        for s in H.SPREADS:
            wide, narrow = c["placed"][f"exact_bounds|{s}"], c["placed"][f"normal|{s}"]
            assert set(narrow["scenario_shares_not_placed_on_either_side"]) <= set(
                wide["scenario_shares_not_placed_on_either_side"])


def test_reveal_power_is_the_exact_binomial(lim):
    rv = lim["reveal"]
    n0 = rv["smallest_n_at_which_any_outcome_is_below_alpha"]
    assert 2 * 0.5 ** n0 < rv["alpha"] <= 2 * 0.5 ** (n0 - 1)
    sure = next(r for r in rv["preferences"] if r["preference"] == 1.0)
    assert sure["smallest_n_from_which_the_power_stays_at_or_above_it"] == n0
    ns = [r["smallest_n_from_which_the_power_stays_at_or_above_it"]
          for r in rv["preferences"]]
    assert all(a is None or (b is not None and a >= b) for a, b in itertools.pairwise(ns))
    assert rv["n_at_most"] == json.loads((REPO / H.AUDIT_JSON).read_text())[
        "sampling"]["n_reliability"]


def test_the_commands_file_runs_and_leaves_the_repository_alone():
    before = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True,
                            text=True, check=True).stdout
    r = subprocess.run(["bash", str(REPO / H.STEPS_SH)], capture_output=True, text=True,
                       check=False,
                       env={**os.environ, "PYTHON": sys.executable,
                            "PYTHONPATH": str(REPO / "src")})
    assert r.returncode == 0, r.stdout[-2000:]
    assert r.stdout.rstrip().endswith("fp adjudication rehearsal as commands: ok")
    assert subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True,
                          text=True, check=True).stdout == before


def test_nothing_of_d116_d163_or_d172_is_edited():
    assert json.loads((REPO / D.RECORD).read_text())["protocol_sha256"] == P.protocol_sha256()
    assert D.verify_offline() == []
    assert not (REPO / E.OWNER_DECISION).exists()
