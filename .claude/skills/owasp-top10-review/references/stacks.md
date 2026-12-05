# Patrones por stack: vulnerable → corregido → verificación

Leer solo la sección del stack detectado. Los nombres de herramientas y APIs son práctica habitual de
cada ecosistema, no texto de la guía OWASP. Si el stack real difiere (otro ORM, otro framework),
adaptar el patrón y declararlo en "Supuestos".

Índice: [Java/Spring](#javaspring-boot) · [Node](#nodeexpressnextjs) · [Python](#pythondjangoflaskfastapi) ·
[C#](#caspnet-core) · [React/SPA](#reactspa) · [SQL](#bases-de-datos-sql) · [Docker](#docker--compose)

---

## Java/Spring Boot

**A01: autorización por recurso**
```java
// Vulnerable: cualquier usuario autenticado lee cualquier factura
@GetMapping("/facturas/{id}")
Factura get(@PathVariable Long id) { return repo.findById(id).orElseThrow(); }

// Corregido: la consulta incluye al dueño
@GetMapping("/facturas/{id}")
Factura get(@PathVariable Long id, @AuthenticationPrincipal Usuario u) {
  return repo.findByIdAndOwnerId(id, u.getId())
             .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND));
}
// Deny-by-default en SecurityFilterChain:
http.authorizeHttpRequests(a -> a
    .requestMatchers("/public/**").permitAll()
    .requestMatchers("/admin/**").hasRole("ADMIN")
    .anyRequest().authenticated());
```
Verificar con: test `MockMvc` en el que el usuario B pide la factura de A → 404.

**A03: SQL**
```java
// Vulnerable
em.createNativeQuery("SELECT * FROM users WHERE name = '" + name + "'");
jdbc.query("SELECT * FROM users WHERE name = '" + name + "'", mapper);
// Corregido
jdbc.query("SELECT * FROM users WHERE name = ?", mapper, name);
@Query("SELECT u FROM User u WHERE u.name = :name") List<User> byName(@Param("name") String name);
```
Para un `ORDER BY` dinámico, usar allowlist: `Set.of("fecha","total").contains(sort)`.

**A05: Actuator y errores**
```properties
management.endpoints.web.exposure.include=health
server.error.include-stacktrace=never
server.error.include-message=never
```
Verificar con: `curl -i https://host/actuator/env` → 404 o 401.

**A07: contraseñas**
`PasswordEncoderFactories.createDelegatingPasswordEncoder()` (bcrypt por defecto) o `Argon2PasswordEncoder`.
Nunca `NoOpPasswordEncoder`, `MessageDigest` MD5 ni SHA.

**A08: deserialización**
No usar `ObjectInputStream` sobre datos externos. En Jackson, no activar `activateDefaultTyping` /
`enableDefaultTyping` ni `@JsonTypeInfo(use = Id.CLASS)` con input no confiable.

**A06:** `mvn org.owasp:dependency-check-maven:check` o `./gradlew dependencyCheckAnalyze` en CI. Fallar el build con CVSS ≥ 7.

**A10: fetch saliente**
```java
URI uri = URI.create(input);
if (!"https".equals(uri.getScheme()) || !ALLOWED_HOSTS.contains(uri.getHost())) throw new BadRequest();
// Si la URL es libre, resolver con InetAddress.getAllByName y rechazar
// isLoopbackAddress / isSiteLocalAddress / isLinkLocalAddress / isAnyLocalAddress.
// WebClient o HttpClient: desactivar followRedirects y configurar timeouts.
```

---

## Node/Express/Next.js

**A01: filtrar por owner o tenant en cada consulta**
```ts
// Vulnerable (Drizzle)
await db.select().from(pedidos).where(eq(pedidos.id, id));
// Corregido
await db.select().from(pedidos).where(and(eq(pedidos.id, id), eq(pedidos.negocioId, negocio.id)));
```
En Next.js, cada server action y route handler es un endpoint público: verificar la sesión y la
propiedad en el propio action, no solo en el layout o el middleware.
Verificar con: test que invoca el action con el ID de otro tenant → error o 404.

**A03: SQL y comandos**
```ts
// Vulnerable
await pool.query(`SELECT * FROM users WHERE email = '${email}'`);
await db.execute(sql.raw(`... ${input}`));
exec(`convert ${file} out.png`);
// Corregido
await pool.query("SELECT * FROM users WHERE email = $1", [email]);
await db.execute(sql`SELECT ... WHERE email = ${email}`);   // el tag sql`` parametriza
execFile("convert", [file, "out.png"]);
```
Validar la entrada con Zod en el servidor: `z.object({ id: z.coerce.number().int().positive() }).parse(body)`.

**A05: headers y CORS**
```ts
app.use(helmet());   // CSP, HSTS, nosniff, frame-ancestors...
app.use(cors({ origin: ["https://app.ejemplo.com"], credentials: true }));  // nunca origin: true / "*" con credentials
app.disable("x-powered-by");
```
En Next.js: `headers()` en `next.config` para CSP, HSTS, `X-Content-Type-Options` y `Referrer-Policy`.
Verificar con: `curl -sI https://host | grep -iE "strict-transport|content-security|x-content-type"`.

**A06/A08:** lockfile versionado; `npm ci` en CI y en el Dockerfile; `npm audit --audit-level=high`
en CI; revisar los scripts `postinstall` de dependencias nuevas.

**A07: sesión**
```ts
res.cookie("sid", token, { httpOnly: true, secure: true, sameSite: "lax", maxAge: 8 * 3600e3 });
app.use("/login", rateLimit({ windowMs: 15 * 60e3, limit: 10 }));
```
Contraseñas con `argon2` o `bcrypt`. JWT con `jose`, fijando `algorithms` y validando `aud`, `iss` y `exp`.

**A09:** logger estructurado (pino) con `redact: ["req.headers.authorization", "*.password", "*.token"]`.

**A10: fetch saliente**
```ts
const u = new URL(input);
if (u.protocol !== "https:" || !ALLOWED.has(u.hostname)) throw new Error("destino no permitido");
// URL libre: dns.lookup(u.hostname, { all: true }), rechazar IPs privadas, loopback, link-local
// y 169.254.169.254 (también en IPv6), conectar a la IP validada.
await fetch(u, { redirect: "manual", signal: AbortSignal.timeout(5000) });
```

**A08: webhooks**
Verificar el HMAC con `crypto.timingSafeEqual` sobre el body crudo antes de procesar.

---

## Python/Django/Flask/FastAPI

**A01: permisos por objeto**
```python
# Django, vulnerable
pedido = Pedido.objects.get(pk=pk)
# Corregido
pedido = get_object_or_404(Pedido, pk=pk, usuario=request.user)
# FastAPI: dependencia que inyecta current_user y la consulta filtra por current_user.id
```

**A03: SQL y comandos**
```python
# Vulnerable
cursor.execute(f"SELECT * FROM users WHERE email = '{email}'")
Model.objects.raw("... %s" % email)
subprocess.run(f"ping {host}", shell=True)
# Corregido
cursor.execute("SELECT * FROM users WHERE email = %s", [email])
User.objects.filter(email=email)
subprocess.run(["ping", "-c", "1", host], shell=False, check=True)
```
Validar con Pydantic (FastAPI) o con forms y serializers (Django/DRF).
Jinja2: `autoescape=True`. Nunca `render_template_string` con input.

**A05: configuración**
```python
DEBUG = False
ALLOWED_HOSTS = ["app.ejemplo.com"]
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
SECURE_HSTS_SECONDS = 31536000; SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
```
Verificar con: `python manage.py check --deploy` → sin advertencias.

**A06/A08:** `pip-audit -r requirements.txt` en CI; `pip install --require-hashes -r requirements.txt`
(generado con `pip-compile --generate-hashes`). Nunca `pickle.loads` ni `yaml.load` con datos externos: usar `yaml.safe_load` y JSON.

**A07:** el hasher por defecto de Django (PBKDF2) o Argon2 (`argon2-cffi`). En Flask/FastAPI, `passlib`/`argon2`.
Rate limiting con `django-ratelimit` o `slowapi`.

**A10:** `requests.get(url, allow_redirects=False, timeout=5)` tras validar el esquema y el host, y
resolver la IP con `ipaddress.ip_address(...).is_private / is_loopback / is_link_local`.

---

## C#/ASP.NET Core

**A01: autorización basada en recurso**
```csharp
// Vulnerable
var doc = await db.Documentos.FindAsync(id);
// Corregido
var doc = await db.Documentos.SingleOrDefaultAsync(d => d.Id == id && d.OwnerId == userId);
if (doc is null) return NotFound();
// o IAuthorizationService.AuthorizeAsync(User, doc, "EsDueño")
// Deny-by-default:
builder.Services.AddAuthorization(o => o.FallbackPolicy =
    new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build());
```

**A03: EF Core y ADO.NET**
```csharp
// Vulnerable
db.Users.FromSqlRaw("SELECT * FROM Users WHERE Name = '" + name + "'");
// Corregido
db.Users.FromSqlInterpolated($"SELECT * FROM Users WHERE Name = {name}");
cmd.Parameters.AddWithValue("@name", name);
```

**A02/A05**
```csharp
app.UseHsts(); app.UseHttpsRedirection();
if (!app.Environment.IsDevelopment()) app.UseExceptionHandler("/error");
// Secretos: User Secrets en dev; Key Vault o variables de entorno en prod; nunca en appsettings.json versionado.
// Cifrado de datos en la app: Data Protection API (IDataProtector), no AES propio.
```

**A07:** ASP.NET Core Identity (PBKDF2 con iteraciones altas) y `options.Lockout`. Cookies con
`HttpOnly`, `SecurePolicy = Always` y `SameSite = Lax/Strict`. En JWT Bearer, fijar
`ValidateIssuer/Audience/Lifetime/IssuerSigningKey = true`.

**A08:** `BinaryFormatter` está obsoleto e inseguro: no usarlo. En `Newtonsoft.Json`, no usar
`TypeNameHandling.All/Auto` con input externo. Preferir `System.Text.Json`.

**A06:** `dotnet list package --vulnerable --include-transitive` en CI.

**A10:** `HttpClient` con `SocketsHttpHandler { AllowAutoRedirect = false, ConnectCallback = <valida la IP resuelta> }` y allowlist de hosts.

---

## React/SPA

**A01:** ocultar botones o rutas en el cliente no es control de acceso. Cada llamada a la API se
autoriza en el servidor. Revisar que la SPA no reciba datos de más ("el backend devuelve todo y el
front filtra").

**A03: XSS**
```tsx
// Vulnerable
<div dangerouslySetInnerHTML={{ __html: comentario }} />
<a href={usuario.web}>web</a>           // permite javascript:
// Corregido
<div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(comentario) }} />
const seguro = /^https?:\/\//i.test(usuario.web) ? usuario.web : "#";
<a href={seguro} rel="noopener noreferrer">web</a>
```
JSX escapa por defecto: los riesgos están en `dangerouslySetInnerHTML`, `href`/`src` dinámicos, `eval`
y en inyectar HTML en `ref.current.innerHTML`.

**A02/A05: secretos en el bundle**
Todo lo que lleva `VITE_*`, `NEXT_PUBLIC_*` o `REACT_APP_*` es público. Las claves privadas (API keys
de pago, tokens de servicio) solo van en el backend.
Verificar con: `grep -rE "sk_live|secret|PRIVATE" dist/` → sin resultados.

**A05:** CSP sin `unsafe-inline` ni `unsafe-eval` (usar nonces o hashes) y `frame-ancestors 'none'`.
No exponer source maps en producción si revelan lógica sensible.

**A07:** preferir sesión en cookie `HttpOnly` + `SameSite` (con protección CSRF si aplica) antes que
tokens en `localStorage`. Si se usan tokens, que sean de vida corta y con refresh rotativo. OAuth en SPA:
Authorization Code + PKCE, nunca flujo implícito.

**A08:** scripts de CDN con `integrity="sha384-..." crossorigin="anonymous"`, o self-hosted.

---

## Bases de datos SQL

- **A03:** solo consultas parametrizadas. En stored procedures, nada de SQL dinámico concatenado
  (`EXEC(@sql)`, `EXECUTE format(...)` sin `%I`/`%L`, o `quote_ident`).
- **A01:** el usuario de la aplicación no es superuser ni owner del esquema. Tiene solo los permisos
  DML que necesita. Las migraciones corren con otro usuario. Row-Level Security (PostgreSQL) o
  vistas por tenant como defensa en profundidad, no como reemplazo del filtro en la app.
- **A02:** TLS hacia la BD (`sslmode=verify-full` en PostgreSQL, `Encrypt=True;TrustServerCertificate=False`
  en SQL Server). Cifrado en reposo del volumen y cifrado a nivel de columna para datos muy sensibles.
  Backups cifrados y con acceso restringido.
- **A05:** sin cuentas por defecto (`sa`, `postgres` con contraseña trivial, `root` sin contraseña).
  La BD no se publica a Internet. `pg_hba.conf` / bind address restringidos.
- **A09:** auditoría de conexiones fallidas y DDL (`log_connections`, `pgaudit`, SQL Server Audit).

Verificar con: `psql "...sslmode=verify-full"` conecta; `\du` muestra que el rol de la app no es superuser;
`nmap -p 5432 <ip pública>` → filtrado.

---

## Docker / compose

```dockerfile
# Vulnerable
FROM node:latest
ENV DB_PASSWORD=supersecreto
COPY . .
RUN npm install
CMD ["node", "server.js"]          # corre como root

# Corregido
FROM node:22-alpine@sha256:<digest> AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev
FROM node:22-alpine@sha256:<digest>
WORKDIR /app
COPY --from=deps --chown=node:node /app/node_modules ./node_modules
COPY --chown=node:node . .
USER node
HEALTHCHECK CMD wget -qO- http://127.0.0.1:3000/health || exit 1
CMD ["node", "server.js"]
# Secretos en runtime (variables del orquestador o docker secrets), nunca en ENV ni ARG
# Si un secreto hace falta en el build: RUN --mount=type=secret,id=npmrc ...
```
- **A05:** `.dockerignore` que excluya `.env`, `.git`, `node_modules` y credenciales. Imagen mínima
  (alpine o distroless). `read_only: true`, `cap_drop: [ALL]` y `security_opt: [no-new-privileges:true]`
  en compose cuando sea viable. Nunca `privileged: true` ni montar `/var/run/docker.sock`.
- **A05/A10:** la BD y los servicios internos en una red interna de compose sin `ports:` publicados.
  Solo el reverse proxy expone 80/443.
- **A06:** escaneo de imagen en CI (`trivy image`, `docker scout cves`, `grype`) y rebuild periódico
  para tomar parches de la base.
- **A08:** base fijada por digest, firma y verificación de imágenes propias si el pipeline lo soporta.
- **A09:** logs a stdout/stderr, recolectados por la plataforma.

Verificar con: `docker history --no-trunc <img> | grep -i password` → vacío;
`docker run --rm <img> id -u` → distinto de 0; `trivy image --severity HIGH,CRITICAL <img>` → sin hallazgos sin plan.
