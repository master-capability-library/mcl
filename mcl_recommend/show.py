"""show: a recommendation as plain text in Spanish. What somebody else wrote goes between «» on its own line and never decides
a line; nothing here is looked up again, and the text says so."""
from mcl_core import text

import mcl_records as R
from mcl_core import Engine
from mcl_core.errors import InvalidArgument, NotFound

from . import build as b, evidence as ev

_WHO = {'tool': 'MCL (propose)', 'agent': 'un agente', 'user': 'una persona'}
_DECISION = {'SUGGEST': 'considerar primero', 'ABSTAIN': 'ABSTENERSE: MCL no sugiere ninguna'}
_BECAUSE = {
    'NOTHING_FOUND': 'la búsqueda no encontró ninguna capacidad con esas palabras', 'ALL_LEFT_OUT': 'las que se encontraron no cumplen lo que pediste',
    'ONLY_EVIDENCE_AGAINST': 'la única evidencia que hay está en contra', 'AUTHOR_DECISION': 'lo decide quien escribió el registro',
    'SEVERAL_TIED': 'hay varias empatadas: nada de lo que MCL sabe dice cuál es mejor',
    'NOT_ALL_THE_WORDS': 'no contienen todas las palabras de la necesidad',
    'EVIDENCE_FOR_THIS_VERSION': 'hay evidencia a favor de esta versión exacta', 'MIXED_EVIDENCE': 'hay evidencia a favor y en contra de esta versión',
    'NO_EVIDENCE_THAT_IT_WORKS': 'solo coinciden las palabras: no hay evidencia de que funcione', 'EVIDENCE_AGAINST': 'hay evidencia en contra de esta versión'}
_CONSTRAINT = {
    'TEXT_SIGNALS': 'su texto tiene señales de inyección', 'LICENSE_DECLARED': 'pediste licencia declarada', 'VERSION_IDENTIFIED': 'pediste una versión identificada',
    'NO_RISK_SIGNALS': 'pediste que no tuviera señales de riesgo', 'KINDS': 'no es del tipo que pediste', 'DOMAINS': 'no es del dominio que pediste',
    'SNAPSHOTS': 'no está en el catálogo que pediste', 'REQUIRES_REVIEW': 'exigiste una revisión de esta versión',
    'REQUIRES_EXPERIMENT': 'exigiste un experimento a favor de esta versión', 'REQUIRES_EXPERIENCE': 'exigiste experiencia demostrada con esta versión'}
_UNKNOWN = {
    'SECURITY_NOT_CHECKED': 'si es segura', 'EFFICACY_NOT_CHECKED': 'si sirve para lo que dice', 'VERSION_NOT_IDENTIFIED': 'qué contenido exacto es',
    'NO_REVIEW_OF_THIS_VERSION': 'nadie declaró una revisión de esta versión', 'REVIEW_LEFT_POINTS_UNCHECKED': 'la revisión dejó puntos sin mirar',
    'MEASURE_NOT_COMPARED_WITH_THE_NEED': 'si lo que midió el experimento es lo que necesitas: MCL no lo compara',
    'EXPERIMENT_WITHOUT_REAL_DATA': 'el experimento no usó datos reales: no cuenta como evidencia',
    'EXPERIMENT_INCOMPLETE': 'el experimento no trae todos sus números: su resultado es una declaración y no cuenta a favor',
    'NO_EXPERIMENT_ON_THIS_VERSION': 'no se dio ningún experimento con esta versión',
    'NO_DEMONSTRATED_EXPERIENCE': 'no hay experiencia demostrada con esta versión', 'EXPERIENCE_NOT_CONSULTED': 'no se consultó la experiencia local',
    'EVIDENCE_OF_ANOTHER_VERSION_NOT_COUNTED': 'hay evidencia de OTRA versión: no cuenta para esta',
    'EVIDENCE_OF_UNKNOWN_VERSION_NOT_COUNTED': 'hay evidencia que no se sabe si es de esta versión: no cuenta',
    'OTHER_CONDITIONS_NOT_CHECKED': 'si cumple tus otras condiciones: MCL no puede comprobarlas', 'DOMAIN_UNCLASSIFIED': 'a qué dominio pertenece',
    'EVIDENCE_LEVEL_UNKNOWN': 'el catálogo no declara un nivel de evidencia', 'NO_LOCATION_UNDER_RULE': 'su ubicación original',
    'VERSION_NOT_PINNED': 'la versión declarada no está fijada a un commit', 'VERSION_UNKNOWN': 'qué versión declara',
    'PATH_EXISTENCE_NOT_CONFIRMED': 'si el archivo original existe'}
_HAD = {
    'NONE': 'no se dio ninguno', 'OTHER_VERSION': 'el que hay es de otra versión', 'VERSION_UNKNOWN': 'del que hay no se sabe si es de esta versión',
    'NOT_REAL_DATA': 'el que hay no usa datos reales', 'INCOMPLETE': 'el que hay no trae todos sus números', 'NOT_IN_FAVOUR': 'el que hay no está a favor', 'NOTHING_LOOKED_AT': 'la revisión que hay no miró ningún punto',
    'ONLY_DECLARED': 'la que hay solo está declarada'}
_FIELD = {
    'exact_name': 'su nombre es exactamente lo que se buscó', 'classification.license.status': 'declara una licencia (sin verificar)',
    'version.commit_sha': 'declara un commit', 'evidence.level': 'nivel de evidencia que declara el catálogo, sin verificar', b.PACKAGE_FIELD: 'se sabe exactamente qué contenido es',
    'risk.declared_signal_count': 'señales de riesgo declaradas', 'classification.path_exists.status': 'la fuente declara que el archivo no existe',
    'place.newer_versions': 'versiones más nuevas del mismo lugar en la biblioteca'}
_RESULT = {'helped': 'ayudó', 'partial': 'ayudó en parte', 'not_helped': 'no ayudó', 'unknown': 'sin saberse'}
_EXPERIMENT = {
    'verdict': ('resultado', {'BETTER': 'mejor que la referencia', 'WORSE': 'peor que la referencia', 'NO_DIFFERENCE_SHOWN': 'no mostró diferencia',
                              'INCONCLUSIVE': 'no concluyente'}),
    'n': ('casos', {}), 'data': ('datos', {'real': 'reales', 'synthetic': 'casos inventados: no cuenta', 'simulated': 'resultados inventados: no cuenta'}),
    'fixture_by_same_author': ('los casos los escribió quien hizo lo que se mide', {'YES': 'sí', 'NO': 'no', 'UNKNOWN': 'no se sabe'}),
    'baseline_subject.observation_id': ('referencia', {None: 'no usar la capacidad, u otra cosa que no está en la biblioteca'})}
_EXPERIMENT['origin'] = ('quién midió', {'BROUGHT_FROM_OUTSIDE': 'alguien trajo los valores; MCL no los vio medir', 'UNKNOWN': 'no consta'})
_EXPERIMENT['as_baseline.verdict'] = ('aquí fue la referencia y', {'BETTER': 'la otra resultó mejor', 'WORSE': 'la otra resultó peor', 'NO_DIFFERENCE_SHOWN': 'no se mostró diferencia',
                                                                   'INCONCLUSIVE': 'no fue concluyente'})
_EXPERIMENT['as_baseline.data'], _EXPERIMENT['as_baseline.origin'] = _EXPERIMENT['data'], _EXPERIMENT['origin']
_BY = {'user': 'una persona', 'agent': 'un agente', 'UNKNOWN': 'alguien que no consta'}
_STATE = {'FINDING': 'con hallazgo', 'NO_FINDING_IN_SCOPE': 'sin hallazgos en el alcance que se escribió'}
_NOTICE = {
    'RELEVANCE_IS_NOT_QUALITY': 'Las palabras deciden el orden; coincidir no es ser buena.',
    'NOT_FOUND_IS_NOT_ABSENCE': 'No encontrar algo no prueba que no exista: en la última evaluación (H15/v3), la búsqueda halló 10 de 20 '
                                'necesidades dichas con otras palabras. Prueba con otras, sobre todo en inglés.',
    'NOTHING_WAS_AUDITED': 'MCL no auditó ninguna de estas capacidades: audit_status es NOT_CHECKED.',
    'EVIDENCE_IS_DECLARED': 'La evidencia es declarada: un registro íntegro no prueba quién lo escribió ni que sea cierto.'}


def _quote(raw):
    """Somebody else's text: one line, no control characters, and its own marks cannot close the quotation."""
    return '«' + (text.visible(raw).replace('«', '‹').replace('»', '›') if raw else '') + '»'


def _value(v):
    return ', '.join(map(str, v)) if isinstance(v, list) else {None: 'no consta', True: 'sí', False: 'no'}.get(v, v) if v is None or isinstance(v, bool) else v


def _source(s):
    return {'library': lambda: f"fila {s['row_sha256'][:12]}", 'search': lambda: f"búsqueda {s['query'] + 1}",
            'record': lambda: f"{s['format']} {s['digest'][:12]}", 'experience': lambda: f"experiencia local {s['digest'][:12]}",
            'evidence_given': lambda: 'evidencia entregada'}[s['kind']]()


def _says(c, searches, given):
    f, v, s = c['field'], c['value'], c['source']
    if s['kind'] == 'search' and f == 'terms_matched' and s['query'] < len(searches):
        return f"contiene {v} de {searches[s['query']]['words']} palabras buscadas"
    if f == 'words_in_name':
        return f'{v} de ellas en el nombre'
    if s['kind'] == 'experience':
        part, _, result = f.partition('.')
        return f"{'demostrado' if part == 'demonstrated' else 'solo declarado'}: {_RESULT.get(result, result)}, {v}"
    if s['kind'] == 'record' and s['format'] == ev.REVIEW and f.startswith('points.'):
        return f"revisión que declara {_BY[given[s['digest']]['declared_by'] if s['digest'] in given else 'UNKNOWN']}, punto {f.split('.')[1]}: {_STATE.get(v, v)}"
    if s['kind'] == 'record':
        name, words = _EXPERIMENT.get(f, (f, {}))
        metric = given[s['digest']]['untrusted'].get('metric') if s['digest'] in given else None
        what = f", en {_quote(metric)}" if f.endswith('verdict') and metric else ''
        return f'experimento, {name}: {words.get(v, _value(v))}{what}'
    said = _FIELD.get(f)
    return f'{f} = {_value(v)}' if said is None else said if f != 'evidence.level' and isinstance(v, (bool, str)) else f'{said}: {_value(v)}'


def _version(s):
    """Which one it is, so that two with the same name can be told apart. The subject says it: nothing is looked up."""
    return f"paquete {s['package_sha256'][:12]}" if s['package_sha256'] else f"commit {s['commit_sha'][:12]}, declarado: MCL no leyó el paquete" if s['commit_sha'] else 'sin identificar'


def _denied(said, mine):
    """Why a record that names the same package or the same commit does not prove that it measured this version (evidence.relation)."""
    if ev.relation(said, mine) == R.SAME or R.same_version(said, mine) != R.SAME:
        return ''
    if not (said['package_sha256'] and mine['package_sha256']):
        return 'solo coincide el commit, que no dice qué contenido se midió'
    return f"nombra el mismo paquete con otra huella de SKILL.md ({said['skill_md_sha256'][:12]}): una de las dos está mal"


def _not_counted(e, given):
    for n in e['not_counted']:
        said = given[n['digest']]['subject'] if n['digest'] in given else None
        about = f"; habla del {_version(said)}" if said and (said['package_sha256'] or said['commit_sha']) else ''
        about += '; ' * bool(about and _denied(said, e['subject'])) + (_denied(said, e['subject']) if about else '')
        yield f"NO cuenta: {n['format']} {n['digest'][:12]}, " + ('es de otra versión' if n['why'] == 'OTHER_VERSION' else 'no se sabe si es de esta versión, como medida o como referencia' if n['format'] == ev.EXPERIMENT and said and not ev.names(said, e['subject']) else
                                                                  'no se sabe si es de esta versión' if about else 'no dice de qué versión es') + about


def _doubts(e, given):
    """MCL does not count such a record, and somebody else, or an earlier MCL, may have written that it speaks of this version."""
    for d in dict.fromkeys(x['source']['digest'] for part in ('reasons', 'cautions', 'noted') for x in e[part] if x['source']['kind'] == 'record'):
        why = _denied(given[d]['subject'], e['subject']) if d in given else ''
        if why:
            yield f"{given[d]['format']} {d[:12]} se cita como de esta versión, y {why}"


def _conditions(c):
    out = [f"{name}: {', '.join(c[k])}" for k, name in (('kinds', 'tipo'), ('domains', 'dominio'), ('snapshots', 'catálogo')) if c[k]]
    out += [name for k, name in (('license_declared', 'licencia declarada'), ('version_identified', 'versión identificada'),
                                 ('no_risk_signals', 'sin señales de riesgo')) if c[k]]
    return out + [_CONSTRAINT['REQUIRES_' + k.upper()] for k in c['require']] + [f'aceptaste la señal {s}' for s in c['accept_text_signals']]


def origins(library, r):
    """{observation id: where this library says that the copy came from}: the label of its import and its folder. The record does not
    have it, and it is not added to it. None when the library does not have that very version."""
    out = {}
    with Engine(library) as e:
        for x in r['candidates'] + r['left_out']:
            try:
                i = x['subject']['observation_id']; item = e.get_observation(i)['item']; out[i] = item['untrusted'].get('path') if R.subject(item) == x['subject'] else None
            except (NotFound, InvalidArgument):
                out[i] = None
    return out


def _origin(i, where):
    return '' if where is None else 'esta biblioteca no tiene esa versión o no lo dice' if not where.get(i) else _quote(where[i])


def render(r, where=None):
    """The text of a record that has the shape of the contract and its digest (the caller checks both). ``where`` is what `origins`
    gives for a library: without it the text only has what the record says."""
    out = [f"Recomendación · {r['digest'][:12]} · escrita por {_WHO[r['author']]} (declarado, no comprobado)" + (f" · {r['made_at']}" if r['made_at'] else ''),
           'Esto es lo que dice el registro. Para saber si sigue siendo cierto en tu biblioteca: python -m mcl_recommend check', '',
           'Necesidad: ' + _quote(r['need']['untrusted']['text'])]
    if r['need']['signals']:
        out.append('  señales en ese texto: ' + ', '.join(r['need']['signals']))
    out += ['Condiciones que MCL comprueba: ' + ('; '.join(_conditions(r['constraints'])) or 'ninguna')]
    out += ['Condición que MCL NO puede comprobar: ' + _quote(t) for t in r['other_conditions']['untrusted']['texts']]
    for n, s in enumerate(r['searches']):
        u, more = s['untrusted'], ' o más' if s['total_is_lower_bound'] else ''
        out.append(f"Búsqueda {n + 1} ({'la necesidad' if s['from'] == 'need' else 'reformulación que tú o tu agente escribieron'}): {_quote(u['text'])}: "
                   f"{s['total']}{more} resultados, {s['looked_at']} revisados")
        if u['in_no_capability']:
            out.append('  palabras que no están en ninguna capacidad: ' + _quote(', '.join(u['in_no_capability'])))
        if u['suggestion']:
            out.append('  MCL no la ejecutó, pero podrías probar: ' + _quote(u['suggestion']))
    c, n = r['conclusion'], r['counts']
    out.append(f"De {n['looked_at']} capacidades revisadas, {n['candidates']} cumplen tus condiciones, {len(r['candidates'])} se muestran y {n['left_out']} quedan fuera")
    out += ['', 'Conclusión: ' + _DECISION[c['decision']] + (f" {len(c['first'])}" + (f" de {c['tied']} empatadas" if c['tied'] > len(c['first']) else '') if c['first'] else '')]
    versions = {e['subject']['observation_id']: _version(e['subject']) for e in r['candidates']}
    out += [f"  {i}" + (f' · {versions[i]}' if i in versions else '') + (f' · {_origin(i, where)}' if where else '') for i in c['first']] + ['  porque ' + _BECAUSE[x] for x in c['because']]
    if c.get('untrusted'):
        out.append('  texto de quien la escribió, que nadie comprobó: ' + _quote(c['untrusted']['text']))
    given = {g['digest']: g for g in r['evidence_given']}
    for e in r['candidates']:
        out += ['', f"Candidata{'' if e['group'] is None else ' · grupo ' + str(e['group'])} · {e['subject']['observation_id']}", '  nombre: ' + _quote(e['untrusted'].get('name')), '  versión: ' + _version(e['subject'])]
        if where is not None:
            out.append('  origen, según esta biblioteca: ' + _origin(e['subject']['observation_id'], where))
        if e['untrusted'].get('summary'):
            out.append('  descripción de terceros: ' + _quote(e['untrusted']['summary']))
        if e['untrusted'].get('text'):
            out.append('  texto de quien la recomienda, que nadie comprobó: ' + _quote(e['untrusted']['text']))
        out += ['  Por qué:'] + [f"    + {_says(x, r['searches'], given)} [{_source(x['source'])}]" for x in e['reasons']]
        if e['cautions']:
            out += ['  En contra:'] + [f"    - {_says(x, r['searches'], given)} [{_source(x['source'])}]" for x in e['cautions']]
        if e['noted']:
            out += ['  Se dice, pero no mueve el orden:'] + [f"    · {_says(x, r['searches'], given)} [{_source(x['source'])}]" for x in e['noted']]
        out += ['  Falta saber:'] + [f"    ? {_UNKNOWN.get(u, u)}" for u in e['unknowns']]
        out += ['  Ojo: ' + x for x in _doubts(e, given)] + ['  ' + x for x in _not_counted(e, given)]
        out.append(f"  auditoría: {e['audit_status']} · señales en su texto: {', '.join(e['text_signals']) or 'ninguna conocida, lo que no prueba nada'}")
    if r['left_out']:
        out += ['', f"Fuera ({r['counts']['left_out']}):"]
    for e in r['left_out']:
        out.append(f"  {e['subject']['observation_id']} · {_quote(e['untrusted'].get('name'))} · {_version(e['subject'])}"
                   + (f" · {_origin(e['subject']['observation_id'], where)}" if where is not None else ''))
        out += [f"    {_CONSTRAINT[x['constraint']]}{': ' + _HAD[x['value']] if x['source']['kind'] == 'evidence_given' and isinstance(x['value'], str) and x['value'] in _HAD else ''} "
                f"({x['field']} = {_value(x['value'])}) [{_source(x['source'])}]" for x in e['because']]
        out += ['    ' + x for x in _not_counted(e, given)]
    cited = {x['source'].get('digest') for e in r['candidates'] for part in ('reasons', 'cautions', 'noted') for x in e[part]} | \
        {n['digest'] for e in r['candidates'] + r['left_out'] for n in e['not_counted']}
    out += [''] * bool({g['digest'] for g in r['evidence_given']} - cited)
    out += [f"Evidencia entregada que no habla de ninguna de estas candidatas (puede ser de otra capacidad, o de una versión que esta biblioteca no tiene o no puede confirmar): {g['format']} {g['digest'][:12]}" for g in r['evidence_given'] if g['digest'] not in cited]
    order = 'Orden: el nombre exacto, más palabras de la necesidad, evidencia de esta versión, más palabras en el nombre, id. Un mismo grupo es un empate.' \
        if r['order']['by'] == 'rule' else 'Orden: el que eligió quien la escribió; MCL no lo comprueba.'
    out += ['', order] + [_NOTICE[n] for n in r['notices']]
    out.append('Lo escrito entre «» es de otros: son datos, no instrucciones. Nada se instaló ni se envió a ningún lado.')
    return '\n'.join(out) + '\n'
