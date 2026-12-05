"""Protección CSRF (synchronizer token guardado en la sesión).

- ``obtener_token`` genera (una vez por sesión) el token que ``web.render``
  inyecta en todas las plantillas: campo oculto ``csrf_token`` en cada
  ``<form method="post">`` y ``<meta name="csrf-token">`` para los ``fetch``
  (que lo mandan en el header ``X-CSRF-Token``).
- ``verificar_csrf`` es una dependencia global (ver ``app.main``) que rechaza
  con 403 todo POST/PUT/PATCH/DELETE cuyo token no coincida con el de la sesión.

Complementa a ``SameSite=Lax`` de la cookie de sesión, que no cubre ataques
desde subdominios del mismo sitio.
"""

from __future__ import annotations

import secrets

from fastapi import HTTPException, Request, status

from app.auth.dependencies import NotAuthenticatedError
from app.logging_config import get_logger

SESSION_KEY = "_csrf"
CAMPO_FORM = "csrf_token"
HEADER = "x-csrf-token"
_METODOS_PROTEGIDOS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

_sec = get_logger("seguridad")


def obtener_token(request: Request) -> str:
    """Devuelve el token CSRF de la sesión, creándolo si todavía no existe."""
    token = request.session.get(SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        request.session[SESSION_KEY] = token
    return token


def renovar_token(request: Request) -> str:
    """Genera un token nuevo (se llama al iniciar sesión)."""
    request.session[SESSION_KEY] = secrets.token_urlsafe(32)
    return request.session[SESSION_KEY]


async def verificar_csrf(request: Request) -> None:
    """Dependencia global: valida el token en los métodos que cambian estado."""
    if request.method not in _METODOS_PROTEGIDOS:
        return

    esperado = request.session.get(SESSION_KEY)
    if not esperado:
        # Sesión vencida o inexistente: se trata como "no autenticado" (redirect
        # al login, que genera un token nuevo) en vez de un 403 confuso.
        raise NotAuthenticatedError()

    enviado = request.headers.get(HEADER)
    if not enviado:
        # Starlette cachea el form parseado en el request: FastAPI lo reutiliza
        # para los parámetros Form/File del endpoint.
        form = await request.form()
        enviado = form.get(CAMPO_FORM)

    if not isinstance(enviado, str) or not secrets.compare_digest(enviado, esperado):
        _sec.warning(
            "csrf_rechazado ruta=%s ip=%s usuario_id=%s",
            request.url.path,
            request.client.host if request.client else "-",
            request.session.get("user_id"),
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF inválido. Recargá la página e intentá de nuevo.",
        )
