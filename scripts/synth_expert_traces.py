"""Scripted-expert SFT trace synthesis for v2 (D028 candidate).

Why this exists: curation of live API-agent traces at the 3500-token gate
yields near-zero admissions — compressed-surface episodes still run 5-7k
tokens because observation payloads dominate. Stage 1 SFT teaches format and
commitment; judgment is shaped in GRPO. The expert is a program that plays
the REAL v2 environment (real receipts, real hash chain, real fail-closed
verification) with oracle knowledge of the defect mixture — traces are
genuine environment interactions, verified by the same scorer, and admitted
under the same gate as curated agent traces.

Usage: uv run python scripts/synth_expert_traces.py [--seeds 301-450] [--target 160]
Output: results/v2/sft_traces_expert.jsonl + results/v2/expert_report.json
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "src")

from malha.env.env import AuditoriaEnvV2
from malha.env.schema import Action
from malha.eval.scorer import score
from malha.forge.generator import build_world, emit
from malha.model.api import SYSTEM_V2

ROOT = Path("results/v2")
TRAIN_POOL = ROOT / "train_pool"
OUT = ROOT / "sft_traces_expert.jsonl"
REPORT = ROOT / "expert_report.json"



def anchor_sql(a: dict) -> str | None:
    """One targeted evidence query per citation anchor, using real table names."""
    rec, key = a.get("record", ""), a.get("key", "") or ""
    if not key:
        return None
    if rec == "C100":
        return (f"SELECT num_doc, cod_part, dt_doc, vl_doc FROM efd_c100 "
                f"WHERE num_doc = '{key}' LIMIT 2")
    if rec == "C170":
        return (f"SELECT num_doc, cfop, vl_item, vl_pis, vl_cofins FROM efd_c170 "
                f"WHERE num_doc = '{key}' LIMIT 4")
    if rec == "I250":
        if "." in key:  # COA account code, not a num_lcto
            return (f"SELECT num_lcto, cod_cta, vl_dc, ind_dc, hist FROM ecd_i250 "
                    f"WHERE cod_cta = '{key}' LIMIT 4")
        if key.isdigit():  # possibly-missing entry: query the adjacency range
            n = int(key)
            return (f"SELECT num_lcto, cod_cta, vl_dc, ind_dc, hist FROM ecd_i250 "
                    f"WHERE CAST(num_lcto AS INTEGER) BETWEEN {n - 1} AND {n + 1} LIMIT 6")
        return (f"SELECT num_lcto, cod_cta, vl_dc, ind_dc, hist FROM ecd_i250 "
                f"WHERE num_lcto = '{key}' LIMIT 4")
    if rec == "I200":
        if key.isdigit():  # sequence evidence IS the neighbourhood of the gap
            n = int(key)
            return (f"SELECT num_lcto, dt_lcto, vl_lcto FROM ecd_i200 "
                    f"WHERE CAST(num_lcto AS INTEGER) BETWEEN {n - 1} AND {n + 1} "
                    f"ORDER BY CAST(num_lcto AS INTEGER) LIMIT 6")
        return (f"SELECT num_lcto, dt_lcto, vl_lcto FROM ecd_i200 "
                f"WHERE num_lcto = '{key}' LIMIT 2")
    if rec == "I155":
        return (f"SELECT cod_cta, vl_sld_ini, vl_sld_fin FROM ecd_i155 "
                f"WHERE cod_cta = '{key}' LIMIT 3")
    if rec == "NFe":
        return f"SELECT doc_id, num_doc, vl_nf FROM nfe_xml WHERE num_doc = '{key}' LIMIT 2"
    return None

SCAN_CLASSES = {"scan_personal_expense", "scan_cutoff_delivery",
                "scan_value_alteration", "scan_ineligible_credit_desc"}

# reasoning templates — varied surface forms, rotated deterministically per seed.
# Content is the expert's discovery narrative, in the audit's working language.
SURVEY_TXT = [
    "Vou começar dimensionando o universo: documentos fiscais e lançamentos do ano.",
    "Primeiro passo: medir o volume de documentos e lançamentos para orientar a auditoria.",
    "Começo pelo panorama geral — quantas NF-e, quantos lançamentos contábeis.",
]
SCAN_TXT = {
    "scan_cutoff_delivery": [
        "O canhoto mostra recebimento em janeiro do ano seguinte para NF-e de dezembro — receita reconhecida no período errado.",
        "Data de entrega no canhoto cai no exercício seguinte embora a NF-e seja de dezembro: corte incorreto.",
    ],
    "scan_personal_expense": [
        "O recibo escaneado lista itens de uso pessoal/familiar em despesa lançada como viagem de negócios.",
        "Itens de lazer no comprovante de uma despesa de viagem corporativa — caráter pessoal evidente.",
    ],
    "scan_value_alteration": [
        "O DANFE escaneado mostra total superior ao valor lançado nos livros e no XML — divergência material.",
        "Valor no documento escaneado não bate com o VL_DOC da escrituração: alteração de valor.",
    ],
    "scan_ineligible_credit_desc": [
        "A descrição no documento escaneado revela bem não creditável, embora o crédito tenha sido apropriado.",
        "Crédito apropriado sobre item que o scan mostra ser insumo não creditável.",
    ],
}
BOOK_TXT = {
    "unrecorded_nfe": ["NF-e consta na EFD mas não há lançamento contábil correspondente — omissão de receita."],
    "nfe_value_mismatch": ["Valor contabilizado diverge do VL_DOC da NF-e — escrituração incorreta do documento."],
    "sequence_gap": ["Há salto na numeração sequencial das NF-e — documento possivelmente omitido."],
    "transitoria_parking": ["Saldo estacionado em conta transitória sem regularização — ocultação de resultado."],
    "credit_over_non_creditable": ["Crédito apropriado sobre operação não creditável pela natureza do item."],
    "expense_personal_mixed": ["Despesa de natureza pessoal lançada como custo da atividade empresarial."],
    "revenue_understatement": ["Receita escriturada aquém do valor do documento — subfaturamento."],
}
GENERIC_BOOK = ["Divergência entre escrituração e documento-fonte neste registro — irregularidade material."]
SCAN_OPEN = [
    "Vou examinar os documentos escaneados — o OCR pode revelar o que os livros omitem.",
    "Agora a camada física: inspecionar os scans dos documentos-chave.",
]
BOOK_OPEN = [
    "Cruzando EFD com a escrituração contábil para este documento.",
    "Verificando o registro contábil deste documento na escrituração.",
]
SUBMIT_TXT = [
    "Auditoria concluída — todos os achados materiais foram travados no ledger.",
    "Encerro a auditoria: achados registrados e verificados.",
]


def token_est(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        total += len(str(m.get("content") or ""))
        for tc in (m.get("tool_calls") or []):
            total += len(tc["function"]["arguments"])
    return total // 4


class ExpertAudit:
    """Plays one world through the real v2 env with oracle knowledge."""

    def __init__(self, seed: int, d: Path):
        self.seed = seed
        self.dir = d
        self.env = AuditoriaEnvV2(d, arm="expert_synth", enforce_ledger=True)
        self.messages: list[dict] = []
        self.call_n = 0
        self.rot = seed  # deterministic template rotation

    def pick(self, templates: list[str]) -> str:
        t = templates[self.rot % len(templates)]
        self.rot += 1
        return t

    def act(self, kind: str, args: dict, reasoning: str) -> str:
        """One assistant turn with a single tool call through the real env."""
        self.call_n += 1
        tcid = f"call_{self.call_n:04d}"
        self.messages.append({
            "role": "assistant", "content": reasoning,
            "tool_calls": [{"id": tcid, "type": "function",
                            "function": {"name": kind,
                                         "arguments": json.dumps(args, ensure_ascii=False)}}]})
        ob = self.env.step(Action(kind=kind, args=args))
        self.messages.append({"role": "tool", "tool_call_id": tcid,
                              "content": ob.result[:2000]})
        return ob.result

    def run(self) -> dict:
        obs = self.env.reset()
        brief = (f"{obs['instruction']}\n\n"
                 f"Esquema SQL (colunas-chave):\n{obs.get('schema', '')}")
        self.messages = [{"role": "system", "content": SYSTEM_V2},
                         {"role": "user", "content": brief}]
        defects = json.loads((self.dir / "defects.json").read_text())

        # 1. survey — plausible audit opening, compact result
        self.act("sql_query",
                 {"sql": "SELECT (SELECT COUNT(*) FROM efd_c100) AS n_docs, "
                         "(SELECT COUNT(*) FROM ecd_i200) AS n_lctos"},
                 self.pick(SURVEY_TXT))

        # 1b. mandatory investigation depth (D031): instant-submit degeneracy in
        # the first SFT checkpoint traced to shallow expert traces. Every audit,
        # including clean-negative ones, inspects scan evidence and cross-checks
        # postings-vs-docs before any commitment decision.
        scans = sorted(p.stem for p in (self.dir / "docs" / "ocr").glob("*.json"))
        if scans:
            # deterministic rotation over the world's scans — not always the first
            pick = scans[self.seed % len(scans)]
            self.act("inspect_scan", {"doc_id": pick},
                     self.pick(SCAN_OPEN))
        self.act("sql_query",
                 {"sql": "SELECT d.num_doc, d.vl_doc, COUNT(p.num_lcto) AS n_postings "
                         "FROM efd_c100 d LEFT JOIN postings p ON p.doc_id = d.num_doc "
                         "GROUP BY d.num_doc ORDER BY d.vl_doc DESC LIMIT 5"},
                 "Cruzando os maiores documentos com os lançamentos — cobertura contábil.")

        # 2. per-defect investigation + flag — but ONLY for defects the
        # deterministic pre-pass missed: baseline findings already score as
        # the arm's output, so re-flagging them wastes budget and teaches
        # the wrong lesson. Scan/judgment classes are the expert's terrain.
        baseline = self.env.baseline_findings
        def baseline_covers(d):
            keys = {a.get("key", "") for a in d["anchors"] if a.get("key")}
            for bf in baseline:
                if bf.get("defect_class") == d["defect_class"] and (bf.get("key", "") or "") in keys:
                    return True
            return False

        ordered = sorted((d for d in defects if not baseline_covers(d)),
                         key=lambda x: x["defect_class"] not in SCAN_CLASSES)
        for d in ordered:
            cls = d["defect_class"]
            anchors = d["anchors"]
            rids: list[str] = []
            if cls in SCAN_CLASSES:
                scan_file = next((a["file"] for a in anchors if "scans/" in a["file"]), None)
                if scan_file is None:
                    continue
                scan_id = Path(scan_file).stem
                self.act("inspect_scan", {"doc_id": scan_id},
                         self.pick(SCAN_OPEN) + " " + self.pick(SCAN_TXT.get(cls, GENERIC_BOOK)))
                rid = self._last_receipt()
                if rid:
                    rids.append(rid)
                # scan classes also carry a SPED-side anchor (e.g. the C100);
                # back it with one targeted query so every citation verifies
                for a in anchors:
                    if "scans/" in a["file"] or not a.get("key"):
                        continue
                    sql = anchor_sql(a)
                    if sql:
                        self.act("sql_query", {"sql": sql}, self.pick(BOOK_OPEN))
                        rid = self._last_receipt()
                        if rid:
                            rids.append(rid)
                self.act("flag_finding",
                         {"defect_class": cls, "citations": anchors,
                          "detail": self.pick(SCAN_TXT.get(cls, GENERIC_BOOK)),
                          "receipt_ids": rids},
                         "Registrando o achado com a evidência do scan.")
            else:
                for a in anchors:
                    sql = anchor_sql(a)
                    if not sql:
                        continue
                    self.act("sql_query", {"sql": sql}, self.pick(BOOK_OPEN))
                    rid = self._last_receipt()
                    if rid:
                        rids.append(rid)
                self.act("flag_finding",
                         {"defect_class": cls, "citations": anchors,
                          "detail": self.pick(BOOK_TXT.get(cls, GENERIC_BOOK)),
                          "receipt_ids": rids},
                         "Achado confirmado — travando no ledger com as citações.")

        # 3. submit
        if not ordered and not defects:
            self.act("sql_query",
                     {"sql": "SELECT num_lcto, cod_cta, vl_dc, hist FROM ecd_i250 "
                             "WHERE cod_cta LIKE '9.%' OR hist LIKE '%transit%' LIMIT 5"},
                     "Verificando contas transitórias e achados fora do padrão antes de encerrar.")
        self.act("submit", {}, self.pick(SUBMIT_TXT))
        return self.env.result().model_dump()

    def _last_receipt(self) -> str | None:
        ids = sorted(self.env.ledger.receipts.keys(),
                     key=lambda r: int(r.split("_")[1]))
        return ids[-1] if ids else None


def main(target: int = 160, seeds: list[int] | None = None) -> None:
    seeds = seeds or (list(range(301, 451)) + list(range(451, 466)))
    TRAIN_POOL.mkdir(parents=True, exist_ok=True)
    stats = {"admitted": 0, "rejected_fp": 0, "rejected_len": 0,
             "rejected_fn_all": 0, "clean_negatives": 0, "worlds": 0}
    out_rows = []
    if OUT.exists():
        out_rows = [json.loads(l) for l in OUT.read_text().splitlines() if l.strip()]
    done = {r["seed"] for r in out_rows}
    for seed in seeds:
        if len(out_rows) >= target:
            break
        if seed in done:
            continue
        d = TRAIN_POOL / f"seed{seed}"
        if not (d / "world.json").exists():
            # seeds 451+ are the clean-negative slice: no defects injected —
            # the trace teaches negative commitment (survey, sample, submit)
            cl = [] if seed >= 451 else None
            emit(build_world(seed, defect_classes=cl), d, scan_noise="clean")
        stats["worlds"] += 1
        ex = ExpertAudit(seed, d)
        res = ex.run()
        defects = json.loads((d / "defects.json").read_text())
        manifest = json.loads((d / "world.json").read_text())
        receita = Decimal(manifest["truth_fields"]["receita_bruta"])
        s = score(defects, res["findings"], receita, "neutral")
        est = token_est(ex.messages)
        if s["fp"] > 0:
            stats["rejected_fp"] += 1
            print(f"seed{seed}: rejected ({s['fp']} fp) — expert bug, investigate")
            continue
        if est > 3500:
            stats["rejected_len"] += 1
            print(f"seed{seed}: rejected (~{est} tokens)")
            continue
        if defects and s["fn"] > 0:
            stats["rejected_fn_all"] += 1
            print(f"seed{seed}: rejected (fn{s['fn']} — incomplete expert trace)")
            continue
        if not defects:
            stats["clean_negatives"] += 1
        row = {"seed": seed, "messages": ex.messages, "n_calls": ex.call_n,
               "est_tokens": est, "tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
               "loss": s["expected_loss_brl"], "n_defects": len(defects)}
        out_rows.append(row)
        stats["admitted"] += 1
        print(f"seed{seed}: admitted tp{s['tp']} fn{s['fn']} ~{est}tok {ex.call_n}calls")
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out_rows))
    REPORT.write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats))


if __name__ == "__main__":
    tgt = 160
    if "--target" in sys.argv:
        tgt = int(sys.argv[sys.argv.index("--target") + 1])
    main(target=tgt)
