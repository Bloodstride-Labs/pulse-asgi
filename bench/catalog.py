"""FastAPI service for a recorded earthquake catalog and independent HTTP oracles."""
import asyncio
import csv
import json
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from starlette.responses import JSONResponse, StreamingResponse

DATA = Path(__file__).with_name("catalog.csv")
with DATA.open(encoding="ascii", newline="") as source:
    ROWS = [tuple(map(int, row)) for row in list(csv.reader(source))[1:]]


@asynccontextmanager
async def lifespan(app):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, net INT, mag INT, nst INT)")
        db.executemany("INSERT INTO events VALUES (?,?,?,?)", ROWS)
        db.commit()
        app.state.db = db
        yield
    finally:
        db.close()


app = FastAPI(lifespan=lifespan)


@app.get("/event/{event_id}")
async def lookup(event_id: int):
    row = app.state.db.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    return JSONResponse(row, status_code=200 if row else 404)


@app.post("/report")
async def report(ids: list[int]):
    if not 1 <= len(ids) <= 64:
        return JSONResponse([], status_code=400)
    params = ",".join("?" for _ in ids)
    sql = ("SELECT net, count(*), sum(nst), max(mag) FROM events "
           f"WHERE id IN ({params}) GROUP BY net ORDER BY net")
    return JSONResponse(app.state.db.execute(sql, ids).fetchall())


@app.get("/export")
async def export(start: int):
    async def blocks():
        cur = app.state.db.execute("SELECT * FROM events WHERE id>=? ORDER BY id LIMIT 32", (start,))
        while group := cur.fetchmany(8):
            yield "".join("%d,%d,%d,%d\n" % row for row in group).encode()
            await asyncio.sleep(0)
    return StreamingResponse(blocks(), media_type="text/csv")


def cases():
    # Each lane rotates through the same 50% detail, 25% report, 25% export mix.
    out = []
    for n in range(16):
        first = n * 23
        for i in (first, first + 13):
            out.append(("GET", f"/event/{i}", None, json.dumps(ROWS[i], separators=(",", ":")).encode()))
        rows = ROWS[first:first + 32]
        groups = {}
        for _, net, mag, nst in rows:
            groups.setdefault(net, []).append((mag, nst))
        result = [[k, len(g), sum(v for _, v in g), max(m for m, _ in g)]
                  for k, g in sorted(groups.items())]
        out.append(("POST", "/report", json.dumps([r[0] for r in rows]).encode(),
                    json.dumps(result, separators=(",", ":")).encode()))
        stream = "".join(",".join(map(str, row)) + "\n" for row in rows).encode()
        out.append(("GET", f"/export?start={first}", None, stream))
    return out
