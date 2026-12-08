"""Open the real GUI briefly with temporary storage and no cloud credentials."""

import os
from pathlib import Path
import sys
import tempfile
import time

def main():
    with tempfile.TemporaryDirectory(prefix="inventario-smoke-") as directory:
        os.environ["INVENTARIO_DATA_DIR"] = directory
        os.environ["INVENTARIO_CONFIG"] = str(Path(directory) / "missing.json")
        for key in ("GOOGLE_APPLICATION_CREDENTIALS", "INVENTARIO_API_URL", "INVENTARIO_API_TOKEN"):
            os.environ.pop(key, None)
        start = time.perf_counter()
        import ttkbootstrap as tb
        from inventario_app.gui import App
        root = tb.Window()
        app = App(root)
        app.include_ip.set(False)
        root.update_idletasks()
        print(f"UI creada en {(time.perf_counter() - start) * 1000:.0f} ms")
        errors = []

        def finish():
            try:
                assert root.winfo_exists()
                assert app.hardware is not None, "No se recibió la detección"
                assert "configuración" in app.status.get(), app.status.get()
                assert not app.log_frame.winfo_ismapped(), "La consola debe iniciar oculta"
                assert app.console.get("1.0", "end-1c"), "Los logs ocultos deben conservarse"
                app.toggle_console()
                root.update_idletasks()
                assert app.log_frame.winfo_ismapped()
                app.toggle_console()
                root.update_idletasks()
                assert not app.log_frame.winfo_ismapped()
                from inventario_app.detection import automatic_fields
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
                app.submit()
                assert len(app.store.pending()) == 1
                saved = app.store.pending()[0][1]
                assert saved["field_sources"]["version_office_input"] == "manual"
                assert saved["field_sources"]["tipo_equipo"] == "automatico"
                app.submit()
                assert len(app.store.pending()) == 1, "Se duplicó la captura"
                from inventario_app.storage import Store
                assert len(Store(app.path / "inventory.db").pending()) == 1
                print("GUI, detección, guardado local y error de configuración: OK")
            except Exception as exc:
                errors.append(exc)
            finally:
                app.close()

        root.after(45_000 if sys.platform == "win32" else 5000, finish)
        root.mainloop()
        if errors:
            raise errors[0]


if __name__ == "__main__":
    main()
