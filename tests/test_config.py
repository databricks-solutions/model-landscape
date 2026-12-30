from __future__ import annotations

import importlib
import logging

import pytest

import model_landscape.config as config_module


def _reload_config():
    return importlib.reload(config_module)


def test_settings_invalid_integer_env_falls_back_without_import_error(monkeypatch, caplog) -> None:
    monkeypatch.setenv("DATABRICKS_APP_PORT", "not-a-number")
    caplog.set_level(logging.WARNING, logger="model_landscape.config")

    module = _reload_config()

    assert module.settings.app_port == 8080
    assert "DATABRICKS_APP_PORT='not-a-number' is not a valid integer" in caplog.text
    monkeypatch.delenv("DATABRICKS_APP_PORT", raising=False)
    _reload_config()


def test_settings_below_minimum_env_falls_back_without_import_error(monkeypatch, caplog) -> None:
    monkeypatch.setenv("REFRESH_STALE_RUN_MINUTES", "0")
    caplog.set_level(logging.WARNING, logger="model_landscape.config")

    module = _reload_config()

    assert module.settings.refresh_stale_run_minutes == 75
    assert "REFRESH_STALE_RUN_MINUTES='0' is below minimum 1" in caplog.text
    monkeypatch.delenv("REFRESH_STALE_RUN_MINUTES", raising=False)
    _reload_config()


@pytest.mark.parametrize("value", [None, "", "   "])
def test_blank_string_settings_use_defaults(monkeypatch, value) -> None:
    names = {
        "CONTROL_PLANE_CATALOG": "control_plane_catalog",
        "CONTROL_PLANE_SCHEMA": "control_plane_schema",
        "APP_TITLE": "app_title",
        "REFRESH_JOB_NAME": "refresh_job_name",
        "LAKEBASE_SCHEMA": "lakebase_schema",
    }
    defaults = [
        "model_observability",
        "control_plane",
        "Model Landscape",
        "model-landscape-refresh",
        "model_landscape_ui",
    ]
    try:
        with monkeypatch.context() as patch:
            for name in names:
                if value is None:
                    patch.delenv(name, raising=False)
                else:
                    patch.setenv(name, value)
            settings = _reload_config().settings
            assert [getattr(settings, field) for field in names.values()] == defaults
    finally:
        _reload_config()


def test_blank_lakebase_setting_uses_postgres_fallback(monkeypatch) -> None:
    try:
        with monkeypatch.context() as patch:
            patch.setenv("LAKEBASE_DATABASE_NAME", "")
            patch.setenv("PGDATABASE", "existing_database")
            patch.setenv("CONTROL_PLANE_CATALOG", "customer_catalog")
            patch.setenv("CONTROL_PLANE_SCHEMA", "customer_schema")
            settings = _reload_config().settings
            assert settings.lakebase_database_name == "existing_database"
            assert settings.control_plane_catalog == "customer_catalog"
            assert settings.control_plane_schema == "customer_schema"
    finally:
        _reload_config()
