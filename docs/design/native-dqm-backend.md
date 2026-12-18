# Design: native Data Quality Monitoring as the default drift/DQ backend

Status: draft for review · Tracks #54 (epic #22)

## Summary

Model Landscape currently computes drift, data quality, and performance metrics
itself: a Spark refresh job reads the inference table, builds daily profiles, and
derives comparison-window metrics into about 18 control-plane tables. Databricks
Data Quality Monitoring (formerly Lakehouse Monitoring) already produces most of
these metrics for an `InferenceLog` profile, on Databricks-managed compute, with
an auto-generated dashboard.

This doc proposes a `native` metrics backend that becomes the default for new
monitors:

1. Model Landscape still owns onboarding, label joins and dedupe, late-label
   repair, thresholds, incidents, and the app.
2. For each monitor it creates and refreshes a native `data_quality_monitor` on a
   table it controls, then reads the native `_profile_metrics` and
   `_drift_metrics` tables.
3. Custom Spark metrics stay only where native output has a documented gap. They
   run as an opt-in add-on, not as the main refresh path.

The existing `custom` backend stays available, so current deployments keep
working until they choose to migrate.

## Goals and non-goals

Goals:

- Stop recomputing metrics that native monitoring already produces.
- Keep the app's pages and incident workflow working against the native tables.
- Leave a migration path per monitor, not a big-bang cutover.

Non-goals:

- Replacing the Model Landscape app with the native auto-dashboard.
- Incident ownership and alert delivery. That work is #56; this doc only makes
  sure the native tables can feed it.
- Splitting the large modules. That is #58, and it should follow this doc,
  because the native backend changes what remains in `spark_refresh.py`.

## What native monitoring produces

These facts come from the Data Quality Monitoring docs, *Data profiling metric
tables → Column schemas for generated tables*.

- **Tables.** Each profile writes two Delta tables into the output schema:
  `{table}_profile_metrics` and `{table}_drift_metrics`.
- **Grouping columns.** Rows are grouped by `window` (start/end), `granularity`,
  `model_id_col`, `log_type` (INPUT/BASELINE), `slice_key`/`slice_value`, and
  `column_name`. Model-level metrics use `column_name = ':table'`. The drift
  table adds `window_cmp` and `drift_type` (BASELINE or CONSECUTIVE).
- **Profile metrics.** `count`, `num_nulls`, `percent_null`, `avg`, `stddev`,
  `min`, `max`, `median`, 1000 `quantiles`, `distinct_count`, and the top 100
  `frequent_items`, plus zero, NaN, length, and size statistics.
- **Classification metrics**, computed when both label and prediction columns are
  set: `accuracy_score`, `precision`, `recall`, and `f1_score` as one-vs-all,
  macro, and weighted structs, plus `confusion_matrix`. `log_loss` and
  `roc_auc_score` also need a probability column. Fairness metrics are computed
  for boolean slices.
- **Regression metrics:** `mean_squared_error`, `root_mean_squared_error`,
  `mean_average_error`, `mean_absolute_percentage_error`, and `r2_score`.
- **Drift metrics.** Numeric columns get `population_stability_index`,
  `ks_test`, and `wasserstein_distance`. Categorical columns get `js_distance`,
  `chi_squared_test`, `tv_distance`, and `l_infinity_distance`. Every column
  also gets deltas: `count_delta`, `avg_delta`, `percent_null_delta`, and others.
- **Windows and baselines.** Windows are tumbling, one per configured
  granularity (for example `1 day` or `1 week`). CONSECUTIVE drift compares a
  window with the previous one. BASELINE drift compares it with a separate
  baseline table.
- **Slices.** `slicing_exprs` adds slices. A boolean expression produces
  true/false slices. A column produces one slice per value, capped at the top
  100 values. Every distinct `model_id_col` value gets its own slice.
- **History.** A new profile looks back only 30 days. Each refresh recomputes
  previously calculated windows using the current configuration.
- **Operations.** Refreshes run on a Quartz cron schedule or on demand, with
  failure email notifications, an editable auto dashboard, and SQL alerts on
  any metric query.
- **API.** `data_quality_monitor` with a `data_profiling_config` containing
  `inference_log` (`granularities`, `model_id_column`, `prediction_column`,
  `problem_type`, `timestamp_column`, and optionally `label_column`). It is also
  available as a bundle resource and a Terraform resource. The older
  `quality_monitors` API still works.

## Mapping: custom tables and metrics to native output

| Model Landscape today | Native equivalent | Verdict |
|---|---|---|
| `quality_metrics`, `quality_history`, `daily_quality_profiles`: row count, null rate, prediction mean/std | Profile rows: `count`, `num_nulls`, `percent_null`, `avg`, `stddev` per column and window | **Covered** |
| `daily_feature_profiles`: per-feature stats, sampled values, histogram edges/counts, top-N | `quantiles` (1000), `frequent_items` (top 100), min/max/avg/stddev | **Covered** for UI distributions; histograms are rebuilt from quantiles |
| `daily_class_quality_profiles`, `daily_class_feature_profiles`: positive/negative class filters | `slicing_exprs`, for example `prediction = 1` and `label = 1` | **Covered** via generated slicing expressions |
| `slice_columns` | `slicing_exprs` with column names | **Covered**, with a cap of the top 100 values per slice column |
| Model id/version scoping on shared tables | `model_id_column` slices | **Covered** |
| Numeric drift: PSI | `population_stability_index` | **Covered**. Values differ slightly because native binning is not the reference-quantile scheme in `analytics/drift.py` |
| Numeric drift: JS divergence, KL divergence | `ks_test`, `wasserstein_distance` (no numeric JS/KL) | **Gap.** Proposal: change the default numeric thresholds to PSI and KS, and drop numeric KL/JS |
| Categorical drift: PSI, JS, KL | `js_distance` (a distance, √divergence), `chi_squared_test`, `tv_distance`, `l_infinity_distance` | **Partial.** Proposal: use JS distance and chi-squared, and convert thresholds (`js_distance = sqrt(js_divergence)` at base 2) |
| Rolling baseline: a sliding N-day window evaluated daily against the preceding N days (`BaselinePolicy.kind = rolling`) | CONSECUTIVE drift over tumbling windows | **Exact only for N = 1** (`1 day` granularity). For N = 7, `1 week` granularity gives weekly tumbling windows, not a daily-sliding 7-day window. **Gap** for N > 1 evaluated daily |
| Fixed baseline date range (`kind = fixed`) | BASELINE drift with `baseline_table` | **Covered**: Model Landscape materializes the date range into a baseline table at onboarding |
| `performance_metrics`, `daily_label_metrics`: f1/precision/recall/accuracy, RMSE/MAE | `:table` rows with `f1_score`/`precision`/`recall`/`accuracy_score`, `root_mean_squared_error`/`mean_average_error` | **Covered** (read the `weighted` field or the positive class from `one_vs_all`) |
| `daily_performance_profiles`, `performance_bin_specs`: performance per feature quantile bin | Boolean `slicing_exprs` per bin range | **Partial.** Possible with generated range expressions, but each bin becomes a slice for every metric, so cost grows quickly. Keep custom, opt-in |
| External labels table joined on an id, deduped, with late labels repaired (`performance_repair`) | Expects labels in the monitored table; recomputes past windows on each refresh | **Model Landscape keeps this** (see the monitored table section). The recompute behavior makes late-label repair automatic once labels land in the monitored table |
| First-run backfill of all history (`bootstrap`), up to `max_comparison_days` | 30-day lookback on creation | **Gap** for history older than 30 days. Keep custom replay, opt-in |
| `comparison_windows`, `refresh_runs`, `monitor_runtime_state`, generation publish/prune | Native refresh history plus `monitor_version` per row | **Replaced** for metrics. `refresh_runs` stays as Model Landscape's audit of its own steps |
| `incidents`, `incident_history`, thresholds and lifecycle | None (only alerts on queries) | **Model Landscape keeps this**; incidents are derived from native drift rows |
| Auto dashboard | Native auto dashboard | Optional link-out; the app stays the primary UI |

## Proposed architecture

```
inference table ─┐
labels table ────┴─► monitored table (Model Landscape-owned, MERGE + dedupe)
                          │
                          ▼
                 native data_quality_monitor (InferenceLog, 1 day, slices, baseline)
                          │  refresh (Databricks-managed)
                          ▼
           {t}_profile_metrics / {t}_drift_metrics
                          │
       ┌──────────────────┼──────────────────────────┐
       ▼                  ▼                          ▼
 read-contract views   incident derivation      optional custom add-ons
 (app pages)           (thresholds → incidents) (rolling N>1, replay, perf bins)
```

### 1. Monitored table

Native monitoring reads labels from the monitored table itself. Model Landscape
therefore keeps one Delta table per monitor (or per shared source):

- If there is no external labels table and no model-version scoping, monitor the
  source table directly. No copy is needed.
- Otherwise, maintain `{namespace}.ml_{model_key}_monitored`: the source rows
  joined to labels with the existing deterministic dedupe
  (`labels_join_col`, `labels_order_col`), written with `MERGE` on the
  entity/timestamp key. Late labels update existing rows. On its next refresh,
  native monitoring recomputes the affected windows, which replaces the custom
  `performance_repair` scope.
- Enable change data feed on the table so native refreshes can be incremental.

This merge is the only heavy step left in Model Landscape's own job, and it is
plain SQL that can run on a serverless SQL warehouse (#55).

### 2. Monitor creation at onboarding

The onboarding flow already collects every input the native monitor needs:

| `MonitorConfig` | `inference_log` / profile config |
|---|---|
| `timestamp_col` | `timestamp_column` |
| `prediction_col` | `prediction_column` |
| `label_col` | `label_column` |
| `prediction_score_col` | `prediction_proba_column` |
| `model_version_col` or `model_id_col` | `model_id_column` |
| `problem_type` | `problem_type` |
| `slice_columns` + class filters | `slicing_exprs` |
| `baseline` (fixed) | `baseline_table` (materialized once from the date range) |
| `drift_cadence_preset` | `schedule.quartz_cron_expression` |
| (always) | `granularities = ["1 day"]`, plus `"1 week"` for rolling N = 7 |

The monitor is created through the SDK `data_quality` API, with the app's
service principal as owner. The control plane stores the native monitor id in
`monitor_configs` (a new column, `native_monitor_id`).

### 3. Read path

To keep the app pages unchanged in the first phase, add SQL views that project
the native tables onto the shapes the pages already read:

- `v_drift_metrics`: unpivots `population_stability_index`, `js_distance`,
  `ks_test.statistic`, and the others into `(feature_name, metric_name,
  metric_value, window_start, window_end, baseline_start, baseline_end)`.
  It filters to `slice_key IS NULL` and maps `window_cmp` or the baseline range
  onto `baseline_*`.
- `v_quality_history` and `v_daily_feature_profiles`: built from profile rows.
- `v_performance_metrics`: built from `:table` rows.

`ControlPlaneRepository` gets a backend switch, so each read method picks the
custom table or the native view based on `monitor_configs.metrics_backend`.

### 4. Incidents

Incident derivation (`services/incidents.py`) already works on drift rows
compared against thresholds. In the native backend it reads `v_drift_metrics`
after each native refresh completes, and writes `incidents` and
`incident_history` as it does today. Threshold names change for the metrics in
the mapping table: `psi` → `population_stability_index`, and `js_divergence` →
`js_distance` with converted values. Existing per-monitor
`threshold_overrides` are migrated with that same conversion.

### 5. Refresh orchestration

The Model Landscape job shrinks to these steps:

1. Merge new source rows and labels into the monitored table.
2. Call `run_refresh` on the native monitor and wait for it to finish.
3. Derive incidents and optional add-on metrics; update the Lakebase projection.

Step 2 runs on Databricks-managed compute. Steps 1 and 3 are SQL-only unless an
add-on is enabled, so the default job no longer needs the 4-worker classic
cluster.

### 6. Custom add-ons (documented gaps only)

Each add-on is off by default, enabled per monitor, and reuses existing code:

| Add-on | When to enable | Code kept |
|---|---|---|
| Rolling N-day baseline evaluated daily (N > 1) | The team needs daily alerts on a sliding weekly window | Window generation in `refresh_engine.py` and numeric drift in `spark_refresh.py` |
| Historical replay older than 30 days | Onboarding a model with long history that must appear from day one | The bootstrap scope |
| Performance by feature bin | The Performance page's per-feature bin breakdown | `daily_performance_profiles`, `performance_bin_specs` |
| Numeric JS/KL divergence | Only if a team relies on those thresholds | `analytics/drift.py` |

## Migration

- Add `monitor_configs.metrics_backend` with values `custom` or `native`.
  Existing monitors stay `custom`. New monitors default to `native` once phase 2
  ships.
- **Per-monitor migration:** create the native monitor, run one refresh, compare
  its drift and performance values with the custom tables over the overlapping
  30 days (#57), and convert thresholds. Then flip the backend; keep custom
  tables read-only for one retention period, then drop them.
- **Incident history** stays in the existing tables. New lifecycle rows carry
  the native metric names.

## Phases

1. **Read-only native.** Create native monitors alongside custom ones, add the
   views, and show native values in a hidden comparison panel. This produces the
   #57 numbers with no change for users.
2. **Native default.** Add the backend switch, incidents from native drift, the
   shrunken refresh job, and threshold migration. New monitors use native.
3. **Add-ons and cleanup.** Make the gap features opt-in, remove dead custom
   paths, then do the #58 module split on what remains.

## Risks and open questions

- **Metric value shifts.** PSI and JS values change because native and custom
  monitoring bin differently. Users see a step change at migration. Mitigation:
  phase 1 comparison and per-monitor threshold conversion.
- **Refresh latency and cost.** Native refreshes recompute past windows. On wide
  tables, measure the refresh duration and serverless cost against the current
  hourly cluster (#57).
- **Slice explosion.** Class filters times slice columns times model ids can
  generate many slices. Cap the generated `slicing_exprs` and document the cap.
- **Permissions.** The app service principal needs `MANAGE` (or ownership) on the
  monitored table and `CREATE TABLE` in the output schema. This adds a check to
  `Validate Workspace Wiring`.
- **Open:** whether rolling N > 1 is used enough to justify keeping the add-on,
  or whether weekly tumbling windows are acceptable.
- **Open:** whether to keep the Lakebase read model, or whether views over the
  native tables are fast enough for the app.
- **Open:** whether to monitor shared multi-model source tables once, with
  `model_id_column` slices, or once per monitor.

## Decisions

The open questions above, with options and recommendations, are written up in
[Decisions: native Data Quality Monitoring backend](native-dqm-decisions.md).
