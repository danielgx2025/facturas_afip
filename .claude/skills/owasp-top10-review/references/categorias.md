# Categorías OWASP Top 10:2021: guía de revisión

Fuente: OWASP Developer Guide, sección "OWASP Top 10"
(<https://devguide.owasp.org/es/02-foundations/05-top-ten/>).

En cada categoría:
- **Qué dice la guía** parafrasea esa página.
- **Señales**, **Remediación tipo** y las notas marcadas *(práctica habitual)* son criterio de revisión
  derivado, no texto de la guía. Presentarlos como tales.

La guía remite a las **OWASP Cheat Sheet Series** como fuente de controles de cada categoría y a las
páginas de cada categoría en <https://owasp.org/Top10/>.

---

## A01:2021 Pérdida de Control de Acceso

**Qué dice la guía.** El control de acceso abarca autenticación, autorización y responsabilidad
(accountability). Ejemplos citados: navegación por directorios y elevación de privilegios. Remite a
CWE-284 (Improper Access Control), a la página de A01 y a las Cheat Sheets relacionadas.

**Señales**
- Endpoints, server actions o resolvers que leen o modifican un recurso por ID sin verificar que pertenezca
  al usuario o tenant (IDOR / BOLA).
- La autorización solo vive en el frontend (botones ocultos, rutas protegidas solo en el router de la SPA).
- Roles tomados del body, de la query o de un JWT sin verificar la firma.
- Rutas de archivo construidas con input (`../`), listado de directorios habilitado en el servidor web.
- Falta de deny-by-default: rutas nuevas quedan públicas si alguien olvida el decorador o middleware.
- CORS que permite orígenes arbitrarios con credenciales *(se cruza con A05)*.
- Operaciones administrativas sin chequeo de rol, o con chequeo solo en GET y no en POST, PUT o DELETE.
- Falta de registro de quién hizo qué (responsabilidad) *(se cruza con A09)*.

**Remediación tipo**
- Autorización centralizada en el servidor, que deniega por defecto y verifica la propiedad del recurso en la
  misma consulta (`WHERE id = ? AND owner_id = ?`).
- IDs no secuenciales como defensa en profundidad, nunca como único control.
- Normalizar rutas y verificar que queden dentro del directorio permitido, o usar identificadores en vez de rutas.
- Deshabilitar el listado de directorios y no servir metadatos (`.git`, backups).
- Tests de autorización: el usuario B no puede acceder a recursos del usuario A.

**Cheat Sheets:** Authorization, Insecure Direct Object Reference Prevention, Access Control (según disponibilidad).
**Cruces:** A07 (identidad), A05 (CORS, listado de directorios), A09 (responsabilidad).

---

## A02:2021 Fallos Criptográficos

**Qué dice la guía.** Hay que proteger los datos en reposo y en tránsito. Ejemplo de la guía: datos
cifrados en la base que una función de exportación descifra y deja expuestos. Recomienda las Cheat
Sheets de criptografía como controles básicos y considerar una auditoría criptográfica.

**Señales**
- HTTP sin TLS, TLS terminado en un proxy y tráfico interno en claro hacia la BD, HSTS ausente.
- Contraseñas con MD5, SHA-1 o SHA-256 sin sal ni factor de costo, o cifradas de forma reversible.
- Algoritmos o modos débiles (DES, RC4, AES-ECB), IV o nonce fijo o reutilizado, claves hardcodeadas.
- `Math.random()` / `random` para tokens en lugar de un CSPRNG.
- **Exportaciones, reportes, Excel, CSV, backups y logs** que vuelcan datos sensibles en claro, o
  endpoints de "descarga" que descifran sin control.
- Secretos en el repo, en el bundle del frontend o en variables de build públicas.
- Validación TLS desactivada en clientes HTTP.

**Remediación tipo**
- TLS en todo el tránsito (incluida la conexión a la BD si cruza la red) y HSTS.
- Contraseñas con Argon2id, scrypt, bcrypt o PBKDF2 con parámetros actuales.
- Cifrado autenticado (AES-GCM, ChaCha20-Poly1305) con librerías estándar y claves en un gestor de secretos o KMS.
- Minimizar los datos sensibles: no guardar lo que no se necesita y enmascarar en exportaciones y logs.
- Revisar cada salida de datos (exportar, reportes, APIs de integración) como posible punto de descifrado.

**Cheat Sheets:** Cryptographic Storage, Transport Layer Security (Transport Layer Protection), Password Storage.
**Cruces:** A05 (secretos en configuración), A07 (almacenamiento de credenciales).

---

## A03:2021 Inyección

**Qué dice la guía.** La inyección ocurre cuando la aplicación usa directamente datos hostiles. El
control es validar y sanitizar toda entrada de fuentes no confiables. Remite a las Cheat Sheets de
inyección según el tipo de entrada.

**Señales**
- SQL armado por concatenación o interpolación (`"... WHERE id=" + id`, f-strings, template literals
  en `sql.raw`, `FromSqlRaw` concatenado, `@Query(nativeQuery=true)` con concatenación).
- Nombres de columna u orden (`ORDER BY`) tomados del input sin allowlist.
- NoSQL con operadores del input (`{ "$gt": "" }`).
- Comandos de sistema con input (`exec`, `os.system`, `Runtime.exec` con string, `Process.Start` con shell).
- XSS: `innerHTML`, `dangerouslySetInnerHTML`, plantillas con autoescape desactivado, URLs `javascript:`.
- Inyección de plantillas en el servidor (SSTI), LDAP, XPath, encabezados (CRLF), logs (log forging).

**Remediación tipo**
- Consultas parametrizadas o ORM sin raw. Allowlist para identificadores dinámicos.
- Validación en el servidor por allowlist (tipo, rango, formato, longitud) con esquemas (Zod, Bean
  Validation, Pydantic, FluentValidation/DataAnnotations).
- Codificación de salida por contexto (HTML, atributo, JS, URL) y sanitizador probado (DOMPurify) cuando
  se necesita HTML.
- APIs sin shell (`execFile`, `subprocess.run([...], shell=False)`, `ProcessBuilder` con lista de argumentos).
- CSP como defensa en profundidad contra XSS *(práctica habitual)*.

**Cheat Sheets:** Injection Prevention, SQL Injection Prevention, Query Parameterization, Cross Site
Scripting Prevention, OS Command Injection Defense, Input Validation.
**Cruces:** A04 (falta de validación como decisión de diseño), A08 (deserialización).

---

## A04:2021 Diseño Inseguro

**Qué dice la guía.** La seguridad debe incorporarse desde el inicio, con modelado de amenazas,
patrones de diseño seguro y arquitecturas de referencia. Pasos prácticos: un ciclo de desarrollo
seguro, identificar los requisitos de seguridad y usar bibliotecas y marcos seguros existentes. Por
ahora la guía apoya esta categoría solo con la Threat Modeling Cheat Sheet.

**Señales**
- Lógica de negocio que confía en el cliente (precio, total, rol o estado enviados desde el frontend).
- Flujos con pasos salteables (pagar → confirmar se puede invocar directo, sin verificar el estado previo).
- Sin límites de abuso en operaciones costosas o públicas (registro, envío de mails, formularios públicos,
  generación de PDFs).
- Recuperación de contraseña basada en preguntas de seguridad o datos públicos.
- Multi-tenancy sin un punto único que garantice el aislamiento.
- Criptografía, autenticación o sanitización implementadas a mano en lugar de librerías probadas.
- Ausencia de requisitos de seguridad o de modelado de amenazas en features sensibles.

**Remediación tipo**
- Modelado de amenazas por feature: qué activos hay, quién puede atacarlos, qué pasa si falla cada control.
- Recalcular en el servidor todo valor con consecuencias (precios, totales, permisos) y máquinas de
  estado validadas en el servidor.
- Rate limiting, cuotas y mecanismos anti-automatización en flujos públicos.
- Un punto único de acceso a datos que imponga el tenant y casos de prueba de abuso (*misuse cases*).
- Usar los mecanismos del framework (auth, CSRF, ORM, encoding) en vez de reinventarlos.

**Cheat Sheets:** Threat Modeling (la única que la guía asocia por ahora).
**Cruces:** cualquier categoría: un defecto de diseño suele manifestarse como A01, A03 o A07.
Usar A04 como primaria cuando la causa raíz es la ausencia del control en el diseño, no un error de
implementación.

---

## A05:2021 Configuración Incorrecta de Seguridad

**Qué dice la guía.** Ejemplo: cuentas y contraseñas predeterminadas que siguen habilitadas. Recomienda un
proceso repetible y acordado para la configuración de seguridad de la aplicación. Remite a las Cheat Sheets.

**Señales**
- Credenciales por defecto (admin/admin, `postgres`/`postgres`, `sa` sin contraseña, usuarios demo
  en producción).
- Debug o modo desarrollo en producción (`DEBUG=True`, `ASPNETCORE_ENVIRONMENT=Development`, stack
  traces al cliente, Spring Actuator expuesto, `/swagger` público sin necesidad).
- Headers ausentes: `Content-Security-Policy`, `Strict-Transport-Security`, `X-Content-Type-Options`,
  `Referrer-Policy`, `frame-ancestors` / `X-Frame-Options`.
- CORS permisivo, cookies sin `Secure`/`HttpOnly`/`SameSite`.
- Servicios internos (BD, Redis, panel admin) con puertos publicados a Internet.
- Contenedores como root, imagen con herramientas innecesarias, permisos de archivos amplios.
- Configuración manual distinta en cada entorno, sin plantillas ni IaC.

**Remediación tipo**
- Hardening reproducible: IaC, imágenes base mínimas, la misma configuración en todos los entornos salvo
  secretos, y revisión de configuración en el pipeline.
- Rotar o eliminar las cuentas por defecto y exigir secretos fuertes inyectados en runtime.
- Headers de seguridad con middleware (helmet, `SecurityFilterChain`, `UseHsts`, Django
  `SecurityMiddleware`).
- Errores genéricos al cliente y detalle solo en logs.
- Mínima exposición de red: solo el reverse proxy publica puertos.

**Cheat Sheets:** HTTP Headers, Content Security Policy, Docker Security, Error Handling (según disponibilidad).
**Cruces:** A07 (contraseñas por defecto, según la guía), A02 (secretos), A01 (CORS).

---

## A06:2021 Componentes Vulnerables y Desactualizados

**Qué dice la guía.** Hay que mantener actualizadas las dependencias de terceros. Los parches deben
aplicarse de forma oportuna y con base en una evaluación de riesgo. Exploit Database aparece como
ejemplo de dónde existen exploits listos para usar. Distintas herramientas pueden analizar las
dependencias (la guía remite a las Cheat Sheets para elegirlas).

**Señales**
- Ausencia de lockfile o lockfile desincronizado.
- Versiones fuera de soporte del runtime (Node, Java, Python, .NET) o del framework.
- Dependencias abandonadas, sin releases ni mantenedores.
- No hay escaneo de dependencias ni de imágenes en CI.
- Imagen base sin fijar (`:latest`) o muy antigua.
- Hay alertas conocidas sin triage ni plan.

**Remediación tipo** *(herramientas = práctica habitual, elegir según stack)*
- Escaneo en CI: `npm audit` / `pnpm audit`, `pip-audit`, `mvn org.owasp:dependency-check-maven:check`
  o `gradle dependencyCheckAnalyze`, `dotnet list package --vulnerable --include-transitive`, escaneo
  de imagen (Trivy, Docker Scout, Grype).
- Política de actualización: SLA por severidad, actualizaciones automáticas propuestas (Dependabot o
  Renovate) con tests.
- Inventario de componentes (SBOM) y eliminación de dependencias no usadas.
- Evaluar el riesgo real: si la función vulnerable es alcanzable y si hay exploit público.

**Cheat Sheets:** Vulnerable Dependency Management.
**Cruces:** A08 (integridad de lo que se instala), A07 (librerías de auth desactualizadas, según la guía).

---

## A07:2021 Fallos de Identificación y Autenticación

**Qué dice la guía.** Abarca confirmar la identidad del usuario, la autenticación y la gestión de
sesiones. Se relaciona con pérdida de control de acceso (A01), fallos criptográficos (A02), contraseñas
predeterminadas (A05) y bibliotecas desactualizadas (A06). Menciona la opción de usar proveedores IAM
externos, evaluando el costo frente al beneficio.

**Señales**
- Sin protección contra fuerza bruta o credential stuffing (sin rate limit ni bloqueo progresivo).
- Contraseñas débiles permitidas, sin chequeo contra contraseñas comprometidas, sin MFA en cuentas privilegiadas.
- La sesión no se rota al iniciar sesión (session fixation), no expira, o el logout no la invalida en el servidor.
- JWT con `alg: none` aceptado, sin verificar firma, `aud` o `exp`, secretos débiles, sin revocación.
- Tokens en `localStorage` (expuestos ante XSS), cookies sin `HttpOnly`/`Secure`/`SameSite`.
- Recuperación de cuenta con tokens predecibles, reutilizables o sin expiración. Enumeración de usuarios
  por mensajes distintos.
- Integración OAuth/OIDC sin `state`/PKCE, sin validar `redirect_uri` o el emisor.

**Remediación tipo**
- Usar el framework o proveedor de identidad maduro (Spring Security, ASP.NET Core Identity, Django auth,
  Better Auth o Auth.js, IdP OIDC) en vez de una implementación propia.
- Hash de contraseñas fuerte (ver A02), política de longitud mínima y chequeo contra listas comprometidas.
- Rate limiting por IP y por cuenta, MFA para administradores.
- Sesiones en el servidor o tokens de vida corta con refresh rotativo. Rotar el ID de sesión al hacer login.
- Mensajes de error uniformes y tokens de recuperación aleatorios, de un solo uso y con expiración corta.

**Cheat Sheets:** Authentication, Session Management, Password Storage, Forgot Password, Multifactor
Authentication, JSON Web Token (según disponibilidad).
**Cruces (explícitos en la guía):** A01, A02, A05, A06.

---

## A08:2021 Fallos de Integridad de Software y Datos

**Qué dice la guía.** Es una categoría amplia que incluye ataques a la cadena de suministro,
actualizaciones automáticas comprometidas y uso de componentes no confiables. Se introdujo en 2021, así
que hay poco material de referencia. Remite a la Software Supply Chain Security Cheat Sheet.

**Señales**
- Instalaciones sin lockfile o con `npm install` en vez de `npm ci` en CI y build.
- Scripts de CDN sin Subresource Integrity (`integrity=`).
- Imágenes Docker por tag mutable, sin digest. Se descargan binarios con `curl | sh` sin verificar hash ni firma.
- Pipeline CI/CD con secretos accesibles desde PRs de forks, acciones de terceros sin fijar por SHA,
  permisos amplios del token.
- Deserialización de datos no confiables (`pickle`, `yaml.load`, `BinaryFormatter`,
  `ObjectInputStream`, Jackson con default typing, `node-serialize`).
- Mecanismos de auto-actualización sin verificar la firma.
- Datos firmados (cookies, tokens, webhooks) aceptados sin verificar la firma o el HMAC.

**Remediación tipo**
- Lockfile versionado e instalación reproducible (`npm ci`, `pip install --require-hashes`, Maven/NuGet
  lock). Revisión de dependencias nuevas.
- Fijar imágenes por digest y acciones de CI por SHA. Permisos mínimos del token de CI. Separar los
  pipelines de PR de los de despliegue.
- Firma y verificación de artefactos *(práctica habitual: Sigstore/cosign, SLSA)*.
- Formatos de datos sin tipos (JSON) validados con esquema. Nunca deserializar objetos de fuentes no confiables.
- Verificar firmas y HMAC de webhooks con comparación en tiempo constante.

**Cheat Sheets:** Software Supply Chain Security, Deserialization.
**Cruces:** A06 (componentes), A05 (configuración del pipeline).

---

## A09:2021 Fallos en el Registro y Monitoreo de Seguridad

**Qué dice la guía.** El registro y el monitoreo son necesarios para detectar, escalar y responder a
brechas. El monitoreo de la cadena de suministro DevOps puede ser tan importante como el de la
aplicación. Remite a las Cheat Sheets para un registro suficiente y para un **vocabulario común de
registro** (términos, formatos y palabras clave comunes) que facilita el monitoreo, el análisis y las alertas.

**Señales**
- No se registran logins fallidos, accesos denegados, cambios de privilegio, cambios de contraseña,
  errores de validación ni eventos administrativos.
- Logs con contraseñas, tokens, números de tarjeta o datos personales innecesarios.
- Logs solo locales, sin centralizar, sin retención ni protección contra alteración.
- Nadie recibe alertas y no hay umbrales ni plan de respuesta a incidentes.
- Log injection: input del usuario escrito sin neutralizar saltos de línea.
- Sin auditoría del pipeline CI/CD, de los cambios de infraestructura ni de los accesos a secretos.

**Remediación tipo**
- Eventos de seguridad con formato estructurado (JSON) y vocabulario consistente: quién, qué, cuándo,
  desde dónde, resultado, ID de correlación.
- Redactar secretos y PII antes de loguear.
- Centralizar con retención definida, alertas sobre patrones (picos de 401/403, fuerza bruta) y un
  responsable y procedimiento de escalamiento.
- En contenedores, logs a stdout/stderr recolectados por la plataforma.
- Monitorear también el pipeline: quién despliega, qué cambió, accesos a secretos.

**Cheat Sheets:** Logging, Logging Vocabulary.
**Cruces:** A01 (responsabilidad), A08 (monitoreo de la cadena DevOps).

---

## A10:2021 Falsificación de Solicitud del Lado del Servidor (SSRF)

**Qué dice la guía.** La SSRF ocurre cuando la aplicación obtiene un recurso remoto sin validar la URL
provista por el usuario. Permite alcanzar destinos protegidos por firewalls o VPN. Su incidencia crece
con los servicios cloud. Se introdujo en 2021. Remite a la SSRF Prevention Cheat Sheet y a la Secure
Cloud Architecture Cheat Sheet.

**Señales**
- Features que reciben una URL: importar desde URL, previsualizar enlaces, webhooks configurables,
  generar PDF o imagen desde una URL, proxies de imágenes, integraciones OAuth con URL configurable.
- Validación por blocklist de strings (`"localhost"`, `"127.0.0.1"`) en vez de validar la IP resuelta.
- Cliente HTTP que sigue redirects automáticamente.
- Esquemas no HTTP permitidos (`file://`, `gopher://`, `ftp://`).
- Servidor con acceso a metadata cloud (`169.254.169.254`) o a servicios internos sin autenticación.

**Remediación tipo**
- Allowlist de destinos (host y puerto) cuando el caso de uso lo permite. Es la opción preferida.
- Si la URL es libre: permitir solo `https` (o `http` y `https`), resolver el DNS, rechazar IPs privadas,
  loopback, link-local, multicast y metadata (IPv4 e IPv6), conectar a la IP validada (evita DNS
  rebinding), sin seguir redirects (o revalidar cada salto), con timeout y tamaño máximo.
- Defensa en red *(práctica habitual)*: egress filtrado, IMDSv2 en AWS, el servicio que hace fetch en
  un segmento sin acceso a la red interna.
- No devolver al usuario la respuesta cruda ni los errores detallados del fetch.

**Cheat Sheets:** Server Side Request Forgery Prevention, Secure Cloud Architecture.
**Cruces:** A05 (segmentación de red), A01 (acceso a recursos internos).
