"""Tests de regresión del hardening OWASP Top 10 (no requieren MySQL ni AFIP).

Ejecutar:
    .venv\\Scripts\\python.exe -m pytest -q tests/test_seguridad.py

Cubren: SECRET_KEY obligatorio (A02), política de contraseñas (A07), escape
del marcado de ReportLab / SSRF (A03/A10), validación de CUIT y PEM y destino
de certificados (A01), CSRF (A01), headers de seguridad y /docs (A05).
"""

from __future__ import annotations

import http.server
import io
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth.security import PASSWORD_MIN_LEN, validar_password
from app.config import Settings
from app.main import app
from app.routers import empresas as empresas_router
from app.services.pdf_service import _e

# --- A02: SECRET_KEY -------------------------------------------------------


@pytest.mark.parametrize(
    "clave", ["", "cambiar-en-produccion", "__generar_clave_larga_aleatoria__", "corta"]
)
def test_secret_key_debil_rechazada(clave):
    with pytest.raises(ValidationError):
        Settings(secret_key=clave, _env_file=None)


def test_secret_key_fuerte_aceptada():
    assert Settings(secret_key="x" * 48, _env_file=None).secret_key == "x" * 48


# --- A07: política de contraseñas ------------------------------------------


def test_password_corta_rechazada():
    assert validar_password("a" * (PASSWORD_MIN_LEN - 1)) is not None
    assert validar_password("") is not None


def test_password_larga_de_mas_rechazada():
    # bcrypt trunca a 72 bytes: mejor rechazar que truncar en silencio.
    assert validar_password("ñ" * 40) is not None


def test_password_valida():
    assert validar_password("una frase de paso larga") is None


# --- A03/A10: marcado de ReportLab -----------------------------------------


class _Testigo(http.server.BaseHTTPRequestHandler):
    hits: list[str] = []

    def do_GET(self):  # noqa: N802
        _Testigo.hits.append(self.path)
        self.send_response(404)
        self.end_headers()

    def log_message(self, *args):
        pass


def test_paragraph_no_dispara_requests_ni_rompe():
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    servidor = http.server.HTTPServer(("127.0.0.1", 0), _Testigo)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        malicioso = (
            f'A <img src="http://127.0.0.1:{servidor.server_port}/meta" '
            'width="5" height="5"/> & <b'
        )
        estilo = getSampleStyleSheet()["Normal"]
        SimpleDocTemplate(io.BytesIO()).build(
            [Paragraph(f"<b>Cliente:</b> {_e(malicioso)}", estilo)]
        )
    finally:
        servidor.shutdown()
    assert _Testigo.hits == []


def test_escape_none_y_numeros():
    assert _e(None) == ""
    assert _e(12) == "12"
    assert _e("Pérez & Cía <SA>") == "Pérez &amp; Cía &lt;SA&gt;"


# --- A01: certificados -----------------------------------------------------


@pytest.mark.parametrize(
    "cuit", ["../app/pwn", "2027973885", "202797388541", "20-27973885-4", "٢٠٢٧٩٧٣٨٨٥٤"]
)
def test_cuit_invalido(cuit):
    assert empresas_router._validar_cuit(cuit) is not None


def test_cuit_valido():
    assert empresas_router._validar_cuit("20279738854") is None


def test_guardar_certificado_fuera_de_certs(tmp_path, monkeypatch):
    monkeypatch.setattr(
        empresas_router,
        "settings",
        SimpleNamespace(certs_path=tmp_path, ensure_directories=lambda: None),
    )
    with pytest.raises(ValueError):
        empresas_router._guardar_certificado(b"x", "../pwn.crt")
    assert not (tmp_path.parent / "pwn.crt").exists()

    empresas_router._guardar_certificado(b"ok", "20279738854.crt")
    assert (tmp_path / "20279738854.crt").read_bytes() == b"ok"


def test_pem_invalido_rechazado():
    archivo = SimpleNamespace(filename="x.crt", file=io.BytesIO(b"no soy un PEM"))
    with pytest.raises(ValueError):
        empresas_router._leer_pem(archivo, es_clave=False)


# --- A01 (CSRF) y A05 (headers, /docs) --------------------------------------


@pytest.fixture()
def cliente():
    with TestClient(app, follow_redirects=False) as c:
        yield c


def test_headers_de_seguridad(cliente):
    r = cliente.get("/login")
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


@pytest.mark.parametrize("ruta", ["/docs", "/redoc", "/openapi.json"])
def test_docs_deshabilitados(cliente, ruta):
    assert cliente.get(ruta).status_code == 404


def test_post_sin_sesion_redirige_al_login(cliente):
    r = cliente.post("/login", data={"username": "x", "password": "y"})
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_post_con_token_incorrecto_403(cliente):
    cliente.get("/login")  # crea la sesión con su token
    r = cliente.post(
        "/login", data={"username": "x", "password": "y", "csrf_token": "falso"}
    )
    assert r.status_code == 403


def test_logout_por_get_ya_no_existe(cliente):
    assert cliente.get("/logout").status_code == 405


def test_login_form_incluye_token(cliente):
    r = cliente.get("/login")
    assert 'name="csrf_token"' in r.text
