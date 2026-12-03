"""MyGov Innovate India - Government of India innovation challenges and
hackathons run by ministries. The home page lists the latest initiatives
("Title" + "By : Ministry of ..."); each initiative page is opened for dates
and prizes (cached on disk).
"""
from __future__ import annotations

import re
from typing import Dict, List
from urllib.parse import urljoin

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import clean_text, soupify
from app.utils.http import get_text

URL = "https://innovateindia.mygov.in/"
SKIP = re.compile(r"/(?:[a-z]{2}|ministry/.*|past-initiatives?|about.*|faq.*|contact.*|login.*|register.*|"
                  r"terms.*|privacy.*|sitemap.*|search.*|screenreader.*)/?$")


class InnovateIndiaProcessor(BaseProcessor):
    key = "innovateindia"
    name = "MyGov Innovate India"
    homepage = URL
    method = "Latest initiatives on the home page + each initiative page (cached)"
    category = "India government & programs"
    hackathon_site = False
    default_kind = "competition"
    default_currency = "INR"
    organizer = "MyGov Innovate India"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading home page", done=0, total=1)
        soup = soupify(await get_text(ctx.client, URL))
        items: Dict[str, Dict[str, str]] = {}
        for a in soup.find_all("a", href=True):
            url = urljoin(URL, a["href"]).split("#")[0]
            title = clean_text(a.get_text(" ")) or ""
            if (not url.startswith(URL) or url == URL or SKIP.search(url[len(URL) - 1:])
                    or len(title) < 20 or title.lower().startswith(("by :", "view all"))):
                continue
            items.setdefault(url, {"title": title, "ministry": None})
        for m in soup.find_all("a", href=re.compile(r"/ministry/")):
            if "By" not in m.get_text():
                continue
            prev = m.find_previous("a", href=lambda h: h and urljoin(URL, h).split("#")[0] in items)
            if prev is not None:
                it = items[urljoin(URL, prev["href"]).split("#")[0]]
                it["ministry"] = it["ministry"] or clean_text(m.get_text(" ").split(":", 1)[-1])
        log.info("%d initiatives listed: %s", len(items), ", ".join(v["title"][:40] for v in items.values()))
        ctx.report_total(len(items), "initiatives on the home page")
        pages = await self.fetch_detail_pages(ctx, list(items))
        by_url = {p.url: p for p in pages}
        out = []
        for url, it in items.items():
            h = by_url.get(url) or self.make(title=it["title"], url=url)
            h.title = it["title"]
            if h.end_date and h.deadline is None:
                h.deadline = h.end_date        # MyGov's end date is the submission deadline
            if it["ministry"]:
                h.organizer = f"Govt of India - {it['ministry']}"
            if h.kind not in ("hackathon", "competition"):
                h.kind = "competition"
            out.append(h)
        return out
