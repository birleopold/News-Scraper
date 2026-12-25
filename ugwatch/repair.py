"""One-time repair: merge records stored again and again because their link kept changing."""
import logging

from .backup import make_backup
from .collectors import canonical
from .db import connect

log = logging.getLogger(__name__)
YOURS = "(saved=1 OR read=1 OR notes!='' OR deadline_reviewed=1 OR pipeline!='' OR my_bid IS NOT NULL OR outcome_amount IS NOT NULL OR vote!=0 OR bid_info!='' OR id IN (SELECT notice_id FROM sales WHERE notice_id IS NOT NULL))"


def drop_egp_homepage(path):
    """From 23 Nov to 25 Dec 2026 every eGP tender was saved over one record whose link was the
    eGP home page. Remove that record (unless you used it); the next fetch adds each tender."""
    with connect(path) as db:
        for r in db.execute(f"SELECT id FROM notices WHERE url='https://egpuganda.go.ug/' AND NOT {YOURS}").fetchall():
            db.execute('DELETE FROM notice_sources WHERE notice_id=?', (r['id'],))
            db.execute('DELETE FROM notices WHERE id=?', (r['id'],))


def merge_changing_links(path):
    """Keep the oldest copy of each Download Manager document; delete later copies unless you
    saved, read, tracked or annotated them. Backs the database up first. Returns copies removed."""
    with connect(path) as db:
        rows = db.execute(f"SELECT id,url,{YOURS} AS yours FROM notices WHERE url LIKE '%wpdmdl=%refresh=%' ORDER BY id").fetchall()
    if not rows: return 0
    make_backup(path)
    removed = 0
    with connect(path) as db:
        kept = {r['url']: r['id'] for r in db.execute("SELECT id,url FROM notices WHERE url LIKE '%wpdmdl=%' AND url NOT LIKE '%refresh=%'")}
        for r in rows:
            url = canonical(r['url'])
            if url not in kept:
                db.execute('UPDATE notices SET url=? WHERE id=?', (url, r['id'])); kept[url] = r['id']
            elif not r['yours']:
                db.execute('UPDATE notices SET last_seen=max(last_seen,(SELECT last_seen FROM notices WHERE id=?)) WHERE id=?', (r['id'], kept[url]))
                db.execute('DELETE FROM notice_sources WHERE notice_id=?', (r['id'],))
                db.execute('DELETE FROM notices WHERE id=?', (r['id'],)); removed += 1
    log.info('Merged %s repeated records', removed)
    return removed
