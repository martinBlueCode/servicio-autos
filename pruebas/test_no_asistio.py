"""Pruebas de marcar NO_ASISTIO a las citas sin atender. Siempre sobre copias temporales de los CSV."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pandas as pd
import pytest

import citas
import config
import datos

FUTURO = datetime(2027, 6, 1, 12, 0)  # todas las citas de los datos ya vencieron


def _bytes(carpeta):
    return (carpeta / "historial.csv").read_bytes()


def _historial(*filas_):
    """Historial mínimo en memoria: (id, fecha, hora, estado) y, opcional, el tipo de registro."""
    return pd.DataFrame([
        {"id_historial": i, "tipo_registro": (resto[0] if resto else "CITA"),
         "fecha_cita": fecha, "hora_cita": hora, "estado_cita": estado}
        for i, fecha, hora, estado, *resto in filas_
    ])


# ------------------------------------------------------------------ cuáles citas están sin atender

def test_vence_justo_a_los_30_minutos():
    h = _historial(("A", "2026-11-20", "10:30", "PROGRAMADA"))
    assert config.MINUTOS_ESPERA_CLIENTE == 30
    assert citas.citas_sin_atender(h, datetime(2026, 11, 20, 10, 59)).empty
    assert list(citas.citas_sin_atender(h, datetime(2026, 11, 20, 11, 0))["id_historial"]) == ["A"]
    assert list(citas.citas_sin_atender(h, datetime(2026, 11, 20, 18, 0))["id_historial"]) == ["A"]


def test_solo_las_programadas_y_las_citas():
    h = _historial(
        ("A", "2026-11-01", "10:00", "PROGRAMADA"),
        ("B", "2026-11-01", "10:00", "CUMPLIDA"),
        ("C", "2026-11-01", "10:00", "CANCELADA"),
        ("D", "2026-11-01", "10:00", "NO_ASISTIO"),
        ("E", "2026-11-01", "10:00", "PROGRAMADA", "SERVICIO_REALIZADO"),
    )
    assert list(citas.citas_sin_atender(h, FUTURO)["id_historial"]) == ["A"]


def test_citas_futuras_no_aparecen():
    h = _historial(("A", "2026-12-01", "10:00", "PROGRAMADA"))
    assert citas.citas_sin_atender(h, datetime(2026, 11, 20, 18, 0)).empty


def test_fecha_u_hora_ilegible_no_se_incluye():
    h = _historial(("A", "", "10:00", "PROGRAMADA"), ("B", "2026-11-01", "25:99", "PROGRAMADA"),
                   ("C", "2026-11-01", "10:00", "PROGRAMADA"))
    assert list(citas.citas_sin_atender(h, FUTURO)["id_historial"]) == ["C"]


def test_sin_citas_pendientes_regresa_vacio():
    assert citas.citas_sin_atender(_historial(("A", "2026-11-01", "10:00", "CUMPLIDA")), FUTURO).empty


def test_orden_por_fecha_y_hora():
    h = _historial(("B", "2026-11-02", "09:00", "PROGRAMADA"), ("A", "2026-11-01", "16:30", "PROGRAMADA"),
                   ("C", "2026-11-01", "08:00", "PROGRAMADA"))
    assert list(citas.citas_sin_atender(h, FUTURO)["id_historial"]) == ["C", "A", "B"]


# ------------------------------------------------------------------ marcar

def _vencidas(carpeta, ahora=FUTURO):
    return list(citas.citas_sin_atender(datos.leer_tablas(carpeta)["historial"], ahora)["id_historial"])


def test_marca_solo_las_elegidas_y_nada_mas_cambia(carpeta_temporal):
    ids = _vencidas(carpeta_temporal)[:3]
    antes = _bytes(carpeta_temporal).decode("utf-8").split("\n")
    citas.marcar_no_asistio(ids, FUTURO, carpeta_temporal)
    despues = _bytes(carpeta_temporal).decode("utf-8").split("\n")
    assert len(antes) == len(despues)
    distintas = [(a, d) for a, d in zip(antes, despues) if a != d]
    assert len(distintas) == 3
    for anterior, nueva in distintas:
        assert anterior.split(",")[0] in ids
        assert nueva == anterior.replace(",PROGRAMADA,", ",NO_ASISTIO,", 1)
    h = datos.leer_tablas(carpeta_temporal)["historial"]
    assert set(h[h["id_historial"].isin(ids)]["estado_cita"]) == {"NO_ASISTIO"}


def test_no_cambia_otros_csv_ni_formato(carpeta_temporal):
    otros = {n: (carpeta_temporal / n).read_bytes() for n in datos.ARCHIVOS.values() if n != "historial.csv"}
    citas.marcar_no_asistio(_vencidas(carpeta_temporal)[:2], FUTURO, carpeta_temporal)
    assert {n: (carpeta_temporal / n).read_bytes() for n in otros} == otros
    crudo = _bytes(carpeta_temporal)
    assert b"\r" not in crudo and crudo.endswith(b"\n")
    assert not (carpeta_temporal / "historial.csv.tmp").exists()


def test_libera_al_auto_y_al_bloque_del_asesor(carpeta_temporal):
    h = datos.leer_tablas(carpeta_temporal)["historial"]
    cita = h[h["id_historial"] == _vencidas(carpeta_temporal)[0]].iloc[0]
    assert citas.cita_pendiente_del_auto(h, cita["id_automovil"]) is not None
    citas.marcar_no_asistio([cita["id_historial"]], FUTURO, carpeta_temporal)
    h = datos.leer_tablas(carpeta_temporal)["historial"]
    assert citas.cita_pendiente_del_auto(h, cita["id_automovil"]) is None
    fecha = datetime.strptime(cita["fecha_cita"], "%Y-%m-%d").date()
    assert cita["hora_cita"] not in citas.bloques_ocupados(h, cita["id_asesor"], fecha)


def test_una_cita_que_aun_no_vence_se_rechaza_y_no_se_escribe_nada(carpeta_temporal):
    h = datos.leer_tablas(carpeta_temporal)["historial"]
    antes = _bytes(carpeta_temporal)
    ahora = datetime(2026, 11, 20, 9, 0)
    vencidas = _vencidas(carpeta_temporal, ahora)
    futura = h[(h["estado_cita"] == "PROGRAMADA") & ~h["id_historial"].isin(vencidas)].iloc[0]["id_historial"]
    with pytest.raises(citas.ErrorCita, match="ya no están pendientes"):
        citas.marcar_no_asistio([futura], ahora, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


def test_todo_o_nada_si_una_ya_no_aplica(carpeta_temporal):
    ids = _vencidas(carpeta_temporal)[:3]
    citas.cancelar_cita(ids[1], carpeta_temporal)  # otro asesor la canceló un momento antes
    antes = _bytes(carpeta_temporal)
    with pytest.raises(citas.ErrorCita, match=ids[1]):
        citas.marcar_no_asistio(ids, FUTURO, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


def test_segunda_vez_se_rechaza(carpeta_temporal):
    ids = _vencidas(carpeta_temporal)[:2]
    citas.marcar_no_asistio(ids, FUTURO, carpeta_temporal)
    despues = _bytes(carpeta_temporal)
    with pytest.raises(citas.ErrorCita):
        citas.marcar_no_asistio(ids, FUTURO, carpeta_temporal)
    assert _bytes(carpeta_temporal) == despues


def test_lista_vacia_se_rechaza(carpeta_temporal):
    antes = _bytes(carpeta_temporal)
    with pytest.raises(citas.ErrorCita):
        citas.marcar_no_asistio([], FUTURO, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


def test_ocho_hilos_marcan_una_sola_vez(carpeta_temporal):
    ids = _vencidas(carpeta_temporal)[:2]

    def intentar(_):
        try:
            citas.marcar_no_asistio(ids, FUTURO, carpeta_temporal)
            return True
        except citas.ErrorCita:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(intentar, range(8))).count(True) == 1


def test_error_de_escritura_no_cambia_el_archivo(carpeta_temporal, monkeypatch):
    antes = _bytes(carpeta_temporal)

    def falla(origen, destino):
        raise PermissionError("en uso")

    monkeypatch.setattr(datos.os, "replace", falla)
    with pytest.raises(OSError, match="No se cambió nada"):
        citas.marcar_no_asistio(_vencidas(carpeta_temporal)[:2], FUTURO, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes
    assert not (carpeta_temporal / "historial.csv.tmp").exists()


# ------------------------------------------------------------------ cierre automático de días anteriores

def test_solo_se_cierran_las_programadas_de_dias_anteriores():
    h = _historial(
        ("A", "2026-11-23", "16:30", "PROGRAMADA"),
        ("B", "2026-11-24", "15:00", "PROGRAMADA"),
        ("C", "2026-11-25", "08:00", "PROGRAMADA"),   # de hoy, ya vencida: el cliente todavía puede llegar
        ("D", "2026-11-26", "08:00", "PROGRAMADA"),
        ("E", "2026-11-24", "09:00", "CUMPLIDA"),
        ("F", "2026-11-24", "09:30", "CANCELADA"),
        ("G", "2026-11-24", "25:99", "PROGRAMADA"),   # hora ilegible: no se toca
    )
    assert list(citas.citas_de_dias_anteriores(h, datetime(2026, 11, 25, 17, 0))["id_historial"]) == ["A", "B"]


def test_la_de_hoy_cuenta_como_anterior_a_partir_de_la_medianoche():
    h = _historial(("A", "2026-11-24", "16:30", "PROGRAMADA"))
    assert citas.citas_de_dias_anteriores(h, datetime(2026, 11, 24, 23, 59)).empty
    assert list(citas.citas_de_dias_anteriores(h, datetime(2026, 11, 25, 0, 0))["id_historial"]) == ["A"]


def _ultimo_dia_programado(carpeta):
    """(«ahora» al final del día de la última cita programada, ids de las programadas de días previos)."""
    h = datos.leer_tablas(carpeta)["historial"]
    programadas = h[h["estado_cita"] == "PROGRAMADA"]
    ultimo = programadas["fecha_cita"].max()
    previas = set(programadas.loc[programadas["fecha_cita"] < ultimo, "id_historial"])
    return datetime.strptime(ultimo, "%Y-%m-%d").replace(hour=23), previas


def test_el_cierre_cambia_solo_esas_filas_y_la_segunda_vez_no_escribe(carpeta_temporal):
    ahora, esperadas = _ultimo_dia_programado(carpeta_temporal)
    antes = _bytes(carpeta_temporal).decode("utf-8").split("\n")
    marcadas = citas.cerrar_citas_de_dias_anteriores(ahora, carpeta_temporal)
    assert esperadas and set(marcadas["id_historial"]) == esperadas
    despues = _bytes(carpeta_temporal).decode("utf-8").split("\n")
    distintas = [(a, d) for a, d in zip(antes, despues) if a != d]
    assert len(antes) == len(despues) and len(distintas) == len(esperadas)
    for anterior, nueva in distintas:
        assert anterior.split(",")[0] in esperadas
        assert nueva == anterior.replace(",PROGRAMADA,", ",NO_ASISTIO,", 1)
    intacto = _bytes(carpeta_temporal)
    assert citas.cerrar_citas_de_dias_anteriores(ahora, carpeta_temporal).empty
    assert _bytes(carpeta_temporal) == intacto


def test_ocho_hilos_entrando_a_la_vez_cierran_una_sola_vez(carpeta_temporal):
    ahora, esperadas = _ultimo_dia_programado(carpeta_temporal)
    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(pool.map(lambda _: len(citas.cerrar_citas_de_dias_anteriores(ahora, carpeta_temporal)),
                                   range(8)))
    assert sorted(resultados) == [0] * 7 + [len(esperadas)]


def test_si_no_se_puede_escribir_el_cierre_no_cambia_nada(carpeta_temporal, monkeypatch):
    ahora, _ = _ultimo_dia_programado(carpeta_temporal)
    antes = _bytes(carpeta_temporal)

    def falla(origen, destino):
        raise PermissionError("en uso")

    monkeypatch.setattr(datos.os, "replace", falla)
    with pytest.raises(OSError, match="No se cambió nada"):
        citas.cerrar_citas_de_dias_anteriores(ahora, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


# ------------------------------------------------------------------ cambio por lotes en datos.py

def test_lote_con_repetidas_se_rechaza(carpeta_temporal):
    i = _vencidas(carpeta_temporal)[0]
    antes = _bytes(carpeta_temporal)
    with pytest.raises(ValueError):
        datos.cambiar_estados_citas(
            [(i, "PROGRAMADA", "NO_ASISTIO"), (i, "PROGRAMADA", "NO_ASISTIO")], carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


def test_lote_con_una_mala_no_escribe_ninguna(carpeta_temporal):
    i = _vencidas(carpeta_temporal)[0]
    antes = _bytes(carpeta_temporal)
    with pytest.raises(ValueError, match="No se encontró"):
        datos.cambiar_estados_citas(
            [(i, "PROGRAMADA", "NO_ASISTIO"), ("HS-NOEXI", "PROGRAMADA", "NO_ASISTIO")], carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes
