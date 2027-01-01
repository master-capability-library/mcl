"""F05-004-R1, block C (finding F-10, T-09): code/migrate.py reads the database state through a read-only connection,
so --status (and a run with nothing pending) never checkpoints nor writes the database file; --backup must be a
verified copy of the database at its current version, checked BEFORE anything is applied.

Synthetic libraries (the DEMO skills) in temporary folders; a copy of code/migrations plus synthetic migrations 003 and
004 in a temporary folder. Copies for --backup are made here with the SQLite backup API, not with the code under test.

Observed with SQLite 3.45.3 (private evidence raw/C_probe_sidecars.json): a mode=ro reader of a WAL database creates a
-shm file, and a 0-byte -wal if none existed, and both stay after it closes. The WAL tests therefore accept those two
names and nothing else, while the main file and an existing -wal must stay byte-identical. That is PARTIAL, not hidden.
"""
import contextlib, gzip, hashlib, io, os, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / 'code'
for _p in (ROOT, CODE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import migrate  # noqa: E402
from mcl_library import __main__ as cli  # noqa: E402

EXTRA = {3: '003_r1_probe.sql', 4: '004_r1_probe_two.sql'}
SQL = {3: 'CREATE TABLE r1_probe(x INTEGER);\n', 4: 'CREATE TABLE r1_probe_two(x INTEGER);\n'}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def files(d):
    """{name: (size, sha256)} of every regular file in ``d`` (folders skipped)."""
    d = Path(d)
    return {n: (os.path.getsize(d / n), sha(d / n)) for n in sorted(os.listdir(d)) if (d / n).is_file()}


def header_uv(db):
    """user_version from the main file's header, read without SQLite (no sidecar can appear)."""
    return int.from_bytes(Path(db).read_bytes()[60:64], 'big', signed=True)


def make_copy(db, dest):
    src = sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)
        dst.execute('PRAGMA journal_mode=DELETE')
    finally:
        dst.close(); src.close()
    return Path(dest)


def fold(db):
    """Checkpoint and switch to journal_mode=DELETE (a fixture without WAL)."""
    c = sqlite3.connect(db)
    c.execute('PRAGMA wal_checkpoint(TRUNCATE)'); c.execute('PRAGMA journal_mode=DELETE'); c.close()


def settle(db):
    """Fixture only: `demo` leaves -shm and a 0-byte -wal behind (its read-only checks). A read-write connection
    closed last checkpoints and removes them, so each test starts from the main file alone, still in WAL mode."""
    c = sqlite3.connect(db)
    c.execute('PRAGMA wal_checkpoint(TRUNCATE)'); c.close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d = self.tmp / 'lib'; self.d.mkdir()
        self.db = self.d / 'lib.sqlite'
        with contextlib.redirect_stdout(io.StringIO()):
            cli.run(['demo', str(self.db)])
        settle(self.db)
        self.assertEqual(sorted(os.listdir(self.d)), ['lib.sqlite'], 'fixture precondition')
        self.mdir = self.tmp / 'migrations'; shutil.copytree(CODE / 'migrations', self.mdir)
        self.add_migration(3)
        self.bdir = self.tmp / 'backups'; self.bdir.mkdir()

    def add_migration(self, v):
        (self.mdir / EXTRA[v]).write_text(SQL[v], encoding='utf-8')

    def run_m(self, *args, db=None):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            migrate.main([str(db or self.db), '--migrations-dir', str(self.mdir), *args])
        return out.getvalue()


class StatusIsReadOnly(Base):
    def spy_status(self, folder):
        """Record the folder while the status connection is open ("during")."""
        seen, real = [], migrate.status

        def spy(c, mdir):
            r = real(c, mdir)
            seen.append(files(folder))
            return r
        return seen, mock.patch.object(migrate, 'status', side_effect=spy)

    def orphan_copy(self):
        """A copy with committed WAL frames that were never checkpointed and no open connection (as a writer that
        crashed leaves it): the files are copied while a writer holds the frames."""
        d = self.tmp / 'orphan'; d.mkdir()
        w = sqlite3.connect(self.db, isolation_level=None)
        try:
            w.execute('PRAGMA wal_autocheckpoint=0')
            w.execute("UPDATE observations SET summary = summary || ' (pending)'")
            shutil.copyfile(self.db, d / 'lib.sqlite')
            shutil.copyfile(str(self.db) + '-wal', d / 'lib.sqlite-wal')
        finally:
            w.close()
        self.assertGreater(os.path.getsize(d / 'lib.sqlite-wal'), 0)
        return d / 'lib.sqlite'

    def assertOnlySharedMemoryAdded(self, before, after, stem='lib.sqlite'):
        for n in (stem, stem + '-wal'):
            if n in before:
                self.assertEqual(after.get(n), before[n], f'{n} was changed or removed (checkpoint or write)')
        added = set(after) - set(before)
        self.assertLessEqual(added, {stem + '-shm', stem + '-wal'}, f'unexpected files: {added}')
        if stem + '-wal' in added:
            self.assertEqual(after[stem + '-wal'][0], 0, 'a -wal with content appeared')

    def test_delete_mode_with_an_open_writer_changes_nothing(self):
        fold(self.db)
        w = sqlite3.connect(self.db, isolation_level=None)
        try:
            w.execute('BEGIN IMMEDIATE'); w.execute("UPDATE observations SET summary = 'uncommitted'")
            before = files(self.d)
            self.assertIn('lib.sqlite-journal', before)
            seen, patch = self.spy_status(self.d)
            with patch:
                out = self.run_m('--status')
            self.assertIn('user_version=2 pending=[3]', out)
            self.assertEqual(seen, [before], 'during')
            self.assertEqual(files(self.d), before, 'after')
        finally:
            w.execute('ROLLBACK'); w.close()

    def test_wal_with_pending_frames_and_an_open_writer(self):
        w = sqlite3.connect(self.db, isolation_level=None)
        try:
            w.execute('PRAGMA wal_autocheckpoint=0')
            w.execute("UPDATE observations SET summary = summary || ' (pending)'")
            before = files(self.d)
            self.assertGreater(before['lib.sqlite-wal'][0], 0)
            seen, patch = self.spy_status(self.d)
            with patch:
                out = self.run_m('--status')
            self.assertIn('pending=[3]', out)
            for label, snap in (('during', seen[0]), ('after', files(self.d))):
                self.assertEqual(sorted(snap), sorted(before), label)
                for n in ('lib.sqlite', 'lib.sqlite-wal'):  # the -shm is shared memory: readers update it
                    self.assertEqual(snap[n], before[n], f'{label}: {n}')
        finally:
            w.close()

    def test_status_never_checkpoints_an_orphan_wal(self):
        db = self.orphan_copy()
        before = files(db.parent)
        seen, patch = self.spy_status(db.parent)
        with patch:
            out = self.run_m('--status', db=db)
        self.assertIn('pending=[3]', out)
        self.assertOnlySharedMemoryAdded(before, seen[0])
        self.assertOnlySharedMemoryAdded(before, files(db.parent))

    def test_run_with_nothing_pending_is_read_only_too(self):
        (self.mdir / EXTRA[3]).unlink()
        db = self.orphan_copy()
        before = files(db.parent)
        out = self.run_m('--backup', str(self.tmp / 'never-read.sqlite'), db=db)
        self.assertIn('pending=[]', out)
        self.assertOnlySharedMemoryAdded(before, files(db.parent))

    def test_wal_database_without_sidecars_main_file_untouched_partial(self):
        """PARTIAL (documented): the main file is byte-identical, but SQLite leaves -shm and a 0-byte -wal behind."""
        before = files(self.d)
        self.assertEqual(sorted(before), ['lib.sqlite'])
        self.assertIn('pending=[3]', self.run_m('--status'))
        self.assertOnlySharedMemoryAdded(before, files(self.d))

    def test_a_folder_or_a_missing_path_is_refused_before_connecting(self):
        for p in (self.tmp / 'absent.sqlite', self.d):
            with self.subTest(p=p.name):
                with self.assertRaises(SystemExit):
                    self.run_m('--status', db=p)
        self.assertFalse((self.tmp / 'absent.sqlite').exists())


class BackupIsVerified(Base):
    def refused(self, backup, reason, check_dir=True):
        db_sha, uv = sha(self.db), header_uv(self.db)
        bdir = Path(os.path.abspath(backup)).parent
        b_before = files(bdir) if check_dir and bdir.is_dir() else None
        with self.assertRaisesRegex(ValueError, 'refusing to migrate') as cm:
            self.run_m('--backup', str(backup))
        self.assertIn(reason, str(cm.exception))
        self.assertEqual((sha(self.db), header_uv(self.db)), (db_sha, uv), 'the database changed although refused')
        if b_before is not None:
            self.assertEqual(files(bdir), b_before, 'the backup folder changed')

    def test_valid_copy_is_verified_then_applied_and_kept(self):
        b = make_copy(self.db, self.bdir / 'b.sqlite')
        before = files(self.bdir)
        out = self.run_m('--backup', str(b))
        self.assertIn('BACKUP VERIFIED b.sqlite user_version=2', out)
        self.assertLess(out.index('BACKUP VERIFIED'), out.index('APPLIED 003_r1_probe.sql'))
        self.assertEqual(files(self.bdir), before, 'the backup was changed or removed')
        self.assertEqual(header_uv(self.db), 3)

    def test_missing_or_folder_backup(self):
        self.refused(self.bdir / 'absent.sqlite', 'without --backup')
        self.refused(self.bdir, 'without --backup')
        with self.assertRaisesRegex(ValueError, 'without --backup'):
            self.run_m()

    def test_text_empty_and_gzip_files_are_not_backups(self):
        (self.bdir / 'marker.txt').write_text('synthetic backup marker', encoding='utf-8')
        (self.bdir / 'empty.sqlite').write_bytes(b'')
        (self.bdir / 'b.sqlite.gz').write_bytes(gzip.compress(self.db.read_bytes()))
        for name in ('marker.txt', 'empty.sqlite', 'b.sqlite.gz'):
            with self.subTest(name=name):
                self.refused(self.bdir / name, 'not a usable backup')

    def test_foreign_database_and_empty_library_are_refused(self):
        foreign = self.bdir / 'foreign.sqlite'
        c = sqlite3.connect(foreign); c.execute('CREATE TABLE t(x)'); c.execute('INSERT INTO t VALUES (1)'); c.commit(); c.close()
        self.refused(foreign, 'not a copy of this database')
        empty_lib = self.tmp / 'emptylib.sqlite'
        with contextlib.redirect_stdout(io.StringIO()):
            cli.run(['init', str(empty_lib)])
        fold(empty_lib)
        shutil.copyfile(empty_lib, self.bdir / 'emptylib.sqlite')
        self.refused(self.bdir / 'emptylib.sqlite', 'row counts differs')

    def test_copy_with_other_content_is_refused(self):
        b = make_copy(self.db, self.bdir / 'b.sqlite')
        c = sqlite3.connect(b); c.execute("UPDATE observations SET summary = 'edited' WHERE rowid = (SELECT min(rowid) FROM observations)"); c.commit(); c.close()
        self.refused(b, 'content differs')

    def test_backup_of_an_older_version_is_refused(self):
        b2 = make_copy(self.db, self.bdir / 'v2.sqlite')
        self.add_migration(4)
        self.run_m('--backup', str(b2), '--target', '3')
        self.assertEqual(header_uv(self.db), 3)
        self.refused(b2, 'schema version')

    def test_truncated_copy_is_refused(self):
        b = make_copy(self.db, self.bdir / 'b.sqlite')
        data = b.read_bytes(); b.write_bytes(data[:len(data) // 2])
        db_sha = sha(self.db)
        with self.assertRaisesRegex(ValueError, 'refusing to migrate') as cm:
            self.run_m('--backup', str(b))
        self.assertTrue(any(k in str(cm.exception) for k in ('cannot be read', 'integrity check', 'not a copy')), cm.exception)
        self.assertEqual(sha(self.db), db_sha)

    def test_backup_with_a_pending_wal_is_refused(self):
        b = make_copy(self.db, self.bdir / 'b.sqlite')
        Path(str(b) + '-wal').write_bytes(b'\0' * 64)
        self.refused(b, 'not self-contained')

    def test_the_database_itself_or_an_alias_is_refused(self):
        aliases = [str(self.db), str(self.d) + os.sep + '.' + os.sep + 'lib.sqlite']
        if os.path.normcase('A') == 'a':
            aliases.append(str(self.db).upper())
        hard = self.d / 'hard.sqlite'
        try:
            os.link(self.db, hard); aliases.append(str(hard))
        except OSError:
            pass
        for a in aliases:
            with self.subTest(alias=a[-30:]):
                self.refused(a, 'database itself', check_dir=False)

    def test_link_to_a_valid_copy_is_refused(self):
        b = make_copy(self.db, self.bdir / 'b.sqlite')
        link = self.tmp / 'link.sqlite'
        try:
            os.symlink(b, link)
        except OSError:
            self.skipTest('this account cannot create symbolic links')
        self.refused(link, 'is a link')

    def test_database_changed_after_verification_applies_nothing(self):
        b = make_copy(self.db, self.bdir / 'b.sqlite')
        real = migrate.verify_backup

        def then_another_migrator(*a):
            r = real(*a)
            c = sqlite3.connect(self.db, isolation_level=None)
            try:
                migrate.apply(c, 3, self.mdir / EXTRA[3])
            finally:
                c.close()
            return r
        with mock.patch.object(migrate, 'verify_backup', side_effect=then_another_migrator):
            with self.assertRaisesRegex(ValueError, 'changed after the backup was verified'):
                self.run_m('--backup', str(b))
        c = sqlite3.connect(self.db)
        try:
            self.assertEqual(c.execute('SELECT version FROM schema_migrations ORDER BY 1').fetchall(), [(2,), (3,)])
        finally:
            c.close()


if __name__ == '__main__':
    unittest.main(verbosity=1)
