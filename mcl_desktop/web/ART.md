# Arte de la ventana: inventario y procedencia

Todo lo de esta tabla está hecho en código para MCL, el 2026-12-30, con Claude: punto por punto, caja por caja o con funciones propias. No hay materiales de terceros, no se descargó nada, no se usó ninguna IA de imágenes y el repositorio no contiene ningún archivo de imagen, sonido, modelo 3D ni tipografía. Las imágenes del kit de diseño orientaron la composición de las páginas; aquí no se copió nada de ellas. La licencia es la del repositorio.

El arte es decoración. No representa datos, actividad ni agentes trabajando, está oculto para los lectores de pantalla y ninguna página lo necesita para entenderse.

## Dibujos (`src/art.ts`)

Paleta corta de 17 colores y una tinta: azul mineral, salvia, ciruela, papel, madera y un ámbar que solo se usa en detalles. La luz viene siempre de arriba a la izquierda. Los nueve miden 36 por 30 puntos y se apoyan en la misma repisa, así que varios juntos forman un solo mueble.

| Pieza | Función | Para qué | Coste |
|---|---|---|---|
| Libros | `art('books')` | biblioteca, lista vacía | un lienzo de 108 × 90 px; menos de 900 puntos |
| Gato de la biblioteca, la mascota | `art('cat')` | saludo, sin resultados | igual |
| Sobre abierto con sello | `art('letter')` | aportes | igual |
| Balanza con una página y una pesa | `art('scale')` | evidencia | igual |
| Mapa plegado con camino | `art('map')` | proyectos, campus | igual |
| Lámpara de lectura | `art('lamp')` | ayuda, lectura | igual |
| Planta de la ventana | `art('plant')` | espera, ajustes | igual |
| Brújula | `art('compass')` | explorar | igual |
| Llave en su cojín | `art('key')` | permisos | igual |
| Estante, gato y fachada con letras | `ascii('shelf')`, `ascii('cat')`, `ascii('facade')` | vista técnica, pie de página | un `<pre>` de 13 a 15 líneas y 51 columnas como máximo, con la clase `ascii` |

`art(nombre, escala)`: la escala es cuántos píxeles mide cada punto. Con 2 queda de 72 px de ancho, con 3 (la de siempre) de 108 y con 5 de 180. Conviene un número entero.

## Texturas (`src/room/pixels.ts`)

Se pintan en memoria al construir la escena, con filtro de punto de cerca y promedio de lejos.

| Pieza | Función | Puntos |
|---|---|---|
| Baldosa, tablones y alfombra | `tiles`, `planks`, `rug` | 32 × 32, 32 × 16, 48 × 32 |
| Vista de la ventana, primera versión | `view` | 56 × 50 |
| Vista con estación, clima y hora: cielo, colinas, jardín y torre | `outlook` | 56 × 50 |
| Césped con flores, hojas o nieve | `grass` | 64 × 64 |
| Camino de losas, con charcos o nieve pisada | `path` | 64 × 64 |
| Tejas | `roof` | 32 × 32 |
| Sillares y ladrillo | `stone`, `brick` | 48 × 32, 32 × 32 |
| Agua; con nieve es hielo | `water` | 48 × 48 |
| Ventana de fachada, con libros dentro de noche | `glass` | 20 × 28 |
| Halo de lámpara | `glow` | 32 × 32 |

Las trece ocupan unos 97 kB en memoria; las que se repiten suman un tercio más por sus versiones de lejos. Pintarlas todas llevó de 20 a 50 ms en el equipo donde se hicieron, medido con Node.

## Personajes y plantas (`src/room/figures.ts`, `src/room/art-boxes.ts`)

Cada personaje tiene tres versiones de color, según la semilla, y un gesto breve; entre gestos no pide dibujar nada. Las cajas que no se mueven por separado se juntan en una malla y las piezas iguales comparten geometría y material.

| Pieza | Función | Cajas | Mallas | Gesto |
|---|---|---|---|---|
| Bibliotecaria con tres libros | `figure('librarian')` | 24 | 2 | respira, mira a un lado |
| Lector sentado en dos libros | `figure('reader')` | 24 | 3 | pasa una página |
| Jardinero con regadera | `figure('gardener')` | 24 | 4 | riega |
| Autómata hecho de un fichero de tarjetas | `figure('agent')` | 24 | 5 | parpadea, abre un cajón |
| Gato (con la semilla 0, la mascota) | `figure('cat')` | 24 | 4 | mueve la cola, parpadea |
| Pájaro | `figure('bird')` | 10 | 2 | picotea, salta |
| Árboles: redondo, ciprés y jacaranda; dos de cada uno por estación | `tree` | 10 a 75 | 1 | ninguno |
| Arbustos: cuatro por estación | `bush` | 23 a 33 | 1 | ninguno |
| Farol de jardín | `lantern` (`src/room/art-lamps.ts`) | 13 | 3 y un halo plano | se enciende con la hora |

## Ambiente (`src/room/ambient.ts`, `src/room/art-sky.ts`)

| Pieza | Cómo está hecha | Coste |
|---|---|---|
| Luz y color de cada hora | tabla propia de once horas en `art-sky.ts`; se mezcla entre ellas y cambia con la estación y el clima | un sol o luna con sombra y dos luces generales |
| Cielo de cinco bandas con tramado, estrellas, luna y nubes | un triángulo y un programa propio | una llamada; en baja carga, sin nubes |
| Lluvia (560), nieve (520), hojas (52), pétalos (44), luciérnagas (36), bancos de niebla (16) | una sola malla repetida; la tarjeta calcula las posiciones y cada salto escribe un número | una llamada, 1 120 triángulos como máximo, de 10 a 15 saltos por segundo; en baja carga, un tercio y sin movimiento |
| Niebla con distancia | `Fog`, ajustada a la cámara | incluida en los materiales |

En pausa, con movimiento reducido o en baja carga nada se mueve. Dentro de una sala no hay partículas ni niebla: el clima se nota en la luz y en la ventana.

## Campus de Inicio (`src/views/home-campus.ts`)

| Pieza | Cómo está hecha | Coste |
|---|---|---|
| Vista del campus detrás del ventanal: los tres edificios, la fuente, el estanque, los puestos, los árboles y los faroles | un solo lienzo de 560 × 250 puntos, pintado con las medidas de `src/room/layout.ts` y la luz de `src/room/art-sky.ts`; sin Three.js, sin proceso aparte y sin movimiento | se pinta una vez por tema, después del texto; de 100 a 125 ms medidos con Node, y al volver a la página ya está hecho |

Es otro dibujo del mismo lugar, no la sala: no la usa ni la cambia. Los toldos toman el color de las colecciones que hay; lo demás es decorativo, y la página lo dice.

## Cómo se revisa

`node mcl_desktop/dev/review.mjs <carpeta nueva> art` dibuja todas las piezas, mide las 160 combinaciones de estación, clima, momento y tema, y deja seis fotografías. Usa un jardín de prueba que solo existe en ese recorrido y gráficos por programa: no mide el rendimiento de un equipo real.
