# PostgreSQL with 32 or 48 HTTP slots

The 32-slot profile lowered p99 at every tested client count relative to the prior 48-slot profile. Median latency increased. The 32-slot candidate beat Granian and Uvicorn on median latency, p99 and throughput in these six comparisons. The small differences in throughput between Pulse builds deserve additional runs before drawing conclusions.

The [new worker](https://github.com/Bloodstride-Labs/pulse-asgi/pull/86) immediately unlinks clients that disconnect while waiting for a handler and caches queue operations. The control uses commit 74b9e7c with 48 HTTP slots. Code and configuration change together, so the benchmark measures those two profiles as a whole. The workload keeps clients connected. The separate disconnect regression test exercises the capacity fix.

The same FastAPI application verifies JWTs and queries PostgreSQL 16 through 16 asyncpg connections. One worker serves indexed lookups, grouped reports and streamed CSV exports. HTTP clients use loopback. Each runner uses one logical CPU for the server and separate load generation. The warm local database shares the machine. Run the [workflow](https://github.com/Bloodstride-Labs/pulse-asgi/actions/workflows/postgres.yml) in comparison mode with 32 slots.

One second of warmup precedes each four-second measurement window. The tables report median throughput and the median of each window's latency percentile over four balanced rounds. Compare builds within the same runner. All times are milliseconds.

## AMD EPYC 9V74

[Run 52660326236](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52660326236) · [Samples](52660326236/samples.jsonl) · [Commands and versions](52660326236/environment.json)

496,101 successful responses, zero errors.

| Clients | Server | Requests/s | p50 | p95 | p99 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 128 | Pulse · 32 slots | 2,667 | 46.76 | 53.85 | 65.00 |
| 128 | Granian | 2,415 | 48.32 | 135.98 | 211.54 |
| 128 | Uvicorn | 2,588 | 47.50 | 91.29 | 131.88 |
| 128 | Pulse · 48 slots | 2,656 | 41.92 | 81.69 | 118.90 |
| 256 | Pulse · 32 slots | 2,623 | 96.04 | 108.15 | 117.17 |
| 256 | Granian | 2,373 | 101.81 | 307.35 | 486.65 |
| 256 | Uvicorn | 2,511 | 98.87 | 200.37 | 284.92 |
| 256 | Pulse · 48 slots | 2,616 | 91.34 | 132.27 | 167.33 |
| 512 | Pulse · 32 slots | 2,626 | 192.11 | 212.30 | 217.48 |
| 512 | Granian | 2,296 | 211.60 | 653.12 | 1055.93 |
| 512 | Uvicorn | 2,442 | 203.31 | 422.67 | 615.88 |
| 512 | Pulse · 48 slots | 2,597 | 189.80 | 230.44 | 268.07 |

## AMD EPYC 9V45

[Run 52660587209](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52660587209) · [Samples](52660587209/samples.jsonl) · [Commands and versions](52660587209/environment.json)

704,456 successful responses, zero errors.

| Clients | Server | Requests/s | p50 | p95 | p99 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 128 | Pulse · 32 slots | 3,941 | 31.33 | 37.79 | 50.91 |
| 128 | Granian | 3,574 | 33.53 | 83.28 | 121.92 |
| 128 | Uvicorn | 3,622 | 33.52 | 62.03 | 86.82 |
| 128 | Pulse · 48 slots | 3,929 | 28.27 | 56.95 | 82.30 |
| 256 | Pulse · 32 slots | 3,841 | 65.34 | 78.03 | 85.29 |
| 256 | Granian | 3,377 | 71.09 | 203.95 | 296.57 |
| 256 | Uvicorn | 3,427 | 71.52 | 134.47 | 166.79 |
| 256 | Pulse · 48 slots | 3,836 | 62.45 | 89.92 | 115.29 |
| 512 | Pulse · 32 slots | 3,759 | 133.64 | 157.62 | 171.20 |
| 512 | Granian | 3,278 | 146.09 | 447.24 | 617.89 |
| 512 | Uvicorn | 3,264 | 149.98 | 302.56 | 421.69 |
| 512 | Pulse · 48 slots | 3,734 | 131.24 | 164.31 | 186.59 |

## Choosing a profile

For this mix, use 32 slots when p99 is the priority. The 48-slot control still returned the median request sooner. The option is per worker and opt-in. Tune against your own database capacity and traffic mix. The published alpha wheel predates HTTP slots.

~~~sh
python -m pulse_asgi main:app --workers 1 --limit 1024 --http-slots 32
~~~

[Earlier 16 and 48 slot study](../handoff/README.md) · [Benchmark driver](../pg_bench.py)
