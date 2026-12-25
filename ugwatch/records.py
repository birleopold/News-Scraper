"""All notices with their status, facts and duplicates worked out, for the pages and the brief."""
from datetime import datetime

from . import taste
from .db import EAT, connect
from .duplicates import mark_duplicates
from .status import annotate


def load_one(path, notice_id):
    """One notice with its status and facts (no ranking or duplicates), or None. Much quicker than all."""
    with connect(path) as db:
        row = db.execute('SELECT n.*,s.name AS source_name,s.kind AS source_kind FROM notices n JOIN sources s ON n.source_id=s.id WHERE n.id=?',
                         (notice_id,)).fetchone()
    return annotate(dict(row), [], datetime.now(EAT).date()) if row else None


def load_records(path):
    with connect(path) as db:
        records = [dict(r) for r in db.execute(
            'SELECT n.*,s.name AS source_name,s.kind AS source_kind FROM notices n JOIN sources s ON n.source_id=s.id '
            'ORDER BY n.published_at IS NULL,n.published_at DESC,n.first_seen DESC,n.id DESC')]
        terms = [r['term'] for r in db.execute('SELECT term FROM watchwords')]
        job_terms = [r['term'] for r in db.execute('SELECT term FROM job_words')]
    today = datetime.now(EAT).date()
    return mark_duplicates(taste.apply([annotate(r, terms, today, job_terms) for r in records]))
