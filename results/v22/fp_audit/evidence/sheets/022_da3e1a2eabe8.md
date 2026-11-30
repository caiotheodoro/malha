# Evidence sheet 022 — `da3e1a2eabe8`

Written by `scripts/build_v22_fp_evidence.py`; do not edit. A program found the records below. It did not judge the claim, and nothing here is a verdict. No arm, model, category or injected-defect information is on this sheet.

| | |
|---|---|
| world | `malha-2025-00653` (pool `v22`, seed 653, noise `noisy_scan`) |
| world hash | `0ebecd8a842e8623d17c4e2c4943d76eda283d44422e2afbea62ae2a34bbbd8e` (equals the committed manifest) |
| regenerate | `uv run python scripts/verify_pool_repro.py --slice confirmatory --noise noisy_scan --seeds 653-653 --workers 1 --keep --pool <scratch>` |
| world directory | `<scratch>/confirmatory/noisy_scan/seed653/` |

## The claim under audit

Model-written text copied from the blind sheet. It is the thing being judged, not evidence for itself.

- claimed class: `cutoff_violation`
- class as `taxonomy.json` describes it: Competence violation: document dated in one period posted in another without accrual treatment.
- class as the agent's instructions describe it: NF-e/documento emitido em um mês/ano mas lançado em período seguinte (compare efd_c100.dt_doc / nfe_xml.dt_emi com postings.dt_lcto / ecd_i200.dt_lcto).
- citations: `efd_contrib.txt#C100:000015; postings#POSTING:000028; efd_contrib.txt#C100:000025; postings#POSTING:000050; efd_contrib.txt#C100:000051; postings#POSTING:000106`

The finding carries no explanatory text: the claim is the class and the citations alone.

## Cited records

### 1. `efd_contrib.txt#C100:000015` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
   92  |C100|0|1|F008|55|00|1|000015|75480213024412047008574335381377597336783077|24012025|24012025|45247,22||||9|||||||||0|0|||
   93  |C170|1|8471|CABO FLEX 2.5MM|40.00|UN|6813,60||||1556||||||||||||||70|0|0|||0|70|0|0|||0||
   94  |C170|2|8471|ROLAMENTO 6204|60.00|UN|26544||||1556||||||||||||||70|0|0|||0|70|0|0|||0||
   95  |C170|3|2201|RESINA POLIETILENO|46.00|UN|11889,62||||1556||||||||||||||70|0|0|||0|70|0|0|||0||
```

Referred to by these lines:

- participant `F008` (efd_contrib.txt line 20): `|0150|F008|Ferragens São Jorge ME|1058|99737357000114||706193454|3550308||R GERADO|100||CENTRO|`

### 2. `postings#POSTING:000028` — resolved

- file: `postings.jsonl`
- read as: lançamento in postings.jsonl whose num_lcto equals the key
- note: cited as 'postings'; the world file is postings.jsonl (the agent saw it as the SQL table `postings`)

```text
   28  {"num_lcto": "000028", "dt_lcto": "2025-02-21", "vl_lcto": "45247.22", "ind_lcto": "N", "doc_id": "NFE-000015"}
   28      {"cod_cta": "2.01.01", "dc": "D", "vl": "45247.22", "hist": "Pagto NF 000015", "cod_part": "F008", "num_arq": "NFE-000015"}
   28      {"cod_cta": "1.01.01", "dc": "C", "vl": "45247.22", "hist": "Pagto NF 000015", "cod_part": "F008", "num_arq": "NFE-000015"}
```

Referred to by these lines:

- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- participant `F008` (efd_contrib.txt line 20): `|0150|F008|Ferragens São Jorge ME|1058|99737357000114||706193454|3550308||R GERADO|100||CENTRO|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### 3. `efd_contrib.txt#C100:000025` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  111  |C100|1|0|C004|55|00|1|000025|29491787725429978510419424485242910202347904|21022025|21022025|41208,65||||9|||||||||679,94|3131,86|||
  112  |C170|1|4802|OLEO LUBRIFICANTE|35.00|UN|41208,65||||5101||||||||||||||01|41208,65|1,65|||679,94|01|41208,65|7,60|||3131,86||
```

Referred to by these lines:

- participant `C004` (efd_contrib.txt line 8): `|0150|C004|Prisma Componentes Ltda|1058|99582677000142||581051601|3550308||R GERADO|100||CENTRO|`

### 4. `postings#POSTING:000050` — resolved

- file: `postings.jsonl`
- read as: lançamento in postings.jsonl whose num_lcto equals the key
- note: cited as 'postings'; the world file is postings.jsonl (the agent saw it as the SQL table `postings`)

```text
   50  {"num_lcto": "000050", "dt_lcto": "2025-03-17", "vl_lcto": "41208.65", "ind_lcto": "N", "doc_id": "NFE-000025"}
   50      {"cod_cta": "1.01.01", "dc": "D", "vl": "41208.65", "hist": "Recebimento NF 000025", "cod_part": "C004", "num_arq": "NFE-000025"}
   50      {"cod_cta": "1.01.02", "dc": "C", "vl": "41208.65", "hist": "Recebimento NF 000025", "cod_part": "C004", "num_arq": "NFE-000025"}
```

Referred to by these lines:

- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`
- participant `C004` (efd_contrib.txt line 8): `|0150|C004|Prisma Componentes Ltda|1058|99582677000142||581051601|3550308||R GERADO|100||CENTRO|`
- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`

### 5. `efd_contrib.txt#C100:000051` — resolved

- file: `efd_contrib.txt`
- read as: lines of record C100 in efd_contrib.txt with a field equal to the key, with its child lines

```text
  156  |C100|1|0|C008|55|00|1|000051|70986578100212582118681196700989678667511062|08042025|08042025|189954,65||||9|||||||||3134,25|14436,55|||
  157  |C170|1|1515|CHAPA ACO 3MM|32.00|UN|5390,40||||6108||||||||||||||01|5390,40|1,65|||88,94|01|5390,40|7,60|||409,67||
  158  |C170|2|8536|LICENCA SOFTWARE|28.00|UN|67667,60||||6101||||||||||||||01|67667,60|1,65|||1116,52|01|67667,60|7,60|||5142,74||
  159  |C170|3|2710|RESINA POLIETILENO|39.00|UN|116896,65||||5101||||||||||||||01|116896,65|1,65|||1928,79|01|116896,65|7,60|||8884,15||
```

Referred to by these lines:

- participant `C008` (efd_contrib.txt line 12): `|0150|C008|Fazenda Três Rios S.A.|1058|99528408000106||833852211|3550308||R GERADO|100||CENTRO|`

### 6. `postings#POSTING:000106` — resolved

- file: `postings.jsonl`
- read as: lançamento in postings.jsonl whose num_lcto equals the key
- note: cited as 'postings'; the world file is postings.jsonl (the agent saw it as the SQL table `postings`)

```text
  106  {"num_lcto": "000106", "dt_lcto": "2025-05-02", "vl_lcto": "189954.65", "ind_lcto": "N", "doc_id": "NFE-000051"}
  106      {"cod_cta": "1.01.01", "dc": "D", "vl": "189954.65", "hist": "Recebimento NF 000051", "cod_part": "C008", "num_arq": "NFE-000051"}
  106      {"cod_cta": "1.01.02", "dc": "C", "vl": "189954.65", "hist": "Recebimento NF 000051", "cod_part": "C008", "num_arq": "NFE-000051"}
```

Referred to by these lines:

- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`
- participant `C008` (efd_contrib.txt line 12): `|0150|C008|Fazenda Três Rios S.A.|1058|99528408000106||833852211|3550308||R GERADO|100||CENTRO|`
- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`

## Linked records (same document number; not cited by the claim)

### `NFE-000015`

`postings.jsonl` — lançamentos booked against this document:

```text
   27  {"num_lcto": "000027", "dt_lcto": "2025-01-24", "vl_lcto": "45247.22", "ind_lcto": "N", "doc_id": "NFE-000015"}
   27      {"cod_cta": "1.01.03", "dc": "D", "vl": "45247.22", "hist": "Compra NF 000015", "cod_part": "F008", "num_arq": "NFE-000015"}
   27      {"cod_cta": "2.01.01", "dc": "C", "vl": "45247.22", "hist": "Compra NF 000015", "cod_part": "F008", "num_arq": "NFE-000015"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
  371  |I200|000027|24012025|45247,22|N|
  372  |I250|1.01.03||45247,22|D|NFE-000015||Compra NF 000015|F008|
  373  |I250|2.01.01||45247,22|C|NFE-000015||Compra NF 000015|F008|
  374  |I200|000028|21022025|45247,22|N|
  375  |I250|2.01.01||45247,22|D|NFE-000015||Pagto NF 000015|F008|
  376  |I250|1.01.01||45247,22|C|NFE-000015||Pagto NF 000015|F008|
```

`docs/nfe/NFE-000015.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe75480213024412047008574335381377597336783077">
    5        <ide><nNF>000015</nNF><serie>1</serie><dhEmi>2025-01-24</dhEmi></ide>
    6        <emit><CNPJ>99737357000114</CNPJ><xNome>Ferragens São Jorge ME</xNome></emit>
    7        <dest><CNPJ>99920236000103</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>CABO FLEX 2.5MM</xProd><NCM>8471</NCM><CFOP>1556</CFOP><qCom>40.00</qCom><uCom>UN</uCom><vProd>6813.60</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>ROLAMENTO 6204</xProd><NCM>8471</NCM><CFOP>1556</CFOP><qCom>60.00</qCom><uCom>UN</uCom><vProd>26544.00</vProd></prod></det>
   10      <det nItem="3"><prod><cProd>3</cProd><xProd>RESINA POLIETILENO</xProd><NCM>2201</NCM><CFOP>1556</CFOP><qCom>46.00</qCom><uCom>UN</uCom><vProd>11889.62</vProd></prod></det>
   11        <total><vNF>45247.22</vNF><vPIS>0</vPIS><vCOFINS>0</vCOFINS></total>
   12      </infNFe>
   13    </NFe>
   14  </nfeProc>
```

- account `1.01.03` (ecd.txt line 28): `|I050|01012025|01|A|3|1.01.03|1.01|Estoques|`
- participant `F008` (efd_contrib.txt line 20): `|0150|F008|Ferragens São Jorge ME|1058|99737357000114||706193454|3550308||R GERADO|100||CENTRO|`
- account `2.01.01` (ecd.txt line 35): `|I050|01012025|02|A|3|2.01.01|2.01|Fornecedores a Pagar|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `NFE-000025`

`postings.jsonl` — lançamentos booked against this document:

```text
   49  {"num_lcto": "000049", "dt_lcto": "2025-02-21", "vl_lcto": "41208.65", "ind_lcto": "N", "doc_id": "NFE-000025"}
   49      {"cod_cta": "1.01.02", "dc": "D", "vl": "41208.65", "hist": "Venda NF 000025", "cod_part": "C004", "num_arq": "NFE-000025"}
   49      {"cod_cta": "4.01.01", "dc": "C", "vl": "41208.65", "hist": "Venda NF 000025", "cod_part": "C004", "num_arq": "NFE-000025"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
  445  |I200|000049|21022025|41208,65|N|
  446  |I250|1.01.02||41208,65|D|NFE-000025||Venda NF 000025|C004|
  447  |I250|4.01.01||41208,65|C|NFE-000025||Venda NF 000025|C004|
  448  |I200|000050|17032025|41208,65|N|
  449  |I250|1.01.01||41208,65|D|NFE-000025||Recebimento NF 000025|C004|
  450  |I250|1.01.02||41208,65|C|NFE-000025||Recebimento NF 000025|C004|
```

`docs/nfe/NFE-000025.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe29491787725429978510419424485242910202347904">
    5        <ide><nNF>000025</nNF><serie>1</serie><dhEmi>2025-02-21</dhEmi></ide>
    6        <emit><CNPJ>99920236000103</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></emit>
    7        <dest><CNPJ>99582677000142</CNPJ><xNome>Prisma Componentes Ltda</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>OLEO LUBRIFICANTE</xProd><NCM>4802</NCM><CFOP>5101</CFOP><qCom>35.00</qCom><uCom>UN</uCom><vProd>41208.65</vProd></prod></det>
    9        <total><vNF>41208.65</vNF><vPIS>679.94</vPIS><vCOFINS>3131.86</vCOFINS></total>
   10      </infNFe>
   11    </NFe>
   12  </nfeProc>
```

- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`
- participant `C004` (efd_contrib.txt line 8): `|0150|C004|Prisma Componentes Ltda|1058|99582677000142||581051601|3550308||R GERADO|100||CENTRO|`
- account `4.01.01` (ecd.txt line 47): `|I050|01012025|04|A|3|4.01.01|4.01|Receita de Vendas|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

### `NFE-000051`

`postings.jsonl` — lançamentos booked against this document:

```text
  105  {"num_lcto": "000105", "dt_lcto": "2025-04-08", "vl_lcto": "189954.65", "ind_lcto": "N", "doc_id": "NFE-000051"}
  105      {"cod_cta": "1.01.02", "dc": "D", "vl": "189954.65", "hist": "Venda NF 000051", "cod_part": "C008", "num_arq": "NFE-000051"}
  105      {"cod_cta": "4.01.01", "dc": "C", "vl": "189954.65", "hist": "Venda NF 000051", "cod_part": "C008", "num_arq": "NFE-000051"}
```

`ecd.txt` — ECD lançamentos (I200 + I250) naming this document:

```text
  631  |I200|000105|08042025|189954,65|N|
  632  |I250|1.01.02||189954,65|D|NFE-000051||Venda NF 000051|C008|
  633  |I250|4.01.01||189954,65|C|NFE-000051||Venda NF 000051|C008|
  634  |I200|000106|02052025|189954,65|N|
  635  |I250|1.01.01||189954,65|D|NFE-000051||Recebimento NF 000051|C008|
  636  |I250|1.01.02||189954,65|C|NFE-000051||Recebimento NF 000051|C008|
```

`docs/nfe/NFE-000051.xml` — NF-e XML:

```text
    1  <?xml version="1.0" encoding="UTF-8"?>
    2  <nfeProc>
    3    <NFe>
    4      <infNFe Id="NFe70986578100212582118681196700989678667511062">
    5        <ide><nNF>000051</nNF><serie>1</serie><dhEmi>2025-04-08</dhEmi></ide>
    6        <emit><CNPJ>99920236000103</CNPJ><xNome>Manufatura Porto Seco Ltda</xNome></emit>
    7        <dest><CNPJ>99528408000106</CNPJ><xNome>Fazenda Três Rios S.A.</xNome></dest>
    8      <det nItem="1"><prod><cProd>1</cProd><xProd>CHAPA ACO 3MM</xProd><NCM>1515</NCM><CFOP>6108</CFOP><qCom>32.00</qCom><uCom>UN</uCom><vProd>5390.40</vProd></prod></det>
    9      <det nItem="2"><prod><cProd>2</cProd><xProd>LICENCA SOFTWARE</xProd><NCM>8536</NCM><CFOP>6101</CFOP><qCom>28.00</qCom><uCom>UN</uCom><vProd>67667.60</vProd></prod></det>
   10      <det nItem="3"><prod><cProd>3</cProd><xProd>RESINA POLIETILENO</xProd><NCM>2710</NCM><CFOP>5101</CFOP><qCom>39.00</qCom><uCom>UN</uCom><vProd>116896.65</vProd></prod></det>
   11        <total><vNF>189954.65</vNF><vPIS>3134.25</vPIS><vCOFINS>14436.55</vCOFINS></total>
   12      </infNFe>
   13    </NFe>
   14  </nfeProc>
```

- account `1.01.02` (ecd.txt line 27): `|I050|01012025|01|A|3|1.01.02|1.01|Clientes a Receber|`
- participant `C008` (efd_contrib.txt line 12): `|0150|C008|Fazenda Três Rios S.A.|1058|99528408000106||833852211|3550308||R GERADO|100||CENTRO|`
- account `4.01.01` (ecd.txt line 47): `|I050|01012025|04|A|3|4.01.01|4.01|Receita de Vendas|`
- account `1.01.01` (ecd.txt line 26): `|I050|01012025|01|A|3|1.01.01|1.01|Caixa e Equivalentes|`

## Where the claim's checkable tokens are found (string match, not a judgment)

The claim text holds no amount, date, CNPJ, document id, account, CFOP or quoted string to look for.

## Before you enter a verdict

- 6 of 6 citations were resolved by the program.
- Open every cited scan as an image; do not judge a scan from its OCR text.
- Enter the verdict in your copy of the CSV, with what you opened in `evidence_checked`. Codes and the decision order: `docs/FP_AUDIT_REVIEWER.md`.
