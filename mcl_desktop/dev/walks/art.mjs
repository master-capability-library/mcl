// Every piece of art.ts and of room/: the drawings, the characters, the plants, the textures and the air at 160 combinations. Owner: art.
// It draws them in the page with the same modules as the window, over a small garden that exists only here. The photographs are the contact sheet.
const SHEET = async () => {
  const [T, art, air, fig, px, lamps] = await Promise.all(['/vendor/three.module.js', '/src/art.js', '/src/room/ambient.js', '/src/room/figures.js', '/src/room/pixels.js', '/src/room/art-lamps.js'].map(f => import(f)))
  const main = document.querySelector('main'), canvas = document.createElement('canvas'), gl = new T.WebGLRenderer({ canvas, preserveDrawingBuffer: true })
  gl.shadowMap.enabled = true
  gl.shadowMap.type = T.PCFShadowMap
  const flat = o => new T.MeshLambertMaterial(o), at = (o, x, y, z, s = 1) => { o.position.set(x, y, z); o.scale.setScalar(s); return o }
  const box = (w, h, d, x, y, z, m) => { const o = new T.Mesh(new T.BoxGeometry(w, h, d), m); o.castShadow = o.receiveShadow = true; return at(o, x, y + h / 2, z) }
  const ground = (w, d, x, y, z, m) => { const o = new T.Mesh(new T.PlaneGeometry(w, d), m); o.rotation.x = -Math.PI / 2; o.receiveShadow = true; return at(o, x, y, z) }
  const iso = (r, zoom, aspect) => { const c = new T.OrthographicCamera(-r * zoom * aspect, r * zoom * aspect, r * zoom, -r * zoom, 0.1, 6 * r); c.position.set(11, 10.2, 13.5).setLength(3 * r); c.lookAt(0, 0, 0); return c }
  const inside = aspect => { const c = new T.PerspectiveCamera(62, aspect, 0.1, 400); c.position.set(3, 3.4, 40); c.lookAt(-4, 4.4, 0); return c }
  const say = o => ({ season: 'summer', weather: 'clear', hour: 13, still: false, low: false, theme: 'dark', ...o })
  const garden = a => {
    const w = new T.Scene(), sky = air.ambient(w, { radius: 60, outside: true }), stone = flat({ map: px.stone(0xcfc8ba, [4, 2]) }), on = air.lampsAt(a) > 0.3, pane = new (on ? T.MeshBasicMaterial : T.MeshLambertMaterial)({ map: px.glass(a) })
    w.add(box(100, 3, 100, 0, -3, 0, flat({ color: 0x5a4b58 })), ground(100, 100, 0, 0.02, 0, flat({ map: px.grass(a, [9, 9]) })), ground(9, 100, 0, 0.06, 0, flat({ map: px.path(a, 0xb9b6a8, [1, 11]) })), ground(30, 22, 27, 0.08, 32, flat({ map: px.water(a, [2, 1.5]) })))
    for (const [x, z, wide, deep, tall, m] of [[-28, -20, 34, 22, 12, stone], [27, -24, 26, 18, 8, flat({ map: px.brick(0xa3766a, 0xc9b9a8, [6, 3]) })]]) {
      w.add(box(wide, tall, deep, x, 0, z, m), box(wide + 2, 1.4, deep + 2, x, tall, z, flat({ map: px.roof(a, 0x5d7f93, [8, 5]) })))
      for (let i = 0; i < 5; i++) w.add(at(new T.Mesh(new T.PlaneGeometry(2.8, 4), pane), x + (i - 2) * wide / 5.4, tall * 0.48, z + deep / 2 + 0.06))
    }
    ;[[-42, 20], [-32, 34], [-18, 18], [-14, 42], [42, 8], [12, -42], [12, 4], [14, 46]].forEach(([x, z], i) => w.add(at(fig.tree(a.season, i), x, 0, z, 2.3)))
    ;[[-7, 26], [7, 22], [-24, 30], [44, 20], [-7, 6]].forEach(([x, z], i) => w.add(at(fig.bush(a.season, i), x, 0, z, 2)))
    ;['librarian', 'reader', 'gardener', 'agent', 'cat', 'bird'].forEach((k, i) => w.add(at(fig.figure(k, i).group, [-3, 7, -13, 3, 1, -2][i], 0.1, [16, 28, 30, 18, 25, 31][i], 1.45)))
    for (const [x, z] of [[-6, 22], [6, 32], [-6, -4], [6, -4]]) { const l = lamps.lantern(); l.light(air.lampsAt(a)); w.add(at(l.group, x, 0, z, 1.6)) }
    sky.apply(a)
    for (let i = 0; i < 6; i++) sky.step(0.2)
    return { w, sky }
  }
  const draw = (world, camera, w, h) => { gl.setSize(w, h, false); gl.render(world, camera); const c = document.createElement('canvas'); c.width = w; c.height = h; c.getContext('2d').drawImage(canvas, 0, 0); return c }
  const show = (ground, ...nodes) => { const d = document.createElement('div'); d.style.cssText = `background:${ground};display:flex;flex-wrap:wrap;gap:0;line-height:0`; d.append(...nodes); const all = document.createElement('div'); all.append(document.createElement('h1'), d); all.firstChild.hidden = true; return all }
  const put = (...n) => { main.style.cssText = 'padding:0;max-width:none'; main.replaceChildren(...n); main.scrollTop = 0 }
  const parts = g => { const out = []; g.traverse(o => { if (o.isMesh) out.push(o) }); return out }, boxes = m => m.geometry.getAttribute('position').count / 24
  const S = ['spring', 'summer', 'autumn', 'winter'], W = ['clear', 'cloudy', 'rain', 'snow', 'fog'], NAMES = ['books', 'cat', 'letter', 'scale', 'map', 'lamp', 'plant', 'compass', 'key']
  window.__art = {
    drawings: () => NAMES.map(n => { const c = art.art(n), p = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, seen = new Set(); let full = 0; for (let i = 0; i < p.length; i += 4) if (p[i + 3]) { full++; seen.add(p[i] << 16 | p[i + 1] << 8 | p[i + 2]) } return { n, size: c.width + 'x' + c.height, hidden: c.ariaHidden, points: full / 9, colors: seen.size } }),
    ascii: () => ['shelf', 'cat', 'facade'].map(n => { const e = art.ascii(n), rows = e.textContent.split('\n'); return { tag: e.tagName, hidden: e.ariaHidden, rows: rows.length, wide: Math.max(...rows.map(r => r.length)) } }),
    figures: () => ['librarian', 'reader', 'gardener', 'agent', 'cat', 'bird'].map(k => { const f = fig.figure(k, 1), twin = fig.figure(k, 1), m = parts(f.group), moves = { calls: 1200, true: 0 }; for (let i = 0; i < moves.calls; i++) if (f.step(1 / 60)) moves.true++; const top = new T.Box3().setFromObject(f.group)
      return { k, meshes: m.length, boxes: m.reduce((n, x) => n + boxes(x), 0), moved: moves.true, shared: parts(twin.group).every((x, i) => x.geometry === m[i].geometry && x.material === m[i].material), low: top.min.y, high: top.max.y } }),
    plants: () => S.flatMap(s => [...[0, 1, 2, 3, 4, 5].map(i => fig.tree(s, i)), ...[0, 1, 2, 3].map(i => fig.bush(s, i))].map(g => ({ meshes: parts(g).length, boxes: boxes(parts(g)[0]), id: parts(g)[0].geometry.uuid }))),
    air: season => { const out = [], cam = iso(60, 0.62, 16 / 9)
      gl.shadowMap.enabled = false                              // a shadow map for each one would take most of the time and changes little of what is measured
      for (const weather of W) for (const [name, hour] of Object.entries(air.MOMENTS)) for (const theme of ['dark', 'light']) {
        const { w, sky } = garden(say({ season, weather, hour, theme })), c = draw(w, cam, 160, 90), p = c.getContext('2d').getImageData(40, 27, 80, 45).data, l = []      // only the garden: the sky could hide a black one
        for (let i = 0; i < p.length; i += 4) l.push(p[i] * 0.3 + p[i + 1] * 0.59 + p[i + 2] * 0.11)
        l.sort((a, b) => a - b); sky.dispose()
        out.push({ name: [season, weather, name, theme].join(' '), season, weather, when: name, theme, middle: l[l.length >> 1], spread: l[Math.floor(l.length * 0.95)] - l[Math.floor(l.length * 0.05)] })
      }
      gl.shadowMap.enabled = true
      return out },
    steps: () => { const count = (a, outside = true) => { const w = new T.Scene(), sky = air.ambient(w, { radius: 60, outside }); sky.apply(say(a)); const many = parts(w).filter(m => m.isInstancedMesh), before = many.map(m => m.instanceMatrix.version); let n = 0; for (let i = 0; i < 600; i++) if (sky.step(1 / 60)) n++
      const same = many.every((m, i) => m.instanceMatrix.version === before[i]), pieces = many.reduce((q, m) => q + (m.visible ? m.count : 0), 0), fog = !!w.fog; sky.dispose(); return { jumps: n / 10, pieces, same, fog, left: w.children.length } }
      return { rain: count({ weather: 'rain' }), snow: count({ weather: 'snow' }), fog: count({ weather: 'fog' }), petals: count({ season: 'spring' }), noon: count({}), still: count({ weather: 'rain', still: true }), low: count({ weather: 'rain', low: true }), room: count({ weather: 'rain' }, false) } },
    cost: () => { const { w, sky } = garden(say({ weather: 'rain' })); draw(w, iso(60, 0.62, 16 / 9), 800, 450); const r = gl.info.render; sky.dispose(); return { draws: r.calls, triangles: r.triangles } },
    sheet: which => { const words = (e, ink) => { e.style.cssText = `font:12px/1.15 "Cascadia Mono",Consolas,monospace;color:${ink};margin:20px 40px`; return e }
      if (which === 'drawings') put(...[['#18262e', '#a4b4b9'], ['#ffffff', '#4a5c64']].map(([g, ink]) => show(g, ...NAMES.map(n => { const c = art.art(n, 4); c.style.margin = '14px 15px'; return c }), ...['shelf', 'cat', 'facade'].map(n => words(art.ascii(n), ink)))))
      if (which === 'people') { const w = new T.Scene(), sky = air.ambient(w, { radius: 9, outside: false }), c = new T.PerspectiveCamera(24, 2, 0.1, 100); sky.apply(say({})); c.position.set(0, 6, 13); c.lookAt(0, 0.55, 0); w.add(ground(60, 60, 0, 0, 0, flat({ map: px.path(say({}), 0x8a969b, [9, 9]) })))
        ;['librarian', 'reader', 'gardener', 'agent', 'cat', 'bird'].forEach((k, i) => [0, 1, 2].forEach(v => { const g = at(fig.figure(k, v).group, (i - 2.5) * 1.9, 0, (v - 1) * 2.1, 1); g.rotation.y = 0.3; w.add(g) })); put(show('#000', draw(w, c, 1600, 800))) }
      if (which === 'seasons') put(show('#000', ...S.flatMap((season, i) => W.map((weather, k) => draw(garden(say({ season, weather, hour: Object.values(air.MOMENTS)[(i + k) % 4] })).w, iso(60, 0.62, 16 / 9), 320, 180)))))
      if (which === 'dusk') put(show('#000', draw(garden(say({ season: 'spring', hour: 18 })).w, iso(60, 0.6, 16 / 9), 1600, 900)))
      if (which === 'night') put(show('#000', draw(garden(say({ season: 'autumn', weather: 'rain', hour: 22 })).w, inside(16 / 9), 1600, 900)))
      if (which === 'window') put(show('#18262e', ...S.flatMap((season, i) => W.map((weather, k) => { const { data, width: w, height: h } = px.outlook(say({ season, weather, hour: Object.values(air.MOMENTS)[(i + k) % 4] })).image, c = document.createElement('canvas'), g = c.getContext('2d'); c.width = w; c.height = h; c.style.cssText = 'width:224px;height:200px;image-rendering:pixelated;margin:6px 48px'
        const im = g.createImageData(w, h); for (let y = 0; y < h; y++) im.data.set(data.subarray((h - 1 - y) * w * 4, (h - y) * w * 4), y * w * 4); g.putImageData(im, 0, 0); return c }))))
    },
  }
  document.querySelectorAll('body > :not(main):not(script)').forEach(e => { e.hidden = true; e.style.display = 'none' })
  return true
}

export default ({ window, check, note, sleep }) => window({}, async w => {
  await w.run(`(${SHEET})()`)
  const ask = what => w.run(`__art.${what}`), most = (list, f) => list.reduce((a, b) => f(b) > f(a) ? b : a), least = (list, f) => most(list, x => -f(x))
  const drawings = await ask('drawings()'), ascii = await ask('ascii()')
  check('the nine drawings have the same size, are hidden from a screen reader and use a short palette', drawings.length === 9 && drawings.every(d => d.size === '108x90' && d.hidden === 'true' && d.points > 300 && d.colors <= 20), JSON.stringify(drawings))
  check('the pieces of letters are hidden from a screen reader and fit in 52 columns', ascii.every(a => a.tag === 'PRE' && a.hidden === 'true' && a.wide <= 52), JSON.stringify(ascii))
  const figures = await ask('figures()'), plants = await ask('plants()')
  check('each character has fewer than 25 boxes, stands on the ground and shares its geometry with its twin', figures.every(f => f.shared && f.low > -0.03 && f.high < 1.8 && f.boxes < 25), JSON.stringify(figures))
  check('a character moves, and most of the time it asks for nothing', figures.every(f => f.moved > 5 && f.moved < 200), JSON.stringify(figures.map(f => [f.k, f.moved])))
  check('a plant is one mesh, and no two plants are equal', plants.every(p => p.meshes === 1) && new Set(plants.map(p => p.id)).size === plants.length, plants.length)
  const steps = await ask('steps()')
  check('what falls moves in jumps, with fewer than 600 pieces and without writing its places again', ['rain', 'snow', 'fog', 'petals'].every(k => steps[k].jumps > 8 && steps[k].jumps <= 25 && steps[k].pieces > 0 && steps[k].pieces < 600 && steps[k].same), JSON.stringify(steps))
  check('nothing moves when it is still, in low load, inside or at a summer noon', ['still', 'low', 'room', 'noon'].every(k => steps[k].jumps === 0) && steps.low.pieces < steps.rain.pieces / 2 && steps.room.pieces === 0 && !steps.room.fog, JSON.stringify(steps))
  check('it leaves nothing behind in the world', Object.values(steps).every(s => s.left === 0))
  const air = []
  for (const season of ['spring', 'summer', 'autumn', 'winter']) air.push(...await ask(`air('${season}')`))
  const dark = least(air, a => a.middle), poor = least(air, a => a.spread), of = when => air.filter(a => a.when === when).reduce((n, a) => n + a.middle, 0) / 40
  note('air', { combinations: air.length, darkest: dark, flattest: poor, middle_by_hour: Object.fromEntries(['dawn', 'day', 'dusk', 'night'].map(k => [k, Math.round(of(k))])) })
  check('the 160 combinations can be read: none is black, none is flat', air.length === 160 && dark.middle > 55 && poor.spread > 45, JSON.stringify([dark, poor]))
  check('night is the darkest hour and day the lightest', of('night') < of('dusk') && of('dusk') < of('day') && of('dawn') < of('day'))
  note('garden_cost', await ask('cost()'))
  for (const [sheet, file] of [['drawings', 'dibujos'], ['people', 'personajes'], ['seasons', 'estaciones_y_climas'], ['dusk', 'atardecer'], ['night', 'noche_de_lluvia'], ['window', 'ventana']]) { await ask(`sheet('${sheet}')`); await sleep(150); await w.save(file) }
})
