"""Los mismos datos de datos.py, pero en la base de Supabase (PostgreSQL). Todo el SQL de la app está aquí.

La app llama a `activar()` al arrancar: si .streamlit/secrets.toml trae [connections.supabase], las lecturas y
escrituras de datos.py van a la base; si no, siguen en los CSV. Las pruebas y el modo de prueba
(SERVICIO_AUTOS_DATOS) nunca usan la base.

- Cada escritura es una sola transacción: se guarda todo o nada.
- Lo que la base rechaza (por ejemplo, un asesor con dos citas a la misma hora) sale como ValueError con un
  mensaje en español; una falla de conexión, como OSError. Ningún mensaje incluye la conexión ni la contraseña.
- Las tablas necesitan la columna `orden` (migracion_orden.sql): conserva el orden de las filas.
"""

import csv
import hashlib
import io
import os
import threading
import time
from contextlib import contextmanager
from datetime import date
from datetime import time as hora_del_dia
from pathlib import Path

import pandas as pd
import sqlalchemy as sa
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

import datos

NOMBRE_CONEXION = "supabase"  # la sección [connections.supabase] de secrets.toml
SEGUNDOS_CACHE = 30           # cada cuánto se vuelve a preguntar a la base si cambió algo
SEGUNDOS_CONEXION = 10        # espera máxima para conectar

# Cada tabla de datos.ARCHIVOS: (nombre en la base, columnas en el orden de su CSV)
TABLAS = {
    "clientes": ("clientes", (
        "id_cliente", "nombre", "apellido_paterno", "apellido_materno", "telefono_celular", "correo", "fecha_alta")),
    "automoviles": ("automoviles", (
        "id_automovil", "id_cliente", "id_modelo", "anio", "placas", "color", "numero_serie", "fecha_alta")),
    "modelos": ("modelos", ("id_modelo", "marca", "modelo", "segmento", "cilindros", "clase_precio")),
    "servicios": ("servicios", (
        "id_servicio", "kilometraje_servicio", "descripcion", "montana", "pais", "altura_m")),
    "historial": ("historial", (
        "id_historial", "id_automovil", "id_servicio", "tipo_registro", "fecha_registro", "kilometraje",
        "fecha_cita", "hora_cita", "telefono_contacto", "estado_cita", "fecha_servicio", "id_cita_origen",
        "proxima_visita", "id_asesor", "observaciones")),
    "asesores": ("asesores", (
        "id_asesor", "nombre", "apellido_paterno", "apellido_materno", "telefono_celular", "correo", "fecha_alta",
        "activo")),
    "precios": ("precios_servicios", ("id_servicio", "clase_precio", "precio_mxn", "vigente_desde")),
}
# Las únicas columnas que la app usa como número (el resto es texto, igual que al leer los CSV)
COLUMNAS_ENTERAS = {"historial": "kilometraje", "servicios": "kilometraje_servicio", "precios": "precio_mxn"}
# Al reemplazar todo: primero se borra lo que apunta a otra tabla y se llena al revés
ORDEN_DE_BORRADO = ("historial", "automoviles", "precios", "servicios", "modelos", "asesores", "clientes")

# Restricción de la base (ver schema.sql) → mensaje para el asesor
MENSAJES_DE_RECHAZO = {
    "historial_asesor_sin_doble_cita":
        "El asesor ya tiene una cita ese día a esa hora. Elige otra hora u otro asesor. No se guardó nada.",
    "historial_una_cita_programada_por_auto":
        "Este auto ya tiene una cita pendiente. No se puede agendar otra mientras siga programada.",
    "historial_id_cita_origen_key": "Esa cita ya tiene un servicio registrado. No se guardó nada.",
    "historial_pkey": "El ID del registro ya existe. No se guardó nada; vuelve a intentarlo.",
    "clientes_pkey": "El ID del cliente ya existe. No se guardó nada; vuelve a intentarlo.",
    "clientes_telefono_celular_key": "Ese celular ya es de otro cliente. No se guardó nada.",
    "automoviles_pkey": "El ID del auto ya existe. No se guardó nada; vuelve a intentarlo.",
    "automoviles_placas_key": "Esas placas ya están registradas en otro auto. No se guardó nada.",
    "automoviles_numero_serie_key": "Ese número de serie ya está registrado en otro auto. No se guardó nada.",
}
RECHAZO_GENERAL = "La base de datos rechazó el dato; no se guardó nada. Revisa lo capturado."
SIN_CONEXION = "No se pudo conectar con la base de datos. Revisa tu internet y vuelve a intentarlo."
ESTRUCTURA_DISTINTA = (
    "La base de datos no tiene la estructura que la app espera. Revisa que hayas ejecutado schema.sql y "
    "migracion_orden.sql."
)


def mensaje_de_rechazo(error):
    """Mensaje en español de un rechazo de la base, según la restricción que no se cumplió."""
    diagnostico = getattr(getattr(error, "orig", None), "diag", None)
    return MENSAJES_DE_RECHAZO.get(getattr(diagnostico, "constraint_name", None), RECHAZO_GENERAL)


def _a_texto(valor):
    """El valor de la base como se lee de un CSV: fechas AAAA-MM-DD, horas HH:MM y vacío en lugar de NULL."""
    if valor is None:
        return ""
    if isinstance(valor, hora_del_dia):
        return valor.strftime("%H:%M")
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor)


def _consulta_tabla(nombre):
    """La tabla como la entiende SQLAlchemy, solo con las columnas de la app."""
    tabla, columnas = TABLAS[nombre]
    return sa.table(tabla, *(sa.column(columna) for columna in columnas))


def _insertar(con, nombre, filas):
    """Agrega las filas (diccionarios con las columnas del CSV) en UNA sola sentencia y en su orden.

    Los textos vacíos se guardan como NULL. Una sola sentencia permite que un servicio apunte a su cita
    aunque las dos lleguen juntas.
    """
    columnas = TABLAS[nombre][1]
    if any(set(fila) != set(columnas) for fila in filas):
        raise ValueError("La fila no tiene exactamente las columnas de la tabla.")
    if filas:
        con.execute(sa.insert(_consulta_tabla(nombre)).values(
            [{c: (None if fila[c] == "" else fila[c]) for c in columnas} for fila in filas]))


def _cambiar_estado(con, id_historial, estado_actual, estado_nuevo):
    """Cambia el estado de la cita solo si sigue en `estado_actual`; si no, ValueError."""
    resultado = con.execute(
        sa.text("UPDATE historial SET estado_cita = :nuevo "
                "WHERE id_historial = :id AND tipo_registro = 'CITA' AND estado_cita = :actual"),
        {"nuevo": estado_nuevo, "actual": estado_actual, "id": id_historial},
    )
    if resultado.rowcount != 1:
        raise ValueError(f"La cita {id_historial} ya no está {estado_actual}. No se cambió nada.")


class BaseSupabase:
    """Las operaciones de datos.py sobre la base. `motor` es un Engine de SQLAlchemy."""

    def __init__(self, motor):
        self._motor = motor
        self._candado = threading.Lock()
        self._firma = None
        self._momento = None  # cuándo se leyó la firma; None obliga a releer

    # ------------------------------------------------------------------ lectura

    def leer_tablas(self):
        """Las 7 tablas como {nombre: DataFrame}, con el mismo formato que datos.leer_tablas con los CSV."""
        tablas = {}
        try:
            with self._motor.connect() as con:
                for nombre in datos.ARCHIVOS:
                    tabla, columnas = TABLAS[nombre]
                    filas = con.execute(sa.text(f"SELECT {', '.join(columnas)} FROM {tabla} ORDER BY orden")).all()
                    df = pd.DataFrame([[_a_texto(v) for v in fila] for fila in filas], columns=list(columnas))
                    df = df.astype(str)
                    if nombre in COLUMNAS_ENTERAS:
                        columna = COLUMNAS_ENTERAS[nombre]
                        df[columna] = df[columna].astype("int64")
                    tablas[nombre] = df
        except sa.exc.ProgrammingError as error:
            raise OSError(ESTRUCTURA_DISTINTA) from error
        except sa.exc.SQLAlchemyError as error:
            raise OSError(SIN_CONEXION) from error
        # Cada lectura actualiza la firma: lo que otra persona cambió se nota en cuanto se vuelve a leer
        firma = tuple(hashlib.sha256(df.to_csv(index=False).encode()).hexdigest() for df in tablas.values())
        with self._candado:
            self._firma, self._momento = firma, time.monotonic()
        return tablas

    def firma_datos(self):
        """Llave de caché: cambia cuando cambian los datos. Consulta la base como máximo cada SEGUNDOS_CACHE."""
        with self._candado:
            vigente = self._momento is not None and time.monotonic() - self._momento < SEGUNDOS_CACHE
        if not vigente:
            self.leer_tablas()
        return self._firma

    # ------------------------------------------------------------------ escritura

    @contextmanager
    def _transaccion(self):
        """Conexión dentro de una transacción: si algo falla no se guarda nada. Traduce los errores de la base."""
        confirmando = False
        try:
            with self._motor.begin() as con:
                yield con
                confirmando = True
        except (sa.exc.IntegrityError, sa.exc.DataError) as error:
            raise ValueError(mensaje_de_rechazo(error)) from error
        except sa.exc.ProgrammingError as error:
            raise OSError(f"{ESTRUCTURA_DISTINTA} No se guardó nada.") from error
        except sa.exc.SQLAlchemyError as error:
            # Si se cortó justo al confirmar, no hay forma de saber si la base alcanzó a guardar
            resultado = ("No se sabe si se alcanzó a guardar: revísalo antes de repetirlo." if confirmando
                         else "No se guardó nada.")
            raise OSError(f"{SIN_CONEXION} {resultado}") from error
        finally:
            with self._candado:
                self._momento = None  # tras cualquier intento, la siguiente consulta relee la base

    def agregar_fila_historial(self, fila):
        with self._transaccion() as con:
            _insertar(con, "historial", [fila])

    def agregar_alta(self, cliente, auto, cita):
        with self._transaccion() as con:
            _insertar(con, "clientes", [cliente])
            _insertar(con, "automoviles", [auto])
            _insertar(con, "historial", [cita])

    def vista_cambio_de_estado(self, id_historial, estado_actual, estado_nuevo):
        """(estado_actual, estado_nuevo) si la cita se puede cambiar; si no, ValueError. No escribe nada."""
        try:
            with self._motor.connect() as con:
                estado = con.execute(
                    sa.text("SELECT estado_cita FROM historial WHERE id_historial = :id AND tipo_registro = 'CITA'"),
                    {"id": id_historial},
                ).scalar_one_or_none()
        except sa.exc.SQLAlchemyError as error:
            raise OSError(SIN_CONEXION) from error
        if estado != estado_actual:
            raise ValueError(f"La cita {id_historial} ya no está {estado_actual}. No se cambió nada.")
        return estado_actual, estado_nuevo

    def cambiar_estados_citas(self, cambios):
        ids = [id_historial for id_historial, _, _ in cambios]
        if not ids or len(set(ids)) != len(ids):
            raise ValueError("La lista de citas a cambiar está vacía o repite una cita.")
        with self._transaccion() as con:
            for id_historial, estado_actual, estado_nuevo in cambios:
                _cambiar_estado(con, id_historial, estado_actual, estado_nuevo)

    def registrar_servicio_y_cumplir_cita(self, fila, id_cita):
        with self._transaccion() as con:
            _cambiar_estado(con, id_cita, "PROGRAMADA", "CUMPLIDA")
            _insertar(con, "historial", [fila])

    def reemplazar_todo(self, textos):
        """«Resetear datos»: borra las 7 tablas y las llena con `textos` ({archivo CSV: contenido}), todo o nada."""
        faltan = set(datos.ARCHIVOS.values()) - set(textos)
        if faltan:
            raise OSError(f"Faltan datos para reemplazar la base: {', '.join(sorted(faltan))}. No se cambió nada.")
        filas = {nombre: list(csv.DictReader(io.StringIO(textos[archivo], newline="")))
                 for nombre, archivo in datos.ARCHIVOS.items()}
        try:
            with self._transaccion() as con:
                for nombre in ORDEN_DE_BORRADO:
                    con.execute(sa.text(f"DELETE FROM {TABLAS[nombre][0]}"))
                for nombre in reversed(ORDEN_DE_BORRADO):
                    _insertar(con, nombre, filas[nombre])
        except ValueError as error:  # quien resetea espera OSError
            raise OSError(str(error)) from error


# ---------------------------------------------------------------------- activación

def _hay_conexion_configurada():
    """True si secrets.toml trae [connections.supabase]. Un archivo ilegible es un error, no «sin conexión»."""
    try:
        return NOMBRE_CONEXION in st.secrets.get("connections", {})
    except StreamlitSecretNotFoundError as error:
        rutas = (Path.cwd() / ".streamlit" / "secrets.toml", Path.home() / ".streamlit" / "secrets.toml")
        if any(ruta.exists() for ruta in rutas):
            raise OSError("No se pudo leer .streamlit/secrets.toml; revisa que esté bien escrito.") from error
        return False


@st.cache_resource(show_spinner=False)
def _base():
    """Una sola BaseSupabase para todas las sesiones (comparten la conexión y la caché)."""
    # driver fijo: sin él, SQLAlchemy 2.1 buscaría «psycopg» (versión 3), que no está en requirements.txt
    conexion = st.connection(
        NOMBRE_CONEXION, type="sql", driver="psycopg2", pool_pre_ping=True,
        connect_args={"connect_timeout": SEGUNDOS_CONEXION})
    return BaseSupabase(conexion.engine)


def activar():
    """Decide de dónde salen los datos en esta ejecución. Se llama al inicio de cada recarga de la app.

    Si la conexión está configurada pero no se puede crear, lanza OSError: nunca se cambia a los CSV a escondidas.
    """
    if os.environ.get("SERVICIO_AUTOS_DATOS") or not _hay_conexion_configurada():
        datos.usar_base(None)
        return
    try:
        datos.usar_base(_base())
    except Exception as error:  # falta una librería o un dato de la conexión; el detalle podría traer datos privados
        raise OSError(
            "No se pudo preparar la conexión con Supabase. Revisa [connections.supabase] en secrets.toml e "
            f"instala las librerías con «pip install -r requirements.txt». ({type(error).__name__})"
        ) from error
