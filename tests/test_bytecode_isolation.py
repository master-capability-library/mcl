"""F05-004-R1, block G (finding F-07, T-06): bytecode next to the sources runs instead of them under `python -I -B`; an
isolated, empty `-X pycache_prefix` makes the interpreter compile the source it was given.

Adapted from FABLE_REVIEW_001 repro/t_pyc_trust.py, part A only. Everything happens in a dummy package inside a
temporary folder: no bytecode of the repository or of the user is read, executed or deleted. (A child started without
the prefix still uses the interpreter's own standard-library bytecode at start-up, as every such run does.)

What it shows, under the tested conditions (this CPython, timestamp and unchecked-hash .pyc, this platform): without
the prefix, a planted .pyc with a valid header runs and the source is not even opened, while the source's SHA-256 is
unchanged; with the prefix, the tree's .pyc is not opened and the audited source runs. It does not show that the prefix
stops every kind of hostile local code: whoever can write the tree can also change the source (Git sees that change;
it does not see an ignored .pyc). The registered launcher does not pass the prefix today:
docs/proposals/F07_LAUNCHER_PYCACHE.md (proposal, not applied). F-07 is not closed in production by this test.
"""
import hashlib, importlib.util, marshal, os, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path

SOURCE = b"VALUE = 'audited-source'\n"
SOURCE_SHA256 = 'b1ba0d74a907bfe429df7411565cfaced00de97a21aeec233a492b3e472afdb3'
PLANTED = b"VALUE = 'planted-bytecode'\n"  # innocuous: only a different string
MODES = ('timestamp', 'unchecked-hash')
CHILD = ("import sys\n"
         "opened = []\n"
         "sys.addaudithook(lambda e, a: opened.append(a[0]) if e == 'open' and a and isinstance(a[0], str) else None)\n"
         "sys.path.insert(0, sys.argv[1])\n"
         "import r1dummy.mod as m\n"
         "print(m.VALUE)\n"
         "for p in opened:\n"
         "    print(p)\n")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def make_pkg(base, code_source, mode):
    """r1dummy/mod.py holds SOURCE; its __pycache__ holds bytecode compiled from code_source with a valid header."""
    root = base / 'pkgroot'
    pkg = root / 'r1dummy'
    (pkg / '__pycache__').mkdir(parents=True)
    (pkg / '__init__.py').write_bytes(b'')
    src = pkg / 'mod.py'
    src.write_bytes(SOURCE)
    st = src.stat()
    if mode == 'timestamp':  # valid while the source keeps its mtime and size
        header = importlib.util.MAGIC_NUMBER + struct.pack('<III', 0, int(st.st_mtime) & 0xFFFFFFFF, st.st_size & 0xFFFFFFFF)
    else:  # hash-based, check_source=0: never compared with the source
        header = importlib.util.MAGIC_NUMBER + struct.pack('<I', 0b01) + importlib.util.source_hash(SOURCE)
    pyc = pkg / '__pycache__' / f'mod.{sys.implementation.cache_tag}.pyc'
    pyc.write_bytes(header + marshal.dumps(compile(code_source, str(src), 'exec', dont_inherit=True)))
    return root, src, pyc


class Bytecode(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for d in ('cwd', 'tmp'):
            (self.tmp / d).mkdir()

    def run_child(self, root, *flags):
        env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ}
        env['TEMP'] = env['TMP'] = str(self.tmp / 'tmp')
        p = subprocess.run([sys.executable, '-I', *flags, '-c', CHILD, str(root)], capture_output=True, text=True,
                           env=env, cwd=str(self.tmp / 'cwd'), timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-500:])
        lines = p.stdout.splitlines()
        opened = set()
        for x in lines[1:]:
            a = os.path.normcase(os.path.abspath(x))
            if a.startswith(os.path.normcase(str(root)) + os.sep):
                opened.add(Path(x).resolve().relative_to(root.resolve()).as_posix())
        return lines[0], opened

    def test_fixture_source_has_the_fixed_hash(self):
        self.assertEqual(sha(SOURCE), SOURCE_SHA256)

    def test_equivalent_pyc_is_what_runs_without_a_prefix(self):
        root, _src, pyc = make_pkg(self.tmp / 'eq', SOURCE, 'timestamp')
        value, opened = self.run_child(root, '-B')
        self.assertEqual(value, 'audited-source')
        self.assertIn('r1dummy/__pycache__/' + pyc.name, opened, 'the bytecode was used')
        self.assertNotIn('r1dummy/mod.py', opened, 'the source was not even read')

    def test_planted_pyc_runs_instead_of_the_unchanged_source(self):
        """Control: the hazard is real, so the prefix test below cannot pass vacuously."""
        for mode in MODES:
            with self.subTest(mode=mode):
                root, src, _pyc = make_pkg(self.tmp / ('planted-' + mode), PLANTED, mode)
                value, opened = self.run_child(root, '-B')
                self.assertEqual(value, 'planted-bytecode')
                self.assertNotIn('r1dummy/mod.py', opened)
                self.assertEqual(sha(src.read_bytes()), SOURCE_SHA256, 'the audited source never changed')

    def test_isolated_prefix_runs_the_source_and_leaves_the_tree_alone(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                base = self.tmp / ('prefix-' + mode)
                root, src, pyc = make_pkg(base, PLANTED, mode)
                kept = pyc.read_bytes()
                prefix = base / 'empty_prefix'
                prefix.mkdir()
                value, opened = self.run_child(root, '-B', '-X', f'pycache_prefix={prefix}')
                self.assertEqual(value, 'audited-source')
                self.assertIn('r1dummy/mod.py', opened, 'the source was read')
                self.assertEqual([o for o in opened if '__pycache__' in o], [], 'no bytecode of the tree was opened')
                self.assertEqual(list(prefix.iterdir()), [], 'with -B nothing is written to the prefix')
                self.assertEqual((pyc.read_bytes(), sha(src.read_bytes())), (kept, SOURCE_SHA256), 'nothing changed in the tree')

    def test_without_B_the_cache_is_written_to_the_prefix_not_the_tree(self):
        """Informative for the launcher proposal: a writable prefix receives the new bytecode; the tree is untouched."""
        base = self.tmp / 'write'
        root, _src, pyc = make_pkg(base, PLANTED, 'timestamp')
        kept = pyc.read_bytes()
        prefix = base / 'prefix'
        prefix.mkdir()
        value, _opened = self.run_child(root, '-X', f'pycache_prefix={prefix}')
        self.assertEqual(value, 'audited-source')
        self.assertEqual(pyc.read_bytes(), kept)
        self.assertTrue(any(p.name == pyc.name for p in prefix.rglob('*.pyc')))


if __name__ == '__main__':
    unittest.main(verbosity=1)
