"""Pruebas de la escritura en historial.csv. Siempre sobre copias temporales."""

import csv
import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest

import datos


def _fila(carpeta, **cambios):
    """Una fila de CITA válida con todas las columnas del encabezado."""
    fila = dict.fromkeys(datos.columnas_historial(carpeta), "")
    fila.update(
        id_historial="HS-PRUE1", id_automovil="AUT-L7D", id_servicio="SRV-ARY",
        tipo_registro="CITA", fecha_registro="2026-11-20", kilometraje="12000",
        fecha_cita="2026-11-21", hora_cita="10:00", telefono_contacto="5528474460",
        estado_cita="PROGRAMADA", id_asesor="AS-G2Z6W",
    )
    fila.update(cambios)
    return fila


def _huella(ruta):
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def test_conserva_bytes_originales_y_agrega_una_linea(carpeta_temporal):
    ruta = carpeta_temporal / "historial.csv"
    antes = ruta.read_bytes()
    datos.agregar_fila_historial(_fila(carpeta_temporal), carpeta_temporal)
    despues = ruta.read_bytes()
    assert despues.startswith(antes)  # el contenido anterior no cambió ni un byte
    assert despues[len(antes):].decode("utf-8") == (
        "HS-PRUE1,AUT-L7D,SRV-ARY,CITA,2026-11-20,12000,2026-11-21,10:00,5528474460,"
        "PROGRAMADA,,,,AS-G2Z6W,\n"
    )


def test_formato_sin_bom_sin_cr_y_termina_en_salto(carpeta_temporal):
    datos.agregar_fila_historial(_fila(carpeta_temporal), carpeta_temporal)
    crudo = (carpeta_temporal / "historial.csv").read_bytes()
    assert not crudo.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in crudo
    assert crudo.endswith(b"\n")


def test_quince_campos_y_orden_del_encabezado(carpeta_temporal):
    datos.agregar_fila_historial(_fila(carpeta_temporal), carpeta_temporal)
    with open(carpeta_temporal / "historial.csv", encoding="utf-8", newline="") as f:
        filas = list(csv.reader(f))
    assert len(filas[-1]) == len(filas[0]) == 15
    assert dict(zip(filas[0], filas[-1]))["id_historial"] == "HS-PRUE1"


def test_valor_con_coma_va_entre_comillas(carpeta_temporal):
    fila = _fila(carpeta_temporal, observaciones="Batería baja, se sugiere reemplazo")
    datos.agregar_fila_historial(fila, carpeta_temporal)
    ultima = (carpeta_temporal / "historial.csv").read_text(encoding="utf-8").splitlines()[-1]
    assert ultima.endswith(',"Batería baja, se sugiere reemplazo"')


def test_archivo_sin_salto_final_agrega_uno_antes(carpeta_temporal):
    ruta = carpeta_temporal / "historial.csv"
    ruta.write_bytes(ruta.read_bytes().rstrip(b"\n"))
    datos.agregar_fila_historial(_fila(carpeta_temporal), carpeta_temporal)
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    assert lineas[-1].startswith("HS-PRUE1,")
    assert not lineas[-2].startswith("HS-PRUE1,")  # la fila anterior quedó en su propia línea


def test_los_otros_csv_quedan_identicos(carpeta_temporal):
    antes = {c.name: _huella(c) for c in carpeta_temporal.glob("*.csv") if c.name != "historial.csv"}
    datos.agregar_fila_historial(_fila(carpeta_temporal), carpeta_temporal)
    despues = {c.name: _huella(c) for c in carpeta_temporal.glob("*.csv") if c.name != "historial.csv"}
    assert antes == despues and len(antes) == 6  # los 5 de siempre + precios_servicios.csv


def test_se_puede_leer_despues_de_escribir(carpeta_temporal):
    antes = len(datos.leer_tablas(carpeta_temporal)["historial"])
    datos.agregar_fila_historial(_fila(carpeta_temporal), carpeta_temporal)
    historial = datos.leer_tablas(carpeta_temporal)["historial"]
    assert len(historial) == antes + 1
    assert historial.iloc[-1]["kilometraje"] == 12000


def test_la_firma_de_cache_cambia_tras_escribir(carpeta_temporal):
    firma = datos.firma_datos(carpeta_temporal)
    datos.agregar_fila_historial(_fila(carpeta_temporal), carpeta_temporal)
    assert datos.firma_datos(carpeta_temporal) != firma


def test_rechaza_fila_con_columnas_distintas(carpeta_temporal):
    fila = _fila(carpeta_temporal)
    del fila["observaciones"]
    ruta = carpeta_temporal / "historial.csv"
    antes = ruta.read_bytes()
    with pytest.raises(ValueError):
        datos.agregar_fila_historial(fila, carpeta_temporal)
    assert ruta.read_bytes() == antes  # no se escribió nada


def test_linea_csv_es_la_misma_que_se_escribe(carpeta_temporal):
    fila = _fila(carpeta_temporal, observaciones="a, b")
    linea = datos.linea_csv(fila, datos.columnas_historial(carpeta_temporal))
    antes = (carpeta_temporal / "historial.csv").read_text(encoding="utf-8")
    datos.agregar_fila_historial(fila, carpeta_temporal)
    assert (carpeta_temporal / "historial.csv").read_text(encoding="utf-8") == antes + linea


def test_escrituras_simultaneas_con_candado_no_se_mezclan(carpeta_temporal):
    antes = len((carpeta_temporal / "historial.csv").read_text(encoding="utf-8").splitlines())

    def alta(numero):
        fila = _fila(carpeta_temporal, id_historial=f"HS-HIL{numero:02d}")
        with datos.BLOQUEO_ESCRITURA:
            datos.agregar_fila_historial(fila, carpeta_temporal)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(alta, range(8)))
    lineas = (carpeta_temporal / "historial.csv").read_text(encoding="utf-8").splitlines()
    assert len(lineas) == antes + 8
    assert all(len(next(csv.reader([linea]))) == 15 for linea in lineas)
