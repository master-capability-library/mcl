"""Explicit maintenance of the projects store: status, migration 0.1 -> 0.2 and adoption of a restored copy.

None of this happens as a side effect of opening or listing. Each operation is one BEGIN IMMEDIATE transaction:
it either commits whole or leaves the file as it was.

migrate():
- accepts only a store of contract mcl-projects/0.1 with exactly the tables and columns that contract defined;
- copies projects, candidates and history unchanged (ids, text, dates, provenance) and every authorization as a
  LEGACY_DECLARED_NON_EXECUTABLE record with its stored state;
- creates NO grant, plan, execution or observation: nothing that the old model recorded becomes a live permission;
- verifies row by row what it wrote, the foreign keys and the invariants before committing;
- is idempotent: on a store that is already 0.2 it changes nothing and says so;
- refuses (STORE_VERSION_UNSUPPORTED) the earlier 0.2 candidate without schema revision 2 (F05-005-R1): that format
  was never integrated, and no migration between candidate revisions exists; status() calls it superseded_candidate.

adopt_restored(): to be run after a projects file was put back from a copy. It changes the store generation,
closes every grant row that still says `issued` and marks unfinished executions as needing recovery. It only
removes authority. MCL cannot detect by itself that a file was swapped; see ADR-AUTH-001 section 7.
"""
import sqlite3
from datetime import datetime, timezone

from . import model
from . import projects_store as st
from .errors import ServiceError, refused, unavailable

_V1_TABLES = {
    'meta': ('key', 'value'),
    'projects': ('id', 'name', 'name_key', 'state', 'created_at', 'updated_at', 'archived_at', 'revision'),
    'candidates': ('id', 'project_id', 'observation_id', 'location_id', 'declared_version', 'dataset_token',
                   'audit_status', 'review_state', 'origin', 'reason', 'added_at', 'updated_at'),
    'authorizations': ('id', 'candidate_id', 'scope', 'state', 'expires_at', 'decided_at', 'created_at'),
    'history': ('id', 'at', 'project_id', 'action', 'subject_id', 'detail', 'actor'),
}
_NOTE = ('Authorizations of contract 0.1 were kept as LEGACY_DECLARED_NON_EXECUTABLE records. They were never '
         'authenticated permissions; the migration creates no grant and nothing reads them as authority.')


def _now(now):
    return (now() if now else datetime.now(timezone.utc)).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _checkpoint(name):
    """Named points of the migration. Does nothing; tests replace it to interrupt the transaction."""


def _failed(reason):
    return refused('the projects store could not be migrated; it was left unchanged', reason=reason)


def _map(exc):
    msg = str(exc).lower()
    if isinstance(exc, sqlite3.OperationalError) and ('locked' in msg or 'busy' in msg):
        return unavailable('the projects store is busy; retry later')
    return _failed('STORE_MIGRATION_FAILED')


def _v1_shape_ok(c):
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if tables != set(_V1_TABLES):
        return False
    for name, cols in _V1_TABLES.items():
        if tuple(r[1] for r in c.execute('PRAGMA table_info(%s)' % name)) != cols:
            return False
    if {r[0] for r in c.execute('SELECT key FROM meta')} != {'contract'}:
        return False
    # not a list of what is refused: SQLite also runs a trigger whose kind was written by hand as TRIGGER
    extra = c.execute("SELECT count(*) FROM sqlite_master WHERE type NOT IN ('table','index')").fetchone()[0]
    return extra == 0


def _read_v1(c):
    data = {}
    for name in ('projects', 'candidates', 'authorizations', 'history'):
        cols = ','.join(_V1_TABLES[name])
        data[name] = [tuple(r) for r in c.execute('SELECT %s FROM %s ORDER BY id' % (cols, name))]
    return data


def status(store_path):
    """What the file is, without changing it: {exists, kind, contract, needs_migration, counts, ...}."""
    store = st.ProjectsStore(store_path)
    out = {'operation': 'store_status', 'exists': False, 'kind': 'absent', 'contract': None, 'needs_migration': False,
           'supported_contract': st.CONTRACT}
    if not store._check_path():
        return out
    out['exists'] = True
    try:
        c = sqlite3.connect(st._ro_uri(store.path), uri=True, timeout=st.BUSY_MS / 1000, isolation_level=None)
    except sqlite3.Error:
        raise refused('the file is not an MCL projects store') from None
    try:
        c.execute('BEGIN')
        contract = st.contract_of(c)
        if contract is None:
            out['kind'] = 'empty'
            return out
        out['contract'] = contract
        if contract == st.CONTRACT_V1:
            ok = _v1_shape_ok(c)
            out.update(kind='v1', needs_migration=True, migratable=ok)
            if ok:
                out['counts'] = {n: c.execute('SELECT count(*) FROM %s' % n).fetchone()[0]
                                 for n in ('projects', 'candidates', 'authorizations', 'history')}
            return out
        version = c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        if version is not None and version[0] == st.SCHEMA_VERSION and st.schema_revision(c) != st.SCHEMA_REVISION:
            # the earlier 0.2 candidate (F05-005 before R1): not usable and not migratable; nothing echoes its text
            found = st.schema_revision(c)
            out.update(kind='superseded_candidate', needs_migration=False, migratable=False,
                       schema_revision_found='1' if found is None else 'unknown', supported_revision=st.SCHEMA_REVISION)
            return out
        st._integrity(c)
        out['kind'] = 'current'
        out['schema_version'] = st.SCHEMA_VERSION
        out['generation'] = st.generation(c)
        out['counts'] = {n: c.execute('SELECT count(*) FROM %s' % n).fetchone()[0] for n in st.TABLES if n != 'meta'}
        out['live_grant_rows'] = c.execute("SELECT count(*) FROM grants WHERE state='issued'").fetchone()[0]
        out['open_executions'] = len(st.open_executions(c))
        out['invariant_violations'] = st.invariant_violations(c)
        migrated = c.execute("SELECT value FROM meta WHERE key='migrated_from'").fetchone()
        out['migrated_from'] = migrated[0] if migrated else None
        return out
    except ServiceError:
        raise
    except sqlite3.OperationalError as exc:
        if st.interrupted(exc):
            raise refused('the last write to the projects store was interrupted; the next command that uses the store puts '
                          'it back as it was before that write', reason='STORE_INTERRUPTED_WRITE') from None
        msg = str(exc).lower()
        if 'locked' in msg or 'busy' in msg:
            raise unavailable('the projects store is busy; retry later') from None
        raise refused('the file is not an MCL projects store') from None
    except sqlite3.DatabaseError:
        raise refused('the file is not an MCL projects store') from None
    finally:
        c.close()


def migrate(store_path, now=None):
    """Migrate a 0.1 store to 0.2 in one transaction. Idempotent. Any failure leaves the file unchanged."""
    store = st.ProjectsStore(store_path)
    if not store._check_path():
        raise ServiceError('NOT_FOUND', 'not found')
    at = _now(now)
    try:
        c = sqlite3.connect(store.path, isolation_level=None, timeout=st.BUSY_MS / 1000)
    except sqlite3.Error:
        raise refused('the projects store could not be opened') from None
    try:
        try:
            c.execute(f'PRAGMA busy_timeout={st.BUSY_MS}')
            contract = st.contract_of(c)     # identity first, on this handle, before any PRAGMA that writes
            if contract is None:
                raise refused('the file is empty: there is nothing to migrate', reason='STORE_EMPTY')
            c.execute('PRAGMA journal_mode=DELETE')
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('PRAGMA secure_delete=ON')
            c.execute('BEGIN IMMEDIATE')
            contract = st.contract_of(c)     # again under the write lock
            if contract == st.CONTRACT:
                st._integrity(c)
                c.execute('ROLLBACK')
                return {'operation': 'store_migrate', 'migrated': False, 'already_current': True,
                        'contract': st.CONTRACT, 'executable_grants_created': 0}
            if contract != st.CONTRACT_V1 or not _v1_shape_ok(c):
                raise _failed('STORE_SHAPE_UNEXPECTED')
            data = _read_v1(c)
            project_of = {k[0]: k[1] for k in data['candidates']}
            state_of = {k[0]: k[7] for k in data['candidates']}
            archived = {p[0] for p in data['projects'] if p[3] == 'archived'}
            legacy = []
            for a in data['authorizations']:
                if a[1] not in project_of:
                    raise _failed('LEGACY_ROWS_INCONSISTENT')   # an authorization without its candidate
                legacy.append((a[0], project_of[a[1]], a[1]) + a[2:] + (model.LEGACY_CLASS,))
            _checkpoint('read')
            for name in ('authorizations', 'candidates', 'history', 'projects', 'meta'):   # children first
                c.execute('DROP TABLE %s' % name)
            st.create_schema(c)
            _checkpoint('schema')
            c.executemany('INSERT INTO projects(id,name,name_key,state,created_at,updated_at,archived_at,revision) '
                          'VALUES(?,?,?,?,?,?,?,?)', data['projects'])
            c.executemany('INSERT INTO candidates(id,project_id,observation_id,location_id,declared_version,dataset_token,'
                          'audit_status,review_state,origin,reason,added_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                          data['candidates'])
            c.executemany('INSERT INTO legacy_authorizations(id,project_id,candidate_id,scope,state,expires_at,decided_at,'
                          'created_at,legacy_class) VALUES(?,?,?,?,?,?,?,?,?)', legacy)
            c.executemany('INSERT INTO history(id,at,project_id,action,subject_id,detail,actor) VALUES(?,?,?,?,?,?,?)',
                          data['history'])
            c.executemany('INSERT INTO meta VALUES(?,?)', (('migrated_from', st.CONTRACT_V1), ('migrated_at', at)))
            _checkpoint('copied')
            # verify what was written against what was read, then keys and invariants
            back = {
                'projects': [tuple(r) for r in c.execute(
                    'SELECT id,name,name_key,state,created_at,updated_at,archived_at,revision FROM projects ORDER BY id')],
                'candidates': [tuple(r) for r in c.execute(
                    'SELECT id,project_id,observation_id,location_id,declared_version,dataset_token,audit_status,'
                    'review_state,origin,reason,added_at,updated_at FROM candidates ORDER BY id')],
                'authorizations': [tuple(r) for r in c.execute(
                    'SELECT id,candidate_id,scope,state,expires_at,decided_at,created_at FROM legacy_authorizations ORDER BY id')],
                'history': [tuple(r) for r in c.execute(
                    'SELECT id,at,project_id,action,subject_id,detail,actor FROM history ORDER BY id')],
            }
            if back != data:
                raise _failed('STORE_MIGRATION_VERIFY_FAILED')
            st._integrity(c)
            if st.invariant_violations(c) or c.execute('SELECT count(*) FROM grants').fetchone()[0] \
                    or c.execute('SELECT count(*) FROM plans').fetchone()[0] \
                    or c.execute('SELECT count(*) FROM executions').fetchone()[0]:
                raise _failed('STORE_MIGRATION_VERIFY_FAILED')
            if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise _failed('STORE_MIGRATION_VERIFY_FAILED')
            _checkpoint('verified')
            c.execute('COMMIT')
        except ServiceError:
            if c.in_transaction:
                c.execute('ROLLBACK')
            raise
        except sqlite3.Error as exc:
            if c.in_transaction:
                c.execute('ROLLBACK')
            raise _map(exc) from None
        except BaseException:
            if c.in_transaction:
                c.execute('ROLLBACK')
            raise
    finally:
        c.close()
    open_states = ('proposed', 'granted')
    return {'operation': 'store_migrate', 'migrated': True, 'already_current': False,
            'from_contract': st.CONTRACT_V1, 'contract': st.CONTRACT,
            'counts': {'projects': len(data['projects']), 'candidates': len(data['candidates']),
                       'legacy_authorizations': len(legacy), 'history': len(data['history'])},
            'legacy': {'class': model.LEGACY_CLASS, 'executable': False,
                       'stored_open': sum(1 for a in data['authorizations'] if a[3] in open_states),
                       'open_on_rejected_or_withdrawn': sum(
                           1 for a in data['authorizations']
                           if a[3] in open_states and state_of[a[1]] in ('rejected', 'withdrawn')),
                       'open_in_archived_project': sum(
                           1 for a in data['authorizations'] if a[3] in open_states and project_of[a[1]] in archived)},
            'executable_grants_created': 0, 'note': _NOTE}


def adopt_restored(store_path, now=None):
    """Declare that this projects file was put back from a copy: new generation, no live grant rows, unfinished
    executions marked recovery_required. Only removes authority; never grants or resumes anything."""
    store = st.ProjectsStore(store_path)
    at = _now(now)
    try:
        with store.write(create=False) as c:
            old = st.generation(c)
            c.execute("UPDATE meta SET value=? WHERE key='generation'", (str(old + 1),))
            closed = st.close_live_grants(c, at, 'revoked', 'restore')
            for gid, pid in closed:
                st.insert_history(c, at, pid, 'grant_revoked', gid, 'restore', 'system')
            marked = []
            for e in st.open_executions(c):
                if e['state'] == 'recovery_required':
                    continue
                if st.set_execution_state(c, e['id'], (e['state'],), 'recovery_required', at,
                                          'RESTORED_STATE_UNTRUSTED') == 1:
                    st.journal_append(c, e['id'], at, 'recovery_required', detail='RESTORED_STATE_UNTRUSTED')
                    marked.append(e['id'])
    except ServiceError:
        raise
    except sqlite3.IntegrityError:
        raise refused('the projects store is inconsistent and was not changed', reason='STORE_INTEGRITY') from None
    except sqlite3.Error as exc:
        msg = str(exc).lower()
        if 'locked' in msg or 'busy' in msg:
            raise unavailable('the projects store is busy; retry later') from None
        raise ServiceError('INTERNAL', 'internal error') from None
    return {'operation': 'store_adopt_restored', 'generation': old + 1, 'previous_generation': old,
            'grants_closed': [g for g, _ in closed], 'executions_marked_recovery_required': marked,
            'note': 'Only authority was removed. Files already copied to a destination are not touched.'}
