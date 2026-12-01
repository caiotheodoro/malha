"""The hosting service's clock for the v3 registration (D088): an upper bound, checked for what
git can re-derive, and worded so that it never orders the registration ahead of a measurement."""
from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load(key: str):
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{key}.py")
    m = importlib.util.module_from_spec(s)
    sys.modules[key] = m
    s.loader.exec_module(m)
    return m


A = _load("prereg_v3_remote_anchor")
P = _load("prereg_v3_proof")
ANCHOR = json.loads((REPO / A.ANCHOR).read_text())
HAVE_COMMIT = A.has_commit(REPO, ANCHOR["first_arrival"]["commit"])


def _copy(tmp: Path) -> Path:
    for rel in (A.ANCHOR, A.MACROS, A.RECORD, A.PAPER):
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp / rel)
    return tmp


def test_committed_anchor_passes_and_is_an_upper_bound_only():
    bad, _notes = A.problems(REPO)
    assert bad == []
    rec = json.loads((REPO / A.RECORD).read_text())
    fa = ANCHOR["first_arrival"]
    assert fa["blob_at_commit"] == rec["registration_blob_sha"]
    # the service saw the text after the recorded tagger time, never before: it cannot confirm that time
    assert fa["timestamp"] > rec["tagger_date"] and ANCHOR["hours_after_recorded_tagger_date"] > 0
    assert any("upper bound" in s for s in ANCHOR["limits"])
    assert ANCHOR["earlier_entries_not_readable"] == []
    assert all(r["commits_touching_registration"] == 0 for r in ANCHOR["earlier_refs"])


def test_the_first_arrival_carries_measurements_and_the_sentence_says_what_follows():
    m = ANCHOR["first_arrival"]["measured_files_in_same_commit"]
    assert m["pool_manifests"] > 0 and m["result_shard_files"] > 0 and A.orders_nothing(ANCHOR)
    for tex in (False, True):
        s = A.sentence(ANCHOR, tex=tex)
        assert "does not order it ahead of any measurement" in s and "bounds the text from above" in s
    assert A.macros(ANCHOR) == (REPO / A.MACROS).read_text()


def test_a_commit_without_measurements_still_gets_no_date_claim():
    a = copy.deepcopy(ANCHOR)
    a["first_arrival"]["measured_files_in_same_commit"] = {"pool_manifests": 0, "result_shard_files": 0}
    s = A.sentence(a)
    assert not A.orders_nothing(a) and "does not show when it was written" in s
    assert "ahead of" not in s


def test_both_sentences_pass_the_wording_gate_next_to_the_registration(tmp_path):
    for m in ({"pool_manifests": 2, "result_shard_files": 9}, {"pool_manifests": 0, "result_shard_files": 0}):
        a = copy.deepcopy(ANCHOR)
        a["first_arrival"]["measured_files_in_same_commit"] = m
        (tmp_path / "README.md").write_text(f"The study was registered as prereg-v3. {A.sentence(a)} "
                                            f"For prereg-v3: {A.sentence(a)}\n")
        assert P.wording_problems(tmp_path, ["README.md"]) == []


def test_tree_without_git_checks_the_file_and_says_so(tmp_path):
    root = _copy(tmp_path)
    bad, notes = A.problems(root)
    assert bad == [] and any("file consistency only" in n for n in notes)


def test_tampering_fails(tmp_path):
    root = _copy(tmp_path)
    f = root / A.ANCHOR

    def problems_after(change) -> list[str]:
        a = copy.deepcopy(ANCHOR)
        change(a)
        f.write_text(json.dumps(a, indent=1) + "\n")
        return A.problems(root)[0]

    # an earlier time moves the bound: the macro no longer matches and the arithmetic no longer holds
    got = problems_after(lambda a: a["first_arrival"].update(timestamp="2026-11-30T05:00:00Z"))
    assert any("stale" in x for x in got) and any("hours_after_recorded_tagger_date" in x for x in got)
    got = problems_after(lambda a: a["first_arrival"].update(blob_at_commit="0" * 40))
    assert any("not the recorded registration blob" in x for x in got)
    got = problems_after(lambda a: a["earlier_refs"][0].update(commits_touching_registration=1))
    assert any("listed as earlier" in x for x in got)
    got = problems_after(lambda a: a["earlier_entries_not_readable"].append({"ref": "x"}))
    assert any("not established" in x for x in got)
    (root / A.ANCHOR).unlink()
    assert any("missing" in x for x in A.problems(root)[0])


def test_paper_must_carry_the_generated_sentence(tmp_path):
    root = _copy(tmp_path)
    tex = root / A.PAPER
    tex.write_text(tex.read_text().replace("\\prvAnchorThree{}", "The registration reached the remote early."))
    assert any("\\prvAnchorThree" in x for x in A.problems(root)[0])


def test_git_side_is_rederived_when_the_commit_is_here():
    """With history (a full clone, as CI fetches it) the blob and the measured files at the anchored
    commit are recomputed; an archive has no history and the function says so instead."""
    fa = ANCHOR["first_arrival"]
    if not HAVE_COMMIT:
        assert any("file consistency only" in n for n in A.problems(REPO)[1])
        return
    rec = json.loads((REPO / A.RECORD).read_text())
    assert A.blob_at(REPO, fa["commit"], rec["registration_file"]) == fa["blob_at_commit"]
    assert A.measured_files(REPO, fa["commit"]) == fa["measured_files_in_same_commit"]
    assert A.touches(REPO, fa["commit"], rec["registration_file"]) >= 1


def test_anchor_writes_no_frozen_or_sealed_path_and_holds_no_secret_or_machine_path():
    frozen = ("PRE-REGISTRATION", "CONTRACTS.md", "AGENTS.md", "taxonomy.json", "src/", "docs/DECISIONS.md",
              "results/v22/")
    assert not [f for f in (A.ANCHOR, A.MACROS) if f.startswith(frozen)]
    text = (REPO / A.ANCHOR).read_text()
    for needle in ("/home/", "/tmp/", "ghp_", "github_pat_", "Bearer", "@"):
        assert needle not in text
