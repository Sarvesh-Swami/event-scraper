"""Generic extraction helpers used by many processors.

Most modern sites ship their data inside the HTML (JSON-LD, Next.js __NEXT_DATA__
or RSC chunks, Angular transfer state). `events_in_html` digs all of that out and
finds anything that looks like an event: an object with a title and a date.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.utils.dates import (find_deadline_in_text, find_range_in_text,
                             parse_date)
from app.utils.prizes import (RATES, parse_prize, prize_from_text, to_usd)

TITLE_KEYS = ["name", "title", "eventName", "event_name", "hackathon_name", "headline"]
START_KEYS = ["start_at", "startAt", "startDate", "start_date", "starts_at", "startsAt",
              "dateTime", "start_time", "startTime", "event_start", "from_date",
              "begin_date", "start", "date"]
END_KEYS = ["end_at", "endAt", "endDate", "end_date", "ends_at", "endsAt", "endTime",
            "end_time", "event_end", "to_date", "end"]
DEADLINE_KEYS = ["deadline", "registration_deadline", "registrationDeadline",
                 "end_regn_dt", "reg_end", "registration_end", "registrationEndDate",
                 "apply_by", "applyBy", "submission_deadline", "submissionDeadline",
                 "last_date"]
URL_KEYS = ["url", "eventUrl", "event_url", "public_url", "link", "href", "permalink",
            "slug"]
ORG_KEYS = ["organizer", "organiser", "organizers", "organization", "organisation",
            "organization_name", "organizationName", "calendar", "group", "community",
            "company", "host", "hosts", "hostedBy"]
LOCATION_KEYS = ["location", "venue", "geo_address_info", "displayed_location",
                 "address", "city", "place"]
PRIZE_KEYS = ["prize", "prizes", "prize_pool", "prizePool", "prize_amount",
              "prizeAmount", "prizeMoney", "total_prize", "totalPrize", "rewards", "reward"]
DESC_KEYS = ["description", "summary", "tagline", "short_description",
             "shortDescription", "about", "description_short", "subtitle"]
MODE_KEYS = ["mode", "location_type", "eventAttendanceMode", "attendance_mode",
             "format", "event_type", "eventType", "venue_type", "isOnline", "is_online",
             "online", "type"]
THEME_KEYS = ["themes", "tags", "categories", "category", "topics", "tracks", "skills"]
NAME_KEYS = ["name", "title", "displayName", "full_address", "city_state", "city",
             "addressLocality", "label", "text", "value", "location"]

PLACEHOLDERS = {"other", "$undefined", "undefined", "null", "none", "tbd", "tba", "n/a", "-"}

HACK_WORDS = re.compile(
    r"hack|buildathon|build-a-thon|ideathon|codeathon|datathon|makeathon|"
    r"designathon|game ?jam|coding challenge|coding competition", re.I)


# --------------------------------------------------------------------- basics
def soupify(html: str) -> BeautifulSoup:
    return BeautifulSoup(html or "", "html.parser")


def clean_text(s: Any, limit: Optional[int] = None) -> Optional[str]:
    if s is None:
        return None
    if not isinstance(s, str):
        s = str(s)
    if "<" in s and ">" in s:
        s = BeautifulSoup(s, "html.parser").get_text(" ")
    s = re.sub(r"\s+", " ", s).strip()
    if limit and len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s or None


def looks_like_hackathon(*texts: Optional[str]) -> bool:
    return any(t and HACK_WORDS.search(t) for t in texts)


def _first(d: Dict, keys: Iterable[str]) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, "", [], {}):
            return d[k]
    return None


def _name(v: Any, depth: int = 0) -> Optional[str]:
    """Best human-readable string from a value that may be a dict/list."""
    if v is None or depth > 3:
        return None
    if isinstance(v, str):
        return clean_text(v)
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, dict):
        for k in NAME_KEYS:
            if k in v:
                got = _name(v[k], depth + 1)
                if got:
                    return got
        if "address" in v:
            return _name(v["address"], depth + 1)
        return None
    if isinstance(v, list):
        names = [n for n in (_name(x, depth + 1) for x in v[:4]) if n]
        return ", ".join(dict.fromkeys(names)) or None
    return None


def _scalar(v: Any) -> Any:
    if isinstance(v, dict):
        for k in ("date", "dateTime", "datetime", "value", "iso", "start", "utc"):
            if k in v:
                return v[k]
        return None
    return v


# ------------------------------------------------------------ embedded data
def embedded_json(soup: BeautifulSoup) -> List[Any]:
    """All JSON payloads embedded in a page (JSON-LD, Next.js, Angular, Nuxt)."""
    out: List[Any] = []
    rsc_chunks: List[str] = []
    for tag in soup.find_all("script"):
        txt = tag.string if tag.string is not None else tag.get_text()
        if not txt or not txt.strip():
            continue
        t = (tag.get("type") or "").lower()
        i = tag.get("id") or ""
        if txt.lstrip().startswith("self.__next_f.push("):
            arg = txt[txt.find("(") + 1: txt.rfind(")")]
            try:
                arr = json.loads(arg)
                if len(arr) > 1 and isinstance(arr[1], str):
                    rsc_chunks.append(arr[1])
            except Exception:
                pass
            continue
        if t in ("application/json", "application/ld+json") or i in (
                "__NEXT_DATA__", "ng-state", "serverApp-state", "__NUXT_DATA__"):
            raw = txt.strip()
            if i.endswith("-state"):
                raw = (raw.replace("&q;", '"').replace("&a;", "&")
                       .replace("&s;", "'").replace("&l;", "<").replace("&g;", ">"))
            try:
                out.append(json.loads(raw))
            except Exception:
                pass
    if rsc_chunks:
        payload = "".join(rsc_chunks)
        for line in payload.split("\n"):
            m = re.match(r"^[0-9a-zA-Z]+:(?=[\[{])", line)
            if not m:
                continue
            try:
                out.append(json.loads(line[m.end():]))
            except Exception:
                continue
    return out


def _qualifies(d: Dict) -> bool:
    t = _first(d, TITLE_KEYS)
    if not isinstance(t, str) or not (3 <= len(t.strip()) <= 200):
        return False
    for keys in (START_KEYS, END_KEYS, DEADLINE_KEYS):
        v = _scalar(_first(d, keys))
        if v is not None and not isinstance(v, (dict, list)) and parse_date(v):
            return True
    return False


def find_event_dicts(obj: Any, limit: int = 3000) -> List[Dict]:
    """Walk any JSON and return dicts that look like events.
    A wrapper like {"event": {...}, "calendar": {...}} keeps the wrapper as `_parent`."""
    found: List[Dict] = []
    seen = set()
    stack: List[Any] = [obj]
    steps = 0
    while stack and steps < 300000 and len(found) < limit:
        cur = stack.pop()
        steps += 1
        if isinstance(cur, dict):
            ev = cur.get("event")
            target = None
            if isinstance(ev, dict) and _qualifies(ev):
                target = dict(ev)
                target["_parent"] = cur
            elif _qualifies(cur):
                target = cur
            if target is not None:
                key = (str(_first(target, TITLE_KEYS)).strip().lower(),
                       str(_scalar(_first(target, START_KEYS))))
                if key not in seen:
                    seen.add(key)
                    found.append(target)
                continue
            stack.extend(reversed([v for v in cur.values() if isinstance(v, (dict, list))]))
        elif isinstance(cur, list):
            stack.extend(reversed([v for v in cur if isinstance(v, (dict, list))]))
    return found


def events_in_soup(soup: BeautifulSoup) -> List[Dict]:
    return find_event_dicts(embedded_json(soup))


def events_in_html(html: str) -> List[Dict]:
    return events_in_soup(soupify(html))


# --------------------------------------------------------------- normalising
def detect_mode(value: Any, location: Optional[str] = None,
                text: Optional[str] = None) -> Optional[str]:
    if isinstance(value, bool):
        return "online" if value else None
    s = (str(value) if value is not None else "").lower()
    if "hybrid" in s or "mixed" in s:
        return "hybrid"
    if any(w in s for w in ("online", "virtual", "remote", "digital")):
        return "online"
    if any(w in s for w in ("offline", "in_person", "in-person", "in person",
                            "physical", "onsite", "on-site")):
        return "offline"
    loc = (location or "").lower()
    if loc:
        if any(w in loc for w in ("online", "virtual", "remote")):
            return "online"
        return "offline"
    if text:
        t = text.lower()
        if "hybrid" in t:
            return "hybrid"
        on = len(re.findall(r"\b(online|virtual|remote)\b", t))
        off = len(re.findall(r"\b(offline|in-person|in person|on-site|onsite|venue)\b", t))
        if on and on > off:
            return "online"
        if off and off >= on:
            return "offline"
    return None


def interpret_prize(raw: Any, default_currency: str = "USD"
                    ) -> Tuple[Optional[str], Optional[float], Optional[bool]]:
    """Any prize-ish value -> (display_text, usd, has_prize)."""
    if raw is None:
        return None, None, None
    if isinstance(raw, bool):
        return None, None, raw
    if isinstance(raw, (int, float)):
        if raw <= 0:
            return None, None, False
        return f"{raw:,.0f} {default_currency}", to_usd(float(raw), default_currency), True
    if isinstance(raw, str):
        txt = clean_text(raw, 120)
        if not txt or txt.strip() in ("0", "$0", "₹0", "-", "none", "None", "N/A"):
            return None, None, False
        usd, _ = parse_prize(txt, default_currency, require_currency=False)
        if usd is not None and usd <= 0:
            return None, None, False
        return txt, usd, True
    if isinstance(raw, list):
        if not raw:
            return None, None, False
        total, cur, names = 0.0, default_currency, []
        for p in raw:
            if isinstance(p, dict):
                c = str(p.get("currency") or "").lower()
                if "rupee" in c or "inr" in c:
                    cur = "INR"
                elif "dollar" in c or "usd" in c:
                    cur = "USD"
                elif "eur" in c:
                    cur = "EUR"
                for k in ("cash", "amount", "prize_amount", "value", "money"):
                    try:
                        total += float(str(p.get(k)).replace(",", ""))
                        break
                    except (TypeError, ValueError):
                        continue
                n = _name(p)
                if n:
                    names.append(n)
            elif isinstance(p, str):
                names.append(p)
        if total > 0:
            sym = {"INR": "₹", "USD": "$", "EUR": "€"}.get(cur, cur + " ")
            return f"{sym}{total:,.0f} total", to_usd(total, cur), True
        return (", ".join(names[:3]) or "Prizes listed"), None, True
    if isinstance(raw, dict):
        for k in ("total", "amount", "value", "text", "display", "cash"):
            if k in raw:
                return interpret_prize(raw[k], raw.get("currency", default_currency)
                                       if str(raw.get("currency", "")).upper() in RATES
                                       else default_currency)
        return None, None, True
    return None, None, None


def detect_free(d: Dict) -> Optional[bool]:
    for src in (d, d.get("_parent") or {}):
        for k in ("is_free", "isFree", "free"):
            if isinstance(src.get(k), bool):
                return src[k]
        for k in ("isPaid", "is_paid", "paid"):
            if isinstance(src.get(k), bool):
                return not src[k]
        ti = src.get("ticket_info")
        if isinstance(ti, dict) and isinstance(ti.get("is_free"), bool):
            return ti["is_free"]
        offers = src.get("offers")
        if isinstance(offers, dict):
            offers = [offers]
        if isinstance(offers, list) and offers:
            prices = []
            for o in offers:
                if isinstance(o, dict):
                    try:
                        prices.append(float(o.get("price")))
                    except (TypeError, ValueError):
                        pass
            if prices:
                return min(prices) == 0
    return None


def themes_of(d: Dict) -> List[str]:
    v = _first(d, THEME_KEYS)
    out: List[str] = []
    if isinstance(v, str):
        out = [x.strip() for x in re.split(r"[,|]", v) if x.strip()]
    elif isinstance(v, list):
        for x in v[:12]:
            n = _name(x) if not isinstance(x, str) else x.strip()
            if n:
                out.append(n)
    return list(dict.fromkeys(out))[:10]


def generic_fields(d: Dict, base_url: str, default_currency: str = "USD") -> Dict[str, Any]:
    """Map an event-like dict to Hackathon keyword arguments."""
    parent = d.get("_parent") or {}
    url = _first(d, URL_KEYS)
    if isinstance(url, str) and url.strip():
        url = urljoin(base_url, url.strip())
    else:
        url = None
    location = _name(_first(d, LOCATION_KEYS))
    if location and location.strip().lower() in PLACEHOLDERS:
        location = None
    desc = clean_text(_name(_first(d, DESC_KEYS)), 400)
    prize_text, usd, has = interpret_prize(_first(d, PRIZE_KEYS), default_currency)
    if has is None and desc:
        u2, snip, mentioned = prize_from_text(desc, default_currency)
        if mentioned is not None:
            has, usd, prize_text = mentioned, u2, snip
    regs = _first(d, ["registrations_count", "registerCount", "guest_count",
                      "participants", "participantCount", "rsvp_count", "going_count"])
    try:
        regs = int(regs) if regs is not None and not isinstance(regs, (dict, list)) else None
    except (TypeError, ValueError):
        regs = None
    organizer = _name(_first(d, ORG_KEYS)) or _name(_first(parent, ORG_KEYS))
    return dict(
        title=clean_text(_first(d, TITLE_KEYS), 200) or "Untitled",
        url=url,
        organizer=organizer,
        description=desc,
        start_date=parse_date(_scalar(_first(d, START_KEYS))),
        end_date=parse_date(_scalar(_first(d, END_KEYS))),
        deadline=parse_date(_scalar(_first(d, DEADLINE_KEYS))),
        mode=detect_mode(_first(d, MODE_KEYS), location),
        location=location,
        prize_text=prize_text,
        prize_usd=usd,
        has_prize=has,
        is_free=detect_free(d),
        themes=themes_of(d),
        registrations=regs,
    )


# ------------------------------------------------------------- HTML helpers
def meta_info(soup: BeautifulSoup) -> Dict[str, Optional[str]]:
    def meta(*names):
        for n in names:
            tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if tag and tag.get("content"):
                return clean_text(tag["content"])
        return None

    title = meta("og:title", "twitter:title")
    if not title and soup.title:
        title = clean_text(soup.title.get_text())
    if title:
        title = re.sub(r"^(log ?in|sign ?in|sign ?up|register)\s*[·|:-]\s*", "", title, flags=re.I)
        for sep in (" | ", " · ", " – ", " — ", " - "):
            if sep in title and len(title.split(sep)[0]) >= 6:
                title = title.split(sep)[0].strip()
                break
    return {"title": title, "description": meta("og:description", "description"),
            "url": meta("og:url")}


OTHER_EVENTS_RE = re.compile(
    r"\b(similar events|related events|more events|other events|you may also like|"
    r"recommended events|upcoming events near|explore more events|people also viewed)\b", re.I)


def page_text(soup: BeautifulSoup, limit: int = 15000) -> str:
    """Visible text of the page's main content, cut before any 'similar events'
    section so other events' dates and prizes are not mistaken for this one's."""
    root = soup.find("main") or soup.body or soup
    for t in root.find_all(["script", "style", "noscript", "svg", "nav", "footer"]):
        t.decompose()
    text = clean_text(root.get_text(" ")) or ""
    m = OTHER_EVENTS_RE.search(text, 200)
    if m:
        text = text[: m.start()]
    return text[:limit]


def card_links(soup: BeautifulSoup, base_url: str, href_re: "re.Pattern",
               max_card_chars: int = 700) -> List[Dict[str, str]]:
    """Links matching href_re, each with a title and the text of its surrounding card."""
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        full = urljoin(base_url, a["href"]).split("#")[0]
        if not href_re.search(full) or full in seen:
            continue
        h = a.find(["h1", "h2", "h3", "h4", "h5", "h6"])
        title = clean_text(h.get_text(" ")) if h else clean_text(a.get_text(" "))
        title = title or clean_text(a.get("title")) or clean_text(a.get("aria-label"))
        container, node = a, a
        for _ in range(6):
            if node.parent is None:
                break
            node = node.parent
            t = clean_text(node.get_text(" ")) or ""
            if len(t) > max_card_chars:
                break
            container = node
        card_text = clean_text(container.get_text(" ")) or ""
        if not title:
            h = container.find(["h1", "h2", "h3", "h4", "h5", "h6"])
            title = clean_text(h.get_text(" ")) if h else None
        if not title or len(title) < 3:
            continue
        seen.add(full)
        out.append({"url": full, "title": clean_text(title, 160), "text": card_text})
    return out


def fill_from_text(kw: Dict[str, Any], text: str, default_currency: str = "USD") -> Dict[str, Any]:
    """Fill missing dates / mode / prize / free from free text (cards, detail pages)."""
    if not text:
        return kw
    if not (kw.get("start_date") or kw.get("end_date")):
        s, e = find_range_in_text(text)
        kw["start_date"], kw["end_date"] = s, e or s
    if not kw.get("deadline"):
        kw["deadline"] = find_deadline_in_text(text)
    if not kw.get("mode"):
        kw["mode"] = detect_mode(None, None, text)
    if kw.get("has_prize") is None:
        usd, snip, has = prize_from_text(text, default_currency)
        if has is not None:
            kw["has_prize"], kw["prize_usd"], kw["prize_text"] = has, usd, snip
    if kw.get("is_free") is None:
        if re.search(r"free (registration|entry|to (join|register|participate|attend))|"
                     r"no (registration|entry) fee|\bfree\b", text, re.I):
            kw["is_free"] = True
        elif re.search(r"(registration|entry|ticket) fee", text, re.I):
            kw["is_free"] = False
    return kw
