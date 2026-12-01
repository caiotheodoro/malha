# Hugging Face release: what is shown without a credential (generated)

Written by `scripts/hf_offline_proof.py measure` from `results/release/hf_offline_proof.json`; do not edit by hand.
Post hoc engineering measurement (D114). It concerns the release packaging only: no
episode, score or registered quantity is involved. **Nothing was uploaded**: no command
here can upload, and the hub in the attack rows is a model, not the hub.

## 1. The package

Source commit `a6eed6d119be38b5ee9e50c37893ae029e8bf4fa` (the commit `release/hf-v2.2` named when this was measured). Files in the folder: 386.
Commit-invariant digest: `352d2f8a87f4200e3bd53fbeeac0c2a99756d5e3e561a6f6fef299aa677808d6`.

Independent audit: none of these checks calls `verify` of the builder.

| check | holds | detail |
|---|---|---|
| coreutils sha256sum accepts SHA256SUMS | yes | {"n_lines": 385} |
| SHA256SUMS lists every other file of the folder and nothing else | yes | {"n_files": 386} |
| no symlink, no BUILDINFO.json, nothing outside v2.2/ but the four root files | yes |  |
| the gzip program accepts every archive | yes | {"n_archives": 7} |
| gzip headers carry no time and no file name | yes |  |
| bundle members are sorted by path, each path is in one bundle, all under one prefix | yes | {"n_bundles": 6, "n_members": 6922} |
| bundle members have one mtime and no owner | yes | {"member_mtime": [1796112880]} |
| FILES.sha256 is the sha256 of every regular bundle member | yes | {"n_lines": 6920} |
| every loose copy equals the bundle member of the same path | yes | {"n_loose": 370} |
| the bundles hold the tree of the source commit, blob for blob and mode for mode | yes | {"commit": "a6eed6d119be38b5ee9e50c37893ae029e8bf4fa", "excluded_prefix": "release/", "n_tracked": 6922} |
| the member mtime is the committer time and the manifest names the commit's tree | yes |  |
| every loose copy is the git blob of its path at the source commit | yes | {"n_loose": 370} |
| snapshot members that are tracked paths equal the commit's blobs | yes | {"members_that_are_not_tracked_paths": ["malha-v2.2-slim/RELEASE_MANIFEST.json"], "n_members": 2789} |

Checks: 13. Failed: 0.

Against the committed index (the four root index files): **identical**, 4 files compared.

Second build, from another clone with `clone and path`, `umask 077`, `GZIP=-1`, `LANG=C`, `LC_ALL=C`, `PYTHONHASHSEED=97`, `SOURCE_DATE_EPOCH=1`, `TZ=Pacific/Kiritimati`: **identical**, 386 files compared, 0 differing. Its own audit: 13 checks, 0 failed.

Dry run on this folder, in a child process under an audit hook, with a marked token in
the environment and the committed `REMOTE_STATE.json` served page by page by the model:

| | |
|---|---|
| exit | [0] |
| remote paths listed, over tree pages | 5114, 6 |
| listing equals the committed observation | true |
| plan fields equal to the committed plan | blockers, effect, local, manifest_sha256, remote_state, sha256sums_sha256, source_commit, target |
| planned commands equal the committed plan's | true |
| requests | {"hosts": ["huggingface.co"], "methods": ["GET"], "n": 8, "with_authorization": 0, "with_body": 0} |
| sockets opened by the process | 0 |
| commands that reached the stand-in CLI outside the syntax check | 0 |
| syntax-check calls; any with the token in its environment | 6; false |
| files written by the process | `<a temporary directory>`, `<work>/index/REMOTE_STATE.json`, `<work>/index/UPLOAD_PLAN.json`, `<work>/index/UPLOAD_PLAN.md` |
| marked token in an output or a file | false |

## 2. Stale-state attacks

Fixture repository with fixed commits; modelled hub holding 7 v2.1 paths, 3 per listing page. Each row runs the builder's `upload`
command unchanged in its own process.

| row | stale state or question | answered by | class | holds |
|---|---|---|---|---|
| `offline_dry_run` | control: `upload --offline` with a token in the environment | the dry run | control | yes |
| `offline_syntax_check` | control: `upload --offline --check-cli`; what the syntax-check children are given | check_cli strips the token and points at a dead endpoint | control | yes |
| `online_dry_run` | control: dry run against a remote that holds v2.1 only, listed over several pages | remote_state follows the Link header; requests are unauthenticated GETs | control | yes |
| `execute_end_to_end` | control: `--execute` on that remote, then the same command again | the plan; the receipt is what the remote says afterwards | control | yes |
| `resume_untagged` | control: an earlier run uploaded the folder and stopped before the tag | state uploaded_untagged: only the tag and the round trip run | control | yes |
| `stale_extra_file` | the folder holds a file left by an earlier build | verify, before any plan or request | caught before write | yes |
| `stale_file_content` | one loose file of the folder is the version of another commit | verify, before any plan or request | caught before write | yes |
| `folder_of_another_commit` | the whole folder is a consistent build of another commit than the committed index names | verify --index only: the folder alone verifies | caught before write | yes |
| `build_leftovers` | an interrupted build left `.building`, an old output folder with other files and an old BUILDINFO beside it | build replaces all three | caught before write | yes |
| `offline_plan_as_observation` | the plan was rewritten with --offline; the REMOTE_STATE.json of an older observation is still beside it | release_ordering.index_layer (make release-order): a plan that read no remote does not close the index layer | caught before write | yes |
| `remote_state_of_another_observation` | REMOTE_STATE.json is from another observation than the plan | release_ordering.index_layer compares the two heads | caught before write | yes |
| `stale_upload_receipt` | UPLOAD_RECEIPT.json says `uploaded` for an earlier manifest and prose says the folder is published | release_ordering.claim_problems: only a receipt for the committed MANIFEST.json backs the sentence | caught before write | yes |
| `foreign_v22_path` | the remote holds a path under v2.2/ from an earlier attempt | plan blocker; --execute refuses | caught before write | yes |
| `stale_root_files` | the remote holds this folder under v2.2/ and an older card at the root | plan blocker; --execute refuses | caught before write | yes |
| `tag_exists_nothing_uploaded` | the release tag exists on a remote without the folder | plan blocker; --execute refuses | caught before write | yes |
| `tag_at_older_head` | the folder is on the remote and the release tag is at an older head | plan blocker; --execute refuses | caught before write | yes |
| `remote_moves_after_dry_run` | the remote changes between the dry run and --execute | --execute observes again and plans from that | caught before write | yes |
| `token_refused` | a token is present and the hub refuses it | `auth whoami` is the first step and stops the run | caught before write | yes |
| `execute_without_credentials` | --execute on a machine without a token | refused after the unauthenticated read | caught before write | yes |
| `execute_offline` | --execute --offline with a token | refused: no observation | caught before write | yes |
| `remote_missing` | the remote repository does not exist (404) | state not_observed; --execute refuses | caught before write | yes |
| `source_commit_not_pushed` | the source commit is on no ref of the source remote | plan blocker; --execute refuses | caught before write | yes |
| `stale_round_trip_copy` | a good copy from an earlier run is in the round-trip directory and the download fails | the last step removes the directory first; no receipt without a download; the rerun finds the release complete | caught after write | yes |
| `race_inside_execute` | another writer adds a path under v2.2/ after --execute has observed the remote | not preventable from the client; the receipt is the remote afterwards and says not uploaded | caught after write | yes |
| `upload_does_nothing` | the upload command exits 0 and writes nothing | the round trip fails and no receipt is written; both tags were created and stay | caught after write | yes |
| `stale_v21_tag` | a tag v2.1 exists and the remote head has moved since | nothing: the plan takes the tag as the freeze of the present head | not caught | yes |
| `truncated_listing` | the hub returns the first page of the listing without a Link header; a foreign v2.2/ path is on a later page | nothing: the listing is not checked against another count | not caught | yes |

Rows: 27. Observed as expected: 27. control: 5; caught before write: 17; caught after write: 3; not caught: 2. Rows in which the marked token reached an output or a file: 0.

`caught before write`: refused before any command reaches the hub. `caught after write`:
something was written and the run ends without an `uploaded` receipt. `not caught`: the
plan goes ahead; a row of this class holds when that is what was observed.

### Not caught

- `stale_v21_tag`: a tag v2.1 exists and the remote head has moved since. Observed: `{"exits": [0], "plan": {"blockers": 0, "mode": "dry-run", "remote_observed": true, "state": "not_started", "steps": ["whoami", "upload", "tag v2.2-exploratory", "download"], "uploaded": false}, "tag_is_at_head": false}`.
- `truncated_listing`: the hub returns the first page of the listing without a Link header; a foreign v2.2/ path is on a later page. Observed: `{"exits": [0], "foreign_path_seen": false, "listing_complete": false, "plan": {"blockers": 0, "mode": "dry-run", "remote_observed": true, "state": "not_started", "steps": ["whoami", "tag v2.1", "upload", "tag v2.2-exploratory", "download"], "uploaded": false}}`.

## 3. Operator steps

Without a credential (everything above; uploads nothing):

    make release-order            # must say closed; otherwise it names the next command
    make hf-offline-proof-check   # this receipt still describes the builder scripts
    make hf-publish               # rebuild, compare with the index, read the remotes, plan; exits 3
    uv run python scripts/hf_offline_proof.py audit dist/hf/malha-v2.2
    uv run python scripts/hf_offline_proof.py compare dist/hf/malha-v2.2 release/hf-v2.2

Before publishing, read `release/hf-v2.2/REMOTE_STATE.json` for the two rows that are not caught:

- if `tags` holds `v2.1`, `tag_targets.v2.1` must equal `sha`; if it does not, the present head
  is not the one the tag froze, and the tag has to be moved or the difference accepted by hand;
- `n_files` must equal the file count the dataset page shows; a smaller number is a truncated listing.

With a credential (`HF_TOKEN` with write access, or `hf auth login`):

    make hf-publish               # exit 0 only with UPLOAD_RECEIPT.json saying uploaded
    uv run python scripts/hf_offline_proof.py audit dist/hf-roundtrip --no-git
    uv run python scripts/hf_offline_proof.py compare dist/hf/malha-v2.2 dist/hf-roundtrip
    git add release/hf-v2.2 && git commit   # the publish record; only then may prose say published

If the run stops:

- `command failed: auth whoami`: nothing was written; fix the token and rerun;
- after the upload, before the tag: rerun; the plan reads `uploaded_untagged` and only tags and downloads;
- the download or the comparison fails: no receipt is written. If the remote lacks the folder and has the tag `v2.2-exploratory`,
  the next plan is blocked by that tag; delete it on the hub by hand, then rerun;
- `the remote reads as blocked, not complete`: something else wrote under `v2.2/` during the run; the receipt says
  not uploaded; remove the foreign path on the hub by hand, then rerun.

`compare` exits 0 for identical, 1 for gzip-only, 2 for a content difference. A gzip-only difference
still stops `make hf-publish` (D079): the published bytes are the indexed ones.

## Limits

One machine. The hub is a model written from the public API's documented shape and from the
committed observation; its page size, its LFS rule and its error behaviour are assumptions.
The CLI is a stand-in: the rows say nothing about what the pinned CLI or the hub accept.
The audit hook sees what this Python process opens and starts, not what a child does;
a child started by `--execute` inherits the environment, the token included, as the CLI needs.
The attack list is the one written here; a state it does not name is not covered.
The package section was measured once, at the commit above; the test suite repeats the
attack rows and compares them with the receipt, and does not rebuild the real folder.

Observed on this machine (not compared): python 3.12.16, zlib 1.4, git version 2.56.0, sha256sum (GNU coreutils) 8.32, gzip 1.10.
