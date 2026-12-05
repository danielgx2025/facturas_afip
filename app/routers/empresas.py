"""Router de empresas emisoras (alta, edición y certificados).

El acceso requiere el permiso ``empresas`` (gate aplicado al incluir el router en
``app.main``).
"""

from __future__ import annotations

import os
import re

from cryptography import x509
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.config import settings
from app.database import get_db
from app.logging_config import get_logger
from app.models.empresa import Empresa
from app.models.punto_venta import PuntoVenta
from app.models.usuario import Usuario
from app.web import flash, render

router = APIRouter(prefix="/empresas", tags=["empresas"])
_sec = get_logger("seguridad")

# El CUIT se usa como nombre de archivo del certificado: solo 11 dígitos
# (impide path traversal tipo "../app/x").
_CUIT_RE = re.compile(r"[0-9]{11}")
_MAX_PEM_BYTES = 64 * 1024


@router.get("")
def listar(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    empresas = db.query(Empresa).all()
    return render(request, "empresas/list.html", {"empresas": empresas}, user=user)


@router.get("/nueva")
def nueva_form(
    request: Request,
    user: Usuario = Depends(get_current_user),
):
    return render(request, "empresas/form.html", user=user)


def _leer_pem(archivo: UploadFile, es_clave: bool) -> bytes:
    """Lee el archivo subido y verifica que sea un certificado X.509 / clave
    privada PEM válidos y de tamaño razonable. Lanza ``ValueError`` si no."""
    datos = archivo.file.read(_MAX_PEM_BYTES + 1)
    if len(datos) > _MAX_PEM_BYTES:
        raise ValueError(f"El archivo '{archivo.filename}' es demasiado grande.")
    try:
        if es_clave:
            load_pem_private_key(datos, password=None)
        else:
            x509.load_pem_x509_certificate(datos)
    except (ValueError, TypeError) as exc:
        tipo = "una clave privada PEM sin contraseña" if es_clave else "un certificado PEM"
        raise ValueError(f"El archivo '{archivo.filename}' no es {tipo} válido.") from exc
    return datos


def _guardar_certificado(datos: bytes, nombre_destino: str) -> str:
    """Escribe un certificado/clave en certs/ (atómico, permisos 600) y
    devuelve su nombre relativo. Rechaza destinos fuera de certs/."""
    settings.ensure_directories()
    carpeta = settings.certs_path.resolve()
    destino = (carpeta / nombre_destino).resolve()
    if destino.parent != carpeta:
        raise ValueError("Ruta de certificado inválida.")
    temporal = destino.with_name(destino.name + ".tmp")
    temporal.write_bytes(datos)
    os.chmod(temporal, 0o600)
    os.replace(temporal, destino)
    return nombre_destino


def _validar_cuit(cuit: str) -> str | None:
    """Mensaje de error si el CUIT no son exactamente 11 dígitos."""
    if not _CUIT_RE.fullmatch(cuit):
        return "El CUIT debe tener exactamente 11 dígitos (sin guiones)."
    return None


def _obtener_empresa(db: Session, empresa_id: int) -> Empresa:
    empresa = db.get(Empresa, empresa_id)
    if empresa is None:
        raise HTTPException(status_code=404, detail="Empresa inexistente.")
    return empresa


def _obtener_punto_venta(db: Session, empresa_id: int, pv_id: int) -> PuntoVenta:
    pv = db.get(PuntoVenta, pv_id)
    if pv is None or pv.empresa_id != empresa_id:
        raise HTTPException(status_code=404, detail="Punto de venta inexistente.")
    return pv


@router.post("")
def crear(
    request: Request,
    cuit: str = Form(...),
    razon_social: str = Form(...),
    domicilio: str = Form(""),
    condicion_iva: str = Form("Responsable Inscripto"),
    ingresos_brutos: str = Form(""),
    inicio_actividades: str = Form(""),
    punto_venta: int = Form(1),
    cert: UploadFile = File(...),
    key: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Crea la empresa, guarda sus certificados y su punto de venta.

    Los archivos se escriben recién después del commit: un alta rechazada
    (CUIT duplicado, PEM inválido) nunca pisa los certificados de otra empresa.
    """
    cuit = cuit.strip()
    error = _validar_cuit(cuit)
    if error:
        flash(request, error, "warning")
        return RedirectResponse(url="/empresas/nueva", status_code=303)
    try:
        cert_pem = _leer_pem(cert, es_clave=False)
        key_pem = _leer_pem(key, es_clave=True)
    except ValueError as exc:
        flash(request, str(exc), "warning")
        return RedirectResponse(url="/empresas/nueva", status_code=303)
    cert_rel, key_rel = f"{cuit}.crt", f"{cuit}.key"

    empresa = Empresa(
        cuit=cuit,
        razon_social=razon_social,
        domicilio=domicilio,
        condicion_iva=condicion_iva,
        ingresos_brutos=ingresos_brutos,
        inicio_actividades=inicio_actividades,
        cert_path=cert_rel,
        key_path=key_rel,
        modo=settings.afip_modo,
        activo=True,
    )
    empresa.puntos_venta.append(
        PuntoVenta(numero=punto_venta, descripcion="Principal", activo=True)
    )
    db.add(empresa)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        flash(request, f"Ya existe una empresa con el CUIT {cuit}.", "warning")
        return RedirectResponse(url="/empresas/nueva", status_code=303)
    _guardar_certificado(cert_pem, cert_rel)
    _guardar_certificado(key_pem, key_rel)
    _sec.info("empresa_creada actor=%s empresa_id=%s cuit=%s", user.id, empresa.id, cuit)
    flash(request, f"Empresa '{razon_social}' creada.", "success")
    return RedirectResponse(url="/empresas", status_code=303)


@router.get("/{empresa_id}/editar")
def editar_form(
    request: Request,
    empresa_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    empresa = _obtener_empresa(db, empresa_id)
    return render(request, "empresas/form.html", {"empresa": empresa}, user=user)


@router.post("/{empresa_id}")
def actualizar(
    request: Request,
    empresa_id: int,
    cuit: str = Form(...),
    razon_social: str = Form(...),
    domicilio: str = Form(""),
    condicion_iva: str = Form("Responsable Inscripto"),
    ingresos_brutos: str = Form(""),
    inicio_actividades: str = Form(""),
    activo: bool = Form(False),  # checkbox: si no viene marcado, es False
    cert: UploadFile | None = File(None),
    key: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Actualiza los datos de la empresa.

    Los certificados son opcionales: solo se reemplaza el archivo que se suba;
    si un campo de archivo queda vacío, se conserva el actual.
    """
    empresa = _obtener_empresa(db, empresa_id)
    cuit = cuit.strip()
    url_editar = f"/empresas/{empresa_id}/editar"
    error = _validar_cuit(cuit)
    if error:
        flash(request, error, "warning")
        return RedirectResponse(url=url_editar, status_code=303)
    try:
        cert_pem = _leer_pem(cert, es_clave=False) if cert and cert.filename else None
        key_pem = _leer_pem(key, es_clave=True) if key and key.filename else None
    except ValueError as exc:
        flash(request, str(exc), "warning")
        return RedirectResponse(url=url_editar, status_code=303)

    empresa.cuit = cuit
    empresa.razon_social = razon_social
    empresa.domicilio = domicilio
    empresa.condicion_iva = condicion_iva
    empresa.ingresos_brutos = ingresos_brutos
    empresa.inicio_actividades = inicio_actividades
    empresa.activo = activo

    if cert_pem is not None:
        empresa.cert_path = f"{cuit}.crt"
    if key_pem is not None:
        empresa.key_path = f"{cuit}.key"

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        flash(request, f"Ya existe otra empresa con el CUIT {cuit}.", "warning")
        return RedirectResponse(url=url_editar, status_code=303)
    # Recién con el commit confirmado se tocan los archivos en disco.
    if cert_pem is not None:
        _guardar_certificado(cert_pem, empresa.cert_path)
    if key_pem is not None:
        _guardar_certificado(key_pem, empresa.key_path)
    if cert_pem is not None or key_pem is not None:
        _sec.info(
            "certificado_reemplazado actor=%s empresa_id=%s cert=%s key=%s",
            user.id, empresa.id, cert_pem is not None, key_pem is not None,
        )
    flash(request, f"Empresa '{razon_social}' actualizada.", "success")
    return RedirectResponse(url="/empresas", status_code=303)


@router.post("/{empresa_id}/puntos-venta")
def crear_punto_venta(
    request: Request,
    empresa_id: int,
    numero: int = Form(...),
    descripcion: str = Form(""),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    empresa = _obtener_empresa(db, empresa_id)
    empresa.puntos_venta.append(
        PuntoVenta(numero=numero, descripcion=descripcion.strip(), activo=True)
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        flash(request, f"La empresa ya tiene un punto de venta número {numero}.", "warning")
        return RedirectResponse(url=f"/empresas/{empresa_id}/editar", status_code=303)
    flash(request, f"Punto de venta {numero} agregado.", "success")
    return RedirectResponse(url=f"/empresas/{empresa_id}/editar", status_code=303)


@router.post("/{empresa_id}/puntos-venta/{pv_id}")
def actualizar_punto_venta(
    request: Request,
    empresa_id: int,
    pv_id: int,
    numero: int = Form(...),
    descripcion: str = Form(""),
    activo: bool = Form(False),  # checkbox: si no viene marcado, es False
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    _obtener_empresa(db, empresa_id)
    pv = _obtener_punto_venta(db, empresa_id, pv_id)
    pv.numero = numero
    pv.descripcion = descripcion.strip()
    pv.activo = activo
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        flash(request, f"La empresa ya tiene un punto de venta número {numero}.", "warning")
        return RedirectResponse(url=f"/empresas/{empresa_id}/editar", status_code=303)
    flash(request, f"Punto de venta {numero} actualizado.", "success")
    return RedirectResponse(url=f"/empresas/{empresa_id}/editar", status_code=303)
