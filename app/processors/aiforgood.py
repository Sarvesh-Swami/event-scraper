"""AI for Good (ITU, United Nations) - events calendar. The upcoming list is
server-rendered as links "Title • 02 Dec 2026" to /event/<slug>/.
Includes the AI for Good Lab hackathons and innovation challenges.
"""
from __future__ import annotations

from typing import List
from urllib.parse import urljoin

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text, soupify
from app.utils.http import get_text

URL = "https://aiforgood.itu.int/events/"


class AIForGoodProcessor(BaseProcessor):
    key = "aiforgood"
    name = "AI for Good (ITU / UN)"
    homepage = URL
    method = "Events calendar page (upcoming list)"
    category = "Official company & community"
    hackathon_site = False
    organizer = "AI for Good (ITU)"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading events page", done=0, total=1)
        html = await get_text(ctx.client, URL)
        out, seen = [], set()
        for a in soupify(html).find_all("a", href=True):
            if "/event/" not in a["href"]:
                continue
            url = urljoin(URL, a["href"])
            text = clean_text(a.get_text(" ")) or ""
            if url in seen or "•" not in text:
                continue
            seen.add(url)
            title, _, when = text.rpartition("•")
            low = title.lower()
            kind = ("competition" if "challenge" in low or "pitch" in low
                    else "workshop" if "workshop" in low or "webinar" in low else None)
            out.append(self.make(title=title.strip(), url=url, start_date=parse_date(when.strip()), kind=kind))
        ctx.report_total(len(out), "upcoming events listed")
        ctx.step(f"{len(out)} events", done=1, total=1)
        return out
