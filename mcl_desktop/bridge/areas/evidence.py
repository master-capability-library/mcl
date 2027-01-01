"""What is known of an exact version, what MCL recommends for a need and what the experiments allow to say.

The answers are the ones of mcl_trust, mcl_recommend and mcl_evaluation: this module chooses what to send and puts names on the identifiers.
What speaks of one version is never given for another one, nor for a homonym: those packages decide it, by the digest of the content.
"""
from mcl_core.errors import CoreError
from mcl_core.ranking import name_key
from mcl_evaluation import runs
from mcl_recommend import build, check
from mcl_recommend import evidence as ev
from mcl_records import RecordError
from mcl_trust import review, sheet

from .. import wire
from ..session import foreign

OUTCOME = {'BETTER': 'for', 'WORSE': 'against', 'NO_DIFFERENCE_SHOWN': 'same', 'INCONCLUSIVE': 'unclear'}


def outcome(result):
    """The word of the interface for what an experiment gave. Without a number there is nothing to conclude yet: data are missing."""
    return 'missing' if result is None or result['estimate'] is None else OUTCOME[result['verdict']]


class Area:
    def __init__(self, session):
        self.s, self._logs = session, {}

    @property
    def world(self):
        return self.s.world('evidence')

    def _item(self, id):
        """An observation, or None if the library does not have it any more."""
        try:
            return self.s.catalog.get_observation(id)['item']
        except CoreError as e:
            if e.code != 'NOT_FOUND':
                raise
            return None

    def _book(self, id):
        item = self._item(id)
        return item and self.s.book(item)

    # --- trust ------------------------------------------------------------------------------------------------------------------

    def _sheet(self, item):
        """The sheet of mcl_trust, with the reviews of this place and the ones of the homonyms: the second ones only to say that they do not count."""
        place, key = sheet.place(self.s.library, item['id']), name_key(item['untrusted'].get('name'))
        near = [r for r in self.world.reviews if (id := r['subject']['observation_id']) in (place or [item['id']])
                or key and (other := self._item(id)) and name_key(other['untrusted'].get('name')) == key]
        return sheet.build(item, near, place)

    def reviewed(self):
        """The versions that somebody reviewed, the last one first, and how many records the library has."""
        out, gone = [], 0
        for id in dict.fromkeys(r['subject']['observation_id'] for r in sorted(self.world.reviews, key=lambda r: r['recorded_at'], reverse=True)):
            item = self._item(id)
            if item is None:
                gone += 1
                continue
            m = self._sheet(item)['summary']
            out.append({'book': self.s.book(item), 'reviews': m['reviews']['this_version'], 'points': m['points'], 'looked_at': m['points'] - len(m['not_checked']),
                        'finding': len(m['finding']), 'disagreement': len(m['disagreement'])})
        return {'items': out, 'gone': gone, 'records': self.s.catalog.stats()['stats']['observations_total']}

    def sheet(self, id):
        item = self.s.catalog.get_observation(id)['item']
        s, history = self._sheet(item), []
        for h in s['history']:
            history.append({k: h[k] for k in ('digest', 'declared_by', 'recorded_at', 'version', 'same_place')}
                           | {'looked_at': len(review.POINTS) - len(h['states']['NOT_CHECKED']), 'finding': len(h['states']['FINDING']), 'book': self._book(h['observation_id'])})
        return {'book': self.s.book(item), 'package_sha256': s['capability']['hashes']['package_sha256'], 'points': [{'id': p, **{k: v[k] for k in ('states', 'disagreement', 'signals', 'declared')}} for p, v in s['points'].items()],
                'looked_at': len(s['points']) - len(s['summary']['not_checked']), 'reviews': [{k: r[k] for k in ('digest', 'declared_by', 'recorded_at')} for r in s['reviews']],
                'history': history, 'later': [self._book(i) for i in s['versions']['later']] if s['versions']['later'] != 'UNKNOWN' else None,
                'experiments': self.world.experiments_of(id)}

    # --- recommendation -----------------------------------------------------------------------------------------------------------

    def recommend(self, need, also=None, condition=None, licensed=False, unsignaled=False, review=False, experiment=False):
        """The recommendation of mcl_recommend with every record that there is, and its own check of it. The words of the person are searched and
        shown: they are never a condition, and a signal in the text of a capability is accepted by nobody here."""
        given = self.world.reviews + [r for r in self.world.results.values() if r]
        try:
            r = build.build(self.s.library, need, evidence=given, reformulations=[also] if (also or '').strip() else (), conditions=[condition] if (condition or '').strip() else (),
                            constraints={'license_declared': licensed, 'no_risk_signals': unsignaled, 'require': [k for k, asked in (('review', review), ('experiment', experiment)) if asked]})
        except RecordError as e:
            raise wire.Refused(e.code, 'the need cannot be searched as it is written', field='need') from None
        names, first = {x['digest']: name for name, x in self.world.results.items() if x}, r['conclusion']['first']
        return {'decision': r['conclusion']['decision'], 'because': r['conclusion']['because'], 'tied': r['conclusion']['tied'], 'counts': r['counts'], 'digest': r['digest'],
                'check': check.check(r, self.s.library, evidence=given)['verdict'], 'searches': r['searches'],
                'candidates': [self._candidate(c, r['searches'], names) | {'first': c['subject']['observation_id'] in first} for c in r['candidates']],
                'left_out': [{'book': self._book(c['subject']['observation_id']), 'because': [{k: b[k] for k in ('constraint', 'value')} for b in c['because']]} for c in r['left_out']]}

    def _candidate(self, c, searches, names):
        """Apart, the words that match and what somebody declared about this very version. Each record says on which side MCL put it."""
        words, facts, records = {}, [], {}
        for side in ('reasons', 'cautions', 'noted'):
            for x in c[side]:
                source = x['source']
                if source['kind'] == 'search':
                    words |= {x['field']: x['value'], 'of': searches[source['query']]['words']}
                elif source['kind'] == 'record':
                    e = records.setdefault(source['digest'], {'kind': ev.KINDS[source['format']], 'digest': source['digest'], 'name': names.get(source['digest']), 'says': []})
                    e['says'].append({'side': side, 'field': x['field'], 'value': x['value']})
                else:
                    facts.append({'side': side, 'field': x['field'], 'value': x['value'], 'row': source.get('row_sha256')})
        return {'book': self._book(c['subject']['observation_id']), 'group': c['group'], 'evidence': c['evidence'], 'words': words, 'facts': facts, 'records': list(records.values()),
                'unknowns': c['unknowns'], 'not_counted': [n['why'] for n in c['not_counted']]}

    # --- evaluations --------------------------------------------------------------------------------------------------------------

    def experiments(self):
        """Only the names: each evaluation is asked on its own, because the first time takes a moment."""
        return {'names': list(self.world.plans)}

    def evaluation(self, name):
        if name not in self.world.plans:
            raise wire.Refused('NOT_FOUND', 'there is no such experiment', field='name')
        r = self.world.result(name)
        if name not in self._logs:
            self._logs[name] = runs.load(self.world.folder / name)
        plan, log = self._logs[name]
        other, arms, units = plan['baseline']['subject'], [plan[side]['arm'] for side in ('baseline', 'variant')], plan['fixture']['units']
        value = {(x['unit'], x['arm']): x['value'] if x['valid'] else x['reason'] for x in log}      # one repetition: the plans of here have no more
        return {'name': name, 'outcome': outcome(r), 'reason': r and r['reason'], 'cases': r['n'] if r else 0, 'cases_planned': len(units), 'runs': len(log), 'runs_planned': len(units) * 2,
                **{k: r and r[k] for k in ('estimate', 'low', 'high', 'units_better', 'units_worse', 'units_equal', 'worst_case')}, 'margin': plan['decision']['margin'],
                'confidence': round(1 - 2 * plan['decision']['alpha'], 9), 'higher': plan['metric']['direction'] == 'higher', 'plan': plan['digest'], 'pairs': [[value.get((u, a)) for a in arms] for u in units],
                'book': self._book(plan['variant']['subject']['observation_id']), 'against': other and self._book(other['observation_id']), 'with_nothing': other is None, 'data': plan['data'],
                'limits': [{'code': x['code'], 'one_in': r['n'] // 3 if x['code'] == 'RARE_CASES' else None} for x in (r['does_not_generalize_to'] if r else ())],
                'untrusted': foreign(question=(plan['untrusted']['hypothesis'], 1000), metric=(plan['metric']['name'].replace('-', ' '), 100)) | {'units': units}}
