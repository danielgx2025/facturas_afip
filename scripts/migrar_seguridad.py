"""Migración idempotente: columnas de seguridad en ``usuarios``.

Agrega a una base existente las columnas introducidas por el hardening OWASP:

- ``intentos_fallidos`` / ``bloqueado_hasta``: bloqueo temporal por fuerza bruta.
- ``version_sesion``: revocación de sesiones al cambiar la contraseña.

Es **idempotente** (verifica ``SHOW COLUMNS`` antes de cada ``ALTER TABLE``) y la
invoca ``init_db.py`` (que corre en cada arranque del contenedor) justo después
de ``create_all`` y antes de cualquier consulta ORM. En bases nuevas no hace
nada: ``create_all`` ya crea la tabla con estas columnas.

Uso:
    python scripts/migrar_seguridad.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402
from app.logging_config import get_logger  # noqa: E402

logger = get_logger("migrar_seguridad")

# Nombre de columna -> DDL (constantes: nunca interpolar input externo acá).
COLUMNAS_USUARIOS: dict[str, str] = {
    "intentos_fallidos": "ALTER TABLE usuarios ADD COLUMN intentos_fallidos "
    "INT NOT NULL DEFAULT 0",
    "bloqueado_hasta": "ALTER TABLE usuarios ADD COLUMN bloqueado_hasta DATETIME NULL",
    "version_sesion": "ALTER TABLE usuarios ADD COLUMN version_sesion "
    "INT NOT NULL DEFAULT 0",
}


def _columna_existe(conn, tabla: str, columna: str) -> bool:
    res = conn.execute(
        text(
            "SELECT 1 FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND COLUMN_NAME = :c"
        ),
        {"t": tabla, "c": columna},
    )
    return res.first() is not None


def _tabla_existe(conn, tabla: str) -> bool:
    res = conn.execute(
        text(
            "SELECT 1 FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"
        ),
        {"t": tabla},
    )
    return res.first() is not None


def migrar() -> None:
    with engine.begin() as conn:
        if not _tabla_existe(conn, "usuarios"):
            # Base nueva: init_db.py la crea con create_all ya completa.
            logger.info("Tabla usuarios inexistente; nada que migrar.")
            return
        for columna, ddl in COLUMNAS_USUARIOS.items():
            if _columna_existe(conn, "usuarios", columna):
                continue
            conn.execute(text(ddl))
            logger.info("Columna usuarios.%s agregada.", columna)
    logger.info("Migración de seguridad completada.")


if __name__ == "__main__":
    migrar()
