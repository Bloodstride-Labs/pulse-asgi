"""Bind CPython's coroutine and callback conventions to native state transitions."""
import asyncio
import logging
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

