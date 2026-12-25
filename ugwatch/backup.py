"""Backups: made while the app runs, checked, copied to a second folder, and brought back.

A backup is one SQLite file plus the adverts you added, in an `adverts` folder beside it.
Settings about backups live in data/backup.json, not in the database, so they still work
when the database is damaged and are not replaced when an older backup is brought back.
"""
import json
import logging
import os
import platform
import re
import shutil
import sqlite3
import struct
import threading
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

log = logging.getLogger(__name__)
AUTO_PREFIX = 'uganda_watch_auto_'
BEFORE_PREFIX = 'uganda_watch_before_'     # safety copies made before a restore or an update
KEEP_AUTO = 14
AUTO_EVERY_HOURS = 20
RETRY_SECONDS = 3600
SYNC_SECONDS = 300
SECOND_NAME = 'Uganda Business Watch'
FILE_NAME = re.compile(r'uganda_watch[\w.-]*\.sqlite3')
STAMP = re.compile(r'(\d{8}_\d{6})')
LOCK = threading.RLock()                   # one backup, copy or restore at a time
_next_try = {}


class BackupError(Exception):
    """A plain message for the user."""


# --- settings kept beside the database -------------------------------------------------

def _config_file(database): return Path(database).parent / 'backup.json'


def config(database):
    try: data = json.loads(_config_file(database).read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}
    return data if isinstance(data, dict) else {}


def configure(database, **changes):
    """Update settings; None removes one."""
    with LOCK:
        data = {**config(database), **changes}
        data = {k: v for k, v in data.items() if v is not None}
        file = _config_file(database); part = file.with_suffix('.part')
        part.write_text(json.dumps(data, indent=1), encoding='utf-8')
        os.replace(part, file)


# --- reading and checking ----------------------------------------------------------------

def _open(path):
    """Read-only, leaving no extra files beside a backup (which may be on a read-only disk)."""
    path = Path(path).resolve()
    wal = path.with_name(path.name + '-wal')
    alone = not (wal.exists() and wal.stat().st_size)
    # Four slashes for a network folder (//server/share); as_uri() would name a host, which SQLite refuses.
    name = path.as_posix()
    uri = ('file://' if name.startswith('/') else 'file:///') + quote(name, safe='/:')
    return sqlite3.connect(uri + ('?immutable=1' if alone else '?mode=ro'), uri=True, timeout=30)


def check(path, full=True):
    """'ok', 'damaged', 'empty' (no records table) or 'missing'. Other errors, such as a locked
    file, are raised: they do not mean the data is bad."""
    path = Path(path)
    if not path.is_file(): return 'missing'
    try:
        with closing(_open(path)) as db:
            if db.execute('PRAGMA ' + ('integrity_check' if full else 'quick_check')).fetchone()[0] != 'ok': return 'damaged'
            return 'ok' if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notices'").fetchone() else 'empty'
    except sqlite3.OperationalError: raise
    except sqlite3.DatabaseError: return 'damaged'


def stamp_of(path):
    """When a backup was made: from its name, because copying can change a file's own date."""
    m = STAMP.search(path.name)
    try: return datetime.strptime(m.group(1), '%Y%m%d_%H%M%S') if m else datetime.fromtimestamp(path.stat().st_mtime)
    except ValueError: return datetime.fromtimestamp(path.stat().st_mtime)


def age_order(path):
    """Sort key: the time in the name, then the fraction of a second after it."""
    return stamp_of(path), STAMP.split(path.name)[-1]


def describe(path):
    """Date and contents of one backup, so you can tell them apart; None when unreadable."""
    try:
        with closing(_open(path)) as db:
            columns = {r[1] for r in db.execute('PRAGMA table_info(notices)')}
            mine = "saved=1 OR notes!=''" + (" OR pipeline!=''" if 'pipeline' in columns else '')
            total, yours = db.execute(f'SELECT count(*),coalesce(sum({mine}),0) FROM notices').fetchone()
    except sqlite3.Error: return None
    kind = 'daily' if path.name.startswith(AUTO_PREFIX) else 'before' if path.name.startswith(BEFORE_PREFIX) else 'manual'
    return dict(path=str(path), name=path.name, made=stamp_of(path).isoformat(timespec='seconds'), kind=kind, records=total, yours=yours)


def find(folder, limit=30):
    """Backups in a folder or up to two folders below it (a USB drive, or an old data folder)."""
    folder = Path(folder)
    if not folder.is_dir(): raise BackupError('That folder was not found. Check that the drive is connected.')
    files = {f for pattern in ('uganda_watch*.sqlite3', '*/uganda_watch*.sqlite3', '*/*/uganda_watch*.sqlite3') for f in folder.glob(pattern)}
    newest = sorted(files, key=age_order, reverse=True)[:limit]
    return [d for d in map(describe, newest) if d]


# --- making backups ------------------------------------------------------------------------

def _mirror(source, target):
    """Copy adverts not yet in `target`. They never change once saved, so new ones are enough."""
    if not source.is_dir(): return
    for f in source.iterdir():
        if f.suffix not in ('.jpg', '.pdf', '.txt') or (target / f.name).exists(): continue
        target.mkdir(exist_ok=True)
        part = target / (f.name + '.part')
        shutil.copy2(f, part); os.replace(part, target / f.name)


def make_backup(database, auto=False, before=''):
    """Copy the live database with SQLite's backup API (safe while the app is running), check
    the copy, and only then give it its name. Adverts you added are copied beside it."""
    database = Path(database)
    folder = database.parent / 'backups'
    folder.mkdir(exist_ok=True)
    prefix = AUTO_PREFIX if auto else f'{BEFORE_PREFIX}{before}_' if before else 'uganda_watch_'
    target = folder / f'{prefix}{datetime.now():%Y%m%d_%H%M%S_%f}.sqlite3'
    part = target.with_suffix('.part')
    with LOCK:
        try:
            # sqlite3's context manager only commits; close explicitly so Windows releases the files.
            with closing(sqlite3.connect(database, timeout=30)) as src, closing(sqlite3.connect(part)) as dst:
                src.backup(dst)
                dst.execute('PRAGMA journal_mode=DELETE')      # one self-contained file
            if check(part) != 'ok': raise BackupError('The database did not pass its check, so this backup was not kept. Your earlier backups are untouched.')
            os.replace(part, target)
        finally:
            for f in (part, *folder.glob(part.name + '-*')): f.unlink(missing_ok=True)
        _mirror(database.parent / 'adverts', folder / 'adverts')
    return target


def auto_backups(database):
    folder = Path(database).parent / 'backups'
    return sorted(folder.glob(AUTO_PREFIX + '*.sqlite3')) if folder.exists() else []


def maybe_auto_backup(database, keep=KEEP_AUTO, every_hours=AUTO_EVERY_HOURS):
    """Back up if the newest automatic backup is old enough, then prune old automatic ones.

    Other backups are never pruned, and nothing is pruned when the new one fails its check.
    Never raises: a failed backup must not break fetching. Returns the new path or None."""
    try:
        with LOCK:
            existing = auto_backups(database)
            if existing and time.time() - existing[-1].stat().st_mtime < every_hours * 3600: return None
            target = make_backup(database, auto=True)
            for old in auto_backups(database)[:-keep]: old.unlink()
            configure(database, error=None)
        log.info('Automatic backup saved: %s', target)
        return target
    except Exception as exc:
        log.exception('Automatic backup failed')
        try: configure(database, error=str(exc) if isinstance(exc, BackupError) else f'The last backup could not be saved: {exc}')
        except OSError: pass                                   # e.g. the disk is full
        return None


def keep_safe(database):
    """Called every 30 seconds while the app runs. It does not depend on a clock time or on
    fetching: a computer that was off catches up soon after it starts."""
    now = time.monotonic(); key = str(database)
    if now >= _next_try.get(key, 0):
        maybe_auto_backup(database)
        _next_try[key] = now + (RETRY_SECONDS if config(database).get('error') else 60)
    if now >= _next_try.get(key + '|second', 0):
        copy_to_second(database)
        _next_try[key + '|second'] = now + SYNC_SECONDS


# --- the second folder ------------------------------------------------------------------------

def second_folder(database):
    """This computer's own subfolder, so two computers sharing one drive never mix backups."""
    base = config(database).get('folder')
    return Path(base) / SECOND_NAME / (re.sub(r'[^\w-]+', '-', platform.node()) or 'computer') if base else None


def copy_to_second(database, keep=KEEP_AUTO):
    """Copy the newest backup to your second folder. A missing drive is normal: the copy is made
    when it is back. Never raises. Returns 'off', 'waiting', 'ok' or 'failed'."""
    settings = config(database)
    if not settings.get('folder'): return 'off'
    try:
        if not Path(settings['folder']).is_dir(): return 'waiting'
        with LOCK:
            local = Path(database).parent / 'backups'
            files = [f for f in local.glob('uganda_watch*.sqlite3') if not f.name.startswith(BEFORE_PREFIX)]
            if not files: return 'waiting'
            newest = max(files, key=age_order)
            target = second_folder(database); target.mkdir(parents=True, exist_ok=True)
            _mirror(local / 'adverts', target / 'adverts')
            if not (target / newest.name).exists():
                part = target / (newest.name + '.part')
                shutil.copy2(newest, part)
                if check(part) != 'ok': part.unlink(); raise BackupError('The copy did not pass its check.')
                os.replace(part, target / newest.name)
                for old in sorted(target.glob(AUTO_PREFIX + '*.sqlite3'))[:-keep]: old.unlink()
                log.info('Backup copied to %s', target)
            if settings.get('copied') != newest.name or settings.get('copy_error'):
                configure(database, copied=newest.name, copied_at=datetime.now().isoformat(timespec='seconds'), copy_error=None)
        return 'ok'
    except Exception as exc:
        log.warning('Copying the backup to the second folder failed: %s', exc)
        try: configure(database, copy_error=f'The last copy to your second folder failed: {exc}')
        except OSError: pass
        return 'failed'


def _disk(path):
    """The physical disk number behind a drive letter (Windows); None when unknown."""
    drive = os.path.splitdrive(os.path.abspath(path))[0]
    if os.name != 'nt' or not re.fullmatch(r'[A-Za-z]:', drive): return None
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32')
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW('\\\\.\\' + drive, 0, 3, None, 3, 0, None)     # asks for no access, so needs no rights
    if handle in (None, ctypes.c_void_p(-1).value): return None
    try:
        out = ctypes.create_string_buffer(12); size = wintypes.DWORD()
        if not kernel.DeviceIoControl(handle, 0x2D1080, None, 0, out, 12, ctypes.byref(size), None): return None
        return struct.unpack('III', out.raw)[:2]
    finally: kernel.CloseHandle(handle)


def online_folder():
    """This computer's OneDrive folder, if it has one: files there are also kept online."""
    path = os.environ.get('OneDrive')
    return path if path and Path(path).is_dir() else None


def same_disk(database, folder):
    """True when the second folder would be lost together with the main disk."""
    online = online_folder()
    if online and Path(folder).resolve().is_relative_to(Path(online).resolve()): return False
    here = _disk(database)
    return here is not None and here == _disk(folder)


def set_second(database, folder):
    folder = str(folder or '').strip().strip('"')
    if folder:
        path = Path(folder)
        if not path.is_absolute(): raise BackupError('Give the full folder, for example E:\\Backups.')
        if not path.is_dir(): raise BackupError('That folder was not found. Create it first, or check that the drive is connected.')
        if path.resolve().is_relative_to(Path(database).resolve().parent): raise BackupError('Choose a folder outside the app’s own data folder.')
    configure(database, folder=folder or None, copied=None, copied_at=None, copy_error=None)
    return copy_to_second(database)


def status(database):
    settings = config(database); folder = settings.get('folder')
    local = Path(database).parent / 'backups'
    return dict(data_folder=str(Path(database).resolve().parent), backups=find(local) if local.is_dir() else [], error=settings.get('error'),
                notice=settings.get('notice'), folder=folder or '', connected=bool(folder) and Path(folder).is_dir(),
                same_disk=bool(folder) and same_disk(database, folder), copied_at=settings.get('copied_at'), copy_error=settings.get('copy_error'),
                online_folder=online_folder())


# --- bringing data back --------------------------------------------------------------------------

def version_tuple(text): return tuple(int(n) for n in re.findall(r'\d+', text or '')[:3])


def _saved_version(path):
    try:
        with closing(_open(path)) as db:
            row = db.execute("SELECT value FROM settings WHERE key='app_version'").fetchone()
        return row[0] if row else ''
    except sqlite3.Error: return ''


def _copy_over(source, database):
    with closing(_open(source)) as src, closing(sqlite3.connect(database, timeout=30)) as dst: src.backup(dst)


def restore(database, source, prepare, version):
    """Replace the current data with a backup. The current data is backed up first, and comes
    back by itself if anything goes wrong. `prepare` brings an older backup up to date."""
    source = Path(source)
    if not FILE_NAME.fullmatch(source.name) or not source.is_file(): raise BackupError('That backup was not found. Check that the drive is connected.')
    if source.resolve() == Path(database).resolve(): raise BackupError('That is the database in use now.')
    if check(source) != 'ok': raise BackupError('That backup is damaged. Choose another one.')
    if version_tuple(_saved_version(source)) > version_tuple(version): raise BackupError('That backup was made by a newer version of the app. Install the newest version first.')
    with LOCK:
        with closing(sqlite3.connect(database, timeout=30)) as db:
            if db.execute("SELECT 1 FROM runs WHERE state='running'").fetchone(): raise BackupError('A fetch is running. Wait until it finishes, then try again.')
        safety = make_backup(database, before='restore')
        try:
            _copy_over(source, database)
            prepare(database)
            with closing(sqlite3.connect(database, timeout=30)) as db:
                # A backup taken during a fetch must not look as if that fetch is still going.
                db.execute("UPDATE runs SET state='interrupted',message='Interrupted: this backup was made during the fetch.' WHERE state='running'")
                db.commit()
                total = db.execute('SELECT count(*) FROM notices').fetchone()[0]
        except Exception:
            log.exception('Bringing back %s failed; returning to the data before it', source)
            _copy_over(safety, database); prepare(database)
            raise BackupError('That backup could not be used. Your data is as it was before.') from None
        _mirror(source.parent / 'adverts', Path(database).parent / 'adverts')
        make_backup(database, auto=True)      # so the newest backup is this data, not what it replaced
    log.info('Data brought back from %s (%s records); before that saved as %s', source, total, safety)
    return dict(records=total, safety=safety.name)


def recover(database):
    """At start-up, before anything opens the database: if it is damaged, empty or gone, set it
    aside (never delete it) and use the newest good backup. Returns the notice shown, or None."""
    database = Path(database)
    state = check(database, full=False)
    if state == 'ok': return None
    candidates = [f for folder in (database.parent / 'backups', second_folder(database)) if folder and folder.is_dir()
                  for f in folder.glob('uganda_watch*.sqlite3') if not f.name.startswith(BEFORE_PREFIX + 'restore')]
    if state != 'damaged' and not candidates: return None            # simply a new installation
    if database.exists():
        aside = database.parent / f'damaged_{datetime.now():%Y%m%d_%H%M%S}'; aside.mkdir()
        # The -wal file goes with it: left behind, it would be applied to the restored copy.
        for f in [database, *database.parent.glob(database.name + '-*')]: os.replace(f, aside / f.name)
        kept = f' The old file is kept in {aside}.'
    else:
        for f in database.parent.glob(database.name + '-*'): f.unlink()
        kept = ''
    good = next((f for f in sorted(candidates, key=age_order, reverse=True) if check(f) == 'ok'), None)
    what = 'was damaged' if state == 'damaged' else 'was missing or empty'
    if good:
        part = database.with_suffix('.part')
        shutil.copy2(good, part); os.replace(part, database)
        _mirror(good.parent / 'adverts', database.parent / 'adverts')
        notice = f'Your database {what}, so the backup from {stamp_of(good):%d %b %Y, %H:%M} was brought back. Anything you added after that is missing.{kept}'
    else:
        notice = f'Your database {what} and no good backup was found, so the app started again with an empty one.{kept} Do not delete it: the data may be recoverable.'
    configure(database, notice=notice)
    log.error(notice)
    return notice


def before_update(database, version):
    """Keep a copy of the data before a new version changes the database's layout."""
    if check(database, full=False) == 'ok' and _saved_version(database) != version: return make_backup(database, before='update')
