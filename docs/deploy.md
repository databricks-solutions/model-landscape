# Deploy to a workspace

This is the step-by-step path to deploy Model Landscape into your own Databricks workspace before handing it to a client.

## Choose a deployment mode

Model Landscape supports two modes:

1. `warehouse_only`
   Use this for serverless refresh, including serverless-only workspaces.

2. `dev` or `prod`
   These targets retain classic Spark refresh compute and require a node type.
   Use `prod` for an active hourly schedule; Lakebase projections remain optional.

## What you need before deploy

You need a workspace with:

- Databricks CLI 1.28.0 or newer with auth already working
- one SQL warehouse
- privileges to create or run a Spark-capable Databricks workflow job
- serverless compute for `warehouse_only`, or an approved node type for classic `dev` / `prod` refresh
- privileges to deploy apps and workflows
- privileges to write into a chosen Unity Catalog namespace for the control plane
- optional privileges to create:
  - the control-plane catalog if you want Model Landscape to create it from the UI
  - a test catalog/schema for scratch data
  - the Lakebase database if using Lakebase mode

If you use Lakebase mode, you also need a Lakebase database user for the refresh workflow. In many workspaces this is the user or service principal that will run the job.

If you already have an app and want to keep its existing compute and app service principal, use the dedicated manual walkthrough:

- [Existing App Deployment](existing_app.md)

If the app already exists, do not use the generic `bundle deploy` path below with that same app name unless you first bind the bundle app resource to the existing app. Otherwise Databricks tries to create the app resource again and the deploy fails with an "App already exists" error.
If the operator cannot manage the app's `sql_warehouse` resource, do not keep retrying that bind/deploy path. Use the generated manual existing-app source path from [`notebooks/prepare_existing_app_source.py`](https://github.com/databricks-solutions/model-landscape/blob/main/notebooks/prepare_existing_app_source.py) instead.
The manual guide also now includes a detailed refresh-job creation and verification sequence for that path, including `jobs create`, `jobs reset`, `jobs get`, `jobs run-now`, and the `REFRESH_JOB_ID` hardening step.
If the customer workspace already has a shared refresh job, prefer reusing that exact job ID by resetting it to the generated `refresh-job.json` contract and then wiring the app with `REFRESH_JOB_ID`.

Use Databricks CLI **1.28.0 or newer**. The bundle uses inline app configuration:

- the SQL warehouse and refresh job bindings grant the app `CAN_USE` and
  `CAN_MANAGE_RUN`, respectively, and supply their IDs through `valueFrom`
- `user_api_scopes: [sql]` turns on Databricks Apps user authorization, so the
  app reads source tables as the signed-in user (see
  [Who reads what](#who-reads-what)); `REQUIRE_USER_AUTH=true` makes a missing
  user token an error rather than a silent fallback to the app service principal
- catalog and schema come from bundle variables; the default app configuration
  omits unused optional settings because empty inline values fail deployment validation
- the CLI resolves those references and writes the deployed `app.yaml`; the checked-in
  template contains no workspace IDs
- `bundle run control_plane` deploys the app source and starts the app
- the shared Spark workflow handles each monitor's configured cadence; `warehouse_only`
  uses serverless environment version 4 in `STANDARD` mode, while `dev` / `prod`
  retain classic job clusters
- `warehouse_only` and `dev` pause job schedules because they use development mode;
  invoke `bundle run refresh_control_plane` explicitly, or use `prod` for an active
  hourly schedule

Development app names default to `model-landscape-${workspace.current_user.domain_friendly_name}`.
App names must remain workspace-unique and contain at most 30 lowercase letters,
digits, or hyphens. Supply a shorter `app_name` when necessary, or when deploying
multiple targets into one workspace. The `prod` target defaults to `model-landscape`.

The bundle sets `REFRESH_JOB_ID` to its own refresh workflow. Manual existing-app
deployments can still set `REFRESH_JOB_ID` or fall back to `REFRESH_JOB_NAME`.
An optional second bootstrap workflow requires its own configuration and grant;
the standard bundle creates one shared refresh workflow.

If no shared refresh workflow exists in the workspace yet, onboarding can still save the monitor config, but no scheduled pickup can happen until that shared workflow is created and the app points at it.

## Permission matrix

### Who reads what

The app uses two identities:

| Read or write | Identity |
| --- | --- |
| Onboarding scans and previews of source and labels tables, column discovery, distinct-value sampling, labels join profiling, source validation on save, and raw source-row fallbacks on dashboard pages | Signed-in user, through the `X-Forwarded-Access-Token` header (Databricks Apps user authorization, `sql` scope) |
| Control-plane reads and writes: monitor configs, runtime state, metrics, incidents, refresh runs; Setup DDL; Lakebase projections | App service principal |
| Scheduled and on-demand refresh runs | The refresh job's run-as identity |
| MLflow experiment and registered-model lookups during onboarding | App service principal (not yet on behalf of the user) |

If no user token arrives (local development, or user authorization is off),
`REQUIRE_USER_AUTH` decides:

- `true` (set in `app.yaml` and `resources/app.yml`): source reads fail with a
  message asking the app owner to enable user authorization. Control-plane
  pages keep working.
- `false` (the code default, for local development): source reads fall back to
  the app service principal and the app logs a warning. Only use this when
  every app user may see every table the service principal can read.

The refresh job still reads source tables with its own identity, and every app
user can see the metrics it publishes (drift, quality, performance, incidents).
Per-user Unity Catalog permissions protect raw rows and previews, not those
aggregates.

User authorization is in Public Preview. A workspace admin can restrict which
scopes apps may request; if `sql` is not allowed, either allow it or set
`REQUIRE_USER_AUTH=false` and grant the app service principal source access.

### Grants

Treat permissions as identity-specific:

- Deployer or platform operator:
  deploy apps and workflows, select the SQL warehouse, and provision or approve the control-plane namespace.
- Deployer or platform operator, when adding app resources manually in the Databricks Apps UI:
  `Can manage` on the app and `Can manage` on the resource being attached, such as the SQL warehouse.
- Each signed-in app user who onboards monitors or opens raw-row views:
  `CAN USE` on the app; `CAN USE` on the SQL warehouse; `USE CATALOG` and `USE SCHEMA` on each source and labels table's catalog and schema; `SELECT` on each source and labels table. A user without `SELECT` sees a permission error, not the service principal's data.
- App (user authorization):
  the `sql` user API scope (`user_api_scopes` in `resources/app.yml`, or Settings > User authorization in the Apps UI). The scope only limits what the forwarded token can do; the grants above still apply.
- App service principal:
  `CAN_USE` on the SQL warehouse; control plane `USE CATALOG`, `USE SCHEMA`, `SELECT`, `MODIFY`. Source data `USE CATALOG`, `USE SCHEMA`, `SELECT` only if `REQUIRE_USER_AUTH=false`.
- App service principal, if you want full in-app job management:
  `CAN MANAGE` on the shared refresh workflow. This covers shared wake-interval edits from `Monitor Settings -> Admin` and also satisfies the weaker `Run now` permission requirement.
- App service principal, if you want onboarding to accelerate the first run with `Run now`:
  `CAN MANAGE RUN` on the shared refresh workflow is the minimum direct-trigger grant if you do not want to grant `CAN_MANAGE`.
- App service principal, if Setup should create missing objects:
  `CREATE TABLE` in the control-plane schema; `CREATE SCHEMA` if the schema may not exist yet; `CREATE CATALOG` only if you intend to use the `Create catalog if missing` toggle.
  If the schema and tables already exist, Setup now reuses them and does not require those create privileges just to pass the control-plane step.
- Refresh workflow identity:
  `CAN_USE` on the SQL warehouse; source data `USE CATALOG`, `USE SCHEMA`, `SELECT`; control plane `USE CATALOG`, `USE SCHEMA`, `SELECT`, `MODIFY`. The workflow reads source data and writes monitoring results.
- Optional MLflow-assisted onboarding:
  read access to the target experiment and/or registered model metadata.
- Optional incident alerts (only when `INCIDENT_ALERT_DESTINATION_IDS` or `INCIDENT_ALERT_EMAILS` is set):
  `CREATE TABLE` in the control-plane schema (Setup creates the `unacknowledged_incidents` view), permission to create Databricks SQL alerts, and access to the configured notification destinations. The alert runs as the identity that ran Setup, so that identity also needs `SELECT` on the control plane and `CAN_USE` on the warehouse.
- Optional Lakebase app reads or workflow sync:
  permission to resolve the Lakebase instance and connect to the target database; workflow sync also needs write access to the target Lakebase schema.
  The bundle does not declare Lakebase as an app resource because Lakebase is optional (`lakebase_instance_name` defaults to empty); grant this out of band.

## Variables you must supply

For `warehouse_only`, Model Landscape expects:

- `sql_warehouse_id`
- `control_plane_catalog`
- `control_plane_schema`

There is no checked-in bundle default for `control_plane_catalog` or `control_plane_schema` anymore. Pass the real namespace for every workspace explicitly so the shared refresh job and the app point at the same control plane.

Example for a Hive Metastore deployment:

```bash
--var "control_plane_catalog=hive_metastore" \
--var "control_plane_schema=model_landscape_control_plane"
```

Hive Metastore remains supported for setup, refresh, and archive/restore workflows, but permanent monitor deletion is disabled there because Model Landscape cannot assume atomic multi-table cleanup. Use Unity Catalog managed control-plane tables if operators need `Delete Monitor And History`.

Optional but important when you do not want the default names:

- `app_name`
- `refresh_spark_version`
  default `"15.4.x-scala2.12"`
- `refresh_data_security_mode`
  default `USER_ISOLATION`
- `refresh_num_workers`
  default `4`
- `refresh_timeout_seconds`
  default `14400`

Large-table tuning knobs:

- `REFRESH_SAMPLE_ROWS_PER_DAY`
  default `50000`
- `REFRESH_MAX_ROWS_PER_WINDOW`
  default `250000`
- `FEATURE_DETAIL_SAMPLE_ROWS_PER_DAY`
  default `50000`
- `FEATURE_DETAIL_MAX_ROWS`
  default `200000`
- `REFRESH_STALE_RUN_MINUTES`
  default `75`

These are app and workflow environment variables, not bundle vars. They cap pandas-side window loads so one extremely large monitor does not force a full-table in-memory read, and they control when the shared scheduler automatically marks an abandoned `running` refresh as failed so the monitor can be retried later.
The Spark refresh workflow no longer depends on those caps for core metric generation; they mainly govern bounded pandas fallback reads and detail views. The Spark refresh repository also clamps monitor-level worker fanout to `1` by default so one driver session is not shared across concurrent monitor threads unless you override that behavior intentionally.

For `dev` or `prod`, Model Landscape expects:

- `refresh_node_type_id`
- `sql_warehouse_id`
- `control_plane_catalog`
- `control_plane_schema`
- `lakebase_instance_name`
- `lakebase_database_name`
- `lakebase_pguser`

## 1. Cleanup if you are re-deploying

If you manually deleted the app or are reusing a workspace with old bundle state, clean up the stale workspace bundle directory first:

```bash
databricks workspace delete /Workspace/Users/<your-email>/.bundle/model-landscape --recursive
```

Do this before the next `databricks bundle deploy`.

## 2. Validate locally

From the repo root:

Warehouse-only:

```bash
cd <repo-root>
python3 -m pytest
python3 -m pip wheel --no-deps --no-build-isolation --wheel-dir dist .

databricks bundle validate \
  -t warehouse_only \
  --var "sql_warehouse_id=<sql-warehouse-id>" \
  --var "refresh_node_type_id=<spark-node-type-id>" \
  --var "control_plane_catalog=<control-plane-catalog>" \
  --var "control_plane_schema=<control-plane-schema>"
```

The local test suite now includes Spark-refresh regressions. Run it from an environment with the repo dev dependencies installed so `pyspark` is present; those Spark-specific tests still skip automatically when no local Java runtime is available.

`warehouse_only` runs refresh on serverless and does not require a node type.
For `dev` / `prod`, set `refresh_node_type_id` for classic compute. Classic clusters
default to `refresh_data_security_mode=USER_ISOLATION`; use `SINGLE_USER` only when
your workspace policy requires it. Spark Connect refresh skips explicit DataFrame
caching; classic refresh retains it. Serverless `STANDARD` suits the hourly batch
schedule and can take several minutes to start.

Lakebase-enabled:

```bash
python3 -m pip wheel --no-deps --no-build-isolation --wheel-dir dist .

databricks bundle validate \
  -t dev \
  --var "sql_warehouse_id=<sql-warehouse-id>" \
  --var "refresh_node_type_id=<spark-node-type-id>" \
  --var "control_plane_catalog=<control-plane-catalog>" \
  --var "control_plane_schema=<control-plane-schema>" \
  --var "lakebase_instance_name=<lakebase-instance-name>" \
  --var "lakebase_database_name=<lakebase-database-name>" \
  --var "lakebase_pguser=<lakebase-db-user>"
```

Expected result:

- tests pass
- bundle validation succeeds
- the wheel build succeeds and `dist/` holds exactly one `model_landscape-*.whl` (the build clears stale wheels first)

The wheel's core dependencies cover only the Lens SDK. Bundle resources that
run app code install the `[app]` extra: serverless environments list
`model_landscape-*.whl[app]`, and the classic refresh cluster, whose `whl`
library cannot request extras, lists the `[app]` requirements as `pypi`
libraries next to the wheel. The app itself installs from the root
`requirements.txt`, which is exported from `uv.lock` with `--extra app`.

If local bundle validation fails with a repo-local `.databricks/bundle` permission error, fix or remove that local bundle directory and rerun. That is a workstation ownership issue, not a Model Landscape bundle contract issue.

If local bundle validation fails while downloading or verifying Terraform, for
example with `openpgp: key expired`, treat it as a local Databricks
CLI/Terraform checksum verification issue. Upgrade the Databricks CLI or clear
the local bundle/Terraform cache, then rerun validation before changing bundle
configuration. This is a local release-gate blocker, not evidence that the
checked-in bundle contract is invalid.

Bundle validation is intentionally a local/workspace release gate. It is not a
default GitHub CI job unless workspace secrets and a validation workspace are
configured later.

Before calling the build broadly customer-ready, run these focused workspace release gates in addition to the local validation above:

- open Overview with at least two active monitors and confirm the bulk latest-quality/latest-drift queries render normally in a real Databricks workspace
- run at least one real Spark bootstrap and one incremental Spark refresh in Databricks; local skipped Spark tests are not enough proof for 20M-100M/day tenants
- force a severe numeric drift case where the latest current window sits fully outside the baseline range and confirm Drift still shows finite PSI / JS / KL values instead of blanks or warnings
- open feature detail and prediction detail on a window whose newest rows land later in the `window_end` day and confirm those same-day rows are still included

If you know the workspace will monitor very large or very wide inference tables, set the large-table caps deliberately before deploy rather than discovering OOM pressure during the first backfill. Lowering the caps is usually safer than immediately scaling compute.

## 3. Deploy the bundle

This section assumes the bundle is managing creation of the Databricks App resource.
If the app already exists and you want to preserve its current service principal, use [Existing App Deployment](existing_app.md) instead of this section.

Set variables in the shell that will run **all** bundle commands, so deploy and
run resolve the same configuration:

```bash
export BUNDLE_VAR_sql_warehouse_id="<sql-warehouse-id>"
export BUNDLE_VAR_control_plane_catalog="<control-plane-catalog>"
export BUNDLE_VAR_control_plane_schema="<control-plane-schema>"
export BUNDLE_VAR_app_name="model-landscape-<your-suffix>"
```

Warehouse-only:

```bash
databricks bundle validate --strict -t warehouse_only --profile <profile>
databricks bundle deploy -t warehouse_only --profile <profile> &&
databricks bundle run control_plane -t warehouse_only --profile <profile>
```

For classic refresh with Lakebase synchronization, also set the existing database
configuration before deploying. Configure app-side Lakebase reads through the
Workspace Setup fields, or add nonempty Lakebase environment entries to the app
resource's `config.env`. Do not add empty optional entries:

```bash
export BUNDLE_VAR_refresh_node_type_id="<spark-node-type-id>"
export BUNDLE_VAR_lakebase_instance_name="<lakebase-instance-name>"
export BUNDLE_VAR_lakebase_database_name="<lakebase-database-name>"
export BUNDLE_VAR_lakebase_pguser="<lakebase-db-user>"

databricks bundle deploy -t dev --profile <profile> &&
databricks bundle run control_plane -t dev --profile <profile>
```

Both development targets pause scheduled triggers. For manual scheduler pickup:

```bash
databricks bundle run refresh_control_plane -t warehouse_only --profile <profile>
# Use -t dev if that is where you deployed.
```

For an active hourly schedule, use `prod` consistently for validate, deploy, and
run. Its app name is stable across deployments, so review the name and permissions
first. Bundle state stays in the deploying user or service principal's workspace
folder; use the same deployment identity for subsequent production updates:

```bash
# Use a stable workspace-unique production name.
export BUNDLE_VAR_app_name="model-landscape"
export BUNDLE_VAR_refresh_node_type_id="<spark-node-type-id>"
databricks bundle validate --strict -t prod --profile <profile>
databricks bundle deploy -t prod --profile <profile> &&
databricks bundle run control_plane -t prod --profile <profile>
```

Expected result:

- the app starts with the selected warehouse and control-plane namespace
- its refresh-job ID matches the bundle-managed workflow
- the platform grants the app `CAN_USE` on the warehouse and `CAN_MANAGE_RUN` on the job
- the refresh workflow uses serverless Spark in `warehouse_only` and classic Spark
  in `dev` / `prod`; its hourly trigger runs in `prod`
  and remains paused in development targets

For Git or manual deployments, generate a configuration with literal values
using [Existing App Deployment](existing_app.md). The inline bundle configuration
only applies to bundle-managed deployments.

## 4. Grant the app access

Replace `model-landscape` in the permission examples below with your deployed
app name (`BUNDLE_VAR_app_name`).

Model Landscape creates an app service principal automatically, but it does not receive warehouse or Unity Catalog access by default.
Also do not assume the bundle's `sql_warehouse: CAN_USE` binding is sufficient forever. If the app is started, source-deployed, restarted, or otherwise managed outside the bundle lifecycle, explicitly verify the warehouse grant after deployment.
If you add or edit the `sql_warehouse` app resource manually in the Databricks Apps UI, the operator doing that must have `Can manage` on both the app and the warehouse.

Find the app identity:

```bash
databricks apps get model-landscape -o json
```

Then grant the app identity all of the following:

- `CAN_USE` on the SQL warehouse used by Model Landscape
- read/write access to the control-plane catalog/schema/tables
- read access to the source data catalog/schema/tables only if `REQUIRE_USER_AUTH=false`; otherwise grant source access to the users instead (see [Grants](#grants))
- if Model Landscape should create the control-plane tables itself, `CREATE TABLE` in the control-plane schema

Treat the warehouse grant as a post-deploy check, not a one-time assumption. After every `databricks bundle run control_plane` or manual app deployment, verify the same app identity still has `CAN_USE` on the configured SQL warehouse and regrant it if the app shows warehouse-access errors.
If you want the app to accelerate onboarding with `Run now`, also verify `CAN MANAGE RUN` on the refresh workflow. If that permission is unavailable, the shared hourly job still remains the default pickup path only if that workflow already exists and the app is wired to it through `REFRESH_JOB_ID` or `REFRESH_JOB_NAME`.
If `REFRESH_JOB_ID` is set, use that exact job as the permission target and grant the app service principal `CAN_MANAGE_RUN` on job `<REFRESH_JOB_ID>`.
If you configure `BOOTSTRAP_REFRESH_JOB_ID` for the optional second lane, grant the app service principal `CAN_MANAGE_RUN` on that second job too if you expect direct `Run First Refresh` acceleration through it. Without that grant, onboarding should still work in scheduler-only mode through the main shared workflow.
If you want operators to edit the shared wake interval from `Monitor Settings -> Admin`, also grant the app service principal `CAN_MANAGE` on the shared refresh workflow. Without that grant, the app will show the current schedule read-only and tell the operator to update the job externally.

For large-table customers, also verify that the deployed app and shared refresh workflow configuration include the intended readback/fallback settings:

- `REFRESH_SAMPLE_ROWS_PER_DAY`
- `REFRESH_MAX_ROWS_PER_WINDOW`
- `FEATURE_DETAIL_SAMPLE_ROWS_PER_DAY`
- `FEATURE_DETAIL_MAX_ROWS`

At a minimum, the app identity and the scheduled refresh job identity must be able to do this:

- source data: `USE CATALOG`, `USE SCHEMA`, `SELECT`
- control plane: `USE CATALOG`, `USE SCHEMA`, `SELECT`, `MODIFY`

Additionally:

- app identity: `CAN MANAGE RUN` on the refresh job only if the app should accelerate onboarding with `Run now`
- refresh job Run as identity: the data and control-plane privileges above, because `Run now` uses the job owner's or Run as identity's privileges for the actual compute

If you want Model Landscape to initialize the control plane from the UI, the identity running setup also needs create privileges in that namespace.

## 5. Open the app

Open the deployed Databricks App named `model-landscape`.

Verify:

- the title is `Model Landscape`
- `SQL_WAREHOUSE_ID` is populated
- `REFRESH_JOB_ID` is populated or `REFRESH_JOB_NAME` matches the deployed workflow name
- the `Control Plane Catalog` and `Control Plane Schema` fields point at the namespace you intend to use
- by default, `USE_LAKEBASE_READ_MODEL` reflects the deployed app environment and will usually be `false`
- if you want fast app reads, enter `Lakebase Instance Name` and `Lakebase Database Name` in the setup card before loading the dashboard
- in warehouse-only mode, the app may show an informational banner recommending Lakebase if the workspace exposes Lakebase instances

## 6. Initialize the control plane

In the app `Setup` step, click `Setup Control Plane`.

The wizard does not unlock the `Discover` step until setup succeeds for the current control-plane namespace. If setup fails, fix the underlying issue and click `Setup Control Plane` again to retry. After redeploying a newer Model Landscape build into an existing workspace, rerun `Setup Control Plane` once so additive schema migrations are applied. That rerun is intentionally idempotent: existing columns/tables are checked before additive `ALTER TABLE` migrations are attempted. Setup also backfills legacy completed `refresh_runs` rows so older bootstrap runs gain `generation_id` and `published_at`, which makes pre-generation monitors visible to the new published-generation readers again. For labeled monitors that already have persisted performance data but predate `daily_label_metrics`, setup now also queues a one-time `performance_repair` so the next scheduled repair run backfills those daily labeled facts automatically. If those facts are still missing, later `performance_repair` runs also bypass the unchanged-label-watermark fast skip until the backfill succeeds.

Then click `Validate Workspace Wiring`.

Expected readiness modes:

- `fully_ready`: the app can save monitors and trigger bootstrap immediately
- `scheduler_only`: the app can save monitors and rely on the scheduled shared workflow pickup path

When the readiness card shows `Immediate Bootstrap: Grant CAN_MANAGE_RUN on job <id>`, the workflow wiring is fine and the missing step is the Databricks job permission grant for the app service principal.
When the readiness card shows `Immediate Bootstrap: Verification unavailable`, the app could not inspect the workflow ACL. Direct trigger may still work, so test `Run First Refresh` before assuming the grant is missing.

If the readiness card stays `not ready`, onboarding is intentionally blocked until the shared workflow wiring is fixed.

Recommended:

- point the app at a pre-created namespace
- leave `Create catalog if missing` off unless you are using an admin identity and intentionally want Model Landscape to create the catalog
- keep the app namespace fields aligned with the bundle `control_plane_catalog` / `control_plane_schema` vars so the workflow and the app write to the same place
- for Git/manual app deploys, stamp those same catalog/schema values into the deployed `app.yaml`; the repo template is intentionally blank and should not be treated as a workspace default
- if you want app-side Lakebase reads immediately, fill in `Lakebase Instance Name` and `Lakebase Database Name` first
- prefer `REFRESH_JOB_ID` over `REFRESH_JOB_NAME`; name lookup is still supported but treated as a fallback

Expected result:

- the Unity Catalog control-plane tables are created
- if Lakebase session fields are populated, the Lakebase projection schema is created too

Verify in SQL:

```sql
SHOW TABLES IN <control-plane-catalog>.<control-plane-schema>;
```

Expected:

- `monitor_configs`
- `drift_metrics`
- `quality_metrics`
- `quality_history`
- `daily_quality_profiles`
- `daily_feature_profiles`
- `performance_metrics`
- `daily_performance_profiles`
- `performance_bin_specs`
- `incidents`
- `incident_history`
- `incident_actions`
- `refresh_runs`
- `comparison_windows`
- `monitor_runtime_state`

### Optional: incident alerts

Model Landscape delivers incident alerts through one Databricks SQL alert per control plane instead of sending notifications itself. Setup (the app `Setup Control Plane` button, or `model-landscape-setup`) creates or updates that alert whenever recipients are configured, and rerunning setup applies configuration changes. Nothing is created when no recipients are set.

| Variable | Default | Meaning |
|---|---|---|
| `INCIDENT_ALERT_DESTINATION_IDS` | empty | Comma-separated notification destination IDs (email, Slack, PagerDuty, Microsoft Teams, webhook). A workspace admin creates destinations under workspace settings → Notifications. |
| `INCIDENT_ALERT_EMAILS` | empty | Comma-separated user emails to subscribe directly. |
| `INCIDENT_ALERT_MIN_SEVERITY` | `critical` | `critical` alerts only on critical incidents; `warning` includes warnings. |
| `INCIDENT_ALERT_SCHEDULE` | `0 */15 * * * ?` | Quartz cron for evaluating the alert. |
| `INCIDENT_ALERT_TIMEZONE` | `UTC` | Time zone for the schedule. |
| `INCIDENT_ALERT_RETRIGGER_SECONDS` | `3600` | Re-notify while incidents stay unacknowledged; `0` notifies once per triggered period. |
| `INCIDENT_ALERT_NAME` | `Model Landscape unacknowledged incidents (<catalog>.<schema>)` | Alert display name; setup finds and updates the alert by this name. |
| `MODEL_LANDSCAPE_APP_URL` | empty | App URL to include in the alert description as a link to the Incidents page. |

The alert queries `<control-plane-catalog>.<control-plane-schema>.unacknowledged_incidents` (open incidents in the latest published generation that nobody has acknowledged for the incident's current episode) and triggers when it returns any rows. Acknowledging the incidents on the Incidents page returns the alert to OK and stops re-notification. If alert creation fails, setup still completes and shows a warning with the error.

## 7. Load test data

Run the MLOps tutorial to generate realistic demo data with intentional drift:

```bash
databricks bundle run tutorial_mlops
```

The tutorial generates fraud detection and predictive maintenance scenarios
with calibrated drift patterns. See `tutorial/README.md` for details.

## 8. Create the first monitor

In the app:

1. Continue to the `Discover` step and set the source table:
   - `main.model_landscape_demo.inference_logs`
2. Optional draft inputs:
   - `Optional Labels Table`: `main.model_landscape_demo.labels`
   - `Optional MLflow Experiment`: `<your experiment path>` if you want lineage-assisted discovery
   - `Optional Registered Model`: `<catalog>.<schema>.<model>` if you want registry-assisted discovery
3. Click `Discover`
   If you entered a labels table, the app should also show:
   - labels table columns and sample rows
   - detected `Join Column`, `Label Column`, and `Order Column`
   - join validation with matched rows, unmatched rows, and duplicate label keys
   Discovery should prefer the shared string key if both tables expose one, accept ISO timestamp strings as timestamp/order candidates, and keep all detected numeric features selected by default.
   If the labels join shows `matched=0`, treat that as an error and fix the join column before continuing.
   If your inference table already contains the true labels, leave `Optional Labels Table` blank and confirm the inferred `Label Column In Source` instead.
4. Continue to the `Confirm` step. The core fields should already be inferred. Use:
   - `Display Name`: `Fraud Model Demo`
   - `Model Key`: `fraud_model_demo`
   - `Problem Type`: `classification`
   - `Baseline Policy`: `Rolling`
   - `Baseline Days`: `7`
   Fixed baselines are also supported here if you want to compare against a known-good historical window instead of trailing windows.
   After the first successful refresh, a stable comparison window should still render the Performance page with KPI cards, charts, and an informational stability message instead of an empty state.
5. Open `Advanced mappings and overrides` and confirm:
   - `Timestamp Column`: `event_ts`
   - `Model ID Column`: `model_id`
   - `Monitored Model ID Value`: `fraud_model_v1`
   - `Prediction Column`: `prediction`
   - `Entity ID Column`: `entity_id`
   - `External Labels Join Column`: `entity_id`
   - `External Label Column`: `label`
   - `External Labels Order Column`: `label_timestamp`
   If the same join column name exists in both inference and labels tables, `Entity ID Column` can be left blank and Model Landscape will reuse the shared join column on the inference side.
   Hyphenated feature or slice columns such as `us-central1` are supported and should not require renaming before onboarding.
   If you are using labels from the inference table itself, keep `Optional Labels Table` empty and set `Label Column In Source` instead of the external-label fields.
6. In the same `Advanced` section, confirm features:
   - `amount`
   - `velocity_7d`
   - `device_score`
   Model Landscape now keeps the full detected numeric feature set on by default. If your real table has dozens of numeric features, the first refresh may still take longer, but the app should not silently trim the contract.
7. Continue to `Activate` and confirm:
   - `Drift / Quality Refresh`: `Every 6 Hours`
   - `Performance Refresh`: `Daily (7-Day Repair)` when labels are enabled
   - `Enable scheduled refreshes for this monitor`: on
   - `Tracked Performance Metrics`: `F1 Score`, `Precision`, `Recall`
   - `Default Performance Metric`: `F1 Score`
8. Click `Save Monitor`

Expected result:

- the config is saved
- the monitor is marked `pending bootstrap` in `monitor_runtime_state`
- the app returns immediately instead of blocking on the refresh computation
- if the app has `CAN MANAGE RUN`, the shared refresh job is triggered asynchronously for bootstrap
- if the app cannot resolve the workflow or lacks `Run now` permission, the monitor is still saved; automatic pickup only happens if the shared hourly workflow already exists and the app is wired to it through `REFRESH_JOB_ID` or `REFRESH_JOB_NAME`
- if the monitor stays `pending bootstrap`, the `Monitor Settings` page exposes `Run First Refresh` so the operator can retry the selected monitor after fixing workflow wiring or permissions
- inside the shared job, monitor refreshes can run concurrently, but only up to the configured `MAX_PARALLEL_REFRESH_WORKERS` cap and never with two scopes for the same model in one scheduler pass
- if one monitor hits an unexpected worker-level exception, that result is recorded as a failed monitor refresh instead of aborting the whole shared batch
- each monitor scope is processed from one bounded projected source-range load, and the workflow derives the persisted window/history rows from the daily profile layer built for that range instead of re-querying every comparison window
- on incremental runs, the workflow also reuses already-persisted daily profile facts for the affected date span before rewriting the touched window/history rows
- when the Spark repository is active, those fact/window/history rewrites are written back through Spark/Delta persistence rather than row-batch warehouse inserts
- `quality_metrics` stays model-wide because the workflow rebuilds that compatibility row from all persisted `daily_quality_profiles`, not just from the bounded incremental slice
- numeric performance buckets stay stable across runs because the workflow stores canonical `performance_bin_specs` per monitor feature and reuses them during later performance repair
- for labels stored directly in the inference table, performance repair compares an opaque label-freshness signature over the repair horizon, so late backfills on older rows still trigger recompute
- the cadence you selected in the review step is stored with the monitor and can be edited later from the `Monitor Settings` page
- the selected built-in performance metrics and default metric are stored with the monitor and drive both refresh persistence and the Performance-tab selector
- the monitor appears in the app
- after the workflow finishes, the new monitor appears on the overview page and the analysis pages can load it
- the first refresh still backfills historical daily comparison windows immediately instead of writing only a single latest snapshot

## 9. Verify persisted state

Verify the warehouse system of record after the triggered workflow finishes:

```sql
SELECT model_key, display_name, source_table, status
FROM <control-plane-catalog>.<control-plane-schema>.monitor_configs
WHERE model_key = 'fraud_model_demo';

SELECT model_key, total_rows, min_date, max_date
FROM <control-plane-catalog>.<control-plane-schema>.quality_metrics
WHERE model_key = 'fraud_model_demo';

SELECT model_key, COUNT(*) AS quality_windows
FROM <control-plane-catalog>.<control-plane-schema>.quality_history
WHERE model_key = 'fraud_model_demo'
GROUP BY model_key;

SELECT model_key, COUNT(DISTINCT window_end) AS drift_windows
FROM <control-plane-catalog>.<control-plane-schema>.drift_metrics
WHERE model_key = 'fraud_model_demo'
GROUP BY model_key;

SELECT model_key, COUNT(*) AS incident_events
FROM <control-plane-catalog>.<control-plane-schema>.incident_history
WHERE model_key = 'fraud_model_demo'
GROUP BY model_key;

SELECT model_key, feature_name, metric_name, metric_value
FROM <control-plane-catalog>.<control-plane-schema>.drift_metrics
WHERE model_key = 'fraud_model_demo'
ORDER BY feature_name, metric_name;
```

If Lakebase is configured for the current app session or refresh workflow, verify the Lakebase UI projection:

```sql
SELECT * FROM model_landscape_ui.monitor_inventory ORDER BY display_name;
SELECT * FROM model_landscape_ui.monitor_summary ORDER BY display_name;
SELECT * FROM model_landscape_ui.open_incidents ORDER BY observed_at DESC;
```

Expected result:

- warehouse tables contain the durable metrics
- `quality_windows` is populated immediately after the first refresh for datasets with enough history
- `drift_windows` is populated immediately after the first refresh for datasets with enough history
- `incident_events` is populated when drift crosses thresholds or later recovers across comparison windows
- `refresh_runs` records the refresh mode, status, and window counts for audit/debugging, and each monitor attempt now gets its row before source-range discovery so early skips/failures are auditable too
- `comparison_windows` records one row per logical baseline/current pairing
- `quality_metrics` reflects the full persisted monitor history even after incremental refreshes
- `performance_bin_specs` contains one canonical bucket spec row per numeric feature that participates in performance repair
- if Lakebase is configured for the current app session or refresh workflow, Lakebase tables contain the latest monitor inventory, summary, and open incidents

## 10. Verify the workflow

If the async trigger is not configured or fails, open the workflow `<app-name>-refresh` and run it once manually.

Then repeat the same warehouse checks and, if applicable, the Lakebase checks.

Expected result:

- the workflow completes successfully
- warehouse metrics update
- in `dev` / `prod`, the workflow also updates the Lakebase projection
- in `warehouse_only`, the app can still use Lakebase reads if you entered Lakebase instance/database values in the UI, but scheduled refreshes do not sync Lakebase automatically

## Common failure modes

- Missing SQL warehouse permission:
  - the app opens but scan/setup/refresh calls fail
- Missing control-plane namespace privileges:
  - `Setup Control Plane` fails or refreshes cannot read/write monitor state in the selected namespace
- Shared inference table without `Monitored Model ID Value`:
  - save fails with a validation message because the source contains multiple model IDs
- External labels table with duplicate join keys but no `External Labels Order Column`:
  - save fails with a validation message instead of silently duplicating inference rows
- Missing Lakebase access for the app:
  - monitor summary falls back to the warehouse instead of accelerating
- Missing Lakebase access for the job identity:
  - warehouse metrics refresh, but the Lakebase projection does not update
- App compute stopped:
  - for a bundle-managed app, run `databricks bundle run control_plane -t <target> --profile <profile>` with the original bundle variables
  - for a manual app deployment, use `databricks apps start <app-name> --profile <profile>`
- App resource exists but source is not deployed:
  - for a bundle-managed app, rerun `databricks bundle run control_plane -t <target> --profile <profile>`
  - for a manual app deployment, rerun `databricks apps deploy <app-name> --source-code-path <source-path> --profile <profile>`
- Insufficient source history:
  - the monitor saves, but refresh reports that no comparable baseline/current window exists yet
