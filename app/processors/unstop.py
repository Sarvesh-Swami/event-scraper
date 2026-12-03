"""Unstop - public JSON API that unstop.com's own pages load.

GET https://unstop.com/api/public/opportunity/search-result
    ?opportunity=hackathons&page=N&per_page=100&oppstatus=open
Response: {"data": {"data": [...], "current_page", "last_page", "per_page", "total"}}

Checked 3 Dec 2026:
  * per_page is honoured up to 100.
  * oppstatus values: open (184), expired (6885), closed (52 - "closed early").
    Unknown values (recent, upcoming, live...) are IGNORED and return the whole
    archive (~7100), so only known values are sent.
"""
from __future__ import annotations

from typing import List

from app.filters import window_is_past
from app.logging_setup import log
from app.models import Hackathon, SearchFilters
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import _name, clean_text, interpret_prize
from app.utils.http import gather_limited, get_json

API = "https://unstop.com/api/public/opportunity/search-result"
PER_PAGE = 100
HEADERS = {"Referer": "https://unstop.com/hackathons"}


# Unstop opportunity type -> our kind
TYPES = {
    "hackathons": "hackathon",
    "competitions": "competition",
    "quizzes": "contest",
    "hiring-challenges": "contest",
    "workshops": "workshop",
    "conferences": "conference",
    "scholarships": "program",
}


class UnstopProcessor(BaseProcessor):
    key = "unstop"
    name = "Unstop"
    homepage = "https://unstop.com/hackathons"
    method = "Public JSON API: hackathons, competitions, quizzes, workshops, conferences, hiring challenges"
    default_currency = "INR"

    def _status(self, f: SearchFilters) -> str:
        return "expired" if window_is_past(f) else "open"

    def _types(self, f: SearchFilters) -> List[str]:
        return [t for t, k in TYPES.items() if not f.kinds or k in f.kinds]

    def signature(self, f: SearchFilters) -> str:
        return f"{self._status(f)}|{','.join(self._types(f))}|{f.max_per_site}"

    @staticmethod
    def _rows(payload):
        data = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(data, dict):
            return data.get("data") or [], data
        if isinstance(data, list):
            return data, payload
        return [], {}

    async def _one_type(self, ctx: FetchContext, opp: str) -> List[Hackathon]:
        f = ctx.filters
        status = self._status(f)

        def params(page):
            return {"opportunity": opp, "page": page, "per_page": PER_PAGE, "oppstatus": status}

        first = await get_json(ctx.client, API, params=params(1), headers=HEADERS)
        rows, pag = self._rows(first)
        total = int(pag.get("total") or len(rows))
        last = int(pag.get("last_page") or 1)
        per = int(pag.get("per_page") or PER_PAGE)
        if status == "open" and total > 3000:
            ctx.warn(f"{opp}: Unstop returned its whole archive; its status filter may have changed")
        pages = min(last, -(-min(total, f.max_per_site) // per))
        log.info("%s: site says %d %s, %d page(s) of %d", opp, total, status, pages, per)
        ctx.status.total += pages - 1
        ctx.tick("pages")
        if pages > 1:
            res = await gather_limited(
                [get_json(ctx.client, API, params=params(p), headers=HEADERS) for p in range(2, pages + 1)],
                4, on_done=lambda: ctx.tick("pages"))
            for p, r in zip(range(2, pages + 1), res):
                if isinstance(r, Exception):
                    ctx.warn(f"{opp} page {p} failed: {r}")
                    continue
                rows.extend(self._rows(r)[0])
        seen, unique = set(), []
        for o in rows:
            if o.get("id") not in seen:
                seen.add(o.get("id"))
                unique.append(o)
        if pages == last and len(unique) < total:
            log.info("%s: Unstop counts %d but lists %d (some listings are hidden by Unstop)",
                     opp, total, len(unique))
            if opp == "hackathons":
                ctx.status.warnings.append(f"Unstop counts {total} hackathons but only lists {len(unique)} "
                                           "(hidden by Unstop, checked with several page sizes)")
            total = len(unique)
        ctx.report_total(min(total, f.max_per_site), opp)
        kind = TYPES[opp]
        return [self._map(o, kind) for o in unique[: f.max_per_site]]

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        types = self._types(ctx.filters)
        if not types:
            ctx.warn("none of the selected opportunity types exist on Unstop")
            return []
        ctx.step(f"types: {', '.join(types)} (oppstatus={self._status(ctx.filters)})", done=0, total=len(types))
        res = await gather_limited([self._one_type(ctx, t) for t in types], 3)
        out: List[Hackathon] = []
        for t, r in zip(types, res):
            if isinstance(r, Exception):
                ctx.warn(f"{t} failed: {r}")
            else:
                out += r
        return out

    def _map(self, o: dict, kind: str = "hackathon") -> Hackathon:
        regn = o.get("regnRequirements") or {}
        org = o.get("organisation") or {}
        addr = o.get("address_with_country_logo") or {}
        location = _name([addr.get("city"), addr.get("state"), addr.get("country")]) if isinstance(addr, dict) else None
        if not location:
            location = _name(o.get("locations"))
        region = str(o.get("region") or regn.get("work_location_type") or "").lower()
        mode = ("online" if "online" in region else "offline" if region in ("offline", "in-office", "onsite")
                else "hybrid" if "hybrid" in region else None)
        prize_text, usd, has = interpret_prize(o.get("prizes"), "INR")
        if has is None:
            has = False if o.get("prizes") == [] else None
        themes = [_name(t) for t in (o.get("tags") or []) + (o.get("required_skills") or [])]
        public = o.get("seo_url") or o.get("public_url") or ""
        url = public if public.startswith("http") else f"https://unstop.com/{public.lstrip('/')}"
        start = parse_date(o.get("start_date")) or parse_date(regn.get("start_regn_dt"))
        return self.make(
            title=o.get("title") or "Untitled",
            url=url,
            organizer=org.get("name"),
            description=clean_text(o.get("details"), 400),
            start_date=start,
            end_date=parse_date(o.get("end_date")),
            deadline=parse_date(regn.get("end_regn_dt")),
            mode=mode, location=location,
            prize_text=prize_text, prize_usd=usd, has_prize=has,
            is_free=(not o["isPaid"]) if isinstance(o.get("isPaid"), bool) else None,
            themes=[t for t in dict.fromkeys(themes) if t][:10],
            registrations=o.get("registerCount"),
            status=o.get("status"),
            kind=kind,
            is_hackathon=kind == "hackathon",
        )
