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


TOOLS_V2 = [
    {"type": "function", "function": {
        "name": "sql_query",
        "description": "Read-only SQL over the filings: tables ecd_i200, ecd_i250, "
                       "efd_0150, efd_c100, efd_c170, efd_m200, efd_m600, postings, "
                       "nfe_xml, ocr_docs, ocr_spans. SELECT only.",
        "parameters": {"type": "object", "properties": {
            "sql": {"type": "string"}}, "required": ["sql"]}}},
    {"type": "function", "function": {
        "name": "read_document",
        "description": "Read a file from the filing set, e.g. docs/nfe/NFE-000123.xml",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "inspect_scan",
        "description": "OCR spans of a scanned document (danfe, nfse, receipt, canhoto). "
                       "doc_id e.g. NFE-000123 or NFE-000123-CANH; travel receipts use their doc id.",
        "parameters": {"type": "object", "properties": {
            "doc_id": {"type": "string"}}, "required": ["doc_id"]}}},
    {"type": "function", "function": {
        "name": "ledger_summary",
        "description": "Current Trust Ledger state: baseline findings locked by the "
                       "pre-pass, open warnings, your committed findings.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "adjudicate_warning",
        "description": "Resolve an open warning (e.g. MALHA-SEQ-GAP) as real or benign, with citations.",
        "parameters": {"type": "object", "properties": {
            "warning_id": {"type": "string"},
            "verdict": {"type": "string", "enum": ["confirmed", "benign"]},
            "detail": {"type": "string"},
            "receipt_ids": {"type": "array", "items": {"type": "string"}}},
            "required": ["warning_id", "verdict"]}}},
    {"type": "function", "function": {
        "name": "flag_finding",
        "description": "Record an audit finding. receipt_ids MUST cite receipts minted by "
                       "your own tool observations backing every citation — unbacked findings are rejected.",
        "parameters": {"type": "object", "properties": {
            "defect_class": {"type": "string"},
            "detail": {"type": "string"},
            "citations": {"type": "array", "items": {"type": "object", "properties": {
                "file": {"type": "string"}, "record": {"type": "string"},
                "key": {"type": "string"}}, "required": ["file", "record"]}},
            "receipt_ids": {"type": "array", "items": {"type": "string"}}},
            "required": ["defect_class", "citations", "receipt_ids"]}}},
    {"type": "function", "function": {
        "name": "submit", "description": "End the audit and submit findings.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
]

SYSTEM_V2 = """Você é um auditor fiscal analisando a escrituração SPED de uma empresa
brasileira. O pré-pass determinístico JÁ rodou: achados estruturais estão
travados no Trust Ledger — não os repita (duplicata rejeitada). Seu trabalho
é o resíduo substantivo: julgar documentos, não re-derivar o baseline.

Procure no papel (ocr_docs/ocr_spans via SQL, inspect_scan para bbox):
- recibo de viagem com conteúdo pessoal/lazer vs histórico "técnico"
- canhoto com carimbo de entrega em janeiro vs NF-e de dezembro
- DANFE cujo total difere do valor escriturado
- CFOP creditável cuja descrição real é bem não-creditável

Distinção de classes: quando o histórico contábil é empresarial/normal e só
o PAPEL revela o problema, a classe é scan_* (scan_personal_expense etc.).
As classes sem prefixo (expense_personal_mixed etc.) são para quando o
próprio livro razão já mostra a irregularidade. Errar a classe = finding
perdido.

REGRA DE OURO — COMPROMETIMENTO: flage CADA finding imediatamente ao ter
evidência. Não acumule exploração. Primeiro flag até a chamada 10. Auditoria
que explora 25 chamadas sem flagar é falha total. Rejeição não custa nada
— tente; não flagar custa tudo.

Regras duras:
- Toda observação emite receipts rcpt_NNNN. flag_finding sem receipt_ids
  cobrindo cada citação é rejeitado (fail-closed).
- FORMATO da citação: record é o tipo de registro SPED ou OCR; key é o VALOR
  (num_doc, num_lcto ou scan id) — nunca nome de coluna nem tabela SQL.
  Ex.: {"file": "efd_contrib.txt", "record": "C100", "key": "000212"}
       {"file": "docs/scans/NFE-000212-CANH.png", "record": "OCR", "key": "000212"}
       {"file": "ecd.txt", "record": "I250", "key": "000457"}
  Se rejeitado, leia a mensagem: ela diz o formato exato. Nunca repita a
  mesma citação malformada — corrija o formato ou re-busque a evidência.
- Caminho rápido: SELECT no ocr_docs cruza papel×postings×efd_c100 de uma vez.
- defect_class sempre da taxonomia dada no briefing.
- Ao terminar de flagar tudo, chame submit."""


class ApiArmV2(ApiArm):
    """v2 driver: same OpenAI-compatible loop, v2 tool surface + prompt."""

    def run(self, env, traj_path: Path | None = None) -> dict:
        obs = env.reset()
        brief = (f"{obs['instruction']}\n\n"
                 f"Esquema SQL (colunas-chave):\n{obs.get('schema', '')}")
        messages = [{"role": "system", "content": SYSTEM_V2},
                    {"role": "user", "content": brief}]
        traj = []
        usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "n_requests": 0}
        for _ in range(self.max_calls):
            r = self.client.chat.completions.create(
                model=self.model, messages=messages, tools=TOOLS_V2,
                temperature=self.temperature)
            if getattr(r, "usage", None):
                usage["prompt_tokens"] += r.usage.prompt_tokens or 0
                usage["completion_tokens"] += r.usage.completion_tokens or 0
                usage["total_tokens"] += r.usage.total_tokens or 0
                usage["n_requests"] += 1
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
                                 "content": ob.result[:2000]})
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
            # SFT-ready artifact: the exact message list, system prompt included
            traj_path.with_suffix(".messages.json").write_text(
                json.dumps({"messages": messages}, ensure_ascii=False))
        out = env.result().model_dump()
        out["api_usage"] = usage
        return out


def make_arm_v2(arm: str) -> ApiArmV2:
    """agent_v2_sql / agent_v2_ledger share the underlying model config of
    the plain arm name after the prefix — e.g. agent_v2_ledger+gemini-flash."""
    base = arm.split("+", 1)[1] if "+" in arm else "gemini-flash"
    cfg = ARMS[base]
    key = os.environ.get(cfg["env_key"]) if cfg["env_key"] else "local"
    if not key:
        raise RuntimeError(f"{cfg['env_key']} not set for arm {arm}")
    return ApiArmV2(cfg["model"], cfg["base_url"], key,
                    headers=cfg.get("headers"), max_calls=25)

