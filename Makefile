.PHONY: spec sync validate test lint generate verify privacy-gate release release-check

spec:        ## extract spec tables from vendored sources
	uv run python scripts/extract_spec.py

sync:        ## install deps
	uv sync --extra dev

sync-all:    ## every extra — uv sync is exact; a lone --extra strips the rest
	uv sync --all-extras

validate: lint test privacy-gate  ## the exit condition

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

RELEASE_REF ?= HEAD
RELEASE_LABEL ?= dev
release:     ## deterministic public bundles + checksums + index from a commit; uploads nothing
	uv run python scripts/build_release.py build --ref $(RELEASE_REF) --label $(RELEASE_LABEL) --out dist/release

release-check:  ## verify the release in dist/release against its own manifest
	uv run python scripts/build_release.py verify --dir dist/release
