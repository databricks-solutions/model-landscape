---
title: Model Landscape
hide:
  - navigation
---

# Catch model drift before it costs you.

**Model Landscape** is a Databricks App for production ML observability. This
repository also ships **mlflow-lens**, a separate training-time SDK. Each tool
installs and runs on its own:

- **Model Landscape (the app)** monitors Unity Catalog inference tables for
  drift, performance degradation, data-quality issues, and incidents. The data
  never leaves your workspace.
- **mlflow-lens (the SDK)** enriches your MLflow runs with interactive Plotly
  panels, structured summaries, training-time drift, and workspace context.
  One line per panel, two artifacts per panel (`lens/panels/<type>.json` and an
  interactive `<type>.html` you can open in the MLflow UI).

The app does not require the SDK. If a monitor is set up with an MLflow
experiment or registered model, the app lists which mlflow-lens artifacts the
matching run has; it does not render SDK panels.

[Check out the intro deck](intro-deck.html){ .md-button .md-button--primary }
[Get started](getting_started.md){ .md-button }

---

## Two tools

<div class="grid cards" markdown>

- **The warehouse app**

    ---

    Point it at any Unity Catalog inference table. It computes daily drift
    (PSI / JS / KL), per-bin performance, data-quality signals, and opens
    incidents when thresholds are breached. Designed for fleets, not single
    models.

    [Architecture](architecture.md) · [Deploy](deploy.md) · [Existing-app install](existing_app.md)

- **The mlflow-lens SDK**

    ---

    Yellowbrick-style quick functions, Plotly-only, that log both the raw
    data and an interactive figure to your MLflow run. Classification,
    regression, and model-selection panels in one import.

    [SDK concepts](concepts.md) · [API reference](api/index.md) · [Panel gallery](gallery/index.md)

</div>

## Quickstarts

**App:** deploy the bundle and point the app at an inference table. See
[Get started](getting_started.md) and [Deploy](deploy.md).

**SDK:** install mlflow-lens in a training notebook or job and log panels:

```python
import mlflow
from mlflow_lens.classifier import roc_auc, confusion_matrix

with mlflow.start_run():
    roc_auc(model, X_test, y_test, log=True)
    confusion_matrix(model, X_test, y_test, log=True)
```

See [Just the SDK](getting_started.md#just-the-sdk) for install options.

[See the end-to-end tutorial →](getting_started.md#run-the-tutorial)

---

## Status

Both packages are at `0.2.0` (alpha). Panel JSON schemas are versioned (`schema_version: "1"`)
and considered stable; the Python API may evolve before 1.0. See the
[changelog](changelog.md) for what shipped in each release.
