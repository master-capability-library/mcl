// The bridge dies, the room hangs, the graphics go away, there are none, or Three.js is missing. Owner: services.
// A room that hangs by itself when the last book is chosen. (Hung from the debugger, Edge never ends its worker: that would not be a test.)
const hangs = (name, body) => name !== 'src/room/worker.js' ? body : Buffer.from(body.toString().replace('scene = new Scene', 'self.last = m.books.length - 1; scene = new Scene').replace('scene.select(m.index)', '{ if (m.index === self.last) while (true) {} scene.select(m.index) }'))

export default async ({ window, check, note, sleep }) => {
  await window({ change: hangs, expected: true }, async w => {
    const facts = await w.ask('home.summary')
    w.bridge.live.child.kill(); await sleep(300)                 // the bridge dies
    await w.press('Explorar', 'nav')
    check('a dead bridge is said', (await w.text('.notice')).includes('BRIDGE_DOWN')); await w.save('servicio_detenido')
    await w.press('Reintentar'); await w.until("document.querySelectorAll('.results li').length > 0")
    check('and it comes back when it is asked', await w.run("document.querySelectorAll('.results li').length") === facts.records)
    await w.press('Proyectos', 'nav'); await w.until("document.querySelector('.page.projects .told')")
    check('what was done before it died is said to be lost', (await w.text('.page.projects .told')).includes('se perdieron'), await w.text('.page.projects'))
    await w.press('Campus', 'nav'); await w.room()
    await w.run("document.querySelector('.rows').focus()"); await w.key('End'); await sleep(200)    // the room hangs
    check('with the room hung the interface still answers', await w.text('.detail h2') === (await w.text('.rows .plate', true)).at(-1))
    await w.until("document.querySelector('.stage').dataset.state === 'failed'", 7000)
    check('a hung room is said', (await w.text('.stage .notice')).includes('NO_ANSWER'), await w.text('.stage'))
    const t = Date.now()
    for (let last = await w.cpu(), used = 1; used > 0.1 && Date.now() - t < 9000; last += used) { await sleep(500); used = await w.cpu() - last }
    note('hung_room_used_cpu_for_ms', Date.now() - t)
    check('and it stops using the processor', Date.now() - t < 6000, Date.now() - t)
    await w.run("document.querySelector('.rows').focus()"); await w.key('Home')
    await w.press('Reintentar'); await w.room(); check('and it can be opened again', true)
    await w.loseGraphics(); await w.until("document.querySelector('.stage').dataset.state === 'failed'", 8000)
    check('losing the graphics is said', (await w.text('.stage .notice')).includes('CONTEXT_LOST'), await w.text('.stage'))
  })                                                             // and no folder stays: the bridge that took over removed the one of the dead bridge
  for (const [name, why, options] of [['sin_webgl', 'NO_WEBGL', { webgl: false }],
    ['sin_three', 'NOT_LOADED', { change: (file, body) => { if (file === 'vendor/three.module.js') throw new Error('missing'); return body } }]]) {
    await window({ ...options, expected: true }, async w => {
      await w.press('Campus', 'nav'); await w.until("document.querySelector('.stage')?.dataset.state === 'failed'")
      check(`${name}: the room says ${why}`, (await w.text('.stage .notice')).includes(why), await w.text('.stage'))
      const one = (await w.ask('home.summary')).collections[1]; await w.press(one.untrusted.name, '.rest')
      check(`${name}: the collections are still reached, beside the list`, await w.run("document.querySelectorAll('.rows .book').length") === one.records && await w.text('.which h3') === one.untrusted.name, await w.text('.rest')); await w.press('Ver todos')
      await w.run("document.querySelector('.rows').focus()"); await w.key('ArrowDown'); await w.key('Enter'); await sleep(400)
      check(`${name}: the book still opens its card`, (await w.text('.card aside code', true)).some(c => c.startsWith('mcl:obs:')))
      await w.press('Volver a la sala'); await w.until("document.querySelector('.stage')?.dataset.state === 'failed'"); await w.save(name)
    })
  }
}
