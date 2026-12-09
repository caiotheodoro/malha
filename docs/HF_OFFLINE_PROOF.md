# Hugging Face release: what is shown without a credential (generated)

Written by `scripts/hf_offline_proof.py measure` from `results/release/hf_offline_proof.json`; do not edit by hand.
Post hoc engineering measurement (D114, D129). It concerns the release packaging only: no
episode, score or registered quantity is involved. **Nothing was uploaded**: no command
here can upload, and the hub in the attack rows is a model, not the hub.

## 1. The package

Source commit `ff47424db0b703f8fad47f864426ba9cdaf36010` (the commit `release/hf-v2.2` named when this was measured). Files in the folder: 442.
Commit-invariant digest: `0721b60c682794538a0922ddc77fb2685deac47b9f5b949fd1878bc82d4fbd15`.

Independent audit: none of these checks calls `verify` of the builder.

| check | holds | detail |
|---|---|---|
| coreutils sha256sum accepts SHA256SUMS | yes | {"n_lines": 441} |
| SHA256SUMS lists every other file of the folder and nothing else | yes | {"n_files": 442} |
| SHA256SUMS and FILES.sha256 are in byte order of path and name no path twice | yes | {"n_lines": {"SHA256SUMS": 441, "v2.2/release/FILES.sha256": 7878}} |
| release/SHA256SUMS names no path twice and lists the archives in the order of RELEASE.json | yes | {"n_lines": 10, "order": "as RELEASE.json states it; not sorted by path"} |
| the JSON index files are their own sorted-key serialisation, byte for byte | yes | {"files": ["MANIFEST.json", "VERSIONS.json", "v2.2/release/RELEASE.json"]} |
| no symlink, no BUILDINFO.json, nothing outside v2.2/ but the four root files | yes |  |
| the gzip program accepts every archive | yes | {"n_archives": 7} |
| gzip headers carry no time and no file name | yes |  |
| bundle members are sorted by path, each path is in one bundle, all under one prefix | yes | {"n_bundles": 6, "n_members": 7880} |
| bundle members have one mtime and no owner | yes | {"member_mtime": [1796634463]} |
| FILES.sha256 is the sha256 of every regular bundle member | yes | {"n_lines": 7878} |
| every loose copy equals the bundle member of the same path | yes | {"n_loose": 426} |
| the bundles hold the tree of the source commit, blob for blob and mode for mode | yes | {"commit": "ff47424db0b703f8fad47f864426ba9cdaf36010", "excluded_prefix": "release/", "n_tracked": 7880} |
| the member mtime is the committer time and the manifest names the commit's tree | yes |  |
| every loose copy is the git blob of its path at the source commit | yes | {"n_loose": 426} |
| snapshot members that are tracked paths equal the commit's blobs | yes | {"members_that_are_not_tracked_paths": ["malha-v2.2-slim/RELEASE_MANIFEST.json"], "n_members": 3747} |

Checks: 16. Failed: 0.

Against the committed index (the four root index files): **identical**, 4 files compared.

Second build, from another clone with `clone and path`, `umask 077`, `GZIP=-1`, `LANG=C`, `LC_ALL=C`, `PYTHONHASHSEED=97`, `SOURCE_DATE_EPOCH=1`, `TZ=Pacific/Kiritimati`: **identical**, 442 files compared, 0 differing. Its own audit: 16 checks, 0 failed.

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
| `stale_v21_tag` | a tag v2.1 exists and the remote head has moved since | plan blocker (D129): the tag is not at the head and nothing of the release is on the remote; --execute refuses | caught before write | yes |
| `truncated_listing` | the hub returns the first page of the listing without a Link header; a foreign v2.2/ path is on a later page | plan blocker (D129): the paged listing and the file list of the repository info do not name the same files; --execute refuses | caught before write | yes |
| `info_without_file_list` | the repository info carries no file list to compare with | plan blocker (D129): an absent second listing is not read as agreement; --execute refuses | caught before write | yes |
| `head_moves_during_read` | the remote head changes between the request that lists the files and the one that reads the tags | plan blocker (D129): the two requests name different heads; --execute refuses | caught before write | yes |
| `v21_tag_kept_after_own_upload` | control: the release is complete on the remote, so the tag v2.1 is one commit behind the head | the tag check asks only while nothing of the release is on the remote | control | yes |
| `listing_short_in_both_reads` | the hub leaves a foreign v2.2/ path out of the paged listing and out of the file list of the repository info alike | nothing: the two listings are answers of one hub, and agree | not caught | yes |
| `v21_tag_made_after_the_head_moved` | the head gained a file after v2.1 and the tag v2.1 was created at that later head | nothing: a tag at the head is taken as the freeze; what v2.1 held is not known to the plan | not caught | yes |

Rows: 32. Observed as expected: 32. control: 6; caught before write: 21; caught after write: 3; not caught: 2. Rows in which the marked token reached an output or a file: 0.

`caught before write`: refused before any command reaches the hub. `caught after write`:
something was written and the run ends without an `uploaded` receipt. `not caught`: the
plan goes ahead; a row of this class holds when that is what was observed.

### Not caught

- `listing_short_in_both_reads`: the hub leaves a foreign v2.2/ path out of the paged listing and out of the file list of the repository info alike. Observed: `{"exits": [0], "listing_check_same_files": true, "listing_complete": false, "plan": {"blockers": 0, "mode": "dry-run", "remote_observed": true, "state": "not_started", "steps": ["whoami", "tag v2.1", "upload", "tag v2.2-exploratory", "download"], "uploaded": false}}`.
- `v21_tag_made_after_the_head_moved`: the head gained a file after v2.1 and the tag v2.1 was created at that later head. Observed: `{"exits": [0], "plan": {"blockers": 0, "mode": "dry-run", "remote_observed": true, "state": "not_started", "steps": ["whoami", "upload", "tag v2.2-exploratory", "download"], "uploaded": false}, "tag_is_at_head": true}`.

## 3. Operator steps

Without a credential (everything above; uploads nothing):

    make release-order            # must say closed; otherwise it names the next command
    make hf-offline-proof-check   # this receipt still describes the builder scripts
    make hf-publish               # rebuild, compare with the index, read the remotes, plan; exits 3
    uv run python scripts/hf_offline_proof.py audit dist/hf/malha-v2.2
    uv run python scripts/hf_offline_proof.py compare dist/hf/malha-v2.2 release/hf-v2.2

Before publishing, read `release/hf-v2.2/REMOTE_STATE.json` for the two rows that are not caught:

- `n_files` must equal the file count the dataset page shows in a browser; the plan compares two listings
  of the API (`listing_check`) and cannot see a path that both leave out;
- if `tags` holds `v2.1`, open that revision on the hub and confirm it is the v2.1 state: the plan
  refuses a tag that is behind the head, and cannot tell a tag that was created at a head that had already moved.

`make hf-remote-compare` reads both public remotes again without a token, writes nothing,
and says whether they are still as the committed `REMOTE_STATE.json` and `UPLOAD_PLAN.json` recorded them.

With a credential (`HF_TOKEN` with write access, or `hf auth login`):

    make hf-remote-compare        # exit 0: the remotes are as the committed plan recorded them
    make hf-publish HF_PUBLISH_FLAGS=--dry-run   # the rehearsal: everything but the upload
    make hf-publish               # exit 0 only with UPLOAD_RECEIPT.json saying uploaded
    uv run python scripts/hf_offline_proof.py audit dist/hf/hf-roundtrip --no-git
    uv run python scripts/hf_offline_proof.py compare dist/hf/malha-v2.2 dist/hf/hf-roundtrip
    git add release/hf-v2.2 && git commit   # the publish record; only then may prose say published

If the run stops:

- `HEAD is not a closed release head`: nothing was rebuilt or written; `make release-order` names the next command;
- `the paged listing names ...` or `the remote head was ...`: the read was cut short or the remote moved
  during it; nothing was written; rerun, and if it repeats, compare `listing_check` with the dataset page;
- `the tag v2.1 is at ...`: nothing was written; compare the tag's revision with the head on the hub,
  delete the tag there if the present head is the one to freeze, then rerun;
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

Observed on this machine (not compared): python 3.12.16, zlib 1.2.11, git version 2.56.1, sha256sum (GNU coreutils) 8.32, gzip 1.10.
