# Direct HTTP slot handoff under PostgreSQL load

[Implementation](https://github.com/Bloodstride-Labs/pulse-asgi/pull/84) · [Service](../pg_service.py) · [Harness](../pg_bench.py) · [Workflow](../../.github/workflows/postgres.yml)

The worker assigns a released slot to its oldest live waiter. When capacity is available it starts the handler immediately. Cancellation, disconnects and request deadlines remain part of the tracked request task. This policy is opt-in. Rebuild from source to use it.

~~~sh
python -m pulse_asgi main:app --workers 1 --limit 1024 --http-slots 48
~~~

A [two-round screening run](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52533380594) tried 8, 16, 24, 32, 48, 64 and 96 slots. We chose 48 before the two four-round comparisons. It was the smallest tested setting to beat Granian on median latency at all three loads in the sweep. Higher counts traded more tail latency for lower medians. [Sweep samples](52533380594/samples.jsonl) and [configuration](52533380594/environment.json) are separate from the results below.

## Interpretation

The candidate led Granian and Uvicorn in median latency, p99 and successful requests per second across both runners. Compared with the previous 16-slot build, the candidate lowered median wait time but **increased p99 at every load**. Throughput was slightly lower than the previous build on Intel. Keep the smaller budget when tail latency matters more. The comparison changes both scheduling code and slot count. It cannot isolate the scheduler's effect.

The table reports medians of four independent server launches on the same host. Latency columns are medians of each launch's percentile, in milliseconds. Client counts are concurrent closed-loop HTTP/1.1 connections. Results on different hosts should be read separately.

## AMD EPYC 9V45

[Run 52534268878](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52534268878) · [Raw samples](52534268878/samples.jsonl) · [Environment and commands](52534268878/environment.json)

611,511 verified responses, zero errors.

| Clients | Server | Requests/s | p50 | p95 | p99 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 128 | Pulse · 48 slots | 3,444 | 32.10 | 64.72 | 94.33 |
| 128 | Granian | 3,003 | 39.14 | 102.37 | 155.62 |
| 128 | Uvicorn | 3,078 | 39.26 | 73.31 | 103.60 |
| 128 | Pulse · 16 slots | 3,434 | 36.60 | 39.24 | 55.03 |
| 256 | Pulse · 48 slots | 3,421 | 69.08 | 102.96 | 130.31 |
| 256 | Granian | 2,890 | 82.20 | 247.48 | 374.82 |
| 256 | Uvicorn | 2,924 | 83.21 | 160.75 | 226.50 |
| 256 | Pulse · 16 slots | 3,326 | 75.70 | 81.57 | 108.31 |
| 512 | Pulse · 48 slots | 3,297 | 147.44 | 191.43 | 219.18 |
| 512 | Granian | 2,713 | 171.71 | 543.18 | 818.15 |
| 512 | Uvicorn | 2,783 | 171.79 | 342.72 | 458.13 |
| 512 | Pulse · 16 slots | 3,279 | 153.89 | 176.90 | 185.31 |

## Intel Xeon 6975P-C

[Run 52534275969](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52534275969) · [Raw samples](52534275969/samples.jsonl) · [Environment and commands](52534275969/environment.json)

546,988 verified responses, zero errors.

| Clients | Server | Requests/s | p50 | p95 | p99 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 128 | Pulse · 48 slots | 2,999 | 37.02 | 71.98 | 105.21 |
| 128 | Granian | 2,755 | 42.74 | 116.41 | 175.76 |
| 128 | Uvicorn | 2,733 | 44.77 | 83.98 | 119.56 |
| 128 | Pulse · 16 slots | 3,036 | 41.67 | 44.42 | 58.83 |
| 256 | Pulse · 48 slots | 2,932 | 81.39 | 117.28 | 153.18 |
| 256 | Granian | 2,676 | 90.43 | 272.32 | 427.81 |
| 256 | Uvicorn | 2,668 | 93.47 | 181.63 | 259.84 |
| 256 | Pulse · 16 slots | 2,971 | 85.41 | 88.99 | 102.78 |
| 512 | Pulse · 48 slots | 2,890 | 170.62 | 208.74 | 242.44 |
| 512 | Granian | 2,572 | 189.99 | 582.07 | 936.76 |
| 512 | Uvicorn | 2,537 | 196.35 | 409.34 | 592.63 |
| 512 | Pulse · 16 slots | 2,921 | 173.80 | 186.17 | 194.94 |

## Reproduce

Use the comparison profile and 48 slots in the workflow. Each trial builds the candidate and commit bb12b02 in separate directories. Both use one worker, one logical CPU for the server, the same client affinity, and a hard connection limit of 1,024. The control uses 16 slots. Granian 2.8.10 and Uvicorn 0.58.0 run the same app with one worker each.

The application uses a local PostgreSQL 16 cluster and 16 asyncpg connections. All servers verify signed JWTs for every request. Preflight checks require 401 and 403 for missing authorization and insufficient scope. Clients alternate two indexed reads, a grouped POST and a streamed CSV export from 512 recorded observations. Every response is validated against a separate Python reference.

Warm up for one second at each load, then collect four seconds of requests plus drain time. Rotate the client counts and balance server launch order. The two hosted runs contain 96 measured windows and 1,158,499 verified responses. Disk-bound databases, network links between services, TLS, external identity providers and multiple workers can change these results.
