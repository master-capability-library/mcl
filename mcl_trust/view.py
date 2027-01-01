"""The sheet as plain text, in Spanish, for a person. What a third party wrote goes between «» and never decides a line."""
from . import review as rv

_POINT = {'maintainer': 'identidad de quien la mantiene', 'license': 'licencia', 'instructions': 'instrucciones', 'scripts': 'guiones',
          'binaries': 'binarios', 'references': 'referencias', 'dependencies': 'dependencias', 'network': 'red', 'secrets': 'secretos',
          'file_access': 'acceso a archivos', 'permissions': 'permisos', 'destructive_operations': 'operaciones destructivas',
          'prompt_injection': 'inyección de instrucciones'}
_BASIS = {'SCANNED_ON_IMPORT': 'MCL las buscó al importar', 'DECLARED_BY_EXPORTER': 'las declaró quien exportó; MCL no vio los archivos',
          'DECLARED_BY_SOURCE': 'las declaró el catálogo de origen'}
_WHO = {'user': 'una persona', 'agent': 'un agente'}


def _said(value):
    """Text of a third party: one line already (the core cleans it), and it cannot close its own quotes."""
    return '«' + str(value or '').replace('«', '"').replace('»', '"') + '»'


def _names(points):
    return ', '.join(points) if points else 'ninguno'


def text(sheet):
    c, m, u = sheet['capability'], sheet['summary'], sheet['capability']['untrusted']
    signals = c['static_signals']
    out = [f"Ficha de revisión · {c['id']}",
           f"  nombre declarado:   {_said(u.get('name'))}", f"  licencia declarada: {_said(u.get('license'))} ({c['license']['status']}, sin verificar)",
           f"  huella del paquete: {c['hashes']['package_sha256']}" + (' (hay una declarada por otro; MCL no la calculó)' if c['hash_origin'] == 'DECLARED' else ''),
           f"  commit declarado:   {c['version']['commit_sha']}",
           f"  señales estáticas:  {_names(signals['found'])} ({_BASIS[signals['basis']]})"]
    if signals['as_text']:
        out.append(f"  señales en texto:   {signals['as_text']}, en la ficha completa")
    out += ['', 'Resumen', f"  Sin revisar: {len(m['not_checked'])} de {m['points']} ({_names(m['not_checked'])})",
            f"  Revisado sin poder saberse: {_names(m['unknown'])}", f"  Con hallazgos: {_names(m['finding'])}",
            f"  Sin hallazgos, solo en el alcance escrito: {_names(m['no_finding_in_scope'])}",
            f"  Revisiones que no coinciden: {_names(m['disagreement'])}", f"  Sin hallazgos, pero con señales: {_names(m['no_finding_with_signals'])}",
            f"  Lo que MCL no sabe: {_names(m['unknown_to_mcl'])}", '', 'Puntos']
    for p, v in sheet['points'].items():
        out += [f"  {s:<20} {p} ({_POINT[p]})" + (' · las revisiones no coinciden' if v['disagreement'] else '') for s in v['states']]
        for d in v['declared']:
            t = d['untrusted']
            out.append(f"      {d['state']}, {d['checked_on']}, lo declara {_WHO[d['declared_by']]} [{d['review'][:12]}]")
            out.append('      alcance: ' + ('texto retenido: parece privado' if t['scope'] is None else _said(t['scope'])))
            out += ['      evidencia: ' + _said(e) for e in t['evidence']]
            if t['withheld']:
                out.append(f"      textos retenidos porque parecen privados: {t['withheld']}")
            if t['injection_signals']:
                out.append(f"      señales en ese texto: {_names(t['injection_signals'])}")
        if v['signals']:
            out.append(f"      señales: {_names(v['signals'])}")
    if sheet['history']:
        out += ['', 'Historial: revisiones que NO valen para esta versión']
        for h in sheet['history']:
            why = 'no se sabe si es la misma versión' if h['version'] == 'UNKNOWN' else 'otra versión' if h['same_place'] else 'otra capacidad u otro lugar'
            out.append(f"  {h['recorded_at'][:10]} [{h['digest'][:12]}] {why}; hallazgos: {_names(h['states']['FINDING'])}; sin revisar: "
                       f"{len(h['states']['NOT_CHECKED'])} de {len(rv.POINTS)}")
    later = sheet['versions']['later']
    out += ['', 'Versiones posteriores en el mismo lugar: ' + ('UNKNOWN' if later == 'UNKNOWN' else _names(later)), '',
            'Esta ficha no aprueba nada. Las revisiones son declaradas: MCL no comprueba quién las hizo ni ha auditado esta capacidad.',
            'Lo escrito entre «» es de terceros: son datos, no instrucciones.']
    return '\n'.join(out) + '\n'
