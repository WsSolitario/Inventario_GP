import pytest

from inventario_app.detection import automatic_fields, enrich, office_summary, storage_type


@pytest.mark.parametrize(("product", "expected"), [
    ("O365BusinessRetail", "Microsoft 365 para negocios"),
    ("O365ProPlusRetail", "Microsoft 365 Apps para empresas"),
    ("HomeBusiness2021Retail", "Microsoft Office Hogar y Empresas 2021"),
    ("ProPlus2021Retail", "Microsoft Office Pro Plus 2021"),
    ("ProPlus2021Volume", "Microsoft Office LTSC Pro Plus 2021"),
    ("Standard2024Volume", "Microsoft Office LTSC Standard 2024"),
])
def test_office_edition_comes_from_product_id_not_shared_build(product, expected):
    info = {"office_evidence": [
        {"source": "ClickToRun", "product_ids": product, "version": "16.0.20625.20174"},
        {"source": "Uninstall", "display_name": "Microsoft Office", "version": "16.0.20625.20174"},
    ]}
    summary = office_summary(info)
    assert summary["office_name"] == expected
    assert summary["office_build"] == "16.0.20625.20174"


def test_uninstall_preserves_localized_edition_when_clicktorun_id_is_unknown():
    summary = office_summary({"office_evidence": [
        {"source": "ClickToRun", "product_ids": "UnknownProductRetail", "version": "16.0"},
        {"source": "Uninstall", "display_name": "Microsoft Office Hogar y Empresas 2021"},
    ]})
    assert summary["office_name"] == "Microsoft Office Hogar y Empresas 2021"


def test_office_directory_does_not_claim_365_or_2021():
    summary = office_summary({"office_evidence": [
        {"source": "Directory", "path": "C:/Program Files/Microsoft Office/root/Office16/WINWORD.EXE",
         "version": "16.0.20625.20174"}
    ]})
    assert summary["office_name"] == "Microsoft Office (edición no determinada)"
    assert summary["office_detection_source"] == "Directory"


def test_multiple_clicktorun_editions_are_preserved():
    result = office_summary({"office_evidence": [{
        "source": "ClickToRun", "product_ids": "HomeBusiness2021Retail,ProPlus2024Volume",
    }]})
    assert "Hogar y Empresas 2021" in result["office_name"]
    assert "Pro Plus 2024" in result["office_name"]


@pytest.mark.parametrize(("disks", "expected"), [
    ([{"media_type": "Unspecified", "bus": "SATA"}], "No determinado"),
    ([{"media_type": "SSD", "bus": "NVMe"}], "SSD NVMe"),
    ([{"media_type": "SSD", "bus": "SATA"}, {"media_type": "HDD", "bus": "SATA"}], "SSD + HDD"),
    ([{"media_type": "SSD", "bus": "NVMe"}, {"media_type": "Unspecified", "bus": "USB"}],
     "SSD NVMe + No determinado"),
])
def test_storage_keeps_unknown_disks_and_differentiates_nvme(disks, expected):
    assert storage_type(disks) == expected


@pytest.mark.parametrize(("hardware", "expected"), [
    ({"computer_model": "Standard PC (Q35 + ICH9, 2009)", "os_product_type": 3}, "Virtual"),
    ({"chassis_types": [10], "pc_system_type": 2}, "Laptop"),
    ({"chassis_types": [3], "pc_system_type": 1}, "PC"),
    ({"os_product_type": 3, "chassis_types": [23]}, "Servidor"),
    ({}, "No detectado"),
])
def test_equipment_type_uses_evidence(hardware, expected):
    assert enrich(hardware)["tipo_equipo_detectado"] == expected


def test_autofill_preserves_unknown_antivirus_instead_of_claiming_absence():
    fields = automatic_fields(enrich({"antivirus_detected": []}))
    assert fields["antivirus"] == "No detectado"
    assert fields["tipo_almacenamiento"] == "No detectado"
    detected = automatic_fields(enrich({"antivirus_detected": ["WithSecure", "WithSecure"]}))
    assert detected["antivirus"] == "WithSecure"
