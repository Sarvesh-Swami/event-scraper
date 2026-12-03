"""Bevy - the community platform behind several official developer communities.
Every Bevy site has the same public API:

  GET https://<site>/api/event/?status=Live&page_size=500&page=N&fields=...
Response: {"count", "pagination": {"next_page"}, "results": [...]}

Sites (checked 3 Dec 2026):
  * Google Developer Groups  gdg.community.dev                 ~709 live events worldwide
  * Salesforce Trailblazer   trailblazercommunitygroups.com    ~268
  * CNCF (cloud native)      community.cncf.io                 ~7
Events carry the chapter's city and country, so the Location filter works on them.
Event types come from the event's tags (Hackathon, Workshop, Conference...).
"""
from __future__ import annotations

import re
from typing import Dict, List

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text
from app.utils.http import get_json

FIELDS = ("id,title,start_date,end_date,url,event_type_title,description_short,"
          "audience_type,tags,venue_city,venue_name,chapter")
PAGE_SIZE = 500
MODES = {"IN_PERSON": "offline", "VIRTUAL": "online", "HYBRID": "hybrid"}


def kind_from_tags(tags: List[str], title: str) -> str:
    t = " ".join(tags + [title]).lower()
    if re.search(r"hack|buildathon|ideathon", t):
        return "hackathon"
    if re.search(r"devfest|summit|conference|\bkcd\b|kubernetes community day|dreamin", t):
        return "conference"
    if re.search(r"workshop|study jam|codelab|bootcamp|hands-on|training|certification", t):
        return "workshop"
    if re.search(r"competition|challenge", t):
        return "competition"
    return "event"


class BevyProcessor(BaseProcessor):
    """Base for one Bevy community site; subclasses set `site` and names."""
    site = ""
    community = ""            # used as organizer prefix
    hackathon_site = False
    category = "Official company & community"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        url = f"https://{self.site}/api/event/"
        rows: List[Dict] = []
        page, total = 1, None
        while True:
            j = await get_json(ctx.client, url, params={"status": "Live", "page_size": PAGE_SIZE,
                                                        "page": page, "fields": FIELDS})
            got = j.get("results") or []
            rows += got
            if total is None:
                total = int(j.get("count") or len(got))
                ctx.report_total(total, "live events")
            pages = -(-total // PAGE_SIZE) or 1
            ctx.step(f"page {page}/{pages}: {len(got)} events", done=page, total=pages)
            nxt = (j.get("pagination") or {}).get("next_page")
            if not nxt or not got or len(rows) >= ctx.filters.max_per_site:
                break
            page = int(nxt)
        log.info("%d live events read", len(rows))
        return [self._map(e) for e in rows[: ctx.filters.max_per_site]]

    def _map(self, e: Dict) -> Hackathon:
        ch = e.get("chapter") or {}
        tags = e.get("tags") or []
        tags = [t if isinstance(t, str) else (t.get("name") or "") for t in tags]
        city = e.get("venue_city") if e.get("venue_city") not in (None, "", "None") else ch.get("city")
        country = ch.get("country_name") or ch.get("country")
        mode = MODES.get(str(e.get("audience_type") or "").upper())
        title = clean_text(e.get("title")) or "Untitled"
        etype = str(e.get("event_type_title") or "")
        return self.make(
            title=title,
            url=e.get("url"),
            organizer=" - ".join(x for x in [self.community, ch.get("title")] if x),
            description=clean_text(e.get("description_short"), 300),
            start_date=parse_date((e.get("start_date") or "")[:10]),
            end_date=parse_date((e.get("end_date") or "")[:10]),
            mode=mode,
            location=None if mode == "online" else ", ".join(x for x in [city, country] if x) or None,
            is_free=False if "paid" in etype.lower() else (True if "free" in etype.lower() else None),
            themes=[t for t in tags if t][:6],
            kind=kind_from_tags(tags, title),
        )

