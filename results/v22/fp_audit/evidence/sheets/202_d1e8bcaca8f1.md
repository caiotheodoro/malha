# Evidence sheet 202 — `d1e8bcaca8f1`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00632` (pool `v22`, seed 632, noise `clean`) |
| world hash | `bfeadac5af9323f30e33e67e0b88e67bee0cb5c25e8b2589d9244b2b45b61147` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise clean --seeds 632-632 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/clean/seed632/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `scan_value_alteration`
- class as `taxonomy.json` describes it: Scanned DANFE total differs 15-30% from booked/filed value (v2).
- class as the agent's instructions describe it: DANFE cujo total no papel difere do valor escriturado.
- citations: `docs/scans/NFE-000193.png#OCR:000193; ecd.txt#I250:000415`

The finding carries no explanatory text: the claim is the class and the citations alone.

## Cited records

### 1. `docs/scans/NFE-000193.png#OCR:000193` — resolved

- file: `docs/scans/NFE-000193.png`
- read as: the scanned page; the text below is the machine OCR of it at this noise level
- image SHA-256: `380ac500d42788ecd2c843e476a443ae59518ddc5fe8356861975f402d1eada3`; OCR backend `perfect_layout`, mean confidence 1.0
- note: OCR text is a program's reading and can be wrong; the PNG is the evidence. Words are regrouped into lines by their boxes

```text
DANFE Nº 000193
SÉRIE 1
Documento Auxiliar da Nota Fiscal Eletrônica
Chave de Acesso
1594 9457 9376 7431 4739 7762 2555 5705 2879 5711 5574
EMITENTE: Papelaria Central S.A. DATA DE EMISSÃO: 04/11/2025
CNPJ: 99043087000141
DESTINATÁRIO: Componentes Alto Vale EIRELI
CNPJ: 99243729000156
DADOS DO PRODUTO / SERVIÇO
DESCRIÇÃO CFOP QTD VLR UNIT VLR TOTAL
LICENCA SOFTWARE 1101 35,00 116,20 4.067,00
CÁLCULO DO IMPOSTO
VALOR TOTAL DA NOTA R$ 4.067,00
```

### 2. `ecd.txt#I250:000415` — resolved

- file: `ecd.txt`
- read as: lines of record I200 in ecd.txt with a field equal to the key, with its child lines

```text
 1645  |I200|000415|04112025|4443,20|N|
 1646  |I250|1.01.03||4067,00|D|NFE-000193||Compra NF 000193|F007|
 1647  |I250|1.01.04||67,11|D|NFE-000193||Crédito PIS NF 000193|F007|
 1648  |I250|1.01.04||309,09|D|NFE-000193||Crédito COFINS NF 000193|F007|
 1649  |I250|2.01.01||4443,20|C|NFE-000193||Compra NF 000193|F007|
```

Referred to by these lines:

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99043087000141||677692603|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Linked records (same document number; not cited by the claim)

### `NFE-000193`

`postings.jsonl` — lançamentos booked against this document:

```text
  415  {"num_lcto": "000415", "dt_lcto": "2025-11-04", "vl_lcto": "4443.20", "ind_lcto": "N", "doc_id": "NFE-000193"}
  415      {"cod_cta": "1.01.03", "dc": "D", "vl": "4067.00", "hist": "Compra NF 000193", "cod_part": "F007", "num_arq": "NFE-000193"}
  415      {"cod_cta": "1.01.04", "dc": "D", "vl": "67.11", "hist": "Crédito PIS NF 000193", "cod_part": "F007", "num_arq": "NFE-000193"}
  415      {"cod_cta": "1.01.04", "dc": "D", "vl": "309.09", "hist": "Crédito COFINS NF 000193", "cod_part": "F007", "num_arq": "NFE-000193"}
  415      {"cod_cta": "2.01.01", "dc": "C", "vl": "4443.20", "hist": "Compra NF 000193", "cod_part": "F007", "num_arq": "NFE-000193"}
  416  {"num_lcto": "000416", "dt_lcto": "2025-11-12", "vl_lcto": "3538.29", "ind_lcto": "N", "doc_id": "NFE-000193"}
  416      {"cod_cta": "4.02.01", "dc": "D", "vl": "3538.29", "hist": "Baixa CMV", "cod_part": "F007", "num_arq": "NFE-000193"}
  416      {"cod_cta": "1.01.03", "dc": "C", "vl": "3538.29", "hist": "Baixa CMV", "cod_part": "F007", "num_arq": "NFE-000193"}
  417  {"num_lcto": "000417", "dt_lcto": "2025-11-29", "vl_lcto": "4443.20", "ind_lcto": "N", "doc_id": "NFE-000193"}
  417      {"cod_cta": "2.01.01", "dc": "D", "vl": "4443.20", "hist": "Pagto NF 000193", "cod_part": "F007", "num_arq": "NFE-000193"}
  417      {"cod_cta": "1.01.01", "dc": "C", "vl": "4443.20", "hist": "Pagto NF 000193", "cod_part": "F007", "num_arq": "NFE-000193"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1650  |I200|000416|12112025|3538,29|N|
 1651  |I250|4.02.01||3538,29|D|NFE-000193||Baixa CMV|F007|
 1652  |I250|1.01.03||3538,29|C|NFE-000193||Baixa CMV|F007|
 1653  |I200|000417|29112025|4443,20|N|
 1654  |I250|2.01.01||4443,20|D|NFE-000193||Pagto NF 000193|F007|
 1655  |I250|1.01.01||4443,20|C|NFE-000193||Pagto NF 000193|F007|
```

`efd_contrib.txt` — EFD-Contribuições C100 + C170 with this number:

```text
  514  |C100|0|1|F007|55|00|1|000193|15949457937674314739776225555705287957115574|04112025|04112025|4067||||9|||||||||67,11|309,09|||
  515  |C170|1|3926|LICENCA SOFTWARE|35.00|UN|4067||||1101||||||||||||||50|4067|1,65|||67,11|50|4067|7,60|||309,09||
```

`docs/nfe/NFE-000193.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe15949457937674314739776225555705287957115574">
    5        <ide><nNF>000193</nNF><serie>1</serie><dhEmi>2025-11-04</dhEmi></ide>
    6        <emit><CNPJ>99043087000141</CNPJ><xNome>Papelaria Central S.A.</xNome></emit>
    7        <dest><CNPJ>99243729000156</CNPJ><xNome>Componentes Alto Vale EIRELI</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>LICENCA SOFTWARE</xProd><NCM>3926</NCM><CFOP>1101</CFOP><qCom>35.00</qCom><uCom>UN</uCom><vProd>4067.00</vProd></prod></det>
    9        <total><vNF>4067.00</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   10      </infNFe>
   11    </NFe>
   12  </nfeProc>
```

- account `4.02.01` (ecd.txt line 50): `|I050|01012025|04|A|3|4.02.01|4.02|CMV|`
- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99043087000141||677692603|3550308||R GERADO|100||CENTRO|`
- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`

## Where the claim's checkable tokens are found (string match, not a judgment)

The claim text holds no amount, date, CNPJ, document id, account, CFOP or quoted string to look for.

## Before you enter a verdict

- 2 of 2 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
