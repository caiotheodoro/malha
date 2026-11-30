"""Stateless one-pass VLM-as-OCR floor — transport is injected, so these
tests make no network or model calls."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from malha.eval import ocr_floor as of
from malha.eval.arms import run_arm
from malha.forge.generator import build_world, emit

REPO = Path(__file__).resolve().parents[1]
SCAN_CLASSES = ["scan_personal_expense", "scan_cutoff_delivery",
                "scan_value_alteration", "scan_ineligible_credit_desc"]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    d = tmp_path_factory.mktemp("vlm") / "w"
    emit(build_world(42, defect_classes=SCAN_CLASSES), d, scan_noise="clean")
    return d


def _script():
    spec = importlib.util.spec_from_file_location(
        "run_vlm_ocr_floor", REPO / "scripts" / "run_vlm_ocr_floor.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_vlm_ocr_floor"] = mod
    spec.loader.exec_module(mod)
    return mod


def _resp(text, finish="stop", p=1000, c=200):
    return {"choices": [{"message": {"content": text}, "finish_reason": finish}],
            "usage": {"prompt_tokens": p, "completion_tokens": c, "total_tokens": p + c}}


class PerfectReader:
    """Fake endpoint: answers each request with the world's perfect transcript
    for the image it was sent (matched by image bytes), recording every body."""

    def __init__(self, world: Path):
        import base64
        self.bodies = []
        self.by_b64 = {}
        for png in of.scan_paths(world):
            txt = json.loads((world / "docs" / "ocr" / f"{png.stem}.json").read_text())["full_text"]
            self.by_b64[base64.b64encode(png.read_bytes()).decode()] = txt

    def __call__(self, body):
        self.bodies.append(body)
        url = body["messages"][0]["content"][1]["image_url"]["url"]
        return _resp(self.by_b64[url.split(",", 1)[1]])


def test_request_is_stateless_single_turn_without_tools_or_audit_vocabulary():
    body = of.vlm_request_body(of.VLM_MODEL, b"\x89PNG fake")
    assert body["model"] == "opencode-go/glm-5.3-flash" and body["temperature"] == 0.0
    assert set(body) == {"model", "temperature", "max_tokens", "messages"}   # no tools
    assert len(body["messages"]) == 1 and body["messages"][0]["role"] == "user"
    parts = body["messages"][0]["content"]
    assert [p["type"] for p in parts] == ["text", "image_url"]
    assert parts[0]["text"] == of.VLM_PROMPT
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
    # the sensor is asked to read, never to audit: no taxonomy/defect cue words
    low = of.VLM_PROMPT.lower()
    for cue in ("defect", "fraud", "audit", "resort", "pessoal", "inelig", "scan_", "cutoff",
                "suspicious", "flag"):
        assert cue not in low


def test_endpoint_matches_the_agent_arm():
    from malha.model.api import ARMS
    cfg = ARMS["glm-flash"]
    assert (of.VLM_MODEL, of.VLM_BASE_URL) == (cfg["model"], cfg["base_url"])
    assert cfg["env_key"] in of.VLM_KEY_ENVS
    assert "x-opencode-session" in of.VLM_SESSION_HEADER


def test_parse_and_clean_response():
    text, u = of.parse_vlm_response(_resp("```text\nDANFE\nR$ 1.234,56\n```", p=7, c=3))
    assert text == "DANFE\nR$ 1.234,56"
    assert u == {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10,
                 "finish_reason": "stop"}
    assert of.clean_transcript("  plain R$ 9,99 \n") == "plain R$ 9,99"
    assert of.clean_transcript("a ``` b") == "a ``` b"            # inner fences untouched
    assert of.parse_vlm_response({"choices": [{"message": {"content": None}}]})[0] == ""
    parts = {"choices": [{"message": {"content": [{"type": "text", "text": "A"},
                                                  {"type": "text", "text": "B"}]}}]}
    assert of.parse_vlm_response(parts)[0] == "AB"
    assert of.parse_vlm_response({})[0] == ""


def test_transcribe_writes_external_row_and_caches(world, tmp_path):
    post = PerfectReader(world)
    png = of.scan_paths(world)[0]
    cache = tmp_path / "c"
    rec = of.transcribe_scan(post, world, png, cache)
    assert rec["status"] == "ok" and rec["prompt_tokens"] == 1000
    row = json.loads((cache / f"{png.stem}.json").read_text())
    assert row["backend_name"] == "vlm_onepass" and row["model"] == of.VLM_MODEL
    assert row["image_sha256"] == of.sha256_file(png)
    assert row["prompt_sha256"] == of.VLM_PROMPT_SHA256 and row["status"] == "ok"
    assert row["backend_version"] == of.vlm_backend_version(of.VLM_MODEL)
    again = of.transcribe_scan(post, world, png, cache)
    assert again["status"] == "cached" and again["total_tokens"] == 0
    assert len(post.bodies) == 1                               # no second request
    # a different model's transcript is not accepted as this model's
    other = of.transcribe_scan(post, world, png, cache, model="opencode-go/other")
    assert other["status"] == "ok" and len(post.bodies) == 2


def test_every_request_is_independent_of_every_other(world, tmp_path):
    """Statelessness: each body carries exactly one image and no trace of any
    other document — no history, no shared context."""
    post = PerfectReader(world)
    for png in of.scan_paths(world):
        of.transcribe_scan(post, world, png, tmp_path / "c")
    assert len(post.bodies) == len(of.scan_paths(world))
    for body in post.bodies:
        assert len(body["messages"]) == 1
        assert sum(p["type"] == "image_url" for p in body["messages"][0]["content"]) == 1
    texts = {json.dumps({**b, "messages": [{"role": "user", "content":
                                            b["messages"][0]["content"][:1]}]}, sort_keys=True)
             for b in post.bodies}
    assert len(texts) == 1                                     # identical but for the image


def test_vlm_floor_end_to_end_with_perfect_reader(world, tmp_path):
    post = PerfectReader(world)
    cache = tmp_path / "c"
    with pytest.raises(of.CacheError, match="missing"):
        run_arm("ocr_rules_book4_vlm", world, ocr_cache=cache)
    for png in of.scan_paths(world):
        of.transcribe_scan(post, world, png, cache)
    got = run_arm("ocr_rules_book4_vlm", world, ocr_cache=cache)
    ref = run_arm("ocr_rules_book4", world)
    assert [f.model_dump() for f in got.findings] == [f.model_dump() for f in ref.findings]
    assert {f.defect_class for f in got.findings} >= set(SCAN_CLASSES)
    assert not (world / "docs" / "vlm_ocr").exists()            # nothing leaked into the world


def test_retries_bill_every_call_and_pin_unreadable_documents(world, tmp_path):
    m = _script()
    png = of.scan_paths(world)[0]
    sleeps = []

    # empty twice, then text: 3 billed calls, final status ok
    answers = iter([_resp(""), _resp("   "), _resp("DANFE R$ 1,00")])
    res = m.transcribe_with_retries(lambda b: next(answers), world, png, tmp_path / "a",
                                    of.VLM_MODEL, sleep=sleeps.append)
    assert res["status"] == "ok" and [c["status"] for c in res["calls"]] == ["empty", "empty", "ok"]
    assert sum(c["prompt_tokens"] for c in res["calls"]) == 3000

    # always empty: pinned as failed (unread), and the floor still evaluates
    res = m.transcribe_with_retries(lambda b: _resp(""), world, png, tmp_path / "b",
                                    of.VLM_MODEL, sleep=sleeps.append)
    assert res["status"] == "failed"
    row = json.loads((tmp_path / "b" / f"{png.stem}.json").read_text())
    assert row["status"] == "failed" and row["full_text"] == ""
    assert of.vlm_row_valid(row, of.sha256_file(png), of.VLM_MODEL)

    # transport errors: retried, nothing cached, rerun will retry
    def boom(body):
        raise RuntimeError("HTTP 500: upstream")
    res = m.transcribe_with_retries(boom, world, png, tmp_path / "c", of.VLM_MODEL,
                                    sleep=sleeps.append)
    assert res["status"] == "error" and res["calls"] == [] and "500" in res["error"]
    assert not (tmp_path / "c" / f"{png.stem}.json").exists()
    assert len(sleeps) == 2 and all(s > 0 for s in sleeps)

    # quota/auth errors stop immediately instead of hammering the endpoint
    n = {"calls": 0}

    def quota(body):
        n["calls"] += 1
        raise RuntimeError("HTTP 429: rate limited")
    res = m.transcribe_with_retries(quota, world, png, tmp_path / "d", of.VLM_MODEL,
                                    sleep=sleeps.append)
    assert res["status"] == "error" and n["calls"] == 1


def test_usage_accounting_counts_every_billed_request(tmp_path):
    m = _script()
    rows = [
        {"noise": "noisy_scan", "seed": 501, "doc_id": "A", "status": "ok",
         "prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
        {"noise": "noisy_scan", "seed": 501, "doc_id": "B", "status": "empty",
         "prompt_tokens": 10, "completion_tokens": 0, "total_tokens": 10},
        {"noise": "noisy_scan", "seed": 501, "doc_id": "B", "status": "ok",
         "prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
        {"noise": "noisy_scan", "seed": 501, "doc_id": "C", "status": "error", "error": "x"},
        {"noise": "mild_scan", "seed": 501, "doc_id": "A", "status": "ok",
         "prompt_tokens": 7, "completion_tokens": 1, "total_tokens": 8},
    ]
    for r in rows:
        m.append_jsonl(m.usage_path(tmp_path, "t"), r)
    u = m.usage_by_world(tmp_path, "t")
    assert u[("noisy_scan", 501)] == {"prompt_tokens": 30, "completion_tokens": 5,
                                      "total_tokens": 35, "n_requests": 3}
    assert u[("mild_scan", 501)]["n_requests"] == 1


def test_script_never_prints_or_stores_the_key(monkeypatch, tmp_path, capsys):
    m = _script()
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("MODEL_PROVIDER_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e:
        m.api_key()
    assert "OPENCODE_API_KEY" in str(e.value)
    monkeypatch.setenv("OPENCODE_API_KEY", "sk-test-not-a-real-key")
    assert m.api_key() == "sk-test-not-a-real-key"
    src = (REPO / "scripts" / "run_vlm_ocr_floor.py").read_text()
    assert "load_local_env" not in src and 'Path(".env")' not in src   # no dotfile keys
    assert "sk-test-not-a-real-key" not in capsys.readouterr().out
