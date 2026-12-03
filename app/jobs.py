"""Search jobs: run the selected sites in the background, track live progress per
site, collect logs, filter, and save everything about the run to logs/runs/."""
from __future__ import annotations

import asyncio
import json
import shutil
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Deque, Dict, List, Optional, Tuple

from app import config
from app.filters import evaluate
from app.logging_setup import current_job, current_site, log
from app.models import Hackathon, SearchFilters, SearchResponse, SiteStatus
from app.processors import PROCESSORS
from app.processors.base import BaseProcessor, FetchContext
from app.utils.http import make_client

# cache_key -> (fetched_at, items, warnings, reported_total)
_site_cache: Dict[str, Tuple[float, List[Hackathon], List[str], Optional[int]]] = {}
JOBS: Dict[str, "Job"] = {}
MAX_JOBS = 20


class Job:
    def __init__(self, filters: SearchFilters):
        self.id = uuid.uuid4().hex[:8]
        self.filters = filters
        self.created = time.time()
        self.state = "running"          # running | done | error
        self.error: Optional[str] = None
        self.sites: Dict[str, SiteStatus] = {
            k: SiteStatus(key=k, name=PROCESSORS[k].name) for k in filters.sites if k in PROCESSORS}
        self.logs: Deque[dict] = deque(maxlen=20000)
        self.log_seq = 0
        self.result: Optional[SearchResponse] = None
        self.run_dir: Optional[Path] = None

    def add_log(self, level: str, site: str, msg: str, created: float) -> None:
        self.log_seq += 1
        self.logs.append({"n": self.log_seq, "t": datetime.fromtimestamp(created).strftime("%H:%M:%S"),
                          "level": level, "site": site, "msg": msg})

    def logs_after(self, n: int, limit: int = 500) -> List[dict]:
        out = [l for l in self.logs if l["n"] > n]
        return out[:limit]

    def snapshot(self, log_after: int = 0) -> dict:
        sites = [s.model_dump() for s in self.sites.values()]
        finished = sum(s["state"] in ("done", "cached", "error") for s in sites)
        return {"job_id": self.id, "state": self.state, "error": self.error,
                "sites": sites, "finished_sites": finished, "total_sites": len(sites),
                "elapsed_ms": int((time.time() - self.created) * 1000),
                "logs": self.logs_after(log_after), "log_seq": self.log_seq,
                "result": self.result.model_dump(mode="json") if self.result else None}

    def log_text(self) -> str:
        return "\n".join(f'{l["t"]} {l["level"]:<7} [{l["site"]}] {l["msg"]}' for l in self.logs)


def create_job(filters: SearchFilters) -> Job:
    job = Job(filters)
    JOBS[job.id] = job
    while len(JOBS) > MAX_JOBS:
        JOBS.pop(next(iter(JOBS)))
    return job


async def _run_site(proc: BaseProcessor, job: Job, client) -> List[Hackathon]:
    current_site.set(proc.key)
    st = job.sites[proc.key]
    f = job.filters
    t0 = time.perf_counter()
    key = proc.cache_key(f)
    hit = _site_cache.get(key)
    st.state, st.stage = "running", "starting"
    items: List[Hackathon] = []
    if hit and not f.refresh and time.time() - hit[0] < config.CACHE_TTL_SECONDS:
        items = hit[1]
        st.warnings, st.reported_total = list(hit[2]), hit[3]
        st.cached, st.state = True, "cached"
        st.stage = f"from cache ({int(time.time() - hit[0])}s old)"
        log.info("using cached data: %d events (%ds old)", len(items), int(time.time() - hit[0]))
    else:
        log.info("start: %s", proc.method)
        ctx = FetchContext(filters=f, client=client, status=st)
        try:
            items = await asyncio.wait_for(proc.fetch(ctx), timeout=proc.timeout)
            _site_cache[key] = (time.time(), items, list(st.warnings), st.reported_total)
            st.state, st.stage = "done", "finished"
        except asyncio.TimeoutError:
            st.ok, st.state = False, "error"
            st.error = f"Timed out after {proc.timeout}s"
            log.error(st.error)
        except Exception as e:  # one broken site must not break the search
            code = getattr(getattr(e, "response", None), "status_code", None)
            st.ok, st.state = False, "error"
            st.error = f"HTTP {code}" if code else f"{type(e).__name__}: {e}"
            log.exception("failed: %s", st.error)
    st.fetched = len(items)
    if st.reported_total is not None and st.fetched < st.reported_total and st.ok:
        missing = st.reported_total - st.fetched
        note = (f"site reports {st.reported_total}, fetched {st.fetched} "
                f"({missing} not fetched"
                + (f"; limit is {f.max_per_site} per site" if st.fetched >= f.max_per_site else "") + ")")
        if note not in st.warnings:
            st.warnings.append(note)
        log.warning(note)
    st.elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if st.total and st.done < st.total and st.state in ("done", "cached"):
        st.done = st.total
    log.info("finished: fetched %d events in %.1fs", st.fetched, st.elapsed_ms / 1000)
    return items


async def run_job(job: Job) -> SearchResponse:
    current_job.set(job)
    current_site.set("search")
    f = job.filters
    log.info("search %s started: sites=%s filters=%s", job.id, ",".join(job.sites),
             f.model_dump_json(exclude={"sites"}))
    try:
        async with make_client() as client:
            runs = await asyncio.gather(*(_run_site(PROCESSORS[k], job, client) for k in job.sites))
        current_site.set("search")
        # copies, because merging duplicates edits records and the originals are cached
        all_items = [h.model_copy(deep=True) for items in runs for h in items]
        kept, dropped = evaluate(all_items, f)
        for h in kept:
            job.sites[h.source].matched += 1
        for h, reason in dropped:
            d = job.sites[h.source].dropped
            d[reason] = d.get(reason, 0) + 1
        for st in job.sites.values():
            if st.fetched:
                log.info("[%s] fetched %d -> shown %d; dropped: %s", st.key, st.fetched, st.matched,
                         ", ".join(f"{k}={v}" for k, v in sorted(st.dropped.items(), key=lambda x: -x[1])) or "none")
        results = list(kept)
        if f.show_dropped:
            for h, reason in dropped:
                h.drop_reason = reason
                results.append(h)
        job.result = SearchResponse(
            job_id=job.id, total=len(kept), results=results, sites=list(job.sites.values()),
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        log.info("search %s done: %d shown of %d fetched", job.id, len(kept), len(all_items))
        if config.SAVE_RUNS:
            try:
                job.run_dir = _save_run(job, kept, dropped)
                job.result.run_dir = str(job.run_dir)
            except Exception as e:
                log.warning("could not save run files: %s", e)
        job.state = "done"
    except Exception as e:
        job.state, job.error = "error", f"{type(e).__name__}: {e}"
        log.exception("search failed")
        raise
    return job.result


def _save_run(job: Job, kept: List[Hackathon], dropped: List[Tuple[Hackathon, str]]) -> Path:
    runs = config.LOG_DIR / "runs"
    d = runs / f"{datetime.now():%Y%m%d-%H%M%S}_{job.id}"
    (d / "sites").mkdir(parents=True, exist_ok=True)
    (d / "filters.json").write_text(job.filters.model_dump_json(indent=2), encoding="utf-8")
    summary = [s.model_dump() for s in job.sites.values()]
    (d / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    per_site: Dict[str, list] = {}
    for h in kept:
        per_site.setdefault(h.source, []).append({**h.model_dump(mode="json"), "shown": True})
    for h, reason in dropped:
        per_site.setdefault(h.source, []).append({**h.model_dump(mode="json"), "shown": False,
                                                  "drop_reason": reason})
    for site, rows in per_site.items():
        (d / "sites" / f"{site}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False),
                                                  encoding="utf-8")
    (d / "run.log").write_text(job.log_text(), encoding="utf-8")
    log.info("run saved to %s", d)
    # keep only the newest runs
    old = sorted([p for p in runs.iterdir() if p.is_dir()])[:-config.KEEP_RUNS]
    for p in old:
        shutil.rmtree(p, ignore_errors=True)
    return d


def clear_cache() -> int:
    n = len(_site_cache)
    _site_cache.clear()
    return n
