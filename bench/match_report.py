"""Check follow-up samples and report observed rates without interpolation."""
from pathlib import Path
import csv
import gzip
import json
import math

root = Path("bench/matched")
rows = list(map(json.loads, (root/"points.jsonl").read_text().splitlines()))
total = errors = 0
assert len({r["raw"] for r in rows}) == len(rows)
for row in rows:
    with gzip.open(root/row["raw"], "rt") as file:
        raw = list(csv.DictReader(file))
    ok = sorted(int(s["duration_us"]) for s in raw if int(s["status"]) == 200)
    assert len(ok) == row["success"] and len(raw)-len(ok) == row["errors"]
    assert round(row["p99_ms"]*1000) == ok[math.ceil(.99*len(ok))-1]
    assert abs(row["rps"] - len(ok)/row["seconds"]) < .01
    total += len(raw)
    errors += row["errors"]

initial = [row for row in rows if "retry" not in row["raw"]]
attempted = {(r["app"],r["server"],r["case"]) for r in rows if "retry" in r["raw"]}
first_valid = sum(r["success"] for r in initial)
first_errors = sum(r["errors"] for r in initial)
lines = ["# Targeting 20 ms p99 on the installed wheel", "",
         "Each entry is observed requests per second at the nearest measured p99 in milliseconds. † marks a miss outside 18–22 ms. A row with a miss is unsuitable for a close latency comparison. Raw points include CPU, process-tree RSS, startup, error counts and links by filename to per-request CSVs.", "",
         "| App | Workload | Pulse | Uvicorn | Granian | Hypercorn |",
         "|---|---|---:|---:|---:|---:|"]
hits = complete = 0
for app in ("fast","star"):
    for case in ("json","upload","stream","delay","mixed"):
        cells = []
        for server in ("pulse","uvicorn","granian","hypercorn"):
            candidates = [r for r in rows if r["app"]==app and r["case"]==case and r["server"]==server]
            p = min(candidates, key=lambda r: abs(r["p99_ms"]-20))
            hit = abs(p["p99_ms"]-20)<=2
            hits += hit
            cells.append(f"{p['rps']:,.0f} @ {p['p99_ms']:.2f}" + ("" if hit else " †"))
        if not any("†" in cell for cell in cells):
            complete += 1
        lines.append("| "+" | ".join([app,case,*cells])+" |")
lines += ["",f"Across {len(rows)} points and {total:,} measured requests there were {errors:,} errors. {hits} of 40 nearest points fell within 2 ms of the target. All four servers were within this band for {complete} of 10 app/workload pairs.", "",
          "## Procedure", "",
          "The installed CPython 3.12 CI wheel from [run 52088196982](https://github.com/Bloodstride-Labs/pulse-asgi/actions/runs/52088196982) has SHA-256 `671dfbb19928ebab86ee7380229c106e8c3bbd43a3323c5942661b2782c14691`. The generator ran from a directory containing only the bench package and the wheel, on the same host as the [baseline](../results/environment.json).", "",
          "To repeat, install the wheel in a fresh virtual environment with the pinned benchmark dependencies. Copy the bench Python files into a bench directory outside the source tree. From its parent run `python -m bench.match`, then `python -m bench.refine` and `python -m bench.match_report`. The output directory must not exist at the start. The same commands, apps, payloads, warmup, CPU affinity and response checks as the baseline apply.", "",
          f"The first pass produced {len(initial)} points with {first_valid:,} valid requests and {first_errors:,} errors. A second pass retried {len(attempted)} of 40 cells that missed the 18–22 ms band. Restart each affected server and repeat warmup. Start at the original nearest concurrency, then multiply concurrency by the square root of target divided by observed p99, rounded and capped to 1–128. Stop after reaching the band or 12 tries. Filenames containing retry identify those additional observations. Startup is measured anew on each server launch. The table selects by nearest latency across both passes. Retrying and selection bias limit the use of these results for ranking.", "",
          "Start at 16 clients. For each 1.25-second window scale concurrency by target divided by observed p99, clamped to the remaining range from 1 to 128. Stop within 1 ms, on exhaustion of the search interval or after seven windows. The 2 ms reporting band is descriptive. The nearest point is selected by latency alone. No measured rate was interpolated. Latency is noisy and need not increase monotonically. These short trials do not establish repeatable capacity.", "",
          "[Every observed point](points.jsonl) · [Environment](environment.json)"]
(root/"README.md").write_text("\n".join(lines)+"\n")
print("\n".join(lines[:18]))
