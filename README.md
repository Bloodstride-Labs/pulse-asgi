<img src="site/mark.svg" width="76" alt="Pulse logo">

# Pulse ASGI

Run FastAPI and Starlette applications with a server written in Blood. Pulse loads an ordinary Python `module:app`, starts an asyncio loop in each worker and speaks HTTP/1.1 and WebSockets.

**Experimental alpha.** Linux x86-64, GIL-enabled CPython. The Blood compiler is pre-alpha. This release has no independent security audit or long-duration production validation.

[Website](https://pulse-asgi.vercel.app) · [Releases](https://github.com/Bloodstride-Labs/pulse-asgi/releases) · [CI](https://github.com/Bloodstride-Labs/pulse-asgi/actions/workflows/verify.yml) · [Benchmarks](bench/README.md) · [Operations](docs/operations.md) · [Security](SECURITY.md)

## Scheduling candidate

The development build in [PR #5](https://github.com/Bloodstride-Labs/pulse-asgi/pull/5) changes how workers start application tasks and recheck deadlines. The [scheduling study](bench/scheduling/RESULTS.md) covers both delayed routes and FastAPI mixed traffic, including repeated rounds, misses and regressions. Use the [source build instructions](MAINTAINING.md) to test this branch. The downloads below remain the published alpha 2 release.

## Install 0.1.0a2

[Alpha 2](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a2) includes [PR #1](https://github.com/Bloodstride-Labs/pulse-asgi/pull/1). Blood now frames responses, combines headers with the first small body chunk and allocates receive queues only when needed. Workers use httptools and uvloop. See the [benchmark comparison](#performance) and [upgrade notes](CHANGELOG.md).

Use a virtual environment on Linux x86-64 with glibc 2.34 or newer. The example uses CPython 3.12. The release also includes [3.13](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a2/pulse_asgi-0.1.0a2-cp313-cp313-manylinux_2_34_x86_64.whl) and [3.14](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a2/pulse_asgi-0.1.0a2-cp314-cp314-manylinux_2_34_x86_64.whl) wheels, a Python source distribution and [SHA256SUMS](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a2/SHA256SUMS).

```sh
python -m pip install --upgrade https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a2/pulse_asgi-0.1.0a2-cp312-cp312-manylinux_2_34_x86_64.whl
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

**Pulse improved over alpha 1 on all ten workloads under a 30 ms p99 ceiling.** It led the four servers in six. Uvicorn led delayed I/O on both frameworks and FastAPI mixed traffic. Granian led FastAPI JSON.

The table shows the highest observed valid responses per second with zero errors and p99 at or below 30 ms. **Bold** marks the highest rate per row. Each server could qualify at a different concurrency and actual latency.

<!-- sweep:start -->

| Workload | Pulse a1 | Pulse a2 code | Uvicorn | Granian | Hypercorn |
|---|---:|---:|---:|---:|---:|
| Starlette / JSON | 2,395 | **6,581** | 6,071 | 6,512 | 2,106 |
| Starlette / Upload | 1,879 | **4,223** | 3,602 | 4,104 | 1,657 |
| Starlette / Stream | 1,198 | **3,501** | 1,968 | 1,842 | 873 |
| Starlette / Delayed I/O | 1,753 | 2,730 | **3,924** | 1,217 | 840 |
| Starlette / Mixed | 684 | **5,233** | 3,137 | 3,265 | 541 |
| FastAPI / JSON | 1,608 | 5,725 | 4,896 | **6,350** | 1,400 |
| FastAPI / Upload | 1,179 | **3,793** | 2,225 | 1,993 | 591 |
| FastAPI / Stream | 840 | **2,857** | 1,441 | 1,046 | 444 |
| FastAPI / Delayed I/O | 292 | 1,359 | **5,242** | 1,152 | 272 |
| FastAPI / Mixed | 596 | 2,288 | **3,599** | 2,496 | 432 |

<!-- sweep:end -->

**Near 20 ms p99**, all four servers landed within 18–22 ms on eight workloads. Pulse led throughput on FastAPI JSON and uploads. It lost the other six, and neither lead also matched or improved both rivals’ p99. Starlette upload and streaming missed the band. At identical client counts across the fixed sweep, Pulse delivered higher throughput at equal or lower p99 than both Uvicorn and Granian in **22 of 50** cases. Both competitors beat Pulse on both metrics in six.

The [measured candidate](https://github.com/Bloodstride-Labs/pulse-asgi/commit/f67ed3564c64eca0bc88e2575d382ac8bd0e38b6) used the same server code as alpha 2, with development version metadata. The control was a fresh run of the published alpha 1 wheel. These short loopback tests on a shared WSL2 host used one worker on one logical CPU, keep-alive, warning-level logging and identical apps. The 200-point sweep and 231-point targeted study verified 1,513,724 responses with zero errors. The results do not establish a general latency advantage or production capacity.

[Actual p99, CPU, RSS, startup and losses](bench/optimization/RESULTS.md) · [All 499 points including the control and pilot](bench/optimization/points.csv) · [Profiles and reproduction steps](bench/optimization/README.md) · [Earlier studies](bench/README.md)

## Development

See [maintenance and build instructions](MAINTAINING.md) for the pinned Blood compiler and clean install gates. The [MIT license](LICENSE) applies to the project. See [notices](licenses/) for runtime licensing.
