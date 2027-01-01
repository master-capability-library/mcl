"""MCL desktop window (FINAL 12, stack H3: Tauri 2 + Three.js). CANDIDATE, provisional: not a ratified stack.

bridge/  the only business code of the window: a Python process that answers a closed list of questions with the services of MCL
web/     the interface (HTML, CSS, TypeScript) and the room (Three.js, in its own worker). It draws; it decides nothing
host/    the Tauri host: opens the window, starts the bridge and passes the typed questions on. No rule of MCL lives there
dev/     what the author uses to look at the interface without a Tauri window

No other package of MCL imports this one.
"""
