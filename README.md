<img src="site/mark.svg" width="76" alt="Pulse logo">

# Pulse ASGI

Run FastAPI and Starlette applications with a server written in Blood. Pulse loads an ordinary Python `module:app`, starts an asyncio loop in each worker and speaks HTTP/1.1 and WebSockets.

**Experimental alpha.** Linux x86-64, GIL-enabled CPython. The Blood compiler is pre-alpha. This release has no independent security audit or long-duration production validation.

[Website](https://pulse-asgi.vercel.app) · [Releases](https://github.com/Bloodstride-Labs/pulse-asgi/releases) · [CI](https://github.com/Bloodstride-Labs/pulse-asgi/actions/workflows/verify.yml) · [Benchmarks](bench/README.md) · [Operations](docs/operations.md) · [Security](SECURITY.md)

## HTTP optimization branch

This checkout contains the proposed 0.1.0a2.dev0 changes from [PR #1](https://github.com/Bloodstride-Labs/pulse-asgi/pull/1). See [profile and benchmark evidence](bench/optimization/README.md) for the fresh control, latency-targeted trials, actual losses and raw samples. Build from this checkout with the [source instructions](MAINTAINING.md) to try the changes. The website and download below describe the published alpha.

## Install the 0.1.0a1 release

Use a Python 3.12 virtual environment on Linux x86-64 with glibc 2.34 or newer for the following wheel. Verify the SHA256SUMS file on the release page before installing downloaded artifacts.

```sh
python -m pip install https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a1/pulse_asgi-0.1.0a1-cp312-cp312-manylinux_2_34_x86_64.whl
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

## Earlier performance measurements

The [recorded comparison](bench/README.md) covered 200 points and 653,035 validated HTTP responses. Pulse trailed the fastest qualifying server in all ten comparisons under a shared 30 ms p99 budget. See [raw data and resource measurements](bench/results/) for observed latencies, CPU, RSS and startup. The benchmark revision and the later packaging changes are documented separately.

A [second run](bench/matched/README.md) adjusted client concurrency for each workload to target 20 ms p99. The table marks misses and links to the original samples.

## Development

See [maintenance and build instructions](MAINTAINING.md) for the pinned Blood compiler and clean install gates. The [MIT license](LICENSE) applies to the project. See [notices](licenses/) for runtime licensing.
