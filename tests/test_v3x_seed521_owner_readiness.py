"""Seed 521, owner readiness (post hoc): the committed report is what its own
states, the pins and the committed artifacts give; nothing is chosen, applied
or decided; the negative result is carried, not changed. No clone is made and
no world is built here."""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "v3x_seed521_owner_readiness"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rd = _load()


@pytest.fixture(scope="module")
def doc():
    return json.loads(rd.REPORT.read_text())


def test_check_passes_on_the_committed_files():
    assert rd.check() == []


def test_protocol_is_the_rule_the_script_states():
    proto = json.loads(rd.PROTOCOL.read_text())
    want = rd.protocol_doc()
    assert {k: v for k, v in proto.items() if k != "sha256"} == \
        {k: v for k, v in want.items() if k != "sha256"}
    assert set(proto["readings"]) == set(rd.READINGS)


def test_nothing_is_chosen_applied_or_decided(doc):
    assert doc["verdict"]["option_chosen_here"] is None
    assert not any(doc["in_this_tree"].values())
    assert not (ROOT / rd.OWNER_FILE).exists()
    assert not (ROOT / "src/malha/forge/gate.py").exists()


def test_negative_result_is_copied_from_d198_and_no_reading_can_change_it(doc):
    blast = json.loads((ROOT / rd.BLAST).read_text())
    assert doc["verdict"]["negative_result_stands"] is blast["verdict"]["negative_result_stands"]
    for flip in ({k: True for k in rd.READINGS}, {k: False for k in rd.READINGS}):
        v = rd.decide(flip, blast["verdict"]["negative_result_stands"])
        assert v["negative_result_stands"] is blast["verdict"]["negative_result_stands"]
        assert v["option_chosen_here"] is None


def test_every_state_of_the_protocol_was_read_with_the_whole_battery(doc):
    states = doc["W_walk"]["states"]
    assert sorted(states) == sorted(s for s, _o, _h in rd.STATES)
    for r in states.values():
        assert set(r["battery"]) == set(rd.BATTERY)


def test_readings_and_options_are_recomputed_from_the_report(doc):
    assert rd.readings_of(doc["W_walk"], doc["E_engine"]) == doc["readings"]
    assert rd.options_part(doc["W_walk"], doc["P_pins"], doc["E_engine"]) == doc["O_options"]


def test_every_pointer_is_the_field_of_the_file_it_names(doc):
    n = 0
    for opt in rd.OPTIONS:
        for p in doc["O_options"][opt]["read_from_committed_artifacts"]:
            assert rd._get(json.loads((ROOT / p["file"]).read_text()), p["path"]) == p["value"]
            n += 1
    assert n > len(rd.OPTIONS)


def test_a_tampered_report_is_refused(doc, monkeypatch, tmp_path):
    bad = copy.deepcopy(doc)
    bad["readings"]["R8_the_drafted_engine_adds_the_priced_payload_and_nothing_else"] = \
        not bad["readings"]["R8_the_drafted_engine_adds_the_priced_payload_and_nothing_else"]
    p = tmp_path / "REPORT.json"
    p.write_text(json.dumps(bad, indent=1, sort_keys=True) + "\n")
    monkeypatch.setattr(rd, "REPORT", p)
    assert any("readings" in x for x in rd.check())
    bad = copy.deepcopy(doc)
    bad["verdict"]["option_chosen_here"] = "G_adopt_gen3"
    p.write_text(json.dumps(bad, indent=1, sort_keys=True) + "\n")
    assert any("option is chosen" in x or "verdict" in x for x in rd.check())
    bad = copy.deepcopy(doc)
    ptr = bad["O_options"]["G_adopt_gen3"]["read_from_committed_artifacts"]
    row = next(x for x in ptr if x["path"].endswith("rows_the_transform_touches"))
    row["value"] += 1
    p.write_text(json.dumps(bad, indent=1, sort_keys=True) + "\n")
    assert any("options are not" in x for x in rd.check())


def test_rollback_states_name_a_decided_state_of_the_same_option():
    opt = {s: o for s, o, _h in rd.STATES}
    for back, decided in rd.RESTORES.items():
        assert opt[back] == opt[decided] and decided in rd.DECIDED.values()


def test_the_pins_do_not_search_the_decision_log(doc):
    for p in doc["P_pins"]["by_option"].values():
        assert "docs/DECISIONS.md" not in p["files"]


def test_frozen_paths_are_not_written_by_the_script():
    text = (ROOT / rd.SELF).read_text()
    assert text.count("REPORT.write_text") == 1 and text.count("PROTOCOL.write_text") == 1
    assert text.count("NOTE.write_text") == 2          # `build` and `render`
    assert "ROOT / \"src\"" in text and ".write_text" not in text.split("def engine_part")[1] \
        .split("def changed_files")[0]


def test_what_an_entry_writes_is_recorded_per_state_and_r9_reads_it(doc):
    states = doc["W_walk"]["states"]
    for r in states.values():
        assert r["battery_entries_that_write_the_work_tree"] == {
            k: b["leaves_the_work_tree_changed"] for k, b in r["battery"].items()
            if "leaves_the_work_tree_changed" in b}
    wrote = any(r["battery_entries_that_write_the_work_tree"] for r in states.values())
    assert doc["readings"]["R9_no_battery_entry_writes_the_work_tree"] is (not wrote)
    for opt in rd.OPTIONS:
        got = doc["O_options"][opt]["battery_entries_that_write_the_work_tree"]
        assert sorted(got) == sorted([rd.DECIDED[opt]] + rd.FORWARD[opt])


def test_the_amendment_is_in_the_protocol_and_says_what_was_known():
    proto = json.loads(rd.PROTOCOL.read_text())
    assert proto["amendments"] == rd.AMENDMENTS and len(rd.AMENDMENTS) == 2
    assert "R9 is false" in proto["amendments"][0]
    assert "no test or check was edited" in proto["amendments"][0]
    assert "integrated-head pattern" in proto["amendments"][1]
    assert "no owner option is chosen" in proto["amendments"][1]


def test_integrated_ref_pattern_matches_integrated_heads_and_not_lane_branches():
    rx = rd.integrated_ref_rx("hillclimb/w{wave}-integrated-malha")
    assert rx.fullmatch("refs/heads/hillclimb/w14-integrated-malha")
    assert rx.fullmatch("refs/remotes/origin/hillclimb/w14-integrated-malha")
    assert not rx.fullmatch("refs/heads/hillclimb/w14/malha-seed521-owner-readiness")
    assert not rx.fullmatch("refs/remotes/origin/hillclimb/w14/malha-seed521-owner-readiness")
    assert not rx.fullmatch("refs/remotes/origin/HEAD")


def test_scrub_integrated_refs_removes_only_integrated_refs_in_the_scratch_repo(tmp_path):
    repo = tmp_path / "scratch-repo"
    repo.mkdir()

    def git(*args: str) -> str:
        r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True,
                           check=False)
        assert r.returncode == 0, r.stderr or r.stdout
        return r.stdout.strip()

    git("init", "-q")
    (repo / "f").write_text("x\n")
    git("add", "f")
    git("-c", "user.name=t", "-c", "user.email=t" + "@example.invalid",
        "commit", "-q", "-m", "init")
    head = git("rev-parse", "HEAD")
    integrated = [
        "refs/heads/hillclimb/w14-integrated-malha",
        "refs/remotes/origin/hillclimb/w14-integrated-malha",
        "refs/remotes/upstream/hillclimb/w13-integrated-malha",
    ]
    keep = [
        "refs/heads/hillclimb/w14/malha-seed521-owner-readiness",
        "refs/remotes/origin/main",
    ]
    for ref in integrated + keep:
        git("update-ref", ref, head)
    removed = rd.scrub_integrated_refs(repo, "hillclimb/w{wave}-integrated-malha")
    assert removed == sorted(integrated)
    remaining = set(git("for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes")
                    .splitlines())
    assert all(x in remaining for x in keep)
    assert all(x not in remaining for x in integrated)
    assert rd.scrub_integrated_refs(repo, "hillclimb/w{wave}-integrated-malha") == []


def test_the_walk_invokes_the_ref_control_before_the_first_scratch_commit():
    text = (ROOT / rd.SELF).read_text()
    init = text.split("class Clone", 1)[1].split("    def tree", 1)[0]
    assert "scrub_integrated_refs(self.dir" in init
    assert init.index("scrub_integrated_refs(self.dir") < init.index(
        'self.commit("scratch: the rehearsal script as the work tree has it"')
    assert init.count("scrub_integrated_refs(self.dir") == 1


def test_a_reading_that_does_not_hold_is_listed_and_not_hidden(doc):
    v = doc["verdict"]
    assert sorted(v["readings_that_hold"] + v["readings_that_do_not_hold"]) == sorted(rd.READINGS)
    assert v["readings_that_do_not_hold"] == sorted(k for k, x in doc["readings"].items() if not x)
    text = rd.NOTE.read_text()
    for k in v["readings_that_do_not_hold"]:
        assert f"| `{k}` |" in text and text.split(f"| `{k}` |")[1].split("\n")[0].endswith("| no |")
