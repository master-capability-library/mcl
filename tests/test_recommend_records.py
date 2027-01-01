"""The records that mcl_trust and mcl_evaluation really write, read by mcl_recommend, which imports neither. If one of the two
packages is not in the tree its test is skipped: it runs where the branches meet."""
import importlib.util, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import mcl_records as R  # noqa: E402
import test_recommend as T  # noqa: E402
from mcl_recommend import build as b, check as ck, evidence as ev  # noqa: E402


def there(name):
    return importlib.util.find_spec(name) is not None


class Written(T.Case):
    def test_the_formats_are_the_ones_that_were_agreed(self):
        self.assertEqual(set(ev.KINDS), {'mcl-review/0.1', 'mcl-experiment/0.1'})

    @unittest.skipUnless(there('mcl_trust'), 'mcl_trust is not in this tree')
    def test_a_review(self):
        from mcl_trust import review as rv
        self.assertEqual(set(ev.POINTS), set(rv.POINTS))
        a = self.put(T.PDF)
        answers = rv.template(a)
        answers['points']['scripts'] = {'state': 'FINDING', 'checked_on': '2026-01-01', 'scope': 'the whole package', 'evidence': ['a script downloads a file']}
        answers['points']['license'] = {'state': 'NO_FINDING_IN_SCOPE', 'checked_on': '2026-01-01', 'scope': 'the LICENSE file', 'evidence': ['it is the MIT text']}
        record = rv.build(a, answers)
        r = self.propose(evidence=[record], require=['review'])
        e = r['candidates'][0]
        self.assertEqual((e['evidence'], [(c['field'], c['value']) for c in e['cautions']], [(c['field'], c['value']) for c in e['noted']]),
                         ('AGAINST', [('points.scripts.state', 'FINDING')], [('points.license.state', 'NO_FINDING_IN_SCOPE')]))
        self.assertIn('REVIEW_LEFT_POINTS_UNCHECKED', e['unknowns'])
        self.assertEqual(ck.check(r, self.db, evidence=[record])['verdict'], 'HOLDS')
        self.assertEqual(self.propose(evidence=[rv.build(a, rv.template(a))], require=['review'])['left_out'][0]['because'][0]['value'], 'NOTHING_LOOKED_AT')

    @unittest.skipUnless(there('mcl_trust'), 'mcl_trust is not in this tree')
    def test_what_mcl_trust_refuses_is_no_evidence_here(self):
        """Both read the same format, each with its own code: one change at a time, in every place, and both must say the same."""
        import copy
        from mcl_trust import review as rv
        a = self.put(T.PDF); good = {k: v for k, v in T.review(a, scripts='FINDING', network='UNKNOWN').items() if k != 'digest'}

        def says(f, r):
            try:
                f(r); return True
            except R.RecordError:
                return False

        def places(v, path=()):
            for k, x in (v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()):
                yield path + (k,); yield from places(x, path + (k,))
        self.assertTrue(says(rv.check, R.seal(good)) and says(lambda r: ev.read([r]), R.seal(good)))
        n = refused = 0
        for path in places(good):
            for value in (None, [], {}, '', 'x', 'two words', '2026-01-01', '2026-01-03', '2999-01-01', '2999-01-01T00:00:00Z', 'FINDING', 'NOT_CHECKED', 'agent', 7, True, [''], ['ab'], ['ab'] * 40, 'a\u200bb', 'gone'):
                d = copy.deepcopy(good); at = d
                for k in path[:-1]:
                    at = at[k]
                if value == 'gone':
                    del at[path[-1]]
                else:
                    at[path[-1]] = value
                r = R.seal(d); trust, here = says(rv.check, r), says(lambda r: ev.read([r]), r); n += 1; refused += not trust
                self.assertEqual(here, trust, (path, value))
        self.assertGreater(refused, 500); self.assertGreater(n - refused, 5)
        for path in ((), ('subject',), ('points',), ('points', 'scripts')):       # and one place more than the format has
            d = copy.deepcopy(good); at = d
            for k in path:
                at = at[k]
            at['vibes'] = copy.deepcopy(good['points']['scripts'])
            self.assertEqual([says(rv.check, R.seal(d)), says(lambda r: ev.read([r]), R.seal(d))], [False, False], path)

    def far(self):
        """The library of somebody else, that knows the capability only by the exchange of this one."""
        from mcl_library import exchange, library as lib, skills_import as si
        exchange.export(self.db, self.d / 'out'); self.db = str(self.d / 'far.sqlite'); lib.create(self.db)
        c = lib.open_for_write(self.db)
        try:
            si.apply(c, exchange.scan_exchange(self.d / 'out'), batch_prefix='exchange', inspection=exchange.EXCHANGE_INSPECTION)
        finally:
            c.close()

    @unittest.skipUnless(hasattr(R, 'hash_origin'), 'this mcl_records does not say where a digest comes from')
    def test_evidence_of_the_original_says_nothing_of_a_copy_that_only_declares_its_digest(self):
        a = self.put(T.PDF); given = [T.experiment(a), T.review(a, **dict.fromkeys(T.POINTS, 'NO_FINDING_IN_SCOPE'))]
        self.assertEqual(self.propose(evidence=given, require=['experiment', 'review'])['candidates'][0]['evidence'], 'SUPPORTED')       # it is of the original
        self.far(); r = self.propose(evidence=given); e = r['candidates'][0]
        self.assertEqual((e['evidence'], [c for c in e['reasons'] + e['cautions'] + e['noted'] if c['source']['kind'] == 'record']), ('NONE', []))
        self.assertLessEqual({'NO_EXPERIMENT_ON_THIS_VERSION', 'NO_REVIEW_OF_THIS_VERSION'}, set(e['unknowns']))
        for kind in ('experiment', 'review'):
            self.assertEqual(self.propose(evidence=given, require=[kind])['conclusion']['decision'], 'ABSTAIN')
        self.assertEqual(ck.check(r, self.db, evidence=given)['verdict'], 'HOLDS')

    @unittest.skipUnless(hasattr(R, 'hash_origin'), 'this mcl_records does not say where a digest comes from')
    def test_a_digest_that_only_an_exchange_declared(self):
        self.put(T.PDF); self.far()
        r = self.propose()
        self.assertNotIn(b.PACKAGE_FIELD, [c['field'] for c in r['candidates'][0]['reasons']]); self.assertIn('VERSION_NOT_IDENTIFIED', r['candidates'][0]['unknowns'])
        self.assertEqual((self.propose(version_identified=True)['conclusion']['decision'], ck.check(r, self.db)['verdict']), ('ABSTAIN', 'HOLDS'))

    @unittest.skipUnless(there('mcl_evaluation'), 'mcl_evaluation is not in this tree')
    def test_an_experiment(self):
        from mcl_evaluation import analysis, examples, plans, runs
        self.assertEqual(ev.MIN_UNITS, plans.MIN_UNITS)
        a = self.put(T.PDF); own = examples.SPECS['control-planted']
        with self.assertRaises(R.RecordError):              # why a result that MCL signs never speaks of a capability
            plans.make({**own, 'variant': {**own['variant'], 'subject': a}})

        def result(name, data, value):
            spec = {'experiment': name, 'hypothesis': 'It finds more tables', 'evaluator': 'outside', 'baseline': {'arm': 'without', 'parameters': {}, 'subject': None},
                    'variant': {'arm': 'with', 'parameters': {}, 'subject': a}, 'metric': {'name': 'tables_found', 'direction': 'higher', 'unit': 'fraction', 'range': [0, 1]},
                    'fixture': {'name': 'invoices', 'sha256': 'c' * 64, 'units': [f'u{i:02d}' for i in range(40)]}, 'repetitions': 1, 'seed': 1, 'order': 'alternated',
                    'decision': {'margin': 0.05, 'alpha': 0.05, 'minimum_units': 20}, 'exclusions': {'reasons': ['TIMEOUT'], 'maximum_units': 2},
                    'conditions': {'harness': 'test-1.0'}, 'data': data, 'fixture_by_same_author': 'YES'}
            runs.create(self.d / name, plans.make(spec)); doc = runs.pending(self.d / name)
            for x in doc['results']:
                x['value'] = value if x['arm'] == 'with' else 0.5
            runs.add(self.d / name, doc)
            return analysis.save(self.d / name)
        for data, value, cls, had in (('real', 0.9, 'SUPPORTED', None), ('real', 0.1, 'AGAINST', 'NOT_IN_FAVOUR'), ('real', 0.5, 'NONE', 'NOT_IN_FAVOUR'),
                                      ('simulated', 0.9, 'NONE', 'NOT_REAL_DATA')):
            with self.subTest(data=data, value=value):
                record = result(f'{data}-{int(value * 10)}', data, value)
                r = self.propose(evidence=[record])
                self.assertIn(('origin', 'BROUGHT_FROM_OUTSIDE'), [(c['field'], c['value']) for c in r['candidates'][0]['noted']])
                self.assertEqual(r['candidates'][0]['evidence'], cls); self.assertEqual(ck.check(r, self.db, evidence=[record])['verdict'], 'HOLDS')
                out = self.propose(evidence=[record], require=['experiment'])['left_out']
                self.assertEqual(out[0]['because'][0]['value'] if out else None, had)


if __name__ == '__main__':
    unittest.main(verbosity=1)
