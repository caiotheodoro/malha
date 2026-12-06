# Wave-18 repair to wave-17 closure operator commands (design; integration executes)

# A. This worker lane already executed the red ledgering for the wave-18 exact head.
#    Verify it offline; never replace the stored observations.
make final-head-tests-check
make run-attempts-check

# B. Integrate every repair first. At the source commit, regenerate the source-phase artifacts
#    in this order. Compile the paper PDFs before packaging; do not edit provenance output later.
uv run python scripts/provenance_consistency.py build
# compile paper/malha.pdf from paper/malha.tex and copy the same bytes to paper/malha_v22_draft.pdf
make arxiv-package
make owner-decision-dossier

# C. Rebuild dependent release layers in dependency order, one commit per layer.
make release-refresh
make paper-preflight
make hf-cross-gzip
make hf-offline-proof
make hf-offline-proof-check
make arxiv-check
make paper-preflight-check
uv run pytest tests/test_arxiv_package.py tests/test_hf_offline_proof.py tests/test_paper_preflight.py

# D. Push and observe the integration branch only after those checks pass. A red observation stops
#    the close and is stored/disclosed; a green integration branch still is not the wave-17 close.
make final-head-tests-observe

# E. Reconcile into the exact wave-17 branch without force; do not push outside fixed-point blocks.
git fetch origin refs/heads/hillclimb/w17-integrated-malha:refs/remotes/origin/hillclimb/w17-integrated-malha
git switch hillclimb/w17-integrated-malha
git status --porcelain --untracked-files=all   # must be empty before the walk

# F. Walk the fixed point WITHOUT --push. Push only when it blocks at `pushed` or `entry_pushed`.
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha   # only at the `pushed` block
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha   # only at the `entry_pushed` block
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# G. When tail_pushed is the only open step, validate and export the exact candidate before pushing.
make final-head-tests-run
make final-head-export OUT=/tmp/w17-final-head-rows.json
make final-head-carry-out BUNDLE=/tmp/w17-final-head-rows.json
git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha   # only after the exact-head row is green
make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame

# H. Observe the hosted exact head and only then verify closure.
make final-head-tests-observe
make closure-verify CLOSURE_WAVE=w17
make closure-fixedpoint-check CLOSURE_WAVE=w17
