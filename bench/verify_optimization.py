"""Rebuild the optimization comparison from per-request records. Standard library only."""
import csv
import gzip
import json
import math
from pathlib import Path

from .latency_plot import render

ROOT = Path(__file__).with_name("optimization")
SERVERS = ("pulse", "uvicorn", "granian", "hypercorn")
APPS = ("star", "fast")
CASES = ("json", "upload", "stream", "delay", "mixed")
LABELS = {"star": "Starlette", "fast": "FastAPI", "json": "JSON", "upload": "Upload",
          "stream": "Stream", "delay": "Delayed I/O", "mixed": "Mixed"}


def require(value, label):
    if not value:
        raise ValueError(label)


def points(name, root=ROOT):
    folder = root/name
    meta = json.loads((folder/"environment.json").read_text())
    rows = [json.loads(line) for line in (folder/"points.jsonl").read_text().splitlines()]
    require(len({r["raw"] for r in rows}) == len(rows), f"{name} duplicate point")
    require({r["raw"] for r in rows} == {p.name for p in folder.glob("*.csv.gz")}, name)
    if "args" in meta:
        a = meta["args"]
        expected = {(app,server,case,n) for app in a["apps"] for server in a["servers"]
                    for case in a["cases"] for n in a["levels"]}
        require(len(rows)==len(expected) and expected=={
            (r["app"],r["server"],r["case"],r["concurrency"]) for r in rows
        }, f"{name} incomplete sweep")
    if name in ("repeat", "stream-check"):
        require(meta["client_cpus"] and meta["server_cpu"] not in meta["client_cpus"], name)
    else:
        require(meta["server_cpu"]==0 and meta["client_cpus"]==[1,2,3], name)
    if name == "matched":
        require(meta["target_ms"] == 20, "unexpected p99 target")
        require({(r["server"],r["app"],r["case"]) for r in rows} ==
                {(s,a,c) for s in SERVERS for a in APPS for c in CASES}, "missing matched cells")
    versions = {k.lower():v for k,v in meta["versions"].items()}
    for server,pin in (("uvicorn","0.58.0"),("granian","2.8.10"),("hypercorn","0.18.0")):
        require(versions[server] == pin,(name,server))
    for r in rows:
        samples = []
        failures = 0
        with gzip.open(folder/r["raw"], "rt") as src:
            records = csv.reader(src)
            require(next(records)==["start_us","case","duration_us","status"], r["raw"])
            for start,case,duration,status in records:
                require(case in CASES and r["case"] in (case,"mixed") and int(start)>=0, r["raw"])
                if status=="200":
                    samples.append(int(duration))
                else:
                    failures += 1
        samples.sort()
        require(len(samples)==r["success"] and failures==r["errors"], r["raw"])
        require(samples[math.ceil(.99*len(samples))-1] == round(r["p99_ms"]*1000), r["raw"])
        require(abs(len(samples)/r["seconds"]-r["rps"]) < 0.01, r["raw"])
    return rows


def table(lines, headers, rows):
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|---|"+"---:|"*(len(headers)-1))
    for row in rows:
        lines.append("| " + " | ".join(map(str,row)) + " |")
    lines.append("")


def candidates(rows, app, case, server):
    return [r for r in rows if r["app"]==app and r["server"]==server and r["case"]==case]


def best(rows, app, case, server):
    valid = [r for r in candidates(rows,app,case,server) if r["p99_ms"]<=30 and not r["errors"]]
    return max(valid,key=lambda r:r["rps"],default=None)


def label(app, case):
    return LABELS[app]+" / "+LABELS[case]


def observation(r):
    if r is None:
        return "—"
    return f"{r['rps']:,.0f} @ {r['p99_ms']:.3f}"


def profile_rows():
    for case in ("json","upload","stream","mixed"):
        cells = [LABELS[case]]
        for folder in ("before","pilot-cpu","after"):
            path = ROOT/folder
            run = next(r for r in map(json.loads,(path/"runs.jsonl").read_text().splitlines()) if r["case"]==case)
            with (path/(case+".csv")).open() as raw:
                data = list(csv.DictReader(raw))
            secs = sum(float(r["self_s"]) for r in data if "pulse_asgi._native.dispatch" in r["name"])
            require(secs>0 and not run["errors"], case)
            cells.append(f"{1e6*secs/run['success']:.1f}")
        yield cells


def report():
    trials = {name: points(name) for name in ("control","pilot","sweep","matched")}
    soak = json.loads((ROOT/"soak.json").read_text())
    require(soak["clients"]==24 and soak["seconds"]==120 and soak["valid"]>0, "soak")
    lines = ["# HTTP optimization measurements", "",
             "All point estimates below are **valid responses/s @ observed p99 in ms**. "
             "Each sample includes a full response body check. See [procedure and limitations](README.md) "
             "and the [combined CSV](points.csv) for all points including retries and misses.", ""]
    counts = []
    with (ROOT/"points.csv").open("w",newline="",encoding="utf8") as output:
        fields = ["study","app","case","server","concurrency","seconds","success","errors","error_pct",
                  "rps","p99_ms","cpu_pct","rss_mib","startup_ms","raw"]
        writer = csv.DictWriter(output,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        for study,rows in trials.items():
            ok = sum(r["success"] for r in rows)
            err = sum(r["errors"] for r in rows)
            counts.append([f"[{study}]({study}/points.jsonl)",len(rows),f"{ok+err:,}",err,
                           f"{100*err/(ok+err):.4f}%",sum(r["p99_ms"]>30 for r in rows)])
            for r in rows:
                writer.writerow({**r,"study":study,"raw":study+"/"+r["raw"],
                                 "error_pct":100*r["errors"]/(r["success"]+r["errors"])})
    table(lines,["Study","Points","Requests","Errors","Error rate","p99 > 30 ms"],counts)
    lines += ["## Near 20 ms p99", "",
              "Pick the closest p99 per server, independent of throughput. A † means an error or a miss "
              "outside 18–22 ms. Exclude the entire row from head-to-head totals if any server misses. "
              "The band is an approximation. The final column also requires Pulse to have no higher measured "
              "p99 and higher throughput than each of Uvicorn and Granian.", ""]
    near, resources, sweep = [], [], []
    chart = []
    summary = []
    hit = wins = strict = 0
    faster = {k:0 for k in SERVERS[1:]}
    for app in APPS:
        for case in CASES:
            closest = [min(candidates(trials["matched"],app,case,k),key=lambda r:abs(r["p99_ms"]-20))
                       for k in SERVERS]
            eligible = [abs(r["p99_ms"]-20)<=2 and not r["errors"] for r in closest]
            p = closest[0]
            dominates = all(p["rps"]>q["rps"] and p["p99_ms"]<=q["p99_ms"] for q in closest[1:3])
            if all(eligible):
                hit += 1
                wins += all(p["rps"]>q["rps"] for q in closest[1:3])
                strict += dominates
                for q in closest[1:]:
                    faster[q["server"]] += p["rps"]>q["rps"]
            near.append([label(app,case), *[observation(r)+("" if e else " †") for r,e in zip(closest,eligible)],
                         ("yes" if dominates else "no") if all(eligible) else "—"])
            for r in closest:
                resources.append([label(app,case),r["server"],r["concurrency"],f"{r['cpu_pct']:.1f}",
                                  f"{r['rss_mib']:.1f}",f"{r['startup_ms']:.1f}",
                                  f"[CSV](matched/{r['raw']})"])
            control = best(trials["control"],app,case,"pulse")
            bests = [best(trials["sweep"],app,case,k) for k in SERVERS]
            delta = f"{bests[0]['rps']/control['rps']-1:+.1%}" if control and bests[0] else "—"
            def compact(r):
                if not r:
                    return None
                return [round(r["rps"]), r["p99_ms"], r["concurrency"], r["errors"]]

            chart.append(dict(app=app, case=case, control=compact(control),
                              ceiling=list(map(compact,bests)), target=list(map(compact,closest)),
                              loads={n: [compact(next(r for r in candidates(trials["sweep"],app,case,k)
                                                        if r["concurrency"] == n)) for k in SERVERS]
                                     for n in (1,4,16,32,64)}))
            peak = max(r["rps"] for r in bests if r)
            rates = [f"{r['rps']:,.0f}" if r else "—" for r in bests]
            rates = [f"**{v}**" if r and r["rps"]==peak else v for v,r in zip(rates,bests)]
            summary.append([label(app,case),f"{control['rps']:,.0f}" if control else "—",*rates])
            sweep.append([label(app,case),observation(control),*[observation(r) for r in bests],delta])
    table(lines,["Workload","Pulse","Uvicorn","Granian","Hypercorn","Both at ≤ p99"],near)
    lines += [f"All four servers qualified in **{hit}/10** rows. Pulse had higher throughput than both "
              f"Uvicorn and Granian in **{wins}/{hit}** qualifying rows. It also had equal or lower p99 than "
              f"both in **{strict}/{hit}** of those comparisons.", "",
              f"Among the same {hit} rows, Pulse had higher throughput than Uvicorn in {faster['uvicorn']}, "
              f"Granian in {faster['granian']} and Hypercorn in {faster['hypercorn']}. "
              "The complete rows show every loss and the actual latency differences.", "",
              "## Shared 30 ms ceiling", "",
              "Fastest zero-error point within the ceiling at 1, 4, 16, 32 or 64 clients. "
              "Δ compares the candidate with a fresh control run of the released wheel. "
              "Different concurrency levels can qualify. A dash means no point met the budget.", ""]
    table(lines,["Workload","Pulse a1","Pulse PR","Uvicorn","Granian","Hypercorn","Δ vs a1"],sweep)
    same = []
    leading = trailing = 0
    for app in APPS:
        for case in CASES:
            for n in (1,4,16,32,64):
                p, u, g, h = [next(r for r in candidates(trials["sweep"],app,case,server)
                                   if r["concurrency"] == n) for server in SERVERS]
                valid = not any(r["errors"] for r in (p,u,g))
                ahead = valid and all(p["rps"]>q["rps"] and p["p99_ms"]<=q["p99_ms"] for q in (u,g))
                behind = valid and all(p["rps"]<q["rps"] and p["p99_ms"]>=q["p99_ms"] for q in (u,g))
                leading += ahead
                trailing += behind
                same.append([label(app,case),n,*map(observation,(p,u,g,h)),
                             "Ahead" if ahead else "Behind" if behind else "Other"])
    render(trials["sweep"], ROOT/"sweep.svg")
    lines += ["![Throughput at all five loads, hollow points exceed budget or have errors](sweep.svg)", "",
              "## Same client count", "",
              f"In **{leading} of {len(same)}** fixed-load comparisons Pulse delivered higher throughput "
              "at equal or lower observed p99 than **both** Uvicorn and Granian (Ahead). "
              f"In {trailing} it delivered lower throughput and equal or higher p99 than both (Behind). "
              "Other includes tradeoffs, ties and cases where only one competitor was beaten. "
              "This supplementary comparison uses every load in the sweep, even above the 30 ms budget. "
              "It does not require proximity to 20 ms. Hypercorn is shown for reference.", ""]
    table(lines,["Workload","Clients","Pulse","Uvicorn","Granian","Hypercorn","vs both"],same)
    lines += ["## Resources for the closest points", "",
              "CPU is the process-tree percentage of one logical CPU. RSS is peak sampled process-tree MiB. "
              "Startup includes the first verified JSON response, measured once per launch. "
              "Repeated startup values refer to the same launch.", ""]
    table(lines,["Workload","Server","Clients","CPU %","RSS MiB","Startup ms","Raw"],resources)
    lines += ["## Soak", "",
              f"The [120-second FastAPI soak](soak.json) completed {soak['valid']:,} validated mixed responses with "
              f"24 clients. The final recorded sample had {soak['samples'][-1][3]} open descriptors. "
              "The soak is separate from both performance comparisons.", "",
              "## Worker profiles", "",
              "Self time recorded under the CPython extension dispatch entry, in microseconds per verified "
              "Starlette request. Includes native calls that the profiler cannot separate. "
              "Attribution changes with the event loop and parser. These figures are diagnostic only.", ""]
    table(lines,["Workload","Released wheel","Pilot","Candidate wheel"],profile_rows())
    (ROOT/"RESULTS.md").write_text("\n".join(lines), encoding="utf8",newline="\n")
    project = ROOT.parents[1]
    site = project/"site"
    if site.is_dir():
        (site/"results.json").write_text(json.dumps(chart, separators=(",", ":"))+"\n",
                                         encoding="utf8",newline="\n")
        readme = project/"README.md"
        text = readme.read_text(encoding="utf8")
        prefix, start, rest = text.partition("<!-- sweep:start -->")
        _, end, suffix = rest.partition("<!-- sweep:end -->")
        require(start and end,"missing README table markers")
        markdown = []
        table(markdown,["Workload","Pulse a1","Pulse a2 code","Uvicorn","Granian","Hypercorn"],summary)
        readme.write_text(prefix+start+"\n\n"+"\n".join(markdown)+"\n"+end+suffix,
                          encoding="utf8",newline="\n")
    print("\n".join(lines[:30]))


if __name__=="__main__":
    report()
