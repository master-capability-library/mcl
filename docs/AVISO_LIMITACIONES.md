# Aviso de limitaciones de Master Capability Library

Estado: viaja en el paquete. Las cifras vienen de una evaluación interna sobre el catálogo de investigación, que no se distribuye; los documentos internos que se citan tampoco.

## Aviso

Master Capability Library (MCL) es un sistema de descubrimiento, catalogación y recuperación de capacidades para agentes de inteligencia artificial.

MCL puede cometer errores. Sus resultados pueden contener omisiones, información desactualizada, clasificaciones incorrectas o resultados de búsqueda imprecisos.

La inclusión de una capacidad en el catálogo no implica que haya sido auditada, validada, certificada ni considerada segura.

Los resultados deben interpretarse como información de apoyo y no como garantías de seguridad, calidad, compatibilidad o eficacia.

MCL está diseñado para identificar, documentar y corregir errores de manera continua, preservando la trazabilidad de sus fuentes y procesos de evaluación.

### Aviso breve para interfaces futuras

«MCL puede cometer errores. Verifica la información importante y revisa las capacidades antes de utilizarlas.»

## Principio de falibilidad

- MCL no es infalible y no se presenta como tal.
- **Que un error sea posible no lo hace evitable, pero tampoco exime de investigar y corregir los defectos conocidos.**
- MCL prioriza fiabilidad, transparencia, trazabilidad, capacidad de corrección, seguridad y mejora incremental.
- No promete ausencia de errores ni garantías que la evidencia no sostenga.

### Origen de un fallo

Cada fallo conocido se clasifica, cuando es posible, por su origen. Si no se puede determinar, se registra `UNKNOWN`, sin atribuciones especulativas.

| Origen | Ejemplos |
|---|---|
| `SOURCE` | Error, omisión o desactualización en la investigación de origen; evidencia declarada y no verificada |
| `INGESTION` | Importación incompleta o mal interpretada |
| `NORMALIZATION` | Normalización de nombres, valores o Unicode |
| `IDENTITY` | Ubicación, homónimos, crosswalks |
| `INDEXING` | Tokenización FTS5 o texto no indexado (p. ej., el residual de ancho completo) |
| `RETRIEVAL` | Límites de la búsqueda léxica: idioma, lenguaje natural, `match` |
| `RANKING` | Orden de los resultados |
| `MCP_INTERFACE` | Proyección, límites o errores del servidor MCP (F04) |
| `CLIENT_INTERPRETATION` | Uso o interpretación del resultado por parte del agente cliente |
| `UNKNOWN` | Origen no determinado |

Las causas incluyen también clasificaciones deficientes, ambigüedad de las consultas, cambios externos y vulnerabilidades todavía no identificadas.

## Limitaciones conocidas de la búsqueda (medidas con el contrato 0.3; el 0.4 no cambió la búsqueda)

Evidencia del conjunto reservado v3 (`docs/F03_004_RESULTADO.md`). N1 **no** se cumple; el motor se usa bajo N0 (`docs/ADR-GOV-002_ACEPTACION_R1.md`).

- **Paráfrasis con otro vocabulario:** encuentra el elemento buscado en el top 10 en ~50 % de los casos (B2 10/20). La búsqueda es léxica, no semántica.
- **Necesidades conceptuales:** 17 de 24 con al menos un resultado relevante en el top 5.
- **Resultados irrelevantes:** ~14 % en el top 5 con `match='auto'`.
- **Latencia y contexto:** mediana ~77 ms y ~23 KB de JSON por consulta; peor caso cercano a 2 s.
- **Lo que sí funciona:** buscar por nombre (40/40) y aplicar filtros y consultas exactas con precisión.
- **Uso recomendado:** probar varias formulaciones y verificar siempre la fuente. Que no aparezca un resultado no demuestra que la capacidad no exista.

## Cómo se expresa en los datos (sin repetir advertencias)

El contrato del motor ya separa:
- la **información recuperada**, con el texto de catálogo bajo `untrusted`, salvo la ubicación;
- la **evidencia disponible**, declarada y no verificada: `evidence`, `version`, con `verified: false`;
- la **incertidumbre**: `uncertainty[]` y `audit_status: 'NOT_CHECKED'` (`CORE_CONTRACT.md`, §7);
- la **relevancia**, que no es calidad (`CORE_CONTRACT.md`, §4).

MCL **no** emite hoy recomendaciones, no audita capacidades y no autoriza instalaciones. Si algún día lo hace, cada una de esas categorías tendrá su propio campo y su propia procedencia.

**Aplicación al servidor MCP (F04):**
- El aviso breve y las reglas de interpretación van **una sola vez** en la descripción de cada herramienta, que el cliente guarda en caché según `ttlMs`.
- No se repiten advertencias largas en cada respuesta: consumirían contexto.
- Cada respuesta conserva sus indicadores estructurados: procedencia, evidencia, incertidumbre, `audit_status` y señales.

El aviso **no** sustituye los controles técnicos de seguridad ni constituye una exención automática de responsabilidad.
