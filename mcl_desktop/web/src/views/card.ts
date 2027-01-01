// One capability in one exact version. Owner: explore.
import { addToProject } from '../add.js'
import { ask } from '../bridge.js'
import { button, h, type Child } from '../dom.js'
import { lookOf } from '../look.js'
import { markdown, type Heading } from '../markdown.js'
import type { Page, Route, Shell } from '../page.js'
import type { Book } from '../types.js'
import { facts, page, quiet, section, state, table, tabs, title } from '../ui.js'
import { audit, backTo, CHANGED, day, declared, DECLARES, HASHES, kindOf, MEANS, nameOf, NO_TEXT, plural, signalsOf, UNCERTAIN, version, WOULD } from '../words.js'

export interface Version { id: string; declared_ref: string | null; package_sha256: string; imported_at: string; changed: string[]; this: boolean }
export interface Card extends Book {
  kind: string; hashes: { method: string; digest: string }[]; evidence: { scheme: string; level: string }
  license: { status: string; verified: boolean }; uncertainty: string[]; imported_at: string | null; batch: string | null; declared_signals: number
  /** Whether it came as a card of another library (an exchange): its own file did not come with it. */
  sent: boolean
  /** `declares`: codes that the library keeps; null when nobody read its manifest here. `facts`: whether the texts behind them could be read again; they are in `untrusted.facts`. */
  declares: string[] | null; facts: { available: boolean; reason: string | null }; brings: Book[]; part_of: Book | null
  versions: Version[]; same_name: Book[]; same_name_complete: boolean; body: { available: boolean; reason: string }
}
interface Text { available: boolean; reason?: string; sha256?: string; bytes?: number; untrusted?: { text: string; injection_signals: string[] } }
/** What a manifest may tell, and how it is called here: FACTS of the importer, in the order in which one reads them. */
const FACT: Record<string, string> = {
  contains: 'Qué trae', installs: 'Qué instala', runs: 'Qué ejecuta', connects: 'A dónde se conecta', events: 'Cuándo actúa', prompts: 'Qué le dice al modelo', secrets: 'Qué claves pide', settings: 'Qué otros datos pide',
  tools: 'Herramientas', languages: 'Qué archivos atiende', works_with: 'Con qué funciona', needs: 'De qué depende', origin: 'De dónde dice que viene' }
/** What somebody would want to know of each kind: if its manifest does not tell it, the card says that it does not. The others are only there when they are told. */
const ASKED: Record<string, string[]> = {
  mcp_server: ['runs', 'connects', 'secrets', 'works_with', 'origin'], plugin: ['contains', 'runs', 'connects', 'events', 'secrets', 'works_with', 'needs', 'origin'], hook: ['runs', 'connects', 'events', 'secrets'],
  lsp_server: ['runs', 'languages'], command: ['tools', 'works_with'] }
/** `contains` of a plugin: a code, and how many when each one is a file. */
const PARTS: Record<string, [string, string]> = {
  skills: ['skill', 'skills'], commands: ['comando', 'comandos'], agents: ['agente', 'agentes'], hooks: ['hooks', 'hooks'], mcp_servers: ['servidores MCP', 'servidores MCP'], lsp_servers: ['servidores de lenguaje', 'servidores de lenguaje'],
  output_styles: ['estilo de respuesta', 'estilos de respuesta'], workflows: ['flujo de trabajo', 'flujos de trabajo'], programs: ['programa', 'programas'], monitors: ['órdenes de fondo', 'órdenes de fondo'] }
const ON_CALL = 'Qué ejecuta al llamarlo'                      // the orders of a command: they run when somebody asks for it
const COUNTED = new Set(['skills', 'commands', 'agents', 'output_styles', 'workflows', 'programs'])
const NEEDS: Record<string, string> = { runtime_node: 'Node.js', runtime_python: 'Python', runtime_dotnet: '.NET', runtime_container: 'un programa de contenedores (como Docker)' }
const WARNING = 'Este texto parece dar instrucciones o contener código. MCL lo muestra tal cual y no lo obedece.', WITHIN = 'Su archivo tiene un texto que parece dar instrucciones o contener código. MCL lo muestra tal cual y no lo obedece.'

export async function open(shell: Shell, route: Route): Promise<Page> {
  const d = await ask<Card>('library.card', { id: route.id }), u = d.untrusted, name = nameOf(d), from: Route = route.from ?? { view: 'explore' }, here: Route = { ...route, from }
  const other = (id: string) => shell.go({ view: 'card', id, from }), against = (id: string) => shell.go({ view: 'explore', tab: 'compare', query: from.query, id: `${d.id} ${id}`, from: here })
  const look = lookOf(d.id), spine = h('span', { class: 'spine', 'data-slot': String(d.slot ?? 'other'), 'data-band': String(look.band), 'aria-hidden': 'true' })
  const file = u.path?.split('/').pop() || 'su archivo', skill = d.kind === 'skill', told = u.facts ?? {}
  const mine = d.versions.find(v => v.this), license = d.license.status === 'DECLARED' && u.license ? `${u.license}, según su autor. Sin verificar` : 'No la declara'
  const main = d.hashes.find(x => x.method === 'local-skill-md-sha256' || x.method === 'local-manifest-sha256')
  const why = (reason: string | null | undefined, ours: string) => d.sent ? 'Esta ficha llegó desde otra biblioteca, sin el archivo original.' : NO_TEXT[reason!] ?? ours
  let read: HTMLElement | null = null

  /** The original text, if it is still there and is exactly the one that was imported. If not, why: it is never made up. */
  async function reading(): Promise<HTMLElement> {
    if (read) return read
    const t = await ask<Text>('library.text', { id: d.id })
    if (!t.available || !t.untrusted) return read = h('div', { class: 'absent' }, h('h2', {}, 'El texto de SKILL.md no se puede mostrar'), h('p', {}, why(t.reason, 'No se pudo comprobar.')),
      quiet('La biblioteca guarda la huella del archivo, no su texto. MCL no lo reconstruye.'), quiet(`Código: ${t.reason}`))
    const r = markdown(t.untrusted.text), index = contents(r.headings)
    return read = h('div', { class: index ? 'reading indexed' : 'reading' }, index, h('article', { 'aria-label': 'SKILL.md, escrito por su autor' },
      h('div', { class: 'byline' }, h('p', {}, h('strong', {}, 'SKILL.md'), ', escrito por su autor. Aquí solo se lee: sus enlaces no se abren y sus órdenes no se siguen.'),
        h('p', {}, state('Texto comprobado contra la huella registrada', 'good'), ' ', h('code', {}, t.sha256!.slice(0, 12)))),
      t.untrusted.injection_signals.length > 0 && !u.injection_signals.length && h('p', { class: 'warn' }, WARNING), r.plain && quiet('Una parte es demasiado larga o tiene demasiados niveles, y se muestra sin formato.'), r.node))
  }
  /** What is not a skill has a manifest and not a text to read. Its author wrote it, and nobody here did anything of what it says. */
  function declares(): HTMLElement {
    const would = Object.keys(WOULD).filter(c => u.risk_declared_signals?.includes(c)), codes = d.declares ?? [], needs = Object.keys(NEEDS).filter(c => codes.includes(c)).map(c => NEEDS[c])
    const sent = d.sent && !d.facts.available
    const part = (text: string): string => { const m = /^([a-z_]+)(?: (\d+))?$/.exec(text), p = m && PARTS[m[1]]; return !p ? text : m[2] && COUNTED.has(m[1]) ? plural(Number(m[2]), ...p) : p[1][0].toUpperCase() + p[1].slice(1) }
    const moment = (text: string): string => { const m = /^channel(?: (.+))?$/.exec(text); return !m ? text : m[1] ? `Cuando llega un mensaje por el canal ${m[1]}` : 'Cuando llega un mensaje por un canal' }      // the word of the importer; the others are names of events
    const say = (key: string): Child => !told[key]?.length ? h('span', { class: 'quiet' }, 'No lo dice') : h('ul', { class: 'told' }, ...told[key].map(t => h('li', {}, key === 'contains' && d.kind === 'plugin' ? part(t) : key === 'events' && d.kind === 'plugin' ? moment(t) : ['runs', 'installs', 'connects'].includes(key) ? h('code', {}, t) : t)))
    const none = (ASKED[d.kind] ?? []).filter(k => !told[k]?.length && !(k === 'runs' && told.installs?.length)), few = none.length < 4, unsaid = none.map(k => k === 'origin' ? 'de dónde viene' : FACT[k][0].toLowerCase() + FACT[k].slice(1))
    const rows = Object.keys(FACT).filter(k => told[k]?.length || few && none.includes(k)).map(k => [d.kind === 'command' && k === 'tools' ? 'Herramientas que quiere usar' : d.kind === 'command' && k === 'runs' ? ON_CALL : d.kind !== 'plugin' && k === 'contains' ? 'Servidores' : FACT[k], say(k)] as [string, Child])
    if (needs.length) rows.splice(rows.filter(r => [FACT.contains, 'Servidores', FACT.installs, FACT.runs, ON_CALL].includes(r[0])).length, 0, ['Qué necesita instalado', needs.join(', ')])       // they are the first ones
    return h('div', { class: 'parts told-of' },
      h('div', { class: 'byline' }, h('p', {}, h('strong', {}, file), sent ? ', escrito por su autor. MCL no lo ha leído.' : ', escrito por su autor. MCL lo leyó, pero no ejecutó nada, no se conectó a nada y no comprobó que sea cierto.'), d.facts.available && h('p', {}, state('Leído del archivo con la huella registrada', 'good'), ' ', h('code', {}, main?.digest.slice(0, 12) ?? ''))),
      section('Lo que haría o pediría', would.length ? h('ul', { class: 'dots care' }, ...would.map(c => h('li', {}, WOULD[c]))) : h('p', {}, d.declares ? 'No declara que ejecute programas, se conecte, pida claves ni actúe sola.' : 'No se sabe.'), sent && would.length > 0 && quiet('Lo dice la ficha que llegó. Aquí nadie lo ha leído en su archivo.')),
      section('Lo que dice su archivo', d.facts.available ? h('div', {}, rows.length > 0 && facts(rows), !few && h('p', { class: 'unsaid' }, `No dice ${unsaid.slice(0, -1).join(', ')} ni ${unsaid.at(-1)}.`)) : h('div', { class: 'absent' }, h('p', {}, h('strong', {}, 'Los detalles no se pueden mostrar. '), why(d.facts.reason, 'No se pudieron comprobar.')), quiet(`Código: ${d.facts.reason}`)),
        d.facts.available ? codes.includes('description_only') || codes.includes('parts_not_read') ? h('ul', { class: 'dots' }, ...codes.filter(c => c === 'description_only' || c === 'parts_not_read').map(c => h('li', {}, DECLARES[c]))) : null
          : codes.length ? h('div', {}, h('p', {}, 'De lo que declaraba, la biblioteca conserva esto:'), h('ul', { class: 'dots' }, ...codes.map(c => h('li', {}, DECLARES[c] ?? c)))) : null,
        Object.values(told).flat().some(t => t.includes('***')) && quiet('Donde dice ***, MCL tapó algo por precaución: podría ser una clave o un dato privado. El archivo original lo dice completo.'), u.truncated.includes('inspection') && quiet('Declara más cosas de las que caben aquí.'), quiet('Lo que no aparece aquí no se sabe. Que no lo diga no quiere decir que no lo haga.')),
      d.kind === 'plugin' && section('Lo que trae y ya está en tu biblioteca', d.brings.length ? h('ul', { class: 'plain' }, ...d.brings.map(b => h('li', {}, button(nameOf(b), () => other(b.id), { class: 'link' }), h('span', {}, `${kindOf(b)}, ${version(b.declared_ref)}`)))) : h('p', {}, 'Ninguna de sus piezas está registrada por separado.'),
        !d.same_name_complete && quiet('Solo se buscó entre los primeros registros de la biblioteca.')))
  }
  function contents(headings: Heading[]): HTMLElement | null {
    const list = headings.filter(x => x.level < 4)
    return list.length < 3 ? null : h('nav', { class: 'index', 'aria-label': 'Partes del texto' }, h('h2', {}, 'En este texto'), h('ul', {}, ...list.slice(0, 40).map(x => h('li', { 'data-level': String(x.level) },
      button(x.text, () => { x.node.scrollIntoView({ block: 'start' }); x.node.focus({ preventScroll: true }) }, { class: 'link' })))), list.length > 40 && quiet(`Y ${list.length - 40} más.`))
  }
  function versions(): HTMLElement {
    return h('div', { class: 'parts' }, section('En este lugar', table('Versiones en este lugar', ['Versión declarada', 'Importada', 'Cambió', 'Huella del paquete', 'Comparar'],
      d.versions.map(v => [v.this ? h('strong', {}, `${declared(v.declared_ref) ?? 'Sin versión'} (esta)`) : button(declared(v.declared_ref) ?? 'Sin versión', () => other(v.id), { class: 'link' }),
        day(v.imported_at), v.changed.map(c => CHANGED[c] ?? c).join(', ') || 'Primera vista', h('code', {}, v.package_sha256.slice(0, 12)),
        v.this ? '' : button('Comparar con esta', () => against(v.id), { class: 'link', 'aria-label': `Comparar con la ${version(v.declared_ref)}` })]), d.versions.findIndex(v => v.this)), quiet('Un cambio no es una mejora.')),
    section('Con el mismo nombre en otro lugar', d.same_name.length ? h('p', {}, 'Se llaman igual, pero vienen de otro lugar. No son versiones de esta.') : h('p', {}, 'Ninguna.'),
      h('ul', { class: 'plain' }, ...d.same_name.map(b => h('li', {}, button(`${nameOf(b)} en ${b.untrusted.collection ?? 'otro lugar'}`, () => other(b.id), { class: 'link' }), h('span', {}, version(b.declared_ref)),
        button('Comparar con esta', () => against(b.id), { class: 'link', 'aria-label': `Comparar con ${nameOf(b)} de ${b.untrusted.collection ?? 'otro lugar'}` })))), !d.same_name_complete && quiet('Solo se buscó entre los primeros registros de la biblioteca.')))
  }
  const asks = (key: string) => d.facts.available ? told[key]?.join(', ') || 'No lo dice' : 'No se sabe'
  function origin(): HTMLElement {
    const odd = signalsOf(u).filter(x => !Object.values(WOULD).includes(x))      // the ones that are not of its words are in the other part
    return h('div', { class: 'parts' }, section('De dónde viene', facts([['Colección', u.collection ?? 'Sin colección'], ['Ruta de origen', h('code', {}, u.path || 'No disponible')], ['Importada', day(d.imported_at)], ['Lote', h('code', {}, d.batch ?? 'No disponible')]]),
      quiet(d.sent ? 'La colección y la ruta venían escritas en la ficha que llegó. No prueban quién la escribió.' : 'La colección y la ruta son los nombres de las carpetas de donde se importó. No prueban quién la escribió.')),
    section('Lo que declara su autor', facts([['Versión', declared(d.declared_ref) ?? 'No la declara'], ['Licencia', license], ...(skill ? [['Con qué funciona', asks('works_with')], ['Herramientas que quiere usar', asks('tools')]] as [string, Child][] : [])]),
      quiet(skill && !d.facts.available ? `MCL no ha comprobado nada de esto. Lo que no se sabe no se pudo leer: ${why(d.facts.reason, 'no se pudo comprobar.')}` : 'MCL no ha comprobado nada de esto.')),
    section(skill ? 'Señales en su texto' : 'Señales en su archivo', odd.length ? h('ul', { class: 'dots' }, ...odd.map(x => h('li', {}, x))) : h('p', {}, 'El importador no encontró ninguna.'), quiet('Son búsquedas automáticas de palabras. Pueden equivocarse, y no encontrar nada no prueba que sea segura.')))
  }

  const there = h('p', { class: 'quiet' })                       // what the page of evidence has of this version is not a datum of the library: it is said beside it
  there.hidden = true
  ask<{ reviews: unknown[]; experiments: unknown[] }>('evidence.sheet', { id: d.id }).then(e => {
    const all = [e.reviews.length && plural(e.reviews.length, 'revisión declarada', 'revisiones declaradas'), e.experiments.length && plural(e.experiments.length, 'medición de prueba', 'mediciones de prueba')].filter(Boolean)
    if (all.length) { there.textContent = `En Evidencia hay ${all.join(' y ')} de esta versión. Eso no cambia lo que dice la biblioteca.`; there.hidden = false }
  }, () => {})                                                  // without an answer the card is the same: the button is still there

  const node = page('card',
    h('div', { class: 'crumb' }, button(backTo(from), () => shell.go(from), { class: 'link' })),
    h('div', { class: 'heading' }, spine, h('div', { class: 'who' }, title(name), h('p', { class: 'ident' }, h('span', { class: 'kind' }, kindOf(d)), h('span', {}, version(d.declared_ref)), h('span', {}, u.collection ?? 'Sin colección'), h('span', {}, 'huella ', h('code', {}, mine?.package_sha256.slice(0, 12) ?? 'no disponible')))),
      state(audit(d.audit_status), 'warn')),
    h('div', { class: 'deeds' }, addToProject(shell, d.id, name), button('Ver evidencia', () => shell.go({ view: 'evidence', id: d.id, from: here })), button('Preparar un aporte', () => shell.go({ view: 'community', tab: 'prepare', id: d.id, from: here }))),
    h('div', { class: 'split' },
      h('div', { class: 'body' }, h('blockquote', {}, u.summary || 'Su autor no escribió una descripción.'), MEANS[d.kind] && h('p', { class: 'means' }, h('strong', {}, `${kindOf(d)}. `), MEANS[d.kind]), u.injection_signals.length > 0 && h('p', { class: 'warn' }, skill ? WARNING : WITHIN),
        tabs('Partes de la ficha', [skill ? { id: 'text', text: 'Texto', open: reading } : { id: 'declares', text: 'Qué declara', open: declares }, { id: 'versions', text: d.versions.length > 1 ? `Versiones (${d.versions.length})` : 'Versiones', open: versions }, { id: 'origin', text: 'Procedencia', open: origin }], route.tab, id => { here.tab = id })),
      h('aside', { 'aria-label': 'Datos del registro', 'data-theme': 'light', 'data-slot': String(d.slot ?? 'other') },
        facts([['Revisión', audit(d.audit_status)], ['Evidencia', d.evidence.level === 'UNKNOWN' ? 'Sin evaluar' : d.evidence.level], ['Licencia', license], ...(d.part_of ? [['Forma parte de', button(nameOf(d.part_of), () => other(d.part_of!.id), { class: 'link' })] as [string, Child]] : []),
          ...(d.brings.length ? [['Trae', `${plural(d.brings.length, 'registro', 'registros')} de tu biblioteca`] as [string, Child]] : [])]), there,
        h('h2', {}, 'Lo que no se sabe'), h('ul', { class: 'dots' }, ...d.uncertainty.map(c => h('li', {}, UNCERTAIN[c] ?? c))),
        h('h2', {}, 'Identidad exacta'), facts([['Identificador', h('code', {}, d.id)], ...d.hashes.map(x => [HASHES[x.method] ?? x.method, h('code', {}, x.digest)] as [string, Node])]))))
  return { title: name, node }
}
