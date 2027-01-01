// Explore: the search of the engine, one chosen record beside the list, and two or three exact versions side by side. Owner: explore.
//
// The order is the engine's, and nothing here puts one record before another. The engine has no filter by collection or by license: those
// two are applied to the records that were looked at, and the page says how many they were while there are more.
import { addToProject } from '../add.js'
import { ask, BridgeError } from '../bridge.js'
import { button, h, type Child } from '../dom.js'
import { sideways } from '../markdown.js'
import type { Page, Route, Shell } from '../page.js'
import type { Book, Books, Collection } from '../types.js'
import { choice, empty, facts, failed, notice, page, quiet, section, state, swatch, title } from '../ui.js'
import { audit, backTo, CHANGED, day, declared, kindOf, KINDS, nameOf, plural, signalsOf, UNCERTAIN, version } from '../words.js'
import type { Card } from './card.js'

/** `kinds` counts the whole search, whatever kind was chosen, so that another one can be; the rest is counted over the chosen one. */
interface Facets { looked: number; complete: boolean; kinds: { kind: string; records: number; at_least: boolean }[]; collections: Collection[]; without_collection: number; version: Record<'immutable' | 'not_pinned' | 'unknown', number>; license: { declared: number; missing: number }; checked: number }
interface Change { changed: string[]; skill_md_changed: boolean; untrusted: { description_changes?: { op: 'same' | 'removed' | 'added'; text: string }[]; description_changes_exact?: boolean } }
interface Sift { match: string; kind: string; version: string; collection: string; license: string }                    // '' is all of them; a collection is '=' and its name, or '-' for the ones without one
const ALL: Sift = { match: 'any', kind: '', version: '', collection: '', license: '' }, MOST = 3
const WORDS = { INVALID_ARGUMENT: 'Escribe entre una y dieciséis palabras. Los signos sueltos no cuentan.' }
let left: { query?: string; sift: Sift; loaded: number } | null = null       // how the list was, to come back to it
const picked = new Map<string, Book>()                          // by id: put aside to compare, also from one search to another

const label = (b: Book) => `${nameOf(b)}, ${kindOf(b)}, ${version(b.declared_ref)}, ${b.untrusted.collection ?? 'sin colección'}`
const tail = (b: Book) => b.id.slice(-8)                        // the end of its identifier: what tells two that say the same of themselves

export async function open(shell: Shell, route: Route): Promise<Page> {
  if (route.tab === 'compare') return compare(shell, route)
  const query = route.query, several = (query?.match(/[\p{L}\p{N}]+/gu) ?? []).length > 1
  const back = route.at !== undefined && left && left.query === query ? left : null, sift: Sift = { ...(back?.sift ?? ALL) }
  let items: Book[] = [], options: HTMLElement[] = [], next: string | null = null, total: Books['total'] = null, none: Books['none'] = null, looked = 0, now = -1, turn = 0, chosen = 0
  const cards = new Map<string, Card>(), said = new Map<string, number>()
  const here = (): Route => ({ view: 'explore', query, at: items[now]?.id ?? '' })
  const load = (cursor?: string) => ask<Books>('library.books', { query, cursor, match: several ? sift.match : undefined, kind: sift.kind || undefined, version: sift.version || undefined, collection: sift.collection ? sift.collection.slice(1) : undefined, license: sift.license || undefined })
  const count = () => ask<Facets>('library.facets', { query, match: several ? sift.match : undefined, kind: sift.kind || undefined })

  const list = h('ul', { class: 'results', role: 'listbox', tabindex: '0', 'aria-label': 'Registros' }), more = h('div', { class: 'more' }), tally = h('p', { class: 'told' }), found = h('div', { class: 'found' })
  const side = h('div', { class: 'chosen' }), tray = h('div', { class: 'tray' }), sifts = h('div', { class: 'sift', role: 'group', 'aria-label': 'Filtros' })
  let [first, seen] = await Promise.all([load(), count()])

  // ---- the list
  function take(d: Books) {
    looked += d.looked
    if (d.total) { total = d.total; none = d.none }
    next = d.next_cursor
    for (const b of d.items) {
      const i = items.push(b) - 1, el = h('li', { id: 'found-' + i, role: 'option', 'aria-selected': 'false', 'aria-label': `${label(b)}, ${audit(b.audit_status).toLowerCase()}`,
        'aria-description': b.untrusted.summary || 'Sin descripción' }, swatch(b.slot), h('div', { class: 'what' }, h('span', { class: 'name' }, nameOf(b)), h('p', {}, b.untrusted.summary || 'Sin descripción.')),
        h('div', { class: 'where' }, h('span', { class: 'kind' }, kindOf(b)), h('span', { class: 'place' }, b.untrusted.collection ?? 'Sin colección')), h('span', { class: 'ref' }, declared(b.declared_ref) ?? 'Sin versión'), h('span', { class: 'mark' }))
      el.addEventListener('click', () => select(i))
      el.addEventListener('dblclick', () => go(i))
      options.push(el)
      list.append(el)
      const twin = said.get(label(b))                           // the same name, kind, version and collection: only the content is another
      for (const k of twin === undefined ? [] : [twin, i]) if (!options[k].querySelector('.tail')) {
        options[k].querySelector('.ref')!.append(h('code', { class: 'tail' }, tail(items[k])))
        options[k].setAttribute('aria-label', `${options[k].getAttribute('aria-label')}, registro ${tail(items[k])}`)
      }
      said.set(label(b), twin ?? i)
    }
  }
  const go = (i: number) => shell.go({ view: 'card', id: items[i].id, from: here() })
  function select(i: number) {
    options[now]?.setAttribute('aria-selected', 'false')
    now = i
    chosen++
    if (i < 0) list.removeAttribute('aria-activedescendant')
    else {
      options[i].setAttribute('aria-selected', 'true')
      list.setAttribute('aria-activedescendant', options[i].id)
      options[i].scrollIntoView({ block: 'nearest' })
    }
    side.replaceChildren(i < 0 ? about() : slip(items[i]))
  }
  list.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return
    const to = { ArrowDown: now + 1, ArrowUp: now < 0 ? 0 : now - 1, PageDown: now + 10, PageUp: now - 10, Home: 0, End: items.length - 1 }[e.key]
    if (to !== undefined && items.length) select(Math.max(0, Math.min(items.length - 1, to)))
    else if (e.key === 'Enter' && now >= 0) go(now)
    else if (e.key === ' ' && now >= 0) pick(items[now])
    else return
    e.preventDefault()
  })

  /** What was found, in words. A count over a part of the search says over which part. */
  function told(): string {
    const some = (value: number, least: boolean) => (least ? 'más de ' : '') + plural(value, 'registro', 'registros'), all = total ? some(total.value, total.at_least) : 'los registros'
    const whole = sift.kind && !sift.version && total ? some(seen.kinds.reduce((n, k) => n + k.records, 0), seen.kinds.some(k => k.at_least)) : null       // of every kind: the total of the engine is only of the chosen one
    if (!sift.collection && !sift.license) return whole ? `${total!.at_least ? 'Más de ' : ''}${total!.value.toLocaleString('es-MX')} de ${whole}` : all[0].toUpperCase() + all.slice(1)
    return !next && whole ? `${items.length.toLocaleString('es-MX')} de ${whole}` : next ? `${plural(items.length, 'registro', 'registros')} entre los primeros ${looked.toLocaleString('es-MX')} de ${all}` : `${items.length.toLocaleString('es-MX')} de ${all}`
  }
  function draw() {
    const review = !seen.looked || seen.checked || !items.length ? '' : !seen.complete ? `En la biblioteca, los primeros ${seen.looked.toLocaleString('es-MX')} figuran sin revisar.` : items.length === 1 && !next ? 'En la biblioteca figura sin revisar.' : 'En la biblioteca figuran sin revisar.'
    tally.replaceChildren(h('strong', {}, told() + '.'), review && ' ' + review)          // two whole sentences: each one can be read, or go in a line, by itself
    marks()
    const nothing = !items.length
    more.replaceChildren()
    if (next) more.append(h('p', { class: 'quiet' }, nothing ? `Ninguno de los ${looked} que se miraron cumple los filtros, pero hay más.` : ''), button(nothing ? 'Mirar los siguientes' : 'Mostrar más', further, { class: 'next' }))
    const plain = !sift.kind && !sift.version && !sift.collection && !sift.license
    found.replaceChildren(...(nothing && plain ? [] : [tally]), ...(nothing && !next ? [missing()] : nothing ? [] : [list, query ? quiet('Primero, los que se llaman como tu búsqueda; después, por coincidencia de palabras. El orden no dice nada de su calidad ni de su seguridad.') : quiet('En el orden en que se importaron.')]), more)
    options[now]?.scrollIntoView({ block: 'nearest' })
  }
  async function further() {
    const mine = turn, b = more.querySelector('button')!, at = items.length
    b.disabled = true
    b.textContent = 'Buscando más'
    more.setAttribute('aria-busy', 'true')
    try {
      const d = await load(next!)
      if (mine !== turn) return
      take(d); draw(); list.focus({ preventScroll: true })
      shell.say(items.length > at ? `${plural(items.length - at, 'registro más', 'registros más')}. ${told()}` : 'No hay más que cumplan los filtros.')
    } catch (e) {
      if (mine !== turn) return
      const stale = e instanceof BridgeError && e.code === 'CURSOR_STALE'
      more.replaceChildren(stale ? notice('La biblioteca cambió mientras veías la lista.', 'Lo que ves es de antes. Empieza otra vez para no mezclar las dos.', 'CURSOR_STALE', ['Empezar otra vez', again]) : failed(e, further, WORDS))
    } finally { more.removeAttribute('aria-busy') }
  }
  /** The first page again: another filter, or the library changed. */
  async function again() {
    const mine = ++turn
    found.setAttribute('aria-busy', 'true')
    try {
      const d = await load(), counted = await count()
      if (mine !== turn) return
      items = []; options = []; said.clear(); looked = 0; next = null; seen = counted
      list.replaceChildren(); take(d); filters(); select(-1); draw()
      shell.say(told())
    } catch (e) { if (mine === turn) found.replaceChildren(failed(e, again, WORDS)) } finally { if (mine === turn) found.removeAttribute('aria-busy') }
  }
  function missing(): HTMLElement {
    const free = () => { Object.assign(sift, ALL); again() }
    if (sift.kind || sift.version || sift.collection || sift.license) return notice('Ningún registro cumple esos filtros.', 'Quita alguno, o cámbialo.', '', ['Quitar los filtros', free])
    if (!query) return empty('books', 'Tu biblioteca está vacía.', 'Aquí aparecerán las capacidades que importes.', ['Ir a la colección', () => shell.go({ view: 'collection' })])
    const gone = none?.missing ?? []
    return notice('Ningún registro contiene esas palabras.', h('div', { class: 'try' }, gone.length > 0 && h('p', {}, gone.length === 1 ? `Ningún registro usa la palabra «${gone[0]}».` : `Ningún registro usa estas palabras: ${gone.map(w => `«${w}»`).join(', ')}.`),
      h('p', {}, 'La búsqueda compara palabras enteras: no entiende sinónimos ni traduce. Prueba con:'), h('ul', { class: 'dots' }, h('li', {}, 'una sola palabra'), h('li', {}, 'el nombre de la capacidad'), h('li', {}, 'la misma palabra en inglés o en plural'))), '',
      none?.any ? ['Buscar con alguna de las palabras', () => { sift.match = 'any'; again() }] : ['Ver toda la biblioteca', () => shell.go({ view: 'explore' })])
  }

  // ---- filters: what each one would leave, counted over what was looked at
  function filters() {
    if (!seen.looked && !several && !sift.kind) { sifts.remove(); return }
    const one = (text: string, key: keyof Sift, all: string, list: [string, string, number][], more = !seen.complete) => {
      if (sift[key] && !list.some(([v]) => v === sift[key])) list.push([sift[key], sift[key] === '-' ? 'Sin colección' : sift[key].slice(1), 0])      // it was chosen before another filter left it without records
      const el = choice([['', all], ...list.map(([v, t, c]) => [v, `${t} (${c.toLocaleString('es-MX')}${more ? ' o más' : ''})`] as [string, string])], sift[key], v => { sift[key] = v; again() })
      list.forEach(([v, , c], i) => { if (!c && !more && v !== sift[key]) el.options[i + 1].disabled = true })
      return h('label', {}, text, el)
    }
    const v = seen.version, of = (code: string) => seen.kinds.find(k => k.kind === code)?.records ?? 0
    sifts.replaceChildren(...[
      several && h('label', {}, 'Palabras', choice([['any', 'Alguna'], ['all', 'Todas']], sift.match, x => { sift.match = x; again() })),
      one('Tipo', 'kind', 'Todos', Object.entries(KINDS).map(([code, name]) => [code, name, of(code)] as [string, string, number]), seen.kinds.some(k => k.at_least)),
      one('Colección', 'collection', 'Todas', [...seen.collections.map(c => ['=' + c.untrusted.name, c.untrusted.name!, c.records] as [string, string, number]), ...(seen.without_collection ? [['-', 'Sin colección', seen.without_collection] as [string, string, number]] : [])]),
      one('Versión', 'version', 'Todas', [['not_pinned', 'La declara', v.not_pinned], ['unknown', 'No la declara', v.unknown]]),
      one('Licencia', 'license', 'Todas', [['declared', 'La declara', seen.license.declared], ['missing', 'No la declara', seen.license.missing]]),
      (sift.kind || sift.version || sift.collection || sift.license) && button('Quitar los filtros', () => { Object.assign(sift, { ...ALL, match: sift.match }); again() }, { class: 'link' })].filter(x => !!x) as Node[])
  }

  // ---- beside the list
  function about(): HTMLElement | string {
    if (!seen.looked) return ''
    const kinds = seen.kinds.filter(k => !sift.kind || k.kind === sift.kind)
    const part = (n: number, one: string, many: string) => n > 0 && h('li', {}, `${n} ${n === 1 ? one : many}`)
    return h('div', { class: 'about' }, h('h2', {}, query ? 'En esta búsqueda' : 'En tu biblioteca'),
      h('ul', { class: 'plain' }, ...seen.collections.map(c => h('li', {}, swatch(c.slot), h('span', {}, c.untrusted.name), h('b', {}, String(c.records)))), seen.without_collection > 0 && h('li', {}, swatch(null), h('span', {}, 'Sin colección'), h('b', {}, String(seen.without_collection)))),
      seen.kinds.length > 1 && h('ul', { class: 'plain', 'aria-label': 'Por tipo' }, ...kinds.map(k => h('li', {}, h('span', {}, kindOf(k)), h('b', {}, k.records.toLocaleString('es-MX'))))),
      h('ul', { class: 'gaps' }, part(seen.version.unknown, 'no declara versión', 'no declaran versión'), part(seen.license.missing, 'no declara licencia', 'no declaran licencia')),
      !seen.complete && quiet(`Contado sobre los primeros ${seen.looked}.`),
      items.length > 0 && h('p', { class: 'keys quiet' }, 'Elige un registro para verlo aquí. Con el teclado: ', h('b', {}, 'flechas'), ' para moverte, ', h('b', {}, 'Entrar'), ' para abrir su ficha, ', h('b', {}, 'Espacio'), ' para comparar.'))
  }
  function slip(b: Book): HTMLElement {
    const mine = chosen, rest = h('div', { class: 'rest', 'aria-busy': 'true' }), compared = button('', () => pick(b), { class: 'compare' })
    compared.textContent = picked.has(b.id) ? 'Quitar de la comparación' : 'Poner para comparar'
    const fill = (d: Card) => {
      const at = d.versions.findIndex(v => v.this), odd = signalsOf(d.untrusted).length
      rest.replaceChildren(facts([['Licencia', d.license.status === 'DECLARED' && d.untrusted.license ? `${d.untrusted.license}, según su autor` : 'No la declara'], ['Revisión', audit(d.audit_status)], ['Evidencia', d.evidence.level === 'UNKNOWN' ? 'Sin evaluar' : d.evidence.level],
        ...(d.part_of ? [['Forma parte de', nameOf(d.part_of)] as [string, Child]] : []), ...(d.brings.length ? [['Trae', `${plural(d.brings.length, 'registro', 'registros')} de tu biblioteca`] as [string, Child]] : []),
        ...(d.versions.length > 1 ? [['Versiones', `${d.versions.length} en este lugar; esta es la ${at + 1}.ª`] as [string, Child]] : []), ...(d.same_name.length ? [['Mismo nombre', `${plural(d.same_name.length, 'registro', 'registros')} fuera de este lugar`] as [string, Child]] : []),
        ['Huella', h('code', {}, d.versions[at]?.package_sha256.slice(0, 12) ?? 'No disponible')]]), odd ? h('p', { class: 'warn' }, UNCERTAIN.DECLARED_RISK_SIGNALS) : '')
    }
    const ready = cards.get(b.id)
    if (ready) { fill(ready); rest.removeAttribute('aria-busy') } else window.setTimeout(async () => {      // not for each record that the arrows pass over
      if (mine !== chosen) return
      try { const d = await ask<Card>('library.card', { id: b.id }); cards.set(b.id, d); if (mine === chosen) fill(d) } catch (e) { if (mine === chosen) rest.replaceChildren(failed(e, () => select(now))) }
      rest.removeAttribute('aria-busy')
    }, 110)
    return h('article', { class: 'slip', 'data-theme': 'light', 'data-slot': String(b.slot ?? 'other'), 'aria-label': 'Registro elegido' }, h('h2', {}, nameOf(b)), h('p', { class: 'quiet' }, `${kindOf(b)}, ${b.untrusted.collection ?? 'Sin colección'}, ${version(b.declared_ref)}`),
      h('p', { class: 'says' }, b.untrusted.summary ? b.untrusted.summary + (b.untrusted.truncated.includes('summary') ? '…' : '') : 'Su autor no escribió una descripción.'), rest,
      h('div', { class: 'deeds' }, button('Abrir ficha', () => shell.go({ view: 'card', id: b.id, from: here() }), { class: 'main' }), addToProject(shell, b.id, nameOf(b)), compared))
  }

  // ---- what was put aside to compare
  function pick(b: Book) {
    if (picked.has(b.id)) picked.delete(b.id)
    else if (picked.size === MOST) { shell.say('Ya hay tres para comparar. Quita una antes.'); basket('Ya hay tres. Quita una para poner otra.'); return }
    else picked.set(b.id, b)
    shell.say(picked.has(b.id) ? `${label(b)}, para comparar. ${picked.size} de ${MOST}.` : `${label(b)} ya no está para comparar.`)
    repaint()
  }
  const marks = () => options.forEach((el, i) => { el.querySelector('.mark')!.textContent = picked.has(items[i].id) ? 'Para comparar' : '' })
  function repaint() {
    marks()
    const b = side.querySelector<HTMLElement>('.compare')
    if (b && items[now]) b.textContent = picked.has(items[now].id) ? 'Quitar de la comparación' : 'Poner para comparar'
    basket()
  }
  function basket(why = '') {
    tray.replaceChildren()
    if (!picked.size) return
    tray.append(h('h2', {}, 'Para comparar'), h('ul', {}, ...[...picked.values()].map(b => h('li', {}, h('div', {}, h('span', {}, `${nameOf(b)}, ${version(b.declared_ref)}`), h('p', { class: 'quiet' }, `${b.untrusted.collection ?? 'Sin colección'}, `, h('code', {}, tail(b)))),
      button('Quitar', () => { picked.delete(b.id); repaint(); list.focus({ preventScroll: true }) }, { class: 'link', 'aria-label': `Quitar ${label(b)}, registro ${tail(b)}` })))),
      why ? h('p', { class: 'warn' }, why) : '', picked.size > 1 ? button(`Comparar ${picked.size} versiones`, () => shell.go({ view: 'explore', tab: 'compare', query, id: [...picked.keys()].join(' '), from: here() }), { class: 'main' }) : quiet('Pon otra para compararlas.'))
  }

  take(first)
  while (back && next && items.length < back.loaded) take(await load(next))
  filters()
  const at = route.at ? items.findIndex(b => b.id === route.at) : -1
  select(at)
  draw()
  basket()
  const split = h('div', { class: 'split' }, found, h('aside', { 'aria-label': 'Detalle' }, side, tray))
  split.addEventListener('keydown', e => { if (e.key === 'Escape' && now >= 0) { e.preventDefault(); select(-1); list.focus({ preventScroll: true }) } })
  const node = page('explore', h('div', { class: 'bar' }, title(query ? `Resultados de «${query}»` : 'Explorar'), h('span', { class: 'gap' }), query && button('Ver todo', () => shell.go({ view: 'explore' })),
    button('Gestionar la colección', () => shell.go({ view: 'collection' })), button('Ver la sala', () => shell.go({ view: 'campus' }))), sifts, split)
  return { title: query ? `Resultados de «${query}»` : 'Explorar', node, focus: at >= 0 ? list : undefined, leave() { turn++; left = { query, sift, loaded: items.length } } }
}

/** The same rows for each version. A row that differs says so with a word. Nothing here says which one is better. */
async function compare(shell: Shell, route: Route): Promise<Page> {
  const from: Route = route.from ?? { view: 'explore' }, ids = [...new Set((route.id ?? '').split(' ').filter(Boolean))].slice(0, MOST)
  let cards: Card[] = [], lost = 0
  for (const id of ids) try { cards.push(await ask<Card>('library.card', { id })) } catch (e) { if (!(e instanceof BridgeError) || e.code !== 'NOT_FOUND') throw e; lost++; picked.delete(id) }
  const crumb = h('div', { class: 'crumb' }, button(backTo(from), () => shell.go(from), { class: 'link' })), gone = lost > 0 && notice(lost === 1 ? 'Una de las que elegiste ya no está en la biblioteca.' : 'Varias de las que elegiste ya no están en la biblioteca.')
  const wrap = (...body: Child[]): Page => {
    const node = page('explore', crumb, h('div', { class: 'bar' }, title('Comparar versiones')), gone, ...body)
    node.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); shell.go(from) } })
    return { title: 'Comparar versiones', node }
  }
  if (cards.length < 2) return wrap(notice('Hacen falta dos versiones para comparar.', 'Elígelas en la lista con el botón «Poner para comparar».', '', ['Ir a la lista', () => shell.go({ view: 'explore' })]))

  const order = cards[0].versions.map(v => v.id), together = cards.every(d => order.includes(d.id))
  if (together) cards = cards.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id))       // as they came in
  const hash = (d: Card, ...methods: string[]) => d.hashes.find(x => methods.includes(x.method))?.digest ?? 'No disponible'
  const rows: [string, (d: Card) => string | string[], string?][] = [
    ['Nombre', nameOf, 'name'], ['Tipo', kindOf], ['Colección', d => d.untrusted.collection ?? 'Sin colección'], ['Ruta de origen', d => d.untrusted.path || 'No disponible', 'path'], ['Versión declarada', d => declared(d.declared_ref) ?? 'No la declara'],
    ['Descripción', d => d.untrusted.summary || 'Su autor no escribió ninguna.', 'summary'], ['Licencia', d => d.license.status === 'DECLARED' && d.untrusted.license ? `${d.untrusted.license}, según su autor` : 'No la declara', 'license'],
    ['Revisión', d => audit(d.audit_status)], ['Evidencia', d => d.evidence.level === 'UNKNOWN' ? 'Sin evaluar' : d.evidence.level], ['Señales en su archivo', d => signalsOf(d.untrusted).length ? signalsOf(d.untrusted) : 'Ninguna encontrada'],
    ['Lo que no se sabe', d => d.uncertainty.map(c => UNCERTAIN[c] ?? c)], ['Importada', d => day(d.imported_at)], ['Huella del archivo principal', d => hash(d, 'local-skill-md-sha256', 'local-manifest-sha256')], ['Huella del paquete', d => hash(d, 'local-package-sha256-v1')]]
  const differ: string[] = [], body = rows.map(([name, value, key]) => {
    const all = cards.map(value), same = all.every(v => String(v) === String(all[0])), cut = same && !!key && cards.some(d => d.untrusted.truncated.includes(key))
    if (!same) differ.push(name.toLowerCase())
    return h('tr', same ? {} : { class: 'differs' }, h('th', { scope: 'row' }, name, h('span', { class: 'word' }, cut ? 'Igual en lo que se muestra' : same ? 'Igual' : 'Distinto')),
      ...all.map(v => h('td', {}, Array.isArray(v) ? h('ul', { class: 'dots' }, ...v.map(x => h('li', {}, x))) : name.startsWith('Huella') || key === 'path' ? h('code', {}, v) : v)))
  })
  const heads = cards.map(d => h('th', { scope: 'col', 'data-slot': String(d.slot ?? 'other') }, button(nameOf(d), () => shell.go({ view: 'card', id: d.id, from: route }), { class: 'link', 'aria-label': `Abrir la ficha de ${label(d)}` }),
    h('span', { class: 'quiet' }, `${kindOf(d)}, ${version(d.declared_ref)}, ${d.untrusted.collection ?? 'sin colección'}`), cards.length > 2 && button('Quitar', () => { picked.delete(d.id); shell.go({ ...route, id: cards.filter(x => x !== d).map(x => x.id).join(' ') }) }, { class: 'link less', 'aria-label': `Quitar ${label(d)}` })))
  const relation = together ? 'Son versiones del mismo lugar, en el orden en que se importaron.' : new Set(cards.map(nameOf)).size === 1 ? 'Se llaman igual, pero no todas vienen del mismo lugar. Tener el mismo nombre no las hace versiones una de otra.' : 'Son capacidades de lugares distintos.'
  const steps: HTMLElement[] = []
  if (together) for (let i = 1; i < cards.length; i++) {
    const [a, b] = [cards[i - 1], cards[i]], c = await ask<Change>('library.change', { older: a.id, newer: b.id }), said = (op: string) => (c.untrusted.description_changes ?? []).filter(x => x.op === op).map(x => `«${x.text}»`).join(', ')
    const refs = `De la ${declared(a.declared_ref) ?? 'anterior'} a la ${declared(b.declared_ref) ?? 'siguiente'}`, less = said('removed'), more = said('added')
    steps.push(h('li', {}, h('strong', {}, refs), h('span', {}, `Cambió: ${c.changed.map(x => CHANGED[x] ?? x).join(', ') || 'nada'}.`), less && h('span', {}, `La descripción ya no dice ${less}.`), more && h('span', {}, `Ahora dice ${more}.`)))
  }
  return wrap(h('p', { class: 'lead' }, relation, ' ', differ.length ? `Son distintas en ${differ.length} de ${rows.length} datos: ${differ.join(', ')}.` : 'No hay ningún dato distinto entre los que se comparan.'),
    sideways(h('table', { 'aria-label': 'Comparación' }, h('thead', {}, h('tr', {}, h('td', {}), ...heads)), h('tbody', {}, ...body)), 'table versus'),
    steps.length > 0 && section('Qué cambió', h('ul', { class: 'steps' }, ...steps)), quiet('MCL no elige ninguna. Un cambio no es una mejora, y ninguna está revisada solo por aparecer aquí.'))
}
