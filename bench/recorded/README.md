# FastAPI earthquake catalog

[Run 52510787595](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52510787595) · [Environment and binaries](environment.json) · [48 measurement windows](samples.jsonl) · [App and reference](../catalog.py) · [Runner](../catalog_bench.py)

Pulse served more verified responses per second and had a lower p99 than both comparison servers at each concurrency in this run. The gains over the preceding Pulse build were smaller, between 1.4% and 2.6% in median throughput. Individual runs overlap. Repeat on your deployment hardware before attributing a small difference to the optimization.

Each cell shows median successful requests per second and the median of the four per-window p99 latencies in milliseconds. Higher throughput and lower latency are better.

| Clients | Pulse, PR #79 | Pulse, previous | Granian 2.8.10 | Uvicorn 0.58.0 |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 9,257 / 4.39 | 9,023 / 4.44 | 6,682 / 5.45 | 7,190 / 5.19 |
| 32 | 8,826 / 8.67 | 8,705 / 8.91 | 6,914 / 18.74 | 6,959 / 12.20 |
| 64 | 8,759 / 17.44 | 8,615 / 18.77 | 6,783 / 28.32 | 7,140 / 34.32 |

Across the four builds, 1,145,949 measured responses matched the expected status and body. There were zero errors. Each client cycles through two indexed reads, one POST with a grouped report and one streamed export. All servers use the same FastAPI 0.168.5 app, 512 recorded USGS observations and in-memory SQLite database.

The runner used Linux x86-64, Intel Xeon 6975P-C, Python 3.12.16 and uvloop 0.24.0 for the load generator. HTTP/1.1 over loopback, one server worker on one logical CPU, separate client affinity, four balanced launch orders, 0.6 seconds of warmup and 3 seconds measured per window. Both Pulse builds used default scheduling. This is a short application benchmark. It excludes remote databases, TLS, disk I/O, process startup and cross-host networking.

PR #79 avoids redundant scans of request paths and directly frames a validated pair of immutable JSON headers. It retains length enforcement and the general response path for other headers. The comparison build is commit 23a74a2. The candidate is the source from [PR #79](https://github.com/Bloodstride-Labs/pulse-asgi/pull/79). For a fresh run, select [Recorded catalog comparison](https://github.com/Bloodstride-Labs/pulse-asgi/actions/workflows/catalog.yml). The candidate follows the selected branch, so keep the artifact with the commit you measured.
