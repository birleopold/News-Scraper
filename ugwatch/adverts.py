"""Adverts you add yourself: a photo, screenshot, PDF or pasted text.

Many disposals are only on a noticeboard, in a printed newspaper or in a WhatsApp group.
Reading is done on this computer (Windows' text recognition); nothing is uploaded anywhere.
You check what was read before it is saved. Pictures are re-saved without the location and
camera details phones add.
"""
import json
import re
import secrets
import time
from io import BytesIO
from pathlib import Path

from . import ocr
from .classify import is_asset_disposal, title_tokens
from .collectors import clean
from .db import now
from .enrich import advert_details, pdf_text

SOURCE_URL = 'local:adverts'
SOURCE_NAME = 'Added by you'
MAX_FILES = 4
MAX_FILE = 15 * 1024 * 1024
MAX_PIXELS = 60_000_000
FORMATS = ('JPEG', 'PNG', 'WEBP', 'BMP', 'GIF', 'TIFF')
NAME = re.compile(r'[0-9a-f]{32}\.(?:jpg|pdf|txt)')
FEW_WORDS = 8
ORG = re.compile(r'\b(?:limited|ltd|ministry|authority|bank|university|district|council|hospital|company|commission|agency|sacco|school|'
                 r'college|institute|corporation|auctioneers?|bailiffs?|church|diocese|foundation|international|municipality|parliament)\b', re.I)


def folder(database):
    path = Path(database).parent / 'adverts'
    path.mkdir(exist_ok=True)
    return path


def _keep(database, content, suffix):
    name = secrets.token_hex(16) + suffix
    (folder(database) / name).write_bytes(content)
    return name


def _remove(path):
    try: path.unlink(missing_ok=True)
    except PermissionError: pass          # open in another window: tidy() removes it on a later day


def tidy(database, db):
    """Remove files that were read but never saved to a notice (older than a day)."""
    used = ' '.join(r[0] or '' for r in db.execute("SELECT url FROM notices WHERE url LIKE '/adverts/%' UNION ALL SELECT details FROM notices WHERE details LIKE '%/adverts/%'"))
    for f in folder(database).iterdir():
        if NAME.fullmatch(f.name) and f.name not in used and time.time() - f.stat().st_mtime > 86400: _remove(f)


def read_photo(content):
    """(text, clean JPEG bytes) of one picture; tries other angles when it reads poorly."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        picture = Image.open(BytesIO(content), formats=FORMATS)
        if picture.width * picture.height > MAX_PIXELS: raise ValueError('That picture is too large. Use a smaller photo.')
        picture = ImageOps.exif_transpose(picture).convert('RGB')
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError('That file is not a picture this app can open. Use JPG, PNG or PDF (iPhone HEIC photos: save as JPG first).') from None
    # Small screenshots read better enlarged; faded or shadowed print better with full contrast.
    working = ImageOps.autocontrast(picture.convert('L'), cutoff=1)
    if max(working.size) < 1600: working = working.resize((working.width * 2, working.height * 2), Image.LANCZOS)
    text, angle = ocr.best_reading(working, (ocr.recognize([working]) or [''])[0])
    if angle: picture = picture.rotate(angle, expand=True)
    picture.thumbnail((ocr.MAX_SIDE, ocr.MAX_SIDE))
    out = BytesIO(); picture.save(out, 'JPEG', quality=85)      # a new file: no EXIF, so no location
    return text, out.getvalue()


def read_file(database, content):
    """(text, stored file name) of one uploaded photo or PDF."""
    if len(content) > MAX_FILE: raise ValueError('Each file can be up to 15 MB.')
    if content[:1024].lstrip().startswith(b'%PDF'):
        try: text = pdf_text(content)
        except Exception: raise ValueError('That PDF could not be opened. It may be damaged or password-protected.') from None
        if ocr.words(text) < FEW_WORDS: text = ocr.ocr_pdf(content) or text
        return text, _keep(database, content, '.pdf')
    text, picture = read_photo(content)
    return text, _keep(database, picture, '.jpg')


def suggest(text):
    """A title and an organisation from the advert's own lines, for you to correct."""
    lines = [clean(l) for l in text.splitlines() if len(clean(l)) > 3]
    enough = [l for l in lines if 3 <= len(l.split()) <= 30]
    title = next((l for l in enough if is_asset_disposal(l)), enough[0] if enough else (lines[0] if lines else ''))
    org = next((l for l in lines[:12] if ORG.search(l) and len(l) <= 90 and l != title), '')
    return title[:200], org.strip(' .,:-')[:150]


def look_alikes(text, records):
    """Listed disposals whose title words mostly appear in this advert."""
    words = title_tokens(text)
    found = []
    for r in records:
        if r['category'] != 'Auction' or not r['current'] or r.get('duplicate_of'): continue
        title = title_tokens(r['title'] + ' ' + (r['organization'] or ''))
        if len(title & words) >= 3 and len(title & words) / len(title) >= 0.5:
            found.append((len(title & words) / len(title), r))
    found.sort(key=lambda x: -x[0])
    return [dict(id=r['id'], title=r['title'], organization=r['organization']) for _, r in found[:3]]


def preview(text, files, records):
    title, org = suggest(text)
    facts = advert_details(text, title)
    return dict(text=text.strip()[:12000], files=files, title=title, organization=org, deadline=facts['deadline'],
                disposal=is_asset_disposal(text[:4000]), similar=look_alikes(text, records), words=ocr.words(text))


def _source(db):
    row = db.execute('SELECT id FROM sources WHERE url=?', (SOURCE_URL,)).fetchone()
    if row: return row['id']
    return db.execute("INSERT INTO sources(name,url,kind,group_name,status,message) VALUES (?,?,'manual','Custom','OK','Adverts you added.')",
                      (SOURCE_NAME, SOURCE_URL)).lastrowid


def _details(text, title, files, ocr_used):
    d = advert_details(text, title)
    d.update(text=clean(text)[:12000], added=['/adverts/' + f for f in files])
    if ocr_used: d['ocr'] = True
    return d


def save(database, db, text, title, organization, deadline, files, disposal, notice_id=None):
    """Create a notice, or fill in a listed disposal when `notice_id` is given. Returns its id.
    A closing date you confirmed in the form counts as reviewed; saving also follows the notice."""
    if not files: files = [_keep(database, text.encode('utf-8'), '.txt')]
    details = _details(text, title, files, any(f.endswith('.jpg') for f in files))
    stamp = now()
    if notice_id:
        row = db.execute("SELECT title,details FROM notices WHERE id=? AND category='Auction'", (notice_id,)).fetchone()
        if row is None: raise LookupError
        try: old = json.loads(row['details'] or '{}')
        except ValueError: old = {}
        merged = {**old, **{k: v for k, v in details.items() if v not in (None, '', [])}}
        merged['text'] = (details['text'] + ' ' + (old.get('text') or '')).strip()[:12000]
        merged['added'] = (old.get('added') or []) + details['added']
        for flag in ('scanned', 'error'): merged.pop(flag, None)       # it has been read now
        db.execute('UPDATE notices SET details=?,saved=1 WHERE id=?', (json.dumps(merged), notice_id))
    else:
        source = _source(db)
        notice_id = db.execute(
            'INSERT INTO notices(source_id,url,title,excerpt,category,publisher,published_at,deadline,deadline_evidence,deadline_origin,organization,first_seen,last_seen,saved,details) '
            "VALUES (?,?,?,?,?,?,?,?,?,'extracted',?,?,?,1,?)",
            (source, details['added'][0], title, clean(text)[:600], 'Auction' if disposal else 'Tender', SOURCE_NAME, stamp, details['deadline'],
             details['deadline_evidence'], organization, stamp, stamp, json.dumps(details))).lastrowid
        db.execute('INSERT INTO notice_sources VALUES (?,?,?)', (notice_id, source, stamp))
    if deadline: db.execute('UPDATE notices SET user_deadline=?,deadline_reviewed=1 WHERE id=?', (deadline, notice_id))
    return notice_id


def delete(database, db, notice_id):
    """Remove an advert you added (never a collected notice). Returns False if it is not one."""
    row = db.execute("SELECT n.details FROM notices n JOIN sources s ON s.id=n.source_id WHERE n.id=? AND s.kind='manual'", (notice_id,)).fetchone()
    if row is None: return False
    db.execute('DELETE FROM notice_sources WHERE notice_id=?', (notice_id,))
    db.execute('DELETE FROM notices WHERE id=?', (notice_id,))
    for path in json.loads(row['details'] or '{}').get('added') or []:
        name = path.rsplit('/', 1)[-1]
        if NAME.fullmatch(name): _remove(folder(database) / name)
    return True
