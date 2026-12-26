"""The daily brief: the few things worth attention today, disposals first.

Everything shown carries the reason it is there. Anything saved stays in "your dates";
anything dismissed (marked read) never comes back. What did not fit is counted, not hidden.
"""
from datetime import date, timedelta

from .classify import title_tokens
from .taste import PICK

TOP = 5
SOON = 7
ENOUGH_VOTES = 10       # until then, a few notices are offered for rating
ASK_RESULT_DAYS = 30


def _plural(n, one, many=None):
    return f'{n} {one if n == 1 else many or one + "s"}'


def _when(days):
    return 'today' if days == 0 else 'tomorrow' if days == 1 else f'in {days} days'


def _why(r, new):
    """Short reasons, most useful first."""
    out = []
    left = r['days_left']
    if left is not None and left >= 0:
        out.append(f'Closes {_when(left)}' + (' (date to confirm)' if r['status'] == 'Needs review' else ''))
    if new: out.append('New')
    found = r['matches'] or r['job_matches']
    if found: out.append('Matches ' + ', '.join(found[:3]))
    if r['because'] and r['score'] >= PICK and not r['vote']: out.append('Like ' + ', '.join(r['because'][:2]))
    return out


def one_per_title(items):
    """Five "Invitation for prequalification of providers" are one pick, not five."""
    seen, out = set(), []
    for r in items:
        words = title_tokens(r['title'])
        if words and words in seen: continue
        seen.add(words); out.append(r)
    return out


def build_brief(records, sources, settings, today, priced=frozenset()):
    """`priced`: ids of notices that already have a recorded sale price."""
    yesterday = (today - timedelta(days=1)).isoformat()
    is_new = lambda r: r['first_seen'][:10] >= yesterday
    live = [r for r in records if r['current'] and not r['read'] and r['vote'] >= 0 and not r.get('duplicate_of')]
    far = 10 ** 6

    assets = {a for a in settings.get('alert_assets', '').split(',') if a}
    places = {p for p in settings.get('alert_places', '').split(',') if p}
    wanted = lambda r: (not assets or not r['assets'] or assets & set(r['assets'])) and \
                       (not places or not r['places'] or places & set(r['places']))
    # News stories about auctions are not sales; they stay on the Disposals page.
    sales = [r for r in live if r['category'] == 'Auction' and r['source_kind'] != 'search' and wanted(r)]
    # Closing within a week first, then what you like, then what is new, then by date.
    left = lambda r: r['days_left'] if r['days_left'] is not None else far
    sales.sort(key=lambda r: (left(r) > SOON, -r['score'], not is_new(r), left(r)))

    def dates(r):
        facts = r['facts']
        for kind, value in (('Viewing', facts.get('viewing')), ('Auction', facts.get('auction_date')), ('Closes', r['effective_deadline'])):
            if value:
                days = (date.fromisoformat(value[:10]) - today).days
                if 0 <= days <= SOON: yield days, f'{kind} {_when(days)}'
    mine = []
    for r in records:
        if (r['saved'] or r['pipeline'] in ('interested', 'viewed', 'bid')) and not r.get('duplicate_of'):
            coming = sorted(dates(r))
            if coming: mine.append((coming[0][0], dict(r, why=[text for _, text in coming])))
    mine = [r for _, r in sorted(mine, key=lambda x: x[0])]

    used = {r['id'] for r in sales[:TOP]} | {r['id'] for r in mine}
    tenders = [r for r in live if r['category'] not in ('Auction', 'Job') and r['id'] not in used]
    # Your keywords, plus things that share enough with what you gave a thumbs up.
    learned = lambda r: r['score'] >= PICK and not r['vote'] and not r['saved']
    rank = lambda r: (-(len(r['matches'] or r['job_matches']) + r['score']), left(r))
    matched = sorted([r for r in tenders if (r['matches'] or learned(r)) and (is_new(r) or left(r) <= SOON)], key=rank) + \
        sorted([r for r in live if (r['job_matches'] or learned(r)) and is_new(r)], key=rank)
    matched = one_per_title(matched)
    used |= {r['id'] for r in matched[:TOP]}
    closing = sorted([r for r in tenders if r['status'] in ('Upcoming', 'Due today') and left(r) <= SOON and r['id'] not in used], key=left)

    # Until there are enough opinions, offer a small daily mix to rate; it changes every day.
    samples = []
    if sum(bool(r['vote']) for r in records) < ENOUGH_VOTES and len(matched) < TOP:
        mix = lambda r: (r['id'] * 7919 + today.toordinal() * 31) % 9973
        fresh_ones = [r for r in live if is_new(r) and r['category'] != 'Auction' and not r['vote'] and not r['saved'] and r['id'] not in used]
        for jobs, count in ((False, 3), (True, 2)):
            samples += [dict(r, why=['Rate this']) for r in sorted((r for r in fresh_ones if (r['category'] == 'Job') == jobs), key=mix)[:count]]
        samples = samples[:TOP - len(matched)]
        used |= {r['id'] for r in samples}

    # Followed sales that closed lately: finding out the price is what makes future bids smarter.
    closed = [dict(r, why=[f"Closed {-r['days_left']} day{'s' if r['days_left'] != -1 else ''} ago"]) for r in records
              if r['category'] == 'Auction' and (r['saved'] or r['pipeline']) and not r['outcome_amount'] and r['id'] not in priced
              and r['days_left'] is not None and -ASK_RESULT_DAYS <= r['days_left'] < 0 and not r.get('duplicate_of')]
    closed.sort(key=lambda r: -r['days_left'])

    def section(key, title, items, empty, view, total=None):
        total = len(items) if total is None else total
        shown = [r if 'why' in r else dict(r, why=_why(r, is_new(r))) for r in items[:TOP]]
        return dict(key=key, title=title, items=shown, more=total - len(shown), empty=empty, view=view)

    sections = [
        section('disposals', 'Disposals & auctions', sales, 'No open disposals right now.', 'disposals'),
        section('dates', 'Your dates this week', mine, 'Nothing you saved or track has a date this week. Tap ☆ on anything to follow it.', 'saved'),
        section('matches', 'Picked for you' if matched or not samples else 'Teach it what you like', matched + samples, 'Nothing new like the things you chose. Use 👍 and 👎 on any notice or job and picks appear here.', 'foryou', len(matched) + len(samples)),
        section('closing', 'Tenders closing this week', closing, 'No confirmed tender deadlines in the next 7 days.', 'all'),
    ]
    if closed: sections.append(section('results', 'What did these sell for?', closed, '', 'saved'))
    # Only sources that used to work and have now failed for a while; known gaps are old news.
    broken = [s['name'] for s in sources if s['enabled'] and s['status'] in ('Needs attention', 'Not reachable') and s['last_good_at'] and s['fail_streak'] >= 3]

    fresh = sum(map(is_new, sales)); soon = sum(left(r) <= SOON for r in sales)
    bits = []
    if fresh: bits.append(_plural(fresh, 'new disposal'))
    if soon: bits.append(f"{_plural(soon, 'disposal')} closing this week")
    if mine: bits.append(f"{_plural(len(mine), 'item')} you follow with a date this week")
    if matched: bits.append(_plural(len(matched), 'match for you', 'matches for you'))
    if closing: bits.append(f"{_plural(len(closing), 'tender')} closing this week")
    headline = ', '.join(bits).capitalize() if bits else 'Nothing needs you today'
    return dict(date=today.isoformat(), headline=headline + '.', urgent=bool(fresh or soon or mine or matched), sections=sections, broken=broken)
