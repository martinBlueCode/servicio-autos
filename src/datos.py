"""Lectura de los CSV de datos/ y escritura mínima en ellos.

La app solo escribe de estas maneras, siempre después de que el usuario confirmó el cambio y con el archivo reemplazado de un solo paso:
- agregar una fila al final de historial.csv;
- cambiar el estado de citas ya existentes (el resto del archivo queda byte por byte igual);
- registrar un servicio realizado: agregar su fila y pasar su cita a CUMPLIDA en la misma escritura;
- dar de alta un cliente nuevo: agregar una fila al final de clientes.csv, automoviles.csv e historial.csv (todo o nada).
Nunca reordena ni borra filas, y no toca los demás CSV. («Resetear datos», en demo.py, es lo único que los reemplaza.)

Con una base activa (usar_base; ver datos_supabase.py) estas mismas funciones leen y escriben en ella y no en los
CSV, siempre que no se les pida otra carpeta.
"""

import csv
import io
import os
import tempfile
import threading
import time
from pathlib import Path

import pandas as pd

from config import CARPETA_DATOS

if os.name == "nt":
    import msvcrt
else:
    import fcntl

# El candado vive en la carpeta temporal del sistema (no en datos/, para no ensuciarla)
RUTA_CANDADO = Path(tempfile.gettempdir()) / "servicio_autos_historial.lock"
SEGUNDOS_ESPERA_CANDADO = 10
INTENTOS_REEMPLAZO = 6  # en Windows, os.replace falla un instante si otro hilo está leyendo el archivo


def _tomar_archivo(archivo):
    """Pide el bloqueo del archivo al sistema; reintenta hasta SEGUNDOS_ESPERA_CANDADO segundos."""
    limite = time.monotonic() + SEGUNDOS_ESPERA_CANDADO
    while True:
        try:
            if os.name == "nt":
                archivo.seek(0)
                msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(archivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError:
            if time.monotonic() >= limite:
                raise OSError("Otro programa está guardando en historial.csv; no se escribió nada. Intenta de nuevo.")
            time.sleep(0.05)


def _soltar_archivo(archivo):
    if os.name == "nt":
        archivo.seek(0)
        msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(archivo.fileno(), fcntl.LOCK_UN)


class _CandadoEscritura:
    """Candado de escritura de historial.csv, válido entre hilos Y entre procesos.

    Streamlit atiende cada sesión en su propio hilo (threading.Lock), pero dos procesos sobre la misma
    carpeta —dos `streamlit run`, un script— se protegen con un archivo de bloqueo del sistema operativo.
    Se usa con `with BLOQUEO_ESCRITURA:`.
    """

    def __init__(self):
        self._hilos = threading.Lock()
        self._archivo = None

    def __enter__(self):
        self._hilos.acquire()
        try:
            self._archivo = open(RUTA_CANDADO, "a+b")
            _tomar_archivo(self._archivo)
        except BaseException:
            self._cerrar()
            self._hilos.release()
            raise
        return self

    def __exit__(self, *_):
        try:
            _soltar_archivo(self._archivo)
        finally:
            self._cerrar()
            self._hilos.release()

    def _cerrar(self):
        if self._archivo is not None:
            self._archivo.close()
            self._archivo = None


BLOQUEO_ESCRITURA = _CandadoEscritura()

ARCHIVOS = {
    "clientes": "clientes.csv",
    "automoviles": "automoviles.csv",
    "modelos": "modelos.csv",
    "servicios": "servicios.csv",
    "historial": "historial.csv",
    "asesores": "asesores.csv",
    "precios": "precios_servicios.csv",
}


# Base de datos que sustituye a los CSV de CARPETA_DATOS (ver datos_supabase.py). None: se usan los CSV.
_base = None


def usar_base(base):
    """Activa una base de datos en lugar de los CSV (None para volver a los CSV)."""
    global _base
    _base = base


def _base_para(carpeta):
    """La base activa si piden los datos de siempre; None si se usan CSV (o piden otra carpeta, como las pruebas)."""
    return _base if carpeta == CARPETA_DATOS else None


def firma_datos(carpeta=CARPETA_DATOS):
    """Fecha de modificación de cada CSV: sirve de llave de caché para que la
    app recargue los datos sola cuando un archivo cambia en disco."""
    if base := _base_para(carpeta):
        return base.firma_datos()
    return tuple((carpeta / archivo).stat().st_mtime_ns for archivo in ARCHIVOS.values())


class DatosInvalidos(ValueError):
    """Un CSV trae un valor que no se puede leer (por ejemplo, un kilometraje vacío)."""


def _a_entero(tabla, archivo, columna, columna_id):
    """Convierte una columna de texto a entero.

    Si hay celdas vacías o que no son números enteros, no revienta con un error de pandas:
    avisa en qué archivo y en qué filas (por su ID) está el problema.
    """
    numeros = pd.to_numeric(tabla[columna], errors="coerce")
    malos = numeros.isna() | (numeros % 1 != 0)
    if malos.any():
        ids = ", ".join(tabla.loc[malos, columna_id].head(5).replace("", "(sin ID)"))
        raise DatosInvalidos(
            f"{archivo}: «{columna}» está vacío o no es un número entero en {int(malos.sum())} fila(s) "
            f"(p. ej. {ids})."
        )
    return numeros.astype("int64")


def leer_tablas(carpeta=CARPETA_DATOS):
    """Lee los 7 CSV y regresa un diccionario {nombre: DataFrame}.

    Todo se lee como texto (para no perder ceros a la izquierda en teléfonos
    ni convertir celdas vacías en NaN); solo los kilometrajes y los precios pasan a entero.
    Si un kilometraje no se puede convertir, lanza DatosInvalidos con el detalle.
    """
    if base := _base_para(carpeta):
        return base.leer_tablas()
    tablas = {}
    for nombre, archivo in ARCHIVOS.items():
        tablas[nombre] = pd.read_csv(
            carpeta / archivo,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8",
        )
    tablas["historial"]["kilometraje"] = _a_entero(
        tablas["historial"], ARCHIVOS["historial"], "kilometraje", "id_historial")
    tablas["servicios"]["kilometraje_servicio"] = _a_entero(
        tablas["servicios"], ARCHIVOS["servicios"], "kilometraje_servicio", "id_servicio")
    tablas["precios"]["precio_mxn"] = _a_entero(
        tablas["precios"], ARCHIVOS["precios"], "precio_mxn", "id_servicio")
    return tablas


def columnas_historial(carpeta=CARPETA_DATOS):
    """Columnas de historial.csv en el orden del encabezado (lee solo la primera línea)."""
    with open(carpeta / ARCHIVOS["historial"], encoding="utf-8", newline="") as archivo:
        return next(csv.reader(archivo))


def linea_csv(fila, columnas):
    """La fila como una línea de CSV (comas, comillas solo si hacen falta, fin de línea LF).

    La vista previa de confirmación y el guardado usan esta misma función, así lo que
    el usuario ve es exactamente lo que se escribe.
    """
    if set(fila) != set(columnas):
        raise ValueError("La fila no tiene exactamente las columnas del CSV.")
    if any("\n" in str(valor) or "\r" in str(valor) for valor in fila.values()):
        raise ValueError("Ningún dato de la fila puede llevar saltos de línea: dejarían el CSV sin poder modificarse.")
    salida = io.StringIO()
    csv.writer(salida, lineterminator="\n", quoting=csv.QUOTE_MINIMAL).writerow(
        [fila[columna] for columna in columnas])
    return salida.getvalue()


def _reemplazar(origen, destino):
    """os.replace con unos reintentos: en Windows falla un instante si otro hilo está leyendo el archivo."""
    for intento in range(INTENTOS_REEMPLAZO):
        try:
            os.replace(origen, destino)
            return
        except PermissionError:
            if intento == INTENTOS_REEMPLAZO - 1:
                raise
            time.sleep(0.05 * (intento + 1))


def _escribir_historial(texto, carpeta):
    """Reemplaza historial.csv por `texto` de un solo paso: escribe un archivo temporal en la misma carpeta
    y lo cambia por el original (os.replace). Si algo falla, el original queda intacto y se borra el temporal."""
    ruta = carpeta / ARCHIVOS["historial"]
    temporal = ruta.with_name(ruta.name + ".tmp")
    try:
        with open(temporal, "w", encoding="utf-8", newline="") as archivo:  # newline="": Windows no cambia \n por \r\n
            archivo.write(texto)
            archivo.flush()
            os.fsync(archivo.fileno())
        _reemplazar(temporal, ruta)
    except OSError:
        temporal.unlink(missing_ok=True)
        raise


def agregar_fila_historial(fila, carpeta=CARPETA_DATOS):
    """Agrega UNA fila al final de historial.csv sin tocar el resto del archivo.

    No usa DataFrame.to_csv: así las filas existentes quedan byte por byte igual. Escribe el archivo
    nuevo en uno temporal y lo cambia por el original en un solo paso, así un corte a mitad de la
    escritura no deja una fila a medias.
    Quien llama debe tener BLOQUEO_ESCRITURA y haber validado y confirmado la fila.
    """
    if base := _base_para(carpeta):
        base.agregar_fila_historial(fila)
        return
    ruta = carpeta / ARCHIVOS["historial"]
    try:
        linea = linea_csv(fila, columnas_historial(carpeta))
        with open(ruta, encoding="utf-8", newline="") as archivo:
            texto = archivo.read()
        if texto and not texto.endswith("\n"):
            texto += "\n"  # si el archivo no termina en salto de línea, se agrega uno antes de la fila nueva
        _escribir_historial(texto + linea, carpeta)
    except OSError as error:
        raise OSError(
            "No se pudo guardar en historial.csv (¿está abierto en otro programa o "
            f"sincronizándose?). No se escribió nada. Detalle: {error}"
        ) from error


def escribir_varios(textos, carpeta=CARPETA_DATOS):
    """Reemplaza varios CSV por `textos` ({archivo: contenido}) con archivos temporales y os.replace.

    Primero escribe todos los temporales; si al cambiarlos por los originales uno falla, devuelve los que ya
    había cambiado. Así quedan todos nuevos o todos como estaban. Quien llama debe tener BLOQUEO_ESCRITURA.
    """
    if base := _base_para(carpeta):
        base.reemplazar_todo(textos)
        return
    originales = {}
    for archivo in textos:
        ruta = carpeta / archivo
        originales[archivo] = ruta.read_bytes() if ruta.exists() else None
    temporales = {}
    try:
        for archivo, texto in textos.items():  # primero todo a temporales: si algo falla aquí, no se cambió nada
            temporal = (carpeta / archivo).with_name(archivo + ".tmp")
            temporales[archivo] = temporal
            with open(temporal, "w", encoding="utf-8", newline="") as f:
                f.write(texto)
                f.flush()
                os.fsync(f.fileno())
        cambiados = []
        try:
            for archivo, temporal in temporales.items():
                _reemplazar(temporal, carpeta / archivo)
                cambiados.append(archivo)
        except OSError:
            for archivo in cambiados:  # a mitad de camino: se vuelve a como estaba
                original = originales[archivo]
                if original is not None:
                    (carpeta / archivo).write_bytes(original)
            raise
    finally:
        for temporal in temporales.values():
            temporal.unlink(missing_ok=True)


def agregar_alta(cliente, auto, cita, carpeta=CARPETA_DATOS):
    """Agrega UNA fila al final de clientes.csv, automoviles.csv e historial.csv, las tres o ninguna.

    Las filas existentes quedan byte por byte igual. El orden (cliente, auto, cita) hace que quien lea a la
    mitad nunca vea una fila que apunte a otra que todavía no existe. Quien llama debe tener
    BLOQUEO_ESCRITURA y haber validado y confirmado las filas.
    """
    if base := _base_para(carpeta):
        base.agregar_alta(cliente, auto, cita)
        return
    try:
        textos = {}
        for tabla, fila in (("clientes", cliente), ("automoviles", auto), ("historial", cita)):
            archivo = ARCHIVOS[tabla]
            with open(carpeta / archivo, encoding="utf-8", newline="") as f:
                texto = f.read()
            if "\r" in texto:
                raise ValueError(f"{archivo} usa fines de línea de Windows (CRLF); la app no lo modifica para no alterarlo.")
            columnas = next(csv.reader(io.StringIO(texto, newline="")))
            if not texto.endswith("\n"):
                texto += "\n"
            textos[archivo] = texto + linea_csv(fila, columnas)
        escribir_varios(textos, carpeta)
    except OSError as error:
        raise OSError(
            "No se pudo guardar el cliente nuevo (¿hay un CSV abierto en otro programa o "
            f"sincronizándose?). No se escribió nada. Detalle: {error}"
        ) from error


def _lineas_y_columnas(texto):
    """Líneas de historial.csv (sin su fin de línea) y sus columnas. ValueError si no es seguro reescribirlo."""
    if "\r" in texto:
        raise ValueError("historial.csv usa fines de línea de Windows (CRLF); la app no lo modifica para no alterarlo.")
    lineas = texto.split("\n")
    if lineas and lineas[-1] == "":
        lineas.pop()  # el archivo termina en salto de línea
    if len(list(csv.reader(io.StringIO(texto, newline="")))) != len(lineas):
        raise ValueError("historial.csv tiene campos con saltos de línea; la app no lo modifica para no alterarlo.")
    return lineas, next(csv.reader([lineas[0]]))


def _cambio_de_estado(lineas, columnas, id_historial, estado_actual, estado_nuevo):
    """(posicion, linea_nueva) de una cita al pasar de estado_actual a estado_nuevo. No modifica `lineas`.

    Lanza ValueError (en español) si no es seguro cambiarla: no existe o está repetida, no es una cita en
    `estado_actual`, o su línea no tiene el formato que la app escribe (así solo cambia el estado).
    """
    posiciones = [i for i, linea in enumerate(lineas[1:], start=1) if next(csv.reader([linea]))[0] == id_historial]
    if len(posiciones) != 1:
        raise ValueError(
            f"No se encontró la cita {id_historial} en historial.csv." if not posiciones
            else f"La cita {id_historial} aparece {len(posiciones)} veces en historial.csv; no se modifica."
        )
    posicion = posiciones[0]
    campos = next(csv.reader([lineas[posicion]]))
    if len(campos) != len(columnas):
        raise ValueError(f"La fila {id_historial} no tiene {len(columnas)} columnas; no se modifica.")
    fila = dict(zip(columnas, campos))
    if fila["tipo_registro"] != "CITA" or fila["estado_cita"] != estado_actual:
        raise ValueError(
            f"La cita {id_historial} ya no está {estado_actual} (ahora: {fila['estado_cita'] or 'sin estado'}). "
            "No se cambió nada."
        )
    if linea_csv(fila, columnas) != lineas[posicion] + "\n":
        raise ValueError(
            f"La fila {id_historial} está escrita con un formato distinto al de la app; no se modifica "
            "para no alterar otros datos."
        )
    return posicion, linea_csv({**fila, "estado_cita": estado_nuevo}, columnas).rstrip("\n")


def _preparar_cambio_de_estado(texto, id_historial, estado_actual, estado_nuevo):
    """Calcula, sin escribir nada, cómo queda historial.csv al cambiar el estado de una cita.

    Regresa (lineas, posicion, linea_nueva): las líneas del archivo sin su fin de línea, en cuál
    está la cita y cómo queda esa línea. Lanza ValueError (en español) si no es seguro cambiarla.
    """
    lineas, columnas = _lineas_y_columnas(texto)
    posicion, linea_nueva = _cambio_de_estado(lineas, columnas, id_historial, estado_actual, estado_nuevo)
    return lineas, posicion, linea_nueva


def vista_cambio_de_estado(id_historial, estado_actual, estado_nuevo, carpeta=CARPETA_DATOS):
    """(linea_actual, linea_nueva) de la cita, tal como están y como quedarían. No escribe nada."""
    if base := _base_para(carpeta):
        return base.vista_cambio_de_estado(id_historial, estado_actual, estado_nuevo)
    with open(carpeta / ARCHIVOS["historial"], encoding="utf-8", newline="") as archivo:  # newline="": sin traducir saltos
        texto = archivo.read()
    lineas, posicion, linea_nueva = _preparar_cambio_de_estado(texto, id_historial, estado_actual, estado_nuevo)
    return lineas[posicion], linea_nueva


def cambiar_estados_citas(cambios, carpeta=CARPETA_DATOS):
    """Cambia el estado de varias citas de historial.csv en una sola escritura; todo lo demás queda byte por byte igual.

    `cambios` es una lista de (id_historial, estado_actual, estado_nuevo). Si alguna no se puede cambiar
    lanza ValueError y no se escribe nada (todo o nada). Escribe el archivo completo en uno temporal de la
    misma carpeta y lo cambia por el original en un solo paso (os.replace), así nunca queda un historial.csv
    a medias. Quien llama debe tener BLOQUEO_ESCRITURA y haber validado y confirmado el cambio.
    """
    if base := _base_para(carpeta):
        base.cambiar_estados_citas(cambios)
        return
    ids = [id_historial for id_historial, _, _ in cambios]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("La lista de citas a cambiar está vacía o repite una cita.")
    ruta = carpeta / ARCHIVOS["historial"]
    try:
        with open(ruta, encoding="utf-8", newline="") as archivo:
            texto = archivo.read()
        lineas, columnas = _lineas_y_columnas(texto)
        nuevas = {}
        for id_historial, estado_actual, estado_nuevo in cambios:
            posicion, linea_nueva = _cambio_de_estado(lineas, columnas, id_historial, estado_actual, estado_nuevo)
            nuevas[posicion] = linea_nueva
        for posicion, linea_nueva in nuevas.items():
            lineas[posicion] = linea_nueva
        _escribir_historial("\n".join(lineas) + ("\n" if texto.endswith("\n") else ""), carpeta)
    except OSError as error:
        raise OSError(
            "No se pudo guardar en historial.csv (¿está abierto en otro programa o "
            f"sincronizándose?). No se cambió nada. Detalle: {error}"
        ) from error


def registrar_servicio_y_cumplir_cita(fila, id_cita, carpeta=CARPETA_DATOS):
    """Agrega la fila del servicio realizado y pasa su cita de PROGRAMADA a CUMPLIDA, en UNA sola escritura.

    Todo o nada: si la cita ya no está PROGRAMADA (o la fila no se puede armar), lanza ValueError y no se
    escribe nada; el resto del archivo queda byte por byte igual. Quien llama debe tener BLOQUEO_ESCRITURA y
    haber validado y confirmado el registro.
    """
    if base := _base_para(carpeta):
        base.registrar_servicio_y_cumplir_cita(fila, id_cita)
        return
    ruta = carpeta / ARCHIVOS["historial"]
    try:
        with open(ruta, encoding="utf-8", newline="") as archivo:
            texto = archivo.read()
        lineas, columnas = _lineas_y_columnas(texto)
        posicion, linea_cita = _cambio_de_estado(lineas, columnas, id_cita, "PROGRAMADA", "CUMPLIDA")
        linea_servicio = linea_csv(fila, columnas).rstrip("\n")
        lineas[posicion] = linea_cita
        lineas.append(linea_servicio)
        _escribir_historial("\n".join(lineas) + "\n", carpeta)
    except OSError as error:
        raise OSError(
            "No se pudo guardar en historial.csv (¿está abierto en otro programa o "
            f"sincronizándose?). No se cambió nada. Detalle: {error}"
        ) from error


def cambiar_estado_cita(id_historial, estado_actual, estado_nuevo, carpeta=CARPETA_DATOS):
    """Cambia el estado de UNA cita (ver cambiar_estados_citas)."""
    cambiar_estados_citas([(id_historial, estado_actual, estado_nuevo)], carpeta)
