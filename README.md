# Uganda Business Watch

A personal Python news desk for Ugandan tenders, public bids, auctions, grants,
public notices and business stories. Flask serves the responsive dashboard;
SQLite keeps records on this computer. No account, paid API key or AI service is
needed.

**Top priority: disposal of public assets and any other asset sale** (auctions,
used vehicles, scrap, equipment, property, livestock). They have their own
**Disposals & auctions** page and panel, and every new one raises a desktop alert.

**Goals:** find Ugandan opportunities in time to act on them, show what can still
be acted on first, never claim a notice is open without an official or reviewed
date, warn loudly when a source breaks, and keep your data private and backed up.
See [ROADMAP.md](ROADMAP.md) for how each goal is measured, what is done, what is
next and the known gaps.

## Install with the Windows setup file (easiest)

Run **`UgandaBusinessWatch-Setup-<version>.exe`**. No Python and no administrator rights
are needed. It installs for the current Windows user, adds a Start-menu shortcut, and
(ticked by default) starts the app quietly whenever you sign in. Opening the shortcut
shows the dashboard in your browser at http://127.0.0.1:5050; if the app is already
running in the background it just opens the browser.

- **Where to get it:** GitHub → *Actions* → *windows installer* → *Run workflow*, then
  download the artifact; or push a version tag (e.g. `v1.2.0`) and it is attached to a
  GitHub Release. To build it on your own PC (needs Inno Setup 6):
  `powershell -ExecutionPolicy Bypass -File installer\build.ps1`
- **Your data** lives in `%LOCALAPPDATA%\UgandaBusinessWatch\data` (a Start-menu shortcut
  opens it). **To bring existing data** from a project-folder copy, quit both copies and
  copy the old `data` folder's contents into that folder.
- **Upgrading:** run the newer setup file; it closes the running app, replaces it and
  keeps your data. **Uninstalling** (Windows Settings → Apps) removes the program and the
  sign-in entry but keeps your data folder.
- **Windows SmartScreen** may warn the first time ("Windows protected your PC") because
  the installer is not code-signed: choose *More info → Run anyway*. Signing needs a paid
  certificate.
- Use **either** the installed app **or** the project-folder copy with
  `install-autostart.ps1`, not both: they keep separate data. Remove the folder copy's
  sign-in task with `uninstall-autostart.ps1` if you switch.

## Start on Windows (from the project folder)

Open PowerShell in this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run.py
```

Open **http://127.0.0.1:5050**. On later runs, only the last command is needed.
Alternatively run `start.ps1` or double-click `Start Business Watch.cmd`.
Python 3.11 or later is recommended; development was verified on Python 3.14.
Do not run multiple web server processes against this workspace.

## Your day in one page

The app opens on **Today**: open disposals first (closing soon, then things like those you
chose, then new), dates this week for anything you saved or track, a few picks for you,
and tenders closing this week. Each item says why it is there. **Dismiss** removes it from
the brief only. One Windows notification each morning (after 7 am) carries the headline;
turn it off in Watchlist & settings.

- **👍 / 👎** on any notice or job teaches the app what you like: kinds of asset, places,
  organisations and distinctive title words. Saving or tracking counts as a like. This
  changes the order, the picks and the **Best for you** sort; it never hides anything from the
  full lists. See or clear what it learned in Watchlist & settings.
- **Can I bid?** in a disposal's details answers seven questions: closing date, viewing,
  deposit, document fee, papers needed, payment and contact. Every answer says where it came
  from: the advert, you, or an earlier advert by the same seller. Gaps say *Ask the seller*,
  and **Copy questions for the seller** writes the message. The app never contacts anyone.
- **Sale prices** keeps what things really sold for. You add them (`14.5m` and `800k` work);
  winning amounts in your tracker count too. Disposals show prices of similar things, with a
  middle price once there are three. Winning amounts printed in award notices are offered for you
  to check and add. The brief asks what followed sales went for after they close.

- **＋ Add an advert** takes photos (up to 4), a PDF or pasted text: a noticeboard, a newspaper, a
  WhatsApp picture (copy it, then Ctrl+V). It is read by Windows on this computer and sent nowhere.
  You check the title, seller, date and text before saving. All-number dates such as 05/01/2027
  are left for you to enter, because the day and month can be confused. If it matches a listed disposal you can
  add it to that one, which fills in *Can I bid?*. Pictures are kept in `data/adverts` without the
  phone's location data, and are included in the daily backup.
- **Who won similar tenders** (in a tender's details) shows past winners and amounts from the
  regulator's open data: about 25,000 awards over three years, refreshed monthly. Data: PPDA via the
  [Open Contracting Data Registry](https://data.open-contracting.org/en/publication/130), ODC-By.

## Use your desk

1. Click **Fetch latest**. Fetching happens in the background; progress and source
   failures appear in the dashboard.
2. Filter by category, publisher/source, status or publication dates. Search titles,
   excerpts, organisations and procurement references. Unknown publication dates
   appear after dated records in the default sort and are excluded from date-range
   searches.
   The feed opens on **Current: open & recent**: notices with an upcoming official
   or reviewed deadline, plus undated notices and news first published in the last
   45 days. Expired notices, older undated items and **Results & awards** (best
   evaluated bidder notices, bid-opening records, pre-bid minutes) are hidden; the
   feed says how many and offers **Show all**. Saved opportunities always show all.
3. **Upcoming / due today** includes only official eGP/PPDA deadlines or dates you have
   manually reviewed. A future date does not prove that a procurement remains
   active: check amendments, cancellations, conditions and closing time at source.
4. Open a notice, follow its original link, save it, mark it read, and add notes.
   Save notes independently or enter a reviewed deadline. **Use source deadline**
   removes your override. Refreshes preserve your notes and saved/read flags.
5. Add phrases in **Watchlist & settings** to highlight relevant records. Disposal
   alerts can be limited to asset types and places (disposals whose assets or place
   could not be read are still alerted). **Reminders** arrive the day before and on
   the day of viewing, auction and closing dates for disposals you track or save,
   and once a week if Daily Monitor has not been imported for 7 days.
   Records over two years old (not saved, tracked or current) are **archived**: out
   of the lists, still found by search, and one click away ("Show archive").
   **Desktop alerts** (same page) show one Windows notification after each fetch
   that finds something new: new disposals & auctions plus keyword matches
   (default), keyword matches only, or any new open opportunity. Clicking it opens
   the dashboard.
   Use **Send test alert** to check Windows shows them (Focus/Do not disturb can
   hide them). Records already in the database are never re-alerted. Alerts need the
   app or a scheduled `run.py --fetch` to be running; email/SMS are not available.
6. Export the current filtered view to CSV, including dates, evidence and links.
7. Open **Disposals & auctions** (second in the sidebar) for every asset sale the
   app has found, newest first: eGP disposal notices, newspaper auctions, and
   disposal notices from public bodies. Whatever a source calls a notice (tender,
   bidding document, BEB, public notice), an asset sale is filed here. Detection
   covers disposals, auctions, sale of used/obsolete/scrap/boarded-off items,
   decommissioned assets, board-of-survey and mortgage/bailiff sales, and bids "for
   the purchase of" items; garbage/waste disposal services and Treasury bill/bond
   auctions are excluded. The default alert mode is **New disposals & auctions,
   plus keyword matches**.
   - **Advert PDFs are read** (up to 15 per fetch, first 5 pages): what is sold
     (vehicles, land & buildings, equipment & ICT, furniture, scrap, livestock &
     produce), places, lots, viewing and auction dates, bid security, and a clearly
     labelled closing date (kept as *extracted*, to confirm). Letterhead addresses and
     procurement-law wording ("Procurement and Disposal of Public Assets Act") are
     ignored. Vaguely titled newspaper notices ("PUBLIC NOTICE") are read too, so
     disposals hidden behind them are found. Scanned adverts are marked as such.
   - **Filter** disposals by asset type and place; cards show the facts.
   - **Earlier adverts for similar things** in each disposal's details: earlier sales of the
     same kind of asset (same seller first), with amounts printed in their adverts.
     These are a guide, not confirmed sale prices.
   - **Duplicates**: the same advert on several sources is shown once, with "Also
     listed at" links. Vague titles are never merged.
   - **Scanned adverts** (pictures in a PDF) are read with Windows' built-in text
     recognition; facts read this way are marked, as OCR can misread.
   - **Your tracker**: in a notice's details set a stage (Interested, Viewed, Bid
     submitted, Won, Lost), your bid and the winning amount. Filter **My tracked
     disposals**; your own bids lead the past-results list.
   - **Calendar**: download a notice's viewing, auction and closing dates (.ics), or
     one calendar of everything you track or saved (Watchlist & settings).
   - **Hourly**: eGP's official disposal list is checked every hour between full
     fetches, and advert PDFs are read within a 2-minute budget per run.
8. Open **Jobs & vacancies** for job posts, kept separate from tenders. Search titles,
   employers and descriptions; add **job keywords** (skills, job titles, places) and
   sort by **Best keyword match**, **Newest** or **Closing soonest**; tick **Only jobs
   matching my keywords** to narrow the list. A job is *Open* until the closing date
   stated in the advert; undated posts count as open for 45 days after posting, or
   while still listed on the job board. Jobs never trigger tender alerts.
7. Add public RSS/Atom feeds, HTML listings or text PDFs in **Sources & coverage**.
   A successful HTTP response alone is not considered successful HTML ingestion.

## Sources and coverage

The registry includes 49 sources:

- Uganda eGP public procurement and disposal tables, with page-by-page reading of
  up to 1,000 current records per table and explicit submission dates. Slow
  responses are retried once before the source is marked as needing attention.
- PPDA Government Procurement Portal: all bid invitations for the current financial
  year (July–June) with official submission deadlines, read from the portal's public
  data feed. Still-open notices (up to 80 per run) also get the procurement reference,
  method, bid security, bid document price and bid-opening time and place.
- Bank of Uganda procurement: bidding documents, addenda, pre-bid minutes, bid
  opening records, best-evaluated-bidder notices and disposals from last year onward
  (links go to the PDFs).
- New Vision tenders and notices from the newspaper's opportunities section (latest
  50 of each); generic headings such as "Bid notice" are labelled with the advertiser.
- Uganda Tenders Hub: the 60 newest tenders plus recent disposals and auctions, with
  closing dates (second-hand, so marked "Needs review": confirm with the seller).
- UgaShare: tenders and jobs posted in the last 45 days.
- Jobs: Jobweb Uganda, The Ugandan Jobline and GeezJobs Uganda (RSS), Great Uganda
  Jobs, the UN in Uganda and NSSF careers, plus Daily Monitor jobs (import-only). The
  same role at the same employer on several boards is shown once.
- BrighterMonday (first 10 pages, about 160 jobs) is **on demand**: read when you click
  **Fetch latest**, never by background fetches. Its terms of use, and Great Uganda
  Jobs', do not permit automated collection without approval; keep use personal and
  occasional, or pause them in Sources & coverage.
- Daily Monitor tenders and supplements (import-only, see below) and Bing News
  discovery for Monitor stories.
- New Vision business headlines and discovery.
- The Independent RSS, KCCA procurement, NWSC notices and URA.
- World Bank-financed procurement in Uganda (public procurement API; contract
  awards are listed under Results & awards).
- Ministry of Finance, NSSF, UBOS, UCC, Uganda Development Bank, ERA and UEGCL
  procurement pages.
- UNOC, IRA, Works & Transport, Education & Sports, Local Government, Lands &
  Housing, Kyambogo University, Civil Aviation Authority and Electoral Commission
  procurement pages. See ROADMAP.md for sources checked but not added, and why.

### Import-only sources (Daily Monitor)

Daily Monitor protects its site with a Cloudflare bot check, so the app never
fetches it and does not try to get past the check. To add its adverts:

1. In **Sources & coverage**, click **Open page to save** on the Daily Monitor card.
2. When the page has loaded in your browser, press **Ctrl+S** and save it
   ("Webpage, HTML only" is enough).
3. Click **Import saved page** on the same card and choose the saved file.

Only titled adverts are imported; celebration and condolence adverts are skipped.
A file saved from a different website is refused. Re-importing the same page adds
nothing twice, and new matches can trigger a desktop alert.

### New sources and their backlog

Undated notices found on a source's **first** fetch are treated as its backlog:
kept and searchable under *All statuses*, but not shown as current or alerted.
Notices that appear later count as new. For WordPress sites the upload month in a
document's address (`/uploads/2020/07/...`) is used as its approximate date.
- Additional Bing News discovery for Ugandan auctions, bids, grants and business.

Source links were checked on 22 November 2026. Useful primary starting points:
[eGP](https://egpuganda.go.ug/bid-notices),
[Daily Monitor tenders](https://www.monitor.co.ug/uganda/jobs/tenders),
[New Vision business](https://www.newvision.co.ug/category/business?id=3),
[KCCA](https://www.kcca.go.ug/tenders),
[NWSC](https://www.nwsc.co.ug/notices-2/).

Coverage is **not exhaustive**. Sources can change or be unavailable. A full run
on 22 November 2026 held 781 records, including 387 PPDA bid invitations, 184 Bank
of Uganda documents and 100 New Vision opportunities. Daily Monitor refuses
automated requests (HTTP 403) and URA closes the connection; the app reports this
in plain language and does not work around blocks, so open those two manually.
The New Vision tenders section had not been updated since July 2026, while its
notices section was current. eGP's disposal table and New Vision discovery returned
no records; that is distinguished from an error.

RSS/discovery returns only the publisher/search provider's available result window.
HTML sources inspect one listing page, up to 100 relevant links; they do not crawl
entire archives or every linked document. Text PDFs can be registered as sources
(up to 30 pages and 6 MB); scanned images require manual review. OCR, authenticated
e-papers, full-text article archiving and private/premium feeds are not implemented.
The app respects robots.txt and does not bypass login pages, paywalls or blocks.
Bing RSS is an optional personal news-reader discovery source: its published usage
terms restrict it to personal non-commercial aggregation. Pause discovery sources
and obtain appropriate licensed feeds before commercial redistribution.

## Date and record semantics

- **Published** is the timestamp supplied by a feed or the official eGP record's
  `created_at`. For eGP this may reflect record creation, not newspaper publication.
- **First discovered / last seen** are the times this app observed the record.
- **Deadline** is an official structured date, an unconfirmed explicitly labelled
  date extracted from a text PDF, or a user-reviewed override.
- All application times use `Africa/Kampala` (EAT). Date-only deadlines are marked
  **Due today** throughout that calendar day; exact closing hours are not inferred.
- Ambiguous numeric dates, dates without years, and multiple competing PDF dates
  are not guessed. Extracted PDF dates require review before counting as upcoming.
- Records deduplicate by canonical URL, removing common tracking parameters. The
  same story on different URLs may still appear twice. Source sightings are stored
  separately; higher-quality metadata takes precedence over discovery snippets.
- Records are retained when a source fails or removes a notice. An old notice's
  presence is not proof it is still open. No automatic bidding or payments occur.

## Automatic fetching

By default the application checks enabled sources every three hours while the
Python process is running. The browser can be closed. Change the interval (minimum
30 minutes) or turn auto-fetch off in Settings. On first launch with no prior run,
the scheduler starts a fetch within approximately 30 seconds.

For fetching without the dashboard:

```powershell
.\.venv\Scripts\python run.py --fetch
```

### Start automatically at sign-in

```powershell
.\install-autostart.ps1 -StartNow
```

This creates a per-user Task Scheduler task, **Uganda Business Watch**, that runs
the app without a window (`pythonw.exe run.py --log-file`) whenever you sign in.
No administrator rights are needed. The task has no time limit, never starts a
second copy, keeps running on battery and retries if the app exits unexpectedly.
`-StartNow` also starts it immediately. Remove it with:

```powershell
.\uninstall-autostart.ps1
```

Without a window, the log is written to `data\app.log` (rotated at 1 MB, 3 kept).
Only one copy can run: it holds a lock file (`datapp.lock`) and binds its port
exclusively, so starting it again (by command, the `.cmd` file or the task) just
reports the address and exits, even when two starts happen seconds apart. To
stop the windowless copy, end `pythonw.exe` in Task Manager.

Keep the computer awake and connected for scheduled fetching. A crashed fetch remains locked for up
to two hours; the next attempt marks it interrupted and starts a fresh run. Fetch
runs and per-source errors are visible in Sources. Retry transient failures with
Fetch latest; the app never deletes earlier records because a fetch failed.

## Data, backup and local security

Database: `data/uganda_watch.sqlite3`. The `data/` folder is ignored by Git. Use:

```powershell
.\.venv\Scripts\python backup.py
```

or **Watchlist & settings › Back up now**. A backup is a timestamped file under
`data/backups/`, with the adverts you added in `data/backups/adverts`. It is made with
SQLite's online backup API and checked before it is kept.

- **Automatic:** once a day while the app runs, whether or not automatic fetching is on. There
  is no fixed hour, so a computer that was off catches up within a minute of starting. The
  latest 14 are kept; ones you make yourself are never deleted. If the database fails its
  check, no earlier backup is removed and a message appears at the top of the page.
- **Second folder:** choose a USB drive, another disk or OneDrive in settings. Each computer
  uses its own subfolder. If the drive is missing, local backups continue and the copy is made
  within five minutes of its return. You are warned if the folder is on the same physical disk.
- **New computer:** install the app, open settings, type the folder that holds your backups
  under **Bring my data back**, choose one and confirm. An old `data` folder works too.
- **Damaged database:** at start-up the app sets the damaged file aside in `data/damaged_…`,
  brings back the newest good backup and tells you so.
- **New version:** a copy is made before a new version changes the database. The app asks
  GitHub once a week whether a newer version exists and shows a link; it installs nothing itself.

A backup can be up to a day old, so the last hours of work can be lost if the disk fails.
Pictures of an advert you delete stay in the backup folders. Backups are not encrypted.

The web server binds only to `127.0.0.1`; mutations require a session CSRF token.
Source URLs reject private network addresses; content is escaped and downloads
are size/time bounded. This is a personal local app, not a hardened public service.
Do not expose it to the internet without authentication, deployment hardening,
network-level outbound restrictions and a production WSGI server. DNS prechecks
are not a complete DNS-rebinding defense in a hostile network environment.

## Development and checks

```powershell
.\.venv\Scripts\python -m pytest -q
```

Tests use temporary databases and fixture responses, never the personal database.
The checks cover deadline classification, reviewed-date overrides, duplicate
precedence, annotation retention, source failures, concurrent-run locking, feed
normalisation, eGP pagination, search/watchlists, CSRF, private URLs and CSV formula
escaping. Network availability remains an independent live integration check.

Main code: `ugwatch/collectors.py` (source adapters), `classify.py` (categories,
disposal detection, asset types and places), `enrich.py` (advert PDFs and re-checking
categories), `duplicates.py` (same advert on several sources), `db.py` (SQLite), `service.py`
(fetch orchestration, source health and scheduler), `status.py` (open/closed/result
rules), `alerts.py` (desktop notifications), `backup.py` (backups), `app.py` (HTTP
API), `templates/` and `static/` (dashboard). Extend `SOURCES` in
`ugwatch/sources.py` to add bundled sources. GitHub Actions runs the tests on
Windows and Linux for every push (`.github/workflows/tests.yml`).

Network hiccups (dropped connections, timeouts, failed address lookups and
"try again later" answers such as HTTP 503) are retried twice within a fetch. A
source that worked before and still has a network problem is shown as
**Temporarily unavailable** and retried on the next fetch; it is only flagged
after failing 3 fetches in a row. A source is marked **Needs attention** when it
is blocked, never worked, keeps failing, returns nothing after previously
returning records, or returns under a fifth of its last good count (when that was
10 or more). The Sources menu shows a badge with the number needing attention.

A site that has not answered 20 fetches in a row is marked **Not reachable**: it is then tried
once a day, or when you click Fetch latest, and returns to normal by itself. eGP is always
tried. Searches and pages that list only one or two things may be **Empty** without a warning.
