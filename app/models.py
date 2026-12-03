"""Data models shared by the API, the processors and the filter engine."""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# Opportunity types. Order = order in the UI.
KINDS = {
    "hackathon": "Hackathons",
    "competition": "Competitions & challenges",
    "contest": "Coding contests & quizzes",
    "bounty": "Bounties & grants",
    "workshop": "Workshops & webinars",
    "conference": "Conferences",
    "event": "Meetups & community events",
    "program": "Programs, accelerators & scholarships",
}


class Hackathon(BaseModel):
    """One normalised event, whatever site it came from."""

    source: str                       # processor key, e.g. "devpost"
    source_name: str = ""             # display name, e.g. "Devpost"
    title: str
    url: Optional[str] = None
    organizer: Optional[str] = None
    description: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    deadline: Optional[date] = None   # registration / submission deadline
    mode: Optional[str] = None        # "online" | "offline" | "hybrid"
    location: Optional[str] = None
    prize_text: Optional[str] = None
    prize_usd: Optional[float] = None  # rough USD value, for min-prize filtering
    has_prize: Optional[bool] = None   # None = unknown
    is_free: Optional[bool] = None     # None = unknown
    themes: List[str] = Field(default_factory=list)
    registrations: Optional[int] = None
    status: Optional[str] = None
    is_hackathon: bool = False         # kind == "hackathon"
    kind: str = "event"                # one of KINDS
    also_on: List[str] = Field(default_factory=list)  # other sites listing the same event
    drop_reason: Optional[str] = None  # set on filtered-out items (when asked for)

    @model_validator(mode="after")
    def _kind_matches_flag(self):
        if self.is_hackathon:
            self.kind = "hackathon"
        elif self.kind == "hackathon":
            self.is_hackathon = True
        return self


def _split(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    return [str(x).strip() for x in v if str(x).strip()]


class SearchFilters(BaseModel):
    """Everything the UI can ask for."""

    sites: List[str] = Field(default_factory=list)

    # Dates. date_on = one specific day (overrides from/to).
    date_on: Optional[date] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    # What the dates are compared against:
    #   event    -> the event is running on that day / overlaps the range
    #   start    -> the event starts on that day / inside the range
    #   deadline -> registration/submission deadline on that day / inside the range
    date_field: Literal["event", "start", "deadline"] = "event"

    prize: Literal["any", "yes", "no"] = "any"
    min_prize_usd: Optional[float] = None

    organizers: List[str] = Field(default_factory=list)   # names from app/organizers.py or free text
    locations: List[str] = Field(default_factory=list)    # names from app/locations.py
    include_online: bool = True                           # with locations: keep online events too
    keywords: str = ""                                    # comma separated, any match
    mode: Literal["any", "online", "offline", "hybrid"] = "any"

    free_only: bool = False
    kinds: List[str] = Field(default_factory=lambda: ["hackathon"])   # opportunity types; [] = all
    hackathons_only: bool = True   # old option; used only when `kinds` is not sent
    include_unknown: bool = True   # keep items whose date/prize/mode/location is unknown
    hide_ended: bool = True        # with no date set: drop events that already finished
    show_dropped: bool = False     # also return filtered-out items with the reason

    max_per_site: int = Field(1000, ge=1, le=5000)
    refresh: bool = False          # ignore the in-memory cache

    _split_lists = field_validator("organizers", "locations", "kinds", mode="before")(_split)

    @model_validator(mode="after")
    def _single_day(self):
        if self.date_on:
            self.date_from = self.date_to = self.date_on
        if "kinds" not in self.model_fields_set and not self.hackathons_only:
            self.kinds = []
        self.kinds = [k for k in self.kinds if k in KINDS]
        return self


class SiteStatus(BaseModel):
    """Live progress + final report for one site in one search."""

    key: str
    name: str
    state: str = "queued"              # queued | running | done | cached | error
    stage: str = ""                    # what it is doing right now
    done: int = 0                      # progress units finished (pages / requests)
    total: int = 0                     # progress units expected (0 = unknown)
    reported_total: Optional[int] = None   # how many events the site says exist for our query
    fetched: int = 0                   # events we actually got
    matched: int = 0                   # events shown after filters
    dropped: Dict[str, int] = Field(default_factory=dict)   # reason -> count
    ok: bool = True
    error: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    elapsed_ms: int = 0
    cached: bool = False


class SearchResponse(BaseModel):
    job_id: str = ""
    total: int
    results: List[Hackathon]
    sites: List[SiteStatus]
    generated_at: str
    run_dir: Optional[str] = None
