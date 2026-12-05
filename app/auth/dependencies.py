"""Dependencias de FastAPI para autenticación y control de permisos.

El login guarda ``user_id`` en la sesión (cookie firmada). Estas dependencias
recuperan el usuario actual y restringen el acceso según los permisos de su rol
(ver ``app.auth.permisos``).
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.logging_config import get_logger
from app.models.usuario import Usuario

_sec = get_logger("seguridad")


class NotAuthenticatedError(Exception):
    """Se lanza cuando no hay usuario en sesión (se traduce a redirect al login)."""


def get_current_user(request: Request, db: Session = Depends(get_db)) -> Usuario:
    """Devuelve el usuario autenticado o lanza ``NotAuthenticatedError``."""
    user_id = request.session.get("user_id")
    if not user_id:
        raise NotAuthenticatedError()
    user = db.get(Usuario, user_id)
    # version_sesion: si cambió (contraseña nueva, blanqueo, desactivación),
    # la cookie quedó revocada aunque su firma siga siendo válida.
    if (
        user is None
        or not user.activo
        or request.session.get("ver") != (user.version_sesion or 0)
    ):
        request.session.clear()
        raise NotAuthenticatedError()
    return user


def require_permission(permiso: str) -> Callable[..., Usuario]:
    """Crea una dependencia que exige que el rol del usuario tenga ``permiso``."""

    def _checker(
        request: Request, user: Usuario = Depends(get_current_user)
    ) -> Usuario:
        if not user.puede(permiso):
            _sec.warning(
                "acceso_denegado usuario_id=%s permiso=%s ruta=%s",
                user.id,
                permiso,
                request.url.path,
            )
            # 403: autenticado pero sin permisos.
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tenés permisos para esta acción.",
            )
        return user

    return _checker


def redirect_to_login() -> RedirectResponse:
    """Helper para redirigir al login (usado por el handler de excepción)."""
    return RedirectResponse(url="/login", status_code=303)
