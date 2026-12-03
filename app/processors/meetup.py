"""Meetup - official GraphQL API needs a paid Meetup Pro plan and site search is
blocked to crawlers. So we follow the groups listed in config.MEETUP_GROUPS:
first each group's iCal feed, then the group's events page as a fallback."""
from __future__ import annotations

from typing import List

from app import config
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.extract import clean_text, detect_mode, events_in_html
from app.utils.feeds import ics_date, parse_ics
from app.utils.http import gather_limited, get_text

BASE = "https://www.meetup.com/"


class MeetupProcessor(BaseProcessor):
    key = "meetup"
    name = "Meetup"
    homepage = "https://www.meetup.com/"
    method = "Group iCal feeds / group pages (groups in config.py)"
    category = "Events & communities"
    hackathon_site = False

    async def _group(self, ctx: FetchContext, group: str) -> List[Hackathon]:
        items: List[Hackathon] = []
        try:
            text = await get_text(ctx.client, f"{BASE}{group}/events/ical/")
            for ev in parse_ics(text):
                title = clean_text(ev.get("SUMMARY"))
                if not title:
                    continue
                loc = clean_text(ev.get("LOCATION"))
                items.append(self.from_generic({}, BASE, title=title,
                                               url=ev.get("URL"), organizer=group,
                                               description=clean_text(ev.get("DESCRIPTION"), 400),
                                               start_date=ics_date(ev.get("DTSTART", "")),
                                               end_date=ics_date(ev.get("DTEND", "")),
                                               location=loc, mode=detect_mode(None, loc)))
        except Exception as e:
            ctx.warn(f"{group}: iCal failed ({e})")
        if not items:
            try:
                for d in events_in_html(await get_text(ctx.client, f"{BASE}{group}/events/")):
                    items.append(self.from_generic(d, BASE, organizer=group))
            except Exception as e:
                ctx.warn(f"{group}: page failed ({e})")
        return items

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        if not config.MEETUP_GROUPS:
            ctx.warn("No Meetup groups configured. Add group names to MEETUP_GROUPS in app/config.py")
            return []
        ctx.step(f"{len(config.MEETUP_GROUPS)} group(s)", done=0, total=len(config.MEETUP_GROUPS))
        results = await gather_limited([self._group(ctx, g) for g in config.MEETUP_GROUPS], 4,
                                       on_done=lambda: ctx.tick("groups"))
        out: List[Hackathon] = []
        for r in results:
            if not isinstance(r, Exception):
                out.extend(r)
        return out[: ctx.filters.max_per_site]
