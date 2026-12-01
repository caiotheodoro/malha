# False-positive hand audit: what the blind view removes and what it leaves

Written by `scripts/fp_blind_view_audit.py`; do not edit. Decision entry: D099. The view (`blind-1`, `scripts/fp_blind_view.py`) takes the pipeline's wrapper off the claim text a reviewer reads. A program counted the wrapper words and repeated the guess of D092 on the view. It judged no claim. Only counts and accuracies are printed: no cue, class or item is named.

Method, unchanged from D092: Bernoulli naive Bayes, add-one smoothing, binary features; leave-one-world-out: every item of a world (pool, seed) is guessed by a model fitted without that world, at any noise level. 200 label permutations, seed 20261201; statistic: balanced accuracy; p = (b + 1) / (B + 1). The `as issued` columns are read from `results/v22/fp_audit/blinding/BLINDING_AUDIT.json`, not recomputed here.

## Wrapper words

| where | n | carrying a wrapper word, as issued | in the view |
|---|---:|---:|---:|
| checklist items | 218 | 0 | 0 |
| evidence sheets (rehearsal) | 8 | 0 | 0 |
| evidence sheets (sample) | 218 | 33 | 0 |
| sheet_primary.csv | 218 | 33 | 0 |
| sheet_rehearsal.csv | 8 | 0 | 0 |
| sheet_reliability.csv | 85 | 14 | 0 |

A wrapper word is a rule identifier, a rule-set name, or the mark of a confirmed warning with its number. It says where a finding came from and states no fact about the world.

## Guessing the origin

Items per class: 185, 33 (218 items).

| columns the guesser may use | balanced accuracy, as issued | in the view | most common class | p within pool and noise, as issued | in the view |
|---|---:|---:|---:|---:|---:|
| `design` | 0.500 | 0.500 | 0.500 | n/a | n/a |
| `design+class` | 0.909 | 0.909 | 0.500 | 0.0050 | 0.0050 |
| `design+class+form` | 0.997 | 0.997 | 0.500 | 0.0050 | 0.0050 |
| `design+class+form+words` | 0.997 | 0.997 | 0.500 | 0.0050 | 0.0050 |

## Guessing the arm

Items per class: 112, 7, 47, 52 (218 items).

| columns the guesser may use | balanced accuracy, as issued | in the view | most common class | p within pool and noise, as issued | in the view |
|---|---:|---:|---:|---:|---:|
| `design` | 0.415 | 0.415 | 0.250 | n/a | n/a |
| `design+class` | 0.469 | 0.469 | 0.250 | 0.0945 | 0.0945 |
| `design+class+form` | 0.585 | 0.585 | 0.250 | 0.0050 | 0.0050 |
| `design+class+form+words` | 0.369 | 0.340 | 0.250 | 0.1144 | 0.2935 |

The view lowers the program's balanced accuracy in these rows only: arm, `design+class+form+words`. Where a row is unchanged, the columns that remain give the guesser as much as the wrapper did.

## Guessing the origin inside the classes both origins use

Claimed classes with sampled items of both origins: 1.
Items per origin there: 25, 6 (31 items, 25 worlds held out in turn).

| columns the guesser may use | balanced accuracy, as issued | in the view | most common class | p within pool and noise, as issued | in the view |
|---|---:|---:|---:|---:|---:|
| `design` | 0.280 | 0.280 | 0.500 | n/a | n/a |
| `design+class` | 0.460 | 0.460 | 0.500 | 0.8756 | 0.8756 |
| `design+class+form` | 1.000 | 1.000 | 0.500 | 0.0050 | 0.0050 |
| `design+class+form+words` | 1.000 | 1.000 | 0.500 | 0.0050 | 0.0050 |

Across all classes the claimed class is part of the claim and cannot be withheld, so the `design+class` row is the same in any view. Inside a shared class the class says nothing, and the rows below it show what form and wording give away.

## Verdicts by whether the reviewer identified the origin

Not done: no reviewer has both judged and guessed; whether a verdict goes with having identified the origin is not measured.

## Limits

- The view removes a label, not a difference. What a claim says, how long it is and what it cites are the claim; a reviewer has to read them, and where they differ by origin the origin can still be guessed.
- The guesser is the simple one D092 fixed. Its accuracy is a floor on what the sheet gives away. It does not read the wrapper as a person does: a rule-set name in front of a claim tells a reader the origin outright, and to the guesser it is a few more words. Equal accuracies before and after do not mean the wrapper was harmless to a reader.
- Inside the shared classes there are few items of one origin, so those accuracies move a lot with one item.
- Guessable is not biased. Whether knowing the origin moves a verdict needs verdicts and the reviewers' own guesses; the table for it is prepared and empty.
