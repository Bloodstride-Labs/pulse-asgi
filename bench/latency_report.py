"""Validate and report the scheduling experiments using the original raw-record checks."""
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import median

from .scheduling_plot import draw_focus

from .verify_optimization import (APPS, CASES, SERVERS, best, candidates, label, observation,
                                  points, require, table)

ROOT = Path(__file__).with_name("scheduling")
FOCUS = [("star", "delay"), ("fast", "delay"), ("fast", "mixed")]
COLUMNS = ["Pulse", "Uvicorn", "Granian", "Hypercorn"]
REPEATED = (*SERVERS, "alpha2")
LOADS = [16, 32, 64]


def direction(rows):
    p, u, g = rows[:3]
    if any(r["errors"] for r in rows):
        return "Errors"
    if all(p["rps"] > r["rps"] and p["p99_ms"] <= r["p99_ms"] for r in (u,g)):
        return "Ahead"
    if all(p["rps"] < r["rps"] and p["p99_ms"] >= r["p99_ms"] for r in (u,g)):
        return "Behind"
    return "Split"


def delta(row, ref):
    if row is None or ref is None:
        return "—"
    return f"{row['rps']/ref['rps']-1:+.1%} / {row['p99_ms']-ref['p99_ms']:+.2f} ms"


def med(rows):
    # These two medians may come from different rounds.
    return dict(rps=median(r["rps"] for r in rows),p99_ms=median(r["p99_ms"] for r in rows),
                errors=sum(r["errors"] for r in rows))


def raw_summary(trials, lines):
    counts = []
    fields = ["study","round","server","app","case","concurrency","seconds","success","errors",
              "error_pct","rps","p99_ms","cpu_pct","rss_mib","startup_ms","raw"]
    with (ROOT/"points.csv").open("w",newline="",encoding="utf8") as out:
        writer = csv.DictWriter(out,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        for name,rows in trials.items():
            count = sum(r["success"]+r["errors"] for r in rows)
            errors = sum(r["errors"] for r in rows)
            counts.append([f"[{name}]({name}/points.jsonl)",len(rows),f"{count:,}",errors,
                           f"{100*errors/count:.5f}%",sum(r["p99_ms"]>30 for r in rows)])
            for r in rows:
                writer.writerow({**r,"study":name,"raw":name+"/"+r["raw"],
                                 "error_pct":100*r["errors"]/(r["success"]+r["errors"])})
    table(lines,["Study","Points","Requests","Errors","Error rate","p99 > 30 ms"],counts)


def repeat_summary(rows, lines):
    index = {(r["app"],r["case"],r["concurrency"],r["round"],r["server"]): r for r in rows}
    require(len(rows)==len(index)==135,"repeated trials incomplete")
    summary, rounds, figure = [], [], []
    for app,case in FOCUS:
        for n in LOADS:
            group = [[index[app,case,n,i,k] for k in REPEATED] for i in range(1,4)]
            group_medians = [med(series) for series in zip(*group)]
            pulse, control = group_medians[0], group_medians[-1]
            figure.append((label(app,case),n,group_medians,direction(group_medians)))
            wins = sum(direction(one)=="Ahead" for one in group)
            summary.append([label(app,case), n, *map(observation,group_medians), delta(pulse,control),
                            direction(group_medians), f"{wins}/3"])
            for i,one in enumerate(group,1):
                rounds.append([label(app,case),n,i,*map(observation,one),direction(one)])
    draw_focus(figure,ROOT/'focus.svg')
    wins = sum(r[-2]=="Ahead" for r in summary)
    beaten = sum(r[-2]=="Behind" for r in summary)
    lines += ["## Repeated focus trials · GitHub runner", "",
              f"Pulse beat Uvicorn and Granian on both metrics in **{wins}/9** median comparisons. "
              f"Both rivals beat Pulse in **{beaten}/9**. "
              f"Pulse met the strict rule in **{sum(r[-1]=='Ahead' for r in rounds)}/27** individual rounds.", "",
              "![Throughput and p99 changes at each client count](focus.svg)", "",
              "At each client count we took the median of three rates and the median of three p99s separately. "
              "These need not come from the same round. Δ vs a2 gives the change in throughput and p99. "
              "Positive latency changes mean slower tails. Round wins use simultaneous comparisons within a round.", ""]
    table(lines,["Route","Clients",*COLUMNS,"Alpha 2","Δ vs a2","vs both","Round wins"],summary)
    lines += ["<details><summary>Every round, including losses</summary>",""]
    table(lines,["Route","Clients","Round",*COLUMNS,"Alpha 2","vs both"],rounds)
    lines += ["</details>",""]


def components(rows, lines):
    split = []
    for n in LOADS:
        for server in REPEATED:
            three = [r for r in rows if r["case"]=="mixed" and r["concurrency"]==n and r["server"]==server]
            latencies = []
            for r in three:
                times = {key:[] for key in CASES[:-1]}
                with gzip.open(ROOT/"repeat"/r["raw"],"rt") as file:
                    for item in csv.DictReader(file):
                        if item["status"]=="200":
                            times[item["case"]].append(int(item["duration_us"]))
                latencies.append([sorted(t)[math.ceil(.99*len(t))-1]/1000 for t in times.values()])
            split.append([n,server,*[f"{median(col):.3f}" for col in zip(*latencies)]])
    lines += ["### What took time inside FastAPI mixed traffic", "",
              "Median of the three per-route p99s in milliseconds, calculated from valid responses within "
              "each mixed window. These values cannot be added or averaged to obtain the overall p99.", ""]
    table(lines,["Clients","Server","JSON","Upload","Stream","Delayed I/O"],split)


def stream_summary(rows, lines):
    names = ("original","pulse","alpha2","uvicorn","granian","hypercorn")
    key = {(r["server"],r["concurrency"],r["round"]):r for r in rows}
    require(len(rows)==len(key)==90 and all(r["app"]=="fast" and r["case"]=="mixed" for r in rows),
            "incomplete streaming experiment")
    outcomes, wins, detail = [], [], []
    for n in LOADS:
        runs = [[key[s,n,i] for s in names] for i in range(1,6)]
        samples = [med(series) for series in zip(*runs)]
        original, variant, control, uvicorn, granian, hypercorn = samples
        if (variant["rps"]>original["rps"] and variant["p99_ms"]<=original["p99_ms"] and
                not (variant["errors"] or original["errors"])):
            wins.append(n)
        outcomes.append([n,*map(observation,samples),delta(variant,original),
                         direction([original,uvicorn,granian,hypercorn]),
                         direction([variant,uvicorn,granian,hypercorn])])
        detail.extend([[n,i,*map(observation,one)] for i,one in enumerate(runs,1)])
    decision = "met" if len(wins)>=2 and 64 in wins else "did not meet"
    lines += ["## Follow-up on FastAPI mixed traffic · separate GitHub runner", "",
              "Five rounds compared the scheduling candidate against a variant that formats intermediate "
              "HTTP chunks directly. Each rate and p99 is a separate median. Δ compares the variant to the "
              "scheduling candidate. The two final columns compare each build to Uvicorn and Granian.", "",
              f"The variant {decision} the predeclared retention criterion. It improved throughput at no "
              f"higher p99 versus the scheduling candidate at {len(wins)} of three loads "
              f"({', '.join(map(str,wins)) or 'none'}). The rule required 64 clients and at least one other load.", ""]
    headers = ["Clients","Candidate","Variant","Alpha 2","Uvicorn","Granian","Hypercorn"]
    table(lines,[*headers,"Δ vs candidate","Candidate vs both","Variant vs both"],outcomes)
    lines += ["<details><summary>All five rounds</summary>",""]
    table(lines,["Clients","Round",*headers[1:]],detail)
    lines += ["</details>",""]


def local_summary(trials, lines):
    fixed, budget, paired, resources = [], [], [], []
    for app in APPS:
        for case in CASES:
            nearest = [min(candidates(trials["matched"],app,case,k),
                           key=lambda r:abs(r["p99_ms"]-20)) for k in SERVERS]
            hits = [abs(r["p99_ms"]-20)<=2 and not r["errors"] for r in nearest]
            result = direction(nearest) if all(hits) else "Miss"
            paired.append([label(app,case),*[observation(r)+("" if h else " †")
                                              for r,h in zip(nearest,hits)],result])
            for r in nearest:
                resources.append([label(app,case),r["server"],r["concurrency"],f"{r['cpu_pct']:.1f}",
                                  f"{r['rss_mib']:.1f}",f"{r['startup_ms']:.1f}",f"[CSV](matched/{r['raw']})"])
            prev = best(trials["control"],app,case,"pulse")
            peaks = [best(trials["sweep"],app,case,k) for k in SERVERS]
            budget.append([label(app,case),*map(observation,peaks),observation(prev),delta(peaks[0],prev)])
            for n in (1,4,*LOADS):
                same = [next(r for r in candidates(trials["sweep"],app,case,k) if r["concurrency"]==n)
                        for k in SERVERS]
                old = next(r for r in candidates(trials["control"],app,case,"pulse") if r["concurrency"]==n)
                fixed.append([label(app,case),n,*map(observation,same),observation(old),delta(same[0],old),direction(same)])
    hits = sum(r[-1]!="Miss" for r in paired)
    lines += ["## Near 20 ms p99 · local WSL2 host", "",
              f"**{sum(r[-1]=='Ahead' for r in paired)}/{hits}** qualifying rows met the strict rule. "
              "Each entry is the sample nearest 20 ms for that server. A † marks a miss outside "
              "18–22 ms or a response error. A miss excludes the row. All attempts remain in the raw data.", ""]
    table(lines,["Route",*COLUMNS,"vs both"],paired)
    lines += ["## Fixed concurrency · local WSL2 host", "",
              f"Pulse led both on **{sum(r[-1]=='Ahead' for r in fixed)}/50** observations. "
              f"Both led Pulse on **{sum(r[-1]=='Behind' for r in fixed)}/50**. "
              "This uses every client count irrespective of latency budget. The alpha 2 control ran separately.", ""]
    table(lines,["Route","Clients",*COLUMNS,"Alpha 2","Δ vs a2","vs both"],fixed)
    lines += ["## Shared 30 ms ceiling · local WSL2 host", "",
              "Highest measured throughput at zero errors and p99 ≤ 30 ms. Entries can have different "
              "client counts and very different latencies. A dash means no qualifying sample.", ""]
    table(lines,["Route",*COLUMNS,"Alpha 2","Δ vs a2"],budget)
    lines += ["## Resources at the closest point", "",
              "Process-tree CPU as a percentage of one logical CPU, peak sampled RSS in MiB, "
              "and milliseconds from process launch through the first verified JSON response. "
              "The same launch can serve several windows.", ""]
    table(lines,["Route","Server","Clients","CPU %","RSS MiB","Startup ms","Samples"],resources)


def profiles(lines):
    values = []
    for app,case in FOCUS:
        row = [label(app,case)]
        for name in ("before","first-profile","after"):
            directory=ROOT/name
            info = next(r for r in map(json.loads,(directory/"runs.jsonl").read_text().splitlines())
                        if r["app"]==app and r["case"]==case)
            with (directory/f"{app}-{case}.csv").open() as f:
                seconds = sum(float(r["self_s"]) for r in csv.DictReader(f)
                              if "pulse_asgi._native.dispatch" in r["name"])
            require(info["errors"]==0 and seconds>0,"incomplete profile")
            row.append(f"{seconds*1e6/info['success']:.1f}")
        values.append(row)
    lines += ["## Dispatch profiles", "",
              "Microseconds of cProfile self time at the extension entry per successful request. "
              "This includes native operations Python cannot distinguish. Eager execution changes which calls "
              "nest under dispatch. Do not use these profiles as throughput rankings.", ""]
    table(lines,["Route","Alpha 2","Pilot","Candidate"],values)


def publish(trials):
    """Use the same server order and selection rules in the README and site."""
    root = ROOT.parents[1]
    catalog = []
    summary = []

    def add(study, app, case, n, rep, rows):
        require(all(rows), "missing public data")
        catalog.append(dict(study=study, route=label(app,case), clients=n, round=rep,
                            scores=[[r["rps"],r["p99_ms"],r.get("concurrency",n),r["errors"]]
                                    for r in rows]))

    # In the follow-up the original build is the released implementation.
    for name, routes, rounds, names in [
        ("repeat", FOCUS, 3, REPEATED),
        ("stream-check", [("fast","mixed")], 5,
         ("original","uvicorn","granian","hypercorn","alpha2","pulse"))
    ]:
        idx = {(r["app"],r["case"],r["concurrency"],r["round"],r["server"]):r
               for r in trials[name]}
        for app, case in routes:
            for n in LOADS:
                group = [[idx[app,case,n,i,k] for k in names] for i in range(1,rounds+1)]
                typical = [med(column) for column in zip(*group)]
                add(name,app,case,n,0,typical)
                for i,one in enumerate(group,1):
                    add(name,app,case,n,i,one)
                if name=="repeat":
                    wins = sum(direction(one)=="Ahead" for one in group)
                    summary.append([label(app,case),n,*map(observation,typical),
                                    direction(typical),f"{wins}/3"])

    for app in APPS:
        for case in CASES:
            closest = [min(candidates(trials["matched"],app,case,k),
                           key=lambda r:abs(r["p99_ms"]-20)) for k in SERVERS]
            add("target",app,case,0,0,closest)
            sets = [(trials["sweep"],k) for k in SERVERS]+[(trials["control"],"pulse")]
            add("ceiling",app,case,0,0,[best(rows,app,case,k) for rows,k in sets])
            for n in (1,4,*LOADS):
                add("loads",app,case,n,0,[next(r for r in candidates(rows,app,case,k)
                                               if r["concurrency"]==n) for rows,k in sets])

    require(len(catalog)==124,"unexpected chart count")
    (root/"site/results.json").write_text(
        "\n".join(["["]+[json.dumps(r,separators=(",",":"))+("," if i<len(catalog)-1 else "")
                         for i,r in enumerate(catalog)]+["]",""]),encoding="utf8",newline="\n")
    readme = root/"README.md"
    prefix, start, content = readme.read_text(encoding="utf8").partition("<!-- scheduling:start -->")
    _, end, suffix = content.partition("<!-- scheduling:end -->")
    require(start and end,"missing scheduling table markers")
    markdown = []
    table(markdown,["Route","Clients","Alpha 3","Uvicorn","Granian","Hypercorn","Alpha 2",
                    "vs both","Wins"],summary)
    readme.write_text(prefix+start+"\n\n"+"\n".join(markdown)+"\n"+end+suffix,
                      encoding="utf8",newline="\n")


def main():
    trials = {name:points(name,ROOT) for name in ("control","pilot","sweep","matched","repeat","stream-check")}
    lines = ["# Delayed I/O and mixed traffic", "",
             "Read each rate as **valid responses/s @ p99 milliseconds**. "
             "Ahead requires higher throughput and no higher p99 than **both** Uvicorn and Granian at zero errors. "
             "Behind means both rivals were faster at no higher p99. Split covers other outcomes. "
             "Hypercorn is included for reference. See [methods and limits](README.md) and [all points](points.csv).", ""]
    raw_summary(trials,lines)
    repeat_summary(trials["repeat"],lines)
    components(trials["repeat"],lines)
    stream_summary(trials["stream-check"],lines)
    local_summary(trials,lines)
    profiles(lines)
    soak = json.loads((ROOT/"soak.json").read_text())
    require(soak["clients"]==24 and soak["seconds"]==120 and soak["valid"]>0,"soak")
    lines += ["## Separate soak test", "",
              f"The [two-minute FastAPI mixed soak](soak.json) completed {soak['valid']:,} validated "
              f"responses with {soak['clients']} clients. The last sample recorded "
              f"{soak['samples'][-1][3]} open file descriptors. This local check of the scheduling "
              "candidate is excluded from the throughput comparisons.", ""]
    (ROOT/"RESULTS.md").write_text("\n".join(lines),encoding="utf8",newline="\n")
    publish(trials)
    print("\n".join(lines[:28]))


if __name__=="__main__":
    main()
