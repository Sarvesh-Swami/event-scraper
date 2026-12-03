"""Microsoft Reactor - Microsoft's official developer events (AI skilling,
livestreams, in-person sessions). JSON API used by the site:

  GET https://developer.microsoft.com/reactor/api/events?page=N
Response: {"currentPage", "totalPages", "totalItems", "items": [...]}   (10 per page)
"""
from __future__ import annotations

from typing import Dict, List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text
from app.utils.http import gather_limited, get_json

API = "https://developer.microsoft.com/reactor/api/events"


class ReactorProcessor(BaseProcessor):
    key = "reactor"
    name = "Microsoft Reactor"
    homepage = "https://developer.microsoft.com/reactor/"
    method = "JSON API (developer.microsoft.com/reactor/api/events), all pages"
    category = "Official company & community"
    hackathon_site = False
    default_kind = "workshop"
    organizer = "Microsoft Reactor"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        first = await get_json(ctx.client, API, params={"page": 1})
        items = list(first.get("items") or [])
        pages = int(first.get("totalPages") or 1)
        ctx.report_total(int(first.get("totalItems") or len(items)))
        ctx.step(f"page 1/{pages}", done=1, total=pages)
        if pages > 1:
            res = await gather_limited([get_json(ctx.client, API, params={"page": p}) for p in range(2, pages + 1)],
                                       4, on_done=lambda: ctx.tick("pages"))
            for p, r in zip(range(2, pages + 1), res):
                if isinstance(r, Exception):
                    ctx.warn(f"page {p} failed: {r}")
                else:
                    items += r.get("items") or []
        seen, out = set(), []
        for it in items:
            if it.get("id") in seen or it.get("isTestEvent"):
                continue
            seen.add(it.get("id"))
            out.append(self._map(it))
        return out[: ctx.filters.max_per_site]

    def _map(self, it: Dict) -> Hackathon:
        formats = [str(x) for x in it.get("formats") or []]
        in_person = bool(it.get("hasInPersonSession")) or any("person" in x.lower() for x in formats)
        live = bool(it.get("hasLivestreamSession")) or any("livestream" in x.lower() for x in formats)
        mode = "hybrid" if (in_person and live) or it.get("isHybrid") else ("offline" if in_person else "online")
        loc = it.get("locationDisplayCity") or it.get("locationDisplayAddress")
        etype = str(it.get("eventType") or "")
        title = clean_text(it.get("title")) or "Untitled"
        kind = "conference" if "conference" in etype.lower() else None
        return self.make(
            title=title,
            url=it.get("primaryRegistrationUrl") or f"https://developer.microsoft.com/reactor/events/{it.get('id')}/",
            description=clean_text(it.get("description"), 300),
            start_date=parse_date((it.get("startDateTimeUtc") or "")[:10]),
            end_date=parse_date((it.get("endDateTimeUtc") or "")[:10]),
            mode=mode,
            location=clean_text(loc) if in_person and loc else None,
            is_free=True,
            themes=[x for x in [it.get("eventTopic"), it.get("contentLevel")] + formats if x][:6],
            kind=kind,
        )
