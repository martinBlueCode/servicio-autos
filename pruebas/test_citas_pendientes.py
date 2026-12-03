"""Pruebas de la lista «Citas pendientes»: citas PROGRAMADA que todavía no vencen, de la más próxima a la más lejana."""

from datetime import datetime

import pandas as pd

import citas
import datos

HISTORIAL = datos.leer_tablas()["historial"]


def historial_de(*filas):
    """Historial mínimo; cada fila es (id, tipo, estado, fecha_cita, hora_cita)."""
    columnas = ["id_historial", "tipo_registro", "estado_cita", "fecha_cita", "hora_cita"]
    return pd.DataFrame(filas, columns=columnas).astype(object)


def ids(df):
    return list(df["id_historial"])


# ---------- contra los datos reales ----------

def test_por_atender_y_sin_atender_se_reparten_las_programadas_sin_repetir():
    programadas = set(HISTORIAL.loc[(HISTORIAL["tipo_registro"] == "CITA")
                                    & (HISTORIAL["estado_cita"] == "PROGRAMADA"), "id_historial"])
    for ahora in (datetime(2026, 11, 24, 9, 0), datetime(2026, 12, 1, 12, 0), datetime(2027, 6, 1, 8, 0),
                  datetime(2020, 1, 1)):
        vigentes = set(ids(citas.citas_por_atender(HISTORIAL, ahora)))
        vencidas = set(ids(citas.citas_sin_atender(HISTORIAL, ahora)))
        ilegibles = set(ids(citas.citas_ilegibles(HISTORIAL)))
        assert vigentes | vencidas | ilegibles == programadas
        assert not vigentes & vencidas and not vigentes & ilegibles and not vencidas & ilegibles


def test_van_de_la_mas_proxima_a_la_mas_lejana():
    lista = citas.citas_por_atender(HISTORIAL, datetime(2026, 11, 24, 9, 0))
    assert len(lista) > 0
    momentos = list(zip(lista["fecha_cita"], lista["hora_cita"]))
    assert momentos == sorted(momentos)


def test_solo_hay_programadas_y_ninguna_ya_vencida():
    ahora = datetime(2026, 11, 24, 9, 0)
    lista = citas.citas_por_atender(HISTORIAL, ahora)
    assert (lista["estado_cita"] == "PROGRAMADA").all() and (lista["tipo_registro"] == "CITA").all()
    assert (lista["fecha_cita"] + " " + lista["hora_cita"] >= "2026-11-24 08:30").all()  # 30 min de espera


# ---------- casos concretos ----------

def test_la_cita_sigue_vigente_hasta_30_minutos_despues_de_su_hora():
    h = historial_de(("HS-A", "CITA", "PROGRAMADA", "2026-11-24", "10:00"))
    assert ids(citas.citas_por_atender(h, datetime(2026, 11, 24, 10, 0))) == ["HS-A"]
    assert ids(citas.citas_por_atender(h, datetime(2026, 11, 24, 10, 29))) == ["HS-A"]
    assert citas.citas_por_atender(h, datetime(2026, 11, 24, 10, 30)).empty       # ya cuenta como «sin atender»
    assert ids(citas.citas_sin_atender(h, datetime(2026, 11, 24, 10, 30))) == ["HS-A"]


def test_ordena_por_fecha_y_luego_por_hora_aunque_vengan_desordenadas():
    h = historial_de(
        ("HS-C", "CITA", "PROGRAMADA", "2026-12-02", "08:00"),
        ("HS-B", "CITA", "PROGRAMADA", "2026-11-30", "15:00"),
        ("HS-A", "CITA", "PROGRAMADA", "2026-11-30", "09:30"),
        ("HS-D", "CITA", "PROGRAMADA", "2027-01-15", "08:00"),
    )
    assert ids(citas.citas_por_atender(h, datetime(2026, 11, 24, 9, 0))) == ["HS-A", "HS-B", "HS-C", "HS-D"]


def test_no_incluye_canceladas_cumplidas_no_asistio_ni_servicios_realizados():
    h = historial_de(
        ("HS-A", "CITA", "CANCELADA", "2026-12-01", "09:00"),
        ("HS-B", "CITA", "CUMPLIDA", "2026-12-01", "09:30"),
        ("HS-C", "CITA", "NO_ASISTIO", "2026-12-01", "10:00"),
        ("HS-D", "SERVICIO_REALIZADO", "", "", ""),
        ("HS-E", "CITA", "PROGRAMADA", "2026-12-01", "10:30"),
    )
    assert ids(citas.citas_por_atender(h, datetime(2026, 11, 24, 9, 0))) == ["HS-E"]


def test_fecha_u_hora_ilegible_no_se_ordena_pero_se_avisa():
    h = historial_de(
        ("HS-A", "CITA", "PROGRAMADA", "2026-12-01", "09:00"),
        ("HS-B", "CITA", "PROGRAMADA", "no es fecha", "09:00"),
        ("HS-C", "CITA", "PROGRAMADA", "2026-12-01", "25:99"),
        ("HS-D", "CITA", "PROGRAMADA", "", ""),
    )
    ahora = datetime(2026, 11, 24, 9, 0)
    assert ids(citas.citas_por_atender(h, ahora)) == ["HS-A"]
    assert sorted(ids(citas.citas_ilegibles(h))) == ["HS-B", "HS-C", "HS-D"]


def test_la_lista_conserva_las_de_hoy_aunque_ya_pasaran_de_hora_y_no_las_de_otros_dias():
    h = historial_de(
        ("HS-A", "CITA", "PROGRAMADA", "2026-11-23", "10:00"),   # de ayer, vencida: solo «sin atender»
        ("HS-C", "CITA", "PROGRAMADA", "2026-11-24", "16:00"),   # de hoy, todavía por llegar
        ("HS-B", "CITA", "PROGRAMADA", "2026-11-24", "08:00"),   # de hoy, ya vencida: se queda
        ("HS-D", "CITA", "PROGRAMADA", "2026-11-25", "09:00"),
        ("HS-E", "CITA", "CUMPLIDA", "2026-11-24", "09:00"),     # ya se recibió
        ("HS-F", "CITA", "NO_ASISTIO", "2026-11-24", "09:30"),
    )
    ahora = datetime(2026, 11, 24, 12, 0)
    assert ids(citas.citas_en_lista(h, ahora)) == ["HS-B", "HS-C", "HS-D"]
    assert ids(citas.citas_sin_atender(h, ahora)) == ["HS-A", "HS-B"]
    assert ids(citas.citas_en_lista(h, datetime(2026, 11, 25, 7, 0))) == ["HS-D"]   # al día siguiente ya no


def test_sin_citas_programadas_regresa_vacio():
    h = historial_de(("HS-A", "CITA", "CANCELADA", "2026-12-01", "09:00"))
    assert citas.citas_por_atender(h, datetime(2026, 11, 24)).empty
    assert citas.citas_ilegibles(h).empty
    assert citas.citas_por_atender(h.iloc[0:0], datetime(2026, 11, 24)).empty
