from __future__ import annotations

from types import SimpleNamespace

import pytest

from model_landscape.services import incident_alerts
from model_landscape.services.incident_alerts import (
    IncidentAlertConfig,
    alert_query,
    build_alert,
    sync_incident_alert,
)
from model_landscape.services.table_names import TableNames

TABLES = TableNames("model_observability", "control_plane")
CONFIG = IncidentAlertConfig(
    warehouse_id="wh-1", destination_ids=("dest-1",), emails=("ops@x.com",)
)


class _FakeAlertsApi:
    def __init__(self, existing=()):
        self.existing = list(existing)
        self.created = []
        self.updated = []

    def list_alerts(self):
        return iter(self.existing)

    def create_alert(self, alert):
        self.created.append(alert)
        return SimpleNamespace(id="new-id")

    def update_alert(self, alert_id, alert, update_mask):
        self.updated.append((alert_id, alert, update_mask))
        return SimpleNamespace(id=alert_id)


def _client(existing=()):
    return SimpleNamespace(alerts_v2=_FakeAlertsApi(existing))


def test_alert_query_reads_view_with_severity_floor() -> None:
    critical = alert_query(TABLES, "critical")
    warning = alert_query(TABLES, "warning")

    assert "FROM model_observability.control_plane.unacknowledged_incidents" in critical
    assert "severity IN ('critical')" in critical
    assert "severity IN ('warning', 'critical')" in warning


def test_alert_query_rejects_unknown_severity() -> None:
    with pytest.raises(ValueError, match="INCIDENT_ALERT_MIN_SEVERITY"):
        alert_query(TABLES, "info")


def test_build_alert_counts_rows_and_routes_to_recipients() -> None:
    alert = build_alert(TABLES, CONFIG).as_dict()

    assert alert["warehouse_id"] == "wh-1"
    assert (
        alert["display_name"]
        == "Model Landscape unacknowledged incidents (model_observability.control_plane)"
    )
    evaluation = alert["evaluation"]
    assert evaluation["source"] == {"name": "model_key", "aggregation": "COUNT"}
    assert evaluation["comparison_operator"] == "GREATER_THAN"
    assert evaluation["threshold"] == {"value": {"double_value": 0}}
    assert evaluation["empty_result_state"] == "OK"
    assert evaluation["notification"]["subscriptions"] == [
        {"destination_id": "dest-1"},
        {"user_email": "ops@x.com"},
    ]
    assert evaluation["notification"]["retrigger_seconds"] == 3600
    assert alert["schedule"] == {"quartz_cron_schedule": "0 */15 * * * ?", "timezone_id": "UTC"}


def test_sync_skips_without_recipients() -> None:
    client = _client()

    result = sync_incident_alert(
        TABLES, IncidentAlertConfig(warehouse_id="wh-1"), workspace_client=client
    )

    assert result.status == "skipped"
    assert "INCIDENT_ALERT_DESTINATION_IDS" in result.message
    assert client.alerts_v2.created == []


def test_sync_skips_without_warehouse() -> None:
    result = sync_incident_alert(
        TABLES, IncidentAlertConfig(emails=("ops@x.com",)), workspace_client=_client()
    )

    assert result.status == "skipped"
    assert "SQL_WAREHOUSE_ID" in result.message


def test_sync_creates_alert_when_missing() -> None:
    client = _client(
        existing=[
            SimpleNamespace(id="other", display_name="Someone else's alert", lifecycle_state=None)
        ]
    )

    result = sync_incident_alert(TABLES, CONFIG, workspace_client=client)

    assert result.status == "created"
    assert result.alert_id == "new-id"
    assert len(client.alerts_v2.created) == 1
    assert client.alerts_v2.updated == []


def test_sync_updates_existing_alert_by_name() -> None:
    name = "Model Landscape unacknowledged incidents (model_observability.control_plane)"
    client = _client(
        existing=[SimpleNamespace(id="alert-7", display_name=name, lifecycle_state=None)]
    )

    result = sync_incident_alert(TABLES, CONFIG, workspace_client=client)

    assert result.status == "updated"
    assert client.alerts_v2.created == []
    alert_id, _, update_mask = client.alerts_v2.updated[0]
    assert alert_id == "alert-7"
    assert "query_text" in update_mask and "evaluation" in update_mask


def test_sync_ignores_deleted_alert_with_same_name() -> None:
    name = "Model Landscape unacknowledged incidents (model_observability.control_plane)"
    deleted = SimpleNamespace(
        id="alert-old", display_name=name, lifecycle_state=SimpleNamespace(value="DELETED")
    )
    client = _client(existing=[deleted])

    result = sync_incident_alert(TABLES, CONFIG, workspace_client=client)

    assert result.status == "created"


def test_config_from_settings_splits_lists(monkeypatch) -> None:
    fake = SimpleNamespace(
        sql_warehouse_id="wh-9",
        incident_alert_destination_ids=" d1, ,d2 ",
        incident_alert_emails="a@x.com",
        incident_alert_min_severity="Warning",
        incident_alert_schedule="0 0 * * * ?",
        incident_alert_timezone="UTC",
        incident_alert_retrigger_seconds=0,
        incident_alert_name="",
        app_url="",
    )
    monkeypatch.setattr(incident_alerts, "settings", fake)

    config = IncidentAlertConfig.from_settings()

    assert config.destination_ids == ("d1", "d2")
    assert config.emails == ("a@x.com",)
    assert config.min_severity == "warning"
    assert config.warehouse_id == "wh-9"


def test_sync_creates_view_only_when_alerts_are_configured() -> None:
    calls: list[str] = []
    repository = SimpleNamespace(ensure_unacknowledged_incidents_view=lambda: calls.append("view"))

    sync_incident_alert(
        TABLES,
        IncidentAlertConfig(warehouse_id="wh-1"),
        workspace_client=_client(),
        repository=repository,
    )
    assert calls == []

    sync_incident_alert(TABLES, CONFIG, workspace_client=_client(), repository=repository)
    assert calls == ["view"]
