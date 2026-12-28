"""A single monotonic Linux timerfd for short relative timers on each uvloop."""
import asyncio
import ctypes as C
import heapq
import itertools
import math
import os
import time

import uvloop


# Pulse wheels target Linux x86-64, including Python 3.12 without os.timerfd_create.
_libc = C.CDLL(None, use_errno=True)
_create = _libc.timerfd_create
_create.argtypes = [C.c_int, C.c_int]
_create.restype = C.c_int
_arm = _libc.timerfd_settime
_arm.argtypes = [C.c_int, C.c_int, C.POINTER(C.c_long), C.c_void_p]
_arm.restype = C.c_int
_Spec = C.c_long * 4


class _Timer(asyncio.TimerHandle):
    def cancel(self):
        # The heap here owns this handle, not asyncio's built-in scheduled queue.
        asyncio.Handle.cancel(self)


class PreciseLoop(uvloop.Loop):
    """Keep absolute deadlines and long waits on the normal loop."""

    def __init__(self):
        super().__init__()
        self._deadlines = []
        self._serial = itertools.count()
        self._armed_ns = 0
        self._timer_fd = _create(time.CLOCK_MONOTONIC, os.O_NONBLOCK | os.O_CLOEXEC)
        if self._timer_fd < 0:
            code = C.get_errno()
            super().close()
            raise OSError(code, os.strerror(code))
        try:
            self.add_reader(self._timer_fd, self._wake_timers)
        except BaseException:
            os.close(self._timer_fd)
            self._timer_fd = -1
            super().close()
            raise

    def _set_alarm(self, deadline):
        if self._armed_ns == deadline:
            return
        seconds, nanoseconds = divmod(deadline, 1_000_000_000)
        # Absolute CLOCK_MONOTONIC deadline, single shot.
        if _arm(self._timer_fd, 1, _Spec(0, 0, seconds, nanoseconds), None) < 0:
            code = C.get_errno()
            raise OSError(code, os.strerror(code))
        self._armed_ns = deadline

    def call_later(self, delay, callback, *args, context=None):
        if not callable(callback) or asyncio.iscoroutinefunction(callback):
            return super().call_later(delay, callback, *args, context=context)
        if (self.is_closed() or self.get_debug() or not 0 < delay <= 1.0
                or len(self._deadlines) >= 65536):
            return super().call_later(delay, callback, *args, context=context)
        deadline = time.monotonic_ns() + math.ceil(delay * 1_000_000_000)
        handle = _Timer(self.time()+delay, callback, args, self, context)
        if not self._armed_ns or deadline < self._armed_ns:
            self._set_alarm(deadline)
        heapq.heappush(self._deadlines, (deadline, next(self._serial), handle))
        return handle

    def _wake_timers(self):
        try:
            os.read(self._timer_fd, 8)
        except BlockingIOError:
            return
        self._armed_ns = 0
        now = time.monotonic_ns()
        due = []
        while self._deadlines:
            deadline, _, handle = self._deadlines[0]
            if handle.cancelled():
                heapq.heappop(self._deadlines)
            elif deadline <= now:
                heapq.heappop(self._deadlines)
                due.append(handle)
            else:
                self._set_alarm(deadline)
                break
        for handle in due:
            if not handle.cancelled():
                handle._run()

    def close(self):
        if self.is_running():
            raise RuntimeError("Cannot close a running loop")
        if self._timer_fd >= 0:
            self.remove_reader(self._timer_fd)
            os.close(self._timer_fd)
            self._timer_fd = -1
            for _, _, handle in self._deadlines:
                handle.cancel()
            self._deadlines.clear()
        super().close()
