// The experiments of mcl_evaluation: how each one ended, its measurements and what they do not allow to say. Owner: evidence.
import { ask } from '../bridge.js'
import { ring, type Part } from '../charts.js'
import { button, h, type Child } from '../dom.js'
import type { Shell } from '../page.js'
import type { Book, Foreign } from '../types.js'
import { empty, facts, section } from '../ui.js'
import { measurements, percent, points, type Measured } from './evidence-draw.js'
import { declared } from '../words.js'
import { FAILED, LIMIT, list, named, OUTCOME, REASON, said, which, type Outcome } from './evidence-words.js'

interface Whole extends Measured {
  name: string; outcome: Outcome; reason: string | null; cases: number; cases_planned: number; runs: number; runs_planned: number; plan: string; book: Book | null; against: Book | null; with_nothing: boolean; data: string
  limits: { code: string; one_in: number | null }[]; untrusted: Foreign & { question: string; metric: string; units: string[] }
}
const TONE: Record<Outcome, Pick<Part, 'tone' | 'slot'>> = { for: { tone: 'good' }, unclear: { tone: 'warn' }, same: { tone: 'plain' }, against: { tone: 'bad' }, missing: { slot: null } }

/** All of them, one by one: the first time each takes a moment, and between two of them the rest of the window can ask. */
export async function measured(step: (done: number, of: number) => void = () => {}): Promise<Whole[]> {
  const { names } = await ask<{ names: string[] }>('evidence.experiments'), out: Whole[] = []
  for (const name of names) { step(out.length, names.length); out.push(await ask<Whole>('evidence.evaluation', { name })) }
  return out
}

export async function evaluations(shell: Shell, step: (done: number, of: number) => void, at?: string): Promise<HTMLElement> {
  const items = await measured(step)
  if (!items.length) return empty('scale', 'No hay evaluaciones', 'Las versiones que tenían una ya no están en la biblioteca.', ['Explorar la biblioteca', () => shell.go({ view: 'explore' })])
  const box = h('div', { class: 'whole' }), rows = items.map(i => button('', () => show(i, true), { class: 'pick', 'data-name': i.name }))
  items.forEach((i, k) => rows[k].append(said(i.outcome), h('span', { class: 'what' }, i.untrusted.question), h('span', { class: 'quiet' }, named(i.book), i.book && ` ${declared(i.book.declared_ref) ?? 'sin versión'}`, `, ${i.cases} de ${i.cases_planned} casos`)))
  function show(d: Whole, go = false) {
    rows.forEach(r => r.dataset.name === d.name ? r.setAttribute('aria-current', 'true') : r.removeAttribute('aria-current'))
    box.replaceChildren(detail(shell, d))
    if (go) box.querySelector<HTMLElement>('h2')?.focus()
  }
  show(items.find(i => i.name === at) ?? items[0])
  const count = (o: Outcome) => items.filter(i => i.outcome === o).length
  return h('div', { class: 'desk' }, h('div', { class: 'index' },
    ring((Object.keys(OUTCOME) as Outcome[]).map(o => ({ label: OUTCOME[o], value: count(o), ...TONE[o] })), { title: 'Cómo terminaron', unit: ['evaluación', 'evaluaciones'], total: items.length }),
    h('ul', { class: 'picks' }, ...rows.map(r => h('li', {}, r))),
    section('Pendiente', h('p', {}, 'El piloto con personas de fuera no se ha hecho. Aquí no hay ningún resultado suyo.'))), box)
}

/** The first sentence: what the numbers allow to say, and never more. */
function sentence(d: Whole, other: Child): Child[] {
  const it = [named(d.book), ` ${declared(d.book?.declared_ref) ?? ''}`]
  switch (d.outcome) {
    case 'for': return ['En estos casos, ', ...it, ' salió mejor que ', other, '.']
    case 'against': return ['En estos casos, ', ...it, ' salió peor que ', other, '.']
    case 'same': return ['En estos casos no se mostró una diferencia que cuente entre ', ...it, ' y ', other, '.']
    case 'unclear': return ['Con estos casos no se puede decir si ', ...it, ' es mejor o peor que ', other, '.']
    default: return d.runs ? [`Llegaron ${d.runs} de ${d.runs_planned} mediciones. Todavía no hay nada que concluir.`] : ['Solo está escrito el plan: nadie ha medido nada.']
  }
}

function detail(shell: Shell, d: Whole): HTMLElement {
  const link = (b: Book | null) => b ? button(`${b.untrusted.name || 'Sin nombre'} ${declared(b.declared_ref) ?? ''}`, () => shell.go({ view: 'evidence', id: b.id }), { class: 'link' }) : named(b)
  const names: [string, string] = [d.with_nothing ? 'Sin la capacidad' : `Con la ${declared(d.against?.declared_ref) ?? 'otra'}`, `Con la ${declared(d.book?.declared_ref) ?? 'capacidad'}`], out = d.runs ? d.cases_planned - d.cases : 0
  return h('article', {}, h('h2', { tabindex: '-1' }, d.untrusted.question), h('p', { class: 'verdict' }, said(d.outcome), h('span', {}, ...sentence(d, d.with_nothing ? 'no usarla' : h('span', {}, 'la ', declared(d.against?.declared_ref) ?? 'otra versión')))),
    d.estimate !== null && h('p', {}, `Diferencia media: ${points(d.estimate)} puntos. El intervalo del ${percent(d.confidence)} va de ${points(d.low!)} a ${points(d.high!)}. ${REASON[d.reason!] ?? ''}`), d.estimate === null && d.reason && h('p', {}, REASON[d.reason] ?? d.reason),
    d.runs > 0 && measurements(d, names, FAILED),
    h('div', { class: 'two' }, section('Qué se compara', facts([
      ['Versión exacta', h('span', {}, link(d.book), d.book && `, ${d.book.untrusted.collection ?? 'sin colección'}`)], ['Contra', d.with_nothing ? 'No usar ninguna capacidad' : link(d.against)], ['Se mide', `${d.untrusted.metric}, de 0 a 100 %. ${d.higher ? 'Más es mejor.' : 'Menos es mejor.'}`],
      ['Casos', d.runs ? `${d.cases} de ${d.cases_planned} cuentan${out ? `; ${out === 1 ? '1 no tiene' : `${out} no tienen`} sus dos mediciones` : ''}` : `${d.cases_planned} previstos, ninguno medido`],
      ['Regla', `Se fijó antes de medir: solo cuenta una diferencia de más de ${points(d.margin).slice(1)} puntos.`], ['Plan', h('code', {}, d.plan.slice(0, 12))]])),
      section('Qué no permite concluir', d.limits.length ? list(d.limits.map(l => (LIMIT[l.code] ?? l.code) + (l.one_in ? ` Los que pasan menos de 1 vez en ${l.one_in} pueden no estar aquí.` : ''))) : h('p', {}, 'Nada todavía: un plan no dice cómo le irá.'))))
}
