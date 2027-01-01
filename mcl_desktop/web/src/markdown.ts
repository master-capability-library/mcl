// Markdown that somebody else wrote, as elements of this page. Owner: explore.
//
// Nothing of it is active. A link is its words and its address, which cannot be pressed; an image is its description; HTML is shown as the
// text that it is; characters that no screen shows get a mark. No program or address of the text is ever used.
//
// The work grows with the length of the text and not faster: a line is read once for each level that holds it, and there are at most DEEP;
// inside a paragraph, what closes each mark is found with one walk, or within a fixed distance. What goes over a limit is not left out: it
// is shown as plain text, and `plain` says so.
import { h, type Child } from './dom.js'

// As the tables of ui.ts: one that does not fit is a stop of the keyboard, to move it with the arrows. One that fits is not.
const wide = new ResizeObserver(all => {
  for (const { target: t } of all) {
    const more = t.scrollWidth > t.clientWidth + 1
    for (const [name, value] of [['tabindex', '0'], ['role', 'group'], ['aria-label', t.firstElementChild!.getAttribute('aria-label')!]]) more ? t.setAttribute(name, value) : t.removeAttribute(name)
  }
})
/** The box of a table that has its `aria-label`. */
export function sideways(table: HTMLElement, cls = 'table'): HTMLElement {
  const box = h('div', { class: cls }, table)
  wide.observe(box)
  return box
}

const DEEP = 8, PIECES = 6000, LONG = 200000, ADDRESS = 1000, COLUMNS = 20
const HIDDEN = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b\u200e\u200f\u2028-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ufff9-\ufffb\u{e0000}-\u{e0fff}]+|[\u200c\u200d\ufe00-\ufe0f]{3,}/gu
const WORD = /[\p{L}\p{N}]/u, PUNCTUATION = /[!-/:-@[-`{-~]/

export interface Heading { level: number; text: string; node: HTMLElement }
export interface Reading { node: HTMLElement; headings: Heading[]; plain: boolean }

const spaces = (l: string) => { let n = 0; while (l[n] === ' ') n++; return n }
const blank = (l: string) => !l.trim()
const quoted = (l: string) => /^ {0,3}>/.test(l)
const fence = (l: string) => /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(l)
const title = (l: string) => /^ {0,3}(#{1,6})(?:[ \t]|$)/.exec(l)
const markup = (l: string) => /^ {0,3}<(?:[A-Za-z][\w-]*(?:[\s/>]|$)|\/[A-Za-z]|!|\?)/.test(l)

/** A line of three or more equal marks: --- *** ___ */
function rule(l: string): boolean {
  const mark = l.trim()[0]
  if (!mark || !'-*_'.includes(mark) || spaces(l) > 3) return false
  let n = 0
  for (const c of l) if (c === mark) n++; else if (c !== ' ' && c !== '\t') return false
  return n > 2
}
/** Where an item of a list starts: its kind, its number, and how much the lines that belong to it are moved to the right. */
function item(l: string): { kind: string; number: string; width: number } | null {
  const m = /^( {0,3})([-*+]|(\d{1,9})[.)])([ \t]+|$)/.exec(l)
  if (!m || rule(l)) return null
  const lead = m[1].length + m[2].length
  return { kind: m[2].slice(-1), number: m[3] ?? '', width: lead + (m[4].length && m[4].length < 5 && m[0].length < l.length ? m[4].length : 1) }
}
/** Something that ends the paragraph before it. A number starts a list there only if it is a 1: "in\n2024. it was" is a sentence. */
function starts(l: string): boolean {
  const f = fence(l), i = item(l)
  return !!title(l) || quoted(l) || rule(l) || (!!f && !(f[1][0] === '`' && f[2].includes('`'))) || (!!i && (!i.number || i.number === '1') && i.width < l.length)
}
function cells(l: string): string[] {
  const out: string[] = []
  let from = 0
  for (let i = 0; i < l.length; i++) if (l[i] === '\\') i++; else if (l[i] === '|') { out.push(l.slice(from, i)); from = i + 1 }
  out.push(l.slice(from))
  if (blank(out[0])) out.shift()
  if (out.length && blank(out[out.length - 1])) out.pop()
  return out.map(c => c.trim().replaceAll('\\|', '|'))
}
const divides = (l: string | undefined) => !!l && l.includes('-') && l.includes('|') && cells(l).every(c => /^:?-+:?$/.test(c))

/** The children one by one: a list that somebody else made long never becomes the arguments of a call. Texts that touch become one. */
function put<T extends HTMLElement>(el: T, children: Child[]): T {
  let text = ''
  for (const c of children) if (typeof c === 'string') text += c; else if (c) { if (text) el.append(text); text = ''; el.append(c) }
  if (text) el.append(text)
  return el
}

/** For each run of ` that opens code, where the run that closes it starts. */
function closing(t: string): Map<number, number> {
  const out = new Map<number, number>(), next = new Map<number, number>()
  for (const m of [...t.matchAll(/`+/g)].reverse()) {
    const at = next.get(m[0].length)
    if (at !== undefined) out.set(m.index, at)
    next.set(m[0].length, m.index)
  }
  return out
}
/** For each [ its ]. What is code, or has a \ before, does not count. */
function brackets(t: string, code: Map<number, number>): Map<number, number> {
  const out = new Map<number, number>(), open: number[] = []
  for (let i = 0; i < t.length; i++) {
    if (t[i] === '\\') i++
    else if (t[i] === '`') { let n = 1; while (t[i + n] === '`') n++; i = (code.get(i) ?? i) + n - 1 }
    else if (t[i] === '[') open.push(i)
    else if (t[i] === ']' && open.length) out.set(open.pop()!, i)
  }
  return out
}
/** What is in the parentheses of a link, from `i`: the address, its title and where it ends. */
function address(t: string, i: number): { url: string; title: string; end: number } | null {
  const skip = () => { const most = i + 20; while (i < most && (t[i] === ' ' || t[i] === '\n')) i++ }
  skip()
  const angle = t[i] === '<', from = angle ? ++i : i
  let nest = 0
  for (; i < t.length && i - from <= ADDRESS; i++) {
    const c = t[i]
    if (angle ? c === '>' || c === '<' || c === '\n' : c === ' ' || c === '\n' || (c === ')' && !nest)) break
    if (c === '(' && ++nest > 4) return null
    if (c === ')') nest--
  }
  const url = t.slice(from, i)
  if (angle && t[i++] !== '>') return null
  skip()
  let title = ''
  if (t[i] === '"' || t[i] === "'") {
    const end = t.slice(i + 1, i + 302).indexOf(t[i])
    if (end < 0) return null
    title = t.slice(i + 1, i + 1 + end)
    i += end + 2
    skip()
  }
  return t[i] === ')' ? { url, title, end: i + 1 } : null
}

export function markdown(source: string): Reading {
  const headings: Heading[] = [], node = h('div', { class: 'md' })
  let left = PIECES, plain = false
  const spend = (n = 1) => (left -= n) > 0

  /** Text with a mark where there is something that a screen does not show. */
  function words(t: string): Child[] {
    const out: Child[] = []
    let from = 0
    for (const m of t.matchAll(HIDDEN)) {
      const n = [...m[0]].length
      out.push(t.slice(from, m.index), spend() ? h('span', { class: 'hidden' }, n === 1 ? 'carácter invisible' : `${n} caracteres invisibles`) : '\ufffd')
      from = m.index + m[0].length
    }
    out.push(t.slice(from))
    return out
  }
  const raw = (t: string, cls: string, name: string) => put(h('pre', { class: cls, tabindex: '0', role: 'group', 'aria-label': name }), words(t))

  function inline(t: string, deep = 0): Child[] {
    const out: Child[] = [], open: { char: string; size: number; at: number }[] = [], code = closing(t), pair = deep < 3 ? brackets(t, code) : new Map<number, number>()
    let from = 0, i = 0, literal = -1                          // literal: a sign that had a \ before it
    const add = (list: Child[]) => { for (const c of list) out.push(c) }
    const flush = () => { if (i > from) add(words(t.slice(from, i))) }
    const skip = (to: number) => { i = from = to }
    while (i < t.length) {
      const c = t[i]
      if (left <= 0) { plain = true; break }
      if (c === '\\' && PUNCTUATION.test(t[i + 1] ?? '')) { flush(); from = literal = i + 1; i += 2 }
      else if (c === '\n') {
        const slash = t[i - 1] === '\\' && i - 1 > literal && i > from
        if ((slash || (t[i - 1] === ' ' && t[i - 2] === ' ')) && spend()) { if (slash) i--; flush(); if (slash) i++; out.push(h('br')); from = i + 1 }
        i++
      } else if (c === '`') {
        let n = 1
        while (t[i + n] === '`') n++
        const end = code.get(i)
        if (end === undefined || !spend()) { i += n; continue }
        flush()
        const inside = t.slice(i + n, end), padded = inside.length > 2 && inside.startsWith(' ') && inside.endsWith(' ')
        out.push(put(h('code'), words(padded ? inside.slice(1, -1) : inside)))
        skip(end + n)
      } else if (c === '[' || (c === '!' && t[i + 1] === '[')) {
        const at = c === '!' ? i + 1 : i, end = pair.get(at), to = end !== undefined && t[end + 1] === '(' ? address(t, end + 2) : null
        if (!to || !spend(2)) { i = at + 1; continue }
        flush()
        const inside = t.slice(at + 1, end), more = to.title ? words(` («${to.title}»)`) : []
        if (c === '!') out.push(put(h('span', { class: 'image' }), ['Imagen: ', ...words(inside || 'sin descripción'), ...more]))
        else out.push(put(h('span', { class: 'link' }), [...(inside && inside !== to.url ? [...inline(inside, deep + 1), ' '] : []), put(h('code', { class: 'address' }), words(to.url || 'sin dirección')), ...more]))
        skip(to.end)
      } else if (c === '<') {
        const tag = /<(?:[A-Za-z/!?])[^<>]*>/y
        tag.lastIndex = i
        const m = tag.exec(t)
        if (!m || !spend()) { i++; continue }
        flush()
        const link = /^<([A-Za-z][A-Za-z0-9+.-]+:[^\s]*)>$/.exec(m[0])
        out.push(put(h('code', { class: link ? 'address' : 'tag' }), words(link ? link[1] : m[0])))
        skip(i + m[0].length)
      } else if (c === '*' || c === '_' || c === '~') {
        let n = 1
        while (t[i + n] === c) n++
        const before = t[i - 1] ?? ' ', after = t[i + n] ?? ' '
        let opens = !/\s/.test(after) && n < 4, closes = !/\s/.test(before) && n < 4
        if (c === '_') { opens &&= !WORD.test(before); closes &&= !WORD.test(after) }
        if (c === '~' && n !== 2) opens = closes = false
        if (!opens && !closes) { i += n; continue }
        flush()
        const end = i + n
        while (closes && n && open.length) {
          let k = open.findLastIndex(o => o.char === c && o.size === n)
          if (k < 0) k = open.findLastIndex(o => o.char === c && (c !== '~'))
          if (k < 0 || !spend()) break
          const o = open[k], size = Math.min(o.size, n), inside = out.splice(o.at + 1), kind = c === '~' ? 'del' : size === 1 ? 'em' : 'strong'
          open.length = k
          if (o.size > size) { o.size -= size; out[o.at] = c.repeat(o.size); open.push(o) } else out.length = o.at
          const made = put(h(kind), inside)
          out.push(size === 3 ? h('em', {}, made) : made)
          n -= size
        }
        if (n && opens && spend()) {
          const old = open.findIndex(o => o.char === c && o.size === n)
          if (old >= 0) open.splice(old, 1)                     // what it opened never closed: it stays as the text that it is
          open.push({ char: c, size: n, at: out.length })
        }
        if (n) out.push(c.repeat(n))
        skip(end)
      } else i++
    }
    i = t.length
    flush()
    return out
  }

  function table(lines: string[], i: number, out: HTMLElement[]): number {
    const heads = cells(lines[i]), rows: HTMLElement[] = []
    let j = i + 2
    for (; j < lines.length && !blank(lines[j]) && !starts(lines[j]) && spend(heads.length + 1); j++) {
      const row = cells(lines[j])
      if (row.length > heads.length) row.push(row.splice(heads.length - 1).join(' | '))        // nothing of a longer row is left out
      rows.push(h('tr', {}, ...heads.map((_, k) => put(h('td'), inline(row[k] ?? '')))))
    }
    out.push(sideways(h('table', { 'aria-label': 'Tabla de su autor' }, h('thead', {}, h('tr', {}, ...heads.map(t => put(h('th', { scope: 'col' }), inline(t))))), put(h('tbody'), rows))))
    return j
  }

  function list(lines: string[], i: number, deep: number, out: HTMLElement[]): number {
    const first = item(lines[i])!, items: HTMLElement[] = []
    let loose = false
    for (let at = item(lines[i]); at && at.kind === first.kind && spend(); at = i < lines.length ? item(lines[i]) : null) {
      const own = [lines[i].slice(at.width)]
      let gap = false
      for (i++; i < lines.length; i++) {
        const l = lines[i]
        if (blank(l)) { gap = true; own.push(''); continue }
        if (spaces(l) >= at.width) { if (gap) loose = true; own.push(l.slice(at.width)) }
        else if (!gap && !starts(l) && !item(l)) own.push(l.trimStart())
        else break
        gap = false
      }
      if (gap && i < lines.length && item(lines[i])?.kind === first.kind) loose = true
      items.push(put(h('li', !items.length && at.number && Number(at.number) !== 1 ? { value: String(Number(at.number)) } : {}), blocks(own, deep + 1)))
    }
    out.push(put(h(first.number ? 'ol' : 'ul', loose ? { class: 'loose' } : {}), items))
    return i
  }

  function blocks(lines: string[], deep: number): HTMLElement[] {
    const out: HTMLElement[] = []
    for (let i = 0; i < lines.length;) {
      const l = lines[i]
      if (blank(l)) { i++; continue }
      if (deep > DEEP || !spend()) { plain = true; out.push(raw(lines.slice(i).join('\n'), 'rest', 'Texto sin formato')); break }
      const f = fence(l), t = title(l)
      if (f && !(f[1][0] === '`' && f[2].includes('`'))) {
        const move = spaces(l), own: string[] = [], language = f[2].trim().split(/\s/)[0].slice(0, 30)
        for (i++; i < lines.length; i++) {
          const end = fence(lines[i])
          if (end && end[1][0] === f[1][0] && end[1].length >= f[1].length && blank(end[2])) { i++; break }
          own.push(lines[i].slice(Math.min(move, spaces(lines[i]))))
        }
        out.push(h('div', { class: 'code' }, language && put(h('p', { class: 'language' }), words(language)), raw(own.join('\n'), '', 'Código')))
      } else if (t) {
        const text = l.slice(t[0].length).trim()
        let e = text.length
        while (text[e - 1] === '#') e--
        out.push(heading(t[1].length, !e || text[e - 1] === ' ' ? text.slice(0, e).trimEnd() : text))
        i++
      } else if (rule(l)) { out.push(h('hr')); i++ }
      else if (quoted(l)) {
        const own: string[] = []
        for (; i < lines.length && quoted(lines[i]); i++) own.push(lines[i].trimStart().replace(/^> ?/, ''))
        out.push(put(h('blockquote'), blocks(own, deep + 1)))
      } else if (item(l)) i = list(lines, i, deep, out)
      else if (spaces(l) > 3) {
        const own: string[] = []
        for (; i < lines.length && (blank(lines[i]) || spaces(lines[i]) > 3); i++) own.push(lines[i].slice(4))
        while (blank(own[own.length - 1])) own.pop()
        out.push(h('div', { class: 'code' }, raw(own.join('\n'), '', 'Código')))
      } else if (markup(l)) {
        const own: string[] = []
        for (; i < lines.length && !blank(lines[i]); i++) own.push(lines[i])
        out.push(put(h('p', { class: 'html' }), words(own.join('\n'))))
      } else if (l.includes('|') && divides(lines[i + 1]) && cells(l).length === cells(lines[i + 1]).length && cells(l).length <= COLUMNS) i = table(lines, i, out)
      else {
        const own = [l.trimStart()]
        let level = 0
        for (i++; i < lines.length && !blank(lines[i]); i++) {
          const under = /^ {0,3}(=+|-+) *$/.exec(lines[i])
          if (under) { level = under[1][0] === '=' ? 1 : 2; i++; break }
          if (starts(lines[i])) break
          own.push(lines[i].trimStart())
        }
        const text = own.join('\n').trimEnd()
        out.push(level ? heading(level, text) : put(h('p'), inline(text)))
      }
    }
    return out
  }

  /** The page has its own h1 and h2: the ones of the text go below them. */
  function heading(level: number, text: string): HTMLElement {
    const el = put(h(`h${Math.min(6, level + 2)}` as 'h3', { tabindex: '-1', 'data-level': String(level) }), inline(text))
    headings.push({ level, text: el.textContent!.replace(/\s+/g, ' ').trim() || 'Sin título', node: el })
    return el
  }

  if (source.length > LONG) { put(node, [raw(source, 'rest', 'Texto sin formato')]); return { node, headings, plain: true } }
  const lines = source.replace(/^\ufeff/, '').replace(/\r\n?/g, '\n').split('\n').map(l => { let n = 0; while (l[n] === '\t' || l[n] === ' ') n++; const lead = l.slice(0, n); return lead.includes('\t') ? lead.replaceAll('\t', '    ') + l.slice(n) : l })
  const end = lines[0]?.trimEnd() === '---' ? lines.findIndex((l, k) => k > 0 && l.trimEnd() === '---') : -1
  if (end > 0) node.append(h('details', { class: 'matter' }, h('summary', {}, 'Lo que el archivo declara al principio'), raw(lines.slice(1, end).join('\n'), '', 'Datos declarados en el archivo')))
  put(node, blocks(lines.slice(end + 1), 0))
  return { node, headings, plain }
}
