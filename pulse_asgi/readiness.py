"""Per-worker Linux readiness. A marker is valid only while locked."""
import argparse
import fcntl
import logging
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("pid", type=int)
    args = parser.parse_args()
    raise SystemExit(0 if ready(args.directory, args.pid) else 1)
