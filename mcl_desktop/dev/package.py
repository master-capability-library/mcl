"""A folder that can be copied and opened with a double click: the window, its Python and its notices (FINAL 12, H3 candidate; not an installer).

    python -B mcl_desktop/dev/package.py <new folder> [--tools <folder>] [--work <folder>] [--public]
    python -B mcl_desktop/dev/package.py --modules              # what MODULES should say now

  --tools   the folder with `cargo-home` and `rust-*/bin/cargo.exe` (or MCL_RUST_TOOLS). Without it, the cargo of the PATH
  --public  makes no folder while something is missing to give it to somebody else (notices.missing): the holder of the rights or a licence
  --work    where the sources are frozen and compiled (build/package, never versioned). With the same one, only the window is compiled again

It downloads nothing, installs nothing, signs nothing and writes only in those two folders. The folder appears complete or it does not appear:

    MCL.exe           the host, compiled without MCL_PYTHON: it looks for the other two next to itself
    app/              MODULES, the data that they read and the bridge
    python/           the Python that runs this program, without tests, Tk, installers or packages, checked against the signatures of python.org
    AVISOS.txt, AVISOS_PYTHON.html, AVISOS_RUST.html, NOTICE.txt (when there is one), README.txt, LEEME.txt, SHA256SUMS.txt
"""
import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (HERE, ROOT):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))
import notices  # noqa: E402

# What travels of MCL besides the bridge. It is written here so that a new module is a decision; closure() says when it is not true any more.
MODULES = {
    'code': 'base_schema db_identity migrate',
    'mcl_community': '__init__ flow package privacy',
    'mcl_core': '__init__ __main__ cursor engine errors ids ranking readonly semantics text',
    'mcl_evaluation': '__init__ __main__ analysis evaluators examples plans runs',
    'mcl_experience': '__init__ store',
    'mcl_library': '__init__ __main__ diagnosis diff exchange library maintenance manifests quiet restore skills_import strict',
    'mcl_mcp': '__init__ activity protocol schema tools',
    'mcl_recommend': '__init__ build check claims evidence shape',
    'mcl_records': '__init__',
    'mcl_services': '__init__ catalog errors fsguard install_plan library manager model packages pathrules projects projects_store validation verify',
    'mcl_trust': '__init__ review sheet',
}
DATA = ('code/001.sql', 'code/migrations/*.sql', 'mcl_desktop/bridge/contract/*.txt')
BRIDGE = ('mcl_desktop/__init__.py', 'mcl_desktop/bridge/*.py', 'mcl_desktop/bridge/areas/*.py', 'mcl_desktop/bridge/fixtures/*.py')
BY_NAME = {'mcl_desktop/bridge/session.py'}                     # loads areas/ and fixtures/, which travel whole
MEASURED = 'mcl_evaluation/plans.py'                            # with it, everything that it measures: without that MCL says that it is another product

NOT_IN_LIB = {'__pycache__', 'site-packages', 'test', 'tests', 'idlelib', 'tkinter', 'turtledemo', 'turtle.py', 'ensurepip', 'venv', 'lib2to3'}
NOT_A_DLL = re.compile(r'(?i)_test|_ctypes_test|_tkinter|tcl|tk\d|zlib1|\.ico$')
# Of 3.12.7, two files are not in the signed list of the library, and it is not known why. They were read: nothing strange in them.
UNLISTED = {'xml/__init__.py', 'zipfile/__init__.py'}
SIGNERS = ('CN=Python Software Foundation,', 'CN=Microsoft Windows Software Compatibility Publisher,', 'CN=Microsoft Corporation,')
TARGET = 'x86_64-pc-windows-msvc'


class Stop(Exception):
    """The folder is not made. The message says what to do."""


# --- what travels of MCL -----------------------------------------------------------------------------------------------------

def _sources(root):
    """{name of the module: its file}, of everything that could be imported."""
    out, code = {}, root / 'code'                               # mcl_library puts code/ in sys.path
    for base, path in [(root, p) for folder in root.glob('mcl_*') for p in folder.rglob('*.py')] + [(code, p) for p in code.rglob('*.py')]:
        parts = path.relative_to(base).with_suffix('').parts
        out['.'.join(parts[:-1] if parts[-1] == '__init__' else parts)] = path
    return out


def _imports(path, root):
    """Every name that the file imports, also inside a function."""
    package = path.relative_to(root).parts[:-1]
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = '.'.join([*(package[:len(package) - node.level + 1] if node.level else ()), *([node.module] if node.module else [])])
            yield base
            yield from (f'{base}.{a.name}' for a in node.names)


def closure(root=ROOT):
    """The files .py that the bridge can come to import, with the ones that MCL measures of itself. Paths from the root, in order."""
    todo, seen, modules = [p for pattern in BRIDGE for p in root.glob(pattern)], set(), _sources(root)
    while todo:
        path = todo.pop()
        rel = path.relative_to(root).as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        for name in _imports(path, root):
            top = name.split('.')[0]
            if top == 'importlib' and rel not in BY_NAME:
                raise Stop(f'{rel} loads modules by name: say in package.py which ones and add it to BY_NAME')
            found = [modules[part] for n in range(1, name.count('.') + 2) if (part := '.'.join(name.split('.')[:n])) in modules]
            if not found and (top not in sys.stdlib_module_names or top in NOT_IN_LIB):
                raise Stop(f'{rel} needs {top}, which does not travel')
            todo += found
    if MEASURED in seen:
        from mcl_evaluation import plans
        seen |= {p.relative_to(plans._ROOT).as_posix() for p in plans.measured() if p.suffix == '.py'}
    return sorted(seen)


def grouped(files):
    """closure() as MODULES writes it: without the bridge, which travels whole."""
    out = {}
    for rel in files:
        if not rel.startswith('mcl_desktop/'):
            folder, _, name = rel.rpartition('/')
            out.setdefault(folder, []).append(name.removesuffix('.py'))
    return {k: ' '.join(sorted(v)) for k, v in sorted(out.items())}


def app_files(root=ROOT):
    """What goes in app/. It stops when MODULES does not say what the code imports."""
    files, now = closure(root), None
    if (now := grouped(files)) != MODULES:
        lines = [f'  {"+" if k in now and n in now[k].split() else "-"} {k}/{n}' for k in sorted({*now, *MODULES})
                 for n in sorted(set(now.get(k, '').split()) ^ set(MODULES.get(k, '').split()))]
        raise Stop('MODULES of package.py is not what the bridge imports (+ is missing, - is not used). Look at them and paste --modules:\n' + '\n'.join(lines))
    data = [p.relative_to(root).as_posix() for pattern in DATA for p in sorted(root.glob(pattern))]
    return files + data


def copy(files, source, target):
    for rel in files:
        (target / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / rel, target / rel)


# --- Python ------------------------------------------------------------------------------------------------------------------

def python_files(base):
    """-> what travels of an installed Python, paths from its folder."""
    out = [p for p in base.iterdir() if re.fullmatch(r'(?i)python\.exe|python3\d*\.dll|vcruntime\w*\.dll|LICENSE\.txt', p.name)]
    out += [p for p in (base / 'DLLs').iterdir() if not NOT_A_DLL.search(p.name)]
    for folder, folders, names in os.walk(base / 'Lib'):
        folders[:] = [f for f in folders if f not in NOT_IN_LIB]
        out += [Path(folder, n) for n in names if n not in NOT_IN_LIB]
    return sorted(p.relative_to(base).as_posix() for p in out)


def signatures(folder):
    """Windows says who signed each program and library, and the list of the library of Python."""
    system = Path(os.environ['SYSTEMROOT'], 'System32', 'WindowsPowerShell', 'v1.0')
    code = "Get-ChildItem -LiteralPath $env:LOOK -Recurse -File | Where-Object Extension -in .exe,.dll,.pyd,.cat | Get-AuthenticodeSignature | ForEach-Object { '{0}|{1}|{2}' -f $_.Status, $_.SignerCertificate.Subject, (Split-Path $_.Path -Leaf) }"
    env = {k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}      # the one of PowerShell 7 breaks the one of Windows
    said = subprocess.run([str(system / 'powershell.exe'), '-NoProfile', '-NonInteractive', '-Command', code], env={**env, 'LOOK': str(folder)}, capture_output=True, check=True).stdout.decode('ascii', 'replace').splitlines()
    bad = [line for line in said if not (line.startswith('Valid|') and line.split('|')[1].startswith(SIGNERS))]
    if bad or not said:
        raise Stop('without a valid signature of python.org or Microsoft: ' + '; '.join(bad or ['nothing was looked at']))
    return len(said)


def put_python(target):
    base = Path(sys.base_prefix)
    files = python_files(base)
    copy(files, base, target)
    signed = signatures(target)
    listed = (target / 'DLLs' / 'python_lib.cat').read_bytes()  # signed by python.org: it holds the SHA-256 of each file of the library
    lib = [f.removeprefix('Lib/') for f in files if f.startswith('Lib/')]
    other = {f for f in lib if (data := (target / 'Lib' / f).read_bytes()) and hashlib.sha256(data).digest() not in listed}
    if not other <= UNLISTED:
        raise Stop('files of the library of Python that python.org did not sign: ' + ', '.join(sorted(other - UNLISTED)[:9]))
    # With this file Python looks only in these two folders and does not load `site` (packages, .pth files), also when it is opened by hand.
    (target / f'python{sys.version_info.major}{sys.version_info.minor}._pth').write_text('Lib\nDLLs\n', encoding='ascii')
    return signed, len(lib) - len(other)


# --- the program -------------------------------------------------------------------------------------------------------------

def freeze(source):
    """The sources as they are now, in a folder that nobody else is writing."""
    shutil.rmtree(source, ignore_errors=True)
    copy(app_files(), ROOT, source)
    for folder in ('host', 'web'):
        shutil.copytree(ROOT / 'mcl_desktop' / folder, source / 'mcl_desktop' / folder, ignore=shutil.ignore_patterns('gen', 'permissions', 'node_modules'))
    copy(['LICENSE', 'tools/release/identity.txt', *(['NOTICE'] if (ROOT / 'NOTICE').is_file() else [])], ROOT, source)
    said = dict(re.findall(r'^(titular|anio) = (?!\{\{)(.+)$', (source / 'tools' / 'release' / 'identity.txt').read_text(encoding='utf-8'), re.M))
    if len(said) == 2:                                          # the properties of MCL.exe say the same as NOTICE
        config = source / 'mcl_desktop' / 'host' / 'Tauri.toml'
        line = json.dumps(f'Copyright {said["anio"].strip()} {said["titular"].strip()}', ensure_ascii=False)
        config.write_text(re.sub(r'^\[bundle\]$', lambda m: f'[bundle]\ncopyright = {line}', config.read_text(encoding='utf-8'), count=1, flags=re.M), encoding='utf-8', newline='\n')


def compile_host(source, target, tools):
    """-> (the program, what cargo says of its packages, the notice of Rust or None, the version of Rust)."""
    clean = {k: v for k, v in os.environ.items() if not re.match(r'(?i)MCL_|CARGO|RUST|TAURI_', k)}
    subprocess.run(['node', str(source / 'mcl_desktop' / 'web' / 'build.mjs')], env=clean, check=True, stdout=subprocess.DEVNULL)
    cargo, rustc = 'cargo', 'rustc'
    if tools:
        found = sorted(Path(tools).glob('rust-*/bin/cargo.exe'))
        if len(found) != 1:
            raise Stop('--tools has to have one rust-*/bin/cargo.exe')
        cargo, rustc = str(found[0]), str(found[0].with_name('rustc.exe'))
        clean |= {'CARGO_HOME': str(Path(tools, 'cargo-home').resolve()), 'RUSTC': rustc}
    manifest = ['--locked', '--offline', '--manifest-path', str(source / 'mcl_desktop' / 'host' / 'Cargo.toml')]
    graph = json.loads(subprocess.run([cargo, 'metadata', '--format-version', '1', '--filter-platform', TARGET, *manifest], env=clean, check=True, capture_output=True).stdout)
    registry = {str(Path(p['manifest_path']).parents[1]) for p in graph['packages'] if p['source']}
    flags = [*(f'--remap-path-prefix={r}=crates' for r in sorted(registry)), f'--remap-path-prefix={source}=mcl', f'--remap-path-prefix={target}=target',
             '-Clink-arg=/DEPENDENTLOADFLAG:0x800',             # its libraries are the ones of System32, not a file with the same name next to it
             '-Clink-arg=/Brepro']                              # no date inside: the same sources give the same program
    env = {**clean, 'CARGO_TARGET_DIR': str(target), 'CARGO_ENCODED_RUSTFLAGS': '\x1f'.join(flags), 'CARGO_BUILD_JOBS': os.environ.get('CARGO_BUILD_JOBS', '6'), 'CARGO_TERM_COLOR': 'never'}
    subprocess.run([cargo, 'build', '--release', *manifest], env=env, check=True)
    say = lambda *words: subprocess.run([rustc, *words], env=clean, check=True, capture_output=True, text=True).stdout  # noqa: E731
    notice = Path(say('--print', 'sysroot').strip(), 'share', 'doc', 'rust', 'COPYRIGHT-library.html')
    return target / 'release' / 'mcl-desktop.exe', graph, notice if notice.is_file() else None, say('--version').split()[1]


# --- checks of the folder ----------------------------------------------------------------------------------------------------

def leaks(folder, *paths):
    """Names of this computer, private paths and leftovers of the work: [(file, what)]. The names are not repeated."""
    home = Path.home()
    names = {v.lower() for v in (home.name, os.environ.get('USERNAME', ''), os.environ.get('COMPUTERNAME', '')) if len(v) > 3 and v.lower() not in ('user', 'usuario', 'admin', 'runner')}
    names |= {form for p in (home, ROOT, *paths) for form in (str(p).lower(), p.as_posix().lower(), str(p).lower().replace('\\', '\\\\'))}
    out = []
    for path in sorted(p for p in folder.rglob('*') if p.is_file()):
        rel, data = path.relative_to(folder).as_posix(), path.read_bytes().lower()
        if path.suffix.lower() in ('.pdb', '.pyc', '.pyo', '.map', '.log', '.sqlite', '.db', '.bak', '.orig') or '__pycache__' in rel:
            out.append((rel, 'a leftover'))
        if any(n.encode('utf-8') in data or n.encode('utf-16-le') in data for n in names):
            out.append((rel, 'a name or a path of this computer'))
        if not rel.startswith('python/') and re.search(rb'(?<![a-z0-9])[a-z]:(?:[\\/]+)users[\\/]+[a-z0-9]', data):      # examples of the manual of Python
            out.append((rel, 'the path of a person'))
    return out


def proof(python, run, *options, heard=None):
    """Asks the bridge of `run` every question of its contract with that Python -> {question: 'OK' or the code of its no}. `heard`: a file
    for what it writes in its error output (with the options -X importtime, every module that it imports)."""
    contract = {}
    for path in sorted((run.parent / 'contract').glob('*.txt')):
        for line in path.read_text(encoding='utf-8').splitlines():
            if words := line.split('#')[0].split():
                contract[f'{path.stem}.{words[0]}'] = [a.split('=', 1) for a in words[1:]]
    env = {k: os.environ[k] for k in ('SYSTEMROOT', 'TEMP', 'TMP') if k in os.environ}
    heard = heard or tempfile.TemporaryFile()                   # not a pipe: nobody reads it while it answers
    p = subprocess.Popen([str(python), '-I', '-B', *options, str(run), '--synthetic'], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=heard)
    try:
        ready = p.stdout.readline()
        if not ready:
            heard.seek(0)
            raise Stop('the bridge did not start: ' + heard.read().decode('utf-8', 'replace').strip()[-600:])
        version, n = json.loads(ready)['v'], 0

        def ask(op, args):
            nonlocal n
            n += 1
            p.stdin.write(json.dumps({'v': version, 'id': n, 'op': op, 'args': args}).encode() + b'\n')
            p.stdin.flush()
            return json.loads(p.stdout.readline() or b'{"ok": false, "error": {"code": "CLOSED"}}')
        first = ask('library.books', {})['result']['items'][0]['id']

        def value(kind):
            name, _, rest = kind.partition(':')
            return {'id': first, 'ids': [first], 'sha': '0' * 64, 'flag': False, 'text': 'prueba'}.get(name) if name not in ('int', 'one') else int(rest.split(':')[0]) if name == 'int' else rest.split('|')[0]
        said = {}
        for op, args in contract.items():
            answer = ask(op, {name: value(kind) for name, kind in args if not name.endswith('?')})
            said[op] = 'OK' if answer['ok'] else answer['error']['code']
        return said
    finally:
        p.stdin.close()
        p.wait(20)
        p.stdout.close()


def sums(folder):
    return ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(folder).as_posix()}\n'
                   for p in sorted(folder.rglob('*')) if p.is_file() and p.name != 'SHA256SUMS.txt')


# --- the folder --------------------------------------------------------------------------------------------------------------

README = '''Master Capability Library (MCL) {version}
First Developer Preview. Ventana experimental para Windows.
{private}
Qué es
  La ventana de MCL con Living Library. Todo lo que enseña es inventado: se crea al abrirla y se borra al cerrarla. No lee tus archivos ni
  tu biblioteca de MCL. No instala ni ejecuta capacidades. La interfaz está en español.

Cómo se abre
  Doble clic en MCL.exe. No se instala nada. Puedes copiar la carpeta completa a otro lugar; MCL.exe necesita app y python a su lado.

Qué necesita
  Windows 11 de 64 bits con Microsoft Edge WebView2, que Windows 11 ya incluye. No pide permisos de administrador ni otro Python.
  Solo se ha abierto en un equipo. Windows 10 no se ha probado.
  Si la ventana se cierra sola al abrirla o no aparece, revisa que WebView2 esté instalado.

Si Windows avisa
  El programa no tiene firma digital, así que SmartScreen puede decir que no lo reconoce. Ábrelo solo si sabes quién te dio la carpeta.
  SHA256SUMS.txt sirve para ver si un archivo se dañó al copiarlo; no demuestra quién hizo la carpeta.

Qué escribe
  %LOCALAPPDATA%\\local.mcl.desktop.candidate   lo que guarda el motor de la ventana. La siguiente vez que abres MCL se vacía.
  %TEMP%\\mcl-desktop-...                       los datos inventados. Se borran al cerrar; si el equipo se apaga de golpe pueden quedar.
  MCL no agrega nada al registro de Windows, al escritorio ni al menú Inicio.

Cómo quitarla
  Cierra la ventana y borra esta carpeta y %LOCALAPPDATA%\\local.mcl.desktop.candidate

Licencias
  Están en AVISOS.txt, AVISOS_PYTHON.html, AVISOS_RUST.html y python\\LICENSE.txt.

De dónde salió
  {origin}
'''
README_EN = '''Master Capability Library (MCL) {version}
First Developer Preview. Experimental window for Windows.
{private}
What it is
  The window of MCL with Living Library. Everything it shows is invented: it is made when you open it and deleted when you close it. It does
  not read your files or your MCL library. It does not install or run capabilities. Its interface is in Spanish.

How to open it
  Double-click MCL.exe. Nothing is installed. You can copy the whole folder somewhere else; MCL.exe needs app and python next to it.

What it needs
  Windows 11, 64-bit, with Microsoft Edge WebView2, which Windows 11 includes. It asks for no administrator rights and no other Python.
  It has been opened on one computer only. Windows 10 has not been tried.
  If the window closes at once or does not appear, check that WebView2 is installed.

If Windows warns you
  The program is not signed, so SmartScreen may say that it does not recognise it. Open it only if you know who gave you the folder.
  SHA256SUMS.txt shows whether a file was damaged when it was copied; it does not prove who made the folder.

What it writes
  %LOCALAPPDATA%\\local.mcl.desktop.candidate   what the engine of the window keeps. It is emptied the next time that you open MCL.
  %TEMP%\\mcl-desktop-...                       the invented data. Deleted when you close it; it may stay if the computer is switched off.
  MCL adds nothing to the Windows registry, the desktop or the Start menu.

How to remove it
  Close the window and delete this folder and %LOCALAPPDATA%\\local.mcl.desktop.candidate

Licences
  They are in AVISOS.txt, AVISOS_PYTHON.html, AVISOS_RUST.html and python\\LICENSE.txt.

Where it comes from
  {origin}
'''
ORIGIN_EN = (('Confirmación', 'Commit'), ('del repositorio de MCL', 'of the repository of MCL'), (', con cambios que todavía no están en él', ', with changes that are not in it yet'),
             ('Una copia de los archivos de MCL que no está en su repositorio.', 'A copy of the files of MCL that is not in its repository.'))
PRIVATE = '\nCOPIA PRIVADA PARA PROBAR. No la repartas: AVISOS.txt dice qué falta.\n', '\nPRIVATE COPY FOR TESTING. Do not give it to others: AVISOS.txt says what is missing.\n'


def origin():
    git = lambda *words: subprocess.run(['git', *words], cwd=ROOT, capture_output=True, text=True).stdout.strip()  # noqa: E731
    if not (top := git('rev-parse', '--show-toplevel')) or Path(top).resolve() != ROOT:
        return 'Una copia de los archivos de MCL que no está en su repositorio.'
    changed = git('status', '--porcelain', '--', 'mcl_desktop', *MODULES)
    return f'Confirmación {git("rev-parse", "HEAD")} del repositorio de MCL' + (', con cambios que todavía no están en él.' if changed else '.')


def make(folder, work, tools, public=False):
    if folder.exists():
        raise Stop('the folder exists; give the name of a new one')
    source, part = work / 'source', folder.with_name('.partial-' + folder.name)
    if part.exists():
        raise Stop(f'{part.name} is left from another time: look at it and remove it')
    where = origin()
    freeze(source)
    identity, third, notice = (source / 'tools' / 'release' / 'identity.txt').read_text(encoding='utf-8'), notices.third_party(notices.THIRD.read_text(encoding='utf-8')), source / 'NOTICE'

    def ready(packages):
        """-> what is missing to give the folder to somebody else. With --public, that stops it."""
        if (left := notices.missing(packages, identity, third, notice.is_file())) and public:
            raise Stop('this folder cannot be given to anybody yet. It is missing:\n' + '\n'.join(f'  {w}' for w in left))
        return left
    ready([{'name': n, 'licence': '', 'texts': ()} for n in notices.WITHOUT])      # what is known before compiling, so that the no does not take minutes
    program, graph, rust_notice, rust = compile_host(source, work / 'target', tools)
    if b'vcruntime140' in program.read_bytes().lower():
        raise Stop('the program needs vcruntime140.dll, which a new Windows does not have')
    packages = notices.crates(graph, (source / 'mcl_desktop' / 'host' / 'Cargo.lock').read_text(encoding='utf-8'))
    version = '.'.join(map(str, sys.version_info[:3]))
    page = Path(sys.base_prefix, 'Doc', 'html', 'license.html')
    if not page.is_file():
        raise Stop('this Python has no documentation, and its page of licences has to travel: ' + page.name)
    notices.python_says(Path(sys.base_prefix, 'LICENSE.txt').read_text(encoding='utf-8'), page.read_text(encoding='utf-8'), version)
    left = ready(packages)
    try:
        part.mkdir(parents=True)
        shutil.copyfile(program, part / 'MCL.exe')
        copy(app_files(source), source, part / 'app')
        signed, listed = put_python(part / 'python')
        if rust_notice:
            shutil.copyfile(rust_notice, part / 'AVISOS_RUST.html')
        shutil.copyfile(page, part / 'AVISOS_PYTHON.html')
        if notice.is_file():
            shutil.copyfile(notice, part / 'NOTICE.txt')
        text = notices.write(packages, python=version, rust=(rust, bool(rust_notice)), licence=(source / 'LICENSE').read_text(encoding='utf-8'),
                             identity=identity, third=third, notice=notice.is_file(), three=(source / 'build' / 'desktop' / 'vendor' / 'three.LICENSE.txt').read_text(encoding='utf-8'))
        (part / 'AVISOS.txt').write_text(text, encoding='utf-8-sig', newline='\r\n')
        ours, there = tomllib.loads((source / 'mcl_desktop' / 'host' / 'Tauri.toml').read_text(encoding='utf-8'))['version'], where
        for es, en in ORIGIN_EN:
            there = there.replace(es, en)
        for name, words, place, warn in (('LEEME.txt', README, where, PRIVATE[0]), ('README.txt', README_EN, there, PRIVATE[1])):
            (part / name).write_text(words.format(version=ours, origin=place, private=warn if left else ''), encoding='utf-8-sig', newline='\r\n')
        if found := leaks(part, work):
            raise Stop('this cannot leave the computer:\n' + '\n'.join(f'  {f}: {what}' for f, what in found))
        before = sums(part)
        said = proof(part / 'python' / 'python.exe', part / 'app' / 'mcl_desktop' / 'bridge' / 'run.py')
        if broken := sorted(op for op, code in said.items() if code in ('INTERNAL', 'CLOSED')):
            raise Stop('the bridge of the folder fails with: ' + ', '.join(broken))
        if sums(part) != before:
            raise Stop('the bridge writes in its own folder')
        (part / 'SHA256SUMS.txt').write_text(before, encoding='utf-8', newline='\n')
        part.rename(folder)
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    files = [p for p in folder.rglob('*') if p.is_file()]
    print(f'{folder.name}: {len(files)} files, {sum(p.stat().st_size for p in files) / 2 ** 20:.1f} MB; {len(said)} questions answered by its own Python; '
          f'{signed} signatures and {listed} files of the library of Python checked; {len(packages)} packages of Rust compared with Cargo.lock\n'
          f'MCL.exe {hashlib.sha256((folder / "MCL.exe").read_bytes()).hexdigest()}')


def main():
    p = argparse.ArgumentParser(description='Makes the portable folder of the MCL window.')
    p.add_argument('folder', nargs='?', type=Path)
    p.add_argument('--tools', default=os.environ.get('MCL_RUST_TOOLS'))
    p.add_argument('--work', type=Path, default=ROOT / 'build' / 'package')
    p.add_argument('--public', action='store_true')
    p.add_argument('--modules', action='store_true')
    a = p.parse_args()
    try:
        if a.modules:
            print('MODULES = {\n' + ''.join(f'    {k!r}: {v!r},\n' for k, v in grouped(closure()).items()) + '}')
        elif a.folder:
            make(a.folder.resolve(), a.work.resolve(), a.tools, a.public)
        else:
            p.error('give the name of a new folder')
    except (Stop, notices.Missing, subprocess.CalledProcessError) as e:
        sys.exit(f'package: {e}')


if __name__ == '__main__':
    main()
