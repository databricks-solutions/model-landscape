from __future__ import annotations

import os
import types

import pytest

from model_landscape.services.mlflow_discovery import (
    MLflowDiscoveryService,
    registered_model_filter,
)


class _FakeField:
    def __init__(self, name: str) -> None:
        self.name = name


class _FakeSignature:
    def __init__(self, names: list[str]) -> None:
        self.inputs = [_FakeField(name) for name in names]


class _FakeModelInfo:
    def __init__(self, names: list[str]) -> None:
        self.signature = _FakeSignature(names)


class _FakeRunInfo:
    def __init__(self, run_id: str, experiment_id: str = "exp-1") -> None:
        self.run_id = run_id
        self.experiment_id = experiment_id


class _FakeRunData:
    def __init__(
        self,
        *,
        metrics: dict[str, float],
        params: dict[str, str] | None = None,
        tags: dict[str, str] | None = None,
    ) -> None:
        self.metrics = metrics
        self.params = params or {}
        self.tags = tags or {}


class _FakeRun:
    def __init__(
        self,
        run_id: str,
        *,
        metrics: dict[str, float],
        params: dict[str, str] | None = None,
        tags: dict[str, str] | None = None,
    ) -> None:
        self.info = _FakeRunInfo(run_id)
        self.data = _FakeRunData(metrics=metrics, params=params, tags=tags)


class _FakeExperiment:
    def __init__(self, experiment_id: str, name: str) -> None:
        self.experiment_id = experiment_id
        self.name = name


class _FakeVersion:
    def __init__(self, version: str, run_id: str) -> None:
        self.version = version
        self.run_id = run_id


class _FakeClient:
    def __init__(self) -> None:
        self._run = _FakeRun(
            "run-123",
            metrics={"auc": 0.93, "f1": 0.84},
            params={"problem_type": "classification"},
            tags={
                "mlflow.registeredModelName": "catalog.schema.fraud_model",
                "lens.version": "0.2.0",
                "lens.has_summary": "true",
                "lens.has_drift": "true",
                "lens.panel.feature_importance": "true",
            },
        )

    def get_experiment_by_name(self, name: str):
        if name == "/Users/example/fraud":
            return _FakeExperiment("exp-1", name)
        return None

    def get_experiment(self, experiment_id: str):
        return _FakeExperiment(experiment_id, f"/Users/example/{experiment_id}")

    def search_runs(self, experiment_ids, order_by, max_results):
        del experiment_ids, order_by, max_results
        return [self._run]

    def search_model_versions(self, query: str):
        del query
        return [_FakeVersion("5", "run-123")]

    def get_run(self, run_id: str):
        assert run_id == "run-123"
        return self._run


def test_mlflow_discovery_reads_registered_model_signature(monkeypatch) -> None:
    fake_mlflow = types.SimpleNamespace(
        MlflowClient=_FakeClient,
        get_tracking_uri=lambda: "databricks",
        set_registry_uri=lambda uri: uri,
        models=types.SimpleNamespace(
            get_model_info=lambda uri: _FakeModelInfo(["amount", "velocity_7d"])
        ),
    )
    monkeypatch.setitem(__import__("sys").modules, "mlflow", fake_mlflow)

    service = MLflowDiscoveryService()
    discovery = service.discover(registered_model_name="catalog.schema.fraud_model")

    assert discovery.lineage.registered_model_name == "catalog.schema.fraud_model"
    assert discovery.lineage.model_version == "5"
    assert discovery.lineage.run_id == "run-123"
    assert discovery.feature_columns == ("amount", "velocity_7d")
    assert discovery.problem_type == "classification"
    assert discovery.lens_artifacts.run_id == "run-123"
    assert discovery.lens_artifacts.artifact_types == ("summary", "drift", "feature_importance")


def test_mlflow_discovery_reads_experiment_metadata(monkeypatch) -> None:
    fake_mlflow = types.SimpleNamespace(
        MlflowClient=_FakeClient,
        get_tracking_uri=lambda: "databricks",
        set_registry_uri=lambda uri: uri,
        models=types.SimpleNamespace(
            get_model_info=lambda uri: _FakeModelInfo(["amount", "velocity_7d"])
        ),
    )
    monkeypatch.setitem(__import__("sys").modules, "mlflow", fake_mlflow)

    service = MLflowDiscoveryService()
    discovery = service.discover(experiment_name_or_id="/Users/example/fraud")

    assert discovery.lineage.experiment_name == "/Users/example/fraud"
    assert discovery.lineage.experiment_id == "exp-1"
    assert discovery.lineage.run_id == "run-123"
    assert discovery.lineage.registered_model_name == "catalog.schema.fraud_model"
    assert discovery.feature_columns == ("amount", "velocity_7d")
    assert discovery.lens_artifacts.lens_version == "0.2.0"
    assert discovery.lens_artifacts.panels == ("feature_importance",)


@pytest.fixture
def real_mlflow(monkeypatch):
    import mlflow
    from mlflow.tracking import _model_registry
    from mlflow.tracking._tracking_service import utils

    tracking_uri = utils._tracking_uri
    registry_uri = _model_registry.utils._registry_uri
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    # Record the original value even when absent so teardown removes MLflow's export.
    monkeypatch.setenv("MLFLOW_REGISTRY_URI", "")
    monkeypatch.delenv("MLFLOW_REGISTRY_URI")
    monkeypatch.setattr(utils, "_tracking_uri", None)
    monkeypatch.setenv("DATABRICKS_HOST", "https://example.cloud.databricks.com")
    monkeypatch.setenv("DATABRICKS_TOKEN", "dummy-token")

    def no_network(*args, **kwargs):
        pytest.fail("MLflow client construction must not access the network")

    monkeypatch.setattr("requests.sessions.Session.request", no_network)
    try:
        yield mlflow
    finally:
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_registry_uri(registry_uri)


@pytest.mark.parametrize("tracking_uri", [None, ""])
def test_mlflow_discovery_constructs_real_client_with_default_tracking(
    real_mlflow, monkeypatch, tmp_path, tracking_uri
):
    monkeypatch.chdir(tmp_path)
    if tracking_uri is not None:
        monkeypatch.setenv("MLFLOW_TRACKING_URI", tracking_uri)
    service = MLflowDiscoveryService()

    assert service.available, service._init_error
    assert isinstance(service._client, real_mlflow.MlflowClient)
    assert real_mlflow.get_tracking_uri() == "databricks"
    assert service._client.tracking_uri == "databricks"
    assert service._client._registry_uri == "databricks-uc"


def test_mlflow_discovery_respects_explicit_tracking_env(real_mlflow, monkeypatch):
    tracking_uri = "https://tracking.example.com"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", tracking_uri)
    service = MLflowDiscoveryService()

    assert service.available, service._init_error
    assert real_mlflow.get_tracking_uri() == tracking_uri
    assert service._client.tracking_uri == tracking_uri


def test_mlflow_discovery_respects_programmatic_tracking(real_mlflow):
    tracking_uri = "https://tracking.example.com"
    real_mlflow.set_tracking_uri(tracking_uri)
    service = MLflowDiscoveryService()

    assert service.available, service._init_error
    assert service._client.tracking_uri == tracking_uri


def test_mlflow_discovery_logs_client_failure(monkeypatch, caplog):
    def fail_client():
        raise RuntimeError("client construction failed")

    fake_mlflow = types.SimpleNamespace(
        MlflowClient=fail_client,
        get_tracking_uri=lambda: "databricks",
        set_registry_uri=lambda uri: uri,
    )
    monkeypatch.setitem(__import__("sys").modules, "mlflow", fake_mlflow)
    service = MLflowDiscoveryService()

    with caplog.at_level("WARNING"):
        assert not service.available
    assert "RuntimeError: client construction failed" in caplog.text


def test_real_mlflow_fixture_restores_registry_env(monkeypatch):
    monkeypatch.delenv("MLFLOW_REGISTRY_URI", raising=False)
    with pytest.MonkeyPatch.context() as fixture_patch:
        fixture = real_mlflow.__wrapped__(fixture_patch)
        mlflow = next(fixture)
        try:
            mlflow.set_registry_uri("databricks-uc")
            assert os.environ["MLFLOW_REGISTRY_URI"] == "databricks-uc"
        finally:
            fixture.close()
    assert "MLFLOW_REGISTRY_URI" not in os.environ


@pytest.mark.parametrize(
    "name",
    [
        "catalog.schema.fraud' OR name LIKE '%",
        'catalog.schema."model"',
        "catalog.schema.model\\",
        "catalog.schema.`model`",
        "catalog.schema.mo\ndel",
    ],
)
def test_registered_model_filter_rejects_names_that_break_the_literal(name) -> None:
    with pytest.raises(ValueError, match="cannot contain"):
        registered_model_filter(name)


def test_registered_model_filter_quotes_plain_names() -> None:
    assert (
        registered_model_filter(" catalog.schema.fraud_model ")
        == "name='catalog.schema.fraud_model'"
    )


def test_discovery_reports_unsafe_registered_model_name_without_querying(monkeypatch) -> None:
    queries: list[str] = []

    class _RecordingClient(_FakeClient):
        def search_model_versions(self, query: str):
            queries.append(query)
            return super().search_model_versions(query)

    fake_mlflow = types.SimpleNamespace(
        MlflowClient=_RecordingClient,
        get_tracking_uri=lambda: "databricks",
        set_registry_uri=lambda uri: uri,
        models=types.SimpleNamespace(get_model_info=lambda uri: _FakeModelInfo([])),
    )
    monkeypatch.setitem(__import__("sys").modules, "mlflow", fake_mlflow)

    discovery = MLflowDiscoveryService().discover(registered_model_name="m' OR name LIKE '%")

    assert queries == []
    assert any("cannot contain" in warning for warning in discovery.warnings)
