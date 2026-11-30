# `malha` v2 — Engineering & Research Plan
**Deterministic-First Trust Ledger, Analytical Tool Surface, OCR Document Layer, and Horizon-Compressed 8B RLVR**

> **Handoff status:** Ready for execution by an autonomous engineering agent.
> **Governing rules:** Read `AGENTS.md`, `CONTRACTS.md`, and `docs/DECISIONS.md` before touching any file. **Never edit frozen v1 files** (`CONTRACTS.md`, `PRE-REGISTRATION.md`, v1 result artifacts). All v2 changes bump `GEN_VERSION` to `"2.0"`, land behind a new `PRE-REGISTRATION-V2.md` tagged `prereg-v2`, and append dated entries (`D025+`) to `docs/DECISIONS.md`.

---

## 0. Why v2 Exists (Diagnosed v1 Bottlenecks)

v1 (`paper/malha.tex`, `D016`–`D024`) established four empirical facts:
1. **Pagination bottleneck:** `AuditoriaEnv` (`src/malha/env/env.py`) truncates `list_records` at 200 lines, `read_document` at 4,000 chars, and limits `query_records` to single-field filters. Almost every `gemini-hydrogen` miss ended at 61/60 tool calls with zero findings—measuring pagination stamina rather than accounting judgment.
2. **Voluntary `run_check` leaks reliability:** Exposing `run_check` as an optional tool did not prevent frontier models from dropping 42–47% of engine-detectable defects. By contrast, a post-hoc union (`malha_rules ∪ gemini-hydrogen`) cut neutral expected loss by **44.5%** (`9,139.73 → 5,072.94` BRL/ep, 95% CI `[−6,230.57, −2,257.20]`).
3. **Clean-text substantive defects are still codifiable in principle:** Because all v1 source documents are clean XML/CSV/SPED text, even substantive defects (`expense_personal_mixed`, `cutoff_violation`) can in principle be captured by deterministic heuristics. True uncodifiable judgment lives in unstructured/scanned documents.
4. **8B SFT→GRPO collapsed from horizon mismatch + sparse terminal reward:** Frontier trajectories average 15k–27k tokens while T4 eval/GRPO truncated at `MAX_CTX = 6144` / `2048`. SFT learned only opening `list_records` loops (`0` findings on all 5 seeds; `17,184.79` BRL vs. base `11,409.76` BRL), collapsing outcome variance to `reward_std = 0.0` so GRPO could not start.

**v2 fixes all four structurally** while preserving every v1 invariant: seed-determinism, cents-exact `Decimal` BRL arithmetic, Lei 8.218/1991 art. 12 pricing, programmatic recomputation oracle (never reading `truth/defects.json`), and `99.xxx.xxx` synthetic CNPJs.

---

## 1. Architecture Overview

```text
[World Generator v2 (seed-deterministic)]
  ├─ SPED files (ecd.txt, efd_contrib.txt) + postings.jsonl + docs/nfe/*.xml
  └─ Rendered Scans (docs/scans/*.png: DANFE, NFS-e, receipts, delivery canhotos)
        │
        ▼  (SHA-256 content-addressed manifest)
[Pre-Episode Deterministic Layer — OUTSIDE agent tool budget]
  ├─ malha_rules (L1–L3) ──► commits locked baseline findings to Trust Ledger
  ├─ SQL/DuckDB Read-Only Index (parsed SPED + XML + OCR tables)
  └─ OCR Extractor (cached per world/noise-level: doc_sha256, page, bbox, text, conf)
        │
        ▼
[Trust Ledger (src/malha/ledger/)]  ◄── append-only, SHA-256 hash-chained
  ├─ Mints a signed `receipt_id` for every sql_query / read_document / inspect_scan
  └─ Enforces FAIL-CLOSED `flag_finding()`: rejects any citation not backed by receipts
        │
        ▼
[Agent Tool Loop (v2, TOOL_BUDGET = 25, ~2–4k tokens/episode)]
  └─ Spends 100% of budget on substantive + multimodal OCR defects & L3_assist warnings
        │
        ▼
[Programmatic Oracle + Statutory Loss Scorer (Lei 8.218/1991 art. 12)]
```

### Module Ownership Map (extends `CONTRACTS.md`)

| Path | Responsibility |
|---|---|
| `src/malha/ledger/` *(new)* | Append-only hash-chained Trust Ledger, receipt minting, fail-closed citation verifier |
| `src/malha/ocr/` *(new)* | `OcrBackend` protocol, `MockPerfectOcr`, `TesseractOcr`/`PaddleOcr`, deterministic cache |
| `src/malha/forge/scans.py` *(new)* | Deterministic Pillow/ReportLab document renderer + seeded scan degradation |
| `src/malha/forge/defects.py` | Add 4 multimodal scan-based substantive classes (behind `GEN_VERSION="2.0"`) |
| `src/malha/env/sql_index.py` *(new)* | Read-only SQLite/DuckDB builder over visible SPED, XML, and OCR tables |
| `src/malha/env/env.py` | Add `AuditoriaEnvV2` (keeps v1 `AuditoriaEnv` intact for apples-to-apples ablation) |
| `src/malha/oracle/oracle.py` | Add programmatic artifact-recomputation checks for the 4 scan-based classes |
| `src/malha/eval/arms.py` | Add `ocr_rules` deterministic floor + `agent_v2_ledger` arm |
| `src/malha/model/` | Horizon-compressed SFT curation + ledger-shaped warm-up GRPO with dynamic sampling |

---

## 2. Workstream 1: The Trust Ledger (`src/malha/ledger/`)

### 2.1 Data Schema (`src/malha/ledger/schema.py`)

Every episode owns a `TrustLedger` instance initialized from the visible filing directory (never `truth/`).

```python
class ArtifactDigest(BaseModel):
    rel_path: str          # e.g., "ecd.txt", "docs/scans/RCPT-00014.png"
    sha256: str            # hex digest of raw bytes
    byte_len: int

class EvidenceReceipt(BaseModel):
    receipt_id: str        # deterministic monotonic id: "rcpt_0001", "rcpt_0002", ...
    tool: Literal["malha_rules", "sql_query", "read_document", "inspect_scan"]
    query_summary: str     # SQL text, file path + slice, or doc_id + bbox
    artifact_paths: list[str]
    payload_sha256: str    # SHA-256 of canonical JSON payload returned to agent
    # Structured searchable anchors extracted from the returned payload:
    observed_records: list[dict]  # [{"file": str, "record": str, "key": str, "line": int|None}]
    observed_tokens: list[str]    # normalized monetary values, CNPJs, doc numbers, dates

class LedgerEntry(BaseModel):
    seq: int
    prev_hash: str         # "0" * 64 for genesis
    entry_hash: str        # sha256(prev_hash || canonical_json(kind, payload))
    kind: Literal["genesis", "baseline_finding", "receipt", "agent_finding",
                  "rejected_finding", "adjudication", "seal"]
    payload: dict
```

### 2.2 Mandatory Deterministic Pre-Pass
On `AuditoriaEnvV2.reset()`:
1. Hash every visible file (`_visible_files()`) and append a `genesis` entry with the sorted `ArtifactDigest` list.
2. Execute `malha_rules` (`L1 layout`, `L2 invariants`, `L3 malha`, `L3 xml`) **before turn 1** (costing 0 agent tool calls).
3. Commit every engine finding as a `baseline_finding` entry in the ledger (`locked=True`, `source="malha_rules"`).
4. Include a compact summary of locked baseline findings in the initial user prompt so the agent knows what is already covered and focuses strictly on substantive classes and `L3_assist` warnings.

### 2.3 Fail-Closed Citation Verification (`src/malha/ledger/verifier.py`)
When the agent calls `flag_finding(defect_class, citations, receipt_ids, detail)`:
1. **Receipt existence check:** Every `rid` in `receipt_ids` must exist in `ledger.receipts`.
2. **Anchor containment check:** For each citation `c = {file, record, key}` in `citations`, at least one referenced receipt `r` must satisfy:
   - `c.file` is in `r.artifact_paths` (or matches a table derived from `c.file`), AND
   - `(c.record, c.key)` appears in `r.observed_records` **or** `c.key` appears in `r.observed_tokens` (for OCR/document receipts, `c.key` must match the receipt's `doc_id` / `num_doc` / extracted span).
3. **Deduplication check:** If an identical `(defect_class, record, key)` is already committed in `baseline_finding` or `agent_finding`, return `Observation(ok=True, result="ALREADY_COMMITTED: ...")` without creating a duplicate FP.
4. **Fail-closed action:** If check (1) or (2) fails:
   - Append a `rejected_finding` entry to the ledger (logged for diagnostics, **never** passed to the scorer).
   - Return `Observation(ok=False, result="UNBACKED_CITATION: cite a receipt_id from sql_query/read_document/inspect_scan that contains record=<R> key=<K>")`.
   - This directly eliminates `gemini-pro`-style hallucinated flag-spam before it incurs R$250/FP rework cost.

### 2.4 Episode Seal & Provenance Export
On `submit()`, append a `seal` entry with `root_hash = last.entry_hash`. Save `<traj_dir>/<world_id>_ep<k>_ledger.jsonl` alongside the trajectory. Every scored finding now carries an immutable proof chain:
`root_hash → agent_finding → receipt_id(s) → artifact_sha256 + (SPED line | OCR bbox)`.

### 2.5 Tests (`tests/test_ledger.py`)
- Hash-chain integrity test: mutating any byte of any prior entry fails `ledger.verify_chain()`.
- Determinism test: identical world + action sequence produces byte-identical `ledger.jsonl` and `root_hash`.
- Fail-closed test: `flag_finding` with fabricated `num_doc` or missing `receipt_id` is rejected (`ok=False`, `rejected_finding` incremented, `n_fp == 0`).
- Deduplication test: re-flagging a pre-committed `malha_rules` finding does not double-count or create an FP.

---

## 3. Workstream 2: Analytical Tool Surface (`src/malha/env/`)

### 3.1 Read-Only SQL Index (`src/malha/env/sql_index.py`)
Build an in-memory SQLite database (`sqlite3.connect(":memory:")` set to read-only via `PRAGMA query_only = ON` after load) deterministically from the visible filing set only (never `truth/`):

| Table | Source | Key Columns |
|---|---|---|
| `ecd_i050` | `ecd.txt` (`I050`) | `line_no, cod_cta, cta, cod_nat, ind_cta` |
| `ecd_i155` | `ecd.txt` (`I155`) | `line_no, mes, cod_cta, vl_sld_ini, vl_deb, vl_cred, vl_sld_fin` |
| `ecd_i200` | `ecd.txt` (`I200`) | `line_no, num_lcto, dt_lcto, vl_lcto, ind_lcto` |
| `ecd_i250` | `ecd.txt` (`I250`) | `line_no, num_lcto, cod_cta, vl_dc, ind_dc, hist, cod_part, num_arq` |
| `ecd_j100` | `ecd.txt` (`J100`) | `line_no, cod_agl, descr, vl_cta` |
| `ecd_j150` | `ecd.txt` (`J150`) | `line_no, cod_agl, descr, vl_cta` |
| `efd_0150` | `efd_contrib.txt` (`0150`) | `line_no, cod_part, nome, cnpj, ie` |
| `efd_c100` | `efd_contrib.txt` (`C100`) | `line_no, ind_oper, cod_part, num_doc, chv_nfe, dt_doc, vl_doc` |
| `efd_c170` | `efd_contrib.txt` (`C170`) | `line_no, num_doc, num_item, cfop, cst_pis, vl_bc_pis, vl_pis, vl_cofins` |
| `efd_m200` | `efd_contrib.txt` (`M200`) | `line_no, vl_tot_cont_nc_per, vl_tot_cred_desc, vl_tot_cont_dev` |
| `postings` | `postings.jsonl` | `num_lcto, dt_lcto, doc_id, vl_lcto, cod_cta, dc, vl, hist` |
| `nfe_xml` | `docs/nfe/*.xml` | `doc_id, num_doc, chv_nfe, dt_emi, cnpj_emit, vl_nf, cfops_json` |
| `ocr_docs` | `docs/ocr/*.json` | `doc_id, doc_type, rel_path, page_count, mean_conf, full_text` |
| `ocr_spans` | `docs/ocr/*.json` | `doc_id, page, span_id, x0, y0, x1, y1, text, conf` |

**Safety & determinism:**
- Enforce `SELECT`-only (reject `PRAGMA`, `ATTACH`, `INSERT`, `UPDATE`, `DELETE`, `DROP`, `;`-chained statements).
- Cap result rows at `limit <= 50` and cell length at `300` chars so tool observations stay compact (<2,500 chars).
- Automatically inspect returned columns (`num_lcto`, `num_doc`, `cod_part`, `cod_cta`, `doc_id`, `line_no`) to populate `EvidenceReceipt.observed_records` and `observed_tokens`.

### 3.2 v2 Tool Surface (`AuditoriaEnvV2`, `TOOL_BUDGET = 25`)
1. `sql_query(sql: str, limit: int = 50)` → executes read-only query, returns formatted rows + `receipt_id`.
2. `read_document(path: str, offset: int = 0, limit: int = 4000)` → reads visible text/XML file slice + `receipt_id`.
3. `inspect_scan(doc_id: str, page: int = 1, bbox: list[int] | None = None)` → returns structured OCR spans (and for VLM arms, attaches the cropped PNG bytes/base64) + `receipt_id`.
4. `ledger_summary()` → returns locked `malha_rules` findings + list of minted receipts so far.
5. `flag_finding(defect_class: str, citations: list[dict], receipt_ids: list[str], detail: str)` → verified fail-closed by `TrustLedger`.
6. `adjudicate_warning(finding_id: str, verdict: Literal["confirm", "dismiss"], receipt_ids: list[str], rationale: str)` → resolves `L3_assist` warnings.
7. `submit()` → seals the ledger and ends the episode.

**Expected token impact:** Checking all 4 substantive classes + inspecting flagged scans takes **4–10 SQL/OCR calls (~2,000–3,500 tokens total)** instead of 50–60 pagination calls (15k–27k tokens).

---

## 4. Workstream 3: Rendered-Document & OCR Layer (`src/malha/forge/scans.py`, `src/malha/ocr/`)

### 4.1 Deterministic Synthetic Document Rendering (`src/malha/forge/scans.py`)
Generate rendered PNG/PDF attachments for a deterministic subset of transactions per world (e.g., 15–25 source documents per world, always including the injected defect's document plus clean distractors):

| Document Type | Visual Layout | Key Fields Rendered |
|---|---|---|
| `danfe` | Brazilian DANFE header + chave de acesso + item table + totals | `CNPJ`, `num_doc`, `dt_emi`, `CFOP`, `item_desc`, `vl_total` |
| `nfse` | 3 distinct municipal layouts (SP, RJ, BH-inspired) | `prestador`, `tomador`, `discriminacao_servicos`, `vl_servicos` |
| `receipt` | Thermal/hotel/travel/restaurant receipt | `vendor`, `date`, `line_items`, `total`, `guest/cardholder` |
| `canhoto` | Detachable delivery slip with physical ink stamp box | `num_doc`, `RECEBEMOS EM: DD/MM/YYYY`, signature block |

**Determinism rule:** Bundle one open-source TTF font (e.g., `DejaVuSans.ttf` / `DejaVuSansMono.ttf`) inside `src/malha/data/fonts/` and seed Pillow/NumPy from the world RNG so identical seeds produce **byte-identical PNGs** across macOS and Linux (verified by `tests/test_determinism.py`).

### 4.2 Seeded Scan Degradation Regimes
Support three declared scan-quality profiles (parallel to the three `P(autuação)` regimes):
- `clean`: crisp 150 DPI render, no noise (control).
- `mild_scan`: slight rotation (`±1.5°`), light Gaussian noise, JPEG compression `Q=75`, faint stamp overlay.
- `noisy_scan`: rotation (`±3.0°`), salt-and-pepper speckles, low-contrast thermal fade, stamp overlapping a digit.

### 4.3 Pluggable OCR Layer (`src/malha/ocr/`)
Define a clean protocol:
```python
class OcrSpan(BaseModel):
    span_id: str
    page: int
    bbox: tuple[int, int, int, int]  # (x0, y0, x1, y1) in pixels
    text: str
    conf: float                      # 0.0..1.0

class OcrBackend(Protocol):
    name: str
    version: str
    def extract(self, image_path: Path) -> list[OcrSpan]: ...
```
Implement three backends:
1. `PerfectLayoutOcr`: reads the exact bounding boxes emitted at render time (1.00 confidence, 0% CER) — isolates agent reasoning from OCR noise.
2. `TesseractOcr` (via `pytesseract`, `lang="por"`, pinned config `--oem 1 --psm 6`): open-source baseline OCR with real Brazilian Portuguese + decimal-comma error patterns.
3. `VlmOcr` (optional arm): lets multimodal frontier models inspect `inspect_scan` image crops directly alongside OCR text to test **OCR-error recovery**.

**Caching rule:** Run OCR once during `malha generate --v2` and write `docs/ocr/<doc_id>.json` (including `backend_name`, `backend_version`, `image_sha256`, and `spans`). Evaluation episodes read the cached OCR JSON so rollouts are fast and reproducible.

### 4.4 Four New Multimodal Substantive Defect Classes (v2 Taxonomy: 19 Classes)
Add four classes to `REGISTRY` (keeping all 15 v1 classes untouched; v2 worlds draw e.g. `1 engine-detectable + 1 text-substantive + 1 scan-substantive` or `1 engine + 1 scan-substantive` per pre-registration):

| New Class ID | Where the Defect Lives | Why SPED Rules Are Blind | Pricing Basis (`loss.py`) |
|---|---|---|---|
| `scan_personal_expense` | Ledger `hist` says `"Hospedagem viagem técnica"`; scanned hotel/resort receipt lists `"Resort All-Inclusive Família + Parque Aquático"` | Ledger text and XML look 100% corporate | `substantive` |
| `scan_cutoff_delivery` | NF-e XML `dt_emi` and ECD `dt_lcto` are both Dec 28; scanned `canhoto` delivery stamp reads `04/01/2026` | XML date == posting date; only physical receipt proves Jan competence | `substantive` |
| `scan_value_alteration` | Scanned DANFE/NFS-e shows `vl_total` 15–30% different from booked/XML `vl_doc` | Internal books + XML are self-consistent against each other | `operation_plus_autuacao` |
| `scan_ineligible_credit_desc` | EFD `C170` uses a creditable CFOP (`1102`); scanned invoice line item describes non-creditable capex/personal goods (e.g., `"Veículo passeio diretoria"`) | CFOP + CST look legal in EFD; illegality is only in the scanned item description | `substantive` |

### 4.5 Oracle by Recomputation for Scan Classes (`src/malha/oracle/oracle.py`)
- Never read `truth/defects.json`.
- For each scan class, the oracle recomputes from the **visible artifacts**:
  - Verifies the scan file exists, its SHA-256 matches the manifest, and its rendered document metadata / OCR-verified content contradicts the corresponding `I250` / `C100` / `C170` record.
- **Pilot gate:** 100% agreement across all **19 classes** on `clean` scans before any agent run exists.

### 4.6 New Deterministic Floor: `ocr_rules` (`src/malha/eval/arms.py`)
Per `AGENTS.md` Rule 4 (**Report the floor**), add a deterministic `ocr_rules` arm that runs `malha_rules` plus simple regex heuristics over `ocr_docs.full_text` (e.g., keyword list for personal expenses, regex date extraction on `canhoto`, total regex on `danfe`). This prevents claiming an LLM is needed where a 20-line regex over OCR text would suffice!

---

## 5. Workstream 4: Fixing 8B RLVR (`src/malha/model/`)

### 5.1 Root-Cause Fix: Horizon Compression First
Before training a single step on Kaggle T4, verify on seeds 201–205 that frontier `agent_v2_ledger` trajectories satisfy:
- **Median tool calls $\le 10$** (vs. ~45 in v1)
- **95th-percentile trajectory length $\le 3,500$ tokens** (fits completely inside `MAX_CTX = 4096` with **zero left-truncation**).

### 5.2 Stage 1 — Variance-Preserving SFT (`scripts/sft_v2_kernel.py`)
- **Base model:** `unsloth/Qwen3-8B-bnb-4bit`, LoRA `r=16`, `lora_alpha=32`.
- **Dataset:** 120–200 verified `agent_v2_ledger` traces (`loss == 0.00`, `len <= 3500` tokens, mixed across all substantive + scan classes, including **negative/clean-world traces** where the agent checks and submits 0 new findings so it learns when to stop).
- **Hyperparameters:** 1 epoch (avoid overfitting to opening moves), `lr = 5e-5`, cosine decay, `bf16 = False` on T4.
- **Mandatory Behavioral Gate (before GRPO):** Evaluate SFT checkpoint on locked dev seeds `201–205` ($k=3$, `temp=0.7`):
  - Must emit $\ge 1$ valid ledger-backed `flag_finding` on at least 2/5 seeds, AND
  - Must beat `file_as_is` on mean loss, AND
  - Must exhibit within-world `reward_std > 0` on at least 3/10 training probe seeds (`301–310`).
  - If SFT collapses variance again, fall back to **base `Qwen3-8B` with few-shot in-context schema prompt** as the GRPO init.

### 5.3 Stage 2 — Ledger-Shaped Warm-Up GRPO with Dynamic Sampling (`scripts/grpo_v2_kernel.py`)
1. **Programmatic Ledger Shaping (warm-up only, zero LLM judge):**
   $$R_t = -\mathcal{L}_{\text{BRL}} + \lambda_t \cdot R_{\text{ledger}}$$
   where $R_{\text{ledger}}$ is computed deterministically from the Trust Ledger:
   - `+500.0` if any minted receipt contains the target substantive defect's anchor record/key (`retrieval hit`);
   - `+500.0` if the agent emits at least one ledger-verified `flag_finding` (not rejected);
   - `-100.0` per `rejected_finding` (teaches fail-closed citation discipline).
   - **Annealing schedule:** $\lambda_t = 1.0$ for iterations `1..10`, linearly annealed to `0.0` over iterations `11..20`, and strictly `0.0` (pure statutory BRL loss) for iterations `21+`.
2. **DAPO-Style Dynamic Sampling & Solve-Rate Band:**
   - Pre-screen training pool (`seeds 301–420`) with `k=4` rollouts; keep worlds with `reward_std > 1e-3` (solve rate in `[0.15, 0.85]`).
   - During GRPO (`k=4`, `MAX_CTX=4096`, `TOOL_BUDGET=20`, `temp=1.0`, `lr=1e-5`, KL $\beta=0.01$): if a group still produces `reward_std == 0`, skip the backward pass and draw the next world instead of wasting update steps.
3. **Eval & Reversal Clause:**
   - Evaluate trained checkpoint vs. base `Qwen3-8B` vs. `malha_rules` on the locked 30-world test split (`k=3`, `temp=0.0`, pure statutory BRL loss).
   - **Reversal clause:** If `Qwen3-8B` fails the Stage 1 behavioral gate *and* base-init GRPO shows `reward_std == 0` on >80% of 20 screened v2 worlds despite `<3,500`-token episodes, publish that as a confirmed 8B-scale capability boundary and escalate model scale (e.g., 14B–32B).

---

## 6. Pre-Registration (`PRE-REGISTRATION-V2.md`) & Ablation Matrix

Freeze `PRE-REGISTRATION-V2.md` at git tag `prereg-v2` **before** running any paid API or GPU eval on v2 worlds.

### 6.1 Core Ablation Matrix (30 worlds × $k=3$ episodes, paired bootstrap over worlds)

| Arm | Pre-Pass | Tools | Ledger | OCR | What It Isolates |
|---|---|---|---|---|---|
| `file_as_is` | None | None | No | No | Unaudited exposure ceiling |
| `flag_everything` | None | None | No | No | Blanket-flag floor |
| `malha_rules` | L1–L3 | None | No | No | Deterministic SPED incumbent |
| `ocr_rules` | L1–L3 + regex | None | No | Yes | Deterministic SPED + naive OCR floor |
| `agent_v1` | Voluntary | v1 pagination | No | No | v1 baseline (already measured on seeds 201–230) |
| `agent_v2_sql` | Mandatory | v2 SQL + OCR | **No** | Yes | Value of mandatory pre-pass + SQL without fail-closed ledger |
| `agent_v2_ledger` | Mandatory | v2 SQL + OCR | **Yes** | Yes | Full v2 architecture (measures FP suppression of Trust Ledger) |
| `qwen3_8b_v2_rl` | Mandatory | v2 SQL + OCR | **Yes** | Yes | Trained 8B open model on compressed horizon |

### 6.2 Pre-Registered Hypotheses (`C2-v2` & `C3-v2`)
- **H1 (Live hybrid superiority):** `agent_v2_ledger` separates decisively *below* `malha_rules` on neutral expected loss (95% paired bootstrap CI upper bound `< 0`) on live rollouts.
- **H2 (Fail-closed FP suppression):** On over-flagging models (e.g., `gemini-pro` / `qwen3-8b-base`), `agent_v2_ledger` reduces false-positive cost by $\ge 80\%$ relative to `agent_v2_sql` without reducing true-positive recall by more than `0.05`.
- **H3 (Multimodal separation over `ocr_rules`):** On the 4 scan-substantive classes under `mild_scan` and `noisy_scan`, frontier `agent_v2_ledger` beats `ocr_rules` with 95% CI excluding zero, and degrades less than `ocr_rules` from `clean → noisy_scan`.
- **H4 (8B horizon-compressed RLVR):** `qwen3_8b_v2_rl` beats both `qwen3-8b-base` and `malha_rules` on the v2 test split (or hits the pre-registered reversal clause).
- **Mandatory Sensitivity Reporting:** Report every headline across all 3 `P(autuação)` regimes (`0.05 / 0.15 / 0.40`), both FP rework rates (`R$250` and `R$1,500`), all 3 scan-noise levels (`clean / mild_scan / noisy_scan`), and API token cost per episode in BRL.

---

## 7. Phased Execution Roadmap (For Takeover Agent)

Execute strictly in order. Do not advance to Phase $N+1$ until Phase $N$'s verification gate passes.

### Phase 1 — Trust Ledger + SQL Index (`src/malha/ledger/`, `src/malha/env/sql_index.py`)
- [ ] Implement `src/malha/ledger/{__init__.py,schema.py,ledger.py,verifier.py}`.
- [ ] Implement `src/malha/env/sql_index.py` (read-only SQLite index over visible SPED + XML).
- [ ] Implement `AuditoriaEnvV2` in `src/malha/env/env.py` (leaving v1 `AuditoriaEnv` untouched).
- [ ] **Gate 1:** `uv run pytest tests/test_ledger.py tests/test_sql_index.py tests/test_env_v2.py` passes 100%; `make validate` green.

### Phase 2 — Deterministic Document Renderer + OCR Layer (`src/malha/forge/scans.py`, `src/malha/ocr/`)
- [ ] Vendor open-source TTF font in `src/malha/data/fonts/` and implement deterministic renderers (`danfe`, `nfse`, `receipt`, `canhoto`) + 3 scan degradation levels (`clean`, `mild_scan`, `noisy_scan`).
- [ ] Implement `src/malha/ocr/{__init__.py,base.py,perfect.py,tesseract.py}` + per-world OCR JSON caching.
- [ ] Add the 4 scan-substantive defect classes to `src/malha/forge/defects.py` and recomputation checks to `src/malha/oracle/oracle.py`.
- [ ] Bump `GEN_VERSION = "2.0"`, add `ocr_rules` floor to `src/malha/eval/arms.py`.
- [ ] **Gate 2:** `tests/test_determinism.py` proves byte-identical PNGs + OCR JSONs across runs; pilot oracle gate hits **100% agreement across all 19 classes**; `make validate` green.

### Phase 3 — Pre-Registration & Small-Scale Smoke (`n = 5`, seeds 101–105)
- [ ] Commit `PRE-REGISTRATION-V2.md`, append `D025` to `docs/DECISIONS.md`, tag `prereg-v2`.
- [ ] Run `malha_rules`, `ocr_rules`, `agent_v2_sql`, and `agent_v2_ledger` on 5 dev worlds (`seeds 101–105`, $k=3$).
- [ ] Verify median episode length `< 3,500` tokens, `< 12` tool calls, zero ledger bugs, and `rejected_finding` telemetry works as intended.
- [ ] **Gate 3:** Dev smoke artifact committed (`results/v2_smoke_5.json`); zero schema or scorer discrepancies (pipeline score == trajectory re-score to the cent, eliminating the v1 D024 drift!).

### Phase 4 — Full v2 Capability & Ablation Run (`n = 30`, new locked v2 test pool `seeds 501–530`)
- [ ] Generate 30 v2 worlds (`seeds 501–530`) across `clean`, `mild_scan`, and `noisy_scan`.
- [ ] Run full ablation matrix (`file_as_is`, `flag_everything`, `malha_rules`, `ocr_rules`, `agent_v2_sql`, `agent_v2_ledger`) across at least 2–3 frontier model families ($k=3$ episodes/world) + log exact API token cost per episode.
- [ ] Commit exact per-world JSONs, paired bootstrap CIs, class-conditional slices, and regime maps.
- [ ] **Gate 4:** All tables generated by script directly from committed JSONs (`scripts/build_v2_tables.py`); 0.00 BRL drift between pipeline and sensitivity re-scoring.

### Phase 5 — Horizon-Compressed 8B SFT → GRPO (`Qwen3-8B` on Kaggle T4)
- [ ] Curate 120–200 verified `agent_v2_ledger` traces (`len <= 3500` tokens) from training seeds (`301–450`).
- [ ] Run Stage 1 SFT (`scripts/sft_v2_kernel.py`) and evaluate Behavioral Gate on `seeds 201–205`.
- [ ] Run Stage 2 Ledger-Shaped Warm-Up GRPO with DAPO dynamic sampling (`scripts/grpo_v2_kernel.py`).
- [ ] Evaluate final checkpoint on locked v2 test seeds `501–530` ($k=3$, pure statutory BRL loss).
- [ ] **Gate 5:** Either H4 separates or reversal clause triggers cleanly; adapter + traces + eval rows published to Hugging Face with honest model cards.

### Phase 6 — Paper v2 & Blog Update
- [ ] Update `paper/malha.tex` (or draft `paper/malha_v2.tex`) with v1 vs. v2 comparison, Trust Ledger fail-closed proof, OCR noise sensitivity curve, and 8B outcome.
- [ ] Run `make validate`, compile PDF cleanly with `tectonic`, and log final `DECISIONS.md` entry.
