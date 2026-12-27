# Targeting 20 ms p99 on the installed wheel

Each entry is observed requests per second at the nearest measured p99 in milliseconds. † marks a miss outside 18–22 ms. A row with a miss is unsuitable for a close latency comparison. Raw points include CPU, process-tree RSS, startup, error counts and links by filename to per-request CSVs.

| App | Workload | Pulse | Uvicorn | Granian | Hypercorn |
|---|---|---:|---:|---:|---:|
| fast | json | 2,321 @ 20.24 | 6,632 @ 19.92 | 6,221 @ 19.57 | 1,617 @ 19.11 |
| fast | upload | 1,263 @ 20.08 | 4,088 @ 18.88 | 1,858 @ 18.26 | 956 @ 20.27 |
| fast | stream | 836 @ 19.20 | 1,238 @ 19.57 | 1,518 @ 17.02 † | 454 @ 18.92 |
| fast | delay | 1,166 @ 20.63 | 2,186 @ 18.35 | 948 @ 19.35 | 678 @ 18.14 |
| fast | mixed | 851 @ 19.74 | 2,339 @ 19.92 | 2,569 @ 19.38 | 690 @ 20.88 |
| star | json | 2,679 @ 18.50 | 3,294 @ 18.91 | 4,422 @ 19.23 | 2,127 @ 20.78 |
| star | upload | 1,519 @ 19.54 | 2,631 @ 20.70 | 4,638 @ 18.54 | 1,161 @ 21.71 |
| star | stream | 1,223 @ 19.85 | 2,473 @ 17.45 † | 1,806 @ 19.52 | 866 @ 20.61 |
| star | delay | 1,354 @ 19.65 | 3,032 @ 18.53 | 4,195 @ 19.64 | 782 @ 19.81 |
| star | mixed | 1,071 @ 21.59 | 3,755 @ 20.91 | 3,734 @ 20.08 | 986 @ 20.46 |

Across 216 points and 586,643 measured requests there were 0 errors. 38 of 40 nearest points fell within 2 ms of the target. All four servers were within this band for 8 of 10 app/workload pairs.

## Procedure

The installed CPython 3.12 CI wheel from [run 52088196982](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52088196982) has SHA-256 `671dfbb19928ebab86ee7380229c106e8c3bbd43a3323c5942661b2782c14691`. The generator ran from a directory containing only the bench package and the wheel, on the same host as the [baseline](../results/environment.json).

To repeat, install the wheel in a fresh virtual environment with the pinned benchmark dependencies. Copy the bench Python files into a bench directory outside the source tree. From its parent run `python -m bench.match`, then `python -m bench.refine` and `python -m bench.match_report`. The output directory must not exist at the start. The same commands, apps, payloads, warmup, CPU affinity and response checks as the baseline apply.

The first pass produced 163 points with 470,373 valid requests and 0 errors. A second pass retried 9 of 40 cells that missed the 18–22 ms band. Restart each affected server and repeat warmup. Start at the original nearest concurrency, then multiply concurrency by the square root of target divided by observed p99, rounded and capped to 1–128. Stop after reaching the band or 12 tries. Filenames containing retry identify those additional observations. Startup is measured anew on each server launch. The table selects by nearest latency across both passes. Retrying and selection bias limit the use of these results for ranking.

Start at 16 clients. For each 1.25-second window scale concurrency by target divided by observed p99, clamped to the remaining range from 1 to 128. Stop within 1 ms, on exhaustion of the search interval or after seven windows. The 2 ms reporting band is descriptive. The nearest point is selected by latency alone. No measured rate was interpolated. Latency is noisy and need not increase monotonically. These short trials do not establish repeatable capacity.

[Every observed point](points.jsonl) · [Environment](environment.json)
