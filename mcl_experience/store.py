"""Local, opt-in experience memory (contract mcl-experience/0.1). Standard library only.

A separate SQLite file, never the catalog. Nothing is written unless the user enabled recording for that project:
with recording off, record() returns NOT_RECORDED and does not even create the file. No queries, prompts, files,
code or paths are stored; the only free text is an optional note (max 500 chars) that is refused if it looks like a
secret, an e-mail or a local path. Deleting runs VACUUM so the rows leave the file (backups made by the user are
outside MCL's control and are documented as such).
"""
import hashlib, json, os, re, secrets, shutil, sqlite3, stat, tempfile, time
from pathlib import Path

CONTRACT = 'mcl-experience/0.1'
KINDS = ('considered', 'selected', 'authorization_granted', 'authorization_revoked', 'installed_verified', 'used', 'outcome', 'error')
RESULTS = ('helped', 'partial', 'not_helped', 'unknown')
EVIDENCE = ('test_passed', 'measured', 'user_statement', 'agent_assessment', 'none')
ACTORS = ('user', 'agent')
_LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}')
_TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+#/@-]{0,127}')
_OBS = re.compile(r'mcl:obs:(claude-I\+II|gpt-I|gpt-II|local):[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
# S01: what _SENSITIVE lets through in a note. The rules of the services layer (not imported here),
# but a long run counts as a key only if it mixes letters and digits, so that long hyphenated words are still notes.
_KEEP_OUT = re.compile(
    r'(?:^|[\s"\'(])[A-Za-z]:[\\/]|\\\\|(?:^|\s)(?:~/|\.\./|\./|/[A-Za-z0-9_.-]+/)|'       # local paths
    r'(?i:\bA[KS]IA[A-Z0-9]{16}\b|\bpasswd\s*[:=])|\b(?=[A-Za-z+/_-]*[0-9])(?=[0-9+/_-]*[A-Za-z])[A-Za-z0-9+/_-]{32,}')     # keys without a separator
_SENSITIVE = re.compile(r'(?i)([A-Z]:\\|\\\\[^\\]+\\|/ho' r'me/|/Us' r'ers/|~/|[\w.+-]+@[\w-]+\.[\w.]+|-----BEGIN|'
                        r'\b(sk|pk|ghp|gho|xox[abp]|AKIA)[-_][A-Za-z0-9]{8,}|\b(api[_-]?key|password|secret|token)\s*[:=])')
SCHEMA = f"""
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE projects(label TEXT PRIMARY KEY, recording INTEGER NOT NULL CHECK(recording IN (0,1)),
  consent_at TEXT, disabled_at TEXT);
CREATE TABLE events(
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, project TEXT NOT NULL REFERENCES projects(label),
  kind TEXT NOT NULL CHECK(kind IN {KINDS}),
  observation_id TEXT NOT NULL, capability_version TEXT, dataset_token TEXT,
  actor TEXT NOT NULL CHECK(actor IN {ACTORS}),
  authorized_by_user INTEGER CHECK(authorized_by_user IN (0,1)),
  result TEXT CHECK(result IN {RESULTS}), evidence TEXT CHECK(evidence IN {EVIDENCE}),
  note TEXT CHECK(note IS NULL OR length(note) <= 500),
  CHECK(kind <> 'used' OR coalesce(authorized_by_user, 0) = 1),  -- NULL must not pass (SQLite CHECK treats NULL as true)
  CHECK((kind = 'outcome') = (result IS NOT NULL AND evidence IS NOT NULL)));
CREATE INDEX ev_project ON events(project, at);
CREATE INDEX ev_obs ON events(observation_id);
"""


class ExperienceError(Exception):
    pass


EXPORT_FORMAT = 'mcl-experience-export/2'  # /1 (F05-002..F05-004): no format, count or complete keys; at most 500 events
_PAGE = 500
_COLS = ('id', 'at', 'project', 'kind', 'observation_id', 'capability_version', 'dataset_token', 'actor',
         'authorized_by_user', 'result', 'evidence', 'note')
_SELECT = 'SELECT ' + ','.join(_COLS) + ' FROM events'
_TABLES = {'meta': ('key', 'value'), 'projects': ('label', 'recording', 'consent_at', 'disabled_at'), 'events': _COLS}
_ASC, _DESC = 'id ascending (oldest first)', 'id descending (newest first)'


def _clamp(limit):
    return max(1, min(int(limit), 500))


def _where(project, observation_id):
    q, a = ' WHERE 1=1', []
    if project is not None:
        q += ' AND project=?'; a.append(_label(project))
    if observation_id is not None:
        q += ' AND observation_id=?'; a.append(observation_id)
    return q, a


def _dump_event(f, event, first):
    f.write(('' if first else ',\n') + json.dumps(event, ensure_ascii=False))


def _now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


# F05-004-R1.1 (GPT-R1-05): the export is written to a temporary file of its own and only gets its final name once it
# is complete, closed and verified. Standard library only; this package does not depend on mcl_library.
_TMP_ATTEMPTS = 8
_TRAILER = '\n], "count": %d, "complete": true}\n'


class _HashingWriter:
    """Text-to-UTF-8 writer that hashes exactly the bytes it writes."""

    def __init__(self, raw):
        self.raw, self.sha, self.newlines = raw, hashlib.sha256(), 0

    def write(self, s):
        b = s.encode('utf-8')
        self.sha.update(b)
        self.newlines += b.count(b'\n')
        self.raw.write(b)
        return len(s)


def _is_link(path, st):
    if stat.S_ISLNK(st.st_mode) or os.path.isjunction(path):
        return True
    return bool(getattr(st, 'st_file_attributes', 0) & 0x400 and getattr(st, 'st_reparse_tag', 0) & 0x20000000)


def _link_on_the_way(directory):
    for d in (directory, *directory.parents):
        if d.parent == d:
            break
        try:
            if _is_link(d, os.lstat(d)):
                return True
        except OSError:
            return True
    return False


def _owned(path, ident):
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and not _is_link(path, st) and (st.st_dev, st.st_ino) == ident


def _open_own_temp(parent, stem):
    """A new file created exclusively with a random name next to the export; returns (path, binary file, identity).
    A taken name is skipped without being opened or removed."""
    for _ in range(_TMP_ATTEMPTS):
        tmp = parent / f'.{stem}.mcl-export-{secrets.token_hex(16)}.tmp'
        try:
            f = open(tmp, 'xb')
        except FileExistsError:
            continue
        st = os.fstat(f.fileno())
        return tmp, f, (st.st_dev, st.st_ino)
    raise ExperienceError('no free temporary name next to the export file; nothing was written')


def _verify_written(tmp, sha, newlines, n):
    """Re-read the closed temporary file: same bytes as written (sha256), one line per event plus the head and the
    trailer, and the trailer of a complete export with this count. Bounded memory (chunks)."""
    h, lines, tail = hashlib.sha256(), 0, b''
    with open(tmp, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
            lines += chunk.count(b'\n')
            tail = (tail + chunk)[-128:]
    expected_lines = n + 2 if n else 3
    if h.hexdigest() != sha or lines != newlines or lines != expected_lines or \
            not tail.endswith((_TRAILER % n).encode('utf-8')):
        raise ExperienceError('the export file did not verify after writing; nothing was published')


def _refuse_stream_name(path):
    if os.name == 'nt' and ':' in path.name:
        raise ExperienceError('the name may not contain ":" (Windows would hide the file inside another one)')


def _publish(tmp, dest, ident):
    """Final name WITHOUT ever replacing a file (hard link, or Windows rename; never os.replace); then ``dest`` must be
    the verified file. Returns warnings (only about cleaning up the temporary name)."""
    linked = True
    try:
        os.link(tmp, dest)
    except FileExistsError:
        raise ExperienceError('export file already exists; MCL never overwrites it') from None
    except OSError:
        if os.name != 'nt':
            raise ExperienceError('this file system cannot publish the export without risking an overwrite') from None
        try:
            os.rename(tmp, dest)
        except FileExistsError:
            raise ExperienceError('export file already exists; MCL never overwrites it') from None
        linked = False
    if not _owned(dest, ident):
        raise ExperienceError('the export name does not point to the verified file after publishing (changed by '
                              'another process?); do not use it')
    if not linked:
        return []
    if not _owned(tmp, ident):
        return ['the temporary name no longer points to the export; it was left in place']
    try:
        os.unlink(tmp)
    except OSError:
        return ['the temporary file could not be removed after publishing; it is a duplicate of the export']
    return []


def _looks_private(text):
    """Only for text that comes in now. What was recorded before these rules must still be read, checked and deleted."""
    return _KEEP_OUT.search(text) is not None


def _event_problem(e):
    """Why the values of an event are outside contract 0.1, or None. The same rules for record() and verify_export()."""
    if e['kind'] not in KINDS or e['actor'] not in ACTORS:
        return f'kind must be one of {KINDS}; actor one of {ACTORS}'
    if not isinstance(e['observation_id'], str) or not _OBS.fullmatch(e['observation_id']):
        return 'observation_id must be an MCL observation id (mcl:obs:...)'
    for name in ('capability_version', 'dataset_token'):
        if e[name] is not None and not (isinstance(e[name], str) and _TOKEN.fullmatch(e[name])):
            return f'{name} must be a short token (commit, hash or version)'
    if e['note'] is not None:
        if not isinstance(e['note'], str) or len(e['note']) > 500:
            return 'note: at most 500 characters'
        if _SENSITIVE.search(e['note']):
            return 'note refused: it looks like a path, e-mail or secret; rephrase without it'
    if e['kind'] == 'used' and e['authorized_by_user'] != 1:
        return 'a use event needs the user\'s authorization (authorized_by_user=True)'
    if e['kind'] == 'outcome' and e['actor'] == 'agent' and e['evidence'] == 'user_statement':
        return 'an agent cannot record a user statement; the user records it'
    return None


def _label(project):
    if not isinstance(project, str) or not _LABEL.fullmatch(project) or _SENSITIVE.search(project):
        raise ExperienceError('project label: 1-64 letters, digits, space . _ - (no paths or e-mails)')
    return project


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def _check_header(self):
        """F05-004-R1 (finding F-09): refuse from the first bytes, BEFORE SQLite opens the file, so that no -wal/-shm can
        appear next to a file that is refused. Same rule as the services layer's ProjectsStore: experience stores use
        journal_mode=DELETE, while catalogs and libraries are WAL files. An empty file is a new store."""
        try:
            with open(self.path, 'rb') as f:
                head = f.read(100)
        except OSError:
            raise ExperienceError('the experience store cannot be read') from None
        if not head:
            return
        if not any(head) and os.path.exists(str(self.path) + '-journal'):
            return  # a creation that was cut short before its first page: _known() looks at what SQLite makes of it
        if len(head) < 100 or not head.startswith(b'SQLite format 3\x00'):
            raise ExperienceError('this file is not an MCL experience store (not an SQLite database)')
        if head[18] == 2 or head[19] == 2:
            raise ExperienceError('this file is a WAL-mode database, not an MCL experience store (they use '
                                  'journal_mode=DELETE; catalogs and libraries are WAL files and are never written here)')

    @staticmethod
    def _identify(c):
        """True: a store of this contract. False: a database without tables. Anything else is refused: this class writes to
        the file and deletes from it (S01: two tables called events and projects were enough to be taken for a store)."""
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite~_%' ESCAPE '~'")}
        if not tables:
            return False
        if 'observations' in tables or any(t not in tables or tuple(r[1] for r in c.execute(f'PRAGMA table_info({t})')) != cols
                                           for t, cols in _TABLES.items()):
            raise ExperienceError('this file is not an MCL experience store (catalogs are never written here)')
        if [r[0] for r in c.execute("SELECT value FROM meta WHERE key='contract'")] != [CONTRACT]:
            raise ExperienceError(f'the contract of this experience store is not {CONTRACT}; it was not opened')
        # Whatever is not a table or an index exactly as SQLite writes them: a trigger edited by hand can say another type.
        if c.execute("SELECT 1 FROM sqlite_master WHERE ((type='table' AND sql GLOB 'CREATE TABLE *') OR (type='index' AND (sql IS NULL "
                     "OR sql GLOB 'CREATE INDEX *' OR sql GLOB 'CREATE UNIQUE INDEX *'))) IS NOT 1").fetchone():
            raise ExperienceError('this experience store has a trigger, and MCL never creates one: it could keep what you delete; '
                                  'it was not opened')
        return True

    def _known(self):
        """_identify() without changing the file. If the last write was cut short (a killed process, a power loss), SQLite must
        play back the -journal before anybody reads, and a read-only connection cannot. The file is then recognized on a
        private temporary copy: half-written pages may not be readable as they are, and a file of another program keeps
        its bytes and its journal. A writer that is still alive holds a lock and never gives this answer."""
        path = self.path.resolve()
        # Percent-encoded URI (F05-004 fix): a raw `file:{path}` let '#' or '%XX' open ANOTHER file read-write.
        c = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
        try:
            return self._identify(c)
        except sqlite3.OperationalError as e:
            if getattr(e, 'sqlite_errorcode', None) != sqlite3.SQLITE_READONLY_ROLLBACK:
                raise
        finally:
            c.close()
        try:
            with tempfile.TemporaryDirectory(prefix='mcl-') as d:
                for suffix in ('', '-journal'):
                    shutil.copyfile(str(path) + suffix, os.path.join(d, 'copy' + suffix))
                c = sqlite3.connect(os.path.join(d, 'copy'))
                try:
                    return self._identify(c)
                finally:
                    c.close()
        except (sqlite3.Error, OSError):
            raise ExperienceError('the last write to this file was cut short and it could not be recognized as an experience '
                                  'store; nothing was changed. Repeat once, and keep the -journal file next to it: it holds '
                                  'what is missing') from None

    def _connect(self, create=False):
        """A connection to the store, or None if there is no store yet: no file, or an empty one. Only enable() creates
        it (S01: any other call used to write the schema in an empty file nobody had consented to)."""
        # Looked at BEFORE the file: a store that another process is creating exists before its journal, so a side file
        # seen without its database is an old one, and SQLite would delete it.
        waiting = any(os.path.lexists(str(self.path) + s) for s in ('-journal', '-wal', '-shm'))
        try:
            size = os.stat(self.path).st_size
        except OSError:
            size = None
        if size:
            self._check_header()
            if not self._known() and not create:
                return None  # a database without tables is as empty as an empty file
        else:
            if not create:
                return None
            if not self.path.parent.is_dir():
                raise ExperienceError('the folder of the experience store does not exist')
            _refuse_stream_name(self.path)
            if waiting and size is None:
                raise ExperienceError('a -journal, -wal or -shm file of that name is waiting next to the new store and '
                                      'SQLite would delete it; move it away or choose another name')
        c = sqlite3.connect(self.path, isolation_level=None)
        try:
            known = self._identify(c)  # again on the write connection, before any PRAGMA rewrites the header
            if not known and not create:  # it was a store a moment ago
                c.close()
                return None
            c.execute('PRAGMA journal_mode=DELETE')  # no WAL sidecar keeps deleted pages around
            c.execute('PRAGMA secure_delete=ON').fetchall()  # on EVERY connection: inserting also moves text between pages
            c.execute('PRAGMA foreign_keys=ON')
            if not known:
                self._create(c)
            return c
        except BaseException:
            c.close()
            raise

    def _create(self, c):
        """The schema, once: another program may be creating the same store, so it is looked at again with the write lock."""
        c.execute('BEGIN IMMEDIATE')
        if not self._identify(c):
            for statement in SCHEMA.split(';'):
                c.execute(statement)
            c.execute("INSERT INTO meta VALUES('contract',?),('created_at',?)", (CONTRACT, _now()))
        c.execute('COMMIT')

    # consent -------------------------------------------------------------------------------------------------
    def enable(self, project):
        c = self._connect(create=True)
        try:
            c.execute('INSERT INTO projects(label,recording,consent_at,disabled_at) VALUES(?,1,?,NULL) '
                      'ON CONFLICT(label) DO UPDATE SET recording=1, consent_at=excluded.consent_at, disabled_at=NULL',
                      (_label(project), _now()))
        finally:
            c.close()
        return self.status(project)

    def disable(self, project):
        c = self._connect()
        if c is None:
            return {'project': project, 'recording': False, 'store_exists': False}
        try:
            c.execute('UPDATE projects SET recording=0, disabled_at=? WHERE label=?', (_now(), _label(project)))
        finally:
            c.close()
        return self.status(project)

    def status(self, project=None):
        c = self._connect()
        if c is None:
            return {'contract': CONTRACT, 'store_exists': False, 'recording': False,
                    'note': 'experience memory is off; nothing is stored until you enable it for a project'}
        try:
            projs = {l: {'recording': bool(r), 'consent_at': ca, 'disabled_at': da, 'events': n}
                     for l, r, ca, da, n in c.execute('SELECT p.label,p.recording,p.consent_at,p.disabled_at,'
                                                      '(SELECT count(*) FROM events e WHERE e.project=p.label) FROM projects p')}
        finally:
            c.close()
        out = {'contract': CONTRACT, 'store_exists': True, 'projects': projs}
        if project is not None:
            out['recording'] = projs.get(project, {}).get('recording', False)
        return out

    # events --------------------------------------------------------------------------------------------------
    def record(self, project, kind, observation_id, *, actor, capability_version=None, dataset_token=None,
               authorized_by_user=None, result=None, evidence=None, note=None):
        _label(project)
        off = {'recorded': False, 'reason': 'NOT_RECORDED: recording is off for this project'}
        c = self._connect()
        if c is None:
            return off
        try:
            c.execute('BEGIN IMMEDIATE')  # consent is checked and used in ONE transaction: a withdrawal waits or comes first
            r = c.execute('SELECT recording FROM projects WHERE label=?', (project,)).fetchone()
            if not r or not r[0]:
                return off
            event = {'kind': kind, 'actor': actor, 'observation_id': observation_id, 'capability_version': capability_version,
                     'dataset_token': dataset_token, 'note': note, 'evidence': evidence,
                     'authorized_by_user': 1 if authorized_by_user is True else None}
            problem = _event_problem(event)
            if not problem and note is not None and _looks_private(note):
                problem = 'note refused: it looks like a path or a key; rephrase without it (a commit or hash goes in capability_version)'
            if problem:
                raise ExperienceError(problem)
            try:
                eid = c.execute('INSERT INTO events(at,project,kind,observation_id,capability_version,dataset_token,actor,'
                                'authorized_by_user,result,evidence,note) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                                (_now(), project, kind, observation_id, capability_version, dataset_token, actor,
                                 None if authorized_by_user is None else int(bool(authorized_by_user)), result, evidence, note)).lastrowid
            except sqlite3.IntegrityError as e:
                raise ExperienceError('event refused by the contract: ' + str(e).split(':')[-1].strip()[:120])
            c.execute('COMMIT')
            return {'recorded': True, 'event_id': eid}
        finally:
            c.close()  # an open transaction is rolled back

    def events(self, project=None, observation_id=None, limit=50):
        """The newest ``limit`` (1..500) events, newest first. A view, not a complete read: events_page() says how many
        there are and how to continue; export() and summary() always cover every event."""
        c = self._connect()
        if c is None:
            return []
        try:
            w, a = _where(project, observation_id)
            return [dict(zip(_COLS, r)) for r in c.execute(_SELECT + w + ' ORDER BY id DESC LIMIT ?', a + [_clamp(limit)])]
        finally:
            c.close()

    def events_page(self, project=None, observation_id=None, limit=50, before_id=None):
        """One page of events, newest first, in a total order (id: unique). F05-004-R1 (finding F-12): says the total
        of the snapshot, whether more events remain (truncated) and the cursor to continue (next_before_id). Pages read
        with the cursor never repeat nor skip an event that existed when the first page was read; events recorded later
        have greater ids and are not part of an earlier listing."""
        limit = _clamp(limit)
        c = self._connect()
        if c is None:
            return {'events': [], 'total': 0, 'returned': 0, 'truncated': False, 'next_before_id': None, 'order': _DESC}
        try:
            c.execute('BEGIN')  # count and page from one read snapshot
            w, a = _where(project, observation_id)
            total = c.execute('SELECT count(*) FROM events' + w, a).fetchone()[0]
            if before_id is not None:
                w += ' AND id < ?'; a = a + [int(before_id)]
            rows = c.execute(_SELECT + w + ' ORDER BY id DESC LIMIT ?', a + [limit + 1]).fetchall()
            c.execute('COMMIT')
        finally:
            c.close()
        page, more = rows[:limit], len(rows) > limit
        return {'events': [dict(zip(_COLS, r)) for r in page], 'total': total, 'returned': len(page), 'truncated': more,
                'next_before_id': page[-1][0] if more else None, 'order': _DESC}

    def summary(self, observation_id, project=None):
        """What is known about one observation, without upgrading claims: counts per kind/result/evidence over EVERY
        recorded event (SQL counts; before F05-004-R1 it counted at most the newest 500)."""
        out = {'observation_id': observation_id, 'events': 0, 'by_kind': {}, 'outcomes': {},
               'note': 'Counts of recorded events, not proof of quality. Only test_passed/measured outcomes are objective; '
                       'experience of one version does not transfer to another.'}
        c = self._connect()
        if c is None:
            return out
        try:
            c.execute('BEGIN')
            w, a = _where(project, observation_id)
            out['events'] = c.execute('SELECT count(*) FROM events' + w, a).fetchone()[0]
            out['by_kind'] = {k: n for k, n in c.execute('SELECT kind, count(*) FROM events' + w + ' GROUP BY kind ORDER BY kind', a)}
            for res, evd, ver, n in c.execute('SELECT result, evidence, capability_version, count(*) FROM events' + w +
                                              " AND kind='outcome' GROUP BY 1, 2, 3 ORDER BY 1, 2, 3", a):
                k = f"{res}/{evd}/{ver or 'version-unknown'}"
                out['outcomes'][k] = out['outcomes'].get(k, 0) + n
            c.execute('COMMIT')
        finally:
            c.close()
        return out

    def recall(self, project=None, observation_id=None, version=None, limit=50):
        """What was recorded before about each capability and version, the most recent first: the starting point to use an
        experience again. ``demonstrated`` counts outcomes with test_passed or measured; ``declared`` counts statements,
        assessments and outcomes without evidence, and is never added to the former. With ``version`` (it needs
        ``observation_id``) each entry says whether it is about that version. Counts only: no notes, no ranking."""
        limit = _clamp(limit)
        if observation_id is not None and (not isinstance(observation_id, str) or not _OBS.fullmatch(observation_id)):
            raise ExperienceError('observation_id must be an MCL observation id (mcl:obs:...)')
        if version is not None:
            if observation_id is None:
                raise ExperienceError('a version needs the observation it belongs to')
            if not isinstance(version, str) or not _TOKEN.fullmatch(version):
                raise ExperienceError('version must be a short token (commit, hash or version)')
        out = {'capabilities': [], 'total': 0, 'returned': 0, 'truncated': False, 'order': 'most recent record first',
               'note': 'Counts of what was recorded, not a ranking and not a recommendation. Only "demonstrated" rests on a test '
                       'or a measurement; experience of one version does not transfer to another.'}
        c = self._connect()
        if c is None:
            return out
        try:
            c.execute('BEGIN')
            w, a = _where(project, observation_id)
            group = ' GROUP BY observation_id, capability_version'
            out['total'] = c.execute('SELECT count(*) FROM (SELECT 1 FROM events' + w + group + ')', a).fetchone()[0]
            rows = c.execute('SELECT observation_id, capability_version, count(*), max(id), count(DISTINCT project), count(note) '
                             'FROM events' + w + group + ' ORDER BY max(id) DESC LIMIT ?', a + [limit]).fetchall()
            for obs, ver, n, last, projects, notes in rows:
                same = w + ' AND observation_id=? AND capability_version IS ?'
                args = a + [obs, ver]
                item = {'observation_id': obs, 'capability_version': ver, 'events': n, 'projects': projects, 'notes': notes,
                        'last_at': c.execute('SELECT at FROM events WHERE id=?', (last,)).fetchone()[0],
                        'kinds': dict(c.execute('SELECT kind, count(*) FROM events' + same + ' GROUP BY kind ORDER BY kind', args)),
                        'demonstrated': {}, 'declared': {}}
                for result, shown, count in c.execute(
                        "SELECT result, evidence IN ('test_passed', 'measured'), count(*) FROM events" + same +
                        " AND kind='outcome' GROUP BY 1, 2 ORDER BY 1, 2", args):
                    item['demonstrated' if shown else 'declared'][result] = count
                if version is not None:
                    item['applies'] = 'version_unknown' if ver is None else 'same_version' if ver == version else 'other_version'
                out['capabilities'].append(item)
            c.execute('COMMIT')
        finally:
            c.close()
        out['returned'], out['truncated'] = len(rows), out['total'] > len(rows)
        return out

    # user control --------------------------------------------------------------------------------------------
    def export(self, dest, project=None):
        """Export EVERY event (of one project, or all), oldest first, to a NEW file (F05-004-R1, finding F-12: it
        exported at most the newest 500 and said nothing). Pages of _PAGE events in a total order (id > last id) are
        read inside ONE read transaction, so the file is one consistent snapshot: a concurrent writer waits until the
        export ends (or gets 'database is locked'). Memory stays bounded by one page. The file says how many events it
        holds and that it is complete.

        F05-004-R1.1 (GPT-R1-05): the events go to a temporary file of this call (created exclusively, random name, in
        the same folder, which must be a real directory with no link or junction on the way). Only when it is
        complete, closed and verified (re-read: same sha256 as written, one line per event, the trailer) does it get
        the final name, which never replaces an existing file; the final name never shows a partial export. On a
        failure only that temporary file (same st_dev/st_ino) is removed. An abrupt end of the process can leave the
        hidden temporary file behind, never a partial file under the final name. Atomic visibility is not
        durability: nothing is promised across a power loss."""
        dest = Path(os.path.abspath(dest))
        _refuse_stream_name(dest)
        if project is not None:
            _label(project)
        if os.path.lexists(dest):
            raise ExperienceError('export file already exists; MCL never overwrites it')
        parent = dest.parent
        try:
            pst = os.lstat(parent)
        except OSError:
            raise ExperienceError('the folder of the export file does not exist') from None
        if not stat.S_ISDIR(pst.st_mode) or _link_on_the_way(parent):
            raise ExperienceError('the folder of the export file must be a real directory with no symbolic link or '
                                  'junction on the way')
        c = self._connect()
        tmp, ident, published, warnings = None, None, False, []
        try:
            tmp, raw, ident = _open_own_temp(parent, dest.name)
            n, total = 0, 0
            try:
                with raw:
                    f = _HashingWriter(raw)
                    w, a = _where(project, None)
                    if c is not None:
                        c.execute('BEGIN')  # one read snapshot for the count and every page
                        total = c.execute('SELECT count(*) FROM events' + w, a).fetchone()[0]
                    head = {'contract': CONTRACT, 'export_format': EXPORT_FORMAT, 'exported_at': _now(), 'project': project,
                            'order': _ASC}
                    f.write(json.dumps(head, ensure_ascii=False)[:-1] + ', "events": [\n')
                    last = -(1 << 63)
                    while c is not None:
                        rows = c.execute(_SELECT + w + ' AND id > ? ORDER BY id LIMIT ?', a + [last, _PAGE]).fetchall()
                        if not rows:
                            break
                        for r in rows:
                            _dump_event(f, dict(zip(_COLS, r)), n == 0)
                            n += 1
                        last = rows[-1][0]
                    if n != total:  # cannot happen inside one snapshot; checked rather than assumed
                        raise ExperienceError('the number of exported events differs from the store; nothing was kept')
                    f.write(_TRAILER % n)
                if c is not None:
                    c.execute('COMMIT')
                _verify_written(tmp, f.sha.hexdigest(), f.newlines, n)
                warnings = _publish(tmp, dest, ident)
                published = True
            finally:
                if not published and tmp is not None and _owned(tmp, ident):
                    try:
                        tmp.unlink()  # only the very file this call created
                    except OSError:
                        pass
        finally:
            if c is not None:
                c.close()
        out = {'exported': n, 'total': total, 'complete': True, 'truncated': False, 'file': dest.name,
               'format': EXPORT_FORMAT, 'note': 'review the file before sharing it; MCL never sends it anywhere'}
        if warnings:
            out['warnings'] = warnings
        return out

    def verify_export(self, path):
        """Check a file written by export(): format /2, every event inside contract 0.1, ids in order, the count and the end
        of a complete export. Then compare it with the store: events that are the same, that changed, or that are only on
        one side. ``covers_store`` (None without a store) is True when the file holds everything the store has now for that
        project, which is the thing to know before deleting. Reads both; writes nothing."""
        path, h = Path(path), hashlib.sha256()
        try:
            f = open(path, 'rb')
        except OSError:
            raise ExperienceError('the export file cannot be read') from None
        with f:
            head, events = _read_export(f, h)
            c = self._connect()
            tally = {'exists': c is not None}
            try:
                mine = iter(())
                if c is not None:
                    tally.update(same=0, changed=0, only_in_file=0, only_in_store=0)
                    c.execute('BEGIN')
                    w, a = _where(head['project'], None)
                    mine = iter(c.execute(_SELECT + w + ' ORDER BY id', a))
                n, row = 0, next(mine, None)
                for e in events:
                    n += 1
                    if c is None:
                        continue
                    while row is not None and row[0] < e['id']:
                        tally['only_in_store'] += 1
                        row = next(mine, None)
                    if row is None or row[0] > e['id']:
                        tally['only_in_file'] += 1
                        continue
                    tally['same' if row == tuple(e[k] for k in _COLS) else 'changed'] += 1
                    row = next(mine, None)
                while row is not None:
                    tally['only_in_store'] += 1
                    row = next(mine, None)
            finally:
                if c is not None:
                    c.close()
        return {'file': path.name, 'valid': True, 'format': EXPORT_FORMAT, 'project': head['project'],
                'exported_at': head['exported_at'], 'events': n, 'sha256': h.hexdigest(), 'store': tally,
                'covers_store': None if c is None else not (tally['only_in_store'] or tally['changed']),
                'note': 'a valid file is complete and well formed; that does not prove who wrote it'}

    def _count(self, project):
        c = self._connect()
        if c is None:
            return 0
        try:
            w, a = _where(project, None)
            return c.execute('SELECT count(*) FROM events' + w, a).fetchone()[0]
        finally:
            c.close()

    def delete(self, project=None, everything=False, confirm=True):
        """Remove the events and the consent of one project, or everything, and check the result on the closed file.

        The freed content is overwritten in the same transaction (secure_delete, see _connect) and VACUUM then rebuilds the
        file. If VACUUM cannot run, a file written before S01 may still hold copies of old text in its free space, so the
        call fails and asks to be repeated. ``confirm=False`` deletes nothing and refuses with what
        would go (the CLI without --yes)."""
        if project is None and not everything:
            raise ExperienceError('say which: a project, or everything')
        if project is not None:
            _label(project)
        scope = None if everything else project
        if not confirm:
            raise ExperienceError(f'deleting needs --yes; it would remove {self._count(scope)} events of '
                                  + ('every project' if everything else 'that project') + ' and the consent to record. To keep a '
                                  'copy first: export, then verify-export')
        c = self._connect()
        if c is None:
            return {'deleted_events': 0}
        try:
            c.execute('BEGIN IMMEDIATE')
            others = 'SELECT project, count(*), max(id) FROM events WHERE project IS NOT ? GROUP BY project ORDER BY project'
            kept = [] if everything else c.execute(others, (project,)).fetchall()
            if everything:
                n = c.execute('DELETE FROM events').rowcount; c.execute('DELETE FROM projects')
            else:
                n = c.execute('DELETE FROM events WHERE project=?', (project,)).rowcount
                c.execute('DELETE FROM projects WHERE label=?', (project,))
            c.execute('COMMIT')
            try:
                c.execute('VACUUM')
            except sqlite3.Error:
                raise ExperienceError(f'{n} events were deleted, but the file could not be compacted (in use, or no space '
                                      'left?) and may still hold traces of their text; run the same command again to finish') from None
        finally:
            c.close()
        c = self._connect()
        try:
            left = 'SELECT count(*) FROM {} ' + ('' if everything else 'WHERE {}=?')
            args = () if everything else (project,)
            check = {'events_left': c.execute(left.format('events', 'project'), args).fetchone()[0],
                     'consent_left': c.execute(left.format('projects', 'label'), args).fetchone()[0],
                     'free_pages': c.execute('PRAGMA freelist_count').fetchone()[0],
                     'other_projects_unchanged': everything or c.execute(others, (project,)).fetchall() == kept}
        finally:
            c.close()
        return {'deleted_events': n, 'verified': check == {'events_left': 0, 'consent_left': 0, 'free_pages': 0,
                                                            'other_projects_unchanged': True}, 'check': check,
                'note': 'rows removed from the file (VACUUM); copies you made elsewhere are not affected'}


_HEAD_END = b', "events": [\n'
_MAX_EXPORT_LINE = 16 * 1024   # an event is at most a note of 500 characters and short tokens


def _strict(data):
    """One JSON object, or ValueError: duplicate keys, NaN and nesting that exhausts the parser are refused."""
    def pairs(items):
        if len({k for k, _ in items}) != len(items):
            raise ValueError('duplicate key')
        return dict(items)

    def constant(_):
        raise ValueError('not a finite number')
    try:
        doc = json.loads(data.decode('utf-8'), object_pairs_hook=pairs, parse_constant=constant)
    except RecursionError:
        raise ValueError('nested too deep') from None
    if not isinstance(doc, dict):
        raise ValueError('not an object')
    return doc


def _read_export(f, h):
    """(head, generator of events) of an export opened in binary mode; ``h`` receives every byte read. The generator raises
    ExperienceError with the line number and a fixed reason; it never repeats text of the file."""
    def line():
        data = f.readline(_MAX_EXPORT_LINE + 1)
        h.update(data)
        return data

    first = line()
    try:
        if not first.endswith(_HEAD_END):
            raise ValueError
        head = _strict(first[:-len(_HEAD_END)] + b'}')
        if set(head) != {'contract', 'export_format', 'exported_at', 'project', 'order'} or head['contract'] != CONTRACT \
                or head['export_format'] != EXPORT_FORMAT or head['order'] != _ASC or not _is_time(head['exported_at']):
            raise ValueError
        if head['project'] is not None:
            _label(head['project'])
    except (ValueError, ExperienceError):
        raise ExperienceError(f'this is not an experience export of format {EXPORT_FORMAT}') from None

    def refuse(number, why):
        return ExperienceError(f'the export is not valid: line {number}: {why}')

    def events():
        n, last, number, more = 0, None, 1, True
        while more:
            data = line(); number += 1
            if n == 0 and data == b'\n':  # an export without events
                break
            if len(data) > _MAX_EXPORT_LINE or not data.endswith(b'\n'):
                raise refuse(number, 'cut or too long')
            more = data.endswith(b',\n')
            try:
                e = _strict(data[:-2] if more else data[:-1])
            except ValueError:
                raise refuse(number, 'not a readable event') from None
            if set(e) != set(_COLS) or type(e['id']) is not int or not _is_time(e['at']) or not _contract_types(e) \
                    or _event_problem(e):
                raise refuse(number, f'an event outside the contract {CONTRACT}')
            if last is not None and e['id'] <= last:
                raise refuse(number, 'events are not in order')
            try:
                _label(e['project'])
            except ExperienceError:
                raise refuse(number, 'a project label outside the contract') from None
            if head['project'] is not None and e['project'] != head['project']:
                raise refuse(number, 'an event of another project')
            n, last = n + 1, e['id']
            yield e
        if line() != (_TRAILER % n).encode('utf-8')[1:]:
            raise refuse(number + 1, 'the end does not match: the count or the closing mark of a complete export is missing')
        if f.read(1):
            raise refuse(number + 2, 'there is text after the end')
    return head, events()


_TIME = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z')


def _is_time(value):
    return isinstance(value, str) and _TIME.fullmatch(value) is not None


def _contract_types(e):
    """What the CHECKs of the schema say about an event that was not read from the store."""
    outcome = e['kind'] == 'outcome'
    return (isinstance(e['kind'], str) and isinstance(e['actor'], str)
            and (e['authorized_by_user'] is None or type(e['authorized_by_user']) is int and e['authorized_by_user'] in (0, 1))
            and (e['result'] in RESULTS and e['evidence'] in EVIDENCE if outcome else
                 not (e['result'] is not None and e['evidence'] is not None))
            and (e['result'] is None or e['result'] in RESULTS) and (e['evidence'] is None or e['evidence'] in EVIDENCE))
