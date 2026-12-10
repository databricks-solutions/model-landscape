#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

usage() {
    echo "Usage: scripts/deploy_docs.sh [--dry-run] [--remote <name-or-url>]"
}

dry_run=0
remote=origin
while (( $# )); do
    case "$1" in
        --dry-run) dry_run=1; shift ;;
        --remote)
            if (( $# < 2 )) || [[ -z "$2" || "$2" == -* ]]; then
                usage >&2
                exit 2
            fi
            remote=$2
            shift 2
            ;;
        --help|-h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done

repo_root=$PWD
if (( ! dry_run )); then
    if [[ -n "$(git status --porcelain --untracked-files=normal)" ]]; then
        echo "Refusing to publish docs with uncommitted changes; commit or stash them first." >&2
        exit 1
    fi
    branch=$(git branch --show-current)
    if [[ "$branch" != dev ]]; then
        echo "Warning: publishing docs from ${branch:-detached HEAD}; expected dev." >&2
    fi
fi
docs_tmp=$(mktemp -d "${TMPDIR:-/tmp}/model-landscape-publish.XXXXXX")
trap 'rm -rf "$docs_tmp"' EXIT
python_bin=$(uv run --no-sync python -c 'import sys; print(sys.executable)')
cp -R docs "$docs_tmp/docs"
cp mkdocs.yml "$docs_tmp/mkdocs.yml"
mkdir "$docs_tmp/mlflow-lens"
cp -R mlflow-lens/src "$docs_tmp/mlflow-lens/src"
cp ./*.md "$docs_tmp/"
cp mlflow-lens/*.md "$docs_tmp/mlflow-lens/"
cd "$docs_tmp"
"$python_bin" docs/_build_gallery.py
"$python_bin" -m mkdocs build --strict
touch site/.nojekyll

if (( dry_run )); then
    echo "PASS: docs build with .nojekyll; dry run skipped publishing to gh-pages."
    exit 0
fi

case "$remote" in
    *://*|*:*|/*|./*|../*) push_url=$remote ;;
    *) push_url=$(git -C "$repo_root" remote get-url --push "$remote") ;;
esac

cd site
git init --quiet
git symbolic-ref HEAD refs/heads/gh-pages
for setting in user.name user.email; do
    if value=$(git -C "$repo_root" config --get "$setting"); then
        git config "$setting" "$value"
    fi
done
git remote add publish "$push_url"
if git ls-remote --exit-code --heads publish refs/heads/gh-pages > /dev/null; then
    git fetch --quiet publish refs/heads/gh-pages
    git reset -q --mixed FETCH_HEAD
else
    status=$?
    if (( status != 2 )); then
        exit "$status"
    fi
fi
git add --all
if git diff --cached --quiet; then
    echo "Docs already match gh-pages; nothing to publish."
    exit 0
fi
git commit -m "Publish documentation"
git push publish HEAD:refs/heads/gh-pages
