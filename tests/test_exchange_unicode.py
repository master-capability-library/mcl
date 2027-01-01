"""F05-004-R1.1, block D (GPT-R1-04; related F-13/T-12): a JSON escape of a lone UTF-16 surrogate (\\ud800..\\udfff
without its pair) is refused per record with the fixed code INVALID_UNICODE, in any key or value, through the WHOLE
flow: strict_loads -> record checks -> plan (plan_sha256) -> --apply into SQLite. One invalid record never aborts the
batch; legitimate Unicode (multilingual text, supplementary characters, raw UTF-8 or as a PAIRED escape) is accepted
and stored unchanged.

Exchanges are written here, in temporary folders, with consistent hashes (integrity only). All data is invented.

Red on dde9531: a lone surrogate in original_key makes scan_exchange raise an untyped UnicodeEncodeError (the whole
preview fails), and one in name or summary is accepted into the plan and makes --apply fail (the batch is lost).
"""
import contextlib, gzip, hashlib, io, json, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_library import exchange as ex, library as L  # noqa: E402
from mcl_library import __main__ as cli  # noqa: E402

LONE_HIGH, LONE_LOW = '\ud800', '\udfff'
MULTI = 'Café ñandú — 日本語のスキル · العربية · Ελληνικά 😀 𝔘𝔫𝔦𝔠𝔬𝔡𝔢'


def rec(key, pkg='a' * 64, **over):
    sid = 'L-' + hashlib.sha256((key + '\0' + pkg).encode('utf-8', 'surrogatepass')).hexdigest()[:24]
    r = {'source_id': sid, 'original_key': key, 'name': key.rsplit('/', 1)[-1], 'summary': 'does it',
         'path': 'x/a/SKILL.md', 'license': 'MIT', 'declared_ref': '1.0', 'signals': [], 'skill_md_sha256': 'b' * 64,
         'package_sha256': pkg, 'consulted_at': '2026-12-11T00:00:00Z'}
    r.update(over)
    return r


def line(r, ascii_escapes=True):
    """ascii_escapes=True writes every non-ASCII character as \\uXXXX escapes (a supplementary one as a PAIR);
    False writes raw UTF-8. A lone surrogate can only be written as an escape."""
    return (json.dumps(r, ensure_ascii=ascii_escapes) + '\n').encode('utf-8')


def write_exchange(d, lines):
    d = Path(d); d.mkdir()
    raw = b''.join(lines)
    with gzip.open(d / 'records.jsonl.gz', 'wb') as g:
        g.write(raw)
    man = {'schema': ex.SCHEMA, 'created_at': '2026-12-11T00:00:00Z', 'snapshot': 'local', 'records': len(lines),
           'records_sha256': hashlib.sha256(raw).hexdigest(), 'gz_sha256': ex._sha_file(d / 'records.jsonl.gz'),
           'fields': list(ex.FIELDS), 'rights': 'synthetic'}
    (d / 'manifest.json').write_text(json.dumps(man), encoding='utf-8')
    return d


class StrictLoads(unittest.TestCase):
    def test_lone_surrogates_in_values_and_keys_are_refused(self):
        for doc in ('"\\ud800"', '"x\\udfffy"', '{"a": "\\udc00"}', '{"\\ud800": 1}', '[["ok", "\\ude00"]]',
                    '{"a": {"b": ["\\ud83d"]}}', '"\\ude00\\ud83d"'):
            with self.subTest(doc=doc):
                with self.assertRaises(ex.StrictJSONError) as cm:
                    ex.strict_loads(doc.encode())
                self.assertEqual(cm.exception.code, 'INVALID_UNICODE')

    def test_paired_escapes_and_raw_utf8_are_accepted(self):
        self.assertEqual(ex.strict_loads(b'"\\ud83d\\ude00"'), '\U0001F600')
        self.assertEqual(ex.strict_loads(json.dumps({MULTI: MULTI}).encode()), {MULTI: MULTI})
        self.assertEqual(ex.strict_loads(json.dumps([MULTI], ensure_ascii=False).encode('utf-8')), [MULTI])


class WholeFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.lib = self.tmp / 'lib.sqlite'
        L.create(self.lib)

    def flow(self, lines):
        d = write_exchange(self.tmp / f'x{len(list(self.tmp.iterdir()))}', lines)
        with contextlib.redirect_stdout(io.StringIO()):
            preview = cli.run(['import-exchange', str(d), '--library', str(self.lib)])
            applied = cli.run(['import-exchange', str(d), '--library', str(self.lib), '--apply',
                               '--plan-sha', preview['plan_sha256']])
        return preview, applied

    def stored(self):
        c = sqlite3.connect(self.lib)
        try:
            return {r[0]: (r[1], r[2]) for r in c.execute('SELECT original_key, name, summary FROM observations')}
        finally:
            c.close()

    def test_invalid_records_are_rejected_one_by_one_and_the_batch_is_applied(self):
        bad = [rec('local:x/bad-name', name='n' + LONE_HIGH),
               rec('local:x/bad-summary', summary='s' + LONE_LOW),
               rec('local:x/bad-key-' + LONE_HIGH),
               rec('local:x/bad-license', license='MIT' + LONE_LOW),
               rec('local:x/bad-path', path='x/' + LONE_HIGH + '/SKILL.md'),
               rec('local:x/bad-signal', signals=['static:x' + LONE_LOW])]
        good = [rec('local:x/before'), rec('local:x/after')]
        lines = [line(good[0])] + [line(r) for r in bad]
        lines.append(line(rec('local:x/bad-object-key'))[:-2] + b', "\\ud800": 1}\n')  # a KEY with a lone surrogate
        lines.append(line(good[1]))
        preview, applied = self.flow(lines)
        reasons = [r['reason'] for r in preview['rejected']]
        self.assertEqual(reasons, ['INVALID_UNICODE'] * 7, reasons)
        self.assertEqual(preview['counts']['accepted'], 2)
        self.assertEqual(applied['inserted'], 2)
        self.assertEqual(set(self.stored()), {'local:x/before', 'local:x/after'})

    def test_multilingual_and_supplementary_text_round_trips_into_sqlite(self):
        key = 'local:x/ñandú-日本'
        recs = [rec(key, name=MULTI, summary='Résumé ' + MULTI),
                rec('local:x/raw', name='raw ' + MULTI, summary='𝔘 raw UTF-8')]
        preview, applied = self.flow([line(recs[0], ascii_escapes=True), line(recs[1], ascii_escapes=False)])
        self.assertEqual(preview['rejected'], [])
        self.assertEqual(applied['inserted'], 2)
        got = self.stored()
        self.assertEqual(got[key], (MULTI, 'Résumé ' + MULTI))
        self.assertEqual(got['local:x/raw'], ('raw ' + MULTI, '𝔘 raw UTF-8'))
        self.assertTrue(L.doctor(self.lib)['ok'])

    def test_a_manifest_with_a_lone_surrogate_is_refused_with_its_code(self):
        d = write_exchange(self.tmp / 'm', [line(rec('local:x/a'))])
        man = json.loads((d / 'manifest.json').read_text(encoding='utf-8'))
        man['rights'] = 'r' + LONE_HIGH
        (d / 'manifest.json').write_text(json.dumps(man), encoding='ascii')
        with self.assertRaisesRegex(ex.ExchangeError, 'INVALID_UNICODE'):
            ex.scan_exchange(d)


if __name__ == '__main__':
    unittest.main(verbosity=1)
