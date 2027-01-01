"""MCL schema migration runner (F02-002). Standard library only.

Schema 001 is created by build.py (PRAGMA user_version=1). Later migrations live in
code/migrations/NNN_name.sql (NNN >= 002) and are applied in order, each together with
its ledger row and PRAGMA user_version=NNN. Since F05-004-R1.1 (GPT-R1-01) this runner
applies the whole run inside ONE write transaction (each migration in a savepoint), so no
other connection can write between the verification and the end of the run; a migration
that fails is undone and the ones before it in the run are kept (as before); an abrupt end
of the process keeps nothing of the run (see _migrate_locked).

Usage:
  python migrate.py <db> --status
  python migrate.py <db> --backup <backup.sqlite> [--target N]

Safety rules:
- The state is always read through a READ-ONLY connection (percent-encoded URI, mode=ro;
  never immutable=1), so --status, and any run with nothing pending, never write the
  database file nor checkpoint its WAL (F05-004-R1, finding F-10). SQLite may still create
  a -shm (and keep an existing -wal) next to a WAL database; see
  docs/proposals/JOURNAL_MODE_POLICY.md.
- Refuses to migrate unless --backup is a VERIFIED copy of this database at its current
  version: a regular file (not a link, not the database itself, an alias or a hard link
  of it) with an SQLite header, no pending -wal, integrity_check ok, and the same
  user_version, schema, row counts per table and content digest as the database read in
  the same snapshot (code/db_identity.py). Text files, other databases, other versions and
  empty files are refused. A gzip archive from backup_db.py must first be restored to a
  .sqlite file with restore_db.py. The backup is only read, never changed or deleted.
- The database is opened read-write (mode=rw: never created) only after that check. It
  is then locked for writing (BEGIN IMMEDIATE, bounded wait) and, under the lock, its
  version, logical identity and MCL profile must still be the verified ones and the backup
  is verified again; otherwise nothing is applied. Another writer is refused, not waited
  for indefinitely.
- Refuses if an already-applied migration file changed (sha256 drift) or is missing.
- Never downgrades; unknown higher user_version is an error.
"""
import argparse, hashlib, os, re, sqlite3, stat, sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import db_identity as dbi  # noqa: E402

NAME = re.compile(r'^(\d{3})_[a-z0-9_]+\.sql$')
LEDGER = ('CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, '
          'name TEXT NOT NULL, sha256 TEXT NOT NULL CHECK(length(sha256)=64), applied_at TEXT NOT NULL)')


def discover(mdir):
    out = {}
    for p in sorted(Path(mdir).glob('*.sql')):
        m = NAME.match(p.name)
        if not m:
            raise ValueError(f'unexpected file in migrations dir: {p.name}')
        v = int(m.group(1))
        if v < 2 or v in out:
            raise ValueError(f'invalid or duplicate migration version: {p.name}')
        out[v] = p
    if out and sorted(out) != list(range(2, max(out) + 1)):
        raise ValueError('migration versions must be contiguous from 002')
    return out


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def status(c, mdir):
    current = c.execute('pragma user_version').fetchone()[0]
    found = discover(mdir)
    has_ledger = c.execute("select 1 from sqlite_master where type='table' and name='schema_migrations'").fetchone()
    applied = {r[0]: (r[1], r[2]) for r in c.execute('select version,name,sha256 from schema_migrations')} if has_ledger else {}
    if current < 1:
        raise ValueError('database has no MCL base schema (user_version < 1); build it with build.py')
    latest = max(found) if found else 1
    if current > latest:
        raise ValueError(f'database user_version {current} is newer than available migrations ({latest})')
    ahead = sorted(v for v in applied if v > current)
    if ahead:  # e.g. user_version reset by an old importer (AUD-01): never re-apply on top of it
        raise ValueError(f'inconsistent schema state: ledger records migrations {ahead} above user_version {current}; '
                         'restore from backup or repair manually')
    for v in range(2, current + 1):
        if v not in applied:
            raise ValueError(f'user_version {current} but ledger lacks migration {v}')
        if v not in found:
            raise ValueError(f'applied migration {v} file is missing')
        if applied[v][1] != sha(found[v]):
            raise ValueError(f'applied migration {v} changed on disk (sha256 drift)')
    pending = [v for v in sorted(found) if v > current]
    return current, pending, found


class MigrationRefused(ValueError):
    """A typed refusal (F05-004-R1.1). ``reason`` is a fixed code; the message never echoes database content.
    It is a ValueError, as every refusal of this runner always was."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


BASE_SQL = Path(__file__).with_name('001.sql')
_PROFILES = {}


def reference_profile(mdir, version):
    """Structural profile of an MCL catalog or library at ``version`` (F05-004-R1.1, GPT-R1-02), DERIVED from this
    installation's own SQL: code/001.sql (schema 1) and the migrations 002..version of ``mdir`` (the very files this
    runner trusts and applies), executed in a private in-memory database. No SQL read from an inspected database is
    ever executed. Raises MigrationRefused('UNKNOWN_VERSION') for a version this installation cannot describe."""
    found = discover(mdir)
    latest = max(found) if found else 1
    if not isinstance(version, int) or version < 1 or version > latest:
        raise MigrationRefused('UNKNOWN_VERSION', f'no known MCL profile for schema version {version} '
                                                  f'(this installation knows 1..{latest})')
    key = (sha(BASE_SQL),) + tuple(sha(found[v]) for v in range(2, version + 1))
    if key not in _PROFILES:
        m = sqlite3.connect(':memory:', isolation_level=None)
        try:
            m.executescript(BASE_SQL.read_text(encoding='utf-8'))
            for v in range(2, version + 1):
                m.executescript(LEDGER + ';\n' + found[v].read_text(encoding='utf-8') + f'\nPRAGMA user_version={v};')
            _PROFILES[key] = dbi.structure(m)
        finally:
            m.close()
    return _PROFILES[key]


def profile_problems(c, mdir):
    """[] if the database behind ``c`` is compatible with the MCL profile of ITS OWN user_version (a version 1 file is
    compared with schema 1, never asked for objects of a later migration); otherwise fixed codes. Compatible with a
    profile is not authenticity. Read-only."""
    uv = c.execute('PRAGMA user_version').fetchone()[0]
    try:
        ref = reference_profile(mdir, uv)
    except MigrationRefused:
        return ['UNKNOWN_VERSION']
    return dbi.profile_problems(c, ref)


LOCK_TIMEOUT_S = 2.0  # F05-004-R1.1: bounded wait for the write lock (and for COMMIT in DELETE mode); never unbounded

_DENIED_IN_MIGRATION = (sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT)


def _no_transaction_control(action, *_):
    """Authorizer used while a migration body runs INSIDE the runner's transaction: BEGIN/COMMIT/END/ROLLBACK and
    SAVEPOINT/RELEASE/ROLLBACK TO written in a migration file are refused at prepare time, so no statement of a
    migration can end the enclosing transaction and release the write lock early."""
    return sqlite3.SQLITE_DENY if action in _DENIED_IN_MIGRATION else sqlite3.SQLITE_OK


def apply(c, version, path):
    """Apply one migration with its ledger row and PRAGMA user_version.

    Two modes (F05-004-R1.1, GPT-R1-01):
    - autonomous, when ``c`` has no open transaction (historical; used by mcl_library.library.create): the migration
      runs in its own BEGIN IMMEDIATE ... COMMIT and is durable when this returns;
    - nested, when ``c`` is already inside a transaction (code/migrate.py main): the migration runs inside
      SAVEPOINT mcl_migration_N and is NOT committed here; a failure is rolled back to that savepoint and re-raised,
      leaving the enclosing transaction open. This mode requires a connection opened with autocommit=True: with the
      legacy transaction control, executescript() would COMMIT the enclosing transaction first (measured, probe
      P0_probe_a_txn). Transaction-control statements inside the migration file are refused (authorizer)."""
    body = path.read_text(encoding='utf-8')
    digest = sha(path)
    stmts = (LEDGER + ';\n' + body + '\n'
             f"INSERT INTO schema_migrations(version,name,sha256,applied_at) VALUES({version},'{path.name}','{digest}',strftime('%Y-%m-%dT%H:%M:%SZ','now'));\n"
             f'PRAGMA user_version={version};')
    if not c.in_transaction:
        try:
            c.executescript('BEGIN IMMEDIATE;\n' + stmts + '\nCOMMIT;')
        except BaseException:
            if c.in_transaction:
                c.execute('ROLLBACK')
            raise
        return
    if getattr(c, 'autocommit', None) is not True:
        raise MigrationRefused('UNSAFE_CONNECTION', 'apply() inside a transaction needs a connection opened with '
                                                    'autocommit=True; nothing applied')
    sp = f'mcl_migration_{int(version)}'
    c.execute(f'SAVEPOINT {sp}')
    try:
        c.set_authorizer(_no_transaction_control)
        try:
            c.executescript(stmts)
        finally:
            c.set_authorizer(None)
        if not c.in_transaction:  # defensive: cannot happen with the authorizer in place
            raise MigrationRefused('TRANSACTION_ESCAPED', f'migration {path.name} ended the enclosing transaction')
        c.execute(f'RELEASE {sp}')
    except BaseException:
        if c.in_transaction:  # False when SQLite itself rolled the whole transaction back (e.g. RAISE(ROLLBACK))
            c.execute(f'ROLLBACK TO {sp}')
            c.execute(f'RELEASE {sp}')
        raise


def connect_ro(db):
    """Read-only connection through a percent-encoded file: URI ('#', '?' or '%' in a path cannot drop mode=ro)."""
    return sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True, isolation_level=None)


_NO_BACKUP = 'refusing to migrate without --backup pointing to an existing backup file'


def _is_link(path, st):
    if stat.S_ISLNK(st.st_mode) or os.path.isjunction(path):
        return True
    return bool(getattr(st, 'st_file_attributes', 0) & 0x400 and getattr(st, 'st_reparse_tag', 0) & 0x20000000)


def verify_backup(backup, db, db_ident, mdir=None):
    """Check that ``backup`` is a self-contained copy of ``db`` with the logical identity ``db_ident`` (computed by the
    caller in the same read snapshot as the status) and, given ``mdir``, that the copy itself is compatible with the
    MCL profile of its version (F05-004-R1.1: equal to each other is not enough). Raises ValueError with the reason;
    reads the backup only."""
    if backup is None:
        raise ValueError(_NO_BACKUP)
    try:
        bst = os.lstat(backup)
    except OSError:
        raise ValueError(_NO_BACKUP) from None
    if _is_link(backup, bst):
        raise ValueError('refusing to migrate: --backup is a link; give the backup file itself')
    if not stat.S_ISREG(bst.st_mode):
        raise ValueError(_NO_BACKUP)
    if os.path.samestat(bst, os.stat(db)):  # F05-004: the database itself (or a hard link/alias) is not a backup
        raise ValueError('refusing to migrate: --backup names the database itself, not a copy')
    try:
        dbi.read_header(backup)
    except dbi.IdentityError as e:
        raise ValueError(f'refusing to migrate: --backup is not a usable backup ({e})') from None
    try:
        if os.lstat(str(backup) + '-wal').st_size > 0:
            raise ValueError('refusing to migrate: the backup has a non-empty -wal file next to it; it is not self-contained')
    except FileNotFoundError:
        pass
    try:
        b = connect_ro(backup)
        try:
            b.execute('BEGIN')
            ok = b.execute('PRAGMA integrity_check').fetchone()[0]
            ident = dbi.identity(b)
            b_profile = profile_problems(b, mdir) if mdir is not None else []
            b.execute('COMMIT')
        finally:
            b.close()
    except sqlite3.DatabaseError:
        raise ValueError('refusing to migrate: --backup cannot be read as an SQLite database') from None
    if ok != 'ok':
        raise ValueError('refusing to migrate: the backup fails its integrity check')
    diffs = dbi.differences(db_ident, ident)
    if diffs:
        raise ValueError('refusing to migrate: --backup is not a copy of this database at its current version ('
                         + '; '.join(diffs) + ')')
    if b_profile:
        raise MigrationRefused('BACKUP_NOT_MCL_PROFILE', 'refusing to migrate: --backup is not compatible with the MCL '
                                                         'profile of its version (' + ', '.join(b_profile[:8]) + ')')
    return {'backup': Path(backup).name, 'user_version': ident['user_version'], 'rows_total': ident['rows_total'],
            'content_sha256': ident['content_sha256']}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('db', type=Path)
    ap.add_argument('--migrations-dir', type=Path, default=Path(__file__).with_name('migrations'))
    ap.add_argument('--status', action='store_true')
    ap.add_argument('--backup', type=Path)
    ap.add_argument('--target', type=int)
    a = ap.parse_args(argv)
    if not a.db.is_file():
        raise SystemExit(f'database not found: {a.db}')
    ro = connect_ro(a.db)  # F05-004-R1 (F-10): the state is read without any write connection
    try:
        ro.execute('BEGIN')  # one read snapshot for the status and, if needed, the identity the backup must match
        try:
            current, pending, found = status(ro, a.migrations_dir)
        except sqlite3.OperationalError as e:
            if getattr(e, 'sqlite_errorcode', None) != sqlite3.SQLITE_READONLY_ROLLBACK:
                raise
            raise MigrationRefused('INTERRUPTED_WRITE', 'refusing to migrate: a write was cut short and its -journal file is '
                                   'waiting; do not delete it. Run "python -m mcl_library compact LIBRARY" once (SQLite '
                                   'leaves the library as it was before that write) and repeat') from None
        if a.target is not None:
            if a.target < current:
                raise ValueError('downgrade is not supported')
            pending = [v for v in pending if v <= a.target]
        print(f'user_version={current} pending={pending}', flush=True)
        if a.status or not pending:
            return 0
        # F05-004-R1.1 (GPT-R1-02): a database is migrated only if it is compatible with the MCL profile of its own
        # version, checked before the backup is even read and before anything is opened read-write.
        problems = profile_problems(ro, a.migrations_dir)
        if problems:
            raise MigrationRefused('NOT_MCL_PROFILE', 'refusing to migrate: the database is not compatible with the MCL '
                                                      'profile of its version (' + ', '.join(problems[:8]) + ')')
        db_ident = dbi.identity(ro)
        checked = verify_backup(a.backup, a.db, db_ident, a.migrations_dir)
        ro.execute('COMMIT')
    finally:
        ro.close()
    print(f"BACKUP VERIFIED {checked['backup']} user_version={checked['user_version']} rows={checked['rows_total']}", flush=True)
    applied, failure = _migrate_locked(a, current, db_ident, pending, found)
    for v in applied:
        print(f'APPLIED {found[v].name} -> user_version={v}', flush=True)
    if failure is not None:
        raise failure
    return 0


def _migrate_locked(a, current, db_ident, pending, found):
    """F05-004-R1.1 (GPT-R1-01). The write phase, under ONE write transaction held from the re-check to the end:

    - the file is opened with mode=rw (an existing file only: SQLite never creates it here) and autocommit=True
      (no implicit transaction control; executescript cannot commit behind the runner's back);
    - BEGIN IMMEDIATE takes the write lock, waiting at most LOCK_TIMEOUT_S; refused if another writer holds it;
    - UNDER THE LOCK, the version, the logical identity and the MCL profile must still be the ones verified in the
      read snapshot, and the backup is verified again against them; otherwise nothing is applied;
    - each pending migration runs in its own savepoint; no other connection can write between two migrations, and
      no reader sees any of them before the final COMMIT.

    Contract on failure: a migration that FAILS (an exception from its SQL, the enclosing transaction still open) is
    rolled back to its savepoint and the migrations before it in this run are committed, then the error is raised:
    the same observable result as the historical one-transaction-per-migration runner. Differences, stated as an
    explicit incompatibility (FINDINGS_AND_FIXES.md, A): if SQLite itself ends the whole transaction (RAISE(ROLLBACK),
    some I/O or memory errors), if COMMIT fails, on KeyboardInterrupt/SystemExit, or if the process ends abruptly,
    NOTHING of this run is kept (historically the migrations committed before the failure stayed applied).
    Returns (applied versions, the exception to raise after reporting them, or None)."""
    uri = Path(a.db).resolve().as_uri() + '?mode=rw'
    try:
        c = sqlite3.connect(uri, uri=True, autocommit=True, timeout=LOCK_TIMEOUT_S)
    except sqlite3.OperationalError:
        raise MigrationRefused('GONE', 'refusing to migrate: the database cannot be opened read-write any more (it '
                                       'was removed or replaced after the backup was verified); nothing created') from None
    applied, failure = [], None
    try:
        try:
            c.execute('BEGIN IMMEDIATE')
        except sqlite3.OperationalError:
            raise MigrationRefused('LOCKED', 'refusing to migrate: another connection is writing to the database; '
                                             'nothing applied, run again') from None
        now, _, _ = status(c, a.migrations_dir)
        if now != current or dbi.differences(db_ident, dbi.identity(c)) or profile_problems(c, a.migrations_dir):
            raise MigrationRefused('CHANGED', 'the database changed after the backup was verified; nothing applied, '
                                              'run again')
        verify_backup(a.backup, a.db, db_ident, a.migrations_dir)
        for v in pending:
            try:
                apply(c, v, found[v])
            except Exception as e:  # noqa: BLE001 - controlled failure of ONE migration
                if not c.in_transaction:
                    raise  # SQLite ended the whole transaction: nothing of this run is kept
                failure = e
                break
            applied.append(v)
        try:
            c.execute('COMMIT')
        except sqlite3.OperationalError as e:
            raise MigrationRefused('COMMIT_FAILED', 'could not commit the migrations (' + type(e).__name__ +
                                   '); nothing applied, run again') from None
    except BaseException:
        if c.in_transaction:
            c.execute('ROLLBACK')
        raise
    finally:
        c.close()
    return applied, failure


if __name__ == '__main__':
    sys.exit(main())
