"""Lablab.ai - AI hackathons. lablab.ai now redirects to starfieldlabs.ai, whose
Connect API accepts plain JSON:

  POST https://starfieldlabs.ai/labs.events.v1.EventsService/ListOpenEvents  body {}
"""
from __future__ import annotations

from typing import List

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text
from app.utils.prizes import parse_prize


class LablabProcessor(BaseProcessor):
    key = "lablab"
    name = "Lablab.ai (Starfield Labs)"
    homepage = "https://starfieldlabs.ai/ai-hackathons"
    method = "Public Connect API (starfieldlabs.ai EventsService/ListOpenEvents) - open AI hackathons"
    category = "Hackathon platforms"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("open events", done=0, total=1)
        r = await ctx.client.post("https://starfieldlabs.ai/labs.events.v1.EventsService/ListOpenEvents",
                                  json={}, headers={"Content-Type": "application/json",
                                                    "Connect-Protocol-Version": "1"})
        log.info("POST ListOpenEvents -> %d (%d bytes)", r.status_code, len(r.content))
        r.raise_for_status()
        rows = r.json().get("summaries") or []
        ctx.report_total(len(rows), "open hackathons")
        ctx.step(f"{len(rows)} open", done=1, total=1)
        out = []
        for e in rows:
            summary = clean_text(e.get("summary"), 400)
            usd, snip = parse_prize(summary or "", "USD", require_currency=True)
            phase = str(e.get("phase") or "").replace("EVENT_PHASE_", "").lower() or None
            out.append(self.make(
                title=e.get("name") or "Untitled", url=e.get("url"), organizer="Lablab.ai / Starfield Labs",
                description=summary,
                start_date=parse_date((e.get("startsAt") or "")[:10]), end_date=parse_date((e.get("endsAt") or "")[:10]),
                deadline=parse_date(((e.get("enrollment") or {}).get("closesAt") or "")[:10]),
                mode="online" if summary and "online" in summary.lower() else None,
                prize_text=snip, prize_usd=usd, has_prize=True if usd else None,
                is_free=True if summary and "free to join" in summary.lower() else None,
                status=phase))
        return out
