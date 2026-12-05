# Plantilla de informe de revisión OWASP Top 10:2021

## Estructura

```markdown
# Revisión de seguridad: <componente / PR / endpoint>

## Resumen
- **Alcance:** <archivos, PR, endpoints o arquitectura revisados; qué quedó fuera>
- **Tipo de sistema:** aplicación web | API | móvil | aplicación con LLM
  <si no es web: "El Top 10:2021 web aplica parcialmente; ver también OWASP <API Security | Mobile | LLM Applications> Top 10.">
- **Stack:** <lenguaje / framework / BD / despliegue>
- **Supuestos:** <lista; qué cambiaría si el stack real es otro>
- **Hallazgos:** N Crítica · N Alta · N Media · N Baja · N Informativa
- **Riesgos principales:** 1) … 2) … 3) …

## Hallazgos

### [C-01] <Título corto y específico>
- **Severidad:** Crítica: <explotabilidad + impacto en este sistema>
- **Categoría OWASP:** A0X:2021 <nombre de la guía> (secundarias: A0Y:2021) · <CWE si aplica>
- **Estado:** Confirmado | Sospecha (requiere confirmación: <qué prueba lo confirma>)
- **Evidencia:** `<ruta/archivo.ext:línea>`
  ```<lang>
  <fragmento mínimo vulnerable>
  ```
- **Impacto potencial:** <qué logra un atacante, qué datos o usuarios afecta>
- **Corrección:**
  ```<lang>
  <código / configuración corregida>
  ```
- **Verificación recomendada:** <test / curl / comando> → <resultado esperado>
- **Referencia:** OWASP <nombre> Cheat Sheet

## Observaciones fuera del Top 10 / fuera de alcance
- <cosas relevantes que no encajan en A01–A10, o áreas no revisadas>

## Checklist de cierre
- [x] A01 … (qué se revisó)
- [ ] A06 … (no revisado: no se proveyó el lockfile)
```

## Convenciones

- IDs: `C-` Crítica, `A-` Alta, `M-` Media, `B-` Baja, `I-` Informativa, numerados por severidad.
- Ordenar los hallazgos por severidad y, dentro de cada severidad, por facilidad de explotación.
- Un hallazgo por causa raíz. Si aparece en varios lugares, listar todas las ubicaciones en la evidencia.
- No incluir secretos reales encontrados: mostrar solo el prefijo (`sk_live_ab…`) e indicar que hay que rotarlos.

## Ejemplo resuelto

**Entrada:** endpoint Express + PostgreSQL (`pg`), sin más contexto.

```js
// routes/pedidos.js
router.get("/pedidos/:id", requireLogin, async (req, res) => {
  const { rows } = await pool.query(
    `SELECT * FROM pedidos WHERE id = ${req.params.id}`
  );
  if (!rows[0]) return res.status(404).send("No existe");
  res.json(rows[0]);
});
```

**Salida:**

```markdown
# Revisión de seguridad: GET /pedidos/:id

## Resumen
- **Alcance:** `routes/pedidos.js` (handler GET /pedidos/:id). No se revisaron `requireLogin` ni el esquema de la BD.
- **Tipo de sistema:** API JSON consumida por una aplicación web. El Top 10:2021 aplica; para APIs ver también OWASP API Security Top 10.
- **Stack:** Node.js + Express + `pg` (PostgreSQL).
- **Supuestos:** `requireLogin` valida la sesión y deja el usuario en `req.user`; la tabla `pedidos` tiene `usuario_id`. Si el aislamiento es por organización, filtrar por `org_id` en lugar de `usuario_id`.
- **Hallazgos:** 2 Crítica · 0 Alta · 0 Media · 0 Baja · 0 Informativa
- **Riesgos principales:** 1) Inyección SQL en `:id`; 2) cualquier usuario autenticado lee pedidos ajenos.

## Hallazgos

### [C-01] Inyección SQL en el parámetro `id`
- **Severidad:** Crítica: alcanzable por cualquier usuario autenticado, permite leer o modificar toda la base.
- **Categoría OWASP:** A03:2021 Inyección · CWE-89
- **Estado:** Confirmado
- **Evidencia:** `routes/pedidos.js:4`, interpolación de `req.params.id` en el SQL.
- **Impacto potencial:** lectura de cualquier tabla (usuarios, hashes, datos de pago) vía `UNION`, y potencialmente escritura según los privilegios del usuario de BD.
- **Corrección:**
  ```js
  const id = Number.parseInt(req.params.id, 10);
  if (!Number.isSafeInteger(id) || id <= 0) return res.status(400).json({ error: "id inválido" });
  const { rows } = await pool.query(
    "SELECT id, fecha, total, estado FROM pedidos WHERE id = $1 AND usuario_id = $2",
    [id, req.user.id]
  );
  ```
- **Verificación recomendada:** test de integración `GET /pedidos/1%20OR%201=1` → 400; `GET /pedidos/1 UNION SELECT ...` → 400; revisar que no queden template literals en `pool.query` (`grep -rn "query(\`" src/`) → sin resultados con `${`.
- **Referencia:** OWASP SQL Injection Prevention Cheat Sheet, Query Parameterization Cheat Sheet.

### [C-02] Acceso a pedidos de otros usuarios (IDOR)
- **Severidad:** Crítica: basta con cambiar el número en la URL para leer datos de otros clientes.
- **Categoría OWASP:** A01:2021 Pérdida de Control de Acceso · CWE-639 (relacionada con CWE-284)
- **Estado:** Confirmado
- **Evidencia:** `routes/pedidos.js:3-5`, la consulta filtra solo por `id`, sin el dueño.
- **Impacto potencial:** enumeración de todos los pedidos con datos personales de clientes.
- **Corrección:** filtrar por dueño en la misma consulta (`AND usuario_id = $2`, ver C-01) y responder 404 (no 403) para no confirmar existencia. Devolver columnas explícitas en lugar de `SELECT *`.
- **Verificación recomendada:** test con dos usuarios: A crea un pedido y B hace `GET /pedidos/<id de A>` → 404.
- **Referencia:** OWASP Authorization Cheat Sheet, Insecure Direct Object Reference Prevention Cheat Sheet.

## Observaciones fuera del Top 10 / fuera de alcance
- `requireLogin` no fue provisto: confirmar en A07 (expiración y rotación de sesión, cookies).
- Considerar registrar los 404 repetidos por usuario como señal de enumeración (A09).

## Checklist de cierre
- [x] Alcance, tipo, stack y supuestos declarados
- [x] A01: falta el filtro por dueño (C-02)
- [x] A03: SQL interpolado (C-01)
- [ ] A05/A06/A08: no se proveyó configuración ni dependencias
- [ ] A07: middleware de sesión no provisto
- [x] A10: el endpoint no hace requests salientes
- [x] Cada hallazgo tiene evidencia, corrección y verificación; sin atajos inseguros
```
