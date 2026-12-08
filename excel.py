"""Export the same configured Firestore collection, or the local durable inventory."""

import argparse

from inventario_app.config import data_dir, load_config
from inventario_app.storage import Store, cell


def main():
    parser = argparse.ArgumentParser(description="Exportar Inventario GP a Excel")
    parser.add_argument("--source", choices=["local", "firestore"], default="local")
    parser.add_argument("--output", default="inventario_gp.xlsx")
    args = parser.parse_args()
    if args.source == "local":
        rows = Store(data_dir() / "inventory.db").rows()
    else:
        from inventario_app.cloud import Cloud
        config = load_config()
        cloud = Cloud(config)
        rows = [dict(doc.to_dict(), firestore_id=doc.id) for doc in
                cloud.database().collection(config["collection"]).stream(timeout=30, retry=None)]
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Inventario GP"
    fields = sorted({key for row in rows for key in row})
    if fields:
        sheet.append(fields)
    for row in rows:
        sheet.append([cell(row.get(key, "")) for key in fields])
    workbook.save(args.output)
    print(f"Exportados {len(rows)} registros a {args.output}")


if __name__ == "__main__":
    main()
