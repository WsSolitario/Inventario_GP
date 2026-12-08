# -*- mode: python ; coding: utf-8 -*-
# Default: onedir for faster launch. Set INVENTARIO_ONEFILE=1 for a single binary.
import os
from pathlib import Path
import sys

base = Path(SPECPATH)
onefile = os.environ.get("INVENTARIO_ONEFILE") == "1"
datas = [(str(base / "inventario_app/windows_inventory.ps1"), "inventario_app")]
credentials_path = os.environ.get("INVENTARIO_EMBED_CREDENTIALS")
if credentials_path:
    from PyInstaller.config import CONF
    sys.path.insert(0, str(base))
    from inventario_app.bundling import prepare_embedded_files
    datas.extend(prepare_embedded_files(
        credentials_path,
        os.environ.get("INVENTARIO_EMBED_COLLECTION", "Inventario_Equipos_Nuevos"),
        Path(CONF["workpath"]) / "embedded",
    ))
a = Analysis(
    [str(base / "inventario.py")],
    pathex=[str(base)],
    binaries=[],
    datas=datas,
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
