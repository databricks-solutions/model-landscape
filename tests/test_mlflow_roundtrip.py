"""Exercise the SDK-to-app artifact contract against the installed MLflow major."""

from __future__ import annotations

import json
from pathlib import Path

import mlflow

from model_landscape.lens import summary
from model_landscape.lens.panels import log_panel
from model_landscape.services.mlflow_artifacts import parse_lens_panel, parse_lens_summary
from model_landscape.services.mlflow_discovery import MLflowDiscoveryService


def test_sdk_artifacts_roundtrip_through_app_discovery(tmp_path, monkeypatch) -> None:
    previous_tracking = mlflow.get_tracking_uri()
    previous_registry = mlflow.get_registry_uri()
    # MLflow 3 also exports these globals to the environment. Restore both forms.
    monkeypatch.setenv("MLFLOW_TRACKING_URI", previous_tracking)
    monkeypatch.setenv("MLFLOW_REGISTRY_URI", previous_registry)
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")
    try:
        mlflow.set_tracking_uri((tmp_path / "tracking").as_uri())
        experiment_id = mlflow.create_experiment(
            "sdk-app-roundtrip", artifact_location=(tmp_path / "artifacts").as_uri()
        )
        with mlflow.start_run(experiment_id=experiment_id) as run:
            mlflow.log_metric("f1", 0.9)
            summary.log(task="classification", primary_metric="f1", score=0.9)
            log_panel("confusion_matrix", {"matrix": [[3, 1], [0, 4]]}, labels=["no", "yes"])

        discovery = MLflowDiscoveryService().discover(experiment_name_or_id=experiment_id)
        assert discovery.lineage.run_id == run.info.run_id
        assert discovery.lens_artifacts.has_summary
        assert "confusion_matrix" in discovery.lens_artifacts.panels

        client = mlflow.MlflowClient()
        parsed_summary = parse_lens_summary(
            json.loads(
                Path(client.download_artifacts(run.info.run_id, "lens/summary.json")).read_text()
            )
        )
        parsed_panel = parse_lens_panel(
            json.loads(
                Path(
                    client.download_artifacts(run.info.run_id, "lens/panels/confusion_matrix.json")
                ).read_text()
            )
        )
        assert parsed_summary.score == 0.9
        assert parsed_summary.task == "classification"
        assert parsed_panel.data == {"matrix": [[3, 1], [0, 4]]}
        assert summary.build([experiment_id]).iloc[0]["summary"]["score"] == 0.9
    finally:
        mlflow.set_tracking_uri(previous_tracking)
        mlflow.set_registry_uri(previous_registry)
