"""Eventopia - no API; the browse page is filled in by JavaScript. Its sitemap.xml
lists every /event/{slug} with a lastmod date, so we use that.

Slugs often contain the event date (…-2026-09-11-7lt). We skip slugs dated well
before your date range (or before today when no range is set), and open every
other event page. Parsed pages are cached on disk and only downloaded again
when the sitemap's lastmod changes, so the first run is slow and later runs fast.
"""
from __future__ import annotations

import re
from datetime import timedelta
from typing import List

from app import config
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date, today

SITEMAP = "https://eventopia.in/sitemap.xml"
SLUG_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
SKIP = re.compile(r"/event/(add|new|create|edit)$")


class EventopiaProcessor(BaseProcessor):
    key = "eventopia"
    name = "Eventopia"
    homepage = "https://eventopia.in/browse"
    method = "sitemap.xml + every relevant event page (cached on disk)"
    category = "Events & communities"
    hackathon_site = False
    default_currency = "INR"
    slow = True

    def signature(self, f: SearchFilters) -> str:
        return f"{f.date_from}|{f.date_to}"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        f = ctx.filters
        ctx.step("reading sitemap", done=0, total=0)
        entries = [(u, lm) for u, lm in await self.read_sitemap(ctx, SITEMAP)
                   if "/event/" in u and not SKIP.search(u)]
        lo = (f.date_from or today()) - timedelta(days=45)
        hi = (f.date_to + timedelta(days=45)) if f.date_to else None
        hints, picked, skipped = {}, [], 0
        for url, lastmod in entries:
            m = SLUG_DATE.search(url)
            d = parse_date(m.group(1)) if m else None
            if d:
                hints[url] = d
                if d < lo or (hi and d > hi):
                    skipped += 1
                    continue
            picked.append((url, lastmod))
        ctx.report_total(len(entries), "event pages in sitemap")
        log.info("sitemap: %d event pages; %d skipped by date in URL; %d to check (%d without a date in URL)",
                 len(entries), skipped, len(picked), sum(1 for u, _ in picked if u not in hints))
        ctx.status.reported_total = len(picked)   # what we should end up with
        if len(picked) > config.DETAIL_PAGE_LIMIT:
            ctx.warn(f"{len(picked)} pages to check, limit is {config.DETAIL_PAGE_LIMIT} "
                     "(DETAIL_PAGE_LIMIT in config.py); newest first")
            picked.sort(key=lambda x: -(x[1].toordinal() if x[1] else 0))
            picked = picked[: config.DETAIL_PAGE_LIMIT]
        lastmods = {u: lm for u, lm in picked}
        return await self.fetch_detail_pages(ctx, [u for u, _ in picked], hints, lastmods=lastmods)
