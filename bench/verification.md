# Alpha validation

- [CI build 52088196982](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52088196982) exercised CPython 3.12, 3.13 and 3.14 on Linux x86-64. Every job passed native checks and lint, built a source distribution and a repaired wheel, served a real FastAPI request in each clean installation, and passed 22 tests. See the workflow logs for individual runs and the 15-second load test on each interpreter.
- The initial callback probe ran 100 concurrent tasks, preserving the original thread, asyncio event loop, context variables and return values. The permanent test adds failure and cancellation paths.
- [Local soak trace](soak.json) records 121,193 verified mixed FastAPI responses in a 120-second run with 24 clients on CPython 3.12.16. File descriptors stayed at 31 after the initial connection ramp. This is a short check for regressions. The scheduled 30-minute soak has not been counted as a completed run.
- [Baseline](results/README.md) records the earlier comparison on commit `4ffdb1c`. The original sources are identified individually by SHA-256 in the [environment record](results/environment.json).

The tests cover selected protocol behavior. No external conformance certification, public TLS test, long-running field trial or independent security review has been performed.
