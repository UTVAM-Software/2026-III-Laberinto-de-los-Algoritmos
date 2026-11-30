# Consulta y permisos delegados

## Alcance

El administrador crea una cuenta de consulta desde `/accesos/administrar/`.
El administrador o un profesor asigna permisos a esa cuenta sobre los registros
propiedad de un profesor. Un profesor solo puede gestionar sus propias
asignaciones y no puede delegar capacidades que no posee.

Una cuenta puede tener asignaciones con varios profesores. Para cada profesor
se conceden por separado Consultar, Crear, Editar y Archivar/retirar en grupos,
alumnos y preguntas. Historial y resultados solo permite Consultar. Las nuevas
asignaciones preseleccionan consulta; una cuenta sin asignaciones no ve registros.
No existen roles rígidos llamados director o asistente.

## Arquitectura y autorización

- `ConsultationProfile` identifica las cuentas de consulta/colaboración.
- `AccessGrant` vincula cuenta, profesor y permisos Django de una lista explícita.
  No otorga permisos globales al usuario. La pareja cuenta/profesor es única.
- `AccessEvent` registra actor, profesor, objeto, acción y fecha. Los cambios de
  permisos conservan también los identificadores anteriores y posteriores.
- `accesos/policy.py` filtra consultas por propietario y evalúa permisos efectivos.
- Las vistas verifican permisos en el servidor y filtran identificadores ajenos.
  Ocultar botones es una mejora de interfaz, no el mecanismo de seguridad.
- Las modificaciones y la revocación bloquean la misma asignación dentro de una
  transacción PostgreSQL. Revocar afecta a las solicitudes siguientes; no elimina
  información que el usuario ya hubiera visto.
- Formularios de escritura usan CSRF; no aceptan un propietario enviado por el
  navegador. Selecciones de grupos quedan limitadas al profesor asignado.
- Consultar partidas no invoca servicios que avancen la partida ni revela tokens,
  códigos de invitación o vinculación. Solo muestra respuestas ya registradas.
- Archivar conserva registros e historial. Las preguntas se retiran; editar una
  pregunta la devuelve a borrador. Las cuentas independientes de alumnos no se
  archivan desde este panel. No se delega publicar preguntas ni dirigir partidas.
- Las cuentas de consulta no deben recibir grupos Profesor/Alumno, staff o
  superusuario: sus permisos se configuran en Accesos y permisos. El formulario
  administrativo de la aplicación impide esa combinación.
- Reejecutar `seed_initial` conserva los permisos de grupos ya existentes.

## Instalación y operación

Ejecutar `python manage.py migrate` antes de iniciar la aplicación: se agregan
las tablas de accesos y auditoría, sin sustituir la base ni eliminar sus datos.
No hay dependencias nuevas. Las pruebas nuevas están en `accesos/tests.py`.
El CSS nuevo organiza tarjetas y formularios en columnas adaptables y en una
columna en pantallas estrechas; debe verificarse en navegador a 360 y 1280 px.

El administrador crea cuentas; los profesores asignan o revocan acceso a cuentas
existentes. Para supervisar varios profesores, crear una asignación por profesor.
No se concede automáticamente acceso a profesores futuros ni al banco global
sin propietario. La conversión de cuentas antiguas con otro rol no está incluida.

## Validación del paquete

Base: commit `40693c7`. Se ejecutaron 107 pruebas Django con SQLite temporal:
resultado OK; `makemigrations --check --dry-run`: sin cambios pendientes.
La prueba SQLite no valida bloqueos concurrentes de PostgreSQL. La integración
con PostgreSQL y las pruebas visuales/manuales corresponden a la validación local
antes del PR. No se afirma haber validado producción ni todos los navegadores.

Evidencias sugeridas: cuenta en consulta sin botones de escritura; habilitar Crear
grupos; grupo creado en el ámbito correcto; revocar y comprobar bloqueo; otro
profesor sin acceso; vista móvil. No incluir contraseñas, tokens ni archivos `.env`.
