# Lens SDK

Lens (`model_landscape.lens`) is the training-time SDK in the
`model-landscape` package. It works with MLflow: it adds structured run
summaries, training-time drift detection, compute-context tags, and standard
classification/regression panels (confusion matrix, ROC, feature importance)
to any MLflow tracking run.

> Lens was previously published as the separate `mlflow-lens` package
> (`import mlflow_lens`). That package is deprecated; replace `mlflow_lens.X`
> imports with `model_landscape.lens.X`. See the
> [changelog](changelog.md#030--2026-12-30) for details.

## Designed for Serverless env v5 (ML)

Lens targets the **Databricks Serverless environment version 5 ML**
base environment (`workspace-base-environments/databricks_ml_v5`) and the
equivalent Databricks Runtime for ML. The package's core dependencies (no
extras) are pinned with floor-only bounds against exactly what env v5 ships, so
it installs without downgrading anything the runtime already provides:

| Dependency      | Env v5 ships | model-landscape requires |
| --------------- | ------------ | ------------------------ |
| Python          | 3.12.3       | `>=3.11`                 |
| mlflow-skinny   | 3.8.1        | `>=2.20`                 |
| numpy           | 2.1.3        | `>=1.26`                 |
| pandas          | 2.2.3        | `>=2.2`                  |
| plotly          | 5.24.1       | `>=5.24`                 |
| scikit-learn    | 1.6.1        | `>=1.5`                  |

Because every core dependency is already present in env v5, installing with
`--no-deps` (see below) is the recommended path there: pip then adds only
`model-landscape` itself and leaves the runtime's MLflow 3.x stack untouched.
The app-only dependencies (Dash, the Databricks SQL connector, psycopg) live in
the `[app]` extra, and importing `model_landscape.lens` never imports them. The
compatibility check tests MLflow 2.20.0, latest 2.x, and latest 3.x in isolated
environments. Run `uv run --frozen --extra dev python scripts/check_mlflow.py`
from the repository root. MLflow 3-only LoggedModel tests skip on 2.x.

Verify installed versions before using `--no-deps` on another Serverless or DBR ML
environment. The package metadata keeps floor-only bounds for managed runtimes;
the test matrix covers MLflow 2.x and 3.x, and does not certify future majors.
See the [runtime support guide](getting_started.md#supported-mlflow-and-runtime-environments)
for SDK requirements and the separate app refresh environment versions.

## Install

Install the release wheel from
[GitHub Releases](https://github.com/databricks-solutions/model-landscape/releases):

```bash
pip install "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
```

On a Databricks runtime that already provides the dependencies (Serverless
env v5, DBR ML), add `--no-deps` so pip never touches the runtime's packages:

```bash
pip install --no-deps "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
```

On Serverless env v5, reference it from your job's environment spec. Use a
base environment **or** `environment_version`, not both:

```yaml
environments:
  - environment_key: mlv5
    spec:
      base_environment: workspace-base-environments/databricks_ml_v5
      dependencies:
        - "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
```

Extras:

| Extra | Adds | Needed for |
| --- | --- | --- |
| (none) | `mlflow-skinny`, `numpy`, `pandas`, `plotly`, `scikit-learn` | Everything in `model_landscape.lens` except the rows below |
| `[spark]` | `pyspark` | `model_landscape.lens.export.to_delta` |
| `[shap]` | `shap` | `model_landscape.lens.feature_importance.shap_importance` |
| `[app]` | `dash`, `dash-bootstrap-components`, `databricks-sdk`, `databricks-sql-connector[pyarrow]`, `psycopg[binary]` | The Databricks App, refresh job, and setup; not needed for Lens |
| `[dev]` | all of the above plus `pytest`, `ruff`, `xgboost`, `lightgbm` | Local development |

```bash
pip install "model-landscape[spark] @ https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
```

## Usage

```python
import mlflow
from model_landscape import lens

with mlflow.start_run() as run:
    # ... train your model ...

    # Workspace + git context, dataset signatures, env capture
    lens.experiment.auto_log_context()

    # Structured summary artifact
    lens.summary.log(task="classification", primary_metric="f1", score=0.92)

    # Training-time feature/prediction drift vs a reference run
    lens.drift.log_drift(
        reference_run_id="abc123",
        features=X_test,
        predictions=y_pred,
    )

    # Confusion / ROC / feature-importance panels (see "Visualization panels")
    from model_landscape.lens.classifier import confusion_matrix, roc_auc

    confusion_matrix(model, X_test, y_test, log=True)
    roc_auc(model, X_test, y_test, log=True)

    # Cluster context tags (lens.cluster_id); no cost is computed
    lens.cost.log_cost_context()
```

## Visualization panels

Panels live in three packages — `model_landscape.lens.classifier`, `model_landscape.lens.regressor`,
and `model_landscape.lens.model_selection`. Each panel has **two ways to call it**:

* **Model-based** — pass a fitted model and data, e.g.
  `confusion_matrix(model, X, y, log=True)`. Uses scikit-learn conventions
  (`predict`, `predict_proba`/`decision_function`, `classes_`,
  `feature_importances_`/`coef_`).
* **Framework-agnostic** — a `.from_*` classmethod that takes plain arrays you
  computed yourself, e.g. `confusion_matrix.from_predictions(y_true, y_pred, log=True)`.
  Use this for any model that isn't a scikit-learn estimator.

```python
import torch
from model_landscape.lens.classifier import roc_auc, confusion_matrix

# A PyTorch / native-booster model: compute predictions yourself, then pass arrays.
probs = torch.softmax(net(X_test), dim=1).detach().cpu().numpy()
preds = probs.argmax(axis=1)

roc_auc.from_scores(y_test, probs, log=True)
confusion_matrix.from_predictions(y_test, preds, log=True)
```

### Framework support

| Panel(s) | scikit-learn | XGBoost / LightGBM (sklearn API, e.g. `XGBClassifier`) | XGBoost / LightGBM native `Booster` | PyTorch |
| --- | --- | --- | --- | --- |
| `confusion_matrix`, `class_prediction_error`, `classification_report`, `prediction_error`, `residuals` | direct | direct | `.from_predictions` | `.from_predictions` |
| `roc_auc`, `precision_recall`, `discrimination_threshold` | direct | direct | `.from_scores` | `.from_scores` |
| `feature_importances` | direct | direct | `.from_values` | `.from_values` |
| `feature_importance.shap_importance` | direct (Tree/Kernel) | direct (Tree) | direct (Tree) | `.from_shap_values`² |
| `cv_scores` | direct | direct | `.from_scores` | `.from_scores` |
| `learning_curve`, `validation_curve`, `alpha_selection` | direct | direct | not supported¹ | not supported¹ |

*"direct" = pass the fitted model. Otherwise use the listed `.from_*` classmethod with pre-computed arrays.*

¹ These panels re-fit the estimator across folds / hyperparameters via
scikit-learn, so they require a scikit-learn-compatible estimator
(`get_params`/`set_params`/`fit`). The XGBoost and LightGBM **sklearn wrappers**
qualify; native `Booster` objects and PyTorch modules do not. Pre-compute
fold scores yourself and use `cv_scores.from_scores(...)` instead.

² `shap_importance` auto-uses `TreeExplainer` for tree models (including native
boosters) and `KernelExplainer` for any model exposing `predict`/`predict_proba`.
For PyTorch, compute SHAP values with `shap.DeepExplainer`/`GradientExplainer`
and pass them to `shap_importance.from_shap_values(...)`.

> **Native boosters:** `Booster.predict` returns probabilities, not class
> labels, so use `.from_predictions` / `.from_scores` rather than the
> model-based entry point even though the booster has a `.predict` method.

### SHAP feature importance

`model_landscape.lens.feature_importance.shap_importance` computes global importance as
the mean absolute SHAP value per feature and emits the same
`feature_importance` panel type as `model_selection.feature_importances`. The
explainer is auto-selected: `shap.TreeExplainer` for tree models (scikit-learn
ensembles, XGBoost, LightGBM, CatBoost), `shap.KernelExplainer` for everything
else.

Requires the `[shap]` extra (`shap` is already present in the Serverless env v5
ML base environment, so `--no-deps` installs need nothing extra there):

```python
from model_landscape.lens.feature_importance import shap_importance

# Auto-detects TreeExplainer; X may be a DataFrame (names inferred) or array.
shap_importance(model, X_test, top_n=20, log=True)

# KernelExplainer is bounded for cost: max_samples rows explained,
# background_samples for the background, nsamples coalitions per row ("trials").
shap_importance(model, X_test, max_samples=100, background_samples=100, nsamples="auto")

# Pre-computed SHAP values (e.g. shap.DeepExplainer / GradientExplainer for PyTorch):
shap_importance.from_shap_values(feature_names, shap_values, top_n=20, log=True)
```

## Modules

| Module | Purpose |
|---|---|
| `model_landscape.lens.experiment` | Workspace, git, env, and dataset context logging |
| `model_landscape.lens.summary` | Structured run summaries as JSON artifacts |
| `model_landscape.lens.drift` | PSI / KL / JS drift between training runs |
| `model_landscape.lens.classifier` | Confusion matrix, ROC, PR, classification report, threshold panels |
| `model_landscape.lens.regressor` | Prediction-error, residuals, alpha-selection panels |
| `model_landscape.lens.model_selection` | Learning/validation curves, feature importances, CV scores |
| `model_landscape.lens.feature_importance` | SHAP feature importance (auto Tree/Kernel explainer; requires `[shap]`) |
| `model_landscape.lens.panels` | Low-level `log_panel(panel_type, data, ...)` JSON writer |
| `model_landscape.lens.cost` | Cluster-ID context tags for later joins; does not compute cost |
| `model_landscape.lens.export` | Export run summaries to Delta (requires `[spark]` extra) |

## License

Licensed under the Databricks License. See [LICENSE.md](../LICENSE.md).

## Source

Lens ships in the same package as the Model Landscape Databricks App, and both
use the same drift engine (`model_landscape/analytics/drift.py`). See
[releasing](releasing.md) for the release process.
