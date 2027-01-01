// What to look at first for a need, with reasons that can be checked, or the answer that nothing can be suggested: mcl_recommend. Owner: evidence.
import { addToProject } from '../add.js'
import { art } from '../art.js'
import { ask } from '../bridge.js'
import { button, h, type Child } from '../dom.js'
import type { Shell } from '../page.js'
import type { Book } from '../types.js'
import { action, field, quiet, section, state, type Tone } from '../ui.js'
import { declared, plural } from '../words.js'
import { measured } from './evidence-evaluation.js'
import { BECAUSE, CONSTRAINT, HAD, list, named, POINT, UNKNOWN, VERDICT, which } from './evidence-words.js'

interface Said { side: string; field: string; value: string | number | null; row?: string }
interface Candidate {
  book: Book | null; group: number; first: boolean; evidence: string; words: { terms_matched?: number; words_in_name?: number; of: number }; facts: Said[]
  records: { kind: string; digest: string; name: string | null; says: Said[] }[]; unknowns: string[]; not_counted: string[]
}
interface Answer {
  decision: string; because: string[]; tied: number; counts: { looked_at: number; candidates: number; left_out: number }; digest: string; check: string; candidates: Candidate[]
  searches: { total: number; untrusted: { words: string[]; ignored: string[]; in_no_capability: string[]; suggestion: string | null } }[]; left_out: { book: Book | null; because: { constraint: string; value: unknown }[] }[]
}
const form = { need: '', also: '', condition: '', licensed: false, unsignaled: false, review: false, experiment: false }, EXAMPLES = ['Revisar las citas de un informe', 'Notas y acuerdos', 'Regar las plantas']
const WEIGHT: Record<string, [string, Tone]> = { NONE: ['No hay ninguna que cuente', 'plain'], SUPPORTED: ['A favor', 'good'], AGAINST: ['En contra', 'bad'], MIXED: ['A favor y en contra', 'warn'] }

export async function recommendation(shell: Shell): Promise<HTMLElement> {
  const need = h('textarea', { rows: '3', maxlength: '1000' }), also = h('input', { type: 'text', maxlength: '250', autocomplete: 'off' }), condition = h('input', { type: 'text', maxlength: '200', autocomplete: 'off' }), box = h('div', { class: 'whole' })
  need.value = form.need; also.value = form.also; condition.value = form.condition
  const real = ([['licensed', 'Que declare una licencia'], ['unsignaled', 'Que no tenga señales de riesgo'], ['review', 'Que alguien haya revisado esa versión'], ['experiment', 'Que haya un experimento a su favor']] as const).map(([k, text]) => {
    const i = h('input', { type: 'checkbox', ...(form[k] ? { checked: '' } : {}) })
    i.addEventListener('change', () => { form[k] = i.checked })
    return h('label', {}, i, text)
  })
  async function look() {
    Object.assign(form, { need: need.value.trim(), also: also.value.trim(), condition: condition.value.trim() })
    if (!form.need) { box.replaceChildren(waiting()); return need.focus() }
    box.replaceChildren(h('p', { class: 'loading' }, 'Buscando tus palabras y leyendo lo que se declaró'))
    try { await ready; box.replaceChildren(answer(shell, await ask<Answer>('evidence.recommend', { need: form.need, also: form.also || undefined, condition: form.condition || undefined, licensed: form.licensed, unsignaled: form.unsignaled, review: form.review, experiment: form.experiment }))); shell.say(box.querySelector('h2')!.textContent!) }
    catch (e) { box.replaceChildren(waiting()); throw e }
  }
  const go = action('Buscar una recomendación', look, { class: 'main' }, { BAD_TEXT: 'Ese texto no se puede buscar. Escríbelo en una o dos frases.', NEED_NOT_SEARCHABLE: 'No hay palabras suficientes para buscar. Di qué quieres hacer y con qué.' }), run = () => go.querySelector('button')!.click()
  need.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); run() } })
  const waiting = () => h('section', { class: 'start' }, art('compass'), h('div', {}, h('h2', {}, 'Di qué necesitas'), h('p', {}, 'MCL busca tus palabras en la biblioteca y lee lo que se declaró de cada versión exacta. Si nada le da una razón, no sugiere ninguna.'),
    h('p', { class: 'quiet' }, 'Prueba con: ', ...EXAMPLES.flatMap((t, i) => [i ? ', ' : null, button(t, () => { need.value = t; run() }, { class: 'link' })]), '.')))
  box.append(waiting())
  const ready = measured().catch(() => {})                       // the records of the experiments are made the first time; without them the engine makes them all at once
  if (form.need) void look().catch(() => {})                     // the person comes back from a card: the same answer, asked again
  return h('div', { class: 'desk' }, h('div', { class: 'index ask-for' }, field('Qué necesitas hacer', need), h('fieldset', {}, h('legend', {}, 'Solo si cumple'), ...real),
    h('details', form.also || form.condition ? { open: '' } : {}, h('summary', {}, 'Añadir otras palabras o una condición'), field('Dicho de otra manera', also), field('Una condición que MCL no puede comprobar', condition, 'No filtra nada. Queda anotada como algo que te toca comprobar.')), go), box)
}

function answer(shell: Shell, r: Answer): HTMLElement {
  const first = r.candidates.filter(c => c.first), none = r.decision === 'ABSTAIN', why = r.because.map(c => BECAUSE[c] ?? c).join(' '), more = r.counts.candidates - r.candidates.length
  const title: Child[] = none ? ['MCL no sugiere ninguna'] : r.tied > 1 ? [`Hay ${r.tied} empatadas`] : ['Mira primero ', named(first[0].book), ` ${declared(first[0].book?.declared_ref) ?? ''}`]
  const next = r.because.includes('NOTHING_FOUND') ? h('p', {}, 'No encontrarla no prueba que no exista. Prueba con otras palabras, también en inglés, o ', button('explora la biblioteca', () => shell.go({ view: 'explore' }), { class: 'link' }), '.')
    : r.because.includes('ALL_LEFT_OUT') ? h('p', {}, r.left_out.some(c => c.because.some(b => b.constraint !== 'TEXT_SIGNALS')) ? 'Abajo está el motivo de cada una. Si una condición no te importa, quítala y busca otra vez.' : 'MCL no sugiere una capacidad cuyo texto intenta dar órdenes, aunque coincidan las palabras.') : none ? h('p', {}, 'Abajo está lo que se declaró. Quizá a ti no te importe: esa decisión es tuya.') : null
  return h('article', { 'data-decision': r.decision }, h('div', { class: 'start' }, none && art('scale'), h('div', {}, h('h2', {}, ...title), h('p', { class: 'verdict' }, why), next)), ...r.searches.map(searched),
    r.candidates.length > 0 && section(none ? 'Las que coinciden' : 'De dónde sale', quiet(`El orden dice cuántas palabras coinciden y qué se declaró. No dice cuál es buena ni segura.${more > 0 ? ` Hay ${more} más que no se muestran.` : ''}`), h('ol', { class: 'candidates' }, ...r.candidates.map(c => candidate(shell, c)))),
    r.left_out.length > 0 && section('Las que quedaron fuera', h('ul', { class: 'out' }, ...r.left_out.map(c => h('li', {}, h('strong', {}, named(c.book)), c.book && h('span', { class: 'quiet' }, which(c.book)),
      ...c.because.map(b => h('p', {}, b.constraint.startsWith('REQUIRES_') ? `${CONSTRAINT[b.constraint] ?? b.constraint}: ${HAD[String(b.value)] ?? b.value}.` : CONSTRAINT[b.constraint] ?? b.constraint)))))),
    h('p', { class: 'quiet' }, r.check === 'HOLDS' ? 'MCL volvió a leer cada registro citado y la respuesta se sostiene. Huella: ' : 'Al volver a leer los registros citados, la respuesta ya no se sostiene. Busca otra vez. Huella: ', h('code', {}, r.digest.slice(0, 12))))
}

function searched(q: Answer['searches'][number]): HTMLElement {
  const u = q.untrusted
  return h('p', { class: 'searched' }, 'Se buscó ', ...u.words.map(w => h('span', { class: 'word', ...(u.in_no_capability.includes(w) ? { 'data-none': '' } : {}) }, w, u.in_no_capability.includes(w) && h('small', {}, 'no aparece'))), u.ignored.length > 0 && h('span', { class: 'quiet' }, `Sin contar ${u.ignored.join(', ')}.`),
    u.suggestion && h('span', { class: 'quiet' }, `Quizá querías decir ${u.suggestion}.`))
}

function candidate(shell: Shell, c: Candidate): HTMLElement {
  const b = c.book, n = c.words.terms_matched ?? 0, notches = h('span', { class: 'notches', 'aria-hidden': 'true' }, ...Array.from({ length: Math.min(c.words.of, 24) }, (_, i) => h('i', i < n ? { 'data-on': '' } : {}))), other = c.not_counted.filter(w => w === 'OTHER_VERSION').length
  return h('li', {}, h('h3', {}, named(b)), b && h('p', { class: 'quiet' }, which(b), c.first ? '' : `, en el grupo ${c.group}`),
    h('div', { class: 'two' }, h('div', { class: 'match' }, h('h4', {}, 'Coincide en el texto'), h('p', {}, notches, `Tiene ${n} de ${plural(c.words.of, 'palabra', 'palabras')}${c.words.words_in_name ? `, ${c.words.words_in_name} en su nombre` : ''}.`), ...c.facts.map(fact)),
      h('div', { class: 'known' }, h('h4', {}, 'Evidencia de esta versión'), h('p', {}, state(...(WEIGHT[c.evidence] ?? [c.evidence, 'plain'] as [string, Tone]))), ...c.records.map(r => record(shell, r)),
        other > 0 && h('p', { class: 'quiet' }, `${plural(other, 'registro habla', 'registros hablan')} de otra versión. No se ${other === 1 ? 'contó' : 'contaron'}.`))),
    h('details', {}, h('summary', {}, `Lo que MCL no sabe de ella (${c.unknowns.length})`), list(c.unknowns.map(u => UNKNOWN[u] ?? u))),
    b && h('div', { class: 'do' }, button('Ver qué se sabe', () => shell.go({ view: 'evidence', id: b.id })), addToProject(shell, b.id, b.untrusted.name || 'Sin nombre')))
}
function fact(f: Said): Child {
  switch (f.field) {
    case 'classification.license.status': return h('p', { class: 'quiet' }, 'Declara una licencia. Nadie la ha comprobado.')
    case 'place.newer_versions': return h('p', { class: 'warn' }, `Hay ${plural(Number(f.value), 'versión más nueva', 'versiones más nuevas')} de esta capacidad.`)
    case 'exact_name': return h('p', { class: 'quiet' }, 'Se llama justo como lo que escribiste.')
    case 'risk.declared_signal_count': return h('p', { class: 'warn' }, `Su texto tiene ${plural(Number(f.value), 'señal de riesgo', 'señales de riesgo')}.`)
    case 'hashes.local-package-sha256-v1': return h('p', { class: 'quiet' }, 'Su contenido exacto es ', h('code', {}, String(f.value).slice(0, 12)), '.')
    default: return h('p', { class: 'quiet' }, `${f.field}: ${f.value ?? 'no consta'}`)
  }
}
/** What one record says of this version, and whether it counted. */
function record(shell: Shell, r: Candidate['records'][number]): HTMLElement {
  const value = (f: string) => r.says.find(x => x.field === f)?.value, points = (s: string) => r.says.filter(x => x.value === s && x.field.startsWith('points.')).map(x => POINT[x.field.split('.')[1]] ?? x.field)
  if (r.kind === 'review') {
    const bad = points('FINDING'), clear = points('NO_FINDING_IN_SCOPE').length, unknown = points('UNKNOWN').length
    return h('p', {}, 'Una revisión declarada: ', [bad.length ? `hallazgo en ${bad.map(p => `«${p}»`).join(' y ')}` : '', clear ? `${plural(clear, 'punto sin hallazgos', 'puntos sin hallazgos')}, que no suman a favor` : '', unknown ? `${plural(unknown, 'punto', 'puntos')} sin saberse` : ''].filter(Boolean).join('; ') || 'no miró ningún punto', '.')
  }
  const own = value('verdict'), was = value('as_baseline.verdict'), words = own ? VERDICT[String(own)]?.[0] : VERDICT[String(was)]?.[1], invented = ['simulated', 'synthetic'].includes(String(value('data') ?? value('as_baseline.data')))
  return h('p', {}, own ? 'Un experimento: ' : 'Fue la referencia de un experimento: ', `${words ?? own ?? was}. `, invented && 'No cuenta, porque sus datos son inventados. ', r.name && button('Ver el experimento', () => shell.go({ view: 'evidence', tab: 'evaluations', at: r.name! }), { class: 'link' }))
}
