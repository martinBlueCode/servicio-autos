"""Clientes a recuperar: autos que dejaron de venir a la agencia y a los que conviene llamar.

Lógica pura (sin Streamlit) para poder probarla. Un auto entra en la lista si:
- NO tiene ninguna cita PROGRAMADA (si la tuviera, ya está en camino y tampoco se podría agendar otra);
- tiene al menos un servicio realizado (de ahí se cuentan los días);
- su próxima visita ya pasó, o la última cita que agendó terminó en NO_ASISTIO;
- desde su último servicio pasaron al menos DIAS_MINIMOS días (6 meses).

Los días de retraso se cuentan desde el último día que el auto fue a la agencia a hacer un servicio
(fecha_servicio del último SERVICIO_REALIZADO), no desde la fecha de próxima visita.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from busqueda import nombre_completo
from citas import fecha_iso
from mantenimiento import (
    historial_auto,
    km_actual,
    servicio_sugerido,
    ultimo_servicio,
)

# Días desde el último servicio a partir de los cuales un auto cuenta como «no ha regresado» (6 meses)
DIAS_MINIMOS = 180
# Pasados 2 años sin venir (más de 730 días) el auto se considera perdido: va en su propia lista
DIAS_PERDIDO = 730


@dataclass
class ClienteARecuperar:
    """Un auto por recuperar con todo lo que el asesor necesita ver para llamar al cliente."""

    id_automovil: str
    id_cliente: str
    cliente: str
    celular: str
    modelo: str
    anio: str
    placas: str
    ultima_visita: date       # fecha del último servicio realizado
    ultimo_servicio: str      # nombre de la montaña del último servicio
    km: int | None            # último kilometraje registrado del auto
    dias_retraso: int         # días desde la última visita
    servicio_toca: str | None  # montaña que le toca; None si no se pudo calcular
    vencido: bool             # el km actual ya rebasó el del siguiente servicio
    proxima_visita: date | None
    no_asistio: bool          # su última cita terminó en NO_ASISTIO


def separar(lista):
    """Divide la lista en (por recuperar, perdidos): de 6 meses a 2 años, y más de 2 años. Conserva el orden."""
    por_recuperar = [c for c in lista if c.dias_retraso <= DIAS_PERDIDO]
    perdidos = [c for c in lista if c.dias_retraso > DIAS_PERDIDO]
    return por_recuperar, perdidos


def _no_asistio_ultima_cita(filas):
    """True si la cita más reciente del auto (por fecha y hora) terminó en NO_ASISTIO."""
    del_tipo_cita = filas[filas["tipo_registro"] == "CITA"]
    if del_tipo_cita.empty:
        return False
    ultima = del_tipo_cita.sort_values(["fecha_cita", "hora_cita"]).iloc[-1]
    return ultima["estado_cita"] == "NO_ASISTIO"


def clientes_a_recuperar(t, hoy):
    """Autos por recuperar, del que más días lleva sin venir al que menos (solo los de 6 meses o más).

    t: diccionario de tablas de datos.leer_tablas(). hoy: fecha de hoy en el taller.
    """
    clientes = {f["id_cliente"]: f for _, f in t["clientes"].iterrows()}
    modelos = dict(zip(t["modelos"]["id_modelo"], t["modelos"]["modelo"]))
    montanas = dict(zip(t["servicios"]["id_servicio"], t["servicios"]["montana"]))
    # Con tipo object pandas es varias veces más rápido que con el tipo de texto de los CSV (son miles de filas)
    por_auto = {id_auto: grupo for id_auto, grupo in t["historial"].astype(object).groupby("id_automovil")}
    corte = (hoy - timedelta(days=DIAS_MINIMOS)).isoformat()  # servicios de esta fecha o antes ya cumplen el retraso

    resultado = []
    for _, auto in t["automoviles"].iterrows():
        id_auto = auto["id_automovil"]
        if id_auto not in por_auto:
            continue
        grupo = por_auto[id_auto]
        if (grupo["estado_cita"] == "PROGRAMADA").any():
            continue  # ya tiene cita programada
        servicios_hechos = grupo.loc[grupo["tipo_registro"] == "SERVICIO_REALIZADO", "fecha_servicio"]
        if not (servicios_hechos <= corte).any():
            continue  # sin servicios o con una visita reciente: todavía no hay retraso que mostrar
        filas = historial_auto(grupo, id_auto)
        ultimo = ultimo_servicio(filas, hoy)
        fecha_ultimo = fecha_iso(ultimo["fecha_servicio"]) if ultimo is not None else None
        if fecha_ultimo is None:
            continue
        dias = (hoy - fecha_ultimo).days
        if dias < DIAS_MINIMOS:
            continue

        proxima = fecha_iso(ultimo["proxima_visita"])
        no_asistio = _no_asistio_ultima_cita(filas)
        if not ((proxima is not None and proxima < hoy) or no_asistio):
            continue  # su próxima visita todavía no pasa

        kilometraje = km_actual(filas, hoy=hoy)[0]
        toca, vencido = None, False
        if kilometraje is not None:
            try:
                sugerencia = servicio_sugerido(t["servicios"], ultimo, kilometraje)
            except ValueError:  # un id_servicio del historial que no está en servicios.csv
                sugerencia = None
            if sugerencia is not None:
                toca, vencido = sugerencia.paquete["montana"], sugerencia.vencido

        dueno = clientes.get(auto["id_cliente"])
        resultado.append(ClienteARecuperar(
            id_automovil=id_auto,
            id_cliente=auto["id_cliente"],
            cliente=nombre_completo(dueno) if dueno is not None else f"Cliente no encontrado ({auto['id_cliente']})",
            celular=dueno["telefono_celular"] if dueno is not None else "",
            modelo=modelos.get(auto["id_modelo"], f"Modelo no encontrado ({auto['id_modelo']})"),
            anio=auto["anio"],
            placas=auto["placas"],
            ultima_visita=fecha_ultimo,
            ultimo_servicio=montanas.get(ultimo["id_servicio"], ultimo["id_servicio"]),
            km=kilometraje,
            dias_retraso=dias,
            servicio_toca=toca,
            vencido=vencido,
            proxima_visita=proxima,
            no_asistio=no_asistio,
        ))
    # Más días sin venir primero; en empate, por cliente para que el orden sea siempre el mismo
    return sorted(resultado, key=lambda c: (-c.dias_retraso, c.cliente, c.id_automovil))
