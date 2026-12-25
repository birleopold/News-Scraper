"""Adverts you add (photo, PDF, text) and past tender winners."""
import gzip
import io
import json
import sys
from datetime import datetime, timedelta

import pytest
from PIL import Image, ImageDraw, ImageFont

from ugwatch import adverts, awards
from ugwatch.db import EAT, connect
from helpers import insert

TODAY = datetime.now(EAT).date()
SOON = TODAY + timedelta(days=12)
TEXT = f"""MUKONO DISTRICT LOCAL GOVERNMENT
PUBLIC NOTICE
SALE OF BOARDED OFF VEHICLES BY PUBLIC AUCTION
Bidders shall pay a refundable deposit of UGX 2,000,000 before the auction.
Vehicles can be viewed at the district yard from Monday to Friday.
Closing date: {SOON:%d %B %Y}
Tel: 0772 123 456"""


def picture(exif=None):
    out = io.BytesIO(); Image.new('RGB', (900, 700), 'white').save(out, 'JPEG', **({'exif': exif} if exif else {}))
    return out.getvalue()


@pytest.fixture
def reader(monkeypatch): monkeypatch.setattr(adverts.ocr, 'recognize', lambda images: [TEXT] * len(images))


def upload(client, *contents, text=''):
    data = {'file': [(io.BytesIO(c), f'a{n}.jpg') for n, c in enumerate(contents)], 'text': text}
    return client.post('/api/adverts/read', data=data, headers={'X-CSRF-Token': client.csrf}, content_type='multipart/form-data')


def save(client, **data): return client.post('/api/adverts', json=data, headers={'X-CSRF-Token': client.csrf})


def test_photo_is_read_checked_saved_and_deleted(app, client, reader):
    exif = Image.Exif(); exif[0x010F] = 'SecretPhone'
    seen = upload(client, picture(exif)).json
    assert seen['title'] == 'SALE OF BOARDED OFF VEHICLES BY PUBLIC AUCTION' and seen['organization'] == 'MUKONO DISTRICT LOCAL GOVERNMENT'
    assert seen['deadline'] == SOON.isoformat() and seen['disposal']
    assert client.get('/api/notices').json['total'] == 0                                  # nothing saved until you confirm
    stored = client.get('/adverts/' + seen['files'][0])
    assert stored.mimetype == 'image/jpeg' and b'SecretPhone' not in stored.data
    stored.close()
    made = save(client, **{k: seen[k] for k in ('text', 'title', 'organization', 'deadline', 'files')}, disposal=True)
    n = client.get(f"/api/notices/{made.json['id']}").json
    assert made.status_code == 201 and n['category'] == 'Auction' and n['status'] == 'Upcoming' and n['saved'] and n['assets'] == ['Vehicles'] and 'Mukono' in n['places']
    card = {r['key']: r['answer'] for r in client.get(f"/api/notices/{n['id']}/bidcard").json['rows']}
    assert card['deposit'] == 'UGX 2,000,000' and card['contact'] == '0772 123 456'
    assert b'http://localhost/adverts/' in client.get('/api/calendar.ics').data.replace(b'\r\n ', b'')
    client.delete(f"/api/adverts/{n['id']}", headers={'X-CSRF-Token': client.csrf})
    assert client.get('/api/notices').json['total'] == 0 and client.get('/adverts/' + seen['files'][0]).status_code == 404


def test_advert_fills_in_a_listed_disposal(app, client):
    i = insert(app, url='https://h.example/1', title='Sale of boarded off vehicles (Mukono)', organization='Mukono District', category='Auction', deadline_origin='extracted')
    seen = upload(client, text=TEXT).json
    assert [s['id'] for s in seen['similar']] == [i] and seen['files'] == []
    assert save(client, text=TEXT, notice_id=i, deadline=SOON.isoformat()).json['id'] == i
    n = client.get(f'/api/notices/{i}').json
    assert n['url'] == 'https://h.example/1' and n['deadline_reviewed'] and client.get(n['facts']['added'][0]).text.startswith('MUKONO')
    assert client.get('/api/notices').json['total'] == 1
    assert client.delete(f'/api/adverts/{i}', headers={'X-CSRF-Token': client.csrf}).status_code == 404      # collected notices are safe


def test_informal_wording_is_understood(app, client):
    for line in ('Bids close on 20 January 2027.', 'Bidding will close at noon on 20th January 2027', 'Offers closing on 20 Jan 2027'):
        assert upload(client, text='Sale of used Toyota Hiace van\n' + line).json['deadline'] == '2027-01-20', line
    assert upload(client, text='Sale of a van. Bids close on 05/01/2027').json['deadline'] is None      # day or month first? you decide
    from ugwatch.enrich import advert_details
    assert advert_details('Sale of two cars by auction on Saturday 9 January 2027')['auction_date'] == '2027-01-09'


def test_bad_uploads_are_explained(app, client, reader):
    assert 'not a picture' in upload(client, b'hello').json['error']
    assert upload(client).status_code == 400 and upload(client, *[picture()] * 5).status_code == 400
    assert save(client, text='x', title='t', files=['../../app.py']).status_code == 400
    assert save(client, text='', title='t').status_code == save(client, text='x', title='').status_code == save(client, text='x', title='t', deadline='soon').status_code == 400
    assert save(client, text='x', notice_id=999).status_code == 404 and client.get('/adverts/..%5Capp.log').status_code == 404


def test_your_choice_of_category_survives_a_restart(app, client):
    from ugwatch.enrich import reclassify
    save(client, text='Two cows, call me', title='Two cows', disposal=True)
    with connect(app.config['DATABASE']) as db: reclassify(db)
    assert client.get('/api/notices').json['items'][0]['category'] == 'Auction'


@pytest.mark.skipif(sys.platform != 'win32', reason='uses the text recognition built into Windows')
@pytest.mark.parametrize('angle', [0, 90, 180])
def test_a_real_photo_is_read_at_any_angle(angle):
    image = Image.new('RGB', (1500, 1000), '#d8d2c4'); draw = ImageDraw.Draw(image)
    try: font = ImageFont.truetype('arial.ttf', 40)
    except OSError: pytest.skip('no font')
    draw.multiline_text((60, 60), TEXT, fill='#333', font=font, spacing=30)
    out = io.BytesIO(); image.rotate(angle, expand=True).save(out, 'JPEG', quality=80)
    text, _ = adverts.read_photo(out.getvalue())
    if not text: pytest.skip('no recognition language installed')
    assert 'BOARDED OFF VEHICLES' in text and '2,000,000' in text and '0772 123 456' in text


def award(n, title, supplier='Alpha Ltd', amount=5000000, buyer='Ministry of Health', currency='UGX'):
    return {'ocid': f'o{n}', 'buyer': {'name': buyer}, 'awards': [{'id': n, 'date': '2026-03-01T00:00:00Z', 'value': {'amount': amount, 'currency': currency}, 'suppliers': [{'name': supplier}]}],
            'contracts': [{'awardID': n, 'title': title}]}


class Feed:
    def __init__(self, rows): self.rows = rows; self.calls = 0
    def get(self, url):
        self.calls += 1
        if f'name={TODAY.year}.' not in url: raise ValueError('404')
        return type('R', (), {'content': gzip.compress('\n'.join(map(json.dumps, self.rows)).encode())})


def test_past_winners_of_similar_tenders(app, client):
    feed = Feed([award(1, 'Supply of solar water pumps'), award(2, 'Supply of solar water pumps for clinics', 'Beta Ltd', buyer='KCCA'), award(3, 'Catering for staff'),
                 award(4, 'Supply of solar pumps', currency='USD'), {'ocid': 'x', 'buyer': {'name': 'A'}}] + [award(n, f'Office stationery {n}') for n in range(10, 40)])
    path = app.config['DATABASE']
    assert awards.refresh(path, feed) == 33 and awards.refresh(path, feed) == 0 and feed.calls == 3      # not again for weeks
    i = insert(app, title='Supply and installation of solar water pumps', organization='KCCA')
    data = client.get(f'/api/notices/{i}/awards').json
    assert [a['supplier'] for a in data['items']] == ['Beta Ltd', 'Alpha Ltd'] and data['total'] == 33 and data['updated']
    j = insert(app, url='https://e.example/2', title='Drilling of boreholes')
    assert client.get(f'/api/notices/{j}/awards').json['items'] == []


def test_failed_award_download_keeps_old_data_and_retries_tomorrow(app):
    path = app.config['DATABASE']
    awards.refresh(path, Feed([award(1, 'Supply of pumps')]))
    with connect(path) as db: db.execute("DELETE FROM settings WHERE key='awards_next'")
    assert awards.refresh(path, Feed([])) == 0
    with connect(path) as db:
        assert db.execute('SELECT count(*) FROM awards').fetchone()[0] == 1
        assert not awards.due(db, TODAY) and awards.due(db, TODAY + timedelta(days=1))
