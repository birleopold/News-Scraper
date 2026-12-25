"""Tell you when a newer version is published. Asks GitHub once a week; sends nothing about you
and never downloads or installs anything by itself."""
import logging
import re
from datetime import datetime, timedelta

import requests

from . import __version__
from .backup import version_tuple
from .db import EAT, connect

log = logging.getLogger(__name__)
API = 'https://api.github.com/repos/birleopold/News-Scraper/releases/latest'
PAGE = 'https://github.com/birleopold/News-Scraper/releases/latest'
EVERY_DAYS = 7


def check_for_update(path, get=requests.get, today=None):
    """Remember the newest version when a check is due. Never raises; offline means try tomorrow."""
    try:
        today = today or datetime.now(EAT).date()
        with connect(path) as db:
            row = db.execute("SELECT value FROM settings WHERE key='update_next'").fetchone()
            if row and row['value'] > today.isoformat(): return
            # Recorded first, so a failure is not repeated every 30 seconds.
            db.execute("INSERT OR REPLACE INTO settings VALUES ('update_next',?)", ((today + timedelta(days=1)).isoformat(),))
        reply = get(API, timeout=15, headers={'User-Agent': 'UgandaBusinessWatch', 'Accept': 'application/vnd.github+json'})
        reply.raise_for_status()
        tag = str(reply.json().get('tag_name') or '')
        if not re.fullmatch(r'v\d{1,4}\.\d{1,4}\.\d{1,4}', tag): return
        with connect(path) as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES ('latest_version',?)", (tag[1:],))
            db.execute("INSERT OR REPLACE INTO settings VALUES ('update_next',?)", ((today + timedelta(days=EVERY_DAYS)).isoformat(),))
    except Exception as exc:
        log.info('Could not check for a newer version: %s', exc)


def newer(settings):
    """The newer version number, or '' when this one is current."""
    latest = settings.get('latest_version', '')
    return latest if version_tuple(latest) > version_tuple(__version__) else ''
