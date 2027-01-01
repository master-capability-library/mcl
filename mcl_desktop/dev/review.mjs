// Walks through the window with the real bridge, the real room and failures caused on purpose:
//     node mcl_desktop/dev/review.mjs <new folder> [walk ...]          the walks are the files of dev/walks; without a name, all of them
//
// It leaves photographs and review.json there. The photographs are of the page inside Edge without a window: they are not of a Tauri window.
// A walk is a module whose default export is async ({ window, check, note }) => {}. window(options, async w => {...}, folders) opens one
// (options and w: edge_host.mjs), takes a photograph if something breaks and closes it; `folders` is how many folders of the bridge may stay.
import { existsSync, mkdirSync, readdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { open, sleep } from './edge_host.mjs'

const WALKS = join(dirname(fileURLToPath(import.meta.url)), 'walks'), [out, ...asked] = process.argv.slice(2), results = [], notes = {}
if (!out || existsSync(out)) { console.error('review: give the name of a folder that does not exist'); process.exit(2) }
mkdirSync(out, { recursive: true })
const names = asked.length ? asked : readdirSync(WALKS).filter(n => n.endsWith('.mjs')).map(n => n.slice(0, -4)), started = Date.now()

await Promise.all(names.map(async name => {                      // at the same time: edge_host.mjs gives the turns
  const check = (what, ok, seen = '') => { results.push({ walk: name, name: what, ok: !!ok, seen }); console.log(ok ? 'ok  ' : 'FAIL', `${name}: ${what}`, ok ? '' : seen) }
  const window = async (options, work, folders = 0) => {
    const w = await open(options)
    w.save = async file => { await sleep(120); writeFileSync(join(out, `${name}_${file}.png`), await w.photo()) }
    w.room = async () => { await w.until("document.querySelector('.stage')?.dataset.state === 'ready'"); await sleep(350) }
    w.wide = () => w.run('document.documentElement.scrollWidth - innerWidth')
    try {
      notes.engine ??= await w.version()
      await w.size(options.width ?? 1600, options.height ?? 900)
      await w.load()
      await work(w)
      check('no request left the program', w.outside.length === 0, w.outside.join(' '))
      const wrong = options.expected ? [] : w.problems.filter(p => !p.includes('404'))
      check('the page had no error of its own', wrong.length === 0, wrong.join(' | '))
    } catch (e) { check('the walk ended', false, [e.message ?? JSON.stringify(e), ...w.bridge.falls].join(' | ')); await w.save('error').catch(() => {}) } finally { const left = await w.close(); check('the bridge left no folder that was not expected', left === folders, left) }
  }
  try { await (await import(pathToFileURL(join(WALKS, name + '.mjs')).href)).default({ window, check, note: (k, v) => { notes[k] = v }, sleep }) } catch (e) { check('the walk could start', false, e.message ?? JSON.stringify(e)) }
}))
notes.seconds = Math.round((Date.now() - started) / 1000)
notes.what = 'Edge without a window, software rendering (SwiftShader), real bridge over synthetic data. Not a Tauri window; not a performance measure.'
writeFileSync(join(out, 'review.json'), JSON.stringify({ notes, passed: results.filter(r => r.ok).length, total: results.length, results }, null, 1))
console.log(`${results.filter(r => r.ok).length} of ${results.length}`, JSON.stringify(notes))
process.exit(results.every(r => r.ok) ? 0 : 1)
