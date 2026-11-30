"""Pooled YueShu 5.3 database access."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from contextlib import suppress
from threading import RLock
from typing import Any, Protocol, cast

import anyio
import grpc  # type: ignore[import-untyped]
from nebulagraph_python.client.nebula_pool import (  # type: ignore[import-untyped]
    NebulaPool,
    NebulaPoolConfig,
)
from nebulagraph_python.error import (  # type: ignore[import-untyped]
    ExecutingError,
    NebulaGraphRemoteError,
)

from nebula_mcp.config import Settings
from nebula_mcp.errors import NebulaMCPError
from nebula_mcp.policy import evaluate_policy

# YueShu SESSION_NOT_FOUND and connection failure SQLSTATEs. Do not include
# arbitrary database errors (e.g. missing graph, permission or query timeout).
_LOST_SESSION_CODES = {"NR405", "08000", "08003", "08006"}
_LOST_SESSION_MESSAGE = re.compile(
    r"\bsession(?:\s+(?:id\s*[:=]?\s*)?\d+)?\s+(?:is\s+|was\s+)?"
    r"(?:not found|does not exist|expired|invalid|closed)\b"
    r"|\b(?:cannot|could not|can't) find (?:the )?session\b"
    r"|\b(?:invalid|expired) session\b",
    re.IGNORECASE,
)
_SELECT_GRAPH = re.compile(r"SESSION SET GRAPH (?:(?:/[A-Za-z_]\w*)+|[A-Za-z_]\w*)", re.ASCII)


class ResultLike(Protocol):
    """The public ResultSet surface consumed by the result parser."""

    status_code: str
    status_message: str
    latency_us: int
    extra_info: Mapping[str, Any]
    column_names: list[str]
    size: int

    def as_primitive_by_row(self) -> Iterable[dict[str, Any]]: ...


class ClientLike(Protocol):
    def execute(self, statement: str) -> ResultLike: ...

    def get_version(self) -> str: ...


class PoolLike(Protocol):
    def get_client(self) -> ClientLike: ...

    def return_client(self, client: ClientLike) -> None: ...

    def close(self) -> None: ...


PoolFactory = Callable[[NebulaPoolConfig], PoolLike]


def _default_pool_factory(config: NebulaPoolConfig) -> PoolLike:
    return cast(PoolLike, NebulaPool(config))


class DatabaseGateway:
    """Owns a NebulaPool and safely offloads its synchronous calls."""

    def __init__(self, settings: Settings, pool_factory: PoolFactory | None = None) -> None:
        self._settings = settings
        self._pool_factory = pool_factory or _default_pool_factory
        self._pool: PoolLike | None = None
        self._client: ClientLike | None = None
        self._is_open = False
        self._graph_selection: str | None = None
        self._graph_needs_restore = False
        self._session_lock = RLock()

    def open(self) -> None:
        with self._session_lock:
            if self._is_open:
                return
            self._pool = self._create_pool()
            self._is_open = True

    def _create_pool(self) -> PoolLike:
        config = NebulaPoolConfig(
            addresses=self._settings.addresses,
            user_name=self._settings.username,
            password=self._settings.password.get_secret_value(),
            min_client_size=self._settings.pool_min_size,
            max_client_size=self._settings.pool_max_size,
            max_wait_ms=self._settings.pool_wait_timeout_ms,
            connect_timeout_ms=self._settings.connect_timeout_ms,
            request_timeout_ms=self._settings.request_timeout_ms,
            schema=self._settings.default_schema,
            graph=self._settings.default_graph,
            timezone=self._settings.timezone,
            enable_tls=self._settings.tls_enabled,
        )
        try:
            return self._pool_factory(config)
        except Exception as exc:  # noqa: BLE001 - redact all SDK startup failures at boundary
            raise _safe_database_error(exc, operation="connect") from None

    def close(self) -> None:
        with self._session_lock:
            self._is_open = False
            self._graph_selection = None
            self._graph_needs_restore = False
            pool, self._pool = self._pool, None
            client, self._client = self._client, None
            if pool is not None:
                try:
                    if client is not None:
                        pool.return_client(client)
                finally:
                    pool.close()

    def _discard_session(self) -> None:
        pool, self._pool = self._pool, None
        self._client = None
        self._graph_needs_restore = self._graph_selection is not None
        if pool is not None:
            # Returning a client does not necessarily evict it from the SDK pool.
            # A fresh pool guarantees that the next borrow authenticates anew.
            with suppress(Exception):
                pool.close()

    def _require_client(self) -> ClientLike:
        if not self._is_open:
            raise NebulaMCPError(
                category="configuration_error",
                message="Database gateway is not open",
                suggestion="Open the database gateway before executing tools",
            )
        if self._pool is None:
            self._pool = self._create_pool()
        if self._client is None:
            self._client = self._pool.get_client()
        return self._client

    def _execute_once(self, statement: str, *, selecting_graph: bool) -> ResultLike:
        client = self._require_client()
        # An explicit new selection can replace a graph that no longer exists.
        if not selecting_graph and self._graph_needs_restore and self._graph_selection is not None:
            restored = client.execute(self._graph_selection)
            if _result_lost_session(restored):
                return restored
            if restored.status_code != "00000":
                raise NebulaMCPError(
                    category="database_error",
                    database_code=restored.status_code,
                    message="Could not restore the selected graph in the new database session",
                    suggestion="Check graph access or explicitly select a different graph",
                )
            self._graph_needs_restore = False
        result = client.execute(statement)
        if selecting_graph and result.status_code == "00000":
            self._graph_selection = statement
            self._graph_needs_restore = False
        return result

    def _execute_sync(self, statement: str, retry_allowed: bool = True) -> ResultLike:
        with self._session_lock:
            selecting_graph = _SELECT_GRAPH.fullmatch(statement) is not None
            for attempt in range(2):
                try:
                    result = self._execute_once(statement, selecting_graph=selecting_graph)
                    if not _result_lost_session(result):
                        return result
                    database_code: str | None = result.status_code
                except NebulaMCPError:
                    raise
                except Exception as exc:  # noqa: BLE001 - redact SDK failures
                    if not _exception_lost_session(exc):
                        raise _safe_database_error(exc, operation="query") from None
                    database_code = (
                        exc.code.value if isinstance(exc, NebulaGraphRemoteError) else None
                    )

                self._discard_session()
                if attempt:
                    raise NebulaMCPError(
                        category="connection_error",
                        database_code=database_code,
                        retryable=True,
                        message="Database session is unavailable after reconnecting",
                        suggestion="Check database availability and connection settings",
                    )
                # On a transport failure we cannot know if a write already committed.
                if not retry_allowed or (
                    not selecting_graph and not evaluate_policy(statement, allow_mutations=False).read_only
                ):
                    raise NebulaMCPError(
                        category="connection_error",
                        database_code=database_code,
                        message="Database session was lost; the statement was not retried",
                        suggestion="Verify the outcome of the original statement before retrying",
                    )
            raise AssertionError("unreachable retry state")

    async def execute(self, statement: str) -> ResultLike:
        return await anyio.to_thread.run_sync(self._execute_sync, statement)

    async def execute_mutation(self, statement: str) -> ResultLike:
        return await anyio.to_thread.run_sync(self._execute_sync, statement, False)

    def _version_sync(self) -> str:
        with self._session_lock:
            try:
                # SDK get_version() is cached. Check the session via the same
                # recovery path and read the version from the resulting client.
                health = self._execute_sync("RETURN 1")
                if health.status_code != "00000":
                    raise NebulaMCPError(
                        category="connection_error", database_code=health.status_code,
                        message="Database session health check failed",
                        suggestion="Check database availability and connection settings",
                    )
                return self._require_client().get_version()
            except NebulaMCPError:
                raise
            except Exception as exc:  # noqa: BLE001 - redact SDK failures
                raise _safe_database_error(exc, operation="version") from None

    async def version(self) -> str:
        return await anyio.to_thread.run_sync(self._version_sync)


def _status_lost_session(code: str, message: str) -> bool:
    return code in _LOST_SESSION_CODES or (
        code == "NE000" and _LOST_SESSION_MESSAGE.search(message) is not None
    )


def _result_lost_session(result: ResultLike) -> bool:
    return _status_lost_session(result.status_code, result.status_message)


def _exception_lost_session(exc: Exception) -> bool:
    if isinstance(exc, (ConnectionError, EOFError)):
        return True
    if isinstance(exc, NebulaGraphRemoteError):
        return _status_lost_session(exc.code.value, exc.message)
    if isinstance(exc, ExecutingError):
        # The synchronous SDK wraps gRPC errors but leaves the original as context.
        rpc_error = exc.__cause__ or exc.__context__
        if isinstance(rpc_error, grpc.RpcError):
            return rpc_error.code() is grpc.StatusCode.UNAVAILABLE
        message = str(exc)
        return (
            message == "Connection not established"
            or _LOST_SESSION_MESSAGE.search(message) is not None
        )
    if isinstance(exc, grpc.RpcError):
        return exc.code() is grpc.StatusCode.UNAVAILABLE
    return type(exc) is RuntimeError and str(exc) == "The NebulaClient already closed."


def _safe_database_error(exc: Exception, *, operation: str) -> NebulaMCPError:
    exception_name = type(exc).__name__.lower()
    if "auth" in exception_name:
        return NebulaMCPError(
            category="authentication_error",
            message="Database authentication failed",
            suggestion="Check the configured database username and password",
        )
    if isinstance(exc, TimeoutError) or "timeout" in exception_name:
        return NebulaMCPError(
            category="connection_error",
            message="Database request timed out",
            retryable=True,
            suggestion="Check network reachability and configured timeouts",
        )
    if operation == "connect":
        return NebulaMCPError(
            category="connection_error",
            message="Database connection failed",
            retryable=True,
            suggestion="Check host, port, TLS mode, and server availability",
        )
    if operation == "version":
        return NebulaMCPError(
            category="database_error",
            message="Failed to read database version",
            retryable=True,
        )
    return NebulaMCPError(
        category="database_error",
        message="Database query failed",
        retryable=False,
        suggestion="Validate the GQL and target graph before retrying",
    )
