# Joint 64-client comparison

[All observations and losses](RESULTS.md) · [Combined CSV](points.csv) · [Issue #10](https://github.com/Bloodstride-Labs/pulse-asgi/issues/10) · [PR #12](https://github.com/Bloodstride-Labs/pulse-asgi/pull/12)

Alpha 5 uses the same server sources as the shared-flush development build. The recorded trials used version 0.1.0a5.dev0. The driver at the release tag expects the release wheel. Use the measured commits below to reproduce the original versions.

## Decision and limits

Alpha 3, Uvicorn with standard extras and Granian in ASGI mode are the three targets. Alpha 4 and Hypercorn are additional controls. A build must serve more valid requests per second and have no higher p99 than **each of the three targets**, with zero errors, on each machine. The comparison uses the six unrounded rates and six unrounded nearest-rank p99s at 64 clients. Their medians are separate statistics. The paired round counts require all three wins simultaneously in the same round. This is a comparison of observed rates and quantiles, not a significance test.

The [original direct-write comparison](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52105176339) missed on both hosts. On the GitHub runner its rate was 1.87% higher than alpha 3 but p99 was 0.443 ms worse. Locally its rate fell below alpha 3. The subsequent buffered versions were exploratory follow-ups with new controls. Comparing absolute rates across runs would mix hardware and host activity with implementation changes.

The first local per-connection buffer run overlapped a separate soak of the direct implementation during parts of rounds one and two. That run missed alpha 3 latency and is **excluded as a whole**. The affected data are preserved in [second-local](second-local/points.jsonl). The full replacement run in [replay-local](replay-local/points.jsonl) used the same wheel, host, order and harness with no soak running. The verifier checks that the two environment records match. No individual windows were replaced. The other mixed studies ran separately from the soak.

The stated selection policy was to keep a buffered version only if it passed the rule on both hosts and its correctness checks, preferring independent timers if both versions passed. Repeated selection across experiments can favor a noisy winner. Do not extrapolate these short loopback results to untested workloads, streaming event delivery times, multi-worker traffic, TLS or production capacity.

The **shared-flush implementation** at 664a71b was the only candidate to meet the rule on both hosts. It beat all three targets together in four of six hosted rounds and five of six local rounds. Its hosted throughput advantage over alpha 3 was only 1.24%. On the local host its 61.264 ms p99 was worse than alpha 4's 57.494 ms. The per-connection buffer lost to alpha 3 on both median metrics in the clean local rerun. See the [decision table](RESULTS.md#64-client-decision-table).

## Interpret the builds

| Build | Code | Data |
|---|---|---|
| Direct writes | [95a77a6](https://github.com/Bloodstride-Labs/pulse-asgi/commit/95a77a6b01c96686df313361832489f9c3f48499) | [Hosted](hosted/environment.json) · [WSL2](local/environment.json) · [Local single routes](components/environment.json) |
| Per-connection send buffer | [d45e6e2](https://github.com/Bloodstride-Labs/pulse-asgi/commit/d45e6e28b8569f59959dd62513d0366635104322) | [Hosted](second-hosted/environment.json) · [WSL2 rerun](replay-local/environment.json) · [Excluded WSL2](second-local/environment.json) |
| Worker-level flush callback | [664a71b](https://github.com/Bloodstride-Labs/pulse-asgi/commit/664a71b9fb15786b51b3fe97aebd69992b9b8d13) | [Hosted](grouped-hosted/environment.json) · [WSL2](grouped-local/environment.json) |

All candidates use development version 0.1.0a5.dev0. Identify the actual builds by revision and binary digest. The direct implementation binds completion and write callbacks per connection. It uses a generic CPython byte concatenation primitive while keeping response framing in Blood. Both buffered implementations retain those changes. They submit the first block directly and let the server's send buffer combine small, immutable intermediate HTTP chunks. Each connection has its own bytes. No response data is shared across clients.

The [first buffered experiment](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52106334593) schedules one flush per active connection buffer. The [second experiment](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52107430641) shares one scheduled callback across waiting connections. Neither extends the timer on later writes. Flush is requested after 2 ms. Event-loop load can make it later. Final blocks, oversized or mutable payloads and buffer pressure cause earlier draining. At most 32 small frames can queue on one connection. The byte threshold is 12 KiB plus at most one extra frame with up to 4 KiB of payload. Use `--unbuffered` to keep direct writes if individual event timing matters. The CLI option is specific to the buffered builds.

The [ASGI HTTP response-body contract](https://asgi.readthedocs.io/en/latest/specs/www.html#response-body-send-event) requires submission to the send buffer before returning. The buffered versions enqueue framed data and schedule its flush independently of subsequent application sends. This is distinct from measuring client receipt of each event. The duplex tests require a client to receive two chunks before it supplies the rest of its request body.

A [TCP coalescing prototype](https://github.com/Bloodstride-Labs/pulse-asgi/commit/817f39aded1268f8681e6a67812bca839a9ea3a1) was rejected after profiling. Its timer fired 2,202 times during the instrumented run, and its observed dispatch costs increased. The [profile](profile-burst/dispatch.json) and [run record](profile-burst/run.json) remain available. There are no competitive speed claims from diagnostic probes.

## Procedure

The [FastAPI app](../apps.py), [timing client](../run.py) and [six-round protocol](../mixed64.py) are unchanged. [The entry point](../joint64.py) sets the release controls and records its digest. On each machine one worker runs at a time, pinned to one logical CPU. The client avoids its reported SMT siblings. The comparison uses persistent HTTP/1.1 connections, warning-level logging and no access logs. Granian runs with ASGI mode and keep-alive enabled. See the environment files for all commands, versions, CPU placement and schedules.

Every lane cycles through JSON, a 64 KiB upload, eight streamed 1 KiB pieces with asynchronous yields and a 10 ms asyncio delay. Starting routes are staggered. The client is closed loop and validates status and exact body. Each of six servers occupies each of six positions once. Each ordered pair occurs once as immediate neighbors within rounds. After readiness and one second of mixed warmup, measure 64 clients for five seconds, then 16 and 32 clients for two seconds each. The separate local component pass has one two-second point per case and load. Its later windows coincided with some build work on the shared machine. It is not a six-round comparison.

Each compressed CSV stores start offset and elapsed time in microseconds, workload and status. A negative code means a body mismatch, zero means a transport error and 200 means a validated response. Rates use elapsed wall time including drain. CPU sums server-process user and system seconds as a percentage of one logical CPU. Client CPU is separate. Sampled peak RSS sums the process tree and may double-count shared pages. Startup includes the first verified JSON request and is measured once per launch. Profiles and soaks do not count toward throughput results.

## Reproduction

Use a fresh checkout at the measured revision, CPython 3.12 on Linux x86-64, a virtual environment and an unused port 18571. Local builds used Blood 0.0.25, Clang 19 and GCC 12. The [workflow](../../.github/workflows/joint64.yml) contains the release checksums. Run from the repo root in Bash.

```sh
set -eu
sh scripts/toolchain.sh
export PATH="$PWD/.work/blood:$PATH"
python -m pip install build auditwheel patchelf -r bench/requirements.txt
python -m build --wheel
auditwheel repair dist/*.whl -w wheelhouse
mkdir -p .work/replay/bench
cp bench/{__init__,apps,run,mixed64,joint64,mixed_profile}.py .work/replay/bench/
python -m pip install --target .work/replay/candidate --no-deps wheelhouse/*.whl
cd .work/replay
for v in a3 a4; do
  file=pulse_asgi-0.1.0$v-cp312-cp312-manylinux_2_34_x86_64.whl
  url=https://github.com/Bloodstride-Labs/pulse-asgi/releases/download/v0.1.0$v
  curl -fsSL "$url/$file" -o "$file"
  curl -fsSL "$url/SHA256SUMS" | sha256sum --ignore-missing -c -
  python -m pip install --target "$v" --no-deps "$file"
done
python -m bench.joint64 local
python -m bench.joint64 components --components
```

Use a new directory per run. To collect a profile separately, use `PYTHONPATH="$PWD/candidate" python -m bench.mixed_profile profile-candidate` in the isolated directory. At the PR head, run `python -m bench.joint64_report` in the project root to validate the compressed records and regenerate the tables, combined CSV and figures.
