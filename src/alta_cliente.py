"""Cliente nuevo: alta del cliente, de su auto y de su primera cita. Reglas, validación y guardado.

Lógica pura (sin Streamlit). Es para quien nunca ha venido a la agencia (por ejemplo, un auto atendido antes en
otra): se registran las tres cosas juntas y, solo tras la confirmación del asesor, se agrega una fila a
clientes.csv, automoviles.csv e historial.csv en una sola operación (todo o nada).

- La cita cumple las mismas reglas que cualquier otra (citas.validar_cita). Si el cliente ya está en el taller,
  se agenda para hoy y después se registra su servicio.
- Todo lo que se escribe se guarda en mayúsculas (nombres, correo, placas, color y número de serie).
- El celular tiene exactamente 10 dígitos (con cualquier inicio) y no se repite entre clientes.
- Las placas y el número de serie no se repiten entre autos.
- El número de serie tiene exactamente 17 letras o números y nunca las letras I, O ni Q.
- El servicio sugerido es el de un auto sin historial (mantenimiento.servicio_sugerido), según su kilometraje.
Las funciones reciben `ahora` (datetime) en lugar de leer el reloj, para poder probarlas.
"""

import re
import secrets
import string
import unicodedata

import pandas as pd

import citas
import config
import datos
from busqueda import nombre_completo

ANIO_MINIMO = 1980
MAX_NOMBRE = 40
MAX_CORREO = 60
MAX_COLOR = 20
LARGO_SERIE = 17
LETRAS_FUERA_DE_SERIE = "IOQ"  # un número de serie (VIN) nunca las lleva: se confunden con 1 y 0
DIGITOS_CELULAR = 10
MIN_PLACAS, MAX_PLACAS = 5, 8  # letras y números, sin contar guiones

# Palabras de letras (con acentos y ñ) separadas por espacio, guion, apóstrofo o punto ('Ma. José', "O'Brien")
_PATRON_NOMBRE = re.compile(r"[^\W\d_]+(?:(?:[ '\-]|\. ?)[^\W\d_]+)*\.?")
_PATRON_CELULAR = re.compile(r"[0-9]{%d}" % DIGITOS_CELULAR)
# Antes de la arroba, los puntos van entre caracteres: ni al principio, ni al final, ni dos seguidos
_PATRON_CORREO = re.compile(r"[A-Z0-9_%+\-]+(?:\.[A-Z0-9_%+\-]+)*@[A-Z0-9\-]+(?:\.[A-Z0-9\-]+)+")
_PATRON_PLACAS = re.compile(r"[A-Z0-9]+(?:-[A-Z0-9]+)*")
_FUERA_DE_SERIE = re.compile(r"[^A-Z0-9]")  # I, O y Q se revisan aparte (LETRAS_FUERA_DE_SERIE)
_ALFABETO_ID = string.ascii_uppercase + string.digits


# --------------------------------------------------------------------------- limpieza de lo capturado

def limpiar_texto(texto):
    """En mayúsculas, sin espacios de sobra y con los acentos en su forma normal (' maría   josé ' → 'MARÍA JOSÉ')."""
    return " ".join(unicodedata.normalize("NFC", texto or "").upper().split())


def limpiar_celular(texto):
    """Quita espacios y guiones ('56-5487-8963' → '5654878963')."""
    return re.sub(r"[\s\-]", "", texto or "")


def limpiar_placas(texto):
    """Mayúsculas y un solo guion donde haya espacios o guiones ('abc 123 d' → 'ABC-123-D')."""
    return re.sub(r"[\s\-]+", "-", (texto or "").strip().upper()).strip("-")


def limpiar_serie(texto):
    """Mayúsculas y sin espacios."""
    return "".join((texto or "").split()).upper()


def _placas_para_comparar(placas):
    return re.sub(r"[^A-Z0-9]", "", placas.upper())


def errores_de_serie(serie):
    """Por qué un número de serie (ya limpio, en mayúsculas) no es válido; lista vacía si lo es.

    No revisa si ya es de otro auto. La usan el formulario (mientras se captura) y la validación del alta.
    """
    errores = []
    if _FUERA_DE_SERIE.search(serie):
        errores.append("El número de serie solo lleva letras y números: sin Ñ, acentos, guiones ni otros símbolos.")
    if len(serie) != LARGO_SERIE:
        errores.append(f"El número de serie debe tener {LARGO_SERIE} letras o números (van {len(serie)}).")
    prohibidas = [letra for letra in LETRAS_FUERA_DE_SERIE if letra in serie]
    if prohibidas:
        errores.append("El número de serie nunca lleva las letras I, O ni Q (se confunden con 1 y 0). "
                       f"Revisa: {', '.join(prohibidas)}.")
    return errores


# --------------------------------------------------------------------------- armado de las filas

def generar_id(prefijo, largo, existentes):
    """Prefijo + `largo` caracteres alfanuméricos en mayúsculas que no estén en `existentes`."""
    usados = set(existentes)
    for _ in range(1000):
        candidato = prefijo + "".join(secrets.choice(_ALFABETO_ID) for _ in range(largo))
        if candidato not in usados:
            return candidato
    raise RuntimeError(f"No se pudo generar un ID {prefijo} único.")


def construir_cliente(t, nombre, apellido_paterno, apellido_materno, telefono, correo, ahora):
    """Fila de clientes.csv. No valida ni escribe."""
    return {
        "id_cliente": generar_id("CL-", 5, t["clientes"]["id_cliente"]),
        "nombre": limpiar_texto(nombre),
        "apellido_paterno": limpiar_texto(apellido_paterno),
        "apellido_materno": limpiar_texto(apellido_materno),
        "telefono_celular": limpiar_celular(telefono),
        "correo": limpiar_texto(correo),
        "fecha_alta": ahora.date().isoformat(),
    }


def construir_auto(t, id_cliente, id_modelo, anio, placas, color, numero_serie, ahora):
    """Fila de automoviles.csv ligada al cliente. No valida ni escribe."""
    return {
        "id_automovil": generar_id("AUT-", 3, t["automoviles"]["id_automovil"]),
        "id_cliente": id_cliente,
        "id_modelo": id_modelo or "",
        "anio": "" if anio is None else str(anio),
        "placas": limpiar_placas(placas),
        "color": limpiar_texto(color),
        "numero_serie": limpiar_serie(numero_serie),
        "fecha_alta": ahora.date().isoformat(),
    }


def _con_los_nuevos(t, cliente, auto):
    """Las tablas con el cliente y el auto nuevos agregados (en memoria), para aplicar las reglas de citas."""
    return {
        **t,
        "clientes": pd.concat([t["clientes"], pd.DataFrame([cliente])], ignore_index=True),
        "automoviles": pd.concat([t["automoviles"], pd.DataFrame([auto])], ignore_index=True),
    }


def construir_cita(t, cliente, auto, fecha, hora, id_asesor, id_servicio, km, ahora):
    """Fila de historial.csv de la primera cita del auto nuevo. `km` es el texto o número capturado."""
    return citas.construir_cita(
        _con_los_nuevos(t, cliente, auto), auto["id_automovil"], fecha, hora or "", id_asesor, id_servicio or "",
        str(km).strip(), ahora,
    )


# --------------------------------------------------------------------------- validación

def _errores_cliente(t, cliente, ahora):
    errores = []
    for campo, etiqueta in (("nombre", "el nombre"), ("apellido_paterno", "el apellido paterno"),
                            ("apellido_materno", "el apellido materno")):
        valor = cliente[campo]
        if not valor:
            errores.append(f"Escribe {etiqueta}.")
        elif len(valor) > MAX_NOMBRE or not _PATRON_NOMBRE.fullmatch(valor):
            errores.append(f"Revisa {etiqueta}: solo letras, hasta {MAX_NOMBRE} caracteres.")

    celular = cliente["telefono_celular"]
    if not celular:
        errores.append("Escribe el celular del cliente.")
    elif not _PATRON_CELULAR.fullmatch(celular):
        errores.append(f"El celular debe tener {DIGITOS_CELULAR} dígitos.")
    else:
        repetido = t["clientes"][t["clientes"]["telefono_celular"] == celular]
        if not repetido.empty:
            dueno = repetido.iloc[0]
            errores.append(
                f"Ese celular ya es de {nombre_completo(dueno)} ({dueno['id_cliente']}). "
                "Búscalo en «Buscar cliente»."
            )

    correo = cliente["correo"]
    if not correo:
        errores.append("Escribe el correo electrónico.")
    elif len(correo) > MAX_CORREO or not _PATRON_CORREO.fullmatch(correo):
        errores.append("El correo no es válido (por ejemplo, nombre@ejemplo.com).")

    if (not re.fullmatch(r"CL-[A-Z0-9]{5}", cliente["id_cliente"])
            or cliente["id_cliente"] in set(t["clientes"]["id_cliente"])):
        errores.append("El ID del cliente no es válido o ya existe; vuelve a revisar el registro.")
    if cliente["fecha_alta"] != ahora.date().isoformat():
        errores.append("El alta del cliente se registra con la fecha de hoy.")
    return errores


def _errores_auto(t, cliente, auto, ahora):
    errores = []
    hoy = ahora.date()
    if auto["id_modelo"] not in set(t["modelos"]["id_modelo"]):
        errores.append("Elige el modelo del auto.")

    anio = auto["anio"]
    if not anio:
        errores.append("Elige el año del auto.")
    elif not (anio.isascii() and anio.isdigit() and ANIO_MINIMO <= int(anio) <= hoy.year + 1):
        errores.append(f"El año del auto debe estar entre {ANIO_MINIMO} y {hoy.year + 1}.")

    placas = auto["placas"]
    comparar = _placas_para_comparar(placas)
    if not placas:
        errores.append("Escribe las placas.")
    elif not _PATRON_PLACAS.fullmatch(placas) or not MIN_PLACAS <= len(comparar) <= MAX_PLACAS:
        errores.append(f"Las placas deben tener de {MIN_PLACAS} a {MAX_PLACAS} letras y números (ABC-123-D).")
    else:
        repetido = t["automoviles"][t["automoviles"]["placas"].map(_placas_para_comparar) == comparar]
        if not repetido.empty:
            errores.append(f"Las placas {placas} ya son del auto {repetido.iloc[0]['id_automovil']}.")

    color = auto["color"]
    if not color:
        errores.append("Elige o escribe el color.")
    elif len(color) > MAX_COLOR or not _PATRON_NOMBRE.fullmatch(color):
        errores.append(f"Revisa el color: solo letras, hasta {MAX_COLOR} caracteres.")

    serie = auto["numero_serie"]
    if not serie:
        errores.append("Escribe el número de serie.")
    else:
        errores += errores_de_serie(serie)
        if serie in set(t["automoviles"]["numero_serie"].str.upper()):
            errores.append("Ese número de serie ya está registrado en otro auto.")

    if (not re.fullmatch(r"AUT-[A-Z0-9]{3}", auto["id_automovil"])
            or auto["id_automovil"] in set(t["automoviles"]["id_automovil"])):
        errores.append("El ID del auto no es válido o ya existe; vuelve a revisar el registro.")
    if auto["id_cliente"] != cliente["id_cliente"]:
        errores.append("El auto no está ligado al cliente nuevo.")
    if auto["fecha_alta"] != hoy.isoformat():
        errores.append("El alta del auto se registra con la fecha de hoy.")
    return errores


def _errores_de_captura_de_cita(cita):
    """Lo que falta o está mal escrito en la cita, con mensajes para el formulario."""
    errores = []
    km = cita["kilometraje"]
    if not km:
        errores.append("Captura el kilometraje del auto.")
    elif km_valido(km) is None:
        errores.append("El kilometraje debe ser un número entero mayor que cero, sin letras ni signos.")
    if not cita["id_servicio"]:
        errores.append("Elige el servicio.")
    if not cita["hora_cita"]:
        errores.append("Elige la hora de la cita.")
    return errores


def km_valido(texto):
    """El kilometraje como entero mayor que cero, o None."""
    texto = str(texto)
    if not (texto.isascii() and texto.isdigit()):
        return None
    return int(texto) or None


def validar_alta(t, cliente, auto, cita, ahora):
    """Lista de mensajes de error (vacía si se puede registrar). La misma para la pantalla y el guardado.

    Primero revisa los datos del cliente, del auto y lo que falte de la cita; si todo está capturado, aplica las
    reglas de cualquier cita (horario, asesor activo, bloque libre, kilometraje, fechas).
    """
    errores = (_errores_cliente(t, cliente, ahora) + _errores_auto(t, cliente, auto, ahora)
               + _errores_de_captura_de_cita(cita))
    if errores:
        return errores
    if cita["id_automovil"] != auto["id_automovil"]:
        return ["La cita no es del auto nuevo."]
    return citas.validar_cita(_con_los_nuevos(t, cliente, auto), cita, ahora)


# --------------------------------------------------------------------------- guardado

def registrar(cliente, auto, cita, ahora, carpeta=config.CARPETA_DATOS):
    """Valida y guarda el cliente, su auto y su cita. Solo debe llamarse después de que el asesor confirmó.

    Con el candado de escritura relee los CSV del disco (sin caché) y revalida justo antes de escribir, así un
    doble clic, o un horario que otra persona tomó un momento antes, no deja nada a medias ni repetido.
    Lanza ErrorCita (sin escribir nada) si algo no cumple las reglas.
    """
    with datos.BLOQUEO_ESCRITURA:
        errores = validar_alta(citas._leer_tablas(carpeta), cliente, auto, cita, ahora)
        if errores:
            raise citas.ErrorCita(errores)
        try:
            datos.agregar_alta(cliente, auto, cita, carpeta)
        except ValueError as error:
            raise citas.ErrorCita([str(error)]) from error
