# Blood HTTP optimization study

[Comparison tables](RESULTS.md) · [Combined CSV](points.csv) · [Verifier](../verify_optimization.py)

These measurements use real FastAPI and Starlette applications. The release and the candidate both execute the same Python handlers, including body consumption, eight asynchronous stream yields and a 10 ms sleep in the delayed route. The candidate does not cache application responses or dispatch on request paths.

## Reading the results

The fixed sweep and the latency-targeted trials answer different questions. One finds the highest sampled throughput within a ceiling. The other selects by closeness to 20 ms, even when a different load was faster. The report also compares every fixed client count directly. For that supplementary analysis Pulse must be faster at no higher measured p99 than both Uvicorn and Granian at the same client count. None of these rules substitutes estimated rates for observations.

## What changed

Alpha 1 used h11 to parse requests and generate response events and asyncio's built-in event loop. The [JSON profile](before/json.csv) recorded 5,901 socket sends for 2,949 measured requests plus readiness. h11 processed 14,750 events and normalized 5,900 sets of headers in that run. Extension dispatch accounted for 566 ms of self time, including C operations the Python profiler cannot resolve. [Other workloads](before/runs.jsonl) also spent substantial time in dispatch.

The [pilot](https://github.com/Bloodstride-Labs/pulse-asgi/commit/175d14fd396690b1ebf8b476870e415a0acab979) uses the maintained httptools request parser and uvloop. Parser callbacks enter Blood. Blood owns ASGI state, limits, ordering, response validation, chunk lengths and connection reuse. It coalesces body fragments from a transport read, delays queue allocation until necessary, and combines headers and the first body block for small responses. The CPython bridge caches only literal keys supplied by the compiled program. It exposes a generic read-only byte visitor to Blood. WebSockets still use wsproto.

The [measured candidate](https://github.com/Bloodstride-Labs/pulse-asgi/commit/f67ed3564c64eca0bc88e2575d382ac8bd0e38b6) adds a direct list append primitive, avoids temporary tuple allocations for empty coroutine returns, avoids initialization of unused callback slots and tightens parser lifecycle and partial-input handling. These changes were measured together. The data cannot isolate the contribution of an individual change, the parser, the event loop or the language.

## Runs

| Folder | Measurement |
|---|---|
| [before](before/) | Starlette worker profiles with the published CPython 3.12 wheel |
| [control](control/) | Fresh released-wheel sweep, 50 points |
| [pilot](pilot/) | Development trial, Starlette with JSON, upload and stream at 16 and 32 clients, one second per point, Pulse, Uvicorn and Granian |
| [pilot-cpu](pilot-cpu/) | Starlette profiles on the intermediate build |
| [sweep](sweep/) | All four servers, two frameworks, five workloads and five concurrency levels |
| [matched](matched/) | Adaptive trials on the installed candidate wheel, including every retry and miss |
| [after](after/) | Starlette profiles on the installed candidate wheel |
| [soak.json](soak.json) | Mixed FastAPI traffic with 24 clients on the candidate |

Each non-profile load point has a gzip CSV containing relative start time in microseconds, workload, end-to-end duration in microseconds and status. A negative code marks a payload mismatch and zero marks a transport error. Successful responses determine the nearest-rank p99. Throughput is successful responses divided by actual elapsed seconds including drain. RSS sums sampled server-process tree resident bytes and may double-count shared pages. CPU is process-tree user plus system time divided by elapsed time, expressed as percent of one logical CPU.

One worker ran on CPU 0 and the client was allowed CPUs 1–3 on an Intel Core i5-13420H under WSL2. The four servers used the same container, persistent HTTP/1.1 connections, warning-level logging and disabled access logs. For the tested Uvicorn, Hypercorn and Pulse commands keep-alive was five seconds. Granian exposes a switch and persistent connections stayed enabled. Launch time includes import, lifespan and the first verified JSON body with 10 ms readiness retries. A 750 ms mixed warmup followed each launch. Settings and version pins are in [environment.json](sweep/environment.json).

The fixed sweep uses two seconds per point at 1, 4, 16, 32 and 64 clients. The follow-up starts at 16, adjusts concurrency according to the ratio of 20 ms to the measured p99, and stops at ±1 ms, seven 1.25-second windows or exhaustion of the search range. For cells still outside 18–22 ms, the refinement step restarts that app/server pair, begins at its nearest concurrency and uses the square root of the ratio for up to 12 more windows. The closest p99 is chosen by absolute distance, never by throughput. The original [sweep](../run.py), [target search](../match.py), [retry policy](../refine.py) and [handlers](../apps.py) are unchanged.

**Interpretation limits.** These are short, closed-loop, sequential measurements on a shared machine. Background load, CPU scheduling, client saturation, repeated selection near the target and changes in host load between the control and candidate affect the numbers. Actual latencies differ. A win inside the reporting band is weaker evidence than higher throughput at an equal or lower observed p99. Misses are retained. The runs do not quantify multi-worker, TLS or WebSocket performance.

## Reproduce

Use Linux x86-64 with four available logical CPUs, CPython 3.12.16, Blood 0.0.25, Clang 19.1.7 and GCC 12.2.0. The recorded generic-CPU candidate wheel had SHA-256 `6daf2402187a7e72250be0d005be5aae5757462c31cea12352ee72742feb7044`. The [published control wheel](https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a1/pulse_asgi-0.1.0a1-cp312-cp312-manylinux_2_34_x86_64.whl) had SHA-256 `e2487f9a305c96dba348f5b39c93bda66437796997c00788681f71b25cb660bd`. Build timestamps can change wheel hashes.

Start in a fresh checkout of the [study revision](https://github.com/Bloodstride-Labs/pulse-asgi/tree/5ae706914770e115df55c10db4d8219373d6666e) with a clean virtual environment. The alpha 2 release retains the measured server sources and changes the version from 0.1.0a2.dev0 to 0.1.0a2. These commands write new data under .work/experiment. The installed-wheel trials run away from the importable source package.

```sh
set -eu
root=$PWD
sh scripts/toolchain.sh
export PATH="$root/.work/blood:$PATH" BLOOD_CC=clang-19
python -m pip install setuptools build wheel auditwheel patchelf -r bench/requirements.txt
mkdir -p .work/experiment/{release,trial}/bench
cp bench/*.py .work/experiment/release/bench/
cp bench/*.py .work/experiment/trial/bench/
git archive 5d945e6 native bridge.c | tar x -C .work/experiment/release
python -m pip install https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a1/pulse_asgi-0.1.0a1-cp312-cp312-manylinux_2_34_x86_64.whl
(cd .work/experiment/release && python -m bench.profile_worker ../before && python -m bench.run --servers pulse --out ../control)
mkdir .work/experiment/intermediate
git archive 175d14f | tar x -C .work/experiment/intermediate
(cd .work/experiment/intermediate && python setup.py build_ext --inplace && python -m bench.run --apps star --cases json upload stream --levels 16 32 --seconds 1 --servers pulse uvicorn granian --out ../pilot && python -m bench.profile_worker ../pilot-cpu)
python -m build
auditwheel repair dist/*.whl -w wheelhouse
python -m pip install --force-reinstall --no-deps wheelhouse/*.whl
python setup.py build_ext --inplace
python -m pytest -q
python -m bench.run --out .work/experiment/sweep
(cd .work/experiment/trial && python -m bench.match && python -m bench.refine && python -m bench.profile_worker ../after)
python -m tests.soak --seconds 120 --clients 24 > .work/experiment/soak.json
```

Use Bash for the brace expansions. [Profile capture](../profile_worker.py) wraps a normal Starlette worker in cProfile. The driver verifies responses at 16 clients for three seconds per workload, including delayed I/O in the mixed profile. The CSV exports include startup and shutdown. Native operations can move between profiler buckets, especially under uvloop. Profile runs are excluded from throughput comparisons.

To audit the published samples run `python -m bench.verify_optimization` from the repository root. It validates the gzip records against counts, status codes, percentiles and rates and regenerates the tables.
