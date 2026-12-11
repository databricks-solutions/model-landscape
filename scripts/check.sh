#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mode=--locked
case "${1:-}" in
    --frozen) mode=--frozen; shift ;;
    --help|-h) echo "Usage: scripts/check.sh [--frozen]"; exit 0 ;;
esac
if (( $# )); then
    echo "Usage: scripts/check.sh [--frozen]" >&2
    exit 2
fi
results=()
current=""
summary() {
    status=$?
    echo
    echo "Check summary:"
    for result in ${results[@]+"${results[@]}"}; do echo "$result"; done
    if (( status != 0 )); then
        echo "FAIL: $current (exit $status; remaining checks did not run)"
    else
        echo "PASS: all checks"
    fi
    exit "$status"
}
trap summary EXIT
run() {
    current=$1
    shift
    echo "=== $current ==="
    "$@"
    results+=("PASS: $current")
}
run "Dependency sync ($mode)" uv sync --all-packages --extra dev "$mode"
run "Ruff lint" uv run --no-sync ruff check .
run "Ruff format" uv run --no-sync ruff format --check .
run "MLflow compatibility (floor, latest 2.x, latest 3.x)" uv run --no-sync python scripts/check_mlflow.py
run "Root pytest (tests/)" uv run --no-sync python -m pytest tests -v --tb=short
run "SDK pytest (mlflow-lens/tests/)" uv run --no-sync python -m pytest -c mlflow-lens/pyproject.toml mlflow-lens/tests -v --tb=short
run "API reference up to date" uv run --no-sync python scripts/build_api_docs.py --check
