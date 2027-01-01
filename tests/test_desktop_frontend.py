"""mcl_desktop/web and mcl_desktop/host, read as text: nothing here draws, compiles or opens a window (FINAL 12, H3 candidate).

What a person sees is checked by mcl_desktop/dev/review.mjs, by hand, and the types by mcl_desktop/dev/types.mjs. About the host in Rust
these tests compare its words with the ones of the bridge, and that is not a proof that it works.
"""
import re, sys, tomllib, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_desktop.bridge import wire  # noqa: E402
from mcl_library import manifests, skills_import as si  # noqa: E402

HOME = ROOT / 'mcl_desktop'
SOURCES = {p.relative_to(HOME / 'web').as_posix(): p.read_text(encoding='utf-8') for p in sorted((HOME / 'web' / 'src').rglob('*.ts'))}
RUST = (HOME / 'host' / 'src' / 'main.rs').read_text(encoding='utf-8')
CONFIG = tomllib.loads((HOME / 'host' / 'Tauri.toml').read_text(encoding='utf-8'))
CAPABILITY = tomllib.loads((HOME / 'host' / 'capabilities' / 'main.toml').read_text(encoding='utf-8'))
STYLES = {p.name: p.read_text(encoding='utf-8') for p in sorted((HOME / 'web' / 'css').glob('*.css'))}
STYLE = STYLES['tokens.css']
PAGE = (HOME / 'web' / 'index.html').read_text(encoding='utf-8')
# Ways to run text, to put markup in the page or to talk to somebody else than the host.
NEVER = (r'innerHTML', r'outerHTML', r'insertAdjacentHTML', r'document\.write', r'\beval\b', r'new Function', r'DOMParser', r'srcdoc', r'createContextualFragment', r'\bfetch\s*\(',
         r'XMLHttpRequest', r'WebSocket', r'EventSource', r'sendBeacon', r'RTCPeer', r'localStorage', r'sessionStorage', r'indexedDB', r'document\.cookie', r'window\.open',
         r'\blocation\s*[.=]', r'https?://', r'\bimport\s*\(', r'importScripts', r'serviceWorker', r'clipboard', r'\bhref\b')


ORDER = ('tokens', 'base', 'shell', 'components', 'charts', 'home', 'campus', 'explore', 'card', 'collection', 'projects', 'evidence', 'community', 'settings', 'help')


def tokens(css, start):
    at = css.index(start)
    return dict(re.findall(r'--([\w-]+): (#[0-9a-f]{6})\b', css[at:css.index('}', at)]))


def contrast(a, b):
    def light(c):
        parts = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


class TheInterface(unittest.TestCase):
    def test_it_only_writes_text_and_only_talks_to_the_host(self):
        self.assertGreater(len(SOURCES), 10)
        for name, text in SOURCES.items():
            code = re.sub(r'^\s*//.*$', '', text, flags=re.M).replace("createElementNS('http://www.w3.org/2000/svg', tag)", '')     # a name, not an address
            for bad in NEVER:
                with self.subTest(file=name, pattern=bad):
                    self.assertIsNone(re.search(bad, code))
        self.assertEqual([n for n, t in SOURCES.items() if '__TAURI__' in t], ['src/bridge.ts'])

    def test_it_asks_exactly_what_the_bridge_answers(self):
        """A question that the bridge answers and nobody asks is authority that is not used: it is not there."""
        asked = {}
        for name, text in SOURCES.items():
            if re.search(r"import \{[^}]*\bask\b[^}]*\} from '[./]+/bridge\.js'", text):
                for op, args in re.findall(r"\bask(?:<(?:[^<>]|<[^<>]*>)*>)?\('([\w.]+)'(?:, \{([^}]*)\})?", text):
                    asked.setdefault(op, set()).update(re.findall(r'(?:^|,)\s*(\w+)', args))
                self.assertEqual(len(re.findall(r'\bask\s*[<(]', text)), len(re.findall(r"\bask(?:<(?:[^<>]|<[^<>]*>)*>)?\('", text)), name + ': the question has to be written where it is asked')
        self.assertEqual(set(asked) | {'desk.status'}, set(wire.ARGS))
        for op, args in asked.items():
            self.assertLessEqual(args, set(wire.ARGS[op]), op)

    def test_the_room_gets_no_word_of_the_library(self):
        room = {n: t for n, t in SOURCES.items() if n.startswith('src/room/')}
        for name in sorted(set(room) - {'src/room/client.ts'}):
            with self.subTest(file=name):
                self.assertNotRegex(re.sub(r'//.*', '', room[name]), r'untrusted|\.id\b|bridge|__TAURI__|document\.|window\.')
        self.assertIn('books.map(b => ({ slot: b.slot, ...lookOf(b.id) }))', room['src/room/client.ts'])

    def test_every_uncertainty_of_the_core_has_words(self):
        core = (ROOT / 'mcl_core' / 'semantics.py').read_text(encoding='utf-8')
        body = core[core.index('def uncertainty('):]
        codes = set(re.findall(r"'([A-Z]+(?:_[A-Z]+)+)'", body[:body.index('return flags')])) - {'REF_DECLARED_NOT_PINNED', 'IMMUTABLE_COMMIT_DECLARED', 'DECLARED_TRUE'}
        states = set(re.findall(r": '([A-Z_]+)'", re.search(r'_LICENSE_STATES = \{.*?\}', core, re.S).group()))
        codes |= {'LICENSE_' + s for s in states} | set(re.findall(r"\['uncertainty'\]\.append\('([A-Z_]+)'\)", (ROOT / 'mcl_core' / 'engine.py').read_text(encoding='utf-8')))
        self.assertGreater(len(codes), 9)
        words = SOURCES['src/words.ts']
        have = set(re.findall(r'^  ([A-Z_]+):', words[words.index('UNCERTAIN'):words.index('CHANGED')], re.M))
        self.assertEqual(have, codes)

    def test_the_kinds_and_what_a_manifest_declares_have_words(self):
        words, card = SOURCES['src/words.ts'], SOURCES['src/views/card.ts']

        def keys(name, text=words):
            body = text[re.search(r'const %s\b' % name, text).start():]
            return re.findall(r"(?:^  |[{,] )'?([\w:-]+)'?: ", body[body.index('= {') + 2:re.search(r'\}\n', body).start()], re.M)
        self.assertEqual((tuple(keys('KINDS')), tuple(keys('MEANS'))), (si.KINDS, si.KINDS))
        self.assertEqual(set(keys('WOULD')), set(si.MANIFEST_SIGNALS))
        self.assertLessEqual(set(manifests.DECLARES), set(keys('DECLARES')))
        self.assertEqual(set(keys('FACT', card)), set(manifests.FACTS))
        for method in (si.SKILL_METHOD, si.MANIFEST_METHOD):
            self.assertIn(method, keys('HASHES'))

    def test_a_day_without_its_hour_is_never_put_on_the_clock_of_this_computer(self):
        """`2026-12-31` and an hour that nobody wrote is another day in some places. words.ts/onlyDay is the only one that does it, in UTC."""
        for name, text in SOURCES.items():
            with self.subTest(file=name):
                self.assertEqual(len(re.findall(r"""\+ *['"`]T\d\d""", text)), 1 if name == 'src/words.ts' else 0)
        self.assertRegex(SOURCES['src/words.ts'], r"onlyDay = .*'T00:00:00Z'.*timeZone: 'UTC'")

    def test_the_page_loads_only_its_own_files(self):
        self.assertEqual(re.findall(r'(?:src|href)="([^"]+)"', PAGE), ['icon.ico', *['css/%s.css' % n for n in ORDER], 'src/main.js', '#main'])
        self.assertEqual(sorted(n + '.css' for n in ORDER), sorted(STYLES))
        self.assertNotRegex(PAGE, r'(?i)\son\w+=|style=|<style|<script(?![^>]*\ssrc=)')
        for name, text in STYLES.items():
            self.assertNotRegex(text, r'url\(|@import|@font-face', name)

    def test_text_and_borders_can_be_read_in_both_themes(self):
        dark = tokens(STYLE, ':root {')
        for name, t in (('dark', dark), ('light', {**dark, **tokens(STYLE, '[data-theme="light"] {')})):
            for ink, ground, least in [(i, g, 4.5) for i in ('ink', 'soft', 'blue', 'amber', 'red') for g in ('bg', 'glass')] + [('ink', 'raised', 4.5), ('soft', 'raised', 4.5), ('on-main', 'blue', 4.5),
                                       ('on-main', 'sage', 4.5), ('edge', 'bg', 3), ('edge', 'glass', 3)] + [(f'slot-{s}', g, 3) for s in ('0', '1', '2', 'other') for g in ('bg', 'glass')] \
                    + [(i, g, 4.5) for i in ('title', 'sage', 'plum') for g in ('bg', 'glass')] + [(i, 'tint-' + g, 4.5) for i in ('ink', 'soft') for g in ('warn', 'bad', 'good')] \
                    + [('blue', 'raised', 4.5), ('on-main', 'red', 4.5), ('amber', 'tint-warn', 4.5), ('red', 'tint-bad', 4.5), ('sage', 'tint-good', 4.5), ('blue', 'tint-warn', 4.5), ('edge', 'raised', 3)]:
                with self.subTest(theme=name, ink=ink, ground=ground):
                    self.assertGreaterEqual(round(contrast(t[ink], t[ground]), 2), least)


class TheHost(unittest.TestCase):
    def test_there_is_one_command_and_its_list_is_the_contract(self):
        build = (HOME / 'host' / 'build.rs').read_text(encoding='utf-8')
        self.assertIn('generate_handler![ask]', RUST)
        self.assertEqual(RUST.count('#[tauri::command'), 1)
        self.assertIn('commands(&["ask"])', build)
        self.assertEqual(CAPABILITY['permissions'], ['allow-ask'])
        self.assertIn('Path::new("../bridge/contract")', build)
        self.assertIn('if !QUESTIONS.contains(&op)', RUST)
        self.assertIn(f'const PROTOCOL: &str = "{wire.PROTOCOL}";', RUST)
        self.assertIn(f'const REQUEST_MAX: usize = {wire.REQUEST_MAX // 1024} * 1024;', RUST)
        self.assertIn(f'const ANSWER_MAX: u64 = {wire.RESPONSE_MAX // 1024} * 1024 + 1;', RUST)

    def test_it_gives_no_other_authority(self):
        self.assertEqual(set(CAPABILITY), {'identifier', 'description', 'local', 'windows', 'permissions'})
        self.assertEqual(CONFIG['app']['security']['capabilities'], ['main'])
        self.assertEqual((CONFIG['app']['windows'], CONFIG['bundle']['active']), ([], False))
        self.assertEqual(RUST.count('Command::new'), 1)
        for line in ('.devtools(false)', '.incognito(true)', 'NewWindowResponse::Deny', '.on_download(|_, _| false)', 'PermissionResponse::Deny', 'MAP * ~NOTFOUND',
                     '--disable-blink-features=FileSystemAccessLocal,FileSystemAccess', '.starts_with("WEBVIEW2_")', '.env_clear()'):
            self.assertIn(line, RUST)
        self.assertEqual(sorted(set(re.findall(r'std::fs::(\w+)', RUST))), ['create_dir_all', 'read_dir', 'remove_dir_all', 'rename'])     # the folder of the engine, never a file
        for bad in ('tauri_plugin', 'shell', 'std::net', 'unsafe', 'rusqlite', 'eval('):
            self.assertNotIn(bad, RUST, bad)
        cargo = tomllib.loads((HOME / 'host' / 'Cargo.toml').read_text(encoding='utf-8'))
        self.assertEqual((set(cargo['dependencies']), set(cargo['build-dependencies'])), ({'tauri', 'serde_json'}, {'tauri-build'}))
        self.assertEqual(sorted(cargo['dependencies']['tauri']['features']), ['config-toml', 'custom-protocol', 'wry'])

    def test_the_policy_of_the_page_has_no_hole(self):
        rules = dict(r.strip().split(' ', 1) for r in CONFIG['app']['security']['csp'].split(';'))
        self.assertEqual(rules.pop('connect-src'), 'ipc: http://ipc.localhost')
        self.assertEqual(rules['default-src'], "'none'")
        self.assertLessEqual(set(rules.values()), {"'self'", "'none'"})


class TheBorders(unittest.TestCase):
    def test_the_product_does_not_depend_on_the_window(self):
        for folder in [p for p in ROOT.iterdir() if p.is_dir() and (p.name.startswith('mcl_') or p.name in ('code', 'tools', 'prototypes')) and p.name != 'mcl_desktop']:
            for p in folder.rglob('*.py'):
                self.assertNotIn('mcl_desktop', p.read_text(encoding='utf-8'), p.name)

    def test_the_window_does_not_use_the_prototypes(self):
        for p in HOME.rglob('*.py'):
            self.assertNotRegex(p.read_text(encoding='utf-8'), r'(?m)^\s*(from|import)\s+prototypes', p.name)


if __name__ == '__main__':
    unittest.main()
