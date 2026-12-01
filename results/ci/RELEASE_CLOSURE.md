# Release closure record (generated)

Written by `scripts/release_ordering.py close` (D107); checked by `make release-closure-check`. It is about the tree whose content hash is below, not about a commit id: it stays true on any commit with the same contents outside `results/ci/` and the files a publish run writes.

| | |
|---|---|
| verdict | `closed` |
| source commit (what the indexes name and a publish uploads) | `a6eed6d119be38b5ee9e50c37893ae029e8bf4fa` |
| validated tree (without `results/ci/` and the publish-run files) | `2159a28241736c5f6da6b92204433ff009398c4afc63d754ba3530c61b8cef8e` |
| source digest (tree without every layer) | `3afcde2bf8ee6b43a2107b387dbf2ecf9c17ff392154c748eb158b0724420fcd` |

## Order

| layer | written by | may name | holds | files | differ from the source commit |
|---|---|---|---|---|---|
| index | `make release-refresh` | the source commit | yes | 9 | 9 |
| preflight | `make paper-preflight` | the source commit, as each index quotes it | yes | 2 | 2 |
| cross_gzip | `make hf-cross-gzip` | the source commit and the hashes of the builder scripts | yes | 2 | 2 |
| ci | `make ci-receipt CI_TIER=full && make ci-fetch` | the hash of the tree without results/ci/ | yes | 11 | 10 |

The published bundles are the tree of the source commit. The paths counted in the last column are not in them, or are in them as they were at that commit.

## Publish dry run

| | |
|---|---|
| remotes read at | 2026-12-01T08:54:34Z |
| dataset repository | `caiotheodoro/malha-benchmark` at `f862c83141bb74d348ee811998b80ab2331444e1` |
| remote state | `not_started` |
| blockers | 0 |
| files in the folder | 386 (58346917 bytes) |
| would add / overwrite / delete | 385 / 1 / 0 |
| source commit reachable on the public source repository from | refs/heads/hillclimb/w5-integrated-malha |
| credentials on this machine | absent |
| pinned CLI parsed every planned command | True |
| uploaded | False |
| plan fields that differ from the committed plan | none |

The remotes were read without a token at observed_at; the CLI check shows the pinned CLI parses each command and nothing about what the hub accepts.
