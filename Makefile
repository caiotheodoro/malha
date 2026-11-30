.PHONY: spec sync validate test lint generate verify privacy-gate provenance-gate frozen-gate export-check

spec:        ## extract spec tables from vendored sources
	uv run python scripts/extract_spec.py

sync:        ## install deps
	uv sync --extra dev

sync-all:    ## every extra — uv sync is exact; a lone --extra strips the rest
	uv sync --all-extras

validate: lint test privacy-gate provenance-gate  ## the exit condition

lint:
	uv run ruff check src tests scripts

test:
	uv run pytest

generate:    ## generate one clean world (determinism demo)
	uv run malha generate --seed 42 --out results/generated/seed42

verify:      ## run the verifier stack on the last generated world
	uv run malha verify results/generated/seed42

privacy-gate:  ## fail if private material leaked outside docs/private
	@test ! -d docs/private || (echo "docs/private must stay untracked" && git ls-files docs/private | grep -q . && exit 1 || exit 0)
	@uv run python scripts/scrub_provider_ids.py --check
	@uv run python scripts/release_gate.py keys
	@uv run python scripts/release_gate.py privacy

provenance-gate:  ## tag audit: recorded hashes match the tree; docs/PROVENANCE.md is generated from it
	@uv run python scripts/release_gate.py tags --check

frozen-gate:  ## frozen files and sealed inputs unchanged against BASE=<ref>
	@uv run python scripts/release_gate.py frozen --sealed --base $(BASE)

export-check:  ## plan the slim release archive and gate its bytes; writes nothing
	@uv run python scripts/export_release_snapshot.py --check
