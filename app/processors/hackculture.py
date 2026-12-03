"""HackCulture - a corporate innovation services site. It has no public event
list; this reads /programs in case programs with dates are published there."""
from __future__ import annotations

import re
from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import events_in_html
from app.utils.http import get_text

BASE = "https://hackculture.io/"
PROGRAMS = "https://hackculture.io/programs"
HREF = re.compile(r"hackculture\.io/(programs?|hackathons?|events?)/[^/?#]+/?$")


class HackCultureProcessor(BaseProcessor):
    key = "hackculture"
    name = "HackCulture"
    homepage = BASE
    method = "Programs page (site has no public event list)"
    category = "Official company & community"
    default_kind = "program"
    organizer = "HackCulture"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading /programs", done=0, total=1)
        try:
            html = await get_text(ctx.client, PROGRAMS)
        except Exception as e:
            ctx.warn(f"/programs failed ({e}); this site has no public event list")
            return []
        out = [self.from_generic(d, BASE) for d in events_in_html(html)]
        if not out:
            out = [self.from_card(c) for c in self.cards(html, BASE, HREF)]
        if not out:
            ctx.warn("No programs found. HackCulture sells corporate programs; it does not list events publicly.")
        return out
