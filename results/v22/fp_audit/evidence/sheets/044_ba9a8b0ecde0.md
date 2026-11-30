# Evidence sheet 044 — `ba9a8b0ecde0`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00615` (pool `v22`, seed 615, noise `noisy_scan`) |
| world hash | `1839af61800370be06011ed555d51f3b23c7240f60a62a107af85e83be73b6cb` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise noisy_scan --seeds 615-615 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/noisy_scan/seed615/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `scan_value_alteration`
- class as `taxonomy.json` describes it: Scanned DANFE total differs 15-30% from booked/filed value (v2).
- class as the agent's instructions describe it: DANFE cujo total no papel difere do valor escriturado.
- citations: `docs/scans/SERVICE-000132.png#OCR:000132; postings.txt#I250:000293`

The finding carries no explanatory text: the claim is the class and the citations alone.

## Cited records

### 1. `docs/scans/SERVICE-000132.png#OCR:000132` — resolved

- file: `docs/scans/SERVICE-000132.png`
- read as: the scanned page; the text below is the machine OCR of it at this noise level
- image SHA-256: `0935864ab4ffdaa453e232a2b438eaa4ce327806fe9c3410ea06f7d64bbe3cf8`; OCR backend `tesseract`, mean confidence 0.8013
- note: OCR text is a program's reading and can be wrong; the PNG is the evidence. Words are regrouped into lines by their boxes

```text
Prefeitura de Belo Horizonte
NFS-e «
Data de Emissão: 25/07/2025
Número da Nota: 000132
PRESTADOR DE SERVIÇOS
Ferragens-São Jorge ME CNPJ: 99079937000161
TOMADOR DE SERVIÇOS
S.A: CNPJ: 99395947000106 :
Alimentos Serra Doce
É
SERVIÇOS ;
DISCRIMINAÇÃO DOS
; a
;
FRETE RODOVIARIO
E 7.612,23
: R$
VALOR TOTAL DOS SERVIÇOS
1933 ;
: CrOP/CFPS:
```

### 2. `postings.txt#I250:000293` — resolved

- file: `postings.jsonl`
- read as: lançamento in postings.jsonl whose num_lcto equals the key
- note: cited as 'postings.txt'; the world file is postings.jsonl (the agent saw it as the SQL table `postings`)

```text
  293  {"num_lcto": "000293", "dt_lcto": "2025-07-25", "vl_lcto": "8316.36", "ind_lcto": "N", "doc_id": "SERVICE-000132"}
  293      {"cod_cta": "4.02.04", "dc": "D", "vl": "7612.23", "hist": "Serviço doc 000132", "cod_part": "F008", "num_arq": "SERVICE-000132"}
  293      {"cod_cta": "1.01.04", "dc": "D", "vl": "125.60", "hist": "Crédito PIS serviço", "cod_part": "F008", "num_arq": "SERVICE-000132"}
  293      {"cod_cta": "1.01.04", "dc": "D", "vl": "578.53", "hist": "Crédito COFINS serviço", "cod_part": "F008", "num_arq": "SERVICE-000132"}
  293      {"cod_cta": "2.01.01", "dc": "C", "vl": "8316.36", "hist": "Serviço doc 000132", "cod_part": "F008", "num_arq": "SERVICE-000132"}
```

Referred to by these lines:

- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- participant `F008` (efd_contrib.txt line 20): `|0150|F008|Ferragens São Jorge ME|1058|99079937000161||650480246|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Linked records (same document number; not cited by the claim)

### `SERVICE-000132`

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1264  |I200|000293|25072025|8316,36|N|
 1265  |I250|4.02.04||7612,23|D|SERVICE-000132||Serviço doc 000132|F008|
 1266  |I250|1.01.04||125,60|D|SERVICE-000132||Crédito PIS serviço|F008|
 1267  |I250|1.01.04||578,53|D|SERVICE-000132||Crédito COFINS serviço|F008|
 1268  |I250|2.01.01||8316,36|C|SERVICE-000132||Serviço doc 000132|F008|
```

`efd_contrib.txt` — EFD-Contribuições A100 + A170 with this number:

```text
   35  |A100|0|1|F008|00|||000132||25072025|25072025|7612,23|0||7612,23|125,60|7612,23|578,53||||
   36  |A170|1|0000|FRETE RODOVIARIO|7612,23||||50|7612,23|1,65|125,60|50|7612,23|7,60|578,53|||
```

- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- participant `F008` (efd_contrib.txt line 20): `|0150|F008|Ferragens São Jorge ME|1058|99079937000161||650480246|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Where the claim's checkable tokens are found (string match, not a judgment)

The claim text holds no amount, date, CNPJ, document id, account, CFOP or quoted string to look for.

## Before you enter a verdict

- 2 of 2 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
