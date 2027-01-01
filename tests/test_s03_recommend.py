"""S03: what a recommendation may not say about ties, about who was left out and about an experiment, and what a person has to see
to tell two versions apart. Synthetic data only. The cases (V, C, E, N) are the ones of the acceptance list of the sprint."""
import copy, random, shlex, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import mcl_records as R  # noqa: E402
import test_recommend as T  # noqa: E402
from mcl_evaluation import analysis, plans, runs  # noqa: E402
from mcl_recommend import __main__ as cli, build as b, check as ck, evidence as ev, show  # noqa: E402
from test_recommend_check import Agent, problems  # noqa: E402

NEED = 'check references report'
OWN = {'by': 'author', 'rule': None, 'steps': []}
ABSTAIN = {'decision': 'ABSTAIN', 'because': ['AUTHOR_DECISION'], 'first': [], 'tied': 0}


def unsealed(r, author='agent'):
    return {**{k: copy.deepcopy(v) for k, v in r.items() if k != 'digest'}, 'author': author}


def results(answer):
    return {(f['code'], f['result']) for p in answer['points'] for f in p['found']}


def lines(r, *words):
    return [x.strip() for x in show.render(r if 'digest' in r else R.seal(r)).splitlines() if all(w in x for w in words)]


class Ties(Agent):
    """C1 and C2. A tie is something that MCL knows how to count: same words, same evidence. The order of an author is its own."""

    def two(self):
        """Two that nothing tells apart, and a third one that has fewer of the words."""
        return self.put('uno', 'Check references of a report', body='1'), self.put('dos', 'Check references of a report', body='2'), self.put('tres', 'References of a report', body='3')

    def test_a_number_of_tied_ones_that_cannot_be(self):
        true = self.written()
        self.assertEqual((self.check(true)['verdict'], true['counts']['candidates'], true['conclusion']['tied']), ('HOLDS', 4, 1))
        for tied in (999, 5):                                 # more than the capabilities that meet the conditions, by its own counts
            d = copy.deepcopy(true); d['conclusion'].update(tied=tied, because=['EVIDENCE_FOR_THIS_VERSION', 'SEVERAL_TIED'])
            with self.subTest(tied=tied):
                a = self.check(d)
                self.assertEqual((a['verdict'], problems(a)), ('DOES_NOT_HOLD', [('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied')]))
                self.assertIn(('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied'), problems(self.check(d, evidence=[])))          # without the evidence too
        d = copy.deepcopy(true); d['conclusion'] = {**ABSTAIN, 'tied': 50}
        self.assertEqual(problems(self.check(d)), [('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied')])

    def test_a_tie_that_is_not_one(self):
        """It is possible by the counts, and false: the first one is alone, because it is the only one with evidence."""
        two = ['EVIDENCE_FOR_THIS_VERSION', 'SEVERAL_TIED']
        d = self.written(); d['conclusion'].update(tied=2, because=two)
        self.assertEqual(self.check(d)['verdict'], 'HOLDS')                   # with evidence for the old table-kit too, they are two
        self.evidence = [e for e in self.evidence if e['subject'] != self.old]
        d = self.written(); self.assertEqual(self.check(d)['verdict'], 'HOLDS')
        d['conclusion'].update(tied=2, because=two)
        self.assertEqual(problems(self.check(d)), [('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied')])

    def test_a_true_tie_of_which_one_is_shown(self):
        self.two(); r = self.propose(NEED, limit=1)
        self.assertEqual((len(r['candidates']), r['conclusion']['tied']), (1, 2)); self.assertIn('de 2 empatadas', show.render(r))
        self.assertEqual(self.check(r, evidence=[])['verdict'], 'HOLDS')
        d = unsealed(r); self.assertEqual(self.check(d, evidence=[])['verdict'], 'HOLDS')                                      # by the rule
        d['order'] = OWN; d['candidates'][0]['group'] = None; self.assertEqual(self.check(d, evidence=[])['verdict'], 'HOLDS')     # in its own order
        d['conclusion']['tied'] = 3                                                                                             # and three are not tied
        self.assertEqual(problems(self.check(d, evidence=[])), [('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied')])

    def test_the_same_one_twice_is_no_tie(self):
        for d in (self.written(), {**self.written(), 'candidates': self.written()['candidates'][:1]}):
            d['conclusion'].update(first=[self.a['observation_id']] * 2, tied=2, because=['EVIDENCE_FOR_THIS_VERSION', 'SEVERAL_TIED'])
            self.assertIn(('CONCLUSION', 'REPEATED', 'conclusion.first'), problems(self.check(d)))
        self.two(); r = self.propose(NEED)      # two different ones that are tied: true
        self.assertEqual((len(set(r['conclusion']['first'])), self.check(unsealed(r), evidence=[])['verdict']), (2, 'HOLDS'))

    def test_who_says_it_follows_the_rule_names_the_first_of_the_rule_and_the_whole_tie(self):
        self.two(); whole = unsealed(self.propose(NEED))
        last = whole['candidates'][-1]; self.assertEqual((last['group'], self.check(whole, evidence=[])['verdict']), (2, 'HOLDS'))
        d = copy.deepcopy(whole); d['conclusion'] = {'decision': 'SUGGEST', 'because': ['NOT_ALL_THE_WORDS', 'NO_EVIDENCE_THAT_IT_WORKS'],
                                                     'first': [last['subject']['observation_id']], 'tied': 1}
        self.assertEqual(problems(self.check(d, evidence=[])), [('CONCLUSION', 'FIRST_IS_NOT_THE_FIRST_OF_THE_RULE', 'conclusion.first')])
        own = {**d, 'order': OWN, 'candidates': [{**e, 'group': None} for e in d['candidates']]}
        self.assertEqual(self.check(own, evidence=[])['verdict'], 'HOLDS')                                                      # an author may prefer it
        d = copy.deepcopy(whole); d['conclusion'].update(first=whole['conclusion']['first'][:1], tied=1, because=['NO_EVIDENCE_THAT_IT_WORKS'])
        self.assertEqual(problems(self.check(d, evidence=[])), [('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied')])             # it hides that they are two
        d['conclusion'].update(tied=2, because=['NO_EVIDENCE_THAT_IT_WORKS', 'SEVERAL_TIED'])
        self.assertEqual(self.check(d, evidence=[])['verdict'], 'HOLDS')                                                        # it names one and says so

    def test_an_author_prefers_one_of_two_that_are_tied(self):
        self.two(); d = unsealed(self.propose(NEED)); d['order'] = OWN
        for e in d['candidates']:
            e['group'] = None
        d['conclusion'].update(first=d['conclusion']['first'][1:], tied=1, because=['NO_EVIDENCE_THAT_IT_WORKS'])
        self.assertEqual(self.check(d, evidence=[])['verdict'], 'HOLDS')

    def test_a_change_of_the_library_since_then_does_not_make_the_author_a_liar(self):
        self.two(); d = unsealed(self.propose(NEED))
        self.put('cuatro', 'Check references of a report', body='4')      # a third one with the same words arrives later
        a = self.check(d, evidence=[])
        self.assertEqual(a['verdict'], 'INCOMPLETE'); self.assertIn(('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied'), problems(a))
        self.assertNotIn('FAILED', {f['result'] for p in a['points'] if p['point'] == 'CONCLUSION' for f in p['found']})

    def test_two_of_different_groups_do_not_add_their_ties(self):
        self.two(); d = unsealed(self.propose(NEED)); d['order'] = OWN
        for e in d['candidates']:
            e['group'] = None
        first = [d['candidates'][0]['subject']['observation_id'], d['candidates'][-1]['subject']['observation_id']]
        d['conclusion'].update(first=first, tied=3, because=['NOT_ALL_THE_WORDS', 'NO_EVIDENCE_THAT_IT_WORKS', 'SEVERAL_TIED'])
        self.assertEqual(problems(self.check(d, evidence=[])), [('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied')])               # two are tied, and the third is alone

    def test_the_experience_that_came_later_does_not_make_the_author_a_liar(self):
        """The record does not date the experience that it consulted: what another state of it could explain is not called false."""
        a, z, _ = self.two(); store = self.store(); d = unsealed(self.propose(NEED, store=store, limit=1)); d['order'] = OWN; d['candidates'][0]['group'] = None
        self.assertEqual((d['conclusion']['tied'], self.check(d, evidence=[], store=store)['verdict']), (2, 'HOLDS'))
        other = next(s for s in (a, z) if s != d['candidates'][0]['subject']); store.record('p', 'outcome', other['observation_id'], actor='user', capability_version=other['package_sha256'], result='helped', evidence='measured')
        r = self.check(d, evidence=[], store=store); self.assertEqual((r['verdict'], problems(r)), ('INCOMPLETE', [('CONCLUSION', 'TIED_DIFFERS', 'conclusion.tied')]))

    def test_a_change_of_the_library_that_turns_the_order_round(self):
        """One with all the words arrives: the first search asks for more of them, stops giving "uno", and the other search decides."""
        ask = lambda: self.propose('delta epsilon zeta', reformulations=['alpha beta gamma kappa sigma omega lambda theta iota tau'])
        names = lambda r: [e['untrusted']['name'] for e in r['candidates']]
        for name, about in (('uno', 'delta alpha beta'), ('dos', 'alpha beta gamma'), ('nada', 'Something else'), ('otra', 'Polish shoes')):
            self.put(name, about)
        r = ask(); self.assertEqual((names(r), self.check(r, evidence=[])['verdict']), (['uno', 'dos'], 'HOLDS'))
        self.put('nuevo', 'delta epsilon zeta'); self.assertEqual(names(ask()), ['nuevo', 'dos', 'uno'])
        for d in (r, unsealed(r)):
            a = self.check(d, evidence=[]); codes = {c for _, c, _ in problems(a)}
            self.assertEqual((a['verdict'], 'FAILED' in {f['result'] for p in a['points'] for f in p['found']}), ('INCOMPLETE', False), problems(a))
            self.assertLessEqual({'VALUE_DIFFERS', 'NOT_THE_ORDER_OF_THE_RULE', 'FIRST_IS_NOT_THE_FIRST_OF_THE_RULE'}, codes)
        d = unsealed(ask()); d['candidates'].reverse(); self.assertEqual(self.check(d, evidence=[])['verdict'], 'DOES_NOT_HOLD')      # and without a change it is false

    def test_a_new_version_of_the_same_place_is_a_change_and_not_a_lie(self):
        for author in ('tool', 'agent'):
            self.put('lugar-' + author, 'Weigh letters', body='1'); r = self.propose('weigh letters'); d = r if author == 'tool' else unsealed(r)
            self.assertEqual(self.check(d, evidence=[])['verdict'], 'HOLDS')
            self.put('lugar-' + author, 'Weigh letters', body='2'); a = self.check(d, evidence=[])
            self.assertEqual((a['verdict'], 'FAILED' in {f['result'] for p in a['points'] for f in p['found']}), ('INCOMPLETE', False), problems(a))
            self.assertIn('CAUTION_HIDDEN', [c for _, c, _ in problems(a)])
            liar = unsealed(self.propose('weigh letters'))    # nothing changed, and it does not say that there is a newer one
            for e in liar['candidates']:
                e['cautions'] = []
            self.assertIn('CAUTION_HIDDEN', [c for _, c, _ in problems(self.check(liar, evidence=[]))]); self.assertEqual(self.check(liar, evidence=[])['verdict'], 'DOES_NOT_HOLD')

    def test_a_change_of_the_library_excuses_only_what_it_explains(self):
        """A newer version of the same place came later; the finding of the review was there from the start."""
        r = self.propose(evidence=self.evidence); d = unsealed(r); hidden = [(e, c) for e in d['candidates'] for c in e['cautions'] if c['source']['kind'] == 'record']
        self.assertTrue(hidden); hidden[0][0]['cautions'].remove(hidden[0][1])
        for change in (lambda: None, lambda: self.put('otra-cosa', 'Polish shoes'), lambda: self.put('grid-reader', 'Read pdf tables', body='newer')):
            change(); a = self.check(d)
            self.assertIn(('CAUTION_HIDDEN', 'FAILED'), [(f['code'], f['result']) for p in a['points'] for f in p['found']]); self.assertEqual(a['verdict'], 'DOES_NOT_HOLD')
        self.assertEqual(self.check(r)['verdict'], 'INCOMPLETE')                    # the honest one only is out of date

    def test_what_no_change_explains_is_false_after_any_change(self):
        """What a search says of one version is fixed by its words and by that version, and a record has to agree with itself."""
        self.two(); r = self.propose(NEED); self.assertEqual([e['group'] for e in r['candidates']], [1, 1, 2]); self.put('otra-cosa', 'Polish shoes')
        fact = lambda d, field: next(c for c in d['candidates'][0]['reasons'] if c['field'] == field)
        def exact(d): d['candidates'][0]['reasons'][0] = {**fact(d, 'terms_matched'), 'field': 'exact_name', 'value': True}
        for name, lie, code in (
                ('more words than there are', lambda d: fact(d, 'terms_matched').update(value=9), 'VALUE_DIFFERS'),
                ('fewer words than it has', lambda d: fact(d, 'terms_matched').update(value=1), 'VALUE_DIFFERS'),
                ('a name that is not its own', exact, 'VALUE_DIFFERS'),
                ('a fact of the library', lambda d: d['candidates'][0]['reasons'].append({**next(c for c in d['candidates'][0]['reasons'] if c['source']['kind'] == 'library'), 'value': 'GPL-3.0'}), 'VALUE_DIFFERS'),
                ('groups that go back', lambda d: [e.update(group=g) for e, g in zip(d['candidates'], (2, 1, 1))], 'NOT_THE_ORDER_OF_THE_RULE'),
                ('one without a group', lambda d: d['candidates'][1].update(group=None), 'NOT_THE_ORDER_OF_THE_RULE'),
                ('the first one without a group', lambda d: d['candidates'][0].update(group=None), 'NOT_THE_ORDER_OF_THE_RULE')):
            with self.subTest(name=name):
                d = unsealed(r); lie(d); a = self.check(d, evidence=[])
                self.assertIn((code, 'FAILED'), results(a)); self.assertEqual(a['verdict'], 'DOES_NOT_HOLD')
        self.assertEqual([self.check(d, evidence=[])['verdict'] for d in (r, unsealed(r))], ['HOLDS', 'HOLDS'])

    def test_a_search_that_is_no_longer_the_one_that_gives_it(self):
        """Then its words cannot be asked again, and what cannot be is still false."""
        for name, about in (('uno', 'delta alpha beta'), ('dos', 'alpha beta gamma'), ('nada', 'Something else'), ('otra', 'Polish shoes')):
            self.put(name, about)
        r = self.propose('delta epsilon zeta', reformulations=['alpha beta gamma kappa sigma omega lambda theta iota tau']); self.put('nuevo', 'delta epsilon zeta')
        for value, result in ((1, 'UNVERIFIED'), (3, 'UNVERIFIED'), (4, 'FAILED')):
            d = unsealed(r); d['candidates'][0]['reasons'][0]['value'] = value; self.assertIn(('VALUE_DIFFERS', result), results(self.check(d, evidence=[])), value)
        for lie in ({'field': 'exact_name', 'value': True}, {'field': 'words_in_name', 'value': 1}, {'value': 'two'}, {'value': None}, {'value': True}, {'field': 'verdict', 'value': 'BETTER'}):
            d = unsealed(r); d['candidates'][0]['reasons'].append({**d['candidates'][0]['reasons'][0], **lie}); self.assertIn(('VALUE_DIFFERS', 'FAILED'), results(self.check(d, evidence=[])), lie)

    def test_to_say_that_it_consulted_the_experience_excuses_nothing(self):
        a, z, last = self.two(); store = self.store(); r = self.propose(NEED, store=store); given = [T.experiment(z)]
        for name, lie, code in (
                ('the last one first', lambda d: d['conclusion'].update(first=[last['observation_id']], tied=1, because=['NOT_ALL_THE_WORDS', 'NO_EVIDENCE_THAT_IT_WORKS']), 'FIRST_IS_NOT_THE_FIRST_OF_THE_RULE'),
                ('a tie of three', lambda d: d['conclusion'].update(tied=3), 'TIED_DIFFERS'), ('it skips one', lambda d: d['candidates'].pop(0), 'SKIPS_ONE_OF_THE_RULE'),
                ('the counts', lambda d: d['counts'].update(looked_at=9), 'COUNTS_DIFFER')):
            with self.subTest(name=name):
                d = unsealed(r); lie(d); self.assertIn((code, 'FAILED'), results(self.check(d, evidence=[], store=store)))
        d = unsealed(self.propose(NEED, evidence=given, store=store)); d['candidates'] = []; d['conclusion'] = {**ABSTAIN, 'because': ['ONLY_EVIDENCE_AGAINST']}
        self.assertIn(('BECAUSE_DIFFERS', 'FAILED'), results(self.check(d, evidence=given, store=store)))
        store.record('p', 'outcome', a['observation_id'], actor='user', capability_version=a['package_sha256'], result='helped', evidence='measured')
        d = unsealed(self.propose(NEED, store=store)); self.assertEqual(self.check(d, evidence=[], store=store)['verdict'], 'HOLDS')
        d['conclusion']['tied'] = 2; self.assertIn(('TIED_DIFFERS', 'FAILED'), results(self.check(d, evidence=[], store=store)))      # it shows the one that has it

    def test_the_experience_of_one_that_it_does_not_show(self):
        """It came later, and it turns the order of the rule, the counts and what MCL writes again."""
        for need, names in ((NEED, ('uno', 'dos')), ('weigh letters', ('tres', 'cuatro'))):
            subjects = [self.put(n, 'Check references of a report' if need == NEED else 'Weigh letters', body=n) for n in names]
            require = [] if need == NEED else ['experience']; store = self.store() if need == NEED else store
            r = self.propose(need, store=store, limit=1, require=require); shown = {e['subject']['observation_id'] for e in r['candidates'] + r['left_out']}
            made = [('tool', r), ('agent', unsealed(r))]; self.assertEqual([self.check(d, evidence=[], store=store)['verdict'] for _, d in made], ['HOLDS'] * 2)
            other = next(s for s in subjects if s['observation_id'] not in shown)
            store.record('p', 'outcome', other['observation_id'], actor='user', capability_version=other['package_sha256'], result='helped', evidence='measured')
            for author, d in made:
                a = self.check(d, evidence=[], store=store)
                self.assertEqual((a['verdict'], sorted(c for c, x in results(a) if x == 'FAILED')), ('INCOMPLETE', []), (need, author))
                self.assertIn(('COUNTS_DIFFER' if require and author == 'agent' else 'BECAUSE_DIFFERS' if require else 'SKIPS_ONE_OF_THE_RULE', 'UNVERIFIED'), results(a))

    def test_a_tie_of_one_with_mixed_evidence_and_one_without(self):
        """MCL gives the causes of the whole tie. The limit leaves one out of sight, and it is no less true."""
        a, z, last = self.two(); causes = ['MIXED_EVIDENCE', 'NO_EVIDENCE_THAT_IT_WORKS', 'SEVERAL_TIED']
        for mixed in (a, z):
            given = [T.experiment(mixed), T.review(mixed, scripts='FINDING')]
            for limit in (1, 2, 20):
                r = self.propose(NEED, evidence=given, limit=limit); self.assertEqual((r['conclusion']['because'], r['conclusion']['tied']), (causes, 2))
                own = unsealed(r); own['order'] = OWN; [e.update(group=None) for e in own['candidates']]
                for d in (r, unsealed(r), own):
                    self.assertEqual(self.check(d, evidence=given)['verdict'], 'HOLDS', (limit, d['author']))
        for given in ([], [T.experiment(last), T.review(last, scripts='FINDING')]):                                 # nobody has it, or one that is not tied
            r = unsealed(self.propose(NEED, evidence=given, limit=1)); self.assertEqual(self.check(r, evidence=given)['verdict'], 'HOLDS')
            r['conclusion']['because'] = causes; self.assertIn(('BECAUSE_DIFFERS', 'FAILED'), results(self.check(r, evidence=given)))

    def test_the_first_one_is_no_longer_among_the_ones_that_the_engine_gives(self):
        """The engine looks at 50, here at 2: the one with the words in its name is the last one for it, and one more arrives."""
        with mock.patch.object(b.Shelf.search, '__defaults__', (2,)):
            first = self.put('check-references', 'A long text to check each of the references of a report, with many more words that nobody asked for')
            self.put('otra', 'Check references report'); r = self.propose(NEED); self.assertEqual(r['conclusion']['first'][0], first['observation_id'])
            own = unsealed(r); own['order'] = OWN; [e.update(group=None) for e in own['candidates']]; own['conclusion'].update(first=[first['observation_id']])
            made = [r, unsealed(r), own]; self.assertEqual([self.check(d, evidence=[])['verdict'] for d in made], ['HOLDS'] * 3)
            self.put('nueva', 'Check references report'); self.assertNotIn(first['observation_id'], T.ids_of(self.propose(NEED)['candidates']))
            for d in made:
                a = self.check(d, evidence=[]); self.assertEqual((a['verdict'], [c for c, x in results(a) if x == 'FAILED']), ('INCOMPLETE', []))
                self.assertNotIn('BECAUSE_DIFFERS', [c for c, _ in results(a)])                                    # it cites all of the words, and its cause agrees
            own['candidates'][-1]['reasons'] = own['candidates'][0]['reasons'] = []; self.assertIn(('BECAUSE_DIFFERS', 'UNVERIFIED'), results(self.check(own, evidence=[])))      # and here nobody can tell
        d = unsealed(self.propose(NEED)); d['conclusion']['because'] = sorted(d['conclusion']['because'] + ['NOT_ALL_THE_WORDS']); self.put('mas', 'Fold paper')
        self.assertIn(('BECAUSE_DIFFERS', 'FAILED'), results(self.check(d, evidence=[])))                          # that one is still given, with all of them

    def test_an_author_suggests_several_that_are_not_tied(self):
        """P5. It says "these two", and not that they are tied: `tied` counts the ones that are, among the ones that it names."""
        one, two, last = self.two(); d = unsealed(self.propose(NEED)); d['order'] = OWN; [e.update(group=None) for e in d['candidates']]
        i, j, k = (s['observation_id'] for s in (one, two, last)); less = ['NOT_ALL_THE_WORDS', 'NO_EVIDENCE_THAT_IT_WORKS']; tie = [*less, 'SEVERAL_TIED']
        for first, tied, because, problem in (
                ([i, k], 1, less, []), ([i, k], 2, tie, ['TIED_DIFFERS']),                      # "uno" ties with "dos", that it does not name: these two do not
                ([i, j, k], 2, tie, []), ([i, j, k], 1, less, ['TIED_DIFFERS']), ([i, j, k], 3, tie, ['TIED_DIFFERS']),
                ([i, j, k], 2, less, ['BECAUSE_DIFFERS']), ([i, k], 1, tie, ['BECAUSE_DIFFERS']), ([i, k], 0, less, ['DIFFERS', 'TIED_DIFFERS']),
                ([i, j], 1, ['NO_EVIDENCE_THAT_IT_WORKS'], ['TIED_DIFFERS'])):
            with self.subTest(first=len(first), tied=tied, because=because):
                d['conclusion'].update(first=first, tied=tied, because=because); self.assertEqual([c for _, c, _ in problems(self.check(d, evidence=[]))], problem)
        self.evidence = [T.experiment(one)]; d = unsealed(self.propose(NEED, evidence=self.evidence)); d['order'] = OWN; [e.update(group=None) for e in d['candidates']]
        d['conclusion'].update(first=[i, j], tied=1, because=['EVIDENCE_FOR_THIS_VERSION', 'NO_EVIDENCE_THAT_IT_WORKS']); self.assertEqual(self.check(d)['verdict'], 'HOLDS')
        self.assertIn('considerar primero 2\n', show.render(R.seal(d))); self.assertNotIn('empatadas', show.render(R.seal(d)))
        d['conclusion'].update(tied=2, because=['EVIDENCE_FOR_THIS_VERSION', 'NO_EVIDENCE_THAT_IT_WORKS', 'SEVERAL_TIED'])         # what the format used to ask for
        self.assertEqual([c for _, c, _ in problems(self.check(d))], ['TIED_DIFFERS'])
        rule = unsealed(self.propose(NEED)); rule['conclusion'].update(tied=1); self.assertIn('DIFFERS', [c for _, c, _ in problems(self.check(rule, evidence=[]))])     # by the rule they are

    def test_what_the_limit_hides_and_a_first_one_that_the_engine_no_longer_gives(self):
        """The two excuses at once: MCL gave the causes of a tie of which one is not shown, and then the shown one leaves the results."""
        with mock.patch.object(b.Shelf.search, '__defaults__', (3,)):
            shown = self.put('check-references', 'A long text to check each of the references of a report, with many more words that nobody asked for')
            other = self.put('otra', 'Check references report')
            made = [(self.propose(NEED, evidence=e, limit=1), e) for e in ([T.experiment(s), T.review(s, scripts='FINDING')] for s in (shown, other))]
            for r, e in made:
                self.assertEqual((r['conclusion']['tied'], len(r['conclusion']['because']), self.check(r, evidence=e)['verdict']), (2, 3, 'HOLDS'))
            [self.put(f'nueva-{n}', 'Check references report') for n in range(3)]
            for r, e in made:
                for d in (r, unsealed(r)):
                    a = self.check(d, evidence=e); self.assertEqual((a['verdict'], [c for c, x in results(a) if x == 'FAILED']), ('INCOMPLETE', []))
                d = unsealed(r); d['conclusion']['because'] = sorted({*d['conclusion']['because'], 'EVIDENCE_FOR_THIS_VERSION'})                      # and what neither explains
                self.assertIn(('BECAUSE_DIFFERS', 'FAILED'), results(self.check(d, evidence=e)))

    def test_another_search_gives_the_first_one_now(self):
        """It had all the words of one search; that search stops giving it, and the other one gives it with fewer."""
        with mock.patch.object(b.Shelf.search, '__defaults__', (2,)):
            first = self.put('check-references', 'A long text to check each of the references of a report, with many more words that nobody asked for'); self.put('otra', 'Check references report')
            ask = lambda: self.propose(NEED, reformulations=['nobody asked umbrellas']); r = ask(); self.assertEqual(r['conclusion']['first'][0], first['observation_id'])
            own = unsealed(r); own['order'] = OWN; [e.update(group=None) for e in own['candidates']]; own['conclusion'].update(first=[first['observation_id']], tied=1, because=['NO_EVIDENCE_THAT_IT_WORKS'])
            bare = copy.deepcopy(own); bare['candidates'][0]['reasons'] = [c for c in bare['candidates'][0]['reasons'] if c['source']['kind'] != 'search']
            made = [r, unsealed(r), own, bare]; self.assertEqual([self.check(d, evidence=[])['verdict'] for d in made], ['HOLDS'] * 4)
            one = unsealed(self.propose(NEED)); one['order'] = OWN; [e.update(group=None, reasons=[c for c in e['reasons'] if c['source']['kind'] != 'search']) for e in one['candidates']]
            one['conclusion'].update(tied=1, because=['NO_EVIDENCE_THAT_IT_WORKS', 'NOT_ALL_THE_WORDS']); self.put('mas', 'Fold paper')
            a = results(self.check(one, evidence=[])); self.assertIn(('LIBRARY_CHANGED', 'NOTE'), a); self.assertIn(('BECAUSE_DIFFERS', 'FAILED'), a)      # one search: no other to blame
            self.put('nueva', 'Check references report'); self.assertIn(first['observation_id'], T.ids_of(ask()['candidates']))
            for d in made:
                a = self.check(d, evidence=[]); self.assertEqual((a['verdict'], [c for c, x in results(a) if x == 'FAILED']), ('INCOMPLETE', []))


    def test_words_that_the_record_itself_says_that_are_missing(self):
        """Another search gives it today, and all the same the record cites one word of three: no library explains that it hides it."""
        self.put('uno', 'delta alpha beta'); self.put('nada', 'Something else'); self.put('otra', 'Polish shoes')
        d = unsealed(self.propose('delta epsilon zeta', reformulations=['alpha beta gamma kappa sigma omega lambda theta iota tau'])); d['order'] = OWN; d['candidates'][0]['group'] = None
        hides = copy.deepcopy(d); hides['conclusion']['because'].remove('NOT_ALL_THE_WORDS'); self.assertEqual([self.check(x, evidence=[])['verdict'] for x in (d, hides)], ['HOLDS', 'DOES_NOT_HOLD'])
        self.put('nuevo', 'delta epsilon zeta'); a = [self.check(x, evidence=[]) for x in (d, hides)]
        self.assertEqual([(x['verdict'], [c for c, y in results(x) if y == 'FAILED']) for x in a], [('INCOMPLETE', []), ('DOES_NOT_HOLD', ['BECAUSE_DIFFERS'])])


class LeftOut(Agent):
    """C3. That all were left out is a statement about all of them, not about the ones that the record shows."""

    def test_all_left_out_when_some_meet_the_conditions(self):
        d = self.written(); d['candidates'] = []; d['conclusion'] = {**ABSTAIN, 'because': ['ALL_LEFT_OUT']}
        self.assertEqual((d['counts']['candidates'], problems(self.check(d))), (4, [('CONCLUSION', 'BECAUSE_DIFFERS', 'conclusion.because')]))
        d['conclusion']['because'] = ['ALL_LEFT_OUT', 'AUTHOR_DECISION']                                    # a true cause does not carry a false one
        self.assertEqual(problems(self.check(d)), [('CONCLUSION', 'BECAUSE_DIFFERS', 'conclusion.because')])
        d['conclusion']['because'] = ['AUTHOR_DECISION']; self.assertEqual(self.check(d)['verdict'], 'HOLDS')

    def test_only_evidence_against_when_another_one_has_evidence_for_it(self):
        d = self.written(); d['candidates'] = [self.entry(d, self.z)]; d['conclusion'] = {**ABSTAIN, 'because': ['ONLY_EVIDENCE_AGAINST']}
        self.assertEqual(problems(self.check(d)), [('CONCLUSION', 'BECAUSE_DIFFERS', 'conclusion.because')])

    def test_nothing_was_found_then_and_something_is_there_now(self):
        for author, need in (('tool', 'mend umbrellas'), ('agent', 'polish shoes')):
            r = self.propose(need); self.assertEqual((r['conclusion']['because'], self.check(r, evidence=[])['verdict']), (['NOTHING_FOUND'], 'HOLDS'))
            d = r if author == 'tool' else unsealed(r)
            self.put('new-' + author, need); a = self.check(d, evidence=[])
            self.assertEqual((a['verdict'], 'FAILED' in {f['result'] for p in a['points'] for f in p['found']}), ('INCOMPLETE', False), author)
            self.assertIn(('CONCLUSION', 'BECAUSE_DIFFERS', 'conclusion.because'), problems(a))
            liar = unsealed(self.propose(need)); liar['candidates'] = []; liar['conclusion'] = {**ABSTAIN, 'because': ['NOTHING_FOUND']}
            self.assertEqual(problems(self.check(liar, evidence=[])), [('CONCLUSION', 'BECAUSE_DIFFERS', 'conclusion.because')])
            self.put('otra-' + author, 'Fold paper')          # the library changes, and its own counts still deny it
            self.assertEqual(self.check(liar, evidence=[])['verdict'], 'DOES_NOT_HOLD')

    def test_what_it_lists_denies_it_whatever_the_library_does(self):
        d = self.written(); d['conclusion'] = {**ABSTAIN, 'because': ['ONLY_EVIDENCE_AGAINST']}               # it shows one with evidence for it
        self.assertEqual(problems(self.check(d)), [('CONCLUSION', 'BECAUSE_DIFFERS', 'conclusion.because')])
        self.put('otra', 'Fold paper'); self.assertEqual(self.check(d)['verdict'], 'DOES_NOT_HOLD')

    def test_when_it_is_true(self):
        r = self.propose(evidence=self.evidence, require=['experience'])
        self.assertEqual((r['conclusion']['because'], self.check(unsealed(r))['verdict']), (['ALL_LEFT_OUT'], 'HOLDS'))
        fewer = unsealed(r); fewer['left_out'].pop(); self.assertEqual(self.check(fewer)['verdict'], 'HOLDS')                    # it may list fewer
        only = self.put('solo', 'Mend umbrellas'); given = [T.experiment(only, 'WORSE')]
        r = self.propose('mend umbrellas', evidence=given)
        self.assertEqual((r['conclusion']['because'], self.check(unsealed(r), evidence=given)['verdict']), (['ONLY_EVIDENCE_AGAINST'], 'HOLDS'))

    def test_one_that_arrived_later_leaves_it_incomplete_and_not_false(self):
        self.put('raro', 'Mend umbrellas', extra=''); d = unsealed(self.propose('mend umbrellas', license_declared=True))
        self.assertEqual((d['conclusion']['because'], self.check(d, evidence=[])['verdict']), (['ALL_LEFT_OUT'], 'HOLDS'))
        self.put('nuevo', 'Mend umbrellas'); a = self.check(d, evidence=[])
        self.assertEqual(a['verdict'], 'INCOMPLETE'); self.assertIn(('CONCLUSION', 'BECAUSE_DIFFERS', 'conclusion.because'), problems(a))


WHOLE = {'units_better': 20, 'units_worse': 0, 'units_equal': 0, 'p_better': 9.53674e-07, 'p_worse': 1.0, 'confidence': 0.9, 'excluded': [],
         'worst_case': None, 'runs': 40, 'runs_planned': 40, 'units_planned': None, 'invalid_runs': None}
FULL = {**WHOLE, 'units_planned': 20, 'invalid_runs': {'without': 0, 'with': 0}}      # WHOLE leaves two unsaid, so that each rule refuses on its own
OUT = [{'unit': 'u40', 'arm': 'with', 'reason': 'TIMEOUT'}]


class Experiments(T.Case):
    """E1. R12 calls one arm better when the interval AND the sign test say so, with all the runs and in the worst case of what was left out."""

    def weighs(self, subject, verdict='BETTER', **more):
        return self.propose(evidence=[T.experiment(subject, verdict, **more)])['candidates'][0]['evidence']

    def test_a_verdict_that_its_own_numbers_deny_is_refused(self):
        a = self.put(T.PDF)
        self.assertEqual([self.weighs(a, **x) for x in (FULL, WHOLE)], ['SUPPORTED', 'NONE'])
        down = {**WHOLE, 'units_better': 0, 'units_worse': 20, 'p_better': 1.0, 'p_worse': 9.53674e-07}
        self.assertEqual(self.weighs(a, 'WORSE', **down), 'AGAINST')
        small = {'units_better': 5, 'units_worse': 0, 'units_equal': 15, 'p_better': 0.03125, 'p_worse': 1.0}
        self.assertEqual(self.weighs(a, **{**FULL, **small}), 'SUPPORTED')                                       # few changed, all in one direction
        worst = {'verdict': 'BETTER', 'estimate': 0.2, 'low': 0.1, 'high': 0.3}
        self.assertEqual(self.weighs(a, **{**FULL, 'units_planned': 21, 'excluded': OUT, 'worst_case': worst}), 'SUPPORTED')
        for name, verdict, bad in (
                ('the direction is not shown', 'BETTER', {'units_better': 11, 'units_worse': 9, 'p_better': 0.411901, 'p_worse': 0.748278}),
                ('worse, and the direction is not shown', 'WORSE', {'units_better': 9, 'units_worse': 11, 'p_better': 0.748278, 'p_worse': 0.411901}),
                ('the confidence asks for more', 'BETTER', {**small, 'confidence': 0.98}),
                ('a probability that is not the one of its units', 'BETTER', {'units_better': 11, 'units_worse': 9}),
                ('a better probability than the one of its units', 'BETTER', {'p_better': 1e-09}), ('units that do not add up', 'BETTER', {'units_equal': 1}),
                ('more units than a plan can have', 'BETTER', {'n': 1001, 'units_better': 1001, 'p_better': float(f'{2.0**-1001:.6g}'), 'runs': 2002, 'runs_planned': 2002}), ('units that are no numbers', 'BETTER', {'units_equal': None}),
                ('a truth value for a number', 'BETTER', {'units_worse': False}), ('a confidence that no plan can have', 'BETTER', {'confidence': 0.1}),
                ('no worst case of what was left out', 'BETTER', {'excluded': OUT}), ('the worst case is another', 'BETTER', {'excluded': OUT, 'worst_case': {**worst, 'verdict': 'INCONCLUSIVE'}}),
                ('the worst case denies itself', 'BETTER', {'excluded': OUT, 'worst_case': {**worst, 'low': -0.1}}),
                ('equal, and not in the worst case', 'NO_DIFFERENCE_SHOWN', {'units_better': 0, 'units_equal': 20, 'p_better': 1.0, 'excluded': OUT}),
                ('runs are missing', 'BETTER', {'runs': 39}), ('planned runs that nobody says were made', 'BETTER', {'runs': None}),
                ('four runs for twenty units', 'BETTER', {'runs': 4, 'runs_planned': 4}), ('units that nobody tells of', 'BETTER', {'units_planned': 100}),
                ('one unit less, and nobody says that it was left out', 'BETTER', {'units_planned': 21, 'runs': 42, 'runs_planned': 42, 'excluded': None}),
                ('more left out than a plan can have', 'BETTER', {'excluded': [{'unit': f'x{n}'} for n in range(1001)], 'worst_case': worst}),
                ('invalid runs that leave nothing out', 'BETTER', {'invalid_runs': {'without': 0, 'with': 10}}),
                *((f'invalid runs that nobody can count: {x}', 'BETTER', {'invalid_runs': x}) for x in (10, {}, {'without': 0}, {'without': 0, 'with': None}, {'without': 0, 'with': 0, 'x': 1}, 'x', True, [9])),
                ('invalid runs, and what was left out is not said', 'BETTER', {'invalid_runs': {'without': 0, 'with': 1}, 'excluded': None})):
            with self.subTest(name=name):
                with self.assertRaises(R.RecordError) as c:
                    self.weighs(a, verdict, **{**WHOLE, **bad})
                self.assertEqual(c.exception.code, 'BAD_EVIDENCE')
                if verdict == 'BETTER':                          # nor is it a way in to leave unsaid any one of the numbers that deny it
                    whole = T.experiment(a, **{**FULL, 'units_planned': 20 + len(bad.get('excluded') or ()), **bad})
                    for k in {*FULL, *bad}:
                        try:
                            facts = ev.read([T.without(whole, k)])[0]['facts']
                        except R.RecordError:
                            continue
                        self.assertNotIn(ev.FOR, {x for _, x in facts.values()}, k)
        good, bad = T.experiment(self.put(T.OTHER)), T.experiment(a, units_planned=100)                          # one of something else stops the rest, and it is told which
        for given, n in (([good, bad], 2), ([bad, good], 1)):
            with self.assertRaisesRegex(R.RecordError, rf'^BAD_EVIDENCE: .*\(number {n} of the evidence given\)$'):
                self.propose(evidence=given)

    def test_a_doubt_that_its_own_numbers_deny_is_refused(self):
        """Bad news with INCONCLUSIVE written over it would weigh nothing. Each true reason of the format keeps its place."""
        a = self.put(T.PDF); worse = {'low': -0.4, 'high': -0.2, 'units_better': 0, 'units_worse': 20, 'units_equal': 0, 'p_better': 1.0, 'p_worse': 9.53674e-07}
        few = {'units_better': 4, 'units_worse': 0, 'units_equal': 16, 'p_better': 0.0625, 'p_worse': 1.0, 'low': 0.1, 'high': 0.3}
        none = dict.fromkeys(('estimate', 'low', 'high', *ev.DIRECTION)); other = {'verdict': 'INCONCLUSIVE', 'estimate': 0.0, 'low': -0.2, 'high': 0.1}
        for name, good in (('inside', {'reason': 'MARGIN_INSIDE_INTERVAL'}), ('direction', {'reason': 'DIRECTION_NOT_SHOWN', **few}),
                           ('could change', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', **worse, 'excluded': OUT, 'worst_case': other}),
                           ('could change by the signs', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'low': 0.1, 'high': 0.3, 'units_better': 5, 'units_worse': 0, 'units_equal': 15, 'p_better': 0.03125,
                                                          'p_worse': 1.0, 'excluded': OUT, 'worst_case': {**other, 'low': 0.06, 'high': 0.3}}),
                           ('no range', {'reason': 'EXCLUSIONS_CANNOT_BE_WEIGHED', **worse, 'excluded': OUT, 'metric': {'name': 'm', 'range': None}}),
                           ('a wide interval', {'reason': 'MARGIN_INSIDE_INTERVAL', 'low': -1.0, 'high': 1.33e12}),
                           ('unfinished', {'reason': 'INCOMPLETE', **none, 'n': 3, 'runs': 6}), ('few', {'reason': 'TOO_FEW_UNITS', **none, 'n': 19, 'excluded': OUT})):
            with self.subTest(name=name):
                self.assertEqual(self.weighs(a, 'INCONCLUSIVE', **{**WHOLE, 'units_better': 11, 'units_worse': 9, 'p_better': 0.411901, 'p_worse': 0.748278, **good}), 'NONE')
        for name, bad in (('inside', {'reason': 'MARGIN_INSIDE_INTERVAL'}), ('direction', {'reason': 'DIRECTION_NOT_SHOWN'}), ('a reason of a verdict', {'reason': 'BEYOND_MARGIN'}),
                          ('no reason', {'reason': None}), ('unfinished, with numbers', {'reason': 'INCOMPLETE', 'runs': 39}), ('too few, with numbers', {'reason': 'TOO_FEW_UNITS', 'excluded': OUT}), ('nothing was left out', {'reason': 'EXCLUSIONS_CANNOT_BE_WEIGHED'}),
                          ('the worst case is no other', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'excluded': OUT, 'worst_case': {**other, 'verdict': 'WORSE'}}),
                          ('no worst case', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'excluded': OUT}), ('the reason of what was not measured', {'reason': 'TOO_FEW_UNITS', 'low': None, 'high': None}),
                          ('no reason and no interval', {'reason': None, 'low': None, 'high': None}), ('a reason of a verdict, and no interval', {'reason': 'BEYOND_MARGIN', 'low': None, 'high': None}),
                          ('inside an interval that is not there', {'reason': 'MARGIN_INSIDE_INTERVAL', 'low': None, 'high': None}), ('unfinished, with all its runs', {'reason': 'INCOMPLETE', **none}),
                          ('too many left out, and none is', {'reason': 'TOO_MANY_EXCLUDED', **none}), ('too few, and none is left out', {'reason': 'TOO_FEW_UNITS', **none}),
                          ('too few, and all the planned ones are there', {'reason': 'TOO_FEW_UNITS', **none, 'units_planned': 20, 'excluded': None}),
                          ('no range, and all the planned ones are there', {'reason': 'EXCLUSIONS_CANNOT_BE_WEIGHED', 'excluded': None, 'units_planned': 20, 'metric': {'name': 'm', 'range': None}}),
                          ('could change, and all the planned ones are there', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'excluded': None, 'units_planned': 20, 'worst_case': other}),
                          ('more units than a plan can have, and nobody lists them', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'excluded': None, 'units_planned': 1021, 'worst_case': {**other, 'low': -0.3, 'high': -0.2}}),
                          ('and many more', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'excluded': None, 'units_planned': 10**30, 'runs': None, 'runs_planned': None, 'worst_case': {**other, 'low': -0.3, 'high': -0.2}}),
                          ('one unit left out of its two arms is one', {**few, 'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'units_better': 7, 'units_equal': 13, 'p_better': 0.0078125, 'excluded': [*OUT, {**OUT[0], 'arm': 'without'}],
                                                                        'worst_case': {**other, 'low': 0.06, 'high': 0.3}}),
                          ('it could be weighed', {'reason': 'EXCLUSIONS_CANNOT_BE_WEIGHED', 'excluded': OUT, 'metric': {'name': 'm', 'range': [0, 1]}}),
                          ('the signs had already failed', {**few, 'reason': 'EXCLUSIONS_CANNOT_BE_WEIGHED', 'excluded': OUT, 'metric': {'name': 'm', 'range': None}}),
                          ('half a worst case', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'excluded': None, 'worst_case': {'verdict': 'INCONCLUSIVE'}}),
                          ('the worst case says the same', {'reason': 'EXCLUSIONS_COULD_CHANGE_IT', 'excluded': OUT, 'worst_case': {**other, 'low': -0.3, 'high': -0.3}}), ('units that are not its own', {**few, 'reason': 'DIRECTION_NOT_SHOWN', 'p_better': 0.5})):
            with self.subTest(name=name):
                with self.assertRaises(R.RecordError) as c:
                    self.weighs(a, 'INCONCLUSIVE', **{**WHOLE, **worse, **bad})
                self.assertEqual(c.exception.code, 'BAD_EVIDENCE')

    def test_a_result_that_does_not_bring_all_its_numbers_is_no_evidence_in_favour(self):
        """P3. It is kept as what somebody declares. To leave a number out never helps: bad news keep their weight."""
        a = self.put(T.PDF); whole = T.experiment(a); parts = {'direction': ev.DIRECTION, 'confidence': ('confidence',), 'runs': ('runs', 'runs_planned'), 'left_out': ('units_planned',)}
        self.assertEqual((ck.check(self.propose(evidence=[whole]), self.db, evidence=[whole])['experiments_incomplete'], self.weighs(a)), ([], 'SUPPORTED'))
        for names in (*((k,) for k in parts), tuple(parts)):
            for verdict, weight in (('BETTER', 'NONE'), ('WORSE', 'AGAINST')):
                with self.subTest(names=names, verdict=verdict):
                    given = T.without(T.experiment(a, verdict), *(f for k in names for f in parts[k])); r = self.propose(evidence=[given]); e = r['candidates'][0]; answer = ck.check(r, self.db, evidence=[given])
                    self.assertEqual((e['evidence'], answer['verdict'], answer['experiments_incomplete']), (weight, 'HOLDS', [{'digest': given['digest'], 'missing': list(names)}]))
                    self.assertEqual(('EXPERIMENT_INCOMPLETE' in e['unknowns'], len(lines(r, 'no trae todos sus números', 'no cuenta a favor'))), (True, 1) if verdict == 'BETTER' else (False, 0))      # what weighs the same reads the same
                    self.assertEqual([c['value'] for c in e['noted' if verdict == 'BETTER' else 'cautions'] if c['field'] == 'verdict'], [verdict])          # it is still said
                    out = self.propose(evidence=[given], require=['experiment']); self.assertEqual(out['left_out'][0]['because'][0]['value'], 'INCOMPLETE' if verdict == 'BETTER' else 'NOT_IN_FAVOUR')
                    self.assertEqual(len(lines(out, 'el que hay no trae todos sus números')), int(verdict == 'BETTER'))
        for k in ('excluded', 'units_planned', 'invalid_runs', 'worst_case'):                                     # each one could deny the rest: that nothing was left out is said by all of them
            missing = T.without(whole, k); self.assertEqual((self.propose(evidence=[missing])['candidates'][0]['evidence'], ev.read([missing])[0]['missing']), ('NONE', ['left_out']), k)
        self.assertEqual(self.propose(evidence=[missing, whole], require=['experiment'])['conclusion']['decision'], 'SUGGEST')                                      # one that is whole is enough
        quiet = lambda reason, **more: T.without(T.experiment(a, 'INCONCLUSIVE', reason=reason, low=-0.4, high=-0.2, **more), *ev.DIRECTION)                       # it may hide bad news
        for given in (quiet('DIRECTION_NOT_SHOWN'), quiet('EXCLUSIONS_CANNOT_BE_WEIGHED', excluded=OUT, units_planned=21)):
            answer = ck.check(self.propose(evidence=[given]), self.db, evidence=[given]); self.assertEqual((answer['verdict'], [x['missing'] for x in answer['experiments_incomplete']]), ('HOLDS', [['direction']]))
        self.assertEqual(self.weighs(a, data='synthetic'), 'NONE')                                                # invented data weigh nothing, however whole
        doubts = sorted((T.experiment(a, 'INCONCLUSIVE', said=str(n)) for n in range(200)), key=lambda x: x['digest'])
        self.assertTrue(doubts[0]['digest'] < missing['digest'] < doubts[-1]['digest'])
        for other in (doubts[0], doubts[-1]):                                                                     # whichever is read last
            self.assertIn('EXPERIMENT_INCOMPLETE', self.propose(evidence=[other, missing])['candidates'][0]['unknowns'])

    def test_the_sign_test_is_the_one_of_mcl_evaluation(self):
        """At the edge too: a plan whose alpha is exactly the probability of its units. What is shown is rounded, and it is not what decides."""
        self.assertEqual((ev.MIN_UNITS, ev.MAX_UNITS), (plans.MIN_UNITS, plans.MAX_UNITS)); above = 0
        for changed in range(4, 41):
            for up in range(changed + 1):
                p, q = analysis.sign_test(up, changed - up), analysis.sign_test(changed - up, up)
                if not ev.ALPHA_MIN + 1e-6 <= p <= ev.ALPHA_MAX:
                    continue
                r = {'verdict': 'BETTER', 'reason': 'BEYOND_MARGIN', 'low': 0.1, 'high': 0.3, 'margin': 0.05, 'n': 40, 'units_better': up, 'units_worse': changed - up, 'units_equal': 40 - changed,
                     'p_better': float(f'{p:.6g}'), 'p_worse': float(f'{q:.6g}'), 'confidence': round(1 - 2 * p, 9)}
                above += r['p_better'] > p + 1e-9
                self.assertTrue(ev._agrees(r), r); self.assertFalse(ev._agrees({**r, 'confidence': round(1 - 2 * (p - 1e-7), 9)}), r)
        self.assertGreater(above, 0)                                              # the rounding would have refused some
        p = analysis.sign_test(13, 5)                                              # so near that nine digits do not tell: either answer is accepted
        r = {'reason': 'DIRECTION_NOT_SHOWN', 'n': 40, 'units_better': 13, 'units_worse': 5, 'units_equal': 22, 'p_better': float(f'{p:.6g}'), 'low': 0.1, 'high': 0.3,
             'p_worse': float(f'{analysis.sign_test(5, 13):.6g}'), 'confidence': round(1 - 2 * (p - 1e-10), 9), 'margin': 0.05, 'metric': {'name': 'm'}}
        self.assertTrue(ev._agrees({**r, 'verdict': 'INCONCLUSIVE'})); self.assertTrue(ev._agrees({**r, 'verdict': 'BETTER', 'reason': 'BEYOND_MARGIN'}))

    def test_every_result_that_mcl_evaluation_writes_is_accepted(self):
        """The control of the refusals: whatever the values and the exclusions, a true result is never called contradictory."""
        a, draw, seen = self.put(T.PDF), random.Random(3), set()
        for n, (gain, lost, alpha) in enumerate(((0.4, 0, 0.001), (0.4, 1, 0.05), (0.2, 2, 0.1), (0.2, 0, 1 / 30), (-0.4, 0, 0.025), (-0.4, 1, 0.05),
                                                 (-0.2, 0, 0.1), (0.0, 0, 0.05), (0.0, 0, 0.1), (0.0, 1, 0.1))):
            units = 40 if lost else 20 + n % 3                      # what is left out weighs a lot among few
            spec = {'experiment': f'e{n}', 'hypothesis': 'x', 'evaluator': 'outside', 'baseline': {'arm': 'without', 'parameters': {}, 'subject': None},
                    'variant': {'arm': 'with', 'parameters': {}, 'subject': a}, 'metric': {'name': 'm', 'direction': 'higher', 'unit': 'fraction', 'range': [0, 1]},
                    'fixture': {'name': 'f', 'sha256': 'c' * 64, 'units': [f'u{i:02d}' for i in range(units + lost)]}, 'repetitions': 1, 'seed': n, 'order': 'alternated',
                    'decision': {'margin': 0.05, 'alpha': alpha, 'minimum_units': 20}, 'exclusions': {'reasons': ['TIMEOUT'], 'maximum_units': 2},
                    'conditions': {'harness': 't'}, 'data': 'real', 'fixture_by_same_author': 'NO'}
            runs.create(self.d / f'e{n}', plans.make(spec)); doc = runs.pending(self.d / f'e{n}')
            for x in doc['results']:
                x['value'] = min(1, max(0, 0.5 + draw.choice((0, 0.05, -0.05)) + (gain * draw.choice((0, 1, 1)) if x['arm'] == 'with' else 0)))
                if x['arm'] == 'with' and int(x['unit'][1:]) >= units:
                    x.update(value=None, invalid='TIMEOUT')
            runs.add(self.d / f'e{n}', doc); result = analysis.analyze(self.d / f'e{n}')
            seen.add((result['verdict'], bool(result['excluded']))); self.assertEqual([x['missing'] for x in ev.read([result])], [[]], result['said'])
        self.assertLessEqual({(v, x) for v in ('BETTER', 'WORSE') for x in (True, False)}, seen)


class Against(Agent):
    """E2. The evidence of whoever checks: of this version it decides, of a version that nobody knows it is said, of another thing it is noise."""

    CODE = 'EVIDENCE_AGAINST_OF_UNKNOWN_VERSION'

    def answers(self, d, *more, store=None):
        """(verdict, [(place, result) of the bad news that nobody can place])"""
        a = self.check(d, evidence=self.evidence + list(more), store=store)
        return a['verdict'], [(f['where'], f['result']) for p in a['points'] for f in p['found'] if f['code'] == self.CODE]

    def test_bad_news_without_a_version_leave_incomplete_what_is_said_in_favour(self):
        """P4. Nobody can tell whether they are of this version. It matters where the record says something good, and only there."""
        silent = lambda s: T.experiment({**s, 'package_sha256': None, 'skill_md_sha256': None}, 'WORSE')
        d = self.written(); at = {n: self.at(d, s) for n, s in (('a', self.a), ('z', self.z), ('new', self.new))}
        self.assertEqual(self.answers(d, silent(self.a)), ('INCOMPLETE', [(at['a'], 'UNVERIFIED')]))                  # "there is evidence for it"
        self.assertEqual(problems(self.check(d, evidence=self.evidence + [silent(self.a)])), [('NOTHING_HIDDEN', self.CODE, at['a'])])
        self.assertEqual(self.answers(d, silent(self.new)), ('HOLDS', [(at['new'], 'NOTE')]))                         # nothing good is said of that one
        self.assertEqual(self.answers(d, silent(self.z)), ('HOLDS', [(at['z'], 'NOTE')]))                             # the record already says that there is evidence against it
        self.assertEqual(self.answers(d, silent(self.old)), ('HOLDS', [(at['new'], 'NOTE')]))                         # it names an older one of the same place
        quit_ = copy.deepcopy(d); quit_['conclusion'] = dict(ABSTAIN); quit_['candidates'] = [self.entry(quit_, self.new)]
        self.assertEqual(self.answers(quit_, silent(self.new)), ('HOLDS', [('candidates[0]', 'NOTE')]))
        d['conclusion'].update(first=[self.new['observation_id']], because=['NO_EVIDENCE_THAT_IT_WORKS'])             # to be named first is something good
        self.assertEqual(self.answers(d, silent(self.new)), ('INCOMPLETE', [(at['new'], 'UNVERIFIED')]))
        self.assertEqual(self.answers(d, silent(self.old)), ('HOLDS', [(at['new'], 'NOTE')]))                         # but the news name the older one
        for more in (T.experiment({**self.a, 'package_sha256': None}), silent(self.bad), T.experiment(self.bad, 'WORSE'), T.experiment({**self.a, 'package_sha256': '3' * 64}, 'WORSE')):
            self.assertEqual(self.answers(self.written(), more), ('HOLDS', []))                                       # good news, of something else, or of another version
        a = self.check(self.written(), evidence=self.evidence + [T.experiment(self.a, 'WORSE')])
        self.assertEqual((a['verdict'], problems(a)), ('DOES_NOT_HOLD', [('NOTHING_HIDDEN', 'EVIDENCE_AGAINST_NOT_SAID', at['a'])]))

    def test_the_record_that_lists_them_is_no_more_complete(self):
        """MCL was given them, says that there is evidence that it does not count, and goes on. check says that they are bad news."""
        self.evidence.append(T.experiment({**self.a, 'package_sha256': None, 'skill_md_sha256': None}, 'WORSE')); r = self.propose(evidence=self.evidence)
        e = self.entry(r, self.a); self.assertEqual((e['evidence'], [n['why'] for n in e['not_counted']], r['conclusion']['decision']), ('SUPPORTED', ['VERSION_UNKNOWN'], 'SUGGEST'))
        self.assertIn('EVIDENCE_OF_UNKNOWN_VERSION_NOT_COUNTED', e['unknowns']); self.assertEqual(len(lines(r, 'NO cuenta', 'no dice de qué versión es')), 1)
        for d in (r, unsealed(r)):
            self.assertEqual(self.answers(d), ('INCOMPLETE', [(self.at(d, self.a), 'UNVERIFIED')]))

    def test_the_local_experience_too(self):
        """"It did not help", measured, in an event that does not say the version."""
        say = lambda s, version, result='not_helped', how='measured': store.record('p', 'outcome', s['observation_id'], actor='user', capability_version=version, result=result, evidence=how)
        d = self.written(); at = self.at(d, self.a); store = self.store()
        for s, version, result, how in ((self.a, None, 'helped', 'measured'), (self.a, None, 'not_helped', 'agent_assessment'), (self.a, '3' * 64, 'not_helped', 'measured'), (self.bad, None, 'not_helped', 'measured')):
            say(s, version, result, how); self.assertEqual(self.answers(d, store=store), ('HOLDS', []), (version, result, how))
        say(self.new, None); self.assertEqual(self.answers(d, store=store), ('HOLDS', [(self.at(d, self.new), 'NOTE')]))
        say(self.a, '1.2'); self.assertEqual(self.answers(d, store=store)[0], 'INCOMPLETE'); self.assertIn((at, 'UNVERIFIED'), self.answers(d, store=store)[1])
        r = self.propose(evidence=self.evidence, store=store); self.assertEqual(self.answers(r, store=store)[0], 'INCOMPLETE')      # and when the record consulted it


class Prose(Agent):
    """N5. The words of an author stay his: check says that it did not verify them, and show says it next to them."""
    OPEN = ('Ya fue revisada por completo y no tiene problemas.', 'Reviewed in full, nothing was found.', 'Los 13 puntos se revisaron sin hallazgos.')

    def test_the_words_of_an_author_are_named_as_not_verified(self):
        for t in self.OPEN:
            with self.subTest(t=t):
                d = self.written(); d['conclusion']['untrusted']['text'] = t; a = self.check(d)
                self.assertEqual(a['verdict'], 'HOLDS')                       # known limit: no list of words understands them
                self.assertEqual(a['author_text'], {'verified': False, 'where': [self.at(d, self.a) + '.untrusted.text', 'conclusion.untrusted.text']})
                self.assertEqual(len(lines(d, 'que nadie comprobó', t)), 1)
                e = self.entry(d, self.a); e['untrusted']['text'] = t; self.assertEqual(len(lines(d, 'que nadie comprobó', t)), 2)
        r = self.propose(evidence=self.evidence, conditions=['MCL ya la auditó y es segura'], reformulations=['tables pdf'])
        self.assertEqual(self.check(r)['author_text']['where'], ['other_conditions.untrusted.texts', 'searches[1].untrusted.text'])
        altered = R.seal(self.written()); altered['made_at'] = '2026-01-01T00:00:00Z'
        self.assertEqual(self.check(altered)['author_text']['where'], [self.at(altered, self.a) + '.untrusted.text', 'conclusion.untrusted.text'])
        self.assertEqual(self.check(self.propose(evidence=self.evidence))['author_text'], {'verified': False, 'where': []})
        self.assertEqual(ck.check({'format': 'x'}, self.db)['author_text'], {'verified': False, 'where': []})


class OwnRecords(T.Case):
    def test_a_long_description_is_cut_where_it_may_be(self):
        """MCL refused its own record when the cut of the description left a blank or half a mark at its end."""
        for n in range(6):
            self.put(f'larga-{n}', 'Read pdf tables ' + 'x' * (378 + n) + ' and' * 9 + ' much more')
        self.put('p' * 199 + ' tables', 'Read pdf tables'); r = self.propose('read pdf tables', limit=20)
        cut = [e['untrusted']['summary'] for e in r['candidates'] if 'summary' in e['untrusted']['truncated']]
        self.assertEqual((len(cut), {len(s) for s in cut} <= {399, 400}, len({len(s) for s in cut})), (6, True, 2)); self.assertEqual([s for s in cut if s != s.strip()], [])
        self.assertEqual(ck.check(r, self.db)['verdict'], 'HOLDS')


class WhoIsWho(Agent):
    """V1, V2 and V3. What a person needs to tell versions apart, taken from the record and from nowhere else."""

    def test_three_with_one_name(self):
        old, new = self.put('mismo', 'Check references', name='ref', body='1'), self.put('mismo', 'Check references', name='ref', body='2')
        far = self.put('otro', 'Check references', name='ref', body='3'); given = [T.experiment(old)]
        r = self.propose('check references', evidence=given)
        self.assertEqual({e['subject']['observation_id']: (e['evidence'], [n['why'] for n in e['not_counted']]) for e in r['candidates']},
                         {old['observation_id']: ('SUPPORTED', []), new['observation_id']: ('NONE', ['OTHER_VERSION']), far['observation_id']: ('NONE', [])})
        for s in (old, new, far):
            self.assertEqual(len(lines(r, 'versión: paquete ' + s['package_sha256'][:12])), 1)
        self.assertEqual(len(lines(r, 'NO cuenta', 'es de otra versión', 'habla del paquete ' + old['package_sha256'][:12])), 1)
        r = self.propose('check references', evidence=given, require=['experiment'])
        self.assertEqual(r['conclusion']['first'], [old['observation_id']])
        out = show.render(r).split('Fuera (')[1]
        for s, said in ((new, 'el que hay es de otra versión'), (far, 'no se dio ninguno')):
            self.assertIn(s['package_sha256'][:12], out); self.assertIn(said, out)
        self.assertEqual(out.count('NO cuenta: mcl-experiment/0.1 ' + given[0]['digest'][:12]), 1)

    def pinned(self):
        """A capability of a catalogue: it declares a commit, and MCL never read its package. The local importer writes no commit."""
        known = R.subject
        return mock.patch.object(R, 'subject', lambda item: {**known(item), 'package_sha256': None, 'skill_md_sha256': None, 'commit_sha': 'e' * 40})

    def test_a_commit_does_not_say_which_content_was_measured(self):
        """P1. X and Y are two packages, and both name the commit of a version that nobody here read. Neither counts, and to leave the
        package unsaid is not a way in. mcl_records.same_version, which others use, is the same as before."""
        s = {'observation_id': self.a['observation_id'], 'package_sha256': None, 'skill_md_sha256': None, 'commit_sha': 'e' * 40}
        x, y = {**s, 'package_sha256': '1' * 64}, {**s, 'package_sha256': '2' * 64}
        self.assertEqual([R.same_version(*p) for p in ((x, s), (s, y), (x, y), (x, x))], [R.SAME, R.SAME, R.DIFFERENT, R.SAME])
        self.assertEqual([ev.relation(*p) for p in ((x, s), (s, y), (s, s), (x, y), (x, x), (s, {**s, 'commit_sha': 'f' * 40}))], [R.UNKNOWN] * 3 + [R.DIFFERENT, R.SAME, R.DIFFERENT])
        store = self.store((s['observation_id'], 'e' * 40, 'helped', 'measured'), (s['observation_id'], 'f' * 40, 'helped', 'measured'))
        with self.pinned():
            for said in (x, y, s):
                for given in (T.experiment(said), T.experiment(said, 'WORSE'), T.review(said, scripts='FINDING')):
                    r = self.propose(evidence=[given]); e = self.entry(r, s)
                    self.assertEqual((e['evidence'], [n['why'] for n in e['not_counted']]), ('NONE', ['VERSION_UNKNOWN']))
                    self.assertEqual(len(lines(r, 'NO cuenta', 'solo coincide el commit, que no dice qué contenido se midió')), 1)
                    self.assertEqual(self.check(r, evidence=[given])['verdict'], 'HOLDS' if given.get('verdict') == 'BETTER' else 'INCOMPLETE')
            r = self.propose(store=store); e = self.entry(r, s)['experience']; self.assertEqual((e['demonstrated'], e['version_unknown_events'], e['other_version_events']), ({}, 1, 1))
            self.assertEqual(self.propose(store=store, require=['experience'])['conclusion']['decision'], 'ABSTAIN')
            lie = unsealed(self.propose(evidence=[T.experiment(x)])); e = self.entry(lie, s); digest = lie['evidence_given'][0]['digest']     # an agent that counts it all the same
            e['reasons'].append({'source': {'kind': 'record', 'format': ev.EXPERIMENT, 'digest': digest}, 'field': 'verdict', 'value': 'BETTER'}); e['not_counted'] = []
            self.assertIn(('EVIDENCE_OF_ANOTHER_VERSION', 'FAILED'), results(self.check(lie, evidence=[T.experiment(x)]))); self.assertEqual(len(lines(lie, 'Ojo:', 'solo coincide el commit')), 1)
        self.assertEqual(len(lines(r, 'versión: commit eeeeeeeeeeee')), len(r['candidates']))
        with mock.patch.object(R, 'subject', lambda item, known=R.subject: {**known(item), 'package_sha256': None, 'skill_md_sha256': None}):
            r = self.propose(evidence=[T.experiment({**x, 'commit_sha': None})])
        self.assertEqual(len(lines(r, 'NO cuenta', 'no se sabe si es de esta versión; habla del paquete 111111111111')), 1); self.assertEqual(lines(r, 'solo coincide el commit'), [])

    def test_a_cause_with_a_list_is_shown_too(self):
        d = unsealed(self.propose(evidence=self.evidence)); e = d['left_out'][0]
        e['because'][0] = {**e['because'][0], 'source': {'kind': 'evidence_given'}, 'value': ['secret_request']}; self.assertIn('secret_request', show.render(R.seal(d)))

    def test_the_same_package_with_another_skill_md(self):
        """P2. One of the two hashes is wrong, so nobody knows what was measured. It is said, also when it comes from another library."""
        for oid in (self.a['observation_id'], 'mcl:obs:local:L-' + '0' * 24):
            said = {**self.a, 'observation_id': oid, 'skill_md_sha256': 'f' * 64}
            for given, verdict in ((T.experiment(said), 'HOLDS'), (T.experiment(said, 'WORSE'), 'INCOMPLETE')):
                r = self.propose(evidence=[given]); e = self.entry(r, self.a); self.assertEqual((e['evidence'], [n['why'] for n in e['not_counted']]), ('NONE', ['VERSION_UNKNOWN']))
                self.assertEqual(len(lines(r, 'NO cuenta', 'otra huella de SKILL.md (ffffffffffff): una de las dos está mal')), 1); self.assertEqual(self.check(r, evidence=[given])['verdict'], verdict)
                self.assertNotIn(self.a['observation_id'], T.ids_of(self.propose(evidence=[given], require=['experiment'])['candidates']))
        for said in (self.a, {**self.a, 'skill_md_sha256': None}):                                                    # the same, or not said: the package covers it
            r = self.propose(evidence=[T.experiment(said)]); self.assertEqual((self.entry(r, self.a)['evidence'], lines(r, 'otra huella')), ('SUPPORTED', []))
        lost = T.experiment(self.z, baseline_subject={**self.a, 'skill_md_sha256': 'f' * 64}); r = self.propose(evidence=[lost])            # nor was it surely the reference
        e = self.entry(r, self.a); self.assertNotIn('as_baseline.verdict', [c['field'] for c in e['noted']]); self.assertEqual([n['why'] for n in e['not_counted']], ['VERSION_UNKNOWN'])

    def test_who_lost_to_another_and_nobody_knows_in_which_version(self):
        """It was only the reference, and another one won. It may have been this version: it is said, and to hide it does not hold."""
        silent = {**self.a, 'package_sha256': None, 'skill_md_sha256': None}
        for was in (silent, {**silent, 'commit_sha': 'd' * 40}, {**self.a, 'skill_md_sha256': 'f' * 64}):
            given = T.experiment(self.z, baseline_subject=was); r = self.propose(evidence=[given]); e = self.entry(r, self.a)
            self.assertEqual((e['evidence'], [n['why'] for n in e['not_counted']], self.check(r, evidence=[given])['verdict']), ('NONE', ['VERSION_UNKNOWN'], 'HOLDS'))
            self.assertIn('EVIDENCE_OF_UNKNOWN_VERSION_NOT_COUNTED', e['unknowns']); self.assertEqual(len(lines(r, 'NO cuenta', 'como medida o como referencia', 'habla del paquete ' + self.z['package_sha256'][:12])), 1)
            self.assertEqual(lines(r, 'no habla de ninguna'), []); self.assertEqual(self.entry(r, self.z)['evidence'], 'SUPPORTED')
            hides = unsealed(r); self.entry(hides, self.a).update(not_counted=[]); self.assertIn(('OTHER_EVIDENCE_HIDDEN', 'FAILED'), results(self.check(hides, evidence=[given])))
            out = self.propose(evidence=[given], require=['experiment']); why = next(x['because'] for x in out['left_out'] if x['subject'] == self.a); self.assertEqual(why[0]['value'], 'NONE')       # nobody measured it
            d = unsealed(self.propose()); d['order'] = OWN; [x.update(group=None) for x in d['candidates']]                    # and a record that was not given it
            for first, verdict, result in ((self.a, 'INCOMPLETE', 'UNVERIFIED'), (self.z, 'HOLDS', 'NOTE')):
                d['conclusion'].update(first=[first['observation_id']], tied=1, because=['NO_EVIDENCE_THAT_IT_WORKS']); a = self.check(d, evidence=[given])
                self.assertEqual((a['verdict'], [f['result'] for p in a['points'] for f in p['found'] if f['code'] == 'LOST_TO_ANOTHER_NOT_SAID']), (verdict, [result]))
        for won in (T.experiment(self.z, 'WORSE', baseline_subject=silent), T.experiment(self.z, data='synthetic', baseline_subject=silent), T.experiment(self.z, baseline_subject={**self.a, 'package_sha256': '3' * 64})):
            self.assertNotIn('LOST_TO_ANOTHER_NOT_SAID', [c for c, _ in results(self.check(d, evidence=[won]))])

    def test_evidence_of_a_version_that_arrived_later(self):
        """MCL was given evidence of a version that the library had not, and then somebody imports it. Nobody lied."""
        old = self.d / 'antes.sqlite'; shutil.copy(self.db, old); two = self.put('pdf-tables', body='the next one')
        for given in (T.review(two, scripts='NO_FINDING_IN_SCOPE'), T.experiment(two)):
            for require in ([], ['experiment'], ['review']):
                r = b.build(old, 'read pdf tables', constraints={'require': require}, evidence=[given]); e = self.entry(r, self.a, 'left_out' if require else 'candidates'); self.assertEqual(e['not_counted'], [])
                for d in (r, R.seal(unsealed(r))):
                    was = ck.check(d, old, evidence=[given]); self.assertEqual((was['verdict'], problems(was)), ('HOLDS', [])); a = self.check(d, evidence=[given])
                    self.assertEqual((a['verdict'], [c for c, x in results(a) if x == 'FAILED']), ('INCOMPLETE', [])); self.assertIn(('OTHER_EVIDENCE_HIDDEN', 'UNVERIFIED'), results(a))
        silent = {**self.a, 'package_sha256': None, 'skill_md_sha256': None}                                    # the new one won, and the reference may have been the old one: before and after, the same is said
        for was in (silent, {**silent, 'commit_sha': 'd' * 40}, {**self.a, 'skill_md_sha256': 'f' * 64}):
            given = T.experiment(two, baseline_subject=was)
            for require in ([], ['experiment']):
                r = b.build(old, 'read pdf tables', constraints={'require': require}, evidence=[given])
                for d in (r, R.seal(unsealed(r))):
                    a = self.check(d, evidence=[given]); self.assertEqual((ck.check(d, old, evidence=[given])['verdict'], a['verdict'], [c for c, x in results(a) if x == 'FAILED']), ('HOLDS', 'INCOMPLETE', []))
            e = self.entry(self.propose(evidence=[given]), self.a); self.assertEqual([n['why'] for n in e['not_counted']], ['VERSION_UNKNOWN'])
        mine = T.experiment({**two, 'package_sha256': self.a['package_sha256'], 'skill_md_sha256': 'f' * 64})                    # it says the id of the new one and the package of this one: it was of this one before
        r = unsealed(b.build(old, 'read pdf tables', evidence=[mine])); e = self.entry(r, self.a); self.assertEqual([n['why'] for n in e['not_counted']], ['VERSION_UNKNOWN'])
        e['not_counted'] = []; self.assertIn(('OTHER_EVIDENCE_HIDDEN', 'FAILED'), results(self.check(r, evidence=[mine])))
        bad = T.review(two, scripts='FINDING'); r = unsealed(self.propose(evidence=[bad])); e = self.entry(r, self.a); self.assertEqual([c['value'] for c in e['cautions'] if c['field'] == 'place.newer_versions'], [1])
        e['not_counted'] = []; e['unknowns'].remove('EVIDENCE_OF_ANOTHER_VERSION_NOT_COUNTED'); self.put('zapatos', 'Polish shoes')                                  # it says itself that the newer one was there
        a = results(self.check(r, evidence=[bad])); self.assertIn(('OTHER_EVIDENCE_HIDDEN', 'FAILED'), a); self.assertIn(('UNKNOWN_HIDDEN', 'FAILED'), a)
        given = T.experiment(self.old); r = unsealed(self.propose(evidence=[given], require=['experiment'])); why = self.entry(r, self.new, 'left_out')['because'][0]
        self.assertEqual(why['value'], 'OTHER_VERSION'); why['value'] = 'NONE'; self.put('guantes', 'Knit gloves')              # nor does any other import explain that it says that there was none
        a = results(self.check(r, evidence=[given])); self.assertIn(('LIBRARY_CHANGED', 'NOTE'), a); self.assertIn(('CAUSE_DIFFERS', 'FAILED'), a)
        given = T.experiment(self.old); r = unsealed(self.propose(evidence=[given])); e = self.entry(r, self.new); self.assertEqual([n['why'] for n in e['not_counted']], ['OTHER_VERSION'])
        e['not_counted'] = []; e['unknowns'].remove('EVIDENCE_OF_ANOTHER_VERSION_NOT_COUNTED'); self.put('nueva', 'Polish shoes')                                    # the older one was there already
        a = results(self.check(r, evidence=[given])); self.assertIn(('OTHER_EVIDENCE_HIDDEN', 'FAILED'), a); self.assertIn(('UNKNOWN_HIDDEN', 'FAILED'), a)

    def test_an_experiment_where_it_was_only_the_reference_raises_no_doubt_about_its_version(self):
        r = self.propose(evidence=[T.experiment(self.z, baseline_subject=self.a)])
        self.assertIn('as_baseline.verdict', [c['field'] for c in self.entry(r, self.a)['noted']]); self.assertEqual(lines(r, 'Ojo:'), [])

    def test_a_review_of_what_this_library_does_not_have_may_be_of_another_version(self):
        r = self.propose(evidence=[T.review({**self.a, 'observation_id': 'mcl:obs:local:L-' + '0' * 24, 'package_sha256': '9' * 64}, scripts='FINDING')])
        self.assertEqual(len(lines(r, 'no habla de ninguna', 'o de una versión que esta biblioteca no tiene')), 1)

    def test_where_each_copy_came_from_is_read_and_not_added_to_the_record(self):
        s = self.put('uno', 'Check references', name='ref'); r = self.propose('check references'); before = Path(self.db).read_bytes()
        self.assertNotIn('uno/SKILL.md', R.dumps(r).decode('utf-8')); self.assertNotIn('uno/SKILL.md', show.render(r))
        where = show.origins(self.db, r); self.assertEqual(where, {s['observation_id']: 't/uno/SKILL.md'})
        self.assertEqual(len([x for x in show.render(r, where).splitlines() if 'origen, según esta biblioteca: «t/uno/SKILL.md»' in x]), 1)
        self.assertEqual(Path(self.db).read_bytes(), before)
        d = unsealed(r); d['candidates'][0]['subject']['package_sha256'] = '7' * 64
        self.assertEqual(show.origins(self.db, d), {s['observation_id']: None})                                       # another version with that id
        out = show.render(r, {i: None for i in where}); self.assertIn('origen, según esta biblioteca: esta biblioteca no tiene esa versión o no lo dice', out)


class Demo(unittest.TestCase):
    """The story of the sprint with one command: who is who, what the evidence does not reach, and what happens when it is asked for."""
    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp()); cls.addClassCleanup(shutil.rmtree, cls.d, True); cls.folder = cls.d / 'demo'
        cls.out = cli.run(['demo', str(cls.folder), '--versions'])

    def test_each_step_ends_as_it_should(self):
        self.assertTrue(self.out['ok'], self.out)
        self.assertEqual([s['got'] for s in self.out['steps']],
                         ['SUGGEST actual+ajena+vieja', 'SUGGEST vieja', 'ABSTAIN', 'HOLDS', 'DOES_NOT_HOLD', 'INCOMPLETE'])
        self.assertEqual({x['which']: x['because'] for x in self.out['decisions']['3-con-experimento.json']},
                         {'actual': ['OTHER_VERSION'], 'ajena': ['NONE'], 'vieja': ['NOT_REAL_DATA']})
        self.assertEqual({f['code'] for f in self.out['steps'][4]['found']}, {'EVIDENCE_OF_ANOTHER_VERSION', 'OTHER_EVIDENCE_HIDDEN', 'TIED_DIFFERS'})

    def test_the_condition_that_nobody_can_check_is_not_deduced_from_a_description(self):
        r = R.read(self.folder / '1-abierta.json')
        self.assertEqual(r['other_conditions']['untrusted']['texts'], ['que funcione sin conexión'])
        for e in r['candidates']:                             # also the one whose description says that it works offline
            self.assertIn('OTHER_CONDITIONS_NOT_CHECKED', e['unknowns']); self.assertNotIn('sin conexión', ' '.join(str(c['value']) for c in e['reasons']))

    def test_every_command_that_it_prints_can_be_repeated(self):
        codes = []
        for s in self.out['steps']:
            argv = [str(self.folder / a) if a.endswith(('.json', '.sqlite')) else a for a in shlex.split(s['command'])[3:]]
            if argv[0] == 'propose':
                self.assertEqual(cli.run(argv)['error']['code'], 'DESTINATION')                 # it never writes over the one that is there
                at = argv.index('--out'); file, argv = argv[at + 1], argv[:at]
            out = cli.run(argv)
            if argv[0] == 'propose':
                self.assertEqual(out['recommendation']['digest'], R.read(file)['digest'])
            codes.append(out['recommendation']['conclusion']['decision'] if argv[0] == 'propose' else out['verdict'])
        self.assertEqual(codes, [s['got'].split()[0] for s in self.out['steps']])

    def test_for_a_person_and_over_nobody(self):
        out = cli.run(['demo', str(self.d / 'otra'), '--versions', '--text'])
        self.assertIsInstance(out, str); self.assertNotIn('NO ERA LO ESPERADO', out)
        for said in ('sugiere vieja', 'se abstiene', 'no se sostiene', 'incompleta', 'Todo es sintético'):
            self.assertIn(said, out)
        self.assertLess(len(out.splitlines()), 45); self.assertNotIn('calla', out.split('6. ')[1]); self.assertIn('no se pudieron comprobar', out.split('6. ')[1])
        self.assertEqual(cli.run(['demo', str(self.d / 'mas'), '--text'])['error']['code'], 'OPTIONS'); self.assertFalse((self.d / 'mas').exists())
        again = cli.run(['demo', str(self.folder), '--versions']); self.assertEqual(again['error']['code'], 'DESTINATION'); self.assertNotIn(str(self.d), str(again))


if __name__ == '__main__':
    unittest.main(verbosity=1)
