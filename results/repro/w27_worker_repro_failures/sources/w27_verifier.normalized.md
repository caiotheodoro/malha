# malha wave-27 integration — independent verifier report

## Verdict: ready (as an integration checkpoint only)

Commit `758b382ee96fedc8392300fed3824c673b568267` on `hillclimb/w27-integrated-malha` is **ready as an integration head**: structurally real, frozen-compliant, append-only, secrets-clean, and its exact-head hosted validation is terminal green on both tiers. I confirmed that from the GitHub API and the downloaded artifacts, not from the finisher's prose.

This is not wave-17 closure, release readiness, owner action, third-party reproduction, publication or arXiv readiness. All of those boundaries stay open.

My own two local full-tier reruns were each **completed with one environmental test failure**, not single-pass green. Each failure passes in the other environment and after the environmental cause is removed (details below). I therefore rely on the hosted run for the "green" claim and on my reruns as corroboration of every step and every test.

## Scope

- Separate cloud VM. No tracked edit, commit, push, PR, tag, upload or arXiv action.
- Remote branch head equals the named commit; the branch has not advanced. Merge base with wave-26 is exactly `537ea1fefc3de9433682fb43659dba851e30799f`.
- Prior verifier report (wave-26, needs-fix) read first.
- Work area outside the repo: `~/repos/malha-verifier-w27` (logs, receipts, artifacts).

## Diff versus base and topology

- 31 commits, 10 merges, 154 files changed (77 added, 77 modified, 0 deleted), +25,671 / −280. The finisher's "28 commits" counts the state before its own 3 commits.
- Each of the 10 merges has, as second parent, the current remote head of its `hillclimb/w27/*` worker branch.
- `git diff --check` clean. No AI-attribution trailers.
- `docs/DECISIONS.md`: +884 / −0; exactly D351–D361 appended, each POST HOC and dated.

## Frozen compliance

- Aggregate diff over `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2`, `results/v22`: empty (names and mode/summary).
- Per-commit check over all 31 commits (including merges, `-m`): no commit touches a frozen path, so nothing was changed and reverted.
- Gates rerun here, exit 0: `frozen_base.py gate` (27 bases, 14 paths), `append_only_gate.py gate` (31 commits, 11 new headings), `decision_metadata.py gate` (363 entries).
- `frozen_bases.json` is a pure append of the wave-26 row.
- No DECISIONS authorization for a frozen edit is needed; none occurred.

## Hosted evidence (inspected directly)

| Run | Head | Classification | What I observed |
|---|---|---|---|
| 48192175921 | `758b382ee` | completed green | Both jobs success, attempt 1. Full: junit 3,367 tests, 0 failed, 0 errors, 0 skipped; 15/15 steps. Extended: 0 failed, 0 errors, 3 skipped (two `pdftotext`, one `pdffonts`); 13/13 steps. |
| 48176237659 | `56bc0c2b0` | completed red | Full: 16 failures + 3 errors. Extended: 17 failures + 3 errors, 2 skipped. `test` and `lane_check_tier` steps failed. |
| 48163460750 | `8b65b8aef` | completed red | Full: 36 failures. Extended: 37 failures, 2 skipped. |
| 48109241008 | `537ea1fef` (wave-26) | red (full) + incomplete (extended) | Full job failed in validation; extended job failed at bootstrap, so no extended receipt exists. Unchanged. |

- All six wave-27 artifact zips downloaded; SHA-256 equals the GitHub digest and the finisher's values (`f5c3c9eb…`, `6d0d795f…`, `2ce09d19…`, `5dea2f8d…`).
- Receipt hashes match: full `d5d877b2…`, extended `3565bbc0…`, red full `a88c6039…`, red extended `7cba3b5b…`.
- Both green receipts name commit `758b382ee…` and content-tree hash `a763af28…f427`; my two local receipts compute the same hash.
- Nothing is incomplete or interrupted for the wave-27 head.

## Independent reruns at `758b382ee`

Environment matches the hosted full-tier job: Ubuntu 22.04, TeX Live 2021 distro packages, poppler-utils, pinned Tesseract 5.5.5, locked `uv` env.

| Run | Result | Classification |
|---|---|---|
| A: `ci_validate.py run --tier full` in the VM's pre-existing checkout (all remote refs) | 14/15 steps passed; tests 3,366 passed, 1 failed, 0 skipped; tree clean before/after | completed, one environmental failure |
| B: same command in a fresh `umask 022` clone (only 3 remote branches fetched) | 14/15 steps passed; tests 3,359 passed, 1 failed, 7 skipped; tree clean before/after | completed, one environmental failure |
| C: targeted rerun in clone B after fetching all remote branches | 157 tests across the 8 affected files: all passed, no skips | completed green (partial scope) |

- **Run A failure:** `test_revenue_field_decision_deepening::test_execute_in_a_scratch_copy_refuses_an_applied_option_and_passes_after_rollback`. The assertion diff is mode 0664 vs 0644 on `CONTRACTS.md` with identical content hash. 138 tracked files in that checkout were mode 664 from the VM snapshot. It passed in clone B (all files 644). This confirms the finisher's "file-mode artifact" reading independently; it was not reproduced in a clean clone.
- **Run B failure:** `test_w25_ready_verifier_integration_audit::test_committed_audit_is_current_and_every_guard_holds`, plus 7 history/ref skips. Cause: my clone had not fetched the other remote branches. It passed in run A and in run C.
- Every one of the 3,367 tests passed in at least one of my runs; every non-test step (privacy, provenance, frozen gate, v22 rebuild byte-identity, pool sample, export, realism, missing-cells, final-head check, 49/49 lane tier, arXiv check, paper preflight) passed in both.
- Receipts (not committed): A `5b022dc8…ae71`, B `2adc625c…165a`.
- The finisher's local receipt `1b90d333…` was not available to me and is unverified.

## The 3 finisher commits

- The `pdffonts` skip follows the existing `pdftotext` pattern. The assertion body is unchanged and ran (and passed) on the hosted full tier and in my runs. It is declared in `skip_reconciliation.py`; `--check` passes with 43 sites.
- Other changes are generated outputs: decision-currency macro D360→D361, hashes, PDFs, manifest, preflight. `arxiv_check` and `paper_preflight_check` rebuilt them byte-identically here, which is evidence against hand edits.
- `repro.yml` now allows `continue-on-error` only on the two cache steps; the guarding test pins that. It cannot mask a validation failure.

## Secrets, privacy, generated numbers, framing

- Token/private-key pattern scan over all added lines: zero hits. `release_gate.py keys`: 8,114 files, 0 findings. Privacy gate step passed. No `docs/private*` tracked.
- README unchanged. Paper source changed only in a generated provenance macro. No registered number, interval or status moved.
- D361 states it makes no green claim and closes nothing. I found no overclaim in the tree.
- Remote state: 0 open PRs; tags still `prereg-v1`, `prereg-v2`, `v2.1-corrected-artifacts`; one pre-existing draft release; HF dataset still `f862c831…` (2026-11-30); wave 17 still `f1caac4f…`.

## Checkpoint reality

- D356 container evidence is real: run 48129881420 is success; its artifact digest matches; the downloaded receipt is byte-identical to the committed `container_receipt_w26_hosted_full.json` and records 270/270 worlds, network none, commit `537ea1fef`. It is about the wave-26 head, one GitHub runner, not the wave-27 head.
- The other lanes are evidence-engineering and hygiene (red-evidence binding, micromamba provisioning receipt, command-manifest control, audits). They are bounded improvements, not independent scientific results.

## Disposition of the wave-26 blocking findings

| Finding | State |
|---|---|
| Exact-head validation red (8 stale audits) | Repaired on wave-27; the wave-27 head is green. The wave-26 run stays red. |
| No extended-tier evidence | Present for the wave-27 head. Still absent for wave-26. |
| 348-test focused claim not machine-pinned | Not retroactively fixable; control added. See nonblocking 2. |

## Blocking findings

None.

## Nonblocking findings

1. The two red wave-27 runs (48163460750, 48176237659) and the green run (48192175921) are not named anywhere in the tree. D361 mentions "two further terminal red hosted runs" without ids. They are preserved only on GitHub (artifacts expire) and in the finisher report. A successor head should store them.
2. The finisher report fails the repo's own control: `focused_command_manifest.py validate` exits 1 with `numbered_nonblocking_findings_missing_from_mapping` (prior findings 1–10 unmapped). It makes no focused-pytest claim, so the wave-26 defect itself is not repeated.
3. I have no single-pass all-green local run; both of mine carry one environmental failure. Two tests are brittle to checkout shape: one to group-writable file modes, one to missing remote branches (it fails instead of skipping).
4. All ten `hillclimb/w27/*` worker-branch `repro` runs concluded failure. The finisher report does not mention them. I observed conclusions only.
5. The finisher's 3 commits use author email `[email-redacted]`; the other 28 use the noreply address.
6. `release_ordering.py status` still exits 1 (STALE/OPEN). Green validation transfers no slot.
7. No container, third-party or independent-operator reproduction of the wave-27 head exists.
8. Wave 17, owner decisions, human FP adjudication, HF/release ancestor-source lag, publication and arXiv remain open. Preflight: 57 pass, 0 fail, 9 non-gating observations.

## Bottom line

**Ready as an integration checkpoint.** The wave-26 needs-fix defects are repaired at this head, the exact-head hosted run is terminal green on both tiers, earlier red evidence is intact on GitHub, and no frozen path moved. Not a closure, release, replication or publication claim.
