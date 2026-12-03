"""Pruebas de los precios por servicio y clase (precios.py) y de la consistencia de sus CSV."""

from datetime import date, timedelta

import pandas as pd

import datos
import precios
from formato import formato_precio

TABLAS = datos.leer_tablas()
MODELOS, PRECIOS, SERVICIOS = TABLAS["modelos"], TABLAS["precios"], TABLAS["servicios"]


def id_modelo(nombre):
    return MODELOS.loc[MODELOS["modelo"] == nombre, "id_modelo"].iloc[0]


def precio_de(modelo, servicio, fecha):
    return precios.precio_del_servicio(MODELOS, PRECIOS, id_modelo(modelo), servicio, fecha)


# ---------- vigencias ----------

def test_cada_fecha_usa_la_lista_que_rige_ese_dia():
    assert precio_de("EcoSport", "SRV-ARY", date(2026, 11, 24)).monto == 1890
    assert precio_de("EcoSport", "SRV-ARY", date(2025, 6, 1)).monto == 1790


def test_el_dia_que_empieza_la_vigencia_ya_aplica_el_precio_nuevo():
    assert precio_de("EcoSport", "SRV-ARY", date(2026, 1, 1)).monto == 1890
    assert precio_de("EcoSport", "SRV-ARY", date(2025, 12, 31)).monto == 1790


def test_antes_de_la_primera_lista_no_hay_precio():
    primera = date.fromisoformat(PRECIOS["vigente_desde"].min())  # 2025-01-01 en la demostración original
    assert precio_de("EcoSport", "SRV-ARY", primera - timedelta(days=1)) is None
    assert precio_de("EcoSport", "SRV-ARY", primera) is not None


def test_con_varias_vigencias_gana_la_mas_reciente_sin_perder_las_viejas():
    tabla = pd.DataFrame([
        {"id_servicio": "SRV-ARY", "clase_precio": "V6", "precio_mxn": 1000, "vigente_desde": "2024-01-01"},
        {"id_servicio": "SRV-ARY", "clase_precio": "V6", "precio_mxn": 3000, "vigente_desde": "2026-07-01"},
        {"id_servicio": "SRV-ARY", "clase_precio": "V6", "precio_mxn": 2000, "vigente_desde": "2025-01-01"},
    ])
    assert precios.precio_vigente(tabla, "SRV-ARY", "V6", date(2026, 6, 30)) == (2000, "2025-01-01")
    assert precios.precio_vigente(tabla, "SRV-ARY", "V6", date(2026, 7, 1)) == (3000, "2026-07-01")
    assert precios.precio_vigente(tabla, "SRV-ARY", "V6", date(2024, 6, 1)) == (1000, "2024-01-01")


# ---------- clase del modelo ----------

def test_el_precio_cambia_segun_la_clase_del_modelo():
    hoy = date(2026, 11, 24)
    ecosport = precio_de("EcoSport", "SRV-ARY", hoy)
    lobo = precio_de("Lobo", "SRV-ARY", hoy)
    mustang = precio_de("Mustang", "SRV-ARY", hoy)
    electrico = precio_de("Mustang Mach-E", "SRV-ARY", hoy)
    assert (ecosport.clase, lobo.clase, mustang.clase, electrico.clase) == ("ESTANDAR", "V6", "V8", "ELECTRICO")
    assert electrico.monto < ecosport.monto < lobo.monto < mustang.monto


def test_describe_la_clase_con_los_cilindros():
    assert precio_de("Lobo", "SRV-ARY", date(2026, 11, 24)).descripcion_clase == "Clase V6 · 6 cilindros"
    assert precio_de("Mustang Mach-E", "SRV-ARY", date(2026, 11, 24)).descripcion_clase == "Clase Eléctrico"


def test_sin_servicio_modelo_inexistente_o_sin_clase_no_hay_precio():
    hoy = date(2026, 11, 24)
    assert precios.precio_del_servicio(MODELOS, PRECIOS, id_modelo("Lobo"), None, hoy) is None
    assert precios.precio_del_servicio(MODELOS, PRECIOS, "MD-NOEXISTE", "SRV-ARY", hoy) is None
    sin_clase = MODELOS.copy()
    sin_clase["clase_precio"] = ""
    assert precios.precio_del_servicio(sin_clase, PRECIOS, id_modelo("Lobo"), "SRV-ARY", hoy) is None
    assert precios.precio_del_servicio(MODELOS.drop(columns="clase_precio"), PRECIOS,
                                       id_modelo("Lobo"), "SRV-ARY", hoy) is None


# ---------- consistencia de los CSV ----------

def test_todos_los_modelos_tienen_clase_y_cilindros_validos():
    assert set(MODELOS["clase_precio"]) <= set(precios.NOMBRE_CLASE)
    assert MODELOS["cilindros"].isin(["0", "3", "4", "6", "8"]).all()
    # Eléctrico si y solo si no tiene cilindros
    assert ((MODELOS["clase_precio"] == "ELECTRICO") == (MODELOS["cilindros"] == "0")).all()


def test_hay_precio_para_cada_servicio_clase_y_vigencia():
    combinaciones = set(zip(PRECIOS["id_servicio"], PRECIOS["clase_precio"], PRECIOS["vigente_desde"]))
    assert len(combinaciones) == len(PRECIOS), "hay precios duplicados"
    fechas = set(PRECIOS["vigente_desde"])
    esperadas = {(s, c, f) for s in SERVICIOS["id_servicio"] for c in precios.NOMBRE_CLASE for f in fechas}
    assert combinaciones == esperadas


def test_los_ids_de_precios_existen_en_servicios_y_los_precios_son_positivos():
    assert set(PRECIOS["id_servicio"]) <= set(SERVICIOS["id_servicio"])
    assert (PRECIOS["precio_mxn"] > 0).all()


def test_un_modelo_cualquiera_tiene_precio_de_cada_servicio_hoy():
    for _, modelo in MODELOS.iterrows():
        for id_servicio in SERVICIOS["id_servicio"]:
            assert precios.precio_del_servicio(
                MODELOS, PRECIOS, modelo["id_modelo"], id_servicio, date(2026, 11, 24)) is not None


def test_formato_precio():
    assert formato_precio(1890) == "$1,890 MXN"
    assert formato_precio(12990) == "$12,990 MXN"
