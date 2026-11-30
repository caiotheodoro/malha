# Generator realism: what the 2.2 texture invites, and what v3 should change

Status: post hoc, exploratory, a proposal (docs/DECISIONS.md D059-GR). Nothing
under `src/` changed; generator 2.2 and every registered number stand as they
are. All figures are in the generated report
[`results/v22/realism/GENERATOR_REALISM.md`](../results/v22/realism/GENERATOR_REALISM.md)
(machine-readable: `GENERATOR_REALISM.json`); this page carries none.

    uv run python scripts/audit_generator_realism.py          # rebuild
    uv run python scripts/audit_generator_realism.py --check  # artifact is current

## Why

D058 left the agent's false positives unaudited. Reading them shows that many
do not point at noise: they point at features every 2.2 world has, defect or
not, which a careful auditor would also question. An environment that prices a
false positive should not manufacture the bait. Five mechanisms were found by
reading `src/malha/forge/economy.py` and `defects.py` and are measured by the
audit script, not asserted:

| | mechanism in generator 2.2 | where | finding classes it can provoke |
|---|---|---|---|
| T1 | A credited purchase debits stock/expense at the document value *and* debits the recoverable credits, so the supplier payable is document value + credits. Every credited document disagrees with its own ledger line. | `economy.simulate`, purchase and service branches | `nfe_value_mismatch`, `scan_value_alteration`, `unbalanced_entry` |
| T2 | Item descriptions are drawn independently of the tax treatment: the same wording is booked with and without credit in one world, service wording appears on goods NF-e, and the NCM is random per item. | `economy._items`, `creditable` draw | `pis_cofins_ineligible_credit`, `scan_ineligible_credit_desc` |
| T3 | Travel receipts (lodging, air fare, meals) are issued by the same participants that sell resin and bolts. | `economy.simulate`, travel branch | `scan_personal_expense` |
| T4 | Settlements of late-year documents are dated in the following year and still written into this year's ECD; lançamento numbers do not follow dates. | `economy.simulate`, payment dates and numbering | `cutoff_violation` |
| T5 | `unrecorded_nfe` deletes lançamentos and leaves their numbers vacant. The gap is real, the engine reports it, and the truth file labels only the missing document — so a correct `sequence_gap` finding is priced as a false positive, for the rules floor too. | `defects._inj_unrecorded_nfe` | `sequence_gap` |

T5 is the same family as the D025 fix (one injected defect, more findings than
labels) and is the only one that also costs the deterministic floors.

## What the audit measures

1. The pool worlds are regenerated from the committed designs and must equal
   the episode rows, or the script stops.
2. Every false positive of every arm, counted as the scorer counts it, is
   tested against the five mechanisms, in two tiers: *consistent* (right class,
   cites a texture-bearing artifact no defect touched) and *quoted* (its own
   text repeats the generator-derived evidence). The base rate of each
   mechanism is printed beside the counts, because where nearly every document
   carries the mechanism the first tier is weak evidence.
3. The texture is measured on defect-free worlds for 2.2 and for the overlay.
4. The frozen engine, oracle and deterministic floors are run on overlay
   worlds: silent on defect-free worlds, oracle agreement per class.

## The proposed corrections

`scripts/v3_realism_overlay.py` holds them as pure functions over the economy
stream, outside `src/`, with its own RNG stream so 2.2's draws are untouched:

| | correction | answers |
|---|---|---|
| C1 `net_of_credit` | book the purchase net of recoverable credits; payable = document value | T1 |
| C2 `coherent_descr` | description decides treatment; no service wording on goods NF-e; one NCM heading per description | T2 |
| C3 `travel_issuers` | hospitality and transport participants issue travel receipts | T3 |
| C4 `period_bound` | post-period settlements stay open; number lançamentos in date order | T4 |
| C5 `renumber_world` | close the numbering after an injector removes lançamentos | T5 |

Alternative to C5 worth registering instead: keep the gap (a deleted entry
does leave one in real books) and label it, as a second anchor of the
`unrecorded_nfe` defect or as a credited redundant finding. That is a
taxonomy/scorer change, which is frozen; C5 is the version that needs neither.

## What must happen before any of this is a generator

- A new registration and a new `GEN_VERSION`; C1–C5 move into `src/malha/forge`
  under a dated decision, with new pools. 2.2 pools are not regenerated.
- A fiscal reviewer for C2: which descriptions count as inputs under Leis
  10.637/2002 and 10.833/2003 is a judgment, and the NCM headings in the
  overlay are unchecked. The diagnostic measures consistency, not correctness.
- C1 changes which amounts appear in the ledger. The subtle-profile oracle and
  the scan floors pass on the overlay in the audit's gate, but only on the
  seeds listed there.
- The claim that matters — agents raise fewer false positives on corrected
  worlds — is untested. It needs agent runs on a registered v3 pool, with the
  attribution rule of this audit fixed beforehand rather than chosen after.
- Not addressed, and reported by the audit so they stay visible: document
  dates ignore weekends and never fall after the 28th; document values are not
  checked against any reference distribution beyond a first-digit comparison.
