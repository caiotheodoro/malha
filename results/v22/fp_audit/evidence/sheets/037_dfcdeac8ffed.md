# Evidence sheet 037 — `dfcdeac8ffed`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00610` (pool `v22`, seed 610, noise `noisy_scan`) |
| world hash | `0f6b52acc618e8a6c3dabb973ff6476b9c02b1a8b93665044fc493472a40f888` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise noisy_scan --seeds 610-610 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/noisy_scan/seed610/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `pis_cofins_ineligible_credit`
- class as `taxonomy.json` describes it: PIS/COFINS credit claimed on input that is non-creditable for the regime/CST/NCM basis.
- class as the agent's instructions describe it: crédito de PIS/COFINS (vl_pis/vl_cofins > 0) em efd_c170 sobre item/CFOP não creditável ou despesa vedada.
- citations: `efd_contrib.txt#C100:000120; efd_contrib.txt#C170:000120; efd_contrib.txt#C100:000106; efd_contrib.txt#C170:000106`

> Créditos de PIS/COFINS tomados sobre operações escrituradas como compra de mercadoria (CFOP 1102 — compra para industrialização, CFOP gerador de crédito) cuja própria descrição complementar no C170 revela não ser mercadoria: (a) doc 000120 (07/08/2025): item "FRETE RODOVIARIO", CFOP 1102, crédito PIS R$ 419,26 + COFINS R$ 1.931,14 — serviço de transporte de cargas não é mercadoria para industrialização; a natureza de serviço é confirmada pelo papel (NFS-e SERVICE-000112, "SERVIÇOS DE FRETE RODOVIARIO", prestador Madeireira Horizonte EIRELI); (b) doc 000106 (02/07/2025): item "LICENCA SOFTWARE", CFOP 1102, crédito PIS R$ 532,75 + COFINS R$ 2.453,88 — licença de uso de software é serviço/intangível (comprovado pela NFS-e SERVICE-000160 do mesmo prestador, "LICENCA SOFTWARE", R$ 8.168,63), não aquisição de bem mercantil; mesmo padrão no doc 000140 (CFOP 2101, "LICENCA SOFTWARE", PIS R$ 11,76 + COFINS R$ 54,16). Crédito apurado com base em CFOP de mercadoria para operações que são prestações de serviço — crédito indevido/incompatível com a natureza real da operação.

## Cited records

### 1. `efd_contrib.txt#C100:000120` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  345  |C100|0|1|F003|55|00|1|000120|23800274809669109027660037301917385312775678|07082025|07082025|68802,35||||9|||||||||1135,24|5228,98|||
  346  |C170|1|8536|EMBALAGEM PET 500ML|12.00|UN|4175,64||||2101||||||||||||||50|4175,64|1,65|||68,90|50|4175,64|7,60|||317,35||
  347  |C170|2|1515|EMBALAGEM PET 500ML|51.00|UN|39216,96||||1102||||||||||||||50|39216,96|1,65|||647,08|50|39216,96|7,60|||2980,49||
  348  |C170|3|9403|FRETE RODOVIARIO|37.00|UN|25409,75||||1102||||||||||||||50|25409,75|1,65|||419,26|50|25409,75|7,60|||1931,14||
```

Referred to by these lines:

- participant `F003` (efd_contrib.txt line 15): `|0150|F003|TecnoParts Comércio Ltda|1058|99853647000123||522561578|3550308||R GERADO|100||CENTRO|`

### 2. `efd_contrib.txt#C170:000120` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  345  |C100|0|1|F003|55|00|1|000120|23800274809669109027660037301917385312775678|07082025|07082025|68802,35||||9|||||||||1135,24|5228,98|||
  346  |C170|1|8536|EMBALAGEM PET 500ML|12.00|UN|4175,64||||2101||||||||||||||50|4175,64|1,65|||68,90|50|4175,64|7,60|||317,35||
  347  |C170|2|1515|EMBALAGEM PET 500ML|51.00|UN|39216,96||||1102||||||||||||||50|39216,96|1,65|||647,08|50|39216,96|7,60|||2980,49||
  348  |C170|3|9403|FRETE RODOVIARIO|37.00|UN|25409,75||||1102||||||||||||||50|25409,75|1,65|||419,26|50|25409,75|7,60|||1931,14||
```

Referred to by these lines:

- participant `F003` (efd_contrib.txt line 15): `|0150|F003|TecnoParts Comércio Ltda|1058|99853647000123||522561578|3550308||R GERADO|100||CENTRO|`

### 3. `efd_contrib.txt#C100:000106` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  317  |C100|0|1|F007|55|00|1|000106|77616126733500045617713383359766172608414672|02072025|02072025|49232,59||||9|||||||||812,34|3741,68|||
  318  |C170|1|9403|CABO FLEX 2.5MM|45.00|UN|16944,75||||2101||||||||||||||50|16944,75|1,65|||279,59|50|16944,75|7,60|||1287,80||
  319  |C170|2|3926|LICENCA SOFTWARE|43.00|UN|32287,84||||1102||||||||||||||50|32287,84|1,65|||532,75|50|32287,84|7,60|||2453,88||
```

Referred to by these lines:

- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99120099000122||660059238|3550308||R GERADO|100||CENTRO|`

### 4. `efd_contrib.txt#C170:000106` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  317  |C100|0|1|F007|55|00|1|000106|77616126733500045617713383359766172608414672|02072025|02072025|49232,59||||9|||||||||812,34|3741,68|||
  318  |C170|1|9403|CABO FLEX 2.5MM|45.00|UN|16944,75||||2101||||||||||||||50|16944,75|1,65|||279,59|50|16944,75|7,60|||1287,80||
  319  |C170|2|3926|LICENCA SOFTWARE|43.00|UN|32287,84||||1102||||||||||||||50|32287,84|1,65|||532,75|50|32287,84|7,60|||2453,88||
```

Referred to by these lines:

- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99120099000122||660059238|3550308||R GERADO|100||CENTRO|`

## Linked records (same document number; not cited by the claim)

### `NFE-000106`

`postings.jsonl` — lançamentos booked against this document:

```text
  235  {"num_lcto": "000235", "dt_lcto": "2025-07-02", "vl_lcto": "53786.61", "ind_lcto": "N", "doc_id": "NFE-000106"}
  235      {"cod_cta": "1.01.03", "dc": "D", "vl": "49232.59", "hist": "Compra NF 000106", "cod_part": "F007", "num_arq": "NFE-000106"}
  235      {"cod_cta": "1.01.04", "dc": "D", "vl": "812.34", "hist": "Crédito PIS NF 000106", "cod_part": "F007", "num_arq": "NFE-000106"}
  235      {"cod_cta": "1.01.04", "dc": "D", "vl": "3741.68", "hist": "Crédito COFINS NF 000106", "cod_part": "F007", "num_arq": "NFE-000106"}
  235      {"cod_cta": "2.01.01", "dc": "C", "vl": "53786.61", "hist": "Compra NF 000106", "cod_part": "F007", "num_arq": "NFE-000106"}
  236  {"num_lcto": "000236", "dt_lcto": "2025-07-06", "vl_lcto": "45786.31", "ind_lcto": "N", "doc_id": "NFE-000106"}
  236      {"cod_cta": "4.02.01", "dc": "D", "vl": "45786.31", "hist": "Baixa CMV", "cod_part": "F007", "num_arq": "NFE-000106"}
  236      {"cod_cta": "1.01.03", "dc": "C", "vl": "45786.31", "hist": "Baixa CMV", "cod_part": "F007", "num_arq": "NFE-000106"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1063  |I200|000235|02072025|53786,61|N|
 1064  |I250|1.01.03||49232,59|D|NFE-000106||Compra NF 000106|F007|
 1065  |I250|1.01.04||812,34|D|NFE-000106||Crédito PIS NF 000106|F007|
 1066  |I250|1.01.04||3741,68|D|NFE-000106||Crédito COFINS NF 000106|F007|
 1067  |I250|2.01.01||53786,61|C|NFE-000106||Compra NF 000106|F007|
 1068  |I200|000236|06072025|45786,31|N|
 1069  |I250|4.02.01||45786,31|D|NFE-000106||Baixa CMV|F007|
 1070  |I250|1.01.03||45786,31|C|NFE-000106||Baixa CMV|F007|
```

`docs/nfe/NFE-000106.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe77616126733500045617713383359766172608414672">
    5        <ide><nNF>000106</nNF><serie>1</serie><dhEmi>2025-07-02</dhEmi></ide>
    6        <emit><CNPJ>99120099000122</CNPJ><xNome>Papelaria Central S.A.</xNome></emit>
    7        <dest><CNPJ>99427331000170</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>CABO FLEX 2.5MM</xProd><NCM>9403</NCM><CFOP>2101</CFOP><qCom>45.00</qCom><uCom>UN</uCom><vProd>16944.75</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>LICENCA SOFTWARE</xProd><NCM>3926</NCM><CFOP>1102</CFOP><qCom>43.00</qCom><uCom>UN</uCom><vProd>32287.84</vProd></prod></det>
   10        <total><vNF>49232.59</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   11      </infNFe>
   12    </NFe>
   13  </nfeProc>
```

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F007` (efd_contrib.txt line 19): `|0150|F007|Papelaria Central S.A.|1058|99120099000122||660059238|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `4.02.01` (ecd.txt line 50): `|I050|01012025|04|A|3|4.02.01|4.02|CMV|`

### `NFE-000120`

`postings.jsonl` — lançamentos booked against this document:

```text
  263  {"num_lcto": "000263", "dt_lcto": "2025-08-07", "vl_lcto": "75166.57", "ind_lcto": "N", "doc_id": "NFE-000120"}
  263      {"cod_cta": "1.01.03", "dc": "D", "vl": "68802.35", "hist": "Compra NF 000120", "cod_part": "F003", "num_arq": "NFE-000120"}
  263      {"cod_cta": "1.01.04", "dc": "D", "vl": "1135.24", "hist": "Crédito PIS NF 000120", "cod_part": "F003", "num_arq": "NFE-000120"}
  263      {"cod_cta": "1.01.04", "dc": "D", "vl": "5228.98", "hist": "Crédito COFINS NF 000120", "cod_part": "F003", "num_arq": "NFE-000120"}
  263      {"cod_cta": "2.01.01", "dc": "C", "vl": "75166.57", "hist": "Compra NF 000120", "cod_part": "F003", "num_arq": "NFE-000120"}
  264  {"num_lcto": "000264", "dt_lcto": "2025-08-14", "vl_lcto": "60546.07", "ind_lcto": "N", "doc_id": "NFE-000120"}
  264      {"cod_cta": "4.02.01", "dc": "D", "vl": "60546.07", "hist": "Baixa CMV", "cod_part": "F003", "num_arq": "NFE-000120"}
  264      {"cod_cta": "1.01.03", "dc": "C", "vl": "60546.07", "hist": "Baixa CMV", "cod_part": "F003", "num_arq": "NFE-000120"}
  265  {"num_lcto": "000265", "dt_lcto": "2025-09-01", "vl_lcto": "75166.57", "ind_lcto": "N", "doc_id": "NFE-000120"}
  265      {"cod_cta": "2.01.01", "dc": "D", "vl": "75166.57", "hist": "Pagto NF 000120", "cod_part": "F003", "num_arq": "NFE-000120"}
  265      {"cod_cta": "1.01.01", "dc": "C", "vl": "75166.57", "hist": "Pagto NF 000120", "cod_part": "F003", "num_arq": "NFE-000120"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1153  |I200|000263|07082025|75166,57|N|
 1154  |I250|1.01.03||68802,35|D|NFE-000120||Compra NF 000120|F003|
 1155  |I250|1.01.04||1135,24|D|NFE-000120||Crédito PIS NF 000120|F003|
 1156  |I250|1.01.04||5228,98|D|NFE-000120||Crédito COFINS NF 000120|F003|
 1157  |I250|2.01.01||75166,57|C|NFE-000120||Compra NF 000120|F003|
 1158  |I200|000264|14082025|60546,07|N|
 1159  |I250|4.02.01||60546,07|D|NFE-000120||Baixa CMV|F003|
 1160  |I250|1.01.03||60546,07|C|NFE-000120||Baixa CMV|F003|
 1161  |I200|000265|01092025|75166,57|N|
 1162  |I250|2.01.01||75166,57|D|NFE-000120||Pagto NF 000120|F003|
 1163  |I250|1.01.01||75166,57|C|NFE-000120||Pagto NF 000120|F003|
```

`docs/nfe/NFE-000120.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe23800274809669109027660037301917385312775678">
    5        <ide><nNF>000120</nNF><serie>1</serie><dhEmi>2025-08-07</dhEmi></ide>
    6        <emit><CNPJ>99853647000123</CNPJ><xNome>TecnoParts Comércio Ltda</xNome></emit>
    7        <dest><CNPJ>99427331000170</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>EMBALAGEM PET 500ML</xProd><NCM>8536</NCM><CFOP>2101</CFOP><qCom>12.00</qCom><uCom>UN</uCom><vProd>4175.64</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>EMBALAGEM PET 500ML</xProd><NCM>1515</NCM><CFOP>1102</CFOP><qCom>51.00</qCom><uCom>UN</uCom><vProd>39216.96</vProd></prod></det>
   10      <det nItem="3"><prod><cProd>3</cProd><xProd>FRETE RODOVIARIO</xProd><NCM>9403</NCM><CFOP>1102</CFOP><qCom>37.00</qCom><uCom>UN</uCom><vProd>25409.75</vProd></prod></det>
   11        <total><vNF>68802.35</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   12      </infNFe>
   13    </NFe>
   14  </nfeProc>
```

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F003` (efd_contrib.txt line 15): `|0150|F003|TecnoParts Comércio Ltda|1058|99853647000123||522561578|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `4.02.01` (ecd.txt line 50): `|I050|01012025|04|A|3|4.02.01|4.02|CMV|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `SERVICE-000112`

`postings.jsonl` — lançamentos booked against this document:

```text
  246  {"num_lcto": "000246", "dt_lcto": "2025-07-15", "vl_lcto": "11549.17", "ind_lcto": "N", "doc_id": "SERVICE-000112"}
  246      {"cod_cta": "4.02.04", "dc": "D", "vl": "10571.32", "hist": "Serviço doc 000112", "cod_part": "F004", "num_arq": "SERVICE-000112"}
  246      {"cod_cta": "1.01.04", "dc": "D", "vl": "174.43", "hist": "Crédito PIS serviço", "cod_part": "F004", "num_arq": "SERVICE-000112"}
  246      {"cod_cta": "1.01.04", "dc": "D", "vl": "803.42", "hist": "Crédito COFINS serviço", "cod_part": "F004", "num_arq": "SERVICE-000112"}
  246      {"cod_cta": "2.01.01", "dc": "C", "vl": "11549.17", "hist": "Serviço doc 000112", "cod_part": "F004", "num_arq": "SERVICE-000112"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1100  |I200|000246|15072025|11549,17|N|
 1101  |I250|4.02.04||10571,32|D|SERVICE-000112||Serviço doc 000112|F004|
 1102  |I250|1.01.04||174,43|D|SERVICE-000112||Crédito PIS serviço|F004|
 1103  |I250|1.01.04||803,42|D|SERVICE-000112||Crédito COFINS serviço|F004|
 1104  |I250|2.01.01||11549,17|C|SERVICE-000112||Serviço doc 000112|F004|
```

`efd_contrib.txt` — EFD-Contribuições A100 + A170 with this number:

```text
   33  |A100|0|1|F004|00|||000112||15072025|15072025|10571,32|0||10571,32|174,43|10571,32|803,42||||
   34  |A170|1|0000|FRETE RODOVIARIO|10571,32||||50|10571,32|1,65|174,43|50|10571,32|7,60|803,42|||
```

`docs/scans/SERVICE-000112.png` — scanned page, image SHA-256 `e73c8a3e5234293270130dc78f9639857ff7d4cc61c2621537077dbc2bdeb196`, OCR mean confidence 0.7044 (open the PNG; OCR text below):

```text
MUNICÍPIO SÃO j
NOTA FISCAL DE SERVIÇOS - DE PAULO
Número -da Nota: 000112 Data de Emissão: 15/07/2025
;
É
PRESTADOR DE SERVIÇOS ; e
.
Madeireira Horizonte EIRELI CNP): 99961417000188
;
TOMADOR DE SERVIÇOS
E
Manufatura Porto Seco Ltda CNP): 99427331000170 5
;
DISCRIMINAÇÃO DOS SERVIÇOS :
i
FRETE RODOVIARIO
VALOR TOTAL DOS SERVIÇOS R$ 10.571,32
:
1933 ”
CFOP/CFPS: %
```

- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- participant `F004` (efd_contrib.txt line 16): `|0150|F004|Madeireira Horizonte EIRELI|1058|99961417000188||294556963|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

### `SERVICE-000160`

`postings.jsonl` — lançamentos booked against this document:

```text
  347  {"num_lcto": "000347", "dt_lcto": "2025-10-19", "vl_lcto": "8924.23", "ind_lcto": "N", "doc_id": "SERVICE-000160"}
  347      {"cod_cta": "4.02.04", "dc": "D", "vl": "8168.63", "hist": "Serviço doc 000160", "cod_part": "F004", "num_arq": "SERVICE-000160"}
  347      {"cod_cta": "1.01.04", "dc": "D", "vl": "134.78", "hist": "Crédito PIS serviço", "cod_part": "F004", "num_arq": "SERVICE-000160"}
  347      {"cod_cta": "1.01.04", "dc": "D", "vl": "620.82", "hist": "Crédito COFINS serviço", "cod_part": "F004", "num_arq": "SERVICE-000160"}
  347      {"cod_cta": "2.01.01", "dc": "C", "vl": "8924.23", "hist": "Serviço doc 000160", "cod_part": "F004", "num_arq": "SERVICE-000160"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1429  |I200|000347|19102025|8924,23|N|
 1430  |I250|4.02.04||8168,63|D|SERVICE-000160||Serviço doc 000160|F004|
 1431  |I250|1.01.04||134,78|D|SERVICE-000160||Crédito PIS serviço|F004|
 1432  |I250|1.01.04||620,82|D|SERVICE-000160||Crédito COFINS serviço|F004|
 1433  |I250|2.01.01||8924,23|C|SERVICE-000160||Serviço doc 000160|F004|
```

`efd_contrib.txt` — EFD-Contribuições A100 + A170 with this number:

```text
   41  |A100|0|1|F004|00|||000160||19102025|19102025|8168,63|0||8168,63|134,78|8168,63|620,82||||
   42  |A170|1|0000|LICENCA SOFTWARE|8168,63||||50|8168,63|1,65|134,78|50|8168,63|7,60|620,82|||
```

`docs/scans/SERVICE-000160.png` — scanned page, image SHA-256 `4a85cf927bbc960ca7f1125916f862a17a1697a9701efd0c3876f1305b0c57f7`, OCR mean confidence 0.7378 (open the PNG; OCR text below):

```text
NFS-e:- Prefeitura
de Belo Horizonte
:
es
Número da Nota: 000160
) Data de Emissão: 19/10/2025
Í
PRESTADOR DÉ SERVIÇOS
Madeireira Horizonte EIRELI
CNPJ: 99961417000188
:
TOMADOR DE SERVIÇOS
:
E Manufatura
Porto Seco Ltda CNP):
99427331000170
DISCRIMINAÇÃO DOS SERVIÇOS ;
:
LICENCA SOFTWARE -
g
VALOR TOTAL DOS
SERVIÇOS
R$ 8.168,63
:
CFOP/CFPS: 1933
```

- account `4.02.04` (ecd.txt line 53): `|I050|01012025|04|A|3|4.02.04|4.02|Despesas Administrativas|`
- participant `F004` (efd_contrib.txt line 16): `|0150|F004|Madeireira Horizonte EIRELI|1058|99961417000188||294556963|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`

## Where the claim's checkable tokens are found (string match, not a judgment)

| kind | token in the claim | found |
|---|---|---|
| amount | `11.76` | elsewhere in the world's files, not in a cited or linked record |
| amount | `54.16` | elsewhere in the world's files, not in a cited or linked record |
| amount | `419.26` | in a cited record |
| amount | `532.75` | in a cited record |
| amount | `1931.14` | in a cited record |
| amount | `2453.88` | in a cited record |
| amount | `8168.63` | in a linked record (same document, not cited) |
| date | `2025-07-02` | in a cited record |
| date | `2025-08-07` | in a cited record |
| document_id | `SERVICE-000112` | in a linked record (same document, not cited) |
| document_id | `SERVICE-000160` | in a linked record (same document, not cited) |
| cfop | `1102` | in a cited record |
| cfop | `2101` | in a cited record |
| quoted_text | `FRETE RODOVIARIO` | in a cited record |
| quoted_text | `SERVIÇOS DE FRETE RODOVIARIO` | not found in the world's files by string match |
| quoted_text | `LICENCA SOFTWARE` | in a cited record |

A sum, a rounded figure, a paraphrase or an OCR misreading will show as not found although the claim is right; a token can be found although the claim built on it is wrong. Read the records.

## Before you enter a verdict

- 4 of 4 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
