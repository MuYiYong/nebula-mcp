from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import anyio
import grpc
import pytest
from nebulagraph_python._error_code import ErrorCode
from nebulagraph_python.error import ExecutingError, NebulaGraphRemoteError

from nebula_mcp.config import Settings
from nebula_mcp.database import DatabaseGateway
from nebula_mcp.errors import NebulaMCPError


class FakeResult:
    def __init__(self, status_code: str = "00000", status_message: str = "") -> None:
        self.status_code = status_code
        self.status_message = status_message


class FakeClient:
    def __init__(
        self,
        *,
        result: object | None = None,
        error: Exception | None = None,
        responses: Sequence[object] = (),
    ) -> None:
        self.result = result if result is not None else FakeResult()
        self.error = error
        self.responses = iter(responses)
        self.statements: list[str] = []

    def execute(self, statement: str) -> object:
        self.statements.append(statement)
        response = next(self.responses, self.error if self.error is not None else self.result)
        if isinstance(response, Exception):
            raise response
        return response

    def get_version(self) -> str:
        if self.error is not None:
            raise self.error
        return "5.3.0"


class FakePool:
    def __init__(self, client: FakeClient) -> None:
        self.client = client
        self.borrowed = 0
        self.returned = 0
        self.closed = False

    def get_client(self) -> FakeClient:
        self.borrowed += 1
        return self.client

    def return_client(self, client: FakeClient) -> None:
        assert client is self.client
        self.returned += 1

    def close(self) -> None:
        self.closed = True


class PoolFactory:
    def __init__(self, pool: FakePool) -> None:
        self.pool = pool
        self.config: Any = None

    def __call__(self, config: object) -> FakePool:
        self.config = config
        return self.pool


@pytest.mark.anyio
async def test_execute_reuses_client_until_close(settings: Settings) -> None:
    result = FakeResult()
    client = FakeClient(result=result)
    pool = FakePool(client)
    gateway = DatabaseGateway(settings, pool_factory=PoolFactory(pool))
    gateway.open()

    actual = await gateway.execute("RETURN 1")

    assert actual is result
    await gateway.execute("RETURN 2")
    await gateway.version()
    assert client.statements == ["RETURN 1", "RETURN 2", "RETURN 1"]
    assert (pool.borrowed, pool.returned) == (1, 0)
    gateway.close()
    assert (pool.borrowed, pool.returned) == (1, 1)


@pytest.mark.anyio
async def test_execute_keeps_session_after_database_error(settings: Settings) -> None:
    pool = FakePool(FakeClient(error=RuntimeError("runtime-secret must not escape")))
    gateway = DatabaseGateway(settings, pool_factory=PoolFactory(pool))
    gateway.open()

    with pytest.raises(NebulaMCPError) as caught:
        await gateway.execute("RETURN 1")

    assert caught.value.category == "database_error"
    assert str(caught.value) == "Database query failed"
    assert "runtime-secret" not in str(caught.value)
    assert (pool.borrowed, pool.returned) == (1, 0)
    gateway.close()
    assert (pool.borrowed, pool.returned) == (1, 1)


@pytest.mark.anyio
async def test_version_uses_borrowed_client(settings: Settings) -> None:
    pool = FakePool(FakeClient())
    gateway = DatabaseGateway(settings, pool_factory=PoolFactory(pool))
    gateway.open()

    assert await gateway.version() == "5.3.0"
    assert (pool.borrowed, pool.returned) == (1, 0)
    gateway.close()
    assert (pool.borrowed, pool.returned) == (1, 1)


def test_open_maps_settings_to_exact_v53_pool_config(settings: Settings) -> None:
    factory = PoolFactory(FakePool(FakeClient()))
    gateway = DatabaseGateway(settings, pool_factory=factory)

    gateway.open()

    assert factory.config.addresses == "db-a:9669,db-b:9669"
    assert factory.config.user_name == "reader"
    assert factory.config.password == "runtime-secret"
    assert factory.config.min_client_size == 1
    assert factory.config.max_client_size == 3
    assert factory.config.max_wait_ms == 2_000
    assert factory.config.connect_timeout_ms == 4_000
    assert factory.config.request_timeout_ms == 8_000
    assert factory.config.schema == "default_schema"
    assert factory.config.graph == "demo_graph"
    assert factory.config.timezone == "Asia/Shanghai"


def test_close_is_idempotent(settings: Settings) -> None:
    pool = FakePool(FakeClient())
    gateway = DatabaseGateway(settings, pool_factory=PoolFactory(pool))
    gateway.open()

    gateway.close()
    gateway.close()

    assert pool.closed is True


@pytest.mark.anyio
async def test_execute_before_open_is_actionable(settings: Settings) -> None:
    gateway = DatabaseGateway(settings, pool_factory=PoolFactory(FakePool(FakeClient())))

    with pytest.raises(NebulaMCPError) as caught:
        await gateway.execute("RETURN 1")

    assert caught.value.category == "configuration_error"
    assert caught.value.suggestion == "Open the database gateway before executing tools"


def open_gateway(settings: Settings, *clients: FakeClient) -> tuple[DatabaseGateway, list[FakePool]]:
    pools = [FakePool(client) for client in clients]
    available = iter(pools)
    gateway = DatabaseGateway(settings, pool_factory=lambda _: next(available))
    gateway.open()
    return gateway, pools


class UnavailableRpc(grpc.RpcError):
    def code(self) -> grpc.StatusCode:
        return grpc.StatusCode.UNAVAILABLE


def wrapped_rpc_error() -> ExecutingError:
    error = ExecutingError("RPC error: endpoint details must not escape")
    error.__context__ = UnavailableRpc()
    return error


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [
        FakeResult("NR405"),
        FakeResult("NE000", "Session ID 123 not found"),
        FakeResult("08000"),
        ConnectionResetError("endpoint details must not escape"),
        wrapped_rpc_error(),
        NebulaGraphRemoteError(ErrorCode.SESSION_NOT_FOUND, "Session not found"),
    ],
)
async def test_read_query_recovers_session_and_restores_graph(settings: Settings, failure: object) -> None:
    select = "SESSION SET GRAPH /finance/accounts"
    query = "PROFILE MATCH (n) RETURN n LIMIT 1"
    first = FakeClient(responses=[FakeResult(), failure])
    second = FakeClient()
    gateway, pools = open_gateway(settings, first, second)

    await gateway.execute(select)
    assert await gateway.execute(query) is second.result
    await gateway.execute("RETURN 2")

    assert first.statements == [select, query]
    assert second.statements == [select, query, "RETURN 2"]
    assert (pools[0].closed, pools[0].returned, pools[1].borrowed) == (True, 0, 1)
    gateway.close()


@pytest.mark.anyio
async def test_concurrent_queries_share_one_rebuilt_session(settings: Settings) -> None:
    select = "SESSION SET GRAPH /finance/accounts"
    first = FakeClient(responses=[FakeResult(), FakeResult("NR405")])
    second = FakeClient()
    gateway, pools = open_gateway(settings, first, second)

    await gateway.execute(select)
    async with anyio.create_task_group() as tasks:
        for number in range(3):
            tasks.start_soon(gateway.execute, f"RETURN {number}")

    assert len(first.statements) == 2
    assert second.statements[0] == select
    assert sorted(second.statements[1:]) == ["RETURN 0", "RETURN 1", "RETURN 2"]
    assert pools[0].closed and pools[1].borrowed == 1
    gateway.close()


@pytest.mark.anyio
async def test_version_reconnects_if_the_session_is_missing(settings: Settings) -> None:
    first = FakeClient(result=FakeResult("08003"))
    second = FakeClient()
    gateway, pools = open_gateway(settings, first, second)

    assert await gateway.version() == "5.3.0"
    assert first.statements == second.statements == ["RETURN 1"]
    assert pools[0].closed
    gateway.close()


@pytest.mark.anyio
async def test_persistent_disconnect_retries_once_and_allows_a_later_call(settings: Settings) -> None:
    first = FakeClient(result=FakeResult("NR405"))
    second = FakeClient(result=FakeResult("NR405", "private server detail"))
    third = FakeClient()
    gateway, pools = open_gateway(settings, first, second, third)

    with pytest.raises(NebulaMCPError) as caught:
        await gateway.execute("RETURN 1")
    assert caught.value.category == "connection_error"
    assert caught.value.database_code == "NR405"
    assert caught.value.retryable
    assert "private server detail" not in str(caught.value)
    assert first.statements == second.statements == ["RETURN 1"]
    assert pools[0].closed and pools[1].closed
    assert pools[2].borrowed == 0

    assert await gateway.execute("RETURN 1") is third.result
    gateway.close()


@pytest.mark.anyio
async def test_deleted_graph_is_not_silently_replaced_by_default(settings: Settings) -> None:
    graph = "SESSION SET GRAPH /finance/old_graph"
    new_graph = "SESSION SET GRAPH /finance/new_graph"
    query = "MATCH (n) RETURN n LIMIT 1"
    first = FakeClient(responses=[FakeResult(), FakeResult("NR405")])
    second = FakeClient(responses=[FakeResult("01G03"), FakeResult(), FakeResult()])
    gateway, _ = open_gateway(settings, first, second)

    await gateway.execute(graph)
    with pytest.raises(NebulaMCPError) as caught:
        await gateway.execute(query)
    assert caught.value.database_code == "01G03"
    assert second.statements == [graph]
    await gateway.execute(new_graph)
    await gateway.execute(query)
    assert second.statements == [graph, new_graph, query]
    gateway.close()


@pytest.mark.anyio
async def test_graph_selection_retries_without_reselecting_the_old_graph(settings: Settings) -> None:
    old_graph = "SESSION SET GRAPH /finance/old_graph"
    new_graph = "SESSION SET GRAPH /finance/new_graph"
    first = FakeClient(responses=[FakeResult(), FakeResult("NR405")])
    second = FakeClient()
    gateway, _ = open_gateway(settings, first, second)

    await gateway.execute(old_graph)
    assert await gateway.execute(new_graph) is second.result
    await gateway.execute("RETURN 1")
    assert second.statements == [new_graph, "RETURN 1"]
    gateway.close()


@pytest.mark.anyio
@pytest.mark.parametrize("method", ["execute", "execute_mutation"])
async def test_connection_loss_does_not_replay_writes(settings: Settings, method: str) -> None:
    statement = "INSERT (:Account)"
    first = FakeClient(error=ConnectionResetError("private endpoint detail"))
    second = FakeClient()
    gateway, pools = open_gateway(settings, first, second)

    with pytest.raises(NebulaMCPError) as caught:
        await getattr(gateway, method)(statement)
    assert caught.value.category == "connection_error"
    assert not caught.value.retryable
    assert first.statements == [statement]
    assert pools[0].closed and pools[1].borrowed == 0

    await gateway.execute("RETURN 1")
    assert second.statements == ["RETURN 1"]
    gateway.close()


@pytest.mark.anyio
@pytest.mark.parametrize("code", ["01G03", "42001", "NE000", "28000", "NR406"])
async def test_non_session_errors_do_not_reconnect(settings: Settings, code: str) -> None:
    first = FakeClient(result=FakeResult(code, "Graph not found"))
    gateway, pools = open_gateway(settings, first)

    assert await gateway.execute("RETURN 1") is first.result
    assert first.statements == ["RETURN 1"]
    assert not pools[0].closed
    gateway.close()
