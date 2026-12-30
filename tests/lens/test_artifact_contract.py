"""The `lens/` artifact paths and `lens.*` tags are a stable contract.

Runs logged by the deprecated mlflow-lens 0.2.0 package must keep working with
the app, so the writer paths stay identical to what the app reads.
"""

from __future__ import annotations

from model_landscape import __version__
from model_landscape.lens import drift, summary
from model_landscape.services import mlflow_artifacts


def test_writer_paths_match_app_reader_paths() -> None:
    assert summary.SUMMARY_ARTIFACT_PATH == mlflow_artifacts.LENS_SUMMARY_ARTIFACT_PATH
    assert summary.SUMMARY_ARTIFACT_PATH == "lens/summary.json"
    assert drift.DRIFT_ARTIFACT_PATH == mlflow_artifacts.LENS_DRIFT_ARTIFACT_PATH
    assert drift.DRIFT_ARTIFACT_PATH == "lens/drift.json"
    assert mlflow_artifacts.panel_artifact_path("roc_auc") == "lens/panels/roc_auc.json"
    assert mlflow_artifacts.LENS_VERSION_TAG == "lens.version"


def test_app_reads_runs_tagged_by_mlflow_lens_0_2_0() -> None:
    tags = {
        "lens.version": "0.2.0",
        "lens.has_summary": "true",
        "lens.panel.roc_auc": "true",
    }

    artifacts = mlflow_artifacts.summarize_lens_run("run-1", tags)

    assert artifacts.lens_version == "0.2.0"
    assert artifacts.has_summary
    assert artifacts.panels == ("roc_auc",)


def test_writers_record_the_package_version() -> None:
    # `lens.version` and the payload `lens_version` come from the single
    # model-landscape version, not a separate SDK version.
    assert summary.__version__ == drift.__version__ == __version__
