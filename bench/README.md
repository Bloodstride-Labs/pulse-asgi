# Loopback measurements

[Alpha 3, Uvicorn and Granian at 64 clients](joint64/RESULTS.md) compares the shared-flush implementation released in alpha 5 with the earlier experiments in [PR #12](https://github.com/Bloodstride-Labs/pulse-asgi/pull/12). See the [methods and exclusions](joint64/README.md) before comparing hosts or trials.

[FastAPI mixed traffic at 64 clients](mixed64/RESULTS.md) compares the alpha 4 implementation in [PR #8](https://github.com/Bloodstride-Labs/pulse-asgi/pull/8) with both published controls, Uvicorn, Granian and Hypercorn. The [methods](mixed64/README.md) describe why the two hosts are reported separately.

[Delayed I/O and FastAPI mixed traffic](scheduling/RESULTS.md) compares the alpha 3 implementation in [PR #5](https://github.com/Bloodstride-Labs/pulse-asgi/pull/5) with the released alpha 2 wheel and the three external servers. See [the study design](scheduling/README.md) for separate machine results, repeated rounds and the strict comparison rule.

The [alpha 2 study](optimization/RESULTS.md) compares the optimized server with the published alpha 1 wheel, Uvicorn, Granian and Hypercorn. See [the procedure](optimization/README.md) for measured revisions and limitations. The rest of this page describes the earlier baseline.

[All results and losses](results/README.md) · [Machine, commands, dependency versions and source hashes](results/environment.json) · [All points](results/points.jsonl)

The measured source is commit `4ffdb1c199d5d0d15af12b833c364159ef00453b`. The release later changed shutdown, idle handling, version validation and bridge error checks. It builds for a generic CPU. Do not attribute these exact measurements to a different binary.

A [second comparison with the packaged server](matched/README.md) adjusted concurrency to target 20 ms p99. See the [validation record](verification.md) for CI and soak evidence.

## Reproduce

In a fresh clone check out the measured commit and use CPython 3.12.16 on Linux x86-64. Use the pinned compiler from the release maintenance guide and Clang 19. In a virtual environment install the pinned benchmark requirements. The recorded build used Blood’s default host CPU and GCC 12 with the following commands.

```sh
python -m pip install -r bench/requirements.txt
mkdir -p .work
(cd native && blood build pulse --release --emit staticlib --emit-header ../.work/api.h -o ../.work/libpulse.a)
gcc -Wall -O2 -shared -fPIC $(python3-config --includes) bridge.c .work/libpulse.a -o pulse_asgi/_native.so -lpthread -ldl -lm
python -m bench.run --out .work/replay
```

Use `python bench/report.py .work/replay` from alpha 2 to check the gzip files and regenerate the historical table. The benchmark refuses to overwrite an existing output directory. The report uses measured points and does no interpolation. The current website data comes from `python -m bench.joint64_report`.

## Experimental design

- Same handlers on FastAPI and Starlette. Fixed JSON, 65,536-byte upload, eight 1 KiB streamed chunks, 10 ms asynchronous sleep and a rotating per-client mix of all four. Each body is checked byte for byte.
- One worker per server. CPU affinity confines the server process tree to logical CPU 0. The client can use CPUs 1–3. All servers share the same WSL2 container limits and loopback network. No access log. Warning level. Persistent connections enabled on every server. Five-second idle timeouts where exposed. Granian uses its HTTP/1 keep-alive switch. Active connections continuously issue requests.
- Released Uvicorn with standard extras and automatic protocol selection, Granian with ASGI and HTTP/1, Hypercorn with asyncio and Pulse. Each app/server pair starts once in a seeded shuffled order. Startup covers process creation through the first verified JSON body with 10 ms readiness retries. A 750 ms mixed warmup follows.
- Five closed-loop loads of 1, 4, 16, 32 and 64 clients, two seconds each plus drain. The fastest zero-error point meeting the **same 30 ms p99 ceiling** wins for each server and case. This compares a common latency budget. Actual nearest-rank percentiles differ. There is no claim of identical observed p99 or a measured saturation limit.
- Per-request CSVs store relative start microseconds, case, duration microseconds and status. Zero indicates transport failure and negative indicates a body mismatch. Throughput divides valid responses by elapsed wall time. CPU is process-tree user plus system seconds divided by wall seconds, expressed as percent of one logical CPU. RSS is the maximum sampled process-tree sum, sampled about every 100 ms. Shared pages can be counted twice.

## Interpretation

Pulse lost to the fastest qualifying alternative in every workload. Its largest deficit was Starlette mixed traffic. Some points exceed the target by a wide margin. A shared laptop, WSL2 scheduling, other host activity, compilation and test work on the same machine, short windows, a Python load generator and one run per point all add variance. These runs are directional. Repeat on an idle dedicated host with longer windows, multiple randomized repetitions and an independent open-loop client before capacity planning. No HTTP/2, TLS, WebSocket or multi-worker throughput is inferred.

## Catalog service

The catalog workflow uses [512 recorded USGS earthquake observations](https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.csv) from the December 28 weekly snapshot. catalog.csv contains ordinal IDs, sorted network codes mapped to integers, magnitude in hundredths and the reported station count. The public feed changes. The checked-in projection keeps inputs identical across runs.

The same FastAPI app runs with one HTTP/1.1 worker per server and an in-memory SQLite database. Request lanes cycle through two indexed event reads, a POST summarizing 32 IDs by network, and a 32-row streamed CSV export. The client verifies status and bytes against a separate Python reference and aborts on errors. Each server uses the same logical CPU. The client runs on a different CPU, avoiding siblings when available.

Run the Catalog comparison workflow to rebuild both Pulse wheels alongside Granian and Uvicorn. The harness alternates launch order over four rounds. At each concurrency it warms up for 0.6 seconds and samples for 3 seconds. Report the median valid requests per second and median of the per-run p99 latencies separately. Results are for loopback with a memory-resident database. They exclude external network and disk latency.

## Authenticated PostgreSQL service

The [PostgreSQL workflow](../.github/workflows/postgres.yml) starts a fresh private cluster over a local Unix socket and creates an indexed table from the recorded catalog. Use only a disposable database. Each app has a fixed 16-connection asyncpg pool. All four request types from the catalog mix perform a real database operation. HTTP middleware verifies a signed bearer token, issuer, audience, expiry and read scope on every request. Preflight checks require a 401 for a missing token and a 403 for a valid token with the wrong scope.

Use 128, 256 and 512 closed-loop HTTP/1.1 clients with a dedicated logical CPU for the server, one application worker, a one-second warmup and four measured seconds per window. Both Pulse builds allow 1,024 connections. The driver checks response bytes and reports throughput, p50, p95, p99 and errors. Failed requests invalidate the comparison. No key, token or individual request is saved in the benchmark artifact. Each run has a new signing key. The local database shares the runner and remains warm. This test excludes remote database latency, TLS and external identity providers.

## HTTP slot comparison

The PostgreSQL workflow now compares a 32-slot candidate with commit 74b9e7c using 48 slots. The published direct handoff study used commit bb12b02 with 16 slots as its control. Use the sweep for screening only. It runs two short rounds in opposite orders. Use comparison with an explicit slot count for four balanced rounds, four measured seconds per level and one second of warmup. Every run uses the same 16-connection PostgreSQL pool, signed-token checks and response oracles. The older published comparison used an unrestricted build as its control.
