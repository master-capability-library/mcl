"""F05-004-R1, block B (finding F-08, T-08): exchange.backup validates before creating anything, writes an exclusive
temporary file, verifies the logical identity of the copy and publishes it without ever overwriting.

Everything runs in temporary directories on synthetic libraries (the DEMO skills). Comparisons are made with direct SQL
dumps written here, not with the code under test; only the DbIdentity class imports code/db_identity.py (lazily).
"""
import gzip, hashlib, io, os, shutil, sqlite3, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / 'code'
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tests'))
from mcl_library import exchange as ex, library as L  # noqa: E402
from mcl_library import __main__ as cli  # noqa: E402


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dump(db):
    """Every row of every stored table (virtual tables excluded), in a total order, via a read-only connection."""
    c = sqlite3.connect(Path(db).resolve().as_uri() + '?mode=ro', uri=True)
    c.text_factory = bytes
    try:
        out = {}
        tables = [r[0].decode() for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND sql NOT LIKE 'CREATE VIRTUAL TABLE%' ORDER BY name")]
        for t in tables:
            q = '"' + t.replace('"', '""') + '"'
            try:
                rows = c.execute(f'SELECT rowid, * FROM {q} ORDER BY rowid').fetchall()
            except sqlite3.OperationalError:  # WITHOUT ROWID
                n = len(c.execute(f'SELECT * FROM {q} LIMIT 0').description)
                rows = c.execute(f'SELECT * FROM {q} ORDER BY ' + ','.join(str(i + 1) for i in range(n))).fetchall()
            out[t] = rows
        out['__user_version__'] = c.execute('PRAGMA user_version').fetchone()[0]
        return out
    finally:
        c.close()


def listing(d):
    return sorted(os.listdir(d))


def fold(db):
    """Checkpoint and switch the fixture to journal_mode=DELETE so its main file holds every row."""
    c = sqlite3.connect(db)
    c.execute('PRAGMA wal_checkpoint(TRUNCATE)'); c.execute('PRAGMA journal_mode=DELETE'); c.close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src_dir = self.tmp / 'src'; self.src_dir.mkdir()
        self.out = self.tmp / 'out'; self.out.mkdir()
        self.lib = self.src_dir / 'lib.sqlite'
        cli.run(['demo', str(self.lib)])
        fold(self.lib)
        self.lib_sha = sha(self.lib)

    def assertRefusedNothingWritten(self, src, dest, **kw):
        parent = Path(os.path.abspath(dest)).parent
        before_out = listing(parent) if parent.is_dir() else None
        with self.assertRaises(ex.ExchangeError):
            ex.backup(src, dest)
        if before_out is not None:
            self.assertEqual(listing(parent), before_out, 'the destination folder changed (partial file or temp left)')
        if kw.get('check_lib', True):
            self.assertEqual(sha(self.lib), self.lib_sha, 'the library changed')


class Control(Base):
    def test_valid_nonempty_backup_has_the_same_rows(self):
        dest = self.out / 'b.sqlite'
        r = ex.backup(self.lib, dest)
        self.assertEqual(listing(self.out), ['b.sqlite'], 'only the backup: no temporary file, no -wal or -journal')
        self.assertEqual(dump(dest), dump(self.lib))
        self.assertGreater(len(dump(dest)['observations']), 0)
        for k in ('backup', 'sha256', 'integrity_check', 'restore'):  # keys kept for existing consumers
            self.assertIn(k, r)
        self.assertEqual((r['backup'], r['sha256'], r['integrity_check']), ('b.sqlite', sha(dest), 'ok'))
        self.assertTrue(L.doctor(dest)['ok'])
        self.assertEqual(sha(self.lib), self.lib_sha)

    def test_snapshot_includes_pending_wal_frames(self):
        """A library in WAL with frames not yet checkpointed: the backup holds what a reader sees, not the stale main file."""
        w = sqlite3.connect(self.lib, isolation_level=None)
        w.execute('PRAGMA journal_mode=WAL'); w.execute('PRAGMA wal_autocheckpoint=0')
        w.execute("UPDATE observations SET summary = summary || ' (changed)' WHERE rowid = (SELECT min(rowid) FROM observations)")
        try:
            self.assertGreater(Path(str(self.lib) + '-wal').stat().st_size, 0)
            expected = dump(self.lib)
            dest = self.out / 'wal.sqlite'
            ex.backup(self.lib, dest)
            self.assertEqual(dump(dest), expected)
            self.assertEqual(listing(self.out), ['wal.sqlite'])
        finally:
            w.close()


class Refusals(Base):
    def test_missing_origin_or_directory_origin(self):
        self.assertRefusedNothingWritten(self.src_dir / 'absent.sqlite', self.out / 'b.sqlite')
        self.assertRefusedNothingWritten(self.src_dir, self.out / 'b.sqlite')

    def test_non_sqlite_origin_creates_nothing(self):
        junk = self.src_dir / 'junk.sqlite'; junk.write_bytes(b'not a database ' * 100)
        self.assertRefusedNothingWritten(junk, self.out / 'b.sqlite')

    def test_empty_or_foreign_database_is_not_a_library(self):
        empty = self.src_dir / 'empty.sqlite'; empty.write_bytes(b'')  # SQLite opens a 0-byte file as an empty database
        self.assertRefusedNothingWritten(empty, self.out / 'b.sqlite')
        foreign = self.src_dir / 'foreign.sqlite'
        c = sqlite3.connect(foreign); c.execute('CREATE TABLE t(x)'); c.execute('INSERT INTO t VALUES (1)'); c.commit(); c.close()
        self.assertRefusedNothingWritten(foreign, self.out / 'b.sqlite')

    def test_truncated_library_creates_nothing(self):
        cut = self.src_dir / 'cut.sqlite'
        data = self.lib.read_bytes(); cut.write_bytes(data[:len(data) // 2])
        self.assertRefusedNothingWritten(cut, self.out / 'b.sqlite')

    def test_existing_destination_is_never_touched(self):
        dest = self.out / 'b.sqlite'; dest.write_bytes(b'keep')
        self.assertRefusedNothingWritten(self.lib, dest)
        self.assertEqual(dest.read_bytes(), b'keep')

    def test_same_path_and_aliases_of_the_library_are_refused(self):
        # strings, not Path objects: pathlib would normalise the '.' and '..' spellings away before the call
        aliases = [self.lib, str(self.src_dir) + os.sep + '.' + os.sep + 'lib.sqlite',
                   str(self.src_dir / 'nowhere') + os.sep + '..' + os.sep + 'lib.sqlite']
        if os.path.normcase('A') == 'a':
            aliases.append(str(self.lib).upper())
        hard = self.src_dir / 'hard.sqlite'
        try:
            os.link(self.lib, hard); aliases.append(hard)
        except OSError:
            pass
        for a in aliases:
            with self.subTest(alias=str(a)[-40:]):
                self.assertRefusedNothingWritten(self.lib, a)

    def test_dangling_link_destination_is_refused_and_nothing_is_written_elsewhere(self):
        elsewhere = self.tmp / 'elsewhere'; elsewhere.mkdir()
        target = elsewhere / 'target.sqlite'
        link = self.out / 'b.sqlite'
        try:
            os.symlink(target, link)
        except OSError:
            self.skipTest('this account cannot create symbolic links')
        self.assertRefusedNothingWritten(self.lib, link)
        self.assertFalse(target.exists(), 'the backup was written through the link, outside the indicated folder')
        self.assertEqual(listing(elsewhere), [])

    def test_folder_behind_a_link_or_junction_is_refused(self):
        real = self.tmp / 'real'; real.mkdir()
        made = []
        sym = self.tmp / 'symdir'
        try:
            os.symlink(real, sym, target_is_directory=True); made.append(('symlink', sym))
        except OSError:
            pass
        junc = self.tmp / 'junc'
        try:
            import _winapi
            _winapi.CreateJunction(str(real), str(junc)); made.append(('junction', junc))
        except (ImportError, AttributeError, OSError):
            pass
        if not made:
            self.skipTest('neither a symbolic link nor a junction could be created without external programs')
        for kind, d in made:
            with self.subTest(kind=kind):
                self.assertRefusedNothingWritten(self.lib, d / 'b.sqlite')
                self.assertEqual(listing(real), [], f'the backup was written through a {kind}')
                self.assertRefusedNothingWritten(self.lib, d / 'sub' / 'b.sqlite')


class FailuresMidway(Base):
    def _proxy_connect(self, make_target):
        """sqlite3.connect for the destination (plain path, no URI) returns ``make_target(path)``; URIs stay real."""
        real = sqlite3.connect

        def fake(database, *a, **kw):
            if kw.get('uri'):
                return real(database, *a, **kw)
            return make_target(database, real)
        return mock.patch.object(ex.sqlite3, 'connect', side_effect=fake)

    def test_failure_during_the_copy_leaves_no_file(self):
        class NotAConnection:
            def __init__(self, c):
                self._c = c

            def __getattr__(self, n):
                return getattr(self._c, n)

        dest = self.out / 'b.sqlite'
        with self._proxy_connect(lambda p, real: NotAConnection(real(p))):
            with self.assertRaises(Exception):
                ex.backup(self.lib, dest)
        self.assertEqual(listing(self.out), [], 'a partial destination or temporary file was left behind')
        self.assertEqual(sha(self.lib), self.lib_sha)

    def test_copy_written_elsewhere_leaves_an_empty_file_that_is_never_published(self):
        """The writer connection is diverted to a decoy file: the file that would be published stays empty. The
        verification must read the FILE (a new read-only connection), not trust the writer connection."""
        decoy = self.tmp / 'decoy.sqlite'
        dest = self.out / 'b.sqlite'
        with self._proxy_connect(lambda p, real: real(decoy)):
            with self.assertRaises(Exception):
                ex.backup(self.lib, dest)
        self.assertEqual(listing(self.out), [], 'an empty copy was published or a temporary file was left')

    def test_verification_mismatch_publishes_nothing(self):
        import db_identity as dbi  # noqa: F401 (new module; imported here so the rest of the suite runs without it)
        real = ex.dbi.identity
        calls = []

        def tampered(conn):
            r = real(conn)
            calls.append(1)
            if len(calls) == 2:  # the copy
                r = dict(r, content_sha256='0' * 64)
            return r
        with mock.patch.object(ex.dbi, 'identity', side_effect=tampered):
            with self.assertRaises(ex.ExchangeError):
                ex.backup(self.lib, self.out / 'b.sqlite')
        self.assertEqual(listing(self.out), [])


class DbIdentity(unittest.TestCase):
    """code/db_identity.py: typed, total-order, streamed identity (new in F05-004-R1)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        sys.path.insert(0, str(CODE))
        import db_identity
        self.dbi = db_identity

    def ident(self, db):
        c = sqlite3.connect(db)
        try:
            return self.dbi.identity(c)
        finally:
            c.close()

    def make(self, name, value):
        p = self.tmp / name
        c = sqlite3.connect(p); c.execute('CREATE TABLE t(x)'); c.execute('INSERT INTO t VALUES (?)', (value,)); c.commit(); c.close()
        return p

    def test_storage_classes_never_collide(self):
        digests = {repr(v): self.ident(self.make(f'v{i}.sqlite', v))['content_sha256']
                   for i, v in enumerate((1, 1.0, '1', b'1', None, 0, '', b''))}
        self.assertEqual(len(set(digests.values())), len(digests), digests)

    def test_without_rowid_and_fts_shadow_tables_are_covered(self):
        p = self.tmp / 'x.sqlite'
        c = sqlite3.connect(p)
        c.execute('CREATE TABLE w(k TEXT PRIMARY KEY, v) WITHOUT ROWID')
        c.executemany('INSERT INTO w VALUES (?,?)', [('b', 2), ('a', 1)])
        c.execute('CREATE VIRTUAL TABLE f USING fts5(body)')
        c.execute("INSERT INTO f(body) VALUES ('alpha beta')")
        c.commit(); c.close()
        a = self.ident(p)
        self.assertIn('w', a['tables']); self.assertNotIn('f', a['tables']); self.assertIn('f_data', a['tables'])
        c = sqlite3.connect(p); c.execute("INSERT INTO f(body) VALUES ('gamma')"); c.commit(); c.close()
        self.assertNotEqual(self.ident(p)['content_sha256'], a['content_sha256'])

    def test_header_check_refuses_empty_short_and_foreign_files(self):
        for name, data in (('empty', b''), ('short', b'SQLite format 3\x00' + b'\0' * 10), ('foreign', b'x' * 200)):
            p = self.tmp / name; p.write_bytes(data)
            with self.subTest(name=name), self.assertRaises(self.dbi.IdentityError):
                self.dbi.read_header(p)
        h = self.dbi.read_header(self.make('ok.sqlite', 1))
        self.assertEqual(h['user_version'], 0)

    def test_identity_streams_instead_of_fetching_everything(self):
        p = self.tmp / 'big.sqlite'
        c = sqlite3.connect(p); c.execute('CREATE TABLE t(x)'); c.executemany('INSERT INTO t VALUES (?)', [(i,) for i in range(3000)]); c.commit()
        seen = []

        class Spy:
            def __init__(self, conn):
                self.c = conn

            def execute(self, *a):
                cur = self.c.execute(*a)
                return CurSpy(cur)

            def __getattr__(self, n):
                return getattr(self.c, n)

            def __setattr__(self, n, v):
                if n == 'c':
                    object.__setattr__(self, n, v)
                else:
                    setattr(self.c, n, v)

        class CurSpy:
            def __init__(self, cur):
                self.cur = cur

            def fetchall(self):
                seen.append('fetchall')
                return self.cur.fetchall()

            def __getattr__(self, n):
                return getattr(self.cur, n)

            def __iter__(self):
                return iter(self.cur)
        r = self.dbi.identity(Spy(c))
        c.close()
        self.assertEqual(r['tables'], {'t': 3000})
        self.assertNotIn('fetchall', seen)


class LegacyGzipBackup(unittest.TestCase):
    """code/backup_db.py (gzip backup of a closed database): does it share the F-08 defect?"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.db = self.tmp / 'db.sqlite'
        cli.run(['demo', str(self.db)]); fold(self.db)
        sys.path.insert(0, str(CODE))
        import backup_db
        self.bdb = backup_db

    def run_main(self, *args):
        with redirect_stdout(io.StringIO()):
            self.bdb.main([str(a) for a in args])

    def test_dangling_link_output_is_refused(self):
        elsewhere = self.tmp / 'elsewhere'; elsewhere.mkdir()
        out = self.tmp / 'b.sqlite.gz'
        try:
            os.symlink(elsewhere / 'target.gz', out)
        except OSError:
            self.skipTest('this account cannot create symbolic links')
        with self.assertRaises((SystemExit, OSError)):
            self.run_main(self.db, out)
        self.assertEqual(os.listdir(elsewhere), [], 'the gzip backup was written through the link')

    def test_failure_midway_leaves_no_partial_archive(self):
        real_open = gzip.open

        class Failing:
            def __init__(self, g):
                self.g, self.n = g, 0

            def write(self, b):
                self.n += 1
                if self.n > 1:
                    raise OSError('injected write failure')
                return self.g.write(b)

            def __enter__(self):
                return self

            def __exit__(self, *e):
                self.g.close()
                return False
        big = self.tmp / 'big.sqlite'
        c = sqlite3.connect(big); c.execute('CREATE TABLE t(x)')
        c.executemany('INSERT INTO t VALUES (?)', [(os.urandom(64),) for _ in range(40000)]); c.commit(); c.close()
        out = self.tmp / 'big.sqlite.gz'
        with mock.patch.object(self.bdb.gzip, 'open', side_effect=lambda *a, **kw: Failing(real_open(*a, **kw))):
            with self.assertRaises(OSError):
                self.run_main(big, out)
        self.assertFalse(out.exists(), 'a partial gzip archive with the backup name was left behind')


if __name__ == '__main__':
    unittest.main(verbosity=1)
