<p align="center">
  <a href="https://github.com/databricks-solutions/model-landscape">
    <img src="docs/model-lens-logo.svg" width="220" height="220" alt="Model Landscape logo" />
  </a>
</p>

<p align="center">
  <b>Databricks-native model observability — catch drift before it costs you.</b>
</p>

<div align="center">

![Databricks](https://img.shields.io/badge/Databricks-FF3621?logo=databricks&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow-0194E2?logo=mlflow&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-3F4F75?logo=plotly&logoColor=white)
![Dash](https://img.shields.io/badge/Dash-008DE4?logo=plotly&logoColor=white)
![uv](https://img.shields.io/badge/uv-DE5FE9?logo=uv&logoColor=white)
[![Docs](https://img.shields.io/badge/docs-databricks--solutions.github.io-FF3621)](https://databricks-solutions.github.io/model-landscape/)

</div>

---

Model Landscape is two halves of one product:

- **mlflow-lens** — a small SDK that enriches MLflow runs with interactive
  Plotly panels (classification, regression, model selection), training-time
  drift, structured summaries, and workspace context.
- **The warehouse app** — a Databricks App that monitors any Unity Catalog
  inference table for drift, performance degradation, data-quality
  regressions, and incidents. Data never leaves the workspace.

## Docs

The full documentation site is the canonical source — install guide,
architecture, SDK reference, panel gallery, and the intro deck all live
there:

→ **https://databricks-solutions.github.io/model-landscape/**

Run it locally:

```bash
uv sync --extra docs
uv run --extra docs python docs/_build_gallery.py
uv run --extra docs mkdocs serve
```

## Quick deploy

`databricks bundle deploy` rebuilds the wheel automatically — no manual
`uv build` needed. Use Databricks CLI 1.28.0 or newer.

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

Full first-time-setup guide: [Get started](https://databricks-solutions.github.io/model-landscape/getting_started.html).

## Local development

```bash
uv sync --extra dev                       # install workspace + dev deps
uv run model-landscape-init-hooks         # one-time: wire .githooks/pre-commit
uv run --extra dev pytest -q tests        # run app tests
uv run --package mlflow-lens --extra dev pytest -q mlflow-lens/tests  # run SDK tests
uv run --extra docs mkdocs build --strict # build docs
uv build --wheel --out-dir dist           # build app wheel
uv build --wheel --out-dir dist mlflow-lens  # build SDK wheel
uv run python -m model_landscape.app      # run app locally
```

`model-landscape-init-hooks` points git at `.githooks/`, where the
checked-in pre-commit hook runs `ruff check` and `ruff format --check`
on staged Python files before each commit. Run it once per fresh clone.

## License

See [LICENSE.md](LICENSE.md). Third-party notices in [NOTICE.txt](NOTICE.txt).
