# malha — orientation for agents

**A SPED-native RLVR environment for accounting agents.** Generate a synthetic
Brazilian company's complete fiscal year — docs, journal, ECD, EFD-Contrib —
inject known defects, and price what an agent's audit is worth in statutory
fines (Lei 8.218/1991, art. 12). `auditoria` is the lead task mode.

`README.md` is the argument. `CONTRACTS.md` is the frozen contract — schemas,
taxonomy, fine table, splits, ownership. `PRE-REGISTRATION.md` is tagged
`prereg-v1` and fixes the hypotheses; frozen text is never edited.

## Verify in 60 seconds (no GPU, no API key)

```bash
uv sync --extra dev && uv run pytest
uv run malha generate --seed 42 --out /tmp/w42
uv run malha verify /tmp/w42
uv run malha eval --arm file_as_is --world /tmp/w42
uv run malha eval --arm flag_everything --world /tmp/w42
uv run malha eval --arm malha_rules --world /tmp/w42
```

`make validate` = lint + tests + privacy gate. It is the exit condition.

## Rules that bite

1. **Read CONTRACTS before writing.** Ownership boundaries are per-directory;
   cross them only via the shared schemas.
2. **Frozen text is never edited.** Post-freeze changes are dated DECISIONS
   entries with a reversal clause.
3. **No transcribed numbers.** A number in a doc comes from a committed
   artifact. Never quote a single-run margin without the across-seed spread.
4. **Report the floor.** `malha_rules` and `flag_everything` are arms, not
   footnotes. The unflattering number stays in the README.
5. **The oracle recomputes from artifacts.** It never reads
   `truth/defects.json`. 100% agreement on the pilot gate or the run doesn't
   exist.
6. **Determinism.** `--seed` everywhere; same seed → byte-identical output.
   `tests/test_determinism.py` enforces it.
7. **No model scores anything.** Verifier layers are programs. Model output is
   evidence, never verdict.
8. **Money is Decimal, cents-exact, comma decimals** in rendered SPED files.
9. **Synthetic identity.** Generated CNPJs pass check-digit validation and are
   verifiably unassigned. Never emit a real one.
10. **Check `git ls-files`, not `ls`.** Finished-on-disk ≠ committed.

## Where things are

| Question | File |
|---|---|
| What the env generates | `src/malha/forge/` |
| How defects inject | `src/malha/forge/defects.py` + `taxonomy.json` |
| What the verifier checks — and does not | `src/malha/engine/` + `docs/COVERAGE.md` |
| The fine table and loss profiles | `CONTRACTS.md` + `src/malha/eval/loss.py` |
| The hypotheses and decision rules | `PRE-REGISTRATION.md` |
| Prior art — what we are and are not | `docs/SURVEY.md`, `docs/LINEAGE.md` |
| Compute topology + open questions | `docs/HANDOFF.md` |

## The standing question

Does an agent beat the deterministic `malha_rules` engine on the
`agent_judgment` defect classes, priced? The pre-registration writes both
branches before the race. A negative capability result is a publishable
result here.
