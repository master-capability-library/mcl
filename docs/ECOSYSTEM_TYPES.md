# Tipos de capacidades que cataloga MCL

MCL registra seis tipos. Los reconoce por el **nombre de su archivo principal** y los lee como datos: no ejecuta, no instala, no descarga y no se
conecta a nada de lo que un manifiesto dice.

| Tipo (`kind`) | Qué es | Archivo que lo identifica | Prioridad |
|---|---|---|---|
| `skill` | Instrucciones escritas que un agente puede seguir | `SKILL.md` | P0 |
| `mcp_server` | Programa o dirección que ofrece herramientas a un agente | `server.json` del registro MCP, `manifest.json` de un paquete `.mcpb`, `.mcp.json` de un proyecto | P0 |
| `plugin` | Conjunto para Claude Code: puede traer skills, hooks, servidores y más | `.claude-plugin/plugin.json` | P0 |
| `hook` | Orden que se dispara sola cuando pasa algo en el agente | `hooks/hooks.json` que no está dentro de un plugin | P1 |
| `lsp_server` | Servidor de lenguaje que da diagnósticos de código | `.lsp.json` que no está dentro de un plugin | P1 |
| `command` | Instrucción que la persona llama por su nombre | `.claude/commands/**/*.md` | P1 |

`server.json` y `manifest.json` también son nombres de archivos de otros programas. Mientras no se reconozcan como de MCP se omiten con su motivo (`NOT_A_KNOWN_MANIFEST`, `NOT_JSON`, `MANIFEST_TOO_LARGE`…) y no cambian el plan de la carpeta. Uno ya reconocido que no se puede leer sí se rechaza.

Los nombres valen con cualquier combinación de mayúsculas, porque Windows abre `Hooks\Hooks.json` igual que `hooks\hooks.json`. La excepción es `SKILL.md`, que se busca con ese nombre exacto, como antes. Si dos archivos solo difieren en mayúsculas, MCL no elige ninguno (`SAME_NAME_IN_OTHER_CAPITALS`).

## Qué se guarda y qué no

Se usa el esquema que ya existía, sin migración. De cada registro quedan:

| Dato | De dónde sale | Si falta |
|---|---|---|
| Identidad | Lugar del manifiesto más la huella del paquete. Contenido nuevo en el mismo lugar es otra versión | No falta nunca |
| Nombre y descripción | Los campos de su formato | Nombre de la carpeta (se avisa con `NAME_FROM_DIRECTORY`), descripción vacía (`DESCRIPTION_MISSING`) |
| Versión y licencia | Lo que declara su autor | Versión y licencia desconocidas. No se deducen |
| Procedencia | Carpeta, lote de importación, huellas y fecha | — |
| Permisos y riesgos | Señales de una lista cerrada (abajo) | Que no haya señales no prueba que sea seguro |
| Compatibilidad y composición | Códigos `declares:` de una lista cerrada | Desconocida: el manifiesto no lo dice |
| Evidencia y revisión | Igual que una skill: `NOT_CHECKED` y nivel desconocido hasta que alguien aporte un registro | — |

**No se guardan** las órdenes, las direcciones ni los nombres de variables: solo los códigos. La ventana vuelve a leer esos textos de la carpeta de origen, y solo si la carpeta sigue siendo, byte por byte, la que se importó.
El **valor** de una variable, de una opción o de una cabecera no se guarda ni se muestra. De una orden se ven su programa, los nombres de sus opciones, un paquete y una ruta corta de varias piezas o con extensión; lo que sigue a una opción o a un `=` y cualquier otra palabra suelta salen como `***`. De una dirección se ven el protocolo y el servidor.

**Lo que esto no promete:** en la descripción, también en la de una skill, solo se tapa lo que tiene forma de clave, y lo que va después de «password:» y similares si lleva una cifra. Un nombre se guarda como está. Una contraseña que sea una palabra corriente dentro de una frase no se distingue de las demás, y en una orden se ve la que parece una ruta de varias piezas, como `/x/palabra`. Lo que ya se importó no cambia: para taparlo hay que quitar ese lote y volver a importarlo.

### Señales nuevas (en `untrusted.risk_declared_signals`)

| Señal | Significa |
|---|---|
| `static:program_declared` | Ejecuta un programa en tu equipo. Incluye los monitores de un plugin, los módulos de un mod y las órdenes que un comando corre al llamarlo (`` !`orden` ``) |
| `static:remote_address_declared` | Se conecta a una dirección |
| `static:secret_requested` | Pide una clave, un token o una contraseña |
| `static:secret_value_written` | Trae escrito el valor de una clave |
| `static:acts_on_events` | Actúa solo cuando pasa algo, sin que nadie lo llame: un hook, un canal que mete mensajes en la sesión o el módulo de un mod |

Las señales de texto que ya existían (órdenes que borran, órdenes que descargan y ejecutan, frases que intentan mandar a un agente, caracteres que no se ven) también se buscan en los manifiestos.

### Códigos `declares:` (en `untrusted.inspection`)

- **Con qué funciona:** `claude_code_version`, `claude_desktop_version`, `platform_windows`, `platform_macos`, `platform_linux`, `runtime_node`, `runtime_python`, `runtime_container`, `runtime_dotnet`.
- **Qué necesita:** `depends_on_others`, `settings_requested`.
- **Qué trae un plugin:** `contains_skills`, `contains_commands`, `contains_agents`, `contains_hooks`, `contains_mcp_servers`, `contains_lsp_servers`, `contains_output_styles`, `contains_workflows`, `contains_programs`, `contains_monitors` (órdenes que corren de fondo).
- **`parts_not_read`:** el plugin declara partes que MCL no pudo leer dentro de su carpeta. Lo que traen es desconocido. También sale cuando pasan de 20 archivos o de 1 MB, cuando dos se llaman igual salvo mayúsculas, cuando el servidor es un paquete `.mcpb` o una dirección, o cuando un canal nombra un servidor que no está.
- **`description_only`:** MCL vio la descripción, no el código que describe. Pasa con `server.json`, `.mcp.json` y `.lsp.json`.

## Plugins: sin duplicar

- Los hooks, servidores MCP y servidores de lenguaje de un plugin **no se registran aparte**: los cuenta la ficha del plugin. Si su `plugin.json` se rechaza, sí se registran sueltos, para que no desaparezcan sin decirlo.
- Sus skills **sí** tienen registro propio, porque MCL ya las registraba así y sirven solas. La ficha dice de qué plugin forman parte.
- Una ruta propia declarada en `plugin.json` (por ejemplo `"hooks": "./config/hooks.json"`) solo se lee si está dentro de la carpeta del plugin y no pasa por un enlace. Si no, se avisa de que trae hooks y de que no se sabe cuáles (`parts_not_read`).
- `marketplace.json` solo enumera plugins que están en otros lugares: se omite (`LIST_OF_OTHER_PLUGINS`) y MCL no va por ellos.

## Buscar por tipo

Desde un agente, `mcl_search` acepta `kinds`; `mcl_stats` dice qué tipos hay en la biblioteca:

```json
{"name": "mcl_search", "arguments": {"query": "calendar", "kinds": ["mcp_server", "plugin"]}}
```

Desde la terminal:

```powershell
python -B -m mcl_library import C:\ruta\mis_skills --library C:\ruta\mi_biblioteca.sqlite          # vista previa: no escribe nada
python -B -m mcl_core --db C:\ruta\mi_biblioteca.sqlite search "calendar" --kind KIND
```

`KIND` es uno de los tipos que la biblioteca ya tiene, por ejemplo `mcp_server`. Si no tiene ninguno de ese tipo, el motor contesta `INVALID_ARGUMENT` en lugar de una lista vacía: la lista de los que tiene la da `info`, y un cliente MCP la recibe en la descripción de `mcl_search`.

## Compartir

- Un intercambio (`mcl-exchange/0.1`) lleva los seis tipos con los mismos campos: el tipo es el que dice el nombre del archivo en `path`, y no se puede declarar otro. `skill_md_sha256` es la huella del archivo principal, sea cual sea.
- Los códigos `declares:` no viajan. Quien recibe ve el tipo, los textos y las señales que declaró quien exportó.
- **Licencia al aportar a la comunidad.** Un aporte sin licencia declarada se detiene (`LICENSE_NOT_DECLARED`). Los formatos `server.json`, `.mcp.json`, `hooks.json` y `.lsp.json` no tienen campo de licencia, así que hoy no se pueden aportar sueltos. Un plugin, un paquete `.mcpb` o un comando sí la pueden declarar.
- Una versión de MCL que solo conoce skills rechaza esos registros (`BAD_PATH`) y acepta los demás.

## Lo que no hace

- **Instalar.** Solo una skill puede llegar a un plan de instalación. Para los demás tipos el servicio responde `SOURCE_NOT_INSTALLABLE`, y también para una skill cuya carpeta es además un plugin: un cliente puede cargarla como plugin, con sus hooks y servidores.
- **Comprobar que funciona.** Nadie se conecta al servidor ni prueba el hook. La lista de herramientas de un servidor MCP solo se conoce si su manifiesto la trae.
- **Convertir** un tipo en otro, buscar capacidades en internet o administrar subagentes.
- **Subagentes, workflows, estilos de salida y hooks de `settings.json`:** no tienen registro propio. Dentro de un plugin se cuentan los tres primeros; `settings.json` no se lee, porque también guarda permisos y configuración personal.
- **Temas y evaluaciones de un plugin:** no se cuentan. Una carpeta de plugin sin `plugin.json`, que el formato permite, no se reconoce como plugin: sus hooks y servidores salen sueltos.

Un `.mcp.json` con varios servidores es un solo registro, con el nombre de su carpeta.

Código: `mcl_library/manifests.py`. Pruebas: `tests/test_library_kinds.py`. Formatos leídos de su documentación oficial el 2026-12-30.
