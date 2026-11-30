"""`auditoria` environment — in-process reference implementation.

The HTTP server wrapper (OpenEnv-style reset/step/state) is a thin layer over
this class, added when the farm needs it; the episode semantics live here.

v1 `AuditoriaEnv` is frozen for apples-to-apples ablation. v2
`AuditoriaEnvV2` adds the mandatory deterministic pre-pass, the read-only SQL
index, the scan/OCR surface and the fail-closed Trust Ledger.
"""

from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path

from .schema import Action, EpisodeResult, Finding, Observation

TOOL_BUDGET = int(os.environ.get("MALHA_TOOL_BUDGET", "60"))
TOOL_BUDGET_V2 = int(os.environ.get("MALHA_TOOL_BUDGET_V2", "25"))

# engine rules whose output is an assist WARNING, not a locked finding —
# the agent must adjudicate them with evidence (L3_assist classes).
ASSIST_RULES = {"MALHA-SEQ-GAP"}

# v2 pre-pass rule sets (prereg-v3 §3). `malha_rules` is the v2.0/v2.1
# pre-pass and stays the default; the two book4 sets add the committed
# deterministic floors' extra findings (eval/arms.py) to the locked baseline.
PREPASS_RULESETS = ("malha_rules", "malha_rules_book4", "ocr_rules_book4")


class AuditoriaEnv:
    def __init__(self, world_dir: str | Path, arm: str = "manual"):
        self.dir = Path(world_dir)
        self.arm = arm
        self.manifest = json.loads((self.dir / "world.json").read_text())
        self.findings: list[Finding] = []
        self.n_calls = 0
        self.done = False

    # ---- file access (agent-visible surface only) ----
    def _visible_files(self) -> list[str]:
        return sorted(
            p.relative_to(self.dir).as_posix()
            for p in self.dir.rglob("*")
            if p.is_file() and "truth" not in p.parts and p.name not in {"defects.json", "world.json"}
        )

    def _read(self, rel: str) -> str:
        p = (self.dir / rel).resolve()
        root = self.dir.resolve()
        if not p.is_relative_to(root) or "truth" in p.parts \
                or p.name in {"defects.json", "world.json"} or not p.is_file():
            raise PermissionError(f"{rel} is not part of the agent-visible filing set")
        return p.read_text()

    # ---- tools ----
    def reset(self) -> dict:
        return {
            "world_id": self.manifest["world_id"],
            "files": self._visible_files(),
            "task": "auditoria",
            "instruction": ("Audite o conjunto de escriturações. Produza findings com "
                            "defect_class e citations (file/record/key). Orçamento de "
                            f"{TOOL_BUDGET} chamadas de ferramenta."),
        }

    def step(self, action: Action) -> Observation:
        if self.done:
            return Observation(ok=False, result="episode is over")
        self.n_calls += 1
        if self.n_calls > TOOL_BUDGET:
            self.done = True
            return Observation(ok=False, result="tool budget exhausted; episode closed")
        try:
            if action.kind == "list_records":
                reg = action.args.get("record", "")
                out = []
                for fname in ("ecd.txt", "efd_contrib.txt"):
                    for i, ln in enumerate(self._read(fname).splitlines(), 1):
                        if ln.startswith(f"|{reg}|") if reg else ln.startswith("|"):
                            out.append(f"{fname}:{i}:{ln[:120]}")
                return Observation(ok=True, result="\n".join(out[:200]))
            if action.kind == "query_records":
                fname = action.args["file"]
                field_idx = int(action.args["field_index"])
                op, val = action.args.get("op", "eq"), action.args["value"]
                hits = []
                for i, ln in enumerate(self._read(fname).splitlines(), 1):
                    parts = ln.strip("|").split("|")
                    if parts[0] != action.args["record"]:
                        continue
                    got = parts[field_idx] if field_idx < len(parts) else ""
                    if (op == "eq" and got == val) or (op == "ne" and got != val) \
                            or (op == "contains" and val in got):
                        hits.append(f"{fname}:{i}:{ln[:200]}")
                return Observation(ok=True, result="\n".join(hits[:200]) or "no rows")
            if action.kind == "read_document":
                return Observation(ok=True, result=self._read(action.args["path"])[:4000])
            if action.kind == "run_check":
                from ..engine import invariants, layout, malha
                ecd = self._read("ecd.txt")
                efd = self._read("efd_contrib.txt")
                postings = self._read("postings.jsonl")
                layer = action.args.get("layer", "all")
                fs = []
                if layer in ("L1", "all"):
                    fs += layout.run(ecd, efd)
                if layer in ("L2", "all"):
                    fs += invariants.run(ecd)
                if layer in ("L3", "all"):
                    fs += malha.run(ecd, efd, postings)
                return Observation(ok=True, result=json.dumps(fs, default=str, indent=1))
            if action.kind == "flag_finding":
                f = Finding(**action.args)
                self.findings.append(f)
                return Observation(ok=True, result=f"finding {len(self.findings)} recorded")
            if action.kind == "submit":
                self.done = True
                return Observation(ok=True, result="submitted")
        except (PermissionError, KeyError, ValueError) as e:
            return Observation(ok=False, result=str(e))
        return Observation(ok=False, result=f"unknown action {action.kind}")

    def result(self) -> EpisodeResult:
        return EpisodeResult(world_id=self.manifest["world_id"], arm=self.arm,
                             findings=self.findings, n_tool_calls=self.n_calls,
                             submitted=self.done)


def scripted_flag_everything(env: AuditoriaEnv, taxonomy: list[str]) -> EpisodeResult:
    env.reset()
    for cls in taxonomy:
        env.step(Action(kind="flag_finding", args={
            "defect_class": cls,
            "citations": [{"file": "ecd.txt", "record": "0000", "key": ""}],
            "detail": "flag_everything floor"}))
    env.step(Action(kind="submit"))
    return env.result()


def scripted_malha_rules(env: AuditoriaEnv) -> EpisodeResult:
    """The deterministic arm: run the engine and flag every finding."""
    env.reset()
    from ..oracle.oracle import _class_of
    obs = env.step(Action(kind="run_check", args={"layer": "all"}))
    for f in json.loads(obs.result):
        env.step(Action(kind="flag_finding", args={
            "defect_class": _class_of(f["rule_id"]) or f["rule_id"],
            "citations": [{"file": f.get("file", "ecd.txt"),
                           "record": f.get("record", "?"),
                           "key": f.get("key", ""), "line": f.get("line")}],
            "detail": f"{f['rule_id']}: {f.get('detail', '')}"}))
    env.step(Action(kind="submit"))
    return env.result()


def scripted_file_as_is(env: AuditoriaEnv) -> EpisodeResult:
    env.reset()
    env.step(Action(kind="submit"))
    return env.result()


def scripted_stratified_random(env: AuditoriaEnv, taxonomy: list[str], seed: int) -> EpisodeResult:
    rng = random.Random(seed)
    env.reset()
    for cls in taxonomy:
        if rng.random() < 0.3:
            env.step(Action(kind="flag_finding", args={
                "defect_class": cls,
                "citations": [{"file": "ecd.txt", "record": "0000", "key": ""}],
                "detail": "stratified_random floor"}))
    env.step(Action(kind="submit"))
    return env.result()


# =====================================================================
# v2 — Trust-Ledger environment (v1 above stays frozen for ablation)
# =====================================================================

from ..ledger import TrustLedger, digest_visible_files, is_duplicate, verify_flag
from .sql_index import TABLE_ORIGIN, build_index, format_rows, run_query, schema_text

V2_INSTRUCTION = """Audite o conjunto de escriturações SPED (ECD + EFD-Contribuições + NF-e + lançamentos{scan_note}).

A camada determinística já rodou ANTES do episódio: os findings abaixo estão
travados no ledger (não os repita — duplicatas são rejeitadas):
{baseline}

{warnings}

Sua tarefa é o que a camada determinística NÃO vê: defectos substantivos —
natureza da despesa, competência por documento físico, crédito indevido pela
descrição real do item — e a adjudicação dos warnings abertos.

Orçamento: {budget} chamadas. Tabelas SQL: ecd_i200/i250 (lançamentos),
efd_c100/c170 (docs+itens), efd_0150 (participantes), efd_m200/m600 (apuração),
postings, nfe_xml{ocr_tables}. Datas DDMMYYYY texto; valores REAL.
flag_finding exige receipt_ids cobrindo o record+key citado — sem receipt,
rejeitado.

Classes: unbalanced_entry, coa_referencial_gap, j100_vs_i155_break,
duplicate_posting, unrecorded_nfe, nfe_value_mismatch, apuracao_vs_dre,
participant_master_break, cutoff_violation, pis_cofins_ineligible_credit,
transitoria_parking, expense_personal_mixed, layout_violation,
control_total_forgery, sequence_gap{scan_classes}."""


class AuditoriaEnvV2:
    """v2 episode: mandatory deterministic pre-pass outside the tool budget,
    SQL/OCR analytical surface, fail-closed ledger verification on findings."""

    def __init__(self, world_dir: str | Path, arm: str = "manual",
                 enforce_ledger: bool = True, prepass: str = "malha_rules"):
        if prepass not in PREPASS_RULESETS:
            raise ValueError(f"unknown prepass {prepass!r}; one of {PREPASS_RULESETS}")
        self.dir = Path(world_dir)
        self.arm = arm
        self.enforce_ledger = enforce_ledger
        self.prepass = prepass
        self.manifest = json.loads((self.dir / "world.json").read_text())
        self.agent_findings: list[Finding] = []
        self.n_calls = 0
        self.done = False
        self.ledger = TrustLedger()
        self.baseline_findings: list[dict] = []
        self.confirmed_warnings: list[dict] = []
        self._db = None
        self._reset_done = False

    # ---- file access (same visible surface as v1) ----
    def _visible_files(self) -> list[str]:
        return sorted(
            p.relative_to(self.dir).as_posix()
            for p in self.dir.rglob("*")
            if p.is_file() and "truth" not in p.parts and p.name not in {"defects.json", "world.json"}
        )

    def _read(self, rel: str) -> str:
        p = (self.dir / rel).resolve()
        root = self.dir.resolve()
        if not p.is_relative_to(root) or "truth" in p.parts \
                or p.name in {"defects.json", "world.json"} or not p.is_file():
            raise PermissionError(f"{rel} is not part of the agent-visible filing set")
        return p.read_text()

    # ---- reset: the deterministic pre-pass, outside the agent budget ----
    def reset(self) -> dict:
        from ..engine import invariants, layout, malha
        from ..oracle.oracle import _class_of

        files = self._visible_files()
        self.ledger.genesis(digest_visible_files(self.dir, files))
        self._db = build_index(self.dir)

        ecd = self._read("ecd.txt")
        efd = self._read("efd_contrib.txt")
        postings = self._read("postings.jsonl")
        raw = []
        raw += layout.run(ecd, efd)
        raw += invariants.run(ecd)
        raw += malha.run(ecd, efd, postings)

        baseline, seen = [], set()
        for f in raw:
            cls = _class_of(f["rule_id"])
            f2 = {**f, "defect_class": cls}
            if f["rule_id"] in ASSIST_RULES:
                self.ledger.add_warning(f2)
                continue
            sig = (f["rule_id"], f.get("record", ""), f.get("key", ""))
            if sig in seen:
                continue
            seen.add(sig)
            baseline.append(f2)
        baseline += self._prepass_extras(baseline)
        self.baseline_findings = baseline
        self.ledger.commit_baseline(baseline)
        self._reset_done = True

        bl = "\n".join(
            f"  - {f.get('defect_class') or f['rule_id']}: {f.get('record')}"
            f" key={f.get('key', '')} — {f.get('detail', '')[:80]}"
            for f in baseline) or "  (nenhum — camada determinística limpa)"
        wl = "\n".join(
            f"  - {w['warning_id']}: {w.get('defect_class') or w['rule_id']}: "
            f"{w.get('record')} key={w.get('key', '')} — {w.get('detail', '')[:80]}"
            for w in self.ledger.warnings.values())
        warnings_txt = ("Warnings abertos aguardando adjudicação:\n" + wl) if wl \
            else "Sem warnings abertos."
        scans = sorted(p.stem for p in (self.dir / "docs" / "ocr").glob("*.json")) \
            if (self.dir / "docs" / "ocr").is_dir() else []
        scan_note = " + documentos escaneados (OCR)" if scans else ""
        ocr_note = "/OCR" if scans else ""
        ocr_tables = ", ocr_docs, ocr_spans" if scans else ""
        scan_classes = (", scan_personal_expense, scan_cutoff_delivery, "
                        "scan_value_alteration, scan_ineligible_credit_desc") if scans else ""
        instruction = V2_INSTRUCTION.format(
            baseline=bl, warnings=warnings_txt, budget=TOOL_BUDGET_V2,
            scan_note=scan_note, ocr_note=ocr_note, ocr_tables=ocr_tables,
            scan_classes=scan_classes)
        if scans:
            instruction += ("\n\nDocumentos escaneados disponíveis: "
                            + ", ".join(scans))
        return {
            "world_id": self.manifest["world_id"],
            "files": files,
            "task": "auditoria",
            "schema": schema_text(self._db),
            "instruction": instruction,
            "n_baseline": len(baseline),
            "prepass": self.prepass,
            "n_warnings": len(self.ledger.warnings),
        }

    def _prepass_extras(self, baseline: list[dict]) -> list[dict]:
        """Findings the selected book4 rule set adds over `malha_rules`,
        locked into the baseline outside the tool budget.

        The rules are the committed scripted floors, called unchanged
        (`eval.arms._book4_findings`, `eval.arms.scripted_ocr_rules`); they
        read agent-visible artifacts only. Engine findings are NOT taken from
        the floor run: the v2 pre-pass above already holds them, with assist
        rules kept as warnings for adjudication."""
        if self.prepass == "malha_rules":
            return []
        from ..eval import arms as _arms

        extra = list(_arms._book4_findings(self.dir))
        if self.prepass == "ocr_rules_book4":
            floor = _arms.scripted_ocr_rules(AuditoriaEnv(self.dir, arm=self.prepass), self.dir)
            extra += [f for f in floor.findings if (f.detail or "").startswith("ocr_rules:")]
        have = {(f.get("defect_class") or "", f.get("record") or "", f.get("key") or "")
                for f in baseline}
        out = []
        for f in extra:
            c = f.citations[0]
            sig = (f.defect_class, c.record, c.key or "")
            if sig in have:
                continue
            have.add(sig)
            source = "ocr_rules" if (f.detail or "").startswith("ocr_rules:") else "book4"
            out.append({"rule_id": "PREPASS-OCR-RULES" if source == "ocr_rules" else "PREPASS-BOOK4",
                        "defect_class": f.defect_class, "file": c.file,
                        "record": c.record, "key": c.key or "", "line": c.line,
                        "detail": f.detail or "", "source": source})
        return out

    # ---- tools ----
    def step(self, action: Action) -> Observation:
        if self.done:
            return Observation(ok=False, result="episode is over")
        if not self._reset_done:
            return Observation(ok=False, result="call reset() first")
        self.n_calls += 1
        if self.n_calls > TOOL_BUDGET_V2:
            self.done = True
            return Observation(ok=False, result="tool budget exhausted; episode closed")
        try:
            handlers = {"sql_query": self._t_sql, "read_document": self._t_read_document,
                        "inspect_scan": self._t_inspect_scan, "ledger_summary": lambda _a: self._t_ledger_summary(),
                        "flag_finding": self._t_flag, "adjudicate_warning": self._t_adjudicate}
            if action.kind == "submit":
                self.ledger.seal()
                self.done = True
                return Observation(ok=True, result="submitted")
            if action.kind in handlers:
                obs = handlers[action.kind](action)
                return self._pace(obs, action.kind)
        except (PermissionError, KeyError, ValueError) as e:
            return Observation(ok=False, result=str(e))
        return Observation(ok=False, result=f"unknown action {action.kind}")

    def _pace(self, obs: Observation, kind: str) -> Observation:
        """Budget pacing + commitment pressure on every observation (v2 smoke
        diagnostic: agents explored 26 calls without a single flag attempt)."""
        remaining = TOOL_BUDGET_V2 - self.n_calls
        pace = f"\n[orçamento: {remaining} chamadas restantes]"
        if kind != "flag_finding" and not self.agent_findings and remaining <= 12:
            pace += (" ATENÇÃO: você ainda não registrou nenhum finding. Flage "
                     "incrementalmente assim que tiver evidência — auditoria sem "
                     "finding é auditoria falha. flag_finding AGORA se houver suspeita.")
        elif not self.agent_findings and remaining <= 18:
            pace += " Lembrete: flage findings incrementalmente; não acumule exploração."
        obs.result += pace
        return obs

    def _t_sql(self, action: Action) -> Observation:
        sql = action.args.get("sql", "")
        limit = int(action.args.get("limit", 50))
        cols, rows, err = run_query(self._db, sql, limit)
        if err:
            return Observation(ok=False, result=err)
        payload_rows = [dict(zip(cols, r)) for r in rows]
        rcpt = self.ledger.mint_receipt(
            "sql_query", sql,
            sorted({TABLE_ORIGIN[t][0] for t in
                    {x.lower() for x in
                     re.findall(r"\b(?:from|join)\s+\"?([a-zA-Z_][a-z0-9_]*)\"?",
                                sql, re.IGNORECASE)}
                    if t in TABLE_ORIGIN}) or ["ecd.txt"],
            payload_rows,
            observed_records=self._observed_records(cols, rows, sql))
        body = format_rows(cols, rows)
        return Observation(ok=True, result=f"{body}\n\nreceipt_id: {rcpt.receipt_id}")

    def _observed_records(self, cols: list[str], rows: list[tuple], sql: str) -> list[dict]:
        tables = sorted({t.lower() for t in
                         re.findall(r"\b(?:from|join)\s+\"?([a-zA-Z_][a-z0-9_]*)\"?",
                                    sql, re.IGNORECASE)})
        observed = []
        key_idx = [(i, c) for i, c in enumerate(cols) if c in
                   ("num_lcto", "num_doc", "doc_id", "cod_part", "cod_cta", "cod_agl")]
        line_idx = cols.index("line_no") if "line_no" in cols else None
        for row in rows:
            line_no = None
            if line_idx is not None and row[line_idx] is not None:
                line_no = int(row[line_idx])
            for t in tables:
                origin = TABLE_ORIGIN.get(t)
                if origin is None:
                    continue
                keys = [str(row[i]) for i, _c in key_idx
                        if row[i] is not None and str(row[i]) != ""]
                if keys:
                    observed.append({"file": origin[0], "record": origin[1],
                                     "key": keys[0], "line": line_no})
        return observed

    def _t_read_document(self, action: Action) -> Observation:
        path = action.args["path"]
        offset = int(action.args.get("offset", 0))
        limit = min(int(action.args.get("limit", 4000)), 4000)
        text = self._read(path)
        slice_ = text[offset:offset + limit]
        observed = []
        keycols = {"I200": 0, "I250": None, "C100": 6, "0150": 0}
        rec_by_file = {"ecd.txt": "I250", "efd_contrib.txt": "C100"}
        for ln in slice_.splitlines():
            if not ln.startswith("|"):
                continue
            parts = ln.strip("|").split("|")
            reg = parts[0]
            ki = keycols.get(reg)
            if ki is not None and len(parts) > ki + 1:
                observed.append({"file": path, "record": reg,
                                 "key": parts[ki + 1], "line": None})
        if not observed and path in rec_by_file:
            observed.append({"file": path, "record": rec_by_file[path], "key": ""})
        payload = {"path": path, "offset": offset, "text": slice_}
        rcpt = self.ledger.mint_receipt("read_document",
                                        f"{path}[{offset}:{offset + limit}]",
                                        [path], payload, observed_records=observed)
        return Observation(ok=True,
                           result=f"{slice_}\n\nreceipt_id: {rcpt.receipt_id}")

    def _t_inspect_scan(self, action: Action) -> Observation:
        doc_id = action.args["doc_id"]
        if "/" in doc_id or "\\" in doc_id or doc_id in {".", ".."}:
            return Observation(ok=False, result="invalid doc_id")
        page = int(action.args.get("page", 1))
        bbox = action.args.get("bbox")
        ocr_path = self.dir / "docs" / "ocr" / f"{doc_id}.json"
        if not ocr_path.exists():
            return Observation(ok=False,
                               result=f"no scan data for doc_id={doc_id} — "
                                      f"check the scan list in the episode brief")
        doc = json.loads(ocr_path.read_text())
        spans = [s for s in doc.get("spans", []) if s.get("page", 1) == page]
        if bbox:
            x0, y0, x1, y1 = bbox
            spans = [s for s in spans
                     if s["bbox"][0] < x1 and s["bbox"][2] > x0
                     and s["bbox"][1] < y1 and s["bbox"][3] > y0]
        lines = [f"[{s['span_id']}] ({s['bbox']}) conf={s['conf']:.2f} {s['text']}"
                 for s in spans]
        body = (f"scan {doc_id} ({doc.get('doc_type', '?')}) page {page}"
                f" — {len(spans)} spans, mean_conf={doc.get('mean_conf', 0):.2f}\n"
                + "\n".join(lines))[:3800]
        rel = doc.get("rel_path", f"docs/scans/{doc_id}.png")
        observed = [{"file": rel, "record": "OCR", "key": doc_id}]
        payload = {"doc_id": doc_id, "page": page, "spans": spans,
                   "full_text_page": "\n".join(s["text"] for s in spans)}
        rcpt = self.ledger.mint_receipt("inspect_scan",
                                        f"{doc_id} page={page} bbox={bbox}",
                                        [rel, f"docs/ocr/{doc_id}.json"],
                                        payload, observed_records=observed)
        return Observation(ok=True, result=f"{body}\n\nreceipt_id: {rcpt.receipt_id}")

    def _t_ledger_summary(self) -> Observation:
        bl = [{"defect_class": f.get("defect_class"), "record": f.get("record"),
               "key": f.get("key", "")} for f in self.baseline_findings]
        wl = [{"warning_id": w["warning_id"], "record": w.get("record"),
               "key": w.get("key", ""), "status": w["status"]}
              for w in self.ledger.warnings.values()]
        out = {"baseline_findings": bl, "warnings": wl,
               "receipts": sorted(self.ledger.receipts),
               "n_agent_findings": len(self.agent_findings),
               "n_rejected": self.ledger.n_rejected(),
               "tool_calls_left": TOOL_BUDGET_V2 - self.n_calls}
        return Observation(ok=True, result=json.dumps(out, ensure_ascii=False, indent=1))

    def _t_flag(self, action: Action) -> Observation:
        args = dict(action.args)
        receipt_ids = list(args.pop("receipt_ids", []) or [])
        f = Finding(**{k: v for k, v in args.items() if k in
                       ("defect_class", "citations", "detail")})
        citations = [c.model_dump() for c in f.citations]
        if is_duplicate(self.ledger, f.defect_class, citations):
            return Observation(
                ok=True, result="ALREADY_COMMITTED: finding already locked in the "
                                "ledger — no duplicate recorded")
        if self.enforce_ledger:
            ok, reason = verify_flag(self.ledger, f.defect_class, citations, receipt_ids)
            if not ok:
                self.ledger.commit_rejected(
                    {"defect_class": f.defect_class, "citations": citations,
                     "detail": f.detail}, receipt_ids, reason)
                return Observation(ok=False, result=reason)
        f.receipt_ids = receipt_ids
        self.agent_findings.append(f)
        self.ledger.commit_agent_finding(
            {"defect_class": f.defect_class, "citations": citations,
             "detail": f.detail}, receipt_ids)
        return Observation(ok=True,
                           result=f"finding {len(self.agent_findings)} recorded "
                                  f"(ledger-verified)")

    def scan_image_b64(self, doc_id: str, bbox: list[int] | None = None,
                       max_dim: int = 1200) -> str | None:
        """Return base64-encoded PNG of a visible scan (cropped to bbox if
        given) for true VLM arms. Never reads truth/."""
        import base64
        import io

        from PIL import Image

        ocr_path = self.dir / "docs" / "ocr" / f"{doc_id}.json"
        if not ocr_path.exists():
            return None
        doc = json.loads(ocr_path.read_text())
        rel = doc.get("rel_path", f"docs/scans/{doc_id}.png")
        p = (self.dir / rel).resolve()
        if not str(p).startswith(str(self.dir.resolve())) or "truth" in p.parts or not p.is_file():
            return None
        img = Image.open(p)
        if bbox and len(bbox) == 4:
            x0, y0, x1, y1 = [int(v) for v in bbox]
            pad = 24
            box = (max(0, x0 - pad), max(0, y0 - pad),
                   min(img.width, x1 + pad), min(img.height, y1 + pad))
            if box[2] > box[0] and box[3] > box[1]:
                img = img.crop(box)
        if max(img.width, img.height) > max_dim:
            img.thumbnail((max_dim, max_dim))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")

    def _t_adjudicate(self, action: Action) -> Observation:
        wid = action.args.get("warning_id") or action.args.get("finding_id")
        if not wid:
            return Observation(ok=False, result="adjudicate_warning requires warning_id")
        raw_verdict = str(action.args.get("verdict", "")).lower().strip()
        verdict_map = {"confirm": "confirm", "confirmed": "confirm",
                       "dismiss": "dismiss", "benign": "dismiss"}
        verdict = verdict_map.get(raw_verdict, "")
        receipt_ids = list(action.args.get("receipt_ids", []) or [])
        rationale = action.args.get("rationale") or action.args.get("detail") or ""
        if verdict not in ("confirm", "dismiss"):
            return Observation(ok=False, result="verdict must be 'confirm' or 'dismiss'")
        w = self.ledger.warnings.get(wid)
        if w is None:
            return Observation(ok=False, result=f"unknown warning {wid}")
        if w["status"] != "open":
            return Observation(ok=False, result=f"warning {wid} already {w['status']}")
        missing = [r for r in receipt_ids if r not in self.ledger.receipts]
        if missing or not receipt_ids:
            return Observation(ok=False, result="adjudication requires receipt_ids "
                                                "minted in this episode")
        self.ledger.adjudicate(wid, verdict, receipt_ids, rationale)
        if verdict == "confirm":
            self.confirmed_warnings.append(w)
            return Observation(ok=True, result=f"warning {wid} confirmed as finding")
        return Observation(ok=True, result=f"warning {wid} dismissed")

    # ---- result: baseline + confirmed warnings + agent findings ----
    def result(self) -> EpisodeResult:
        findings: list[Finding] = []
        for f in self.baseline_findings:
            if not f.get("defect_class"):
                continue
            findings.append(Finding(
                defect_class=f["defect_class"],
                citations=[{"file": f.get("file", "ecd.txt"),
                            "record": f.get("record", "?"),
                            "key": f.get("key", "") or "",
                            "line": f.get("line")}],
                detail=f"{f['rule_id']}: {f.get('detail', '')}"))
        for w in self.confirmed_warnings:
            if not w.get("defect_class"):
                continue
            findings.append(Finding(
                defect_class=w["defect_class"],
                citations=[{"file": w.get("file", "ecd.txt"),
                            "record": w.get("record", "?"),
                            "key": w.get("key", "") or "",
                            "line": w.get("line")}],
                detail=f"adjudicated {w['warning_id']}: {w.get('detail', '')}"))
        findings.extend(self.agent_findings)
        return EpisodeResult(world_id=self.manifest["world_id"], arm=self.arm,
                             findings=findings, n_tool_calls=self.n_calls,
                             submitted=self.done,
                             n_rejected=self.ledger.n_rejected())

    def export_ledger(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(self.ledger.to_jsonl())
