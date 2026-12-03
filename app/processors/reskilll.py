"""Reskilll - Indian hackathon platform (Microsoft, AWS, iQOO, Nexconn...).
reskilll.com/allhacks is server-rendered: every hackathon card shows
"Registration Start: <date> | Registration End: <date> | <status>". A few cards
also have schema.org data (organizer, mode); we merge both.
"""
from __future__ import annotations

import re
from typing import Dict, List
from urllib.parse import urljoin

from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text, events_in_html, generic_fields, soupify
from app.utils.http import get_text

URL = "https://reskilll.com/allhacks"
REG = re.compile(r"Registration Start:\s*\|?\s*([\d-]+).*?Registration End:\s*\|?\s*([\d-]+)\s*\|?\s*([A-Za-z ]+)?", re.S)


class ReskilllProcessor(BaseProcessor):
    key = "reskilll"
    name = "Reskilll"
    homepage = URL
    method = "Server-rendered hackathon cards on /allhacks (+ embedded data)"
    category = "Hackathon platforms"
    default_currency = "INR"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        ctx.step("reading /allhacks", done=0, total=1)
        html = await get_text(ctx.client, URL)
        rich: Dict[str, dict] = {}
        for d in events_in_html(html):
            kw = generic_fields(d, URL, self.default_currency)
            if kw.get("url"):
                rich[kw["url"].rstrip("/")] = kw
        out, seen = [], set()
        for a in soupify(html).find_all("a", href=True):
            node = a
            for _ in range(5):      # the dates sit next to the link, inside the same card
                if REG.search(node.get_text(" | ", strip=True)):
                    break
                if node.parent is None or len(node.parent.get_text(" ", strip=True)) > 700:
                    break
                node = node.parent
            text = node.get_text(" | ", strip=True)
            m = REG.search(text)
            if not m:
                continue
            url = urljoin(URL, a["href"])
            if url.rstrip("/") in seen:
                continue
            seen.add(url.rstrip("/"))
            parts = [p for p in text.split(" | ") if p]
            title = parts[0] if parts else "Untitled"
            tagline = parts[1] if len(parts) > 1 and not parts[1].startswith("Registration") else None
            kw = dict(rich.get(url.rstrip("/"), {}))
            kw.update(title=clean_text(title), url=url)
            kw.setdefault("description", clean_text(tagline, 300))
            reg_start, reg_end = parse_date(m.group(1)), parse_date(m.group(2))
            kw["deadline"] = reg_end
            kw["start_date"] = kw.get("start_date") or reg_start
            kw["end_date"] = kw.get("end_date") or reg_end
            status = (m.group(3) or "").strip().lower()
            kw["status"] = "closed" if "closed" in status else (status or None)
            if kw.get("has_prize") is None and tagline:
                from app.utils.prizes import prize_from_text
                usd, snip, has = prize_from_text(tagline, "USD")
                if has is not None:
                    kw.update(has_prize=has, prize_usd=usd, prize_text=snip)
            out.append(self.make(**kw))
        ctx.report_total(len(out), "hackathon cards")
        ctx.step(f"{len(out)} hackathons", done=1, total=1)
        return out
