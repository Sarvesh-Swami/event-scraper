"""FastAPI entry point.

Run:  uvicorn app.main:app --reload --port 8000
Open: http://127.0.0.1:8000

Searches run as background jobs so the UI can show live progress:
  POST /api/search/start      -> {"job_id": "..."}
  GET  /api/jobs/{id}?log_after=N  -> progress per site, new log lines, result when done
  GET  /api/jobs/{id}/log     -> full log of that search as text
  POST /api/search            -> same search, but waits and returns the result (for scripts)
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app import config, jobs, locations, organizers
from app.logging_setup import log, setup_logging
from app.models import KINDS, SearchFilters, SearchResponse
from app.processors import CATEGORY_ORDER, PROCESSORS
from app.utils.browser import browser_available

setup_logging()
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Event Scrapper", version="2.0.0",
              description="Fetch hackathons from many sites and filter them in one place.")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
_tasks: set = set()


@app.on_event("startup")
async def _startup():
    log.info("Event Scrapper started. Logs: %s", config.LOG_DIR.resolve())


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "browser_available": browser_available(), "sites": len(PROCESSORS),
            "log_dir": str(config.LOG_DIR.resolve())}


@app.get("/api/sites")
def sites():
    has_browser = browser_available()
    return {"browser_available": has_browser,
            "sites": [{**p.info(), "browser_ready": (not p.needs_browser) or has_browser}
                      for p in PROCESSORS.values()]}


@app.get("/api/options")
def options():
    """Pick lists for the UI."""
    return {"locations": locations.options(), "organizers": organizers.options(),
            "kinds": [{"key": k, "label": v} for k, v in KINDS.items()],
            "categories": CATEGORY_ORDER}


@app.delete("/api/cache")
def clear_cache():
    return {"cleared": jobs.clear_cache()}


def _validate(f: SearchFilters) -> None:
    if not [k for k in f.sites if k in PROCESSORS]:
        raise HTTPException(400, "Select at least one website.")
    if f.date_from and f.date_to and f.date_from > f.date_to:
        raise HTTPException(400, "'From' date is after 'To' date.")


@app.post("/api/search/start")
async def search_start(f: SearchFilters):
    _validate(f)
    job = jobs.create_job(f)
    task = asyncio.create_task(jobs.run_job(job))
    _tasks.add(task)
    task.add_done_callback(lambda t: (_tasks.discard(t), t.exception() if not t.cancelled() else None))
    return {"job_id": job.id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str, log_after: int = 0):
    job = jobs.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown or expired search.")
    return job.snapshot(log_after)


@app.get("/api/jobs/{job_id}/log", response_class=PlainTextResponse)
def job_log(job_id: str):
    job = jobs.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown or expired search.")
    return job.log_text()


@app.post("/api/search", response_model=SearchResponse)
async def search(f: SearchFilters):
    _validate(f)
    job = jobs.create_job(f)
    return await jobs.run_job(job)
