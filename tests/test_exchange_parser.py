"""F05-004-R1, block F (finding F-13, T-12): the exchange reader parses JSON strictly.

Each hostile line is rejected with a fixed reason code and the scan recovers on the next line; nesting is limited before
parsing and counted outside strings; duplicate keys (any level), NaN and Infinity are refused; lines are read with a
byte limit before anything is parsed; rejected text is never echoed; the manifest is parsed with the same rules.
Exchanges are written here, in temporary folders, with consistent hashes (integrity), which proves nothing about
authenticity.
"""
import gzip, hashlib, json, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_library import exchange as ex  # noqa: E402

MARK = 'HOSTILE-MARKER-7f3a'


def rec(key='local:x/a', pkg='a' * 64, **over):
    r = {'source_id': 'L-' + hashlib.sha256((key + '\0' + pkg).encode()).hexdigest()[:24], 'original_key': key,
         'name': key.rsplit('/', 1)[-1], 'summary': 'does it', 'path': 'x/a/SKILL.md', 'license': 'MIT',
         'declared_ref': '1.0', 'signals': [], 'skill_md_sha256': 'b' * 64, 'package_sha256': pkg,
         'consulted_at': '2026-12-11T00:00:00Z'}
    r.update(over)
    return r


def line(r):
    return (json.dumps(r) + '\n').encode()


def write_exchange(d, lines, manifest_text=None, **man_over):
    d = Path(d); d.mkdir()
    raw = b''.join(x if isinstance(x, bytes) else line(x) for x in lines)
    with gzip.open(d / 'records.jsonl.gz', 'wb') as g:
        g.write(raw)
    man = {'schema': ex.SCHEMA, 'created_at': '2026-12-11T00:00:00Z', 'snapshot': 'local', 'records': len(lines),
           'records_sha256': hashlib.sha256(raw).hexdigest(), 'gz_sha256': ex._sha_file(d / 'records.jsonl.gz'),
           'fields': list(ex.FIELDS), 'rights': 'x'}
    man.update(man_over)
    text = manifest_text(man) if manifest_text else json.dumps(man)
    (d / 'manifest.json').write_text(text, encoding='utf-8')
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.n = 0

    def scan(self, lines, **kw):
        self.n += 1
        return ex.scan_exchange(write_exchange(self.tmp / f'x{self.n}', lines, **kw))

    def reasons(self, rep):
        return [r['reason'] for r in rep['rejected']]


class Records(Base):
    def test_a_records_file_that_is_not_whole_gzip_is_refused(self):
        """Its hash agrees with the manifest: whoever writes one writes the other."""
        good = gzip.compress(line(rec()))
        broken = bytearray(good); broken[12] ^= 0xff
        for i, data in enumerate((b'not gzip', good[:-6], good + b'junk', bytes(broken))):
            d = write_exchange(self.tmp / f'g{i}', [rec()])
            (d / 'records.jsonl.gz').write_bytes(data)
            man = json.loads((d / 'manifest.json').read_text(encoding='utf-8'))
            (d / 'manifest.json').write_text(json.dumps({**man, 'gz_sha256': hashlib.sha256(data).hexdigest()}), encoding='utf-8')
            with self.subTest(i=i), self.assertRaises(ex.ExchangeError):
                ex.scan_exchange(d)

    def test_a_value_of_another_kind_in_any_field_rejects_the_record_and_the_scan_goes_on(self):
        """S02: a number where a digest goes ended the preview with an exception (community review)."""
        for field in ex.FIELDS:
            for value in (None, True, 0, 7, 1.5, [], ['a'], {}, {'a': 1}):
                if field == 'signals' and value == []:
                    continue
                with self.subTest(field=field, value=value):
                    rep = self.scan([rec(key='local:x/bad', **{field: value}), rec()])
                    self.assertEqual((len(rep['accepted']), len(rep['rejected'])), (1, 1))
                    self.assertRegex(rep['rejected'][0]['reason'], '^(BAD_[A-Z_:a-z0-9]+|SOURCE_ID_MISMATCH)$')

    def test_deep_nesting_is_rejected_and_the_scan_goes_on(self):
        rep = self.scan([rec(), b'[' * 20000 + b']' * 20000 + b'\n', b'{"a":' * 5000 + b'1' + b'}' * 5000 + b'\n',
                         rec(key='local:x/b')])
        self.assertEqual(self.reasons(rep), ['JSON_TOO_DEEP', 'JSON_TOO_DEEP'])
        self.assertEqual([a['name'] for a in rep['accepted']], ['a', 'b'])

    def test_brackets_inside_strings_quotes_and_escapes_do_not_count(self):
        """Controls: a depth check that ignored strings or escapes would reject these valid records."""
        rep = self.scan([rec(key='local:x/a', summary='[' * 30000),
                         rec(key='local:x/b', summary='"' + '{' * 30000),          # an escaped quote, then braces
                         rec(key='local:x/c', summary='ends with a backslash \\', name='[[[[' * 5000),
                         rec(key='local:x/d', summary='\\"[' * 6000)])
        self.assertEqual(self.reasons(rep), [])
        self.assertEqual(len(rep['accepted']), 4)

    def test_duplicate_keys_are_rejected_at_any_level(self):
        top = line(rec())[:-2] + b', "name": "' + MARK.encode() + b'"}\n'
        nested = line(rec(key='local:x/b'))[:-2] + b', "extra": {"k": 1, "k": 2}}\n'
        in_list = json.dumps(rec(key='local:x/c')).replace('"signals": []', '"signals": [{"s": 1, "s": 2}]').encode() + b'\n'
        rep = self.scan([top, nested, in_list, rec(key='local:x/d')])
        self.assertEqual(self.reasons(rep), ['DUPLICATE_KEY'] * 3)
        self.assertEqual([a['name'] for a in rep['accepted']], ['d'])
        self.assertNotIn(MARK, json.dumps(rep))

    def test_nan_infinity_and_overflowing_numbers_are_refused(self):
        base = json.dumps(rec())
        lines = [base.replace('"name": "a"', f'"name": {v}').encode() + b'\n' for v in ('NaN', 'Infinity', '-Infinity', '1e999')]
        rep = self.scan(lines + [rec(key='local:x/ok')])
        self.assertEqual(self.reasons(rep), ['NON_FINITE_NUMBER'] * 4)
        self.assertEqual([a['name'] for a in rep['accepted']], ['ok'])

    def test_rejected_text_is_never_echoed_and_counts_are_reported(self):
        lines = [b'{"' + MARK.encode() + b'": [' + b'[' * 40 + b'\n', MARK.encode() + b' not json\n',
                 b'\xff\xfe' + MARK.encode() + b'\n', line(rec())[:-2] + b', "name": "' + MARK.encode() + b'"}\n',
                 rec(key='local:x/b'), rec(key='local:x/c')]
        rep = self.scan(lines)
        self.assertNotIn(MARK, json.dumps(rep))
        self.assertEqual(rep['counts'], {'accepted': 2, 'rejected': 4, 'skipped': 0})
        self.assertEqual([r['locator'] for r in rep['rejected']], ['record 1', 'record 2', 'record 3', 'record 4'])
        self.assertEqual(rep['rejected_by_reason'], {'DUPLICATE_KEY': 1, 'JSON_TOO_DEEP': 1, 'NOT_JSON': 2})

    def test_line_limit_applies_before_anything_is_parsed(self):
        huge = rec(key='local:x/huge', summary='x' * (10 * 1024 * 1024))
        seen = {'read_max': 0, 'parsed_max': 0}
        real_open, real_loads = gzip.open, json.loads

        class Spy:
            def __init__(self, g):
                self.g = g

            def readline(self, size=-1):
                if size < 0 or size > ex.MAX_LINE + 1:
                    raise AssertionError('unbounded readline')
                out = self.g.readline(size)
                seen['read_max'] = max(seen['read_max'], len(out))
                return out

            def __enter__(self):
                return self

            def __exit__(self, *e):
                self.g.close()
                return False

        def loads(s, *a, **kw):
            seen['parsed_max'] = max(seen['parsed_max'], len(s))
            return real_loads(s, *a, **kw)
        d = write_exchange(self.tmp / 'big', [rec(), huge, rec(key='local:x/after')])
        with mock.patch.object(ex.gzip, 'open', side_effect=lambda *a, **kw: Spy(real_open(*a, **kw))), \
                mock.patch.object(ex.json, 'loads', side_effect=loads):
            rep = ex.scan_exchange(d)
        self.assertEqual(self.reasons(rep), ['LINE_TOO_LONG_OR_UNTERMINATED'])
        self.assertEqual([a['name'] for a in rep['accepted']], ['a', 'after'])
        self.assertLessEqual(seen['read_max'], ex.MAX_LINE + 1)
        self.assertLessEqual(seen['parsed_max'], ex.MAX_LINE)

    def test_integrity_is_not_authenticity(self):
        rep = self.scan([rec()])
        self.assertTrue(rep['authenticity'].startswith('NOT_VERIFIED'))


class Manifest(Base):
    def refused(self, **kw):
        with self.assertRaises(ex.ExchangeError):
            self.scan([rec()], **kw)

    def test_duplicate_key_in_the_manifest(self):
        self.refused(manifest_text=lambda m: '{"records": 99, ' + json.dumps(m)[1:])

    def test_non_finite_values_in_the_manifest(self):
        self.refused(manifest_text=lambda m: json.dumps(m).replace('"rights": "x"', '"rights": NaN'))
        self.refused(manifest_text=lambda m: json.dumps(m).replace('"rights": "x"', '"rights": 1e999'))

    def test_deep_nesting_in_the_manifest(self):
        self.refused(manifest_text=lambda m: json.dumps(m).replace('"rights": "x"', '"rights": ' + '[' * 20000 + ']' * 20000))

    def test_boolean_is_not_a_record_count(self):
        self.refused(records=True)


class StrictLoads(unittest.TestCase):
    """Unit checks of the new strict_loads (imported lazily: it does not exist before F05-004-R1)."""

    def test_depth_limit_is_exact(self):
        f = ex.strict_loads
        self.assertEqual(f('[' * ex.MAX_DEPTH + ']' * ex.MAX_DEPTH), json.loads('[' * ex.MAX_DEPTH + ']' * ex.MAX_DEPTH))
        with self.assertRaises(ex.StrictJSONError) as cm:
            f('[' * (ex.MAX_DEPTH + 1) + ']' * (ex.MAX_DEPTH + 1))
        self.assertEqual(cm.exception.code, 'JSON_TOO_DEEP')

    def test_codes_and_normal_documents(self):
        f = ex.strict_loads
        self.assertEqual(f(b'{"a": [1, 2.5, "x", null, true]}'), {'a': [1, 2.5, 'x', None, True]})
        for doc, code in ((b'\xff', 'NOT_JSON'), (b'{', 'NOT_JSON'), (b'{"a": {"b": 1, "b": 1}}', 'DUPLICATE_KEY'),
                          (b'[NaN]', 'NON_FINITE_NUMBER'), (b'[-1e400]', 'NON_FINITE_NUMBER')):
            with self.subTest(doc=doc[:12]), self.assertRaises(ex.StrictJSONError) as cm:
                f(doc)
            self.assertEqual((cm.exception.code, str(cm.exception)), (code, code))  # the code only, never the input


if __name__ == '__main__':
    unittest.main(verbosity=1)
