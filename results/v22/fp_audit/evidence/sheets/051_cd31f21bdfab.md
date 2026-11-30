# Evidence sheet 051 — `cd31f21bdfab`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00644` (pool `v22`, seed 644, noise `noisy_scan`) |
| world hash | `6ca272a1feb1787228095a49cb6885edd31a6b5c966c98df5f69f4b7d0163abd` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise noisy_scan --seeds 644-644 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/noisy_scan/seed644/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `scan_value_alteration`
- class as `taxonomy.json` describes it: Scanned DANFE total differs 15-30% from booked/filed value (v2).
- class as the agent's instructions describe it: DANFE cujo total no papel difere do valor escriturado.
- citations: `docs/scans/SERVICE-000211.png#OCR:000211; postings.txt#POSTING:000451`

> NFS-e 000211 (21/12/2025, prestador Papelária Central S.A., discriminação "FRETE RODOVIÁRIO"): valor total no papel é R$ 7.591,21 — span OCR com conf 0.0, invisível às regras determinísticas, confirmado por inspeção visual dos pixels. O lançamento 000451 (21/12/2025) escriturou R$ 8.293,39 na conta 4.02.04 (doc SERVICE-000211). Divergência papel × livros de R$ 702,18 a maior na despesa e no crédito de PIS/COFINS tomado por cima do valor da nota.

## Cited records

### 1. `docs/scans/SERVICE-000211.png#OCR:000211` — resolved

- file: `docs/scans/SERVICE-000211.png`
- read as: the scanned page; the text below is the machine OCR of it at this noise level
- image SHA-256: `e0103919d85db3efc136ec3b8a9a3911e2efdba6a2cbf202f4f9a758ee4872ee`; OCR backend `tesseract`, mean confidence 0.6781
- note: OCR text is a program's reading and can be wrong; the PNG is the evidence. Words are regrouped into lines by their boxes

```text
NFS-e-- Prefeitura de
Belo Horizonte
:
Número da Nota: 000211 :
Data dé Emissão: 21/12/2025
PRESTADOR DE SERVIÇOS E
;
Papeiária Central S;A, CNPJ: 99305239000137
TOMADOR DE SERVIÇOS Ê
Manufatura Porto Seco Ltda
CNPJ:99332131000133
j
- |. DISCRIMINAÇÃO DOS-SERVIÇOS
FRETE RODOVIÁRIO
VALOR TOTAL DOS SERVIÇOS: j
i
R$ 7.591,21
CFOP/CFPS: 1933
|
:
```

### 2. `postings.txt#POSTING:000451` — resolved

- file: `postings.jsonl`
- read as: lançamento in postings.jsonl whose num_lcto equals the key
- note: cited as 'postings.txt'; the world file is postings.jsonl (the agent saw it as the SQL table `postings`)

```text
  451  {"num_lcto": "000451", "dt_lcto": "2025-12-21", "vl_lcto": "8293.39", "ind_lcto": "N", "doc_id": "SERVICE-000211"}
  451      {"cod_cta": "4.02.04", "dc": "D", "vl": "7591.21", "hist": "Serviço doc 000211", "cod_part": "F007", "num_arq": "SERVICE-000211"}
  451      {"cod_cta": "1.01.04", "dc": "D", "vl": "125.25", "hist": "Crédito PIS serviço", "cod_part": "F007", "num_arq": "SERVICE-000211"}
  451      {"cod_cta": "1.01.04", "dc": "D", "vl": "576.93", "hist": "Crédito COFINS serviço", "cod_part": "F007", "num_arq": "SERVICE-000211"}
  451      {"cod_cta": "2.01.01", "dc": "C", "vl": "8293.39", "hist": "Serviço doc 000211", "cod_part": "F007", "num_arq": "SERVICE-000211"}
```

Referred to by these lines:

- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99305239000137||842603948|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Linked records (same document number; not cited by the claim)

### `SERVICE-000211`

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1759  |I200|000451|21122025|8293,39|N|
 1760  |I250|4.02.04||7591,21|D|SERVICE-000211||Serviço doc 000211|F007|
 1761  |I250|1.01.04||125,25|D|SERVICE-000211||Crédito PIS serviço|F007|
 1762  |I250|1.01.04||576,93|D|SERVICE-000211||Crédito COFINS serviço|F007|
 1763  |I250|2.01.01||8293,39|C|SERVICE-000211||Serviço doc 000211|F007|
```

`efd_contrib.txt` — EFD-Contribuições A100 + A170 with this number:

```text
   47  |A100|0|1|F007|00|||000211||21122025|21122025|7591,21|0||7591,21|125,25|7591,21|576,93||||
   48  |A170|1|0000|FRETE RODOVIARIO|7591,21||||50|7591,21|1,65|125,25|50|7591,21|7,60|576,93|||
```

- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99305239000137||842603948|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Where the claim's checkable tokens are found (string match, not a judgment)

| kind | token in the claim | found |
|---|---|---|
| amount | `702.18` | not found in the world's files by string match |
| amount | `7591.21` | in a cited record |
| amount | `8293.39` | in a cited record |
| date | `2025-12-21` | in a cited record |
| document_id | `SERVICE-000211` | in a cited record |
| account | `4.02.04` | in a cited record |
| quoted_text | `FRETE RODOVIÁRIO` | in a cited record |

A sum, a rounded figure, a paraphrase or an OCR misreading will show as not found although the claim is right; a token can be found although the claim built on it is wrong. Read the records.

## Before you enter a verdict

- 2 of 2 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
