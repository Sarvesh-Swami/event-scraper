"""Date parsing helpers. Every site writes dates differently, so these try hard."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional, Tuple

from dateutil import parser as dparser

MONTHS = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
MONTH_RE = re.compile(r"\b" + MONTHS + r"\b", re.I)
ORDINAL_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b", re.I)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
NUMERIC_RE = re.compile(r"\b\d{1,2}[/.]\d{1,2}[/.]\d{2,4}\b")

_D = r"\d{1,2}(?:st|nd|rd|th)?"
_Y = r"(?:,?\s+\d{4})?"
# "Nov 21 - 23, 2025", "Nov 21, 2025 - Jan 2, 2026", "21 Nov - 23 Nov 2025"
RANGE_RE = re.compile(
    rf"(?:{MONTHS}\.?\s+{_D}{_Y}|{_D}\s+{MONTHS}\.?{_Y})\s*(?:-|–|—|to)\s*"
    rf"(?:{MONTHS}\.?\s+{_D}{_Y}|{_D}(?:\s+{MONTHS}\.?)?{_Y})"
    rf"|\b{_D}\s*(?:-|–|—)\s*{_D}\s+{MONTHS}\.?{_Y}"
    r"|\b\d{1,2}[/.]\d{1,2}[/.]\d{4}\s*(?:-|–|—|to)\s*\d{1,2}[/.]\d{1,2}[/.]\d{4}\b",
    re.I,
)
SINGLE_RE = re.compile(
    rf"{MONTHS}\.?\s+{_D}{_Y}|{_D}\s+{MONTHS}\.?{_Y}|\b\d{{4}}-\d{{2}}-\d{{2}}\b|"
    r"\b\d{1,2}/\d{1,2}/\d{4}\b",
    re.I,
)
DEADLINE_RE = re.compile(
    r"(deadline|last date|register by|apply by|registrations? clos\w*|"
    r"submissions? (?:due|clos\w*)|ends? on)[^\n]{0,60}",
    re.I,
)


def today() -> date:
    return date.today()


def _infer_year(d: date) -> date:
    """A date written without a year ("Dec 4") is assumed to be upcoming."""
    if d < today() - timedelta(days=120):
        try:
            return d.replace(year=d.year + 1)
        except ValueError:
            return d
    return d


def parse_date(value: Any) -> Optional[date]:
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        v = float(value)
        if v > 1e11:          # milliseconds
            v /= 1000
        if v < 1e8:           # too small to be a unix timestamp
            return None
        try:
            return datetime.fromtimestamp(v, tz=timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s or len(s) > 80:
        return None
    if s.isdigit():
        return parse_date(int(s))
    m = ISO_RE.match(s)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    if not (MONTH_RE.search(s) or NUMERIC_RE.search(s)):
        return None
    s2 = ORDINAL_RE.sub(r"\1", s)
    has_year = bool(YEAR_RE.search(s2))
    try:
        dt = dparser.parse(s2, fuzzy=True, dayfirst=True,
                           default=datetime(today().year, 1, 1))
    except (ValueError, OverflowError, TypeError):
        return None
    d = dt.date()
    return d if has_year else _infer_year(d)


def parse_range(text: Any) -> Tuple[Optional[date], Optional[date]]:
    """'Nov 03 - Dec 15, 2026' -> (2026-11-03, 2026-12-15)."""
    if not text or not isinstance(text, str):
        d = parse_date(text)
        return d, d
    s = ORDINAL_RE.sub(r"\1", text.strip())
    if re.search(r"\d{4}-\d{2}-\d{2}", s):
        parts = re.split(r"\s+(?:-|–|—|to)\s+", s, maxsplit=1)
    else:
        parts = re.split(r"\s*(?:–|—|-)\s*|\s+to\s+", s, maxsplit=1)
    if len(parts) == 1:
        d = parse_date(s)
        return d, d
    left, right = parts[0].strip(" ,"), parts[1].strip(" ,")
    year = YEAR_RE.search(right) or YEAR_RE.search(left)
    lm, rm = MONTH_RE.search(left), MONTH_RE.search(right)
    if lm and not rm:
        right = f"{lm.group(0)} {right}"
    elif rm and not lm:            # "10–12 January 2027"
        left = f"{left} {rm.group(0)}"
    if year and not YEAR_RE.search(left):
        left = f"{left}, {year.group(0)}"
    if year and not YEAR_RE.search(right):
        right = f"{right}, {year.group(0)}"
    start, end = parse_date(left), parse_date(right)
    if start and end and start > end:
        try:
            start = start.replace(year=start.year - 1)
        except ValueError:
            pass
    return start, end


def find_range_in_text(text: str) -> Tuple[Optional[date], Optional[date]]:
    if not text:
        return None, None
    m = RANGE_RE.search(text)
    if m:
        s, e = parse_range(m.group(0))
        if s or e:
            return s, e
    dates = find_dates_in_text(text, limit=1)
    if dates:
        return dates[0], None
    return None, None


def find_dates_in_text(text: str, limit: int = 5) -> List[date]:
    out: List[date] = []
    for m in SINGLE_RE.finditer(text or ""):
        d = parse_date(m.group(0))
        if d and d not in out:
            out.append(d)
            if len(out) >= limit:
                break
    return out


def find_deadline_in_text(text: str) -> Optional[date]:
    for m in DEADLINE_RE.finditer(text or ""):
        found = find_dates_in_text(m.group(0), limit=1)
        if found:
            return found[0]
    return None
