"""Un asesor no puede tener dos citas en el mismo bloque, un auto solo una cita programada y sin asesores inactivos.

Todo sobre una copia de datos_demo/ en una carpeta temporal y con un reloj fijo, muy posterior a lo registrado.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import threading
import time as reloj
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import pytest

import citas
import config
import datos
import registro_servicio
from mantenimiento import historial_auto, km_minimo, km_registrado

LUNES = date(2040, 3, 5)
MARTES = LUNES + timedelta(days=1)
AHORA = datetime.combine(LUNES, time(10, 0))
SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.fixture
def copia(tmp_path):
    """Copia de datos_demo/ en una carpeta temporal."""
    destino = tmp_path / "datos"
    shutil.copytree(config.CARPETA_DEMO, destino)
    return destino


def huellas(carpeta):
    """Huella de cada archivo de la carpeta (así también se nota un temporal olvidado)."""
    return {a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in sorted(carpeta.iterdir())}


def asesores_activos(carpeta):
    return list(citas.asesores_activos(datos.leer_tablas(carpeta)["asesores"])["id_asesor"])


def autos_sin_cita(carpeta):
    t = datos.leer_tablas(carpeta)
    historial = t["historial"]
    con_cita = set(historial.loc[historial["estado_cita"] == "PROGRAMADA", "id_automovil"])
    return [a for a in t["automoviles"]["id_automovil"] if a not in con_cita]


def armar(carpeta, auto, asesor, fecha=MARTES, hora="11:00", ahora=AHORA, id_historial=None):
    """Fila de una cita nueva, con un kilometraje que el auto acepta."""
    t = datos.leer_tablas(carpeta)
    km = km_minimo(km_registrado(historial_auto(t["historial"], auto), ahora.date()))
    servicio = t["servicios"].iloc[0]["id_servicio"]
    return citas.construir_cita(t, auto, fecha, hora, asesor, servicio, km, ahora, id_historial=id_historial)


def agendar(carpeta, auto, asesor, **cambios):
    fila = armar(carpeta, auto, asesor, **cambios)
    citas.agendar_cita(fila, cambios.get("ahora", AHORA), carpeta)
    return fila


def comprobar_rechazo(carpeta, fila, mensaje, ahora=AHORA):
    """La cita se rechaza solo por la regla probada (un único mensaje) y no cambia ningún archivo."""
    antes = huellas(carpeta)
    with pytest.raises(citas.ErrorCita) as error:
        citas.agendar_cita(fila, ahora, carpeta)
    assert len(error.value.errores) == 1, error.value.errores
    assert mensaje in error.value.errores[0]
    assert huellas(carpeta) == antes
    return error.value.errores[0]


def estado_de(carpeta, id_historial):
    historial = datos.leer_tablas(carpeta)["historial"]
    return historial.loc[historial["id_historial"] == id_historial, "estado_cita"].iloc[0]


def cambiar_estado(carpeta, id_historial, estado):
    """Deja la cita (en la copia) en el estado que se quiere probar."""
    if estado != "PROGRAMADA":
        datos.cambiar_estado_cita(id_historial, "PROGRAMADA", estado, carpeta)
    assert estado_de(carpeta, id_historial) == estado


def desactivar(carpeta, id_asesor):
    """Pone activo=NO al asesor en la copia de asesores.csv."""
    ruta = carpeta / "asesores.csv"
    tabla = pd.read_csv(ruta, dtype=str, keep_default_na=False)
    tabla.loc[tabla["id_asesor"] == id_asesor, "activo"] = "NO"
    tabla.to_csv(ruta, index=False, lineterminator="\n", encoding="utf-8")


def registros(carpeta):
    return len(datos.leer_tablas(carpeta)["historial"])


# ------------------------------------------------------------------ un asesor por bloque

def test_un_asesor_no_puede_tener_dos_citas_en_el_mismo_bloque(copia):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    agendar(copia, autos[0], asesor)
    mensaje = comprobar_rechazo(copia, armar(copia, autos[1], asesor), "ya tiene una cita")
    assert "11:00" in mensaje and MARTES.strftime("%d/%m/%Y") in mensaje


def test_otro_asesor_si_puede_atender_en_el_mismo_bloque(copia):
    primero, segundo = asesores_activos(copia)[:2]
    autos = autos_sin_cita(copia)
    agendar(copia, autos[0], primero)
    antes = registros(copia)
    agendar(copia, autos[1], segundo)
    assert registros(copia) == antes + 1


@pytest.mark.parametrize("fecha, hora", [(MARTES, "10:30"), (MARTES, "11:30"), (MARTES + timedelta(days=1), "11:00")],
                         ids=["bloque_anterior", "bloque_siguiente", "mismo_bloque_otro_dia"])
def test_un_bloque_ocupado_no_bloquea_los_bloques_vecinos_ni_otros_dias(copia, fecha, hora):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    agendar(copia, autos[0], asesor)
    antes = registros(copia)
    agendar(copia, autos[1], asesor, fecha=fecha, hora=hora)
    assert registros(copia) == antes + 1


def test_en_un_bloque_caben_tantas_citas_como_asesores_activos_y_ni_una_mas(copia):
    activos = asesores_activos(copia)
    autos = autos_sin_cita(copia)
    for auto, asesor in zip(autos, activos):
        agendar(copia, auto, asesor)
    for asesor in activos:
        comprobar_rechazo(copia, armar(copia, autos[len(activos)], asesor), "ya tiene una cita")


# ------------------------------------------------------------------ qué estados ocupan el bloque

@pytest.mark.parametrize("estado", ["PROGRAMADA", "CUMPLIDA"])
def test_una_cita_programada_o_cumplida_ocupa_el_bloque_del_asesor(copia, estado):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    previa = agendar(copia, autos[0], asesor)
    cambiar_estado(copia, previa["id_historial"], estado)
    comprobar_rechazo(copia, armar(copia, autos[1], asesor), "ya tiene una cita")


@pytest.mark.parametrize("estado", ["CANCELADA", "NO_ASISTIO"])
def test_una_cita_cancelada_o_no_asistio_libera_el_bloque_del_asesor(copia, estado):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    previa = agendar(copia, autos[0], asesor)
    cambiar_estado(copia, previa["id_historial"], estado)
    nueva = agendar(copia, autos[1], asesor)
    assert estado_de(copia, nueva["id_historial"]) == "PROGRAMADA"
    assert estado_de(copia, previa["id_historial"]) == estado  # la anterior no se tocó


def test_una_cita_cancelada_no_libera_el_bloque_si_ya_hay_otra_programada_en_el(copia):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    primera = agendar(copia, autos[0], asesor)
    citas.cancelar_cita(primera["id_historial"], copia)
    agendar(copia, autos[1], asesor)
    comprobar_rechazo(copia, armar(copia, autos[2], asesor), "ya tiene una cita")


def test_al_marcar_no_asistio_el_bloque_deja_de_figurar_ocupado(copia):
    asesor = asesores_activos(copia)[0]
    previa = agendar(copia, autos_sin_cita(copia)[0], asesor, fecha=LUNES, hora="10:30")

    def ocupados():
        return citas.bloques_ocupados(datos.leer_tablas(copia)["historial"], asesor, LUNES)

    assert "10:30" in ocupados()
    citas.marcar_no_asistio([previa["id_historial"]], datetime.combine(LUNES, time(11, 5)), copia)
    assert "10:30" not in ocupados()


def test_si_el_cliente_llega_antes_y_se_registra_su_servicio_el_bloque_sigue_ocupado(copia):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    cita = agendar(copia, autos[0], asesor, fecha=LUNES, hora="16:00")
    historial = datos.leer_tablas(copia)["historial"]
    servicio = registro_servicio.construir_servicio(
        registro_servicio.cita_por_cumplir(historial, cita["id_historial"]), cita["id_servicio"],
        int(cita["kilometraje"]) + 100, asesor, "", AHORA, registro_servicio.id_nuevo(historial))
    registro_servicio.registrar_servicio(servicio, AHORA, copia)
    assert estado_de(copia, cita["id_historial"]) == "CUMPLIDA"
    comprobar_rechazo(copia, armar(copia, autos[1], asesor, fecha=LUNES, hora="16:00"), "ya tiene una cita")
    # y ese mismo auto, ya sin cita programada, puede agendar la siguiente
    otra = agendar(copia, autos[0], asesor)
    assert estado_de(copia, otra["id_historial"]) == "PROGRAMADA"


# ------------------------------------------------------------------ una cita programada por auto

@pytest.mark.parametrize("fecha, hora, mismo_asesor", [
    (MARTES, "15:00", True),
    (MARTES, "11:00", False),
    (MARTES + timedelta(days=30), "09:00", False),
], ids=["otra_hora", "otro_asesor", "otro_dia"])
def test_un_auto_no_puede_tener_dos_citas_programadas(copia, fecha, hora, mismo_asesor):
    primero, segundo = asesores_activos(copia)[:2]
    auto = autos_sin_cita(copia)[0]
    previa = agendar(copia, auto, primero)
    fila = armar(copia, auto, primero if mismo_asesor else segundo, fecha=fecha, hora=hora)
    mensaje = comprobar_rechazo(copia, fila, "Este auto ya tiene una cita pendiente")
    assert previa["id_historial"] in mensaje


@pytest.mark.parametrize("estado", ["CANCELADA", "NO_ASISTIO", "CUMPLIDA"])
def test_el_auto_puede_agendar_otra_cita_cuando_la_anterior_ya_no_esta_programada(copia, estado):
    asesor = asesores_activos(copia)[0]
    auto = autos_sin_cita(copia)[0]
    previa = agendar(copia, auto, asesor)
    cambiar_estado(copia, previa["id_historial"], estado)
    nueva = agendar(copia, auto, asesor, hora="15:00")
    historial = datos.leer_tablas(copia)["historial"]
    assert citas.cita_pendiente_del_auto(historial, auto)["id_historial"] == nueva["id_historial"]


def test_una_cita_atrasada_que_sigue_programada_impide_agendar_otra_al_mismo_auto(copia):
    asesor = asesores_activos(copia)[0]
    auto = autos_sin_cita(copia)[0]
    agendar(copia, auto, asesor)
    despues = datetime.combine(MARTES + timedelta(days=7), time(10, 0))
    fila = armar(copia, auto, asesor, fecha=despues.date(), hora="15:00", ahora=despues)
    comprobar_rechazo(copia, fila, "Este auto ya tiene una cita pendiente", despues)


# ------------------------------------------------------------------ asesores inactivos

def test_no_se_agenda_con_un_asesor_inactivo(copia):
    asesor = asesores_activos(copia)[0]
    auto = autos_sin_cita(copia)[0]
    desactivar(copia, asesor)
    comprobar_rechazo(copia, armar(copia, auto, asesor), "está inactivo")


def test_si_el_asesor_se_desactiva_antes_de_confirmar_la_cita_no_se_guarda(copia):
    asesor = asesores_activos(copia)[0]
    fila = armar(copia, autos_sin_cita(copia)[0], asesor)
    assert citas.validar_cita(datos.leer_tablas(copia), fila, AHORA) == []
    desactivar(copia, asesor)
    comprobar_rechazo(copia, fila, "está inactivo")


# ------------------------------------------------------------------ dos intentos a la vez

def intentar_a_la_vez(carpeta, filas, monkeypatch):
    """Lanza un guardado por fila, todos al mismo tiempo. Regresa la lista de errores (None = se guardó).

    La validación se hace lenta a propósito: sin un candado que cubra leer, validar y escribir, todos
    verían libre el bloque y todos guardarían.
    """
    validar = citas.validar_cita

    def validar_lento(*argumentos):
        errores = validar(*argumentos)
        reloj.sleep(0.2)
        return errores

    monkeypatch.setattr(citas, "validar_cita", validar_lento)
    salida = threading.Barrier(len(filas))

    def intentar(fila):
        salida.wait(timeout=30)
        try:
            citas.agendar_cita(fila, AHORA, carpeta)
            return None
        except citas.ErrorCita as error:
            return error.errores

    with ThreadPoolExecutor(max_workers=len(filas)) as grupo:
        return list(grupo.map(intentar, filas))


def comprobar_un_solo_ganador(carpeta, antes, resultados, mensaje):
    assert sum(r is None for r in resultados) == 1, resultados
    for errores in (r for r in resultados if r is not None):
        assert any(mensaje in e for e in errores), errores
    assert registros(carpeta) == antes + 1
    assert not list(carpeta.glob("*.tmp"))


def test_dos_intentos_a_la_vez_por_el_mismo_asesor_y_bloque_dejan_una_sola_cita(copia, monkeypatch):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    filas = [armar(copia, autos[i], asesor, id_historial=f"HS-SIM0{i}") for i in range(2)]
    antes = registros(copia)
    resultados = intentar_a_la_vez(copia, filas, monkeypatch)
    comprobar_un_solo_ganador(copia, antes, resultados, "ya tiene una cita")


def test_dos_intentos_a_la_vez_para_el_mismo_auto_dejan_una_sola_cita(copia, monkeypatch):
    primero, segundo = asesores_activos(copia)[:2]
    auto = autos_sin_cita(copia)[0]
    filas = [armar(copia, auto, primero, hora="11:00", id_historial="HS-SIM10"),
             armar(copia, auto, segundo, hora="15:00", id_historial="HS-SIM11")]
    antes = registros(copia)
    resultados = intentar_a_la_vez(copia, filas, monkeypatch)
    comprobar_un_solo_ganador(copia, antes, resultados, "ya tiene una cita pendiente")


def test_un_doble_clic_simultaneo_no_duplica_la_cita(copia, monkeypatch):
    fila = armar(copia, autos_sin_cita(copia)[0], asesores_activos(copia)[0])
    antes = registros(copia)
    resultados = intentar_a_la_vez(copia, [fila, dict(fila)], monkeypatch)
    comprobar_un_solo_ganador(copia, antes, resultados, "ya existe")


_SCRIPT_AGENDAR = """
import json, sys, time
from datetime import datetime
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import citas
carpeta, fila, ahora = Path(sys.argv[2]), json.loads(sys.argv[3]), datetime.fromisoformat(sys.argv[4])
validar = citas.validar_cita

def validar_lento(*argumentos):
    errores = validar(*argumentos)
    time.sleep(0.4)
    return errores

citas.validar_cita = validar_lento
(carpeta.parent / ("listo_" + fila["id_historial"])).touch()
limite = time.monotonic() + 60
while not (carpeta.parent / "adelante").exists():
    if time.monotonic() > limite:
        sys.exit("nunca llegó la señal de salida")
    time.sleep(0.01)
try:
    citas.agendar_cita(fila, ahora, carpeta)
    print("GUARDADA")
except citas.ErrorCita as error:
    print("OCUPADO" if any("ya tiene una cita" in e for e in error.errores) else "OTRO_ERROR")
"""


def test_dos_programas_a_la_vez_por_el_mismo_bloque_dejan_una_sola_cita(copia):
    asesor = asesores_activos(copia)[0]
    autos = autos_sin_cita(copia)
    filas = [armar(copia, autos[i], asesor, id_historial=f"HS-PRO0{i}") for i in range(2)]
    antes = registros(copia)
    procesos = [
        subprocess.Popen(
            [sys.executable, "-B", "-c", _SCRIPT_AGENDAR, str(SRC), str(copia), json.dumps(fila), AHORA.isoformat()],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for fila in filas
    ]
    try:
        limite = reloj.monotonic() + 60
        while not all((copia.parent / f"listo_{fila['id_historial']}").exists() for fila in filas):
            assert reloj.monotonic() < limite, "los procesos no arrancaron"
            assert all(p.poll() is None for p in procesos), "un proceso terminó antes de tiempo"
            reloj.sleep(0.02)
        (copia.parent / "adelante").touch()
        salidas = []
        for proceso in procesos:
            salida, error = proceso.communicate(timeout=60)
            assert proceso.returncode == 0, error.decode("utf-8", "replace")
            salidas.append(salida.decode("ascii").strip())
    finally:
        for proceso in procesos:
            if proceso.poll() is None:
                proceso.kill()
    assert sorted(salidas) == ["GUARDADA", "OCUPADO"]
    assert registros(copia) == antes + 1
