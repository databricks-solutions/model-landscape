# Changelog

All notable changes to **Model Landscape** are tracked here. The format
is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Versions apply to the whole product: one `model-landscape` package that
contains the app and the Lens SDK, released as a tagged GitHub Release
(`vX.Y.Z`). Releases up to 0.2.0 shipped the SDK as a separate `mlflow-lens`
wheel tagged `mlflow-lens-vX.Y.Z`.

## [0.4.0] — 2026-12-30

### Security

- **pyarrow CVE-2026-111497 (GHSA-9v8h-qqgm-4m35).** pyarrow bundles Brotli
  in `libarrow`; 24.0.0 and 25.0.1 ship a decoder with an out-of-bounds write
  on crafted Brotli streams (Parquet/IPC with Brotli compression). The lock
  now resolves pyarrow 27.0.0 for every supported Python.
- **LightGBM CVE-2026-92786 (GHSA-fhjh-xqqj-cjf5).** LightGBM through 4.7.0
  can write out of bounds during SHAP prediction on a crafted text model, and
  no patched release exists. LightGBM is no longer in the `[dev]` extra or the
  Databricks test job; it was never a runtime dependency. Lens still accepts
  LightGBM models, and `tests/lens/test_boosters_lightgbm.py` runs when
  LightGBM is installed. Callers of `shap_importance` on a LightGBM model use
  their own LightGBM install, so load only trusted model files until a fix
  ships.

### Changed

- **Python 3.11 or newer is required.** Patched pyarrow (26.0.1+) has no
  Python 3.10 wheels, so 3.10 support is dropped. All documented targets
  already run 3.11+: DBR 15.4 LTS, serverless environments 4 and 5, and
  Databricks Apps.
- **Dependency refresh.** Minor and patch updates from Dependabot, including
  `mlflow-skinny` 3.19.0, `databricks-sdk` 0.180.0, `plotly` 7.3.0, and
  OpenTelemetry 1.46.2, plus `fastapi` 0.168.5, `starlette` 1.11.2,
  `uvicorn` 0.58.0, `scikit-learn` 1.10.0 (Python 3.12+), `pyspark` 4.3.0, and
  `xgboost` 3.5.0. Major upgrades (pandas 3, cachetools 8) are held back.

## [0.3.0] — 2026-12-30

### Consolidated into one package

- **One distribution, `model-landscape` 0.3.0.** The `mlflow-lens` SDK is
  merged into the `model-landscape` package as `model_landscape.lens`. The
  separate `mlflow-lens/` package, its `pyproject.toml`, and the uv
  workspace are gone; the version lives only in `model_landscape/_version.py`.
- **Renamed imports.** `mlflow_lens.X` is now `model_landscape.lens.X`, for
  example `from model_landscape.lens.classifier import roc_auc`. There is no
  `mlflow_lens` compatibility module. The "MLflow" name now appears only
  descriptively ("works with MLflow"); the UI calls the SDK "Lens".
- **Light core plus extras.** `pip install model-landscape` installs only what
  Lens needs (`mlflow-skinny`, `numpy`, `pandas`, `plotly`, `scikit-learn`).
  Extras: `[app]` for the Databricks App, refresh job, and setup (`dash`,
  `dash-bootstrap-components`, `databricks-sdk`,
  `databricks-sql-connector[pyarrow]`, `psycopg[binary]`); `[spark]` for
  `lens.export`; `[shap]` for SHAP importance; `[dev]` for tests and lint.
  Importing `model_landscape.lens` never imports app-only dependencies.
- **One drift engine.** The app and Lens share
  `model_landscape/analytics/drift.py`; the second copy and its parity test
  are removed.
- **The bundle builds one wheel.** Jobs and the tutorial install
  `model_landscape-*.whl`, with `[app]` where they drive the refresh engine.
  The root `requirements.txt` is exported with `--extra app` and again matches
  `uv.lock`.
- **Artifacts and tags are unchanged.** Lens still writes `lens/summary.json`,
  `lens/drift.json`, `lens/panels/<type>.json|.html`, and `lens.*` tags, so
  runs logged by `mlflow-lens` 0.2.0 keep working with the app. The
  `lens.version` tag now records the `model-landscape` version.
- **`mlflow-lens` 0.2.0 is deprecated.** Its GitHub Release
  (`mlflow-lens-v0.2.0`) stays available for existing pins but receives no
  further updates. Migrate with
  `pip install "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"`
  and replace `mlflow_lens` imports with
  `model_landscape.lens`.

### Added

- **Incident triage** on the `Incidents` page: acknowledge, assign, and add
  notes to open incidents. Actions are stored in a new append-only
  `incident_actions` control-plane table, attributed to the signed-in app user,
  and scoped to the incident's current episode. A new "Open, unacknowledged"
  status filter and an unacknowledged count on the summary card.
- **Incident alerts** through a Databricks SQL alert on a new
  `unacknowledged_incidents` view. Setup creates or updates the alert when
  `INCIDENT_ALERT_DESTINATION_IDS` or `INCIDENT_ALERT_EMAILS` is set; see
  "Optional: incident alerts" in the deploy guide.

- **Source reads as the signed-in user.** With Databricks Apps user
  authorization (`user_api_scopes: [sql]`), the app reads source tables with
  the viewer's own token, so Unity Catalog grants apply per user.
  `REQUIRE_USER_AUTH=true` (the bundle default) refuses the service-principal
  fallback. Caches of source-derived results are scoped per user, and access
  errors show the missing grant.

### Fixed

- Setup and the tutorial skip `CREATE CATALOG` when the catalog exists; a
  metastore at its catalog quota rejected even `CREATE CATALOG IF NOT EXISTS`.
- The Active Model dropdown no longer renders blank, and the categorical
  drift notice reflects the configured categorical columns.
- Registered model names that would break the MLflow search filter are
  rejected, and Lens rejects tag filters with quotes or backticks.
- The tutorial's monitor configs set the label column and lineage so the
  bootstrap refresh succeeds.
- The `Incidents` page "Recovered" status filter now matches recovered
  lifecycle rows (previously it matched nothing).
- Warehouse writes are no longer replayed after a failure, setup surfaces
  permission errors instead of treating them as missing objects, and refresh
  fails instead of publishing a generation without prior history when the
  generation lookup cannot be read.

### Changed

- Documentation is plain Markdown in the repository, rendered by GitHub:
  the README is the entry point and `docs/README.md` indexes the guides.
  Removed MkDocs, the GitHub Pages workflow, and `scripts/deploy_docs.sh`.
  The panel gallery is now static PNGs (`scripts/build_gallery.py`) and the
  SDK API reference is generated into `docs/api.md`
  (`scripts/build_api_docs.py`).
- Docs now present Model Landscape (the app) and Lens (the SDK) with
  separate quickstarts. The app lists Lens artifacts on a discovered run but
  does not render SDK panels.
- `cost.log_cost_context` is documented as cluster-ID context tagging only.
  Neither package computes cost or joins `system.billing.usage`.
- Removed the unused `GENIE_SPACE_ID` app setting and `genie_space_id`
  bundle variable.
- Renamed `docs/model-lens-logo.svg` to `docs/model-landscape-logo.svg`.

## [0.2.0] — 2026-05-27

### Added

- **mlflow-lens panel quick functions** modeled on Yellowbrick — Plotly-only,
  no matplotlib dep.
    - **Classifier** (`mlflow_lens.classifier`): `roc_auc`,
      `confusion_matrix`, `precision_recall`, `classification_report`,
      `class_prediction_error`, `discrimination_threshold`.
    - **Regressor** (`mlflow_lens.regressor`): `prediction_error`,
      `residuals`, `alpha_selection`.
    - **Model selection** (`mlflow_lens.model_selection`):
      `learning_curve`, `validation_curve`, `feature_importances`,
      `cv_scores`.
    - Each quick function returns a `plotly.graph_objects.Figure`,
      exposes a pre-computed entry point (`.from_scores`,
      `.from_predictions`, or `.from_values`), and on `log=True` writes
      both the JSON data (`lens/panels/<type>.json` — warehouse-app
      contract) and an interactive HTML figure
      (`lens/panels/<type>.html` — opens in the MLflow UI).
- **Shared Plotly theme** in `mlflow_lens._plotly_theme.lens_layout`
  (Databricks-flavored colorway, `plotly_white` base).
- **`mlflow_lens.panels.PANEL_TYPES`** extended from 4 → 13 types; new
  types: `classification_report`, `precision_recall_curve`,
  `class_prediction_error`, `discrimination_threshold`,
  `prediction_error`, `residuals`, `alpha_selection`,
  `validation_curve`, `cv_scores`.
- **Numpy-aware JSON encoder** in
  `mlflow_lens._artifacts.log_json_artifact` so user-supplied
  `np.int64` labels round-trip cleanly.
- **MkDocs Material docs site** covering the whole product — landing
  page + intro deck + getting-started + concepts + app architecture
  and deploy guides + SDK API reference (auto-generated by
  mkdocstrings) + 13-panel interactive Plotly gallery + changelog.
- **GitHub Pages workflow** (`.github/workflows/docs.yml`) — strict
  build on PRs that touch the docs or SDK source, deploy on push to
  `dev`, `main`, or `mlflow-lens-v*` tag.
- **mlflow-lens GitHub Release workflow**
  (`.github/workflows/mlflow-lens-release.yml`) — on tag push: build
  sdist + wheel, `twine check`, smoke-install in a clean venv, publish
  GitHub Release with attached wheel + sdist + `SHA256SUMS` and
  auto-generated notes.
- **`generate_fraud_training_set`** in the tutorial data generator,
  sharing baseline distributions and signal weights with
  `generate_fraud_inference` so a model trained on this set sees ~0
  PSI on day-0 inference (no train/serving skew at baseline).
- **`MODEL_LANDSCAPE_FIXTURE_NOW` env var** for deterministic
  reproducibility of wall-clock-sensitive data-generator output in
  tests (pinned via `_fixture_now()` / `_fixture_today()` helpers).
- **`make_monitor_config`** helper in
  `tutorial/_resources/monitors.py` that bakes in the standard
  baseline policy, cadence presets, and `schedule_enabled=True` so
  notebook callsites focus on what's different per monitor.
- **Champion precheck** at the top of `02_observe_and_recover` — if
  notebook 01 hasn't shipped a Champion alias, fail fast with an
  actionable message instead of a cryptic Spark UDF load error 20
  lines later.

### Changed

- **mlflow-lens is now a uv workspace member at the repo root**
  (`mlflow-lens/`) with its own `pyproject.toml`, README, LICENSE,
  NOTICE, and release pipeline. The warehouse app stays at
  `model_landscape/` and pulls in mlflow-lens via the workspace.
- **Tutorial collapsed from 5 notebooks to 2**:
  `01_train_and_ship` (features → train 3 candidates → mlflow-lens
  panels → register Champion) and `02_observe_and_recover` (score →
  60 days of drifted inference → bootstrap monitors → investigate →
  retrain v2 → deploy).
- **Tutorial notebooks use the new mlflow-lens quick functions**
  instead of hand-rolled `panels.log_panel(...)` calls. Each panel
  now contributes both a structured JSON artifact and an interactive
  Plotly HTML to the run.
- **`tutorial/_resources/00_setup.py`** collapsed the duplicate
  `table()` / `model_name()` helpers into a single `fqn()` function.
- **Documentation unified.** README at the repo root is now a thin
  pointer to the site; the standalone `docs/*.md` files (architecture,
  deploy, existing-app) are first-class pages on the site instead of
  three separate sources of truth.
- mlflow-lens runtime deps now include `plotly>=5.24` and
  `scikit-learn>=1.5`.

### Removed

- `docs/WORKSPACE_SMOKE_TEST.md` — internal QA runbook, moved out of
  user-facing docs.
- `docs/MLFLOW_LENS_SDK.md` — redundant with the mkdocstrings-generated
  API reference (design philosophy preserved in `concepts.md`).
- `docs/databricks-logo.webp` — unreferenced asset.
- `VERSION` file at the repo root — `pyproject.toml` is now the
  single source of truth.
- `Dockerfile` — unused.

## [0.1.1] — 2026-05-26

### Changed

- **Dash 2.x → 3.x major bump** in the app and monitor runtimes,
  dropping the deprecated `dash-core-components`,
  `dash-html-components`, and `dash-table` shims (imports already used
  `from dash import dcc, html`, so no app code changed).
- Resolved 16 Dependabot alerts spanning `urllib3`, `gitpython`,
  `idna`, `flask`, `werkzeug`, and `starlette`. The Dash 3 bump removed
  the `flask < 3.1` cap that had been blocking some of these upgrades.
- Rebuilt `NOTICE.txt` as a structured license table with each
  transitive package listed alongside its SPDX identifier.

## [0.1.0] — 2026-05-12

Initial public release. Repo moved from
`databricks-field-eng/model-landscape` to
`databricks-solutions/model-landscape`.

### Added

- **Warehouse-backed control plane** in Unity Catalog Delta tables:
  `monitor_configs`, `drift_metrics`, `quality_metrics`,
  `performance_metrics`, `incidents`, `incident_history`,
  `refresh_runs`, and supporting daily-profile / class-aware tables.
- **Optional Lakebase read model** for accelerated app reads in `dev`
  and `prod` deployment targets.
- **Multi-page Dash app** with the operator control plane: Overview,
  Incidents, Drift Analysis, Feature Deep Dive, Performance, Data
  Quality, Monitor Settings, Onboarding (staged wizard).
- **Shared Spark refresh workflow** that recomputes drift, performance,
  and incidents on a schedule for all active monitors, with
  serial-per-monitor execution by default.
- **External labels support** with configurable join keys, order
  columns, dedupe, and matched-vs-unmatched preview at activation.
- **Rolling and fixed baseline policies**; binary classification and
  regression monitoring; categorical drift; incident lifecycle.
- **mlflow-lens SDK 0.1** under `src/mlflow_lens/`:
    - `experiment.auto_log_context()` — workspace, cluster, runtime,
      notebook path, and git SHA as `lens.*` tags.
    - `summary.log` / `summary.build` / `summary.cache` / `summary.load` —
      structured run summaries with paginated index building (defeats
      the 1000-run MLflow cap).
    - `drift.log_drift` — PSI / KL / JS drift against a reference run
      with snapshot chaining.
    - `cost.log_cost_context` — cluster-ID tagging for system-table
      cost attribution.
    - `export.to_delta` — Delta export of the run index.
    - `panels.log_panel` — low-level panel artifact API with 4 panel
      types (`confusion_matrix`, `roc_curve`, `feature_importance`,
      `learning_curve`).
    - `analytics.drift` — shared PSI / KL / JS engine used by both
      mlflow-lens (training-time) and the warehouse app (production).
- **Databricks Asset Bundle** deployment with `warehouse_only`, `dev`,
  and `prod` targets; refresh and tutorial workflows.
- **Five-notebook MLOps tutorial** (collapsed to two in 0.2.0).
