# REPRODUCTION

Every number in this repo traces to a command here. No GPU, no API key needed
for the deterministic path.

## Cold path

```bash
git clone <repo> && cd malha
uv sync --extra dev
uv run pytest                                # gate: lint-level green, ~seconds
python3 scripts/extract_spec.py              # regenerate spec tables (stdlib only)
uv run malha generate --seed 42 --out results/generated/seed42
uv run malha verify results/generated/seed42
uv run malha eval --arm file_as_is    --world results/generated/seed42
uv run malha eval --arm flag_everything --world results/generated/seed42
uv run malha eval --arm malha_rules   --world results/generated/seed42
```

Determinism check (the property, not a promise):

```bash
uv run malha generate --seed 42 --out /tmp/w_a
uv run malha generate --seed 42 --out /tmp/w_b
diff -r /tmp/w_a /tmp/w_b    # must be identical
```

## What reproduces what

| Artifact | Command | Gate |
|---|---|---|
| spec tables | `python3 scripts/extract_spec.py` | extraction exit 0, coverage lists complete |
| clean world | `malha generate --seed N` | `malha verify` → zero L1/L2/L3 findings |
| defective world | `malha generate --seed N --defects <ids>` | oracle agreement = 1.0 |
| floors table | `malha eval --arm <arm> --pool <pool>` | `results/floors.json` |

## Non-deterministic paths (declared)

- API arms (`deepseek`, `gemini-2.5-*`): provider-side sampling; k=3 per
  world, median reported; trajectories committed.
- Tinker runs: job IDs + sampling params logged in `results/runs/`; the
  renderer config is committed in `src/malha/model/`.

## Version pins

- `GEN_VERSION` in `src/malha/forge/__init__.py` — cite it with any number.
- Spec tables carry `source_sha256`; `make spec` re-derives and diffs.
