"""The same handlers run under every server. No server-specific code."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect


@asynccontextmanager
async def lifespan(app):
    yield {"greeting": "pulse"}


async def small(request: Request):
    return JSONResponse({"service": request.state.greeting, "ok": True})


async def upload(request: Request):
    size = 0
    async for block in request.stream():
        size += len(block)
    return JSONResponse({"bytes": size})


async def stream(request: Request):
    async def blocks():
        for _ in range(8):
            yield b"x" * 1024
            await asyncio.sleep(0)

    return StreamingResponse(blocks(), media_type="application/octet-stream")


async def delay(request: Request):
    await asyncio.sleep(0.010)
    return await small(request)


async def echo(websocket: WebSocket):
    await websocket.accept(subprotocol="pulse" if "pulse" in websocket.scope["subprotocols"] else None)
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("text") is not None:
                await websocket.send_text(message["text"])
            else:
                await websocket.send_bytes(message["bytes"])
    except WebSocketDisconnect:
        pass


star = Starlette(lifespan=lifespan, routes=[
    Route("/json", small), Route("/upload", upload, methods=["POST"]),
    Route("/stream", stream), Route("/delay", delay), WebSocketRoute("/echo", echo)])
fast = FastAPI(lifespan=lifespan)
fast.get("/json")(small)
fast.post("/upload")(upload)
fast.get("/stream")(stream)
fast.get("/delay")(delay)
fast.websocket("/echo")(echo)
