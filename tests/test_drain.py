import asyncio
import pytest
from pulse_asgi.admission import AdmissionLimit, RouteAdmission


def test_queued_work_finishes_before_drain():
    async def scenario():
        gates = [asyncio.Event(), asyncio.Event()]
        entered = [asyncio.Event(), asyncio.Event()]
        sent = []

        async def app(scope, receive, send):
            if scope["type"] != "http":
                return scope["type"]
            row = scope["row"]
            entered[row].set()
            await gates[row].wait()

        async def send(event):
            sent.append(event)

        pool = AdmissionLimit(app, active=1, waiting=1, timeout=5)
        def request(index):
            return pool({"type":"http", "row":index}, None, send)
        with pytest.raises(RuntimeError):
            await pool.wait_drained()
        first = asyncio.create_task(request(0))
        await entered[0].wait()
        second = asyncio.create_task(request(1))
        await asyncio.sleep(0)
        assert pool.queued == 1
        pool.start_drain()
        pool.start_drain()
        assert pool.draining
        await request(2)
        assert sent[0]["status"] == 503
        assert pool.rejected == 1
        waiter = asyncio.create_task(pool.wait_drained())
        gates[0].set()
        await first
        await entered[1].wait()
        await asyncio.sleep(0)
        assert not waiter.done()
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        assert not second.done()
        gates[1].set()
        await second
        await pool.wait_drained()
        assert pool.queued == pool.running == 0
        assert await pool({"type":"lifespan"}, None, send) == "lifespan"
        assert await pool({"type":"websocket"}, None, send) == "websocket"
    asyncio.run(asyncio.wait_for(scenario(), 5))


def test_drain_across_routes_and_cancellation():
    async def scenario():
        held = asyncio.Event()
        sent = []
        async def send(event):
            sent.append(event)
        async def app(scope, receive, send):
            await held.wait()
        pools = RouteAdmission(app, routes={"/bulk":{"active":1,"waiting":1}}, default={"active":1})
        status = pools.with_pressure("/pressure")
        def request(path):
            return status({"type":"http","path":path,"method":"GET"}, None, send)
        running = asyncio.create_task(request("/bulk"))
        await asyncio.sleep(0)
        queued = asyncio.create_task(request("/bulk"))
        await asyncio.sleep(0)
        pools.start_drain()
        assert pools.draining
        await request("/other")
        await request("/bulk")
        await request("/pressure")
        assert [e["status"] for e in sent if "status" in e] == [503,503,200]
        queued.cancel()
        with pytest.raises(asyncio.CancelledError):
            await queued
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(pools.wait_drained(), 0.01)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        await pools.wait_drained()
        assert pools.snapshot()["routes"]["/bulk"]["waiting"] == 0
    asyncio.run(asyncio.wait_for(scenario(), 5))


def test_idle_drain_is_immediate_and_permanent():
    async def scenario():
        async def app(*args):
            pytest.fail("unexpected admission")
        pool = AdmissionLimit(app, active=1)
        pool.start_drain()
        await pool.wait_drained()
        pool.start_drain()
        await pool.wait_drained()
        assert pool.draining
    asyncio.run(asyncio.wait_for(scenario(), 2))
