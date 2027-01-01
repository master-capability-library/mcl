// What was reviewed in one exact version, by whom and how far, and what nobody looked at: the sheet of mcl_trust. Owner: evidence.
import { addToProject } from '../add.js'
import { ask } from '../bridge.js'
import { button, h, type Child } from '../dom.js'
import type { Shell } from '../page.js'
import type { Book, Books, Foreign } from '../types.js'
import { empty, failed, field, quiet, section, state } from '../ui.js'
import { declared as refOf, onlyDay, plural } from '../words.js'
import { list, named, POINT, SIGNAL, STATE, which, WHO } from './evidence-words.js'

const looked = (n: number) => `${n === 1 ? 'Se miró' : 'Se miraron'} ${n}`

interface Reviewed { items: { book: Book; reviews: number; points: number; looked_at: number; finding: number; disagreement: number }[]; gone: number; records: number }
interface Declared { review: string; declared_by: string; state: string; checked_on: string; untrusted: Foreign & { scope: string | null; evidence: string[]; withheld: number } }
interface Point { id: string; states: string[]; disagreement: boolean; signals: string[]; declared: Declared[] }
interface Sheet {
  book: Book; package_sha256: string; points: Point[]; looked_at: number; reviews: { digest: string; declared_by: string; recorded_at: string }[]
  history: { digest: string; declared_by: string; recorded_at: string; version: string; same_place: boolean; looked_at: number; finding: number; book: Book | null }[]; later: (Book | null)[] | null; experiments: string[]
}

export async function trust(shell: Shell, id?: string): Promise<HTMLElement> {
  const { items, records } = await ask<Reviewed>('evidence.reviewed'), box = h('div', { class: 'whole' }), found = h('ul', { class: 'picks' })
  const row = (b: Book, note: string) => {
    const r = button('', () => show(b.id, true), { class: 'pick', 'data-id': b.id })
    r.append(h('span', { class: 'what' }, named(b)), h('span', { class: 'quiet' }, which(b)), h('span', { class: 'quiet' }, note))
    return h('li', {}, r)
  }
  const reviewed = items.map(i => row(i.book, `${looked(i.looked_at)} de ${i.points} puntos${i.finding ? `, ${plural(i.finding, 'con hallazgo', 'con hallazgos')}` : ''}${i.disagreement ? '. Dos revisiones no coinciden' : ''}`))
  let turn = 0, asked = 0, open = ''
  const mark = () => index.querySelectorAll<HTMLElement>('.pick').forEach(r => r.dataset.id === open ? r.setAttribute('aria-current', 'true') : r.removeAttribute('aria-current'))
  async function show(which: string, go = false) {
    const mine = ++turn
    open = which
    mark()
    let node: HTMLElement
    try { node = sheet(shell, await ask<Sheet>('evidence.sheet', { id: which }), i => show(i, true)) } catch (e) { node = failed(e, () => show(which)) }
    if (mine !== turn) return
    box.replaceChildren(node)
    if (go) box.querySelector<HTMLElement>('h2')?.focus()
  }
  const search = h('input', { type: 'search', maxlength: '120', autocomplete: 'off', spellcheck: 'false' })
  let wait = 0
  search.addEventListener('input', () => { window.clearTimeout(wait); wait = window.setTimeout(look, 250) })
  async function look() {
    const query = search.value.trim(), mine = ++asked
    if (!query) return found.replaceChildren()
    let rows: HTMLElement[]
    try { const b = await ask<Books>('library.books', { query, match: 'any' }); rows = b.items.slice(0, 6).map(i => row(i, '')) } catch (e) { rows = [h('li', {}, failed(e))] }
    if (mine !== asked) return
    found.replaceChildren(...(rows.length ? rows : [h('li', { class: 'quiet' }, 'Ninguna versión contiene esas palabras.')]))
    mark()
  }
  const index = h('div', { class: 'index' }, section('Con una revisión declarada', quiet(`${items.length} de ${plural(records, 'versión', 'versiones')} de la biblioteca. De las demás no se sabe nada.`), h('ul', { class: 'picks' }, ...reviewed)),
    h('section', {}, field('Buscar otra versión', search), found))
  const start = id ?? items[0]?.book.id
  if (start) await show(start)
  else box.append(empty('scale', 'Nadie ha revisado nada todavía', 'Busca una versión para ver qué quedaría por mirar en ella.'))
  return h('div', { class: 'desk' }, index, box)
}

function sheet(shell: Shell, d: Sheet, open: (id: string) => void): HTMLElement {
  const total = d.points.length, findings = d.points.filter(p => p.states.includes('FINDING')).length, split = d.points.filter(p => p.disagreement), name = d.book.untrusted.name || 'Sin nombre'
  const link = (b: Book) => button(`${b.untrusted.name || 'Sin nombre'} ${refOf(b.declared_ref) ?? ''}`, () => open(b.id), { class: 'link' }), later = (d.later ?? []).filter(b => b !== null)
  return h('article', {}, h('h2', { tabindex: '-1' }, named(d.book)), h('p', { class: 'quiet' }, `Versión ${which(d.book)}`),
    h('p', { class: 'verdict' }, d.reviews.length ? `${looked(d.looked_at)} de ${total} puntos, en ${plural(d.reviews.length, 'revisión declarada', 'revisiones declaradas')}. ${findings ? `Hay hallazgos en ${plural(findings, 'punto', 'puntos')}.` : 'No se declaró ningún hallazgo.'}`
      : `Nadie ha declarado una revisión de esta versión exacta. No se sabe nada de sus ${total} puntos.`),
    split.length > 0 && h('p', {}, `Las revisiones no coinciden en ${split.map(p => `«${POINT[p.id] ?? p.id}»`).join(' ni en ')}. MCL no elige entre ellas: aquí están las dos.`),
    h('div', { class: 'with' }, h('div', {}, h('ol', { class: 'punched', 'aria-label': `Los ${total} puntos de una revisión` }, ...d.points.map(point)), quiet('Una muesca abierta es un punto que alguien miró. Un agujero entero, uno que nadie ha mirado. Mirar no es aprobar.')),
      h('div', { class: 'aside' }, h('div', { class: 'do' }, addToProject(shell, d.book.id, name), button('Abrir su ficha', () => shell.go({ view: 'card', id: d.book.id, from: { view: 'evidence', id: d.book.id } }))),
        section('Qué deja de valer', h('p', {}, 'Esto habla solo del contenido con esta huella: ', h('code', {}, d.package_sha256.slice(0, 16)), '. Si cambia un archivo, cambia la huella y hay que revisar de nuevo.'),
          later.length > 0 && h('p', {}, 'Ya hay una versión posterior: ', ...later.flatMap((b, i) => [i ? ', ' : null, link(b!)]), '. Lo que se miró aquí no pasa a ella.')),
        d.history.length > 0 && section('Revisiones que no cuentan aquí', list(d.history.map(x => h('span', {}, x.book ? link(x.book) : 'Una versión que ya no está', x.book && !x.same_place ? ` de ${x.book.untrusted.collection ?? 'otro lugar'}` : '',
          x.version === 'UNKNOWN' ? '. No se sabe si es la misma versión.' : x.same_place ? '. Es otra versión.' : '. Solo se llama igual.')))),
        d.experiments.length > 0 && section('Evaluaciones de esta versión', button(`Ver ${plural(d.experiments.length, 'evaluación', 'evaluaciones')}`, () => shell.go({ view: 'evidence', tab: 'evaluations', at: d.experiments[0] }), { class: 'link' })))))
}

function point(p: Point): HTMLElement {
  const looked = p.declared.length > 0, one = p.states.length === 1
  return h('li', { 'data-looked': String(looked), ...(p.states.includes('FINDING') ? { 'data-finding': '' } : {}) }, h('h3', {}, POINT[p.id] ?? p.id), looked ? one && state(...STATE[p.states[0]]) : h('span', { class: 'quiet' }, STATE.NOT_CHECKED[0]),
    p.disagreement && state('Las revisiones no coinciden', 'warn'), ...p.declared.map(d => declared(d, !one)),
    p.signals.length > 0 && h('p', { class: 'warn' }, `MCL encontró que ${p.signals.map(s => SIGNAL[s] ?? s).join(' y que ')}. Es una coincidencia de texto, no un hallazgo.`))
}
/** What somebody declared. The scope and the evidence are texts of somebody else. */
function declared(d: Declared, own: boolean): HTMLElement {
  const u = d.untrusted, gone: Child = u.withheld > 0 && h('p', { class: 'quiet' }, `${plural(u.withheld, 'texto no se muestra', 'textos no se muestran')}: parece privado.`)
  return h('div', { class: 'declared' }, own && state(...STATE[d.state]), ...u.evidence.map(e => h('q', {}, e)), h('p', { class: 'quiet' }, u.scope && h('span', {}, `Qué se miró: ${u.scope} `), `Lo declara ${WHO[d.declared_by] ?? d.declared_by}, ${onlyDay(d.checked_on)}.`), gone,
    u.injection_signals.length > 0 && h('p', { class: 'warn' }, 'Este texto parece dar órdenes. MCL lo muestra tal cual y no lo obedece.'))
}
