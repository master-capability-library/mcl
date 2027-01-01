"""F05-004-R1.1, block A (GPT-R1-01; related F-10/T-09): code/migrate.py applies a run of migrations under ONE write
transaction held from the re-check to the end, so nothing can write to the database between the backup verification
and the end of the run, and no reader sees a partial run.

Synthetic DEMO libraries in temporary folders, in journal_mode DELETE and WAL; synthetic migrations 003/004 in a copy
of code/migrations. Semantics this relies on were measured first (raw/P0_probe_a_txn.json, Python 3.12.7, SQLite
3.45.3): with autocommit=True, executescript() does not commit, commit()/rollback() do nothing, BEGIN IMMEDIATE blocks
other writers until COMMIT/ROLLBACK, ROLLBACK TO undoes a savepoint without releasing the lock, and mode=rw never
creates a file.

Red on dde9531: a write between verification and migration is not detected, another writer can write and a reader can
see user_version 3 between migrations 3 and 4, a transaction statement inside a migration file commits early, a held
write lock surfaces as a bare OperationalError after 5 s, and a database removed after verification is re-created
empty. The tests marked CONTRACT CHANGE document behaviour that differs from the historical runner on purpose
(FINDINGS_AND_FIXES.md, A): they are red on dde9531 by design and need the founder's acceptance.
"""
import contextlib, io, os, shutil, sqlite3, subprocess, sys, tempfile, textwrap, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / 'code'
for _p in (ROOT, CODE):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import migrate  # noqa: E402
from mcl_library import __main__ as cli  # noqa: E402

REAL_CONNECT = sqlite3.connect
MODES = ('DELETE', 'WAL')


def state(db):
    """(user_version, ledger versions, user tables) read through an ordinary connection: like any later user of the
    file, it rolls back a hot journal left by an interrupted writer first."""
    c = REAL_CONNECT(db)
    try:
        uv = c.execute('PRAGMA user_version').fetchone()[0]
        ledger = [r[0] for r in c.execute('SELECT version FROM schema_migrations ORDER BY 1')]
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return uv, ledger, tables
    finally:
        c.close()


def make_copy(db, dest):
    src = REAL_CONNECT(Path(db).resolve().as_uri() + '?mode=ro', uri=True)
    dst = REAL_CONNECT(dest)
    try:
        src.backup(dst)
        dst.execute('PRAGMA journal_mode=DELETE')
    finally:
        dst.close(); src.close()
    return Path(dest)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.mdir = self.tmp / 'migrations'; shutil.copytree(CODE / 'migrations', self.mdir)
        self.bdir = self.tmp / 'backups'; self.bdir.mkdir()

    def lib(self, mode, tag=''):
        d = self.tmp / ('lib_' + mode + tag); d.mkdir()
        db = d / 'lib.sqlite'
        with contextlib.redirect_stdout(io.StringIO()):
            cli.run(['demo', str(db)])
        c = REAL_CONNECT(db)
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        if mode == 'DELETE':
            c.execute('PRAGMA journal_mode=DELETE')
        c.close()
        self.assertEqual(state(db)[:2], (2, [2]), 'fixture precondition')
        return db

    def migration(self, v, sql):
        (self.mdir / f'{v:03d}_r11_probe_{v}.sql').write_text(sql, encoding='utf-8')

    def run_m(self, db, *args):
        b = make_copy(db, self.bdir / (db.parent.name + '-' + str(len(os.listdir(self.bdir))) + '.sqlite'))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            migrate.main([str(db), '--migrations-dir', str(self.mdir), '--backup', str(b), *args])
        return out.getvalue()

    def hook_rw_connect(self, action):
        """Run ``action(db)`` once, just before code/migrate.py opens its first connection that is not read-only
        (the write phase), then open that connection for real. The same hook works on dde9531 (plain path) and here
        (mode=rw URI)."""
        fired = []

        def hook(database, *a, **kw):
            if not fired and 'mode=ro' not in str(database) and str(database) != ':memory:':
                fired.append(str(database))
                action()
            return REAL_CONNECT(database, *a, **kw)
        return fired, mock.patch.object(migrate.sqlite3, 'connect', side_effect=hook)


class ExclusionDuringTheRun(Base):
    def test_a_write_between_verification_and_the_lock_is_detected(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                db = self.lib(mode)
                self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')

                def other_writer():
                    w = REAL_CONNECT(db, isolation_level=None)
                    try:
                        w.execute("UPDATE observations SET summary = 'changed by another writer' "
                                  "WHERE rowid = (SELECT min(rowid) FROM observations)")
                    finally:
                        w.close()
                fired, patch = self.hook_rw_connect(other_writer)
                with patch, self.assertRaisesRegex(ValueError, 'changed after the backup was verified'):
                    self.run_m(db)
                self.assertTrue(fired)
                uv, ledger, tables = state(db)
                self.assertEqual((uv, ledger), (2, [2]), 'a migration was applied to a database that changed')
                self.assertNotIn('r11_three', tables)
                for f in self.mdir.glob('003_*'):
                    f.unlink()

    def test_no_other_writer_and_no_reader_sees_a_partial_run(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                db = self.lib(mode)
                self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')
                self.migration(4, 'CREATE TABLE r11_four(x INTEGER);\n')
                seen, real_apply = [], migrate.apply

                def apply_then_look(c, v, path):
                    real_apply(c, v, path)
                    if v != 3:
                        return
                    r = REAL_CONNECT(db.resolve().as_uri() + '?mode=ro', uri=True, timeout=0.2)
                    try:
                        seen.append(('reader', r.execute('PRAGMA user_version').fetchone()[0]))
                    except sqlite3.OperationalError:
                        seen.append(('reader', 'LOCKED'))  # DELETE mode, cache spilled: not visible either
                    finally:
                        r.close()
                    w = REAL_CONNECT(db, isolation_level=None, timeout=0.2)
                    try:
                        w.execute('BEGIN IMMEDIATE')
                        seen.append(('writer', 'ACQUIRED'))
                        w.execute('ROLLBACK')
                    except sqlite3.OperationalError:
                        seen.append(('writer', 'REFUSED'))
                    finally:
                        w.close()
                with mock.patch.object(migrate, 'apply', side_effect=apply_then_look):
                    out = self.run_m(db)
                self.assertIn('APPLIED 004_r11_probe_4.sql', out)
                self.assertIn(dict(seen)['reader'], (2, 'LOCKED'), f'{mode}: a reader saw migration 3 before the end')
                self.assertEqual(dict(seen)['writer'], 'REFUSED', f'{mode}: another writer got the lock between migrations')
                self.assertEqual(state(db)[:2], (4, [2, 3, 4]))
                for f in list(self.mdir.glob('003_*')) + list(self.mdir.glob('004_*')):
                    f.unlink()

    def test_another_writer_is_refused_within_a_bounded_time(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                db = self.lib(mode)
                self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')
                holder = REAL_CONNECT(db, isolation_level=None)
                try:
                    holder.execute('BEGIN IMMEDIATE')
                    t0 = time.perf_counter()
                    with self.assertRaisesRegex(ValueError, 'another connection is writing'):
                        self.run_m(db)
                    elapsed = time.perf_counter() - t0
                finally:
                    holder.execute('ROLLBACK'); holder.close()
                self.assertLess(elapsed, migrate.LOCK_TIMEOUT_S + 3.0)
                self.assertEqual(state(db)[:2], (2, [2]))
                for f in self.mdir.glob('003_*'):
                    f.unlink()

    def test_a_database_removed_after_verification_is_not_recreated(self):
        db = self.lib('DELETE')
        self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')

        def remove():
            for suffix in ('', '-journal', '-wal', '-shm'):
                p = Path(str(db) + suffix)
                if p.exists():
                    p.unlink()
        fired, patch = self.hook_rw_connect(remove)
        with patch, self.assertRaisesRegex(ValueError, 'cannot be opened read-write'):
            self.run_m(db)
        self.assertTrue(fired)
        self.assertFalse(db.exists(), 'the migrator created a new (empty) database file')


class MigrationFiles(Base):
    def test_a_failing_migration_keeps_the_earlier_ones_as_before(self):
        """Historical contract kept: migration 4 fails -> undone; migration 3 of the same run stays applied."""
        for mode in MODES:
            with self.subTest(mode=mode):
                db = self.lib(mode)
                self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')
                self.migration(4, 'CREATE TABLE r11_four(x INTEGER);\nINSERT INTO r11_no_such_table VALUES (1);\n')
                with self.assertRaises(sqlite3.OperationalError):
                    self.run_m(db)
                uv, ledger, tables = state(db)
                self.assertEqual((uv, ledger), (3, [2, 3]))
                self.assertIn('r11_three', tables)
                self.assertNotIn('r11_four', tables)
                for f in list(self.mdir.glob('003_*')) + list(self.mdir.glob('004_*')):
                    f.unlink()

    def test_transaction_statements_inside_a_migration_are_refused(self):
        for i, body in enumerate(('CREATE TABLE r11_a(x);\nCOMMIT;\nBEGIN;\nCREATE TABLE r11_b(x);\n',
                                  'SAVEPOINT r11;\nCREATE TABLE r11_a(x);\nRELEASE r11;\n')):
            with self.subTest(body=body.splitlines()[1]):
                db = self.lib('WAL', str(i))
                self.migration(3, body)
                with self.assertRaises(sqlite3.DatabaseError):
                    self.run_m(db)
                uv, ledger, tables = state(db)
                self.assertEqual((uv, ledger), (2, [2]))
                self.assertNotIn('r11_a', tables)
                for f in self.mdir.glob('003_*'):
                    f.unlink()

    def test_a_trigger_body_in_a_migration_is_not_transaction_control(self):
        db = self.lib('WAL')
        self.migration(3, 'CREATE TABLE r11_t(x INTEGER);\nCREATE TABLE r11_log(x INTEGER);\n'
                          'CREATE TRIGGER r11_tr AFTER INSERT ON r11_t BEGIN INSERT INTO r11_log VALUES (new.x); END;\n')
        self.assertIn('APPLIED 003_r11_probe_3.sql', self.run_m(db))
        self.assertEqual(state(db)[:2], (3, [2, 3]))

    def test_apply_modes(self):
        db = self.lib('WAL')
        self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')
        path = next(self.mdir.glob('003_*'))
        legacy = REAL_CONNECT(db, isolation_level=None)
        try:
            legacy.execute('BEGIN IMMEDIATE')
            with self.assertRaises(migrate.MigrationRefused) as cm:
                migrate.apply(legacy, 3, path)
            self.assertEqual(cm.exception.reason, 'UNSAFE_CONNECTION')
            legacy.execute('ROLLBACK')
        finally:
            legacy.close()
        self.assertEqual(state(db)[:2], (2, [2]))
        nested = REAL_CONNECT(db, autocommit=True)
        try:
            nested.execute('BEGIN IMMEDIATE')
            migrate.apply(nested, 3, path)
            self.assertTrue(nested.in_transaction)
            nested.execute('ROLLBACK')
        finally:
            nested.close()
        self.assertEqual(state(db)[:2], (2, [2]), 'nested apply committed by itself')
        auto = REAL_CONNECT(db, isolation_level=None)  # autonomous mode, as mcl_library.library.create uses it
        try:
            migrate.apply(auto, 3, path)
        finally:
            auto.close()
        self.assertEqual(state(db)[:2], (3, [2, 3]))


CHILD = textwrap.dedent('''
    import os, sys
    root, db, mdir, backup = sys.argv[1:5]
    sys.path[:0] = [root, os.path.join(root, 'code')]
    import migrate
    real = migrate.apply
    def apply(c, v, path):
        real(c, v, path)
        if v == 3:
            sys.stdout.flush()
            os._exit(3)  # abrupt end of the process right after migration 3 of a run of 3 and 4
    migrate.apply = apply
    migrate.main([db, '--migrations-dir', mdir, '--backup', backup])
''')


class ContractChange(Base):
    """CONTRACT CHANGE (needs the founder's acceptance): an abrupt end of the process, or SQLite itself ending the
    transaction, keeps NOTHING of the run. Historically the migrations committed before it stayed applied."""

    def test_abrupt_end_keeps_nothing_of_the_run(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                db = self.lib(mode)
                self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')
                self.migration(4, 'CREATE TABLE r11_four(x INTEGER);\n')
                b = make_copy(db, self.bdir / f'abrupt-{mode}.sqlite')
                script = self.tmp / 'child_abrupt.py'
                script.write_text(CHILD, encoding='utf-8')
                p = subprocess.run([sys.executable, '-I', '-B', str(script), str(ROOT), str(db), str(self.mdir), str(b)],
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(p.returncode, 3, p.stderr[-2000:])
                uv, ledger, tables = state(db)
                self.assertEqual((uv, ledger), (2, [2]), f'{mode}: part of an interrupted run was kept')
                self.assertNotIn('r11_three', tables)
                k = REAL_CONNECT(db)
                try:
                    self.assertEqual(k.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                finally:
                    k.close()
                for f in list(self.mdir.glob('003_*')) + list(self.mdir.glob('004_*')):
                    f.unlink()

    def test_sqlite_ending_the_transaction_keeps_nothing_of_the_run(self):
        db = self.lib('WAL')
        self.migration(3, 'CREATE TABLE r11_three(x INTEGER);\n')
        self.migration(4, "CREATE TABLE r11_four(x INTEGER);\nCREATE TRIGGER r11_abort BEFORE INSERT ON r11_four "
                          "BEGIN SELECT RAISE(ROLLBACK, 'r11 synthetic abort'); END;\nINSERT INTO r11_four VALUES (1);\n")
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_m(db)
        uv, ledger, tables = state(db)
        self.assertEqual((uv, ledger), (2, [2]))
        self.assertNotIn('r11_three', tables)


if __name__ == '__main__':
    unittest.main(verbosity=1)
