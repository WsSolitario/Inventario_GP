import json

import pytest

from inventario_app.bundling import prepare_embedded_files
from inventario_app import config


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    key = tmp_path / "input.json"
    key.write_text(json.dumps({
        "type": "service_account", "project_id": "demo-project",
        "private_key": "synthetic-test-placeholder", "client_email": "test@example.invalid",
    }))
    folder = tmp_path / "bundle"
    files = prepare_embedded_files(key, "Inventario_Equipos_Nuevos", folder)
    assert len(files) == 2
    monkeypatch.setattr(config.sys, "frozen", True, raising=False)
    monkeypatch.setattr(config.sys, "_MEIPASS", str(folder), raising=False)
    monkeypatch.setenv("INVENTARIO_DATA_DIR", str(tmp_path / "user"))
    monkeypatch.setenv("INVENTARIO_CONFIG", str(tmp_path / "user" / "config.json"))
    for name in ("GOOGLE_APPLICATION_CREDENTIALS", "INVENTARIO_API_URL",
                 "INVENTARIO_API_TOKEN", "INVENTARIO_DISABLE_EMBEDDED_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    return folder


def test_clean_machine_uses_embedded_project_collection_and_key(bundle):
    settings = config.load_config()
    assert settings["firebase_project"] == "demo-project"
    assert settings["collection"] == "Inventario_Equipos_Nuevos"
    assert settings["firebase_credentials"] == str(bundle / "firebase-service-account.json")


def test_smoke_test_disables_embedded_credentials(bundle, monkeypatch):
    monkeypatch.setenv("INVENTARIO_DISABLE_EMBEDDED_CONFIG", "1")
    settings = config.load_config()
    assert settings["firebase_credentials"] == ""
    assert settings["firebase_project"] == ""


def test_external_config_overrides_embedded_values(bundle):
    directory = config.data_dir()
    (directory / "config.json").write_text(json.dumps({
        "collection": "otra_coleccion", "firebase_credentials": "external.json",
    }))
    settings = config.load_config()
    assert settings["collection"] == "otra_coleccion"
    assert settings["firebase_credentials"] == str(directory / "external.json")


def test_running_from_source_does_not_load_embedded_files(bundle, monkeypatch):
    monkeypatch.setattr(config.sys, "frozen", False)
    assert config.load_config()["firebase_credentials"] == ""


def test_build_rejects_non_service_account_and_invalid_collection(tmp_path):
    key = tmp_path / "bad.json"
    key.write_text("{}")
    with pytest.raises(ValueError, match="cuenta de servicio"):
        prepare_embedded_files(key, "coleccion", tmp_path / "out")
    key.write_text(json.dumps({
        "type": "service_account", "project_id": "demo",
        "private_key": "synthetic", "client_email": "test@example.invalid",
    }))
    with pytest.raises(ValueError, match="colección raíz"):
        prepare_embedded_files(key, "coleccion/documento", tmp_path / "out")
