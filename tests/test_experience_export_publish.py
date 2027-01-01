"""F05-004-R1.1, block E (GPT-R1-05; related F-12/T-11): an experience export only appears under its final name when it
is complete, closed and verified. While it is being written, after a failure, and after an abrupt end of the process,
the final name does not exist; a file of someone else is never removed; nothing is ever overwritten.

Synthetic stores in temporary folders (consent enabled first; no notes, no private text). Format and CLI output are
unchanged: mcl-experience-export/2, one JSON document.

Red on dde9531: the final name exists (with a partial document) while the export is written, and an abrupt end of the
process leaves a truncated file under the final name.
Atomic visibility is not durability: nothing here is about power loss.
"""
import json, os, shutil, sqlite3, subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_experience import ExperienceError, Store  # noqa: E402
from mcl_experience import store as store_mod  # noqa: E402

OBS = 'mcl:obs:local:L-0123456789abcdef01234567'
AT = '2026-12-11T00:00:00Z'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d = self.tmp / 'exp'; self.d.mkdir()
        self.s = Store(self.d / 'exp.sqlite'); self.s.enable('p')
        c = sqlite3.connect(self.s.path)
        c.executemany('INSERT INTO events(at, project, kind, observation_id, actor) VALUES(?,?,?,?,?)',
                      [(AT, 'p', 'selected', OBS, 'user')] * 1200)
        c.commit(); c.close()
        self.out = self.tmp / 'out'; self.out.mkdir()
        self.dest = self.out / 'e.json'

    def listing(self):
        return sorted(os.listdir(self.out))


class Visibility(Base):
    def test_the_final_name_never_shows_a_partial_export(self):
        seen, real = [], store_mod._dump_event

        def dump_and_look(f, event, first):
            real(f, event, first)
            if event['id'] in (1, 600, 1200):
                seen.append(os.path.lexists(self.dest))
        with mock.patch.object(store_mod, '_dump_event', side_effect=dump_and_look):
            r = self.s.export(self.dest)
        self.assertEqual(seen, [False, False, False], 'the final name existed while the export was written')
        self.assertEqual((r['exported'], r['complete'], r['format']), (1200, True, 'mcl-experience-export/2'))
        doc = json.loads(self.dest.read_text(encoding='utf-8'))
        self.assertEqual((doc['count'], doc['complete'], len(doc['events'])), (1200, True, 1200))
        self.assertEqual(self.listing(), ['e.json'], 'a temporary file was left behind')
        self.assertNotIn('warnings', r)

    def test_failures_leave_no_final_name_and_nothing_of_ours(self):
        def boom(*a, **kw):
            raise RuntimeError('synthetic failure')
        for target in ('_dump_event', '_verify_written', '_publish'):
            with self.subTest(phase=target):
                if not hasattr(store_mod, target):
                    self.fail(f'{target} does not exist in this tree')
                with mock.patch.object(store_mod, target, side_effect=boom), self.assertRaises(RuntimeError):
                    self.s.export(self.dest)
                self.assertEqual(self.listing(), [], f'{target}: something was left or published')

    def test_a_corrupted_temporary_file_is_not_published(self):
        real = store_mod._verify_written

        def corrupt_then_verify(tmp, *a):
            with open(tmp, 'r+b') as f:
                f.seek(40); f.write(b'#')
            return real(tmp, *a)
        with mock.patch.object(store_mod, '_verify_written', side_effect=corrupt_then_verify):
            with self.assertRaisesRegex(ExperienceError, 'did not verify'):
                self.s.export(self.dest)
        self.assertEqual(self.listing(), [])


class NoOverwriteNoForeignRemoval(Base):
    def test_an_existing_file_is_refused_and_kept(self):
        self.dest.write_text('someone else (synthetic)\n', encoding='ascii')
        with self.assertRaisesRegex(ExperienceError, 'never overwrites'):
            self.s.export(self.dest)
        self.assertEqual(self.dest.read_text(encoding='ascii'), 'someone else (synthetic)\n')

    def test_a_file_appearing_under_the_final_name_during_the_export_is_kept(self):
        real = store_mod._dump_event

        def someone_creates_it(f, event, first):
            real(f, event, first)
            if event['id'] == 700:
                self.dest.write_text('someone else (synthetic)\n', encoding='ascii')
        with mock.patch.object(store_mod, '_dump_event', side_effect=someone_creates_it):
            with self.assertRaisesRegex(ExperienceError, 'never overwrites'):
                self.s.export(self.dest)
        self.assertEqual(self.dest.read_text(encoding='ascii'), 'someone else (synthetic)\n',
                         'a file this export did not create was removed or changed')
        self.assertEqual(self.listing(), ['e.json'])

    def test_a_taken_temporary_name_is_skipped(self):
        a, b = 'a' * 32, 'b' * 32
        canary = self.out / f'.e.json.mcl-export-{a}.tmp'
        canary.write_text('someone else (synthetic)\n', encoding='ascii')
        it = iter((a, b))
        with mock.patch.object(store_mod.secrets, 'token_hex', side_effect=lambda n=None: next(it)):
            self.assertEqual(self.s.export(self.dest)['exported'], 1200)
        self.assertEqual(canary.read_text(encoding='ascii'), 'someone else (synthetic)\n')
        self.assertEqual(self.listing(), sorted([canary.name, 'e.json']))


CHILD = textwrap.dedent('''
    import os, sys
    root, store, dest = sys.argv[1:4]
    sys.path.insert(0, root)
    from mcl_experience import Store
    from mcl_experience import store as store_mod
    real = store_mod._dump_event
    def dump(f, event, first):
        real(f, event, first)
        if event['id'] == 700:
            f.raw.flush() if hasattr(f, 'raw') else f.flush()
            os._exit(3)  # abrupt end in the middle of the export
    store_mod._dump_event = dump
    Store(store).export(dest)
''')


class AbruptEnd(Base):
    def test_an_abrupt_end_never_leaves_a_partial_file_under_the_final_name(self):
        script = self.tmp / 'child_export.py'
        script.write_text(CHILD, encoding='utf-8')
        p = subprocess.run([sys.executable, '-I', '-B', str(script), str(ROOT), str(self.s.path), str(self.dest)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 3, p.stderr[-2000:])
        self.assertFalse(os.path.lexists(self.dest), 'a partial export exists under the final name')
        left = self.listing()
        self.assertTrue(all(n.startswith('.e.json.mcl-export-') and n.endswith('.tmp') for n in left), left)


if __name__ == '__main__':
    unittest.main(verbosity=1)
