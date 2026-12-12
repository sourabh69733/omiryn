#!/usr/bin/env bash
# scripts/check.sh: the one gate for this project.
# It follows the devkit gate contract (docs/gate-contract.md in devkit).
#
#   scripts/check.sh          full check: lint, types, tests, build
#   scripts/check.sh --fast   fast check: lint, types, tests on changed files
#   scripts/check.sh --since main
#                             fast check that also sees files changed in
#                             commits since this branch left main
#
# Exit code: 0 pass, 1 fail, 2 usage error.
#
# Fill in the four stage functions below. Leave the rest as it is, so the
# gate works the same way in every project.

# ===========================================================================
# FILL IN: the four stages.
#
# Each stage runs in its own subshell, from the project root, with `set -e`
# and `pipefail`, so any failing command fails the stage.
#   "$@"          the changed files in fast mode (can be empty); empty in full mode
#   $CHECK_MODE   "full" or "fast"
#   skip          ends the stage as SKIP
#
# Helpers for a stage with several commands (all optional):
#   step CMD...   runs one command. If it fails, the stage goes on to the next
#                 command, so one run shows every problem; the stage still
#                 ends FAIL. Each step runs in its own subshell.
#   finish        the last line of a stage that uses `step`: SKIP when no step
#                 ran, FAIL when one failed, else PASS.
#   changed PATTERN...
#                 true in full mode. In fast mode, true when a changed file
#                 matches one of the shell patterns, like '*.py' or 'web/*'.
#                 Use it as `if changed ...; then step ...; fi`.
#
# Watch out: under `set -e` and `pipefail`, a `grep` that finds nothing fails
# the stage with no message. Add `|| true` where no match is fine.
#
# Omiryn: Python backend (src/, tests/, scripts/) and four Vite apps (apps/).
# Full mode checks everything. Fast mode only runs what the changed files
# point to:
#   *.py                      ruff on those files
#   apps/web/                 web:check, web:test
#   apps/admin/               admin:check, admin:test
#   apps/feedback/src/        feedback:check
#   apps/feedback/worker/     feedback:worker:check, feedback:worker:test
#   package.json, lock file   every app check and test
#   Python files              the tests they point to (see pick_python_tests)
# ===========================================================================

# Tools come from the project's .venv when it exists, else from PATH.
ruff_cmd() { if [ -x .venv/bin/ruff ]; then .venv/bin/ruff "$@"; else ruff "$@"; fi; }
python_cmd() { if [ -x .venv/bin/python ]; then .venv/bin/python "$@"; else python3 "$@"; fi; }

# pick_python_tests FILE...: prints the pytest files the changed files point
# to, one per line, or ALL when the whole suite must run.
#   tests/test_*.py                         that file
#   tests/conftest.py, pyproject.toml,
#   requirements.txt, other files in src/   ALL
#   a .py file in src/, scripts/ or api/    test files that import it by name,
#                                           and test files named after it;
#                                           if none, test files that name its
#                                           package, then the parent package;
#                                           ALL when still none
# It only follows direct imports, so the full run stays the real check.
pick_python_tests() {
  local f mod pkg stem hits
  for f in "$@"; do
    case "$f" in
      tests/test_*.py) echo "$f" ;;
      tests/conftest.py | pyproject.toml | requirements.txt) echo ALL ;;
      src/*.py | scripts/*.py | api/*.py)
        mod=${f#src/}
        mod=${mod%.py}
        mod=${mod%/__init__}
        mod=$(printf '%s' "$mod" | tr / .)
        stem=${mod##*.}
        pkg=""
        [ "$stem" != "$mod" ] && pkg=${mod%.*}
        hits=$(
          {
            grep -lwF "$mod" tests/test_*.py
            if [ -n "$pkg" ]; then
              grep -lE "^[[:space:]]*from ${pkg//./\\.} import (.*[^A-Za-z0-9_])?${stem}([^A-Za-z0-9_]|\$)" tests/test_*.py
            fi
            ls tests/test_*"$stem"*.py
          } 2>/dev/null | LC_ALL=C sort -u
        ) || true # no match is not an error here
        # None: try the package around it, then its parent, and so on.
        while [ -z "$hits" ] && [ -n "$pkg" ]; do
          printf '==> no test names %s, trying %s\n' "$mod" "$pkg" >&2
          mod=$pkg
          hits=$(grep -lwF "$mod" tests/test_*.py 2>/dev/null | LC_ALL=C sort -u) || true
          case "$pkg" in *.*) pkg=${pkg%.*} ;; *) pkg="" ;; esac
        done
        if [ -n "$hits" ]; then
          printf '%s\n' "$hits"
        else
          printf '==> no test names %s, so all tests run\n' "$f" >&2
          echo ALL
        fi
        ;;
      src/*) echo ALL ;;
    esac
  done
}

stage_lint() {
  if [ "$CHECK_MODE" = full ]; then
    step ruff_cmd check .
  else
    py_files=()
    for f in "$@"; do
      case "$f" in *.py) py_files+=("$f") ;; esac
    done
    if [ ${#py_files[@]} -gt 0 ]; then step ruff_cmd check "${py_files[@]}"; fi
  fi
  if changed 'apps/admin/*' package.json package-lock.json; then
    step npm run -s admin:check
  fi
  if changed 'apps/feedback/worker/*' package.json package-lock.json; then
    step npm run -s feedback:worker:check
  fi
  finish
}

stage_types() {
  # Python has no type checker set up; only the TypeScript apps are checked.
  if changed 'apps/web/*' package.json package-lock.json; then
    step npm run -s web:check
  fi
  if changed 'apps/feedback/src/*' apps/feedback/tsconfig.json package.json package-lock.json; then
    step npm run -s feedback:check
  fi
  finish
}

stage_tests() {
  # A private test database for this run, so two runs in the shared checkout
  # never clash. Its file name must hold "test", or the app will not reset it.
  db_dir=$(mktemp -d "${TMPDIR:-/tmp}/omiryn-check.XXXXXX")
  trap 'rm -rf "$db_dir"' EXIT
  OMIRYN_TEST_DATABASE_URL="sqlite:///$db_dir/check_test.db"
  export OMIRYN_TEST_DATABASE_URL

  if [ "$CHECK_MODE" = full ]; then
    step python_cmd -m pytest -q -p no:cacheprovider
  else
    pick_python_tests "$@" >"$db_dir/picked"
    if grep -qx ALL "$db_dir/picked"; then
      step python_cmd -m pytest -q -p no:cacheprovider
    elif [ -s "$db_dir/picked" ]; then
      tests=()
      while IFS= read -r t; do tests+=("$t"); done < <(LC_ALL=C sort -u "$db_dir/picked")
      step python_cmd -m pytest -q -p no:cacheprovider "${tests[@]}"
    fi
  fi
  if changed 'apps/web/*' package.json package-lock.json; then
    step npm run -s web:test
  fi
  if changed 'apps/admin/*' package.json package-lock.json; then
    step npm run -s admin:test
  fi
  if changed 'apps/feedback/worker/*' package.json package-lock.json; then
    step npm run -s feedback:worker:test
  fi
  finish
}

stage_build() {
  # Builds the four apps into apps/*/dist, which git ignores.
  step npm run -s build
  finish
}

# ===========================================================================
# The gate itself. No need to edit below this line.
# ===========================================================================

usage() {
  cat <<'EOF'
Usage: scripts/check.sh [--fast | --since <ref>]

  (no flag)      full check: lint, types, tests, build
  --fast         fast check: lint, types, tests on changed files; build skipped
                 (changed: staged, unstaged and untracked files)
  --since <ref>  fast check that also counts files changed in commits since
                 the merge base of <ref> and HEAD
  -h, --help     show this help

Exit code: 0 pass, 1 fail, 2 usage error.
EOF
}

usage_error() {
  printf 'check.sh: %s\n\n' "$1" >&2
  usage >&2
  exit 2
}

mode=full
since=""
while [ $# -gt 0 ]; do
  case "$1" in
    --fast) mode=fast ;;
    --since)
      case "${2:-}" in
        "" | -*) usage_error "--since needs a git ref, for example: --since main" ;;
      esac
      since=$2
      mode=fast
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *) usage_error "unknown argument: $1" ;;
  esac
  shift
done

# The project root is the folder above this script's folder.
script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd) || exit 1
root=$(cd "$script_dir/.." && pwd) || exit 1
cd "$root" || exit 1

in_git=0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 && in_git=1

# --since: find where this work left <ref>, before any stage runs.
since_base=""
if [ -n "$since" ] && [ "$in_git" -eq 1 ]; then
  git rev-parse --verify --quiet "$since^{commit}" >/dev/null ||
    usage_error "--since: git cannot find the ref '$since'"
  since_base=$(git merge-base "$since" HEAD 2>/dev/null) ||
    usage_error "--since: '$since' and HEAD have no commit in common"
fi

CHECK_MODE=$mode
export CHECK_MODE

work_dir=$(mktemp -d "${TMPDIR:-/tmp}/check.XXXXXX") || exit 1
trap 'rm -rf "$work_dir"' EXIT
skip_marker="$work_dir/skip"
step_ran_marker="$work_dir/step-ran"
step_failed_marker="$work_dir/step-failed"

# Called by a stage to end it as SKIP.
skip() {
  : >"$skip_marker"
  exit 0
}

# step CMD...: runs one command of a stage, notes a failure and goes on.
# The command runs in a subshell with `set -e`, so a failing line inside a
# shell function fails the step too. A noted failure fails the stage even if
# the stage never calls `finish`.
step() {
  : >"$step_ran_marker"
  printf -- '--> %s\n' "$*"
  case $- in
    *e*) step_errexit=1 ;;
    *) step_errexit=0 ;;
  esac
  set +e
  (
    set -e
    "$@"
  )
  step_rc=$?
  if [ "$step_errexit" -eq 1 ]; then set -e; fi
  if [ "$step_rc" -ne 0 ]; then
    : >"$step_failed_marker"
    printf -- '--> failed (exit %d): %s\n' "$step_rc" "$*"
  fi
  return 0
}

# finish: ends a stage that uses `step`. SKIP when no step ran, FAIL when a
# step failed, else PASS.
finish() {
  if [ ! -e "$step_ran_marker" ]; then skip; fi
  if [ -e "$step_failed_marker" ]; then return 1; fi
  return 0
}

# changed PATTERN...: true in full mode. In fast mode, true when a changed
# file matches one of the shell patterns.
changed() {
  if [ "$CHECK_MODE" = full ]; then return 0; fi
  local file pattern
  for file in ${changed_files[@]+"${changed_files[@]}"}; do
    for pattern in "$@"; do
      # shellcheck disable=SC2254 # the pattern is meant to match
      case "$file" in $pattern) return 0 ;; esac
    done
  done
  return 1
}

# Fast mode: staged, unstaged and untracked files that still exist, plus
# with --since, files changed in commits since the merge base.
changed_files=()
if [ "$mode" = fast ]; then
  if [ "$in_git" -eq 1 ]; then
    while IFS= read -r -d '' file; do
      [ -e "$file" ] && changed_files+=("$file")
    done < <(
      {
        git diff --name-only --relative -z
        git diff --cached --name-only --relative -z
        git ls-files --others --exclude-standard -z
        if [ -n "$since_base" ]; then
          git diff --name-only --relative -z "$since_base" HEAD
        fi
      } 2>/dev/null | LC_ALL=C sort -z -u
    )
    printf '==> fast mode%s: %d changed file(s)\n' "${since:+ since $since}" "${#changed_files[@]}"
  else
    printf '==> fast mode: not a git repo, no changed files\n'
  fi
fi

summary=""
any_fail=0
any_pass=0

record() { # record <stage> <PASS|FAIL|SKIP> <seconds>
  summary="${summary}check: $1 $2 $3s
"
  case "$2" in
    PASS) any_pass=1 ;;
    FAIL) any_fail=1 ;;
  esac
}

run_stage() { # run_stage <stage>
  stage=$1
  printf '==> %s\n' "$stage"
  rm -f "$skip_marker" "$step_ran_marker" "$step_failed_marker"
  start=$(date +%s)
  (
    set -e -o pipefail
    "stage_$stage" ${changed_files[@]+"${changed_files[@]}"}
  )
  rc=$?
  seconds=$(($(date +%s) - start))
  if [ "$rc" -ne 0 ] || [ -e "$step_failed_marker" ]; then
    record "$stage" FAIL "$seconds"
  elif [ -e "$skip_marker" ]; then
    record "$stage" SKIP "$seconds"
  else
    record "$stage" PASS "$seconds"
  fi
}

run_stage lint
run_stage types
run_stage tests
if [ "$mode" = fast ]; then
  printf '==> build (skipped in fast mode)\n'
  record build SKIP 0
else
  run_stage build
fi

result=PASS
if [ "$any_fail" -eq 1 ]; then
  result=FAIL
elif [ "$mode" = full ] && [ "$any_pass" -eq 0 ]; then
  printf '==> no stage ran: fill in the stages in scripts/check.sh\n'
  result=FAIL
fi

printf '\n%s' "$summary"
printf 'check: RESULT %s (%s)\n' "$result" "$mode"
[ "$result" = PASS ]
