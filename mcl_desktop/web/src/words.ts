// What the codes of MCL mean for a person. A code that is not here is shown as it is: it is never guessed. Owner: explore.
import type { Route } from './page.js'
import type { Book, Foreign } from './types.js'

export const plural = (n: number, one: string, many: string) => `${n.toLocaleString('es-MX')} ${n === 1 ? one : many}`
/** A version is a word of its author. One that does not look like a version, `revisado-por-MCL`, goes between quotes: it is not something that MCL says. */
export const declared = (ref: string | null | undefined) => !ref ? null : /^v?\d+(\.\d+){0,3}([-+.]?(alpha|beta|rc|dev|pre|post)[-.]?\d*)?$|^[0-9a-f]{7,64}$/i.test(ref) ? ref : `«${ref}»`
export const version = (ref: string | null) => ref ? `versión ${declared(ref)}` : 'sin versión declarada'
export const nameOf = (b: Book) => b.untrusted.name || 'Sin nombre'
/** What a capability is: the kinds that MCL imports, in the order of a list. The first one is the commonest. */
export const KINDS: Record<string, string> = { skill: 'Skill', mcp_server: 'Servidor MCP', plugin: 'Plugin', hook: 'Hook', lsp_server: 'Servidor de lenguaje', command: 'Comando' }
export const kindOf = (b: { kind: string | null }) => KINDS[b.kind ?? ''] ?? (b.kind || 'Tipo desconocido')
/** What each kind is, for somebody who never used one. */
export const MEANS: Record<string, string> = {
  skill: 'Instrucciones que un agente lee cuando una tarea las necesita. Puede traer otros archivos.',
  mcp_server: 'Un programa de tu equipo o un servicio de internet que le ofrece herramientas y datos a un agente.',
  plugin: 'Un paquete que se instala de una vez y puede traer varias piezas: skills, comandos, hooks o servidores.',
  hook: 'Algo que pasa solo, sin que nadie lo pida, cuando ocurre un momento determinado en la sesión de un agente.',
  lsp_server: 'Un programa que conoce un lenguaje de programación y le señala a un agente los errores y las definiciones de tu código.',
  command: 'Una petición ya escrita que una persona lanza por su nombre, después de una barra.',
}
export const audit = (code: string) => code === 'NOT_CHECKED' ? 'Sin revisar' : code

export function day(iso: string | null): string {
  if (!iso) return 'fecha no disponible'
  return new Date(iso).toLocaleDateString('es-MX', { day: 'numeric', month: 'long', year: 'numeric' })
}
/** A day without its hour, `2026-12-31`. It is told as it was written: put on the clock of this computer it could be the day before or the one after. */
export const onlyDay = (date: string) => new Date(date + 'T00:00:00Z').toLocaleDateString('es-MX', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
/** The button that goes back to `r`. */
export function backTo(r: Route): string {
  if (r.view === 'explore') return r.tab === 'compare' ? 'Volver a la comparación' : r.query ? 'Volver a los resultados' : 'Volver a Explorar'
  return ({ home: 'Volver a Inicio', campus: 'Volver a la sala', collection: 'Volver a la colección', projects: r.id ? 'Volver al proyecto' : 'Volver a Proyectos', evidence: 'Volver a Evidencia', community: 'Volver a Comunidad',
    settings: 'Volver a Ajustes', help: 'Volver a Ayuda', card: 'Volver a la ficha anterior' } as Record<string, string>)[r.view]
}

export const UNCERTAIN: Record<string, string> = {
  CATALOG_VALUE_NONSTANDARD: 'Algún dato del catálogo no tiene la forma esperada.',
  DECLARED_RISK_SIGNALS: 'El importador encontró en su archivo señales que conviene leer con cuidado.',
  DOMAIN_UNCLASSIFIED: 'No está clasificada por tema.',
  EVIDENCE_DECLARED_MULTIPLE: 'Declara varios niveles de evidencia a la vez.',
  EVIDENCE_DECLARED_NONSTANDARD: 'Su nivel de evidencia declarado no es reconocible.',
  EVIDENCE_DECLARED_UNKNOWN: 'Su fuente declara que no conoce la evidencia.',
  EVIDENCE_LEVEL_UNKNOWN: 'La biblioteca no dice si alguien evaluó cómo funciona.',
  LICENSE_NOASSERTION: 'Su fuente no afirma nada sobre la licencia.',
  LICENSE_NOT_CHECKED: 'Nadie ha comprobado su licencia.',
  LICENSE_UNKNOWN: 'No se conoce su licencia.',
  NO_LOCATION_UNDER_RULE: 'No se conoce una dirección pública verificable.',
  PATH_EXISTENCE_NOT_CONFIRMED: 'No se ha confirmado que su archivo exista en el origen.',
  VERSION_NOT_PINNED: 'La versión la declara su autor; no está fijada a un commit.',
  VERSION_UNKNOWN: 'No declara versión.',
}
export const CHANGED: Record<string, string> = { content: 'contenido', declared_ref: 'versión declarada', description: 'descripción', license: 'licencia', name: 'nombre', signals: 'señales' }
export const HASHES: Record<string, string> = { 'local-package-sha256-v1': 'Paquete completo', 'local-skill-md-sha256': 'Archivo SKILL.md', 'local-manifest-sha256': 'Archivo principal' }
/** What the manifest of something that is not a skill says that it would do or ask for: MANIFEST_SIGNALS of the importer. They are read in its fields, not looked for in its words. */
export const WOULD: Record<string, string> = {
  'static:program_declared': 'Ejecuta un programa en el equipo de quien la usa.',
  'static:remote_address_declared': 'Se conecta a una dirección.',
  'static:secret_requested': 'Pide una clave, una contraseña u otro dato secreto.',
  'static:secret_value_written': 'Lleva escrito el valor de una clave: quien tenga el archivo puede leerlo. MCL tapa lo que reconoce como clave, pero puede no reconocer alguna.',
  'static:acts_on_events': 'Actúa sola cuando pasa algo en la sesión de un agente, sin que nadie se lo pida.',
}
/** What the importer (static:...) and the engine saw in a text. They look for words: they may be wrong, and seeing none proves nothing. */
export const SIGNALS: Record<string, string> = {
  'static:allowed_tools_declared': 'Declara qué herramientas quiere usar.',
  'static:archives_present_not_extracted': 'Trae archivos comprimidos. No se abrieron.',
  'static:binaries_present': 'Trae archivos binarios.',
  'static:credentials_mentioned': 'Menciona claves, contraseñas o datos secretos.',
  'static:destructive_command': 'Contiene una orden que borra archivos o discos.',
  'static:encoded_command': 'Contiene una orden escrita en clave.',
  'static:hidden_unicode': 'Tiene caracteres que no se ven.',
  'static:hooks_mentioned': 'Menciona la configuración o los ganchos de un agente.',
  'static:link_in_package_not_followed': 'Trae enlaces a otras carpetas. No se siguieron.',
  'static:network_url': 'Menciona direcciones de internet.',
  'static:prompt_injection_phrase': 'Contiene una frase que intenta cambiar las instrucciones de un agente.',
  'static:scripts_present': 'Trae programas.',
  'static:shell_pipe_to_interpreter': 'Contiene una orden que descarga algo y lo ejecuta.',
  control_characters: 'Tiene caracteres de control.',
  destructive_command: 'Contiene una orden que borra archivos o discos.',
  hidden_unicode: 'Tiene caracteres que no se ven.',
  instruction_override: 'Pide que se ignoren otras instrucciones.',
  pipe_to_shell: 'Contiene una orden que descarga algo y lo ejecuta.',
  role_markup: 'Imita las marcas de una conversación con un agente.',
  secret_request: 'Menciona claves, contraseñas o datos secretos.',
  system_prompt_reference: 'Menciona las instrucciones internas de un agente.',
  ...WOULD,
}
/** What a manifest declares, by its code: DECLARES of the importer. The library keeps the codes; the texts behind them are only in the folder. */
export const DECLARES: Record<string, string> = {
  claude_code_version: 'Pide una versión de Claude Code.',
  claude_desktop_version: 'Pide una versión de Claude Desktop.',
  contains_agents: 'Trae agentes.',
  contains_commands: 'Trae comandos.',
  contains_hooks: 'Trae hooks.',
  contains_lsp_servers: 'Trae servidores de lenguaje.',
  contains_mcp_servers: 'Trae servidores MCP.',
  contains_monitors: 'Trae órdenes que corren solas, de fondo, mientras se usa.',
  contains_output_styles: 'Trae estilos de respuesta.',
  contains_programs: 'Trae programas.',
  contains_skills: 'Trae skills.',
  contains_workflows: 'Trae flujos de trabajo.',
  depends_on_others: 'Necesita otros plugins.',
  description_only: 'Solo describe: lo que se ejecuta está en otra parte, y MCL no lo vio.',
  parts_not_read: 'Dice que trae algo más en un lugar que MCL no pudo leer. No se sabe qué es.',
  platform_linux: 'Dice que funciona en Linux.',
  platform_macos: 'Dice que funciona en macOS.',
  platform_windows: 'Dice que funciona en Windows.',
  runtime_container: 'Necesita un programa de contenedores, como Docker.',
  runtime_dotnet: 'Necesita .NET.',
  runtime_node: 'Necesita Node.js.',
  runtime_python: 'Necesita Python.',
  settings_requested: 'Pide datos de configuración.',
}
/** The signals of one record in words, each one once. A code that is not of MCL was written by somebody else, and is shown as it is. */
export const signalsOf = (u: Foreign) => [...new Set([...(u.risk_declared_signals ?? []), ...u.injection_signals].map(c => SIGNALS[c] ?? c))]
/** Why the text of the main file, or what it declares, is not shown. */
export const NO_TEXT: Record<string, string> = {
  CHANGED: 'El archivo que hay ahora en la carpeta de origen no es el que se importó: su huella es otra.',
  NOT_HERE: 'El archivo original ya no está en la carpeta de donde se importó.',
  NOT_UTF8: 'El archivo original no es texto en UTF-8.',
  NO_DIGEST: 'La biblioteca no tiene la huella de este archivo, así que no hay con qué comprobarlo.',
  NOT_A_SKILL: 'Solo las skills tienen un texto que leer aquí.',
  OUTSIDE: 'La ruta registrada sale de la carpeta de donde se importó, o pasa por un enlace. MCL no la sigue.',
  PACKAGE_CHANGED: 'Algún archivo de su carpeta de origen cambió desde que se importó: su huella ya es otra.',
  TOO_LARGE: 'El archivo original es demasiado grande para mostrarlo aquí.',
  UNREADABLE: 'No se pudo leer el archivo original.',
}

export function trouble(code: string): string {
  switch (code) {
    case 'NO_HOST': return 'Esta página se abrió fuera de MCL. Ábrela desde la aplicación.'
    case 'BRIDGE_DOWN': return 'MCL dejó de responder y tiene que empezar otra vez. Si en esta ventana creaste proyectos, tomaste decisiones o preparaste aportes, se perdieron. Los archivos de tu equipo no cambiaron.'
    case 'TIMEOUT': return 'MCL tardó demasiado en responder.'
    case 'CURSOR_STALE': return 'La biblioteca cambió mientras veías la lista.'
    case 'UNAVAILABLE': return 'La biblioteca está ocupada o no se puede abrir. Inténtalo otra vez.'
    case 'TOO_LARGE': return 'La respuesta es demasiado larga para mostrarla aquí.'
    case 'NOT_FOUND': return 'Ese registro no está en la biblioteca.'
    case 'INVALID_ARGUMENT': case 'BAD_REQUEST': return 'La biblioteca no acepta esa consulta. Prueba con menos palabras.'
    default: return 'MCL no pudo responder.'
  }
}
