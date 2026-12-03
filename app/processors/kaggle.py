"""Kaggle - ML competitions with prize money. Official API, needs a free API key:

  1. kaggle.com -> Settings -> API -> "Create New Token" downloads kaggle.json
  2. put it in C:\\Users\\<you>\\.kaggle\\kaggle.json
     (or set KAGGLE_USERNAME and KAGGLE_KEY environment variables)

  GET https://www.kaggle.com/api/v1/competitions/list?page=N   (HTTP basic auth)
Without a key this site returns nothing and says so in the site report.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.logging_setup import log
from app.models import Hackathon
from app.processors.base import BaseProcessor, FetchContext
from app.utils.dates import parse_date
from app.utils.extract import clean_text
from app.utils.prizes import parse_prize

API = "https://www.kaggle.com/api/v1/competitions/list"
MAX_PAGES = 10


def _credentials() -> Optional[Tuple[str, str]]:
    user, key = os.getenv("KAGGLE_USERNAME"), os.getenv("KAGGLE_KEY")
    if user and key:
        return user, key
    for p in (Path(os.getenv("KAGGLE_CONFIG_DIR", "")) / "kaggle.json", Path.home() / ".kaggle" / "kaggle.json"):
        try:
            j = json.loads(p.read_text())
            return j["username"], j["key"]
        except Exception:
            continue
    return None


def _get(d: Dict, *keys):
    for k in keys:
        if d.get(k) not in (None, ""):
            return d[k]
    return None


class KaggleProcessor(BaseProcessor):
    key = "kaggle"
    name = "Kaggle"
    homepage = "https://www.kaggle.com/competitions"
    method = "Official Kaggle API (needs a free API key, see README)"
    category = "Competitions & contests"
    hackathon_site = False
    default_kind = "competition"
    organizer = "Kaggle"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        cred = _credentials()
        if not cred:
            ctx.warn("No Kaggle API key. Put kaggle.json in your user's .kaggle folder "
                     "or set KAGGLE_USERNAME and KAGGLE_KEY (see README).")
            return []
        rows: List[Dict] = []
        for page in range(1, MAX_PAGES + 1):
            ctx.step(f"page {page}", done=page - 1, total=MAX_PAGES)
            r = await ctx.client.get(API, params={"page": page}, auth=cred, headers={"Accept": "application/json"})
            log.info("GET %s -> %d", str(r.url), r.status_code)
            if r.status_code in (401, 403):
                raise RuntimeError(f"Kaggle rejected the API key (HTTP {r.status_code})")
            r.raise_for_status()
            got = r.json()
            if isinstance(got, dict):
                got = got.get("competitions") or []
            if not got:
                break
            rows += got
        ctx.step(f"{len(rows)} competitions", done=MAX_PAGES, total=MAX_PAGES)
        ctx.report_total(len(rows), "active competitions")
        out = []
        for c in rows:
            reward = str(_get(c, "reward", "rewardDisplay") or "")
            usd, _ = parse_prize(reward, "USD", require_currency=False)
            ref = str(_get(c, "ref", "url") or "")
            url = ref if ref.startswith("http") else f"https://www.kaggle.com/competitions/{ref.strip('/')}"
            out.append(self.make(
                title=_get(c, "title") or "Untitled", url=url,
                organizer=_get(c, "organizationName", "organization_name") or "Kaggle",
                description=clean_text(_get(c, "description"), 300),
                start_date=parse_date(str(_get(c, "enabledDate", "enabled_date") or "")[:10]),
                end_date=parse_date(str(_get(c, "deadline") or "")[:10]),
                deadline=parse_date(str(_get(c, "deadline") or "")[:10]),
                mode="online",
                prize_text=reward or None, prize_usd=usd or None,
                has_prize=bool(usd) if reward else None,
                registrations=_get(c, "teamCount", "team_count"),
                themes=[str(_get(c, "category") or "")][:1] if _get(c, "category") else []))
        return out
