"""Big organizers for the UI pick list, with the other names they appear under.

`strict=True` means the name is a common word (Meta, Apple...) so we only look
for it in the organizer and title, not the description. Add entries freely."""
from __future__ import annotations

import re
from typing import Dict, List, Optional

ORGANIZERS: List[Dict] = [
    # --- Big tech
    {"name": "Google", "group": "Big Tech", "aliases": ["google", "gdg", "google developer groups", "google developers",
        "google cloud", "gemini", "google for startups", "google for developers", "firebase", "tensorflow",
        "kaggle", "deepmind", "gdsc", "google developer student clubs"]},
    {"name": "AWS / Amazon", "group": "Big Tech", "aliases": ["aws", "amazon web services", "amazon", "aws user group",
        "aws community", "bedrock", "aws builder"]},
    {"name": "Microsoft", "group": "Big Tech", "aliases": ["microsoft", "azure", "msft", "microsoft learn",
        "microsoft student ambassadors", "mlsa"]},
    {"name": "GitHub", "group": "Big Tech", "aliases": ["github"]},
    {"name": "Meta", "group": "Big Tech", "strict": True, "aliases": ["meta", "facebook", "llama", "pytorch", "whatsapp"]},
    {"name": "Apple", "group": "Big Tech", "strict": True, "aliases": ["apple", "swift student challenge"]},
    {"name": "IBM", "group": "Big Tech", "aliases": ["ibm", "watsonx", "red hat"]},
    {"name": "Oracle", "group": "Big Tech", "aliases": ["oracle"]},
    {"name": "Salesforce", "group": "Big Tech", "strict": True, "aliases": ["salesforce", "slack", "tableau", "trailhead"]},
    {"name": "Adobe", "group": "Big Tech", "aliases": ["adobe"]},
    {"name": "Samsung", "group": "Big Tech", "aliases": ["samsung"]},
    {"name": "Cisco", "group": "Big Tech", "aliases": ["cisco", "webex"]},
    # --- AI companies
    {"name": "OpenAI", "group": "AI", "aliases": ["openai", "chatgpt"]},
    {"name": "Anthropic", "group": "AI", "aliases": ["anthropic", "claude"]},
    {"name": "NVIDIA", "group": "AI", "aliases": ["nvidia", "cuda"]},
    {"name": "Hugging Face", "group": "AI", "aliases": ["hugging face", "huggingface"]},
    {"name": "Mistral AI", "group": "AI", "aliases": ["mistral"]},
    {"name": "Perplexity", "group": "AI", "aliases": ["perplexity"]},
    {"name": "Sarvam AI", "group": "AI", "aliases": ["sarvam"]},
    {"name": "Databricks", "group": "AI", "aliases": ["databricks"]},
    {"name": "Snowflake", "group": "AI", "aliases": ["snowflake"]},
    {"name": "MongoDB", "group": "AI", "aliases": ["mongodb"]},
    # --- Chips / hardware
    {"name": "Intel", "group": "Hardware", "aliases": ["intel"]},
    {"name": "AMD", "group": "Hardware", "aliases": ["amd"]},
    {"name": "Qualcomm", "group": "Hardware", "aliases": ["qualcomm", "snapdragon"]},
    # --- Web3
    {"name": "ETHGlobal", "group": "Web3", "aliases": ["ethglobal"]},
    {"name": "Ethereum Foundation", "group": "Web3", "aliases": ["ethereum foundation", "ethindia", "devcon"]},
    {"name": "Polygon", "group": "Web3", "aliases": ["polygon"]},
    {"name": "Solana", "group": "Web3", "aliases": ["solana", "superteam", "colosseum"]},
    {"name": "Coinbase / Base", "group": "Web3", "aliases": ["coinbase", "base batches"]},
    {"name": "Chainlink", "group": "Web3", "aliases": ["chainlink"]},
    # --- Hackathon platforms / communities
    {"name": "MLH (Major League Hacking)", "group": "Communities", "aliases": ["mlh", "major league hacking"]},
    {"name": "Devfolio", "group": "Communities", "aliases": ["devfolio"]},
    {"name": "Hack2skill", "group": "Communities", "aliases": ["hack2skill"]},
    {"name": "Unstop", "group": "Communities", "aliases": ["unstop"]},
    {"name": "Cerebral Valley", "group": "Communities", "aliases": ["cerebral valley"]},
    # --- Indian government & institutions
    {"name": "Smart India Hackathon / Govt of India", "group": "Government & Academia", "aliases": [
        "smart india hackathon", "sih", "meity", "aicte", "ministry of education", "government of india",
        "govt of india", "digital india", "niti aayog", "startup india", "isro", "drdo", "india ai", "indiaai"]},
    {"name": "IITs", "group": "Government & Academia", "aliases": ["iit", "indian institute of technology"]},
    {"name": "NITs / IIITs", "group": "Government & Academia", "aliases": ["nit", "iiit", "national institute of technology"]},
    {"name": "BITS Pilani", "group": "Government & Academia", "aliases": ["bits pilani", "bits goa", "bits hyderabad"]},
    {"name": "NASA (Space Apps)", "group": "Government & Academia", "aliases": ["nasa", "space apps"]},
    # --- Indian tech companies
    {"name": "Flipkart", "group": "Indian Companies", "aliases": ["flipkart"]},
    {"name": "Reliance Jio", "group": "Indian Companies", "aliases": ["reliance", "jio"]},
    {"name": "TCS", "group": "Indian Companies", "aliases": ["tcs", "tata consultancy", "codevita"]},
    {"name": "Infosys", "group": "Indian Companies", "aliases": ["infosys"]},
    {"name": "Wipro", "group": "Indian Companies", "aliases": ["wipro"]},
    {"name": "HCLTech", "group": "Indian Companies", "aliases": ["hcl", "hcltech"]},
    {"name": "Tata Group", "group": "Indian Companies", "aliases": ["tata"]},
    {"name": "Razorpay", "group": "Indian Companies", "aliases": ["razorpay"]},
    {"name": "PhonePe", "group": "Indian Companies", "aliases": ["phonepe"]},
    {"name": "Paytm", "group": "Indian Companies", "aliases": ["paytm"]},
    {"name": "Zomato / Swiggy", "group": "Indian Companies", "aliases": ["zomato", "swiggy"]},
    # --- Finance & consulting
    {"name": "Goldman Sachs", "group": "Finance & Consulting", "aliases": ["goldman sachs"]},
    {"name": "JPMorgan Chase", "group": "Finance & Consulting", "aliases": ["jpmorgan", "jp morgan", "jpmc"]},
    {"name": "Visa / Mastercard", "group": "Finance & Consulting", "strict": True, "aliases": ["visa", "mastercard"]},
    {"name": "American Express", "group": "Finance & Consulting", "aliases": ["american express", "amex"]},
    {"name": "Walmart", "group": "Finance & Consulting", "aliases": ["walmart"]},
    {"name": "Accenture / Deloitte", "group": "Finance & Consulting", "aliases": ["accenture", "deloitte", "kpmg", "pwc", "ernst & young"]},
]

_BY_NAME = {o["name"].lower(): o for o in ORGANIZERS}


def options() -> List[Dict]:
    groups: Dict[str, List[str]] = {}
    for o in ORGANIZERS:
        groups.setdefault(o["group"], []).append(o["name"])
    return [{"group": g, "items": items} for g, items in groups.items()]


def _rx(words: List[str]) -> "re.Pattern":
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(w) for w in words) + r")(?![a-z0-9])", re.I)


def build_matchers(selection: List[str]):
    """(strict_regex, loose_regex): strict ones only check organizer + title."""
    strict, loose = [], []
    for name in selection:
        o = _BY_NAME.get(name.strip().lower())
        if o:
            (strict if o.get("strict") else loose).extend(o["aliases"])
        elif name.strip():
            loose.append(name.strip().lower())     # free text typed by the user
    return (_rx(strict) if strict else None, _rx(loose) if loose else None)


def matches(organizer: Optional[str], title: str, description: Optional[str], matchers) -> bool:
    strict, loose = matchers
    head = " ".join(filter(None, [organizer, title]))
    if strict and strict.search(head):
        return True
    if loose and loose.search(" ".join(filter(None, [head, description]))):
        return True
    return False
