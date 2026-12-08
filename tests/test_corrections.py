from copy import deepcopy
from zoneinfo import ZoneInfo

import pytest

from inventario_app.corrections import missing_fields, apply_corrections, validation_error
from inventario_app.reports import equipment_row, HEADERS


def complete_record():
    return {
        "service_tag": "SERIE001", "computer_model": "Modelo de prueba", "processor_name": "CPU",
        "ram": "16 GB", "storage": "512 GB", "tipo_almacenamiento": "SSD", "tipo_equipo": "PC",
        "version_office_input": "Microsoft 365", "antivirus": "Microsoft Defender",
        "internal_ip": "192.168.1.10", "public_ip": "No consultada",
    }


def test_complete_record_and_disabled_public_ip_do_not_require_corrections():
    assert missing_fields(complete_record()) == {}


def test_missing_model_serial_partial_storage_and_private_public_ip_are_reviewed():
    data = dict(complete_record(), service_tag="", computer_model="No disponible",
                tipo_almacenamiento="SSD + No determinado", public_ip="10.0.107.100")
    assert set(missing_fields(data)) == {
        "service_tag", "computer_model", "tipo_almacenamiento", "public_ip",
    }


@pytest.mark.parametrize("placeholder", ["No detectado", "No disponible", "", "   ", "Unknown", "00000000"])
def test_serial_placeholder_cannot_pass_as_a_manual_correction(placeholder):
    assert validation_error("service_tag", placeholder)


def test_explicit_not_applicable_and_uninstalled_software_are_valid():
    assert validation_error("service_tag", "No aplica") == ""
    assert validation_error("version_office_input", "No instalado") == ""
    assert validation_error("internal_ip", "not an IP")
    assert validation_error("public_ip", "192.168.1.1")


def test_manual_corrections_preserve_detection_and_sources_without_mutating_input():
    record = dict(complete_record(), service_tag="", computer_model="No disponible")
    before = deepcopy(record)
    updated = apply_corrections(record, {"service_tag": " SERIE123 ", "computer_model": "Modelo real"})
    assert record == before
    assert updated["service_tag"] == "SERIE123"
    assert updated["automatic_originals"]["computer_model"] == "No disponible"
    assert updated["field_sources"]["service_tag"] == "manual"
    assert not missing_fields(updated)


def test_report_prioritizes_manually_corrected_capacity_and_ram():
    record = dict(complete_record(), ram_installed_bytes=8 * 2**30,
                  disks=[{"size_bytes": 128 * 2**30}], field_sources={"ram": "manual", "storage": "manual"})
    row, _, warnings = equipment_row(record, 1, ZoneInfo("UTC"))
    data = dict(zip(HEADERS, row))
    assert data["Memoria RAM"] == "16 GB"
    assert data["Capacidad de almacenamiento"] == "512 GB"
    assert any("manualmente" in warning for warning in warnings)
