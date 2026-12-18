# Decisions: native Data Quality Monitoring backend

Status: proposed, awaiting owner decision · Tracks #54 (epic #22) · Follows
[the design doc](native-dqm-backend.md)

The [native backend design](native-dqm-backend.md) ends with open questions.
This page turns each one into a decision with options, a recommendation, and the
code that changes if the recommendation is accepted. The module split (#58)
waits on these answers, because they decide what stays in `spark_refresh.py`.

## Guiding principle

Model Landscape is a Databricks field accelerator. Where Databricks has a native
capability, use it, even if the result is a little different from today's
behavior. Keep custom code only where it adds something that competing
monitoring products offer and Databricks does not. In this repo that means
delayed-label joins and repair, the incident workflow (acknowledgement and
assignees), performance by feature bin, and long history at onboarding.

Facts about native monitoring below come from the Databricks docs:

- [Data profiling overview and limitations][overview]
- [Metric table schemas][output]
- [Create a profile with the API][api]
- [Custom metrics][custom]
- [Lakebase synced tables][synced]

Anything the docs do not state is marked **to verify**.

## Decision 1: default drift metrics and thresholds

**Question.** Should new monitors alert on native drift metrics, and drop
numeric KL and JS divergence by default?

Native drift output per column type ([output]):

| Column type | Native drift metrics |
|---|---|
| Numeric | `population_stability_index`, `ks_test` (struct of `statistic`, `pvalue`), `wasserstein_distance` |
| Categorical | `js_distance`, `chi_squared_test` (struct of `statistic`, `pvalue`), `tv_distance`, `l_infinity_distance` |

There is no numeric JS or KL, and no categorical PSI or KL. The docs describe
`js_distance` only as the Jensen-Shannon distance and do not give a log base.

Today (`services/thresholds.py`) thresholds are keyed by metric name only, so
one `js_divergence` threshold applies to numeric and categorical features alike:
`psi` 0.1/0.2, `js_divergence` 0.05/0.15, `kl_divergence` 0.1/0.3, and
`null_rate` 1.0/5.0 (percent). `services/incidents.py` raises an incident when
`value >= threshold`, so every thresholded metric must get worse as it grows.

### Options

**A. Native metrics as the default (recommended).** Numeric features alert on
PSI and the KS statistic. Categorical features alert on JS distance.
Chi-squared is shown but not thresholded by default.

- User impact: values shift at migration because native binning differs from
  the reference-histogram scheme in `analytics/drift.py`. KL disappears from the
  UI. The native PSI guidance (below 0.1 no significant change, 0.1 to 0.2
  moderate, 0.2 or more significant; see [output]) matches today's PSI defaults,
  so those can stay as they are.
- Code removed: the numeric and categorical histogram, PSI, KL, and JS
  aggregations in `spark_refresh.py` (the two blocks around lines 2540–2890)
  and their pandas twins in `refresh_engine.py`. `analytics/drift.py` stays only
  for the SDK and tests.
- Risk: the KS statistic has no default today. Chi-squared statistics grow with
  sample size, and its p-value gets worse as it falls, which the current
  severity logic cannot express.

**B. Native metrics plus custom drift metrics that rebuild numeric JS and KL.**
Native custom drift metrics are single Jinja expressions over previously
computed aggregates, with no joins or subqueries ([custom]). Rebuilding a binned
divergence from the stored quantiles in that form is unproven (**to verify**),
and it keeps a custom metric definition that customers have to maintain. Not
recommended.

**C. Keep the custom metrics as the default.** No value shift and no migration,
but this keeps the code that #22 sets out to remove and leaves customers paying
for a classic cluster to recompute what native profiling already produces.

### Threshold conversion

| Today | Native default | Override conversion |
|---|---|---|
| `psi` | `population_stability_index` | Copy the warning and critical values |
| `js_divergence` | `js_distance` (categorical only) | Square root of each value (see below) |
| `kl_divergence` | none | Dropped. A monitor with a KL override keeps the custom backend until its owner removes the override |
| (none) | `ks_statistic` (numeric) | New. Placeholder 0.1/0.2, to be set from the #57 comparison |
| `null_rate` (percent) | `percent_null` | Copy, if `percent_null` is also 0–100 (**to verify**) |

The JS conversion depends on the log base. Custom JS divergence uses base 2
everywhere it is computed: `compute_js`, `_categorical_js`, and
`compute_categorical_distribution_metrics` in `analytics/drift.py` call
`np.log2`, and both Spark aggregations in `spark_refresh.py` call `F.log2`.
PSI and KL use the natural log. So today's `js_divergence` is in bits and lies in
[0, 1].

- If native `js_distance` is computed in base 2, then
  `js_distance = sqrt(js_divergence)`. The defaults become 0.224 (warning) and
  0.387 (critical).
- If native `js_distance` uses the natural log, then
  `js_distance = sqrt(ln 2 · js_divergence) ≈ 0.833 · sqrt(js_divergence)`.
  The defaults become 0.186 and 0.322.

The native base is **to verify**. Check it in phase 1 by computing both values on
a fixed two-distribution fixture and comparing them with the native row. The
square root is monotonic, so a converted override still passes the
`critical > warning` check in `normalize_threshold_overrides`. After migration
a JS override covers categorical features only, because numeric features no
longer have a JS metric. The migration note for each monitor should say so.

### Changes if accepted

- `services/thresholds.py`: a new `DEFAULT_THRESHOLDS` keyed by native names,
  and a one-time `convert_threshold_overrides(overrides, js_log_base)` used by
  the per-monitor migration.
- `services/incidents.py`: read `ks_test.statistic` through the
  `v_drift_metrics` view as `ks_statistic`. Adding a per-metric
  "lower is worse" direction (for p-values) is a separate, optional change.
- `callbacks.py` threshold form: driven by `THRESHOLD_METRICS`, so it picks up
  the new keys. Labels and help text change.
- `spark_refresh.py` and `refresh_engine.py`: the drift aggregation blocks move
  to the opt-in custom backend, or are deleted when no monitor uses it.

## Decision 2: rolling baselines

**Question.** Should native tumbling windows replace the daily-sliding N-day
rolling baseline?

This is not an edge case. `BaselinePolicy` defaults to `kind="rolling"`,
`n_days=7`, and the onboarding page defaults the baseline to 7 days. Most
monitors compare the last 7 days with the 7 days before, re-evaluated every day
(`_rolling_metadata` in `refresh_engine.py` steps `current_end` by one day).

Native profiles use tumbling windows at fixed granularities: 5 minutes, 30
minutes, 1 hour, 1 day, 1 to 4 weeks, 1 month, or 1 year ([api]). CONSECUTIVE
drift compares a window with the previous one. BASELINE drift compares it with a
baseline table ([output]).

### What users lose with `1 week` tumbling windows

- **Alert latency.** With sliding windows an abrupt shift shows up within a day
  of the first shifted day, and crosses the threshold once enough of the 7-day
  window is shifted, often after 1 to 3 days. With weekly windows, if drift is
  only reported for complete weeks, the first alert comes at the end of the
  week, so it arrives 1 to 7 days after the shift starts. A shift that starts
  late in a week is diluted in that week and may not alert until the end of the
  next, up to about 13 days. Whether native profiles emit drift for the
  in-progress window, and on which weekday weeks start, is **to verify**.
- **Resolution.** One drift point per week instead of seven, so trend charts and
  incident history become coarser.
- **Boundary effects.** A shift that straddles a week boundary is split across
  two windows and looks weaker in both.

N = 1 has an exact native equivalent (`1 day` CONSECUTIVE). Fixed baselines are
also native: Model Landscape writes the date range into a baseline table once,
and BASELINE drift then runs on `1 day` windows with daily latency.

### Options

**A. Native tumbling windows as the default, with the custom rolling add-on
kept opt-in (recommended).** New monitors get `granularities = ["1 day",
"1 week"]`. Incidents come from `1 week` CONSECUTIVE drift and, when a fixed
baseline is set, from `1 day` BASELINE drift. Onboarding steers teams that need
daily alerting towards a fixed baseline (training or validation data), which is
native and keeps daily latency. Existing rolling monitors can keep the add-on
during migration.

- Code kept, behind a flag: `_rolling_metadata` and the drift aggregation that
  Decision 1 moves to the custom backend.
- Risk: two code paths remain until usage shows whether the add-on can go.

**B. Native only, with the rolling add-on removed.** This removes the most code.
Teams that rely on daily 7-day comparisons lose 1 to 7 days or more of alert
latency, with no fallback except a fixed baseline.

**C. Keep custom rolling as the default.** Behavior does not change, but the
default monitor stays on the custom compute path, which defeats the purpose of
the native backend.

### Changes if accepted

- Onboarding: the baseline choice becomes "Week over week (native)", "Fixed
  reference period (native, daily)", or "Rolling N days, evaluated daily
  (custom add-on)", with a note on alert latency.
- `BaselinePolicy`: add `kind="tumbling"` with a granularity. `rolling` stays
  valid but now means the add-on.
- Record add-on use per monitor in `monitor_configs`, so a later release can
  decide whether to delete it.

## Decision 3: the Lakebase read model

**Question.** Keep the Lakebase projection, make it optional, or remove it?

Today it is already optional. `services/lakebase.py` (386 lines) projects three
tables, `monitor_inventory`, `monitor_summary`, and `open_incidents`, and the app
falls back to warehouse queries when Lakebase is not configured
(`docs/architecture.md`, "Lakebase read model"). The `warehouse_only` target
does not sync it. Lakebase is itself a Databricks product, so this decision is
about setup friction and app latency, not about native versus custom.

Databricks also has a native way to fill Lakebase: synced tables keep a managed
Postgres copy of a Unity Catalog table, in snapshot, triggered, or continuous
mode. Triggered and continuous modes need a primary key and change data feed on
the source ([synced]).

### Options

**A. Keep it optional and off by default, and replace the hand-written sync
with synced tables (recommended).** The default deployment reads the native
tables through warehouse views: one fewer service, no database user, no
`lakebase_*` bundle variables. Teams that need a fast landing page turn on
Lakebase and get synced tables over the incident and summary views instead of
custom upsert code.

- Code removed: the write half of `lakebase.py` (`ensure_schema`,
  `replace_dashboard_projection`) and refresh step 3's projection update.
  The read half stays.
- Risk: synced tables need a primary key, and incremental modes need change data
  feed. Syncing from a view in triggered mode is **to verify**, so the summary
  may need to be a small Delta table rather than a view.

**B. Keep it as is.** No work, but the projection code and its failure modes
stay, and it duplicates a capability Databricks already has.

**C. Remove it.** This is the simplest setup, but it gives up a fast path that
large tenants may need. The cost of warehouse reads over the native tables is
not measured yet.

### Changes if accepted

- `services/lakebase.py`: remove the projection writer and keep the reader.
- Bundle: a Lakebase target that declares the synced tables. The `dev` and
  `prod` targets stop requiring Lakebase variables.
- #57 records landing-page and incident-page latency with and without Lakebase
  on the same monitor, so the default can be revisited with data.

## Decision 4: other open questions

### 4a. Shared multi-model source tables

The question is whether to monitor a shared source table once, with
`model_id_column` slices, or once per Model Landscape monitor. The API docs
settle most of this: "Only a single profile can be created in a Unity Catalog
metastore for any table" ([api]), and InferenceLog profiles slice automatically
on each distinct `model_id_col` value ([output]).

- **Option A (recommended): one native profile per physical monitored table.**
  Model Landscape monitors on that table become `model_id` slices of it. A
  baseline table can hold per-model baselines with the same `model_id_col`
  ([overview]).
- **Option B: one monitored table per monitor.** This gives each monitor its own
  config, at the cost of a copy per monitor, more refresh compute, and more
  tables to govern.

Recommendation: A by default. Use B only when monitors on the same source are
incompatible: different label tables, problem types, prediction columns, or
schedules. Union the slicing expressions on a shared table and enforce the
slice cap from the design doc. The cap of 100 values per slice column comes from
the design doc and is **to verify**; the output page documents a 100-item limit
only for `frequent_items`.

### 4b. Replay beyond 30 days

InferenceLog profiles look back 30 days from creation ([api]), and the
limitations section says they compute metrics over only the last 30 days. It also
says to contact the Databricks account team to change that ([overview]). Today
onboarding defaults `max_comparison_days` to 90, so a migrated monitor shows a
third of the history users see today.

- **Option A: accept 30 days.** Simplest, but users lose history at onboarding.
- **Option B: keep the custom replay add-on (the bootstrap scope).** It writes
  historical windows older than native coverage, and a union view marks them as
  "replayed".
- **Option C: ask the account team to raise the lookback** for the workspace.
  This keeps everything native, but it is a manual step for each customer.

Recommendation: C first, then B as an opt-in fallback for customers who cannot
get the change, since long history at onboarding is a differentiator.

Two points are **to verify**. One is whether native metric tables keep windows
older than 30 days once a profile has run for longer than 30 days; the
limitation wording and the API page ("after that, all new data is processed")
can be read either way. The other is whether a recompute refreshes windows
older than 30 days. Late-label repair today covers at most 14 days
(`daily_14d_repair`), so repair stays inside the window either way.

### 4c. Performance by feature bin

This is a differentiator. Native boolean slices could express bins, but every
bin would become a slice for every metric. Recommendation: keep
`daily_performance_profiles` and `performance_bin_specs` as a custom opt-in
add-on, read from the monitored table, so it shares the label join.

## Decision record

| # | Decision | Recommendation | Status |
|---|---|---|---|
| 1 | Default drift metrics | Native PSI and KS statistic for numeric features, JS distance for categorical; chi-squared shown, not alerted; drop numeric KL/JS; convert JS overrides by square root once the native log base is confirmed | Proposed |
| 2 | Rolling baselines | Native `1 week` CONSECUTIVE and fixed-baseline `1 day` BASELINE as defaults; custom daily-sliding rolling kept as an opt-in add-on | Proposed |
| 3 | Lakebase read model | Optional and off by default; replace the custom projection writer with Lakebase synced tables | Proposed |
| 4a | Shared source tables | One native profile per physical table with `model_id` slices; separate monitored tables only for incompatible configs | Proposed |
| 4b | History beyond 30 days | Ask the account team to raise the native lookback first; custom replay as an opt-in fallback | Proposed |
| 4c | Performance by feature bin | Keep custom, opt-in | Proposed |

## What this unblocks

- **#58, module split.** Once decisions 1 and 2 are accepted, `spark_refresh.py`
  splits into a monitored-table merge, a native monitor client, incident
  derivation over `v_drift_metrics`, and an `addons/` package (rolling, replay,
  feature bins). The drift aggregation blocks move into the custom backend
  rather than being split in place. Decision 3 removes the Lakebase writer from
  the refresh path before the split.
- **#57, side-by-side walkthrough.** Phase 1 produces the numbers that close the
  open items here: the native JS log base, KS default thresholds, PSI value
  shifts, `percent_null` units, in-progress window behavior, and landing-page
  latency with and without Lakebase.
- **#55 follow-ups.** Serverless refresh shipped in #48 (`warehouse_only`). With
  the native backend the default job is SQL only, so serverless becomes the
  normal path, and the classic cluster is needed only for the rolling, replay,
  and feature-bin add-ons. The cost comparison stays in #57.

[overview]: https://docs.databricks.com/aws/en/data-quality-monitoring/data-profiling/
[output]: https://docs.databricks.com/aws/en/data-quality-monitoring/data-profiling/monitor-output
[api]: https://docs.databricks.com/aws/en/data-quality-monitoring/data-profiling/create-monitor-api
[custom]: https://docs.databricks.com/aws/en/data-quality-monitoring/data-profiling/custom-metrics
[synced]: https://docs.databricks.com/aws/en/oltp/instances/sync-data/sync-table
