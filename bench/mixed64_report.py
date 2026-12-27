"""Check the FastAPI study from compressed request records, without server dependencies."""
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import median

from .verify_optimization import require, table
from .mixed64_plot import render

ROOT = Path(__file__).with_name("mixed64")
ORDER = ("candidate","a2","a3","uvicorn","granian","hypercorn")
TITLES = ("Candidate","Alpha 2","Alpha 3","Uvicorn","Granian","Hypercorn")
LEVELS = (64,16,32)
CASES = ("json","upload","stream","delay")


def load(name, root=ROOT, order=ORDER, wheels=("0.1.0a4.dev0","0.1.0a2","0.1.0a3")):
    d = root/name
    meta = json.loads((d/"environment.json").read_text())
    rows = [json.loads(s) for s in (d/"points.jsonl").read_text().splitlines()]
    schedule = meta["schedule"]
    require(meta["server_cpu"] not in meta["client_cpus"] and meta["client_cpus"],name)
    require(tuple(meta["wheels"][s]["version"] for s in order[:3])==wheels,"wheel version")
    if name!="confirm":
        require([meta["versions"][s] for s in order[3:]]==
                ["0.58.0","2.8.10","0.18.0"],"baseline version")
    servers = order[:3] if name=="confirm" else order
    require(all(set(s)==set(servers) and len(s)==len(servers) for s in schedule),"server set")
    if name=="confirm":
        require(len(schedule)==len({tuple(entry) for entry in schedule})==6,"incomplete permutation")
        windows=[("mixed",64,10)]
    elif name=="components":
        require(len(schedule)==1,name)
        windows = [(c,n,2) for c in CASES for n in LEVELS]
    else:
        require(len(schedule)==6 and all(len(set(column))==6 for column in zip(*schedule)),"positions")
        require(len({pair for order in schedule for pair in zip(order,order[1:])})==30,"predecessors")
        windows = [("mixed",n,5 if n==64 else 2) for n in LEVELS]
    require(meta["windows"]==list(map(list,windows)), "unexpected window definitions")
    expected = [(i+1,j+1,server,c,n,seconds) for i,order in enumerate(schedule)
                for j,server in enumerate(order) for c,n,seconds in windows]
    require(len(rows)==len(expected)==len({r["raw"] for r in rows}),"duplicate or missing runs")
    require({r["raw"] for r in rows}=={p.name for p in d.glob("*.csv.gz")},"raw files")
    for row, exp in zip(rows,expected):
        file = row["raw"]
        require(tuple(row[k] for k in ("round","position","server","case","concurrency"))==exp[:-1],file)
        require(row["app"]=="fast" and row["seconds"]>=exp[-1],file)
        times, errors = [], 0
        split = {k:[] for k in CASES}
        with gzip.open(d/file,"rt") as src:
            data=csv.reader(src)
            require(next(data)==["start_us","case","duration_us","status"],file)
            for start,case,latency,status in data:
                require(int(start)>=0 and int(latency)>=0 and row["case"] in ("mixed",case),file)
                if status=="200":
                    times.append(int(latency))
                    split[case].append(int(latency))
                else:
                    errors += 1
        require(len(times)==row["success"] and row["errors"]==errors,file)
        require(abs(len(times)/row["seconds"]-row["rps"])<.01,file)
        def p99(values):
            return sorted(values)[math.ceil(.99*len(values))-1]/1000
        require(p99(times)==row["p99_ms"],file)
        if row["case"]=="mixed":
            require(all(split.values()),file)
            row["by_route"] = [p99(split[c]) for c in CASES]
    return rows


def center(rows):
    return {**{k:median(r[k] for r in rows) for k in
            ("rps","p99_ms","cpu_pct","client_cpu_pct","rss_mib","startup_ms")},
            "errors":sum(r["errors"] for r in rows)}


def beats(p,*others,allow_tie=False):
    return not p["errors"] and all(not q["errors"] and p["p99_ms"]<=q["p99_ms"] and
        (p["rps"]>=q["rps"] if allow_tie else p["rps"]>q["rps"]) for q in others)


def outcome(group):
    p,a2,a3,u,g,_ = group
    return [beats(p,a2,allow_tie=True),beats(p,a3),beats(p,u,g)]


def observation(row):
    return f"{row['rps']:,.0f} @ {row['p99_ms']:.3f}"


def paired(lines, rows, title):
    lines.extend([f"## {title}", ""])
    by_load,individual,resources,change,components=[],[],[],[],[]
    for n in LEVELS:
        series = [[r for r in rows if r["concurrency"]==n and r["server"]==s] for s in ORDER]
        groups = list(zip(*series))
        typical = [center(seq) for seq in series]
        counts = [sum(vals) for vals in zip(*(outcome(g) for g in groups))]
        if n==64:
            lines.extend(["### Primary result at 64 clients",""])
            table(lines,["Comparison","Median rule met","Paired rounds meeting rule"],[
                [key,"Yes" if flag else "No",f"{count}/6"] for key,flag,count in
                zip(["Recover alpha 2","Beat alpha 3","Beat Uvicorn and Granian together"],outcome(typical),counts)])
            for name,seq,stats in zip(TITLES,series,typical):
                speeds=[r["rps"] for r in seq]
                tails=[r["p99_ms"] for r in seq]
                resources.append([name,f"{stats['rps']:,.1f}",f"{min(speeds):,.0f}–{max(speeds):,.0f}",
                                  f"{stats['p99_ms']:.3f}",f"{min(tails):.3f}–{max(tails):.3f}",
                                  f"{stats['cpu_pct']:.1f}",f"{stats['client_cpu_pct']:.1f}",
                                  f"{stats['rss_mib']:.1f}",f"{stats['startup_ms']:.1f}"])
                components.append([name,*[f"{median(col):.3f}" for col in zip(*(r["by_route"] for r in seq))]])
            p=typical[0]
            for name,base,seq in zip(TITLES[1:],typical[1:],series[1:]):
                change.append([name,f"{p['rps']/base['rps']-1:+.2%}",f"{p['p99_ms']-base['p99_ms']:+.3f}",
                               f"{sum(beats(a,b) for a,b in zip(series[0],seq))}/6",
                               f"{sum(beats(b,a) for a,b in zip(series[0],seq))}/6"])
        by_load.append([n,*map(observation,typical),f"{counts[2]}/6"])
        for i,group in enumerate(groups,1):
            individual.append([n,i,*map(observation,group),*["Yes" if b else "No" for b in outcome(group)]])
    table(lines,["Server","Req/s","Range","p99 ms","Range ms","CPU %","Client CPU %","RSS MiB","Start ms"],resources)
    lines.extend(["Changes below compare the candidate with each server. Positive p99 changes are regressions. "
                  "Wins and losses compare paired rounds. Some rounds trade latency for throughput.", ""])
    table(lines,["Against","Rate Δ","p99 Δ ms","Wins","Losses"],change)
    lines.extend(["### Mixed traffic by client count",""])
    table(lines,["Clients",*TITLES,"Wins vs both"],by_load)
    lines.extend(["### Route p99 within the 64-client mix","","Median per-route p99 in ms. "
                  "These percentiles cannot be added to obtain the overall p99.",""])
    table(lines,["Server","JSON","64 KiB upload","Streaming","10 ms delay"],components)
    lines.extend(["<details><summary>All six rounds at each load</summary>",""])
    table(lines,["Clients","Round",*TITLES,"Recover a2","Beat a3","Beat both"],individual)
    lines.extend(["</details>",""])


def confirmation(lines, rows):
    sequences = [[r for r in rows if r["server"]==name] for name in ORDER[:3]]
    typical = [center(seq) for seq in sequences]
    lines.extend(["## Longer local check · 64 clients", "",
                  "After seeing the initial host differences, we ran an additional study of the three Pulse "
                  "builds in all six orders with ten-second windows. This check is reported separately. "
                  "It does not replace either primary comparison.", ""])
    summary = []
    for name,ref,seq in zip(TITLES[1:3],typical[1:],sequences[1:]):
        p=typical[0]
        tie=name=="Alpha 2"
        count=sum(beats(a,b,allow_tie=tie) for a,b in zip(sequences[0],seq))
        summary.append([name, f"{p['rps']/ref['rps']-1:+.2%}",
                        f"{p['p99_ms']-ref['p99_ms']:+.3f}",
                        "Yes" if beats(p,ref,allow_tie=tie) else "No", f"{count}/6"])
    table(lines,["Against","Rate Δ","p99 Δ ms","Median rule met","Paired rounds"],summary)
    detail = [[i,*map(observation,group)] for i,group in enumerate(zip(*sequences),1)]
    table(lines,["Round",*TITLES[:3]],detail+[["Median",*map(observation,typical)]])


def profile(lines):
    columns = {"2":"Incoming data","41":"Request header","11/http.response.start":"Response start",
               "11/http.response.body/more":"Nonfinal body","11/http.response.body":"Final body",
               "12":"Task completion"}
    result = []
    for s in ("a2","a3","candidate"):
        folder = ROOT/f"profile-{s}"
        run = json.loads((folder/"run.json").read_text())
        ops = json.loads((folder/"dispatch.json").read_text())["operations"]
        require(run["errors"]==0 and run["concurrency"]==64, "profile")
        result.append([s,*[f"{ops[k][2]/run['success']/1000:.2f}" for k in columns]])
    lines += ["## Dispatch diagnostics", "",
              "Local probes, microseconds per validated request excluding nested dispatch intervals. "
              "Application work that runs inline is counted in incoming data. Deferring it moves it outside "
              "that interval. These numbers are not an estimate of total CPU saved.", ""]
    table(lines,["Build",*columns.values()],result)


def publish(trials):
    """Generate the public comparison from the same validated observations."""
    project = ROOT.parents[1]
    medians, views = {}, []
    labels = {"mixed":"Mixed traffic","json":"JSON","upload":"64 KiB upload",
              "stream":"Streaming","delay":"Delayed I/O"}
    for study, rows in trials.items():
        names = ORDER[:3] if study=="confirm" else ORDER
        for case in (CASES if study=="components" else ("mixed",)):
            for n in ((64,) if study=="confirm" else LEVELS):
                samples = [[r for r in rows if r["case"]==case and r["concurrency"]==n
                            and r["server"]==name] for name in names]
                groups = list(zip(*samples))
                if len(groups)>1:
                    stats = [center(items) for items in samples]
                    groups.insert(0,stats)
                    if study in ("hosted","local") and n==64:
                        medians[study] = stats
                for rep,group in enumerate(groups):
                    views.append(dict(study=study,route=labels[case],clients=n,round=rep,
                                      scores=[[r["rps"],r["p99_ms"],n,r["errors"]] for r in group]))
    require(len(views)==61 and sum(len(r["scores"]) for r in views)==345,"public views")
    (project/"site/results.json").write_text(
        "[\n"+",\n".join(json.dumps(r,separators=(",",":")) for r in views)+"\n]\n",
        encoding="utf8",newline="\n")
    rows=[]
    for i,name in enumerate(("Pulse a4","Pulse a2","Pulse a3","Uvicorn","Granian","Hypercorn")):
        cells=[name]
        for host in ("hosted","local"):
            point=medians[host][i]
            cells.extend([f"{point['rps']:,.1f}",f"{point['p99_ms']:.3f}"])
        rows.append(cells)
    block=[]
    table(block,["Server","GitHub req/s","GitHub p99 ms","Local req/s","Local p99 ms"],rows)
    readme=project/"README.md"
    before,start,rest=readme.read_text(encoding="utf8").partition("<!-- mixed64:start -->")
    _,end,after=rest.partition("<!-- mixed64:end -->")
    require(start and end,"missing README table markers")
    readme.write_text(before+start+"\n\n"+"\n".join(block)+"\n"+end+after,encoding="utf8",newline="\n")


def main():
    trials = {k:load(k) for k in ("hosted","local","components","confirm")}
    lines = ["# FastAPI mixed traffic at 64 clients", "",
             "Each rate is **valid requests/s @ observed p99 in milliseconds**. Each median is calculated "
             "separately across six rounds. The paired columns count outcomes measured in the same round. "
             "Recovery means at least alpha 2 throughput at no higher p99. A win requires higher throughput "
             "at no higher p99 with zero errors. Both refers to Uvicorn and Granian. "
             "[Methods and limits](README.md) · [All points](points.csv)", ""]
    counts=[]
    fields = ["host","round","position","server","case","concurrency","seconds","success","errors",
              "error_pct","rps","p99_ms","cpu_pct","client_cpu_pct","rss_mib","startup_ms","raw"]
    with (ROOT/"points.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f,fieldnames=fields,lineterminator="\n",extrasaction="ignore")
        writer.writeheader()
        for study,rows in trials.items():
            errors=sum(r["errors"] for r in rows)
            total=errors+sum(r["success"] for r in rows)
            counts.append([f"[{study}]({study}/points.jsonl)",len(rows),f"{total:,}",errors,f"{100*errors/total:.5f}%"])
            for r in rows:
                writer.writerow({**r,"host":study,"error_pct":100*r["errors"]/(r["success"]+r["errors"]),
                                 "raw":study+"/"+r["raw"]})
    table(lines,["Study","Points","Requests","Errors","Error rate"],counts)
    render(trials,ORDER,TITLES,ROOT/"rounds.svg")
    lines += ["![FastAPI mixed throughput and latency with every round](rounds.svg)", ""]
    paired(lines,trials["hosted"],"GitHub runner")
    paired(lines,trials["local"],"Local WSL2 host")
    confirmation(lines,trials["confirm"])
    lines += ["## Individual routes · local WSL2 host", "",
              "One two-second observation at each client count, separate from mixed traffic.", ""]
    result = []
    for case in CASES:
        for n in LEVELS:
            row = [next(r for r in trials["components"] if r["case"]==case and
                        r["concurrency"]==n and r["server"]==s) for s in ORDER]
            result.append([case,n,*map(observation,row)])
    table(lines,["Case","Clients",*TITLES],result)
    profile(lines)
    soak=json.loads((ROOT/"soak.json").read_text())
    require(soak["clients"]==64 and soak["seconds"]==120 and soak["valid"]>0,"soak")
    lines += ["## Soak", "", f"The [separate 120-second soak](soak.json) with 64 clients completed "
              f"{soak['valid']:,} valid mixed requests. The last sample recorded "
              f"{soak['samples'][-1][3]} open file descriptors. It is excluded from the load tables.", ""]
    (ROOT/"RESULTS.md").write_text("\n".join(lines),encoding="utf8",newline="\n")
    publish(trials)
    print("\n".join(lines[:32]))


if __name__=="__main__":
    main()
