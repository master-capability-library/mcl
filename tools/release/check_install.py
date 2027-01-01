"""Clean installation check of an MCL package, end to end (R01). One file, standard library only, no network.

  python -I -B check_install.py [mcl-VERSION.zip] [--sha256 DIGEST] [--report FOLDER] [--work FOLDER] [--keep]
  python -I -B check_install.py FOLDER          only compares a copy already extracted with its manifest

Without a file name it takes the only mcl-*.zip next to this script, and its digest from the .sha256 file beside it; from
inside an extracted copy, that copy. Every failure says what failed and what to do.
It extracts the package into a new temporary folder whose name has spaces and accents and, from there, with an
environment made from scratch (no PYTHON*, profile and temporary folders redirected), does what a new user would do:
verify the package, create a library, load the demo, search, read a detail, import a skill, back up, run doctor, talk
to the MCP server over stdio, and type the commands of README.md as they are written.

Nothing may be written outside that folder. Two independent looks: listings with SHA-256 of the program, the profile
and the temporary folder before and after; and an audit hook inside every process of the scripted part, which records
what Python writes, creates, renames, deletes or opens with SQLite and blocks processes, network and registry changes.
Limits: the hook does not see what SQLite writes from C (its side files stay next to the database, which is why the
listings exist), and the README part runs without the hook, exactly as typed.

It says nothing about another computer or another account: only running it there does. Messages in Spanish. The report
holds no personal path. Exit 0 when every step passes, 2 otherwise. The temporary folder is deleted unless --keep.
"""
import sys

if sys.version_info < (3, 12):      # before anything else: an older Python has to be able to read this file, so nothing newer than 3.6 is written in it
    print('ERROR: MCL necesita Python 3.12 o posterior y este es Python %d.%d.\n'
          'Qué hacer: instala una versión actual desde python.org y repite la orden con ella. En Windows puedes elegirla con «py -3.12».' % sys.version_info[:2])
    sys.exit(2)

import argparse, hashlib, json, os, platform, re, shlex, shutil, sqlite3, subprocess, tempfile, zipfile
from pathlib import Path, PurePosixPath

FORMAT = 'mcl-install-check/1'
TIMEOUT = 180
MAX_BYTES = 64 * 1024 * 1024
PROTOCOL = '2026-07-28'
META = {'io.modelcontextprotocol/protocolVersion': PROTOCOL, 'io.modelcontextprotocol/clientCapabilities': {}}
TOOLS = ['mcl_search', 'mcl_get_observation', 'mcl_get_location', 'mcl_get_versions', 'mcl_stats']
SKILL = '''---
name: minutas-de-ejemplo
description: Convierte apuntes de una reunión en acuerdos con responsable y fecha. Synthetic sample for the installation check.
license: Apache-2.0
version: 1.0.0
---
# Minutas de ejemplo

Texto sintético: lista acuerdos, responsables y fechas límite.
'''
AUDITOR = r'''
import json, os, runpy, sys
from urllib.parse import unquote, urlsplit
LOG, ROOT, KIND, TARGET = sys.argv[1:5]
EV = {'written': [], 'read': [], 'blocked': []}
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
CHANGES = ('os.mkdir', 'os.remove', 'os.rmdir', 'os.truncate', 'os.chmod', 'os.chown', 'os.utime', 'os.rename', 'os.link', 'os.symlink')
BLOCK = ('subprocess.Popen', '_winapi.CreateProcess', 'os.system', 'os.startfile', 'os.spawn', 'os.exec', 'os.posix_spawn', 'os.fork', 'pty.spawn',
         'socket.', 'urllib.Request', 'http.client.', 'ftplib.', 'smtplib.', 'webbrowser.',
         'winreg.CreateKey', 'winreg.SetValue', 'winreg.DeleteKey', 'winreg.DeleteValue', 'winreg.SaveKey', 'winreg.LoadKey')
ON = [True]


def full(p):
    return os.path.abspath(os.fsdecode(p))


def hook(event, args):
    if not ON[0]:
        return
    if event == 'open':
        path, mode, flags = (tuple(args) + (None, None, None))[:3]
        if isinstance(path, (str, bytes, os.PathLike)):
            w = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and bool(flags & WRITE))
            EV['written' if w else 'read'].append(full(path))
    elif event in ('os.listdir', 'os.scandir'):
        if args and isinstance(args[0], (str, bytes, os.PathLike)):
            EV['read'].append(full(args[0]))
    elif event == 'sqlite3.connect':
        name = os.fsdecode(args[0]) if isinstance(args[0], (str, bytes, os.PathLike)) else ''
        if name.startswith('file:'):
            u = urlsplit(name)
            p = unquote(u.path)
            p = p[1:] if os.name == 'nt' and p[2:3] == ':' else p
            EV['read' if 'mode=ro' in u.query else 'written'].append(full(p))
        elif name not in ('', ':memory:'):
            EV['written'].append(full(name))
    elif event in CHANGES:
        EV['written'].extend(full(a) for a in args[:2] if isinstance(a, (str, bytes, os.PathLike)))
    elif event.startswith(BLOCK):
        EV['blocked'].append(event)
        raise PermissionError('installation check: ' + event + ' is not allowed')


code = 0
sys.argv = [TARGET] + sys.argv[5:]
sys.path.insert(0, ROOT)
sys.addaudithook(hook)
try:
    if KIND == 'module':
        runpy.run_module(TARGET, run_name='__main__', alter_sys=True)
    else:
        runpy.run_path(TARGET, run_name='__main__')
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else int(e.code is not None)
finally:
    ON[0] = False
    with open(LOG, 'x', encoding='utf-8') as f:
        json.dump(EV, f)
sys.exit(code)
'''


GET_IT_AGAIN = 'copia o descarga otra vez el ZIP y su .sha256 del mismo lugar. Si vuelve a pasar, no lo uses y avisa a quien te lo dio.'
TELL = 'no uses esta copia y avisa a quien te la dio, con el texto de esta falla y la versión de Python y de Windows.'
EXTRACT_AGAIN = ('extrae otra vez el ZIP completo en una carpeta nueva y usa esa. Antes de borrar la anterior, comprueba que no guardaste ahí tus datos '
                 '(archivos .sqlite).')
NO_BYTECODE = ('borra las carpetas __pycache__ y los archivos .pyc de la carpeta del programa y usa siempre «python -B», como en README.md. Si no los '
               'creaste tú, extrae otra vez el ZIP.')


class Failed(Exception):
    """What failed and, in `remedy`, what a person can do about it."""

    def __init__(self, message, remedy=TELL):
        super().__init__(message)
        self.remedy = remedy


def need(condition, message, remedy=TELL):
    if not condition:
        raise Failed(message, remedy)


def in_words(e):
    """(what failed, what to do) of an error that is not ours, without the words of Python."""
    if isinstance(e, PermissionError):
        return 'no hay permiso para leer o escribir un archivo', 'usa --work con una carpeta tuya donde puedas escribir y revisa si el antivirus bloqueó algo.'
    if isinstance(e, OSError) and (e.errno == 28 or getattr(e, 'winerror', None) == 112):
        return 'no queda espacio en el disco', 'libera espacio, o usa --work con una carpeta de otro disco.'
    if isinstance(e, zipfile.BadZipFile) or isinstance(e, EOFError):
        return 'el ZIP está incompleto o dañado', GET_IT_AGAIN
    if isinstance(e, subprocess.TimeoutExpired):
        return 'un comando tardó más de %d segundos' % TIMEOUT, 'cierra otros programas y repite. Si vuelve a pasar, avisa a quien te dio el paquete.'
    return 'la respuesta no es la esperada (%s)' % type(e).__name__, TELL


def compiled(path):
    return '__pycache__' in path.casefold().split('/') or path.casefold().endswith(('.pyc', '.pyo', '.pyd'))


def some(paths, limit=5):
    return ', '.join(paths[:limit]) + (' y %d más' % (len(paths) - limit) if len(paths) > limit else '')


def explain(total, missing, changed, extra):
    """Raise the failure of a copy that is not the one its manifest describes."""
    code, others = [p for p in extra if compiled(p)], [p for p in extra if not compiled(p)]
    found = []
    if missing:
        found.append(('faltan %d de %d archivos (%s): la extracción quedó a medias o alguien los borró' % (len(missing), total, some(missing)), EXTRACT_AGAIN))
    if changed:
        found.append(('cambiaron archivos del programa: ' + some(changed), EXTRACT_AGAIN))
    if code:
        found.append(('hay archivos compilados de Python (%s), y Python los usaría en lugar del programa que se puede revisar' % some(code), NO_BYTECODE))
    if others:
        found.append(('%s %d que el paquete no trae: %s' % ('sobra' if len(others) == 1 else 'sobran', len(others), some(others)),
                      'mueve esos archivos a otra carpeta: en la del programa solo debe estar el programa. Si no los pusiste tú, extrae otra vez el ZIP.'))
    if found:
        raise Failed('; '.join(what for what, _ in found), found[0][1])


def check_folder(folder):
    """Compare an extracted copy with its manifest, without help from the copy itself. -> (files, version)"""
    name = 'PACKAGE_MANIFEST.json'
    inner = [d for d in sorted(folder.iterdir()) if (d / name).is_file()] if folder.is_dir() and not (folder / name).is_file() else []
    folder = inner[0] if len(inner) == 1 else folder
    need((folder / name).is_file(), 'esta no es la carpeta de un paquete de MCL, o la extracción no terminó: no está ' + name,
         'indica la carpeta «mcl-…» que sale del ZIP. Si es esa, ' + EXTRACT_AGAIN)
    try:
        man = json.loads((folder / name).read_text(encoding='utf-8'))
        want = {f['path']: (f['bytes'], f['sha256']) for f in man['files']}
        version = str(man['version'])
        ok = bool(want) and all(isinstance(p, str) for p in want)
    except (ValueError, KeyError, TypeError):
        ok = False
    need(ok, 'el manifiesto del paquete no se puede leer', EXTRACT_AGAIN)
    here = {p: d for p, d in listing(folder).items() if d != 'folder' and p != name}
    changed = sorted(p for p, (_size, digest) in want.items() if p in here and here[p] != digest)
    explain(len(want), sorted(p for p in want if p not in here), changed, sorted(p for p in here if p not in want))
    return len(want), version


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def listing(folder):
    """{relative path: digest, or 'folder' / 'link'} of everything below a folder."""
    out = {}
    for base, dirs, files in os.walk(folder):
        for d in dirs:
            p = Path(base, d)
            out[p.relative_to(folder).as_posix()] = 'link' if p.is_symlink() else 'folder'
        for f in files:
            p = Path(base, f)
            out[p.relative_to(folder).as_posix()] = 'link' if p.is_symlink() else sha256(p)
    return out


def inside(path, folder):
    a, b = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
    return a == b or a.startswith(b + os.sep)


def extract(archive, target):
    """Extract into an empty folder. Refuses absolute or parent paths, links, repeated names and more than one top folder."""
    with zipfile.ZipFile(archive) as z:
        items, seen, total = z.infolist(), set(), 0
        need(items, 'el ZIP está incompleto o dañado: no trae archivos', GET_IT_AGAIN)
        code = [i.filename for i in items if compiled(i.filename)]
        need(not code, 'el paquete trae archivos compilados de Python: %s. Python los usaría en lugar del programa que se puede revisar' % some(code))
        for i in items:
            p = PurePosixPath(i.filename)
            total += i.file_size
            if (p.is_absolute() or '..' in p.parts or '\\' in i.filename or ':' in i.filename or i.filename.casefold() in seen
                    or (i.external_attr >> 16) & 0o170000 not in (0, 0o100000) or total > MAX_BYTES or len(p.parts) < 2):
                raise Failed('el paquete trae una entrada que no es segura', 'no lo extraigas a mano ni lo uses: avisa a quien te lo dio.')
            seen.add(i.filename.casefold())
        tops = {PurePosixPath(i.filename).parts[0] for i in items}
        need(len(tops) == 1, 'el paquete debe tener una sola carpeta raíz')
        z.extractall(target)
    return Path(target) / tops.pop()


class Check:
    def __init__(self, archive, digest, box):
        self.archive, self.digest, self.box = Path(archive), digest, Path(box)
        self.home = Path.home()
        self.steps, self.audits, self.n = [], [], 0
        self.apps, self.data, self.profile = self.box / 'programa', self.box / 'mis datos', self.box / 'perfil'
        self.temp, self.aux, self.skills = self.box / 'temporales', self.box / 'comprobador', self.box / 'mis skills'
        for d in (self.apps, self.data, self.profile / 'AppData' / 'Roaming', self.profile / 'AppData' / 'Local', self.temp, self.aux,
                  self.skills / 'minutas-de-ejemplo'):
            d.mkdir(parents=True)
        (self.aux / 'auditor.py').write_text(AUDITOR, encoding='utf-8', newline='\n')
        (self.skills / 'minutas-de-ejemplo' / 'SKILL.md').write_text(SKILL, encoding='utf-8', newline='\n')
        self.env = {'PATH': os.path.dirname(sys.executable), 'TEMP': str(self.temp), 'TMP': str(self.temp), 'TMPDIR': str(self.temp),
                    'HOME': str(self.profile), 'USERPROFILE': str(self.profile), 'APPDATA': str(self.profile / 'AppData' / 'Roaming'),
                    'LOCALAPPDATA': str(self.profile / 'AppData' / 'Local')}
        if os.name == 'nt':
            self.env['SYSTEMROOT'] = os.environ.get('SYSTEMROOT', r'C:\Windows')
        self.quiet = {d: listing(d) for d in (self.profile, self.temp, self.skills)}

    # --- processes -------------------------------------------------------------------------------------------------------
    def clean(self, text):
        """The text without paths of this computer."""
        for path, name in ((self.box, '<carpeta de prueba>'), (sys.base_prefix, '<python>'), (self.home, '<perfil>')):
            for form in {str(path), str(path).replace('\\', '\\\\'), Path(path).as_posix(), os.path.realpath(path)}:
                text = re.sub(re.escape(form), lambda _m, n=name: n, text, flags=re.I)
        return text

    def spawn(self, argv, extra=None, data=None):
        r = subprocess.run(argv, cwd=self.root, env=dict(self.env, **(extra or {})), input=data or b'', capture_output=True, timeout=TIMEOUT)
        return r.returncode, r.stdout, r.stderr.decode('utf-8', 'replace')

    def audited(self, kind, target, *args, **kw):
        self.n += 1
        log = self.aux / f'registro_{self.n:02d}.json'
        res = self.spawn([sys.executable, '-I', '-B', str(self.aux / 'auditor.py'), str(log), str(self.root), kind, target, *map(str, args)], **kw)
        need(log.is_file(), 'el proceso terminó sin dejar su registro: ' + self.clean(res[2][-400:]))
        self.audits.append(json.loads(log.read_text(encoding='utf-8')))
        return res

    def cli(self, module, *args, code=0):
        rc, out, err = self.audited('module', module, *args)
        need(rc == code, f'{module} {args[0]}: código {rc}, se esperaba {code}. ' + self.clean((err or out.decode("utf-8", "replace"))[-400:]))
        res = json.loads(out.decode('utf-8'))
        need(('error' in res) == (code != 0), f'{module} {args[0]}: la respuesta no corresponde al código de salida')
        return res

    def search(self, library, words):
        return [i['id'] for i in self.cli('mcl_core', '--db', library, 'search', words)['items']]

    def talk(self, argv, env, library_id, audited):
        """A session with the MCP server: discover, list, search, detail, statistics, an unknown method and the end of input."""
        asks = [('server/discover', {}), ('tools/list', {}), ('tools/call', {'name': 'mcl_search', 'arguments': {'query': 'release notes'}}),
                ('tools/call', {'name': 'mcl_get_observation', 'arguments': {'id': library_id}}),
                ('tools/call', {'name': 'mcl_stats', 'arguments': {}}), ('no/existe', {})]
        data = b''.join(json.dumps({'jsonrpc': '2.0', 'id': n, 'method': m, 'params': {**p, '_meta': META}}).encode() + b'\n'
                        for n, (m, p) in enumerate(asks, 1))
        rc, out, err = self.audited('path', *argv, extra=env, data=data) if audited else self.spawn(argv, extra=env, data=data)
        need(rc == 0, f'el servidor MCP terminó con código {rc}: ' + self.clean(err[-400:]))
        got = {r['id']: r for r in map(json.loads, out.decode('utf-8').splitlines())}
        need(sorted(got) == list(range(1, len(asks) + 1)), 'el servidor MCP no respondió una vez a cada petición')
        need(got[1]['result']['supportedVersions'] == [PROTOCOL], 'versión del protocolo inesperada')
        need([t['name'] for t in got[2]['result']['tools']] == TOOLS, 'las herramientas no son las cinco documentadas')
        need(library_id in [i['id'] for i in got[3]['result']['structuredContent']['items']], 'mcl_search no encontró la skill de demostración')
        need(got[4]['result']['structuredContent']['item']['id'] == library_id, 'mcl_get_observation devolvió otra observación')
        need(not got[5]['result'].get('isError'), 'mcl_stats devolvió un error')
        need(got[6]['error']['code'] == -32601, 'un método desconocido debía rechazarse con -32601')
        need(str(self.box) not in err and str(self.box) not in out.decode('utf-8'), 'el servidor reveló una ruta')

    # --- steps -----------------------------------------------------------------------------------------------------------
    def step(self, title, fn):
        remedy = None
        try:
            detail = fn() or ''
        except Failed as e:
            detail, remedy = str(e), e.remedy
        except (OSError, EOFError, ValueError, KeyError, IndexError, TypeError, zipfile.BadZipFile, subprocess.TimeoutExpired) as e:
            detail, remedy = in_words(e)
        self.steps.append({'paso': title, 'ok': remedy is None, 'detalle': detail, **({'que_hacer': remedy} if remedy else {})})
        print(('[FALLA] ' if remedy else '[BIEN]  ') + title + (f': {detail}' if detail else '') + (f'\n        Qué hacer: {remedy}' if remedy else ''), flush=True)
        return remedy is None

    def run(self):
        first = [('El archivo es el que se entregó', self.s_digest), ('Extracción en una carpeta con espacios y acentos', self.s_extract),
                 ('Verificador del paquete', self.s_verify)]
        rest = [('Biblioteca nueva', self.s_init), ('Demostración', self.s_demo), ('Búsqueda y detalle', self.s_search),
                ('Importar una skill de ejemplo', self.s_import), ('Respaldo y doctor', self.s_backup),
                ('Servidor MCP por stdio', self.s_mcp), ('Comandos de README.md, tal como están escritos', self.s_readme),
                ('No se escribió nada fuera de la carpeta de datos', self.s_nothing_outside)]
        for title, fn in first:
            if not self.step(title, fn):
                return False
        for title, fn in rest:        # one failure does not hide the next ones
            self.step(title, fn)
        return all(s['ok'] for s in self.steps)

    def s_digest(self):
        got = sha256(self.archive)
        if self.digest is None:
            return 'no se dio un SHA-256 con el cual comparar; el del archivo es ' + got
        need(got == self.digest.lower(), 'el SHA-256 no coincide con el esperado: el archivo está incompleto, cambió o no es el que te dieron', GET_IT_AGAIN)
        return got

    def s_extract(self):
        self.root = extract(self.archive, self.apps)
        need(any(ord(c) > 127 for c in str(self.root)) and ' ' in str(self.root), 'la ruta de prueba no tiene espacios y acentos')
        self.program = listing(self.root)

    def s_verify(self):
        rc, out, err = self.audited('path', str(self.root / 'tools' / 'release' / 'verify_package.py'))
        need(rc in (0, 2) and out, 'el verificador del paquete no terminó: ' + self.clean(err[-400:]))
        res = json.loads(out)
        need(not res['error'], 'el paquete no trae un manifiesto que se pueda leer')
        explain(res['files'], res['missing'], res['changed'], res['extra'])
        need(rc == 0, 'el paquete extraído no coincide con su manifiesto')
        self.manifest = json.loads((self.root / 'PACKAGE_MANIFEST.json').read_text(encoding='utf-8'))
        return f'{res["files"]} archivos, versión {self.manifest["version"]}, commit {self.manifest["source"]["commit"][:12]}'

    def s_init(self):
        self.lib = self.data / 'mi biblioteca.sqlite'
        self.cli('mcl_library', 'init', self.lib)
        before = sha256(self.lib)
        self.cli('mcl_library', 'init', self.lib, code=2)
        need(sha256(self.lib) == before, 'un segundo init cambió la biblioteca')

    def s_demo(self):
        self.demo = self.data / 'demostración.sqlite'
        n = self.cli('mcl_library', 'demo', self.demo)['import']['inserted']
        need(n > 0, 'la demostración no cargó nada')
        return f'{n} skills sintéticas'

    def s_search(self):
        found = self.search(self.demo, 'release notes')
        need(found, 'la búsqueda no encontró nada')
        self.demo_id = found[0]
        need(self.cli('mcl_core', '--db', self.demo, 'get', self.demo_id)['item']['id'] == self.demo_id, 'el detalle es de otra observación')
        need(self.search(self.demo, 'purple elephant') == [], 'una búsqueda sin sentido devolvió resultados')

    def s_import(self):
        before = sha256(self.lib)
        plan = self.cli('mcl_library', 'import', self.skills, '--library', self.lib)['plan_sha256']
        need(sha256(self.lib) == before, 'la vista previa escribió en la biblioteca')
        self.cli('mcl_library', 'import', self.skills, '--library', self.lib, '--apply', code=2)
        self.cli('mcl_library', 'import', self.skills, '--library', self.lib, '--apply', '--plan-sha', '0' * 64, code=2)
        need(self.cli('mcl_library', 'import', self.skills, '--library', self.lib, '--apply', '--plan-sha', plan)['inserted'] == 1, 'no se importó la skill')
        need(self.cli('mcl_library', 'import', self.skills, '--library', self.lib, '--apply', '--plan-sha', plan)['inserted'] == 0, 'reimportar duplicó la skill')
        self.mine = self.search(self.lib, 'minutas acuerdos')
        need(len(self.mine) == 1, 'la skill importada no aparece en la búsqueda')

    def s_backup(self):
        copy = self.data / 'respaldo.sqlite'
        self.cli('mcl_library', 'backup', self.lib, copy)
        self.cli('mcl_library', 'backup', self.lib, copy, code=2)
        for p in (self.lib, copy):
            need(self.cli('mcl_library', 'doctor', p)['ok'] is True, 'doctor encontró problemas')
        need(self.search(copy, 'minutas acuerdos') == self.mine, 'el respaldo no responde igual que la biblioteca')

    def s_mcp(self):
        self.talk([str(self.root / 'mcl_mcp' / 'run.py')], {'MCL_DB': str(self.demo)}, self.demo_id, audited=True)
        return 'cinco herramientas, protocolo ' + PROTOCOL

    def s_readme(self):
        """Every `python` and `mkdir` line of the fenced blocks, in order, from the program folder; PLAN_SHA and OBS_ID are
        replaced by what the previous commands printed, as the text asks. Then the MCP configuration it shows."""
        text = (self.root / 'README.md').read_text(encoding='utf-8')
        blocks = re.findall(r'^```(\w*)\n(.*?)^```', text, re.M | re.S)
        lines = [ln.strip() for _k, b in blocks for ln in b.splitlines() if re.match(r'\s*(?:python|mkdir) ', ln)]
        need(len(lines) >= 8, 'README.md no muestra los comandos esperados')
        known = {}
        for ln in lines:
            for name, value in known.items():
                ln = ln.replace(name, value)
            argv = shlex.split(ln)
            if argv[0] == 'mkdir':
                (self.root / argv[1]).mkdir()
                continue
            rc, out, err = self.spawn([sys.executable, *argv[1:]])
            need(rc == 0, f'«{ln}» terminó con código {rc}. ' + self.clean((err or out.decode('utf-8', 'replace'))[-400:]))
            if 'check_install.py' in ln:        # the only one that answers with text for a person
                continue
            res = json.loads(out.decode('utf-8'))
            if 'plan_sha256' in res:
                known['PLAN_SHA'] = res['plan_sha256']
            if res.get('items'):
                known['OBS_ID'] = res['items'][0]['id']
        servers = [json.loads(b)['mcpServers']['mcl'] for k, b in blocks if k == 'json']
        need(len(servers) == 1, 'README.md debe mostrar una configuración MCP')
        there = self.apps / 'mcl-datos'

        def real(s):
            return s.replace('RUTA_DEL_PROGRAMA', self.root.as_posix()).replace('RUTA_DE_TUS_DATOS', there.as_posix())
        s = servers[0]
        need(s['command'] == 'python', 'la configuración MCP no usa python')
        self.talk([sys.executable, *map(real, s['args'])], {k: real(v) for k, v in s['env'].items()}, self.demo_id, audited=False)
        return f'{len(lines)} comandos y la configuración MCP'

    def s_nothing_outside(self):
        now = listing(self.root)
        touched = sorted(p for p in set(now) | set(self.program) if now.get(p) != self.program.get(p))
        need(not touched, 'cambió la carpeta del programa: ' + some(touched))
        for folder, before in self.quiet.items():
            need(listing(folder) == before, 'se escribió en la carpeta «%s»' % folder.name)
        need({p.name for p in self.apps.iterdir()} <= {self.root.name, 'mcl-datos'}, 'hay algo inesperado junto al programa')
        need(sorted(p.name for p in self.box.iterdir()) == sorted(p.name for p in (self.apps, self.data, self.profile, self.temp, self.aux, self.skills)),
             'hay algo inesperado en la carpeta de prueba')
        blocked = sorted({e for a in self.audits for e in a['blocked']})
        need(not blocked, 'intentó abrir procesos, red o registro: ' + ', '.join(blocked))
        written = {p for a in self.audits for p in a['written']}
        stray = sorted(p for p in written if not (inside(p, self.data) or inside(p, self.temp)) and p.lower() not in ('nul', os.devnull, '\\\\.\\nul'))
        need(not stray, 'escribió fuera de la carpeta de datos: ' + ', '.join(self.clean(p) for p in stray[:5]))
        need(written, 'el registro de auditoría está vacío: la comprobación no probaría nada')
        python = {sys.prefix, sys.base_prefix, os.path.dirname(sys.executable)}
        read = sorted({p for a in self.audits for p in a['read'] if inside(p, self.home) and not inside(p, self.box) and not any(inside(p, d) for d in python)})
        need(not read, 'leyó dentro del perfil real: ' + ', '.join(self.clean(p) for p in read[:5]))
        return f'{len(self.audits)} procesos auditados, {len(written)} rutas escritas, todas en la carpeta de datos'


def discard(box):
    """Deletes the temporary folder; if something of it stays, says where."""
    shutil.rmtree(box, ignore_errors=True)
    if box.exists():
        print('AVISO: no se pudo borrar toda la carpeta temporal; puedes borrarla a mano:', box)


def stop(message, remedy):
    print('ERROR: %s.\nQué hacer: %s' % (message, remedy))
    raise SystemExit(2)


def find_archive():
    here = Path(__file__).resolve().parent
    found = sorted(here.glob('mcl-*.zip'))
    if not found and (here.parents[1] / 'PACKAGE_MANIFEST.json').is_file():      # tools/release of an extracted copy
        return here.parents[1]
    if len(found) != 1:
        stop('no sé qué paquete comprobar: junto a este programa %s' % ('hay %d archivos mcl-*.zip' % len(found) if found else 'no hay ningún mcl-*.zip'),
             'escribe después de check_install.py la ruta del ZIP, o la de la carpeta ya extraída.')
    return found[0]


def new_name(prefix):
    """tempfile.mkdtemp and its family try again for ever when Windows denies the folder: here a refusal is a refusal."""
    return prefix + os.urandom(4).hex()


def try_to_write(folder, what, remedy):
    probe = Path(folder) / new_name('.mcl-prueba-')
    try:
        with open(probe, 'xb'):
            pass
        probe.unlink()
    except OSError:
        stop('no se puede escribir en %s' % what, remedy)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='check_install', description='Comprueba una instalación limpia de MCL en una carpeta temporal.')
    ap.add_argument('archive', nargs='?', help='paquete mcl-VERSION.zip, o una carpeta ya extraída, que solo se compara con su manifiesto')
    ap.add_argument('--sha256', help='SHA-256 esperado; por omisión, el del archivo .sha256 que está junto al paquete')
    ap.add_argument('--report', help='carpeta existente donde guardar resultado_instalacion.json')
    ap.add_argument('--work', help='carpeta donde crear la carpeta temporal; por omisión, la del sistema')
    ap.add_argument('--keep', action='store_true', help='conserva la carpeta temporal')
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(errors='replace')
    archive = Path(a.archive) if a.archive else find_archive()
    if archive.is_dir():
        try:
            n, version = check_folder(archive)
        except Failed as e:
            stop(str(e), e.remedy)
        except OSError as e:
            stop(*in_words(e))
        print('BIEN: los %d archivos son los del paquete, versión %s. Para probar que funciona, ejecuta esta comprobación con el ZIP.' % (n, version))
        return 0
    if not archive.is_file():
        stop('No existe el archivo del paquete: %s' % archive.name, 'revisa la ruta. Si tiene espacios, escríbela entre comillas.')
    if a.report:
        remedy = 'indica en --report una carpeta que exista y donde puedas escribir, como una dentro de Documentos.'
        if not Path(a.report).is_dir():
            stop('la carpeta del informe no existe', remedy)
        if (Path(a.report) / 'resultado_instalacion.json').exists():
            stop('la carpeta del informe ya tiene un resultado_instalacion.json', 'guárdalo en otro lugar o indica otra carpeta: no se reemplaza.')
        try_to_write(a.report, 'la carpeta del informe', remedy)
    beside = Path(str(archive) + '.sha256')
    try:
        digest = a.sha256 or (beside.read_text(encoding='ascii').split()[0] if beside.is_file() else None)
    except (OSError, ValueError, IndexError):
        stop('el archivo .sha256 que está junto al paquete no se puede leer', GET_IT_AGAIN)
    try:
        box = Path(a.work or tempfile.gettempdir()).resolve() / new_name('MCL instalación de prueba ñ ')
        box.mkdir(mode=0o700)
    except OSError:
        stop('no se puede crear la carpeta temporal', 'usa --work con una carpeta que exista y donde puedas escribir, o cambia la variable TEMP.')
    try:
        c = Check(archive, digest, box)
        ok = c.run()
        report = {'format': FORMAT, 'resultado': 'APROBADO' if ok else 'NO APROBADO', 'pasos': c.steps,
                  'paquete': {'archivo': archive.name, 'sha256': sha256(archive), 'sha256_esperado': digest,
                              'commit': getattr(c, 'manifest', {}).get('source', {}).get('commit')},
                  'entorno': {'python': platform.python_version(), 'sistema': platform.system(), 'version': platform.version(),
                              'maquina': platform.machine(), 'sqlite': sqlite3.sqlite_version},
                  'alcance': 'Vale para el equipo y la cuenta donde se ejecutó. Quien lo ejecuta debe anotar cuáles son.'}
    finally:
        if a.keep:
            print('Carpeta conservada:', box)
        else:
            discard(box)
    if a.report:
        with open(Path(a.report) / 'resultado_instalacion.json', 'x', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(report, ensure_ascii=False, indent=1) + '\n')
    print('RESULTADO: %s (%d de %d pasos)' % (report['resultado'], sum(s['ok'] for s in c.steps), len(c.steps)))
    return 0 if ok else 2


if __name__ == '__main__':
    sys.exit(main())
