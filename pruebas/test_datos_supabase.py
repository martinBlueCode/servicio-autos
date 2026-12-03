"""Pruebas de la capa de Supabase (datos_supabase.py) sin tocar Supabase.

En lugar de la base real se usa SQLite en memoria con las mismas tablas, columnas y restricciones de unicidad.
Lo propio de PostgreSQL (los nombres de las restricciones al rechazar) se prueba con errores simulados.
"""

import csv
from datetime import date, datetime, time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import sqlalchemy as sa
from sqlalchemy.pool import StaticPool

import citas
import config
import datos
import datos_supabase as ds

RAIZ = Path(__file__).resolve().parent.parent
ENTERAS = {"kilometraje", "kilometraje_servicio", "precio_mxn"}
RESTRICCIONES = [
    "CREATE UNIQUE INDEX u1 ON historial (id_historial)",
    "CREATE UNIQUE INDEX u2 ON historial (id_cita_origen)",
    "CREATE UNIQUE INDEX u3 ON historial (id_asesor, fecha_cita, hora_cita) WHERE estado_cita = 'PROGRAMADA'",
    "CREATE UNIQUE INDEX u4 ON historial (id_automovil) WHERE estado_cita = 'PROGRAMADA'",
    "CREATE UNIQUE INDEX u5 ON clientes (telefono_celular)",
    "CREATE UNIQUE INDEX u6 ON automoviles (placas)",
]
AHORA = datetime(2026, 11, 23, 7, 0)  # lunes antes de abrir
LUNES = AHORA.date()


def _textos_de_los_csv(filas_de_historial=500):
    """Los CSV como texto. El historial va recortado: SQLite limita los valores de una sentencia (PostgreSQL no)."""
    textos = {a: (config.CARPETA_DATOS / a).read_text(encoding="utf-8") for a in datos.ARCHIVOS.values()}
    lineas = textos["historial.csv"].splitlines(keepends=True)
    textos["historial.csv"] = "".join(lineas[:filas_de_historial + 1])
    return textos


def _base_sqlite():
    motor = sa.create_engine("sqlite://", poolclass=StaticPool)
    with motor.begin() as con:
        for tabla, columnas in ds.TABLAS.values():
            definicion = ", ".join(f"{c} {'INTEGER' if c in ENTERAS else 'TEXT'}" for c in columnas)
            con.execute(sa.text(f"CREATE TABLE {tabla} (orden INTEGER PRIMARY KEY AUTOINCREMENT, {definicion})"))
        for restriccion in RESTRICCIONES:
            con.execute(sa.text(restriccion))
    return ds.BaseSupabase(motor)


@pytest.fixture
def base():
    """Una base en memoria cargada con todos los datos de los CSV (que solo se leen)."""
    nueva = _base_sqlite()
    with nueva._motor.begin() as con:
        for nombre, archivo in datos.ARCHIVOS.items():
            with open(config.CARPETA_DATOS / archivo, encoding="utf-8", newline="") as f:
                for fila in csv.DictReader(f):
                    ds._insertar(con, nombre, [fila])
    return nueva


@pytest.fixture
def base_activa(base, monkeypatch):
    """La base en memoria como fuente de la app; además se bloquea cualquier escritura de CSV."""

    def prohibido(*_):
        raise AssertionError("Con la base activa no se escribe ningún CSV.")

    monkeypatch.setattr(datos, "_escribir_historial", prohibido)
    monkeypatch.setattr(datos, "_reemplazar", prohibido)
    monkeypatch.setattr(datos, "_base", base)
    return base


def _fila_historial(tablas, **cambios):
    columnas = ds.TABLAS["historial"][1]
    fila = dict.fromkeys(columnas, "")
    fila.update(
        id_historial="HS-ZZZ01", id_automovil=tablas["automoviles"].iloc[0]["id_automovil"],
        id_servicio=tablas["servicios"].iloc[0]["id_servicio"], tipo_registro="CITA",
        fecha_registro=LUNES.isoformat(), kilometraje="999000", fecha_cita="2031-03-03", hora_cita="09:00",
        telefono_contacto="5500000000", estado_cita="PROGRAMADA",
        id_asesor=tablas["asesores"].iloc[0]["id_asesor"])
    fila.update(cambios)
    return fila


def _auto_sin_cita(tablas):
    h = tablas["historial"]
    con_cita = set(h[h["estado_cita"] == "PROGRAMADA"]["id_automovil"])
    return next(a for a in tablas["automoviles"]["id_automovil"] if a not in con_cita)


# ------------------------------------------------------------------ forma de los datos

def test_las_columnas_son_las_de_los_csv():
    for nombre, archivo in datos.ARCHIVOS.items():
        with open(config.CARPETA_DATOS / archivo, encoding="utf-8", newline="") as f:
            assert list(ds.TABLAS[nombre][1]) == next(csv.reader(f)), archivo


def test_la_base_se_lee_igual_que_los_csv(base):
    de_csv = datos.leer_tablas()
    de_base = base.leer_tablas()
    assert list(de_base) == list(de_csv)
    for nombre in de_csv:
        pd.testing.assert_frame_equal(de_base[nombre], de_csv[nombre])


@pytest.mark.parametrize("valor, texto", [
    (None, ""), (date(2026, 3, 5), "2026-03-05"), (time(8, 30), "08:30"), (6, "6"), ("ÁNGEL", "ÁNGEL")])
def test_los_valores_de_postgres_se_leen_como_en_el_csv(valor, texto):
    assert ds._a_texto(valor) == texto


def test_la_firma_solo_cambia_si_cambian_los_datos(base):
    primera = base.firma_datos()
    assert base.firma_datos() == primera
    base.agregar_fila_historial(_fila_historial(base.leer_tablas()))
    assert base.firma_datos() != primera


# ------------------------------------------------------------------ rechazos en español

def _rechazo(restriccion):
    return SimpleNamespace(orig=SimpleNamespace(diag=SimpleNamespace(constraint_name=restriccion)))


@pytest.mark.parametrize("restriccion", list(ds.MENSAJES_DE_RECHAZO))
def test_cada_restriccion_tiene_su_mensaje(restriccion):
    assert ds.mensaje_de_rechazo(_rechazo(restriccion)) == ds.MENSAJES_DE_RECHAZO[restriccion]


def test_la_cita_doble_del_asesor_se_explica():
    assert "ya tiene una cita" in ds.mensaje_de_rechazo(_rechazo("historial_asesor_sin_doble_cita"))


def test_un_rechazo_desconocido_tiene_mensaje_general():
    assert ds.mensaje_de_rechazo(_rechazo("otra")) == ds.RECHAZO_GENERAL
    assert ds.mensaje_de_rechazo(Exception()) == ds.RECHAZO_GENERAL


def test_los_nombres_de_las_restricciones_propias_estan_en_el_esquema():
    esquema = (RAIZ / "schema.sql").read_text(encoding="utf-8")
    for nombre in ("historial_asesor_sin_doble_cita", "historial_una_cita_programada_por_auto"):
        assert nombre in esquema and nombre in ds.MENSAJES_DE_RECHAZO


# ------------------------------------------------------------------ escrituras: todo o nada

def test_agregar_una_cita(base):
    fila = _fila_historial(base.leer_tablas())
    base.agregar_fila_historial(fila)
    ultima = base.leer_tablas()["historial"].iloc[-1]
    assert ultima["id_historial"] == "HS-ZZZ01" and ultima["fecha_servicio"] == "" and ultima["kilometraje"] == 999000


def test_alta_rechazada_no_deja_nada_a_medias(base):
    antes = base.leer_tablas()
    cliente = dict(antes["clientes"].iloc[0], id_cliente="CL-ZZZZZ", telefono_celular="5600000000")
    auto = dict(antes["automoviles"].iloc[0], id_automovil="AUT-ZZZ", id_cliente="CL-ZZZZZ")  # placas repetidas
    with pytest.raises(ValueError, match="rechazó"):
        base.agregar_alta(cliente, auto, _fila_historial(antes))
    despues = base.leer_tablas()
    for nombre in ("clientes", "automoviles", "historial"):
        pd.testing.assert_frame_equal(despues[nombre], antes[nombre])


def test_cambio_de_estados_es_todo_o_nada(base):
    t = base.leer_tablas()
    base.agregar_fila_historial(_fila_historial(t, id_automovil=_auto_sin_cita(t)))
    h = base.leer_tablas()["historial"]
    cumplida = h[h["estado_cita"] == "CUMPLIDA"].iloc[0]["id_historial"]
    with pytest.raises(ValueError, match=cumplida):
        base.cambiar_estados_citas([("HS-ZZZ01", "PROGRAMADA", "NO_ASISTIO"), (cumplida, "PROGRAMADA", "NO_ASISTIO")])
    pd.testing.assert_frame_equal(base.leer_tablas()["historial"], h)


def test_registrar_servicio_cumple_la_cita_una_sola_vez(base):
    t = base.leer_tablas()
    base.agregar_fila_historial(_fila_historial(t, id_automovil=_auto_sin_cita(t)))
    servicio = _fila_historial(
        t, id_historial="HS-ZZZ02", tipo_registro="SERVICIO_REALIZADO", fecha_cita="", hora_cita="",
        telefono_contacto="", estado_cita="", fecha_servicio=LUNES.isoformat(), id_cita_origen="HS-ZZZ01")
    base.registrar_servicio_y_cumplir_cita(servicio, "HS-ZZZ01")
    h = base.leer_tablas()["historial"]
    assert h[h["id_historial"] == "HS-ZZZ01"].iloc[0]["estado_cita"] == "CUMPLIDA"
    assert h.iloc[-1]["id_historial"] == "HS-ZZZ02"
    with pytest.raises(ValueError):
        base.registrar_servicio_y_cumplir_cita(dict(servicio, id_historial="HS-ZZZ03"), "HS-ZZZ01")
    pd.testing.assert_frame_equal(base.leer_tablas()["historial"], h)


def test_resetear_reemplaza_todo_y_conserva_el_orden(base):
    textos = _textos_de_los_csv()
    base.reemplazar_todo(textos)
    despues = base.leer_tablas()
    de_csv = datos.leer_tablas()
    pd.testing.assert_frame_equal(despues["asesores"], de_csv["asesores"])
    assert list(despues["historial"]["id_historial"]) == list(de_csv["historial"]["id_historial"].iloc[:500])


def test_resetear_incompleto_no_borra_nada(base):
    antes = base.leer_tablas()
    textos = _textos_de_los_csv()
    del textos["clientes.csv"]
    with pytest.raises(OSError):
        base.reemplazar_todo(textos)
    pd.testing.assert_frame_equal(base.leer_tablas()["clientes"], antes["clientes"])


def test_resetear_que_falla_a_la_mitad_deja_los_datos_como_estaban(base):
    antes = base.leer_tablas()
    textos = _textos_de_los_csv()
    lineas = textos["historial.csv"].splitlines(keepends=True)
    textos["historial.csv"] = "".join(lineas + [lineas[-1]])  # un registro repetido: la base lo rechaza
    with pytest.raises(OSError, match="rechazó"):
        base.reemplazar_todo(textos)
    despues = base.leer_tablas()
    for nombre in antes:
        pd.testing.assert_frame_equal(despues[nombre], antes[nombre])


def test_sin_conexion_es_un_error_en_espanol(tmp_path):
    caida = ds.BaseSupabase(sa.create_engine(f"sqlite:///{tmp_path / 'no_existe' / 'x.db'}"))
    with pytest.raises(OSError, match="No se pudo conectar"):
        caida.leer_tablas()
    with pytest.raises(OSError, match="No se guardó nada"):
        caida.agregar_fila_historial(dict.fromkeys(ds.TABLAS["historial"][1], "x"))


# ------------------------------------------------------------------ desvío desde datos.py y reglas de la app

def test_una_carpeta_propia_nunca_va_a_la_base(monkeypatch, carpeta_temporal):
    class Prohibida:
        def __getattr__(self, nombre):
            raise AssertionError(f"Se llamó a la base: {nombre}")

    monkeypatch.setattr(datos, "_base", Prohibida())
    datos.firma_datos(carpeta_temporal)
    t = datos.leer_tablas(carpeta_temporal)
    datos.agregar_fila_historial(_fila_historial(t), carpeta_temporal)
    datos.cambiar_estado_cita("HS-ZZZ01", "PROGRAMADA", "CANCELADA", carpeta_temporal)


def _cita_nueva(t, id_auto, id_asesor, id_historial):
    return citas.construir_cita(
        t, id_auto, LUNES, "09:00", id_asesor, t["servicios"].iloc[0]["id_servicio"], 999000, AHORA,
        id_historial=id_historial)


def test_agendar_y_cancelar_con_la_base_activa(base_activa):
    t = datos.leer_tablas()
    fila = _cita_nueva(t, _auto_sin_cita(t), t["asesores"].iloc[0]["id_asesor"], "HS-ZZZ01")
    citas.agendar_cita(fila, AHORA)
    citas.vista_cancelacion("HS-ZZZ01")
    citas.cancelar_cita("HS-ZZZ01")
    h = base_activa.leer_tablas()["historial"]
    assert h[h["id_historial"] == "HS-ZZZ01"].iloc[0]["estado_cita"] == "CANCELADA"


def test_si_la_base_rechaza_la_cita_doble_la_app_recibe_un_mensaje(base_activa, monkeypatch):
    # Dos personas a la vez: la validación de la app ya pasó y solo la base se da cuenta
    monkeypatch.setattr(citas, "validar_cita", lambda *_: [])
    t = datos.leer_tablas()
    h = t["historial"]
    con_cita = set(h[h["estado_cita"] == "PROGRAMADA"]["id_automovil"])
    libres = [a for a in t["automoviles"]["id_automovil"] if a not in con_cita]
    asesor = t["asesores"].iloc[0]["id_asesor"]
    citas.agendar_cita(_cita_nueva(t, libres[0], asesor, "HS-ZZZ01"), AHORA)
    with pytest.raises(citas.ErrorCita) as error:
        citas.agendar_cita(_cita_nueva(t, libres[1], asesor, "HS-ZZZ02"), AHORA)
    assert error.value.errores == [ds.RECHAZO_GENERAL]  # SQLite no da el nombre de la restricción
    assert "HS-ZZZ02" not in set(datos.leer_tablas()["historial"]["id_historial"])


# ------------------------------------------------------------------ cuándo se usa la base

def test_el_modo_de_prueba_usa_los_csv(monkeypatch):
    monkeypatch.setattr(datos, "_base", None)
    monkeypatch.setenv("SERVICIO_AUTOS_DATOS", "copia")
    monkeypatch.setattr(ds, "_hay_conexion_configurada", lambda: True)
    ds.activar()  # si intentara conectarse, la guardia de conftest.py fallaría
    assert datos._base is None


def test_sin_conexion_configurada_usa_los_csv(monkeypatch):
    monkeypatch.setattr(datos, "_base", None)
    monkeypatch.delenv("SERVICIO_AUTOS_DATOS", raising=False)
    monkeypatch.setattr(ds, "_hay_conexion_configurada", lambda: False)
    ds.activar()
    assert datos._base is None


def test_conexion_mal_configurada_no_cambia_a_los_csv(monkeypatch):
    def falla():
        raise KeyError("password-secreta")

    monkeypatch.setattr(datos, "_base", None)
    monkeypatch.delenv("SERVICIO_AUTOS_DATOS", raising=False)
    monkeypatch.setattr(ds, "_hay_conexion_configurada", lambda: True)
    monkeypatch.setattr(ds, "_base", falla)
    with pytest.raises(OSError) as error:
        ds.activar()
    assert "password-secreta" not in str(error.value)
