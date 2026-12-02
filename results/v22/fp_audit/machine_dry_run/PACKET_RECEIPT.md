# The two rater packets, built with real scan images (D137)

Written by `scripts/fp_machine_dry_run.py packets --pool <scratch>`; do not edit. A record that on one machine both rater packets were built from regenerated worlds, equalled the digest the protocol manifest expects, and failed verification under each listed damage. it holds no verdict and no result about any arm; nobody read a packet.

- result: ok
- observed with Tesseract 5.5.5, Python 3.12.16, Linux x86_64
- protocol hash: `52ea97fa4f2fb5335d71f76846adebb3bb55d18785554b2325b50aded1d76815`
- one run on one machine; it does not show that another machine or another Tesseract build produces the same images. The packets were deleted or left in a scratch directory; none is committed. No per-page hash is recorded (D102). Offline, `verify` only checks that this record is about the protocol manifest as committed now

| role | sheet | worlds regenerated, each equal to the committed manifest | files expected | present | scan images | missing | not expected | differing | digest equals the protocol manifest's |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| first | primary | 97 | 442 | 442 | 222 | 0 | 0 | 0 | yes |
| second | reliability | 58 | 192 | 192 | 105 | 0 | 0 | 0 | yes |

## Damage a packet check must refuse

Each is applied to the verified packet, checked, and undone.

| | damage | refused (first) | refused (second) |
|---|---|---|---|
| K01 | one byte appended to a page | yes | yes |
| K02 | one byte appended to a scan image | yes | yes |
| K03 | a page removed | yes | yes |
| K04 | a scan image removed | yes | yes |
| K05 | a page of the other rater's packet added | yes | yes |
| K06 | a file named like the key added | yes | yes |
| K07 | a truth directory added | yes | yes |
| K08 | an arm or model name written into a page | yes | yes |
| K09 | the handout replaced by the other rater's | yes | yes |
| K10 | the packet's own manifest names the other role | yes | yes |
| K11 | the other rater's whole packet handed over | yes | yes |

After every damage was undone each packet verified again: first yes, second yes.

## The review screens with the worlds at hand

The review loop names each scan image and says whether the regenerated file is the one the evidence recorded.

| role | items rendered | image lines | identical to the evidence | worlds missing |
|---|---:|---:|---:|---:|
| first | 218 | 254 | 254 | 0 |
| second | 85 | 109 | 109 | 0 |
