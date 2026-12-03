"""Zindi - AI / data science competitions with prizes.

  GET https://api.zindi.africa/v1/competitions?page=N&per_page=100
meta.open_count tells how many are open; we page until all open ones are seen.
"""
from __future__ import annotations

from typing import List

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.http import get_json
from app.utils.prizes import parse_prize


class ZindiProcessor(BaseProcessor):
    key = "zindi"
    name = "Zindi"
    homepage = "https://zindi.africa/competitions"
    method = "Public JSON API (api.zindi.africa/v1/competitions)"
    category = "Competitions & contests"
    hackathon_site = False
    default_kind = "competition"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        rows, page = [], 0
        while True:
            j = await get_json(ctx.client, "https://api.zindi.africa/v1/competitions",
                               params={"page": page, "per_page": 100})
            got = j.get("data") or []
            meta = j.get("meta") or {}
            rows += got
            open_count = int(meta.get("open_count") or 0)
            pages = -(-int(meta.get("total_count") or len(got)) // 100)
            found_open = sum(1 for x in rows if x.get("open"))
            ctx.step(f"page {page + 1}: {found_open}/{open_count} open found", done=page + 1, total=pages)
            # stop once every open competition has been seen (the API counts them for us)
            if found_open >= open_count or not got or page + 1 >= pages:
                break
            page += 1
        opened = [x for x in rows if x.get("open")]
        ctx.report_total(open_count or len(opened), "open competitions")
        log.info("%d competitions read, %d open", len(rows), len(opened))
        out = []
        for c in opened:
            usd, _ = parse_prize(str(c.get("reward") or "").replace(" ", ","), "USD", require_currency=False)
            out.append(self.make(
                title=c.get("title") or "Untitled", url=f"https://zindi.africa/competitions/{c.get('id')}",
                organizer=c.get("organization") if isinstance(c.get("organization"), str) else None,
                start_date=parse_date((c.get("start_time") or "")[:10]), end_date=parse_date((c.get("end_time") or "")[:10]),
                deadline=parse_date((c.get("entries_close_at") or c.get("end_time") or "")[:10]),
                mode="online", prize_text=c.get("reward") or None, prize_usd=usd or None,
                has_prize=bool(c.get("reward")) if c.get("reward_type") == "prize" else (False if c.get("reward") in (None, "") else None),
                registrations=c.get("participations_count"),
                themes=[x for x in ["Beginner friendly" if c.get("is_beginner_friendly") else None] if x],
                kind="hackathon" if str(c.get("kind")) == "hackathon" else "competition"))
        return out
