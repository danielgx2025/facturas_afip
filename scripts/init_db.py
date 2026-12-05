"""Inicializa la base de datos.

- Crea todas las tablas (si no existen).
- Crea el usuario administrador inicial (datos tomados del ``.env``).
- Crea una empresa emisora demo con un punto de venta, apuntando a los
  certificados de homologación ubicados en ``certs/``.

Uso:
    python scripts/init_db.py

Requisitos previos:
    - La base de datos MySQL indicada en ``.env`` debe existir. Crearla con:
        CREATE DATABASE facturas_afip CHARACTER SET utf8mb4;
"""

from __future__ import annotations

import sys
from pathlib import Path

# Permite ejecutar el script directamente (python scripts/init_db.py).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts hermanos

from app.auth.permisos import PERMISO_ADMIN, PERMISOS  # noqa: E402
from app.auth.security import hash_password, validar_password  # noqa: E402
from app.config import SECRETOS_PLACEHOLDER, settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.logging_config import get_logger  # noqa: E402
from app.models import Empresa, PuntoVenta, Rol, Usuario  # noqa: E402
from migrar_seguridad import migrar as migrar_seguridad  # noqa: E402

# Roles base sembrados al inicializar (idempotente). El rol "admin" es de sistema
# (protegido) y tiene todos los permisos del catálogo.
ROLES_BASE: dict[str, dict] = {
    "admin": {
        "descripcion": "Acceso total: gestiona empresas, usuarios y roles.",
        "permisos": list(PERMISOS.keys()),
        "sistema": True,
    },
    "facturador": {
        "descripcion": "Emite y consulta comprobantes.",
        "permisos": ["dashboard", "facturas", "reportes", "clientes", "productos"],
        "sistema": False,
    },
}

# Importante: importar app.models (arriba) registra TODOS los modelos en
# Base.metadata antes de create_all.

logger = get_logger("init_db")


def crear_tablas() -> None:
    """Crea el esquema completo en la base de datos."""
    Base.metadata.create_all(bind=engine)
    logger.info("Tablas creadas/verificadas en '%s'.", settings.db_name)


def crear_roles_base() -> None:
    """Crea/actualiza los roles base (idempotente).

    Crea los roles faltantes y, para los ya existentes, garantiza que el rol de
    sistema conserve todos los permisos (no toca roles personalizados).
    """
    with SessionLocal() as db:
        for nombre, datos in ROLES_BASE.items():
            rol = db.query(Rol).filter(Rol.nombre == nombre).first()
            if rol is None:
                db.add(
                    Rol(
                        nombre=nombre,
                        descripcion=datos["descripcion"],
                        permisos=list(datos["permisos"]),
                        sistema=datos["sistema"],
                    )
                )
                logger.info("Rol base '%s' creado.", nombre)
            elif datos["sistema"]:
                # El rol de sistema siempre debe estar protegido y con todos los
                # permisos (cubre catálogos ampliados en versiones futuras).
                rol.sistema = True
                rol.permisos = list(datos["permisos"])
        db.commit()


def crear_admin() -> None:
    """Crea el usuario administrador inicial, solo si hace falta.

    No hace nada si ya existe ese usuario o si ya hay algún usuario activo con
    el permiso de administración (así, renombrar o borrar el admin inicial no
    hace que reaparezca en el próximo arranque del contenedor). Se niega a
    crearlo con una ``ADMIN_PASSWORD`` vacía, placeholder o corta.
    """
    with SessionLocal() as db:
        existe = (
            db.query(Usuario)
            .filter(Usuario.username == settings.admin_username)
            .first()
        )
        if existe:
            logger.info("El usuario admin '%s' ya existe.", settings.admin_username)
            return
        if any(
            u.puede(PERMISO_ADMIN)
            for u in db.query(Usuario).filter(Usuario.activo.is_(True)).all()
        ):
            logger.info("Ya hay un administrador activo; no se crea el admin inicial.")
            return
        if settings.admin_password.strip() in SECRETOS_PLACEHOLDER:
            raise SystemExit(
                "ADMIN_PASSWORD no está configurada (o es un placeholder): "
                "definila en .env para crear el administrador inicial."
            )
        error = validar_password(settings.admin_password)
        if error:
            raise SystemExit(f"ADMIN_PASSWORD inválida: {error}")
        rol_admin = db.query(Rol).filter(Rol.nombre == "admin").first()
        if rol_admin is None:
            logger.error("No existe el rol 'admin'; ejecutá crear_roles_base primero.")
            return
        admin = Usuario(
            username=settings.admin_username,
            email=settings.admin_email,
            hashed_password=hash_password(settings.admin_password),
            rol_id=rol_admin.id,
            activo=True,
        )
        db.add(admin)
        db.commit()
        logger.info("Usuario admin '%s' creado.", settings.admin_username)


def crear_empresa_demo() -> None:
    """Crea una empresa emisora demo + punto de venta (homologación).

    NOTA: por defecto NO se llama desde main(). La empresa real se registra con
    sus certificados reales mediante scripts/preparar_certificado.py (a partir de
    un .p12) o desde la pantalla web de Empresas. Esta función queda disponible
    solo como referencia/seed manual con datos ficticios.
    """
    with SessionLocal() as db:
        if db.query(Empresa).first():
            logger.info("Ya existe al menos una empresa; no se crea la demo.")
            return
        empresa = Empresa(
            cuit="20111111112",  # <-- REEMPLAZAR por tu CUIT de homologación
            razon_social="Empresa Demo S.A.",
            domicilio="Calle Falsa 123 - CABA",
            condicion_iva="Responsable Inscripto",
            ingresos_brutos="",
            inicio_actividades="2020-01-01",
            cert_path="empresa_demo.crt",  # relativo a certs/
            key_path="empresa_demo.key",  # relativo a certs/
            modo="homologacion",
            activo=True,
        )
        empresa.puntos_venta.append(
            PuntoVenta(numero=1, descripcion="Punto de venta principal", activo=True)
        )
        db.add(empresa)
        db.commit()
        logger.info("Empresa demo creada (CUIT %s).", empresa.cuit)


def main() -> None:
    settings.ensure_directories()
    crear_tablas()
    # ALTER TABLE de columnas nuevas ANTES de cualquier consulta ORM: el modelo
    # Usuario ya las incluye en sus SELECT y sobre una base existente fallaría
    # con "Unknown column" (create_all no agrega columnas a tablas existentes).
    migrar_seguridad()
    crear_roles_base()
    crear_admin()
    # La empresa emisora se registra con scripts/preparar_certificado.py
    # (desde el .p12) o desde la web. No se crea una empresa demo ficticia.
    logger.info("Inicialización completada.")


if __name__ == "__main__":
    main()
