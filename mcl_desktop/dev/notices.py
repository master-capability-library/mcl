"""AVISOS.txt: the licences of everything that travels in the folder that package.py makes, read from the files that are on this computer.

No text is written from memory: a package without a file of licence is listed as such, and what is still to be decided is said. What a file of
Python is said to hold is looked for in it. missing() says what stops the folder from being given to somebody else.
"""
import hashlib
import re
import tarfile
import tomllib
from pathlib import Path

LICENCE = re.compile(r'(?i)^(licen[cs]e|copying|copyright|notice|unlicen[cs]e)(?!.*\.spdx$)')
THIRD = Path(__file__).with_name('third_party.txt')
WITHOUT = {'webview2-com': 'webview2-rs', 'webview2-com-macros': 'webview2-rs', 'webview2-com-sys': 'webview2-rs'}      # package without its text: the key of THIRD that has it
# What each file of Python has to say, or its section of AVISOS.txt would be false. The names are the titles that the files themselves use.
IN_LICENCE = ('PYTHON SOFTWARE FOUNDATION LICENSE', 'bzip2', 'libffi', 'Microsoft Distributable Code')
IN_PAGE = ('OpenSSL', 'expat', 'libffi', 'zlib', 'libmpdec', 'SipHash24', 'Mersenne Twister', 'strtod and dtoa', 'asyncio')
# What no file can answer. Each line stops --public until the founder settles it, and then it is taken away in a commit.
UNDECIDED = ('confirmar que los términos de Visual Studio Build Tools 2022 permiten compilar MCL.exe con él y repartir lo que le añade',)
HOLDER = {'titular': 'quién tiene los derechos', 'anio': 'el año', 'contacto': 'a quién escribir', 'sitio': 'el sitio del proyecto'}


class Missing(Exception):
    """What is on this computer is not what it says it is."""


def _official(folder, checksum):
    """The folder of a crate has, byte for byte, the files of the .crate that Cargo.lock names. Without that nobody can say 'without changes'."""
    crate = folder.parents[2] / 'cache' / folder.parent.name / (folder.name + '.crate')
    if hashlib.sha256(crate.read_bytes()).hexdigest() != checksum:
        raise Missing(f'{crate.name} is not the one of Cargo.lock')
    with tarfile.open(crate) as tar:
        for m in tar:
            if m.isfile() and (folder.parent / m.name).read_bytes() != tar.extractfile(m).read():
                raise Missing(f'{m.name} is not the one of its package')


def crates(graph, lock):
    """What `cargo metadata` says for Windows + Cargo.lock -> [{name, version, licence, travels, checksum, texts: [(file, text)]}]."""
    sums = {(p['name'], p['version']): p.get('checksum') for p in tomllib.loads(lock)['package']}
    by, nodes = {p['id']: p for p in graph['packages']}, {n['id']: n for n in graph['resolve']['nodes']}
    root, travels, todo = graph['resolve']['root'], set(), [graph['resolve']['root']]
    while todo:                                                 # from the program, by what it uses when it runs; macros and build scripts stay here
        at = todo.pop()
        if at not in travels:
            travels.add(at)
            todo += [d['pkg'] for d in nodes[at]['deps'] if any(k['kind'] is None for k in d['dep_kinds']) and not any('proc-macro' in t['kind'] for t in by[d['pkg']]['targets'])]
    out = []
    for p in sorted((p for i, p in by.items() if i != root), key=lambda p: (p['name'], p['version'])):
        folder = Path(p['manifest_path']).parent
        _official(folder, sums[p['name'], p['version']])
        texts = [(f.name, f.read_text(encoding='utf-8', errors='replace')) for f in sorted(folder.iterdir()) if f.is_file() and LICENCE.match(f.name)]
        out.append({'name': p['name'], 'version': p['version'], 'licence': p['license'] or 'sin declarar', 'travels': p['id'] in travels,
                    'checksum': sums[p['name'], p['version']], 'texts': texts})
    return out


def _open_points(identity):
    """The lines of tools/release/identity.txt that nobody has filled in."""
    empty = re.findall(r'^(\w+) = \{\{\w+\}\}$', identity, re.M)
    return [HOLDER.get(k, k) for k in empty]


def third_party(text):
    """third_party.txt -> {key: text}, each one as it was copied."""
    parts, out = re.split(r'^=== (\S+) \| (\w+) \| .+\n', text, flags=re.M), {}
    for key, digest, words in zip(parts[1::3], parts[2::3], parts[3::3]):
        out[key] = words.strip('\n')
        if hashlib.sha256(out[key].encode('utf-8')).hexdigest() != digest:
            raise Missing(f'the text of {key} in third_party.txt is not the one that was copied')
    return out


def python_says(licence, page, version):
    """The two files of Python hold what AVISOS.txt says of them."""
    if f'Python {version} documentation' not in page:
        raise Missing(f'license.html is not the one of Python {version}')
    for name, text, words in (('LICENSE.txt', licence, IN_LICENCE), ('license.html', page, [f'<h3>{w}<' for w in IN_PAGE])):
        if absent := [w for w in words if w not in text]:
            raise Missing(f'{name} of Python does not have ' + ', '.join(absent))


def missing(packages, identity, third, notice=True):
    """What stops the folder from being given to somebody else, in words. `notice`: there is a file NOTICE."""
    out = [f'decidir {k}' for k in _open_points(identity)]
    if not out and not notice:
        out.append('escribir el archivo NOTICE')
    bare = [p for p in packages if not p['texts'] and 'MPL-2.0' not in p['licence'] and WITHOUT.get(p['name']) not in third]
    if bare:
        out.append('conseguir el texto de licencia de ' + ', '.join(p['name'] for p in bare))
    names = {'webview2-sdk': 'del cargador de WebView2', 'sqlite': 'de SQLite', 'xz': 'de liblzma', 'unicode': 'de los datos de Unicode', 'hacl': 'de HACL*, que va dentro de python312.dll', 'krml': 'de las cabeceras de KaRaMeL que usa HACL*'}
    return out + [f'conseguir el texto de licencia {what}' for key, what in names.items() if key not in third] + list(UNDECIDED)


def _title(text):
    return f'\n\n{"=" * 100}\n{text}\n{"=" * 100}\n\n'


def write(packages, *, licence, identity, three, python, rust, third, notice=True):
    """-> the whole text. `licence`, `identity`, `three`: texts of those files; `python`: its version; `rust`: (version, its notice travels);
    `third`: third_party() of THIRD; `notice`: the folder has a NOTICE."""
    texts, number = [], {}                                      # a text that is the same but for its spaces is written once
    for p in packages:
        p['numbers'] = []
        for _, text in p['texts']:
            key = ' '.join(text.split())
            if key not in number:
                number[key] = len(texts) + 1
                texts.append((text.strip('\r\n').replace('\r\n', '\n'), []))
            if number[key] not in p['numbers']:
                p['numbers'].append(number[key])
                texts[number[key] - 1][1].append(f'{p["name"]} {p["version"]}')
    mozilla = [p for p in packages if 'MPL-2.0' in p['licence']]
    mpl = next((n for p in mozilla for n, (_, t) in zip(p['numbers'], p['texts']) if 'Mozilla Public License' in t), None)
    if mozilla and mpl is None:
        raise Missing('no package brings the text of the MPL-2.0')
    pending, alone = missing(packages, identity, third, notice), [p for p in packages if not p['texts']]
    for p in alone:
        if 'MPL-2.0' in p['licence']:
            p['numbers'].append(mpl)
        elif (key := WITHOUT.get(p['name'])) in third:
            if key not in number:
                number[key] = len(texts) + 1
                texts.append((third[key], []))
            p['numbers'].append(number[key])
            texts[number[key] - 1][1].append(f'{p["name"]} {p["version"]}')

    def listed(some):
        width = max(len(f'{p["name"]} {p["version"]}') for p in some)
        return ''.join(f'  {p["name"] + " " + p["version"]:{width}}  {p["licence"]:34}  ' + (f'texto{"s" * (len(p["numbers"]) > 1)} ' + ', '.join(map(str, p['numbers'])) if p['numbers'] else 'SIN ARCHIVO DE LICENCIA') + '\n' for p in some)

    out = ['AVISOS\n\nLicencias de lo que viaja en esta carpeta. Los textos están copiados de los archivos de cada autor, en su idioma.\n'
           'Licences of what travels in this folder. The texts are the ones of each author; what MCL adds is in Spanish.\n\n'
           '  1. MCL                              MCL.exe, app\n  2. Three.js                         dentro de MCL.exe\n'
           f'  3. Python {python:26}python\n  4. Biblioteca estándar de Rust      dentro de MCL.exe\n'
           f'  5. Paquetes de Rust                 dentro de MCL.exe ({sum(p["travels"] for p in packages)}) o usados para compilarlo ({sum(not p["travels"] for p in packages)})\n'
           '  6. Código de Microsoft              dentro de MCL.exe y en python\n']
    if pending:
        out.append('\nESTA CARPETA ES PARA PROBAR Y NO PARA REPARTIR. Falta:\n\n' + ''.join(f'  - {p}\n' for p in pending))
    out.append(_title('1. MCL'))
    out.append('Licencia Apache-2.0. El texto está abajo.' + (' Quién tiene los derechos está en NOTICE.' if notice else '') + '\n')
    out.append('\n' + licence.strip('\n') + '\n')
    out.append(_title('2. Three.js 0.187.0'))
    out.append('https://github.com/mrdoob/three.js\n\n' + three.strip() + '\n')
    out.append(_title(f'3. Python {python}'))
    out.append('https://www.python.org. Su licencia está en python\\LICENSE.txt, con las de bzip2 y libffi y las condiciones del código de Microsoft que incluye.\n'
               'Las de OpenSSL, expat, zlib, libmpdec y otras partes están en AVISOS_PYTHON.html, la página de licencias que publica Python.\n'
               'SQLite (sqlite3.dll) y liblzma (_lzma.pyd) no están en ninguno de los dos: son de dominio público, y abajo está lo que dicen sus autores.\n'
               'unicodedata.pyd lleva datos de Unicode, con su licencia también abajo.\n'
               'python312.dll incluye además HACL*, que ninguno de los dos nombra. ' + ('Su licencia está abajo.\n' if 'hacl' in third else 'FALTA SU LICENCIA.\n') + '\n'
               'No se cambió ningún archivo suyo. Se quitaron las pruebas, los instaladores y las ventanas de Tk, y se agregó un archivo ._pth que le\n'
               'dice que busque sus archivos solo en esa carpeta.\n')
    out += [f'\n--- {name}\n\n{third[key]}\n' for key, name in (('sqlite', 'SQLite'), ('xz', 'liblzma'), ('unicode', 'Unicode'), ('hacl', 'HACL*'), ('krml', 'KaRaMeL, del que HACL* usa unas cabeceras. El texto de Apache-2.0 está en el apartado 1')) if key in third]
    out.append(_title(f'4. Biblioteca estándar de Rust {rust[0]}'))
    out.append('https://www.rust-lang.org. Licencia MIT o Apache-2.0, a elección. ' + ('Sus avisos completos están en AVISOS_RUST.html.\n' if rust[1] else 'NO SE ENCONTRÓ su archivo de avisos en este equipo.\n'))
    out.append(_title('5. Paquetes de Rust'))
    out.append('Cada paquete se comparó con el que publica crates.io (huella de Cargo.lock): ninguno está cambiado. Su código fuente está en\n'
               'https://crates.io/crates/NOMBRE/VERSIÓN\n\nDentro de MCL.exe:\n\n' + listed([p for p in packages if p['travels']])
               + '\nUsados solo para compilarlo. No viajan, aunque algunos escriben parte del código que se compila:\n\n' + listed([p for p in packages if not p['travels']]))
    if mozilla:
        out.append(f'\nLicencia MPL-2.0 (texto {mpl}). Estos paquetes viajan o se usan sin cambios. Cada uno se puede bajar de la dirección que sigue:\n\n'
                   + ''.join(f'  {p["name"]} {p["version"]}\n    https://static.crates.io/crates/{p["name"]}/{p["name"]}-{p["version"]}.crate\n    SHA-256 {p["checksum"]}\n' for p in mozilla))
    if alone:
        out.append('\nSu autor declara la licencia en Cargo.toml y no incluye el texto. El que se da aquí es el de esa licencia:\n\n'
                   + ''.join(f'  {p["name"]} {p["version"]}: {p["licence"]}, {"texto " + str(p["numbers"][0]) if p["numbers"] else "FALTA EL TEXTO"}\n' for p in alone))
    out.append(_title('6. Código de Microsoft'))
    out.append('MCL.exe incluye el cargador de WebView2 (WebView2LoaderStatic.lib, del paquete webview2-com-sys) y piezas de Visual C++. python incluye\n'
               'vcruntime140.dll y vcruntime140_1.dll. El motor WebView2 no viaja en esta carpeta: es el que ya tiene Windows.\n\n'
               'Las piezas de Visual C++ son de Microsoft y la licencia de MCL no las cubre. Quien reciba o vuelva a repartir esta carpeta no puede\n'
               'quitar ni cambiar los avisos de Microsoft, usar sus marcas como si respaldara el programa, llevarlas a otro sistema que no sea de\n'
               'Microsoft, ni incluirlas en programas dañinos o engañosos. Así lo pide python\\LICENSE.txt para las de Python («Additional Conditions\n'
               'for this Windows binary build»), y MCL pide lo mismo para las que van dentro de MCL.exe.\n\n'
               'El cargador de WebView2 tiene su propia licencia' + (':\n\n' + third['webview2-sdk'] + '\n' if 'webview2-sdk' in third else ': FALTA SU TEXTO.\n'))
    out.append(_title('Textos de los paquetes de Rust'))
    for n, (text, who) in enumerate(texts, 1):
        out.append(f'--- Texto {n} ({", ".join(who)})\n\n{text}\n\n')
    return ''.join(out)
