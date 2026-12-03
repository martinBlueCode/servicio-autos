"""Reglas de mantenimiento: km actual, último servicio y siguiente servicio sugerido.

Traduce a código las reglas del README ("Reglas para sugerir el siguiente
servicio") y del skill .claude/skills/ficha/SKILL.md. El paquete sugerido
siempre se busca en servicios.csv; nunca se inventa.
"""

from dataclasses import dataclass

import config

ESCALON_KM = 10_000


def fecha_evento(fila):
    """Fecha del evento: la del servicio si se realizó, la de la cita si es cita."""
    if fila["tipo_registro"] == "SERVICIO_REALIZADO":
        return fila["fecha_servicio"]
    return fila["fecha_cita"]


def historial_auto(historial, id_auto):
    """Registros del auto, del más reciente al más antiguo.

    Orden: fecha del evento descendente; en empate, fecha_registro descendente.
    """
    filas = historial[historial["id_automovil"] == id_auto].copy()
    filas["fecha_evento"] = filas.apply(fecha_evento, axis=1)
    return filas.sort_values(["fecha_evento", "fecha_registro"], ascending=False)


def _limite_iso(hoy=None):
    """Hoy como texto AAAA-MM-DD (las fechas de los CSV son texto ISO y se comparan como texto)."""
    return (hoy or config.hoy()).isoformat()


def registros_con_fecha_futura(filas, hoy=None):
    """Registros imposibles: fecha_registro (o fecha_servicio de un servicio) posterior a hoy.

    Solo la fecha de una cita PROGRAMADA y la próxima visita pueden ser futuras; una visita ya
    registrada no. Estos registros son errores de captura y no se usan para calcular nada.
    """
    limite = _limite_iso(hoy)
    registro_futuro = filas["fecha_registro"] > limite
    servicio_futuro = (filas["tipo_registro"] == "SERVICIO_REALIZADO") & (filas["fecha_servicio"] > limite)
    return filas[registro_futuro | servicio_futuro]


def registro_km(filas, hoy=None):
    """Fila del registro con la fecha_registro más reciente (empate: el mayor km), o None.

    Ignora los registros con fecha futura (ver registros_con_fecha_futura).
    """
    validas = filas.drop(registros_con_fecha_futura(filas, hoy).index)
    if validas.empty:
        return None
    return validas.sort_values(["fecha_registro", "kilometraje"], ascending=False).iloc[0]


def km_registrado(filas, hoy=None):
    """Km del registro más reciente (ver registro_km). None si no hay."""
    fila = registro_km(filas, hoy)
    return None if fila is None else int(fila["kilometraje"])


def km_minimo(registrado):
    """El menor kilometraje que se puede capturar: uno más que el último registrado (0 si no hay ninguno)."""
    return 0 if registrado is None else registrado + 1


def ajustar_km(valor, delta, minimo):
    """Kilometraje después de pulsar + o − (`delta` km), sin bajar de `minimo` ni pasar del tope.

    Con el campo vacío se parte de justo debajo del mínimo, así el primer + ya da un valor válido.
    """
    base = max(minimo - 1, 0) if valor is None else valor
    return min(max(base + delta, minimo), config.KILOMETRAJE_MAXIMO)


def km_actual(filas, km_reportado=None, hoy=None):
    """Kilometraje actual y su origen ('registrado', 'reportado' o None).

    El km que reporta el cliente solo se acepta si no es menor al registrado.
    Regresa (km, origen, aviso); aviso explica si se rechazó el reportado.
    """
    registrado = km_registrado(filas, hoy)
    if km_reportado is not None:
        if registrado is None or km_reportado >= registrado:
            return km_reportado, "reportado", None
        aviso = (
            f"El km reportado ({km_reportado:,}) es menor al último registrado "
            f"({registrado:,}); se usa el registrado."
        )
        return registrado, "registrado", aviso
    if registrado is None:
        return None, None, None
    return registrado, "registrado", None


def ultimo_servicio(filas, hoy=None):
    """Fila del SERVICIO_REALIZADO más reciente por fecha_servicio, o None (ignora fechas futuras)."""
    realizados = filas[
        (filas["tipo_registro"] == "SERVICIO_REALIZADO") & (filas["fecha_servicio"] <= _limite_iso(hoy))
    ]
    if realizados.empty:
        return None
    ordenados = realizados.sort_values(["fecha_servicio", "kilometraje"], ascending=False)
    return ordenados.iloc[0]


def citas_pendientes(filas):
    """Citas PROGRAMADA del auto, de la más próxima a la más lejana."""
    pendientes = filas[(filas["tipo_registro"] == "CITA") & (filas["estado_cita"] == "PROGRAMADA")]
    return pendientes.sort_values(["fecha_cita", "hora_cita"])


@dataclass
class Sugerencia:
    """Resultado del cálculo del siguiente servicio."""

    paquete: dict          # fila de servicios.csv del paquete sugerido
    escalon: int           # km del escalón real (puede ser > ciclo, p. ej. 190,000)
    escalon_en_ciclo: int  # km del paquete dentro del ciclo (p. ej. 30,000)
    siguiente_segun_ultimo: int | None  # N = escalón real del último servicio + 10,000
    vencido: bool
    ciclo: int

    @property
    def paso_por_ciclo(self):
        return self.escalon != self.escalon_en_ciclo


def multiplo_superior(km):
    """Múltiplo de 10,000 inmediatamente superior al km (40,000 → 50,000; 47,000 → 50,000)."""
    return (km // ESCALON_KM) * ESCALON_KM + ESCALON_KM


def escalon_real(km_paquete, km_registrado_servicio, ciclo):
    """Ubica el paquete en su vuelta real: km_paquete + ciclo·n lo más cerca del km registrado.

    Un Olimpo (30,000) hecho a 190,200 km es el escalón 190,000, no el 30,000.
    """
    n = max(0, round((km_registrado_servicio - km_paquete) / ciclo))
    return km_paquete + ciclo * n


def reducir_a_ciclo(escalon, ciclo):
    """Resta el ciclo hasta que el escalón quede dentro del catálogo (190,000 → 30,000)."""
    while escalon > ciclo:
        escalon -= ciclo
    return escalon


def servicio_sugerido(servicios, ultimo, km):
    """Calcula el siguiente paquete para un auto.

    servicios: DataFrame de servicios.csv.
    ultimo: fila del último SERVICIO_REALIZADO (o None si no tiene).
    km: kilometraje actual (entero). Si es None no se puede calcular → regresa None.
    """
    if km is None:
        return None
    ciclo = int(servicios["kilometraje_servicio"].max())

    siguiente = None
    vencido = False
    if ultimo is not None:
        paquete_ultimo = servicios[servicios["id_servicio"] == ultimo["id_servicio"]]
        if paquete_ultimo.empty:
            raise ValueError(f"El servicio {ultimo['id_servicio']} no existe en servicios.csv")
        km_paquete = int(paquete_ultimo.iloc[0]["kilometraje_servicio"])
        siguiente = escalon_real(km_paquete, int(ultimo["kilometraje"]), ciclo) + ESCALON_KM
        vencido = km > siguiente
        escalon = multiplo_superior(km) if vencido else siguiente
    else:
        # Auto sin servicios realizados: múltiplo de 10,000 por encima del km actual
        escalon = multiplo_superior(km)

    en_ciclo = reducir_a_ciclo(escalon, ciclo)
    fila = servicios[servicios["kilometraje_servicio"] == en_ciclo]
    if fila.empty:
        raise ValueError(f"No hay paquete de {en_ciclo:,} km en servicios.csv")
    return Sugerencia(
        paquete=fila.iloc[0].to_dict(),
        escalon=escalon,
        escalon_en_ciclo=en_ciclo,
        siguiente_segun_ultimo=siguiente,
        vencido=vencido,
        ciclo=ciclo,
    )
