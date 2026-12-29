"""Authenticated catalog backed by a disposable local PostgreSQL instance."""
import asyncio
from contextlib import asynccontextmanager
import os
import time

import asyncpg
from fastapi import FastAPI
import jwt
from starlette.responses import JSONResponse, StreamingResponse

from .catalog import ROWS

POOL = 16
ISSUER = "catalog-trial"
AUDIENCE = "events"


def token(scope):
    now = int(time.time())
    return jwt.encode({"aud": AUDIENCE, "iss": ISSUER, "sub": "reader", "iat": now,
                       "exp": now + 1800, "scope": scope},
                      os.environ["CATALOG_SIGNING_KEY"], algorithm="HS256")


class Auth:
    def __init__(self, app):
        self.app = app
        self.key = os.environ["CATALOG_SIGNING_KEY"]

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        auth = [v for k, v in scope["headers"] if k == b"authorization"]
        try:
            if len(auth) != 1 or not auth[0].startswith(b"Bearer "):
                raise jwt.InvalidTokenError()
            claims = jwt.decode(auth[0][7:], self.key, algorithms=["HS256"], issuer=ISSUER,
                                audience=AUDIENCE, options={"require": ["exp", "sub", "iat"]})
        except jwt.InvalidTokenError:
            return await JSONResponse({}, 401, headers={"WWW-Authenticate": "Bearer"})(scope, receive, send)
        if claims.get("scope") != "events:read":
            return await JSONResponse({}, 403)(scope, receive, send)
        scope["state"]["user"] = claims["sub"]
        await self.app(scope, receive, send)


async def setup():
    # A workflow-created database, with no externally supplied connection string.
    db = await asyncpg.connect(host=os.environ["CATALOG_SOCKET"], database="postgres")
    try:
        await db.execute("CREATE TABLE catalog_trial(id int PRIMARY KEY, net int, mag int, nst int)")
        await db.copy_records_to_table("catalog_trial", records=ROWS)
        await db.execute("ANALYZE catalog_trial")
        return await db.fetchval("SHOW server_version")
    finally:
        await db.close()


@asynccontextmanager
async def lifespan(app):
    async with asyncpg.create_pool(host=os.environ["CATALOG_SOCKET"], database="postgres",
                                   min_size=POOL, max_size=POOL, command_timeout=5) as pool:
        app.state.db = pool
        yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(Auth)


@app.get("/event/{event_id}")
async def lookup(event_id: int):
    row = await app.state.db.fetchrow("SELECT * FROM catalog_trial WHERE id=$1", event_id)
    return JSONResponse(list(row) if row else None, status_code=200 if row else 404)


@app.post("/report")
async def report(ids: list[int]):
    if not 1 <= len(ids) <= 64:
        return JSONResponse([], status_code=400)
    rows = await app.state.db.fetch(
        "SELECT net, count(*), sum(nst), max(mag) FROM catalog_trial "
        "WHERE id=ANY($1::int[]) GROUP BY net ORDER BY net", ids)
    return JSONResponse([list(row) for row in rows])


@app.get("/export")
async def export(start: int):
    rows = await app.state.db.fetch(
        "SELECT * FROM catalog_trial WHERE id >= $1 ORDER BY id LIMIT 32", start)

    async def blocks():
        for i in range(0, len(rows), 8):
            yield "".join("%d,%d,%d,%d\n" % tuple(row) for row in rows[i:i+8]).encode()
            await asyncio.sleep(0)

    return StreamingResponse(blocks(), media_type="text/csv")
