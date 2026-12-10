import time
from types import SimpleNamespace

import mlflow
import pandas as pd
import pytest
from mlflow_lens import __version__ as lens_version
from mlflow_lens import summary
from mlflow_lens._compat import has_logged_models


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


def _log_real_model(name: str) -> str:
    # pip_requirements=[] skips dependency inference, so no network is needed.
    info = mlflow.pyfunc.log_model(name=name, python_model=_EchoModel(), pip_requirements=[])
    return info.model_id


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
