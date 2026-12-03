"""Techsnap - no API, but techsnap.in/hackathons embeds its whole list of OPEN
hackathons in the page, so one request gets everything (dates, online flag, free
flag). The page title states the count ("186 Hackathons in India + 178 Online"),
which we compare against what we parsed.

Closed / finished hackathons are not on that page (they are only in the sitemap).
Prize and organizer are only on each hackathon's own page, so when you filter by
prize/organizer we open the pages of events inside your date range (cached on disk).
"""
from __future__ import annotations

import re
from typing import Dict, List

from app import config
from app.filters import _date_ok
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import events_in_html, generic_fields
from app.utils.http import get_text

BASE = "https://techsnap.in"
LIST_URL = "https://techsnap.in/hackathons"
SITEMAP = "https://techsnap.in/sitemap-hackathons.xml"
EVENT_PATH = re.compile(r"/hackathons/[a-z0-9-]+-[0-9a-f]{8}$")
TITLE_COUNT = re.compile(r"(\d+)\s+Hackathons?\s+in\s+India\s*\+\s*(\d+)\s+Online", re.I)


class TechsnapProcessor(BaseProcessor):
    key = "techsnap"
    name = "Techsnap"
    homepage = LIST_URL
    method = "Listing page data (+ event pages for prize/organizer filters, cached)"
    category = "Hackathon platforms"
    default_currency = "INR"
    slow = True
    concurrency = 16   # event pages are slow (~5 s each)

    def _needs_detail(self, f: SearchFilters) -> bool:
        return f.prize != "any" or bool(f.min_prize_usd) or bool(f.organizers)

    def signature(self, f: SearchFilters) -> str:
        return f"{self._needs_detail(f)}|{f.date_from}|{f.date_to}|{f.date_field}"

    def _map_row(self, d: Dict) -> Hackathon:
        if "_path" in d:   # compact listing record
            city = d.get("_cityLabel")
            city = None if not city or str(city).startswith("$") else city
            online = d.get("_online")
            return self.make(
                title=d.get("title") or "Untitled",
                url=BASE + d["_path"],
                start_date=parse_date(d.get("start_date")),
                end_date=parse_date(d.get("end_date")),
                mode="online" if online is True else ("offline" if online is False else None),
                location=city or d.get("venue_name"),
                is_free=d.get("is_free") if isinstance(d.get("is_free"), bool) else None,
            )
        kw = generic_fields(d, BASE + "/", self.default_currency)   # JSON-LD record
        if isinstance(d.get("isAccessibleForFree"), bool):
            kw["is_free"] = d["isAccessibleForFree"]
        return self.make(**kw)

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        f = ctx.filters
        ctx.step("reading listing page", done=0, total=1)
        merged: Dict[str, Hackathon] = {}
        try:
            html = await get_text(ctx.client, LIST_URL)
            m = TITLE_COUNT.search(html)
            if m:
                ctx.report_total(int(m.group(1)) + int(m.group(2)),
                                 f"open hackathons ({m.group(1)} India + {m.group(2)} online, from page title)")
            else:
                ctx.warn("could not read the hackathon count from the page title")
            for d in events_in_html(html):
                h = self._map_row(d)
                if not h.url or not EVENT_PATH.search(h.url):
                    continue
                old = merged.get(h.url)
                if old:   # combine compact record with JSON-LD record
                    for k, v in h.model_dump().items():
                        if getattr(old, k) in (None, [], "") and v not in (None, [], ""):
                            setattr(old, k, v)
                else:
                    merged[h.url] = h
            log.info("listing page: %d hackathons parsed", len(merged))
        except Exception as e:
            ctx.warn(f"listing page failed ({e}); using sitemap")
        ctx.step(f"{len(merged)} hackathons from listing page", done=1, total=1)
        if not merged:
            entries = [(u, lm) for u, lm in await self.read_sitemap(ctx, SITEMAP) if EVENT_PATH.search(u)]
            entries.sort(key=lambda x: -(x[1].toordinal() if x[1] else 0))
            entries = entries[: config.DETAIL_PAGE_LIMIT]
            return await self.fetch_detail_pages(ctx, [u for u, _ in entries], is_hackathon=True,
                                                 lastmods=dict(entries))

        items = list(merged.values())
        if self._needs_detail(f):
            todo = [h for h in items if _date_ok(h, f) is not False
                    and (h.has_prize is None or not h.organizer)]
            limit = config.DETAIL_PAGE_LIMIT
            log.info("prize/organizer filter: %d events need their own page", len(todo))
            if len(todo) > limit:
                ctx.warn(f"{len(todo)} events need their page for prize/organizer; "
                         f"opened {limit} (raise DETAIL_PAGE_LIMIT in config.py)")
            try:   # sitemap lastmod lets the disk cache know when a page changed
                lastmods = dict(await self.read_sitemap(ctx, SITEMAP))
            except Exception as e:
                lastmods = {}
                log.warning("sitemap unavailable (%s); cached pages kept for PAGE_CACHE_HOURS", e)
            details = await self.fetch_detail_pages(ctx, [h.url for h in todo[:limit]], is_hackathon=True,
                                                    lastmods=lastmods)
            by_url = {d.url: d for d in details}
            for h in todo[:limit]:
                d = by_url.get(h.url)
                if not d:
                    continue
                for k in ("organizer", "has_prize", "prize_text", "prize_usd", "deadline",
                          "location", "description"):
                    if getattr(h, k) in (None, "") and getattr(d, k) not in (None, ""):
                        setattr(h, k, getattr(d, k))
        return items
