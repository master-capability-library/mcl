// Projects: the empty start, the five answers of a candidate, adding from the library, a project that somebody else changed, the memory and the end. Owner: projects.
export default ({ window, check, sleep }) => window({}, async w => {
  const visit = tab => w.press(tab, '.tabs'), dialog = () => w.until("document.querySelector('dialog[open]')")
  const answer = async text => { await dialog(); await w.press(text, 'dialog'); await w.until("!document.querySelector('dialog[open]')") }
  const toast = async text => { await w.until(`document.querySelector('.toast')?.textContent.includes(${JSON.stringify(text)})`); return true }
  const pick = async name => { await w.run(`[...document.querySelectorAll('.panes button')].find(b => b.textContent.startsWith(${JSON.stringify(name)})).click()`); await sleep(60) }
  const said = () => w.run("[...document.querySelectorAll('.five > ul > li')].map(l => l.querySelector('.state').textContent).join()")
  const panes = () => w.run("[...document.querySelectorAll('.rose.big .pane')].map(p => p.dataset.answer).join()")
  const project = async () => (await w.ask('projects.open', { id: (await w.ask('projects.all')).items.find(p => p.state === 'active').id }))

  await w.press('Proyectos', 'nav'); await w.until("document.querySelector('.page.projects .empty')")
  check('it starts with no projects, and says it', (await w.text('.empty h2')) === 'Todavía no hay proyectos' && (await w.ask('projects.all')).items.length === 0)
  await w.save('vacio')
  await w.press('Cargar un proyecto de ejemplo'); await dialog()
  check('before loading the example it says that it is invented', (await w.text('dialog')).includes('proyecto inventado'))
  await answer('Cargar el ejemplo'); await toast('Se cargó'); await sleep(700)
  check('the example says that it is invented', (await w.text('.marks')).includes('Proyecto inventado'))
  await w.save('candidatas')
  const five = async name => { await pick(name); return [await said(), await panes()] }
  const all = await w.run("[...document.querySelectorAll('.panes button')].map(b => b.querySelector('.name').textContent + '|' + b.querySelector('.quiet').textContent)")
  check('each candidate is one exact version', all.length === 5 && new Set(all).size === 5, all)
  const seen = []
  for (const c of (await project()).items) {
    await w.run(`document.querySelector('[data-candidate="${c.id}"]').click()`); await sleep(40)
    const mine = Object.values(c.questions).map(q => q.answer)
    seen.push(mine.join())
    if (await panes() !== mine.join() || await said() !== mine.map(a => ({ yes: 'Sí', no: 'No', unknown: 'No se sabe' })[a]).join()) check('the window, the words and the bridge say the same', false, [await panes(), await said(), mine])
  }
  check('the five answers are lit one by one, in several ways', new Set(seen).size >= 3, seen)
  check('nobody is authorized', seen.every(s => s.split(',')[2] === 'no'))
  check('no button authorizes or installs', !(await w.text('.page.projects button', true)).some(t => /^(Autorizar|Instalar|Dar permiso)/.test(t)))
  await pick('extractor'); await w.save('no_coincide')

  await pick('glosario'); await w.run("document.querySelector('[data-keep=to-selected]').focus()"); await w.key('Enter', { text: '\r' }); await dialog(); await sleep(150)
  check('before selecting it says what it does not do', (await w.text('dialog')).includes('No instala, no autoriza'))
  await w.save('confirmar_seleccion')
  await w.key('Enter', { text: '\r' }); await toast('Se seleccionó')
  check('selecting lights one pane and no other', await panes() === 'yes,yes,no,unknown,no' && await w.run("[...document.querySelectorAll('.rose.big [data-new]')].map(p => p.dataset.pane).join()") === 'selected', await panes())
  check('the focus is where it was', await w.run("document.activeElement?.dataset?.keep") === 'to-selected', await w.run('document.activeElement?.outerHTML.slice(0, 200)'))
  await w.save('seleccionada')

  // Somebody else changes the project while this page is open.
  let p = await project()
  await w.ask('projects.rename', { id: p.project.id, name: 'Ejemplo con otro nombre', revision: p.project.revision })
  await w.press('Rechazada', '.decisions'); await answer('Rechazar'); await w.until("document.querySelector('.told')")
  p = await project()
  check('a project that changed is not overwritten: it is explained and shown again', (await w.text('.told')).includes('Tu cambio no se guardó') && p.items.find(c => c.untrusted.name.startsWith('glosario')).review_state === 'selected' && (await w.text('.top h2')) === 'Ejemplo con otro nombre')
  await w.save('cambio_de_otro')

  await visit('Comparar'); await w.until("document.querySelector('.compared table')")
  check('comparing never says which one is better', (await w.text('.compared')).includes('ni dice cuál es mejor'))
  await w.save('comparar')
  await visit('Historial'); await w.until("document.querySelector('.history')")
  check('the history is in words', !/[a-z]+_[a-z]+|[A-Z]{4,}/.test(await w.text('.history')), await w.text('.history'))
  await w.save('historial')

  await visit('Memoria'); await w.until("document.querySelector('.memory')")
  check('the memory is off and empty', (await w.text('.memory h3')) === 'La memoria está apagada' && (await w.text('.remembered')) === 'No hay nada anotado.')
  await w.save('memoria_apagada')
  await w.press('Encender la memoria'); await dialog(); await sleep(150)
  check('the consent says what is kept, what is not, where and how it goes away', await w.run("[...document.querySelectorAll('dialog dt')].map(t => t.textContent).join()") === 'Qué guarda,Qué no guarda,Dónde,Cómo se quita')
  await w.save('memoria_permiso'); await answer('Encender la memoria'); await toast('Se encendió')
  check('turning it on writes nothing by itself', (await project()).memory.events === 0)
  await w.press('Anotar cómo te fue'); await dialog(); await w.fill('dialog textarea', 'escribir a persona' + '@example.com'); await w.press('Guardar la anotación', 'dialog'); await w.until("document.querySelector('dialog[open] .why')")
  check('a note with an address is refused and what was written stays', (await project()).memory.events === 0 && await w.run("document.querySelector('dialog textarea').value") === 'escribir a persona' + '@example.com')
  await w.save('nota_rechazada')
  await w.fill('dialog textarea', 'Encontró dos citas repetidas.'); await answer('Guardar la anotación'); await toast('Se guardó'); await w.until("document.querySelector('.remembered table')")
  await w.save('memoria_encendida')
  await w.press('Borrar la memoria'); await answer('Borrar la memoria'); await toast('Se borró la memoria')
  check('after deleting it there is nothing and it is off', (await project()).memory.events === 0 && !(await project()).memory.on)
  await visit('Agentes'); await w.until("document.querySelector('.agents')")
  check('no agent is shown', (await w.text('.agents')).includes('no se conectan a ningún agente'))
  await w.save('agentes')

  // From a card to a new project.
  await w.press('Explorar', 'nav'); await w.until("document.querySelector('.page.explore [role=option]')"); await w.run("document.querySelector('.page.explore [role=option]').click()"); await w.until("document.querySelector('.projects-add button')")
  const before = (await w.ask('projects.all')).items.length
  const adds = "document.activeElement.textContent === 'Añadir a un proyecto'"
  await w.run("document.querySelector('.projects-add button').focus()"); await w.key('Enter', { text: '\r' }); await dialog(); await sleep(150); await w.key('Escape'); await sleep(200)
  check('cancelling leaves the focus in the button', await w.run(adds), await w.run('document.activeElement.outerHTML.slice(0, 120)'))
  await w.key('Enter', { text: '\r' }); await dialog(); await sleep(150); await w.save('anadir')
  await w.run("(() => { const s = document.querySelector('dialog select'); s.value = [...s.options].at(-1).value; s.dispatchEvent(new Event('change')) })()"); await sleep(60)
  await w.fill('dialog input[type=text]', '<img src=x onerror=alert(1)>'); await w.save('anadir_nuevo'); await answer('Añadir como candidata'); await toast('Se añadió')
  check('and so does adding', await w.run(adds), await w.run('document.activeElement.outerHTML.slice(0, 120)'))
  check('adding can create the project, and its name is only text', (await w.ask('projects.all')).items.length === before + 1 && !(await w.run("document.querySelector('img')")))
  await w.run("[...document.querySelectorAll('.projects-add button')].find(b => b.textContent.startsWith('Ir a')).click()"); await w.until("document.querySelector('.page.projects .panes')")
  check('it goes to that project', (await w.text('.top h2')) === '<img src=x onerror=alert(1)>' && (await w.text('.panes .name', true)).length === 1)
  await w.save('nuevo')
  await w.press('Abrir su ficha'); await w.until("document.querySelector('.page.card')"); await w.press('Volver al proyecto'); await w.until("document.querySelector('.page.projects .panes')")
  await w.press('Archivar', '.top'); await answer('Archivar'); await toast('Se archivó')
  check('an archived project has nothing to change', (await w.text('.marks')).includes('solo lectura') && !(await w.run("document.querySelector('.decisions')")) && !(await w.text('.page.projects .project button', true)).includes('Quitar del proyecto'))
  await w.press('Borrar', '.top'); await dialog(); await sleep(150)
  check('the question says exactly what is lost, and the focus is in Cancelar', (await w.text('dialog')).includes('1 candidata, con su motivo y su decisión') && await w.run('document.activeElement.textContent') === 'Cancelar', await w.text('dialog'))
  await w.save('borrar'); await answer('Borrar el proyecto'); await toast('Se borró')
  check('and it is gone', (await w.ask('projects.all')).items.length === before)

  await w.press('Tema claro'); await visit('Candidatas'); await sleep(200); await pick('revisor'); await w.save('claro')
  for (const [name, width, height] of [['mediana', 1100, 760], ['estrecha', 860, 720], ['zoom_200', 800, 450]]) {
    await w.size(width, height); await sleep(150)
    for (const tab of ['Candidatas', 'Comparar', 'Historial', 'Memoria', 'Agentes']) { await visit(tab); await sleep(250); const over = await w.wide(); if (over > 0) check(`${tab} fits at ${width}`, false, over) }
    await visit('Candidatas'); await sleep(150); await w.save(name)
  }

  // The program that answers ends (it is the one that this walk opened) and starts again with nothing: the page says it.
  await w.size(1600, 900); await w.bridge.end()
  await w.press('Archivar', '.top'); await answer('Archivar'); await w.until("document.querySelector('.told')")
  check('a project that is gone is not said to be archived', (await w.text('.told')).includes('ya no está') && (await w.text('.empty h2')) === 'Todavía no hay proyectos', await w.text('.page.projects'))

  // The example can also be loaded beside a project of the person: its button goes away with the list, that is drawn again.
  await w.press('Crear un proyecto'); await dialog(); await w.fill('dialog input[type=text]', 'Uno'); await answer('Crear el proyecto'); await toast('Se creó')
  await w.run("[...document.querySelectorAll('.page.projects .shelf button')].find(b => b.textContent === 'Cargar el ejemplo').focus()"); await w.key('Enter', { text: '\r' }); await dialog(); await sleep(150)
  await w.key('Enter', { text: '\r' }); await toast('Se cargó'); await sleep(300)
  check('loading the example beside another project does not lose the focus', await w.run('document.activeElement.tagName') === 'H1', await w.run('document.activeElement.outerHTML.slice(0, 120)'))
})
