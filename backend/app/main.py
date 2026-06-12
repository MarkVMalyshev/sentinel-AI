"""Sentinel backend entrypoint.

Run with:  uvicorn app.main:app --port 8765
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api import companion, ingest, insight, interact
from .db import Base, engine

UI_DIR = Path(__file__).parent / "ui"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Sentinel", version=__version__, lifespan=lifespan)

# NOTE: no CORS middleware on purpose. The extension talks to us via
# host_permissions (exempt from CORS) and the dashboard is same-origin.
# Leaving CORS closed means random web pages can't script this API.

app.include_router(ingest.router)
app.include_router(insight.router)
app.include_router(interact.router)
app.include_router(companion.router)

app.mount("/static", StaticFiles(directory=UI_DIR / "static"), name="static")


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.get("/")
def dashboard():
    return FileResponse(UI_DIR / "dashboard.html")
