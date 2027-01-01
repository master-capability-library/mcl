"""The evaluators of mcl_evaluation and the experiments that come with it, with the real import and the real engine."""
import os, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import mcl_records as R  # noqa: E402
from mcl_evaluation import analysis, evaluators, examples, plans, runs  # noqa: E402
from test_evaluation_contract import Case, noise  # noqa: E402

SEARCH, NOISE = evaluators.LOCAL['library-search'], evaluators.LOCAL['seeded-noise']


def small(name, **change):
    spec = {**examples.SPECS[name], 'fixture': {'parameters': {'seed': 3, 'skills': 30, 'questions': 20}},
            'decision': {'margin': 0.05, 'alpha': 0.05, 'minimum_units': 20}}
    return {**spec, **change}


class Fixtures(Case):
    def test_a_seed_gives_always_the_same_fixture(self):
        """Pinned: if a generator changes, these change, and an experiment planned before cannot be continued with it."""
        self.assertEqual([R.digest(SEARCH.fixture({'seed': 3, 'skills': 30, 'questions': 20}))[:16], R.digest(NOISE.fixture({'seed': 3, 'units': 20, 'noise': 0.1}))[:16]],
                         ['b02155d4b414e2de', 'a3052aa3a8ca7cf9'])
        self.assertNotEqual(R.digest(SEARCH.fixture({'seed': 4, 'skills': 30, 'questions': 20})), R.digest(SEARCH.fixture({'seed': 3, 'skills': 30, 'questions': 20})))

    def test_what_answers_a_question_is_known_without_looking_at_the_words(self):
        f = SEARCH.fixture({'seed': 3, 'skills': 200, 'questions': 100}); does = {s['folder']: s['does'] for s in f['skills']}
        other_word = 0
        for q in f['questions']:
            kinds = {tuple(does[a]) for a in q['answers']}
            self.assertEqual(len(kinds), 1); (action, thing), = kinds
            self.assertIn(thing, q['text']); self.assertEqual(sorted(q['answers']), [k for k, v in does.items() if tuple(v) == (action, thing)])
            other_word += action not in q['text'].lower()
        self.assertTrue(10 <= other_word <= 40, other_word)

    def test_parameters_out_of_measure_are_refused(self):
        for p in ({'seed': 3}, {'seed': 3, 'skills': 10**9, 'questions': 20}, {'seed': '3', 'skills': 30, 'questions': 20}, {'seed': 3, 'skills': 30, 'questions': 20, 'x': 1}, [], None):
            with self.subTest(p=p):
                self.refuses('BAD_PLAN', plans.make, small('search-auto', fixture={'parameters': p}))


class Search(Case):
    FIXTURE = {'skills': [{'folder': 's1', 'name': 'one', 'description': 'Extract tables quickly'}, {'folder': 's2', 'name': 'two', 'description': 'Extract tables from long scanned documents of any kind'},
                          {'folder': 's3', 'name': 'three', 'description': 'Compare maps'}],
               'questions': [{'unit': 'q1', 'text': 'extract tables', 'answers': ['s1']}, {'unit': 'q2', 'text': 'extract tables', 'answers': ['s2']},
                             {'unit': 'q3', 'text': 'extract tables', 'answers': ['s3']}, {'unit': 'q4', 'text': 'How do I compare maps?', 'answers': ['s3']}]}

    def test_the_value_is_the_place_of_the_first_answer_in_the_real_engine(self):
        auto, every, plus = {'match': 'auto', 'add': ''}, {'match': 'all', 'add': ''}, {'match': 'all', 'add': 'maps'}
        before = set(os.listdir(os.environ.get('TEMP', self.d)))
        with SEARCH.session(self.FIXTURE) as measure:
            self.assertEqual([measure(q, 1, 'x', auto) for q in ('q1', 'q2', 'q3', 'q4')], [1.0, 0.5, 0.0, 1.0])
            self.assertEqual((measure('q4', 1, 'x', every), measure('q1', 1, 'x', plus)), (0.0, 0.0))
            for bad in ({'match': 'none', 'add': ''}, {'match': 'all'}):
                with self.assertRaises(Exception):
                    measure('q1', 1, 'x', bad)
        self.assertEqual({n for n in set(os.listdir(os.environ.get('TEMP', self.d))) - before if n.startswith('mcl-evaluation-')}, set())

    def test_an_arm_that_the_engine_refuses_is_an_invalid_run_and_not_a_zero(self):
        folder = self.planned(small('search-auto', variant={'arm': 'none', 'parameters': {'match': 'none', 'add': ''}})); runs.run(folder)
        bad = [r for r in runs.load(folder)[1] if r['arm'] == 'none']
        self.assertEqual({(r['valid'], r['reason'], r['value'], r['detail']) for r in bad}, {(False, 'EVALUATOR_ERROR', None, 'InvalidArgument')})
        self.assertEqual(analysis.analyze(folder)['reason'], 'UNPLANNED_INVALID')

    def test_the_same_search_twice_shows_no_difference(self):
        a = {'match': 'auto', 'add': ''}
        folder = self.planned(small('search-auto', baseline={'arm': 'a', 'parameters': a}, variant={'arm': 'b', 'parameters': a})); runs.run(folder); r = analysis.analyze(folder)
        self.assertEqual((r['verdict'], r['identical_arms'], r['units_equal'], r['subject'], r['origin'], r['data']), ('NO_DIFFERENCE_SHOWN', True, 20, None, 'RUN_BY_MCL', 'synthetic'))
        self.assertTrue(runs.reproduce(folder)['reproduced'])


class Controls(Case):
    def test_every_example_is_a_valid_plan(self):
        for name, spec in examples.SPECS.items():
            with self.subTest(name=name):
                p = plans.make(spec); self.assertEqual((p['experiment'], p['fixture_by_same_author'], p['conditions']['commit']), (name, 'YES', 'UNKNOWN'))

    def test_the_controls_give_the_answer_that_is_known(self):
        for effect, said in ((0.0, 'NO_DIFFERENCE_SHOWN'), (0.2, 'BETTER'), (-0.2, 'WORSE')):
            with self.subTest(effect=effect):
                folder = self.planned(noise(effect), f'e{effect}'); runs.run(folder); r = analysis.analyze(folder)
                self.assertEqual((r['verdict'], r['identical_arms'], r['data']), (said, effect == 0, 'simulated'))


if __name__ == '__main__':
    unittest.main(verbosity=1)
