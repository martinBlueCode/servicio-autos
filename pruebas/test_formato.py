"""Pruebas del formato de teléfonos."""

from formato import formato_telefono


def test_telefono_10_digitos():
    assert formato_telefono("2224157308") == "22-2415-7308"


def test_telefono_invalido_se_deja_igual():
    assert formato_telefono("12345") == "12345"
    assert formato_telefono("") == ""


# ---------------------------------------------------------------- viñetas de «Qué incluye»

import csv  # noqa: E402

from config import CARPETA_DATOS  # noqa: E402
from formato import partes_descripcion  # noqa: E402


def test_viñetas_con_basico():
    encabezado, items = partes_descripcion(
        "Lo del básico + bujías (según modelo), anticongelante, filtros de aire y cabina, líquido de frenos."
    )
    assert encabezado == ""
    assert items == ["Lo del básico", "Bujías (según modelo)", "Anticongelante",
                     "Filtros de aire y cabina", "Líquido de frenos"]


def test_viñetas_del_paquete_basico():
    _, items = partes_descripcion(
        "Cambio de aceite y filtro, revisión de niveles, inspección visual de frenos y suspensión, rotación de llantas."
    )
    assert items == ["Cambio de aceite y filtro", "Revisión de niveles",
                     "Inspección visual de frenos y suspensión", "Rotación de llantas"]


def test_viñetas_servicio_mayor():
    encabezado, items = partes_descripcion(
        "Servicio mayor: aceite de transmisión y diferencial, suspensión completa, bujías, todos los filtros y revisión general."
    )
    assert encabezado == "Servicio mayor"
    assert items[0] == "Aceite de transmisión y diferencial" and len(items) == 4


def test_viñetas_conservan_todo_el_texto_del_catalogo():
    """Las viñetas solo parten la descripción: unidas y en minúscula inicial, reconstruyen el original."""
    with open(CARPETA_DATOS / "servicios.csv", encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            encabezado, items = partes_descripcion(fila["descripcion"])
            assert len(items) >= 2, fila["id_servicio"]
            texto = " ".join(items + [encabezado]).lower().replace(",", "")
            for palabra in fila["descripcion"].lower().replace(",", "").replace(":", "").replace("+", "").rstrip(".").split():
                assert palabra in texto, (fila["id_servicio"], palabra)


def test_km_desde_texto_acepta_comas_y_espacios_y_rechaza_lo_demas():
    from formato import km_desde_texto
    assert km_desde_texto("51,176") == km_desde_texto("51176") == km_desde_texto(" 51 176 ") == 51176
    assert km_desde_texto("0") == 0 and km_desde_texto("1,234,567") == 1234567
    for malo in ["", "  ", "abc", "-5", "12.5", "5e3", "٣٤"]:
        assert km_desde_texto(malo) is None, malo
