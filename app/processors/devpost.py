"""Devpost - undocumented public JSON API used by devpost.com/hackathons.

GET https://devpost.com/api/hackathons?page=N&per_page=40&status[]=open&status[]=upcoming
Returns {"hackathons": [...], "meta": {"total_count", "per_page"}}.
per_page is honoured up to 40 (default 9). We page until we have total_count.
"""
from __future__ import annotations

import math
from typing import List

from app.filters import window_is_past
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_range
from app.utils.extract import clean_text
from app.utils.http import gather_limited, get_json
from app.utils.prizes import parse_prize

API = "https://devpost.com/api/hackathons"
PER_PAGE = 40


class DevpostProcessor(BaseProcessor):
    key = "devpost"
    name = "Devpost"
    homepage = "https://devpost.com/hackathons"
    method = "Public JSON API (devpost.com/api/hackathons), 40 per page"
    category = "Hackathon platforms"

    def signature(self, f: SearchFilters) -> str:
        return f"{'past' if window_is_past(f) else 'live'}|{f.mode}|{f.max_per_site}"

    def _params(self, f: SearchFilters, page: int):
        p = [("page", str(page)), ("per_page", str(PER_PAGE))]
        statuses = ["ended"] if window_is_past(f) else ["upcoming", "open"]
        p += [("status[]", s) for s in statuses]
        if f.mode == "online":
            p.append(("challenge_type[]", "online"))
        elif f.mode == "offline":
            p.append(("challenge_type[]", "in-person"))
        return p

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        f = ctx.filters
        ctx.step("page 1", done=0, total=1)
        first = await get_json(ctx.client, API, params=self._params(f, 1))
        items = list(first.get("hackathons") or [])
        meta = first.get("meta") or {}
        per = int(meta.get("per_page") or len(items) or 9)
        total = int(meta.get("total_count") or len(items))
        ctx.report_total(total)
        pages = max(1, math.ceil(min(total, f.max_per_site) / per))
        ctx.step(f"page 1/{pages}: {len(items)} hackathons", done=1, total=pages)
        if pages > 1:
            res = await gather_limited(
                [get_json(ctx.client, API, params=self._params(f, p)) for p in range(2, pages + 1)],
                5, on_done=lambda: ctx.tick("pages"))
            for p, r in zip(range(2, pages + 1), res):
                if isinstance(r, Exception):
                    ctx.warn(f"page {p} failed: {r}")
                    continue
                rows = r.get("hackathons") or []
                log.info("page %d/%d: %d hackathons", p, pages, len(rows))
                items.extend(rows)
        return [self._map(h) for h in items[: f.max_per_site]]

    def _map(self, h: dict) -> Hackathon:
        start, end = parse_range(h.get("submission_period_dates"))
        prize_txt = clean_text(h.get("prize_amount"))
        usd, _ = parse_prize(prize_txt or "", "USD", require_currency=False)
        counts = h.get("prizes_counts") or {}
        cash, other = int(counts.get("cash") or 0), int(counts.get("other") or 0)
        has = bool((usd or 0) > 0 or cash or other)
        if not usd:
            prize_txt = (f"{cash} cash / {other} other prizes" if has else None)
        loc = (h.get("displayed_location") or {}).get("location")
        mode = "online" if (loc or "").strip().lower() == "online" else ("offline" if loc else None)
        notes = [h.get("time_left_to_submission")]
        if h.get("invite_only"):
            notes.append("Invite only")
        return self.make(
            title=h.get("title") or "Untitled",
            url=h.get("url"),
            organizer=h.get("organization_name"),
            start_date=start, end_date=end, deadline=end,
            mode=mode, location=loc,
            prize_text=prize_txt, prize_usd=usd or None, has_prize=has,
            is_free=True,
            themes=[t.get("name") for t in h.get("themes") or [] if t.get("name")],
            registrations=h.get("registrations_count"),
            status=h.get("open_state"),
            description=" · ".join(n for n in notes if n) or None,
        )
