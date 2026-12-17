# Celcat Timetable Tracker

[![CI](https://github.com/ilhandemirel/celcat-timetable-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/ilhandemirel/celcat-timetable-tracker/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Runs on GitHub Actions](https://img.shields.io/badge/runs%20on-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)
![Hosting cost: $0](https://img.shields.io/badge/hosting%20cost-%240-2e9d6b)
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

**My university timetable changes without warning. This project watches it every day, keeps only the groups I actually attend, publishes a calendar feed my phone subscribes to, and e-mails me the moment a class is moved, cancelled or added.**

It runs entirely on GitHub's free tier, with no server and no database: a scheduled GitHub Actions job does the work, the Git repository stores the state, and GitHub Pages serves the calendar.

**[Live demo](https://ilhandemirel.github.io/celcat-timetable-tracker/)** · **[Demo calendar feed (.ics)](https://ilhandemirel.github.io/celcat-timetable-tracker/timetable.ics)** · **[Run the demo locally](#try-it-in-10-seconds)**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dashboard-dark.png">
  <img alt="Web view of the generated timetable: a status panel listing the latest changes above a week grid with colour-coded courses" src="assets/dashboard-light.png">
</picture>

---

## Contents

- [The problem](#the-problem)
- [What it does](#what-it-does)
- [Architecture](#architecture)
- [What happens in one run](#what-happens-in-one-run)
- [Engineering notes](#engineering-notes)
- [Results so far](#results-so-far)
- [Try it in 10 seconds](#try-it-in-10-seconds)
- [Use it for your own timetable](#use-it-for-your-own-timetable)
- [Configuration reference](#configuration-reference)
- [Project structure](#project-structure)
- [Tests](#tests)
- [Limitations and next steps](#limitations-and-next-steps)

## The problem

I'm spending a semester at Lodz University of Technology as an Erasmus student. My seven courses come from different faculties, and the university publishes all of them in **Celcat**, a timetabling system used by more than 200 universities and colleges.

Celcat works well for staff, but it was hard to use as a student:

- **It shows every group of every course.** One course page lists lab group 1, 2 and 3, three Erasmus groups and every lecture, often on top of each other. I needed exactly one of them per class type.
- **The timetable keeps changing.** Rooms move, single sessions get cancelled and extra ones get added during the semester. Celcat doesn't notify anyone. On one of the first days I went to a room where the class no longer was.
- **Missing classes is expensive.** Labs, projects and tutorials are mandatory. Too many unexcused absences can cost you the whole course.
- **My calendar lives on my phone.** There was no feed with just my groups that I could subscribe to, so the only way to check was to open the website and click through the weeks.

I wanted my phone's calendar to always show *my* classes, and to hear about any change before it caught me out.

## What it does

| | |
|---|---|
| **Filters** | From Celcat's full module data, keeps only the groups listed in a config file, plus the lectures of my cohort. |
| **Detects changes** | Compares with yesterday's timetable and reports changed times, rooms and groups, plus cancelled and new sessions. A weekly series that moves is reported once, not fifteen times. |
| **Publishes a calendar feed** | Writes an RFC 5545 `.ics` file to GitHub Pages. iPhone, Google Calendar and Outlook subscribe to the URL and update by themselves. |
| **Notifies** | On a change, sends an e-mail with a plain-English report and the new `.ics` and `.xlsx` attached. It also e-mails when a check fails, so silence always means "nothing changed". |
| **Checks the plan** | Flags overlapping classes, and back-to-back classes in different buildings with less than 15 minutes in between. |
| **Exports** | A spreadsheet (changes, weekly view, every session) and a static week-by-week web page. |

An example of the e-mail it sends (from the bundled demo):

```text
4 change(s) in your timetable:
- NEW: Internet of Things Laboratory (5CS - Erasmus 2) | Mon 9 Nov 18:15–19:45 | B18 · lab.M
- CHANGED: Wireless Communication Laboratory (5ETE - Erasmus 1) | Fri 13 Nov 08:15–09:45 | B9/i23 · 415  [room B9/i23 · 321A → B9/i23 · 415]
- CANCELLED: Production Management Methods Laboratory (3BSTen/fr - ERASMUS 1) | Mon 16 Nov 10:15–12:00 | IFE-103
- CHANGED: Machine Learning Project (5MMDA - group 1) | Mon 16:30–18:00, 10 dates: 16 Nov, 23 Nov, … | B14 · 2.11  [time 16:15–17:45 → 16:30–18:00]

Less than 15 minutes to change buildings:
- Mondays from 16 Nov (10 dates): Machine Learning ends 18:00 → Cloud Computing Systems starts 18:00 in B19 · 103
```

The last line shows why the checks matter: a 15-minute shift in one course left no time to reach the next class in another building.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.png">
  <img alt="Architecture: a daily GitHub Actions job fetches Celcat, filters, expands, compares and renders; it commits state to the Git repository, GitHub Pages serves the calendar to phones, and an e-mail goes out on change" src="assets/architecture-light.png">
</picture>

The pipeline is five small modules, each with one job:

| Step | Module | Input → output |
|---|---|---|
| 1. Fetch | [`celcat.py`](tracker/celcat.py), [`tls.py`](tracker/tls.py) | share token → raw Celcat JSON (all groups of the selected modules) |
| 2. Filter | [`normalize.py`](tracker/normalize.py) | raw JSON → the weekly events that concern me |
| 3. Expand | [`schedule.py`](tracker/schedule.py) | weekly events + week flags → dated `Session`s |
| 4. Compare | [`diff.py`](tracker/diff.py), [`checks.py`](tracker/checks.py) | yesterday's vs. today's sessions → changes, clashes, tight transfers |
| 5. Render | [`ics.py`](tracker/ics.py), [`excel.py`](tracker/excel.py), [`site.py`](tracker/site.py), [`report.py`](tracker/report.py) | sessions → `.ics`, `.xlsx`, `index.html`, e-mail text |

[`pipeline.py`](tracker/pipeline.py) runs the steps and decides whether anything should be published. [`notify.py`](tracker/notify.py) sends the e-mail. [`__main__.py`](tracker/__main__.py) is the command-line interface used by the workflow.

**Why GitHub and not a server?** The job runs once a day for well under a minute, so a server would sit idle almost all the time. Actions provides the scheduler and the compute, the repository provides durable storage with a full history, and Pages provides HTTPS hosting for the feed. It all costs nothing and there is nothing to patch. As a bonus, `git log state/snapshot.json` is an audit trail of every timetable change, with the exact date it appeared.

## What happens in one run

```mermaid
sequenceDiagram
    autonumber
    participant S as GitHub scheduler
    participant T as Tracker job
    participant C as Celcat
    participant G as Git repository
    participant P as GitHub Pages
    participant U as Phone and inbox
    S->>T: start (cron, once a day)
    T->>C: GET /cal/?r=share-token
    opt server sends an incomplete certificate chain
        T->>T: fetch the intermediate via AIA, build a CA bundle
    end
    T->>C: POST /cal/session
    T->>C: GET /cal/resources/ids (select modules)
    T->>C: GET /cal/events
    C-->>T: JSON with every group of every module
    T->>T: keep my groups, expand weeks, compare with state/snapshot.json
    alt timetable changed
        T->>G: commit snapshot + timetable.ics/.xlsx/index.html
        G->>P: Pages deploys the new files
        T->>U: e-mail: what changed, files attached
        U->>P: calendar app re-downloads timetable.ics
    else nothing changed
        T->>G: heartbeat only (state/last_check.txt)
    end
```

## Engineering notes

The interesting parts of the project were the ones that went wrong in practice.

### 1. Talking to an undocumented API without a browser

Celcat Calendar has no public API documentation. I opened the timetable in the browser's developer tools and replayed the requests the web app makes: load the share link to get a session cookie, `POST /cal/session`, select the modules through `/cal/resources/ids`, then fetch `/cal/events`. The response is one JSON document with every event of those modules, plus a lookup table for group, room and staff names. Four plain HTTP requests replace a headless browser, which makes the job fast, cheap and much less fragile.

Celcat stores a weekly class once, with an array of week flags (`weeks[i]` is true when the class happens in week *i*, counted from a fixed Monday). [`schedule.py`](tracker/schedule.py) turns that into one dated session per occurrence. Every later step works with concrete dates, which is what a calendar needs.

### 2. Repairing an incomplete TLS certificate chain without disabling verification

The first scheduled run failed with `CERTIFICATE_VERIFY_FAILED`, even though the site opens fine in every browser. The server sends only its own (leaf) certificate and leaves out the intermediate certificate that connects it to a trusted root. Browsers quietly repair this: they read the leaf's *Authority Information Access* (AIA) extension and download the missing intermediate from its "CA Issuers" URL. Python and OpenSSL don't.

The easy fix, `verify=False`, would accept any certificate, including an attacker's. [`tls.py`](tracker/tls.py) does what the browser does instead:

```mermaid
sequenceDiagram
    participant T as Tracker
    participant S as Celcat server
    participant I as CA's AIA URL
    T->>S: TLS handshake
    S-->>T: leaf certificate only (intermediate missing)
    Note over T: CERTIFICATE_VERIFY_FAILED:<br/>no path to a trusted root
    T->>T: read the leaf's AIA extension → "CA Issuers" URL
    T->>I: GET intermediate certificate (DER or PKCS#7)
    I-->>T: intermediate
    T->>T: CA bundle = certifi roots + intermediate
    T->>S: TLS handshake again, verify = bundle
    Note over T,S: leaf → intermediate → trusted root ✔ verification never turned off
```

The downloaded certificate is only useful if it chains to a root that was already trusted, so a tampered intermediate simply fails verification. [`test_tls.py`](tests/test_tls.py) checks exactly that. It builds a throwaway root, intermediate and leaf, then shows that the chain fails without the intermediate, passes with the one found through AIA, and still fails with an impostor intermediate.

### 3. Change detection that survives upstream ID churn

The obvious way to compare two timetables is by event id. On 6 November Celcat deleted a whole lecture series and re-created it under new ids, with the same times, room and groups. An id-based diff sees every remaining date as "cancelled" plus "new". My first version did report that as a change, which is exactly the kind of false alarm that teaches you to ignore alerts.

[`diff.py`](tracker/diff.py) now matches in two passes:

```mermaid
flowchart TD
    A["yesterday's sessions"] --> K
    B["today's sessions"] --> K
    K{"same Celcat id<br/>and date?"}
    K -- yes --> C{"time, room or<br/>group differ?"}
    C -- yes --> CH["CHANGED"]
    C -- no --> NO["no change"]
    K -- "no (left over)" --> P{"pair again by<br/>date + course + class type"}
    P -- "pair found, same content" --> ID["re-created by Celcat:<br/>ignored"]
    P -- "pair found, content differs" --> CH
    P -- "only yesterday" --> CA["CANCELLED"]
    P -- "only today" --> NW["NEW"]
    CH --> M["merge identical changes across dates:<br/>one line per weekly series"]
    CA --> M
    NW --> M
```

The merge step matters too. A lab that moves for the rest of the semester is one line with a list of dates, not ten separate alerts. Only sessions from today onwards are compared, because changes to the past are history, not news.

### 4. A calendar feed that phones update in place

[`ics.py`](tracker/ics.py) writes the feed by hand. The format is simple, but the details decide whether it works on every client:

- **Stable UIDs** (`<event id>-<date>@…`). When a room changes, the phone updates the existing entry instead of adding a duplicate.
- **Times in UTC**, converted with the IANA time zone database. Poland switches to winter time on 25 October in the middle of the semester. Writing UTC (`20261030T111500Z`) means no hand-maintained `VTIMEZONE` block, and the switch is handled in one tested place.
- **Escaping and line folding.** Commas, semicolons and backslashes are escaped. Lines are folded at 75 octets, never inside a multi-byte UTF-8 character, which matters for names like *Łódź*.
- **CRLF line endings** and `REFRESH-INTERVAL` / `X-PUBLISHED-TTL` hints asking clients to re-check hourly.

### 5. Publish only when something actually changed

Every feed contains a `DTSTAMP` (generation time), so two feeds built a day apart never match byte for byte. [`pipeline.py`](tracker/pipeline.py) compares feeds with the timestamps removed and publishes only when the *meaning* changed. That means no daily commit noise, no unnecessary Pages deployments, and no reason for phones to re-sync. The one file written on every run is `state/last_check.txt`, which is deliberate: GitHub pauses scheduled workflows in repositories with no activity for 60 days, and the daily heartbeat commit prevents that.

### 6. Failing safe

- **Too little data is treated as an error.** If Celcat returns fewer events than `min_events`, for example because of a half-loaded response during maintenance, the run stops before anything is written. Publishing it would wipe classes from everyone's calendar.
- **A failed check sends an e-mail** instead of only turning the workflow red. A missing "changed" e-mail then really means nothing changed.
- **Concurrent runs.** A run that waited in GitHub's queue once tried to push after a newer run had already pushed, and failed. The workflow now uses a concurrency group, and the push step rebases onto the remote and retries.

### 7. What I learned about running on GitHub's scheduler

Scheduled workflows are best-effort. Across the first 19 scheduled runs of my 19:52 job, none was skipped, but every one started **3 to 7 hours late**. For this use case that's acceptable: changes are typically announced days ahead, and even a late run finishes before the next morning's classes. If it ever mattered, an external scheduler calling the `workflow_dispatch` API would fix it. On the phone side, an iPhone set to fetch "Automatically" only refreshes subscribed calendars on Wi-Fi while charging. Setting a fixed interval makes updates arrive on time.

## Results so far

My own instance has been running daily since 26 October 2026:

- **4 November:** detected that a mandatory lab on 16 November had been cancelled, **12 days in advance**.
- **6 November:** detected an extra lab session added for 9 November, three days ahead. The same day Celcat re-created a lecture series under new ids, which led to the content-based matching described above.
- **Zero cost.** All of it runs inside GitHub's free tier.

The demo in this repository uses that real semester's timetable, with lecturer names anonymised. Its "after" data replays these events, plus two illustrative changes.

## Try it in 10 seconds

No configuration and no network needed. The demo runs the full pipeline twice on recorded data: once to create a baseline, then on a day with changes.

```bash
git clone https://github.com/ilhandemirel/celcat-timetable-tracker
cd celcat-timetable-tracker
pip install -r requirements.txt
python -m tracker demo            # writes out/demo/: report.txt, timetable.ics, timetable.xlsx, index.html
```

## Use it for your own timetable

1. **Fork this repository** (or use it as a template). Your fork's `docs/` folder will replace the demo site.
2. **Find your module ids and group names.** Open your Celcat share link with the browser's developer tools on the *Network* tab. The `events` request looks like `/cal/events?3434=1000&3536=1000…`, and the numbers before `=1000` are the module ids. Group names are shown when you click an event.
3. **Configure.** Copy [`config.example.toml`](config.example.toml) to `config.toml` and fill it in. For a dry run, use `python -m tracker run --config config.toml` and look in `out/`.
4. **Add secrets** (*Settings → Secrets and variables → Actions*):

   | Secret | Value |
   |---|---|
   | `SMTP_USER` | the sending address, e.g. a Gmail address |
   | `SMTP_PASSWORD` | for Gmail, an [app password](https://myaccount.google.com/apppasswords) (needs 2-step verification) |
   | `MAIL_TO` | where notifications go |
   | `CELCAT_SHARE_TOKEN` | *optional*: keeps the share token out of `config.toml` |

   Then add the **variable** `TRACKER_ENABLED` = `true`. The workflow stays off until you do, so forks don't start polling by accident. `SMTP_HOST` and `SMTP_PORT` variables are optional (default: Gmail, 465).
5. **Turn on Pages:** *Settings → Pages → Deploy from a branch → `main` / `docs`*.
6. **Test:** *Actions → Timetable tracker → Run workflow*, with "Send a test e-mail" ticked. To check that your phone really refreshes, fill in "test event" with a time like `2026-11-20 21:00`. A test entry appears in your calendar and disappears again on the next normal run.
7. **Subscribe** to `https://<you>.github.io/<repo>/timetable.ics`:
   - **iPhone:** Settings → Calendar → Accounts → Add Account → Other → *Add Subscribed Calendar*. Then under *Fetch New Data*, pick a fixed interval, because "Automatically" only refreshes on Wi-Fi while charging.
   - **Google Calendar:** Other calendars → *From URL*.
   - **Outlook:** Add calendar → *Subscribe from web*.

## Configuration reference

All settings are in `config.toml`. See [`config.example.toml`](config.example.toml) for a commented example.

| Key | Meaning |
|---|---|
| `calendar_name` | Name of the calendar in apps and on the web page |
| `timezone` | IANA time zone of the university, e.g. `Europe/Warsaw` |
| `min_events` | Safety net: below this many relevant events the run is treated as failed (default 15) |
| `transfer_warning_minutes` | Warn about building changes shorter than this (default 15) |
| `celcat.base_url`, `celcat.share_token` | From your Celcat share link `…/cal/?r=<token>` |
| `semester.week_zero_monday` | Monday of Celcat's week 0 |
| `semester.start` | Sessions before this date are ignored |
| `[[skip]]` | `event_id`, `date`, `reason`: leave one occurrence out on purpose |
| `[courses.<KEY>]` | `module_id`, `name`, `cohort_prefix` (which lectures are yours), `groups` (class type → your groups), `color` |

## Project structure

```text
├── tracker/
│   ├── celcat.py        Celcat client: the four requests, retries with backoff
│   ├── tls.py           completes incomplete certificate chains via AIA
│   ├── normalize.py     raw Celcat JSON → my weekly events
│   ├── schedule.py      week flags → dated Session objects, room/note clean-up
│   ├── diff.py          two-pass change detection, merging across dates
│   ├── checks.py        clashes and tight building changes
│   ├── report.py        plain-text report (e-mail body)
│   ├── ics.py           RFC 5545 writer: UIDs, UTC times, escaping, folding
│   ├── excel.py         spreadsheet export
│   ├── site.py          static week view (templates/page.html)
│   ├── notify.py        SMTP e-mail with attachments
│   ├── pipeline.py      one complete check + publish decision
│   └── __main__.py      CLI: run · notify · demo
├── tests/               39 tests, no network needed
├── examples/demo/       recorded semester data (lecturers anonymised) + config
├── docs/                what GitHub Pages serves (the demo site in this repo)
├── .github/workflows/
│   ├── tracker.yml      daily scheduled check, commit, e-mail
│   └── ci.yml           tests + end-to-end demo on Python 3.11–3.13
└── config.example.toml
```

## Tests

```bash
pip install -r requirements.txt pytest
pytest -q
```

39 tests, all offline:

- **Filtering:** my lab group vs. others, lectures of my cohort only, unknown modules.
- **Expansion:** week flags to dates, semester start, skip rules, suspended events.
- **Change detection:** time, room and group changes, cancellations, new sessions, re-created events with unchanged content, merging across dates, ignoring the past.
- **Checks:** clashes, parallel groups that are alternatives rather than clashes, tight transfers.
- **iCalendar:** escaping, 75-octet folding with multi-byte characters, the daylight-saving switch, stable UIDs, CRLF.
- **TLS:** a generated root, intermediate and leaf chain, verified with and without the AIA-fetched intermediate, plus an impostor.
- **Pipeline:** first run, a quiet day publishes nothing, a day with changes, the refresh-test event, and the too-little-data guard.

CI runs the suite and the end-to-end demo on Python 3.11, 3.12 and 3.13.

## Limitations and next steps

- **Group choice is manual.** At the start of the semester I picked a clash-free set of groups by hand, preferring Erasmus groups. That took longer than anything else, so the natural next feature is a page that lists every group and proposes a clash-free combination.
- **One person per deployment.** Serving many students would need a small backend: per-user feeds, sign-up, and one shared Celcat fetch for everyone.
- **Undocumented API.** If Celcat changes its web app, `celcat.py` will need updating, and the failure e-mail makes that visible the same day. Some universities enable Celcat's own iCal feed. Where it exists, it's worth comparing first, although it doesn't filter groups or report changes.
- **Be considerate.** The tracker makes the same requests as one person opening the timetable, once a day. Keep it that way, and check your university's terms of use.

## License

[MIT](LICENSE) © 2026 İlhan Demirel
