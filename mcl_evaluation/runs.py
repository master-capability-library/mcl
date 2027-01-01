"""The folder of an experiment: plan.json, one file per run in runs/ and, if somebody saved it, result.json.

A run is written once under a name that nobody uses, names the plan and the run before it, and is never edited: a wrong
one stays with its reason. Erasing or changing one breaks the chain; erasing the last ones leaves planned runs without
a file. What the chain cannot show: whoever erases the folder, or writes all of it again from some run on, leaves no trace
in it. Only a copy of the digest kept somewhere else (`head` in a result that was shared) shows that.
"""
import os, re
from pathlib import Path

import mcl_records as R
from mcl_core import text

from . import FORMAT, evaluators, plans

_NAME = re.compile(r'\d{5}\.json')
_RUN = {'format', 'record', 'plan', 'fixture_sha256', 'seq', 'previous', 'unit', 'repetition', 'arm', 'valid', 'reason', 'detail', 'value',
        'source', 'conditions', 'subject', 'digest'}
_OUTSIDE = {'format', 'record', 'plan', 'fixture_sha256', 'conditions', 'subjects', 'results'}
LOCAL, BROUGHT = 'local', 'outside'


def _bad(what, code='BAD_RUN'):
    raise R.RecordError(code, what)


def _arms(plan):
    return {plan[side]['arm']: plan[side] for side in ('baseline', 'variant')}


def _same_subject(mine, other):
    """None if the version that was measured is the planned one, else the reason. A plan that names no exact version accepts
    the same observation, and the result carries the same doubt."""
    if not plans.subject_ok(other):
        return 'the capability that the runs name is not one'
    if mine is None or other is None:
        return None if mine is other else 'the runs say another capability than the plan'
    if mine == other or R.same_version(mine, other) == R.SAME:
        return None
    return 'the runs are of another version of the capability, or do not say which'


def value_ok(plan, value):
    r = plan['metric']['range']
    return plans.number(value) and (r is None or r[0] <= value <= r[1])


def record(plan, seq, previous, unit, repetition, arm, *, value=None, reason=None, detail=None, source=BROUGHT):
    """One sealed run. With a reason the run is invalid, and it keeps the value that it had."""
    return R.seal({'format': FORMAT, 'record': 'run', 'plan': plan['digest'], 'fixture_sha256': plan['fixture']['sha256'], 'seq': seq,
                   'previous': previous, 'unit': unit, 'repetition': repetition, 'arm': arm, 'valid': reason is None, 'reason': reason,
                   'detail': detail, 'value': None if value is None else float(value) + 0.0, 'source': source,
                   'conditions': plan['conditions'], 'subject': _arms(plan)[arm]['subject']})


def create(folder, plan):
    plans.check(plan)
    folder = Path(folder)
    try:
        folder.mkdir(); (folder / 'runs').mkdir()
    except OSError:
        raise R.RecordError('DESTINATION', 'an experiment gets a new folder inside one that exists') from None
    try:
        R.write_new(folder / 'plan.json', R.dumps(plan), 'plan')
    except BaseException:
        for d in (folder / 'runs', folder):                                     # both are ours, and rmdir only removes an empty one
            d.rmdir()
        raise
    return {'experiment': plan['experiment'], 'plan': plan['digest'], 'units': len(plan['fixture']['units']), 'runs_planned': len(plans.schedule(plan))}


def _names(folder):
    """The names of the runs, all of them and nothing else. A temporary that a dead process left starts with a point."""
    try:
        names = sorted(n for n in os.listdir(folder) if not n.startswith('.'))
    except OSError:
        _bad('the folder of the runs cannot be read', 'UNREADABLE')
    if not all(_NAME.fullmatch(n) for n in names):
        _bad('there is a file among the runs that is not a run', 'UNEXPECTED_FILE')
    if names != [f'{n:05d}.json' for n in range(1, len(names) + 1)]:
        _bad('a run is missing: the numbers have a gap', 'RUN_MISSING')
    return names


def load(folder):
    """(plan, runs) with everything checked again, or RecordError with the first thing that is wrong."""
    folder = Path(folder)
    if not (folder / 'plan.json').is_file():
        _bad('there is no plan in this folder', 'NO_PLAN')
    plan = plans.check(R.read(folder / 'plan.json'))
    order, names = plans.schedule(plan), _names(folder / 'runs')
    cells, arms, previous, log = set(order), _arms(plan), plan['digest'], []
    if len(names) > len(order):
        _bad('there are more runs than the plan has')
    for n, name in enumerate(names, 1):
        r = R.read(folder / 'runs' / name)
        if not R.intact(r):
            _bad('a run is not the one that was recorded', 'RUN_ALTERED')
        if set(r) != _RUN or r['format'] != FORMAT or r['record'] != 'run':
            _bad('a file among the runs is not a run of this contract')
        if r['plan'] != plan['digest']:
            _bad('the runs belong to another plan: it changed after the first run, or they were copied here', 'PLAN_CHANGED')
        if r['previous'] != previous or type(r['seq']) is not int or r['seq'] != n:
            _bad('a run does not follow the one before it: one was erased, moved or rewritten', 'CHAIN_BROKEN')
        if r['fixture_sha256'] != plan['fixture']['sha256']:
            _bad('a run was made with another fixture', 'OTHER_FIXTURE')
        if r['conditions'] != plan['conditions']:
            _bad('a run was made under other conditions', 'OTHER_CONDITIONS')
        cell = (r['unit'], r['repetition'], r['arm'])
        if not (isinstance(cell[0], str) and type(cell[1]) is int and isinstance(cell[2], str)) or cell not in cells:
            _bad('a run is not one of the plan, or it is there twice')
        cells.discard(cell)
        why = _same_subject(arms[r['arm']]['subject'], r['subject'])
        if why:
            _bad(why, 'OTHER_VERSION')
        if (r['valid'] is not (r['reason'] is None) or r['source'] not in (LOCAL, BROUGHT) or not (r['detail'] is None or text.token(r['detail']))
                or not (r['reason'] is None or isinstance(r['reason'], str) and plans.CODE.fullmatch(r['reason']))
                or not (value_ok(plan, r['value']) if r['valid'] else r['value'] is None or plans.number(r['value']))):
            _bad('a run has a value or a reason that is not one')
        if (r['source'] == LOCAL) is (plan['evaluator'] == plans.OUTSIDE) or (r['source'] == LOCAL and cell != order[n - 1]):
            _bad('a run does not come from the evaluator of the plan, or not in its order')
        log.append(r); previous = r['digest']
    return plan, log


def _append(folder, plan, log, new):
    """Write the runs in `new` ((unit, repetition, arm), fields) after those in `log`. A name that somebody took meanwhile
    stops everything: two writers never share a place in the chain."""
    previous, n, invalid = (log[-1]['digest'] if log else plan['digest']), len(log), 0
    for cell, fields in new:
        n += 1
        r = record(plan, n, previous, *cell, **fields)
        R.write_new(Path(folder) / 'runs' / f'{n:05d}.json', R.dumps(r), 'run')
        previous = r['digest']; invalid += not r['valid']
    return {'recorded': n - len(log), 'invalid': invalid, 'pending': len(plans.schedule(plan)) - n}


# --- evaluators of this package ----------------------------------------------------------------------------------------------

def _changed_conditions(plan):
    """What is different here. The commit was declared and cannot be measured; product_sha256 covers it."""
    now = {**plans.here(), 'commit': plan['conditions'].get('commit')}
    return sorted(k for k in now.keys() | plan['conditions'].keys() if now.get(k) != plan['conditions'].get(k))


def _evaluator(plan):
    local = evaluators.LOCAL.get(plan['evaluator'])
    if not local:
        _bad('the results of this experiment come from outside: use `pending` and `add`', 'NOT_LOCAL')
    fixture = plans.build_fixture(local, plan['fixture']['parameters'])
    if R.digest(fixture) != plan['fixture']['sha256'] or local.units(fixture) != plan['fixture']['units'] or plan['metric'] != local.metric:
        _bad('the evaluator no longer gives the fixture or the metric of the plan', 'OTHER_FIXTURE')
    return local, fixture


def _measure(plan, local, fixture, cells):
    arms = _arms(plan)
    with local.session(fixture) as measure:
        for unit, repetition, arm in cells:
            value = reason = detail = None
            try:
                value = measure(unit, repetition, arm, arms[arm]['parameters'])
            except Exception as e:                                              # a failure is a run too
                reason, detail = 'EVALUATOR_ERROR', text.token(type(e).__name__)
            if reason is None and not value_ok(plan, value):
                value, reason = None, 'BAD_VALUE'
            yield (unit, repetition, arm), {'value': value, 'reason': reason, 'detail': detail, 'source': LOCAL}


def run(folder):
    """Measure what is pending, in the order of the plan. An interrupted run goes on where it stopped."""
    plan, log = load(folder)
    local, fixture = _evaluator(plan)
    if _changed_conditions(plan):
        _bad('this computer, this Python or this MCL is not the one of the plan: write another plan', 'OTHER_CONDITIONS')
    return _append(folder, plan, log, _measure(plan, local, fixture, plans.schedule(plan)[len(log):]))


def reproduce(folder):
    """Measure every recorded run again and compare, also on another computer or with another MCL: it says what is different
    there. Writes nothing."""
    plan, log = load(folder)
    local, fixture = _evaluator(plan)
    again = _measure(plan, local, fixture, [(r['unit'], r['repetition'], r['arm']) for r in log])
    different = [{'seq': r['seq'], 'unit': r['unit'], 'arm': r['arm'], 'recorded': r['value'], 'now': f['value'], 'reason': f['reason']}
                 for r, (_cell, f) in zip(log, again) if (r['value'], r['reason']) != (f['value'], f['reason'])]
    return {'reproduced': bool(log) and not different, 'runs': len(log), 'different': different, 'conditions_that_differ': _changed_conditions(plan)}


# --- results from outside ----------------------------------------------------------------------------------------------------

def pending(folder):
    """The file that `add` reads, with everything written except the values."""
    plan, log = load(folder)
    if plan['evaluator'] != plans.OUTSIDE:
        _bad('MCL measures this experiment: use `run`', 'NOT_OUTSIDE')
    done = {(r['unit'], r['repetition'], r['arm']) for r in log}
    return {'format': FORMAT, 'record': 'outside-results', 'plan': plan['digest'], 'fixture_sha256': plan['fixture']['sha256'],
            'conditions': plan['conditions'], 'subjects': {arm: a['subject'] for arm, a in _arms(plan).items()},
            'results': [{'unit': u, 'repetition': r, 'arm': a, 'value': None} for u, r, a in plans.schedule(plan) if (u, r, a) not in done]}


def add(folder, doc):
    """Record results that somebody measured elsewhere. All of them are checked before the first is written."""
    plan, log = load(folder)
    if plan['evaluator'] != plans.OUTSIDE:
        _bad('MCL measures this experiment: use `run`', 'NOT_OUTSIDE')
    if not isinstance(doc, dict) or set(doc) != _OUTSIDE or doc['format'] != FORMAT or doc['record'] != 'outside-results':
        _bad('this is not the file that `pending` prints')
    for key, mine, code, what in (('plan', plan['digest'], 'OTHER_PLAN', 'plan'), ('conditions', plan['conditions'], 'OTHER_CONDITIONS', 'conditions'),
                                  ('fixture_sha256', plan['fixture']['sha256'], 'OTHER_FIXTURE', 'fixture')):
        if doc[key] != mine:
            _bad(f'these results have another {what} than the experiment', code)
    arms = _arms(plan)
    if not isinstance(doc['subjects'], dict) or set(doc['subjects']) != set(arms) or not isinstance(doc['results'], list) or not doc['results']:
        _bad('this is not the file that `pending` prints')
    for arm, a in arms.items():
        theirs = doc['subjects'][arm]
        why = _same_subject(a['subject'], theirs)
        if why:
            _bad(why, 'OTHER_VERSION')
    planned, done, new = set(plans.schedule(plan)), {(r['unit'], r['repetition'], r['arm']) for r in log}, []
    for r in doc['results']:
        if not isinstance(r, dict) or not {'unit', 'repetition', 'arm', 'value'} <= set(r) <= {'unit', 'repetition', 'arm', 'value', 'invalid', 'detail'}:
            _bad('a result has unit, repetition, arm and value, and if it is invalid also the reason (invalid)')
        cell = (r['unit'], r['repetition'], r['arm'])
        if not (isinstance(cell[0], str) and type(cell[1]) is int and isinstance(cell[2], str)) or cell not in planned:
            _bad('a result is not one of the plan')
        if cell in done:
            _bad('that run was already recorded: a run is made once, and an invalid one stays', 'ALREADY_RECORDED')
        reason, detail = r.get('invalid'), r.get('detail')
        if 'invalid' in r and not (isinstance(reason, str) and plans.CODE.fullmatch(reason)) or not (detail is None or text.token(detail)):
            _bad('the reason of an invalid run is a word in capitals')
        if not (value_ok(plan, r['value']) if reason is None else r['value'] is None or plans.number(r['value'])):
            _bad('a value is missing, is not a number or is outside the range of the metric')
        done.add(cell); new.append((cell, {'value': r['value'], 'reason': reason, 'detail': detail, 'source': BROUGHT}))
    return _append(folder, plan, log, new)
