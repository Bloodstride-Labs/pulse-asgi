"""Bind CPython's coroutine and callback conventions to native state transitions."""
import asyncio
import json
import logging
import os
import sys
from functools import partial
from ._native import dispatch

logger = logging.getLogger("pulse")


async def _drive(op, state, value=None):
    pc, error = 0, None
    while True:
        step = dispatch(op, state, pc, value, error)
        if step is None:
            return
        pc, result = step
        if not pc:
            return result
        try:
            value, error = await result, None
        except Exception as exc:
            value, error = None, exc


async def _invoke(fn, *args):
    return await fn(*args)


def _callback(op, state, *args):
    try:
        return dispatch(op, state, *args)
    except Exception as exc:
        return dispatch(99, state, exc)


class ParserCallbacks:
    """Bind the parser's synchronous callback signatures to Blood."""
    def __init__(self, state):
        for op, name in enumerate(("on_url", "on_header", "on_headers_complete",
                                   "on_body", "on_message_complete"), 40):
            setattr(self, name, partial(dispatch, op, state))


class FairStarts:
    """Let timers and stream continuations advance between bursts of new handlers."""
    def __init__(self, loop, width):
        self.loop = loop
        self.tickets = asyncio.Semaphore(width)

    async def __call__(self, fn, scope, receive, send):
        if scope["type"] == "http":
            await self.tickets.acquire()
            self.loop.call_soon(self.tickets.release)
        return await fn(scope, receive, send)


class Protocol(asyncio.Protocol):
    def __init__(self, worker):
        if worker.get("starts_per_turn") and not isinstance(worker["invoke"], FairStarts):
            worker["invoke"] = FairStarts(worker["loop"], worker["starts_per_turn"])
        state = {"worker": worker}
        for op, name in enumerate(("connection_made", "data_received", "connection_lost",
                                  "pause_writing", "resume_writing", "eof_received"), 1):
            setattr(self, name, partial(_callback, op, state))

def _access_event(exchange, failed, now):
    """Serialize only allowlisted fields. Never log an ASGI scope or exception."""
    status = exchange.get("status")
    rejected = exchange.get("rejected_status")
    if rejected is not None:
        status, outcome = rejected, "rejected"
    elif not exchange.get("finished") and exchange["connection"].get("closed"):
        outcome = "disconnect"
        if exchange.get("prefix"):
            status = None
    elif failed or not exchange.get("finished"):
        outcome = "error"
        if status is None or exchange.get("prefix"):
            status = 500
    else:
        outcome = "complete"
    record = {
        "event": "access",
        "protocol": "websocket" if exchange.get("ws") else "http",
        "worker_pid": os.getpid(),
        "status": int(status) if status is not None else None,
        "outcome": outcome,
        "duration_ms": round(max(0.0, now - exchange["access_start"]) * 1000, 3),
        "response_bytes": None if exchange.get("ws") else exchange["access_bytes"],
    }
    try:
        sys.stderr.write(json.dumps(record, separators=(",", ":")) + "\n")
    except (OSError, ValueError):
        # A closed diagnostic stream must not break keep-alive processing.
        pass
