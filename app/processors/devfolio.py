"""Devfolio - India's largest hackathon platform. Public JSON API:

  GET https://api.devfolio.co/api/hackathons?filter=<application_open|upcoming|live>&page=N&limit=20
Response: {"result": [...], "count", "pages"}
Event page: https://<slug>.devfolio.co/
Checked 3 Dec 2026: application_open 23, upcoming 5, live 1 (past 1767).
The list has no prize amounts; those stay "unknown".
"""
from __future__ import annotations

from typing import Dict, List

from app.filters import window_is_past
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text
from app.utils.http import gather_limited, get_json

API = "https://api.devfolio.co/api/hackathons"
LIMIT = 20
PAST_PAGES = 5   # newest 100 past hackathons when your dates are in the past


class DevfolioProcessor(BaseProcessor):
    key = "devfolio"
    name = "Devfolio"
    homepage = "https://devfolio.co/hackathons"
    method = "Public JSON API (api.devfolio.co): open, upcoming and live hackathons"
    category = "Hackathon platforms"
    default_currency = "INR"

    def _filters(self, f: SearchFilters) -> List[str]:
        return ["past"] if window_is_past(f) else ["application_open", "upcoming", "live"]

    def signature(self, f: SearchFilters) -> str:
        return ",".join(self._filters(f))

    async def _list(self, ctx: FetchContext, flt: str) -> List[Dict]:
        first = await get_json(ctx.client, API, params={"filter": flt, "page": 1, "limit": LIMIT})
        rows = list(first.get("result") or [])
        pages = int(first.get("pages") or 1)
        count = int(first.get("count") or len(rows))
        if flt == "past":
            pages = min(pages, PAST_PAGES)
            count = min(count, PAST_PAGES * LIMIT)
        ctx.report_total(count, f"'{flt}' hackathons")
        if pages > 1:
            res = await gather_limited([get_json(ctx.client, API, params={"filter": flt, "page": p, "limit": LIMIT})
                                        for p in range(2, pages + 1)], 4)
            for r in res:
                if isinstance(r, Exception):
                    ctx.warn(f"{flt}: a page failed: {r}")
                else:
                    rows += r.get("result") or []
        log.info("%s: %d hackathons in %d page(s)", flt, len(rows), pages)
        ctx.tick("lists")
        return rows

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        flts = self._filters(ctx.filters)
        ctx.step(f"lists: {', '.join(flts)}", done=0, total=len(flts))
        res = await gather_limited([self._list(ctx, x) for x in flts], 3)
        seen, out = set(), []
        for flt, r in zip(flts, res):
            if isinstance(r, Exception):
                ctx.warn(f"{flt} failed: {r}")
                continue
            for h in r:
                if h.get("uuid") in seen:
                    continue
                seen.add(h.get("uuid"))
                out.append(self._map(h))
        return out

    def _map(self, h: Dict) -> Hackathon:
        st = h.get("hackathon_setting") or {}
        online = h.get("is_online")
        hybrid = st.get("is_hybrid")
        mode = "hybrid" if hybrid else ("online" if online else ("offline" if online is False else None))
        loc = h.get("location") or ", ".join(x for x in [h.get("city"), h.get("state"), h.get("country")] if x) or None
        sub = st.get("subdomain") or h.get("slug")
        return self.make(
            title=clean_text(h.get("name")) or "Untitled",
            url=f"https://{sub}.devfolio.co/" if sub else None,
            organizer=clean_text((h.get("hackathon_brand") or {}).get("name")) if isinstance(h.get("hackathon_brand"), dict) else None,
            description=clean_text(h.get("tagline"), 300),
            start_date=parse_date(h.get("starts_at")),
            end_date=parse_date(h.get("ends_at")),
            deadline=parse_date(st.get("reg_ends_at")),
            mode=mode,
            location=None if online and not hybrid else loc,
            is_free=(not st["paid"]) if isinstance(st.get("paid"), bool) else None,
            themes=[t.get("name") for t in h.get("themes") or [] if isinstance(t, dict) and t.get("name")],
            registrations=h.get("participants_count"),
            kind="hackathon" if str(h.get("type") or "HACKATHON").upper() == "HACKATHON" else "event",
        )
