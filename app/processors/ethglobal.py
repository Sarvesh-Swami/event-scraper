"""ETHGlobal - no API or feed, and ethglobal.com sits behind a Cloudflare
challenge that blocks scripts (even headless browsers). We try the events page
once; when it is blocked we use ETHGlobal's public Luma calendar instead
(luma.com/ethglobal). That calendar only lists the events ETHGlobal puts on
Luma, so some events on ethglobal.com may be missing - check the site by hand."""
from __future__ import annotations

import re
from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.processors.luma import luma_calendar, luma_overrides
from app.utils.extract import events_in_html
from app.utils.http import get_text

BASE = "https://ethglobal.com/"
LIST_URL = "https://ethglobal.com/events"
HREF = re.compile(r"ethglobal\.com/events/[a-z0-9-]+/?$")


class ETHGlobalProcessor(BaseProcessor):
    key = "ethglobal"
    name = "ETHGlobal"
    homepage = LIST_URL
    method = "Events page; falls back to ETHGlobal's Luma calendar (site blocks bots)"
    category = "Hackathon platforms"
    hackathon_site = False
    organizer = "ETHGlobal"

    async def _from_site(self, ctx: FetchContext) -> List[Hackathon]:
        html = await get_text(ctx.client, LIST_URL)
        if "Just a moment" in html[:3000]:
            raise RuntimeError("Cloudflare challenge")
        found = [self.from_generic(d, BASE) for d in events_in_html(html)]
        if not found:
            found = [self.from_card(c) for c in self.cards(html, BASE, HREF)]
        return found

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("trying ethglobal.com/events", done=0, total=2)
        try:
            found = await self._from_site(ctx)
            if found:
                ctx.step(f"{len(found)} events from ethglobal.com", done=2, total=2)
                return found[: ctx.filters.max_per_site]
        except Exception as e:
            ctx.warn(f"ethglobal.com blocked ({getattr(getattr(e, 'response', None), 'status_code', e)}); "
                     "using their Luma calendar - may not list every event")
        ctx.step("reading luma.com/ethglobal", done=1, total=2)
        entries = await luma_calendar(ctx, "ethglobal", ctx.filters.max_per_site)
        out = []
        for d in entries:
            over = luma_overrides(d)
            over["organizer"] = "ETHGlobal"
            out.append(self.from_generic(d, "https://luma.com/", **over))
        ctx.step(f"{len(out)} events from Luma calendar", done=2, total=2)
        return out
