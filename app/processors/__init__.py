"""Processor registry. Each website has its own processor file; register new
ones here and they show up in the UI automatically (grouped by `category`)."""
from typing import Dict

from app.processors.aicrowd import AIcrowdProcessor
from app.processors.aiforgood import AIForGoodProcessor
from app.processors.allevents import AllEventsProcessor
from app.processors.aws_builder import AWSBuilderProcessor
from app.processors.base import BaseProcessor
from app.processors.cerebralvalley import CerebralValleyProcessor
from app.processors.cncf import CNCFProcessor
from app.processors.codechef import CodeChefProcessor
from app.processors.codeforces import CodeforcesProcessor
from app.processors.commudle import CommudleProcessor
from app.processors.devevents import DevEventsProcessor
from app.processors.devfolio import DevfolioProcessor
from app.processors.devpost import DevpostProcessor
from app.processors.dorahacks import DoraHacksProcessor
from app.processors.ethglobal import ETHGlobalProcessor
from app.processors.eventbrite import EventbriteProcessor
from app.processors.eventopia import EventopiaProcessor
from app.processors.gdg import GDGProcessor
from app.processors.google_events import GoogleEventsProcessor
from app.processors.google_startups import GoogleStartupsProcessor
from app.processors.hack2skill import Hack2skillProcessor
from app.processors.hackclub import HackClubProcessor
from app.processors.hackculture import HackCultureProcessor
from app.processors.homingo import HomingoProcessor
from app.processors.ibm import IBMProcessor
from app.processors.innovateindia import InnovateIndiaProcessor
from app.processors.kaggle import KaggleProcessor
from app.processors.lablab import LablabProcessor
from app.processors.luma import LumaProcessor
from app.processors.meetup import MeetupProcessor
from app.processors.mlh import MLHProcessor
from app.processors.reactor import ReactorProcessor
from app.processors.reskilll import ReskilllProcessor
from app.processors.superteam import SuperteamProcessor
from app.processors.taikai import TaikaiProcessor
from app.processors.techsnap import TechsnapProcessor
from app.processors.trailblazer import TrailblazerProcessor
from app.processors.unstop import UnstopProcessor
from app.processors.zindi import ZindiProcessor

CATEGORY_ORDER = ["Hackathon platforms", "Official company & community", "Events & communities",
                  "Competitions & contests", "India government & programs"]

_ALL = [
    # hackathon platforms
    DevpostProcessor(), UnstopProcessor(), DevfolioProcessor(), MLHProcessor(), DoraHacksProcessor(),
    CommudleProcessor(), Hack2skillProcessor(), TechsnapProcessor(), ReskilllProcessor(), TaikaiProcessor(),
    LablabProcessor(), HackClubProcessor(), ETHGlobalProcessor(), HomingoProcessor(),
    # official company & community
    AWSBuilderProcessor(), GDGProcessor(), GoogleEventsProcessor(), GoogleStartupsProcessor(),
    ReactorProcessor(), TrailblazerProcessor(), CNCFProcessor(), IBMProcessor(), AIForGoodProcessor(),
    HackCultureProcessor(),
    # events & communities
    LumaProcessor(), CerebralValleyProcessor(), MeetupProcessor(), EventbriteProcessor(),
    AllEventsProcessor(), EventopiaProcessor(), DevEventsProcessor(),
    # competitions & contests
    KaggleProcessor(), ZindiProcessor(), AIcrowdProcessor(), SuperteamProcessor(),
    CodeChefProcessor(), CodeforcesProcessor(),
    # India government
    InnovateIndiaProcessor(),
]

PROCESSORS: Dict[str, BaseProcessor] = {p.key: p for p in _ALL}
