"""F05-004 integrator fix: read-only SQLite URIs must be percent-encoded. Standard library only.

Found by the adversarial reviews of the F05-004 services and maintenance work (pre-existing since F05-002/003):
mcl_library (doctor, exchange.export/versions/backup) and mcl_experience built `file:{path}?mode=ro` without encoding.
A '#' or '%XX' in a path made SQLite treat the rest as a URI fragment or escape, open ANOTHER file read-write-create
and silently drop mode=ro; `backup` then copied an empty database and reported integrity 'ok'. These tests use a
DEMO library under folder and file names with URI metacharacters and require correct results, byte-identical
sources and no stray files.
"""
import hashlib, os, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mcl_library import library as lib, exchange as ex, skills_import as si  # noqa: E402
from mcl_experience.store import Store, ExperienceError  # noqa: E402

DEMO = ROOT / 'examples' / 'demo_skills'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def listing(d):
    return sorted(str(p.relative_to(d)) for p in Path(d).rglob('*'))


def make_demo(path):
    lib.create(path)
    c = lib.open_for_write(path)
    try:
        si.apply(c, si.scan(DEMO, label='demo_skills'), batch_prefix='demo')
    finally:
        c.close()
    c = sqlite3.connect(path)  # checkpoint so the main file holds everything and sha256 is stable
    c.execute('PRAGMA wal_checkpoint(TRUNCATE)'); c.close()
    for side in ('-wal', '-shm'):
        Path(str(path) + side).unlink(missing_ok=True)


class UriMetacharacters(unittest.TestCase):
    NAMES = (('C#dir', 'lib#1.sqlite'), ('pct', 'l%41b.sqlite'), ('sp ace', 'a b#c.sqlite'))

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, True)

    def libs(self):
        for folder, name in self.NAMES:
            d = self.tmp / folder
            d.mkdir()
            p = d / name
            make_demo(p)
            yield d, p

    def test_doctor_reads_the_named_library_and_creates_nothing(self):
        for d, p in self.libs():
            before, h = listing(self.tmp), sha(p)
            r = lib.doctor(p)
            self.assertTrue(r['ok'], (p.name, r))
            self.assertGreater(r['observations_by_snapshot'].get('local', 0), 0, p.name)
            # A WAL library read with mode=ro gets its own -wal/-shm sidecars (normal SQLite); nothing else may appear.
            sidecars = {str((p.parent / (p.name + s)).relative_to(self.tmp)) for s in ('-wal', '-shm')}
            self.assertEqual(sorted(set(listing(self.tmp)) - sidecars), before, f'stray files after doctor on {p.name}')
            self.assertEqual(sha(p), h)

    def test_backup_copies_the_named_library_not_an_empty_one(self):
        for d, p in self.libs():
            dest = d / ('backup of ' + p.name)
            r = ex.backup(p, dest)
            self.assertEqual(r['integrity_check'], 'ok')
            n_src = sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True).execute('SELECT count(*) FROM observations').fetchone()[0]
            n_dst = sqlite3.connect(dest.resolve().as_uri() + '?mode=ro', uri=True).execute('SELECT count(*) FROM observations').fetchone()[0]
            self.assertGreater(n_src, 0)
            self.assertEqual(n_dst, n_src, f'backup of {p.name} is not a copy of it')
            stray = [x for x in listing(d) if not x.startswith(p.name) and not x.startswith('backup of ')]
            self.assertEqual(stray, [], f'stray files next to {p.name}')

    def test_backup_of_a_missing_library_is_refused(self):
        with self.assertRaises(ex.ExchangeError):
            ex.backup(self.tmp / 'nope#1.sqlite', self.tmp / 'out.sqlite')
        self.assertEqual(listing(self.tmp), [], 'nothing may be created for a missing source')

    def test_export_and_versions_read_the_named_library(self):
        for d, p in self.libs():
            h = sha(p)
            out = d / 'export dir'
            man = ex.export(p, out)
            self.assertGreater(man['records'], 0, p.name)
            key = sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True).execute(
                "SELECT original_key FROM observations WHERE snapshot='local' LIMIT 1").fetchone()[0]
            v = ex.versions(p, key)
            self.assertGreaterEqual(len(v['versions']), 1, p.name)
            self.assertEqual(sha(p), h)
            stray = [x for x in listing(d) if not x.startswith(p.name) and not x.startswith('export dir')]
            self.assertEqual(stray, [], f'stray files next to {p.name}')


class ExperienceStoreUri(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, True)

    def test_store_with_metacharacters_works_and_leaves_no_stray_file(self):
        d = self.tmp / 'C#x'; d.mkdir()
        s = Store(d / 'exp#1.sqlite')
        s.enable('demo')
        self.assertTrue(s.status('demo')['recording'])
        self.assertEqual(s.record('demo', 'considered', 'mcl:obs:local:abc', actor='user')['recorded'], True)
        self.assertEqual(sorted(p.name for p in d.iterdir()), ['exp#1.sqlite'])

    def test_wal_catalog_with_metacharacters_is_refused_and_unchanged(self):
        d = self.tmp / 'C#y'; d.mkdir()
        cat = d / 'cat#x.sqlite'
        make_demo(cat)
        c = sqlite3.connect(cat); c.execute('PRAGMA journal_mode=WAL'); c.close()
        for side in ('-wal', '-shm'):
            Path(str(cat) + side).unlink(missing_ok=True)
        h = sha(cat)
        with self.assertRaises(ExperienceError):
            Store(cat).enable('demo')
        self.assertEqual(sha(cat), h, 'a refused catalog must not be modified (journal mode, header)')
        self.assertEqual(sorted(p.name for p in d.iterdir() if not p.name.endswith(('-wal', '-shm'))), ['cat#x.sqlite'])


if __name__ == '__main__':
    unittest.main()
