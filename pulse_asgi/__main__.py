"""Command-line configuration and application import."""
import argparse
import asyncio
import importlib
import logging
import math
import os
import sys
from .runtime import _drive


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


def main():
    p = argparse.ArgumentParser(prog="pulse-asgi")
    p.add_argument("application", metavar="module:app")
    p.add_argument("--host", default="127.0.0.1")
    for key, default in (("port", 8000), ("workers", 1), ("limit", 512),
                         ("backlog", 2048), ("max-restarts", 5),
                         ("max-body", 16777216), ("max-message", 1048576)):
        p.add_argument("--" + key, type=positive, default=default)
    for key, default in (("keep-alive", 5), ("read-timeout", 15), ("request-timeout", 60),
                         ("write-timeout", 15), ("ws-timeout", 120),
                         ("lifespan-timeout", 30), ("grace", 20)):
        p.add_argument("--" + key, type=seconds, default=default)
    p.add_argument("--no-lifespan", action="store_false", dest="lifespan")
    p.add_argument("--access-log", action="store_true")
    p.add_argument("--unbuffered", action="store_true", help="write each HTTP chunk directly to the transport")
    p.add_argument("--log-level", choices=["info", "warning", "error"], default="info")
    p.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(process)d %(levelname)s %(message)s")
    module, _, name = args.application.partition(":")
    if not module or not name or args.port > 65535:
        p.error("expected module:app and port in 1..65535")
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
        asyncio.run(_drive(20, config), loop_factory=uvloop.new_event_loop)


if __name__ == "__main__":
    main()
