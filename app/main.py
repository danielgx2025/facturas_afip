"""Punto de entrada de la aplicación web (FastAPI).

Crea la app, configura logging, middleware de sesión, archivos estáticos,
plantillas Jinja2 y monta los routers. Ejecutar con:

    uvicorn app.main:app --reload
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.auth.csrf import verificar_csrf
from app.auth.dependencies import NotAuthenticatedError, require_permission
from app.config import settings
from app.logging_config import setup_logging
from app.routers import (
    auth,
    clientes,
    cuenta,
    dashboard,
    empresas,
    facturas,
    productos,
    reportes,
    roles,
    usuarios,
)

setup_logging()
settings.ensure_directories()

# Sin /docs, /redoc ni /openapi.json: es una app web, no una API pública, y
# esos endpoints exponen el mapa completo de rutas sin autenticación.
# verificar_csrf corre en TODAS las rutas (solo actúa en POST/PUT/PATCH/DELETE).
app = FastAPI(
    title="Sistema de Facturación Electrónica AFIP",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    dependencies=[Depends(verificar_csrf)],
)

# Headers de seguridad en todas las respuestas. HSTS se configura en el proxy
# TLS (es quien sabe si la conexión es HTTPS). La CSP se limita a
# frame-ancestors (anti-clickjacking) porque las plantillas usan <script>
# inline; ampliarla requiere migrar ese JS a archivos estáticos o usar nonces.
_HEADERS_SEGURIDAD = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'self'; "
    "form-action 'self'; object-src 'none'",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@app.middleware("http")
async def headers_seguridad(request: Request, call_next):
    respuesta = await call_next(request)
    for nombre, valor in _HEADERS_SEGURIDAD.items():
        respuesta.headers.setdefault(nombre, valor)
    return respuesta


# Sesiones firmadas por cookie (login web).
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    max_age=settings.session_max_age,
    same_site="lax",
    https_only=settings.session_https_only,
)

# Archivos estáticos (CSS/JS/Bootstrap).
_STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.exception_handler(NotAuthenticatedError)
async def not_authenticated_handler(
    request: Request, exc: NotAuthenticatedError
) -> RedirectResponse:
    """Sin sesión activa: redirige al formulario de login."""
    return RedirectResponse(url="/login", status_code=303)


# Routers de la aplicación. El gate de permiso se aplica al incluir cada router;
# cada ruta conserva su propio Depends(get_current_user) para tener el objeto user.
app.include_router(auth.router)
app.include_router(cuenta.router)
app.include_router(
    empresas.router, dependencies=[Depends(require_permission("empresas"))]
)
app.include_router(
    clientes.router, dependencies=[Depends(require_permission("clientes"))]
)
app.include_router(
    productos.router, dependencies=[Depends(require_permission("productos"))]
)
app.include_router(
    facturas.router, dependencies=[Depends(require_permission("facturas"))]
)
app.include_router(
    dashboard.router, dependencies=[Depends(require_permission("dashboard"))]
)
app.include_router(
    reportes.router, dependencies=[Depends(require_permission("reportes"))]
)
app.include_router(
    usuarios.router, dependencies=[Depends(require_permission("usuarios"))]
)
app.include_router(roles.router, dependencies=[Depends(require_permission("usuarios"))])


@app.get("/", include_in_schema=False)
def index(request: Request) -> RedirectResponse:
    """Redirige al panel si hay sesión, o al login en caso contrario."""
    if request.session.get("user_id"):
        return RedirectResponse(url="/facturas", status_code=303)
    return RedirectResponse(url="/login", status_code=303)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    """Endpoint simple de verificación de estado."""
    return {"status": "ok", "modo_afip": settings.afip_modo}
