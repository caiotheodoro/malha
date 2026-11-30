# Evidence sheet 048 — `ab1ddecea93f`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00604` (pool `v22`, seed 604, noise `noisy_scan`) |
| world hash | `15c13ec3f9df0a8b2149ae5eb841f66e4b35a500ff100d7c2c786c90552a7a6b` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise noisy_scan --seeds 604-604 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/noisy_scan/seed604/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `pis_cofins_ineligible_credit`
- class as `taxonomy.json` describes it: PIS/COFINS credit claimed on input that is non-creditable for the regime/CST/NCM basis.
- class as the agent's instructions describe it: crédito de PIS/COFINS (vl_pis/vl_cofins > 0) em efd_c170 sobre item/CFOP não creditável ou despesa vedada.
- citations: `docs/scans/SERVICE-000057.png#OCR:000057; ecd.txt#I250:000114`

The finding carries no explanatory text: the claim is the class and the citations alone.

## Cited records

### 1. `docs/scans/SERVICE-000057.png#OCR:000057` — resolved

- file: `docs/scans/SERVICE-000057.png`
- read as: the scanned page; the text below is the machine OCR of it at this noise level
- image SHA-256: `c995abb32d0b405e20b58f6b84303c4c22f6aec0289193c7f255d0a08ec03b4c`; OCR backend `tesseract`, mean confidence 0.8706
- note: OCR text is a program's reading and can be wrong; the PNG is the evidence. Words are regrouped into lines by their boxes

```text
NOTA FISCAL DE SERVIÇOS
- MUNICÍPIO DE SÃO
PAULO
Número da Nota: 000057
Data de Emissão: 13/03/2025
PRESTADOR DE SERVIÇOS
Ferragens São Jorge ME CNP):
99830827000190
TOMADOR DE SERVIÇOS
Indústria Métais Rio-Claro
Ltdã CNP): 99212718000109
:
DISCRIMINAÇÃO DOS SERVIÇOS
CONSULTORIA TECNICA
ij
VALOR TOTAL DOS
SERVIÇOS
R$ 11.480,99
CFOP/CFPS:: 1933 -
```

### 2. `ecd.txt#I250:000114` — resolved

- file: `ecd.txt`
- read as: lines of record I200 in ecd.txt with a field equal to the key, with its child lines

```text
  661  |I200|000114|13032025|12542,99|N|
  662  |I250|4.02.04||11480,99|D|SERVICE-000057||Serviço doc 000057|F008|
  663  |I250|1.01.04||189,44|D|SERVICE-000057||Crédito PIS serviço|F008|
  664  |I250|1.01.04||872,56|D|SERVICE-000057||Crédito COFINS serviço|F008|
  665  |I250|2.01.01||12542,99|C|SERVICE-000057||Serviço doc 000057|F008|
```

Referred to by these lines:

- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- participant `F008` (efd_contrib.txt line 20): `|0150|F008|Ferragens São Jorge ME|1058|99830827000190||849892014|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Linked records (same document number; not cited by the claim)

### `SERVICE-000057`

`postings.jsonl` — lançamentos booked against this document:

```text
  114  {"num_lcto": "000114", "dt_lcto": "2025-03-13", "vl_lcto": "12542.99", "ind_lcto": "N", "doc_id": "SERVICE-000057"}
  114      {"cod_cta": "4.02.04", "dc": "D", "vl": "11480.99", "hist": "Serviço doc 000057", "cod_part": "F008", "num_arq": "SERVICE-000057"}
  114      {"cod_cta": "1.01.04", "dc": "D", "vl": "189.44", "hist": "Crédito PIS serviço", "cod_part": "F008", "num_arq": "SERVICE-000057"}
  114      {"cod_cta": "1.01.04", "dc": "D", "vl": "872.56", "hist": "Crédito COFINS serviço", "cod_part": "F008", "num_arq": "SERVICE-000057"}
  114      {"cod_cta": "2.01.01", "dc": "C", "vl": "12542.99", "hist": "Serviço doc 000057", "cod_part": "F008", "num_arq": "SERVICE-000057"}
```

`efd_contrib.txt` — EFD-Contribuições A100 + A170 with this number:

```text
   29  |A100|0|1|F008|00|||000057||13032025|13032025|11480,99|0||11480,99|189,44|11480,99|872,56||||
   30  |A170|1|0000|CONSULTORIA TECNICA|11480,99||||50|11480,99|1,65|189,44|50|11480,99|7,60|872,56|||
```

- participant `F008` (efd_contrib.txt line 20): `|0150|F008|Ferragens São Jorge ME|1058|99830827000190||849892014|3550308||R GERADO|100||CENTRO|`
- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Where the claim's checkable tokens are found (string match, not a judgment)

The claim text holds no amount, date, CNPJ, document id, account, CFOP or quoted string to look for.

## Before you enter a verdict

- 2 of 2 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
