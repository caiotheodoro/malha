"""The ledger of closing records (D171): what it says of waves 6 and 7 is what git says,
no wave without a record is given one, and the refusals refuse.

Reads git history and the committed files; calls no network and writes nothing in the tree.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_record_ledger as rl

pytestmark = pytest.mark.skipif(
    not all(rl.has_commit(ROOT, head) for _, head in rl.WAVES.values()),
    reason="a shallow clone does not hold the pushed heads of the earlier waves")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


@pytest.fixture(scope="module")
def led() -> dict:
    return rl.build(ROOT)


def _row(led: dict, wave: str) -> dict:
    return next(r for r in led["waves"] if r["wave"] == wave)


def _decision(**kw) -> dict:
    d = {"wave": "w7", "choice": "leave_branch_as_pushed", "decided_by": "the owner",
         "decided_on": "2026-12-03", "decision_entry": "D900"}
    d.update(kw)
    return {"schema": rl.DECISION_SCHEMA, "decisions": [d]}


# ---- the committed files ------------------------------------------------------------------

def test_the_committed_ledger_is_the_rendering_and_every_rule_holds(led):
    assert (ROOT / rl.LEDGER).read_text() == rl.dump(led)
    assert (ROOT / rl.LEDGER_NOTE).read_text() == rl.render(led)
    problems, stats = rl.all_problems(ROOT, led)
    assert problems == []
    assert stats["mentions"].get("unread", 0) == 0


def test_the_rendering_types_no_figure_of_its_own(led):
    """Every digit run of the rendering comes from the ledger, a constant of the script or
    a file name; a second build from the same inputs is the same bytes."""
    assert rl.render(led) == rl.render(json.loads(rl.dump(led)))
    assert "No figure below is typed" in rl.render(led)


def test_the_typed_heads_are_the_ones_the_index_and_the_remote_reading_give(led):
    index = rl.index_rows(ROOT)
    survey = json.loads((ROOT / rl.SURVEY).read_text())
    refs = {r["ref"]: r["sha"] for r in survey["branches"]}
    for wave, (branch, head) in rl.WAVES.items():
        assert refs[f"refs/heads/{branch}"] == head
        if wave in index:
            assert index[wave]["integrated_head"] == head
    # every wave the index lists up to the last one in the ledger is in the ledger
    last = max(int(w[1:]) for w in rl.WAVES)
    assert {w for w in index if int(w[1:]) <= last} <= set(rl.WAVES)
    assert [int(w[1:]) for w in rl.WAVES] == list(range(1, last + 1))


def test_no_owner_decision_is_on_file_and_none_is_implied(led):
    assert not (ROOT / rl.OWNER_DECISION).exists()
    od = led["owner_decision"]
    assert od == {**od, "on_file": False, "state": "undecided", "decisions_that_hold": []}
    for r in led["waves"]:
        assert r["remote"]["branch_is_at_pushed_head"], r["wave"]


# ---- wave 6 -------------------------------------------------------------------------------

def test_wave_6_has_no_record_anywhere_and_is_not_called_closed(led):
    r = _row(led, "w6")
    head = rl.WAVES["w6"][1]
    assert r["status"] == "no_record_exists"
    assert r["record"] == {**r["record"], "at_pushed_head": False, "in_this_tree": False,
                           "first_commit_that_added_it": None}
    assert r["slot_receipts_at_pushed_head"]["about_the_pushed_head"] == 0
    assert r["index"]["state"] == "not_closed_no_closing_run"
    assert r["remote"]["branches_holding_the_record"] == 0
    # git, asked directly
    assert "W6_CLOSING.md" not in _git("ls-tree", "--name-only", head, "results/ci/")
    assert _git("log", "--all", "--diff-filter=A", "--format=%H", "--",
                "results/ci/W6_CLOSING.md") == ""
    assert not (ROOT / "results/ci/W6_CLOSING.md").exists()
    assert "w6" in led["waves_without_a_record_on_their_branch"]
    # the pushed head sends its reader to the file it does not hold
    assert "docs/W6_INTEGRATION_REPORT.md" in r["files_at_pushed_head_naming_a_record_it_does_not_hold"]
    assert [c["choice"] for c in led["owner_choices"] if c["wave"] == "w6"] == ["keep_no_record"]
    assert {x["choice"] for x in led["refused_whoever_decides"] if x["wave"] == "w6"} \
        == set(rl.REFUSED_CHOICES)


def test_the_directory_rule_for_wave_6_is_the_one_of_the_receipt_index():
    spec = importlib.util.spec_from_file_location("receipt_index",
                                                  ROOT / "results/ci/receipt_index.py")
    ri = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ri)
    assert tuple(ri.RETRO_ALLOWED) == rl.RETRO_ALLOWED
    assert set(ri.RETROSPECTIVE) == {"w6"}
    assert ri.ARCHIVE["w7"]["slot_commit"] == _row(rl.build(ROOT), "w7")[
        "results_ci_only_run_from_pushed_head"]["tip"]


@pytest.mark.parametrize("added", ["W6_CLOSING.md", "w6/validation_receipt.json",
                                   "w6/github_actions_receipt.json", "W2_CLOSING.md"])
def test_a_record_or_receipt_added_to_a_wave_without_one_is_a_failure(led, tmp_path, added):
    (tmp_path / "results/ci/w6").mkdir(parents=True)
    (tmp_path / "results/ci/w6/README.md").write_text("retrospective\n")
    assert rl.tree_problems(tmp_path, led["waves"]) == []
    (tmp_path / "results/ci" / added).write_text("backfilled\n")
    problems = rl.tree_problems(tmp_path, led["waves"])
    assert len(problems) == 1 and added in problems[0]


def test_the_ledger_cannot_call_wave_6_closed_while_the_index_does_not(led):
    rows = copy.deepcopy(led["waves"])
    assert rl.index_problems(rows) == []
    _row({"waves": rows}, "w6")["index"]["state"] = "closed"
    assert any("w6" in p for p in rl.index_problems(rows))
    rows = copy.deepcopy(led["waves"])
    _row({"waves": rows}, "w6")["status"] = "record_on_wave_branch"
    assert any("w6" in p for p in rl.index_problems(rows))
    # and a hand-edited ledger file is not the rendering
    edited = copy.deepcopy(led)
    _row(edited, "w6")["status"] = "record_on_wave_branch"
    assert rl.dump(edited) != (ROOT / rl.LEDGER).read_text()


# ---- wave 7 -------------------------------------------------------------------------------

def test_the_wave_7_record_is_real_and_is_not_on_the_wave_7_branch(led):
    r = _row(led, "w7")
    head, path = rl.WAVES["w7"][1], "results/ci/W7_CLOSING.md"
    rec, ext = r["record"], r["results_ci_only_run_from_pushed_head"]
    assert r["status"] == "record_exists_not_on_wave_branch"
    assert not rec["at_pushed_head"] and rec["in_this_tree"]
    assert rec["first_commit_descends_from_pushed_head"] is True
    assert rec["first_commit_is_on_the_wave_branch"] is False
    assert r["remote"]["branch_holds_the_record"] is False
    assert r["remote"]["branches_holding_the_record"] > 0
    assert r["remote"]["blobs_of_the_record_on_the_remote"] == [rec["blob_in_this_tree"]]
    # git, asked directly
    first, tip = rec["first_commit_that_added_it"], ext["tip"]
    assert subprocess.run(["git", "cat-file", "-e", f"{head}:{path}"], cwd=ROOT, check=False,
                          capture_output=True).returncode != 0
    assert _git("rev-parse", f"{first}:{path}")
    assert _git("rev-parse", f"{tip}:{path}") == _git("hash-object", path)
    assert all(n.startswith("results/ci/")
               for n in _git("diff", "--name-only", head, tip).splitlines())
    assert _git("rev-list", "--count", f"{head}..{tip}") == str(ext["commits"])
    assert _git("rev-list", "--merges", "--count", f"{head}..{tip}") == "0"
    assert _git("merge-base", head, tip) == head
    ff = next(c for c in led["owner_choices"]
              if c["wave"] == "w7" and c["choice"] == "fast_forward_branch")
    assert ff["available"] and ff["target_commit"] == tip and ff["changes_a_remote"]
    assert ff["command_not_run_here"].endswith(f"{tip}:refs/heads/{rl.WAVES['w7'][0]}")
    assert "--force" not in ff["command_not_run_here"] and "+" not in ff["command_not_run_here"]


def test_the_script_holds_no_command_that_writes_to_a_remote_or_to_history():
    """Every git subcommand the script can run only reads; the one push command it knows
    is a string it prints for the owner."""
    import re
    src = (ROOT / "scripts/release_record_ledger.py").read_text()
    used = set(re.findall(r'git\(repo, "([a-z-]+)"', src)) | set(re.findall(r'\["git", "([a-z-]+)"', src))
    assert used and used <= {"cat-file", "rev-parse", "merge-base", "ls-tree", "show", "diff",
                             "rev-list", "grep", "log", "hash-object", "ls-remote"}, used
    assert src.count("git push") == 1 and "command_not_run_here" in src
    assert not [ln for ln in src.splitlines() if "write_text" in ln and "OWNER_DECISION" in ln]


def test_every_wave_with_a_record_first_held_after_the_push_says_so(led):
    for r in led["waves"]:
        rec = r["record"]
        if r["status"] == "record_on_wave_branch":
            assert rec["at_pushed_head"] and rec["first_commit_is_on_the_wave_branch"]
        else:
            assert not rec["at_pushed_head"]
            assert r["wave"] in led["waves_without_a_record_on_their_branch"]
            assert f"## Wave {r['wave'][1:]}: `{r['status']}`" in rl.render(led)


# ---- the owner decision -------------------------------------------------------------------

def test_a_decision_is_held_to_the_choices_the_ledger_offers(led):
    rows, choices, heads = led["waves"], led["owner_choices"], {"D900"}
    tip = _row(led, "w7")["results_ci_only_run_from_pushed_head"]["tip"]

    def v(**kw):
        return rl.validate_decision(_decision(**kw), rows, choices, heads)

    assert rl.validate_decision(None, rows, choices, heads) == ({}, [])
    held, problems = v()
    assert problems == [] and set(held) == {"w7"}
    held, problems = v(choice="fast_forward_branch", target_commit=tip)
    assert problems == [] and held["w7"]["target_commit"] == tip
    for bad in ({"choice": "fast_forward_branch"},
                {"choice": "fast_forward_branch", "target_commit": rl.WAVES["w7"][1]},
                {"choice": "fast_forward_branch", "target_commit": "HEAD"},
                {"target_commit": tip},
                {"decided_by": " "}, {"decided_on": "soon"}, {"decision_entry": "D901"},
                {"wave": "w6", "choice": "leave_branch_as_pushed"},
                {"wave": "w6", "choice": "fast_forward_branch", "target_commit": tip},
                {"wave": "w5", "choice": "leave_branch_as_pushed"},
                {"wave": "w1", "choice": "keep_no_record"},
                {"wave": "w11", "choice": "keep_no_record"}):
        held, problems = v(**bad)
        assert held == {} and len(problems) == 1, bad
    held, problems = rl.validate_decision({"schema": "other", "decisions": []}, rows, choices, heads)
    assert held == {} and problems


@pytest.mark.parametrize("choice", sorted(rl.REFUSED_CHOICES))
@pytest.mark.parametrize("wave", ["w6", "w7", "w4"])
def test_no_decision_can_add_a_record_or_a_receipt_or_rewrite_a_branch(led, wave, choice):
    held, problems = rl.validate_decision(_decision(wave=wave, choice=choice), led["waves"],
                                          led["owner_choices"], {"D900"})
    assert held == {} and len(problems) == 1 and "refused whoever decides" in problems[0]


def test_a_wave_branch_that_moved_needs_a_decision_that_names_the_commit(led):
    tip = _row(led, "w7")["results_ci_only_run_from_pushed_head"]["tip"]
    assert rl.remote_problems(led["waves"], {}) == []
    rows = copy.deepcopy(led["waves"])
    rem = _row({"waves": rows}, "w7")["remote"]
    rem.update(branch_head=tip, branch_is_at_pushed_head=False)
    assert len(rl.remote_problems(rows, {})) == 1
    ok = _decision(choice="fast_forward_branch", target_commit=tip)["decisions"][0]
    assert rl.remote_problems(rows, {"w7": ok}) == []
    assert len(rl.remote_problems(rows, {"w7": _decision()["decisions"][0]})) == 1
    rem.update(branch_head="0" * 40)
    assert len(rl.remote_problems(rows, {"w7": ok})) == 1
    # a branch that is gone, or a ledger without a reading, is a failure too
    rem.update(branch_head=None)
    assert len(rl.remote_problems(rows, {})) == 1
    del _row({"waves": rows}, "w6")["remote"]
    assert len(rl.remote_problems(rows, {})) == 2


# ---- prose that names a record the tree does not hold ------------------------------------------

ABSENT = {"W6_CLOSING.md"}


@pytest.mark.parametrize("text", [
    "The outcome of the closing run is in `results/ci/W6_CLOSING.md`.\n",
    "Wave 6 is closed; see `results/ci/W6_CLOSING.md` and\n`results/ci/RELEASE_CLOSURE.md`, not here.\n",
    "| w6 | closed | `results/ci/W6_CLOSING.md` |\n",
])
def test_a_sentence_that_sends_the_reader_to_a_missing_record_fails(text):
    mentions = rl.classify_mentions(text, ABSENT, ())
    assert [m["kind"] for m in mentions] == ["unread"]
    assert len(rl.mention_problems("docs/X.md", mentions)) == 1


@pytest.mark.parametrize("text", [
    "`results/ci/W6_CLOSING.md` was never written.\n",
    "The report defers to `results/ci/W6_CLOSING.md`. That file\ndoes not exist.\n",
    "- Record: `results/ci/W6_CLOSING.md` is absent at the integrated head.\n",
])
def test_a_sentence_that_says_the_record_is_absent_passes(text):
    mentions = rl.classify_mentions(text, ABSENT, ())
    assert [m["kind"] for m in mentions] == ["states_absence"]
    assert rl.mention_problems("docs/X.md", mentions) == []


def test_a_record_the_tree_holds_is_not_read_and_a_pin_needs_a_later_correction():
    assert rl.classify_mentions("See `results/ci/W7_CLOSING.md`.\n", ABSENT, ()) == []
    line = "The outcome is in `results/ci/W6_CLOSING.md`."
    pin = (rl.sha256(line.encode()),)
    alone = rl.classify_mentions(line + "\n", ABSENT, pin)
    assert [m["kind"] for m in alone] == ["pinned_deferral"]
    assert len(rl.mention_problems("docs/X.md", alone)) == 1
    before = rl.classify_mentions("`W6_CLOSING.md` is absent.\n\n" + line + "\n", ABSENT, pin)
    assert len(rl.mention_problems("docs/X.md", before)) == 1
    after = rl.classify_mentions(line + "\n\n`W6_CLOSING.md` was never written.\n", ABSENT, pin)
    assert rl.mention_problems("docs/X.md", after) == []


def test_the_pinned_sentences_are_in_files_that_history_holds_unchanged(led):
    """Each pinned line is in the tree, was already in the file at the wave-6 pushed head,
    and is read as a deferral there: the pin excuses an old sentence, never a new one."""
    head = rl.WAVES["w6"][1]
    for path, digests in rl.PINNED_DEFERRALS.items():
        now = {rl.sha256(ln.strip().encode()) for ln in (ROOT / path).read_text().splitlines()}
        then = {rl.sha256(ln.strip().encode()) for ln in _git("show", f"{head}:{path}").splitlines()}
        for d in digests:
            assert d in now and d in then, (path, d)
    found, problems = rl.scan_mentions(ROOT, led["waves"])
    assert problems == []
    pinned = sum(m["kind"] == "pinned_deferral" for ms in found.values() for m in ms)
    assert pinned == sum(len(d) for d in rl.PINNED_DEFERRALS.values())


# ---- the stored reading of the remote ---------------------------------------------------------

def test_the_stored_reading_is_recomputed_where_the_clone_holds_the_head():
    survey = json.loads((ROOT / rl.SURVEY).read_text())
    problems, stats = rl.survey_problems(ROOT, survey)
    assert problems == []
    assert stats["recomputed_here"] >= len(rl.WAVES)
    assert stats["recomputed_here"] + stats["head_not_in_this_clone"] \
        + stats["not_read_when_observed"] == stats["branches"]
    forged = copy.deepcopy(survey)
    w6 = next(r for r in forged["branches"]
              if r["ref"] == f"refs/heads/{rl.WAVES['w6'][0]}")
    w6["records"]["W6_CLOSING.md"] = "0" * 40
    assert len(rl.survey_problems(ROOT, forged)[0]) == 1
    # no tag names a wave or a close
    assert not [t for t in survey["tags"] if "clos" in t["ref"].lower() or "/w" in t["ref"]]


def test_a_head_the_clone_does_not_hold_is_listed_as_not_read_and_never_guessed():
    listing = ("f" * 40 + "\trefs/heads/hillclimb/w7-integrated-malha\n"
               + rl.WAVES["w8"][1] + "\trefs/heads/hillclimb/w8-integrated-malha\n"
               + "e" * 40 + "\trefs/heads/hillclimb/w99/later\n"
               + "d" * 40 + "\trefs/tags/prereg-v1\n")
    s = rl.survey_from_refs(ROOT, listing, "2026-01-01T00:00:00Z")
    by = {r["ref"].rsplit("/", 1)[-1]: r for r in s["branches"]}
    assert set(by) == {"w7-integrated-malha", "w8-integrated-malha"}
    assert by["w7-integrated-malha"] == {**by["w7-integrated-malha"], "read": False, "records": {}}
    assert "W8_CLOSING.md" in by["w8-integrated-malha"]["records"]
    assert [t["ref"] for t in s["tags"]] == ["refs/tags/prereg-v1"]
