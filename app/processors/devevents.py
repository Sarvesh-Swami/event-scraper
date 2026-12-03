"""dev.events - curated list of developer conferences. Each region page embeds
schema.org Event data. Pages read: config.DEVEVENTS_PAGES (default India + online).
  https://dev.events/AS/IN     https://dev.events/online
"""
from __future__ import annotations

from typing import Dict, List

from app import config
from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import events_in_html
from app.utils.http import get_text

BASE = "https://dev.events/"


class DevEventsProcessor(BaseProcessor):
    key = "devevents"
    name = "dev.events"
    homepage = "https://dev.events/AS/IN"
    method = "Region pages with embedded conference data (pages in config.py)"
    category = "Events & communities"
    hackathon_site = False
    default_kind = "conference"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        pages = config.DEVEVENTS_PAGES
        ctx.step(f"pages: {', '.join(pages)}", done=0, total=len(pages))
        found: Dict[str, Hackathon] = {}
        for p in pages:
            try:
                html = await get_text(ctx.client, BASE + p.strip("/"))
            except Exception as e:
                ctx.warn(f"{p}: {e}")
                ctx.tick("pages")
                continue
            evs = events_in_html(html)
            for d in evs:
                h = self.from_generic(d, BASE)
                found.setdefault(h.url or h.title, h)
            log.info("%s: %d conferences", p, len(evs))
            ctx.tick("pages")
        ctx.report_total(len(found), "conferences")
        return list(found.values())
