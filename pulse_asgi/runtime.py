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


class HeaderBatch:
    """Amortize FFI entries without retaining any header across a parser feed."""
    __slots__ = ("state", "pending", "on_url", "on_body")

    def __init__(self, state):
        self.state = state
        self.pending = []
        self.on_url = partial(dispatch, 40, state)
        self.on_body = partial(dispatch, 43, state)

    def on_header(self, name, value):
        self.pending.append((name, value))
        if len(self.pending) == 8:
            self.flush()

    def flush(self):
        if self.pending:
            batch, self.pending = self.pending, []
            dispatch(45, self.state, batch)

    def on_headers_complete(self):
        self.flush()
        dispatch(42, self.state)

    def on_message_complete(self):
        self.flush()
        dispatch(44, self.state)


class Protocol(asyncio.Protocol):
    def __init__(self, worker):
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
