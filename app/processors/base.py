"""Base class every site processor extends.

To add a new site: create app/processors/<site>.py with a subclass of
BaseProcessor, implement `fetch`, and register it in app/processors/__init__.py.
`fetch` should return everything it can find; filtering is done centrally.

Report progress and completeness through the context:
    ctx.step("page 2/11", done=2, total=11)   # moves the progress bar, logs the stage
    ctx.report_total(184)                     # what the SITE says exists for our query
    ctx.warn("...")                           # shown in the UI and logged
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional

import httpx

from app import config
from app.logging_setup import log
from app.models import Hackathon, SearchFilters, SiteStatus
from app.utils.extract import (card_links, events_in_soup, fill_from_text,
                               generic_fields, looks_like_hackathon, meta_info,
                               page_text, soupify)
from app.utils.feeds import parse_sitemap
from app.utils.http import gather_limited, get_text
from app.utils.pagecache import PageCache


_KIND_WORDS = [
    ("competition", re.compile(r"\b(challenge|competition|contest|olympiad|case study comp)\b", re.I)),
    ("workshop", re.compile(r"\b(workshop|webinar|bootcamp|masterclass|study jam|hands-on|codelab|training)\b", re.I)),
    ("conference", re.compile(r"\b(conference|summit|devfest|expo|con\s20\d\d|symposium)\b", re.I)),
    ("program", re.compile(r"\b(accelerator|fellowship|incubat\w*|summer school|winter school|scholarship|cohort)\b", re.I)),
]


def guess_kind(title: str) -> Optional[str]:
    for kind, rx in _KIND_WORDS:
        if rx.search(title):
            return kind
    return None


@dataclass
class FetchContext:
    filters: SearchFilters
    client: httpx.AsyncClient
    status: SiteStatus

    @property
    def warnings(self) -> List[str]:
        return self.status.warnings

    def warn(self, msg: str) -> None:
        if msg not in self.status.warnings:
            self.status.warnings.append(msg)
        log.warning(msg)

    def step(self, stage: str, done: Optional[int] = None, total: Optional[int] = None,
             quiet: bool = False) -> None:
        self.status.stage = stage
        if total is not None:
            self.status.total = total
        if done is not None:
            self.status.done = done
        if not quiet:
            log.info(stage)

    def tick(self, label: str) -> None:
        """One more unit of work finished."""
        self.status.done += 1
        self.status.stage = f"{label} {self.status.done}/{self.status.total or '?'}"

    def report_total(self, n: Optional[int], what: str = "events") -> None:
        if n is None:
            return
        self.status.reported_total = (self.status.reported_total or 0) + int(n)
        log.info("site reports %s %s for this query", n, what)


class BaseProcessor:
    key: str = ""
    name: str = ""
    homepage: str = ""
    method: str = ""               # shown in the UI
    hackathon_site: bool = True    # False = general events site (Luma, Meetup...)
    default_kind: str = ""         # kind for items not detected as hackathons ("" = hackathon/event)
    category: str = "Hackathon platforms"   # group in the UI site list
    needs_browser: bool = False    # uses Playwright when available
    slow: bool = False             # opens many pages -> longer time limit
    concurrency: int = 0           # parallel event-page downloads (0 = config.HTTP_CONCURRENCY)
    default_currency: str = "USD"
    organizer: Optional[str] = None  # default organizer for this site's events

    @property
    def timeout(self) -> int:
        return config.SLOW_SITE_TIMEOUT if (self.slow or self.needs_browser) else config.SITE_TIMEOUT

    def info(self) -> Dict[str, Any]:
        return {"key": self.key, "name": self.name, "homepage": self.homepage,
                "method": self.method, "hackathon_site": self.hackathon_site,
                "needs_browser": self.needs_browser, "category": self.category}

    def signature(self, f: SearchFilters) -> str:
        """Parts of the filters that change what gets fetched (for the cache)."""
        return f"{f.max_per_site}|{f.hackathons_only}"

    def cache_key(self, f: SearchFilters) -> str:
        return f"{self.key}|{self.signature(f)}"

    async def fetch(self, ctx: FetchContext) -> List[Hackathon]:
        raise NotImplementedError

    # ------------------------------------------------------------- helpers
    def make(self, **kw: Any) -> Hackathon:
        kw.setdefault("is_hackathon", self.hackathon_site)
        kind = kw.pop("kind", None)
        if kw["is_hackathon"] and kind in (None, "hackathon"):
            kind = "hackathon"
        elif kind is None:
            kind = self.default_kind or ("hackathon" if self.hackathon_site else "event")
        if kind != "hackathon" and looks_like_hackathon(kw.get("title")):
            kind = "hackathon"      # e.g. an Unstop "competition" that is really a hackathon
        elif kind == "event":
            kind = guess_kind(kw.get("title") or "") or kind   # general sites don't say the type
        kw["kind"], kw["is_hackathon"] = kind, kind == "hackathon"
        org = (kw.get("organizer") or "").strip().lower()
        if org and org == self.name.lower() and not self.organizer:
            kw["organizer"] = None   # listing site named itself as organizer
        if not kw.get("organizer") and self.organizer:
            kw["organizer"] = self.organizer
        if not kw.get("title"):
            kw["title"] = "Untitled"
        # sanity checks on dates sites get wrong
        far = date.today() + timedelta(days=3 * 365)
        for k in ("start_date", "end_date", "deadline"):
            if kw.get(k) and kw[k] > far:
                kw[k] = None          # e.g. placeholder dates like 2035
        s, e = kw.get("start_date"), kw.get("end_date")
        if s and e:
            if e < s:
                kw["start_date"], kw["end_date"] = e, s
            elif (e - s) > timedelta(days=360):
                kw["end_date"] = None
        return Hackathon(source=self.key, source_name=self.name, **kw)

    def from_generic(self, d: Dict, base_url: str, **override: Any) -> Hackathon:
        kw = generic_fields(d, base_url, self.default_currency)
        kw.update({k: v for k, v in override.items() if v is not None})
        if not self.hackathon_site and "is_hackathon" not in override:
            kw["is_hackathon"] = looks_like_hackathon(kw.get("title"), kw.get("description"))
        return self.make(**kw)

    def from_card(self, card: Dict[str, str], **override: Any) -> Hackathon:
        kw: Dict[str, Any] = {"title": card["title"], "url": card["url"]}
        fill_from_text(kw, card.get("text") or "", self.default_currency)
        kw.update({k: v for k, v in override.items() if v is not None})
        if not self.hackathon_site and "is_hackathon" not in override:
            kw["is_hackathon"] = looks_like_hackathon(card["title"], card.get("text"))
        return self.make(**kw)

    def from_detail_html(self, html: str, url: str, hint_start: Optional[date] = None,
                         is_hackathon: Optional[bool] = None) -> Optional[Hackathon]:
        soup = soupify(html)
        events = events_in_soup(soup)
        meta = meta_info(soup)
        text = page_text(soup)
        if events:
            kw = generic_fields(events[0], url, self.default_currency)
            kw["url"] = url
        else:
            if not meta["title"]:
                return None
            kw = {"title": meta["title"], "url": url,
                  "description": (meta["description"] or "")[:400] or None}
        if not kw.get("description") and meta["description"]:
            kw["description"] = meta["description"][:400]
        fill_from_text(kw, text, self.default_currency)
        if not kw.get("start_date") and hint_start:
            kw["start_date"] = hint_start
        if re.search(r"\bthis event has ended\b", text, re.I):
            kw["status"] = "ended"
        if is_hackathon is None:
            # only the event's own title/description/themes; page text holds menus
            # and links to other events ("Hackathons" menu item...)
            is_hackathon = self.hackathon_site or looks_like_hackathon(
                kw.get("title"), kw.get("description"), " ".join(kw.get("themes") or []))
        kw["is_hackathon"] = is_hackathon
        return self.make(**kw)

    async def fetch_detail_pages(self, ctx: FetchContext, urls: Iterable[str],
                                 hints: Optional[Dict[str, date]] = None,
                                 is_hackathon: Optional[bool] = None,
                                 lastmods: Optional[Dict[str, Any]] = None) -> List[Hackathon]:
        """Open each event page (in parallel) and parse it. Parsed pages are cached on
        disk per site; a page is fetched again only when its sitemap lastmod changes."""
        hints, lastmods = hints or {}, lastmods or {}
        urls = list(dict.fromkeys(urls))
        cache = PageCache(self.key)
        out: List[Hackathon] = []
        todo: List[str] = []
        for u in urls:
            hit = cache.get(u, lastmods.get(u))
            if hit is None:
                todo.append(u)
            elif hit:
                h = Hackathon(**hit)
                if h.kind == "event":          # cached before type guessing existed
                    h.kind = guess_kind(h.title) or "event"
                out.append(h)
        log.info("event pages: %d total, %d from cache, %d to download", len(urls), len(urls) - len(todo), len(todo))
        ctx.step(f"downloading event pages 0/{len(todo)}", done=0, total=len(todo), quiet=True)

        async def one(u: str):
            html = await get_text(ctx.client, u)
            return self.from_detail_html(html, u, hints.get(u), is_hackathon)

        results = await gather_limited([one(u) for u in todo], self.concurrency or config.HTTP_CONCURRENCY,
                                       on_done=lambda: ctx.tick("event pages"))
        failed = []
        for u, r in zip(todo, results):
            if isinstance(r, Exception):
                failed.append(u)
                log.warning("event page failed: %s (%s)", u, r)
                continue
            cache.put(u, lastmods.get(u), r.model_dump(mode="json") if r else {})
            if r is not None:
                out.append(r)
            else:
                log.info("no event data on %s", u)
        cache.save()
        if failed:
            ctx.warn(f"{len(failed)} of {len(todo)} event pages failed to load (see log)")
        return out

    async def read_sitemap(self, ctx: FetchContext, url: str, depth: int = 0):
        """[(url, lastmod)], following sitemap indexes one level deep."""
        xml = await get_text(ctx.client, url)
        urls, children = parse_sitemap(xml)
        if children and depth == 0:
            results = await gather_limited(
                [self.read_sitemap(ctx, c, 1) for c in children], 4)
            for r in results:
                if not isinstance(r, Exception):
                    urls.extend(r)
        log.info("sitemap %s: %d urls", url, len(urls))
        return urls

    @staticmethod
    def cards(html: str, base_url: str, href_re) -> List[Dict[str, str]]:
        return card_links(soupify(html), base_url, href_re)
