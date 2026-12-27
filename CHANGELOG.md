# Changelog

## 0.1.0a5

[Release assets](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a5) · [PR #12](https://github.com/Bloodstride-Labs/pulse-asgi/pull/12) · [All trials and losses](bench/joint64/RESULTS.md)

- Reuse connection callbacks and reduce temporary allocations during chunk framing.
- Share one scheduled flush across waiting HTTP streams on a worker. Buffers and payloads remain separate per connection.
- Add `--unbuffered` for direct writes and tests for interleaved streams, mutable buffers, chunk boundaries, pipelining and immediate progress.

### Upgrading from alpha 4

The first block still goes directly to the transport. Small, immutable intermediate HTTP/1.1 chunks can now be grouped. The worker requests a flush after 2 ms. An overloaded event loop can take longer. Use `--unbuffered` if individual event delivery is latency-sensitive. WebSocket and fixed-length response writes are unchanged.

Install the wheel for your CPython version into a fresh virtual environment with the current application dependencies. Run `python -m pip check`, test normal and streaming requests on a separate port, and keep the previous environment for [rollback](docs/operations.md).

At 64 clients, the measured alpha 5 implementation beat alpha 3, Uvicorn and Granian on both hosts by the median rule. It added 3.770 ms to local p99 against alpha 4. The advantage over alpha 3 on hosted throughput was 1.24%. See the [study design](bench/joint64/README.md) for experimental builds and exclusions.

## 0.1.0a4

[Release assets](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a4) · [Mixed traffic PR](https://github.com/Bloodstride-Labs/pulse-asgi/pull/8) · [Measurements and losses](bench/mixed64/RESULTS.md)

- Queue new HTTP tasks while a worker is streaming. This gives pending stream continuations a chance to run. Eligible requests can start immediately again after the last stream completes, fails or is cancelled.
- Reuse the last encoded HTTP chunk size within a response. Each body block is still supplied by the app and written on its own send.
- Reduce temporary CPython references during flag checks. Add regression tests for overlapping streams, exceptions, cancellation and changing chunk sizes.

### Upgrading from alpha 3

The CLI and dependency ranges are unchanged. Install the wheel for your interpreter into a fresh environment with your app dependencies, run `python -m pip check`, and verify normal and streaming requests on a separate port. A long-lived HTTP stream can keep its worker on ordinary task scheduling even when it is quiet. Check your app’s latency under representative load before routing traffic. Keep the previous environment available for [rollback](docs/operations.md).

Throughput did not improve uniformly. At 64 clients the alpha 4 candidate had lower median p99 than alpha 3 on both hosts, but throughput fell 0.35% on the GitHub runner and 3.84% locally.

## 0.1.0a3

[Release assets](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a3) · [Scheduling PR](https://github.com/Bloodstride-Labs/pulse-asgi/pull/5) · [Benchmarks and losses](bench/scheduling/RESULTS.md)

- Start eligible HTTP applications in isolated asyncio tasks up to their first suspension. Respect custom task factories and keep pipelined requests ordered.
- Reuse active idle and request timers, recheck absolute deadlines on wakeup and keep read and write limits independent.
- Reduce Python callback allocations and classify HTTP field names in Blood. Five new tests cover custom factories, request isolation and stale timeouts.
- Retain the scheduling implementation from f4527ce. A direct chunk formatter regressed under mixed traffic and was removed.

### Upgrading from alpha 2

The CLI, app entry point and dependency ranges are unchanged. Install the wheel for your interpreter into a new environment, run `python -m pip check` and verify a request on a separate port. Test any code that depends on the order in which callbacks start. A handler can now run before the next event-loop turn. Keep the alpha 2 environment for [rollback](docs/operations.md).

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
