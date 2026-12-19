import json
import logging
import time
from pathlib import Path
from types import SimpleNamespace

import mlflow
import pandas as pd
import pytest

from model_landscape.lens import __version__ as lens_version
from model_landscape.lens import summary
from model_landscape.lens._compat import has_logged_models


def test_log_creates_summary_artifact(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run() as run:
        payload = summary.log(
            task="classification",
            primary_metric="auc",
            score=0.91,
            dataset="credit_v3",
            notes="baseline run",
        )

    assert payload["task"] == "classification"
    assert payload["score"] == 0.91
    assert payload["lens_version"] == lens_version
    assert payload["schema_version"] == "1"

    client = mlflow.tracking.MlflowClient()
    stored = client.get_run(run.info.run_id)
    assert stored.data.tags.get("lens.has_summary") == "true"


def test_build_indexes_runs(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    for i in range(3):
        with mlflow.start_run():
            mlflow.log_metric("acc", 0.8 + i * 0.05)

    index = summary.build([experiment_id])
    assert len(index) == 3
    assert "run_id" in index.columns
    assert "metrics" in index.columns


def test_build_is_incremental(experiment_id, cache_path):
    mlflow.set_experiment(experiment_id=experiment_id)

    with mlflow.start_run():
        mlflow.log_metric("acc", 0.8)

    idx1 = summary.build([experiment_id], cache_path=cache_path)
    summary.cache(idx1, cache_path)
    assert len(idx1) == 1

    with mlflow.start_run():
        mlflow.log_metric("acc", 0.9)

    idx2 = summary.build([experiment_id], cache_path=cache_path)
    assert len(idx2) == 2


def test_cache_and_load_roundtrip(experiment_id, cache_path):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run():
        mlflow.log_metric("f1", 0.85)

    index = summary.build([experiment_id])
    summary.cache(index, cache_path)
    loaded = summary.load(cache_path)

    assert len(loaded) == 1
    assert loaded.iloc[0]["run_id"] == index.iloc[0]["run_id"]


def test_load_returns_empty_for_missing_path():
    result = summary.load("/nonexistent/path/index.parquet")
    assert isinstance(result, pd.DataFrame)
    assert result.empty


class _EchoModel(mlflow.pyfunc.PythonModel):
    def predict(self, context, model_input):
        return model_input


def _log_real_model(name: str, step: int = 0) -> str:
    # pip_requirements=[] skips dependency inference, so no network is needed.
    info = mlflow.pyfunc.log_model(
        name=name, python_model=_EchoModel(), pip_requirements=[], step=step
    )
    return info.model_id


def _download_summary(run_id: str) -> dict:
    path = mlflow.tracking.MlflowClient().download_artifacts(run_id, "lens/summary.json")
    return json.loads(Path(path).read_text())


@pytest.mark.skipif(not has_logged_models(), reason="LoggedModel requires MLflow 3")
def test_build_records_logged_model_id_from_run_outputs(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run() as run:
        model_id = _log_real_model("model")
        summary.log(task="classification", primary_metric="auc", score=0.9)

    stored = mlflow.tracking.MlflowClient().get_run(run.info.run_id)
    assert not any(k.startswith("mlflow.loggedModel") for k in stored.data.tags)
    assert [o.model_id for o in stored.outputs.model_outputs] == [model_id]

    index = summary.build([experiment_id])
    row = index.iloc[0]
    assert row["logged_model_id"] == model_id
    assert row["summary"]["schema_version"] == "1"


@pytest.mark.skipif(not has_logged_models(), reason="LoggedModel requires MLflow 3")
def test_build_picks_most_recent_of_multiple_logged_models(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run():
        _log_real_model("first")
        time.sleep(0.01)
        latest_id = _log_real_model("second")

    index = summary.build([experiment_id])
    assert index.iloc[0]["logged_model_id"] == latest_id


def _fake_run(tags: dict, outputs=None):
    run = SimpleNamespace(data=SimpleNamespace(tags=tags))
    if outputs is not None:
        run.outputs = outputs
    return run


def test_logged_model_id_falls_back_to_tag():
    run = _fake_run({"mlflow.loggedModelId": "m-from-tag"}, SimpleNamespace(model_outputs=[]))
    assert summary._get_logged_model_id(run) == "m-from-tag"


def test_logged_model_id_prefers_outputs_over_tag():
    outputs = SimpleNamespace(model_outputs=[SimpleNamespace(model_id="m-out", step=0)])
    run = _fake_run({"mlflow.loggedModelId": "m-from-tag"}, outputs)
    assert summary._get_logged_model_id(run) == "m-out"


def test_logged_model_id_none_without_outputs():
    # MLflow 2.x Run objects have no `outputs` attribute at all.
    assert summary._get_logged_model_id(_fake_run({})) is None
    assert summary._get_logged_model_id(_fake_run({}, SimpleNamespace())) is None
    assert summary._get_logged_model_id(_fake_run({}, SimpleNamespace(model_outputs=None))) is None


def test_build_omits_logged_model_id_for_run_without_outputs(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run():
        mlflow.log_metric("acc", 0.8)

    index = summary.build([experiment_id])
    assert "logged_model_id" not in index.columns


@pytest.mark.skipif(not has_logged_models(), reason="LoggedModel requires MLflow 3")
def test_log_writes_logged_model_id_to_summary_json(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run() as run:
        model_id = _log_real_model("model")
        payload = summary.log(task="classification", primary_metric="auc", score=0.9)

    assert payload["logged_model_id"] == model_id
    stored = _download_summary(run.info.run_id)
    assert stored["logged_model_id"] == model_id
    assert stored["schema_version"] == "1"


def test_log_omits_logged_model_id_without_model(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run() as run:
        payload = summary.log(task="classification", primary_metric="auc", score=0.9)

    assert "logged_model_id" not in payload
    stored = _download_summary(run.info.run_id)
    assert "logged_model_id" not in stored
    assert stored["schema_version"] == "1"


@pytest.mark.skipif(not has_logged_models(), reason="LoggedModel requires MLflow 3")
def test_higher_step_wins_over_later_lower_step(experiment_id):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run() as run:
        high_step_id = _log_real_model("early", step=5)
        _log_real_model("late", step=1)

    stored = mlflow.tracking.MlflowClient().get_run(run.info.run_id)
    assert summary._get_logged_model_id(stored) == high_step_id


@pytest.mark.skipif(not has_logged_models(), reason="LoggedModel requires MLflow 3")
def test_deleted_model_at_top_step_is_skipped(experiment_id, caplog):
    mlflow.set_experiment(experiment_id=experiment_id)
    with mlflow.start_run() as run:
        kept_id = _log_real_model("first")
        time.sleep(0.01)
        deleted_id = _log_real_model("second")
    client = mlflow.tracking.MlflowClient()
    client.delete_logged_model(deleted_id)

    stored = client.get_run(run.info.run_id)
    assert deleted_id in [o.model_id for o in stored.outputs.model_outputs]
    with caplog.at_level(logging.DEBUG, logger="model_landscape.lens.summary"):
        assert summary._get_logged_model_id(stored) == kept_id
    assert f"Skipping logged model {deleted_id}" in caplog.text


class _CountingClient:
    def __init__(self, timestamps: dict[str, int] | None = None):
        self.timestamps = timestamps or {}
        self.calls: list[str] = []

    def get_logged_model(self, model_id):
        self.calls.append(model_id)
        if model_id not in self.timestamps:
            raise RuntimeError("lookup failed")
        return SimpleNamespace(creation_timestamp=self.timestamps[model_id])


def _outputs(*pairs):
    return SimpleNamespace(
        model_outputs=[SimpleNamespace(model_id=m, step=step) for m, step in pairs]
    )


def test_only_top_step_ties_are_looked_up(monkeypatch):
    client = _CountingClient({"m-a": 2, "m-b": 1})
    monkeypatch.setattr(mlflow.tracking, "MlflowClient", lambda: client)
    run = _fake_run({}, _outputs(("m-low1", 0), ("m-a", 3), ("m-low2", 1), ("m-b", 3)))

    assert summary._get_logged_model_id(run) == "m-a"
    assert sorted(client.calls) == ["m-a", "m-b"]


def test_single_top_step_output_needs_no_lookup(monkeypatch):
    client = _CountingClient()
    monkeypatch.setattr(mlflow.tracking, "MlflowClient", lambda: client)
    run = _fake_run({}, _outputs(("m-low", 0), ("m-top", 2)))

    assert summary._get_logged_model_id(run) == "m-top"
    assert client.calls == []


def test_all_lookups_failing_falls_back_to_last_top_step_output(monkeypatch, caplog):
    client = _CountingClient()
    monkeypatch.setattr(mlflow.tracking, "MlflowClient", lambda: client)
    run = _fake_run({}, _outputs(("m-x", 1), ("m-y", 1), ("m-low", 0)))

    with caplog.at_level(logging.DEBUG, logger="model_landscape.lens.summary"):
        assert summary._get_logged_model_id(run) == "m-y"
    assert "All logged model lookups failed" in caplog.text


@pytest.mark.parametrize(
    "tags",
    [{"note": "o'brien"}, {"bad`key": "x"}, {"k": 'a"b'}, {"k": "a\\b"}, {"k": "line\nbreak"}],
)
def test_search_all_runs_rejects_tags_that_break_the_filter(tags):
    with pytest.raises(ValueError, match="cannot contain quotes"):
        summary._search_all_runs("0", tags=tags)
