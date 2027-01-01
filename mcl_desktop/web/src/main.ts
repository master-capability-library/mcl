// The frame of the window: navigation, search, theme and which page is open. Owner: shell.
import { service } from './bridge.js'
import { button, h, s } from './dom.js'
import type { Look, Open, Page, Route, Shell, View } from './page.js'
import { failed, loading, page as sheet, state, title } from './ui.js'
import { open as campus } from './views/campus.js'
import { open as card } from './views/card.js'
import { open as collection } from './views/collection.js'
import { open as community } from './views/community.js'
import { open as evidence } from './views/evidence.js'
import { open as explore } from './views/explore.js'
import { open as help } from './views/help.js'
import { open as home } from './views/home.js'
import { open as projects } from './views/projects.js'
import { open as settings } from './views/settings.js'

const PAGES: Record<View, Open> = { home, campus, explore, card, collection, projects, evidence, community, settings, help }
const NAV: [View, string][] = [['home', 'Inicio'], ['campus', 'Campus'], ['explore', 'Explorar'], ['projects', 'Proyectos'], ['evidence', 'Evidencia'], ['community', 'Comunidad']]      // in the order of Alt+1..6
const UNDER: Partial<Record<View, View>> = { collection: 'explore' }
const root = document.documentElement, main = document.getElementById('main')!, live = document.getElementById('live')!, top = document.getElementById('top')!, foot = document.getElementById('foot')!
const bright = matchMedia('(prefers-color-scheme: light)'), still = matchMedia('(prefers-reduced-motion: reduce)')
let page: Page | null = null, turn = 0, route: Route = { view: 'home' }, look: Look = 'system', calm = false, left = 0

const shell: Shell = {
  low: false,
  go, theme: () => root.dataset.theme as 'dark' | 'light', look: () => look,
  say(t) { live.textContent = ''; window.setTimeout(() => { live.textContent = t }, 60) },       // emptied first: the same words twice are two results
  setLow(on) { shell.low = on },
  setTheme(t) { shell.setLook(t) },
  setLook(l) {
    look = l
    const next = l !== 'system' ? l : bright.matches ? 'light' : 'dark', other = next === 'dark' ? 'Tema claro' : 'Tema oscuro'
    root.dataset.theme = next
    themeWords.textContent = themeButton.title = other
    page?.themed?.()
  },
  get calm() { return calm || still.matches },
  setCalm(on) { calm = on; root.toggleAttribute('data-calm', on) },
}
bright.addEventListener('change', () => { if (look === 'system') shell.setLook(look) })

const ICONS = {
  theme: [s('circle', { cx: '9', cy: '9', r: '6.5' }), s('path', { d: 'M9 2.5v13a6.5 6.5 0 0 0 0-13z', fill: 'currentColor' })],
  settings: [s('path', { d: 'M2 5.5h7M14 5.5h2M2 12.5h2M9 12.5h7' }), s('circle', { cx: '11.5', cy: '5.5', r: '2.3' }), s('circle', { cx: '6.5', cy: '12.5', r: '2.3' })],
  help: [s('circle', { cx: '9', cy: '9', r: '6.5' }), s('path', { d: 'M7 7.2a2 2 0 1 1 3 1.7c-.7.4-1 .8-1 1.5M9 12.6v.1' })],
  find: [s('circle', { cx: '7.8', cy: '7.8', r: '4.8' }), s('path', { d: 'M11.4 11.4 16 16' })],
}
const icon = (name: keyof typeof ICONS) => s('svg', { viewBox: '0 0 18 18', 'aria-hidden': 'true' }, ...ICONS[name])
const links = new Map<View, HTMLButtonElement>()
const link = (view: View, text: string, n: number) => { const b = button(text, () => go({ view }), { 'aria-keyshortcuts': `Alt+${n + 1}` }); links.set(view, b); return b }
/** A place that is a drawing when there is no room for its word. */
const tool = (name: keyof typeof ICONS, words: HTMLElement, onClick: () => void) => { const b = button('', onClick, { title: words.textContent! }); b.append(icon(name), words); return b }
const themeWords = h('span', {}, 'Tema claro'), themeButton = tool('theme', themeWords, () => shell.setTheme(shell.theme() === 'dark' ? 'light' : 'dark'))
const place = (view: 'settings' | 'help', text: string) => { const b = tool(view, h('span', {}, text), () => go({ view })); links.set(view, b); return b }

const search = h('input', { type: 'text', id: 'search', placeholder: 'Buscar capacidades', maxlength: '256', autocomplete: 'off', spellcheck: 'false', 'aria-label': 'Buscar capacidades', 'aria-keyshortcuts': 'Control+K' })
const form = h('form', { role: 'search' }, search, h('kbd', { 'aria-hidden': 'true' }, 'Ctrl K'), h('button', { type: 'submit', title: 'Buscar en la biblioteca', 'aria-label': 'Buscar en la biblioteca' }, icon('find')))
form.addEventListener('submit', e => { e.preventDefault(); go({ view: 'explore', query: search.value.trim() || undefined }) })
const menu = button('Menú', () => fold(top.dataset.menu === undefined), { class: 'menu', 'aria-expanded': 'false', 'aria-controls': 'places' })
function fold(open: boolean) { top.toggleAttribute('data-menu', open); menu.setAttribute('aria-expanded', String(open)) }

const spine = (slot: string, x: string, y: string, height: string) => s('rect', { 'data-slot': slot, x, y, width: '4.4', height, rx: '.6' })
top.append(h('span', { class: 'brand' }, s('svg', { viewBox: '0 0 18 20', 'aria-hidden': 'true' }, spine('0', '1', '4', '13'), spine('1', '6.8', '1', '16'), spine('2', '12.6', '6', '11'), s('rect', { class: 'plank', x: '0', y: '18', width: '18', height: '1.6' })), 'MCL'),
  menu, h('nav', { id: 'places', 'aria-label': 'Principal' }, ...NAV.map(([v, t], n) => link(v, t, n))), form, h('div', { class: 'side' }, themeButton, place('settings', 'Ajustes'), place('help', 'Ayuda')))
const local = h('span', { class: 'local' }, 'Todo ocurre en este equipo')
foot.append(h('span', { class: 'mode' }, 'Datos sintéticos'), h('span', { class: 'warns' }, 'MCL puede equivocarse. Revisa una capacidad antes de usarla.'), local)
service.addEventListener('changed', e => {
  const up = (e as CustomEvent<boolean>).detail
  if (!up) document.querySelector('.toast')?.remove()
  local.dataset.tone = up ? 'plain' : 'bad'
  local.replaceChildren(up ? 'Todo ocurre en este equipo' : state('MCL no responde', 'bad'))
})

const root_of = (r: Route): Route => r.view === 'card' && r.from ? root_of(r.from) : r

async function go(r: Route) {
  const mine = ++turn, back = route.from && JSON.stringify(route.from) === JSON.stringify(r)
  main.setAttribute('aria-busy', 'true')
  document.querySelector('.toast')?.remove()                    // it speaks of the place that is left
  if (!page) main.replaceChildren(sheet('start', loading('Abriendo tu biblioteca')))
  let next: Page
  try { next = await PAGES[r.view](shell, r) } catch (e) { next = { title: 'Sin respuesta', node: sheet('lost', title('Sin respuesta'), failed(e, () => go(r))) } }
  if (mine !== turn) { next.leave?.(); return }                  // the person already went somewhere else
  page?.leave?.()
  if (r.from && !route.from) left = main.scrollTop              // where the list was, to come back to the same place
  page = next
  route = r
  main.replaceChildren(next.node)
  main.removeAttribute('aria-busy')
  main.scrollTop = back && !r.from ? left : 0
  document.title = `${next.title}, MCL`
  const from = root_of(r), at = UNDER[from.view] ?? from.view
  search.value = from.view === 'explore' ? from.query ?? '' : ''        // the box says what is being shown
  for (const [view, b] of links) view === at ? b.setAttribute('aria-current', view === r.view ? 'page' : 'true') : b.removeAttribute('aria-current')
  fold(false)
  next.shown?.()                                                // what needs its place in the page starts now
  ;(next.focus ?? next.node.querySelector<HTMLElement>('h1'))?.focus({ preventScroll: true })
}

addEventListener('keydown', e => {                              // keys of a browser that would lose what is on the page or leave it: reload, print, save, open, source, downloads
  if (e.key === 'F5' || e.ctrlKey && !e.altKey && 'rpsouj'.includes(e.key.toLowerCase())) e.preventDefault()
}, true)
document.addEventListener('keydown', e => {
  if (e.defaultPrevented || document.querySelector('dialog[open]')) return      // a question is waiting: it goes first
  const n = /^Digit([1-6])$/.exec(e.code)                       // not the numbers of the side: with Alt they write characters. Nor AltGr
  if (n && e.altKey && !e.ctrlKey && !e.shiftKey && !e.metaKey && !e.getModifierState('AltGraph')) { e.preventDefault(); go({ view: NAV[Number(n[1]) - 1][0] }) }
  else if (e.ctrlKey && !e.altKey && e.key.toLowerCase() === 'k') { e.preventDefault(); search.focus(); search.select() }
  else if (e.key !== 'Escape') return
  else if (top.dataset.menu !== undefined) { fold(false); menu.focus() }
  else if (document.activeElement === search) main.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true })
  else if (route.view === 'card' && route.from) go(route.from)
})
shell.setLook('system')
go(route)
