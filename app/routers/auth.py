"""Router de autenticación: login y logout.

Protecciones (OWASP A07):
- bloqueo temporal tras ``MAX_INTENTOS`` fallidos consecutivos (persistido en
  la base: funciona con varios workers de uvicorn);
- verificación bcrypt también para usuarios inexistentes (hash señuelo), para
  no revelar por tiempo qué usuarios existen;
- la sesión se regenera al iniciar sesión (token CSRF nuevo + version_sesion);
- eventos de login registrados en el logger ``seguridad``.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.csrf import renovar_token
from app.auth.security import verificar_senuelo, verify_password
from app.database import get_db
from app.logging_config import get_logger
from app.models.usuario import Usuario
from app.web import flash, render

router = APIRouter(tags=["auth"])
_sec = get_logger("seguridad")

MAX_INTENTOS = 5
DURACION_BLOQUEO = timedelta(minutes=15)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "-"


def _login_fallido(request: Request):
    # Mismo mensaje para usuario inexistente, inactivo, bloqueado o clave
    # incorrecta: no da pistas al atacante.
    flash(request, "Usuario o contraseña incorrectos.", "danger")
    return render(request, "login.html", status_code=401)


@router.get("/login")
def login_form(request: Request):
    """Muestra el formulario de login (o redirige si ya hay sesión)."""
    if request.session.get("user_id"):
        return RedirectResponse(url="/facturas", status_code=303)
    return render(request, "login.html")


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    """Valida credenciales y crea la sesión."""
    user = db.query(Usuario).filter(Usuario.username == username).first()
    ahora = datetime.now()

    if user is None:
        verificar_senuelo(password)
        _sec.warning(
            "login_fallido motivo=usuario_inexistente usuario=%r ip=%s",
            username,
            _ip(request),
        )
        return _login_fallido(request)

    if user.bloqueado_hasta and user.bloqueado_hasta > ahora:
        verificar_senuelo(password)
        _sec.warning(
            "login_fallido motivo=bloqueado usuario_id=%s ip=%s", user.id, _ip(request)
        )
        return _login_fallido(request)

    if not verify_password(password, user.hashed_password) or not user.activo:
        motivo = "inactivo" if user.activo is False else "password"
        user.intentos_fallidos = (user.intentos_fallidos or 0) + 1
        if user.intentos_fallidos >= MAX_INTENTOS:
            user.bloqueado_hasta = ahora + DURACION_BLOQUEO
            user.intentos_fallidos = 0
            _sec.warning(
                "cuenta_bloqueada usuario_id=%s hasta=%s ip=%s",
                user.id,
                user.bloqueado_hasta.isoformat(timespec="seconds"),
                _ip(request),
            )
        db.commit()
        _sec.warning(
            "login_fallido motivo=%s usuario_id=%s ip=%s", motivo, user.id, _ip(request)
        )
        return _login_fallido(request)

    user.intentos_fallidos = 0
    user.bloqueado_hasta = None
    db.commit()

    # Regenera la sesión: descarta todo lo previo (incl. token CSRF) antes de
    # guardar la identidad del usuario.
    request.session.clear()
    renovar_token(request)
    request.session["user_id"] = user.id
    request.session["username"] = user.username
    request.session["rol"] = user.rol.nombre
    request.session["ver"] = user.version_sesion or 0
    _sec.info("login_ok usuario_id=%s ip=%s", user.id, _ip(request))
    flash(request, f"Bienvenido, {user.username}.", "success")
    return RedirectResponse(url="/facturas", status_code=303)


@router.post("/logout")
def logout(request: Request):
    """Cierra la sesión (POST + token CSRF: un sitio externo no puede forzarlo)."""
    _sec.info(
        "logout usuario_id=%s ip=%s", request.session.get("user_id"), _ip(request)
    )
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)
