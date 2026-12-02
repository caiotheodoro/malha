# Wave-10 adversarial audit of the wave-9 integrated head

Lane `adversarial-w9-release-audit`, branch
`hillclimb/w10/malha-adversarial-w9-release-audit`, from
`hillclimb/w9-integrated-malha` at `5cb5770d2aeb0003cd34e9c4257e9428d1a2300d`.
Decision entry: D164. Nothing was tagged, uploaded, deposited, submitted or
opened as a pull request. No provider was called.

This is a reading of one head by one worker on a shared machine with a small
compute budget. It is not a receipt and it closes nothing. The wave-9
verifier's report is `ready` with no blocking finding; this lane had none to
close. Its non-blocking notes 1 to 7 have lanes of their own this wave and
were not worked here. No result figure is typed here; a count a command
prints is left to the command.

## Verdict

The wave-9 head is closed under D107 and what it says about that holds when
read again. Four things were found that no gate read; each is corrected by
the smallest change and held by a test with a control. One wording is
stated more narrowly from here on. Seven things were looked at and left,
with the reason.

## Findings corrected

| # | area | finding | correction |
|---|---|---|---|
| 1 | release claims, paper | the availability paragraph of `paper/malha.tex` lists "this PDF" among the contents of `corrected/` in the public Hugging Face dataset. `release/hf-v2.2/REMOTE_STATE.json` (the committed observation) lists one PDF there, named as a draft, in a repository last changed before the paper's date line; the paragraph itself says the package predates v2.2. No test read the paragraph beyond its licence sentence | the words are "an earlier draft of this paper". `tests/test_w10_adversarial_audit.py` holds the dataset named, that it is public, and each listed thing to a path under `corrected/` of the observation, with a control per kind of failure; and holds that no upload receipt exists and no v2.2 path was observed |
| 2 | generated-number discipline, v2.1 block | D149 held every BRL amount of the README's v2.1 block. The counts in the same sentences (episodes of the leak-free rerun, locked worlds and their seed range, noise regimes, defect classes) were typed and unread | two tests added to `tests/test_v21_typed_figures.py` derive each from `results/v2/episodes_v21_leakfree_curated.jsonl`, `results/v2/analysis.json` and `taxonomy.json`. All agree; no figure changed. The second test holds that the raw file D050 keeps contains the attempts that ended in a provider error and that the curated rows are exactly its error-free rows, which is what the episode count does not say by itself |
| 3 | release ordering, claim gate | `scripts/release_ordering.py invariants` looks for a sentence saying the folder was uploaded in a fixed list of files. `llms.txt`, `.zenodo.json` and `paper/blog.md` were not on the list; row 6 of `docs/W9_ADVERSARIAL_AUDIT.md` reads as if the first two were | the three are added to `CLAIM_SURFACES`. None carries such a sentence; a control writes one into each in a scratch directory and the gate names the file |
| 4 | H5 framing | the README, `llms.txt`, `CITATION.cff`, `.zenodo.json` and `paper/blog.md` say the whole H5 margin is a date format. Exact on the mean. D150 measured the ratio of the parser term to the margin under the registered resampling, and `docs/HANDOFF.md` tells the reader to look at its interval before saying "the whole margin"; the README did not mention D150 at all | one README paragraph, no figure: what holds on the mean, that the interval of the ratio reaches below one, that the residual is not resolved, and that nothing in the split favours the agent (its recall on the semantic classes is lower under the rewording; the slice where it is ahead is against a rule that recovers nothing). Each clause is held to `results/v22/posthoc_h5_counterfactual/h5_counterfactual.json`, with a control. Headline, registered reading and paper unchanged |

## Wording narrowed

"Nothing is on Hugging Face" (D109, D120, D141, D154, the wave reports, row
"Still open" of the wave-9 audit). The committed observation shows a public
dataset holding the v2.1 package. What is meant and what the files show:
nothing of v2.2 is uploaded (`release/hf-v2.2/UPLOAD_RECEIPT.json` is
absent and the observation lists no v2.2 path) and no wave of this program
uploaded anything. Earlier entries are append-only and stay as written.

## Looked at and left

| # | area | what was read | why it is left |
|---|---|---|---|
| 5 | window semantics: a success on any model ends every episode | `window_state()` takes the latest success over all models and shards, so a success on one model ends an episode stated on another | the committed probe rows of `results/v22/missing_cells/run_journal.jsonl` show two models answered in one second with one statement of one window: the window is the account's as far as the files show. If a provider ever stated a window per model this would be a hole; no committed statement is in that shape |
| 6 | window semantics: a later statement that disagrees | a second statement of one window, made inside the first interval and naming a later reset that does not overlap, widens the episode (D138). Between the two intervals the verdict is `statement_expiring`, which does not refuse, although the newer statement says closed | D138's stated choice (the provider is not assumed right twice), and a real run still sends its probe before any launch unless `--no-probe` is given. The cost is a probe, not a launch. With `--no-probe` it could be a launch; that flag is the operator's. No committed episode has a conflicting statement (`PLAN.json`) |
| 7 | window semantics: the tie and the early second | read against the code | as D147 states them; nothing new found. Every case behind them is generated: the guard has met no real reset |
| 8 | Hugging Face gate with a lagging row | `scripts/hf_readiness.py check` exits 0 with the offline-proof row `lagging` and "not minimal"; `gate` lists it and does not make it a reason | the gate's own reason for readiness is an audit of the built folder against the index on the machine that would upload, which this row is not a substitute for; on this machine it says `NOT_READY` because no folder is built. The lag itself is another lane's subject this wave |
| 9 | closing record | `results/ci/W9_CLOSING_OUTCOME.md` says no walk had a failed step, for a closing the verifier saw take three invocations | true by the ledger's definition and misleading by omission; the verifier's note 1, and another lane's subject this wave. Not touched here so the two do not collide |
| 10 | checks of the closed head | `release_ordering.py status`, `check`, `invariants`; `receipt_index.py --check`; `final_head_evidence.py check`; `skip_reconciliation.py --check`; `frozen_base.py gate`; `append_only_gate.py gate`; `provenance_consistency.py check`; `hf_readiness.py check`, `attacks`, `gate` | each as the verifier reports it, at `5cb5770d2`, before any edit. `closure_fixedpoint.py check --wave w9` refuses on a branch of another name, as designed, and was not forced |
| 11 | old draft under `docs/article/` | `docs/article/malha-paper.md` and `malha.tex` are a November working draft of the v1 study with its own figures and a link to a Hugging Face collection; the README says the stale duplicate PDF there was removed, and the sources remain | not in the release bundle or the Hugging Face folder (neither index lists a path under it), and the README names `paper/malha.pdf` as canonical. A banner on a historical draft is the owner's call. `docs/DATASET-CARD.md` is likewise a draft of the first study (another repository name, the first taxonomy) and says so in its title |

## Rejects

Nothing of wave 9 is rejected. Not adopted from this lane's own reading:

- Rewording "the whole margin" in the headline, `llms.txt`, `CITATION.cff`
  or `.zenodo.json`. Rejected: it is exact on the mean, the registered
  analysis reads means, and softening a negative on a post hoc ratio would
  be the wrong direction. The interval is named beside it instead.
- Putting D150 in the paper. Not this lane's: it is the owner's, and
  D150 keeps it out.
- Widening the pattern of the claim gate. Not done: a wider pattern needs
  its false positives measured on every surface, and the list was the gap
  that could be closed with a control.
- Making a per-model window or a refusing verdict under a conflicting
  statement. Rejected: both change what a committed plan would decide, on
  no committed evidence.
- Rebuilding the PDFs, the arXiv manifest, the preflight, the release
  indexes or any receipt. Not allowed to this lane.

## What was run

With the environment of the main checkout, read only, and `PYTHONPATH=src`;
no environment was created and `uv run` was not used. At `5cb5770d2`: the
checks of row 10. On this branch:

| check | result |
|---|---|
| `pytest tests/test_w10_adversarial_audit.py tests/test_v21_typed_figures.py` | pass |
| `pytest tests/test_release_ordering.py tests/test_h5_date_floor_disclosure.py` | pass |
| `pytest tests/test_v22_analysis_scripts.py -k "readme or h5_is_not"` | pass |
| `ruff check` on the changed and added files | ok |
| `scripts/release_ordering.py invariants` | ok |
| `scripts/append_only_gate.py gate`, `scripts/frozen_base.py gate` | ok; the new heading is checked, and every frozen and sealed path is identical to every listed base |
| `scripts/provenance_consistency.py build`, then `check` | decision-range macro and tag statement regenerated; ok |
| `scripts/release_gate.py privacy`; `scripts/scrub_provider_ids.py --check` | ok |

## Not done

- The full suite, a fresh-clone receipt, `make repro-v22`, `make
  writers-check`, the release and Hugging Face rebuilds, `make
  arxiv-package`, `make paper-preflight`, `make hf-offline-proof`, `make
  hf-cross-gzip`, the closing order. The wave's rules for workers forbid
  them.
- The PDFs are not rebuilt after the one phrase changed, so `make
  arxiv-check`, `make paper-preflight-check` and tests that read the
  committed manifest or preflight are expected to fail on this branch until
  the integration rebuilds them. Every layer file is stale on it by
  construction and `make release-order` says so.
- The hub was not contacted. Finding 1 rests on a committed observation of
  one moment.

## Still open, unchanged by this lane

Owner's: `prereg-v3` is not pushed (D117, D139, D153; the certificate reads
`no_push`). Nothing of v2.2 is uploaded to Hugging Face (D129, D140).
Nothing is on arXiv. The revenue-field choice is not made (D136, D151). The
seed-521 design is not adopted (D121, D122, D152). No human false-positive
verdict exists and no reviewer has a packet (D137, D144). D150 is not in
the paper.

Not the owner's: no open frontier cell advanced (D138). Wave 6 has no
closing record (D134). The wave-7 record is not on the wave-7 remote branch
(D141). The claim gate's pattern is narrow (finding 3). The window guard
has met no real reset (D147).
