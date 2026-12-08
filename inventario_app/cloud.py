import time
from pathlib import Path
from urllib.parse import urlparse

from .config import ConfigurationError
from .network import requests


class Cloud:
    def __init__(self, config):
        self.config = config
        self._db = None

    def database(self):
        if self._db is None:
            path = self.config.get("firebase_credentials")
            if not path:
                raise ConfigurationError(
                    "Falta configurar api_url o firebase_credentials en config.json; "
                    "los registros permanecen guardados localmente"
                )
            if not Path(path).is_file():
                raise ConfigurationError(
                    "No existe el archivo indicado en firebase_credentials; comprueba su ruta"
                )
            # Lazy imports keep Firebase/gRPC off the initial window path.
            import firebase_admin
            from firebase_admin import credentials, firestore

            options = {}
            if self.config.get("firebase_project"):
                options["projectId"] = self.config["firebase_project"]
            try:
                app = firebase_admin.get_app("inventario-gp")
            except ValueError:
                try:
                    certificate = credentials.Certificate(path)
                except (ValueError, OSError):
                    raise ConfigurationError(
                        "No se pudo leer la clave de servicio: revisa el JSON y sus permisos de lectura"
                    ) from None
                app = firebase_admin.initialize_app(certificate, options=options, name="inventario-gp")
            self._db = firestore.client(app)
        return self._db

    def _api(self, method, endpoint, **kwargs):
        base = self.config["api_url"].rstrip("/")
        parsed = urlparse(base)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
        ):
            raise ConfigurationError("La API requiere HTTPS (HTTP permitido solo en localhost)")
        response = requests.request(
            method, base + endpoint,
            headers={"Authorization": "Bearer " + self.config.get("api_token", "")},
            timeout=(4, 10), allow_redirects=False, **kwargs,
        )
        response.raise_for_status()
        if not 200 <= response.status_code < 300:
            raise ValueError("Respuesta inesperada de API")
        return response.json()

    def health(self):
        started = time.perf_counter()
        if self.config.get("api_url"):
            result = self._api("GET", "/health")
            if result.get("status") != "ok":
                raise ValueError("La API no confirmó acceso a Firestore")
        else:
            # A missing document is still a successful authenticated read.
            self.database().document(self.config["health_document"]).get(timeout=6, retry=None)
        return round((time.perf_counter() - started) * 1000)

    def send(self, submission_id, data):
        if self.config.get("api_url"):
            result = self._api("PUT", "/inventory/" + submission_id, json=data)
            if result.get("id") != submission_id or result.get("status") != "ok":
                raise ValueError("La API no confirmó el registro")
        else:
            from google.cloud.firestore import SERVER_TIMESTAMP

            self.database().collection(self.config["collection"]).document(submission_id).set(
                dict(data, server_received_at=SERVER_TIMESTAMP), timeout=8, retry=None
            )


def sync_pending(store, cloud, report):
    count = 0
    for submission_id, payload in store.pending():
        cloud.send(submission_id, payload)
        store.mark_synced(submission_id)
        count += 1
        report(f"Registro confirmado: {submission_id}")
    return count
