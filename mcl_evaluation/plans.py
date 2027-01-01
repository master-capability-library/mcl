"""The plan of an experiment: written and sealed before the first run. Changing anything gives another plan.

What is compared is one variant with one baseline, on the same units, with one metric. The rule needs a margin above zero:
the smallest difference that would matter to whoever asks. A repetition is not a unit: it never adds to n.
"""
import hashlib, os, re, sqlite3, sys
from functools import lru_cache
from pathlib import Path

import mcl_records as R
from mcl_core import ids, text
from mcl_core.errors import InvalidArgument

from . import FORMAT, evaluators

OUTSIDE = 'outside'
MIN_UNITS, MAX_UNITS, MAX_REPETITIONS, MAX_RUNS = 20, 1000, 20, 4000   # why 20: docs/R12_EVALUACION.md, what the rule gets wrong
MAX_HYPOTHESIS = 1000
YES, NO, UNKNOWN = 'YES', 'NO', 'UNKNOWN'
CODE = re.compile(r'[A-Z][A-Z0-9_]{0,63}')
_HEX = re.compile(r'[0-9a-f]{64}')
_COMMIT = re.compile(r'[0-9a-f]{7,64}')
_ROOT = Path(__file__).resolve().parents[1]
_MEASURED = ('mcl_core', 'mcl_library', 'mcl_records', 'mcl_evaluation')
_SCHEMA = ('001.sql', 'base_schema.py', 'db_identity.py', 'migrate.py')   # and code/migrations: what a library is made with
_SUBJECT = ('observation_id', 'package_sha256', 'skill_md_sha256', 'commit_sha')
_PLAN = {'format', 'record', 'experiment', 'evaluator', 'baseline', 'variant', 'metric', 'fixture', 'repetitions', 'seed', 'order',
         'decision', 'exclusions', 'conditions', 'data', 'fixture_by_same_author', 'untrusted', 'digest'}
_LOCAL = {'experiment', 'hypothesis', 'evaluator', 'baseline', 'variant', 'metric', 'fixture', 'repetitions', 'seed', 'order', 'decision',
          'exclusions'}


def _need(ok, what):
    if not ok:
        raise R.RecordError('BAD_PLAN', what)


def _keys(value, keys, what, optional=()):
    _need(isinstance(value, dict) and set(keys) <= set(value) <= set(keys) | set(optional), what)


def _whole(value, low, high):
    return type(value) is int and low <= value <= high


def number(value):
    """A finite int or float of a sensible size; True is not a measurement."""
    return type(value) in (int, float) and -1e12 <= value <= 1e12


# --- under which conditions ---------------------------------------------------------------------------------------------------

def measured():
    """The code that an evaluator of this package can run. Nothing else of `code/`: what does not travel in the package
    would make an installation a different product."""
    code = _ROOT / 'code'
    found = [f for folder in [_ROOT / m for m in _MEASURED] + [code / 'migrations'] for f in folder.rglob('*')] + [code / n for n in _SCHEMA]
    return sorted((f for f in found if f.suffix in ('.py', '.sql') and '__pycache__' not in f.parts), key=lambda f: f.relative_to(_ROOT).as_posix())


@lru_cache(maxsize=None)
def product_sha256():
    """One digest over the code that an evaluator of this package can run, whatever the line endings of the checkout. It
    also changes with an edit that nobody committed, which a commit does not."""
    return R.digest([[f.relative_to(_ROOT).as_posix(), hashlib.sha256(f.read_bytes().replace(b'\r\n', b'\n')).hexdigest()] for f in measured()])


def here(commit=None):
    system = '.'.join(str(n) for n in sys.getwindowsversion()[:3]) if os.name == 'nt' else os.uname().release
    return {'python': '.'.join(str(n) for n in sys.version_info[:3]), 'system': text.token(f'{sys.platform}-{system}'[:64]) or sys.platform,
            'sqlite': sqlite3.sqlite_version, 'product_sha256': product_sha256(), 'commit': commit or UNKNOWN}


# --- the plan -----------------------------------------------------------------------------------------------------------------

def subject_ok(s):
    if s is None:
        return True
    if not isinstance(s, dict) or set(s) != set(_SUBJECT):
        return False
    try:
        ids.parse(s['observation_id'])
    except InvalidArgument:
        return False
    return (all(s[k] is None or isinstance(s[k], str) and _HEX.fullmatch(s[k]) for k in ('package_sha256', 'skill_md_sha256'))
            and (s['commit_sha'] is None or bool(text.token(s['commit_sha']))))


def _plain(parameters):
    return isinstance(parameters, dict) and len(parameters) <= 20 and all(
        text.token(k) and (v is None or type(v) is bool or number(v) or v == '' or bool(text.token(v))) for k, v in parameters.items())


def _arm(value, what):
    _keys(value, ('arm', 'parameters'), f'the {what} has a name (arm) and parameters', ('subject',))
    out = {'subject': None, **value}
    _need(text.token(out['arm']), f'the name of the {what} is one word')
    _need(_plain(out['parameters']), f'the parameters of the {what} are words and numbers')
    _need(subject_ok(out['subject']), f'the subject of the {what} is the one `subject` prints, or null')
    return out


def make(spec):
    """The sealed plan of what a person wrote. For a local evaluator the fixture is generated now, and its digest, its units
    and the conditions of this computer are written by MCL and not by the person."""
    _need(isinstance(spec, dict), 'a specification is a JSON object')
    name = spec.get('evaluator')
    local = evaluators.LOCAL.get(name) if isinstance(name, str) else None
    _need(local or name == OUTSIDE, 'the evaluator is "outside" or one of those that `evaluators` lists')
    if local:
        _keys(spec, _LOCAL, 'a key is missing or unknown in the specification for a local evaluator', ('commit',))
        _need(spec.get('commit') is None or isinstance(spec['commit'], str) and _COMMIT.fullmatch(spec['commit']), 'the commit is hexadecimal')
        _need(spec['metric'] == {'name': local.metric['name']}, 'this evaluator has one metric; give only its name')
        _keys(spec['fixture'], ('parameters',), 'the fixture of a local evaluator has only parameters')
        fixture = build_fixture(local, spec['fixture']['parameters'])
        body = {'metric': dict(local.metric), 'fixture': {'name': name, 'sha256': R.digest(fixture), 'units': local.units(fixture),
                                                         'parameters': spec['fixture']['parameters']},
                'conditions': here(spec.get('commit')), 'data': local.data, 'fixture_by_same_author': local.same_author}
    else:
        _keys(spec, _LOCAL | {'conditions', 'data', 'fixture_by_same_author'}, 'a key is missing or unknown in the specification')
        body = {k: spec[k] for k in ('metric', 'fixture', 'conditions', 'data', 'fixture_by_same_author')}
        _keys(body['fixture'], ('name', 'sha256', 'units'), 'the fixture has a name, a sha256 and its units')
        body['fixture'] = {**body['fixture'], 'parameters': {}}
    _need(isinstance(spec['hypothesis'], str) and text.visible(spec['hypothesis']), 'the hypothesis is a sentence')
    plan = R.seal({'format': FORMAT, 'record': 'plan', 'experiment': spec['experiment'], 'evaluator': name,
                   'baseline': _arm(spec['baseline'], 'baseline'), 'variant': _arm(spec['variant'], 'variant'), **body,
                   **{k: spec[k] for k in ('repetitions', 'seed', 'order', 'decision', 'exclusions')},
                   'untrusted': text.Untrusted().text('hypothesis', spec['hypothesis'], MAX_HYPOTHESIS).build()})
    return check(plan)


def build_fixture(local, parameters):
    try:
        return local.fixture(parameters)
    except (ValueError, TypeError, KeyError):
        raise R.RecordError('BAD_PLAN', 'the evaluator does not accept these parameters for its fixture') from None


def check(plan):
    """The plan if it is one and nobody changed it; RecordError otherwise. The same check for our plans and for others'."""
    _need(isinstance(plan, dict) and plan.get('format') == FORMAT and plan.get('record') == 'plan', f'this is not a plan of {FORMAT}')
    if not R.intact(plan):
        raise R.RecordError('PLAN_ALTERED', 'the plan is not the one that was sealed')
    _keys(plan, _PLAN, 'a key is missing or unknown in the plan')
    _need(text.token(plan['experiment']) and not set(plan['experiment']) & set('/:'), 'the name of the experiment is one word')
    local = evaluators.LOCAL.get(plan['evaluator']) if isinstance(plan['evaluator'], str) else None
    _need(local or plan['evaluator'] == OUTSIDE, 'the evaluator is "outside" or one of this MCL')
    a, b = _arm(plan['baseline'], 'baseline'), _arm(plan['variant'], 'variant')
    _need(a['arm'] != b['arm'], 'the baseline and the variant have different names')
    m = plan['metric']
    _keys(m, ('name', 'direction', 'unit', 'range'), 'the metric has name, direction, unit and range')
    _need(text.token(m['name']) and text.token(m['unit']) and m['direction'] in ('higher', 'lower'),
          'the metric has one name, one unit and a direction: higher or lower is better')
    _need(m['range'] is None or isinstance(m['range'], list) and len(m['range']) == 2 and all(map(number, m['range']))
          and m['range'][0] < m['range'][1], 'the range of the metric is null or [lowest, highest]')
    f = plan['fixture']
    _keys(f, ('name', 'sha256', 'units', 'parameters'), 'the fixture has a name, a sha256, its units and parameters')
    _need(text.token(f['name']) and isinstance(f['sha256'], str) and _HEX.fullmatch(f['sha256']), 'the fixture has a name and a sha256')
    units = f['units']
    _need(isinstance(units, list) and MIN_UNITS <= len(units) <= MAX_UNITS and all(map(text.token, units)) and len(set(units)) == len(units),
          f'a fixture has between {MIN_UNITS} and {MAX_UNITS} units, each with its own name: with fewer no verdict is possible, and '
          'repeating a unit does not make it two')
    _need(_plain(f['parameters']), 'the parameters of the fixture are words and numbers')
    _need(_whole(plan['repetitions'], 1, MAX_REPETITIONS) and 2 * len(units) * plan['repetitions'] <= MAX_RUNS,
          f'between 1 and {MAX_REPETITIONS} repetitions and at most {MAX_RUNS} runs')
    _need(_whole(plan['seed'], 0, 2**53), 'the seed is a whole number')
    _need(plan['order'] in ('alternated', 'seeded'), 'the order is alternated or seeded')
    d = plan['decision']
    _keys(d, ('margin', 'alpha', 'minimum_units'), 'the decision has margin, alpha and minimum_units')
    _need(number(d['margin']) and d['margin'] > 0, 'the margin is above zero: the smallest difference that matters')
    _need(number(d['alpha']) and 0.001 <= d['alpha'] <= 0.1, 'alpha is between 0.001 and 0.1')
    _need(_whole(d['minimum_units'], MIN_UNITS, len(units)), f'minimum_units is between {MIN_UNITS} and the units of the fixture')
    x = plan['exclusions']
    _keys(x, ('reasons', 'maximum_units'), 'the exclusions have reasons and maximum_units')
    _need(isinstance(x['reasons'], list) and len(x['reasons']) <= 20 and all(isinstance(r, str) and CODE.fullmatch(r) for r in x['reasons'])
          and _whole(x['maximum_units'], 0, len(units) // 5), 'a reason of exclusion is a word in capitals, and at most one unit in five may be '
          'left out: with more, the result is about the units that somebody chose')
    _need(conditions_ok(plan['conditions']), 'the conditions are words: at least one, at most 20')
    _need(plan['data'] in ('synthetic', 'simulated', 'real'), 'the data are synthetic, simulated or real')
    _need(plan['fixture_by_same_author'] in (YES, NO, UNKNOWN), 'fixture_by_same_author is YES, NO or UNKNOWN')
    if local:                                  # a plan sealed by hand could make MCL sign invented values as real ones
        _need(m == local.metric and (plan['data'], plan['fixture_by_same_author']) == (local.data, local.same_author) and f['name'] == plan['evaluator'],
              'the metric, the data and the author of the cases of an evaluator of MCL are the ones that it declares')
        _need(a['subject'] is None and b['subject'] is None, 'the evaluators of MCL measure MCL and open no capability: they say nothing about one')
    u = plan['untrusted']
    _need(isinstance(u, dict) and isinstance(u.get('hypothesis'), str), 'the hypothesis is a sentence')
    clean = text.Untrusted().text('hypothesis', u['hypothesis'], MAX_HYPOTHESIS).build()
    _need(u['hypothesis'] and set(u) == set(clean) and all(u[k] == clean[k] for k in ('trust', 'hypothesis'))
          and u['truncated'] in ([], ['hypothesis']) and isinstance(u['injection_signals'], list) and len(u['injection_signals']) <= 20
          and all(map(text.token, u['injection_signals'])) and set(clean['injection_signals']) <= set(u['injection_signals']),
          'the hypothesis is clean text')
    return plan


def conditions_ok(value):
    return isinstance(value, dict) and 1 <= len(value) <= 20 and all(text.token(k) and text.token(v) for k, v in value.items())


def schedule(plan):
    """Every run in the order of the plan: [(unit, repetition, arm)]. The two arms of a pair go together, so that a drift of
    the computer touches both, and each arm goes first in half of the pairs."""
    names, out = (plan['baseline']['arm'], plan['variant']['arm']), []
    for rep in range(1, plan['repetitions'] + 1):
        units = list(plan['fixture']['units'])
        first = [(n + rep + 1) % 2 for n in range(len(units))]                    # the odd unit out changes side each repetition
        if plan['order'] == 'seeded':
            draw = evaluators.rng('order', plan['seed'], rep).random
            units, first = (sorted(xs, key=lambda _x: draw()) for xs in (units, first))
        for unit, f in zip(units, first):
            out += [(unit, rep, names[f]), (unit, rep, names[1 - f])]
    return out
