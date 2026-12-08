"""Normalize evidence for display without inventing unavailable hardware details."""

import re


def office_product_name(product_id):
    subscriptions = {
        "o365businessretail": "Microsoft 365 para negocios",
        "o365proplusretail": "Microsoft 365 Apps para empresas",
        "o365homepremretail": "Microsoft 365 (Familia / Personal)",
        "o365eduretail": "Microsoft 365 Educación",
    }
    value = product_id.lower().strip()
    if value in subscriptions:
        return subscriptions[value]
    match = re.fullmatch(
        r"(homebusiness|homestudent|proplus|professional|standard)(2016|2019|2021|2024)(retail|volume)",
        value,
    )
    if match:
        edition, year, channel = match.groups()
        names = {
            "homebusiness": "Hogar y Empresas", "homestudent": "Hogar y Estudiantes",
            "proplus": "Pro Plus", "professional": "Profesional", "standard": "Standard",
        }
        ltsc = " LTSC" if channel == "volume" and year in ("2021", "2024") else ""
        return f"Microsoft Office{ltsc} {names[edition]} {year}"
    return ""


def office_summary(info):
    evidence = info.get("office_evidence", [])
    names, versions, sources = [], [], []
    # Product IDs distinguish 365 / perpetual editions despite a shared 16.0 version.
    for item in evidence:
        for product_id in re.split(r"[,;\s]+", item.get("product_ids", "")):
            name = office_product_name(product_id)
            if name:
                names.append(name)
                sources.append(item["source"])
    if not names:
        names = [item["display_name"] for item in evidence
                 if item.get("display_name") and item.get("source") == "Uninstall"]
        if names:
            sources.append("Uninstall")
    if not names:
        names = [item["product_ids"] for item in evidence if item.get("product_ids")]
        if names:
            sources.append("ClickToRun (identificador sin traducción)")
    if not names and any(item.get("source") == "Directory" for item in evidence):
        names = ["Microsoft Office (edición no determinada)"]
        sources.append("Directory")
    for item in evidence:
        if item.get("version"):
            versions.append(item["version"])
    def unique(values):
        return "; ".join(dict.fromkeys(values))
    return {
        "office_name": unique(names) or info.get("office_version") or "No detectado",
        "office_build": unique(versions),
        "office_detection_source": unique(sources) or "Sin evidencia suficiente",
    }


def equipment_type(info):
    model = f"{info.get('manufacturer', '')} {info.get('computer_model', '')}".lower()
    if any(token in model for token in (
        "qemu", "kvm", "virtual machine", "vmware", "virtualbox", "bochs",
        "standard pc (", "hvm domu", "parallels",
    )):
        return "Virtual"
    # ProductType 2=domain controller, 3=server. Report after virtualization.
    if info.get("os_product_type") in (2, 3):
        return "Servidor"
    chassis = set(info.get("chassis_types") or [])
    if chassis & {8, 9, 10, 11, 14, 30, 31, 32} or info.get("pc_system_type") == 2:
        return "Laptop"
    if chassis & {23, 28} or info.get("pc_system_type") in (4, 5, 7):
        return "Servidor"
    if chassis & {3, 4, 5, 6, 7, 13, 15, 16, 24} or info.get("pc_system_type") in (1, 3):
        return "PC"
    return "No detectado"


def storage_type(disks):
    types = []
    for disk in disks:
        medium = str(disk.get("media_type", "")).upper()
        bus = str(disk.get("bus", "")).upper()
        if bus in ("NVME", "17") and medium not in ("HDD", "3"):
            types.append("SSD NVMe")
        elif medium in ("SSD", "4"):
            types.append("SSD")
        elif medium in ("HDD", "3"):
            types.append("HDD")
        else:
            types.append("No determinado")
    return " + ".join(dict.fromkeys(types)) or "No detectado"


def enrich(info):
    info.update(office_summary(info))
    info["tipo_equipo_detectado"] = equipment_type(info)
    info["tipo_almacenamiento_detectado"] = storage_type(info.get("disks", []))
    return info


def automatic_fields(info):
    antivirus = "; ".join(dict.fromkeys(info.get("antivirus_detected") or []))
    return {
        "version_office_input": info.get("office_name") or "No detectado",
        "tipo_almacenamiento": info.get("tipo_almacenamiento_detectado") or "No detectado",
        "tipo_equipo": info.get("tipo_equipo_detectado") or "No detectado",
        "antivirus": antivirus or "No detectado",
    }
