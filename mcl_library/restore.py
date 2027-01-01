"""Restore a library from a backup made by ``mcl_library backup`` into a NEW file (R15). Standard library only.

The checks and the way to publish are the ones of backup() (mcl_library/exchange.py), plus the reference check of
code/restore_db.py. A gzip archive of code/backup_db.py is first turned into a file by code/restore_db.py.
"""
import os, re, sqlite3, stat
from pathlib import Path

from . import exchange as ex
from . import library as lib
from . import quiet
from .exchange import ExchangeError, dbi

_WHAT = 'restored library'
_SHA = re.compile(r'[0-9a-f]{64}')


def _expected(given):
    """One sha256 (any case) or None. ``given`` may be the list argparse collects."""
    if isinstance(given, (list, tuple)):
        if len(given) > 1:
            raise ExchangeError('--sha256 was given more than once; give only the one printed by backup')
        given = given[0] if given else None
    if given is None:
        return None
    if not isinstance(given, str) or not _SHA.fullmatch(given.lower()):
        raise ExchangeError('--sha256 must be the 64 hexadecimal characters printed by backup')
    return given.lower()


def _check_source(src):
    try:
        st = os.lstat(src)
    except OSError:
        raise ExchangeError('backup not found') from None
    if ex._is_link(src, st) or not stat.S_ISREG(st.st_mode):
        raise ExchangeError('the backup must be a regular file (links are not followed)')
    try:
        with open(src, 'rb') as f:
            if f.read(2) == b'\x1f\x8b':
                raise ExchangeError('this is a gzip archive: restore it with code/restore_db.py and the db_sha256 of its manifest')
        dbi.read_header(src)
    except (dbi.IdentityError, OSError) as e:
        raise ExchangeError(f'the backup is not usable: {e if isinstance(e, dbi.IdentityError) else type(e).__name__}') from None
    for suffix in ('-wal', '-journal'):
        try:
            pending = os.lstat(str(src) + suffix).st_size > 0
        except OSError:
            pending = False
        if pending:
            raise ExchangeError(f'the backup has a non-empty {suffix} file next to it: it is not a self-contained copy')


def _examine(c):
    """(identity, problems) of the database behind ``c``."""
    if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        return None, ['integrity_check is not ok']
    problems = ['not compatible with the MCL library profile of its version: ' + p for p in ex._library_problems(c)[:8]]
    if not problems and c.execute('PRAGMA foreign_key_check').fetchone() is not None:
        problems.append('it holds rows with broken references (foreign_key_check)')
    return (None if problems else dbi.identity(c)), problems


def _to_wal(conn):
    """Libraries are WAL files (library.create). Last change of the copy; closing it folds and removes its side files."""
    if conn.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
        raise ExchangeError('this folder cannot hold a WAL database (a network drive?); nothing was published')


def _check_copy(tmp):
    """(identity, problems, health) of the closed copy, read with immutable=1: the file is ours, nobody writes to it,
    and no side file may appear next to it."""
    left = ex.side_files(tmp)
    if left:
        return None, ['the copy still has side files: ' + ', '.join(left)], None
    c = sqlite3.connect(Path(tmp).as_uri() + '?immutable=1', uri=True, isolation_level=None)
    try:
        ident, problems = _examine(c)
        return ident, problems, (None if problems else lib.health(c))
    finally:
        c.close()


def restore(backup, dest, expected_sha256=None):
    """Create the library ``dest`` from ``backup``. Returns a report; raises ExchangeError when refused.

    1. The backup must be a regular, self-contained SQLite file (no link, no pending -wal or -journal), with the sha256
       given by the caller if there is one, integrity_check ok, a consistent migration ledger, the MCL profile of its
       version and no broken reference. It is read without writing to it or next to it.
    2. ``dest`` must be a new name in a real folder, with no side file waiting for it (exchange.new_file_destination).
    3. The pages go to a temporary file of this call in the same folder (exclusive, random name). Closed and re-opened,
       its logical identity (schema, version, rows per table, content digest) must be the one of the backup.
    4. If the backup did not change meanwhile and the name is still free, the copy gets its final name, which never
       replaces a file. On any failure only the temporary file of this call is removed.

    An abrupt end of the process can leave the hidden ``.<name>.mcl-restore-*.tmp`` behind, never a partial library
    under the final name. Same limits as backup(): no protection against a hostile process of the same user, no
    durability across a power loss, and a digest says nothing about who made the backup.
    """
    expected = _expected(expected_sha256)
    src = Path(backup)
    _check_source(src)
    dest = ex.new_file_destination(dest, _WHAT)
    before = quiet.state(src)
    backup_sha = ex._sha_file(src)
    if expected is not None and backup_sha != expected:
        raise ExchangeError('the sha256 of the backup is not the one given; nothing was written')
    try:
        conn = quiet.reader(src)
    except (quiet.QuietError, sqlite3.Error):
        raise ExchangeError('the backup cannot be read; nothing was written') from None
    tmp, owned, dst, published = None, None, None, False
    try:
        try:
            ident, problems = _examine(conn)
        except sqlite3.DatabaseError:
            raise ExchangeError('the backup cannot be read as an SQLite database; nothing was written') from None
        if problems:
            raise ExchangeError('the backup is refused (' + '; '.join(problems) + '); nothing was written')
        tmp, owned = ex._create_own_temp(dest.parent, dest.name, 'restore')
        dst = sqlite3.connect(os.fspath(tmp))
        ex._copy(conn, dst)
        _to_wal(dst)
        dst.close()
        dst = None
        copy_ident, problems, health = _check_copy(tmp)
        problems = problems or dbi.differences(ident, copy_ident)
        if problems:
            raise ExchangeError('the copy does not match the backup (' + '; '.join(problems) + '); nothing was published')
        if quiet.state(src) != before:
            raise ExchangeError('the backup changed while it was being read; nothing was published')
        sha = ex._sha_file(tmp)
        if ex.side_files(dest):
            raise ExchangeError('side files of another database appeared next to the new library; nothing was published')
        warnings = ex._publish(tmp, dest, owned, _WHAT)
        published = True
    except BaseException as e:
        if dst is not None:
            try:
                dst.close()
            except sqlite3.Error:
                pass
        kept = ex._remove_owned(tmp, owned) if owned is not None and not published else []
        if kept:
            note = 'left in place (not proven to be created by this restore): ' + ', '.join(kept)
            if isinstance(e, ExchangeError):
                raise ex.LeftInPlace(f'{e}; {note}') from None
            e.add_note(note)
        raise
    finally:
        conn.close()
    if 'SCHEMA_OUTDATED' in health['problems']:
        warnings.append('the library has an older schema, like its backup; see: python -m mcl_library update-plan LIBRARY')
    warnings += [f'the backup already had this problem: {p}' for p in health['problems'] if p != 'SCHEMA_OUTDATED']
    if ident['rows_total'] == 0:
        warnings.append('the library has no rows')
    return {'library': dest.name, 'sha256': sha, 'verified': True, 'integrity_check': 'ok',
            'identity': {k: ident[k] for k in ('user_version', 'schema_sha256', 'tables', 'rows_total', 'content_sha256')},
            'backup': src.name, 'backup_sha256': backup_sha, 'backup_sha256_checked': expected is not None,
            'verification': 'same schema, version, rows per table and content digest as the backup; a digest is not authenticity',
            'warnings': warnings, 'next': 'python -m mcl_library doctor LIBRARY'}
