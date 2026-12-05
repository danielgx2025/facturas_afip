"""Generación del PDF del comprobante con el QR fiscal de AFIP.

El QR sigue la especificación de AFIP (RG 4892): un JSON con los datos del
comprobante, codificado en base64 y embebido en la URL
``https://www.afip.gob.ar/fe/qr/?p=<base64>``.
"""

from __future__ import annotations

import base64
import json
from io import BytesIO
from xml.sax.saxutils import escape as _xml_escape

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from app.afip.constants import LETRA_COMPROBANTE, TIPOS_COMPROBANTE
from app.config import settings

from app.logging_config import get_logger
from app.models.cliente import Cliente
from app.models.comprobante import Comprobante
from app.models.empresa import Empresa
from app.services.estado_cuenta import EstadoCuenta
from app.services.reportes import calcular_totales

logger = get_logger("pdf")


def _e(valor: object) -> str:
    """Escapa un dato variable para usarlo dentro de un ``Paragraph``.

    ReportLab interpreta el texto de ``Paragraph`` como marcado: sin escapar,
    un dato como ``<img src="http://...">`` dispara un request saliente (SSRF)
    y un ``<`` suelto hace fallar la generación del PDF. Todo dato que venga
    de la base o del request pasa por acá; el marcado propio (``<b>``,
    ``<br/>``) se escribe literal alrededor.
    """
    return _xml_escape("" if valor is None else str(valor))


QR_BASE_URL = "https://www.afip.gob.ar/fe/qr/?p="


def _construir_qr_afip(comprobante: Comprobante) -> BytesIO:
    """Construye el QR fiscal de AFIP y lo devuelve como PNG en memoria."""
    empresa = comprobante.empresa
    cliente = comprobante.cliente

    datos = {
        "ver": 1,
        "fecha": comprobante.fecha,
        "cuit": int(empresa.cuit),
        "ptoVta": comprobante.punto_venta,
        "tipoCmp": comprobante.tipo_cbte,
        "nroCmp": comprobante.numero,
        "importe": float(comprobante.importe_total),
        "moneda": comprobante.moneda,
        "ctz": float(comprobante.cotizacion),
        "tipoDocRec": cliente.tipo_doc,
        "nroDocRec": int(cliente.nro_doc or 0),
        "tipoCodAut": "E",  # E = CAE
        "codAut": int(comprobante.cae) if comprobante.cae else 0,
    }
    json_str = json.dumps(datos, separators=(",", ":"))
    b64 = base64.b64encode(json_str.encode("utf-8")).decode("ascii")
    url = QR_BASE_URL + b64

    img = qrcode.make(url)
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def _nombre_archivo(comprobante: Comprobante) -> str:
    letra = LETRA_COMPROBANTE.get(comprobante.tipo_cbte, "X")
    return (
        f"{comprobante.empresa.cuit}_{letra}"
        f"{comprobante.punto_venta:04d}-{comprobante.numero:08d}.pdf"
    )


def generar_pdf_comprobante(db: Session, comprobante: Comprobante) -> str:
    """Genera el PDF del comprobante y devuelve la ruta absoluta del archivo."""
    settings.ensure_directories()
    output_path = settings.pdfs_path / _nombre_archivo(comprobante)

    empresa = comprobante.empresa
    cliente = comprobante.cliente
    letra = LETRA_COMPROBANTE.get(comprobante.tipo_cbte, "X")
    tipo_nombre = TIPOS_COMPROBANTE.get(comprobante.tipo_cbte, "Comprobante")

    styles = getSampleStyleSheet()
    style_normal = styles["Normal"]
    style_small = styles["Normal"].clone("small")
    style_small.fontSize = 8
    style_title = styles["Title"]

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    elementos: list = []

    # --- Encabezado: emisor + recuadro de letra ---
    cabecera = Table(
        [
            [
                Paragraph(
                    f"<b>{_e(empresa.razon_social)}</b><br/>"
                    f"CUIT: {_e(empresa.cuit)}<br/>"
                    f"{_e(empresa.domicilio)}<br/>"
                    f"{_e(empresa.condicion_iva)}",
                    style_normal,
                ),
                Paragraph(f"<b>{_e(letra)}</b>", style_title),
                Paragraph(
                    f"<b>{_e(tipo_nombre)}</b><br/>"
                    f"N°: {comprobante.punto_venta:04d}-{comprobante.numero:08d}<br/>"
                    f"Fecha: {_e(comprobante.fecha)}",
                    style_normal,
                ),
            ]
        ],
        colWidths=[80 * mm, 20 * mm, 80 * mm],
    )
    cabecera.setStyle(
        TableStyle(
            [
                ("BOX", (1, 0), (1, 0), 1, colors.black),
                ("ALIGN", (1, 0), (1, 0), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elementos.append(cabecera)
    elementos.append(Spacer(1, 6 * mm))

    # --- Datos del receptor ---
    elementos.append(
        Paragraph(
            f"<b>Cliente:</b> {_e(cliente.razon_social)} &nbsp;&nbsp; "
            f"<b>Doc:</b> {_e(cliente.nro_doc)} &nbsp;&nbsp; "
            f"<b>Cond. IVA:</b> {_e(cliente.condicion_iva)}",
            style_normal,
        )
    )
    if cliente.domicilio:
        elementos.append(
            Paragraph(f"<b>Domicilio:</b> {_e(cliente.domicilio)}", style_small)
        )
    elementos.append(Spacer(1, 4 * mm))

    # --- Detalle de ítems ---
    filas = [["Descripción", "Cant.", "P. Unit.", "Alíc. IVA", "Subtotal"]]
    for item in comprobante.items:
        filas.append(
            [
                item.descripcion,
                f"{item.cantidad}",
                f"${item.precio_unitario}",
                f"{item.alicuota_iva}%",
                f"${item.subtotal}",
            ]
        )
    tabla = Table(filas, colWidths=[80 * mm, 20 * mm, 25 * mm, 20 * mm, 25 * mm])
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#343a40")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ]
        )
    )
    elementos.append(tabla)
    elementos.append(Spacer(1, 4 * mm))

    # --- Totales (en facturas B no se discrimina IVA al cliente, pero lo mostramos) ---
    totales = Table(
        [
            ["Neto Gravado:", f"${comprobante.importe_neto}"],
            ["IVA:", f"${comprobante.importe_iva}"],
            ["TOTAL:", f"${comprobante.importe_total}"],
        ],
        colWidths=[40 * mm, 35 * mm],
        hAlign="RIGHT",
    )
    totales.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
            ]
        )
    )
    elementos.append(totales)
    elementos.append(Spacer(1, 6 * mm))

    # --- QR fiscal + CAE ---
    qr_buffer = _construir_qr_afip(comprobante)
    qr_img = Image(qr_buffer, width=30 * mm, height=30 * mm)
    pie = Table(
        [
            [
                qr_img,
                Paragraph(
                    f"<b>CAE N°:</b> {_e(comprobante.cae)}<br/>"
                    f"<b>Vencimiento CAE:</b> {_e(comprobante.cae_vencimiento)}",
                    style_normal,
                ),
            ]
        ],
        colWidths=[35 * mm, 100 * mm],
    )
    pie.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    elementos.append(pie)

    if not settings.is_produccion:
        elementos.append(Spacer(1, 4 * mm))
        elementos.append(
            Paragraph(
                "<b>COMPROBANTE EMITIDO EN HOMOLOGACIÓN - SIN VALIDEZ FISCAL</b>",
                style_small,
            )
        )

    doc.build(elementos)
    logger.info("PDF generado: %s", output_path)
    return str(output_path)


def generar_pdf_reporte_facturas(
    comprobantes: list[Comprobante],
    *,
    fecha_inicio: str,
    fecha_fin: str,
    cliente: Cliente | None = None,
    empresa: Empresa | None = None,
) -> bytes:
    """Genera el PDF tabular del reporte de facturas emitidas.

    A diferencia de ``generar_pdf_comprobante``, no recibe ``db: Session`` (los
    comprobantes ya vienen con ``cliente``/``empresa`` precargados) y no escribe
    a disco: no es un documento fiscal, se sirve en memoria.
    """
    styles = getSampleStyleSheet()
    style_normal = styles["Normal"]
    style_title = styles["Title"]
    style_celda = styles["Normal"].clone("celda_reporte")
    style_celda.fontSize = 7
    style_celda.leading = 8.5

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    elementos: list = []

    elementos.append(Paragraph("Reporte de facturas emitidas", style_title))
    elementos.append(
        Paragraph(f"Período: {_e(fecha_inicio)} al {_e(fecha_fin)}", style_normal)
    )
    elementos.append(
        Paragraph(
            f"Cliente: {_e(cliente.razon_social) if cliente else 'Todos los clientes'}",
            style_normal,
        )
    )
    elementos.append(
        Paragraph(
            f"Empresa: {_e(empresa.razon_social) if empresa else 'Todas las empresas'}",
            style_normal,
        )
    )
    elementos.append(Spacer(1, 6 * mm))

    if not comprobantes:
        elementos.append(
            Paragraph(
                "No se encontraron comprobantes para los filtros seleccionados.",
                style_normal,
            )
        )
        doc.build(elementos)
        buffer.seek(0)
        return buffer.getvalue()

    mostrar_empresa = empresa is None
    encabezado = ["Fecha", "Tipo", "Comprobante", "Cliente"]
    if mostrar_empresa:
        encabezado.append("Empresa")
    encabezado += ["Neto", "IVA", "Total", "CAE", "Vto. CAE"]

    filas = [encabezado]
    for c in comprobantes:
        fila = [
            c.fecha,
            Paragraph(
                _e(TIPOS_COMPROBANTE.get(c.tipo_cbte, str(c.tipo_cbte))), style_celda
            ),
            f"{c.punto_venta:04d}-{c.numero:08d}",
            Paragraph(_e(c.cliente.razon_social), style_celda),
        ]
        if mostrar_empresa:
            fila.append(Paragraph(_e(c.empresa.razon_social), style_celda))
        fila += [
            f"${c.importe_neto}",
            f"${c.importe_iva}",
            f"${c.importe_total}",
            c.cae or "",
            c.cae_vencimiento or "",
        ]
        filas.append(fila)

    totales = calcular_totales(comprobantes)
    fila_totales = ["", "", "", "Totales:"]
    if mostrar_empresa:
        fila_totales.append("")
    fila_totales += [
        f"${totales['neto']}",
        f"${totales['iva']}",
        f"${totales['total']}",
        "",
        "",
    ]
    filas.append(fila_totales)

    # Ancho disponible en A4 horizontal con márgenes de 15mm: ~267mm.
    col_cliente = 38 * mm if mostrar_empresa else 76 * mm
    col_widths = [20 * mm, 28 * mm, 26 * mm, col_cliente]
    if mostrar_empresa:
        col_widths.append(38 * mm)
    col_widths += [22 * mm, 20 * mm, 24 * mm, 30 * mm, 21 * mm]

    idx_neto = len(encabezado) - 5
    tabla = Table(filas, colWidths=col_widths, repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#343a40")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -2), 0.5, colors.grey),
                ("ALIGN", (idx_neto, 0), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (idx_neto - 1, -1), "LEFT"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.5, colors.grey),
            ]
        )
    )
    elementos.append(tabla)

    doc.build(elementos)
    buffer.seek(0)
    return buffer.getvalue()


def generar_pdf_estado_cuenta(estado: EstadoCuenta) -> bytes:
    """Genera el PDF tabular del estado de cuenta por cliente.

    Al igual que ``generar_pdf_reporte_facturas``, no recibe ``db: Session``
    (los datos ya vienen calculados en ``estado``) y no escribe a disco.
    """
    styles = getSampleStyleSheet()
    style_normal = styles["Normal"]
    style_title = styles["Title"]

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    elementos: list = [
        Paragraph("Estado de cuenta", style_title),
        Paragraph(
            f"Período: {_e(estado.fecha_inicio)} al {_e(estado.fecha_fin)}",
            style_normal,
        ),
        Paragraph(f"Cliente: {_e(estado.cliente.razon_social)}", style_normal),
        Spacer(1, 6 * mm),
    ]

    encabezado = ["Fecha", "Tipo", "Comprobante", "Importe", "Saldo"]
    filas = [encabezado, ["", "Saldo anterior", "", "", f"${estado.saldo_anterior}"]]

    if not estado.movimientos:
        elementos.append(
            Paragraph(
                "No se encontraron movimientos para el período seleccionado.",
                style_normal,
            )
        )
    for m in estado.movimientos:
        c = m.comprobante
        filas.append(
            [
                c.fecha,
                TIPOS_COMPROBANTE.get(c.tipo_cbte, str(c.tipo_cbte)),
                f"{c.punto_venta:04d}-{c.numero:08d}",
                f"${m.importe}",
                f"${m.saldo}",
            ]
        )
    filas.append(
        ["", "", "", f"Saldo al {estado.fecha_fin}:", f"${estado.saldo_final}"]
    )

    tabla = Table(
        filas, colWidths=[28 * mm, 45 * mm, 35 * mm, 35 * mm, 35 * mm], repeatRows=1
    )
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#343a40")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#e9ecef")),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -2), 0.5, colors.grey),
                ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (2, -1), "LEFT"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.5, colors.grey),
            ]
        )
    )
    elementos.append(tabla)

    doc.build(elementos)
    buffer.seek(0)
    return buffer.getvalue()


ESTADO_LABEL = {"activos": "Activos", "inactivos": "Inactivos", "todos": "Todos"}


def generar_pdf_listado_clientes(
    clientes: list[Cliente],
    *,
    texto: str,
    empresa: Empresa | None,
    estado: str,
) -> bytes:
    """Genera el PDF tabular del listado de clientes. No recibe ``db``: los
    clientes ya vienen con ``empresa`` precargada; no escribe a disco."""
    styles = getSampleStyleSheet()
    style_normal = styles["Normal"]
    style_title = styles["Title"]
    style_celda = styles["Normal"].clone("celda_listado_clientes")
    style_celda.fontSize = 7
    style_celda.leading = 8.5

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    elementos: list = [
        Paragraph("Listado de clientes", style_title),
        Paragraph(f"Filtro: {_e(ESTADO_LABEL.get(estado, estado))}", style_normal),
        Paragraph(
            f"Empresa: {_e(empresa.razon_social) if empresa else 'Todas las empresas'}",
            style_normal,
        ),
    ]
    if texto:
        elementos.append(Paragraph(f"Búsqueda: {_e(texto)}", style_normal))
    elementos.append(Spacer(1, 6 * mm))

    if not clientes:
        elementos.append(
            Paragraph(
                "No se encontraron clientes para los filtros seleccionados.",
                style_normal,
            )
        )
        doc.build(elementos)
        buffer.seek(0)
        return buffer.getvalue()

    encabezado = [
        "Razón social",
        "Tipo Doc.",
        "Documento",
        "Cond. IVA",
        "Empresa",
        "Email",
        "Estado",
    ]
    filas = [encabezado]
    for c in clientes:
        estado_texto = "Activo" if c.activo else f"Baja {c.fecha_baja:%d/%m/%Y}"
        filas.append(
            [
                Paragraph(_e(c.razon_social), style_celda),
                str(c.tipo_doc),
                c.nro_doc,
                Paragraph(_e(c.condicion_iva), style_celda),
                Paragraph(_e(c.empresa.razon_social), style_celda),
                Paragraph(_e(c.email), style_celda),
                estado_texto,
            ]
        )

    col_widths = [55 * mm, 18 * mm, 30 * mm, 40 * mm, 45 * mm, 55 * mm, 24 * mm]
    tabla = Table(filas, colWidths=col_widths, repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#343a40")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elementos.append(tabla)

    doc.build(elementos)
    buffer.seek(0)
    return buffer.getvalue()
