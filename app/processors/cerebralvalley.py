"""Cerebral Valley - public API behind cerebralvalley.ai/events (found by watching
the page's network calls):

  GET https://api.cerebralvalley.ai/v1/public/event/pull
      ?approved=true&startDateTime=<ISO>&limit=100&offset=N
Response: {"events": [...], "totalCount", "limit", "offset", "lastPage"}
Events are sorted by start time, so we stop once we pass the end of your date range.
"""
from __future__ import annotations

from datetime import timedelta
from typing import List

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date, today
from app.utils.extract import PLACEHOLDERS, clean_text, detect_mode, looks_like_hackathon
from app.utils.http import gather_limited, get_json

API = "https://api.cerebralvalley.ai/v1/public/event/pull"
LIMIT = 100
BATCH = 5            # pages fetched in parallel
MAX_EVENTS = 5000    # own ceiling: results are bounded by the date window anyway
HORIZON_DAYS = 60    # with no end date, read events starting up to this far ahead
# Cerebral Valley lists ~40 events a day worldwide, so long ranges need many pages.


class CerebralValleyProcessor(BaseProcessor):
    key = "cerebralvalley"
    name = "Cerebral Valley"
    homepage = "https://cerebralvalley.ai/events"
    method = "Public JSON API (api.cerebralvalley.ai), read up to the end of your date range (60 days if none)"
    category = "Events & communities"
    hackathon_site = False

    def signature(self, f) -> str:
        return f"{f.date_from}|{f.date_to}|{f.max_per_site}"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        f = ctx.filters
        start = (f.date_from or today()) - timedelta(days=1)   # ~40 events/day: keep look-back short
        horizon = f.date_to or (today() + timedelta(days=HORIZON_DAYS))
        params = {"approved": "true", "startDateTime": f"{start.isoformat()}T00:00:00.000Z", "limit": LIMIT}
        first = await get_json(ctx.client, API, params=dict(params, offset=0))
        total = int(first.get("totalCount") or 0)
        rows: List[dict] = list(first.get("events") or [])
        max_pages = -(-min(total, MAX_EVENTS) // LIMIT)
        log.info("site has %d events from %s on; reading until %s (at most %d pages)",
                 total, start, horizon, max_pages)
        ctx.step(f"page 1: {len(rows)} events", done=1, total=max_pages)
        page, done = 1, self._past(rows, horizon) or first.get("lastPage")
        while not done and page < max_pages:
            batch = list(range(page, min(page + BATCH, max_pages)))   # page numbers (0-based offsets/LIMIT)
            res = await gather_limited([get_json(ctx.client, API, params=dict(params, offset=p * LIMIT))
                                        for p in batch], BATCH)
            for p, r in zip(batch, res):
                if isinstance(r, Exception):
                    ctx.warn(f"page {p + 1} failed: {r}")
                    continue
                got = r.get("events") or []
                rows += got
                if self._past(got, horizon) or r.get("lastPage") or not got:
                    done = True
            page = batch[-1] + 1
            ctx.step(f"page {page}: {len(rows)} events so far", done=page, total=max_pages)
        if done:
            in_range = [e for e in rows if (parse_date((e.get("startDateTime") or "")[:10]) or horizon) <= horizon]
            ctx.report_total(len(in_range), f"events starting {start} .. {horizon}")
            rows = in_range
        else:
            ctx.report_total(total, "events")
            ctx.warn(f"stopped after {len(rows)} events ({MAX_EVENTS} max) before reaching {horizon}")
        ctx.step(f"{len(rows)} events up to {horizon}", done=max_pages, total=max_pages)
        return [self._map(e) for e in rows]

    @staticmethod
    def _past(rows: List[dict], horizon) -> bool:
        last = parse_date((rows[-1].get("startDateTime") or "")[:10]) if rows else None
        return bool(last and last > horizon)

    def _map(self, e: dict) -> Hackathon:
        loc = e.get("location")
        loc = None if not loc or str(loc).strip().lower() in PLACEHOLDERS | {"none"} else loc
        venue = e.get("venue")
        venue = None if not venue or venue == "None" else venue
        location = ", ".join(x for x in [venue, loc] if x) or None
        desc = clean_text(e.get("descriptionSummary") or e.get("description"), 400)
        etype = str(e.get("type") or "")
        return self.make(
            title=clean_text(e.get("name")) or "Untitled",
            url=e.get("url") or None,
            organizer="Cerebral Valley" if str(e.get("CVEvent")) == "True" else None,
            description=desc,
            start_date=parse_date((e.get("startDateTime") or "")[:10]),
            end_date=parse_date((e.get("endDateTime") or "")[:10]),
            mode=detect_mode(etype, location),
            location=location,
            themes=[etype] if etype else [],
            is_hackathon=looks_like_hackathon(e.get("name"), etype, desc),
        )
