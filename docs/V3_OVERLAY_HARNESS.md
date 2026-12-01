# v3 overlay against agent false positives: the harness

Status: post hoc, exploratory (docs/DECISIONS.md D078). This page carries no
result. Numbers are in the generated files under `results/v3_overlay/`:
`POOL_MANIFEST.json` (worlds, gate, floors), `PLAN.md` (budget),
`REPORT.md` and `ANALYSIS.json` (whatever was measured, or that nothing was).

## The question

[`V3_GENERATOR_REALISM.md`](V3_GENERATOR_REALISM.md) (D068) found five
features of every 2.2 world that invite findings a careful auditor would also
raise, and proposed corrections as an overlay outside `src/`. It measured the
texture and the deterministic stack. It did not run an agent. This harness is
the instrument for that: same seed, same defect list, two worlds, one agent
arm, false positives compared within the pair.

## Steps

    uv run python scripts/v3_overlay_harness.py design            # seeds 801-860, registered defect lists
    uv run python scripts/v3_overlay_harness.py generate          # both conditions, gate, floors, manifest
    uv run python scripts/v3_overlay_harness.py generate --check --sample 4
    uv run python scripts/v3_overlay_harness.py protocol          # commit this before any run
    uv run python scripts/v3_overlay_harness.py plan              # reference usage, cost, guard
    uv run python scripts/v3_overlay_harness.py run --max-usd N --dry-run
    uv run python scripts/v3_overlay_harness.py run --max-usd N   # needs OPENCODE_API_KEY
    uv run python scripts/v3_overlay_harness.py status
    uv run python scripts/v3_overlay_harness.py analyze

`make overlay-check` runs every `--check` (design, protocol, plan, analysis,
and a sampled rebuild of the pool). Worlds live under `results/generated/`
and are not committed; their hashes are.

## What makes the comparison fair

| | |
|---|---|
| Same economy | Both worlds of a pair come from one seed. The overlay draws from its own RNG stream, so the 2.2 draws are the same in both. |
| Same defects | One defect list per seed, the registered confirmatory design re-keyed onto unused seeds. |
| Same gate | Both worlds go through the frozen oracle. A pair is eligible only if both recover every injected defect; ineligible pairs are listed, not replaced. |
| Same time | `run` launches both conditions of a block of seeds together, so a provider change between blocks hits both. |
| Same runner | `scripts/run_v2_ablation.py api`, unchanged: prompt, tools, budget, scorer and row schema are those of the arm. |
| Not mistaken for 2.2 | Overlay worlds carry their own `gen_version`; each lane passes `--expect-gen-version` and the other condition's worlds are refused. |
| Rules first | `PROTOCOL.json` is committed before the first row; `run` checks that. |

## Guarantees of `run`

| | |
|---|---|
| No credential, budget, pool or committed protocol | exit 2, nothing written |
| Budget | `--max-usd` / `--max-tokens` cap everything the two shard files have ever recorded, so a resumed run counts earlier spend; a block is admitted only if it fits at the reference maximum |
| Resume | a seed with a scored row in a condition is never rerun there; only the missing condition of a half-finished pair is launched |
| Errors | an error row leaves the pair incomplete and is retried by rerunning; a non-provider error stops the run at that block |
| Provider window | exit 75 from either lane stops the run; nothing loops |
| No fabricated row | every row is written by the runner; `analyze` reads the shard files and reports `not_evaluated` below the protocol's minimum |

Exit codes: `0` done, `1` a `--check` is stale, `2` usage/refused, `3` lane
locked, `4` error rows remain, `5` budget, `75` provider usage window.

## One correction to D068's C5

`v3_realism_overlay.renumber_world` renumbers every lançamento 1..N. That is
right when `unrecorded_nfe` is the only defect in the world, which is the
only case D068 exercised. With a `sequence_gap` in the same world it closes
the injected gap too, and any defect labelled by a lançamento number keeps
the old number. The harness uses `close_collateral_gaps` instead: it closes
exactly the numbers `unrecorded_nfe` vacated and shifts every label by the
same amount.

## Limits

- One model family, one noise level, one episode per world. The agent's own
  run-to-run variance is inside every pair difference.
- The split of false positives into texture-linked and other classes is by
  the class a finding claims. No finding text is read.
- The overlay is a proposal. Its description/treatment vocabulary has had no
  fiscal review, and it leaves weekend dating, the day-28 ceiling and the
  value distribution as generator 2.2 has them.
- A pilot result here does not change, support or weaken any registered
  hypothesis.

## Second episode (D088)

The first limit above was the one a reader would press: with one episode per
world, a pair difference holds the generator's effect and the agent's own
variance together, and no same-world comparison existed. `scripts/v3_overlay_replicate.py`
adds episode 1 on the same worlds and cell. Post hoc and exploratory like the
rest, and decided after the episode-0 result was known.

1. `protocol` writes `results/v3_overlay/replicate/PROTOCOL.json`. It names
   the D078 protocol by hash and fixes four readings before any episode-1
   row: the D078 statistic on episode 1 alone (replication), episode 1 minus
   episode 0 on the same world inside each condition (retest), the D078
   statistic on the per-world mean of both episodes (pooled), and the change
   of the pair difference between episodes (stability).
2. `plan` sizes the run from the rows D078 measured on these same worlds.
3. `seed` copies the two D078 shard files, byte for byte, to
   `results/v3_overlay/replicate/shards/`. The unchanged runner is then asked
   for two episodes; its resume key includes the episode, so it appends only
   episode 1. The D078 files are never written. `run`, `status`, `analyze`
   and a test each verify that the replicate shards still begin with the
   D078 bytes, and `run` refuses if any eligible seed lacks a scored
   episode-0 row there (the runner would otherwise rerun episode 0).
4. `run` is D078's launcher (budget cap, probe, pool drift check, paired
   blocks, journal, exit codes) pointed at episode 1. The cap counts the
   copied rows too. Its journal is `results/v3_overlay/replicate/run_journal.jsonl`.
5. `analyze` writes `results/v3_overlay/replicate/ANALYSIS.json` and
   `REPORT.md`. The numbers are there, not here.

`make overlay-replicate-check` verifies protocol, plan, prefix and analysis.

What the second episode does not fix: one model family, one noise level; and
episode 1 ran in a later session than episode 0, so the retest reading mixes
agent variance with any provider change between sessions. Conditions are
paired in time only inside an episode.
