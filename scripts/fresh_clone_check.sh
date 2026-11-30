#!/usr/bin/env bash
# End-to-end fresh-clone check: clone a commit into an empty directory and run
# what the docs tell a newcomer to run, in that order, with nothing inherited
# from the working tree (no .venv, no .tools, no generated pool).
#
#   bash scripts/fresh_clone_check.sh [--ref <commit-ish>] [--out report.json] [--full-pool] [--keep]
#
# Steps: bootstrap (locked uv env + pinned Tesseract 5), make validate,
# make repro-v22 (rebuild must be byte-identical), make repro-pool (regenerated
# world hashes must equal the committed manifests; --full-pool does all 270).
# The first failing step stops the run; the report lists every step attempted
# with its exit code, so a partial run cannot be read as a pass.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
REF=HEAD; OUT=""; FULL=0; KEEP=0
while [ $# -gt 0 ]; do
  case "$1" in
    --ref) REF=$2; shift 2 ;;
    --out) OUT=$2; shift 2 ;;
    --full-pool) FULL=1; shift ;;
    --keep) KEEP=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
SHA=$(git -C "$ROOT" rev-parse "$REF^{commit}") || exit 2
WORK=$(mktemp -d "${TMPDIR:-/tmp}/malha-fresh-XXXXXX")
CLONE=$WORK/malha
STEPS=$WORK/steps.tsv
: > "$STEPS"
echo "fresh clone of $SHA in $CLONE"
# one commit, no history: what `git clone --depth 1` of that commit would give
GITDIR=$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir)
git init -q "$CLONE" || exit 2
git -C "$CLONE" -c protocol.file.allow=always fetch -q --depth 1 "file://$GITDIR" "$SHA" 2>/dev/null \
  || git -C "$CLONE" fetch -q "file://$GITDIR" "$SHA" || exit 2
git -C "$CLONE" checkout -q --detach FETCH_HEAD || exit 2
cd "$CLONE"
# the caller's tool choices must not leak into the clone
unset MALHA_TESSERACT_CMD VIRTUAL_ENV

step() {  # name, command...
  local name=$1; shift
  local t0=$SECONDS
  echo "== $name: $*"
  "$@" > "$WORK/$name.log" 2>&1
  local rc=$?
  printf '%s\t%s\t%s\t%s\n' "$name" "$rc" "$((SECONDS - t0))" "$*" >> "$STEPS"
  tail -3 "$WORK/$name.log" | sed 's/^/   /'
  return $rc
}

RC=0
step bootstrap bash scripts/bootstrap.sh --with-tesseract \
  && step validate make validate \
  && step repro_v22 make repro-v22 \
  && if [ $FULL -eq 1 ]; then step repro_pool_full make repro-pool-full
     else step repro_pool_sample make repro-pool; fi \
  || RC=1

REPORT=$(SHA=$SHA RC=$RC STEPS=$STEPS CLONE=$CLONE python3 - <<'PY'
import json, os, platform, subprocess
steps = []
for line in open(os.environ["STEPS"]):
    name, rc, secs, cmd = line.rstrip("\n").split("\t")
    steps.append({"step": name, "command": cmd, "exit_code": int(rc), "seconds": int(secs)})
def out(*a):
    return subprocess.run(a, capture_output=True, text=True, cwd=os.environ["CLONE"]).stdout.strip()
py = os.path.join(os.environ["CLONE"], ".venv", "bin", "python")
tess = os.path.join(os.environ["CLONE"], ".tools", "tesseract5", "bin", "tesseract")
print(json.dumps({
    "what": "fresh clone -> bootstrap -> validate -> rebuild byte-identity -> pool hash check",
    "commit": os.environ["SHA"],
    "platform": platform.platform(),
    "uv": out("uv", "--version"),
    "python": out(py, "-V") if os.path.exists(py) else None,
    "tesseract": (out(tess, "--version").splitlines() or [None])[0] if os.path.exists(tess) else None,
    "steps": steps,
    "all_steps_passed": os.environ["RC"] == "0" and len(steps) == 4,
}, indent=1))
PY
)
echo "$REPORT"
if [ -n "$OUT" ]; then mkdir -p "$(dirname "$ROOT/$OUT")"; echo "$REPORT" > "$ROOT/$OUT"; fi
if [ $RC -ne 0 ]; then echo "fresh_clone_check: FAIL — logs in $WORK" >&2
elif [ $KEEP -eq 0 ]; then rm -rf "$WORK"; fi
exit $RC
