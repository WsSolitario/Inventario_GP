"""Hardware collectors. No network or device access at import time."""

import hashlib
import ipaddress
import json
import logging
import platform
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import psutil
from .network import requests
from .detection import enrich

LOG = logging.getLogger(__name__)
WINDOWS_QUERY = Path(__file__).with_name("windows_inventory.ps1")


def run_json(command, timeout=30):
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if platform.system() == "Windows" else {}
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=timeout, check=True, **flags,
    )
    return json.loads(result.stdout.lstrip("\ufeff").strip())


def capacity(size):
    return f"{size / 10**9:.1f} GB ({size / 2**30:.1f} GiB)"


def public_ip():
    response = requests.get("https://api.ipify.org", timeout=(3, 5))
    response.raise_for_status()
    return str(ipaddress.ip_address(response.text.strip()))


def network_info():
    stats = psutil.net_if_stats()
    interfaces = []
    for name, addresses in psutil.net_if_addrs().items():
        if name not in stats or not stats[name].isup:
            continue
        for address in addresses:
            if address.family not in (socket.AF_INET, socket.AF_INET6):
                continue
            parsed = ipaddress.ip_address(address.address.split("%")[0])
            if parsed.is_loopback:
                continue
            interfaces.append({"interface": name, "address": address.address})
    # UDP connect selects the OS route without sending a datagram.
    primary = ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("1.1.1.1", 53))
            primary = sock.getsockname()[0]
    except OSError:
        pass
    return primary, interfaces


def _text(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def linux_hardware():
    cpu = ""
    for line in _text("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            cpu = line.split(":", 1)[1].strip()
            break
    disks = []
    warnings = []
    try:
        result = run_json(["lsblk", "--json", "--bytes", "--nodeps", "--output",
                           "NAME,SIZE,MODEL,SERIAL,ROTA,TRAN,TYPE"])
        for disk in result.get("blockdevices", []):
            if disk.get("type") != "disk":
                continue
            disks.append({
                "name": disk["name"], "size_bytes": int(disk.get("size") or 0),
                "model": (disk.get("model") or "").strip(),
                "serial": (disk.get("serial") or "").strip(),
                "media_type": ("Desconocido" if disk.get("rota") is None
                               else "HDD" if disk["rota"] else "SSD"),
                "bus": disk.get("tran") or "Desconocido",
            })
    except Exception:
        LOG.exception("No se pudieron consultar discos Linux")
        warnings.append("Discos: consulta no disponible")
    return {
        "processor_name": cpu or platform.processor(),
        "computer_model": _text("/sys/class/dmi/id/product_name") or "No disponible",
        "manufacturer": _text("/sys/class/dmi/id/sys_vendor"),
        "chassis_types": ([int(value)] if (value := _text("/sys/class/dmi/id/chassis_type")).isdigit()
                          else []),
        "service_tag": _text("/sys/class/dmi/id/product_serial") or "No disponible",
        "hardware_uuid": _text("/sys/class/dmi/id/product_uuid") or _text("/etc/machine-id"),
        "ram_installed_bytes": None,
        "disks": disks, "office_version": "No disponible en Linux",
        "antivirus_detected": [], "hardware_source": "Linux /proc, /sys, lsblk",
        "warnings": warnings,
    }


def valid_identity(value):
    return bool(value and value.strip().lower() not in {
        "no disponible", "unknown", "default string", "to be filled by o.e.m.",
        "system serial number", "none", "0", "00000000-0000-0000-0000-000000000000",
        "ffffffff-ffff-ffff-ffff-ffffffffffff",
    })


def device_id(info):
    # UUID first: serial numbers on generic hardware are frequently placeholders.
    for key in ("hardware_uuid", "service_tag"):
        if valid_identity(info.get(key)):
            return hashlib.sha256(info[key].strip().lower().encode()).hexdigest()[:32]
    return hashlib.sha256(f"hostname:{info['computer_name']}".lower().encode()).hexdigest()[:32]


def collect(include_public_ip=True):
    info = {
        "computer_name": socket.gethostname(),
        "windows": platform.platform(),
        "processor": platform.machine(),
        "registro": datetime.now(timezone.utc).isoformat(),
        "warnings": [],
    }
    try:
        if platform.system() == "Windows":
            hardware = run_json([
                "powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-File", str(WINDOWS_QUERY),
            ], timeout=40)
        else:
            hardware = linux_hardware()
        info.update(hardware)
    except Exception:
        LOG.exception("Error consultando hardware")
        info["warnings"].append("Hardware: consulta fallida o tiempo agotado")
    available = psutil.virtual_memory().total
    info["ram_usable_bytes"] = available
    installed = info.get("ram_installed_bytes")
    info["ram"] = f"{(installed or available) / 2**30:.1f} GiB"
    info["ram_source"] = "Módulos físicos" if installed else "Memoria utilizable por el SO"
    disks = info.get("disks", [])
    info["storage"] = "; ".join(
        f"{disk.get('model') or disk.get('name', 'Disco')}: {capacity(disk['size_bytes'])}"
        for disk in disks
    ) or "No disponible"
    try:
        info["internal_ip"], info["network_interfaces"] = network_info()
    except Exception:
        LOG.exception("Error consultando interfaces")
        info["internal_ip"] = ""
        info["network_interfaces"] = []
        info["warnings"].append("Interfaces: consulta fallida")
    info["public_ip"] = "No consultada"
    if include_public_ip:
        try:
            info["public_ip"] = public_ip()
        except requests.exceptions.SSLError:
            message = (
                "IP pública: certificado HTTPS no confiable; comprueba la CA del proxy/antivirus "
                "en el almacén de Windows (consulta docs/WINDOWS.md)"
            )
            LOG.warning("%s", message)
            info["public_ip"] = "No disponible"
            info["warnings"].append(message)
        except Exception:
            LOG.exception("IP pública no disponible")
            info["public_ip"] = "No disponible"
            info["warnings"].append("IP pública: sin respuesta válida")
    info["device_id"] = device_id(info)
    info["identity_source"] = (
        "hardware" if any(valid_identity(info.get(k)) for k in ("hardware_uuid", "service_tag"))
        else "hostname (cambia al renombrar el equipo)"
    )
    return enrich(info)
