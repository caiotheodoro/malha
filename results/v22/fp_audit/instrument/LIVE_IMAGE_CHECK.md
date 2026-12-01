# False-positive hand audit: the scan images of a regenerated pool

Written by `scripts/fp_review.py readiness --pool <scratch> --receipt`; do not edit. A program regenerated the worlds, compared their hashes with the committed pool manifests and compared every scan image the evidence names with the regenerated file. It judged nothing. Decision entry: D092.

- result: every world and every image identical
- observed with Tesseract 5.5.5, Python 3.12.16, Linux x86_64
- one run on one machine; it does not show that another machine or another Tesseract build produces the same images. Offline, `readiness --check` only verifies that this record is about the evidence as committed now

| set | items | worlds | worlds equal to the committed manifest | image references | identical | distinct images |
|---|---:|---:|---:|---:|---:|---:|
| `sample` | 218 | 97 | 97 | 254 | 254 | 222 |
| `rehearsal` | 8 | 7 | 7 | 7 | 7 | 7 |

## Reading packet

the HTML reading packet written by build_v22_fp_evidence.py --packet: a page per sampled item, each scan the evidence names present with the recorded SHA-256, no key, population or truth file, no arm or model name on any page.

- pages: 218; scan images, each identical to the evidence hash: 222
- files: 441; bytes: 122662481
- key, population or truth files in the packet: 0
- pages naming an arm or model: 0
- result: ok

The packet is a local copy and is not committed; this is a record that the one built here was complete.
