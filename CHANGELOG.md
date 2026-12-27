# Changelog

## 0.1.0a2

[Release assets](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a2) · [HTTP optimization PR](https://github.com/Bloodstride-Labs/pulse-asgi/pull/1) · [Benchmarks and losses](bench/optimization/RESULTS.md)

- Use httptools callbacks for HTTP parsing and uvloop for worker event loops. WebSocket upgrades and frames continue to use wsproto.
- Validate response fields and content lengths in Blood. Combine headers with the first small body block and allocate receive queues on demand.
- Add 15 regression cases for framing, errors, pipelining, duplex streaming and WebSocket limits. Regenerate the public results from recorded measurements in CI.

### Upgrading from alpha 1

Keep your current app and `module:app` invocation. Install the matching alpha 2 wheel in a new virtual environment with your app dependencies. Allow pip to resolve the added httptools and uvloop dependencies. Use GIL-enabled CPython 3.12, 3.13 or 3.14 on Linux x86-64 with glibc 2.34 or newer.

Test applications that rely on a particular event loop, duplicate Content-Length headers, early header flushing, or HTTP/1.0 connection reuse. Pulse now holds headers until the first body event, rejects invalid framing, closes HTTP/1.0 responses and limits queued pipelined requests to 16. Run `python -m pip check` and test the new worker on a separate port before moving traffic. Keep the alpha 1 environment available for rollback. See [operations](docs/operations.md).

## 0.1.0a1

[First alpha](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a1) with HTTP/1.1, ASGI lifespan, WebSockets, streaming, backpressure and Linux worker supervision.
