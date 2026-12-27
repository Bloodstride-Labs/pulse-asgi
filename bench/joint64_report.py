"""Verify all timed responses, then derive host-specific and paired results."""
import csv
import json
from pathlib import Path
from statistics import median

from .mixed64_report import CASES, LEVELS, beats, center, load, observation, require, table
from .mixed64_plot import render

ROOT = Path(__file__).with_name("joint64")
ORDER = ("candidate","a3","a4","uvicorn","granian","hypercorn")
TITLES = ("Candidate","Alpha 3","Alpha 4","Uvicorn","Granian","Hypercorn")
VERSIONS = ("0.1.0a5.dev0","0.1.0a3","0.1.0a4")


def check_study(folder):
    meta = json.loads((ROOT/folder/"environment.json").read_text())
    require(not (set(meta["client_cpus"]) & set(meta["siblings"])), "SMT overlap")
    require(meta["warmup"]=="1 s mixed, 64 clients", "warmup differs")
    return load(folder,ROOT,ORDER,VERSIONS)


def strict(group):
    candidate,alpha3,_,uvicorn,granian,_ = group
    return beats(candidate,alpha3,uvicorn,granian)


def load_groups(rows,n):
    index = {(r["round"],r["server"]):r for r in rows if r["concurrency"]==n}
    groups = [[index[i,name] for name in ORDER] for i in range(1,7)]
    return groups,[center(seq) for seq in zip(*groups)]


def rates(rows):
    return [observation(row) for row in rows]


def summarize(lines, rows, host):
    lines += [f"## {host}",""]
    groups,stats = load_groups(rows,64)
    p = stats[0]
    head = "passed" if strict(stats) else "missed"
    lines += [f"At 64 clients the candidate **{head}** the three-way median rule. "
              f"It met the rule in **{sum(map(strict,groups))}/6 paired rounds**.",""]
    metrics,comparisons,routes=[],[],[]
    for i,(name,r,seq) in enumerate(zip(TITLES,stats,zip(*groups))):
        speeds = [s["rps"] for s in seq]
        tails = [s["p99_ms"] for s in seq]
        metrics.append([name,f"{r['rps']:,.1f}",f"{min(speeds):,.0f}–{max(speeds):,.0f}",
                        f"{r['p99_ms']:.3f}",f"{min(tails):.3f}–{max(tails):.3f}",
                        f"{r['cpu_pct']:.1f}",f"{r['client_cpu_pct']:.1f}",f"{r['rss_mib']:.1f}",
                        f"{r['startup_ms']:.1f}"])
        if i:
            comparisons.append([name,f"{p['rps']/r['rps']-1:+.2%}",f"{p['p99_ms']-r['p99_ms']:+.3f}",
                                "Yes" if beats(p,r) else "No",f"{sum(beats(g[0],g[i]) for g in groups)}/6",
                                f"{sum(beats(g[i],g[0]) for g in groups)}/6"])
        routes.append([name,*[f"{median(metric):.3f}" for metric in zip(*(s["by_route"] for s in seq))]])
    table(lines,["Server","Req/s","Range","p99 ms","Range ms","CPU %","Client %","RSS MiB","Start ms"],metrics)
    lines += ["Positive latency changes are regressions. Wins and losses are paired within the same round. "
              "A tradeoff counts as neither.",""]
    table(lines,["Against","Rate Δ","p99 Δ ms","Median win","Paired wins","Paired losses"],comparisons)
    lines += ["### Median per-route p99 within the mix at 64 clients","",
              "Each entry is the median of six per-route p99s in milliseconds. These cannot be added to derive overall latency.",""]
    table(lines,["Server","JSON","64 KiB upload","Streaming","10 ms delay"],routes)
    details,levels=[],[]
    for n in LEVELS:
        paired,typical=load_groups(rows,n)
        levels.append([n,*rates(typical),"Yes" if strict(typical) else "No",
                       f"{sum(map(strict,paired))}/6"])
        for i,group in enumerate(paired,1):
            details.append([n,i,*rates(group),"Yes" if strict(group) else "No"])
    lines += ["### Medians at each load","","Each entry is valid requests/s @ p99 milliseconds.",""]
    table(lines,["Clients",*TITLES,"Strict win","Paired wins"],levels)
    lines += ["<details><summary>Every individual round at each client count</summary>",""]
    table(lines,["Clients","Round",*TITLES,"Strict win"],details)
    lines += ["</details>",""]


def diagnostics(lines):
    lines += ["## Separate local diagnostic profiles","",
              "These are the published controls, the rejected TCP coalescing pilot (burst) and the direct "
              "candidate, plus a separate probe of the shared-flush candidate (grouped). The per-connection "
              "buffer experiment has timing windows but no instrumented probe.", "",
              "Wall-clock microseconds inside dispatch per verified mixed request. Nested dispatch intervals "
              "are subtracted. Inline application work is included in the incoming data bucket. Profiles are "
              "instrumented and excluded from the comparison.",""]
    result=[]
    for name in ("a3","a4","burst","candidate","grouped"):
        path=ROOT/f"profile-{name}"
        row=json.loads((path/"run.json").read_text())
        events=json.loads((path/"dispatch.json").read_text())["operations"]
        require(row["concurrency"]==64 and row["case"]=="mixed" and not row["errors"],"profile")
        times=[events[op][2]/row["success"]/1000 for op in ("2","41","11/http.response.start",
               "11/http.response.body/more","11/http.response.body","12")]
        result.append([f"[{name}]({path.name}/dispatch.json)",row["success"],*[f"{x:.2f}" for x in times]])
    table(lines,["Build","Responses","Incoming","Header","Start","Nonfinal sends","Final send","Done"],result)


def publish(studies):
    """Regenerate the public table and every interactive view from verified windows."""
    project = ROOT.parents[1]
    views = []
    primary = {}
    names = {"json":"JSON", "upload":"64 KiB upload", "stream":"Streaming", "delay":"Delayed I/O"}

    def add(key, route, clients, rep, rows):
        scores = [[r["rps"],r["p99_ms"],clients,r["errors"]] for r in rows]
        views.append(dict(study=key,route=route,clients=clients,round=rep,scores=scores))

    for key, rows in studies.items():
        if key=="components":
            for case in CASES:
                for n in LEVELS:
                    group=[next(r for r in rows if r["case"]==case and r["concurrency"]==n
                                and r["server"]==server) for server in ORDER]
                    add(key,names[case],n,0,group)
            continue
        for n in LEVELS:
            rounds, stats = load_groups(rows,n)
            add(key,"Mixed traffic",n,0,stats)
            for i,group in enumerate(rounds,1):
                add(key,"Mixed traffic",n,i,group)
            if n==64 and key.startswith("grouped-"):
                require(len(rounds)==6, "incomplete release comparison")
                primary[key]=stats

    require(len(views)==159 and all(len(v["scores"])==6 for v in views),"chart coverage")
    (project/"site/results.json").write_text(
        "[\n"+",\n".join(json.dumps(v,separators=(",",":")) for v in views)+"\n]\n",
        encoding="utf8",newline="\n")
    body=[]
    for i,title in enumerate(("Pulse a5","Pulse a3","Pulse a4",*TITLES[3:])):
        cells=[title]
        for key in ("grouped-hosted","grouped-local"):
            stat=primary[key][i]
            cells.extend([f"{stat['rps']:,.1f}",f"{stat['p99_ms']:.3f}"])
        body.append(cells)
    lines=[]
    table(lines,["Server","GitHub req/s","GitHub p99 ms","Local req/s","Local p99 ms"],body)
    readme=project/"README.md"
    before,start,rest=readme.read_text(encoding="utf8").partition("<!-- joint64:start -->")
    _,end,after=rest.partition("<!-- joint64:end -->")
    require(start and end,"missing README markers")
    readme.write_text(before+start+"\n\n"+"\n".join(lines)+"\n"+end+after,encoding="utf8",newline="\n")


def main():
    studies={key:check_study(key) for key in
             ("hosted","local","components","second-hosted","second-local","replay-local",
              "grouped-hosted","grouped-local")}
    for prefix in ("","second-","grouped-"):
        a=json.loads((ROOT/(prefix+"hosted")/"environment.json").read_text())
        b=json.loads((ROOT/(prefix+"local")/"environment.json").read_text())
        require(a["schedule"]==b["schedule"] and a["windows"]==b["windows"],"schedule mismatch")
        require(a["sources"]==b["sources"] and a["commands"]==b["commands"],"source mismatch")
        for key in ("a3","a4"):
            require(a["wheels"][key]==b["wheels"][key],"release control mismatch")
    b=json.loads((ROOT/"second-local"/"environment.json").read_text())
    c=json.loads((ROOT/"replay-local"/"environment.json").read_text())
    require(b==c,"replacement run used a different environment")
    lines=["# FastAPI mixed traffic against alpha 3, Uvicorn and Granian","",
           "The primary comparison is at **64 clients**. The candidate must have higher throughput at equal "
           "or lower p99 than **each** of the three named rivals, with zero errors. Alpha 4 and Hypercorn are "
           "additional controls. Medians of six rates and six p99s are separate statistics. A paired win "
           "requires all conditions within a single round. Comparisons use unrounded data.","",
           "[Methods, limitations and source](README.md) · [All measured windows](points.csv)",""]
    counts=[]
    fields=["study","round","position","server","case","concurrency","seconds","success","errors",
            "error_pct","rps","p99_ms","cpu_pct","client_cpu_pct","rss_mib","startup_ms","raw"]
    with (ROOT/"points.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f,fieldnames=fields,lineterminator="\n",extrasaction="ignore")
        writer.writeheader()
        for key,rows in studies.items():
            total=sum(r["success"]+r["errors"] for r in rows)
            errors=sum(r["errors"] for r in rows)
            counts.append([f"[{key}]({key}/points.jsonl)",len(rows),f"{total:,}",errors,f"{100*errors/total:.5f}%"])
            for r in rows:
                writer.writerow({**r,"study":key,"error_pct":100*r["errors"]/(r["success"]+r["errors"]),
                                 "raw":key+"/"+r["raw"]})
    table(lines,["Study","Windows","Requests","Errors","Error rate"],counts)
    lines += ["## 64-client decision table", "",
              "All three comparisons must pass on both hosts for an implementation to qualify. "
              "The excluded local run overlapped a soak for part of its first two rounds. "
              "The complete six-round rerun uses the same wheels and order. No individual window was swapped.", ""]
    decision=[]
    for name,label in [("hosted","Direct · hosted"),("local","Direct · local"),
                       ("second-hosted","Connection buffer · hosted"),("second-local","Connection buffer · excluded"),
                       ("replay-local","Connection buffer · local rerun"),("grouped-hosted","Shared flush · hosted"),
                       ("grouped-local","Shared flush · local")]:
        rounds,stats=load_groups(studies[name],64)
        result="Excluded" if name=="second-local" else ("Pass" if strict(stats) else "Miss")
        decision.append([label,*rates(stats)[:2],*rates(stats)[3:5],result,
                         f"{sum(map(strict,rounds))}/6"])
    table(lines,["Build and host","Candidate","Alpha 3","Uvicorn","Granian","Median rule","Paired wins"],decision)
    lines += ["## Primary study · direct writes",""]
    render(studies,ORDER,TITLES,ROOT/"rounds.svg")
    lines += ["![Every 64-client observation and the medians on each machine](rounds.svg)",""]
    summarize(lines,studies["hosted"],"Direct writes · GitHub runner")
    summarize(lines,studies["local"],"Direct writes · local WSL2 host")
    lines += ["## Separate local route checks","","One two-second window per server, route and client count. "
              "These single observations are not six-round comparisons.",""]
    results=[]
    for case in CASES:
        for n in LEVELS:
            group=[next(r for r in studies["components"] if r["case"]==case and
                        r["concurrency"]==n and r["server"]==s) for s in ORDER]
            results.append([case,n,*rates(group),"Yes" if strict(group) else "No"])
    table(lines,["Route","Clients",*TITLES,"Strict win"],results)
    second = {"hosted":studies["second-hosted"],"local":studies["replay-local"]}
    render(second,ORDER,TITLES,ROOT/"second.svg")
    lines += ["## Buffered follow-up", "",
              "The next two sections compare a separate bounded-buffer experiment against the same controls. "
              "These are new runs, with a new GitHub runner, so compare each candidate with its own controls. "
              "Never pool the two experiments. The first candidate's figures above are unchanged.", ""]
    lines += ["![Buffered follow-up, all observations](second.svg)", ""]
    summarize(lines,second["hosted"],"Buffered writes · GitHub runner")
    summarize(lines,second["local"],"Buffered writes · local WSL2 rerun")
    lines += ["## Excluded local run", "",
              "**Confounded by another process on the same machine.** A direct-build soak overlapped parts "
              "of the first two rounds. This table is preserved for audit and excluded from selection.", ""]
    summarize(lines,studies["second-local"],"Per-connection buffer · excluded local observations")
    grouped = {k:studies["grouped-"+k] for k in ("hosted","local")}
    render(grouped,ORDER,TITLES,ROOT/"grouped.svg")
    lines += ["## Shared flush follow-up","",
              "One scheduled flush services the worker’s active connection buffers. These rounds use the "
              "same test design with fresh controls. They are independent of the direct and per-connection trials.","",
              "![Shared flush follow-up](grouped.svg)",""]
    summarize(lines,grouped["hosted"],"Shared flush · GitHub runner")
    summarize(lines,grouped["local"],"Shared flush · local WSL2 host")
    diagnostics(lines)
    trace=json.loads((ROOT/"direct-soak.json").read_text())
    require(trace["seconds"]==120 and trace["clients"]==64 and trace["valid"]>0,"direct soak")
    lines += ["## Direct-build soak", "", f"The [separate stability check](direct-soak.json) recorded "
              f"{trace['valid']:,} valid responses over 120 seconds at 64 clients. It is excluded from the timed "
              "benchmark totals. The table above discloses the overlap with the first buffered local run.", ""]
    final=json.loads((ROOT/"shared-soak.json").read_text())
    require(final["seconds"]==120 and final["clients"]==64 and final["valid"]>0,"shared soak")
    lines += ["## Retained shared-flush build · soak", "",
              f"The [independent two-minute check](shared-soak.json) completed {final['valid']:,} valid responses "
              f"with 64 clients. The last sample recorded {final['samples'][-1][3]} open descriptors. "
              "It ran after the benchmarks and is excluded from the timed comparison.", ""]
    (ROOT/"RESULTS.md").write_text("\n".join(lines),encoding="utf8",newline="\n")
    publish(studies)
    print("\n".join(lines[:30]))


if __name__=="__main__":
    main()
