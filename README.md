# Event Scrapper

A FastAPI server with a classic web UI that pulls hackathons from 14 websites and
filters them by date, prizes, organizer, location, mode and keywords, with live
progress per site, a full log, and a report of how complete each site's data is.

## Quick start (Windows)

Double-click **`run.bat`**, then open <http://127.0.0.1:8000>.
It uses your existing `venv` (or `.venv`) folder, or creates `.venv`, and installs
the requirements.

By hand:

```bat
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Playwright (headless browser) is only needed for the Homingo page:
`pip install playwright` then `python -m playwright install chromium`.

## Deployment

Live at <https://events.sarveshh.me> (AWS EC2). Every push to `main` runs the tests and
deploys automatically. Server setup and troubleshooting: [aws-ec2-deploy-README.md](aws-ec2-deploy-README.md).

## Using the UI

1. **Websites**: tick the sites to process (grouped; "toggle" ticks a whole group).
   **Opportunity types**: hackathons by default; add competitions, workshops, contests...
2. **Date**: *Any date* (with "hide events that already ended"), *On a day* (one
   specific date) or *Between* two dates. *Match* says what the date is compared to:
   the event is running / the event starts / the registration deadline.
3. **Prizes**: any / has prizes / no prizes, plus an optional minimum (rough USD).
4. **Organizer**: tick from the list of big organizers (Google, AWS, Microsoft,
   OpenAI, Smart India Hackathon, IITs, Flipkart, ...), or type others. Each entry
   also matches its other names (Google = GDG, Google Cloud, Gemini...). Edit
   `app/organizers.py` to add more.
5. **Location**: tick regions (Delhi NCR...), cities, states or international hubs.
   A state matches all its cities; Bangalore = Bengaluru, Gurgaon = Gurugram, etc.
   *Also show online events* keeps online events when you pick a place. Edit
   `app/locations.py` to add more.
6. **Options**: *Keep items with unknown date/prize/place* keeps events a site gave
   no information for. *Also list filtered-out items* shows every dropped event in
   grey with the reason, so you can check the filters aren't hiding things.

### While it runs

- **Site Report**: one progress bar per site, plus for every site:
  - *Site says*: how many events the site itself reports for the query
  - *Fetched*: how many we actually downloaded. Shown in red if fewer than *Site says*.
  - *Shown*: how many are in the results after your filters
  - *Filtered out (why)*: counts per reason (date outside range, organizer,
    not a hackathon, merged with the same event on another site...)
- **Log**: live log of every request (URL, status, time, size), every page, and
  every warning. Filter by site, hide requests, or download the full log.

## Logs and saved runs

- `logs/scrapper.log`: everything, rotating (5 MB x 5 files).
- `logs/runs/<time>_<id>/` for every search (last 30 kept):
  - `filters.json`: what you searched for
  - `summary.json`: the site report
  - `sites/<site>.json`: **every** event fetched from that site, with `shown`
    true/false and the `drop_reason`. Use this to check extraction quality.
  - `run.log`: the log of that search

## Sites (38) and how each is read (audited 3 Dec 2026)

"Site says" in the report is the site's own count; every source below matched it in testing.

**Hackathon platforms**

| Site | Method |
|---|---|
| Devpost | JSON API `devpost.com/api/hackathons`, 40/page to `total_count` |
| Unstop | JSON API, **every opportunity type**: hackathons, competitions, quizzes, hiring challenges, workshops, conferences, scholarships (~1,100 open) |
| Devfolio | JSON API `api.devfolio.co/api/hackathons` (open + upcoming + live) |
| MLH | season pages with embedded event data, all `upcoming_page`s, current + next season |
| DoraHacks | JSON API `dorahacks.io/api/v1/hub/hackathons` (ongoing + upcoming) |
| Commudle | JSON API `json.commudle.com/api/v2/hackathons` |
| Hack2skill | JSON API `hack2skill.com/api/v1/innovator/public/event/public-list` |
| Techsnap | data embedded in `/hackathons`, checked against the count in the page title |
| Reskilll | server-rendered cards on `/allhacks` |
| TAIKAI | GraphQL cache embedded in `/hackathons` (20 newest; warns if all are open) |
| Lablab.ai | Connect API `starfieldlabs.ai ... ListOpenEvents` (lablab moved there) |
| Hack Club | JSON API `hackathons.hackclub.com/api/events/upcoming` |
| ETHGlobal | site blocks bots → their Luma calendar |
| Homingo | landing page via Playwright |

**Official company & community**

| Site | Method |
|---|---|
| AWS Builder Center | JSON API `api.builder.aws.com/sms/entities`, follows `nextToken` |
| Google Developer Groups | Bevy API `gdg.community.dev/api/event` (~710 live events worldwide, city + country) |
| Google for Developers events | official events page cards |
| Google for Startups programs | programs directory |
| Microsoft Reactor | JSON API `developer.microsoft.com/reactor/api/events`, all pages |
| Salesforce Trailblazer Groups | Bevy API (~268 events) |
| CNCF Community | Bevy API (KCDs, cloud-native meetups) |
| IBM | static `/events` page |
| AI for Good (ITU / UN) | events calendar page |
| HackCulture | programs page (no public event list) |

**Events & communities**

| Site | Method |
|---|---|
| Luma | internal API: each category around each city (Luma's feed is location-based) |
| Cerebral Valley | JSON API, sorted by date, read to the end of your date range |
| Meetup | iCal feeds of groups in `MEETUP_GROUPS` |
| Eventbrite | search pages with embedded data (`EVENTBRITE_SEARCHES`) |
| AllEvents.in | city hackathon pages (your picked cities, else `ALLEVENTS_CITIES`) |
| Eventopia | sitemap + event pages, cached on disk |
| dev.events | region pages with embedded conference data (`DEVEVENTS_PAGES`) |

**Competitions & contests**

| Site | Method |
|---|---|
| Kaggle | official API, **needs a free API key** (below) |
| Zindi | JSON API `api.zindi.africa/v1/competitions` (pages until every open one is seen) |
| AIcrowd | challenge cards (status + prize, no dates) |
| Superteam Earn | JSON API (featured open bounties only) |
| CodeChef | JSON API (running + upcoming contests) |
| Codeforces | official API `contest.list` |

**India government & programs**

| Site | Method |
|---|---|
| MyGov Innovate India | latest initiatives + each initiative page |

Not added: **HeroX** (its data sits behind AWS bot protection), the **AWS Events** page
(no event data in the page or its network calls; AWS is covered by AWS Builder, Luma
and Meetup), **Smart India Hackathon** (blocked our test server; try it from India).

### Kaggle API key

1. kaggle.com → your profile → Settings → API → **Create New Token** (downloads `kaggle.json`)
2. Put it at `C:\Users\<you>\.kaggle\kaggle.json`, or set `KAGGLE_USERNAME` and `KAGGLE_KEY`.

## Opportunity types

Every item has a type: hackathon, competition, contest (coding contests & quizzes),
bounty, workshop, conference, event (meetups), program (accelerators, scholarships).
Tick the types you want in section 2 of the UI. Anything whose title says
hackathon / ideathon / buildathon counts as a hackathon whatever the site calls it.

## Settings

`app/config.py`: Luma categories/cities/calendars, Meetup groups, cache time,
page limits, timeouts, log level and run saving. Each can also be set with an
environment variable of the same name.

## Adding a website

1. Create `app/processors/mysite.py` with a class extending `BaseProcessor`.
2. Implement `async def fetch(self, ctx)` returning a list of `Hackathon`
   (use `self.make(...)`, `self.from_generic(...)`, `self.fetch_detail_pages(...)`).
   Call `ctx.report_total(n)` with the site's own count, and `ctx.step(...)` for progress.
3. Register it in `app/processors/__init__.py`. It appears in the UI automatically.

## API

- `POST /api/search/start` → `{job_id}`, then poll `GET /api/jobs/{job_id}?log_after=N`
- `GET /api/jobs/{job_id}/log`: full log as text
- `POST /api/search`: runs and waits (for scripts)
- `GET /api/sites`, `GET /api/options`, `DELETE /api/cache`; interactive docs at `/docs`

## Tests

```bat
python -m pytest -q
```
