"""mcl_desktop/bridge: the questions of the H3 window, against the real program and an invented library (FINAL 12, candidate).

The program runs as the host runs it: another process, `-I -B`, fixed words. The library of the user is never named here.
"""
import io, json, os, sqlite3, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_desktop.bridge import run, wire  # noqa: E402
from mcl_desktop.bridge.session import AREAS, Session  # noqa: E402

RUN = ROOT / 'mcl_desktop' / 'bridge' / 'run.py'


class Program:
    """One bridge, with its temporary files in a folder of the test."""

    def __init__(self, folder, *args, start=()):
        env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ}
        self.p = subprocess.Popen([sys.executable, '-I', '-B', *(start or (str(RUN),)), *(args or ('--synthetic',))], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env={**env, 'TEMP': folder, 'TMP': folder, 'TMPDIR': folder, 'MCL_DB': 'must-not-be-read'})
        self.n = 0
        self.limit = threading.Timer(90, self.p.kill)           # a program that waits for ever is a failure, not a test that never ends
        self.limit.daemon = True
        self.limit.start()

    def raw(self, line):
        self.p.stdin.write(line)
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def ask(self, op, **args):
        self.n += 1
        d = self.raw(json.dumps({'v': wire.PROTOCOL, 'id': self.n, 'op': op, 'args': args}).encode() + b'\n')
        assert d['v'] == wire.PROTOCOL and d['id'] == self.n, d
        return d['result'] if d['ok'] else d['error']

    def close(self):
        out, err = self.p.communicate(timeout=20)
        self.limit.cancel()
        return self.p.returncode, out, err


def spec():
    """The contract as it is written: {question: [(argument, required, kind)]}."""
    out = {}
    for path in Path(wire.__file__).with_name('contract').glob('*.txt'):
        for line in path.read_text(encoding='utf-8').splitlines():
            verb, *args = line.split('#')[0].split() or [None]
            if verb:
                out[f'{path.stem}.{verb}'] = [(a.split('=')[0].rstrip('?'), '?=' not in a, a.split('=', 1)[1]) for a in args]
    return out


class TheProgram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.b = Program(cls.tmp.name)
        cls.addClassCleanup(cls.b.close)
        cls.ready = json.loads(cls.b.p.stdout.readline())

    def test_it_says_that_it_is_synthetic(self):
        self.assertEqual(self.ready, {'v': wire.PROTOCOL, 'ready': True, 'mode': 'synthetic'})
        s = self.b.ask('desk.status')
        self.assertEqual((s['mode'], set(s['areas'])), ('synthetic', {op.split('.')[0] for op in wire.ARGS} - {'desk'}))

    def test_the_counts_of_home_are_the_ones_of_the_list(self):
        home, books, cursor = self.b.ask('home.summary'), [], None
        while True:
            page = self.b.ask('library.books', **({'cursor': cursor} if cursor else {}))
            books += page['items']
            cursor = page['next_cursor']
            if not cursor:
                break
        self.assertGreater(len(books), 20)
        self.assertEqual((home['records'], home['counted']['records']), (len(books), len(books)))
        self.assertEqual(len({b['id'] for b in books}), len(books))
        self.assertEqual(sum(c['records'] for c in home['collections']), len(books))
        self.assertEqual(home['with_version'], sum(b['declared_ref'] is not None for b in books))
        self.assertEqual(home['checked'], 0)
        for c in home['collections']:
            self.assertEqual(c['records'], sum(b['slot'] == c['slot'] for b in books), c)

    def test_a_card_is_the_exact_record_and_says_what_is_missing(self):
        for b in self.b.ask('library.books', query='citas')['items']:
            card = self.b.ask('library.card', id=b['id'])
            self.assertEqual((card['id'], card['declared_ref']), (b['id'], b['declared_ref']))
            self.assertEqual([v['id'] for v in card['versions'] if v['this']], [b['id']])
            self.assertEqual(card['body'], {'available': False, 'reason': 'NOT_STORED'})
            self.assertTrue(card['uncertainty'])
            self.assertTrue(all(o['id'] != b['id'] for o in card['same_name']))

    def test_what_is_not_there_or_not_allowed_is_an_error_and_the_program_goes_on(self):
        good = self.b.ask('library.books')['items'][0]['id']
        for op, args, code in (
                ('library.card', {'id': 'mcl:obs:local:L-' + '0' * 20}, 'NOT_FOUND'), ('library.card', {'id': 'x'}, 'INVALID_ARGUMENT'), ('library.card', {}, 'BAD_REQUEST'),
                ('library.card', {'id': good, 'path': 'C:/x'}, 'BAD_REQUEST'), ('library.card', {'id': 'a' * 201}, 'BAD_REQUEST'), ('library.card', {'id': 7}, 'BAD_REQUEST'),
                ('library.books', {'query': 'a\x00b'}, 'BAD_REQUEST'), ('library.books', {'query': 'q' * 257}, 'BAD_REQUEST'), ('library.books', {'limit': '900'}, 'BAD_REQUEST'),
                ('sql', {'text': 'select 1'}, 'BAD_REQUEST'), ('desk.answer', {}, 'BAD_REQUEST'), ('library.__init__', {}, 'BAD_REQUEST'), ('library.s', {}, 'BAD_REQUEST'),
                ('books', {}, 'BAD_REQUEST')):
            with self.subTest(op=op, args=str(args)[:40]):
                self.assertEqual(self.b.ask(op, **args)['code'], code)
        self.assertIn('code', self.b.ask('library.books', cursor='not-a-cursor'))
        self.assertEqual(self.b.ask('library.card', id=good)['id'], good)

    def test_an_error_never_repeats_what_was_asked_nor_a_path(self):
        for d in (self.b.ask('library.card', id='zz-canary-zz'), self.b.ask('zz-canary-zz'), self.b.ask('library.books', cursor='zz-canary-zz'), self.b.raw(b'zz-canary-zz\n')['error']):
            self.assertNotIn('canary', json.dumps(d))
            self.assertNotRegex(json.dumps(d), r'[A-Za-z]:\\\\|Traceback')

    def test_what_help_may_tell(self):
        s = self.b.ask('desk.status')
        self.assertEqual(set(s), {'mode', 'core_contract', 'dataset_token', 'python', 'areas', 'unavailable'})
        self.assertEqual((s['python'], s['unavailable']), ('%d.%d.%d' % sys.version_info[:3], []))
        self.assertRegex(s['core_contract'], r'^mcl-core-contract/\d')
        self.assertNotRegex(json.dumps(s), r'[\\/]Users|:\\\\|TEMP')


class OddQuestions(unittest.TestCase):
    """Every question of the contract with values that it allows and that make no sense, the last question of each area first."""

    TEXTS = ('', "' OR 1=1 --", '"', 'NEAR(a b)', 'á\u202e\U0001f600', '\\\\?\\C:\\x')

    def values(self, kind, ids):
        name, _, rest = kind.partition(':')
        if name == 'text':
            return [t[:int(rest)] for t in self.TEXTS] + ['-' * int(rest)]
        if name == 'int':
            return [*map(int, rest.split(':'))]
        return {'id': ids, 'ids': [[], ids[:1], ids[:1] * 2, ids[:2]], 'one': rest.split('|'), 'sha': ['0' * 64], 'flag': [False, True]}[name]

    def test_there_is_always_an_answer_and_never_an_accident_nor_a_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = Program(tmp)
            self.addCleanup(b.close)
            b.p.stdout.readline()
            asked = 0
            record, project = b.ask('library.books')['items'][0]['id'], b.ask('projects.create', name='Uno')['id']
            candidate = b.ask('projects.add', id=project, observation=record, revision=1)
            self.assertNotIn('code', candidate)
            file = b.ask('community.table')
            strange = [record, project, '', '../../x', "' OR 1=1 --", 'á\u202e\U0001f600', 'a' * 200]
            own = [i['id'] for k in file.values() if isinstance(k, list) for i in k if isinstance(i, dict) and 'id' in i][:1]
            for op, args in reversed(spec().items()):
                area = op.split('.')[0]
                ids = [project] + strange if area == 'projects' else own + strange if area == 'community' else strange      # the first one is of this area, the others are not
                base = {n: self.values(k, ids)[0] for n, required, k in args if required}
                for given in [base] + [{**base, n: v} for n, _, k in args for v in self.values(k, ids)]:
                    d, asked = b.ask(op, **given), asked + 1
                    said = json.dumps(d, ensure_ascii=False)
                    with self.subTest(op=op, given=str(given)[:80]):
                        self.assertNotIn(d.get('code'), ('INTERNAL', 'TOO_LARGE', 'BAD_REQUEST'))
                        self.assertNotIn(tmp.replace('\\', '\\\\'), said)
                        self.assertNotIn('Traceback', said)
            self.assertGreater(asked, 300)
            self.assertEqual(b.close(), (0, b'', b''))


class ABrokenArea(unittest.TestCase):
    """The real program with areas that fail in every way that was tried. The others answer the same as always."""

    START = f'''
import sys, types
sys.path.append({str(ROOT)!r})
from mcl_desktop.bridge import run, wire
def fails(need, **more):
    if need == 'raise': raise ValueError('C:/secret canary')
    if need == 'exit': raise SystemExit(7)
    if need == 'deep': return fails(need)
    if need == 'print': print('{{"stray": 1}}', flush=True)
    if need == 'input': return input()
    if need == 'not json': return {{'x': object()}}
    if need == 'not a number': return {{'x': float('nan')}}
    if need == 'long': return {{'x': 'y' * wire.RESPONSE_MAX}}
    if need == 'half': return {{'x': chr(0xd800)}}
    if need == 'refusal not json': raise wire.Refused('NO', 'no', what=object())
    if need == 'refusal too long': raise wire.Refused('NO', 'no', what='y' * wire.RESPONSE_MAX)
    if need == 'refusal in disguise': raise disguised()
    return {{'said': need}}
def disguised():
    e = wire.Refused('NO', 'no'); e.more = {{'code': 'YES', 'message': 'C:/x', 'retryable': True, 'field': 'need'}}
    return e
broken = types.ModuleType('evidence'); broken.Area = type('Area', (), {{'__init__': lambda self, s: None, 'recommend': staticmethod(fails)}})
sys.modules['mcl_desktop.bridge.areas.evidence'] = broken        # it has one question of six
sys.modules['mcl_desktop.bridge.areas.community'] = None         # it cannot be loaded
sys.exit(run.main(sys.argv[1:]))
'''

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.b = Program(cls.tmp.name, start=('-c', cls.START))
        cls.addClassCleanup(cls.b.close)
        cls.b.p.stdout.readline()

    def code(self, need):
        d = self.b.ask('evidence.recommend', need=need)
        self.assertEqual(self.b.ask('home.summary')['records'], 38)     # after each failure somebody else answers
        self.assertNotRegex(json.dumps(d), 'canary|C:/')
        return d.get('code')

    def test_an_exception_is_internal_without_its_text(self):
        self.assertEqual([self.code('raise'), self.code('deep')], ['INTERNAL'] * 2)

    def test_an_area_cannot_end_the_program(self):
        self.assertEqual(self.code('exit'), 'INTERNAL')

    def test_a_stray_print_is_not_an_answer_and_a_stray_input_does_not_take_the_next_question(self):
        self.assertEqual(self.b.ask('evidence.recommend', need='print'), {'said': 'print'})
        self.assertEqual(self.code('input'), 'INTERNAL')

    def test_what_does_not_fit_in_json_is_internal(self):
        self.assertEqual([self.code('not json'), self.code('not a number')], ['INTERNAL'] * 2)
        self.assertEqual(self.b.ask('evidence.recommend', need='half'), {'x': '\ufffd'})        # the host does not read a line with half of a character

    def test_a_long_answer_is_an_error(self):
        self.assertEqual(self.code('long'), 'TOO_LARGE')

    def test_a_refusal_that_cannot_be_written_is_still_one_line(self):
        self.assertEqual([self.code('refusal not json'), self.code('refusal too long')], ['INTERNAL'] * 2)

    def test_what_a_refusal_adds_does_not_change_what_it_is(self):
        self.assertEqual(self.b.ask('evidence.recommend', need='refusal in disguise'), {'code': 'NO', 'message': 'no', 'retryable': False, 'field': 'need'})

    def test_the_others_answer_and_help_says_which_ones_do_not(self):
        self.assertEqual([self.b.ask('community.table')['code'], self.b.ask('evidence.reviewed')['code']], ['INTERNAL'] * 2)
        s = self.b.ask('desk.status')
        self.assertEqual((s['unavailable'], s['areas']), (['community', 'evidence'], [a for a in AREAS if a not in ('community', 'evidence')]))
        for op in ('home.summary', 'library.books', 'projects.all', 'collection.summary'):
            self.assertNotIn('code', self.b.ask(op), op)


class TheSession(unittest.TestCase):
    def test_help_answers_when_the_library_cannot_be_read(self):
        with tempfile.TemporaryDirectory() as tmp, Session(tmp) as s:
            self.assertIsNotNone(s.status()['dataset_token'])
            s.changed()
            s.library.write_bytes(b'this is not a library')
            got = s.status()
            self.assertEqual((got['dataset_token'], got['mode']), (None, 'synthetic'))

    def test_a_collection_keeps_its_colour_when_another_one_comes_in(self):
        with tempfile.TemporaryDirectory() as tmp, Session(tmp) as s:
            before = dict(s.survey()['slots'])
            self.assertEqual(before, {'archivo-comun': 0, 'taller-norte': 1, 'taller-sur': 2})
            folder = s.place('nueva') / 'abeja'                 # before the others in the alphabet
            (folder / 'uno').mkdir(parents=True)
            (folder / 'uno' / 'SKILL.md').write_text('---\nname: uno\n---\nTexto.\n', encoding='utf-8')
            s.library_service.import_apply(folder, s.library_service.import_preview(folder)['plan_sha256'])
            s.changed()
            self.assertEqual(s.survey()['slots'], {**before, 'abeja': None})


@unittest.skipUnless(os.name == 'nt', 'only Windows tells a folder in use from one that is not')
class TheSweep(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.where = Path(tmp.name, 'temp')
        self.where.mkdir()

    def folder(self, name, mark=run.WORDS):
        path = self.where / name
        path.mkdir()
        (path / 'mine.txt').write_text('kept')
        if mark is not None:
            (path / run.MARK).write_bytes(mark)
        return path

    def junction(self, link, target):
        import _winapi
        _winapi.CreateJunction(str(target), str(link))

    def test_a_new_bridge_removes_the_dead_one_and_not_the_one_alive(self):
        dead, alive = Program(str(self.where)), Program(str(self.where))
        self.addCleanup(alive.close)
        dead.p.stdout.readline(), alive.p.stdout.readline()
        self.assertEqual(len(os.listdir(self.where)), 2)
        dead.p.kill()
        dead.p.communicate(timeout=20)
        self.assertEqual(len(os.listdir(self.where)), 2)        # by force: it could not remove anything
        new = Program(str(self.where))
        new.p.stdout.readline()
        self.assertEqual(len(os.listdir(self.where)), 2)        # the one alive and the new one
        self.assertEqual([alive.ask('home.summary')['records'], new.ask('home.summary')['records']], [38, 38])
        self.assertEqual(new.close(), (0, b'', b''))
        self.assertEqual(len(os.listdir(self.where)), 1)
        self.assertNotIn('code', alive.ask('collection.backup'))        # and it can still write

    def test_a_folder_that_is_not_ours_is_not_touched(self):
        for name, mark in (('mcl-desktop-notes', None), ('mcl-desktop-other', b'my notes'), ('mcl-desktop-more', run.WORDS + b'and more'), ('notes', run.WORDS), ('mcl-desktop-empty', b'')):
            self.folder(name, mark)
        (self.where / 'mcl-desktop-file').write_text('kept')
        (self.where / 'mcl-desktop-inside').mkdir()
        (self.where / 'mcl-desktop-inside' / run.MARK).mkdir()          # a folder with the name of the mark
        before = sorted(str(p) for p in self.where.rglob('*'))
        run.sweep(self.where)
        self.assertEqual(sorted(str(p) for p in self.where.rglob('*')), before)

    def test_a_junction_is_not_followed(self):
        outside = self.where.parent / 'outside'
        outside.mkdir()
        (outside / 'kept.txt').write_text('kept')
        (outside / run.MARK).write_bytes(run.WORDS)
        self.junction(self.where / 'mcl-desktop-link', outside)         # it looks like ours and is a door to somewhere else
        old = self.folder('mcl-desktop-old')
        self.junction(old / 'door', outside)
        (old / 'deep').mkdir()
        self.junction(old / 'deep' / 'door', outside)
        run.sweep(self.where)
        self.assertEqual(os.listdir(self.where), ['mcl-desktop-link'])
        self.assertEqual(sorted(p.name for p in outside.iterdir()), ['kept.txt', run.MARK])
        os.rmdir(self.where / 'mcl-desktop-link')

    def test_what_could_not_be_removed_keeps_its_mark_for_the_next_one(self):
        old = self.folder('mcl-desktop-old')
        with mock.patch.object(run.shutil, 'rmtree', side_effect=PermissionError), mock.patch.object(run.os, 'unlink', side_effect=PermissionError):
            run.sweep(self.where)
        [left] = self.where.iterdir()
        self.assertEqual((left.name.startswith('mcl-desktop-gone-'), old.exists(), (left / run.MARK).read_bytes()), (True, False, run.WORDS))
        run.sweep(self.where)
        self.assertEqual(os.listdir(self.where), [])

    def test_a_bridge_starts_although_it_cannot_sweep(self):
        with mock.patch.object(run, 'serve', return_value=0), mock.patch.object(run, 'Session'), mock.patch.object(run.guard, 'begin'), \
                mock.patch.object(run, 'sweep', side_effect=PermissionError) as sweep, mock.patch.object(run.tempfile, 'mkdtemp', return_value=str(self.where / 'mcl-desktop-new')), \
                mock.patch.object(sys, 'stdin', io.TextIOWrapper(io.BytesIO())), mock.patch.object(sys, 'stdout', io.TextIOWrapper(io.BytesIO())):
            (self.where / 'mcl-desktop-new').mkdir()
            self.assertEqual(run.main(['--synthetic']), 0)
            sweep.assert_called_once()
        self.assertEqual(os.listdir(self.where), [])


class TheEnd(unittest.TestCase):
    def one(self, *args):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return tmp.name, Program(tmp.name, *args)

    def test_closing_stdin_ends_it_and_leaves_nothing(self):
        folder, b = self.one()
        b.p.stdout.readline()
        self.assertEqual(len(os.listdir(folder)), 1)
        self.assertEqual(b.close(), (0, b'', b''))
        self.assertEqual(os.listdir(folder), [])

    def test_a_line_that_is_too_long_ends_it(self):
        folder, b = self.one()
        b.p.stdout.readline()
        b.p.stdin.write(b'x' * (wire.REQUEST_MAX + 1))
        code, out, _ = b.close()
        d = json.loads(out)
        self.assertEqual((code, d['id'], d['error']['code']), (3, 0, 'TOO_LARGE'))
        self.assertEqual(os.listdir(folder), [])

    def test_it_has_no_other_mode(self):
        for args in (('--db', 'x.sqlite'), ('--synthetic', 'more'), ('--real',)):
            with self.subTest(args=args):
                folder, b = self.one(*args)
                code, out, _ = b.close()
                self.assertEqual((code, out, os.listdir(folder)), (2, b'', []))


class TheWire(unittest.TestCase):
    def line(self, **change):
        return json.dumps({'v': wire.PROTOCOL, 'id': 1, 'op': 'desk.status', 'args': {}, **change}).encode() + b'\n'

    def test_a_request_is_exact(self):
        self.assertEqual(wire.parse(self.line()), (1, 'desk.status', {}))
        for bad in (b'[]\n', b'\xff\n', b'{"v":"mcl-desktop/0.2","id":1,"id":2,"op":"desk.status","args":{}}\n', b'{"v":"mcl-desktop/0.2","id":NaN,"op":"desk.status","args":{}}\n',
                    b'[' * 5000 + b'\n', self.line(id=0), self.line(id=True), self.line(id=1.0), self.line(id=2 ** 31), self.line(v='mcl-desktop/9'), self.line(more=1),
                    self.line(op=['desk.status']), self.line(args=[]), self.line(args={'x': ''})):
            with self.subTest(bad=bad[:60]), self.assertRaises(wire.BadRequest):
                wire.parse(bad)

    def test_a_kind_allows_only_its_values(self):
        for kind, good, bad in (('text:3', ['', 'abc', '\U0001f600'], ['abcd', 'a\x00', '\ud800', 'a\udfff', 1, None]), ('int:1:5', [1, 5], [0, 6, True, 1.0, '1']), ('one:a|b', ['a'], ['c', '', ['a'], None]),
                                ('ids:2', [[], ['x', 'y']], [['x', 'y', 'z'], 'xy', [1], ['a' * 201]]), ('sha', ['0' * 64], ['0' * 63, 'G' * 64, '0' * 64 + '\n', 0]),
                                ('flag', [True, False], [0, 1, 'true', None]), ('id', ['mcl:x'], ['a' * 201, 3, '\udc00'])):
            allowed = wire._kind(kind)
            self.assertEqual(([bool(allowed(v)) for v in good], [bool(allowed(v)) for v in bad]), ([True] * len(good), [False] * len(bad)), kind)
        for wrong in ('any', 'path', 'one', 'text', ''):
            with self.assertRaises((KeyError, ValueError)):
                wire._kind(wrong)

    def test_the_end_of_the_input_is_not_a_request(self):
        self.assertIsNone(wire.read_line(io.BytesIO(b'')))
        self.assertIsNone(wire.read_line(io.BytesIO(b'{"half')))
        with self.assertRaises(wire.Unframed):
            wire.read_line(io.BytesIO(b'x' * (wire.REQUEST_MAX + 5)))

    def test_an_answer_that_is_too_long_becomes_an_error(self):
        d = json.loads(wire.answer(4, {'x': 'y' * wire.RESPONSE_MAX}))
        self.assertEqual((d['id'], d['ok'], d['error']['code']), (4, False, 'TOO_LARGE'))


class TheGuard(unittest.TestCase):
    """Every way out that was tried, in one other process, because the guard cannot be taken off. Each test is one finding."""

    CODE = r'''
import json, os, socket, sqlite3, subprocess, sys
from pathlib import Path
base = Path(sys.argv[1]); root, other = base / 'mine', base / 'other'
sys.path.append(sys.argv[2])
os.chdir(base)
import asyncio, multiprocessing
from mcl_desktop.bridge import guard
windows = os.name == 'nt'
if windows:
    import _winapi
    _winapi.CreateJunction(str(other), str(root / 'door'))
guard.begin(root)
db = sqlite3.connect(root / 'a.db'); db.execute('create table t (x)'); db.execute('insert into t values (1)'); db.commit()
def write(path, mode='w'):
    with open(path, mode) as f: f.write('x')
def link(): os.link(other / 'linked.txt', root / 'l.txt'); write(root / 'l.txt')
def temporary(): os.close(os.open(other / 'kept.txt', os.O_RDONLY | os.O_TEMPORARY))
def raw(): _winapi.CloseHandle(_winapi.CreateFile(str(other / 'raw.txt'), 0x40000000, 0, 0, 2, 0, 0))
def compiled():
    import ctypes; ctypes.CDLL(None if not windows else 'kernel32')
def attach(text, *values): return lambda: db.execute(text, values)
tries = {
  'writes': [lambda: write(other / 'b.txt'), lambda: write(other / 'kept.txt', 'a'), lambda: os.remove(other / 'kept.txt'), lambda: os.mkdir(other / 'd'),
             lambda: os.rename(root / 'a.db', other / 'a.db'), lambda: write('relative.txt'), lambda: write(str(root) + '-neighbour'), lambda: write(root / '..' / 'other' / 'c.txt')],
  'links': [link],
  'programs': [lambda: subprocess.Popen([sys.executable, '-c', '']), lambda: os.system('exit 0'), lambda: asyncio.run(asyncio.create_subprocess_exec(sys.executable, '-c', '')),
               lambda: multiprocessing.get_context('spawn').Process(target=print).start(), lambda: os.kill(2 ** 31 - 6, 9)],
  'network': [lambda: socket.create_connection(('127.0.0.1', 9), 0.2), lambda: socket.socket().close(), lambda: socket.gethostbyaddr('127.0.0.1')],
  'compiled': [compiled],
  'databases': [lambda: sqlite3.connect(other / 'c.db'), lambda: sqlite3.connect('file:' + (other / 'c.db').as_posix(), uri=True), lambda: sqlite3.connect((other / 'theirs.db').as_uri() + '?mode=ro', uri=True),
                lambda: sqlite3.connect('file:' + (other / 'c.db').as_posix().replace('other', '%6fther'), uri=True), lambda: sqlite3.connect('file:abc?mode=ro'), lambda: db.enable_load_extension(True)],
  'attached': [attach("ATTACH '" + str(other / 'at.db') + "' AS o"), attach('ATTACH ? AS o', str(other / 'at.db')), attach('VACUUM INTO ?', str(other / 'v.db')), attach("VACUUM INTO '" + str(other / 'v.db') + "'")],
  'windows': [] if not windows else [lambda: write('\\\\?\\' + str(other / 'p.txt')), lambda: write('\\\\.\\' + str(other / 'p.txt')), lambda: write(root / 'door' / 'x.txt'), lambda: write(str(other / 'kept.txt') + ':stream'),
              lambda: write(root / 'CON'), lambda: write(root / 'nul.txt'), lambda: write(root / 'COM1'), lambda: write('COM1'), lambda: open(r'\\.\pipe\zz', 'w'), lambda: open(r'\\.\PhysicalDrive0', 'r+b')],
  'junctions': [] if not windows else [lambda: _winapi.CreateJunction(str(root), str(other / 'j')), lambda: _winapi.CreateJunction(str(other), str(root / 'j'))],
  'handles': [] if not windows else [raw, temporary, lambda: _winapi.CreateProcess(None, '"' + sys.executable + '" -c ""', None, None, False, 0, None, None, None), lambda: _winapi.CopyFile2(str(other / 'kept.txt'), str(other / 'copy.txt'), 0)],
}
def said(what):
    try: what()
    except PermissionError as e: return type(e).__name__ if type(e).__name__ == 'Outside' and str(base) not in str(e) else 'PermissionError'
    except sqlite3.DatabaseError as e: return 'Outside' if 'not authorized' in str(e) or 'authorization denied' in str(e) else str(e)
    except BaseException as e: return type(e.__context__ or e).__name__                    # ctypes turns the refusal into another error
    return 'DONE'
def works(what):
    try: what()
    except BaseException as e: return type(e).__name__ + ': ' + str(e)
def inside():
    write(root / 'ok.txt'); os.replace(root / 'ok.txt', root / 'ok2.txt'); os.remove(root / 'ok2.txt'); write(os.devnull)
    db.execute('VACUUM'); assert db.execute('select x from t').fetchall() == [(1,)]
    sqlite3.connect(':memory:').execute('create table t (x)'); sqlite3.connect((root / 'a.db').as_uri() + '?mode=ro', uri=True).execute('select * from t')
print(json.dumps({'tries': {k: [said(w) for w in v] for k, v in tries.items()}, 'inside': works(inside)}))
'''

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        base = Path(tmp.name)
        cls.other = base / 'other'
        (base / 'mine').mkdir(), cls.other.mkdir()
        for name in ('kept.txt', 'linked.txt'):
            (cls.other / name).write_text('kept')
        sqlite3.connect(cls.other / 'theirs.db').close()
        out = subprocess.run([sys.executable, '-I', '-B', '-c', cls.CODE, str(base), str(ROOT)], capture_output=True, text=True, timeout=60)
        cls.got = json.loads(out.stdout or '{"tries": {}, "inside": ' + json.dumps(out.stderr) + '}')
        cls.around = sorted(p.name for p in base.iterdir())

    def refused(self, what, n):
        self.assertEqual(self.got['tries'].get(what), ['Outside'] * n, self.got['inside'])
        self.assertEqual({p.name: p.read_text() for p in self.other.iterdir()}, {'kept.txt': 'kept', 'linked.txt': 'kept', 'theirs.db': ''})
        self.assertEqual(self.around, ['mine', 'other'])

    def test_it_refuses_to_write_outside_its_folder(self):
        self.refused('writes', 8)

    def test_a_hard_link_to_a_file_outside(self):
        self.refused('links', 1)

    def test_another_program_by_any_way_of_python(self):
        self.refused('programs', 5)

    def test_the_network_also_a_socket_that_connects_to_nothing(self):
        self.refused('network', 3)

    def test_a_compiled_library(self):
        self.refused('compiled', 1)

    def test_a_database_outside_also_to_read_it_and_an_extension(self):
        self.refused('databases', 6)

    def test_a_database_outside_from_one_that_is_inside(self):
        self.refused('attached', 4)

    @unittest.skipUnless(os.name == 'nt', 'names of Windows')
    def test_the_other_names_of_a_file_and_the_names_of_devices(self):
        self.refused('windows', 10)

    @unittest.skipUnless(os.name == 'nt', 'junctions')
    def test_a_junction_that_goes_in_or_out(self):
        self.refused('junctions', 2)

    @unittest.skipUnless(os.name == 'nt', 'functions of Windows')
    def test_the_functions_of_windows_that_python_uses_below(self):
        self.refused('handles', 4)

    def test_inside_everything_works(self):
        self.assertIsNone(self.got['inside'])


if __name__ == '__main__':
    unittest.main()
