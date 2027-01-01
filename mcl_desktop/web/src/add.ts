// "Add to a project", for any page that shows one exact version. Owner: projects. The signature of addToProject does not change.
import { ask, BridgeError } from './bridge.js'
import { button, h, type Child } from './dom.js'
import type { Shell } from './page.js'
import { choice, confirm, done, field } from './ui.js'
import { trouble } from './words.js'

export interface Brief { id: string; name: string; state: 'active' | 'archived'; revision: number; updated_at: string; candidates: number; example: boolean; has?: string | null }
export interface Briefs { items: Brief[]; looked_inside: boolean }
export const DECISION: Record<string, string> = { proposed: 'Propuesta', under_review: 'En revisión', selected: 'Seleccionada', rejected: 'Rechazada', withdrawn: 'Retirada' }
export const recent = { id: '' }                                // the project that was open last: the first one that is offered

export const stale = (e: unknown) => e instanceof BridgeError && e.code === 'CONFLICT' && e.more.field === 'expected_revision'
/** Why a project was not changed, for a person. */
export function reason(e: unknown): string {
  if (!(e instanceof BridgeError)) { console.error(e); return trouble('INTERNAL') }
  const part = e.more.field
  if (stale(e)) return 'El proyecto cambió mientras lo veías, así que no se guardó nada. Revisa cómo está ahora y confirma otra vez.'
  if (e.code === 'CONFLICT') return 'Ya hay un proyecto con ese nombre, aunque esté archivado. Las mayúsculas no cuentan.'
  if (part === 'name') return 'Ese nombre no sirve. Usa de 1 a 80 letras, sin rutas, correos, claves ni signos invisibles.'
  if (part === 'reason') return 'Ese motivo no se puede guardar. Usa hasta 500 letras, sin rutas, correos ni claves.'
  switch (e.code) {
    case 'NOTE_REFUSED': return 'Esa nota no se guardó: parece tener una ruta, un correo, una clave o signos invisibles. Escríbela sin eso.'
    case 'MEMORY_OFF': return 'La memoria de este proyecto está apagada, así que no se guardó nada.'
    case 'MEMORY_FILE': return 'No se pudo usar el archivo de la memoria. Tus proyectos no cambiaron.'
    case 'NO_EXAMPLE': return 'A la biblioteca le faltan las versiones que usa el ejemplo. No se creó nada.'
    case 'REFUSED': case 'ARCHIVED': return 'Este proyecto no admite ese cambio ahora. Si está archivado, recupéralo primero.'
    case 'NOT_FOUND': return 'Eso ya no está. No se cambió nada.'
    default: return trouble(e.code)
  }
}

/** confirm() until the work is done or the person cancels. What was written stays there, and why it failed appears above it. */
export async function insist<T>(question: string, body: Child[], yes: string, work: () => Promise<T>, danger = false): Promise<T | undefined> {
  const why = h('p', { class: 'why', role: 'alert' }), sheet = h('div', { class: 'projects-ask' }, why, ...body)
  while (await confirm(question, [sheet], yes, danger)) {
    try { return await work() } catch (e) { why.textContent = reason(e) }
  }
}
/** What was written, in one line: a break is only a space here. Nothing written is nothing sent. */
export const tidy = (text: string) => text.replace(/\s+/g, ' ').trim() || undefined
/** A line of text whose Enter is the same as the button that confirms. */
export function line(label: string, value = '', hint = ''): [HTMLInputElement, HTMLElement] {
  const input = h('input', { type: 'text', value, maxlength: '80', autocomplete: 'off', spellcheck: 'false' })
  input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); input.closest('dialog')?.querySelector<HTMLElement>('.main')?.click() } })
  return [input, field(label, input, hint)]
}

/** The button and what it opens: choose a project, or make one, and confirm. It adds a candidate; it does not authorize or install anything. */
export function addToProject(shell: Shell, observation: string, name: string): HTMLElement {
  let busy = false                                              // not `disabled`: a button that is disabled loses the focus, and the question gives it back to nobody
  const why = h('span', { class: 'why', role: 'alert' }), b = button('Añadir a un proyecto', async () => {
    if (busy) return
    busy = true
    why.textContent = ''
    try { await choose() } catch (e) { why.textContent = reason(e) } finally { busy = false }
  }), wrap = h('span', { class: 'action projects-add' }, b, why)

  async function choose() {
    const load = async () => (await ask<Briefs>('projects.all', { observation })).items.filter(p => p.state === 'active')
    let list = await load(), to = (list.find(p => p.id === recent.id) ?? list[0])?.id ?? ''
    const [label, named] = line('Nombre del proyecto nuevo'), already = h('p', { class: 'quiet' })
    const text = h('textarea', { rows: '2', maxlength: '500' }), pick = h('div', {})
    const show = () => {
      const p = list.find(x => x.id === to)
      named.hidden = !!p
      already.textContent = p?.has ? `Esta versión ya está en ese proyecto (${DECISION[p.has].toLowerCase()}).` : ''
    }
    const options = () => {
      pick.replaceChildren(list.length ? field('Proyecto', choice([...list.map(p => [p.id, p.name] as [string, string]), ['', 'Crear un proyecto nuevo']], to, v => { to = v; show() })) : '')
      show()
    }
    options()
    const got = await insist(`Añadir ${name} a un proyecto`, [
      h('p', {}, 'Entra como candidata solo esta versión exacta. Otra versión, u otra capacidad que se llame igual, no cuenta.'), pick, already, named,
      field('Motivo (opcional)', text, 'Para que después recuerdes por qué.'), h('p', { class: 'quiet' }, 'Añadirla no la autoriza ni la instala.')], 'Añadir como candidata', async () => {
      let p = list.find(x => x.id === to)
      if (!p) { p = await ask<Brief>('projects.create', { name: label.value }); list.push(p); to = p.id; options() }      // if what follows fails, the project is there and chosen
      try { return { p, created: (await ask<{ created: boolean }>('projects.add', { id: p.id, observation, revision: p.revision, reason: tidy(text.value) })).created } }
      catch (e) { if (stale(e)) { list = await load(); options() } throw e }
    })
    if (!got) return
    const { p, created } = got
    recent.id = p.id
    done(shell, created ? `Se añadió ${name} como candidata de «${p.name}». No se autorizó ni se instaló.` : `${name} ya era candidata de «${p.name}». No cambió nada.`)
    wrap.replaceChildren(b, button(`Ir a «${p.name}»`, () => shell.go({ view: 'projects', id: p.id }), { class: 'link' }), why)
    b.focus({ preventScroll: true })
  }
  return wrap
}
