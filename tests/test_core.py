"""Offline tests for parsers, extractors, processors' mapping and filters."""
import json
from datetime import date, timedelta

from app.filters import apply_filters
from app.models import Hackathon, SearchFilters
from app.processors.devpost import DevpostProcessor
from app.processors.unstop import UnstopProcessor
from app.utils.dates import find_range_in_text, parse_date, parse_range
from app.utils.extract import events_in_html, generic_fields
from app.utils.feeds import parse_ics, parse_sitemap
from app.utils.prizes import parse_prize, prize_from_text


def test_parse_range_variants():
    assert parse_range("Nov 03 - Dec 15, 2026") == (date(2026, 11, 3), date(2026, 12, 15))
    assert parse_range("Nov 20 - 22, 2026") == (date(2026, 11, 20), date(2026, 11, 22))
    assert parse_range("Dec 20 - Jan 05, 2027") == (date(2026, 12, 20), date(2027, 1, 5))
    assert parse_range("Dec 01, 2026 - Jan 10, 2027") == (date(2026, 12, 1), date(2027, 1, 10))
    assert parse_range("2026-12-01 - 2026-12-03") == (date(2026, 12, 1), date(2026, 12, 3))


def test_parse_date_misc():
    assert parse_date("2026-11-26T10:00:00Z") == date(2026, 11, 26)
    assert parse_date("Nov 26th, 2026") == date(2026, 11, 26)
    assert parse_date(1796000000) is not None
    assert parse_date("hello") is None
    assert find_range_in_text("Join us November 21 – 23, 2026 in Delhi") == (date(2026, 11, 21), date(2026, 11, 23))


def test_prizes():
    assert parse_prize("₹10L")[0] == 12000.0
    assert parse_prize("$10,000")[0] == 10000.0
    assert parse_prize("₹1,00,000 in prizes")[0] == 1200.0
    assert parse_prize("2026 edition")[0] is None
    usd, _, has = prize_from_text("Win prizes worth $5,000 and swag!")
    assert usd == 5000 and has is True
    assert prize_from_text("A fun meetup")[2] is None


def test_devpost_mapping():
    h = DevpostProcessor()._map({
        "title": "Cosmo Hacks", "url": "https://cosmo.devpost.com/",
        "organization_name": "Google Developer Groups",
        "submission_period_dates": "Dec 01 - 20, 2026",
        "prize_amount": "$<span data-currency-value>10,000</span>",
        "prizes_counts": {"cash": 3, "other": 1},
        "displayed_location": {"location": "Online"},
        "themes": [{"name": "Machine Learning/AI"}],
        "registrations_count": 120, "open_state": "open",
    })
    assert h.start_date == date(2026, 12, 1) and h.end_date == date(2026, 12, 20)
    assert h.prize_usd == 10000 and h.has_prize and h.mode == "online"


def test_unstop_mapping():
    h = UnstopProcessor()._map({
        "title": "AI Sprint", "public_url": "hackathons/ai-sprint-123",
        "organisation": {"name": "Amazon"}, "end_date": "2026-12-12T23:59:00+05:30",
        "regnRequirements": {"start_regn_dt": "2026-11-01T00:00:00+05:30",
                             "end_regn_dt": "2026-12-05T23:59:00+05:30"},
        "prizes": [{"cash": 50000, "currency": "fa-rupee"}, {"cash": 25000, "currency": "fa-rupee"}],
        "region": "online", "isPaid": False, "registerCount": 900,
    })
    assert h.url == "https://unstop.com/hackathons/ai-sprint-123"
    assert h.deadline == date(2026, 12, 5) and h.has_prize and h.prize_usd == 900.0
    assert h.is_free is True and h.mode == "online"


def test_embedded_luma_like_data():
    data = {"props": {"pageProps": {"initialData": {"events": [
        {"event": {"name": "GenAI Hackathon", "start_at": "2026-12-12T10:00:00Z",
                   "end_at": "2026-12-13T18:00:00Z", "url": "genai-hack",
                   "location_type": "offline", "geo_address_info": {"city": "Bengaluru"}},
         "calendar": {"name": "AWS User Group"}, "ticket_info": {"is_free": True}},
        {"event": {"name": "Founders dinner", "start_at": "2026-12-14T19:00:00Z", "url": "dinner"},
         "calendar": {"name": "VC club"}},
    ]}}}}
    html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></html>'
    evs = events_in_html(html)
    assert len(evs) == 2
    kw = generic_fields(evs[0], "https://luma.com/")
    assert kw["url"] == "https://luma.com/genai-hack"
    assert kw["organizer"] == "AWS User Group" and kw["is_free"] is True
    assert kw["mode"] == "offline" and kw["location"] == "Bengaluru"


def test_jsonld_event():
    ld = {"@context": "https://schema.org", "@type": "Event", "name": "Code Fest",
          "startDate": "2026-12-05", "endDate": "2026-12-06",
          "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
          "organizer": {"@type": "Organization", "name": "Google"},
          "offers": {"price": "0"}}
    html = f'<script type="application/ld+json">{json.dumps(ld)}</script>'
    kw = generic_fields(events_in_html(html)[0], "https://x.com/")
    assert kw["organizer"] == "Google" and kw["mode"] == "online" and kw["is_free"] is True


def test_feeds():
    urls, kids = parse_sitemap("<urlset><url><loc>https://e.in/event/a-2026-12-01-x</loc>"
                               "<lastmod>2026-11-25T06:24:28.582Z</lastmod></url></urlset>")
    assert urls == [("https://e.in/event/a-2026-12-01-x", date(2026, 11, 25))] and kids == []
    evs = parse_ics("BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Hack Night\nDTSTART:20261204T190000Z\nEND:VEVENT\nEND:VCALENDAR")
    assert evs[0]["SUMMARY"] == "Hack Night"


def test_cross_site_merge():
    from app.filters import dedupe
    a = Hackathon(source="devpost", source_name="Devpost", title="AWS MSP AI Hackathon",
                  url="https://a", start_date=date(2026, 11, 2), organizer="AWS",
                  prize_usd=64000, has_prize=True, prize_text="$64,000")
    b = Hackathon(source="techsnap", source_name="Techsnap", title="AWS MSP AI Hackathon 2026",
                  url="https://b", start_date=date(2026, 11, 1), deadline=date(2026, 12, 12))
    c = Hackathon(source="x", source_name="X", title="Other event", url="https://c")
    out, removed = dedupe([a, b, c])
    assert len(out) == 2 and removed[0][1] == "merged into Devpost listing"
    assert out[0].source == "devpost" and out[0].also_on == ["Techsnap"]
    assert out[0].deadline == date(2026, 12, 12)


def test_date_range_day_first():
    assert parse_range("10–12 January 2027") == (date(2027, 1, 10), date(2027, 1, 12))


def _h(**kw):
    base = dict(source="t", title="X Hackathon", is_hackathon=True)
    base.update(kw)
    return Hackathon(**base)


def test_filters():
    items = [
        _h(title="AWS GenAI Hackathon", organizer="Amazon Web Services",
           start_date=date(2026, 12, 10), end_date=date(2026, 12, 12), has_prize=True, prize_usd=5000),
        _h(title="GDG DevFest Hack", organizer="GDG Pune",
           start_date=date(2026, 12, 20), end_date=date(2026, 12, 21), has_prize=False),
        _h(title="Mystery Hack"),                                   # no date, no prize info
        _h(title="Founders dinner", is_hackathon=False, start_date=date(2026, 12, 11)),
    ]
    f = SearchFilters(sites=["t"], date_from=date(2026, 12, 11), date_to=date(2026, 12, 11))
    titles = [h.title for h in apply_filters(items, f)]
    assert titles == ["AWS GenAI Hackathon", "Mystery Hack"]

    f = SearchFilters(sites=["t"], date_from=date(2026, 12, 11), date_to=date(2026, 12, 11),
                      include_unknown=False)
    assert [h.title for h in apply_filters(items, f)] == ["AWS GenAI Hackathon"]

    assert [h.title for h in apply_filters(items, SearchFilters(organizers="aws"))] == ["AWS GenAI Hackathon"]
    assert [h.title for h in apply_filters(items, SearchFilters(organizers="Google"))] == ["GDG DevFest Hack"]
    assert [h.title for h in apply_filters(items, SearchFilters(prize="no", include_unknown=False))] == ["GDG DevFest Hack"]
    assert len(apply_filters(items, SearchFilters(min_prize_usd=1000, include_unknown=False))) == 1
    assert "Founders dinner" in [h.title for h in apply_filters(items, SearchFilters(hackathons_only=False))]


def test_single_day_and_reasons():
    from app.filters import evaluate
    f = SearchFilters(date_on=date(2026, 12, 11), date_from=date(2026, 1, 1))
    assert f.date_from == f.date_to == date(2026, 12, 11)
    items = [_h(title="A Hack", start_date=date(2026, 12, 10), end_date=date(2026, 12, 12)),
             _h(title="B Hack", start_date=date(2026, 12, 20)),
             _h(title="Dinner", is_hackathon=False, start_date=date(2026, 12, 11))]
    kept, dropped = evaluate(items, f)
    assert [h.title for h in kept] == ["A Hack"]
    assert sorted(r for _, r in dropped) == ["date outside range", "not a hackathon"]


def test_locations():
    from app import locations
    rx = locations.location_regex(["Delhi NCR"])
    assert rx.search("Sector 62, Noida, Uttar Pradesh") and rx.search("Gurgaon")
    assert not rx.search("Pune, Maharashtra")
    rx = locations.location_regex(["Karnataka"])
    assert rx.search("Bangalore") and rx.search("Manipal Institute") and not rx.search("Chennai")
    assert locations.coords_for(["Maharashtra"])[0][0] == "Mumbai"
    items = [_h(title="X Hack", location="Bengaluru, Karnataka", mode="offline"),
             _h(title="Y Hack", location="Online", mode="online"),
             _h(title="Z Hack", location="Pune", mode="offline")]
    got = [h.title for h in apply_filters(items, SearchFilters(locations=["Bengaluru"]))]
    assert got == ["X Hack", "Y Hack"]
    got = [h.title for h in apply_filters(items, SearchFilters(locations=["Bengaluru"], include_online=False))]
    assert got == ["X Hack"]


def test_organizer_list():
    items = [_h(title="Build with Gemini", organizer="GDG Pune"),
             _h(title="Hack for Meta-learning", organizer="Uni club",
                description="Use the slack channel"),
             _h(title="Llama Hack", organizer="Meta")]
    assert [h.title for h in apply_filters(items, SearchFilters(organizers=["Google"]))] == ["Build with Gemini"]
    assert [h.title for h in apply_filters(items, SearchFilters(organizers=["Meta"]))] == ["Hack for Meta-learning", "Llama Hack"]
    assert apply_filters(items, SearchFilters(organizers=["Salesforce"])) == []


def test_page_text_cuts_similar_events():
    from app.utils.extract import page_text, soupify
    html = "<main><h1>TechFest</h1><p>" + "About the fest. " * 20 + "</p><h2>Similar events</h2><p>Hacksprint 3.0 ₹1000</p></main>"
    t = page_text(soupify(html))
    assert "TechFest" in t and "Hacksprint" not in t


def test_hide_ended():
    from app.utils.dates import today
    old = _h(title="Old Hack", start_date=today() - timedelta(days=30), end_date=today() - timedelta(days=28))
    new = _h(title="New Hack", start_date=today() + timedelta(days=3))
    assert [h.title for h in apply_filters([old, new], SearchFilters())] == ["New Hack"]
    assert len(apply_filters([old, new], SearchFilters(hide_ended=False))) == 2


def test_kinds_filter():
    from app.filters import evaluate
    items = [_h(title="X Hack"),
             Hackathon(source="t", title="Kaggle Comp", kind="competition"),
             Hackathon(source="t", title="Starters 268", kind="contest"),
             Hackathon(source="t", title="Hack Night meetup", kind="event")]   # title says hack -> hackathon
    kept, dropped = evaluate(items, SearchFilters())                         # default = hackathons
    assert sorted(h.title for h in kept) == ["Hack Night meetup", "X Hack"]
    kept, dropped = evaluate(items, SearchFilters(kinds=["competition", "contest"]))
    assert sorted(h.title for h in kept) == ["Kaggle Comp", "Starters 268"]
    assert len(evaluate(items, SearchFilters(kinds=[]))[0]) == 4
    assert SearchFilters(hackathons_only=False).kinds == []                 # old option still works


def test_make_sets_kind():
    from app.processors.unstop import UnstopProcessor
    h = UnstopProcessor()._map({"title": "Quiz Night", "public_url": "quiz/x"}, "contest")
    assert h.kind == "contest" and not h.is_hackathon
    h = UnstopProcessor()._map({"title": "AI Hackathon", "public_url": "c/x"}, "competition")
    assert h.kind == "hackathon"


def test_numeric_date_range():
    assert find_range_in_text("SUBMISSION OPEN 17/11/2026 - 15/12/2026 Agri Innovate") == (date(2026, 11, 17), date(2026, 12, 15))


def test_guess_kind_for_general_sites():
    from app.processors.eventopia import EventopiaProcessor
    p = EventopiaProcessor()
    assert p.make(title="Axidots AI Innovation Challenge 2026").kind == "competition"
    assert p.make(title="GenAI Bootcamp").kind == "workshop"
    assert p.make(title="ICAI Summer School").kind == "program"
    assert p.make(title="Tech Mixer").kind == "event"
    assert p.make(title="AI Hackathon").kind == "hackathon"
