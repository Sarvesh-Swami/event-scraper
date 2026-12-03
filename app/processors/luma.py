"""Luma - general events platform. The official API is paid and only covers your
own calendar, so we use the internal endpoints the website itself calls:

  GET api.luma.com/discover/get-paginated-events?slug=<category>&latitude=..&longitude=..
      &pagination_limit=50[&pagination_cursor=..]
  GET api.lu.ma/url?url=<slug>                     -> what a slug is (calendar id)
  GET api.luma.com/calendar/get-items?calendar_api_id=..&period=future

IMPORTANT: the discover feed returns events NEAR the given coordinates only.
Without coordinates Luma uses the server's location (a US server got Virginia
events). So we query each category around each city: the cities you pick in the
UI, or config.LUMA_CITIES. Calendars in config.LUMA_CALENDARS are read in full.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from app import config, locations
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.http import gather_limited, get_json

BASE = "https://luma.com/"
API = "https://api.luma.com"


async def _paged(ctx: FetchContext, url: str, params: Dict, limit: int, label: str) -> List[Dict]:
    out: List[Dict] = []
    cursor, pages = None, 0
    while len(out) < limit:
        p = dict(params, pagination_limit=50)
        if cursor:
            p["pagination_cursor"] = cursor
        j = await get_json(ctx.client, url, params=p)
        pages += 1
        for entry in j.get("entries") or []:
            ev = entry.get("event")
            if isinstance(ev, dict) and ev.get("name"):
                out.append({**ev, "_parent": entry})
        cursor = j.get("next_cursor")
        if not j.get("has_more") or not cursor:
            break
    log.info("%s: %d events in %d page(s)%s", label, len(out), pages,
             " (stopped at limit)" if len(out) >= limit else "")
    return out[:limit]


async def luma_calendar(ctx: FetchContext, slug: str, limit: int = 300) -> List[Dict]:
    info = await get_json(ctx.client, "https://api.lu.ma/url", params={"url": slug})
    if info.get("kind") != "calendar":
        raise ValueError(f"'{slug}' is a Luma {info.get('kind')}, not a calendar")
    cal_id = info["data"]["calendar"]["api_id"]
    return await _paged(ctx, f"{API}/calendar/get-items",
                        {"calendar_api_id": cal_id, "period": "future"}, limit, f"calendar {slug}")


def luma_overrides(d: Dict) -> Dict:
    """Luma-specific fields generic mapping can't see."""
    parent = d.get("_parent") or {}
    hosts = [h.get("name") for h in parent.get("hosts") or [] if isinstance(h, dict) and h.get("name")]
    cal = (parent.get("calendar") or {}).get("name")
    org = cal if cal and cal.lower() not in ("personal",) else None
    org = ", ".join(filter(None, [org] + hosts[:2])) or None
    return {"organizer": org, "registrations": parent.get("guest_count")}


class LumaProcessor(BaseProcessor):
    key = "luma"
    name = "Luma"
    homepage = "https://luma.com/discover"
    method = "Internal Luma API: each category around each city + calendars"
    category = "Events & communities"
    hackathon_site = False

    def _cities(self, f: SearchFilters) -> List[Tuple[str, float, float]]:
        picked = locations.coords_for(f.locations) if f.locations else []
        return picked or locations.coords_for(config.LUMA_CITIES)

    def signature(self, f: SearchFilters) -> str:
        return ",".join(c[0] for c in self._cities(f)) + f"|{f.max_per_site}"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        cities = self._cities(ctx.filters)
        feeds = [(cat, city) for city in cities for cat in config.LUMA_CATEGORIES]
        total = len(feeds) + len(config.LUMA_CALENDARS)
        ctx.step(f"{len(config.LUMA_CATEGORIES)} categories x {len(cities)} cities "
                 f"({', '.join(c[0] for c in cities)}) + {len(config.LUMA_CALENDARS)} calendar(s)",
                 done=0, total=total)
        jobs = [_paged(ctx, f"{API}/discover/get-paginated-events",
                       {"slug": cat, "latitude": lat, "longitude": lon},
                       config.LUMA_MAX_PER_FEED, f"{cat} near {name}")
                for cat, (name, lat, lon) in feeds]
        jobs += [luma_calendar(ctx, slug, config.LUMA_MAX_PER_FEED) for slug in config.LUMA_CALENDARS]
        labels = [f"{c} near {n[0]}" for c, n in feeds] + [f"calendar {s}" for s in config.LUMA_CALENDARS]
        results = await gather_limited(jobs, 4, on_done=lambda: ctx.tick("feeds"))
        seen: Dict[str, Hackathon] = {}
        raw = 0
        for label, r in zip(labels, results):
            if isinstance(r, Exception):
                ctx.warn(f"{label}: {r}")
                continue
            for d in r:
                raw += 1
                key = d.get("api_id") or d.get("url") or d.get("name")
                if key not in seen:
                    seen[key] = self.from_generic(d, BASE, **luma_overrides(d))
        log.info("%d events from all feeds, %d unique", raw, len(seen))
        return list(seen.values())[: ctx.filters.max_per_site]
