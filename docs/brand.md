# Brand

The README's mark, hero and results figure. `python scripts/make_readme_figure.py`, standard
library only, writes all six SVGs in `docs/assets/` and prints the README's result table. None is
edited by hand. Run it after `scripts/build_v2_tables.py` rewrites the analysis file.

## Palette

| role | light file | dark file | used for |
|---|---|---|---|
| ink | `#111111` | `#fffff5` | the mark's net, the fines, the agent's line, key labels |
| accent, green | `#2e8b1e` | `#6fd35a` | the caught knot, the strongest floor's line |
| muted | `#666660` | `#9a9a90` | secondary labels, axis numbers, the figure's note |
| mid | `#b9b8ab` | `#4d5662` | the hero's mesh, defects before the audit, the weaker floors |
| mass, second step | `#d9d8cb` | `#2f3742` | gridlines |

No ground is drawn: the files sit on `#ffffff` and `#0d1117`, where the greens measure 4.35:1 and
10.04:1. One accent, no gradients, shadows or filters. Strokes are a tenth thinner in dark files.

## The mark

*Malha* is a net, and *malha fina* is the fine one the Receita Federal runs filings through. The
primitive is that net: two families of parallel diagonals, at +34 and -34 degrees, drawn as
filled strips 3.2 units wide. Both families sit at positions 0, 24, 40 and 50, so the gaps
shrink from 24 to 16 to 10 and the mesh tightens toward the right corner. The outer lines close
the net into a rhombus. One green knot, radius 6.5, sits where the third line of one family
crosses the second of the other, off the centre. No letters. In one colour, the knot is ink.

## The hero and the figure

The hero, 880 by 288, is three rows on one left edge: defects, audit, fines. The audit is the
mark's net as a band between two cords, lines 2 units wide in the mid tone, its mesh doubling
twice: openings 48, 24, 12. Of seven defects, six are narrower than the opening under them and
land as fines, in ink at the same size. One, 22 across, sits on a crossing of the finest mesh:
the only green. The words are Satoshi Medium at 26, outlined in the script. A drawing, not data.

The figure is a line chart of `results/v2/analysis.json`, grid `neutral_r250`, in a system font
stack: the three floors the README names and the `agent_*` arm with the lowest loss over the three
scan regimes. Positions, ticks and the world count are read from the file. The agent's line is
ink, `ocr_rules_book4`, the finest mesh, takes the accent, and the weaker floors are mid.
