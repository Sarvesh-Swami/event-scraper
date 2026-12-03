"""Prize text -> rough USD value. Rates are approximate and only used for the
"minimum prize" filter; edit RATES if you need them closer."""
from __future__ import annotations

import re
from typing import Optional, Tuple

RATES = {"USD": 1.0, "INR": 0.012, "EUR": 1.08, "GBP": 1.27, "AUD": 0.65,
         "CAD": 0.73, "SGD": 0.74, "AED": 0.27, "JPY": 0.0067}
SYMBOL = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£"}

_CUR = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "us$": "USD", "usd": "USD",
        "$": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP"}
_MULT = {"k": 1e3, "thousand": 1e3, "l": 1e5, "lac": 1e5, "lacs": 1e5, "lakh": 1e5,
         "lakhs": 1e5, "cr": 1e7, "crore": 1e7, "crores": 1e7, "m": 1e6, "mn": 1e6,
         "million": 1e6}

AMOUNT_RE = re.compile(
    r"(?P<cur>₹|rs\.?|inr|us\$|usd|\$|€|eur|£|gbp)?\s*"
    r"(?P<num>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*"
    r"(?P<mult>thousand|lakhs?|lacs?|crores?|million|mn|cr|k|l|m)?\b"
    r"(?:\s*(?P<cur2>usd|inr|eur|gbp)\b)?",
    re.I,
)
PRIZE_WORD_RE = re.compile(r"prize|reward|bount|worth|pool|cash award|swag|goodies", re.I)
NO_PRIZE_RE = re.compile(r"no (cash )?prizes?|without prizes?", re.I)


def to_usd(amount: float, currency: str) -> float:
    return round(amount * RATES.get(currency.upper(), 1.0), 2)


def parse_prize(text: str, default_currency: str = "USD",
                require_currency: bool = True) -> Tuple[Optional[float], Optional[str]]:
    """Largest money amount in the text, as (usd, matched_text)."""
    best: Optional[float] = None
    best_txt: Optional[str] = None
    for m in AMOUNT_RE.finditer(text or ""):
        cur = m.group("cur") or m.group("cur2")
        if not cur and require_currency:
            continue
        currency = _CUR.get((cur or "").lower(), default_currency)
        try:
            amount = float(m.group("num").replace(",", ""))
        except ValueError:
            continue
        mult = (m.group("mult") or "").lower()
        if mult:
            amount *= _MULT.get(mult, 1)
        usd = to_usd(amount, currency)
        if best is None or usd > best:
            best, best_txt = usd, m.group(0).strip()
    return best, best_txt


def prize_from_text(text: str, default_currency: str = "USD"
                    ) -> Tuple[Optional[float], Optional[str], Optional[bool]]:
    """Look for prize amounts near prize-related words in free text.
    Returns (usd, snippet, has_prize) where has_prize is None if nothing is said."""
    if not text:
        return None, None, None
    if NO_PRIZE_RE.search(text):
        return None, None, False
    best, snippet, mentioned = None, None, False
    for m in PRIZE_WORD_RE.finditer(text):
        mentioned = True
        window = text[max(0, m.start() - 90): m.end() + 90]
        usd, txt = parse_prize(window, default_currency, require_currency=True)
        if usd and (best is None or usd > best):
            best, snippet = usd, txt
    if best:
        return best, snippet, True
    return None, None, (True if mentioned else None)


def money_text(amount: float, currency: str) -> str:
    sym = SYMBOL.get(currency, currency + " ")
    return f"{sym}{amount:,.0f}"
