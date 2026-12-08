# Container for tier 3 of docs/REPRODUCTION.md: the v2.2 pool sample by
# default, or the full pool only when that explicit harness command is chosen,
# on a machine whose own Tesseract is refused (docs/REPRO_POOL_RUNBOOK.md,
# route B; D193, D201, D216).
#
# Whether an image was built from this file, at which commit, and what the
# pool check gave inside it is not stated here: it is read from the tracked
# results/repro/pool_env/container_receipt*.json files
# (`make repro-pool-container-check`, `make repro-pool-status`). A receipt is
# of the commit it names, on the
# machine that wrote it, and is a local run. The hosted workflow
# (.github/workflows/repro.yml) does the same two steps on a GitHub runner.
#
# Tesseract does not come from the distribution. scripts/install_tesseract5.sh
# installs the conda-forge packages pinned by URL and md5 in
# tools/tesseract5-linux-64.lock, with a micromamba pinned by sha256, into
# .tools/ inside the image. The base image is pinned by digest and uv by
# version. Not pinned: the packages `apt-get` installs (curl, git, make, bzip2,
# certificates, libfribidi0, python3), the Python that uv downloads beyond its minor version
# (.python-version), and the uv installer script itself. The Python packages
# are those of uv.lock (`uv sync --locked`).
#
# Build and run through the harness, which labels the image with the commit
# and refuses an image of another commit (scripts/repro_pool_container.py):
#
#   make repro-pool-container-plan       # print the commands; contacts nothing
#   make repro-pool-container-build      # git archive HEAD | docker build ... -
#   make repro-pool-container-receipt    # the sample in the exact inspected image
#   make repro-pool-container-full-plan  # the full-pool command, printed only
#
# By hand, the same build is
#
#   git archive --format=tar HEAD | docker build -f tools/repro-pool.Dockerfile -t malha-repro-pool -
#   docker run --rm --network none malha-repro-pool            # make repro-pool
#
# The context is `git archive` of a commit, so the image holds tracked files
# only and no .git. `make repro-pool` needs none. A receipt names its commit,
# and scripts/repro_pool_env.py does not write one without it: the harness
# mounts the clone's .git read-only, and the run is refused unless git, inside
# the container, finds the files of the image equal to that commit.
#
# libfribidi0 is a dependency of the generator, not a convenience. The Pillow
# wheel lays text out with Raqm only when it can load FriBiDi from the system;
# without it Pillow falls back to its basic layout, the scan PNGs of every
# world come out with other glyph positions (clean worlds included), and no
# world hash matches. The first image built from this file lacked the package
# and matched no world of the sample
# (results/repro/pool_env/container_trial_no_fribidi.log). The harness records
# what Pillow reports inside the container and does not accept a reproduction
# without Raqm.
FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 OMP_THREAD_LIMIT=1
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends ca-certificates curl bzip2 git make \
      libfribidi0 python3 \
 && rm -rf /var/lib/apt/lists/*
RUN curl -LsSf https://astral.sh/uv/0.13.10/install.sh | sh
ENV PATH=/root/.local/bin:$PATH
WORKDIR /malha
# The pinned Tesseract first, from the files that define it, so that a
# commit that changes none of them reuses the layer. bootstrap.sh below finds the
# install and does not repeat it.
COPY scripts/install_tesseract5.sh /malha/scripts/install_tesseract5.sh
COPY scripts/micromamba_provision.py /malha/scripts/micromamba_provision.py
COPY tools/tesseract5-linux-64.lock /malha/tools/tesseract5-linux-64.lock
RUN bash scripts/install_tesseract5.sh
COPY . /malha
RUN bash scripts/bootstrap.sh --with-tesseract
CMD ["make", "repro-pool"]
