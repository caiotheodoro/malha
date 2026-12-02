"""The cause of the false anchor in results/v3x_seed521/ADOPTION.json (lane
`d110-anchor-contradiction-correction`): the adoption script and the
registered runner read the revenue from two different fields.

One world is built here (seed 658, spent by the confirmatory pool; nothing is
conferred on it). The whole designs are read from the committed artifact,
never built by a test.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "results" / "v3x_seed521" / "ANCHOR_CAUSE.json"
ADOPTION = ROOT / "results" / "v3x_seed521" / "ADOPTION.json"
PROTO = ROOT / "results" / "v3x_seed521" / "ADOPTION_PROTOCOL.json"
NOTE = ROOT / "docs" / "V3X_SEED521_ADOPTION.md"
DECISIONS = ROOT / "docs" / "DECISIONS.md"
# the sentence of the corrected entry that its own artifact contradicts
CONTRADICTED = ("The frozen side of the comparison reproduces the committed clean rows\n"
                "  (`X1_anchor`); without that the evidence ground would not be read.")


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


an = _load("v3x_adoption_anchor")
ad = an.ad


@pytest.fixture(scope="module")
def art():
    return json.loads(ART.read_text())


@pytest.fixture(scope="module")
def adoption():
    return json.loads(ADOPTION.read_text())


def _entry(lane: str) -> tuple[str, str]:
    text = DECISIONS.read_text()
    head = [ln for ln in text.splitlines() if ln.startswith("## ") and f"`{lane}`" in ln]
    assert len(head) == 1, (lane, head)
    return head[0], text.split(head[0], 1)[1].split("\n## ", 1)[0]


# ---- the artifact of record is untouched -----------------------------------
def test_adoption_artifact_and_its_script_are_not_changed(art, adoption):
    rec = art["artifact_of_record"]
    assert rec["rebuilt_here"] is False
    assert rec["sha256"] == ad._sha("results/v3x_seed521/ADOPTION.json")
    assert rec["protocol_sha256"] == ad._sha("results/v3x_seed521/ADOPTION_PROTOCOL.json")
    assert rec["hashed_files_changed_since_the_protocol"] == []
    proto = json.loads(PROTO.read_text())
    assert ad._sha("scripts/v3x_adoption.py") == proto["sha256"]["scripts/v3x_adoption.py"]
    assert "scripts/v3x_adoption_anchor.py" not in proto["sha256"]
    assert rec["decision_by_rule"] == adoption["decision_by_rule"]
    # the recorded reading stays what it was: false, evidence ground not read
    assert adoption["retroactive_readings"]["X1_anchor"] is False
    assert art["X1_anchor"]["recorded_in_the_adoption_artifact"] is False
    assert adoption["decision_by_rule"]["retroactive_use"]["on_evidence"].startswith(
        "not interpreted")


def test_the_three_readers_are_what_the_artifact_says(art):
    assert set(art["readers_on_this_tree"]) == set(an.READERS)
    for f, (needle, kind) in an.READERS.items():
        assert needle in (ROOT / f).read_text(), f
        assert art["readers_on_this_tree"][f] == {"reads": kind, "text_found": True}
    # the two fields are not the same reader under two names
    assert {k for _, k in an.READERS.values()} == set(an.FIELDS)


# ---- the whole designs, read from the artifact ------------------------------
def test_as_built_repeats_the_recorded_anchor_and_the_registered_field_closes_it(
        art, adoption):
    assert art["whole_designs_built"] is True
    assert art["arms"] == ad.ARMS
    assert art["X1_anchor"] == {"recorded_in_the_adoption_artifact": False,
                                "as_built_here": False, "with_the_registered_field": True}
    assert set(art["registered_pool_designs"]) == set(ad.POOLS)
    committed = ad.committed_rows()
    for name, p in art["registered_pool_designs"].items():
        rows = ad.d084._design_rows(name)
        assert p["n_worlds"] == len(rows)
        assert p["seeds"] == ad.SPENT[name] == [rows[0]["seed"], rows[-1]["seed"]]
        assert p["gen_version"] == ["2.2"]
        n = sum(c["pool"] == p["committed_pool"] and c["noise"] == "clean"
                and c["arm"] in ad.ARMS for c in committed)
        assert p["committed_clean_rows_compared"] == n == len(rows) * len(ad.ARMS)
        # this build counts what the adoption artifact counted
        recorded = adoption["registered_pool_designs"][name]["frozen_generator_worlds"][
            "committed_rows_reproduced_by_the_frozen_engine"]
        assert p["anchor"]["as_built"] == recorded
        assert p["anchor_as_built_equals_the_adoption_artifact"] is True
        # with the field the committed rows were priced with, every row is back
        reg = p["anchor"]["registered"]
        assert all(v["reproduced"] == v["committed_clean_rows"] for v in reg.values())
        assert p["rows_not_reproduced"]["registered"] == []
        assert p["committed_rows_whose_world_signature_is_rebuilt"] == n
        assert p["committed_rows_whose_defect_list_is_rebuilt"] == n
        assert p["committed_rows_whose_revenue_is_the_field"]["registered"] == n
        # the rows lost as built: same world, same counts, only the loss, and
        # exactly the rows whose score the field moves
        lost = p["rows_not_reproduced"]["as_built"]
        assert all(u["world_signature_equal"] and u["tp_fp_fn_equal"]
                   and not u["loss_equal"] for u in lost)
        assert [{"seed": u["seed"], "arm": u["arm"]} for u in lost] == \
            p["world_arm_rows_whose_score_differs_between_the_fields"]
        assert len(lost) == recorded["all"]["committed_clean_rows"] - \
            recorded["all"]["reproduced"]
        assert p["worlds_where_the_two_fields_differ"] == \
            len(p["seeds_where_the_two_fields_differ"])
        assert p["committed_rows_whose_revenue_is_the_field"]["as_built"] == \
            n - len(ad.ARMS) * p["worlds_where_the_two_fields_differ"]
    assert art["cause_established_as_the_revenue_field"] is True


def test_cause_is_not_called_established_on_a_subset_or_a_broken_link(art):
    """`established` needs the whole designs and every link; the artifact's
    value is not a constant."""
    pools = art["registered_pool_designs"]
    x1 = {"as_built": art["X1_anchor"]["as_built_here"],
          "registered": art["X1_anchor"]["with_the_registered_field"]}
    assert an.cause_established(True, x1, pools) is True
    assert an.cause_established(False, x1, pools) is False          # a subset build
    assert an.cause_established(True, x1, {}) is False
    assert an.cause_established(True, {**x1, "as_built": True}, pools) is False
    assert an.cause_established(True, {**x1, "registered": False}, pools) is False
    name = "confirmatory_601_660"

    def broken(**kw):
        return an.cause_established(True, x1, {**pools, name: {**pools[name], **kw}})

    assert not broken(anchor_as_built_equals_the_adoption_artifact=False)
    assert not broken(rows_not_reproduced_as_built_are_exactly_the_rows_the_field_moves=False)
    n = pools[name]["committed_clean_rows_compared"]
    assert not broken(committed_rows_whose_world_signature_is_rebuilt=n - 1)
    assert not broken(committed_rows_whose_defect_list_is_rebuilt=n - 1)
    assert not broken(committed_rows_whose_revenue_is_the_field={"registered": n - 1})
    assert not an._whole({"all": {"reproduced": 0, "committed_clean_rows": 0}})
    assert not an._whole({"all": {"reproduced": 1, "committed_clean_rows": 2}})


# ---- the rule, with the anchor read on the registered field -----------------
def test_registered_field_reading_changes_one_field_and_no_verdict(art, adoption):
    alt = ad.decide(adoption["evidence"],
                    {**adoption["retroactive_readings"], "X1_anchor": True},
                    adoption["preconditions"])
    r = art["rule_on_the_registered_field_reading"]
    assert r["decision_by_rule"] == alt
    assert r["status"].startswith("post hoc; not the artifact of record")
    assert r["verdicts_that_differ_from_the_artifact_of_record"] == []
    assert r["fields_that_differ_from_the_artifact_of_record"] == \
        ["retroactive_use.on_evidence"]
    rec = adoption["decision_by_rule"]
    assert {q: v["verdict"] for q, v in alt.items()} == \
        {q: v["verdict"] for q, v in rec.items()}
    assert alt["retroactive_use"]["on_principle"] == "D056"


# ---- one world, built here ---------------------------------------------------
def test_seed_658_is_priced_by_the_field_and_only_two_arms_notice(tmp_path, art):
    rows = an.measure("confirmatory_601_660", {658}, 1, tmp_path)
    assert [r["seed"] for r in rows] == [658]
    w = rows[0]
    assert w["gen_version"] == "2.2"
    assert w["revenue"]["as_built"] != w["revenue"]["registered"]
    committed = [c for c in ad.committed_rows() if c["pool"] == "v22" and c["seed"] == 658
                 and c["noise"] == "clean" and c["arm"] in ad.ARMS]
    assert sorted(c["arm"] for c in committed) == sorted(ad.ARMS)
    moved = set()
    for c in committed:
        assert c["world_signature"] == w["signature"]
        assert c["defects"] == w["defects"]
        assert c["receita_bruta"] == w["revenue"]["registered"]
        reg, built = w["arms"]["registered"][c["arm"]], w["arms"]["as_built"][c["arm"]]
        assert [c["tp"], c["fp"], c["fn"], c["neutral_loss"]] == \
            [reg["tp"], reg["fp"], reg["fn"], reg["loss"]], c["arm"]
        assert [built["tp"], built["fp"], built["fn"]] == [c["tp"], c["fp"], c["fn"]]
        if built["loss"] != c["neutral_loss"]:
            moved.add(c["arm"])
    assert moved == {"file_as_is", "flag_everything"}
    p = art["registered_pool_designs"]["confirmatory_601_660"]
    assert {u["arm"] for u in p["rows_not_reproduced"]["as_built"] if u["seed"] == 658} \
        == moved
    assert 658 in p["seeds_where_the_two_fields_differ"]


def test_a_subset_build_cannot_overwrite_the_artifact(capsys):
    assert an.main(["build", "--seeds", "658"]) == 2
    assert "--seeds needs --out" in capsys.readouterr().err


# ---- the entry and the note ---------------------------------------------------
def test_correction_is_a_dated_entry_and_the_corrected_text_is_still_there():
    head, body = _entry(an.LANE)
    assert "POST HOC" in head and re.search(r"\(\d{4}-\d{2}-\d{2}\)$", head)
    assert "Reversal clause" in body
    # the entry it corrects keeps its sentence; the correction quotes it
    old_head, old = _entry(an.CORRECTS)
    assert CONTRADICTED in old
    assert DECISIONS.read_text().index(old_head) < DECISIONS.read_text().index(head)
    assert " ".join(CONTRADICTED.split()) in " ".join(body.split())
    flat = " ".join(body.split())
    # the decision about the hashed script, and what a later change would cost
    assert "`scripts/v3x_adoption.py` is not corrected" in flat
    assert "`results/v3x_seed521/ADOPTION.json` is not rebuilt" in flat
    assert "results/v3x_seed521/ADOPTION_PROTOCOL.json" in flat
    assert "test_no_file_hashed_by_the_protocol_has_changed_since" in flat
    assert "src/malha/cli.py" in flat
    # readings are cited by field, not typed: no BRL amount
    assert not re.search(r"\d+[.,]\d{2}\b", body)


def test_note_points_at_the_cause_and_types_no_reading():
    note = NOTE.read_text()
    assert "The cause is\nnot established." in note          # the old text is kept
    tail = note.split("## 8. ", 1)
    assert len(tail) == 2
    assert "results/v3x_seed521/ANCHOR_CAUSE.json" in tail[1]
    assert f"`{an.LANE}`" in tail[1]
    assert not re.search(r"\d+[.,]\d{2}\b", note)
