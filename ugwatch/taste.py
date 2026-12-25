"""Learn what you care about from thumbs up / down, saves and tracked bids.

Deliberately simple and explainable: each like or dislike counts for the asset types,
places, organisation and distinctive title words of that notice. A new notice scores by
what it shares with them, and says why. Jobs and everything else are learned separately.
Scores only change the order and the "Picked for you" list: nothing is ever hidden.
"""
from collections import Counter, defaultdict

from .classify import JOB_NOISE, title_tokens

PICK = 0.6                 # needs a couple of things in common, not one shared word
WEIGHTS = {'asset': 1.0, 'org': 0.8, 'word': 0.7, 'place': 0.4}
KEEP = 3                   # strongest reasons counted each way, so long titles do not win
FOLLOWED = ('interested', 'viewed', 'bid', 'won', 'lost')


def _stem(word):
    return word[:-1] if len(word) > 4 and word.endswith('s') and not word.endswith(('ss', 'us', 'is')) else word


def features(r):
    found = {('word', _stem(w)) for w in title_tokens(r['title']) if w not in JOB_NOISE and not w.isdigit()}
    found |= {('asset', a) for a in r['assets']} | {('place', p) for p in r['places']}
    if r['organization']: found.add(('org', r['organization'].strip().lower()))
    return found


def opinion(r):
    """+1 liked, -1 not for me, 0 no opinion. Saving or tracking a notice counts as liking it."""
    return r['vote'] or int(bool(r['saved'] or r['pipeline'] in FOLLOWED))


def learn(records):
    """Weight of every feature in the notices you reacted to, as {pool: {feature: -1..1}}."""
    model = {}
    for pool in (False, True):
        mine = [r for r in records if (r['category'] == 'Job') == pool]
        rated = [(r, opinion(r)) for r in mine if opinion(r)]
        if not rated: continue
        likes, total = defaultdict(int), Counter()
        for r, value in rated:
            for f in features(r): likes[f] += value; total[f] += 1
        # Words found in many notices ("services", "works") say nothing about you.
        seen = Counter(w for r in mine for w in {_stem(w) for w in title_tokens(r['title'])})
        common = max(10, 0.03 * len(mine))
        model[pool] = {f: WEIGHTS[f[0]] * likes[f] / (total[f] + 1) for f in total
                       if likes[f] and not (f[0] == 'word' and seen[f[1]] > common)}
    return model


def _name(feature):
    return feature[1].title() if feature[0] == 'org' else feature[1]


def apply(records):
    """Add r['score'] and r['because'] (what it has in common with things you liked)."""
    model = learn(records)
    for r in records:
        r['score'], r['because'] = 0, []
        weights = model.get(r['category'] == 'Job')
        if not weights: continue
        shared = sorted(((weights[f], f) for f in features(r) if f in weights), key=lambda x: (-x[0], x[1]))
        good = [x for x in shared if x[0] > 0][:KEEP]
        bad = [x for x in shared[::-1] if x[0] < 0][:KEEP]
        r['score'] = round(sum(w for w, _ in good) + sum(w for w, _ in bad), 2)
        whole = {_stem(w): w for w in title_tokens(r['title'])}
        r['because'] = [whole.get(f[1], f[1]) if f[0] == 'word' else _name(f) for _, f in good]
    return records


def summary(records, limit=12):
    """What has been learned, for the settings page."""
    out = {'up': sum(r['vote'] > 0 for r in records), 'down': sum(r['vote'] < 0 for r in records), 'likes': [], 'dislikes': []}
    weights = sorted(((w, _name(f)) for pool in learn(records).values() for f, w in pool.items()), key=lambda x: (-x[0], x[1]))
    out['likes'] = list(dict.fromkeys(n for w, n in weights if w > 0))[:limit]
    out['dislikes'] = list(dict.fromkeys(n for w, n in weights[::-1] if w < 0))[:limit]
    return out
