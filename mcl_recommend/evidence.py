"""What somebody declared or measured about a version: reviews, experiments and the local experience store.

Each kind of record is read through its closed fields only and becomes citations {field: value}, each with a bearing: FOR,
AGAINST or NEUTRAL (it is shown and moves nothing). A record counts for a capability only if both name the same package (relation). To leave
something unsaid never helps: neither the package, nor the numbers of an experiment. A sealed record is whole, not true: nobody
authenticates who wrote it.
"""
import math, re
from datetime import date, datetime, timedelta, timezone

import mcl_records as R
from mcl_core import ids, text
from mcl_core.errors import InvalidArgument

FOR, AGAINST, NEUTRAL = 'FOR', 'AGAINST', 'NEUTRAL'
REVIEW, EXPERIMENT = 'mcl-review/0.1', 'mcl-experiment/0.1'
KINDS = {REVIEW: 'review', EXPERIMENT: 'experiment'}
WHY_NOT = {R.DIFFERENT: 'OTHER_VERSION', R.UNKNOWN: 'VERSION_UNKNOWN'}
MAX_RECORDS = 50
POINTS = ('maintainer', 'license', 'instructions', 'scripts', 'binaries', 'references', 'dependencies', 'network', 'secrets', 'file_access',
          'permissions', 'destructive_operations', 'prompt_injection')        # the closed list of mcl-review/0.1
MIN_UNITS, MAX_UNITS, ALPHA_MIN, ALPHA_MAX = 20, 1000, 0.001, 0.1              # what a plan of mcl-experiment/0.1 can have; fewer units give no verdict
DIRECTION = ('units_better', 'units_worse', 'units_equal', 'p_better', 'p_worse')
UNMEASURED = ('INCOMPLETE', 'UNPLANNED_INVALID', 'TOO_MANY_EXCLUDED', 'TOO_FEW_UNITS')                         # doubts that come before any number
EDGE = 1e-9                                                                   # the confidence is shown with nine digits
LEFT_OUT = ('EXCLUSIONS_CANNOT_BE_WEIGHED', 'EXCLUSIONS_COULD_CHANGE_IT')
EXPERIMENT_FIELDS = ('verdict', 'n', 'data', 'origin', 'fixture_by_same_author', 'baseline_subject.observation_id')
REVIEW_TRUST, REVIEW_TEXT_MAX, REVIEW_EVIDENCE_MAX = 'untrusted_review_text', 300, 10
_HEX64, _HEX40 = re.compile('[0-9a-f]{64}'), re.compile('[0-9a-f]{40}')
_RECORDED = re.compile(r'(\d{4}-\d{2}-\d{2})T([01]\d|2[0-3]):[0-5]\d:[0-5]\dZ')


def _bad(message):
    return R.RecordError('BAD_EVIDENCE', message)


def relation(said, this):
    """mcl_records.same_version, and SAME only when both name the package and their hashes of SKILL.md do not deny it. A commit says
    where a content comes from, not which one was measured: with it alone the version is not known, for good news and for bad."""
    same, x, y = R.same_version(said, this), said.get('skill_md_sha256'), this.get('skill_md_sha256')
    sure = said.get('package_sha256') and this.get('package_sha256') and not (x and y and x != y)
    return R.UNKNOWN if same == R.SAME and not sure else same


def names(said, this):
    """Whether a record speaks of this very capability, although it may not prove which version it measured."""
    return said['observation_id'] == this['observation_id'] or R.same_version(said, this) == R.SAME


def is_subject(s):
    if not isinstance(s, dict) or set(s) != {'observation_id', 'package_sha256', 'skill_md_sha256', 'commit_sha'}:
        return False
    try:
        if ids.parse(s['observation_id'])[0] != 'obs':
            return False
    except InvalidArgument:
        return False
    return all(v is None or isinstance(v, str) and rx.fullmatch(v) for v, rx in
               ((s['package_sha256'], _HEX64), (s['skill_md_sha256'], _HEX64), (s['commit_sha'], _HEX40)))


def _day(v, latest):
    """A real day, not after `latest`, with one day of margin for the clocks of two places."""
    try:
        return isinstance(v, str) and len(v) == 10 and date.fromisoformat(v) <= date.fromisoformat(latest) + timedelta(days=1)
    except ValueError:
        return False


def _point_ok(p, latest):
    """The rule of mcl-review/0.1: who looked says when, where and what was seen. Without that a state is an empty word."""
    if not isinstance(p, dict) or p.get('state') not in ('FINDING', 'NO_FINDING_IN_SCOPE', 'UNKNOWN'):
        return p == {'state': 'NOT_CHECKED', 'checked_on': None}
    u = p.get('untrusted')
    if set(p) != {'state', 'checked_on', 'untrusted'} or not _day(p['checked_on'], latest) or not isinstance(u, dict) or \
            set(u) != {'trust', 'scope', 'evidence', 'injection_signals'} or u['trust'] != REVIEW_TRUST:
        return False
    seen, signals = u['evidence'], u['injection_signals']
    if not isinstance(seen, list) or len(seen) > REVIEW_EVIDENCE_MAX or not seen and p['state'] != 'UNKNOWN' or \
            not isinstance(signals, list) or not all(isinstance(s, str) and re.fullmatch('[a-z_]{1,64}', s) for s in signals):
        return False
    return all(isinstance(t, str) and len(t) <= REVIEW_TEXT_MAX and text.visible(t) == t and sum(ch.isalnum() for ch in t) >= 2 for t in (u['scope'], *seen))


def _review(r):
    """A review that mcl_trust refuses is refused here; a test compares the two. The clock is only looked at to refuse one that
    says it is of the future, so what was accepted once is accepted always."""
    points, when = r.get('points'), r.get('recorded_at')
    when = _RECORDED.fullmatch(when) if isinstance(when, str) else None
    if set(r) != {'format', 'subject', 'recorded_at', 'declared_by', 'points', 'digest'} or not when or r['declared_by'] not in ('user', 'agent') or \
            not _day(when[1], when[1]) or not _day(when[1], datetime.now(timezone.utc).strftime('%Y-%m-%d')):
        raise _bad('the review does not have the shape of its format, or says that it was recorded in the future')
    if not (r['subject']['package_sha256'] or r['subject']['commit_sha']):
        raise _bad('the review does not say which version it speaks of')
    if not isinstance(points, dict) or set(points) != set(POINTS):           # one that hides a point would be read as whole
        raise _bad('the review does not have the points of its format, all of them and no other')
    if not all(_point_ok(p, when[1]) for p in points.values()):
        raise _bad('a point of the review does not say its day, its scope and its evidence as its format asks')
    out = {}
    for name in sorted(points):
        state = points[name]['state']
        if state in ('FINDING', 'NO_FINDING_IN_SCOPE'):      # "nothing found in the scope" is not "safe": it moves nothing
            out[f'points.{name}.state'] = (state, AGAINST if state == 'FINDING' else NEUTRAL)
    return out


def _number(v):
    return type(v) in (int, float) and -2e12 <= v <= 2e12     # a difference between two values of mcl_evaluation; not a number is not between them


def _over(a, b):
    """a > b, and not only by rounding: a result shows nine digits."""
    return a - b > 1e-9 * max(abs(a), abs(b))


def _count(v):
    return type(v) is int and v >= 0


def _interval(verdict, numbers, margin):
    """The half of the rule that speaks of the size: where the interval lies."""
    low, high = numbers.get('low'), numbers.get('high')
    if not (_number(low) and _number(high)) or low > high:
        return False
    return {'BETTER': _over(low, margin), 'WORSE': _over(-margin, high), 'NO_DIFFERENCE_SHOWN': not _over(-margin, low) and not _over(high, margin)}[verdict]


def _says_direction(r):
    return any(r.get(k) is not None for k in DIRECTION)


def _missing(r):
    """What the rule of the format needs and a result does not say. mcl_evaluation always says it all, so only a summary lacks it: it is
    kept as what somebody declares, and it is no evidence in favour. Bad news keep their weight, or leaving a number out would hide them."""
    there = {'direction': _says_direction(r), 'confidence': r.get('confidence') is not None, 'runs': None not in (r.get('runs'), r.get('runs_planned')),
             'left_out': None not in (r.get('excluded'), r.get('units_planned'), r.get('invalid_runs')) and 'worst_case' in r}      # each one is compared with the rest
    return [k for k, v in there.items() if not v]


def _by_chance(most, least):
    """The exact sign test of mcl_evaluation: how often a coin gives this many or more."""
    return sum(math.comb(most + least, k) for k in range(most, most + least + 1)) / 2**(most + least)


def _alpha(r):
    confidence = r.get('confidence', 1 - 2 * ALPHA_MAX)                            # unsaid: the loosest that a plan can have
    return (1 - confidence) / 2 if _number(confidence) else 0


def _direction(r):
    """The units add up and the probabilities shown are the ones of the units. A result that says nothing of them is not called false
    (_missing tells it); one that says a part is refused."""
    if not _says_direction(r):
        return True
    up, down, equal, p_up, p_down = (r.get(k) for k in DIRECTION)
    if not all(map(_count, (up, down, equal))) or up + down + equal != r['n'] or r['n'] > MAX_UNITS or not ALPHA_MIN - EDGE <= _alpha(r) <= ALPHA_MAX + EDGE:
        return False
    return all(_number(said) and said == float(f'{_by_chance(*units):.6g}') for said, units in ((p_up, (up, down)), (p_down, (down, up))))      # six digits are shown


def _chance(r, verdict, against=0):
    """What the sign test gives for a verdict, with some more units against it; None when the result does not say its units."""
    if verdict == 'NO_DIFFERENCE_SHOWN':
        return 0
    up, down = r.get('units_better'), r.get('units_worse')
    return None if not _says_direction(r) else _by_chance(up, down + against) if verdict == 'BETTER' else _by_chance(down, up + against)


def _left_out(r):
    """How many units were left out, by the list or by the ones that are missing: None if it is not said, False if it cannot be."""
    out, units = r.get('excluded'), r.get('units_planned')
    if out is None and not (_count(units) and units >= r['n']):
        return None
    listed = isinstance(out, list) and all(isinstance(x, dict) and isinstance(x.get('unit'), str) for x in out)
    many = units - r['n'] if out is None else len({x['unit'] for x in out}) if listed else MAX_UNITS + 1
    return many <= MAX_UNITS and many


def _accounts(r):
    """A number is given when every planned run was made, and then each planned unit was measured or is told as left out."""
    runs, planned, units, invalid, out = r.get('runs'), r.get('runs_planned'), r.get('units_planned'), r.get('invalid_runs'), _left_out(r)
    if out is False or (runs, planned) != (None, None) and not (_count(runs) and _count(planned) and runs == planned >= 2 * r['n']):
        return False
    if units is not None and not (_count(units) and out is not None and units == r['n'] + out):
        return False
    if invalid is not None and not (isinstance(invalid, dict) and set(invalid) == {'without', 'with'} and all(map(_count, invalid.values()))):
        return False                                         # a number that nobody can compare is not one that is told
    return bool(out) or not any((invalid or {}).values())


def _doubts(r, margin):
    """INCONCLUSIVE moves nothing, so it cannot be written over numbers that say something: its reason has to be the one that they
    leave. Near the edge of the sign test, where the digits that are shown do not tell, either answer is accepted."""
    reason, runs, planned, out, worst = r.get('reason'), r.get('runs'), r.get('runs_planned'), _left_out(r), r.get('worst_case')
    if reason in UNMEASURED:
        made = runs >= planned if _count(runs) and _count(planned) else None
        return all(r.get(k) is None for k in ('estimate', 'low', 'high', *DIRECTION)) and made in (None, reason != 'INCOMPLETE') and \
            not (out == 0 and reason != 'INCOMPLETE')
    if not (_number(margin) and margin > 0 and _number(r.get('low')) and _number(r.get('high')) and r['low'] <= r['high'] and _direction(r) and _accounts(r)):
        return False
    reached = next((v for v in ('BETTER', 'WORSE', 'NO_DIFFERENCE_SHOWN') if _interval(v, r, margin)), None)
    if reason == 'MARGIN_INSIDE_INTERVAL' or reached is None:
        return reason == 'MARGIN_INSIDE_INTERVAL' and reached is None
    chance = _chance(r, reached)
    if reason == 'DIRECTION_NOT_SHOWN':
        return reached != 'NO_DIFFERENCE_SHOWN' and (chance is None or chance > _alpha(r) - EDGE)
    if reason not in LEFT_OUT or out == 0 or chance is not None and chance > _alpha(r) + EDGE:
        return False
    if reason == 'EXCLUSIONS_CANNOT_BE_WEIGHED':                                   # only a metric without a range leaves that doubt
        return r['metric'].get('range') is None
    if not isinstance(worst, dict) or worst.get('verdict') in (reached, None) or not (_number(worst.get('low')) and _number(worst.get('high'))):
        return False
    chance = None if out is None else _chance(r, reached, out)                     # the interval says the same: then the signs have to be able to fail
    return not _interval(reached, worst, margin) or chance is None or chance > _alpha(r) - EDGE


def _agrees(r):
    """The verdict is the one of its own numbers, by the rule of the format: size, direction, all the runs and what was left out.
    What a result does not say is not called false. Whoever seals false numbers that agree is not found out."""
    margin, verdict, worst = r.get('margin'), r['verdict'], r.get('worst_case')
    if verdict == 'INCONCLUSIVE':
        return _doubts(r, margin)
    if not _number(margin) or margin <= 0 or r['n'] < MIN_UNITS or r.get('reason') != ('WITHIN_MARGIN' if verdict == 'NO_DIFFERENCE_SHOWN' else 'BEYOND_MARGIN') or \
            not (_interval(verdict, r, margin) and _direction(r) and _accounts(r)) or (_chance(r, verdict) or 0) > _alpha(r) + EDGE:
        return False
    if worst is None:                                                              # the format always gives it when something was left out
        return not _left_out(r)
    return isinstance(worst, dict) and worst.get('verdict') == verdict and _interval(verdict, worst, margin)


def _experiment(r):
    """The verdict of a finished experiment, and what is needed to weigh it. Data that are not real are said and move nothing, and so
    does an experiment that compares a thing with itself. A BETTER that does not bring all its numbers is not evidence in favour."""
    verdict, data, n, metric = r.get('verdict'), r.get('data'), r.get('n'), r.get('metric')
    base, name = r.get('baseline_subject'), metric.get('name') if isinstance(metric, dict) else None
    if r.get('record') != 'result' or verdict not in ('BETTER', 'WORSE', 'NO_DIFFERENCE_SHOWN', 'INCONCLUSIVE') or data not in ('real', 'synthetic', 'simulated') or \
            isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 10**9 or text.token(name) is None or not isinstance(r.get('identical_arms'), bool) or \
            r.get('fixture_by_same_author') not in ('YES', 'NO', 'UNKNOWN') or not (base is None or is_subject(base)):
        raise _bad('the experiment is not the result of a finished one, or a value is not one of its format')
    origin = r.get('origin', 'UNKNOWN')
    if 'origin' in r and origin != 'BROUGHT_FROM_OUTSIDE':     # MCL signs only what its own evaluators measure, and none of them opens a capability
        raise _bad('the experiment speaks of a capability and does not say that somebody brought its values')
    if not _agrees(r):
        raise _bad('the verdict of the experiment is not the one of its own numbers')
    counts = data == 'real' and not r['identical_arms']
    return {'verdict': (verdict, {'BETTER': NEUTRAL if _missing(r) else FOR, 'WORSE': AGAINST}.get(verdict, NEUTRAL) if counts else NEUTRAL),
            'n': (n, NEUTRAL), 'data': (data, NEUTRAL), 'origin': (origin, NEUTRAL), 'fixture_by_same_author': (r['fixture_by_same_author'], NEUTRAL),
            'baseline_subject.observation_id': (base and base['observation_id'], NEUTRAL)}


_READERS = {REVIEW: _review, EXPERIMENT: _experiment}


def read(records):
    """The records as evidence, sorted by digest and without repetitions; one that is altered or unknown refuses them all."""
    out = {}
    for n, r in enumerate(records, 1):
        try:
            e = _read(r); out[e['digest']] = e
        except R.RecordError as e:                           # one that is of something else stops the rest too, so it is told which one
            raise R.RecordError(e.code, f'{str(e)[len(e.code) + 2:]} (number {n} of the evidence given)') from None
    if len(out) > MAX_RECORDS:
        raise R.RecordError('TOO_MANY', f'at most {MAX_RECORDS} evidence records')
    return [out[d] for d in sorted(out)]


def _read(r):
    if not isinstance(r, dict) or not isinstance(r.get('format'), str) or r['format'] not in _READERS:
        raise R.RecordError('OTHER_FORMAT', 'evidence is a record of one of these formats: ' + ', '.join(sorted(_READERS)))
    if not R.intact(r):
        raise R.RecordError('NOT_INTACT', 'an evidence record changed after it was sealed, or was never sealed; it is not used')
    if not is_subject(r.get('subject')):
        raise _bad('an evidence record does not say which version it speaks of')
    by = r.get('declared_by', 'UNKNOWN')                     # an experiment does not say it
    if by not in ('user', 'agent', 'UNKNOWN'):
        raise _bad('an evidence record does not say who declares it with a known word')
    return {'format': r['format'], 'digest': r['digest'], 'declared_by': by,
            'subject': dict(r['subject']), 'facts': _READERS[r['format']](r),
            'untrusted': {'metric': r['metric']['name']} if r['format'] == EXPERIMENT else {},    # a name that somebody chose
            'missing': _missing(r) if r['format'] == EXPERIMENT and (r['verdict'] in ('BETTER', 'WORSE') or r.get('reason') in ('DIRECTION_NOT_SHOWN', *LEFT_OUT)) else [],
            'baseline': r.get('baseline_subject') if r['format'] == EXPERIMENT and not r['identical_arms'] else None}


def as_baseline(e, this):
    """[(field, value)] for the version that an experiment only used as its reference: how the other one ended. It moves nothing,
    because the experiment was not about this one; that it lost is said all the same."""
    if reference(e, this) != R.SAME:
        return []
    return [('as_baseline.' + f, e['facts'][f][0]) for f in ('verdict', 'data', 'origin')]


def reference(e, this):
    """Whether this version was only the reference of an experiment: SAME, UNKNOWN when it names this capability and nobody can tell
    that it was this version, or None."""
    if e['baseline'] is None or relation(e['subject'], this) == R.SAME or not names(e['baseline'], this):
        return None
    was = relation(e['baseline'], this)
    return None if was == R.DIFFERENT else was


def lost(e, this):
    """The same, when the other one won with real data."""
    return reference(e, this) if e['format'] == EXPERIMENT and (e['facts']['verdict'][0], e['facts']['data'][0]) == ('BETTER', 'real') else None


# --- the experience store ---------------------------------------------------------------------------------------------------

def _names(version, subject):
    """What an event of the store says about its version, next to the one of the library. A label like 1.2 proves nothing, and a commit
    only tells another version apart."""
    if not isinstance(version, str) or version == subject['skill_md_sha256'] != subject['package_sha256']:
        return R.UNKNOWN
    key = 'package_sha256' if _HEX64.fullmatch(version) else 'commit_sha' if _HEX40.fullmatch(version) else None
    return relation({'observation_id': subject['observation_id'], key: version}, subject) if key else R.UNKNOWN


def tally(store, subject, place=()):
    """Counts of what this computer recorded about the capability. Demonstrated and declared are never added together, and
    what was recorded about other versions is only counted, as not used."""
    out = {'demonstrated': {}, 'declared': {}, 'other_version_events': 0, 'version_unknown_events': 0}
    for oid in dict.fromkeys((subject['observation_id'], *place)):
        page = store.recall(observation_id=oid, limit=500)
        if page['truncated']:
            raise R.RecordError('TOO_MANY', 'the store has too many versions of one capability')
        for c in page['capabilities']:
            version = _names(c['capability_version'], subject)
            if version != R.SAME:
                other = version == R.DIFFERENT or oid != subject['observation_id']
                out['other_version_events' if other else 'version_unknown_events'] += c['events']
                continue
            for part in ('demonstrated', 'declared'):
                for result, n in c[part].items():
                    out[part][result] = out[part].get(result, 0) + n
    return out


def did_not_help(store, subject):
    """Whether this computer recorded, with a test or a measurement, that it did not help, and not in which version."""
    return any(c['demonstrated'].get('not_helped') and _names(c['capability_version'], subject) == R.UNKNOWN
               for c in store.recall(observation_id=subject['observation_id'], limit=500)['capabilities'])


def experience_facts(counts):
    """Only what a test or a measurement showed moves anything; what was declared is cited as declared."""
    out = {f'demonstrated.{k}': (n, {'helped': FOR, 'not_helped': AGAINST}.get(k, NEUTRAL)) for k, n in sorted(counts['demonstrated'].items())}
    out.update({f'declared.{k}': (n, NEUTRAL) for k, n in sorted(counts['declared'].items())})
    return out
