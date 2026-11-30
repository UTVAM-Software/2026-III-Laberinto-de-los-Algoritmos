# Pantalla completa y adaptación a tamaños de pantalla

Base del cambio: `eb73ae0`, con PR #13 de accesos ya fusionado.

## Problema y comportamiento

La partida tenía dos acciones relacionadas con pantallas, una de las cuales abría
otra pestaña. Se retira ese enlace y el párrafo explicativo. El botón restante
amplía la partida actual, conservando controles, sesión e intento.

Las reglas de `worlds.css` conservaban un ancho lateral de 210 px en el juego
incluso al adoptar la navegación móvil. Se corrigen con reglas específicas para
la barra y el margen principal. La navegación móvil distribuye enlaces en filas,
y mantiene accesible cerrar sesión. Los formularios y botones pueden encogerse
y envolver texto; las tablas anchas conservan desplazamiento dentro de su contenedor.

## Implementación

- `screen.js` sincroniza `screen-mode` con el estado nativo Fullscreen o con la
  alternativa `presentation-mode`. No abre ventanas ni cambia de URL.
- El botón muestra «Salir de vista ampliada» cuando el navegador no permite
  Fullscreen. Escape o el mismo botón desactivan esa alternativa.
- Se bloquean clics repetidos durante una solicitud pendiente; un rechazo al salir
  conserva el estado real y permite reintentar.
- El tablero dinámico ajusta su ancho entre 200 y 520 px según la altura libre,
  y queda limitado por el ancho del contenedor. En ventanas muy bajas conserva
  legibilidad y permite desplazamiento vertical: no se corta contenido para
  imponer una pantalla sin scroll.
- `ResizeObserver` mantiene al robot sobre su casilla al cambiar el tamaño del
  tablero. No se modifica el estado de la partida ni sus reglas de puntuación.
- Los resultados pasan al flujo normal para evitar recorte de sus acciones.
- Los enlaces de proyección antiguos no se eliminan ni se amplían sus permisos.
- No hay modelos nuevos, migraciones propias ni dependencias nuevas del proyecto.

## Comprobaciones automáticas

107 pruebas Django con SQLite temporal: OK. 12 pruebas Node (pantalla y audio): OK.
Incluyen rechazo de Fullscreen, salida, Escape, activación repetida y cálculo de
altura del tablero. `git diff --check`: sin errores.

La validación visual interactiva no se completó en el entorno de preparación:
el navegador local no estaba disponible y su descarga fue bloqueada. Estos
resultados no equivalen a validar geometría real, Safari o dispositivos móviles.
Eunice debe ejecutar la matriz siguiente antes de aprobar/fusionar el PR.

## Matriz de aceptación manual

Probar al menos 1366×768, 768×1024, 360×800 y 844×390; añadir zoom al 200%.
Usar cuentas de prueba y PostgreSQL local.

1. Inicio: navegación en filas sin barra horizontal; acceso a todos los enlaces y
   a Cerrar sesión. Formularios, panel de permisos y consulta siguen utilizables.
2. Dinámico: iniciar, contar 25 casillas y verificar inicio/meta; activar pantalla
   completa. Misma URL, una sola pestaña, mismo intento y controles visibles.
3. Salir con Escape y con el botón: se restablecen navegación y distribución.
   Repetir tres veces y cambiar tamaño/orientación durante la partida.
4. Mostrar/ocultar solución, confirmar meta y responder; verificar que la partida
   sigue funcionando. Probar otro intento con virus y llegar al resultado.
5. Individual: responder y verificar posición del robot tras ampliar y salir;
   comprobar resultados y reintento. Activar/desactivar música.
6. En pantalla baja se admite desplazamiento VERTICAL; no se admite recorte de
   casillas, botones fuera de alcance ni desplazamiento horizontal de toda la página.
7. Consulta: no obtiene controles nuevos por estos cambios; no puede modificar
   registros sin permisos. La interfaz continúa respetando el PR de Paty.
8. Recarga Ctrl+F5, repetir en Chrome/Edge y, si se dispone, un teléfono real.

Anotar navegador, tamaños y resultado real; adjuntar capturas de prueba al PR.
No afirmar aprobadas las comprobaciones que no se hayan realizado.
