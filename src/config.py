"""Configuración general de la app: nombre, carpeta de datos y horario del taller."""

import os
from datetime import date, datetime, time
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

# Nombre que se muestra en el encabezado y en la pestaña del navegador
NOMBRE_APP = "Servicio y mantenimiento martinBlue"
# Parte final del nombre que el encabezado resalta (más grande y en amarillo-naranja)
NOMBRE_MARCA = "martinBlue"

# Carpeta de los CSV. Con la variable de entorno SERVICIO_AUTOS_DATOS se puede
# apuntar a una copia (útil para probar escrituras sin tocar datos/).
CARPETA_DATOS = Path(
    os.environ.get(
        "SERVICIO_AUTOS_DATOS",
        Path(__file__).resolve().parent.parent / "datos",
    )
)

# Copia limpia de los CSV de demostración (con las fechas del día en que se generó). «Resetear datos» la
# recorre en semanas completas hasta la fecha de hoy y la escribe en CARPETA_DATOS (ver demo.py).
CARPETA_DEMO = Path(__file__).resolve().parent.parent / "datos_demo"

# Horario del taller: jornada de 08:00 a 17:00, lunes a sábado,
# con una hora de comida (14:00 a 15:00) en la que no se dan citas.
INICIO_JORNADA = time(8, 0)
FIN_JORNADA = time(17, 0)
INICIO_COMIDA = time(14, 0)
FIN_COMIDA = time(15, 0)
MINUTOS_POR_BLOQUE = 30
DIAS_HABILES = {0, 1, 2, 3, 4, 5}  # lunes=0 … sábado=5 (domingo cerrado)
DIAS_MAXIMOS_ANTICIPACION = 90  # hasta cuántos días adelante se puede agendar una cita
MINUTOS_ESPERA_CLIENTE = 30  # tras la hora de la cita, el cliente que no llegó se da por «no asistió»
KILOMETRAJE_MAXIMO = 999_999  # tope razonable del odómetro al capturar la cita
PASO_KM = 100  # cuánto suman o restan los botones + y − del kilometraje
DIAS_PROXIMA_VISITA = 180  # al registrar un servicio, la próxima visita se calcula a unos 6 meses (180 días)
MAX_CARACTERES_OBSERVACIONES = 120  # largo máximo de las observaciones de un servicio
# Al recibir un auto: con MÁS de estos km desde su último servicio en el taller se avisa «Posible servicio por fuera»
KM_SOSPECHA_SERVICIO_FUERA = 20_000
DESCUENTO_SERVICIO_FUERA = 10  # % de promoción que se ofrece entonces para su siguiente servicio

# Zona horaria del taller: todas las reglas (hoy, horas pasadas, 30 min de espera) usan este reloj,
# no el del servidor, que en la nube suele estar en UTC.
ZONA_HORARIA = ZoneInfo("America/Mexico_City")


def ahora():
    """Fecha y hora actuales del taller (sin zona adjunta, para compararlas con las de los CSV)."""
    return datetime.now(ZONA_HORARIA).replace(tzinfo=None)


def hoy():
    """Fecha de hoy en el taller."""
    return ahora().date()


def _a_minutos(hora):
    return hora.hour * 60 + hora.minute


def bloques_de_cita():
    """Horas en las que se puede dar una cita ('08:00', '08:30', …, '16:30').

    Una cita ocupa un bloque completo, así que el último bloque empieza media
    hora antes del fin de la jornada, y no hay bloques durante la comida.
    """
    bloques = []
    minuto = _a_minutos(INICIO_JORNADA)
    while minuto + MINUTOS_POR_BLOQUE <= _a_minutos(FIN_JORNADA):
        en_comida = _a_minutos(INICIO_COMIDA) <= minuto < _a_minutos(FIN_COMIDA)
        if not en_comida:
            bloques.append(f"{minuto // 60:02d}:{minuto % 60:02d}")
        minuto += MINUTOS_POR_BLOQUE
    return bloques


@cache
def _bloques_validos():
    """Bloques de cita como conjunto; se calcula una sola vez y no en cada consulta."""
    return frozenset(bloques_de_cita())


def es_hora_valida(texto_hora):
    """True si 'HH:MM' es uno de los bloques en los que se dan citas."""
    return texto_hora in _bloques_validos()
