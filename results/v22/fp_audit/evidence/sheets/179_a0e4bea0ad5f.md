# Evidence sheet 179 — `a0e4bea0ad5f`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00702` (pool `v22_subtle`, seed 702, noise `clean`) |
| world hash | `707115d069f86bc305bac1813ac3f6994478d2c4e23caae75cdcd90b434cb8ef` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice subtle --noise clean --seeds 702-702 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/subtle/clean/seed702/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `pis_cofins_ineligible_credit`
- class as `taxonomy.json` describes it: PIS/COFINS credit claimed on input that is non-creditable for the regime/CST/NCM basis.
- class as the agent's instructions describe it: crédito de PIS/COFINS (vl_pis/vl_cofins > 0) em efd_c170 sobre item/CFOP não creditável ou despesa vedada.
- citations: `efd_contrib.txt#C170:000031; docs/scans/NFE-000031.png#OCR:000031`

The finding carries no explanatory text: the claim is the class and the citations alone.

## Cited records

### 1. `efd_contrib.txt#C170:000031` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  123  |C100|0|1|F006|55|00|1|000031|58414832356828463668780823086209144869857735|15022025|15022025|23950,51||||9|||||||||395,18|1820,24|||
  124  |C170|1|3926|SERVICOS DE MANUTENCAO|7.00|UN|4393,76||||2108||||||||||||||50|4393,76|1,65|||72,50|50|4393,76|7,60|||333,93||
  125  |C170|2|3926|LICENCA SOFTWARE|9.00|UN|6124,50||||1101||||||||||||||50|6124,50|1,65|||101,05|50|6124,50|7,60|||465,46||
  126  |C170|3|2201|PARAFUSO SEXTAVADO|25.00|UN|13432,25||||2108||||||||||||||50|13432,25|1,65|||221,63|50|13432,25|7,60|||1020,85||
```

Referred to by these lines:

- participant `F006` (efd_contrib.txt line 18): `|0150|F006|Eletro Service Ltda|1058|99644560000146||757885722|3550308||R GERADO|100||CENTRO|`

### 2. `docs/scans/NFE-000031.png#OCR:000031` — resolved

- file: `docs/scans/NFE-000031.png`
- read as: the scanned page; the text below is the machine OCR of it at this noise level
- image SHA-256: `a26c6c00056abec6b39c36faaf7b4c5b5c509cac255bb95f5f46a2218b234ee6`; OCR backend `perfect_layout`, mean confidence 1.0
- note: OCR text is a program's reading and can be wrong; the PNG is the evidence. Words are regrouped into lines by their boxes

```text
DANFE Nº 000031
SÉRIE 1
Documento Auxiliar da Nota Fiscal Eletrônica
Chave de Acesso
5841 4832 3568 2846 3668 7808 2308 6209 1448 6985 7735
EMITENTE: Eletro Service Ltda DATA DE EMISSÃO: 15/02/2025
CNPJ: 99644560000146
DESTINATÁRIO: Indústria Metais Rio Claro Ltda
CNPJ: 99142805000137
DADOS DO PRODUTO / SERVIÇO
DESCRIÇÃO CFOP QTD VLR UNIT VLR TOTAL
MAO DE OBRA CORRETIVA COMPRESSOR 2108 7,00 627,68 4.393,76
LICENCA SOFTWARE 1101 9,00 680,50 6.124,50
PARAFUSO SEXTAVADO 2108 25,00 537,29 13.432,25
CÁLCULO DO IMPOSTO
VALOR TOTAL DA NOTA R$ 23.950,51
```

## Linked records (same document number; not cited by the claim)

### `NFE-000031`

`postings.jsonl` — lançamentos booked against this document:

```text
   67  {"num_lcto": "000067", "dt_lcto": "2025-02-15", "vl_lcto": "26165.93", "ind_lcto": "N", "doc_id": "NFE-000031"}
   67      {"cod_cta": "1.01.03", "dc": "D", "vl": "23950.51", "hist": "Compra NF 000031", "cod_part": "F006", "num_arq": "NFE-000031"}
   67      {"cod_cta": "1.01.04", "dc": "D", "vl": "395.18", "hist": "Crédito PIS NF 000031", "cod_part": "F006", "num_arq": "NFE-000031"}
   67      {"cod_cta": "1.01.04", "dc": "D", "vl": "1820.24", "hist": "Crédito COFINS NF 000031", "cod_part": "F006", "num_arq": "NFE-000031"}
   67      {"cod_cta": "2.01.01", "dc": "C", "vl": "26165.93", "hist": "Compra NF 000031", "cod_part": "F006", "num_arq": "NFE-000031"}
   68  {"num_lcto": "000068", "dt_lcto": "2025-02-20", "vl_lcto": "21315.95", "ind_lcto": "N", "doc_id": "NFE-000031"}
   68      {"cod_cta": "4.02.01", "dc": "D", "vl": "21315.95", "hist": "Baixa CMV", "cod_part": "F006", "num_arq": "NFE-000031"}
   68      {"cod_cta": "1.01.03", "dc": "C", "vl": "21315.95", "hist": "Baixa CMV", "cod_part": "F006", "num_arq": "NFE-000031"}
   69  {"num_lcto": "000069", "dt_lcto": "2025-03-13", "vl_lcto": "26165.93", "ind_lcto": "N", "doc_id": "NFE-000031"}
   69      {"cod_cta": "2.01.01", "dc": "D", "vl": "26165.93", "hist": "Pagto NF 000031", "cod_part": "F006", "num_arq": "NFE-000031"}
   69      {"cod_cta": "1.01.01", "dc": "C", "vl": "26165.93", "hist": "Pagto NF 000031", "cod_part": "F006", "num_arq": "NFE-000031"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
  501  |I200|000067|15022025|26165,93|N|
  502  |I250|1.01.03||23950,51|D|NFE-000031||Compra NF 000031|F006|
  503  |I250|1.01.04||395,18|D|NFE-000031||Crédito PIS NF 000031|F006|
  504  |I250|1.01.04||1820,24|D|NFE-000031||Crédito COFINS NF 000031|F006|
  505  |I250|2.01.01||26165,93|C|NFE-000031||Compra NF 000031|F006|
  506  |I200|000068|20022025|21315,95|N|
  507  |I250|4.02.01||21315,95|D|NFE-000031||Baixa CMV|F006|
  508  |I250|1.01.03||21315,95|C|NFE-000031||Baixa CMV|F006|
  509  |I200|000069|13032025|26165,93|N|
  510  |I250|2.01.01||26165,93|D|NFE-000031||Pagto NF 000031|F006|
  511  |I250|1.01.01||26165,93|C|NFE-000031||Pagto NF 000031|F006|
```

`docs/nfe/NFE-000031.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe58414832356828463668780823086209144869857735">
    5        <ide><nNF>000031</nNF><serie>1</serie><dhEmi>2025-02-15</dhEmi></ide>
    6        <emit><CNPJ>99644560000146</CNPJ><xNome>Eletro Service Ltda</xNome></emit>
    7        <dest><CNPJ>99142805000137</CNPJ><xNome>Indústria Metais Rio Claro Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>SERVICOS DE MANUTENCAO</xProd><NCM>3926</NCM><CFOP>2108</CFOP><qCom>7.00</qCom><uCom>UN</uCom><vProd>4393.76</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>LICENCA SOFTWARE</xProd><NCM>3926</NCM><CFOP>1101</CFOP><qCom>9.00</qCom><uCom>UN</uCom><vProd>6124.50</vProd></prod></det>
   10      <det nItem="3"><prod><cProd>3</cProd><xProd>PARAFUSO SEXTAVADO</xProd><NCM>2201</NCM><CFOP>2108</CFOP><qCom>25.00</qCom><uCom>UN</uCom><vProd>13432.25</vProd></prod></det>
   11        <total><vNF>23950.51</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   12      </infNFe>
   13    </NFe>
   14  </nfeProc>
```

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F006` (efd_contrib.txt line 18): `|0150|F006|Eletro Service Ltda|1058|99644560000146||757885722|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `4.02.01` (ecd.txt line 50): `|I050|01012025|04|A|3|4.02.01|4.02|CMV|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

## Where the claim's checkable tokens are found (string match, not a judgment)

The claim text holds no amount, date, CNPJ, document id, account, CFOP or quoted string to look for.

## Before you enter a verdict

- 2 of 2 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
