// The only way out of the interface: one command of the host, `ask`, with a question of mcl_desktop/bridge/contract and its arguments.
// The name of a question is always written where it is asked, as in ask<Books>('library.books', { query }): a test compares both lists.

export class BridgeError extends Error {
  code: string
  retryable: boolean
  more: Record<string, unknown>
  constructor(code: string, retryable: boolean, more: Record<string, unknown> = {}) {
    super(code)
    this.code = code
    this.retryable = retryable
    this.more = more
  }
}

/** Whether the local service answered the last question. The frame says it at the bottom of the window. A refusal is also an answer. */
export const service = new EventTarget()
let up = true
/** The process that fell took with it what was done in this window. The page of projects says it until there is a project again. */
export const fell = { lately: false }
function heard(code: string) {
  if (code === 'BRIDGE_DOWN') fell.lately = true
  const now = !['NO_HOST', 'BRIDGE_DOWN', 'TIMEOUT'].includes(code)
  if (now !== up) { up = now; service.dispatchEvent(new CustomEvent('changed', { detail: up })) }
}

const WAIT_MS = 55000                                           // the host gives up before this; it is here for a host that does not answer
export type Args = Record<string, string | number | boolean | string[] | undefined>

export async function ask<T>(op: string, args: Args = {}): Promise<T> {
  const invoke = (window as any).__TAURI__?.core?.invoke
  if (typeof invoke !== 'function') { heard('NO_HOST'); throw new BridgeError('NO_HOST', false) }
  let timer = 0
  const late = new Promise<never>((_, no) => { timer = window.setTimeout(() => no(new BridgeError('TIMEOUT', true)), WAIT_MS) })
  try {
    const given = Object.fromEntries(Object.entries(args).filter(([, v]) => v !== undefined))
    const answer = await Promise.race([invoke('ask', { op, args: given }) as Promise<T>, late])
    heard('')
    return answer
  } catch (e: any) {
    const why = e instanceof BridgeError ? e : new BridgeError(typeof e?.code === 'string' ? e.code : 'INTERNAL', e?.retryable === true, e ?? {})
    heard(why.code)
    throw why
  } finally {
    window.clearTimeout(timer)
  }
}
