"""The "Can I bid?" card: what you need to know before bidding on a disposal.

Each answer comes from you, the advert, or (contacts only) an earlier notice by the same
seller, and says which. Whatever is not known is listed as a question for the seller;
nothing is guessed.
"""
import json
import re
from datetime import date

from .collectors import clean
from .enrich import MONEY

QUESTIONS = (
    ('closes', 'Closing date', 'What are the closing date and time for bids?'),
    ('viewing', 'Viewing', 'When and where can the items be inspected?'),
    ('deposit', 'Deposit / bid security', 'How much is the deposit or bid security, and how is it paid?'),
    ('fee', 'Fee for bid documents', 'Is there a fee for the bidding documents, and how much?'),
    ('documents', 'Papers you need', 'Which documents must a bidder attach (ID, TIN, trading licence or others)?'),
    ('payment', 'Paying if you win', 'How soon must the winner pay in full and collect the items?'),
    ('contact', 'Contact', ''),
)
KEYS = {key for key, _, _ in QUESTIONS}
PAPERS = (
    ('National ID', r'national (?:id\b|identity|identification)|copy of (?:an? )?(?:valid )?id\b|identity card'),
    ('Passport', r'\bpassport\b(?! ?-?(?:size|photo))'), ('Passport photos', r'passport ?-?(?:size|photo)'),
    ('TIN certificate', r'\btin\b|tax(?:payer)? identification'), ('Tax clearance', r'(?:income )?tax clearance'),
    ('Trading licence', r'trading licen[cs]e'), ('Certificate of incorporation / registration', r'certificate of (?:incorporation|registration)'),
    ('Power of attorney', r'powers? of attorney'), ('Bank statement', r'bank statements?'), ('Completed bid form', r'\bbid(?:ding)? forms?\b'),
)
PHONE = re.compile(r'(?<![\d/-])(?:\+?\(?256\)?[\s-]*0?|0)([2347]\d{1,2})[\s-]?(\d{3})[\s-]?(\d{3,4})(?!\d)')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
ACCOUNT = re.compile(r'(?:account|a/c|\btin\b|\bfax)\s*(?:no\.?|number)?[^.;,]{0,25}$', re.I)
PERCENT = r'\d{1,3}(?:\.\d+)?\s?(?:%|per ?cent)'
NEAR_SELLER = 1500         # one newspaper page holds several adverts: stay close to the seller's name


def quote(text, start, end, before=40, after=110):
    """A short passage from the advert, cut at word boundaries."""
    a, b = max(0, start - before), min(len(text), end + after)
    if a: a = text.find(' ', a, start) + 1 or start
    if b < len(text): b = max(text.rfind(' ', end, b), end)
    return ('… ' if a else '') + text[a:b].strip() + (' …' if b < len(text) else '')


def phones(text):
    out = []
    for m in PHONE.finditer(text):
        digits = ''.join(m.groups())
        if len(digits) == 9 and not ACCOUNT.search(text[:m.start()]):
            out.append('0' + digits[:3] + ' ' + digits[3:6] + ' ' + digits[6:])
    return list(dict.fromkeys(out))[:4]


def contacts(text):
    emails = list(dict.fromkeys(e.lower().rstrip('.') for e in EMAIL.findall(text)))[:2]
    return ', '.join(phones(text) + emails)


def _money_near(text, label):
    """(answer, quote) for an amount or percentage stated just after a label."""
    for m in re.finditer(label, text, re.I):
        found = re.search(MONEY.pattern + '|' + PERCENT, text[m.start():m.end() + 110], re.I)
        if not found: continue
        end = m.start() + found.end()
        value = 'UGX ' + format(int(float(found.group(1).replace(',', ''))), ',') if found.group(1) else found.group(0)
        return value, quote(text, m.start(), end)
    return None


def from_advert(text):
    """{key: (answer, quote)} for whatever the advert's own words state."""
    out = {}
    # "Bidding documents may be inspected at ..." is about papers, not the items for sale.
    viewing = next((m for m in re.finditer(r'\bview(?:ed|ing)\b|\binspect(?:ed|ion)\b', text, re.I)
                    if not re.search(r'documents?\b[^;]{0,45}$', text[:m.start()], re.I)), None)
    if viewing: out['viewing'] = ('See what the advert says', quote(text, viewing.start(), viewing.end(), 60, 190))
    deposit = _money_near(text, r'bid security|security deposit|\bdeposit(?! (?:the|your|bids?|slips?)\b)|commitment fee')
    if deposit: out['deposit'] = deposit
    fee = _money_near(text, r'non-?\s?refundable|(?:purchase|cost|price) of (?:the |a )?bid(?:ding)? (?:documents?|forms?)|(?:document|bid|participation|registration) fee')
    if fee: out['fee'] = fee
    papers = [name for name, rx in PAPERS if re.search(rx, text, re.I)]
    if papers: out['documents'] = (', '.join(papers) + ' (mentioned in the advert)', '')
    pay = re.search(r'\b(?:pay(?:ment)?|balance|paid)\b[^.;]{0,90}?\b(?:within|immediately|same day)\b[^.;]{0,60}', text, re.I)
    if pay: out['payment'] = ('See what the advert says', quote(text, pay.start(), pay.end(), 30, 20))
    who = contacts(text)
    if who: out['contact'] = (who, '')
    return out


def _seller_key(name):
    """The first words of a seller's name, distinctive enough to find it in other adverts."""
    words = re.findall(r"[\w']+", name or '')[:3]
    return ' '.join(words) if len(words) >= 2 and len(' '.join(words)) >= 10 else ''


def earlier_notice(db, notice_id, seller):
    """What another notice prints beside this seller's name, newest first: (answers, title, date)."""
    key = _seller_key(seller)
    if not key: return None
    rows = db.execute("SELECT id,title,published_at,first_seen,details FROM notices WHERE id!=? AND details LIKE ? "
                      "ORDER BY coalesce(published_at,first_seen) DESC LIMIT 20", (notice_id, f'%{key}%')).fetchall()
    for row in rows:
        try: text = json.loads(row['details']).get('text') or ''
        except ValueError: continue
        at = text.lower().find(key.lower())
        end = text.find(' ', at + NEAR_SELLER)           # never cut an email or number in half
        found = from_advert(text[at:end if end > 0 else None]) if at >= 0 else {}
        if 'contact' in found: return found, row['title'], (row['published_at'] or row['first_seen'])[:10]
    return None


def _day(value):
    return date.fromisoformat(value[:10]).strftime('%d %b %Y').lstrip('0')


def build_card(db, r):
    """The card for one annotated notice `r` (see records.load_records)."""
    row = db.execute('SELECT details,bid_info,title,excerpt FROM notices WHERE id=?', (r['id'],)).fetchone()
    try: text = json.loads(row['details'] or '{}').get('text') or ''
    except ValueError: text = ''
    mine = json.loads(row['bid_info'] or '{}')
    stated = from_advert(clean((row['excerpt'] or '') + ' . ' + text))
    facts = r['facts']
    if facts.get('viewing'): stated['viewing'] = (_day(facts['viewing']), stated.get('viewing', ('', ''))[1])
    if facts.get('bid_security') and 'deposit' not in stated: stated['deposit'] = (f"UGX {facts['bid_security']:,}", '')
    if r['effective_deadline']:
        sure = r['status'] != 'Needs review'
        stated['closes'] = (_day(r['effective_deadline']) + ('' if sure else ' (to confirm)'), '')
    known = earlier_notice(db, r['id'], r['organization']) if r['source_kind'] != 'search' else None
    rows = []
    for key, label, ask in QUESTIONS:
        item = dict(key=key, label=label, ask=ask, answer='', quote='', origin='')
        if mine.get(key): item.update(answer=mine[key], origin='you')
        elif key in stated: item.update(answer=stated[key][0], quote=stated[key][1], origin='advert')
        elif known and key in ('deposit', 'fee') and key in known[0]:
            # A hint about this seller's habits, never an answer about this sale.
            item['quote'] = f'Last time ({_day(known[2])}) this seller asked for {known[0][key][0]}. It may differ now.'
        elif known and key == 'contact':
            item.update(answer=known[0]['contact'][0], origin='earlier', quote=f'From this seller’s earlier notice “{known[1][:90]}” ({_day(known[2])}). Check it is still right.')
        rows.append(item)
    missing = [i['ask'] for i in rows if not i['answer'] and i['ask']]
    if r['effective_deadline'] and r['status'] == 'Needs review' and not mine.get('closes'):
        missing.insert(0, f"Is the closing date {_day(r['effective_deadline'])}, and at what time?")
    message = ''
    if missing and r['current'] and r['source_kind'] != 'search':     # no letters about news stories or closed sales
        message = (f"Hello, I am interested in: {r['title']}" + (f" (ref. {r['reference']})" if r['reference'] else '') + '.\n\nPlease could you tell me:\n'
                   + '\n'.join(f'{n}. {q}' for n, q in enumerate(missing, 1)) + '\n\nThank you.')
    return dict(rows=rows, known=sum(bool(i['answer']) for i in rows), total=len(rows), message=message)
