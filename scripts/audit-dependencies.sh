#!/usr/bin/env bash
# Audit isolated installs of the project lock (both scopes by default). UV_PYTHON selects the interpreter.
set -euo pipefail

report_dir=${1:-.}
mkdir -p "$report_dir"
report_dir="$(cd "$report_dir" && pwd)"
cd "$(dirname "$0")/.."

audit_env="$(mktemp -d)"
trap 'rm -rf "$audit_env"' EXIT
case "${AUDIT_SCOPE:-both}" in
  both) scopes=(runtime dev); UV_PROJECT_ENVIRONMENT="$audit_env/runtime" uv sync --locked --no-dev ;;
  dev) scopes=(dev) ;;
  *) echo "Invalid audit scope: $AUDIT_SCOPE" >&2; exit 1 ;;
esac
UV_PROJECT_ENVIRONMENT="$audit_env/dev" uv sync --locked --dev

status=0
for scope in "${scopes[@]}"; do
  interpreter="$audit_env/$scope/bin/python"
  version="$("$interpreter" -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')"
  expected="${AUDIT_EXPECTED_PYTHON:-${UV_PYTHON:-}}"
  if [[ "$expected" =~ ^[0-9]+\.[0-9]+$ && "$version" != "$expected" ]]; then
    echo "Expected Python $expected, got Python $version in $scope" >&2
    exit 1
  fi
  if [[ "$expected" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    actual="$("$interpreter" -c 'import platform; print(platform.python_version())')"
    [[ "$actual" == "$expected" ]] || { echo "Expected Python $expected, got $actual in $scope" >&2; exit 1; }
  fi
  packages="$("$interpreter" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')"
  echo "Auditing $scope dependencies on Python $version"
  "$audit_env/dev/bin/pip-audit" --path "$packages" --format json \
    --output "$report_dir/pip-audit-$scope.json" || status=1
done
exit "$status"
