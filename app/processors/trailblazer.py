"""Salesforce Trailblazer Community Groups - Bevy community site (see bevy.py for the API)."""
from app.processors.bevy import BevyProcessor


class TrailblazerProcessor(BevyProcessor):
    key = "trailblazer"
    name = "Salesforce Trailblazer Groups"
    homepage = "https://www.trailblazercommunitygroups.com/events/"
    method = "Bevy public API: all live Salesforce Trailblazer Community Group events"
    site = "www.trailblazercommunitygroups.com"
    community = "Salesforce Trailblazer Community"
