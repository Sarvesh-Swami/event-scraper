"""Shared logic for sites that only load their listings with JavaScript."""
from __future__ import annotations

from typing import Dict, List, Tuple

from app.processors.base import FetchContext
from app.utils.browser import BrowserUnavailable, render_page
from app.utils.extract import events_in_html, find_event_dicts


async def browser_events(ctx: FetchContext, url: str, wait_ms: int = 9000
                         ) -> Tuple[List[Dict], str, bool]:
    """Render the page and return (event_dicts, html, browser_was_used).
    Event dicts come from the JSON the page loaded plus data embedded in the HTML."""
    try:
        html, bodies = await render_page(url, wait_ms=wait_ms)
    except BrowserUnavailable as e:
        ctx.warn(str(e))
        return [], "", False
    except Exception as e:
        ctx.warn(f"browser failed on {url}: {e}")
        return [], "", False
    events = find_event_dicts([b["data"] for b in bodies])
    if not events:
        events = events_in_html(html)
    return events, html, True
