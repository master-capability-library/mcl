// Home: the campus, and before it a front of glass with what the library has. Then where to go on, what is still to be known and what changed.
// Everything is a sum that the service made: no element of the page stands for one record, so it is the same page with thirty and with a million. Owner: dashboard.
import { ask } from '../bridge.js'
import { panes } from '../charts.js'
import { button, h, s, type Child } from '../dom.js'
import type { Page, Route, Shell } from '../page.js'
import type { Collection, Foreign } from '../types.js'
import { empty, page, quiet, swatch, title } from '../ui.js'
import { CHANGED, day, declared, plural } from '../words.js'
import { view as vista } from './home-campus.js'
import { dial, type Slice } from './home-ring.js'

type Lack = 'version' | 'license' | 'summary'
export interface Pending { id: string; lacks: Lack[]; suspect: boolean; untrusted: Foreign }
export interface Summary {
  records: number; counted: { records: number; complete: boolean }; places: number | null
  checked: number; with_version: number; with_license: number; with_summary: number; suspect: number
  collections: Collection[]; without_collection: number
  licenses: { kind: 'DECLARED' | 'OTHERS' | 'NOT_DECLARED'; texts: number; records: number; by_slot: number[]; untrusted: Foreign }[]
  pending: { total: number; items: Pending[] }
  several: { places: number; items: { versions: number; last: { id: string; declared_ref: string | null }[]; changed: string[]; untrusted: Foreign }[] }
  imports: { total: number; records: number; items: { records: number; at: string | null; slot: number | null; untrusted: Foreign }[] }
  projects: { count: number | null; store_exists: boolean | null; recent: { id: string; candidates: number; updated_at: string; action: string | null; untrusted: Foreign }[] }
}
const RECORD: [string, string] = ['registro', 'registros']
const DID: Record<string, string> = {
  project_created: 'Lo creaste', project_renamed: 'Le cambiaste el nombre', project_archived: 'Lo archivaste', project_unarchived: 'Lo recuperaste', candidate_added: 'Se añadió una candidata', candidate_removed: 'Quitaste una candidata',
  review_state_changed: 'Cambió el estado de una candidata', plan_created: 'Se preparó un plan', plan_reviewed: 'Se revisó un plan', plan_superseded: 'Un plan nuevo reemplazó al anterior', plan_invalidated: 'Un plan dejó de valer', grant_revoked: 'Se retiró un permiso' }
const figure = (n: number) => n.toLocaleString('es-MX')
const nameOf = (u: Foreign) => u.name || 'Sin nombre'
const joined = (words: string[]) => words.length > 1 ? `${words.slice(0, -1).join(', ')} y ${words.at(-1)}` : words[0] ?? ''
const and = (words: string[]) => /^h?i(?!e)/i.test(words.at(-1) ?? '') && words.length > 1 ? `${words.slice(0, -1).join(', ')} e ${words.at(-1)}` : joined(words)

interface Step { what: string; why: string; button: string; to: Route }
/** What can be done now, from what is in the library. No more than three, and none that has no page. The last project is not here: it is in the opening. */
function steps(d: Summary): Step[] {
  const from: Route = { view: 'home' }, out: Step[] = [], twice = d.several.items[0]
  if (twice) out.push({ what: `Compara las ${twice.versions === 2 ? 'dos' : twice.versions} versiones de ${nameOf(twice.untrusted)}`,
    why: twice.changed.length ? `Entre las últimas dos cambió: ${and(twice.changed.map(c => CHANGED[c] ?? c))}.` : 'MCL no encontró diferencias entre las últimas dos.', button: 'Comparar versiones', to: { view: 'explore', tab: 'compare', id: twice.last.map(v => v.id).join(' '), from } })
  const bare = d.pending.items.filter(p => p.lacks.includes('license')), odd = d.pending.items.find(p => p.suspect), missing = d.counted.records - d.with_license
  if (bare[0]) out.push({ what: missing === 1 ? `Averigua la licencia de ${nameOf(bare[0].untrusted)}` : `Averigua la licencia de ${plural(missing, 'registro', 'registros')}`,
    why: `${missing === 1 ? 'No la declara' : `No la declaran. El primero es ${nameOf(bare[0].untrusted)}`}. Sin ella no sabes si te dejan usarla.`, button: 'Abrir ficha', to: { view: 'card', id: bare[0].id, from } })
  if (odd) out.push({ what: `Lee con cuidado ${nameOf(odd.untrusted)}`, why: 'Su descripción parece dar instrucciones a un agente. MCL la muestra y no la obedece.', button: 'Leer descripción', to: { view: 'card', id: odd.id, from } })
  if (d.projects.count === 0) out.push({ what: 'Crea tu primer proyecto', why: 'Ahí juntas las capacidades que quieres comparar para una tarea.', button: 'Crear un proyecto', to: { view: 'projects' } })
  return out.slice(0, 3)
}

const parts = (d: Summary): Slice[] => {
  const others = d.collections.filter(c => c.slot === null), rest = others.reduce((n, c) => n + c.records, 0)
  return [...d.collections.filter(c => c.slot !== null).map(c => ({ label: nameOf(c.untrusted), value: c.records, slot: c.slot })),
    ...(rest ? [{ label: others.length === 1 ? nameOf(others[0].untrusted) : `Otras ${others.length} colecciones`, value: rest, slot: null }] : []),
    ...(d.without_collection ? [{ label: 'Sin colección', value: d.without_collection, slot: null, loose: true }] : [])]
}
function map(d: Summary): HTMLElement {
  const list = parts(d), others = list.filter(p => p.slot === null), columns = d.licenses.map(l => l.kind === 'DECLARED' ? { label: l.untrusted.license || 'Sin texto' } : l.kind === 'OTHERS' ? { label: `Otras ${l.texts}` } : { label: 'No la declara', lack: true })
  const rows = [...list.filter(p => p.slot !== null).map(p => ({ label: p.label, slot: p.slot })), ...(others.length ? [{ label: others.length === 1 ? others[0].label : 'Las demás', slot: null }] : [])]
  return panes({ rows, columns, values: rows.map(r => d.licenses.map(l => l.by_slot[r.slot ?? 3] ?? null)), names: ['Colección', 'Licencia'], all: ['Todas las colecciones', 'todas las licencias'] },
    { title: 'Registros por colección y licencia declarada', unit: RECORD, total: d.counted.records, note: d.counted.complete ? undefined : `Entre los primeros ${figure(d.counted.records)} registros, no entre todos.` })
}

/** A line of the page: its name in the first bay and what it has in the other three. */
const line = (name: string, about: Child, ...children: Child[]) => { const id = 'home-' + name.toLowerCase().replace(/[^a-z]+/g, '-'); return h('section', { class: 'line', 'aria-labelledby': id }, h('div', {}, h('h2', { id, tabindex: '-1' }, name), about), ...children) }
const part = (name: string, ...children: Child[]) => h('section', {}, h('h3', {}, name), ...children)
/** A number that can be read from afar, what it counts and, under it, what it is made of. */
const metric = (n: number, what: Child, more: Child = null, kind = '') => h('li', kind ? { class: kind } : {}, h('b', {}, figure(n)), h('span', { class: 'what' }, what), more && h('span', { class: 'more' }, more))
const outOf = (n: number, total: number, unit: [string, string]) => h('p', { class: 'of' }, h('b', {}, figure(n)), ` de ${plural(total, ...unit)}`)
/** How much of the whole, as a line. The words beside it say the same. */
function meter(have: number, total: number): HTMLElement {
  const bar = h('span', { class: 'meter', 'aria-hidden': 'true' })
  bar.style.setProperty('--part', String(total ? have / total : 0))
  return bar
}

/** An arrow that says where a control leads: to another page, or further down in this one. */
const arrow = (down = false) => s('svg', { class: 'arrow', viewBox: '0 0 16 16', 'aria-hidden': 'true' }, s('path', { d: down ? 'M8 2.5V13M3.5 8.5 8 13l4.5-4.5' : 'M2.5 8H13M8.5 3.5 13 8l-4.5 4.5' }))
const leads = (text: string, go: () => void, drawing: Node) => { const b = button(text, go, { class: 'link' }); b.append(drawing); return b }
/** Where the person was: one control with its verb and the whole name of the project. */
function goOn(shell: Shell, last: Summary['projects']['recent'][0]): HTMLElement {
  const b = button('', () => shell.go({ view: 'projects', id: last.id }), { class: 'last' })
  b.append(h('span', { class: 'verb' }, 'Continuar'), ' ', h('span', { class: 'title' }, nameOf(last.untrusted)), arrow())
  return b
}

/** The versions that somebody, a person or an agent, said to have reviewed are kept apart from the catalogue, and come from another question: this pane waits for its own answer, and can fail alone. */
function declaredReviews(shell: Shell): HTMLElement {
  const box = h('div', { class: 'told' })
  const read = () => {
    box.replaceChildren(h('p', { class: 'quiet' }, 'Leyendo las revisiones…'))
    ask<{ items: unknown[]; gone: number; records: number }>('evidence.reviewed').then(r => box.replaceChildren(outOf(r.items.length, r.records, ['versión', 'versiones']), meter(r.items.length, r.records),
      quiet(`${r.items.length ? 'La declara una persona o un agente. Son ejemplos inventados.' : 'Nadie ha declarado ninguna.'} Lo que alguien declara no cambia el estado del catálogo.${r.gone ? ` Hay otras ${figure(r.gone)} de versiones que ya no están.` : ''}`),
      button('Ver en Evidencia', () => shell.go({ view: 'evidence', from: { view: 'home' } }), { class: 'link' })),
    () => box.replaceChildren(h('p', {}, 'No se pudieron leer. Lo demás de esta página sí está al día.'), button('Reintentar', read)))
  }
  read()
  return box
}

export async function open(shell: Shell, _route: Route): Promise<Page> {
  const d = await ask<Summary>('home.summary'), n = d.counted.records, link = (text: string, to: Route) => button(text, () => shell.go(to), { class: 'link' })
  const card = (id: string): Route => ({ view: 'card', id, from: { view: 'home' } }), list = parts(d), projects = projectsOf(shell, d)
  const slots = [...new Set(list.map(p => p.slot ?? 3))].sort(), scene = vista(shell.theme(), slots), shown = () => scene.paint(shell.theme()), last = d.projects.recent[0]
  const opening = (lead: string, ...ways: Child[]) => h('div', { class: 'opening' }, scene.element, h('div', { class: 'words' }, title('Tu biblioteca'), h('p', { class: 'lead' }, lead), h('div', { class: 'enter' }, ...ways), last && goOn(shell, last)))
  const enter = (main: boolean) => button('Entrar al campus', () => shell.go({ view: 'campus' }), main ? { class: 'main' } : {})
  if (!d.records) return { title: 'Inicio', shown, themed: shown, node: page('home', opening('Todavía no tiene registros.', enter(false)),
    h('div', { class: 'front hollow' }, empty('lamp', 'Tu biblioteca está vacía', 'Importa una carpeta con capacidades y aquí verás cuántas hay, de dónde vienen y qué falta saber de ellas. MCL las lee; no las instala ni las ejecuta.',
      ['Traer capacidades', () => shell.go({ view: 'collection', tab: 'bring' })])), line('Proyectos', null, h('div', { class: 'changes' }, ...projects))) }

  const where = (test: (p: Pending) => boolean, missing: number, before: string): Child => {
    const some = d.pending.items.filter(test).slice(0, 2), rest = missing - some.length
    return missing ? h('p', { class: 'quiet' }, before, ...some.flatMap((p, i) => [i ? ', ' : '', link(nameOf(p.untrusted), card(p.id))]), rest ? ` y ${plural(rest, 'otro', 'otros')}` : '') : quiet('Todos lo hacen.')
  }
  const source = (what: string, have: number, word: Lack, without: string) => h('section', {}, h('h3', {}, what), outOf(have, n, RECORD), meter(have, n), where(p => p.lacks.includes(word), n - have, without))
  const whole = d.counted.complete, next = steps(d), known = line('Qué declaran sus fuentes', quiet('Lo escribió quien publicó cada capacidad. MCL no lo ha comprobado.'),
    h('div', { class: 'three' }, source('Su versión', d.with_version, 'version', 'Sin versión: '), source('Su licencia', d.with_license, 'license', 'Sin licencia: '), source('Una descripción', d.with_summary, 'summary', 'Sin descripción: ')),
    d.suspect > 0 && h('div', { class: 'signal' }, h('p', {}, h('strong', {}, d.suspect === 1 ? 'Una descripción parece dar instrucciones a un agente. ' : `${figure(d.suspect)} descripciones parecen dar instrucciones a un agente. `), 'Es una señal, no un veredicto.'), where(p => p.suspect, d.suspect, 'Está en ')))
  return { title: 'Inicio', shown, themed: shown, node: page('home',
    opening('Encuentra, compara y organiza capacidades para tus agentes.', enter(true), button('Explorar registros', () => shell.go({ view: 'explore' }))),
    h('div', { class: 'front' },
      h('ul', { class: 'figures', 'aria-label': 'La biblioteca en números' },
        metric(d.records, link(d.records === 1 ? 'registro en el catálogo' : 'registros en el catálogo', { view: 'explore' }), whole ? null : `Esta página se contó con los primeros ${figure(n)}, no con todos.`, 'whole'),
        d.places === null ? metric(n, 'registros contados aquí', 'Sin contarlos todos no se sabe cuántas capacidades distintas hay.')
          : metric(d.places, d.places === 1 ? 'capacidad distinta' : 'capacidades distintas', d.several.places ? `${figure(d.several.places)} con más de una versión` : 'Cada una con una sola versión'),
        metric(d.collections.length, link(d.collections.length === 1 ? 'colección' : 'colecciones', { view: 'collection' }), d.without_collection ? `${plural(d.without_collection, 'registro', 'registros')} sin colección` : 'Cada registro está en una'),
        metric(d.pending.total, d.pending.total ? leads(d.pending.total === 1 ? 'registro con algo pendiente' : 'registros con algo pendiente', () => { const to = known.querySelector('h2')!; to.scrollIntoView(); to.focus({ preventScroll: true }) }, arrow(true)) : 'registros con algo pendiente',
          (d.pending.total ? 'Falta un dato, o su texto pide cuidado' : 'Declaran todo lo que MCL busca') + (whole ? '' : `. Entre los ${figure(n)} contados`), d.pending.total ? 'open' : '')),
      h('section', { class: 'bay share' }, h('h2', {}, 'Por colección'), dial(list, n, RECORD)),
      h('section', { class: 'bay kept' }, h('h2', {}, 'Revisión de seguridad en el catálogo'), outOf(d.checked, n, RECORD), meter(d.checked, n), quiet(d.checked ? 'Tienen un estado de revisión en el catálogo. Míralo en la ficha de cada uno.' : 'Ninguno tiene una. Que estén aquí no significa que sean seguros.')),
      h('section', { class: 'bay said' }, h('h2', {}, 'Versiones con revisión declarada'), declaredReviews(shell))),
    h('p', { class: 'source quiet' }, `Contado al abrir la página, en el catálogo de este equipo${whole ? '' : `: ${figure(n)} de ${plural(d.records, ...RECORD)}`}. El dibujo del campus es decorativo.`),
    next.length > 0 && line('Por dónde seguir', null, h('ul', { class: 'three steps' }, ...next.map((s, i) => h('li', {}, h('h3', {}, s.what), quiet(s.why), button(s.button, () => shell.go(s.to), i ? {} : { class: 'first' }))))),
    known,
    line('Licencias por colección', quiet('La licencia es la que escribió su autor. Un panel con más color tiene más registros; donde no hay ninguno, no hay vidrio.'), h('div', { class: 'land' }, map(d))),
    line('Últimos movimientos', null, h('div', { class: 'three changes' }, imports(d), part('Versiones', ...versions(d, link, card)), part('Proyectos', ...projects)))) }
}

function imports(d: Summary): HTMLElement {
  const days = new Map<string, Summary['imports']['items']>()
  for (const i of d.imports.items) days.set(day(i.at), [...days.get(day(i.at)) ?? [], i])
  return part('Importaciones', ...d.imports.total ? [...days].map(([when, list]) => h('div', { class: 'date' }, h('p', {}, h('time', {}, when)),
    h('ul', {}, ...list.map(i => h('li', {}, i.untrusted.collection ? swatch(i.slot) : null, h('span', {}, i.untrusted.collection ?? 'Varias colecciones'), h('b', {}, plural(i.records, ...RECORD))))))) : [quiet('No hay importaciones.')],
    d.imports.total > d.imports.items.length && quiet(`Son las últimas ${d.imports.items.length} de ${d.imports.total}.`))
}
function versions(d: Summary, link: (text: string, to: Route) => HTMLElement, card: (id: string) => Route): Child[] {
  const { places, items } = d.several
  if (!places) return [quiet(d.counted.complete ? 'Cada capacidad tiene una sola versión.' : 'Entre los registros contados, cada capacidad tiene una sola versión.')]
  return [h('p', {}, d.places ? `${places.toLocaleString('es-MX')} de ${plural(d.places, 'capacidad', 'capacidades')} ${places === 1 ? 'tiene' : 'tienen'} más de una versión.` : `Al menos ${plural(places, 'capacidad tiene', 'capacidades tienen')} más de una versión.`),
    h('ul', {}, ...items.map(i => h('li', {}, link(nameOf(i.untrusted), card(i.last.at(-1)!.id)), h('span', { class: 'quiet' }, i.last.map(v => declared(v.declared_ref) ?? 'sin versión').join(', después '))))), places > items.length && quiet(`Y ${plural(places - items.length, 'más', 'más')}.`)]
}
function projectsOf(shell: Shell, d: Summary): Child[] {
  const p = d.projects, go = () => shell.go({ view: 'projects' })
  if (p.count === null) return [h('p', {}, 'No se pudieron leer tus proyectos. Lo demás de esta página sí está al día.'), button('Abrir proyectos', go)]
  if (!p.count) return [h('p', {}, 'Aún no tienes proyectos. En uno juntas las capacidades que quieres comparar para una tarea.'), button('Crear un proyecto', go)]
  return [h('ul', {}, ...p.recent.map(r => h('li', { class: 'project' }, button(nameOf(r.untrusted), () => shell.go({ view: 'projects', id: r.id }), { class: 'link' }),
    h('span', { class: 'quiet' }, `${DID[r.action ?? ''] ?? 'Cambió'} el ${day(r.updated_at)}. ${plural(r.candidates, 'candidata', 'candidatas')}.`)))), p.count > p.recent.length && button(`Ver los ${p.count}`, go)]
}
