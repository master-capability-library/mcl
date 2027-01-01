"""One read-only diagnosis of the files a user has: a library, an experience store and a projects store (R15).

Every file is opened by mcl_library/quiet.py, so nothing is created, changed or left behind, not even an SQLite side
file. The report holds fixed codes, counts and the base name of each file; no project name, label, note, reason, skill
name or path is printed, and text found inside a file is never echoed.

The two stores belong to other packages, which this one does not import: STORES states what must be true of their files,
and tests/test_s01_core_diagnosis.py compares it with the schemas of their owners. A clean report means that a file is
readable, whole and of the version this MCL writes; it says nothing about who wrote it.
"""
import os, re, sqlite3, stat
from pathlib import Path

from . import exchange as ex
from . import library as lib
from . import quiet
from .exchange import dbi

STORES = {
    'experience_store': {
        'contract': 'mcl-experience/0.1', 'older': (), 'meta': {}, 'triggers': None,
        'tables': {'meta': ('key', 'value'), 'projects': ('label', 'recording', 'consent_at', 'disabled_at'),
                   'events': ('id', 'at', 'project', 'kind', 'observation_id', 'capability_version', 'dataset_token', 'actor',
                              'authorized_by_user', 'result', 'evidence', 'note')}},
    'project_store': {
        'contract': 'mcl-projects/0.2', 'older': ('mcl-projects/0.1',),
        'meta': {'schema_version': '2', 'schema_revision': '2'},
        'triggers': '247b368c322f19591a1e7161635833332cbbad60cd8e71e06bbc6ffbbe775b2c',   # dbi.trigger_digest of its schema
        'tables': {'meta': ('key', 'value'),
                   'projects': ('id', 'name', 'name_key', 'state', 'created_at', 'updated_at', 'archived_at', 'revision'),
                   'project_tombstones': ('id', 'deleted_at'),
                   'candidates': ('id', 'project_id', 'observation_id', 'location_id', 'declared_version', 'dataset_token',
                                  'audit_status', 'review_state', 'origin', 'reason', 'added_at', 'updated_at'),
                   'legacy_authorizations': ('id', 'project_id', 'candidate_id', 'scope', 'state', 'expires_at', 'decided_at',
                                             'created_at', 'legacy_class'),
                   'plans': ('id', 'project_id', 'candidate_id', 'revision', 'plan_sha256', 'plan_json', 'operation', 'root_id',
                             'target_key', 'state', 'created_at', 'closed_at'),
                   'plan_reviews': ('id', 'project_id', 'candidate_id', 'plan_id', 'plan_sha256', 'basis', 'declared_by',
                                    'created_at'),
                   'grants': ('id', 'project_id', 'candidate_id', 'plan_id', 'plan_sha256', 'operation', 'root_id', 'target_key',
                              'kind', 'state', 'authority_instance', 'generation', 'issued_at', 'expires_at', 'closed_at',
                              'close_reason'),
                   'executions': ('id', 'grant_id', 'project_id', 'candidate_id', 'plan_id', 'plan_sha256', 'plan_json',
                                  'operation', 'root_id', 'target_key', 'state', 'cancel_requested', 'cancel_reason', 'outcome',
                                  'generation', 'created_at', 'updated_at', 'finished_at'),
                   'exec_journal': ('execution_id', 'seq', 'at', 'event', 'path', 'size', 'sha256', 'dev', 'ino', 'detail'),
                   'install_observations': ('id', 'project_id', 'candidate_id', 'plan_id', 'plan_sha256', 'target_key', 'result',
                                            'drift', 'source', 'n_missing', 'n_extra', 'n_changed', 'n_type', 'execution_id',
                                            'observed_at'),
                   'history': ('id', 'at', 'project_id', 'action', 'subject_id', 'detail', 'actor')}},
}
ROLES = ('library', 'experience_store', 'project_store')
SNAPSHOTS = lib.RESEARCH_SNAPSHOTS + ('local',)
MAX_REFERENCES = 100_000   # distinct observation ids compared with the library; above it the comparison is skipped

HELP = {
    'NOT_FOUND': 'there is no file with that name',
    'IS_A_LINK': 'links are not followed; give the file itself',
    'NOT_A_REGULAR_FILE': 'the path is a folder or a device, not a file',
    'EMPTY_FILE': 'the file has no content; restore it from a backup or remove it and create a new one',
    'NOT_SQLITE': 'the file is not an SQLite database, or its first bytes were damaged',
    'UNREADABLE': 'the file could not be read (permissions, a damaged disk or a damaged database)',
    'BUSY': 'another program is writing to the file; repeat when it finishes',
    'WAL_PENDING': 'the library holds changes in its -wal file and its -shm index is missing; run "python -m mcl_library doctor '
                   'LIBRARY" once (it creates that index) and repeat',
    'JOURNAL_PENDING': 'a write was cut short and its -journal file is waiting; do not delete it. For a library, run '
                       '"python -m mcl_library compact LIBRARY" once; for a store, ask for its status with its own '
                       'command. SQLite leaves the file as it was before that write; then repeat',
    'CHANGED_DURING_CHECK': 'another program wrote to the file during the check, so the result was discarded; repeat',
    'WRONG_KIND': 'the file is a database, but not the kind this option expects; see looks_like',
    'INTEGRITY_CHECK_FAILED': 'the database is damaged; restore the library from a backup: python -m mcl_library restore BACKUP '
                              'NEW_LIBRARY',
    'SCHEMA_STATE_INVALID': 'the version of the library and its record of migrations disagree; restore it from a backup',
    'SCHEMA_OUTDATED': 'the library has an older schema; see: python -m mcl_library update-plan LIBRARY',
    'PROFILE_MISMATCH': 'the tables are not the ones of an MCL library of that version; see profile',
    'BROKEN_REFERENCES': 'there are rows that point to rows that do not exist; restore the file from a backup',
    'SEARCH_INDEX_OUT_OF_SYNC': 'the search index does not have one entry per capability; export the library and import it into a '
                                'new one',
    'TRIGGERS_DIFFER': 'the file has triggers that MCL does not create, or lacks some of its own: what is written to it may not be '
                       'what you reviewed; do not write to it. A library can be exported and imported into a new one',
    'TABLES_DIFFER': 'the tables are not the ones of the version the file declares',
    'STORE_MIGRATION_REQUIRED': 'the projects store has the first contract; migrate it with "store migrate" of the projects command',
    'STORE_VERSION_UNSUPPORTED': 'the store was written by another version of MCL',
    'STORE_INCONSISTENT': 'the control data of the store are not valid; it will not be opened by MCL',
    'DELETED_DATA_MAY_REMAIN': 'the file has free pages: a deletion did not finish; delete again with --yes to compact it',
    'UNFINISHED_EXECUTIONS': 'an installation did not finish; see "manager view" of the projects command',
}


def _path_problem(path):
    try:
        st = os.lstat(path)
    except OSError:
        return 'NOT_FOUND'
    if ex._is_link(path, st):
        return 'IS_A_LINK'
    if not stat.S_ISREG(st.st_mode):
        return 'NOT_A_REGULAR_FILE'
    if st.st_size == 0:
        return 'EMPTY_FILE'
    try:
        dbi.read_header(path)
    except dbi.IdentityError:
        return 'NOT_SQLITE'
    except OSError:
        return 'UNREADABLE'
    return None


def _tables(c):
    """Names of the real tables of the file. A view or a virtual table with the name of a store table does not count."""
    return {name for name, (kind, _) in dbi._table_list(c).items() if kind == 'table'}


def _meta(c, tables):
    if 'meta' not in tables or _columns(c, 'meta')[:2] != ('key', 'value'):
        return {}
    return {k: v for k, v in c.execute("SELECT key, value FROM meta WHERE key IN ('contract', 'schema_version', "
                                       "'schema_revision', 'generation')")}


def _columns(c, table):
    """``table`` is always a name of STORES or 'meta', never text read from the file."""
    return tuple(r[1] for r in c.execute(f'PRAGMA table_info({table})'))


def _kind(tables, contract):
    if {'observations', 'source_files'} <= tables:
        return 'library'
    for role, spec in STORES.items():
        if contract == spec['contract'] or contract in spec['older']:
            return role
    return 'unknown'


def _one(cursor):
    return cursor.fetchone()[0]


def _broken_references(c):
    return [] if c.execute('PRAGMA foreign_key_check').fetchone() is None else ['BROKEN_REFERENCES']


def _damage(c):
    return ['INTEGRITY_CHECK_FAILED'] if _one(c.execute('PRAGMA integrity_check')) != 'ok' else _broken_references(c)


def _check_library(c, out):
    out['schema_version'] = _one(c.execute('PRAGMA user_version'))
    try:
        profile = [p for p in ex._library_problems(c) if p != 'TRIGGER']  # health() reports it
    except (TypeError, ValueError):  # a ledger with values of another type
        profile = ['SCHEMA_STATE']
    if profile == ['SCHEMA_STATE']:
        return ['SCHEMA_STATE_INVALID']
    if profile:
        out['profile'] = profile[:20]  # fixed codes about objects of the reference schema, never text of the file
        return ['PROFILE_MISMATCH']
    report = lib.health(c)
    if 'INTEGRITY_CHECK_FAILED' in report['problems']:
        return ['INTEGRITY_CHECK_FAILED']
    by_snapshot = {s: n for s, n in report['observations_by_snapshot'].items() if s in SNAPSHOTS}
    other = sum(report['observations_by_snapshot'].values()) - sum(by_snapshot.values())
    if other:
        by_snapshot['other'] = other
    out['counts'] = {'observations': by_snapshot, 'search_index_rows': report['search_index_rows'],
                     'local_batches': len(report['local_batches']), 'local_import_errors': report['local_import_errors']}
    return [p for p in report['problems'] if p in HELP] + _broken_references(c)


def _check_store(c, role, tables, meta, out):
    spec = STORES[role]
    if meta['contract'] in spec['older']:
        out['contract'] = meta['contract']
        return _damage(c) + ['STORE_MIGRATION_REQUIRED']
    out['contract'] = spec['contract']
    if any(meta.get(k) != v for k, v in spec['meta'].items()):
        return ['STORE_VERSION_UNSUPPORTED']
    if any(t not in tables or _columns(c, t) != cols for t, cols in spec['tables'].items()):
        return ['TABLES_DIFFER']
    problems = _damage(c) + ([] if dbi.trigger_digest(c) == spec['triggers'] else ['TRIGGERS_DIFFER'])
    if role == 'experience_store':
        out['counts'] = {'projects': _one(c.execute('SELECT count(*) FROM projects')),
                         'recording_on': _one(c.execute('SELECT count(*) FROM projects WHERE recording = 1')),
                         'events': _one(c.execute('SELECT count(*) FROM events'))}
        if _one(c.execute('PRAGMA freelist_count')):
            out['warnings'].append('DELETED_DATA_MAY_REMAIN')
        return problems
    generation = meta.get('generation')
    if not isinstance(generation, str) or not re.fullmatch('[0-9]{1,18}', generation) or int(generation) < 1:
        problems.append('STORE_INCONSISTENT')
    out['counts'] = {'projects': _one(c.execute('SELECT count(*) FROM projects')), 'candidates': _one(c.execute('SELECT count(*) FROM candidates')),
                     'plans': _one(c.execute('SELECT count(*) FROM plans')),
                     'unfinished_executions': _one(c.execute('SELECT count(*) FROM executions WHERE finished_at IS NULL'))}
    if out['counts']['unfinished_executions']:
        out['warnings'].append('UNFINISHED_EXECUTIONS')
    return problems


def _references(c, role):
    """Distinct observation ids a store refers to, or None if there are too many to hold."""
    table = 'events' if role == 'experience_store' else 'candidates'
    rows = c.execute(f'SELECT DISTINCT observation_id FROM {table} LIMIT {MAX_REFERENCES + 1}').fetchall()
    return {r[0] for r in rows} if len(rows) <= MAX_REFERENCES else None


def _missing(c, ids):
    """How many of ``ids`` do not name an observation of the library behind ``c``."""
    n = 0
    for i in ids:
        parts = i.split(':', 3) if isinstance(i, str) else []
        if len(parts) != 4 or not _one(c.execute('SELECT count(*) FROM observations WHERE snapshot = ? AND source_id = ?', parts[2:])):
            n += 1
    return n


def _check(role, path, use=None):
    """(report of one file, value of ``use(connection)`` when the file has no problem)."""
    out = {'file': Path(path).name, 'ok': False, 'problems': [], 'warnings': []}
    problem = _path_problem(path)
    if problem:
        out['problems'] = [problem]
        return out, None
    before, value = quiet.state(path), None
    out['bytes'] = before[0][1] if before[0] else None
    try:
        c = quiet.reader(path)
        try:
            tables = _tables(c)
            meta = _meta(c, tables)
            kind = _kind(tables, meta.get('contract'))
            if kind != role:
                out['looks_like'] = kind
                out['problems'] = ['WRONG_KIND']
            elif role == 'library':
                out['problems'] = _check_library(c, out)
            else:
                out['problems'] = _check_store(c, role, tables, meta, out)
            if not out['problems'] and use is not None:
                value = use(c)
        finally:
            c.close()
    except quiet.QuietError as e:
        out['problems'] = [e.code]
    except sqlite3.Error as e:
        text = str(e).lower()
        out['problems'] = ['JOURNAL_PENDING' if quiet.is_interrupted_write(e) else
                           'BUSY' if 'locked' in text or 'busy' in text else 'UNREADABLE']
    except OSError:
        out['problems'] = ['UNREADABLE']
    if quiet.state(path) != before:  # read without locks: what was read may be a mixture
        out = {'file': out['file'], 'ok': False, 'problems': ['CHANGED_DURING_CHECK'], 'warnings': []}
        value = None
    out['ok'] = not out['problems']
    return out, value


def diagnose(library=None, experience_store=None, project_store=None):
    """Check the files that are given (at least one). Returns {'ok', 'diagnosis': {role: report}, 'help', 'note'}."""
    given = {r: p for r, p in zip(ROLES, (library, experience_store, project_store)) if p is not None}
    if not given:
        raise lib.LibraryError('name at least one file: --library, --experience-store or --project-store')
    reports, references = dict.fromkeys(given), {}
    for role in given:
        if role != 'library':
            reports[role], ids = _check(role, given[role], lambda c, r=role: _references(c, r))
            if ids is not None:
                references[role] = ids
    if 'library' in given:  # last: the same pass counts what the stores remember and the library no longer has
        reports['library'], missing = _check('library', library, lambda c: {r: _missing(c, ids) for r, ids in references.items()})
        for role, n in (missing or {}).items():
            reports[role]['observations_not_in_library'] = n
    codes = {x for r in reports.values() for x in r['problems'] + r['warnings']}
    return {'ok': all(r['ok'] for r in reports.values()), 'diagnosis': reports, 'help': {k: HELP[k] for k in HELP if k in codes},
            'note': 'read-only: nothing was created or changed; a clean report does not say who wrote the files, nor whether '
                    'one of them is an older copy put back: what was withdrawn or deleted after that copy would be here again'}
