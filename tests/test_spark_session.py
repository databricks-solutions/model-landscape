from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import test_spark_refresh as refresh


@pytest.fixture()
def session(monkeypatch):
    monkeypatch.delenv("MODEL_LANDSCAPE_REQUIRE_SPARK", raising=False)
    builder = Mock()
    builder.appName.return_value = builder
    builder.master.return_value = builder
    session = SimpleNamespace(getActiveSession=Mock(return_value=None), builder=builder)
    monkeypatch.setattr(refresh, "SparkSession", session)
    return session


def test_reuses_active_spark_session(session):
    active = object()
    session.getActiveSession.return_value = active
    assert refresh._spark() is active
    session.builder.appName.assert_not_called()


def test_required_spark_does_not_force_local_master(session, monkeypatch):
    monkeypatch.setenv("MODEL_LANDSCAPE_REQUIRE_SPARK", "1")
    assert refresh._spark() is session.builder.getOrCreate.return_value
    session.builder.master.assert_not_called()


def test_local_spark_uses_local_master(session):
    assert refresh._spark() is session.builder.getOrCreate.return_value
    session.builder.master.assert_called_once_with("local[1]")


def test_required_spark_fails_instead_of_skipping(session, monkeypatch):
    monkeypatch.setenv("MODEL_LANDSCAPE_REQUIRE_SPARK", "1")
    session.builder.getOrCreate.side_effect = RuntimeError("no Spark")
    with pytest.raises(pytest.fail.Exception, match="Required Spark session is unavailable"):
        refresh._spark()


def test_optional_local_spark_still_skips(session):
    session.builder.getOrCreate.side_effect = RuntimeError("no Spark")
    with pytest.raises(pytest.skip.Exception, match="Local Spark is unavailable"):
        refresh._spark()
