"""Superteam Earn - Solana ecosystem bounties and hackathons with USDC rewards.

  GET https://earn.superteam.fun/api/listings  (returns the featured open listings only)
"""
from __future__ import annotations

from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.http import get_json


class SuperteamProcessor(BaseProcessor):
    key = "superteam"
    name = "Superteam Earn"
    homepage = "https://earn.superteam.fun/"
    method = "Public JSON API (earn.superteam.fun/api/listings) - featured open listings"
    category = "Competitions & contests"
    hackathon_site = False
    default_kind = "bounty"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("open listings", done=0, total=1)
        rows = await get_json(ctx.client, "https://earn.superteam.fun/api/listings")
        ctx.report_total(len(rows), "listings (the public API returns the featured ones only)")
        ctx.step(f"{len(rows)} listings", done=1, total=1)
        out = []
        for r in rows:
            amt, token = r.get("rewardAmount"), str(r.get("token") or "USDC").upper()
            usd = float(amt) if amt and token in ("USDC", "USDT", "USD") else None
            t = str(r.get("type") or "bounty").lower()
            out.append(self.make(
                title=r.get("title") or "Untitled",
                url=f"https://earn.superteam.fun/listing/{r.get('slug')}" if r.get("slug") else None,
                organizer=(r.get("sponsor") or {}).get("name"),
                deadline=parse_date((r.get("deadline") or "")[:10]),
                end_date=parse_date((r.get("deadline") or "")[:10]),
                mode="online",
                prize_text=f"{amt:,.0f} {token}" if amt else None, prize_usd=usd, has_prize=bool(amt) if amt is not None else None,
                status=str(r.get("status") or "").lower() or None,
                themes=[t],
                kind="hackathon" if t == "hackathon" else "bounty"))
        return out
