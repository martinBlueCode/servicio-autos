"""Registrar un servicio realizado: reglas, validación y guardado en historial.csv.

Lógica pura (sin Streamlit). Todo parte de una cita: el servicio solo se registra sobre una cita
PROGRAMADA del día de hoy o de un día anterior (si el cliente llega sin cita, primero se le agenda una
para ese momento o una hora futura). Al confirmar se hacen dos cambios en UNA sola escritura:

- se agrega una fila SERVICIO_REALIZADO (fecha de hoy, `id_cita_origen` = la cita, próxima visita a
  config.DIAS_PROXIMA_VISITA días);
- la cita pasa de PROGRAMADA a CUMPLIDA.

Reglas: el kilometraje debe ser mayor que el último registrado del auto (el de su cita incluido); el asesor debe estar activo
(se precarga el de la cita); una cita se cumple una sola vez; ninguna fecha registrada es futura.
Las funciones reciben `ahora` (datetime) en lugar de leer el reloj, para poder probarlas.
"""

import re
from dataclasses import dataclass
from datetime import timedelta

import config
import datos
from citas import (
    ESTADO_PROGRAMADA,
    ErrorCita,
    _PATRON_ID_HISTORIAL,
    _leer_tablas,
    asesores_activos,
    fecha_iso,
    generar_id_historial,
    nombre_asesor,
)
from mantenimiento import km_registrado, ultimo_servicio

TIPO_SERVICIO = "SERVICIO_REALIZADO"
ESTADO_CUMPLIDA = "CUMPLIDA"


@dataclass(frozen=True)
class SospechaPorFuera:
    """El auto recorrió demasiado sin pasar por el taller."""

    km_referencia: int   # contra el que se comparó
    fecha_servicio: str  # del último servicio en el taller (AAAA-MM-DD); "" si nunca ha tenido uno
    diferencia: int      # km de más que trae ahora


def posible_servicio_por_fuera(filas, km_nuevo, hoy):
    """SospechaPorFuera si el auto llega con demasiados km desde la última vez, o None.

    `filas` es el historial del auto. Se compara contra su último servicio realizado en el taller (no contra
    el km de la cita, que ya puede venir alto); si nunca ha tenido uno, contra el último km registrado. Se
    sospecha con MÁS de config.KM_SOSPECHA_SERVICIO_FUERA km de diferencia. Solo avisa: no impide registrar.
    """
    servicio = ultimo_servicio(filas, hoy)
    referencia = km_registrado(filas, hoy) if servicio is None else int(servicio["kilometraje"])
    if referencia is None or km_nuevo - referencia <= config.KM_SOSPECHA_SERVICIO_FUERA:
        return None
    fecha = "" if servicio is None else servicio["fecha_servicio"]
    return SospechaPorFuera(referencia, fecha, km_nuevo - referencia)


# La promoción se recuerda con esta nota en las observaciones del servicio en que se ofreció
NOTA_PROMOCION = f"PROMO {config.DESCUENTO_SERVICIO_FUERA}% SIGUIENTE SERVICIO"
_SEPARADOR_NOTA = " | "
_PATRON_PROMOCION = re.compile(r"(?: \| )?PROMO (\d{1,2})% SIGUIENTE SERVICIO")
# Lo que queda para las notas del asesor cuando hay que agregar la de la promoción
MAX_OBSERVACIONES_CON_PROMOCION = config.MAX_CARACTERES_OBSERVACIONES - len(_SEPARADOR_NOTA + NOTA_PROMOCION)


@dataclass(frozen=True)
class PromocionPendiente:
    """Descuento que el auto tiene para su siguiente servicio."""

    descuento: int       # en %
    fecha_servicio: str  # del servicio en que se ofreció (AAAA-MM-DD)


def sin_nota_de_promocion(observaciones):
    """Las observaciones (en mayúsculas) sin la nota de la promoción."""
    return _PATRON_PROMOCION.sub("", observaciones.upper()).strip()


def con_nota_de_promocion(observaciones):
    """Las observaciones (en mayúsculas) con la nota de la promoción al final, una sola vez."""
    texto = sin_nota_de_promocion(observaciones)
    return f"{texto}{_SEPARADOR_NOTA}{NOTA_PROMOCION}" if texto else NOTA_PROMOCION


def promocion_pendiente(filas, hoy):
    """La PromocionPendiente del auto (`filas` es su historial), o None.

    La recuerda la nota en las observaciones de su ÚLTIMO servicio realizado; al registrarse otro servicio,
    ese pasa a ser el último y la promoción deja de estar pendiente. Aplica el porcentaje que se ofreció.
    """
    servicio = ultimo_servicio(filas, hoy)
    if servicio is None:
        return None
    nota = _PATRON_PROMOCION.search(servicio["observaciones"])
    return None if nota is None else PromocionPendiente(int(nota.group(1)), servicio["fecha_servicio"])


def cita_por_cumplir(historial, id_cita):
    """La fila de la cita PROGRAMADA con ese id, o None si no existe o ya no está programada."""
    fila = historial[(historial["id_historial"] == id_cita) & (historial["tipo_registro"] == "CITA")
                     & (historial["estado_cita"] == ESTADO_PROGRAMADA)]
    return None if fila.empty else fila.iloc[0]


def se_puede_registrar(cita, hoy):
    """True si la cita (fila PROGRAMADA) es de hoy o de un día anterior: ya puede llegar o ya llegó el cliente."""
    fecha = fecha_iso(cita["fecha_cita"])
    return fecha is not None and fecha <= hoy


def proxima_visita(fecha):
    """Fecha estimada de la siguiente visita: unos 6 meses (config.DIAS_PROXIMA_VISITA) después del servicio.

    Si cae en un día que el taller cierra (domingo), se pasa al día hábil siguiente.
    """
    estimada = fecha + timedelta(days=config.DIAS_PROXIMA_VISITA)
    while estimada.weekday() not in config.DIAS_HABILES:
        estimada += timedelta(days=1)
    return estimada


def asesor_para_servicio(asesores, cita):
    """El asesor de la cita si sigue activo; si no, el primer activo (None si no hay activos)."""
    activos = asesores_activos(asesores)
    if cita["id_asesor"] in set(activos["id_asesor"]):
        return cita["id_asesor"]
    return None if activos.empty else activos.iloc[0]["id_asesor"]


def construir_servicio(cita, id_servicio, km, id_asesor, observaciones, ahora, id_historial, promocion=False):
    """Fila de historial.csv (las 15 columnas) del servicio realizado que cumple `cita`.

    No valida ni escribe: eso lo hacen validar_servicio y registrar_servicio. Las columnas de cita van vacías.
    Con `promocion` (se ofreció el descuento para el siguiente servicio) agrega su nota a las observaciones.
    """
    hoy = ahora.date()
    return {
        "id_historial": id_historial,
        "id_automovil": cita["id_automovil"],
        "id_servicio": id_servicio,
        "tipo_registro": TIPO_SERVICIO,
        "fecha_registro": hoy.isoformat(),
        "kilometraje": str(km),
        "fecha_cita": "",
        "hora_cita": "",
        "telefono_contacto": "",
        "estado_cita": "",
        "fecha_servicio": hoy.isoformat(),
        "id_cita_origen": cita["id_historial"],
        "proxima_visita": proxima_visita(hoy).isoformat(),
        "id_asesor": id_asesor,
        "observaciones": con_nota_de_promocion(observaciones) if promocion else observaciones.strip().upper(),
    }


def validar_servicio(t, fila, ahora):
    """Lista de mensajes de error (vacía si el servicio se puede registrar). La misma para la pantalla y el guardado."""
    errores = []
    historial, asesores = t["historial"], t["asesores"]
    hoy = ahora.date()

    if any(isinstance(valor, str) and ("\n" in valor or "\r" in valor) for valor in fila.values()):
        errores.append("Ningún dato del servicio puede llevar saltos de línea.")
    if fila["tipo_registro"] != TIPO_SERVICIO or fila["estado_cita"] != "":
        errores.append("Un servicio nuevo debe ser de tipo SERVICIO_REALIZADO y sin estado de cita.")
    if not _PATRON_ID_HISTORIAL.fullmatch(fila["id_historial"]):
        errores.append("El id del registro debe ser HS- y 5 caracteres en mayúsculas o números.")
    elif fila["id_historial"] in set(historial["id_historial"]):
        errores.append(f"El id {fila['id_historial']} ya existe en historial.csv.")

    # La cita que se cumple: existe, sigue programada, es del auto y ya es hora de atenderla (hoy o antes)
    cita = cita_por_cumplir(historial, fila["id_cita_origen"])
    if cita is None:
        errores.append(
            "Esa cita ya no está programada (alguien la canceló, la marcó como «No asistió» o ya se registró "
            "su servicio). No se cambió nada."
        )
    else:
        if cita["id_automovil"] != fila["id_automovil"]:
            errores.append("La cita no es de este auto.")
        if not se_puede_registrar(cita, hoy):
            errores.append(
                "Esta cita es de un día posterior a hoy; el servicio se registra el día de la cita o después."
            )
        ya_registrado = historial[(historial["tipo_registro"] == TIPO_SERVICIO)
                                  & (historial["id_cita_origen"] == fila["id_cita_origen"])]
        if not ya_registrado.empty:
            errores.append("Esta cita ya tiene un servicio registrado.")

    auto_existe = fila["id_automovil"] in set(t["automoviles"]["id_automovil"])
    if not auto_existe:
        errores.append(f"El auto {fila['id_automovil']} no existe.")

    if fila["id_servicio"] not in set(t["servicios"]["id_servicio"]):
        errores.append(f"El servicio {fila['id_servicio']} no existe en el catálogo de servicios.")

    fila_asesor = asesores[asesores["id_asesor"] == fila["id_asesor"]]
    nombre = nombre_asesor(asesores, fila["id_asesor"])
    if fila_asesor.empty:
        errores.append(f"El asesor {fila['id_asesor']} no existe.")
    elif fila_asesor.iloc[0]["activo"] != "SI":
        errores.append(f"{nombre} está inactivo y no se le pueden asignar registros nuevos.")
    elif fila["fecha_registro"] < fila_asesor.iloc[0]["fecha_alta"]:
        errores.append(f"{nombre} todavía no estaba dado de alta en la fecha del registro.")

    km_texto = fila["kilometraje"]
    if not (km_texto.isascii() and km_texto.isdigit()):
        errores.append("El kilometraje debe ser un número entero, sin vacíos.")
    elif int(km_texto) > config.KILOMETRAJE_MAXIMO:
        errores.append(f"El kilometraje no puede pasar de {config.KILOMETRAJE_MAXIMO:,} km.")
    elif auto_existe:
        registrado = km_registrado(historial[historial["id_automovil"] == fila["id_automovil"]], hoy)
        if registrado is not None and int(km_texto) <= registrado:
            errores.append(f"El kilometraje debe ser mayor que el último registrado ({registrado:,} km).")

    if fila["fecha_registro"] != hoy.isoformat() or fila["fecha_servicio"] != hoy.isoformat():
        errores.append("El servicio se registra con la fecha de hoy.")
    if fila["proxima_visita"] != proxima_visita(hoy).isoformat():
        errores.append(f"La próxima visita debe ser a {config.DIAS_PROXIMA_VISITA} días del servicio.")
    if len(fila["observaciones"]) > config.MAX_CARACTERES_OBSERVACIONES:
        if _PATRON_PROMOCION.search(fila["observaciones"]):
            errores.append(f"Con la nota de la promoción, las observaciones pueden tener hasta "
                           f"{MAX_OBSERVACIONES_CON_PROMOCION} caracteres.")
        else:
            errores.append(f"Las observaciones no pueden pasar de {config.MAX_CARACTERES_OBSERVACIONES} caracteres.")
    return errores


def registrar_servicio(fila, ahora, carpeta=config.CARPETA_DATOS):
    """Valida y guarda el servicio y cumple su cita. Solo debe llamarse después de que el asesor confirmó.

    Con el candado de escritura relee los CSV del disco (sin caché) y revalida justo antes de escribir, así un
    doble clic, o una cita que otra persona canceló un momento antes, no deja un servicio sin cita ni dos
    servicios para la misma cita. Lanza ErrorCita (sin escribir nada) si algo no cumple las reglas.
    """
    with datos.BLOQUEO_ESCRITURA:
        errores = validar_servicio(_leer_tablas(carpeta), fila, ahora)
        if errores:
            raise ErrorCita(errores)
        try:
            datos.registrar_servicio_y_cumplir_cita(fila, fila["id_cita_origen"], carpeta)
        except ValueError as error:
            raise ErrorCita([str(error)]) from error


def id_nuevo(historial):
    """Un id HS- que no exista todavía en el historial."""
    return generar_id_historial(historial["id_historial"])
