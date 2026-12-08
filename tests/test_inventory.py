import json
import socket
from types import SimpleNamespace

import pytest
import requests

from inventario_app import collectors
from inventario_app.cloud import Cloud, sync_pending
from inventario_app.config import load_config
from inventario_app.storage import Store


def test_retry_after_ambiguous_network_failure_uses_same_remote_id(tmp_path):
    store = Store(tmp_path / "inventory.db")
    key = store.enqueue({"agencia": "Prueba", "device_id": "equipo"})
    remote = {}

    class FlakyCloud:
        failed = False

        def send(self, submission_id, data):
            remote[submission_id] = data
            if not self.failed:
                self.failed = True
                raise TimeoutError("Response lost after remote write")

    cloud = FlakyCloud()
    with pytest.raises(TimeoutError):
        sync_pending(store, cloud, lambda _: None)
    # Simulate closing and restarting the app.
    store = Store(tmp_path / "inventory.db")
    assert store.pending()[0][0] == key
    assert sync_pending(store, cloud, lambda _: None) == 1
    assert len(remote) == 1
    assert store.pending() == []


def test_large_and_multiple_disks_are_not_rounded_to_one_tb(monkeypatch):
    monkeypatch.setattr(collectors.platform, "system", lambda: "Windows")
    monkeypatch.setattr(collectors, "run_json", lambda *a, **k: {
        "disks": [{"model": "A", "size_bytes": 2_000_000_000_000},
                  {"model": "B", "size_bytes": 128_000_000_000}],
        "ram_installed_bytes": 16 * 2**30, "warnings": [],
    })
    monkeypatch.setattr(collectors, "network_info", lambda: ("192.0.2.1", []))
    info = collectors.collect(include_public_ip=False)
    assert "2000.0 GB" in info["storage"]
    assert "128.0 GB" in info["storage"]
    assert info["ram"] == "16.0 GiB"


def test_hardware_timeout_still_returns_partial_inventory(monkeypatch):
    monkeypatch.setattr(collectors.platform, "system", lambda: "Windows")
    monkeypatch.setattr(collectors, "run_json", lambda *a, **k: (_ for _ in ()).throw(TimeoutError()))
    monkeypatch.setattr(collectors, "network_info", lambda: ("", []))
    info = collectors.collect(include_public_ip=False)
    assert info["warnings"]
    assert info["device_id"]
    assert info["ram_usable_bytes"] > 0


def test_public_ip_rejects_html_and_limits_wait(monkeypatch):
    def fake_get(url, **kwargs):
        assert kwargs["timeout"] == (3, 5)
        return SimpleNamespace(text="<html>proxy login</html>", raise_for_status=lambda: None)
    monkeypatch.setattr(requests, "get", fake_get)
    with pytest.raises(ValueError):
        collectors.public_ip()


def test_network_excludes_loopback_and_down_interfaces(monkeypatch):
    monkeypatch.setattr(collectors.psutil, "net_if_stats", lambda: {
        "loop": SimpleNamespace(isup=True), "eth": SimpleNamespace(isup=True),
        "down": SimpleNamespace(isup=False),
    })
    monkeypatch.setattr(collectors.psutil, "net_if_addrs", lambda: {
        name: [SimpleNamespace(family=socket.AF_INET, address=address)]
        for name, address in [("loop", "127.0.0.1"), ("eth", "192.0.2.2"), ("down", "192.0.2.3")]
    })
    _, interfaces = collectors.network_info()
    assert interfaces == [{"interface": "eth", "address": "192.0.2.2"}]


def test_health_really_reads_document_even_if_missing():
    calls = []
    cloud = Cloud({"health_document": "_diagnostics/connectivity"})
    cloud._db = SimpleNamespace(document=lambda path: SimpleNamespace(
        get=lambda **kwargs: calls.append((path, kwargs))
    ))
    assert cloud.health() >= 0
    assert calls == [("_diagnostics/connectivity", {"timeout": 6, "retry": None})]


def test_health_does_not_hide_permission_denied():
    cloud = Cloud({"health_document": "_diagnostics/connectivity"})
    def fail(**kwargs):
        raise PermissionError()
    cloud._db = SimpleNamespace(document=lambda _: SimpleNamespace(get=fail))
    with pytest.raises(PermissionError):
        cloud.health()


def test_api_refuses_plaintext_remote_token():
    cloud = Cloud({"api_url": "http://example.com", "api_token": "secret"})
    with pytest.raises(ValueError, match="HTTPS"):
        cloud.health()


def test_config_resolves_credentials_relative_to_config(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"firebase_credentials": "service.json"}))
    monkeypatch.setenv("INVENTARIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("INVENTARIO_CONFIG", str(path))
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    assert load_config()["firebase_credentials"] == str(tmp_path / "service.json")


def test_export_handles_nested_data_and_formula_text(tmp_path):
    store = Store(tmp_path / "db")
    store.enqueue({"nombre_usuario": "=1+1", "disks": [{"size_bytes": 123}]})
    path = tmp_path / "data.csv"
    store.export_csv(path)
    content = path.read_text(encoding="utf-8-sig")
    assert "'=1+1" in content
    assert "size_bytes" in content
    assert "pendiente" in content


def test_device_identity_survives_hostname_change():
    original = {"computer_name": "A", "hardware_uuid": "test-uuid", "service_tag": "No disponible"}
    assert collectors.device_id(original) == collectors.device_id(dict(original, computer_name="B"))
