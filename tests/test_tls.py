import sys
from types import SimpleNamespace

import pytest
import requests

from inventario_app import collectors, network
from inventario_app.cloud import Cloud
from inventario_app.config import ConfigurationError


def test_windows_initializes_native_trust_without_disabling_verification(monkeypatch):
    calls = []
    monkeypatch.setattr(network.sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "truststore", SimpleNamespace(
        inject_into_ssl=lambda: calls.append("native trust")
    ))
    network.configure_tls()
    assert calls == ["native trust"]


def test_linux_keeps_its_existing_tls_setup(monkeypatch):
    monkeypatch.setattr(network.sys, "platform", "linux")
    def unexpected():
        pytest.fail("Linux TLS configuration was changed")
    monkeypatch.setitem(sys.modules, "truststore", SimpleNamespace(inject_into_ssl=unexpected))
    network.configure_tls()


def test_certificate_failure_preserves_hardware_and_explains_cause(monkeypatch, caplog):
    monkeypatch.setattr(collectors.platform, "system", lambda: "Windows")
    monkeypatch.setattr(collectors, "run_json", lambda *a, **k: {
        "processor_name": "CPU de prueba", "disks": [], "warnings": []
    })
    monkeypatch.setattr(collectors, "network_info", lambda: ("192.0.2.1", []))
    def fail():
        raise requests.exceptions.SSLError("self-signed certificate in certificate chain")
    monkeypatch.setattr(collectors, "public_ip", fail)
    info = collectors.collect()
    assert info["processor_name"] == "CPU de prueba"
    assert info["public_ip"] == "No disponible"
    assert any("certificado HTTPS no confiable" in item for item in info["warnings"])
    assert "Traceback" not in caplog.text


def test_missing_config_and_missing_file_have_distinct_messages(tmp_path):
    with pytest.raises(ConfigurationError, match="Falta configurar"):
        Cloud({}).database()
    with pytest.raises(ConfigurationError, match="No existe el archivo"):
        Cloud({"firebase_credentials": str(tmp_path / "absent.json")}).database()
