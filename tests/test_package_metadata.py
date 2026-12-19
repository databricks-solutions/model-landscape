from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import tomllib

import model_landscape
import model_landscape.lens

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = "0.3.0"


def test_single_version_source() -> None:
    payload = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())

    assert payload["project"]["name"] == "model-landscape"
    assert "version" not in payload["project"]
    assert payload["project"]["dynamic"] == ["version"]
    assert payload["tool"]["setuptools"]["dynamic"]["version"] == {
        "attr": "model_landscape._version.__version__"
    }
    assert model_landscape.__version__ == EXPECTED_VERSION
    assert model_landscape.lens.__version__ == EXPECTED_VERSION

    try:
        installed_version = version("model-landscape")
    except PackageNotFoundError:
        installed_version = None
    if installed_version is not None:
        assert installed_version == EXPECTED_VERSION


def test_extras_split_app_dependencies_from_core() -> None:
    payload = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    core = {_name(dep) for dep in payload["project"]["dependencies"]}
    extras = payload["project"]["optional-dependencies"]

    app_only = {"dash", "dash-bootstrap-components", "databricks-sql-connector", "psycopg"}
    assert not core & app_only, core & app_only
    assert app_only <= {_name(dep) for dep in extras["app"]}
    assert "pyspark" not in core
    assert {_name(dep) for dep in extras["spark"]} == {"pyspark"}


def _name(requirement: str) -> str:
    for separator in ("[", ">", "<", "=", "!", "~", ";", " "):
        requirement = requirement.split(separator, 1)[0]
    return requirement.strip().lower()
