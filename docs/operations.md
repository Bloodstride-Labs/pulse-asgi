# Operations and upgrades

## Starlette hello-world

This two-terminal example mirrors the README's FastAPI walkthrough, using Starlette instead. First install Starlette:

```bash
python -m pip install starlette
```

Then save the following as `main.py`:

```python
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route


async def hello(request):
    return JSONResponse({"hello": request.path_params["name"]})


app = Starlette(routes=[Route("/hello/{name}", hello)])
```

In the first terminal, start the server on loopback:

```bash
pulse-asgi main:app --host 127.0.0.1 --port 8000
```

In a second terminal, request the named route:

```bash
curl --fail http://127.0.0.1:8000/hello/world
```

Expected output:

```json
{"hello":"world"}
```

Stop the server with Ctrl+C in the first terminal when you are done.

## Process model

Run one foreground process under a service manager with a non-root user, read-only application files, a dedicated virtual environment and a private working directory. Multiple workers bind the same TCP address with Linux SO_REUSEPORT. Each process imports its own app and runs its own lifespan. Size connection limits and database pools per process. No cross-worker state is shared.

Send SIGTERM or SIGINT for shutdown. Each worker closes its listener, closes idle connections and WebSockets, waits for active request tasks, cancels outstanding work and requests lifespan shutdown. A child that exits unexpectedly is replaced up to the restart budget. The parent enforces a deadline when exiting. Configure an external hard stop beyond the grace and lifespan limits for blocked Python code. There is no live reload or rolling restart controller.

For example, a service manager can run the following unit after you supply the app, account and paths.

```ini
[Service]
User=pulse
WorkingDirectory=/srv/myapp
ExecStart=/srv/myapp/.venv/bin/pulse-asgi main:app --workers 2 --limit 128 --log-level info
Restart=on-failure
RestartSec=3
KillMode=mixed
TimeoutStopSec=90
NoNewPrivileges=true
PrivateTmp=true
LimitNOFILE=4096
```

## Budgeting connections across workers

Connection limits and app resources such as database pools are per process. Each worker imports its own app and no cross-worker state is shared, so every budget multiplies by the worker count.

With the unit above (`--workers 2 --limit 128`), each worker accepts up to 128 connections and active tasks, so the nominal total is 2 × 128 = 256. If the app also opens a pool of ten database connections in each worker, the database sees up to 2 × 10 = 20 connections from this service.

| Budget | Per worker | Workers | Nominal total |
|---|---:|---:|---:|
| Pulse connections (--limit) | 128 | 2 | 256 |
| Database pool (app setting) | 10 | 2 | 20 |

The two budgets are independent. `--limit` caps connections and active tasks per worker (503 when full) but says nothing about how many of those tasks can use the database at once. With 128 admitted tasks and a pool of ten, at most ten tasks per worker hold a database connection at a time and the rest wait on the pool, so size the pool for the database's own connection budget divided by the worker count, not for `--limit`.

Nominal totals are not a distribution guarantee. Workers share the address through SO_REUSEPORT and the kernel decides which worker receives each connection, so load can be uneven. One worker can reach its 128 limit and return 503s while the other still has room, and a busy worker can exhaust its own pool of ten while the other worker's pool sits idle. There is no shared pool or cross-worker borrowing.

From the Defaults table below, `--workers` defaults to 1 and `--limit` defaults to 512 connections per worker, so raising workers without lowering `--limit` or per-worker pools multiplies both budgets. For example, four workers at the default limit admit a nominal 2048 connections.

In the example above, the database must allow at least 20 connections for this service alone, and a load test that opens 200 connections may still see 503s if more than 128 of them land on one worker.

## Per-worker readiness and drain

Use an existing local directory owned by the service user with mode 0700. Give each service a separate directory on a filesystem with local flock semantics. From a current Linux build:

~~~sh
mkdir -m 700 ./pulse-ready
pulse-asgi main:app --ready-dir ./pulse-ready --grace 20
~~~

In another terminal run `python -m pulse_asgi.readiness ./pulse-ready WORKER_PID` with the actual numeric PID. Exit zero means that worker is ready. Use the worker PID, not the supervisor PID. A multi-worker service can require all expected workers or a minimum count. Probe only PIDs belonging to the current service. No HTTP path or extra network port is exposed.

After lifespan startup and binding the listener, each worker holds an exclusive lock on its own PID marker. SIGTERM and SIGINT release it before the listener closes. New connections may be refused or rejected during the transition. Existing streams get up to the grace period, then outstanding tasks are cancelled. The supervisor still enforces its outer deadline. This is a readiness check, not a liveness check for a stalled event loop.

Never use file existence alone. A hard kill can leave an unlocked marker, which the probe treats as not ready. A private directory is required. The optional flag is disabled by default. The configuration-only command does not create or lock files.

### Probe a worker pool during a rollout

Supply only current worker PIDs from the process manager. For example, require two of three workers within ten seconds:

~~~sh
python -m pulse_asgi.readiness ./pulse-ready 1201 1202 1203 --minimum 2 --wait 10 --json
~~~

By default all supplied workers must be ready. The command checks once unless a positive wait is set. Exit status 0 means ready, 1 means below the requested minimum and 2 means invalid arguments. The JSON report lists ready and unready PIDs. Empty or duplicated PID lists are rejected. Polling uses a monotonic deadline, up to 3600 seconds. A single PID still works without any options.

A probe samples each lock in turn. It does not promise simultaneous readiness or detect stalled event loops. Refresh the PID list after worker replacement. Set the threshold to reflect the service capacity you actually need.

## TLS and WebSockets

Terminate HTTPS at a reverse proxy on the same host. Bind the worker to loopback. A minimal Caddy configuration for a domain you control is

```caddyfile
api.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Point DNS at the proxy and configure the required ports and certificate storage. Caddy documents [automatic HTTPS](https://caddyserver.com/docs/automatic-https) and [WebSocket upgrades](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy). Apply edge request-size and time limits appropriate to the application. Verify HTTPS and WSS through the public hostname before routing traffic. This example has not been tested with a live certificate.

Pulse exposes the immediate peer and the local HTTP or WS scheme. It does not interpret forwarded headers. For public URL generation, use application middleware configured for known proxy addresses only. Never trust arbitrary client-supplied forwarding headers. Run any public-facing canary behind independent rate and memory controls.

## HTTP send buffering in 0.1.0a5

Small intermediate chunks in HTTP/1.1 chunked responses can be combined in the server’s send buffer. The first block goes directly to the transport. The worker schedules a flush after 2 ms and never extends that deadline on later sends. Actual client delivery can be later when the loop is busy. Each connection owns its own bytes. The worker shares only the flush callback. Final blocks, direct writes and pressure drain queued bytes early.

Only immutable byte blocks of 4 KiB or less can be queued. The buffer drains at 12 KiB of framed data or 32 chunks, with at most one extra frame above the byte threshold. Flow control and write timeouts still apply at the transport. For server-sent events or other interactive apps that depend on intermediate arrival times, measure the tradeoff and use `--unbuffered` to request direct writes. WebSocket frames and fixed-length responses do not use this buffer.

## Scheduling in 0.1.0a4

When an HTTP response has more body events pending, the worker queues new requests normally so existing stream continuations can progress. The last stream finishing, failing or being cancelled restores eligibility for immediate starts. This applies across the worker, including when a long-lived stream is idle. Measure mixed traffic before rollout if your application uses long-lived streams.

### Immediate starts introduced in alpha 3

Eligible HTTP applications start immediately in a separate task. Code before the first suspension can delay other work on the same worker. Keep synchronous blocking calls out of the event loop. Pulse respects custom task factories and processes pipelined requests in order. Reused connections recheck idle and request deadlines on wakeup so an older timeout cannot cancel the next request.

## HTTP behavior since 0.1.0a2

Alpha 2 uses uvloop workers and httptools request parsing. An application’s response start is validated and held until its first body event. A failure before that first write can produce a 500 response. If bytes are already on the wire, the worker closes the connection on failure. The server ignores application-supplied Transfer-Encoding, verifies declared content lengths and frames HTTP/1.1 streaming bodies itself. HTTP/1.0 connections close after the response.

Requests sharing a connection run in order. Input pauses when pipelined requests are queued. If a single parser feed would queue more than 16 additional requests, Pulse rejects the overflow and closes the connection. The body limit is per request. Set an independent total memory budget for the worker. The receive path holds the first chunk directly and allocates an asyncio queue when it needs to wait or buffer additional events.

## Defaults

| Option | Default | Effect |
|---|---:|---|
| --workers | 1 | OS processes |
| --max-restarts | 5 | Lifetime replacement budget per supervisor |
| --backlog | 2048 | Listen queue hint |
| --limit | 512 | Connections and active tasks per worker, 503 when full |
| --keep-alive | 5 | Idle seconds between requests |
| --read-timeout | 15 | Header deadline and idle body interval in seconds |
| --request-timeout | 60 | Total task budget in seconds, including streaming, until WebSocket acceptance |
| --write-timeout | 15 | Seconds blocked at the transport watermark |
| --ws-timeout | 120 | Inbound WebSocket idle seconds |
| --lifespan-timeout | 30 | Seconds per lifespan wait |
| --grace | 20 | Drain seconds before cancellation |
| --max-body | 16777216 | Maximum inbound HTTP payload bytes |
| --max-message | 1048576 | Maximum assembled inbound WebSocket message bytes |

The HTTP header budget is 16 KiB and up to 128 fields after parsing. Input pauses at 16 queued events and resumes below eight. Write watermarks are 64/16 KiB. Individual writes can exceed the high watermark. Stream large responses in bounded chunks. Keep long-lived streams within the configured request budget. Disconnects notify the app and cancel unfinished work after a short grace. Cancellation is cooperative.

### JSON access records

Use `--access-log-json` for one JSON line on stderr when each dispatched application task ends. This option is mutually exclusive with the existing text access log. Other server diagnostics may still use plain text. Filter for the access event when ingesting the stream.

~~~sh
pulse-asgi main:app --workers 2 --access-log-json
~~~

The worker PID identifies the process. Duration uses the event loop's monotonic clock from application dispatch to task completion. HTTP response bytes count body bytes accepted by the server, excluding headers, chunk framing and HEAD payloads. This does not measure delivery to the client. WebSocket records have a null byte count. A missing status means no response was committed before disconnect.

Outcomes are complete, error, rejected or disconnect. A failure after a response begins keeps the committed status. Parser failures and admission rejections before dispatch do not produce application access records. JSON records omit URLs, headers, client addresses, bodies and exception text. Application logs have their own privacy policy.

### Text access records

Use `--access-log` to include method, path and status. Keep the default off if paths contain personal data. Capture stderr and supervise exit status. Alert on unexpected worker exits, rejected requests, timeout growth, rising RSS and open descriptors. Probe a lightweight application endpoint on each rollout.

## Upgrade and rollback

Keep the prior wheel, checksums and pinned app environment. Stage a new virtual environment, verify the downloaded artifact against SHA256SUMS, install with `python -m pip install --upgrade ./pulse_asgi-*.whl` and run `python -m pip check`. Test lifespan and a request on a separate loopback port. Switch the proxy upstream only after readiness succeeds. Drain the previous worker with SIGTERM. To roll back, switch back to the previous tested environment, restore its upstream and stop the failed candidate. This first alpha has no predecessor or migration guarantees.
