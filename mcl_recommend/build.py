"""propose: from a need to a recommendation, with rules anybody can repeat by hand.

ORDER_STEPS is the whole order. The text of a capability decides one thing only: which words of the need it contains.
Repeating them, praising itself or giving orders moves nothing, and text with injection signals is left out unless the
person accepts that signal by name.
"""
import time
from fractions import Fraction

import mcl_records as R
from mcl_core import CONTRACT_VERSION, Engine, ranking, text
from mcl_core.engine import LIMIT_MAX, QUERY_MAX_CHARS, TERMS_MAX
from mcl_core.errors import InvalidArgument
from mcl_library import exchange

from . import FORMAT, evidence as ev

ORDER = 'mcl-recommend-order/1'
ORDER_STEPS = ('EXACT_NAME_FIRST', 'MORE_WORDS_OF_THE_NEED', 'EVIDENCE_FOR_THIS_VERSION', 'MORE_WORDS_IN_THE_NAME', 'ID')
NOTICES = ('RELEVANCE_IS_NOT_QUALITY', 'NOT_FOUND_IS_NOT_ABSENCE', 'NOTHING_WAS_AUDITED', 'EVIDENCE_IS_DECLARED')
REQUIRE = ('experience', 'experiment', 'review')
SIGNALS = tuple(sorted({n for n, _ in text._SIGNALS} | {'hidden_unicode', 'control_characters'}))
NEED_MAX, REFORMULATIONS_MAX, CONDITIONS_MAX, SHOWN_MAX, NAME_MAX, SUMMARY_MAX = 1000, 2, 10, 20, 200, 400
DEFAULTS = {'kinds': None, 'domains': None, 'snapshots': None, 'license_declared': False, 'version_identified': False,
            'no_risk_signals': False, 'accept_text_signals': [], 'require': [], 'limit': 5}
_TIME = '%Y-%m-%dT%H:%M:%SZ'
PACKAGE_FIELD = 'hashes.' + R.PACKAGE
LIBRARY_FIELDS = ('kind', 'evidence.level', 'location.id', 'version.commit_sha', 'version.status', 'classification.license.status',
                  'classification.path_exists.status', 'risk.declared_signal_count', 'audit_status', PACKAGE_FIELD, 'hashes.' + R.SKILL_MD)
EVIDENCE_SAYS = {'SUPPORTED': 'EVIDENCE_FOR_THIS_VERSION', 'MIXED': 'MIXED_EVIDENCE', 'NONE': 'NO_EVIDENCE_THAT_IT_WORKS', 'AGAINST': 'EVIDENCE_AGAINST'}
_CLASS_RANK = {'SUPPORTED': 0, 'MIXED': 1, 'NONE': 1, 'AGAINST': 2}


def _refuse(code, message):
    return R.RecordError(code, message)


# --- what the library says ---------------------------------------------------------------------------------------------------

def library_facts(item):
    """{field: value} of one observation, with the same path as in mcl_get_observation. Structured fields only. The digests are
    the ones that mcl_records takes for the version, which may be fewer than the row holds."""
    c, this = item['classification'], R.subject(item)
    return {'kind': item['kind'], 'evidence.level': item['evidence']['level'], 'location.id': item['location']['id'],
            'version.commit_sha': item['version']['commit_sha'], 'version.status': item['version']['status'],
            'classification.license.status': c['license']['status'], 'classification.path_exists.status': c['path_exists']['status'],
            'risk.declared_signal_count': item['risk']['declared_signal_count'], 'audit_status': item['audit_status'],
            PACKAGE_FIELD: this['package_sha256'], 'hashes.' + R.SKILL_MD: this['skill_md_sha256']}


SPEAKS_FOR = {'classification.license.status': lambda v: v == 'DECLARED', 'version.commit_sha': bool, PACKAGE_FIELD: bool,
              'evidence.level': lambda v: v in ('E1', 'E2', 'E3', 'E4')}
SPEAKS_AGAINST = {'risk.declared_signal_count': lambda v: v > 0, 'classification.path_exists.status': lambda v: v == 'DECLARED_FALSE'}


def row_of(item):
    return {'kind': 'library', 'row_sha256': item['provenance']['row_sha256']}


def cite(source, field, value):
    return {'source': source, 'field': field, 'value': value}


class Shelf:
    """One library, open for reading, with the evidence that goes with it. Every answer must come from the same state."""

    def __init__(self, library, evidence=(), store=None):
        self.library, self.evidence, self.store = library, ev.read(evidence), store
        self.engine, self.state, self._items, self._places = Engine(library), None, {}, {}
        try:
            self._same_state(self.engine.info())
        except BaseException:
            self.engine.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.engine.close()

    def _same_state(self, answer):
        state = {'contract': answer['contract'], 'dataset_token': answer['dataset']['token'], 'schema_version': answer['dataset']['schema_version']}
        if self.state is None:
            self.state = state
        elif self.state != state:
            raise _refuse('LIBRARY_CHANGED', 'the library changed while it was being read; repeat')
        return answer

    def search(self, query, constraints, limit=LIMIT_MAX):
        c = constraints
        return self._same_state(self.engine.search(query, kinds=c['kinds'], domains=c['domains'], snapshots=c['snapshots'], match='auto', limit=limit))

    def item(self, oid):
        if oid not in self._items:
            self._items[oid] = self._same_state(self.engine.get_observation(oid))['item']
        return self._items[oid]

    def place(self, oid):
        """Ids of the versions kept at the same place of the local snapshot, oldest first; only itself in the others."""
        if oid not in self._places:
            local = oid.startswith('mcl:obs:local:')
            self._places[oid] = [v['id'] for v in exchange.versions(self.library, oid)['versions']] if local else [oid]
        return self._places[oid]

    def assess(self, oid, constraints, conditions=0):
        """Everything that can be said of one version, wherever the question comes from: propose and check share it."""
        item = self.item(oid)
        this, facts = R.subject(item), library_facts(item)
        row = row_of(item)
        reasons = [cite(row, f, facts[f]) for f in sorted(SPEAKS_FOR) if SPEAKS_FOR[f](facts[f])]
        cautions = [cite(row, f, facts[f]) for f in sorted(SPEAKS_AGAINST) if SPEAKS_AGAINST[f](facts[f])]
        newer = self.place(oid)[self.place(oid).index(oid) + 1:]
        if newer:
            cautions.append(cite(row, 'place.newer_versions', len(newer)))
        noted, bearings, had, not_counted, reviewed, looked, short = [], set(), {k: 'NONE' for k in REQUIRE}, [], False, set(), False
        place_for = {ev.FOR: reasons, ev.AGAINST: cautions, ev.NEUTRAL: noted}
        for e in self.evidence:
            relation, kind = ev.relation(e['subject'], this), ev.KINDS[e['format']]
            noted += [cite({'kind': 'record', 'format': e['format'], 'digest': e['digest']}, f, v) for f, v in ev.as_baseline(e, this)]
            if relation != R.SAME:                           # evidence of another version is said and never used
                of_it, doubt = e['subject']['observation_id'] in self.place(oid) or ev.names(e['subject'], this), ev.reference(e, this) == R.UNKNOWN
                if of_it or doubt:                           # that it may have lost says more than that the other one is another version
                    not_counted.append({'format': e['format'], 'digest': e['digest'], 'why': ev.WHY_NOT[R.UNKNOWN if doubt else relation]})
                if of_it and had[kind] == 'NONE':
                    had[kind] = ev.WHY_NOT[relation]
                continue
            source = {'kind': 'record', 'format': e['format'], 'digest': e['digest']}
            got = {b for _, b in e['facts'].values()}
            worth = _worth(kind, e, got); had[kind] = worth if had[kind] != 'YES' else 'YES'
            bearings |= got; short |= worth == 'INCOMPLETE'
            if kind == 'review':
                reviewed = True; looked |= {f.split('.')[1] for f in e['facts']}
            for f, (value, bearing) in e['facts'].items():
                place_for[bearing].append(cite(source, f, value))
        counts = None
        if self.store is not None:
            counts = ev.tally(self.store, this, self.place(oid))
            source, seen = {'kind': 'experience', 'digest': R.digest({'subject': this, 'counts': counts})}, ev.experience_facts(counts)
            for f, (value, bearing) in seen.items():
                place_for[bearing].append(cite(source, f, value))
                bearings.add(bearing)
            if counts['demonstrated'].get('helped') or counts['demonstrated'].get('partial'):
                had['experience'] = 'YES'
            elif counts['demonstrated']:
                had['experience'] = 'NOT_IN_FAVOUR'
            elif counts['declared']:
                had['experience'] = 'ONLY_DECLARED'
            elif counts['other_version_events'] or counts['version_unknown_events']:
                had['experience'] = 'OTHER_VERSION' if counts['other_version_events'] else 'VERSION_UNKNOWN'
        signals = item['untrusted']['injection_signals']
        return {'subject': this, 'evidence': _classify(bearings), 'reasons': reasons, 'cautions': cautions, 'noted': noted,
                'unknowns': _unknowns(item, this, had, counts, not_counted, reviewed and looked != set(ev.POINTS), short, conditions), 'not_counted': not_counted, 'experience': counts,
                'audit_status': item['audit_status'], 'text_signals': signals, 'untrusted': _texts(item, NAME_MAX, SUMMARY_MAX),
                'because': _excluded(constraints, item, facts, row, had, signals)}


def _worth(kind, e, bearings):
    """Whether a record of this version is what somebody asks for with --require, or the word for what it is instead."""
    if kind == 'review':
        return 'YES' if e['facts'] else 'NOTHING_LOOKED_AT'
    verdict, data = (e['facts'][f][0] for f in ('verdict', 'data'))
    return 'YES' if ev.FOR in bearings else 'NOT_REAL_DATA' if data != 'real' else 'INCOMPLETE' if verdict == 'BETTER' and e['missing'] else 'NOT_IN_FAVOUR'


def _classify(bearings):
    good, bad = ev.FOR in bearings, ev.AGAINST in bearings
    return 'MIXED' if good and bad else 'SUPPORTED' if good else 'AGAINST' if bad else 'NONE'


# Codes of `unknowns` that depend on the evidence given, not only on the library
EVIDENCE_CODES = {'NO_REVIEW_OF_THIS_VERSION', 'NO_EXPERIMENT_ON_THIS_VERSION', 'NO_DEMONSTRATED_EXPERIENCE', 'EXPERIENCE_NOT_CONSULTED',
                  'REVIEW_LEFT_POINTS_UNCHECKED', 'EXPERIMENT_WITHOUT_REAL_DATA', 'EXPERIMENT_INCOMPLETE', 'MEASURE_NOT_COMPARED_WITH_THE_NEED',
                  'EVIDENCE_OF_ANOTHER_VERSION_NOT_COUNTED', 'EVIDENCE_OF_UNKNOWN_VERSION_NOT_COUNTED'}


NOT_COUNTED = {'OTHER_VERSION': 'EVIDENCE_OF_ANOTHER_VERSION_NOT_COUNTED', 'VERSION_UNKNOWN': 'EVIDENCE_OF_UNKNOWN_VERSION_NOT_COUNTED'}


def _unknowns(item, this, had, counts, not_counted, partly, short, conditions):
    out = set(item['uncertainty']) | {'SECURITY_NOT_CHECKED', 'EFFICACY_NOT_CHECKED'}
    if not (this['package_sha256'] or this['commit_sha']):
        out.add('VERSION_NOT_IDENTIFIED')
    for kind, code in (('review', 'NO_REVIEW_OF_THIS_VERSION'), ('experiment', 'NO_EXPERIMENT_ON_THIS_VERSION')):
        if had[kind] in ('NONE', *ev.WHY_NOT.values()):
            out.add(code)
        elif kind == 'experiment':                           # it may have measured something else than what the person needs
            out.add('MEASURE_NOT_COMPARED_WITH_THE_NEED')
    if had['experiment'] == 'NOT_REAL_DATA':
        out.add('EXPERIMENT_WITHOUT_REAL_DATA')
    if short:                                                # a BETTER that weighs nothing, because it does not bring all its numbers
        out.add('EXPERIMENT_INCOMPLETE')
    if partly:
        out.add('REVIEW_LEFT_POINTS_UNCHECKED')
    if counts is None:
        out.add('EXPERIENCE_NOT_CONSULTED')
    elif not counts['demonstrated']:
        out.add('NO_DEMONSTRATED_EXPERIENCE')
    out |= {NOT_COUNTED[n['why']] for n in not_counted}
    out |= {code for why, code in NOT_COUNTED.items() if counts and counts[why.lower() + '_events']}
    if conditions:
        out.add('OTHER_CONDITIONS_NOT_CHECKED')
    return sorted(out)


def _excluded(c, item, facts, row, had, signals):
    """What leaves a capability out: one citation per condition of the person that it does not meet."""
    out, given = [], {'kind': 'evidence_given'}
    bad = [s for s in signals if s not in c['accept_text_signals']]
    if bad:
        out.append({'constraint': 'TEXT_SIGNALS', **cite(row, 'untrusted.injection_signals', bad)})
    if c['license_declared'] and facts['classification.license.status'] != 'DECLARED':
        out.append({'constraint': 'LICENSE_DECLARED', **cite(row, 'classification.license.status', facts['classification.license.status'])})
    if c['version_identified'] and not (facts[PACKAGE_FIELD] or facts['version.commit_sha']):
        out.append({'constraint': 'VERSION_IDENTIFIED', **cite(row, 'version.status', facts['version.status'])})
    if c['no_risk_signals'] and facts['risk.declared_signal_count']:
        out.append({'constraint': 'NO_RISK_SIGNALS', **cite(row, 'risk.declared_signal_count', facts['risk.declared_signal_count'])})
    for name, field, value in (('KINDS', 'kinds', item['kind']), ('DOMAINS', 'domains', item['domain']['value']), ('SNAPSHOTS', 'snapshots', item['snapshot'])):
        if c[field] is not None and value not in c[field]:  # propose never gets here: the search is already limited to them
            out.append({'constraint': name, **cite(row, name.lower(), None)})
    out += [{'constraint': 'REQUIRES_' + k.upper(), **cite(given, k, had[k])} for k in c['require'] if had[k] != 'YES']
    return out


def _texts(item, name_max, summary_max=0):
    """Name and description as the engine cleaned them, shorter, in their own container."""
    u, t = text.Untrusted(), item['untrusted']
    for k, n in (('name', name_max), ('summary', summary_max)):
        if n and t.get(k) is not None:
            u.text(k, t[k], n)
    out = {k: text.visible(v) if k in ('name', 'summary') else v for k, v in u.build().items()}      # a cut may leave a blank at its end
    out['truncated'] = sorted(set(out['truncated']) | {k for k in t['truncated'] if k in out})
    del out['injection_signals']                             # the ones of the whole capability are in text_signals
    return out


# --- the need ----------------------------------------------------------------------------------------------------------------

def constraints_of(given=None):
    """The conditions a machine can check, complete and in one order."""
    c = {**DEFAULTS, **(given or {})}
    if set(c) != set(DEFAULTS):
        raise _refuse('BAD_CONSTRAINT', 'unknown condition')
    for k in ('kinds', 'domains', 'snapshots', 'accept_text_signals', 'require'):
        optional = k in ('kinds', 'domains', 'snapshots')
        if c[k] is None and optional:
            continue
        if not isinstance(c[k], (list, tuple)) or not all(isinstance(v, str) for v in c[k]):
            raise _refuse('BAD_CONSTRAINT', f'{k} is a list')
        c[k] = sorted(set(c[k])) or (None if optional else [])
    if set(c['require']) - set(REQUIRE) or set(c['accept_text_signals']) - set(SIGNALS):
        raise _refuse('BAD_CONSTRAINT', f'require takes {", ".join(REQUIRE)}; accept_text_signals takes {", ".join(SIGNALS)}')
    if any(not isinstance(c[k], bool) for k in ('license_declared', 'version_identified', 'no_risk_signals')) or \
            isinstance(c['limit'], bool) or not isinstance(c['limit'], int) or not 1 <= c['limit'] <= SHOWN_MAX:
        raise _refuse('BAD_CONSTRAINT', f'limit is a whole number from 1 to {SHOWN_MAX}')
    return c


def own_text(raw, most, what):
    s = text.visible(raw) if isinstance(raw, str) else ''
    if not 1 <= len(s) <= most:
        raise _refuse('BAD_TEXT', f'{what} is a text of 1 to {most} characters')
    try:
        s.encode('utf-8')
    except UnicodeEncodeError:
        raise _refuse('BAD_TEXT', f'{what} is not valid Unicode') from None
    return s


def is_time(s):
    try:
        return isinstance(s, str) and time.strftime(_TIME, time.strptime(s, _TIME)) == s
    except ValueError:
        return False


def searchable(s):
    """The rule of the engine for a query, asked before the search so that the refusal can say what to do."""
    try:
        Engine._terms(s)
        return True
    except InvalidArgument:
        return False


def words_in_name(name, terms):
    have = set((ranking.name_key(name) or '').split())
    return sum(any(ranking.name_key(v) in have for v in ranking.variants(t)) for t in terms)


def search_all(shelf, need, reformulations, constraints):
    """({observation id: how it was found}, [each search as it goes in the record]). A capability keeps its best search."""
    queries = [('need', need)] * searchable(need) + [('reformulation', q) for q in reformulations]
    if not queries:
        raise _refuse('NEED_NOT_SEARCHABLE', f'the need does not fit in one search (at most {QUERY_MAX_CHARS} characters and {TERMS_MAX} words, '
                                             'at least one); keep it and add the key words with --also')
    found, said = {}, []
    for n, (origin, q) in enumerate(queries):
        a = shelf.search(q, constraints)
        plan = a['request']['interpretation']
        terms = plan['content_terms']
        said.append({'from': origin, 'words': len(terms), 'total': a['total']['value'], 'total_is_lower_bound': a['total']['is_lower_bound'],
                     'looked_at': len(a['items']),
                     'untrusted': {'text': q, 'words': terms, 'ignored': plan['stopwords_ignored'], 'in_no_capability': plan['terms_without_index_matches'],
                                   'suggestion': (a['diagnostics'] or {}).get('suggested_query')}})
        for i in a['items']:
            m = {'query': n, 'exact_name': i['score']['exact_name'], 'terms_matched': i['score']['coverage']['terms_matched'], 'words': len(terms)}
            m['words_in_name'] = words_in_name(shelf.item(i['id'])['untrusted'].get('name'), terms)
            if i['id'] not in found or _lexical(m) > _lexical(found[i['id']]):
                found[i['id']] = m
    return found, said


def _lexical(m):
    return m['exact_name'], Fraction(m['terms_matched'], m['words']), m['words_in_name']


def tier(match, evidence_class):
    """Two capabilities of the same tier are tied: nothing that MCL knows says which one is better."""
    exact, words, _ = _lexical(match)
    return not exact, -words, _CLASS_RANK[evidence_class]


def match_reasons(m):
    source = {'kind': 'search', 'query': m['query']}
    out = [cite(source, 'exact_name', True)] if m['exact_name'] else []
    out.append(cite(source, 'terms_matched', m['terms_matched']))
    return out + ([cite(source, 'words_in_name', m['words_in_name'])] if m['words_in_name'] else [])


# --- the recommendation ------------------------------------------------------------------------------------------------------

def because_suggest(first, matches):
    """Why these ones: computed from what they have, never written by hand."""
    out = {EVIDENCE_SAYS[e['evidence']] for e in first}
    if len(first) > 1:
        out.add('SEVERAL_TIED')
    if any(m is None or m['terms_matched'] < m['words'] for m in matches):
        out.add('NOT_ALL_THE_WORDS')
    return sorted(out)


def build(library, need, *, constraints=None, reformulations=(), conditions=(), evidence=(), store=None, made_at=None):
    """The sealed recommendation. The same need, conditions, evidence and state of the library give the same bytes:
    ``made_at`` is None unless somebody gives it, because the state of the library is what dates a recommendation."""
    need = own_text(need, NEED_MAX, 'the need')
    c = constraints_of(constraints)
    if len(reformulations) > REFORMULATIONS_MAX or len(conditions) > CONDITIONS_MAX:
        raise _refuse('BAD_TEXT', f'at most {REFORMULATIONS_MAX} reformulations and {CONDITIONS_MAX} other conditions')
    reformulations = [own_text(q, QUERY_MAX_CHARS, 'a reformulation') for q in reformulations]
    if not all(searchable(q) for q in reformulations):
        raise _refuse('BAD_TEXT', f'a reformulation has 1 to {TERMS_MAX} words')
    conditions = [own_text(q, 200, 'a condition') for q in conditions]
    if made_at is not None and not is_time(made_at):
        raise _refuse('BAD_TEXT', 'the time is YYYY-MM-DDTHH:MM:SSZ')
    with Shelf(library, evidence, store) as shelf:
        found, said = search_all(shelf, need, reformulations, c)
        listed = [(found[i], shelf.assess(i, c, len(conditions))) for i in found]
        state, given = shelf.state, shelf.evidence
    listed.sort(key=lambda x: (tier(x[0], x[1]['evidence']), -x[0]['words_in_name'], x[1]['subject']['observation_id']))
    good, out = [x for x in listed if not x[1]['because']], [x for x in listed if x[1]['because']]
    tiers = sorted({tier(m, e['evidence']) for m, e in good})
    candidates = [{'group': 1 + tiers.index(tier(m, e['evidence'])), **{k: v for k, v in e.items() if k != 'because'},
                   'reasons': match_reasons(m) + e['reasons']} for m, e in good[:c['limit']]]
    first = [(m, e) for m, e in good if tier(m, e['evidence']) == tiers[0]] if good else []
    if not good:
        decision, why, first = 'ABSTAIN', ['ALL_LEFT_OUT' if out else 'NOTHING_FOUND'], []
    elif all(e['evidence'] == 'AGAINST' for _, e in good):
        decision, why, first = 'ABSTAIN', ['ONLY_EVIDENCE_AGAINST'], []
    else:
        decision, why = 'SUGGEST', because_suggest([e for _, e in first], [m for m, _ in first])
    return R.seal({
        'format': FORMAT, 'author': 'tool', 'made_at': made_at, 'library': state,
        'need': {'searched': said[0]['from'] == 'need', 'signals': text.signals(need), 'untrusted': {'text': need}},
        'constraints': c, 'other_conditions': {'count': len(conditions), 'untrusted': {'texts': conditions}},
        'searches': said, 'order': {'by': 'rule', 'rule': ORDER, 'steps': list(ORDER_STEPS)},
        'counts': {'looked_at': len(listed), 'candidates': len(good), 'left_out': len(out)},
        'candidates': candidates,
        'left_out': [{k: e[k] for k in ('subject', 'because', 'not_counted', 'audit_status', 'text_signals')} |
                     {'untrusted': {k: v for k, v in e['untrusted'].items() if k != 'summary'}} for _, e in out[:c['limit']]],
        'evidence_given': [{k: e[k] for k in ('format', 'digest', 'declared_by', 'subject', 'untrusted')} for e in given],
        'experience_consulted': store is not None,
        'conclusion': {'decision': decision, 'because': why, 'first': [e['subject']['observation_id'] for _, e in first[:c['limit']]],
                       'tied': len(first)},
        'notices': list(NOTICES)})
