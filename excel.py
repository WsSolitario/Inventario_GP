"""Export inventory as a readable Excel report (local SQLite, Firestore, or CSV)."""

import argparse
import csv
import json
from pathlib import Path
import sqlite3
import sys
from contextlib import closing

from inventario_app.config import data_dir, load_config


def read_local(path):
    if not path.is_file():
        raise FileNotFoundError(f"No existe la base local: {path}. Usa --source firestore para datos remotos.")
    # Read-only access: exporting must not create or update the original database.
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
        return [dict(json.loads(payload), sync_status="enviado" if synced else "pendiente")
                for payload, synced in conn.execute(
                    "SELECT payload, synced FROM submissions ORDER BY created"
                )]


def read_csv(path):
    structured = {"disks": list, "warnings": list, "antivirus_detected": list, "field_sources": dict}
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    for line, row in enumerate(rows, 2):
        for field, expected in structured.items():
            if row.get(field):
                try:
                    row[field] = json.loads(row[field])
                except ValueError:
                    raise ValueError(f"CSV: contenido inválido en fila {line}, campo {field}") from None
                if not isinstance(row[field], expected):
                    raise ValueError(f"CSV: tipo de dato inválido en fila {line}, campo {field}")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="Crear un Excel de inventario fácil de leer")
    parser.add_argument("--source", choices=["local", "firestore", "csv"], default="local",
                        help="Origen: local (este usuario), firestore (config.json) o csv")
    parser.add_argument("--input", type=Path, help="CSV de entrada o copia de inventory.db para origen local")
    parser.add_argument("--output", type=Path, default=Path("inventario_reporte.xlsx"))
    parser.add_argument("--timezone", default="America/Mexico_City", help="Zona de fechas con offset conocido")
    args = parser.parse_args(argv)
    if args.source == "csv" and args.input is None:
        parser.error("--source csv requiere --input ARCHIVO.csv")
    if args.source == "firestore" and args.input is not None:
        parser.error("--input no se utiliza con --source firestore")
    if args.output.suffix.lower() != ".xlsx":
        parser.error("--output debe terminar en .xlsx")
    try:
        if args.source == "local":
            path = args.input or data_dir() / "inventory.db"
            rows = read_local(path)
            origin = f"Base local: {path.resolve()}"
        elif args.source == "csv":
            rows = read_csv(args.input)
            origin = f"Archivo CSV: {args.input.resolve()}"
        else:
            from inventario_app.cloud import Cloud
            config = load_config()
            db = Cloud(config).database()
            origin = f"Firestore · proyecto {db.project} · colección {config['collection']}"
            print(f"Leyendo {origin}")
            rows = [dict(doc.to_dict(), firestore_id=doc.id, sync_status="enviado") for doc in
                    db.collection(config["collection"]).stream(timeout=60, retry=None)]
        from inventario_app.reports import create_report
        create_report(rows, args.output, origin, args.timezone)
    except PermissionError:
        print("No se pudo guardar/leer el archivo. Cierra el Excel abierto y revisa los permisos.", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"No se pudo generar el reporte ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    print(f"Reporte generado: {args.output.resolve()} ({len(rows)} registros)")
    print("Hojas: Resumen, Equipos, Discos, Avisos y Cómo leer el reporte.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
