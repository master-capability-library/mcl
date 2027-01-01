// What several areas share. The answers of one area are described in its own page. Texts below `untrusted` were written by somebody else.

export interface Foreign { trust: string; truncated: string[]; injection_signals: string[]; name?: string; summary?: string; collection?: string | null; license?: string; path?: string; risk_declared_signals?: string[]; facts?: Record<string, string[]> }
/** `kind`: one of the six codes of KINDS in words.ts, or whatever else a library has. words.ts says it for a person: kindOf(book). */
export interface Book { id: string; kind: string; slot: number | null; declared_ref: string | null; audit_status: string; untrusted: Foreign }
/** `looked`: records that were looked at for this answer. `total`: the ones of the search, before the filters that the engine does not have.
    `none`: why a search found nothing: the words that are not in the library, and whether some of the others are. */
export interface Books { items: Book[]; next_cursor: string | null; total: { value: number; at_least: boolean } | null; looked: number; none: { missing: string[]; any: boolean } | null }
export interface Collection { slot: number | null; records: number; untrusted: Foreign }
/** desk.status. `dataset_token` is null when the library does not answer; `unavailable` are the areas that could not start. */
export interface Status { mode: string; core_contract: string; dataset_token: string | null; python: string; areas: string[]; unavailable: string[] }
