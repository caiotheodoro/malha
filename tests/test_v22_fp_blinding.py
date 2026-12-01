"""How blind the blind sheet is (D092): the program guess and the reviewers' guess.

No answer in this file is a person's and none is a judgment of a claim. The scripted
terminal answers and the guess sheets below are fixtures in a temporary directory, chosen
by position.
"""
from __future__ import annotations

import csv
import importlib.util
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "results" / "v22" / "fp_audit"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


B = _load("fp_blinding_audit")
R = _load("fp_review")
BLIND_COLUMNS = ["audit_order", "fp_id", "pool", "seed", "world_id", "noise", "claimed_class",
                 "citations", "detail"]


class Script:
    """A scripted terminal. It is a fixture, not a reviewer."""

    def __init__(self, answers):
        self.answers, self.out = list(answers), []

    def say(self, text=""):
        self.out.append(text)

    def ask(self, prompt):
        if not self.answers:
            raise AssertionError(f"script exhausted at: {prompt}")
        return self.answers.pop(0)


def _report():
    return json.loads((OUT / "blinding" / "BLINDING_AUDIT.json").read_text())


# ---------------------------------------------------------------- the committed report
def test_committed_accuracies_recompute(monkeypatch):
    """Everything but the permutation p-values is recomputed here; the rebuild's --check
    recomputes those too."""
    monkeypatch.setattr(B, "N_PERMUTATIONS", 3)
    rep, items = _report(), B.load()
    assert rep["inputs"] == {str(p.relative_to(REPO)): B.sha256_file(p)
                             for p in (B.SHEET, B.KEY)}
    for t in B.TARGETS:
        got, want = B.evaluate(items, t), rep["program_guess"][t]
        assert got["classes"] == want["classes"] and got["n_items"] == want["n_items"]
        for name, f in got["feature_sets"].items():
            w = want["feature_sets"][name]
            for k in ("n_features", "accuracy", "balanced_accuracy", "always_the_most_common"):
                assert f[k] == w[k], (t, name, k)
    assert (OUT / "blinding" / "BLINDING_AUDIT.md").read_text() == B.report_md(rep)
    assert rep["method"]["permutation"].startswith(f"{200} label permutations")


def test_report_names_no_item_no_cue_and_no_verdict():
    rep = _report()
    text = (OUT / "blinding" / "BLINDING_AUDIT.json").read_text()
    md = (OUT / "blinding" / "BLINDING_AUDIT.md").read_text()
    key = list(csv.DictReader(B.KEY.open()))
    assert not any(r["fp_id"] in text or r["fp_id"] in md for r in key)
    assert not any(r["arm"] in md for r in key)                    # arm names: JSON only
    C = _load("check_v22_fp_verdicts")
    assert not any(c in text or c in md for c in C.CODES)
    assert "w=" not in text and "class=" not in text and "rec=" not in text
    assert rep["reviewer_guess"]["status"] == "not_done"
    assert rep["status"] == "post_hoc" and rep["decision"] == "D092"


def test_features_read_blind_columns_only():
    row = next(csv.DictReader(B.SHEET.open()))
    blind = {k: row[k] for k in BLIND_COLUMNS}
    assert B.features(blind) == B.features({**row, "arm": "x", "category": "y", "verdict": "z"})
    names = [n for n, _ in B.FEATURE_SETS]
    f = B.features(blind)
    assert all(f[a] <= f[b] for a, b in itertools.pairwise(names))
    assert not any(row["seed"] in t or row["world_id"] in t for t in f[names[-1]]
                   if not t.startswith("w="))


# ---------------------------------------------------------------- the guesser
def _toy(n_world=12, per=4, informative=True, seed=0):
    rng = np.random.default_rng(seed)
    g = np.repeat(np.arange(n_world), per)
    y = rng.integers(0, 2, size=g.size)
    X = np.zeros((g.size, 3))
    X[:, 0] = y if informative else rng.integers(0, 2, size=g.size)
    X[:, 1] = rng.integers(0, 2, size=g.size)
    X[:, 2] = 1.0
    return X, y, g


def test_guesser_finds_a_cue_and_only_a_cue():
    X, y, g = _toy()
    pred, major = B.lowo_predict(X, y, g, 2)
    assert (pred == y).all()
    assert B._acc(major, y, 2)[1] <= 0.6
    X, y, g = _toy(n_world=40, informative=False, seed=1)
    pred, _ = B.lowo_predict(X, y, g, 2)
    assert abs(B._acc(pred, y, 2)[1] - 0.5) < 0.15


def test_an_item_is_guessed_without_its_own_world():
    X, y, g = _toy(informative=False, seed=2)
    pred, major = B.lowo_predict(X, y, g, 2)
    y2 = y.copy()
    y2[g == 0] = 1 - y2[g == 0]                       # relabel one whole world
    pred2, major2 = B.lowo_predict(X, y2, g, 2)
    assert (pred[g == 0] == pred2[g == 0]).all() and (major[g == 0] == major2[g == 0]).all()


def test_worlds_are_held_out_across_noise_levels():
    items = B.load()
    assert all(it["world"].count("/") == 1 for it in items)          # pool/seed, no noise
    assert len({it["world"] for it in items}) < len({(it["world"], it["design"])
                                                     for it in items})


# ---------------------------------------------------------------- reviewers' guesses
def _filed(tmp_path, who="fixture_person", n=4, signed=True):
    """A filed sheet as a fixture: placeholder codes by position, not judgments."""
    C = _load("check_v22_fp_verdicts")
    rows = list(csv.DictReader(C.SHEETS["primary"].open()))
    for i, r in enumerate(rows[:n]):
        r.update(verdict=sorted(C.CODES)[i % len(C.CODES)], auditor=who, date="2026-01-02",
                 evidence_checked="fixture")
    with (tmp_path / f"{who}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (tmp_path / f"{who}.attest.json").write_text(json.dumps(
        {"auditor": who, "signed_on": "2026-01-02" if signed else None}))
    return rows[:n]


def test_guess_comes_after_the_attestation_and_from_a_person(tmp_path):
    _filed(tmp_path, signed=False)
    with pytest.raises(SystemExit, match="not signed"):
        B.guess(Script([]), "fixture_person", tmp_path, tmp_path / "b")
    with pytest.raises(SystemExit, match="model or a program"):
        B.guess(Script([]), "gpt-reviewer", tmp_path, tmp_path / "b")
    with pytest.raises(SystemExit, match="no filed sheet"):
        B.guess(Script([]), "nobody_here", tmp_path, tmp_path / "b")
    assert not (tmp_path / "b").exists()


def test_guess_records_resumes_and_is_scored(tmp_path):
    judged = _filed(tmp_path)
    out = tmp_path / "b"
    io_ = Script(["x", "r", "m", "q"])
    p = B.guess(io_, "fixture_person", tmp_path, out, today=lambda: "2026-01-03")
    assert [r["origin_guess"] for r in csv.DictReader(p.open())] == ["rule_prepass", "model"]
    B.guess(Script(["d", "m"]), "fixture_person", tmp_path, out, today=lambda: "2026-01-03")
    rows = list(csv.DictReader(p.open()))
    assert [r["fp_id"] for r in rows] == [r["fp_id"] for r in judged]
    assert list(rows[0]) == B.GUESS_COLUMNS
    assert not any(k in rows[0] for k in ("verdict", "arm", "category"))
    # the sheets under verdicts/ are untouched and the estimator's directory gains nothing
    assert sorted(x.name for x in tmp_path.iterdir() if x.is_file()) == [
        "fixture_person.attest.json", "fixture_person.csv"]
    sc = B.score_guesses(B.load(), B.read_guesses(out))
    r = sc["reviewers"]["fixture_person"]
    assert sc["status"] == "recorded" and r["n_guessed"] == 4
    for b in r["by_true_origin"].values():
        assert b["n"] == b["right"] + b["wrong"] + b["dont_know"]
        assert b["bang_index"] is None or -1 <= b["bang_index"] <= 1
    assert sum(b["n"] for b in r["by_true_origin"].values()) == 4
    assert sum(b["dont_know"] for b in r["by_true_origin"].values()) == 1


def test_guess_sheets_are_validated(tmp_path):
    (tmp_path / "someone.origin_guess.csv").write_text(
        "audit_order,fp_id,origin_guess,auditor,date\n1,abc,true_fact_not_a_defect,someone,x\n")
    with pytest.raises(SystemExit, match="not a guess sheet"):
        B.read_guesses(tmp_path)
    (tmp_path / "someone.origin_guess.csv").write_text(
        "audit_order,fp_id,origin_guess,auditor,date\n1,not_in_sample,model,someone,x\n")
    with pytest.raises(SystemExit, match="outside the sample"):
        B.score_guesses(B.load(), B.read_guesses(tmp_path))


def test_guess_needs_a_terminal(monkeypatch, tmp_path):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    with pytest.raises(SystemExit, match="terminal"):
        B.main(["guess", "--auditor", "fixture_person", "--verdicts", str(tmp_path)])


def test_repository_holds_no_guess():
    assert sorted(p.name for p in (OUT / "blinding").iterdir()) == [
        "BLINDING_AUDIT.json", "BLINDING_AUDIT.md", "README.md"]
    assert B.read_guesses() == {}


def test_review_program_still_never_imports_the_blinding_audit():
    src = (REPO / "scripts" / "fp_review.py").read_text()
    assert "fp_blinding_audit" not in src and "key.csv\")" not in src
