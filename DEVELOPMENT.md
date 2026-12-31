# Development notes

Working notes for the people shipping Model Landscape. Keep it short —
when something becomes long-lived, move it into the docs
(`docs/`) or [`docs/releasing.md`](docs/releasing.md).

## Checks and automation

GitHub Actions is disabled pending legal approval. Existing workflows remain
unchanged for future use; they do not currently run on PRs or tag pushes.
Every PR must include `scripts/check.sh` output. Use `scripts/check.sh --frozen`
when a configured uv mirror differs from the lockfile registry. The script runs
ruff, the MLflow compatibility matrix, the pytest suite (app tests plus the
Lens tests in `tests/lens/`), and the API reference check.

Run `uv run model-landscape-init-hooks` once per clone. Pre-commit keeps ruff;
`MODEL_LANDSCAPE_CHECK_ON_PUSH=1 git push` opts into the full pre-push check.
Add `MODEL_LANDSCAPE_CHECK_FROZEN=1` for mirror-configured machines.

The root suite includes 16 Spark refresh tests that can skip locally. The
existing serverless job (`resources/tests_job.yml`) runs the whole suite
through `tests/run_pytest.py`. Run an already deployed job with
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

| Branch | Head | Status |
|---|---|---|
| `main` | published code | `v0.4.0` released |
| `dev` | integration branch | matches `v0.4.0`; next version not started |

Published releases: `v0.4.0` and `v0.3.0` (one `model-landscape` package) and the
deprecated `mlflow-lens-v0.2.0` SDK wheel. The release workflow
(`.github/workflows/release.yml`) will, after approval, fire only on a
`vX.Y.Z` tag push; merging a branch into `main` doesn't ship anything.
Shipping is always a deliberate tag-and-push step.

## Path to the next release

The full runbook is in [`docs/releasing.md`](docs/releasing.md): bump
`model_landscape/_version.py` and the changelog on a branch into `dev`, land
`dev` in `main` through a PR, tag `main`, build, smoke-install (core, then
`[app]`), publish the GitHub Release manually until Actions is approved, and
point the install snippets in `README.md` and `docs/` at the new wheel.

## In flight

- Tutorial smoke-test in a real Databricks workspace
  (`databricks bundle deploy -t warehouse_only` + `databricks bundle run tutorial_mlops`).

## Conventions worth keeping

- One coherent stream of work = one feature branch = one PR. Use
  commits within the PR for logical separation.
- `databricks bundle deploy` rebuilds the wheel via the `artifacts`
  block — don't run `uv build` manually before deploying.
- The pre-commit hook (`.githooks/pre-commit`) runs ruff against
  staged Python files. Run `uv run model-landscape-init-hooks` once
  per fresh clone to wire it.
- Don't add Databricks-notebook code to `model_landscape/` (including
  `model_landscape/lens/`): it is a pure Python package that ruff lints
  with local checks. Keep app-only imports (Dash, the SQL connector,
  psycopg) out of `model_landscape/lens/`. Notebooks (`tutorial/`, `notebooks/`) are excluded from lint
  because of `%run` and implicit globals.
