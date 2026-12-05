"""Capa de acceso a datos: engine, sesión y base declarativa de SQLAlchemy."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# ``pool_pre_ping`` evita errores por conexiones MySQL que el servidor cerró
# por inactividad (típico "MySQL server has gone away").
# TLS hacia MySQL si se configuró DB_SSL_CA (recomendado cuando la base no
# está en el mismo host): PyMySQL valida el certificado del servidor contra
# esa CA (y su hostname).
_connect_args: dict = {}
if settings.db_ssl_ca:
    _connect_args["ssl"] = {"ca": settings.db_ssl_ca, "check_hostname": True}

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=False,
    connect_args=_connect_args,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base declarativa común a todos los modelos ORM."""


def get_db() -> Generator[Session, None, None]:
    """Dependencia de FastAPI: provee una sesión y la cierra al finalizar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
