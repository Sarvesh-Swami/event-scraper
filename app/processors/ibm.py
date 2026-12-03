"""IBM - www.ibm.com/events is a static page of conference cards
("title | dates | description"). IBM rarely lists hackathons there, so with
"hackathons only" ticked this usually returns nothing. (developer.ibm.com/events
was checked too: its list API currently returns no events.)"""
from __future__ import annotations

import re
from typing import List
from urllib.parse import urljoin

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_range
from app.utils.extract import clean_text, events_in_html, soupify
from app.utils.http import get_text

MAIN = "https://www.ibm.com/events"
HREF = re.compile(r"ibm\.com/(?:[a-z]{2}-[a-z]{2}/)?events/[a-z0-9-]+/?$")


class IBMProcessor(BaseProcessor):
    key = "ibm"
    name = "IBM Events"
    homepage = MAIN
    method = "Static events page"
    category = "Official company & community"
    default_kind = "conference"
    hackathon_site = False
    organizer = "IBM"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading ibm.com/events", done=0, total=1)
        html = await get_text(ctx.client, MAIN)
        found = events_in_html(html)
        if found:
            return [self.from_generic(d, MAIN) for d in found]
        out, seen = [], set()
        for a in soupify(html).find_all("a", href=True):
            url = urljoin(MAIN, a["href"])
            if not HREF.search(url) or url in seen:
                continue
            seen.add(url)
            parts = [p.strip() for p in a.get_text("\n", strip=True).split("\n") if p.strip()]
            if not parts:
                continue
            title, rest = parts[0], parts[1:]
            start = end = None
            if rest:
                start, end = parse_range(rest[0])
                if start:
                    rest = rest[1:]
            out.append(self.from_card({"title": title, "url": url, "text": " ".join(rest)},
                                      start_date=start, end_date=end,
                                      description=clean_text(" ".join(rest), 300)))
        ctx.step(f"{len(out)} event cards", done=1, total=1)
        ctx.report_total(len(out), "event cards on the page")
        return out
