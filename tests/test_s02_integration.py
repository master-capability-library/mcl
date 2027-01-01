"""S02: the new packages joined, from end to end and only through the command line, with synthetic data.

One computer: demo library -> experiment (mcl_evaluation) -> review and sheet (mcl_trust) -> recommendation and its check
(mcl_recommend) -> contribution (mcl_community). Another one: receive it, import it, and ask the same things. What the first
one knows of its own reading does not count in the second, where the hashes are only declared.

The experiment says `data: real` because only that can move a recommendation; its values are invented here."""
import datetime, hashlib, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEED = 'release notes'
TEXT = ('changelog-from-commits', 'generate a changelog', 'marca del revisor', 'marca de la hipótesis')     # what third parties wrote


def outside(value, path=()):
    """(path, text) of what somebody else wrote that is not below a key `untrusted…`."""
    if isinstance(value, dict):
        for k, v in value.items():
            if not k.startswith('untrusted'):
                yield from outside(v, path + (k,))
    elif isinstance(value, list):
        for v in value:
            yield from outside(v, path)
    elif isinstance(value, str) and any(t in value.casefold() for t in TEXT):
        yield '.'.join(path), value


def bytes_of(library):
    """The file, and that nothing waits to be written in it."""
    wal = Path(str(library) + '-wal')
    return hashlib.sha256(Path(library).read_bytes()).hexdigest(), wal.stat().st_size if wal.exists() else 0


class Journey(unittest.TestCase):
    """setUpClass walks the whole way; each test looks at one promise. A step that fails says which one."""

    @classmethod
    def setUpClass(cls):
        cls.box = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.box, True)
        cls.out, cls.a, cls.b = {}, cls.box / 'origen.sqlite', cls.box / 'destino.sqlite'
        cls.origin()
        cls.destination()

    # --- the command line ------------------------------------------------------------------------------------------------
    @classmethod
    def do(cls, step, module, *args, code=0):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'MCL_'))}
        r = subprocess.run([sys.executable, '-B', '-m', module, *map(str, args)], cwd=ROOT, capture_output=True, env=env, timeout=120)
        if r.returncode != code:
            raise AssertionError('step "%s": %s %s ended with %d, not %d\n%s' % (step, module, args[0], r.returncode, code, (r.stdout + r.stderr).decode('utf-8', 'replace')[-1500:]))
        cls.out[step] = json.loads(r.stdout)
        return cls.out[step]

    @classmethod
    def write(cls, name, value):
        (cls.box / name).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        return cls.box / name

    @classmethod
    def measured(cls, name, subject, better):
        """A finished experiment of 30 units about this version, with a clear answer."""
        spec = {'experiment': name, 'hypothesis': 'Marca de la hipótesis: con la skill sale mejor', 'evaluator': 'outside',
                'baseline': {'arm': 'without', 'parameters': {}}, 'variant': {'arm': 'with', 'parameters': {}, 'subject': subject},
                'metric': {'name': 'accepted', 'direction': 'higher', 'unit': 'fraction', 'range': [0, 1]},
                'fixture': {'name': 'invented-v1', 'sha256': 'c' * 64, 'units': ['u%02d' % n for n in range(30)]}, 'repetitions': 1, 'seed': 7, 'order': 'alternated',
                'decision': {'margin': 0.05, 'alpha': 0.05, 'minimum_units': 20}, 'exclusions': {'reasons': [], 'maximum_units': 0},
                'conditions': {'harness': 'test-1'}, 'data': 'real', 'fixture_by_same_author': 'YES'}
        folder = cls.box / name
        cls.do(name + ': plan', 'mcl_evaluation', 'plan', folder, '--spec', cls.write(name + '-plan.json', spec))
        pending = cls.do(name + ': pending', 'mcl_evaluation', 'pending', folder)
        pending.pop('notice', None)
        for r in pending['results']:
            r['value'] = (0.8 if better else 0.2) if r['arm'] == 'with' else 0.5
        cls.do(name + ': add', 'mcl_evaluation', 'add', folder, cls.write(name + '-results.json', pending))
        result = cls.do(name + ': analyze', 'mcl_evaluation', 'analyze', folder, '--save')
        assert result['verdict'] == ('BETTER' if better else 'WORSE'), result
        return folder / 'result.json'

    # --- the first computer ----------------------------------------------------------------------------------------------
    @classmethod
    def origin(cls):
        cls.do('demo', 'mcl_library', 'demo', cls.a)
        cls.before = bytes_of(cls.a)
        cls.id = cls.do('search', 'mcl_core', '--db', cls.a, 'search', NEED)['items'][0]['id']
        cls.subject = cls.do('subject', 'mcl_evaluation', 'subject', '--db', cls.a, cls.id)
        cls.subject.pop('notice', None)
        cls.experiment = cls.measured('experimento', cls.subject, better=True)
        answers = cls.box / 'respuestas.json'
        cls.do('template', 'mcl_trust', 'template', cls.a, cls.id, '--out', answers)
        filled = json.loads(answers.read_text(encoding='utf-8'))
        today = datetime.date.today().isoformat()
        filled['points']['instructions'] = {'state': 'NO_FINDING_IN_SCOPE', 'checked_on': today, 'scope': 'Marca del revisor: SKILL.md completo', 'evidence': ['Se leyó entero']}
        filled['points']['network'] = {'state': 'UNKNOWN', 'checked_on': today, 'scope': 'Marca del revisor: no se pudo probar', 'evidence': []}
        cls.review = cls.box / 'revisión.json'
        cls.do('record', 'mcl_trust', 'record', cls.a, cls.id, '--from', cls.write('llenas.json', filled), '--out', cls.review)
        cls.do('verify', 'mcl_trust', 'verify', cls.review, cls.a)
        cls.do('sheet', 'mcl_trust', 'sheet', cls.a, cls.id, '--review', cls.review)
        cls.evidence = ('--evidence', cls.experiment, '--evidence', cls.review)
        cls.do('propose without evidence', 'mcl_recommend', 'propose', cls.a, NEED)
        worse = cls.measured('experimento-malo', cls.subject, better=False)
        cls.do('propose with the bad news', 'mcl_recommend', 'propose', cls.a, NEED, '--evidence', worse)
        cls.proposal = cls.box / 'propuesta.json'
        cls.do('propose', 'mcl_recommend', 'propose', cls.a, NEED, *cls.evidence, '--out', cls.proposal)
        cls.do('check', 'mcl_recommend', 'check', cls.proposal, cls.a, *cls.evidence)
        records = ('--record', cls.review, '--record', cls.experiment)
        plan = cls.do('prepare', 'mcl_community', 'prepare', cls.a, cls.id, *records)['plan_sha256']
        cls.package = cls.box / 'contribución.zip'
        cls.do('export', 'mcl_community', 'export', cls.a, cls.id, *records, '--plan-sha', plan, '--out', cls.package)

    # --- the second computer ---------------------------------------------------------------------------------------------
    @classmethod
    def destination(cls):
        cls.do('init', 'mcl_library', 'init', cls.b)
        cls.do('verify package', 'mcl_community', 'verify', cls.package)
        cls.do('receive', 'mcl_community', 'receive', cls.package, cls.b)
        there = cls.box / 'recibido'
        cls.do('unpack', 'mcl_community', 'unpack', cls.package, there)
        preview = cls.do('import preview', 'mcl_library', 'import-exchange', there / 'exchange', '--library', cls.b)
        cls.do('import', 'mcl_library', 'import-exchange', there / 'exchange', '--library', cls.b, '--apply', '--plan-sha', preview['plan_sha256'])
        cls.got = sorted((there / 'records').glob('*.json'))
        cls.id_b = cls.do('search in B', 'mcl_core', '--db', cls.b, 'search', NEED)['items'][0]['id']
        given = [x for p in cls.got for x in ('--evidence', p)]
        cls.reviews_b = [p for p in cls.got if json.loads(p.read_text(encoding='utf-8'))['format'].startswith('mcl-review')]
        cls.do('sheet in B', 'mcl_trust', 'sheet', cls.b, cls.id_b, '--review', cls.reviews_b[0])
        cls.do('verify in B', 'mcl_trust', 'verify', cls.reviews_b[0], cls.b, code=1)
        cls.do('subject in B', 'mcl_evaluation', 'subject', '--db', cls.b, cls.id_b)
        cls.do('propose in B', 'mcl_recommend', 'propose', cls.b, NEED, *given, '--out', cls.box / 'propuesta-b.json')
        cls.do('check in B', 'mcl_recommend', 'check', cls.box / 'propuesta-b.json', cls.b, *given)
        cls.do('A in B', 'mcl_recommend', 'check', cls.proposal, cls.b, *given, code=1)

    def candidate(self, step, observation):
        return next(c for c in self.out[step]['recommendation']['candidates'] if c['subject']['observation_id'] == observation)

    # --- promises --------------------------------------------------------------------------------------------------------
    def test_the_evidence_of_this_version_counts_where_it_was_made(self):
        sheet = self.out['sheet']['summary']
        self.assertEqual((sheet['reviews']['this_version'], sheet['no_finding_in_scope'], sheet['unknown']), (1, ['instructions'], ['network']))
        self.assertTrue(self.out['verify']['applies'])
        self.assertEqual(self.candidate('propose without evidence', self.id)['evidence'], 'NONE')
        self.assertEqual(self.candidate('propose', self.id)['evidence'], 'SUPPORTED')
        self.assertEqual(self.candidate('propose with the bad news', self.id)['evidence'], 'AGAINST')
        cited = {r['source'].get('digest') for r in self.candidate('propose', self.id)['reasons']}
        self.assertIn(json.loads(self.experiment.read_text(encoding='utf-8'))['digest'], cited)
        self.assertTrue(self.out['check']['ok'])

    def test_the_records_arrive_whole(self):
        sent = {json.loads(p.read_text(encoding='utf-8'))['digest'] for p in (self.review, self.experiment)}
        self.assertEqual({json.loads(p.read_text(encoding='utf-8'))['digest'] for p in self.got}, sent)
        self.assertEqual(self.out['receive']['counts'], {'NEW': 1, 'ALREADY_PRESENT': 0, 'CONFLICT': 0})
        self.assertEqual(self.out['receive']['import_plan_sha256'], self.out['import preview']['plan_sha256'])
        self.assertEqual((self.out['receive']['authorship'], self.out['receive']['review']), ('NOT_PROVEN', 'NOT_REVIEWED'))

    def test_a_declared_hash_does_not_bring_the_evidence_with_it(self):
        sheet = self.out['sheet in B']['summary']
        self.assertEqual((sheet['reviews']['this_version'], sheet['no_finding_in_scope'], len(sheet['not_checked'])), (0, [], 13))
        self.assertFalse(self.out['verify in B']['applies'])
        self.assertIsNone(self.out['subject in B']['package_sha256'])
        there = self.candidate('propose in B', self.id_b)
        self.assertEqual((there['evidence'], len(there['not_counted'])), ('NONE', 2), there)
        self.assertLessEqual({'NO_EXPERIMENT_ON_THIS_VERSION', 'NO_REVIEW_OF_THIS_VERSION'}, set(there['unknowns']))
        self.assertIn('NO_EVIDENCE_THAT_IT_WORKS', self.out['propose in B']['recommendation']['conclusion']['because'])
        self.assertFalse(self.out['A in B']['ok'], 'the recommendation of one library does not hold in another')

    def test_what_is_not_known_is_said_in_every_step(self):
        for step in ('sheet', 'sheet in B'):
            self.assertEqual(self.out[step]['capability']['audit_status'], 'NOT_CHECKED', step)
            self.assertIn('commit_sha', self.out[step]['summary']['unknown_to_mcl'], step)
            self.assertEqual(self.out[step]['capability']['version']['commit_sha'], 'UNKNOWN', step)
        self.assertEqual(len(self.out['sheet']['summary']['not_checked']), 11)
        for step, i in (('propose', self.id), ('propose in B', self.id_b)):
            c = self.candidate(step, i)
            self.assertEqual(c['audit_status'], 'NOT_CHECKED', step)
            self.assertLessEqual({'SECURITY_NOT_CHECKED', 'VERSION_NOT_PINNED', 'EVIDENCE_LEVEL_UNKNOWN'}, set(c['unknowns']), step)
        for step in ('prepare', 'receive'):
            shown = json.dumps(self.out[step])
            self.assertTrue('NOT_CHECKED' in shown and 'UNKNOWN' in shown, step)
        for step in ('search', 'search in B'):
            self.assertEqual({i['audit_status'] for i in self.out[step]['items']}, {'NOT_CHECKED'}, step)

    def test_the_text_of_others_is_only_below_untrusted(self):
        """`mcl_library` prints it as one more field (open, SECURITY.md says so): its three steps are left out on purpose."""
        for step, out in self.out.items():
            if step in ('demo', 'import preview', 'import'):
                continue
            with self.subTest(step=step):
                self.assertEqual([p for p in outside(out) if not p[0].endswith(('location.id', 'location.path'))], [])
        self.assertTrue(any(t in json.dumps(self.out['receive'], ensure_ascii=False).casefold() for t in TEXT))

    def test_the_first_library_does_not_change(self):
        self.assertEqual(bytes_of(self.a), self.before)


if __name__ == '__main__':
    unittest.main(verbosity=1)
