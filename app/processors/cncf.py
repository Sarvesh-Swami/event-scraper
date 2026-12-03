"""CNCF community - Bevy community site (see bevy.py for the API)."""
from app.processors.bevy import BevyProcessor


class CNCFProcessor(BevyProcessor):
    key = "cncf"
    name = "CNCF Community"
    homepage = "https://community.cncf.io/"
    method = "Bevy public API: Cloud Native Computing Foundation community events"
    site = "community.cncf.io"
    community = "CNCF"
