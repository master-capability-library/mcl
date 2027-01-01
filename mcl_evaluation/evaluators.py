"""The evaluators that MCL can run by itself: deterministic, local, without models. They are found by name in LOCAL.

Both write their own fixture from a seed, so whoever wrote the fixture wrote also what is measured: a result shows that
the machinery works and how MCL behaves on THESE invented texts, not how well it serves the questions of real people.
"""
import contextlib, random, tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import mcl_records as R


@dataclass(frozen=True)
class Evaluator:
    about: str
    metric: dict
    data: str                                  # synthetic: MCL really runs, on invented data. simulated: the values are invented too
    same_author: str
    fixture: Callable[[dict], Any]             # parameters -> a JSON value; its digest is the digest of the fixture
    units: Callable[[Any], list]
    session: Callable[[Any], Any]              # fixture -> context manager that gives measure(unit, repetition, arm, parameters)


def rng(*parts):
    """A generator that depends only on `parts`. Only random() is used from it: Python promises that sequence in every version."""
    return random.Random(int(R.digest(list(parts)), 16))


def _whole(p, key, low, high):
    if type(p[key]) is not int or not low <= p[key] <= high:
        raise ValueError(key)
    return p[key]


def _only(p, *keys):
    if not isinstance(p, dict) or set(p) != set(keys):
        raise ValueError('parameters')


# --- seeded-noise: controls whose answer is known beforehand --------------------------------------------------------------------

def _noise_fixture(p):
    _only(p, 'seed', 'units', 'noise')
    if type(p['noise']) not in (int, float) or not 0 <= p['noise'] <= 1000:
        raise ValueError('noise')
    draw = rng('noise-units', _whole(p, 'seed', 0, 2**53)).random
    return {'seed': p['seed'], 'noise': p['noise'], 'units': [{'unit': f'n{i:03d}', 'level': round(draw(), 6)} for i in range(_whole(p, 'units', 1, 1000))]}


@contextlib.contextmanager
def _noise_session(fixture):
    level = {u['unit']: u['level'] for u in fixture['units']}

    def measure(unit, repetition, arm, parameters):
        _only(parameters, 'effect')
        shake = 2 * rng('noise', fixture['seed'], unit, repetition, arm).random() - 1
        return level[unit] + parameters['effect'] + fixture['noise'] * shake
    yield measure


# --- library-search: is what a question asks for among the first ten results of MCL? ----------------------------------------------

_ACTIONS = {'extract': 'pull', 'convert': 'turn', 'review': 'inspect', 'generate': 'create', 'translate': 'localize', 'summarize': 'condense',
            'validate': 'verify', 'format': 'arrange', 'compare': 'contrast', 'schedule': 'plan'}
_OBJECTS = ('tables', 'invoices', 'changelogs', 'diagrams', 'contracts', 'commits', 'spreadsheets', 'transcripts', 'certificates', 'recipes',
            'datasets', 'subtitles', 'maps', 'surveys', 'calendars')
_CONTEXTS = ('in PDF files', 'for small teams', 'from the command line', 'with a written checklist', 'without losing the original', 'step by step',
             'for legal departments', 'in several languages')
_QUESTIONS = ('How can I {a} the {o} of my project?', 'I need something to {a} {o}', 'Is there a skill that can {a} {o} for me?', '{a} {o}',
              'What should I use when I have to {a} many {o} every week?')


def _search_fixture(p):
    """`skills` invented capabilities (an action on an object, in a context) and `questions` about one of them each. One
    question in four names the action with another word. What answers a question is known by construction and not by looking
    for its words: every capability with that action and that object."""
    _only(p, 'seed', 'skills', 'questions')
    draw = rng('search', _whole(p, 'seed', 0, 2**53)).random
    pick = lambda xs: xs[int(draw() * len(xs))]  # noqa: E731
    skills, questions = [], []
    for i in range(_whole(p, 'skills', 1, 2000)):
        a, o, c = pick(list(_ACTIONS)), pick(_OBJECTS), pick(_CONTEXTS)
        skills.append({'folder': f's{i:04d}', 'name': f'{o}-helper-{i:04d}', 'description': f'{a.capitalize()} {o} {c}', 'does': [a, o]})
    for i in range(_whole(p, 'questions', 1, 1000)):
        a, o = pick(skills)['does']
        word = _ACTIONS[a] if draw() < 0.25 else a
        questions.append({'unit': f'q{i:03d}', 'text': pick(_QUESTIONS).format(a=word, o=o),
                          'answers': [s['folder'] for s in skills if s['does'] == [a, o]]})
    return {'skills': skills, 'questions': questions}


@contextlib.contextmanager
def _search_session(fixture):
    """The invented capabilities go through the real import into a library of their own, in a temporary folder that is
    removed at the end, and every question goes through the real engine."""
    from mcl_core import Engine
    from mcl_library import library, skills_import
    with tempfile.TemporaryDirectory(prefix='mcl-evaluation-', ignore_cleanup_errors=True) as d:
        root, db = Path(d, 'skills'), Path(d, 'library.sqlite')
        for s in fixture['skills']:
            (root / s['folder']).mkdir(parents=True)
            (root / s['folder'] / 'SKILL.md').write_bytes(f'---\nname: {s["name"]}\ndescription: {s["description"]}\n---\n{s["folder"]}\n'.encode())
        library.create(db)
        report, c = skills_import.scan(root, label='fixture'), library.open_for_write(db)
        try:
            skills_import.apply(c, report)
        finally:
            c.close()
        folder = {'mcl:obs:local:' + a['source_id']: a['locator'].split('/')[1] for a in report['accepted']}
        asked = {q['unit']: q for q in fixture['questions']}
        with Engine(str(db)) as engine:
            def measure(unit, repetition, arm, parameters):
                """1 when the first result answers, 1/2 when the second does, and so on; 0 when none of the first ten does."""
                _only(parameters, 'match', 'add')
                q = asked[unit]
                found = engine.search(' '.join(filter(None, (q['text'], parameters['add']))), match=parameters['match'], limit=10, include_total=False)
                ranks = [n for n, i in enumerate(found['items'], 1) if folder[i['id']] in q['answers']]
                return 1 / ranks[0] if ranks else 0.0
            yield measure


LOCAL = {
    'library-search': Evaluator(
        'Questions in plain English about an invented library. Parameters of an arm: match (all, any, auto) and add (a word added to every question, or "").',
        {'name': 'reciprocal_rank_at_10', 'direction': 'higher', 'unit': 'fraction', 'range': [0, 1]}, 'synthetic', 'YES',
        _search_fixture, lambda f: [q['unit'] for q in f['questions']], _search_session),
    'seeded-noise': Evaluator(
        'Controls: a level per unit, a seeded noise and the effect that the arm plants. Parameter of an arm: effect.',
        {'name': 'value', 'direction': 'higher', 'unit': 'arbitrary', 'range': None}, 'simulated', 'YES',
        _noise_fixture, lambda f: [u['unit'] for u in f['units']], _noise_session),
}
