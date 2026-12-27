"""Generate the repeated-trial comparison from the same medians as the tables."""
from pathlib import Path


def draw_focus(groups, target: Path):
    dark = "#171c24"
    gray = "#52606d"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1170" height="790" viewBox="0 0 1170 790">',
        '<title>Scheduling candidate compared with three servers at the same client count</title>',
        '<desc>Each comparison shows throughput change and milliseconds saved at p99. Positive values favor the candidate. The final column marks a strict win against both Uvicorn and Granian.</desc>',
        '<rect width="1170" height="790" fill="#fbfaf8"/>',
        '<g font-family="Arial, Helvetica, sans-serif" font-variant-numeric="tabular-nums">'
    ]

    def text(x, y, value, size=17, color=dark, anchor="middle", weight=400):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{value}</text>')

    def value(x, y, number, formatted):
        bg, fg = ("#ddf1e9","#0b654f") if number >= 0 else ("#fbe4dc","#9c311f")
        svg.append(f'<rect x="{x-52}" y="{y-24}" rx="5" width="104" height="37" fill="{bg}"/>')
        text(x,y,formatted,17,fg,"middle",600)

    text(30,48,"Delayed I/O and mixed traffic",31,dark,"start",700)
    text(30,82,"Median of three rounds on one GitHub runner. Positive values favor the scheduling candidate.",18,gray,"start")
    text(30,160,"Workload",16,gray,"start")
    text(273,160,"Clients",16,gray)
    for i,other in enumerate(["vs alpha 2","vs Uvicorn","vs Granian"]):
        x=443+229*i
        text(x,129,other,19,dark,"middle",700)
        text(x-55,160,"Rate",15,gray)
        text(x+55,160,"ms saved",15,gray)
    text(1083,129,"Strict win",17,dark,"middle",700)
    text(1083,160,"vs both",15,gray)
    for i,(route,n,rows,direction) in enumerate(groups):
        y=206+54*i+(i//3)*14
        if i%3==0:
            svg.append(f'<path d="M30 {y-34} H1140" stroke="#bfbdba"/>')
            text(30,y,route.split(" / ")[0],19,dark,"start",700)
            text(30,y+25,route.split(" / ")[1],17,gray,"start")
        text(273,y,n,17)
        p=rows[0]
        for j,r in enumerate([rows[-1],rows[1],rows[2]]):
            x=443+229*j
            rate=p["rps"]/r["rps"]-1
            saved=r["p99_ms"]-p["p99_ms"]
            value(x-55,y,rate,f"{rate:+.1%}")
            value(x+55,y,saved,f"{saved:+.3f}")
        yes=direction=="Ahead"
        text(1083,y,"Yes" if yes else "No",18,"#0b654f" if yes else gray,"middle",700)
    text(30,727,"Rate is the change in valid responses/s. Time saved is the other server’s p99 minus Pulse p99 in milliseconds.",16,gray,"start")
    text(30,755,"A strict win requires higher throughput at no higher p99 than both Uvicorn and Granian, with no errors.",16,gray,"start")
    svg.append("</g></svg>")
    target.write_text("\n".join(svg)+"\n",encoding="utf8",newline="\n")
