# Hugging Face folder across gzip implementations (generated)

Written by `scripts/hf_cross_gzip.py measure` from `results/release/hf_cross_gzip.json`; do not edit by hand.
Post hoc engineering measurement (D089). It concerns the release packaging only: no
episode, score or registered quantity is involved.

Source commit `735807d5039c15ea0805d8d9f851a10f7574e634`. The folder was built once per compressor from
that commit; the first row is the release call and the reference for the others.

Commit-invariant digest of the reference build: `b68e599d3ff1223668e915d6f8581028b3436c3a75e162d1d254698b07c45b73`.
Files in the folder: 376; declared gzip-dependent: 13.

| build | observed on this machine | archives with other bytes | files differing | `verify` | tar digests | `gzip -dc` gives `tar_sha256` | invariant digest | RELEASE.json fields differing | against the reference as index |
|---|---|---|---|---|---|---|---|---|---|
| `release-call`: build_release.gz_bytes unchanged: gzip.GzipFile, level 9 | python 3.12.16, zlib 1.4 | 0 of 7 | 0 | accepts | equal | equal | equal | 0 | identical |
| `stdlib-level-1`: standard library zlib, level 1 | python 3.12.16, zlib 1.4 | 7 of 7 | 13 | accepts | equal | equal | equal | 5 | gzip only |
| `stdlib-stored`: standard library zlib, level 0 (stored blocks, no compression) | python 3.12.16, zlib 1.4 | 7 of 7 | 13 | accepts | equal | equal | equal | 5 | gzip only |
| `stdlib-huffman-only`: standard library zlib, level 9, strategy Z_HUFFMAN_ONLY | python 3.12.16, zlib 1.4 | 7 of 7 | 13 | accepts | equal | equal | equal | 5 | gzip only |
| `gnu-gzip`: the gzip program, `gzip -9 -n` (its own deflate, not zlib) | program gzip 1.10 | 7 of 7 | 13 | accepts | equal | equal | equal | 5 | gzip only |
| `zlib-ng`: zlib-ng through the zlib-ng Python package, level 9 | library zlib-ng 2.3.3, package zlib-ng 1.1.0 | 7 of 7 | 13 | accepts | equal | equal | equal | 5 | gzip only |
| `isa-l`: Intel ISA-L through the isal Python package, level 3 (its highest) | library ISA-L 2.32.1, package isal 1.9.1 | 7 of 7 | 13 | accepts | equal | equal | equal | 5 | gzip only |
| `other-python`: the release call (gzip.GzipFile, level 9) under another interpreter | python 3.10.12, zlib 1.2.11 | 0 of 7 | 0 | accepts | equal | equal | equal | 0 | identical |

Builds: 8. With archive bytes other than the reference: 6. Rows on which a check failed: 0.

Same archive bytes as the reference, so no evidence about a differing gzip: `other-python`.

Committed index `release/hf-v2.2` at measurement time: source commit `7b037a1f5a67f44af6d5a6a5f08ffe7ede4c59ad` (another commit); invariant digest DIFFERS; reference build DOES NOT reproduce its four files byte for byte.

## What a row checks

A row holds when `verify` accepts the folder, every tar digest and the invariant digest
equal the reference's, no file outside the declared gzip-dependent list differs, the
declared files that quote an archive all differ exactly when an archive does,
`RELEASE.json` differs only in `bundles[].bytes`, `bundles[].sha256`, `snapshot.bytes`, `snapshot.sha256`, `totals.archive_bytes`,
the text files that quote an archive differ only in digits and digests on the same
lines, and `verify --index` against the reference build fails with the gzip-only
message whenever a byte differs.

## Limits

One machine. Within one process the steps that read only the commit (reading the
tree, the packaging, key-shape and privacy gates) run once and are reused; everything
that touches a compressed byte runs per build. The compressors are the ones this machine had; the identity column is
what each reported and is not compared on a rerun, and neither are the archive sizes
and digests in the receipt. Agreement of archive bytes between two zlib builds is an
observation about those two builds, not a guarantee. Nothing here was uploaded.
`make hf-cross-gzip-check` re-derives the verdicts from the receipt and fails when
the builder scripts are not the ones measured; it does not rebuild.
