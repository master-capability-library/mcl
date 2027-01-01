// The frame: places, shortcuts, search box, themes, questions, results, narrow windows, 200 % of zoom and a local service that falls. Owner: shell.
// The pieces of ui.ts are used here as a page uses them: the module that the walk imports is the same one that the window has.
const PLACES = [['Inicio', 'home'], ['Campus', 'campus'], ['Explorar', 'explore'], ['Proyectos', 'projects'], ['Evidencia', 'evidence'], ['Comunidad', 'community'], ['Ajustes', 'settings'], ['Ayuda', 'help']]
const ALT = 1, CTRL = 2
const ui = body => `(async () => { const u = await import('/src/ui.js'), { h, button } = await import('/src/dom.js'), main = document.querySelector('main'), put = (...n) => main.replaceChildren(u.page('try', u.title('Prueba'), ...n)); ${body} })()`

const at = w => w.run("document.querySelector('header [aria-current]')?.textContent")

export default async ({ window, check, sleep }) => {
  await window({}, async w => {
    const focused = () => w.run("document.activeElement.textContent || document.activeElement.id"), theme = () => w.run('document.documentElement.dataset.theme')
    const media = (name, value) => w.send('Emulation.setEmulatedMedia', { features: [{ name, value }] })
    for (const [name, view] of PLACES) {
      await w.press(name, 'header')
      check(`${name} opens and says where the person is`, await w.run(`!!document.querySelector('.page.${view} h1') && document.querySelector('header [aria-current=page]')?.textContent === '${name}'`))
      check(`${name} puts the focus in its title`, await w.run("document.activeElement?.tagName") === 'H1')
    }
    check('every control of the bar has a name and is not smaller than 24 pixels', await w.run("[...document.querySelectorAll('header button, header input')].filter(e => e.offsetParent).every(e => (e.textContent.trim() || e.ariaLabel) && Math.min(e.offsetWidth, e.offsetHeight) >= 24)"))

    // shortcuts
    for (const [k, [name]] of PLACES.slice(0, 6).entries()) { await w.key(String(k + 1), { code: `Digit${k + 1}`, modifiers: ALT }); await w.until("!document.querySelector('main[aria-busy]')"); check(`Alt ${k + 1} opens ${name}`, await at(w) === name, await at(w)) }
    await w.press('Proyectos', 'nav')
    await w.key('1', { code: 'Numpad1', modifiers: ALT }); await w.key('2', { code: 'Digit2', modifiers: ALT | CTRL }); await sleep(250)
    check('Alt with the side numbers and AltGr are left alone: they write characters', await at(w) === 'Proyectos', await at(w))
    check('the search box is empty when no search is shown', await w.run("document.querySelector('#search').value") === '')
    await w.key('k', { modifiers: CTRL }); check('Ctrl K goes to the search', await focused() === 'search')
    await w.key('Escape'); check('Esc leaves the search', await w.run("document.activeElement?.tagName") === 'H1')
    const stopped = await w.run(`JSON.stringify([['F5'], ['r', 1], ['p', 1], ['s', 1], ['+', 1], ['-', 1], ['0', 1], ['f', 1], ['p']].map(([key, ctrlKey]) => !document.body.dispatchEvent(new KeyboardEvent('keydown', { key, ctrlKey: !!ctrlKey, bubbles: true, cancelable: true }))))`)
    check('reload, print and save do nothing; larger, smaller, find and writing are left to the engine', stopped === '[true,true,true,true,false,false,false,false,false]', stopped)

    // coming back from a card to the same place of the list
    await w.press('Explorar', 'nav'); await w.run("document.querySelector('.results').focus()"); await w.key('End'); await sleep(200)
    const before = await w.run("document.querySelector('main').scrollTop")
    await w.press('Abrir ficha', 'main'); await w.key('Escape'); await sleep(100); await w.until("!document.querySelector('main[aria-busy]')")
    check('Esc in a card goes back to where the list was', before > 0 && Math.abs(await w.run("document.querySelector('main').scrollTop") - before) < 3, `${before} and ${await w.run("document.querySelector('main').scrollTop")}`)

    // settings and themes
    await w.press('Ajustes', 'header')
    check('at the start the theme is the one of Windows', await w.run("document.querySelector('[name=theme]:checked').value") === 'system')
    await media('prefers-color-scheme', 'light'); await sleep(120); check('and it follows Windows', await theme() === 'light')
    await w.save('ajustes_claro')
    await w.fill('[name=theme][value=dark]', true); check('a theme that was chosen stays, whatever Windows says', await theme() === 'dark')
    await w.press('Tema claro'); check('the button of the bar and Ajustes say the same', await theme() === 'light' && await w.run("document.querySelector('[name=theme]:checked').value") === 'light')
    await w.press('Tema oscuro'); await w.save('ajustes')
    await w.fill('[name=low][value=low]', true); await w.press('Inicio', 'nav'); await w.press('Ajustes', 'header')
    check('Ajustes remembers the room with little work', await w.run("document.querySelector('[name=low]:checked').value") === 'low'); await w.fill('[name=low][value=normal]', true)
    const moves = () => w.run("getComputedStyle(document.querySelector('header'), '::after').transitionDuration + getComputedStyle(document.querySelector('nav button')).transitionProperty")
    check('things move at the start', (await moves()).includes('0.28s'), await moves())
    await w.fill('[name=calm]', true); check('without motion nothing moves', !(await moves()).includes('0.28s'), await moves()); await w.fill('[name=calm]', false)
    await media('prefers-reduced-motion', 'reduce'); await w.press('Inicio', 'nav'); await w.press('Ajustes', 'header')
    check('Windows asks for less motion: it is respected and said', !(await moves()).includes('0.28s') && await w.run("(c => c.checked && c.disabled)(document.querySelector('[name=calm]'))") && (await w.text('.settings')).includes('Windows ya pide menos movimiento'))
    await media('forced-colors', 'active'); await sleep(150); await w.save('contraste_de_windows')
    check('with the contrast of Windows the open place is still marked', (await w.run("getComputedStyle(document.querySelector('header [aria-current]')).textDecorationLine")) === 'underline')
    await w.send('Emulation.setEmulatedMedia', { features: [] })

    // help
    await w.press('Ayuda', 'header'); await w.until("document.querySelector('.help [role=status] .state')")
    check('Ayuda says whether the local service answers', (await w.text('.help [role=status]')).startsWith('MCL responde.'), await w.text('.help [role=status]'))
    check('Ayuda has no link', await w.run("!document.querySelector('main a')"))
    await w.save('ayuda'); await w.press('Qué significa cada palabra', 'main'); await sleep(900)
    check('its index goes to the part and takes the focus there', await focused() === 'Qué significa cada palabra' && await w.run("(r => r.top > 0 && r.top < 160)(document.activeElement.getBoundingClientRect())"))
    const words = await w.text('.help dt', true); check('each one has its meaning', ['Seleccionada', 'Autorizada', 'Instalada', 'Evaluada', 'Sin revisar', 'Con revisión declarada', 'Casa', 'Gran biblioteca'].every(x => words.includes(x)), words.join(', '))
    check('another page can open it in one part', await w.run("import('/src/views/help.js').then(m => m.open({ calm: true, go() {} }, { view: 'help', tab: 'fallos' }).focus.textContent)") === 'Si algo falla')

    // a question
    await w.run(ui("window.told = []; const b = button('Quitar', () => {}); put(b); b.focus(); u.confirm('¿Quitar la candidata?', ['Sigue en la biblioteca.'], 'Quitar la candidata', true).then(x => told.push(x))")); await sleep(100)
    check('a dangerous question starts in Cancelar', await focused() === 'Cancelar', await focused()); await w.save('pregunta')
    check('it has a name and a description', await w.run("(d => !!document.getElementById(d.getAttribute('aria-labelledby')) && document.getElementById(d.getAttribute('aria-describedby')).textContent === 'Sigue en la biblioteca.')(document.querySelector('dialog'))"))
    await w.key('2', { code: 'Digit2', modifiers: ALT }); await sleep(150); check('while it waits nothing else opens', await w.run("!!document.querySelector('dialog[open]') && !!document.querySelector('.try')"))
    await w.key('Escape'); await sleep(100); check('Esc is no, and the focus goes back', await w.run('told.join()') === 'false' && await focused() === 'Quitar', await focused())
    await w.run(ui("const b = document.querySelector('.try button'); b.focus(); u.confirm('¿Guardar?', [], 'Guardar').then(x => told.push(x))")); await sleep(80); check('one that is not dangerous starts in its answer', await focused() === 'Guardar')
    await w.press('Guardar'); check('and the answer is yes', await w.run('told.join()') === 'false,true')
    await w.run(ui("u.confirm('Un proyecto nuevo', [u.field('Nombre', h('input', { type: 'text', id: 'its-name' }))], 'Crear el proyecto').then(x => told.push(x))")); await sleep(80); check('one with something to write starts there', await focused() === 'its-name'); await w.press('Cancelar', 'dialog')

    // an action, its result and its failure
    await w.run(ui("window.times = 0; put(u.action('Exportar', () => new Promise(r => { times++; window.end = r }))); const b = document.querySelector('.action button'); b.focus(); b.click(); b.click()")); await sleep(80)
    check('an action that runs is not asked twice and keeps the focus', await w.run("times === 1 && document.querySelector('.action').ariaBusy === 'true' && document.activeElement.ariaDisabled === 'true'")); await w.run('end()')
    await w.run(ui("const { BridgeError } = await import('/src/bridge.js'); put(u.action('Exportar', async () => { throw new BridgeError('BRIDGE_DOWN', true) })); document.querySelector('.action button').click()")); await sleep(80)
    check('if it fails it says why beside it', (await w.text('.why[role=alert]')).startsWith('MCL dejó de responder'))
    await w.run(ui("u.done({ say: t => { document.getElementById('live').textContent = t } }, 'Se añadió la candidata.')")); await sleep(300)
    check('a result is said and covers nothing', await w.run("(t => t.textContent === 'Se añadió la candidata.' && document.getElementById('live').textContent === t.textContent && t.getBoundingClientRect().top >= document.querySelector('main').getBoundingClientRect().bottom - 1)(document.querySelector('.toast'))"))
    check('and the synthetic data are still said', await w.run("(m => m.offsetWidth > 60 && m.textContent === 'Datos sintéticos')(document.querySelector('.mode'))")); await w.save('resultado')

    // tabs and tables
    await w.run(ui("put(u.tabs('Partes', [{ id: 'a', text: 'Una', open: () => u.quiet('primera') }, { id: 'b', text: 'Dos', open: () => new Promise(r => { window.late = () => r(u.quiet('segunda')) }) }]))")); await sleep(60)
    await w.run("document.querySelector('[role=tab]').focus()"); await w.key('ArrowRight'); await sleep(450)
    check('the arrows change of tab and a slow one says so', await focused() === 'Dos' && await w.text('[role=tabpanel]') === 'Cargando', await w.text('[role=tabpanel]')); await w.run('late()'); await sleep(60)
    check('and then it shows what it has', await w.text('[role=tabpanel]') === 'segunda' && await w.run("document.querySelectorAll('[role=tab][tabindex=\"0\"]').length") === 1)
    await w.run(ui("put(u.table('Corta', ['Uno'], [['1']]), h('div', { class: 'thin' }, u.table('Larga', ['Uno', 'Dos'], [['x'.repeat(90), 'y'.repeat(90)]]))); document.querySelector('.thin').style.width = '20rem'")); await sleep(120)
    check('a table is a stop of the keyboard only if it does not fit', JSON.stringify(await w.run("[...document.querySelectorAll('.table')].map(t => t.getAttribute('tabindex'))")) === '[null,"0"]')

    // narrow windows and zoom
    await w.press('Tema claro'); await w.press('Inicio', 'nav'); await w.save('claro')
    for (const [name, width, height] of [['estrecha', 860, 720], ['zoom_200', 800, 450]]) {
      await w.size(width, height)
      for (const [v] of PLACES) {
        await w.press(v, 'header'); await sleep(200)
        check(`${name}: ${v} does not overflow sideways`, await w.wide() <= 0, await w.wide())
      }
      check(`${name}: the bar is one line and the search is there`, await w.run("document.querySelector('header').offsetHeight < 64 && document.querySelector('#search').offsetWidth > 120"), await w.run("document.querySelector('header').offsetHeight + ' ' + document.querySelector('#search').offsetWidth"))
      await w.save(name)
    }
    for (const [name, width, height] of [['menu', 720, 430], ['menu_pequeño', 360, 420]]) {
      await w.size(width, height); await sleep(100)
      check(`${name}: the places are folded and the search is not`, await w.run("!document.querySelector('nav').offsetParent && document.querySelector('.menu').ariaExpanded === 'false' && document.querySelector('#search').offsetWidth > 110"), await w.run("document.querySelector('#search').offsetWidth"))
      await w.press('Menú'); check(`${name}: the menu shows the eight places`, await w.run("document.querySelector('.menu').ariaExpanded === 'true' && [...document.querySelectorAll('header nav button, header .side button')].filter(b => b.offsetParent).length === 9")); await w.save(name)
      await w.key('Escape'); check(`${name}: Esc folds it and the focus stays in its button`, await focused() === 'Menú' && await w.run("!document.querySelector('nav').offsetParent"))
      for (const v of ['Ajustes', 'Ayuda']) { await w.press('Menú'); await w.press(v, 'header'); check(`${name}: ${v} opens, folds the menu and does not overflow`, await w.run("document.querySelector('.menu').ariaExpanded === 'false'") && await w.wide() <= 0 && await w.run("(m => m.scrollWidth - m.clientWidth)(document.querySelector('main'))") <= 0) }
    }
    await w.save('ayuda_pequeña')
  })
  await window({}, async w => {                                 // the local service falls and comes back
    check('at the start the sill says that everything is here', await w.text('.local') === 'Todo ocurre en este equipo')
    w.bridge.live.child.kill(); await sleep(300); await w.press('Explorar', 'nav')
    check('when the service falls the sill says it', await w.text('.local') === 'MCL no responde', await w.text('.local')); await w.save('servicio_detenido')
    for (let k = 0; k < 3 && await w.run("!!document.querySelector('.local .state')"); k++) { await w.run("document.querySelector('.notice button').click()"); await sleep(100); await w.until("!document.querySelector('main[aria-busy]')", 40000) }      // on a busy computer it may need more than one
    check('and when it comes back too', await w.text('.local') === 'Todo ocurre en este equipo' && await at(w) === 'Explorar', await w.text('.local'))
  })                                                            // the folder that the dead bridge left was removed by the next one
}
