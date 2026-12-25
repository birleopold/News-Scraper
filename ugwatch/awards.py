"""Who won similar tenders, and for how much.

From the procurement regulator's open data (PPDA, Government Procurement Portal), as
republished monthly by the Open Contracting Partnership under the ODC-By licence. It covers
ordinary procurement; it has practically no asset sales, so it is shown for tenders only.
"""
import gzip
import json
import logging
import math
from collections import Counter
from datetime import datetime, timedelta
from io import BytesIO

from .classify import title_tokens
from .collectors import Client, clean
from .db import EAT, connect, now

log = logging.getLogger(__name__)
PAGE = 'https://data.open-contracting.org/en/publication/130'
YEARS = 3
EVERY_DAYS = 25            # the data is republished monthly
RETRY_DAYS = 1
MAX_UNPACKED = 200 * 1024 * 1024


def parse(content):
    """Awards in one year's file: (key, buyer, title, supplier, amount, date)."""
    out, size = [], 0
    with gzip.open(BytesIO(content), 'rt', encoding='utf-8') as lines:
        for line in lines:
            size += len(line)
            if size > MAX_UNPACKED: raise ValueError('The award file is larger than expected.')
            if not line.strip(): continue
            o = json.loads(line)
            contracts = {c.get('awardID'): c.get('title') for c in o.get('contracts') or []}
            for a in o.get('awards') or []:
                value = a.get('value') or {}
                title = clean(contracts.get(a.get('id')) or a.get('title') or (o.get('tender') or {}).get('title') or '')
                supplier = ', '.join(clean(s.get('name') or '') for s in a.get('suppliers') or [])
                if not title or not supplier or value.get('currency') != 'UGX' or not value.get('amount'): continue
                out.append((f"{o.get('ocid')}/{a.get('id')}", clean((o.get('buyer') or {}).get('name') or ''), title[:300],
                            supplier[:200], int(value['amount']), (a.get('date') or o.get('date') or '')[:10]))
    return out


def due(db, today):
    row = db.execute("SELECT value FROM settings WHERE key='awards_next'").fetchone()
    return not row or row['value'] <= today.isoformat()


def refresh(path, client=None, today=None):
    """Download the last years' awards when due. Never raises; old data stays until new data is in."""
    today = today or datetime.now(EAT).date()
    try:
        with connect(path) as db:
            if not due(db, today): return 0
        own = client or Client()
        total = 0; failed = False
        for year in range(today.year, today.year - YEARS, -1):
            try:
                rows = parse(own.get(f'{PAGE}/download?name={year}.jsonl.gz').content)
            except Exception as exc:       # e.g. no file yet for a new year
                log.warning('Award data %s: %s', year, exc); failed = True
                continue
            if not rows: continue
            with connect(path) as db:
                db.execute('DELETE FROM awards WHERE year=?', (year,))
                db.executemany('INSERT OR REPLACE INTO awards(key,year,buyer,title,supplier,amount,awarded) VALUES (?,?,?,?,?,?,?)',
                               [(k, year, *rest) for k, *rest in rows])
            total += len(rows)
        with connect(path) as db:
            db.execute('DELETE FROM awards WHERE year<=?', (today.year - YEARS,))
            wait = EVERY_DAYS if total else RETRY_DAYS
            db.execute("INSERT OR REPLACE INTO settings VALUES ('awards_next',?)", ((today + timedelta(days=wait)).isoformat(),))
            if total: db.execute("INSERT OR REPLACE INTO settings VALUES ('awards_updated',?)", (now(),))
        log.info('Award data: %s awards read%s', total, ' (some years failed)' if failed else '')
        return total
    except Exception:
        log.exception('Award data failed')
        return 0


GENERIC = set('works services goods various assorted framework contract lot other one two provision procurement proposed new professional exceeding not ministry local government'.split())


def similar(db, title, buyer, limit=6):
    """Past awards sharing the most distinctive words with this title; the same buyer ranks higher."""
    target = title_tokens(title) - GENERIC
    target = {w for w in target if not w.isdigit()}
    if not target: return []
    like = ' OR '.join('title LIKE ?' for _ in target)
    rows = [(r, title_tokens(r['title'])) for r in db.execute(f'SELECT * FROM awards WHERE {like}', [f'%{w}%' for w in target])]
    total = db.execute('SELECT count(*) FROM awards').fetchone()[0]
    seen = Counter(w for _, words in rows for w in words & target)
    weight = {w: math.log((total + 1) / (seen[w] + 1)) for w in target}      # rare words say most
    need = 0.4 * sum(w for word, w in weight.items() if seen[word])     # misspelt or unique words cannot match anything
    same = (buyer or '').strip().lower()
    found = []
    for r, words in rows:
        shared = words & target
        score = sum(weight[w] for w in shared)
        if score < need or (len(shared) < 2 and len(target) > 1): continue
        # A long, unrelated title that happens to contain the words is a weaker match.
        found.append((score * (1.3 if same and r['buyer'].lower() == same else 1) / math.sqrt(1 + len(words - target) / 6), r))
    found.sort(key=lambda x: (x[0], x[1]['awarded']), reverse=True)
    return [dict(title=r['title'], buyer=r['buyer'], supplier=r['supplier'], amount=r['amount'], date=r['awarded']) for _, r in found[:limit]]
