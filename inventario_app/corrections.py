"""Missing-field review shared by the form, dialog and saved inventory."""

import ipaddress
import re

LABELS = {
    "service_tag": "Número de serie / Service Tag",
    "computer_model": "Modelo del equipo",
    "processor_name": "Procesador",
    "ram": "Memoria RAM (ejemplo: 16 GB)",
    "storage": "Capacidad de almacenamiento (ejemplo: 512 GB)",
    "tipo_almacenamiento": "Tipo de almacenamiento (HDD / SSD / SSD NVMe)",
    "tipo_equipo": "Tipo de equipo (Laptop / PC / Virtual)",
    "version_office_input": "Edición de Office",
    "antivirus": "Antivirus",
    "internal_ip": "IP de red local",
    "public_ip": "IP pública",
}


def missing(value):
    if value is None:
        return True
    text = str(value).strip().lower()
    return not text or any(token in text for token in (
        "no detectado", "no disponible", "no determinado", "no informado",
        "sin respuesta", "error al", "error de", "unspecified", "unknown",
        "to be filled", "default string", "system serial number", "desconocido",
    )) or text in {"none", "null", "n/a", "0", "automático", "automatico"}


def validation_error(key, value):
    if missing(value):
        return "Ingresa un valor o escribe «No aplica» si corresponde."
    text = str(value).strip()
    if text.lower() == "no aplica":
        return ""
    if text.lower() == "no instalado":
        return "" if key in ("version_office_input", "antivirus") else "Utiliza «No aplica» si corresponde."
    if key == "service_tag" and re.fullmatch(r"[0\-]+|[fF\-]{8,}", text):
        return "El número de serie parece un valor vacío del fabricante."
    if key in ("internal_ip", "public_ip"):
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            return "Ingresa una dirección IPv4 o IPv6 válida."
        if address.is_multicast or address.is_unspecified or address.is_loopback:
            return "La dirección no identifica una interfaz utilizable."
        if key == "public_ip" and not address.is_global:
            return "Esta dirección no es pública; revisa la salida a Internet o indica «No aplica»."
    return ""


def missing_fields(payload):
    result = {}
    for key, label in LABELS.items():
        if key == "public_ip" and payload.get(key) == "No consultada":
            continue
        if validation_error(key, payload.get(key)):
            result[key] = label
    return result


def apply_corrections(payload, corrections):
    result = dict(payload)
    originals = dict(payload.get("automatic_originals") or {})
    sources = dict(payload.get("field_sources") or {})
    for key, text in corrections.items():
        if key not in LABELS:
            raise ValueError("Campo de corrección desconocido")
        error = validation_error(key, text)
        if error:
            raise ValueError(f"{LABELS[key]}: {error}")
        originals.setdefault(key, payload.get(key))
        result[key] = text.strip()
        sources[key] = "manual"
    result["automatic_originals"] = originals
    result["field_sources"] = sources
    return result
