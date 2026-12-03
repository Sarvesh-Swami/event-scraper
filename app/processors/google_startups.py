"""Google for Startups - official programs (accelerators, Gemini API sprints,
startup school...). Reads the programs directory and the programs page; each
program becomes one "program" item. Dates only when a card states them.
"""
from __future__ import annotations

import re
from typing import Dict, List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import card_links, clean_text, soupify
from app.utils.http import get_text

PAGES = ["https://startup.google.com/programs/directory/", "https://startup.google.com/programs/"]
HREF = re.compile(r"startup\.google\.com/programs/(?!directory/?$)[a-z0-9-]+(/[a-z0-9-]+)?/?$")
GENERIC = {"find out more", "learn more", "apply now", "apply", "read more", "explore"}
SKIP = {"programs", "cloud credits", "products", "gemini", "alumni", "about", "stories", "directory"}


class GoogleStartupsProcessor(BaseProcessor):
    key = "google_startups"
    name = "Google for Startups Programs"
    homepage = PAGES[0]
    method = "Programs directory page (accelerators, sprints, startup programs)"
    category = "Official company & community"
    hackathon_site = False
    default_kind = "program"
    organizer = "Google for Startups"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        found: Dict[str, Hackathon] = {}
        ctx.step("reading programs pages", done=0, total=len(PAGES))
        for page in PAGES:
            try:
                html = await get_text(ctx.client, page)
            except Exception as e:
                ctx.warn(f"{page}: {e}")
                ctx.tick("pages")
                continue
            for card in card_links(soupify(html), page, HREF, max_card_chars=600):
                url = card["url"].split("?")[0].split("#")[0]
                title = clean_text(card["title"], 120) or ""
                if title.lower() in GENERIC:
                    # the link is a "Find out more" button; use the card's own heading/first line
                    title = next((p.strip() for p in re.split(r"\s{2,}|(?<=[a-z])(?=[A-Z])", card["text"])
                                  if p.strip() and p.strip().lower() not in GENERIC), title)[:120]
                    slug = url.rstrip("/").rsplit("/", 1)[-1]
                    if len(title) > 70:
                        title = "Google for Startups " + slug.replace("-", " ").title()
                if url in found or title.lower() in SKIP or len(card["text"]) < 40:
                    continue
                found[url] = self.from_card({"title": title, "url": url, "text": card["text"]},
                                            description=clean_text(card["text"], 300), kind="program")
            ctx.tick("pages")
        ctx.report_total(len(found), "programs listed")
        return list(found.values())
