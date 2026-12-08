import json
import os
from pathlib import Path
import sys


class ConfigurationError(ValueError):
    """Safe, actionable configuration message (never includes credential contents)."""


def data_dir():
    override = os.environ.get("INVENTARIO_DATA_DIR")
    if override:
        path = Path(override).expanduser()
    elif sys.platform == "win32":
        path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "InventarioGP"
    else:
        path = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "InventarioGP"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_config():
    config = {
        "collection": "inventario_equipos",
        "health_document": "_diagnostics/connectivity",
        "health_interval_seconds": 60,
        "firebase_credentials": "",
        "firebase_project": "",
        "api_url": "",
        "api_token": "",
    }
    origin = "Valores predeterminados (sin conexión configurada)"
    if getattr(sys, "frozen", False) and os.environ.get("INVENTARIO_DISABLE_EMBEDDED_CONFIG") != "1":
        bundle = Path(sys._MEIPASS)
        embedded = bundle / "embedded-settings.json"
        if embedded.is_file():
            settings = json.loads(embedded.read_text(encoding="utf-8-sig"))
            settings["firebase_credentials"] = str(bundle / settings["firebase_credentials"])
            config.update(settings)
            origin = "Integrada en el ejecutable"
    path = Path(os.environ.get("INVENTARIO_CONFIG", data_dir() / "config.json")).expanduser()
    if path.exists():
        config.update(json.loads(path.read_text(encoding="utf-8-sig")))
        origin += f"; ajustes externos: {path}"
    config["firebase_credentials"] = os.environ.get(
        "GOOGLE_APPLICATION_CREDENTIALS", config["firebase_credentials"]
    )
    config["api_url"] = os.environ.get("INVENTARIO_API_URL", config["api_url"])
    config["api_token"] = os.environ.get("INVENTARIO_API_TOKEN", config["api_token"])
    if config["firebase_credentials"]:
        credentials = Path(config["firebase_credentials"]).expanduser()
        if not credentials.is_absolute():
            credentials = path.parent / credentials
        config["firebase_credentials"] = str(credentials)
    config["health_interval_seconds"] = max(30, int(config["health_interval_seconds"]))
    config["configuration_source"] = origin
    return config
