"""Settings you are likely to want to change. Each list can also be set with an
environment variable (comma separated), e.g.  set LUMA_CATEGORIES=ai,tech"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _list(name: str, default: list) -> list:
    raw = os.getenv(name)
    if not raw:
        return default
    return [x.strip() for x in raw.split(",") if x.strip()]


# ---------------------------------------------------------------- Luma
# Luma's discover feed only returns events NEAR a point on the map, so we ask
# for each category around each city below (names from app/locations.py).
# If you pick cities/states in the UI, those are used instead.
LUMA_CATEGORIES = _list("LUMA_CATEGORIES", ["ai", "tech", "crypto"])
LUMA_CITIES = _list("LUMA_CITIES", ["Bengaluru", "Delhi", "Mumbai", "Pune", "Hyderabad", "Chennai"])
# Calendars to read completely (the part after luma.com/).
LUMA_CALENDARS = _list("LUMA_CALENDARS", ["ethglobal"])
LUMA_MAX_PER_FEED = int(os.getenv("LUMA_MAX_PER_FEED", "300"))

# ---------------------------------------------------------------- Eventbrite / AllEvents / dev.events
# Eventbrite search pages: the part after eventbrite.com/d/  (place/keyword)
EVENTBRITE_SEARCHES = _list("EVENTBRITE_SEARCHES", ["india/hackathon", "online/hackathon"])
EVENTBRITE_PAGES = int(os.getenv("EVENTBRITE_PAGES", "5"))
# AllEvents.in cities (names from app/locations.py) used when no Location is picked
ALLEVENTS_CITIES = _list("ALLEVENTS_CITIES", ["Bengaluru", "Delhi", "Mumbai", "Pune", "Hyderabad", "Chennai"])
# dev.events region pages: the part after dev.events/
DEVEVENTS_PAGES = _list("DEVEVENTS_PAGES", ["AS/IN", "online"])

# ---------------------------------------------------------------- Meetup
# Meetup has no public search. List the group url names you want to follow
# (the part after meetup.com/), e.g. "gdg-bangalore".
MEETUP_GROUPS = _list("MEETUP_GROUPS", [])

# ---------------------------------------------------------------- fetching
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "900"))   # reuse a site's data this long
HTTP_CONCURRENCY = int(os.getenv("HTTP_CONCURRENCY", "8"))       # parallel requests per site
SITE_TIMEOUT = int(os.getenv("SITE_TIMEOUT", "120"))
SLOW_SITE_TIMEOUT = int(os.getenv("SLOW_SITE_TIMEOUT", "300"))   # sites that open many pages
# Sites that open one page per event (Eventopia, Techsnap prize lookup) open at most this many
# per search. Parsed pages are cached on disk, so later searches are much faster.
DETAIL_PAGE_LIMIT = int(os.getenv("DETAIL_PAGE_LIMIT", "500"))
PAGE_CACHE_DIR = ROOT / "cache"
PAGE_CACHE_HOURS = int(os.getenv("PAGE_CACHE_HOURS", "24"))      # for pages without lastmod

# ---------------------------------------------------------------- logging
LOG_DIR = Path(os.getenv("LOG_DIR", str(ROOT / "logs")))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
# Save every search to logs/runs/<time>_<id>/ : filters, per-site summary, every fetched
# event with the reason it was kept or dropped, and the full log.
SAVE_RUNS = os.getenv("SAVE_RUNS", "1") == "1"
KEEP_RUNS = int(os.getenv("KEEP_RUNS", "30"))
