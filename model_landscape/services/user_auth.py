"""On-behalf-of-user (OBO) reads of monitored source tables.

Databricks Apps user authorization forwards the signed-in user's OAuth token
in the ``X-Forwarded-Access-Token`` request header, limited to the scopes the
app declares in ``user_api_scopes`` (this app needs ``sql``). Reads of
monitored source and labels tables run with that token, so Unity Catalog
applies the user's own grants. Control-plane statements and the scheduled
refresh job keep running as the app service principal.

When the header is absent (local development, or an app deployed without
user authorization), ``REQUIRE_USER_AUTH`` decides what happens:

- ``true``: source reads fail with ``UserAuthRequiredError``. The bundle and
  ``app.yaml`` set this, so a deployed app never reads source data with the
  service principal's privileges on a user's behalf.
- ``false`` (the code default, for local development): source reads fall back
  to the service principal and the app logs a warning.

The token is never logged, cached across requests, or shared between users:
each Flask request gets its own connection, closed when the request ends.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading

from model_landscape.config import settings
from model_landscape.services.warehouse import WarehouseConnection

logger = logging.getLogger(__name__)

USER_TOKEN_HEADER = "X-Forwarded-Access-Token"
_REQUEST_WAREHOUSE_ATTR = "_model_landscape_user_warehouse"

_GRANT_HINT = (
    "The signed-in user needs USE CATALOG and USE SCHEMA on the parent catalog and "
    "schema, SELECT on the table, and CAN USE on the SQL warehouse."
)
# Match the warehouse's error classes and phrases, not bare status codes: a
# bare 401 or 403 also matches positions in SQL analysis errors ("pos 401").
_DENIED_PATTERN = re.compile(
    r"permission_denied|insufficient_permissions|insufficient privileges"
    r"|does not have (?:the )?(?:select|use|usage|read|modify|manage|all privileges"
    r"|permission|privilege)"
    r"|not authorized|access denied|forbidden"
)
_NOT_VISIBLE_PATTERN = re.compile(r"table_or_view_not_found|schema_not_found|catalog_not_found")
_TOKEN_REJECTED_PATTERN = re.compile(
    r"unauthorized|invalid access token|token is expired|token has expired"
)


class SourceAccessError(RuntimeError):
    """A source-table read the signed-in user is not allowed to make.

    ``str(error)`` is safe to show in the UI: it never contains a token.
    """


class UserAuthRequiredError(SourceAccessError):
    """No forwarded user token, and ``REQUIRE_USER_AUTH`` forbids the fallback."""


class SourceAccessDeniedError(SourceAccessError):
    """The warehouse rejected the signed-in user's read."""


def _detail(error: BaseException) -> str:
    text = " ".join(str(error).split())
    return text[:300]


def classify_source_error(error: BaseException) -> SourceAccessError | None:
    """Translate a warehouse error raised under a user token, or return None."""
    text = str(error).lower()
    if _TOKEN_REJECTED_PATTERN.search(text):
        return SourceAccessDeniedError(
            "Databricks rejected your sign-in token for this read. Reload the app and try "
            "again; if it persists, ask an admin to check the app's user authorization "
            "scopes (the app needs the 'sql' scope)."
        )
    if _NOT_VISIBLE_PATTERN.search(text):
        return SourceAccessDeniedError(
            "The table does not exist or you cannot see it with your own Unity Catalog "
            f"permissions. {_GRANT_HINT} Warehouse said: {_detail(error)}"
        )
    if _DENIED_PATTERN.search(text):
        return SourceAccessDeniedError(
            "You do not have permission to read this table with your own Unity Catalog "
            f"permissions. {_GRANT_HINT} Warehouse said: {_detail(error)}"
        )
    return None


class UserWarehouseConnection(WarehouseConnection):
    """A read-only SQL warehouse connection authenticated as one user.

    It never falls back to the app's own credentials, never retries a
    permission error, and refuses writes.
    """

    def __init__(self, access_token: str, warehouse_id: str = "", host: str = ""):
        # Deliberately skip WarehouseConnection.__init__: it resolves the app's
        # own credentials, which this connection must never touch.
        if not access_token:
            raise ValueError("access_token is required")
        self._warehouse_id = warehouse_id or os.getenv("SQL_WAREHOUSE_ID", "")
        self._http_path = f"/sql/1.0/warehouses/{self._warehouse_id}"
        raw_host = host or os.getenv("DATABRICKS_HOST", "")
        self._host = raw_host.replace("https://", "").replace("http://", "").rstrip("/")
        self._conn = None
        self._cache = {}
        self._access_token = access_token

    def __repr__(self) -> str:
        return f"UserWarehouseConnection(warehouse_id={self._warehouse_id!r})"

    @property
    def access_token(self) -> str:
        return self._access_token

    def _get_connection(self):
        if not self._warehouse_id:
            raise RuntimeError("SQL_WAREHOUSE_ID is not configured")
        if not self._host:
            raise RuntimeError("Databricks host is not configured for the user connection")
        if self._conn is None:
            from databricks import sql

            self._conn = sql.connect(
                server_hostname=self._host,
                http_path=self._http_path,
                access_token=self._access_token,
            )
        return self._conn

    def _retry(self, fn):
        try:
            conn = self._get_connection()
            with conn.cursor() as cursor:
                return fn(cursor)
        except Exception as error:
            translated = classify_source_error(error)
            if translated is not None:
                self.close()
                raise translated from error
            logger.warning("User-scoped SQL read failed, reconnecting once: %s", error)
            self.close()
        try:
            conn = self._get_connection()
            with conn.cursor() as cursor:
                return fn(cursor)
        except Exception as error:
            translated = classify_source_error(error)
            if translated is not None:
                raise translated from error
            raise

    def _run_once(self, fn):
        raise RuntimeError("User-scoped warehouse connections are read-only")

    def close(self) -> None:
        conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except Exception:  # pragma: no cover - best effort cleanup
                logger.debug("Closing a user-scoped SQL connection failed", exc_info=True)


class UnavailableSourceWarehouse:
    """Stands in for the source connection when OBO is required but absent.

    Control-plane pages keep working; only source-table reads raise.
    """

    configured = True

    def __init__(self, error: SourceAccessError):
        self._error = error

    def __getattr__(self, name: str):
        if name.startswith("__"):
            raise AttributeError(name)

        def _raise(*_args, **_kwargs):
            raise self._error

        return _raise


def source_cache_scope() -> str:
    """A cache-key component that keeps one user's source reads from another's.

    Results computed from source rows under a user token must only be served
    back to that token. Service-principal reads share the ``"sp"`` scope.
    """
    token = forwarded_user_token()
    if not token:
        return "sp"
    return "user:" + hashlib.sha256(token.encode("utf-8")).hexdigest()[:32]


def forwarded_user_token() -> str | None:
    """The signed-in user's token from the current Flask request, if any."""
    try:
        from flask import has_request_context, request
    except ImportError:  # pragma: no cover - flask ships with dash
        return None
    if not has_request_context():
        return None
    token = str(request.headers.get(USER_TOKEN_HEADER) or "").strip()
    return token or None


_fallback_logged = False
_fallback_lock = threading.Lock()


def _log_fallback() -> None:
    global _fallback_logged
    with _fallback_lock:
        first = not _fallback_logged
        _fallback_logged = True
    level = logging.WARNING if first else logging.DEBUG
    logger.log(
        level,
        "No %s header on this request; reading source tables as the app service principal "
        "because REQUIRE_USER_AUTH is false. Enable Databricks Apps user authorization with "
        "the 'sql' scope and set REQUIRE_USER_AUTH=true to enforce per-user permissions.",
        USER_TOKEN_HEADER,
    )


def _request_user_warehouse(token: str, sp_warehouse) -> UserWarehouseConnection:
    """One user connection per Flask request, never shared across requests."""
    from flask import g

    existing = getattr(g, _REQUEST_WAREHOUSE_ATTR, None)
    if isinstance(existing, UserWarehouseConnection) and existing.access_token == token:
        return existing
    if isinstance(existing, UserWarehouseConnection):
        existing.close()
    connection = UserWarehouseConnection(
        access_token=token,
        warehouse_id=getattr(sp_warehouse, "_warehouse_id", "") or settings.sql_warehouse_id,
        host=getattr(sp_warehouse, "_host", ""),
    )
    setattr(g, _REQUEST_WAREHOUSE_ATTR, connection)
    return connection


def resolve_source_warehouse(sp_warehouse, *, require_user_auth: bool | None = None):
    """Pick the connection for source-table reads in the current request.

    Returns a per-request ``UserWarehouseConnection`` when the user token is
    present; otherwise the service-principal connection (with a warning) or,
    when ``REQUIRE_USER_AUTH`` is true, an object that raises
    ``UserAuthRequiredError`` on any source read.
    """
    required = settings.require_user_auth if require_user_auth is None else require_user_auth
    token = forwarded_user_token()
    if token:
        return _request_user_warehouse(token, sp_warehouse)
    if required:
        return UnavailableSourceWarehouse(
            UserAuthRequiredError(
                "Reading source tables requires your own Databricks sign-in, but the app did "
                f"not receive a user token ({USER_TOKEN_HEADER}). Ask the app owner to enable "
                "user authorization with the 'sql' scope. To read as the app service "
                "principal instead, an admin can set REQUIRE_USER_AUTH=false."
            )
        )
    _log_fallback()
    return sp_warehouse


def close_request_user_warehouse(_exc: BaseException | None = None) -> None:
    """Flask teardown hook: close this request's user connection, if any."""
    try:
        from flask import g, has_app_context
    except ImportError:  # pragma: no cover
        return
    if not has_app_context():
        return
    connection = g.pop(_REQUEST_WAREHOUSE_ATTR, None)
    if isinstance(connection, UserWarehouseConnection):
        connection.close()


def register_request_teardown(server) -> None:
    server.teardown_request(close_request_user_warehouse)
