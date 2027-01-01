// The community: one table with two sides. Whoever contributes prepares a file; whoever takes care of the library reads what arrived and decides.
// Owner: community. A file has an id that the bridge gives: the page knows no path, and nothing is sent.
import { ask, BridgeError } from '../bridge.js'
import { button, h, s, type Child } from '../dom.js'
import type { Page, Route, Shell } from '../page.js'
import type { Book, Books, Foreign } from '../types.js'
import { action, confirm, done, empty, facts, failed, field, head, notice, page, quiet, section, state, table, tabs, type Tone } from '../ui.js'
import { declared, kindOf, onlyDay, plural, SIGNALS, version } from '../words.js'

type Said = Foreign & { file?: string; author?: string; who?: string; reason?: string; original_key?: string }
type Choice = 'accept' | 'changes' | 'reject'
interface Piece {
  number: number; id: string; kind: string | null; package_sha256: string; skill_md_sha256: string; declared_version: string | null; signals: string[] | null; imported_on: string
  how: string; license_rule: string | null; not_shown: string[]; untrusted: Said
}
interface Entry { what: Choice | 'written' | 'brought' | 'withdrawn'; at: string; file: string; file_sha256: string; version_sha256: string | null; version?: string | null; records?: number; untrusted: Said }
interface Decision extends Entry { expired: 'LIBRARY_CHANGED' | 'FILE_CHANGED' | null }
interface Ours { id: string; declared_version: string | null; package_sha256: string | null; untrusted: Said }
interface Arrived extends Piece { state: string; reason: string | null; differs: string[]; enters: boolean; yours: Ours[]; yours_total: number; seen: string; decision: Decision | null }
interface Envelope { id: string; mine: boolean; bytes: number; sha256: string; problem: string | null; pieces: { state: string; decided: Choice | null; untrusted: Said }[]; brought: boolean; untrusted: Said }
interface Table { files: Envelope[]; log: Entry[]; log_total: number }
interface Opened { id: string; mine: boolean; bytes: number; sha256: string; records: number; pieces: Arrived[]; waits_for: string | null; brought: { batch: string; records: number } | null; untrusted: Said }
interface Finding { stops: boolean; rule: string; piece: number | null; field: string }
interface Plan { ready: boolean; plan_sha256: string | null; package: { bytes: number; sha256: string } | null; pieces: Piece[]; author: { untrusted: Said } | null; findings: Finding[]; left_out: string[]; names_searched: number }
interface Written { file: string; name: string; bytes: number; sha256: string; pieces: number }
interface Coming { plan_sha256: string; records_now: number; pieces: { id: string; enters: boolean; declared_version: string | null; untrusted: Said }[] }

// What the person was doing, while the window is open. It is not stored.
const now = { file: '', piece: 0, who: '', author: '', keep: '', chosen: new Map<string, string>(), drafts: new Map<string, string>() }

const STAMP: Record<Choice, [string, Tone]> = { accept: ['Aceptada', 'good'], changes: ['Cambios pedidos', 'warn'], reject: ['Rechazada', 'bad'] }
const FIELDS: Record<string, string> = { name: 'nombre', summary: 'descripción', license: 'licencia', path: 'ruta', original_key: 'lugar', declared_ref: 'versión', signals: 'señales', provenance: 'procedencia', author: 'nombre de quien lo prepara' }
const LEFT_OUT: Record<string, string> = {
  FILES: 'Los archivos de cada capacidad. MCL guarda sus huellas, no los archivos.', HOUR: 'La hora de cada importación. Solo viaja el día, contado en hora universal (UTC).', BATCH: 'El lote de importación y lo que rechazó.',
  EXPERIENCE: 'Tu memoria de experiencias. Ni siquiera se lee.', OTHERS: 'Cualquier otra ficha de tu biblioteca.',
}
const HOW: Record<string, [string, string]> = {               // as whoever prepares reads it, and as whoever receives it does
  SCANNED_BY_THE_CONTRIBUTOR: ['Se analizó en tu equipo', 'Se analizó en el equipo de quien preparó el archivo, según ese archivo'],
  RECEIVED_FROM_AN_EXCHANGE_NOT_RESCANNED: ['La recibiste de otra persona, sin analizarla aquí', 'Quien preparó el archivo la recibió de otra persona, sin analizarla'], UNKNOWN: ['No se sabe cómo se analizó', 'No se sabe cómo se analizó'],
}
const HERE: Record<string, [string, Tone]> = { NEW: ['No la tienes', 'plain'], ALREADY_PRESENT: ['Ya la tienes, idéntica', 'plain'], CONFLICT: ['Choca con una tuya', 'warn'] }
/** What a rule found, after "contiene ...", or a whole sentence when it is about something else. */
const FOUND: Record<string, string> = {
  PERSONAL_PATH: 'una ruta de la carpeta de una persona', LOCAL_PATH: 'una ruta de un equipo', NETWORK_PATH: 'una ruta de una red privada', EMAIL: 'un correo electrónico', PHONE: 'un teléfono',
  INTERNAL_ADDRESS: 'una dirección de una red privada', CATALOGUE_ID: 'un identificador de otro catálogo', KEY: 'algo con forma de clave', LONG_HEX: 'un número hexadecimal largo, quizá una clave',
  COMMIT_LIKE: 'un número con forma de commit', SECRET_WORD: 'una palabra como «contraseña» seguida de algo', LONG_MIXED: 'una serie larga de letras y números', ROOTED_PATH: 'una ruta desde la raíz de un disco',
  HOME_VARIABLE_PATH: 'una ruta de una carpeta personal', URL: 'una dirección web', HIDDEN_TEXT: 'caracteres que no se ven en pantalla', TEXT_TOO_LONG: 'un texto demasiado largo', PRIVATE_NAME: 'un nombre que no debe salir',
}
const RULES: Record<string, string> = {
  LICENSE_NOT_DECLARED: 'no declara licencia. Sin ella, nadie ha dado permiso para compartirla.', LICENSE_RESTRICTS: 'su licencia no parece permitir que se comparta.', LICENSE_NOT_RECOGNISED: 'MCL no reconoce su licencia. Léela antes de compartirla.',
  NOT_SCANNED_HERE: 'sus huellas y señales las declaró otra persona. Este equipo nunca vio sus archivos.', UNKNOWN_SIGNAL: 'lleva una señal que MCL no escribe.', NOT_EXPORTABLE: 'tiene un dato que un aporte no admite.',
}
const ALTERED = ['Este archivo cambió después de prepararse', 'Su contenido no coincide con las huellas que lleva dentro. MCL no lo abre ni muestra sus fichas, porque ya no se sabe cuál parte es la original.', 'Pide otra copia a quien te lo dio.']
const FOREIGN = ['Este archivo no es un aporte de MCL, o llegó incompleto', 'No se pudo leer como aporte. MCL no extrajo nada.', 'Comprueba que sea el archivo correcto y pide otra copia.']
const PROBLEMS: Record<string, string[]> = {
  ALTERED_FILE: ALTERED, ALTERED_MANIFEST: ALTERED, NOT_CANONICAL: ALTERED, UNEXPECTED_FILE: ALTERED, MISSING_FILE: ALTERED, NOT_A_PACKAGE: FOREIGN, COMPRESSED_FILE: FOREIGN, UNREADABLE: FOREIGN,
  UNSUPPORTED_FORMAT: ['Este aporte usa un formato que esta versión no conoce', 'MCL no lo abre a medias.', 'Pide que lo preparen con tu misma versión de MCL.'],
}
const WAITS: Record<string, string> = {
  NOT_DECIDED: 'Un archivo entra completo o no entra. Primero decide sobre cada ficha que entraría.', NOT_ACCEPTED: 'Un archivo entra completo o no entra, y este trae una ficha que no aceptaste. Pide otro archivo solo con lo aceptado.',
  DECISION_EXPIRED: 'Una de tus decisiones ya no vale, porque algo cambió después. Lee la ficha y decide otra vez.', NOTHING_NEW: 'Todo lo que trae ya está en tu biblioteca. No hay nada que incorporar.', LIBRARY_REFUSES: 'Tu biblioteca no admite importaciones en este momento.',
}
const NO: Record<string, string> = {
  ...WAITS, WHO_MISSING: 'Escribe quién decide.', REASON_MISSING: 'Escribe el motivo.', NOT_WHAT_WAS_SEEN: 'Algo cambió desde que leíste esta ficha. Abre el archivo otra vez.', PLAN_SHA_MISMATCH: 'Lo que ibas a confirmar cambió. Revísalo otra vez.',
  BLOCKED: 'Hay algo que no puede salir. Revisa los avisos.', AUTHOR: 'El nombre debe ser una sola línea de hasta 200 caracteres visibles.', NOT_BROUGHT: 'Este archivo ya no tiene nada en tu biblioteca.', NO_SUCH_FILE: 'Ese archivo ya no está en la mesa.',
  SELECTION: 'Elige entre 1 y 12 fichas distintas.', NOT_FOUND: 'Una de las fichas elegidas ya no está en tu biblioteca.', TOO_LARGE: 'Este aporte es demasiado grande para mostrarlo aquí.',
}

const size = (bytes: number) => `${(bytes / 1024).toLocaleString('es-MX', { maximumFractionDigits: 1 })} KB`
const code = (text: string) => h('code', {}, text)
const nameOf = (u: Said) => u.name || 'Ficha sin nombre'
const clock = (iso: string) => new Date(iso).toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const when = (iso: string) => `${new Date(iso).toLocaleDateString('es-MX', { day: 'numeric', month: 'long' })}, ${clock(iso)}`
const list = (cls: string, items: Child[]) => h('ul', { class: cls }, ...items.map(i => h('li', {}, i)))

/** An envelope: closed when it waits, open when everything in it is decided, torn when it cannot be trusted. */
function envelope(kind: 'closed' | 'open' | 'torn'): SVGElement {
  return s('svg', { class: 'envelope', viewBox: '0 0 44 36', width: '44', height: '36', 'aria-hidden': 'true' }, s('rect', { x: '2', y: '10', width: '40', height: '24', rx: '2' }),
    kind === 'open' ? s('path', { d: 'M2 12 L22 1 L42 12 L22 24 Z' }) : s('path', { d: 'M2 11 L22 25 L42 11' }), kind === 'torn' && s('path', { class: 'tear', d: 'M27 10 l-4 6 5 4 -5 6 4 8' }))
}

/** One card as it travels, field by field, on paper, which is light in both themes. What must not leave says so in its place. */
function paper(p: Piece, received: boolean, stamp: Child = null): HTMLElement {
  const u = p.untrusted, held = (name: string) => p.not_shown.includes(name) ? h('em', { class: 'held' }, 'Aquí hay algo privado. No se muestra ni sale.') : null
  const text = (name: 'name' | 'summary', none: string): Child => held(name) ?? (u[name] || none)
  const license = held('license') ?? (p.license_rule === 'LICENSE_NOT_DECLARED' ? h('strong', {}, 'No declarada') : `${u.license}, declarada y sin comprobar`)
  return h('article', { class: 'paper', 'data-theme': 'light' }, h('p', { class: 'mark', 'aria-hidden': 'true' }, ...(held('path') ? ['privado'] : (u.path || '').split('/').slice(0, -1)).map(x => h('span', {}, x)), h('span', {}, declared(p.declared_version) ?? 's. v.')),
    h('div', { class: 'written' }, h('h3', {}, text('name', 'Ficha sin nombre')), h('blockquote', {}, text('summary', 'Su autor no escribió ninguna descripción.')),
      facts([['Tipo', kindOf(p)], ['Versión declarada', held('declared_ref') ?? declared(p.declared_version) ?? 'No declara'], ['Licencia', license], ['Ruta de origen', held('path') ?? code(u.path || 'No disponible')], ['Lugar', held('original_key') ?? code(u.original_key || 'No disponible')],
        [p.kind === 'skill' ? 'Señales en su texto' : 'Señales en su archivo', held('signals') ?? (p.signals!.length ? list('', p.signals!.map(x => SIGNALS[x] ?? x)) : 'Ninguna')], ['Análisis', HOW[p.how]?.[received ? 1 : 0] ?? p.how], [received ? 'La importó quien lo preparó' : 'Importada', `${onlyDay(p.imported_on)} (UTC)`],
        ['Huella del contenido', code(p.package_sha256)], ['Huella del archivo principal', code(p.skill_md_sha256)], ['Identificador', code(p.id)]])), stamp)
}

/** One card, or one divider for each. `open` draws the one that is chosen. */
function cards(pieces: Piece[], first: number, marks: (i: number) => string, open: (i: number) => HTMLElement): HTMLElement {
  if (pieces.length === 1) return open(0)
  return h('div', { class: 'dividers' }, tabs('Fichas de este archivo', pieces.map((p, i) => ({ id: 'piece-' + i, text: `${p.not_shown.includes('name') ? 'Ficha ' + p.number : nameOf(p.untrusted)}${marks(i)}`, open: () => open(i) })), 'piece-' + first))
}

// --- whoever takes care of the library -----------------------------------------------------------------------------------------

function against(shell: Shell, p: Arrived): HTMLElement {
  const mine = p.yours.at(-1), see = mine && button('Ver la tuya', () => shell.go({ view: 'card', id: mine.id, from: { view: 'community', tab: 'receive' } }), { class: 'link' })
  if (p.state === 'NEW') return h('p', {}, 'No tienes nada en ese lugar ni con esa huella.')
  if (p.state === 'ALREADY_PRESENT') return h('p', {}, 'Ya la tienes, idéntica. Si el archivo entra, esta ficha no se repite. ', see)
  const why = p.reason === 'SAME_PLACE_OTHER_CONTENT' ? 'Ocupa el mismo lugar que una tuya, con otro contenido. Si entra, quedará como una versión más, aunque venga de otro equipo.'
    : p.reason === 'CONTRADICTORY_HASHES' ? 'Declara la huella de una tuya con otro archivo principal. Las dos cosas no pueden ser verdad.' : `Tiene el mismo contenido que una tuya y otros datos: ${p.differs.map(d => FIELDS[d] ?? d).join(', ')}. Si el archivo entra, se queda la tuya.`
  const row = (what: string, a: Child, b: Child): Child[] => [what, a, b], u = p.untrusted
  return h('div', {}, h('p', { class: 'clash' }, why), mine ? table('La tuya y la que llega', ['', 'La tuya', 'La que llega'], [row('Versión', declared(mine.declared_version) ?? 'No declara', declared(p.declared_version) ?? 'No declara'),
    row('Descripción', mine.untrusted.summary || 'Ninguna', u.summary || 'Ninguna'), row('Licencia', mine.untrusted.license || 'No declarada', u.license || 'No declarada'),
    row('Huella', code((mine.package_sha256 ?? '').slice(0, 16)), code(p.package_sha256.slice(0, 16)))]) : null, p.yours_total > 1 ? quiet(`Se compara con la más reciente de las ${p.yours_total} que tienes ahí.`) : null, see)
}

function careful(d: Opened, p: Arrived): string[] {
  return [p.untrusted.injection_signals.length && 'Su texto parece dar instrucciones. MCL lo muestra como texto y no lo obedece.', p.license_rule === 'LICENSE_NOT_DECLARED' && 'No declara licencia. Puedes guardarla aquí, pero MCL no te dejará compartirla otra vez.',
    p.license_rule === 'LICENSE_RESTRICTS' && 'Su licencia no parece permitir que se comparta.', p.license_rule === 'LICENSE_NOT_RECOGNISED' && 'MCL no reconoce su licencia. Léela con calma.',
    p.how !== 'SCANNED_BY_THE_CONTRIBUTOR' && 'Quien preparó el archivo tampoco vio los archivos de esta capacidad.', d.records > 0 && `El archivo trae además ${plural(d.records, 'registro', 'registros')} de revisión que esta ventana no muestra.`].filter(x => typeof x === 'string')
}

async function receive(shell: Shell): Promise<HTMLElement> {
  const tray = h('ul', { class: 'tray', 'aria-label': 'Archivos en la mesa' }), middle = h('div', { class: 'middle' }), slip = h('aside', { class: 'slip', 'aria-label': 'Tu decisión' })
  let turn = 0

  async function drawTray(): Promise<Envelope[]> {
    const { files } = await ask<Table>('community.table')
    if (!files.some(f => f.id === now.file)) { now.file = files[0]?.id ?? ''; now.piece = 0 }
    tray.replaceChildren(...files.map(f => {
      const ready = f.pieces.filter(p => p.decided).length, all = f.pieces.length > 0 && ready === f.pieces.length
      const says: [string, Tone] = f.problem ? ['No se puede abrir', 'bad'] : f.brought ? ['Incorporado', 'good'] : f.mine ? ['Lo preparaste tú', 'plain'] : all ? ['Decidido', 'good'] : [ready ? `${ready} de ${f.pieces.length} decididas` : 'Por revisar', 'warn']
      const b = h('button', { type: 'button', ...(f.id === now.file ? { 'aria-current': 'true' } : {}) }, envelope(f.problem ? 'torn' : all ? 'open' : 'closed'),
        h('span', { class: 'who' }, h('strong', {}, f.untrusted.file ?? ''), h('span', { class: 'quiet' }, f.problem ? size(f.bytes) : `${plural(f.pieces.length, 'ficha', 'fichas')}, ${size(f.bytes)}`), state(...says)))
      b.addEventListener('click', () => { now.file = f.id; now.piece = 0; for (const x of tray.querySelectorAll('button')) x === b ? x.setAttribute('aria-current', 'true') : x.removeAttribute('aria-current'); open(f).then(() => shell.say(`${f.untrusted.file}, abierto en la mesa.`)) })
      return h('li', {}, b)
    }))
    return files
  }

  async function open(f: Envelope) {
    const mine = ++turn
    middle.setAttribute('aria-busy', 'true')
    let drawn: () => void
    if (f.problem) {
      const [what, why, next] = PROBLEMS[f.problem] ?? ['No se puede abrir este archivo', 'Algo en él no cumple lo que MCL admite en un aporte.', 'Pide otra copia a quien te lo dio.']
      drawn = () => { middle.replaceChildren(notice(what, h('div', { class: 'why-not' }, h('p', {}, why), h('p', {}, next)), f.problem!), facts([['Archivo', f.untrusted.file ?? ''], ['Huella', code(f.sha256)]])); slip.replaceChildren(h('h2', {}, 'Tu decisión'), quiet('No hay nada que decidir sobre un archivo que no se puede leer.')) }
    } else try { const d = await ask<Opened>('community.look', { file: f.id }); drawn = () => draw(d) } catch (e) { drawn = () => { middle.replaceChildren(failed(e, () => open(f), NO)); slip.replaceChildren() } }
    if (mine !== turn) return
    drawn()
    middle.removeAttribute('aria-busy')
  }

  /** After a change: the tray and the file are drawn again, and the result is where the person was. */
  async function changed(d: Opened, said: string) { await drawTray(); draw(d); done(shell, said); slip.querySelector<HTMLElement>('h2')?.focus() }

  function draw(d: Opened) {
    now.piece = Math.min(now.piece, d.pieces.length - 1)
    middle.replaceChildren(h('div', { class: 'cover' }, h('h2', {}, d.untrusted.file ?? ''), h('p', {}, d.mine ? 'Lo preparaste tú en esta ventana. Así lo leería quien lo reciba.' : d.untrusted.author ? `Dice que lo preparó «${d.untrusted.author}». Nadie lo ha comprobado.` : 'No dice quién lo preparó.'),
      h('details', {}, h('summary', {}, 'Está íntegro. Ver su huella'), code(d.sha256), quiet('Compárala por otro medio con la que tenga quien te lo dio. Que coincida no dice quién lo hizo.'))),
    cards(d.pieces, now.piece, i => { const x = d.pieces[i].decision; return x ? `, ${STAMP[x.what as Choice][0].toLowerCase()}` : '' }, i => {
      now.piece = i
      const p = d.pieces[i], x = p.decision, notes = careful(d, p)
      drawSlip(d, p)
      return h('div', { class: 'reading' }, notes.length ? h('section', { class: 'notes' }, h('h2', {}, 'Antes de decidir'), list('dots', notes)) : null,
        paper(p, true, x && h('p', { class: 'stamp', 'data-tone': STAMP[x.what as Choice][1], ...(x.expired ? { 'data-old': '' } : {}) }, STAMP[x.what as Choice][0], h('span', {}, x.expired ? 'ya no vale' : `por ${x.untrusted.who}`))),
        section('Frente a tu biblioteca', against(shell, p)))
    }))
  }

  function drawSlip(d: Opened, p: Arrived) {
    const x = p.decision, last = x && h('div', { class: 'last' }, h('p', {}, `${x.untrusted.who} la dejó como «${STAMP[x.what as Choice][0].toLowerCase()}» a las ${clock(x.at)}.`), h('blockquote', {}, x.untrusted.reason ?? ''),
      x.expired && h('p', { class: 'warn' }, x.expired === 'FILE_CHANGED' ? 'El archivo cambió después. Esta decisión ya no vale.' : 'Tu biblioteca cambió después. Esta decisión ya no vale.'))
    if (d.mine) { slip.replaceChildren(h('h2', { tabindex: '-1' }, 'Decide quien lo recibe'), quiet('Este aporte salió de tu biblioteca, así que todo lo que trae ya está en ella. No hace falta que lo revises tú.')); return }
    const who = h('input', { type: 'text', maxlength: '80', autocomplete: 'off', spellcheck: 'false', value: now.who }), reason = h('textarea', { rows: '4', maxlength: '600' }), draft = `${d.id} ${p.id}`
    reason.value = now.drafts.get(draft) ?? ''
    reason.addEventListener('input', () => now.drafts.set(draft, reason.value))
    who.addEventListener('input', () => { now.who = who.value })
    const decide = (choice: Choice, text: string, cls: Record<string, string> = {}) => action(text, async () => {
      now.who = who.value
      for (const [box, wrong] of [[reason, 'REASON_MISSING'], [who, 'WHO_MISSING']] as const) if (!box.value.trim()) { box.focus(); throw new BridgeError(wrong, false) }
      const got = await ask<Opened>('community.decide', { file: d.id, piece: p.id, seen: p.seen, choice, who: who.value, reason: reason.value })
      now.drafts.delete(draft)
      await changed(got, `${nameOf(p.untrusted)}: ${STAMP[choice][0].toLowerCase()}.`)
    }, cls, NO)
    slip.replaceChildren(h('h2', { tabindex: '-1' }, x ? 'Ya decidiste' : 'Tu decisión'), last || quiet(`Sobre ${nameOf(p.untrusted)}, ${version(p.declared_version)}, y solo sobre la huella ${p.package_sha256.slice(0, 12)}.`), state(...(HERE[p.state] ?? [p.state, 'plain'])),
      h('details', x && !x.expired ? {} : { open: '' }, h('summary', {}, x ? 'Decidir otra vez' : 'Leí la ficha y decido'), field('Motivo', reason), field('Quién decide', who, 'Se anota tal como lo escribas. MCL no comprueba quién eres.'),
        h('div', { class: 'choices' }, decide('accept', 'Aceptar la ficha', { class: 'main' }), decide('changes', 'Pedir cambios'), decide('reject', 'Rechazar'))),
      quiet('Aceptar no la instala, no la publica y no le da permisos.'), h('div', { class: 'entry' }, ...entry(d)))
  }

  function entry(d: Opened): Child[] {
    const box = h('div', {}), title = h('h2', {}, 'Incorporar a tu biblioteca')
    if (d.brought) {
      const { batch, records } = d.brought, n = plural(records, 'ficha', 'fichas'), first = d.pieces.find(p => d.pieces.length === 1 || p.decision)
      return [title, h('p', {}, `${records === 1 ? 'Entró' : 'Entraron'} ${n}. ${records === 1 ? 'Sigue' : 'Siguen'} sin evaluarse y sin instalarse.`), first && button('Ver en la biblioteca', () => shell.go({ view: 'card', id: first.id, from: { view: 'community', tab: 'receive' } }), { class: 'link' }),
        action('Retirar lo incorporado', async () => {
          if (!await confirm(`¿Retirar ${n} de tu biblioteca?`, [h('p', {}, 'Se borra solo lo que entró con este archivo. Lo que ya tenías no cambia, y el archivo se queda en la mesa.'), h('p', {}, 'Si añadiste alguna a un proyecto, ese proyecto conservará una referencia a algo que ya no está.')], `Retirar ${n}`, true)) return
          const left = await ask<Opened & { text_cleared: boolean }>('community.withdraw', { file: d.id, batch })
          await changed(left, `${records === 1 ? 'Se retiró' : 'Se retiraron'} ${n} de tu biblioteca.${left.text_cleared ? '' : ' Su texto todavía puede leerse dentro del archivo de la biblioteca.'}`)
        }, {}, NO)]
    }
    if (d.waits_for) return [title, quiet(WAITS[d.waits_for] ?? d.waits_for)]
    box.append(action('Ver qué entraría', async () => {
      const c = await ask<Coming>('community.entry', { file: d.id }), come = c.pieces.filter(p => p.enters).length, n = plural(come, 'ficha', 'fichas')
      box.replaceChildren(list('coming', c.pieces.map(p => h('span', {}, h('strong', {}, nameOf(p.untrusted)), p.enters ? ` ${version(p.declared_version)}, entra` : ' ya la tienes, no se repite'))),
        h('p', {}, `Tu biblioteca pasaría de ${c.records_now} a ${plural(c.records_now + come, 'registro', 'registros')}.`), h('p', { class: 'quiet' }, 'Huella de este plan: ', code(c.plan_sha256.slice(0, 16))),
        action(`Incorporar ${n}`, async () => {
          if (!await confirm(`¿Incorporar ${n} a tu biblioteca?`, [h('p', {}, `Se importará lo que trae «${d.untrusted.file}», tal como lo acabas de ver. Podrás retirarlo después.`), h('p', {}, 'Entra solo la ficha: ni se instala ni se autoriza nada, y queda sin evaluar.')], `Incorporar ${n}`)) return
          await changed(await ask<Opened>('community.bring', { file: d.id, plan: c.plan_sha256 }), `${come === 1 ? 'Se incorporó' : 'Se incorporaron'} ${n} a tu biblioteca.`)
        }, { class: 'main' }, NO))
      box.querySelector('button')?.focus()
    }, {}, NO))
    return [title, quiet('Aceptaste todo lo que entraría. Falta un paso aparte: ver el plan y confirmarlo.'), box]
  }

  const files = await drawTray()
  if (!files.length) return empty('letter', 'No hay ningún archivo en la mesa', 'Aquí aparecerán los aportes que prepares y los que recibas.')
  open(files.find(f => f.id === now.file)!)
  return h('div', { class: 'mesa' }, h('div', { class: 'side-a' }, h('h2', {}, 'En la mesa'), tray, quiet('Los de esta versión son ejemplos inventados, más los que prepares tú. Abrir un archivo de tu equipo todavía no está disponible.')), middle, slip)
}

// --- whoever contributes -------------------------------------------------------------------------------------------------------

async function prepare(shell: Shell, seeFile: () => void): Promise<HTMLElement> {
  const found = h('ul', { class: 'pick' }), middle = h('div', { class: 'middle' }), slip = h('aside', { class: 'slip', 'aria-label': 'El sobre' }), count = h('p', { class: 'quiet', role: 'status' })
  const words = h('input', { type: 'text', maxlength: '256', autocomplete: 'off', spellcheck: 'false' })
  const author = h('input', { type: 'text', maxlength: '200', autocomplete: 'off', spellcheck: 'false', value: now.author }), keep = h('input', { type: 'text', maxlength: '400', autocomplete: 'off', spellcheck: 'false', value: now.keep })
  const result = h('div', { class: 'result' }), stays = h('details', {}, h('summary', {}, 'Lo que se queda aquí'))
  let turn = 0, searched = 0

  const row = (b: Book) => {
    const name = b.untrusted.name || 'Ficha sin nombre', toggle = h('button', { type: 'button', 'aria-pressed': String(now.chosen.has(b.id)) }, h('strong', {}, name), h('span', { class: 'quiet' }, `${b.untrusted.collection ?? 'Sin colección'}, ${version(b.declared_ref)}`))
    toggle.addEventListener('click', () => { now.chosen.has(b.id) ? now.chosen.delete(b.id) : now.chosen.set(b.id, name); toggle.setAttribute('aria-pressed', String(now.chosen.has(b.id))); read() })
    return h('li', {}, toggle)
  }
  async function find() {
    const mine = ++searched, query = words.value.trim() || undefined
    try {
      const d = await ask<Books>('library.books', { query })
      if (mine !== searched) return
      found.replaceChildren(...d.items.map(row))
      count.textContent = d.items.length ? (d.next_cursor ? 'Hay más. Busca por palabra para encontrarlas.' : '') : 'Ninguna ficha contiene esas palabras.'
    } catch (e) { if (mine === searched) found.replaceChildren(h('li', {}, failed(e, find))) }
  }
  const drop = (id: string) => { now.chosen.delete(id); find(); read() }

  function warnings(d: Plan, stops: boolean): HTMLElement[] {
    const items = d.findings.filter(f => f.stops === stops && f.piece !== null || f.stops === stops && f.field === 'author').map(f => {
      const p = d.pieces.find(x => x.number === f.piece), name = !p ? 'El nombre de quien lo prepara' : p.not_shown.includes('name') ? `La ficha ${p.number}` : nameOf(p.untrusted)
      return h('span', {}, h('strong', {}, name), RULES[f.rule] ? `: ${RULES[f.rule]} ` : ` contiene ${FOUND[f.rule] ?? 'algo que MCL no admite'}${p ? ` en su ${FIELDS[f.field] ?? f.field}` : ''}. `, p && stops ? button('Quitarla', () => drop(p.id), { class: 'link', 'aria-label': `Quitar ${name}` }) : null)
    })
    return items.length ? [h('section', { class: stops ? 'stops' : 'notes' }, h('h2', {}, stops ? 'Esto no puede salir' : 'Conviene que lo mires'), list('dots', items))] : []
  }

  async function read() {
    const mine = ++turn, ids = [...now.chosen.keys()]
    now.author = author.value; now.keep = keep.value
    if (!ids.length) {
      middle.replaceChildren(empty('letter', 'Elige qué quieres compartir', 'Aquí verás cada ficha tal como viajará, campo por campo, antes de crear nada.')); result.replaceChildren(); stays.hidden = true
      return
    }
    middle.setAttribute('aria-busy', 'true')
    let d: Plan
    try { d = await ask<Plan>('community.prepare', { ids, author: author.value, keep: keep.value }) } catch (e) {
      if (mine === turn) { middle.replaceChildren(failed(e, read, NO), button('Vaciar la selección', () => { now.chosen.clear(); find(); read() })); middle.removeAttribute('aria-busy'); result.replaceChildren() }
      return
    }
    if (mine !== turn) return
    const stopped = new Set(d.findings.filter(f => f.stops).map(f => f.piece))
    middle.removeAttribute('aria-busy')
    middle.replaceChildren(h('div', { class: 'cover' }, h('h2', {}, d.ready ? 'Así viajará' : 'Así está ahora'), h('p', {}, 'Lee cada campo. Lo que ves es todo lo que saldría de aquí; si algo no debe ser público, quita la ficha.'),
      h('p', {}, d.author ? `Dirá que lo preparó «${d.author.untrusted.name}», sin que nadie lo compruebe.` : 'No dirá quién lo preparó.')), ...warnings(d, true),
      cards(d.pieces, 0, i => stopped.has(d.pieces[i].number) ? ', no puede salir' : '', i => paper(d.pieces[i], false)), ...warnings(d, false))
    stays.hidden = false
    stays.replaceChildren(h('summary', {}, 'Lo que se queda aquí'), list('dots', d.left_out.map(x => LEFT_OUT[x] ?? x)))
    result.replaceChildren(h('p', { class: 'quiet' }, now.keep.trim() ? (d.names_searched === 1 ? 'Se buscó 1 nombre que no debe salir.' : `Se buscaron ${d.names_searched} nombres que no deben salir, contando los de tu sesión.`)
      : d.names_searched ? 'Solo se buscaron los nombres de tu sesión y de tu equipo. Si hay otros que no deben salir, escríbelos arriba.' : 'No se buscó ningún nombre propio. Escribe arriba los que no deben salir.'),
      d.ready ? h('div', { class: 'seal' }, facts([['Contiene', plural(d.pieces.length, 'ficha', 'fichas')], ['Tamaño', size(d.package!.bytes)], ['Huella', code(d.package!.sha256.slice(0, 16))]]),
        action('Crear el archivo', async () => {
          const w = await ask<Written>('community.write', { ids, plan: d.plan_sha256!, author: author.value, keep: keep.value })
          now.chosen.clear(); now.file = w.file; now.piece = 0; turn++
          find(); finished(w)
        }, { class: 'main' }, NO)) : h('p', { class: 'warn' }, 'No se puede crear el archivo hasta que quites o corrijas lo señalado.'))
  }

  function finished(w: Written) {
    const again = button('Preparar otro', () => { slip.replaceChildren(...form); read() }), title = h('h2', { tabindex: '-1' }, 'Tu aporte está listo')
    middle.replaceChildren(h('div', { class: 'finished' }, envelope('closed'), title, facts([['Archivo', w.name], ['Contiene', plural(w.pieces, 'ficha', 'fichas')], ['Tamaño', size(w.bytes)], ['Huella', code(w.sha256)]]),
      h('h3', {}, 'Qué hacer con él'), list('dots', ['Por ahora vive en la carpeta temporal de esta ventana y se borra al cerrarla. Guardarlo en otra carpeta todavía no está disponible en esta versión.',
        'MCL no lo envía a nadie. Compartirlo será siempre un paso tuyo, fuera de MCL.', 'Cuando lo entregues, di la huella por otro medio. Así quien lo reciba sabrá que es el mismo archivo.']),
      h('div', { class: 'choices' }, button('Verlo como quien lo recibe', seeFile, { class: 'main' }), again)))
    slip.replaceChildren()
    done(shell, `Se creó ${w.name}.`)
    title.focus()
  }

  words.addEventListener('input', () => { const t = ++searched; window.setTimeout(() => { if (t === searched) find() }, 200) })
  for (const box of [author, keep]) box.addEventListener('change', read)
  const form = [h('h2', {}, 'El sobre'), field('Quién lo prepara', author, 'Opcional. Viaja tal como lo escribas y nadie lo comprueba.'), field('Nombres que no deben salir', keep, 'Tuyos, de un cliente o de un proyecto, separados con comas. Se buscan en las fichas y no se guardan.'), stays, result]
  slip.append(...form)
  await Promise.all([find(), read()])
  return h('div', { class: 'mesa' }, h('div', { class: 'side-a' }, h('h2', {}, 'Tu biblioteca'), field('Buscar una ficha', words), count, found), middle, slip)
}

// --- what was decided ----------------------------------------------------------------------------------------------------------

async function history(): Promise<HTMLElement> {
  const { log, log_total } = await ask<Table>('community.table')
  const until = quiet('Este historial dura lo que esta ventana: MCL todavía no guarda decisiones. Un nombre escrito aquí no prueba quién decidió.')
  if (!log.length) return h('div', { class: 'past' }, empty('cat', 'Todavía no hay decisiones', 'Cuando alguien acepte, rechace o pida cambios, aquí quedará qué decidió, sobre qué huella y cuándo.'), until)
  const DID: Record<Entry['what'], string> = { accept: 'Aceptada', changes: 'Cambios pedidos', reject: 'Rechazada', written: 'Aporte creado', brought: 'Incorporado', withdrawn: 'Retirado' }
  return h('div', { class: 'past' }, h('ol', { class: 'log' }, ...log.map(e => {
    const u = e.untrusted, choice = STAMP[e.what as Choice]
    return h('li', {}, h('time', { datetime: e.at }, when(e.at)), h('div', {}, h('p', {}, state(DID[e.what] ?? e.what, choice?.[1] ?? 'plain'), ' ', h('strong', {}, choice ? `${nameOf(u)} ${e.version ?? 'sin versión'}` : u.file ?? ''), choice ? `, de ${u.file}` : e.records !== undefined ? `, ${plural(e.records, 'ficha', 'fichas')}` : ''),
      u.reason ? h('blockquote', {}, u.reason) : null, u.who ? h('p', {}, `Lo decidió ${u.who}.`) : null, h('p', { class: 'quiet' }, choice ? 'Huella de la ficha: ' : 'Huella del archivo: ', code((e.version_sha256 ?? e.file_sha256).slice(0, 16)))))
  })), log_total > log.length ? quiet(`Se muestran las últimas ${log.length} de ${log_total}.`) : null, until)
}

export function open(shell: Shell, route: Route): Page {
  if (route.tab === 'prepare' && route.id) now.chosen.set(route.id, '')
  const parts = h('div', {})
  const show = (first?: string) => parts.replaceChildren(tabs('Comunidad', [{ id: 'receive', text: 'Recibidos', open: () => receive(shell) }, { id: 'prepare', text: 'Preparar un aporte', open: () => prepare(shell, () => show('receive')) }, { id: 'history', text: 'Historial', open: history }], first))
  show(route.tab)
  return { title: 'Comunidad', node: page('community', route.from && h('div', { class: 'crumb' }, button(route.from.view === 'card' ? 'Volver a la ficha' : 'Volver', () => shell.go(route.from!), { class: 'link' })), head('Comunidad', 'Fichas que pasan de una persona a otra en un archivo. MCL no envía nada.'), parts) }
}
