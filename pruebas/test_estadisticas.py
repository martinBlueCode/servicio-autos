"""Pruebas de las estadísticas (estadisticas.py): se cuentan aparte, directo de los CSV, para no repetir la lógica."""

from datetime import date
from types import SimpleNamespace

import pandas as pd

import datos
import estadisticas as E
import precios

HOY = date(2026, 11, 24)
T = datos.leer_tablas()
SERVICIOS = E.servicios_realizados(T, HOY)
HIST = T["historial"]


def tablas_chicas(servicios=(), citas=(), autos=(("AUT-1", "MD-1"),), clase="V6", lista_precios=None):
    """Tablas mínimas para probar casos concretos. servicios: (fecha, id_servicio, id_asesor, id_auto)."""
    columnas = ["id_historial", "id_automovil", "id_servicio", "tipo_registro", "fecha_servicio", "fecha_cita",
                "estado_cita", "id_asesor"]
    filas = [
        {"id_historial": f"HS-S{i}", "id_automovil": auto, "id_servicio": srv, "tipo_registro": "SERVICIO_REALIZADO",
         "fecha_servicio": fecha, "fecha_cita": "", "estado_cita": "", "id_asesor": asesor}
        for i, (fecha, srv, asesor, auto) in enumerate(servicios)
    ] + [
        {"id_historial": f"HS-C{i}", "id_automovil": "AUT-1", "id_servicio": "SRV-ARY", "tipo_registro": "CITA",
         "fecha_servicio": "", "fecha_cita": fecha, "estado_cita": estado, "id_asesor": "AS-1"}
        for i, (fecha, estado) in enumerate(citas)
    ]
    if lista_precios is None:
        lista_precios = [("SRV-ARY", clase, 1000, "2025-01-01"), ("SRV-ARY", clase, 1200, "2026-06-01")]
    return {
        "historial": pd.DataFrame(filas, columns=columnas).astype(object),
        "automoviles": pd.DataFrame(list(autos), columns=["id_automovil", "id_modelo"]).astype(object),
        "modelos": pd.DataFrame([{"id_modelo": "MD-1", "clase_precio": clase}]).astype(object),
        "precios": pd.DataFrame(lista_precios, columns=["id_servicio", "clase_precio", "precio_mxn",
                                                        "vigente_desde"]).astype({"precio_mxn": "int64"}),
        "asesores": pd.DataFrame([
            {"id_asesor": "AS-1", "nombre": "Ana", "apellido_paterno": "Lara"},
            {"id_asesor": "AS-2", "nombre": "Beto", "apellido_paterno": "Soto"},
        ]).astype(object),
    }


# ---------- servicios y precios contra los CSV reales ----------

def test_cuenta_los_mismos_servicios_que_el_csv():
    esperados = ((HIST["tipo_registro"] == "SERVICIO_REALIZADO") & (HIST["fecha_servicio"] <= HOY.isoformat())).sum()
    assert len(SERVICIOS) == esperados


def test_autos_por_anio_coinciden_con_el_csv():
    for anio in (2024, 2025, 2026):
        esperado = ((HIST["tipo_registro"] == "SERVICIO_REALIZADO") & (HIST["fecha_servicio"].str[:4] == str(anio))
                    & (HIST["fecha_servicio"] <= HOY.isoformat())).sum()
        assert E.total_autos(SERVICIOS, anio) == esperado


def test_el_precio_de_cada_servicio_es_el_mismo_que_da_precios_py():
    """El cálculo en bloque (merge_asof) tiene que coincidir con precio_del_servicio, que es la regla de la ficha."""
    por_auto = dict(zip(T["automoviles"]["id_automovil"], T["automoviles"]["id_modelo"]))
    for _, s in SERVICIOS.iterrows():
        esperado = precios.precio_del_servicio(
            T["modelos"], T["precios"], por_auto[s["id_automovil"]], s["id_servicio"], s["fecha"].date())
        if esperado is None:
            assert pd.isna(s["precio"])
        else:
            assert s["precio"] == esperado.monto


def test_antes_de_la_primera_lista_no_hay_precio_y_desde_entonces_si():
    # La primera lista depende de los datos (2025 en la demostración original; el año del primer servicio
    # después de «Resetear datos»), así que se toma de precios_servicios.csv
    primera = pd.Timestamp(T["precios"]["vigente_desde"].min())
    assert SERVICIOS.loc[SERVICIOS["fecha"] < primera, "precio"].isna().all()
    assert SERVICIOS.loc[SERVICIOS["fecha"] >= primera, "precio"].notna().all()
    anterior = primera.year - 1
    assert not E.hay_precios(SERVICIOS, anterior)
    assert E.total_ventas(SERVICIOS, anterior) == 0
    assert E.servicios_sin_precio(SERVICIOS, anterior) == E.total_autos(SERVICIOS, anterior)
    assert E.servicios_sin_precio(SERVICIOS, HOY.year) == 0 or primera.year > HOY.year


# ---------- los totales cuadran entre sí ----------

def test_meses_asesores_y_total_suman_lo_mismo():
    for anio in (2025, 2026):
        autos = E.autos_por_mes(SERVICIOS, anio, HOY)["autos"].sum()
        ventas = E.ventas_por_mes(SERVICIOS, anio, HOY)["ventas"].sum()
        asesores = E.por_asesor(SERVICIOS, T["asesores"], anio)
        assert autos == E.total_autos(SERVICIOS, anio) == asesores["autos"].sum()
        assert ventas == E.total_ventas(SERVICIOS, anio) == asesores["ventas"].sum()


def test_por_asesor_va_de_mas_a_menos_autos_e_incluye_a_todos():
    df = E.por_asesor(SERVICIOS, T["asesores"], 2026)
    assert set(df["id_asesor"]) == set(T["asesores"]["id_asesor"])
    assert list(df["autos"]) == sorted(df["autos"], reverse=True)


# ---------- estado de los clientes ----------

def test_los_autos_se_reparten_sin_perder_ninguno():
    import recuperar
    lista = recuperar.clientes_a_recuperar(T, HOY)
    estado = E.estado_de_autos(T, SERVICIOS, lista)
    assert sum(estado.values()) == len(T["automoviles"])
    por_recuperar, perdidos = recuperar.separar(lista)
    assert (estado["por_recuperar"], estado["perdidos"]) == (len(por_recuperar), len(perdidos))
    con_servicio = T["automoviles"]["id_automovil"].isin(SERVICIOS["id_automovil"]).sum()
    assert estado["sin_visitas"] == len(T["automoviles"]) - con_servicio


def test_estado_con_tablas_chicas():
    t = tablas_chicas(
        servicios=[("2026-01-10", "SRV-ARY", "AS-1", "AUT-1"), ("2026-02-10", "SRV-ARY", "AS-1", "AUT-2"),
                   ("2020-01-10", "SRV-ARY", "AS-1", "AUT-3")],
        autos=(("AUT-1", "MD-1"), ("AUT-2", "MD-1"), ("AUT-3", "MD-1"), ("AUT-4", "MD-1")),
    )
    servicios = E.servicios_realizados(t, HOY)
    lista = [SimpleNamespace(dias_retraso=300), SimpleNamespace(dias_retraso=2000)]  # AUT-2 por recuperar, AUT-3 perdido
    assert E.estado_de_autos(t, servicios, lista) == {"activos": 1, "por_recuperar": 1, "perdidos": 1, "sin_visitas": 1}


# ---------- citas no atendidas ----------

def test_no_asistio_por_mes_coincide_con_el_csv():
    lejano = date(2100, 1, 1)  # para que ningún mes de esos años cuente como «todavía no llega», sin importar la fecha de los datos
    for anio in (2025, 2026, 2027):
        vencidas = E.citas_ya_vencidas(T, anio)
        esperado = ((HIST["tipo_registro"] == "CITA") & (HIST["estado_cita"] == "NO_ASISTIO")
                    & (HIST["fecha_cita"].str[:4] == str(anio))).sum()
        assert E.no_asistio_por_mes(vencidas, anio, lejano)["no_asistio"].sum() == esperado
        assert E.resumen_no_asistio(vencidas)[0] == esperado


def test_porcentaje_de_no_asistio_ignora_canceladas_y_programadas():
    t = tablas_chicas(citas=[("2026-03-01", "CUMPLIDA"), ("2026-03-02", "CUMPLIDA"), ("2026-03-03", "CUMPLIDA"),
                             ("2026-03-04", "NO_ASISTIO"), ("2026-03-05", "CANCELADA"), ("2026-12-05", "PROGRAMADA")])
    vencidas = E.citas_ya_vencidas(t, 2026)
    assert E.resumen_no_asistio(vencidas) == (1, 4, 25.0)


def test_sin_citas_el_porcentaje_es_cero():
    assert E.resumen_no_asistio(E.citas_ya_vencidas(tablas_chicas(), 2026)) == (0, 0, 0.0)


# ---------- casos concretos ----------

def test_un_cambio_de_precios_no_toca_los_servicios_anteriores():
    t = tablas_chicas(servicios=[("2025-06-01", "SRV-ARY", "AS-1", "AUT-1"), ("2026-06-01", "SRV-ARY", "AS-1", "AUT-1")])
    s = E.servicios_realizados(t, HOY)
    assert list(s["precio"]) == [1000, 1200]


def test_modelo_sin_clase_no_suma_pero_se_cuenta():
    t = tablas_chicas(servicios=[("2026-02-01", "SRV-ARY", "AS-1", "AUT-1")], clase="",
                      lista_precios=[("SRV-ARY", "V6", 1000, "2025-01-01")])
    s = E.servicios_realizados(t, HOY)
    assert E.total_autos(s, 2026) == 1 and E.total_ventas(s, 2026) == 0 and E.servicios_sin_precio(s, 2026) == 1


def test_servicios_futuros_no_cuentan():
    t = tablas_chicas(servicios=[("2026-11-24", "SRV-ARY", "AS-1", "AUT-1"), ("2026-11-25", "SRV-ARY", "AS-1", "AUT-1")])
    assert len(E.servicios_realizados(t, HOY)) == 1


def test_meses_que_todavia_no_llegan_quedan_vacios():
    t = tablas_chicas(servicios=[("2026-02-01", "SRV-ARY", "AS-1", "AUT-1")])
    s = E.servicios_realizados(t, HOY)
    meses = E.autos_por_mes(s, 2026, HOY)
    assert list(meses["mes_corto"])[:3] == ["Ene", "Feb", "Mar"]
    assert meses.loc[meses["mes"] == 2, "autos"].iloc[0] == 1
    assert meses.loc[meses["mes"] == 3, "autos"].iloc[0] == 0          # marzo ya pasó: cero
    assert meses.loc[meses["mes"] == 12, "autos"].isna().iloc[0]        # diciembre todavía no
    assert E.autos_por_mes(s, 2025, HOY)["autos"].notna().all()         # un año pasado trae los 12 meses
    assert E.autos_por_mes(s, 2027, HOY)["autos"].isna().all()          # un año futuro, ninguno


def test_asesor_sin_servicios_sale_con_cero_y_uno_desconocido_no_se_pierde():
    t = tablas_chicas(servicios=[("2026-02-01", "SRV-ARY", "AS-1", "AUT-1"), ("2026-02-02", "SRV-ARY", "AS-9", "AUT-1")])
    s = E.servicios_realizados(t, HOY)
    df = E.por_asesor(s, t["asesores"], 2026).set_index("id_asesor")
    assert df.loc["AS-2", "autos"] == 0 and df.loc["AS-1", "autos"] == 1 and df.loc["AS-9", "autos"] == 1
    assert df["ventas"].sum() == 2000


def test_los_anios_incluyen_el_de_hoy_aunque_no_tenga_servicios():
    t = tablas_chicas(servicios=[("2020-02-01", "SRV-ARY", "AS-1", "AUT-1")])
    assert E.anios(E.servicios_realizados(t, HOY), HOY) == [2026, 2020]


# ---------- servicios por paquete (gráfica de montaña) ----------

def test_servicios_por_paquete_suman_el_total_del_anio_y_van_por_kilometraje():
    for anio in (2025, 2026):
        df = E.servicios_por_paquete(SERVICIOS, T["servicios"], anio)
        assert len(df) == len(T["servicios"]) == 16
        assert list(df["km"]) == sorted(df["km"])
        assert list(df["posicion"]) == list(range(16))
        assert df["servicios"].sum() == E.total_autos(SERVICIOS, anio)  # todos los ids están en el catálogo


def test_servicios_por_paquete_incluye_paquetes_en_cero_y_cuenta_cada_uno():
    t = tablas_chicas(servicios=[("2026-02-01", "SRV-ARY", "AS-1", "AUT-1"), ("2026-03-01", "SRV-ARY", "AS-1", "AUT-1"),
                                 ("2026-04-01", "SRV-VSB", "AS-1", "AUT-1"), ("2025-04-01", "SRV-VSB", "AS-1", "AUT-1")])
    catalogo = pd.DataFrame([{"id_servicio": "SRV-VSB", "montana": "Vesubio", "kilometraje_servicio": "20000"},
                             {"id_servicio": "SRV-ARY", "montana": "Arayat", "kilometraje_servicio": "10000"},
                             {"id_servicio": "SRV-OLM", "montana": "Olimpo", "kilometraje_servicio": "30000"}])
    df = E.servicios_por_paquete(E.servicios_realizados(t, HOY), catalogo, 2026)
    assert list(df["montana"]) == ["Arayat", "Vesubio", "Olimpo"]
    assert list(df["servicios"]) == [2, 1, 0]
