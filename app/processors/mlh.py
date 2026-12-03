"""MLH (Major League Hacking) - the official student hackathon league.

The season page is server-rendered with schema.org Event data for every upcoming
event; more upcoming events load from ?upcoming_page=N (found by watching the page).
  https://www.mlh.com/seasons/<year>/events?upcoming_page=N
We read the current and next season and follow upcoming pages until nothing new appears.
"""
from __future__ import annotations

import re
from typing import Dict, List

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import today
from app.utils.extract import events_in_html
from app.utils.http import get_text

BASE = "https://www.mlh.com"
MAX_PAGES = 10


class MLHProcessor(BaseProcessor):
    key = "mlh"
    name = "MLH (Major League Hacking)"
    homepage = "https://www.mlh.com/seasons/2027/events"
    method = "Season pages with embedded event data, all upcoming pages"
    category = "Hackathon platforms"
    organizer = None

    def _seasons(self) -> List[int]:
        t = today()
        season = t.year + 1 if t.month >= 7 else t.year    # MLH seasons run Aug -> Jul
        return [season, season + 1]

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        found: Dict[str, Hackathon] = {}
        seasons = self._seasons()
        ctx.step(f"seasons {seasons}", done=0, total=len(seasons) * 2)
        for season in seasons:
            for page in range(1, MAX_PAGES + 1):
                url = f"{BASE}/seasons/{season}/events" + (f"?upcoming_page={page}" if page > 1 else "")
                try:
                    html = await get_text(ctx.client, url)
                except Exception as e:
                    if page == 1:
                        log.info("season %s not available (%s)", season, e)
                    break
                new = 0
                for d in events_in_html(html):
                    h = self.from_generic(d, BASE, organizer="MLH Member Event")
                    if h.url:
                        h.url = re.sub(r"/prizes/?$", "", h.url)
                    key = h.url or h.title
                    if key not in found:
                        found[key] = h
                        new += 1
                log.info("season %s page %d: %d new events", season, page, new)
                ctx.tick("pages")
                if new == 0:
                    break
        ctx.report_total(len(found), "events on the season pages")
        return list(found.values())
