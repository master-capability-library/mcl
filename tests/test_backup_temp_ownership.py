"""F05-004-R1.1, block C (GPT-R1-03; related F-08/T-08): mcl_library.exchange.backup removes only what it PROVABLY
created. Creating the temporary file exclusively proves ownership of that file only (checked again by st_dev/st_ino
before removal); SQLite side files of that name (-journal, -wal, -shm) are never removed, and a name whose file or
side file already exists is never used.

Synthetic DEMO library in a temporary folder. Files that belong to "someone else" are canaries with invented content;
the random part of the temporary name is fixed with a patch of secrets.token_hex inside the module under test only.

Red on dde9531: a collision with an existing temporary name deletes the other file and its side files, and a side file
that appears during the run is deleted too; a published name that does not point to the verified copy is not noticed.
Not covered (stated in FINDINGS_AND_FIXES.md): code/backup_db.py can leave a partial .gz under its final name if the
process ends abruptly (neighbour risk, recoverable, not changed here).
"""
import contextlib, hashlib, io, os, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_library import exchange as ex  # noqa: E402
from mcl_library import __main__ as cli  # noqa: E402

SIDE = ('-journal', '-wal', '-shm')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def snapshot(d):
    return {n: sha(Path(d) / n) for n in sorted(os.listdir(d)) if (Path(d) / n).is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.db = self.tmp / 'lib.sqlite'
        with contextlib.redirect_stdout(io.StringIO()):
            cli.run(['demo', str(self.db)])
        c = sqlite3.connect(self.db)
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)'); c.execute('PRAGMA journal_mode=DELETE'); c.close()
        self.out = self.tmp / 'out'; self.out.mkdir()
        self.dest = self.out / 'b.sqlite'

    def tmp_name(self, token):
        return self.out / f'.b.sqlite.mcl-backup-{token}.tmp'

    def canary(self, path, text='someone else\'s file (synthetic canary)\n'):
        Path(path).write_text(text, encoding='ascii')
        return Path(path)

    def tokens(self, *values):
        it = iter(values)
        return mock.patch.object(ex.secrets, 'token_hex', side_effect=lambda n=None: next(it))


class Collisions(Base):
    def test_a_taken_name_is_skipped_and_never_touched(self):
        a, b = 'a' * 32, 'b' * 32
        for s in ('',) + SIDE:
            self.canary(str(self.tmp_name(a)) + s)
        before = snapshot(self.out)
        r, err = None, None
        with self.tokens(a, b):
            try:
                r = ex.backup(self.db, self.dest)
            except Exception as e:  # noqa: BLE001 - checked below, AFTER the canaries
                err = e
        after = snapshot(self.out)
        self.assertEqual({n: after.get(n) for n in before}, before, 'a file that was not ours was changed or removed')
        self.assertIsNone(err)
        self.assertTrue(r['verified'])
        self.assertEqual(set(after) - set(before), {'b.sqlite'}, 'something besides the backup was left')

    def test_a_side_file_alone_makes_the_name_unusable(self):
        for i, s in enumerate(SIDE):
            with self.subTest(side=s):
                taken, free = f'{i}' * 32, f'{i}f'.ljust(32, 'f')
                dest = self.out / f'b{i}.sqlite'
                side = self.canary(str(self.out / f'.{dest.name}.mcl-backup-{taken}.tmp') + s)
                before = snapshot(self.out)
                with self.tokens(taken, free):
                    self.assertTrue(ex.backup(self.db, dest)['verified'])
                self.assertEqual(sha(side), before[side.name], f'{s}: a side file that was not ours was touched')
                self.assertFalse((self.out / f'.{dest.name}.mcl-backup-{taken}.tmp').exists(),
                                 f'{s}: the name was used although its side file existed')

    def test_all_names_taken_nothing_written_nothing_removed(self):
        c = 'c' * 32
        self.canary(self.tmp_name(c))
        before = snapshot(self.out)
        err = None
        with self.tokens(*([c] * 8)):
            try:
                ex.backup(self.db, self.dest)
            except Exception as e:  # noqa: BLE001 - checked below, AFTER the canary
                err = e
        self.assertEqual(snapshot(self.out), before, 'a file that was not ours was changed or removed')
        self.assertIsInstance(err, ex.ExchangeError)
        self.assertIn('no free temporary name', str(err))


class Failures(Base):
    def test_a_side_file_appearing_during_the_run_is_kept_and_reported(self):
        real_copy = ex._copy
        planted = []

        def copy_then_someone_writes(src_conn, dst_conn):
            real_copy(src_conn, dst_conn)
            [name] = [n for n in os.listdir(self.out) if n.endswith('.tmp')]
            planted.append(self.canary(self.out / (name + '-wal')))
            raise RuntimeError('synthetic failure after the copy')
        with mock.patch.object(ex, '_copy', side_effect=copy_then_someone_writes):
            with self.assertRaises(RuntimeError) as cm:
                ex.backup(self.db, self.dest)
        side = planted[0]
        self.assertTrue(side.exists(), 'a side file not proven to be ours was removed')
        self.assertIn(side.name, ' '.join(getattr(cm.exception, '__notes__', [])), 'the file left in place was not reported')
        self.assertEqual([n for n in os.listdir(self.out) if n.endswith('.tmp')], [], 'our own temporary file was left')
        self.assertFalse(self.dest.exists())

    def test_failure_in_each_phase_leaves_the_folder_as_it_was(self):
        db_sha = sha(self.db)
        for target in ('_copy', '_identity_of_file', '_sha_file'):
            with self.subTest(phase=target):
                before = snapshot(self.out)
                with mock.patch.object(ex, target, side_effect=RuntimeError('synthetic ' + target)):
                    with self.assertRaises(RuntimeError):
                        ex.backup(self.db, self.dest)
                self.assertEqual(snapshot(self.out), before)
                self.assertEqual(sha(self.db), db_sha)

    def test_the_published_name_must_be_the_verified_file(self):
        real_link = os.link

        def link_to_something_else(src, dst, *a, **kw):
            Path(dst).write_bytes(b'not the verified copy (synthetic)\n')
        with mock.patch.object(ex.os, 'link', side_effect=link_to_something_else):
            with self.assertRaisesRegex(ex.ExchangeError, 'does not point to the verified copy'):
                ex.backup(self.db, self.dest)
        self.assertEqual(self.dest.read_bytes(), b'not the verified copy (synthetic)\n', 'a file not ours was changed')
        self.assertEqual([n for n in os.listdir(self.out) if n.endswith('.tmp')], [])
        r = ex.backup(self.db, self.out / 'ok.sqlite')  # the normal path still works and is the verified file
        self.assertEqual(r['sha256'], sha(self.out / 'ok.sqlite'))
        self.assertIs(os.link, real_link)


if __name__ == '__main__':
    unittest.main(verbosity=1)
