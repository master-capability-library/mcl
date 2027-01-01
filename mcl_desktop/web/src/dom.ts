// Every element of the interface is made here. Texts enter with textContent: there is no way to put markup, a link or a script of somebody else.

export type Child = Node | string | null | undefined | false
const ALLOWED = new Set(['class', 'id', 'type', 'role', 'tabindex', 'title', 'for', 'name', 'value', 'min', 'max', 'step', 'rows', 'placeholder', 'maxlength', 'autocomplete', 'spellcheck', 'scope',
  'colspan', 'lang', 'width', 'height', 'disabled', 'hidden', 'open', 'checked', 'selected', 'readonly', 'required', 'datetime'])
const DRAWING = new Set(['class', 'role', 'viewBox', 'width', 'height', 'x', 'y', 'x1', 'y1', 'x2', 'y2', 'cx', 'cy', 'r', 'rx', 'ry', 'd', 'points', 'transform', 'pathLength', 'text-anchor',
  'dominant-baseline', 'preserveAspectRatio', 'stroke-dasharray', 'stroke-dashoffset', 'stroke-width', 'stroke-linecap', 'opacity', 'fill', 'stroke'])

function put(el: Element, attrs: Record<string, string>, allowed: Set<string>, children: Child[]) {
  for (const [name, value] of Object.entries(attrs)) {
    if (!allowed.has(name) && !name.startsWith('aria-') && !name.startsWith('data-')) throw new Error('attribute not allowed: ' + name)
    el.setAttribute(name, value)
  }
  for (const c of children) if (c) el.append(c)
}

export function h<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Record<string, string> = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag)
  put(el, attrs, ALLOWED, children)
  return el
}

/** The same for a drawing: s('svg', { viewBox: '0 0 10 10' }, s('path', { d: '...' })). */
export function s(tag: 'svg' | 'g' | 'path' | 'circle' | 'ellipse' | 'rect' | 'line' | 'polyline' | 'polygon' | 'text' | 'title', attrs: Record<string, string> = {}, ...children: Child[]): SVGElement {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag)
  put(el, attrs, DRAWING, children)
  return el
}

export function button(text: string, onClick: () => void, attrs: Record<string, string> = {}): HTMLButtonElement {
  const b = h('button', { type: 'button', ...attrs }, text)
  b.addEventListener('click', onClick)
  return b
}
