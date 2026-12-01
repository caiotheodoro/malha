# False-positive hand audit: how blind is the blind sheet

Written by `scripts/fp_blinding_audit.py`; do not edit. Decision entry: D088. A program tried to guess, from the columns a reviewer sees, where each sampled false positive came from. It judged no claim. Only accuracies are printed: no cue is named, so this page does not teach anyone to tell the origins apart.

Method: Bernoulli naive Bayes, add-one smoothing, binary features; leave-one-world-out: every item of a world (pool, seed) is guessed by a model fitted without that world, at any noise level. Baseline: the most common class of the same training fold. 200 label permutations, seed 20261201; statistic: balanced accuracy; p = (b + 1) / (B + 1).

## Guessing the origin

Target: whether the finding was handed over unchanged by the arm's deterministic pre-pass (mechanical category `inherited_prepass` of D064) or originated with the model.

Items per class: 185, 33 (218 items, 73 worlds held out in turn; class names are in the JSON).

| columns the guesser may use | features | accuracy | balanced accuracy | most common class: accuracy | balanced | p, labels permuted | p, permuted within pool and noise |
|---|---:|---:|---:|---:|---:|---:|---:|
| `design` | 4 | 0.849 | 0.500 | 0.849 | 0.500 | 0.8905 | n/a |
| `design+class` | 12 | 0.973 | 0.909 | 0.849 | 0.500 | 0.0050 | 0.0050 |
| `design+class+form` | 38 | 0.995 | 0.997 | 0.849 | 0.500 | 0.0050 | 0.0050 |
| `design+class+form+words` | 432 | 0.995 | 0.997 | 0.849 | 0.500 | 0.0050 | 0.0050 |

## Guessing the arm

Target: which agent arm produced the finding.

Items per class: 112, 7, 47, 52 (218 items, 73 worlds held out in turn; class names are in the JSON).

| columns the guesser may use | features | accuracy | balanced accuracy | most common class: accuracy | balanced | p, labels permuted | p, permuted within pool and noise |
|---|---:|---:|---:|---:|---:|---:|---:|
| `design` | 4 | 0.578 | 0.415 | 0.514 | 0.250 | 0.0050 | n/a |
| `design+class` | 12 | 0.615 | 0.469 | 0.514 | 0.250 | 0.0050 | 0.0945 |
| `design+class+form` | 38 | 0.665 | 0.585 | 0.514 | 0.250 | 0.0050 | 0.0050 |
| `design+class+form+words` | 432 | 0.564 | 0.369 | 0.514 | 0.250 | 0.0050 | 0.1144 |

Each row adds columns to the one above. Balanced accuracy is the mean of the per-class hit rates, so always answering the most common class scores 1 over the number of classes. The last column asks whether the columns say more than pool and noise level already do.

## Reviewers' own guesses

Not done: no reviewer has recorded a guess; whether a person can tell the origins apart on this sheet is not measured. After attesting, a reviewer records them with `scripts/fp_blinding_audit.py guess --auditor <id>`.

## Limits

- A program's guess is not a person's. A reviewer may see less than a classifier or more (layout of a number, a turn of phrase the tokenizer drops).
- The guesser is one simple model fixed in advance. A stronger one could do better; the accuracies are a floor on what the sheet gives away, not a ceiling.
- Guessable is not biased. Whether knowing the origin moves a verdict is not measured here and cannot be without verdicts.
- The items are the stratified D064 sample, unweighted: the question is about the rows a reviewer reads, not about the population of false positives.
