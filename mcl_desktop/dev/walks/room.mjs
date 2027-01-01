// The house: from a book in the room to its exact card and back, and what the room does when nothing happens. Owner: campus.
export default ({ window, check, note, sleep }) => window({}, async w => {
  // how many pictures it has drawn until now: it answers with the next message
  const frames = async () => { await w.key('Home'); await sleep(700); return Number(await w.run("document.querySelector('.stage canvas').dataset.frames")) }
  const list = () => w.run("document.querySelector('.rows').focus()")
  const facts = await w.ask('home.summary')
  await w.press('Campus', 'nav'); await w.room()
  check('the room draws and shows every book', await w.text('.campus .quiet') === `${facts.records} libros en la estantería.`, await w.text('.campus .quiet'))
  await w.save('oscuro')
  await list(); const a0 = await frames(); await sleep(3000); const a1 = await frames()
  note('frames_with_life', { from: a0, to: a1 })
  check('people move, and never as fast as a game', a1 - a0 >= 2 && a1 - a0 < 100, `${a0} -> ${a1}`)
  await w.press('Pausar movimiento')
  const box = await w.run("(() => { const r = document.querySelector('.stage canvas').getBoundingClientRect(); return [r.left, r.top, r.width, r.height] })()")
  let hit = null
  for (let fx = 0.42; fx < 0.8 && !hit; fx += 0.03) for (let fy = 0.2; fy < 0.62 && !hit; fy += 0.045) {
    const at = [box[0] + box[2] * fx, box[1] + box[3] * fy]
    await w.mouse('mouseMoved', ...at); await sleep(45)
    if (await w.run("document.querySelector('.stage canvas').classList.contains('over')")) hit = at
  }
  check('the pointer finds a book in the room', hit)
  const said = await w.text('.tip')
  await w.mouse('mousePressed', ...hit); await w.mouse('mouseReleased', ...hit); await sleep(500)
  const name = await w.text('.detail h2')
  check('a click chooses the same book in the list', said.startsWith(name) && await w.run("!!document.querySelector('.rows [aria-selected=true]')"), said + ' / ' + name)
  await w.save('libro_elegido')
  await w.press('Abrir ficha')
  const shown = await w.text('.card aside code', true), exact = shown.find(c => c.startsWith('mcl:obs:')), truth = await w.ask('library.card', { id: exact })
  check('the card is that exact version', truth.untrusted.name === name && truth.hashes.every(h => shown.includes(h.digest)) && said.endsWith(truth.declared_ref ? 'versión ' + truth.declared_ref : 'sin versión declarada'), exact)
  await w.save('ficha')
  await w.press('Volver a la sala'); await w.room()
  check('coming back keeps the book, and the pause', await w.text('.detail h2') === name && await w.run("[...document.querySelectorAll('.toggle')].find(b => b.textContent === 'Pausar movimiento').getAttribute('aria-pressed')") === 'true')
  await list(); await frames(); const a = await frames(); await sleep(1500); const c = await frames()
  note('frames', { at_rest: a, after_1500_ms: c })
  check('nothing is drawn when nothing changes', a > 0 && c - a <= 1, `${a} -> ${c}`)
  await w.run("Object.defineProperty(document, 'hidden', { value: true, configurable: true }); document.dispatchEvent(new Event('visibilitychange'))")
  await w.press('Pausar movimiento'); await list()                // even with everything moving
  const d = await frames(); await w.key('End'); await sleep(900); const e = await frames()
  check('nothing is drawn while the window is hidden', e === d, `${d} -> ${e}`)
  await w.run("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))"); await w.key('End'); await sleep(600)
  check('it draws again when it is seen', await frames() > e)
  // two with the same name: the one of the other collection is what the list, the card and the way back say
  const twins = (await w.ask('library.books')).items.filter(b => b.untrusted.name === 'revisor-de-citas'), pickOf = b => `[...document.querySelectorAll('.rows .book')].find(e => e.getAttribute('aria-label').startsWith('revisor-de-citas, ') && e.getAttribute('aria-label').includes(${JSON.stringify(`versión ${b.declared_ref}, ${b.untrusted.collection}`)}))`
  check('there are namesakes to tell apart', new Set(twins.map(b => b.untrusted.collection)).size > 1 && new Set(twins.map(b => b.id)).size === twins.length, JSON.stringify(twins.map(b => [b.declared_ref, b.untrusted.collection])))
  for (const b of twins) {
    await w.run(pickOf(b) + '.click()'); await sleep(250); const beside = await w.text('.detail'), card = await w.ask('library.card', { id: b.id })
    await w.press('Abrir ficha'); const codes = await w.text('.card aside code', true)
    check(`${b.untrusted.collection}, ${b.declared_ref}: the row, the card and its digests are of that one`, beside.includes(`${b.untrusted.collection}, versión ${b.declared_ref}`) && codes.includes(b.id) && card.hashes.every(h => codes.includes(h.digest)) && !twins.some(o => o !== b && codes.includes(o.id)), beside)
    await w.press('Volver a la sala'); await w.room(); check(`${b.untrusted.collection}, ${b.declared_ref}: and it is still the chosen one`, (await w.text('.detail')).includes(`${b.untrusted.collection}, versión ${b.declared_ref}`) && await w.run(`${pickOf(b)}.getAttribute('aria-selected')`) === 'true')
  }
  await w.press('Baja carga'); await sleep(900); await list(); const f = await frames(); await sleep(1500); const g = await frames()
  check('with little work nothing moves by itself', g - f <= 1, `${f} -> ${g}`)
  await w.save('baja_carga')
  await w.press('Ver como lista')
  check('back in 2D there is no room running', w.workers.size === 0 && await w.run("document.querySelectorAll('.results li').length") === facts.records, w.workers.size)
  await w.press('Tema claro'); await w.press('Campus', 'nav'); await w.room(); await w.save('claro')
})
