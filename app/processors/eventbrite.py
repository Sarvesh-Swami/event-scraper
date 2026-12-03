"""Eventbrite - its public search API was shut down in 2020, but search result
pages embed schema.org data for every event. We read each search in
config.EVENTBRITE_SEARCHES page by page until a page adds nothing new.
  https://www.eventbrite.com/d/<place>/<keyword>/?page=N
"""
from __future__ import annotations

from typing import Dict, List

from app import config
from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import events_in_html
from app.utils.http import get_text

BASE = "https://www.eventbrite.com"


class EventbriteProcessor(BaseProcessor):
    key = "eventbrite"
    name = "Eventbrite"
    homepage = "https://www.eventbrite.com/d/india/hackathon/"
    method = "Search result pages with embedded event data (searches in config.py)"
    category = "Events & communities"
    hackathon_site = False

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        found: Dict[str, Hackathon] = {}
        searches = config.EVENTBRITE_SEARCHES
        ctx.step(f"searches: {', '.join(searches)}", done=0, total=len(searches) * config.EVENTBRITE_PAGES)
        for s in searches:
            for page in range(1, config.EVENTBRITE_PAGES + 1):
                url = f"{BASE}/d/{s.strip('/')}/" + (f"?page={page}" if page > 1 else "")
                html = await get_text(ctx.client, url)
                new = 0
                for d in events_in_html(html):
                    h = self.from_generic(d, BASE)
                    key = (h.url or h.title).split("?")[0]
                    if key not in found:
                        found[key] = h
                        new += 1
                log.info("%s page %d: %d new events", s, page, new)
                ctx.tick("pages")
                if new == 0:
                    break
        ctx.report_total(len(found), "events across the search pages")
        return list(found.values())
