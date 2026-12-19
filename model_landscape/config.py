from __future__ import annotations

import logging
import os
from dataclasses import dataclass

logger = logging.getLogger(__name__)


def _env_string(name: str, default: str = "") -> str:
    raw = os.getenv(name, "")
    return raw if raw.strip() else default


def _optional_bool(name: str) -> bool | None:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return None
    return raw in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, *, min_value: int | None = None) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("%s=%r is not a valid integer; using default %s", name, raw, default)
        return default
    if min_value is not None and value < min_value:
        logger.warning("%s=%r is below minimum %s; using default %s", name, raw, min_value, default)
        return default
    return value


@dataclass(frozen=True)
class Settings:
    app_title: str = _env_string("APP_TITLE", "Model Landscape")
    control_plane_catalog: str = _env_string("CONTROL_PLANE_CATALOG", "model_observability")
    control_plane_schema: str = _env_string("CONTROL_PLANE_SCHEMA", "control_plane")
    sql_warehouse_id: str = _env_string("SQL_WAREHOUSE_ID", "")
    refresh_job_id: str = _env_string("REFRESH_JOB_ID", "")
    refresh_job_name: str = _env_string("REFRESH_JOB_NAME", "model-landscape-refresh")
    bootstrap_refresh_job_id: str = _env_string("BOOTSTRAP_REFRESH_JOB_ID", "")
    bootstrap_refresh_job_name: str = _env_string("BOOTSTRAP_REFRESH_JOB_NAME", "")
    lakebase_instance_name: str = _env_string("LAKEBASE_INSTANCE_NAME", "")
    lakebase_database_name: str = _env_string(
        "LAKEBASE_DATABASE_NAME", _env_string("PGDATABASE", "")
    )
    lakebase_host: str = _env_string("LAKEBASE_HOST", _env_string("PGHOST", ""))
    lakebase_port: int = _env_int(
        "LAKEBASE_PORT", _env_int("PGPORT", 5432, min_value=1), min_value=1
    )
    lakebase_pguser: str = _env_string("LAKEBASE_PGUSER", _env_string("PGUSER", ""))
    lakebase_password: str = _env_string("LAKEBASE_PASSWORD", _env_string("PGPASSWORD", ""))
    lakebase_sslmode: str = _env_string("LAKEBASE_SSLMODE", _env_string("PGSSLMODE", "require"))
    lakebase_schema: str = _env_string("LAKEBASE_SCHEMA", "model_landscape_ui")
    refresh_failure_backoff_minutes: int = _env_int(
        "REFRESH_FAILURE_BACKOFF_MINUTES", 30, min_value=0
    )
    refresh_stale_run_minutes: int = _env_int("REFRESH_STALE_RUN_MINUTES", 75, min_value=1)
    max_bootstraps_per_run: int = _env_int("MAX_BOOTSTRAPS_PER_RUN", 5, min_value=1)
    max_drift_monitors_per_run: int = _env_int("MAX_DRIFT_MONITORS_PER_RUN", 20, min_value=1)
    max_performance_monitors_per_run: int = _env_int(
        "MAX_PERFORMANCE_MONITORS_PER_RUN", 20, min_value=1
    )
    max_parallel_refresh_workers: int = _env_int("MAX_PARALLEL_REFRESH_WORKERS", 2, min_value=1)
    refresh_sample_rows_per_day: int = _env_int("REFRESH_SAMPLE_ROWS_PER_DAY", 50000, min_value=1)
    refresh_max_rows_per_window: int = _env_int("REFRESH_MAX_ROWS_PER_WINDOW", 250000, min_value=1)
    feature_detail_sample_rows_per_day: int = _env_int(
        "FEATURE_DETAIL_SAMPLE_ROWS_PER_DAY", 50000, min_value=1
    )
    feature_detail_max_rows: int = _env_int("FEATURE_DETAIL_MAX_ROWS", 200000, min_value=1)
    use_lakebase_read_model: bool = (
        _optional_bool("USE_LAKEBASE_READ_MODEL")
        if _optional_bool("USE_LAKEBASE_READ_MODEL") is not None
        else bool(
            _env_string("LAKEBASE_INSTANCE_NAME", "").strip()
            or _env_string("LAKEBASE_DATABASE_NAME", "").strip()
            or _env_string("LAKEBASE_HOST", "").strip()
            or _env_string("PGDATABASE", "").strip()
            or _env_string("PGHOST", "").strip()
        )
    )
    # Source-table reads run as the signed-in user (X-Forwarded-Access-Token).
    # When that token is missing, true fails the read; false falls back to the
    # app service principal with a warning. False by default so local
    # development works; app.yaml and resources/app.yml set it to true.
    require_user_auth: bool = bool(_optional_bool("REQUIRE_USER_AUTH"))
    app_port: int = _env_int("DATABRICKS_APP_PORT", 8080, min_value=1)
    incident_alert_destination_ids: str = os.getenv("INCIDENT_ALERT_DESTINATION_IDS", "")
    incident_alert_emails: str = os.getenv("INCIDENT_ALERT_EMAILS", "")
    incident_alert_min_severity: str = os.getenv("INCIDENT_ALERT_MIN_SEVERITY", "critical")
    incident_alert_schedule: str = os.getenv("INCIDENT_ALERT_SCHEDULE", "0 */15 * * * ?")
    incident_alert_timezone: str = os.getenv("INCIDENT_ALERT_TIMEZONE", "UTC")
    incident_alert_retrigger_seconds: int = _env_int(
        "INCIDENT_ALERT_RETRIGGER_SECONDS", 3600, min_value=0
    )
    incident_alert_name: str = os.getenv("INCIDENT_ALERT_NAME", "")
    app_url: str = os.getenv("MODEL_LANDSCAPE_APP_URL", "")


settings = Settings()
