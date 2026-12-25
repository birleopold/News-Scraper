"""Links with a changing code must not create a new record on every fetch."""
from ugwatch.collectors import canonical
from ugwatch.db import connect
from ugwatch.repair import merge_changing_links
from helpers import insert

LINK = 'https://ira.example/download/advert/?wpdmdl=7794'


def test_changing_download_codes_are_ignored():
    assert canonical(LINK + '&refresh=6b2d0c') == canonical(LINK + '&refresh=99aa') == LINK
    assert canonical('https://x.example/?refresh=1') == 'https://x.example/?refresh=1'      # meaningful elsewhere


def test_repeated_records_are_merged_and_yours_are_kept(app, tmp_path):
    path = app.config['DATABASE']
    ids = [insert(app, url=f'{LINK}&refresh={n}', title='Detailed advert on disposal') for n in range(4)]
    other = insert(app, url='https://ira.example/download/other/?wpdmdl=1&refresh=5', title='Another document')
    with connect(path) as db: db.execute("UPDATE notices SET notes='call them' WHERE id=?", (ids[2],))
    assert merge_changing_links(path) == 2
    with connect(path) as db:
        left = {r['id']: r['url'] for r in db.execute('SELECT id,url FROM notices')}
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
    assert set(left) == {ids[0], ids[2], other} and left[ids[0]] == LINK
    assert list((tmp_path / 'backups').glob('*.sqlite3'))
