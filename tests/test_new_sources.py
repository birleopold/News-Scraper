"""robots.txt wildcards, Uganda Tenders Hub, UgaShare, job feeds and on-demand job pages."""
from datetime import datetime, timedelta

from ugwatch import collectors, service
from ugwatch.db import EAT, connect
from ugwatch.robots import Robots
from helpers import insert

TODAY = datetime.now(EAT).date()


class Pages:
    """Fake client: exact URL -> HTML/XML text; anything else is a 404-like error."""
    def __init__(self, pages): self.pages, self.urls, self.min_delay = pages, [], 0
    def get(self, url):
        self.urls.append(url)
        if url not in self.pages: raise ValueError('not found')
        body = self.pages[url]
        class R: content = body.encode(); text = body
        R.url = url
        return R()


def test_robots_wildcards_longest_rule_and_own_group():
    rules = Robots('User-agent: *\nAllow: *\nDisallow: /*page=*\nDisallow: /api/\n\nAllow: *page=2$\nAllow: *page=10$\n'
                   'User-agent: GPTBot\nDisallow: /\n', 'UgandaBusinessWatch/1.0 (x)')
    site = 'https://jobs.example'
    assert rules.can_fetch(site + '/jobs') and rules.can_fetch(site + '/jobs?page=2') and rules.can_fetch(site + '/jobs?page=10')
    assert not rules.can_fetch(site + '/jobs?page=11') and not rules.can_fetch(site + '/api/jobs')
    named = Robots('User-agent: *\nDisallow:\nUser-agent: UgandaBusinessWatch\nDisallow: /private\nCrawl-delay: 4', 'UgandaBusinessWatch/1.0')
    assert not named.can_fetch(site + '/private/x') and named.can_fetch(site + '/') and named.delay == 4
    assert Robots('', 'x').can_fetch(site + '/anything')


HUB = 'https://ugandatendershub.com'


def test_tenders_hub_front_page_and_disposals_from_the_sitemap():
    pages = Pages({
        HUB + '/': '<ul><li><a href="/tenders/803-startup-kits">Supply and delivery of Startup Kits</a> · UNDP Uganda · closes Thu, 31 Dec 2026</li></ul>',
        HUB + '/sitemap.xml': ''.join(f'<loc>{HUB}/tenders/{t}</loc>' for t in (
            '803-startup-kits', '713-sale-disposal-of-four-acres-of-land', '500-road-works', '483-solid-waste-collection-and-disposal')),
        HUB + '/tenders/713-sale-disposal-of-four-acres-of-land':
            '<title>Sale (disposal) of four acres of land</title><h1>Sale (disposal) of four acres of land</h1><p>Law Development Centre</p>'
            '<p>Category: Disposal / auction · Kampala</p><p>Closes Mon, 11 Jan 2027</p>'})
    items, message = collectors.collect_tenders_hub(pages, {'kind': 'tenders_hub'})
    tender, land = items
    assert (tender['category'], tender['organization'], tender['deadline']) == ('Tender', 'UNDP Uganda', '2026-12-31')
    assert (land['category'], land['organization'], land['deadline']) == ('Auction', 'Law Development Centre', '2027-01-11')
    assert land['deadline_origin'] == 'extracted' and '1 more disposals' in message      # second-hand date: to confirm
    assert not any('500-' in u or '483-' in u for u in pages.urls)                       # only disposal pages are opened


def test_closed_sales_and_hiring_an_auctioneer():
    from ugwatch.classify import is_asset_disposal
    item = collectors.hub_item(HUB + '/tenders/494-x', 'Public auction of boarded-off vehicles', 'Pearl Bank', 'Closed Fri, 18 Dec 2026', disposal=True)
    assert (item['category'], item['deadline']) == ('Auction', '2026-12-18')
    assert not is_asset_disposal('Auctioneer services for disposal of UWA items, three-year framework')
    assert not is_asset_disposal('Prequalification of providers: Services (printing, vehicle hire, auctioneers, catering)')
    assert not is_asset_disposal('Shilling holds above 4,300 level even after auction inflows')
    assert is_asset_disposal('Pay-Go Auctioneers: sale of land by public auction')


def test_same_job_on_several_boards_is_shown_once(app, client):
    from ugwatch.db import upsert_notice
    with connect(app.config['DATABASE']) as db:
        for source, url, title, org in ((1, 'a', 'IT Officer at Unifi Africa', 'Unifi Africa'), (2, 'b', 'IT Officer Jobs – Unifi Africa', 'Unifi Africa Ltd'),
                                        (3, 'c', 'HR Officer job at Unifi Africa', 'Unifi Africa'), (4, 'd', 'IT Officer', '')):
            upsert_notice(db, source, dict(url=f'https://j.example/{url}', title=title, organization=org, category='Job', deadline_origin='listing'))
    items = client.get('/api/notices?view=jobs').json['items']
    assert sorted(i['url'][-1] for i in items) == ['a', 'c', 'd'] or sorted(i['url'][-1] for i in items) == ['b', 'c', 'd']
    assert sum(len(i.get('also_at') or []) for i in items) == 1 and client.get('/api/overview').json['stats']['jobs_open'] == 3


def test_ugashare_splits_tenders_and_jobs_and_drops_old_rows():
    row = lambda day, title, n: f'<tr><td>{day:%Y-%b-%d}</td><td><a class="job_list_title" href="https://ugashare.com/job/x/{n}">{title}</a></td></tr>'
    html = '<table>' + row(TODAY, 'Disposal of used motor vehicles tender at Uganda Railways ( URC )', 3) + \
        row(TODAY, 'IT Officer job at Unifi Africa', 2) + row(TODAY - timedelta(days=200), 'Old Clerk job at Somewhere', 1) + '</table>'
    items, _ = collectors.collect_ugashare(Pages({'https://ugashare.com/': html}), {'url': 'https://ugashare.com/'})
    assert [(i['category'], i['title'], i['organization']) for i in items] == [
        ('Auction', 'Disposal of used motor vehicles', 'Uganda Railways (URC)'), ('Job', 'IT Officer at Unifi Africa', 'Unifi Africa')]
    assert items[0]['published_at'] == TODAY.isoformat()


def test_job_feed_titles_employers_and_feeds_without_pages():
    feed = ('<rss version="2.0"><channel><item><title>HR Officer job at MSH - December, 2026</title><link>https://g.example/1</link></item>'
            '<item><title>Driver Jobs - Red Cross</title><link>https://g.example/2</link>'
            '<description>Job Title: Driver Organisation: Red Cross Uganda Duty Station: Gulu</description></item></channel></rss>')
    pages = Pages({'https://g.example/rss': feed, 'https://g.example/rss?paged=2': feed})
    items, _ = collectors.collect_jobs_feed(pages, {'name': 'G', 'url': 'https://g.example/rss'})
    assert [(i['title'], i['organization']) for i in items] == [('HR Officer job at MSH', 'MSH'), ('Driver Jobs - Red Cross', 'Red Cross Uganda')]
    assert len(pages.urls) == 2                                                            # page 2 repeated page 1: stop


def test_large_board_reads_several_pages_and_keeps_what_it_got():
    base = 'https://www.brightermonday.co.ug/jobs'
    card = lambda slug, title: (f'<div><a href="/listings/{slug}">{title}</a><p>A ACME LTD Posted 4 days ago Sales and marketing work for '
                                'a growing company in Kampala</p></div>')
    pages = Pages({base: card('sales-manager-abc123', 'Sales Manager'), base + '?page=2': card('store-keeper-def456', 'Store Keeper')})
    items, message = collectors.collect_job_pages(pages, {'name': 'BM', 'url': base})
    assert [i['title'] for i in items] == ['Sales Manager', 'Store Keeper'] and '2 pages' in message   # page 3 failed: earlier pages kept
    assert items[0]['published_at'] == (TODAY - timedelta(days=4)).isoformat() and items[0]['organization'] == 'ACME LTD'
    assert pages.min_delay >= 1


def test_on_demand_sources_are_read_only_when_you_ask(app, client, monkeypatch):
    path, seen = app.config['DATABASE'], []
    monkeypatch.setattr(service, 'collect', lambda s: (seen.append(s['kind']), ([], 'ok'))[1])
    service.start_run(path, background=False)
    assert seen and 'on_demand_jobs' not in seen
    seen.clear()
    service.start_run(path, background=False, scope='everything')
    assert 'on_demand_jobs' in seen
    with connect(path) as db:
        assert not db.execute("SELECT message FROM runs ORDER BY id DESC").fetchone()[0].startswith('Hourly')
    asked = []
    monkeypatch.setattr('ugwatch.app.start_run', lambda p, **kw: (asked.append(kw), (1, True))[1])
    client.post('/api/fetch', json={}, headers={'X-CSRF-Token': client.csrf})
    assert asked == [{'scope': 'everything'}]


def test_unconfirmed_future_closing_date_keeps_a_backlog_notice_current(app, client):
    ahead, past = (TODAY + timedelta(days=9)).isoformat(), (TODAY - timedelta(days=9)).isoformat()
    for key, day in (('open', ahead), ('shut', past)):
        insert(app, url=f'https://h.example/{key}', title='Disposal of generators', category='Auction', deadline=day,
               deadline_origin='extracted', baseline=True)
    items = client.get('/api/notices?view=disposals&status=current').json['items']
    assert [(i['url'][-4:], i['status']) for i in items] == [('open', 'Needs review')]
