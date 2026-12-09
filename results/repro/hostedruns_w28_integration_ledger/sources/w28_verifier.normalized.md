# malha wave-28 integration — independent verifier report

## Verdict: ready (as an integration checkpoint only)

Commit `a7066b25c494e364eba3c0190b08c62b2af612f7` on `hillclimb/w28-integrated-malha` is **ready as an integration head**: frozen-compliant, append-only, secrets-clean, with exact-head hosted validation terminal green on both tiers and a green single-command `make validate` in my own environment.

It is **not** release, closure, replication, publication or arXiv ready. Release ordering is STALE/OPEN and the active receipt slots still hold wave-16 receipts. That is the correct state for this head, not a defect.

The finisher's report is wrong on one material point (it says no hosted run exists for this head; one does, and it is green) and omits four hosted runs on earlier pushed heads of this branch. Those are reporting defects, not tree defects.

## Scope

- Separate cloud VM. No tracked edit, commit, push, PR, tag, upload or arXiv action.
- Remote branch head equals the named commit before and after my runs; the branch has not advanced.
- Merge base with wave-27 is exactly `758b382ee96fedc8392300fed3824c673b568267`.
- Three fresh `umask 022` clones with all remote branches and tags fetched; all tracked files mode 644/755. Work area outside the repo: `~/repos/malha-verifier-w28`.

## Diff versus base and topology

- 49 commits, 9 merges, 166 files changed (95 added, 71 modified, 0 deleted), +40,506 / −204. `git diff --check` clean. No AI-attribution trailers.
- Each of the 9 merges has, as second parent, the current remote head of its `hillclimb/w28/*` branch. All 10 worker tips equal the manifest values and were cut from `758b382ee`.
- `docs/DECISIONS.md`: +753 / −0; exactly D362–D371 appended, each POST HOC and dated.

## Frozen compliance

- Aggregate diff over `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2`, `results/v22`: empty.
- Per-commit check over all 49 commits (merges with `-m`): no commit touches a frozen path, so nothing was changed and reverted.
- Gates rerun here, exit 0: frozen gate, append-only gate, decision-metadata gate.
- `scripts/revenue_field_decision_deepening.py` is byte-identical to wave-27, as the finisher claims; the mode normalisation is in the test only.

## Hosted evidence (inspected directly via the GitHub API and downloaded artifacts)

| Run | Head | Classification | Observed |
|---|---|---|---|
| 48270023031 | `a7066b25c` (final) | **completed green** | Push-triggered, attempt 1, both jobs success. Full: junit 3,436 tests, 0 failed, 0 errors, 0 skipped; 15/15 steps. Extended: 0 failed, 0 errors, 3 skipped (two `pdftotext`, one `pdffonts`, all declared); 13/13 steps. |
| 48255326583 | `bd39217d3` | completed red | Both tiers: 5 failures + 2 errors; `test` and `lane_check_tier` failed. Same seven stale-follower tests the finisher reports locally. |
| 48244666374 | `4d366976f` | completed red | Both tiers: 12 failures; `test` and `lane_check_tier` failed. |
| 48240811599 | `d13bc444e` | cancelled | Superseded by a later push (concurrency group). Neither red nor green. |
| 48234984319 | `927b254fb` | cancelled | Same. |

- The final-head run was in progress when I started (extended job already success) and completed green at 10:24 UTC while I worked. I did not trigger, rerun or patch anything.
- Both final-head receipts name commit `a7066b25c…` and content-tree hash `626c0152…f377`; my local receipt computes the same hash.
- Artifact digests: full `60932e44…fabb`, extended `c7181769…3eb8` (my downloads match the API digests).
- Nothing is pending, incomplete or interrupted for the final head.
- None of these five runs is named in the tree or in the finisher report.

## Independent reruns at `a7066b25c`

Environment: Ubuntu 22.04, distro TeX Live and poppler-utils, pinned Tesseract 5.5.5 (`make tesseract5`), locked `uv` env, Python 3.12.16.

| Run | Result | Classification |
|---|---|---|
| B2: `make validate`, one command, default temp dir | exit 0. Ruff passed; pytest 3,436 passed, 0 failed, 0 skipped (1,872 s); privacy gate and provenance gate passed; tree clean afterwards | **completed green** |
| A: `ci_validate.py run --tier full --tmpdir <dir under /home>` | 14/15 steps passed; tests 3,435 passed, 1 failed, 0 skipped; tree clean before/after | completed, one environmental failure |
| B: `make validate` with `TMPDIR` under `/home` | lint passed; pytest 3,435 passed, 1 failed; make stopped there | completed, same environmental failure |
| C: 33 gate/check commands in a third clone | 31 exit 0; `release-order` and `ci-receipt-check-all` exit non-zero as expected (STALE; three MOVED wave-16 receipts) | completed |

- **The one failure in A and B** is `test_thirdparty_replication_readiness::test_valid_attestation_intake_is_schema_valid_but_never_evidence`: "a field contains an absolute home path". I caused it by putting the temp dir under `/home/<user>`; pytest's `tmp_path` then lands under a home path. The file passes (6/6) with the default temp dir, and the whole suite passed in B2.
- Run A's non-test steps all passed: privacy, provenance, frozen gate, v22 rebuild byte-identity, pool sample, export, realism, missing-cells, final-head check, lane tier, arXiv check, paper preflight.
- The finisher's 3,436 / 0 / 0 / 0 claim is reproduced (B2) and matched by the hosted full tier.
- "Not run" items in the finisher report are now covered for this head: `make validate` as one command (green here), `ci_validate.py --tier full` (green hosted; 14/15 here for the reason above), hosted CI (green). Container, full-pool and third-party reproduction of this head remain not run.

## Lane dispositions

- Nine accepted tips are ancestors of the head; `5ec5903a0` is not. Confirmed.
- **Rejecting `ci-fetch-exacthead-receipts-cascade` was sound.** On that branch the three active slots (`results/ci/github_actions_receipt.json`, `github_actions_full_receipt.json`, `github_observation.json`) are overwritten with receipts naming `758b382ee`. On any wave-28 tree those are historical receipts in a current slot, which the release-ordering gate is built to refuse.
- **No valid evidence was lost.** All six artifact zips on the rejected branch exist in the accepted D364 ledger with identical git blob hashes (three runs, both tiers). Run identities and classifications are in the ledger; its check passes.
- The rejected branch has no DECISIONS entry. The finisher report says all ten workers appended the same number; D371 correctly says nine.
- On the head, the three slot files are byte-identical to wave-27 and still name wave-16 commit `0d78a2977afa`.

## Privacy, secrets, generated numbers, framing

- Token/private-key pattern scan over added lines: zero hits. `release_gate.py keys` and the privacy gate pass.
- No e-mail address in any added or modified file at the head, nor inside the six committed artifact zips. The redaction commit changes only `email` fields (six values, three files) and the ledger hashes that follow; the ledger check passes on the redacted bytes.
- The unredacted values remain in git history at the merged worker commit `a3af9f7b6`. It is the same address already present in commit author metadata, so I rate it low.
- README unchanged. Paper source changed only in the generated macro `\provDecisionLast` D361→D371. `arxiv_check` and `paper_preflight_check` rebuilt the PDFs, manifest and preflight to the committed bytes here and on the hosted full tier, which is evidence against hand edits. No registered number, interval or status moved.
- D371 claims no closure and no green; I found no overclaim in the tree.
- One disclosed hand edit: the `decision` label in `W27_WORKER_REPRO_OBSERVATION.json` (renumbered to D365). No harvested fact changed.

## Checkpoint reality

- D368 container evidence is real: run 48219549373 is success; artifact digest `99d2d1d7…` matches; the downloaded receipt is byte-identical to the committed `container_receipt_w27_hosted_full.json` (270/270 worlds, network none, commit `758b382ee`, `extends_to_later_commits: false`). It is about the wave-27 head, on one GitHub runner.
- Run 48219549231 is cancelled, as stated.
- The remaining lanes are evidence-engineering: ledgers, audits, precondition packets, a release-ordering diagnosis. Bounded improvements, not scientific results.

## Release ordering and receipt slots

- `release_ordering.py status`: **STALE**, source commit `ff47424db0b7`; `ci` layer does not hold. All three slot files are byte-identical to `results/ci/w16/*`.
- The gate's own D370 diagnosis says green evidence of this or any head never transfers into the slot. The new hosted green run therefore closes nothing; it only becomes usable through `make release-refresh` and the open-wave receipt commands.
- HF: nothing recorded as uploaded; no credential here.

## Disposition of the wave-27 nonblocking findings

| Finding | State at this head |
|---|---|
| 1. Hosted run ids not stored | Repaired (D364 ledger). |
| 2. Finisher report unmapped to prior findings | Control repaired (D366), but **the wave-28 finisher report again fails `focused_command_manifest.py validate`** with `numbered_nonblocking_findings_missing_from_mapping` (1–8). |
| 3. Two checkout-shape brittle tests | Repaired (D363/D371). |
| 4. Worker `repro` failures unmentioned | Repaired for wave 27 (D365); wave-28 worker rows named in D371. |
| 5. Mixed author e-mail | Persists: 19 integrator commits use the gmail address, the last 2 the bot noreply address. |
| 6–8. Release ordering, reproduction, owner/publication boundaries | Unchanged, open. |

## Blocking findings

None.

## Nonblocking findings

1. The finisher report says no hosted run exists for the final head. Run 48270023031 was triggered by that push and is green on both tiers.
2. The finisher report omits two completed red hosted runs (48255326583, 48244666374) and two cancelled ones on earlier heads of this branch. None of the five integration-branch runs is stored in the tree; artifacts expire. A successor head should ledger them.
3. The finisher report fails the repo's own traceability control (prior findings 1–8 unmapped).
4. One test is brittle to a temp dir under a home path, which `ci_validate.py --tmpdir` makes easy to hit.
5. The finisher validated with apt Tesseract 4.1.1, not the pinned 5.5.5. Hosted and my runs used 5.5.5 and are green, so the result does not depend on it.
6. No make target encodes the converging follower-regeneration order (the finisher's own item 5).
7. Unredacted e-mail values remain in history at `a3af9f7b6`; mixed author identity persists.
8. Nine of the ten wave-28 worker tips have a `repro` run that concluded failure (the D368 tip carries a skip-CI marker and has none); eight earlier worker-branch runs were cancelled. No worker head is validated; only the integrated head is.
9. Release ordering STALE/OPEN; wave-16 receipts in the active slots; no container, third-party or independent-operator reproduction of this head; wave 17, owner decisions, FP adjudication, HF upload, publication and arXiv all open.

## Bottom line

**Ready as an integration checkpoint.** Exact-head hosted validation is terminal green on both tiers, my single-command `make validate` is green, no frozen path moved, the rejection was sound and lost no evidence, and earlier red evidence is intact on GitHub. Not a closure, release, replication or publication claim.
