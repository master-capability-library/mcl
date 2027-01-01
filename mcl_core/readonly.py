"""Read-only SQLite access for the Core Engine.

What actually protects the database (measured layer by layer in F03-AUDIT-001 §3.4-D and
re-tested in tests/test_core_readonly_layers.py):

1. The engine never accepts SQL from callers: every statement is engine-written and every
   caller value is a bound parameter. This is the primary control.
2. URI ``mode=ro``: SQLite holds no write handle on the main database file. Alone it still
   allows ATTACH of a new file, VACUUM INTO, temp tables and pragmas such as query_only=OFF.
3. An authorizer allowlist installed after setup: only SELECT, table reads, a fixed set of
   functions and two read-only pragmas are permitted; ATTACH, transactions, DDL, DML, VACUUM,
   writable pragmas and every other action are denied at prepare time. It is the only layer
   that blocks every vector of the audit matrix on its own.
4. ``PRAGMA query_only=ON`` and ``PRAGMA trusted_schema=OFF``: hardening, not independent
   barriers (query_only alone permits ATTACH and journal_mode changes; trusted_schema only
   limits functions reachable from schema-embedded SQL).
"""
import os
import sqlite3
from pathlib import Path

from .errors import Unavailable

ALLOWED_FUNCTIONS = frozenset({
    'bm25', 'match', 'substr', 'length', 'count', 'sum', 'coalesce', 'min', 'max', 'lower', 'ifnull',  # sum: F03-004 coverage
    'json_extract', 'json_type', 'like',
    'mcl_exact_name',  # engine-registered deterministic ranking function (mcl_core/ranking.py)
    'mcl_informative_summary',  # idem, F03-003: evaluated only on exact-name candidates
})
ALLOWED_PRAGMAS = frozenset({'user_version', 'data_version'})


def _authorizer(action, arg1, arg2, dbname, source):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK if (arg2 or '').lower() in ALLOWED_FUNCTIONS else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA:
        return sqlite3.SQLITE_OK if (arg1 or '').lower() in ALLOWED_PRAGMAS and arg2 is None else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY


_URI_PLAIN = frozenset(b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~/')


def file_uri(path):
    """The percent-encoded file: URI of an absolute path, built here and not by pathlib.

    Path.as_uri() gave this same string up to Python 3.12. Since Python 3.14 it imports urllib.request to build
    it, and with it socket, ssl, http.client, tempfile and shutil: the engine would load the network stack just to
    name its database (tests/test_mcp_effects.py measures it). Every byte outside letters, digits and ``_.-~/`` is
    escaped: a '#', '?' or '%' left as it is makes SQLite open another file and drop mode=ro.
    """
    if not path.is_absolute():
        raise ValueError("relative path can't be expressed as a file URI")
    drive = path.drive
    if len(drive) == 2 and drive[1] == ':':  # a local drive: file:///C:/a/b
        head, rest = 'file:///' + drive, path.as_posix()[2:]
    elif drive:  # a network share: file://host/share/a/b
        head, rest = 'file:', path.as_posix()
    else:  # a POSIX path: file:///a/b
        head, rest = 'file://', str(path)
    return head + ''.join(chr(b) if b in _URI_PLAIN else '%%%02X' % b for b in os.fsencode(rest))


def open_readonly(path, timeout=3.0):
    p = Path(path)
    if not p.is_file():
        raise Unavailable(f'database file not found: {p.name}')
    try:
        c = sqlite3.connect(file_uri(p.resolve()) + '?mode=ro', uri=True, timeout=timeout,
                            isolation_level=None, check_same_thread=True)
    except sqlite3.Error:
        raise Unavailable('database could not be opened read-only') from None
    try:
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA query_only=ON')
        c.execute('PRAGMA trusted_schema=OFF')
        c.set_authorizer(_authorizer)
    except BaseException:
        c.close()
        raise
    return c
