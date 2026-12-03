"""CodeChef - coding contests (India).

  GET https://www.codechef.com/api/list/contests/all  -> present_contests + future_contests
"""
from __future__ import annotations

from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.http import get_json


class CodeChefProcessor(BaseProcessor):
    key = "codechef"
    name = "CodeChef"
    homepage = "https://www.codechef.com/contests"
    method = "Public JSON API (codechef.com/api/list/contests/all): running + upcoming contests"
    category = "Competitions & contests"
    hackathon_site = False
    default_kind = "contest"
    organizer = "CodeChef"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("contest list", done=0, total=1)
        j = await get_json(ctx.client, "https://www.codechef.com/api/list/contests/all")
        rows = (j.get("present_contests") or []) + (j.get("future_contests") or [])
        ctx.report_total(len(rows), "running + upcoming contests")
        ctx.step(f"{len(rows)} contests", done=1, total=1)
        return [self.make(
            title=c.get("contest_name") or c.get("contest_code") or "Untitled",
            url=f"https://www.codechef.com/{c.get('contest_code')}",
            start_date=parse_date((c.get("contest_start_date_iso") or "")[:10]),
            end_date=parse_date((c.get("contest_end_date_iso") or "")[:10]),
            mode="online", is_free=True,
            description=f"{c.get('contest_duration')} min contest" if c.get("contest_duration") else None)
            for c in rows]
