# False-positive hand audit: is the evidence ready to be judged

Written by `scripts/fp_review.py readiness`; do not edit. A program checked that each sampled item has its evidence and counted what a reviewer will have to open. It judged nothing: no number here says whether a claim is right, and none is by arm. Decision entry: D078.

- items on the blind sheet: 218
- items with an evidence gap: 0
- set-level gaps: 0
- ready: yes

## What judging an item requires

| tier | items | meaning |
|---|---:|---|
| `sheet_alone` | 72 | every cited record is printed in full on the evidence sheet; no scan is cited |
| `needs_scan_image` | 116 | a scan is cited; the image must be opened from the regenerated world (the OCR text on the sheet is a program's reading) |
| `needs_world_files` | 30 | a citation was not found by the program, or a block or the linked documents were cut; the world's files must be opened |

An item is counted once, in the highest tier that applies.

| the reviewer must | items |
|---|---:|
| open a cited image whose OCR mean confidence is below 0.8 | 62 |
| judge on class and citations alone (no claim text) | 89 |
| search for linked documents beyond those printed | 3 |
| (may) open a scan linked by document number, not cited | 56 |
| open at least one cited scan image | 117 |
| search a file by hand for a citation the program did not find | 27 |
| check by eye a figure or name of the claim that no string match found in the world | 63 |

Images: 149 cited, 105 linked and not cited. Worlds to regenerate: 97 (46 `clean`, 51 `noisy_scan`).

## Second rater

85 items on `sheet_reliability.csv`, 85 with complete evidence. Repeated claims: 27 items in 8 groups.

## Blinding

0 of 218 rows carry claim text that contains an arm or model name (`agent_v2_fixed`, `agent_v2_fixed+glm-flash`, `agent_v2_ledger`, `agent_v2_ledger+deepseek`, `agent_v2_vlm`, `agent_v2_vlm+glm-flash`, `agent_v2_vlm_book4`, `agent_v2_vlm_book4+glm-flash`, `deepseek`, `glm-flash`). A reviewer reading such a row is not blind to what it names.
