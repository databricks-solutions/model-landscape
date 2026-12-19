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
    assert classic["libraries"][0] == {"whl": "./dist/model_landscape-*.whl"}
    assert [library["pypi"]["package"] for library in classic["libraries"][1:]] == _extra("app")
    assert serverless["job_clusters"] == []
    assert serverless["job_cluster_key"] == ""
    assert serverless["libraries"] == []
    environment = serverless["environments"][0]
    assert serverless["environment_key"] == environment["environment_key"]
    assert environment["spec"] == {
        "environment_version": "4",
        "dependencies": ["./dist/model_landscape-*.whl[app]"],
    }
    assert job["tasks"][0]["libraries"] == "${var.refresh_compute.libraries}"
    assert job["tasks"][0]["environment_key"] == "${var.refresh_compute.environment_key}"
    assert job["job_clusters"] == "${var.refresh_compute.job_clusters}"
    assert job["environments"] == "${var.refresh_compute.environments}"
    assert job["performance_target"] == "STANDARD"
    assert bundle["targets"]["warehouse_only"]["variables"]["use_lakebase_read_model"] == "false"


def test_bundle_builds_one_wheel_into_a_clean_dist() -> None:
    build = yaml.safe_load((REPO_ROOT / "databricks.yml").read_text())["artifacts"]["default"][
        "build"
    ]

    assert build.splitlines() == [
        "rm -rf dist",
        "uv build --wheel --out-dir dist",
    ]


def _project() -> dict:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["project"]


def _extra(name: str) -> list[str]:
    return _project()["optional-dependencies"][name]


def _wheel_dependency_names() -> set[str]:
    return {Requirement(dep).name.lower() for dep in _project()["dependencies"]}


def _is_wheel(spec: str) -> bool:
    return spec.split("[", 1)[0].endswith(".whl")


def _bundle_library_specs() -> list[str]:
    bundle = yaml.safe_load((REPO_ROOT / "databricks.yml").read_text())
    tutorial = yaml.safe_load((REPO_ROOT / "resources/tutorial.yml").read_text())
    specs: list[str] = []
    classic = bundle["variables"]["refresh_compute"]["default"]
    for library in classic["libraries"]:
        if "whl" in library:
            specs.append(library["whl"])
        if "pypi" in library:
            specs.append(library["pypi"]["package"])
    for env in bundle["targets"]["warehouse_only"]["variables"]["refresh_compute"]["environments"]:
        specs.extend(env["spec"]["dependencies"])
    for env in tutorial["resources"]["jobs"]["tutorial_mlops"]["environments"]:
        specs.extend(env["spec"]["dependencies"])
    return specs


def test_bundle_installs_only_the_model_landscape_wheel() -> None:
    wheels = [spec for spec in _bundle_library_specs() if _is_wheel(spec)]

    assert wheels
    for wheel in wheels:
        name = Path(wheel).name
        assert name in {"model_landscape-*.whl", "model_landscape-*.whl[app]"}, wheel


def test_tutorial_installs_core_for_training_and_app_extra_for_monitoring() -> None:
    tutorial = yaml.safe_load((REPO_ROOT / "resources/tutorial.yml").read_text())
    envs = {
        env["environment_key"]: env["spec"]["dependencies"]
        for env in tutorial["resources"]["jobs"]["tutorial_mlops"]["environments"]
    }

    assert [spec for spec in envs["tutorial_runtime"] if _is_wheel(spec)] == [
        "../dist/model_landscape-*.whl"
    ]
    assert [spec for spec in envs["monitor_runtime"] if _is_wheel(spec)] == [
        "../dist/model_landscape-*.whl[app]"
    ]


def test_bundle_does_not_repin_wheel_dependencies() -> None:
    """Pins already declared by a wheel must come from its metadata, not the bundle."""
    repinned = {
        Requirement(spec).name.lower() for spec in _bundle_library_specs() if not _is_wheel(spec)
    } & _wheel_dependency_names()

    assert repinned == set()


def test_tutorial_environments_match_refresh_serverless_version() -> None:
    bundle = yaml.safe_load((REPO_ROOT / "databricks.yml").read_text())
    tutorial = yaml.safe_load((REPO_ROOT / "resources/tutorial.yml").read_text())
    expected = bundle["targets"]["warehouse_only"]["variables"]["refresh_compute"]["environments"][
        0
    ]["spec"]["environment_version"]

    for env in tutorial["resources"]["jobs"]["tutorial_mlops"]["environments"]:
        assert "client" not in env["spec"]
        assert env["spec"]["environment_version"] == expected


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
    dev = [Requirement(dep) for dep in _extra("dev")]
    own = next(req for req in dev if req.name == "model-landscape")
    assert {"app", "spark"} <= own.extras

    spark = next(Requirement(dep) for dep in _extra("spark") if Requirement(dep).name == "pyspark")
    assert "3.5" in spark.specifier  # Classic DBR 15.4.
    assert "4.0" in spark.specifier  # Serverless Spark Connect.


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


def test_app_declares_user_authorization_for_source_reads() -> None:
    app = yaml.safe_load((REPO_ROOT / "resources/app.yml").read_text())["resources"]["apps"][
        "control_plane"
    ]
    template = yaml.safe_load((REPO_ROOT / "app.yaml").read_text())
    bundle_env = {entry["name"]: entry for entry in app["config"]["env"]}
    template_env = {entry["name"]: entry for entry in template["env"]}

    # Source-table reads run as the signed-in user through the `sql` scope.
    assert app["user_api_scopes"] == ["sql"]
    # A deployed app must not silently fall back to the service principal.
    assert bundle_env["REQUIRE_USER_AUTH"]["value"] == "true"
    assert template_env["REQUIRE_USER_AUTH"]["value"] == "true"
