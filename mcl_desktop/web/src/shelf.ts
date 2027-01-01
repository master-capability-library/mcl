// A row of spines that is also a list: one stop of the keyboard, arrows to move, Enter to open. The room and the home page share it.
import { h } from './dom.js'
import { lookOf } from './look.js'
import type { Book } from './types.js'
import { audit, declared, kindOf, version } from './words.js'

const theirs = (b: Book) => b.untrusted.collection ?? null
/** The same order in every page: collection by collection, those without a colour of their own by name, and inside each one the order of the library. */
export const grouped = (items: Book[]) => items.map((b, i) => ({ b, i })).sort((x, y) => {
  const p = theirs(x.b), q = theirs(y.b)
  return (x.b.slot ?? 9) - (y.b.slot ?? 9) || (p === q ? 0 : p === null ? 1 : q === null ? -1 : p < q ? -1 : 1) || x.i - y.i
}).map(x => x.b)

export interface Shelf { element: HTMLElement; select(i: number, focus?: boolean): void }

/** `slips` puts a slip of paper in the books that have something pending: identifier -> what it is, in words. */
export function shelf(books: Book[], label: string, onSelect: (i: number) => void, onOpen: (i: number) => void, kind: 'spines' | 'rows', slips: Map<string, string> = new Map()): Shelf {
  const options = books.map((b, i) => {
    const look = lookOf(b.id), name = b.untrusted.name || 'Sin nombre', slip = slips.get(b.id)
    const el = h('div', { class: 'book', role: 'option', id: `${kind}-${i}`, 'aria-selected': 'false', 'data-slot': String(b.slot ?? 'other'), 'data-band': String(look.band),
      'aria-label': [name, kindOf(b), version(b.declared_ref), theirs(b) ?? 'sin colección', audit(b.audit_status).toLowerCase(), slip].filter(Boolean).join(', ') },
      slip && h('span', { class: 'slip' }), h('span', { class: 'plate' }, name), kind === 'rows' && h('span', { class: 'ref' }, declared(b.declared_ref) ?? 'sin versión'))
    if (kind === 'spines') {
      el.style.setProperty('--tall', look.height.toFixed(3))
      el.style.setProperty('--wide', look.width.toFixed(3))
    }
    el.addEventListener('click', () => { select(i); onSelect(i) })
    el.addEventListener('dblclick', () => onOpen(i))
    return el
  })
  const element = h('div', { class: `shelf ${kind}`, role: 'listbox', tabindex: '0', 'aria-label': label, 'aria-orientation': kind === 'spines' ? 'horizontal' : 'vertical' }, ...(kind === 'rows' ? options : bays()))
  let now = -1

  function bays(): HTMLElement[] {                               // each collection on its stretch of the board, with its name on the edge
    const starts = books.map((_, i) => i).filter(i => !i || theirs(books[i - 1]) !== theirs(books[i]))
    return starts.map((from, k) => {
      const mine = options.slice(from, starts[k + 1]), name = theirs(books[from]) ?? 'Sin colección'
      const bay = h('div', { class: 'bay', role: 'group', 'aria-label': `${name}, ${mine.length}`, 'data-slot': String(books[from].slot ?? 'other') }, h('div', { class: 'stand', role: 'presentation' }, ...mine),
        h('div', { class: 'edge', 'aria-hidden': 'true', title: name }, h('span', { class: 'card-holder' }, h('i', {}), h('span', { class: 'who' }, name), h('b', {}, String(mine.length)))))
      bay.style.setProperty('--books', String(mine.length))
      return bay
    })
  }
  function select(i: number, focus = false) {
    if (now >= 0) options[now].setAttribute('aria-selected', 'false')
    now = i
    if (i < 0) { element.removeAttribute('aria-activedescendant'); return }
    options[i].setAttribute('aria-selected', 'true')
    element.setAttribute('aria-activedescendant', options[i].id)
    options[i].scrollIntoView({ block: 'nearest', inline: 'nearest' })
    if (focus) element.focus({ preventScroll: true })
  }
  element.addEventListener('keydown', e => {
    const step: Record<string, number> = { ArrowRight: now + 1, ArrowDown: now + 1, ArrowLeft: now - 1, ArrowUp: now - 1, Home: 0, End: books.length - 1 }
    if (e.key in step && books.length) {
      e.preventDefault()
      const i = Math.max(0, Math.min(books.length - 1, step[e.key]))
      select(i); onSelect(i)
    } else if (e.key === 'Enter' && now >= 0) { e.preventDefault(); onOpen(now) }
  })
  return { element, select }
}
