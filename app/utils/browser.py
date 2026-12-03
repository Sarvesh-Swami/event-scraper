"""Optional headless browser (Playwright) for sites that build their listings
with JavaScript. It records every JSON response the page loads, so processors can
read the site's own internal API data.

Install once to enable:
    pip install playwright
    python -m playwright install chromium
"""
from __future__ import annotations

import asyncio
import sys
from typing import Any, Dict, List, Tuple

from app.utils.http import UA


class BrowserUnavailable(RuntimeError):
    pass


def browser_available() -> bool:
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


def _render_in_thread(url: str, wait_ms: int, scrolls: int) -> Tuple[str, List[Dict[str, Any]]]:
    from playwright.async_api import async_playwright

    async def run():
        responses = []
        bodies: List[Dict[str, Any]] = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                ctx = await browser.new_context(user_agent=UA, locale="en-US")
                page = await ctx.new_page()
                page.on("response", lambda r: responses.append(r))
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                try:
                    await page.wait_for_load_state("networkidle", timeout=wait_ms)
                except Exception:
                    pass
                for _ in range(scrolls):
                    await page.mouse.wheel(0, 5000)
                    await page.wait_for_timeout(900)
                html = await page.content()
                for r in responses[:200]:
                    ct = (r.headers.get("content-type") or "").lower()
                    if "json" not in ct:
                        continue
                    try:
                        bodies.append({"url": r.url, "data": await r.json()})
                    except Exception:
                        continue
                return html, bodies
            finally:
                await browser.close()

    # Own event loop in a worker thread. On Windows Playwright needs a Proactor
    # loop, which uvicorn's loop may not be.
    loop = asyncio.ProactorEventLoop() if sys.platform.startswith("win") else asyncio.new_event_loop()
    try:
        return loop.run_until_complete(run())
    finally:
        loop.close()


async def render_page(url: str, wait_ms: int = 8000, scrolls: int = 2
                      ) -> Tuple[str, List[Dict[str, Any]]]:
    """Returns (final_html, [{url, data}, ...json responses])."""
    if not browser_available():
        raise BrowserUnavailable(
            "Playwright is not installed. Run: pip install playwright && "
            "python -m playwright install chromium")
    return await asyncio.to_thread(_render_in_thread, url, wait_ms, scrolls)
