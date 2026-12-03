"""Commudle - public JSON API used by commudle.com/hackathons (found by watching
the page's network calls):

  GET https://json.commudle.com/api/v2/hackathons/public/all_hackathons
      ?when=future|past&limit=20&after=<cursor>
Response: {"data": {"total", "page_info": {"has_next_page", "end_cursor"},
                    "page": [{"cursor", "data": {...hackathon...}}]}}
"""
from __future__ import annotations

from datetime import timedelta
from typing import List

from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date, today
from app.utils.extract import clean_text, interpret_prize
from app.utils.http import get_json
from app.utils.prizes import money_text, to_usd

API = "https://json.commudle.com/api/v2/hackathons/public/all_hackathons"


class CommudleProcessor(BaseProcessor):
    key = "commudle"
    name = "Commudle"
    homepage = "https://www.commudle.com/hackathons"
    method = "Public JSON API (json.commudle.com/api/v2/hackathons)"
    category = "Hackathon platforms"
    default_currency = "INR"

    def _whens(self, f: SearchFilters) -> List[str]:
        whens = ["future"]
        if f.date_from is None or f.date_from < today() + timedelta(days=1):
            whens.append("past")   # running / recently finished events are under "past"
        if f.date_to and f.date_to < today():
            whens = ["past"]
        return whens

    def signature(self, f: SearchFilters) -> str:
        return f"{'+'.join(self._whens(f))}|{f.max_per_site}"

    async def _list(self, ctx: FetchContext, when: str, limit: int) -> List[dict]:
        out, cursor, page = [], None, 0
        while len(out) < limit:
            params = {"when": when, "limit": 20}
            if cursor:
                params["after"] = cursor
            data = (await get_json(ctx.client, API, params=params)).get("data") or {}
            page += 1
            if page == 1:
                t = int(data.get("total") or 0)
                if when == "future" or t <= limit:
                    ctx.report_total(t, f"{when} hackathons")
                else:
                    ctx.report_total(limit, f"{when} hackathons (newest {limit} of {t} read on purpose)")
            rows = [p.get("data") or {} for p in data.get("page") or []]
            out += rows
            total = data.get("total") or 0
            ctx.step(f"{when} page {page}: {len(rows)} rows ({len(out)}/{min(total, limit)})",
                     done=ctx.status.done + 1, total=max(ctx.status.total, ctx.status.done + 1))
            info = data.get("page_info") or {}
            cursor = info.get("end_cursor")
            if not info.get("has_next_page") or not cursor:
                break
        return out[:limit]

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        f = ctx.filters
        rows: List[dict] = []
        log.info("lists to read: %s (past list = running/finished events, newest 40 only)",
                 ", ".join(self._whens(f)))
        for when in self._whens(f):
            # past list is long; only its newest pages matter for current searches
            limit = f.max_per_site if when == "future" or len(self._whens(f)) == 1 else 40
            rows += await self._list(ctx, when, limit)
        return [self._map(h) for h in rows]

    def _map(self, h: dict) -> Hackathon:
        community = h.get("community") or {}
        slug, cslug = h.get("slug"), community.get("slug")
        url = (f"https://www.commudle.com/communities/{cslug}/hackathons/{slug}" if cslug and slug
               else f"https://www.commudle.com/hackathons/{slug}" if slug else None)
        prize = h.get("total_prize_amount")
        prize_text, usd, has = None, None, None
        if isinstance(prize, dict) and prize:
            parts, usd = [], 0.0
            for cur, amt in prize.items():
                try:
                    amt = float(amt)
                except (TypeError, ValueError):
                    continue
                if amt > 0:
                    parts.append(money_text(amt, cur.upper()))
                    usd += to_usd(amt, cur)
            has = bool(parts)
            prize_text = " + ".join(parts) or None
            usd = usd or None
        elif prize is not None:
            prize_text, usd, has = interpret_prize(prize, "INR")
        loc_type = str(h.get("hackathon_location_type") or "").lower()
        mode = {"online": "online", "offline": "offline", "hybrid": "hybrid",
                "in_person": "offline"}.get(loc_type)
        desc = clean_text(h.get("tagline")) or clean_text(h.get("description"), 300)
        return self.make(
            title=clean_text(h.get("name")) or "Untitled",
            url=url,
            organizer=community.get("name"),
            description=desc,
            start_date=parse_date(h.get("start_date")),
            end_date=parse_date(h.get("end_date")),
            mode=mode,
            prize_text=prize_text, prize_usd=usd, has_prize=has,
            themes=[t for t in [clean_text(h.get("hackathon_theme"))] if t],
            registrations=h.get("interested_members_count"),
            status=h.get("status"),
        )
