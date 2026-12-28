"""Bind CPython's coroutine and callback conventions to native state transitions."""
import asyncio
import json
import logging
import os
import sys
import time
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


class Protocol(asyncio.Protocol):
    def __init__(self, worker):
        state = {"worker": worker}
        for op, name in enumerate(("connection_made", "data_received", "connection_lost",
                                  "pause_writing", "resume_writing", "eof_received"), 1):
            setattr(self, name, partial(_callback, op, state))
        if worker.get("poll_us"):
            if "poll" not in worker:
                worker["poll"] = _Poll(worker["loop"], worker["poll_us"] * 1000)
            touch = worker["poll"].touch
            handler = self.data_received
            def on_data(data):
                touch()
                return handler(data)
            self.data_received = on_data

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

def _writer(transport):
    """Try one nonblocking plain TCP write, then permanently defer on pressure."""
    fallback = transport.write
    sock = transport.get_extra_info("socket")
    if sock is None or transport.get_extra_info("ssl_object") is not None:
        return fallback
    direct = True

    def write(data):
        nonlocal direct
        if not direct or transport.is_closing() or type(data) is not bytes or transport.get_write_buffer_size():
            direct = False
            return fallback(data)
        try:
            sent = os.write(sock.fileno(), data)
        except (BlockingIOError, InterruptedError):
            sent = 0
        except OSError:
            direct = False
            return fallback(data)
        if sent != len(data):
            direct = False
            fallback(data[sent:])
    return write


class _Poll:
    """Avoid long idle spins. A burst ends after a fixed period without reads."""
    def __init__(self, loop, period):
        self.loop = loop
        self.period = period
        self.scheduled = False
        self.until = 0

    def touch(self):
        self.until = time.monotonic_ns() + self.period
        if not self.scheduled:
            self.scheduled = True
            self.loop.call_soon(self.check)

    def check(self):
        if time.monotonic_ns() < self.until:
            self.loop.call_soon(self.check)
        else:
            self.scheduled = False
