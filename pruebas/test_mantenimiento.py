"""Pruebas de las reglas de mantenimiento con los ejemplos del README."""

from datetime import date

import pandas as pd
import pytest

import config
from config import CARPETA_DATOS, bloques_de_cita, es_hora_valida
from datos import DatosInvalidos, leer_tablas
from mantenimiento import (
    ajustar_km,
    km_minimo,
    km_actual,
    registro_km,
    registros_con_fecha_futura,
    servicio_sugerido,
    ultimo_servicio,
)

SERVICIOS = leer_tablas()["servicios"]
CARPETA = CARPETA_DATOS


def servicio(id_servicio, kilometraje, fecha="2025-01-10"):
    """Fila mínima de un SERVICIO_REALIZADO para las pruebas."""
    return {
        "id_historial": "HS-PRUEB",
        "tipo_registro": "SERVICIO_REALIZADO",
        "id_servicio": id_servicio,
        "kilometraje": kilometraje,
        "fecha_servicio": fecha,
        "fecha_registro": fecha,
    }


def test_olimpo_y_47000_vencido_fuji():
    s = servicio_sugerido(SERVICIOS, servicio("SRV-OLM", 30_100), 47_000)
    assert s.vencido
    assert s.siguiente_segun_ultimo == 40_000
    assert s.paquete["id_servicio"] == "SRV-FJI"


def test_etna_y_188888_vencido_olimpo_por_ciclo():
    s = servicio_sugerido(SERVICIOS, servicio("SRV-ETN", 40_061), 188_888)
    assert s.vencido
    assert s.escalon == 190_000 and s.escalon_en_ciclo == 30_000
    assert s.paso_por_ciclo
    assert s.paquete["id_servicio"] == "SRV-OLM"


def test_olimpo_en_segundo_ciclo():
    # Olimpo hecho a 190,200 km es el escalón 190,000: el siguiente es 200,000 (Etna)
    s = servicio_sugerido(SERVICIOS, servicio("SRV-OLM", 190_200), 195_000)
    assert not s.vencido
    assert s.siguiente_segun_ultimo == 200_000
    assert s.paquete["id_servicio"] == "SRV-ETN"


def test_al_corriente():
    s = servicio_sugerido(SERVICIOS, servicio("SRV-ETN", 40_000), 45_000)
    assert not s.vencido
    assert s.paquete["id_servicio"] == "SRV-FJI"


def test_everest_reinicia_en_arayat():
    s = servicio_sugerido(SERVICIOS, servicio("SRV-EVR", 160_300), 162_000)
    assert s.escalon == 170_000
    assert s.paquete["id_servicio"] == "SRV-ARY"


def test_auto_sin_historial():
    s = servicio_sugerido(SERVICIOS, None, 23_500)
    assert not s.vencido
    assert s.paquete["id_servicio"] == "SRV-OLM"


def test_sin_km_no_se_calcula():
    assert servicio_sugerido(SERVICIOS, None, None) is None


def test_servicio_fuera_del_catalogo_lanza_valueerror():
    # La app captura este error para mostrar un aviso en la ficha en lugar de un traceback
    with pytest.raises(ValueError, match="SRV-XXX"):
        servicio_sugerido(SERVICIOS, servicio("SRV-XXX", 30_000), 35_000)


def test_km_actual_es_el_del_registro_mas_reciente():
    filas = pd.DataFrame(
        [
            servicio("SRV-ARY", 10_000, "2024-01-01"),
            {**servicio("SRV-VSB", 19_000, "2024-06-01"), "tipo_registro": "CITA"},
        ]
    )
    assert km_actual(filas) == (19_000, "registrado", None)
    assert km_actual(filas, 21_000)[0:2] == (21_000, "reportado")
    km, origen, aviso = km_actual(filas, 5_000)
    assert (km, origen) == (19_000, "registrado") and aviso
    assert ultimo_servicio(filas)["id_servicio"] == "SRV-ARY"


def test_bloques_de_cita():
    bloques = bloques_de_cita()
    assert bloques[0] == "08:00" and bloques[-1] == "16:30"
    assert len(bloques) == 16
    for hora in ("14:00", "14:30", "17:00", "19:00", "08:15"):
        assert not es_hora_valida(hora)
    assert es_hora_valida("13:30") and es_hora_valida("15:00")


HOY = date(2026, 11, 20)


def test_registros_con_fecha_futura_no_cuentan_para_km_ni_ultimo_servicio():
    filas = pd.DataFrame(
        [
            servicio("SRV-ARY", 10_000, "2026-05-01"),
            servicio("SRV-VSB", 99_000, "2027-01-15"),  # error de captura: servicio "ya hecho" en el futuro
        ]
    )
    futuros = registros_con_fecha_futura(filas, HOY)
    assert list(futuros["id_servicio"]) == ["SRV-VSB"]
    assert km_actual(filas, hoy=HOY) == (10_000, "registrado", None)
    assert ultimo_servicio(filas, HOY)["id_servicio"] == "SRV-ARY"
    assert registro_km(filas, HOY)["kilometraje"] == 10_000


def test_cita_programada_futura_si_es_valida():
    cita = {**servicio("SRV-VSB", 20_000, "2026-11-10"), "tipo_registro": "CITA",
            "fecha_servicio": "", "fecha_cita": "2026-12-05"}
    filas = pd.DataFrame([cita])
    assert registros_con_fecha_futura(filas, HOY).empty  # la fecha_cita futura está permitida
    assert km_actual(filas, hoy=HOY)[0] == 20_000


def test_todo_futuro_equivale_a_no_tener_registros():
    filas = pd.DataFrame([servicio("SRV-ARY", 10_000, "2027-01-01")])
    assert km_actual(filas, hoy=HOY) == (None, None, None)
    assert ultimo_servicio(filas, HOY) is None


def test_kilometraje_vacio_se_explica(tmp_path):
    for archivo in ("clientes", "automoviles", "modelos", "servicios", "historial", "asesores", "precios_servicios"):
        (tmp_path / f"{archivo}.csv").write_bytes((CARPETA / f"{archivo}.csv").read_bytes())
    historial = (tmp_path / "historial.csv").read_text(encoding="utf-8").splitlines()
    columnas = historial[0].split(",")
    # Se vacía el kilometraje de la primera fila sin comas dentro de comillas
    fila = next(l for l in historial[1:] if '"' not in l)
    celdas = fila.split(",")
    celdas[columnas.index("kilometraje")] = ""
    historial[historial.index(fila)] = ",".join(celdas)
    (tmp_path / "historial.csv").write_text("\n".join(historial) + "\n", encoding="utf-8")
    with pytest.raises(DatosInvalidos, match=celdas[0]):
        leer_tablas(tmp_path)


# ---------- botones + y − del kilometraje ----------

@pytest.mark.parametrize("valor, delta, minimo, esperado", [
    (50_000, 100, 47_001, 50_100),
    (50_000, -100, 47_001, 49_900),
    (47_050, -100, 47_001, 47_001),       # el − no baja del mínimo
    (47_000, 100, 47_001, 47_100),        # abre con el registrado: el primer + ya es válido
    (None, 100, 47_001, 47_100),
    (None, 100, 1, 100),                  # auto nuevo
    (config.KILOMETRAJE_MAXIMO, 100, 1, config.KILOMETRAJE_MAXIMO),
])
def test_ajustar_km(valor, delta, minimo, esperado):
    assert ajustar_km(valor, delta, minimo) == esperado


def test_el_minimo_es_uno_mas_que_el_registrado():
    assert km_minimo(47_000) == 47_001 and km_minimo(None) == 0
