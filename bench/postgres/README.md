# Authenticated PostgreSQL benchmark

[Service](../pg_service.py) · [Driver](../pg_bench.py) · [Workflow](../../.github/workflows/postgres.yml)

At 512 clients, setting 16 HTTP slots reduced Pulse's p99 latency by over 87% relative to the original Pulse build on both runners. Median throughput also increased slightly at 512 clients. At 128 clients, the queue reduced Pulse throughput by 1–4% relative to the original build. This option is off by default.

The queued build led Granian and Uvicorn on throughput, p95 and p99 at all three client counts on both hosts. Median latency was mixed. Granian had lower p50 on the AMD runner, and at 128 clients on Intel. Compare within each host. The machines differed substantially in overall throughput.

## How to read these results

Throughput is successful requests per second. Each latency is in milliseconds. Each number is the median across four windows, including the median of the per-window percentiles. The two hosts are reported separately. The results cover only this app, worker count, local database, authentication policy and closed-loop load mix.

## AMD EPYC 7763

[Run 52521929565](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52521929565) · [Raw windows](52521929565/samples.jsonl) · [Environment and commands](52521929565/environment.json)

341,447 verified responses across 48 measured windows, zero errors.

| Clients | Server | Requests/s | p50 | p95 | p99 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 128 | Pulse, 16 slots | 1,852 | 68.40 | 72.88 | 88.51 |
| 128 | Pulse, previous | 1,930 | 40.14 | 215.76 | 355.23 |
| 128 | Granian | 1,647 | 61.58 | 238.65 | 360.83 |
| 128 | Uvicorn | 1,647 | 74.46 | 145.05 | 211.83 |
| 256 | Pulse, 16 slots | 1,835 | 138.21 | 148.14 | 158.35 |
| 256 | Pulse, previous | 1,879 | 17.20 | 620.87 | 1099.58 |
| 256 | Granian | 1,619 | 117.65 | 550.60 | 840.72 |
| 256 | Uvicorn | 1,639 | 151.73 | 313.53 | 449.59 |
| 512 | Pulse, 16 slots | 1,832 | 277.90 | 291.22 | 294.58 |
| 512 | Pulse, previous | 1,817 | 19.22 | 1351.56 | 2375.76 |
| 512 | Granian | 1,595 | 261.71 | 1123.47 | 1699.50 |
| 512 | Uvicorn | 1,654 | 300.09 | 633.88 | 922.78 |

## Intel Xeon 6975P-C

[Run 52522883330](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52522883330) · [Raw windows](52522883330/samples.jsonl) · [Environment and commands](52522883330/environment.json)

559,824 verified responses across 48 measured windows, zero errors.

| Clients | Server | Requests/s | p50 | p95 | p99 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 128 | Pulse, 16 slots | 3,046 | 41.54 | 44.15 | 58.53 |
| 128 | Pulse, previous | 3,085 | 24.46 | 134.37 | 218.92 |
| 128 | Granian | 2,849 | 41.43 | 110.10 | 167.94 |
| 128 | Uvicorn | 2,825 | 43.48 | 78.03 | 108.24 |
| 256 | Pulse, 16 slots | 3,004 | 84.48 | 88.36 | 100.87 |
| 256 | Pulse, previous | 2,998 | 10.66 | 406.07 | 753.59 |
| 256 | Granian | 2,741 | 87.99 | 264.44 | 412.73 |
| 256 | Uvicorn | 2,736 | 91.08 | 177.30 | 256.86 |
| 512 | Pulse, 16 slots | 2,959 | 171.80 | 183.46 | 191.59 |
| 512 | Pulse, previous | 2,904 | 11.55 | 858.47 | 1512.91 |
| 512 | Granian | 2,669 | 183.18 | 562.92 | 910.43 |
| 512 | Uvicorn | 2,648 | 188.96 | 390.55 | 565.42 |

## Service and settings

Both runs used the corrected implementation of [PR #82](https://github.com/Bloodstride-Labs/pulse-asgi/pull/82). The harness builds the prior Pulse commit 73b760e and the candidate in separate directories on the same runner. The two Pulse commands use a 1,024-connection ceiling. The candidate adds the following setting.

~~~sh
python -m pulse_asgi bench.pg_service:app --workers 1 --limit 1024 --http-slots 16
~~~

The benchmark app requires the disposable environment created by the workflow. It uses PostgreSQL 16, a 16-connection asyncpg 0.31.0 pool, PyJWT 2.15.1, FastAPI 0.168.5, Granian 2.8.10 and Uvicorn 0.58.0. Every server runs the same application on one logical CPU with a separate client CPU set. PostgreSQL runs on the same machine. Traffic uses HTTP/1.1 keep-alive over loopback and PostgreSQL uses a private Unix socket.

- The table holds 512 recorded USGS observations with integer primary keys. Each client cycles through two indexed lookups, a POST that validates and groups 32 IDs, and a streamed 32-row CSV export. It is a warm, read-only workload.
- The middleware verifies an HS256 bearer token, issuer, audience, expiry, subject presence and read scope for every HTTP request. Preflight requires 401 for a missing token, 403 for a valid token with insufficient scope and a matching 200 response for a permitted token. Token issuance is outside the timer.
- Each launch rotates the order of concurrency levels. The driver warms up for one second and sends requests for four seconds per level. It awaits outstanding requests before ending the window and counts that time. All 901,271 measured responses across both runs matched independent expected bytes and status. Preflight and warmup traffic are excluded.
- A worker-local queue limits concurrent application calls without reducing the number of clients. Queued time counts against the request timeout. On expiry, Pulse requests cancellation and releases a slot after cleanup. The lower tail latency comes with a longer median wait versus unrestricted Pulse in this test. For a service with long streams, independent resources or a different database pool size, measure multiple slot counts.

These short runs do not measure TLS termination, external token services, large disk-backed datasets, write contention, multi-worker scaling or sustained production load. No production database or credentials were used.
