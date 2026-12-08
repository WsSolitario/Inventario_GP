"""Human-readable reports. Source records are never modified."""

from collections import Counter
from datetime import datetime
import ipaddress
import re
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter

from .detection import office_product_name, storage_type
from .storage import cell
from .corrections import LABELS

MISSING = "No informado"
HEADERS = [
    "Fecha de registro", "Agencia / sucursal", "Persona responsable", "Área / departamento",
    "Nombre del equipo", "Tipo de equipo", "Modelo", "Procesador", "Memoria RAM",
    "Capacidad de almacenamiento", "Tipo de almacenamiento", "Office", "Antivirus",
    "Sistema operativo", "IP de red local", "IP pública", "Número de serie",
    "Estado del envío", "Observaciones", "Referencia del registro",
]


def value(record, *keys, default=MISSING):
    for key in keys:
        result = record.get(key)
        if result is not None and result != "":
            if isinstance(result, list):
                return "; ".join(str(item) for item in result) or default
            return str(result)
    return default


def number(raw):
    try:
        result = float(raw)
        return result if 0 <= result < float("inf") else None
    except (ValueError, TypeError):
        return None


def date_label(raw, zone):
    if not raw:
        return MISSING
    if not isinstance(raw, datetime):
        try:
            raw = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            return f"{raw} (formato original)"
    if raw.tzinfo is None:
        return raw.strftime("%Y-%m-%d %H:%M:%S") + " (hora original)"
    return raw.astimezone(zone).strftime("%Y-%m-%d %H:%M:%S %z")


def office_label(record):
    manual = value(record, "version_office_input", default="")
    if manual and manual.lower() not in ("automático", "automatico"):
        return manual
    name = value(record, "office_name", default="")
    if name:
        return name
    raw = value(record, "office_version", "Versión de Office")
    # Older versions stored the ClickToRun product ID followed by a build number.
    friendly = [office_product_name(token) for token in re.split(r"[,;\s]+", raw)]
    return "; ".join(dict.fromkeys(item for item in friendly if item)) or raw


def state_label(record):
    state = record.get("sync_status", "")
    return {
        "enviado": "Registrado en Firebase",
        "pendiente": "Pendiente de envío",
    }.get(state, "No informado por el archivo")


def record_warnings(record):
    warnings = record.get("warnings") or []
    if isinstance(warnings, str):
        warnings = [warnings]
    result = [str(item) for item in warnings]
    ip = record.get("public_ip", "")
    try:
        address = ipaddress.ip_address(ip)
        if not address.is_global or address.is_multicast:
            result.append(f"La IP guardada como pública ({ip}) no es una dirección pública válida.")
    except ValueError:
        pass
    names = dict(LABELS, version_office_input="Office", antivirus="Antivirus",
                 tipo_equipo="Tipo de equipo", tipo_almacenamiento="Almacenamiento")
    for key, source in (record.get("field_sources") or {}).items():
        if source == "manual" and key in names:
            result.append(f"{names[key]}: dato corregido manualmente.")
    return list(dict.fromkeys(result))


def equipment_row(record, index, zone):
    reference = value(record, "submission_id", "firestore_id", default=f"Fila {index}")
    disks = record.get("disks") or []
    sizes = [number(disk.get("size_bytes")) for disk in disks]
    if sizes and all(size is not None for size in sizes):
        total = sum(sizes)
        storage = f"{total / 10**9:.1f} GB / {total / 2**30:.1f} GiB ({len(disks)} disco(s))"
    else:
        storage = value(record, "storage", "Capacidad de Almacenamiento")
    sources = record.get("field_sources") or {}
    if sources.get("storage") == "manual":
        storage = value(record, "storage")
    ram = number(record.get("ram_installed_bytes"))
    ram_kind = "instalada"
    if ram is None or ram == 0:
        ram = number(record.get("ram_usable_bytes"))
        ram_kind = "utilizable"
    ram_text = f"{ram / 2**30:.1f} GiB ({ram_kind})" if ram else value(record, "ram", "RAM")
    if sources.get("ram") == "manual":
        ram_text = value(record, "ram")
    medium = value(record, "tipo_almacenamiento", default="")
    if not medium or medium.lower() in ("automático", "automatico"):
        medium = value(record, "tipo_almacenamiento_detectado", "Tipo de Almacenamiento",
                       default=storage_type(disks))
    ip = value(record, "public_ip")
    try:
        address = ipaddress.ip_address(ip)
        if not address.is_global or address.is_multicast:
            ip = "No confirmada (ver Observaciones)"
    except ValueError:
        pass
    warnings = record_warnings(record)
    os_name = value(record, "windows", "Windows", default="")
    if not os_name:
        os_name = " ".join(str(record[k]) for k in ("so_sistema", "so_release", "so_version")
                           if record.get(k)) or MISSING
    row = [
        date_label(record.get("registro") or record.get("Fecha y Hora"), zone),
        value(record, "agencia", "Agencia"),
        value(record, "nombre_usuario", "Nombre de la Persona"),
        value(record, "area", "Departamento"),
        value(record, "computer_name", "Nombre del Equipo"),
        value(record, "tipo_equipo", "tipo_equipo_detectado", "LAP/PC"),
        value(record, "computer_model", "Modelo"),
        value(record, "processor_name", "Procesador"),
        ram_text, storage, medium, office_label(record),
        value(record, "antivirus", "antivirus_detected", default="No detectado / no informado"),
        os_name, value(record, "internal_ip", "IP"), ip,
        value(record, "service_tag", "Service Tag"),
        state_label(record), "\n".join(warnings) or "Sin avisos registrados", reference,
    ]
    return row, reference, warnings


def style_sheet(sheet, headers, rows, table_name):
    sheet.append(headers)
    for row in rows:
        sheet.append([cell(item) for item in row])
    sheet.freeze_panes = "E2" if sheet.title == "Equipos" else "B2"
    sheet.sheet_view.showGridLines = False
    for item in sheet[1]:
        item.font = Font(color="FFFFFF", bold=True)
        item.fill = PatternFill("solid", fgColor="194F70")
        item.alignment = Alignment(wrap_text=True, vertical="center")
    sheet.row_dimensions[1].height = 32
    if rows:
        table = Table(displayName=table_name, ref=sheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False,
            showRowStripes=True, showColumnStripes=False,
        )
        sheet.add_table(table)
    else:
        sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        width = max(len(str(item.value or "").split("\n")[0]) for item in column)
        sheet.column_dimensions[column[0].column_letter].width = min(48, max(18, width + 2))
        for item in column[1:]:
            item.alignment = Alignment(vertical="top", wrap_text=True)
            # Field input beginning with "=" is kept as text by cell().
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_title_rows = "1:1"


def create_report(records, output, source_label, timezone_name="America/Mexico_City"):
    zone = ZoneInfo(timezone_name)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Resumen"
    equipment, disks, notices = [], [], []
    agencies, states = Counter(), Counter()
    for index, record in enumerate(records, 1):
        row, reference, warnings = equipment_row(record, index, zone)
        equipment.append(row)
        agencies[row[1]] += 1
        states[row[17]] += 1
        for warning in warnings:
            notices.append([reference, row[4], row[1], warning])
        for disk_index, disk in enumerate(record.get("disks") or [], 1):
            size = number(disk.get("size_bytes"))
            disks.append([
                reference, row[4], row[1], disk_index, value(disk, "model", "name"),
                storage_type([disk]), value(disk, "bus"),
                round(size / 10**9, 2) if size is not None else MISSING,
                round(size / 2**30, 2) if size is not None else MISSING,
                value(disk, "serial"),
            ])
    style_sheet(summary, ["Concepto", "Valor"], [
        ["Reporte", "Inventario de equipos"],
        ["Generado", datetime.now(zone).strftime("%Y-%m-%d %H:%M:%S %z")],
        ["Origen de datos", source_label],
        ["Zona horaria del reporte", timezone_name],
        ["Registros incluidos", len(records)],
        ["Registros confirmados en Firebase", states["Registrado en Firebase"]],
        ["Registros pendientes de envío", states["Pendiente de envío"]],
        ["Registros sin estado de envío informado", states["No informado por el archivo"]],
        ["Avisos y correcciones", len(notices)],
        ["Cómo empezar", "Abre la hoja Equipos. Filtra por agencia, persona o estado del envío."],
        ["Importante", "Cada fila es una captura. Un equipo puede aparecer varias veces; no se elimina historial."],
        ["Sin datos", "No se encontraron registros." if not records else "Ver hojas Equipos y Discos."],
    ] + [[f"Registros de {agency}", count] for agency, count in sorted(agencies.items())], "ResumenInventario")
    summary.column_dimensions["A"].width = 44
    summary.column_dimensions["B"].width = 90
    style_sheet(workbook.create_sheet("Equipos"), HEADERS, equipment, "EquiposInventario")
    for row_index, row in enumerate(equipment, 2):
        if row[17] == "Pendiente de envío":
            workbook["Equipos"].cell(row_index, 18).fill = PatternFill("solid", fgColor="FFE699")
    style_sheet(workbook.create_sheet("Discos"), [
        "Referencia del registro", "Nombre del equipo", "Agencia / sucursal", "Disco número",
        "Modelo del disco", "Tipo de disco", "Conexión", "Capacidad (GB)", "Capacidad (GiB)", "Serie del disco",
    ], disks, "DiscosInventario")
    for row in workbook["Discos"].iter_rows(min_row=2, min_col=8, max_col=9):
        for item in row:
            item.number_format = "0.00"
    style_sheet(workbook.create_sheet("Avisos"), [
        "Referencia del registro", "Nombre del equipo", "Agencia / sucursal", "Qué revisar",
    ], notices, "AvisosInventario")
    guide = [
        ["Equipos", "Una fila por captura. Puedes ordenar y filtrar con las flechas de los encabezados."],
        ["Discos", "Un equipo puede tener varios discos. La referencia permite relacionarlos con su captura."],
        ["Avisos", "Problemas de detección y correcciones manuales; no todos representan una falla del equipo."],
        ["No informado", "El archivo no incluye ese dato. No equivale a que el componente no exista."],
        ["No detectado / no determinado", "La consulta automática no pudo identificar el dato."],
        ["RAM", "Memoria de trabajo del equipo; no es la capacidad para guardar archivos."],
        ["GB / GiB", "Dos unidades de capacidad. Por ejemplo, 256 GiB equivalen aproximadamente a 274.9 GB."],
        ["HDD", "Disco mecánico."],
        ["SSD", "Unidad de estado sólido."],
        ["SSD NVMe", "Unidad de estado sólido que utiliza la interfaz NVMe."],
        ["Virtual", "Equipo creado por un sistema de virtualización; muestra componentes virtuales."],
        ["Office", "Edición registrada o corregida por el usuario. No confirma que la licencia esté activada."],
        ["Antivirus", "Producto registrado o detectado. No garantiza protección activa o actualizada."],
        ["IP local", "Dirección del equipo dentro de su red; puede cambiar."],
        ["IP pública", "Dirección de salida reportada. Las IP privadas guardadas por versiones anteriores se señalan."],
        ["Estado del envío", "Firestore confirma presencia remota. En local/CSV se usa el estado guardado en ese origen."],
        ["Fechas", f"Las fechas con zona se convierten a {timezone_name}. Fechas antiguas sin zona se conservan."],
        ["Hora original", "No se conoce la zona horaria de esa fecha; no se ha convertido."],
        ["Historial", "Se incluyen todas las capturas, aunque correspondan al mismo equipo."],
        ["Registros antiguos", "Pueden carecer de discos individuales, modelo o detalles de detección."],
        ["Referencia del registro", "Código para localizar la captura original; no es el número de serie del equipo."],
    ]
    style_sheet(workbook.create_sheet("Cómo leer el reporte"), ["Tema", "Explicación"], guide, "GuiaInventario")
    workbook["Cómo leer el reporte"].column_dimensions["B"].width = 100
    for sheet in workbook:
        sheet.print_area = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    workbook.save(output)
    return len(records)
