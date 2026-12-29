"""Command-line configuration and application import."""
import argparse
import asyncio
import importlib
import json
import logging
import math
import os
import socket
import sys


def positive(value):
    number = int(value)
    if not 0 < number <= 2**31 - 1:
        raise argparse.ArgumentTypeError("expected a positive 32-bit integer")
    return number


def seconds(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("expected finite positive seconds")
    return number


def _listener(fd):
    """Take ownership of the inherited descriptor in this CLI process."""
    listener = socket.socket(fileno=fd)
    try:
        if (listener.family not in (socket.AF_INET, socket.AF_INET6)
                or listener.type != socket.SOCK_STREAM
                or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
                or (hasattr(socket, "SO_PROTOCOL") and
                    listener.getsockopt(socket.SOL_SOCKET, socket.SO_PROTOCOL) != socket.IPPROTO_TCP)):
            raise ValueError("expected a listening IPv4 or IPv6 TCP socket")
        listener.set_inheritable(False)
        listener.setblocking(False)
        return listener
    except BaseException:
        listener.close()
        raise


def main():
    p = argparse.ArgumentParser(prog="pulse-asgi")
    p.add_argument("application", metavar="module:app")
    p.add_argument("--host")
    p.add_argument("--port", type=positive)
    p.add_argument("--fd", type=positive, help="Use an inherited listening TCP descriptor (3 or higher)")
    for key, default in (("workers", 1), ("limit", 512),
                         ("backlog", 2048), ("max-restarts", 5),
                         ("max-body", 16777216), ("max-message", 1048576)):
        p.add_argument("--" + key, type=positive, default=default)
    for key, default in (("keep-alive", 5), ("read-timeout", 15), ("request-timeout", 60),
                         ("write-timeout", 15), ("ws-timeout", 120),
                         ("lifespan-timeout", 30), ("grace", 20)):
        p.add_argument("--" + key, type=seconds, default=default)
    p.add_argument("--no-lifespan", action="store_false", dest="lifespan")
    access = p.add_mutually_exclusive_group()
    access.add_argument("--access-log", action="store_true")
    access.add_argument("--access-log-json", action="store_true",
                        help="Emit one redacted JSON event per application exchange on stderr")
    p.add_argument("--unbuffered", action="store_true", help="write each HTTP chunk directly to the transport")
    p.add_argument("--log-level", choices=["info", "warning", "error"], default="info")
    p.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--check-config", action="store_true",
                   help="Validate arguments and print JSON without loading the application")
    p.add_argument("--ready-dir", help="Existing private directory for per-worker readiness locks")
    p.add_argument("--reload-on-hup", action="store_true",
                   help="Reload workers one by one on SIGHUP (requires --workers >= 2 and --ready-dir)")
    p.add_argument("--precise-timers", action="store_true",
                   help="Use a worker-local Linux timerfd for short relative timers")
    p.add_argument("--coalesce-streams", action="store_true",
                   help="Combine small HTTP/1.1 body fragments in bounded chunks")
    p.add_argument("--http-slots", type=positive,
                   help="Limit concurrent HTTP application calls per worker. Other requests queue in arrival order")
    p.add_argument("--starts-per-turn", type=positive,
                   help="Limit HTTP application starts per event-loop turn to improve fairness during bursts")
    args = p.parse_args()
    module, _, name = args.application.partition(":")
    if not module or not name or ":" in name:
        p.error("expected application in module:app form")
    if args.fd is not None:
        if args.fd < 3 or args.host is not None or args.port is not None:
            p.error("--fd must be at least 3 and cannot be combined with --host or --port")
    else:
        if args.host is None:
            args.host = "127.0.0.1"
        if args.port is None:
            args.port = 8000
    if args.port is not None and args.port > 65535:
        p.error("expected --port in 1..65535")
    if args.reload_on_hup and (args.workers < 2 or not args.ready_dir):
        p.error("--reload-on-hup requires at least two workers and --ready-dir")
    if args.http_slots is not None and args.http_slots > args.limit:
        p.error("--http-slots must not exceed --limit")
    if args.check_config:
        fields = ("host", "port", "workers", "limit", "backlog", "max_restarts",
                  "max_body", "max_message", "keep_alive", "read_timeout",
                  "request_timeout", "write_timeout", "ws_timeout", "lifespan_timeout",
                  "grace", "lifespan", "access_log", "access_log_json", "unbuffered", "log_level", "ready_dir", "precise_timers", "coalesce_streams", "starts_per_turn")
        report = {key: getattr(args, key) for key in fields}
        if args.http_slots is not None:
            report["http_slots"] = args.http_slots
        if args.reload_on_hup:
            report["reload_on_hup"] = True
        if args.fd is not None:
            report["fd"] = args.fd
        report["nominal_connection_limit"] = args.workers * args.limit
        print(json.dumps(report, sort_keys=True, indent=2))
        return
    del args.check_config
    if args.fd is None:
        return _serve(args, module, name, p)
    try:
        listener = _listener(args.fd)
    except (OSError, ValueError, OverflowError) as exc:
        p.error(f"invalid --fd {args.fd}: {exc}")
    with listener:
        args.listener = listener
        return _serve(args, module, name, p)


def _serve(args, module, name, p):
    from .runtime import _drive
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(process)d %(levelname)s %(message)s")
    sys.path.insert(0, os.getcwd())
    config = vars(args)
    if args.workers > 1 and not args.child:
        config.update(command=[sys.executable, "-m", "pulse_asgi", *sys.argv[1:], "--child"], interval=0.1)
        asyncio.run(_drive(30, config))
    else:
        config["app"] = getattr(importlib.import_module(module), name)
        if not callable(config["app"]):
            p.error("application must be callable")
        import uvloop
        readiness = None
        if args.ready_dir is not None:
            from .readiness import WorkerReadiness
            readiness = WorkerReadiness(args.ready_dir)
            config["readiness"] = readiness
        try:
            factory = uvloop.new_event_loop
            if args.precise_timers:
                from .precise import PreciseLoop
                factory = PreciseLoop
            asyncio.run(_drive(20, config), loop_factory=factory)
        finally:
            if readiness is not None:
                readiness.withdraw()


if __name__ == "__main__":
    main()
