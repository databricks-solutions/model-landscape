# Development notes

Working notes for the people shipping Model Landscape. Keep it short —
when something becomes long-lived, move it into the docs
(`docs/`) or `mlflow-lens/RELEASING.md`.

## Checks and automation

GitHub Actions is disabled pending legal approval. Existing workflows remain
unchanged for future use; they do not currently run on PRs or tag pushes.
Every PR must include `scripts/check.sh` output. Use `scripts/check.sh --frozen`
when a configured uv mirror differs from the lockfile registry. The script runs
ruff, both pytest suites, gallery generation, and the strict docs build.

Run `uv run model-landscape-init-hooks` once per clone. Pre-commit keeps ruff;
`MODEL_LANDSCAPE_CHECK_ON_PUSH=1 git push` opts into the full pre-push check.
Add `MODEL_LANDSCAPE_CHECK_FROZEN=1` for mirror-configured machines.

The root suite includes 16 Spark refresh tests that can skip locally. The
existing serverless job (`resources/tests_job.yml`) runs both root and SDK
suites through `tests/run_pytest.py`. Run an already deployed job with
`databricks bundle run run_tests --profile <profile>` (add `-t warehouse_only`
when appropriate). Choose the profile explicitly and include Spark job results
for Spark changes. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Documentation

Docs are plain Markdown that GitHub renders in place; there is no doc site
and no Pages deployment. `README.md` is the entry point and
[`docs/README.md`](docs/README.md) indexes the guides. Link between pages with
relative `.md` paths so links work on GitHub and in a local checkout.

Two pages are generated from the SDK and checked in:

```bash
uv run python scripts/build_api_docs.py                        # docs/api.md
uv run --with "kaleido>=1.0" python scripts/build_gallery.py   # docs/gallery.md + PNGs
```

`scripts/check.sh` fails when `docs/api.md` is stale, and `tests/test_docs.py`
checks that every relative link and image in the Markdown docs resolves.
Re-run the gallery script when a panel's rendering changes; kaleido drives a
local Chrome to export the PNGs.

## Current state

| Branch | Status |
|---|---|
| `dev` | default branch and integration branch; feature PRs target it |
| `main` | release branch; behind `dev` until the next dev → main promotion |

`mlflow-lens-v0.2.0` is published as a GitHub Release (wheel, sdist,
`SHA256SUMS`), tagged on `dev` at the merge of #70. GitHub Actions is disabled
for this repository by org policy, so releases are built and published by hand
following [`mlflow-lens/RELEASING.md`](mlflow-lens/RELEASING.md); the release
workflow (`.github/workflows/mlflow-lens-release.yml`) stays in place for when
Actions is enabled. Merging a branch never ships anything: a release is always
a deliberate tag-and-publish step.

## Cutting the next release

Follow [`mlflow-lens/RELEASING.md`](mlflow-lens/RELEASING.md): bump
`_version.py` in a PR, run `scripts/check.sh`, build with
`uv build --package mlflow-lens`, `twine check`, smoke-install in a clean venv,
write `SHA256SUMS`, then tag and `gh release create`. Never reuse a version
number.

## In flight

- Tutorial end-to-end run in a real workspace
  (`databricks bundle deploy -t warehouse_only` + `databricks bundle run tutorial_mlops`):
  #70 and #72 fix the bugs found so far.

## Conventions worth keeping

- One coherent stream of work = one feature branch = one PR. Use
  commits within the PR for logical separation (see the
  `feature/split-mlflow-lens` PR shape).
- `databricks bundle deploy` rebuilds the wheel via the `artifacts`
  block — don't run `uv build` manually before deploying.
- The pre-commit hook (`.githooks/pre-commit`) runs ruff against
  staged Python files. Run `uv run model-landscape-init-hooks` once
  per fresh clone to wire it.
- Don't add Databricks-notebook code to `model_landscape/` or
  `mlflow-lens/src/` — those are pure Python packages that ruff lints
  with local checks. Notebooks (`tutorial/`, `notebooks/`) are excluded from lint
  because of `%run` and implicit globals.
