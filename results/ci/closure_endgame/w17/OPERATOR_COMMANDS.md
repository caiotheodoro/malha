# Wave-17 endgame operator commands (design; integration executes)

# 1. Disclose the red first pushed-head run once. This needs GITHUB_TOKEN and the network.
make run-attempts RUN_ATTEMPTS_WAVE=w17
git add results/ci/run_attempts/w17
git commit -m 'results/ci: store every attempt of the red wave-17 pushed-head run' -- results/ci/run_attempts/w17
make run-attempts-check

# 2. Finish every source repair and inspect the exact checkout.
git fetch origin refs/heads/hillclimb/w17-integrated-malha:refs/remotes/origin/hillclimb/w17-integrated-malha
git switch hillclimb/w17-integrated-malha
git status --porcelain --untracked-files=all   # must be empty before the walk

# 3. Walk the fixed point WITHOUT --push. The two push blocks are deliberate review points.
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# 4. When it blocks at `pushed`, inspect HEAD and push exactly this ref once; then rerun the same command.
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# 5. When it blocks at `entry_pushed`, inspect the entry commit and push exactly this ref once; then rerun.
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# 6. When `tail_pushed` is the only open step, validate the exact candidate before pushing it.
make final-head-tests-run
make final-head-export OUT=/tmp/w17-final-head-rows.json

# If the exact-head run is red, STOP here. Keep and carry the exported row locally, do not push the
# candidate tail, repair source, and let the next walk disclose the stop. If it is green:
make final-head-carry-out BUNDLE=/tmp/w17-final-head-rows.json
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# 7. After hosted CI at the exact final head completes, observe it and only then verify closure.
make final-head-tests-observe
make closure-verify CLOSURE_WAVE=w17
make closure-fixedpoint-check CLOSURE_WAVE=w17
