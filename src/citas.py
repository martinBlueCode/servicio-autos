"""Agendar citas: reglas de disponibilidad, validación y guardado en historial.csv.

Lógica pura (sin Streamlit) para poder probarla. Todas las funciones que dependen de la
fecha y la hora reciben `ahora` (datetime) en lugar de leer el reloj, así las pruebas
pueden fijar el momento.

Reglas de una cita nueva:
- solo lunes a sábado, en los bloques de config.bloques_de_cita() (nada en la comida);
- nada en fechas ni horas pasadas, y hasta DIAS_MAXIMOS_ANTICIPACION días adelante;
- un asesor no puede tener dos citas en el mismo bloque (ocupan PROGRAMADA y CUMPLIDA;
  CANCELADA y NO_ASISTIO liberan el bloque);
- un auto no puede tener dos citas PROGRAMADA.

Cancelar una cita PROGRAMADA (cancelar_cita) cambia solo su estado a CANCELADA, lo que libera
al auto y al bloque del asesor; la app lo hace únicamente tras la confirmación del asesor.
"""

import re
import secrets
import string
from datetime import date, datetime, timedelta

import pandas as pd

import config
import datos
from mantenimiento import citas_pendientes, km_registrado

ESTADO_PROGRAMADA = "PROGRAMADA"
ESTADOS_QUE_OCUPAN_BLOQUE = frozenset({"PROGRAMADA", "CUMPLIDA"})
MENSAJE_DIA_CERRADO = "Solo se agenda de lunes a sábado; el domingo el taller está cerrado. Elige otro día."
_PATRON_ID_HISTORIAL = re.compile(r"HS-[A-Z0-9]{5}")  # se usa con fullmatch (con `$` pasaba un salto de línea final)
_PATRON_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_PATRON_HORA = re.compile(r"[0-9]{2}:[0-9]{2}")
_ALFABETO_ID = string.ascii_uppercase + string.digits


class ErrorCita(ValueError):
    """La cita no se puede agendar; `errores` trae los mensajes (en español) para el asesor."""

    def __init__(self, errores):
        self.errores = list(errores)
        super().__init__(" ".join(self.errores))


# --------------------------------------------------------------------------- fechas y horas

def _fecha_texto(fecha):
    """21/11/2026 (las fechas de los CSV van como AAAA-MM-DD)."""
    return fecha.strftime("%d/%m/%Y")


def es_dia_habil(fecha):
    """True de lunes a sábado."""
    return fecha.weekday() in config.DIAS_HABILES


def fecha_maxima(hoy):
    """Última fecha en la que se puede agendar."""
    return hoy + timedelta(days=config.DIAS_MAXIMOS_ANTICIPACION)


def horas_del_dia(fecha, ahora):
    """Horas en las que se puede dar cita ese día: los bloques del taller sin las que ya pasaron.

    Domingo, fechas pasadas y fechas fuera del horizonte no tienen horas. Si la fecha es hoy,
    solo quedan los bloques que empiezan después de la hora actual.
    """
    hoy = ahora.date()
    if not es_dia_habil(fecha) or fecha < hoy or fecha > fecha_maxima(hoy):
        return []
    bloques = config.bloques_de_cita()
    if fecha == hoy:
        bloques = [hora for hora in bloques if hora > ahora.strftime("%H:%M")]
    return bloques


def texto_horario():
    """'de 08:00 a 13:30 y de 15:00 a 16:30; de 14:00 a 15:00 es la hora de comida' (sale de config)."""
    bloques = config.bloques_de_cita()
    comida = f"{config.INICIO_COMIDA:%H:%M}"
    mañana = [hora for hora in bloques if hora < comida]
    tarde = [hora for hora in bloques if hora >= f"{config.FIN_COMIDA:%H:%M}"]
    return (
        f"de {mañana[0]} a {mañana[-1]} y de {tarde[0]} a {tarde[-1]}; "
        f"de {comida} a {config.FIN_COMIDA:%H:%M} es la hora de comida"
    )


def fecha_inicial(ahora):
    """Fecha con la que abre el selector: hoy si es hábil y aún quedan bloques; si no, el siguiente día hábil."""
    fecha = ahora.date()
    for _ in range(config.DIAS_MAXIMOS_ANTICIPACION + 8):  # tope: con un horario sin días ni bloques no se cicla
        if horas_del_dia(fecha, ahora):
            return fecha
        fecha += timedelta(days=1)
    raise RuntimeError("No hay ningún día con bloques de cita; revisa el horario en config.py.")


# --------------------------------------------------------------------------- consultas

def bloques_ocupados(historial, id_asesor, fecha):
    """Horas ('HH:MM') en las que el asesor ya tiene una cita que ocupa el bloque ese día."""
    citas = historial[
        (historial["tipo_registro"] == "CITA")
        & (historial["id_asesor"] == id_asesor)
        & (historial["fecha_cita"] == fecha.isoformat())
        & (historial["estado_cita"].isin(ESTADOS_QUE_OCUPAN_BLOQUE))
    ]
    return set(citas["hora_cita"])


def horas_disponibles(historial, id_asesor, fecha, ahora):
    """[(hora, libre)] de las horas del día (las pasadas no aparecen) según el asesor."""
    ocupadas = bloques_ocupados(historial, id_asesor, fecha)
    return [(hora, hora not in ocupadas) for hora in horas_del_dia(fecha, ahora)]


def cita_pendiente_del_auto(historial, id_auto):
    """La cita PROGRAMADA del auto (fila) o None. Un auto no puede tener dos."""
    del_auto = historial[historial["id_automovil"] == id_auto]
    pendientes = citas_pendientes(del_auto)
    return None if pendientes.empty else pendientes.iloc[0]


def asesores_activos(asesores):
    """Solo los activos reciben registros nuevos."""
    return asesores[asesores["activo"] == "SI"]


def nombre_asesor(asesores, id_asesor):
    """Nombre y apellido paterno del asesor; el ID si no se encuentra."""
    fila = asesores[asesores["id_asesor"] == id_asesor]
    if fila.empty:
        return id_asesor
    return f"{fila.iloc[0]['nombre']} {fila.iloc[0]['apellido_paterno']}"


def asesor_sugerido(asesores, historial, ultimo, fecha):
    """(id_asesor, motivo) del asesor que se sugiere para la cita, o (None, None) si no hay activos.

    1. El que atendió el último servicio del auto, si sigue activo.
    2. Si no, el activo con menos citas PROGRAMADA en la fecha elegida.
       Empate: menos PROGRAMADA en total; y si persiste, el orden de asesores.csv.
    """
    activos = asesores_activos(asesores)
    if activos.empty:
        return None, None
    if ultimo is not None and ultimo["id_asesor"] in set(activos["id_asesor"]):
        return ultimo["id_asesor"], "atendió el último servicio de este auto"
    programadas = historial[(historial["tipo_registro"] == "CITA") & (historial["estado_cita"] == ESTADO_PROGRAMADA)]
    del_dia = programadas[programadas["fecha_cita"] == fecha.isoformat()]
    mejor = min(
        enumerate(activos["id_asesor"]),
        key=lambda par: (
            int((del_dia["id_asesor"] == par[1]).sum()),
            int((programadas["id_asesor"] == par[1]).sum()),
            par[0],
        ),
    )
    return mejor[1], "tiene menos citas programadas ese día"


def telefono_del_dueno(t, id_auto):
    """Celular del cliente dueño del auto ('' si no se encuentra)."""
    auto = t["automoviles"][t["automoviles"]["id_automovil"] == id_auto]
    if auto.empty:
        return ""
    dueno = t["clientes"][t["clientes"]["id_cliente"] == auto.iloc[0]["id_cliente"]]
    return "" if dueno.empty else dueno.iloc[0]["telefono_celular"]


def km_por_omision(filas, hoy):
    """Km con el que abre el campo de la cita: el último registrado, o 0 si el auto no tiene historial.

    Nunca queda vacío (un km vacío en historial.csv haría que la app no pueda leer los datos).
    """
    registrado = km_registrado(filas, hoy)
    return 0 if registrado is None else registrado


# --------------------------------------------------------------------------- armado de la fila

def generar_id_historial(existentes, azar=None):
    """HS- + 5 caracteres alfanuméricos en mayúsculas que no estén en `existentes`.

    `azar` (opcional) es una función sin argumentos que regresa los 5 caracteres; sirve para pruebas.
    """
    azar = azar or (lambda: "".join(secrets.choice(_ALFABETO_ID) for _ in range(5)))
    usados = set(existentes)
    for _ in range(1000):
        candidato = f"HS-{azar()}"
        if candidato not in usados:
            return candidato
    raise RuntimeError("No se pudo generar un id_historial único.")


def construir_cita(t, id_auto, fecha, hora, id_asesor, id_servicio, km, ahora, id_historial=None):
    """Fila de historial.csv (las 15 columnas) de una cita PROGRAMADA nueva.

    No valida ni escribe: eso lo hacen validar_cita y agendar_cita. Los campos que no aplican
    a una cita van vacíos. El celular sale del dueño del auto; las observaciones, vacías.
    """
    return {
        "id_historial": id_historial or generar_id_historial(t["historial"]["id_historial"]),
        "id_automovil": id_auto,
        "id_servicio": id_servicio,
        "tipo_registro": "CITA",
        "fecha_registro": ahora.date().isoformat(),
        "kilometraje": str(km),
        "fecha_cita": fecha.isoformat(),
        "hora_cita": hora,
        "telefono_contacto": telefono_del_dueno(t, id_auto),
        "estado_cita": ESTADO_PROGRAMADA,
        "fecha_servicio": "",
        "id_cita_origen": "",
        "proxima_visita": "",
        "id_asesor": id_asesor,
        "observaciones": "",
    }


# --------------------------------------------------------------------------- validación

def fecha_iso(texto):
    """La fecha de un texto AAAA-MM-DD exacto, o None.

    Es estricta a propósito: date.fromisoformat también acepta '20261123' o '2026-W48-1', y ese
    texto escrito en el CSV no coincidiría con las comparaciones por texto (la cita no ocuparía su bloque).
    """
    if not isinstance(texto, str) or not _PATRON_FECHA.fullmatch(texto):
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def _leer_tablas(carpeta):
    """Lee los CSV del disco; si alguno está a medias o ilegible lanza ErrorCita (no se escribe nada)."""
    try:
        return datos.leer_tablas(carpeta)
    except ValueError as error:  # DatosInvalidos, errores de formato de pandas, texto que no es UTF-8
        raise ErrorCita([f"No se pudieron leer los datos, así que no se cambió nada. {error}"]) from error


def validar_cita(t, fila, ahora):
    """Lista de mensajes de error (vacía si la cita se puede agendar).

    Es la misma validación para la interfaz y para el guardado.
    """
    errores = []
    historial, asesores = t["historial"], t["asesores"]
    hoy = ahora.date()

    if any(isinstance(valor, str) and ("\n" in valor or "\r" in valor) for valor in fila.values()):
        errores.append("Ningún dato de la cita puede llevar saltos de línea.")
    if fila["tipo_registro"] != "CITA" or fila["estado_cita"] != ESTADO_PROGRAMADA:
        errores.append("Una cita nueva debe ser de tipo CITA y quedar como PROGRAMADA.")
    if not _PATRON_ID_HISTORIAL.fullmatch(fila["id_historial"]):
        errores.append("El id del registro debe ser HS- y 5 caracteres en mayúsculas o números.")
    elif fila["id_historial"] in set(historial["id_historial"]):
        errores.append(f"El id {fila['id_historial']} ya existe en historial.csv.")

    # Auto, dueño y celular
    auto_existe = fila["id_automovil"] in set(t["automoviles"]["id_automovil"])
    if not auto_existe:
        errores.append(f"El auto {fila['id_automovil']} no existe.")
    else:
        celular = telefono_del_dueno(t, fila["id_automovil"])
        if not re.fullmatch(r"[0-9]{10}", celular):
            errores.append("El celular del dueño debe tener 10 dígitos; corrígelo en clientes.csv.")
        elif fila["telefono_contacto"] != celular:
            errores.append("El celular de contacto debe ser el del dueño del auto.")

    # Servicio del catálogo
    if fila["id_servicio"] not in set(t["servicios"]["id_servicio"]):
        errores.append(f"El servicio {fila['id_servicio']} no existe en el catálogo de servicios.")

    # Asesor activo
    fila_asesor = asesores[asesores["id_asesor"] == fila["id_asesor"]]
    nombre = nombre_asesor(asesores, fila["id_asesor"])
    asesor_valido = not fila_asesor.empty and fila_asesor.iloc[0]["activo"] == "SI"
    if fila_asesor.empty:
        errores.append(f"El asesor {fila['id_asesor']} no existe.")
    elif not asesor_valido:
        errores.append(f"{nombre} está inactivo y no se le pueden asignar citas nuevas.")
    elif fila["fecha_registro"] < fila_asesor.iloc[0]["fecha_alta"]:
        errores.append(f"{nombre} todavía no estaba dado de alta en la fecha del registro.")

    # Kilometraje
    km_texto = fila["kilometraje"]
    if not (km_texto.isascii() and km_texto.isdigit()):
        errores.append("El kilometraje debe ser un número entero, sin vacíos.")
    elif int(km_texto) > config.KILOMETRAJE_MAXIMO:
        errores.append(f"El kilometraje no puede pasar de {config.KILOMETRAJE_MAXIMO:,} km.")
    elif auto_existe:
        registrado = km_registrado(historial[historial["id_automovil"] == fila["id_automovil"]], hoy)
        if registrado is not None and int(km_texto) <= registrado:
            errores.append(f"El kilometraje debe ser mayor que el último registrado ({registrado:,} km).")

    # Fecha de registro: hoy (nunca futura)
    fecha_registro = fecha_iso(fila["fecha_registro"])
    if fecha_registro is None or fecha_registro > hoy:
        errores.append("La fecha de registro no puede ser futura.")

    # Fecha y hora de la cita (reglas 1 a 3)
    fecha = fecha_iso(fila["fecha_cita"])
    hora = fila["hora_cita"]
    if fecha is None:
        errores.append("La fecha de la cita no es válida.")
    elif fecha < hoy:
        errores.append(f"La fecha ya pasó. Elige hoy ({_fecha_texto(hoy)}) o un día posterior.")
    elif fecha > fecha_maxima(hoy):
        errores.append(
            f"Solo se puede agendar hasta {config.DIAS_MAXIMOS_ANTICIPACION} días adelante "
            f"({_fecha_texto(fecha_maxima(hoy))})."
        )
    elif not es_dia_habil(fecha):
        errores.append(MENSAJE_DIA_CERRADO)
    if not _PATRON_HORA.fullmatch(hora):
        errores.append("La hora debe tener el formato HH:MM.")
    elif not config.es_hora_valida(hora):
        errores.append(f"Las citas son cada {config.MINUTOS_POR_BLOQUE} minutos, {texto_horario()}.")
    elif fecha == hoy and hora <= ahora.strftime("%H:%M"):
        errores.append(f"Las {hora} de hoy ya pasaron. Elige una hora posterior a la actual.")

    # Regla 4: un asesor no puede tener dos citas a la misma hora
    if fecha is not None and asesor_valido and hora in bloques_ocupados(historial, fila["id_asesor"], fecha):
        errores.append(
            f"{nombre} ya tiene una cita el {_fecha_texto(fecha)} a las {hora}. Elige otra hora u otro asesor."
        )

    # Regla 5: un auto no puede tener dos citas pendientes
    if auto_existe:
        pendiente = cita_pendiente_del_auto(historial, fila["id_automovil"])
        if pendiente is not None:
            errores.append(
                f"Este auto ya tiene una cita pendiente: {pendiente['fecha_cita']} {pendiente['hora_cita']} con "
                f"{nombre_asesor(asesores, pendiente['id_asesor'])} ({pendiente['id_historial']}). "
                "No se puede agendar otra mientras siga programada."
            )
    return errores


# --------------------------------------------------------------------------- guardado

def agendar_cita(fila, ahora, carpeta=config.CARPETA_DATOS):
    """Valida y guarda la cita en historial.csv. Solo debe llamarse después de que el usuario confirmó.

    Con el candado de escritura, relee los CSV del disco (sin caché) y revalida justo antes de
    escribir: así dos asesores que vieron libre el mismo bloque, o un doble clic, no duplican la cita.
    Lanza ErrorCita (sin escribir nada) si algo no cumple las reglas.
    """
    with datos.BLOQUEO_ESCRITURA:
        errores = validar_cita(_leer_tablas(carpeta), fila, ahora)
        if errores:
            raise ErrorCita(errores)
        try:
            datos.agregar_fila_historial(fila, carpeta)
        except ValueError as error:  # la fila no se pudo armar como línea de CSV
            raise ErrorCita([str(error)]) from error


# --------------------------------------------------------------------------- cancelar

ESTADO_CANCELADA = "CANCELADA"


def _validar_cancelacion(historial, id_historial):
    """Mensajes de por qué no se puede cancelar la cita (lista vacía si se puede)."""
    fila = historial[historial["id_historial"] == id_historial]
    if fila.empty:
        return [f"No se encontró la cita {id_historial}."]
    fila = fila.iloc[0]
    if fila["tipo_registro"] != "CITA" or fila["estado_cita"] != ESTADO_PROGRAMADA:
        return [f"La cita {id_historial} ya no está programada (estado: {fila['estado_cita'] or 'sin estado'}), "
                "así que no se puede cancelar."]
    return []


def vista_cancelacion(id_historial, carpeta=config.CARPETA_DATOS):
    """(linea_actual, linea_nueva) de la cita tal como está y como quedaría cancelada. No escribe nada."""
    errores = _validar_cancelacion(_leer_tablas(carpeta)["historial"], id_historial)
    if errores:
        raise ErrorCita(errores)
    try:
        return datos.vista_cambio_de_estado(id_historial, ESTADO_PROGRAMADA, ESTADO_CANCELADA, carpeta)
    except ValueError as error:
        raise ErrorCita([str(error)]) from error


def cancelar_cita(id_historial, carpeta=config.CARPETA_DATOS):
    """Cambia la cita PROGRAMADA a CANCELADA en historial.csv. Solo debe llamarse después de que el usuario confirmó.

    Solo cambia el estado de esa fila: no borra nada ni toca otras filas. Al dejar de estar PROGRAMADA,
    el auto puede agendar otra cita y el asesor recupera ese bloque. Con el candado de escritura relee
    el disco y revalida, así un doble clic o dos asesores no la cancelan dos veces.
    Lanza ErrorCita (sin escribir nada) si la cita ya no se puede cancelar.
    """
    with datos.BLOQUEO_ESCRITURA:
        errores = _validar_cancelacion(_leer_tablas(carpeta)["historial"], id_historial)
        if errores:
            raise ErrorCita(errores)
        try:
            datos.cambiar_estado_cita(id_historial, ESTADO_PROGRAMADA, ESTADO_CANCELADA, carpeta)
        except ValueError as error:
            raise ErrorCita([str(error)]) from error


# --------------------------------------------------------------------------- no asistió

ESTADO_NO_ASISTIO = "NO_ASISTIO"


def _hora_limite(fila):
    """Momento (datetime) en que la cita se da por «no asistió»: su hora más la espera del cliente. None si no es válida."""
    fecha = fecha_iso(fila["fecha_cita"])
    if fecha is None or not _PATRON_HORA.fullmatch(fila["hora_cita"]):
        return None
    try:
        inicio = datetime.combine(fecha, datetime.strptime(fila["hora_cita"], "%H:%M").time())
    except ValueError:  # hora como 25:99
        return None
    return inicio + timedelta(minutes=config.MINUTOS_ESPERA_CLIENTE)


def citas_sin_atender(historial, ahora):
    """Citas PROGRAMADA a las que el cliente no llegó: ya pasó su hora más la espera del cliente (30 min).

    Regresa las filas ordenadas por fecha y hora. Las citas con fecha u hora ilegibles no se incluyen
    (se ven aparte como cita pendiente con aviso).
    """
    pendientes = historial[(historial["tipo_registro"] == "CITA") & (historial["estado_cita"] == ESTADO_PROGRAMADA)]
    if pendientes.empty:
        return pendientes
    limites = pendientes.apply(_hora_limite, axis=1)
    vencidas = pendientes[limites.notna() & (limites <= ahora)]
    return vencidas.sort_values(["fecha_cita", "hora_cita"])


def _programadas_con_limite(historial):
    """(citas PROGRAMADA, momento límite de cada una). El límite es None si su fecha u hora no se pueden leer."""
    programadas = historial[(historial["tipo_registro"] == "CITA") & (historial["estado_cita"] == ESTADO_PROGRAMADA)]
    if programadas.empty:
        return programadas, pd.Series(dtype="datetime64[ns]")
    return programadas, programadas.apply(_hora_limite, axis=1)


def citas_por_atender(historial, ahora):
    """Citas PROGRAMADA que todavía no vencen, de la más próxima a la más lejana (fecha y hora).

    Es lo contrario de `citas_sin_atender`: una cita sigue vigente hasta que pasan 30 minutos de su hora
    (el cliente aún puede llegar). Las de fecha u hora ilegible no se incluyen; ver `citas_ilegibles`.
    """
    programadas, limites = _programadas_con_limite(historial)
    if programadas.empty:
        return programadas
    vigentes = programadas[limites.notna() & (limites > ahora)]
    return vigentes.sort_values(["fecha_cita", "hora_cita"])


def citas_en_lista(historial, ahora):
    """Las de la sección «Citas pendientes», por fecha y hora: las que no vencen y las de hoy que ya vencieron.

    Las de hoy se quedan aunque haya pasado su hora porque el cliente todavía puede llegar y se le recibe el auto.
    Las de días anteriores no salen: la app las pasa a «No asistió» (`cerrar_citas_de_dias_anteriores`).
    """
    vencidas = citas_sin_atender(historial, ahora)
    de_hoy = vencidas[vencidas["fecha_cita"] == ahora.date().isoformat()]
    por_atender = citas_por_atender(historial, ahora)
    if de_hoy.empty:
        return por_atender
    return pd.concat([de_hoy, por_atender]).sort_values(["fecha_cita", "hora_cita"])


def citas_ilegibles(historial):
    """Citas PROGRAMADA cuya fecha u hora no se pueden leer: no se pueden ordenar ni saber si vencieron."""
    programadas, limites = _programadas_con_limite(historial)
    return programadas[limites.isna()] if not programadas.empty else programadas


def marcar_no_asistio(ids_historial, ahora, carpeta=config.CARPETA_DATOS):
    """Pasa las citas indicadas de PROGRAMADA a NO_ASISTIO. Solo debe llamarse después de que el asesor confirmó.

    Solo cambia el estado de esas filas; no borra ni agrega nada. Con el candado de escritura relee el disco y
    revalida que cada una siga PROGRAMADA y ya haya vencido: así una cita que otro asesor canceló un momento
    antes, o una a la que el cliente sí llegó, no se marca por error. Es todo o nada: si una ya no aplica,
    lanza ErrorCita y no escribe nada.
    """
    ids = list(ids_historial)
    with datos.BLOQUEO_ESCRITURA:
        vigentes = set(citas_sin_atender(_leer_tablas(carpeta)["historial"], ahora)["id_historial"])
        sobran = [i for i in ids if i not in vigentes]
        if not ids or sobran:
            raise ErrorCita([
                "Estas citas ya no están pendientes de marcar (alguien las cambió o aún no vencen): "
                + (", ".join(sobran) or "ninguna cita elegida") + ". No se cambió nada; revisa la lista de nuevo."
            ])
        try:
            datos.cambiar_estados_citas([(i, ESTADO_PROGRAMADA, ESTADO_NO_ASISTIO) for i in ids], carpeta)
        except ValueError as error:
            raise ErrorCita([str(error)]) from error


def citas_de_dias_anteriores(historial, ahora):
    """Citas PROGRAMADA de antes de hoy: su día ya terminó y nadie registró que el cliente llegara."""
    vencidas = citas_sin_atender(historial, ahora)
    if vencidas.empty:
        return vencidas
    return vencidas[vencidas["fecha_cita"] < ahora.date().isoformat()]


def cerrar_citas_de_dias_anteriores(ahora, carpeta=config.CARPETA_DATOS):
    """Pasa a NO_ASISTIO las citas de días anteriores que siguen PROGRAMADA, sin pedir confirmación.

    Las de hoy no se tocan (el cliente todavía puede llegar) ni las de fecha u hora ilegible. Solo cambia el
    estado de esas filas, en una sola escritura. Lee y escribe con el candado de escritura, así dos personas
    que entran a la vez no chocan. Regresa las filas que marcó (como estaban antes); si no hay, no escribe.
    """
    with datos.BLOQUEO_ESCRITURA:
        pasadas = citas_de_dias_anteriores(_leer_tablas(carpeta)["historial"], ahora)
        if not pasadas.empty:
            try:
                datos.cambiar_estados_citas(
                    [(i, ESTADO_PROGRAMADA, ESTADO_NO_ASISTIO) for i in pasadas["id_historial"]], carpeta)
            except ValueError as error:
                raise ErrorCita([str(error)]) from error
    return pasadas
