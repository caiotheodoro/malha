# Evidence sheet 018 — `1cecd8d49fbc`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00636` (pool `v22`, seed 636, noise `noisy_scan`) |
| world hash | `511b26f7961f4bff25ee196b453923284f5aaa1bdfd5768becce5b4130c04719` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise noisy_scan --seeds 636-636 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/noisy_scan/seed636/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `pis_cofins_ineligible_credit`
- class as `taxonomy.json` describes it: PIS/COFINS credit claimed on input that is non-creditable for the regime/CST/NCM basis.
- class as the agent's instructions describe it: crédito de PIS/COFINS (vl_pis/vl_cofins > 0) em efd_c170 sobre item/CFOP não creditável ou despesa vedada.
- citations: `efd_contrib.txt#C170:000134; efd_contrib.txt#C170:000183`

The finding carries no explanatory text: the claim is the class and the citations alone.

## Cited records

### 1. `efd_contrib.txt#C170:000134` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  360  |C100|0|1|F007|55|00|1|000134|29773201480018193250245648190995468791599412|24092025|24092025|123,49||||9|||||||||2,04|9,39|||
  361  |C170|1|3926|LICENCA SOFTWARE|1.00|UN|123,49||||2101||||||||||||||50|123,49|1,65|||2,04|50|123,49|7,60|||9,39||
```

Referred to by these lines:

- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99460838000125||167322206|3550308||R GERADO|100||CENTRO|`

### 2. `efd_contrib.txt#C170:000183` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  488  |C100|1|0|C007|55|00|1|000183|70838987622267601844671291189730215307507993|14122025|14122025|114586,19||||9|||||||||1890,67|8708,55|||
  489  |C170|1|2710|MOTOR ELETRICO 5CV|39.00|UN|85719,27||||6101||||||||||||||01|85719,27|1,65|||1414,37|01|85719,27|7,60|||6514,66||
  490  |C170|2|2201|LICENCA SOFTWARE|4.00|UN|10461,56||||5101||||||||||||||01|10461,56|1,65|||172,62|01|10461,56|7,60|||795,08||
  491  |C170|3|7318|ROLAMENTO 6204|24.00|UN|18405,36||||5102||||||||||||||01|18405,36|1,65|||303,69|01|18405,36|7,60|||1398,81||
```

Referred to by these lines:

- participant `C007` (efd_contrib.txt line 11): `|0150|C007|Litoral Embalagens Ltda|1058|99161769000159||368812154|3550308||R GERADO|100||CENTRO|`

## Linked records (same document number; not cited by the claim)

### `NFE-000134`

`postings.jsonl` — lançamentos booked against this document:

```text
  280  {"num_lcto": "000280", "dt_lcto": "2025-09-24", "vl_lcto": "134.92", "ind_lcto": "N", "doc_id": "NFE-000134"}
  280      {"cod_cta": "1.01.03", "dc": "D", "vl": "123.49", "hist": "Compra NF 000134", "cod_part": "F007", "num_arq": "NFE-000134"}
  280      {"cod_cta": "1.01.04", "dc": "D", "vl": "2.04", "hist": "Crédito PIS NF 000134", "cod_part": "F007", "num_arq": "NFE-000134"}
  280      {"cod_cta": "1.01.04", "dc": "D", "vl": "9.39", "hist": "Crédito COFINS NF 000134", "cod_part": "F007", "num_arq": "NFE-000134"}
  280      {"cod_cta": "2.01.01", "dc": "C", "vl": "134.92", "hist": "Compra NF 000134", "cod_part": "F007", "num_arq": "NFE-000134"}
  281  {"num_lcto": "000281", "dt_lcto": "2025-09-25", "vl_lcto": "113.61", "ind_lcto": "N", "doc_id": "NFE-000134"}
  281      {"cod_cta": "4.02.01", "dc": "D", "vl": "113.61", "hist": "Baixa CMV", "cod_part": "F007", "num_arq": "NFE-000134"}
  281      {"cod_cta": "1.01.03", "dc": "C", "vl": "113.61", "hist": "Baixa CMV", "cod_part": "F007", "num_arq": "NFE-000134"}
  282  {"num_lcto": "000282", "dt_lcto": "2025-10-16", "vl_lcto": "134.92", "ind_lcto": "N", "doc_id": "NFE-000134"}
  282      {"cod_cta": "2.01.01", "dc": "D", "vl": "134.92", "hist": "Pagto NF 000134", "cod_part": "F007", "num_arq": "NFE-000134"}
  282      {"cod_cta": "1.01.01", "dc": "C", "vl": "134.92", "hist": "Pagto NF 000134", "cod_part": "F007", "num_arq": "NFE-000134"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1217  |I200|000280|24092025|134,92|N|
 1218  |I250|1.01.03||123,49|D|NFE-000134||Compra NF 000134|F007|
 1219  |I250|1.01.04||2,04|D|NFE-000134||Crédito PIS NF 000134|F007|
 1220  |I250|1.01.04||9,39|D|NFE-000134||Crédito COFINS NF 000134|F007|
 1221  |I250|2.01.01||134,92|C|NFE-000134||Compra NF 000134|F007|
 1222  |I200|000281|25092025|113,61|N|
 1223  |I250|4.02.01||113,61|D|NFE-000134||Baixa CMV|F007|
 1224  |I250|1.01.03||113,61|C|NFE-000134||Baixa CMV|F007|
 1225  |I200|000282|16102025|134,92|N|
 1226  |I250|2.01.01||134,92|D|NFE-000134||Pagto NF 000134|F007|
 1227  |I250|1.01.01||134,92|C|NFE-000134||Pagto NF 000134|F007|
```

`docs/nfe/NFE-000134.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe29773201480018193250245648190995468791599412">
    5        <ide><nNF>000134</nNF><serie>1</serie><dhEmi>2025-09-24</dhEmi></ide>
    6        <emit><CNPJ>99460838000125</CNPJ><xNome>Papelaria Central S.A.</xNome></emit>
    7        <dest><CNPJ>99966523000154</CNPJ><xNome>Alimentos Serra Doce S.A.</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>LICENCA SOFTWARE</xProd><NCM>3926</NCM><CFOP>2101</CFOP><qCom>1.00</qCom><uCom>UN</uCom><vProd>123.49</vProd></prod></det>
    9        <total><vNF>123.49</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   10      </infNFe>
   11    </NFe>
   12  </nfeProc>
```

`docs/scans/NFE-000134.png` — scanned page, image SHA-256 `890d8816b1dfb518942bb511ef762779c0dc3b2ae8c6f0ad342f2d637d22d1c2`, OCR mean confidence 0.7275 (open the PNG; OCR text below):

```text
1
; DANFE
Nº 000134
Documento Auxiliar da Nota
Fiscal Eletrônica : SÉRIE
1
k
Chave de Acesso
2977 3201 4800
1819-3250 2456 4819
0995-4687 9159.9412
EMITENTE: Papelaria
Central's.A.
CNPJ: 99460838000125, DATA
DE EMISSÃO: 24/09/2025
DESTINATÁRIO: Alimentos
Serra Doce S.A:
CNPJ: 99966523000154
DADOS DO PRODUTO
/ SERVIÇO
DESCRIÇÃO pi
,
:
- CFOP QTD
*:. LICENÇA: SOFTWARE VLR-UNIT.
VLR TOTAL
É 2101 1,00
123,49 123,49
CÁLCULO DO IMPOSTO
E
;
VALOR TOTAL DA
NOTA
R$ 123,49 j
```

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99460838000125||167322206|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `4.02.01` (ecd.txt line 50): `|I050|01012025|04|A|3|4.02.01|4.02|CMV|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `NFE-000183`

`postings.jsonl` — lançamentos booked against this document:

```text
  388  {"num_lcto": "000388", "dt_lcto": "2025-12-14", "vl_lcto": "114586.19", "ind_lcto": "N", "doc_id": "NFE-000183"}
  388      {"cod_cta": "1.01.02", "dc": "D", "vl": "114586.19", "hist": "Venda NF 000183", "cod_part": "C007", "num_arq": "NFE-000183"}
  388      {"cod_cta": "4.01.01", "dc": "C", "vl": "114586.19", "hist": "Venda NF 000183", "cod_part": "C007", "num_arq": "NFE-000183"}
  389  {"num_lcto": "000389", "dt_lcto": "2025-12-31", "vl_lcto": "114586.19", "ind_lcto": "N", "doc_id": "NFE-000183"}
  389      {"cod_cta": "1.01.01", "dc": "D", "vl": "114586.19", "hist": "Recebimento NF 000183", "cod_part": "C007", "num_arq": "NFE-000183"}
  389      {"cod_cta": "1.01.02", "dc": "C", "vl": "114586.19", "hist": "Recebimento NF 000183", "cod_part": "C007", "num_arq": "NFE-000183"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1561  |I200|000388|14122025|114586,19|N|
 1562  |I250|1.01.02||114586,19|D|NFE-000183||Venda NF 000183|C007|
 1563  |I250|4.01.01||114586,19|C|NFE-000183||Venda NF 000183|C007|
 1564  |I200|000389|31122025|114586,19|N|
 1565  |I250|1.01.01||114586,19|D|NFE-000183||Recebimento NF 000183|C007|
 1566  |I250|1.01.02||114586,19|C|NFE-000183||Recebimento NF 000183|C007|
```

`docs/nfe/NFE-000183.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe70838987622267601844671291189730215307507993">
    5        <ide><nNF>000183</nNF><serie>1</serie><dhEmi>2025-12-14</dhEmi></ide>
    6        <emit><CNPJ>99966523000154</CNPJ><xNome>Alimentos Serra Doce S.A.</xNome></emit>
    7        <dest><CNPJ>99161769000159</CNPJ><xNome>Litoral Embalagens Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>MOTOR ELETRICO 5CV</xProd><NCM>2710</NCM><CFOP>6101</CFOP><qCom>39.00</qCom><uCom>UN</uCom><vProd>85719.27</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>LICENCA SOFTWARE</xProd><NCM>2201</NCM><CFOP>5101</CFOP><qCom>4.00</qCom><uCom>UN</uCom><vProd>10461.56</vProd></prod></det>
   10      <det nItem="3"><prod><cProd>3</cProd><xProd>ROLAMENTO 6204</xProd><NCM>7318</NCM><CFOP>5102</CFOP><qCom>24.00</qCom><uCom>UN</uCom><vProd>18405.36</vProd></prod></det>
   11        <total><vNF>114586.19</vNF><vPIS>1890.67</vPIS><vCOFINS>8708.55</vCOFINS></total>
   12      </infNFe>
   13    </NFe>
   14  </nfeProc>
```

`docs/scans/NFE-000183-CANH.png` — scanned page, image SHA-256 `229e637c8c61aeffb9b113115f028a647303603b4b40e1d1e23655041608e875`, OCR mean confidence 0.6977 (open the PNG; OCR text below):

```text
CANHOTO DE ENTREGA :
:
NF-e Nº 000183 SÉRIE 1
EMISSÃO: 14/12/2025
:
DESTINATÁRIO: Litoral Embalagens Ltda
CNPJ: 99161769000159
j RECEBEMOS EM:
qo
14/12/2025
ASSINATURA;
VALOR TOTAL R$ 114.586,19
:
```

`docs/scans/NFE-000183.png` — scanned page, image SHA-256 `7be49d5b2b9d13b7d4ee52a11eb2371f97464edb31910ea377e28035650f507b`, OCR mean confidence 0.7516 (open the PNG; OCR text below):

```text
; Nº 000183
DANFE
à SÉRIE:1
Documento: Auxiliar e da Nota Fiscal Eletrônica
Chave de Acesso
7083 8987 6222 6760 1844 6712 9118 97302153 0750.7993
EMITENTE: Alimentos Serrá Doce S.A. DATA DE EMISSÃO: 14/12/2025
CNPJ: '99966523000154 )
à
DESTINATÁRIO: Litoral Embalagens Ltda
:
CNPJ: 99161769000159
;
PRODUTO :
DADOS DO / SERVIÇO
DESCRIÇÃO CroP. QTD VLR UNIT. VLR TOTAL
MOTOR ELETRICO 5€CV. e101 39,00. 2.197,93 85.719,27
LICENCA SOFTWARE 5101 4,00 2.615,39 10.461,56
ROLAMENTO 6204 t 5102: 24,90 766,89 18.405,36
- | CÁLCULO -DO IMPOSTO
VALOR TOTAL DA NOTA. R$ 114.586,19 -
```

- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`
- participant `C007` (efd_contrib.txt line 11): `|0150|C007|Litoral Embalagens Ltda|1058|99161769000159||368812154|3550308||R GERADO|100||CENTRO|`
- account `4.01.01` (ecd.txt line 47): `|I050|01012025|04|A|3|4.01.01|4.01|Receita de Vendas|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

## Where the claim's checkable tokens are found (string match, not a judgment)

The claim text holds no amount, date, CNPJ, document id, account, CFOP or quoted string to look for.

## Before you enter a verdict

- 2 of 2 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
