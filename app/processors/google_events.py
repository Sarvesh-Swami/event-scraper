"""Google for Developers - official events page (developers.google.com/events).
Server-rendered cards (featured + event grid): product eyebrow (Google Cloud,
Google Maps...), title and description, linking to the event's own site. Cards
in the "Past events" section are skipped. Dates come from the card text when given.
"""
from __future__ import annotations

from typing import List
from urllib.parse import urljoin

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import clean_text, soupify
from app.utils.http import get_text

URL = "https://developers.google.com/events"


class GoogleEventsProcessor(BaseProcessor):
    key = "google_events"
    name = "Google for Developers Events"
    homepage = URL
    method = "Official events page cards (upcoming only)"
    category = "Official company & community"
    hackathon_site = False
    organizer = "Google"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading events page", done=0, total=1)
        soup = soupify(await get_text(ctx.client, URL))
        out, seen = [], set()
        for card in soup.select(".featured-card, .article-card, .featured-event-container"):
            section = card.find_parent(["section", "div"], class_=lambda c: c and "past" in " ".join(c).lower())
            heading = card.find_previous(["h2", "h3"])
            if section is not None or (heading and "past" in heading.get_text().lower()):
                continue
            a = card if card.name == "a" else card.find("a", href=True)
            if not a or not a.get("href"):
                continue
            url = urljoin(URL, a["href"]).split("?utm")[0]
            if url in seen:
                continue
            seen.add(url)
            parts = [p for p in card.get_text("|", strip=True).split("|")
                     if p.strip() and p.strip() not in ("arrow_forward", "arrow_outward")]
            if not parts:
                continue
            eyebrow = card.select_one(".card-eyebrow")
            title_el = card.select_one(".card-title, h3, h4")
            org = clean_text(eyebrow.get_text(" ")) if eyebrow else parts[0]
            if title_el:
                title = clean_text(title_el.get_text(" "))
            elif parts[0].isupper():                 # featured card: eyebrow is the event name
                title = parts[0].title()
            else:
                title = parts[min(1, len(parts) - 1)]
            text = " ".join(parts)
            low = text.lower()
            kind = ("conference" if any(w in low for w in ("summit", "conference", "next", "i/o", "devfest"))
                    else "workshop" if any(w in low for w in ("lab", "workshop", "session", "hands-on")) else None)
            out.append(self.from_card({"title": title, "url": url, "text": text},
                                      organizer=f"Google - {org}" if org and org != title else "Google",
                                      description=clean_text(text, 300), kind=kind))
        ctx.report_total(len(out), "upcoming event cards")
        ctx.step(f"{len(out)} events", done=1, total=1)
        return out
