"""What an experiment allows to say. Everything is computed again from the plan and the runs; a saved result is never believed.

Per unit, the repetitions of each arm are averaged and the improvement is variant minus baseline, with the sign turned when
lower is better. Two things must agree before one arm is called better:
- an interval for the mean improvement (paired bootstrap: the units are drawn again RESAMPLES times with the seed of the plan)
  that lies whole beyond the margin. It speaks of the size, and accepts the many ties that a metric such as "found or not" has;
- the exact sign test over the units that differ. It speaks of the direction, and is there because with few units a bootstrap is
  too sure of itself: three units that agree give an interval without width. When both arms are the same thing, so that a unit
  is as likely to go one way as the other, this test alone keeps a false BETTER at or under alpha.
`alpha` is the nominal error of each statement (one side), so the interval has a nominal confidence of 1 - 2 * alpha. It is
exact for the sign test. For the size it is approximate, and it was measured (docs/R12_EVALUACION.md): with 20 units a
difference of exactly the margin is called BETTER in 7 % of the experiments and not 5 %, and when what matters happens in
one unit of ten, the units may hold none of it and the verdict is about the rest. No method sees a case that is not there.

  BETTER, WORSE          the interval lies beyond the margin on that side, and the sign test agrees
  NO_DIFFERENCE_SHOWN    the interval lies within the margin: if there is a difference here, it is smaller than what matters
  INCONCLUSIVE           anything else, with the reason. It is not "no difference"

Units left out never help a verdict. It must stand also when each of them went as badly for it as the range of the metric
allows (`worst_case`); without a range that cannot be known, and then an experiment with exclusions has no verdict.
"""
import math, os
from pathlib import Path

import mcl_records as R
from mcl_core import text

from . import FORMAT, evaluators, plans, runs

RESAMPLES = 10_000
METHOD = f'paired-bootstrap-mean-{RESAMPLES}-and-exact-sign-test/1'
EDGE = 1e-9                                    # two numbers closer than one part in 10^9 are the same: binary rounding does not decide
MAX_LISTED = 1000
BETTER, WORSE, NO_DIFFERENCE, INCONCLUSIVE = 'BETTER', 'WORSE', 'NO_DIFFERENCE_SHOWN', 'INCONCLUSIVE'
_LIMITS = {
    'NOT_PLANNED': 'a conclusion: nobody wrote this question before measuring, so it only serves to write the next plan',
    'OTHER_FIXTURES': 'other cases than the units of this fixture',
    'RARE_CASES': 'cases rarer than about 1 in {}: these units may hold none of them',
    'OTHER_CONDITIONS': 'other conditions than those recorded here',
    'OTHER_VERSIONS': 'other versions of the capability than the one in subject',
    'VERSION_UNKNOWN': 'any exact version: a subject does not say which content was measured',
    'REAL_USE': 'real use: the data are invented',
    'INDEPENDENT_JUDGEMENT': 'an independent judgement: who wrote the cases also wrote what is measured, or it is not known',
    'NOT_CHECKED_BY_MCL': 'a measurement of MCL: a person brought the values and MCL did not see them being made'}


def sign_test(better, worse):
    """P(at least `better` of better + worse units go that way) when each is as likely to go either way. Exact."""
    n = better + worse
    return sum(math.comb(n, k) for k in range(better, n + 1)) / 2**n


def _mean(xs):
    return math.fsum(xs) / len(xs)


def bootstrap(values, alpha, *seed):
    """(low, high) for the mean of `values`; each bound at `alpha`."""
    draw, n, cut = evaluators.rng('bootstrap', *seed).random, len(values), int(alpha * RESAMPLES)
    means = sorted(math.fsum(values[int(draw() * n)] for _ in range(n)) for _ in range(RESAMPLES))
    return means[cut] / n, means[RESAMPLES - 1 - cut] / n


def _over(a, b):
    """a > b, and not only by rounding."""
    return a - b > EDGE * max(abs(a), abs(b))


def _shown(x):
    """Nine significant digits, whatever the scale of the metric. The verdict is decided on the number that is shown."""
    return float(f'{x:.9g}') + 0.0


def _judge(diffs, rule, *seed):
    """The numbers and the verdict of one improvement per unit, by the rule of a plan."""
    up, down = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    low, high = map(_shown, bootstrap(diffs, rule['alpha'], *seed))
    p_up, p_down, margin = sign_test(up, down), sign_test(down, up), rule['margin']
    if _over(low, margin):
        said = (BETTER, 'BEYOND_MARGIN') if p_up <= rule['alpha'] else (INCONCLUSIVE, 'DIRECTION_NOT_SHOWN')
    elif _over(-margin, high):
        said = (WORSE, 'BEYOND_MARGIN') if p_down <= rule['alpha'] else (INCONCLUSIVE, 'DIRECTION_NOT_SHOWN')
    elif not _over(-margin, low) and not _over(high, margin):
        said = (NO_DIFFERENCE, 'WITHIN_MARGIN')
    else:
        said = (INCONCLUSIVE, 'MARGIN_INSIDE_INTERVAL')
    return {'verdict': said[0], 'reason': said[1], 'estimate': _shown(_mean(diffs)), 'low': low, 'high': high,
            'units_better': up, 'units_worse': down, 'units_equal': len(diffs) - up - down, 'p_better': float(f'{p_up:.6g}'), 'p_worse': float(f'{p_down:.6g}')}


_NOTHING = dict.fromkeys(('estimate', 'low', 'high', 'units_better', 'units_worse', 'units_equal', 'p_better', 'p_worse'))


def _improvements(plan, log):
    """({unit: improvement}, {unit: baseline}, excluded, invalid runs per arm, equal repetitions, what is known of the units left out)."""
    names = plan['baseline']['arm'], plan['variant']['arm']
    by = {u: {a: [] for a in names} for u in plan['fixture']['units']}
    excluded, invalid, failed = [], dict.fromkeys(names, 0), set()
    for r in log:
        by[r['unit']][r['arm']].append(r['value'])
        if not r['valid']:
            invalid[r['arm']] += 1; failed.add((r['unit'], r['arm']))
            entry = {'unit': r['unit'], 'arm': r['arm'], 'reason': r['reason']}
            if entry not in excluded:
                excluded.append(entry)
    out = {e['unit'] for e in excluded}
    sign, gain, base = 1 if plan['metric']['direction'] == 'higher' else -1, {}, {}
    for u, arms in by.items():
        if u not in out and all(arms.values()):
            b, v = (_mean(arms[a]) for a in names)
            base[u] = b
            gain[u] = sign * (v - b) if _over(v, b) or _over(b, v) else 0.0
    same = plan['repetitions'] > 1 and all(len(set(xs)) == 1 for u in gain for xs in by[u].values())
    known = [tuple(None if (u, a) in failed or not by[u][a] else _mean(by[u][a]) for a in names) for u in by if u in out]
    return gain, base, excluded, invalid, same, known


def _parameters(arm):
    """The parameters in a form that can be compared: 1 and 1.0 are the same value, 1 and true are not."""
    return R.canonical({k: float(v) if plans.number(v) else v for k, v in arm['parameters'].items()}).decode()


def _worst_case(plan, gain, known, verdict):
    """The rule again, with each unit that was left out as far against `verdict` as the metric allows. An arm that was measured
    keeps its value. "No difference" has two sides, and must stand on both."""
    (low, high), sign = plan['metric']['range'], 1 if plan['metric']['direction'] == 'higher' else -1
    best, worst = (high, low) if sign > 0 else (low, high)
    for against in {BETTER: (-1,), WORSE: (1,)}.get(verdict, (-1, 1)):
        base_end, variant_end = (best, worst) if against < 0 else (worst, best)
        left = [sign * ((variant_end if v is None else v) - (base_end if b is None else b)) for b, v in known]
        said = _judge(list(gain.values()) + left, plan['decision'], plan['seed'], 'worst case', against)
        if said['verdict'] != verdict:
            break
    return {k: said[k] for k in ('verdict', 'estimate', 'low', 'high')}


def _same_arms(plan):
    a, b = plan['baseline'], plan['variant']
    return _parameters(a) == _parameters(b) and a['subject'] == b['subject']


def _question(plan):
    """What is asked, whatever the names of the arms, the fixture, the seed or the margin, unless only the names tell them apart."""
    arms, names = [plan[side] for side in ('baseline', 'variant')], _same_arms(plan)
    return R.digest([plan['evaluator'], plan['metric'], [[_parameters(a), a['subject'], a['arm'] if names else None] for a in arms]])


def _limits(n, *used, planned=True):
    """What a verdict over `n` units of these plans does not say."""
    subjects = [p[side]['subject'] for p in used for side in ('variant', 'baseline') if p[side]['subject']]
    codes = (['NOT_PLANNED'] * (not planned) + ['OTHER_FIXTURES'] + ['RARE_CASES'] * (n >= 3) + ['OTHER_CONDITIONS'] + ['OTHER_VERSIONS'] * bool(subjects)
             + ['VERSION_UNKNOWN'] * any(not (s['package_sha256'] or s['commit_sha']) for s in subjects)
             + ['REAL_USE'] * any(p['data'] != 'real' for p in used)
             + ['INDEPENDENT_JUDGEMENT'] * any(p['fixture_by_same_author'] != plans.NO for p in used)
             + ['NOT_CHECKED_BY_MCL'] * any(p['evaluator'] == plans.OUTSIDE for p in used))
    return [{'code': c, 'text': _LIMITS[c].format(n // 3)} for c in codes]


def _result(plan, log):
    names = plan['baseline']['arm'], plan['variant']['arm']
    if not any(r['arm'] == names[0] for r in log):
        raise R.RecordError('NO_BASELINE', 'there is no run of the baseline: nothing can be called better or worse')
    planned, rule, metric = len(plans.schedule(plan)), plan['decision'], plan['metric']
    gain, base, excluded, invalid, same, known = _improvements(plan, log)
    units_out, unplanned = {e['unit'] for e in excluded}, {e['reason'] for e in excluded} - set(plan['exclusions']['reasons'])
    if len(log) < planned:
        why = 'INCOMPLETE'
    elif unplanned:
        why = 'UNPLANNED_INVALID'
    elif len(units_out) > plan['exclusions']['maximum_units']:
        why = 'TOO_MANY_EXCLUDED'
    elif len(gain) < rule['minimum_units']:
        why = 'TOO_FEW_UNITS'
    else:
        why = None
    numbers, worst = {'verdict': INCONCLUSIVE, 'reason': why, **_NOTHING} if why else _judge(list(gain.values()), rule, plan['seed']), None
    if excluded and numbers['verdict'] != INCONCLUSIVE:
        if metric['range'] is None:
            numbers.update(verdict=INCONCLUSIVE, reason='EXCLUSIONS_CANNOT_BE_WEIGHED')
        else:
            worst = _worst_case(plan, gain, known, numbers['verdict'])
            if worst['verdict'] != numbers['verdict']:
                numbers.update(verdict=INCONCLUSIVE, reason='EXCLUSIONS_COULD_CHANGE_IT')
    n, same_arms = len(gain), _same_arms(plan)
    left = f'{len(units_out)} excluded' + (f' (invalid runs: {invalid[names[0]]} of the baseline, {invalid[names[1]]} of the variant)' if excluded else '')
    said = f'{numbers["verdict"]} ({numbers["reason"]}): '
    if why:
        said += f'{len(log)} of {planned} runs, {n} complete units, {left}; no number is given'
    else:
        said += (f'in these {n} units the improvement of the variant over the baseline ({metric["direction"]} is better) is {numbers["estimate"]:+.4g}, interval '
                 f'{numbers["low"]:+.4g} to {numbers["high"]:+.4g} (below zero is worse; margin {rule["margin"]:g}); better in '
                 f'{numbers["units_better"]}, worse in {numbers["units_worse"]}, equal in {numbers["units_equal"]}; {left}')
        if numbers['reason'] == 'WITHIN_MARGIN' and numbers['units_equal'] < n:
            said += '; a difference smaller than the margin is not excluded'
        if numbers['reason'] == 'EXCLUSIONS_COULD_CHANGE_IT':
            said += f'; if the units left out had gone the other way, the improvement would be {worst["estimate"]:+.4g} ({worst["verdict"]})'
        elif numbers['reason'] == 'EXCLUSIONS_CANNOT_BE_WEIGHED':
            said += '; the metric has no range, so nobody can tell how much the units left out would change it'
    if same_arms:
        said += '; the plan names no difference between the arms, so this is a control: what it should show is no difference'
    outside = plan['evaluator'] == plans.OUTSIDE
    subjects = [plan[side]['subject'] for side in ('variant', 'baseline')]
    return R.seal({
        'format': FORMAT, 'record': 'result', 'experiment': plan['experiment'], 'plan': plan['digest'], 'head': log[-1]['digest'],
        'subject': subjects[0], 'baseline_subject': subjects[1], 'baseline': names[0], 'variant': names[1],
        'identical_arms': same_arms,
        'metric': metric, **numbers, 'worst_case': worst, 'method': METHOD, 'margin': rule['margin'], 'confidence': round(1 - 2 * rule['alpha'], 9), 'n': n,
        'units_planned': len(plan['fixture']['units']), 'repetitions': plan['repetitions'], 'repetitions_identical': same,
        'runs': len(log), 'runs_planned': planned, 'excluded': excluded, 'invalid_runs': invalid,
        'order_followed': plans.UNKNOWN if outside else plans.YES,              # load() refuses a run of MCL out of its order
        'fixture': {'name': plan['fixture']['name'], 'sha256': plan['fixture']['sha256']}, 'conditions': plan['conditions'],
        'data': plan['data'], 'fixture_by_same_author': plan['fixture_by_same_author'],
        'origin': 'BROUGHT_FROM_OUTSIDE' if outside else 'RUN_BY_MCL',
        'does_not_generalize_to': _limits(n, plan), 'said': said, 'untrusted': plan['untrusted']})


def analyze(folder):
    return _result(*runs.load(folder))


def _saved_differs(folder, result):
    path = Path(folder) / 'result.json'
    if not os.path.lexists(path):
        return False
    try:
        return R.read(path) != result
    except R.RecordError:
        return True


def save(folder):
    """The result, also in result.json. A result that is already there and says something else is never replaced."""
    result = analyze(folder)
    if _saved_differs(folder, result):
        raise R.RecordError('RESULT_DIFFERS', 'the saved result is not what these runs give: some were changed or made again '
                            'after it, or another version of MCL wrote it')
    if not (Path(folder) / 'result.json').exists():
        R.write_new(Path(folder) / 'result.json', R.dumps(result), 'result')
    return result


# --- two experiments ----------------------------------------------------------------------------------------------------------

def _blocked(a, b, ra, rb):
    """Everything that keeps two experiments from being compared, as codes."""
    out = ['SAME_PLAN'] if a['digest'] == b['digest'] else []
    for code, get in (('EVALUATOR', lambda p: p['evaluator']), ('FIXTURE', lambda p: p['fixture']['sha256']), ('UNITS', lambda p: p['fixture']['units']),
                      ('METRIC', lambda p: p['metric']), ('REPETITIONS', lambda p: p['repetitions']), ('CONDITIONS', lambda p: p['conditions']),
                      ('RULE', lambda p: p['decision'])):
        if get(a) != get(b):
            out.append(code)
    x, y = a['baseline'], b['baseline']
    known = R.SAME if x['subject'] is None and y['subject'] is None else R.DIFFERENT if None in (x['subject'], y['subject']) else R.same_version(x['subject'], y['subject'])
    if _parameters(x) != _parameters(y) or known == R.DIFFERENT:
        out.append('BASELINE')
    elif known == R.UNKNOWN:
        out.append('BASELINE_VERSION_UNKNOWN')
    if not (ra and rb and ra['low'] is not None and rb['low'] is not None):
        out.append('NOT_ANALYZABLE')
    elif ra['excluded'] or rb['excluded']:
        out.append('HAS_EXCLUSIONS')
    return out


def compare(first, second):
    """The variant of the second against the variant of the first, each measured from the same baseline over the same units.
    Nobody wrote this question before measuring, so it is a hint for the next plan (`planned` is false)."""
    loaded = [runs.load(f) for f in (first, second)]
    results = []
    for plan, log in loaded:
        try:
            results.append(_result(plan, log))
        except R.RecordError as e:
            if e.code != 'NO_BASELINE':
                raise
            results.append(None)
    (a, log_a), (b, log_b) = loaded
    blocked = _blocked(a, b, *results)
    n, drift, numbers = None, None, {'verdict': None, 'reason': None, **_NOTHING}
    if not blocked:
        (ga, base_a, *_), (gb, base_b, *_) = _improvements(a, log_a), _improvements(b, log_b)
        units = [u for u in ga if u in gb]
        n = len(units)
        drift = _shown(max((abs(base_a[u] - base_b[u]) for u in units), default=0.0))
        if n < a['decision']['minimum_units']:
            blocked = ['TOO_FEW_UNITS']
        else:
            diffs = [gb[u] - ga[u] if _over(gb[u], ga[u]) or _over(ga[u], gb[u]) else 0.0 for u in units]
            numbers = _judge(diffs, a['decision'], sorted((a['digest'], b['digest'])))
    return R.seal({'format': FORMAT, 'record': 'comparison', 'first': _side(a, results[0]), 'second': _side(b, results[1]), 'comparable': not blocked,
                   'blocked_by': blocked, 'method': METHOD, **numbers, 'n': n, 'baseline_drift': drift, 'planned': False,
                   'does_not_generalize_to': _limits(n or 0, a, b, planned=False)})


def _side(plan, result):
    return {'experiment': plan['experiment'], 'plan': plan['digest'], 'head': result and result['head'], 'verdict': result and result['verdict'],
            'excluded': result and len({e['unit'] for e in result['excluded']}), 'variant': plan['variant']}


# --- a directory of experiments -------------------------------------------------------------------------------------------------

def listing(root):
    """Every experiment of a folder, whatever it said. One that cannot be read stays in the list with the reason, and the
    same question asked several times is counted: the best of many tries is not a finding."""
    root = Path(root)
    try:
        names = sorted(os.listdir(root))
    except OSError:
        raise R.RecordError('UNREADABLE', 'the folder cannot be read') from None
    folders = [n for n in names if (root / n / 'plan.json').is_file()]
    entries, questions = [], []
    for name in folders[:MAX_LISTED]:
        u = text.Untrusted()
        e = {'folder': u.token('folder', name), 'experiment': None, 'plan': None, 'state': None, 'verdict': None, 'reason': None, 'n': None, 'excluded': None,
             'invalid_runs': None, 'runs': None, 'runs_planned': None, 'said': None, 'same_question': None}
        question = None
        try:
            plan = plans.check(R.read(root / name / 'plan.json'))
            question = _question(plan)
            e.update(experiment=plan['experiment'], plan=plan['digest'], runs_planned=len(plans.schedule(plan)))
            _, log = runs.load(root / name)
            e.update(runs=len(log), invalid_runs=sum(not r['valid'] for r in log), state='ANALYZED' if log else 'NOT_RUN')
            if log:
                r = _result(plan, log)
                e.update(verdict=r['verdict'], reason=r['reason'], n=r['n'], excluded=len({x['unit'] for x in r['excluded']}), said=r['said'])
                if _saved_differs(root / name, r):
                    e.update(state='RESULT_DIFFERS')
        except R.RecordError as x:
            e.update(state=x.code)
        if e['folder'] == text.NONSTANDARD:                                     # a name with spaces or longer than a word
            e['untrusted'] = u.build()
        entries.append(e); questions.append(question)
    for e, q in zip(entries, questions):
        e['same_question'] = questions.count(q) if q else None
    verdicts = {v: sum(e['verdict'] == v for e in entries) for v in (BETTER, WORSE, NO_DIFFERENCE, INCONCLUSIVE)}
    return {'experiments': entries, 'verdicts': verdicts, 'without_verdict': sum(e['verdict'] is None for e in entries),
            'not_experiments': len(names) - len(folders), 'not_listed': max(0, len(folders) - MAX_LISTED)}
