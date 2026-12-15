"""Deliver unacknowledged incidents through a Databricks SQL alert.

Model Landscape does not send notifications itself. Setup creates (or updates)
one Databricks SQL alert per control plane over the ``unacknowledged_incidents``
view; the alert's subscriptions route to notification destinations (email,
Slack, PagerDuty, Microsoft Teams, webhooks) configured by a workspace admin.
Once every incident is acknowledged the alert returns to OK, so acknowledging in
the app is what stops re-notification.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from model_landscape.config import settings
from model_landscape.services.table_names import TableNames

logger = logging.getLogger(__name__)

SEVERITY_LEVELS = {"warning": ("warning", "critical"), "critical": ("critical",)}
_UPDATE_MASK = (
    "display_name,query_text,warehouse_id,evaluation,schedule,custom_summary,custom_description"
)


def _split_csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in str(value or "").split(",") if item.strip())


@dataclass(frozen=True)
class IncidentAlertConfig:
    warehouse_id: str = ""
    destination_ids: tuple[str, ...] = ()
    emails: tuple[str, ...] = ()
    min_severity: str = "critical"
    schedule: str = "0 */15 * * * ?"
    timezone: str = "UTC"
    retrigger_seconds: int = 3600
    name: str = ""
    app_url: str = ""

    @classmethod
    def from_settings(cls, *, warehouse_id: str = "") -> IncidentAlertConfig:
        return cls(
            warehouse_id=warehouse_id or settings.sql_warehouse_id,
            destination_ids=_split_csv(settings.incident_alert_destination_ids),
            emails=_split_csv(settings.incident_alert_emails),
            min_severity=(settings.incident_alert_min_severity or "critical").strip().lower(),
            schedule=settings.incident_alert_schedule,
            timezone=settings.incident_alert_timezone,
            retrigger_seconds=settings.incident_alert_retrigger_seconds,
            name=settings.incident_alert_name,
            app_url=settings.app_url,
        )

    @property
    def has_recipients(self) -> bool:
        return bool(self.destination_ids or self.emails)


@dataclass(frozen=True)
class IncidentAlertSyncResult:
    status: str  # "created", "updated", or "skipped"
    message: str
    alert_id: str = ""
    warnings: tuple[str, ...] = field(default_factory=tuple)


def alert_display_name(table_names: TableNames, config: IncidentAlertConfig) -> str:
    if config.name.strip():
        return config.name.strip()
    return f"Model Landscape unacknowledged incidents ({table_names.namespace})"


def alert_query(table_names: TableNames, min_severity: str) -> str:
    severities = SEVERITY_LEVELS.get(min_severity)
    if severities is None:
        raise ValueError("INCIDENT_ALERT_MIN_SEVERITY must be 'warning' or 'critical'.")
    severity_list = ", ".join(f"'{value}'" for value in severities)
    return f"""
SELECT
    COALESCE(display_name, model_key) AS monitor,
    model_key,
    feature_name,
    metric_name,
    severity,
    ROUND(metric_value, 4) AS metric_value,
    window_end,
    episode_window_end AS open_since
FROM {table_names.unacknowledged_incidents_view}
WHERE severity IN ({severity_list})
ORDER BY CASE severity WHEN 'critical' THEN 0 ELSE 1 END, metric_value DESC
""".strip()


def build_alert(table_names: TableNames, config: IncidentAlertConfig) -> Any:
    from databricks.sdk.service import sql

    subscriptions = [
        sql.AlertV2Subscription(destination_id=value) for value in config.destination_ids
    ]
    subscriptions += [sql.AlertV2Subscription(user_email=value) for value in config.emails]
    description_lines = [
        "Open Model Landscape incidents that nobody has acknowledged.",
        "Acknowledge them on the Incidents page to stop re-notification.",
    ]
    if config.app_url.strip():
        description_lines.append(f"{config.app_url.rstrip('/')}/incidents")
    return sql.AlertV2(
        display_name=alert_display_name(table_names, config),
        query_text=alert_query(table_names, config.min_severity),
        warehouse_id=config.warehouse_id,
        evaluation=sql.AlertV2Evaluation(
            source=sql.AlertV2OperandColumn(name="model_key", aggregation=sql.Aggregation.COUNT),
            comparison_operator=sql.ComparisonOperator.GREATER_THAN,
            threshold=sql.AlertV2Operand(value=sql.AlertV2OperandValue(double_value=0)),
            empty_result_state=sql.AlertEvaluationState.OK,
            notification=sql.AlertV2Notification(
                notify_on_ok=True,
                retrigger_seconds=config.retrigger_seconds or None,
                subscriptions=subscriptions,
            ),
        ),
        schedule=sql.CronSchedule(
            quartz_cron_schedule=config.schedule, timezone_id=config.timezone
        ),
        custom_summary="Model Landscape: unacknowledged incidents",
        custom_description="\n".join(description_lines),
    )


def _find_existing_alert(workspace_client: Any, display_name: str) -> Any | None:
    for alert in workspace_client.alerts_v2.list_alerts():
        if getattr(alert, "display_name", None) != display_name:
            continue
        lifecycle = str(getattr(getattr(alert, "lifecycle_state", None), "value", "") or "")
        if lifecycle.upper() == "DELETED":
            continue
        return alert
    return None


def sync_incident_alert(
    table_names: TableNames,
    config: IncidentAlertConfig,
    *,
    workspace_client: Any | None = None,
    repository: Any | None = None,
) -> IncidentAlertSyncResult:
    """Create or update the incident alert. Safe to call on every setup run.

    When ``repository`` is given, the ``unacknowledged_incidents`` view is
    created or refreshed first, but only if alerts are configured.
    """
    if not config.has_recipients:
        return IncidentAlertSyncResult(
            status="skipped",
            message="Incident alerts are off: set INCIDENT_ALERT_DESTINATION_IDS or INCIDENT_ALERT_EMAILS to enable them.",
        )
    if not config.warehouse_id:
        return IncidentAlertSyncResult(
            status="skipped",
            message="Incident alerts need SQL_WAREHOUSE_ID to schedule the alert query.",
        )
    alert = build_alert(table_names, config)
    if repository is not None:
        repository.ensure_unacknowledged_incidents_view()
    if workspace_client is None:
        from databricks.sdk import WorkspaceClient

        workspace_client = WorkspaceClient()
    if not hasattr(workspace_client, "alerts_v2"):
        raise RuntimeError(
            "Incident alerts need databricks-sdk with the alerts_v2 API; upgrade databricks-sdk."
        )
    existing = _find_existing_alert(workspace_client, alert.display_name)
    if existing is not None and getattr(existing, "id", None):
        updated = workspace_client.alerts_v2.update_alert(existing.id, alert, _UPDATE_MASK)
        return IncidentAlertSyncResult(
            status="updated",
            message=f"Updated incident alert {alert.display_name!r}.",
            alert_id=str(getattr(updated, "id", None) or existing.id),
        )
    created = workspace_client.alerts_v2.create_alert(alert)
    return IncidentAlertSyncResult(
        status="created",
        message=f"Created incident alert {alert.display_name!r}.",
        alert_id=str(getattr(created, "id", "") or ""),
    )
