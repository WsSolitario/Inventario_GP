import json
import sqlite3

import pytest

from inventario_app import diagnostics, storage


def test_store_closes_connections_without_waiting_for_garbage_collection(tmp_path, monkeypatch):
    opened = []
    original = sqlite3.connect

    def connect(*args, **kwargs):
        conn = original(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr(storage.sqlite3, "connect", connect)
    store = storage.Store(tmp_path / "inventory.db")
    key = store.enqueue({"computer_name": "TEST"})
    assert len(store.pending()) == 1
    store.mark_synced(key)
    assert len(store.rows()) == 1
    assert len(opened) == 5
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            conn.execute("SELECT 1")
    # Holding Python references to old connections no longer locks the files.
    (tmp_path / "inventory.db").unlink()


def test_store_rolls_back_failed_transaction_and_closes_it(tmp_path):
    store = storage.Store(tmp_path / "inventory.db")
    with pytest.raises(RuntimeError):
        with store.connect() as conn:
            conn.execute(
                "INSERT INTO submissions(id,payload,created) VALUES ('test','{}','now')"
            )
            raise RuntimeError("Fail after write")
    assert store.rows() == []
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


def test_windowed_failure_returns_code_and_persists_traceback(tmp_path, monkeypatch):
    def fail(progress):
        progress("cleaning_temporary_files")
        raise PermissionError("Simulated locked database on Windows")

    monkeypatch.setattr(diagnostics, "run_gui", fail)
    monkeypatch.setattr(diagnostics.sys, "stdout", None)
    monkeypatch.setattr(diagnostics.sys, "stderr", None)
    path = tmp_path / "result.json"
    assert diagnostics.main(["--diagnostic-output", str(path)]) == 1
    report = json.loads(path.read_text())
    assert report["status"] == "failed"
    assert "PermissionError" in report["traceback"]
    assert report["stage"] == "cleaning_temporary_files"


def test_smoke_success_replaces_previous_failure_report(tmp_path, monkeypatch):
    path = tmp_path / "result.json"
    path.write_text('{"status": "failed", "traceback": "old error"}')
    monkeypatch.setattr(diagnostics, "run_gui", lambda progress: progress("checking_interface_and_storage"))
    assert diagnostics.main(["--diagnostic-output", str(path)]) == 0
    report = json.loads(path.read_text())
    assert report["status"] == "passed"
    assert report["stage"] == "finished"
    assert "traceback" not in report
