from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from . import config
from .db import client
from .routes import ingest, query

app = FastAPI(title="SIEM Collector", version="0.1.0")


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > config.MAX_BODY_BYTES:
        return JSONResponse({"detail": "Požadavek je příliš velký"}, status_code=413)
    return await call_next(request)


@app.get("/health", tags=["system"])
def health() -> dict:
    try:
        client.admin.command("ping")
    except PyMongoError as exc:
        raise HTTPException(503, "Databáze není dostupná") from exc
    return {"status": "ok"}


app.include_router(ingest.router)
app.include_router(query.router)
