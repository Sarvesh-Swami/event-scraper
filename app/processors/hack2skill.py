"""Hack2skill - the listing page loads a public JSON API (found by watching the
page's network calls; no login needed):

  GET https://hack2skill.com/api/v1/innovator/public/event/public-list
      ?page=1&records=50&search=&start=<ISO>&end=<ISO>
Response: {"success", "data": [...], "pages"}
Event page: https://hack2skill.com/event/{eventUrl}/
The list has no prize or organizer info; those stay "unknown".
"""
from __future__ import annotations

from datetime import timedelta
from typing import List

from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date, today
from app.utils.http import gather_limited, get_json

API = "https://hack2skill.com/api/v1/innovator/public/event/public-list"
RECORDS = 50


class Hack2skillProcessor(BaseProcessor):
    key = "hack2skill"
    name = "Hack2skill"
    homepage = "https://hack2skill.com/hackathons-listing"
    method = "Public JSON API (hack2skill.com/api/v1/.../public-list)"
    category = "Hackathon platforms"
    default_currency = "INR"

    def _window(self, f: SearchFilters):
        start = (f.date_from or today()) - timedelta(days=60)
        end = (f.date_to or today()) + timedelta(days=365)
        return start, end

    def signature(self, f: SearchFilters) -> str:
        s, e = self._window(f)
        return f"{s}|{e}|{f.max_per_site}"

    def _params(self, f: SearchFilters, page: int):
        s, e = self._window(f)
        return {"page": page, "records": RECORDS, "search": "",
                "start": f"{s.isoformat()}T00:00:00.000Z", "end": f"{e.isoformat()}T23:59:59.000Z"}

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        f = ctx.filters
        s, e = self._window(f)
        ctx.step(f"page 1 (events between {s} and {e})", done=0, total=1)
        first = await get_json(ctx.client, API, params=self._params(f, 1))
        rows = list(first.get("data") or [])
        site_pages = int(first.get("pages") or 1)
        pages = min(site_pages, -(-f.max_per_site // RECORDS))
        ctx.step(f"page 1/{site_pages}: {len(rows)} events", done=1, total=pages)
        if site_pages == 1:
            ctx.report_total(len(rows))
        else:
            log.info("site reports %d pages of %d", site_pages, RECORDS)
        if pages > 1:
            res = await gather_limited([get_json(ctx.client, API, params=self._params(f, p))
                                        for p in range(2, pages + 1)], 4,
                                       on_done=lambda: ctx.tick("pages"))
            for r in res:
                if isinstance(r, Exception):
                    ctx.warn(f"a page failed: {r}")
                else:
                    rows += r.get("data") or []
        return [self._map(e) for e in rows[: f.max_per_site]]

    def _map(self, e: dict) -> Hackathon:
        mode = {"ONLINE": "online", "VIRTUAL": "online", "IN_PERSON": "offline",
                "OFFLINE": "offline", "HYBRID": "hybrid"}.get(str(e.get("mode") or "").upper())
        ticket = str(e.get("ticket") or "").upper()
        notes = [x for x in [e.get("participation"), (e.get("flag") or "").title() or None] if x]
        return self.make(
            title=e.get("title") or "Untitled",
            url=f"https://hack2skill.com/event/{e.get('eventUrl')}/" if e.get("eventUrl") else None,
            start_date=parse_date(e.get("submissionStart")) or parse_date(e.get("registrationStart")),
            end_date=parse_date(e.get("submissionEnd")),
            deadline=parse_date(e.get("registrationEnd")),
            mode=mode,
            is_free=True if ticket == "FREE" else (False if ticket in ("PAID",) else None),
            description=" · ".join(notes) or None,
        )
