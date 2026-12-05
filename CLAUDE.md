# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Sistema web de facturación electrónica AFIP (Argentina): FastAPI + SQLAlchemy + Jinja2,
integrando los web services WSAA (autenticación), WSFEv1 (CAE) y el Padrón A5
(constancia de inscripción) vía `pyafipws`. La documentación de usuario está en
`README.md`; este archivo cubre lo que no es obvio leyendo un solo archivo.

## Entorno e instalación (puntos críticos, no obvios)

- **Usar siempre el intérprete del venv:** `.venv\Scripts\python.exe`. uvicorn
  necesita `--app-dir` apuntando a la raíz (o CWD = raíz) para encontrar `app`.
- **`pyafipws` NO se instala desde `requirements.txt`:** la versión de PyPI
  (`PyAfipWs`) es **Python 2** y no corre en Python 3. La versión Python 3 está en
  GitHub y se instala aparte y sin dependencias (las que fija rompen en 3.13):
  ```
  pip install --no-deps git+https://github.com/reingart/pyafipws.git@d595b072110accec9dae1ddb58165ab847b8520a
  ```
  Fijado a un commit (corre con acceso a las claves privadas AFIP): para
  actualizar, revisar el diff upstream y cambiar el SHA aquí, en
  `requirements.txt` y en el `ARG PYAFIPWS_REF` del `Dockerfile`.
  Sus dependencias de runtime (`future`, `pysimplesoap==1.8.22`, `httplib2`,
  `certifi`, `setuptools<74`) ya están en `requirements.txt`.
- **Shims para pyafipws en Python 3.12+** (patrón a repetir si se integra otro
  módulo de pyafipws):
  - `distutils` (lo importa `pysimplesoap`): se fija `setuptools<74`, que
    restituye el shim al arrancar el intérprete.
  - `configparser.SafeConfigParser` (lo importa `ws_sr_padron`): se restituye
    **antes del import** en `app/afip/padron_client.py`
    (`configparser.SafeConfigParser = configparser.ConfigParser`).
- **`bcrypt` directo, no `passlib`** (passlib quedó sin mantenimiento e
  incompatible con bcrypt 5.x). Ver `app/auth/security.py`.

## Comandos

```powershell
# Instalar (tras crear venv)
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --no-deps git+https://github.com/reingart/pyafipws.git@d595b072110accec9dae1ddb58165ab847b8520a

# Base de datos: crear 'facturas_afip' en MySQL, luego tablas + usuario admin
.\.venv\Scripts\python.exe scripts/init_db.py

# Registrar empresa emisora desde un .p12 (extrae .crt/.key y lee el CUIT del cert)
.\.venv\Scripts\python.exe scripts/preparar_certificado.py --p12 "ruta\cert.p12" [--password CLAVE]

# Levantar la app web
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir "<raiz-del-proyecto>"

# Emitir una Factura B de ejemplo (valida toda la cadena contra homologación)
.\.venv\Scripts\python.exe scripts/emitir_factura_ejemplo.py

# Prueba de humo contra homologación (autenticar + último autorizado)
.\.venv\Scripts\python.exe -m pytest -s tests/test_afip_homologacion.py

# Tests de seguridad (sin MySQL ni AFIP)
.\.venv\Scripts\python.exe -m pytest -q tests/test_seguridad.py

# Vulnerabilidades conocidas en dependencias (pip install pip-audit)
.\.venv\Scripts\python.exe -m pip_audit -r requirements.txt

# Lint / formato
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m black .
```

> `ruff` y `black` figuran en `requirements.txt`; `pytest` no — instalarlo
> aparte si hace falta correr `tests/test_afip_homologacion.py`:
> `pip install pytest`.

## Migraciones de esquema (no hay Alembic)

`Base.metadata.create_all` (desde `scripts/init_db.py`) **crea tablas nuevas pero
NO agrega columnas a tablas existentes**. Para cambios de esquema sobre una base
ya creada hay que ejecutar un `ALTER TABLE` one-off (script temporal con
`app.database.engine` + `sqlalchemy.text`, idempotente verificando
`SHOW COLUMNS`). Así se agregó `clientes.fecha_baja`.
`scripts/migrar_seguridad.py` (columnas `usuarios.intentos_fallidos`,
`bloqueado_hasta`, `version_sesion`) sigue ese patrón y es el único ALTER que
corre solo: lo invoca `init_db.py::main` **entre `create_all` y la primera
consulta ORM** (el modelo ya incluye las columnas en sus SELECT: consultar antes
de migrar da `Unknown column` y aborta el arranque del contenedor). Un ALTER
nuevo que deba aplicarse en los deploys va en ese mismo punto.

## Despliegue (Docker, producción)

`Dockerfile` + `docker-compose.yml` + `docker-entrypoint.sh` corren la app contra
una **MySQL externa** (no hay servicio de DB en el compose). Lo no obvio:

- **Dos plantillas de entorno:** `.env.example` (dev) y `.env.production.example`
  (Docker). Se copia la que corresponda a **`.env`**; compose lo inyecta vía
  `env_file` y **NO se hornea en la imagen** (está en `.dockerignore`).
- **Build multi-stage:** el *builder* instala `requirements.txt` + `pyafipws`
  desde GitHub (por eso necesita `git`); el *runtime* solo copia el venv y agrega
  `tzdata` (la lógica de fechas AFIP necesita `TZ=America/Argentina/Buenos_Aires`).
  pyafipws está fijado a un commit (`ARG PYAFIPWS_REF`).
- **TLS lo termina un proxy externo:** uvicorn corre con
  `--proxy-headers --forwarded-allow-ips "*"`. La cookie de sesión lleva `Secure`
  cuando `AFIP_MODO=produccion` (`settings.session_https_only`, ver
  `app/config.py` y `app/main.py`), así que **sin proxy HTTPS por delante no se
  puede loguear** (el navegador descarta la cookie silenciosamente; el síntoma
  es indistinguible de una contraseña incorrecta). El puerto se publica solo en
  `127.0.0.1:8000`. Si el modo AFIP debe ser `produccion` (validez fiscal real)
  pero el HTTPS del proxy todavía no está listo, `SESSION_COOKIE_SECURE=false`
  desacopla ambas cosas como parche temporal — la sesión viaja sin cifrar hasta
  que se resuelva el HTTPS, así que usarlo por el mínimo tiempo posible.
- **Estado persistente = bind mounts** (no versionar): `certs/`, `pdfs/`, `logs/`
  y el host `./afip_cache` → contenedor `/app/.afip_cache`. El `APP_UID` (build
  arg, default 1000) debe coincidir con el dueño de esas carpetas en el host.
- El **entrypoint corre `scripts/init_db.py` en cada arranque** (idempotente:
  tablas → `migrar_seguridad` → roles → admin). Fuera de `migrar_seguridad.py`
  **no hace ALTER TABLE** (ver "Migraciones de esquema"). También fuerza `chmod 600` en
  `certs/*.key|*.p12`.
- `SECRET_KEY` es **obligatoria** (>= 32 caracteres, sin placeholders): sin ella
  la app no arranca (validador en `app/config.py`). `init_db.py` solo crea el
  admin inicial si no hay ningún admin activo, y aborta si `ADMIN_PASSWORD` está
  vacía, es un placeholder o tiene menos de 12 caracteres.
- Healthcheck contra `GET /health` (`app/main.py`).

```powershell
docker compose build
docker compose up -d
docker compose config --quiet   # validar el compose sin levantar nada
```

## Arquitectura

Capas (de afuera hacia adentro): **routers** (web) → **services** (negocio) →
**afip** (protocolo AFIP) → `pyafipws`. Más **models** (ORM) y **auth**.

### Configuración dirigida por entorno (`app/config.py`)
`Settings` (pydantic-settings) lee `.env`. **`AFIP_MODO`** (`homologacion` |
`produccion`) resuelve automáticamente las URLs de WSAA/WSFEv1/Padrón A5 — el
resto del código nunca hardcodea URLs ni alterna entornos manualmente. `settings`
también expone `database_url`, `certs_path`, `pdfs_path`, etc.

### Capa AFIP aislada (`app/afip/`) — el núcleo
- `wsaa_client.autenticar(cuit, cert_rel, key_rel, servicio="wsfe")` devuelve un
  `TicketAcceso(token, sign, cuit)`. El Ticket de Acceso lo **cachea pyafipws en
  `.afip_cache/`** (válido ~12 h), un TA **por servicio**; no se re-autentica por
  operación.
- `wsfe_client`: `proximo_numero()` (CompUltimoAutorizado+1) y
  `emitir_comprobante(ticket, SolicitudCAE) -> ResultadoCAE`. Las dataclasses
  `SolicitudCAE`, `AlicuotaIva`, `CmpAsociado`, `ResultadoCAE` son la frontera
  tipada con pyafipws. Las fechas se pasan como `YYYY-MM-DD` y se convierten a
  `YYYYMMDD` internamente.
- `padron_client`: `consultar_constancia(ticket, cuit) -> DatosPadron` envuelve
  `WSSrPadronA5` (servicio **`ws_sr_constancia_inscripcion`** — el TA se pide con
  ese nombre de servicio, NO `wsfe`, y requiere **delegación propia** en el
  Administrador de Relaciones de AFIP). El `cat_iva` que devuelve AFIP usa los
  **mismos ids** que `COND_IVA_RECEPTOR_*`. En homologación el padrón tiene solo
  CUIT de prueba: los reales devuelven el SoapFault "No existe persona con ese
  Id" (se traduce a `AfipValidationError` "no encontrado", no a error de conexión).
- `constants.py`: códigos AFIP legibles y los mappers
  `iva_id_desde_porcentaje()`, `condicion_iva_receptor_id()` (texto→id) y
  `condicion_iva_receptor_texto()` (id→texto, para el padrón).
- `exceptions.py`: jerarquía `AfipError` → `AfipAuthError` /
  `AfipConnectionError` / `AfipValidationError` (esta última lleva
  `errores`/`observaciones` de AFIP).

### Flujo de emisión (`app/services/facturacion.py::emitir_factura`)
Orquesta todo: calcula neto/IVA/total **agrupando por alícuota** → autentica (TA
cacheado) → obtiene número → solicita CAE → **persiste el Comprobante + ítems solo
si AFIP aprobó** → genera el PDF (fallo de PDF no invalida el CAE). Reglas clave:
- **Factura C** (Monotributo, `LETRA_COMPROBANTE=="C"`): no discrimina IVA
  (`ivas=[]`, `imp_neto == total`).
- **Notas de crédito/débito**: requieren `cbte_asociado_id` (se valida en
  `emitir_factura`, antes de autenticar); arma un `CmpAsociado` que se traduce
  a `AgregarCmpAsoc`.
- **RG 5616 (obligatorio):** `condicion_iva_receptor_id` se deriva del texto
  `Cliente.condicion_iva` y se envía en `CrearFactura`. Si falta, AFIP rechaza con
  la observación **10246**.
- La **numeración la asigna AFIP**, no la base; se persiste recién tras el CAE.
- El **precio unitario** de cada línea viene del formulario (editable); si llega
  vacío/0 cae al `precio_unitario` del producto. Clientes con `fecha_baja` no
  pueden facturarse (guarda en el servicio + filtro en el form).

### Datos (`app/models/`)
Multiempresa: `Empresa` guarda `cert_path`/`key_path` **relativos a `certs/`** (la
base solo guarda la ruta; los PEM viven en disco). Cada `Empresa` tiene uno o más
`PuntoVenta` (`empresa.puntos_venta`, `UniqueConstraint(empresa_id, numero)`); al
crear la empresa se le da de alta un punto de venta "Principal", y **desde la
pantalla de edición de empresa** (`routers/empresas.py::crear_punto_venta` /
`actualizar_punto_venta`) se pueden agregar más o desactivarlos, sin borrarlos
físicamente. El formulario de emisión (`routers/facturas.py`) elige entre los
puntos de venta **activos** de la empresa seleccionada —
`emitir_factura`/`numeracion.siguiente_numero` reciben `punto_venta` como
parámetro, nunca hardcodeado. `Comprobante` guarda CAE,
vencimiento, resultado, `cbte_asociado_id` (autoreferencia para NC/ND) y `fecha`
como **string `"YYYY-MM-DD"`** (las agregaciones del dashboard agrupan por mes con
`substr(fecha,1,7)` y filtran rangos lexicográficamente). Bajas **lógicas**:
`Cliente.fecha_baja` (datetime NULL = activo) y flags `activo` en
`Empresa`/`Producto` — los combos de emisión filtran por ellos, nunca se borra
físicamente.

### Estadísticas (`app/services/estadisticas.py` + `/dashboard`)
Una sola query agrupa por mes+cliente; **las notas de crédito restan**
(`case` sobre `tipo_cbte in NOTAS_CREDITO`), solo comprobantes con CAE. El filtro
de período es **calendario en curso** (mensual/trimestral/semestral/anual) con
límite superior exclusivo. Los gráficos son Chart.js por CDN con los datos
embebidos vía `tojson` (sin endpoint JSON).

### Reportes (`app/routers/reportes.py` + `app/services/{reportes,estado_cuenta,excel_service}.py`)
Tres reportes, cada uno con vista web + descarga en **PDF** (`pdf_service.py`) y
**XLSX** (`excel_service.py`, openpyxl):
- **Reporte de facturas** (`/reportes/facturas`): `reportes.buscar_comprobantes`
  filtra por rango de fechas (inclusive) + cliente/empresa opcionales; incluye
  todos los tipos (facturas y NC/ND) sin netear — la columna "Tipo" ya las
  distingue.
- **Estado de cuenta por cliente** (`/reportes/estado-cuenta`):
  `estado_cuenta.calcular_estado_cuenta` arma saldo anterior (comprobantes con
  CAE antes del período) + movimientos del período con **saldo corriente
  acumulado** línea a línea; mismo criterio que `estadisticas.py` — solo
  comprobantes con CAE, notas de crédito restan.
- **Listado de clientes** (`/reportes/clientes`): `reportes.buscar_clientes`
  filtra por texto libre (razón social o nro. de documento, `.ilike()` de
  SQLAlchemy — en MySQL compila a `lower(col) LIKE lower(patrón)`, no al
  operador `ILIKE` de Postgres), empresa y estado
  (`"activos" | "inactivos" | "todos"`, según `Cliente.fecha_baja`); sin
  filtro de fecha.
- Los tres routers reusan el patrón de `dashboard.index` para filtros opcionales
  (`str = ""` → `int | None` a mano, ver "Parámetros opcionales de formularios"
  más abajo).

### Certificados (.p12 → PEM)
pyafipws necesita `.crt` + `.key` PEM separados. `scripts/preparar_certificado.py`
convierte un `.p12` usando la librería `cryptography` (no requiere openssl),
extrae el CUIT del subject del certificado y hace upsert de la `Empresa`. En la
edición web de empresas los certificados son opcionales (solo se reemplaza el
archivo subido).

### PDF + QR (`app/services/pdf_service.py`)
ReportLab arma el comprobante; el **QR fiscal** sigue RG 4892: JSON con datos del
comprobante → base64 → `https://www.afip.gob.ar/fe/qr/?p=<b64>`.

### Web y autenticación (`app/routers/`, `app/auth/`)
Render en servidor (Jinja2 + Bootstrap, `app/web.py` con helper `render()` y
mensajes *flash* en sesión). Auth por cookie de sesión (`SessionMiddleware`).
`get_current_user` lanza `NotAuthenticatedError` → handler global en `main.py`
redirige a `/login`.

### Roles y permisos (`app/models/rol.py`, `app/auth/permisos.py`, `app/auth/dependencies.py`)
Los roles son **dinámicos** (tabla `roles`), no un Enum fijo. Cada `Rol` guarda en
`permisos` (columna **JSON**, lista de claves) qué secciones habilita; el catálogo
de claves es `PERMISOS` en `app/auth/permisos.py` (única fuente de verdad: form de
roles, validación y siembra). `Usuario.rol_id` → FK a `roles`; `Usuario.puede(perm)`
chequea el permiso. El gate de cada sección se aplica **al incluir el router** en
`app/main.py` con `dependencies=[Depends(require_permission("<clave>"))]` (cada ruta
conserva su `Depends(get_current_user)`); el navbar oculta ítems con
`{% if user.puede('<clave>') %}`. El rol `admin` se siembra con `sistema=True`
(protegido: no se borra/renombra ni pierde el permiso `usuarios`). **Anti-bloqueo**
(en `routers/usuarios.py`): nunca se puede dejar el sistema sin un usuario activo con
el permiso `usuarios` (`PERMISO_ADMIN`), ni desactivarse uno a sí mismo. El panel de
administración vive en `routers/usuarios.py` + `routers/roles.py` (gate `usuarios`) y
el autoservicio de contraseña en `routers/cuenta.py` (solo autenticado).

> El cambio de Enum fijo a roles dinámicos requiere `scripts/migrar_roles.py`
> (one-off idempotente) en bases existentes: crea `roles`, agrega `usuarios.rol_id`,
> backfilltea desde la columna vieja `rol` y la elimina (ver "Migraciones de
> esquema"). En bases nuevas, `init_db.py` ya crea el esquema correcto y siembra los
> roles base (`crear_roles_base`).

Convenciones de los ABM (clientes/productos/empresas, mantenerlas al agregar
entidades):
- **Form dual alta/edición**: un solo template con
  `{% set x = entidad if entidad is defined else none %}`; `action` y textos según
  el modo. Rutas: `GET /{id}/editar` + `POST /{id}`.
- **Campos únicos** (`codigo`, `cuit`): `IntegrityError` → `rollback()` + flash de
  advertencia + redirect (nunca dejar el 500).
- **Parámetros opcionales de formularios**: los selects/inputs HTML envían `""`
  (no ausencia). Un query/form param `int | None` con `""` da **422**; declararlo
  `str = ""` y convertir a mano (`int(x) if x.strip().isdigit() else None`). Ver
  `dashboard.index` y `cbte_asociado_id` en facturas.
- El alta de clientes consulta el padrón vía `GET /clientes/consultar-afip`
  (JSON `{ok, ...}` / `{ok: false, error}`; validación→400, conexión/auth→502).

### Seguridad (hardening OWASP Top 10, mantenerlo al tocar la web)
- **CSRF:** `app/auth/csrf.py` + dependencia global en `app/main.py`. Todo
  `<form method="post">` lleva
  `<input type="hidden" name="csrf_token" value="{{ csrf_token }}" />` (lo
  inyecta `render()`); los `fetch` que cambian estado mandan el header
  `X-CSRF-Token: CSRF_TOKEN` (constante global de `base.html`). Sin token → 403.
  El logout es `POST /logout`.
- **XSS en JS:** nada de `innerHTML` con datos; usar `textContent`,
  `new Option(...)` o `crearAviso(mensaje, tipo)` (`base.html`). Nunca
  interpolar `{{ ... }}` dentro de atributos `on*=`: para confirmaciones usar
  `<form data-confirm="texto">`. Datos hacia `<script>`: solo con `| tojson`.
- **PDF (ReportLab):** `Paragraph` interpreta marcado (`<img src=...>` hace un
  request saliente). Todo dato variable pasa por `_e()` de `pdf_service.py`.
- **Login:** bloqueo de 15 min tras 5 fallos (persistido en `usuarios`),
  contraseñas de 12+ caracteres (`validar_password`), sesión revocable vía
  `Usuario.version_sesion` (`invalidar_sesiones()` al cambiar/blanquear la
  contraseña o desactivar).
- **Certificados:** el CUIT (11 dígitos ASCII) es el nombre de archivo; los PEM
  se validan y se escriben recién después del `commit` (`routers/empresas.py`).
- **Auditoría:** logger `seguridad` (logins, 403, CSRF, cambios de usuarios,
  roles y certificados) en `logs/afip.log`; sin contraseñas ni tokens.
- Headers de seguridad y `/docs` deshabilitado en `app/main.py`; HSTS va en el
  proxy. Recursos de CDN con `integrity` (SRI): al cambiar de versión,
  recalcular el hash.

## Convenciones

- Código y comentarios en **español**; PEP 8 (black + ruff).
- **Homologación primero**: validar siempre con `AFIP_MODO=homologacion` (sin
  validez fiscal) antes de producción.
- Nunca versionar `certs/`, `.env`, `logs/`, `pdfs/`, `.afip_cache/` (ver
  `.gitignore`). La base guarda rutas a certificados, nunca su contenido.
