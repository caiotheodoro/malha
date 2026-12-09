"""D378: the D369 follower chain is regenerated in a derived order and proved a fixed point.

The scratch tests build a three-stage pin chain in a throwaway git repository
with toy owning programs, so no committed follower is written here. The two
committed-tree tests are read only.
"""
from __future__ import annotations

import importlib.util
import itertools
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load():
    key = "_malha_d369_follower_fixedpoint"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, REPO / "scripts/d369_follower_fixedpoint.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


F = _load()

# A toy owning program: writes {"seed": <file>, "pins": [{"path", "sha256"}...]} for its inputs.
TOY = textwrap.dedent('''
    import hashlib, json, sys
    from pathlib import Path
    out, mode, extra, inputs = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    pins = [{"path": p, "sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest()} for p in inputs]
    text = json.dumps({"seed": Path("seed.txt").read_text(), "pins": pins}, sort_keys=True) + "\\n"
    if mode == "check":
        sys.exit(0 if Path(out).exists() and Path(out).read_text() == text else 1)
    if extra == "stray":
        Path("stray.txt").write_text("x")
    if extra == "drift":
        n = Path("counter.txt"); n.write_text(str(int(n.read_text() or 0) + 1) if n.exists() else "1")
        text = json.dumps({"n": n.read_text(), "pins": pins}) + "\\n"
    Path(out).write_text(text)
''')


def _stage(out: str, inputs: list[str], extra: str = "-") -> dict:
    return {"build": ["toy.py", out, "build", extra, *inputs],
            "check": ["toy.py", out, "check", extra, *inputs],
            "outputs": [out]}


def _chain(extra_c: str = "-") -> dict[str, dict]:
    # c pins b and a; b pins a; names chosen so the alphabetical order is the wrong one
    return {"z_root": _stage("a.json", []),
            "m_mid": _stage("b.json", ["a.json"]),
            "a_leaf": _stage("c.json", ["a.json", "b.json"], extra_c)}


@pytest.fixture()
def scratch(tmp_path):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "toy.py").write_text(TOY)
    (tmp_path / "seed.txt").write_text("one")
    git("init", "-q")
    stages = _chain()
    for name in ("z_root", "m_mid", "a_leaf"):
        subprocess.run([sys.executable, *stages[name]["build"]], cwd=tmp_path, check=True)
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid", "commit", "-q", "-m", "fixed point")
    return tmp_path


def test_order_is_derived_from_pin_records_not_from_the_registry(scratch):
    stages = _chain()
    want = ["z_root", "m_mid", "a_leaf"]
    for perm in itertools.permutations(stages):
        shuffled = {name: stages[name] for name in perm}
        assert F.derive_order(shuffled, F.derive_edges(scratch, shuffled)) == want
    assert F.derive_edges(scratch, stages) == [("m_mid", "a_leaf"), ("z_root", "a_leaf"), ("z_root", "m_mid")]


def test_edges_survive_stale_pins(scratch):
    stages = _chain()
    before = F.derive_edges(scratch, stages)
    (scratch / "seed.txt").write_text("two")
    subprocess.run([sys.executable, *stages["z_root"]["build"]], cwd=scratch, check=True)
    assert F.derive_edges(scratch, stages) == before
    assert F.pin_audit(scratch, stages)["stale_inter_stage_pins"]


def test_a_moved_root_converges_in_one_regenerating_round_and_is_proved(scratch):
    stages = _chain()
    (scratch / "seed.txt").write_text("two")
    record, code = F.run_fixedpoint(scratch, stages, upstream={})
    assert code == 0 and record["fixed_point_reached"] and record["stopped_reason"] is None
    assert [r["rebuilt_stages"] for r in record["rounds"]] == [["z_root", "m_mid", "a_leaf"], []]
    proof = record["fixed_point_proof"]
    assert proof["idempotent_rebuild"] == ["z_root", "m_mid", "a_leaf"]
    assert not any(proof["final_check_exit_codes"].values())
    assert proof["pin_audit"]["stale_inter_stage_pins"] == []
    assert proof["pin_audit"]["hash_coincidences_without_derived_edge"] == []
    assert proof["pin_audit"]["current_inter_stage_byte_pin_count"] == 3
    assert all(not row["declared_outputs_changed"] for row in record["builder_invocations"]
               if row["phase"] == "fixed_point_proof")
    assert record["hand_ordered"] is False
    assert not F.re.search(r"[0-9a-f]{64}", json.dumps(record))
    # the record then checks; a later move is refused by the check, read only
    F.write_record(record, scratch, "RECORD.json")
    assert F.check(scratch, stages, {}, "RECORD.json") == []
    (scratch / "seed.txt").write_text("three")
    assert any("stage check exits" in p for p in F.check(scratch, stages, {}, "RECORD.json"))


def test_only_stale_followers_are_rebuilt(scratch):
    stages = _chain()
    (scratch / "b.json").write_text("{}\n")
    record, code = F.run_fixedpoint(scratch, stages, upstream={})
    assert code == 0
    # the rebuilt bytes equal the committed ones, so the follower of m_mid is not touched
    assert record["rounds"][0]["rebuilt_stages"] == ["m_mid"]
    assert [row["stage"] for row in record["builder_invocations"] if row["phase"] == "regeneration"] == ["m_mid"]


def test_a_pin_cycle_is_refused(scratch):
    stages = _chain()
    stages["z_root"] = _stage("a.json", ["c.json"])
    subprocess.run([sys.executable, *stages["z_root"]["build"]], cwd=scratch, check=True)
    with pytest.raises(F.OrderError):
        F.derive_order(stages, F.derive_edges(scratch, stages))
    record, code = F.run_fixedpoint(scratch, stages, upstream={})
    assert code == 2 and not record["fixed_point_reached"]
    assert record["stopped_reason"].startswith("no trusted order")
    assert record["builder_invocations"] == []


def test_a_builder_writing_outside_its_outputs_stops_the_run(scratch):
    stages = _chain("stray")
    (scratch / "seed.txt").write_text("two")
    record, code = F.run_fixedpoint(scratch, stages, upstream={})
    assert code == 2 and "outside its declared outputs: a_leaf" in record["stopped_reason"]
    assert record["builder_invocations"][-1]["undeclared_paths_changed"] == ["stray.txt"]


def test_a_builder_that_never_settles_is_not_a_fixed_point(scratch):
    stages = _chain("drift")
    record, code = F.run_fixedpoint(scratch, stages, upstream={})
    assert code == 2 and not record["fixed_point_reached"]


def test_a_failing_upstream_guard_refuses_before_any_builder(scratch):
    stages = _chain()
    (scratch / "seed.txt").write_text("two")
    upstream = {"gone": {"check": ["toy.py", "missing.json", "check", "-"], "owning_runner": "its own runner"}}
    record, code = F.run_fixedpoint(scratch, stages, upstream=upstream)
    assert code == 2 and record["builder_invocations"] == []
    assert "upstream guard not holding: gone (run first: its own runner)" == record["stopped_reason"]


def test_registry_is_well_formed_and_every_output_is_tracked():
    assert F.registry_problems(F.STAGES) == []
    tracked = set(subprocess.run(["git", "ls-files"], cwd=REPO, check=True, capture_output=True,
                                 text=True).stdout.split("\n"))
    for name, stage in F.STAGES.items():
        assert (REPO / stage["build"][0]).is_file() and stage["build"][0] == stage["check"][0], name
        for rel in stage["outputs"]:
            assert rel in tracked, rel
            assert not rel.startswith(("src/", "results/v2/", "results/v22/", "results/ci/")), rel
    target = "owner_fp_externaldecision_preconditions"
    edges = F.derive_edges(REPO, F.STAGES)
    reach, frontier = {target}, [target]
    while frontier:
        node = frontier.pop()
        for up, down in edges:
            if down == node and up not in reach:
                reach.add(up)
                frontier.append(up)
    assert reach == set(F.STAGES), "every stage is the D369 packet or upstream of it by a derived edge"
    order = F.derive_order(F.STAGES, edges)
    assert order[-1] == target
    for perm in (list(F.STAGES), list(reversed(F.STAGES)), sorted(F.STAGES)):
        shuffled = {name: F.STAGES[name] for name in perm}
        assert F.derive_order(shuffled, F.derive_edges(REPO, shuffled)) == order


def test_the_committed_record_is_the_current_fixed_point():
    assert F.check() == []
    text = (REPO / "Makefile").read_text()
    for target, sub in (("d369-follower-fixedpoint", "run"), ("d369-follower-fixedpoint-plan", "plan"),
                        ("d369-follower-fixedpoint-check", "check")):
        assert f"\n{target}:" in text
        assert f"uv run python scripts/d369_follower_fixedpoint.py {sub}\n" in text
