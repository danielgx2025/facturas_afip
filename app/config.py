"""Configuración central de la aplicación.

Lee las variables de entorno desde ``.env`` mediante ``pydantic-settings`` y
expone un objeto ``settings`` tipado, reutilizable en todo el proyecto.

Las URLs de los web services de AFIP se resuelven automáticamente según
``AFIP_MODO`` (homologación o producción), de modo que el resto del código nunca
las tiene que hardcodear.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Raíz del proyecto (carpeta que contiene "app/").
BASE_DIR = Path(__file__).resolve().parent.parent

# --- URLs oficiales de los web services de AFIP ---
# Homologación = entorno de pruebas SIN validez fiscal.
WSAA_URL_HOMO = "https://wsaahomo.afip.gov.ar/ws/services/LoginCms?wsdl"
WSAA_URL_PROD = "https://wsaa.afip.gov.ar/ws/services/LoginCms?wsdl"
WSFE_URL_HOMO = "https://wswhomo.afip.gov.ar/wsfev1/service.asmx?WSDL"
WSFE_URL_PROD = "https://servicios1.afip.gov.ar/wsfev1/service.asmx?WSDL"
# Padrón — Constancia de Inscripción Alcance 5 (servicio ws_sr_constancia_inscripcion).
PADRON_A5_URL_HOMO = "https://awshomo.afip.gov.ar/sr-padron/webservices/personaServiceA5?wsdl"
PADRON_A5_URL_PROD = "https://aws.afip.gov.ar/sr-padron/webservices/personaServiceA5?wsdl"

# Placeholders de las plantillas .env*: nunca aceptarlos como secreto real.
SECRETOS_PLACEHOLDER = frozenset(
    {
        "",
        "cambiar-en-produccion",
        "CAMBIAR_POR_UNA_CLAVE_LARGA_Y_ALEATORIA",
        "__generar_clave_larga_aleatoria__",
        "__cambiar__",
        "cambiar_esta_clave",
        "admin",
    }
)
SECRET_KEY_MIN_LEN = 32


class Settings(BaseSettings):
    """Configuración de la aplicación cargada desde el entorno / ``.env``."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Base de datos MySQL ---
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "facturas_afip"
    # CA para conexión TLS a MySQL (recomendado si la base no está en el mismo
    # host). Vacío = sin TLS.
    db_ssl_ca: str = ""

    # --- Entorno AFIP ---
    afip_modo: str = Field(default="homologacion")  # "homologacion" | "produccion"
    afip_cache_dir: str = "./.afip_cache"

    # --- Seguridad web ---
    # Sin default: la app no arranca sin una clave fuerte (firma la cookie de
    # sesión; quien la conozca puede falsificar cualquier sesión).
    secret_key: str
    session_max_age: int = 43200  # 12 horas
    session_cookie_secure: bool | None = Field(default=None)  # override opcional

    # --- Rutas ---
    certs_dir: str = "./certs"
    pdfs_dir: str = "./pdfs"
    log_dir: str = "./logs"

    # --- Admin inicial (para init_db.py) ---
    # Sin contraseña por defecto: init_db.py se niega a crear el admin con una
    # clave vacía, placeholder o corta (ver scripts/init_db.py).
    admin_username: str = "admin"
    admin_email: str = "admin@example.com"
    admin_password: str = ""

    @field_validator("secret_key")
    @classmethod
    def _secret_key_fuerte(cls, valor: str) -> str:
        if valor.strip() in SECRETOS_PLACEHOLDER or len(valor) < SECRET_KEY_MIN_LEN:
            raise ValueError(
                "SECRET_KEY ausente o débil (mínimo "
                f"{SECRET_KEY_MIN_LEN} caracteres). Generá una con: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return valor

    # ------------------------------------------------------------------
    # Propiedades derivadas
    # ------------------------------------------------------------------
    @property
    def is_produccion(self) -> bool:
        """True si el modo configurado es producción (validez fiscal real)."""
        return self.afip_modo.strip().lower() == "produccion"

    @property
    def session_https_only(self) -> bool:
        """Si la cookie de sesión lleva el flag Secure (requiere HTTPS activo,
        o el navegador la descarta silenciosamente). Por defecto sigue
        is_produccion; SESSION_COOKIE_SECURE permite desacoplarlo cuando el
        modo AFIP es 'produccion' pero todavía no hay HTTPS terminado
        delante del proxy."""
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.is_produccion

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """Cadena de conexión SQLAlchemy para MySQL vía PyMySQL."""
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )

    @property
    def wsaa_url(self) -> str:
        """WSDL del WSAA según el modo (homologación / producción)."""
        return WSAA_URL_PROD if self.is_produccion else WSAA_URL_HOMO

    @property
    def wsfe_url(self) -> str:
        """WSDL del WSFEv1 según el modo (homologación / producción)."""
        return WSFE_URL_PROD if self.is_produccion else WSFE_URL_HOMO

    @property
    def padron_url(self) -> str:
        """WSDL del Padrón A5 (Constancia de Inscripción) según el modo."""
        return PADRON_A5_URL_PROD if self.is_produccion else PADRON_A5_URL_HOMO

    # --- Rutas absolutas resueltas ---
    @property
    def certs_path(self) -> Path:
        return (BASE_DIR / self.certs_dir).resolve()

    @property
    def pdfs_path(self) -> Path:
        return (BASE_DIR / self.pdfs_dir).resolve()

    @property
    def log_path(self) -> Path:
        return (BASE_DIR / self.log_dir).resolve()

    @property
    def afip_cache_path(self) -> Path:
        return (BASE_DIR / self.afip_cache_dir).resolve()

    def ensure_directories(self) -> None:
        """Crea las carpetas de trabajo si no existen."""
        for path in (
            self.certs_path,
            self.pdfs_path,
            self.log_path,
            self.afip_cache_path,
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Devuelve la configuración (cacheada como singleton)."""
    return Settings()


# Instancia global reutilizable.
settings = get_settings()
