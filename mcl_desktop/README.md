# mcl_desktop: ventana candidata H3

**Experimental.** La ventana y su Living Library (Tauri 2, Three.js y servicios Python) son una candidata provisional: no están ratificadas, solo abren una
biblioteca inventada y ningún paquete del producto las importa. La decisión y sus límites están en el ADR-GUI-003 (`docs/proposals/`), documento interno del proyecto.

| Carpeta | Qué hace |
|---|---|
| `bridge/` | Programa Python que responde las preguntas de la ventana con los servicios reales de MCL y una biblioteca inventada. `contract/` es la única lista de preguntas; cada área tiene su módulo en `areas/` |
| `web/` | Interfaz 2D y sala 3D. La sala vive en su propio *worker* y solo recibe números |
| `host/` | Ventana Tauri: abre la interfaz, arranca el puente y le pasa las preguntas de la lista |
| `dev/` | Herramientas de autor: sustituto del host, recorridos, tipos, revisión de la ventana compilada y carpeta para Windows |

## Reglas

- La lógica de MCL está solo en Python. Rust y TypeScript no ordenan, no juzgan y no abren la biblioteca.
- El único modo es `--synthetic`. No hay argumento, variable ni pregunta que abra el catálogo del usuario.
- Una sola orden entre la página y el host (`ask`), con la lista cerrada de `contract/`. Sin HTTP, puertos, SQL, rutas, *shell* ni enlaces activos. El texto ajeno se muestra como texto.
- La página no recibe permisos (cámara, micrófono, ubicación, avisos), no tiene selector de archivos, no descarga y no abre otras ventanas.
- WebView2 159 se conecta por su cuenta al servicio de cuentas de Microsoft, también al cerrar la ventana. El host lo evita con una carpeta de motor nueva cada vez y dos palabras en `ENGINE` (`host/src/main.rs`). Microsoft no las documenta: repite `window.ps1` con cada versión de WebView2.
- Three.js 0.187.0 no se versiona: `build.mjs` lo toma del paquete oficial, que tiene que estar ya en el equipo (en la caché de npm, o como
  `three-0.187.0.tgz` dado como argumento), y se detiene si la huella no coincide.

## Uso

```
node mcl_desktop/web/build.mjs                          # construye build/desktop, sin red
node mcl_desktop/dev/types.mjs                          # tipos, con el TypeScript de Visual Studio Code
node mcl_desktop/dev/review.mjs <carpeta nueva> [área]  # recorridos en Edge sin ventana, con el puente real; MCL_TURNS=<carpeta> reparte turnos
python -B -m unittest discover -s tests -p "test_desktop_*.py"
```

Compilar el host pide Rust 1.101.0 (MSVC), Build Tools 2022 y el SDK de Windows 11. Con `MCL_PYTHON` (ruta completa de `python.exe`) usa el
puente de este árbol; sin ella lo busca junto al programa:

```
MCL_PYTHON=<python.exe> CARGO_TARGET_DIR=build/host cargo build --release --locked --offline --manifest-path mcl_desktop/host/Cargo.toml
pwsh -NoProfile -File mcl_desktop/dev/window.ps1 -Program build/host/release/mcl-desktop.exe -Out <carpeta nueva> -Part walk
```

`window.ps1` usa la ventana compilada por accesibilidad de Windows y la fotografía; sus partes son `walk`, `views` (todas las vistas en ambos
temas), `scenes`, `failures`, `absent`, `agents` (con un cliente MCP), `keys` (solo teclado) y `frames` (cuenta cuadros, no juzga). Con
`-Keys real`, `keys` manda teclas de Windows cuando una persona hace clic en la ventana. `absent` necesita el host compilado con `MCL_PYTHON`:
el otro no obedece las variables del motor. Las fotos de `review.mjs` son de Edge sin ventana y con dibujo por software: no son de la ventana ni miden rendimiento.

Una carpeta que se copia y se abre con doble clic, sin instalador ni firma. Compila su propio host y lleva su propio Python:

```
python -B mcl_desktop/dev/package.py <carpeta nueva> --tools <carpeta con cargo-home y rust-*>
```

Su `AVISOS.txt` lleva las licencias de todo lo que viaja y dice qué falta para repartirla. Con `--public`, si falta algo, no hace la carpeta.
Los textos que un paquete no trae están en `dev/third_party.txt`, copiados de su origen y con su huella.

## Ver lo que pregunta un agente (experimental, apagado por omisión)

Con la ventana en Campus, un servidor MCP con `MCL_ACTIVITY=live` en su entorno le avisa qué herramienta usó el agente y qué registros recibió,
nunca lo que preguntó. Para que esos registros sean los de la ventana, haz una copia de su biblioteca y pon en `MCL_DB` la ruta que imprime:

```
python -B mcl_desktop/example.py <carpeta nueva>
```

Pon la variable solo en ese servidor o en esa consola, nunca para toda la cuenta, y úsala solo con la biblioteca de ejemplo. Otro programa de la misma cuenta
puede leer estos avisos o inventarlos: son una imagen, no una prueba. La configuración y los límites están en [`docs/MCP_SERVER.md`](../docs/MCP_SERVER.md).

## Límites conocidos

- Solo Windows, con WebView2 instalado. Sin él, la ventana se cierra sin decir por qué; `LEEME.txt` de la carpeta lo explica.
- Todo es inventado y dura lo que la ventana: proyectos, memoria, decisiones y aportes se borran al cerrarla.
- No hay selector de archivos: los aportes que llegan y salen son de una mesa de ejemplo, en la carpeta temporal de la ventana.
- Restaurar una copia vieja de proyectos y memoria devuelve permisos retirados y memoria borrada. La ventana no lo ofrece; `tests/test_desktop_collection.py` lo demuestra.
- La fluidez solo está medida en un equipo, con una tarjeta Intel UHD a 1920x1080 y 60 Hz: mientras alguien camina, la ventana da de 59 a 60 cuadros por segundo en Casa, Gran
  biblioteca y Campus, con alguna espera suelta de hasta 67 ms. Sin tarjeta gráfica, de 4 a 5 en Casa, y gastando bastante procesador.
- Lector de pantalla con una persona, DPI mixto y equipos sin WebView2: sin probar.
