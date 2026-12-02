# The two rater packets with real scan images: content and archive (D144)

Written by `scripts/fp_packet_completion.py live --packets <dir>`; do not edit. A record that on one machine the two rater packets, built from regenerated worlds, passed the checks listed and that each listed damage was reported. it holds no verdict and no result about any arm; nobody read a packet.

- result: ok
- observed with Python 3.12.16, Linux x86_64
- protocol hash: `52ea97fa4f2fb5335d71f76846adebb3bb55d18785554b2325b50aded1d76815`
- one run on one machine. The archive hash is a function of the packet's files and of the tar header as Python's tarfile writes it; the scan images come from the regenerated worlds, so another machine gets the same archive only if its images are the ones the evidence recorded, which the packet check tests. The packets and archives are not committed; no per-page hash is recorded (D102). The search for names and paths in an image reads bytes, not pixels: what is printed on a scanned document is the evidence itself and is not searched

## Content

| role | sheet | packet check | scan images | with a problem | text files | with a problem | pages | not the blind view | other files | links |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| first | primary | yes | 222 | 0 | 221 | 0 | 218 | 0 | 0 | 0 |
| second | reliability | yes | 105 | 0 | 88 | 0 | 85 | 0 | 0 | 0 |

Chunk types in the scan images (number of images holding each): first: `IDAT` 222, `IEND` 222, `IHDR` 222; second: `IDAT` 105, `IEND` 105, `IHDR` 105.
Values of the key searched for in every text file: 37.
Files in both packets: 190; with different bytes: 0.

## Damage the content check must report

Applied to a copy of the verified packet, checked, undone.

| | damage | reported (first) | reported (second) | packet check refuses too (first) | packet check refuses too (second) |
|---|---|---|---|---|---|
| C01 | a text chunk naming an arm put into a scan image, checksums right | yes | yes | yes | yes |
| C02 | a text chunk holding a local path | yes | yes | yes | yes |
| C03 | one bit of the image data changed | yes | yes | yes | yes |
| C04 | bytes appended after the image | yes | yes | yes | yes |
| C05 | a local path written on a page | yes | yes | yes | yes |
| C06 | a value of the key written on a page | yes | yes | yes | yes |
| C07 | a rule identifier written on a page | yes | yes | yes | yes |
| C08 | a page showing the claim as issued instead of the blind view | yes | yes | yes | yes |
| C00 | none: the packet after every damage is undone (must be accepted) | accepted | accepted | accepted | accepted |

## One file per packet

| role | members | bytes | SHA-256 of the archive | same bytes from a copy with other times and order | unpacked, it verifies | unpacked listing equals the protocol manifest |
|---|---:|---:|---|---|---|---|
| first | 443 | 123054080 | `90e5d4b4c2f0561cad8bec81f38c3320ac5f21c779f4795c2c78ffc6001cb798` | yes | yes | yes |
| second | 193 | 61552640 | `4aa6c0fe36c9051aa67f0acc196487219a7d3def5af0ea515972980f01d1dded` | yes | yes | yes |

Format: tar (USTAR), not compressed.

| | archive handed to `unpack` | refused (first) | refused (second) |
|---|---|---|---|
| A01 | one bit of the archive changed, the stated hash given | yes | yes |
| A02 | the same archive with no hash given: the packet check must refuse it | yes | yes |
| A03 | the archive cut in half | yes | yes |
| A04 | a member that leaves the directory | yes | yes |
| A05 | a member outside `packet/` | yes | yes |
| A06 | a member that is a link | yes | yes |
| A07 | the other rater's archive | yes | yes |
| A08 | a well-formed archive of the packet with a key file added | yes | yes |
| A00 | none: the archive as written (must be accepted) | accepted | accepted |
