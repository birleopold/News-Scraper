"""Real sale prices: what assets actually sold for, recorded by you.

No public dataset has these for Uganda, so every price here is one you entered or accepted
(or a winning amount in your tracker). Winning amounts printed in award notices are offered
for you to check and accept; other amounts in adverts are never treated as prices.
"""
import json
import re
from statistics import median

from .classify import ASSET_TYPES, asset_types, title_tokens

ASSETS = [name for name, _ in ASSET_TYPES]
MAX_UGX = 10 ** 13
ENOUGH = 3                 # fewer sales than this give examples, not a typical price
VAGUE = set('used old sale disposal auction lot lots assorted item items obsolete'.split())


def parse_ugx(value):
    """'12,500,000', 'UGX 12.5m' or '800k' as whole shillings; raises ValueError."""
    text = re.sub(r'(?i)ugx|ushs?|shs?\.?|/=|[,\s]', '', str(value))
    m = re.fullmatch(r'(\d+(?:\.\d+)?)(m|million|k)?', text, re.I)
    if not m: raise ValueError('Enter an amount in shillings, e.g. 12,500,000 or 12.5m.')
    amount = round(float(m.group(1)) * {'m': 10 ** 6, 'million': 10 ** 6, 'k': 1000, '': 1}[(m.group(2) or '').lower()])
    if not 0 <= amount <= MAX_UGX: raise ValueError('Amount out of range.')
    return amount


# "Lot 2 (Bank property at Plot 26-28, Masaka): Mr. X at a total cost of UGX 352,163,491".
# The price must follow within the same lot: a missing amount must not borrow the next lot's.
WINNER = re.compile(r'\blot\s*(?:no\.?\s*)?\d{1,3}\s*[(:-]?\s*((?:(?!\blot\s*\d)[^)]){8,160})\)?(?:(?!\blot\s*\d).){0,140}?'
                    r'\b(?:total cost|total price|price|sum|amount) of (?:UGX|Ushs?|Shs)\.?\s?([1-9][\d,]{5,})', re.I | re.S)
AWARD = re.compile(r'best[ -]evaluated[ -]bidder', re.I)
WRITTEN_DATE = re.compile(r'\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d\d')


def from_award_notices(db):
    """Winning amounts stated in disposal award notices that you have not recorded yet."""
    from dateutil import parser
    out = []
    for r in db.execute("SELECT id,title,url,organization,published_at,first_seen,details FROM notices WHERE category='Auction' AND details LIKE '%evaluated%'"):
        try: text = json.loads(r['details']).get('text') or ''
        except ValueError: continue
        if not AWARD.search(r['title']) and not AWARD.search(text[:600]): continue
        day = WRITTEN_DATE.search(text)
        day = parser.parse(day.group(0)).date().isoformat() if day else (r['published_at'] or r['first_seen'])[:10]
        for m in WINNER.finditer(text):
            amount = int(m.group(2).replace(',', ''))
            if db.execute('SELECT 1 FROM sales WHERE notice_id=? AND amount=?', (r['id'], amount)).fetchone(): continue
            out.append(dict(notice_id=r['id'], item=re.sub(r'\s+', ' ', m.group(1)).strip(' :,-'), amount=amount, sold_on=day, seller=r['organization'], notice_url=r['url']))
    return out


def words(text):
    return {w for w in title_tokens(text) if w not in VAGUE}


def load_sales(db):
    """Recorded sales plus winning amounts from the tracker, newest first."""
    out = [dict(r, origin='recorded') for r in db.execute(
        'SELECT s.*,n.title AS notice_title,n.url AS notice_url FROM sales s LEFT JOIN notices n ON n.id=s.notice_id')]
    for r in db.execute("SELECT id,title,url,organization,outcome_amount,deadline,user_deadline,published_at,first_seen FROM notices WHERE outcome_amount>0 AND category!='Job'"):
        kinds = asset_types(r['title'])
        out.append(dict(id=None, notice_id=r['id'], item=r['title'], asset=kinds[0] if kinds else '', amount=r['outcome_amount'], place='', note='',
                        sold_on=(r['user_deadline'] or r['deadline'] or r['published_at'] or r['first_seen'])[:10],
                        seller=r['organization'], notice_title=r['title'], notice_url=r['url'], origin='tracker'))
    return sorted(out, key=lambda s: (s['sold_on'], s['id'] or 0), reverse=True)


def summarise(sales):
    amounts = [s['amount'] for s in sales]
    return dict(count=len(amounts), low=min(amounts), high=max(amounts), typical=round(median(amounts)) if len(amounts) >= ENOUGH else None) if amounts else dict(count=0)


def by_asset(sales):
    groups = {}
    for s in sales: groups.setdefault(s['asset'] or 'Other', []).append(s)
    return sorted((dict(asset=k, **summarise(v)) for k, v in groups.items()), key=lambda g: -g['count'])


def similar(sales, title, assets, skip=None, limit=6):
    """Sales of the same kind of thing: shared words matter most, then the asset type."""
    target = words(title); found = []
    for s in sales:
        if skip and s['notice_id'] == skip: continue
        shared = len(target & words(s['item']))
        if shared: found.append((shared, s))
    if not found: found = [(0, s) for s in sales if s['asset'] in assets and not (skip and s['notice_id'] == skip)]
    found.sort(key=lambda x: -x[0])     # stable: newest first within equal matches
    return [s for _, s in found][:limit]
