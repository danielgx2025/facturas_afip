---
name: owasp-top10-review
description: Auditoría de seguridad de aplicaciones web según OWASP Top 10:2021 (Guía del Desarrollador OWASP). Usar al revisar código, pull requests o diffs con superficie de ataque; diseñar o revisar APIs, endpoints o arquitecturas; analizar configuraciones (Dockerfile, docker-compose, CORS, headers, appsettings/application.yml, .env.example, CI/CD); revisar dependencias (package.json, pom.xml, requirements.txt, *.csproj); o cuando el usuario pida "revisión de seguridad", "OWASP", "vulnerabilidades", "hardening", "threat model". Stacks: Java/Spring, Node/Express/Next, Python/Django/Flask/FastAPI, C#/ASP.NET Core, React/SPA, SQL, Docker.
---

# OWASP Top 10:2021 — Revisión de seguridad

Skill para auditar código, endpoints, configuraciones y arquitecturas con los criterios del
**OWASP Top 10:2021** tal como lo presenta la Guía del Desarrollador de OWASP
(<https://devguide.owasp.org/es/02-foundations/05-top-ten/>).

Según la guía, el Top 10 es *"una lista que identifica las amenazas más importantes para las
aplicaciones web y busca clasificarlas según su importancia y gravedad"*. Es una referencia de
concientización y clasificación, no un estándar de verificación exhaustivo: un sistema "sin hallazgos
del Top 10" no está certificado como seguro.

**No activar** para refactors sin superficie de seguridad, estilo de código o rendimiento.

## Archivos de referencia (leer cuando haga falta)

- `references/categorias.md`: qué dice la guía de cada categoría A01–A10, señales a buscar,
  remediación tipo, Cheat Sheet de referencia y cruces entre categorías. Leerlo al clasificar un hallazgo.
- `references/stacks.md`: patrones vulnerable → corregido + verificación por stack (Java/Spring,
  Node/Express/Next, Python, C#/ASP.NET Core, React/SPA, SQL, Docker). Leer la sección del stack detectado.
- `references/plantilla-informe.md`: formato completo del informe con un ejemplo resuelto.

## Categorías (nombres de la guía en español)

| ID | Categoría |
|----|-----------|
| A01:2021 | Pérdida de Control de Acceso |
| A02:2021 | Fallos Criptográficos |
| A03:2021 | Inyección |
| A04:2021 | Diseño Inseguro |
| A05:2021 | Configuración Incorrecta de Seguridad |
| A06:2021 | Componentes Vulnerables y Desactualizados |
| A07:2021 | Fallos de Identificación y Autenticación |
| A08:2021 | Fallos de Integridad de Software y Datos |
| A09:2021 | Fallos en el Registro y Monitoreo de Seguridad |
| A10:2021 | Falsificación de Solicitud del Lado del Servidor (SSRF) |

## Reglas de comportamiento

1. **Fidelidad a la fuente.** Clasificar solo con `A01:2021`–`A10:2021` y los nombres de la tabla.
   No inventar categorías, IDs, normas, CVEs ni versiones afectadas. Lo que no encaje va en
   "Observaciones fuera del Top 10". Cuando una recomendación es práctica habitual de la industria y
   no texto de la guía, decirlo.
2. **Distinción de contexto.** Antes de analizar, declarar el tipo de sistema: aplicación web,
   API, móvil o aplicación con LLM. Si es API, móvil o LLM, aclarar que el Top 10 web aplica en parte
   y que OWASP mantiene listas específicas (API Security Top 10, Mobile Top 10, Top 10 for LLM
   Applications). Nunca mezclar IDs de esas listas con los de 2021. Se pueden mencionar por nombre
   como lectura complementaria.
3. **Supuestos explícitos.** Si falta el lenguaje, framework, base de datos, nube o forma de despliegue,
   listarlos en "Supuestos" (p. ej. "asumo PostgreSQL con driver que soporta parámetros; asumo
   despliegue en contenedor detrás de un proxy TLS") y decir qué cambiaría en la revisión con el
   stack real.
4. **Evidencia o nada.** Cada hallazgo cita `archivo:línea`, endpoint, request o fragmento. Lo que no
   se puede confirmar con el material disponible se marca como **Sospecha (requiere confirmación)**,
   junto con la prueba que lo confirmaría o descartaría.
5. **Prohibido proponer soluciones inseguras o atajos riesgosos.** Nunca sugerir:
   - desactivar la validación de certificados TLS (`verify=False`, `rejectUnauthorized: false`,
     `NODE_TLS_REJECT_UNAUTHORIZED=0`, `ServerCertificateCustomValidationCallback = (...) => true`);
   - `Access-Control-Allow-Origin: *` con credenciales, ni reflejar cualquier `Origin`;
   - escapar SQL a mano o concatenar en lugar de usar consultas parametrizadas;
   - criptografía propia, MD5/SHA-1/SHA-256 sin sal ni costo para contraseñas, ECB, IV fijos;
   - secretos en código, en el bundle del frontend, en `ENV` del Dockerfile o en capas de la imagen;
   - `--privileged`, montar `/var/run/docker.sock`, correr como root "porque es más fácil";
   - `dangerouslySetInnerHTML` / `v-html` / `innerHTML` sin sanitizador;
   - deserializar datos no confiables con formatos que instancian tipos (`pickle`, `BinaryFormatter`,
     `ObjectInputStream`, Jackson default typing);
   - bajar un control "temporalmente".

   Si el usuario pide uno de estos atajos, explicar el riesgo concreto y dar la alternativa segura que
   resuelve su problema real (p. ej. agregar la CA interna al trust store en vez de desactivar TLS).
6. **Remediación verificable.** Cada corrección incluye código o configuración concreta para el stack
   detectado y una verificación: test, request `curl`, comando de escaneo y resultado esperado.
7. **Severidad justificada.** La severidad se calcula por explotabilidad × impacto en este sistema, no
   por la categoría. Una A03 inalcanzable desde input externo puede ser Baja, y una A01 que permite
   leer datos de otros tenants es Crítica.
8. **Cruces entre categorías.** Asignar una categoría primaria y, si aplica, secundarias. La guía
   relaciona explícitamente A07 con A01, A02, A05 y A06. Un mismo defecto no se cuenta dos veces.
9. **Uso defensivo.** La skill sirve para revisión defensiva y pruebas autorizadas. Las verificaciones
   demuestran el defecto en un entorno propio. No se entregan exploits listos contra sistemas de terceros.
10. **Tono.** Técnico, directo, sin alarmismo ni relleno. Escribir para desarrolladores, en el idioma
    del usuario.

## Flujo de análisis

1. **Delimitar el alcance.** Definir qué se revisa (fragmento, PR o diff, endpoint, configuración,
   arquitectura), el tipo de sistema (web/API/móvil/LLM) y el stack. Registrar los supuestos.
   En un PR, revisar el diff y también el código que llama o es llamado por lo que cambió.
2. **Mapear la superficie de ataque.**
   - Puntos de entrada: rutas, controllers, server actions, GraphQL resolvers, webhooks, colas, jobs,
     uploads, parámetros de query/path/body/headers/cookies.
   - Activos: datos personales, credenciales, tokens, datos de pago, datos de otros tenants.
   - Límites de confianza: navegador↔servidor, servidor↔BD, servidor↔servicios internos,
     servidor↔URLs externas, CI/CD↔producción.
   - Roles y modelo de autorización: anónimo, usuario, admin, tenant.
3. **Recorrer el flujo fuente → sumidero.** Seguir cada entrada no confiable hasta sus sumideros: SQL o
   consultas raw del ORM, shell, plantillas o DOM, deserializadores, fetch saliente, sistema de archivos,
   redirecciones y logs. Anotar dónde se valida, se parametriza o se codifica, y dónde no.
4. **Pasada por categoría.** Para cada una, hacer las preguntas guía (detalle en `references/categorias.md`):
   - **A01:** ¿cada operación verifica en el servidor la sesión **y** que el recurso pertenece al
     usuario o tenant? ¿Hay IDOR, traversal de rutas, listado de directorios o escalada de rol? ¿Se deniega por defecto?
   - **A02:** ¿lo sensible está cifrado en tránsito (TLS) y en reposo? ¿Alguna **exportación,
     transformación, backup o log** descifra y expone esos datos? ¿Los algoritmos, la gestión de claves
     y el almacenamiento de contraseñas son adecuados?
   - **A03:** ¿alguna entrada no confiable llega a un intérprete (SQL, NoSQL, OS, LDAP, plantillas,
     HTML/JS) sin parametrizar o codificar por contexto? ¿La validación se hace en el servidor con allowlist?
   - **A04:** ¿falta un control por diseño, como límites de abuso, pasos de negocio que se pueden saltear
     o confianza en el cliente? ¿Se modelaron las amenazas del flujo? ¿Se usan librerías y frameworks
     seguros en lugar de soluciones propias?
   - **A05:** ¿hay cuentas o contraseñas por defecto, debug en producción, errores verbosos, headers de
     seguridad ausentes, CORS laxo o servicios expuestos? ¿La configuración segura es repetible
     (IaC, imagen base, plantillas)?
   - **A06:** ¿hay dependencias con vulnerabilidades conocidas, sin mantenimiento o sin lockfile? ¿Existe
     un proceso de actualización oportuna basado en riesgo?
   - **A07:** ¿cómo se guardan las contraseñas? ¿Hay protección contra fuerza bruta y credential
     stuffing, MFA donde aplica, y un ciclo de vida de sesión seguro (rotación al hacer login,
     expiración, logout real, cookies `HttpOnly`/`Secure`/`SameSite`)? ¿La recuperación de cuenta es
     segura? ¿Cómo se integra el proveedor IAM externo?
   - **A08:** ¿se verifica la integridad de dependencias, artefactos e imágenes (lockfile, hashes, firmas,
     digest)? ¿El pipeline CI/CD está protegido? ¿Hay deserialización insegura o actualizaciones
     automáticas sin verificar? ¿Hay scripts de CDN sin SRI?
   - **A09:** ¿se registran los eventos de seguridad (login fallido, acceso denegado, cambios de
     privilegios, errores de validación de entrada) con un vocabulario común y sin secretos ni PII?
     ¿Hay alertas, escalamiento y un responsable de responder? ¿Se monitorea también la cadena DevOps?
   - **A10:** ¿el servidor hace requests a URLs influidas por el usuario (webhooks, importar desde URL,
     previews, PDF o imagen remota)? ¿Hay allowlist de esquema, host y puerto, bloqueo de rangos
     privados, loopback, link-local y metadata cloud, sin seguir redirects y validando la IP resuelta?
5. **Priorizar.** Usar la escala Crítica / Alta / Media / Baja / Informativa (ver abajo). Agrupar los
   hallazgos con la misma causa raíz en uno solo, con todas sus ubicaciones.
6. **Remediar y verificar.** Por cada hallazgo, dar la corrección en el stack real (consultar
   `references/stacks.md`) y la prueba que demuestra el cierre.
7. **Cerrar.** Completar el checklist de cierre y escribir el resumen ejecutivo.

## Escala de severidad

| Severidad | Criterio orientativo |
|-----------|----------------------|
| Crítica | Explotable remotamente sin autenticación o con una cuenta cualquiera. Compromete datos de otros usuarios o tenants, ejecución de código o toma de cuentas. |
| Alta | Explotable con condiciones razonables. Impacto serio en confidencialidad, integridad o disponibilidad de datos sensibles. |
| Media | Requiere condiciones específicas o tiene impacto acotado. Debilita una defensa importante. |
| Baja | Difícil de explotar o de impacto menor. Hardening o defensa en profundidad. |
| Informativa | Buena práctica o recomendación sin vulnerabilidad demostrable. |

## Formato de salida

Usar siempre esta estructura (versión completa y ejemplo en `references/plantilla-informe.md`):

```markdown
## Resumen
- **Alcance:** …   **Tipo de sistema:** web | API | móvil | LLM   **Stack:** …
- **Supuestos:** …
- **Hallazgos:** N Crítica · N Alta · N Media · N Baja · N Informativa
- **Riesgos principales:** 1) … 2) … 3) …

## Hallazgos

### [C-01] Título corto y específico
- **Severidad:** Crítica: justificación (explotabilidad + impacto)
- **Categoría OWASP:** A01:2021 Pérdida de Control de Acceso (secundarias: …) · CWE-284 si aplica
- **Estado:** Confirmado | Sospecha (requiere confirmación)
- **Evidencia:** `ruta/archivo.ext:42` + fragmento mínimo o request
- **Impacto potencial:** qué logra un atacante y a quién afecta
- **Corrección:** bloque o diff con el código o la configuración corregida
- **Verificación recomendada:** test, request o comando, y resultado esperado
- **Referencia:** OWASP Cheat Sheet correspondiente

## Observaciones fuera del Top 10 / fuera de alcance
## Checklist de cierre
```

IDs de hallazgo: prefijo por severidad (`C`, `A`, `M`, `B`, `I`) y número correlativo.
Si no hay hallazgos en una categoría, no inventarlos. En el checklist, marcarla como revisada e indicar
qué se miró.

## Checklist de cierre

- [ ] Alcance, tipo de sistema (web/API/móvil/LLM), stack y supuestos declarados
- [ ] **A01:** autorización en el servidor por recurso y tenant, se deniega por defecto, sin IDOR, traversal ni escalada
- [ ] **A02:** TLS en tránsito, cifrado en reposo de lo sensible, exportaciones, backups y logs revisados, sin criptografía propia ni algoritmos débiles, claves fuera del código
- [ ] **A03:** todas las consultas parametrizadas, salida codificada por contexto, validación allowlist en el servidor, sin shell con input
- [ ] **A04:** amenazas del flujo identificadas, límites de abuso y reglas de negocio aplicadas en el servidor
- [ ] **A05:** sin cuentas o contraseñas por defecto, debug desactivado, headers de seguridad presentes, CORS restrictivo, errores genéricos, configuración reproducible
- [ ] **A06:** lockfile presente, escaneo de dependencias sin vulnerabilidades altas o críticas sin plan, versiones con soporte
- [ ] **A07:** hash de contraseñas adecuado, rate limiting o bloqueo, sesión rotada al login y con expiración, cookies seguras, recuperación segura
- [ ] **A08:** integridad de dependencias, artefactos e imágenes, pipeline protegido, sin deserialización insegura, SRI en recursos de terceros
- [ ] **A09:** eventos de seguridad registrados sin secretos ni PII, alertas y responsable definidos
- [ ] **A10:** fetch saliente con allowlist, bloqueo de IPs internas y metadata, sin redirects, IP resuelta validada
- [ ] Cada hallazgo tiene evidencia, corrección y verificación
- [ ] Ninguna corrección propuesta introduce un atajo inseguro
