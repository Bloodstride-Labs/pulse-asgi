# FastAPI mixed traffic at 64 clients

[Results and losses](RESULTS.md) · [All load points](points.csv) · [Issue #7](https://github.com/Bloodstride-Labs/pulse-asgi/issues/7) · [PR #8](https://github.com/Bloodstride-Labs/pulse-asgi/pull/8)

This is the alpha 4 study. The measured wheel used version 0.1.0a4.dev0 with the same server sources as 0.1.0a4. The release replay checks for the release version. For the original driver and development metadata, use [the measured revision](https://github.com/Bloodstride-Labs/pulse-asgi/tree/4e844b64535885d0656bc0c0541cc39fa382701e).

## The question

In the [prior three-round study](../scheduling/RESULTS.md), FastAPI mixed throughput at 64 clients was 7,444 valid responses/s at 24.664 ms p99 on alpha 2 and 6,552 at 25.896 ms on the alpha 3 implementation. A follow-up on another runner ranked the implementations differently. Neither historical rate is a fixed target on different hardware.

We compare both published wheels with the [new implementation](https://github.com/Bloodstride-Labs/pulse-asgi/commit/4e844b64535885d0656bc0c0541cc39fa382701e) in every round. The [decision rule](https://github.com/Bloodstride-Labs/pulse-asgi/issues/7) was recorded before implementing the candidate. Recovery means at least the alpha 2 rate with no higher p99, at zero errors. To beat a server requires strictly higher throughput at no higher p99. Beating both requires meeting that condition against Uvicorn and Granian simultaneously. Compare the controls within each host. A round counts only when all relevant measurements meet the rule in that round.

## Primary results at 64 clients

The candidate beat both Uvicorn and Granian on median rate and median p99 on the two hosts. It did so in **6 of 6** paired rounds on the GitHub runner and **3 of 6** locally. The machines gave different answers on the regression against alpha 2.

- **GitHub runner** — 10,100.0 valid requests/s at 18.835 ms p99 versus 9,150.8 at 18.852 ms for alpha 2. That meets the median recovery rule, though the p99 difference was just 0.017 ms. Alpha 3 itself achieved 10,135.2 at 19.346 ms on this runner. The earlier 12% drop did not reproduce here. The candidate traded 0.35% throughput for 0.511 ms lower p99 versus alpha 3.
- **Local host** — 2,401.0 at 82.569 ms versus 2,577.0 at 83.883 ms for alpha 2. Throughput remained 6.83% below alpha 2 despite the latency gain. Versus alpha 3 the candidate was 3.84% lower on throughput and 5.247 ms lower on p99.

The exploratory ten-second local comparison changed the result against alpha 2. The candidate gained 19.90% throughput with 2.544 ms lower p99, meeting the rule in four of six paired rounds. It lost 6.89% throughput versus alpha 3 while reducing p99 by 2.627 ms. These runs do not establish that the original 12% loss is stable or fully resolved. See the [full results](RESULTS.md) for individual rounds, client CPU, resource use and losses at other loads.

## Change under test

The worker normally starts eligible HTTP tasks inline up to their first suspension. During a multi-event HTTP response, additional requests instead use the loop's normal task queue. This lets previously queued work, including stream continuations, progress before new handlers run. A worker with a long-lived open stream can therefore use ordinary scheduling even during a quiet interval. The optimization is not tied to a route, client count or framework.

Blood tracks open streams and releases the count on completion, exception or cancellation. For chunked responses it retains only the most recent encoded chunk-size line in the exchange. Every payload is supplied by the application and written on its own send. A generic CPython flag lookup avoids temporary references for booleans and missing keys. The bridge still owns references for potentially reentrant truth tests. These changes were measured together. The runs cannot attribute the change to an individual optimization.

## How to read the numbers

- The [original FastAPI handlers](../apps.py) and [load generator](../run.py) are unchanged. Each client cycles through JSON, a 65,536-byte upload, eight 1 KiB streamed pieces with asynchronous yields, and a 10 ms asyncio sleep. The initial case rotates across lanes. Client traffic is closed loop. Each body is checked byte for byte.
- One worker per server, one logical CPU for the server process tree, HTTP/1.1 loopback, persistent connections, access logs off, warning log level. Keep-alive is five seconds where configurable. Granian uses ASGI mode with HTTP/1 keep-alive enabled. Uvicorn uses the standard extras. All commands and package versions are recorded.
- The [driver](../mixed64.py) checks server process and child CPU affinity. The client avoids the server CPU and its reported SMT siblings when another core is available. Each server starts once per round and gets a one-second mixed warmup at 64 clients after its readiness probe. Measure 64 clients first for five seconds, then 16 and 32 clients for two seconds each.
- The six orders balance launch position. Each server occupies each position once and every ordered pair occurs once as immediate neighbors within rounds. Six medians per host describe separate distributions. Rate and p99 medians are separate statistics that may come from different windows. Ranges and individual paired rounds show variability. Every attempt is retained.
- The [GitHub runner](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52099805895) and [local WSL2 host](local/environment.json) ran independently. See [hosted metadata](hosted/environment.json) for the other machine. The additional [component sweep](components/environment.json) uses one local pass with one two-second observation per server, case and client count. Keep this distinct from the per-route times extracted within each mixed run.
- Each gzip file contains start offset in microseconds, case, elapsed microseconds and status. Zero indicates a transport failure, a negative status indicates an unexpected body, and 200 indicates a validated response. The p99 is nearest rank over valid responses through body consumption. Throughput uses elapsed wall time including drain.
- CPU is the server process tree's user plus system time as a percentage of one logical CPU. Client CPU is sampled separately. Peak sampled RSS sums process-tree resident bytes and may double-count shared pages. Startup covers launch through the first validated JSON response and is shared across windows for that launch. Results are sensitive to shared-host noise, scheduler placement and load-generator limits. These short runs cannot establish production capacity or universal superiority.

## Follow-up and scope

The [longer local check](confirm/environment.json) was added after the initial results disagreed. It reruns only the three Pulse builds at 64 clients, with all six launch permutations and ten-second windows. It is exploratory and cannot override the predeclared primary results. A [120-second local soak](soak.json) checks stability at 64 clients separately. The same [application code](../apps.py) is used throughout.

The observed controls differ from the earlier study in window length, placement, launch order and competing host activity. In particular, the client now avoids the reported sibling of the server CPU on both hosts. There is no way to infer an exact cause for the earlier swing from these runs alone.

## Reproduction

Use the [workflow](../../.github/workflows/mixed64.yml) on Linux for the hosted comparison. For the local measurements use GIL-enabled CPython 3.12.16, Linux x86-64, Clang 19, GCC 12 and Blood 0.0.25. Start in a clean checkout with the pinned benchmark dependencies in a virtual environment. In Bash run

```sh
set -eu
sh scripts/toolchain.sh
export PATH="$PWD/.work/blood:$PATH" BLOOD_CC=clang-19
python -m pip install build setuptools wheel -r bench/requirements.txt
python -m build --wheel
mkdir -p .work/replay/bench
cp bench/{__init__,apps,run,mixed64,mixed_profile,recovery64}.py .work/replay/bench/
python -m pip install --target .work/replay/candidate --no-deps dist/*.whl
cd .work/replay
for v in a2 a3; do
  file=pulse_asgi-0.1.0$v-cp312-cp312-manylinux_2_34_x86_64.whl
  url=https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0$v
  curl -fsSL "$url/$file" -o "$file"
  curl -fsSL "$url/SHA256SUMS" | sha256sum --ignore-missing -c -
  python -m pip install --target "$v" --no-deps "$file"
done
for v in a3 a2 candidate; do
  PYTHONPATH="$PWD/$v" python -m bench.mixed_profile "profile-$v"
done
python -m bench.mixed64 local
python -m bench.mixed64 components --components
python -m bench.recovery64 confirm
```

The [dispatch probes](../mixed_profile.py) instrument a real worker in a separate process. Elapsed times include inline Python work and instrumentation overhead, so a shift between buckets can reflect scheduling rather than reduced CPU cost. The profile and the separate soak check are excluded from the benchmark totals.

From the checkout root, run `python -m bench.mixed64_report` to validate the compressed request records against the recorded counts, rates, p99s and run schedule. This regenerates the [tables](RESULTS.md) and [CSV](points.csv) from the published files.
