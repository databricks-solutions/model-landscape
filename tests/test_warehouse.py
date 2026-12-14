from __future__ import annotations

import pytest

from model_landscape.services.warehouse import WarehouseConnection


class _Cursor:
    def __init__(self, conn: _Connection) -> None:
        self._conn = conn
        self.description = [("x",)]

    def __enter__(self) -> _Cursor:  # noqa: PYI034
        return self

    def __exit__(self, *exc) -> None:
        return None

    def execute(self, sql: str, parameters=None) -> None:
        self._conn.log.append(sql)
        if self._conn.fail_next:
            self._conn.fail_next -= 1
            raise RuntimeError("connection reset after statement was sent")

    def fetchall(self):
        return [(1,)]


class _Connection:
    def __init__(self, log: list[str], fail_next: int = 0) -> None:
        self.log = log
        self.fail_next = fail_next

    def cursor(self) -> _Cursor:
        return _Cursor(self)


def _make_connection(
    monkeypatch, fail_first: int
) -> tuple[WarehouseConnection, list[str], list[int]]:
    warehouse = WarehouseConnection.__new__(WarehouseConnection)
    warehouse._conn = None
    warehouse._cache = {}
    log: list[str] = []
    opened: list[int] = []

    def _get_connection():
        if warehouse._conn is None:
            # Only the first connection fails; reconnects are healthy.
            warehouse._conn = _Connection(log, fail_next=fail_first if not opened else 0)
            opened.append(1)
        return warehouse._conn

    monkeypatch.setattr(warehouse, "_get_connection", _get_connection)
    return warehouse, log, opened


def test_query_retries_once_after_failure(monkeypatch) -> None:
    warehouse, log, opened = _make_connection(monkeypatch, fail_first=1)

    frame = warehouse.query("SELECT 1")

    assert len(frame) == 1
    assert log == ["SELECT 1", "SELECT 1"]
    assert len(opened) == 2


@pytest.mark.parametrize(
    "call",
    [
        lambda wh: wh.execute("INSERT INTO t VALUES (1)"),
        lambda wh: wh.execute_params("INSERT INTO t VALUES (%s)", (1,)),
        lambda wh: wh.execute_batch("INSERT INTO t VALUES", [(1,), (2,)]),
    ],
)
def test_writes_are_not_replayed_after_failure(monkeypatch, call) -> None:
    warehouse, log, _ = _make_connection(monkeypatch, fail_first=1)

    with pytest.raises(RuntimeError):
        call(warehouse)

    assert len(log) == 1
    # The broken connection is dropped so the next call reconnects.
    assert warehouse._conn is None


def test_write_retries_when_connection_cannot_be_opened(monkeypatch) -> None:
    warehouse = WarehouseConnection.__new__(WarehouseConnection)
    warehouse._conn = None
    warehouse._cache = {}
    log: list[str] = []
    attempts: list[int] = []

    def _get_connection():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("could not reach warehouse")
        warehouse._conn = _Connection(log)
        return warehouse._conn

    monkeypatch.setattr(warehouse, "_get_connection", _get_connection)

    warehouse.execute("INSERT INTO t VALUES (1)")

    assert log == ["INSERT INTO t VALUES (1)"]
    assert len(attempts) == 2
