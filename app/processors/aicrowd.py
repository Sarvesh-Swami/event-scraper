"""AIcrowd - AI/ML research challenges with prize money. /challenges is
server-rendered: each card shows round status ("Round 2: Completed"), title,
tagline, prize ("$150,000+ Prize Money") and the hosts. Cards have no dates;
the status tells whether a challenge is still running.
"""
from __future__ import annotations

import re
from typing import List
from urllib.parse import urljoin

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import clean_text, soupify
from app.utils.http import get_text
from app.utils.prizes import parse_prize

URL = "https://www.aicrowd.com/challenges"
HREF = re.compile(r"^/challenges/[a-z0-9-]+$")
STATUS = re.compile(r"^(?:.*?:\s*)?(Completed|Active|Starting soon|Upcoming|Ongoing|Running|Live)", re.I)


class AIcrowdProcessor(BaseProcessor):
    key = "aicrowd"
    name = "AIcrowd"
    homepage = URL
    method = "Challenge cards on /challenges (status + prize, no dates)"
    category = "Competitions & contests"
    hackathon_site = False
    default_kind = "competition"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading /challenges", done=0, total=1)
        html = await get_text(ctx.client, URL)
        out, seen = [], set()
        for a in soupify(html).find_all("a", href=True):
            if not HREF.match(a["href"]) or a["href"] in seen:
                continue
            node = a
            for _ in range(5):          # climb to the whole card
                if node.parent is not None and len(node.parent.get_text(" ", strip=True)) < 700:
                    node = node.parent
            parts = [p.strip() for p in node.get_text("|", strip=True).split("|") if p.strip()]
            if len(parts) < 2:
                continue
            seen.add(a["href"])
            m = STATUS.match(parts[0])
            status = m.group(1).lower() if m else None
            rest = parts[1:] if m else parts
            title = rest[0]
            tagline = rest[1] if len(rest) > 1 and "prize" not in rest[1].lower() else None
            prize_line = next((p for p in parts if "prize money" in p.lower()), None)
            usd = None
            if prize_line:
                usd, _ = parse_prize(prize_line.replace("Prize Money", ""), "USD", require_currency=False)
            out.append(self.make(
                title=clean_text(title), url=urljoin(URL, a["href"]), description=clean_text(tagline, 300),
                organizer=parts[-1] if parts[-1] not in (title, prize_line) and not parts[-1].isdigit() else None,
                mode="online", status=status,
                prize_text=clean_text(prize_line), prize_usd=usd, has_prize=True if prize_line else None))
        ctx.report_total(len(out), "challenges on the first page")
        ctx.step(f"{len(out)} challenges", done=1, total=1)
        return out
