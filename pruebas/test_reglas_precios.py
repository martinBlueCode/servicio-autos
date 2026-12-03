"""Precio vigente de un paquete: según el servicio, la clase del modelo y la fecha. Nunca se calcula.

Todo sobre una copia de datos_demo/ en una carpeta temporal. No fija montos ni fechas de las listas: los lee
de la copia o los agrega a ella.
"""

import shutil
from datetime import date, timedelta

import pandas as pd
import pytest

import config
import datos
import precios

FECHA_LEJANA = date(2040, 3, 5)  # posterior a cualquier lista de la copia


@pytest.fixture
def copia(tmp_path):
    """Copia de datos_demo/ en una carpeta temporal."""
    destino = tmp_path / "datos"
    shutil.copytree(config.CARPETA_DEMO, destino)
    return destino


def leer(carpeta, archivo):
    return pd.read_csv(carpeta / archivo, dtype=str, keep_default_na=False, encoding="utf-8")


def guardar(tabla, carpeta, archivo):
    """Escribe en la copia temporal (nunca en datos/ ni en datos_demo/)."""
    tabla.to_csv(carpeta / archivo, index=False, lineterminator="\n", encoding="utf-8")


def vigencias(t):
    return sorted(date.fromisoformat(f) for f in set(t["precios"]["vigente_desde"]))


def un_modelo_por_clase(t):
    """{clase: id_modelo} con un modelo de cada una de las clases."""
    por_clase = t["modelos"].drop_duplicates("clase_precio").set_index("clase_precio")["id_modelo"].to_dict()
    assert set(por_clase) == {"COMPACTO", "ESTANDAR", "V6", "V8", "ELECTRICO"}
    return por_clase


def precio(t, id_modelo, id_servicio, fecha):
    return precios.precio_del_servicio(t["modelos"], t["precios"], id_modelo, id_servicio, fecha)


def segun_la_lista(t, id_servicio, clase, fecha):
    """(monto, vigente_desde) buscado a mano en las filas de la lista, sin usar precios.py; None si no hay."""
    candidatas = [
        (date.fromisoformat(f["vigente_desde"]), int(f["precio_mxn"]))
        for f in t["precios"].to_dict("records")
        if f["id_servicio"] == id_servicio and f["clase_precio"] == clase
        and date.fromisoformat(f["vigente_desde"]) <= fecha
    ]
    if not candidatas:
        return None
    desde, monto = max(candidatas)
    return monto, desde.isoformat()


def obtenido(resultado):
    return None if resultado is None else (resultado.monto, resultado.vigente_desde)


# ------------------------------------------------------------------ vigencia

def test_cada_servicio_y_clase_toma_la_lista_mas_reciente_que_no_pasa_de_la_fecha(copia):
    t = datos.leer_tablas(copia)
    fechas = sorted({v + timedelta(days=d) for v in vigencias(t) for d in (-1, 0, 1, 180)} | {FECHA_LEJANA})
    diferencias = []
    for clase, id_modelo in un_modelo_por_clase(t).items():
        for id_servicio in t["servicios"]["id_servicio"]:
            for fecha in fechas:
                real = obtenido(precio(t, id_modelo, id_servicio, fecha))
                esperado = segun_la_lista(t, id_servicio, clase, fecha)
                if real != esperado:
                    diferencias.append((id_servicio, clase, fecha, esperado, real))
    assert diferencias == []


def test_el_dia_del_cambio_rige_el_precio_nuevo_y_el_dia_anterior_el_viejo(copia):
    t = datos.leer_tablas(copia)
    listas = vigencias(t)
    assert len(listas) >= 2, "la copia de demostración trae al menos dos listas"
    for anterior, nueva in zip(listas, listas[1:]):
        for id_modelo in un_modelo_por_clase(t).values():
            for id_servicio in t["servicios"]["id_servicio"]:
                assert precio(t, id_modelo, id_servicio, nueva).vigente_desde == nueva.isoformat()
                assert precio(t, id_modelo, id_servicio, nueva - timedelta(days=1)).vigente_desde == anterior.isoformat()


@pytest.mark.parametrize("dias_antes", [1, 30, 3650])
def test_antes_de_la_primera_lista_ningun_servicio_de_ninguna_clase_tiene_precio(copia, dias_antes):
    t = datos.leer_tablas(copia)
    fecha = vigencias(t)[0] - timedelta(days=dias_antes)
    for id_modelo in un_modelo_por_clase(t).values():
        for id_servicio in t["servicios"]["id_servicio"]:
            assert precio(t, id_modelo, id_servicio, fecha) is None


def test_el_primer_dia_de_la_primera_lista_ya_hay_precio_para_todo(copia):
    t = datos.leer_tablas(copia)
    primera = vigencias(t)[0]
    for id_modelo in un_modelo_por_clase(t).values():
        for id_servicio in t["servicios"]["id_servicio"]:
            assert precio(t, id_modelo, id_servicio, primera).vigente_desde == primera.isoformat()


def test_una_lista_nueva_rige_desde_su_fecha_sin_cambiar_los_precios_anteriores(copia):
    t = datos.leer_tablas(copia)
    id_modelo = un_modelo_por_clase(t)["V6"]
    id_servicio = t["servicios"].iloc[0]["id_servicio"]
    cambio = date(2040, 7, 1)
    vigente = precio(t, id_modelo, id_servicio, cambio - timedelta(days=1))

    filas = leer(copia, "precios_servicios.csv")
    nueva = {"id_servicio": id_servicio, "clase_precio": "V6", "precio_mxn": "77777", "vigente_desde": cambio.isoformat()}
    guardar(pd.concat([filas, pd.DataFrame([nueva])]), copia, "precios_servicios.csv")
    t = datos.leer_tablas(copia)

    assert precio(t, id_modelo, id_servicio, cambio - timedelta(days=1)) == vigente
    assert obtenido(precio(t, id_modelo, id_servicio, cambio)) == (77_777, cambio.isoformat())
    assert obtenido(precio(t, id_modelo, id_servicio, cambio + timedelta(days=400))) == (77_777, cambio.isoformat())


def test_manda_la_fecha_de_vigencia_y_no_el_orden_de_las_filas(copia):
    t = datos.leer_tablas(copia)
    id_modelo = un_modelo_por_clase(t)["ESTANDAR"]
    id_servicio = t["servicios"].iloc[0]["id_servicio"]
    agregadas = pd.DataFrame([
        {"id_servicio": id_servicio, "clase_precio": "ESTANDAR", "precio_mxn": monto, "vigente_desde": desde}
        for monto, desde in [("55555", "2035-01-01"), ("33333", "2033-01-01"), ("44444", "2034-01-01")]
    ])
    filas = leer(copia, "precios_servicios.csv")
    # las filas nuevas, desordenadas, quedan antes de las originales y estas al revés
    guardar(pd.concat([agregadas, filas.iloc[::-1]]), copia, "precios_servicios.csv")
    t = datos.leer_tablas(copia)
    assert precio(t, id_modelo, id_servicio, date(2033, 6, 1)).monto == 33_333
    assert precio(t, id_modelo, id_servicio, date(2034, 6, 1)).monto == 44_444
    assert precio(t, id_modelo, id_servicio, date(2035, 1, 1)).monto == 55_555
    assert precio(t, id_modelo, id_servicio, date(2034, 12, 31)).monto == 44_444


# ------------------------------------------------------------------ clase del modelo

def test_el_precio_sigue_a_la_clase_que_tenga_el_modelo_en_el_catalogo(copia):
    t = datos.leer_tablas(copia)
    por_clase = un_modelo_por_clase(t)
    id_modelo = por_clase["ESTANDAR"]
    id_servicio = t["servicios"].iloc[0]["id_servicio"]
    modelos = leer(copia, "modelos.csv")
    modelos.loc[modelos["id_modelo"] == id_modelo, ["clase_precio", "cilindros"]] = ["V8", "8"]
    guardar(modelos, copia, "modelos.csv")
    t = datos.leer_tablas(copia)
    resultado = precio(t, id_modelo, id_servicio, FECHA_LEJANA)
    assert resultado.clase == "V8" and resultado.cilindros == 8
    assert obtenido(resultado) == segun_la_lista(t, id_servicio, "V8", FECHA_LEJANA)


# ------------------------------------------------------------------ nunca se calcula

def test_se_muestra_el_monto_de_la_lista_tal_cual_aunque_no_siga_los_factores(copia):
    t = datos.leer_tablas(copia)
    por_clase = un_modelo_por_clase(t)
    id_servicio = t["servicios"].iloc[0]["id_servicio"]
    otras = {c: precio(t, m, id_servicio, FECHA_LEJANA) for c, m in por_clase.items() if c != "V6"}
    desde = precio(t, por_clase["V6"], id_servicio, FECHA_LEJANA).vigente_desde

    filas = leer(copia, "precios_servicios.csv")
    cual = ((filas["id_servicio"] == id_servicio) & (filas["clase_precio"] == "V6")
            & (filas["vigente_desde"] == desde))
    filas.loc[cual, "precio_mxn"] = "13"
    guardar(filas, copia, "precios_servicios.csv")
    t = datos.leer_tablas(copia)

    assert precio(t, por_clase["V6"], id_servicio, FECHA_LEJANA).monto == 13
    for clase, antes in otras.items():
        assert precio(t, por_clase[clase], id_servicio, FECHA_LEJANA) == antes


@pytest.mark.parametrize("clase", ["COMPACTO", "ESTANDAR", "V6", "V8", "ELECTRICO"])
def test_sin_filas_para_la_clase_no_se_calcula_el_precio_a_partir_de_otra(copia, clase):
    t = datos.leer_tablas(copia)
    por_clase = un_modelo_por_clase(t)
    id_servicio = t["servicios"].iloc[0]["id_servicio"]
    filas = leer(copia, "precios_servicios.csv")
    guardar(filas[~((filas["id_servicio"] == id_servicio) & (filas["clase_precio"] == clase))],
            copia, "precios_servicios.csv")
    t = datos.leer_tablas(copia)
    assert precio(t, por_clase[clase], id_servicio, FECHA_LEJANA) is None
    for otra, id_modelo in por_clase.items():
        if otra != clase:
            assert precio(t, id_modelo, id_servicio, FECHA_LEJANA) is not None


def test_sin_filas_para_el_servicio_no_se_usa_el_precio_de_otro_servicio(copia):
    t = datos.leer_tablas(copia)
    sin_precio, con_precio = list(t["servicios"]["id_servicio"])[:2]
    filas = leer(copia, "precios_servicios.csv")
    guardar(filas[filas["id_servicio"] != sin_precio], copia, "precios_servicios.csv")
    t = datos.leer_tablas(copia)
    for id_modelo in un_modelo_por_clase(t).values():
        assert precio(t, id_modelo, sin_precio, FECHA_LEJANA) is None
        assert precio(t, id_modelo, con_precio, FECHA_LEJANA) is not None


def test_si_la_lista_nueva_no_trae_esa_clase_sigue_rigiendo_su_ultimo_precio(copia):
    t = datos.leer_tablas(copia)
    anterior, ultima = vigencias(t)[-2:]
    id_modelo = un_modelo_por_clase(t)["V8"]
    id_servicio = t["servicios"].iloc[0]["id_servicio"]
    filas = leer(copia, "precios_servicios.csv")
    quitar = ((filas["id_servicio"] == id_servicio) & (filas["clase_precio"] == "V8")
              & (filas["vigente_desde"] == ultima.isoformat()))
    guardar(filas[~quitar], copia, "precios_servicios.csv")
    t = datos.leer_tablas(copia)
    resultado = precio(t, id_modelo, id_servicio, FECHA_LEJANA)
    assert resultado.vigente_desde == anterior.isoformat()
    assert obtenido(resultado) == segun_la_lista(t, id_servicio, "V8", FECHA_LEJANA)


@pytest.mark.parametrize("clase", ["", "V10", "v6"])
def test_un_modelo_con_la_clase_vacia_o_desconocida_no_tiene_precio(copia, clase):
    t = datos.leer_tablas(copia)
    id_modelo = un_modelo_por_clase(t)["V6"]
    modelos = leer(copia, "modelos.csv")
    modelos.loc[modelos["id_modelo"] == id_modelo, "clase_precio"] = clase
    guardar(modelos, copia, "modelos.csv")
    t = datos.leer_tablas(copia)
    for id_servicio in t["servicios"]["id_servicio"]:
        assert precio(t, id_modelo, id_servicio, FECHA_LEJANA) is None
