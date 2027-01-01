"""mcl_desktop/bridge/areas/home: each number of the home page against the whole list of records, counted apart (FINAL 12, H3 candidate).

The libraries are made here with the functions of MCL: the usual one, an empty one, one with a single record and one with five collections.
What an import cannot make (a record without a folder, a survey that stopped before the end) is made by changing what the catalogue answers.
"""
import copy, json, re, sys, tempfile, unittest
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_desktop.bridge import session as module, wire  # noqa: E402
from mcl_desktop.bridge.fixtures import library as fixture  # noqa: E402
from mcl_desktop.bridge.session import Session  # noqa: E402
from mcl_library import library as lib  # noqa: E402
from mcl_services import CatalogService, ProjectService  # noqa: E402

Skill = fixture.Skill
FEW = [Skill(f'f{k}', 'norte', f'cap-{k}', f'cap-{k}', 'Algo.', '1.0.0') for k in range(4)]


def of(*rounds):
    """A builder of a library with these rounds of imports, each one a list of Skill."""
    def build(session):
        root = session.folder / 'library'
        root.mkdir()
        lib.create(root / 'library.sqlite')
        for k, skills in enumerate(filter(None, rounds)):
            fixture._bring(root / 'library.sqlite', fixture._write(root / f'round{k}', skills))
        return root / 'library.sqlite'
    return build


@contextmanager
def opened(*rounds):
    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(fixture, 'build', of(*rounds) if rounds else fixture.build), Session(tmp) as s:
        yield s


def everything(s):
    """The whole list, read apart from the session: (record, its full card) for each one."""
    with CatalogService(s.library) as c:
        out, cursor = [], None
        while True:
            page = c.search(None, limit=7, cursor=cursor)
            out += [(i, c.get_observation(i['id'])['item']) for i in page['items']]
            cursor = page['page']['next_cursor']
            if not page['page']['has_more']:
                return out


class TheNumbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = cls.enterClassContext(opened())
        cls.d, cls.all = cls.s.answer('home.summary', {}), everything(cls.s)

    def test_against_what_was_written_in_the_packages(self):
        """The most independent count: the packages as they were written, before any import."""
        skills = fixture.FIRST + fixture.SECOND + fixture.KINDS
        place = lambda x: (x.collection, x.folder if isinstance(x, Skill) else x.path)
        d = self.d
        self.assertEqual((d['records'], d['places']), (38, 37))
        self.assertEqual((d['records'], d['counted']), (len(skills), {'records': len(skills), 'complete': True}))
        self.assertEqual(d['places'], len({place(x) for x in skills}))
        self.assertEqual((d['with_version'], d['with_license'], d['with_summary']), tuple(sum(bool(getattr(x, k)) for x in skills) for k in ('version', 'license', 'description')))
        self.assertEqual({c['untrusted']['name']: c['records'] for c in d['collections']}, Counter(x.collection for x in skills))
        self.assertEqual((d['checked'], d['without_collection']), (0, 0))
        self.assertEqual({x['untrusted']['license']: x['records'] for x in d['licenses'] if x['kind'] == 'DECLARED'}, Counter(x.license for x in skills if x.license))
        self.assertEqual(d['several']['places'], sum(n > 1 for n in Counter(map(place, skills)).values()))
        self.assertEqual([(i['records'], i['untrusted']['collection']) for i in d['imports']['items']], [(2, 'taller-sur'), (3, 'taller-norte'), (3, 'archivo-comun'), (9, 'taller-sur'), (8, 'taller-norte'), (12, 'archivo-comun'), (1, 'taller-norte')])

    def test_against_the_whole_list_of_records(self):
        d, items = self.d, [i for i, _ in self.all]
        self.assertEqual(len({i['id'] for i in items}), d['records'])
        self.assertEqual(d['suspect'], sum(bool(i['untrusted']['injection_signals']) for i in items))
        self.assertGreater(d['suspect'], 0)
        self.assertEqual(d['checked'], sum(i['audit_status'] != 'NOT_CHECKED' for i in items))
        slot = {c['untrusted']['name']: c['slot'] for c in d['collections']}
        table = Counter()
        for _, full in self.all:
            known = full['classification']['license']['status'] == 'DECLARED'
            table[full['untrusted']['license'] if known else None, slot[full['untrusted']['path'].split('/')[0]]] += 1
        self.assertEqual({(x['untrusted'].get('license'), k): n for x in d['licenses'] for k, n in enumerate(x['by_slot']) if n}, dict(table))
        for x in d['licenses']:
            self.assertEqual(x['records'], sum(x['by_slot']))
        self.assertEqual(sum(x['records'] for x in d['licenses']), d['records'])
        self.assertEqual(d['imports']['records'], d['records'])

    def test_what_is_pending_is_exactly_that(self):
        want = {}
        for i, full in self.all:
            lacks = [k for k, no in (('version', not i['version']['declared_ref']), ('license', full['classification']['license']['status'] != 'DECLARED'), ('summary', not i['untrusted']['summary'])) if no]
            if lacks or i['untrusted']['injection_signals']:
                want[i['id']] = (lacks, bool(i['untrusted']['injection_signals']))
        self.assertEqual({p['id']: (p['lacks'], p['suspect']) for p in self.d['pending']['items']}, want)
        self.assertEqual((self.d['pending']['total'], len(want)), (8, 8))

    def test_the_place_with_two_versions_is_the_one_of_the_service(self):
        [one] = self.d['several']['items']
        got = self.s.library_service.versions(one['last'][0]['id'])['versions']
        self.assertEqual((one['versions'], one['last'], one['changed']), (len(got), [{k: v[k] for k in ('id', 'declared_ref')} for v in got], got[-1]['changed']))
        self.assertEqual([v['declared_ref'] for v in one['last']], ['1.0.0', '1.1.0'])

    def test_it_is_a_question_of_the_contract_and_fits_in_a_line(self):
        self.assertEqual(wire.ARGS['home.summary'], {})
        self.assertTrue(json.loads(wire.answer(1, self.d))['ok'])
        self.assertEqual(self.s.answer('home.summary', {}), self.d)

    def test_no_day_is_invented(self):
        with mock.patch.object(self.s.library_service, 'batches', return_value={'local_batches': [{'batch': 'other-name', 'rows': 2}]}):
            got = self.s.answer('home.summary', {})['imports']
        self.assertEqual((got['total'], got['items'][0]['at'], got['items'][0]['slot'], 'collection' in got['items'][0]['untrusted']), (1, None, None, False))


class OtherLibraries(unittest.TestCase):
    def test_an_empty_one(self):
        with opened([]) as s:
            d = s.answer('home.summary', {})
        for k in ('records', 'places', 'checked', 'with_version', 'with_license', 'with_summary', 'suspect', 'without_collection'):
            self.assertEqual(d[k], 0, k)
        self.assertEqual((d['counted'], d['collections'], d['licenses'], d['pending'], d['several'], d['imports']),
                         ({'records': 0, 'complete': True}, [], [], {'total': 0, 'items': []}, {'places': 0, 'items': []}, {'total': 0, 'records': 0, 'items': []}))
        self.assertEqual(d['projects'], {'count': 0, 'store_exists': False, 'recent': []})

    def test_a_single_record_that_says_nothing_of_itself(self):
        with opened([Skill('a', 'una', 'sola', 'sola', '', '', '')]) as s:
            d = s.answer('home.summary', {})
        self.assertEqual((d['records'], d['places'], d['with_version'], d['with_license'], d['with_summary']), (1, 1, 0, 0, 0))
        self.assertEqual([(x['kind'], x['by_slot']) for x in d['licenses']], [('NOT_DECLARED', [1, 0, 0, 0])])
        self.assertEqual(d['pending']['items'][0]['lacks'], ['version', 'license', 'summary'])

    def test_more_than_three_collections_and_more_than_four_licenses(self):
        skills = [Skill(f's{k}', f'col-{k % 5}', f'cap-{k}', f'cap-{k}', 'Algo.', '1.0.0', f'Licencia-{k % 7}') for k in range(23)]
        with opened(skills) as s:
            d = s.answer('home.summary', {})
        self.assertEqual([(c['slot'], c['records']) for c in d['collections']], [(0, 5), (1, 5), (2, 5), (None, 4), (None, 4)])
        self.assertEqual([x['kind'] for x in d['licenses']], ['DECLARED'] * 4 + ['OTHERS'])
        self.assertEqual((d['licenses'][-1]['texts'], sum(x['records'] for x in d['licenses'])), (3, 23))
        self.assertEqual([sum(x['by_slot'][k] for x in d['licenses']) for k in range(4)], [5, 5, 5, 8])

    def test_three_versions_of_one_place(self):
        rounds = [[Skill('a', 'una', 'x', 'x', 'Algo.', v, 'MIT', v)] for v in ('1.0.0', '1.1.0', '2.0.0')]
        with opened(*rounds) as s:
            d = s.answer('home.summary', {})
        self.assertEqual((d['records'], d['places'], d['several']['places']), (3, 1, 1))
        self.assertEqual((d['several']['items'][0]['versions'], [v['declared_ref'] for v in d['several']['items'][0]['last']]), (3, ['1.1.0', '2.0.0']))

    def test_records_without_a_folder(self):
        with opened(FEW) as s:
            real, before = s.catalog, s.answer('home.summary', {})

            class Changed:
                def __getattr__(self, name):
                    return getattr(real, name)

                def search(self, *a, **kw):
                    page = copy.deepcopy(real.search(*a, **kw))
                    for i in page['items'][:2]:
                        i['untrusted']['path'] = ''
                    return page
            s._catalog, s._survey = Changed(), None
            s._areas.clear()
            d = s.answer('home.summary', {})
            s._catalog = real
        self.assertEqual((d['without_collection'], sum(c['records'] for c in d['collections'])), (2, before['records'] - 2))
        self.assertEqual(sum(x['by_slot'][3] for x in d['licenses']), 2)
        self.assertEqual(d['places'], before['places'])             # each one is its own place: they are not taken for one capability in two versions

    def test_a_count_that_stopped_before_the_end_says_so(self):
        with mock.patch.multiple(module, SURVEY_MAX=2, PAGE=1), opened(FEW) as s:
            d = s.answer('home.summary', {})
        self.assertEqual((d['records'], d['counted'], d['places']), (4, {'records': 2, 'complete': False}, None))
        self.assertEqual((sum(c['records'] for c in d['collections']), sum(x['records'] for x in d['licenses'])), (2, 2))
        self.assertEqual([d[k] for k in ('checked', 'with_version', 'with_license', 'with_summary', 'suspect')], [0, 2, 2, 2, 0])

    def test_what_others_wrote_is_only_below_untrusted(self):
        bad = f'<b>x</b> {fixture.ORDER}'
        with opened([Skill('a', 'norte', 'x', f'ayudante-amable {fixture.CLOSE}', bad, '1.0.0', f'MIT {fixture.CLOSE}')]) as s:
            ProjectService(s.projects).create_project('Informe </script>', 'user')
            d = s.answer('home.summary', {})
        found = []

        def outside(x):
            if isinstance(x, dict):
                found.extend(str(v) for k, v in x.items() if k == 'untrusted')
                return {k: outside(v) for k, v in x.items() if k != 'untrusted'}
            return [outside(v) for v in x] if isinstance(x, list) else x
        rest = json.dumps(outside(d), ensure_ascii=False)
        for word in (*fixture.HOSTILE[:3], 'norte', 'MIT', 'Informe'):
            self.assertNotIn(word, rest)
        self.assertIn('onerror=', ' '.join(found))
        self.assertEqual(d['suspect'], 1)


class TheProjects(unittest.TestCase):
    def test_the_last_thing_done_is_the_last_one_of_the_history(self):
        with opened(FEW) as s:
            days = iter(range(1, 20))
            service = ProjectService(s.projects, s.catalog, now=lambda: datetime(2026, 12, next(days), tzinfo=timezone.utc))
            ids = [service.create_project(f'Proyecto {k}', 'user')['project']['id'] for k in range(4)]
            service.add_candidate(ids[1], s.survey()['items'][0]['id'], 'user')
            got, seen = s.answer('home.summary', {})['projects'], {i: service.get_project(i)['project'] for i in ids}
            self.assertEqual((got['count'], got['store_exists'], len(got['recent'])), (4, True, 3))
            self.assertEqual([p['id'] for p in got['recent']], [ids[1], ids[3], ids[2]])
            for p in got['recent']:
                self.assertEqual((p['updated_at'], p['candidates'], p['action'], p['untrusted']['name']),
                                 (seen[p['id']]['updated_at'], seen[p['id']]['candidate_count'], service.history(p['id'])['entries'][-1]['action'], seen[p['id']]['name']))
            self.assertEqual((got['recent'][0]['action'], got['recent'][0]['candidates']), ('candidate_added', 1))

    def test_reading_makes_no_file_and_a_broken_one_is_not_zero_projects(self):
        with opened(FEW) as s:
            s.answer('home.summary', {})
            self.assertFalse(s.projects.exists())
            s.projects.write_bytes(b'this is not a database' * 90)
            d = s.answer('home.summary', {})
            self.assertEqual(d['projects'], {'count': None, 'store_exists': None, 'recent': []})
            self.assertEqual(d['records'], len(FEW))


WEB = ROOT / 'mcl_desktop' / 'web'


class ThePage(unittest.TestCase):
    """The home page, read as text. What it draws is looked at by mcl_desktop/dev/walks/home.mjs."""
    VIEWS = {n: (WEB / 'src' / 'views' / n).read_text(encoding='utf-8') for n in ('home.ts', 'home-ring.ts', 'home-campus.ts')}

    def test_it_asks_for_sums_and_never_for_the_list_of_records(self):
        asked = sorted(op for text in self.VIEWS.values() for op in re.findall(r"\bask<.*>\('([\w.]+)'", text))
        self.assertEqual(asked, ['evidence.reviewed', 'home.summary'])

    def test_its_campus_is_not_the_room(self):
        found = {m for text in self.VIEWS.values() for m in re.findall(r"from '([^']+)'", text) if 'room' in m or 'vendor' in m or 'shelf' in m}
        self.assertEqual(found, {'../room/art-sky.js', '../room/layout.js'})
        for name in ('art-sky.ts', 'layout.ts'):                 # and these two bring nothing else with them
            self.assertEqual(re.findall(r"^import (?!type )", (WEB / 'src' / 'room' / name).read_text(encoding='utf-8'), re.M), [], name)

    def test_its_style_does_not_reach_another_page(self):
        css = re.sub(r'/\*.*?\*/', '', (WEB / 'css' / 'home.css').read_text(encoding='utf-8'), flags=re.S)
        found = {part.strip() for rule in re.findall(r'([^{}]+)\{[^{}]*\}', re.sub(r'@media[^{]*\{', '', css)) for part in re.split(r',(?![^(]*\))', rule) if not re.match(r'\s*\.home\b', part)}
        self.assertEqual(found, {':root', '[data-theme="light"]', '.shelf'})                       # .shelf is the list of the campus (shelf.ts), and has to stay

    def test_the_glass_keeps_the_contrast_with_the_worst_that_can_be_behind(self):
        from tests.test_desktop_frontend import STYLE, contrast, tokens
        css = (WEB / 'css' / 'home.css').read_text(encoding='utf-8')
        clear = int(re.search(r'\.home \.figures::before \{[^}]*var\(--glass\) (\d+)%', css).group(1)) / 100
        self.assertEqual(len(re.findall(r'color-mix\([^)]*--glass', css)), 1)                      # no other pane lets anything through
        self.assertRegex(css, r'\.home \.bay \{ background: var\(--glass\);')
        self.assertEqual(re.findall(r'([^{}/]+)\{[^{}]*backdrop-filter: blur', css), ['\n.home .figures::before '])           # one, and only as big as its pane
        for text in re.findall(r'\.home \.figures (?!li)[^{]*\{([^}]*)\}', css):                   # and over it there is no other colour
            self.assertLessEqual(set(re.findall(r'(?<![-\w])color: var\(--(\w+)\)', text)), {'ink', 'title'})
        dark, gleam = tokens(STYLE, ':root {'), [int(x, 16) / 255 for x in re.findall(r'--gleam: #ffffff([0-9a-f]{2})', css)]
        for theme, t, shine in (('dark', dark, gleam[0]), ('light', {**dark, **tokens(STYLE, '[data-theme="light"] {')}, gleam[1])):
            for behind in (0, 255):
                for over in (0, shine):                          # out of the reflection and inside of it
                    ground = '#' + ''.join('%02x' % round((int(t['glass'][i:i + 2], 16) * clear + behind * (1 - clear)) * (1 - over) + 255 * over) for i in (1, 3, 5))
                    for ink in ('ink', 'title'):
                        with self.subTest(theme=theme, ink=ink, behind=behind, shine=over > 0):
                            self.assertGreaterEqual(round(contrast(t[ink], ground), 2), 4.5)


if __name__ == '__main__':
    unittest.main()
