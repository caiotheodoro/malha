# The blinded packet: answer sheet, order and redaction (D144)

Written by `scripts/fp_packet_completion.py`; do not edit. Checks of the form of the answer sheet, the order of the items and the redaction, computed from committed files. it holds no verdict, no guess and no result about any arm; nobody has judged anything.

- result: ok
- protocol hash: `52ea97fa4f2fb5335d71f76846adebb3bb55d18785554b2325b50aded1d76815`

## The answer sheet against its schema

`results/v22/fp_audit/packet_completion/ANSWER_SHEET_SCHEMA.json` is generated from the intake checker's constants. Placeholder sheets are written under the id `dryrun_packet_completion` in a temporary directory; the codes are a hash of a fixed string and the item id and none is kept.

| sheet | rows | blank sheet accepted by both | placeholder sheet accepted by both | defects tried | refused by the schema and by the intake check |
|---|---:|---|---|---:|---:|
| primary | 218 | yes | yes | 23 | 23 |
| reliability | 85 | yes | yes | 23 | 23 |

| | defect | schema (primary) | schema (reliability) | intake check (primary) | intake check (reliability) |
|---|---|---|---|---|---|
| S01 | a column removed | yes | yes | yes | yes |
| S02 | a column added | yes | yes | yes | yes |
| S03 | two columns exchanged | yes | yes | yes | yes |
| S04 | a code outside the codebook | yes | yes | yes | yes |
| S05 | a judged row without a date | yes | yes | yes | yes |
| S06 | a date that is not YYYY-MM-DD | yes | yes | yes | yes |
| S07 | a judged row that does not say what was opened | yes | yes | yes | yes |
| S08 | a judged row under another auditor's id | yes | yes | yes | yes |
| S09 | a row removed | yes | yes | yes | yes |
| S10 | a row twice | yes | yes | yes | yes |
| S11 | two rows exchanged | yes | yes | yes | yes |
| S12 | one character added to an issued claim | yes | yes | yes | yes |
| S13 | an issued citation altered | yes | yes | yes | yes |
| S14 | an item id that is not on the sheet | yes | yes | yes | yes |
| S15 | no attestation beside a judged sheet | yes | yes | yes | yes |
| S16 | an attestation with an answer left null | yes | yes | yes | yes |
| S17 | an attestation that does not say a person judged | yes | yes | yes | yes |
| S18 | an attestation about the other sheet | yes | yes | yes | yes |
| S19 | an attestation signed on something that is not a date | yes | yes | yes | yes |
| S20 | an attestation that is not JSON | yes | yes | yes | yes |
| S21 | an attestation under another id | yes | yes | yes | yes |
| S22 | a file named after a model | yes | yes | yes | yes |
| S23 | the placeholder sheet taken to be in the repository's verdict directory | yes | yes | yes | yes |

"yes" in this table means refused.

## The order of the items

218 items on the primary sheet, 85 on the reliability sheet. Rule: rank of sha256(SAMPLING_SEED|order|item id), D064.

| | holds |
|---|---|
| primary positions are 1 to n in file order | yes |
| primary order is the hash rank of the item ids | yes |
| no item twice | yes |
| reliability rows are primary rows unchanged | yes |
| reliability order is the primary order with rows left out | yes |
| each packet lists its items in the issued order | yes |

| | control | detected |
|---|---|---|
| O01 | the hash rank under another seed string is another order | yes |
| O02 | two neighbouring items exchanged: no longer the hash rank | yes |
| O03 | the items sorted by id: not the hash rank | yes |

Association of an item's position with a column, by 2000 permutations (hash ranks of a fixed string, so every machine draws the same ones). The p-values are reported, not gated: the order was issued before this check existed and is not redrawn on a small p; with 9 columns tested a p below 0.05 is expected by chance in some runs of such a table.

| column | read from | values | p, issued order | p when sorted by the column (control) | control detected |
|---|---|---:|---:|---:|---|
| `pool` | sheet | 2 | 0.6832 | 0.0005 | yes |
| `noise` | sheet | 2 | 0.6852 | 0.0005 | yes |
| `claimed_class` | sheet | 13 | 0.1294 | 0.0005 | yes |
| `seed` | sheet | 73 | 0.9795 | 0.0005 | yes |
| `arm` | key | 4 | 0.0295 | 0.0005 | yes |
| `cell` | key | 6 | 0.0660 | 0.0005 | yes |
| `category` | key | 5 | 0.3448 | 0.0005 | yes |
| `origin` | key | 2 | 0.4343 | 0.0005 | yes |
| `reliability_subsample` | key | 2 | 0.4998 | 0.0005 | yes |

Columns tested: 9; with p below 0.05: 1.

## The redaction

View `blind-1`. Not recorded: which rows carried a wrapper, how many, or any claim text.

| sheet | rows | not a tail of the issued text | changed by a second pass | wrapper word left | another column differs | committed view differs |
|---|---:|---:|---:|---:|---:|---:|
| `sheet_primary.csv` | 218 | 0 | 0 | 0 | 0 | 0 |
| `sheet_reliability.csv` | 85 | 0 | 0 | 0 | 0 | 0 |
| `sheet_rehearsal.csv` | 8 | 0 | 0 | 0 | 0 | 0 |

- items on both sheets: 85; reading differently on the two: 0
- files expected in both packets: 190; with different expected bytes: 0; files of the second packet that the first lacks: 0 (each packet has its own `HANDOUT.md` and `index.html`)
- handouts with a wrapper word or an arm name: first no, second no

| | control | as expected |
|---|---|---|
| V01 | a wrapper put in front of a claim that has none is seen | yes |
| V02 | and removed again: the view of it is the claim as it was | yes |
| V03 | the same wrapper in the middle of a page is seen | yes |
| V04 | a claim without a wrapper is not reported as having one | yes |
