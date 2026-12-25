"""Links with a changing code must not create a new record on every fetch."""
from ugwatch.collectors import canonical
from ugwatch.db import connect
from ugwatch.repair import merge_changing_links
from helpers import insert

LINK = 'https://ira.example/download/advert/?wpdmdl=7794'


def test_changing_download_codes_are_ignored():
    assert canonical(LINK + '&refresh=6b2d0c') == canonical(LINK + '&refresh=99aa') == LINK
    assert canonical('https://x.example/?refresh=1') == 'https://x.example/?refresh=1'      # meaningful elsewhere


def test_egp_menu_button_is_not_the_notice_link(app):
    from ugwatch.collectors import collect_egp
    from ugwatch.repair import drop_egp_homepage
    menu = '<a href="#" data-toggle="dropdown">menu</a><a href="https://egpuganda.go.ug/index/{}_egp">View details</a>'
    class Response:
        content = b'<input name="_token" value="t">'
        def raise_for_status(self): pass
        def json(self): return {'recordsFiltered': 2, 'data': [{'action_links': menu.format(n), 'subject_procurement': f'Supply {n}',
            'disposal_subject': 'x', 'solicitation': {'require_payment': 'yes', 'bid_document_price': 50000, 'bid_security': 'no'}} for n in (1, 2)]}
    class Client:
        def get(self, url): return Response()
        def request(self, *a): return Response()
    items, _ = collect_egp(Client(), {'kind': 'egp'})
    assert [i['url'][-5:] for i in items] == ['1_egp', '2_egp'] and 'fee' not in items[0]['excerpt']
    assert 'Document fee UGX 50,000' in collect_egp(Client(), {'kind': 'egp_disposal'})[0][0]['excerpt']
    insert(app, url='https://egpuganda.go.ug/', title='Jumbled'); insert(app, url='https://egpuganda.go.ug/index/9_egp', title='Fine')
    drop_egp_homepage(app.config['DATABASE'])
    with connect(app.config['DATABASE']) as db: assert [r['title'] for r in db.execute('SELECT title FROM notices')] == ['Fine']


def test_notices_sharing_one_link_flag_the_source():
    import pytest
    from ugwatch.service import check_links
    check_links([{'url': f'u{n}'} for n in range(9)]); check_links([{'url': 'same'}] * 3)
    with pytest.raises(ValueError, match='share only 1 link'): check_links([{'url': 'same'}] * 9)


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
