"""Thumbs up / down, the "Can I bid?" card and recorded sale prices."""
import json
from datetime import datetime, timedelta

import pytest

from ugwatch.bidcard import from_advert, phones
from ugwatch.collectors import hub_item
from ugwatch.db import EAT, connect
from ugwatch.enrich import amounts
from ugwatch.prices import parse_ugx
from helpers import insert, insert_job

TODAY = datetime.now(EAT).date()
day = lambda n: (TODAY + timedelta(days=n)).isoformat()
ADVERT = ('SBI International Holdings AG invites sealed bids. Items can be inspected from Monday to Friday at our Kampala yard. '
          'Bidders shall pay a non-refundable fee of UGX 50,000 to Account No. 0106610712100. A bid security of 10% of the bid price is required. '
          'Attach a copy of your National ID, TIN certificate and trading licence. Payment must be made within 7 days of award. '
          'Tel: 0772-534624 / +256 414 258441. Email: sales@sbi.example.com')


def add(app, key, title, **extra):
    return insert(app, **{'url': f'https://t.example/{key}', 'title': title, 'deadline': day(20), **extra})


def patch(client, i, **data):
    return client.patch(f'/api/notices/{i}', json=data, headers={'X-CSRF-Token': client.csrf})


def test_votes_rank_similar_notices_and_explain_why(app, client):
    liked = add(app, '1', 'Supply of solar pumps to health centres'); add(app, '2', 'Installation of solar pumps in Gulu')
    bad = add(app, '3', 'Catering for workshops and seminars'); add(app, '4', 'Catering for seminars in Lira'); add(app, '5', 'Road grading')
    assert patch(client, liked, vote=1).status_code == patch(client, bad, vote=-1).status_code == 200
    items = client.get('/api/notices?sort=foryou&status=current').json['items']
    scores = {i['title']: i['score'] for i in items}
    assert scores['Installation of solar pumps in Gulu'] > scores['Road grading'] == 0 > scores['Catering for seminars in Lira']
    assert len(items) == 5                                                                 # nothing is hidden
    pick = {s['key']: s for s in client.get('/api/brief').json['sections']}['matches']['items'][0]
    assert pick['title'] == 'Installation of solar pumps in Gulu' and 'Like pumps, solar' in pick['why']
    taste = client.get('/api/taste').json
    assert 'solar' in taste['likes'] and 'catering' in taste['dislikes']
    client.delete('/api/taste', headers={'X-CSRF-Token': client.csrf})
    assert client.get('/api/taste').json['likes'] == []


def test_repeated_titles_are_one_pick(app, client):
    patch(client, add(app, 'a', 'Prequalification of catering firms'), vote=1)
    for n in range(4): add(app, f'p{n}', 'Prequalification of catering firms', organization=f'Office {n}')
    items = {s['key']: s for s in client.get('/api/brief').json['sections']}['matches']['items']
    assert len([i for i in items if i['why'] != ['Rate this']]) == 1


def test_heavy_machinery_is_equipment():
    from ugwatch.classify import asset_types
    assert asset_types('CAT D8R bulldozer, JCB excavator and crane') == ['Equipment & ICT'] and asset_types('Buldozer CAT') == ['Equipment & ICT']


def test_jobs_and_tenders_are_learned_separately(app, client):
    job = insert_job(app, 'https://t.example/j', 'Senior solar engineer'); add(app, 't', 'Senior solar engineer consultancy')
    patch(client, job, vote=1)
    assert client.get('/api/notices').json['items'][0]['score'] == 0
    assert patch(client, job, vote=5).status_code == patch(client, job, vote=True).status_code == 400


def test_disliked_disposals_leave_the_brief_but_not_the_list(app, client):
    i = add(app, 'd', 'Disposal of old furniture', category='Auction'); patch(client, i, vote=-1)
    assert not client.get('/api/brief').json['sections'][0]['items']
    assert client.get('/api/notices?view=disposals').json['total'] == 1


def test_advert_answers_are_read_and_account_numbers_are_not_phones():
    a = from_advert(ADVERT)
    assert a['fee'][0] == 'UGX 50,000' and a['deposit'][0] == '10%' and 'Monday to Friday' in a['viewing'][1]
    assert a['documents'][0].startswith('National ID, TIN certificate, Trading licence') and 'within 7 days' in a['payment'][1]
    assert a['contact'][0] == '0772 534 624, 0414 258 441, sales@sbi.example.com'
    assert phones('Account No 0772534624') == [] and amounts('UGX 0106610712100 and UGX 50,000') == [50000]
    assert from_advert('Sale of two tractors') == {}
    assert from_advert('Bidding documents may be inspected at our office. Fax No. 0414 344549') == {}
    assert from_advert('Earnest Money Deposit (EMD) Refundable UGX. 5,000,000/- paid in CASH')['deposit'][0] == 'UGX 5,000,000'


def test_bid_card_uses_your_answers_then_advert_then_earlier_notice(app, client):
    seller = 'SBI International Holdings AG (Uganda)'
    old = add(app, 'old', 'Disposal of used equipment', category='Auction', organization=seller, deadline=day(-300))
    new = add(app, 'new', 'Sale of used trucks', category='Auction', organization=seller, deadline_origin='extracted')
    with connect(app.config['DATABASE']) as db: db.execute('UPDATE notices SET details=? WHERE id=?', (json.dumps({'text': ADVERT}), old))
    card = lambda: {r['key']: r for r in client.get(f'/api/notices/{new}/bidcard').json['rows']}
    rows = card()
    assert rows['contact']['origin'] == 'earlier' and '0772 534 624' in rows['contact']['answer'] and 'Check it' in rows['contact']['quote']
    assert not rows['deposit']['answer'] and 'this seller asked for 10%' in rows['deposit']['quote'] and '(to confirm)' in rows['closes']['answer']      # terms are never borrowed from another sale
    message = client.get(f'/api/notices/{new}/bidcard').json['message']
    assert 'Sale of used trucks' in message and 'Is the closing date' in message and 'deposit' in message
    assert patch(client, new, bid_info={'deposit': 'UGX 1m, cash', 'fee': ' '}).status_code == 200
    assert card()['deposit'] == {**card()['deposit'], 'answer': 'UGX 1m, cash', 'origin': 'you'} and not card()['fee']['answer']
    assert patch(client, new, bid_info={'other': 'x'}).status_code == 400
    assert 'bid_info' not in client.get('/api/notices').json['items'][0]


@pytest.mark.parametrize('text,value', [('12,500,000', 12500000), ('UGX 14.5m', 14500000), ('800k', 800000), ('Shs. 3 million', 3000000)])
def test_amounts_can_be_typed_naturally(text, value): assert parse_ugx(text) == value


@pytest.mark.parametrize('text', ['', 'abc', '-5', '1e9', '99999999999999999'])
def test_bad_amounts_are_refused(text):
    with pytest.raises(ValueError): parse_ugx(text)


def test_sale_prices_are_recorded_compared_and_removed(app, client):
    h = {'X-CSRF-Token': client.csrf}
    sale = lambda **d: client.post('/api/sales', json=d, headers=h)
    closed = add(app, 'c', 'Disposal of motor vehicles', category='Auction', organization='KCCA', deadline=day(-3))
    current = add(app, 'n', 'Sale of Toyota Hilux pick-up', category='Auction')
    patch(client, closed, saved=True)
    results = lambda: [s for s in client.get('/api/brief').json['sections'] if s['key'] == 'results']
    assert results()[0]['items'][0]['why'] == ['Closed 3 days ago']
    assert sale(item='Toyota Hilux 2012', amount='14m', notice_id=closed).status_code == 201 and not results()
    assert sale(item='Toyota Hilux 2015', amount='20m').status_code == sale(item='Office chairs', amount='50k', sold_on=day(-9)).status_code == 201
    data = client.get(f'/api/notices/{current}/prices').json
    assert [s['item'] for s in data['similar']] == ['Toyota Hilux 2015', 'Toyota Hilux 2012'] and data['summary']['typical'] is None   # two are too few
    patch(client, closed, outcome_amount='18,000,000')                                      # tracker results count too
    listing = client.get('/api/sales').json
    assert listing['total'] == 4 and listing['groups'][0] == {'asset': 'Vehicles', 'count': 3, 'low': 14000000, 'high': 20000000, 'typical': 18000000}
    assert client.get('/api/sales?q=chairs').json['items'][0]['asset'] == 'Furniture & fittings'
    assert sale(item='X', amount='0').status_code == sale(item='', amount='5m').status_code == sale(item='X', amount='5m', sold_on=day(2)).status_code == 400
    first = next(s for s in listing['items'] if s['item'] == 'Toyota Hilux 2012')
    assert first['seller'] == 'KCCA' and client.delete(f"/api/sales/{first['id']}", headers=h).status_code == 200
    assert client.get('/api/sales').json['total'] == 3


def test_award_notices_offer_winning_prices(app, client):
    i = add(app, 'beb', 'Notice of Best Evaluated Bidders for Disposal of Properties', category='Auction', organization='Bank of Uganda', deadline=None)
    text = ('Notice of Best Evaluated Bidders. May 7, 2025. Lot 1 (Bank Property at Plot 5A Jackson Road, Kabale) : M/s K Ltd at a total cost of UGX '
            'Lot 2 (Bank Property at Plot 26-28 Speke Drive Masaka): Mr. P at a total cost of UGX 352,163,491 Lot 4 (Plot 13, Mbarara) : M/s I at a total cost of UGX May 8, 2025')
    with connect(app.config['DATABASE']) as db: db.execute('UPDATE notices SET details=? WHERE id=?', (json.dumps({'text': text}), i))
    stated = client.get('/api/sales').json['stated']
    assert [(s['item'], s['amount'], s['sold_on']) for s in stated] == [('Bank Property at Plot 26-28 Speke Drive Masaka', 352163491, '2025-05-07')]   # lot 1 has no amount of its own
    s = stated[0]
    assert client.post('/api/sales', json={k: s[k] for k in ('notice_id', 'item', 'amount', 'sold_on')}, headers={'X-CSRF-Token': client.csrf}).status_code == 201
    data = client.get('/api/sales').json
    assert data['stated'] == [] and data['items'][0]['asset'] == 'Land & buildings'


def test_hub_place_is_kept():
    assert ' · Jinja · Listed by' in hub_item('https://h.example/1', 'Disposal of scrap', 'Hospital', 'Closes 30 Dec 2026', place='Jinja')['excerpt']
