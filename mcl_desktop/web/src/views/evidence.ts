// Evidencia: what is known of a version, what to look at first for a need, and what was measured. Owner: evidence.
import type { Page, Route, Shell } from '../page.js'
import { button, h } from '../dom.js'
import { failed, head, page, tabs } from '../ui.js'
import { evaluations } from './evidence-evaluation.js'
import { recommendation } from './evidence-recommend.js'
import { trust } from './evidence-trust.js'

/** A part whose data are made the first time that somebody looks at it: it says so meanwhile. */
function later(words: string, make: (step: (done: number, of: number) => void) => Promise<HTMLElement>): HTMLElement {
  const box = h('div', {}), line = h('p', { class: 'loading', role: 'status' }), step = (done: number, of: number) => { line.textContent = `${words}: ${done} de ${of}` }
  const start = () => { line.textContent = words; box.replaceChildren(line); make(step).then(n => box.replaceChildren(n), e => box.replaceChildren(failed(e, start))) }
  start()
  return box
}

const BACK: Partial<Record<string, string>> = { card: 'la ficha', projects: 'el proyecto', home: 'Inicio' }

export function open(shell: Shell, route: Route): Page {
  const from = route.from
  return { title: 'Evidencia', node: page('evidence', from && h('div', { class: 'crumb' }, button(`Volver a ${BACK[from.view] ?? 'la página anterior'}`, () => shell.go(from), { class: 'link' })), head('Evidencia', 'Las revisiones y las mediciones de esta página son inventadas: enseñan cómo trabaja MCL y no dicen nada de una capacidad real.'),
    tabs('Partes de la evidencia', [
      { id: 'trust', text: 'Confianza', open: () => trust(shell, route.id) }, { id: 'recommend', text: 'Recomendación', open: () => recommendation(shell) }, { id: 'evaluations', text: 'Evaluaciones', open: () => later('Preparando las mediciones de ejemplo', step => evaluations(shell, step, route.at)) }],
      route.id ? 'trust' : route.tab)) }
}
