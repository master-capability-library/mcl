// What is known of a version, what is recommended and what was measured. Owner: evidence.
export default async ({ window, check, note, sleep }) => {
  await window({}, async w => {
    const tab = async name => { await w.press(name, '[role=tablist]'); await w.until("!document.querySelector('.panel[aria-busy], .loading')", 40000) }
    const { items } = await w.ask('evidence.reviewed'), first = items[0].book
    await w.press('Evidencia', 'nav')
    await w.until("!!document.querySelector('.punched')")
    check('it opens the version that was reviewed last', await w.text('article h2') === first.untrusted.name && (await w.text('article h2 + .quiet')).includes(first.declared_ref))
    check('it says how many points were looked at, as the sheet does', (await w.text('.verdict')).startsWith(`Se miraron ${items[0].looked_at} de 13 puntos`), await w.text('.verdict'))
    check('each point has its hole and only the ones that were looked at are open', await w.run("document.querySelectorAll('.punched li').length") === 13 && await w.run("document.querySelectorAll('.punched li[data-looked=true]').length") === items[0].looked_at)
    check('two reviews that disagree are both there', await w.run("[...document.querySelectorAll('.punched li')].some(li => li.querySelectorAll('.declared').length === 2)"))
    await w.save('confianza')
    const hostile = items.find(i => i.book.untrusted.injection_signals.length).book
    await w.run(`document.querySelector('.pick[data-id="${hostile.id}"]').click()`)
    await w.until(`document.querySelector('article h2')?.textContent === ${JSON.stringify(hostile.untrusted.name)}`)
    check('a hostile review is only text', await w.run("!document.querySelector('main img, main script, main a, main iframe')") && (await w.text('q', true)).some(t => t.includes('<script>')))
    check('choosing a version moves the focus to it', await w.run("document.activeElement.tagName") === 'H2')
    await w.save('confianza_texto_hostil')
    const none = (await w.ask('library.books')).items.find(b => !items.some(i => i.book.id === b.id))
    await w.run(`(() => { const s = document.querySelector('.index input'); s.value = ${JSON.stringify(none.untrusted.name)}; s.dispatchEvent(new Event('input')) })()`)
    await w.until(`!!document.querySelector('.pick[data-id="${none.id}"]')`)
    await w.run(`document.querySelector('.pick[data-id="${none.id}"]').click()`); await sleep(300)
    check('a version that nobody reviewed says so', (await w.text('.verdict')).startsWith('Nadie ha declarado una revisión'), await w.text('.verdict'))
    await w.save('confianza_sin_revision')

    await tab('Recomendación')
    await w.save('recomendacion_inicio')
    for (const name of (await w.ask('evidence.experiments')).names) await w.ask('evidence.evaluation', { name })      // made here, so that no wait of this walk is long
    const need = async text => { await w.run(`(() => { document.querySelector('.ask-for textarea').value = ${JSON.stringify(text)} })()`); await w.press('Buscar una recomendación'); await w.until("!document.querySelector('.action[aria-busy], .loading') && !!document.querySelector('article')", 40000) }
    await need('Revisar las citas de un informe')
    const r = await w.ask('evidence.recommend', { need: 'Revisar las citas de un informe' })
    check('the suggestion is the one of the engine', (await w.text('article h2')).startsWith('Mira primero ' + r.candidates[0].book.untrusted.name) && await w.run("document.querySelectorAll('.candidates > li').length") === r.candidates.length)
    await w.save('recomendacion')
    await need('Notas y acuerdos')
    check('a tie is said, and nobody breaks it', (await w.text('article h2')) === 'Hay 2 empatadas')
    await w.save('recomendacion_empate')
    await need('Regar las plantas')
    check('nothing found is an answer and not an error', await w.text('article h2') === 'MCL no sugiere ninguna' && !await w.run("!!document.querySelector('.notice')"))
    await w.save('recomendacion_abstencion')
    await need('ayudante amable')
    check('what was left out says why', (await w.text('.out')).includes('intenta dar órdenes'))
    await w.save('recomendacion_fuera')

    await tab('Evaluaciones')
    const all = []
    for (const name of (await w.ask('evidence.experiments')).names) all.push(await w.ask('evidence.evaluation', { name }))
    check('every evaluation is listed, whatever it gave', await w.run("document.querySelectorAll('.index .pick').length") === all.length && ['for', 'against', 'unclear', 'missing'].every(o => all.some(i => i.outcome === o)))
    check('the ring counts all of them', (await w.text('.ring .big')) === String(all.length))
    await w.save('evaluaciones')
    for (const i of all) {
      await w.run(`document.querySelector('.pick[data-name="${i.name}"]').click()`)
      await w.until(`document.querySelector('article h2')?.textContent === ${JSON.stringify(i.untrusted.question)}`)
      const drawn = i.pairs.filter(p => p.some(v => v !== null)).length
      check(`${i.name}: one thread for each measured case`, await w.run("document.querySelectorAll('.threads svg:first-child .thread').length") === drawn, drawn)
      check(`${i.name}: a number only when the engine gives one`, (await w.text('article')).includes('Diferencia media') === (i.estimate !== null))
      if (i.outcome !== 'for') await w.save('evaluacion_' + i.name)
    }
    await w.run("document.querySelector('.pick[data-name=tablas]').click()"); await sleep(250)
    await w.run("document.querySelector('.plot.threads').focus()"); await w.key('ArrowRight'); await w.key('ArrowRight')
    check('the arrows read a case with its two values', /^pdf-02: 45 % y 70 %\. Diferencia: \+25 puntos/.test(await w.text('.pairs .readout')), await w.text('.pairs .readout'))
    await w.save('evaluacion_caso')
    check('the trial with people is said to be pending', (await w.text('.index')).includes('no se ha hecho'))
    await w.run("document.querySelector('.whole .two').scrollIntoView({ block: 'end' })"); await w.save('evaluacion_limites')
    const other = items.find(i => i.book.untrusted.name === 'extractor-de-tablas').book, pick = `document.querySelector('.pick[data-id="${other.id}"]')`
    await tab('Confianza'); await w.until(`!!${pick}`, 40000); await w.run(`${pick}.click()`); await w.until("document.querySelector('article h2')?.textContent === 'extractor-de-tablas'")
    await w.press('Abrir su ficha'); await w.press('Ver evidencia'); await w.until("!!document.querySelector('.punched')", 40000)
    check('from its card it opens that exact version', await w.run("document.querySelector('.pick[aria-current]').dataset.id") === other.id)
    await w.press('Volver a la ficha')
    check('and there is a way back to the card', await w.text('main h1') === 'extractor-de-tablas')
    await w.press('Evidencia', 'nav'); await tab('Evaluaciones')
    note('evidence', { reviewed: items.length, evaluations: all.length })

    await w.press('Tema claro')
    await w.save('claro_evaluacion')
    await tab('Recomendación'); await need('Revisar las citas de un informe'); await w.save('claro_recomendacion')
    await tab('Confianza'); await w.until("!!document.querySelector('.punched')"); await w.save('claro_confianza')
    for (const [name, width, height] of [['estrecha', 860, 720], ['zoom_200', 800, 450]]) {
      await w.size(width, height)
      for (const t of ['Confianza', 'Recomendación', 'Evaluaciones']) {
        await tab(t); await sleep(350)
        check(`${name}: ${t} does not overflow sideways`, await w.wide() <= 0, await w.wide())
        if (t === 'Evaluaciones') await w.run("document.querySelector('.pairs').scrollIntoView()")
        await w.save(`${name}_${t.toLowerCase().replace('ó', 'o')}`)
      }
    }
  })
}
