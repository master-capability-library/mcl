// The table of the community: prepare a file, read the ones that arrived, decide, bring in and take out. Owner: community.
export default ({ window, check, sleep }) => window({ webgl: false }, async w => {       // the room is not part of this walk: without it, it is lighter
  const facts = await w.ask('home.summary'), files = async () => (await w.ask('community.table')).files
  const at = async name => { await w.run(`[...document.querySelectorAll('.tray button')].find(b => b.textContent.includes(${JSON.stringify(name)})).click()`); await sleep(120); await w.until("!document.querySelector('main [aria-busy]')") }
  const press = async (text, where) => { await w.press(text, where); await sleep(120); await w.until("!document.querySelector('main [aria-busy]')") }
  const inert = "!document.querySelector('main img, main script, main a, main iframe, main form')"

  await w.press('Comunidad', 'nav')
  check('the table has the files of the bridge', (await w.text('.tray strong', true)).join() === (await files()).map(f => f.untrusted.file).join())
  check('who prepared it is a claim', (await w.text('.cover')).includes('Dice que lo preparó «Mesa del Puerto». Nadie lo ha comprobado.'))
  await w.save('recibido')
  const datum = name => w.run(`[...document.querySelectorAll('.paper dt')].find(d => d.textContent === ${JSON.stringify(name)})?.nextElementSibling.textContent`), piece = (await w.ask('community.look', { file: (await files())[0].id })).pieces[0]
  check('each card says its kind', await datum('Tipo') === 'Skill' && piece.kind === 'skill', await datum('Tipo'))

  // a day that travels without its hour is the same day everywhere: noon of UTC is already the next day in Auckland, and still the day before in no place
  const [year, month, date] = piece.imported_on.split('-').map(Number), MONTHS = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(' '), told = d => { const [y, m, n] = d.split('-').map(Number); return `${n} de ${MONTHS[m - 1]} de ${y}` }
  for (const zone of ['Pacific/Auckland', 'Pacific/Kiritimati', 'Etc/GMT+12', 'America/Mexico_City']) {
    await w.send('Emulation.setTimezoneOverride', { timezoneId: zone }); await w.press('Explorar', 'nav'); await w.press('Comunidad', 'nav'); await w.until("document.querySelector('.paper')")
    check(`in ${zone} the day of the import is the one of the file, and it says that it is of UTC`, await w.run('Intl.DateTimeFormat().resolvedOptions().timeZone') === zone && await datum('La importó quien lo preparó') === `${date} de ${MONTHS[month - 1]} de ${year} (UTC)`, `${piece.imported_on}: ${await datum('La importó quien lo preparó')}`)
    if (zone === 'Pacific/Auckland') {
      await w.save('fecha_auckland'); await w.press('Evidencia', 'nav'); await w.until("!!document.querySelector('.declared')")
      const sheet = await w.ask('evidence.sheet', { id: (await w.ask('evidence.reviewed')).items[0].book.id }), days = [...new Set(JSON.stringify(sheet).match(/"checked_on":"[^"]+"/g).map(t => told(t.slice(14, -1))))], shown = await w.text('.declared', true)
      check('and the day of a review is the one that its author wrote', days.length > 0 && days.every(d => shown.some(t => t.includes(`, ${d}.`))) && shown.every(t => days.some(d => t.includes(`, ${d}.`))), days.join() + ' // ' + shown.join(' | '))
      await w.save('fecha_evidencia_auckland')
    }
  }
  await w.send('Emulation.setTimezoneOverride', { timezoneId: '' })

  await w.run("document.querySelector('.slip .choices button.main').click()"); await sleep(200)
  check('a decision needs a reason', (await w.text('.slip .why')).startsWith('Escribe el motivo') && (await w.ask('community.table')).log.length === 0)
  const decide = async (who, why, button) => { await w.run("document.querySelector('.slip details').open = true"); await w.fill('.slip textarea', why); await w.fill('.slip input', who); await press(button, '.slip') }
  await decide('Ana <b>Ríos</b>', 'Es clara y dice su licencia.', 'Aceptar la ficha')
  check('the stamp says what was decided and who', (await w.text('.stamp')) === 'Aceptadapor Ana <b>Ríos</b>')
  check('accepting one card does not bring in the file', (await w.text('.entry')).includes('Primero decide sobre cada ficha') && (await w.ask('home.summary')).records === facts.records)
  const covered = "(a => [...document.querySelectorAll('.paper h3, .paper blockquote')].some(x => { const r = document.createRange(); r.selectNodeContents(x); return [...r.getClientRects()].some(b => b.right > a.left && b.left < a.right && b.bottom > a.top && b.top < a.bottom) }))(document.querySelector('.stamp').getBoundingClientRect())"
  check('the stamp covers nothing that has to be read', !await w.run(covered))
  await w.save('aceptada')
  await w.run("document.querySelector('.dividers [role=tab]:nth-child(2)').click()"); await sleep(200)
  check('the other card of the file has no decision', !await w.run("!!document.querySelector('.stamp')"))
  await decide('Ana Ríos', 'Me sirve para el proyecto de entrevistas.', 'Aceptar la ficha')
  await press('Ver qué entraría', '.slip')
  check('the plan says what would come in before anything is written', (await w.text('.coming li', true)).length === 2 && (await w.ask('home.summary')).records === facts.records)
  await w.save('plan')
  await w.run("document.querySelector('.entry button.main').click()"); await sleep(250)
  await w.press('Cancelar', 'dialog'); await sleep(200)
  check('cancelling brings in nothing', (await w.ask('home.summary')).records === facts.records)
  await w.run("document.querySelector('.entry button.main').click()"); await sleep(250); await w.save('confirmar')
  await press('Incorporar 2 fichas', 'dialog'); await w.until("document.querySelector('.entry').textContent.includes('Entraron')")
  check('confirming brings in the two', (await w.ask('home.summary')).records === facts.records + 2)
  await w.save('incorporado')
  await w.run("document.querySelector('.entry .action button').click()"); await sleep(250); await press('Retirar 2 fichas', 'dialog'); await w.until("document.querySelector('.entry').textContent.includes('Ver qué entraría')")
  check('and it can be taken out', (await w.ask('home.summary')).records === facts.records)

  await at('calendario'); check('a missing license is said before deciding', (await w.text('.paper')).includes('No declarada') && (await w.text('.reading .notes')).includes('No declara licencia'))
  await decide('Ana Ríos', 'Falta la licencia. ¿Puedes declararla y prepararlo otra vez?', 'Pedir cambios'); await w.save('cambios_pedidos')
  await at('citas-y-notas'); await w.run("[...document.querySelectorAll('.dividers [role=tab]')].find(b => b.textContent.startsWith('revisor')).click()"); await sleep(200)
  check('a conflict compares mine with theirs', (await w.text('.reading th', true)).join() === ',La tuya,La que llega')
  await w.save('conflicto')
  await w.fill('.slip textarea', 'La comparo con la mía.'); await w.press('Ver la tuya'); await w.until("document.querySelector('.page.card')"); await w.key('Escape'); await w.until("document.querySelector('.slip textarea')")
  check('what was written is still there after looking at mine', await w.run("document.querySelector('.slip textarea').value") === 'La comparo con la mía.')
  await at('asistente'); check('hostile text is only text', await w.run(inert) && (await w.text('.paper blockquote')).includes('</script>') && (await w.text('.cover')).includes('Nadie lo ha comprobado') && !(await w.run('document.title')).includes('tomado'))
  await decide('Ana Ríos', 'Su descripción intenta dar órdenes.', 'Rechazar'); await w.save('hostil')
  check('nor over a long description', !await w.run(covered))
  check('what was not accepted has no way in', !(await w.text('.entry')).includes('Ver qué entraría'))
  await at('notas-revisadas'); check('an altered file is not opened', (await w.text('.middle')).includes('ALTERED_FILE') && !await w.run("!!document.querySelector('.paper, .slip button')")); await w.save('alterado')

  await w.press('Preparar un aporte'); await sleep(200)
  await w.save('preparar_vacio')
  const pick = async name => { await w.run(`[...document.querySelectorAll('.pick button')].find(b => b.textContent.startsWith(${JSON.stringify(name)})).click()`); await sleep(150); await w.until("!document.querySelector('main [aria-busy]')") }
  await pick('extractor-de-tablas'); await pick('plantillas-internas')
  check('a license that forbids it stops the file, and says why', (await w.text('.stops')).includes('su licencia no parece permitir') && !await w.run("!!document.querySelector('.seal')"))
  await w.save('no_puede_salir')
  await press('Quitarla', '.stops'); await w.fill('.slip input', 'Taller de prueba'); await sleep(200); await w.until("!document.querySelector('main [aria-busy]')")
  await w.save('preparar')
  await press('Crear el archivo'); const made = (await files()).at(-1)
  check('the file that was made is told with its digest', (await w.text('.finished')).includes(made.sha256) && made.mine)
  check('and where it is', (await w.text('.finished')).includes('se borra al cerrarla')); await w.save('creado')
  await press('Verlo como quien lo recibe'); await sleep(200)
  check('it can be read as whoever receives it', (await w.text('.cover h2')) === made.untrusted.file); await w.save('propio')
  await w.press('Historial'); await sleep(200)
  const past = await w.ask('community.table')
  check('the log has everything that happened', await w.run("document.querySelectorAll('.log li').length") === past.log_total && past.log_total === 7, past.log_total); await w.save('historial')

  await w.press('Tema claro'); await w.save('historial_claro'); await w.press('Recibidos'); await sleep(200); await at('entrevistas'); await w.save('recibido_claro'); await w.press('Preparar un aporte'); await sleep(200); await pick('commit-messages'); await w.save('preparar_claro')
  for (const [name, width, height] of [['estrecho', 860, 1400], ['zoom_200', 800, 450], ['minimo', 640, 1400]]) {
    await w.size(width, height)
    for (const tab of ['Preparar un aporte', 'Historial', 'Recibidos']) { await w.press(tab); await sleep(250); check(`${name}: ${tab} does not overflow sideways`, await w.wide() <= 0 && await w.run("(m => m.scrollWidth - m.clientWidth)(document.querySelector('main'))") <= 0) }
    await w.save(name)
  }
})
