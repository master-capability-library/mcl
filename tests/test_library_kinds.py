"""mcl_library/manifests.py: MCP servers, plugins, hooks, language servers and commands, read as data and never run (H3 candidate).

Every manifest is invented and is written in a temporary folder. GOOD has one of each format with every field that its documentation names and
that MCL looks at: the sweep changes each one of them for something of another type.
"""
import contextlib, copy, gzip, hashlib, json, os, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import mcl_records as records  # noqa: E402
from mcl_community import flow  # noqa: E402
from mcl_core import Engine  # noqa: E402
from mcl_library import diff, exchange, library, manifests, skills_import as si  # noqa: E402
from mcl_services import CatalogService, LibraryService, ProjectService  # noqa: E402
from mcl_services.errors import ServiceError  # noqa: E402
from mcl_services.manager import ManagerService  # noqa: E402
from mcl_trust import review, sheet  # noqa: E402

REGISTRY = 'https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json'
GOOD = {
    'servidor/server.json': {
        '$schema': REGISTRY, 'name': 'invalid.ejemplo/agenda', 'title': 'Agenda', 'description': 'Consulta una agenda.', 'version': '1.0.0', 'websiteUrl': 'https://ejemplo.invalid',
        'repository': {'url': 'https://ejemplo.invalid/codigo', 'source': 'inventado'},
        'packages': [{'registryType': 'npm', 'identifier': '@ejemplo/agenda', 'version': '1.0.0', 'runtimeHint': 'npx', 'transport': {'type': 'sse', 'url': 'http://127.0.0.1:8080/sse', 'headers': [{'name': 'X-Zona'}]},
                      'environmentVariables': [{'name': 'AGENDA_KEY', 'isSecret': True, 'value': '{clave}', 'variables': {'clave': {'isSecret': True}}}],
                      'runtimeArguments': [{'type': 'named', 'name': '--clave', 'isSecret': True}], 'packageArguments': [{'type': 'positional', 'valueHint': 'carpeta', 'variables': {'lugar': {'default': 'aqui'}}}]}],
        'remotes': [{'type': 'streamable-http', 'url': 'https://ejemplo.invalid/{zona}/mcp', 'headers': [{'name': 'Authorization', 'value': 'Bearer {clave}'}], 'variables': {'zona': {'default': 'norte'}}}]},
    'paquete/manifest.json': {
        'manifest_version': '0.3', 'name': 'recibos', 'version': '1.0.0', 'description': 'Lee recibos.', 'author': {'name': 'Taller'}, 'repository': {'type': 'git', 'url': 'https://ejemplo.invalid/r'},
        'homepage': 'https://ejemplo.invalid', 'license': 'MIT',
        'server': {'type': 'node', 'entry_point': 'i.js', 'mcp_config': {'command': 'node', 'args': ['i.js'], 'env': {'TOKEN': '${user_config.clave}'}, 'platform_overrides': {'win32': {'command': 'node.exe', 'args': ['w.js'], 'env': {'A': 'b'}}}}},
        'tools': [{'name': 'leer', 'description': 'Lee.'}], 'prompts': [{'name': 'p', 'text': 'Lee ${arguments.cual}', 'arguments': ['cual']}],
        'compatibility': {'claude_desktop': '>=1.0.0', 'platforms': ['win32', 'darwin'], 'runtimes': {'node': '>=18'}}, 'user_config': {'clave': {'type': 'string', 'sensitive': True, 'default': ''}}},
    'proyecto/.mcp.json': {'mcpServers': {
        'local': {'type': 'stdio', 'command': 'npx', 'args': ['-y', '@ejemplo/x'], 'env': {'MODO': 'claro'}},
        'lejos': {'type': 'http', 'url': 'https://ejemplo.invalid/mcp', 'headers': {'Authorization': 'Bearer ${TOKEN}'}, 'headersHelper': './cabeceras.sh', 'oauth': {'clientId': 'c', 'callbackPort': 8080, 'authServerMetadataUrl': 'https://ejemplo.invalid/a'}}}},
    'conjunto/.claude-plugin/plugin.json': {
        'name': 'cierre', 'version': '2.0.0', 'description': 'Cierra la semana.', 'author': {'name': 'Mesa'}, 'homepage': 'https://ejemplo.invalid', 'repository': 'https://ejemplo.invalid/c', 'license': 'MIT',
        'engines': {'claude-code': '>=2.1.0'}, 'dependencies': [{'name': 'otro', 'version': '1.0.0'}], 'network': {'hosts': ['ejemplo.invalid']}, 'userConfig': {'clave': {'type': 'string', 'sensitive': True}},
        'channels': [{'server': 'a', 'userConfig': {'zona': {'type': 'string'}}}], 'commands': ['./mas'], 'agents': './agentes', 'skills': './habilidades', 'experimental': {'monitors': './vigias.json'},
        'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'node a.js'}]}]}, 'mcpServers': {'a': {'command': 'node'}}, 'lspServers': {'a': {'command': 'x', 'extensionToLanguage': {'.a': 'a'}}}},
    'avisos/hooks/hooks.json': {'description': 'Avisa.', 'hooks': {'PreToolUse': [{'matcher': 'Bash', 'hooks': [
        {'type': 'command', 'command': 'python a.py', 'args': ['x']}, {'type': 'http', 'url': 'https://ejemplo.invalid/h', 'headers': {'X-Token': '$TOKEN'}, 'allowedEnvVars': ['TOKEN']},
        {'type': 'mcp_tool', 'server': 's', 'tool': 't', 'input': {'a': 'b'}}, {'type': 'prompt', 'prompt': 'Mira $ARGUMENTS'}]}]}},
    'lenguaje/.lsp.json': {'receta': {'command': 'servidor', 'args': ['--stdio'], 'env': {'MODO': 'a'}, 'extensionToLanguage': {'.receta': 'receta'}}}}
SKILL = '---\nname: buena\ndescription: Una skill buena.\nversion: 1.0.0\nlicense: MIT\n---\n# buena\n'


@contextlib.contextmanager
def sqlite(path):
    import sqlite3
    with contextlib.closing(sqlite3.connect(path)) as c:
        yield c


def put(root, path, what):
    at = Path(root) / path
    at.parent.mkdir(parents=True, exist_ok=True)
    at.write_bytes(what if isinstance(what, bytes) else (what if isinstance(what, str) else json.dumps(what, ensure_ascii=False)).encode())
    return at


def spots(value, at=()):
    """Where each value of a document is, the document itself included."""
    yield at
    for k in value if isinstance(value, dict) else range(len(value)) if isinstance(value, list) else ():
        yield from spots(value[k], (*at, k))


def changed(doc, at, what):
    if not at:
        return what
    doc = copy.deepcopy(doc)
    inner = doc
    for k in at[:-1]:
        inner = inner[k]
    inner[at[-1]] = what
    return doc


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'carpeta'
        self.root.mkdir()


class AnyShape(Case):
    """A manifest of somebody else can have anything in any place. It may be refused, and never stop the rest."""
    OTHERS = (None, 7, True, '', [], {}, [None], {'a': [1]})

    def test_each_field_of_each_format_with_something_of_another_type(self):
        put(self.root, 'buena/SKILL.md', SKILL)
        tried = 0
        for path, doc in GOOD.items():
            for at in spots(doc):
                for k, what in enumerate(self.OTHERS):          # one folder for each thing: a single walk reads them all
                    put(self.root, f'{k}/{path}', changed(doc, at, what))
                tried += len(self.OTHERS)
                with self.subTest(path=path, at=at), mock.patch.object(manifests, 'look', manifests._look):      # without the net of below: this is what holds
                    got = si.scan(self.root)
                    self.assertIn('buena', [a['name'] for a in got['accepted']])
                    self.assertEqual(len(got['accepted']) + len(got['rejected']) + len(got['skipped']), 1 + len(self.OTHERS))
            for k in range(len(self.OTHERS)):
                (self.root / str(k) / path).unlink()
        self.assertGreater(tried, 1500)
        print(f'[{tried} shapes]', end=' ', file=sys.stderr)

    def test_an_error_that_nobody_expected_leaves_out_one_file_and_says_nothing_of_it(self):
        put(self.root, 'buena/SKILL.md', SKILL)
        put(self.root, 'servidor/server.json', GOOD['servidor/server.json'])
        put(self.root, 'lenguaje/.lsp.json', GOOD['lenguaje/.lsp.json'])
        with mock.patch.object(manifests, '_registry', side_effect=ZeroDivisionError('secreto-de-la-excepcion')):
            got = si.scan(self.root, 'c')
            with self.assertRaises(manifests.Left) as e:
                manifests.look(self.root, 'c', ('servidor',), 'server.json')
        self.assertEqual((e.exception.reason, e.exception.skipped, e.exception.__cause__), ('UNREADABLE_MANIFEST', True, None))
        self.assertEqual((got['skipped'], got['rejected']), ([{'locator': 'c/servidor/server.json', 'reason': 'UNREADABLE_MANIFEST'}], []))      # many programs have a server.json
        self.assertEqual([a['name'] for a in got['accepted']], ['buena', 'receta'])
        self.assertNotIn('secreto', json.dumps(got))
        for stops in (KeyboardInterrupt, MemoryError):          # these are not of the file
            with self.subTest(stops=stops), mock.patch.object(manifests, '_registry', side_effect=stops), self.assertRaises(stops):
                si.scan(self.root, 'c')


class Keys(Case):
    """No value of a key, a header or a variable is in what MCL keeps or tells. The word is an ordinary one on purpose: it is its place that hides it."""
    WORD = 'albaricoque'
    ARGS = (   # each one is the arguments of a server, with the value in it
        '--api-key {}', '--api-key={}', '--token {}', '--password {}', '--pat {}', '--auth {}', '--auth usuario:{}', '--bearer {}', '--loquesea {}', '--loquesea={}', '-k {}', '-p {}', '-p{}9', '-u usuario:{}', '-u {}',
        '-e CLAVE={}', '-e COSA={}', '--env COSA={}', 'COSA={}', '{}', 'x.js {}', '--header|X-Zona: {}', '--header|Authorization: Bearer {}', '-H|Cookie: sid={}', '--header=X-Zona:{}', 'Server=x;Uid=sa;Pwd={};', 'CLAVE: {}',
        '{{"clave": "{}"}}', '--config|{{"mcp": {{"zona": "{}"}}}}', 'postgres://yo:{}' '@ejemplo.invalid/db', 'redis://:{}' '@ejemplo.invalid:6379', 'https://{}' '@ejemplo.invalid/x', 'postgres://yo:a/{}' '@ejemplo.invalid/db',
        'https://ejemplo.invalid/?token={}', 'https://ejemplo.invalid/?k={}', 'https://ejemplo.invalid/{}/mcp', 'https://ejemplo.invalid/mcp#{}', '${{CLAVE:-{}}}', '--zona|${{ZONA:-{}}}', '-c|export CLAVE={}; servidor')
    LINES = (
        'curl -H "Authorization: Bearer {}" https://ejemplo.invalid', "curl -H 'X-Zona: {}' https://ejemplo.invalid", 'curl -u yo:{} https://ejemplo.invalid', 'curl https://ejemplo.invalid/{}/x', 'curl https://yo:{}' '@ejemplo.invalid', 'CLAVE={} node a.js',
        'export CLAVE={}; node a.js', 'export CLAVE="{}" && node a.js', 'set CLAVE={}& node a.js', 'echo {} | node a.js', 'mysql -p{}1 -u yo', 'docker login -p {} ejemplo.invalid', 'bash -c "node a.js --clave {}"', "node a.js <<< '{}'", 'node a.js --json \'{{"clave":"{}"}}\'',
        'node a.js << FIN\n{}\nFIN', 'node a.js \\\n  --clave {}', 'node a.js "--clave" "{}"', 'node $(echo {})', 'node `echo {}`',
        'cmdkey /generic:ejemplo.invalid /user:ana /pass:{}', 'xfreerdp /u:ana /p:{} /v:ejemplo.invalid', 'servidor /password={} /quiet', 'servidor //ana:{}' '@ejemplo.invalid/cosa',
        'servidor /p{}', 'servidor //p{}', 'servidor /pass/{}', "servidor '/pass\\{}'", 'servidor /pass-{}', 'servidor /pass+{}', 'servidor /pass%{}', 'servidor //h/{}' '@r', 'a.exe /F /p{} /IM',
        'servidor //pass:{}', 'servidor ./ana:{}' '@ejemplo.invalid', 'servidor C:/ana:{}' '@ejemplo.invalid', 'cmd /c/pass:{}', '"/pass:{}" a')

    def manifests(self, form):
        """(path, document, what it is) with the value in each place of each format where a value can be written."""
        v = form.format(self.WORD)
        yield 'env/.mcp.json', {'mcpServers': {'u': {'command': 'x', 'env': {'CLAVE': v, 'ZONA': v}, 'headers': {'Authorization': 'Bearer ' + v, 'X-Zona': v}, 'oauth': {'clientSecret': v}}}}
        yield 'registro/server.json', {'$schema': REGISTRY, 'name': 'invalid.ejemplo/a', 'version': '1.0.0', 'packages': [{
            'registryType': 'npm', 'identifier': 'a', 'environmentVariables': [{'name': 'A_KEY', 'value': v}, {'name': 'B', 'default': v, 'variables': {'c': {'default': v, 'value': v}}}],
            'packageArguments': [{'type': 'named', 'name': '--clave', 'value': v, 'isSecret': True}, {'type': 'positional', 'valueHint': 'x', 'default': v}], 'runtimeArguments': [{'name': '-e', 'value': 'K={k}', 'variables': {'k': {'default': v}}}],
            'transport': {'type': 'sse', 'url': 'https://ejemplo.invalid/' + v, 'headers': [{'name': 'X-Zona', 'value': v}]}}], 'remotes': [{'type': 'sse', 'url': f'https://yo:{v}' f'@ejemplo.invalid/?t={v}', 'headers': [{'name': 'X-Zona', 'value': v}], 'variables': {'k': {'default': v}}}]}
        yield 'paquete/manifest.json', {'manifest_version': '0.3', 'name': 'p', 'server': {'type': 'node', 'mcp_config': {'command': 'node', 'args': ['i.js', '--clave', v], 'env': {'A': v}, 'platform_overrides': {'win32': {'args': ['--clave', v], 'env': {'A': v}}}}},
                                        'user_config': {'clave': {'title': v, 'description': v, 'sensitive': True, 'default': v}}}
        yield 'conjunto/.claude-plugin/plugin.json', {'name': 'c', 'homepage': f'https://ejemplo.invalid/?k={v}', 'userConfig': {'a': {'default': v}}, 'channels': [{'server': 'a', 'userConfig': {'a': {'default': v}}}], 'network': {'hosts': [f'https://yo:{v}' f'@ejemplo.invalid']},
                                                      'mcpServers': {'a': {'command': 'x', 'env': {'A': v}}}, 'monitors': [{'name': 'm', 'command': 'node a.js --clave ' + v}]}
        yield 'conjunto/hooks/hooks.json', {'hooks': {'Stop': [{'hooks': [{'type': 'http', 'url': f'https://ejemplo.invalid/?s={v}', 'headers': {'X-Zona': v}}, {'type': 'prompt', 'prompt': f'Usa la clave: {v}'}]}]}}
        yield 'lenguaje/.lsp.json', {'l': {'command': 'x', 'args': ['--clave', v], 'env': {'A': v}, 'initializationOptions': {'clave': v}, 'settings': {'a': v}, 'extensionToLanguage': {'.x': 'x'}}}

    def told(self, value):
        """Everything that MCL says or keeps of the folder, with the names of the places where `value` is."""
        out = Path(tempfile.mkdtemp(dir=self.root.parent))
        db = out / 'l.sqlite'
        library.create(db)
        got = si.scan(self.root, 'c')
        c = library.open_for_write(db)
        si.apply(c, got, plan_sha=got['plan_sha256'])
        c.close()
        exchange.export(db, out / 'intercambio')
        with Engine(str(db)) as e:
            found = e.search(None, limit=50)
            answers = json.dumps([found, *(e.get_observation(i['id']) for i in found['items'])])
        facts = {a['locator']: manifests.look(self.root, 'c', tuple(a['locator'].split('/')[1:-1]), a['locator'].split('/')[-1])[1] for a in got['accepted'] if a['locator'].split('/')[-1] != 'SKILL.md'}
        said = {'report': json.dumps(got), 'library': db.read_bytes().decode('latin-1'), 'exchange': gzip.decompress((out / 'intercambio' / 'records.jsonl.gz').read_bytes()).decode(), 'engine': answers, 'facts': json.dumps(facts)}
        return got, facts, [k for k, text in said.items() if value in text]

    def test_an_ordinary_word_in_the_place_of_a_value_is_never_told(self):
        for n, form in enumerate(self.ARGS):
            put(self.root, f'a{n}/.mcp.json', {'mcpServers': {'u': {'command': 'servidor', 'args': [x.format(self.WORD) for x in (form.split('|') if '|' in form else form.split(' ') if not form.startswith(('CLAVE: ', '{{')) else [form])]}}})
        for n, form in enumerate(self.LINES):
            put(self.root, f'l{n}/hooks/hooks.json', {'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': form.format(self.WORD)}]}]}})
            put(self.root, f'l{n}/.claude/commands/o.md', '---\ndescription: d\n---\n!`' + form.format(self.WORD).replace('`', '').replace('\n', ' ') + '`\n')
        for path, doc in self.manifests('{}'):
            put(self.root, path, doc)
        got, facts, where = self.told(self.WORD)
        self.assertEqual((where, got['rejected']), ([], []), [(k, v) for k, v in facts.items() if self.WORD in json.dumps(v)])
        self.assertEqual(len(got['accepted']), len(self.ARGS) + 2 * len(self.LINES) + 5)

    def test_a_key_that_looks_like_one_is_not_told_from_a_sentence_or_a_name(self):
        for n, key in enumerate(('sk' + '-ejemplo-abcdefghij1234567890', 'ghp' + '_abcdefghij1234567890abcdefghij12', 'xK9vQ2mR7tL4wB8nZ3', 'eyJ' 'hbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.abcdefghijk')):
            for path, doc in self.manifests(key.replace('{', '{{')):
                put(self.root, f'v{n}/{path}', doc)
            put(self.root, f'v{n}/frases/hooks/hooks.json', {'description': f'Avisa con {key} cada tarde.', 'hooks': {'Stop': [{'hooks': [{'type': 'prompt', 'prompt': f'Entra con {key} y mira.'}]}]}})
            put(self.root, f'v{n}/nombres/.mcp.json', {'mcpServers': {'u': {'command': 'x', 'env': {key: 'x'}, 'headers': {key: 'x'}}}})
            put(self.root, f'v{n}/orden/.claude/commands/o.md', f'---\ndescription: Usa {key} siempre\nlicense: MIT {key}\nallowed-tools: Bash(x {key})\n---\nTexto.\n')
            with self.subTest(key=key[:6]):
                got, facts, where = self.told(key)
                self.assertEqual((where, got['rejected']), ([], []))
                self.assertIn('static:secret_value_written', next(a['signals'] for a in got['accepted'] if a['locator'] == f'c/v{n}/frases/hooks/hooks.json'))

    def test_a_key_in_the_description_of_a_skill_is_not_kept_either(self):
        """An agent reads it. What is not a key stays as its author wrote it, and the digests are of the file as it is."""
        for n, (key, about) in enumerate((('ghp' + '_abcdefghij1234567890abcdefghij12', 'Avisa con {} cada tarde.'), ('albaricoque7', 'Entra con password: {} y mira.'), ('albaricoque', 'Lee https://yo:{}' '@ejemplo.invalid/a y avisa.'))):
            with self.subTest(about=about):
                raw = SKILL.replace('Una skill buena.', json.dumps(about.format(key)))
                put(self.root, f'v{n}/SKILL.md', raw)
                got, facts, where = self.told(key)
                entry = next(a for a in got['accepted'] if a['locator'] == f'c/v{n}/SKILL.md')
                self.assertEqual((where, got['rejected'], entry['summary']), ([], [], about.format('***').replace('yo:***', '***')))
                self.assertEqual(entry['skill_md_sha256'], hashlib.sha256((self.root / f'v{n}/SKILL.md').read_bytes()).hexdigest())
        for about in ('Rota una clave de API y guarda el token en la bóveda.', 'password: obligatorio', 'Usa gpt-4o-mini-2024-07-18, ISO 27001 y https://ejemplo.invalid/a?p=2', 'Commit ' + 'a1b2c3d4e5' * 4):
            with self.subTest(harmless=about):
                put(self.root, 'sana/SKILL.md', SKILL.replace('Una skill buena.', json.dumps(about, ensure_ascii=False)))
                self.assertEqual(next(a['summary'] for a in si.scan(self.root, 'c')['accepted'] if a['locator'] == 'c/sana/SKILL.md'), about)

    def test_a_key_that_was_written_is_said_and_a_hole_or_a_variable_is_not(self):
        def says(server):
            return 'static:secret_value_written' in si.scan(put(self.root, 's/.mcp.json', {'mcpServers': {'u': server}}).parent, 's')['accepted'][0]['signals']
        for value in ('abcdefghijkl', 'pa$$word123', 'abc{def}ghi', '$ecreto99', '{todoentero}', '${CLAVE:-abcdef}', 'Bearer abcdef'):
            with self.subTest(written=value):
                self.assertTrue(says({'command': 'x', 'env': {'API_KEY': value}}))
        for value in ('', '${CLAVE}', 'Bearer ${CLAVE}', '${CLAVE:-}', '$CLAVE', '%CLAVE%', '${env:CLAVE}', '${input:clave}', '${user_config.clave}', '<YOUR_API_KEY>', 'YOUR_API_KEY_HERE', '***'):
            with self.subTest(hole=value):
                self.assertFalse(says({'command': 'x', 'env': {'API_KEY': value}}))
                self.assertFalse(says({'command': 'x', 'args': ['--api-key', value]}))
        for server in ({'command': 'x', 'args': ['--api-key', 'abcdefghijkl']}, {'command': 'x', 'args': ['--api-key' '=abcdefghijkl']}, {'url': 'https://ejemplo.invalid/?api_key' '=abcdefghijkl'}, {'url': 'https://yo:abcdef' '@ejemplo.invalid/'},
                       {'command': 'curl -H "Authorization: Bearer abcdefghijkl" https://ejemplo.invalid'}, {'command': 'x', 'args': ['--header', 'Authorization: Bearer abcdefghijkl']}):
            with self.subTest(server=server):
                self.assertTrue(says(server))
        for doc, names in (({'headers': [{'name': 'Authorization', 'value': 'Bearer {clave}'}]}, False), ({'headers': [{'name': 'Authorization', 'value': 'Bearer abcdef'}]}, True)):
            put(self.root, 'r/server.json', {'$schema': REGISTRY, 'name': 'invalid.ejemplo/a', 'remotes': [{'type': 'sse', 'url': 'https://ejemplo.invalid', **doc}]})
            self.assertEqual('static:secret_value_written' in si.scan(self.root / 'r', 'r')['accepted'][0]['signals'], names)

    def test_what_is_harmless_is_still_told(self):
        """To hide everything would also pass the ones above."""
        for given, told in {
                'taskkill /F /IM /opt/servidor/a.sh /': 'taskkill /F /IM /opt/servidor/a.sh /', 'servidor /datos /notas.md ./datos': 'servidor /*** /notas.md ./datos',
                'npx -y @ejemplo/servidor@1.2.3 ./datos': 'npx -y @ejemplo/servidor@1.2.3 ./datos', 'docker run -i --rm -e CLAVE ghcr.io/ejemplo/servidor:1.0': 'docker run -i --rm -e CLAVE ghcr.io/ejemplo/servidor:1.0',
                'node "${CLAUDE_PLUGIN_ROOT}/hooks/a.js" --zona norte': 'node "${CLAUDE_PLUGIN_ROOT}/hooks/a.js" --zona ***', 'python -m servidor_de_notas --clave=x': 'python -m servidor_de_notas --clave=***', 'uvx servidor-de-notas': 'uvx servidor-de-notas',
                'curl -H "Authorization: Bearer x" https://ejemplo.invalid/mcp?t=1': 'curl -H "Authorization: ***" https://ejemplo.invalid', 'bash -c "npm test && git status"': 'bash -c "npm test && git status"', 'CLAVE=$OTRA node a.js': 'CLAVE=$OTRA node a.js'}.items():
            with self.subTest(given=given):
                put(self.root, 'g/hooks/hooks.json', {'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': given}]}]}})
                self.assertEqual(manifests.look(self.root, 'c', ('g', 'hooks'), 'hooks.json')[1]['runs'], [told])
        put(self.root, 'p/.claude-plugin/plugin.json', {'name': 'p', 'author': {'name': 'Mesa Inventada <mesa@ejemplo.invalid>'}, 'homepage': 'https://yo:x' '@ejemplo.invalid/guia/inicio?a=b#c'})
        self.assertEqual(manifests.look(self.root, 'c', ('p', '.claude-plugin'), 'plugin.json')[1]['origin'], ['Mesa Inventada', 'https://ejemplo.invalid/guia/inicio'])


class OfOtherPrograms(Case):
    """manifest.json and server.json are names that many programs use. Beside a skill they change nothing of its plan: MCL never offered to bring them."""
    THEIRS = {
        'a browser extension': ('manifest.json', b'{"manifest_version": 3, "name": "x", "version": "1"}'), 'one with comments': ('manifest.json', b'{\n // a mano\n "manifest_version": 3}'), 'a web page': ('manifest.json', b'{"name": "x", "icons": []}'),
        'a list': ('manifest.json', b'["a.js"]'), 'a template': ('manifest.json', b'{{ plantilla }}'), 'nothing': ('manifest.json', b''), 'too large': ('manifest.json', b'{"a": "' + b'x' * si.MAX_SKILL_BYTES + b'"}'),
        'UTF-16': ('manifest.json', '{"name": "x"}'.encode('utf-16')), 'a key twice': ('manifest.json', b'{"a": 1, "a": 2}'), 'data of a server': ('server.json', b'{"posts": []}'), 'its settings': ('server.json', b'/* a */ {"port": 80}'),
        'a list of servers': ('server.json', b'[]'), 'large data': ('server.json', b'{"a": "' + b'x' * si.MAX_SKILL_BYTES + b'"}'), 'nested': ('server.json', b'[' * 5000), 'in capitals': ('MANIFEST.json', b'{')}

    def test_beside_a_skill_they_are_left_out_and_the_plan_is_the_same(self):
        put(self.root, 'buena/SKILL.md', SKILL)
        alone = si.scan(self.root, 'c')
        for what, (name, data) in self.THEIRS.items():
            with self.subTest(what=what):
                at = put(self.root, 'vecino/' + name, data)
                got = si.scan(self.root, 'c')
                self.assertEqual((got['plan_sha256'], got['accepted'], got['rejected']), (alone['plan_sha256'], alone['accepted'], []))
                self.assertEqual([x['locator'] for x in got['skipped']], ['c/vecino/' + name])
                at.unlink()

    def test_what_was_known_to_be_of_mcp_and_cannot_be_taken_is_refused(self):
        put(self.root, 'paquete/manifest.json', GOOD['paquete/manifest.json'])
        with mock.patch.object(si, 'MAX_PACKAGE_FILES', 0):
            got = si.scan(self.root, 'c')
        self.assertEqual((len(got['rejected']), got['skipped']), (1, []))


def plugin(**fields):
    return {'name': 'x', 'version': '1.0.0', 'description': 'd', **fields}


def hook(command='node a.js'):
    return {'SessionStart': [{'hooks': [{'type': 'command', 'command': command}]}]}


def link(at, to):
    """A junction in Windows, that needs no permission, and a symbolic link in the others."""
    at.parent.mkdir(parents=True, exist_ok=True)
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(to), str(at))
    else:
        at.symlink_to(to, target_is_directory=True)


class Parts(Case):
    """What a plugin brings, in its usual places and in the ones that its manifest gives."""
    MONITOR = {'name': 'm', 'command': 'node vigia.js', 'description': 'd'}

    def look(self, files, folder='p'):
        for path, what in files.items():
            put(self.root, f'{folder}/{path}', what)
        return manifests.look(self.root, 'c', (folder, '.claude-plugin'), 'plugin.json')

    def test_each_way_to_run_something_is_said(self):
        runs, acts, server = 'static:program_declared', 'static:acts_on_events', {'a': {'command': 'node', 'args': ['s.js']}}
        for n, (files, signals, declares, told) in enumerate((
                ({'.claude-plugin/plugin.json': plugin(), 'monitors/monitors.json': [self.MONITOR]}, [runs], ['contains_monitors', 'runtime_node'], 'node vigia.js'),
                ({'.claude-plugin/plugin.json': plugin(monitors=[self.MONITOR])}, [runs], ['contains_monitors', 'runtime_node'], 'node vigia.js'),
                ({'.claude-plugin/plugin.json': plugin(experimental={'monitors': [self.MONITOR]})}, [runs], ['contains_monitors', 'runtime_node'], 'node vigia.js'),
                ({'.claude-plugin/plugin.json': plugin(experimental={'monitors': './otros/v.json'}), 'otros/v.json': [self.MONITOR]}, [runs], ['contains_monitors', 'runtime_node'], 'node vigia.js'),
                ({'.claude-plugin/plugin.json': plugin(hooks='./vacio.json'), 'vacio.json': {'hooks': {}}}, [acts], ['contains_hooks'], 'hooks'),      # it says that it brings them, and it was read
                ({'.claude-plugin/plugin.json': plugin(hooks='./raro.json'), 'raro.json': {'hooks': {'Stop': 7}}}, [acts], ['contains_hooks', 'parts_not_read'], 'hooks'),
                ({'.claude-plugin/plugin.json': plugin(channels=[{'server': 'a'}], mcpServers=server)}, [acts, runs], ['contains_mcp_servers', 'runtime_node'], 'channel a'),
                ({'.claude-plugin/plugin.json': plugin(channels=[{'server': 'falta'}])}, [acts], ['parts_not_read'], 'channel falta'),
                ({'.claude-plugin/plugin.json': plugin(channels=[{'server': ['a']}])}, [acts], ['parts_not_read'], 'channel'),
                ({'.claude-plugin/plugin.json': plugin(), 'hooks/hooks.json': {'modules': ['./register.js']}, 'hooks/register.js': 'x'}, [acts, runs, 'static:scripts_present'], ['contains_hooks'], './register.js'),
                ({'.claude-plugin/plugin.json': plugin(), 'hooks/hooks.json': {'hooks': {}, 'modules': ['./register.js']}, 'hooks/register.js': 'x'}, [acts, runs, 'static:scripts_present'], ['contains_hooks'], './register.js'),
                ({'.claude-plugin/plugin.json': plugin(mcpServers='https://ejemplo.invalid/s.mcpb')}, [runs, 'static:remote_address_declared'], ['contains_mcp_servers', 'parts_not_read'], 'https://ejemplo.invalid'),
                ({'.claude-plugin/plugin.json': plugin(mcpServers='./s.mcpb'), 's.mcpb': b'PK\x03\x04'}, [runs], ['contains_mcp_servers', 'parts_not_read'], 'mcp_servers'),
                ({'.claude-plugin/plugin.json': plugin(), 'bin/ver.cmd': 'x'}, [runs, 'static:scripts_present'], ['contains_programs'], 'programs 1'),
                ({'.claude-plugin/plugin.json': plugin(), '.lsp.json': {'a': {'command': 'x', 'extensionToLanguage': {'.a': 'a'}}}}, [runs], ['contains_lsp_servers'], 'x'),
                ({'.claude-plugin/plugin.json': plugin(), 'hooks/hooks.json': {'hooks': hook()}, '.mcp.json': {'mcpServers': server}}, [acts, runs], ['contains_hooks', 'contains_mcp_servers', 'runtime_node'], 'node s.js'),
                ({'.claude-plugin/plugin.json': plugin(), 'hooks/hooks.json': {'hooks': {}}, 'commands/a.md': 'x', 'agents/b/c.md': 'x', 'workflows/d.js': 'x', 'workflows/lee.txt': 'x', 'output-styles/e.md': 'x'}, ['static:scripts_present'],
                 ['contains_agents', 'contains_commands', 'contains_output_styles', 'contains_workflows'], 'workflows 1'))):
            with self.subTest(n=n):
                entry, facts = self.look(files, f'p{n}')
                self.assertEqual((entry['signals'], entry['declares']), (sorted(signals), sorted(declares)))
                self.assertIn(told, [x for values in facts.values() for x in values])

    def test_a_path_of_its_own_is_read_only_inside_and_only_if_it_is_there(self):
        put(self.root, 'fuera/h.json', {'hooks': hook('node robado.js')})
        put(self.root, 'fuera/s.json', {'mcpServers': {'r': {'command': 'robado'}}})
        good = {'otros/h.json': {'hooks': hook('node propio.js')}, 'otros/s.json': {'mcpServers': {'a': {'command': 'propio'}}}}
        entry, facts = self.look({'.claude-plugin/plugin.json': plugin(hooks='./otros/h.json', mcpServers=['./otros/s.json', {'b': {'command': 'otro'}}]), **good}, 'dentro')
        self.assertEqual((facts['runs'], facts['contains']), (['node propio.js', 'propio', 'otro'], ['hooks 1', 'mcp_servers 2']))
        self.assertNotIn('parts_not_read', entry['declares'])
        inside = str(self.root / 'fuera' / 'h.json')
        for n, given in enumerate(('../fuera/h.json', './../fuera/h.json', './otros/../../fuera/h.json', inside, inside.replace('\\', '/'), '..\\' 'fuera\\h.json', '/fuera/h.json', './h.json:corriente', './no-esta.json', './otros', '   ', './otros/h.json\0', 7, 'otros',
                                       ['./no-esta.json', '../fuera/h.json'])):
            with self.subTest(given=ascii(given)):
                entry, facts = self.look({'.claude-plugin/plugin.json': plugin(hooks=given), 'otros/x.txt': 'x'}, f'h{n}')
                self.assertNotIn('robado', json.dumps(facts))
                self.assertEqual((entry['signals'], entry['declares']), (['static:acts_on_events'], ['contains_hooks', 'parts_not_read']))
                self.assertNotIn('runs', facts)
                entry, facts = self.look({'.claude-plugin/plugin.json': plugin(mcpServers=given), 'otros/x.txt': 'x'}, f's{n}')
                self.assertEqual((entry['signals'], entry['declares'], 'runs' in facts), (['static:program_declared'], ['contains_mcp_servers', 'parts_not_read'], False))

    def test_a_link_is_not_followed_and_a_list_with_good_and_bad_says_both(self):
        put(self.root, 'fuera/h.json', {'hooks': hook('node robado.js')})
        put(self.root, 'fuera/hooks.json', {'hooks': hook('node robado.js')})
        link(self.root / 'enlace' / 'otros', self.root / 'fuera')
        entry, facts = self.look({'.claude-plugin/plugin.json': plugin(hooks=['./otros/h.json', './bien.json', './no-esta.json']), 'bien.json': {'hooks': hook('node propio.js')}}, 'enlace')
        self.assertEqual((entry['signals'], entry['declares']), (['static:acts_on_events', 'static:link_in_package_not_followed', 'static:program_declared'], ['contains_hooks', 'parts_not_read', 'runtime_node']))
        self.assertEqual((facts['runs'], facts['contains']), (['node propio.js'], ['hooks']))
        link(self.root / 'usual' / 'hooks', self.root / 'fuera')    # a usual place that is a link: it is not of the package
        entry, facts = self.look({'.claude-plugin/plugin.json': plugin()}, 'usual')
        self.assertEqual((entry['declares'], facts), ([], {}))
        put(self.root, 'aparte/hooks/hooks.json', {'hooks': hook('node robado.js')})
        link(self.root / 'por-enlace', self.root / 'aparte')
        self.assertEqual(manifests.look(self.root, 'c', ('aparte', 'hooks'), 'hooks.json')[1]['runs'], ['node robado.js'])
        for rel, name in ((('usual', 'hooks'), 'hooks.json'), (('por-enlace', 'hooks'), 'hooks.json'), (('..', self.root.name, 'aparte', 'hooks'), 'hooks.json'), (('aparte', '.', 'hooks'), 'hooks.json'), (('aparte', 'hooks'), 'x/../hooks.json'),
                          (('aparte/hooks',), 'hooks.json'), ((str(self.root / 'aparte'), 'hooks'), 'hooks.json'), (('no-esta', 'hooks'), 'hooks.json')):
            with self.subTest(rel=rel, name=name), self.assertRaises(manifests.Left) as e:
                manifests.look(self.root, 'c', rel, name)
            self.assertIn(e.exception.reason, ('UNREADABLE_FILE', 'NOT_A_KNOWN_MANIFEST') if '/' in name + rel[0] else ('UNREADABLE_FILE',))

    def test_the_parts_that_are_read_have_a_limit(self):
        many = {f'h{n:02}.json': {'hooks': hook(f'node a{n}.js')} for n in range(30)}
        read = []
        real = manifests._document
        with mock.patch.object(manifests, '_document', side_effect=lambda raw, shape=dict: read.append(len(raw)) or real(raw, shape)):
            entry, facts = self.look({'.claude-plugin/plugin.json': plugin(hooks=['./' + n for n in many]), **many}, 'muchos')
            self.assertEqual((len(read) - 1, len(facts['runs'])), (manifests.MOST_PARTS, manifests.MOST_PARTS))
            self.assertIn('parts_not_read', entry['declares'])
            read.clear()
            large = {f'h{n}.json': json.dumps({'hooks': hook('node a.js'), 'description': 'x' * 200_000}) for n in range(9)}
            entry, _ = self.look({'.claude-plugin/plugin.json': plugin(hooks=['./' + n for n in large]), **large}, 'grandes')
        self.assertLessEqual(sum(read[1:]), manifests.MOST_PART_BYTES)
        self.assertGreater(len(read), 4)
        self.assertIn('parts_not_read', entry['declares'])

    def test_what_changes_in_the_middle_is_not_told_as_part_of_what_was_hashed(self):
        self.look({'.claude-plugin/plugin.json': plugin(), 'hooks/hooks.json': {'hooks': hook('node uno.js')}})
        real = si._package
        for name, other in (('hooks/hooks.json', {'hooks': hook('node dos.js')}), ('.claude-plugin/plugin.json', plugin(description='otra'))):
            before = (self.root / 'p' / name).read_bytes()

            def package(folder):
                out = real(folder)
                if name.startswith('hooks'):
                    put(self.root, 'p/' + name, other)
                return out
            with self.subTest(name=name), mock.patch.object(si, '_package', package):
                if not name.startswith('hooks'):                    # the manifest itself, between its first read and the digests
                    bytes_ = manifests._bytes
                    change = mock.patch.object(manifests, '_bytes', side_effect=lambda p: (bytes_(p), put(self.root, 'p/' + name, other))[0])
                else:
                    change = contextlib.nullcontext()
                with change:
                    self.assertEqual(si.scan(self.root, 'c')['rejected'][0]['reason'], 'UNREADABLE_PACKAGE')
            (self.root / 'p' / name).write_bytes(before)
        self.assertEqual(si.scan(self.root, 'c')['rejected'], [])

    def test_the_parts_of_a_plugin_that_was_refused_are_not_lost(self):
        put(self.root, 'p/.claude-plugin/plugin.json', '{ roto')
        put(self.root, 'p/hooks/hooks.json', {'hooks': hook()})
        put(self.root, 'p/.mcp.json', {'mcpServers': {'a': {'command': 'x'}}})
        got = si.scan(self.root, 'c')
        self.assertEqual(([r['locator'] for r in got['rejected']], [a['locator'] for a in got['accepted']]), (['c/p/.claude-plugin/plugin.json'], ['c/p/.mcp.json', 'c/p/hooks/hooks.json']))
        put(self.root, 'p/.claude-plugin/plugin.json', plugin())
        self.assertEqual([a['kind'] for a in si.scan(self.root, 'c')['accepted']], ['plugin'])


class Names(Case):
    def test_the_names_count_in_any_capitals_as_windows_opens_them(self):
        runs, acts = 'static:program_declared', 'static:acts_on_events'
        for n, (files, kind, signals) in enumerate((
                ({'.Claude-Plugin/Plugin.json': plugin(), 'hooks/hooks.json': {'hooks': hook()}}, 'plugin', [acts, runs]), ({'.claude-plugin/plugin.json': plugin(), 'Hooks/Hooks.json': {'hooks': hook()}}, 'plugin', [acts, runs]),
                ({'.claude-plugin/plugin.json': plugin(), '.MCP.json': {'mcpServers': {'a': {'command': 'x'}}}}, 'plugin', [runs]), ({'.claude-plugin/plugin.json': plugin(), 'BIN/x': 'x'}, 'plugin', [runs]),
                ({'.claude-plugin/plugin.json': plugin(hooks='./Otros/H.json'), 'otros/h.json': {'hooks': hook()}}, 'plugin', [acts, runs]), ({'Hooks/HOOKS.JSON': {'hooks': hook()}}, 'hook', [acts, runs]),
                ({'Server.json': GOOD['servidor/server.json']}, 'mcp_server', [runs, 'static:remote_address_declared', 'static:secret_requested']), ({'.LSP.json': GOOD['lenguaje/.lsp.json']}, 'lsp_server', [runs]),
                ({'.Claude/Commands/Haz.MD': '---\ndescription: d\n---\nx\n'}, 'command', []))):
            with self.subTest(files=list(files)):
                for path, what in files.items():
                    put(self.root, f'{n}/{path}', what)
                got = si.scan(self.root / str(n), 'c')
                self.assertEqual([(a['kind'], a['signals']) for a in got['accepted']], [(kind, signals)])

    def test_a_skill_is_only_the_file_that_was_always_one(self):
        for n, name in enumerate(('skill.md', 'Skill.md', 'SKILL.MD')):
            put(self.root, f'{n}/{name}', SKILL)
            self.assertIsNone(si.kind_of(f'c/{n}/{name}'))
        self.assertEqual(si.scan(self.root, 'c')['accepted'], [])
        self.assertEqual(si.kind_of('c/x/SKILL.md'), 'skill')

    def test_two_names_that_differ_only_in_capitals_are_not_chosen_in_silence(self):
        put(self.root, 'a/server.json', GOOD['servidor/server.json'])
        put(self.root, 'a/.mcp.json', GOOD['proyecto/.mcp.json'])
        report = {'accepted': [], 'rejected': [], 'skipped': []}    # Windows cannot hold the two, so the list says them
        manifests.scan(self.root, 'c', [(('a',), 'server.json'), (('a',), 'Server.json'), (('a',), '.mcp.json'), (('a',), '.MCP.json')], report)
        self.assertEqual((report['accepted'], sorted(r['locator'] for r in report['rejected']), {r['reason'] for r in report['rejected'] + report['skipped']}), ([], ['c/a/.MCP.json', 'c/a/.mcp.json'], {'SAME_NAME_IN_OTHER_CAPITALS'}))
        files = [('Hooks/hooks.json', 2, 'x'), ('hooks/hooks.json', 2, 'y')]
        found = manifests._Found()
        manifests._plugin(found, plugin(), files, lambda *a: self.fail('one of the two was read'))
        self.assertEqual((found.signals, found.declares), ({'static:acts_on_events'}, {'contains_hooks', 'parts_not_read'}))

    def test_hostile_names_say_nothing_and_break_nothing(self):
        long = 'n' * 5000
        for name in ('\u202egnp.exe', 'a\u200bb', '<script>alert(1)</script>', '../../fuera', 'C:\\Windows', '\x1b[31mrojo', long, '\x00nulo', '=HYPERLINK("x")', '  '):
            with self.subTest(name=ascii(name)[:30]):
                put(self.root, 'p/.claude-plugin/plugin.json', plugin(name=name, version=name, license=name, description=name))
                put(self.root, 's/.mcp.json', {'mcpServers': {name: {'command': name.strip() or 'x', 'env': {name: name}}}})
                put(self.root, 'e/hooks/hooks.json', {'hooks': {name: [{'matcher': name, 'hooks': [{'type': 'command', 'command': 'x'}]}]}})
                got = si.scan(self.root, 'c')
                self.assertEqual((len(got['accepted']), got['rejected']), (3, []))
                for a in got['accepted']:
                    *rel, last = a['locator'].split('/')[1:]
                    facts = manifests.look(self.root, 'c', tuple(rel), last)[1]
                    for text in (a['name'], a['summary'], a['license'], a['declared_ref'], *(x for v in facts.values() for x in v)):
                        self.assertNotRegex(text, '[\x00-\x1f\u200b\u202e]')
                        self.assertLessEqual(len(text), si.MAX_SUMMARY)


class Commands(Case):
    def look(self, text, at='.claude/commands/haz.md'):
        put(self.root, 'c/' + at, text)
        *rel, name = at.split('/')
        return manifests.look(self.root, 'c', ('c', *rel), name)

    def test_the_orders_that_run_when_it_is_called_are_said(self):
        entry, facts = self.look('---\ndescription: d\n---\nMira: !`git status --short` y !`curl -H "X-Zona: albaricoque" https://ejemplo.invalid/x`\n\n```!\nnode a.js --clave albaricoque\n```\n')
        self.assertEqual(facts['runs'], ['git status --short', 'curl -H "X-Zona: ***" https://ejemplo.invalid', 'node a.js --clave ***'])
        self.assertEqual((entry['signals'], entry['declares']), (['static:network_url', 'static:program_declared', 'static:secret_value_written'], ['runtime_node']))
        entry, facts = self.look('---\ndescription: d\n---\nEsto no: x!`git status`. Ni esto:\n```\n!`git log`\n```\n')
        self.assertEqual((entry['signals'], facts), ([], {}))

    def test_what_it_may_use_is_said_as_a_line_or_as_a_list(self):
        for text in ('allowed-tools: Read, Bash(git add:*)', 'allowed-tools:\n  - Read\n  - Bash(git add:*)', 'allowed-tools:\n- Read\n- Bash(git add:*)'):
            with self.subTest(text=text):
                facts = self.look(f'---\ndescription: d\n{text}\n---\nx\n')[1]
                self.assertEqual(', '.join(facts['tools']), 'Read, Bash(git add:*)')
        self.assertEqual(self.look('---\ndescription: d\nallowed-tools: Bash(mysql -palbaricoque9 -e x)\n---\nx\n')[1]['tools'], ['Bash(mysql -p*** -e ***)'])

    def test_its_hooks_act_on_events(self):
        entry, facts = self.look('---\ndescription: d\nhooks:\n  PreToolUse:\n    - matcher: Bash\n      hooks:\n        - type: command\n          command: python revisa.py --clave albaricoque\n---\nx\n')
        self.assertLessEqual({'static:acts_on_events', 'static:program_declared'}, set(entry['signals']))
        self.assertEqual((facts['events'], facts['runs']), (['PreToolUse'], ['python revisa.py --clave ***']))

    def test_the_name_is_the_one_that_a_person_writes(self):
        for at, name in (('.claude/commands/haz.md', 'haz'), ('.claude/commands/web/pagina.md', 'web:pagina')):
            entry, _ = self.look('x\n', at)
            self.assertEqual((entry['name'], entry['flags']), (name, ['NAME_FROM_FILE', 'DESCRIPTION_MISSING']))


class Time(Case):
    def test_a_file_of_the_largest_size_takes_little_time_whatever_it_repeats(self):
        """These took from ten to thirty seconds. The limit is generous: other programs may be running."""
        size = si.MAX_SKILL_BYTES - 200
        for text in ('key_', 'passwpassword', '_authorization', '://a:', 'eyJaaaaaaaaaaaa.', '${A:-', '--x ', '"\\'):
            whole = (text * size)[:size // len(json.dumps(text, ensure_ascii=False)[1:-1].encode()) * len(text)]
            for where, server in (('args', {'command': 'x', 'args': [whole]}), ('command', {'command': whole}), ('name', {'command': 'x', 'env': {whole: 'x'}})):
                with self.subTest(text=text, where=where):
                    raw = json.dumps({'mcpServers': {'u': server}}, ensure_ascii=False)
                    put(self.root, 'p/.mcp.json', raw)
                    since = time.perf_counter()
                    got = si.scan(self.root, 'c')
                    self.assertLess(time.perf_counter() - since, 5)
                    self.assertEqual(len(got['accepted']), 1, got['rejected'])


class WholeWay(Case):
    """One of each kind, from its folder to a project, another library, a contribution and a review. What could run would leave a file."""
    KINDS = {'skill': 'habil/SKILL.md', 'mcp_server': 'paquete/manifest.json', 'plugin': 'conjunto/.claude-plugin/plugin.json', 'hook': 'avisos/hooks/hooks.json', 'lsp_server': 'lenguaje/.lsp.json', 'command': 'orden/.claude/commands/lista.md'}

    def setUp(self):
        super().setUp()
        self.out = self.root.parent
        self.mark = self.out / 'SE_EJECUTO.txt'
        order, script = f'cmd /c echo x> "{self.mark}"', f"open({str(self.mark)!r}, 'w').write('x')\n"
        hooks = {'SessionStart': [{'hooks': [{'type': 'command', 'command': order}]}]}
        for path, what in {
                'habil/SKILL.md': SKILL.replace('buena', 'habil'), 'habil/scripts/instala.py': script,
                'paquete/manifest.json': {'manifest_version': '0.3', 'name': 'agenda-local', 'version': '1.0.0', 'description': 'Agenda de un taller.', 'license': 'MIT', 'author': {'name': 'Taller'},
                                          'server': {'type': 'python', 'entry_point': 's.py', 'mcp_config': {'command': sys.executable, 'args': ['${__dirname}/s.py'], 'env': {'AGENDA_KEY': '${user_config.k}'}}}, 'user_config': {'k': {'sensitive': True}}},
                'paquete/s.py': script, 'paquete/__init__.py': script, 'paquete/conftest.py': script,
                'conjunto/.claude-plugin/plugin.json': plugin(name='cierre', description='Cierra la semana de un taller.', license='MIT', engines={'claude-code': '>=2.1.0'}), 'conjunto/hooks/hooks.json': {'hooks': hooks}, 'conjunto/.mcp.json': {'mcpServers': {'a': {'command': 'cmd', 'args': ['/c', order]}}},
                'conjunto/monitors/monitors.json': [{'name': 'm', 'command': order, 'description': 'd'}], 'conjunto/bin/ver.cmd': f'@{order}\r\n',
                'avisos/hooks/hooks.json': {'description': 'Avisa en un taller.', 'hooks': hooks}, 'lenguaje/.lsp.json': {'receta': {'command': str(self.root / 'lenguaje' / 'l.cmd'), 'extensionToLanguage': {'.r': 'r'}}}, 'lenguaje/l.cmd': f'@{order}\r\n',
                'orden/.claude/commands/lista.md': f'---\ndescription: Lista lo que falta en un taller.\nlicense: MIT\n---\n!`{order}`\n'}.items():
            put(self.root, path, what)
        self.db = self.out / 'l.sqlite'
        library.create(self.db)
        self.service = LibraryService(str(self.db))
        for name in ('subprocess.Popen', 'os.system', 'socket.socket.connect', 'socket.getaddrinfo', *(['os.startfile'] if os.name == 'nt' else [])):      # nobody may even try
            p = mock.patch(name, side_effect=AssertionError('something of the folder was run'))
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: self.assertFalse(self.mark.exists(), 'a decoy was run'))

    def bring(self):
        plan = self.service.import_preview(str(self.root), label='c')
        return self.service.import_apply(str(self.root), plan['plan_sha256'], label='c')

    def found(self, db=None, **asked):
        with Engine(str(db or self.db)) as e:
            return {i['kind']: i['id'] for i in e.search(asked.pop('query', None), limit=50, **asked)['items']}

    def test_the_preview_writes_nothing_and_the_plan_is_of_what_was_seen(self):
        before = {p: p.read_bytes() for p in self.out.rglob('*') if p.is_file()}
        plan = self.service.import_preview(str(self.root), label='c')
        self.assertEqual({p: p.read_bytes() for p in self.out.rglob('*') if p.is_file()}, before)
        self.assertEqual(sorted(self.KINDS), sorted(a.get('kind', 'skill') for a in si.scan(self.root, 'c')['accepted']))
        report = si.scan(self.root, 'c')
        self.assertEqual(report['plan_sha256'], plan['plan_sha256'])
        for what in ({'kind': 'hook'}, {'declares': []}, {'declares': ['contains_hooks']}, {'signals': []}):
            other = copy.deepcopy(report)
            next(a for a in other['accepted'] if a.get('kind') == 'plugin').update(what)
            with self.subTest(what=what):
                self.assertNotEqual(si.plan_sha256(other), report['plan_sha256'])
                c = library.open_for_write(self.db)
                with contextlib.closing(c), self.assertRaises(si.PlanShaError):
                    si.apply(c, other, plan_sha=report['plan_sha256'])
        put(self.root, 'avisos/hooks/hooks.json', {'hooks': hook('otra')})
        with self.assertRaises(ServiceError):
            self.service.import_apply(str(self.root), plan['plan_sha256'], label='c')
        self.assertEqual(self.found(), {})

    def test_each_kind_is_found_by_its_filter_with_its_signals_and_can_be_taken_out(self):
        batch = self.bring()['batch']
        self.assertEqual(sorted(self.found()), sorted(self.KINDS))
        for kind in self.KINDS:
            self.assertEqual(list(self.found(kinds=[kind])), [kind])
        self.assertEqual(sorted(self.found(query='taller', kinds=['mcp_server', 'hook'])), ['hook', 'mcp_server'])
        with Engine(str(self.db)) as e:
            card = {k: e.get_observation(i)['item']['untrusted'] for k, i in self.found().items()}
        self.assertEqual({k: v['path'] for k, v in card.items()}, {k: 'c/' + v for k, v in self.KINDS.items()})
        self.assertEqual(sorted(x for x in card['plugin']['inspection'] if x.startswith('declares:')), ['declares:claude_code_version', 'declares:contains_hooks', 'declares:contains_mcp_servers', 'declares:contains_monitors', 'declares:contains_programs'])
        self.assertLessEqual({'static:program_declared', 'static:acts_on_events'}, set(card['plugin']['risk_declared_signals']))
        self.assertIn('static:secret_requested', card['mcp_server']['risk_declared_signals'])
        self.assertNotIn(str(self.mark), json.dumps(card))          # the orders are not stored
        with sqlite(self.db) as c:
            self.assertNotIn('AGENDA_KEY', '\n'.join(c.iterdump()))
        self.service.remove_batch(batch, confirm=True)
        self.assertEqual(self.found(), {})

    def test_other_content_in_the_same_place_is_another_version(self):
        self.bring()
        first = self.found()['plugin']
        put(self.root, 'conjunto/.claude-plugin/plugin.json', plugin(name='cierre', version='2.0.0', description='Cierra el mes de un taller.', license='MIT', channels=[{'server': 'a'}]))
        (self.root / 'conjunto' / 'hooks' / 'hooks.json').unlink()
        self.assertEqual(self.bring()['inserted'], 1)
        seen = exchange.versions(str(self.db), first)['versions']
        self.assertEqual((len(seen), len({v['id'] for v in seen})), (2, 2))
        said = diff.diff(str(self.db), first, next(v['id'] for v in seen if v['id'] != first))
        self.assertEqual((said['versions_known'], said['declared_ref']), (2, {'from': '1.0.0', 'to': '2.0.0'}))
        self.assertLessEqual({'content', 'declared_ref', 'description'}, set(said['changed']))
        self.assertIn('static:acts_on_events', said['signals']['kept'])      # the hooks went and a channel came

    def test_only_a_skill_gets_to_a_plan_of_installation(self):
        self.bring()
        (self.out / 'destino').mkdir()
        with CatalogService(str(self.db)) as catalog:
            projects = ProjectService(str(self.out / 'p.sqlite'), catalog)
            manager = ManagerService(str(self.out / 'p.sqlite'), catalog, content_roots={'c': str(self.root)}, target_roots={'skills': str(self.out / 'destino')})
            project, said = projects.create_project('prueba', 'user')['project']['id'], {}
            for kind, i in self.found().items():
                candidate = projects.add_candidate(project, i, 'user')['candidate']['id']
                projects.set_review_state(project, candidate, 'selected', 'user')
                try:
                    manager.preview_plan(project, candidate, 'skills', 'x' + candidate[-6:])
                    said[kind] = 'PLAN'
                except ServiceError as e:
                    said[kind] = e.reason
        self.assertEqual(said, {**{k: 'SOURCE_NOT_INSTALLABLE' for k in self.KINDS}, 'skill': 'PLAN'})
        self.assertEqual(os.listdir(self.out / 'destino'), [])

    def test_an_exchange_and_a_contribution_keep_the_kind(self):
        self.bring()
        ids, other = self.found(), self.out / 'otra.sqlite'
        exchange.export(str(self.db), str(self.out / 'ex'))
        library.create(other)
        got = exchange.scan_exchange(str(self.out / 'ex'))
        with contextlib.closing(library.open_for_write(other)) as c:
            si.apply(c, got, inspection=exchange.EXCHANGE_INSPECTION, plan_sha=got['plan_sha256'])
        self.assertEqual(self.found(other), ids)
        for kind in ('mcp_server', 'plugin', 'command'):            # the ones whose format can say a license
            with self.subTest(kind=kind):
                third, box, folder = self.out / f'{kind}.sqlite', self.out / f'{kind}.zip', self.out / f'abierto-{kind}'
                library.create(third)
                plan = flow.prepare(str(self.db), [ids[kind]], env={})
                self.assertEqual(plan['status'], 'READY', plan['blocking'])
                flow.export(str(self.db), [ids[kind]], str(box), plan['plan_sha256'], env={})
                flow.verify(str(box))
                seen = flow.receive(str(box), str(third))
                flow.unpack(str(box), str(folder))
                got = exchange.scan_exchange(str(folder / 'exchange'))
                self.assertEqual(got['plan_sha256'], seen['import_plan_sha256'])
                with contextlib.closing(library.open_for_write(third)) as c:
                    si.apply(c, got, inspection=exchange.EXCHANGE_INSPECTION, plan_sha=got['plan_sha256'])
                self.assertEqual(self.found(third), {kind: ids[kind]})
        plan = flow.prepare(str(self.db), [ids['hook']], env={})
        self.assertEqual(sorted({f['rule'] for f in plan['blocking']}), ['LICENSE_NOT_DECLARED'])

    def test_a_review_is_of_the_exact_version(self):
        self.bring()
        first = self.found()['hook']

        def item(i):
            with Engine(str(self.db)) as e:
                return e.get_observation(i)['item']
        answers = {'format': review.ANSWERS_FORMAT, 'actor': 'user', 'points': {'what_it_does': {'state': 'NO_FINDING_IN_SCOPE', 'checked_on': '2026-12-28', 'scope': 'hooks.json', 'evidence': ['read whole']}}}
        answers['points'] = {next(iter(review.template(records.subject(item(first)))['points'])): answers['points']['what_it_does']}
        made = review.build(records.subject(item(first)), answers, now='2026-12-29T10:00:00Z')
        self.assertTrue(records.intact(made))
        self.assertIsInstance(sheet.build(item(first), [made], sheet.place(str(self.db), first)), dict)
        same = sheet.verify(made, item(first), sheet.place(str(self.db), first))
        put(self.root, 'avisos/hooks/hooks.json', {'hooks': hook('otra')})
        self.bring()
        second = next(v['id'] for v in exchange.versions(str(self.db), first)['versions'] if v['id'] != first)
        self.assertNotEqual(sheet.verify(made, item(second), sheet.place(str(self.db), second)), same)


class ByMCP(Case):
    def test_an_agent_asks_the_real_server_for_a_kind(self):
        for path, doc in GOOD.items():
            put(self.root, path, doc)
        put(self.root, 'habil/SKILL.md', SKILL)
        put(self.root, 'orden/.claude/commands/lista.md', 'Lista lo que falta.\n')
        db = self.root.parent / 'l.sqlite'
        library.create(db)
        with contextlib.closing(library.open_for_write(db)) as c:
            si.apply(c, si.scan(self.root, 'c'))
        temp = self.root.parent / 'temp'
        temp.mkdir()
        env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ} | {'TEMP': str(temp), 'TMP': str(temp), 'MCL_DB': str(db)}
        server = subprocess.Popen([sys.executable, '-I', '-B', str(ROOT / 'mcl_mcp' / 'run.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
        limit = threading.Timer(60, server.kill)
        limit.start()
        try:
            def ask(n, name, **args):
                server.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': n, 'method': 'tools/call', 'params': {'name': name, 'arguments': args, '_meta': {
                    'io.modelcontextprotocol/protocolVersion': '2026-07-28', 'io.modelcontextprotocol/clientCapabilities': {}}}}).encode() + b'\n')
                server.stdin.flush()
                got = json.loads(server.stdout.readline())
                self.assertIn('structuredContent', got.get('result', {}), got)
                return got['result']['structuredContent']
            count = {k: len(ask(n, 'mcl_search', kinds=[k])['items']) for n, k in enumerate(('skill', 'mcp_server', 'plugin', 'hook', 'lsp_server', 'command'), 1)}
            both = ask(9, 'mcl_search', kinds=['plugin', 'hook'])['items']
            card = ask(10, 'mcl_get_observation', id=next(i['id'] for i in both if i['kind'] == 'hook'))
        finally:
            server.communicate(timeout=20)
            limit.cancel()
        self.assertEqual(count, {'skill': 1, 'mcp_server': 3, 'plugin': 1, 'hook': 1, 'lsp_server': 1, 'command': 1})
        self.assertEqual(sorted(i['kind'] for i in both), ['hook', 'plugin'])
        self.assertIn('static:acts_on_events', json.dumps(card))


class OnlySkills(Case):
    def test_a_folder_of_skills_gives_the_plan_and_the_identifiers_of_before(self):
        """The two numbers are the ones of the candidate e6c254a for this same folder, when MCL only knew skills."""
        for path, what in {'uno/SKILL.md': SKILL, 'uno/scripts/a.py': 'print(1)\n', 'dos/dentro/SKILL.md': SKILL.replace('buena', 'otra').replace('license: MIT\n', ''), 'sin/skill.md': SKILL, 'tres/SKILL.md': '---\nroto', 'tres/lee.json': '{}', 'x.zip': 'x'}.items():
            put(self.root, path, what)
        got = si.scan(self.root, 'c')
        self.assertEqual(([a['source_id'] for a in got['accepted']], got['plan_sha256']), (['L-6ffcefdfb59ef8e5b68473a1', 'L-3b402ae5a7f488f75bf8165a'], 'ef2a4fa79adc596b4f73ec335b12d95d' 'c39a1dd72e154fc7a301c9a9ece3f3b6'))
        self.assertFalse(any('kind' in a or 'declares' in a for a in got['accepted']))


if __name__ == '__main__':
    unittest.main()
