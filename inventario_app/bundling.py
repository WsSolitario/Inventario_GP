"""Explicitly opt-in build resources for an executable with embedded credentials."""

import json
from pathlib import Path
import shutil


def prepare_embedded_files(credentials_path, collection, workdir):
    source = Path(credentials_path).resolve()
    credential = json.loads(source.read_text(encoding="utf-8-sig"))
    if credential.get("type") != "service_account" or any(
        not isinstance(credential.get(key), str) or not credential[key].strip()
        for key in ("project_id", "private_key", "client_email")
    ):
        raise ValueError("El archivo no contiene los campos de una cuenta de servicio Firebase")
    if not collection.strip() or "/" in collection:
        raise ValueError("Indica el nombre de una colección raíz, sin barras")
    folder = Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    key_path = folder / "firebase-service-account.json"
    settings_path = folder / "embedded-settings.json"
    shutil.copyfile(source, key_path)
    settings_path.write_text(json.dumps({
        "firebase_project": credential["project_id"],
        "firebase_credentials": key_path.name,
        "collection": collection,
    }, indent=2), encoding="utf-8")
    return [(str(key_path), "."), (str(settings_path), ".")]
