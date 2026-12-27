<img src="site/mark.svg" width="76" alt="Pulse logo">

# Pulse ASGI

Run FastAPI and Starlette applications with a server written in Blood. Pulse loads an ordinary Python `module:app`, starts an asyncio loop in each worker and speaks HTTP/1.1 and WebSockets.

**Experimental alpha.** Linux x86-64, GIL-enabled CPython. The Blood compiler is pre-alpha. This release has no independent security audit or long-duration production validation.

[Website](https://pulse-asgi.vercel.app) · [Releases](https://github.com/Bloodstride-Labs/pulse-asgi/releases) · [CI](https://github.com/Bloodstride-Labs/pulse-asgi/actions/workflows/verify.yml) · [Benchmarks](bench/README.md) · [Operations](docs/operations.md) · [Security](SECURITY.md)

## Development comparison

[PR #8](https://github.com/Bloodstride-Labs/pulse-asgi/pull/8) changes scheduling while HTTP streams are open. In the [64-client study](bench/mixed64/RESULTS.md) the candidate led Uvicorn and Granian on both median throughput and p99 on both hosts. It met the alpha 2 recovery rule on the hosted runner and missed locally. The [method and raw results](bench/mixed64/README.md) include all six rounds, release controls and the longer follow-up. The wheels below are the alpha 3 release.

## Install 0.1.0a3

[Alpha 3](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a3) includes [PR #5](https://github.com/Bloodstride-Labs/pulse-asgi/pull/5). Workers start eligible HTTP tasks immediately, reuse idle and request timers, and isolate each request’s context and scope. See the [performance results](#performance) and [upgrade notes](CHANGELOG.md).

Use a virtual environment on Linux x86-64 with glibc 2.34 or newer. The example uses CPython 3.12. The release also includes [3.13](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a3/pulse_asgi-0.1.0a3-cp313-cp313-manylinux_2_34_x86_64.whl) and [3.14](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a3/pulse_asgi-0.1.0a3-cp314-cp314-manylinux_2_34_x86_64.whl) wheels, a Python source distribution and [SHA256SUMS](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a3/SHA256SUMS).

```sh
python -m pip install --upgrade https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a3/pulse_asgi-0.1.0a3-cp312-cp312-manylinux_2_34_x86_64.whl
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

**Delayed I/O improved more consistently than FastAPI mixed traffic.** The three-round study compared Pulse with Uvicorn, Granian in ASGI mode, Hypercorn and the published alpha 2 wheel. One worker ran on one logical CPU, with keep-alive enabled, access logs off and the same application code on every server. A strict win requires higher throughput at equal or lower observed p99 than **both Uvicorn and Granian**, with no response errors.

### Three rotated rounds

Each entry shows **valid responses/s @ p99 in milliseconds**. The rate and latency are separate medians. The last column counts individual rounds that met the strict rule.

<!-- scheduling:start -->

| Route | Clients | Alpha 3 | Uvicorn | Granian | Hypercorn | Alpha 2 | vs both | Wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Starlette / Delayed I/O | 16 | 1,479 @ 13.007 | 1,475 @ 12.572 | 1,481 @ 13.133 | 1,243 @ 14.828 | 1,490 @ 12.489 | Split | 0/3 |
| Starlette / Delayed I/O | 32 | 2,915 @ 13.405 | 2,971 @ 13.847 | 2,942 @ 14.005 | 2,002 @ 17.668 | 2,997 @ 12.817 | Split | 1/3 |
| Starlette / Delayed I/O | 64 | 5,880 @ 15.348 | 5,875 @ 17.311 | 5,747 @ 17.473 | 3,226 @ 27.934 | 5,905 @ 15.709 | Ahead | 2/3 |
| FastAPI / Delayed I/O | 16 | 1,488 @ 12.458 | 1,476 @ 12.571 | 1,476 @ 12.676 | 1,237 @ 16.908 | 1,453 @ 13.000 | Ahead | 1/3 |
| FastAPI / Delayed I/O | 32 | 2,948 @ 13.948 | 2,909 @ 15.333 | 2,897 @ 16.063 | 2,485 @ 18.598 | 2,890 @ 13.878 | Ahead | 3/3 |
| FastAPI / Delayed I/O | 64 | 5,731 @ 20.144 | 5,697 @ 21.469 | 5,653 @ 21.410 | 3,909 @ 28.591 | 5,644 @ 19.495 | Ahead | 0/3 |
| FastAPI / Mixed | 16 | 3,663 @ 12.067 | 3,917 @ 12.153 | 5,225 @ 11.182 | 2,298 @ 15.323 | 3,513 @ 12.016 | Split | 0/3 |
| FastAPI / Mixed | 32 | 5,403 @ 14.228 | 4,865 @ 16.090 | 7,318 @ 15.447 | 2,890 @ 24.824 | 5,094 @ 14.287 | Split | 0/3 |
| FastAPI / Mixed | 64 | 6,552 @ 25.896 | 7,278 @ 27.037 | 7,684 @ 22.998 | 3,347 @ 41.208 | 7,444 @ 24.664 | Split | 1/3 |

<!-- scheduling:end -->

Alpha 3 met the rule in **4 of 9 median comparisons** and **8 of 27 individual rounds**. FastAPI delayed I/O at 32 clients won in all three rounds. At 64 clients, it led on the two medians but never met both conditions together in a single round.

**FastAPI mixed traffic lost to Granian on throughput at all three loads.** At 64 clients, Pulse also lost 12.0% throughput against alpha 2 and added 1.23 ms p99. On a different runner, a five-round follow-up found that the same Pulse implementation beat both rivals at 32 and 64 clients and missed at 16. The experimental chunk formatter in that study lost 30.1% throughput and added 5.22 ms p99 at 64 clients versus the retained implementation. It was removed before release.

### Separate local measurements

On the shared WSL2 host, Pulse met the strict rule in **39 of 50** same-client comparisons. Both rivals beat it on both metrics in one. When concurrency was adjusted to target 20 ms p99, all ten workloads qualified within 18–22 ms. Only Starlette JSON met the strict rule. FastAPI mixed reached 3,030 responses/s at 21.802 ms, with higher throughput and higher latency than both rivals.

The [measured development build](https://github.com/Bloodstride-Labs/pulse-asgi/commit/f4527ce00bb5a798489aabbddad478f3ebfb3a5a) used the same server sources as alpha 3. The six studies recorded 4,183,564 verified responses with zero errors across 687 points, including the pilot and rejected experiment. Short loopback tests on different machines do not establish a general lead or production capacity.

[Full results, including losses and per-round data](bench/scheduling/RESULTS.md) · [CSV](bench/scheduling/points.csv) · [Profiles and methods](bench/scheduling/README.md) · [Earlier studies](bench/README.md)

## Development

See [maintenance and build instructions](MAINTAINING.md) for the pinned Blood compiler and clean install gates. The [MIT license](LICENSE) applies to the project. See [notices](licenses/) for runtime licensing.
