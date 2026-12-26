import pytest
from datetime import datetime,timedelta
from ugwatch.db import connect,upsert_notice,EAT
from ugwatch.collectors import extract_deadline,canonical,category,public_url,collect_feed,collect_egp
from ugwatch import service
from helpers import insert,JsonClient,start_fake_run,insert_job,MONITOR_PAGE


def test_fetch_failure_preserves_records_and_logs(app,monkeypatch):
    insert(app)
    with connect(app.config['DATABASE']) as db: db.execute('UPDATE sources SET enabled=0 WHERE id!=1')
    def broken(source):raise ValueError('Blocked source')
    monkeypatch.setattr(service,'collect',broken)
    service.start_run(app.config['DATABASE'],background=False)
    with connect(app.config['DATABASE']) as db:
        assert db.execute('SELECT count(*) FROM notices').fetchone()[0]==1
        assert db.execute('SELECT state FROM runs').fetchone()[0]=='partial'
        assert db.execute('SELECT status FROM sources WHERE id=1').fetchone()[0]=='Needs attention'


def test_overlapping_fetch_is_not_started(app):
    from ugwatch.db import now
    with connect(app.config['DATABASE']) as db:db.execute("INSERT INTO runs(started_at,state) VALUES (?,'running')",(now(),))
    _,started=service.start_run(app.config['DATABASE'])
    assert not started


def test_source_health_flags_silent_breakage():
    from ugwatch.service import health
    assert health(5,0,None,'ok')==('OK','ok')
    assert health(0,0,None,'none')==('Empty','none')                         # never had results: just empty
    status,message=health(0,40,'2026-11-20T10:00:00+03:00','0 links.')
    assert status=='Needs attention' and 'found 40 records before (last good result 2026-11-20)' in message
    assert health(3,50,None,'x')[0]=='Needs attention'                       # sharp drop
    assert health(8,9,None,'x')[0]=='OK'                                      # small sources may vary


def test_quiet_source_counts_as_needing_attention(app,monkeypatch):
    path=app.config['DATABASE']
    with connect(path) as db:
        db.execute('UPDATE sources SET enabled=0 WHERE id!=1')
        db.execute('UPDATE sources SET last_good_count=12 WHERE id=1')
    monkeypatch.setattr(service,'collect',lambda s:([],'0 links found.'))
    service.start_run(path,background=False)
    with connect(path) as db:
        src=db.execute('SELECT status,message,last_good_count FROM sources WHERE id=1').fetchone()
        assert src['status']=='Needs attention' and src['last_good_count']==12
        assert db.execute('SELECT failed,state FROM runs').fetchone()[:]==(1,'partial')
    monkeypatch.setattr(service,'collect',lambda s:([dict(url=f'https://example.com/back{i}',title='Tender for road works',category='Tender') for i in range(3)],'ok'))
    service.start_run(path,background=False)
    with connect(path) as db:
        assert db.execute('SELECT status,last_good_count FROM sources WHERE id=1').fetchone()[:]==('OK',3)


def test_temporary_outage_is_flagged_only_when_it_persists():
    from ugwatch.service import failure
    from ugwatch.collectors import TemporaryError
    worked=dict(last_good_count=186,last_good_at='2026-11-22T20:16:00+03:00',fail_streak=0)
    status,message,streak=failure(TemporaryError("Couldn't look up the site's address."),worked)
    assert status=='Temporarily unavailable' and streak==1 and 'last good result 2026-11-22' in message
    assert failure(TemporaryError('x'),dict(worked,fail_streak=1))[0]=='Temporarily unavailable'
    status,message,streak=failure(TemporaryError('x'),dict(worked,fail_streak=2))
    assert status=='Needs attention' and streak==3 and 'Failed 3 fetches in a row' in message
    assert failure(TemporaryError('x'),dict(last_good_count=0,fail_streak=0))[0]=='Needs attention'   # never worked (e.g. URA)
    assert failure(ValueError('No readable notice links found.'),worked)[0]=='Needs attention'        # changed page


def test_small_sources_and_searches_may_be_empty():
    from ugwatch.service import health
    assert health(0,2,'2026-12-25T10:00:00+03:00','none')==('Empty','none It last had something on 2026-12-25.')
    assert health(0,6,None,'none','search')[0]=='Empty' and health(0,6,None,'none','html')[0]=='Needs attention'
    assert health(0,30,None,'none','search')[0]=='Needs attention'             # a busy search going silent is a fault


def test_a_page_that_worked_but_was_empty_is_not_flagged_at_once():
    from ugwatch.service import failure
    from ugwatch.collectors import TemporaryError
    egp=dict(kind='egp_disposal',last_good_count=0,last_success='2026-12-25T12:42:00+03:00',fail_streak=0)
    assert failure(TemporaryError('HTTP 500'),egp)[0]=='Temporarily unavailable'
    assert failure(TemporaryError('HTTP 500'),dict(egp,fail_streak=2))[0]=='Needs attention'
    assert failure(TemporaryError('HTTP 500'),dict(egp,fail_streak=90))[0]=='Needs attention'      # official disposals never rest


def test_long_unreachable_source_rests_and_comes_back(app,monkeypatch):
    from ugwatch.collectors import TemporaryError
    path=app.config['DATABASE']; calls=[]
    def look():
        with connect(path) as db: return db.execute('SELECT status,fail_streak FROM sources WHERE url LIKE ?',('%ura.go.ug%',)).fetchone()[:]
    with connect(path) as db:
        db.execute("UPDATE sources SET enabled=0 WHERE url NOT LIKE '%ura.go.ug%'")
        db.execute("UPDATE sources SET fail_streak=18 WHERE enabled=1")
    def down(source): calls.append(1); raise TemporaryError('The site closed the connection.')
    monkeypatch.setattr(service,'collect',down)
    for _ in range(3): service.start_run(path,background=False)
    assert look()==('Not reachable',20) and len(calls)==2                       # third fetch the same day skips it
    service.start_run(path,background=False,scope='everything')                 # you clicked Fetch latest
    assert len(calls)==3
    with connect(path) as db:
        assert db.execute('SELECT failed FROM runs ORDER BY id DESC').fetchone()[0]==0
        db.execute("UPDATE sources SET last_checked='2026-01-01T08:00:00+03:00'")
    monkeypatch.setattr(service,'collect',lambda s:([dict(url='https://ura.go.ug/a',title='Tender for scanners',category='Tender')],'ok'))
    service.start_run(path,background=False)
    assert look()==('OK',0)
    monkeypatch.setattr(service,'collect',lambda s:(_ for _ in ()).throw(ValueError('layout')))
    with connect(path) as db: db.execute('UPDATE sources SET fail_streak=50')
    service.start_run(path,background=False)
    assert look()[0]=='Needs attention'                                         # a changed page never rests


class Page:
    """A client whose every page is this one."""
    def __init__(self,html,status=200): self.html=html; self.status=status
    def get(self,url):
        import requests
        r=requests.Response(); r._content=self.html.encode(); r.status_code=self.status; r.url=url; r.headers['Content-Type']='text/html'
        r.raise_for_status(); return r


def test_site_faults_are_told_apart_from_changed_pages():
    from ugwatch.collectors import TemporaryError,collect_bou,collect_html,collect_job_listing
    src=lambda url,kind='html':dict(name='X',url=url,kind=kind)
    closed='<html><title>Under maintenance</title><body>Site is undergoing maintenance. Thank you for your patience!</body></html>'
    with pytest.raises(TemporaryError,match='maintenance'): collect_html(Page(closed),src('https://caa.example/bids'))
    with pytest.raises(ValueError,match='No readable') as other: collect_html(Page('<html><body>'+'Road maintenance mode of delivery and other long text. '*30+'</body></html>'),src('https://caa.example/bids'))
    assert not isinstance(other.value,TemporaryError)
    with pytest.raises(TemporaryError,match='Bank of Uganda'): collect_bou(Page('{"error":{"name":"ForbiddenError"}}',403),src('https://bou.or.ug'))
    import requests
    with pytest.raises(requests.HTTPError): collect_bou(Page('Access denied',403),src('https://bou.or.ug'))      # a real block is still called one
    items,message=collect_job_listing(Page('<main><h1>Jobs</h1> Jobs Agency <a href="/en/jobs">View All Jobs</a></main>'),src('https://uganda.un.org/en/jobs','jobs_html'))
    assert items==[] and 'no jobs now' in message
    with pytest.raises(ValueError,match='No job posts'): collect_job_listing(Page('<main>New design</main>'),src('https://uganda.un.org/en/jobs','jobs_html'))


def test_web_page_added_as_a_feed_is_still_read():
    items,_=collect_feed(Page('<html><body><a href="/t/1">Tender for supply of office furniture and fittings</a></body></html>'),dict(name='URA',url='https://ura.example/tenders',kind='rss'))
    assert [i['title'] for i in items]==['Tender for supply of office furniture and fittings']


def test_fetch_run_reports_temporary_outages_separately(app,monkeypatch):
    from ugwatch.collectors import TemporaryError
    path=app.config['DATABASE']
    with connect(path) as db:
        db.execute('UPDATE sources SET enabled=0 WHERE id!=1')
        db.execute('UPDATE sources SET last_good_count=50 WHERE id=1')
    def offline(source): raise TemporaryError('The site did not respond in time.')
    monkeypatch.setattr(service,'collect',offline)
    service.start_run(path,background=False)
    with connect(path) as db:
        src=db.execute('SELECT status,fail_streak FROM sources WHERE id=1').fetchone()
        run=db.execute('SELECT failed,message FROM runs').fetchone()
    assert (src['status'],src['fail_streak'])==('Temporarily unavailable',1)
    assert run['failed']==0 and '1 temporarily unavailable' in run['message']


def test_automatic_backups_are_daily_and_pruned(tmp_path):
    import os,time
    from ugwatch.backup import maybe_auto_backup,auto_backups,make_backup
    from ugwatch.db import init_db
    path=tmp_path/'watch.sqlite3'; init_db(path)
    manual=make_backup(path)
    first=maybe_auto_backup(path)
    assert first and maybe_auto_backup(path) is None                           # not again within the day
    with connect(first) as db: assert db.execute('SELECT count(*) FROM settings').fetchone()[0]>=2
    for i,old in enumerate(auto_backups(path)):
        os.utime(old,(time.time()-90000,time.time()-90000))
    for _ in range(3):
        for b in auto_backups(path): os.utime(b,(time.time()-90000,)*2)
        time.sleep(0.01); maybe_auto_backup(path,keep=2)
    assert len(auto_backups(path))==2 and manual.exists()                      # pruned autos, kept manual
