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

| Branch | Head | Status |
|---|---|---|
| `main` | published code (`_version.py` = `0.1.0`) | stable, no `mlflow-lens-v*` release tag yet |
| `dev` | integration branch | tracks merged feature work |
| `mlflow-lens-evolution` | this branch | doc polish + apx patterns + version bump to `0.2.0`; **not yet merged** |

No GitHub Releases exist yet. The release workflow
(`.github/workflows/mlflow-lens-release.yml`) will, after approval, fire only on
`mlflow-lens-v*` tag push — merging a branch into `main` doesn't ship
anything. Shipping is always a deliberate tag-and-push step.

## Path to the next release (mlflow-lens-v0.2.0)

The full runbook is in [`mlflow-lens/RELEASING.md`](mlflow-lens/RELEASING.md).
The concrete next steps for this product cycle:

1. Open a PR from `mlflow-lens-evolution` into `dev` (or directly to
   `main` if skipping the staging step). It carries the
   `_version.py` bump from `0.1.0` → `0.2.0` along with the panel
   work, docs site, apx pattern adoption, and the ruff format pass.
2. Land the PR through to `main`.
3. From `main`:

   ```bash
   git checkout main && git pull
   git tag mlflow-lens-v0.2.0
   git push origin mlflow-lens-v0.2.0
   ```

4. After Actions approval, the release workflow runs the parity check (passes — `_version.py`
   is `0.2.0`), builds the wheel + sdist, `twine check`s, smoke-installs
   into a clean venv, and publishes the GitHub Release with the wheel,
   sdist, and `SHA256SUMS` attached.

If the parity check fails because `_version.py` and the tag suffix
don't match, the recovery is: delete the bad tag
(`git push --delete origin mlflow-lens-v0.2.0`), fix the version
file, re-tag.

## In flight

- Tutorial smoke-test in a real Databricks workspace
  (`databricks bundle deploy -t warehouse_only` + `databricks bundle run tutorial_mlops`).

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
