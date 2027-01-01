"""Library lifecycle (write side): create an empty library at the current schema, check its health, guard writes.

A library is an MCL SQLite database. Creation reuses the existing schema (code/001.sql through base_schema.prepare_schema)
and the versioned migrations (code/migrations through migrate.apply); nothing here re-implements them.
"""
import os, shutil, sqlite3, sys, tempfile
from pathlib import Path

_CODE = Path(__file__).resolve().parents[1] / 'code'
if str(_CODE) not in sys.path:
    sys.path.insert(0, str(_CODE))
import base_schema  # noqa: E402
import db_identity as dbi  # noqa: E402
import migrate  # noqa: E402

from . import quiet  # noqa: E402

RESEARCH_SNAPSHOTS = ('claude-I+II', 'gpt-I', 'gpt-II')


class LibraryError(Exception):
    pass


class OutdatedLibrary(LibraryError):
    pass


def create(path):
    """Create a new, empty library. Refuses to touch an existing file."""
    path = Path(path)
    if any(os.path.lexists(str(path) + s) for s in ('', '-wal', '-shm', '-journal')):
        raise LibraryError('a file already exists at the library path (or a -wal, -shm or -journal file of that name); '
                           'MCL never overwrites a library')
    if os.name == 'nt' and ':' in path.name:
        raise LibraryError('the name of the library may not contain ":" (Windows would hide it inside another file)')
    if not path.parent.is_dir():
        raise LibraryError('the parent directory of the library does not exist')
    c = sqlite3.connect(path, isolation_level=None)
    try:
        c.execute('PRAGMA journal_mode=WAL')
        base_schema.prepare_schema(c)
        _, pending, found = migrate.status(c, _CODE / 'migrations')
        for v in pending:
            migrate.apply(c, v, found[v])
        return {'library': path.name, 'schema_version': c.execute('PRAGMA user_version').fetchone()[0]}
    except BaseException:
        c.close()
        for p in (path, Path(str(path) + '-wal'), Path(str(path) + '-shm')):
            p.unlink(missing_ok=True)  # only files this call created: the path did not exist before
        raise
    finally:
        c.close()


def _check_before_writing(path, allow_research):
    """_check_writable() without changing the file. A library in WAL mode recovers by itself, but one that is a plain copy of
    a backup keeps a -journal if its last write was cut short, and a read-only connection cannot play it back. It is then
    checked on a private temporary copy: half-written pages may not be readable as they are, and a file that MCL refuses
    keeps its bytes and its journal. An MCL library with an older schema is refused too, but after SQLite recovers it:
    otherwise it could be neither backed up nor migrated, which is what the refusal asks for."""
    c = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)
    try:
        return _check_writable(c, allow_research)
    except sqlite3.OperationalError as e:
        if not quiet.is_interrupted_write(e):
            raise
    finally:
        c.close()
    try:
        with tempfile.TemporaryDirectory(prefix='mcl-') as d:
            for suffix in ('', '-journal'):
                shutil.copyfile(str(path) + suffix, os.path.join(d, 'copy' + suffix))
            c = sqlite3.connect(os.path.join(d, 'copy'))
            try:
                return _check_writable(c, allow_research)
            except OutdatedLibrary as e:
                if migrate.profile_problems(c, _CODE / 'migrations') or (_research(c) and not allow_research):
                    raise
                outdated = e
            finally:
                c.close()
        c = sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=5)
        try:
            c.execute('SELECT count(*) FROM sqlite_master').fetchone()  # this read is what makes SQLite recover the file
        finally:
            c.close()
    except (sqlite3.Error, OSError):
        raise LibraryError('the last write to this file was cut short and it could not be recognized as an MCL library; '
                           'nothing was changed. Repeat once, and keep the -journal file next to it: it holds what is '
                           'missing') from None
    raise outdated


def open_for_write(path, *, allow_research=False):
    """Open an existing library for a local write. Refuses outdated schemas and, unless allowed, research catalogs."""
    path = Path(path)
    if not path.is_file():
        raise LibraryError('library not found; create one with: python -m mcl_library init <path>')
    try:  # F05-004-R1 (F-09): refuse empty and non-SQLite files from their header, before SQLite opens them
        dbi.read_header(path)
    except (dbi.IdentityError, OSError) as e:
        raise LibraryError(f'not a library: {e}') from None
    # F05-004 (threat model TM-SVC-09): identify the file on a read-only connection first. Opening a refused research
    # catalog read-write could still change its bytes (closing the last connection checkpoints a pending WAL).
    _check_before_writing(path.resolve(), allow_research)
    c = sqlite3.connect(path, isolation_level=None, timeout=5)
    try:
        c.execute('PRAGMA foreign_keys=ON')
        _check_writable(c, allow_research)  # again on the write connection: the file could have been replaced
        return c
    except BaseException:
        c.close()
        raise


def _research(c):
    return {r[0] for r in c.execute("SELECT DISTINCT snapshot FROM source_files")} & set(RESEARCH_SNAPSHOTS)


def _check_writable(c, allow_research):
    if dbi.trigger_digest(c):
        raise LibraryError('this library has a trigger, and MCL never creates one: it can change what is written after you '
                           'reviewed it. Nothing was written. To keep its contents, export it and import the exchange into a '
                           'new library')
    current, pending, _ = migrate.status(c, _CODE / 'migrations')
    if pending:
        raise OutdatedLibrary(f'library schema {current} is older than this MCL ({max(pending)}); back it up and migrate first')
    if _research(c) and not allow_research:
        raise LibraryError('this library contains research snapshots; local imports go to a separate library '
                           '(use --allow-research-db only on a copy you are prepared to discard)')


def doctor(path):
    """Read-only health report: integrity, schema, counts, FTS consistency, local batches."""
    path = Path(path)
    if not path.is_file():
        return {'ok': False, 'problems': ['LIBRARY_NOT_FOUND']}
    c = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)  # percent-encoded: '#' and '%' stay in the path
    try:
        return health(c)
    except sqlite3.OperationalError as e:
        if quiet.is_interrupted_write(e):  # an error, not a report: "no batches" would be a false answer
            raise LibraryError(quiet.INTERRUPTED) from None
        raise
    finally:
        c.close()


def health(c):
    """The report of doctor() over an open connection; the caller decides how the file was opened."""
    problems = []
    integ = c.execute('PRAGMA integrity_check').fetchone()[0]
    if integ != 'ok':
        problems.append('INTEGRITY_CHECK_FAILED')
    try:
        current, pending, _ = migrate.status(c, _CODE / 'migrations')
    except ValueError as e:
        current, pending = c.execute('PRAGMA user_version').fetchone()[0], []
        problems.append('SCHEMA_STATE_INVALID: ' + str(e)[:200])
    if pending:
        problems.append('SCHEMA_OUTDATED')
    if dbi.trigger_digest(c):
        problems.append('TRIGGERS_DIFFER')
    obs = c.execute('SELECT count(*) FROM observations').fetchone()[0]
    fts = c.execute('SELECT count(*) FROM search_fts_docsize').fetchone()[0]
    if obs != fts:
        problems.append('SEARCH_INDEX_OUT_OF_SYNC')
    by_snap = dict(c.execute('SELECT snapshot, count(*) FROM observations GROUP BY snapshot').fetchall())
    batches = [{'batch': m, 'rows': n} for m, n in
               c.execute("SELECT member, coalesce(rows,0) FROM source_files WHERE archive='local-import' ORDER BY id")]
    errors = c.execute("SELECT count(*) FROM import_errors e JOIN source_files f ON f.id=e.file_id WHERE f.archive='local-import'").fetchone()[0]
    return {'ok': not problems, 'problems': problems, 'integrity_check': integ, 'schema_version': current,
            'observations_by_snapshot': by_snap, 'search_index_rows': fts, 'local_batches': batches,
            'local_import_errors': errors}
