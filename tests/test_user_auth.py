"""On-behalf-of-user source reads (issue #21)."""

from __future__ import annotations

import logging

import pandas as pd
import pytest
from flask import Flask

from model_landscape import callbacks as callbacks_module
from model_landscape.services import control_plane as control_plane_module
from model_landscape.services import user_auth
from model_landscape.services.control_plane import ControlPlaneRepository
from model_landscape.services.table_names import TableNames
from model_landscape.services.user_auth import (
    USER_TOKEN_HEADER,
    SourceAccessDeniedError,
    UnavailableSourceWarehouse,
    UserAuthRequiredError,
    UserWarehouseConnection,
    resolve_source_warehouse,
)

SOURCE_TABLE = "main.inference.fraud_predictions"
DENIED_TOKEN = "token-without-select"
ALLOWED_TOKEN = "token-with-select"


class _FakeCursor:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn
        self.description = None
        self._rows: list[tuple] = []

    def __enter__(self) -> _FakeCursor:  # noqa: PYI034
        return self

    def __exit__(self, *exc) -> None:
        return None

    def execute(self, sql: str, parameters=None) -> None:
        self._conn.warehouse.statements.append((self._conn.token, sql))
        if self._conn.token == DENIED_TOKEN and SOURCE_TABLE in sql:
            raise RuntimeError(
                "[INSUFFICIENT_PERMISSIONS] Insufficient privileges: User does not have "
                f"SELECT on Table '{SOURCE_TABLE}'."
            )
        if sql.startswith("DESCRIBE TABLE"):
            self.description = [("col_name",), ("data_type",), ("comment",)]
            self._rows = [("ts", "timestamp", ""), ("score", "double", "")]
        else:
            self.description = [("ts",), ("score",)]
            self._rows = [("2026-01-01", 0.9)]

    def fetchall(self):
        return list(self._rows)


class _FakeConnection:
    def __init__(self, warehouse: _FakeSqlWarehouse, token: str) -> None:
        self.warehouse = warehouse
        self.token = token
        self.closed = False

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self)

    def close(self) -> None:
        self.closed = True


class _FakeSqlWarehouse:
    """Stands in for ``databricks.sql``; rejects one token's source reads."""

    def __init__(self) -> None:
        self.connections: list[_FakeConnection] = []
        self.statements: list[tuple[str, str]] = []

    def connect(self, *, server_hostname, http_path, access_token=None, **kwargs):
        assert access_token, "user connections must authenticate with the user token"
        assert "credentials_provider" not in kwargs
        conn = _FakeConnection(self, access_token)
        self.connections.append(conn)
        return conn


class _ServicePrincipalWarehouse:
    """The app SP connection. Records every statement it runs."""

    _warehouse_id = "wh-123"
    _host = "example.cloud.databricks.com"
    configured = True

    def __init__(self) -> None:
        self.statements: list[str] = []

    def query(self, sql: str, cache: bool = False) -> pd.DataFrame:
        self.statements.append(sql)
        return pd.DataFrame({"ts": ["2026-01-01"], "score": [0.1]})

    def query_params(self, sql: str, params: tuple) -> pd.DataFrame:
        self.statements.append(sql)
        return pd.DataFrame()

    def describe_table(self, table_name: str, *, cache: bool = True) -> pd.DataFrame:
        self.statements.append(f"DESCRIBE TABLE {table_name}")
        return pd.DataFrame({"col_name": ["ts", "score"], "data_type": ["timestamp", "double"]})

    def get_columns(self, table_name: str, *, cache: bool = True) -> list[str]:
        return ["ts", "score"]


@pytest.fixture
def fake_sql(monkeypatch) -> _FakeSqlWarehouse:
    from databricks import sql

    fake = _FakeSqlWarehouse()
    monkeypatch.setattr(sql, "connect", fake.connect)
    return fake


@pytest.fixture
def flask_app() -> Flask:
    app = Flask(__name__)
    user_auth.register_request_teardown(app)
    return app


def _repository(source_warehouse) -> tuple[ControlPlaneRepository, _ServicePrincipalWarehouse]:
    sp = _ServicePrincipalWarehouse()
    repository = ControlPlaneRepository(
        warehouse=sp,
        table_names=TableNames(catalog="cp", schema="control"),
        source_warehouse=source_warehouse(sp) if callable(source_warehouse) else source_warehouse,
    )
    return repository, sp


def test_user_without_select_gets_permission_error_not_sp_data(fake_sql, flask_app) -> None:
    with flask_app.test_request_context(headers={USER_TOKEN_HEADER: DENIED_TOKEN}):
        repository, sp = _repository(resolve_source_warehouse)

        with pytest.raises(SourceAccessDeniedError) as excinfo:
            repository.scan_source_table(SOURCE_TABLE)

    message = str(excinfo.value)
    assert "permission" in message
    assert "SELECT" in message
    assert DENIED_TOKEN not in message
    # The service principal never ran the denied read on the user's behalf.
    assert not any(SOURCE_TABLE in statement for statement in sp.statements)
    # A permission error is final: no reconnect-and-retry.
    assert len(fake_sql.connections) == 1
    assert [token for token, _ in fake_sql.statements] == [DENIED_TOKEN]


def test_user_with_select_reads_source_with_own_token(fake_sql, flask_app) -> None:
    with flask_app.test_request_context(headers={USER_TOKEN_HEADER: ALLOWED_TOKEN}):
        repository, sp = _repository(resolve_source_warehouse)
        columns, preview, _schema = repository.scan_source_table(SOURCE_TABLE)

    assert columns == ["ts", "score"]
    assert preview.to_dict("records") == [{"ts": "2026-01-01", "score": 0.9}]
    assert {token for token, _ in fake_sql.statements} == {ALLOWED_TOKEN}
    assert sp.statements == []


def test_save_validation_runs_as_user(fake_sql, flask_app) -> None:
    from model_landscape.domain.models import InferenceContract, MonitorConfig

    config = MonitorConfig(
        model_key="fraud",
        display_name="Fraud",
        source_table=SOURCE_TABLE,
        contract=InferenceContract(
            timestamp_col="ts",
            prediction_col="score",
            model_id_col="model_id",
            feature_columns=("score",),
        ),
    )
    with flask_app.test_request_context(headers={USER_TOKEN_HEADER: DENIED_TOKEN}):
        repository, sp = _repository(resolve_source_warehouse)
        with pytest.raises(SourceAccessDeniedError):
            repository.validate_monitor_source(config)
    assert sp.statements == []


def test_control_plane_reads_stay_on_service_principal(fake_sql, flask_app) -> None:
    with flask_app.test_request_context(headers={USER_TOKEN_HEADER: ALLOWED_TOKEN}):
        repository, sp = _repository(resolve_source_warehouse)
        repository.list_monitor_configs(status=None)

    assert any("cp.control.monitor_configs" in statement for statement in sp.statements)
    assert fake_sql.statements == []


def test_token_is_read_from_forwarded_header(flask_app) -> None:
    with flask_app.test_request_context(headers={USER_TOKEN_HEADER: "  abc  "}):
        assert user_auth.forwarded_user_token() == "abc"
    with flask_app.test_request_context():
        assert user_auth.forwarded_user_token() is None
    assert user_auth.forwarded_user_token() is None  # outside any request


def test_connection_is_per_request_and_never_shared_across_tokens(fake_sql, flask_app) -> None:
    sp = _ServicePrincipalWarehouse()
    with flask_app.test_request_context(headers={USER_TOKEN_HEADER: "token-a"}):
        first = resolve_source_warehouse(sp)
        assert resolve_source_warehouse(sp) is first  # reused within one request
        first.query(f"SELECT * FROM {SOURCE_TABLE} LIMIT 1")
        conn_a = first._conn
        flask_app.do_teardown_request()
    with flask_app.test_request_context(headers={USER_TOKEN_HEADER: "token-b"}):
        second = resolve_source_warehouse(sp)
        second.query(f"SELECT * FROM {SOURCE_TABLE} LIMIT 1")
        flask_app.do_teardown_request()

    assert isinstance(first, UserWarehouseConnection)
    assert second is not first
    assert [conn.token for conn in fake_sql.connections] == ["token-a", "token-b"]
    # Request teardown closed the first user's connection.
    assert conn_a.closed
    assert first._conn is None and second._conn is None


def test_user_connection_is_read_only(fake_sql) -> None:
    connection = UserWarehouseConnection(
        access_token="secret-user-token", warehouse_id="wh", host="example.cloud.databricks.com"
    )
    with pytest.raises(RuntimeError, match="read-only"):
        connection.execute("DELETE FROM cp.control.monitor_configs")
    assert fake_sql.statements == []
    assert "secret-user-token" not in repr(connection)


def test_missing_token_falls_back_to_sp_with_warning(flask_app, caplog, monkeypatch) -> None:
    monkeypatch.setattr(user_auth, "_fallback_logged", False)
    sp = _ServicePrincipalWarehouse()
    with caplog.at_level(logging.WARNING, logger=user_auth.__name__):
        with flask_app.test_request_context():
            assert resolve_source_warehouse(sp, require_user_auth=False) is sp

    assert any("REQUIRE_USER_AUTH is false" in record.message for record in caplog.records)


def test_missing_token_fails_when_user_auth_required(flask_app) -> None:
    with flask_app.test_request_context():
        repository, sp = _repository(
            lambda warehouse: resolve_source_warehouse(warehouse, require_user_auth=True)
        )
        assert isinstance(repository._source_warehouse, UnavailableSourceWarehouse)

        with pytest.raises(UserAuthRequiredError, match=USER_TOKEN_HEADER):
            repository.scan_source_table(SOURCE_TABLE)
        # Control-plane pages keep working.
        repository.list_monitor_configs(status=None)

    assert not any(SOURCE_TABLE in statement for statement in sp.statements)


def test_require_user_auth_defaults_to_setting(flask_app, monkeypatch) -> None:
    monkeypatch.setattr(
        user_auth, "settings", type("S", (), {"require_user_auth": True, "sql_warehouse_id": ""})
    )
    with flask_app.test_request_context():
        assert isinstance(
            resolve_source_warehouse(_ServicePrincipalWarehouse()), UnavailableSourceWarehouse
        )


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ("PERMISSION_DENIED: User does not have USE SCHEMA on Schema 'main.x'", "permission"),
        ("[TABLE_OR_VIEW_NOT_FOUND] The table or view `main`.`x`.`t` cannot be found", "exist"),
        ("HTTP 401 Unauthorized", "token"),
        ("connection reset by peer", None),
    ],
)
def test_classify_source_error(error, expected) -> None:
    translated = user_auth.classify_source_error(RuntimeError(error))
    if expected is None:
        assert translated is None
    else:
        assert isinstance(translated, SourceAccessDeniedError)
        assert expected in str(translated)


def test_transient_user_read_error_retries_once_with_same_token(monkeypatch) -> None:
    connections: list[str] = []

    class _FlakyConnection(_FakeConnection):
        def cursor(self):
            if len(connections) == 1:
                raise RuntimeError("connection reset by peer")
            return super().cursor()

    fake = _FakeSqlWarehouse()

    def connect(*, server_hostname, http_path, access_token=None):
        connections.append(access_token)
        return _FlakyConnection(fake, access_token)

    from databricks import sql

    monkeypatch.setattr(sql, "connect", connect)
    connection = UserWarehouseConnection(access_token="tok", warehouse_id="wh", host="h")
    frame = connection.query("SELECT 1")
    assert len(frame) == 1
    assert connections == ["tok", "tok"]


def test_build_repository_applies_source_resolver(monkeypatch) -> None:
    sp = _ServicePrincipalWarehouse()
    user = object()
    monkeypatch.setattr(control_plane_module, "get_warehouse", lambda warehouse_id="": sp)
    seen = []

    def resolver(warehouse):
        seen.append(warehouse)
        return user

    repository = control_plane_module.build_repository(
        catalog="cp",
        schema="control",
        use_lakebase_read_model=False,
        source_warehouse_resolver=resolver,
    )
    assert seen == [sp]
    assert repository._warehouse is sp
    assert repository._source_warehouse is user

    default = control_plane_module.build_repository(
        catalog="cp", schema="control", use_lakebase_read_model=False
    )
    assert default._source_warehouse is default._warehouse


def test_app_backend_uses_user_source_resolver(monkeypatch) -> None:
    captured = {}

    def fake_build(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(callbacks_module, "build_dashboard_backend", fake_build)
    callbacks_module._make_backend(None)
    assert captured["source_warehouse_resolver"] is resolve_source_warehouse


def test_callback_messages_surface_source_access_errors() -> None:
    denied = SourceAccessDeniedError("You do not have permission to read this table.")
    assert "You do not have permission" in callbacks_module._user_action_error_message(
        "Scan", denied
    )
    assert "You do not have permission" in callbacks_module._callback_error_message(
        "the feature view", denied
    )
    generic = callbacks_module._user_action_error_message("Scan", RuntimeError("secret detail"))
    assert "secret detail" not in generic


def test_forked_worker_repository_reads_source_as_service_principal(monkeypatch) -> None:
    monkeypatch.setattr(
        control_plane_module,
        "WarehouseConnection",
        lambda warehouse_id="", host="": _ServicePrincipalWarehouse(),
    )
    repository, _sp = _repository(lambda warehouse: object())
    forked = repository.fork_for_worker()
    assert forked._source_warehouse is forked._warehouse


@pytest.mark.parametrize(
    "error",
    [
        "[PARSE_SYNTAX_ERROR] Syntax error at or near 'FROM' (line 1, pos 401)",
        "[UNRESOLVED_COLUMN] Column at pos 403 cannot be resolved",
        "[DATATYPE_MISMATCH] The struct does not have a field named `x`",
    ],
)
def test_classify_source_error_ignores_sql_errors_with_status_like_numbers(error) -> None:
    assert user_auth.classify_source_error(RuntimeError(error)) is None


@pytest.mark.parametrize(
    "error",
    [
        "PERMISSION_DENIED: User does not have SELECT on Table 'main.x.t'",
        "User does not have USE CATALOG on Catalog 'main'",
        "HTTP 403 Forbidden",
    ],
)
def test_classify_source_error_still_detects_denials(error) -> None:
    translated = user_auth.classify_source_error(RuntimeError(error))
    assert isinstance(translated, SourceAccessDeniedError)
    assert "permission" in str(translated)


def test_source_cache_scope_separates_users_and_service_principal() -> None:
    flask_app = Flask(__name__)
    with flask_app.test_request_context():
        assert user_auth.source_cache_scope() == "sp"
    with flask_app.test_request_context(headers={user_auth.USER_TOKEN_HEADER: "token-a"}):
        scope_a = user_auth.source_cache_scope()
    with flask_app.test_request_context(headers={user_auth.USER_TOKEN_HEADER: "token-b"}):
        scope_b = user_auth.source_cache_scope()
    assert scope_a.startswith("user:") and scope_b.startswith("user:")
    assert scope_a != scope_b
    assert "token-a" not in scope_a
