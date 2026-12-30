# Get started

Two paths. Pick one — they don't depend on each other.

## Deploy the whole stack

You want the app + the SDK + the tutorial running in your Databricks
workspace, end-to-end.

### Prerequisites

- A Databricks workspace with Unity Catalog and Serverless compute enabled.
- A running SQL warehouse (you'll pass its ID below).
- UC privileges to `CREATE CATALOG` and `CREATE SCHEMA`, or pre-created
  control-plane namespace with `MODIFY` grants.
- Databricks CLI 1.28.0 or newer, authenticated against the workspace.

### Deploy the bundle

`databricks bundle deploy` rebuilds the wheel automatically via the
`artifacts` block in `databricks.yml` — no manual `uv build` step.

```bash
git clone https://github.com/databricks-solutions/model-landscape.git
cd model-landscape

# Keep these variables in the same shell for every bundle command below.
export BUNDLE_VAR_sql_warehouse_id="<your-warehouse-id>"
export BUNDLE_VAR_control_plane_catalog="<catalog>"
export BUNDLE_VAR_control_plane_schema="model_landscape_control_plane"
# Choose a workspace-unique name of at most 30 lowercase letters, digits, or hyphens.
export BUNDLE_VAR_app_name="model-landscape-<your-suffix>"

databricks bundle deploy -t warehouse_only --profile <profile> &&
databricks bundle run control_plane -t warehouse_only --profile <profile>
```

The bundle creates:

- The **Databricks App** (`<app-name>`) with the warehouse app source.
- The **refresh workflow** (`<app-name>-refresh`) that recomputes drift
  / performance / incidents. The development target pauses its schedule.
- The **tutorial job** (`<app-name>-tutorial`) — two notebooks that
  populate demo data.

### App configuration and refresh schedule

`bundle run control_plane` deploys the source and starts the app. The bundle
writes the runtime configuration, injecting the catalog and schema from your
variables and the warehouse and refresh-job IDs from resource bindings. No
manual workspace source path or edits to `app.yaml` are necessary.

The default `warehouse_only` target uses serverless environment version 4 for
refresh; it requires no classic cluster or node type. The `warehouse_only` and
`dev` targets pause job schedules. Run the scheduler explicitly while testing:

```bash
databricks bundle run refresh_control_plane -t warehouse_only --profile <profile>
```

For an active hourly refresh schedule, deploy and run the `prod` target instead;
review its stable app name and deployment identity in [Deploy to a workspace](deploy.md).
Use the same target, profile, and variable values throughout deployment.

### Run the tutorial

```bash
databricks bundle run tutorial_mlops -t warehouse_only --profile <profile>
```

This runs two notebooks back-to-back:

1. **`01_train_and_ship`** — generates 100k synthetic fraud transactions,
   trains three candidate models, attaches Lens panels (ROC,
   confusion matrix, PR curve, classification report, feature importances,
   learning curve) to the best, registers it in Unity Catalog as Champion.
2. **`02_observe_and_recover`** — scores Champion, fast-forwards 60 days of
   inference with a designed drift narrative (a holiday transaction-mix
   shift on day 26 + a broken pipeline null-spike on day 30), stands up
   monitors, runs the bootstrap refresh, then retrains on recent data and
   ships v2.

Open the app URL that `bundle run control_plane` reports, or find `<app-name>`
in the workspace Apps list. You should see
two monitors, several open incidents from the designed drift, and the F1
recovery after v2 ships.

For the full deploy reference (variables, targets, troubleshooting),
see [Deploy to a workspace](deploy.md). If you're installing into a
pre-existing Databricks App (constrained workspaces), see
[Deploy into an existing app](existing_app.md).

---

## Just the SDK

You want to enrich your existing MLflow runs without standing up the app.
Lens ships in the `model-landscape` package, and a plain install (no extras)
pulls in only what Lens needs. Install the release wheel:

```bash
pip install "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
```

For Databricks Serverless v5+ or DBR ML, use `--no-deps` so pip does not
downgrade the runtime-provided MLflow, NumPy, pandas, Plotly, or scikit-learn:

```bash
pip install --no-deps "https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"
```

The app's own dependencies are in the `[app]` extra
(`"model-landscape[app] @ https://github.com/databricks-solutions/model-landscape/releases/download/v0.3.0/model_landscape-0.3.0-py3-none-any.whl"`);
the SDK does not need them. See the [Lens SDK guide](lens.md#install) for every
extra. The earlier standalone `mlflow-lens` 0.2.0 package is deprecated.

### Supported MLflow and runtime environments

The SDK supports MLflow 2.20 and the MLflow 3.x APIs. The compatibility check
runs the full SDK suite plus app discovery/artifact integration tests against
three independently resolved environments:

| Check | MLflow | SQL connector |
| --- | --- | --- |
| Declared floors | 2.20.0 | 3.7.5 |
| Latest 2.x | `>=2.20,<3` | `>=3.7.5,<4` |
| Latest 3.x | `>=3,<4` | `>=4,<5` |

Run `uv run --frozen --extra dev python scripts/check_mlflow.py` to execute the
matrix, or add `--leg floor`, `--leg mlflow2`, or `--leg mlflow3` for one check.
The script prints resolved versions, uses disposable environments, and preserves
`uv.lock` and the development environment. It requires access to your configured
package index. `scripts/check.sh` includes the matrix before the root suite.
GitHub Actions remains disabled pending approval; PRs must include local results.

The SDK metadata keeps floor-only bounds to avoid forcing managed runtimes to
downgrade. Those bounds do not certify future MLflow majors; the compatibility
matrix covers 2.x and 3.x. Only the MLflow 3 checks exercise LoggedModel outputs;
the corresponding tests skip on MLflow 2.

For Databricks, check the environment's installed dependencies before using
`--no-deps`: Python >=3.10, MLflow >=2.20, NumPy >=1.26, pandas >=2.2,
Plotly >=5.24, and scikit-learn >=1.5. Serverless environment version 4 supports
the app's refresh workflow; the Serverless version 5 ML base environment is an
SDK installation target. Classic refresh defaults to DBR 15.4; DBR ML and other
SDK environments need the dependency versions above. A runtime label alone does
not guarantee compatibility. Local matrix results do not replace workspace
validation of Spark behavior or visual checks in the browser.

### Log your first panel

```python
import mlflow
from sklearn.datasets import load_breast_cancer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split

from model_landscape.lens.classifier import roc_auc, confusion_matrix

X, y = load_breast_cancer(return_X_y=True)
X_tr, X_te, y_tr, y_te = train_test_split(X, y, random_state=0)
model = LogisticRegression(max_iter=500).fit(X_tr, y_tr)

mlflow.set_experiment("/Users/me@databricks.com/lens-demo")
with mlflow.start_run():
    roc_auc(model, X_te, y_te, log=True)
    confusion_matrix(model, X_te, y_te, log=True)
```

The run gets four artifacts:

```text
lens/panels/
├── roc_curve.json         # raw fpr/tpr/auc per class
├── roc_curve.html         # interactive Plotly figure
├── confusion_matrix.json
└── confusion_matrix.html
```

Plus tags `lens.panel.roc_curve=true`, `lens.figure.roc_curve=true`, and
similar for the confusion matrix. Open the run in MLflow → Artifacts →
`lens/panels/`. The `.html` files render inline as interactive figures.

### Without a fitted model

Every quick function has a pre-computed entry point — `.from_scores`,
`.from_predictions`, or `.from_values`:

```python
roc_auc.from_scores(y_true, y_score, log=True)
confusion_matrix.from_predictions(y_true, y_pred, labels=[0, 1], log=True)
```

### What else is there

- [SDK concepts](concepts.md) — the data-plus-figure model, panel
  registry, tag conventions.
- [API reference](api.md) — every quick function, every parameter.
- [Panel gallery](gallery.md) — one rendered example per quick function so
  you can see what each one produces.
