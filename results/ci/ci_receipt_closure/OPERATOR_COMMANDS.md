# Exact CI-receipt closure operator commands (design; integration executes)

# These commands belong inside the wave-17 fixed point, not on a worker or
# integration branch as a shortcut. This worker lane ran none of the heavyweight or
# mutating commands and installed no receipt.

# 1. Reconcile into the exact closure branch and walk without push permission.
git fetch origin refs/heads/hillclimb/w17-integrated-malha:refs/remotes/origin/hillclimb/w17-integrated-malha
git switch hillclimb/w17-integrated-malha
git status --porcelain --untracked-files=all   # must be empty before the walk
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# 2. Push only at the fixed point's own `pushed` and `entry_pushed` blocks.
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha   # only at the `pushed` block
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha   # only at the `entry_pushed` block

# 3. At the exact clean pushed-head entry, write the local receipt once. Heavyweight;
#    integration runs it, this worker lane did not.
make fresh-receipt CI_TIER=full

# 4. Fetch the two hosted receipts under the exact closure binding. This is transactional:
#    wrong head, mixed runs, wrong job/artifact names, digest mismatch, red/pending jobs,
#    or a wrong receipt commit/tier/content hash writes nothing.
make ci-fetch CI_BRANCH=hillclimb/w17-integrated-malha
make ci-receipt-check-all

# 5. Let the fixed point, not a person, render and atomically commit the closing pieces.
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# 6. Only after the atomic receipt commit and release-close, validate/export the exact tail;
#    push it only when green, then observe hosted CI and verify the fixed point.
make final-head-tests-run
make final-head-export OUT=/tmp/w17-final-head-rows.json
make final-head-carry-out BUNDLE=/tmp/w17-final-head-rows.json
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha   # only after the exact-head row is green
make final-head-tests-observe
make closure-verify CLOSURE_WAVE=w17
make closure-fixedpoint-check CLOSURE_WAVE=w17
