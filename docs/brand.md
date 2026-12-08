# Brand

The README's mark, hero and results figure. One script writes all six SVGs in `docs/assets/` and
none is edited by hand.

## Palette

| role | light file | dark file | used for |
|---|---|---|---|
| ink | `#111111` | `#fffff5` | the net, the agent's line, labels |
| accent, green | `#2e8b1e` | `#6fd35a` | the caught knot, the strongest floor's line |
| muted | `#666660` | `#9a9a90` | loose rings, the weaker floors, axis and gridlines |

The files carry no ground. They are drawn for `#ffffff` and `#0d1117`, where the two greens
measure 4.35:1 and 10.04:1. One accent only. No gradients, shadows or filters.

## The mark

*Malha* is a net, and *malha fina* is the fine one the Receita Federal runs filings through. The
primitive is that net: two families of parallel diagonals, at +34 and -34 degrees, drawn as
filled strips 3.2 units wide. Both families sit at positions 0, 24, 40 and 50, so the gaps
shrink from 24 to 16 to 10 and the mesh tightens toward the right corner. The outer lines close
the net into a rhombus. One green knot, radius 6.5, sits where the third line of one family
crosses the second of the other, off the centre. No letters. In one colour, the knot is ink.

## The hero and the figure

The hero is the same net drawn 880 by 290: eleven lines per family, each gap 0.8 of the one
before. Three muted rings sit loose in cells wider than a ring. Three green knots sit on
crossings where the opening is narrower than a knot. A drawing: no data and no words.

The figure is a plain line chart of `results/v2/analysis.json`, grid `neutral_r250`, set in a
system font stack: the three deterministic floors the README names and the `agent_*` arm with
the lowest loss over the three scan regimes. Positions, ticks and the world count are read from
the file. The accent goes to `ocr_rules_book4`, the finest mesh.

## Regenerate

`python scripts/make_readme_figure.py`, standard library only. It also prints the README's result
table. Run it after `scripts/build_v2_tables.py` rewrites the analysis file, then commit the SVGs.
