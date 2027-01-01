"""The file of a contribution (mcl_community/package.py): one canonical form, and hostile files. Synthetic data only."""
import gzip, hashlib, io, json, os, struct, sys, tracemalloc, unittest, warnings, zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import mcl_records as R  # noqa: E402
from mcl_community import CommunityError, package as P  # noqa: E402


GOLDEN = 'b7b3ee4e3648c12e04d0157d69a0b05049a204617057c6a00f02cd1c603d693a'   # of the package of Case.setUp


def record(key='local:kit/pdf', pkg='a' * 64, **over):
    out = {'source_id': 'L-' + hashlib.sha256((key + '\0' + pkg).encode()).hexdigest()[:24], 'original_key': key, 'name': 'pdf',
           'summary': 'Extract tables', 'path': 'kit/pdf/SKILL.md', 'license': 'MIT', 'declared_ref': '1.0', 'signals': [],
           'skill_md_sha256': 'b' * 64, 'package_sha256': pkg, 'consulted_at': '2026-12-11T00:00:00Z'}
    return {**out, **over}


def item(*a, how=P.HERE, rules='mcl-static-v2', **over):
    return {'record': record(*a, **over), 'how': how, 'rules': rules}


def review(pkg='a' * 64, **over):
    return R.seal({'format': 'mcl-review/0.1', 'subject': {'observation_id': 'mcl:obs:local:L-1', 'package_sha256': pkg}, 'state': 'NOT_CHECKED',
                   'untrusted': {'name': 'pdf'}, **over})


def entries(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return [(i.filename, z.read(i)) for i in z.infolist()]


def forge(files, change=None, comment=b''):
    """A ZIP as MCL writes it, except for what `change(info, position)` does to each entry."""
    out = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(out, 'w') as z:
        warnings.simplefilter('ignore')                                       # duplicate names are the point
        for n, (name, data) in enumerate(files):
            i = zipfile.ZipInfo('x', (1980, 1, 1, 0, 0, 0)); i.filename = name
            i.create_system, i.external_attr = 3, 0o100644 << 16
            if change:
                change(i, n)
            z.writestr(i, data, compress_type=i.compress_type)
        z.comment = comment
    return out.getvalue()


def reseal(files, edit=lambda m: None, **changed):
    """The same package with other files and a manifest whose sizes, hashes and digest are right again: what an attacker does."""
    files = {**dict(files), **{k.replace('__', '/'): v for k, v in changed.items()}}
    m = json.loads(files[P.MANIFEST]); m.pop('digest')
    m['files'] = [{'path': p, 'bytes': len(d), 'sha256': hashlib.sha256(d).hexdigest()} for p, d in files.items() if p != P.MANIFEST]
    edit(m)
    files[P.MANIFEST] = R.dumps(R.seal(m))
    return list(files.items())


class Case(unittest.TestCase):
    def setUp(self):
        self.items = [item(), item('local:kit/csv', 'c' * 64, name='csv', path='kit/csv/SKILL.md', license='Apache-2.0')]
        self.data, self.manifest = P.build(self.items, [review()], 'Ana')
        self.files = entries(self.data)

    def refused(self, code, data):
        with self.assertRaises(CommunityError) as c:
            P.read(data)
        self.assertEqual(c.exception.code, code)
        return str(c.exception)


class Canonical(Case):
    def test_what_is_written_is_what_is_read(self):
        got = P.read(self.data)
        self.assertEqual((got['documents'], got['author'], got['manifest']), ([review()], 'Ana', self.manifest))
        self.assertEqual(sorted(i['record']['name'] for i in got['items']), ['csv', 'pdf'])
        self.assertEqual([n for n, _ in self.files], [P.README, P.MANIFEST, P.EXCHANGE, P.RECORDS, 'records/001.json'])
        self.assertEqual({k: self.manifest[k] for k in ('format', 'contract', 'review', 'authorship')},
                         {'format': 'mcl-contribution/0.1', 'contract': 'CANDIDATE', 'review': 'NOT_REVIEWED', 'authorship': 'NOT_PROVEN'})

    def test_the_bytes_depend_on_the_content_only(self):
        a, b = review(), review(note='second')
        first = P.build(self.items, [a, b])[0]
        self.assertEqual(first, P.build(self.items[::-1], [dict(reversed(b.items())), a])[0])
        with mock.patch('time.time', return_value=1.0), mock.patch.object(sys, 'platform', 'linux'), mock.patch.dict(os.environ, {'USERNAME': 'x'}):
            self.assertEqual(first, P.build(self.items, [a, b])[0])
        self.assertNotEqual(first, P.build(self.items, [a])[0])

    def test_the_form_of_0_1_does_not_change_by_accident(self):
        """If this fails, a package written by another copy of MCL is no longer accepted: that needs another version of the format."""
        self.assertEqual(hashlib.sha256(self.data).hexdigest(), GOLDEN)

    def test_the_author_appears_only_if_somebody_wrote_it(self):
        data, manifest = P.build(self.items)
        self.assertIsNone(manifest['author'])
        self.assertIn('Autor: no se indicó', dict(entries(data))[P.README].decode())
        self.assertIn('Autor: lo escribió quien preparó el paquete, sin comprobar', dict(self.files)[P.README].decode())
        self.assertEqual(self.manifest['author'], {'authenticated': False, 'untrusted': {'name': 'Ana'}})

    def test_the_stored_gzip_is_an_ordinary_gzip(self):
        for n in (0, 1, 65534, 65535, 65536, 200_000):
            raw = os.urandom(n)
            with self.subTest(n=n):
                self.assertEqual(gzip.decompress(P.stored_gzip(raw)), raw)

    def test_a_record_speaks_only_of_the_version_it_names(self):
        self.assertEqual(self.manifest['records'][0]['about'], [[n for n, i in enumerate(self.manifest['items'], 1) if i['package_sha256'] == 'a' * 64][0]])
        about = lambda document: P.build(self.items, [document])[1]['records'][0]['about']
        sha, other = {'package_sha256': 'a' * 64}, {'observation_id': 'mcl:obs:local:L-1', 'package_sha256': 'd' * 64}
        for name, document in {'another version': review('d' * 64), 'the hash is only in a note': review('d' * 64, note=sha), 'only a baseline': review('d' * 64, baseline_subject=sha),
                               'only in a list': review('d' * 64, subjects=[sha]), 'no subject': R.seal({'format': 'mcl-review/0.1', 'x': sha}), 'not an object': review(subject='a' * 64),
                               'other SKILL.md': review(subject={**sha, 'skill_md_sha256': 'e' * 64})}.items():
            with self.subTest(name):
                self.assertEqual(about(document), [])
        self.assertEqual(len(about(review(subject={**sha, 'skill_md_sha256': 'b' * 64}, baseline_subject=other))), 1)


class Altered(Case):
    def test_no_byte_can_change(self):
        data, _ = P.build([item()])
        P.read(data)
        for at in range(len(data)):
            changed = bytearray(data); changed[at] ^= 1
            with self.subTest(at=at), self.assertRaises(CommunityError):
                P.read(bytes(changed))
        for cut in (*range(0, len(data), 97), len(data) - 1):
            with self.subTest(cut=cut), self.assertRaises(CommunityError):
                P.read(data[:cut])

    def test_nothing_can_be_added_around(self):
        for name, data in (('before', b'x' + self.data), ('after', self.data + b'x'), ('comment', forge(self.files, comment=b'hello')),
                           ('twice', self.data + self.data)):
            with self.subTest(name), self.assertRaises(CommunityError):
                P.read(data)
        self.assertEqual(forge(self.files), self.data)                          # the control: the forger writes the same bytes

    def test_a_file_outside_the_manifest_or_missing(self):
        self.refused('UNEXPECTED_FILE', forge([*self.files, ('run.txt', b'x')]))
        self.refused('MISSING_FILE', forge([f for f in self.files if f[0] != P.README]))
        self.refused('NOT_A_PACKAGE', forge([f for f in self.files if f[0] != P.MANIFEST]))
        self.refused('NOT_CANONICAL', forge(reseal([*self.files, ('run.txt', b'x')])))      # named in the manifest, but no contribution has it
        self.refused('NOT_CANONICAL', forge(self.files[::-1]))

    def test_an_altered_file_or_manifest(self):
        files = dict(self.files)
        self.refused('ALTERED_FILE', forge({**files, P.README: b'APPROVED'}.items()))
        m = json.loads(files[P.MANIFEST])
        self.refused('ALTERED_MANIFEST', forge({**files, P.MANIFEST: R.dumps({**m, 'review': 'APPROVED'})}.items()))
        self.refused('ALTERED_MANIFEST', forge({**files, P.MANIFEST: b'{"a":1,"a":2}'}.items()))
        self.refused('UNSUPPORTED_FORMAT', forge({**files, P.MANIFEST: R.dumps(R.seal({'format': 'mcl-contribution/9'}))}.items()))

    def test_whoever_recomputes_every_hash_still_cannot_change_what_the_package_says(self):
        def put(**kw):
            return lambda m: m.update(kw)
        edits = {'review': put(review='APPROVED_BY_MCL'), 'authorship': put(authorship='VERIFIED'), 'statement': put(statement='Safe.'), 'extra': put(note='x'),
                 'license': lambda m: m['items'][0]['license'].update(verified=True), 'name': lambda m: m['items'][0]['untrusted'].update(name='other'),
                 'about': lambda m: m['records'][0].update(about=[1, 2]), 'how': lambda m: m['items'][0]['provenance'].update(how='VERIFIED'),
                 'how-type': lambda m: m['items'][0]['provenance'].update(how=[]), 'rules': lambda m: m['items'][0]['provenance'].update(rules='run this'),
                 'rules-missing': lambda m: m['items'][0]['provenance'].update(rules=None), 'rules-relayed': lambda m: m['items'][0]['provenance'].update(how=P.RELAYED), 'rules-type': lambda m: m['items'][0]['provenance'].update(rules=3), 'items': put(items=[]), 'items-type': put(items=7),
                 'author': lambda m: m['author'].update(authenticated=True), 'author-type': put(author=[]), 'author-name': put(author={'authenticated': False, 'untrusted': {'name': 3}}),
                 'author-hidden': put(author={'authenticated': False, 'untrusted': {'name': 'A\u202ena'}}), 'files': lambda m: m['files'].reverse()}
        self.assertEqual(forge(reseal(self.files)), self.data)                  # the control: with no edit, the package is accepted
        for name, edit in edits.items():
            with self.subTest(name):
                self.refused('NOT_CANONICAL', forge(reseal(self.files, edit)))
        readme = dict(self.files)[P.README].replace('Nadie revisó'.encode(), 'MCL revisó'.encode())
        self.refused('NOT_CANONICAL', forge(reseal(self.files, **{P.README: readme})))
        self.refused('ALTERED_MANIFEST', forge(reseal(self.files, put(files='x'))))


class Hostile(Case):
    def test_names_that_leave_the_folder(self):
        for name in ('/etc/x', '../x', 'a/../../x', 'C:/x', 'C:x', 'a\\x', '\\\\s\\x', 'a:b', 'a\nb', 'a\x00.txt', 'a\u202eb'):
            with self.subTest(ascii(name)):
                self.assertNotIn(name, self.refused('UNSAFE_NAME', forge([*self.files, (name, b'x')])))

    def test_the_same_name_twice(self):
        self.refused('DUPLICATE_FILE', forge([*self.files, (P.README, b'other')]))
        self.refused('DUPLICATE_FILE', forge([*self.files, (P.README.lower(), b'other')]))

    def test_links_folders_and_other_kinds(self):
        for mode in (0o120777, 0o040755, 0o100755, 0o020644, 0):
            with self.subTest(oct(mode)):
                self.refused('NOT_A_PLAIN_FILE', forge(self.files, lambda i, n: n or setattr(i, 'external_attr', mode << 16)))
        self.refused('NOT_A_PLAIN_FILE', forge(self.files, lambda i, n: setattr(i, 'create_system', 0)))

    def peak(self, data):
        tracemalloc.start()
        try:
            with self.assertRaises(CommunityError) as c:
                P.read(data)
            return c.exception.code, tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    def test_bombs_do_not_grow(self):
        big = b'\0' * (64 * 1024 * 1024)
        zipped = forge([*self.files, ('b.txt', big)], lambda i, n: setattr(i, 'compress_type', 8 if n == len(self.files) else 0))
        inner = gzip.compress(big, mtime=0)
        packed = forge(reseal(self.files, **{'exchange__records.jsonl.gz': inner}))
        lying = bytearray(self.data); at = lying.rindex(b'PK\x01\x02'); lying[at + 20:at + 28] = struct.pack('<II', 2**31, 2**31)
        many = forge([('f%05d' % n, b'') for n in range(20_000)])
        for name, data, code in (('zip', zipped, 'COMPRESSED_FILE'), ('gzip', packed, 'COMPRESSED_FILE'), ('declared', bytes(lying), 'NOT_CANONICAL'),
                                 ('entries', many, 'TOO_MANY_FILES'), ('size', b'x' * (P.MAX_PACKAGE + 1), 'TOO_LARGE')):
            with self.subTest(name):
                got, peak = self.peak(data)
                self.assertEqual(got, code); self.assertLess(peak, 3 * 1024 * 1024 + len(data) * 2)

    def test_many_entries_over_the_same_bytes(self):
        data = forge([('big', b'x' * 300_000)] + [('f%d' % n, b'') for n in range(40)])
        first = data.index(b'PK\x01\x02'); central = data[first:first + 46]
        out, at = bytearray(data[:first]), 0
        for n in range(40):                                                     # 40 names, one content
            out += central[:28] + struct.pack('<H', 3) + central[30:46] + b'f%02d' % n
        size = len(out) - first
        out += struct.pack('<4s4H2IH', b'PK\x05\x06', 0, 0, 40, 40, size, first, 0)
        code, peak = self.peak(bytes(out))
        self.assertIn(code, ('NOT_CANONICAL', 'NOT_A_PACKAGE')); self.assertLess(peak, 3 * 1024 * 1024)

    def exchange_with(self, lines):
        raw = b''.join(lines); gz = P.stored_gzip(raw)
        man = json.loads(dict(self.files)[P.EXCHANGE]); man.update(records=len(lines), records_sha256=hashlib.sha256(raw).hexdigest(), gz_sha256=hashlib.sha256(gz).hexdigest())
        changed = {P.RECORDS: gz, P.EXCHANGE: json.dumps(man, indent=1).encode() + b'\n'}
        return forge(reseal([(n, changed.get(n, d)) for n, d in self.files]))

    def test_capabilities_the_importer_would_refuse_or_change(self):
        good = P._line(record())
        cases = {'json': b'{"a"\n', 'fields': P._line({**record(), 'evil': 1}), 'path': P._line(record(path='../x/SKILL.md')), 'drive': P._line(record(path='C:/x/SKILL.md')),
                 'identity': P._line(record(source_id='L-' + '0' * 24)), 'signal': P._line(record(signals=['rm -rf /'])), 'invented signal': P._line(record(signals=['static:approved_by_mcl'])), 'hidden': P._line(record(name='a\u200bb')),
                 'control': P._line(record(summary='a\x9b31mb')), 'spaces': P._line(record(summary='a  b')), 'lines': P._line(record(name='a\nb')), 'empty': P._line(record(name='')),
                 'long': P._line(record(summary='x' * 2001)), 'number': P._line({**record(), 'package_sha256': 5}), 'hour': P._line(record(consulted_at='2026-12-11T10:20:30Z')),
                 'order': P._line(record(signals=['static:network_url', 'static:hidden_unicode'])), 'deep': b'[' * 40 + b']' * 40 + b'\n', 'huge': b'"' + b'x' * 70_000 + b'"\n'}
        for name, line in cases.items():
            with self.subTest(name):
                self.refused('BAD_EXCHANGE', self.exchange_with([line]))
        self.refused('BAD_EXCHANGE', self.exchange_with([good, good])); self.refused('BAD_EXCHANGE', self.exchange_with([]))
        self.refused('BAD_EXCHANGE', self.exchange_with([good, good[:-1]]))
        self.refused('NOT_CANONICAL', self.exchange_with([good]))               # valid, but the manifest speaks of others
        self.refused('NOT_CANONICAL', self.exchange_with([b' ' + good, P._line(self.items[1]['record'])]))

    def test_records_that_are_not_what_they_say(self):
        bad = {'altered': {**review(), 'state': 'PASSED'}, 'format': R.seal({'format': 'mcl-recommendation/0.1'}), 'hidden': review(note='a\u202eb'),
               'hidden key': review(**{'a\u200bb': 1}), 'no format': R.seal({'x': 1}), 'long': review(note='x' * 8001)}
        for name, document in bad.items():
            with self.subTest(name):
                files = [(n, R.dumps(document) if n == 'records/001.json' else d) for n, d in self.files]
                self.refused('BAD_RECORD', forge(reseal(files)))
        self.refused('BAD_RECORD', forge(reseal([*self.files, ('records/002.json', dict(self.files)['records/001.json'])])))
        self.refused('TOO_LARGE', forge(reseal([(n, R.dumps(review(note='x' * 300_000)) if n == 'records/001.json' else d) for n, d in self.files])))

    def test_a_refusal_does_not_repeat_the_package(self):
        canary = 'CANARY_7731'
        for files in ([*self.files, (canary, b'x')], reseal(self.files, lambda m: m.update({canary: canary})), [*self.files, ('../' + canary, b'')],
                      reseal([(n, R.dumps({**review(), canary: canary}) if n == 'records/001.json' else d) for n, d in self.files])):
            with self.assertRaises(CommunityError) as c:
                P.read(forge(files))
            self.assertNotIn(canary, c.exception.code + str(c.exception))

    def test_what_is_not_a_zip(self):
        for data in (b'', b'PK', b'PK\x05\x06' + b'\0' * 18, b'x' * 5000, b'PK\x05\x06' + b'\xff' * 18, self.data[:-22] + b'PK\x05\x06' + b'\xff' * 16 + b'\0\0'):
            with self.subTest(data=data[:8]), self.assertRaises(CommunityError):
                P.read(data)


if __name__ == '__main__':
    unittest.main(verbosity=1)
