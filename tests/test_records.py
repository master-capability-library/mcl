"""What the records of MCL have in common (mcl_records). Synthetic data only."""
import json, os, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import mcl_records as R  # noqa: E402
from mcl_core import Engine  # noqa: E402
from mcl_library import exchange, library as lib, skills_import as si  # noqa: E402

A, B = 'a' * 64, 'b' * 64


class Folder(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.d, True)

    def refuses(self, code, f, *a):
        with self.assertRaises(R.RecordError) as c:
            f(*a)
        self.assertEqual(c.exception.code, code)
        return str(c.exception)


class Form(Folder):
    def test_the_digest_depends_on_the_content_and_not_on_the_order(self):
        a = R.seal({'x': 1, 'y': ['á', None, True]}); b = R.seal({'y': ['á', None, True], 'x': 1})
        self.assertEqual(a['digest'], b['digest']); self.assertTrue(R.intact(a))
        self.assertTrue(R.intact(R.loads(R.dumps(a))))
        self.assertFalse(R.intact({**a, 'x': 2})); self.assertFalse(R.intact({'x': 1})); self.assertFalse(R.intact([]))
        self.refuses('BAD_RECORD', R.seal, a)

    def test_what_is_not_json_is_refused(self):
        for bad in ({'x': float('nan')}, {'x': float('inf')}, {1: 2}, {'x': {1: 2}}, {'x': b''}, {'x': '\ud800'}, {'x': {2}}):
            with self.subTest(bad=ascii(bad)):
                self.refuses('BAD_RECORD', R.canonical, bad)

    def test_a_file_is_read_strictly_and_its_text_is_not_repeated(self):
        for code, data in (('DUPLICATE_KEY', b'{"CANARY":1,"CANARY":2}'), ('NON_FINITE_NUMBER', b'{"CANARY":NaN}'), ('NOT_JSON', b'CANARY'),
                           ('INVALID_UNICODE', b'{"CANARY":"\\ud800"}'), ('JSON_TOO_DEEP', b'[' * 99), ('BAD_RECORD', b'["CANARY"]'),
                           ('TOO_LARGE', b' ' * (R.MAX_BYTES + 1))):
            with self.subTest(code=code):
                self.assertNotIn('CANARY', self.refuses(code, R.loads, data))
                (self.d / code).write_bytes(data); self.refuses(code, R.read, self.d / code)
        self.assertNotIn(str(self.d), self.refuses('UNREADABLE', R.read, self.d / 'CANARY'))


class Files(Folder):
    def test_a_new_name_gets_the_whole_content_and_nothing_else_stays(self):
        sha = R.write_new(self.d / 'r.json', b'{}\n')
        self.assertEqual(((self.d / 'r.json').read_bytes(), os.listdir(self.d), len(sha)), (b'{}\n', ['r.json'], 64))

    def test_an_existing_name_is_never_overwritten(self):
        (self.d / 'r.json').write_bytes(b'mine')
        self.refuses('DESTINATION', R.write_new, self.d / 'r.json', b'{}')
        real = exchange.new_file_destination                                   # somebody takes the name after the check
        with mock.patch.object(exchange, 'new_file_destination', lambda p, w: Path(p)):
            self.refuses('DESTINATION', R.write_new, self.d / 'r.json', b'{}')
        self.assertIs(exchange.new_file_destination, real)
        self.assertEqual(((self.d / 'r.json').read_bytes(), os.listdir(self.d)), (b'mine', ['r.json']))

    def test_a_failure_leaves_neither_a_name_nor_a_temporary(self):
        with mock.patch.object(R.os, 'fsync', side_effect=OSError('disk')), self.assertRaises(OSError):
            R.write_new(self.d / 'r.json', b'{}')
        self.assertEqual(os.listdir(self.d), [])
        self.refuses('DESTINATION', R.write_new, self.d / 'no' / 'r.json', b'{}')


class Versions(Folder):
    def test_the_package_digest_decides(self):
        s = lambda o='mcl:obs:local:L-1', p=None, c=None: {'observation_id': o, 'package_sha256': p, 'commit_sha': c}
        for a, b, said in ((s(p=A), s('mcl:obs:local:L-2', A), R.SAME), (s(p=A), s(p=B), R.DIFFERENT), (s(p=A, c='1'), s(p=B, c='1'), R.DIFFERENT),
                           (s(p=A), s(), R.UNKNOWN), (s(), s(), R.UNKNOWN), (s(c='1'), s(c='1'), R.SAME), (s(c='1'), s(c='2'), R.DIFFERENT),
                           (s(c='1'), s('mcl:obs:local:L-2', c='1'), R.UNKNOWN), ({}, {}, R.UNKNOWN)):
            with self.subTest(a=a, b=b):
                self.assertEqual((R.same_version(a, b), R.same_version(b, a)), (said, said))

    def test_two_contents_of_one_capability_are_two_versions(self):
        db = self.d / 'l.sqlite'; lib.create(db)
        p = self.d / 's' / 'pdf'; p.mkdir(parents=True)
        for body in ('one', 'two'):
            (p / 'SKILL.md').write_text(f'---\nname: pdf\ndescription: Read tables\n---\n{body}\n', encoding='utf-8')
            c = lib.open_for_write(db)
            try:
                si.apply(c, si.scan(p.parent, label='x'))
            finally:
                c.close()
        with Engine(str(db)) as e:
            a, b = (R.subject(e.get_observation(i['id'])['item']) for i in e.search('tables', limit=5)['items'])
        self.assertTrue(a['package_sha256'] and a['skill_md_sha256'] and a['commit_sha'] is None)
        self.assertEqual((R.same_version(a, b), R.same_version(a, json.loads(json.dumps(a)))), (R.DIFFERENT, R.SAME))

    def test_a_digest_that_somebody_else_declared_is_not_a_version(self):
        """An exchange brings the digests its author wrote: nobody computed them here. Taken for known, a review of one package
        counted for whatever claimed its digest (found by the community review of S02)."""
        def items(db):
            with Engine(str(db)) as e:
                return [e.get_observation(i['id'])['item'] for i in e.search(None, limit=50)['items']]

        def bring(db, report, **options):
            c = lib.open_for_write(db)
            try:
                si.apply(c, report, **options)
            finally:
                c.close()
        one, two = self.d / 'one.sqlite', self.d / 'two.sqlite'
        lib.create(one); lib.create(two)
        p = self.d / 's' / 'pdf'; p.mkdir(parents=True)
        (p / 'SKILL.md').write_text('---\nname: pdf\ndescription: Read tables\n---\nbody\n', encoding='utf-8')
        bring(one, si.scan(p.parent, label='x'))
        exchange.export(one, self.d / 'out')
        bring(two, exchange.scan_exchange(self.d / 'out'), batch_prefix='exchange', inspection=exchange.EXCHANGE_INSPECTION)
        (mine,), (declared,) = items(one), items(two)
        self.assertEqual(mine['hashes']['items'], declared['hashes']['items'])                 # the very same digests
        self.assertEqual((R.hash_origin(mine), R.hash_origin(declared)), (R.COMPUTED_HERE, R.DECLARED))
        self.assertEqual({k: v for k, v in R.subject(declared).items() if v is not None}, {'observation_id': declared['id']})
        self.assertEqual(R.same_version(R.subject(mine), R.subject(declared)), R.UNKNOWN)
        self.assertEqual(R.same_version(R.subject(declared), R.subject(declared)), R.UNKNOWN)
        bring(two, si.scan(p.parent, label='y'))                                               # the package itself is read here
        read = next(i for i in items(two) if i['id'] != declared['id'])
        self.assertEqual(R.same_version(R.subject(mine), R.subject(read)), R.SAME)

    def test_where_a_digest_comes_from_is_never_supposed(self):
        h = {'items': [{'method': R.PACKAGE, 'digest': A}, {'method': R.SKILL_MD, 'digest': B}]}
        for snapshot, inspection, said in (('local', ['frontmatter', 'package_hashes'], R.COMPUTED_HERE), ('local', ['exchange:x', 'package_not_rescanned'], R.DECLARED),
                                           ('local', ['package_hashes', 'package_not_rescanned'], R.DECLARED), ('local', [], R.DECLARED), ('local', None, R.DECLARED),
                                           ('gpt-II', ['package_hashes'], R.DECLARED)):
            with self.subTest(snapshot=snapshot, inspection=inspection):
                item = {'id': 'mcl:obs:x', 'snapshot': snapshot, 'hashes': h, 'untrusted': {'inspection': inspection}}
                self.assertEqual((R.hash_origin(item), R.subject(item)['package_sha256']), (said, A if said == R.COMPUTED_HERE else None))
        self.assertIsNone(R.hash_origin({'id': 'mcl:obs:x', 'snapshot': 'local'}))


if __name__ == '__main__':
    unittest.main(verbosity=1)
