import time
from urllib.parse import urlparse

import requests


class Cloud:
    def __init__(self, config):
        self.config = config
        self._db = None

    def database(self):
        if self._db is None:
            # Lazy imports keep Firebase/gRPC off the initial window path.
            import firebase_admin
            from firebase_admin import credentials, firestore

            path = self.config.get("firebase_credentials")
            if not path:
                raise ValueError("Configure API o firebase_credentials en config.json")
            options = {}
            if self.config.get("firebase_project"):
                options["projectId"] = self.config["firebase_project"]
            try:
                app = firebase_admin.get_app("inventario-gp")
            except ValueError:
                app = firebase_admin.initialize_app(
                    credentials.Certificate(path), options=options, name="inventario-gp"
                )
            self._db = firestore.client(app)
        return self._db

    def _api(self, method, endpoint, **kwargs):
        base = self.config["api_url"].rstrip("/")
        parsed = urlparse(base)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
        ):
            raise ValueError("La API requiere HTTPS (HTTP permitido solo en localhost)")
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
