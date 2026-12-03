"""Reglas de horario de las citas: días, bloques, comida, pasado y horizonte de 90 días.

Todo sobre una copia de datos_demo/ en una carpeta temporal y con un reloj fijo, muy posterior a lo registrado.
"""

import hashlib
import shutil
from datetime import date, datetime, time, timedelta

import pytest

import citas
import config
import datos
from mantenimiento import historial_auto, km_minimo, km_registrado

LUNES = date(2040, 3, 5)
MARTES = LUNES + timedelta(days=1)
AHORA = datetime.combine(LUNES, time(10, 0))

# Los bloques que describe CLAUDE.md, escritos a mano a propósito (no salen de config)
BLOQUES = [
    "08:00", "08:30", "09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "12:00", "12:30",
    "13:00", "13:30", "15:00", "15:30", "16:00", "16:30",
]


@pytest.fixture
def copia(tmp_path):
    """Copia de datos_demo/ en una carpeta temporal."""
    destino = tmp_path / "datos"
    shutil.copytree(config.CARPETA_DEMO, destino)
    return destino


def huellas(carpeta):
    """Huella de cada archivo de la carpeta (así también se nota un temporal olvidado)."""
    return {a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in sorted(carpeta.iterdir())}


def nueva_cita(carpeta, fecha, hora, ahora=AHORA):
    """Fila de una cita válida en todo salvo, quizá, la fecha y la hora que se están probando."""
    t = datos.leer_tablas(carpeta)
    historial = t["historial"]
    con_cita = set(historial.loc[historial["estado_cita"] == "PROGRAMADA", "id_automovil"])
    auto = next(a for a in t["automoviles"]["id_automovil"] if a not in con_cita)
    asesor = citas.asesores_activos(t["asesores"]).iloc[0]["id_asesor"]
    servicio = t["servicios"].iloc[0]["id_servicio"]
    km = km_minimo(km_registrado(historial_auto(historial, auto), ahora.date()))
    return citas.construir_cita(t, auto, fecha, hora, asesor, servicio, km, ahora)


def comprobar_que_se_guarda(carpeta, fecha, hora, ahora=AHORA):
    fila = nueva_cita(carpeta, fecha, hora, ahora)
    citas.agendar_cita(fila, ahora, carpeta)
    historial = datos.leer_tablas(carpeta)["historial"]
    guardada = historial[historial["id_historial"] == fila["id_historial"]]
    assert len(guardada) == 1
    assert (guardada.iloc[0]["fecha_cita"], guardada.iloc[0]["hora_cita"]) == (fecha.isoformat(), hora)
    assert guardada.iloc[0]["estado_cita"] == "PROGRAMADA"


def comprobar_rechazo(carpeta, fecha, hora, mensaje, ahora=AHORA):
    """La cita se rechaza solo por la regla probada (un único mensaje) y no cambia ningún archivo."""
    fila = nueva_cita(carpeta, fecha, hora, ahora)
    antes = huellas(carpeta)
    with pytest.raises(citas.ErrorCita) as error:
        citas.agendar_cita(fila, ahora, carpeta)
    assert len(error.value.errores) == 1, error.value.errores
    assert mensaje in error.value.errores[0]
    assert huellas(carpeta) == antes


# ------------------------------------------------------------------ configuración

def test_las_constantes_del_horario_son_las_que_dice_claude_md():
    assert LUNES.weekday() == 0  # las fechas de estas pruebas parten de un lunes
    assert (config.INICIO_JORNADA, config.FIN_JORNADA) == (time(8, 0), time(17, 0))
    assert (config.INICIO_COMIDA, config.FIN_COMIDA) == (time(14, 0), time(15, 0))
    assert config.MINUTOS_POR_BLOQUE == 30
    assert config.DIAS_HABILES == {0, 1, 2, 3, 4, 5}
    assert config.DIAS_MAXIMOS_ANTICIPACION == 90


def test_los_bloques_son_de_media_hora_de_08_00_a_13_30_y_de_15_00_a_16_30():
    assert config.bloques_de_cita() == BLOQUES


def test_ningun_otro_minuto_del_dia_es_hora_de_cita():
    validos = [f"{h:02d}:{m:02d}" for h in range(24) for m in range(60) if config.es_hora_valida(f"{h:02d}:{m:02d}")]
    assert validos == BLOQUES


# ------------------------------------------------------------------ bloques y comida

@pytest.mark.parametrize("hora", BLOQUES)
def test_se_puede_agendar_en_cada_bloque_del_horario(copia, hora):
    comprobar_que_se_guarda(copia, MARTES, hora)


@pytest.mark.parametrize("hora", [
    "00:00", "07:00", "07:30", "07:59", "08:01", "08:15", "12:31", "13:45", "15:01", "16:15", "16:31", "17:00",
    "17:30", "23:30",
])
def test_se_rechaza_una_hora_que_no_es_un_bloque_del_horario(copia, hora):
    comprobar_rechazo(copia, MARTES, hora, "Las citas son cada 30 minutos")


@pytest.mark.parametrize("hora", ["14:00", "14:15", "14:30", "14:59"])
def test_se_rechaza_una_cita_en_la_hora_de_comida(copia, hora):
    comprobar_rechazo(copia, MARTES, hora, "de 14:00 a 15:00 es la hora de comida")


@pytest.mark.parametrize("hora", ["", "8:00", "0800", "08:00:00", " 08:00", "08.00", "8 AM"])
def test_se_rechaza_una_hora_escrita_en_otro_formato(copia, hora):
    comprobar_rechazo(copia, MARTES, hora, "formato HH:MM")


# ------------------------------------------------------------------ lunes a sábado

@pytest.mark.parametrize("dias", range(7, 13), ids=["lunes", "martes", "miercoles", "jueves", "viernes", "sabado"])
def test_se_puede_agendar_de_lunes_a_sabado(copia, dias):
    comprobar_que_se_guarda(copia, LUNES + timedelta(days=dias), "11:00")


@pytest.mark.parametrize("dias", [6, 13, 83], ids=["este_domingo", "el_siguiente", "el_ultimo_antes_de_90_dias"])
def test_se_rechaza_una_cita_en_domingo(copia, dias):
    domingo = LUNES + timedelta(days=dias)
    assert domingo.weekday() == 6
    comprobar_rechazo(copia, domingo, "11:00", "el domingo el taller está cerrado")
    assert citas.horas_del_dia(domingo, AHORA) == []


def test_en_domingo_no_se_puede_agendar_ni_para_ese_mismo_dia(copia):
    domingo = LUNES + timedelta(days=6)
    ahora = datetime.combine(domingo, time(9, 0))
    comprobar_rechazo(copia, domingo, "11:00", "el domingo el taller está cerrado", ahora)
    assert citas.fecha_inicial(ahora) == domingo + timedelta(days=1)


# ------------------------------------------------------------------ nada en el pasado

@pytest.mark.parametrize("dias_atras", [1, 8, 365])
def test_se_rechaza_una_fecha_pasada(copia, dias_atras):
    ahora = datetime.combine(MARTES, time(10, 0))
    comprobar_rechazo(copia, MARTES - timedelta(days=dias_atras), "11:00", "La fecha ya pasó", ahora)


@pytest.mark.parametrize("hora", ["08:00", "09:00", "09:30"])
def test_hoy_se_rechaza_una_hora_que_ya_paso(copia, hora):
    comprobar_rechazo(copia, LUNES, hora, "ya pasaron")


@pytest.mark.parametrize("momento", [time(10, 0, 0), time(10, 0, 1), time(10, 0, 59)])
def test_hoy_el_bloque_que_empieza_en_este_minuto_ya_no_se_puede(copia, momento):
    ahora = datetime.combine(LUNES, momento)
    comprobar_rechazo(copia, LUNES, "10:00", "Las 10:00 de hoy ya pasaron", ahora)


def test_hoy_un_segundo_antes_de_que_empiece_el_bloque_todavia_se_puede(copia):
    comprobar_que_se_guarda(copia, LUNES, "10:00", datetime.combine(LUNES, time(9, 59, 59)))


def test_hoy_se_puede_agendar_el_siguiente_bloque(copia):
    comprobar_que_se_guarda(copia, LUNES, "10:30")


def test_durante_la_comida_hoy_solo_quedan_los_bloques_de_la_tarde():
    assert citas.horas_del_dia(LUNES, datetime.combine(LUNES, time(14, 15))) == [
        "15:00", "15:30", "16:00", "16:30"]


def test_al_empezar_el_ultimo_bloque_ya_no_se_agenda_para_hoy(copia):
    ahora = datetime.combine(LUNES, time(16, 30))
    comprobar_rechazo(copia, LUNES, "16:30", "ya pasaron", ahora)
    assert citas.horas_del_dia(LUNES, ahora) == []
    assert citas.fecha_inicial(ahora) == MARTES


# ------------------------------------------------------------------ hasta 90 días adelante
# Se parte de un martes: así el día 90 (lunes) y el 91 (martes) son hábiles y solo decide el horizonte.

@pytest.mark.parametrize("momento", [time(0, 0), time(10, 0), time(23, 59)])
def test_se_puede_agendar_justo_a_90_dias_a_cualquier_hora_del_dia_de_hoy(copia, momento):
    ahora = datetime.combine(MARTES, momento)
    dia_90 = MARTES + timedelta(days=90)
    assert dia_90.weekday() == 0
    comprobar_que_se_guarda(copia, dia_90, "16:30", ahora)


@pytest.mark.parametrize("momento", [time(0, 0), time(10, 0), time(23, 59)])
def test_se_rechaza_una_cita_a_91_dias(copia, momento):
    ahora = datetime.combine(MARTES, momento)
    dia_91 = MARTES + timedelta(days=91)
    assert dia_91.weekday() == 1
    comprobar_rechazo(copia, dia_91, "08:00", "Solo se puede agendar hasta 90 días adelante", ahora)
    assert citas.horas_del_dia(dia_91, ahora) == []


def test_el_horizonte_de_90_dias_sigue_valiendo_al_cambiar_de_anio(copia):
    hoy = date(2040, 12, 4)  # martes; 90 días después ya es 2041
    ahora = datetime.combine(hoy, time(10, 0))
    assert hoy.weekday() == 1 and (hoy + timedelta(days=90)).year == 2041
    comprobar_rechazo(copia, hoy + timedelta(days=91), "11:00", "90 días adelante", ahora)
    comprobar_que_se_guarda(copia, hoy + timedelta(days=90), "11:00", ahora)
