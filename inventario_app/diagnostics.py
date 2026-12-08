"""Offline GUI smoke test with persistent results and no modal error dialogs."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback


def check_interface(app, root):
    from .detection import automatic_fields
    from .storage import Store

    assert root.winfo_exists()
    assert app.hardware is not None, "No se recibió la detección"
    assert "configuración" in app.status.get(), app.status.get()
    assert not app.log_frame.winfo_ismapped(), "La consola debe iniciar oculta"
    assert not app.data_panel.winfo_ismapped(), "Los datos técnicos deben iniciar ocultos"
    assert app.console.get("1.0", "end-1c"), "Los logs ocultos deben conservarse"
    app.toggle_console()
    root.update_idletasks()
    assert app.log_frame.winfo_ismapped()
    app.toggle_console()
    root.update_idletasks()
    assert not app.log_frame.winfo_ismapped()
    app.toggle_data()
    root.update_idletasks()
    assert app.data_panel.winfo_ismapped()
    app.toggle_data()
    root.update_idletasks()
    assert not app.data_panel.winfo_ismapped()
    for key, expected in automatic_fields(app.hardware).items():
        assert app.fields[key].get() == expected, key
    office = app.fields["version_office_input"]
    office.delete(0, "end")
    office.insert(0, "Edición corregida por el usuario")
    app.apply_detected()
    assert office.get() == "Edición corregida por el usuario", "Se perdió una edición manual"
    app.restore_detected()
    assert office.get() == automatic_fields(app.hardware)["version_office_input"]
    office.delete(0, "end")
    office.insert(0, "Edición corregida por el usuario")
    for key in ("agencia", "nombre_usuario", "area"):
        app.fields[key].insert(0, "Prueba")
    # Exercise both cancellation and manual completion using synthetic missing data.
    app.hardware = dict(app.hardware, service_tag="", computer_model="")

    def complete_dialog(cancel=False):
        dialog = app.correction_dialog
        if dialog is None:
            raise AssertionError("No se abrió la revisión de datos faltantes")
        try:
            if cancel:
                dialog.cancel()
                return
            examples = {
                "service_tag": "SERIE-DEMO-001", "computer_model": "Modelo de prueba",
                "processor_name": "CPU de prueba", "ram": "16 GB", "storage": "512 GB",
                "tipo_almacenamiento": "SSD", "tipo_equipo": "Virtual",
                "internal_ip": "192.168.1.50", "public_ip": "8.8.8.8",
            }
            for key, entry in dialog.entries.items():
                entry.delete(0, "end")
                entry.insert(0, examples.get(key, "No aplica"))
            dialog.accept()
        except Exception:
            if dialog.window.winfo_exists():
                dialog.cancel()
            raise

    root.after(100, lambda: complete_dialog(cancel=True))
    app.submit()
    assert not app.store.pending(), "Cancelar no debe crear un registro"
    root.after(100, complete_dialog)
    app.submit()
    assert len(app.store.pending()) == 1
    saved = app.store.pending()[0][1]
    assert saved["field_sources"]["version_office_input"] == "manual"
    assert saved["field_sources"]["service_tag"] == "manual"
    assert saved["service_tag"] == "SERIE-DEMO-001"
    assert saved["computer_model"] == "Modelo de prueba"
    assert saved["automatic_originals"]["service_tag"] == ""
    app.submit()
    assert len(app.store.pending()) == 1, "Se duplicó la captura"
    assert len(Store(app.path / "inventory.db").pending()) == 1


def run_gui(progress):
    with tempfile.TemporaryDirectory(prefix="inventario-smoke-") as directory:
        os.environ["INVENTARIO_DATA_DIR"] = directory
        os.environ["INVENTARIO_CONFIG"] = str(Path(directory) / "missing.json")
        # A build containing real credentials must NEVER use them during this test.
        os.environ["INVENTARIO_DISABLE_EMBEDDED_CONFIG"] = "1"
        for key in ("GOOGLE_APPLICATION_CREDENTIALS", "INVENTARIO_API_URL", "INVENTARIO_API_TOKEN"):
            os.environ.pop(key, None)
        progress("creating_window")
        import ttkbootstrap as tb
        from .gui import App
        root = tb.Window()
        app = None
        errors = []

        def callback_error(exc_type, exc, tb):
            # Never open App.callback_error's messagebox during automated tests.
            errors.append(exc.with_traceback(tb))
            root.quit()

        try:
            app = App(root)
            assert not app.config["firebase_credentials"], "La prueba debe ignorar las credenciales integradas"
            assert not app.config["api_url"], "La prueba no debe utilizar una API real"
            root.report_callback_exception = callback_error
            # User closing the test early must not be mistaken for a passing test.
            root.protocol("WM_DELETE_WINDOW", lambda: callback_error(
                RuntimeError, RuntimeError("La ventana de prueba se cerró antes de terminar"), None
            ))
            app.include_ip.set(False)
            root.update_idletasks()
            progress("waiting_for_detection")
            deadline = time.monotonic() + 65
            completed = False

            def wait_ready():
                nonlocal completed
                if time.monotonic() > deadline:
                    raise TimeoutError(
                        f"La prueba no recibió todos los resultados: detección={app.scanning}, "
                        f"hardware_recibido={app.hardware is not None}, conexión_ocupada={app.cloud_busy}"
                    )
                if app.hardware is not None and not app.scanning and not app.cloud_busy:
                    progress("checking_interface_and_storage")
                    check_interface(app, root)
                    completed = True
                    root.quit()
                else:
                    root.after(100, wait_ready)

            root.after(400, wait_ready)
            root.mainloop()
            if errors:
                raise errors[0]
            if not completed:
                raise RuntimeError("La prueba terminó sin validar la interfaz")
        finally:
            progress("closing_window")
            if app is not None:
                app.close()
            else:
                root.destroy()
        progress("cleaning_temporary_files")


def main(argv=None):
    from .config import data_dir
    parser = argparse.ArgumentParser(description="Comprobar el ejecutable sin acceder a Firebase")
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--diagnostic-output", type=Path)
    args = parser.parse_args(argv)
    started = time.monotonic()
    report = {}
    path = args.diagnostic_output

    def write():
        report["elapsed_seconds"] = round(time.monotonic() - started, 2)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)

    def progress(stage):
        report.update(status="running", stage=stage)
        write()

    try:
        # Resolve before run_gui changes the data directory to a temporary one.
        path = (path or data_dir() / "smoke-test-result.json").resolve()
        progress("starting")
        run_gui(progress)
        report.update(status="passed", stage="finished")
        write()
        if sys.stdout is not None:
            print(f"Prueba gráfica aprobada. Diagnóstico: {path}")
        return 0
    except Exception:
        report.update(status="failed", traceback=traceback.format_exc())
        try:
            if path is not None:
                write()
        except Exception:
            pass
        if sys.stderr is not None:
            print(report["traceback"], file=sys.stderr)
            print(f"Prueba fallida. Diagnóstico: {path}", file=sys.stderr)
        # Return a failure code instead of raising into PyInstaller's GUI error dialog.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
