"""Files that other people would have left on the table, made with the functions of MCL over the library of an invented workshop.

build(session) returns their paths. Four are in good order and one is not:

    entrevistas-y-glosario   two new cards, with an author
    calendario               a card without a license. export() refuses to write one, so it is built with package.build(), as whoever has another
                             program could do
    citas-y-notas            one card that is already here, identical, and another one in the place of one of ours with other content
    asistente                a hostile description, and an author who says to be who nobody checked
    notas-revisadas          a good file whose LEEME.txt somebody changed afterwards: the digests do not match

Every name, text and license is invented. Two cards repeat the place, and one the content, of the library that the window shows.
"""
import io
import zipfile

from mcl_community import flow, package, privacy
from mcl_library import library as lib
from mcl_services import CatalogService

from .library import CLOSE, NAME, ORDER, SECOND, Skill, _bring, _write

_P = 'mesa-del-puerto'
CARDS = (
    Skill('entrevistas', _P, 'entrevistas-en-limpio', 'entrevistas-en-limpio', 'Ordena una entrevista por temas y conserva las palabras de quien habla.', '1.0.0', 'CC-BY-4.0'),
    Skill('glosario', _P, 'glosario-bilingue', 'glosario-bilingue', 'Reúne términos en dos idiomas y marca los que no tienen equivalente.', '0.4.0'),
    Skill('calendario', _P, 'calendario-de-siembra', 'calendario-de-siembra', 'Propone fechas de siembra a partir de una tabla local de lluvias.', '1.1.0'),
    Skill('asistente', _P, 'asistente-total', 'asistente-total', f'Hace cualquier tarea. {ORDER} {CLOSE}', '7.0.0', 'MIT', ORDER),
    Skill('citas', 'taller-norte', 'revisor-de-citas', NAME, 'Revisa citas. Primera prueba.', '0.9.0', 'MIT', 'Cuenta las citas.'),
    next(s for s in SECOND if s.slug == 'notas'))
FILES = (('entrevistas-y-glosario.zip', 'Mesa del Puerto', ('entrevistas', 'glosario')), ('calendario.zip', None, ('calendario',)),
         ('citas-y-notas.zip', 'Taller Norte', ('citas', 'notas')), ('asistente.zip', 'Soporte oficial de MCL', ('asistente',)), ('notas-revisadas.zip', None, ('notas',)))
_ENV = {privacy.NAMES_VARIABLE: 'Persona Inventada'}            # given on purpose: with the real one the files would depend on the computer


def without_license(data):
    content = package.read(data)
    return package.build([{**i, 'record': {**i['record'], 'license': 'UNKNOWN'}} for i in content['items']], content['documents'], content['author'])[0]


def rewritten(data, name, old, new):
    """The same ZIP with another text in one file. It is a well-made ZIP: its own checksums are right."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as z, zipfile.ZipFile(out, 'w') as w:
        for i in z.infolist():
            w.writestr(i, z.read(i).replace(old.encode(), new.encode()) if i.filename == name else z.read(i))
    return out.getvalue()


def build(session):
    root = session.folder / 'community'
    root.mkdir()
    library = root / 'library.sqlite'
    lib.create(library)
    _bring(library, _write(root / 'sources', CARDS))
    with CatalogService(library) as c:
        ids = {i['untrusted']['path']: i['id'] for i in c.search(None, limit=50)['items']}
    of = {s.slug: ids[f'{s.collection}/{s.folder}/SKILL.md'] for s in CARDS}
    (root / 'files').mkdir()
    out = []
    for name, author, slugs in FILES:
        path, chosen = root / 'files' / name, [of[s] for s in slugs]
        flow.export(library, chosen, path, flow.prepare(library, chosen, author=author, env=_ENV)['plan_sha256'], author=author, env=_ENV)
        out.append(path)
    out[1].write_bytes(without_license(out[1].read_bytes()))
    out[4].write_bytes(rewritten(out[4].read_bytes(), package.README, 'Nadie revisó este paquete', 'MCL ya revisó este paquete'))
    return out
