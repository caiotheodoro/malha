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


def run(version, a_loaded, b_loaded=True, a_diff=(), a_rows=3, controls=None,
        msg="Column(/k) changed from string to object in row <n>"):
    def cfg(name, loaded, rows, diff):
        if loaded:
            return {"name": name, "loaded": True, "rows": rows, "columns": 2,
                    "rows_equal_to_file": rows - len(diff), "differences": list(diff),
                    "conflict_column_features": {}}
        return {"name": name, "loaded": False,
                "error": [{"type": "DatasetGenerationError", "message": "generating"},
                          {"type": "ArrowInvalid", "message": msg}]}
    out = {"datasets_requested": version, "ran": True, "datasets": version, "pyarrow": "1",
           "python": "3.12.0", "configs": [cfg("a", a_loaded, a_rows, a_diff), cfg("b", b_loaded, 2, ())]}
    if controls is not None:  # which derived copies of `a` load: {variant: loaded}
        out["controls"] = [{"variant": v, **cfg("a", ok, 3, ())} for v, ok in controls.items()]
    return out


ALL = {"one_type": True, "all_keys": True, "one_type_all_keys": True}


ONE = [{"x": 1}, {"x": 2}]  # one key set, no conflict: a file no reader stops on


def sections(tmp_path, runs, releases=None, b_rows=None, **kw):
    root = tree(tmp_path, MIXED, PLAIN if b_rows is None else b_rows, **kw)
    inp, blobs = vl.inputs(root, vl.INDEX)
    static = vl.static_section(inp, blobs)
    conv, _ = vl.conversion_section(inp, static, blobs)
    return root, inp, static, vl.derive(inp, static, runs, releases, conv)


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
    assert "card_states_a_datasets_version" not in inp  # the card's body is not an input
    (root / "results" / "a.jsonl").write_bytes(jsonl(MIXED[:2]))
    with pytest.raises(vl.Refused, match="not the file the index names"):
        vl.inputs(root, vl.INDEX)


def test_verdict_requires_a_statement_when_a_version_fails(tmp_path):
    runs = [run("4.0.0", False), run("5.0.0", True), run("5.2.0", True)]
    _, _, _, v = sections(tmp_path, runs, releases=["4.0.0", "4.8.5", "5.0.0", "5.2.0"])
    a = v["per_config"]["a"]
    assert v["card_statement"] == "required" and not v["every_measured_version_loads_every_config"]
    assert v["card"]["datasets_min"] == "5.0.0" and v["card"]["statement_needed"]
    held = {c["name"]: c["holds"] for c in v["controls"]}
    assert held["below_the_minimum_fails"] and held["at_and_above_the_minimum_loads"]
    assert not held["boundary_is_adjacent"]              # 4.8.5 lies between and was not measured
    assert not held["conversion_loads_under_every_version"] and not v["controls_hold"]
    assert (a["highest_failing"], a["lowest_loading"], a["monotone"]) == ("4.0.0", "5.0.0", True)
    assert a["releases_between_unmeasured"] == ["4.8.5"]
    assert (a["failures"], a["failures_naming_a_static_conflict"]) == (1, 1)
    assert a["row_count_kept_where_loaded"] and a["kinds_of_difference_where_loaded"] == []
    b = v["per_config"]["b"]
    assert b["versions_failing"] == [] and b["a_file_without_conflict_never_failed"]


def test_verdict_follows_the_card_the_runs_and_the_release_list(tmp_path):
    fail, ok = run("4.8.5", False), run("5.0.0", True)
    _, inp, static, v = sections(tmp_path, [fail, ok], releases=["4.8.5", "5.0.0"])
    assert v["card_statement"] == "required"
    assert v["per_config"]["a"]["releases_between_unmeasured"] == []
    assert vl.derive(inp, static, [ok], None)["card_statement"] == "none_needed"
    assert vl.derive(inp, static, [], None)["card_statement"] == "not_measured"
    not_run = {"datasets_requested": "9", "ran": False, "reason": "no environment"}
    assert vl.derive(inp, static, [not_run], None)["card_statement"] == "not_measured"
    # a failing version above a loading one: no lowest version can be named
    d = vl.derive(inp, static, [run("4.0.0", True), run("5.0.0", False)], None)
    assert d["card_statement"] == "no_version_to_state" and d["card"]["datasets_min"] is None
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
    conv, _ = vl.conversion_section(inp, static, vl.inputs(root, vl.INDEX)[1])
    r = {"schema": vl.SCHEMA, "script_sha256": "s", "inputs": inp, "static": static,
         "conversion": conv,
         "probe": {"python": vl.PYTHON, "hub": "offline", "token_variables_passed": [], "source": "x"},
         "datasets_releases_listed": releases, "runs": runs, "verdict": v}
    return root, r


def test_problems_empty_for_a_receipt_of_the_tree_and_named_for_each_forgery(tmp_path):
    root, r = receipt_of(tmp_path, [run("4.0.0", False), run("5.0.0", True, a_diff=(DT, FL))],
                         ["4.0.0", "5.0.0"])
    note = vl.render(r)
    assert vl.problems(root, r, note, "s") == []
    assert "did not load" in note and "Card statement: `required`" in note
    assert "| `a` | `/k/f` | `float_changed` | 1 |" in note and "this is the boundary" in note

    assert any("script changed" in p for p in vl.problems(root, r, note, "other"))
    assert any("not the rendering" in p for p in vl.problems(root, r, note.replace("required", "none_needed"), "s"))

    f = copy.deepcopy(r)
    f["verdict"]["card_statement"] = "none_needed"
    assert any("verdict" in p for p in vl.problems(root, f, vl.render(f), "s"))

    f = copy.deepcopy(r)  # a control switched to `holds` by hand, a minimum lowered by hand
    f["verdict"]["controls"][0]["holds"] = not f["verdict"]["controls"][0]["holds"]
    assert any("verdict" in p for p in vl.problems(root, f, vl.render(f), "s"))
    f = copy.deepcopy(r)
    f["verdict"]["card"]["datasets_min"] = "4.0.0"
    assert any("verdict" in p for p in vl.problems(root, f, vl.render(f), "s"))
    f = copy.deepcopy(r)  # a derived copy described with another digest
    f["conversion"][0]["variants"][0]["sha256"] = "0" * 64
    assert any("derived copies" in p for p in vl.problems(root, f, vl.render(f), "s"))

    f = copy.deepcopy(r)  # a failing run rewritten as a load, verdict derived again from it
    f["runs"][0] = run("4.0.0", True)
    f["verdict"] = vl.derive(f["inputs"], f["static"], f["runs"], f["datasets_releases_listed"],
                             f["conversion"])
    assert vl.problems(root, f, vl.render(f), "s") == []  # recorded loads are not re-run by check
    assert f["verdict"]["card_statement"] == "none_needed"

    f = copy.deepcopy(r)
    f["static"][0]["conflicts"] = []
    assert any("static reading" in p for p in vl.problems(root, f, vl.render(f), "s"))

    f = copy.deepcopy(r)
    f["probe"]["token_variables_passed"] = ["HF_TOKEN"]
    assert any("token" in p for p in vl.problems(root, f, vl.render(f), "s"))

    f = copy.deepcopy(r)
    f["inputs"]["card_default_config"] = "b"
    assert any("inputs moved" in p for p in vl.problems(root, f, vl.render(f), "s"))

    (root / "results" / "a.jsonl").write_bytes(jsonl(PLAIN))  # the tree moves under the receipt
    assert any("not the file the index names" in p for p in vl.problems(root, r, note, "s"))


def test_a_card_body_that_changes_does_not_move_the_receipt(tmp_path):
    """The index is rebuilt after the receipt. The receipt holds nothing of the card's body,
    so the rebuild does not make it stale; the gate reads the card live."""
    root, r = receipt_of(tmp_path, [run("4.0.0", False), run("5.0.0", True)], None)
    card = root / vl.INDEX / "README.md"
    card.write_text(card.read_text() + "\nThe line above needs `datasets>=5.0.0`.\n")
    assert vl.problems(root, r, vl.render(r), "s") == []


# ------------------------------------------------------------------ derived copies, controls

def test_convert_makes_one_type_and_every_key_and_reads_back_as_the_file():
    rows = [{"k": "perfect", "n": 1}, {"k": {"name": "t", "f": 0.95}, "m": None}, {"k": None}]
    one = vl.convert(rows, ["k"], True, False)
    assert [r["k"] for r in one] == ['"perfect"', '{"f":0.95,"name":"t"}', None]
    assert rows[1]["k"] == {"name": "t", "f": 0.95}               # the rows given are not changed
    assert vl.invert(vl.read_rows(vl.encode(one)), ["k"], True) == rows
    both = vl.convert(rows, ["k"], True, True)
    assert all(list(r) == ["k", "n", "m"] for r in both)
    assert vl.static_reading(both)["conflicts"] == []
    assert vl.static_reading(both)["distinct_top_level_key_sets"] == 1
    assert vl.static_reading(vl.convert(rows, ["k"], False, True))["conflicts"]  # keys alone keep it
    assert vl.encode(both) == vl.encode(vl.convert(rows, ["k"], True, True))    # deterministic


def test_conversion_section_lists_only_files_a_reader_can_stop_on(tmp_path):
    root = tree(tmp_path, MIXED, [{"x": 1}, {"x": 2}])
    inp, blobs = vl.inputs(root, vl.INDEX)
    conv, files = vl.conversion_section(inp, vl.static_section(inp, blobs), blobs)
    assert [c["name"] for c in conv] == ["a"] and conv[0]["columns_as_json_text"] == ["k"]
    assert [v["variant"] for v in conv[0]["variants"]] == [v[0] for v in vl.VARIANTS]
    assert all(v["inverse_equals_the_file"] for v in conv[0]["variants"])
    by = {v["variant"]: v for v in conv[0]["variants"]}
    assert by["one_type"]["type_conflicts"] == 0 and by["all_keys"]["type_conflicts"] == 1
    assert by[vl.PLAN_VARIANT]["sha256"] == hashlib.sha256(files[("a", vl.PLAN_VARIANT)]).hexdigest()


def test_controls_hold_only_for_a_measured_adjacent_boundary_with_a_working_conversion(tmp_path):
    good = [run("4.0.0", False, controls={**ALL, "all_keys": False}),
            run("4.7.0", False, controls={**ALL, "one_type": False}),
            run("4.8.0", True, controls=ALL), run("5.0.0", True, controls=ALL)]
    rel = ["4.0.0", "4.7.0", "4.8.0", "5.0.0"]
    _, inp, static, v = sections(tmp_path, good, rel, b_rows=ONE)
    conv = None

    def verdict(runs, releases=rel):
        nonlocal conv
        if conv is None:
            conv = vl.conversion_section(inp, static, {"a": jsonl(MIXED), "b": jsonl(ONE)})[0]
        return vl.derive(inp, static, runs, releases, conv)

    assert v["controls_hold"] and v["card"]["datasets_min"] == "4.8.0" and v["card"]["controls_hold"]
    assert v["what_a_failing_version_stops_on"] == {"a": {"4.0.0": "type_conflict", "4.7.0": "differing_keys"}}
    assert v["card"]["conversion_loads_under"] == rel

    def broken(runs, releases=rel):
        d = verdict(runs, releases)
        assert not d["controls_hold"] and not d["card"]["controls_hold"]
        return {c["name"] for c in d["controls"] if not c["holds"]}

    # no version below the minimum was measured failing: nothing to state, nothing to control
    assert verdict(good[2:])["card_statement"] == "none_needed"
    # the minimum is the only version at or above it
    assert broken(good[:3]) == {"at_and_above_the_minimum_loads"}
    # a release between the highest failure and the minimum was not measured; or none listed
    assert broken(good, ["4.0.0", "4.7.0", "4.7.5", "4.8.0", "5.0.0"]) == {"boundary_is_adjacent"}
    assert broken(good, None) == {"boundary_is_adjacent"}
    # the unaffected config fails somewhere: the environment, not the file
    bad = copy.deepcopy(good)
    bad[0]["configs"][1] = {"name": "b", "loaded": False, "error": [{"type": "E", "message": "m"}]}
    assert "an_unaffected_config_never_fails" in broken(bad)
    # the conversion does not load under one version, was not loaded under one, or lost rows
    bad = copy.deepcopy(good)
    bad[1]["controls"][2]["loaded"] = False
    assert broken(bad) == {"conversion_loads_under_every_version"}
    bad = copy.deepcopy(good)
    del bad[3]["controls"]
    assert broken(bad) == {"conversion_loads_under_every_version"}
    bad = copy.deepcopy(good)
    bad[2]["controls"][2]["rows"] = 2
    assert broken(bad) == {"conversion_loads_under_every_version"}
    # a version at or above the minimum that returns fewer rows than the file
    bad = copy.deepcopy(good)
    bad[3]["configs"][0]["rows"] = 2
    assert "at_and_above_the_minimum_loads" in broken(bad)


def test_probe_keeps_one_cache_per_version_and_loads_the_controls_from_their_own_tree(tmp_path):
    (tmp_path / "t").mkdir()
    root = tree(tmp_path / "t", MIXED, ONE)
    inp, blobs = vl.inputs(root, vl.INDEX)
    static = vl.static_section(inp, blobs)
    _, derived = vl.conversion_section(inp, static, blobs)
    spec = vl.lay_out(tmp_path / "s", inp, blobs, static, FRONT, derived)
    assert [c["name"] for c in spec["configs"]] == ["a", "b"]
    assert [v["variant"] for v in spec["controls"]] == [v[0] for v in vl.VARIANTS]
    for v in spec["controls"]:
        assert [c["name"] for c in v["configs"]] == ["a"] and v["dir"] != spec["dir"]
        f = Path(v["configs"][0]["file"])
        assert f.read_bytes() == derived[("a", v["variant"])] and v["dir"] in str(f)
        assert (Path(v["dir"]) / "v2.2/results/b.jsonl").read_bytes() == blobs["b"]
        assert (Path(v["dir"]) / "README.md").read_text() == f"---\n{FRONT}---\n"
    src = (ROOT / "scripts" / "hf_viewer_loadability.py").read_text()
    assert '_probe_env(scratch / f"hf_home-{version}")' in src


# ------------------------------------------------------------------ the builder's block, the gate

import build_hf_artifacts as bh


def index_with(tmp_path, receipt: dict, stated: bool):
    """A copy of the committed index; with `stated`, as the index step would leave it."""
    data = vl.dump(receipt).encode()
    idx = tmp_path / vl.INDEX
    idx.mkdir(parents=True)
    m = json.loads((ROOT / vl.INDEX / "MANIFEST.json").read_text())
    m.pop("viewer_loadability", None)
    if stated:
        m["viewer_loadability"] = bh.viewer_loadability(data, m["configs"])
    (idx / "MANIFEST.json").write_text(json.dumps(m))
    (idx / "README.md").write_text(bh.render_readme(m))
    return data, m


def test_the_builder_writes_the_block_from_the_receipt_and_nothing_else_moves(tmp_path):
    r = committed()
    data, m = index_with(tmp_path, r, stated=True)
    e = m["viewer_loadability"]
    assert e["receipt"] == vl.RECEIPT and e["receipt_sha256"] == hashlib.sha256(data).hexdigest()
    assert {k: e[k] for k in r["verdict"]["card"]} == r["verdict"]["card"]   # copied, not typed
    block = bh.render_loadability(m)
    low = r["verdict"]["card"]["datasets_min"]
    assert f"`datasets>={low}`" in block and vl.CARD_LIMIT.search(block)
    for c in e["configs_failing"]:
        assert ", ".join(c["versions_failing"]) in block and f"`{c['name']}`" in block
    assert "not observed" in block and "hf_hub_download" in block and e["receipt_sha256"] in block
    card = bh.render_readme(m)
    plain = dict(m)
    del plain["viewer_loadability"]
    # without the entry the card is byte for byte the old one; with it, only the block is added
    assert card.replace(block, "") == bh.render_readme(plain)
    assert card.index("load_dataset(") < card.index(block) < card.index("## Layout")
    assert vl.front_matter(card) == vl.front_matter(bh.render_readme(plain))
    src = (ROOT / "scripts" / "build_hf_artifacts.py").read_text()
    body = src[src.index("def render_loadability("):src.index("def render_readme(")]
    assert not re.search(r"\d+\.\d+\.\d+", body)       # no version is typed in the builder


def test_the_builder_adds_nothing_without_a_card_section_and_refuses_other_files():
    m = json.loads((ROOT / vl.INDEX / "MANIFEST.json").read_text())
    assert bh.viewer_loadability(None, m["configs"]) is None
    assert bh.viewer_loadability(b'{"schema": "malha-hf-viewer-loadability/1", "verdict": {}}',
                                 m["configs"]) is None
    assert bh.render_loadability({**m, "viewer_loadability": None}) == ""
    r = committed()
    none = copy.deepcopy(r)
    none["verdict"]["card"]["statement_needed"] = False
    e = bh.viewer_loadability(vl.dump(none).encode(), m["configs"])
    assert bh.render_loadability({**m, "viewer_loadability": e}) == ""
    other = copy.deepcopy(r)
    other["inputs"]["configs"][0]["sha256"] = "0" * 64
    with pytest.raises(SystemExit, match="measured other config files"):
        bh.viewer_loadability(vl.dump(other).encode(), m["configs"])


def test_card_state_is_pending_before_the_index_step_and_stated_after_it(tmp_path):
    r = committed()
    data, _ = index_with(tmp_path / "before", r, stated=False)
    st = vl.card_state(tmp_path / "before", data)
    assert st["state"] == "index_pending" and st["block_names_the_minimum"]
    assert not st["card_holds_the_block"] and not st["card_names_a_version"]
    data, _ = index_with(tmp_path / "after", r, stated=True)
    st = vl.card_state(tmp_path / "after", data)
    assert st["state"] == "stated_on_card" and st["datasets_min"] == r["verdict"]["card"]["datasets_min"]
    # a card that names some version in other words is not the block: still pending
    card = tmp_path / "before" / vl.INDEX / "README.md"
    card.write_text(card.read_text() + "\nNeeds `datasets>=3.0.0`.\n")
    st = vl.card_state(tmp_path / "before", data)
    assert st["card_names_a_version"] and st["state"] == "index_pending"
    # the block on the card of another receipt (one byte of the receipt moved): pending again
    moved = vl.dump({**r, "script_sha256": "0" * 64}).encode()
    assert vl.card_state(tmp_path / "after", moved)["state"] == "index_pending"
    # a receipt whose controls do not hold supports no statement, whatever the card says
    weak = copy.deepcopy(r)
    weak["verdict"]["controls_hold"] = False
    data, _ = index_with(tmp_path / "weak", weak, stated=True)
    assert vl.card_state(tmp_path / "weak", data)["state"] == "not_supported"
    for statement in ("none_needed", "not_measured"):
        easy = copy.deepcopy(r)
        easy["verdict"]["card_statement"] = statement
        assert vl.card_state(tmp_path / "after", vl.dump(easy).encode())["state"] == statement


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
    # the versioned controls: all hold, on a failure and a load that were both measured
    assert v["card_statement"] == "required" and v["controls_hold"]
    assert {c["name"] for c in v["controls"]} == {
        "below_the_minimum_fails", "at_and_above_the_minimum_loads", "boundary_is_adjacent",
        "an_unaffected_config_never_fails", "conversion_is_invertible",
        "conversion_loads_under_every_version"}
    low = v["card"]["datasets_min"]
    for run_ in r["runs"]:
        pub = all(c["loaded"] for c in run_["configs"])
        assert pub == (vl.vkey(run_["datasets"]) >= vl.vkey(low))
        plan = [x for x in run_["controls"] if x["variant"] == vl.PLAN_VARIANT]
        assert plan and all(x["loaded"] for x in plan)
    # every failing version is explained by one of the two properties of the file
    for per in v["what_a_failing_version_stops_on"].values():
        assert set(per.values()) <= {"type_conflict", "differing_keys", "either_change_alone", "both"}
    assert r["probe"]["cache"] == "one per `datasets` version"
    text = (ROOT / vl.RECEIPT).read_text() + (ROOT / vl.NOTE).read_text()
    assert "/home/" not in text and "/tmp/" not in text
    assert not re.search(r"hf_[A-Za-z0-9]{20,}", text)  # nothing shaped like a hub token
    assert r["probe"]["token_variables_passed"] == []


def test_gate_exit_code_follows_the_committed_card(capsys):
    st = vl.card_state(ROOT, (ROOT / vl.RECEIPT).read_bytes())
    rc = vl.main(["gate"])
    out = capsys.readouterr().out
    assert st["state"] in ("index_pending", "stated_on_card")  # the builder writes the block
    if st["state"] == "index_pending":
        assert rc == 1 and "INDEX PENDING" in out and "make release-refresh" in out
    else:
        assert rc == 0 and f"datasets>={st['datasets_min']}" in out


def test_no_upload_starts_without_the_gate():
    mk = (ROOT / "Makefile").read_text()
    assert "\nhf-upload-gate: hf-viewer-loadability-gate " in mk
    recipe = mk[mk.index("\nhf-publish:"):].split("\n\n")[0].split("\n")[2:]
    assert "*--dry-run*) ;;" in recipe[0] and "hf_viewer_loadability.py gate" in recipe[0]
    assert "release_ordering.py publish" in recipe[1]      # the gate line comes first
    line = next(ln for ln in mk.splitlines() if ln.startswith("validate:"))
    assert "hf-viewer" not in line                         # pending at every head before `index`


def test_note_types_no_decision_number_and_says_what_was_not_shown():
    note = (ROOT / vl.NOTE).read_text()
    assert "## Not shown" in note and "Nothing was uploaded" in note
    assert "dataset viewer" in note
