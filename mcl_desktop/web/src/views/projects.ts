// Proyectos: one project with its candidates, what may be compared, what happened, what is remembered and what is known about agents. Owner: projects.
import { ask, BridgeError, fell } from '../bridge.js'
import { DECISION, insist, line, reason, recent, stale, tidy, type Brief, type Briefs } from '../add.js'
import { button, h, s, type Child } from '../dom.js'
import type { Page, Route, Shell } from '../page.js'
import type { Foreign } from '../types.js'
import { choice, done, empty, facts, failed, field, head, page, quiet, section, state, swatch, table, tabs, title } from '../ui.js'
import { audit, day, declared, plural, version } from '../words.js'

const FIVE = ['candidate', 'selected', 'authorized', 'installed', 'evaluated'] as const
type Question = typeof FIVE[number]
interface Said { answer: 'yes' | 'no' | 'unknown'; why: string; at: string | null; drift?: boolean; counts?: Record<string, number> }
interface Named { observation: string; declared_ref: string | null; in_library: boolean; slot: number | null; untrusted: Foreign }
interface Near { id: string; declared_ref: string | null; here: boolean; untrusted: Foreign }
interface Candidate extends Named {
  id: string; review_state: string; has_plan: boolean; reason: { reason: string; injection_signals: string[] } | null
  questions: Record<Question, Said>; evidence: { reviews: number; experiments: number } | null; versions: Near[]; twins: Near[]
}
interface Remembered { on: boolean; since: string | null; off_since: string | null; events: number }
interface Full {
  project: Brief; items: Candidate[]; next: number | null; near_complete: boolean; memory: Remembered | null
  held: { candidates: number; plans: number; checks: number; history: number }
}
interface Column extends Named { id: string; review_state: string; package_sha256: string | null; audit_status: string | null; evidence: string | null }
interface Compared { columns: Column[]; same: Record<string, boolean | null>; same_name: string[][]; same_place: string[][] }
interface Entry { at: string; action: string; detail: string; actor: string; about: { declared_ref: string | null; untrusted: Foreign } | null }
interface Memo { id: number; at: string; kind: string; result: string | null; evidence: string | null; actor: string; declared_ref: string | null; untrusted: Foreign & { note?: string } }

const ASKED: Record<Question, string> = { candidate: '¿Es candidata?', selected: '¿Está seleccionada?', authorized: '¿Está autorizada?', installed: '¿Está instalada?', evaluated: '¿Está evaluada?' }
const ANSWER = { yes: 'Sí', no: 'No', unknown: 'No se sabe' }, TONE = { yes: 'good', no: 'plain', unknown: 'warn' } as const
const RESULT: Record<string, string> = { helped: 'Me sirvió', partial: 'Me sirvió en parte', not_helped: 'No me sirvió', unknown: 'No sé si me sirvió' }
const KIND: Record<string, string> = { considered: 'Se consideró', selected: 'Se seleccionó', authorization_granted: 'Se autorizó', authorization_revoked: 'Se quitó el permiso',
  installed_verified: 'Se comprobó instalada', used: 'Se usó', error: 'Falló' }
const TOOL: Record<string, string> = { mcl_search: 'Buscar en la biblioteca', mcl_get_observation: 'Leer una ficha exacta', mcl_get_location: 'Ver qué hay en un lugar',
  mcl_get_versions: 'Ver las versiones de una ficha', mcl_stats: 'Contar lo que hay' }
const WRONG: [string, string, string][] = [['changed', 'archivo cambiado', 'archivos cambiados'], ['missing', 'archivo que falta', 'archivos que faltan'], ['extra', 'archivo de más', 'archivos de más'],
  ['type', 'elemento que no es un archivo normal', 'elementos que no son archivos normales']]
const OLD_NEWS = 'Este proyecto cambió mientras lo veías. Tu cambio no se guardó. Aquí está como quedó.', GONE = 'Lo que ibas a cambiar ya no está. No se cambió nada.'

const called = (c: { untrusted: Foreign }) => c.untrusted.name || 'Sin nombre'
const LOST = 'MCL tuvo que empezar de nuevo. Si tenías proyectos en esta ventana de prueba, se perdieron.'
const exact = (c: { declared_ref: string | null; untrusted: Foreign }) => `${version(c.declared_ref)}${c.untrusted.collection ? `, ${c.untrusted.collection}` : ''}`
/** The name and what tells it from the ones that are called the same. */
const full = (c: { declared_ref: string | null; untrusted: Foreign }) => `${called(c)} (${exact(c)})`
const hour = (iso: string) => new Date(iso).toLocaleTimeString('es-MX', { hour: 'numeric', minute: '2-digit' })

// --- the rose window ---------------------------------------------------------------------------------------------------------------------
// Five panes around the centre, with no first and no last: a pane is lit only by its own answer. The words are beside it, never only the light.
const PANE = 'M0,-45 C8,-40 18,-34 18,-26 C18,-19 9,-15 0,-11 C-9,-15 -18,-19 -18,-26 C-18,-34 -8,-40 0,-45 Z', FACET = 'M0,-39 C5,-35 12,-31 12,-26 C12,-22 6,-19 0,-17 Z'
const spoken = (q: Record<Question, Said>) => FIVE.map(k => `${ASKED[k]} ${ANSWER[q[k].answer]}.`).join(' ')

/** `only`: a small one that says which pane a question is. `before`: the answers that were there, so that what changed is seen to change. */
function rose(q: Record<Question, Said>, slot: number | null, attrs: Record<string, string>, only?: Question, before?: string[]): SVGElement {
  return s('svg', { viewBox: '-50 -50 100 100', ...attrs }, s('circle', { class: 'lead', r: '48' }),
    ...FIVE.map((k, i) => s('g', { transform: `rotate(${72 * i})`, class: 'pane', 'data-pane': k, 'data-answer': q[k].answer, ...(only && only !== k ? { 'data-other': '' } : {}), ...(before && before[i] !== q[k].answer ? { 'data-new': '' } : {}) },
      s('path', { class: 'glass', d: PANE }), s('path', { class: 'facet', d: FACET }), s('circle', { class: 'bead', cy: '-40.5', r: '3', transform: 'rotate(36)' }))),
    s('circle', { class: 'heart', r: '7', 'data-slot': String(slot ?? 'other') }))
}

/** The reason of an answer, in words. Each case reads only the answer of its own question. */
function because(k: Question, a: Said): string {
  const on = day(a.at), words = (all: Record<string, string>) => all[a.why] ?? a.why
  switch (k) {
    case 'candidate': return a.why === 'agent_declared' ? `La propuso, el ${on}, un programa que dijo ser un agente. Vale solo para esta versión exacta.` : `Está en este proyecto desde el ${on}. Vale solo para esta versión exacta.`
    case 'selected': return words({ selected: `Se eligió el ${on}. Elegir no instala ni da permiso.`, proposed: 'Está propuesta: falta decidir.', under_review: `Está en revisión desde el ${on}.`, rejected: `Se rechazó el ${on}.`, withdrawn: `Se retiró el ${on}.` })
    case 'authorized': return words({ NOBODY_CAN: 'Nadie puede autorizar todavía: esta versión de MCL no da permisos.', RECORD_ONLY: 'Hay un registro de permiso, pero un registro no deja instalar nada por sí solo.' })
    case 'installed': {
      const wrong = WRONG.filter(([key]) => a.counts?.[key]).map(([key, one, many]) => plural(a.counts![key], one, many)).join(', ')
      return words({ NOT_CHECKED: 'Nadie ha comprobado si está copiada. MCL no ha mirado.', VERIFIED: `El ${on} lo copiado era igual al plan. Nadie ha vuelto a mirar.`,
        MISMATCH: `El ${on} lo copiado no coincidía con el plan: ${wrong || 'sin detalle'}.${a.drift ? ' Antes sí coincidía.' : ''}`, NOT_ACCESSIBLE: `El ${on} no se pudo mirar el lugar donde debía estar.` })
    }
    case 'evaluated': return words({ NOT_CHECKED: 'La biblioteca la tiene sin revisar.', UNKNOWN: 'Esta versión ya no está en la biblioteca, así que no hay a quién preguntar.' })
  }
}

/** A line of the history, in words. A code without words is shown as it is. */
function happened(e: Entry): string {
  const what = e.about ? full(e.about) : '', it = what || 'una candidata que ya no está', words = (all: Record<string, string>) => all[e.detail] ?? `${it}: ${e.detail}.`
  switch (e.action) {
    case 'project_created': return 'Se creó el proyecto.'
    case 'project_renamed': return 'Se cambió el nombre del proyecto.'
    case 'project_archived': return 'Se archivó el proyecto.'
    case 'project_unarchived': return 'Se recuperó el proyecto.'
    case 'candidate_added': return `Se añadió ${it}.`
    case 'candidate_removed': return 'Se quitó una candidata.'
    case 'review_state_changed': return words({ selected: `Se seleccionó ${it}.`, under_review: `Se puso en revisión ${it}.`, rejected: `Se rechazó ${it}.`, withdrawn: `Se retiró ${it}.`, proposed: `Volvió a ser propuesta ${it}.` })
    case 'plan_created': return `Se guardó un plan de instalación para ${it}.`
    case 'plan_superseded': return `Un plan nuevo sustituyó al de ${it}.`
    case 'plan_invalidated': return `Dejó de valer el plan de ${it}.`
    case 'plan_reviewed': return `Se declaró revisado el plan de ${it}.`
    case 'install_observed': return words({ VERIFIED: `Se comprobó la copia de ${it}: era igual al plan.`, MISMATCH: `Se comprobó la copia de ${it}: no coincidía con el plan.`, NOT_ACCESSIBLE: `No se pudo comprobar la copia de ${it}.` })
    case 'grant_revoked': case 'authorization_revoked': return 'Se quitó un permiso.'
    case 'grant_expired': case 'authorization_expired': return 'Venció un permiso.'
    default: return `${e.action}${e.detail === 'none' ? '' : `, ${e.detail}`}${what && `, ${what}`}`
  }
}

// --- the page ----------------------------------------------------------------------------------------------------------------------------
export async function open(shell: Shell, route: Route): Promise<Page> {
  const body = h('div', { class: 'desk' }), sheet = page('projects'), at = { id: route.id ?? recent.id, tab: route.tab ?? 'candidates', candidate: route.at ?? '' }, before = new Map<string, string[]>()
  let list: Brief[] = []

  /** Asks again and draws. `told` is something to read before going on. The focus goes back to what was used, if it is still there. */
  async function paint(told = '') {
    const kept = (document.activeElement as HTMLElement | null)?.dataset?.keep
    list = (await ask<Briefs>('projects.all')).items
    if (!list.length) { sheet.replaceChildren(...nothing(told || (fell.lately ? LOST : ''))); return }
    fell.lately = false
    const chosen = list.find(p => p.id === at.id) ?? list.find(p => p.state === 'active') ?? list[0]
    if (!told && route.id && at.id === route.id && chosen.id !== at.id) told = 'El proyecto que buscabas ya no está. Se muestra otro.'
    const full = await ask<Full>('projects.open', { id: chosen.id })
    at.id = recent.id = chosen.id
    body.replaceChildren(shelf(), project(full, told))
    if (body.parentNode !== sheet) sheet.replaceChildren(head('Proyectos', 'En esta ventana de prueba, tus proyectos se borran al cerrarla.', button('Crear un proyecto', create, { class: 'main', 'data-keep': 'create' })), body)
    if (!kept) return
    for (const end = Date.now() + 3000; body.querySelector('.panel[aria-busy]') && Date.now() < end;) await new Promise(r => window.setTimeout(r, 15))      // the part that is open is drawn a moment later
    if (document.activeElement === document.body) (sheet.querySelector<HTMLElement>(`[data-keep="${CSS.escape(kept)}"]`) ?? sheet.querySelector<HTMLElement>('h1'))?.focus({ preventScroll: true })
  }
  /** The same, once the page is open: if it cannot be asked, the page says it and offers to try again. A program that had to start again has no projects. */
  async function draw(told = '') {
    try { await paint(told) } catch (e) {
      const lost = e instanceof BridgeError && e.code === 'BRIDGE_DOWN' ? LOST : ''
      sheet.replaceChildren(title('Proyectos'), failed(e, () => { void draw(lost) }))
    }
  }
  /** Asks, does it and draws again. If somebody else changed the project in the meantime, or it is gone, nothing was written: it is shown as it is now, and it says so. */
  async function change<T>(question: string, text: Child[], yes: string, work: () => Promise<T>, told: (got: T) => string, danger = false) {
    const got = await insist(question, text, yes, async () => {
      try { return { got: await work() } } catch (e) {
        if (stale(e)) return OLD_NEWS
        if (e instanceof BridgeError && e.code === 'NOT_FOUND') return GONE
        throw e
      }
    }, danger)
    if (typeof got === 'string') { shell.say(got); await draw(got) } else if (got) { await draw(); done(shell, told(got.got)) }
  }

  function nothing(told: string): Node[] {
    return [title('Proyectos'), ...(told ? [h('p', { class: 'told', role: 'alert' }, told)] : []),
      empty('key', 'Todavía no hay proyectos', 'Un proyecto reúne las capacidades que quieres comparar para una tarea y guarda qué decidiste. No instala ni autoriza nada.'),
      h('div', { class: 'starts' }, button('Crear un proyecto', create, { class: 'main', 'data-keep': 'create' }), button('Cargar un proyecto de ejemplo', sample, { 'data-keep': 'example' })),
      quiet('El ejemplo es inventado: sirve para ver cada respuesta posible. Lo que hagas aquí se borra al cerrar esta ventana de prueba.')]
  }
  function create() {
    const [name, named] = line('Nombre del proyecto', '', 'Por ejemplo, la tarea que tienes delante.')
    return change('Crear un proyecto', [named, quiet('Empieza vacío y con la memoria apagada.')], 'Crear el proyecto', async () => {
      const p = await ask<Brief>('projects.create', { name: name.value })
      Object.assign(at, { id: p.id, tab: 'candidates', candidate: '' })
      return p
    }, p => `Se creó «${p.name}».`)
  }
  function sample() {
    return change('¿Cargar un proyecto de ejemplo?', [h('p', {}, 'Se crea un proyecto inventado, con cinco candidatas de esta biblioteca de prueba, decisiones, dos copias comprobadas y su historial.'),
      quiet('Está hecho con las funciones reales de MCL. No toca otros proyectos y lo puedes borrar.')], 'Cargar el ejemplo', async () => {
      const got = await ask<{ id: string }>('projects.example')
      Object.assign(at, { id: got.id, tab: 'candidates', candidate: '' })
      return got
    }, () => 'Se cargó el proyecto de ejemplo.')
  }

  function shelf(): HTMLElement {
    const entry = (p: Brief) => {
      const b = button('', () => { at.id = p.id; at.candidate = ''; void draw() }, { 'data-keep': p.id, ...(p.id === at.id ? { 'aria-current': 'true' } : {}) })
      b.append(h('span', { class: 'name' }, p.name), h('span', { class: 'quiet' }, p.candidates ? plural(p.candidates, 'candidata', 'candidatas') : 'Sin candidatas'))
      return h('li', {}, b)
    }
    const old = list.filter(p => p.state === 'archived')
    return h('nav', { class: 'shelf', 'aria-label': 'Tus proyectos' }, h('ul', {}, ...list.filter(p => p.state === 'active').map(entry)),
      old.length ? h('details', old.some(p => p.id === at.id) ? { open: '' } : {}, h('summary', {}, `Archivados (${old.length})`), h('ul', {}, ...old.map(entry))) : null,
      list.some(p => p.example) ? null : button('Cargar el ejemplo', sample, { class: 'link', 'data-keep': 'example' }))
  }

  function project(d: Full, told: string): HTMLElement {
    const p = d.project, live = p.state === 'active', { id, revision } = p
    const rename = () => {
      const [name, named] = line('Nombre nuevo', p.name)
      return change('Cambiar el nombre', [named], 'Cambiar el nombre', () => ask<Brief>('projects.rename', { id, name: name.value, revision }), x => `Ahora se llama «${x.name}».`)
    }
    const store = () => live
      ? change(`¿Archivar «${p.name}»?`, [h('p', {}, 'Queda de solo lectura, fuera de la lista principal. No se pierde nada y lo puedes recuperar.'), quiet('Archivar no desinstala ni borra archivos.')], 'Archivar', () => ask<Brief>('projects.archive', { id, on: true, revision }), () => `Se archivó «${p.name}».`)
      : change(`¿Recuperar «${p.name}»?`, [h('p', {}, 'Vuelve a la lista y se puede cambiar otra vez.'), quiet('Recuperarlo no devuelve ningún permiso ni enciende la memoria.')], 'Recuperar', () => ask<Brief>('projects.archive', { id, on: false, revision }), () => `Se recuperó «${p.name}».`)
    const wipe = () => change(`¿Borrar «${p.name}»?`, [h('p', {}, 'Se pierde, sin forma de recuperarlo:'), h('ul', { class: 'dots' },
      h('li', {}, d.held.candidates ? `${plural(d.held.candidates, 'candidata', 'candidatas')}, con su motivo y su decisión` : 'el proyecto, que no tiene candidatas'),
      d.held.plans ? h('li', {}, `${plural(d.held.plans, 'plan de instalación', 'planes de instalación')} y ${plural(d.held.checks, 'comprobación', 'comprobaciones')}`) : null,
      h('li', {}, `su historial, de ${plural(d.held.history, 'línea', 'líneas')}`), h('li', {}, !d.memory ? 'su memoria, que ahora no se puede leer' : d.memory.events ? `su memoria, con ${plural(d.memory.events, 'anotación', 'anotaciones')}` : 'su memoria, que no tiene anotaciones')),
      quiet('No cambian la biblioteca, los otros proyectos ni los archivos que alguien haya copiado a mano. Queda una marca con la fecha, sin el nombre, para no repetir su identificador.')], 'Borrar el proyecto', async () => {
      const got = await ask<{ memory: { events: number } | null }>('projects.delete', { id, revision })
      Object.assign(at, { id: '', candidate: '' })
      recent.id = ''
      return got
    }, got => got.memory ? `Se borró «${p.name}», con su historial y su memoria.` : `Se borró «${p.name}», pero su memoria no. Se borrará al cerrar esta ventana.`, true)
    const tab = (id: string, text: string, open: () => HTMLElement | Promise<HTMLElement>) => ({ id, text, open })
    const news = h('p', { class: 'told', role: 'alert' }, told)
    return h('article', { class: 'project' }, told && news,
      h('div', { class: 'top' }, h('div', {}, h('h2', {}, p.name), h('p', { class: 'marks' }, h('span', {}, d.held.candidates ? plural(d.held.candidates, 'candidata', 'candidatas') : 'Sin candidatas'), d.memory ? h('span', {}, d.memory.on ? 'Memoria encendida' : 'Memoria apagada') : state('No se pudo leer su memoria', 'warn'),
        p.example && state('Proyecto inventado', 'warn'), !live && state('Archivado, solo lectura', 'warn'))),
        h('div', { class: 'tools' }, live && button('Cambiar el nombre', rename, { class: 'flat', 'data-keep': 'rename' }), button(live ? 'Archivar' : 'Recuperar', store, { class: live ? 'flat' : 'main', 'data-keep': 'archive' }), button('Borrar', wipe, { class: 'flat', 'data-keep': 'delete' }))),
      tabs(`Partes de ${p.name}`, [tab('candidates', 'Candidatas', () => candidates(d)), tab('compare', 'Comparar', () => compare(d)), tab('history', 'Historial', () => history(id)), tab('memory', 'Memoria', () => memory(d)), tab('agents', 'Agentes', () => agents(id))],
        at.tab, t => { if (t !== at.tab) news.remove(); at.tab = t }))
  }

  // --- candidates --------------------------------------------------------------------------------------------------------------------------
  const seek = () => shell.go({ view: 'explore' }), here = (candidate: string): Route => ({ view: 'projects', id: at.id, tab: at.tab, at: candidate })

  function candidates(d: Full): HTMLElement {
    if (!d.items.length) return empty('books', 'Este proyecto no tiene candidatas', 'Abre una ficha de la biblioteca y usa «Añadir a un proyecto». Entra solo la versión exacta que estés viendo.', d.project.state === 'active' ? ['Buscar en la biblioteca', seek] : undefined)
    const items = d.items, detail = h('div', { class: 'candidate', role: 'region', 'aria-label': 'Candidata elegida' }), names = h('ul', { class: 'panes' })
    const entry = (c: Candidate) => {
      const b = button('', () => pick(c), { 'data-keep': c.id, 'data-candidate': c.id })
      b.append(rose(c.questions, c.slot, { class: 'rose small', 'aria-hidden': 'true' }), h('span', { class: 'who' }, h('span', { class: 'name' }, called(c)), h('span', { class: 'quiet' }, exact(c)), h('span', { class: 'quiet' }, DECISION[c.review_state])), h('span', { class: 'unseen' }, spoken(c.questions)))
      return h('li', {}, b)
    }
    const pick = (c: Candidate) => {
      at.candidate = c.id
      for (const b of names.querySelectorAll<HTMLElement>('button')) b.dataset.candidate === c.id ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current')
      detail.replaceChildren(...about(d, c))
      for (const x of items) before.set(x.id, FIVE.map(k => x.questions[k].answer))
    }
    const more = button('Mostrar más candidatas', async () => {
      const next = await ask<Full>('projects.open', { id: at.id, offset: d.next ?? 0 })
      d.next = next.next
      items.push(...next.items); names.append(...next.items.map(entry)); more.hidden = d.next === null
    })
    more.hidden = d.next === null
    names.append(...items.map(entry))
    pick(items.find(c => c.id === at.candidate) ?? items[0])
    return h('div', {}, h('div', { class: 'glasshouse' }, h('div', { class: 'column' }, names, more, d.project.state === 'active' && button('Buscar más en la biblioteca', seek, { class: 'link' }),
      quiet('Cada vidrio contesta una pregunta distinta. Lleno es sí, vacío es no y punteado es que no se sabe. Ninguno enciende a otro.')), detail), missing())
  }

  function about(d: Full, c: Candidate): Node[] {
    const live = d.project.state === 'active', { id, revision } = d.project, name = full(c), big = rose(c.questions, c.slot, { class: 'rose big', role: 'img', 'aria-label': spoken(c.questions) }, undefined, before.get(c.id))
    const decide = (to: string, q: string, says: string, yes: string, told: string) => () => change(q, [h('p', {}, says), c.review_state === 'selected' && h('p', {}, 'Deja de estar seleccionada.'),
      c.has_plan && (to === 'rejected' || to === 'withdrawn') && h('p', {}, 'Su plan de instalación deja de valer, y no vuelve aunque cambies de opinión.'), quiet('No instala, no autoriza y no borra archivos copiados.')], yes,
      () => ask<{ review_state: string }>('projects.review', { id, candidate: c.id, to, revision }), () => told)
    const options: [string, string, string, string, string][] = [
      ['proposed', `¿Dejar ${name} como propuesta?`, 'Vuelve al principio: falta decidir.', 'Dejar como propuesta', `${name} vuelve a ser una propuesta.`],
      ['under_review', `¿Poner ${name} en revisión?`, 'Marca que se está mirando.', 'Poner en revisión', `Se puso ${name} en revisión.`],
      ['selected', `¿Seleccionar ${name}?`, 'Queda elegida para este proyecto, solo en esta versión exacta.', 'Seleccionar', `Se seleccionó ${name}. No se instaló ni se autorizó.`],
      ['rejected', `¿Rechazar ${name}?`, 'Sigue en la lista, como rechazada.', 'Rechazar', `Se rechazó ${name}.`],
      ['withdrawn', `¿Retirar ${name}?`, 'Sigue en la lista, pero ya no se considera.', 'Retirar', `Se retiró ${name}.`]]
    const decisions = () => h('div', { class: 'decisions', role: 'group', 'aria-label': `Decisión sobre ${name}` }, ...options.map(([to, ...rest]) => {
      const now = to === c.review_state
      return button(DECISION[to], now ? () => {} : decide(to, ...rest), { 'aria-pressed': String(now), 'data-keep': 'to-' + to })
    }))
    const trials = () => {
      const { reviews = 0, experiments = 0 } = c.evidence ?? {}, there = [reviews && plural(reviews, 'revisión declarada', 'revisiones declaradas'), experiments && plural(experiments, 'medición de prueba', 'mediciones de prueba')].filter(Boolean)
      return there.length ? h('p', { class: 'quiet' }, `En Evidencia hay ${there.join(' y ')} de esta versión. Eso no cambia esta respuesta. `,
        button('Ver en Evidencia', () => shell.go({ view: 'evidence', id: c.observation, from: here(c.id) }), { class: 'link' })) : null
    }
    const row = (k: Question) => {
      const a = c.questions[k], li = h('li', {}, rose(c.questions, null, { class: 'rose key', 'aria-hidden': 'true' }, k), h('div', {}, h('p', {}, h('strong', {}, ASKED[k]), ' ', state(ANSWER[a.answer], TONE[a.answer])), quiet(because(k, a)), k === 'selected' && live ? decisions() : null, k === 'evaluated' ? trials() : null))
      const look = (on: boolean) => { for (const p of big.querySelectorAll<SVGElement>('.pane')) p.classList.toggle('dim', on && p.dataset.pane !== k) }
      li.addEventListener('pointerenter', () => look(true)); li.addEventListener('pointerleave', () => look(false))
      return li
    }
    const take = () => change(`¿Quitar ${name} del proyecto?`, [h('p', {}, `Se borran de este proyecto ${name}, su motivo y su decisión${c.has_plan ? ', con su plan de instalación y sus comprobaciones' : ''}.`),
      quiet('En el historial queda una línea. La capacidad sigue en la biblioteca y no se desinstala nada.')], 'Quitar la candidata', async () => {
      const got = await ask<{ removed: boolean }>('projects.remove', { id, candidate: c.id, revision })
      at.candidate = ''
      return got
    }, () => `Se quitó ${name} del proyecto.`, true)
    const near = (n: Near) => h('li', {}, h('span', {}, exact(n)), h('span', { class: 'quiet' }, n.here ? 'También es candidata, por separado' : 'No es candidata aquí'))
    const parts: Child[] = [
      h('div', { class: 'subject' }, h('div', {}, h('h3', {}, called(c)), h('p', { class: 'quiet' }, swatch(c.slot), exact(c))), c.in_library ? button('Abrir su ficha', () => shell.go({ view: 'card', id: c.observation, from: here(c.id) }), { 'data-keep': 'card' }) : null),
      c.reason && h('blockquote', {}, c.reason.reason),
      c.reason?.injection_signals.length ? h('p', { class: 'warn' }, 'Este motivo parece dar instrucciones o contener código. MCL lo muestra tal cual y no lo obedece.') : null,
      h('div', { class: 'five' }, big, h('ul', {}, ...FIVE.map(row))),
      c.versions.length || c.twins.length ? h('div', { class: 'near' }, h('h4', {}, 'No la confundas'), c.versions.length ? h('div', {}, quiet('Otras versiones del mismo lugar'), h('ul', { class: 'plain' }, ...c.versions.map(near))) : null,
        c.twins.length ? h('div', {}, quiet('Se llama igual, pero viene de otro lugar'), h('ul', { class: 'plain' }, ...c.twins.map(near))) : null, d.near_complete ? null : quiet('Solo se buscó en una parte de la biblioteca.')) : null,
      live ? button('Quitar del proyecto', take, { class: 'flat', 'data-keep': 'remove' }) : null]
    return parts.filter(x => x instanceof Node)
  }

  /** Why two of the five have no button here, and what there is instead. */
  const missing = () => h('details', { class: 'missing' }, h('summary', {}, 'Por qué aquí no se autoriza ni se instala'),
    h('p', {}, h('strong', {}, 'Autorizar. '), 'MCL no puede comprobar quién está frente al teclado: cualquier programa de tu cuenta podría decir que eres tú. Por eso retiró la función de dar permisos, y nada la sustituye todavía.'),
    h('p', {}, h('strong', {}, 'Instalar. '), 'MCL no tiene instalador. Lo que ya existe, fuera de esta ventana, es preparar un plan exacto de archivos y comprobar si lo que tú copiaste a mano quedó igual. Esa comprobación es la que contesta «¿Está instalada?».'))

  // --- comparing --------------------------------------------------------------------------------------------------------------------------
  function compare(d: Full): HTMLElement {
    const items = d.items
    if (items.length < 2) return empty('scale', 'Hacen falta dos candidatas para comparar', 'Se ponen lado a lado, sin juntarlas y sin decir cuál es mejor.', d.project.state === 'active' ? ['Buscar en la biblioteca', seek] : undefined)
    const first = items.find(c => c.id === at.candidate) ?? items[0], others = items.filter(c => c !== first), like = others.filter(c => called(c) === called(first))      // the ones that are taken for each other come first
    const chosen = new Set([first, ...(like.length ? like : others).slice(0, like.length ? 3 : 1)].map(c => c.id)), out = h('div', { class: 'compared' })
    const boxes = items.map(c => {
      const box = h('input', { type: 'checkbox', ...(chosen.has(c.id) ? { checked: '' } : {}) })
      box.addEventListener('change', () => { box.checked ? chosen.add(c.id) : chosen.delete(c.id); void show() })
      return { id: c.id, box, label: h('label', {}, box, h('span', {}, called(c), h('span', { class: 'quiet' }, ` ${exact(c)}`))) }
    })
    let turn = 0
    async function show() {
      const mine = ++turn
      for (const { id, box } of boxes) box.disabled = chosen.size >= 4 && !chosen.has(id)
      if (chosen.size < 2) { out.replaceChildren(quiet('Marca al menos dos.')); return }
      const candidates = items.map(c => c.id).filter(id => chosen.has(id))
      let seen: Node[]
      try { seen = sideBySide(await ask<Compared>('projects.compare', { id: at.id, candidates })) } catch (e) { seen = [h('p', { class: 'why', role: 'alert' }, reason(e))] }
      if (mine === turn) out.replaceChildren(...seen)
    }
    void show()
    return h('div', { class: 'comparing' }, h('fieldset', {}, h('legend', {}, 'Elige de dos a cuatro'), ...boxes.map(b => b.label)), out)
  }
  function sideBySide(d: Compared): Node[] {
    const none = 'No se sabe', same = (k: string) => d.same[k] === null ? none : d.same[k] ? 'Sí' : 'No'
    const row = (text: string, k: string, value: (c: Column) => Child): Child[] => [text, ...d.columns.map(value), h('span', { class: d.same[k] === false ? 'differs' : 'quiet' }, same(k))]
    return [table('Candidatas lado a lado', ['Dato', ...d.columns.map(full), '¿Es igual?'], [
      row('Colección', 'collection', c => c.untrusted.collection ?? none), row('Versión declarada', 'declared_ref', c => declared(c.declared_ref) ?? 'Sin versión'), row('Huella del paquete', 'package_sha256', c => c.package_sha256 ? h('code', {}, c.package_sha256.slice(0, 12)) : none),
      row('Qué dice que hace', 'summary', c => c.untrusted.summary || 'Nada'), row('Licencia, según su autor', 'license', c => c.untrusted.license || 'No declarada'), row('Evidencia', 'evidence', c => !c.evidence || c.evidence === 'UNKNOWN' ? 'Sin evaluar' : c.evidence),
      row('En la biblioteca', 'audit_status', c => c.audit_status ? audit(c.audit_status) : 'Ya no está'), row('Decisión en el proyecto', 'review_state', c => DECISION[c.review_state] ?? c.review_state)]),
      ...(d.same_name.length ? [h('p', {}, 'Que se llamen igual no prueba que sean lo mismo. La huella sí distingue el contenido.')] : []), ...(d.same_place.length ? [h('p', {}, 'Hay versiones del mismo lugar. Siguen siendo candidatas distintas, cada una con su decisión.')] : []),
      quiet('MCL no las junta ni dice cuál es mejor. Si un dato no se sabe, tampoco se puede decir si es igual.')]
  }

  // --- history ----------------------------------------------------------------------------------------------------------------------------
  async function history(id: string): Promise<HTMLElement> {
    const d = await ask<{ items: Entry[]; total: number; example: boolean }>('projects.history', { id }), days = new Map<string, Entry[]>()
    for (const e of d.items) days.set(day(e.at), [...days.get(day(e.at)) ?? [], e])
    const who: Record<string, string> = { user: 'Desde tu cuenta', agent: 'Un programa que dijo ser un agente', system: 'MCL' }
    return h('div', { class: 'history' }, quiet(`${plural(d.total, 'línea', 'líneas')}, de la más nueva a la más antigua.${d.example ? ' Las primeras las escribió el ejemplo al cargarse.' : ''}${d.total > d.items.length ? ` Se muestran ${d.items.length}.` : ''}`),
      ...[...days].map(([name, entries]) => h('section', {}, h('h3', {}, name), h('ol', {}, ...entries.map(e => h('li', {}, h('time', { datetime: e.at }, hour(e.at)), h('span', {}, happened(e)), h('span', { class: 'quiet' }, who[e.actor] ?? e.actor)))))),
      quiet('El historial guarda qué se hizo, no quién eres: MCL no puede comprobarlo. Lo que se negó a hacer no aparece.'))
  }

  // --- memory -----------------------------------------------------------------------------------------------------------------------------
  async function memory(d: Full): Promise<HTMLElement> {
    if (!d.memory) return h('p', { class: 'warn' }, 'No se pudo leer el archivo de la memoria. Tus proyectos no cambiaron. Vuelve a abrir esta página para intentarlo otra vez.')
    const { id, name } = d.project, live = d.project.state === 'active', m = await ask<Remembered & { items: Memo[]; total: number; next: number | null }>('projects.memory', { id }), rows = h('div', { class: 'remembered' })
    const on = () => change(`¿Encender la memoria de «${name}»?`, [facts([['Qué guarda', 'Lo que tú anotes de una candidata: cuál y en qué versión, la fecha, cómo te fue y una nota, si la escribes.'], ['Qué no guarda', 'Búsquedas, archivos, código ni conversaciones. Esta ventana no anota nada por su cuenta.'],
      ['Dónde', 'En un archivo de MCL en este equipo, aparte de tus proyectos. No se envía a nadie. En esta ventana de prueba se borra al cerrarla.'], ['Cómo se quita', 'Apagarla deja de guardar y conserva lo anterior. Borrarla quita todo lo anotado y también este permiso.']])], 'Encender la memoria',
      () => ask<Remembered>('projects.remember', { id, on: true }), () => `Se encendió la memoria de «${name}».`)
    const off = () => change(`¿Apagar la memoria de «${name}»?`, [h('p', {}, 'Deja de guardar. Lo que ya anotaste se queda hasta que lo borres.')], 'Apagar la memoria', () => ask<Remembered>('projects.remember', { id, on: false }), () => `Se apagó la memoria de «${name}».`)
    const wipe = () => change(`¿Borrar la memoria de «${name}»?`, [h('p', {}, m.events ? `Se pierde lo anotado (${plural(m.events, 'anotación, con su nota', 'anotaciones, con sus notas')}) y el permiso para guardar. No se puede deshacer.` : 'No hay nada anotado. Se borra el permiso para guardar.'),
      quiet('Las candidatas y el historial del proyecto no cambian.')], 'Borrar la memoria', () => ask<{ events: number }>('projects.forget', { id }), got => `Se borró la memoria, con ${plural(got.events, 'anotación', 'anotaciones')}.`, true)
    const write = () => {
      let about = d.items.find(c => c.id === at.candidate)?.id ?? d.items[0].id, result = 'helped'
      const note = h('textarea', { rows: '3', maxlength: '500' })
      return change('Anotar cómo te fue', [field('Candidata', choice(d.items.map(c => [c.id, `${called(c)}, ${exact(c)}`]), about, v => { about = v })), field('Resultado', choice(Object.entries(RESULT), result, v => { result = v })),
        field('Nota (opcional)', note, 'Hasta 500 letras. No se aceptan rutas, correos ni claves.'), quiet('Se guarda como algo que tú dijiste. No cuenta como prueba ni como evaluación.')], 'Guardar la anotación',
        () => ask<Remembered>('projects.record', { id, candidate: about, result, note: tidy(note.value) }), () => 'Se guardó la anotación.')
    }
    const said = (e: Memo): Child[] => [full(e), e.kind === 'outcome' ? RESULT[e.result ?? ''] ?? e.result : KIND[e.kind] ?? e.kind, e.untrusted.note || 'Sin nota', `${day(e.at)}, ${hour(e.at)}`,
      e.actor === 'agent' ? 'Un programa que dijo ser un agente' : e.evidence === 'user_statement' ? 'Lo dijiste tú' : 'Desde tu cuenta']
    const all = [...m.items], older = button('Mostrar anteriores', async () => {
      const more = await ask<{ items: Memo[]; next: number | null }>('projects.memory', { id, before: m.next ?? undefined })
      all.push(...more.items); m.next = more.next; show()
    })
    const show = () => rows.replaceChildren(...(all.length ? [table('Lo que recuerda', ['Capacidad', 'Resultado', 'Nota', 'Fecha', 'De dónde sale'], all.map(said)), ...(m.next === null ? [] : [older])] : [h('p', {}, 'No hay nada anotado.')]))
    show()
    return h('div', { class: 'memory' }, h('div', { class: 'switch' }, h('h3', {}, m.on ? 'La memoria está encendida' : 'La memoria está apagada'),
      h('p', {}, m.on ? `La encendiste el ${day(m.since)}. Guarda solo lo que tú anotes aquí.` : m.events ? `La apagaste el ${day(m.off_since)}. Ya no guarda nada, pero conserva lo anterior.` : 'Mientras esté apagada, MCL no guarda nada de cómo te fue con las capacidades de este proyecto.'),
      h('div', { class: 'tools' }, m.on && live && d.items.length ? button('Anotar cómo te fue', write, { class: 'main', 'data-keep': 'write' }) : null, m.on ? button('Apagar la memoria', off, { 'data-keep': 'switch' }) : live && button('Encender la memoria', on, { 'data-keep': 'switch' }),
        m.since ? button('Borrar la memoria', wipe, { class: 'flat', 'data-keep': 'forget' }) : null), !m.on && !live && quiet('Para encenderla, recupera antes el proyecto.')), section('Lo que recuerda', rows))
  }

  // --- agents -----------------------------------------------------------------------------------------------------------------------------
  async function agents(id: string): Promise<HTMLElement> {
    const d = await ask<{ candidates: number; changes: number; grants: number; executions: number; tools: { name: string; read_only: boolean }[] }>('projects.agents', { id }), offers = `Ofrece ${plural(d.tools.length, 'consulta', 'consultas')}`
    return h('div', { class: 'agents' }, section('Qué se sabe de los agentes aquí', h('p', {}, 'Los proyectos no se conectan a ningún agente, así que aquí no se puede saber si hay uno trabajando. Solo se cuenta lo que quedó escrito en este proyecto.'),
      facts([['Candidatas que dijo proponer un agente', String(d.candidates)], ['Líneas del historial con esa etiqueta', String(d.changes)], ['Permisos registrados', String(d.grants)], ['Instalaciones hechas por MCL', String(d.executions)]]),
      quiet('La etiqueta la pone el programa que escribe. MCL no comprueba quién es.')),
      section('Consultar la biblioteca desde un agente', h('p', {}, 'MCP es una forma común de que un agente le haga preguntas a otro programa. MCL trae un servidor MCP para que un agente consulte la biblioteca.'),
        h('p', {}, d.tools.every(t => t.read_only) ? `${offers}, todas de solo lectura: con ellas un agente no puede cambiar tus proyectos.` : `${offers}, y no todas son de solo lectura.`),
        facts(d.tools.map(t => [TOOL[t.name] ?? t.name, h('code', {}, t.name)])),
        h('p', {}, 'Se configura fuera de esta ventana, en la aplicación del agente, y solo si tú lo decides. Si al hacerlo activas la actividad, Campus muestra sus consultas mientras lo miras.')))
  }

  await paint()
  return { title: 'Proyectos', node: sheet }
}
