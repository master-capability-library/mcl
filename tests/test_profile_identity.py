"""F05-004-R1.1, block B (GPT-R1-02; related F-08/F-10, T-08/T-09): a database is accepted for a library backup or a
migration only if it is COMPATIBLE WITH THE MCL PROFILE of its own version, not because two tables have MCL names.

The profile is derived by the code under test from MCL's own SQL (code/001.sql + code/migrations). The databases here
are synthetic, built in temporary folders from that same SQL (with textual edits for the collisions) or from invented
foreign schemas. "Compatible with a profile" is not authenticity, and these tests never claim it.

Red on dde9531: a foreign SQLite holding only `observations` and `source_files` (invented columns) is backed up as
`verified: True`, and a foreign database with its exact copy as --backup is migrated.
"""
import contextlib, hashlib, io, os, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / 'code'
for _p in (ROOT, CODE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import migrate  # noqa: E402
from mcl_library import exchange as ex, library as L  # noqa: E402
from mcl_library import __main__ as cli  # noqa: E402

SQL001 = (CODE / '001.sql').read_text(encoding='utf-8')
M002 = CODE / 'migrations' / '002_core_indexes.sql'
SHA002 = hashlib.sha256(M002.read_bytes()).hexdigest()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def listing(d):
    return sorted(os.listdir(d))


def build(path, version=2, edit=None, after=None, rows=True):
    """An MCL-schema database from MCL's own SQL (DELETE journal). ``edit(sql) -> sql`` alters schema 001 text,
    ``after(conn)`` runs extra statements at the end (collisions). Rows are synthetic."""
    sql = SQL001 if edit is None else edit(SQL001)
    c = sqlite3.connect(path, isolation_level=None)
    try:
        c.executescript(sql)
        if version >= 2:
            c.executescript(migrate.LEDGER + ';\n' + M002.read_text(encoding='utf-8') +
                            f"\nINSERT INTO schema_migrations VALUES(2,'002_core_indexes.sql','{SHA002}','2026-12-11T00:00:00Z');"
                            '\nPRAGMA user_version=2;')
        if rows:
            c.execute("INSERT INTO source_files(snapshot,archive,member,sha256,bytes) VALUES('local','local-import','b1',?,1)", ('a' * 64,))
            c.execute("INSERT INTO observations(file_id,ordinal,snapshot,source_id,original_key,row_sha256,name,kind,summary,"
                      "repo_url,path,domain,evidence_declared,inspection,declared_ref,license,risk_json,path_exists,consulted_at) "
                      "VALUES(1,1,'local','L-1','local:x/a',?,'alpha','skill','does it','','x/a/SKILL.md','D','E','I','1.0',"
                      "'MIT','[]','true','2026-12-11T00:00:00Z')", ('b' * 64,))
            c.execute("INSERT INTO search_fts(rowid,name,summary) VALUES(1,'alpha','does it')")
        if after:
            after(c)
    finally:
        c.close()
    return Path(path)


def foreign(path, version=2, ledger=True):
    """A foreign SQLite: only the two table NAMES of MCL, invented columns, a matching version (and ledger row)."""
    c = sqlite3.connect(path, isolation_level=None)
    try:
        c.execute('CREATE TABLE observations(id INTEGER PRIMARY KEY, colour TEXT, weight REAL)')
        c.execute('CREATE TABLE source_files(id INTEGER PRIMARY KEY, shelf TEXT)')
        c.executemany('INSERT INTO observations(colour, weight) VALUES(?, ?)', [('red', 1.5), ('blue', 2.0)])
        c.execute("INSERT INTO source_files(shelf) VALUES('top')")
        if ledger and version >= 2:
            c.execute(migrate.LEDGER)
            c.execute("INSERT INTO schema_migrations VALUES(2,'002_core_indexes.sql',?,'2026-12-11T00:00:00Z')", (SHA002,))
        c.execute(f'PRAGMA user_version={version}')
    finally:
        c.close()
    return Path(path)


def copy(db, dest):
    s = sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True)
    d = sqlite3.connect(dest)
    try:
        s.backup(d); d.execute('PRAGMA journal_mode=DELETE')
    finally:
        d.close(); s.close()
    return Path(dest)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / 'src'; self.src.mkdir()
        self.out = self.tmp / 'out'; self.out.mkdir()

    def backup_refused(self, db, label=''):
        db_sha, before = sha(db), listing(self.out)
        self.n = getattr(self, 'n', 0) + 1  # a NEW destination per call: an earlier publication must not mask a refusal
        with self.assertRaises(ex.ExchangeError, msg=f'{label}: a non-MCL store was backed up as verified'):
            ex.backup(db, self.out / f'b{self.n}.sqlite')
        self.assertEqual(listing(self.out), before, f'{label}: something was published or left in the folder')
        self.assertEqual(sha(db), db_sha, f'{label}: the source changed')


class ForeignSchemas(Base):
    """B1: equal table names, foreign schema."""

    def test_foreign_store_is_not_backed_up_as_verified(self):
        for version, ledger in ((2, True), (1, False)):
            with self.subTest(version=version):
                self.backup_refused(foreign(self.src / f'foreign{version}.sqlite', version, ledger), f'v{version}')

    def test_foreign_store_and_its_exact_copy_are_not_migrated(self):
        mdir = self.tmp / 'migrations'; shutil.copytree(CODE / 'migrations', mdir)
        (mdir / '003_r11_probe.sql').write_text('CREATE TABLE r11_probe(x INTEGER);\n', encoding='utf-8')
        db = foreign(self.src / 'foreign.sqlite')
        b = copy(db, self.out / 'exact-copy.sqlite')
        db_sha = sha(db)
        opened_rw = []
        real = sqlite3.connect

        def spy(database, *a, **kw):
            if 'mode=ro' not in str(database):
                opened_rw.append(1)
            return real(database, *a, **kw)
        with mock.patch.object(migrate.sqlite3, 'connect', side_effect=spy), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError) as cm:
            migrate.main([str(db), '--migrations-dir', str(mdir), '--backup', str(b)])
        self.assertIn('MCL profile', str(cm.exception))
        self.assertEqual(sha(db), db_sha, 'the foreign database was modified')
        self.assertEqual(opened_rw, [], 'the foreign database was opened read-write before being refused')
        self.assertEqual(int.from_bytes(db.read_bytes()[60:64], 'big'), 2)

    def test_foreign_version_1_is_refused_by_the_validator_not_by_a_failing_migration(self):
        db = foreign(self.src / 'foreign1.sqlite', version=1, ledger=False)
        b = copy(db, self.out / 'copy1.sqlite')
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError) as cm:
            migrate.main([str(db), '--backup', str(b)])
        self.assertIn('MCL profile', str(cm.exception), 'refused only by accident (the 002 statements failed)')


class Collisions(Base):
    """B2: right names, wrong structure; each refused with a fixed code, nothing published or written."""

    CASES = {
        'missing column': dict(edit=lambda s: s.replace(',summary TEXT NOT NULL', ''), code='COLUMNS:observations', rows=False),
        'NOT NULL dropped': dict(edit=lambda s: s.replace(',kind TEXT NOT NULL', ',kind TEXT'), code='COLUMNS:observations'),
        'primary key type': dict(edit=lambda s: s.replace('source_files(id INTEGER PRIMARY KEY', 'source_files(id TEXT PRIMARY KEY'),
                                 code='COLUMNS:source_files', rows=False),
        'WITHOUT ROWID dropped': dict(edit=lambda s: s.replace('PRIMARY KEY(file_id,ordinal)) WITHOUT ROWID;\nCREATE TABLE IF NOT EXISTS memberships',
                                                               'PRIMARY KEY(file_id,ordinal));\nCREATE TABLE IF NOT EXISTS memberships'),
                                      code='WITHOUT_ROWID:auxiliary_rows'),
        'unique constraint dropped': dict(edit=lambda s: s.replace(',UNIQUE(snapshot,source_id)', ''), code='UNIQUE:observations'),
        'foreign key dropped': dict(edit=lambda s: s.replace('observation_id INTEGER NOT NULL REFERENCES observations', 'observation_id INTEGER NOT NULL'),
                                    code='FOREIGN_KEYS:hashes'),
        'view instead of a table': dict(after=lambda c: c.executescript('DROP TABLE hashes; CREATE VIEW hashes AS SELECT 1 AS observation_id;'),
                                        code='KIND:hashes'),
        'ordinary table instead of the FTS5 table': dict(
            edit=lambda s: s.replace("CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(name,summary,content='observations',content_rowid='id',tokenize='unicode61');",
                                     'CREATE TABLE search_fts(name, summary);'), code='KIND:search_fts', rows=False),
        'index of migration 002 missing': dict(after=lambda c: c.execute('DROP INDEX obs_kind'), code='INDEX:obs_kind'),
        'version 2 claimed by a version 1 schema': dict(version=1, after=lambda c: c.executescript(
            migrate.LEDGER + f";INSERT INTO schema_migrations VALUES(2,'002_core_indexes.sql','{SHA002}','2026-12-11T00:00:00Z');PRAGMA user_version=2;"),
            code='INDEX:'),
        'ledger table replaced by a view': dict(after=lambda c: c.executescript(
            'DROP TABLE schema_migrations; CREATE VIEW schema_migrations AS SELECT 2 AS version, '
            f"'002_core_indexes.sql' AS name, '{SHA002}' AS sha256, '2026-12-11T00:00:00Z' AS applied_at;"),
            code='KIND:schema_migrations'),
        'existing marker of another application': dict(after=lambda c: c.execute('PRAGMA application_id=1296256033'), code='APPLICATION_ID'),
    }

    def test_each_collision_is_refused_by_the_profile(self):
        for label, case in self.CASES.items():
            with self.subTest(case=label):
                db = build(self.src / (label.replace(' ', '_') + '.sqlite'), version=case.get('version', 2),
                           edit=case.get('edit'), after=case.get('after'), rows=case.get('rows', True))
                self.backup_refused(db, label)  # behaviour first: on dde9531 this is the red (backed up as verified)
                c = sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)
                try:
                    problems = migrate.profile_problems(c, CODE / 'migrations')
                finally:
                    c.close()
                self.assertTrue(any(p.startswith(case['code']) for p in problems), (label, problems))

    def test_wrong_ledger_rows_are_refused(self):
        bad_sha = build(self.src / 'drift.sqlite', after=lambda c: c.execute("UPDATE schema_migrations SET sha256=?", ('0' * 64,)))
        ahead = build(self.src / 'ahead.sqlite', after=lambda c: c.execute('PRAGMA user_version=1'))
        for db in (bad_sha, ahead):
            with self.subTest(db=db.name):
                self.backup_refused(db, db.name)

    def test_codes_never_echo_text_of_the_inspected_file(self):
        marker = 'HOSTILE-MARKER-r11b'
        db = build(self.src / 'echo.sqlite', after=lambda c: c.executescript(
            f'DROP TABLE hashes; CREATE TABLE "{marker}"(x); CREATE VIEW hashes AS SELECT 1 AS "{marker}";'))
        with self.assertRaises(ex.ExchangeError) as cm:
            ex.backup(db, self.out / 'b.sqlite')
        self.assertNotIn(marker, str(cm.exception))

    def test_the_validator_runs_only_schema_pragmas_on_the_inspected_database(self):
        db = build(self.src / 'trace.sqlite', after=lambda c: c.executescript(
            "CREATE TABLE side(x); CREATE TRIGGER t_obs AFTER INSERT ON observations BEGIN INSERT INTO side VALUES(1); END;"))
        seen = []
        c = sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)
        c.set_trace_callback(seen.append)
        try:
            self.assertEqual(migrate.profile_problems(c, CODE / 'migrations'), [])
        finally:
            c.close()
        self.assertTrue(seen)
        # The only non-PRAGMA statement allowed is the FIXED internal one of SQLite's built-in FTS5 module, which SQLite
        # runs when PRAGMA table_list (and integrity_check) connects the virtual table (probe P1_probe_b_vtab_connect).
        # No SQL text stored in the inspected file (views, triggers, defaults) is ever executed by the validator.
        internal = {"SELECT k, v FROM 'main'.'search_fts_config'"}
        self.assertEqual([s for s in seen if not s.lstrip().upper().startswith(('PRAGMA ', "-- PRAGMA ")) and s not in internal], [])
        k = sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            self.assertEqual(k.execute('SELECT count(*) FROM side').fetchone()[0], 0)
        finally:
            k.close()


class SupportedProfiles(Base):
    """B3: every profile MCL can produce passes, backup identity stays equal, and a full-schema EMPTY library is not a
    foreign empty file."""

    def check_backup(self, db, rows_expected):
        b = self.out / (db.stem + '-backup.sqlite')
        r = ex.backup(db, b)
        self.assertTrue(r['verified'])
        self.assertEqual(r['identity']['rows_total'] > 0, rows_expected)
        c = sqlite3.connect(b.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            self.assertEqual(migrate.profile_problems(c, CODE / 'migrations'), [])
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        finally:
            c.close()
        return b

    def test_version_1_catalog_from_001_sql(self):
        self.check_backup(build(self.src / 'v1.sqlite', version=1), True)

    def test_version_2_catalog_and_demo_library_wal(self):
        self.check_backup(build(self.src / 'v2.sqlite'), True)
        demo = self.src / 'demo.sqlite'
        with contextlib.redirect_stdout(io.StringIO()):
            cli.run(['demo', str(demo)])
        b = self.check_backup(demo, True)
        self.assertTrue(L.doctor(b)['ok'])

    def test_empty_library_with_the_full_schema_is_valid_a_foreign_empty_file_is_not(self):
        empty_lib = self.src / 'empty-lib.sqlite'
        with contextlib.redirect_stdout(io.StringIO()):
            cli.run(['init', str(empty_lib)])
        r = ex.backup(empty_lib, self.out / 'empty-lib-backup.sqlite')
        self.assertTrue(r['verified'])
        # (an initialised library is not row-less: ANALYZE of migration 002 leaves rows in sqlite_stat1)
        self.assertEqual(r['identity']['tables'].get('observations'), 0)
        empty_foreign = self.src / 'empty-foreign.sqlite'
        sqlite3.connect(empty_foreign).close()
        self.assertEqual(empty_foreign.stat().st_size, 0)
        self.backup_refused(empty_foreign, 'empty foreign')

    def test_special_path_characters(self):
        d = self.tmp / 'a #b %41 ñ'  # '?' is not a valid Windows file name character: not fabricated
        d.mkdir()
        db = build(d / 'lib #1 %2.sqlite')
        b = ex.backup(db, d / 'copy #% ñ.sqlite')
        self.assertTrue(b['verified'])

    def test_migration_of_a_version_1_catalog_with_the_real_migrations(self):
        db = build(self.src / 'v1m.sqlite', version=1)
        b = copy(db, self.out / 'v1m-backup.sqlite')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            migrate.main([str(db), '--backup', str(b)])
        self.assertIn('APPLIED 002_core_indexes.sql', out.getvalue())
        c = sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            self.assertEqual(migrate.profile_problems(c, CODE / 'migrations'), [])
        finally:
            c.close()

    def test_unknown_version_is_refused_not_guessed(self):
        db = build(self.src / 'v9.sqlite', after=lambda c: c.execute('PRAGMA user_version=9'))
        self.backup_refused(db, 'version 9')
        c = sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            self.assertEqual(migrate.profile_problems(c, CODE / 'migrations'), ['UNKNOWN_VERSION'])
        finally:
            c.close()


if __name__ == '__main__':
    unittest.main(verbosity=1)
