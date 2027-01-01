// Prepares build/desktop (outside of the sources, never versioned) from the sources, without the network and without running npm:
//     node mcl_desktop/web/build.mjs [three-0.187.0.tgz] [--mine views/home.ts,css/home.css]
//
//   MCL_WEB_OUT   another folder for the result, which is emptied first
//   --mine        only what begins with one of these names is read from the disk and the rest from the last commit, so that what somebody
//                 else is writing at the same time does not get in. Names are counted from src/ for TypeScript and from web/ for the others.
//
//   - TypeScript: Node takes the types off (module.stripTypeScriptTypes). That is not a type check: none is done here.
//   - Three.js: three files of the official package, which has to be on the computer already. The whole package has to have the digest that
//     the npm registry publishes (docs/benchmark/MANIFEST_H3.md, 1.2) and each file its own; if not, nothing is written.
//   - the icon of the program, drawn here point by point.
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'
import { dirname, join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'

const HERE = dirname(fileURLToPath(import.meta.url)), OUT = process.env.MCL_WEB_OUT || join(HERE, '..', '..', 'build', 'desktop')
const PACKAGE = 'Qiu7R+Cmh8CstZsY1uJOSWnVlfo7ZtNLV7mF8Jltk3LB3AtDu9cRZlcnRKkAk8Y4z6KKw35z7Y7Urd7jWY8etA=='
const FILES = {
  'package/build/three.module.js': ['three.module.js', '104f56145899722094556490d787aae0617cc2fc3382f31df02d724ea1aee341'],
  'package/build/three.core.js': ['three.core.js', '613e370f76638fdef83926642bf256dc9615684922de1ce1f63a8583e5d78578'],
  'package/LICENSE': ['three.LICENSE.txt', '8b378ebe60e2fe500158cb0ac71cb5e8b7d92953c2abcc63a0eb90499653b5bc'],
}
const hash = (name, data, form) => createHash(name).update(data).digest(form)
const stop = why => { console.error('build: ' + why); process.exit(1) }

function inCache() {
  const hex = Buffer.from(PACKAGE, 'base64').toString('hex')
  return join(process.env.LOCALAPPDATA ?? '', 'npm-cache', '_cacache', 'content-v2', 'sha512', hex.slice(0, 2), hex.slice(2, 4), hex.slice(4))
}

function three(path) {
  if (!existsSync(path)) stop('the package three 0.187.0 is not on this computer; give its .tgz as the argument')
  const data = readFileSync(path)
  if (hash('sha512', data, 'base64') !== PACKAGE) stop('the package of three is not the one that the registry publishes')
  const tar = gunzipSync(data), found = {}
  for (let at = 0; at + 512 <= tar.length && tar[at];) {
    const field = (from, size) => tar.toString('utf8', at + from, at + from + size).split('\0')[0]
    const size = parseInt(field(124, 12), 8), name = field(0, 100), wanted = FILES[name]
    if (wanted) {
      const file = tar.subarray(at + 512, at + 512 + size)
      if (hash('sha256', file, 'hex') !== wanted[1]) stop('a file of three is not the expected one')
      found[wanted[0]] = file
    }
    at += 512 + Math.ceil(size / 512) * 512
  }
  if (Object.keys(found).length !== Object.keys(FILES).length) stop('a file of three is missing')
  return found
}

function put(name, data) { const path = join(OUT, name); mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, data) }

function icon() {                                               // three spines on a shelf, 32 x 32, as an ICO with one bitmap
  const size = 32, px = Buffer.alloc(size * size * 4), set = (x, y, hex) => px.writeUInt32LE((0xff000000 | hex) >>> 0, ((size - 1 - y) * size + x) * 4)
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) set(x, y, 0x18262e)
  const block = (x0, y0, w, h, c) => { for (let y = y0; y < y0 + h; y++) for (let x = x0; x < x0 + w; x++) set(x, y, c) }
  for (const [x, y, c] of [[5, 7, 0x3a98ce], [13, 4, 0x7baa45], [21, 9, 0xa55d96]]) { block(x, y, 6, 26 - y, c); block(x + 1, y + 4, 4, 8, 0xefe8d6) }
  block(3, 26, 26, 3, 0x8d7a80)
  const head = Buffer.alloc(62), mask = Buffer.alloc(size * 4)
  head.writeUInt16LE(1, 2); head.writeUInt16LE(1, 4); head[6] = head[7] = size; head.writeUInt16LE(1, 10); head.writeUInt16LE(32, 12)
  head.writeUInt32LE(40 + px.length + mask.length, 14); head.writeUInt32LE(22, 18)
  head.writeUInt32LE(40, 22); head.writeInt32LE(size, 26); head.writeInt32LE(size * 2, 30); head.writeUInt16LE(1, 34); head.writeUInt16LE(32, 36)
  return Buffer.concat([head, px, mask])
}

process.removeAllListeners('warning')                           // the notice that stripTypeScriptTypes is experimental: said above
process.on('warning', w => { if (w.name !== 'ExperimentalWarning') console.error(String(w)) })
const words = process.argv.slice(2), at = words.indexOf('--mine'), mine = at < 0 ? null : words.splice(at, 2)[1].split(',')
const git = (...args) => execFileSync('git', args, { cwd: HERE, maxBuffer: 1 << 26 })
const own = name => !mine || mine.some(m => name.startsWith(m) || name.startsWith('src/' + m))
const here = readdirSync(HERE, { recursive: true, withFileTypes: true }).filter(e => e.isFile()).map(e => relative(HERE, join(e.parentPath, e.name)).split(sep).join('/'))
const names = [...new Set([...here.filter(own), ...(mine ? git('ls-tree', '-r', '--name-only', 'HEAD', '.').toString().trim().split('\n').filter(n => !own(n)) : [])])].filter(n => n === 'index.html' || /^css\/.+\.css$|^src\/.+\.ts$/.test(n))
const read = name => own(name) ? readFileSync(join(HERE, name)) : git('show', 'HEAD:./' + name)

const vendor = three(words[0] ?? inCache()), made = names.map(name => {
  if (!name.endsWith('.ts')) return [name, read(name)]
  try { return [name.replace(/\.ts$/, '.js'), stripTypeScriptTypes(read(name).toString('utf8'))] } catch (e) { stop(`${name}: ${e.message}`) }
})
rmSync(OUT, { recursive: true, force: true })
for (const [name, data] of Object.entries(vendor)) put(join('vendor', name), data)
for (const [name, data] of made) put(name, data)
put('icon.ico', icon())                                         // for the page and for the program
console.log(`build: ${made.filter(([n]) => n.endsWith('.js')).length} modules, three 0.187.0 verified, ${relative(process.cwd(), OUT)}`)
