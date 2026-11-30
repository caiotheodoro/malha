# Evidence sheet 083 — `d980dd0eddaa`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00641` (pool `v22`, seed 641, noise `clean`) |
| world hash | `2c35243ebd13e4048d479660709972e59d27bc4fdada3d42b725467b0ec4d0dc` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise clean --seeds 641-641 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/clean/seed641/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `cutoff_violation`
- class as `taxonomy.json` describes it: Competence violation: document dated in one period posted in another without accrual treatment.
- class as the agent's instructions describe it: NF-e/documento emitido em um mês/ano mas lançado em período seguinte (compare efd_c100.dt_doc / nfe_xml.dt_emi com postings.dt_lcto / ecd_i200.dt_lcto).
- citations: `efd_contrib.txt#C100:000193; efd_contrib.txt#C100:000194; efd_contrib.txt#C100:000195; efd_contrib.txt#C100:000201; efd_contrib.txt#C100:000202; postings.txt#POSTING:000193`

The finding carries no explanatory text: the claim is the class and the citations alone.

## Cited records

### 1. `efd_contrib.txt#C100:000193` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  486  |C100|1|0|C001|55|00|1|000193|06958108075801563597781799138280996718886422|12122025|12122025|172859,65||||9|||||||||2852,18|13137,33|||
  487  |C170|1|8471|SERVICOS DE MANUTENCAO|40.00|UN|108496,40||||5101||||||||||||||01|108496,40|1,65|||1790,19|01|108496,40|7,60|||8245,73||
  488  |C170|2|8536|MOTOR ELETRICO 5CV|25.00|UN|64363,25||||6101||||||||||||||01|64363,25|1,65|||1061,99|01|64363,25|7,60|||4891,61||
```

Referred to by these lines:

- participant `C001` (efd_contrib.txt line 5): `|0150|C001|Comercial Aurora Ltda|1058|99449824000100||669776682|3550308||R GERADO|100||CENTRO|`

### 2. `efd_contrib.txt#C100:000194` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  489  |C100|1|0|C001|55|00|1|000194|40300259254620695248034594888222952643528939|25122025|25122025|2424,60||||9|||||||||40,01|184,27|||
  490  |C170|1|8471|CABO FLEX 2.5MM|4.00|UN|2424,60||||6108||||||||||||||01|2424,60|1,65|||40,01|01|2424,60|7,60|||184,27||
```

Referred to by these lines:

- participant `C001` (efd_contrib.txt line 5): `|0150|C001|Comercial Aurora Ltda|1058|99449824000100||669776682|3550308||R GERADO|100||CENTRO|`

### 3. `efd_contrib.txt#C100:000195` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  491  |C100|1|0|C005|55|00|1|000195|52476602339888946362490444660576152804451661|27122025|27122025|69266,19||||9|||||||||1142,89|5264,23|||
  492  |C170|1|2201|MOTOR ELETRICO 5CV|1.00|UN|2948,98||||5102||||||||||||||01|2948,98|1,65|||48,66|01|2948,98|7,60|||224,12||
  493  |C170|2|3904|LICENCA SOFTWARE|33.00|UN|55044,33||||6101||||||||||||||01|55044,33|1,65|||908,23|01|55044,33|7,60|||4183,37||
  494  |C170|3|9403|PAPEL A4 BRANCO|8.00|UN|11272,88||||6108||||||||||||||01|11272,88|1,65|||186|01|11272,88|7,60|||856,74||
```

Referred to by these lines:

- participant `C005` (efd_contrib.txt line 9): `|0150|C005|Serralheria Boa Vista ME|1058|99596157000199||957023804|3550308||R GERADO|100||CENTRO|`

### 4. `efd_contrib.txt#C100:000201` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  509  |C100|0|1|F002|55|00|1|000201|43490898420306857739015671203530867624944703|22122025|22122025|26195,04||||9|||||||||432,22|1990,82|||
  510  |C170|1|3904|EMBALAGEM PET 500ML|28.00|UN|6505,24||||2108||||||||||||||50|6505,24|1,65|||107,34|50|6505,24|7,60|||494,40||
  511  |C170|2|2201|TINTA EPOXI CINZA|26.00|UN|2943,20||||1101||||||||||||||50|2943,20|1,65|||48,56|50|2943,20|7,60|||223,68||
  512  |C170|3|2710|CONSULTORIA TECNICA|39.00|UN|16746,60||||1102||||||||||||||50|16746,60|1,65|||276,32|50|16746,60|7,60|||1272,74||
```

Referred to by these lines:

- participant `F002` (efd_contrib.txt line 14): `|0150|F002|Química Farol Indústria S.A.|1058|99864569000162||310551702|3550308||R GERADO|100||CENTRO|`

### 5. `efd_contrib.txt#C100:000202` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  513  |C100|0|1|F009|55|00|1|000202|51360129117148285883628144545395791389438712|18122025|18122025|44623,88||||9|||||||||736,29|3391,41|||
  514  |C170|1|1515|TINTA EPOXI CINZA|44.00|UN|1653,96||||1102||||||||||||||50|1653,96|1,65|||27,29|50|1653,96|7,60|||125,70||
  515  |C170|2|8471|OLEO LUBRIFICANTE|56.00|UN|42969,92||||2101||||||||||||||50|42969,92|1,65|||709|50|42969,92|7,60|||3265,71||
```

Referred to by these lines:

- participant `F009` (efd_contrib.txt line 21): `|0150|F009|Cooperativa Semente Boa|1058|99529751000167||286486162|3550308||R GERADO|100||CENTRO|`

### 6. `postings.txt#POSTING:000193` — resolved

- file: `postings.jsonl`
- read as: lançamento in postings.jsonl whose num_lcto equals the key
- note: cited as 'postings.txt'; the world file is postings.jsonl (the agent saw it as the SQL table `postings`)

```text
  193  {"num_lcto": "000193", "dt_lcto": "2025-05-28", "vl_lcto": "89276.44", "ind_lcto": "N", "doc_id": "PAYROLL-000088"}
  193      {"cod_cta": "4.02.02", "dc": "D", "vl": "89276.44", "hist": "Folha do mês", "cod_part": null, "num_arq": "PAYROLL-000088"}
  193      {"cod_cta": "2.01.02", "dc": "C", "vl": "89276.44", "hist": "Folha do mês", "cod_part": null, "num_arq": "PAYROLL-000088"}
```

Referred to by these lines:

- account `4.02.02` (ecd.txt line 51): `|I050|01012025|04|A|3|4.02.02|4.02|Despesas com Pessoal|`
- account `2.01.02` (ecd.txt line 36): `|I050|01012025|02|A|3|2.01.02|2.01|Obrigações Trabalhistas|`

## Linked records (same document number; not cited by the claim)

### `NFE-000193`

`postings.jsonl` — lançamentos booked against this document:

```text
  423  {"num_lcto": "000423", "dt_lcto": "2025-12-12", "vl_lcto": "172859.65", "ind_lcto": "N", "doc_id": "NFE-000193"}
  423      {"cod_cta": "1.01.02", "dc": "D", "vl": "172859.65", "hist": "Venda NF 000193", "cod_part": "C001", "num_arq": "NFE-000193"}
  423      {"cod_cta": "4.01.01", "dc": "C", "vl": "172859.65", "hist": "Venda NF 000193", "cod_part": "C001", "num_arq": "NFE-000193"}
  424  {"num_lcto": "000424", "dt_lcto": "2026-01-04", "vl_lcto": "172859.65", "ind_lcto": "N", "doc_id": "NFE-000193"}
  424      {"cod_cta": "1.01.01", "dc": "D", "vl": "172859.65", "hist": "Recebimento NF 000193", "cod_part": "C001", "num_arq": "NFE-000193"}
  424      {"cod_cta": "1.01.02", "dc": "C", "vl": "172859.65", "hist": "Recebimento NF 000193", "cod_part": "C001", "num_arq": "NFE-000193"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1686  |I200|000423|12122025|172859,65|N|
 1687  |I250|1.01.02||172859,65|D|NFE-000193||Venda NF 000193|C001|
 1688  |I250|4.01.01||172859,65|C|NFE-000193||Venda NF 000193|C001|
 1689  |I200|000424|04012026|172859,65|N|
 1690  |I250|1.01.01||172859,65|D|NFE-000193||Recebimento NF 000193|C001|
 1691  |I250|1.01.02||172859,65|C|NFE-000193||Recebimento NF 000193|C001|
```

`docs/nfe/NFE-000193.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe06958108075801563597781799138280996718886422">
    5        <ide><nNF>000193</nNF><serie>1</serie><dhEmi>2025-12-12</dhEmi></ide>
    6        <emit><CNPJ>99991619000172</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></emit>
    7        <dest><CNPJ>99449824000100</CNPJ><xNome>Comercial Aurora Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>SERVICOS DE MANUTENCAO</xProd><NCM>8471</NCM><CFOP>5101</CFOP><qCom>40.00</qCom><uCom>UN</uCom><vProd>108496.40</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>MOTOR ELETRICO 5CV</xProd><NCM>8536</NCM><CFOP>6101</CFOP><qCom>25.00</qCom><uCom>UN</uCom><vProd>64363.25</vProd></prod></det>
   10        <total><vNF>172859.65</vNF><vPIS>2852.18</vPIS><vCOFINS>13137.33</vCOFINS></total>
   11      </infNFe>
   12    </NFe>
   13  </nfeProc>
```

`docs/scans/NFE-000193-CANH.png` — scanned page, image SHA-256 `e7593b8a46fcde304c72dff667eed4d9ea9835acd90f1a3c632eea7054f549d7`, OCR mean confidence 1.0 (open the PNG; OCR text below):

```text
CANHOTO DE ENTREGA
NF-e Nº 000193  SÉRIE 1
EMISSÃO: 12/12/2025
DESTINATÁRIO: Comercial Aurora Ltda
CNPJ: 99449824000100
RECEBEMOS EM:
12/12/2025
ASSINATURA: _______________________
VALOR TOTAL R$ 172.859,65
```

`docs/scans/NFE-000193.png` — scanned page, image SHA-256 `00966c442b0e161c36980dd869c9157ab618c6fdaa4dcd7df5bad96ccab27662`, OCR mean confidence 1.0 (open the PNG; OCR text below):

```text
DANFE Nº 000193
SÉRIE 1
Documento Auxiliar da Nota Fiscal Eletrônica
Chave de Acesso
0695 8108 0758 0156 3597 7817 9913 8280 9967 1888 6422
EMITENTE: Manufatura Porto Seco Ltda DATA DE EMISSÃO: 12/12/2025
CNPJ: 99991619000172
DESTINATÁRIO: Comercial Aurora Ltda
CNPJ: 99449824000100
DADOS DO PRODUTO / SERVIÇO
DESCRIÇÃO CFOP QTD VLR UNIT VLR TOTAL
SERVICOS DE MANUTENCAO 5101 40,00 2.712,41 108.496,40
MOTOR ELETRICO 5CV 6101 25,00 2.574,53 64.363,25
CÁLCULO DO IMPOSTO
VALOR TOTAL DA NOTA R$ 172.859,65
```

- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`
- participant `C001` (efd_contrib.txt line 5): `|0150|C001|Comercial Aurora Ltda|1058|99449824000100||669776682|3550308||R GERADO|100||CENTRO|`
- account `4.01.01` (ecd.txt line 47): `|I050|01012025|04|A|3|4.01.01|4.01|Receita de Vendas|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `NFE-000194`

`postings.jsonl` — lançamentos booked against this document:

```text
  425  {"num_lcto": "000425", "dt_lcto": "2025-12-25", "vl_lcto": "2424.60", "ind_lcto": "N", "doc_id": "NFE-000194"}
  425      {"cod_cta": "1.01.02", "dc": "D", "vl": "2424.60", "hist": "Venda NF 000194", "cod_part": "C001", "num_arq": "NFE-000194"}
  425      {"cod_cta": "4.01.01", "dc": "C", "vl": "2424.60", "hist": "Venda NF 000194", "cod_part": "C001", "num_arq": "NFE-000194"}
  426  {"num_lcto": "000426", "dt_lcto": "2026-01-04", "vl_lcto": "2424.60", "ind_lcto": "N", "doc_id": "NFE-000194"}
  426      {"cod_cta": "1.01.01", "dc": "D", "vl": "2424.60", "hist": "Recebimento NF 000194", "cod_part": "C001", "num_arq": "NFE-000194"}
  426      {"cod_cta": "1.01.02", "dc": "C", "vl": "2424.60", "hist": "Recebimento NF 000194", "cod_part": "C001", "num_arq": "NFE-000194"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1692  |I200|000425|25122025|2424,60|N|
 1693  |I250|1.01.02||2424,60|D|NFE-000194||Venda NF 000194|C001|
 1694  |I250|4.01.01||2424,60|C|NFE-000194||Venda NF 000194|C001|
 1695  |I200|000426|04012026|2424,60|N|
 1696  |I250|1.01.01||2424,60|D|NFE-000194||Recebimento NF 000194|C001|
 1697  |I250|1.01.02||2424,60|C|NFE-000194||Recebimento NF 000194|C001|
```

`docs/nfe/NFE-000194.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe40300259254620695248034594888222952643528939">
    5        <ide><nNF>000194</nNF><serie>1</serie><dhEmi>2025-12-25</dhEmi></ide>
    6        <emit><CNPJ>99991619000172</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></emit>
    7        <dest><CNPJ>99449824000100</CNPJ><xNome>Comercial Aurora Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>CABO FLEX 2.5MM</xProd><NCM>8471</NCM><CFOP>6108</CFOP><qCom>4.00</qCom><uCom>UN</uCom><vProd>2424.60</vProd></prod></det>
    9        <total><vNF>2424.60</vNF><vPIS>40.01</vPIS><vCOFINS>184.27</vCOFINS></total>
   10      </infNFe>
   11    </NFe>
   12  </nfeProc>
```

- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`
- participant `C001` (efd_contrib.txt line 5): `|0150|C001|Comercial Aurora Ltda|1058|99449824000100||669776682|3550308||R GERADO|100||CENTRO|`
- account `4.01.01` (ecd.txt line 47): `|I050|01012025|04|A|3|4.01.01|4.01|Receita de Vendas|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `NFE-000195`

`postings.jsonl` — lançamentos booked against this document:

```text
  427  {"num_lcto": "000427", "dt_lcto": "2025-12-27", "vl_lcto": "69266.19", "ind_lcto": "N", "doc_id": "NFE-000195"}
  427      {"cod_cta": "1.01.02", "dc": "D", "vl": "69266.19", "hist": "Venda NF 000195", "cod_part": "C005", "num_arq": "NFE-000195"}
  427      {"cod_cta": "4.01.01", "dc": "C", "vl": "69266.19", "hist": "Venda NF 000195", "cod_part": "C005", "num_arq": "NFE-000195"}
  428  {"num_lcto": "000428", "dt_lcto": "2026-01-19", "vl_lcto": "69266.19", "ind_lcto": "N", "doc_id": "NFE-000195"}
  428      {"cod_cta": "1.01.01", "dc": "D", "vl": "69266.19", "hist": "Recebimento NF 000195", "cod_part": "C005", "num_arq": "NFE-000195"}
  428      {"cod_cta": "1.01.02", "dc": "C", "vl": "69266.19", "hist": "Recebimento NF 000195", "cod_part": "C005", "num_arq": "NFE-000195"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1698  |I200|000427|27122025|69266,19|N|
 1699  |I250|1.01.02||69266,19|D|NFE-000195||Venda NF 000195|C005|
 1700  |I250|4.01.01||69266,19|C|NFE-000195||Venda NF 000195|C005|
 1701  |I200|000428|19012026|69266,19|N|
 1702  |I250|1.01.01||69266,19|D|NFE-000195||Recebimento NF 000195|C005|
 1703  |I250|1.01.02||69266,19|C|NFE-000195||Recebimento NF 000195|C005|
```

`docs/nfe/NFE-000195.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe52476602339888946362490444660576152804451661">
    5        <ide><nNF>000195</nNF><serie>1</serie><dhEmi>2025-12-27</dhEmi></ide>
    6        <emit><CNPJ>99991619000172</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></emit>
    7        <dest><CNPJ>99596157000199</CNPJ><xNome>Serralheria Boa Vista ME</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>MOTOR ELETRICO 5CV</xProd><NCM>2201</NCM><CFOP>5102</CFOP><qCom>1.00</qCom><uCom>UN</uCom><vProd>2948.98</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>LICENCA SOFTWARE</xProd><NCM>3904</NCM><CFOP>6101</CFOP><qCom>33.00</qCom><uCom>UN</uCom><vProd>55044.33</vProd></prod></det>
   10      <det nItem="3"><prod><cProd>3</cProd><xProd>PAPEL A4 BRANCO</xProd><NCM>9403</NCM><CFOP>6108</CFOP><qCom>8.00</qCom><uCom>UN</uCom><vProd>11272.88</vProd></prod></det>
   11        <total><vNF>69266.19</vNF><vPIS>1142.89</vPIS><vCOFINS>5264.23</vCOFINS></total>
   12      </infNFe>
   13    </NFe>
   14  </nfeProc>
```

`docs/scans/NFE-000195-CANH.png` — scanned page, image SHA-256 `f9741f9bd7df81ecd1079ceaa50607615570a22c2f789a270090ee2d9d02ae24`, OCR mean confidence 1.0 (open the PNG; OCR text below):

```text
CANHOTO DE ENTREGA
NF-e Nº 000195  SÉRIE 1
EMISSÃO: 27/12/2025
DESTINATÁRIO: Serralheria Boa Vista ME
CNPJ: 99596157000199
RECEBEMOS EM:
27/12/2025
ASSINATURA: _______________________
VALOR TOTAL R$ 69.266,19
```

`docs/scans/NFE-000195.png` — scanned page, image SHA-256 `ad9145e76cd40ed4efb7d48f96cbd28784a5d7ae53ece62e0aece243cf8cf2ca`, OCR mean confidence 1.0 (open the PNG; OCR text below):

```text
DANFE Nº 000195
SÉRIE 1
Documento Auxiliar da Nota Fiscal Eletrônica
Chave de Acesso
5247 6602 3398 8894 6362 4904 4466 0576 1528 0445 1661
EMITENTE: Manufatura Porto Seco Ltda DATA DE EMISSÃO: 27/12/2025
CNPJ: 99991619000172
DESTINATÁRIO: Serralheria Boa Vista ME
CNPJ: 99596157000199
DADOS DO PRODUTO / SERVIÇO
DESCRIÇÃO CFOP QTD VLR UNIT VLR TOTAL
MOTOR ELETRICO 5CV 5102 1,00 3.745,20 3.745,20
LICENCA SOFTWARE 6101 33,00 2.118,37 69.906,30
PAPEL A4 BRANCO 6108 8,00 1.789,57 14.316,56
CÁLCULO DO IMPOSTO
VALOR TOTAL DA NOTA R$ 87.968,06
```

- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`
- participant `C005` (efd_contrib.txt line 9): `|0150|C005|Serralheria Boa Vista ME|1058|99596157000199||957023804|3550308||R GERADO|100||CENTRO|`
- account `4.01.01` (ecd.txt line 47): `|I050|01012025|04|A|3|4.01.01|4.01|Receita de Vendas|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `NFE-000201`

`postings.jsonl` — lançamentos booked against this document:

```text
  441  {"num_lcto": "000441", "dt_lcto": "2025-12-22", "vl_lcto": "28618.08", "ind_lcto": "N", "doc_id": "NFE-000201"}
  441      {"cod_cta": "1.01.03", "dc": "D", "vl": "26195.04", "hist": "Compra NF 000201", "cod_part": "F002", "num_arq": "NFE-000201"}
  441      {"cod_cta": "1.01.04", "dc": "D", "vl": "432.22", "hist": "Crédito PIS NF 000201", "cod_part": "F002", "num_arq": "NFE-000201"}
  441      {"cod_cta": "1.01.04", "dc": "D", "vl": "1990.82", "hist": "Crédito COFINS NF 000201", "cod_part": "F002", "num_arq": "NFE-000201"}
  441      {"cod_cta": "2.01.01", "dc": "C", "vl": "28618.08", "hist": "Compra NF 000201", "cod_part": "F002", "num_arq": "NFE-000201"}
  442  {"num_lcto": "000442", "dt_lcto": "2026-01-21", "vl_lcto": "28618.08", "ind_lcto": "N", "doc_id": "NFE-000201"}
  442      {"cod_cta": "2.01.01", "dc": "D", "vl": "28618.08", "hist": "Pagto NF 000201", "cod_part": "F002", "num_arq": "NFE-000201"}
  442      {"cod_cta": "1.01.01", "dc": "C", "vl": "28618.08", "hist": "Pagto NF 000201", "cod_part": "F002", "num_arq": "NFE-000201"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1746  |I200|000441|22122025|28618,08|N|
 1747  |I250|1.01.03||26195,04|D|NFE-000201||Compra NF 000201|F002|
 1748  |I250|1.01.04||432,22|D|NFE-000201||Crédito PIS NF 000201|F002|
 1749  |I250|1.01.04||1990,82|D|NFE-000201||Crédito COFINS NF 000201|F002|
 1750  |I250|2.01.01||28618,08|C|NFE-000201||Compra NF 000201|F002|
 1751  |I200|000442|21012026|28618,08|N|
 1752  |I250|2.01.01||28618,08|D|NFE-000201||Pagto NF 000201|F002|
 1753  |I250|1.01.01||28618,08|C|NFE-000201||Pagto NF 000201|F002|
```

`docs/nfe/NFE-000201.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe43490898420306857739015671203530867624944703">
    5        <ide><nNF>000201</nNF><serie>1</serie><dhEmi>2025-12-22</dhEmi></ide>
    6        <emit><CNPJ>99864569000162</CNPJ><xNome>Química Farol Indústria S.A.</xNome></emit>
    7        <dest><CNPJ>99991619000172</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>EMBALAGEM PET 500ML</xProd><NCM>3904</NCM><CFOP>2108</CFOP><qCom>28.00</qCom><uCom>UN</uCom><vProd>6505.24</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>TINTA EPOXI CINZA</xProd><NCM>2201</NCM><CFOP>1101</CFOP><qCom>26.00</qCom><uCom>UN</uCom><vProd>2943.20</vProd></prod></det>
   10      <det nItem="3"><prod><cProd>3</cProd><xProd>CONSULTORIA TECNICA</xProd><NCM>2710</NCM><CFOP>1102</CFOP><qCom>39.00</qCom><uCom>UN</uCom><vProd>16746.60</vProd></prod></det>
   11        <total><vNF>26195.04</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   12      </infNFe>
   13    </NFe>
   14  </nfeProc>
```

`docs/scans/NFE-000201.png` — scanned page, image SHA-256 `256447c29ad294d7cf4c7f3d9a7abce954cbb400c38e54f25d212378c1e63e41`, OCR mean confidence 1.0 (open the PNG; OCR text below):

```text
DANFE Nº 000201
SÉRIE 1
Documento Auxiliar da Nota Fiscal Eletrônica
Chave de Acesso
4349 0898 4203 0685 7739 0156 7120 3530 8676 2494 4703
EMITENTE: Química Farol Indústria S.A. DATA DE EMISSÃO: 22/12/2025
CNPJ: 99864569000162
DESTINATÁRIO: Manufatura Porto Seco Ltda
CNPJ: 99991619000172
DADOS DO PRODUTO / SERVIÇO
DESCRIÇÃO CFOP QTD VLR UNIT VLR TOTAL
EMBALAGEM PET 500ML 2108 28,00 232,33 6.505,24
TINTA EPOXI CINZA 1101 26,00 113,20 2.943,20
CONSULTORIA TECNICA 1102 39,00 429,40 16.746,60
CÁLCULO DO IMPOSTO
VALOR TOTAL DA NOTA R$ 26.195,04
```

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F002` (efd_contrib.txt line 14): `|0150|F002|Química Farol Indústria S.A.|1058|99864569000162||310551702|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `NFE-000202`

`postings.jsonl` — lançamentos booked against this document:

```text
  443  {"num_lcto": "000443", "dt_lcto": "2025-12-18", "vl_lcto": "48751.58", "ind_lcto": "N", "doc_id": "NFE-000202"}
  443      {"cod_cta": "1.01.03", "dc": "D", "vl": "44623.88", "hist": "Compra NF 000202", "cod_part": "F009", "num_arq": "NFE-000202"}
  443      {"cod_cta": "1.01.04", "dc": "D", "vl": "736.29", "hist": "Crédito PIS NF 000202", "cod_part": "F009", "num_arq": "NFE-000202"}
  443      {"cod_cta": "1.01.04", "dc": "D", "vl": "3391.41", "hist": "Crédito COFINS NF 000202", "cod_part": "F009", "num_arq": "NFE-000202"}
  443      {"cod_cta": "2.01.01", "dc": "C", "vl": "48751.58", "hist": "Compra NF 000202", "cod_part": "F009", "num_arq": "NFE-000202"}
  444  {"num_lcto": "000444", "dt_lcto": "2025-12-22", "vl_lcto": "39269.01", "ind_lcto": "N", "doc_id": "NFE-000202"}
  444      {"cod_cta": "4.02.01", "dc": "D", "vl": "39269.01", "hist": "Baixa CMV", "cod_part": "F009", "num_arq": "NFE-000202"}
  444      {"cod_cta": "1.01.03", "dc": "C", "vl": "39269.01", "hist": "Baixa CMV", "cod_part": "F009", "num_arq": "NFE-000202"}
  445  {"num_lcto": "000445", "dt_lcto": "2026-01-01", "vl_lcto": "48751.58", "ind_lcto": "N", "doc_id": "NFE-000202"}
  445      {"cod_cta": "2.01.01", "dc": "D", "vl": "48751.58", "hist": "Pagto NF 000202", "cod_part": "F009", "num_arq": "NFE-000202"}
  445      {"cod_cta": "1.01.01", "dc": "C", "vl": "48751.58", "hist": "Pagto NF 000202", "cod_part": "F009", "num_arq": "NFE-000202"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
 1754  |I200|000443|18122025|48751,58|N|
 1755  |I250|1.01.03||44623,88|D|NFE-000202||Compra NF 000202|F009|
 1756  |I250|1.01.04||736,29|D|NFE-000202||Crédito PIS NF 000202|F009|
 1757  |I250|1.01.04||3391,41|D|NFE-000202||Crédito COFINS NF 000202|F009|
 1758  |I250|2.01.01||48751,58|C|NFE-000202||Compra NF 000202|F009|
 1759  |I200|000444|22122025|39269,01|N|
 1760  |I250|4.02.01||39269,01|D|NFE-000202||Baixa CMV|F009|
 1761  |I250|1.01.03||39269,01|C|NFE-000202||Baixa CMV|F009|
 1762  |I200|000445|01012026|48751,58|N|
 1763  |I250|2.01.01||48751,58|D|NFE-000202||Pagto NF 000202|F009|
 1764  |I250|1.01.01||48751,58|C|NFE-000202||Pagto NF 000202|F009|
```

`docs/nfe/NFE-000202.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe51360129117148285883628144545395791389438712">
    5        <ide><nNF>000202</nNF><serie>1</serie><dhEmi>2025-12-18</dhEmi></ide>
    6        <emit><CNPJ>99529751000167</CNPJ><xNome>Cooperativa Semente Boa</xNome></emit>
    7        <dest><CNPJ>99991619000172</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>TINTA EPOXI CINZA</xProd><NCM>1515</NCM><CFOP>1102</CFOP><qCom>44.00</qCom><uCom>UN</uCom><vProd>1653.96</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>OLEO LUBRIFICANTE</xProd><NCM>8471</NCM><CFOP>2101</CFOP><qCom>56.00</qCom><uCom>UN</uCom><vProd>42969.92</vProd></prod></det>
   10        <total><vNF>44623.88</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   11      </infNFe>
   12    </NFe>
   13  </nfeProc>
```

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F009` (efd_contrib.txt line 21): `|0150|F009|Cooperativa Semente Boa|1058|99529751000167||286486162|3550308||R GERADO|100||CENTRO|`
- account `1.01.04` (ecd.txt line 29): `|I050|01012025|01|A|3|1.01.04|1.01|PIS/COFINS a Recuperar|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `4.02.01` (ecd.txt line 50): `|I050|01012025|04|A|3|4.02.01|4.02|CMV|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

## Where the claim's checkable tokens are found (string match, not a judgment)

The claim text holds no amount, date, CNPJ, document id, account, CFOP or quoted string to look for.

## Before you enter a verdict

- 6 of 6 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
