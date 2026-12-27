"""Verify every recorded count and percentile, then publish qualifying points."""
import csv
import gzip
import json
import math
from pathlib import Path
import sys

out = Path(sys.argv[1] if len(sys.argv)>1 else "bench/results")
rows = [json.loads(line) for line in (out/"points.jsonl").read_text().splitlines()]
args = json.loads((out/"environment.json").read_text())["args"]
key = lambda r: (r["app"], r["server"], r["case"],r["concurrency"])
assert len(set(map(key, rows))) == len(rows) == math.prod(len(args[k]) for k in ("apps","servers","cases","levels"))
for row in rows:
    with gzip.open(out/row["raw"],"rt") as f:
        samples = list(csv.DictReader(f))
    valid = sorted(int(s["duration_us"]) for s in samples if int(s["status"]) == 200)
    assert len(valid) == row["success"]
    assert len(samples)-len(valid) == row["errors"]
    assert valid[math.ceil(.99*len(valid))-1] == round(row["p99_ms"]*1000)
    assert abs(len(valid)/row["seconds"]-row["rps"])<.01

best = {}
for row in rows:
    k = key(row)[:3]
    if row["p99_ms"] <= 30 and not row["errors"] and row["rps"] > best.get(k,{}).get("rps",0):
        best[k] = row

summary = ["# Measured throughput", "",
           "Highest valid responses/s among observed points with p99 ≤ 30 ms and zero errors. A dash means no qualifying measurement. Δ compares Pulse to the fastest qualifying alternative.", "",
           "| App | Workload | Pulse | Uvicorn | Granian | Hypercorn | Δ |",
           "|---|---|---:|---:|---:|---:|---:|"]
detail = ["", "## Selected points", "",
          "| App | Workload | Server | Clients | Valid/s | p99 ms | CPU % | Peak MiB | Startup ms |",
          "|---|---|---|---:|---:|---:|---:|---:|---:|"]
for app in args["apps"]:
    for case in args["cases"]:
        cells = []
        for server in ("pulse","uvicorn","granian","hypercorn"):
            p = best.get((app,server,case))
            cells.append(p["rps"] if p else 0)
            if p:
                detail.append(f"| {app} | {case} | {server} | {p['concurrency']} | {p['rps']:.1f} | {p['p99_ms']:.3f} | {p['cpu_pct']:.1f} | {p['rss_mib']:.1f} | {p['startup_ms']:.1f} |")
        delta = f"{cells[0]/max(cells[1:])-1:+.1%}" if cells[0] and max(cells[1:]) else "—"
        summary.append("| "+" | ".join([app,case,*[f"{v:,.0f}" if v else "—" for v in cells],delta])+" |")
total = sum(r["success"]+r["errors"] for r in rows)
errors = sum(r["errors"] for r in rows)
summary += ["",f"{len(rows)} points, {total:,} measured requests, {errors:,} errors ({errors/total:.4%}). {sum(r['p99_ms']>30 for r in rows)} points exceeded 30 ms p99. See [every run](points.jsonl) for actual percentiles and resource samples."]
print("\n".join(summary))
(out/"README.md").write_text("\n".join(summary+detail)+"\n")
if Path("site").is_dir():
    Path("site/results.json").write_text(json.dumps(list(best.values()), indent=2)+"\n")
