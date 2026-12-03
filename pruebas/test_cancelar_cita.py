"""Pruebas de cancelar una cita PROGRAMADA. Siempre sobre copias temporales de los CSV."""

import csv
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest

import citas
import datos

AHORA = datetime(2026, 11, 20, 9, 15)  # viernes


def _bytes(carpeta, nombre="historial.csv"):
    return (carpeta / nombre).read_bytes()


def _programadas(carpeta):
    h = datos.leer_tablas(carpeta)["historial"]
    return h[h["estado_cita"] == "PROGRAMADA"]


def _estado(carpeta, id_historial):
    h = datos.leer_tablas(carpeta)["historial"]
    return h[h["id_historial"] == id_historial].iloc[0]["estado_cita"]


@pytest.fixture
def cita(carpeta_temporal):
    """Id de una cita PROGRAMADA de la copia."""
    return _programadas(carpeta_temporal).iloc[0]["id_historial"]


# ------------------------------------------------------------------ solo cambia el estado de esa fila

def test_cancelar_cambia_solo_el_estado_de_esa_fila(carpeta_temporal, cita):
    antes = _bytes(carpeta_temporal).decode("utf-8").split("\n")
    citas.cancelar_cita(cita, carpeta_temporal)
    despues = _bytes(carpeta_temporal).decode("utf-8").split("\n")
    assert len(antes) == len(despues)
    distintas = [(a, d) for a, d in zip(antes, despues) if a != d]
    assert len(distintas) == 1
    anterior, nueva = distintas[0]
    assert anterior.startswith(cita + ",")
    # la fila nueva es la anterior con PROGRAMADA → CANCELADA y nada más
    assert nueva == anterior.replace(",PROGRAMADA,", ",CANCELADA,", 1)
    assert _estado(carpeta_temporal, cita) == "CANCELADA"


def test_cancelar_no_cambia_los_otros_5_csv_ni_quita_filas(carpeta_temporal, cita):
    otros = {n: _bytes(carpeta_temporal, n) for n in datos.ARCHIVOS.values() if n != "historial.csv"}
    filas = len(datos.leer_tablas(carpeta_temporal)["historial"])
    citas.cancelar_cita(cita, carpeta_temporal)
    assert {n: _bytes(carpeta_temporal, n) for n in otros} == otros
    assert len(datos.leer_tablas(carpeta_temporal)["historial"]) == filas


def test_cancelar_conserva_lf_sin_bom_y_el_salto_final(carpeta_temporal, cita):
    citas.cancelar_cita(cita, carpeta_temporal)
    crudo = _bytes(carpeta_temporal)
    assert b"\r" not in crudo
    assert not crudo.startswith(b"\xef\xbb\xbf")
    assert crudo.endswith(b"\n")


def test_cancelar_archivo_sin_salto_final_lo_deja_igual(carpeta_temporal, cita):
    ruta = carpeta_temporal / "historial.csv"
    ruta.write_bytes(ruta.read_bytes().rstrip(b"\n"))
    citas.cancelar_cita(cita, carpeta_temporal)
    assert not _bytes(carpeta_temporal).endswith(b"\n")
    assert _estado(carpeta_temporal, cita) == "CANCELADA"


def test_no_deja_archivo_temporal(carpeta_temporal, cita):
    citas.cancelar_cita(cita, carpeta_temporal)
    assert not (carpeta_temporal / "historial.csv.tmp").exists()


def test_cancelar_toda_programada_de_los_datos_funciona(carpeta_temporal):
    """Todas las PROGRAMADA reales tienen el formato que la app sabe reescribir."""
    for id_historial in list(_programadas(carpeta_temporal)["id_historial"]):
        linea_actual, linea_nueva = citas.vista_cancelacion(id_historial, carpeta_temporal)
        assert linea_nueva == linea_actual.replace(",PROGRAMADA,", ",CANCELADA,", 1)


def test_comas_y_comillas_en_observaciones_se_conservan(carpeta_temporal, cita):
    """Una fila con campos entre comillas (comas y comillas dentro) se reescribe igual salvo el estado."""
    ruta = carpeta_temporal / "historial.csv"
    columnas = datos.columnas_historial(carpeta_temporal)
    lineas = ruta.read_text(encoding="utf-8").split("\n")
    i = next(n for n, l in enumerate(lineas) if l.startswith(cita + ","))
    fila = dict(zip(columnas, next(csv.reader([lineas[i]]))))
    fila["observaciones"] = 'Pidió llamar, antes de las "10"'
    lineas[i] = datos.linea_csv(fila, columnas).rstrip("\n")
    ruta.write_text("\n".join(lineas), encoding="utf-8", newline="")
    citas.cancelar_cita(cita, carpeta_temporal)
    despues = datos.leer_tablas(carpeta_temporal)["historial"]
    nueva = despues[despues["id_historial"] == cita].iloc[0]
    assert nueva["estado_cita"] == "CANCELADA"
    assert nueva["observaciones"] == 'Pidió llamar, antes de las "10"'


# ------------------------------------------------------------------ cuándo NO se puede cancelar

def test_no_se_cancela_una_cita_que_no_esta_programada(carpeta_temporal):
    h = datos.leer_tablas(carpeta_temporal)["historial"]
    for estado in ("CUMPLIDA", "CANCELADA", "NO_ASISTIO"):
        id_historial = h[h["estado_cita"] == estado].iloc[0]["id_historial"]
        antes = _bytes(carpeta_temporal)
        with pytest.raises(citas.ErrorCita, match="no se puede cancelar"):
            citas.cancelar_cita(id_historial, carpeta_temporal)
        assert _bytes(carpeta_temporal) == antes


def test_no_se_cancela_un_servicio_realizado(carpeta_temporal):
    h = datos.leer_tablas(carpeta_temporal)["historial"]
    id_historial = h[h["tipo_registro"] == "SERVICIO_REALIZADO"].iloc[0]["id_historial"]
    antes = _bytes(carpeta_temporal)
    with pytest.raises(citas.ErrorCita):
        citas.cancelar_cita(id_historial, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


def test_id_que_no_existe(carpeta_temporal):
    antes = _bytes(carpeta_temporal)
    with pytest.raises(citas.ErrorCita, match="No se encontró"):
        citas.cancelar_cita("HS-NOEXI", carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes


def test_cancelar_dos_veces_la_segunda_se_rechaza(carpeta_temporal, cita):
    citas.cancelar_cita(cita, carpeta_temporal)
    despues = _bytes(carpeta_temporal)
    with pytest.raises(citas.ErrorCita, match="ya no está programada"):
        citas.cancelar_cita(cita, carpeta_temporal)
    assert _bytes(carpeta_temporal) == despues


def test_ocho_hilos_cancelan_una_sola_vez(carpeta_temporal, cita):
    def intentar(_):
        try:
            citas.cancelar_cita(cita, carpeta_temporal)
            return True
        except citas.ErrorCita:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(pool.map(intentar, range(8)))
    assert resultados.count(True) == 1
    assert _estado(carpeta_temporal, cita) == "CANCELADA"


def test_archivo_con_crlf_no_se_modifica(carpeta_temporal, cita):
    ruta = carpeta_temporal / "historial.csv"
    ruta.write_bytes(ruta.read_bytes().replace(b"\n", b"\r\n"))
    antes = ruta.read_bytes()
    with pytest.raises(citas.ErrorCita, match="CRLF"):
        citas.cancelar_cita(cita, carpeta_temporal)
    assert ruta.read_bytes() == antes


def test_fila_repetida_no_se_modifica(carpeta_temporal, cita):
    ruta = carpeta_temporal / "historial.csv"
    lineas = ruta.read_text(encoding="utf-8").split("\n")
    linea = next(l for l in lineas if l.startswith(cita + ","))
    ruta.write_text("\n".join(lineas[:-1] + [linea, ""]), encoding="utf-8", newline="")
    antes = ruta.read_bytes()
    with pytest.raises(citas.ErrorCita, match="2 veces"):
        citas.cancelar_cita(cita, carpeta_temporal)
    assert ruta.read_bytes() == antes


def test_fila_con_formato_distinto_no_se_modifica(carpeta_temporal, cita):
    """Si la fila trae comillas innecesarias, reescribirla cambiaría más que el estado: se rechaza."""
    ruta = carpeta_temporal / "historial.csv"
    lineas = ruta.read_text(encoding="utf-8").split("\n")
    i = next(n for n, l in enumerate(lineas) if l.startswith(cita + ","))
    lineas[i] = lineas[i].replace(",PROGRAMADA,", ',"PROGRAMADA",', 1)
    ruta.write_text("\n".join(lineas), encoding="utf-8", newline="")
    antes = ruta.read_bytes()
    with pytest.raises(citas.ErrorCita, match="formato distinto"):
        citas.cancelar_cita(cita, carpeta_temporal)
    assert ruta.read_bytes() == antes


def test_error_de_escritura_no_cambia_el_archivo(carpeta_temporal, cita, monkeypatch):
    antes = _bytes(carpeta_temporal)

    def falla(origen, destino):
        raise PermissionError("archivo en uso")

    monkeypatch.setattr(datos.os, "replace", falla)
    with pytest.raises(OSError, match="No se cambió nada"):
        citas.cancelar_cita(cita, carpeta_temporal)
    assert _bytes(carpeta_temporal) == antes
    assert not (carpeta_temporal / "historial.csv.tmp").exists()


# ------------------------------------------------------------------ efecto en las reglas de agendar

def test_cancelar_libera_al_auto_y_al_asesor(carpeta_temporal, cita):
    t = datos.leer_tablas(carpeta_temporal)
    fila = t["historial"][t["historial"]["id_historial"] == cita].iloc[0]
    assert citas.cita_pendiente_del_auto(t["historial"], fila["id_automovil"]) is not None
    citas.cancelar_cita(cita, carpeta_temporal)
    t = datos.leer_tablas(carpeta_temporal)
    assert citas.cita_pendiente_del_auto(t["historial"], fila["id_automovil"]) is None
    assert fila["hora_cita"] not in citas.bloques_ocupados(
        t["historial"], fila["id_asesor"], datetime.strptime(fila["fecha_cita"], "%Y-%m-%d").date())


def test_vista_no_escribe(carpeta_temporal, cita):
    antes = hashlib.sha256(_bytes(carpeta_temporal)).hexdigest()
    citas.vista_cancelacion(cita, carpeta_temporal)
    assert hashlib.sha256(_bytes(carpeta_temporal)).hexdigest() == antes
