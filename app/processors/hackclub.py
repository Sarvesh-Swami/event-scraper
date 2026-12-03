"""Hack Club - open-source list of student hackathons worldwide.

  GET https://hackathons.hackclub.com/api/events/upcoming
"""
from __future__ import annotations

from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.http import get_json


class HackClubProcessor(BaseProcessor):
    key = "hackclub"
    name = "Hack Club Hackathons"
    homepage = "https://hackathons.hackclub.com/"
    method = "Public JSON API (hackathons.hackclub.com/api/events/upcoming)"
    category = "Hackathon platforms"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("upcoming list", done=0, total=1)
        rows = await get_json(ctx.client, "https://hackathons.hackclub.com/api/events/upcoming")
        ctx.report_total(len(rows))
        ctx.step(f"{len(rows)} upcoming", done=1, total=1)
        out = []
        for r in rows:
            mode = "online" if r.get("virtual") else ("hybrid" if r.get("hybrid") else "offline")
            loc = ", ".join(x for x in [r.get("city"), r.get("state"), r.get("country")] if x) or None
            out.append(self.make(
                title=r.get("name") or "Untitled", url=r.get("website"),
                organizer="Hack Club" if r.get("hack_club_event") else ("MLH" if r.get("mlhAssociated") else None),
                start_date=parse_date((r.get("start") or "")[:10]), end_date=parse_date((r.get("end") or "")[:10]),
                mode=mode, location=None if mode == "online" else loc,
                themes=[x for x in ["MLH member" if r.get("mlhAssociated") else None,
                                    "APAC" if r.get("apac") else None] if x]))
        return out
