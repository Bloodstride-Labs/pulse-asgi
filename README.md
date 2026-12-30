<img src="site/mark.svg" width="76" alt="Pulse logo">

# Pulse ASGI

[![Star pulse-asgi on GitHub](https://img.shields.io/github/stars/Bloodstride-Labs/pulse-asgi?style=flat&label=Star%20on%20GitHub&color=ef4b37)](https://github.com/Bloodstride-Labs/pulse-asgi)

Run FastAPI and Starlette applications with a server written in Blood. Pulse loads an ordinary Python `module:app`, starts an asyncio loop in each worker and speaks HTTP/1.1 and WebSockets.

[Tail latency at 32 and 48 slots](bench/slots/README.md) · [Median latency with direct HTTP handoff](bench/handoff/README.md) · [Explore both hosts](https://pulse-asgi.vercel.app/#benchmarks)

[PostgreSQL with signed bearer authentication](bench/postgres/README.md) · 128, 256 and 512 clients · [Service and runner](bench/pg_bench.py)

[FastAPI and SQLite benchmark against Granian and Uvicorn](bench/recorded/README.md) · 16, 32 and 64 clients · [Raw measurements](bench/recorded/samples.jsonl)

**Experimental alpha.** Linux x86-64, GIL-enabled CPython. The Blood compiler is pre-alpha. This release has no independent security audit or long-duration production validation.

[Website](https://pulse-asgi.vercel.app) · [Releases](https://github.com/Bloodstride-Labs/pulse-asgi/releases) · [CI](https://github.com/Bloodstride-Labs/pulse-asgi/actions/workflows/verify.yml) · [Benchmarks](bench/README.md) · [Operations](docs/operations.md) · [Security](SECURITY.md)

**Try it offline** · [Check the latency budget for a batch](examples/first_run.py) · [Find an open starter task](https://github.com/Bloodstride-Labs/pulse-asgi/issues?q=is%3Aissue+is%3Aopen+no%3Aassignee+-linked%3Apr+label%3A%22good+first+issue%22)

Report a slow request in the final partial window. No running server is needed. From this checkout with Python 3.12+, run `python -m examples.first_run`. Expect `Slow window starts at line 3`.

**[Open the workbench · Inspect request latency](https://pulse-asgi.vercel.app/workbench/)**

Open a Pulse access log to find slow workers, error responses and disconnected clients. Download a per-worker summary without the raw request data. Paste JSON Lines from --access-log-json. Plain server messages are counted separately. Latencies use nearest-rank percentiles. Input limit 1 MiB.

For a local preview, run `python -m http.server 8000 --bind 127.0.0.1 --directory site` from this checkout and open [the local workbench](http://127.0.0.1:8000/workbench/). Run `node tests/workbench.mjs` to exercise the sample and error cases.

## Install 0.1.0a5

[Alpha 5](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a5) includes [PR #12](https://github.com/Bloodstride-Labs/pulse-asgi/pull/12). Each worker shares one scheduled flush across active HTTP streams. Each connection owns its own data. The first block goes straight to the transport. Small intermediate chunks can be combined, with a flush requested after 2 ms. Use `--unbuffered` for direct writes when individual event timing matters. See [upgrade notes](CHANGELOG.md) and [buffer limits](docs/operations.md).

Use a virtual environment on Linux x86-64 with glibc 2.34 or newer. The example uses CPython 3.12. The release also includes [3.13](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a5/pulse_asgi-0.1.0a5-cp313-cp313-manylinux_2_34_x86_64.whl) and [3.14](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a5/pulse_asgi-0.1.0a5-cp314-cp314-manylinux_2_34_x86_64.whl) wheels, a Python source distribution and [SHA256SUMS](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a5/SHA256SUMS).

```sh
python -m pip install --upgrade https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a5/pulse_asgi-0.1.0a5-cp312-cp312-manylinux_2_34_x86_64.whl
```

**Existing app** — Keep your application dependencies installed. Run `pulse-asgi module:app` from your project root, substituting your module and callable.

**Fresh example** — Install FastAPI with `python -m pip install fastapi`, then save the following as `main.py`.

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/hello/{name}")
async def hello(name: str):
    return {"hello": name}
```

Start the server in that directory.

```sh
pulse-asgi main:app --host 127.0.0.1 --port 8000
```

In a second terminal, check the response.

```sh
curl --fail http://127.0.0.1:8000/hello/world
# {"hello":"world"}
```

Press Ctrl+C in the first terminal to stop the server.

For the repository’s unchanged framework fixtures, install the benchmark requirements and run `pulse-asgi bench.apps:star` or `pulse-asgi bench.apps:fast` from a clean checkout with the installed wheel. Use `--no-lifespan` only for apps without lifespan support. Startup failures stop the worker.

## Serve on an inherited TCP listener

A Linux process manager can now bind the port once and pass the listening socket to Pulse. Use the current source build. The published alpha wheel predates this option.

~~~python
import socket
import subprocess
import sys

with socket.socket() as listener:
    listener.bind(("127.0.0.1", 8000))
    listener.listen(128)
    fd = listener.fileno()
    subprocess.run([sys.executable, "-m", "pulse_asgi", "main:app",
                    "--fd", str(fd), "--workers", "2"],
                   pass_fds=(fd,), check=True)
~~~

Use a listening IPv4 or IPv6 TCP descriptor numbered 3 or higher. Omit --host and --port. The supervisor holds its copy and passes it to every worker, including replacements. Each worker still runs its own application lifespan. The manager owns its original descriptor and can reuse it after Pulse stops. The shared socket becomes nonblocking and the event loop can apply the configured backlog. Keep the manager from accepting requests on it.

With --fd, --check-config validates the arguments and reports null host and port without opening the descriptor. Actual socket validation happens at startup. Existing connections stay with the worker that accepted them. The listener alone cannot preserve in-flight requests through a forced stop.

## Reload workers without stopping the pool

On Linux, use a source build and a private readiness directory. Start the supervisor from the directory containing your application.

~~~sh
ready_dir=$(mktemp -d)
python -m pulse_asgi main:app --workers 2 --ready-dir "$ready_dir" --reload-on-hup &
supervisor=$!
~~~

After startup, send SIGHUP to the supervisor PID only. Do not send it to the process group.

~~~sh
kill -HUP "$supervisor"
~~~

Pulse starts one additional worker and waits for every worker, including the candidate, to hold a readiness lock on two successive polls. It sends TERM to the outgoing worker and waits for it to exit before moving on. The usual HTTP grace period and WebSocket shutdown rules apply. A hung retiring worker is killed after the grace period plus the lifespan timeout and two seconds. SIGTERM to the supervisor stops the whole pool, including any extra process.

Allow memory and downstream connection capacity for one extra worker. Each new process imports the application afresh and can serve traffic once it listens. The readiness check gates retirement of the old process. It does not isolate traffic from a candidate or check application correctness.

A candidate that exits before handoff or misses the startup deadline (lifespan timeout plus two seconds) stops the roll. Existing workers stay in their slots. Earlier successful replacements are kept, so a partially completed roll may run mixed versions. Inspect the supervisor logs before retrying. Repeated HUP signals during a reload coalesce. Planned exits do not consume the crash restart budget.

Use at least two workers and a separate, owner-only readiness directory for this pool. This mode works with either --fd or the normal host and port. Without --reload-on-hup, Pulse leaves SIGHUP handling unchanged.

## Inspect a deployment before startup

From a checkout of this branch, run the following command before launching a service.

~~~sh
python -m pulse_asgi main:app --workers 2 --limit 128 --check-config
~~~

The JSON report includes timeouts, request limits and a nominal capacity of 256 connections. Each process has its own limit of 128. Traffic can be uneven. The command validates arguments without importing the application, starting a supervisor or opening a socket. It cannot confirm that the app exists or that the port is free. Invalid options exit with status 2.

## Gate a deployment on observed HTTP traffic

Run the following from a current source build with a log captured using --access-log-json.

~~~sh
python -m pulse_asgi.access_report --max-failures 0 --p95-ms 250 < service.log
~~~

The report counts statuses, accepted body bytes, disconnects, errors and skipped lines. Each latency percentile is a nearest-rank upper bound rounded up to a whole millisecond. Percentiles beyond ten seconds are null and fail a configured p95 limit. The histogram stays fixed in size. No input lines are echoed. Exit 1 indicates a breached threshold or no valid records. Use --strict for pure JSONL to fail on any skipped line. Ordinary server diagnostics can share stderr, so inspect skipped before drawing conclusions. This is an application measure, not network latency.

On Linux, run `python -m tests.soak --seconds 90 --workers 2 --clients 32` from the development checkout to check the loopback FastAPI service under mixed uploads, streams, delayed reads and JSON requests. The test reports valid responses by route and samples the worker processes for resource growth.

## Structured access logs

Use `--access-log-json` from the current checkout for redacted per-request status, elapsed time, response bytes, outcome and process ID on stderr. See [field definitions and limitations](docs/operations.md#json-access-records). The option is off by default.

## Gate a rollout on worker readiness

The checkout now supports a bounded wait and a JSON report for multiple workers. Run `python -m pulse_asgi.readiness ./pulse-ready 1201 1202 --minimum 2 --wait 10 --json` with the actual child PIDs. See [pool readiness](docs/operations.md#probe-a-worker-pool-during-a-rollout) for exit codes and limitations. These source features are newer than the published alpha wheel.

## Graceful worker drain

Use `--ready-dir` from a current Linux build to signal readiness locally after startup and withdraw it before shutting the listener. Probe the worker lock during deployments. See [readiness and drain](docs/operations.md#per-worker-readiness-and-drain) for the command, permissions, grace period and multi-worker semantics.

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

**At 64 clients, the alpha 5 implementation served more valid FastAPI requests per second at lower median p99 than alpha 3, Uvicorn and Granian on both hosts.** It beat all three simultaneously in **4 of 6** hosted rounds and **5 of 6** local rounds. Each rate and p99 below is a separate median, so the paired counts matter.

[Compare all five baselines](https://pulse-asgi.vercel.app/#benchmarks) using the same worker, clients and workload. The explorer reports throughput and p99 differences against Uvicorn, Granian, Hypercorn and Pulse alphas 3 and 4. Hypercorn and alpha 4 are additional comparisons outside the original three-target win rule.

### FastAPI mixed traffic at 64 clients

<!-- joint64:start -->

| Server | GitHub req/s | GitHub p99 ms | Local req/s | Local p99 ms |
|---|---:|---:|---:|---:|
| Pulse a5 | 10,452.2 | 18.744 | 3,302.4 | 61.264 |
| Pulse a3 | 10,324.7 | 19.204 | 2,408.2 | 98.164 |
| Pulse a4 | 10,234.2 | 19.262 | 3,248.5 | 57.494 |
| Uvicorn | 8,194.4 | 26.405 | 2,594.1 | 83.586 |
| Granian | 7,668.1 | 24.588 | 2,011.2 | 86.405 |
| Hypercorn | 3,417.3 | 39.692 | 1,042.6 | 150.675 |

<!-- joint64:end -->

**Where Pulse lost.** On the local WSL2 host, alpha 5 handled 1.66% more requests per second than alpha 4 but added **3.770 ms** to p99. On the GitHub runner, Granian served more requests per second than alpha 5 at 16 and 32 clients. The hosted advantage over alpha 3 at 64 clients was only **1.24%** in throughput and **0.460 ms** in p99.

The initial direct-write build missed the three-way target on both hosts. The per-connection timer passed on the hosted runner and missed on the clean local rerun. An earlier local run overlapped a soak test. Its 108 windows remain in the report, marked excluded. We repeated the entire run. The shared-flush implementation was the only one to pass on both hosts.

The [measured build](https://github.com/Bloodstride-Labs/pulse-asgi/commit/664a71b9fb15786b51b3fe97aebd69992b9b8d13) used the same server sources as alpha 5 with development version metadata. The six-round test used one worker on one logical CPU, persistent connections and the same FastAPI handlers for JSON, a 64 KiB upload, eight streamed blocks and a 10 ms asynchronous delay. Each server occupied each launch position once. Compare servers within a host and experiment. The short loopback trials do not establish a general performance lead.

Across the full study, 8,661,793 responses passed validation in 828 windows, including earlier builds and the excluded run. A separate two-minute soak of the retained build completed 509,457 valid responses with 64 clients.

[Interactive results](https://pulse-asgi.vercel.app/#benchmarks) · [All rounds and losses](bench/joint64/RESULTS.md) · [CSV](bench/joint64/points.csv) · [Profiles and methods](bench/joint64/README.md) · [Earlier studies](bench/README.md)

## Development

See [maintenance and build instructions](MAINTAINING.md) for the pinned Blood compiler and clean install gates. The [MIT license](LICENSE) applies to the project. See [notices](licenses/) for runtime licensing.

[Contribution guide](CONTRIBUTING.md)

## More from Bloodstride Labs

[Explore all Bloodstride libraries](https://bloodstride-labs.vercel.app/#projects)

## Detect short service regressions

```sh
python -m pulse_asgi.access_report --window-lines 1000 --max-failure-ppm 10000 --p95-ms 250 --strict < access.ndjson
```

Each non-overlapping block of 1,000 input lines emits one JSON summary, including a final partial block. The example allows up to 1% failures among valid requests. A violation in any block, an empty input, or a block without valid requests fails the command. Strict mode also fails on skipped lines. Windows follow input order, not elapsed time. Percentiles use millisecond upper bounds and overflow above ten seconds. Storage is one histogram and the current input line. Paths and request bodies are excluded.

### Strict and permissive windows

This input has two valid access events with one malformed line between them:

```sh
cat > sample.ndjson <<'EOF'
{"event": "access", "status": 200, "duration_ms": 12.5, "response_bytes": 512, "outcome": "complete"}
not json
{"event": "access", "status": 200, "duration_ms": 8.0, "response_bytes": 128, "outcome": "complete"}
EOF
python -m pulse_asgi.access_report --window-lines 2 --strict < sample.ndjson
```

Lines 1 and 2 form the first window. Line 3 forms a shorter second window:

```json
{"above_10s": 0, "disconnected": 0, "failures": 0, "first_line": 1, "last_line": 2, "p50_ms_upper": 13, "p95_ms_upper": 13, "p99_ms_upper": 13, "partial": false, "requests": 1, "response_bytes": 512, "skipped": 1, "statuses": {"200": 1}, "violations": ["malformed"]}
{"above_10s": 0, "disconnected": 0, "failures": 0, "first_line": 3, "last_line": 3, "p50_ms_upper": 8, "p95_ms_upper": 8, "p99_ms_upper": 8, "partial": true, "requests": 1, "response_bytes": 128, "skipped": 0, "statuses": {"200": 1}, "violations": []}
```

| Mode | First window | Second window | Exit status |
| --- | --- | --- | --- |
| With `--strict` | Fails with `malformed` | Passes | 1 |
| Without `--strict` | Passes, `skipped` is 1 | Passes | 0 |

The malformed line counts toward the window size in both modes. Without `--strict` the command still reports it in `skipped`, so check that field if you use the permissive mode.

## Require sustained readiness before routing traffic

Run `python -m pulse_asgi.readiness /run/pulse 1234 1235 --minimum 2 --wait 15 --stable-for 3 --json` with the actual worker IDs and private marker directory. A worker must have a ready marker at every poll for the requested interval. Rotating workers cannot satisfy the threshold by alternating. A missed observation resets that worker alone. The result separates currently ready PIDs from stable PIDs. Refresh the PID list after a restart. Polling cannot detect interruptions between samples. Omitting the stability interval keeps the immediate probe behavior.

## Bound active HTTP requests

```python
from pulse_asgi.admission import AdmissionLimit
from myservice import app as application

app = AdmissionLimit(application, active=32, waiting=8, timeout=0.2, retry_after=1)
```

Each worker admits up to 32 active HTTP calls and eight waiters. The example gives a waiter 200 ms to acquire a slot. Overflow and queue timeouts return an empty 503 with Retry-After in seconds. Active calls hold a slot through streaming and cleanup. Caller cancellation and application exceptions release it. WebSocket and lifespan scopes pass through. Use one instance per event loop. This complements the server connection limit. The running and queued counters are instantaneous, rejected counts all refusals, and expired counts only queue timeouts.

## Keep bulk requests from occupying every slot

~~~python
from pulse_asgi.admission import RouteAdmission
from myservice import app as application

limits = RouteAdmission(application, routes={
    "/bulk": {"active": 2, "waiting": 4, "timeout": 0.5},
    "/bulk/status": {"active": 4},
}, default={"active": 16})
app = limits.with_pressure("/internal/pools")
~~~

Each worker owns three independent pools in this example. The longest matching prefix wins on the decoded ASGI path, including the exact prefix or a slash followed by more segments. Matching is case-sensitive and ignores query strings. Requests to /bulk/status/42 use the four-slot pool. Both /bulkhead and /health use the default pool. Configure absolute prefixes without trailing slashes. Use the default pool for the root.

Active limits add up across pools and workers. This isolates admission queues only. All routes still share CPU, memory and the server connection limit. Lifespan and WebSocket scopes go directly to the original application. The optional pressure endpoint returns default and per-prefix counters outside the queues. Protect it from public traffic.

## Inspect pressure during overload

```python
from pulse_asgi.admission import AdmissionLimit
from myservice import app as application

limiter = AdmissionLimit(application, active=32, waiting=8)
app = limiter.with_pressure("/internal/pressure")
```

GET returns active and waiting counts, their limits, total rejections and the subset that timed out. HEAD returns headers only. Queries bypass this worker’s application queue but still require an available server connection. The endpoint has no built-in authentication. Restrict it to your monitoring network or wrap the entire app in access control. You can also call limiter.snapshot() without mounting a route. Counters reset on worker restart and represent only the responding worker.

## Tune mixed HTTP traffic

From a build of this checkout, try the following on a Linux worker with short timers and streaming endpoints.

```sh
pulse-asgi main:app --workers 1 --starts-per-turn 2 --precise-timers --coalesce-streams
```

- **Fair starts.** Limit new HTTP application calls per loop turn so in-flight streams can progress between bursts. This is a scheduling budget, not the maximum number of requests in flight. An overloaded queue can increase waiting time. Existing connection limits and request deadlines still apply.
- **Precise timers.** A worker-local monotonic Linux timerfd schedules positive relative waits up to one second. Debug mode, long waits and a saturated 65,536-entry timer heap use the normal loop. This mode can use more CPU and needs timerfd support.
- **Stream coalescing.** Blood combines small immutable HTTP/1.1 fragments into bounded chunks. The first fragment can wait for the shared two-millisecond flush timer. Completion, pressure or 32 fragments trigger a flush. Event-loop stalls can increase that wait. Keep this disabled when immediate first bytes matter. The unbuffered switch bypasses this batching.

All three controls are opt-in. Drop the flags to return to the previous defaults. In the mixed-traffic GitHub workflow, select the precise profile for these three settings, then choose full for the six-server comparison or paired for six alternating runs against Granian. See environment.json for the actual flags. Always compare the same runner, traffic mix, error count and concurrency.

## Drain HTTP pools during a rolling restart

From the worker’s own event loop, stop routing new traffic to the worker, then call the limiter from a control task outside the admitted requests.

~~~python
limiter.start_drain()
try:
    await asyncio.wait_for(limiter.wait_drained(), timeout=30)
except TimeoutError:
    print(limiter.snapshot())
~~~

AdmissionLimit and RouteAdmission close their pools to new HTTP calls immediately and permanently. The calls receive 503 and Retry-After. Already queued calls retain their original timeouts. Draining finishes when all admitted application calls, including streaming responses and their cleanup, have returned. Timing out the wait does not cancel that work. A pressure route mounted with with_pressure stays available. WebSockets and lifespan bypass the HTTP pools.

Call this once per worker before stopping the server. It does not close sockets or shut down the process. Never wait inside an admitted request, as it would wait for itself.

## Catch bursts across reporting boundaries

~~~sh
python -m pulse_asgi.access_report --window-lines 1000 --step-lines 100 --max-failure-ppm 10000 --p95-ms 250 --strict < access.ndjson
~~~

Run from the current checkout. After the first 1,000 lines, advance by 100 lines per report. A burst split between two fixed blocks can now fail the overlapping window. The command exits with status 1 if any window fails or there are no reports. A partial final window is emitted only when new lines arrived since the last full report. Do not add overlapping counts together.

In Python pass step to windows. The step defaults to the window size for disjoint reports. Overlap retains up to one million parsed observations. Raw paths, headers and bodies are excluded. Each line is parsed once. A reversible histogram tracks latency percentiles with millisecond upper bounds and a separate overflow count above ten seconds. Windows use input order, independent of elapsed wall time.

## Limit active HTTP calls per worker

~~~sh
python -m pulse_asgi main:app --workers 1 --limit 1024 --http-slots 16
~~~

Use the current checkout. If requests compete for a small database pool, start with one slot per connection and measure your application. A slot covers the entire HTTP handler including streaming and cleanup. Waiting requests keep their original deadlines and count against the existing hard limit. Expiry requests cancellation immediately. A slot is returned after cleanup, including when an application delays cancellation. Each worker has its own queue. WebSockets and lifespan do not acquire these slots.

Without this option the existing scheduling behavior remains in effect. The slot count must be positive and at most the hard limit. Long streams or unrelated endpoints can occupy slots that short requests need. Use separate route pools when those workloads require different budgets.

### Abandoned HTTP requests

With --http-slots enabled, a disconnected client waiting for its first slot leaves the queue immediately. Its request task is cancelled without waiting for application cleanup. Running handlers retain the disconnect grace period. This matters when the worker is near the hard connection limit and new clients need the capacity released by abandoned requests.
