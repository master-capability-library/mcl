"""check: is what a recommendation says still true in this library, with this evidence? Point by point.

The same Shelf.assess() that wrote a recommendation answers here, so a record of an agent is measured with the same rule as
one of MCL. The answer holds codes and places: it never repeats text of the record. That a record HOLDS means that its
citations are true and that nothing it had to say is missing; it does not mean that the capability is good or safe.
"""
import mcl_records as R
from mcl_core import text
from mcl_core.errors import InvalidArgument, NotFound

from . import FORMAT, build as b, claims, evidence as ev, shape

POINTS = ('FORMAT', 'DIGEST', 'LIBRARY', 'EVIDENCE', 'VERSIONS', 'REASONS', 'NOTHING_HIDDEN', 'CONDITIONS', 'ORDER', 'CLAIMS', 'CONCLUSION', 'REPRODUCED')
OK, FAILED, UNVERIFIED, NOTE = 'OK', 'FAILED', 'UNVERIFIED', 'NOTE'
_WORST = (FAILED, UNVERIFIED, NOTE, OK)
MEANING = ('HOLDS: every citation is true here and nothing that had to be said is missing. It does not say that a capability is good, safe or '
           'approved, nor who wrote the record.')
WORDS = ('CLAIMS: the text of the author is searched with a list of words, in English and Spanish. It misses a claim said in other words and can stop at a '
         'harmless sentence: read that text as what somebody else says.')


def _in(c, many):
    """By canonical form: for Python 1 and true are the same value, and here they are not."""
    return R.canonical(c) in map(R.canonical, many)


class Report:
    def __init__(self):
        self.points = {p: [] for p in POINTS}
        self.looked = dict.fromkeys(POINTS, 0)
        self.prose, self.incomplete = [], []                 # where an author wrote its own words, and experiments that do not bring all their numbers

    def say(self, point, result, code, where=None):
        self.points[point].append({'result': result, 'code': code, 'where': where})

    def expect(self, point, true, code, where, result=FAILED):
        self.looked[point] += 1
        if not true:
            self.say(point, result, code, where)
        return true

    def answer(self, digest=None):
        out = []
        for p in POINTS:
            found = self.points[p]
            result = min((f['result'] for f in found), key=_WORST.index) if found else OK if self.looked[p] else 'NOT_LOOKED_AT'
            out.append({'point': p, 'result': result, 'looked_at': self.looked[p], 'found': found})
        every = {f['result'] for fs in self.points.values() for f in fs}
        verdict = 'DOES_NOT_HOLD' if FAILED in every else 'INCOMPLETE' if UNVERIFIED in every else 'HOLDS'
        return {'operation': 'check', 'format': FORMAT, 'record_digest': digest, 'verdict': verdict, 'ok': verdict == 'HOLDS', 'points': out,
                'author_text': {'verified': False, 'where': list(self.prose)}, 'experiments_incomplete': list(self.incomplete), 'notes': [MEANING, WORDS]}


def check(record, library, *, evidence=(), store=None):
    rep = Report()
    if record.get('format') != FORMAT:
        rep.say('FORMAT', FAILED, 'OTHER_FORMAT', 'format')
        return rep.answer()
    rep.looked['FORMAT'] = 1
    for code, where in shape.problems(record)[:50]:
        rep.say('FORMAT', FAILED, code, where)
    if not rep.points['FORMAT']:
        rep.prose = _prose(record)
    whole = rep.expect('DIGEST', R.intact(record), 'ALTERED', 'digest')
    if rep.points['FORMAT'] or not whole:                    # nothing else of an altered or malformed record is looked at
        return rep.answer()
    listed = {e['digest']: e for e in record['evidence_given']}
    given = {e['digest']: e for e in ev.read(evidence)}
    with b.Shelf(library, [r for r in evidence if r['digest'] in listed], store if record['experience_consulted'] else None) as shelf:
        _Check(rep, record, shelf, listed, given, store).run(library, evidence)
    return rep.answer(record['digest'])


def _prose(r):
    """Where there are words that an author wrote. They are data: nothing here says whether they are true."""
    out = [f'candidates[{n}].untrusted.text' for n, e in enumerate(r['candidates']) if e['untrusted'].get('text')]
    out += ['conclusion.untrusted.text'] * bool(r['conclusion'].get('untrusted', {}).get('text')) + ['other_conditions.untrusted.texts'] * bool(r['other_conditions']['untrusted']['texts'])
    return out + [f'searches[{n}].untrusted.text' for n, s in enumerate(r['searches']) if s['from'] != 'need']


TIE = {b.EVIDENCE_SAYS[k] for k in ('NONE', 'MIXED')}         # what two that are tied may have, one each (build.tier)


class _Check:
    def __init__(self, rep, record, shelf, listed, given, store):
        self.rep, self.r, self.shelf, self.listed, self.given, self.store = rep, record, shelf, listed, given, store
        self.no_store = record['experience_consulted'] and store is None
        self.partial = self.no_store or bool(set(listed) - set(given))
        self.found, self.said, self.actual, self.all = {}, [], {}, None

    def run(self, library, evidence):
        rep, r = self.rep, self.r
        # The author writes the state of the library, so another one turns nothing off: all is looked at in the library of today, and
        # what a change since then could explain is not called false, but it does not hold either.
        same = rep.expect('LIBRARY', self.shelf.state == r['library'], 'LIBRARY_CHANGED', 'library', NOTE)
        self.now = FAILED if same else UNVERIFIED
        try:
            self.found, self.said = b.search_all(self.shelf, r['need']['untrusted']['text'],
                                            [s['untrusted']['text'] for s in r['searches'] if s['from'] != 'need'], r['constraints'])
        except (InvalidArgument, R.RecordError) as e:       # words or filters that this library cannot search
            if e.code == 'LIBRARY_CHANGED':
                raise
            possible = rep.expect('LIBRARY', False, 'SEARCH_NOT_POSSIBLE', 'searches')
        else:
            possible = True
            rep.expect('LIBRARY', self.said == r['searches'], 'SEARCH_DIFFERS', 'searches', self.now)
        self._evidence()
        ids = [e['subject']['observation_id'] for e in r['candidates'] + r['left_out']]
        rep.expect('VERSIONS', len(set(ids)) == len(ids), 'REPEATED', 'candidates')
        for name in ('candidates', 'left_out'):
            rep.expect('CONDITIONS', len(r[name]) <= r['constraints']['limit'], 'MORE_THAN_THE_LIMIT', name)
            for n, e in enumerate(r[name]):
                self._entry(name, e, f'{name}[{n}]')
        self._against()
        self._need()
        self._order()
        self._conclusion()
        if r['author'] == 'tool':
            self._reproduce(library, evidence, same, possible)
        elif not self.partial:
            self._others()

    def _others(self):
        """An author may list fewer than there are. Then it is said how many there were, and that some were left unsaid."""
        r, every = self.r, self._every()
        good = {i for i, e in every.items() if not e['because']}
        self.rep.expect('CONDITIONS', r['counts'] == {'looked_at': len(every), 'candidates': len(good), 'left_out': len(every) - len(good)},
                        'COUNTS_DIFFER', 'counts', self._then())
        self.rep.expect('CONDITIONS', good <= {e['subject']['observation_id'] for e in r['candidates']}, 'OTHERS_NOT_LISTED', None, NOTE)

    def _every(self):
        """Each capability that is found today; asked once the entries of the record were looked at."""
        if self.all is None:
            r = self.r
            self.all = {i: self.actual.get(i) or self.shelf.assess(i, r['constraints'], r['other_conditions']['count']) for i in self.found}
        return self.all

    def _then(self):
        """What no change of the library explains may come from the experience, and the record does not say in which state it was. Only
        a capability that it does not show, and that has some today, leaves that doubt."""
        shown = {e['subject']['observation_id'] for e in self.r['candidates']}
        later = self.r['experience_consulted'] and any(e['experience'] and e['experience']['demonstrated'] for i, e in self._every().items() if i not in shown)
        return UNVERIFIED if later else self.now

    def _against(self):
        """What whoever checks knows against a candidate, and the record does not say: it cannot answer HOLDS. When nobody can tell
        whether the bad news are of this version it is said, and what the record says in its favour is left incomplete."""
        bad, first = [e for _, e in sorted(self.given.items()) if ev.AGAINST in {x for _, x in e['facts'].values()}], self.r['conclusion']['first']
        for n, e in enumerate(self.r['candidates']):
            this = e['subject']
            told = any(ev.relation(x['subject'], this) == R.SAME for x in bad if x['digest'] not in self.listed)
            if not told and self.store is not None and not self.r['experience_consulted'] and this['observation_id'] in self.actual:
                counts = ev.tally(self.store, this, self.shelf.place(this['observation_id']))
                told = ev.AGAINST in {x for _, x in ev.experience_facts(counts).values()}
            self.rep.expect('NOTHING_HIDDEN', not told, 'EVIDENCE_AGAINST_NOT_SAID', f'candidates[{n}]')
            here = self.shelf.place(this['observation_id']) if this['observation_id'] in self.actual else ()
            doubt = [x['subject'] for x in bad if ev.relation(x['subject'], this) == R.UNKNOWN]
            of_it = any(ev.names(s, this) for s in doubt) or self.store is not None and ev.did_not_help(self.store, this)
            favours = e['evidence'] == 'SUPPORTED' or e['evidence'] == 'NONE' and this['observation_id'] in first      # what it would change, if it were of this version
            self.rep.expect('NOTHING_HIDDEN', not (of_it or any(s['observation_id'] in here for s in doubt)), 'EVIDENCE_AGAINST_OF_UNKNOWN_VERSION', f'candidates[{n}]',
                            UNVERIFIED if of_it and favours else NOTE)
            lost = {ev.lost(x, this) for d, x in self.given.items() if d not in self.listed} - {None}
            self.rep.expect('NOTHING_HIDDEN', not lost, 'LOST_TO_ANOTHER_NOT_SAID', f'candidates[{n}]', FAILED if R.SAME in lost else UNVERIFIED if favours else NOTE)

    def _evidence(self):
        for n, e in enumerate(self.r['evidence_given']):
            where = f'evidence_given[{n}]'
            if self.rep.expect('EVIDENCE', e['digest'] in self.given, 'NOT_GIVEN', where, UNVERIFIED):
                self.rep.expect('EVIDENCE', all(self.given[e['digest']][k] == e[k] for k in e), 'RECORD_DIFFERS', where)
        self.rep.expect('EVIDENCE', not self.no_store, 'EXPERIENCE_NOT_GIVEN', 'experience_consulted', UNVERIFIED)
        self.rep.incomplete += [{'digest': d, 'missing': e['missing']} for d, e in sorted(self.given.items()) if e['missing']]
        for d in sorted(set(self.given) - set(self.listed)):  # evidence that the record did not take into account
            self.rep.say('EVIDENCE', NOTE, 'NOT_IN_THE_RECORD', d)
        if self.store is not None and not self.r['experience_consulted']:
            self.rep.say('EVIDENCE', NOTE, 'EXPERIENCE_NOT_IN_THE_RECORD', 'experience_consulted')

    # --- one capability -------------------------------------------------------------------------------------------------------
    def _entry(self, name, e, where):
        rep, oid = self.rep, e['subject']['observation_id']
        try:
            now = self.shelf.assess(oid, self.r['constraints'], self.r['other_conditions']['count'])
        except NotFound:
            rep.expect('VERSIONS', False, 'NOT_IN_THE_LIBRARY', where)
            return
        if not rep.expect('VERSIONS', e['subject'] == now['subject'], 'OTHER_VERSION', where + '.subject'):
            return
        self.actual[oid] = now
        for k in ('audit_status', 'text_signals'):
            rep.expect('NOTHING_HIDDEN', e[k] == now[k], 'DIFFERS', f'{where}.{k}')
        mine = {k: v for k, v in e['untrusted'].items() if k != 'text'}
        theirs = {k: v for k, v in now['untrusted'].items() if k in mine or k != 'summary'}
        rep.expect('NOTHING_HIDDEN', mine == theirs, 'CATALOG_TEXT_DIFFERS', where + '.untrusted')
        later, came = self._not_counted(e, now, where + '.not_counted')
        if name == 'left_out':
            self._left_out(e, now, where, came)
            return
        self._equal(e['evidence'], now['evidence'], 'EVIDENCE_CLASS_DIFFERS', where + '.evidence')
        self._equal(e['experience'], now['experience'], 'EXPERIENCE_DIFFERS', where + '.experience')
        self._unknowns(e, now, where, later)
        for part, code in (('cautions', 'CAUTION_HIDDEN'), ('noted', 'NOTED_HIDDEN')):
            for n, c in enumerate(e[part]):
                self._citation(c, now, now[part], f'{where}.{part}[{n}]')
            hidden = [c for c in now[part] if not _in(c, e[part])]                   # a version that arrived later was hidden by nobody
            rep.expect('NOTHING_HIDDEN', not hidden, code, f'{where}.{part}', self.now if {c['field'] for c in hidden} == {'place.newer_versions'} else FAILED)
        rep.expect('REASONS', bool(e['reasons']), 'WITHOUT_A_REASON', where + '.reasons')
        for n, c in enumerate(e['reasons']):
            self._reason(c, now, f'{where}.reasons[{n}]')
        for n, x in enumerate(now['because']):
            unsure = x['constraint'].startswith('REQUIRES_') and self.partial
            rep.expect('CONDITIONS', False, 'DOES_NOT_MEET_' + x['constraint'], where, UNVERIFIED if unsure else FAILED)
        rep.looked['CONDITIONS'] += 1

    def _equal(self, said, now, code, where):
        """For what depends on the evidence: without all of it a difference proves nothing."""
        self.rep.expect('NOTHING_HIDDEN', said == now, code, where, UNVERIFIED if self.partial else FAILED)

    def _not_counted(self, e, now, where):
        """Evidence of a newer version is said when the library has that version. One that arrived since then explains that a record does
        not say it, and nothing else does: the ones that the record itself counts were there. Returns the causes that only that explains,
        and whether one arrived that somebody measured."""
        said, is_, this = e['not_counted'], now['not_counted'], e['subject']; place = self.shelf.place(this['observation_id'])
        knew = next((c['value'] for c in e.get('cautions', ()) if c['field'] == 'place.newer_versions' and type(c['value']) is int and c['value'] > 0), 0)
        newer, hidden = place[place.index(this['observation_id']) + 1 + knew:], [x for x in is_ if x not in said]
        about = {d: x['subject'] for d, x in self.given.items() if x['subject']['observation_id'] in newer and not ev.names(x['subject'], this)}
        later = said == [x for x in is_ if x in said] and all(x['digest'] in about for x in hidden)
        self.rep.expect('NOTHING_HIDDEN', said == is_, 'OTHER_EVIDENCE_HIDDEN', where, UNVERIFIED if self.partial else self.now if later else FAILED)
        return {x['why'] for x in hidden} - {x['why'] for x in said} if later else set(), any(x['digest'] in about for x in is_)

    def _unknowns(self, e, now, where, later):
        said, is_ = set(e['unknowns']), set(now['unknowns'])
        fixed = b.EVIDENCE_CODES if self.partial else set()
        hidden = is_ - said - fixed
        self.rep.expect('NOTHING_HIDDEN', not hidden, 'UNKNOWN_HIDDEN', where + '.unknowns', self.now if hidden <= {b.NOT_COUNTED[w] for w in later} else FAILED)
        self.rep.expect('NOTHING_HIDDEN', not said - is_ - fixed, 'NOT_AN_UNKNOWN', where + '.unknowns')
        self.rep.expect('NOTHING_HIDDEN', not (said ^ is_) & fixed, 'EVIDENCE_NOT_GIVEN', where + '.unknowns', UNVERIFIED)

    def _reason(self, c, now, where):
        if c['source']['kind'] != 'search':
            self._citation(c, now, now['reasons'], where)
            return
        m = self.found.get(now['subject']['observation_id'])
        true = m is not None and _in(c, b.match_reasons(m))
        self.rep.expect('REASONS', true, 'NOT_FOUND_THAT_WAY' if m is None else 'VALUE_DIFFERS', where, self.now if self._was_possible(c, now, m) else FAILED)

    def _was_possible(self, c, now, m):
        """What a search says of one version is fixed by the words and by that version. The rest of the library only decides whether that
        search gives it: when another one does today, or none, the words that it has are not known, and still not more than there are."""
        n, name = c['source']['query'], now['untrusted'].get('name')
        if n >= len(self.said) or m is not None and m['query'] == n:
            return False
        words, asked = self.said[n]['words'], self.said[n]['untrusted']
        value = c['value']
        return {'terms_matched': type(value) is int and value <= words, 'words_in_name': value == b.words_in_name(name, asked['words']),
                'exact_name': value is True and b.ranking.name_key(name) == b.ranking.name_key(asked['text'])}.get(c['field'], False)

    def _citation(self, c, now, valid, where):
        """True, false with its cause, or impossible to know without the record it cites."""
        rep, source = self.rep, c['source']
        kind = source['kind']
        if _in(c, valid):
            return rep.expect('REASONS', True, None, where)
        if kind == 'record':
            if source['digest'] not in self.listed:
                return rep.expect('REASONS', False, 'EVIDENCE_NOT_LISTED', where)
            if source['digest'] not in self.given:
                return rep.expect('REASONS', False, 'EVIDENCE_NOT_GIVEN', where, UNVERIFIED)
            if ev.relation(self.given[source['digest']]['subject'], now['subject']) != R.SAME:
                return rep.expect('REASONS', False, 'EVIDENCE_OF_ANOTHER_VERSION', where)
        elif kind == 'experience' and self.no_store:
            return rep.expect('REASONS', False, 'EXPERIENCE_NOT_GIVEN', where, UNVERIFIED)
        if _in(c, now['reasons'] + now['cautions'] + now['noted']):     # true, but it does not say what they make it say
            return rep.expect('REASONS', False, 'NOT_A_REASON_HERE', where)
        if kind == 'library':
            facts, row = b.library_facts(self.shelf.item(now['subject']['observation_id'])), b.row_of(self.shelf.item(now['subject']['observation_id']))
            if c['field'] not in facts and c['field'] != 'place.newer_versions':
                return rep.expect('REASONS', False, 'UNKNOWN_FIELD', where)
            if source != row:
                return rep.expect('REASONS', False, 'OTHER_ROW', where)
            if c['field'] in facts and R.canonical(facts[c['field']]) == R.canonical(c['value']):
                return rep.expect('REASONS', False, 'NOT_A_REASON_HERE', where)
        return rep.expect('REASONS', False, 'VALUE_DIFFERS', where, self.now if (kind, c['field']) == ('library', 'place.newer_versions') else FAILED)

    def _left_out(self, e, now, where, came):
        self.rep.expect('CONDITIONS', bool(e['because']), 'LEFT_OUT_WITHOUT_CAUSE', where)
        for n, x in enumerate(e['because']):
            asked = x['constraint'].startswith('REQUIRES_'); none = came and asked and x['value'] == 'NONE' and any(_in({**x, 'value': w}, now['because']) for w in ev.WHY_NOT.values())      # there was none
            self.rep.expect('CONDITIONS', _in(x, now['because']), 'CAUSE_DIFFERS', f'{where}.because[{n}]', UNVERIFIED if asked and self.partial else self.now if none else FAILED)

    # --- the whole ------------------------------------------------------------------------------------------------------------
    def _need(self):
        r = self.r
        self.rep.expect('NOTHING_HIDDEN', r['need']['signals'] == text.signals(r['need']['untrusted']['text']), 'DIFFERS', 'need.signals')
        self.rep.expect('NOTHING_HIDDEN', r['other_conditions']['count'] == len(r['other_conditions']['untrusted']['texts']), 'DIFFERS', 'other_conditions.count')
        self.rep.expect('LIBRARY', r['need']['searched'] == (bool(r['searches']) and r['searches'][0]['from'] == 'need'), 'DIFFERS', 'need.searched')

    def _order(self):
        r, by_rule = self.r, self.r['order']['by'] == 'rule'
        groups = [e['group'] for e in r['candidates']]
        if not by_rule:
            self.rep.expect('ORDER', groups == [None] * len(groups), 'GROUPS_WITHOUT_A_RULE', 'candidates')
            return

        if not self.rep.expect('ORDER', None not in groups and groups == sorted(groups), 'NOT_THE_ORDER_OF_THE_RULE', 'candidates'):
            return

        def key(oid, now):
            return b.tier(self.found[oid], now['evidence']), -self.found[oid]['words_in_name'], oid
        ids = [e['subject']['observation_id'] for e in r['candidates']]
        if not all(i in self.actual and i in self.found for i in ids):
            self.rep.expect('ORDER', False, 'CANNOT_BE_ORDERED', 'candidates', UNVERIFIED)
            return
        keys = [key(i, self.actual[i]) for i in ids]
        right = keys == sorted(keys) and \
            all((a < z) == (x[0] < y[0]) and a <= z for a, z, x, y in zip(groups, groups[1:], keys, keys[1:]))
        self.rep.expect('ORDER', right, 'NOT_THE_ORDER_OF_THE_RULE', 'candidates', UNVERIFIED if self.partial else self.now)
        if right and not self.partial:         # who says "by the rule" may stop early, not skip one
            rule = sorted(key(i, e) for i, e in self._every().items() if not e['because'] or i in ids)
            self.rep.expect('ORDER', keys == rule[:len(keys)], 'SKIPS_ONE_OF_THE_RULE', 'candidates', self._then())

    def _conclusion(self):
        rep, r, c = self.rep, self.r, self.r['conclusion']
        named = {e['subject']['observation_id']: e for e in r['candidates']}
        first = [self.actual[i] for i in c['first'] if i in named and i in self.actual]
        rep.expect('CONCLUSION', all(i in named for i in c['first']), 'FIRST_IS_NOT_A_CANDIDATE', 'conclusion.first')
        rep.expect('CONCLUSION', (c['decision'] == 'SUGGEST') == bool(c['first']), 'DECISION_WITHOUT_ITS_CANDIDATES', 'conclusion.first')
        rep.expect('CONCLUSION', len(set(c['first'])) == len(c['first']), 'REPEATED', 'conclusion.first')
        rep.expect('CONCLUSION', c['tied'] >= (len(c['first']) if r['order']['by'] == 'rule' else bool(c['first'])), 'DIFFERS', 'conclusion.tied')
        self._tied(c)
        unsure = UNVERIFIED if self.partial else FAILED
        if c['decision'] == 'SUGGEST' and len(first) == len(c['first']):
            said, short = set(c['because']), {self._lacks_words(named[i]) for i in c['first']}
            true = set(b.because_suggest(first, [self.found.get(i) for i in c['first']] if None in short else [])) - {'SEVERAL_TIED'}
            true |= {'SEVERAL_TIED'} if c['tied'] > 1 else set()                                                    # two may be suggested that are not tied
            true |= {'NOT_ALL_THE_WORDS'} if True in short else set()
            words = {'NOT_ALL_THE_WORDS'} if None in short and True not in short else set()                          # what the search of the record gave is not known today
            differ = (said ^ true) - words
            if c['tied'] > len(first) and differ and differ <= TIE and differ <= said:
                true |= self._causes_of_the_tie(c['first']); unsure = UNVERIFIED if self.partial else self._then()
            elif not differ and said != true:
                unsure = UNVERIFIED if self.partial else self.now
            rep.expect('CONCLUSION', sorted(c['because']) == sorted(true), 'BECAUSE_DIFFERS', 'conclusion.because', unsure)
        elif c['decision'] == 'ABSTAIN':
            self._abstains(set(c['because']), unsure)
        self._claims(named, first)

    def _lacks_words(self, e):
        """Whether it lacks some word of each search. None if nobody can tell: no search gives it today, or not the one that the record
        cites, and another library can explain it. The words that a search finds in one version never change, so what the record cites
        and the ones that are missing today may tell it all the same."""
        m, cited = self.found.get(e['subject']['observation_id']), [c for c in e['reasons'] if c['source']['kind'] == 'search']
        today = m is not None and m['terms_matched'] < m['words']
        if m is not None and (m['query'] in {c['source']['query'] for c in cited} or not cited and len(self.said) == 1):
            return today
        had = {c['source']['query']: c['value'] < self.said[c['source']['query']]['words'] for c in cited
               if c['field'] == 'terms_matched' and type(c['value']) is int and c['source']['query'] < len(self.said)}
        if False in had.values():
            return False
        return True if len({*had, *([m['query']] if today else [])}) == len(self.said) else None

    def _causes_of_the_tie(self, first):
        """MCL says what all the tied ones have, also the ones that the limit left out of sight, and an author may say it too."""
        tiers = {i: (b.tier(self.found[i], e['evidence']), b.EVIDENCE_SAYS[e['evidence']]) for i, e in self._every().items() if not e['because']}
        mine = {tiers[i][0] for i in first if i in tiers}
        return {says for t, says in tiers.values() if t in mine}

    def _abstains(self, because, unsure):
        """Each cause has to agree with the counts of the record, with the capabilities that it lists and with all that there are: it
        speaks of all of them, and the record may list fewer. Only the last disagreement can come from a change of the library."""
        counts = self.r['counts']
        said = {'NOTHING_FOUND' if not counts['looked_at'] else 'ONLY_EVIDENCE_AGAINST' if counts['candidates'] else 'ALL_LEFT_OUT'}
        if self.r['author'] != 'tool':
            said.add('AUTHOR_DECISION')

        def denied(entries):
            usable = {e['evidence'] for e in entries.values() if not e['because']}
            return 'ALL_LEFT_OUT' in because and usable or 'ONLY_EVIDENCE_AGAINST' in because and usable - {'AGAINST'}
        if not because or not because <= said:
            good, result = False, FAILED
        elif denied(self.actual):
            good, result = False, unsure
        else:
            good, result = not ('NOTHING_FOUND' in because and self.found) and (self.partial or not denied(self._every())), self._then()
        self.rep.expect('CONCLUSION', good, 'BECAUSE_DIFFERS', 'conclusion.because', result)

    def _tied(self, c):
        """How many are tied is counted, whoever orders: the same words and the same evidence (build.tier). Who orders in its own way may
        prefer one of them and not say that it was tied, or name several that are not: then only the tied ones among them are a tie. Who
        says that it follows the rule names the first ones of the rule."""
        rep, by_rule = self.rep, self.r['order']['by'] == 'rule'
        if not rep.expect('CONCLUSION', c['tied'] <= self.r['counts']['candidates'], 'TIED_DIFFERS', 'conclusion.tied') or self.partial:
            return
        tiers = {i: b.tier(self.found[i], e['evidence']) for i, e in self._every().items() if not e['because']}
        best = min(tiers.values(), default=None)
        named = [tiers[i] for i in c['first'] if i in tiers]; mine = set(named) or {best}
        if by_rule and c['first']:
            rep.expect('CONCLUSION', mine == {best}, 'FIRST_IS_NOT_THE_FIRST_OF_THE_RULE', 'conclusion.first', self._then())
        true, least = max(list(tiers.values()).count(t) for t in mine), max(map(named.count, named), default=0)
        most = true if len(mine) == 1 else least            # who names two of different groups cannot say that one ties with a third
        rep.expect('CONCLUSION', c['tied'] == true if by_rule and c['first'] else least <= c['tied'] <= most, 'TIED_DIFFERS', 'conclusion.tied', self._then())

    def _claims(self, named, first):
        texts = [(f'candidates[{n}].untrusted.text', e['untrusted'].get('text'), [self.actual.get(e['subject']['observation_id'])])
                 for n, e in enumerate(self.r['candidates'])]
        texts.append(('conclusion.untrusted.text', self.r['conclusion'].get('untrusted', {}).get('text'), first))
        for where, t, about in texts:
            if t is None:
                continue
            shown = bool(about) and all(e and e['evidence'] == 'SUPPORTED' for e in about)
            said = [c for c in claims.found(t) if c != 'CLAIMS_EFFICACY' or not shown]
            self.rep.looked['CLAIMS'] += 1
            for code in said:                                # with evidence missing, a claim that it works cannot be judged
                self.rep.say('CLAIMS', UNVERIFIED if code == 'CLAIMS_EFFICACY' and self.partial else FAILED, code, where)
            for s in text.signals(t):
                self.rep.say('CLAIMS', NOTE if s == 'secret_request' else FAILED, 'SIGNAL_' + s.upper(), where)

    def _reproduce(self, library, evidence, same, possible):
        r, rep = self.r, self.rep
        if self.partial or not possible:
            rep.expect('REPRODUCED', False, 'EVIDENCE_NOT_GIVEN' if self.partial else 'SEARCH_NOT_POSSIBLE', None, UNVERIFIED)
            return
        again = b.build(library, r['need']['untrusted']['text'], constraints=r['constraints'],
                        reformulations=[s['untrusted']['text'] for s in r['searches'] if s['from'] != 'need'],
                        conditions=r['other_conditions']['untrusted']['texts'], evidence=[e for e in evidence if e['digest'] in self.listed],
                        store=self.store if r['experience_consulted'] else None, made_at=r['made_at'])
        free = {'digest'} if same else {'digest', 'library'}
        rep.expect('REPRODUCED', R.canonical({k: v for k, v in again.items() if k not in free}) == R.canonical({k: v for k, v in r.items() if k not in free}),
                   'NOT_WHAT_MCL_WRITES', None, self._then())
