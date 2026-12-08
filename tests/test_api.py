import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

import server


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("INVENTARIO_SERVER_TOKEN", "test-token")
    return TestClient(server.app)


def test_api_requires_token(client):
    assert client.get("/health").status_code == 401


def test_api_health_propagates_firestore_failure(client, monkeypatch):
    class Offline:
        def health(self):
            raise TimeoutError()
    monkeypatch.setattr(server, "get_cloud", lambda: Offline())
    response = client.get("/health", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 503


def test_api_validates_and_writes_same_id(client, monkeypatch):
    writes = {}
    class FakeCloud:
        def send(self, key, payload):
            writes[key] = payload
    monkeypatch.setattr(server, "get_cloud", lambda: FakeCloud())
    key = "a" * 32
    headers = {"Authorization": "Bearer test-token"}
    data = dict(submission_id=key, agencia="A", nombre_usuario="B", area="C", device_id="D")
    for _ in range(2):
        response = client.put("/inventory/" + key, headers=headers, json=data)
        assert response.status_code == 200
    assert len(writes) == 1
    assert client.put("/inventory/" + key, headers=headers, json={}).status_code == 422
    assert client.put("/inventory/" + key, headers=headers, content=b"x" * 128_001).status_code == 413
