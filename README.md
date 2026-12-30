<p align="center">
  <img src="docs/model-landscape-logo.svg" width="180" height="180" alt="Model Landscape logo" />
</p>

# Model Landscape

[![Databricks](https://img.shields.io/badge/Databricks-App-FF3621?style=for-the-badge&logo=databricks)](https://docs.databricks.com/en/dev-tools/databricks-apps/index.html)
[![Unity Catalog](https://img.shields.io/badge/Unity_Catalog-Inference_Tables-00A1C9?style=for-the-badge)](https://docs.databricks.com/en/data-governance/unity-catalog/index.html)
[![Serverless](https://img.shields.io/badge/Serverless-Refresh-00C851?style=for-the-badge)](https://docs.databricks.com/en/compute/serverless.html)
[![MLflow](https://img.shields.io/badge/MLflow-2.x_%7C_3.x-0194E2?style=for-the-badge&logo=mlflow&logoColor=white)](https://mlflow.org)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org)

Databricks-native model observability: catch drift before it costs you. This
repository ships one Python package, `model-landscape`, with two parts:

- **Model Landscape** (`model_landscape`) is a Databricks App that monitors
  Unity Catalog inference tables for drift, performance degradation,
  data-quality regressions, and incidents. Data never leaves the workspace.
- **Lens** (`model_landscape.lens`) is a small training-time SDK that works
  with MLflow: it enriches training runs with interactive Plotly panels
  (classification, regression, model selection), training-time drift,
  structured summaries, and workspace context.

`pip install model-landscape` installs only what Lens needs; the app's
dependencies live in the `[app]` extra. The app does not need Lens. If you give
a monitor an MLflow experiment or registered model during setup, the app reads
the matching run's `lens.*` tags and lists which Lens artifacts that run has.
It does not render Lens panels.

> Lens was previously published as the separate `mlflow-lens` package
> (`mlflow_lens`, 0.2.0). That package is deprecated; see the
> [changelog](docs/changelog.md#030--2026-12-30) for the migration.

## Choose your path

| You want to | Start here |
|---|---|
| Deploy the app and monitor an inference table | [Get started](docs/getting_started.md), then [Deploy to a workspace](docs/deploy.md) |
| Install into an app you already manage | [Deploy into an existing app](docs/existing_app.md) |
| Log panels from a training notebook | [SDK quickstart](#sdk-quickstart), [panel gallery](docs/gallery.md), [API reference](docs/api.md) |
| Understand how the pieces fit | [Product architecture](docs/product_architecture.md), [app architecture](docs/architecture.md), [SDK concepts](docs/concepts.md) |
| Walk through the whole flow | [End-to-end tutorial](tutorial/README.md) |

All guides are listed in [docs/README.md](docs/README.md). Release notes are in
the [changelog](docs/changelog.md).

## App quickstart

`databricks bundle deploy` builds the wheel itself, so there is no manual
`uv build` step. Use Databricks CLI 1.28.0 or newer.

```bash
git clone https://github.com/databricks-solutions/model-landscape.git
cd model-landscape

# Keep these variables in the same shell for deploy and bundle run.
export BUNDLE_VAR_sql_warehouse_id="<id>"
export BUNDLE_VAR_control_plane_catalog="<catalog>"
export BUNDLE_VAR_control_plane_schema="model_landscape_control_plane"
# Choose a workspace-unique name, at most 30 lowercase letters, digits, or hyphens.
export BUNDLE_VAR_app_name="model-landscape-<your-suffix>"

databricks bundle deploy -t warehouse_only --profile <profile> &&
databricks bundle run control_plane -t warehouse_only --profile <profile>
databricks bundle run tutorial_mlops -t warehouse_only --profile <profile>
```

The default `warehouse_only` target uses serverless refresh compute.
The `warehouse_only` and `dev` targets pause scheduled jobs. Trigger a refresh
with `databricks bundle run refresh_control_plane -t warehouse_only --profile <profile>`;
use `prod` for an active hourly schedule. The bundle injects the warehouse,
control-plane namespace, and refresh-job ID into the app.

Full first-time setup: [Get started](docs/getting_started.md).

## SDK quickstart

```bash
pip install "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
```

Releases and checksums are on the [releases page](https://github.com/databricks-solutions/model-landscape/releases).

```python
import mlflow
from model_landscape.lens.classifier import confusion_matrix, roc_auc

with mlflow.start_run():
    roc_auc(model, X_test, y_test, log=True)
    confusion_matrix(model, X_test, y_test, log=True)
```

Each panel logs `lens/panels/<type>.json` and an interactive `<type>.html` to
the run.

<p align="center">
  <img src="docs/gallery/roc_auc.png" width="48%" alt="ROC / AUC panel" />
  <img src="docs/gallery/discrimination_threshold.png" width="48%" alt="Discrimination threshold panel" />
</p>

See the [panel gallery](docs/gallery.md) for all 13 panels and the
[Lens SDK guide](docs/lens.md) for install options and supported
frameworks.

## What's included

| Component | What it provides |
|---|---|
| Model Landscape app | Dash app on Databricks Apps for monitor onboarding, drift, per-bin performance, data quality, and incidents across a fleet of models. See [architecture](docs/architecture.md) |
| Refresh job | Scheduled or on-demand job that computes daily profiles, drift, and performance from inference tables into the control-plane schema. Serverless by default, classic Spark optional. See [deploy](docs/deploy.md) |
| Control plane | Delta tables in one Unity Catalog schema, with an optional Lakebase read model for fast UI reads |
| Lens SDK (`model_landscape.lens`) | Panel quick functions, training-run drift, run summaries, and workspace context tags. See [concepts](docs/concepts.md) |
| Tutorial | Two notebooks: train and ship a model, then observe drift and recover. See [tutorial](tutorial/README.md) |
| Intro deck | [`docs/intro-deck.html`](docs/intro-deck.html), a self-contained slide deck. Download it and open it in a browser |

## Local development

```bash
uv sync --extra dev                       # install package + dev deps
uv run model-landscape-init-hooks         # one-time: wire .githooks/pre-commit
scripts/check.sh                          # lint, format, tests, docs checks
uv run python -m model_landscape.app      # run app locally
```

`model-landscape-init-hooks` points git at `.githooks/`, where the checked-in
pre-commit hook runs `ruff check` and `ruff format --check` on staged Python
files. Docs are plain Markdown; see [DEVELOPMENT.md](DEVELOPMENT.md#documentation)
for the generated API and gallery pages, and [CONTRIBUTING.md](CONTRIBUTING.md)
for the full check list.

## License

See [LICENSE.md](LICENSE.md). Third-party notices are in [NOTICE.txt](NOTICE.txt).
Report vulnerabilities as described in [SECURITY.md](SECURITY.md).
