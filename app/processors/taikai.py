"""TAIKAI - global hackathon platform. taikai.network/hackathons embeds an Apollo
(GraphQL) cache in the page: Challenge records (name, prize, organization,
participants) whose dates are in linked ChallengeStep records.

The page holds the 20 most recent challenges; the site total (shown in the
report) includes closed ones. If all 20 are still open there may be more, and
the report says so.
Event page: https://taikai.network/<org-slug>/hackathons/<slug>
"""
from __future__ import annotations

import json
import re
from typing import List

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text
from app.utils.http import get_text
from app.utils.prizes import to_usd

URL = "https://taikai.network/hackathons"


class TaikaiProcessor(BaseProcessor):
    key = "taikai"
    name = "TAIKAI"
    homepage = URL
    method = "Embedded GraphQL cache on the hackathons page (20 newest)"
    category = "Hackathon platforms"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading hackathons page", done=0, total=1)
        html = await get_text(ctx.client, URL)
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        if not m:
            raise RuntimeError("page data not found; TAIKAI may have changed its site")
        ap = json.loads(m.group(1))["props"].get("apolloState") or {}

        def ref(x):
            return ap.get(x["__ref"], {}) if isinstance(x, dict) and "__ref" in x else (x or {})

        info = next((v for k, v in (ap.get("ROOT_QUERY") or {}).items() if k.startswith("challengesPageInfo")), {})
        challenges = [v for k, v in ap.items() if k.startswith("Challenge:")]
        site_total = int(info.get("recordCount") or len(challenges))
        out = []
        for c in challenges:
            steps = [ref(s) for s in c.get("steps") or []]
            dates = sorted(d for d in (parse_date((s.get("startDate") or "")[:10]) for s in steps) if d)
            org = ref(c.get("organization"))
            cur = ref(c.get("prizeCurrency")).get("name") or "USD"
            prize = c.get("prize")
            amount = prize / (10 ** int(c.get("prizeDecimals") or 0)) if isinstance(prize, (int, float)) else None
            current = ref(c.get("currentStep")).get("name")
            out.append(self.make(
                title=clean_text(c.get("name")) or "Untitled",
                url=f"https://taikai.network/{org.get('slug')}/hackathons/{c.get('slug')}" if org.get("slug") else URL,
                organizer=org.get("name"),
                description=clean_text(c.get("shortDescription"), 300),
                start_date=dates[0] if dates else None,
                end_date=dates[-1] if dates else None,
                prize_text=f"{amount:,.0f} {cur}" if amount else None,
                prize_usd=to_usd(amount, cur) if amount else None,
                has_prize=bool(amount) if amount is not None else None,
                registrations=c.get("participantsCount"),
                status="closed" if c.get("isClosed") else (f"stage: {current}" if current else "open"),
                mode="online"))
        open_n = sum(1 for c in challenges if not c.get("isClosed"))
        ctx.report_total(len(challenges), f"newest challenges on the page ({site_total} incl. closed on the site)")
        if challenges and open_n == len(challenges):
            ctx.warn(f"all {len(challenges)} challenges on the page are open; older open ones may be missing")
        ctx.step(f"{len(out)} challenges ({open_n} open)", done=1, total=1)
        return out
