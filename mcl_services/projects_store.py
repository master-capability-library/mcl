"""Repository for projects (contract mcl-projects/0.2): a separate SQLite file, never a catalog.

Only SQL and file-safety rules live here; use cases and policy are in projects.py and manager.py. Rules enforced here:
- the file must be a regular file (no symlink, junction or reparse point) in an existing folder that is not a link
  either, and it must not be the -wal/-shm/-journal file of a database beside it;
- a WAL-mode SQLite file is refused from its header without being opened (stores are always journal_mode=DELETE;
  catalogs and libraries are WAL), so SQLite never adds sidecar files next to a catalog;
- a file that holds an `observations` table (a catalog) or another contract is refused and never written: the
  identity is checked on the write connection itself before any PRAGMA that could change the file;
- a store of contract 0.1 is refused with reason STORE_MIGRATION_REQUIRED: migrating is an explicit operation
  (store_migration.migrate), never a side effect of opening or listing;
- every open fails closed on an unknown schema version or revision (including the earlier 0.2 candidate without
  meta.schema_revision), a malformed generation, a broken foreign key, a rule of the schema that is missing or changed, or
  a trigger MCL did not write;
- read-only opens use a percent-encoded file: URI ('#', '%' and '?' in a path never select another file);
- reads never create the file; writes run in one BEGIN IMMEDIATE transaction (all or nothing);
- journal_mode=DELETE (no WAL sidecar) and secure_delete=ON so deleted rows are overwritten in the file.

Schema 0.2 (ADR-AUTH-001): candidates, plans, declared plan reviews, grants, executions, their journal and
install observations are separate tables. A plan, review, grant or observation can only reference a candidate
of its own project (composite foreign keys). Executions are self-contained (they carry the plan text) and keep
soft references, so they outlive the project. This module has NO statement that inserts a grant: nothing in
production issues one (the only issuer is the test fixture).
"""
import functools
import os
import re
import shutil
import sqlite3
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import model
from .errors import ServiceError, refused, unavailable

CONTRACT = 'mcl-projects/0.2'
CONTRACT_V1 = 'mcl-projects/0.1'
SCHEMA_VERSION = '2'
# Revision of the CANDIDATE 0.2 schema (F05-005-R1, not yet accepted): revision 2 adds the journal event
# dir_created. A 0.2 store without meta.schema_revision is the earlier candidate (revision 1): its exec_journal
# CHECK cannot hold dir_created, so it is refused on open (no migration path: 0.2 was never integrated).
SCHEMA_REVISION = '2'
BUSY_MS = 5000
_REPARSE = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT
_SQLITE_MAGIC = b'SQLite format 3\x00'
_SIDECARS = ('-wal', '-shm', '-journal')


def _in(values):
    return '(' + ','.join("'" + v + "'" for v in values) + ')'


_OPEN = _in(model.EXEC_OPEN)
_PRE = _in(model.EXEC_PRE_COMMIT)

SCHEMA = (
    "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    f"""CREATE TABLE projects(
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 80),
  name_key TEXT NOT NULL UNIQUE, state TEXT NOT NULL CHECK(state IN {_in(model.PROJECT_STATES)}),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, archived_at TEXT, revision INTEGER NOT NULL CHECK(revision >= 1))""",
    # ids of deleted projects are never reused (see the trigger below)
    "CREATE TABLE project_tombstones(id TEXT PRIMARY KEY, deleted_at TEXT NOT NULL)",
    f"""CREATE TABLE candidates(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  observation_id TEXT NOT NULL, location_id TEXT, declared_version TEXT NOT NULL, dataset_token TEXT NOT NULL,
  audit_status TEXT NOT NULL,
  review_state TEXT NOT NULL CHECK(review_state IN {_in(model.REVIEW_STATES)}),
  origin TEXT NOT NULL CHECK(origin IN {_in(model.ORIGINS)}),
  reason TEXT CHECK(reason IS NULL OR length(reason) <= 500),
  added_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(project_id, observation_id), UNIQUE(project_id, id))""",
    f"""CREATE TABLE legacy_authorizations(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, candidate_id TEXT NOT NULL,
  scope TEXT NOT NULL CHECK(scope IN {_in(model.AUTH_SCOPES)}),
  state TEXT NOT NULL CHECK(state IN {_in(model.AUTH_STATES)}),
  expires_at TEXT, decided_at TEXT, created_at TEXT NOT NULL,
  legacy_class TEXT NOT NULL CHECK(legacy_class = '{model.LEGACY_CLASS}'),
  FOREIGN KEY(project_id, candidate_id) REFERENCES candidates(project_id, id) ON DELETE CASCADE)""",
    f"""CREATE TABLE plans(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, candidate_id TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK(revision >= 1),
  plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256) = 64),
  plan_json TEXT NOT NULL CHECK(length(plan_json) BETWEEN 2 AND 131072),
  operation TEXT NOT NULL CHECK(operation IN {_in(model.OPERATIONS)}),
  root_id TEXT NOT NULL, target_key TEXT NOT NULL CHECK(length(target_key) = 64),
  state TEXT NOT NULL CHECK(state IN {_in(model.PLAN_STATES)}),
  created_at TEXT NOT NULL, closed_at TEXT,
  CHECK((state = 'current') = (closed_at IS NULL)),
  UNIQUE(candidate_id, revision), UNIQUE(project_id, candidate_id, id),
  FOREIGN KEY(project_id, candidate_id) REFERENCES candidates(project_id, id) ON DELETE CASCADE)""",
    "CREATE UNIQUE INDEX plan_one_current ON plans(candidate_id) WHERE state = 'current'",
    f"""CREATE TABLE plan_reviews(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, candidate_id TEXT NOT NULL, plan_id TEXT NOT NULL UNIQUE,
  plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256) = 64),
  basis TEXT NOT NULL CHECK(basis = '{model.REVIEW_BASIS}'),
  declared_by TEXT NOT NULL CHECK(declared_by IN {_in(model.ACTORS)}),
  created_at TEXT NOT NULL,
  FOREIGN KEY(project_id, candidate_id, plan_id) REFERENCES plans(project_id, candidate_id, id) ON DELETE CASCADE)""",
    f"""CREATE TABLE grants(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, candidate_id TEXT NOT NULL, plan_id TEXT NOT NULL,
  plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256) = 64),
  operation TEXT NOT NULL CHECK(operation IN {_in(model.OPERATIONS)}),
  root_id TEXT NOT NULL, target_key TEXT NOT NULL CHECK(length(target_key) = 64),
  kind TEXT NOT NULL CHECK(kind IN {_in(model.GRANT_KINDS)}),
  state TEXT NOT NULL CHECK(state IN {_in(model.GRANT_STATES)}),
  authority_instance TEXT NOT NULL CHECK(length(authority_instance) = 32),
  generation INTEGER NOT NULL CHECK(generation >= 1),
  issued_at TEXT NOT NULL, expires_at TEXT NOT NULL, closed_at TEXT,
  close_reason TEXT CHECK(close_reason IS NULL OR close_reason IN {_in(model.GRANT_CLOSE_REASONS)}),
  CHECK((state = 'issued') = (closed_at IS NULL)), CHECK((state = 'issued') = (close_reason IS NULL)),
  FOREIGN KEY(project_id, candidate_id, plan_id) REFERENCES plans(project_id, candidate_id, id) ON DELETE CASCADE)""",
    "CREATE UNIQUE INDEX grant_one_live ON grants(project_id, candidate_id, operation) WHERE state = 'issued'",
    "CREATE INDEX grant_plan ON grants(plan_id)",
    f"""CREATE TABLE executions(
  id TEXT PRIMARY KEY, grant_id TEXT NOT NULL UNIQUE,
  project_id TEXT NOT NULL, candidate_id TEXT NOT NULL, plan_id TEXT NOT NULL,
  plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256) = 64), plan_json TEXT NOT NULL,
  operation TEXT NOT NULL CHECK(operation IN {_in(model.OPERATIONS)}),
  root_id TEXT NOT NULL, target_key TEXT NOT NULL CHECK(length(target_key) = 64),
  state TEXT NOT NULL CHECK(state IN {_in(model.EXEC_STATES)}),
  cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0, 1)),
  cancel_reason TEXT CHECK(cancel_reason IS NULL OR cancel_reason IN {_in(model.CANCEL_REASONS)}),
  outcome TEXT CHECK(outcome IS NULL OR outcome IN {_in(model.EXEC_OUTCOMES)}),
  generation INTEGER NOT NULL CHECK(generation >= 1),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, finished_at TEXT)""",
    # one open execution per effective destination, whatever the project or root id (invariant I5)
    f"CREATE UNIQUE INDEX exec_one_open_per_target ON executions(target_key) WHERE state IN {_OPEN}",
    "CREATE INDEX exec_project ON executions(project_id)",
    f"""CREATE TABLE exec_journal(
  execution_id TEXT NOT NULL REFERENCES executions(id), seq INTEGER NOT NULL CHECK(seq >= 1),
  at TEXT NOT NULL, event TEXT NOT NULL CHECK(event IN {_in(model.JOURNAL_EVENTS)}),
  path TEXT, size INTEGER, sha256 TEXT, dev TEXT, ino TEXT, detail TEXT,
  PRIMARY KEY(execution_id, seq))""",
    f"""CREATE TABLE install_observations(
  id INTEGER PRIMARY KEY, project_id TEXT NOT NULL, candidate_id TEXT NOT NULL, plan_id TEXT NOT NULL,
  plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256) = 64), target_key TEXT NOT NULL,
  result TEXT NOT NULL CHECK(result IN {_in(model.OBS_RESULTS)}),
  drift INTEGER NOT NULL CHECK(drift IN (0, 1)),
  source TEXT NOT NULL CHECK(source IN {_in(model.OBS_SOURCES)}),
  n_missing INTEGER NOT NULL DEFAULT 0, n_extra INTEGER NOT NULL DEFAULT 0, n_changed INTEGER NOT NULL DEFAULT 0,
  n_type INTEGER NOT NULL DEFAULT 0, execution_id TEXT, observed_at TEXT NOT NULL,
  FOREIGN KEY(project_id, candidate_id, plan_id) REFERENCES plans(project_id, candidate_id, id) ON DELETE CASCADE)""",
    "CREATE INDEX obs_plan ON install_observations(plan_id, id)",
    f"""CREATE TABLE history(
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, project_id TEXT NOT NULL,
  action TEXT NOT NULL CHECK(action IN {_in(model.HISTORY_ACTIONS)}), subject_id TEXT,
  detail TEXT NOT NULL CHECK(detail IN {_in(model.HISTORY_DETAILS)}),
  actor TEXT NOT NULL CHECK(actor IN {_in(model.HISTORY_ACTORS)}))""",
    "CREATE INDEX cand_project ON candidates(project_id)",
    "CREATE INDEX auth_cand ON legacy_authorizations(candidate_id)",
    "CREATE INDEX plan_project ON plans(project_id, candidate_id)",
    "CREATE INDEX hist_project ON history(project_id, id)",
    # --- triggers: rules that must hold whoever writes through SQLite -------------------------------------------
    """CREATE TRIGGER project_id_not_reused BEFORE INSERT ON projects
  WHEN EXISTS (SELECT 1 FROM project_tombstones t WHERE t.id = NEW.id)
  BEGIN SELECT RAISE(ABORT, 'project id was deleted and is never reused'); END""",
    # terminal grant states never return to issued, and a closed grant keeps its state (invariant I4)
    """CREATE TRIGGER grant_terminal BEFORE UPDATE ON grants
  WHEN OLD.state <> 'issued'
  BEGIN SELECT RAISE(ABORT, 'a consumed, revoked or expired grant is terminal'); END""",
    """CREATE TRIGGER grant_binding_fixed BEFORE UPDATE ON grants
  WHEN NEW.id <> OLD.id OR NEW.project_id <> OLD.project_id OR NEW.candidate_id <> OLD.candidate_id
    OR NEW.plan_id <> OLD.plan_id OR NEW.plan_sha256 <> OLD.plan_sha256 OR NEW.operation <> OLD.operation
    OR NEW.root_id <> OLD.root_id OR NEW.target_key <> OLD.target_key OR NEW.kind <> OLD.kind
    OR NEW.authority_instance <> OLD.authority_instance OR NEW.generation <> OLD.generation
    OR NEW.issued_at <> OLD.issued_at OR NEW.expires_at <> OLD.expires_at
  BEGIN SELECT RAISE(ABORT, 'the binding of a grant is immutable'); END""",
    # a plan is immutable: only its state can close, once
    """CREATE TRIGGER plan_immutable BEFORE UPDATE ON plans
  WHEN OLD.state <> 'current' OR NEW.id <> OLD.id OR NEW.project_id <> OLD.project_id
    OR NEW.candidate_id <> OLD.candidate_id OR NEW.revision <> OLD.revision OR NEW.plan_sha256 <> OLD.plan_sha256
    OR NEW.plan_json <> OLD.plan_json OR NEW.operation <> OLD.operation OR NEW.root_id <> OLD.root_id
    OR NEW.target_key <> OLD.target_key OR NEW.created_at <> OLD.created_at
  BEGIN SELECT RAISE(ABORT, 'a plan is immutable and a closed plan is terminal'); END""",
    "CREATE TRIGGER review_immutable BEFORE UPDATE ON plan_reviews BEGIN SELECT RAISE(ABORT, 'a declared review is immutable'); END",
    # an execution must repeat the binding of the grant it consumed (same project, candidate, plan and destination)
    """CREATE TRIGGER exec_scope BEFORE INSERT ON executions
  WHEN NOT EXISTS (SELECT 1 FROM grants g WHERE g.id = NEW.grant_id AND g.project_id = NEW.project_id
     AND g.candidate_id = NEW.candidate_id AND g.plan_id = NEW.plan_id AND g.plan_sha256 = NEW.plan_sha256
     AND g.operation = NEW.operation AND g.root_id = NEW.root_id AND g.target_key = NEW.target_key
     AND g.state = 'consumed')
  BEGIN SELECT RAISE(ABORT, 'an execution needs the consumed grant of the same plan and destination'); END""",
    f"""CREATE TRIGGER exec_terminal BEFORE UPDATE ON executions
  WHEN OLD.state IN {_in(model.EXEC_TERMINAL)} OR NEW.id <> OLD.id OR NEW.grant_id <> OLD.grant_id
    OR NEW.plan_sha256 <> OLD.plan_sha256 OR NEW.plan_json <> OLD.plan_json OR NEW.target_key <> OLD.target_key
    OR NEW.project_id <> OLD.project_id OR NEW.candidate_id <> OLD.candidate_id OR NEW.plan_id <> OLD.plan_id
    OR (OLD.cancel_requested = 1 AND NEW.cancel_requested = 0)
  BEGIN SELECT RAISE(ABORT, 'a finished execution is terminal and its binding is immutable'); END""",
    "CREATE TRIGGER exec_no_delete BEFORE DELETE ON executions BEGIN SELECT RAISE(ABORT, 'execution records are kept'); END",
    # the journal is a logical append-only sequence (not immutable against whoever owns the disk)
    """CREATE TRIGGER journal_seq BEFORE INSERT ON exec_journal
  WHEN NEW.seq <> (SELECT COALESCE(MAX(seq), 0) + 1 FROM exec_journal WHERE execution_id = NEW.execution_id)
  BEGIN SELECT RAISE(ABORT, 'journal entries are appended in sequence'); END""",
    "CREATE TRIGGER journal_no_update BEFORE UPDATE ON exec_journal BEGIN SELECT RAISE(ABORT, 'the journal is append-only'); END",
    "CREATE TRIGGER journal_no_delete BEFORE DELETE ON exec_journal BEGIN SELECT RAISE(ABORT, 'the journal is append-only'); END",
    "CREATE TRIGGER obs_no_update BEFORE UPDATE ON install_observations BEGIN SELECT RAISE(ABORT, 'observations are dated facts'); END",
)
TABLES = ('meta', 'projects', 'project_tombstones', 'candidates', 'legacy_authorizations', 'plans', 'plan_reviews',
          'grants', 'executions', 'exec_journal', 'install_observations', 'history')


def create_schema(c, generation=1):
    for stmt in SCHEMA:
        c.execute(stmt)
    c.executemany('INSERT INTO meta VALUES(?,?)', (('contract', CONTRACT), ('schema_version', SCHEMA_VERSION),
                                                   ('schema_revision', SCHEMA_REVISION),
                                                   ('generation', str(int(generation)))))


def schema_revision(c):
    """'2' (this candidate) or what the file says; None for the earlier candidate that had no revision. The revision
    counts only if the exec_journal CHECK really admits every journal event of this code."""
    row = c.execute("SELECT value FROM meta WHERE key='schema_revision'").fetchone()
    ddl = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='exec_journal'").fetchone()
    events_ok = bool(ddl and ddl[0]) and all("'%s'" % e in ddl[0] for e in model.JOURNAL_EVENTS)
    if row is None:
        return None
    return row[0] if events_ok else 'check_mismatch'


def _is_link(st, path):
    if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & _REPARSE:
        return True
    isj = getattr(os.path, 'isjunction', None)
    return bool(isj and isj(path))


def _ro_uri(path):
    """Read-only SQLite URI with the path percent-encoded (as mcl_core.readonly does), so '#', '%' or '?' in a
    file or folder name cannot cut the path short or turn into URI parameters."""
    return Path(path).absolute().as_uri() + '?mode=ro'


def interrupted(exc):
    """True: SQLite needs to play back the journal of a write that was cut short (a killed process, a power loss), and
    this connection is read-only. A writer that is still alive holds a lock and never gives this answer."""
    return getattr(exc, 'sqlite_errorcode', None) == sqlite3.SQLITE_READONLY_ROLLBACK


def contract_of(c):
    """None: no tables (a new or empty file). Otherwise the contract string of a projects store, or REFUSED."""
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not tables:
        return None
    if 'observations' in tables:
        raise refused('this file is a catalog, not a projects store; catalogs are never written here')
    if 'meta' not in tables:
        raise refused('the file is not an MCL projects store')
    row = c.execute("SELECT value FROM meta WHERE key='contract'").fetchone()
    if not row or row[0] not in (CONTRACT, CONTRACT_V1):
        raise refused('the file is not an MCL projects store of contract ' + CONTRACT)
    return row[0]


def _identify(c):
    """True: a projects store of this contract. False: no tables (a new or empty file). Otherwise REFUSED."""
    contract = contract_of(c)
    if contract is None:
        return False
    if contract == CONTRACT_V1:
        raise refused('the projects store has contract mcl-projects/0.1; migrate it explicitly (store migrate) '
                      'before using it', reason='STORE_MIGRATION_REQUIRED')
    return True


_GENERATION = re.compile(r'[0-9]{1,18}')     # str.isdigit() also accepts digits that int() refuses, and any length


def generation(c):
    row = c.execute("SELECT value FROM meta WHERE key='generation'").fetchone()
    raw = row[0] if row else None
    g = int(raw) if isinstance(raw, str) and _GENERATION.fullmatch(raw) else 0
    if g < 1:
        raise refused('the projects store is inconsistent and was not opened', reason='STORE_INTEGRITY')
    return g


def _objects(c):
    """What the file declares: {(type, name, table, text)}. Without the indexes SQLite makes by itself, which have no text."""
    return {tuple(r) for r in c.execute('SELECT type, name, tbl_name, sql FROM main.sqlite_master WHERE sql IS NOT NULL')}


@functools.cache
def _own_objects():
    c = sqlite3.connect(':memory:')
    try:
        for stmt in SCHEMA:
            c.execute(stmt)
        return frozenset(_objects(c))
    finally:
        c.close()


def _own_rules(c):
    """True if every table, index and trigger of the schema is there with its exact text, and no other trigger is. A trigger
    acts on every write, whoever makes it. It is looked for in the text of any object: SQLite also runs one whose type was
    written by hand as TRIGGER. Other additions (an index, a view, the tables of ANALYZE) change nothing and are accepted."""
    found, own = _objects(c), _own_objects()
    return own <= found and not any('trigger' in str(o[3]).lower() for o in found - own)


def _integrity(c):
    """Fail closed on open: unknown schema version, malformed generation, a broken foreign key or rules that are not the ones
    MCL wrote. In a write it runs under the write lock and before the first row."""
    row = c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    if not row or row[0] != SCHEMA_VERSION or schema_revision(c) != SCHEMA_REVISION:
        raise refused('the schema version of the projects store is not supported by this MCL',
                      reason='STORE_VERSION_UNSUPPORTED')
    generation(c)
    if not _own_rules(c):
        raise refused('the projects store does not hold exactly the rules (triggers, constraints) that MCL wrote in it, and was not '
                      'opened; see: python -m mcl_library diagnose --project-store FILE', reason='STORE_INTEGRITY')
    if c.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise refused('the projects store is inconsistent and was not opened', reason='STORE_INTEGRITY')


class ProjectsStore:
    def __init__(self, path):
        if not isinstance(path, (str, os.PathLike)):
            raise refused('the store path must be a path')
        self.path = Path(path)

    # file safety ---------------------------------------------------------------------------------------------
    def _check_path(self):
        """True: the file exists. False: it does not, and a new store may be created under that name."""
        parent = self.path.parent
        try:
            pst = os.lstat(parent)
        except OSError:
            raise refused('the folder of the projects store does not exist') from None
        if _is_link(pst, parent):
            raise refused('the folder of the projects store must not be a symbolic link, junction or reparse point')
        if not stat.S_ISDIR(pst.st_mode):
            raise refused('the folder of the projects store does not exist')
        low = self.path.name.lower()
        for suffix in _SIDECARS:
            if low.endswith(suffix) and len(low) > len(suffix) and \
                    os.path.lexists(parent / self.path.name[:-len(suffix)]):
                raise refused('the projects store path is the journal or WAL file of another database')
        # looked at BEFORE the file itself: a store that another process is creating right now exists before its journal,
        # so a side file seen without its database is always an old one, and SQLite would delete it without a word
        waiting = any(os.path.lexists(str(self.path) + suffix) for suffix in _SIDECARS)
        try:
            st = os.lstat(self.path)
        except FileNotFoundError:
            if waiting:
                raise refused('a -journal, -wal or -shm file of that name is waiting where the new projects store would '
                              'be, and SQLite would delete it; move it away or choose another name') from None
            if os.name == 'nt' and ':' in self.path.name:
                raise refused('the name of a new projects store may not contain ":" (Windows would hide it inside '
                              'another file)') from None
            return False
        except OSError:
            raise refused('the projects store path is not usable') from None
        if _is_link(st, self.path):
            raise refused('the projects store must not be a symbolic link, junction or reparse point')
        if not stat.S_ISREG(st.st_mode):
            raise refused('the projects store path is not a regular file')
        self._check_header()
        return True

    def _check_header(self):
        """Refuse a WAL-mode SQLite file from its first bytes, before SQLite opens it. Anything undecidable here
        (short read, other bytes) is left to the SQLite checks."""
        try:
            with open(self.path, 'rb') as f:
                head = f.read(20)
        except OSError:
            raise refused('the projects store path is not usable') from None
        if len(head) == 20 and head.startswith(_SQLITE_MAGIC) and head[18:20] != b'\x01\x01':
            raise refused('the file is a WAL-mode database; MCL projects stores use journal_mode=DELETE '
                          '(catalogs and libraries are WAL files and are never written here)')

    def _recover(self):
        """Finish what an interrupted write left: SQLite puts the file back as it was before that write. Playing a journal
        back writes, so the file is first recognized on a private temporary copy of it and its journal, which SQLite
        recovers: half-written pages may not be readable as they are (a cut VACUUM leaves them), and a file that is not a
        projects store keeps its bytes and its journal."""
        path = str(Path(self.path).absolute())
        try:
            with tempfile.TemporaryDirectory(prefix='mcl-') as box:
                copy = os.path.join(box, 'copy')
                for suffix in ('', '-journal'):
                    try:
                        shutil.copyfile(path + suffix, copy + suffix)
                    except FileNotFoundError:
                        return      # another program recovered it meanwhile: the caller looks at it again
                c = sqlite3.connect(copy)
                try:
                    contract_of(c)
                finally:
                    c.close()
            c = sqlite3.connect(Path(path).as_uri() + '?mode=rw', uri=True, timeout=BUSY_MS / 1000)
            try:
                c.execute('SELECT count(*) FROM sqlite_master').fetchone()    # this read is what makes SQLite recover it
            finally:
                c.close()
        except (sqlite3.Error, OSError):
            raise refused('the last write to this file was interrupted and it could not be recovered; repeat once. Keep the '
                          '-journal file next to it: it holds what is missing', reason='STORE_INTERRUPTED_WRITE') from None

    def _verify_existing(self):
        """Return True if the file already is a projects store, False if it is an empty file (to initialise)."""
        try:
            return self._identify_read_only()
        except sqlite3.OperationalError:     # only interrupted() gets here
            self._recover()
        try:
            return self._identify_read_only()
        except sqlite3.OperationalError as e:
            raise _map_operational(e) from None

    def _identify_read_only(self):
        try:
            c = sqlite3.connect(_ro_uri(self.path), uri=True, timeout=BUSY_MS / 1000)
        except sqlite3.Error:
            raise refused('the file is not an MCL projects store') from None
        try:
            return _identify(c)
        except sqlite3.OperationalError as e:
            if interrupted(e):
                raise
            if 'locked' in str(e).lower() or 'busy' in str(e).lower():
                raise unavailable('the projects store is busy; retry later') from None
            raise refused('the file is not an MCL projects store') from None
        except sqlite3.DatabaseError:
            raise refused('the file is not an MCL projects store') from None
        finally:
            c.close()

    # connections ---------------------------------------------------------------------------------------------
    @contextmanager
    def read(self):
        """Yield a read-only connection, or None when the store does not exist (nothing is created)."""
        if not self._check_path():
            yield None
            return
        if not self._verify_existing():
            yield None
            return
        c = sqlite3.connect(_ro_uri(self.path), uri=True, timeout=BUSY_MS / 1000, isolation_level=None)
        try:
            c.row_factory = sqlite3.Row
            try:
                c.execute('BEGIN')       # one snapshot for the integrity check and the reads that follow
                _integrity(c)
            except sqlite3.OperationalError as e:
                raise _map_operational(e) from None
            except sqlite3.DatabaseError:
                raise refused('the file is not an MCL projects store') from None
            yield c
        except sqlite3.OperationalError as e:
            raise _map_operational(e) from None
        finally:
            c.close()

    @contextmanager
    def write(self, create=True):
        """Yield a connection inside BEGIN IMMEDIATE; COMMIT on success, ROLLBACK on any exception.
        With create=False a missing store is NOT_FOUND instead of being created."""
        existed = self._check_path()
        if existed:
            self._verify_existing()
        elif not create:
            raise ServiceError('NOT_FOUND', 'not found')
        try:
            c = sqlite3.connect(self.path, isolation_level=None, timeout=BUSY_MS / 1000)
        except sqlite3.Error:
            raise refused('the projects store could not be opened') from None
        try:
            c.row_factory = sqlite3.Row
            try:
                c.execute(f'PRAGMA busy_timeout={BUSY_MS}')
                # identify the file on THIS connection before any PRAGMA that can rewrite it (journal_mode): the
                # earlier checks ran on another handle, and the file may have been swapped since
                _identify(c)
                c.execute('PRAGMA journal_mode=DELETE')
                c.execute('PRAGMA foreign_keys=ON')
                c.execute('PRAGMA secure_delete=ON')
                c.execute('BEGIN IMMEDIATE')
                if not _identify(c):  # again under the write lock: another writer may have initialised it
                    create_schema(c)
                _integrity(c)
            except sqlite3.OperationalError as e:
                if c.in_transaction:
                    c.execute('ROLLBACK')
                raise _map_operational(e) from None
            except sqlite3.DatabaseError:
                if c.in_transaction:
                    c.execute('ROLLBACK')
                raise refused('the file is not an MCL projects store') from None
            except BaseException:
                if c.in_transaction:
                    c.execute('ROLLBACK')
                raise
            try:
                yield c
                c.execute('COMMIT')
            except BaseException as e:
                if c.in_transaction:
                    c.execute('ROLLBACK')
                if isinstance(e, sqlite3.OperationalError):
                    raise _map_operational(e) from None
                raise
        finally:
            c.close()

    def vacuum(self):
        """VACUUM outside any transaction (used by purge_history). The file is re-identified first: VACUUM rewrites
        the whole file, so it must never reach anything but a projects store."""
        if not self._check_path() or not self._verify_existing():
            raise refused('the file is not an MCL projects store')
        c = sqlite3.connect(self.path, isolation_level=None, timeout=BUSY_MS / 1000)
        try:
            if not _identify(c):
                raise refused('the file is not an MCL projects store')
            c.execute('PRAGMA secure_delete=ON')
            c.execute('VACUUM')
        except sqlite3.OperationalError as e:
            raise _map_operational(e) from None
        finally:
            c.close()


def _map_operational(e):
    msg = str(e).lower()
    if 'locked' in msg or 'busy' in msg:
        return unavailable('the projects store is busy; retry later')
    return ServiceError('UNAVAILABLE', 'the projects store could not be used', None, False)


# --- projects ----------------------------------------------------------------------------------------------
def count_projects(c):
    return c.execute('SELECT count(*) FROM projects').fetchone()[0]


def insert_project(c, pid, name, key, at):
    c.execute('INSERT INTO projects(id,name,name_key,state,created_at,updated_at,archived_at,revision) '
              "VALUES(?,?,?,'active',?,?,NULL,1)", (pid, name, key, at, at))


def get_project(c, pid):
    return c.execute('SELECT p.*, (SELECT count(*) FROM candidates k WHERE k.project_id=p.id) AS candidate_count '
                     'FROM projects p WHERE p.id=?', (pid,)).fetchone()


def list_projects(c, include_archived):
    sql = ('SELECT p.*, (SELECT count(*) FROM candidates k WHERE k.project_id=p.id) AS candidate_count FROM projects p '
           + ('' if include_archived else "WHERE p.state='active' ") + 'ORDER BY p.created_at, p.id')
    return c.execute(sql).fetchall()


def set_name(c, pid, name, key, at):
    c.execute('UPDATE projects SET name=?, name_key=?, updated_at=?, revision=revision+1 WHERE id=?', (name, key, at, pid))


def set_state(c, pid, state, at):
    c.execute('UPDATE projects SET state=?, archived_at=?, updated_at=?, revision=revision+1 WHERE id=?',
              (state, at if state == 'archived' else None, at, pid))


def touch(c, pid, at):
    c.execute('UPDATE projects SET updated_at=?, revision=revision+1 WHERE id=?', (at, pid))


def delete_project(c, pid, at):
    """Remove the project and what hangs from it; leave a tombstone so the id is never used again.
    Execution records and their journal are kept (soft references)."""
    c.execute('INSERT INTO project_tombstones(id, deleted_at) VALUES(?,?)', (pid, at))
    c.execute('DELETE FROM projects WHERE id=?', (pid,))


def is_tombstoned(c, pid):
    return c.execute('SELECT 1 FROM project_tombstones WHERE id=?', (pid,)).fetchone() is not None


# --- candidates --------------------------------------------------------------------------------------------
def count_candidates(c, pid):
    return c.execute('SELECT count(*) FROM candidates WHERE project_id=?', (pid,)).fetchone()[0]


def insert_candidate(c, cid, pid, ref, declared_version_json, review_state, origin, reason, at):
    c.execute('INSERT INTO candidates(id,project_id,observation_id,location_id,declared_version,dataset_token,audit_status,'
              'review_state,origin,reason,added_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
              (cid, pid, ref['observation_id'], ref['location_id'], declared_version_json, ref['dataset_token'],
               ref['audit_status'], review_state, origin, reason, at, at))


def get_candidate(c, pid, cid):
    return c.execute('SELECT * FROM candidates WHERE project_id=? AND id=?', (pid, cid)).fetchone()


def find_candidate_by_observation(c, pid, obs):
    return c.execute('SELECT * FROM candidates WHERE project_id=? AND observation_id=?', (pid, obs)).fetchone()


def list_candidates(c, pid):
    return c.execute('SELECT * FROM candidates WHERE project_id=? ORDER BY added_at, id', (pid,)).fetchall()


def delete_candidate(c, cid):
    c.execute('DELETE FROM candidates WHERE id=?', (cid,))


def set_review_state(c, cid, state, at):
    c.execute('UPDATE candidates SET review_state=?, updated_at=? WHERE id=?', (state, at, cid))


# --- legacy authorizations (contract 0.1 records; never executable, never inserted by this version) ----------
def get_authorization(c, pid, aid):
    """Legacy authorization of THIS project only: a foreign id is indistinguishable from a missing one."""
    return c.execute('SELECT * FROM legacy_authorizations WHERE project_id=? AND id=?', (pid, aid)).fetchone()


def list_authorizations(c, pid):
    return c.execute('SELECT * FROM legacy_authorizations WHERE project_id=? ORDER BY created_at, id', (pid,)).fetchall()


def set_authorization_state(c, aid, state, at):
    c.execute('UPDATE legacy_authorizations SET state=?, decided_at=? WHERE id=?', (state, at, aid))


def revoke_open_legacy(c, at, pid, cid=None):
    """Close every proposed/granted legacy record of a project (or one candidate). Returns the ids."""
    sql = "SELECT id FROM legacy_authorizations WHERE project_id=? AND state IN ('proposed','granted')"
    args = [pid]
    if cid is not None:
        sql += ' AND candidate_id=?'
        args.append(cid)
    ids = [r[0] for r in c.execute(sql + ' ORDER BY id', args)]
    for aid in ids:
        c.execute("UPDATE legacy_authorizations SET state='revoked', decided_at=? WHERE id=?", (at, aid))
    return ids


# --- plans -------------------------------------------------------------------------------------------------
def next_plan_revision(c, cid):
    return c.execute('SELECT COALESCE(MAX(revision), 0) + 1 FROM plans WHERE candidate_id=?', (cid,)).fetchone()[0]


def insert_plan(c, plan_id, pid, cid, revision, sha, text, operation, root_id, target_key, at):
    c.execute('INSERT INTO plans(id,project_id,candidate_id,revision,plan_sha256,plan_json,operation,root_id,target_key,'
              "state,created_at,closed_at) VALUES(?,?,?,?,?,?,?,?,?,'current',?,NULL)",
              (plan_id, pid, cid, revision, sha, text, operation, root_id, target_key, at))


def get_plan(c, pid, plan_id):
    return c.execute('SELECT * FROM plans WHERE project_id=? AND id=?', (pid, plan_id)).fetchone()


def current_plan(c, pid, cid):
    return c.execute("SELECT * FROM plans WHERE project_id=? AND candidate_id=? AND state='current'", (pid, cid)).fetchone()


def count_plans(c, pid, cid=None):
    if cid is None:
        return c.execute('SELECT count(*) FROM plans WHERE project_id=?', (pid,)).fetchone()[0]
    return c.execute('SELECT count(*) FROM plans WHERE project_id=? AND candidate_id=?', (pid, cid)).fetchone()[0]


def list_plans(c, pid, cid, limit, offset):
    if cid is None:
        return c.execute('SELECT * FROM plans WHERE project_id=? ORDER BY created_at, id LIMIT ? OFFSET ?',
                         (pid, limit, offset)).fetchall()
    return c.execute('SELECT * FROM plans WHERE project_id=? AND candidate_id=? ORDER BY revision LIMIT ? OFFSET ?',
                     (pid, cid, limit, offset)).fetchall()


def close_current_plans(c, at, state, pid, cid=None):
    """current -> superseded | invalid for a project or one candidate. Returns the plan ids closed."""
    sql = "SELECT id FROM plans WHERE project_id=? AND state='current'"
    args = [pid]
    if cid is not None:
        sql += ' AND candidate_id=?'
        args.append(cid)
    ids = [r[0] for r in c.execute(sql + ' ORDER BY id', args)]
    for plan_id in ids:
        c.execute("UPDATE plans SET state=?, closed_at=? WHERE id=? AND state='current'", (state, at, plan_id))
    return ids


def insert_review(c, rid, pid, cid, plan_id, sha, actor, at):
    c.execute('INSERT INTO plan_reviews(id,project_id,candidate_id,plan_id,plan_sha256,basis,declared_by,created_at) '
              'VALUES(?,?,?,?,?,?,?,?)', (rid, pid, cid, plan_id, sha, model.REVIEW_BASIS, actor, at))


def get_review(c, plan_id):
    return c.execute('SELECT * FROM plan_reviews WHERE plan_id=?', (plan_id,)).fetchone()


# --- grants (persistent record only; a row is not an authority and nothing here inserts one) -------------------
def get_grant(c, pid, gid):
    return c.execute('SELECT * FROM grants WHERE project_id=? AND id=?', (pid, gid)).fetchone()


def get_grant_by_id(c, gid):
    return c.execute('SELECT * FROM grants WHERE id=?', (gid,)).fetchone()


def list_grants(c, pid, limit, offset):
    return c.execute('SELECT * FROM grants WHERE project_id=? ORDER BY issued_at, id LIMIT ? OFFSET ?',
                     (pid, limit, offset)).fetchall()


def count_grants(c, pid):
    return c.execute('SELECT count(*) FROM grants WHERE project_id=?', (pid,)).fetchone()[0]


def close_live_grants(c, at, state, reason, pid=None, cid=None, plan_id=None, gid=None, not_instance=None):
    """issued -> revoked | expired for the rows that match. Returns [(grant_id, project_id)]. The UPDATE repeats
    the state condition, so a row that another writer closed first is not touched."""
    sql, args = "SELECT id, project_id FROM grants WHERE state='issued'", []
    for col, val in (('project_id', pid), ('candidate_id', cid), ('plan_id', plan_id), ('id', gid)):
        if val is not None:
            sql += ' AND %s=?' % col
            args.append(val)
    if not_instance is not None:
        sql += ' AND authority_instance<>?'
        args.append(not_instance)
    rows = [(r[0], r[1]) for r in c.execute(sql + ' ORDER BY id', args)]
    out = []
    for g, p in rows:
        n = c.execute("UPDATE grants SET state=?, closed_at=?, close_reason=? WHERE id=? AND state='issued'",
                      (state, at, reason, g)).rowcount
        if n == 1:
            out.append((g, p))
    return out


def consume_grant(c, gid, instance, at):
    """Single use: issued -> consumed only if the row is still issued, belongs to this authority instance and was
    issued under the current store generation. Returns 1 if this call consumed it, else 0."""
    return c.execute("UPDATE grants SET state='consumed', closed_at=?, close_reason='consumed' "
                     "WHERE id=? AND state='issued' AND authority_instance=? "
                     "AND generation=(SELECT CAST(value AS INTEGER) FROM meta WHERE key='generation')",
                     (at, gid, instance)).rowcount


# --- executions and their journal ------------------------------------------------------------------------------
def insert_execution(c, eid, g, plan_json, generation_now, at):
    """g: the consumed grant row. The execution repeats its binding (checked by the exec_scope trigger)."""
    c.execute('INSERT INTO executions(id,grant_id,project_id,candidate_id,plan_id,plan_sha256,plan_json,operation,root_id,'
              "target_key,state,cancel_requested,generation,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,'prepared',0,?,?,?)",
              (eid, g['id'], g['project_id'], g['candidate_id'], g['plan_id'], g['plan_sha256'], plan_json,
               g['operation'], g['root_id'], g['target_key'], generation_now, at, at))


def get_execution(c, eid):
    return c.execute('SELECT * FROM executions WHERE id=?', (eid,)).fetchone()


def list_executions(c, pid, limit, offset):
    return c.execute('SELECT * FROM executions WHERE project_id=? ORDER BY created_at, id LIMIT ? OFFSET ?',
                     (pid, limit, offset)).fetchall()


def open_executions(c):
    return c.execute(f'SELECT * FROM executions WHERE state IN {_OPEN} ORDER BY created_at, id').fetchall()


def open_execution_for_target(c, target_key):
    return c.execute(f'SELECT * FROM executions WHERE target_key=? AND state IN {_OPEN}', (target_key,)).fetchone()


def set_execution_state(c, eid, expected, state, at, outcome=None):
    """Compare-and-set on the state. Returns 1 if the execution moved."""
    finished = at if state in model.EXEC_TERMINAL else None
    marks = ','.join('?' * len(expected))
    return c.execute(f'UPDATE executions SET state=?, outcome=COALESCE(?, outcome), updated_at=?, finished_at=? '
                     f'WHERE id=? AND state IN ({marks})', (state, outcome, at, finished, eid) + tuple(expected)).rowcount


def request_cancel(c, at, reason, pid=None, cid=None, plan_id=None, gid=None):
    """Ask every execution that has not reached the commit point to stop. Returns (cancelled ids, ids past commit)."""
    cond, args = '', []
    for col, val in (('project_id', pid), ('candidate_id', cid), ('plan_id', plan_id), ('grant_id', gid)):
        if val is not None:
            cond += ' AND %s=?' % col
            args.append(val)
    pre = [r[0] for r in c.execute(f'SELECT id FROM executions WHERE state IN {_PRE} AND cancel_requested=0' + cond
                                   + ' ORDER BY id', args)]
    late = [r[0] for r in c.execute("SELECT id FROM executions WHERE state='publishing'" + cond + ' ORDER BY id', args)]
    done = []
    for eid in pre:
        n = c.execute(f'UPDATE executions SET cancel_requested=1, cancel_reason=?, updated_at=? '
                      f'WHERE id=? AND state IN {_PRE} AND cancel_requested=0', (reason, at, eid)).rowcount
        if n == 1:
            done.append(eid)
    return done, late


def journal_append(c, eid, at, event, path=None, size=None, sha256=None, dev=None, ino=None, detail=None):
    seq = c.execute('SELECT COALESCE(MAX(seq), 0) + 1 FROM exec_journal WHERE execution_id=?', (eid,)).fetchone()[0]
    c.execute('INSERT INTO exec_journal(execution_id,seq,at,event,path,size,sha256,dev,ino,detail) VALUES(?,?,?,?,?,?,?,?,?,?)',
              (eid, seq, at, event, path, size, sha256, None if dev is None else str(dev),
               None if ino is None else str(ino), detail))
    return seq


def journal(c, eid):
    return c.execute('SELECT * FROM exec_journal WHERE execution_id=? ORDER BY seq', (eid,)).fetchall()


# --- install observations ------------------------------------------------------------------------------------
def insert_observation(c, pid, cid, plan_id, sha, target_key, result, drift, source, counts, at, execution_id=None):
    c.execute('INSERT INTO install_observations(project_id,candidate_id,plan_id,plan_sha256,target_key,result,drift,source,'
              'n_missing,n_extra,n_changed,n_type,execution_id,observed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (pid, cid, plan_id, sha, target_key, result, 1 if drift else 0, source, counts.get('missing', 0),
               counts.get('extra', 0), counts.get('changed', 0), counts.get('type', 0), execution_id, at))


def last_observation(c, plan_id):
    return c.execute('SELECT * FROM install_observations WHERE plan_id=? ORDER BY id DESC LIMIT 1', (plan_id,)).fetchone()


def count_observations(c, pid, plan_id=None):
    if plan_id is None:
        return c.execute('SELECT count(*) FROM install_observations WHERE project_id=?', (pid,)).fetchone()[0]
    return c.execute('SELECT count(*) FROM install_observations WHERE project_id=? AND plan_id=?', (pid, plan_id)).fetchone()[0]


def list_observations(c, pid, plan_id, limit, offset):
    if plan_id is None:
        return c.execute('SELECT * FROM install_observations WHERE project_id=? ORDER BY id LIMIT ? OFFSET ?',
                         (pid, limit, offset)).fetchall()
    return c.execute('SELECT * FROM install_observations WHERE project_id=? AND plan_id=? ORDER BY id LIMIT ? OFFSET ?',
                     (pid, plan_id, limit, offset)).fetchall()


def ever_verified(c, plan_id):
    return c.execute("SELECT 1 FROM install_observations WHERE plan_id=? AND result='VERIFIED' LIMIT 1",
                     (plan_id,)).fetchone() is not None


# --- history -----------------------------------------------------------------------------------------------
def insert_history(c, at, pid, action, subject_id, detail, actor):
    c.execute('INSERT INTO history(at,project_id,action,subject_id,detail,actor) VALUES(?,?,?,?,?,?)',
              (at, pid, action, subject_id, detail, actor))


def list_history(c, pid):
    return c.execute('SELECT * FROM history WHERE project_id=? ORDER BY id', (pid,)).fetchall()


def purge_history(c, pid):
    c.execute('DELETE FROM history WHERE project_id=?', (pid,))


# --- invariants (ADR-AUTH-001 section 5). Used by tests and by `store status`; opening checks only keys --------
_INVARIANTS = (
    ('I1_GRANT_PRECONDITION', """SELECT count(*) FROM grants g
        LEFT JOIN candidates k ON k.id = g.candidate_id LEFT JOIN projects p ON p.id = g.project_id
        LEFT JOIN plans pl ON pl.id = g.plan_id
        WHERE g.state = 'issued' AND (k.review_state IS NOT 'selected' OR p.state IS NOT 'active'
              OR pl.state IS NOT 'current' OR pl.plan_sha256 IS NOT g.plan_sha256)"""),
    ('I2_ONE_LIVE_GRANT', """SELECT count(*) FROM (SELECT 1 FROM grants WHERE state = 'issued'
        GROUP BY project_id, candidate_id, operation HAVING count(*) > 1)"""),
    ('I3_SINGLE_CONSUMPTION', """SELECT count(*) FROM executions e LEFT JOIN grants g ON g.id = e.grant_id
        WHERE g.id IS NOT NULL AND g.state <> 'consumed'"""),
    ('I5_ONE_OPEN_EXECUTION_PER_TARGET', f"""SELECT count(*) FROM (SELECT 1 FROM executions WHERE state IN {_OPEN}
        GROUP BY target_key HAVING count(*) > 1)"""),
    ('I6_ONE_CURRENT_PLAN', """SELECT count(*) FROM (SELECT 1 FROM plans WHERE state = 'current'
        GROUP BY candidate_id HAVING count(*) > 1)"""),
    ('PLAN_OF_INVALID_CANDIDATE', """SELECT count(*) FROM plans pl JOIN candidates k ON k.id = pl.candidate_id
        WHERE pl.state = 'current' AND k.review_state IN ('rejected', 'withdrawn')"""),
)


def invariant_violations(c):
    """Names of the invariants that do not hold (empty list: all hold)."""
    return [name for name, sql in _INVARIANTS if c.execute(sql).fetchone()[0]]
