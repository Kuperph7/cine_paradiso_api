# Informe general del proyecto Cine Paradiso

**Proyecto analizado:** `cine_paradiso_api`  
**Fecha del análisis:** 30 de noviembre de 2026  
**Objetivo del documento:** servir como guía de estudio y como base para una exposición oral general del proyecto.

---

## 1. Resumen ejecutivo

Cine Paradiso es un sistema web para administrar un cine y vender entradas. El backend permite que un cliente se registre, consulte la cartelera, elija una función y sus butacas, retenga temporalmente esos lugares, agregue servicios, simule el pago y reciba entradas con códigos QR. También permite cancelar compras dentro de las reglas definidas.

El rol administrador puede mantener películas, funciones, salas y servicios, consultar estadísticas e inspeccionar un QR en el ingreso.

Técnicamente, el repositorio implementa una **API REST en Python con Flask**, una base relacional **MySQL/InnoDB**, autenticación con **JWT**, consultas SQL explícitas y una arquitectura separada por capas. El entorno completo se levanta con **Docker Compose** e incluye API, base de datos, frontend y un servidor SMTP local Mailpit.

La parte técnicamente más importante es el flujo de reservas. Las butacas no se venden directamente: primero se retienen por cinco minutos, luego se inicia un pago que amplía el plazo otros cinco minutos y solamente cuando el pago simulado se aprueba se confirma la compra y se emiten las entradas. Las operaciones sensibles usan transacciones y bloqueos de filas para impedir que dos personas compren la misma butaca.

Una forma breve de presentar el proyecto sería:

> Cine Paradiso es una API REST para la gestión y venta de entradas de cine. Está construida con Flask y MySQL, separada en rutas, validadores, servicios y repositorios. Su punto central es un checkout transaccional con reservas temporales, control de concurrencia, pago idempotente y emisión de entradas con QR. Incluye autenticación por roles, administración de cartelera e integración con TMDB y correo electrónico.

---

## 2. Problema que resuelve

El sistema busca resolver dos necesidades principales.

### Para el cliente

- Crear una cuenta e iniciar sesión.
- Consultar películas y funciones disponibles.
- Filtrar la cartelera por local, fecha, formato, idioma y categoría.
- Consultar el mapa y la disponibilidad de butacas.
- Retener butacas durante el checkout.
- Agregar productos o servicios, incluido estacionamiento.
- Iniciar y simular un pago.
- Obtener entradas identificadas por QR.
- Consultar compras y entradas propias.
- Cancelar una compra cuando todavía se encuentra dentro del plazo permitido.

### Para el administrador

- Administrar películas y sus categorías.
- Consultar e importar información desde TMDB.
- Crear y modificar salas y sus butacas.
- Programar, reprogramar o cancelar funciones.
- Administrar servicios adicionales.
- Consultar indicadores de ocupación, ventas y cancelaciones.
- Validar el QR de una entrada en el acceso.

---

## 3. Qué tecnologías se usan y por qué

| Tecnología o decisión | Uso en el proyecto | Motivo |
| --- | --- | --- |
| Python 3.12 | Lenguaje del backend | Sintaxis simple, ecosistema amplio y buen soporte para APIs y pruebas. |
| Flask 3 | API HTTP | Es un framework liviano que permite definir endpoints y organizar módulos sin imponer una estructura demasiado rígida. |
| Blueprints de Flask | Agrupación de rutas | Separan autenticación, cartelera, reservas, compras, entradas y administración. |
| MySQL 8 / InnoDB | Persistencia | El dominio es relacional y necesita claves foráneas, restricciones, transacciones y bloqueos de filas. |
| `mysql-connector-python` | Acceso a MySQL | Ejecuta SQL parametrizado directamente. No se usa un ORM. |
| JWT con PyJWT | Autenticación stateless | El backend puede verificar identidad y rol sin guardar una sesión de servidor. |
| Werkzeug Security | Hash de contraseñas | Evita almacenar contraseñas en texto plano y permite verificarlas de forma segura. |
| `python-dotenv` | Configuración local | Carga secretos, credenciales y configuración desde variables de entorno. |
| `requests` | Cliente HTTP | Consulta el catálogo externo de películas TMDB. |
| `qrcode` y Pillow | Generación de QR | Convierte el token único de cada entrada en una imagen PNG. |
| SMTP y Mailpit | Envío y prueba de correos | Permite adjuntar los QR de las entradas y probar los mensajes localmente. |
| `zoneinfo` y `tzdata` | Fechas y zonas horarias | Distingue la hora local de Buenos Aires de los vencimientos internos en UTC. |
| Pytest | Pruebas | Verifica validaciones, errores, QR y, con MySQL real, concurrencia y atomicidad. |
| Docker y Docker Compose | Ejecución reproducible | Levanta API, MySQL, frontend y correo con versiones y dependencias controladas. |
| OpenAPI/Swagger | Contrato de la API | Documenta recursos, cuerpos, respuestas y códigos HTTP, aunque actualmente hay diferencias con algunas rutas implementadas. |

### ¿Por qué SQL directo y no un ORM?

El código necesita controlar explícitamente transacciones, `SELECT ... FOR UPDATE`, restricciones e instrucciones específicas de MySQL. SQL directo hace visibles esas decisiones y es útil para estudiar concurrencia. La contrapartida es que existe más código manual y un cambio de esquema puede desincronizar consultas con mayor facilidad.

---

## 4. Arquitectura general

La aplicación usa una arquitectura por capas:

```mermaid
flowchart LR
    U[Cliente o administrador] --> F[Frontend Flask]
    F -->|HTTP y JSON| R[Rutas / Blueprints]
    R --> V[Validadores]
    R --> S[Servicios / negocio]
    S --> P[Repositorios / SQL]
    P --> DB[(MySQL / InnoDB)]
    S --> T[TMDB]
    S --> E[SMTP / Mailpit]
    S --> Q[Generador QR]
```

### Responsabilidad de cada capa

1. **Rutas (`app/routes`)**
   - Reciben la petición HTTP.
   - Extraen parámetros, JSON y encabezados.
   - Exigen autenticación cuando corresponde.
   - Delegan la validación y el caso de uso.
   - Devuelven JSON y un estado HTTP.

2. **Validadores (`app/validators`)**
   - Verifican tipos, campos requeridos y campos desconocidos.
   - Controlan formatos de fecha, identificadores, cantidades y valores permitidos.
   - Rechazan el pedido antes de acceder a la base si su forma es inválida.

3. **Servicios (`app/services`)**
   - Contienen reglas de negocio.
   - Coordinan varios repositorios.
   - Abren y confirman o revierten transacciones.
   - Deciden códigos de error de dominio.
   - Coordinan integraciones externas.

4. **Repositorios (`app/repositories`)**
   - Encapsulan las consultas SQL.
   - Trabajan con cursores y parámetros `%s`.
   - Aplican bloqueos de fila cuando el servicio lo necesita.

5. **Integraciones (`app/integrations`)**
   - TMDB para buscar y completar películas.
   - SMTP para correos.
   - Generación de token e imagen QR.

6. **Base de datos (`sql`)**
   - Define tablas, claves foráneas, índices y datos iniciales.
   - Agrega categorías, formatos y el modelo de reservas temporales.

La aplicación se crea mediante el patrón **application factory**: `create_app()` construye Flask, carga configuración, registra Blueprints y añade manejadores uniformes de error. Esto facilita crear la aplicación con otra configuración durante las pruebas.

---

## 5. Organización del repositorio

```text
cine_paradiso_api/
├── app/
│   ├── routes/          Endpoints HTTP
│   ├── validators/      Validación de entrada
│   ├── services/        Casos de uso y reglas de negocio
│   ├── repositories/    Consultas SQL
│   ├── integrations/    TMDB, email y QR
│   ├── config.py        Variables de entorno
│   ├── db.py            Creación de conexiones MySQL
│   ├── security.py      JWT, identidad y roles
│   └── errors.py        Contrato uniforme de errores
├── sql/                 Esquema, migraciones y datos de prueba
├── tests/               Pruebas unitarias y de integración
├── docs/                Swagger, modelos y documentación
├── compose.yaml         Orquestación local
├── Dockerfile           Imagen de la API
├── requirements.txt     Dependencias
└── run.py               Punto de entrada
```

---

## 6. Modelo de dominio y base de datos

### Entidades principales

| Entidad | Responsabilidad |
| --- | --- |
| `usuarios` | Identidad, email, contraseña hasheada, rol y estado. |
| `locales` | Sedes físicas del cine. |
| `salas` | Salas pertenecientes a un local, con filas y butacas por fila. |
| `butacas` | Asientos físicos de una sala. |
| `peliculas` | Datos propios o importados desde TMDB. |
| `categorias` | Clasificación múltiple de películas. |
| `peliculas_categorias` | Relación muchos a muchos entre películas y categorías. |
| `funciones` | Una película proyectada en una sala, fecha y hora, con precio, formato e idioma. |
| `butacas_funcion` | Estado de cada butaca para una función concreta. |
| `reservas` | Retención temporal de butacas de un usuario para una función. |
| `compras` | Operación económica y sus totales. |
| `entradas` | Ticket emitido para una butaca, con token QR y estado. |
| `servicios` | Productos adicionales ofrecidos. |
| `compras_servicios` | Servicios y cantidades agregados a una compra. |
| `reservas_estacionamiento` | Tabla prevista para ocupaciones de estacionamiento; el código actual calcula la disponibilidad principalmente desde compras y servicios. |

### Relaciones más importantes

```text
Local 1 ── N Sala 1 ── N Butaca
                   └── N Función N ── 1 Película
Película N ── N Categoría

Usuario 1 ── N Reserva N ── 1 Función
Reserva 1 ── N ButacaFunción

Usuario 1 ── N Compra N ── 1 Función
Compra 1 ── N Entrada N ── 1 ButacaFunción
Compra 1 ── N CompraServicio N ── 1 Servicio
```

### Restricciones que preservan integridad

- Email único por usuario.
- Nombre de local único.
- Nombre de sala único dentro de un local.
- Coordenada de butaca única dentro de una sala.
- Una función no puede repetir exactamente sala, fecha y hora.
- Una combinación función–butaca es única.
- El código QR es único.
- Una compra solo puede asociarse una vez a una reserva.
- Una columna generada e índice único impiden tener dos entradas activas para la misma butaca de función.

La base protege la integridad estructural; reglas como fechas futuras, estados, precios y permisos se validan en Flask.

---

## 7. Autenticación, autorización y seguridad

### Registro

1. La ruta recibe nombre, email y contraseña.
2. El validador comprueba formato y longitud mínima.
3. El servicio normaliza el email a minúsculas.
4. La contraseña se transforma con `generate_password_hash`.
5. El usuario se crea siempre con rol `cliente`.
6. La restricción única de email actúa como última defensa ante registros concurrentes.

### Inicio de sesión

1. Se busca el usuario por email.
2. `check_password_hash` valida la contraseña.
3. Se genera un JWT firmado con HS256.
4. El token contiene `usuario_id`, `email`, `rol` y vencimiento.
5. El token dura cuatro horas.

### Autorización

El cliente envía:

```http
Authorization: Bearer <token>
```

Los helpers de seguridad permiten:

- Obtener una identidad opcional para endpoints públicos con capacidades extra para administradores.
- Exigir cualquier usuario autenticado.
- Exigir acceso a compras o entradas.
- Exigir específicamente rol administrador.

### Alcance y límites de la solución

- El logout es stateless: devuelve `204` y el frontend debe borrar el token.
- No existe lista de revocación ni refresh token.
- Los roles se leen del token hasta que vence.
- Los secretos y credenciales se esperan en variables de entorno.
- El contenedor de la API corre con un usuario del sistema no privilegiado.
- Las consultas usan parámetros y no concatenan datos de usuario como valores SQL.

---

## 8. Flujos principales

### 8.1. Consulta de cartelera

1. El usuario solicita `GET /cartelera`.
2. Puede enviar local, fecha, formatos, idiomas o categorías.
3. Los validadores rechazan filtros desconocidos o inválidos.
4. El repositorio busca películas activas con funciones programadas.
5. El backend devuelve la lista serializada como JSON.
6. El usuario consulta el detalle de la película y luego las funciones.
7. `GET /funciones/{id}/butacas` arma el mapa de asientos para esa función.

La separación entre `butacas` y `butacas_funcion` es fundamental: la primera representa el asiento físico; la segunda, su estado en una proyección determinada.

### 8.2. Compra segura: reserva, pago y emisión

Este es el flujo central del sistema.

```mermaid
stateDiagram-v2
    [*] --> Retenida: reservar butacas / 5 min
    Retenida --> Cancelada: cancelar reserva
    Retenida --> Vencida: vence el plazo
    Retenida --> PagoEnProceso: iniciar pago / 5 min nuevos
    PagoEnProceso --> PagoRechazado: pago cancelado
    PagoEnProceso --> Vencida: vence el pago
    PagoEnProceso --> Vendida: pago aprobado
    Vendida --> [*]: compra confirmada y entradas emitidas
```

#### Paso 1: retención de butacas

El cliente llama a `POST /funciones/{funcion_id}/reservas` con una lista de butacas.

El backend:

- Verifica que la función exista, esté programada, sea futura y tenga sala y película activas.
- Comprueba que todas las butacas pertenezcan a la sala.
- Bloquea filas de butacas en orden estable.
- Verifica ocupaciones vigentes.
- Crea una reserva UUID.
- Marca todas las butacas como `retenida` durante cinco minutos.
- Confirma todo junto o no confirma nada.

Si el mismo usuario repite exactamente el pedido durante el plazo, recupera la misma reserva en lugar de crear otra. Consultar o repetir no extiende su vencimiento.

#### Paso 2: recuperación o cancelación

- `GET /reservas/{id}` consulta una reserva propia.
- `GET /reservas/activa` recupera un checkout en curso.
- `DELETE /reservas/{id}` cancela una reserva todavía retenida.
- Una reserva ajena devuelve `403`.
- Una reserva vencida devuelve `410`.

#### Paso 3: inicio del pago

El cliente llama a `POST /reservas/{id}/pagos` e incluye:

- Medio de pago.
- Servicios seleccionados.
- Encabezado `Idempotency-Key`.

El backend vuelve a validar la reserva, los servicios y la capacidad de estacionamiento. Después crea una compra en estado `pendiente_pago`, cambia la reserva a `pago_en_proceso` y otorga cinco minutos nuevos.

La clave de idempotencia evita duplicar el intento si el cliente reenvía la misma petición por un timeout o problema de red.

#### Paso 4: resolución simulada

La demo usa `POST /reservas/{id}/pagos/simular`.

- Si el resultado es `cancelado`, la compra queda fallida y las butacas se liberan.
- Si el resultado es `aprobado`, una única transacción:
  - vuelve a comprobar la vigencia;
  - vende todas las butacas;
  - confirma la compra;
  - crea una entrada por butaca;
  - asigna un token QR único a cada entrada;
  - marca la reserva como vendida.

Después del `commit`, se intenta enviar el correo. Por lo tanto, un error SMTP no revierte una compra que ya fue confirmada.

`POST /compras` permanece deshabilitado y responde `409`: la compra directa fue reemplazada por este flujo seguro.

### 8.3. Vencimientos sin tarea programada

No hay un cron que libere filas cada segundo. La fuente de verdad es `expira_en`, comparada con `UTC_TIMESTAMP()` en cada operación.

Esto se llama **expiración lógica**:

- Una reserva vencida deja de bloquear aunque su fila todavía exista.
- La siguiente operación relevante la marca como vencida y reutiliza la butaca.
- Se evita depender de un proceso de fondo.

### 8.4. Cancelación de una compra confirmada

El usuario envía `PATCH /compras/{id}` con estado `cancelada` y un motivo opcional.

El servicio:

1. Bloquea la compra.
2. Comprueba que pertenezca al usuario, salvo que opere un administrador.
3. Exige que esté confirmada.
4. Exige al menos una hora antes de la función.
5. Rechaza la cancelación si alguna entrada ya fue utilizada.
6. Marca compra y entradas como canceladas.
7. Libera las butacas.
8. Conserva el historial; no borra los registros.

La baja lógica permite auditar ventas y cancelaciones y mantiene válidas las estadísticas históricas.

### 8.5. Validación de QR

1. Un administrador envía el código y la función a `/admin/entradas/validar`.
2. El sistema busca una entrada con ese QR y esa función.
3. Rechaza entradas inexistentes, canceladas o ya utilizadas.
4. Ejecuta un `UPDATE` condicionado a que el estado siga siendo `emitida`.
5. Si otra validación simultánea se adelantó, el número de filas actualizadas es cero y se devuelve conflicto.
6. Si tiene éxito, la entrada pasa a `utilizada` y se registra la fecha.

### 8.6. Administración de cartelera

El administrador puede:

- Buscar películas en TMDB por título.
- Obtener el detalle externo y mapear géneros de TMDB a categorías locales.
- Crear o editar películas.
- Programar funciones futuras.
- Crear salas y generar automáticamente sus coordenadas de butacas.
- Cambiar dimensiones de una sala, reactivando, creando o desactivando butacas según corresponda.
- Crear, editar o dar de baja servicios.

Al programar una función se valida que película y sala estén activas y que no exista otra función con el mismo horario exacto en la misma sala. El sistema no calcula actualmente el solapamiento usando la duración de la película; impide solamente el mismo instante de inicio.

### 8.7. Estadísticas

El módulo administrativo intenta calcular:

- Ocupación por función.
- Ocupación agregada por película.
- Ventas por género.
- Entradas vendidas por franja de tres horas.
- Funciones canceladas.
- Compras canceladas y motivos.
- Resumen con ocupación promedio, género y franja más vendidos.

Esta sección tiene inconsistencias técnicas detalladas en el apartado de estado actual y no debería presentarse como completamente estable sin corregirlas y volver a probarla.

---

## 9. Concurrencia, transacciones e integridad

### Problema

Dos usuarios pueden observar una butaca libre y tratar de reservarla casi al mismo tiempo. Una simple consulta seguida de un `INSERT` no alcanza, porque ambos podrían leer el mismo estado antes de que alguno escriba.

### Solución aplicada

- MySQL con InnoDB.
- Transacciones explícitas.
- Bloqueos `FOR UPDATE`.
- Butacas procesadas en orden estable para reducir interbloqueos.
- Restricción única `(funcion_id, butaca_id)`.
- Verificación de cantidad de filas actualizadas.
- Rollback ante cualquier fallo.
- Clave idempotente al iniciar el pago.
- Índice único sobre una columna generada para evitar dos entradas activas sobre una misma butaca de función.

### Propiedad obtenida

La selección múltiple es **atómica**: o se reservan todas las butacas elegidas o no se reserva ninguna. Si dos usuarios compiten por la misma butaca, solamente uno debe recibir éxito y el otro recibe `409 BUTACA_NO_DISPONIBLE`.

Las pruebas de integración fueron diseñadas específicamente para comprobar esta carrera usando dos hilos y un MySQL/InnoDB real.

---

## 10. Estados del dominio

### Reserva

- `retenida`
- `pago_en_proceso`
- `vendida`
- `cancelada`
- `vencida`
- `pago_rechazado`

### Compra

- `pendiente_pago`
- `confirmada`
- `cancelada`
- `fallida`

### Entrada

- `emitida`
- `utilizada`
- `cancelada`

### Butaca para una función

- `disponible`
- `retenida`
- `pago_en_proceso`
- `vendida`

El repositorio conserva compatibilidad con nombres anteriores como `reservada` y `ocupada` durante algunas migraciones y consultas.

---

## 11. API implementada, agrupada por uso

La siguiente tabla refleja principalmente las rutas del código actual, no solamente el Swagger.

### Públicas o con autenticación opcional

| Método | Ruta | Función |
| --- | --- | --- |
| GET | `/health` | Salud del contenedor de API. |
| GET | `/cartelera` | Películas publicadas con filtros. |
| GET | `/cartelera/{pelicula_id}` | Detalle de película. |
| GET | `/peliculas/{pelicula_id}` | Alias del detalle. |
| GET | `/funciones` | Funciones; el filtro de estado es administrativo. |
| GET | `/funciones/{funcion_id}` | Detalle de función. |
| GET | `/funciones/{funcion_id}/butacas` | Disponibilidad de butacas. |
| GET | `/categorias` | Categorías. |
| GET | `/servicios` | Servicios activos. |
| GET | `/servicios/{servicio_id}` | Detalle de servicio. |

### Autenticación

| Método | Ruta | Función |
| --- | --- | --- |
| POST | `/auth/register` | Registrar cliente. |
| POST | `/auth/login` | Obtener JWT. |
| POST | `/auth/logout` | Indicar al cliente que descarte el JWT. |
| GET | `/auth/perfil` | Perfil autenticado. |

### Cliente autenticado

| Método | Ruta | Función |
| --- | --- | --- |
| POST | `/funciones/{funcion_id}/reservas` | Retener butacas. |
| GET | `/reservas/activa` | Recuperar checkout. |
| GET | `/reservas/{reserva_id}` | Consultar reserva propia. |
| DELETE | `/reservas/{reserva_id}` | Cancelar retención. |
| POST | `/reservas/{reserva_id}/pagos` | Iniciar pago. |
| POST | `/reservas/{reserva_id}/pagos/simular` | Aprobar o cancelar pago de demo. |
| GET | `/compras` | Listar compras propias. |
| GET | `/compras/{compra_id}` | Ver compra. |
| PATCH | `/compras/{compra_id}` | Cancelar compra. |
| GET | `/mis-entradas` | Listar entradas propias. |
| GET | `/entradas/{entrada_id}` | Ver entrada propia. |

### Administrador

| Método | Ruta | Función |
| --- | --- | --- |
| GET/POST | `/admin/peliculas` | Listar o crear películas. |
| PATCH | `/admin/peliculas/{pelicula_id}` | Editar o desactivar película. |
| GET | `/admin/peliculas/externas` | Buscar en TMDB. |
| GET | `/admin/peliculas/externas/{id_externo}` | Detalle externo. |
| POST | `/funciones` | Programar función. |
| PATCH | `/funciones/{funcion_id}` | Modificar función. |
| GET/POST | `/salas` | Listar o crear salas. |
| PATCH | `/salas/{sala_id}` | Modificar sala. |
| POST/PATCH/DELETE | `/servicios...` | Administrar servicios. |
| GET/POST/PATCH/DELETE | `/admin/servicios...` | Implementación administrativa alternativa. |
| POST | `/admin/entradas/validar` | Validar QR. |
| GET | `/admin/estadisticas` | Consultar estadísticas. |

---

## 12. Validación y contrato de errores

Todos los errores intentan respetar la misma estructura:

```json
{
  "codigo": "BUTACA_NO_DISPONIBLE",
  "mensaje": "Butaca no disponible",
  "detalles": [
    {
      "campo": "general",
      "mensaje": "Una de las butacas fue retenida o vendida por otra operación."
    }
  ]
}
```

Uso de códigos HTTP:

- `400`: forma o valor inválido.
- `401`: falta autenticación o el token es inválido.
- `403`: identidad válida, pero sin permiso o sin propiedad del recurso.
- `404`: recurso inexistente.
- `409`: conflicto con estado, disponibilidad o unicidad.
- `410`: reserva vencida.
- `500`: error interno no controlado.

La diferencia entre `401` y `403` es una pregunta típica: `401` significa que no se acreditó correctamente la identidad; `403` significa que la identidad se conoce, pero no está autorizada.

---

## 13. Integraciones externas

### TMDB

Se usa para buscar películas y obtener título, sinopsis, póster, duración, géneros y clasificación argentina cuando se encuentra disponible. Las llamadas tienen timeout y convierten fallos HTTP o respuestas inválidas en errores de integración.

La clave se configura con `MOVIES_API_KEY`. El resto del backend puede funcionar sin ella; solamente fallan los endpoints del catálogo externo.

### Correo

Al confirmar la compra, el sistema genera una imagen PNG por entrada y la adjunta al email. En Docker, Mailpit permite inspeccionar los mensajes desde el navegador sin enviar correo real.

El envío ocurre luego de confirmar la transacción. Esta decisión prioriza no perder una venta válida por una falla de correo. En un sistema productivo convendría guardar el evento y reintentar el correo mediante una cola.

### QR

El QR contiene un token opaco como `QRCINE-...`, no los datos personales ni el detalle completo de la compra. El servidor conserva la autoridad para decidir si ese token es válido.

---

## 14. Despliegue y ejecución

Docker Compose define:

| Servicio | Responsabilidad |
| --- | --- |
| `db` | MySQL 8 y volumen persistente. |
| `api` | Backend Flask en el puerto interno 5000. |
| `frontend` | Aplicación web del repositorio hermano. |
| `mailpit` | SMTP y bandeja web de desarrollo. |
| `mysql_data` | Persistencia de la base. |

Orden de arranque:

1. MySQL inicia y ejecuta los scripts de `sql/` al crear el volumen.
2. El healthcheck espera que MySQL acepte conexiones.
3. Arranca la API.
4. El healthcheck consulta `/health`.
5. Arranca el frontend cuando la API está saludable.

Los datos persisten al ejecutar `docker compose down`; se eliminan con `docker compose down -v`.

El Dockerfile:

- Parte de `python:3.12-slim`.
- Instala dependencias.
- Copia la aplicación.
- Crea un usuario no privilegiado.
- Expone el puerto 5000.
- Ejecuta Flask escuchando en todas las interfaces del contenedor.

---

## 15. Estrategia de pruebas

### Pruebas sin base real

- Creación de la aplicación y existencia de rutas.
- Contrato uniforme de errores.
- JSON malformado y tipos inválidos.
- Autenticación ausente y permisos insuficientes.
- Conflicto de email, incluso la carrera detectada por el índice único.
- Validadores reutilizables.
- Servicios con repositorios reemplazados por mocks.
- Generación de QR PNG y adjuntos de correo.

### Pruebas con MySQL/InnoDB real

`tests/test_reservas_mysql.py` cubre:

- Dos usuarios concurrentes compitiendo por una butaca.
- Reserva vigente frente a reserva vencida.
- Reintento que no renueva el plazo.
- Selección múltiple todo-o-nada.
- Protección de reservas ajenas.
- Idempotencia del pago y la confirmación.
- Emisión de entradas al aprobar.
- Liberación al rechazar.
- Rechazo de una confirmación tardía.
- Rollback si falla la emisión de una entrada.

Estas pruebas deben ejecutarse contra MySQL real, no contra SQLite, porque el comportamiento de bloqueo y concurrencia forma parte de lo que se quiere verificar.

### Verificación realizada para este informe

- Se inspeccionaron código, SQL, pruebas, documentación y configuración.
- No se modificaron archivos existentes del proyecto.
- La sintaxis y la suite no pudieron ejecutarse en el entorno de análisis porque no había un comando `python` ni `pytest` disponible y los contenedores no estaban levantados.
- Por ese motivo, este informe no afirma que la suite esté pasando actualmente.

---

## 16. Qué está implementado y qué no

### Implementado o claramente desarrollado

- Registro, login, JWT y perfiles básicos.
- Cartelera, detalle, funciones y filtros.
- Disponibilidad de butacas.
- Gestión de películas, funciones, salas y servicios.
- Reservas temporales.
- Pago simulado con idempotencia.
- Compra, cancelación y liberación de butacas.
- Emisión y validación atómica de QR.
- Correo de entradas con QR adjuntos.
- Estadísticas diseñadas y parcialmente implementadas.
- Dockerización y datos iniciales.
- Pruebas del flujo crítico de reservas.

### Simulado o pendiente de producción

- El pago es ficticio; no hay pasarela ni webhook real.
- No se genera una factura fiscal ni un PDF real.
- No existe reembolso integrado al cancelar.
- No hay reintentos persistentes de email.
- No hay refresh/revocación de JWT.
- Las reseñas y puntuaciones del backlog no están implementadas.
- El historial específico de “películas vistas” no tiene un caso de uso propio.
- No se observa almacenamiento de póster subido; se trabaja con URL.
- La gestión de locales no tiene endpoints CRUD propios.

---

## 17. Estado actual y deuda técnica detectada

Esta sección es importante para no confundir el diseño buscado con el comportamiento garantizado por el código actual.

### 17.1. Swagger y rutas no están completamente sincronizados

Ejemplos:

- Swagger documenta `POST /auth/registro`, pero el código implementa `POST /auth/register`.
- Swagger ubica gestión de películas en `/peliculas`; el código administrativo la registra bajo `/admin/peliculas`.
- Swagger usa `/entradas`; el código lista en `/mis-entradas`.
- Swagger documenta `/entradas/validar`; el código implementa `/admin/entradas/validar`.
- Swagger declara `/estadisticas`; el código expone `/admin/estadisticas` y también genera accidentalmente el alias `/admin/admin/estadisticas`.
- Swagger declara `GET /salas/{id}`, pero esa ruta no está implementada.
- El login documentado usa `access_token`; la respuesta real usa `token`.
- La documentación mezcla los roles `usuario` y `cliente`.

Esto debería resolverse eligiendo un contrato único y ajustando código, frontend y pruebas al mismo tiempo.

### 17.2. Consultas de entradas desactualizadas respecto del esquema

Las consultas de listado y detalle en `entradas_repository.py` seleccionan `e.funcion_id` y `e.butaca_id`, pero la tabla `entradas` definida en el esquema no posee esas columnas. La relación correcta pasa por `compras.funcion_id` y `butacas_funcion.butaca_id`.

Consecuencia probable: `/mis-entradas` y `/entradas/{id}` fallan en tiempo de ejecución hasta corregir los `JOIN`.

### 17.3. Estadísticas: `fetchone()` frente a listas

Los repositorios de compras canceladas y funciones canceladas retornan `fetchone()`, mientras el servicio los recorre como colecciones de filas. Deben retornar `fetchall()` o el servicio debe tratar un único resultado.

### 17.4. Estadísticas: estado de entrada inconsistente

Las entradas nuevas se crean con estado `emitida`, pero algunas consultas estadísticas cuentan `vigente` o `utilizada`. Una entrada emitida y todavía no utilizada puede quedar fuera de la ocupación. Es necesario unificar el vocabulario de estados.

### 17.5. Dos configuraciones de correo

El correo de entradas usa `SMTP_*`, compatible con Mailpit. El correo de registro y una función de recibo heredada usan `MAIL_USER`/`MAIL_PASSWORD` y Gmail directo. Compose solamente configura la primera familia.

El registro captura ese error y no pierde al usuario, pero no enviará el correo de bienvenida en el entorno Docker actual salvo configuración adicional. Conviene unificar toda la integración SMTP.

### 17.6. Migraciones y volumen existente

Los scripts de `/docker-entrypoint-initdb.d` se ejecutan solamente al crear el volumen. Cambiar un SQL no migra automáticamente una base ya existente. El equipo necesita una estrategia de migraciones versionadas o recrear el volumen durante desarrollo.

### 17.7. Estado del árbol de trabajo durante el análisis

Había cambios locales previos y no confirmados en:

- `sql/04_reservas_temporales.sql`
- `sql/05_datos_de_prueba_estadisticas.sql`

Se preservaron sin modificación. Antes de rendir o demostrar el sistema conviene decidir si esos cambios son la versión definitiva, ejecutar la base desde cero y correr toda la suite.

---

## 18. Fortalezas del proyecto

- El dominio está dividido en módulos entendibles.
- El flujo de compra evita confirmar antes del pago.
- La concurrencia no se resuelve solamente en memoria: usa transacciones y restricciones reales.
- La idempotencia contempla reintentos de red.
- La selección múltiple es atómica.
- Los vencimientos tienen una fuente de verdad única en UTC.
- Se preserva el historial mediante estados en vez de borrados físicos.
- Los errores tienen un contrato consistente y códigos de dominio.
- La autorización diferencia operaciones públicas, propias y administrativas.
- Las integraciones están aisladas de las rutas.
- Hay pruebas específicas para los riesgos más delicados del checkout.
- Docker documenta y reproduce el entorno completo.

---

## 19. Riesgos y mejoras recomendadas

### Prioridad alta antes de una demo

1. Unificar Swagger con las rutas y respuestas reales.
2. Corregir las consultas de entradas.
3. Corregir `fetchone()`/`fetchall()` y los estados usados en estadísticas.
4. Levantar una base nueva aplicando todos los SQL en orden.
5. Ejecutar la suite completa dentro de Docker.
6. Probar manualmente el recorrido: registro → login → cartelera → reserva → pago → email → QR → cancelación.

### Mejoras posteriores

- Usar una herramienta de migraciones.
- Centralizar el manejo de conexiones y transacciones.
- Unificar la integración de correo.
- Agregar una cola o patrón outbox para emails.
- Integrar una pasarela real mediante webhook firmado.
- Agregar refresh tokens o sesiones revocables si el riesgo lo requiere.
- Validar usuario activo en operaciones autenticadas.
- Calcular superposición de funciones usando duración y tiempo de limpieza.
- Agregar observabilidad estructurada: logs, métricas y trazas.
- Completar pruebas de TMDB, cancelaciones, estadísticas y rutas administrativas.
- Ejecutar pruebas y análisis estático automáticamente en CI.

---

## 20. Preguntas típicas de defensa y respuestas

### “¿Por qué separaron rutas, servicios y repositorios?”

Porque cada capa cambia por motivos distintos. HTTP cambia por el contrato de API; las reglas cambian por negocio; SQL cambia por persistencia. Separarlas facilita probar, mantener y reemplazar detalles sin mezclar responsabilidades.

### “¿Cómo evitan vender dos veces una butaca?”

La función y la butaca forman una clave única en `butacas_funcion`. Además, el checkout usa transacciones, bloqueos `FOR UPDATE`, verificación de estados y un índice único sobre entradas activas. Ante una carrera, una operación confirma y la otra recibe conflicto.

### “¿Por qué existe una reserva antes de la compra?”

Porque el usuario necesita tiempo para elegir servicios y pagar sin que otra persona tome las butacas. La retención es temporal para no bloquear lugares indefinidamente.

### “¿Por qué cinco minutos por etapa?”

Es una regla de negocio adoptada por el equipo: cinco minutos para seleccionar y otros cinco al iniciar el pago. Cada transición actualiza la expiración.

### “¿Qué significa que el pago sea idempotente?”

Que reenviar la misma petición con la misma clave no crea otra compra. El cliente puede reintentar de forma segura si no sabe si la primera respuesta llegó.

### “¿Qué pasa si falla la creación de una entrada?”

La emisión ocurre dentro de la misma transacción que la confirmación. Una excepción provoca rollback: la compra sigue pendiente, las butacas no quedan vendidas y no se crea una confirmación parcial.

### “¿Qué pasa si falla el correo?”

La compra ya quedó confirmada. El error se registra, pero no se revierte la venta. En producción se debería reintentar el envío de forma asíncrona.

### “¿Por qué usan UTC para vencimientos?”

Porque un instante absoluto no debe depender de cambios o diferencias de zona horaria. La hora local se usa para mostrar y aplicar reglas del cine; UTC se usa para comparar expiraciones.

### “¿Por qué no borran una compra cancelada?”

Porque se necesita trazabilidad, auditoría y estadísticas. Se cambia su estado y se registra el motivo y la fecha.

### “¿Por qué JWT?”

Permite autenticar cada pedido sin una sesión almacenada en el backend. Es simple para una API, aunque requiere asumir que el token sigue válido hasta su vencimiento si no se implementa revocación.

### “¿Qué devuelve 409 y qué devuelve 410?”

`409` indica conflicto con el estado actual, por ejemplo una butaca ocupada. `410` indica que la reserva existió pero su plazo ya venció.

### “¿Qué parte es real y qué parte está simulada?”

La persistencia, las reservas, la concurrencia, los totales, las entradas y los QR son reales dentro de la aplicación. La resolución del pago se simula con un endpoint; no hay proveedor financiero ni webhook real.

### “¿Cuál es la decisión técnica más importante?”

Tratar la confirmación como una transición transaccional, no como una serie de escrituras independientes. Eso evita compras, butacas y entradas en estados parciales.

### “¿Qué mejorarían primero?”

Primero sincronizaría contrato y código, corregiría entradas y estadísticas, recrearía la base y ejecutaría todas las pruebas. Después incorporaría migraciones y reemplazaría el pago simulado por una integración real.

---

## 21. Guion sugerido para una exposición de cinco minutos

1. **Problema:** vender entradas, servicios y controlar el ingreso sin duplicar butacas.
2. **Usuarios:** cliente y administrador.
3. **Tecnología:** Flask, MySQL, JWT y Docker.
4. **Arquitectura:** rutas → validadores → servicios → repositorios → base.
5. **Modelo:** función une película, sala y horario; `butacas_funcion` representa disponibilidad.
6. **Flujo central:** retención de cinco minutos → pago idempotente → aprobación → compra y entradas QR.
7. **Consistencia:** transacciones, bloqueos e índices únicos.
8. **Seguridad:** contraseñas hasheadas, JWT, roles y recursos propios.
9. **Integraciones:** TMDB, SMTP y QR.
10. **Estado honesto:** pago simulado; contrato Swagger, entradas y estadísticas necesitan ajustes finales.

### Cierre sugerido

> El valor principal del proyecto no es solamente exponer endpoints, sino modelar correctamente el ciclo de vida de una entrada: desde una butaca libre, pasando por una retención temporal y un pago, hasta una entrada emitida, utilizada o cancelada, manteniendo consistencia incluso si hay dos usuarios concurrentes.

---

## 22. Checklist antes de rendir

- [ ] Resolver o documentar los cambios locales de los SQL.
- [ ] Recrear la base para aplicar el esquema completo.
- [ ] Levantar `db`, `api`, `frontend` y `mailpit`.
- [ ] Ejecutar `pytest` dentro del contenedor de API.
- [ ] Corregir o evitar en la demo las rutas de entradas desactualizadas.
- [ ] Corregir y probar estadísticas.
- [ ] Elegir las rutas definitivas y actualizar Swagger.
- [ ] Verificar registro y login con usuario cliente.
- [ ] Verificar acceso administrativo.
- [ ] Completar una reserva y un pago aprobado.
- [ ] Mostrar el correo y el QR en Mailpit.
- [ ] Validar el QR una vez y demostrar que el segundo intento falla.
- [ ] Cancelar una compra válida y comprobar que la butaca se libera.
- [ ] Preparar una explicación de transacciones, bloqueo e idempotencia.

