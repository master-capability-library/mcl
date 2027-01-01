"""mcl_desktop/bridge/areas/collection: import, take out, keep a copy, restore and diagnose, with the real services over an invented library
(FINAL 12, H3 candidate).

TheWithdrawn is the reason of what the window does not offer. MCL has no copy of the projects nor of their memory, and an old copy of those
files put back by hand gives back what was withdrawn, without a word (ADR-AUTH-001, section 11, open risk d). The test that shows it passes
while the defect is there: the day it fails, the sentence of the window has to be written again.
"""
import json, re, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_desktop.bridge import wire  # noqa: E402
from mcl_desktop.bridge.areas import collection as area  # noqa: E402
from mcl_desktop.bridge.session import Session  # noqa: E402
from mcl_experience.store import Store  # noqa: E402
from mcl_library import diagnosis, exchange, manifests, skills_import  # noqa: E402
from mcl_services import ProjectService, ServiceError, store_migration  # noqa: E402

VIEW = (ROOT / 'mcl_desktop' / 'web' / 'src' / 'views' / 'collection.ts').read_text(encoding='utf-8')


class Case(unittest.TestCase):
    def setUp(self):
        self.s = self.enterContext(Session(self.enterContext(tempfile.TemporaryDirectory())))

    def ask(self, verb, **args):
        """As the window asks: the contract accepts the arguments and the answer fits in one line, with no place of this computer."""
        op = 'collection.' + verb
        wire.parse(json.dumps({'v': wire.PROTOCOL, 'id': 1, 'op': op, 'args': args}).encode())
        d = self.s.answer(op, args)
        line = json.loads(wire.answer(1, d))
        assert line['ok'], line
        assert self.s.folder.name not in json.dumps(d) and str(ROOT)[3:12] not in json.dumps(d), d
        return d

    def refused(self, verb, **args):
        with self.assertRaises((wire.Refused, ServiceError)) as e:
            self.ask(verb, **args)
        return e.exception.code

    def bring(self, folder='clean'):
        return self.ask('apply', folder=folder, plan=self.ask('preview', folder=folder)['plan'], confirmed=True)

    def files(self):
        """Everything in the folder of the session. To read a library makes SQLite put two files next to it: an index, and a journal without changes."""
        got = {str(p.relative_to(self.s.folder)): p.read_bytes() if p.is_file() else None for p in self.s.folder.rglob('*')}
        return {k: v for k, v in got.items() if not k.endswith('-shm') and not (k.endswith('-wal') and not v)}

    def records(self):
        return self.ask('summary')['records']


class BringingIn(Case):
    def test_a_preview_says_what_comes_in_what_does_not_and_why_and_writes_nothing(self):
        self.s.world('collection')
        before = self.files()
        clean, mixed, again = (self.ask('preview', folder=f) for f in ('clean', 'mixed', 'again'))
        self.assertEqual(self.files(), before)
        self.assertEqual(clean['counts'], {'new': 4, 'new_version': 0, 'here': 0, 'rejected': 0, 'skipped': 0})
        self.assertEqual(again['counts'], {'new': 0, 'new_version': 0, 'here': 12, 'rejected': 0, 'skipped': 0})
        self.assertEqual(sorted(r['reason'] for r in mixed['rejected']), ['FRONTMATTER_UNTERMINATED', 'NOT_UTF8', 'SKILL_MD_TOO_LARGE'])
        self.assertEqual([r['reason'] for r in mixed['skipped']], ['ARCHIVE_NOT_EXTRACTED'])
        [hostile] = [a for a in mixed['accepted'] if a['signals']]
        self.assertIn('static:shell_pipe_to_interpreter', hostile['signals'])
        self.assertEqual(len({clean['plan'], mixed['plan'], again['plan']}), 3)

    def test_what_somebody_else_wrote_is_only_below_untrusted(self):
        def outside(d):
            if isinstance(d, dict):
                return [t for k, v in d.items() if k != 'untrusted' for t in outside(v)]
            return [t for v in d for t in outside(v)] if isinstance(d, list) else [d] if isinstance(d, str) else []
        mixed = self.ask('preview', folder='mixed')
        self.bring('mixed')
        for d in (mixed, self.ask('summary')):
            self.assertIn('instalador-rapido', json.dumps(d))
            for text in outside(d):
                self.assertRegex(text, r'^[A-Za-z0-9_:.\-]+$')          # identifiers, codes, digests and dates
                self.assertNotIn('instalador', text)

    def test_nothing_comes_in_without_the_digest_of_the_preview_and_a_yes(self):
        n, plan = self.records(), self.ask('preview', folder='clean')['plan']
        self.assertEqual(self.refused('apply', folder='clean', plan=plan, confirmed=False), 'REFUSED')
        for folder, wrong in (('clean', '0' * 64), ('mixed', plan)):
            self.assertEqual(self.refused('apply', folder=folder, plan=wrong, confirmed=True), 'FOLDER_CHANGED')
        self.assertEqual(self.records(), n)

    def test_a_folder_that_changed_is_refused_and_the_next_preview_is_the_good_one(self):
        n, folder = self.records(), self.s.world('collection')['clean']
        plan = self.ask('preview', folder='clean')['plan']
        riego = folder / 'plan-de-riego' / 'SKILL.md'
        for change in (lambda: riego.write_text(riego.read_text(encoding='utf-8') + 'Una línea más.\n', encoding='utf-8'), lambda: (folder / 'plan-de-riego' / 'otro.txt').write_text('nuevo'), lambda: shutil.rmtree(folder / 'cartas-formales')):
            change()
            self.assertEqual(self.refused('apply', folder='clean', plan=plan, confirmed=True), 'FOLDER_CHANGED')
            plan = self.ask('preview', folder='clean')['plan']
        self.assertEqual(self.records(), n)
        self.assertEqual((self.bring()['inserted'], self.records()), (3, n + 3))

    def test_what_is_here_does_not_come_in_twice_and_a_change_is_a_new_version(self):
        n = self.records()
        self.bring()
        self.assertEqual(self.ask('preview', folder='clean')['counts']['here'], 4)
        self.assertEqual((self.bring()['inserted'], self.records()), (0, n + 4))
        riego = self.s.world('collection')['clean'] / 'plan-de-riego' / 'SKILL.md'
        riego.write_text(riego.read_text(encoding='utf-8') + 'Otra línea.\n', encoding='utf-8')
        self.assertEqual({k: v for k, v in self.ask('preview', folder='clean')['counts'].items() if v}, {'here': 3, 'new_version': 1})
        self.assertEqual((self.bring()['inserted'], self.records()), (1, n + 5))


class TakingOut(Case):
    def test_the_loss_is_said_before_and_only_that_import_goes(self):
        got = self.ask('summary')
        self.assertEqual((sum(b['records'] for b in got['batches']), [len(b['books']) for b in got['batches']]), (got['records'], [b['records'] for b in got['batches']]))
        self.assertTrue(all(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', b['at']) for b in got['batches']))
        first = got['batches'][0]
        projects = ProjectService(self.s.projects, self.s.catalog)
        mine = projects.create_project('El mío', 'user')['project']['id']
        projects.create_project('Otro', 'user')
        projects.add_candidate(mine, first['books'][0]['id'], 'user')
        self.ask('backup')
        loss = self.ask('batch', batch=first['batch'])
        self.assertEqual((loss['records'], loss['listed'], loss['copies'], [(p['untrusted']['name'], p['candidates']) for p in loss['projects']]), (first['records'], True, [1], [('El mío', 1)]))
        self.assertEqual(self.refused('remove', batch=first['batch'], confirmed=False), 'REFUSED')
        self.assertEqual(self.records(), got['records'])
        self.assertEqual(self.ask('remove', batch=first['batch'], confirmed=True), {'removed': first['records'], 'text_cleared': True})
        self.assertEqual([b['batch'] for b in self.ask('summary')['batches']], [b['batch'] for b in got['batches'][1:]])
        self.assertNotIn(first['books'][0]['untrusted']['name'].encode(), self.s.library.read_bytes())
        self.assertEqual([self.refused(v, batch=first['batch'], **m) for v, m in (('batch', {}), ('remove', {'confirmed': True}))], ['NO_BATCH'] * 2)
        [store] = [f for f in self.ask('diagnose')['files'] if f['what'] == 'project_store']
        self.assertEqual(self.ask('batch', batch=self.bring()['batch'])['copies'], [])      # it came in after the copy
        self.assertEqual((store['state'], store['lost']), ('GOOD', 1))          # the project keeps a candidate that is not in the library, and it is said

    def test_a_projects_file_that_cannot_be_read_is_not_a_zero(self):
        self.s.projects.write_bytes(b'this is not a store of projects' * 50)
        self.assertIsNone(self.ask('batch', batch=self.ask('summary')['batches'][0]['batch'])['projects'])


class Copies(Case):
    def test_a_copy_is_the_file_with_that_digest_and_a_change_is_noticed(self):
        made = self.ask('backup')
        path = self.s.folder / 'respaldos' / '1.sqlite'
        self.assertEqual((made['sha256'], made['bytes'], made['records']), (area._sha(path), path.stat().st_size, self.records()))
        got = self.ask('check', copy=1)
        self.assertEqual((got['same_file'], got['whole'], got['compared']['both'], got['compared']['only_there']['count'], got['compared']['only_here']['count']), (True, True, 38, 0, 0))
        with path.open('ab') as f:
            f.write(b'x')
        got = self.ask('check', copy=1)
        self.assertEqual((got['same_file'], got['compared']), (False, None))
        self.assertEqual(self.refused('restore', copy=1, sha=made['sha256'], confirmed=True), 'COPY_CHANGED')
        path.unlink()
        self.assertEqual((self.ask('check', copy=1)['problems'], self.refused('restore', copy=1, sha=made['sha256'], confirmed=True)), (['NOT_FOUND'], 'COPY_CHANGED'))
        self.assertEqual((self.ask('summary')['restored'], self.refused('check', copy=2)), ([], 'NO_COPY'))

    def test_a_restoration_is_a_new_library_and_never_replaces_one(self):
        out = self.ask('summary')['batches'][0]
        made = self.ask('backup')
        self.ask('remove', batch=out['batch'], confirmed=True)
        self.bring()
        before = self.s.library.read_bytes()
        self.assertEqual(self.refused('restore', copy=1, sha=made['sha256'], confirmed=False), 'REFUSED')
        self.assertEqual(self.refused('restore', copy=1, sha='0' * 64, confirmed=True), 'COPY_CHANGED')
        target = self.s.place('restauradas') / '1.sqlite'
        target.write_bytes(b'somebody was here')
        self.assertEqual((self.refused('restore', copy=1, sha=made['sha256'], confirmed=True), target.read_bytes()), ('COPY_REFUSED', b'somebody was here'))
        target.unlink()
        told = self.ask('check', copy=1)['compared']                    # what comes back is said before it is asked
        got = self.ask('restore', copy=1, sha=made['sha256'], confirmed=True)
        self.assertEqual((got['verified'], got['records'], got['compared']), (True, made['records'], told))
        self.assertEqual({b['id'] for b in told['only_there']['books']}, {b['id'] for b in out['books']})
        self.assertEqual((told['both'], told['only_there']['count'], told['only_here']['count'], told['complete']), (36, 2, 4, True))
        self.assertEqual(self.s.library.read_bytes(), before)
        self.assertEqual((self.records(), [r['verified'] for r in self.ask('summary')['restored']]), (40, [True]))      # the window goes on with the same library

    def test_if_a_private_file_moves_meanwhile_it_is_not_called_a_success(self):
        sha, real = self.ask('backup')['sha256'], area.restore

        def moves(*a, **more):
            self.s.projects.write_bytes(b'somebody else')
            return real(*a, **more)
        with mock.patch.object(area, 'restore', moves):
            self.assertEqual(self.refused('restore', copy=1, sha=sha, confirmed=True), 'SOMETHING_MOVED')
        self.assertEqual((self.ask('summary')['restored'], list((self.s.folder / 'restauradas').iterdir())), ([], []))
        self.assertEqual(self.ask('restore', copy=1, sha=sha, confirmed=True)['number'], 1)     # and it can be tried again

    def test_there_is_a_limit_and_it_is_said(self):
        _, last = wire.ARGS['collection.check']['copy']
        self.assertEqual((last(area.COPIES), last(area.COPIES + 1)), (True, False))     # the contract and the area say the same number
        with mock.patch.object(area, 'COPIES', 2):
            for _ in range(2):
                sha = self.ask('backup')['sha256']
            for _ in range(2):
                self.ask('restore', copy=2, sha=sha, confirmed=True)
            self.assertEqual((self.refused('backup'), self.refused('restore', copy=2, sha=sha, confirmed=True)), ('TOO_MANY', 'TOO_MANY'))
        got = self.ask('summary')
        self.assertEqual([len(got['copies']), len(got['restored'])] + [len(list((self.s.folder / f).glob('*.sqlite'))) for f in ('respaldos', 'restauradas')], [2] * 4)


PROJECT, RECORD, FIRST, T0 = 'prj_' + '1' * 24, 'auth_' + '2' * 24, 'cand_' + '3' * 24, '2026-12-01T10:00:00Z'
DEAD = {'permission': 'revoked', 'choice': 'rejected', 'deleted_project': False, 'memory_on': False, 'deleted_events': 0}
BACK = {'permission': 'granted', 'choice': 'selected', 'deleted_project': True, 'memory_on': True, 'deleted_events': 1}


class TheWithdrawn(Case):
    """A permission, a choice, a project and a memory that the person took back. The permission is a record of the retired contract 0.1, the
    only one that the product can hold: this version gives none. The walk is the one of PRODUCT 12 (prototypes/s05_product/recovery)."""

    def setUp(self):
        super().setUp()
        a, b = (i['id'] for i in self.s.survey()['items'][:2])
        version = '{"commit_sha":null,"declared_ref":null,"status":"UNKNOWN","verified":false}'
        rows = {'meta': [('contract', 'mcl-projects/0.1')], 'projects': [(PROJECT, 'Informe', 'informe', 'active', T0, T0, None, 1)],
                'candidates': [(FIRST, PROJECT, a, None, version, 'UNKNOWN', 'NOT_CHECKED', 'selected', 'user', None, T0, T0)],
                'authorizations': [(RECORD, FIRST, 'install', 'granted', None, T0, T0)], 'history': [(1, T0, PROJECT, 'project_created', PROJECT, 'none', 'user')]}
        c = sqlite3.connect(self.s.projects)
        for table, columns in store_migration._V1_TABLES.items():
            c.execute('CREATE TABLE %s(%s)' % (table, ','.join(columns)))
            c.executemany('INSERT INTO %s VALUES(%s)' % (table, ','.join('?' * len(columns))), rows[table])
        c.commit()
        c.close()
        store_migration.migrate(self.s.projects)
        self.projects, self.memory = ProjectService(self.s.projects, self.s.catalog), Store(self.s.memory)
        self.chosen = self.projects.add_candidate(PROJECT, b, 'user')['candidate']['id']
        self.projects.set_review_state(PROJECT, self.chosen, 'selected', 'user')
        extra = self.projects.create_project('Se borra', 'user')['project']['id']
        for label in ('informe', 'diario'):
            self.memory.enable(label)
        self.memory.record('diario', 'outcome', b, actor='user', result='helped', evidence='user_statement')
        self.assertEqual(self.facts(), BACK)
        self.old = {p: p.read_bytes() for p in (self.s.projects, self.s.memory)}
        self.copy = self.ask('backup')                          # of the library, while everything was allowed
        self.projects.revoke_authorization(PROJECT, RECORD, 'user')
        self.projects.set_review_state(PROJECT, self.chosen, 'rejected', 'user')
        self.projects.delete_project(extra, 'user', confirm=True)
        self.memory.disable('informe')
        self.memory.delete('diario')
        self.assertEqual(self.facts(), DEAD)

    def facts(self):
        """What any program of MCL reads in the two files."""
        cards = {c['id']: c for c in self.projects.list_candidates(PROJECT)['candidates']}
        return {'permission': cards[FIRST]['legacy_authorizations'][0]['effective_state'], 'choice': cards[self.chosen]['review_state'],
                'deleted_project': any(p['name'] == 'Se borra' for p in self.projects.list_projects()['projects']),
                'memory_on': any(p['recording'] for p in self.memory.status()['projects'].values()), 'deleted_events': len(self.memory.events('diario'))}

    def test_a_restoration_of_the_window_brings_none_of_it_back(self):
        before = {p: p.read_bytes() for p in self.old}
        self.ask('restore', copy=1, sha=self.copy['sha256'], confirmed=True)
        self.assertEqual(({p: p.read_bytes() for p in self.old}, self.facts()), (before, DEAD))
        for path in (self.s.folder / 'respaldos' / '1.sqlite', self.s.folder / 'restauradas' / '1.sqlite'):
            c = sqlite3.connect(path)
            tables = {t for t, in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            c.close()
            self.assertIn('observations', tables)
            self.assertFalse({'projects', 'candidates', 'grants', 'legacy_authorizations', 'history', 'events'} & tables, tables)

    def test_the_known_defect_is_still_there_and_the_window_keeps_that_door_closed(self):
        for path, data in self.old.items():
            path.write_bytes(data)                              # what somebody does with a copy of their own files
        self.assertEqual(self.facts(), BACK)                    # everything is back
        self.assertEqual([f['state'] for f in self.ask('diagnose')['files']], ['GOOD'] * 3)        # and nobody says a word
        self.assertEqual(self.ask('summary')['not_offered'], [{'what': 'PRIVATE_STORES', 'why': 'WITHDRAWN_WOULD_RETURN'}])
        self.assertIn('una copia vieja devolvería, sin avisar, permisos que retiraste y memoria que borraste, y MCL todavía no sabe detectarlo', VIEW)
        self.assertEqual({a for op, spec in wire.ARGS.items() if op.startswith('collection.') for a in spec}, {'folder', 'plan', 'confirmed', 'batch', 'copy', 'sha'})


class HowItIs(Case):
    def states(self):
        before = self.files()
        got = {f['what']: f for f in self.ask('diagnose')['files']}
        self.assertEqual(self.files(), before)                  # to look changes nothing
        return got

    def test_what_is_well_what_does_not_exist_what_is_wrong_and_what_could_not_be_looked_at(self):
        got = self.states()
        self.assertEqual([got[k]['state'] for k in got], ['GOOD', 'NOT_MADE', 'NOT_MADE'])
        self.assertEqual((got['library']['counts']['observations'], got['project_store']['counts']), ({'local': 38}, None))
        ProjectService(self.s.projects, self.s.catalog).create_project('Uno', 'user')
        Store(self.s.memory).enable('uno')
        self.assertEqual([f['state'] for f in self.states().values()], ['GOOD'] * 3)
        self.s.changed()
        self.s.memory.write_bytes(b'')
        self.s.projects.write_bytes(b'not a database' * 100)
        self.s.library.unlink()
        got = self.states()
        self.assertEqual({k: (f['state'], f['problems']) for k, f in got.items()},
                         {'library': ('NOT_SEEN', ['NOT_FOUND']), 'project_store': ('WRONG', ['NOT_SQLITE']), 'experience_store': ('WRONG', ['EMPTY_FILE'])})


class Words(unittest.TestCase):
    """A code of MCL without words would reach the person as a code."""

    def words(self, name):
        block = re.search(r'const %s: Record<string, string> = \{\n(.*?)\n\}' % name, VIEW, re.S)[1]
        return set(re.findall(r'(\w+): \'', block))

    def test_every_code_of_the_importer_of_the_diagnosis_and_of_this_area_has_words(self):
        source = Path(skills_import.__file__).read_text(encoding='utf-8')
        reasons = set(re.findall(r"'reason': '([A-Z_0-9]+)'", source)) | set(re.findall(r"return (?:None|\{\}), (?:sig|text), '([A-Z_0-9]+)'", source)) - {'FRONTMATTER_MISSING'}      # that one comes in
        others = Path(manifests.__file__).read_text(encoding='utf-8')
        refused = set(re.findall(r"Left\(+'([A-Z_0-9]+)'", others)) | set(re.findall(r"'reason': '([A-Z_0-9]+)'", others)) | set(re.findall(r"StrictJSONError\('([A-Z_0-9]+)'", Path(exchange.__file__).read_text(encoding='utf-8')))
        self.assertGreater(len(refused), 8)
        reasons |= refused
        signals = set(re.findall(r"'static:(\w+)'", source))
        self.assertLessEqual({s.removeprefix('static:') for s in skills_import.MANIFEST_SIGNALS}, signals)
        self.assertGreater(min(len(reasons), len(signals)), 10)
        self.assertEqual((reasons - self.words('LEFT'), signals - self.words('SIGNAL'), set(diagnosis.HELP) - self.words('PROBLEM')), (set(), set(), set()))
        refusals = set(re.findall(r"Refused\('([A-Z_]+)'", Path(area.__file__).read_text(encoding='utf-8')))
        self.assertEqual(refusals - self.words('REFUSED'), set())


if __name__ == '__main__':
    unittest.main()
