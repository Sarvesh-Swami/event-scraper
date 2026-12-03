"""Homingo - landing site of one hackathon series (not a listing). The page is
built with JavaScript, so with Playwright we read kickoff date, submission
deadline, prize and format from the rendered page. Without Playwright we only
get the title from the page's meta tags."""
from __future__ import annotations

import re
from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.processors.browser_mixin import browser_events
from app.utils.dates import parse_date
from app.utils.extract import page_text, soupify
from app.utils.http import get_text

URL = "https://hackathon.homingo.co.in/"


class HomingoProcessor(BaseProcessor):
    key = "homingo"
    name = "Homingo Hackathon"
    homepage = URL
    method = "Single landing page, rendered with headless browser"
    category = "Hackathon platforms"
    needs_browser = True
    organizer = "Homingo"
    default_currency = "INR"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("rendering page in headless browser", done=0, total=1)
        events, html, used = await browser_events(ctx, URL, wait_ms=6000)
        ctx.step("parsing page", done=1, total=1)
        if events:
            return [self.from_generic(d, URL) for d in events]
        if not html:
            html = await get_text(ctx.client, URL)
        h = self.from_detail_html(html, URL, is_hackathon=True)
        if h:
            # the page labels its dates; prefer those over the first date found
            text = page_text(soupify(html))
            m = re.search(r"kick-?off\s+(\d{1,2}\s+[A-Za-z]{3,9}\.?,?\s+\d{4})", text, re.I)
            if m and parse_date(m.group(1)):
                h.start_date = parse_date(m.group(1))
                if h.end_date and h.end_date < h.start_date:
                    h.end_date = None
            m = re.search(r"submissions? close[^0-9]{0,80}?(?:\d+\s+(?:days?|hrs?|min|sec)\s+)*"
                          r"(\d{1,2}\s+[A-Za-z]{3,9})", text, re.I)
            if m and parse_date(m.group(1)):
                h.deadline = parse_date(m.group(1))
                h.end_date = h.end_date if h.end_date and h.end_date >= h.start_date else h.deadline
        return [h] if h else []
