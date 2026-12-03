# Release closure record (generated)

Written by `scripts/release_ordering.py close` (D107); checked by `make release-closure-check`. It is about the tree whose content hash is below, not about a commit id: it stays true on any commit with the same contents outside `results/ci/` and the files a publish run writes.

| | |
|---|---|
| verdict | `closed` |
| source commit (what the indexes name and a publish uploads) | `21ff160c3f2bed6cafe2c4ee8df1402003776086` |
| validated tree (without `results/ci/` and the publish-run files) | `773e1b4f224b6b41885f2ea72d6070585edd44c098baeb7c65274c6f6461d977` |
| source digest (tree without every layer) | `a553d5ef29cfa7e25ca61f7ee2a9805fa7840354330244abe5cd4724ef1bf484` |

## Order

| layer | written by | may name | holds | files | differ from the source commit |
|---|---|---|---|---|---|
| index | `make release-refresh` | the source commit | yes | 9 | 9 |
| preflight | `make paper-preflight` | the source commit, as each index quotes it | yes | 2 | 2 |
| cross_gzip | `make hf-cross-gzip` | the source commit and the hashes of the builder scripts | yes | 2 | 2 |
| offline_proof | `make hf-offline-proof` | the source commit and the hashes of the builder scripts | yes | 2 | 2 |
| ci | `make ci-receipt CI_TIER=full && make ci-fetch` | the hash of the tree without results/ci/ | yes | 103 | 9 |

The published bundles are the tree of the source commit. The paths counted in the last column are not in them, or are in them as they were at that commit.

## Publish dry run

| | |
|---|---|
| remotes read at | 2026-12-03T13:23:45Z |
| dataset repository | `caiotheodoro/malha-benchmark` at `f862c83141bb74d348ee811998b80ab2331444e1` |
| remote state | `not_started` |
| blockers | 0 |
| files in the folder | 435 (63279710 bytes) |
| would add / overwrite / delete | 434 / 1 / 0 |
| source commit reachable on the public source repository from | refs/heads/hillclimb/w12-integrated-malha |
| credentials on this machine | absent |
| pinned CLI parsed every planned command | True |
| uploaded | False |
| plan fields that differ from the committed plan | none |

The remotes were read without a token at observed_at; the CLI check shows the pinned CLI parses each command and nothing about what the hub accepts.
