// Home: what it says is what the service answers, its drawings are worth their numbers, it does not grow with the library, and it can tell of one that is
// not the usual one. Owner: dashboard. The cases of the end change the answer on its way to the page: they are not libraries that MCL made
// (tests/test_desktop_home.py makes those).
const own = (name, body) => name !== 'src/views/home.js' ? body : Buffer.from(body.toString().replace(/\bask\s*\('(home\.summary|evidence\.reviewed)'\)/g, (all, op) => `${all}.then(d => window.__case?.(${JSON.stringify(op)}, structuredClone(d)) ?? d)`))
const foreign = (more = {}) => ({ trust: 'untrusted_source_text', truncated: [], injection_signals: [], ...more })
const none = { places: 0, checked: 0, with_version: 0, with_license: 0, with_summary: 0, suspect: 0, collections: [], without_collection: 0, licenses: [], pending: { total: 0, items: [] }, several: { places: 0, items: [] }, imports: { total: 0, records: 0, items: [] } }
const CASES = {
  vacia: { summary: d => ({ ...d, ...none, records: 0, counted: { records: 0, complete: true } }) },
  un_registro: { summary: d => ({ ...d, ...none, records: 1, counted: { records: 1, complete: true }, places: 1, with_version: 1, with_license: 1, with_summary: 1, collections: [{ ...d.collections[0], records: 1 }],
    licenses: [{ kind: 'DECLARED', texts: 1, records: 1, by_slot: [1, 0, 0, 0], untrusted: foreign({ license: 'MIT' }) }], imports: { total: 1, records: 1, items: [{ ...d.imports.items[2], records: 1 }] } }) },
  muchas_sin_contar_todo: {
    summary: d => ({ ...d, records: 1234, counted: { records: 400, complete: false }, places: null, with_version: 310, with_license: 275, with_summary: 400, suspect: 7, pending: { ...d.pending, total: 131 },
      collections: [...d.collections.map((c, i) => ({ ...c, records: [180, 90, 45][i] })), ...['una-colección-con-un-nombre-larguísimo-que-no-cabe-en-ninguna-parte', 'x'].map((name, i) => ({ slot: null, records: [30, 20][i], untrusted: foreign({ name }) }))], without_collection: 35,
      licenses: [['DECLARED', [100, 20, 5, 10], 'MIT'], ['DECLARED', [30, 10, 0, 20], '<img src=x onerror=alert(1)> all rights reserved'], ['DECLARED', [0, 10, 10, 5], 'Apache-2.0'], ['DECLARED', [10, 5, 5, 0], 'CC-BY-4.0'], ['OTHERS', [15, 10, 5, 5]], ['NOT_DECLARED', [25, 35, 20, 45]]]
        .map(([kind, by_slot, license]) => ({ kind, texts: kind === 'OTHERS' ? 6 : 1, by_slot, records: by_slot.reduce((n, v) => n + v), untrusted: foreign(license ? { license } : {}) })), several: { ...d.several, places: 12 }, imports: { ...d.imports, total: 40 },
      projects: { count: 5, store_exists: true, recent: [{ id: 'prj_1', candidates: 1, updated_at: '2026-12-29T18:00:00Z', action: 'candidate_added', untrusted: foreign({ name: 'Informe anual' }) }, { id: 'prj_2', candidates: 0, updated_at: '2026-12-28T18:00:00Z', action: 'NEW_CODE', untrusted: foreign({ name: 'Otro' }) }] } }) },
  proyectos_sin_leer: { summary: d => ({ ...d, projects: { count: null, store_exists: null, recent: [] } }) },
  un_millon: { summary: d => { const k = 40000, big = o => ({ ...o, records: o.records * k }); return { ...d, records: d.records * k, counted: { records: d.records * k, complete: true }, places: d.places * k, with_version: d.with_version * k, with_license: d.with_license * k, with_summary: d.with_summary * k,
    pending: { ...d.pending, total: d.pending.total * k }, several: { ...d.several, places: d.several.places * k },
    collections: d.collections.map(big), licenses: d.licenses.map(l => ({ ...big(l), by_slot: l.by_slot.map(n => n * k) })), imports: { ...d.imports, records: d.imports.records * k, items: d.imports.items.map(big) } } } },
  revisiones_sin_leer: { summary: d => d, reviewed: () => { throw new Error('a question that failed, made up by the walk') } },
  revision_de_un_agente: { summary: d => d, reviewed: r => ({ ...r, items: r.items.slice(0, 1).map(i => ({ ...i, reviews: 1 })) }) },
  licencia_sin_leer: { summary: d => ({ ...d, licenses: d.licenses.map((l, i) => i ? l : { ...l, by_slot: [null, ...l.by_slot.slice(1)] }) }) },
  revisiones_ninguna: { summary: d => ({ ...d, checked: 2 }), reviewed: r => ({ ...r, items: [], gone: 3 }) },
}

export default ({ window, check, sleep }) => window({ change: own, height: 900 }, async w => {
  const facts = await w.ask('home.summary'), told = await w.ask('evidence.reviewed'), count = q => w.run(`document.querySelectorAll(${JSON.stringify(q)}).length`), es = n => n.toLocaleString('es-MX')
  const ready = async theme => { for (let k = 0; k < 40 && (await w.run("document.querySelector('.vista')?.dataset.painted") !== theme || await w.run("!!document.querySelector('.told') && !document.querySelector('.told button')")); k++) await sleep(100); await sleep(350) }
  const whole = async (file, width = 1600) => { await w.size(width, 900); const h = await w.run("document.querySelector('.page').offsetHeight + 120"); await w.size(width, h); await sleep(100); await w.save(file); await w.size(width, 900) }
  // How much of the turn each arc has, asked to the drawing itself: 720 places around the dial.
  const turn = () => w.run("(() => { const all = [...document.querySelectorAll('.dial .arc')], n = all.map(() => 0); for (let k = 0; k < 720; k++) { const a = (k + .5) / 360 * Math.PI, at = new DOMPoint(130 + 96 * Math.sin(a), 130 - 96 * Math.cos(a)); all.forEach((e, i) => { if (e.isPointInFill(at)) n[i]++ }) } return n.map(v => v / 720) })()")
  // The window of licences, as it is seen: the number of each pane, its tone and what it is. The last of each row and the last row are the sums.
  const glass = () => w.run("[...document.querySelectorAll('.chart.panes .line-of-panes')].slice(1).map(r => [...r.querySelectorAll('.pane')].map(p => ({ n: p.textContent, tone: +(p.dataset.toneOf ?? -1), kind: p.className, seen: getComputedStyle(p).backgroundImage !== 'none' })))"), only = list => list.map(r => r.map(p => p.n))
  const summed = rows => { const all = rows.map(r => [...r, r.reduce((a, b) => a + b, 0)]); return [...all, all[0].map((_, k) => all.reduce((a, r) => a + r[k], 0))].map(r => r.map(es)) }
  // The letters of the opening that have a painted point of the picture behind them. There has to be none: what is behind a word is the ground of the page.
  const behind = () => w.run(`(() => { const c = document.querySelector('.vista'), box = c.getBoundingClientRect(), points = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, words = document.createTreeWalker(document.querySelector('.words'), NodeFilter.SHOW_TEXT)
    let n = 0; while (words.nextNode()) { if (words.currentNode.parentElement.closest('.enter')) continue; const r = document.createRange(); r.selectNodeContents(words.currentNode)
      for (const b of r.getClientRects()) for (let y = b.top; y < b.bottom; y += 2) for (let x = b.left; x < b.right; x += 2) { const u = Math.floor((x - box.left) / box.width * c.width), v = Math.floor((y - box.top) / box.height * c.height); if (u >= 0 && v >= 0 && u < c.width && v < c.height && points[(v * c.width + u) * 4 + 3]) n++ } } return n })()`)
  const matrix = facts.collections.map(c => facts.licenses.map(l => l.by_slot[c.slot]))
  await ready('dark')
  check('without a project there is nothing to go on with', await count('.last') === 0)
  await w.press('Proyectos', 'nav'); await w.press('Cargar un proyecto de ejemplo'); await sleep(300); await w.press('Cargar el ejemplo'); await sleep(700); await w.press('Inicio', 'nav'); await ready('dark')

  check('the big numbers are the ones of the service', JSON.stringify(await w.text('.figures b', true)) === JSON.stringify([facts.records, facts.places, facts.collections.length, facts.pending.total].map(es)), JSON.stringify(await w.text('.figures li', true)))
  check('the dial says each collection with its count', JSON.stringify(await w.text('.dial li b', true)) === JSON.stringify(facts.collections.map(c => es(c.records))) && JSON.stringify(await w.text('.dial li .what', true)) === JSON.stringify(facts.collections.map(c => c.untrusted.name)) && await w.text('.dial .big') === es(facts.records))
  const parts = await turn()
  check('and each arc has its part of the turn', parts.length === facts.collections.length && parts.every((p, i) => Math.abs(p - facts.collections[i].records / facts.records) < 0.012), JSON.stringify(parts))
  check('each source says how many of how many', JSON.stringify(await w.text('.three .of', true)) === JSON.stringify(['with_version', 'with_license', 'with_summary'].map(k => `${facts[k]} de ${facts.counted.records} registros`)), JSON.stringify(await w.text('.three .of', true)))
  const kept = await w.text('.kept'), said = await w.text('.said')
  check('the reviews of the catalogue are the ones of the catalogue', kept.includes('Revisión de seguridad en el catálogo') && kept.includes(`${facts.checked} de ${facts.counted.records} registros`) && !kept.includes('declara'), kept)
  check('the declared ones are apart, with their own total, and it says that they are made up', told.items.length > 0 && said.includes('Versiones con revisión declarada') && said.includes('una persona o un agente') && said.includes(`${told.items.length} de ${told.records} versiones`) && said.includes('ejemplos inventados') && said.includes('no cambia el estado del catálogo'), said)
  const seen = await glass(), flat = seen.slice(0, -1).flatMap(r => r.slice(0, -1)), most = Math.max(...matrix.flat())
  check('each pane has its number, and the sums of each collection, of each licence and of all are right', JSON.stringify(only(seen)) === JSON.stringify(summed(matrix)) && seen.at(-1).at(-1).n === es(facts.counted.records), JSON.stringify(only(seen)))
  check('the tone of a pane is a step of its number, and where there is nothing there is no glass', flat.every((p, i) => p.tone === Math.ceil(4 * matrix.flat()[i] / most) && p.seen === (matrix.flat()[i] > 0)), JSON.stringify(flat))
  check('each licence has its whole name, and the one that nobody declared is drawn apart', JSON.stringify(await w.text('.panes .top', true)) === JSON.stringify([...facts.licenses.map(l => l.untrusted.license ?? 'No la declara'), 'Total']) && seen.slice(0, -1).every(r => r[r.length - 2].kind.includes('lack')) && await w.run("[...document.querySelectorAll('.panes .top span')].every(e => e.scrollWidth <= e.clientWidth + 1)"), JSON.stringify(await w.text('.panes .top', true)))
  check('and its table says the same', JSON.stringify(await w.run("[...document.querySelectorAll('.chart.panes tbody tr')].slice(0, -1).map(r => [...r.cells].slice(1, -1).map(c => +c.textContent))")) === JSON.stringify(matrix))
  check('the campus is one picture, hidden from who cannot see it, and no word is over it', await count('.home canvas') === 1 && await w.run("document.querySelector('.vista').getAttribute('aria-hidden') === 'true'") && await behind() === 0, await behind())
  check('the bookcase is gone', await count('.spines, .shelf, .book') === 0)
  const going = await w.text('.last')
  check('the last project is one control, with its verb and its whole name', await count('.last') === 1 && going.includes('Continuar') && going.includes('Ejemplo inventado: revisar un informe') && await w.run("(() => { const b = document.querySelector('.last'); return b.tagName === 'BUTTON' && !b.querySelector('button') })()"), going)
  check('and each thing that a source does not say has its own name', ['Sin versión: ', 'Sin licencia: ', 'Sin descripción: '].every((t, i) => facts.pending.items.some(p => p.lacks.includes(['version', 'license', 'summary'][i]))) && (await w.text('.three .quiet', true)).filter(t => /^Sin (versión|licencia|descripción): /.test(t)).length === 3, JSON.stringify(await w.text('.three .quiet', true)))
  await w.save('oscuro'); await whole('oscuro_entera')
  const usual = await count('.page *')

  await w.press('registros con algo pendiente'); check('a number leads to what it counts', await w.run('document.activeElement.textContent') === 'Qué declaran sus fuentes', await w.run('document.activeElement.textContent')); await w.save('pendiente')
  await w.run("document.querySelector('.panes .plot').focus()"); await w.key('ArrowRight'); const said1 = await w.text('.panes .readout'); await w.key('ArrowDown'); const said2 = await w.text('.panes .readout'); await w.key('End'); const said3 = await w.text('.panes .readout')
  const one = (c, l) => `${facts.collections[c].untrusted.name}, ${facts.licenses[l].untrusted.license}: ${facts.licenses[l].by_slot[c]} registros`
  check('the panes are read with the keyboard: the number, the collection and the licence, and down is the next collection', said1 === one(0, 0) && said2 === one(1, 0) && said3 === `Todas las colecciones, todas las licencias: ${facts.counted.records} registros`, JSON.stringify([said1, said2, said3])); await w.save('licencias')
  await w.press('Ver en texto', '.panes'); const plain = await w.text('.panes pre')
  check('the version in characters has the same numbers', facts.collections.every(c => { const row = plain.split('\n').find(l => l.startsWith(c.untrusted.name)); return JSON.stringify((row.slice(14).match(/\d+/g) ?? []).map(Number)) === JSON.stringify([...facts.licenses.map(l => l.by_slot[c.slot]), c.records]) }), plain)
  await w.press('Ver el dibujo', '.panes')

  await w.press('Comparar versiones'); const both = await w.text('.page')
  check('comparing versions shows both, one beside the other', facts.several.items[0].last.every(v => both.includes(v.declared_ref)), both.slice(0, 300))
  await w.press('Volver a Inicio'); await ready('dark'); await w.press('Ver en Evidencia'); await sleep(400)
  check('the declared reviews are where it says', (await w.text('.page')).includes(`${told.items.length} de ${told.records} versiones`)); await w.press('Volver a Inicio')
  await ready('dark'); await w.run("document.querySelector('.last').click()"); await sleep(600); check('going on opens that project', await w.text('h1') === 'Proyectos' && (await w.text('.page')).includes('Ejemplo inventado: revisar un informe')); await w.press('Inicio', 'nav'); await ready('dark')
  await w.press('Entrar al campus'); await sleep(300); check('the main button opens the campus', await w.text('h1') === 'Campus'); await w.press('Inicio', 'nav')
  await w.press('Tema claro'); await ready('light')
  check('the picture changes with the theme, and still has no word over it', await w.run("document.querySelector('.vista').dataset.painted") === 'light' && await behind() === 0, await behind())
  await w.save('claro'); await whole('claro_entera')
  for (const [name, width, height] of [['media', 1180, 760], ['estrecha', 860, 720], ['zoom_200', 800, 450], ['minima', 480, 640]]) { await w.size(width, height); await sleep(200); check(`${name}: it does not overflow sideways and no word is over the picture`, await w.wide() <= 0 && await behind() === 0, JSON.stringify([await w.wide(), await behind()])); await w.save(name) }
  await whole('estrecha_entera', 860); await w.press('Tema oscuro'); await ready('dark')
  await w.send('Emulation.setEmulatedMedia', { features: [{ name: 'forced-colors', value: 'active' }] }); await sleep(200); await whole('contraste_alto')
  check('with the colours of Windows no pane lets anything through', await w.run("['.figures', '.bay'].every(q => !/rgba|color\\(/.test(getComputedStyle(document.querySelector(q)).backgroundColor))"), await w.run("getComputedStyle(document.querySelector('.figures')).backgroundColor"))
  await w.send('Emulation.setEmulatedMedia', { features: [] })

  for (const [name, c] of Object.entries(CASES)) {
    await w.run(`window.__case = (op, d) => (op === 'home.summary' ? ${c.summary} : ${c.reviewed ?? (r => r)})(d); window.none = ${JSON.stringify(none)}; window.foreign = ${foreign}; 0`)
    await w.press('Inicio', 'nav'); await ready('dark')
    const said = await w.text('.page')
    check(`${name}: nothing is left without its word`, !/undefined|null|NaN|Infinity|\[object/.test(said) && await w.run("!document.querySelector('main img, main script, main a')"), said)
    check(`${name}: it does not overflow sideways`, await w.wide() <= 0, await w.wide())
    if (name === 'vacia') check('an empty library says how it starts and draws no chart', said.includes('Tu biblioteca está vacía') && said.includes('Traer capacidades') && await count('.chart, .dial, .figures') === 0)
    if (name === 'un_registro') check('one record is the whole turn and one pane', JSON.stringify([await turn(), only(await glass())]) === '[[1],[["1","1"],["1","1"]]]' && said.includes('registro en el catálogo') && said.includes('0 de 1 registro'), JSON.stringify([await turn(), said]))
    if (name === 'muchas_sin_contar_todo') {
      const p = await turn(); await w.save('parcial')
      check('what was not counted is said, with its denominator', said.includes('los primeros 400, no con todos') && said.includes('no se sabe cuántas capacidades distintas') && said.includes('Entre los 400 contados') && said.includes('275 de 400') && said.includes('Al menos 12 capacidades') && (await w.text('.last')).includes('Informe anual') && said.includes('Entre los primeros 400 registros, no entre todos'), said)
      check('the collections without a colour are one arc, and the arcs are still right', p.length === 5 && [180, 90, 45, 50, 35].every((n, i) => Math.abs(p[i] - n / 400) < 0.012), JSON.stringify(p))
    }
    if (name === 'proyectos_sin_leer') check('projects that cannot be read are not zero projects', said.includes('No se pudieron leer tus proyectos') && !said.includes('Aún no tienes'))
    if (name === 'un_millon') check('with a million records the page has the same elements and one line that says how many versions are not listed, and the total fits inside the dial', said.includes(`Y ${es(facts.several.places * 40000 - facts.several.items.length)} más.`) && await count('.page *') <= usual + 1 && await w.run("document.querySelector('.dial .big').getBBox().width") <= 148 && said.includes(es(facts.records * 40000)) && (await turn()).every((v, i) => Math.abs(v - parts[i]) < 0.003), JSON.stringify([usual, await count('.page *')]))
    if (name === 'revisiones_sin_leer') check('declared reviews that cannot be read are not zero reviews', (await w.text('.said')).includes('No se pudieron leer') && !/\d/.test(await w.text('.said')) && (await w.text('.kept')).includes(`0 de ${facts.counted.records} registros`), await w.text('.said'))
    if (name === 'revision_de_un_agente') check('a review of an agent alone counts as one version, and nobody says that a person made it', (await w.text('.said')).includes(`1 de ${told.records} versiones`) && (await w.text('.said')).includes('una persona o un agente') && !(await w.text('.said')).includes('personas') && (await w.text('.kept')).includes(`0 de ${facts.counted.records} registros`), await w.text('.said'))
    if (name === 'licencia_sin_leer') { const g = (await glass())[0][0]; check('a number that could not be read is not a zero', g.n === '?' && g.kind.includes('unknown') && (await w.text('.panes tbody td', true)).includes('no se pudo leer'), JSON.stringify(g)) }
    if (name === 'revisiones_ninguna') check('neither of the two takes the number of the other', (await w.text('.kept')).includes(`2 de ${facts.counted.records} registros`) && (await w.text('.said')).includes(`0 de ${told.records} versiones`) && (await w.text('.said')).includes('Nadie ha declarado ninguna') && (await w.text('.said')).includes('otras 3'), said)
    await whole(name)
  }
})
