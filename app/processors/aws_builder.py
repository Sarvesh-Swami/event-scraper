"""AWS Builder Center - the hackathons page loads its data from a public API
(found by watching the page's network calls; no login needed):

  GET https://api.builder.aws.com/sms/entities?eventCategory=HACKATHON&pageSize=100
      [&nextToken=...]
Response: {"entityInfoWithMetadataList": [...], "nextToken": "..."}  (token only when more)
Event page: https://builder.aws.com/build/hackathons/{eventId}/{slug}
"""
from __future__ import annotations

import re
from typing import List

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text, prize_from_text
from app.utils.http import get_json

API = "https://api.builder.aws.com/sms/entities"
HEADERS = {"Origin": "https://builder.aws.com", "Referer": "https://builder.aws.com/"}
MAX_PAGES = 50


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")


class AWSBuilderProcessor(BaseProcessor):
    key = "aws_builder"
    name = "AWS Builder Center"
    homepage = "https://builder.aws.com/build/hackathons"
    method = "Public JSON API (api.builder.aws.com/sms/entities), follows nextToken"
    category = "Official company & community"
    organizer = "AWS"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        rows: List[dict] = []
        token, page = None, 0
        while page < MAX_PAGES:
            page += 1
            ctx.step(f"page {page}", done=page - 1, total=0)
            params = {"eventCategory": "HACKATHON", "pageSize": 100}
            if token:
                params["nextToken"] = token
            j = await get_json(ctx.client, API, headers=HEADERS, params=params)
            got = j.get("entityInfoWithMetadataList") or []
            rows += got
            token = j.get("nextToken")
            log.info("page %d: %d hackathons, more=%s", page, len(got), bool(token))
            if not token or len(rows) >= ctx.filters.max_per_site:
                break
        else:
            ctx.warn(f"stopped after {MAX_PAGES} pages")
        ctx.step(f"{len(rows)} hackathons in {page} page(s)", done=page, total=page)
        return [self._map(e) for e in rows[: ctx.filters.max_per_site]]

    def _map(self, e: dict) -> Hackathon:
        desc = clean_text(e.get("description"), 400)
        usd, snip, has = prize_from_text(e.get("description") or "")
        etype = str(e.get("eventType") or "").upper()
        mode = {"VIRTUAL": "online", "IN_PERSON": "offline", "HYBRID": "hybrid"}.get(etype)
        loc = e.get("location") or e.get("venue")
        return self.make(
            title=e.get("title") or "Untitled",
            url=f"https://builder.aws.com/build/hackathons/{e.get('eventId')}/{_slug(e.get('title'))}",
            description=desc,
            start_date=parse_date(e.get("startTime")),
            end_date=parse_date(e.get("endTime")),
            mode=mode,
            location=clean_text(loc if isinstance(loc, str) else None),
            prize_text=snip, prize_usd=usd, has_prize=has,
            themes=[t for t in [e.get("tag")] if t],
            registrations=e.get("registrationCount"),
            status=str(e.get("status") or "").lower() or None,
        )
