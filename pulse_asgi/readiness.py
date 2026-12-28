"""Per-worker Linux readiness. A marker is valid only while locked."""
import argparse
import fcntl
import logging
import json
import math
import time
import os
import stat
from pathlib import Path


def ready(directory, pid):
    """Return False for a stale file, a missing worker, or an unreadable marker."""
    if type(pid) is not int or pid <= 0:
        raise ValueError("expected a positive worker PID")
    try:
        fd = os.open(Path(directory) / f"{pid}.ready", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return False
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            return False
        finally:
            os.close(fd)
    except OSError:
        return False


class WorkerReadiness:
    def __init__(self, directory):
        self.directory = directory
        self.name = f"{os.getpid()}.ready"
        self.fd = self.parent = None

    def publish(self):
        if self.parent is not None:
            raise RuntimeError("worker already registered")
        self.parent = os.open(self.directory, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(self.parent)
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise PermissionError("ready directory must be private and owned by the worker")
            fd = os.open(self.name, os.O_WRONLY | os.O_CREAT | os.O_NONBLOCK | os.O_NOFOLLOW,
                         0o600, dir_fd=self.parent)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
                    raise PermissionError("invalid readiness marker")
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.fd = fd
            except BaseException:
                os.close(fd)
                raise
        except BaseException:
            os.close(self.parent)
            self.parent = None
            raise

    def withdraw(self):
        if self.fd is None:
            return
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            current = os.stat(self.name, dir_fd=self.parent, follow_symlinks=False)
            if os.path.samestat(os.fstat(self.fd), current):
                os.unlink(self.name, dir_fd=self.parent)
        except FileNotFoundError:
            pass
        except OSError:
            logging.getLogger("pulse").warning("Readiness marker cleanup failed")
        finally:
            os.close(self.fd)
            os.close(self.parent)
            self.fd = self.parent = None


def pool_status(directory, pids, *, minimum=None, wait=0, stable_for=0):
    """Poll a fixed worker set. Do not count duplicate PIDs or unrelated markers."""
    pids = tuple(pids)
    if not pids or any(type(pid) is not int or pid <= 0 for pid in pids):
        raise ValueError("supply positive worker PIDs")
    if len(set(pids)) != len(pids):
        raise ValueError("duplicate worker PID")
    if minimum is None:
        minimum = len(pids)
    if type(minimum) is not int or not 1 <= minimum <= len(pids):
        raise ValueError("minimum must be between one and the number of workers")
    if type(wait) not in (int, float) or not math.isfinite(wait) or not 0 <= wait <= 3600:
        raise ValueError("wait must be between 0 and 3600 seconds")
    if type(stable_for) not in (int, float) or not math.isfinite(stable_for) or not 0 <= stable_for <= wait:
        raise ValueError("stable_for must be between zero and wait")
    deadline = time.monotonic() + wait
    since = {}
    while True:
        up, down = [], []
        for pid in pids:
            (up if ready(directory, pid) else down).append(pid)
        now = time.monotonic()
        since = {pid: since.get(pid, now) for pid in up}
        stable = [pid for pid in up if now - since[pid] >= stable_for]
        passed = len(stable) >= minimum
        remaining = deadline - now
        if passed or remaining <= 0:
            result = {"ready": passed, "minimum": minimum, "ready_pids": up, "unready_pids": down}
            if stable_for:
                result.update(stable_pids=stable, stable_for=stable_for)
            return result
        time.sleep(min(.05, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("pids", type=int, nargs="+", metavar="PID")
    parser.add_argument("--minimum", type=int, help="Required workers (default all supplied)")
    parser.add_argument("--wait", type=float, default=0, help="Poll until ready or timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Print the final probe result")
    parser.add_argument("--stable-for", type=float, default=0,
                        help="Require the same minimum number of individual workers to stay ready for N seconds")
    args = parser.parse_args()
    try:
        report = pool_status(args.directory, args.pids, minimum=args.minimum, wait=args.wait,
                             stable_for=args.stable_for)
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, sort_keys=True))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
