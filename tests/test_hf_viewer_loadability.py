"""The viewer configs of the Hugging Face card, read row by row (post hoc).

Nothing here installs `datasets`, opens a socket or reads a token: the static reading
and the derivation of the verdicts are pure, and the recorded loads are read from the
committed receipt."""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hf_viewer_loadability as vl

FRONT = """license: apache-2.0
configs:
- config_name: a
  data_files:
  - split: train
    path: v2.2/results/a.jsonl
  default: true
- config_name: b
  data_files:
  - split: train
    path: v2.2/results/b.jsonl
"""


def jsonl(rows) -> bytes:
    return "".join(json.dumps(r) + "\n" for r in rows).encode()


def tree(tmp_path: Path, a_rows, b_rows, card_extra: str = "") -> Path:
    files = {"a": jsonl(a_rows), "b": jsonl(b_rows)}
    (tmp_path / "results").mkdir()
    cfgs = []
    for n, data in files.items():
        (tmp_path / "results" / f"{n}.jsonl").write_bytes(data)
        cfgs.append({"name": n, "path": f"v2.2/results/{n}.jsonl", "bytes": len(data),
                     "rows": data.count(b"\n"), "sha256": hashlib.sha256(data).hexdigest()})
    idx = tmp_path / vl.INDEX
    idx.mkdir(parents=True)
    (idx / "MANIFEST.json").write_text(json.dumps({"configs": cfgs}))
    (idx / "README.md").write_text(
        f"---\n{FRONT}---\n\n# card\n\n```python\nds = load_dataset(\"x/y\", \"a\")\n```\n{card_extra}")
    return tmp_path


MIXED = [{"k": "perfect", "n": 1}, {"k": {"name": "t"}, "n": 2.5}, {"k": None, "n": None}]
PLAIN = [{"x": 1, "y": None}, {"x": 2, "y": None, "z": [{"q": "s"}]}]


DT = {"path": "/t", "kind": "string_became_datetime", "rows": 1, "in_file": "'x'", "loaded": "d"}
FL = {"path": "/k/f", "kind": "float_changed", "rows": 1, "in_file": "0.95", "loaded": "0.96",
      "max_relative_change": 0.01}


def run(version, a_loaded, b_loaded=True, a_diff=(), a_rows=3,
        msg="Column(/k) changed from string to object in row <n>"):
    def cfg(name, loaded, rows, diff):
        if loaded:
            return {"name": name, "loaded": True, "rows": rows, "columns": 2,
                    "rows_equal_to_file": rows - len(diff), "differences": list(diff),
                    "conflict_column_features": {}}
        return {"name": name, "loaded": False,
                "error": [{"type": "DatasetGenerationError", "message": "generating"},
                          {"type": "ArrowInvalid", "message": msg}]}
    return {"datasets_requested": version, "ran": True, "datasets": version, "pyarrow": "1",
            "python": "3.12.0", "configs": [cfg("a", a_loaded, a_rows, a_diff), cfg("b", b_loaded, 2, ())]}


def sections(tmp_path, runs, releases=None, **kw):
    root = tree(tmp_path, MIXED, PLAIN, **kw)
    inp, blobs = vl.inputs(root, vl.INDEX)
    static = vl.static_section(inp, blobs)
    return root, inp, static, vl.derive(inp, static, runs, releases)


def test_static_reading_counts_types_per_path_and_names_only_real_conflicts():
    s = vl.static_reading(vl.read_rows(jsonl(MIXED)))
    assert s["rows"] == 3 and s["distinct_top_level_key_sets"] == 1
    assert s["conflicts"] == [{"path": "/k", "types": {"null": 1, "str": 1, "struct": 1}}]
    assert s["int_and_float"] == ["/n"]  # one float column; not a conflict
    p = vl.static_reading(vl.read_rows(jsonl(PLAIN)))
    assert p["conflicts"] == [] and p["always_null"] == ["/y"]
    assert p["distinct_top_level_key_sets"] == 2 and p["top_level_columns"] == 3
    nested = vl.static_reading([{"d": [{"p": 1}]}, {"d": [{"p": "1"}]}, {"d": []}])
    assert [c["path"] for c in nested["conflicts"]] == ["/d[]/p"]
    assert vl.static_reading([{"b": True}, {"b": 1}])["conflicts"]  # bool is not a number


def test_read_rows_refuses_what_is_not_one_object_per_line():
    with pytest.raises(vl.Refused, match="line 2"):
        vl.read_rows(b'{"a": 1}\n{"a": \n')
    with pytest.raises(vl.Refused, match="not a JSON object"):
        vl.read_rows(b"[1]\n")


def test_card_configs_reads_the_builders_shape_and_refuses_another():
    assert vl.card_configs(FRONT) == [
        {"name": "a", "path": "v2.2/results/a.jsonl", "default": True},
        {"name": "b", "path": "v2.2/results/b.jsonl", "default": False}]
    with pytest.raises(vl.Refused):
        vl.card_configs("license: x\n")
    with pytest.raises(vl.Refused):
        vl.card_configs(FRONT.replace("split: train", "split: test"))
    with pytest.raises(vl.Refused):
        vl.front_matter("# no front matter\n")


def test_inputs_refuse_a_config_file_that_is_not_the_one_the_index_names(tmp_path):
    root = tree(tmp_path, MIXED, PLAIN)
    inp, _ = vl.inputs(root, vl.INDEX)
    assert inp["card_and_index_name_the_same_configs"] and inp["card_default_config"] == "a"
    assert inp["card_prints_a_load_dataset_line"] and not inp["card_states_a_datasets_version"]
    (root / "results" / "a.jsonl").write_bytes(jsonl(MIXED[:2]))
    with pytest.raises(vl.Refused, match="not the file the index names"):
        vl.inputs(root, vl.INDEX)


def test_verdict_open_when_a_version_fails_and_the_card_is_silent(tmp_path):
    runs = [run("4.0.0", False), run("5.0.0", True), run("5.2.0", True)]
    _, _, _, v = sections(tmp_path, runs, releases=["4.0.0", "4.8.5", "5.0.0", "5.2.0"])
    a = v["per_config"]["a"]
    assert v["card_caveat"] == "open" and not v["every_measured_version_loads_every_config"]
    assert (a["highest_failing"], a["lowest_loading"], a["monotone"]) == ("4.0.0", "5.0.0", True)
    assert a["releases_between_unmeasured"] == ["4.8.5"]
    assert (a["failures"], a["failures_naming_a_static_conflict"]) == (1, 1)
    assert a["row_count_kept_where_loaded"] and a["kinds_of_difference_where_loaded"] == []
    b = v["per_config"]["b"]
    assert b["versions_failing"] == [] and b["a_file_without_conflict_never_failed"]


def test_verdict_follows_the_card_the_runs_and_the_release_list(tmp_path):
    fail, ok = run("4.8.5", False), run("5.0.0", True)
    _, inp, static, v = sections(tmp_path, [fail, ok], releases=["4.8.5", "5.0.0"],
                                 card_extra="\nNeeds `datasets>=5.0.0`.\n")
    assert v["card_caveat"] == "stated_on_card"
    assert v["per_config"]["a"]["releases_between_unmeasured"] == []
    assert vl.derive(inp, static, [ok], None)["card_caveat"] == "none_found"
    assert vl.derive(inp, static, [], None)["card_caveat"] == "not_measured"
    not_run = {"datasets_requested": "9", "ran": False, "reason": "no environment"}
    assert vl.derive(inp, static, [not_run], None)["card_caveat"] == "not_measured"
    # a failure whose message names no conflict path, rows that came back changed or fewer,
    # a failing version above a loading one, a failure of the file without conflict
    d = vl.derive(inp, static, [run("4.0.0", False, msg="KeyError: 'n'"), run("3.0.0", False)], None)
    assert (d["per_config"]["a"]["failures"],
            d["per_config"]["a"]["failures_naming_a_static_conflict"]) == (2, 1)
    d = vl.derive(inp, static, [run("5.0.0", True, a_diff=(DT, FL))], None)["per_config"]["a"]
    assert d["kinds_of_difference_where_loaded"] == ["float_changed", "string_became_datetime"]
    assert d["paths_whose_value_changed_where_loaded"] == ["/k/f"]  # a parsed timestamp is not one
    d = vl.derive(inp, static, [run("5.0.0", True, a_rows=2)], None)
    assert d["per_config"]["a"]["row_count_kept_where_loaded"] is False
    d = vl.derive(inp, static, [run("4.0.0", True), run("5.0.0", False)], None)
    assert d["per_config"]["a"]["monotone"] is False
    assert d["per_config"]["a"]["releases_between_unmeasured"] is None
    d = vl.derive(inp, static, [run("4.0.0", True, b_loaded=False)], None)
    assert d["per_config"]["b"]["a_file_without_conflict_never_failed"] is False


def test_version_order_is_numeric():
    assert sorted(["4.10.0", "4.8.5", "4.9.0", "10.0.0"], key=vl.vkey) == [
        "4.8.5", "4.9.0", "4.10.0", "10.0.0"]


def test_probe_environment_carries_no_token_and_switches_the_hub_off(monkeypatch, tmp_path):
    for k in (*vl.TOKEN_VARS, "HF_ENDPOINT", "HUGGINGFACE_CO_URL_HOME"):
        monkeypatch.setenv(k, "made-up")
    env = vl._probe_env(tmp_path)
    assert not [k for k in vl.TOKEN_VARS if k in env]
    assert "HF_ENDPOINT" not in env and "HUGGINGFACE_CO_URL_HOME" not in env
    assert env["HF_HUB_OFFLINE"] == "1" and env["HF_DATASETS_OFFLINE"] == "1"
    assert env["HF_HOME"] == str(tmp_path)
    assert "token" not in vl.PROBE.lower()


def receipt_of(tmp_path, runs, releases):
    root, inp, static, v = sections(tmp_path, runs, releases)
    r = {"schema": vl.SCHEMA, "script_sha256": "s", "inputs": inp, "static": static,
         "probe": {"python": vl.PYTHON, "hub": "offline", "token_variables_passed": [], "source": "x"},
         "datasets_releases_listed": releases, "runs": runs, "verdict": v}
    return root, r


def test_problems_empty_for_a_receipt_of_the_tree_and_named_for_each_forgery(tmp_path):
    root, r = receipt_of(tmp_path, [run("4.0.0", False), run("5.0.0", True, a_diff=(DT, FL))],
                         ["4.0.0", "5.0.0"])
    note = vl.render(r)
    assert vl.problems(root, r, note, "s") == []
    assert "did not load" in note and "Card caveat: `open`" in note
    assert "| `a` | `/k/f` | `float_changed` | 1 |" in note and "this is the boundary" in note

    assert any("script changed" in p for p in vl.problems(root, r, note, "other"))
    assert any("not the rendering" in p for p in vl.problems(root, r, note.replace("open", "none_found"), "s"))

    f = copy.deepcopy(r)
    f["verdict"]["card_caveat"] = "none_found"
    assert any("verdict" in p for p in vl.problems(root, f, vl.render(f), "s"))

    f = copy.deepcopy(r)  # a failing run rewritten as a load, verdict derived again from it
    f["runs"][0] = run("4.0.0", True)
    f["verdict"] = vl.derive(f["inputs"], f["static"], f["runs"], f["datasets_releases_listed"])
    assert vl.problems(root, f, vl.render(f), "s") == []  # recorded loads are not re-run by check
    assert f["verdict"]["card_caveat"] == "none_found"

    f = copy.deepcopy(r)
    f["static"][0]["conflicts"] = []
    assert any("static reading" in p for p in vl.problems(root, f, vl.render(f), "s"))

    f = copy.deepcopy(r)
    f["probe"]["token_variables_passed"] = ["HF_TOKEN"]
    assert any("token" in p for p in vl.problems(root, f, vl.render(f), "s"))

    f = copy.deepcopy(r)
    f["inputs"]["card_states_a_datasets_version"] = True
    assert any("inputs moved" in p for p in vl.problems(root, f, vl.render(f), "s"))

    (root / "results" / "a.jsonl").write_bytes(jsonl(PLAIN))  # the tree moves under the receipt
    assert any("not the file the index names" in p for p in vl.problems(root, r, note, "s"))


def test_a_card_that_states_the_version_moves_the_inputs_and_the_caveat(tmp_path):
    root, r = receipt_of(tmp_path, [run("4.0.0", False), run("5.0.0", True)], None)
    card = root / vl.INDEX / "README.md"
    card.write_text(card.read_text() + "\nThe line above needs `datasets>=5.0.0`.\n")
    assert any("card_states_a_datasets_version" in p for p in vl.problems(root, r, vl.render(r), "s"))
    inp, blobs = vl.inputs(root, vl.INDEX)
    assert inp["card_front_matter_sha256"] == r["inputs"]["card_front_matter_sha256"]
    assert vl.derive(inp, vl.static_section(inp, blobs), r["runs"], None)["card_caveat"] == "stated_on_card"


# ------------------------------------------------------------------ the committed receipt

def committed():
    return json.loads((ROOT / vl.RECEIPT).read_text())


def test_committed_receipt_is_what_the_tree_gives():
    r = committed()
    sha = hashlib.sha256((ROOT / "scripts" / "hf_viewer_loadability.py").read_bytes()).hexdigest()
    assert vl.problems(ROOT, r, (ROOT / vl.NOTE).read_text(), sha) == []
    assert vl.main(["check"]) == 0


def test_committed_receipt_measured_a_failure_and_a_load_and_holds_no_machine_detail():
    r = committed()
    v = r["verdict"]
    assert v["static_holds"] and v["runs_completed"] == v["runs"] >= 2
    names = {c["name"] for c in r["inputs"]["configs"]}
    assert set(v["per_config"]) == names
    for p in v["per_config"].values():
        assert p["monotone"] and p["a_file_without_conflict_never_failed"]
        assert p["row_count_kept_where_loaded"] and p["versions_loading"]
        assert p["releases_between_unmeasured"] in ([], None)
        assert bool(p["versions_failing"]) == bool(p["static_conflicts"])
    text = (ROOT / vl.RECEIPT).read_text() + (ROOT / vl.NOTE).read_text()
    assert "/home/" not in text and "/tmp/" not in text
    assert not re.search(r"hf_[A-Za-z0-9]{20,}", text)  # nothing shaped like a hub token
    assert r["probe"]["token_variables_passed"] == []


def test_gate_exit_code_is_the_caveat_of_the_committed_receipt(capsys):
    v = committed()["verdict"]
    rc = vl.main(["gate"])
    out = capsys.readouterr().out
    if v["card_caveat"] == "open":
        assert rc == 1 and "NOT STATED ON THE CARD" in out
    else:
        assert rc == 0


def test_note_types_no_decision_number_and_says_what_was_not_shown():
    note = (ROOT / vl.NOTE).read_text()
    assert "## Not shown" in note and "Nothing was uploaded" in note
    assert "dataset viewer" in note
