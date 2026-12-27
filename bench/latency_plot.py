"""Plot all 200 sweep points. No smoothing, interpolation or extrapolation."""
from math import ceil
from xml.sax.saxutils import escape

COLORS = {"pulse":"#ec422e","uvicorn":"#3477dc","granian":"#00866d","hypercorn":"#9466b9"}
LEVELS = [1,4,16,32,64]


def render(rows, target):
    doc = ['<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="1340" viewBox="0 0 1240 1340">',
           '<title>Measured HTTP throughput across five loads on Starlette and FastAPI</title>',
           '<desc>Filled dots met the 30 ms p99 budget without errors. Hollow dots missed it. Each row shares a vertical scale.</desc>',
           '<rect width="1240" height="1340" fill="#faf9f7"/>',
           '<g font-family="Arial, Helvetica, sans-serif" fill="#201d25">']
    def label(x,y,value,size=17,weight=450,anchor="start",color="#201d25"):
        doc.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')
    def circle(x,y,color,filled):
        fill = color if filled else "#faf9f7"
        doc.append(f'<circle cx="{x}" cy="{y:.2f}" r="5.5" fill="{fill}" stroke="{color}" stroke-width="2.7"/>')
    label(48,58,"Throughput under load",38,720)
    label(48,95,"Valid responses per second  /  one worker  /  client concurrency on the horizontal axis",19)
    for i,(key,color) in enumerate(COLORS.items()):
        circle(56+i*153,139,color,True)
        label(72+i*153,145,key.title(),18,620)
    circle(742,139,"#423d49",True)
    label(758,145,"p99 ≤ 30 ms",17)
    circle(953,139,"#423d49",False)
    label(969,145,"Above budget or errors",17)
    label(385,199,"Starlette",23,680,"middle")
    label(943,199,"FastAPI",23,680,"middle")
    for index,(case,name) in enumerate((("json","JSON"),("upload","Upload"),("stream","Stream"),
                                       ("delay","Delay"),("mixed","Mixed"))):
        samples = [r for r in rows if r["case"]==case]
        top = 235+index*218
        limit = ceil(max(r["rps"] for r in samples)/1000)*1000
        label(22,top+75,name,17,650)
        for col,app in enumerate(("star","fast")):
            left = 167+col*555
            for i in range(3):
                y=top+i*73
                doc.append(f'<path d="M{left} {y}h450" stroke="#d7d3d6" stroke-width="1"/>')
                label(left-12,y+5,f"{limit*(2-i)//2:,}",14,450,"end","#635d66")
            for j,n in enumerate(LEVELS):
                x=left+45+j*90
                label(x,top+173,n,15,500,"middle")
                for k,(server,color) in enumerate(COLORS.items()):
                    row, = [r for r in samples if r["app"]==app and r["concurrency"]==n and r["server"]==server]
                    circle(x+(k-1.5)*15,top+146*(1-row["rps"]/limit),color,
                           row["p99_ms"]<=30 and not row["errors"])
    doc.append("</g></svg>")
    target.write_text("\n".join(doc)+"\n",encoding="utf8",newline="\n")
