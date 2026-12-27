<img src="site/mark.svg" width="76" alt="Pulse logo">

# Pulse ASGI

[![Star pulse-asgi on GitHub](https://img.shields.io/github/stars/Bloodstride-Labs/pulse-asgi?style=flat&label=Star%20on%20GitHub&color=ef4b37)](https://github.com/Bloodstride-Labs/pulse-asgi)

Run FastAPI and Starlette applications with a server written in Blood. Pulse loads an ordinary Python `module:app`, starts an asyncio loop in each worker and speaks HTTP/1.1 and WebSockets.

**Experimental alpha.** Linux x86-64, GIL-enabled CPython. The Blood compiler is pre-alpha. This release has no independent security audit or long-duration production validation.

[Website](https://pulse-asgi.vercel.app) · [Releases](https://github.com/Bloodstride-Labs/pulse-asgi/releases) · [CI](https://github.com/Bloodstride-Labs/pulse-asgi/actions/workflows/verify.yml) · [Benchmarks](bench/README.md) · [Operations](docs/operations.md) · [Security](SECURITY.md)

## Development build

[PR #12](https://github.com/Bloodstride-Labs/pulse-asgi/pull/12) tests bounded buffering for small, intermediate HTTP chunks. The shared-flush build served more FastAPI mixed requests per second at lower median p99 than alpha 3, Uvicorn and Granian on both hosts at 64 clients. It met that rule in four of six hosted rounds and five of six local rounds. Local p99 was worse than alpha 4. [Full data, losses and exclusions](bench/joint64/RESULTS.md) · [Reproduction steps](bench/joint64/README.md)

This branch changes the timing of intermediate chunks. Use `--unbuffered` for direct writes. The published alpha 4 wheel below does not include this change.

## Install 0.1.0a4

[Alpha 4](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a4) includes [PR #8](https://github.com/Bloodstride-Labs/pulse-asgi/pull/8). While a worker has an open HTTP response stream, it queues new application tasks so existing streams can make progress. Blood reuses the last chunk-size line within a response and writes each payload immediately. See [performance](#performance) and [upgrade notes](CHANGELOG.md).

Use a virtual environment on Linux x86-64 with glibc 2.34 or newer. The example uses CPython 3.12. The release also includes [3.13](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a4/pulse_asgi-0.1.0a4-cp313-cp313-manylinux_2_34_x86_64.whl) and [3.14](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a4/pulse_asgi-0.1.0a4-cp314-cp314-manylinux_2_34_x86_64.whl) wheels, a Python source distribution and [SHA256SUMS](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a4/SHA256SUMS).

```sh
python -m pip install --upgrade https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a4/pulse_asgi-0.1.0a4-cp312-cp312-manylinux_2_34_x86_64.whl
pulse-asgi main:app --host 127.0.0.1 --port 8000
```

Use your existing app dependencies. For a fresh example install `fastapi` and save the following as `main.py`.

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/hello/{name}")
async def hello(name: str):
    return {"hello": name}
```

Run the command above and open `http://127.0.0.1:8000/hello/world`. For the repository’s unchanged framework fixtures, install the benchmark requirements and run `pulse-asgi bench.apps:star` or `pulse-asgi bench.apps:fast` from a clean checkout with the installed wheel. Use `--no-lifespan` only for apps without lifespan support. Startup failures stop the worker.

## How it works

| Source | Responsibility |
|---|---|
| [Blood connection state](native/connection.blood) | Flow control, task scheduling, disconnects, timeouts and cancellation |
| [HTTP input](native/http.blood), [output](native/response.blood) and [WebSockets](native/websocket.blood) | httptools parser callbacks, Blood response framing, ASGI event ordering and wsproto handshakes and frames |
| [Worker](native/worker.blood) and [supervisor](native/pool.blood) | Lifespan, admission, Linux shared listeners, shutdown and replacement |
| [CPython bridge](bridge.c) and [asyncio binding](pulse_asgi/runtime.py) | Reference lifetimes, Python calls, await continuation and protocol callback registration |

The native extension enters Blood with the GIL held. A callback’s temporary CPython references are released on return. Python containers own state across calls. Each ASGI app runs as a Python task on the worker’s uvloop event loop. The [callback test](tests/test_bridge.py) checks thread and loop identity, context isolation, cancellation and exception propagation. [Framing tests](tests/test_framing.py) cover validation, bodyless responses, partial writes and full-duplex streaming.

The [protocol tests](tests/test_protocol.py) cover selected [ASGI HTTP/WebSocket](https://asgi.readthedocs.io/en/latest/specs/www.html) and [lifespan](https://asgi.readthedocs.io/en/latest/specs/lifespan.html) behavior. There is no external conformance certification. HTTP trailers, HTTP/2, WebSocket compression, native TLS, transparent proxy headers and application hot reload are outside this release.

## Deployment

Start with `pulse-asgi main:app --workers 2 --limit 128` behind a TLS reverse proxy. Use `--help` for all flags. Read the [operations, upgrade and rollback guide](docs/operations.md) before exposure to traffic. Restart budgets are process-wide. Cooperative cancellation cannot interrupt blocking application code. Use an external process manager and request limits at the edge.

## Performance

**At 64 clients, Pulse led Uvicorn and Granian on both median throughput and p99 on both hosts.** It met that rule in all six paired rounds on the GitHub runner and three of six locally. The rate and p99 medians are computed separately, so the paired-round counts matter.

### FastAPI mixed traffic at 64 clients

Six five-second rounds per host used the same app, one worker on one logical CPU, keep-alive and no access logs. Each client rotated through JSON, a 64 KiB upload, eight streaming chunks and a 10 ms async delay. Each server occupied every launch position once. The table shows valid requests per second and p99 in milliseconds. Compare servers within each host.

<!-- mixed64:start -->

| Server | GitHub req/s | GitHub p99 ms | Local req/s | Local p99 ms |
|---|---:|---:|---:|---:|
| Pulse a4 | 10,100.0 | 18.835 | 2,401.0 | 82.569 |
| Pulse a2 | 9,150.8 | 18.852 | 2,577.0 | 83.883 |
| Pulse a3 | 10,135.2 | 19.346 | 2,496.9 | 87.816 |
| Uvicorn | 8,183.3 | 26.002 | 2,280.4 | 90.565 |
| Granian | 7,765.4 | 24.502 | 1,861.1 | 90.847 |
| Hypercorn | 3,438.5 | 39.992 | 864.9 | 172.513 |

<!-- mixed64:end -->

**Losses against prior releases.** On the hosted runner, alpha 4 served 10.37% more requests per second than alpha 2, but 0.35% fewer than alpha 3. Its p99 was 0.511 ms lower than alpha 3. On the local WSL2 host, throughput fell 6.83% against alpha 2 and 3.84% against alpha 3, even as p99 improved against both.

The original 12% throughput drop between alpha 2 and alpha 3 did not recur consistently. In a separate ten-second local check, alpha 4 beat alpha 2 by 19.90% on throughput but trailed alpha 3 by 6.89%. The short, noisy trials do not establish a universal recovery or a general performance lead. At 16 clients on the hosted runner, Granian led alpha 4 on both rate and p99.

The [measured candidate](https://github.com/Bloodstride-Labs/pulse-asgi/commit/4e844b64535885d0656bc0c0541cc39fa382701e) had the same server source as this release and development version metadata. Across 306 measurement points, 3,637,021 timed responses passed status and body validation. A separate two-minute soak at 64 clients completed 367,675 valid responses.

[Interactive results](https://pulse-asgi.vercel.app/#benchmarks) · [All rounds, losses, CPU, memory and startup](bench/mixed64/RESULTS.md) · [CSV](bench/mixed64/points.csv) · [Profiles and methods](bench/mixed64/README.md) · [Earlier studies](bench/README.md)

## Development

See [maintenance and build instructions](MAINTAINING.md) for the pinned Blood compiler and clean install gates. The [MIT license](LICENSE) applies to the project. See [notices](licenses/) for runtime licensing.

## More from Bloodstride Labs

If Pulse ASGI helps your work, [star the repository](https://github.com/Bloodstride-Labs/pulse-asgi) to find it again. [Explore the other tools](https://bloodstride-labs.vercel.app/#projects) or [follow Bloodstride Labs](https://github.com/Bloodstride-Labs) for new projects.
