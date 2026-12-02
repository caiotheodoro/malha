# Release closure record (generated)

Written by `scripts/release_ordering.py close` (D107); checked by `make release-closure-check`. It is about the tree whose content hash is below, not about a commit id: it stays true on any commit with the same contents outside `results/ci/` and the files a publish run writes.

| | |
|---|---|
| verdict | `closed` |
| source commit (what the indexes name and a publish uploads) | `ca26600405bf94c65621752a7de9a5f0d0a75f15` |
| validated tree (without `results/ci/` and the publish-run files) | `1cd571c75ad971962c154356232eb6f14d6589e9a5295985f840f740c9ccd777` |
| source digest (tree without every layer) | `80d263d88cf05429f23ac0e08f9e25dd349e9faade2faf2a6f34fc582b88125e` |

## Order

| layer | written by | may name | holds | files | differ from the source commit |
|---|---|---|---|---|---|
| index | `make release-refresh` | the source commit | yes | 9 | 9 |
| preflight | `make paper-preflight` | the source commit, as each index quotes it | yes | 2 | 2 |
| cross_gzip | `make hf-cross-gzip` | the source commit and the hashes of the builder scripts | yes | 2 | 2 |
| ci | `make ci-receipt CI_TIER=full && make ci-fetch` | the hash of the tree without results/ci/ | yes | 28 | 8 |

The published bundles are the tree of the source commit. The paths counted in the last column are not in them, or are in them as they were at that commit.

## Publish dry run

| | |
|---|---|
| remotes read at | 2026-12-02T09:00:49Z |
| dataset repository | `caiotheodoro/malha-benchmark` at `f862c83141bb74d348ee811998b80ab2331444e1` |
| remote state | `not_started` |
| blockers | 0 |
| files in the folder | 399 (59582725 bytes) |
| would add / overwrite / delete | 398 / 1 / 0 |
| source commit reachable on the public source repository from | refs/heads/hillclimb/w7-integrated-malha, refs/heads/hillclimb/w8/malha-adversarial-integration-audit, refs/heads/hillclimb/w8/malha-d107-closure-automation, refs/heads/hillclimb/w8/malha-fp-blind-review-completion, refs/heads/hillclimb/w8/malha-frontier-quota-controller-hardening, refs/heads/hillclimb/w8/malha-h5-depth-rebuild-integration, refs/heads/hillclimb/w8/malha-hf-upload-operator-runbook, refs/heads/hillclimb/w8/malha-preregv3-owner-execution-pack, refs/heads/hillclimb/w8/malha-release-order-rejected-audit, refs/heads/hillclimb/w8/malha-revenue-field-owner-decision, refs/heads/hillclimb/w8/malha-wave6-closing-record-backfill |
| credentials on this machine | absent |
| pinned CLI parsed every planned command | True |
| uploaded | False |
| plan fields that differ from the committed plan | none |

The remotes were read without a token at observed_at; the CLI check shows the pinned CLI parses each command and nothing about what the hub accepts.
