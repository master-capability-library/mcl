# Security of MCL

*The Spanish original is below. If the two differ, the Spanish text is the one that the tests of this repository check.*

MCL is a local library. It reads descriptions of capabilities and searches them; it does not install or run them. **It is not an antivirus, an auditor or a sandbox.**

## What it protects

- **MCL is not designed to use the network.** Its own code opens no connections or ports and sends no statistics. In the tests, no process of the server or of the window was seen connecting; that does not prove that it is impossible. The window uses the WebView2 engine of Microsoft, which is not part of MCL. None of this includes your agent: what it reads through the MCP server may reach its provider.
- **Asking does not change your library.** The engine and the MCP server open it read-only; two auxiliary files of SQLite (`-wal` and `-shm`) may stay next to it. Only if you set `MCL_ACTIVITY=live` and a window of MCL is showing the campus, the server also leaves short notices in the temporary folder of that window, without the question or any text.
- **Importing runs nothing.** It reads the folder of each capability, does not follow links and does not unpack archives. It first shows what it would do, and it writes only if you confirm that same plan.
- **Third-party text is kept apart in the answers.** The engine (`mcl_core`) and the MCP server return it under the key `untrusted`, without invisible characters and with signals when it seems to give orders; the exception is the location. This is not yet so in the administration commands: `import`, `import-exchange`, `versions` and `demo` show the name, the summary or the licence as one more field. Do not give that output to an agent as if it came from MCL. The option `--strict-text`, before the command and still a candidate, puts them under `untrusted`.
- **Your full paths are not stored.** The library keeps the name of the imported folder and the path inside it. If that name says something about you, change it with `--label`.

## What it does not protect

- **It does not say whether a capability is safe.** `audit_status` is always `NOT_CHECKED`. No warnings means nothing: review it before you use it.
- **It does not find every secret.** A key or a password in a name, or an ordinary word used as a password, can be stored and shown.
- **It does not stop an agent.** A malicious text can convince the agent that reads it. That control is in your client, in its permissions and in you.
- **It does not protect you from other programs of your account.** Whoever can write in the folder of MCL can change what it does, and whoever can read your data folder can read the library: it is not encrypted.
- **It does not check who is who.** The MCP server does not identify the client or check the name it declares. "User" or "agent" in a record is what somebody declared.
- **It does not prove origin.** Nothing here is signed.

## Known limits

- Tried on one computer with Windows 11 and Python 3.12.7. Other systems and versions have not been checked.
- The warnings recognise patterns, nearly all of them in English.
- **An old copy brings back what you removed.** Backups, exports and your own copies keep what you withdraw later. If you put back an old copy of the library, of the projects or of the memory of experiences, what you deleted, rejected or revoked comes back, and a memory that you had turned off records again. **MCL does not detect it:** `diagnose` says whether a file is healthy, not whether it is an old copy.
- It has had no external security audit.

## Reporting a problem

Channel: the private vulnerability reports of GitHub, at https://github.com/master-capability-library/mcl/security/advisories/new. You need a GitHub account, and only the maintainers can read what you send.

Say which version you use (this one is 0.1.0-alpha.1; the commit, if you use the sources), what you did and what happened. Do not send your library, keys or personal data. If the problem could do harm, do not publish it before you report it.

---

# Seguridad de MCL (original en español)

MCL es una biblioteca local. Lee descripciones de skills y las busca; no las instala ni las ejecuta. **No es un antivirus, un auditor ni un entorno aislado.**

## Qué protege

- **MCL no usa la red por diseño.** Su código no abre conexiones ni puertos y no envía estadísticas. En las pruebas no se vio conectarse a ningún proceso del servidor ni de la ventana; eso no demuestra que sea imposible. La ventana usa el motor WebView2 de Microsoft, que no es de MCL. Nada de esto incluye a tu agente: lo que consulta por el servidor MCP puede llegar a su proveedor.
- **Consultar no modifica tu biblioteca.** El motor y el servidor MCP la abren en solo lectura; a su lado pueden quedar dos archivos auxiliares de SQLite (`-wal` y `-shm`). Solo si pones `MCL_ACTIVITY=live` y tienes una ventana de MCL mostrando el campus, el servidor deja además avisos breves en la carpeta temporal de esa ventana, sin la consulta ni textos.
- **Importar no ejecuta nada.** Lee la carpeta de cada skill, no sigue enlaces y no extrae archivos comprimidos. Primero muestra lo que haría y solo escribe si confirmas ese mismo plan.
- **El texto de terceros va aparte en las consultas.** El motor (`mcl_core`) y el servidor MCP lo entregan bajo la clave `untrusted`, sin caracteres invisibles y con avisos cuando parece dar órdenes; la excepción es la ubicación (`location`, `location_id`). Todavía no ocurre en la administración: `import`, `import-exchange`, `versions` y `demo` de `mcl_library` muestran el nombre, el resumen o la licencia como un campo más. No des esas salidas a un agente como si fueran de MCL. La opción `--strict-text`, delante del comando y todavía candidata, las entrega bajo `untrusted`.
- **Tus rutas completas no se guardan.** La biblioteca conserva el nombre de la carpeta importada y la ruta dentro de ella. Si ese nombre dice algo de ti, cámbialo con `--label`.
- **Puedes comprobar el paquete.** `tools/release/verify_package.py` compara cada archivo con el manifiesto.

## Qué no protege

- **No dice si una skill es segura.** `audit_status` siempre es `NOT_CHECKED`. Que no haya avisos no significa nada: revisa la skill antes de usarla.
- **No detiene a un agente.** Un texto malicioso puede convencer al agente que lo lee. El control está en tu cliente, en sus permisos y en ti.
- **No te protege de otros programas de tu cuenta.** Quien pueda escribir en la carpeta de MCL puede cambiar lo que hace, y quien pueda leer tu carpeta de datos puede leer la biblioteca: no está cifrada.
- **No comprueba quién es quién.** El servidor MCP no identifica al cliente ni comprueba el nombre que este declare. «Usuario» o «agente» en un registro es lo que alguien declaró.
- **No prueba el origen.** Ni el paquete ni las bibliotecas intercambiadas llevan firma. El manifiesto detecta cambios, no a su autor: compara el SHA-256 con uno que hayas recibido por otra vía.

## Límites conocidos

- Probado en Windows 11 con Python 3.12.7. Otros sistemas y versiones no se han comprobado.
- Los avisos reconocen patrones, casi todos en inglés. Fallan con otras palabras, otros idiomas y letras parecidas.
- Los respaldos, las exportaciones y las copias que hagas tú conservan lo que después retires. Si repones a mano una copia antigua de la biblioteca, de los proyectos o de la memoria de experiencia, vuelve lo que borraste, rechazaste o revocaste después, y una memoria que apagaste vuelve a guardar. **MCL no lo detecta:** `diagnose` dice si un archivo está sano, no si es una copia vieja.
- No ha tenido una auditoría de seguridad externa.

## Uso prudente

1. Extrae el paquete en una carpeta donde solo escribas tú y guarda tus datos en otra.
2. Compara el SHA-256 del archivo y ejecuta el verificador después de extraerlo.
3. Usa la opción `-B` de Python, como en `README.md`, y no agregues archivos a la carpeta del programa.
4. Lee la skill completa antes de instalarla en tu agente.

## Avisar de un problema

Canal: los reportes privados de vulnerabilidades de GitHub, en https://github.com/master-capability-library/mcl/security/advisories/new. Hace falta una cuenta de GitHub, y solo quienes mantienen MCL pueden leer lo que envíes.

Di qué versión usas (está en `PACKAGE_MANIFEST.json` o, si usas las fuentes, el commit), qué hiciste y qué pasó. No envíes tu biblioteca, claves ni datos personales. Si el problema permite hacer daño, no lo publiques antes de avisar.
