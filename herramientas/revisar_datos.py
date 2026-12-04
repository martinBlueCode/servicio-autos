"""Revisa la consistencia de datos/historial.csv.

Validaciones:
  1. Ningún SERVICIO_REALIZADO tiene fecha futura (fecha_servicio ni fecha_registro).
  2. El kilometraje de cada auto nunca baja (en orden cronológico de fecha_registro).
  3. Cada id_automovil existe en automoviles.csv y cada id_servicio en servicios.csv.

Uso:
    python herramientas/revisar_datos.py

Código de salida: 0 si todo está bien, 1 si hay errores.
Solo lee los CSV; nunca los modifica.
"""

import csv
import sys
from datetime import date
from pathlib import Path

# Se usa el mismo reloj que la app (hora de Ciudad de México), no el de la máquina que ejecuta la revisión
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import config  # noqa: E402

# Carpeta datos/ relativa a este archivo, para que funcione desde cualquier directorio
CARPETA_DATOS = Path(__file__).resolve().parent.parent / "datos"


def leer_csv(nombre):
    """Lee un CSV de datos/ y regresa una lista de diccionarios (una por fila)."""
    with open(CARPETA_DATOS / nombre, encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def leer_fecha(texto):
    """Convierte 'AAAA-MM-DD' a date; regresa None si viene vacía o mal escrita."""
    try:
        return date.fromisoformat(texto.strip())
    except (ValueError, AttributeError):
        return None


def revisar_fechas_futuras(historial, hoy):
    """Los servicios realizados no pueden tener fecha_servicio ni fecha_registro futura."""
    errores = []
    for fila in historial:
        if fila["tipo_registro"] != "SERVICIO_REALIZADO":
            continue
        for columna in ("fecha_servicio", "fecha_registro"):
            texto = fila[columna]
            fecha = leer_fecha(texto)
            if fecha is None:
                errores.append(f"{fila['id_historial']}: {columna} vacía o inválida ('{texto}')")
            elif fecha > hoy:
                errores.append(f"{fila['id_historial']}: {columna} {fecha} es futura (hoy es {hoy})")
    return errores


def revisar_kilometraje(historial):
    """El kilometraje de cada auto no puede bajar con el tiempo."""
    errores = []
    registros_por_auto = {}
    for posicion, fila in enumerate(historial):
        km_texto = fila["kilometraje"].strip()
        if not km_texto.isdigit():
            errores.append(f"{fila['id_historial']}: kilometraje vacío o inválido ('{km_texto}')")
            continue
        fecha = leer_fecha(fila["fecha_registro"])
        if fecha is None:
            continue  # sin fecha no se puede ordenar; se reporta en otra validación
        # La posición en el archivo desempata registros del mismo día
        registros_por_auto.setdefault(fila["id_automovil"], []).append(
            (fecha, posicion, int(km_texto), fila["id_historial"])
        )

    for id_auto, registros in registros_por_auto.items():
        registros.sort()
        for anterior, actual in zip(registros, registros[1:]):
            if actual[2] < anterior[2]:
                errores.append(
                    f"{id_auto}: el km bajó de {anterior[2]:,} ({anterior[3]}, {anterior[0]}) "
                    f"a {actual[2]:,} ({actual[3]}, {actual[0]})"
                )
    return errores


def revisar_ids(historial, ids_autos, ids_servicios):
    """Cada id_automovil e id_servicio del historial debe existir en su catálogo."""
    errores = []
    for fila in historial:
        if fila["id_automovil"] not in ids_autos:
            errores.append(
                f"{fila['id_historial']}: id_automovil '{fila['id_automovil']}' no existe en automoviles.csv"
            )
        if fila["id_servicio"] not in ids_servicios:
            errores.append(
                f"{fila['id_historial']}: id_servicio '{fila['id_servicio']}' no existe en servicios.csv"
            )
    return errores


def main():
    # En Windows la consola puede no usar UTF-8; así se ven bien los acentos
    sys.stdout.reconfigure(encoding="utf-8")

    historial = leer_csv("historial.csv")
    ids_autos = {fila["id_automovil"] for fila in leer_csv("automoviles.csv")}
    ids_servicios = {fila["id_servicio"] for fila in leer_csv("servicios.csv")}
    hoy = config.hoy()

    revisiones = [
        ("Servicios realizados sin fecha futura", revisar_fechas_futuras(historial, hoy)),
        ("Kilometraje que nunca baja", revisar_kilometraje(historial)),
        ("IDs existentes en automóviles y servicios", revisar_ids(historial, ids_autos, ids_servicios)),
    ]

    print(f"Revisando historial.csv ({len(historial)} registros)\n")
    total_errores = 0
    for titulo, errores in revisiones:
        if errores:
            print(f"[ERROR] {titulo}: {len(errores)} problema(s)")
            for error in errores:
                print(f"    - {error}")
        else:
            print(f"[OK]    {titulo}")
        total_errores += len(errores)

    print()
    if total_errores:
        print(f"Se encontraron {total_errores} problema(s) en historial.csv.")
        return 1
    print("historial.csv está correcto.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
