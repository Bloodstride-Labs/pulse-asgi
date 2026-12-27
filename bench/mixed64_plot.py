"""Show all primary rounds and medians without combining different machines."""
from statistics import median
from math import ceil


def render(studies, names, titles, output):
    doc = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="880" viewBox="0 0 1160 880">',
        '<title>FastAPI mixed requests at 64 clients</title>',
        '<desc>All six observations and their medians. The two machines have independent scales.</desc>',
        '<rect width="1160" height="880" fill="#faf9f7"/>',
        '<g font-family="Arial, Helvetica, sans-serif" font-variant-numeric="tabular-nums">'
    ]

    def text(x,y,value,size=17,bold=False,anchor="start",color="#202126"):
        doc.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                   f'font-weight="{700 if bold else 400}" fill="{color}">{value}</text>')

    def line(x1,y1,x2,y2,color="#dad8d6",width=1):
        doc.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')

    text(33,47,"FastAPI mixed traffic at 64 clients",32,True)
    text(33,82,"Six balanced rounds on each host. Dots show all five-second windows. Diamonds show the median.",18)
    for i,(key,label) in enumerate((("hosted","GitHub runner"),("local","Local WSL2 host"))):
        rows=[r for r in studies[key] if r["concurrency"]==64]
        top=132+361*i
        text(33,top,label,21,True)
        line(33,top+14,1127,top+14)
        for j,(metric,title,unit) in enumerate((("rps","Valid requests/s   ·   higher is better",1000),
                                                 ("p99_ms","p99 ms   ·   lower is better",10))):
            x=202+j*474
            upper=ceil(max(r[metric] for r in rows)/unit)*unit
            text(x,top+48,title,17,True)
            for step in (0,.5,1):
                xpos=x+320*step
                line(xpos,top+81,xpos,top+310)
                text(xpos,top+72,f"{int(upper*step):,}",14,False,"middle","#646368")
            for index,(name,display) in enumerate(zip(names,titles)):
                values=[r[metric] for r in rows if r["server"]==name]
                mid=median(values)
                y=top+100+38*index
                color="#d13622" if index==0 else "#425b73"
                if j==0:
                    text(33,y+6,display,17,True,color=color)
                def at(v):
                    return round(x+320*v/upper,2)
                line(at(min(values)),y,at(max(values)),y,color,1.4)
                for v in values:
                    doc.append(f'<circle cx="{at(v)}" cy="{y}" r="3.7" fill="#faf9f7" stroke="{color}" stroke-width="1.5"/>')
                doc.append(f'<path d="M{at(mid)} {y-8}l8 8-8 8-8-8z" fill="{color}" stroke="#faf9f7" stroke-width="1.2"/>')
                text(x+441,y+6,f"{mid:,.1f}" if not j else f"{mid:.3f}",17,True,"end",color)
    text(33,852,"The client and server ran on separate cores. Read each host on its own scale. Each metric has its own median.",16)
    doc.append("</g></svg>")
    output.write_text("\n".join(doc)+"\n",encoding="utf8",newline="\n")
