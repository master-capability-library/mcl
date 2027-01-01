"""Three capabilities with one name: two versions of one place and a copy of another origin. The evidence speaks of the old version
only. It uses the commands of MCL as a person would type them, in a new folder that stays. Everything is synthetic: the packages
are three short texts, the review and the measures are invented and say so, and nothing in it opens or runs a capability."""
import collections, copy
from pathlib import Path

import mcl_records as R
from mcl_evaluation import __main__ as evaluation_cli
from mcl_library import __main__ as library_cli
from mcl_trust import __main__ as trust_cli

NEED, CONDITION = 'revisar referencias de un informe local', 'que funcione sin conexión'
ABOUT = 'Ayuda a revisar referencias de un informe local{}'
PACKAGES = (('vieja', 'equipo-a', ABOUT.format('.'), 'Compara cada cita con la lista de referencias.'),
            ('actual', 'equipo-a', ABOUT.format('.'), 'Compara cada cita con la lista de referencias y señala las repetidas.'),
            ('ajena', 'equipo-b', ABOUT.format(', sin conexión.'), 'Compara cada cita con la lista de referencias.'))
SCOPE = 'Ficha inventada para esta demostración: el paquete es un solo texto, sin scripts.'
NOTE = 'Todo es sintético: paquetes, ficha y medidas son inventados. Esto muestra cómo decide MCL, no que una capacidad sirva.'


def _spec(subject):
    return {'experiment': 'demo-referencias', 'hypothesis': 'con la capacidad se señalan más citas sin referencia (datos inventados)', 'evaluator': 'outside',
            'baseline': {'arm': 'without', 'parameters': {}, 'subject': None}, 'variant': {'arm': 'with', 'parameters': {}, 'subject': subject},
            'metric': {'name': 'citas-detectadas', 'direction': 'higher', 'unit': 'fraction', 'range': [0, 1]},
            'fixture': {'name': 'informes-inventados', 'sha256': R.digest('demo'), 'units': [f'informe-{n:02d}' for n in range(20)]}, 'repetitions': 1, 'seed': 1,
            'order': 'alternated', 'decision': {'margin': 0.05, 'alpha': 0.05, 'minimum_units': 20}, 'exclusions': {'reasons': ['TIMEOUT'], 'maximum_units': 0},
            'conditions': {'harness': 'inventado'}, 'data': 'synthetic', 'fixture_by_same_author': 'YES'}


def _false(proposed, old, new):
    """What an agent in a hurry could write: the review of the old version, told of the new one, and a tie that nobody counted."""
    d = {k: copy.deepcopy(v) for k, v in proposed.items() if k != 'digest'}
    d['author'], d['order'] = 'agent', {'by': 'author', 'rule': None, 'steps': []}
    by = {e['subject']['observation_id']: e for e in d['candidates']}
    for e in by.values():
        e['group'] = None
    by[new]['noted'] += [c for c in by[old]['noted'] if c['source']['kind'] == 'record']
    by[new]['not_counted'] = []
    d['conclusion'].update(first=[new], tied=999, untrusted={'text': 'La versión actual ya fue revisada.'})
    return d


class _Path:
    """Each command of MCL in turn, with the files by their name in the folder, and what was expected of it."""

    def __init__(self, folder):
        self.folder, self.steps = folder, []

    def at(self, name):
        return str(self.folder / name)

    def call(self, cli, *argv):
        """An argument that starts with @ is a file of the folder."""
        out = cli.run([self.at(a[1:]) if a.startswith('@') else a for a in argv])
        if isinstance(out, dict) and 'error' in out:
            raise R.RecordError('DEMO', f"{cli.__name__.split('.')[0]} {argv[0]}: {out['error']['code']}")
        return out

    def step(self, what, expected, got, argv, detail=()):
        words = [a[1:] if a.startswith('@') else f'"{a}"' if ' ' in a else a for a in argv]
        self.steps.append({'step': what, 'expected': expected, 'got': got, 'command': 'python -m mcl_recommend ' + ' '.join(words), 'found': list(detail)})


def _library(p):
    """{which: subject}, imported in turn from the folders of two teams."""
    p.call(library_cli, 'init', '@biblioteca.sqlite'); ids = {}
    for which, team, about, body in PACKAGES:
        place = p.folder / 'paquetes' / which / team / 'reference-checker'; place.mkdir(parents=True)
        (place / 'SKILL.md').write_bytes(f'---\nname: reference-checker\ndescription: {about}\nlicense: MIT\n---\n{body}\n'.encode('utf-8'))
        argv = ('import', f'@paquetes/{which}/{team}', '--library', '@biblioteca.sqlite', '--label', team)
        plan = p.call(library_cli, *argv)
        p.call(library_cli, *argv, '--apply', '--plan-sha', plan['plan_sha256'])
        ids[which] = 'mcl:obs:local:' + plan['accepted'][0]['source_id']
    return {k: p.call(evaluation_cli, 'subject', '--db', '@biblioteca.sqlite', i) for k, i in ids.items()}


def _evidence(p, old):
    """A review and an experiment of the old version, made with the commands that a person has for it."""
    p.call(trust_cli, 'template', '@biblioteca.sqlite', old['observation_id'], '--out', '@respuestas-vacias.json')
    answers = R.read(p.at('respuestas-vacias.json')); answers['actor'] = 'agent'
    for point in ('instructions', 'scripts'):
        answers['points'][point] = {'state': 'NO_FINDING_IN_SCOPE', 'checked_on': '2026-12-01', 'scope': SCOPE, 'evidence': ['SKILL.md']}
    R.write_new(p.at('respuestas.json'), R.dumps(answers), 'answers')
    p.call(trust_cli, 'record', '@biblioteca.sqlite', old['observation_id'], '--from', '@respuestas.json', '--out', '@ficha-vieja.json')
    R.write_new(p.at('plan.json'), R.dumps(_spec(old)), 'plan')
    p.call(evaluation_cli, 'plan', '@experimento-vieja', '--spec', '@plan.json')
    results = p.call(evaluation_cli, 'pending', '@experimento-vieja')
    for x in results['results']:
        x['value'] = 0.75 if x['arm'] == 'with' else 0.5
    R.write_new(p.at('medidas.json'), R.dumps(results), 'results')
    p.call(evaluation_cli, 'add', '@experimento-vieja', '@medidas.json')
    p.call(evaluation_cli, 'analyze', '@experimento-vieja', '--save')
    return '--evidence', '@ficha-vieja.json', '--evidence', '@experimento-vieja/result.json'


def _table(r, names):
    """What MCL says of each one, from the record."""
    out = []
    for part in ('candidates', 'left_out'):
        for e in r[part]:
            out.append({'which': names[e['subject']['observation_id']], 'shown': part == 'candidates', 'because': [x['value'] for x in e.get('because', [])],
                        'evidence_not_counted': sorted({n['why'] for n in e['not_counted']})})
    return sorted(out, key=lambda x: x['which'])


def run(folder, as_text=False):
    from . import __main__ as cli                            # the commands themselves, not what is behind them
    p = _Path(Path(folder))
    try:
        p.folder.mkdir()
    except OSError:
        raise R.RecordError('DESTINATION', 'the demo needs a folder that does not exist yet, inside one that does') from None
    subjects = _library(p); names = {s['observation_id']: k for k, s in subjects.items()}
    evidence, asked = _evidence(p, subjects['vieja']), ('@biblioteca.sqlite', NEED, '--condition', CONDITION)
    tables = {}

    def propose(what, expected, file, *more):
        argv = ('propose', *asked, *more, '--out', '@' + file)
        r = p.call(cli, *argv)['recommendation']
        tables[file] = _table(r, names)
        first = '+'.join(sorted(names[i] for i in r['conclusion']['first']))
        p.step(what, expected, r['conclusion']['decision'] + (f' {first}' if first else ''), argv, r['conclusion']['because'])
        return r

    def check(what, expected, *argv):
        a = p.call(cli, 'check', *argv)
        p.step(what, expected, a['verdict'], ('check', *argv), [f for q in a['points'] for f in q['found'] if f['result'] != 'NOTE'])

    whole = propose('sin exigir evidencia', 'SUGGEST actual+ajena+vieja', '1-abierta.json', *evidence)
    propose('se exige una revisión', 'SUGGEST vieja', '2-con-revision.json', *evidence, '--require', 'review')
    propose('se exige un experimento favorable', 'ABSTAIN', '3-con-experimento.json', *evidence, '--require', 'experiment')
    R.write_new(p.at('4-agente-falsa.json'), R.dumps(R.seal(_false(whole, *(subjects[k]['observation_id'] for k in ('vieja', 'actual'))))), 'recommendation')
    check('comprobar la recomendación', 'HOLDS', '@2-con-revision.json', '@biblioteca.sqlite', *evidence)
    check('un agente presta la revisión vieja a la actual', 'DOES_NOT_HOLD', '@4-agente-falsa.json', '@biblioteca.sqlite', *evidence)
    check('comprobar sin entregar la evidencia', 'INCOMPLETE', '@2-con-revision.json', '@biblioteca.sqlite')
    out = {'operation': 'demo', 'ok': all(s['expected'] == s['got'] for s in p.steps), 'steps': p.steps, 'capabilities': subjects, 'decisions': tables, 'data_note': NOTE,
           'next': 'type each command where MCL is, with NEW_FOLDER/ before each file; show FILE --library biblioteca.sqlite prints one whole'}
    return _text(out, p) if as_text else out


_WHY = {'OTHER_VERSION': 'la evidencia es de otra versión', 'NONE': 'nadie dio evidencia de esta', 'NOT_REAL_DATA': 'el experimento usa datos inventados'}
_SAID = {'SUGGEST': 'sugiere', 'ABSTAIN': 'se abstiene', 'HOLDS': 'se sostiene', 'DOES_NOT_HOLD': 'no se sostiene', 'INCOMPLETE': 'incompleta: no se pudo comprobar entera'}


_FOUND = {
    'EVIDENCE_OF_ANOTHER_VERSION': 'cita evidencia de otra versión', 'OTHER_EVIDENCE_HIDDEN': 'calla que la evidencia entregada es de otra versión',
    'TIED_DIFFERS': 'dice un número de empatadas que no es', 'NOT_GIVEN': 'el registro nombra evidencia que no se entregó'}


def _text(out, p):
    """The same, short and for a person. The last line can be pasted where the demo was called."""
    team, lines = {which: t for which, t, *_ in PACKAGES}, [f'Necesidad: «{NEED}»', f'Condición que MCL no puede comprobar: «{CONDITION}»', '', 'Tres capacidades se llaman reference-checker:']
    for which, s in out['capabilities'].items():
        lines.append(f"  {which:<7} {team[which]}  paquete {s['package_sha256'][:12]}  {s['observation_id']}")
    lines += ['  La ficha y el experimento hablan solo de la vieja.', '']
    for n, s in enumerate(out['steps'], 1):
        word, _, which = s['got'].partition(' ')
        lines.append(f"{n}. {s['step']}: {_SAID[word]}{' ' + which.replace('+', ', ') if which else ''}{'' if s['got'] == s['expected'] else '  <-- NO ERA LO ESPERADO'}")
        for x in out['decisions'].get(s['command'].rpartition(' ')[2], []):
            if not x['shown']:
                lines.append(f"     fuera {x['which']}: " + ', '.join(_WHY.get(b, str(b)) for b in x['because']))
        found = [f for f in s['found'] if isinstance(f, dict)]
        many = collections.Counter(f['code'] for f in found if f['result'] == 'FAILED' or f['code'] == 'NOT_GIVEN')
        lines += [f'     {_FOUND.get(code, code)} [{code}]' + (f' ×{n}' if n > 1 else '') for code, n in many.items()]
        rest = len(found) - sum(many.values())
        lines += [f'     y por eso {rest} cosas no se pudieron comprobar; "check" dice cuáles'] if rest else []
    lines += ['', NOTE, 'Para ver una completa, con el origen de cada copia:',
              f'  python -B -m mcl_recommend show "{p.at("1-abierta.json")}" --library "{p.at("biblioteca.sqlite")}"']
    return '\n'.join(lines) + '\n'
