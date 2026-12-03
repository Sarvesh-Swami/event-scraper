"""Sitemap and iCal (.ics) parsing."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from app.utils.dates import parse_date

_URL_BLOCK = re.compile(r"<url>(.*?)</url>", re.S | re.I)
_SITEMAP_BLOCK = re.compile(r"<sitemap>(.*?)</sitemap>", re.S | re.I)
_LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</loc>", re.S | re.I)
_LASTMOD = re.compile(r"<lastmod>\s*(.*?)\s*</lastmod>", re.S | re.I)


def parse_sitemap(xml: str) -> Tuple[List[Tuple[str, Optional[object]]], List[str]]:
    """Returns ([(url, lastmod_date)], [child_sitemap_urls])."""
    urls = []
    for block in _URL_BLOCK.findall(xml or ""):
        loc = _LOC.search(block)
        if not loc:
            continue
        lm = _LASTMOD.search(block)
        urls.append((loc.group(1).strip(), parse_date(lm.group(1)) if lm else None))
    children = []
    for block in _SITEMAP_BLOCK.findall(xml or ""):
        loc = _LOC.search(block)
        if loc:
            children.append(loc.group(1).strip())
    return urls, children


def parse_ics(text: str) -> List[Dict[str, str]]:
    """Minimal iCalendar reader: returns VEVENTs as dicts of upper-case keys."""
    # unfold continuation lines
    lines = re.sub(r"\r?\n[ \t]", "", text or "").splitlines()
    events, cur = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT":
            if cur is not None:
                events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, val = line.split(":", 1)
            key = key.split(";", 1)[0].upper()
            val = (val.replace("\\n", "\n").replace("\\,", ",")
                   .replace("\\;", ";").strip())
            cur[key] = val
    return events


def ics_date(value: str):
    """20261204T190000Z / 20261204 -> date."""
    m = re.match(r"(\d{4})(\d{2})(\d{2})", value or "")
    if not m:
        return None
    return parse_date(f"{m[1]}-{m[2]}-{m[3]}")
