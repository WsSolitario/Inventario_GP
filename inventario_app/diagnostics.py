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
                for key in ("agencia", "nombre_usuario", "area"):
                    app.fields[key].insert(0, "Prueba")
                app.submit()
                assert len(app.store.pending()) == 1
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
