// What the agents that use the MCP server of MCL are asking, while the campus is on the screen: in words here, and as visitors in the room.
// Owner: campus. Each line was one notice of that server. What was asked is not known here, because the server does not tell it; and the name of an
// agent is what its program says of itself, which nobody checks.
import { ask } from '../bridge.js'
import { h } from '../dom.js'
import type { Asked } from '../room/messages.js'
import type { Book } from '../types.js'
import { plural, version } from '../words.js'

/** One notice: which connection it was (a number of this window), what kind of question, and what it is about. `ok`, `books` (the records of the answer that are in this library)
    and `elsewhere` (how many are not) are only of `answered`. A question may come without its answer, and the other way round. */
export interface Seen { agent: number; state: 'asked' | 'answered' | 'left'; did: 'search' | 'record' | 'versions' | 'place' | 'stats' | 'left'; ok: boolean; books: Book[]; elsewhere: number; untrusted: { client?: string } }
/** The same, and what is only known here: that the answer did not come. */
type Told = Omit<Seen, 'state'> & { state: Seen['state'] | 'lost' }
const EVERY_MS = 1000, AFTER_MS = 5000, QUIET_MS = 25000, WAIT_MS = 10000         // the server gives up a question after 5 s: with twice that, its answer is not coming
const NOW = 3, PAST = 3                                         // lines: the last one of each agent, and older ones

const named = (b: Book) => `«${b.untrusted.name || 'Sin nombre'}»`, exactly = (b: Book) => `${named(b)}, ${version(b.declared_ref)}, de ${b.untrusted.collection ?? 'ninguna colección'}`
function list(books: Book[]) {                                  // several records may have the same name: they are counted, not repeated
  const by = new Map<string, number>()
  for (const b of books) by.set(named(b), (by.get(named(b)) ?? 0) + 1)
  const all = [...by].map(([name, n]) => n > 1 ? `${name} (${n})` : name), more = all.length - 3
  return new Intl.ListFormat('es').format(more > 1 ? [...all.slice(0, 3), `${more} nombres más`] : all)
}
const ASKS: Record<Seen['did'], string> = { search: 'está buscando', record: 'pide un registro', versions: 'pide las versiones de un registro', place: 'pregunta por una ubicación', stats: 'pide las cifras de la biblioteca', left: 'pregunta algo' }

/** A notice in words. `waits`: that agent had asked something that has no answer yet. */
export function told({ agent, state, did, ok, books, elsewhere, untrusted: { client } }: Told, waits = false): string {
  const who = client ? `Agente ${agent}, que dice ser «${client}»,` : `Agente ${agent}, que no dice quién es,`, others = elsewhere ? ` ${plural(elsewhere, 'registro no está', 'registros no están')} en esta biblioteca.` : ''
  if (state === 'asked') return `${who} ${ASKS[did]}…`
  if (state === 'lost') return `${who} preguntó algo y aquí no llegó la respuesta. MCL no sabe qué recibió.`
  if (state === 'left') return waits ? `${who} terminó, y aquí no llegó la respuesta a lo último que preguntó.` : `${who} terminó.`
  if (!ok) return `${who} hizo una consulta que MCL no pudo responder.`
  if (did === 'stats') return `${who} pidió las cifras de la biblioteca.`
  if (did === 'search') return books.length || elsewhere ? `${who} buscó y recibió ${plural(books.length + elsewhere, 'registro', 'registros')}${books.length ? `: ${list(books)}` : ''}.${others}` : `${who} buscó y no encontró nada.`
  if (!books.length) return `${who} consultó ${did === 'place' ? 'una ubicación' : 'un registro'}.${others}`
  return did === 'record' ? `${who} abrió ${exactly(books[0])}.` : did === 'versions' ? `${who} miró las versiones de ${exactly(books[0])}.` : `${who} miró una ubicación con ${list(books)}.${others}`
}

/** The same notice for the room, which only gets numbers. `index` gives the place of a record in the list of the page, or -1. */
export function asked({ agent, state, did, ok, books }: Told, index: (id: string) => number): Asked {
  const one = did === 'record' || did === 'versions', seen = state === 'answered' && ok ? books : []
  return { who: agent, did: state === 'asked' ? one ? 'look' : 'ask' : state !== 'answered' ? 'left' : one && seen.length ? 'book' : 'desk',
    books: seen.map(b => index(b.id)).filter(i => i >= 0), slots: [...new Set(seen.map(b => b.slot ?? 3))] }
}

interface Agent { line: HTMLElement; state: Told['state']; client?: string; open: { e: Seen; at: number } | null }

export function activity(hear: (e: Told) => void) {
  const now = h('div', { 'aria-live': 'polite' }), past = h('ol', {}), missed = h('p', { class: 'quiet', hidden: '' }), element = h('section', { class: 'agents', 'aria-label': 'Actividad de agentes', hidden: '' }, now, past, missed)
  const agents = new Map<number, Agent>()
  let on = false, timer = 0, turn = 0, still = 0, dropped = 0

  function older(a: Agent) {                                     // a question goes away with its answer: it is not a line of its own
    if (a.state === 'asked' || !a.line.textContent) return
    past.prepend(h('li', {}, a.line.textContent))
    while (past.children.length > PAST) past.lastElementChild!.remove()
  }
  function forget(n: number) { const a = agents.get(n)!; older(a); a.line.remove(); agents.delete(n) }
  function awake() { element.hidden = false; window.clearTimeout(still); still = window.setTimeout(() => [...agents.values()].some(a => a.open) ? awake() : clear(), QUIET_MS) }
  function say(e: Told) {
    for (const [n, a] of [...agents]) if (n !== e.agent && a.state === 'left') forget(n)                       // whoever finished makes room for the ones who go on
    let a = agents.get(e.agent)
    if (!a) {
      if (agents.size >= NOW) forget(([...agents].find(([, a]) => !a.open) ?? [...agents][0])[0])
      agents.set(e.agent, a = { line: h('p', {}), state: e.state, open: null })
      now.prepend(a.line)
    } else older(a)
    a.client = e.untrusted.client ?? (e.state === 'left' ? a.client : undefined)        // the end comes without the name
    a.line.textContent = told({ ...e, untrusted: { client: a.client } }, !!a.open)
    a.state = e.state
    awake()
  }
  function show(e: Seen) {
    const open = agents.get(e.agent)?.open
    if (e.state === 'asked' && open) say({ ...open.e, state: 'lost' })                  // the server takes one question after the other: the answer to the last one got lost
    say(e)
    agents.get(e.agent)!.open = e.state === 'asked' ? { e, at: performance.now() } : null
    hear(e)
  }
  function overdue() {
    for (const a of [...agents.values()]) if (a.open && performance.now() - a.open.at > WAIT_MS) { const lost: Told = { ...a.open.e, state: 'lost' }; a.open = null; say(lost); hear(lost) }
  }
  function clear() { window.clearTimeout(still); agents.clear(); dropped = 0; missed.hidden = true; now.replaceChildren(); past.replaceChildren(); element.hidden = true }       // it tells what happens now: it is not a record

  async function look(mine: number) {
    let next = EVERY_MS
    if (!document.hidden) {
      try {
        const got = await ask<{ events: Seen[]; dropped: number }>('activity.watch')
        if (mine !== turn) return
        for (const e of got.events) show(e)
        if (got.dropped) { dropped += got.dropped; missed.textContent = `${plural(dropped, 'aviso no se pudo leer', 'avisos no se pudieron leer')}: aquí falta algo de lo que hicieron los agentes.`; missed.hidden = false; awake() }
      } catch { next = AFTER_MS }                               // the window already says when MCL does not answer
      if (mine !== turn) return
      overdue()
    }
    timer = window.setTimeout(() => look(mine), next)
  }
  return {
    element,
    start() { if (on) return; on = true; look(++turn) },
    stop() { if (!on) return; on = false; turn++; window.clearTimeout(timer); clear(); ask('activity.rest').catch(() => {}) },
  }
}
