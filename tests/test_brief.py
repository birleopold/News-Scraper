"""The daily brief: what is shown, why, and the once-a-morning notification."""
import json
from datetime import datetime, timedelta

from ugwatch.alerts import send_brief
from ugwatch.db import EAT, connect
from helpers import insert

TODAY = datetime.now(EAT).date()
day = lambda n: (TODAY + timedelta(days=n)).isoformat()


def add(app, key, title, **extra):
    return insert(app, **{'url': f'https://b.example/{key}', 'title': title, **extra})


def sections(client): return {s['key']: s for s in client.get('/api/brief').json['sections']}


def test_brief_puts_urgent_disposals_first_and_limits_each_section(app, client):
    for n in range(6): add(app, f'd{n}', f'Disposal of generators batch {n}', category='Auction', deadline=day(20 + n))
    add(app, 'soon', 'Disposal of tractors at Gulu', category='Auction', deadline=day(2), deadline_origin='extracted')
    add(app, 'over', 'Disposal of old desks', category='Auction', deadline=day(-1), deadline_origin='extracted')
    b = client.get('/api/brief').json; s = sections(client)['disposals']
    assert len(s['items']) == 5 and s['more'] == 2 and s['items'][0]['url'].endswith('/soon')
    assert s['items'][0]['why'][:2] == ['Closes in 2 days (date to confirm)', 'New']
    assert b['headline'] == '7 new disposals, 1 disposal closing this week.' and b['urgent']


def test_dismissed_items_leave_and_saved_dates_stay(app, client):
    h = {'X-CSRF-Token': client.csrf}
    a = add(app, 'a', 'Disposal of buses', category='Auction', deadline=day(9))
    with connect(app.config['DATABASE']) as db: db.execute('UPDATE notices SET details=? WHERE id=?', (json.dumps({'viewing': day(1)}), a))
    client.patch(f'/api/notices/{a}', json={'saved': True}, headers=h)
    assert sections(client)['dates']['items'][0]['why'] == ['Viewing tomorrow']
    client.patch(f'/api/notices/{a}', json={'read': True}, headers=h)
    s = sections(client)
    assert not s['disposals']['items'] and len(s['dates']['items']) == 1


def test_matches_and_closing_tenders_do_not_repeat(app, client):
    h = {'X-CSRF-Token': client.csrf}
    add(app, 't1', 'Supply of computers', deadline=day(3)); add(app, 't2', 'Supply of culverts', deadline=day(4)); add(app, 't3', 'Supply of paint', deadline=day(30))
    insert(app, url='https://b.example/j', title='Accountant at MSH', category='Job', deadline=None, deadline_origin='feed')
    client.post('/api/watchwords', json={'term': 'computers'}, headers=h); client.post('/api/jobwords', json={'term': 'accountant'}, headers=h)
    s = sections(client)
    picked = [i for i in s['matches']['items'] if i['why'] != ['Rate this']]
    assert [i['title'] for i in picked] == ['Supply of computers', 'Accountant at MSH']
    assert [i['title'] for i in s['closing']['items']] == ['Supply of culverts']


def test_quiet_day_and_known_gaps(app, client):
    with connect(app.config['DATABASE']) as db:
        db.execute("UPDATE sources SET status='Needs attention',fail_streak=50 WHERE id IN (1,2)")
        db.execute("UPDATE sources SET last_good_at='2026-11-20' WHERE id=1")
    b = client.get('/api/brief').json
    assert b['headline'] == 'Nothing needs you today.' and len(b['broken']) == 1        # never-working sources are old news


def test_morning_notification_once_after_the_fetch(app):
    path, sent = app.config['DATABASE'], []
    sender = lambda *a: (sent.append(a), (True, 'ok'))[1]
    at = lambda hour, days=0: datetime.now(EAT).replace(hour=hour, minute=0) + timedelta(days=days)
    add(app, 's', 'Disposal of motor vehicles', category='Auction', deadline=day(2))
    assert not send_brief(path, sender, at(6)) and not send_brief(path, sender, at(8))    # too early; nothing fetched yet
    with connect(path) as db: db.execute("INSERT INTO runs(started_at,finished_at,state) VALUES (?,?,'partial')", (TODAY.isoformat(), at(8).isoformat()))
    assert send_brief(path, sender, at(8)) and not send_brief(path, sender, at(9)) and len(sent) == 1
    title, body, url = sent[0]
    assert title == 'Your brief for today' and 'Disposal of motor vehicles (closes in 2 days)' in body and url.endswith('?view=brief')
    assert send_brief(path, sender, at(11, 1))                                              # next day by 10 even without a fetch
    with connect(path) as db: db.execute("INSERT OR REPLACE INTO settings VALUES ('brief','0')")
    assert not send_brief(path, sender, at(11, 2))
