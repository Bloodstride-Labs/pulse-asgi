# Delayed I/O and mixed requests

[Results](RESULTS.md) · [All points](points.csv) · [Issue #4](https://github.com/Bloodstride-Labs/pulse-asgi/issues/4) · [PR #5](https://github.com/Bloodstride-Labs/pulse-asgi/pull/5)

## What changed

The [published 0.1.0a2 control](https://github.com/Bloodstride-Labs/pulse-asgi/releases/tag/v0.1.0a2) schedules a task and allocates new request and idle timers for each HTTP exchange. The [pilot](https://github.com/Bloodstride-Labs/pulse-asgi/commit/0f1e156a90a1d06d5908cc09223ab7bf1164e5cb) starts eligible application coroutines in an isolated asyncio task up to their first suspension. It respects custom task factories, keeps pipelined requests ordered and retains the existing WebSocket task path. The absolute request deadline is set before the application starts. Each connection can defer an outstanding timeout by updating its deadline and rechecking the time on wakeup.

The [candidate](https://github.com/Bloodstride-Labs/pulse-asgi/commit/f4527ce00bb5a798489aabbddad478f3ebfb3a5a) also passes borrowed callback arguments using CPython fastcall and classifies HTTP field names in Blood. The bridge has no routing or protocol policy. Each request has its own scope, version dictionary, state copy and task context. No app response is reused. The [handlers](../apps.py) are unchanged, including the full 10 ms asynchronous sleep, 64 KiB upload and eight 1 KiB streaming fragments. This tests the combined implementation. It cannot assign an independent speedup to each change.

## What the PR keeps

The server sources match f4527ce. The extra intermediate-chunk formatter from 8276411 was removed. Its five-round median at 64 clients was 6,858 responses/s at 26.767 ms, against 9,818 at 21.551 ms for the scheduling candidate. It failed the retention rule at all three loads.

Results varied across runners. In the original three rounds the scheduling candidate lost to Granian on FastAPI mixed throughput at all three loads. On the independent five-round runner the same candidate beat Uvicorn and Granian at both 32 and 64 clients but missed at 16. Those observations do not establish a universal lead. FastAPI delayed I/O at 32 clients was the one focus cell in which the candidate satisfied the strict rule in all three original rounds.

## Comparison rules

Throughput counts only responses with a valid status and exact expected body, divided by elapsed monotonic time including drain. Each p99 is the nearest-rank 99th percentile for valid responses, measured through body consumption. **Ahead** requires higher throughput and no higher p99 than both Uvicorn and Granian with zero errors. **Behind** requires both rivals to lead on those terms. Split includes ties and mixed tradeoffs. Wins and losses are determined before rounding. A lower rate at a lower latency is a tradeoff.

### Three repeated rounds

[The hosted run](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52095578624) used one fresh Linux runner. The [schedule and environment](repeat/environment.json) record the CPU, interpreter, package versions, affinity, native hashes and launch order. [The driver](../repeated.py) starts all five servers serially on that runner, rotates order between rounds and reverses app order in the second round. It checks server and child CPU affinity after warmup. The alpha 2 wheel and the candidate use separate import paths. Every server runs both delayed handlers and FastAPI mixed traffic with 16, 32 and 64 clients. Each two-second window follows the same readiness and 750 ms mixed warmup per process as the fixed sweep. The primary summary uses separate medians of three rates and three p99s, with each round also published. The rounds are too short to infer production capacity or statistical significance.

### Direct chunk formatting trial

In the repeated study the candidate's median per-route streaming p99 within FastAPI mixed traffic was 30.253 ms at 64 clients, compared with 25.945 ms for alpha 2. That motivated a [separate follow-up](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52096548005) on a new runner. This exploratory test cannot establish the cause of the earlier difference.

[The trial commit](https://github.com/Bloodstride-Labs/pulse-asgi/commit/8276411cc246f1f0701d401048bff4009aeac7f3) specified the retention rule before measurement. Keep direct intermediate chunk formatting only if the variant beats the original scheduling candidate on median throughput at no higher median p99 with zero errors at 64 clients and at least one of 16 or 32 clients. Both builds and the four controls ran on the same host in five rotations, with three seconds per load and 750 ms of mixed warmup per launch. Both paths send each application chunk immediately.

See [the raw windows](stream-check/points.jsonl) and [environment](stream-check/environment.json) for the independent run. In **stream-check only**, `original` means the primary scheduling candidate at f4527ce and `pulse` means the direct-format variant at 8276411. Elsewhere `pulse` means the build under study for that folder. The primary sweep and 20 ms experiment always refer to f4527ce. No result has been replaced by a later trial.

### Local measurements

A separate WSL2 Linux x86-64 container ran one worker on logical CPU 0 with the generator allowed CPUs 1–3. The [environment](sweep/environment.json) records the platform, source hashes, versions and commands. All comparisons use loopback HTTP/1.1, persistent connections, warning-level logging and no access logs. The three servers with configurable idle timeouts use five seconds. Granian has HTTP/1 keep-alive enabled. Uvicorn uses standard extras and Granian runs in ASGI mode. No data from the hosted runner is pooled with the local data.

| Folder | Contents |
|---|---|
| [before](before/), [first-profile](first-profile/), [after](after/) | cProfile results for both delayed routes and FastAPI mixed traffic, 32 clients, three seconds each. Startup and shutdown are included in profiles only. |
| [control](control/) | Installed alpha 2 release, full 50-point sweep. The control environment records the matching native sources copied beside the driver. |
| [pilot](pilot/) | All 12 initial two-second windows across delayed and mixed traffic on both frameworks at 16, 32 and 64 clients. |
| [sweep](sweep/) | Final four-server sweep of the original workloads at 1, 4, 16, 32 and 64 clients for two seconds each. |
| [matched](matched/) | Installed candidate wheel, original adaptive 20 ms study and retries. [Local wheel digest](wheel.sha256). |
| [repeat](repeat/) | All 135 points from the separate hosted runner. |

The [original search](../match.py) starts at 16 clients, scales concurrency by target divided by measured p99 and stops within 1 ms, after seven 1.25-second windows or when the interval is exhausted. [Refinement](../refine.py) revisits only misses outside 18–22 ms, restarts the affected server, begins at the nearest observed load and adjusts by the square root of the ratio for up to 12 windows. All retries count toward the published raw totals. The comparison picks the closest measured p99, independent of throughput. A miss by any server excludes the whole row from that comparison. Different actual latencies in the 30 ms sweep are shown alongside rates.

The client is closed-loop. A saturated client, host scheduling and other background activity can affect measurements. Timing runs exclude the profiler. The short pilot and control occurred earlier in the session than the candidate sweep. Interpret large swings across those runs with care. The study does not test TLS or WebSocket throughput.

## Audit and reproduce

Run `python -m bench.latency_report` at the repository root to check the compressed records and regenerate the combined CSV and tables. Raw files use microsecond start offsets and durations. Status 0 denotes a transport failure, negative values denote a body mismatch and 200 denotes a validated response. CPU sums user and system seconds across the process tree as a percentage of one logical CPU. RSS is the peak sampled tree sum, which can double-count shared pages. Startup runs from process launch through the first validated JSON response. Each launch supplies multiple samples.

The [manual workflow](../../.github/workflows/repeated.yml) offers scheduling and stream-check runs. The latter checks out the trial revision to reproduce the rejected change. The original workflow definitions are also available at [f4527ce](https://github.com/Bloodstride-Labs/pulse-asgi/blob/f4527ce00bb5a798489aabbddad478f3ebfb3a5a/.github/workflows/repeated.yml) and [8276411](https://github.com/Bloodstride-Labs/pulse-asgi/blob/8276411cc246f1f0701d401048bff4009aeac7f3/.github/workflows/repeated.yml). For a local replay start on a fresh branch checkout with CPython 3.12, Clang 19, GCC 12, glibc, four available logical CPUs and a virtual environment. Ensure port 18571 is free. The commands below use Bash. Keep the servers sequential.

```sh
set -eu
root=$PWD
sh scripts/toolchain.sh
export PATH="$root/.work/blood:$PATH" BLOOD_CC=clang-19
python -m pip install setuptools wheel build auditwheel patchelf -r bench/requirements.txt
mkdir -p .work/replay/{old/bench,trial/bench,pilot,study}
cp bench/*.py .work/replay/old/bench/
cp bench/*.py .work/replay/trial/bench/
git archive v0.1.0a2 native bridge.c | tar x -C .work/replay/old
python -m pip install https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0a2/pulse_asgi-0.1.0a2-cp312-cp312-manylinux_2_34_x86_64.whl
(cd .work/replay/old && python -m bench.profile_worker ../study/before --focus && python -m bench.run --servers pulse --out ../study/control)
git archive 0f1e156 | tar x -C .work/replay/pilot
(cd .work/replay/pilot && python setup.py build_ext --inplace && python -m bench.profile_worker ../study/first-profile --focus && python -m bench.run --cases delay mixed --levels 16 32 64 --servers pulse --out ../study/pilot)
python -m build
auditwheel repair dist/*.whl -w wheelhouse
python -m pip install --force-reinstall --no-deps wheelhouse/*.whl
python setup.py build_ext --inplace
python -m pytest -q
python -m bench.run --out .work/replay/study/sweep
(cd .work/replay/trial && python -m bench.match && python -m bench.refine && python -m bench.profile_worker ../study/after --focus)
python -m tests.soak --seconds 120 --clients 24
```

The default output path for the target study is `bench/matched` under the isolated trial directory. Use a new directory each time to avoid overwriting previous evidence.
