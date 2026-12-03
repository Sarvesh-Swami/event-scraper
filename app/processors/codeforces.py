"""Codeforces - coding contests. Official API:

  GET https://codeforces.com/api/contest.list?gym=false  (phase BEFORE = upcoming, CODING = running)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.http import get_json


def _utc(ts):
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).date()
    except (TypeError, ValueError, OSError):
        return None


class CodeforcesProcessor(BaseProcessor):
    key = "codeforces"
    name = "Codeforces"
    homepage = "https://codeforces.com/contests"
    method = "Official API (codeforces.com/api/contest.list): upcoming + running contests"
    category = "Competitions & contests"
    hackathon_site = False
    default_kind = "contest"
    organizer = "Codeforces"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("contest list", done=0, total=1)
        j = await get_json(ctx.client, "https://codeforces.com/api/contest.list", params={"gym": "false"})
        if j.get("status") != "OK":
            raise RuntimeError(f"Codeforces API: {j.get('comment') or j.get('status')}")
        rows = [c for c in j.get("result") or [] if c.get("phase") in ("BEFORE", "CODING")]
        ctx.report_total(len(rows), "upcoming + running contests")
        ctx.step(f"{len(rows)} contests", done=1, total=1)
        out = []
        for c in rows:
            start = _utc(c.get("startTimeSeconds"))
            end = _utc((c.get("startTimeSeconds") or 0) + (c.get("durationSeconds") or 0)) if start else None
            out.append(self.make(
                title=c.get("name") or "Untitled", url=f"https://codeforces.com/contests/{c.get('id')}",
                start_date=start, end_date=end, mode="online", is_free=True,
                description=f"{c.get('type')} rules, {int((c.get('durationSeconds') or 0) / 60)} min"))
        return out
