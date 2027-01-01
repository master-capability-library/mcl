// The pieces that every page uses. A state always has words: its colour only repeats them.
import { BridgeError } from './bridge.js'
import { button, h, type Child } from './dom.js'
import { art, type Drawing } from './art.js'
import type { Shell } from './page.js'
import { trouble } from './words.js'

export type Tone = 'plain' | 'good' | 'warn' | 'bad'

/** The node of a page. `name` is also the class that its style sheet uses. */
export const page = (name: string, ...children: Child[]) => h('div', { class: 'page ' + name }, ...children)
export const title = (text: string) => h('h1', { tabindex: '-1' }, text)
/** The first line of a page: title, what it holds, and its actions to the right. */
export const head = (text: string, quiet = '', ...actions: Child[]) => h('div', { class: 'bar' }, title(text), quiet && h('p', { class: 'quiet' }, quiet), h('span', { class: 'gap' }), ...actions)
export const section = (name: string, ...children: Child[]) => h('section', {}, h('h2', {}, name), ...children)
export const quiet = (text: string) => h('p', { class: 'quiet' }, text)
export const swatch = (slot: number | null) => h('span', { class: 'swatch', 'data-slot': String(slot ?? 'other'), 'aria-hidden': 'true' })
export const state = (text: string, tone: Tone = 'plain') => h('span', { class: 'state', 'data-tone': tone }, text)

export function facts(rows: [string, Child][]): HTMLElement {
  return h('dl', { class: 'facts' }, ...rows.flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]))
}

// A table that does not fit is a stop of the keyboard, to move it with the arrows. One that fits is not: there is nothing to do there.
const wide = new ResizeObserver(all => {
  for (const { target: t } of all) {
    const more = t.scrollWidth > t.clientWidth + 1
    for (const [name, value] of [['tabindex', '0'], ['role', 'group'], ['aria-label', t.querySelector('caption')!.textContent!]]) more ? t.setAttribute(name, value) : t.removeAttribute(name)
  }
})
export function table(caption: string, heads: string[], rows: Child[][], current = -1): HTMLElement {
  const box = h('div', { class: 'table' }, h('table', {}, h('caption', { class: 'unseen' }, caption), h('thead', {}, h('tr', {}, ...heads.map(t => h('th', { scope: 'col' }, t)))),
    h('tbody', {}, ...rows.map((r, i) => h('tr', i === current ? { 'aria-current': 'true' } : {}, ...r.map(c => h('td', {}, c)))))))
  wide.observe(box)
  return box
}

/** Something that the person has to know, with a way out when there is one. */
export function notice(text: string, more: Child = null, code = '', action?: [string, () => void]): HTMLElement {
  return h('section', { class: 'notice', role: 'alert' }, h('h2', {}, text), typeof more === 'string' ? h('p', {}, more) : more, code && quiet(`Código: ${code}`), action && button(action[0], action[1], { class: 'main' }))
}
/** What to show when a question failed. */
export function failed(e: unknown, retry?: () => void, words: Record<string, string> = {}): HTMLElement {
  const code = e instanceof BridgeError ? e.code : 'INTERNAL'
  if (!(e instanceof BridgeError)) console.error(e)
  return notice(words[code] ?? trouble(code), null, code, retry && code !== 'NO_HOST' ? ['Reintentar', retry] : undefined)
}
/** What is seen while something takes more than a moment. */
export const loading = (text = 'Cargando') => h('p', { class: 'loading' }, text)
/** A place that has nothing yet: what will be here and how it starts. */
export function empty(drawing: Drawing, text: string, more = '', action?: [string, () => void]): HTMLElement {
  return h('section', { class: 'empty' }, art(drawing), h('div', {}, h('h2', {}, text), more && h('p', { class: 'quiet' }, more), action && button(action[0], action[1])))
}

/** A button that waits for its work. While it runs nothing else can be asked with it; if it fails, the reason appears after it. */
export function action(text: string, work: () => Promise<void>, attrs: Record<string, string> = {}, words: Record<string, string> = {}): HTMLElement {
  const wrap = h('span', { class: 'action' }), b = button(text, async () => {
    if (b.getAttribute('aria-disabled')) return                 // not `disabled`: the person would lose the place where the focus was
    b.setAttribute('aria-disabled', 'true')
    wrap.setAttribute('aria-busy', 'true')
    wrap.querySelector('.why')?.remove()
    try { await work() } catch (e) {
      const code = e instanceof BridgeError ? e.code : 'INTERNAL'
      if (!(e instanceof BridgeError)) console.error(e)
      wrap.append(h('span', { class: 'why', role: 'alert' }, words[code] ?? trouble(code)))
    } finally { b.removeAttribute('aria-disabled'); wrap.removeAttribute('aria-busy') }
  }, attrs)
  wrap.append(b)
  return wrap
}

export function field(label: string, input: HTMLElement, hint = ''): HTMLElement {
  if (!input.id) input.id = 'f' + Math.random().toString(36).slice(2, 9)
  if (hint) input.setAttribute('aria-describedby', input.id + '-h')
  return h('div', { class: 'field' }, h('label', { for: input.id }, label), input, hint && h('p', { class: 'quiet', id: input.id + '-h' }, hint))
}
export function choice(options: [string, string][], now: string, onChange: (value: string) => void, attrs: Record<string, string> = {}): HTMLSelectElement {
  const el = h('select', attrs, ...options.map(([value, text]) => h('option', { value, ...(value === now ? { selected: '' } : {}) }, text)))
  el.addEventListener('change', () => onChange(el.value))
  return el
}

export interface Tab { id: string; text: string; open: () => HTMLElement | Promise<HTMLElement> }
/** Parts of a page, one at a time. Arrows move between them. `onChange` lets the page remember which one is open. */
export function tabs(label: string, list: Tab[], first?: string, onChange?: (id: string) => void): HTMLElement {
  const name = 'panel-' + list[0].id, panel = h('div', { role: 'tabpanel', class: 'panel', id: name, tabindex: '0' }), wrap = h('div', { class: 'tabs' })
  let turn = 0
  const buttons = list.map((t, i) => {
    const b = button(t.text, () => show(i), { role: 'tab', id: 'tab-' + t.id, 'aria-controls': name, 'aria-selected': 'false', tabindex: '-1' })
    b.addEventListener('keydown', e => {
      const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: list.length - 1 }[e.key]
      if (to === undefined) return
      e.preventDefault()
      const j = (to + list.length) % list.length
      show(j); buttons[j].focus()
    })
    return b
  })
  function put(node: HTMLElement) {                             // if the focus was in what goes away, it stays in the part
    const inside = panel.contains(document.activeElement)
    panel.replaceChildren(node)
    if (inside) panel.focus({ preventScroll: true })
  }
  async function show(i: number) {
    const mine = ++turn
    buttons.forEach((b, j) => { b.setAttribute('aria-selected', String(i === j)); b.tabIndex = i === j ? 0 : -1 })
    panel.setAttribute('aria-labelledby', 'tab-' + list[i].id)
    panel.setAttribute('aria-busy', 'true')
    onChange?.(list[i].id)
    const late = window.setTimeout(() => { if (mine === turn) put(loading()) }, 300)      // what is there is of another part
    let node: HTMLElement
    try { node = await list[i].open() } catch (e) { node = failed(e, () => show(i)) }
    window.clearTimeout(late)
    if (mine !== turn) return
    put(node)
    panel.removeAttribute('aria-busy')
  }
  wrap.append(h('div', { role: 'tablist', 'aria-label': label }, ...buttons), panel)
  show(Math.max(0, list.findIndex(t => t.id === first)))
  return wrap
}

/** Asks before something that changes the library or a project. `yes` says exactly what will happen: "Quitar la candidata".
    Escape is no. The focus starts in what has to be written or in the answer; if it is dangerous, in Cancelar. Then it goes back to where it was. */
export function confirm(question: string, body: Child[], yes: string, danger = false): Promise<boolean> {
  return new Promise(tell => {
    const before = document.activeElement as HTMLElement | null, name = 'q' + Date.now()
    const says = body.map(c => typeof c === 'string' && c ? h('p', {}, c) : c), first = says.find(c => c instanceof HTMLElement)
    const no = button('Cancelar', () => box.close()), ok = button(yes, () => box.close('yes'), { class: danger ? 'main danger' : 'main' })
    const box = h('dialog', { class: 'ask', 'aria-labelledby': name }, h('h2', { id: name }, question), ...says, h('div', { class: 'answers' }, no, ok))
    if (first instanceof HTMLParagraphElement) { first.id ||= name + '-p'; box.setAttribute('aria-describedby', first.id) }
    box.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); box.close() } })
    box.addEventListener('close', () => {                        // however it was closed
      box.remove()
      ;(before?.isConnected && before !== document.body ? before : document.querySelector<HTMLElement>('main h1'))?.focus({ preventScroll: true })
      tell(box.returnValue === 'yes')
    })
    document.body.append(box)
    box.showModal()
    ;(danger ? no : box.querySelector<HTMLElement>(':is(input, select, textarea):not(:disabled)') ?? ok).focus()
  })
}
/** Tells the result of an action where it can be seen, and to whoever listens. It is in the sill of the window: it covers nothing. */
export function done(shell: Shell, text: string) {
  shell.say(text)
  document.querySelector('.toast')?.remove()
  const t = h('div', { class: 'toast' }, text)
  document.getElementById('foot')!.append(t)
  window.setTimeout(() => t.remove(), 10000)
}
