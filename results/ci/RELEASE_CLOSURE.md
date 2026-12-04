# Release closure record (generated)

Written by `scripts/release_ordering.py close` (D107); checked by `make release-closure-check`. It is about the tree whose content hash is below, not about a commit id: it stays true on any commit with the same contents outside `results/ci/` and the files a publish run writes.

| | |
|---|---|
| verdict | `closed` |
| source commit (what the indexes name and a publish uploads) | `80ff0388edba5390975311789102d2ba5979ab92` |
| validated tree (without `results/ci/` and the publish-run files) | `6acf8826f0dc5ff004c0dd1a5b13568688c04ab185c4cde47a56f702529b973d` |
| source digest (tree without every layer) | `6e369650cd5aff0a6cc6444a6ea4d9b7c780d9a2a8615b323fe1ecbe03bec803` |

## Order

| layer | written by | may name | holds | files | differ from the source commit |
|---|---|---|---|---|---|
| index | `make release-refresh` | the source commit | yes | 9 | 9 |
| preflight | `make paper-preflight` | the source commit, as each index quotes it | yes | 2 | 2 |
| cross_gzip | `make hf-cross-gzip` | the source commit and the hashes of the builder scripts | yes | 2 | 2 |
| offline_proof | `make hf-offline-proof` | the source commit and the hashes of the builder scripts | yes | 2 | 2 |
| ci | `make ci-receipt CI_TIER=full && make ci-fetch` | the hash of the tree without results/ci/ | yes | 162 | 19 |

The published bundles are the tree of the source commit. The paths counted in the last column are not in them, or are in them as they were at that commit.

## Publish dry run

| | |
|---|---|
| remotes read at | 2026-12-04T10:48:25Z |
| dataset repository | `caiotheodoro/malha-benchmark` at `f862c83141bb74d348ee811998b80ab2331444e1` |
| remote state | `not_started` |
| blockers | 0 |
| files in the folder | 442 (64789013 bytes) |
| would add / overwrite / delete | 441 / 1 / 0 |
| source commit reachable on the public source repository from | refs/heads/hillclimb/w14-integrated-malha |
| credentials on this machine | absent |
| pinned CLI parsed every planned command | True |
| uploaded | False |
| plan fields that differ from the committed plan | none |

The remotes were read without a token at observed_at; the CLI check shows the pinned CLI parses each command and nothing about what the hub accepts.
