# Optional container for tier 3 of docs/REPRODUCTION.md: the v2.2 pool sample
# on a machine whose own Tesseract is refused (docs/REPRO_POOL_RUNBOOK.md, D190).
#
# Written, not built: no image was built from this file on the machine that
# wrote it, and no receipt in the tree comes from it. The hosted workflow
# (.github/workflows/repro.yml) does the same two steps on a GitHub runner.
#
# Tesseract does not come from the distribution. scripts/bootstrap.sh
# --with-tesseract installs the conda-forge packages pinned by URL and md5 in
# tools/tesseract5-linux-64.lock, into .tools/ inside the image. The base image
# is named by tag, not by digest, and uv by its installer: neither is pinned.
#
#   git archive --format=tar HEAD | docker build -f tools/repro-pool.Dockerfile -t malha-repro-pool -
#   docker run --rm malha-repro-pool                        # make repro-pool
#   docker run --rm malha-repro-pool make repro-pool-probe
#
# The context is `git archive` of a commit, so the image holds tracked files
# only and no .git. `make repro-pool` needs none. A receipt names its commit,
# and scripts/repro_pool_env.py does not write one without it: for a receipt,
# mount a clone over /malha (runbook, route B).
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 OMP_THREAD_LIMIT=1
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends ca-certificates curl bzip2 git make \
 && rm -rf /var/lib/apt/lists/*
RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH=/root/.local/bin:$PATH
WORKDIR /malha
COPY . /malha
RUN bash scripts/bootstrap.sh --with-tesseract
CMD ["make", "repro-pool"]
