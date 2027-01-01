// Checks the types of the interface with a TypeScript that is already on this computer (the one of Visual Studio Code):
//     node mcl_desktop/dev/types.mjs [path of typescript.js] [only this beginning of a file name]
// It writes nothing. TypeScript is a tool of the author: it is not a dependency and does not travel with MCL.
import { existsSync, readdirSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', 'web')
function installed() {
  const code = join(process.env.LOCALAPPDATA ?? '', 'Programs', 'Microsoft VS Code'), inside = ['resources', 'app', 'extensions', 'node_modules', 'typescript', 'lib', 'typescript.js']
  return [code, ...(existsSync(code) ? readdirSync(code).map(d => join(code, d)) : [])].map(d => join(d, ...inside)).find(existsSync)
}
const given = process.argv.slice(2), path = given[0]?.endsWith('.js') ? given.shift() : installed(), only = given[0] ?? ''
if (!path) { console.error('types: there is no TypeScript on this computer; give the path of typescript.js'); process.exit(2) }
const ts = createRequire(import.meta.url)(path)
const files = readdirSync(join(WEB, 'src'), { recursive: true, withFileTypes: true }).filter(e => e.isFile() && e.name.endsWith('.ts')).map(e => join(e.parentPath, e.name))
const program = ts.createProgram(files, { strict: true, noEmit: true, target: ts.ScriptTarget.ES2023, module: ts.ModuleKind.ES2022, moduleResolution: ts.ModuleResolutionKind.Bundler,
  lib: ['lib.es2023.d.ts', 'lib.dom.d.ts', 'lib.dom.iterable.d.ts'], types: [], skipLibCheck: true, erasableSyntaxOnly: true, noImplicitAny: true })
const three = /three\.module\.js/, found = ts.getPreEmitDiagnostics(program).map(d => ({ d, text: ts.flattenDiagnosticMessageText(d.messageText, ' '), name: d.file ? relative(join(WEB, 'src'), d.file.fileName).replaceAll('\\', '/') : '' }))
  .filter(x => !three.test(x.text) && x.name.startsWith(only))   // Three.js travels without its types
for (const { d, text, name } of found) console.log(`${name}:${d.file ? d.file.getLineAndCharacterOfPosition(d.start).line + 1 : 0}: ${text}`)
console.log(`types: TypeScript ${ts.version}, ${files.length} files, ${found.length} errors`)
process.exit(found.length ? 1 : 0)
