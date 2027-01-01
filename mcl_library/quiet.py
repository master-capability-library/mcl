"""Read an SQLite file without changing one byte of it or of its folder. Standard library only.

``mode=ro`` alone is not enough (measured, SQLite 3.45.3 on Windows): on a WAL-mode file it creates -wal and -shm, or
rewrites the reader marks of an existing -shm. reader() chooses by the state of the file, from its header and the
sizes of its side files:

  rollback-journal file                 mode=ro (ordinary locks; creates nothing)
  WAL file, no pending frames           immutable=1 (no locks, no side files)
  WAL file, pending frames and a -shm   mode=ro&readonly_shm=1 (ordinary locks; the -shm is mapped read-only)
  WAL file, pending frames, no -shm     QuietError(WAL_PENDING): reading it needs a file that would have to be created
  WAL file with a pending -journal      QuietError(JOURNAL_PENDING)

A rollback-journal file whose writer died in the middle of a transaction is refused by SQLite itself on the first read
(SQLITE_READONLY_ROLLBACK): see is_interrupted_write().

Limits. immutable=1 takes no lock: if a writer arrives while the file is being read the result may be wrong (never
harmful, nothing is written), so callers compare state() before and after and discard the result if it changed.
``readonly_shm`` is a URI parameter SQLite implements but does not list in its public documentation; the tests compare
the whole folder, so a version of SQLite that ignored it would be noticed.
"""
import os
import sqlite3
from pathlib import Path


# the services layer shows 200 characters of a refusal: the command comes first
INTERRUPTED = ('a write was cut short and its -journal file is waiting; do not delete it. Run "python -m mcl_library compact '
               'LIBRARY" once and repeat: SQLite leaves the library as it was before that write')


class QuietError(Exception):
    """The file cannot be read without writing next to it. ``code`` is WAL_PENDING or JOURNAL_PENDING."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _size(path):
    try:
        return os.lstat(path).st_size
    except OSError:
        return None


def state(path):
    """What must stay equal while a file is read without locks: identity, size and time of the file and of its side files."""
    out = []
    for suffix in ('', '-wal', '-journal'):
        try:
            st = os.lstat(str(path) + suffix)
            out.append((st.st_ino, st.st_size, st.st_mtime_ns))
        except OSError:
            out.append(None)
    return tuple(out)


def query(path):
    """The URI parameters to read ``path`` with, or QuietError."""
    with open(path, 'rb') as f:
        head = f.read(20)
    if 2 not in head[18:20]:  # write and read version of the header: 2 is WAL
        return 'mode=ro'
    if _size(str(path) + '-journal'):
        raise QuietError('JOURNAL_PENDING', INTERRUPTED)
    if not _size(str(path) + '-wal'):
        return 'immutable=1'
    if _size(str(path) + '-shm') is None:
        raise QuietError('WAL_PENDING', 'the -wal file holds changes and its -shm index is missing, so reading them '
                                        'would create a file; run "python -m mcl_library doctor LIBRARY" once (it '
                                        'creates that index) and repeat')
    return 'mode=ro&readonly_shm=1'


def reader(path, timeout=2.0):
    """Read-only connection chosen by query(), inside ONE read transaction that ends when it is closed. The path is
    percent-encoded: '#', '?' and '%' stay part of it."""
    p = Path(path).resolve()
    c = sqlite3.connect(p.as_uri() + '?' + query(p), uri=True, timeout=timeout, isolation_level=None)
    c.execute('BEGIN')  # deferred: the snapshot starts with the first read
    return c


def is_interrupted_write(exc):
    """True if ``exc`` says that a rollback journal must be played back first, which a read-only connection cannot do."""
    return getattr(exc, 'sqlite_errorcode', None) == sqlite3.SQLITE_READONLY_ROLLBACK
