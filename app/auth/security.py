"""Utilidades de seguridad: hashing y verificación de contraseñas.

Usa la librería ``bcrypt`` directamente (en lugar de passlib, que quedó sin
mantenimiento y es incompatible con bcrypt moderno). bcrypt opera sobre los
primeros 72 bytes de la contraseña; se recorta explícitamente para evitar el
error de versiones recientes que rechazan secretos más largos.
"""

from __future__ import annotations

import bcrypt

_MAX_BCRYPT_BYTES = 72


def _to_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:_MAX_BCRYPT_BYTES]


def hash_password(plain_password: str) -> str:
    """Devuelve el hash bcrypt de una contraseña en texto plano."""
    return bcrypt.hashpw(_to_bytes(plain_password), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica una contraseña contra su hash almacenado."""
    try:
        return bcrypt.checkpw(
            _to_bytes(plain_password), hashed_password.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


# --- Política de contraseñas ---
PASSWORD_MIN_LEN = 12


def validar_password(password: str) -> str | None:
    """Devuelve un mensaje de error si ``password`` no cumple la política, o
    ``None`` si es aceptable. Mínimo de longitud (sin reglas de composición,
    según la práctica habitual: longitud > complejidad)."""
    if len(password or "") < PASSWORD_MIN_LEN:
        return f"La contraseña debe tener al menos {PASSWORD_MIN_LEN} caracteres."
    if len(password.encode("utf-8")) > _MAX_BCRYPT_BYTES:
        return f"La contraseña no puede superar {_MAX_BCRYPT_BYTES} bytes."
    return None


# Hash señuelo: cuando el usuario no existe se verifica igual contra este hash,
# para que el tiempo de respuesta no revele qué nombres de usuario existen.
_HASH_SENUELO = hash_password("senuelo-para-igualar-tiempos-de-login")


def verificar_senuelo(plain_password: str) -> None:
    """Consume el mismo tiempo que una verificación real (resultado ignorado)."""
    verify_password(plain_password, _HASH_SENUELO)
