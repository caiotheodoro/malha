# results/v2/vlm_ocr — transcription-substitution floors

Outputs of `scripts/run_vlm_ocr_floor.py`. Everything here is written by that
script; nothing here is ever written into a world directory.

| Path | What |
|---|---|
| `cache/<pool-tag>/tess_raw/<noise>/seed<N>/<doc>.json` | local Tesseract, pixels untouched (control); untracked, regenerable |
| `cache/<pool-tag>/tess_deskew/<noise>/seed<N>/<doc>.json` | deterministic deskew/clean-up + Tesseract |
| `cache/<pool-tag>/vlm_glm-5.3-flash/<noise>/seed<N>/<doc>.json` | one stateless VLM request per image; tracked in git for complete cells only (D055) — provider output, not regenerable |
| `usage_<pool-tag>.jsonl` | one row per billed VLM request (retries included) |
| `episodes_<pool-tag>.jsonl` | scored episodes, same row schema as `results/v2/episodes_scripted.jsonl` |
| `summary_<pool-tag>.json` | pool means, per-scan-class recall, paired world bootstrap |
| `fidelity_<pool-tag>.json` | transcript token recall vs `truth/ocr_perfect` (telemetry) |
| `dev_selection.json` | preprocessing-variant comparison on DEV seeds 7/13/42 only |

Arms (rules are frozen and identical; only the transcript source differs):

| Arm | Transcript source | Model calls |
|---|---|---|
| `ocr_rules_book4` | the world's `docs/ocr` (generation-time Tesseract) | 0 |
| `ocr_rules_book4_reocr` | `tess_raw` — this host's Tesseract, no preprocessing | 0 |
| `ocr_rules_book4_deskew` | `tess_deskew` — `malha.eval.preprocess` variant `deskew` | 0 |
| `ocr_rules_book4_vlm` | `vlm_glm-5.3-flash` — `opencode-go/glm-5.3-flash`, 1 request/image | 1 per scan |

(`ocr_rules_reocr|deskew|vlm` are the same without the book4 rules.)

`_reocr` exists because the pool cache only records Tesseract `5.x`; a local
build does not reproduce it byte-for-byte. The deskew effect is therefore
`_deskew − _reocr` (same binary), and `_reocr − ocr_rules_book4` is the
binary-drift term. Both contrasts are in `summary_<pool-tag>.json`.

## Measurement commands (not run by the implementing lane)

Run from the repo root. `MALHA_TESSERACT_CMD` pins the binary (the external
caches record its exact version); `OPENCODE_API_KEY` must already be in the
environment — the script never reads a dotfile and never prints the key.

```bash
export MALHA_TESSERACT_CMD=$HOME/.local/malha-tess5/env/bin/tesseract   # 5.5.5 on this VM
R="uv run python scripts/run_vlm_ocr_floor.py"

# legacy locked pool (seeds 501-530), default --pool-root results/v2/pool --pool-tag legacy_v21
$R ocr-cache  --backend tess_raw    --noise all --seeds 501-530 --workers 6
$R ocr-cache  --backend tess_deskew --noise all --seeds 501-530 --workers 6
$R transcribe --noise mild_scan  --seeds 501-530 --workers 4
$R transcribe --noise noisy_scan --seeds 501-530 --workers 4
$R status   --noise all --seeds 501-530
$R eval     --noise all --seeds 501-530 --strict
$R fidelity --noise all --seeds 501-530
$R summary

# another pool, e.g. the gen 2.2 confirmatory pool
P="--pool-root <pool dir containing <noise>/seed<N>/> --pool-tag v22"
$R ocr-cache --backend tess_raw $P --noise noisy_scan && $R ocr-cache --backend tess_deskew $P --noise noisy_scan
$R transcribe $P --noise noisy_scan --workers 4
$R eval $P --noise noisy_scan --strict && $R fidelity $P --noise noisy_scan && $R summary $P
```

All subcommands are resumable and idempotent: valid cache rows are kept,
`eval` rewrites `episodes_<tag>.jsonl` sorted and byte-identically, and an
`(arm, noise)` cell whose cache is incomplete is skipped whole rather than
averaged over the worlds that happened to finish.
