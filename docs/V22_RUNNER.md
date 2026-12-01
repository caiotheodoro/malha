# v2.2 runner — cloud-parallel, resume-safe

Four scripts, one row schema. This file contains no result; every number it
would need comes from the artifacts the scripts write.

| Script | Role |
|---|---|
| `scripts/run_v2_ablation.py` | one LANE: `generate`, `gate`, `scripted`, `api` |
| `scripts/run_v22_campaign.py` | plan / launch / audit many lanes (`plan`, `run`, `status`) |
| `scripts/merge_v22_shards.py` | shards → one deterministic, provenance-checked JSONL + manifest |
| `scripts/build_v22_tables.py` | merged JSONL → `analysis.json` + the six `v22_*.tex` it owns (D106) |

Tests: `tests/test_v22_runner.py` (no network, no key).

## The lane contract

A lane is `(pool, noise, arm, shard i/n)` and owns exactly one episodes file.

```bash
uv run python scripts/run_v2_ablation.py api \
  --pool-root results/v22/pool/confirmatory --pool-label v22 --seeds 601-660 --shard 0/4 \
  --noises noisy_scan --family glm-flash --variants agent_v2_vlm_book4 \
  --episodes 1 --all-noises --expect-gen-version 2.2 --expect-ocr-backend tesseract \
  --out results/v22/shards/v22/noisy_scan/agent_v2_vlm_book4+glm-flash/shard-00-of-04.jsonl
```

| Guarantee | Mechanism |
|---|---|
| Explicit pool root | `--pool-root` (worlds at `<pool-root>/<noise>/seed<N>/`); `--pool-label` is written to every row |
| Explicit output | `--out` with a directory component is used as-is; a bare name keeps the legacy `<root>/<name>` meaning |
| No collisions | `--shard i/n` partitions **worlds** by position in the sorted seed list; `<out>.lock` is a non-blocking process-lifetime `flock` — a second runner on the same file exits 3; each row is a single `write()` on an `O_APPEND` fd under `flock` |
| Resume | completed `(arm, noise, seed, episode)` cells are skipped on rerun |
| Errors retriable | a failed cell is written as a row with `error` + `error_kind`; error rows are never "done"; `--passes N` retries inside one invocation |
| Crash safety | a torn final line is newline-terminated on the next start and skipped by every reader; `generate` emits to a temp dir and renames |
| Quota | `--quota-breaker N` consecutive 429 rows stop the lane with exit 75, leaving remaining cells unwritten (pending) |
| Fail closed | `--expect-gen-version`, `--expect-ocr-backend` (non-clean worlds; read from `docs/ocr/*.json`, the cache the agent sees), `scan_noise == noise`, missing world, incomplete VLM-OCR cache → error row, no scoring, no API call |
| Deterministic order | jobs are built noise → seed → variant → episode; scripted rows are written in that order (also with `--workers`); API rows are ordered by the merge |

Exit codes: `0` clean, `1` oracle gate failed, `2` usage, `3` lane locked,
`4` error rows remain, `75` quota breaker.

`error_kind`: `world_missing`, `provenance_mismatch`, `ocr_cache_incomplete`,
`interface_missing`, `arm_failed`, `quota`, `transient`, `fatal`.

Legacy invocations (`scripted`, `api --family … --out episodes_v21.jsonl`) keep
their paths and the historical scripted row shape; they gain the lock, the
tail repair and the breaker.

## Row schema (extended lanes)

Legacy fields are unchanged: `arm, noise, seed, episode, world_id, findings,
defects, receita_bruta, gen_version, scan_noise, ocr_backend, n_tool_calls,
n_rejected, neutral_loss, tp, fp, fn` (+ `wall_s, prompt_tokens,
completion_tokens` on API rows).

Added provenance:

| Field | Meaning |
|---|---|
| `pool` | lane's `--pool-label`; part of the merge key |
| `world_signature`, `n_scans` | from `world.json` |
| `ocr_backend_observed` | sorted `backend_name` values in the agent-visible `docs/ocr/` cache (the manifest's `ocr_backend` is the *requested* backend) |
| `runner_version` | `RUNNER_VERSION` in the runner |
| `arm_kind` | `scripted` / `api` |
| `variant`, `family`, `model`, `api_base_url` | arm decomposition; `model` from `malha.model.api.ARMS` |
| `prepass`, `enforce_ledger`, `vision` | what the variant spec asked of env and driver |
| `n_requests`, `response_models` | driver telemetry (`response_models` stays `null` until the driver reports it) |
| `cost_usd`, `price_usd_per_1m` | measured tokens × `scripts/build_v2_tables.py::TOKEN_PRICES` (imported); `null` when the family has no price |
| `attempts`, `ts_utc` | per-cell retry count and completion time (API rows) |
| `ocr_cache` | VLM-OCR cache directory used by a `*_vlm` scripted arm |

Volatile run provenance (git commit, dirty flag, argv-level config, start time)
goes to the sidecar `<out>.runs.jsonl`, one record per invocation, so scripted
rows stay byte-deterministic.

## Hybrid arm `agent_v2_vlm_book4+glm-flash`

`VARIANT_SPECS` in the runner maps each agent variant to
`{env, prepass, enforce_ledger, vision}`. The hybrid is
`{v2, ocr_rules_book4, True, True}` — the pre-pass registered in
`PRE-REGISTRATION-V3.md` §3; `--prepass malha_rules_book4` overrides the rule
set, is recorded per row, and makes the row exploratory. `AuditoriaEnvV2`
accepts `prepass=` since the `prereg-v3` commit, and `make_arm_v2` gives the
hybrid `SYSTEM_V2_BOOK4`.

The runner never runs an arm with a weaker pre-pass than its name claims. For
any `prepass` other than `malha_rules` it requires one of:

1. `--env-factory module:function` — `factory(world_dir, arm_name, spec) -> env`;
2. `AuditoriaEnvV2(world_dir, arm=…, enforce_ledger=…, prepass="<rule set>")`;
3. `AuditoriaEnvV2` choosing the pre-pass from `arm` on its own.

In every case the env must expose `env.prepass == "<rule set>"`. Otherwise the
cell becomes an `interface_missing` error row **before any API call**, and is
retried on the next run once the interface exists. `--arm-factory
module:function` (`factory(arm_name, spec) -> driver` with `.run(env, traj)`)
is the matching hook for a driver with a different system prompt or model.
A hook path may be a `.py` file: `--env-factory path/to/hooks.py:make_env`.

## Campaign

```bash
uv run python scripts/run_v22_campaign.py plan            # lanes, cells, argv
uv run python scripts/run_v22_campaign.py run --kind scripted --max-parallel 4
uv run python scripts/run_v22_campaign.py run --only 'v22/noisy_scan/agent_v2_fixed' --max-parallel 4
uv run python scripts/run_v22_campaign.py status          # writes <root>/campaign_status.json
```

Layout under the campaign root (`results/v22` by default):

```
shards/<pool>/<noise>/<arm>/shard-<ii>-of-<nn>.jsonl   (+ .lock, .runs.jsonl)
shards/<pool>/<noise>/<arm>/traj/shard-<ii>-of-<nn>/   trajectories
logs/<pool>/<noise>/<arm>/shard-<ii>-of-<nn>.log
campaign_status.json
```

`DEFAULT_CAMPAIGN` (in the script) is configuration: pools `v22`
(`results/v22/pool/confirmatory`, seeds 601–660), `v22_subtle`
(`results/v22/pool/subtle`, 701–730), `legacy_v2` (`results/v2/pool`, 501–530), the scripted
floors, and the three `glm-flash` agent variants including the hybrid. Change
it with `--config file.json` or `--set pools.v22.pool_root=/path`. Lanes marked
`optional` (arms owned by the floors lane) do not block `complete`.

`run` relaunches only incomplete lanes; a lane exiting 75 is requeued after
`--quota-backoff`, one exiting 4 after `--error-backoff`, up to
`--lane-retries`. Lanes whose only errors are `interface_missing`,
`world_missing`, `provenance_mismatch` or `ocr_cache_incomplete` are not
requeued — waiting does not heal them.

To finish complete cells first, launch arms one at a time with `--only`.

## Merge

```bash
uv run python scripts/merge_v22_shards.py --shards results/v22/shards \
  --out results/v22/episodes_v22.jsonl --expect-campaign \
  --expect-gen-version v22=2.2 --expect-gen-version v22_subtle=2.2 --strict
```

Key `(pool, arm, noise, seed, episode)`. Success beats error; among several
successes the first in (sorted path, line) order is kept, the rest counted, and
any that differ in findings/defects/receita are listed as `conflicts`. Rows
failing a provenance check (missing fields, `scan_noise != noise`, wrong
`gen_version`, API row with `n_requests == 0`) are excluded and listed. Mixed
`gen_version` in a pool, differing world signatures for one world, and more
than one model string in a cell are reported. Output is sorted by
`(pool, noise, arm, seed, episode)` with sorted keys: same inputs → same bytes.
`<out>.manifest.json` records input sha256s, per-cell counts, unresolved
errors, and missing cells against the campaign. `--strict` exits 1 unless all
of those are empty.

## Analysis

```bash
uv run python scripts/build_v22_tables.py \
  --episodes results/v22/episodes_v22.jsonl \
  --episodes results/v2/episodes_scripted.jsonl --episodes results/v2/episodes_v21.jsonl \
  --default-pool legacy_v2 --expect-campaign [--contrasts-json FILE] \
  [--primary-scorer-mode strict] [--paper-tables-dir paper/tables]
```

Scoring is imported from `scripts/build_v2_tables.py` (`_score_row`,
`world_means`, `paired_bootstrap`, `TOKEN_PRICES`), so a v2.2 point estimate and
percentile interval are what the v2 builder would produce for the same rows.

`results/v22/analysis.json` → `pools.<pool>`:

| Key | Content |
|---|---|
| `provenance` | row counts by `gen_version`, `scan_noise`, `ocr_backend(_observed)`, `model`, `prepass`; worlds per scan-class stratum and per scan class |
| `cells` | per `arm|noise`: worlds, episodes, k min/max, `complete`, `missing_seeds` |
| `grid` | 3 profiles × 2 rework rates; the primary cell adds a world-bootstrap CI |
| `scorer_mode_grid_neutral_r250`, `strict_grid_neutral_r250`, `citation_cap_grid_neutral_r250` | permissive / strict / strict+cap3 / strict+cap1 |
| `contrasts`, `scan_slice_contrasts` | per contrast: `status`, point, percentile CI, BCa CI, stratified CI, leave-one-world-out range, non-zero-Δ worlds, top-3 share, sign test, permutation p, Holm p |
| `contrasts_by_scorer_mode`, `sensitivity_contrasts` | point + percentile CI under each scorer mode / each profile × rework |
| `per_class_recall` | hit/total with exact binomial interval |
| `loss_decomposition` | FP vs FN loss, FP and tool calls per episode |
| `added_over` | defects an arm adds / loses against a comparator, by class, and FP counts |
| `api_costs` | tokens, requests, total, per usage row, per world |

Rules built in:

- Pools are never mixed; every statistic lives in one `(pool, noise)` cell.
- The paired unit is the world.
- A contrast has `status: ok` only if both arms cover every expected world.
  Otherwise it is `incomplete` with no interval (`--allow-incomplete` reports
  it as `incomplete_reported`, for monitoring). Arms with no rows give `not_run`.
- Expected worlds come from `--expect-campaign` / `--expect-seeds pool=601-660`.
  Without either, the union of observed seeds is used and
  `provenance.expected_worlds_source` says so.
- The built-in contrast list is marked `registered: false`. A
  `--contrasts-json` (`{"contrasts": [{"a","b","label","registered","hypothesis"}],
  "added_over": [[arm, comparator]]}`) derived from the frozen registration is
  the only way a contrast is labelled registered.
- Sign convention: `A_minus_B = EL(A) − EL(B)`, positive = B better.

Tables go to `<out-dir>/tables/` and, only with `--paper-tables-dir`, to the
paper: `v22_primary_grid`, `v22_scan_noise`, `v22_sensitivity`,
`v22_strict_citation`, `v22_subtle`, `v22_legacy_new_arms` (the tuple `TABLES`
in the script). Each is a single `tabular` whose first line names this script
and the analysis file; unrun arms and pools are written as "not run" rows. Not
produced here: `v22_design`, `v22_scan_inventory`, `v22_verdicts` and the two
figures in `paper/V22_HOOKS.md`.

One writer per table file (`docs/DECISIONS.md` D106). `v22_contrasts`,
`v22_api_costs` and `v22_frontier` are written by `scripts/build_v22_paper.py`
and by nothing else. This script used to write its own, different version of
each under the same name, so the file on disk depended on which script ran
last. It still has those versions, built from `analysis.json` alone, for
watching a run before the registered analysis, the transcription usage report
and the frontier lane exist: `--draft-tables` writes them to
`<out-dir>/tables/draft/`, never under the paper builder's names and never to
`--paper-tables-dir`. `scripts/rebuild_v22.sh` does not pass the flag and no
draft is committed. `make writers-audit` runs each rebuild step alone in a
scratch copy and records, in `results/v22/WRITERS.json`, which step writes
which file and whether any file is left short of the committed one in between;
`tests/test_v22_table_writers.py` holds the split.

## As integrated (D054–D057)

The measured run did not use the single-root layout above. Lanes wrote to
`results/v22/{floor_shards,vlm_ocr_shards,glm_agent_shards,frontier_shards}` and
`scripts/rebuild_v22.sh` is the one entry point: `integrate_v22.py merge` →
`build_v22_contrasts.py` → `build_v22_tables.py` → `build_v22_registered.py`
(registered readings, guards, completeness, Holm) → `build_v22_posthoc.py` →
`build_v22_paper.py` (`v22_design`, `v22_scan_inventory`, `v22_verdicts`, the post
hoc tables, figures) → `build_v22_posthoc_digest.py` (the one writer of
`SUMMARY.md` since D110: the registered part comes from `build_v22_paper.py`
as text, the D072 section follows it) → `paper/build_v22_prose.py`. Tests:
`tests/test_v22_analysis_scripts.py`, `tests/test_writer_atomicity.py`.

Since D057 the merge step also (a) lists every cell whose successful episode
follows an error row that is not a provider error
(`results/v22/merged/INTEGRATION_CHECKS.json`, `retried_after_non_provider_error`),
which `build_v22_registered.py` turns into a with/without reading per affected
hypothesis, and (b) takes the scan list of each transcript cell from the pool
worlds when they are on disk and from the committed
`results/v22/merged/SCAN_INVENTORY.json` otherwise. Worlds on disk that disagree
with the inventory, or a cell with neither, stop the merge.

## Not covered

- The env-side book4 pre-pass and the hybrid's system prompt (other lanes).
- `response.model` capture in `malha.model.api` (field is plumbed, value absent).
- VLM-OCR transcription itself; this runner only consumes a cache via
  `--ocr-cache-root` and does not attach transcription tokens to floor rows.
- Chronology gates (tag before worlds/rows) — `<out>.runs.jsonl` carries the
  commit and timestamps a verifier needs, but nothing here enforces them.
