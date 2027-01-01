"""mcl_desktop/dev/package.py and notices.py: what travels in the portable folder of the window (FINAL 12, H3 candidate).

Nothing is compiled and no window is opened here. What these tests cannot see is seen by package.py itself each time that it makes a folder
(signatures, packages of Rust, private paths, every question answered by the Python of the folder) and by window.ps1 with its MCL.exe.
"""
import hashlib, io, os, re, subprocess, sys, tarfile, tempfile, tomllib, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / 'mcl_desktop' / 'dev', ROOT):
    if str(p) not in sys.path:
        sys.path.append(str(p))
import notices  # noqa: E402
import package  # noqa: E402


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write(self, files):
        for name, text in files.items():
            (self.tmp / name).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / name).write_bytes(text if isinstance(text, bytes) else text.encode())


class WhatTravelsOfMCL(Folder):
    def test_the_list_is_what_the_code_imports(self):
        """When it fails: look at what is new and paste what `package.py --modules` prints."""
        self.assertEqual(package.MODULES, package.grouped(package.closure()))

    def test_a_copy_of_only_that_answers_every_question(self):
        """The real program, in a folder where nothing else exists, and every module that it imported is of the list."""
        files = package.app_files()
        package.copy(files, ROOT, self.tmp / 'app')
        with open(self.tmp / 'heard.txt', 'wb+') as heard:
            said = package.proof(sys.executable, self.tmp / 'app' / 'mcl_desktop' / 'bridge' / 'run.py', '-X', 'importtime', heard=heard)
            heard.seek(0)
            names = set(re.findall(r'^import time: +\d+ \| +\d+ \| +([\w.]+)\s*$', heard.read().decode('utf-8', 'replace'), re.M))
        self.assertEqual([op for op, code in said.items() if code in ('INTERNAL', 'CLOSED')], [])
        self.assertEqual({op.split('.')[0] for op in said} - {op.split('.')[0] for op, code in said.items() if code == 'OK'}, set(), 'areas that answered nothing')
        listed = {f.removesuffix('.py').removesuffix('/__init__').removeprefix('code/').replace('/', '.') for f in files if f.endswith('.py')}
        ours = {n for n in names if n.split('.')[0] in {f.split('.')[0] for f in listed}}
        self.assertGreater(len(ours), 20)
        self.assertEqual(ours - listed, set())

    def test_a_copy_without_one_of_them_is_noticed(self):
        files = package.app_files()
        files.remove('mcl_library/library.py')
        package.copy(files, ROOT, self.tmp / 'app')
        with self.assertRaisesRegex(package.Stop, '(?s)did not start.*mcl_library'):
            package.proof(sys.executable, self.tmp / 'app' / 'mcl_desktop' / 'bridge' / 'run.py')

    def test_it_reads_the_imports_as_python_does(self):
        self.write({'mcl_desktop/__init__.py': '', 'mcl_desktop/bridge/run.py': 'import json\nfrom mcl_a import Thing, two\n', 'mcl_a/__init__.py': '', 'mcl_a/thing.py': '',
                    'mcl_a/two.py': 'def f():\n    from . import three\n', 'mcl_a/three.py': 'import plain\n', 'mcl_a/unused.py': '', 'code/plain.py': ''})
        self.assertEqual(package.closure(self.tmp), ['code/plain.py', 'mcl_a/__init__.py', 'mcl_a/three.py', 'mcl_a/two.py', 'mcl_desktop/__init__.py', 'mcl_desktop/bridge/run.py'])
        self.assertEqual(package.grouped(package.closure(self.tmp)), {'code': 'plain', 'mcl_a': '__init__ three two'})
        with self.assertRaisesRegex(package.Stop, r'(?s)\+ mcl_a/two.*- mcl_core/engine'):
            package.app_files(self.tmp)
        for text, why in (('import numpy\n', 'needs numpy'), ('import tkinter\n', 'needs tkinter'), ('from importlib import import_module\n', 'by name')):
            with self.subTest(text=text), self.assertRaisesRegex(package.Stop, why):
                self.write({'mcl_a/two.py': text})
                package.closure(self.tmp)

    def test_what_mcl_measures_of_itself_travels_whole(self):
        """mcl_evaluation signs its experiments with the digest of its code: with a file less, the folder would say that it is another product."""
        from mcl_evaluation import plans
        files = package.app_files()
        if package.MEASURED in files:
            self.assertEqual({p.relative_to(ROOT).as_posix() for p in plans.measured()} - set(files), set())


class WhatTravelsOfPython(Folder):
    def test_only_what_runs(self):
        for name in ('python.exe', 'pythonw.exe', 'python3.dll', 'python312.dll', 'vcruntime140.dll', 'LICENSE.txt', 'NEWS.txt', 'Scripts/pip.exe', 'DLLs/_ssl.pyd', 'DLLs/_testcapi.pyd',
                     'DLLs/_ctypes_test.pyd', 'DLLs/_tkinter.pyd', 'DLLs/tcl86t.dll', 'DLLs/tk86t.dll', 'DLLs/py.ico', 'DLLs/python_lib.cat', 'Lib/os.py', 'Lib/json/tool.py', 'Lib/test/x.py',
                     'Lib/idlelib/x.py', 'Lib/ensurepip/x.whl', 'Lib/site-packages/x/__init__.py', 'Lib/__pycache__/os.cpython-312.pyc', 'Lib/json/__pycache__/x.pyc', 'Lib/turtle.py'):
            self.write({name: ''})
        self.assertEqual(package.python_files(self.tmp), ['DLLs/_ssl.pyd', 'DLLs/python_lib.cat', 'LICENSE.txt', 'Lib/json/tool.py', 'Lib/os.py', 'python.exe', 'python3.dll', 'python312.dll', 'vcruntime140.dll'])

    @unittest.skipUnless(os.name == 'nt', 'the signatures are of Windows')
    def test_a_program_without_signature_stops_it(self):
        self.write({'python.exe': b'MZ not a program'})
        with self.assertRaisesRegex(package.Stop, 'without a valid signature.*python.exe'):
            package.signatures(self.tmp)


class WhatCannotLeave(Folder):
    def test_names_paths_and_leftovers(self):
        home = str(Path.home())
        self.write({'clean.txt': 'nothing', 'app/a.py': 'x = 1', 'python/Lib/doc.py': '# for example C:\\' 'Users\\somebody'})
        self.assertEqual(package.leaks(self.tmp), [])
        self.write({'MCL.exe': b'MZ\0' + home.encode('utf-16-le') + b'\0', 'app/b.py': f'# {home}'.replace('\\', '/'), 'app/c.py': 'p = "D:\\\\' 'Users\\\\zutana\\\\x"', 'app/__pycache__/a.pyc': '', 'mcl.pdb': ''})
        found = package.leaks(self.tmp)
        self.assertEqual({f for f, _ in found}, {'MCL.exe', 'app/b.py', 'app/c.py', 'app/__pycache__/a.pyc', 'mcl.pdb'})
        self.assertNotIn(Path.home().name, str(found))

    def test_a_folder_that_exists_is_not_touched(self):
        with self.assertRaisesRegex(package.Stop, 'exists'):
            package.make(self.tmp, self.tmp / 'work', None)
        self.assertEqual(os.listdir(self.tmp), [])


    def test_with_something_missing_the_public_folder_is_not_even_compiled(self):
        self.write({'third.txt': '# nothing yet\n'})
        with mock.patch.object(notices, 'THIRD', self.tmp / 'third.txt'), mock.patch.object(package, 'compile_host', side_effect=AssertionError('it compiled')):
            with self.assertRaisesRegex(package.Stop, '(?s)cannot be given.*webview2-com.*HACL'):
                package.make(self.tmp / 'new', self.tmp / 'work', None, True)
        self.assertFalse((self.tmp / 'new').exists())


class TheNotices(Folder):
    third = {'webview2-sdk': 'LOADER', 'sqlite': 'BLESSING', 'xz': 'LZMA', 'unicode': 'UNICODE', 'krml': 'KREMLIN'}

    def crate(self, name, files, licence='MIT', change=None):
        """A package as cargo leaves it, and its entry of Cargo.lock."""
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w:gz') as tar:
            for file, text in files.items():
                info = tarfile.TarInfo(f'{name}-1.0.0/{file}')
                info.size = len(text.encode())
                tar.addfile(info, io.BytesIO(text.encode()))
        self.write({f'src/index/{name}-1.0.0/{f}': t for f, t in {**files, **(change or {})}.items()} | {f'cache/index/{name}-1.0.0.crate': data.getvalue()})
        kind = 'proc-macro' if name.endswith('macros') else 'lib'
        return ({'id': name, 'name': name, 'version': '1.0.0', 'license': licence, 'manifest_path': str(self.tmp / 'src' / 'index' / f'{name}-1.0.0' / 'Cargo.toml'), 'targets': [{'kind': [kind]}]},
                f'[[package]]\nname = "{name}"\nversion = "1.0.0"\nchecksum = "{hashlib.sha256(data.getvalue()).hexdigest()}"\n')

    def graph(self, *made):
        packages = [{'id': 'root', 'name': 'mcl-desktop', 'version': '0.0.0', 'license': None, 'manifest_path': '', 'targets': [{'kind': ['bin']}]}, *(p for p, _ in made)]
        deps = [{'pkg': p['id'], 'dep_kinds': [{'kind': 'build' if p['id'].endswith('build') else None}]} for p, _ in made]
        nodes = [{'id': 'root', 'deps': deps}, *({'id': p['id'], 'deps': []} for p, _ in made)]
        return {'packages': packages, 'resolve': {'root': 'root', 'nodes': nodes}}, ''.join(t for _, t in made)

    def text(self, packages, **more):
        return notices.write(packages, **{'licence': 'APACHE', 'identity': 'titular = {{TITULAR}}\nsitio = {{SITIO}}\n', 'three': 'THREE', 'python': '3.12.7', 'rust': ('1.0', True), 'third': self.third, **more})

    def test_each_package_with_its_text_and_what_is_missing(self):
        mozilla = 'Mozilla Public License Version 2.0\n'
        found = notices.crates(*self.graph(self.crate('one', {'LICENSE-MIT': 'Copyright One\nMIT text'}), self.crate('two', {'license-mit': 'Copyright One\r\nMIT  text\n'}),
                                           self.crate('alone', {'README.md': 'x'}), self.crate('css', {'LICENSE': mozilla}, 'MPL-2.0'), self.crate('css2', {'lib.rs': ''}, 'MPL-2.0'),
                                           self.crate('some-macros', {'LICENSE': 'Macros'}), self.crate('only-build', {'LICENSE': 'Build'})))
        self.assertEqual({p['name']: p['travels'] for p in found}, {'one': True, 'two': True, 'alone': True, 'css': True, 'css2': True, 'some-macros': False, 'only-build': False})
        text = self.text(found)
        self.assertEqual(text.count('Copyright One'), 1)
        self.assertRegex(text, r'--- Texto \d+ \(one 1\.0\.0, two 1\.0\.0\)')
        self.assertRegex(text, r'alone 1\.0\.0: MIT, FALTA EL TEXTO')
        self.assertRegex(text, r'css2 1\.0\.0: MPL-2\.0, texto \d+')
        for name in ('css', 'css2'):
            self.assertIn(f'https://static.crates.io/crates/{name}/{name}-1.0.0.crate\n    SHA-256 ', text)
        self.assertEqual(re.findall(r'^  - (.+)$', text, re.M), ['decidir quién tiene los derechos', 'decidir el sitio del proyecto', 'conseguir el texto de licencia de alone',
                                                                'conseguir el texto de licencia de HACL*, que va dentro de python312.dll', *notices.UNDECIDED])

    def test_nothing_is_missing_only_with_every_text_and_the_holder(self):
        found = notices.crates(*self.graph(self.crate('one', {'LICENSE': 'x'}), self.crate('css', {'LICENSE': 'Mozilla Public License Version 2.0\n'}, 'MPL-2.0'),
                                           self.crate('css2', {'lib.rs': ''}, 'MPL-2.0'), self.crate('webview2-com', {'README.md': 'x'}), self.crate('only-build', {'LICENSE': 'Build'})))
        known, whole = 'titular = Alguien\nsitio = https://ejemplo.invalid\n', {**self.third, 'hacl': 'EVEREST', 'webview2-rs': 'BRIDGE'}
        self.assertEqual(notices.missing(found, known, whole), list(notices.UNDECIDED))
        with mock.patch.object(notices, 'UNDECIDED', ('confirmar algo',)):           # only the founder settles it
            self.assertEqual(notices.missing(found, known, whole), ['confirmar algo'])
            self.assertIn('NO PARA REPARTIR', self.text(found, identity=known, third=whole))
        settled = mock.patch.object(notices, 'UNDECIDED', ())
        settled.start()
        self.addCleanup(settled.stop)
        self.assertEqual(notices.missing(found, known, whole), [])
        text = self.text(found, identity=known, third=whole)
        for gone in ('PARA REPARTIR', 'FALTA'):
            self.assertNotIn(gone, text)
        for there in whole.values():
            self.assertEqual(text.count(there), 1, there)
        self.assertRegex(text, r'webview2-com 1\.0\.0: MIT, texto \d+')
        for key in whole:
            with self.subTest(without=key):
                less = {k: v for k, v in whole.items() if k != key}
                self.assertEqual(len(notices.missing(found, known, less)), 1)
                self.assertIn('NO PARA REPARTIR', self.text(found, identity=known, third=less))
        self.assertEqual(notices.missing(found, known, whole, notice=False), ['escribir el archivo NOTICE'])
        self.assertEqual(len(notices.missing(found, 'titular = {{TITULAR}}\n', whole)), 1)

    def test_the_texts_that_were_copied_are_as_they_were(self):
        text = notices.THIRD.read_text(encoding='utf-8')
        texts = notices.third_party(text)
        self.assertEqual(set(texts), {'webview2-sdk', 'sqlite', 'xz', 'unicode', 'hacl', 'krml', 'webview2-rs'})
        for key, words in (('webview2-sdk', 'MICROSOFT EDGE WEBVIEW2 SDK'), ('sqlite', 'SQLite is in the Public Domain'), ('xz', 'liblzma is in the public domain'), ('unicode', 'Unicode, Inc.'),
                           ('webview2-rs', 'MIT License\n\nCopyright (c) 2021 '), ('hacl', 'HACL* Contributors'), ('krml', 'Licensed under the Apache 2.0 License')):
            self.assertIn(words, texts[key])
        with self.assertRaisesRegex(notices.Missing, 'sqlite'):
            notices.third_party(text.replace('dedicated to the public domain', 'given to the public domain', 1))

    def test_what_is_said_of_the_files_of_python_is_looked_for(self):
        licence, page = '\n'.join(notices.IN_LICENCE), 'Python 3.12.7 documentation' + ''.join(f'<h3>{w}<a>' for w in notices.IN_PAGE)
        notices.python_says(licence, page, '3.12.7')
        for a, b, version, why in ((licence, page, '3.12.8', '3.12.8'), (licence, page.replace('<h3>OpenSSL<', '<p>OpenSSL<'), '3.12.7', 'OpenSSL'), (licence.replace('bzip2', ''), page, '3.12.7', 'bzip2')):
            with self.subTest(why=why), self.assertRaisesRegex(notices.Missing, re.escape(why)):
                notices.python_says(a, b, version)
        real = Path(sys.base_prefix, 'Doc', 'html', 'license.html')
        if real.is_file():
            notices.python_says(Path(sys.base_prefix, 'LICENSE.txt').read_text(encoding='utf-8'), real.read_text(encoding='utf-8'), '.'.join(map(str, sys.version_info[:3])))

    def test_a_package_that_was_changed_stops_it(self):
        for change in ({'lib.rs': 'other'}, None):
            made = self.crate('one', {'lib.rs': 'mine', 'LICENSE': 'MIT'}, change=change)
            if change is None:                                  # the file is the one of the package, and the package is not the one of Cargo.lock
                made = (made[0], re.sub('checksum = ".', 'checksum = "x', made[1]))
            with self.subTest(change=change), self.assertRaises(notices.Missing):
                notices.crates(*self.graph(made))

    def test_no_licence_is_written_from_memory(self):
        with self.assertRaisesRegex(notices.Missing, 'MPL'):
            self.text(notices.crates(*self.graph(self.crate('css', {'lib.rs': ''}, 'MPL-2.0'))))

    def test_the_real_gaps_of_the_holder_are_read(self):
        text = (ROOT / 'tools' / 'release' / 'identity.txt').read_text(encoding='utf-8')
        keys = re.findall(r'^(\w+) = ', text, re.M)
        self.assertEqual(set(keys), set(notices.HOLDER))
        self.assertEqual(len(notices._open_points(text)), len(re.findall(r'^\w+ = \{\{', text, re.M)))


class OneVersion(unittest.TestCase):
    def test_the_program_says_one_version_everywhere(self):
        """What a person or a client can see. The versions of the contracts and of the formats are others, and change when they do."""
        import mcl_core, mcl_services
        from mcl_mcp import protocol
        read = lambda *parts: ROOT.joinpath(*parts).read_text(encoding='utf-8')
        host = ('mcl_desktop', 'host')
        said = {'mcl_core': mcl_core.__version__, 'mcl_services': mcl_services.__version__, 'mcl_mcp': protocol.SERVER_INFO['version'],
                'Cargo.toml': tomllib.loads(read(*host, 'Cargo.toml'))['package']['version'], 'Tauri.toml': tomllib.loads(read(*host, 'Tauri.toml'))['version'],
                'Cargo.lock': next(p['version'] for p in tomllib.loads(read(*host, 'Cargo.lock'))['package'] if p['name'] == 'mcl-desktop')}
        listed = ROOT / 'tools' / 'release' / 'package_list.txt'                      # an exported copy does not have it
        if listed.is_file():
            said['package_list.txt'] = re.search(r'^version (\S+)$', listed.read_text(encoding='utf-8'), re.M).group(1)
        self.assertEqual(len(set(said.values())), 1, said)
        self.assertRegex(said['mcl_core'], r'^\d+\.\d+\.\d+(-(alpha|beta|rc)\.\d+)?$')


class TheReadme(unittest.TestCase):
    def test_it_says_where_things_are_as_the_program_does(self):
        config = tomllib.loads((ROOT / 'mcl_desktop' / 'host' / 'Tauri.toml').read_text(encoding='utf-8'))
        for words in (package.README, package.README_EN):
            self.assertEqual(words.count('%LOCALAPPDATA%\\' + config['identifier'] + '\n') + words.count('%LOCALAPPDATA%\\' + config['identifier'] + ' '), 2)
            self.assertIn('%TEMP%\\mcl-desktop-', words)
            self.assertEqual(set(re.findall(r'\{(\w+)\}', words)), {'version', 'private', 'origin'})
        self.assertIn("'mcl-desktop-'", (ROOT / 'mcl_desktop' / 'bridge' / 'run.py').read_text(encoding='utf-8'))
        rust = (ROOT / 'mcl_desktop' / 'host' / 'src' / 'main.rs').read_text(encoding='utf-8')
        self.assertIn('here.join("python").join("python.exe")', rust)
        self.assertIn('here.join("app").join("mcl_desktop").join("bridge").join("run.py")', rust)

    def test_without_a_folder_it_makes_nothing(self):
        p = subprocess.run([sys.executable, '-B', str(ROOT / 'mcl_desktop' / 'dev' / 'package.py')], capture_output=True, text=True, timeout=60)
        self.assertEqual((p.returncode, p.stdout), (2, ''))


if __name__ == '__main__':
    unittest.main()
