"""Filter engine. Processors fetch broadly; all filtering happens here so every
site is filtered the same way. Every dropped event gets a reason, so you can see
exactly why something was not shown."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Iterable, List, Optional, Tuple

from app import locations, organizers
from app.models import Hackathon, SearchFilters
from app.utils.dates import today
from app.utils.extract import looks_like_hackathon


def window_is_past(f: SearchFilters) -> bool:
    return bool(f.date_to and f.date_to < today())


def _date_ok(h: Hackathon, f: SearchFilters) -> Optional[bool]:
    """True/False, or None when the item has no usable date."""
    if not f.date_from and not f.date_to:
        return True
    lo = f.date_from or date.min
    hi = f.date_to or date.max
    if f.date_field == "deadline":
        d = h.deadline
        return None if d is None else lo <= d <= hi
    if f.date_field == "start":
        return None if h.start_date is None else lo <= h.start_date <= hi
    s = h.start_date or h.end_date
    e = h.end_date or h.start_date
    if s is None:
        return None
    return s <= hi and e >= lo


ENDED_STATUS = ("ended", "expired", "completed", "closed", "past", "finished", "winners announced")


def _ended_status(h: Hackathon) -> bool:
    return (h.status or "").lower() in ENDED_STATUS


def _ended(h: Hackathon) -> bool:
    t = today()
    if _ended_status(h):
        return True
    if h.end_date:
        return h.end_date < t
    if h.start_date:
        return h.start_date < t - timedelta(days=3)   # no end date: allow a short event to run
    return False


def _haystack(h: Hackathon) -> str:
    return " ".join(filter(None, [h.title, h.organizer, h.description,
                                  " ".join(h.themes), h.location]))


class Matcher:
    """Pre-compiles the filters once per search."""

    def __init__(self, f: SearchFilters):
        self.f = f
        self.org = organizers.build_matchers(f.organizers) if f.organizers else None
        self.loc = locations.location_regex(f.locations) if f.locations else None
        kws = [k.strip().lower() for k in f.keywords.split(",") if k.strip()]
        self.kw = (re.compile(r"\b(?:" + "|".join(re.escape(k) for k in kws) + r")\b", re.I)
                   if kws else None)

    def reason(self, h: Hackathon) -> Optional[str]:
        """None if the event passes, otherwise a short reason."""
        f, unknown_ok = self.f, self.f.include_unknown

        if f.hide_ended and not f.date_from and not f.date_to and _ended(h):
            return "already ended"
        if (f.date_from or f.date_to) and _ended_status(h) and (f.date_from or today()) >= today():
            return "already ended"   # site says finished, even if it gives no dates

        ok = _date_ok(h, f)
        if ok is False:
            return "date outside range"
        if ok is None and not unknown_ok:
            return "date unknown"

        if f.kinds:
            kind = h.kind
            if kind != "hackathon" and looks_like_hackathon(h.title, h.description, " ".join(h.themes)):
                kind = "hackathon"
            if kind not in f.kinds:
                return "not a hackathon" if f.kinds == ["hackathon"] else f"type: {kind}"

        if f.prize != "any":
            if h.has_prize is None:
                if not unknown_ok:
                    return "prize unknown"
            elif h.has_prize != (f.prize == "yes"):
                return "has prizes" if h.has_prize else "no prizes"

        if f.min_prize_usd:
            if h.prize_usd is None:
                if not unknown_ok or h.has_prize is False:
                    return "prize below minimum"
            elif h.prize_usd < f.min_prize_usd:
                return "prize below minimum"

        if self.org and not organizers.matches(h.organizer, h.title, h.description, self.org):
            return "organizer"

        if self.kw and not self.kw.search(_haystack(h)):
            return "keywords"

        if f.mode != "any":
            if h.mode is None:
                if not unknown_ok:
                    return "mode unknown"
            elif h.mode != f.mode and not (h.mode == "hybrid" and f.mode in ("online", "offline")):
                return "mode"

        if self.loc:
            hay = " ".join(filter(None, [h.location, h.title]))
            if not self.loc.search(hay):
                if h.mode == "online":
                    if not f.include_online:
                        return "online (location filter)"
                elif not h.location and h.mode is None:
                    if not unknown_ok:
                        return "location unknown"
                else:
                    return "location"

        if f.free_only:
            if h.is_free is False:
                return "paid"
            if h.is_free is None and not unknown_ok:
                return "fee unknown"

        return None


# ------------------------------------------------------------------ dedupe
_MERGE_FIELDS = ("organizer", "description", "start_date", "end_date", "deadline", "mode",
                 "location", "prize_text", "prize_usd", "has_prize", "is_free", "registrations")


def _norm_title(t: str) -> str:
    t = re.sub(r"[^a-z0-9]+", " ", (t or "").lower())
    t = re.sub(r"\b(the|hackathon|hack|20\d\d|edition|season)\b", " ", t)
    return " ".join(t.split())


def _richness(h: Hackathon) -> int:
    return sum(getattr(h, k) not in (None, "", []) for k in _MERGE_FIELDS)


def dedupe(items: Iterable[Hackathon]) -> Tuple[List[Hackathon], List[Tuple[Hackathon, str]]]:
    """Drop exact duplicates (same URL) and merge the same event listed on several
    sites (same normalised title, start dates within a week).
    Returns (kept, [(removed_item, reason), ...])."""
    by_url, out, removed = set(), [], []
    groups: dict = {}
    for h in items:
        url_key = (h.url or "").rstrip("/").lower()
        if url_key and url_key in by_url:
            removed.append((h, "duplicate (same link)"))
            continue
        if url_key:
            by_url.add(url_key)
        tkey = _norm_title(h.title)
        match = None
        if len(tkey) >= 4:
            for other in groups.get(tkey, []):
                a, b = h.start_date, other.start_date
                if a is None or b is None or abs((a - b).days) <= 7:
                    match = other
                    break
        if match is None:
            groups.setdefault(tkey, []).append(h)
            out.append(h)
            continue
        keep, other = (h, match) if _richness(h) > _richness(match) else (match, h)
        for k in _MERGE_FIELDS:
            if getattr(keep, k) in (None, "") and getattr(other, k) not in (None, ""):
                setattr(keep, k, getattr(other, k))
        keep.themes = list(dict.fromkeys(keep.themes + other.themes))[:10]
        keep.is_hackathon = keep.is_hackathon or other.is_hackathon
        names = [other.source_name] + other.also_on
        keep.also_on = [n for n in dict.fromkeys(keep.also_on + names) if n and n != keep.source_name]
        if keep is h:
            out[out.index(match)] = h
            groups[tkey][groups[tkey].index(match)] = h
        removed.append((other, f"merged into {keep.source_name} listing"))
    return out, removed


def _sort_key(h: Hackathon, f: SearchFilters):
    d = h.deadline if f.date_field == "deadline" else (h.start_date or h.deadline)
    return (d is None, d or date.max, h.title.lower())


def evaluate(items: Iterable[Hackathon], f: SearchFilters
             ) -> Tuple[List[Hackathon], List[Tuple[Hackathon, str]]]:
    """(kept_sorted, [(dropped_item, reason), ...])"""
    unique, removed = dedupe(items)
    m = Matcher(f)
    kept, dropped = [], list(removed)
    for h in unique:
        r = m.reason(h)
        if r is None:
            kept.append(h)
        else:
            dropped.append((h, r))
    return sorted(kept, key=lambda h: _sort_key(h, f)), dropped


def apply_filters(items: Iterable[Hackathon], f: SearchFilters) -> List[Hackathon]:
    return evaluate(items, f)[0]
