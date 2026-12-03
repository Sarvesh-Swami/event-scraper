"""Google Developer Groups - Bevy community site (see bevy.py for the API)."""
from app.processors.bevy import BevyProcessor


class GDGProcessor(BevyProcessor):
    key = "gdg"
    name = "Google Developer Groups"
    homepage = "https://gdg.community.dev/events/"
    method = "Bevy public API (gdg.community.dev/api/event): all live GDG events worldwide"
    site = "gdg.community.dev"
    community = "Google Developer Groups"
