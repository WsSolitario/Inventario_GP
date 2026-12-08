import csv
import json
from datetime import datetime, timezone

from openpyxl import load_workbook
import pytest

from excel import main, read_csv, read_local
from inventario_app.reports import create_report, HEADERS
from inventario_app.storage import Store


def sample():
    return {
        "agencia": "Sucursal de ejemplo", "nombre_usuario": "Ana Ejemplo",
        "area": "Administración", "computer_name": "EQUIPO-DEMO",
        "registro": datetime(2026, 12, 8, 5, 37, tzinfo=timezone.utc),
        "ram_installed_bytes": 16 * 2**30,
        "disks": [{"model": "Disco A", "size_bytes": 256 * 2**30, "media_type": "SSD", "bus": "NVMe"},
                  {"model": "Disco B", "size_bytes": 10**12, "media_type": "HDD", "bus": "SATA"}],
        "office_name": "Microsoft 365 para negocios",
        "version_office_input": "Microsoft Office Hogar y Empresas 2021",
        "field_sources": {"version_office_input": "manual"},
        "public_ip": "10.0.107.100", "submission_id": "demo-001", "sync_status": "pendiente",
    }


def as_dict(sheet, row=2):
    return dict(zip([c.value for c in sheet[1]], [c.value for c in sheet[row]]))


def test_report_explains_data_and_keeps_disks_separate(tmp_path):
    path = tmp_path / "report.xlsx"
    original = sample()
    create_report([original], path, "Datos ficticios")
    workbook = load_workbook(path)
    assert workbook.sheetnames == ["Resumen", "Equipos", "Discos", "Avisos", "Cómo leer el reporte"]
    row = as_dict(workbook["Equipos"])
    assert row["Office"] == "Microsoft Office Hogar y Empresas 2021"
    assert row["Fecha de registro"] == "2026-12-07 23:37:00 -0600"
    assert row["Memoria RAM"] == "16.0 GiB (instalada)"
    assert row["Estado del envío"] == "Pendiente de envío"
    assert row["IP pública"] == "No confirmada (ver Observaciones)"
    assert "corregido manualmente" in row["Observaciones"]
    assert workbook["Discos"].max_row == 3
    assert as_dict(workbook["Discos"])["Capacidad (GiB)"] == 256
    assert as_dict(workbook["Discos"])["Tipo de disco"] == "SSD NVMe"
    assert workbook["Equipos"].freeze_panes == "E2"
    assert "EquiposInventario" in workbook["Equipos"].tables
    assert original["public_ip"] == "10.0.107.100"
    workbook.close()


def test_legacy_fields_naive_dates_and_formula_text_are_preserved_safely(tmp_path):
    path = tmp_path / "legacy.xlsx"
    create_report([{"Agencia": "=1+1", "Nombre de la Persona": "Persona",
                    "Fecha y Hora": "2025-03-25 10:20:30", "RAM": "8 GB",
                    "office_version": "O365BusinessRetail 16.0.123",
                    "storage": "512 GB"}], path, "Antiguo")
    workbook = load_workbook(path)
    row = as_dict(workbook["Equipos"])
    assert row["Agencia / sucursal"] == "'=1+1"
    assert workbook["Equipos"]["B2"].data_type == "s"
    assert row["Fecha de registro"].endswith("(hora original)")
    assert row["Memoria RAM"] == "8 GB"
    assert row["Office"] == "Microsoft 365 para negocios"
    assert row["Estado del envío"] == "No informado por el archivo"
    workbook.close()


def test_empty_export_is_a_readable_workbook(tmp_path):
    path = tmp_path / "empty.xlsx"
    create_report([], path, "Sin registros")
    workbook = load_workbook(path)
    assert [c.value for c in workbook["Equipos"][1]] == HEADERS
    assert not workbook["Equipos"].tables
    assert any(c.value == "No se encontraron registros." for row in workbook["Resumen"] for c in row)
    workbook.close()


def test_local_export_does_not_create_a_missing_database(tmp_path):
    missing = tmp_path / "absent.db"
    with pytest.raises(FileNotFoundError):
        read_local(missing)
    assert not missing.exists()


def test_csv_from_exe_matches_local_export_and_keeps_numeric_capacities(tmp_path):
    store = Store(tmp_path / "inventory.db")
    record = sample()
    record["registro"] = record["registro"].isoformat()
    store.enqueue(record)
    csv_path = tmp_path / "export.csv"
    store.export_csv(csv_path)
    from_csv = read_csv(csv_path)
    from_local = read_local(tmp_path / "inventory.db")
    for name, records in [("csv", from_csv), ("local", from_local)]:
        create_report(records, tmp_path / f"{name}.xlsx", name)
    a = load_workbook(tmp_path / "csv.xlsx")
    b = load_workbook(tmp_path / "local.xlsx")
    assert as_dict(a["Equipos"]) == as_dict(b["Equipos"])
    assert as_dict(a["Discos"]) == as_dict(b["Discos"])
    a.close()
    b.close()


def test_csv_invalid_nested_fields_explains_row(tmp_path):
    path = tmp_path / "bad.csv"
    with path.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["disks"])
        writer.writeheader()
        writer.writerow({"disks": json.dumps({"not": "a list"})})
    with pytest.raises(ValueError, match="fila 2, campo disks"):
        read_csv(path)


def test_cli_accepts_csv_and_custom_output(tmp_path):
    csv_path = tmp_path / "simple.csv"
    csv_path.write_text("agencia,nombre_usuario\nSucursal,Persona\n", encoding="utf-8")
    output = tmp_path / "Reporte legible.xlsx"
    assert main(["--source", "csv", "--input", str(csv_path), "--output", str(output)]) == 0
    assert output.is_file()
