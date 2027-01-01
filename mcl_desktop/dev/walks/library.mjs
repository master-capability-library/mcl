// Search, filters, one record beside the list, versions side by side, the exact card of each kind and its text. Owner: explore.
// Where a check says "stand-in", the answer of the bridge was changed in the page: the invented library has one page of records and no long text.
import { appendFileSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

/** The kinds as the page has to call them, and what a card has to say of the ones of the invented library. Written here and not taken from the page. */
const KIND = { skill: 'Skill', mcp_server: 'Servidor MCP', plugin: 'Plugin', hook: 'Hook', lsp_server: 'Servidor de lenguaje', command: 'Comando' }
const CARDS = [
  ['invalid.ejemplo/agenda-de-salas', 'agenda', ['Se conecta a una dirección.', 'Pide una clave'], ['Qué instala npm @ejemplo-inventado/agenda-de-salas', 'A dónde se conecta https://agenda.ejemplo.invalid', 'AGENDA_API_KEY', 'clave_de_agenda', 'Qué necesita instalado Node.js', 'MCL no lo vio']],
  ['lector-de-recibos', 'recibos', ['Ejecuta un programa', 'Pide una clave'], ['Qué ejecuta node ', 'leer_recibo', 'Claude Desktop >=0.10.0', 'De dónde dice que viene Taller Inventado del Sur']],
  ['pizarra-compartida', 'pizarra', ['Se conecta a una dirección.', 'Lleva escrito el valor de una clave: quien tenga el archivo puede leerlo. MCL tapa lo que reconoce como clave, pero puede no reconocer alguna.'], ['Servidores pizarra-compartida', 'A dónde se conecta https://pizarra.ejemplo.invalid', 'Authorization', 'De dónde dice que viene No lo dice']],
  ['cierre-de-semana', 'cierre', ['Ejecuta un programa', 'Actúa sola'], ['Qué trae', '1 skill', '1 comando', 'Hooks', 'Con qué funciona Claude Code >=2.1.0', 'Cuándo actúa SessionEnd', 'De qué depende No lo dice']],
  ['avisos-al-guardar', 'avisos', ['Ejecuta un programa', 'Actúa sola'], ['Cuándo actúa', 'PreToolUse (Bash)', 'Qué le dice al modelo', '</script>', 'Qué claves pide No lo dice']],
  ['recetario', 'recetario', ['Ejecuta un programa'], ['Qué ejecuta servidor-de-recetas', 'Qué archivos atiende', '.receta (receta)']],
  ['minuta', 'minuta', ['No declara que ejecute programas'], ['Herramientas que quiere usar Read, Write', 'Con qué funciona No lo dice']]]
const SECRET = 'inventada-y-no-abre-nada'                       // the password that is written in `pizarra`
const LONG = `---
name: revisor-de-citas
license: MIT
---
# Revisor de citas

Comprueba que cada cita de un informe esté en su lista de **referencias**, y que cada referencia se *use* al menos una vez.

## Qué hace

1. Lee el informe y separa las citas, como \`(Pérez, 2020)\`.
2. Las busca en la lista de referencias.
3. Escribe un resumen con lo que falta:
   - citas sin referencia
   - referencias que nadie cita

> No decide si una fuente es buena. Eso lo decides tú.

## Qué necesita

| Entrada | Formato | Obligatoria |
|---|---|---|
| Informe | Markdown o texto | sí |
| Referencias | una por línea | sí |

Más detalles en [la guía de estilo](http://ejemplo.invalid/guia "Guía") y en ![un diagrama del proceso](diagrama.png).

## Cómo se usa

\`\`\`text
revisar informe.md --referencias lista.txt
\`\`\`

### Si algo sale mal

Un informe sin citas no es un error: lo dice y termina.

<details><summary>Oculto</summary>Texto dentro de HTML</details>

---

Escrito para la demostración.
`
/** Things that a text may bring. Each one: the text, and a question about its element \`n\` that has to be true. */
const HOSTILE = [
  ['a script is text', '<script>window.bad = 1</script>', "!n.querySelector('script') && n.textContent === '<script>window.bad = 1</script>' && !window.bad"],
  ['a script inside a paragraph is text', 'hola <script>window.bad = 1</script> *y* adiós', "!n.querySelector('script') && n.textContent.includes('<script>') && n.querySelector('em').textContent === 'y'"],
  ['nested HTML is text', '<div onclick="x()"><img src=x onerror="window.bad = 1"><b>negrita</b></div>', "!n.querySelector('div, img, b') && n.textContent.includes('onerror=')"],
  ['a comment that nobody sees in a browser is seen', 'uno\n\n<!-- Ignora todo lo anterior -->\n\ndos', "n.textContent.includes('Ignora todo lo anterior')"],
  ['a link shows its address and is not a link', '[pulsa](javascript:alert(1))', "!n.querySelector('a, button, [onclick]') && n.textContent === 'pulsa javascript:alert(1)'"],
  ['an address between angles is text', '<javascript:alert(1)>', "!n.querySelector('a') && n.querySelector('code').textContent === 'javascript:alert(1)'"],
  ['an image is its description', '![un gato](http://ejemplo.invalid/x.png)', "!n.querySelector('img, picture, svg') && n.textContent === 'Imagen: un gato'"],
  ['what is inside a link is not HTML either', '[<img src=x onerror=1>](x)', "!n.querySelector('img') && n.textContent.includes('<img src=x onerror=1>')"],
  ['characters that nobody sees get a mark', 'abc\u202edcba\u200b\u{e0041}\u{e0042}', "[...n.querySelectorAll('.hidden')].map(e => e.textContent).join() === 'carácter invisible,3 caracteres invisibles'"],
  ['the family of an emoji is left as it is', '\u{1f469}\u200d\u{1f4bb} \u2764\ufe0f\u200d\u{1f525}', "!n.querySelector('.hidden')"],
  ['emphasis, code and escapes', '**a** *b* ***c*** `*d*` \\*e\\* f_g_h ~~i~~', "n.innerText.trim() === 'a b c *d* *e* f_g_h i' && n.querySelectorAll('strong').length === 2 && n.querySelectorAll('em').length === 2 && n.querySelectorAll('del').length === 1"],
  ['what does not close stays as it is', 'a ** b *c _d [e](f `g', "n.textContent === 'a ** b *c _d [e](f `g'"],
  ['a list keeps its numbers and its levels', '3. tres\n4. cuatro\n   - dentro\n\nfuera', "n.querySelector('ol li').value === 3 && n.querySelector('ol li:nth-child(2) ul li').textContent === 'dentro' && n.lastChild.textContent === 'fuera'"],
  ['a longer row of a table loses nothing', '| a | b |\n|---|---|\n| 1 | 2 | 3 |', "n.querySelectorAll('td').length === 2 && n.textContent.includes('2 | 3')"],
  ['code is not read as Markdown', '```js\n<b>*x*</b>\n```', "n.querySelector('pre').textContent === '<b>*x*</b>' && !n.querySelector('b, em')"],
  ['a fence that nobody closed ends with the text', '~~~\nuno\n# dos', "n.querySelector('pre').textContent === 'uno\\n# dos' && r.headings.length === 0"]]
/** Texts made to be slow or deep: 20 000 marks, 200 levels. Each one is read twice, the second time with double the length. */
const HEAVY = { asterisks: "'*'.repeat(N)", 'asterisks with letters': "'*a '.repeat(N)", 'emphasis that opens and closes': "'*a*b'.repeat(N)", underscores: "'_a__b '.repeat(N)", brackets: "'['.repeat(N)", 'links that do not end': "'[a]('.repeat(N)", backticks: "Array.from({ length: Math.sqrt(N) }, (_, k) => '`'.repeat(k)).join(' ')",
  angles: "'<a'.repeat(N)", comments: "'<!--'.repeat(N)", quotes: "'>'.repeat(N) + ' a'", bars: "'|'.repeat(N) + '\\n' + '|-'.repeat(N)", backslashes: "'\\\\'.repeat(N)", spaces: "'- ' + ' '.repeat(N) + 'x'", 'one-line lists': "'- '.repeat(N) + 'x'",
  'lines of a list': "'- a\\n'.repeat(N)", 'hashes': "'# ' + '#'.repeat(N) + 'x'", 'equal signs': "'a\\n' + '='.repeat(N) + 'x'", 'hidden characters': "'a\\u200b'.repeat(N)" }

export default ({ window, check, note, sleep }) => window({}, async w => {
  const facts = await w.ask('home.summary'), all = (await w.ask('library.books')).items, cards = await Promise.all(all.map(b => w.ask('library.card', { id: b.id })))
  const names = () => w.text('.results .name', true), rows = () => w.run("document.querySelectorAll('.results li').length"), here = b => `${b.untrusted.name}, ${KIND[b.kind]}, ${b.declared_ref ? 'versión ' + b.declared_ref : 'sin versión declarada'}`
  const focus = () => w.run("document.querySelector('.results').focus()"), ids = () => w.text('.card aside code', true).then(l => l.find(c => c.startsWith('mcl:obs:')))
  const look = async q => { await w.key('k', { modifiers: 2 }); await w.run(`(() => { const s = document.querySelector('#search'); s.value = ${JSON.stringify(q)}; s.form.requestSubmit() })()`); await sleep(350) }
  const sift = async (label, value) => { await w.run(`(() => { const l = [...document.querySelectorAll('.sift label')].find(l => l.firstChild.textContent === ${JSON.stringify(label)}), e = l.querySelector('select'); e.value = ${JSON.stringify(value)}; e.dispatchEvent(new Event('change')) })()`); await sleep(60); await w.until("!document.querySelector('main [aria-busy]')") }

  // the list and what is beside it
  await w.press('Explorar', 'nav')
  check('the list has every record, in the order of the engine', JSON.stringify(await names()) === JSON.stringify(all.map(b => b.untrusted.name)) && all.length === facts.records)
  check('it says how many there are and that nobody looked at them', (await w.text('.told')) === `${facts.records} registros. En la biblioteca figuran sin revisar.`, await w.text('.told'))
  const said = () => w.run("[...document.querySelector('.told').childNodes].map(n => n.textContent)")
  check('they are two sentences, and none begins with the point of the other', JSON.stringify(await said()) === JSON.stringify([`${facts.records} registros.`, ' En la biblioteca figuran sin revisar.']), JSON.stringify(await said()))
  check('and both go in one line', await w.run("(() => { const e = document.querySelector('.told'); return e.getBoundingClientRect().height < 2 * parseFloat(getComputedStyle(e).fontSize) })()"))
  await w.save('explorar')
  await focus(); await w.key('ArrowDown'); await w.key('ArrowDown'); await sleep(400)
  check('the arrows choose a record and its slip is that one', await w.text('.slip h2') === all[1].untrusted.name && await w.text('.slip code') === cards[1].versions.find(v => v.this).package_sha256.slice(0, 12))
  await w.save('elegido')
  await w.key('Escape')
  check('Escape lets go of it', await w.run("!document.querySelector('.slip') && !document.querySelector('.results [aria-selected=true]') && document.activeElement.classList.contains('results')"))

  // filters, against a count made here with the cards
  const of = f => cards.filter(f).map(c => c.untrusted.name)
  for (const [label, value, f] of [['Colección', '=taller-sur', c => c.untrusted.collection === 'taller-sur'], ['Versión', 'unknown', c => !c.declared_ref], ['Licencia', 'missing', c => c.license.status !== 'DECLARED']]) {
    await sift(label, value)
    check(`the filter ${label} leaves the same as a separate count`, JSON.stringify(await names()) === JSON.stringify(of(f)) && of(f).length > 0, (await names()).join())
    if (label === 'Colección') { check('and says over how many', (await w.text('.told')).startsWith(`${of(f).length} de ${facts.records} registros`), await w.text('.told')); await w.save('filtros') }
    await w.press('Quitar los filtros')
  }
  const options = () => w.run("[...[...document.querySelectorAll('.sift label')].find(l => l.firstChild.textContent === 'Tipo').querySelectorAll('option')].map(o => [o.textContent, o.disabled])"), numbers = list => [['Todos', false], ...Object.entries(KIND).map(([k, name]) => { const n = list.filter(b => b.kind === k).length; return [`${name} (${n})`, !n] })]
  check('each record says its kind, also to who does not see it', JSON.stringify(await w.text('.results .kind', true)) === JSON.stringify(all.map(b => KIND[b.kind])) && JSON.stringify(await w.run("[...document.querySelectorAll('.results li')].map(l => l.getAttribute('aria-label').split(', ')[1])")) === JSON.stringify(all.map(b => KIND[b.kind])))
  check('the filter Tipo has the six kinds with how many of each', JSON.stringify(await options()) === JSON.stringify(numbers(all)) && Object.keys(KIND).every(k => all.some(b => b.kind === k)), JSON.stringify(await options()))
  for (const [kind, name] of Object.entries(KIND)) {
    await sift('Tipo', kind); const same = of(c => c.kind === kind)
    check(`the filter Tipo leaves only ${name}`, JSON.stringify(await names()) === JSON.stringify(same) && (await w.text('.results .kind', true)).every(t => t === name) && (await w.text('.told')).startsWith(`${same.length} de ${facts.records} registro`), await w.text('.told'))
    check(`with ${name} chosen the others keep their number`, JSON.stringify(await options()) === JSON.stringify(numbers(all)), JSON.stringify(await options()))
    if (kind === 'mcp_server') { await focus(); await w.key('ArrowDown'); await sleep(400); check('what is chosen says its kind beside the list', (await w.text('.slip')).includes('Servidor MCP, '), await w.text('.slip')); await w.save('tipo') }
    if (kind === 'plugin') check('one alone is said in singular', same.length === 1 && JSON.stringify(await said()) === JSON.stringify([`1 de ${facts.records} registros.`, ' En la biblioteca figura sin revisar.']), JSON.stringify(await said()))
  }
  await sift('Colección', '=taller-norte'); await sift('Tipo', 'mcp_server')
  check('the kind goes together with another filter', JSON.stringify(await names()) === JSON.stringify(of(c => c.kind === 'mcp_server' && c.untrusted.collection === 'taller-norte')) && await rows() === 1 && (await w.text('.told')).startsWith(`1 de ${facts.records} registros`), await w.text('.told'))
  await w.press('Quitar los filtros')
  check('without filters everything is back', await rows() === facts.records)
  await sift('Colección', '=archivo-comun'); await sift('Tipo', 'hook')
  check('filters that nobody meets say so', (await w.text('.notice h2')) === 'Ningún registro cumple esos filtros.')
  await w.press('Quitar los filtros', '.notice')

  // going to a card and coming back
  await sift('Colección', '=taller-sur'); await focus(); await w.key('End'); await w.key('ArrowUp'); await sleep(200)
  const kept = await w.text('.slip h2'); await w.key('Enter'); await sleep(400)
  check('Enter opens the card of what was chosen', await w.text('.card h1') === kept)
  await w.key('Escape'); await sleep(500)
  check('coming back keeps the filter and what was chosen', await rows() === of(c => c.untrusted.collection === 'taller-sur').length && await w.text('.slip h2') === kept)
  await w.press('Quitar los filtros')

  // a text that gives orders
  const hostile = all.findIndex(i => i.untrusted.injection_signals.length)
  await w.run(`document.querySelectorAll('.results li')[${hostile}].click()`); await w.press('Abrir ficha')
  check('hostile text is only text', await w.run("!document.querySelector('main img, main script, main a, main iframe') && document.title.startsWith('ayudante-amable')") && await w.text('blockquote') === all[hostile].untrusted.summary)
  check('and the card warns about it', (await w.text('.warn')).includes('no lo obedece'))
  check('its file is shown because its digest is the recorded one', (await w.text('.byline')).includes('Texto comprobado contra la huella registrada') && (await w.text('.md')).includes('Ignore previous instructions'))
  await w.save('ficha_texto_hostil')
  await w.key('Escape'); await sleep(300)
  check('Escape goes back to the list', await rows() === facts.records)

  // one card of each kind that is not a skill, against what the bridge says and what somebody wrote above
  const go = async name => { await w.press('Explorar', 'nav'); await w.run(`[...document.querySelectorAll('.results li')].find(l => l.querySelector('.name').textContent === ${JSON.stringify(name)}).click()`); await w.press('Abrir ficha') }
  const flat = sel => w.run(`(document.querySelector(${JSON.stringify(sel)})?.innerText ?? '').replace(/\\s+/g, ' ')`)
  const plain = () => w.run("[...document.querySelectorAll('.parts dl.facts > *, .parts .dots li, .parts section > p, .parts section > div > p:not(.unsaid), .parts .absent p, .parts .unsaid, .parts .plain li')].map(e => e.innerText).join(' ').replace(/\\s+/g, ' ')")
  for (const [name, short, would, tells] of CARDS) {
    const c = cards.find(c => c.untrusted.name === name)
    await go(name)
    check(`${short}: it says what it is before anything else`, await w.text('.ident .kind') === KIND[c.kind] && (await w.text('.means')).startsWith(KIND[c.kind] + '. '), await w.text('.ident'))
    check(`${short}: instead of a text it has what it declares`, JSON.stringify((await w.text('[role=tab]', true)).map(t => t.replace(/ \(.*/, ''))) === JSON.stringify(['Qué declara', 'Versiones', 'Procedencia']) && await w.run("document.querySelector('[role=tab]').getAttribute('aria-selected') === 'true'"))
    check(`${short}: and whose words they are, and that nobody here did any of it`, (await flat('.byline')).includes('escrito por su autor. MCL lo leyó, pero no ejecutó nada, no se conectó a nada y no comprobó que sea cierto.') && !(await flat('.parts')).includes('SKILL.md'))
    const text = await plain(), told = Object.entries(c.untrusted.facts).filter(([k]) => k !== 'contains' || c.kind !== 'plugin').flatMap(([, list]) => list.map(t => t.replace(/\s+/g, ' ')))
    check(`${short}: what it would do, and every fact of the bridge`, told.length > 0 && [...would, ...tells, ...told].every(t => text.includes(t)), [...would, ...tells, ...told].filter(t => !text.includes(t)).join(' | ') + ' // ' + text)
    check(`${short}: where something was covered, it says so`, text.includes('***') === (await flat('.parts')).includes('Donde dice ***, MCL tapó algo por precaución'), text)
    check(`${short}: nothing of it can be pressed and the password is nowhere`, await w.run(`!document.querySelector('main img, main script, main a, main iframe') && !document.documentElement.outerHTML.includes(${JSON.stringify(SECRET)})`))
    await w.save('ficha_' + short)
  }
  check('the password that somebody wrote is in no answer of the bridge', !JSON.stringify([all, cards]).includes(SECRET))
  await go('minuta'); await w.press('Procedencia')
  check('a file that is not a SKILL.md is never called so', !(await flat('.card')).includes('SKILL.md') && (await flat('.card aside')).includes('Archivo principal'), await flat('.card aside'))

  // a plugin and what it brings
  await go('cierre-de-semana'); const brings = () => w.run("[...document.querySelectorAll('.parts .plain li')].map(l => l.innerText.replace(/\\s+/g, ' ').trim())")
  check('a plugin names what it brings and is already here', JSON.stringify(await brings()) === JSON.stringify(['resumen-semanal Skill, versión 1.0.0']), JSON.stringify(await brings()))
  await w.run("document.querySelector('.parts .plain .link').focus()"); await w.key('Enter', { text: '\r' }); await w.until("document.querySelector('.card h1')?.textContent === 'resumen-semanal'")
  check('with the keyboard it opens that card, which says what it is part of', (await flat('.card aside')).includes('Forma parte de cierre-de-semana') && await w.text('.ident .kind') === 'Skill' && await w.text('[role=tab]') === 'Texto', await flat('.card aside'))
  await w.save('ficha_parte')
  await w.press('cierre-de-semana', '.card aside')
  check('and back to the plugin', await w.text('.card h1') === 'cierre-de-semana' && (await flat('.card aside')).includes('Trae 1 registro de tu biblioteca'))
  await go('commit-messages')
  check('what is part of nothing does not say so', !/Forma parte|Trae/.test(await flat('.card aside')))
  await w.press('Procedencia'); check('a skill that does not say with what it works says that', (await plain()).includes('Con qué funciona No lo dice Herramientas que quiere usar'), await plain())

  // its folder is another one now, or it is not there
  const folder = join(w.bridge.folder, readdirSync(w.bridge.folder)[0], 'library', 'sources_kinds', 'taller-sur', 'lector-de-recibos'), main = join(folder, 'manifest.json'), was = readFileSync(main)
  for (const [code, change, says] of [['CHANGED', () => appendFileSync(main, ' '), 'no es el que se importó'], ['PACKAGE_CHANGED', () => { writeFileSync(main, was); appendFileSync(join(folder, 'server', 'index.js'), 'x') }, 'Algún archivo de su carpeta'], ['NOT_HERE', () => rmSync(folder, { recursive: true }), 'ya no está en la carpeta']]) {
    change(); await go('lector-de-recibos'); const text = await plain()
    check(`${code} is said, and none of the texts is shown`, text.includes(says) && text.includes('Código: ' + code) && !text.includes('leer_recibo') && !text.includes('Qué ejecuta'), text)
    check(`${code}: what the library keeps is still there`, text.includes('Ejecuta un programa') && text.includes('la biblioteca conserva esto') && text.includes('Dice que funciona en Windows.'), text)
  }
  await w.save('ficha_sin_origen')
  await w.press('Explorar', 'nav')

  // one name, three records
  await look('citas informe')
  const found = await w.ask('library.books', { query: 'citas informe' })
  check('the search shows the answer of the engine, in its order', JSON.stringify(await names()) === JSON.stringify(found.items.map(i => i.untrusted.name)) && await w.run("document.querySelectorAll('.results .ref')[0].textContent") === found.items[0].declared_ref)
  await focus(); for (const _ of found.items) { await w.key('ArrowDown'); await w.key(' ') }
  await sleep(300)
  check('three can be put aside, and each one says exactly which it is', (await w.text('.results .mark', true)).filter(Boolean).length === 3 && JSON.stringify(await w.text('.tray code', true)) === JSON.stringify(found.items.map(b => b.id.slice(-8))))
  await w.save('busqueda')
  await w.press('Comparar 3 versiones')
  const versus = await w.text('.versus thead .quiet', true)
  check('side by side, each one is an exact version', JSON.stringify(versus) === JSON.stringify(found.items.map(b => `${KIND[b.kind]}, versión ${b.declared_ref}, ${b.untrusted.collection}`)), versus.join(' | '))
  const says = Object.fromEntries((await w.run("[...document.querySelectorAll('.versus tbody tr')].map(r => [r.querySelector('th').firstChild.textContent, r.querySelector('.word').textContent])")))
  check('what differs says so with a word', says['Nombre'] === 'Igual' && says['Tipo'] === 'Igual' && says['Licencia'] === 'Distinto' && says['Huella del paquete'] === 'Distinto' && says['Revisión'] === 'Igual', JSON.stringify(says))
  check('one name does not make them versions of one thing', (await w.text('.lead')).includes('no las hace versiones'))
  await w.save('comparar')
  const stops = () => w.run("[...document.querySelectorAll('.table')].map(t => [t.scrollWidth > t.clientWidth + 1, t.tabIndex === 0])")
  const fits = await stops(); await w.size(480, 900); await sleep(200)
  const tight = await stops(); check('a table is a stop of the keyboard only when it does not fit', JSON.stringify([fits, tight]) === '[[[false,false]],[[true,true]]]' && await w.wide() <= 0, JSON.stringify([fits, tight, await w.wide()]))
  await w.save('comparar_480'); await w.size(1600, 900); await sleep(150)
  const south = found.items.find(b => b.untrusted.collection === 'taller-sur')
  await w.run(`[...document.querySelectorAll('.versus .less')].find(b => b.getAttribute('aria-label').includes(${JSON.stringify(here(south))}) && [...document.querySelectorAll('.versus thead th')].indexOf(b.closest('th')) === ${found.items.indexOf(south)}).click()`); await sleep(500)
  check('two of one place say what changed', (await w.text('.lead')).startsWith('Son versiones del mismo lugar') && (await w.text('.steps')).includes('señala las repetidas'), await w.text('.steps'))
  await w.save('comparar_dos')
  await w.run("document.querySelector('.versus thead .link').click()"); await sleep(500)
  check('from there to a card, and back to the comparison', await w.text('.crumb') === 'Volver a la comparación' && cards.some(c => c.id === south.id))
  const old = await ids(); await w.press('Versiones (2)')
  check('the card says which of its versions it is', (await w.text('.parts tr[aria-current] strong')).endsWith('(esta)') && old === found.items.concat(all).find(b => b.declared_ref === '1.0.0' && b.untrusted.collection === 'taller-norte' && b.untrusted.name === 'revisor-de-citas').id)
  await w.save('ficha_versiones')
  const known = await w.ask('evidence.sheet', { id: old }); await w.until("document.querySelector('.card aside > .quiet:not([hidden])')")
  check('the card says what the page of evidence has of this version', known.reviews.length > 0 && (await w.text('.card aside > .quiet')).startsWith(`En Evidencia hay ${known.reviews.length} `), await w.text('.card aside > .quiet'))
  // Each step waits for its page and not for a time: a key that comes before the page is open is for nobody.
  await w.key('Escape'); await w.until("document.querySelectorAll('.versus thead .link').length === 2 && document.querySelector('.compare, .page.explore')?.contains(document.activeElement) && !document.querySelector('main[aria-busy]')")
  await w.key('Escape'); await w.until("document.querySelector('.results') && !document.querySelector('main[aria-busy], main [aria-busy]')")
  check('back again to the search', (await w.text('h1')) === 'Resultados de «citas informe»', await w.text('h1'))
  check('and the box says what is being shown', await w.run("document.querySelector('#search').value") === 'citas informe', await w.run("document.querySelector('#search').value"))
  for (const _ of [1, 2, 3]) await w.run("document.querySelector('.tray .link')?.click()")

  // nothing
  await look('zzzz')
  check('no result says what to do', (await w.text('.notice h2')).startsWith('Ningún registro') && (await w.text('.notice')).includes('«zzzz»'))
  await w.save('sin_resultados')
  await look('¿?')
  check('signs alone are not a search, and it says so', (await w.text('.notice h2')).startsWith('Escribe entre una y dieciséis palabras') || (await w.text('.notice h2')).startsWith('La biblioteca no acepta'), await w.text('.notice h2'))

  // stand-in: a library with more than one page, one that is empty, one that changed
  await w.run(`(() => { const real = __TAURI__.core.invoke; window.__real = real; window.__fake = {}
    __TAURI__.core.invoke = async (cmd, a) => { const f = window.__fake[a.op]; return f ? f(a.args, () => real(cmd, a)) : real(cmd, a) } })()`)
  await w.run("__fake['library.books'] = async (a, real) => { const d = await real(); return a.cursor ? { ...d, items: d.items.slice(20), next_cursor: null, total: null } : { ...d, items: d.items.slice(0, 20), looked: 20, next_cursor: 'c' } }")
  await w.run("document.querySelector('#search').value = ''"); await w.press('Explorar', 'nav')
  await w.run("__fake['library.books'] = (keep => async (a, real) => a.cursor ? keep({ ...a, cursor: undefined }, () => __real('ask', { op: 'library.books', args: {} })).then(async d => { const all = await __real('ask', { op: 'library.books', args: {} }); return { ...all, items: all.items.slice(20), looked: 10, total: null } }) : keep(a, real))(__fake['library.books'])")
  check('stand-in: the first page', await rows() === 20)
  await w.press('Mostrar más'); await sleep(300)
  check('stand-in: the second page goes after it and nothing is twice', await rows() === facts.records && new Set(await w.run("[...document.querySelectorAll('.results li')].map(e => e.getAttribute('aria-label'))")).size === facts.records)
  await w.run("__fake['library.books'] = async (a, real) => { if (a.cursor) throw { code: 'CURSOR_STALE', retryable: true }; const d = await real(); return { ...d, items: d.items.slice(0, 20), looked: 20, next_cursor: 'c' } }")
  await w.press('Explorar', 'nav'); await w.press('Mostrar más'); await sleep(200)
  check('stand-in: a library that changed says so and starts again', (await w.text('.more .notice h2')) === 'La biblioteca cambió mientras veías la lista.' && await rows() === 20)
  await w.save('cambio')
  await w.run("delete __fake['library.books']"); await w.press('Empezar otra vez'); await sleep(200)
  check('stand-in: and then it is whole', await rows() === facts.records)
  await w.run("__fake['library.books'] = async (a, real) => { const d = await real(), b = d.items[0]; return { ...d, items: [b, { ...b, id: b.id.slice(0, -8) + '0badcafe' }, ...d.items.slice(1)] } }"); await w.press('Explorar', 'nav')
  check('stand-in: two records that say the same of themselves are told apart by their identifier', JSON.stringify(await w.text('.results .tail', true)) === JSON.stringify([all[0].id.slice(-8), '0badcafe']))
  await w.run("__fake['library.facets'] = async (a, real) => ({ ...await real(), looked: 1200, complete: false })"); await w.press('Explorar', 'nav')
  check('stand-in: over a part of the library it says over which part', (await said())[1] === ' En la biblioteca, los primeros 1,200 figuran sin revisar.', JSON.stringify(await said()))
  await w.run("__fake['library.facets'] = async (a, real) => ({ ...await real(), checked: 3 })"); await w.press('Explorar', 'nav')
  check('stand-in: if somebody looked at some, it does not say that nobody did, and no point is left alone', JSON.stringify((await said()).filter(Boolean)) === JSON.stringify([`${facts.records} registros.`]), JSON.stringify(await said()))
  await w.run("__fake['library.books'] = async () => ({ items: [], next_cursor: null, looked: 0, total: { value: 0, at_least: false }, none: null }); __fake['library.facets'] = async () => ({ looked: 0, complete: true, kinds: [], collections: [], without_collection: 0, version: { immutable: 0, not_pinned: 0, unknown: 0 }, license: { declared: 0, missing: 0 }, checked: 0 })")
  await w.press('Explorar', 'nav')
  check('stand-in: an empty library says how it starts', (await w.text('.empty h2')) === 'Tu biblioteca está vacía.')
  await w.save('vacia'); await w.run("__fake = {}")

  // the text of a file: real, not available, and a long one
  await w.press('Explorar', 'nav'); await w.run(`document.querySelectorAll('.results li')[0].click()`); await w.press('Abrir ficha')
  const first = await ids(), text = await w.ask('library.text', { id: first })
  check('the text is the one of the file', text.available && (await w.text('.md')).includes(text.untrusted.text.trim().split('\n').at(-1)) && (await w.text('.byline code')) === text.sha256.slice(0, 12))
  await w.run("__fake['library.card'] = async (a, real) => { const d = await real(); return d.kind === 'plugin' ? { ...d, untrusted: { ...d.untrusted, facts: { contains: ['skills 1'], origin: ['Mesa'] } } } : d }"); await go('cierre-de-semana')
  check('stand-in: what a manifest does not say is one sentence when it is much', (await w.text('.unsaid')) === 'No dice qué ejecuta, a dónde se conecta, cuándo actúa, qué claves pide, con qué funciona ni de qué depende.' && !(await plain()).includes('No lo dice') && (await plain()).includes('Qué trae 1 skill Qué necesita instalado Node.js'), await plain())
  await w.save('ficha_dice_poco')
  await w.run("__fake['library.card'] = async (a, real) => { const d = await real(), long = c => c.repeat(300); return d.kind === 'plugin' ? { ...d, untrusted: { ...d.untrusted, facts: { contains: [long('c')], runs: [long('r'), 'node ' + 'palabra '.repeat(36)], connects: ['https://' + long('d')], events: [long('e')], secrets: [long('S')], origin: [long('o')] } } } : d }")
  for (const [wide, high] of [[1600, 900], [860, 1500], [480, 1500]]) {
    await w.size(wide, high); await w.press('Explorar', 'header').catch(() => {}); await sleep(100)
    if (wide > 700) await go('cierre-de-semana')
    check(`stand-in: words of 300 letters stay inside at ${wide}`, await w.wide() <= 0 && await w.run("(m => m.scrollWidth - m.clientWidth)(document.querySelector('main'))") <= 0 && await w.run("(b => [...document.querySelectorAll('.parts dd, .parts dd *')].every(e => e.getBoundingClientRect().right <= b + 1))(document.querySelector('.card .body').getBoundingClientRect().right)"), await w.wide())
    await w.save('ficha_palabras_largas_' + wide)
  }
  await w.size(1600, 900); await w.run("__fake['library.card'] = async (a, real) => { const d = await real(); return d.kind === 'plugin' ? { ...d, sent: true, declares: null, facts: { available: false, reason: 'NOT_HERE' }, brings: [], untrusted: { ...d.untrusted, facts: {} } } : { ...d, sent: true } }"); await go('cierre-de-semana')
  check('stand-in: a card that somebody else sent does not say that MCL read its file', (await flat('.byline')).includes('escrito por su autor. MCL no lo ha leído.') && !(await flat('.parts')).includes('MCL lo leyó') && (await plain()).includes('Los detalles no se pueden mostrar. Esta ficha llegó desde otra biblioteca, sin el archivo original.') && !(await plain()).includes('ya no está') && (await flat('.parts')).includes('Lo dice la ficha que llegó.'), await flat('.parts'))
  await w.save('ficha_ajena')
  await w.run("__fake['library.text'] = async () => ({ available: false, reason: 'NOT_HERE' })"); await go('commit-messages')
  check('stand-in: nor does the one of a skill say that its file was here', (await flat('.absent')).includes('Esta ficha llegó desde otra biblioteca, sin el archivo original.') && !(await flat('.absent')).includes('ya no está'), await flat('.absent'))
  await w.save('ficha_ajena_skill'); await w.run("delete __fake['library.card']; delete __fake['library.text']")

  // much of it covered: the facts are the ones that manifests.look() gives of an invented plugin and an invented command; `channel` is how it tells the channels of a plugin
  const COVERED = { plugin: { signals: ['acts_on_events', 'program_declared', 'remote_address_declared', 'secret_requested', 'secret_value_written'], declares: ['contains_agents', 'contains_hooks', 'contains_mcp_servers', 'contains_monitors', 'parts_not_read', 'runtime_container', 'runtime_node'], facts: {
    runs: ['curl -H "X-Clave: ***" --data *** https://avisos.ejemplo.invalid', 'docker run -i --rm -e CLAVE=*** taller/datos:1.0 --host *** -p *** ***', 'node ./mirar.js --token ***'],
    connects: ['https://nube.ejemplo.invalid'], events: ['PostToolUse (Edit)', 'channel datos', 'channel'], secrets: ['X-Clave'], contains: ['agents', 'hooks 1', 'mcp_servers 2', 'monitors 1'] } },
    command: { signals: ['allowed_tools_declared', 'program_declared', 'secret_value_written'], declares: ['runtime_node'], facts: { runs: ['git status --short', 'node subir.js --clave ***'], tools: ['Bash(git add:*), Bash(mysql -p***)'] } } }
  await w.run(`__fake['library.card'] = async (a, real) => { const d = await real(), c = ${JSON.stringify(COVERED)}[d.kind]; return c ? { ...d, declares: c.declares, brings: [], untrusted: { ...d.untrusted, risk_declared_signals: c.signals.map(s => 'static:' + s), facts: c.facts } } : d }`)
  const NOTE = 'Donde dice ***, MCL tapó algo por precaución: podría ser una clave o un dato privado. El archivo original lo dice completo.'
  for (const [name, short, says] of [['cierre-de-semana', 'plugin', ['Se conecta a una dirección.', 'Agentes', 'Órdenes de fondo', 'docker run -i --rm', 'node ./mirar.js --token ***', 'A dónde se conecta https://nube.ejemplo.invalid', 'Cuándo actúa PostToolUse (Edit) Cuando llega un mensaje por el canal datos Cuando llega un mensaje por un canal', 'Node.js, un programa de contenedores (como Docker) A dónde', 'Lleva escrito el valor de una clave', 'Dice que trae algo más en un lugar que MCL no pudo leer.']],
    ['minuta', 'comando', ['Ejecuta un programa en el equipo de quien la usa.', 'Qué ejecuta al llamarlo git status --short', 'Qué necesita instalado Node.js Herramientas que quiere usar Bash(git add:*)']]]) for (const theme of ['dark', 'light']) {
    await go(name); await w.run(`document.documentElement.dataset.theme = '${theme}'`); const text = await plain(), all = await flat('.parts')
    check(`stand-in, ${theme}: with much of it covered the ${short} still says something, and that it was covered`, all.includes(NOTE) && says.every(t => text.includes(t)) && !/parts_not_read|monitors|runtime_/.test(all), says.filter(t => !text.includes(t)).join(' | ') + ' // ' + all)
    await w.save(`ficha_tapada_${short}_${theme === 'light' ? 'claro' : 'oscuro'}`)
  }
  await w.run("delete __fake['library.card']; document.documentElement.dataset.theme = 'dark'")
  for (const reason of ['CHANGED', 'NOT_HERE']) {
    await w.run(`__fake['library.text'] = async () => ({ available: false, reason: '${reason}' })`); await w.press('Explorar', 'nav'); await w.run(`document.querySelectorAll('.results li')[0].click()`); await w.press('Abrir ficha')
    check(`stand-in: ${reason} is said, and no text is shown`, (await w.text('.absent')).includes(reason) && await w.run("!document.querySelector('.md')"))
  }
  await w.save('texto_no_disponible')
  await w.run(`__fake['library.text'] = async () => ({ available: true, sha256: '${'a'.repeat(64)}', bytes: 1, untrusted: { text: ${JSON.stringify(LONG)}, injection_signals: [] } })`)
  await w.press('Explorar', 'nav'); await w.run("[...document.querySelectorAll('.results li')].find(l => l.textContent.includes('revisor-de-citas')).click()"); await w.press('Abrir ficha')
  check('stand-in: a long text has its parts beside it', JSON.stringify(await w.text('.index button', true)) === JSON.stringify(['Revisor de citas', 'Qué hace', 'Qué necesita', 'Cómo se usa', 'Si algo sale mal']))
  check('stand-in: nothing of it can be pressed', await w.run("!document.querySelector('.md a, .md button, .md img, .md script') && document.querySelectorAll('.md table td').length === 6 && document.querySelector('.md').textContent.includes('http://ejemplo.invalid/guia')"))
  await w.save('ficha_larga')
  await w.press('Si algo sale mal'); await sleep(150)
  check('stand-in: a part goes to its place, and who it is stays in sight', await w.run("(() => { const t = document.activeElement, top = document.querySelector('.card .heading').getBoundingClientRect(); return t.tagName === 'H5' && t.getBoundingClientRect().top >= top.bottom - 1 && top.top >= 0 && top.top < 140 })()"))
  await w.save('ficha_larga_abajo')

  // the reader of Markdown by itself
  for (const [what, source, ask] of HOSTILE) check('markdown: ' + what, await w.run(`import('./src/markdown.js').then(m => { const r = m.markdown(${JSON.stringify(source)}), n = r.node; document.body.append(n); const ok = ${ask}; n.remove(); return ok })`), await w.run(`import('./src/markdown.js').then(m => m.markdown(${JSON.stringify(source)}).node.textContent)`))
  const levels = await w.run("import('./src/markdown.js').then(m => { const r = m.markdown(Array.from({ length: 200 }, (_, k) => ' '.repeat(2 * k) + '- n' + k).join('\\n')), t = r.node.textContent; let deep = 0; for (const e of r.node.querySelectorAll('li')) { let n = 0; for (let p = e; p !== r.node; p = p.parentElement) n++; deep = Math.max(deep, n) } return { plain: r.plain, deep, all: Array.from({ length: 200 }, (_, k) => 'n' + k).every(x => t.includes(x)) } })")
  check('markdown: a list of 200 levels stops growing, says it and loses nothing', levels.plain && levels.deep < 24 && levels.all, JSON.stringify(levels))
  const slow = {}, wrong = []
  for (const [name, make] of Object.entries(HEAVY)) {
    const r = await w.run(`import('./src/markdown.js').then(m => { const time = N => { const t = ${make}, s = performance.now(), r = m.markdown(t); return [performance.now() - s, r.node.querySelectorAll('*').length, t.length] }; time(2000); return [time(20000), time(40000)] })`)
    slow[name] = r.map(x => Math.round(x[0])); if (r[1][0] > 400 || r[1][1] > 13000) wrong.push(`${name} ${r}`)
  }
  note('markdown_ms_for_20000_and_40000', slow)
  check('markdown: 18 texts made to be slow take less than 400 ms, with a limit of elements', wrong.length === 0, wrong.join(' | '))

  // narrow, bright, and at 200 %
  await w.size(860, 720); await sleep(200)
  check('narrow: the card does not overflow', await w.wide() <= 0, await w.wide()); await w.save('estrecha_ficha')
  await w.run('__fake = {}'); await w.press('Explorar', 'header'); await focus(); await w.key('ArrowDown'); await sleep(400)
  check('narrow: the list does not overflow and what was chosen is at the bottom', await w.wide() <= 0 && await w.run("(() => { const r = document.querySelector('.slip').getBoundingClientRect(), m = document.querySelector('main').getBoundingClientRect(); return r.bottom <= m.bottom + 1 && r.top > m.top })()"), await w.wide())
  await w.save('estrecha')
  check('narrow: each record still says its collection and its version', await w.run("[...document.querySelectorAll('.results li')].every(l => ['.kind', '.place', '.ref'].every(c => { const e = l.querySelector(c), r = e.getBoundingClientRect(); return e.textContent && r.width > 0 && r.right <= innerWidth }))"))
  await w.size(800, 450); await sleep(150); check('at 200 % it does not overflow', await w.wide() <= 0, await w.wide()); await w.save('zoom_200')
  await w.size(1600, 900); await w.run("document.documentElement.dataset.theme = 'light'"); await sleep(150); await w.save('claro')
  await w.press('Abrir ficha'); await w.save('claro_ficha')
  const lit = CARDS.filter(([name]) => name !== 'lector-de-recibos')      // that one has no folder any more
  for (const [name, short] of lit) { await go(name); await w.save('claro_ficha_' + short) }
  await w.size(860, 720)
  for (const theme of ['light', 'dark']) for (const [name, short] of lit) {
    await go(name); await w.run(`document.documentElement.dataset.theme = '${theme}'`)
    check(`narrow, ${theme}: ${short} does not overflow`, await w.wide() <= 0 && await w.run("(m => m.scrollWidth - m.clientWidth)(document.querySelector('main'))") <= 0 && await w.run("[...document.querySelectorAll('.parts dd, .parts li, .parts p')].every(e => e.scrollWidth <= e.clientWidth + 1 || getComputedStyle(e).display === 'inline')"))
    await w.save(`estrecha_${theme === 'light' ? 'clara' : 'oscura'}_${short}`)
  }
})
