"""Guided maintenance PLANS for MCL (F05-004, block F). Read-only, dry-run only, standard library only.

Nothing in this module deletes, moves, migrates, restores or writes anything. It describes what a future,
separately authorized step could do, so that the user can review it first:

- ``uninstall_plan``: lists explicitly named artifacts (libraries, project store, experience store, events
  directory, backups) with type, size, optional sha256, proposed action and warnings. Anything it does not
  recognize is reported as ``unknown: not touched``. Links (symlinks, junctions, reparse points) are never followed,
  neither as the named path nor as one of its parent directories. A path declared explicitly keeps its own role even
  when it lies inside another declared directory.
- ``update_plan``: compares a library's schema version with the migrations shipped here and states what a
  migration would need (a verified backup first: a different, self-contained file with the same schema version,
  row counts and content digest). Nothing is applied.

SQLite files are opened through a percent-encoded ``file:`` URI (``Path.as_uri``) so that characters such as ``#``,
``?`` or ``%`` in a path can never drop the read-only parameter or point the connection at another file.

Both are commands of the CLI (python -m mcl_library uninstall-plan | update-plan) and neither runs against a real
installation by itself: the caller must pass explicit absolute paths (the CLI completes a relative path with the
current folder). This module is not imported by mcl_core or mcl_mcp.
"""
import hashlib, json, os, sqlite3, stat, sys
from pathlib import Path

from . import quiet

_CODE = Path(__file__).resolve().parents[1] / 'code'
if str(_CODE) not in sys.path:
    sys.path.insert(0, str(_CODE))
import migrate  # noqa: E402

PLAN_NOTE = ('Dry-run plan. Nothing was deleted, moved, migrated or written. Any real removal or update needs a '
             'separate step with explicit user confirmation; that step is NOT_STARTED.')
ROLES = ('libraries', 'project_store', 'experience_store', 'events_dir', 'backups')
_DB_SUFFIXES = ('', '-wal', '-shm', '-journal')
_DB_EXT = ('.sqlite', '.db', '.sqlite3')
_BACKUP_HINTS = ('.sqlite', '.db', '.gz', '.manifest.json')
MAX_ENTRIES = 5000          # per directory root: bounded listing
MAX_SHA_BYTES = 256 << 20   # sha256 is skipped above this size (reported, not silent)
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
# top-level system or home containers (compared case-insensitively): never an MCL artifact
_CONTAINERS = frozenset({'users', 'home', 'windows', 'usr', 'etc', 'bin', 'program files', 'program files (x86)',
                         'programdata'})


class PlanError(Exception):
    pass


def _is_link(st):
    """Symlink, junction or any reparse point, judged from lstat (never follows)."""
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def _sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def _validate(raw):
    """Explicit, absolute, normalized path without '..' and not a filesystem root. Returns Path or raises PlanError."""
    if isinstance(raw, Path):
        raw = str(raw)
    if not isinstance(raw, str) or not raw or '\x00' in raw:
        raise PlanError('empty or invalid path')
    p = Path(raw)
    if not p.is_absolute():
        raise PlanError('path must be absolute (explicit)')
    if '..' in p.parts:
        raise PlanError("path contains '..'")
    if p.parent == p:
        raise PlanError('a filesystem root cannot be an artifact')
    if p.anchor and len(p.parts) == 2 and p.parts[1].casefold() in _CONTAINERS:
        raise PlanError('system or home container directories are not valid artifacts')
    try:
        home = Path.home()
    except (RuntimeError, KeyError, OSError):
        home = None
    if home is not None and os.path.normcase(str(p)) == os.path.normcase(str(home)):
        raise PlanError('the home directory itself is not a valid artifact')
    return p


def _link_ancestor(p):
    """True if a parent directory of ``p`` (below the filesystem root) is a symlink, junction or reparse point."""
    for anc in p.parents:
        if anc.parent == anc:
            break
        try:
            if _is_link(os.lstat(anc)):
                return True
        except OSError:
            continue
    return False


def _entry(role, path, st, *, with_sha, action, warnings=(), kind=None, recognized=True):
    e = {'role': role, 'path': str(path), 'type': kind or ('directory' if stat.S_ISDIR(st.st_mode) else 'file'),
         'bytes': 0 if stat.S_ISDIR(st.st_mode) else st.st_size, 'action': action, 'recognized': recognized,
         'warnings': list(warnings)}
    if with_sha and kind is None and stat.S_ISREG(st.st_mode):
        if st.st_size > MAX_SHA_BYTES:
            e['sha256'] = None; e['warnings'].append('sha256 skipped: file larger than the plan limit')
        else:
            try:
                e['sha256'] = _sha(path)
            except OSError as ex:  # locked, unreadable or vanished: reported, the rest of the plan survives
                e['sha256'] = None; e['warnings'].append(f'sha256 not computed: file could not be read ({type(ex).__name__})')
    return e


def _classify_file(role, path):
    """(recognized, proposed action, warnings) for a regular file under a role."""
    name = path.name.lower()
    base = name
    for s in ('-wal', '-shm', '-journal'):
        if base.endswith(s):
            base = base[:-len(s)]
    if role in ('libraries', 'experience_store') and base.endswith(_DB_EXT):
        w = ['contains user data; export it first (python -m mcl_library export) and keep a verified backup']
        if role == 'experience_store':
            w = ['experience memory is opt-in user data; deleting runs outside MCL backups, which MCL does not control']
        if name != base:
            w.append('SQLite side file (WAL/SHM/journal): belongs with its database')
        return True, 'would remove (not executed; needs explicit confirmation)', w
    if role == 'project_store' and base.endswith(_DB_EXT + ('.jsonl',)):
        return True, 'would remove (not executed; needs explicit confirmation)', ['project data of the user; deleting a project store never touches the library']
    if role == 'events_dir' and name.endswith('.jsonl'):
        return True, 'would remove (not executed; needs explicit confirmation)', ['event logs are local and optional; no personal path should be inside but this plan does not read them']
    if role == 'backups' and name.endswith(_BACKUP_HINTS):
        return True, 'keep by default (backups are removed only if the user explicitly decides)', ['a backup may be the only copy of the data']
    return False, 'unknown: not touched', ['not recognized for this role']


def _scan_dir(role, root, with_sha, budget, claimed=frozenset()):
    """Bounded, non-recursive-into-links listing of a directory root. Returns (entries, warnings).

    Entries whose normalized path is in ``claimed`` (other declared paths and the companions of declared library
    files) are skipped here: they are listed once, under the role the caller declared for them."""
    entries, warns = [], []
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            it = sorted(os.scandir(d), key=lambda x: x.name)
        except OSError as ex:
            warns.append(f'cannot list a directory ({type(ex).__name__}); not touched')
            continue
        for de in it:
            if os.path.normcase(de.path) in claimed:
                continue
            if budget[0] <= 0:
                warns.append(f'listing truncated at {MAX_ENTRIES} entries; the rest is not listed and not touched')
                return entries, warns
            budget[0] -= 1
            p = Path(de.path)
            try:
                st = de.stat(follow_symlinks=False)
            except OSError as ex:  # vanished or inaccessible between listing and stat
                warns.append(f'cannot stat an entry ({type(ex).__name__}); not touched')
                continue
            if _is_link(st):
                entries.append(_entry(role, p, st, with_sha=False, kind='link', recognized=False,
                                      action='unknown: not touched (link not followed)',
                                      warnings=['symlink, junction or reparse point: never followed, never removed by this plan']))
            elif stat.S_ISDIR(st.st_mode):
                entries.append(_entry(role, p, st, with_sha=False, recognized=False,
                                      action='unknown: not touched (directory itself is kept; only recognized files inside are listed)',
                                      warnings=[]))
                stack.append(p)
            elif stat.S_ISREG(st.st_mode):
                rec, action, w = _classify_file(role, p)
                entries.append(_entry(role, p, st, with_sha=with_sha and rec, action=action, warnings=w, recognized=rec))
            else:
                entries.append(_entry(role, p, st, with_sha=False, kind='other', recognized=False,
                                      action='unknown: not touched', warnings=['not a regular file or directory']))
    return entries, warns


def uninstall_plan(*, libraries=(), project_store=None, experience_store=None, events_dir=None, backups=(), with_sha=False):
    """Dry-run description of what an uninstall WOULD touch. Deletes nothing. Paths must be explicit and absolute.

    Returns a dict with ``artifacts`` (each: role, path, type, bytes, optional sha256, action, recognized, warnings),
    ``rejected`` (paths refused with a reason) and global ``warnings``. Entries outside the indicated paths are never
    listed; links are reported and never followed; unrecognized entries say ``unknown: not touched``.
    """
    declared = []
    for role, value in (('libraries', libraries), ('project_store', project_store), ('experience_store', experience_store),
                        ('events_dir', events_dir), ('backups', backups)):
        if value is None:
            continue
        for v in ([value] if isinstance(value, (str, Path)) else list(value)):
            declared.append((role, v))
    artifacts, rejected, warnings = [], [], []
    seen, budget = set(), [MAX_ENTRIES]
    roots = []
    for role, raw in declared:
        try:
            p = _validate(raw)
        except PlanError as ex:
            rejected.append({'role': role, 'path': str(raw)[:200], 'reason': str(ex)}); continue
        key = os.path.normcase(str(p))
        if key in seen:
            warnings.append(f'duplicate path listed once ({role})'); continue
        seen.add(key); roots.append((role, p))
    # A declared path nested inside another declared directory keeps ITS role: directory scans skip every declared
    # path and the companions of declared library files (review finding: a declared backup inside a declared library
    # directory was proposed for removal under the library role).
    claimed = set(seen)
    for role, p in roots:  # companions are claimed only when the library branch below will list them
        if role != 'libraries' or not _classify_file(role, p)[0] or _link_ancestor(p):
            continue
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode) and not _is_link(st):
            claimed.update(os.path.normcase(str(p) + suf) for suf in _DB_SUFFIXES[1:])
    claimed = frozenset(claimed)
    for role, p in roots:
        if _link_ancestor(p):
            artifacts.append({'role': role, 'path': str(p), 'type': 'behind_link', 'bytes': 0, 'recognized': False,
                              'action': 'unknown: not touched (path traverses a link)',
                              'warnings': ['a parent directory is a symlink, junction or reparse point: the real location '
                                           'is elsewhere and is never inspected or removed by this plan']})
            continue
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            artifacts.append({'role': role, 'path': str(p), 'type': 'missing', 'bytes': 0, 'recognized': False,
                              'action': 'nothing to do (path does not exist)', 'warnings': []}); continue
        except OSError as ex:
            rejected.append({'role': role, 'path': str(p), 'reason': f'cannot stat ({type(ex).__name__})'}); continue
        if _is_link(st):
            artifacts.append(_entry(role, p, st, with_sha=False, kind='link', recognized=False,
                                    action='unknown: not touched (link not followed)',
                                    warnings=['the indicated path is a symlink, junction or reparse point; its target is never inspected or removed']))
            continue
        if stat.S_ISDIR(st.st_mode):
            ents, w = _scan_dir(role, p, with_sha, budget, claimed)
            artifacts.append(_entry(role, p, st, with_sha=False, recognized=True,
                                    action='directory kept by this plan; only recognized files inside are candidates',
                                    warnings=[]))
            artifacts.extend(ents); warnings.extend(w)
        elif stat.S_ISREG(st.st_mode):
            rec, action, w = _classify_file(role, p)
            artifacts.append(_entry(role, p, st, with_sha=with_sha and rec, action=action, warnings=w, recognized=rec))
            if role == 'libraries' and rec:  # companions of a named database are part of it
                for suf in _DB_SUFFIXES[1:]:
                    q = Path(str(p) + suf)
                    try:
                        qs = os.lstat(q)
                    except OSError:
                        continue
                    if _is_link(qs):
                        artifacts.append(_entry(role, q, qs, with_sha=False, kind='link', recognized=False,
                                                action='unknown: not touched (link not followed)', warnings=['link not followed']))
                    elif stat.S_ISREG(qs.st_mode):
                        _, a2, w2 = _classify_file(role, q)
                        artifacts.append(_entry(role, q, qs, with_sha=False, action=a2, warnings=w2))
        else:
            artifacts.append(_entry(role, p, st, with_sha=False, kind='other', recognized=False,
                                    action='unknown: not touched', warnings=['not a regular file or directory']))
    # collapse artifacts listed twice (nested declarations)
    uniq, keys = [], set()
    for a in artifacts:
        k = os.path.normcase(a['path'])
        if k in keys:
            warnings.append('an artifact reachable from two declared paths is listed once'); continue
        keys.add(k); uniq.append(a)
    total = sum(a['bytes'] for a in uniq if a['action'].startswith('would remove'))
    return {'mode': 'dry-run', 'deletes_nothing': True, 'note': PLAN_NOTE, 'artifacts': uniq, 'rejected': rejected,
            'warnings': sorted(set(warnings)), 'summary': {
                'would_remove': sum(1 for a in uniq if a['action'].startswith('would remove')),
                'would_remove_bytes': total,
                'unknown_not_touched': sum(1 for a in uniq if a['action'].startswith('unknown')),
                'rejected': len(rejected)},
            'prerequisites': ['export the library (mcl-exchange) and verify a backup before any real removal',
                              'explicit user confirmation per artifact (not implemented)',
                              'removal of experience memory and event logs is a separate, explicit decision']}


def _wal_nonempty(p):
    try:
        return os.lstat(str(p) + '-wal').st_size > 0
    except OSError:
        return False


def _ro(path):
    """Read-only connection that leaves no trace (mcl_library/quiet.py): the URI is percent-encoded (review finding: a
    raw ``file:{path}`` URI let '#', '?' or '%XX' in a path drop the read-only parameter and open ANOTHER file
    read-write-create) and no -shm or -wal is created or rewritten. A WAL with pending frames and no -shm raises
    QuietError instead of creating the index. Without pending frames the file is read with no lock: a plan computed
    while another process writes may be inaccurate (never harmful: nothing is written)."""
    return quiet.reader(path)


def _content_digest(c):
    """sha256 over the content identity of a library: (snapshot, source_id, row_sha256) of every observation and
    every source file row, fully ordered. Equal digests mean the same rows, not merely the same counts."""
    h = hashlib.sha256()
    h.update(b'observations(snapshot,source_id,row_sha256)\n')
    for row in c.execute('SELECT snapshot, source_id, row_sha256 FROM observations ORDER BY snapshot, source_id'):
        h.update(json.dumps(row, ensure_ascii=False).encode('utf-8')); h.update(b'\n')
    h.update(b'source_files(snapshot,archive,member,sha256,bytes)\n')
    for row in c.execute('SELECT snapshot, archive, member, sha256, bytes FROM source_files '
                         'ORDER BY snapshot, archive, member, sha256, bytes'):
        h.update(json.dumps(row, ensure_ascii=False).encode('utf-8')); h.update(b'\n')
    return h.hexdigest()


def _verify_backup(backup, library_st, library_version, library_counts, library_digest):
    """Read-only check of a candidate backup file. Returns a dict; never raises for ordinary problems.

    Verified means: an explicit absolute path to a regular, self-contained file (no link, empty WAL) that is NOT the
    library itself (nor a hard link or alias of it), passes integrity_check, and has the same schema version, row
    counts and content digest as the library."""
    r = {'path': str(backup)[:300], 'exists': False, 'verified': False, 'problems': []}
    try:
        b = _validate(backup)
    except PlanError as ex:
        r['problems'].append(f'backup path rejected: {ex}'); return r
    r['path'] = str(b)
    try:
        st = os.lstat(b)
    except OSError:
        r['problems'].append('backup file not found'); return r
    r['exists'] = True
    if _is_link(st) or not stat.S_ISREG(st.st_mode):
        r['problems'].append('backup must be a regular file (links are not followed)'); return r
    if os.path.samestat(st, library_st):
        r['problems'].append('the backup is the same file as the library (same path, alias or hard link): not a copy'); return r
    r['bytes'] = st.st_size
    if _wal_nonempty(b):
        r['problems'].append('the backup has a non-empty WAL: the file alone is not a self-contained backup'); return r
    try:
        c = _ro(b)
        try:
            r['integrity_check'] = c.execute('PRAGMA integrity_check').fetchone()[0]
            r['user_version'] = c.execute('PRAGMA user_version').fetchone()[0]
            r['counts'] = {t: c.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in library_counts}
            r['content_digest'] = _content_digest(c)
        finally:
            c.close()
        r['sha256'] = _sha(b)
    except sqlite3.Error as ex:
        r['problems'].append(f'not a readable SQLite database ({type(ex).__name__})'); return r
    except (OSError, quiet.QuietError) as ex:
        r['problems'].append(f'backup could not be read ({type(ex).__name__})'); return r
    if r['integrity_check'] != 'ok':
        r['problems'].append('integrity_check is not ok')
    if r['user_version'] != library_version:
        r['problems'].append('backup schema version differs from the library')
    if r['counts'] != library_counts:
        r['problems'].append('row counts differ from the library (backup is stale or different)')
    elif r['content_digest'] != library_digest:
        r['problems'].append('content differs from the library (row hashes or source files differ)')
    r['verified'] = not r['problems']
    return r


def update_plan(library, *, backup=None, migrations_dir=None):
    """Dry-run: current schema version vs pending migrations, and whether a verified backup is in place.

    Applies nothing. ``ready_to_apply`` is only True when a migration is pending AND the supplied backup is a
    different, self-contained regular file that passes integrity_check with the same schema version, row counts and
    content digest as the library (see ``_verify_backup``). The apply step itself (code/migrate.py --backup) is not
    run here.
    """
    p = _validate(library)
    mdir = Path(migrations_dir) if migrations_dir else _CODE / 'migrations'
    plan = {'mode': 'dry-run', 'applied': False, 'note': PLAN_NOTE, 'library': str(p), 'requires_verified_backup': True}
    try:
        st = os.lstat(p)
    except OSError:
        plan['status'] = 'error'; plan['error'] = 'library not found'; plan['ready_to_apply'] = False; return plan
    if _is_link(st) or not stat.S_ISREG(st.st_mode):
        plan['status'] = 'error'; plan['error'] = 'library path must be a regular file (links are not followed)'
        plan['ready_to_apply'] = False; return plan
    plan['wal_nonempty'] = _wal_nonempty(p)
    if plan['wal_nonempty']:
        plan['warnings'] = ['the WAL holds frames: close writers and checkpoint before backing up or migrating']
    digest = None
    try:
        c = _ro(p)
        try:
            current, pending, found = migrate.status(c, mdir)
            counts = {t: c.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('observations', 'source_files')}
            if pending and backup is not None:
                digest = _content_digest(c)
        finally:
            c.close()
    except (ValueError, sqlite3.Error, OSError, quiet.QuietError) as ex:
        plan['status'] = 'error'
        plan['error'] = quiet.INTERRUPTED if quiet.is_interrupted_write(ex) else f'{type(ex).__name__}: {str(ex)[:300]}'
        plan['ready_to_apply'] = False
        return plan
    plan.update({'current_schema': current, 'latest_schema': max(found) if found else 1, 'counts': counts,
                 'pending': [{'version': v, 'file': found[v].name, 'sha256': _sha(found[v])} for v in pending]})
    if not pending:
        plan['status'] = 'up_to_date'; plan['ready_to_apply'] = False
        plan['next_step'] = 'nothing to apply'
        return plan
    plan['status'] = 'migrations_pending'
    if backup is None:
        plan['backup'] = {'verified': False, 'problems': ['no backup supplied']}
        plan['ready_to_apply'] = False
        plan['next_step'] = 'create a verified backup first: python -m mcl_library backup LIBRARY DEST'
        return plan
    plan['content_digest'] = digest
    plan['backup'] = _verify_backup(backup, st, current, counts, digest)
    plan['ready_to_apply'] = bool(plan['backup']['verified'])
    plan['next_step'] = ('review this plan, then apply with code/migrate.py --backup <backup> (requires explicit confirmation; not run here)'
                         if plan['ready_to_apply'] else 'fix the backup problems listed above; nothing is applied')
    return plan
