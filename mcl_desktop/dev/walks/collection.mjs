// The library of the person: what came in, a preview and its import, a folder that changes, a copy, a restoration and the diagnosis. Owner: services.
import { appendFileSync, mkdirSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'

/** What is not a loose skill, for a preview: its files, the line of each thing that comes in, and why the others are left out. */
const SECRET = 'invento-' + '7hw2kq94zz'
const OTHERS = {
  'caja/.claude-plugin/plugin.json': { name: 'caja', version: '1.0.0', description: 'Trae una skill.', license: 'MIT' }, 'caja/skills/dentro/SKILL.md': '---\nname: dentro\nversion: 2.0.0\n---\nHola.\n',
  'tienda/.mcp.json': { mcpServers: { tienda: { command: 'node', args: ['tienda.js'], env: { TIENDA_TOKEN: SECRET } } } }, 'timbre/hooks/hooks.json': { hooks: { SessionEnd: [{ hooks: [{ type: 'command', command: 'python timbre.py' }] }] } },
  'letras/.lsp.json': { letras: { command: 'letras', extensionToLanguage: { '.letras': 'letras' } } }, 'mesa/.claude/commands/orden.md': '---\ndescription: Una orden.\n---\nHola.\n',
  'rota/server.json': '{ "name": ', 'pagina/manifest.json': { short_name: 'Una página' }, 'lista/.claude-plugin/marketplace.json': { name: 'lista', plugins: [] } }
const COMING = ['caja Plugin, 1.0.0, MIT', 'dentro Skill, 2.0.0, sin licencia declarada', 'letras Servidor de lenguaje, sin versión, sin licencia declarada', 'orden Comando, sin versión, sin licencia declarada', 'tienda Servidor MCP, sin versión, sin licencia declarada', 'timbre Hook, sin versión, sin licencia declarada']

export default ({ window, check, sleep }) => window({}, async w => {
  const visit = tab => w.press(tab, '.tabs')
  // a button that asks before it works: it stays busy until it is answered
  const start = async (text, where = 'main') => { await w.run(`[...document.querySelectorAll(${JSON.stringify(where + ' button')})].find(b => b.offsetParent && b.textContent.trim() === ${JSON.stringify(text)}).click()`); await w.until("document.querySelector('dialog[open]')"); await sleep(100) }
  const answer = text => w.press(text, 'dialog')
  const session = () => join(w.bridge.folder, readdirSync(w.bridge.folder)[0])
  const facts = await w.ask('collection.summary')
  await w.press('Explorar', 'nav'); await w.press(await w.run("[...document.querySelectorAll('.page.explore .bar button')].find(b => /colección/i.test(b.textContent)).textContent.trim()"), '.page.explore .bar')
  check('one entry for each import, the last one first', JSON.stringify(await w.text('.entries h2', true)) === JSON.stringify(facts.batches.map(b => b.untrusted.collection)), await w.text('.entries h2', true))
  check('one spine for each capability', await w.run("document.querySelectorAll('.shelf .spine').length") === facts.records)
  await w.save('entradas')

  await visit('Traer capacidades')
  await w.press('Una carpeta de descargasHay paquetes dañados y uno pide cuidado.')
  const mixed = await w.ask('collection.preview', { folder: 'mixed' })
  check('the preview says what comes in, what is refused and what is left out', (await w.text('.preview .lead')).includes('Entran 2 capacidades. Se rechazan 3 paquetes. Se omite 1 archivo.'), await w.text('.preview .lead'))
  check('and its digest', (await w.text('.preview code', true)).at(-1) === mixed.plan)
  check('every refusal has words', await w.run("[...document.querySelectorAll('.left li span')].every(e => !/^[A-Z_]+$/.test(e.textContent))"))
  await w.save('vista_previa')
  check('looking writes nothing', (await w.ask('collection.summary')).records === facts.records)

  await w.press('Una colección que ya tienesEs la misma carpeta, sin cambios.')
  check('what is already here cannot be brought again', (await w.text('.preview .lead')).startsWith('No entra nada') && !(await w.text('.preview button', true)).some(t => t.startsWith('Importar')), await w.text('.preview'))
  const east = join(session(), 'para-importar', 'taller-este')
  for (const [path, what] of Object.entries(OTHERS)) { mkdirSync(dirname(join(east, path)), { recursive: true }); writeFileSync(join(east, path), typeof what === 'string' ? what : JSON.stringify(what)) }
  await w.press('Una colección nuevaTodo está en orden.')
  const lines = await w.run("[...document.querySelectorAll('.preview li > div')].map(e => e.innerText.replace(/\\s+/g, ' ').trim())"), said = await w.run("document.querySelector('.preview').innerText")
  check('the preview says of what kind is each thing that comes in', COMING.every(l => lines.includes(l)) && lines.filter(l => / Skill, /.test(l)).length === 5, lines.join(' | '))
  check('what it would do is said in words', said.includes('Su archivo dice que ejecuta un programa, pide una clave, lleva escrita una clave.') && said.includes('Su archivo dice que actúa sola cuando pasa algo, dice que ejecuta un programa.') && !said.includes('static:'), said)
  check('and why something is left out', ['Está mal escrito y no se puede leer.', 'Se llama como el archivo de un servidor MCP, pero es de otra cosa.', 'Es una lista de plugins que están en otra parte. MCL no va a buscarlos.'].every(t => said.includes(t)), said)
  check('the value of a key is not there', !await w.run(`document.documentElement.outerHTML.includes(${JSON.stringify(SECRET)})`) && !JSON.stringify(await w.ask('collection.preview', { folder: 'clean' })).includes(SECRET))
  await w.save('vista_previa_tipos')
  for (const path of Object.keys(OTHERS)) rmSync(join(east, path.split('/')[0]), { recursive: true, force: true })
  await w.press('Una colección nuevaTodo está en orden.')
  appendFileSync(join(session(), 'para-importar', 'taller-este', 'plan-de-riego', 'SKILL.md'), 'Una línea más.\n')
  await start('Importar 4 capacidades', '.preview'); await answer('Importar 4 capacidades')
  check('a folder that changed after the preview is refused, with the reason', (await w.text('.preview .notice h2')) === 'La carpeta cambió desde la vista previa. No se importó nada.' && (await w.ask('collection.summary')).records === facts.records)
  await w.save('carpeta_cambiada')
  await w.press('Ver la vista previa otra vez'); await start('Importar 4 capacidades', '.preview'); await w.save('confirmar_importacion')
  await answer('Importar 4 capacidades')
  check('then it comes in, and it is the first entry', (await w.ask('collection.summary')).records === facts.records + 4 && await w.text('.entries h2') === 'taller-este')

  await visit('Guardar y recuperar')
  await w.press('Crear un respaldo')
  await visit('Lo que has traído')
  await w.run("[...document.querySelectorAll('.entries li')].filter(l => l.querySelector('h2')?.textContent === 'taller-sur')[1].querySelector('.action button').click()")
  await w.until("document.querySelector('dialog[open]')")
  check('before taking an import out it says where else it is', (await w.text('dialog')).includes('Siguen en el respaldo 1'), await w.text('dialog'))
  await w.save('quitar')
  await answer('Quitar 9 registros'); await w.until("document.querySelectorAll('.entries > li').length === " + facts.batches.length)
  await visit('Guardar y recuperar')
  await start('Restaurar en una biblioteca nueva')
  check('before restoring it names what comes back and what does not', /Vuelven a aparecer en ella 9 registros .*ayudante-amable/.test(await w.text('dialog')) && (await w.text('dialog')).includes('No trae proyectos, permisos ni memoria'), await w.text('dialog'))
  await w.save('restaurar')
  await answer('Restaurar en una biblioteca nueva')
  check('the restored library stays apart', (await w.ask('collection.summary')).records === facts.records + 4 - 9 && (await w.text('.restored')).includes('Coincide con su respaldo'))
  check('projects and memory are not restored, and it says why', (await w.text('.copies > section:last-child')).includes('permisos que retiraste'))
  await w.save('respaldos')
  check('the window itself does not scroll', await w.run('document.documentElement.scrollHeight - innerHeight') <= 0, await w.run("[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().bottom > innerHeight && !e.closest('#main')).map(e => e.tagName + '.' + e.className + '#' + e.id + ' ' + e.getBoundingClientRect().bottom).join(' | ') + ' / ' + document.documentElement.scrollHeight"))
  appendFileSync(join(session(), 'respaldos', '1.sqlite'), 'x')
  await w.press('Comprobar'); check('a copy that changed is noticed', (await w.text('.said')).startsWith('No es el mismo archivo'), await w.text('.said'))

  await visit('Revisar el estado')
  check('the diagnosis says what was looked at and what does not exist yet', (await w.text('.health .state', true)).join() === 'Está bien,Todavía no existe,Todavía no existe', await w.text('.health .state', true))
  await w.save('estado')
  await w.press('Tema claro'); await visit('Lo que has traído'); await w.save('claro')
  for (const [name, width, height] of [['estrecha', 860, 720], ['zoom_200', 800, 450]]) {
    await w.size(width, height)
    for (const tab of ['Lo que has traído', 'Traer capacidades', 'Guardar y recuperar', 'Revisar el estado']) {
      await visit(tab); if (tab.startsWith('Traer')) await w.press('Una carpeta de descargasHay paquetes dañados y uno pide cuidado.')
      await sleep(150); check(`${name}: ${tab} does not overflow sideways`, await w.wide() <= 0, await w.wide())
      if (name === 'estrecha') await w.save('estrecha_' + tab.split(' ')[0].toLowerCase())
    }
  }
  check('nothing written by somebody else became a control', await w.run("!document.querySelector('main img, main script, main a, main iframe')"))
})
