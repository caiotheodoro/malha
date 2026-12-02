# The return, the trail and the readings on placeholder codes (D163)

Written by `scripts/fp_execution.py`; do not edit. A program ran every step below on placeholder codes in a temporary directory, each rater in a directory of its own. It holds no verdict, no guess and no result about any arm; nobody has judged anything.

- result: ok
- protocol hash: `52ea97fa4f2fb5335d71f76846adebb3bb55d18785554b2325b50aded1d76815`
- analysis plan: `7fef30ab5be06dba69ee3670ec994ebfe488e8e3688ef95112fc04b11c2be7c7` (`results/v22/fp_audit/execution/ANALYSIS_PLAN.json`)
- pattern of the placeholder codes: mixed (D137): each rater's code is a hash of a fixed string, the rater id and the item id (the pattern of D116)
- the packet check inside a return: supplied by the dry run as the digest the protocol manifest expects; no packet was built here (the packets with real scan images are D144's record)

## Stages

| | stage | |
|---|---|---|
| E01 | each placeholder rater works in a directory that holds no file of the other | ok |
| E02 | a return is one archive whose bytes depend on its files only (packed twice, the same hash) | ok |
| E03 | packing refuses a sheet the import would refuse (an unsigned attestation) | ok |
| E04 | both returns are accepted, and every file in place has the rater's bytes | ok |
| E05 | a second import of an accepted return is refused (I10) | ok |
| E06 | the intake check finds no error in the imported sheets | ok |
| E07 | after the lock the same return is refused (I10) | ok |
| E08 | the placeholder sheets disagree across the defensible boundary on some items and within it on others, so both kinds are exercised | ok |
| E09 | one disagreement across the boundary left open: `adjudicate` stops, `leave` does not, and both count it | ok |
| E10 | a disagreement within the boundary left open does not stop `adjudicate`; the ones across it, settled by the third person, are counted as such | ok |
| E11 | a resolution by a third person who is not the adjudicator the owner named is an error | ok |
| E12 | the reconciliation check of D082 finds no error in the worksheet | ok |
| E13 | the review closes, the trail is sealed against the closure, and the trail verifies | ok |
| E14 | the readings are refused before the closure and computed after it, for every cell of the key, under the committed plan | ok |
| E15 | the readings are refused once a file changed after the closure | ok |
| E16 | the repository's verdict, reconciliation and guess directories are as they were, and `verify` says not_started | ok |

## A return that must be refused

Each is tried against an empty destination. Refused means: under the check named, and nothing was put in place. Refused: 27 of 27.

| | the return | check | refused |
|---|---|---|---|
| X01 | a file that is not a tar archive | I01 | yes |
| X02 | a member whose path leaves the return | I01 | yes |
| X03 | a member that is a link | I01 | yes |
| X04 | the archive is not the one with the stated hash | I02 | yes |
| X05 | one more file in the return (the other rater's sheet) | I01 | yes |
| X06 | a file left out of the return | I01 | yes |
| X07 | a file changed after packing, the manifest as it was | I04 | yes |
| X08 | a return made under another protocol hash | I03 | yes |
| X09 | a return made under another issued pin | I03 | yes |
| X10 | the rater verified the other role's packet | I03 | yes |
| X11 | no verified packet, and the coordinator did not allow that | I03 | yes |
| X12 | a code that is not in the codebook | I06 | yes |
| X13 | one character added to an issued claim | I06 | yes |
| X14 | two rows exchanged | I06 | yes |
| X15 | an attestation that is not signed | I06 | yes |
| X16 | an attestation dated before the last verdict | I07 | yes |
| X17 | a judged item without an event in the session log | I08 | yes |
| X18 | a session event that says another view was shown | I08 | yes |
| X19 | a judged item without an origin guess | I09 | yes |
| X20 | an origin guess that is none of the three answers | I09 | yes |
| X21 | the second rater's return imported as the first rater's | I03 | yes |
| X22 | a return imported under another rater's id | I01 | yes |
| X23 | a return under an id that names a model | I05 | yes |
| X24 | a dry-run id, the destination taken to be the repository's | I05 | yes |
| X25 | the rater's sheet is already in place | I10 | yes |
| X26 | a lock that names the rater exists | I10 | yes |
| X27 | a closure that names the rater exists | I10 | yes |

## The trail of a review

- entries: 7; steps: IMPORT, IMPORT, S09, S10, S11, S12, S13
- every entry carries the dry-run label: yes

| | on a copy of the closed and sealed review | reported |
|---|---|---|
| T01 | a rater's sheet changed after the closure | yes |
| T02 | the last entry cut off the trail | yes |
| T03 | the trail rewritten whole with every hash recomputed | yes |
| T04 | the closure edited after the seal | yes |
| T05 | the anchor removed from a closed review | yes |
| T06 | the trail read as a real review's (another starting hash) | yes |
| T07 | a second seal is refused | yes |
| T08 | an entry appended after the seal | yes |

## The plan's readings on codes whose outcome is forced

| | codes | as expected |
|---|---|---|
| R01 | the second rater repeats the first: both bounds, the resolved and the second-rater reading equal the filed one | yes |
| R02 | the first says not defensible everywhere, the second defensible: the lower bound is the filed share (0), the upper is above it in every cell with a shared item, and the resolved and second-rater readings equal the upper | yes |
| R03 | every item `undecidable`: the filed share is 0 and the A1 reading is 1 in every cell, and one rater gives no bound, no resolved and no second reading | yes |
| R04 | hash codes for both: lower <= filed <= upper <= upper with A1 in every cell | yes |
| R05 | defensible in the first half of the sheet and not in the second: the position p is at its smallest possible value | yes |
| R06 | one code everywhere: no position p is given | yes |
| R07 | the same planted sheet: the first half reads 1 and the second 0 in every cell either half covers | yes |

## Limits

- The codes are functions of an item id. Nothing here is evidence about a claim.
- No packet was built: a return's statement that the rater verified a packet is the rater's, carried in the manifest. The import checks that the digest stated is the role's; it cannot check that the rater read only the packet.
- A return shows the files are the ones the rater packed. It does not show who filled them; that is the attestation.
- The trail and its anchor are tamper-evident only against a copy kept elsewhere (the commit that holds the anchor).
- The return, the trail, the adjudication count and the readings are not steps of the protocol of D116: no handout names them and the protocol hash is unchanged. Making them steps needs its own entry.
- The readings were run on one pattern of placeholder codes and on forced patterns. How they behave on a person's codes is not known.
