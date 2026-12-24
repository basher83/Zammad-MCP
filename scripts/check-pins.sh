#!/usr/bin/env bash
# Check that every tool version comes from mise.toml (the pins gate).
#
# Usage:
#   scripts/check-pins.sh     # run from anywhere inside the repository
#
# Runs as the `version-pins` pre-commit hook and in `scripts/validate.sh`
# (lint, dev, release), so a commit and CI apply the same rules. Each failure
# prints what is wrong, why the rule exists and what to do instead, for
# readers, often agents, that have not read AGENTS.md. Background: #387.
#
# Reads the committed state: the git index for .python-version, and the
# files in the working tree for everything else. Exits 1 on any failure.

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

status=0

# Print a failure with its reason and remedy, and mark the run as failed.
fail() {
  local what="$1" why="$2" instead="$3"
  printf '❌ pins: %s\n   Why: %s\n   Instead: %s\n' "$what" "$why" "$instead"
  status=1
}

# Print the exact version string that mise.toml [tools] sets for one tool.
mise_pin() { sed -n "s/^$1 = \"\(.*\)\"$/\1/p" mise.toml; }

# Print "<tool><TAB><version>" for every entry in mise.toml [tools].
tool_entries() {
  awk '
    /^\[tools\]/ { on = 1; next }
    /^\[/ { on = 0 }
    on && /^[^#[:space:]][^=]*=/ {
      value = $0; sub(/^[^=]*= */, "", value); gsub(/"/, "", value)
      print $1 "\t" value
    }
  ' mise.toml
}

# Print the version that mise.lock records for one tool.
lock_version() {
  awk -v table="[[tools.$1]]" '
    $0 == table { found = 1; next }
    found && /^version = / { gsub(/"/, "", $3); print $3; exit }
  ' mise.lock
}

# Fail when .python-version is in the git index.
check_python_version_file() {
  [ -z "$(git ls-files .python-version)" ] && return 0
  fail ".python-version is tracked in git." \
    "It is a second Python pin that uv reads whenever UV_PYTHON is unset. It made 'uv run' replace every CI matrix leg's interpreter with the pinned 3.13, so 3.10 to 3.12 went untested (#387)." \
    "Change python in mise.toml [tools]. mise points uv at that Python through UV_PYTHON. Remove the file with 'git rm --cached .python-version'."
}

# Print the workflow files that use setup-uv or setup-python; return 2 when the scan fails.
# find + plain grep -lE instead of grep -r --include: BusyBox grep (Alpine-based CI
# runners) has no --include and would exit 2 on every run.
find_setup_steps() {
  local list file rc=0
  local files=()
  list="$(find .github/workflows -type f \( -name '*.yml' -o -name '*.yaml' \))" || return 2
  [ -z "$list" ] && return 0
  while IFS= read -r file; do files+=("$file"); done <<<"$list"
  grep -lE "uses:[[:space:]]*[\"']?(astral-sh/setup-uv|actions/setup-python)@" "${files[@]}" || rc=$?
  [ "$rc" -le 1 ] || return 2
}

# Fail when a workflow installs uv or Python outside mise, or when the scan itself fails.
check_workflows() {
  local found rc=0
  if [ ! -d .github/workflows ]; then
    fail "cannot scan .github/workflows: directory is missing." \
      "A scan that did not run must not count as a pass." \
      "Restore .github/workflows before running validation."
    return
  fi
  found="$(find_setup_steps)" || rc=$?
  if [ "$rc" -ne 0 ]; then
    fail "cannot scan .github/workflows (find or grep failed; the error is printed above)." \
      "A scan that did not run must not count as a pass." \
      "Fix the reported error, for example an unreadable .github/workflows directory."
    return
  fi
  [ -z "$found" ] && return 0
  fail "a workflow installs uv or Python with setup-uv or setup-python: ${found//$'\n'/ }" \
    "CI must install the same tools as local setup, from mise.toml. Separate install steps carry their own version pins, which drift (#387)." \
    "Use jdx/mise-action as in .github/workflows/tests.yml. A job that needs another Python sets UV_PYTHON, as the tests matrix does."
}

# Fail unless the [env] section of mise.toml points UV_PYTHON at the mise Python.
check_uv_python_env() {
  awk -v want='UV_PYTHON = { value = "{{ tools.python.path }}", tools = true }' '
    /^\[/ { in_env = ($0 == "[env]") }
    in_env && $0 == want { found = 1 }
    END { exit !found }
  ' mise.toml && return 0
  fail "mise.toml [env] does not set UV_PYTHON to the mise Python." \
    "Without it, uv picks any interpreter that matches requires-python, so local runs stop using the pinned Python." \
    "Keep this exact line in [env]: UV_PYTHON = { value = \"{{ tools.python.path }}\", tools = true }"
}

# Fail when a [tools] entry is not an exact X.Y.Z version.
check_exact_versions() {
  local loose
  loose="$(tool_entries | awk -F '\t' '$2 !~ /^[0-9]+\.[0-9]+\.[0-9]+([-+][0-9A-Za-z.-]+)?$/ { print $1 "=" $2 }')"
  [ -z "$loose" ] && return 0
  fail "mise.toml [tools] has versions that are not exact: ${loose//$'\n'/ }" \
    "\"latest\" or a prefix such as \"2\" resolves to different releases on different days, locally and in CI." \
    "Pin an exact X.Y.Z version. Renovate proposes updates for it."
}

# Fail when mise.lock is missing or does not record every [tools] version.
check_lockfile() {
  local tool want got
  if [ ! -f mise.lock ]; then
    fail "mise.lock is missing." \
      "jdx/mise-action installs with --locked only when mise.lock exists, so CI would stop verifying checksums." \
      "Run 'mise lock' and commit mise.lock."
    return
  fi
  while IFS=$'\t' read -r tool want; do
    got="$(lock_version "$tool")"
    [ "$want" = "$got" ] && continue
    fail "mise.lock records $tool '${got:-nothing}', but mise.toml pins '$want'." \
      "Installs with --locked (CI, and 'mise install --locked' locally) fail on a lockfile that does not match mise.toml." \
      "Run 'mise lock' and commit mise.lock with the mise.toml change."
  done < <(tool_entries)
}

# Keep environment sync on the mise toolchain without a second uv pin.
check_uv_sync_hook() {
  if grep -q 'astral-sh/uv-pre-commit' .pre-commit-config.yaml; then
    fail "the remote uv-pre-commit hook adds a second uv pin." \
      "A separate uv version can drift from mise.toml and stall automated updates (#402)." \
      "Remove the remote hook and keep the local mise-backed uv-sync hook."
  fi
  # Check the canonical hook block, not matching lines in other hooks.
  # Keep this dependency-free: the gate also runs before a venv is available.
  awk '
    BEGIN {
      want["entry:"] = "        entry: mise exec -- uv sync --no-active --locked"
      want["language:"] = "        language: system"
      want["always_run:"] = "        always_run: true"
      want["pass_filenames:"] = "        pass_filenames: false"
      want["stages:"] = "        stages: [post-checkout, post-merge, post-rewrite]"
    }
    # Normalize simple plain/quoted repository and hook names, including inline comments.
    function scalar(line, q) {
      sub(/^[^:]*:[[:space:]]*/, "", line)
      sub(/[[:space:]]+#.*$/, "", line); sub(/[[:space:]]+$/, "", line)
      q = substr(line, 1, 1)
      if ((q == "\"" || q == "\047") && substr(line, length(line), 1) == q)
        line = substr(line, 2, length(line) - 2)
      return line
    }
    /^  - repo[[:space:]]*:/ { in_local = (scalar($0) == "local"); in_hook = 0 }
    /^      - id[[:space:]]*:/ {
      in_hook = in_local && (scalar($0) == "uv-sync")
      if (in_hook) hooks++
    }
    in_hook && /^        [^[:space:]]/ && ($1 in want) {
      seen[$1]++
      if ($0 != want[$1]) bad = 1
    }
    END {
      for (key in want) if (seen[key] != 1) bad = 1
      exit (hooks != 1 || bad)
    }
  ' .pre-commit-config.yaml && return 0
  fail "the local uv-sync hook must use the mise-pinned uv and required hook settings." \
    "Checkout, merge, and rebase need to sync .venv even with no changed files and without passing filenames to uv." \
    "Keep one local uv-sync hook with entry: mise exec -- uv sync --no-active --locked, language: system, always_run: true, pass_filenames: false, and stages: [post-checkout, post-merge, post-rewrite]."
}

# Run every check, then print the shared reminder and exit 1 on any failure.
main() {
  local uv
  uv="$(mise_pin uv)"
  if [ -z "$uv" ] || [ -z "$(mise_pin python)" ]; then
    fail "cannot read the python and uv pin from mise.toml [tools]." \
      "mise.toml is the only source of tool versions; every other check compares against it." \
      "Keep exact 'python = \"X.Y.Z\"' and 'uv = \"X.Y.Z\"' lines in [tools]."
  fi
  check_uv_sync_hook
  check_lockfile
  check_python_version_file
  check_workflows
  check_uv_python_env
  check_exact_versions
  if [ "$status" -ne 0 ]; then
    echo "   Do not weaken or bypass this check to get a commit through. Rules: AGENTS.md \"Version pins and gates\"."
    exit 1
  fi
  echo "📌 pins: python $(mise_pin python) and uv $uv come only from mise.toml and mise.lock"
}

main
