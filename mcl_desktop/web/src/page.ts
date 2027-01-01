// What a page is and what the frame of the window gives it.

export type View = 'home' | 'campus' | 'explore' | 'card' | 'collection' | 'projects' | 'evidence' | 'community' | 'settings' | 'help'
export interface Route { view: View; id?: string; query?: string; tab?: string; at?: string; from?: Route }
export type Theme = 'dark' | 'light'
export type Look = Theme | 'system'

export interface Shell {
  go(r: Route): void                                            // open a page
  say(text: string): void                                       // told to whoever listens and does not look: the result of an action
  theme(): Theme
  setTheme(t: Theme): void
  look(): Look                                                  // what the person chose: a theme, or the one of Windows
  setLook(l: Look): void
  low: boolean                                                  // the room with little work
  setLow(on: boolean): void
  calm: boolean                                                 // no motion that nobody asked for: chosen in Ajustes, or asked by Windows
  setCalm(on: boolean): void
}
export interface Page {
  title: string
  node: HTMLElement
  focus?: HTMLElement                                           // what gets the focus when it opens; without it, its title
  shown?(): void                                                // it is in the window now
  leave?(): void                                                // it is about to be taken out: stop what is running
  themed?(): void                                               // the theme changed
}
export type Open = (shell: Shell, route: Route) => Page | Promise<Page>
