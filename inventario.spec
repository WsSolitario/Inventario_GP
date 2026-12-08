# -*- mode: python ; coding: utf-8 -*-
# Default: onedir for faster launch. Set INVENTARIO_ONEFILE=1 for a single binary.
import os
from pathlib import Path

base = Path(SPECPATH)
onefile = os.environ.get("INVENTARIO_ONEFILE") == "1"
a = Analysis(
    [str(base / "inventario.py")],
    pathex=[str(base)],
    binaries=[],
    datas=[(str(base / "inventario_app/windows_inventory.ps1"), "inventario_app")],
    hiddenimports=["PIL._tkinter_finder"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "openpyxl"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
options = dict(
    name="InventarioGP",
    debug=False,
    strip=False,
    upx=False,
    console=os.environ.get("INVENTARIO_CONSOLE") == "1",
    icon=str(base / "grupo-plasencia.ico") if os.name == "nt" else None,
)
if onefile:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **options)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **options)
    collection = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="InventarioGP")
