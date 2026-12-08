import tkinter as tk
from tkinter import messagebox, ttk

from .corrections import LABELS, validation_error, missing


class CorrectionDialog:
    def __init__(self, parent, fields, payload):
        self.result = None
        self.entries = {}
        self.window = tk.Toplevel(parent)
        self.window.title("Completar datos antes de guardar")
        self.window.transient(parent)
        self.window.geometry("760x560")
        self.window.minsize(600, 400)
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        self.window.bind("<Escape>", lambda event: self.cancel())
        ttk.Label(
            self.window,
            text="No se pudieron confirmar los siguientes datos.\n"
                 "Complétalos manualmente. Si un dato no corresponde, escribe «No aplica».\n"
                 "Para software que no está instalado, puedes indicar «No instalado».",
            padding=12, wraplength=700,
        ).pack(fill="x")
        body = ttk.Frame(self.window)
        body.pack(fill="both", expand=True, padx=12)
        canvas = tk.Canvas(body, highlightthickness=0)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        form = ttk.Frame(canvas)
        item = canvas.create_window((0, 0), window=form, anchor="nw")
        form.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(item, width=event.width))
        for index, (key, label) in enumerate(fields.items()):
            ttk.Label(form, text=label, wraplength=260).grid(row=index * 2, column=0, sticky="w", pady=(8, 0))
            entry = ttk.Entry(form)
            entry.grid(row=index * 2, column=1, sticky="ew", padx=(10, 8), pady=(8, 0))
            original = payload.get(key)
            if original and not missing(original):
                entry.insert(0, str(original))
            ttk.Label(form, text=f"Resultado previo: {original or 'Sin dato'}", wraplength=650).grid(
                row=index * 2 + 1, column=0, columnspan=2, sticky="w", pady=(0, 4)
            )
            entry.bind("<FocusIn>", lambda event, widget=entry: canvas.yview_moveto(
                max(0, widget.winfo_y() - 20) / max(1, form.winfo_height())
            ))
            self.entries[key] = entry
        form.columnconfigure(1, weight=1)
        buttons = ttk.Frame(self.window, padding=12)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancelar", command=self.cancel).pack(side="right")
        ttk.Button(buttons, text="Aplicar y guardar", command=self.accept).pack(side="right", padx=8)
        self.window.grab_set()
        self.window.after_idle(lambda: next(iter(self.entries.values())).focus_set())

    def accept(self):
        values = {key: entry.get().strip() for key, entry in self.entries.items()}
        for key, text in values.items():
            error = validation_error(key, text)
            if error:
                messagebox.showwarning("Revisa el dato", f"{LABELS[key]}:\n{error}", parent=self.window)
                self.entries[key].focus_set()
                return
        self.result = values
        self.window.destroy()

    def cancel(self):
        self.window.destroy()
