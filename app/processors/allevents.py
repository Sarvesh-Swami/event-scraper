"""AllEvents.in - big Indian city event listings. Each city has a hackathons
category page: https://allevents.in/<city>/hackathons
Cards show "Sat, 12 Dec, 2026 - 10:00 AM | Title | Venue"; some cards also have
schema.org data. Cities: the ones you pick in the UI (if AllEvents has them),
otherwise config.ALLEVENTS_CITIES.
"""
from __future__ import annotations

import re
from typing import Dict, List

from app import config, locations
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import find_dates_in_text
from app.utils.extract import card_links, clean_text, events_in_html, soupify
from app.utils.http import gather_limited, get_text

# our city names -> AllEvents URL slugs
SLUGS = {"Bengaluru": "bangalore", "Gurugram": "gurgaon", "Delhi": "delhi", "Mumbai": "mumbai",
         "Navi Mumbai": "navi-mumbai", "Thiruvananthapuram": "trivandrum", "Kochi": "kochi",
         "Mysuru": "mysore", "Mangaluru": "mangalore", "Visakhapatnam": "visakhapatnam",
         "Vadodara": "vadodara", "Puducherry": "pondicherry"}
CARD = re.compile(r"allevents\.in/[a-z-]+/[^/]+/\d+")


class AllEventsProcessor(BaseProcessor):
    key = "allevents"
    name = "AllEvents.in"
    homepage = "https://allevents.in/bangalore/hackathons"
    method = "City hackathon pages (cities from your Location pick, else config.py)"
    category = "Events & communities"
    hackathon_site = False
    default_currency = "INR"

    def _cities(self, f: SearchFilters) -> List[str]:
        picked = [c for c in locations.expand(f.locations) if c in locations.COORDS or c in SLUGS] if f.locations else []
        names = picked or config.ALLEVENTS_CITIES
        return list(dict.fromkeys(SLUGS.get(c, c.lower().replace(" ", "-")) for c in names))[:10]

    def signature(self, f: SearchFilters) -> str:
        return ",".join(self._cities(f))

    async def _city(self, ctx: FetchContext, slug: str) -> List[Hackathon]:
        url = f"https://allevents.in/{slug}/hackathons"
        try:
            html = await get_text(ctx.client, url)
        except Exception as e:
            if "404" in str(e):
                log.info("%s: AllEvents has no hackathons page for this city", slug)
                ctx.tick("cities")
                return []
            raise
        out: Dict[str, Hackathon] = {}
        for d in events_in_html(html):
            h = self.from_generic(d, url)
            if h.url:
                out[h.url.split("?")[0]] = h
        for card in card_links(soupify(html), url, CARD):
            key = card["url"].split("?")[0]
            if key in out or not find_dates_in_text(card["text"], 1):
                continue
            parts = [p.strip() for p in card["text"].split("|") if p.strip()]
            title = card["title"]
            if find_dates_in_text(title, 1) and len(parts) > 1:      # anchor wrapped the date line
                title = next((p for p in parts if not find_dates_in_text(p, 1)), title)
            city = re.search(r"allevents\.in/([a-z-]+)/", key)
            out[key] = self.from_card({"title": clean_text(title, 160), "url": key, "text": card["text"]},
                                      location=(city.group(1) if city else slug).replace("-", " ").title())
        log.info("%s: %d events", slug, len(out))
        ctx.tick("cities")
        return list(out.values())

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        cities = self._cities(ctx.filters)
        ctx.step(f"cities: {', '.join(cities)}", done=0, total=len(cities))
        res = await gather_limited([self._city(ctx, c) for c in cities], 4)
        out: Dict[str, Hackathon] = {}
        for c, r in zip(cities, res):
            if isinstance(r, Exception):
                ctx.warn(f"{c}: {r}")
                continue
            for h in r:
                out.setdefault((h.url or h.title), h)
        ctx.report_total(len(out), "events on the city pages")
        return list(out.values())
