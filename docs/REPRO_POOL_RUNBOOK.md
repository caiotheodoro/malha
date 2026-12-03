# The pool check and its Tesseract: what a machine can say, and how to make it say more

Post hoc (`docs/DECISIONS.md` D190). This note changes no registered file,
result or reading. It is about one command, `make repro-pool` (tier 3 of
`docs/REPRODUCTION.md`), and the one thing outside the repository that it
depends on.

## The dependency

`scripts/verify_pool_repro.py` regenerates v2.2 pool worlds in a scratch
directory and compares one hash per world with
`results/v22/pool/<slice>/POOL_MANIFEST.json`. Clean worlds need no OCR. Mild
and noisy worlds go through Tesseract, and the bytes Tesseract writes are part
of the hash. Each manifest names the build that wrote its pool
(`tesseract_versions`); `tools/tesseract5-linux-64.lock` pins the packages of
that build by URL and md5.

The generator resolves the binary as `$MALHA_TESSERACT_CMD` if set, else
`tesseract` on `PATH` (`src/malha/ocr/tesseract.py`). Inside `make`, the
Makefile sets the variable to `.tools/tesseract5/bin/tesseract` when that file
exists and the caller did not choose one.

## What the probe says

`make repro-pool-probe` (`scripts/repro_pool_env.py probe`) reads the binary
the generator would use, its version banner and its language list, and gives
one verdict. It regenerates nothing and installs nothing.

| verdict | the pool check | meaning |
|---|---|---|
| `manifest_build` | runs | the binary reports the build the manifests name, and lists `por` |
| `other_5x_build` | runs | a 5.x build that is not the manifests' build. The registration allows it; it is not known to write the same bytes. A mismatch on it is a difference of build |
| `not_needed` | runs | only clean worlds were selected |
| `no_binary` | refused, exit 3 | nothing on `PATH`, variable unset |
| `env_points_nowhere` | refused, exit 3 | the variable is set and is not a file. `PATH` is not consulted in that case, as in the generator |
| `version_unreadable` | refused, exit 3 | the binary printed no version |
| `not_5x` | refused, exit 3 | a version outside 5.x (the `apt` package of Ubuntu 22.04 is one) |
| `por_missing` | refused, exit 3 | 5.x without the Portuguese traineddata |

`scripts/verify_pool_repro.py` now makes the same reading before it creates
its scratch directory. Its exit codes are 0 (every selected world matches),
1 (at least one hash differs) and 3 (refused; nothing was compared). Before
D190 a refusal and a mismatch were both exit 1, a 5.x binary without `por`
was not refused and failed in the middle of a world, and the message did not
say where the binary came from.

The probe reads what a binary says about itself. A program that prints the
manifests' version and lists `por` gets `manifest_build`. It is the hash
comparison that tests the bytes, and
`tests/test_repro_pool_env.py::test_a_binary_that_lies_about_its_build_passes_the_probe_and_fails_the_hashes`
shows such a program passing the probe and failing the comparison with exit 1.

## What a receipt says

`make repro-pool-receipt` (`scripts/repro_pool_env.py run --sample`) probes,
calls the pool check only if the probe did not refuse, and writes one JSON
receipt. `OUT=<file>` chooses where; the default is under `results/generated/`
and is not tracked.

| `outcome` | worlds regenerated | exit |
|---|---|---|
| `refused_environment` | none | 3 |
| `reproduced_sample` | part of each slice, every hash equal | 0 |
| `reproduced_full` | every world of the selected slices, every hash equal | 0 |
| `mismatch` | some, at least one hash differs | 1 |
| `error` | unknown: the check started and left no report | 1 |

The receipt also records `runner.kind`: `github-actions` when the process ran
with the variables GitHub sets on its runners (the run id, attempt, workflow
and commit are copied in), `local` otherwise. A shell can set those variables
by hand, so the field states what the process was told. A hosted run is
confirmed by reading the run from GitHub, not by this field.

`make repro-pool-env-check` (`scripts/repro_pool_env.py check`) reads a
receipt and fails unless the outcome follows from what the receipt recorded:
the verdict is derived again from the recorded observation; a refusal carries
no world and no report; a reproduction carries a report in which every world
matches; sample and full are not exchanged; the tracked local receipt is not a
hosted run. It runs no Tesseract and contacts nothing.

## The records in the tree, by kind

`make repro-pool-status` prints this list from the files, with each commit:

| file | runner | scope |
|---|---|---|
| `results/ci/github_actions_receipt.json`, `results/ci/github_actions_full_receipt.json` | hosted (`runner: github-actions`) | the sample, as the step `repro_pool_sample` of `scripts/ci_validate.py` |
| `results/ci/validation_receipt.json` | local (`runner: local`) | the same step, on a machine with the pinned install |
| `results/repro/pool_repro_report.json` | not recorded in the file (it has a platform string and no runner field) | every world of both slices |
| `results/repro/pool_env/local_receipt.json` | local | none: a refusal |

The last row is the receipt of the machine this note was written on. Its
outcome is `refused_environment`: the binary on `PATH` there is outside 5.x,
no pinned install was present, and none was made. That machine regenerated no
world. The receipt is evidence of the refusal and of nothing else. It is the
same state the wave-12 verifier reported for its VM.

None of the tracked rows is of the commit that holds them: each names the
commit it ran at. Whether the pool sample passed on a hosted runner at a given
commit is read from the `repro` workflow run of that commit (route C).

## Making a machine able to run it

Nothing below was run on the machine that wrote this note.

**Route A: pinned user-space install (linux-64, no sudo, needs the network once).**

```bash
make tesseract5            # scripts/install_tesseract5.sh: micromamba by sha256, packages by the lock, into .tools/
make repro-pool-probe      # expect manifest_build, source pinned_install
make repro-pool-receipt    # the sample; WORKERS=<n> to change the worker count
```

Outside `make`, export the variable first:
`export MALHA_TESSERACT_CMD=$(bash scripts/install_tesseract5.sh --print)`.
If the install exists and was not selected, the probe says so in its note.
`.tools/` is ignored by git; removing the directory undoes the install.

**Route B: container (optional).** `tools/repro-pool.Dockerfile` installs the
same lock inside an Ubuntu image, so the host needs Docker and nothing else.
The file is written and not built: no image has been built from it and no
receipt in the tree comes from it. Its base image is named by tag and its uv
by the installer script, so the container pins Tesseract and not the rest.

```bash
git archive --format=tar HEAD | docker build -f tools/repro-pool.Dockerfile -t malha-repro-pool -
docker run --rm malha-repro-pool                       # make repro-pool
```

For a receipt, the script needs the commit, which the archive does not carry.
Mount a clone:

```bash
docker run --rm -v "$PWD":/work -w /work malha-repro-pool \
  bash -c 'git config --global --add safe.directory /work && bash scripts/bootstrap.sh --with-tesseract && make repro-pool-receipt'
```

That writes `.venv/` and `.tools/` into the mounted clone, both ignored by
git. A receipt made this way has `runner.kind: local`.

**Route C: the hosted workflow.** `.github/workflows/repro.yml` runs
`bash scripts/bootstrap.sh --with-tesseract` and then the validation tiers,
which include `make repro-pool`, on every push to a `hillclimb/**` branch. The
step is `repro_pool_sample` in the uploaded `validation_receipt.json`, whose
`runner` is `github-actions` and whose `tools.tesseract` is the build that
ran. This is the route a third party can check without trusting any machine
of the project.

**Other 5.x builds** (the `apt` package of Ubuntu 24.04 or later, Homebrew):
the probe gives `other_5x_build` and the check runs. Whether the hashes match
on such a build has not been measured here.

## Negative controls

`make repro-pool-controls` writes shell scripts that answer `--version` and
`--list-langs` into a temporary directory, one per verdict, and fails unless
each gets the verdict written beside it; it then runs the pool sample under
the 4.x one and fails unless the exit code is 3 and no scratch directory was
made. No real Tesseract and no network are used, and no world is regenerated.
`tests/test_repro_pool_env.py` holds the same cases, the receipt tamperings
(a refusal presented as a reproduction, a local receipt presented as hosted,
a sample presented as full, a rewritten verdict or version) and the binary
that lies about its build.

## What this does not settle

- The pool check was not run on the machine that wrote this note, in the
  sample or in full. Finding 6 of the wave-12 verifier report stays true of
  that VM; what changed is that the refusal is named, has its own exit code
  and has a receipt that cannot be read as a pass.
- The hosted workflow does not call `repro-pool-receipt`. Hosted evidence of
  the pool sample is still the `repro_pool_sample` step of the
  `scripts/ci_validate.py` receipt.
- The container file is untested.
