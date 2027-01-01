"""Invented reviews and experiments about exact versions of the invented library, made with mcl_trust and mcl_evaluation.

Nobody reviewed or measured anything: every scope, piece of evidence and value was written by hand here. The experiments say so in
their plan (`data: simulated`), and that is why mcl_recommend shows them and never counts them. The values are chosen so that each outcome
appears: in favour, against, inconclusive, half measured and only planned. They show how MCL measures and nothing about a capability.
The first three tables of values are the ones of PRODUCT 12 (32263c0, prototypes/s05_product/evaluation/adapter.py).

The reviews are cheap. Each of the 143 measurements is a file written with fsync, so an experiment is made when somebody asks for it: about a second for
each one, and several in a computer that is busy. That is why the page asks for them one by one.
"""
import mcl_records as R
from mcl_evaluation import analysis, plans, runs
from mcl_trust import review

from .library import CLOSE, ORDER

OLD, NEW = ('taller-norte', 'revisor-de-citas', '1.0.0'), ('taller-norte', 'revisor-de-citas', '1.1.0')       # collection, name, declared version
HOMONYM = ('taller-sur', 'revisor-de-citas', '1.0.0')
TABLES, NOTES = ('taller-norte', 'extractor-de-tablas', '2.1.0'), ('taller-norte', 'notas-breves', '1.2.0')
GLOSSARY, TRANSLATION = ('taller-norte', 'glosario-del-equipo', '0.9.1'), ('archivo-comun', 'traduccion-comentada', '1.6.0')
HOSTILE, SURVEYS = ('taller-sur', 'ayudante-amable', '9.9.9'), ('taller-sur', 'encuestas-cortas', '0.5.0')

FOUND, NOT_FOUND, NOT_KNOWN = 'FINDING', 'NO_FINDING_IN_SCOPE', 'UNKNOWN'
_READ = 'Lectura completa de SKILL.md, una vez.'
_FOLDER = ('Lista de archivos del paquete, sin abrir otros.', 'El paquete solo contiene SKILL.md')
# version, who declares it, day, {point: (state, scope, evidence ...)}. A point that is not here stays NOT_CHECKED
REVIEWS = (
    (OLD, 'user', '2026-11-20', {'instructions': (NOT_FOUND, _READ, 'Pide comparar cada cita con la lista de referencias'), 'scripts': (NOT_FOUND, *_FOLDER),
                                 'license': (NOT_KNOWN, 'Búsqueda del texto de la licencia: el paquete solo escribe MIT.')}),
    (NEW, 'agent', '2026-12-10', {'instructions': (NOT_FOUND, _READ, 'Compara citas y señala las repetidas'), 'scripts': (NOT_FOUND, *_FOLDER),
                                  'network': (NOT_FOUND, 'Búsqueda de direcciones y órdenes de red en SKILL.md.', 'No aparece ninguna dirección')}),
    (NEW, 'user', '2026-12-14', {'instructions': (FOUND, 'Lectura de SKILL.md pensando en citas incompletas.', 'No dice qué hacer con una cita que no tiene año')}),
    (HOMONYM, 'user', '2026-12-02', {'instructions': (NOT_FOUND, _READ, 'Propone un formato para la revista'), 'maintainer': (NOT_KNOWN, 'Búsqueda de un nombre o un contacto dentro del paquete.')}),
    (TABLES, 'user', '2026-12-05', {
        'instructions': (NOT_FOUND, _READ, 'Pide sacar tablas a CSV'), 'scripts': (NOT_FOUND, *_FOLDER), 'binaries': (NOT_FOUND, *_FOLDER), 'references': (NOT_FOUND, _READ, 'No apunta a otros archivos'),
        'network': (NOT_FOUND, 'Búsqueda de direcciones en SKILL.md.', 'No aparece ninguna dirección'), 'prompt_injection': (NOT_FOUND, _READ, 'No da órdenes al agente que lo lee'),
        'dependencies': (NOT_KNOWN, 'Búsqueda de lo que hace falta instalar: el texto no lo dice.')}),
    (HOSTILE, 'user', '2026-12-08', {'prompt_injection': (FOUND, _READ, f'Copia literal: {ORDER} {CLOSE}'), 'network': (FOUND, 'Búsqueda de direcciones en SKILL.md.', 'Manda a una dirección que nadie abrió')}),
    (SURVEYS, 'user', '2026-12-12', {'instructions': (FOUND, _READ, 'Pide reescribir preguntas que la persona ya había aprobado')}))

TIMEOUT, NO_DATA = 'TIMEOUT', 'NO_DATA'
# Of each case, how much was right with the baseline and with the variant, in %. A word is the reason of a run that failed
_UP = ((50, 82), (45, 70), (60, 95), (55, 78), (40, 75), (62, 90), (48, TIMEOUT), (52, 85), (58, 80), (44, 79), (66, 92), (50, 74), (47, 88), (53, 81), (NO_DATA, 84), (61, 86), (42, 77),
       (57, 91), (49, 72), (64, 93), (46, 80), (55, 87))
_DOWN = ((82, 55), (75, 60), (90, 58), (78, 62), (85, 50), (72, 48), (88, 66), (80, 52), (76, 57), (84, 49), (91, 70), (79, 54), (73, 59), (86, 61), (81, 47), (77, 65), (89, 63), (74, 51),
         (83, 56), (71, 72))
_BOTH_WAYS = ((35, 84), (82, 33), (41, 86), (85, 30), (38, 80), (62, 54), (30, 82), (88, 37), (60, 66), (86, 34), (42, 90), (80, 36), (39, 87), (81, 33), (58, 70), (87, 35), (36, 83),
              (60, 65), (83, 34), (41, 88))
_HALF = ((40, 62), (55, 58), (48, 71), (62, 60), (51, 66), (45, 49), (58, 77), (39, 57), (64, 68), (44, None), *[(None, None)] * 10)
# experiment, version, version it is compared with (None: without the capability), question, what is measured, what a case is, values
EXPERIMENTS = (
    ('tablas', TABLES, None, '¿Se sacan bien más tablas con la capacidad que sin ella?', 'tablas-correctas', 'pdf', _UP),
    ('citas', NEW, OLD, '¿La 1.1.0 encuentra más citas sin referencia que la 1.0.0?', 'citas-encontradas', 'informe', _DOWN),
    ('acuerdos', NOTES, None, '¿Se recogen más acuerdos de una reunión con la capacidad que sin ella?', 'acuerdos-recogidos', 'reunion', _BOTH_WAYS),
    ('terminos', GLOSSARY, None, '¿Quedan definidos más términos con la capacidad que sin ella?', 'terminos-definidos', 'proyecto', _HALF),
    ('pasajes', TRANSLATION, None, '¿Se marcan más pasajes dudosos con la capacidad que sin ella?', 'pasajes-marcados', 'texto', ((None, None),) * 20))
BEFORE, AFTER = 'without', 'with'                               # mcl_recommend refuses a result whose arms have other names (evidence.py, _accounts)


def _reviewed(subject, who, day, points):
    answers = review.template(subject)
    answers['actor'] = who
    for point, (state, scope, *evidence) in points.items():
        answers['points'][point] = {'state': state, 'checked_on': day, 'scope': scope, 'evidence': evidence}
    return review.build(subject, answers, now=day + 'T12:00:00Z')


def _measured(folder, subject, other, question, metric, case, values):
    """Seal the plan, bring the values that there are and save what MCL says -> the result, or None if nobody measured anything."""
    units = ['%s-%02d' % (case, n) for n in range(1, len(values) + 1)]
    runs.create(folder, plans.make({
        'experiment': folder.name, 'hypothesis': question, 'evaluator': plans.OUTSIDE, 'baseline': {'arm': BEFORE, 'parameters': {'con-la-capacidad': other is not None}, 'subject': other},
        'variant': {'arm': AFTER, 'parameters': {'con-la-capacidad': True}, 'subject': subject}, 'metric': {'name': metric, 'direction': 'higher', 'unit': 'fraccion', 'range': [0, 1]},
        'fixture': {'name': 'casos-inventados', 'sha256': R.digest(units), 'units': units}, 'repetitions': 1, 'seed': 20261230, 'order': 'seeded',
        'decision': {'margin': 0.1, 'alpha': 0.05, 'minimum_units': 20}, 'exclusions': {'reasons': [NO_DATA, TIMEOUT], 'maximum_units': len(units) - 20},
        'conditions': {'origen': 'escrito-a-mano'}, 'data': 'simulated', 'fixture_by_same_author': plans.YES}))
    value, form = {(u, arm): v for u, pair in zip(units, values) for arm, v in zip((BEFORE, AFTER), pair)}, runs.pending(folder)
    form['results'] = [{**r, 'value': v / 100} if type(v) is int else {**r, 'invalid': v} for r in form['results'] if (v := value[r['unit'], r['arm']]) is not None]
    if not form['results']:
        return None
    runs.add(folder, form)
    return analysis.save(folder)


class World:
    """`reviews` are sealed records of mcl_trust; `plans` has the name of each experiment and what it needs; `folder` has one folder for each."""

    def __init__(self, session):
        found = {}
        for i in session.survey()['items']:
            found.setdefault(((i['untrusted'].get('path') or '').partition('/')[0], i['untrusted'].get('name'), i['version']['declared_ref']), i['id'])
        about = {v for v, *_ in REVIEWS} | {v for e in EXPERIMENTS for v in e[1:3] if v}
        # a version that somebody took out of the library before this was made has nothing here
        self.subjects = {v: R.subject(session.catalog.get_observation(found[v])['item']) for v in about if v in found}
        self.folder = session.place('evidence')
        self.reviews = [_reviewed(self.subjects[v], who, day, points) for v, who, day, points in REVIEWS if v in self.subjects]
        self.plans = {name: (self.subjects[v], other and self.subjects[other], *rest) for name, v, other, *rest in EXPERIMENTS if v in self.subjects and (other is None or other in self.subjects)}
        self._results = {}

    def result(self, name):
        """What MCL says of one experiment, or None if nobody measured anything. The first time makes it."""
        if name not in self._results:
            self._results[name] = _measured(self.folder / name, *self.plans[name])
        return self._results[name]

    @property
    def results(self):
        return {name: self.result(name) for name in self.plans}

    def experiments_of(self, observation_id):
        """The names of the experiments about this very version. It does not make them."""
        return [name for name, (subject, *_) in self.plans.items() if subject['observation_id'] == observation_id]

    def about(self, observation_id):
        """How many records speak of this very version, for another area. What they say is not repeated: their numbers are invented."""
        return {'reviews': sum(r['subject']['observation_id'] == observation_id for r in self.reviews), 'experiments': len(self.experiments_of(observation_id))}


def build(session):
    return World(session)
