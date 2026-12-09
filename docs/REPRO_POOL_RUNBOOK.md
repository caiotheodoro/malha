# The pool check and its Tesseract: what a machine can say, and how to make it say more

Post hoc (`docs/DECISIONS.md` D193; the exact-image and scope work is D216,
the exact wave-16-head refresh and evidence matrix D237, the hosted-runner readiness work D252).
This note changes no registered file, result or reading. It is about one
command, `make repro-pool` (tier 3 of `docs/REPRODUCTION.md`), and the one
thing outside the repository that it depends on.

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
D193 a refusal and a mismatch were both exit 1, a 5.x binary without `por`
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
| `results/repro/pool_env/container_receipt.json` | local, in a docker container without network (D201) | the sample, at the earlier commit the receipt names; never the whole pool |
| `results/repro/pool_env/container_receipt_w15.json` | local, in a docker container without network (D216) | as the receipt says; a sample is never the whole pool, and no receipt extends to a later commit |
| `results/repro/pool_env/container_receipt_w16.json` | local, in a docker container without network (D224) | the sample at the wave-15 integrated head; current-input evidence there, not exact evidence of the wave-16 final head |
| `results/repro/pool_env/container_receipt_w17.json` | local, in a docker container without network (D237) | the sample at the exact wave-16 integrated final head; never the whole pool |
| `results/repro/pool_env/container_evidence_matrix_w16.json` | generated from the tracked container receipts and git objects (D237, refreshed by D368) | machine-readable separation of exact-reference, same-input and historical rows; no sample row is full-pool evidence |
| `results/repro/pool_env/container_evidence_matrix_w17.json` | generated from the same rules against the wave-17 integrated head (D252, refreshed by D368) | the wave-16-head sample receipt is current-input evidence there, not exact-reference execution; exact-reference full-pool and third-party evidence remain absent, while the wave-24 hosted sample/full rows and the wave-25/wave-26 hosted full rows are current-input non-exact evidence |
| `results/repro/pool_env/container_evidence_readiness_w17.json` / `.md` | generated readiness report (D252, refreshed by D368) | procedure wiring is separated from evidence: the manual hosted route itself remains unexecuted wiring, tracked hosted evidence is separately bounded, and no third-party submission exists |
| `results/repro/pool_env/execution_packet_w18/` | none: generated preparation, not a run (D264) | executable exact wave-18-head sample/full manual-hosted dispatch and intake wiring, typed `prepared_not_executed`; no receipt is included |
| `results/repro/thirdparty_readiness/` | none: generated schemas, instructions and capture wiring, not a run (D271) | independent-clone procedure, hardware/environment manifest schema, quiet/interruption capture wrapper and external attestation intake schema; no external attestation or execution evidence exists |
| `results/repro/pool_env/container_receipt_w18_operator_sample.json` | local, in the exact inspected docker image without network (D273) | the sample at the exact wave-18 integrated head; never full-pool, hosted or third-party evidence |
| `results/repro/pool_env/operator_execution_w18/` | generated operator execution report and local binding (D273) | binds the one-command execution, packet and receipt bytes; validates scope without promoting it |
| `results/repro/pool_env/execution_packet_w20/` | none: generated preparation, not a run (D286) | executable exact wave-20-head sample/full manual-hosted dispatch and intake wiring, typed `prepared_not_executed`; no hosted execution is implied |
| `results/repro/pool_env/container_receipt_w20_operator_sample.json` | local, in the exact inspected docker image without network (D286) | the sample at the exact wave-20 integrated head; never full-pool, hosted or third-party evidence |
| `results/repro/pool_env/operator_execution_w20/` | generated operator execution report and local binding (D286) | binds the one-command execution, packet and receipt bytes; validates scope without promoting it |
| `results/repro/pool_env/container_evidence_matrix_w20.json` | generated from the tracked container receipts and git objects (D286, refreshed by D368) | the wave-20 receipt is exact-reference local sample evidence at that reference; exact-reference full-pool and third-party evidence remain absent, while the wave-24 hosted sample/full rows and the wave-25/wave-26 hosted full rows are current-input non-exact evidence |
| `results/repro/pool_env/execution_packet_w21/` | none: generated preparation, not a run (D298) | executable exact wave-21-head sample/full manual-hosted dispatch and intake wiring, typed `prepared_not_executed`; no hosted execution is implied |
| `results/repro/pool_env/container_receipt_w21_operator_sample.json` | local, in the exact inspected docker image without network (D298) | the sample at the exact wave-21 integrated head; never full-pool, hosted or third-party evidence |
| `results/repro/pool_env/operator_execution_w21/` | generated operator execution report and local binding (D298) | binds the one-command execution, packet and receipt bytes; validates scope without promoting it |
| `results/repro/pool_env/container_evidence_matrix_w21.json` | generated from the tracked container receipts and git objects (D298, refreshed by D368) | the wave-21 receipt is exact-reference local sample evidence at that reference; exact-reference full-pool and third-party evidence remain absent, while the wave-24 hosted sample/full rows and the wave-25/wave-26 hosted full rows are current-input non-exact evidence |
| `results/repro/thirdparty_readiness_w21/` | none: generated schemas, instructions and capture wiring, not a run (D298) | current-target independent-clone procedure and attestation intake contract for the exact wave-21 head; no external attestation or execution evidence exists |
| `results/repro/pool_env/execution_packet_w22/` | none: generated preparation, not a run (D310) | executable exact wave-22-head sample/full manual-hosted dispatch and intake wiring, typed `prepared_not_executed`; no hosted execution is implied |
| `results/repro/pool_env/container_receipt_w22_operator_full.json` | local, in the exact inspected docker image without network, bounded to two CPUs/workers (D310) | the full pool at the exact wave-22 integrated head; never hosted, third-party, later-commit or other-machine evidence |
| `results/repro/pool_env/operator_execution_w22_full/` | generated operator execution report, prior-sample harvest and local binding (D310) | harvests the wave-21 sample as sample-only first, then binds the exact full-pool packet/receipt bytes without promotion |
| `results/repro/pool_env/container_evidence_matrix_w22.json` | generated from the tracked container receipts and git objects (D310, refreshed by D368) | the wave-22 full receipt is exact-reference local full-pool container evidence at that reference; third-party evidence remains absent, while the wave-24 hosted sample/full rows and the wave-25/wave-26 hosted full rows are current-input non-exact evidence |
| `results/repro/pool_env/container_evidence_matrix_w23.json` | generated from the tracked container receipts and git objects (D321, refreshed by D368) | no exact-reference container execution exists at the wave-23 head; the wave-24 hosted sample/full rows and the wave-25/wave-26 hosted full rows are current-input non-exact evidence there and third-party evidence remains absent |
| `results/repro/pool_env/hosted_container_dispatch_intake_w22/` | none: pinned read-only remote intake observation plus deterministic rendering (D311) | separates static manual workflow wiring from GitHub registration intake and execution; at that pinned historical observation there was no manual workflow registration or execution |
| `.github/workflows/repro-pool-container-w24-worker.yml` | push-triggered only on the exact wave-24 worker branch and only for a commit-message execution token (D321) | lawful worker-branch hosted container machinery without workflow-dispatch registration or a default-branch move |
| `results/repro/pool_env/container_receipt_w24_hosted_sample.json` | GitHub-hosted, in the exact inspected docker image without network, bounded to one pool worker (D321) | the sample at exact worker push commit `03420b25780b4d8e1c7c7872c921b2c87be75e55`; never full-pool, third-party or later-commit evidence |
| `results/repro/pool_env/hosted_container_w24_sample/` | generated intake binding plus pinned read-only Actions observations (D321) | binds the preserved hosted receipt to the completed successful push run; corroborated GitHub-hosted evidence only, never independent-operator or third-party evidence |
| `.github/workflows/repro-pool-container-w25-exactw24-full.yml` | push-triggered only on the exact wave-25 worker branch and only for a commit-message execution token (D336) | lawful worker-branch hosted exact wave-24 full-pool machinery that checks out the reproduction commit rather than the later trigger commit |
| `results/repro/pool_env/container_receipt_w24_hosted_full.json` | GitHub-hosted, in the exact inspected docker image without network, bounded to one pool worker (D336) | the full pool at exact wave-24 integrated head `b19087098e62f84b787a640edf77c242f09b812b`; never third-party, independent-operator, arbitrary-machine, exact wave-23-head, later-commit or validation evidence |
| `results/repro/pool_env/hosted_container_w25_exactw24_full/` | generated intake binding plus pinned read-only Actions observations (D336) | binds the preserved hosted full receipt to the completed successful push run while keeping trigger and reproduction commits distinct; corroborated GitHub-hosted evidence only |
| `results/repro/pool_env/container_evidence_matrix_w24.json` | generated from the tracked container receipts and git objects (D336, refreshed by D368) | the wave-24 hosted full receipt is exact-reference hosted full-pool container evidence at that reference; the wave-25/wave-26 hosted full rows are current-input non-exact evidence there, third-party evidence remains absent and the D321 sample remains non-exact sample-only evidence |
| `.github/workflows/repro-pool-container-w26-exactw25-full.yml` | push-triggered only on the exact wave-26 worker branch and only for a commit-message execution token (D342) | lawful worker-branch hosted exact wave-25 full-pool machinery that checks out the reproduction commit rather than the later trigger commit |
| `results/repro/pool_env/container_receipt_w25_hosted_full.json` | GitHub-hosted, in the exact inspected docker image without network, bounded to one pool worker (D342) | the full pool at exact wave-25 integrated head `888beb69f653aeb1b3b4a30112df14af17df563c`; never third-party, independent-operator, arbitrary-machine, exact wave-24-head, later-commit or validation evidence, and never an upgrade of the wave-22 local receipt |
| `results/repro/pool_env/hosted_container_w26_exactw25_full/` | generated intake binding plus pinned read-only Actions observations (D342) | binds the preserved hosted full receipt to the completed successful push run while keeping trigger and reproduction commits distinct; corroborated GitHub-hosted evidence only |
| `results/repro/pool_env/container_evidence_matrix_w25.json` | generated from the tracked container receipts and git objects (D342, refreshed by D368) | the wave-25 hosted full receipt is exact-reference hosted full-pool container evidence at that reference; the wave-26 hosted full row is current-input non-exact evidence there, third-party evidence remains absent and earlier rows keep their own exactness boundaries |
| `.github/workflows/repro-pool-container-w27-exactw26-full.yml` | push-triggered only on the exact wave-27 worker branch and only for a commit-message execution token (D356) | lawful worker-branch hosted exact wave-26 full-pool machinery that checks out the reproduction commit rather than the later trigger commit |
| `results/repro/pool_env/container_receipt_w26_hosted_full.json` | GitHub-hosted, in the exact inspected docker image without network, bounded to one pool worker (D356) | the full pool at exact wave-26 integrated head `537ea1fefc3de9433682fb43659dba851e30799f`; never third-party, independent-operator, arbitrary-machine, exact wave-25-head, later-commit or validation evidence, and never an upgrade of the wave-22 local receipt |
| `results/repro/pool_env/hosted_container_w27_exactw26_full/` | generated intake binding plus pinned read-only Actions observations (D356) | binds the preserved hosted full receipt to the completed successful push run while keeping trigger and reproduction commits distinct; corroborated GitHub-hosted evidence only |
| `results/repro/pool_env/container_evidence_matrix_w26.json` | generated from the tracked container receipts and git objects (D356, refreshed by D368) | the wave-26 hosted full receipt is exact-reference hosted full-pool container evidence at that reference; because the wave-27 head changed pinned container-input files, the wave-27 hosted full row is historical rather than current-input evidence there; third-party evidence remains absent and earlier rows keep their own exactness boundaries |
| `.github/workflows/repro-pool-container-w28-exactw27-full.yml` | push-triggered only on the exact wave-28 worker branch and only for a commit-message execution token (D368) | lawful worker-branch hosted exact wave-27 full-pool machinery that checks out the reproduction commit rather than the later trigger commit |
| `results/repro/pool_env/container_receipt_w27_hosted_full.json` | GitHub-hosted, in the exact inspected docker image without network, bounded to one pool worker (D368) | the full pool at exact wave-27 integrated head `758b382ee96fedc8392300fed3824c673b568267`; never third-party, independent-operator, arbitrary-machine, exact wave-26-head, later-commit or validation evidence, and never an upgrade of the wave-22 local receipt |
| `results/repro/pool_env/hosted_container_w28_exactw27_full/` | generated intake binding plus pinned read-only Actions observations (D368) | binds the preserved hosted full receipt to the completed successful push run while keeping trigger and reproduction commits distinct; corroborated GitHub-hosted evidence only |
| `results/repro/pool_env/container_evidence_matrix_w27.json` | generated from the tracked container receipts and git objects (D368) | the wave-27 hosted full receipt is exact-reference hosted full-pool container evidence at that reference; third-party evidence remains absent and earlier rows keep their own exactness boundaries |
| `results/repro/pool_env/container_receipt_w28_local_full.json` | this lane's cloud machine, in the exact inspected docker image without network, bounded to one pool worker (D372) | the full pool at exact wave-28 integrated head `a7066b25c494e364eba3c0190b08c62b2af612f7`; self-reported one-machine local evidence; never GitHub-hosted, third-party, independent-operator, arbitrary-machine, later-commit or validation evidence |
| `results/repro/pool_env/container_evidence_matrix_w28.json` | generated from the tracked container receipts and git objects (D372) | the wave-28 local full receipt is exact-reference local full-pool container evidence at that reference; no exact-reference hosted row exists there; third-party evidence remains absent and earlier rows keep their own exactness boundaries |

The fourth row is the receipt of the machine this note was first written on. Its
outcome is `refused_environment`: the binary on `PATH` there is outside 5.x,
no pinned install was present, and none was made. That machine regenerated no
world. The receipt is evidence of the refusal and of nothing else. It is the
same state the wave-12 verifier reported for its VM.

None of the tracked rows is of the commit that holds them: each names the
commit it ran at. Whether the pool sample passed on a hosted runner at a given
commit is read from the `repro` workflow run of that commit (route C).

## Making a machine able to run it

Route A was not run on the machine that wrote this note. Route B was, later
(D201); its record is the container receipt.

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

**Route B: container (D201, extended in D216).** `tools/repro-pool.Dockerfile`
installs the same lock inside an Ubuntu image, so the host needs Docker and
nothing else. `scripts/repro_pool_container.py` builds the image from a
commit, runs the sample by default (or the full pool only when explicitly
asked) inside it and writes a receipt. Whether that was done, at which commit
and with what result is not typed here: it is read from the tracked
`container_receipt*.json` files (`make repro-pool-container-check`,
`make repro-pool-status`).

```bash
make repro-pool-container-plan        # print the sample commands; calls no docker, writes nothing
make repro-pool-container-full-plan   # print the full-pool command; still a dry-run
make repro-pool-container-preflight   # can this host do it; exit 3 if refused
make repro-pool-container-build       # git archive HEAD | docker build ... -   (network: once, here)
make repro-pool-container-receipt     # the sample in the exact image; a receipt (OUT=<file>)
make repro-pool-container-full-receipt  # every selected world in the exact image (minutes)
```

The build context is `git archive` of HEAD, so the image holds the tracked
files of one commit and no `.git`. The image is tagged
`malha-repro-pool:<commit, 12 digits>` for the build and labelled with the
commit, its tree and the SHA-256 of the Dockerfile and of the lock at that
commit. The run is refused unless an image with those labels is present, and
a D216 run then uses the exact inspected image id, not the mutable tag: a tag
retagged between preflight and `docker create` is not the image the receipt
can describe. The container gets no network (`--network none`, `UV_OFFLINE=1`)
and the clone's `.git` read-only (for a `git clone --shared`, the object
store it borrows from as well). Inside, before anything else, `git status`
must find the image's tracked files equal to the commit and `git ls-files
--others --exclude-standard` must find no unignored extra file; only then
does `make repro-pool-receipt` (sample) or `make repro-pool-full-receipt`
run, so the D193 receipt written inside names the commit and is held whole
in the container receipt. Nothing is mounted writable, and the container is
removed after its files are copied out.

| preflight verdict | the run | meaning |
|---|---|---|
| `not_a_clone` | refused, exit 3 | no `.git` directory of its own (an archive, a linked worktree) |
| `no_commit` | refused, exit 3 | git gave no commit for HEAD |
| `tracked_files_differ` | refused, exit 3 | uncommitted changes to tracked files: the image would not be the tree |
| `no_docker` | refused, exit 3 | no `docker` on `PATH` |
| `daemon_unreachable` | refused, exit 3 | `docker version` reached no daemon |
| `no_image` | refused, exit 3 | no image tagged for this commit: build first |
| `image_of_other_commit` | refused, exit 3 | the image's labels name another commit or tree, or none (an image built by hand) |
| `image_of_other_dockerfile` | refused, exit 3 | the image's labels name other hashes of the Dockerfile or the lock |
| `ready` | starts | an image of this commit is present |

| container `outcome` | worlds regenerated | exit |
|---|---|---|
| `refused_host` | none; no container started | 3 |
| `refused_image` | none; git inside the container found other files than the commit | 3 |
| `refused_environment` | none; the Tesseract inside was refused (the D193 verdicts) | 3 |
| `reproduced_sample` | part of each slice, every hash equal | 0 |
| `reproduced_full` | every world of the selected slices, every hash equal | 0 |
| `mismatch` | some, at least one hash differs | 1 |
| `error` | unknown: the container left no receipt of the pool check | 1 |

The default harness run is the sample. The full-pool command exists, is a
dry-run under `repro-pool-container-full-plan`, and regenerates every selected
world only when `repro-pool-container-full-receipt` is explicitly invoked. The
two in-container programs are different and their hashes are recorded, so a
sample cannot be silently renamed full-pool evidence. A v2 receipt also
carries a machine-readable claim boundary: whether it is full-pool evidence
and that it never extends to a later commit or another machine.
`make repro-pool-container-check` reads every tracked `container_receipt*.json`
without docker: the outcome must follow from the preflight, the labels, the
exact image reference, what git said inside and the inner receipt (which must
pass `repro_pool_env.py`'s own reading and use the image's pinned install);
when the clone holds the commit, the tree and the two hashes are compared
with the files at that commit. A receipt of an earlier commit passes with a
note that lists which inputs of the run changed since, if any. Even when no
input changed, that note does not make the receipt exact final-head evidence:
the exact inspected image is evidence for the commit it names, and sample
evidence is never evidence of the whole pool.

The wave-16 refresh is `results/repro/pool_env/container_receipt_w16.json`:
the image and the sample run name the wave-15 integrated head itself,
answering the changed-input staleness of the earlier sample receipts for
that head. It remains a local sample receipt. Its machine-readable claim says
the scope is sample, that it is not full-pool reproduction, and that it
extends neither to later commits nor to other machines. The wave-17 refresh
is `results/repro/pool_env/container_receipt_w17.json`: the image was built
from the wave-16 integrated final head and the sample ran inside the exact
inspected image id. That closes exact-final-head local sample container
evidence for that commit only; it is still not full-pool reproduction,
not hosted evidence and not third-party evidence.

Harness v3 (D252) changes what a **new** receipt can say about the machine
without rewriting the historical v1/v2 receipts. The outer harness reads the
same GitHub runner variables as `scripts/repro_pool_env.py`; a v3 receipt may
therefore carry `runner.kind: github-actions` with the run id, attempt,
workflow, job, sha and runner image it was handed. The in-container pool
receipt ordinarily remains `local`, because those variables are not passed
through the container. The GitHub block is self-reported environment metadata:
it is confirmation only when the corresponding Actions run is independently
observed, and even then it is not third-party execution. The v3 claim boundary
makes `hosted_run` follow the runner field, while a sample still never becomes
full-pool evidence and no receipt extends to another commit or machine. V1/v2
receipts remain read under their historical local-only rules; relabelling one
as hosted is rejected.

`results/repro/pool_env/container_evidence_matrix_w16.json` is the generated
machine-readable matrix for the wave-16 reference head. It classifies every
tracked container receipt as exact-reference, same-input or historical and
separately records sample/full scope, local runner status, the input paths
that changed, the full-pool bit and explicit absences.
`results/repro/pool_env/container_evidence_matrix_w17.json` applies the same
rules to the wave-17 integrated head. There the wave-16, wave-17, wave-18 and
wave-20 and wave-21 sample receipts are same-input rows, not exact-reference
execution: no input path of the pool run differs, but no container was built
or run at the wave-17 head itself.
`results/repro/pool_env/container_evidence_matrix_w20.json` applies the same
rules to the wave-20 integrated head; there the D286 receipt is
exact-reference local sample evidence because its receipt commit is that
reference commit. `results/repro/pool_env/container_evidence_matrix_w21.json`
applies them to the wave-21 integrated head; there the D298 receipt is
exact-reference local sample evidence. `results/repro/pool_env/container_evidence_matrix_w22.json`
applies them to the wave-22 integrated head; there the D310 receipt is
exact-reference local full-pool container evidence.
`results/repro/pool_env/container_evidence_matrix_w23.json` applies the same
rules to the wave-23 integrated head; there no container receipt is
exact-reference execution, while the D321 hosted row is current-input sample
hosted evidence because no pool input path differs. `make
repro-pool-evidence-check` recomputes every tracked matrix from the tracked
receipts and git objects and rejects edited or stale bytes. Before
D310 the state was: no full-pool container reproduction is claimed. D310
repairs only the exact wave-22 local full-pool slot, within a bounded two-CPU/
two-worker run. D321 later adds one GitHub-hosted sample row at an exact
wave-24 worker commit; third-party container reproduction remains absent,
no sample receipt is promoted to full-pool evidence, and the remaining
absences stay visible in each receipt's `claim`, in the matrix's
`tracked_container_evidence_absent_at_reference`, and in
`make repro-pool-status --json`.

`results/repro/pool_env/container_evidence_readiness_w17.json` and its Markdown
rendering are the D252 readiness report at the wave-17 integration head. They
separate evidence from procedure. The local full-pool procedure is implemented
and priced as every committed pool world, but is `procedure_ready_not_executed`;
the manual hosted workflow status remains `procedure_ready_not_run` because
that manual workflow itself is unexecuted wiring, while the separate tracked
hosted-evidence status is `tracked_evidence_present` because the wave-24
push-triggered row exists; the wave-17 reference tree itself is not
hosted-container-ready because its harness predates v3 runner metadata; and third-party execution is
absent because no independent operator submission or attestation exists. `make
repro-pool-container-readiness-check` recomputes both files byte-for-byte and
rejects sample promotion, hosted overclaiming or a third-party claim.

**Manual hosted container route (procedure; the manual workflow itself is still unexecuted).**
`.github/workflows/repro-pool-container.yml` is deliberately
`workflow_dispatch`-only. It requires an exact 40-hex commit, checks out that
commit with full history, refuses a commit whose harness predates v3 hosted
runner metadata, builds the image through the harness, runs the requested
sample or full scope, checks the receipt shape, enforces the requested outcome
and uploads the receipt as an artifact. The full scope additionally requires
the literal confirmation `REGENERATE-EVERY-SELECTED-WORLD`. The workflow does
not push an image, commit a receipt, open a pull request or publish anything.
Because the workflow was not run for this artifact, it is readiness wiring
only. A later green manual run is not automatically tracked evidence either:
its uploaded receipt must be preserved and read by
`scripts/repro_pool_container.py check --receipt` before it is cited, and even
then it is self-reported GitHub-hosted evidence rather than third-party
confirmation.

**Hosted/manual dispatch registration intake (D311).** The static wiring above
is not proof that GitHub will accept a manual dispatch.
`results/repro/pool_env/hosted_container_dispatch_intake_w22/` is generated by
`scripts/hosted_container_dispatch_intake.py` and checked byte-for-byte by
`make hosted-container-dispatch-intake-check`. Its pinned observation is a
read-only API and `git ls-remote` intake record: no dispatch endpoint was
called, no remote ref moved, no image was built and no container started. At
that pinned observation the direct workflow lookup was absent, the registered
workflow list did not include the manual container workflow, a positive-control
lookup of the validation workflow succeeded, the pinned default-branch tree did
not contain that workflow file, and the only registered workflow observed was
validation machinery that does not invoke the container harness. The report
therefore types the manual route as statically
wired but registration-blocked at that observation, and types execution as
not executed. It is mutable-remote intake evidence at one time, not proof of
a future remote state and never hosted container or pool-reproduction
evidence.

**Exact-head execution packets (procedure, not evidence).** D264 adds
`results/repro/pool_env/execution_packet_w18/`, generated by
`scripts/repro_pool_execution_packet.py` and checked byte-for-byte by
`make repro-pool-execution-packet-check`. The packet targets the wave-18
integrated head because that head is the first integrated reference whose
container harness carries v3 hosted-runner metadata; the wave-17 reference is
still refused by the manual workflow's pre-v3 guard. It has separate `sample/`
and `full/` directories so a sample cannot be renamed full-pool evidence.
Each directory carries a machine-readable packet, a dispatch shell file and an
artifact-collection shell file. Calling a dispatch file without arguments only
prints the exact `gh workflow run` command. With `--execute`, it first
requires the remote dispatch ref's head to equal the exact target commit;
for the full scope it also requires the literal confirmation to be repeated as
its second argument. The collection file downloads a named run artifact,
requires exactly one `hosted_container_receipt.json`, runs the container
receipt checker, and writes a binding report. The binder compares commit,
scope, outcome, harness-script hash, canonical repository/ref/job/runner
metadata, local inner runner, networkless execution and exact inspected-image
use. Without an Actions API observation the result is typed only as
self-reported and unobserved; with a consistent observation of the pinned
workflow it is GitHub-observed hosted evidence of that exact commit and scope,
still not third-party execution and still not tracked until separately
preserved. Neither writing nor checking the packet dispatches a
workflow, downloads an artifact, builds an image, starts a container or
regenerates a world. No such execution was run in the D264 worker phase.

**One-command operator execution and binding (D273).**
`scripts/repro_pool_operator_execution.py` turns the packet into explicit
operator commands. `make repro-pool-operator-execution-plan` prints them and
contacts nothing. The local sample command is also available as
`make repro-pool-operator-local-sample`; it creates a scratch exact-checkout
clone, uses the ultimate object-source repository rather than a nested
shared-clone alternates chain, builds the exact image only if it is absent,
runs only the sample scope in the inspected image with `--network none`,
installs `results/repro/pool_env/container_receipt_w18_operator_sample.json`,
and writes `results/repro/pool_env/operator_execution_w18/`. The hosted
command remains an explicit manual operator action: it verifies the pinned
dispatch ref, dispatches the workflow only with `--execute`, discovers and
watches the exact-head run, downloads exactly the packet artifact, observes
the Actions run and writes the D264 binding. The full hosted scope still
requires the literal confirmation; no full-pool execution is part of this
lane. In this worker phase the local sample command was executed at the
wave-18 packet commit and the committed report/binding/receipt are the only
record of that run. They are local, self-reported, exact-commit sample
evidence, never full-pool, hosted or third-party evidence. `make
repro-pool-operator-execution-check` validates those byte relationships
offline.

**Exact wave-20-head operator execution evidence (D286).** The operator
execution script now carries an arbitrary exact sample packet through the
one-command report instead of assuming the wave-18 packet. D286 uses that
general path with `results/repro/pool_env/execution_packet_w20/`, whose target
is the wave-20 integrated head `d05f21e5daa9a988e6922c06ee51b2946735e984`.
The executed local route again built or reused the exact labelled image,
started it with `--network none`, required the in-container git tree to be
exactly that commit, and ran only the sample scope. The preserved artifacts
are `results/repro/pool_env/container_receipt_w20_operator_sample.json` and
`results/repro/pool_env/operator_execution_w20/`; the generated matrix at the
same reference is `results/repro/pool_env/container_evidence_matrix_w20.json`.
`make repro-pool-w20-currenthead-evidence-build` rewrites only the static
packet and matrix, never execution evidence. `make
repro-pool-w20-currenthead-evidence-check` recomputes those static inputs,
validates the report/binding/receipt byte relationships and requires the
matrix row to be exact-reference local sample evidence. The same check
requires exact-reference full-pool and third-party execution to remain absent
while keeping the later wave-24 hosted sample separately classified as
current-input non-exact evidence. This is one local machine's exact-commit sample evidence only; it is
not a run of the commit that later contains the artifacts, not full-pool
evidence, not hosted evidence and not third-party evidence.

**Exact wave-21-head operator execution evidence and current-target readiness
(D298).** The same operator path is bound to
`results/repro/pool_env/execution_packet_w21/`, whose target is the wave-21
integrated head `16671503b1ac61336ab27584fafa1973010d8dcc`. The local sample
was executed once in Docker with `--network none`; the preserved artifacts are
`results/repro/pool_env/container_receipt_w21_operator_sample.json` and
`results/repro/pool_env/operator_execution_w21/`, and the matrix at the same
reference is `results/repro/pool_env/container_evidence_matrix_w21.json`.
`make repro-pool-w21-currenthead-evidence-build` rewrites only the static
packet and matrix. `make repro-pool-w21-currenthead-evidence-check` recomputes
those inputs, validates the report/binding/receipt byte relationships and
requires exact-reference full-pool and third-party execution to remain absent
while keeping the later wave-24 hosted sample separately classified as
current-input non-exact evidence. D298 also adds `results/repro/thirdparty_readiness_w21/`, a
current-target third-party readiness packet generated by
`scripts/thirdparty_w21_readiness.py`. It reuses the D271 schema and intake
contract and pins the exact wave-21 target commit/tree in the independent-clone
instructions. Because that target already tracks the capture, intake and
template files, the procedure uses one target clone and no moving tooling ref;
the operator proves the target-local hashes before use. It is readiness only: it clones
nothing, executes no validation or container, contains no external attestation
and cannot classify schema validity as verified third-party evidence.

**Exact wave-22-head bounded full-pool operator execution evidence (D310).**
D310 first harvests the D298 wave-21 sample artifacts into
`results/repro/pool_env/operator_execution_w22_full/PRIOR_SAMPLE_HARVEST.json`.
At the wave-22 reference that row is current-input sample evidence because no
pool input differs; it is not exact wave-22 execution and is never generalized
from sample scope to the full pool. The full measurement is separate:
`results/repro/pool_env/execution_packet_w22/` targets the wave-22 integrated
head `76a3876505b24e3b76c41c9696735d62ab21eb9f`, and the exact labelled image
ran the full pool locally in Docker with `--network none`, bounded to two CPUs
and two pool workers. The preserved receipt is
`results/repro/pool_env/container_receipt_w22_operator_full.json`; the report,
harvest and binding are under
`results/repro/pool_env/operator_execution_w22_full/`; the matrix at the same
reference is `results/repro/pool_env/container_evidence_matrix_w22.json`.
`make repro-pool-w22-currenthead-evidence-build` rewrites only static inputs.
`make repro-pool-w22-currenthead-evidence-check` recomputes them, validates
the report/binding/receipt byte relationships and requires the matrix row to
be exact-reference local full-pool container evidence. The same check requires
third-party container evidence to remain absent and keeps the later wave-24
hosted sample separately classified as current-input non-exact evidence. This is one local
machine's exact-commit full-pool evidence only; it is not a run of the commit
that later contains the artifacts, not hosted evidence, not third-party
evidence, and not evidence of another machine.

D312 adds `results/repro/thirdparty_execution_proof/`, generated by
`scripts/thirdparty_execution_proof.py` and checked byte-for-byte by
`make thirdparty-execution-proof-check`. The artifact is a proof contract for
the packet mechanics: the exact wave-21 target-contained capture and intake
bytes are hash-pinned, quiet-period liveness and no-terminal interruption states
are named as capture obligations, artifact-hash and subject-commit/tree binding
are named as intake obligations, and every successful intake classification is
kept non-promoting. Its separate `rehearse` command is a synthetic scratch
control, not a replication: it copies those target bytes into a scratch
target-shaped tree, captures one Python one-liner, and validates a clearly
marked schema fixture. No external party is involved, the operator and
independence fields are fixture values rather than facts, and the fixture is
not an attestation. The rehearsal uses a read-only git object view as a
substitute for an independent clone solely so the target-local intake can
resolve the pinned commit; that substitution is control machinery, not
provenance evidence. Neither the proof artifact nor the rehearsal closes the
missing third-party execution debt.

**Branch-scoped push-triggered hosted container sample evidence (D321).**
`.github/workflows/repro-pool-container-w24-worker.yml` is not the blocked
manual dispatch route. It is a push-triggered workflow constrained to the exact
wave-24 worker branch and additionally gated by the literal commit-message
token `[hosted-container-sample]`, so evidence-preservation pushes do not rerun
the container. The triggered job checks out the pushed commit, builds the image
through the harness, runs only the sample scope with one pool worker under
`--network none`, validates the receipt shape and requires both the
`reproduced_sample` outcome and GitHub-hosted runner metadata. GitHub run
`47998244457` completed green at exact push commit
`03420b25780b4d8e1c7c7872c921b2c87be75e55`; the preserved receipt is
`results/repro/pool_env/container_receipt_w24_hosted_sample.json`, and the
read-only run/job/artifact-list API observations plus deterministic intake
binding are under `results/repro/pool_env/hosted_container_w24_sample/`. The
regenerated matrices classify this row as current-input sample hosted
container evidence at the wave-16/17/20/21/22/23 references because no pool
input path differs, never as exact evidence of those references. It is exact
evidence only of the worker push commit it names. The measurement is one
GitHub-hosted machine, sample
scope only; it is not full-pool reproduction, third-party execution,
independent-operator execution, or evidence for any later commit. The manual
workflow registration blocker documented by D311 remains historically true and
is not erased by this separate push-triggered route.

**Branch-scoped exact wave-24 hosted full-pool container evidence (D336).**
`.github/workflows/repro-pool-container-w25-exactw24-full.yml` is a separate
push-triggered workflow constrained to the wave-25 worker branch and gated by
the literal commit-message token `[hosted-container-exactw24-full]`. Unlike the
D321 sample lane, the job checks out the exact wave-24 integrated head
`b19087098e62f84b787a640edf77c242f09b812b` rather than the later trigger
commit, builds the image through the harness at that checkout, runs the full
pool with one pool worker under `--network none`, validates the receipt shape,
and requires the `reproduced_full` outcome. GitHub run `48030398149` completed
green at trigger commit `8f7e23f1f43065fb82fa0e6718d68e03e39b50bb`; the receipt
itself names the exact wave-24 reproduction commit and is preserved as
`results/repro/pool_env/container_receipt_w24_hosted_full.json`. The read-only
run/job/artifact-list API observations and deterministic intake binding are
under `results/repro/pool_env/hosted_container_w25_exactw24_full/`. The binding
keeps the trigger commit and reproduction commit distinct and checks the receipt
harness hash against the harness file at the exact reproduction commit. The
wave-24 matrix classifies the row as exact-reference full-pool hosted container
evidence; the earlier-reference matrices classify it only as current-input
hosted full-pool evidence where the inputs are unchanged. This is one
GitHub-hosted machine and one image. It is not third-party execution,
independent-operator execution, arbitrary-machine evidence, exact wave-23-head
execution, evidence for a later commit, or whole-repository validation evidence.
In particular, it does not make the terminally red wave-24 validation head green.

**Branch-scoped exact wave-25 hosted full-pool container evidence (D342).**
`.github/workflows/repro-pool-container-w26-exactw25-full.yml` is a separate
push-triggered workflow constrained to the wave-26 worker branch and gated by
the literal commit-message token `[hosted-container-exactw25-full]`. The job
checks out the exact wave-25 integrated head
`888beb69f653aeb1b3b4a30112df14af17df563c` rather than the later trigger
commit, builds the image through the harness at that checkout, runs the full
pool with one pool worker under `--network none`, validates the receipt shape,
and requires the `reproduced_full` outcome. GitHub run `48062962817` completed
green at trigger commit `d154c0685a990535f6da8644fd9e2aeb4981a535`; the receipt
itself names the exact wave-25 reproduction commit and is preserved as
`results/repro/pool_env/container_receipt_w25_hosted_full.json`. The read-only
run/job/artifact-list API observations and deterministic intake binding are
under `results/repro/pool_env/hosted_container_w26_exactw25_full/`. The binding
keeps the trigger commit and reproduction commit distinct and checks the receipt
harness hash against the harness file at the exact reproduction commit. The
wave-25 matrix classifies the row as exact-reference full-pool hosted container
evidence; earlier-reference matrices classify it only as current-input hosted
full-pool evidence where the inputs are unchanged. This is one GitHub-hosted
machine and one image. It is not third-party execution, independent-operator
execution, arbitrary-machine evidence, exact wave-24-head execution, evidence
for a later commit, or whole-repository validation evidence. It also does not
upgrade the wave-22 full-pool receipt, which remains self-reported one-machine
local evidence.

**Branch-scoped exact wave-26 hosted full-pool container evidence (D356).**
`.github/workflows/repro-pool-container-w27-exactw26-full.yml` is a separate
push-triggered workflow constrained to the wave-27 worker branch and gated by
the literal commit-message token `[hosted-container-exactw26-full]`. The job
checks out the exact wave-26 integrated head
`537ea1fefc3de9433682fb43659dba851e30799f` rather than the later trigger
commit, builds the image through the harness at that checkout, runs the full
pool with one pool worker under `--network none`, validates the receipt shape,
and requires the `reproduced_full` outcome. GitHub run `48129881420` completed
green at trigger commit `0e8954cff860c945553531e83cd49e90b5231f66`; the receipt
itself names the exact wave-26 reproduction commit and is preserved as
`results/repro/pool_env/container_receipt_w26_hosted_full.json`. The read-only
run/job/artifact-list API observations and deterministic intake binding are
under `results/repro/pool_env/hosted_container_w27_exactw26_full/`. The binding
keeps the trigger commit and reproduction commit distinct and checks the receipt
harness hash against the harness file at the exact reproduction commit. The
wave-26 matrix classifies the row as exact-reference full-pool hosted container
evidence; earlier-reference matrices classify it only as current-input hosted
full-pool evidence where the inputs are unchanged. This is one GitHub-hosted
machine and one image. It is not third-party execution, independent-operator
execution, arbitrary-machine evidence, exact wave-25-head execution, evidence
for a later commit, or whole-repository validation evidence. In particular, it
does not redeem the terminally red exact wave-26 validation evidence. It also
does not upgrade the wave-22 full-pool receipt, which remains self-reported
one-machine local evidence.

**Branch-scoped exact wave-27 hosted full-pool container evidence (D368).**
`.github/workflows/repro-pool-container-w28-exactw27-full.yml` is a separate
push-triggered workflow constrained to the wave-28 worker branch and gated by
the literal commit-message token `[hosted-container-exactw27-full]`. The job
checks out the exact wave-27 integrated head
`758b382ee96fedc8392300fed3824c673b568267` rather than the later trigger
commit, builds the image through the harness at that checkout, runs the full
pool with one pool worker under `--network none`, validates the receipt shape,
and requires the `reproduced_full` outcome. GitHub run `48219549373` completed
green at trigger commit `a579cd62754a8822393e273002431deb34394b92`; the receipt
itself names the exact wave-27 reproduction commit and is preserved as
`results/repro/pool_env/container_receipt_w27_hosted_full.json`. The read-only
run/job/artifact-list API observations and deterministic intake binding are
under `results/repro/pool_env/hosted_container_w28_exactw27_full/`. The binding
keeps the trigger commit and reproduction commit distinct and checks the receipt
harness hash against the harness file at the exact reproduction commit. The
wave-27 matrix classifies the row as exact-reference full-pool hosted container
evidence. Because `scripts/install_tesseract5.sh` and
`tools/repro-pool.Dockerfile` changed between the wave-26 and wave-27 integrated
heads, earlier-reference matrices classify the wave-27 row as historical
full-pool evidence rather than current-input evidence. Input currency is the
harness's recorded input-path comparison, not an audit of every byte the image
build copies. This is one GitHub-hosted machine and one image. It is not
third-party execution, independent-operator
execution, arbitrary-machine evidence, exact wave-26-head execution, evidence
for a later commit, or whole-repository validation evidence. It also does not
upgrade the wave-22 full-pool receipt, which remains self-reported one-machine
local evidence.

**Exact wave-28 local full-pool container evidence (D372).**
One command, `python scripts/repro_pool_container.py run --full --cpus 2
--workers 1`, ran on one cloud machine in a checkout of exact wave-28
integrated head `a7066b25c494e364eba3c0190b08c62b2af612f7`, after the image was
built from that commit by the same harness (`build`). The receipt the harness
wrote is tracked byte for byte as
`results/repro/pool_env/container_receipt_w28_local_full.json`; its outcome,
world counts, image identity, network mode and worker count are read from that
file and from `results/repro/pool_env/container_evidence_matrix_w28.json`, not
restated here. The receipt's runner kind is `local`: no GitHub Actions run, no
run/job/artifact observation and no intake binding exist for it, so it is the
word of the machine that wrote it. The wave-28 matrix classifies the row as
exact-reference full-pool local container evidence; the earlier matrices and
the wave-17 readiness report were regenerated by their owning programs and
classify it by their own input-currency reading. It is not GitHub-hosted
execution, third-party execution, independent-operator execution,
arbitrary-machine evidence, evidence for a later commit, or whole-repository
validation evidence, and it upgrades no earlier receipt.

**Third-party replication readiness (procedure and intake schema, not evidence).**
D271 adds `results/repro/thirdparty_readiness/`, generated by
`scripts/thirdparty_replication_readiness.py` and checked byte-for-byte by its
`check` mode and focused tests. The packet contains independent-clone operator
instructions pinning the wave-19 integrated head as the target, with the
post-target capture/intake tooling used from a separate exact tooling checkout
and never copied into the clean target, a hardware/environment manifest JSON
Schema and template, and an external attestation JSON Schema and template.
`scripts/thirdparty_capture.py` is the capture wrapper named by the procedure:
it writes a raw environment observation without hostname, user name or network
identity, holds a process-lifetime lock, captures one command's output, and
appends fsynced heartbeat/terminal rows. Quiet output is therefore distinguishable
from a dead wrapper; a free lock with no terminal row is interruption evidence,
never a partial pass. The attestation intake validates schema shape, scope
boundaries, artifact hashes, interruption consistency and privacy fields when
the operator supplies files. Its classifications stop at schema-valid but
unverified and untracked; a signature hash is not a verified signature, and no
path emits third-party-evidence promotion. Neither writing nor checking this
packet clones a repository, runs a validation tier, builds an image, starts a
container, regenerates a world or executes a third-party command. No external
attestation exists in the repository.

What is pinned in the image: the base by digest, uv by version, micromamba by
SHA-256, the Tesseract packages by the lock, the Python packages by `uv.lock`.
What is not: the packages `apt-get` installs, the patch version of the Python
uv downloads, the uv installer script. The image is local: it is pushed to no
registry, and a receipt is the word of the machine that wrote it.

**The generator needs FriBiDi, and nothing in the repository said so.** The
first image built from the Dockerfile had the pinned Tesseract and matched no
world of the sample, clean worlds included
(`results/repro/pool_env/container_trial_no_fribidi.log`; a diagnostic log of
an uncommitted tree, not a receipt). The cause is not Tesseract. The Pillow
wheel lays text out with Raqm only if it can load `libfribidi` from the
system; a minimal image has none, Pillow then uses its basic layout, and the
scan PNGs come out with other glyph positions. The Dockerfile now installs
`libfribidi0`, the harness records what Pillow reports inside the container
(`run.in_container.text_layout`) and rejects a reproduction without Raqm. The
D193 probe does not read this: on a machine without FriBiDi it says
`manifest_build` or `not_needed`, and the comparison then fails as a
mismatch, not as a refusal.

**Route C: the hosted workflow.** `.github/workflows/repro.yml` runs
`bash scripts/bootstrap.sh --with-tesseract` and then the validation tiers,
which include `make repro-pool`, on every push to a `hillclimb/**` branch. The
step is `repro_pool_sample` in the uploaded `validation_receipt.json`, whose
`runner` is `github-actions` and whose `tools.tesseract` is the build that
ran. This is the route a third party can check without trusting any machine
of the project.

At the D336 trigger commit `8f7e23f1f43065fb82fa0e6718d68e03e39b50bb`, this
ordinary validation workflow completed red as run `48030397970`. The lane stores
that as exact trigger-commit red validation evidence under
`results/repro/hosted_validation_w25_trigger_red/`, with the two uploaded
validation receipts byte-for-byte and their artifact zip digests recorded from
intake. It is separate from the successful exact wave-24 full-pool container
run: the red validation row is not container reproduction evidence, and the
container row is not validation evidence. Neither row is evidence for the later
commit that preserves both.

At the D342 trigger commit `d154c0685a990535f6da8644fd9e2aeb4981a535`, the same
automatic push wiring started ordinary validation run `48062962719`. Worker-phase
scope for wave 26 forbade broad validation other than the lane's one heavyweight
container execution, so that ordinary run was cancellation-requested immediately
and terminated `cancelled` before producing a validation receipt. It is not green
or red validation evidence and is not used in the container binding. The successful
exact wave-25 container run is separate narrow evidence of container reproduction
only.

At the D356 trigger commit `0e8954cff860c945553531e83cd49e90b5231f66`, the same
automatic push wiring started ordinary validation run `48129881256`. Worker-phase
scope for wave 27 forbade broad validation other than the lane's one heavyweight
container execution, so that ordinary run was cancellation-requested immediately
and terminated `cancelled` before producing a validation receipt. It is not green
or red validation evidence and is not used in the container binding. The successful
exact wave-26 container run is separate narrow evidence of container reproduction
only.

At the D368 trigger commit `a579cd62754a8822393e273002431deb34394b92`, the same
automatic push wiring started ordinary validation run `48219549231`. Worker-phase
scope for wave 28 forbade broad validation other than the lane's one heavyweight
container execution, so that ordinary run was cancellation-requested immediately
and terminated `cancelled` before producing a validation receipt. It is not green
or red validation evidence and is not used in the container binding. The successful
exact wave-27 container run is separate narrow evidence of container reproduction
only.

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

`make repro-pool-container-controls` does the same for the container route
with shell scripts named `docker`: one per preflight verdict, then a refused
host, which must give a refusal receipt, call no `build`, `create` or `start`,
and be rejected when relabelled a reproduction. The D216 controls also reject
the mutable image tag in place of the inspected image id, an unignored extra
source file inside the image, and sample evidence relabelled `reproduced_full`.
No image is built and no container started. `tests/test_repro_pool_container.py`
holds those cases and the tamperings of a container reproduction (network left
on, another commit inside, changed or extra files inside, Pillow without Raqm,
a Tesseract from `PATH`, a hosted label, a sample presented as the whole pool,
and a rewritten claim boundary). The D252 controls and tests additionally accept a
self-consistent v3 GitHub-hosted runner block while rejecting missing run ids,
a mismatched hosted claim, a hosted relabelling of v1/v2 receipts and a local
runner carrying GitHub metadata. `tests/test_repro_pool_execution_packet.py`
holds the D264 packet controls offline: deterministic bytes, shell parsing,
dry-run behaviour, evidence relabelling, moved dispatch refs, scope/outcome or
runner substitution, wrong run ids and inconsistent Actions observations are
rejected without dispatching a workflow, contacting GitHub, starting docker or
regenerating a world. `tests/test_thirdparty_replication_readiness.py` holds the
D271 controls offline with a Python one-liner only: heartbeat capture, a dead
run's interrupted classification, schema-valid-but-unverified attestation
intake, scope exchange, interruption relabelling, hash substitution, privacy
fields and stale packet bytes. It runs no validation tier, docker, Tesseract or
pool world. `tests/test_repro_pool_operator_execution.py` holds the
D273 operator controls offline: the one-command dry runs create nothing, a
synthetic local receipt binds only as local exact-commit sample evidence,
runner/scope/network/image/full-pool substitutions are rejected, the hosted
full scope refuses dispatch without the literal confirmation, and the
committed report/binding/receipt byte relationships are checked without
starting docker or regenerating a world. `tests/test_repro_pool_w20_currenthead_evidence.py`
holds the D286 exact-reference reading offline: the wave-20 packet remains
prepared-only static input, the committed local sample report/binding/receipt
are bound, the matrix classifies the row as exact-reference local sample
container evidence, exact-reference full-pool and third-party absences are required,
and the wave-24 hosted row is required to remain current-input non-exact sample evidence.
`tests/test_repro_pool_w21_currenthead_evidence.py` and
`tests/test_thirdparty_w21_readiness.py` hold the same boundary for D298: exact
wave-21 sample evidence remains local and bounded, the current-target readiness
packet is deterministic preparation only, and no execution, attestation or
third-party evidence is claimed.
`tests/test_repro_pool_w22_currenthead_evidence.py` holds the D310 boundary
offline: the wave-21 sample harvest is never exact wave-22 or full-pool
evidence, the wave-22 full report/binding/receipt are bound as exact local
full-pool evidence, third-party absence is required, and the wave-24 hosted row
remains current-input non-exact sample evidence. No third-party
evidence is claimed. `tests/test_hosted_container_exactw24_full_execution.py` holds the D336
binding boundary offline: the run, job, artifact-list and receipt bytes must
agree, trigger and reproduction commits must stay distinct, and full scope,
GitHub-hosted runner identity, exact image reference, network-off execution,
input currency and non-third-party/non-independent/non-arbitrary-machine
boundaries are all machine-checked without contacting GitHub, starting docker or
regenerating a world. `tests/test_hosted_container_exactw25_full_execution.py`
holds the same boundary for D342 at the exact wave-25 head and additionally
requires the wave-22 local full-pool receipt to remain unupgraded.
`tests/test_hosted_container_exactw26_full_execution.py` holds the same boundary
for D356 at the exact wave-26 head, including the same wave-22 non-upgrade rule.
`tests/test_hosted_container_exactw27_full_execution.py` holds the same boundary
for D368 at the exact wave-27 head, including the same wave-22 non-upgrade rule
and the historical-not-current-input relation at earlier references caused by
the changed container-input files.
`tests/test_thirdparty_execution_proof.py`
holds the D312 synthetic rehearsal boundary: copied capture/intake bytes match
the wave-21 target, a quiet captured one-liner leaves heartbeat and terminal
rows, a dead capture scans as interrupted rather than a partial pass, the
schema fixture is intake-consistent but remains unverified and untracked, scope,
interruption, privacy, independence and hash/tree mutations are rejected, and
tampering with the rehearsal report or journal is detected. The test uses only
scratch files and a Python one-liner; it runs no network, clone, validation,
docker, Tesseract or pool world and creates no external attestation.

## What this does not settle

- The exact wave-18-head, wave-20-head and wave-21-head local container
  samples have now been run and are the bounded D273, D286 and D298 receipts
  named above. The exact wave-22-head local container full pool is the bounded
  D310 receipt named above. None makes another an exact run of a different head,
  and finding 6 of the wave-12 verifier report remains true of the machine and
  tree it described. The D321 hosted row remains sample scope only. D336
  supplies one GitHub-hosted exact wave-24 full-pool container row, D342 one
  GitHub-hosted exact wave-25 full-pool container row, D356 one GitHub-hosted
  exact wave-26 full-pool container row and D368 one GitHub-hosted exact
  wave-27 full-pool container row, but no third-party full-pool container
  run has been executed and none of those hosted rows is independent-operator,
  arbitrary-machine or later-commit evidence. The D336 row is not exact
  wave-23-head execution, the D342 row is not exact wave-24-head execution,
  the D356 row is not exact wave-25-head execution and the D368 row is not
  exact wave-26-head execution. The wave-22 full-pool receipt remains
  self-reported one-machine local evidence.
- The validation workflow does not call `repro-pool-receipt`. Hosted validation
  evidence of the pool sample is still the `repro_pool_sample` step of the
  `scripts/ci_validate.py` receipt; the D321, D336, D342, D356 and D368 rows are separate hosted
  container evidence.
- Each container receipt is one run on one machine, at the commit it names;
  the tracked receipts include local rows, the D321 GitHub-hosted sample row,
  the D336 GitHub-hosted exact wave-24 full row, the D342 GitHub-hosted exact
  wave-25 full row, the D356 GitHub-hosted exact wave-26 full row and the D368
  GitHub-hosted exact wave-27 full row.
  A sample receipt is not every world, and no
  container receipt is a statement about a later commit;
  `make repro-pool-container-check` prints which inputs changed since and
  refuses to call current-input evidence exact final-head evidence. The w16
  matrix makes the distinction machine-readable against the wave-16 reference:
  exact-reference sample evidence exists there, while exact-reference full-pool
  and third-party container evidence remain absent and the D321 row is current-input hosted
  sample evidence rather than exact-reference execution. The w17 matrix applies the
  same rules at the wave-17 integration head, where the sample/full hosted rows
  are current-input but not exact-reference. The w20 matrix applies them at the
  wave-20 integration head, where the D286 row is exact-reference local sample
  evidence. The w21 matrix applies them at the wave-21 integration head, where
  the D298 row is exact-reference local sample evidence and exact-reference
  full-pool and third-party absences remain. The w22 matrix applies them at the wave-22
  integration head, where the D310 row is exact-reference local full-pool
  evidence and the third-party absence remains. At every earlier reference whose
  inputs are unchanged, the D321 row is current-input hosted sample evidence
  only and the D336/D342/D356 rows are current-input hosted full evidence only; none is
  exact evidence of those references. The D368 row is not current-input evidence
  at those earlier references because `scripts/install_tesseract5.sh` and
  `tools/repro-pool.Dockerfile` changed at the wave-27 head. The w24 matrix applies the same rules at
  the wave-24 integration head, where the D336 row is exact-reference hosted
  full-pool evidence, the D342/D356 rows are current-input non-exact hosted full-pool
  evidence and third-party absence remains. The w25 matrix applies them at the
  wave-25 integration head, where the D342 row is exact-reference hosted
  full-pool evidence, the D356 row is current-input non-exact hosted full-pool
  evidence and third-party absence remains. The w26 matrix applies them at the
  wave-26 integration head, where the D356 row is exact-reference hosted
  full-pool evidence, the D368 row is historical non-exact hosted full-pool
  evidence and third-party absence remains. The w27 matrix applies them at the
  wave-27 integration head, where the D368 row is exact-reference hosted
  full-pool evidence, the D356 row is historical non-exact hosted full-pool
  evidence and third-party absence remains.
  The local images remain on their own machines and in no registry; the D321,
  D336, D342, D356 and D368 hosted images were ephemeral GitHub-runner images, not published images.
  A full-pool container reproduction is claimed only where a
  tracked receipt has outcome `reproduced_full`; at this writing those are the
  exact wave-22 local row, the exact wave-24 GitHub-hosted row, the exact
  wave-25 GitHub-hosted row, the exact wave-26 GitHub-hosted row and the exact
  wave-27 GitHub-hosted row. The D252 readiness artifact
  keeps the remaining absences visible at the wave-17 integration head while
  recording that the full-pool procedure is wired but unexecuted there and
  that the manual hosted workflow itself remains unexecuted wiring. The D264 packet itself remains `prepared_not_executed` and
  contains no receipt. D273 and D286 have preserved local sample
  artifacts bound to their exact packets; those artifacts remain local sample
  evidence only. The D271 third-party packet and the D298 wave-21 current-target
  packet make the missing third-party route submittable and intake-checkable,
  but both are still readiness only: no independent operator has run one here
  and no external attestation exists. D312's scratch rehearsal proves only the
  capture/intake control mechanics with synthetic fixtures; it is neither the
  missing independent execution nor evidence that an operator exists.
- The D193 probe does not read Pillow's text layout, so a machine without
  FriBiDi is not refused by `make repro-pool`; it gets a mismatch on every
  world. Only the container harness reads it.
- `make fresh-clone-check`, the hosted workflow and the validation tiers do
  not call the container execution targets. Offline container receipt,
  readiness and execution-packet checks are aggregated in the lane receipt
  tier, but that tier executes no image, no manual dispatch and no pool world.
