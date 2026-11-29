"""Regression tests for agent-visible surface isolation."""

import pytest

from malha.env.env import AuditoriaEnv, AuditoriaEnvV2
from malha.env.schema import Action
from malha.forge.generator import build_world, emit


@pytest.fixture()
def world(tmp_path):
    w = build_world(42, defect_classes=["unrecorded_nfe"])
    d = tmp_path / "w"
    emit(w, d)
    return d


def test_world_json_hidden_and_unreadable_v1(world):
    env = AuditoriaEnv(world)
    obs = env.reset()
    assert "world.json" not in obs["files"]
    obs2 = env.step(Action(kind="read_document", args={"path": "world.json"}))
    assert not obs2.ok
    assert "not part of the agent-visible filing set" in obs2.result


def test_world_json_hidden_and_unreadable_v2(world):
    env = AuditoriaEnvV2(world)
    obs = env.reset()
    assert "world.json" not in obs["files"]
    obs2 = env.step(Action(kind="read_document", args={"path": "world.json"}))
    assert not obs2.ok
    assert "not part of the agent-visible filing set" in obs2.result


def test_truth_and_defects_remain_blocked_v2(world):
    env = AuditoriaEnvV2(world)
    env.reset()
    for rel in ("defects.json", "truth/company.json"):
        obs2 = env.step(Action(kind="read_document", args={"path": rel}))
        assert not obs2.ok
        assert "not part of the agent-visible filing set" in obs2.result


def test_scan_doc_id_rejects_path_traversal(world):
    env = AuditoriaEnvV2(world)
    env.reset()
    for doc_id in ("../world", "..", "a/b", "a\\b"):
        obs = env.step(Action(kind="inspect_scan", args={"doc_id": doc_id}))
        assert not obs.ok
        assert "invalid doc_id" in obs.result


def test_generated_world_manifest_has_no_defect_classes(world):
    import json
    manifest = json.loads((world / "world.json").read_text())
    assert "defects" not in manifest["truth_fields"]
