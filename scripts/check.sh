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
docs_tmp=""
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
    if [[ -n "$docs_tmp" ]]; then rm -rf "$docs_tmp"; fi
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
run "Dependency sync ($mode)" uv sync --all-packages --extra dev --extra docs "$mode"
run "Ruff lint" uv run --no-sync ruff check .
run "Ruff format" uv run --no-sync ruff format --check .
run "MLflow compatibility (floor, latest 2.x, latest 3.x)" uv run --no-sync python scripts/check_mlflow.py
run "Root pytest (tests/)" uv run --no-sync python -m pytest tests -v --tb=short
run "SDK pytest (mlflow-lens/tests/)" uv run --no-sync python -m pytest -c mlflow-lens/pyproject.toml mlflow-lens/tests -v --tb=short
# Keep generated gallery files and the built site outside the working tree.
current="Docs staging"
docs_tmp=$(mktemp -d "${TMPDIR:-/tmp}/model-landscape-docs.XXXXXX")
repo_root=$PWD
python_bin=$(uv run --no-sync python -c 'import sys; print(sys.executable)')
cp -R docs "$docs_tmp/docs"
cp mkdocs.yml "$docs_tmp/mkdocs.yml"
mkdir "$docs_tmp/mlflow-lens"
cp -R mlflow-lens/src "$docs_tmp/mlflow-lens/src"
# Include Markdown sources referenced by docs plugins or relative links.
cp ./*.md "$docs_tmp/"
cp mlflow-lens/*.md "$docs_tmp/mlflow-lens/"
cd "$docs_tmp"
run "Gallery generation" "$python_bin" docs/_build_gallery.py
run "Strict docs build" "$python_bin" -m mkdocs build --strict
cd "$repo_root"
