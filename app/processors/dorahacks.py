"""DoraHacks - global hackathon platform (AI, Web3, quantum). JSON API the site uses:

  GET https://dorahacks.io/api/v1/hub/hackathons?page=N&page_size=24[&status=ongoing|upcoming]
Response: {"count", "next", "results": [...]}   (needs a normal browser User-Agent + Referer)
Checked 3 Dec 2026: 849 in total, of which ongoing 8 + upcoming 1 are still open.
Event page: https://dorahacks.io/hackathon/<uname>
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

from app.filters import window_is_past
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import clean_text
from app.utils.http import get_json
from app.utils.prizes import to_usd

API = "https://dorahacks.io/api/v1/hub/hackathons"
HEADERS = {"Referer": "https://dorahacks.io/hackathon", "Accept": "application/json, text/plain, */*"}
PAGE_SIZE = 24
PAST_PAGES = 5


def _ts(v):
    try:
        return datetime.fromtimestamp(int(v), tz=timezone.utc).date() if v else None
    except (TypeError, ValueError, OSError):
        return None


class DoraHacksProcessor(BaseProcessor):
    key = "dorahacks"
    name = "DoraHacks"
    homepage = "https://dorahacks.io/hackathon"
    method = "JSON API (dorahacks.io/api/v1/hub/hackathons): ongoing + upcoming"
    category = "Hackathon platforms"

    def signature(self, f: SearchFilters) -> str:
        return "past" if window_is_past(f) else "open"

    async def _pages(self, ctx: FetchContext, status, max_pages: int) -> List[Dict]:
        rows, page, count = [], 1, None
        while page <= max_pages:
            params = {"page": page, "page_size": PAGE_SIZE}
            if status:
                params["status"] = status
            j = await get_json(ctx.client, API, params=params, headers=HEADERS)
            got = j.get("results") or []
            rows += got
            if count is None:
                count = int(j.get("count") or len(got))
            log.info("%s page %d: %d hackathons (site says %d)", status or "all", page, len(got), count)
            if not j.get("next") or not got:
                break
            page += 1
        ctx.report_total(min(count or 0, max_pages * PAGE_SIZE), f"{status or 'all'} hackathons")
        ctx.tick("lists")
        return rows

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        if window_is_past(ctx.filters):
            ctx.step("newest past hackathons", done=0, total=1)
            rows = await self._pages(ctx, None, PAST_PAGES)
        else:
            ctx.step("ongoing + upcoming", done=0, total=2)
            rows = await self._pages(ctx, "ongoing", 20) + await self._pages(ctx, "upcoming", 20)
        seen, out = set(), []
        for r in rows:
            if r.get("id") not in seen:
                seen.add(r.get("id"))
                out.append(self._map(r))
        return out

    def _map(self, r: Dict) -> Hackathon:
        amount, token = r.get("bonus_price"), str(r.get("bonus_token") or "USD").upper()
        usd = None
        if isinstance(amount, (int, float)) and amount > 0:
            usd = to_usd(amount, token) if token in ("USD", "USDC", "USDT", "INR", "EUR") else None
            if token in ("USDC", "USDT"):
                usd = float(amount)
        venue = str(r.get("venue_form") or "")
        mode = "online" if venue.lower() == "virtual" else ("hybrid" if "hybrid" in venue.lower()
                                                            else ("offline" if venue else None))
        loc = ", ".join(x for x in [r.get("venue_name"), r.get("venue_address")] if x) or None
        tags = [t.strip() for t in str(r.get("tags") or "").split(",") if t.strip()]
        return self.make(
            title=clean_text(r.get("title")) or "Untitled",
            url=f"https://dorahacks.io/hackathon/{r.get('uname')}" if r.get("uname") else None,
            organizer=(r.get("owner") or {}).get("name"),
            start_date=_ts(r.get("timeline_start")),
            end_date=_ts(r.get("timeline_end")),
            deadline=_ts(r.get("timeline_end")),
            mode=mode, location=loc,
            prize_text=(f"{amount:,.0f} {token}" if amount else None),
            prize_usd=usd, has_prize=bool(amount) if amount is not None else None,
            themes=tags[:8],
            registrations=r.get("hackers_count"),
            status="winners announced" if r.get("winner_announced") else None,
        )
