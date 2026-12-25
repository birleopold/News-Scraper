"""Real sale prices: what assets actually sold for, recorded by you.

No public source publishes these for Uganda, so every price here is one you entered (or a
winning amount in your tracker). Amounts printed in adverts are never counted as prices.
"""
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
