from __future__ import annotations

from pathlib import Path

import tomllib
import yaml
from packaging.requirements import Requirement

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_refresh_compute_preserves_classic_and_supports_serverless() -> None:
    bundle = yaml.safe_load((REPO_ROOT / "databricks.yml").read_text())
    job = yaml.safe_load((REPO_ROOT / "resources/jobs.yml").read_text())["resources"]["jobs"][
        "refresh_control_plane"
    ]
    classic = bundle["variables"]["refresh_compute"]["default"]
    serverless = bundle["targets"]["warehouse_only"]["variables"]["refresh_compute"]

    assert (
        classic["job_clusters"][0]["new_cluster"]["node_type_id"] == "${var.refresh_node_type_id}"
    )
    assert classic["job_cluster_key"] == "refresh_compute"
    assert classic["environments"] == []
    assert classic["libraries"][0]["whl"] == "./dist/*.whl"
    assert serverless["job_clusters"] == []
    assert serverless["job_cluster_key"] == ""
    assert serverless["libraries"] == []
    environment = serverless["environments"][0]
    assert serverless["environment_key"] == environment["environment_key"]
    assert environment["spec"] == {"environment_version": "4", "dependencies": ["./dist/*.whl"]}
    assert job["tasks"][0]["libraries"] == "${var.refresh_compute.libraries}"
    assert job["tasks"][0]["environment_key"] == "${var.refresh_compute.environment_key}"
    assert job["job_clusters"] == "${var.refresh_compute.job_clusters}"
    assert job["environments"] == "${var.refresh_compute.environments}"
    assert job["performance_target"] == "STANDARD"
    assert bundle["targets"]["warehouse_only"]["variables"]["use_lakebase_read_model"] == "false"


def test_bundle_builds_app_and_mlflow_lens_wheels() -> None:
    text = (REPO_ROOT / "databricks.yml").read_text()

    assert "uv build --wheel --out-dir dist\n" in text
    assert "uv build --wheel --out-dir dist mlflow-lens" in text
    assert "../dist/*.whl" in (REPO_ROOT / "resources" / "tutorial.yml").read_text()


def test_bundle_app_injects_resources_and_workspace_configuration() -> None:
    app = yaml.safe_load((REPO_ROOT / "resources/app.yml").read_text())["resources"]["apps"][
        "control_plane"
    ]
    resources = {resource["name"]: resource for resource in app["resources"]}
    env = {entry["name"]: entry for entry in app["config"]["env"]}

    assert resources["sql_warehouse"]["sql_warehouse"] == {
        "id": "${var.sql_warehouse_id}",
        "permission": "CAN_USE",
    }
    assert resources["refresh_job"]["job"] == {
        "id": "${resources.jobs.refresh_control_plane.id}",
        "permission": "CAN_MANAGE_RUN",
    }
    assert env["SQL_WAREHOUSE_ID"]["value_from"] == "sql_warehouse"
    assert env["REFRESH_JOB_ID"]["value_from"] == "refresh_job"
    assert env["CONTROL_PLANE_CATALOG"]["value"] == "${var.control_plane_catalog}"
    assert env["CONTROL_PLANE_SCHEMA"]["value"] == "${var.control_plane_schema}"
    assert env["REFRESH_JOB_NAME"]["value"] == "${resources.jobs.refresh_control_plane.name}"
    assert all(entry.get("value") or entry.get("value_from") for entry in env.values())
    assert "PYTHONPATH" not in env
    assert app["config"]["command"] == ["python", "-m", "model_landscape.app"]
    assert (REPO_ROOT / "resources" / app["source_code_path"]).resolve() == REPO_ROOT


def test_app_yaml_resource_references_match_bundle_bindings() -> None:
    template = yaml.safe_load((REPO_ROOT / "app.yaml").read_text())
    app = yaml.safe_load((REPO_ROOT / "resources/app.yml").read_text())["resources"]["apps"][
        "control_plane"
    ]
    bindings = {entry["name"] for entry in app["resources"]}
    env = {entry["name"]: entry for entry in template["env"]}

    assert env["SQL_WAREHOUSE_ID"]["valueFrom"] == "sql_warehouse"
    assert env["REFRESH_JOB_ID"]["valueFrom"] == "refresh_job"
    assert all(entry["valueFrom"] in bindings for entry in template["env"] if "valueFrom" in entry)
    assert "PYTHONPATH" not in env
    assert template["command"] == app["config"]["command"]


def test_bundle_requires_explicit_control_plane_namespace_vars() -> None:
    text = (REPO_ROOT / "databricks.yml").read_text()

    assert "control_plane_catalog:" in text
    assert "control_plane_schema:" in text
    assert "description: Existing control-plane catalog for this workspace" in text
    assert "description: Existing control-plane schema for this workspace" in text
    assert "control_plane_catalog:\n    default:" not in text
    assert "control_plane_schema:\n    default:" not in text


def test_wrapper_scripts_avoid_serverless_fragile_path_patterns() -> None:
    for relative_path in (
        "notebooks/model_landscape_refresh.py",
        "notebooks/model_landscape_setup.py",
        "model_landscape/workflows/refresh_job.py",
        "model_landscape/workflows/setup_control_plane.py",
    ):
        text = (REPO_ROOT / relative_path).read_text()
        assert "Path(__file__).resolve()" not in text
        assert "raise SystemExit" not in text


def test_bundle_declares_spark_refresh_job_variables() -> None:
    text = (REPO_ROOT / "databricks.yml").read_text()

    assert "refresh_spark_version:" in text
    assert "refresh_data_security_mode:" in text
    assert "refresh_node_type_id:" in text
    assert "refresh_num_workers:" in text
    assert "refresh_timeout_seconds:" in text
    assert "warehouse_only" in text
    assert "default: true" in text


def test_project_dev_dependencies_include_local_spark_support() -> None:
    payload = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())

    dev_dependencies = payload["project"]["optional-dependencies"]["dev"]

    spark = next(Requirement(dep) for dep in dev_dependencies if Requirement(dep).name == "pyspark")
    assert "3.5" in spark.specifier  # Classic DBR 15.4.
    assert "4.0" in spark.specifier  # Serverless Spark Connect.


def test_project_docs_dependencies_are_declared_and_used_by_ci() -> None:
    payload = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    docs_dependencies = payload["project"]["optional-dependencies"]["docs"]

    assert "mlflow-lens" in docs_dependencies
    assert "mkdocs-material>=9.5" in docs_dependencies
    assert "mkdocstrings[python]>=0.26" in docs_dependencies
    assert "mkdocs-include-markdown-plugin>=6.0" in docs_dependencies

    for relative_path in (".github/workflows/ci.yml", ".github/workflows/docs.yml"):
        text = (REPO_ROOT / relative_path).read_text()
        assert "uv run --extra docs mkdocs build --strict" in text
        assert "uv pip install \\" not in text
        assert "'mkdocs-material>=9.5'" not in text


def test_project_runtime_dependencies_do_not_cap_managed_runtime_libraries() -> None:
    payload = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    dependencies = set(payload["project"]["dependencies"])

    assert "mlflow-skinny>=2.20" in dependencies
    assert "numpy>=1.26" in dependencies
    assert "pandas>=2.2" in dependencies
    assert "plotly>=5.24" in dependencies
    assert "scikit-learn>=1.5" in dependencies
    assert "mlflow-skinny>=2.20,<3.0" not in dependencies


def test_refresh_schedule_defaults_to_paused_and_prod_enables_it() -> None:
    bundle = yaml.safe_load((REPO_ROOT / "databricks.yml").read_text())
    job = yaml.safe_load((REPO_ROOT / "resources/jobs.yml").read_text())["resources"]["jobs"][
        "refresh_control_plane"
    ]
    assert job["schedule"]["pause_status"] == "${var.refresh_schedule_pause_status}"
    assert bundle["variables"]["refresh_schedule_pause_status"]["default"] == "PAUSED"
    assert bundle["targets"]["prod"]["variables"]["refresh_schedule_pause_status"] == "UNPAUSED"
