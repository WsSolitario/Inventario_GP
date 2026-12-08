import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import ttkbootstrap as tb

from . import __version__
from .config import ConfigurationError, data_dir, load_config
from .detection import automatic_fields

LOG = logging.getLogger(__name__)
AGENCIES = [
    "Mazda Plasencia", "Mazda Santa Anita", "Mazda Galerias", "Mazda GG", "Mazda CC",
    "Mazda Americas", "Mazda Acueducto", "Mazda Vallarta", "Mazda CC Vallarta", "Mazda Tepic",
    "Ford Plasencia (GDL)", "Ford Santa Anita", "Ford Mazatlan", "Ford Vallarta",
    "Hyundai Guadalajara", "Hyundai Santa Anita", "Hyundai Colima", "Hyundai San Luis",
    "Hyundai San Luis Carr 57", "Hyundai Tepic", "Hyundai Vallarta", "Isuzu Santa Anita",
    "Isuzu Abastos", "Isuzu Colima", "Isuzu Leon", "Isuzu Vallarta", "Stellantis Mariano Otero",
    "Stellantis Santa Anita", "GWM Plasencia", "GWM Santa Anita", "GWM GG",
    "Changan Bugambilias", "Changan GG", "Changan Colima", "Changan Tepic", "GAC Bugambilias",
    "GAC Colima", "KTM Vallarta", "GPMobility", "Seminuevos",
]


class QueueHandler(logging.Handler):
    def __init__(self, events):
        super().__init__()
        self.events = events
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))

    def emit(self, record):
        self.events.put(("log", (record.levelname, self.format(record))))


class App:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.cloud_jobs = queue.Queue()
        self.closed = threading.Event()
        self.hardware = None
        self.scanning = False
        self.cloud_busy = False
        self.last_saved_hardware = None
        self.last_cloud_check = 0
        self.fields = {}
        self.automatic_values = {}
        self.detected_labels = {}
        self.console_visible = False
        self.data_visible = False
        self.save_in_progress = False
        self.correction_dialog = None
        self.path = data_dir()
        self.config = load_config()
        self.setup_logging()
        from .storage import Store
        self.store = Store(self.path / "inventory.db")
        self.build()
        root.report_callback_exception = self.callback_error
        root.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self.cloud_worker, daemon=True, name="firebase-worker").start()
        root.after(100, self.drain)
        root.after(150, self.scan)
        root.after(250, self.check_cloud)
        root.after(self.config["health_interval_seconds"] * 1000, self.periodic)
        LOG.info("Inventario GP %s iniciado. Datos: %s", __version__, self.path)
        import os
        LOG.info("Configuración: %s", os.environ.get("INVENTARIO_CONFIG", self.path / "config.json"))
        LOG.info("Origen: %s · Proyecto: %s · Colección: %s",
                 self.config["configuration_source"], self.config["firebase_project"] or "según credencial",
                 self.config["collection"])

    def setup_logging(self):
        logger = logging.getLogger()
        logger.setLevel(logging.INFO)
        self.queue_handler = QueueHandler(self.events)
        self.file_handler = RotatingFileHandler(
            self.path / "inventario.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        self.file_handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s"
        ))
        logger.addHandler(self.queue_handler)
        logger.addHandler(self.file_handler)

    def build(self):
        root = self.root
        root.title(f"Inventario GP · {__version__}")
        root.geometry("1040x820")
        root.minsize(850, 660)
        outer = ttk.Frame(root, padding=12)
        outer.pack(fill="both", expand=True)
        self.status = tk.StringVar(value="Firestore: sin comprobar")
        ttk.Label(outer, textvariable=self.status, font=("", 11, "bold")).pack(anchor="w")
        self.pending_label = tk.StringVar()
        ttk.Label(outer, textvariable=self.pending_label).pack(anchor="w", pady=(0, 6))
        self.update_pending()
        form = ttk.Frame(outer)
        form.pack(fill="x")
        definitions = [
            ("agencia", "Agencia *", AGENCIES),
            ("nombre_usuario", "Nombre del usuario *", None),
            ("area", "Área / departamento *", None),
            ("version_office_input", "Edición de Office", None),
            ("tipo_almacenamiento", "Almacenamiento", ["SSD", "SSD NVMe", "HDD", "SSD + HDD",
                                                     "SSD NVMe + HDD", "No determinado"]),
            ("tipo_equipo", "Tipo de equipo", ["Laptop", "PC", "Servidor", "Virtual"]),
            ("antivirus", "Antivirus", None),
        ]
        for row, (key, label, values) in enumerate(definitions):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=3)
            widget = ttk.Combobox(form, values=values) if values else ttk.Entry(form)
            widget.grid(row=row, column=1, sticky="ew", padx=(12, 0))
            self.fields[key] = widget
            if row >= 3:
                label_var = tk.StringVar(value="Pendiente de detección")
                self.detected_labels[key] = label_var
                ttk.Label(form, textvariable=label_var, wraplength=280).grid(
                    row=row, column=2, sticky="w", padx=(12, 0), pady=3
                )
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="Los campos se completan automáticamente y puedes corregirlos.").grid(
            row=len(definitions), column=1, columnspan=2, sticky="w", pady=4
        )
        self.include_ip = tk.BooleanVar(value=True)
        ttk.Checkbutton(form, text="Consultar IP pública al detectar", variable=self.include_ip).grid(
            row=len(definitions) + 1, column=1, sticky="w", pady=4
        )
        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=8)
        self.scan_button = ttk.Button(actions, text="Detectar de nuevo", command=self.scan)
        self.scan_button.pack(side="left")
        self.save_button = ttk.Button(actions, text="Guardar y enviar", command=self.submit, state="disabled")
        self.save_button.pack(side="left", padx=6)
        ttk.Button(actions, text="Comprobar / reintentar", command=self.check_cloud).pack(side="left")
        ttk.Button(actions, text="Exportar CSV local", command=self.export_csv).pack(side="right")
        notebook = self.data_panel = ttk.Notebook(outer)
        preview_frame = ttk.Frame(notebook)
        notebook.add(preview_frame, text="Datos del equipo (solo lectura)")
        self.preview = ScrolledText(preview_frame, height=9, wrap="word", state="disabled")
        self.preview.pack(fill="both", expand=True)
        detail_actions = self.detail_actions = ttk.Frame(outer)
        detail_actions.pack(fill="x", pady=(8, 0))
        self.data_button = ttk.Button(
            detail_actions, text="Mostrar datos", command=self.toggle_data
        )
        self.data_button.pack(side="left", padx=(0, 6))
        self.console_button = ttk.Button(
            detail_actions, text="Mostrar consola", command=self.toggle_console
        )
        self.console_button.pack(side="left")
        ttk.Button(detail_actions, text="Usar valores detectados", command=self.restore_detected).pack(
            side="left", padx=6
        )
        self.log_frame = ttk.LabelFrame(outer, text="Consola de diagnóstico", padding=6)
        # Widgets exist and keep receiving logs even while the frame is hidden.
        log_actions = ttk.Frame(self.log_frame)
        log_actions.pack(fill="x")
        ttk.Button(log_actions, text="Copiar", command=self.copy_logs).pack(side="left")
        ttk.Button(log_actions, text="Guardar diagnóstico", command=self.export_logs).pack(side="left", padx=5)
        self.console = ScrolledText(self.log_frame, height=7, wrap="word", state="disabled")
        self.console.pack(fill="both", expand=True)
        self.console.tag_configure("ERROR", foreground="#c62828")
        self.console.tag_configure("WARNING", foreground="#a06000")
        self.console.tag_configure("INFO", foreground="#18734b")

    def toggle_data(self):
        self.data_visible = not self.data_visible
        if self.data_visible:
            self.data_panel.pack(fill="both", expand=True, before=self.detail_actions)
        else:
            self.data_panel.pack_forget()
        self.data_button.configure(text="Ocultar datos" if self.data_visible else "Mostrar datos")

    def toggle_console(self):
        self.console_visible = not self.console_visible
        if self.console_visible:
            self.log_frame.pack(fill="both", pady=(8, 0))
        else:
            self.log_frame.pack_forget()
        self.console_button.configure(text="Ocultar consola" if self.console_visible else "Mostrar consola")

    def apply_detected(self, force=False):
        if self.hardware is None:
            return
        values = automatic_fields(self.hardware)
        for key, value in values.items():
            widget = self.fields[key]
            # A rescan updates previous automatic values, preserving manual edits.
            if force or widget.get().strip() == self.automatic_values.get(key, ""):
                widget.delete(0, "end")
                widget.insert(0, value)
            self.detected_labels[key].set(f"Detectado: {value}")
        self.automatic_values = values
        build = self.hardware.get("office_build", "")
        if build:
            self.detected_labels["version_office_input"].set(
                f"Detectado: {values['version_office_input']}\nVersión: {build}"
            )

    def restore_detected(self):
        self.apply_detected(force=True)

    def update_pending(self):
        self.pending_label.set(f"Registros pendientes de envío: {len(self.store.pending())}")

    def callback_error(self, exc_type, exc, traceback):
        LOG.error("Error de interfaz", exc_info=(exc_type, exc, traceback))
        messagebox.showerror("Error", "La operación falló. Consulta la consola de diagnóstico.")

    def scan(self):
        if self.scanning:
            return
        self.scanning = True
        self.scan_button.configure(state="disabled")
        self.save_button.configure(state="disabled")
        include_ip = self.include_ip.get()
        LOG.info("Detectando hardware en segundo plano...")

        def worker():
            try:
                from .collectors import collect
                self.events.put(("hardware", collect(include_ip)))
            except Exception:
                LOG.exception("Detección fallida")
                self.events.put(("scan_failed", None))

        threading.Thread(target=worker, daemon=True, name="hardware-worker").start()

    def submit(self):
        if self.save_in_progress:
            return
        self.save_in_progress = True
        try:
            self.save_record()
        finally:
            self.save_in_progress = False
            self.correction_dialog = None

    def save_record(self):
        data = {key: widget.get().strip() for key, widget in self.fields.items()}
        if any(not data[key] for key in ("agencia", "nombre_usuario", "area")):
            messagebox.showwarning("Campos requeridos", "Completa agencia, nombre y área.")
            return
        if not self.hardware:
            return
        if self.last_saved_hardware is self.hardware:
            return
        # Preserve the detected values; manual corrections are independent fields.
        payload = dict(self.hardware, **data)
        payload["field_sources"] = {
            key: "automatico" if data[key] == value else "manual"
            for key, value in self.automatic_values.items()
        }
        from .corrections import missing_fields, apply_corrections
        incomplete = missing_fields(payload)
        if incomplete:
            from .correction_dialog import CorrectionDialog
            LOG.warning("Datos pendientes de completar: %s", ", ".join(incomplete.values()))
            self.correction_dialog = CorrectionDialog(self.root, incomplete, payload)
            self.root.wait_window(self.correction_dialog.window)
            if self.correction_dialog.result is None:
                LOG.info("Guardado cancelado; no se creó un registro.")
                return
            payload = apply_corrections(payload, self.correction_dialog.result)
        from datetime import datetime, timezone
        payload["registro"] = datetime.now(timezone.utc).isoformat()
        self.store.enqueue(payload)
        for key in incomplete:
            if key in self.fields:
                self.fields[key].delete(0, "end")
                self.fields[key].insert(0, payload[key])
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("end", json.dumps(payload, indent=2, ensure_ascii=False))
        self.preview.configure(state="disabled")
        self.last_saved_hardware = self.hardware
        self.save_button.configure(state="disabled")
        LOG.info("Registro guardado en la cola local.")
        self.update_pending()
        self.check_cloud()

    def check_cloud(self):
        if self.cloud_busy:
            LOG.info("Ya hay una comprobación o envío en curso.")
            return
        self.cloud_busy = True
        self.status.set("Firestore: comprobando…")
        self.cloud_jobs.put("check")

    def periodic(self):
        if not self.closed.is_set():
            self.check_cloud()
            self.root.after(self.config["health_interval_seconds"] * 1000, self.periodic)

    def cloud_worker(self):
        from .cloud import Cloud, sync_pending
        cloud = Cloud(self.config)
        while not self.closed.is_set():
            job = self.cloud_jobs.get()
            if job is None:
                return
            try:
                latency = cloud.health()
                self.events.put(("cloud_read", latency))
                sent = sync_pending(self.store, cloud, LOG.info)
                self.events.put(("cloud_done", (latency, sent)))
            except Exception as exc:
                # Keep credentials and tokens out of diagnostics.
                LOG.warning("Comprobación/envío fallido (%s). Pendientes conservados.", type(exc).__name__)
                self.events.put(("cloud_error", error_label(exc)))

    def drain(self):
        if self.closed.is_set():
            return
        for _ in range(150):
            try:
                event, value = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "log":
                level, text = value
                self.console.configure(state="normal")
                self.console.insert("end", text + "\n", level)
                lines = int(self.console.index("end-1c").split(".")[0])
                if lines > 1200:
                    self.console.delete("1.0", f"{lines - 1000}.0")
                self.console.see("end")
                self.console.configure(state="disabled")
            elif event == "hardware":
                self.hardware = value
                self.apply_detected()
                self.scanning = False
                self.scan_button.configure(state="normal")
                self.save_button.configure(state="normal")
                self.preview.configure(state="normal")
                self.preview.delete("1.0", "end")
                self.preview.insert("end", json.dumps(value, indent=2, ensure_ascii=False))
                self.preview.configure(state="disabled")
                LOG.info("Detección terminada (%s discos).", len(value.get("disks", [])))
                for warning in value.get("warnings", []):
                    LOG.warning("%s", warning)
            elif event == "scan_failed":
                self.scanning = False
                self.scan_button.configure(state="normal")
                self.save_button.configure(
                    state="normal" if self.hardware and self.hardware is not self.last_saved_hardware
                    else "disabled"
                )
            elif event == "cloud_read":
                LOG.info("Firestore: lectura confirmada (%s ms).", value)
            elif event == "cloud_done":
                latency, sent = value
                self.cloud_busy = False
                self.last_cloud_check = time.monotonic()
                self.status.set(
                    f"Firestore: lectura OK ({latency} ms) · {time.strftime('%H:%M:%S')}"
                    + (f" · {sent} escritura(s) confirmada(s)" if sent else "")
                )
                self.update_pending()
            elif event == "cloud_error":
                self.cloud_busy = False
                self.last_cloud_check = 0
                self.status.set(f"Firestore: {value} · {time.strftime('%H:%M:%S')}")
                LOG.warning("%s", value)
                self.update_pending()
        if self.last_cloud_check and time.monotonic() - self.last_cloud_check > (
            self.config["health_interval_seconds"] + 20
        ):
            self.status.set("Firestore: última confirmación desactualizada")
            self.last_cloud_check = 0
        self.root.after(100, self.drain)

    def copy_logs(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.console.get("1.0", "end-1c"))

    def export_logs(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="diagnostico.txt")
        if path:
            Path(path).write_text(self.console.get("1.0", "end-1c"), encoding="utf-8")
            LOG.info("Diagnóstico exportado.")

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="inventario.csv")
        if path:
            self.store.export_csv(path)
            LOG.info("CSV local exportado.")

    def close(self):
        self.closed.set()
        self.cloud_jobs.put(None)
        logging.getLogger().removeHandler(self.queue_handler)
        logging.getLogger().removeHandler(self.file_handler)
        self.file_handler.close()
        self.root.destroy()


def error_label(exc):
    from requests import HTTPError
    from requests.exceptions import SSLError

    name = type(exc).__name__
    if isinstance(exc, ConfigurationError):
        return f"configuración: {exc}"
    if isinstance(exc, SSLError):
        return "certificado HTTPS no confiable; revisa la CA del proxy/antivirus y docs/WINDOWS.md"
    if isinstance(exc, (FileNotFoundError, ValueError)):
        return "configuración inválida o ausente; revisa config.json y la ruta de credenciales"
    if name in ("PermissionDenied", "Unauthenticated", "RefreshError"):
        return "credenciales o permisos rechazados"
    if isinstance(exc, HTTPError):
        code = exc.response.status_code if exc.response is not None else "?"
        return f"API rechazó la operación (HTTP {code})"
    if name in ("DeadlineExceeded", "Timeout", "ReadTimeout", "ConnectTimeout"):
        return "tiempo de espera agotado"
    return f"sin confirmación de conexión ({name})"


def main():
    root = tb.Window(themename="flatly")
    try:
        App(root)
    except Exception as exc:
        messagebox.showerror("Error al iniciar", f"No se pudo iniciar Inventario GP:\n{exc}")
        root.destroy()
        raise
    root.mainloop()
