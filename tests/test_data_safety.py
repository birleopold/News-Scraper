"""Losing the disk, a damaged database, a second drive, moving computers and new versions."""
import csv
import io
import os
import shutil
import sqlite3
from datetime import date

import pytest

from ugwatch import __version__, backup, updates
from ugwatch.app import create_app, prepare
from ugwatch.db import connect
from helpers import insert


@pytest.fixture
def path(app): return app.config['DATABASE']


def send(client, method, url, **data): return client.open(url, method=method, json=data, headers={'X-CSRF-Token': client.csrf})


def add_advert(client, title='Two cows'):
    return send(client, 'POST', '/api/adverts', text=title + ', call me', title=title, disposal=True).json['id']


def spoil(file):
    with open(file, 'r+b') as f:
        f.seek(0, 2); size = f.tell(); f.seek(100); f.write(os.urandom(size - 100))


def flush(path):
    with connect(path) as db: db.execute('PRAGMA wal_checkpoint(TRUNCATE)')


def test_backup_is_one_checked_file_with_adverts(app, client, path, tmp_path):
    add_advert(client)
    made = backup.make_backup(path)
    assert backup.check(made) == 'ok' and backup.describe(made)['yours'] == 1
    folder = tmp_path / 'backups'
    assert sorted(f.name for f in folder.iterdir()) == ['adverts', made.name] and len(list((folder / 'adverts').iterdir())) == 1


def test_damaged_database_never_replaces_good_backups(app, path):
    for _ in range(3): backup.maybe_auto_backup(path, every_hours=0)
    flush(path); spoil(path); before = backup.auto_backups(path)
    assert backup.maybe_auto_backup(path, keep=1, every_hours=0) is None
    assert backup.auto_backups(path) == before and backup.config(path)['error'] and not list(before[0].parent.glob('*.part*'))


def test_backups_do_not_depend_on_fetching(app, path, monkeypatch):
    from ugwatch import service
    with connect(path) as db: db.execute("UPDATE settings SET value='0' WHERE key='auto_fetch'")
    class Stop:
        turns = 0
        def wait(self, _): self.turns += 1; return self.turns > 2
    for name in ('send_reminders', 'send_brief'): monkeypatch.setattr(service, name, lambda p: None)
    service.scheduler(path, Stop())
    assert len(backup.auto_backups(path)) == 1


def test_missing_drive_is_caught_up_later(app, client, path, tmp_path):
    usb = tmp_path.parent / (tmp_path.name + '-usb'); usb.mkdir()
    backup.maybe_auto_backup(path)
    assert send(client, 'PUT', '/api/backups/folder', folder=str(usb)).json['state'] == 'ok'
    away = usb.rename(usb.with_name(usb.name + '-away'))
    add_advert(client)
    assert backup.maybe_auto_backup(path, every_hours=0) and backup.copy_to_second(path) == 'waiting'      # local backup still made
    assert client.get('/api/backups').json['connected'] is False
    away.rename(usb)
    assert backup.copy_to_second(path) == 'ok'
    copies = backup.second_folder(path)
    assert len(list(copies.glob('*.sqlite3'))) == 2 and len(list((copies / 'adverts').iterdir())) == 1
    # Not usable: the app's own folder, a folder that does not exist, a relative one.
    for bad in (str(tmp_path / 'backups'), str(tmp_path / 'nowhere'), 'backups'): assert send(client, 'PUT', '/api/backups/folder', folder=bad).status_code == 400


def test_same_disk_is_pointed_out(path, tmp_path, monkeypatch):
    monkeypatch.setattr(backup, '_disk', lambda p: (7, 0)); monkeypatch.setattr(backup, 'online_folder', lambda: str(tmp_path / 'cloud'))
    assert backup.same_disk(path, tmp_path) and not backup.same_disk(path, tmp_path / 'cloud' / 'x')
    monkeypatch.setattr(backup, '_disk', lambda p: None)
    assert not backup.same_disk(path, tmp_path)                     # unknown is not reported as a problem


def test_moving_to_a_new_computer(app, client, path, tmp_path):
    usb = tmp_path / 'usb'; new = tmp_path / 'new'; usb.mkdir()
    i = add_advert(client); send(client, 'PATCH', f'/api/notices/{i}', notes='Ask for Okello'); send(client, 'POST', '/api/watchwords', term='tractor')
    shutil.copytree(backup.make_backup(path).parent, usb / 'Uganda Business Watch' / 'OLD-PC')
    fresh = create_app(new / 'uganda_watch.sqlite3'); c = fresh.test_client(); c.get('/')
    with c.session_transaction() as s: c.csrf = s['csrf']
    backup.configure(fresh.config['DATABASE'], folder=str(tmp_path))                          # this computer's own choice
    found = send(c, 'POST', '/api/backups/find', folder=str(usb)).json['items']
    assert [(b['records'], b['yours']) for b in found] == [(1, 1)]
    assert send(c, 'POST', '/api/backups/restore', path=found[0]['path']).json['records'] == 1
    n = c.get(f'/api/notices/{i}').json
    assert n['notes'] == 'Ask for Okello' and c.get(n['facts']['added'][0]).status_code == 200
    assert [w['term'] for w in c.get('/api/overview').json['watchwords']] == ['tractor'] and backup.config(fresh.config['DATABASE'])['folder'] == str(tmp_path)
    kinds = [b['kind'] for b in c.get('/api/backups').json['backups']]
    assert sorted(kinds) == ['before', 'daily']                      # what was there before, and the data brought back


def test_restore_refuses_what_it_cannot_use(app, client, path, tmp_path):
    insert(app); good = backup.make_backup(path)
    go = lambda file: send(client, 'POST', '/api/backups/restore', path=str(file)).json.get('error', '')
    broken = good.with_name('uganda_watch_broken.sqlite3'); shutil.copy(good, broken); spoil(broken)
    other = good.with_name('notes.sqlite3'); shutil.copy(good, other)
    newer = good.with_name('uganda_watch_newer.sqlite3'); shutil.copy(good, newer)
    with sqlite3.connect(newer) as db: db.execute("UPDATE settings SET value='99.0.0' WHERE key='app_version'")
    db.close()
    assert 'damaged' in go(broken) and 'not found' in go(other) and 'newer version' in go(newer) and 'not found' in go(path)
    with connect(path) as db: db.execute("INSERT INTO runs(started_at,state) VALUES ('2026-12-25T10:00:00+03:00','running')")
    assert 'fetch is running' in go(good) and client.get('/api/notices').json['total'] == 1


def test_failed_restore_returns_to_your_data(app, path):
    old = backup.make_backup(path); insert(app)
    calls = []
    def fails_once(p):
        calls.append(p)
        if len(calls) == 1: raise RuntimeError
        prepare(p)
    with pytest.raises(backup.BackupError, match='as it was before'): backup.restore(path, old, fails_once, __version__)
    with connect(path) as db: assert db.execute('SELECT count(*) FROM notices').fetchone()[0] == 1


@pytest.fixture
def real(tmp_path):
    p = tmp_path / 'data' / 'uganda_watch.sqlite3'; a = create_app(p); insert(a); flush(p)
    return p


def test_damaged_database_is_replaced_at_start(real):
    backup.make_backup(real); spoil(real)
    assert 'was damaged' in backup.recover(real) and backup.check(real) == 'ok'
    assert len(list(real.parent.glob('damaged_*/uganda_watch.sqlite3'))) == 1      # set aside, not deleted
    assert create_app(real).test_client().get('/api/overview').json['safety']['notice'] and backup.recover(real) is None


def test_missing_database_and_damaged_newest_backup(real):
    backup.make_backup(real); newest = backup.make_backup(real); spoil(newest); real.unlink()
    assert 'missing' in backup.recover(real)
    with connect(real) as db: assert db.execute('SELECT count(*) FROM notices').fetchone()[0] == 1


def test_no_backup_starts_empty_and_says_so(real, tmp_path):
    spoil(real)
    assert 'no good backup' in backup.recover(real) and not real.exists() and create_app(real)
    assert backup.recover(tmp_path / 'brand-new.sqlite3') is None                   # a new installation is not a problem


def test_busy_database_is_not_called_damaged(real):
    holder = sqlite3.connect(real); holder.execute('BEGIN EXCLUSIVE')
    try:
        try: assert backup.recover(real) is None
        except sqlite3.OperationalError: pass
        assert real.exists() and not list(real.parent.glob('damaged_*'))
    finally: holder.close()


def test_new_version_backs_up_first(real):
    assert backup.before_update(real, __version__) is None
    made = backup.before_update(real, '99.0.0')
    assert made.name.startswith('uganda_watch_before_update_') and backup.check(made) == 'ok'


def test_newer_version_is_shown(app, client, path):
    calls = []
    def get(tag, fail=False):
        def reply(url, **_):
            calls.append(url)
            if fail: raise OSError('offline')
            return type('R', (), {'raise_for_status': lambda s: None, 'json': lambda s: {'tag_name': tag}})()
        return reply
    updates.check_for_update(path, get('v99.1.0', fail=True), date(2027, 1, 1)); updates.check_for_update(path, get('v99.1.0'), date(2027, 1, 1))
    assert len(calls) == 1 and client.get('/api/overview').json['safety']['newer'] == ''      # offline: once, then tomorrow
    updates.check_for_update(path, get('v99.1.0'), date(2027, 1, 2)); updates.check_for_update(path, get('v99.2.0'), date(2027, 1, 5))
    assert len(calls) == 2 and client.get('/api/overview').json['safety']['newer'] == '99.1.0'
    updates.check_for_update(path, get('<b>v1'), date(2027, 2, 1))
    assert client.get('/api/overview').json['safety']['newer'] == '99.1.0'
    updates.check_for_update(path, get('v' + __version__), date(2027, 3, 1))
    assert client.get('/api/overview').json['safety']['newer'] == ''


def test_saved_records_export_with_your_bids(app, client):
    i = insert(app, title='Sale of a Toyota van in Jinja', category='Auction'); insert(app, url='https://e.example/2', title='Other')
    assert send(client, 'PATCH', f'/api/notices/{i}', saved=True, pipeline='bid', my_bid=5000000, notes='=1+1').status_code == 200
    rows = list(csv.DictReader(io.StringIO(client.get('/api/export?view=saved').data.decode('utf-8-sig'))))
    assert len(rows) == 1 and rows[0]['pipeline'] == 'bid' and rows[0]['my_bid'] == '5000000' and rows[0]['notes'] == "'=1+1" and 'Vehicles' in rows[0]['assets']
