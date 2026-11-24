"""API model driver: OpenAI-compatible tool-calling loop over AuditoriaEnv.

Works for any OpenAI-compatible endpoint — gemini-2.5 via the v1beta openai
surface, deepseek via api.deepseek.com — same loop, different base_url/key.
Trajectories are logged verbatim for audit + SFT trace curation.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from ..env.env import AuditoriaEnv
from ..env.schema import Action

TOOLS = [
    {"type": "function", "function": {
        "name": "list_records",
        "description": "List record lines in the filings, optionally filtered by record id.",
        "parameters": {"type": "object", "properties": {
            "record": {"type": "string", "description": "record id e.g. I250, C100, 0150; empty for all"}},
            "required": []}}},
    {"type": "function", "function": {
        "name": "query_records",
        "description": "Filter rows of one record type by a positional field.",
        "parameters": {"type": "object", "properties": {
            "file": {"type": "string"}, "record": {"type": "string"},
            "field_index": {"type": "integer"},
            "op": {"type": "string", "enum": ["eq", "ne", "contains"]},
            "value": {"type": "string"}},
            "required": ["file", "record", "field_index", "value"]}}},
    {"type": "function", "function": {
        "name": "read_document",
        "description": "Read a file from the filing set, e.g. docs/nfe/NFE-000123.xml",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "run_check",
        "description": "Run the deterministic verification layer (L1 layout, L2 invariants, L3 malha).",
        "parameters": {"type": "object", "properties": {
            "layer": {"type": "string", "enum": ["L1", "L2", "L3", "all"]}},
            "required": []}}},
    {"type": "function", "function": {
        "name": "flag_finding",
        "description": "Record an audit finding with defect_class and citations.",
        "parameters": {"type": "object", "properties": {
            "defect_class": {"type": "string"},
            "detail": {"type": "string"},
            "citations": {"type": "array", "items": {"type": "object", "properties": {
                "file": {"type": "string"}, "record": {"type": "string"},
                "key": {"type": "string"}}, "required": ["file", "record"]}}},
            "required": ["defect_class", "citations"]}}},
    {"type": "function", "function": {
        "name": "submit", "description": "End the audit and submit findings.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
]

SYSTEM = """Você é um auditor fiscal. Recebeu um conjunto de escriturações SPED de uma
empresa brasileira (ECD + EFD-Contribuições + documentos NF-e + lançamentos).

Sua tarefa: encontrar defectos fiscais. Para cada um, produza um finding com:
- defect_class: uma das classes da taxonomia (ex.: unrecorded_nfe,
  nfe_value_mismatch, participant_master_break, unbalanced_entry,
  apuracao_vs_dre, j100_vs_i155_break, pis_cofins_ineligible_credit,
  cutoff_violation, layout_violation, control_total_forgery)
- citations: o(s) registro(s) exato(s) — file, record, key (num_doc, cod_part
  ou num_lcto). Um finding sem citação correta não conta.
- detail: evidência curta.

Explore com as ferramentas. run_check ajuda com inconsistências estruturais,
mas defectos substantivos exigem julgamento sobre os documentos. Quando
terminar, chame submit."""


class ApiArm:
    def __init__(self, model: str, base_url: str, api_key: str,
                 max_calls: int = 40, temperature: float = 0.0,
                 headers: dict | None = None):
        from openai import OpenAI
        self.client = OpenAI(base_url=base_url, api_key=api_key,
                             timeout=300.0, default_headers=headers or {})
        self.model = model
        self.max_calls = max_calls
        self.temperature = temperature

    def run(self, env: AuditoriaEnv, traj_path: Path | None = None) -> dict:
        obs = env.reset()
        brief = (f"{obs['instruction']}\n\nArquivos do conjunto:\n" +
                 "\n".join(f"- {f}" for f in obs["files"]))
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": brief}]
        traj = []
        for _ in range(self.max_calls):
            r = self.client.chat.completions.create(
                model=self.model, messages=messages, tools=TOOLS,
                temperature=self.temperature)
            msg = r.choices[0].message
            messages.append(msg.model_dump(exclude_none=True))
            traj.append({"model_out": msg.model_dump(exclude_none=True)})
            if not msg.tool_calls:
                continue
            for tc in msg.tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                action = Action(kind=tc.function.name, args=args)
                ob = env.step(action)
                traj.append({"tool": tc.function.name, "args": args,
                             "obs": ob.result[:2000]})
                messages.append({"role": "tool", "tool_call_id": tc.id,
                                 "content": ob.result[:4000]})
                if env.done:
                    break
            if env.done:
                break
        if not env.done:
            env.step(Action(kind="submit"))
        if traj_path:
            traj_path.parent.mkdir(parents=True, exist_ok=True)
            traj_path.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n"
                                         for t in traj))
        return env.result().model_dump()


ARMS = {
    "gemini-flash": {
        "model": "gemini-3.8-flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "env_key": "GEMINI_API_KEY"},
    "gemini-pro": {
        "model": "gemini-3.1-pro-preview",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "env_key": "GEMINI_API_KEY"},
    "gemini-hydrogen": {
        "model": "gemini-4-hydrogen",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "env_key": "GEMINI_API_KEY"},
    # OpenCode Go models route via the `opencode-go/` provider prefix and
    # REQUIRE the x-opencode-session header — without it the gateway answers
    # MissingSessionID. Quota is the Go monthly limit (D011-era probing).
    "deepseek": {
        "model": "opencode-go/deepseek-v4-pro",
        "base_url": "https://opencode.ai/zen/v1",
        "env_key": "OPENCODE_API_KEY",
        "headers": {"x-opencode-session": "malha-eval"}},
    "deepseek-flash": {
        "model": "opencode-go/deepseek-v4.1-flash",
        "base_url": "https://opencode.ai/zen/v1",
        "env_key": "OPENCODE_API_KEY",
        "headers": {"x-opencode-session": "malha-eval"}},
    # Local arm — Ollama's OpenAI-compatible endpoint; no key needed.
    "qwen3-8b": {
        "model": "qwen3:8b",
        "base_url": "http://localhost:11434/v1",
        "env_key": None},
}


def make_arm(arm: str) -> ApiArm:
    cfg = ARMS[arm]
    key = os.environ.get(cfg["env_key"]) if cfg["env_key"] else "local"
    if not key:
        raise RuntimeError(f"{cfg['env_key']} not set for arm {arm}")
    return ApiArm(cfg["model"], cfg["base_url"], key,
                  headers=cfg.get("headers"))
