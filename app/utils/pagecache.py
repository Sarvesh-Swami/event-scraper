"""Disk cache of parsed event pages, for sites where we open one page per event
(Eventopia, Techsnap prize lookup). An entry is reused while the sitemap's
`lastmod` for that URL is unchanged (or for PAGE_CACHE_HOURS when there is none)."""
from __future__ import annotations

import json
import time
from typing import Any, Dict, Optional

from app import config
from app.logging_setup import log

PARSER_VERSION = 4   # bump to invalidate every cached page after parser changes


class PageCache:
    def __init__(self, name: str):
        self.path = config.PAGE_CACHE_DIR / f"{name}.json"
        self.data: Dict[str, Dict[str, Any]] = {}
        self.dirty = False
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if raw.get("version") == PARSER_VERSION:
                self.data = raw.get("pages", {})
        except FileNotFoundError:
            pass
        except Exception as e:
            log.warning("page cache %s unreadable (%s), starting fresh", self.path.name, e)

    def get(self, url: str, lastmod: Any = None) -> Optional[Dict[str, Any]]:
        e = self.data.get(url)
        if not e:
            return None
        if lastmod is not None:
            return e["item"] if e.get("lastmod") == str(lastmod) else None
        if time.time() - e.get("at", 0) < config.PAGE_CACHE_HOURS * 3600:
            return e["item"]
        return None

    def put(self, url: str, lastmod: Any, item: Optional[Dict[str, Any]]) -> None:
        self.data[url] = {"lastmod": str(lastmod) if lastmod is not None else None,
                          "at": time.time(), "item": item}
        self.dirty = True

    def save(self) -> None:
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": PARSER_VERSION, "pages": self.data},
                                  default=str), encoding="utf-8")
        tmp.replace(self.path)
        self.dirty = False
