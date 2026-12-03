"""Shared HTTP helpers (httpx, async). Every request is logged with status, time and size,
and retried on timeouts / 429 / 5xx so one hiccup doesn't silently lose a page."""
from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable, Iterable, List, Optional

import httpx

from app.logging_setup import log

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
RETRY_STATUS = {429, 500, 502, 503, 504}


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True,
    )


async def request(client: httpx.AsyncClient, url: str, params: Any = None,
                  headers: Optional[dict] = None, attempts: int = 3) -> httpx.Response:
    last_exc: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        t0 = time.perf_counter()
        try:
            r = await client.get(url, params=params, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            last_exc = e
            log.warning("GET %s failed: %s (attempt %d/%d)", url, type(e).__name__, attempt, attempts)
            if attempt < attempts:
                await asyncio.sleep(1.5 * attempt)
                continue
            raise
        ms = int((time.perf_counter() - t0) * 1000)
        log.info("GET %s -> %d (%d ms, %.1f KB)", str(r.url)[:300], r.status_code, ms, len(r.content) / 1024)
        if r.status_code in RETRY_STATUS and attempt < attempts:
            log.warning("retrying after HTTP %d", r.status_code)
            await asyncio.sleep(2.0 * attempt)
            continue
        r.raise_for_status()
        return r
    raise last_exc or RuntimeError("request failed")


async def get_json(client: httpx.AsyncClient, url: str, params: Any = None,
                   headers: Optional[dict] = None) -> Any:
    h = {"Accept": "application/json"}
    if headers:
        h.update(headers)
    return (await request(client, url, params, h)).json()


async def get_text(client: httpx.AsyncClient, url: str, params: Any = None,
                   headers: Optional[dict] = None) -> str:
    return (await request(client, url, params, headers)).text


async def gather_limited(coros: Iterable[Awaitable], limit: int = 6,
                         on_done: Optional[Callable[[], None]] = None) -> List[Any]:
    """Run coroutines with at most `limit` at a time. Exceptions are returned, not raised.
    `on_done` is called after each one finishes (used for progress bars)."""
    sem = asyncio.Semaphore(limit)

    async def run(c):
        async with sem:
            try:
                return await c
            finally:
                if on_done:
                    on_done()

    return await asyncio.gather(*(run(c) for c in coros), return_exceptions=True)
