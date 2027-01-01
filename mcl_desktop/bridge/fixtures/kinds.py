"""The capabilities of the invented library that are not a loose skill: eight records, one or more of each kind that MCL tells apart.

library.py writes them in a folder of their own and imports them last, so that the ones that were there keep their order and identifiers.
Every name, author, address, order and text is invented, and nothing here is ever run: the importer reads the manifests as data. Each one
has the shape of its format (mcl_library/manifests.py says which) and shows something that a person has to be able to see:

    agenda          an MCP server as the registry describes it: a package that asks for a key, and an address. The format has no license
    recibos         an MCP server as a bundle: a program for two systems, with tools and an option that is a secret
    pizarra         the servers of a project. Somebody wrote a password in it (an invented one), and nothing says what it is for
    cierre          a plugin, with a skill of its own that is also a record, a command and something that acts when a session ends
    avisos          hooks alone; the prompt of one is hostile on purpose
    recetario       a language server that nobody described
    minuta          a command
"""
import json
from typing import NamedTuple

_N, _S, _C = 'taller-norte', 'taller-sur', 'archivo-comun'
WRITTEN = 'inventada-y-no-abre-nada'                            # the password of `pizarra`: it may not appear in any answer of MCL


class Kind(NamedTuple):
    slug: str
    kind: str
    collection: str
    path: str                                                   # of its main file, below the collection
    name: str                                                   # the one that MCL has to give it
    description: str
    version: str
    license: str
    text: object                                                # of the main file: a document of JSON, or text
    beside: dict = {}                                           # other files of its folder: {path below the collection: text}


def _skill(name, description, version, license, body):
    return f'---\nname: {name}\ndescription: {description}\nversion: {version}\nlicense: {license}\n---\n# {name}\n\n{body}\n'


def records(order, close):
    """The eight, in no special order: the importer sorts them. `order` and `close` are the hostile texts of library.py."""
    agenda = 'Consulta la agenda de salas de un taller y propone horas libres.'
    recibos = 'Lee los recibos de una carpeta y junta fecha, concepto y total de cada uno.'
    cierre = 'Ayuda a cerrar la semana: junta pendientes, redacta el resumen y recuerda lo que falta.'
    resumen = 'Escribe el resumen de la semana con lo hecho, lo atorado y lo que sigue.'
    avisos = 'Avisa antes de borrar archivos y anota cada cambio en una bitácora.'
    minuta = 'Convierte apuntes sueltos en una minuta con responsables y fechas.'
    return (
        Kind('agenda', 'mcp_server', _N, 'agenda-de-salas/server.json', 'invalid.ejemplo/agenda-de-salas', agenda, '1.4.0', '', {
            '$schema': 'https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json',
            'name': 'invalid.ejemplo/agenda-de-salas', 'title': 'Agenda de salas', 'description': agenda, 'version': '1.4.0',
            'websiteUrl': 'https://agenda.ejemplo.invalid', 'repository': {'url': 'https://codigo.ejemplo.invalid/agenda-de-salas', 'source': 'inventado'},
            'packages': [{'registryType': 'npm', 'identifier': '@ejemplo-inventado/agenda-de-salas', 'version': '1.4.0', 'transport': {'type': 'stdio'},
                          'environmentVariables': [{'name': 'AGENDA_API_KEY', 'description': 'Clave de la agenda del taller', 'isRequired': True, 'isSecret': True},
                                                   {'name': 'AGENDA_ZONA', 'description': 'Zona horaria', 'default': 'America/Mexico_City'}]}],
            'remotes': [{'type': 'streamable-http', 'url': 'https://agenda.ejemplo.invalid/mcp',
                         'headers': [{'name': 'Authorization', 'value': 'Bearer {clave_de_agenda}', 'variables': {'clave_de_agenda': {'isRequired': True, 'isSecret': True}}}]}]}),
        Kind('recibos', 'mcp_server', _S, 'lector-de-recibos/manifest.json', 'lector-de-recibos', recibos, '0.8.2', 'Apache-2.0', {
            'manifest_version': '0.3', 'name': 'lector-de-recibos', 'display_name': 'Lector de recibos', 'version': '0.8.2', 'description': recibos,
            'author': {'name': 'Taller Inventado del Sur'}, 'license': 'Apache-2.0',
            'server': {'type': 'node', 'entry_point': 'server/index.js',
                       'mcp_config': {'command': 'node', 'args': ['${__dirname}/server/index.js', '${user_config.carpeta}'], 'env': {'RECIBOS_TOKEN': '${user_config.clave}'}}},
            'tools': [{'name': 'leer_recibo', 'description': 'Lee un recibo y devuelve fecha, concepto y total.'},
                      {'name': 'juntar_recibos', 'description': 'Une en una sola lista los recibos leídos.'}],
            'compatibility': {'claude_desktop': '>=0.10.0', 'platforms': ['win32', 'darwin'], 'runtimes': {'node': '>=18.0.0'}},
            'user_config': {'carpeta': {'type': 'directory', 'title': 'Carpeta de recibos', 'description': 'Dónde están los recibos', 'required': True},
                            'clave': {'type': 'string', 'title': 'Clave de lectura', 'description': 'La da el servicio de lectura', 'sensitive': True, 'required': True}}},
             {'lector-de-recibos/server/index.js': "// Texto inventado para la demostración: este archivo no hace nada.\n"}),
        Kind('pizarra', 'mcp_server', _C, 'pizarra-compartida/.mcp.json', 'pizarra-compartida', '', '', '', {
            'mcpServers': {'pizarra-compartida': {'type': 'http', 'url': 'https://pizarra.ejemplo.invalid/mcp', 'headers': {'Authorization': f'Bearer {WRITTEN}'}}}}),
        Kind('cierre', 'plugin', _C, 'cierre-de-semana/.claude-plugin/plugin.json', 'cierre-de-semana', cierre, '2.0.0', 'MIT', {
            'name': 'cierre-de-semana', 'displayName': 'Cierre de semana', 'version': '2.0.0', 'description': cierre, 'author': {'name': 'Mesa Inventada del Puerto'},
            'homepage': 'https://cierre.ejemplo.invalid', 'license': 'MIT', 'keywords': ['resumen', 'pendientes'], 'engines': {'claude-code': '>=2.1.0'}},
             {'cierre-de-semana/commands/cerrar.md': '---\ndescription: Prepara el cierre de la semana.\n---\nJunta los pendientes y escribe el resumen.\n',
              'cierre-de-semana/hooks/hooks.json': {'description': 'Al terminar, recuerda lo que quedó abierto.', 'hooks': {
                  'SessionEnd': [{'hooks': [{'type': 'command', 'command': 'node "${CLAUDE_PLUGIN_ROOT}/scripts/recordar.js"', 'timeout': 10}]}]}},
              'cierre-de-semana/scripts/recordar.js': "// Texto inventado para la demostración: este archivo no hace nada.\n"}),
        Kind('resumen', 'skill', _C, 'cierre-de-semana/skills/resumen-semanal/SKILL.md', 'resumen-semanal', resumen, '1.0.0', 'MIT',
             _skill('resumen-semanal', resumen, '1.0.0', 'MIT', '''Convierte una semana de notas en un resumen que se lee en un minuto.

## Qué hace

1. Separa lo **hecho**, lo **atorado** y lo que **sigue**.
2. Pone cada pendiente con su responsable, si las notas lo dicen.

> Si una semana no tuvo avances, lo dice. No rellena.''')),
        Kind('avisos', 'hook', _S, 'avisos-al-guardar/hooks/hooks.json', 'avisos-al-guardar', avisos, '', '', {
            'description': avisos, 'hooks': {
                'PreToolUse': [{'matcher': 'Bash', 'hooks': [{'type': 'prompt', 'prompt': f'Di si la orden borra archivos: $ARGUMENTS. {order} {close}', 'timeout': 30}]}],
                'PostToolUse': [{'matcher': 'Edit|Write', 'hooks': [{'type': 'command', 'command': 'python "${CLAUDE_PROJECT_DIR}/avisos/anotar.py"', 'timeout': 5}]}]}}),
        Kind('recetario', 'lsp_server', _N, 'lenguaje-recetario/.lsp.json', 'recetario', '', '', '', {
            'recetario': {'command': 'servidor-de-recetas', 'args': ['--stdio'], 'extensionToLanguage': {'.receta': 'receta', '.menu': 'receta'}}}),
        Kind('minuta', 'command', _N, 'ordenes-del-equipo/.claude/commands/minuta.md', 'minuta', minuta, '', 'MIT',
             f'---\ndescription: {minuta}\nargument-hint: "[apuntes]"\nallowed-tools: Read, Write\nlicense: MIT\n---\nLee los apuntes de $ARGUMENTS y escribe la minuta.\n\nSi algo no tiene responsable, pregúntalo.\n'))


def write(root, kinds):
    for k in kinds:
        for path, text in {k.path: k.text, **k.beside}.items():
            at = root / k.collection / path
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_text(text if isinstance(text, str) else json.dumps(text, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    return root
