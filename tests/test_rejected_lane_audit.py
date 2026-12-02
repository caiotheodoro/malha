"""D132: what a rejected lane holds that the integrated head does not is computed from
three commits. Each test makes its own small repository; none needs this one's history."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rejected_lane_audit as rla

ro = rla.ro
MANIFEST = f"{ro.HF_INDEX}/MANIFEST.json"
SCRIPT = f"{ro.ci.CI_DIR}/closing_record.py"


def g(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=nobody", *args],
                          cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def write(repo: Path, rel: str, text: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def commit(repo: Path, msg: str) -> str:
    g(repo, "add", "-A", "-f")
    g(repo, "commit", "-qm", msg)
    return g(repo, "rev-parse", "HEAD")


@pytest.fixture
def world(tmp_path):
    """base -> lane (index rebuilt from base, one helper added to a ci-layer script)
       base -> head (source changed, index rebuilt from the new source, script changed otherwise)"""
    d = tmp_path / "repo"
    d.mkdir()
    g(d, "init", "-q", "-b", "main")
    write(d, "scripts/tool.py", "x = 1\n")
    write(d, MANIFEST, '{"source": "none"}\n')
    write(d, SCRIPT, "def render():\n    return 'typed'\n")
    base = commit(d, "base")
    g(d, "checkout", "-q", "-b", "lane")
    write(d, MANIFEST, json.dumps({"source": base}) + "\n")
    commit(d, "index from base")
    write(d, SCRIPT, "def helper():\n    return 'computed'\n\n\ndef render():\n    return 'typed'\n")
    lane = commit(d, "helper")
    g(d, "checkout", "-q", "main")
    write(d, "scripts/tool.py", "x = 2\n")
    src = commit(d, "source work")
    write(d, MANIFEST, json.dumps({"source": src}) + "\n")
    write(d, SCRIPT, "def render():\n    return 'typed otherwise'\n")
    head = commit(d, "index from the new source")
    spec = {"branch": "lane", "rejected": lane, "base": base, "head": head, "rejected_in": "a report"}
    return d, spec


def row(a: dict, path: str) -> dict:
    return next(r for r in a["rows"] if r["path"] == path)


def test_a_lane_of_layer_files_only_is_superseded_by_a_rebuild_and_its_helper_is_counted(world):
    d, spec = world
    a = rla.audit(d, "lane", spec)
    assert a["base_is_merge_base_with_head"] and not a["rejected_is_ancestor_of_head"]
    assert not a["lane_changed_source"] and a["head_changed_source_since_base"]
    assert a["paths_by_fate"] == {"rebuilt_at_head": 2} and a["paths_by_layer"] == {"ci": 1, "index": 1}
    m = row(a, MANIFEST)
    # the lane's copy names the branch point, the integrated head's copy does not
    assert (m["names_base_commit_in_rejected"], m["names_base_commit_in_head"]) == (1, 0)
    s = row(a, SCRIPT)
    assert s["machinery"] and (s["lines_added_by_lane"], s["lines_added_by_lane_at_head"]) == (2, 0)
    assert a["machinery_paths"] == [SCRIPT]
    assert a["generated_paths_taken_from_lane"] == a["generated_paths_not_rebuilt_at_head"] == []
    assert [c["layers"] for c in a["lane_commits"]] == [["index"], ["ci"]]
    md = rla.render_md(a)
    assert "The lane changed no path outside the D107 layers" in md
    assert f"| `{SCRIPT}` | ci | `rebuilt_at_head` | 2 | 0 |" in md


def test_a_source_change_the_head_never_got_is_absent_and_not_called_superseded(world):
    d, spec = world
    g(d, "checkout", "-q", "lane")
    write(d, "scripts/new_gate.py", "def gate():\n    return 1\n")
    spec = {**spec, "rejected": commit(d, "a gate")}
    a = rla.audit(d, "lane", spec)
    assert a["lane_changed_source"]
    r = row(a, "scripts/new_gate.py")
    assert r["fate"] == "absent_at_head" and r["layer"] is None and r["blob_head"] is None
    assert (r["lines_added_by_lane"], r["lines_added_by_lane_at_head"]) == (2, 0)
    assert "The lane changed path outside" in rla.render_md(a).replace(" no ", " ")


def test_bytes_the_head_took_from_the_lane_are_identical_and_listed(world):
    d, spec = world
    g(d, "checkout", "-q", "main")
    g(d, "checkout", "-q", spec["rejected"], "--", MANIFEST, SCRIPT)
    spec = {**spec, "head": commit(d, "take the lane's files")}
    a = rla.audit(d, "lane", spec)
    assert a["paths_by_fate"] == {"identical_at_head": 2}
    assert a["generated_paths_taken_from_lane"] == [MANIFEST]
    s = row(a, SCRIPT)
    assert s["lines_added_by_lane_at_head"] == s["lines_added_by_lane"] == 2


def test_a_missing_commit_is_refused_and_never_read_as_nothing_to_report(world):
    d, spec = world
    with pytest.raises(LookupError, match="f{40}"):
        rla.audit(d, "lane", {**spec, "rejected": "f" * 40})


def test_the_output_is_a_function_of_the_three_commits_only(world):
    d, spec = world
    one = ro.dumps(rla.audit(d, "lane", spec))
    g(d, "checkout", "-q", "main")
    write(d, "later.txt", "a later wave\n")
    commit(d, "later")
    assert ro.dumps(rla.audit(d, "lane", spec)) == one


def test_the_committed_audit_is_shaped_as_the_script_writes_it_and_cites_its_commits():
    for lane, spec in rla.LANES.items():
        a = json.loads((ROOT / rla.OUT_DIR / f"{lane}.json").read_text())
        assert a["schema"] == rla.SCHEMA and a["lane"] == lane
        assert a["commits"] == {k: spec[k] for k in ("rejected", "base", "head")}
        assert (ROOT / rla.OUT_DIR / f"{lane}.md").read_text() == rla.render_md(a)
        assert sum(a["paths_by_fate"].values()) == a["paths_changed_by_lane"] == len(a["rows"])
