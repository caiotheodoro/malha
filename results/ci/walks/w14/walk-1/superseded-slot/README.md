# The slot of wave 14 as walk 1 closed it

Byte copies of the five slot files as committed at `bed9eee6739e` (walk 1 of
`results/ci/walks/w14.jsonl`, row 4, `receipts_closed`). The three receipts
were run on `ad45ff7fb607` and are green there. The suite at the head walk 1
closed, `bed9eee6739e`, was red on one test (`docs/DECISIONS.md` D211), the
source changed, and walk 2 runs its own receipts on its own pushed head.

These files are about the contents of walk 1 and of no later commit. They are
kept because step `slot` of the order refuses to overwrite a slot file that
has no byte copy in an archive directory. Nothing reads them as a receipt of
wave 14's final head.
