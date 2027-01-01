// Collection: what came into the library, bringing more in, keeping a copy and looking at how it is. Owner: services.
import { ask, BridgeError } from '../bridge.js'
import { button, h, s, type Child } from '../dom.js'
import { lookOf } from '../look.js'
import type { Page, Route, Shell } from '../page.js'
import type { Foreign } from '../types.js'
import { action, confirm, done, empty, failed, head, notice, page, quiet, section, state, tabs, type Tone } from '../ui.js'
import { declared, kindOf, plural } from '../words.js'

interface Short { id: string; slot: number | null; declared_ref: string | null; untrusted: Foreign }
interface Batch { batch: string; at: string | null; records: number; books: Short[]; untrusted: Foreign }
interface Copy { copy: number; at: string; bytes: number; sha256: string; records: number }
interface Restored { number: number; copy: number; at: string; records: number; verified: boolean }
interface Summary { records: number; complete: boolean; batches: Batch[]; copies: Copy[]; restored: Restored[]; most: number; not_offered: { what: string; why: string }[] }
type Folder = 'clean' | 'mixed' | 'again'
interface Entry { id: string; kind: string; what: 'NEW' | 'NEW_VERSION' | 'HERE'; declared_ref: string | null; files: number; bytes: number; signals: string[]; untrusted: Foreign }
interface Left { reason: string; bytes?: number; untrusted: Foreign & { locator?: string } }
interface Preview { folder: Folder; plan: string; accepted: Entry[]; rejected: Left[]; skipped: Left[]; counts: { new: number; new_version: number; here: number; rejected: number; skipped: number }; untrusted: Foreign }
interface Loss { records: number; listed: boolean; books: Short[]; projects: { id: string; candidates: number; untrusted: Foreign }[] | null; copies: number[] }
interface Side { count: number; books: Short[] }
interface Compared { both: number; only_there: Side; only_here: Side; complete: boolean }
interface Check { copy: number; same_file: boolean; whole: boolean; problems: string[]; compared: Compared | null }
interface File { what: 'library' | 'project_store' | 'experience_store'; state: 'GOOD' | 'WRONG' | 'NOT_SEEN' | 'NOT_MADE'; problems: string[]; warnings: string[]; bytes: number | null; counts: Record<string, any> | null; lost: number | null }

// Codes of the importer and of the diagnosis of MCL. One that is not here is shown as it is.
const LEFT: Record<string, string> = {
  ARCHIVE_NOT_EXTRACTED: 'Es un archivo comprimido y MCL no los abre. Si quieres lo que contiene, descomprímelo tú primero.',
  BINARY_CONTENT: 'Contiene datos que no son texto.',
  DUPLICATE_KEY: 'Repite un mismo dato con dos valores, y no se sabe cuál vale.',
  FRONTMATTER_MALFORMED: 'Sus datos del principio no tienen la forma esperada.',
  FRONTMATTER_TOO_LARGE: 'Sus datos del principio son demasiado largos.',
  FRONTMATTER_UNTERMINATED: 'Sus datos del principio empiezan y no terminan.',
  INVALID_UNICODE: 'Su texto tiene caracteres rotos.',
  JSON_TOO_DEEP: 'Tiene demasiados datos, unos dentro de otros.',
  LINK_OR_REPARSE_POINT_NOT_FOLLOWED: 'Es un acceso a otro lugar y MCL no los sigue.',
  LIST_OF_OTHER_PLUGINS: 'Es una lista de plugins que están en otra parte. MCL no va a buscarlos.',
  MANIFEST_TOO_LARGE: 'Pasa de 256 KB, lo máximo que MCL lee.',
  NON_FINITE_NUMBER: 'Tiene un número que no es un número.',
  NOT_AN_OBJECT: 'No tiene la forma de un archivo de este tipo.',
  NOT_A_KNOWN_MANIFEST: 'Se llama como el archivo de un servidor MCP, pero es de otra cosa.',
  NOT_JSON: 'Está mal escrito y no se puede leer.',
  NO_HOOKS_DECLARED: 'No declara ningún hook.',
  NO_SERVERS_DECLARED: 'No declara ningún servidor.',
  NOT_UTF8: 'Su texto no está en UTF-8, así que se leería con letras cambiadas.',
  PACKAGE_TOO_DEEP: 'Tiene demasiadas carpetas, una dentro de otra.',
  PACKAGE_TOO_LARGE: 'Tiene demasiados archivos o pesa demasiado.',
  PLUGIN_WITHOUT_NAME: 'Es un plugin que no dice su nombre.',
  SAME_NAME_IN_OTHER_CAPITALS: 'En el mismo lugar hay otro archivo que solo se distingue por las mayúsculas, y MCL no puede saber cuál vale.',
  SKILL_MD_TOO_LARGE: 'Su texto pasa de 256 KB, lo máximo que MCL lee.',
  TOO_DEEP: 'Está demasiado adentro de la carpeta y no se miró.',
  UNREADABLE_DIRECTORY: 'No se pudo abrir la carpeta.',
  UNREADABLE_ENTRY: 'No se pudo leer.',
  UNREADABLE_FILE: 'No se pudo leer su texto.',
  UNREADABLE_MANIFEST: 'MCL no supo leer su archivo principal, así que se queda fuera. Lo demás de la carpeta sí puede entrar.',
  UNREADABLE_PACKAGE: 'No se pudieron leer todos sus archivos.',
}
const SIGNAL: Record<string, string> = {
  acts_on_events: 'dice que actúa sola cuando pasa algo', allowed_tools_declared: 'pide herramientas', archives_present_not_extracted: 'trae archivos comprimidos', binaries_present: 'trae programas compilados', credentials_mentioned: 'menciona claves o contraseñas',
  destructive_command: 'contiene una orden que borra archivos', program_declared: 'dice que ejecuta un programa', remote_address_declared: 'dice que se conecta a una dirección',
  secret_requested: 'pide una clave', secret_value_written: 'lleva escrita una clave', encoded_command: 'contiene una orden escondida en un código', hidden_unicode: 'tiene caracteres invisibles', hooks_mentioned: 'menciona automatismos del agente',
  link_in_package_not_followed: 'trae accesos a otros lugares', network_url: 'contiene direcciones de red', prompt_injection_phrase: 'le pide al agente que ignore sus instrucciones',
  scripts_present: 'trae programas', shell_pipe_to_interpreter: 'descarga algo y lo ejecuta',
}
const PROBLEM: Record<string, string> = {
  BROKEN_REFERENCES: 'Hay datos que apuntan a otros que no existen. Restaura un respaldo.',
  BUSY: 'Otro programa está escribiendo en el archivo. Revísalo cuando termine.',
  CHANGED_DURING_CHECK: 'El archivo cambió mientras se revisaba, así que el resultado no vale. Revísalo otra vez.',
  DELETED_DATA_MAY_REMAIN: 'Un borrado no terminó de limpiar el archivo. Vuelve a borrar la memoria desde el proyecto.',
  EMPTY_FILE: 'El archivo está vacío. Restaura un respaldo.',
  INTEGRITY_CHECK_FAILED: 'El archivo está dañado. Restaura un respaldo.',
  IS_A_LINK: 'En su lugar hay un acceso a otro archivo, y MCL no los sigue.',
  JOURNAL_PENDING: 'Una escritura se cortó a la mitad. No borres los archivos que están a su lado.',
  NOT_A_REGULAR_FILE: 'En su lugar hay algo que no es un archivo.',
  NOT_FOUND: 'El archivo no está en su lugar.',
  NOT_SQLITE: 'El archivo no es una biblioteca, o su principio está dañado. Restaura un respaldo.',
  PROFILE_MISMATCH: 'Su estructura no es la de una biblioteca de MCL.',
  SCHEMA_OUTDATED: 'Su estructura es de una versión anterior de MCL. Hay que actualizarla antes de escribir en ella.',
  SCHEMA_STATE_INVALID: 'No se puede saber de qué versión es. Restaura un respaldo.',
  SEARCH_INDEX_OUT_OF_SYNC: 'El buscador no tiene todas las capacidades: una búsqueda podría no encontrar algo que sí está.',
  STORE_INCONSISTENT: 'Sus datos de control no son válidos y MCL no lo abrirá.',
  STORE_MIGRATION_REQUIRED: 'Es de la primera versión de los proyectos. Hay que migrarlo antes de usarlo.',
  STORE_VERSION_UNSUPPORTED: 'Lo escribió otra versión de MCL.',
  TABLES_DIFFER: 'Su estructura no es la de la versión que declara.',
  TRIGGERS_DIFFER: 'Tiene reglas automáticas que MCL no crea. No escribas en él: lo guardado podría no ser lo que revisaste.',
  UNFINISHED_EXECUTIONS: 'Una instalación no terminó.',
  UNREADABLE: 'No se pudo leer.',
  WAL_PENDING: 'Tiene cambios sin terminar de guardar y no se pueden leer sin modificarlo.',
  WRONG_KIND: 'Es un archivo de otra cosa.',
}
const REFUSED: Record<string, string> = {
  FOLDER_CHANGED: 'La carpeta cambió desde la vista previa. No se importó nada.',
  NO_BATCH: 'Esa importación ya no está en la biblioteca.',
  NO_COPY: 'Ese respaldo ya no existe. Los respaldos se borran al cerrar la ventana o si MCL tiene que empezar de nuevo.',
  TOO_MANY: 'Ya hay nueve en esta sesión, que es el máximo.',
  COPY_CHANGED: 'El archivo del respaldo cambió desde que se creó. No se restauró nada.',
  COPY_REFUSED: 'MCL rechazó el respaldo. No se restauró nada.',
  SOMETHING_MOVED: 'Algo cambió en tus archivos mientras se restauraba. Revisa el estado antes de seguir.',
  REFUSED: 'La biblioteca rechazó el cambio y quedó como estaba.',
}
const FOLDERS: [Folder, string, string][] = [
  ['clean', 'Una colección nueva', 'Todo está en orden.'],
  ['mixed', 'Una carpeta de descargas', 'Hay paquetes dañados y uno pide cuidado.'],
  ['again', 'Una colección que ya tienes', 'Es la misma carpeta, sin cambios.'],
]
const FILE = { library: 'Biblioteca', project_store: 'Proyectos', experience_store: 'Memoria de los proyectos' }

const caps = (n: number) => plural(n, 'capacidad', 'capacidades')
const size = (n: number) => n < 1024 ? plural(n, 'byte', 'bytes') : n < 1048576 ? `${Math.round(n / 1024).toLocaleString('es-MX')} KB` : `${(n / 1048576).toLocaleString('es-MX', { maximumFractionDigits: 1 })} MB`
const moment = (at: string | null) => at ? new Date(at).toLocaleString('es-MX', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : 'Fecha no disponible'
const nameOf = (b: { untrusted: Foreign }) => b.untrusted.name || 'Sin nombre'
/** Three names and how many more: enough to recognise what it is about. */
const some = (books: Short[], count: number) => {
  const first = books.slice(0, 3).map(nameOf), more = count - first.length
  return first.join(', ') + (more > 0 ? ` y ${more} más` : '')
}

/** One spine for each capability, with the colour of its collection. Its height and width are only decoration, the same ones as in the other pages. */
function shelf(books: Short[]): SVGElement {
  let x = 0
  const spines = books.map(b => {
    const l = lookOf(b.id), w = 12 + Math.round(l.width * 9), t = 46 + Math.round(l.height * 26), at = x
    x += w + 2
    return s('g', { 'data-slot': String(b.slot ?? 'other') }, s('rect', { class: 'spine', x: String(at), y: String(74 - t), width: String(w), height: String(t), rx: '1.5' }),
      s('rect', { class: 'plate', x: String(at + 3), y: String(82 - t + l.band * 5), width: String(w - 6), height: '9' }))
  })
  return s('svg', { class: 'shelf', viewBox: `0 0 ${x} 79`, width: String(x), height: '79', 'aria-hidden': 'true' }, ...spines, s('rect', { class: 'plank', x: '0', y: '74', width: String(x), height: '5' }))
}

export async function open(shell: Shell, route: Route): Promise<Page> {
  const got = await ask<Summary>('collection.summary'), here: Route = { view: 'collection', tab: route.tab }
  const again = (tab: string) => shell.go({ view: 'collection', tab })
  const link = (b: Short) => button(nameOf(b), () => shell.go({ view: 'card', id: b.id, from: here }), { class: 'link' })
  const names = (books: Short[], count: number) => h('details', {}, h('summary', {}, some(books, count)), h('ul', { class: 'names' }, ...books.map(b => h('li', {}, link(b), h('span', { class: 'quiet' }, b.declared_ref ? ` ${declared(b.declared_ref)}` : ''))),
    count > books.length && h('li', { class: 'quiet' }, `Y ${count - books.length} más.`)))

  // what came in, the last one first
  async function remove(b: Batch) {
    const loss = await ask<Loss>('collection.batch', { batch: b.batch }), many = plural(loss.records, 'registro', 'registros')
    const used = loss.projects?.reduce((n, p) => n + p.candidates, 0)
    const yes = await confirm(loss.records ? `¿Quitar ${many} de la biblioteca?` : '¿Quitar esta importación?', [
      loss.records ? h('p', {}, some(loss.books, loss.records) + '.') : h('p', {}, 'No trajo ninguna capacidad: solo guarda qué paquetes se rechazaron.'),
      loss.records ? h('p', {}, 'Su nombre, su descripción y sus huellas se borran del archivo de la biblioteca.') : null,
      loss.projects === null ? h('p', {}, 'No se pudo saber si algún proyecto las usa.') : used ? h('p', {}, `${loss.projects.map(p => `«${nameOf(p)}»`).join(', ')} ${loss.projects.length === 1 ? 'conserva' : 'conservan'} ${plural(used, 'candidata', 'candidatas')} que ya no tendrán ficha.`) : null,
      loss.records ? h('p', {}, loss.copies.length ? `Siguen en ${loss.copies.length === 1 ? `el respaldo ${loss.copies[0]}` : `los respaldos ${loss.copies.join(', ')}`}.` : 'No están en ningún respaldo. Para tenerlas otra vez habría que importarlas de nuevo.') : null,
    ], loss.records ? `Quitar ${many}` : 'Quitar la importación', true)
    if (!yes) return
    const out = await ask<{ removed: number; text_cleared: boolean }>('collection.remove', { batch: b.batch, confirmed: true })
    await again('entries')
    done(shell, (out.removed ? `${out.removed === 1 ? 'Se quitó' : 'Se quitaron'} ${plural(out.removed, 'registro', 'registros')}.` : 'Se quitó la importación.') + (out.text_cleared ? '' : ' Su texto todavía puede estar en el archivo, porque otro programa lo tiene abierto.'))
  }
  const entries = () => h('ol', { class: 'entries' }, ...got.batches.map(b => {
    const from = b.untrusted.collection
    return h('li', {}, h('div', { class: 'what' }, h('h2', {}, from ?? 'Varias colecciones'), h('p', {}, b.records ? plural(b.records, 'registro', 'registros') : 'No trajo ninguna capacidad'), h('p', { class: 'quiet' }, moment(b.at))),
      h('div', { class: 'came' }, b.books.length > 0 && shelf(b.books), b.records > 0 && names(b.books, b.records)), action('Quitar', () => remove(b), { 'aria-label': `Quitar lo que entró de ${from ?? 'varias colecciones'}` }, REFUSED))
  }))

  // bringing in: a preview, and only then the import
  function bring(): HTMLElement {
    const seen = h('div', { class: 'preview' })
    const buttons = FOLDERS.map(([id, name, what]) => {
      const b = h('button', { type: 'button', 'aria-pressed': 'false' }, h('strong', {}, name), h('span', { class: 'quiet' }, what))
      b.addEventListener('click', () => look(id))
      return b
    })
    let turn = 0
    async function look(folder: Folder) {
      const mine = ++turn
      buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(FOLDERS[i][0] === folder)))
      seen.setAttribute('aria-busy', 'true')
      let node: HTMLElement
      try { node = preview(await ask<Preview>('collection.preview', { folder })) } catch (e) { node = failed(e, () => look(folder), REFUSED) }
      if (mine === turn) { seen.replaceChildren(node); seen.removeAttribute('aria-busy') }
    }
    function preview(p: Preview): HTMLElement {
      const c = p.counts, coming = p.accepted.filter(a => a.what !== 'HERE'), already = p.accepted.filter(a => a.what === 'HERE'), name = p.untrusted.collection ?? 'la carpeta', careful = coming.filter(a => a.signals.length)
      const item = (a: Entry) => h('li', {}, h('div', {}, h('strong', {}, nameOf(a)), ' ', h('span', { class: 'quiet' }, [kindOf(a), a.what === 'NEW_VERSION' ? 'otra versión' : '', declared(a.declared_ref) ?? 'sin versión', a.untrusted.license && a.untrusted.license !== 'UNKNOWN' ? a.untrusted.license : 'sin licencia declarada'].filter(Boolean).join(', '))),
        h('p', {}, a.untrusted.summary || 'Sin descripción.'), a.signals.length > 0 && h('p', { class: 'care' }, state('Léela con cuidado', 'warn'), ` ${a.kind === 'skill' ? 'Su texto' : 'Su archivo'} ${a.signals.map(x => SIGNAL[x.replace('static:', '')] ?? x).join(', ')}.`))
      const left = (list: Left[]) => h('ul', { class: 'left' }, ...list.map(r => h('li', {}, h('code', {}, r.untrusted.locator ?? ''), h('span', {}, LEFT[r.reason] ?? r.reason))))
      async function bringThem() {
        const yes = await confirm(`¿Importar ${caps(coming.length)} de ${name}?`, [h('p', {}, 'La biblioteca guardará su nombre, su descripción y sus huellas. No se instala ni se ejecuta nada.'),
          careful.length > 0 && h('p', {}, `${careful.map(nameOf).join(', ')} ${careful.length === 1 ? 'pide' : 'piden'} una lectura con cuidado antes de usarse.`), h('p', {}, 'Nadie las ha revisado. Puedes quitarlas después, todas juntas.')], `Importar ${caps(coming.length)}`)
        if (!yes) return
        try {
          const out = await ask<{ inserted: number; rejected: number }>('collection.apply', { folder: p.folder, plan: p.plan, confirmed: true })
          await again('entries')
          done(shell, `${out.inserted === 1 ? 'Se importó' : 'Se importaron'} ${plural(out.inserted, 'registro', 'registros')}.`)
        } catch (e) {
          if (!(e instanceof BridgeError) || e.code !== 'FOLDER_CHANGED') throw e
          seen.replaceChildren(notice(REFUSED.FOLDER_CHANGED, 'Lo que ibas a importar ya no es lo que viste. Mira otra vez qué entra y decide.', '', ['Ver la vista previa otra vez', () => look(p.folder)]))
          seen.querySelector('button')?.focus()
        }
      }
      return h('section', {}, h('h2', {}, `Vista previa de ${name}`),
        h('p', { class: 'lead' }, [coming.length ? `Entran ${caps(coming.length)}.` : `No entra nada: la biblioteca ya tiene ${c.here === 1 ? 'esa capacidad' : `esas ${caps(c.here)}`}, con el mismo contenido.`, coming.length && c.here ? `Ya tienes ${c.here}.` : '',
          c.rejected ? `Se ${c.rejected === 1 ? 'rechaza 1 paquete' : `rechazan ${c.rejected} paquetes`}.` : '', c.skipped ? `Se ${c.skipped === 1 ? 'omite 1 archivo' : `omiten ${c.skipped} archivos`}.` : ''].filter(Boolean).join(' ')),
        coming.length > 0 && h('ul', { class: 'coming' }, ...coming.map(item)),
        coming.length > 0 && h('div', { class: 'go' }, action(`Importar ${caps(coming.length)}`, bringThem, { class: 'main' }, REFUSED), h('p', { class: 'quiet' }, 'Todavía no se ha escrito nada.')),
        c.rejected > 0 && h('section', {}, h('h3', {}, 'Se rechazan'), left(p.rejected)), c.skipped > 0 && h('section', {}, h('h3', {}, 'Se omiten'), left(p.skipped)),
        already.length > 0 && h('details', {}, h('summary', {}, `Ver ${c.here === 1 ? 'la que ya tienes' : `las ${c.here} que ya tienes`}`), h('ul', { class: 'names' }, ...already.map(a => h('li', {}, button(nameOf(a), () => shell.go({ view: 'card', id: a.id, from: { view: 'collection', tab: 'bring' } }), { class: 'link' }))))),
        h('details', {}, h('summary', {}, 'Huella de esta vista previa'), h('p', { class: 'quiet' }, 'Resume todo lo que se escribiría. Si la carpeta cambia, la huella cambia y la importación se detiene.'), h('code', {}, p.plan)))
    }
    seen.append(empty('books', 'Elige una carpeta para ver qué entraría', 'Primero sale una vista previa. Nada se importa hasta que lo confirmes.'))
    return h('div', { class: 'bring' }, h('div', {}, h('div', { class: 'folders', role: 'group', 'aria-label': 'Carpetas de ejemplo' }, ...buttons), quiet('Son carpetas inventadas. Esta versión no abre carpetas de tu equipo.')), seen)
  }

  // copies
  function difference(c: Compared, there: string): Child[] {
    if (!c.complete) return [h('p', {}, 'La biblioteca es muy grande y solo se comparó una parte.')]
    if (!c.only_there.count && !c.only_here.count) return [h('p', {}, `Tiene los mismos ${plural(c.both, 'registro', 'registros')} que la biblioteca que usas.`)]
    return [h('p', {}, `Comparte ${plural(c.both, 'registro', 'registros')} con la biblioteca que usas.`),
      c.only_there.count > 0 && h('p', {}, `${there} ${plural(c.only_there.count, 'registro que ya no está', 'registros que ya no están')} en la que usas: ${some(c.only_there.books, c.only_there.count)}.`),
      c.only_here.count > 0 && h('p', {}, `No tiene ${plural(c.only_here.count, 'registro que llegó', 'registros que llegaron')} después: ${some(c.only_here.books, c.only_here.count)}.`)]
  }
  function broken(c: Check): HTMLElement | null {
    if (!c.same_file) return h('div', { role: 'alert' }, state('No es el mismo archivo', 'bad'), h('p', {}, 'Cambió desde que se creó. No lo uses: crea otro respaldo.'))
    if (!c.whole) return h('div', { role: 'alert' }, state('Tiene un problema', 'bad'), ...c.problems.map(p => h('p', {}, PROBLEM[p] ?? p)))
    return null
  }
  function copies(): HTMLElement {
    const made = h('div', { class: 'made' })
    const row = (c: Copy) => {
      const said = h('div', { class: 'said', 'aria-live': 'polite' })
      async function check(): Promise<Check> {
        const r = await ask<Check>('collection.check', { copy: c.copy })
        said.replaceChildren(broken(r) ?? h('div', {}, state('Está entero y es el mismo archivo', 'good'), ...difference(r.compared!, 'Conserva').filter((x): x is Node => x instanceof Node)))
        return r
      }
      async function restore() {
        const r = await check()
        if (broken(r)) return
        const yes = await confirm(`¿Restaurar el respaldo ${c.copy} en una biblioteca nueva?`, [h('p', {}, `Tendrá ${plural(c.records, 'registro', 'registros')}. La biblioteca que usas no cambia.`),
          ...difference(r.compared!, 'Vuelven a aparecer en ella').slice(1), h('p', {}, 'No trae proyectos, permisos ni memoria: un respaldo de la biblioteca no los contiene.')], 'Restaurar en una biblioteca nueva')
        if (!yes) return
        const out = await ask<Restored & { compared: Compared }>('collection.restore', { copy: c.copy, sha: c.sha256, confirmed: true })
        made.append(restored(out, difference(out.compared, 'Tiene')))
        done(shell, `Se restauró el respaldo ${c.copy} en una biblioteca nueva.`)
      }
      return h('li', {}, h('h3', {}, `Respaldo ${c.copy}`), h('p', {}, `${plural(c.records, 'registro', 'registros')}, ${size(c.bytes)}, ${moment(c.at)}`), h('p', { class: 'sha' }, h('span', { class: 'quiet' }, 'Huella '), h('code', {}, c.sha256)),
        h('div', { class: 'do' }, action('Comprobar', async () => { await check() }, {}, REFUSED), action('Restaurar en una biblioteca nueva', restore, {}, REFUSED)), said)
    }
    const restored = (r: Restored, more: Child[] = []) => h('section', { class: 'restored' }, h('h3', {}, `Biblioteca restaurada ${r.number}`), h('p', {}, `Sale del respaldo ${r.copy}, ${moment(r.at)}`),
      r.verified ? state('Coincide con su respaldo, dato por dato', 'good') : state('No se pudo confirmar que coincida', 'bad'), ...more, quiet('Se queda aparte. Esta versión no cambia de una biblioteca a otra.'))
    made.append(...got.restored.map(r => restored(r)))
    const start = h('div', { class: 'start' }, h('p', { class: 'lead' }, 'Un respaldo es una copia comprobada de la biblioteca tal como está ahora.'),
      action('Crear un respaldo', async () => { const c = await ask<Copy>('collection.backup'); await again('copies'); done(shell, `Se creó el respaldo ${c.copy}.`) }, { class: 'main' }, REFUSED),
      quiet('Es de esta sesión: se borra al cerrar la ventana, igual que la biblioteca inventada.'))
    return h('div', { class: 'copies' }, h('div', {}, start, got.copies.length > 0 && h('ol', {}, ...got.copies.map(row).reverse()), made),
      got.not_offered.some(x => x.what === 'PRIVATE_STORES') && section('Proyectos y memoria', state('No disponible', 'warn'),
        h('p', {}, 'Esta ventana no restaura proyectos ni memoria: una copia vieja devolvería, sin avisar, permisos que retiraste y memoria que borraste, y MCL todavía no sabe detectarlo.')))
  }

  // how it is
  async function health(): Promise<HTMLElement> {
    const d = await ask<{ at: string; files: File[] }>('collection.diagnose')
    const good = d.files.filter(f => f.state === 'GOOD').length, bad = d.files.some(f => f.state === 'WRONG'), unseen = d.files.some(f => f.state === 'NOT_SEEN')
    const SAID: Record<File['state'], [string, Tone]> = { GOOD: ['Está bien', 'good'], WRONG: ['Tiene un problema', 'bad'], NOT_SEEN: ['No se pudo mirar', 'warn'], NOT_MADE: ['Todavía no existe', 'plain'] }
    const looked = (f: File): string => {
      const c = f.counts
      if (f.state === 'NOT_MADE') return f.what === 'project_store' ? 'Se crea con tu primer proyecto.' : 'Se crea cuando enciendes la memoria de un proyecto.'
      if (!c) return ''
      if (f.what === 'library') return `Está entera, tiene la estructura que esta versión espera y ${c.search_index_rows === 1 ? 'su registro está' : `sus ${c.search_index_rows} registros están`} en el buscador.` + (c.local_import_errors ? ` Al importar se rechazaron ${plural(c.local_import_errors, 'paquete', 'paquetes')}.` : '')
      if (f.what === 'project_store') return `Está entero: ${plural(c.projects, 'proyecto', 'proyectos')} y ${plural(c.candidates, 'candidata', 'candidatas')}.`
      return `Está entera: ${plural(c.events, 'anotación', 'anotaciones')}. La memoria está encendida en ${plural(c.recording_on, 'proyecto', 'proyectos')}.`
    }
    return h('div', { class: 'health' }, h('p', { class: 'lead' }, bad ? 'Hay algo que atender.' : unseen ? 'Una parte no se pudo mirar, así que no se sabe si está bien.' : good === 1 ? 'La biblioteca está bien.' : 'Todo lo que se miró está bien.'),
      h('ul', {}, ...d.files.map(f => h('li', {}, h('h3', {}, FILE[f.what]), state(...SAID[f.state]), h('div', {}, looked(f) && h('p', {}, looked(f)), ...[...f.problems, ...f.warnings].map(p => h('p', {}, PROBLEM[p] ?? p)),
        !!f.lost && h('p', {}, `${plural(f.lost, 'capacidad que menciona ya no está', 'capacidades que menciona ya no están')} en la biblioteca.`), f.bytes !== null && quiet(size(f.bytes)))))),
      h('div', { class: 'go' }, button('Revisar otra vez', () => again('health')), quiet(`Revisar no cambia nada. Última revisión: ${moment(d.at)}`)),
      section('Lo que esta revisión no dice', h('p', {}, 'No dice quién escribió los archivos, ni si una capacidad es segura o funciona. Los respaldos se comprueban aparte, en «Guardar y recuperar».')))
  }

  const text = `${plural(got.records, 'registro', 'registros')} en ${plural(got.batches.length, 'importación', 'importaciones')}`
  return { title: 'Colección', node: page('collection', head('Colección', text, button('Explorar la biblioteca', () => shell.go({ view: 'explore' }))),
    tabs('Colección', [{ id: 'entries', text: 'Lo que has traído', open: entries }, { id: 'bring', text: 'Traer capacidades', open: bring }, { id: 'copies', text: 'Guardar y recuperar', open: copies }, { id: 'health', text: 'Revisar el estado', open: health }],
      route.tab, id => { here.tab = id })) }
}
