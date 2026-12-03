"""App de servicio y mantenimiento (demo): buscar un auto, ver su ficha y agendar su cita.

Ejecutar desde la raíz del proyecto (para que tome el tema de .streamlit/config.toml):
    streamlit run src/app.py
"""

import calendar
import os
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image

import alta_cliente
import captura
import citas
import estilos as e
from busqueda import (
    MIN_DIGITOS_TELEFONO,
    buscar_autos,
    buscar_clientes,
    buscar_por_telefono,
    detectar_tipo,
    nombre_completo,
)
import config
import datos_supabase
import demo
import estadisticas
import graficas
import precios
import recuperar
import registro_servicio
from config import NOMBRE_APP, es_hora_valida
from datos import DatosInvalidos, firma_datos, leer_tablas
from formato import formato_precio, formato_telefono, km_desde_texto, partes_descripcion
from mantenimiento import (
    ajustar_km,
    citas_pendientes,
    historial_auto,
    km_actual,
    km_minimo,
    km_registrado,
    registro_km,
    registros_con_fecha_futura,
    servicio_sugerido,
    ultimo_servicio,
)

# Ícono de la pestaña: llave blanca sobre cuadro azul (con el ícono de Material salía negro y no se veía)
ICONO_PESTANA = Path(__file__).parent / "static" / "favicon.png"
st.set_page_config(
    page_title=NOMBRE_APP,
    page_icon=Image.open(ICONO_PESTANA) if ICONO_PESTANA.exists() else ":material/build:",
    layout="wide",
)

# Nombre y colores de cada estado de cita en el historial: (texto, fondo, color)
ESTADOS_CITA = {
    "PROGRAMADA": ("Programada", *e.TONOS["azul"]),
    "CUMPLIDA": ("Cumplida", *e.TONOS["verde"]),
    "NO_ASISTIO": ("No asistió", *e.TONOS["ambar"]),
    "CANCELADA": ("Cancelada", *e.TONOS["rojo"]),
}


@st.cache_data
def _tablas_en_cache(firma):
    """Lee los CSV; la caché se invalida sola cuando cambia la firma (fechas de los archivos)."""
    return leer_tablas()


def tablas():
    """Datos de los CSV, siempre actualizados: si un archivo cambia, se vuelve a leer."""
    return _tablas_en_cache(firma_datos())


def km(valor):
    """Kilometraje con separador de miles: 47000 → '47,000 km'."""
    return f"{int(valor):,} km"


def nombre_asesor(asesores, id_asesor):
    fila = asesores[asesores["id_asesor"] == id_asesor]
    if fila.empty:
        return f"no encontrado ({id_asesor})" if id_asesor else "—"
    fila = fila.iloc[0]
    return f"{fila['nombre']} {fila['apellido_paterno']}"


def buscar_modelo(modelos, id_modelo):
    """Fila del modelo en modelos.csv, o None si el id no existe."""
    fila = modelos[modelos["id_modelo"] == id_modelo]
    return None if fila.empty else fila.iloc[0]


def nombre_modelo(modelos, id_modelo):
    """Nombre del modelo; si el id no existe en modelos.csv, lo dice en lugar de fallar."""
    fila = buscar_modelo(modelos, id_modelo)
    return fila["modelo"] if fila is not None else f"Modelo no encontrado ({id_modelo})"


def nombre_montana(servicios, id_servicio):
    """Nombre de la montaña del paquete; si el id no existe en servicios.csv, se muestra el id."""
    fila = servicios.loc[servicios["id_servicio"] == id_servicio, "montana"]
    return fila.iloc[0] if not fila.empty else id_servicio


def precio_para_auto(t, id_auto, id_servicio, fecha):
    """Precio del paquete para el modelo del auto en esa fecha (ver precios.py), o None si no hay."""
    auto = t["automoviles"][t["automoviles"]["id_automovil"] == id_auto]
    if auto.empty:
        return None
    return precios.precio_del_servicio(t["modelos"], t["precios"], auto.iloc[0]["id_modelo"], id_servicio, fecha)


def vigencia_precio(precio):
    """'Clase V6 · 6 cilindros · vigente desde 01/Ene/2026'."""
    return f"{precio.descripcion_clase} · vigente desde {fecha_corta(date.fromisoformat(precio.vigente_desde))}"


def fecha_o_none(texto):
    """Fecha ISO (AAAA-MM-DD) como date; None si está vacía o mal escrita."""
    return citas.fecha_iso(texto)


def tablas_del_dialogo():
    """Los datos para un diálogo; si un CSV no se puede leer lo explica en pantalla y regresa None."""
    try:
        return tablas()
    except (ValueError, OSError) as error:  # DatosInvalidos, CSV a medias, archivo que no está
        st.error(f"No se pueden leer los datos. {error}", icon=":material/error:")
        return None


def aviso_modo_prueba():
    """Avisa cuando la app trabaja sobre una copia de los CSV y no sobre datos/."""
    if os.environ.get("SERVICIO_AUTOS_DATOS"):
        st.info("Modo de prueba: estás usando una copia de los datos (`SERVICIO_AUTOS_DATOS`), no `datos/`.",
                icon=":material/science:")


def ejecutar_guardado(funcion, *args):
    """Corre una escritura de la app y regresa los mensajes de error en español ([] si se guardó)."""
    try:
        funcion(*args)
    except citas.ErrorCita as error:
        return error.errores
    except OSError as error:
        return [str(error)]
    return []


def mostrar_errores(mensajes):
    for mensaje in mensajes:
        st.error(mensaje, icon=":material/error:")


def tarjeta_propietario(cliente):
    """HTML de la tarjeta del propietario (nombre, ID, celular y correo)."""
    return e.tarjeta_cliente(
        nombre_completo(cliente),
        cliente["id_cliente"],
        formato_telefono(cliente["telefono_celular"]),
        cliente["correo"],
        e.iniciales(cliente["nombre"], cliente["apellido_paterno"]),
    )


def etiqueta_auto(auto, modelos):
    """Texto para el select de autos: 'Ranger · 2022 · ABC-123-D · Gris'."""
    return f"{nombre_modelo(modelos, auto['id_modelo'])} · {auto['anio']} · {auto['placas']} · {auto['color']}"


MAX_ECO = 40  # letras de lo que escribió el asesor que se repiten en un aviso (un texto largo no se imprime entero)


def recortar(texto, maximo=MAX_ECO):
    """Recorta un texto largo con «…» para repetirlo en un aviso."""
    return texto if len(texto) <= maximo else texto[:maximo].rstrip() + "…"


def aviso_registro(texto):
    """Mensaje para clientes no encontrados, con la indicación de dónde registrarlos."""
    st.warning(texto, icon=":material/person_search:")
    st.caption("Si nunca ha venido, regístralo en la sección «Cliente nuevo».")


# ---------------------------------------------------------------- secciones


def seccion_cliente(t, cliente):
    """Tarjeta del cliente con la elección del auto. Regresa el id del auto elegido (o None)."""
    col_datos, col_auto = st.columns([3, 2], vertical_alignment="center")
    with col_datos:
        st.html(tarjeta_propietario(cliente))
    with col_auto:
        with st.container(key="tarjeta_auto"):  # fondo naranja claro (ver estilos.py)
            return elegir_auto(t, cliente["id_cliente"])


def elegir_auto(t, id_cliente):
    """Muestra los autos del cliente y regresa el id del elegido (o None)."""
    autos = t["automoviles"][t["automoviles"]["id_cliente"] == id_cliente]
    if autos.empty:
        st.caption("Este cliente no tiene autos registrados. Todavía no se puede agregar un auto a un cliente existente.")
        return None
    if len(autos) == 1:
        auto = autos.iloc[0]
        nombre = nombre_modelo(t["modelos"], auto["id_modelo"])
        st.html(e.auto_elegido(f"{nombre} {auto['anio']}", f"Placas {auto['placas']} · {auto['color']}",
                               auto["id_automovil"]))
        return auto["id_automovil"]

    etiquetas = {fila["id_automovil"]: etiqueta_auto(fila, t["modelos"]) for _, fila in autos.iterrows()}
    return st.selectbox(
        f"El cliente tiene {len(autos)} autos. ¿Cuál recibe el servicio?",
        options=list(etiquetas),
        format_func=lambda id_auto: f"{etiquetas[id_auto]}  ({id_auto})",
        index=None,
        placeholder="Elige el auto",
        key=f"auto_de_{id_cliente}",
    )


def restaurar_servicio(clave, id_servicio):
    """Devuelve el selector de servicio al sugerido (se ejecuta antes del rerun)."""
    st.session_state[clave] = id_servicio


def tarjeta_servicio(servicios, clave, sugerencia, sugerido_id, elegido, cambiado, precio):
    """Tarjeta azul del servicio: el nombre es un selector con los 16 paquetes (el sugerido es solo una propuesta).

    `precio` es el precio vigente hoy del paquete elegido para el modelo del auto (o None si no hay).
    """
    ordenados = servicios.sort_values("kilometraje_servicio")
    opciones = list(ordenados["id_servicio"])
    montanas = dict(zip(ordenados["id_servicio"], ordenados["montana"]))
    # Sin sugerencia (sin km o con error de cálculo) lo que se ve es una elección del asesor
    eligio = cambiado or (sugerido_id is None and elegido is not None)
    with st.container(key="tarjeta_servicio"):  # fondo azul (ver estilos.py)
        st.html(f'<span class="sa-etiqueta">{"Servicio elegido" if eligio else "Servicio sugerido"}</span>')
        st.selectbox(
            "Servicio a realizar",
            options=opciones,
            format_func=lambda s: montanas[s],
            # index=0 solo aplica cuando no hay valor en session_state; con sugerencia, la clave ya
            # trae el sugerido (ver mostrar_ficha), así que este índice no se usa.
            index=0 if sugerido_id is not None else None,
            placeholder="Elige el servicio",
            key=clave,
            label_visibility="collapsed",
        )
        if elegido is not None:
            nota = f"Paquete de {km(elegido['kilometraje_servicio'])}"
            if cambiado:
                nota += f" · sugerido: {sugerencia.paquete['montana']}"
        else:
            nota = "Elige un servicio o captura el kilometraje"
        st.html(f'<span class="sa-nota">{escape(nota)}</span>')
        if elegido is not None:
            if precio is not None:
                st.html(e.bloque_precio(formato_precio(precio.monto), vigencia_precio(precio)))
            else:
                st.html('<span class="sa-nota">Sin precio registrado para este modelo.</span>')
        if cambiado:
            st.button(
                "Volver a la sugerencia", type="tertiary", icon=":material/undo:",
                on_click=restaurar_servicio, args=(clave, sugerido_id),
            )
        else:
            st.html('<span class="sa-nota">Toca el nombre para cambiarlo.</span>')


def calcular_sugerencia(servicios, ultimo, kilometraje):
    """Servicio sugerido del auto. Regresa (sugerencia, error).

    Si un id_servicio del historial no existe en servicios.csv, el cálculo falla: se regresa el
    mensaje en `error` para avisarlo en la ficha, y el resto (datos, citas e historial) sigue visible.
    Sin kilometraje no se puede calcular: (None, None).
    """
    if kilometraje is None:
        return None, None
    try:
        return servicio_sugerido(servicios, ultimo, kilometraje), None
    except ValueError as error:
        return None, str(error)


def recordar_eleccion(servicios, id_auto, sugerido_id):
    """Elección del asesor en el selector de servicio, recordada por auto en session_state.

    El servicio sugerido es solo una propuesta: el asesor puede elegir cualquiera de los 16 paquetes
    (solo se ve en pantalla; no se guarda nada). Regresa (clave, elegido, cambiado): la clave del
    selector, la fila del paquete elegido (o None) y si difiere de la sugerencia.
    """
    clave = f"servicio_{id_auto}"
    clave_base = f"servicio_base_{id_auto}"  # la sugerencia con la que se creó esa elección
    if sugerido_id is not None and st.session_state.get(clave_base) != sugerido_id:
        # Primera vez que se ve el auto, o la sugerencia cambió (los CSV se recargan solos al
        # cambiar en disco): se reinicia la elección para no mostrar como decisión del asesor
        # un paquete que ya quedó atrasado.
        st.session_state[clave] = sugerido_id
        st.session_state[clave_base] = sugerido_id
    elegido_id = st.session_state.get(clave)
    fila = servicios[servicios["id_servicio"] == elegido_id]
    elegido = fila.iloc[0] if not fila.empty else None
    # Solo hay "cambio" si existe una sugerencia contra la cual comparar
    cambiado = sugerido_id is not None and elegido is not None and elegido_id != sugerido_id
    return clave, elegido, cambiado


def chip_estado(sugerencia, error, ultimo):
    """Etiqueta de estado que acompaña al título de la ficha."""
    if error is not None:
        return e.chip("No se pudo calcular el servicio", "ambar", grande=True, con_icono="alerta")
    if sugerencia is None:
        return e.chip("Sin visitas registradas", "azul", grande=True)
    if sugerencia.vencido:
        return e.chip("Servicio vencido", "rojo", grande=True, con_icono="alerta")
    if ultimo is not None:
        return e.chip("Al corriente", "verde", grande=True, con_icono="ok")
    return e.chip("Sin servicios previos", "azul", grande=True)


def aviso_registros_futuros(filas, hoy):
    """Avisa si el auto tiene visitas con fecha futura (error de captura): no se usan en los cálculos."""
    futuros = registros_con_fecha_futura(filas, hoy)
    if futuros.empty:
        return
    ids = ", ".join(futuros["id_historial"].head(5))
    st.warning(
        f"{len(futuros)} registro(s) del historial tienen una fecha futura ({ids}). No se usan para "
        "calcular el kilometraje ni el último servicio; corrígelos en `historial.csv`.",
        icon=":material/event_busy:",
    )


def tarjetas_datos(servicios, filas, ultimo, kilometraje, hoy):
    """HTML de las tarjetas km actuales, último servicio y próxima visita (la del servicio va aparte)."""
    registro = registro_km(filas, hoy) if kilometraje is not None else None
    if registro is not None:
        origen_km = "la cita" if registro["tipo_registro"] == "CITA" else "el servicio"
        tarjeta_km = e.tarjeta_dato("Km actuales", km(kilometraje),
                                    f"Registrado en {origen_km} del {registro['fecha_registro']}")
    else:
        tarjeta_km = e.tarjeta_dato("Km actuales", "Sin registro", "Pide al cliente el kilometraje")

    if ultimo is not None:
        tarjeta_ultimo = e.tarjeta_dato(
            "Último servicio",
            nombre_montana(servicios, ultimo["id_servicio"]),
            f"{ultimo['fecha_servicio']} · {km(ultimo['kilometraje'])}",
        )
    else:
        tarjeta_ultimo = e.tarjeta_dato("Último servicio", "Ninguno")

    proxima = ultimo["proxima_visita"] if ultimo is not None and ultimo["proxima_visita"] else ""
    if proxima and proxima < hoy.isoformat():
        color_ambar = e.TONOS["ambar"][1]
        nota_proxima = f'<span class="sa-nota" style="color:{color_ambar};font-weight:600">Ya pasó</span>'
        tarjeta_proxima = e.tarjeta_dato("Próxima visita sugerida", proxima, nota_html=nota_proxima)
    else:
        tarjeta_proxima = e.tarjeta_dato("Próxima visita sugerida", proxima or "—")
    return tarjeta_km, tarjeta_ultimo, tarjeta_proxima


def aviso_servicio(sugerencia, error, ultimo, kilometraje):
    """Mensaje con el servicio que toca: vencido, al corriente, sin servicios, sin km o con error."""
    if error is not None:
        st.error(
            f"No se pudo calcular el servicio sugerido: {error}. "
            "Revisa `historial.csv` y `servicios.csv`; el historial del auto sigue disponible abajo.",
            icon=":material/warning:",
        )
        return
    if sugerencia is None:
        st.info(
            "Sin visitas registradas: pide al cliente el kilometraje actual para calcular "
            "el servicio que le toca (el km se captura al agendar la cita).",
            icon=":material/info:",
        )
        return
    paquete = sugerencia.paquete
    nota_ciclo = (
        f" · escalón {sugerencia.escalon:,} km → ciclo {sugerencia.escalon_en_ciclo:,} km"
        if sugerencia.paso_por_ciclo else ""
    )
    if sugerencia.vencido:
        st.error(
            f"**Servicio vencido.** Tocaba a los {sugerencia.siguiente_segun_ultimo:,} km y el auto "
            f"lleva {kilometraje:,} km. Se sugiere **{paquete['montana']} ({paquete['id_servicio']})**{nota_ciclo}.",
            icon=":material/warning:",
        )
    elif ultimo is not None:
        st.success(
            f"**Al corriente.** Siguiente servicio a los {sugerencia.siguiente_segun_ultimo:,} km: "
            f"**{paquete['montana']} ({paquete['id_servicio']})**{nota_ciclo}.",
            icon=":material/check_circle:",
        )
    else:
        st.info(
            f"Sin servicios realizados. Según su kilometraje se sugiere "
            f"**{paquete['montana']} ({paquete['id_servicio']})**{nota_ciclo}.",
            icon=":material/info:",
        )


def bloque_cita_pendiente(t, cita, hoy):
    """HTML de una cita pendiente, con su aviso si la fecha ya pasó, es inválida o cae fuera de horario."""
    paquete = nombre_montana(t["servicios"], cita["id_servicio"])
    fecha_cita = fecha_o_none(cita["fecha_cita"])
    if fecha_cita is None:
        dia = f"Fecha inválida ({cita['fecha_cita'] or 'vacía'})"
        aviso = e.chip("Corregir la fecha en historial.csv", "ambar")
    else:
        dia = e.DIAS[fecha_cita.weekday()].capitalize()
        if fecha_cita < hoy:
            aviso = e.chip("La fecha ya pasó y no se confirmó", "ambar")
        elif not es_hora_valida(cita["hora_cita"]):
            aviso = e.chip("Fuera de horario: reprogramar", "ambar")
        else:
            aviso = ""
    return e.bloque_cita(
        fecha_cita,
        f"{dia} {cita['hora_cita']} · {paquete}",
        f"Asesor {nombre_asesor(t['asesores'], cita['id_asesor'])} · {cita['id_historial']}",
        aviso,
    )


def tarjeta_citas(t, filas, hoy):
    """HTML de la tarjeta de citas pendientes del auto."""
    pendientes = citas_pendientes(filas)
    if pendientes.empty:
        cuerpo = '<p class="sa-nota">Sin citas pendientes.</p>'
    else:
        cuerpo = "".join(bloque_cita_pendiente(t, cita, hoy) for _, cita in pendientes.iterrows())
    titulo = "Cita pendiente" if len(pendientes) <= 1 else f"Citas pendientes ({len(pendientes)})"
    return e.tarjeta_texto(titulo, cuerpo)


# ---------------------------------------------------------------- agendar cita

def iniciar_dialogo_cita(id_auto):
    """Al pulsar «Agendar cita»: borra lo que quedó de un intento anterior para que el diálogo abra limpio."""
    for clave in [c for c in st.session_state.keys() if c.startswith(f"cita_{id_auto}_")]:
        del st.session_state[clave]


def guardar_eleccion(clave, valor):
    """Callback de los botones de fecha, mes y hora: guarda lo elegido en session_state."""
    st.session_state[clave] = valor


def calendario_de_fechas(p, hoy, ahora, maximo):
    """Calendario del mes con botones. Los días sin horas (domingo, pasados, fuera del horizonte) salen deshabilitados.

    La fecha elegida vive en session_state[p + "fecha"] y el mes que se ve en session_state[p + "mes"].
    Se hizo así porque el selector de fecha de Streamlit es el del navegador y no deja bloquear una columna.
    """
    clave_fecha, clave_mes = p + "fecha", p + "mes"
    fecha = st.session_state[clave_fecha]
    primer_mes, ultimo_mes = hoy.replace(day=1), maximo.replace(day=1)
    mes = st.session_state.get(clave_mes) or fecha.replace(day=1)
    mes = min(max(mes, primer_mes), ultimo_mes)
    anterior = (mes - timedelta(days=1)).replace(day=1)
    siguiente = (mes + timedelta(days=31)).replace(day=1)
    with st.container(key=p + "calendario"):
        with st.container(key=p + "cal_mes"):
            col_anterior, col_mes, col_siguiente = st.columns([1, 4, 1], vertical_alignment="center")
            col_anterior.button("‹", key=p + "mes_anterior", help="Mes anterior", width="stretch",
                                disabled=mes <= primer_mes, on_click=guardar_eleccion, args=(clave_mes, anterior))
            col_mes.html(f'<div style="text-align:center;font-weight:700">'
                         f'{e.MESES[mes.month - 1].capitalize()} {mes.year}</div>')
            col_siguiente.button("›", key=p + "mes_siguiente", help="Mes siguiente", width="stretch",
                                 disabled=mes >= ultimo_mes, on_click=guardar_eleccion, args=(clave_mes, siguiente))
        with st.container(key=p + "cal_dias"):
            for columna, dia in zip(st.columns(7), e.DIAS):
                columna.html(f'<div class="sa-nota" style="text-align:center">{dia[:3].capitalize()}</div>')
            for semana in calendar.Calendar(firstweekday=0).monthdatescalendar(mes.year, mes.month):
                for columna, dia in zip(st.columns(7), semana):
                    if dia.month != mes.month:
                        continue  # días de otro mes: sin botón
                    columna.button(
                        str(dia.day), key=f"{p}d_{dia.isoformat()}", width="stretch",
                        disabled=not citas.horas_del_dia(dia, ahora),
                        type="primary" if dia == fecha else "secondary",
                        on_click=guardar_eleccion, args=(clave_fecha, dia),
                    )
    return fecha


def etiqueta_fecha_con_mes(fecha):
    """'Sábado 21/Nov/2026' (el mes con tres letras)."""
    mes = e.MESES[fecha.month - 1][:3].capitalize()
    return f"{e.DIAS[fecha.weekday()].capitalize()} {fecha.day:02d}/{mes}/{fecha.year}"


def volver_al_formulario(p, fila):
    """Regresa de la confirmación al formulario conservando lo que el asesor había elegido.

    Los campos del formulario no se dibujan en la confirmación y Streamlit los olvida: se restauran
    desde la fila. También se descarta la propuesta y su id, para que la próxima lleve uno nuevo.
    """
    st.session_state[p + "fecha"] = date.fromisoformat(fila["fecha_cita"])
    st.session_state[p + "asesor"] = fila["id_asesor"]
    st.session_state[p + "servicio"] = fila["id_servicio"]
    st.session_state[p + "km"] = f"{int(fila['kilometraje']):,}"
    st.session_state.pop(p + "propuesta", None)
    st.session_state.pop(p + "id", None)
    st.rerun(scope="fragment")


def confirmar_cita(t, id_auto, fila, p):
    """Segunda pantalla del diálogo: resume la cita y solo la guarda si el asesor dice «Sí»."""
    st.warning("Revisa la cita. No se guarda nada hasta que confirmes.", icon=":material/fact_check:")
    aviso_modo_prueba()

    servicio = t["servicios"][t["servicios"]["id_servicio"] == fila["id_servicio"]].iloc[0]
    auto = t["automoviles"][t["automoviles"]["id_automovil"] == id_auto].iloc[0]
    fecha_cita = date.fromisoformat(fila["fecha_cita"])
    precio = precio_para_auto(t, id_auto, fila["id_servicio"], fecha_cita)
    # El precio es informativo: no se guarda en historial.csv
    texto_precio = (f"{formato_precio(precio.monto)} ({precio.descripcion_clase})" if precio is not None
                    else "Sin precio registrado para este modelo")
    st.html(e.tarjeta_texto("Cita por agendar", e.lista_datos([
        ("Fecha", etiqueta_fecha_con_mes(fecha_cita)),
        ("Hora", fila["hora_cita"]),
        ("Asesor", citas.nombre_asesor(t["asesores"], fila["id_asesor"])),
        ("Auto", f"{nombre_modelo(t['modelos'], auto['id_modelo'])} {auto['anio']}"),
        ("Servicio", f"{servicio['montana']} · {km(servicio['kilometraje_servicio'])}"),
        ("Precio", texto_precio),
        ("Kilometraje del auto", km(fila["kilometraje"])),
        ("Celular de contacto", formato_telefono(fila["telefono_contacto"])),
    ])))
    aviso_promocion_pendiente(t, id_auto, config.hoy())

    col_si, col_no = st.columns(2)
    if col_no.button("No, volver", key=p + "no", width="stretch", icon=":material/arrow_back:"):
        volver_al_formulario(p, fila)
    if col_si.button("Sí, agendar cita", key=p + "si", type="primary", width="stretch",
                     icon=":material/check:"):
        errores = ejecutar_guardado(citas.agendar_cita, fila, config.ahora())
        if errores:
            # Casi siempre es que otra persona tomó el horario o el auto: se vuelve al formulario,
            # que ya se ve actualizado, con el motivo arriba (y un id nuevo para el siguiente intento)
            st.session_state[p + "errores_guardado"] = errores
            volver_al_formulario(p, fila)
        fecha = date.fromisoformat(fila["fecha_cita"])
        st.session_state["aviso_cita"] = {
            "id_auto": id_auto,
            "texto": (
                f"Cita agendada: {etiqueta_fecha_con_mes(fecha)} a las {fila['hora_cita']} con "
                f"{citas.nombre_asesor(t['asesores'], fila['id_asesor'])} ({fila['id_historial']})."
                + (" Cuando llegue el cliente, usa «Registrar servicio»." if fecha == config.hoy() else "")
            ),
        }
        st.rerun()  # cierra el diálogo y vuelve a leer los CSV (cambió su fecha de modificación)


def confirmar_cancelacion(t, id_auto, pendiente, p):
    """Pantalla de confirmación de «Cancelar cita»: un aviso sencillo; la cita solo se cancela con «Sí»."""
    id_historial = pendiente["id_historial"]
    try:
        citas.vista_cancelacion(id_historial)  # solo comprueba que la cita se pueda cancelar; no se muestra
    except (citas.ErrorCita, OSError) as error:  # OSError: no hay conexión con la base
        mostrar_errores(getattr(error, "errores", [str(error)]))
        if st.button("Cerrar", key=p + "cerrar_error"):
            st.rerun()
        return
    st.warning("Se va a cancelar esta cita. El auto podrá agendar una cita nueva y el asesor recupera ese horario.",
               icon=":material/event_busy:")
    aviso_modo_prueba()

    col_si, col_no = st.columns(2)
    if col_no.button("No, volver", key=p + "cancelar_no", width="stretch", icon=":material/arrow_back:"):
        del st.session_state[p + "cancelar"]
        st.rerun(scope="fragment")
    if col_si.button("Sí, cancelar la cita", key=p + "cancelar_si", type="primary", width="stretch",
                     icon=":material/check:"):
        errores = ejecutar_guardado(citas.cancelar_cita, id_historial)
        if errores:
            mostrar_errores(errores)
            return
        fecha = fecha_o_none(pendiente["fecha_cita"])
        cuando = f"{etiqueta_fecha_con_mes(fecha)} a las {pendiente['hora_cita']}" if fecha else pendiente["fecha_cita"]
        st.session_state["aviso_cita"] = {
            "id_auto": id_auto,
            "texto": f"Cita cancelada: {cuando} ({id_historial}). El auto ya puede agendar una cita nueva.",
        }
        st.rerun()  # cierra el diálogo y vuelve a leer los CSV (cambió su fecha de modificación)


def titulo_dialogo_cita(t, id_auto):
    """Título del diálogo: «Agendar cita - Nombre del cliente» (solo «Agendar cita» si el dueño no existe)."""
    auto = t["automoviles"][t["automoviles"]["id_automovil"] == id_auto].iloc[0]
    dueno = t["clientes"][t["clientes"]["id_cliente"] == auto["id_cliente"]]
    if dueno.empty:
        return "Agendar cita"
    return f"Agendar cita - {nombre_completo(dueno.iloc[0])}"


ANCHO_DIALOGO_CITA = 640 # px: la mitad del ancho «large» (1,280 px) para que en pantallas grandes no queden tantos espacios


def mover_km(clave, delta, minimo):
    """Callback de los botones + y − del kilometraje."""
    valor = km_desde_texto(st.session_state.get(clave, ""))
    st.session_state[clave] = f"{ajustar_km(valor, delta, minimo):,}"


def campo_km(clave, registrado, ayuda, ejemplo="Ejemplo: 51,000", minimo=None):
    """Campo del kilometraje con botones − y +, igual en toda la app. Regresa el entero capturado, o None.

    Se escribe como texto para verlo con comas de 3 en 3 (51,176), con o sin ellas. `registrado` es el último
    kilometraje del auto (None si no tiene): el nuevo debe ser mayor y el botón − no baja de ahí.
    """
    minimo = km_minimo(registrado) if minimo is None else minimo
    valor = km_desde_texto(st.session_state.get(clave, ""))
    if valor is not None:
        st.session_state[clave] = f"{valor:,}"
    with st.container(horizontal=True, vertical_alignment="bottom"):  # en fila también en el celular
        # max_chars=10 deja ver hasta 8 dígitos con sus comas (22,000,000); el tope real lo avisa el campo
        st.text_input("Kilometraje del auto", key=clave, icon=":material/speed:", max_chars=10, placeholder=ejemplo,
                      help=ayuda)
        st.button(":material/remove:", key=clave + "_menos", help=f"Restar {config.PASO_KM} km",
                  on_click=mover_km, args=(clave, -config.PASO_KM, minimo),
                  disabled=valor is None or valor <= minimo)
        st.button(":material/add:", key=clave + "_mas", help=f"Sumar {config.PASO_KM} km",
                  on_click=mover_km, args=(clave, config.PASO_KM, minimo),
                  disabled=valor is not None and valor >= config.KILOMETRAJE_MAXIMO)
    if valor is None and st.session_state.get(clave, "").strip():
        st.error("El kilometraje debe ser un número entero, sin letras ni signos. Puedes escribirlo con o sin "
                 "comas (51,176 o 51176).", icon=":material/error:")
    elif valor is not None and valor > config.KILOMETRAJE_MAXIMO:
        st.caption(f":red[El kilometraje no puede pasar de {config.KILOMETRAJE_MAXIMO:,} km.]")
    elif registrado is not None:
        if valor is not None and valor <= registrado:
            st.caption(f":red[Captura un kilometraje mayor que el último registrado ({registrado:,} km).]")
        else:
            st.caption(f"Último registrado: {registrado:,} km.")
    return valor


def elegir_asesor(t, ultimo, fecha, p):
    """Selector del asesor (solo activos). Regresa el id elegido.

    Se precarga el sugerido, que cambia con la fecha, pero es solo una propuesta: se puede elegir cualquier otro.
    """
    asesores = t["asesores"]
    sugerido, motivo = citas.asesor_sugerido(asesores, t["historial"], ultimo, fecha)
    # (Streamlit olvida un campo que dejó de dibujarse, p. ej. al elegir domingo: también se reinicia si falta)
    if st.session_state.get(p + "asesor_base") != sugerido or p + "asesor" not in st.session_state:
        st.session_state[p + "asesor"] = sugerido
        st.session_state[p + "asesor_base"] = sugerido
    id_asesor = st.selectbox(
        "Asesor", options=list(citas.asesores_activos(asesores)["id_asesor"]),
        format_func=lambda a: citas.nombre_asesor(asesores, a), key=p + "asesor",
    )
    if id_asesor == sugerido:
        st.caption(f"Sugerido: {motivo}.")
    else:
        st.caption(f"Elegiste otro asesor; el sugerido era {citas.nombre_asesor(asesores, sugerido)}.")
    return id_asesor


def elegir_hora(t, id_asesor, fecha, ahora, p):
    """Botones de hora (las pasadas de hoy no aparecen; las ocupadas por ese asesor salen deshabilitadas).

    La hora elegida queda en session_state[p + "hora"]. Regresa False si ese día no hay ninguna libre.
    """
    clave_hora = p + "hora"
    nombre = citas.nombre_asesor(t["asesores"], id_asesor)
    disponibles = citas.horas_disponibles(t["historial"], id_asesor, fecha, ahora)
    libres = [hora for hora, libre in disponibles if libre]
    if st.session_state.get(clave_hora) not in libres:
        st.session_state.pop(clave_hora, None)
    st.markdown("Hora")
    if not disponibles:
        st.warning("Ya no quedan horas para ese día. Elige otro día.", icon=":material/schedule:")
        return False
    if not libres:
        st.warning(f"{nombre} no tiene horas libres ese día. Elige otro asesor u otro día.",
                   icon=":material/schedule:")
        return False
    with st.container(key=p + "horas"):
        for inicio in range(0, len(disponibles), 4):
            for columna, (hora, libre) in zip(st.columns(4), disponibles[inicio:inicio + 4]):
                columna.button(
                    hora, key=f"{p}h_{hora}", disabled=not libre, width="stretch",
                    type="primary" if hora == st.session_state.get(clave_hora) else "secondary",
                    on_click=guardar_eleccion, args=(clave_hora, hora),
                )
    ocupadas = [hora for hora, libre in disponibles if not libre]
    if ocupadas:
        st.caption(f"Ocupadas con {nombre}: {', '.join(ocupadas)}.")
    return True


def tarjetas_del_servicio(servicios, id_servicio, precio):
    """Tarjetas «Precio el día de la cita» y «Qué incluye» del paquete elegido para una cita."""
    paquete = servicios[servicios["id_servicio"] == id_servicio].iloc[0]
    if precio is not None:
        cuerpo_precio = e.bloque_precio(formato_precio(precio.monto), vigencia_precio(precio))
    else:
        cuerpo_precio = '<span class="sa-nota">Sin precio registrado para este modelo en esa fecha.</span>'
    st.html(e.tarjeta_texto("Precio el día de la cita", cuerpo_precio))
    encabezado, viñetas = partes_descripcion(paquete["descripcion"])
    st.html(e.tarjeta_texto(f"Qué incluye {paquete['montana']}", e.cuerpo_incluye(encabezado, viñetas)))


def cuerpo_dialogo_cita(id_auto):
    """Formulario de la cita: fecha → asesor → hora → servicio → km; luego la pantalla de confirmación."""
    t = tablas_del_dialogo()
    if t is None:
        return
    ahora = config.ahora()
    hoy = ahora.date()
    p = f"cita_{id_auto}_"  # prefijo de todo lo que este diálogo guarda en session_state
    historial, asesores, servicios = t["historial"], t["asesores"], t["servicios"]
    errores_previos = st.session_state.pop(p + "errores_guardado", [])  # por qué no se pudo guardar el intento anterior

    # Regla: un auto no puede tener dos citas pendientes
    pendiente = citas.cita_pendiente_del_auto(historial, id_auto)
    if pendiente is None and st.session_state.pop(p + "cancelar", None):
        # Otra persona canceló la cita mientras este asesor tenía abierta la confirmación de cancelar
        st.info("Esa cita ya no estaba pendiente (otra persona la canceló o la cambió). Ya puedes agendar una nueva.",
                icon=":material/info:")
    if pendiente is not None:
        cancelando = st.session_state.get(p + "cancelar")
        if not cancelando:  # en la confirmación de cancelar el aviso estorba
            st.error("Este auto ya tiene una cita pendiente. No se puede agendar otra mientras siga programada.",
                     icon=":material/event_busy:")
        st.html(bloque_cita_pendiente(t, pendiente, hoy))
        if cancelando:
            confirmar_cancelacion(t, id_auto, pendiente, p)
            return
        col_cerrar, col_cancelar = st.columns(2)
        if col_cerrar.button("Cerrar", key=p + "cerrar", width="stretch"):
            st.rerun()
        if col_cancelar.button("Cancelar cita", key=p + "cancelar_cita", width="stretch",
                               icon=":material/event_busy:"):
            st.session_state[p + "cancelar"] = True  # pasa a la pantalla de confirmación; todavía no se cambia nada
            st.rerun(scope="fragment")
        return

    propuesta = st.session_state.get(p + "propuesta")
    if propuesta is not None:
        confirmar_cita(t, id_auto, propuesta, p)
        return

    mostrar_errores(errores_previos)
    aviso_promocion_pendiente(t, id_auto, hoy)
    filas = historial_auto(historial, id_auto)
    ultimo = ultimo_servicio(filas, hoy)
    activos = citas.asesores_activos(asesores)
    if activos.empty:
        st.error("No hay asesores activos para asignar la cita.", icon=":material/error:")
        return

    # ---- fecha (calendario propio: desde hoy hasta el horizonte; el domingo no se puede elegir)
    if st.session_state.get(p + "fecha") is None or st.session_state[p + "fecha"] < hoy:
        st.session_state[p + "fecha"] = citas.fecha_inicial(ahora)
    st.markdown("Fecha")
    fecha = calendario_de_fechas(p, hoy, ahora, citas.fecha_maxima(hoy))
    if not citas.es_dia_habil(fecha):  # por seguridad: el calendario ya no deja elegir domingo
        st.error(citas.MENSAJE_DIA_CERRADO, icon=":material/event_busy:")
        return

    # ---- asesor y hora
    id_asesor = elegir_asesor(t, ultimo, fecha, p)
    if not elegir_hora(t, id_asesor, fecha, ahora, p):
        return

    # ---- kilometraje: abre con el último registrado (o 0 si no tiene) como referencia; hay que capturar uno mayor
    if p + "km" not in st.session_state:
        st.session_state[p + "km"] = f"{citas.km_por_omision(filas, hoy):,}"
    km_capturado = campo_km(
        p + "km", km_registrado(filas, hoy),
        f"Número entero hasta {config.KILOMETRAJE_MAXIMO:,}, mayor que el último registrado: captura el que "
        "reporta el cliente.")
    if km_capturado is None:
        st.info("Captura el kilometraje del auto.", icon=":material/speed:")
        return

    # ---- servicio (el sugerido ya viene marcado; con otro km la sugerencia se recalcula)
    km_efectivo, _origen, _aviso = km_actual(filas, km_reportado=int(km_capturado), hoy=hoy)
    sugerencia, error_sugerencia = calcular_sugerencia(servicios, ultimo, km_efectivo)
    sugerido_id = sugerencia.paquete["id_servicio"] if sugerencia is not None else None
    if st.session_state.get(p + "servicio_base", "sin iniciar") != sugerido_id or p + "servicio" not in st.session_state:
        primera_vez = p + "servicio_base" not in st.session_state
        elegido_en_ficha = st.session_state.get(f"servicio_{id_auto}")  # lo que el asesor ya eligió en la ficha
        st.session_state[p + "servicio"] = (elegido_en_ficha or sugerido_id) if primera_vez else sugerido_id
        st.session_state[p + "servicio_base"] = sugerido_id
    ordenados = servicios.sort_values("kilometraje_servicio")
    etiquetas = {
        fila["id_servicio"]: f"{fila['montana']} · {int(fila['kilometraje_servicio']):,} km"
        for _, fila in ordenados.iterrows()
    }
    id_servicio = st.selectbox(
        "Servicio", options=list(etiquetas), format_func=etiquetas.get, index=None,
        placeholder="Elige el servicio", key=p + "servicio",
    )
    if error_sugerencia is not None:
        st.warning(f"No se pudo calcular el servicio sugerido: {error_sugerencia}", icon=":material/warning:")
    elif sugerencia is not None:
        vencido = " (servicio vencido)" if sugerencia.vencido else ""
        st.caption(f"Sugerido: {sugerencia.paquete['montana']}{vencido}.")
    if id_servicio is not None:
        # El precio que rige el día de la cita (si se agrega una lista nueva con fecha futura, aplica a partir de ahí)
        tarjetas_del_servicio(servicios, id_servicio, precio_para_auto(t, id_auto, id_servicio, fecha))

    # ---- validación y paso a la confirmación
    hora = st.session_state.get(p + "hora")
    fila, errores = None, []
    if hora and id_servicio:
        if p + "id" not in st.session_state:
            st.session_state[p + "id"] = citas.generar_id_historial(historial["id_historial"])
        fila = citas.construir_cita(t, id_auto, fecha, hora, id_asesor, id_servicio, int(km_capturado), ahora,
                                    id_historial=st.session_state[p + "id"])
        errores = citas.validar_cita(t, fila, ahora)
        for mensaje in errores:
            st.error(mensaje, icon=":material/error:")
    elif not hora:
        st.caption("Elige una hora para continuar.")
    if st.button("Revisar cita", key=p + "revisar", type="primary", icon=":material/fact_check:",
                 disabled=fila is None or bool(errores)):
        st.session_state[p + "propuesta"] = fila
        st.rerun(scope="fragment")


def abrir_dialogo_cita(t, id_auto):
    """Abre el diálogo de «Agendar cita» del auto (desde la ficha o desde «Clientes a recuperar»)."""
    # El título lleva el nombre del cliente, así que el diálogo se arma aquí y no con el decorador
    st.dialog(titulo_dialogo_cita(t, id_auto), width=ANCHO_DIALOGO_CITA)(cuerpo_dialogo_cita)(id_auto)


def boton_agendar_cita(t, id_auto):
    """Botón «Agendar cita» de la ficha; abre el diálogo. Si el auto ya tiene una cita pendiente lo avisa."""
    pendiente = citas.cita_pendiente_del_auto(t["historial"], id_auto)
    with st.container(horizontal=True):
        if st.button("Agendar cita", type="primary", icon=":material/event:", key=f"agendar_{id_auto}",
                     on_click=iniciar_dialogo_cita, args=(id_auto,)):
            abrir_dialogo_cita(t, id_auto)
        if pendiente is not None:  # el cliente llegó (o ya es su día): se registra su servicio y la cita queda cumplida
            boton_registrar_servicio(t, pendiente, f"registrar_{id_auto}", config.hoy())
    if pendiente is not None:
        st.caption(
            f"Este auto ya tiene una cita pendiente ({pendiente['fecha_cita']} {pendiente['hora_cita']}); "
            "no se puede agendar otra mientras siga programada."
        )


def mostrar_ficha(t, id_auto):
    """Ficha completa del auto: datos, km actual, servicio sugerido, agendar cita e historial."""
    autos = t["automoviles"]
    fila_auto = autos[autos["id_automovil"] == id_auto]
    if fila_auto.empty:
        st.warning(
            f"No encontramos el auto `{id_auto}`. Revisa el ID o busca por placas o por el nombre del propietario.",
            icon=":material/search_off:",
        )
        return
    auto = fila_auto.iloc[0]
    servicios = t["servicios"]
    hoy = config.hoy()

    modelo = buscar_modelo(t["modelos"], auto["id_modelo"])
    if modelo is None:
        titulo_auto, segmento = nombre_modelo(t["modelos"], auto["id_modelo"]), "—"
    else:
        titulo_auto, segmento = f"{modelo['marca']} {modelo['modelo']}", modelo["segmento"]

    # ---------------- cálculos
    filas = historial_auto(t["historial"], id_auto)
    kilometraje, _origen, _aviso = km_actual(filas, hoy=hoy)
    ultimo = ultimo_servicio(filas, hoy)
    sugerencia, error_sugerencia = calcular_sugerencia(servicios, ultimo, kilometraje)
    sugerido_id = sugerencia.paquete["id_servicio"] if sugerencia is not None else None
    clave_servicio, elegido, cambiado = recordar_eleccion(servicios, id_auto, sugerido_id)

    # ---------------- título, avisos y tarjetas de datos principales
    st.html(e.titulo_ficha(id_auto, f"{titulo_auto} {auto['anio']}",
                           chip_estado(sugerencia, error_sugerencia, ultimo)))
    aviso_registros_futuros(filas, hoy)
    aviso_cita = st.session_state.get("aviso_cita")  # aviso de una cita recién agendada (se muestra una vez)
    if aviso_cita and aviso_cita["id_auto"] == id_auto:
        st.success(aviso_cita["texto"], icon=":material/event_available:")
        del st.session_state["aviso_cita"]

    tarjeta_km, tarjeta_ultimo, tarjeta_proxima = tarjetas_datos(servicios, filas, ultimo, kilometraje, hoy)
    # Cuatro tarjetas en columnas; la del servicio es azul y su nombre es el selector (toca para cambiarlo)
    with st.container(key="fila_datos"):
        col_km, col_ultimo, col_servicio, col_proxima = st.columns(4)
        col_km.html(tarjeta_km)
        col_ultimo.html(tarjeta_ultimo)
        with col_servicio:
            precio = precio_para_auto(t, id_auto, elegido["id_servicio"] if elegido is not None else None, hoy)
            tarjeta_servicio(servicios, clave_servicio, sugerencia, sugerido_id, elegido, cambiado, precio)
        col_proxima.html(tarjeta_proxima)

    aviso_servicio(sugerencia, error_sugerencia, ultimo, kilometraje)
    boton_agendar_cita(t, id_auto)

    # ---------------- qué incluye, citas pendientes y datos del auto
    tarjetas = []
    if elegido is not None:
        encabezado, viñetas = partes_descripcion(elegido["descripcion"])
        tarjetas.append(e.tarjeta_texto(f"Qué incluye {elegido['montana']}",
                                        e.cuerpo_incluye(encabezado, viñetas)))
    tarjetas.append(tarjeta_citas(t, filas, hoy))
    tarjetas.append(e.tarjeta_texto("Datos del auto", e.lista_datos([
        ("Segmento", segmento),
        ("Placas", auto["placas"]),
        ("Color", auto["color"]),
        ("Número de serie", auto["numero_serie"]),
        ("Alta", auto["fecha_alta"]),
    ])))
    st.html(e.rejilla(tarjetas, ancha=True))

    # ---------------- historial completo
    with st.container(key="historial"):  # borde de sección (ver estilos.py)
        if filas.empty:
            st.html(e.titulo_seccion("Historial de visitas", "Sin visitas registradas", grande=True))
            return
        st.html(e.titulo_seccion(
            "Historial de visitas", f"{len(filas)} registros · del más reciente al más antiguo", grande=True))
        mostrar_historial(t, filas)


def mostrar_historial(t, filas):
    """Tabla del historial con el estado de cada cita en su color."""
    montanas = dict(zip(t["servicios"]["id_servicio"], t["servicios"]["montana"]))
    tabla = pd.DataFrame(
        {
            "Fecha": filas["fecha_evento"],
            "Hora": filas["hora_cita"].replace("", "—"),
            "Tipo": filas["tipo_registro"].map({"CITA": "Cita", "SERVICIO_REALIZADO": "Servicio realizado"}),
            "Servicio": filas["id_servicio"].map(lambda s: f"{montanas.get(s, '¿?')} ({s})"),
            "Km": filas["kilometraje"],
            "Estado": filas["estado_cita"].map(lambda s: ESTADOS_CITA.get(s, (s or "—",))[0]),
            "Asesor": filas["id_asesor"].map(lambda a: nombre_asesor(t["asesores"], a)),
            "Observaciones": filas["observaciones"].replace("", "—"),
            "ID": filas["id_historial"],
        }
    )
    colores = {texto: (fondo, color) for texto, fondo, color in ESTADOS_CITA.values()}

    def color_estado(valor):
        if valor in colores:
            fondo, color = colores[valor]
            return f"background-color: {fondo}; color: {color}; font-weight: 700"
        return f"color: {e.TEXTO_SUAVE}"

    st.dataframe(
        tabla.style.map(color_estado, subset=["Estado"]),
        hide_index=True,
        width="stretch",
        # Lo que más sirve al asesor va primero; la hora, el asesor, las observaciones y el ID quedan
        # al final (en celular hay que deslizar) y la fecha se queda fija mientras se desliza
        column_order=["Fecha", "Tipo", "Servicio", "Km", "Estado", "Hora", "Asesor", "Observaciones", "ID"],
        column_config={
            "Fecha": st.column_config.TextColumn(pinned=True),
            "Servicio": st.column_config.TextColumn(width="medium"),
            "Km": st.column_config.NumberColumn(format="localized"),
        },
    )


def mostrar_resultados(t, resultados, valor, sin_resultados, abrir_unico=True):
    """Lista de clientes encontrados (por nombre o celular), cada uno con su botón Elegir.

    Regresa True si ya hay un cliente elegido (se muestra su ficha en vez de la lista).
    Con `abrir_unico` un solo resultado se abre solo; se apaga si hay otros resultados (autos) que mostrar.
    """
    if resultados.empty:
        aviso_registro(sin_resultados)
        return False

    # El cliente elegido solo vale para el texto con el que se eligió;
    # si el asesor cambia la búsqueda, se vuelve a elegir.
    id_cliente = None
    if st.session_state.get("cliente_elegido_busqueda") == valor:
        id_cliente = st.session_state.get("cliente_elegido")
    if len(resultados) == 1 and abrir_unico:
        id_cliente = resultados.iloc[0]["id_cliente"]

    # Ya hay cliente elegido: se oculta la lista y quedan solo sus datos
    if id_cliente:
        if len(resultados) > 1 and st.button(
            f"← Ver los {len(resultados)} resultados", type="tertiary", key="ver_resultados"
        ):
            st.session_state.pop("cliente_elegido", None)
            st.session_state.pop("cliente_elegido_busqueda", None)
            st.rerun()
        cliente = t["clientes"][t["clientes"]["id_cliente"] == id_cliente].iloc[0]
        id_auto = seccion_cliente(t, cliente)
        if id_auto:
            mostrar_ficha(t, id_auto)
        return True

    with st.container(key="resultados"):  # borde de sección (ver estilos.py)
        st.html(e.titulo_seccion("Clientes encontrados", f"{len(resultados)} coinciden"))
        for _, fila in resultados.iterrows():
            col_texto, col_boton = st.columns([6, 1], vertical_alignment="center")
            with col_texto:
                st.html(e.renglon_resultado(
                    nombre_completo(fila), fila["id_cliente"], formato_telefono(fila["telefono_celular"])))
            if col_boton.button("Elegir", key=f"elegir_{fila['id_cliente']}", type="primary", width="stretch"):
                st.session_state["cliente_elegido"] = fila["id_cliente"]
                st.session_state["cliente_elegido_busqueda"] = valor
                st.rerun()
    return False


def mostrar_auto_con_dueno(t, id_auto):
    """Tarjeta del propietario del auto y la ficha del auto."""
    fila_auto = t["automoviles"][t["automoviles"]["id_automovil"] == id_auto]
    if not fila_auto.empty:
        dueno = t["clientes"][t["clientes"]["id_cliente"] == fila_auto.iloc[0]["id_cliente"]]
        if not dueno.empty:
            st.html(tarjeta_propietario(dueno.iloc[0]))
    mostrar_ficha(t, id_auto)


def mostrar_autos(t, autos, valor):
    """Lista de autos encontrados por modelo, cada uno con su botón para abrir la ficha."""
    propietarios = {f["id_cliente"]: nombre_completo(f) for _, f in t["clientes"].iterrows()}
    with st.container(key="autos_encontrados"):  # borde de sección (ver estilos.py)
        st.html(e.titulo_seccion("Autos encontrados", f"{len(autos)} coinciden"))
        for _, auto in autos.iterrows():
            with st.container(key=f"fila_auto_{auto['id_automovil']}"):  # separador de fila (ver estilos.py)
                col_texto, col_boton = st.columns([6, 1], vertical_alignment="center")
                with col_texto:
                    st.html(e.renglon_auto(
                        f"{auto['modelo']} {auto['anio']}",
                        auto["id_automovil"],
                        auto["placas"],
                        auto["color"],
                        propietarios.get(auto["id_cliente"], f"no encontrado ({auto['id_cliente']})"),
                    ))
                if col_boton.button("Ver ficha", key=f"ver_auto_{auto['id_automovil']}", type="primary", width="stretch"):
                    st.session_state["auto_elegido"] = auto["id_automovil"]
                    st.session_state["auto_elegido_busqueda"] = valor
                    st.rerun()


def mostrar_busqueda_nombre(t, valor):
    """Búsqueda por texto: clientes por nombre y autos por modelo, color o placas (si hay de los dos, se ven los dos)."""
    clientes = buscar_clientes(t["clientes"], valor)
    autos = buscar_autos(t["automoviles"], t["modelos"], valor)

    # Auto elegido de la lista de modelos: se oculta la lista y queda su ficha
    id_auto = None
    if st.session_state.get("auto_elegido_busqueda") == valor:
        id_auto = st.session_state.get("auto_elegido")
    if id_auto and id_auto in set(autos["id_automovil"]):
        if len(autos) > 1 and st.button(
            f"← Ver los {len(autos)} autos encontrados", type="tertiary", key="ver_autos"
        ):
            st.session_state.pop("auto_elegido", None)
            st.session_state.pop("auto_elegido_busqueda", None)
            st.rerun()
        mostrar_auto_con_dueno(t, id_auto)
        return

    if clientes.empty and autos.empty:
        aviso_registro(f"Ningún cliente, modelo ni placas coinciden con «{recortar(valor)}».")
        return
    if not clientes.empty and mostrar_resultados(t, clientes, valor, "", abrir_unico=autos.empty):
        return  # ya hay un cliente elegido: solo se ve su ficha
    if not autos.empty:
        mostrar_autos(t, autos, valor)


# ---------------------------------------------------------------- registrar servicio (cita → cumplida)

def iniciar_dialogo_servicio(id_cita):
    """Al pulsar «Registrar servicio»: borra lo que quedó de un intento anterior para que el diálogo abra limpio."""
    for clave in [c for c in st.session_state.keys() if c.startswith(f"srv_{id_cita}_")]:
        del st.session_state[clave]


def volver_al_formulario_servicio(p, fila):
    """Regresa de la confirmación al formulario conservando lo capturado (Streamlit olvida los campos que no se dibujan)."""
    st.session_state[p + "asesor"] = fila["id_asesor"]
    st.session_state[p + "servicio"] = fila["id_servicio"]
    st.session_state[p + "km"] = f"{int(fila['kilometraje']):,}"
    # la nota de la promoción no es algo que el asesor haya escrito: se vuelve a agregar al revisar, si toca
    st.session_state[p + "obs"] = registro_servicio.sin_nota_de_promocion(fila["observaciones"])
    st.session_state.pop(p + "propuesta", None)
    st.session_state.pop(p + "id", None)
    st.rerun(scope="fragment")


TITULO_POR_FUERA = "Posible servicio por fuera"


def texto_por_fuera(sospecha, guardado=False):
    """Mensaje de la alerta: cuántos km trae de más, la promoción que se le ofrece y que quedará recordada."""
    if sospecha.fecha_servicio:
        fecha = etiqueta_fecha_con_mes(date.fromisoformat(sospecha.fecha_servicio))
        desde = f"que en su último servicio con nosotros ({km(sospecha.km_referencia)}, {fecha})"
    else:
        desde = (f"que el último registrado ({km(sospecha.km_referencia)}) y nunca ha tenido un servicio "
                 "con nosotros")
    recuerdo = ("Quedó anotada: la app te la recordará al agendar y al recibir su siguiente servicio." if guardado
                else "Al registrar este servicio, la app la recordará al agendar y al recibir el siguiente.")
    return (f"El auto trae **{km(sospecha.diferencia)}** más {desde}; quizá se está haciendo en otro taller. "
            f"Ofrécele al cliente una promoción: **{config.DESCUENTO_SERVICIO_FUERA} % de descuento en su "
            f"siguiente servicio**. {recuerdo}")


def alerta_por_fuera(texto):
    st.warning(texto, title=TITULO_POR_FUERA, icon=":material/car_repair:")


def aviso_promocion_pendiente(t, id_auto, hoy):
    """Al agendar y al recibir un auto: recuerda el descuento que se le ofreció, si lo tiene pendiente."""
    promocion = registro_servicio.promocion_pendiente(historial_auto(t["historial"], id_auto), hoy)
    if promocion is None:
        return
    fecha = etiqueta_fecha_con_mes(date.fromisoformat(promocion.fecha_servicio))
    st.success(
        f"Este auto tiene **{promocion.descuento} % de descuento** en este, su siguiente servicio. Se le ofreció "
        f"el {fecha} por posible servicio por fuera. El precio que ves es el de lista, **sin el descuento**.",
        title="Promoción pendiente", icon=":material/sell:",
    )


def confirmar_servicio(t, cita, fila, p):
    """Segunda pantalla: resume el servicio y solo lo guarda (y cumple la cita) si el asesor dice «Sí»."""
    st.warning("Revisa el servicio. No se guarda nada hasta que confirmes: la cita pasará a «Cumplida».",
               icon=":material/fact_check:")
    aviso_modo_prueba()
    id_auto = fila["id_automovil"]
    servicio = t["servicios"][t["servicios"]["id_servicio"] == fila["id_servicio"]].iloc[0]
    auto = t["automoviles"][t["automoviles"]["id_automovil"] == id_auto].iloc[0]
    hoy = date.fromisoformat(fila["fecha_servicio"])
    precio = precio_para_auto(t, id_auto, fila["id_servicio"], hoy)
    texto_precio = (f"{formato_precio(precio.monto)} ({precio.descripcion_clase})" if precio is not None
                    else "Sin precio registrado para este modelo")
    proxima = date.fromisoformat(fila["proxima_visita"])
    datos_servicio = [
        ("Fecha", etiqueta_fecha_con_mes(hoy)),
        ("Auto", f"{nombre_modelo(t['modelos'], auto['id_modelo'])} {auto['anio']}"),
        ("Servicio", f"{servicio['montana']} · {km(servicio['kilometraje_servicio'])}"),
        ("Precio", texto_precio),
        ("Kilometraje del auto", km(fila["kilometraje"])),
        ("Asesor", citas.nombre_asesor(t["asesores"], fila["id_asesor"])),
        ("Próxima visita", f"{etiqueta_fecha_con_mes(proxima)} (en unos 6 meses)"),
    ]
    if fila["observaciones"]:
        datos_servicio.append(("Observaciones", fila["observaciones"]))
    st.html(e.tarjeta_texto("Servicio por registrar", e.lista_datos(datos_servicio)))
    # Se calcula con el historial de antes de guardar (después, el último servicio ya sería este)
    sospecha = registro_servicio.posible_servicio_por_fuera(
        historial_auto(t["historial"], id_auto), int(fila["kilometraje"]), hoy)
    if sospecha is not None:
        alerta_por_fuera(texto_por_fuera(sospecha))

    col_no, col_si = st.columns(2)
    if col_no.button("No, volver", key=p + "no", width="stretch", icon=":material/arrow_back:"):
        volver_al_formulario_servicio(p, fila)
    if col_si.button("Sí, registrar servicio", key=p + "si", type="primary", width="stretch",
                     icon=":material/check:"):
        errores = ejecutar_guardado(registro_servicio.registrar_servicio, fila, config.ahora())
        if errores:
            # Casi siempre es que otra persona cambió la cita: se vuelve al formulario con el motivo arriba
            st.session_state[p + "errores_guardado"] = errores
            volver_al_formulario_servicio(p, fila)
        st.session_state["aviso_servicio"] = (
            f"Servicio registrado: {servicio['montana']} a {km(fila['kilometraje'])}. La cita {cita['id_historial']} "
            f"quedó cumplida. Próxima visita: {etiqueta_fecha_con_mes(proxima)}."
        )
        if sospecha is not None:
            st.session_state["aviso_por_fuera"] = texto_por_fuera(sospecha, guardado=True)  # para decirlo al entregar
        st.rerun()  # cierra el diálogo y vuelve a leer los CSV (cambió su fecha de modificación)


def cuerpo_dialogo_servicio(id_cita):
    """Formulario del servicio (asesor, km, servicio, observaciones) y luego la pantalla de confirmación."""
    t = tablas_del_dialogo()
    if t is None:
        return
    ahora = config.ahora()
    hoy = ahora.date()
    p = f"srv_{id_cita}_"  # prefijo de todo lo que este diálogo guarda en session_state
    historial, asesores, servicios = t["historial"], t["asesores"], t["servicios"]

    cita = registro_servicio.cita_por_cumplir(historial, id_cita)
    if cita is None:
        st.info("Esa cita ya no está programada (otra persona la canceló, la marcó como «No asistió» o ya se "
                "registró su servicio). No se cambió nada.", icon=":material/info:")
        if st.button("Cerrar", key=p + "cerrar_aviso"):
            st.rerun()
        return
    if not registro_servicio.se_puede_registrar(cita, hoy):
        st.warning("Esta cita es de un día posterior a hoy. El servicio se registra el día de la cita o después.",
                   icon=":material/event_busy:")
        if st.button("Cerrar", key=p + "cerrar_futura"):
            st.rerun()
        return

    id_auto = cita["id_automovil"]
    st.html(bloque_cita_pendiente(t, cita, hoy))
    aviso_promocion_pendiente(t, id_auto, hoy)  # se ve en el formulario y en la confirmación
    propuesta = st.session_state.get(p + "propuesta")
    if propuesta is not None:
        confirmar_servicio(t, cita, propuesta, p)
        return
    mostrar_errores(st.session_state.pop(p + "errores_guardado", []))

    activos = citas.asesores_activos(asesores)
    if activos.empty:
        st.error("No hay asesores activos para registrar el servicio.", icon=":material/error:")
        return
    filas = historial_auto(historial, id_auto)
    if p + "asesor" not in st.session_state:
        st.session_state[p + "asesor"] = registro_servicio.asesor_para_servicio(asesores, cita)
    if p + "km" not in st.session_state:
        st.session_state[p + "km"] = f"{citas.km_por_omision(filas, hoy):,}"
    if p + "servicio" not in st.session_state:
        st.session_state[p + "servicio"] = cita["id_servicio"]

    id_asesor = st.selectbox("Asesor", options=list(activos["id_asesor"]),
                             format_func=lambda a: citas.nombre_asesor(asesores, a), key=p + "asesor")
    if id_asesor != cita["id_asesor"]:
        st.caption(f"La cita era con {citas.nombre_asesor(asesores, cita['id_asesor'])}.")
    # Un número fuera de rango llega a la validación, que lo explica en español, en lugar de ignorarse en silencio
    km_capturado = campo_km(
        p + "km", km_registrado(filas, hoy),
        "Número entero; se muestra con comas de 3 en 3 (51,176). Debe ser mayor que el último kilometraje "
        "registrado del auto.")
    if km_capturado is None:
        if not st.session_state[p + "km"].strip():
            st.info("Captura el kilometraje del auto.", icon=":material/speed:")
        return
    registrado = km_registrado(filas, hoy)
    # La alerta solo con un kilometraje que sí se puede registrar (mayor que el anterior y dentro del tope)
    sospecha = None
    if (registrado is None or km_capturado > registrado) and km_capturado <= config.KILOMETRAJE_MAXIMO:
        sospecha = registro_servicio.posible_servicio_por_fuera(filas, km_capturado, hoy)
        if sospecha is not None:
            alerta_por_fuera(texto_por_fuera(sospecha))
    ordenados = servicios.sort_values("kilometraje_servicio")
    etiquetas = {fila["id_servicio"]: f"{fila['montana']} · {int(fila['kilometraje_servicio']):,} km"
                 for _, fila in ordenados.iterrows()}
    id_servicio = st.selectbox("Servicio realizado", options=list(etiquetas), format_func=etiquetas.get, index=None,
                               placeholder="Elige el servicio", key=p + "servicio")
    if id_servicio is not None:
        if id_servicio != cita["id_servicio"]:
            st.caption(f"La cita era para {nombre_montana(servicios, cita['id_servicio'])}.")
        precio = precio_para_auto(t, id_auto, id_servicio, hoy)
        cuerpo_precio = (e.bloque_precio(formato_precio(precio.monto), vigencia_precio(precio)) if precio is not None
                         else '<span class="sa-nota">Sin precio registrado para este modelo.</span>')
        st.html(e.tarjeta_texto("Precio de hoy", cuerpo_precio))
    observaciones = st.text_input(
        "Observaciones (opcional)", key=p + "obs", max_chars=config.MAX_CARACTERES_OBSERVACIONES,
        placeholder="Por ejemplo: «Plumas limpiaparabrisas desgastadas»",
    )
    if sospecha is not None:
        st.caption(f"Para recordar la promoción se agregará «{registro_servicio.NOTA_PROMOCION}» a las observaciones; "
                   f"tus notas pueden tener hasta {registro_servicio.MAX_OBSERVACIONES_CON_PROMOCION} caracteres.")
    st.caption(f"La próxima visita se calcula a unos 6 meses: {etiqueta_fecha_con_mes(registro_servicio.proxima_visita(hoy))}.")

    fila, errores = None, []
    if id_servicio:
        if p + "id" not in st.session_state:
            st.session_state[p + "id"] = registro_servicio.id_nuevo(historial)
        fila = registro_servicio.construir_servicio(
            cita, id_servicio, int(km_capturado), id_asesor, observaciones, ahora, st.session_state[p + "id"],
            promocion=sospecha is not None)
        errores = registro_servicio.validar_servicio(t, fila, ahora)
        for mensaje in errores:
            st.error(mensaje, icon=":material/error:")
    if st.button("Revisar servicio", key=p + "revisar", type="primary", icon=":material/fact_check:",
                 disabled=fila is None or bool(errores)):
        st.session_state[p + "propuesta"] = fila
        st.rerun(scope="fragment")


def titulo_dialogo_servicio(t, id_cita):
    """«Registrar servicio - Nombre del cliente» (solo «Registrar servicio» si no se encuentra al dueño)."""
    cita = t["historial"][t["historial"]["id_historial"] == id_cita]
    auto = pd.DataFrame() if cita.empty else t["automoviles"][t["automoviles"]["id_automovil"] == cita.iloc[0]["id_automovil"]]
    dueno = pd.DataFrame() if auto.empty else t["clientes"][t["clientes"]["id_cliente"] == auto.iloc[0]["id_cliente"]]
    return "Registrar servicio" if dueno.empty else f"Registrar servicio - {nombre_completo(dueno.iloc[0])}"


def abrir_dialogo_servicio(t, id_cita):
    """Abre el diálogo de «Registrar servicio» de una cita (desde la ficha, Citas pendientes o Citas sin atender)."""
    st.dialog(titulo_dialogo_servicio(t, id_cita), width=ANCHO_DIALOGO_CITA)(cuerpo_dialogo_servicio)(id_cita)


def boton_registrar_servicio(t, cita, clave, hoy, etiqueta="Registrar servicio", **opciones):
    """Botón de una cita que abre el diálogo de registrar su servicio; solo si ya es de hoy o de un día anterior.

    `etiqueta` cambia el texto según el lugar («Recibir auto» en Citas pendientes). Regresa si se dibujó.
    """
    if not registro_servicio.se_puede_registrar(cita, hoy):
        return False
    if st.button(etiqueta, key=clave, icon=":material/build_circle:",
                 on_click=iniciar_dialogo_servicio, args=(cita["id_historial"],), **opciones):
        abrir_dialogo_servicio(t, cita["id_historial"])
    return True


def abrir_servicio_pedido(t):
    """Si otro diálogo (citas sin atender) pidió registrar el servicio de una cita, lo abre ahora (un diálogo no abre otro)."""
    id_cita = st.session_state.pop("abrir_servicio", None)
    if id_cita:
        iniciar_dialogo_servicio(id_cita)
        abrir_dialogo_servicio(t, id_cita)


# ---------------------------------------------------------------- citas sin atender (no asistió)

def descripcion_cita_sin_atender(t, cita):
    """'Viernes 20/Nov/2026 · 10:30 · Cliente · Explorer 2018 (placas)' de una cita vencida."""
    auto = t["automoviles"][t["automoviles"]["id_automovil"] == cita["id_automovil"]]
    dueno = pd.DataFrame() if auto.empty else t["clientes"][t["clientes"]["id_cliente"] == auto.iloc[0]["id_cliente"]]
    cliente = nombre_completo(dueno.iloc[0]) if not dueno.empty else "cliente no encontrado"
    detalle = cita["id_automovil"] if auto.empty else (
        f"{nombre_modelo(t['modelos'], auto.iloc[0]['id_modelo'])} {auto.iloc[0]['anio']} ({auto.iloc[0]['placas']})"
    )
    fecha = fecha_o_none(cita["fecha_cita"])
    cuando = etiqueta_fecha_con_mes(fecha) if fecha else cita["fecha_cita"]
    return f"{cuando} · {cita['hora_cita']} · {cliente} · {detalle}"


@st.dialog("Citas sin atender", width=ANCHO_DIALOGO_CITA)
def dialogo_no_asistio(ids_mostrados):
    """Lista las citas vencidas que el asesor vio al abrir; desmarca a quien sí llegó y confirma una sola vez.

    Solo se pueden marcar las de `ids_mostrados`: una cita que venza con el panel abierto no se marca sin
    que el asesor la haya visto (aparecerá en el aviso de la pantalla principal).
    """
    t = tablas_del_dialogo()
    if t is None:
        return
    ahora = config.ahora()
    vencidas = citas.citas_sin_atender(t["historial"], ahora)
    vencidas = vencidas[vencidas["id_historial"].isin(ids_mostrados)]
    ya_no_estan = len(ids_mostrados) - len(vencidas)
    if ya_no_estan:
        st.info(f"{ya_no_estan} cita{'s' if ya_no_estan != 1 else ''} de la lista ya no estaba pendiente "
                "(otra persona la atendió o la canceló) y se quitó.", icon=":material/info:")
    if vencidas.empty:
        st.success("Ya no hay citas sin atender en esta lista.", icon=":material/check_circle:")
        if st.button("Cerrar", key="no_asistio_cerrar"):
            st.rerun()
        return
    st.warning(
        f"El cliente no llegó {config.MINUTOS_ESPERA_CLIENTE} minutos después de la hora de estas citas. "
        "Quita la marca a quien sí haya llegado. Las que queden marcadas pasarán a «No asistió» y el auto "
        "podrá agendar una cita nueva. Las que sigan pendientes pasan solas a «No asistió» mañana.",
        icon=":material/event_busy:",
    )
    st.caption("Si el cliente sí llegó y se le atendió, usa **hoy** «Registrar servicio» en su cita: el servicio queda "
               "registrado y la cita pasa a «Cumplida».")
    elegidas = []
    for _, cita in vencidas.iterrows():
        col_cita, col_servicio = st.columns([4, 2], vertical_alignment="center")
        if col_cita.checkbox(descripcion_cita_sin_atender(t, cita), value=True, key=f"no_asistio_{cita['id_historial']}"):
            elegidas.append(cita["id_historial"])
        if col_servicio.button("Registrar servicio", key=f"sin_atender_servicio_{cita['id_historial']}",
                               icon=":material/build_circle:", width="stretch"):
            # Un diálogo no puede abrir otro: se cierra este y la página principal abre el del servicio
            st.session_state["abrir_servicio"] = cita["id_historial"]
            st.rerun()
    col_si, col_no = st.columns(2)
    if col_no.button("Cancelar", key="no_asistio_no", width="stretch", icon=":material/arrow_back:"):
        st.rerun()
    if col_si.button(
        f"Sí, marcar {len(elegidas)} como no asistió", key="no_asistio_si", type="primary", width="stretch",
        icon=":material/check:", disabled=not elegidas,
    ):
        errores = ejecutar_guardado(citas.marcar_no_asistio, elegidas, ahora)
        if errores:
            mostrar_errores(errores)
            return
        st.session_state["aviso_no_asistio"] = (
            "Se marcó 1 cita como no asistió." if len(elegidas) == 1
            else f"Se marcaron {len(elegidas)} citas como no asistió."
        )
        st.rerun()  # cierra el diálogo y vuelve a leer los CSV


MAXIMO_CITAS_EN_AVISO = 10  # las demás se resumen en «y N más»


def cerrar_citas_pasadas(t):
    """Al entrar: las citas de días anteriores que nadie atendió pasan solas a «No asistió».

    Avisa cuáles fueron y regresa los datos al día. Las de hoy no se tocan. Si no se puede escribir (por
    ejemplo, el CSV abierto en otro programa) lo explica y la app sigue; se vuelve a intentar al recargar.
    """
    ahora = config.ahora()
    if citas.citas_de_dias_anteriores(t["historial"], ahora).empty:
        return t  # lo normal: no se toca el disco
    try:
        marcadas = citas.cerrar_citas_de_dias_anteriores(ahora)
        t = tablas()  # cambió historial.csv
    except (ValueError, OSError) as error:  # ErrorCita y DatosInvalidos son ValueError
        st.warning(f"No se pudieron marcar como «No asistió» las citas de días anteriores. {error}",
                   icon=":material/warning:")
        return t
    if not marcadas.empty:
        cantidad = len(marcadas)
        renglones = [f"- {descripcion_cita_sin_atender(t, cita)}"
                     for _, cita in marcadas.head(MAXIMO_CITAS_EN_AVISO).iterrows()]
        if cantidad > MAXIMO_CITAS_EN_AVISO:
            renglones.append(f"- y {cantidad - MAXIMO_CITAS_EN_AVISO} más")
        titulo = ("1 cita de un día anterior pasó a «No asistió»" if cantidad == 1
                  else f"{cantidad} citas de días anteriores pasaron a «No asistió»")
        st.info(f"{titulo} porque no se registró su servicio:\n\n" + "\n".join(renglones),
                icon=":material/event_busy:")
    return t


def aviso_citas_sin_atender(t):
    """Aviso en la pantalla principal si hay citas a las que el cliente no llegó; abre el diálogo para marcarlas."""
    resultado = st.session_state.pop("aviso_no_asistio", None)
    if resultado:
        st.success(resultado, icon=":material/check_circle:")
    vencidas = citas.citas_sin_atender(t["historial"], config.ahora())
    if vencidas.empty:
        return
    cantidad = len(vencidas)
    st.warning(
        f"Hay {cantidad} cita{'s' if cantidad != 1 else ''} sin atender: el cliente no llegó "
        f"{config.MINUTOS_ESPERA_CLIENTE} minutos después de su hora. Si no se registra su servicio hoy, mañana "
        "pasan solas a «No asistió».",
        icon=":material/event_busy:",
    )
    if st.button("Revisar citas sin atender", key="abrir_no_asistio", icon=":material/fact_check:"):
        dialogo_no_asistio(tuple(vencidas["id_historial"]))  # la lista que ve el asesor queda fija al abrir


# ---------------------------------------------------------------- resetear datos

@st.dialog("Resetear datos", width=ANCHO_DIALOGO_CITA)
def dialogo_resetear():
    """Confirmación de «Resetear datos»: explica qué se reemplaza; los CSV solo cambian con «Sí, resetear»."""
    hoy = config.hoy()
    try:
        _, resumen = demo.preparar(hoy)  # solo calcula cómo quedarían; no escribe nada
    except (ValueError, OSError) as error:
        st.error(f"No se puede preparar el reseteo. {error}", icon=":material/error:")
        return
    st.warning(
        "Los datos se reemplazan por los de demostración, puestos al día para hoy. Lo que hayas registrado "
        "(clientes nuevos, citas agendadas o canceladas, servicios, citas marcadas como «No asistió») se pierde.",
        icon=":material/restart_alt:",
    )
    aviso_modo_prueba()
    recorrido = (f"Se recorren {resumen.semanas} semanas" if resumen.semanas else "Ya están al día")
    st.html(e.tarjeta_texto("Así quedan los datos", e.lista_datos([
        ("Hoy", etiqueta_fecha_con_mes(hoy)),
        ("Fechas del historial", recorrido),
        ("Servicios realizados", f"{resumen.servicios:,}"),
        ("Citas de hoy", f"{resumen.de_hoy} a lo largo del día; las que ya pasaron de hora salen en gris"
         if resumen.de_hoy else "Ninguna: hoy el taller no abre"),
        ("Citas programadas", f"{resumen.programadas:,} desde hoy"),
        ("No asistió", f"{resumen.no_asistio:,}"),
        ("Canceladas", f"{resumen.canceladas:,}"),
        ("Precios", f"Una lista por año, de {resumen.primer_anio_precios} a {resumen.ultimo_anio_precios} "
                    f"({resumen.filas_precios:,} precios)"),
    ])))
    col_no, col_si = st.columns(2)
    if col_no.button("No, volver", key="reset_no", width="stretch", icon=":material/arrow_back:"):
        st.rerun()
    if col_si.button("Sí, resetear", key="reset_si", type="primary", width="stretch", icon=":material/check:"):
        errores = ejecutar_guardado(demo.resetear, hoy)
        if errores:
            mostrar_errores(errores)
            return
        st.session_state["limpiar_estado"] = True  # se borra lo que quedó de los datos viejos al volver a dibujar
        st.session_state["aviso_reset"] = (
            f"Datos reseteados: la demostración quedó lista para hoy, {etiqueta_fecha_con_mes(hoy)}. "
            f"{resumen.servicios:,} servicios realizados y {resumen.programadas} citas programadas"
            + (f", {resumen.de_hoy} de ellas para hoy." if resumen.de_hoy else ".")
        )
        st.rerun()  # cierra el diálogo y vuelve a leer los CSV (cambió su fecha de modificación)


def limpiar_estado_tras_reset():
    """Después de resetear: olvida elecciones, citas a medias y avisos de los datos anteriores (conserva la sección)."""
    if st.session_state.pop("limpiar_estado", False):
        for clave in [c for c in st.session_state.keys() if c not in ("seccion", "aviso_reset")]:
            del st.session_state[clave]


# ---------------------------------------------------------------- citas pendientes

def titulo_del_dia(fecha, hoy):
    """'Hoy · Martes 24/Nov/2026', 'Mañana · …' o solo la fecha."""
    etiqueta = etiqueta_fecha_con_mes(fecha)
    if fecha == hoy:
        return f"Hoy · {etiqueta}"
    if fecha == hoy + timedelta(days=1):
        return f"Mañana · {etiqueta}"
    return etiqueta


def renglon_de_cita(t, cita, ahora, vencida=False):
    """HTML de una cita pendiente: hora, cliente y celular de contacto, auto, servicio y asesor.

    `vencida`: ya pasaron los minutos de espera; la tarjeta sale en gris (todavía se puede recibir el auto).
    """
    auto = t["automoviles"][t["automoviles"]["id_automovil"] == cita["id_automovil"]]
    dueno = pd.DataFrame() if auto.empty else t["clientes"][t["clientes"]["id_cliente"] == auto.iloc[0]["id_cliente"]]
    cliente = nombre_completo(dueno.iloc[0]) if not dueno.empty else "Cliente no encontrado"
    if auto.empty:
        nombre_auto, placas = cita["id_automovil"], "—"
    else:
        nombre_auto = f"{nombre_modelo(t['modelos'], auto.iloc[0]['id_modelo'])} {auto.iloc[0]['anio']}"
        placas = auto.iloc[0]["placas"]
    # El celular de la cita es el de contacto para esa visita; si falta, el del dueño
    celular = cita["telefono_contacto"] or (dueno.iloc[0]["telefono_celular"] if not dueno.empty else "")
    paquete = t["servicios"][t["servicios"]["id_servicio"] == cita["id_servicio"]]
    servicio = (f"{paquete.iloc[0]['montana']} · {km(paquete.iloc[0]['kilometraje_servicio'])}"
                if not paquete.empty else cita["id_servicio"])
    fecha = fecha_o_none(cita["fecha_cita"])
    avisos = ""
    if vencida:
        avisos = e.chip("Pasó su hora y no ha llegado", "gris")
    elif fecha is not None and datetime.combine(fecha, datetime.strptime(cita["hora_cita"], "%H:%M").time()) <= ahora:
        # Ya pasó su hora, pero el cliente todavía está dentro de los minutos de espera
        avisos = e.chip(f"Su hora ya pasó: se espera hasta {config.MINUTOS_ESPERA_CLIENTE} min después", "ambar")
    return e.renglon_cita(
        cita["hora_cita"], cliente, formato_telefono(celular), nombre_auto, placas, servicio,
        nombre_asesor(t["asesores"], cita["id_asesor"]), cita["id_historial"], avisos, hoy=fecha == ahora.date(),
        vencida=vencida,
    )


def seccion_citas_pendientes(t):
    """Citas PROGRAMADA de hoy en adelante, por fecha y hora y agrupadas por día (solo lee).

    A los MINUTOS_ESPERA_CLIENTE minutos de su hora una cita cuenta como «sin atender» (ver el aviso de arriba),
    de donde el asesor la marca como «No asistió». Si es de hoy sigue aquí en gris y se le puede recibir el auto;
    al día siguiente pasa sola a «No asistió» (ver `cerrar_citas_pasadas`).
    """
    ahora = config.ahora()
    hoy = ahora.date()
    with st.container(key="citas_pendientes"):  # borde de sección (ver estilos.py)
        st.html(e.titulo_seccion("Citas pendientes", "Por día y hora, desde hoy"))
        ilegibles = citas.citas_ilegibles(t["historial"])
        if not ilegibles.empty:
            st.warning(
                f"{len(ilegibles)} cita{'s' if len(ilegibles) != 1 else ''} programada"
                f"{'s' if len(ilegibles) != 1 else ''} con fecha u hora ilegible no aparece"
                f"{'n' if len(ilegibles) != 1 else ''} aquí. Corrígela{'s' if len(ilegibles) != 1 else ''} en "
                f"`historial.csv`: {', '.join(ilegibles['id_historial'])}.",
                icon=":material/warning:",
            )
        pendientes = citas.citas_en_lista(t["historial"], ahora)
        if pendientes.empty:
            st.info("No hay citas pendientes: no hay ninguna programada de hoy en adelante.",
                    icon=":material/event_available:")
            return
        vencidas = set(citas.citas_sin_atender(t["historial"], ahora)["id_historial"])
        total = len(pendientes)
        st.caption(
            f"{total} cita{'s' if total != 1 else ''} programada{'s' if total != 1 else ''}. Las de hoy en gris ya "
            f"pasaron {config.MINUTOS_ESPERA_CLIENTE} minutos de su hora; todavía puedes recibir el auto."
        )
        for dia, del_dia in pendientes.groupby("fecha_cita", sort=True):
            fecha = fecha_o_none(dia)
            n = len(del_dia)
            st.html(e.encabezado_dia(titulo_del_dia(fecha, hoy), f"{n} cita{'s' if n != 1 else ''}"))
            for _, cita in del_dia.iterrows():
                # Cada cita: su tarjeta y, a la derecha, «Recibir auto» (abre el mismo diálogo que «Registrar
                # servicio»; solo las de hoy, porque ya puede llegar el cliente)
                col_cita, col_boton = st.columns([5, 1.4], vertical_alignment="center")
                col_cita.html(renglon_de_cita(t, cita, ahora, vencida=cita["id_historial"] in vencidas))
                with col_boton:
                    boton_registrar_servicio(t, cita, f"registrar_cita_{cita['id_historial']}", hoy,
                                             etiqueta="Recibir auto", width="stretch")


# ---------------------------------------------------------------- cliente nuevo

@st.dialog("Confirmar cliente nuevo", width=ANCHO_DIALOGO_CITA)
def dialogo_alta(cliente, auto, cita):
    """Resume el cliente, el auto y la cita; los CSV solo cambian con «Sí, registrar cliente»."""
    t = tablas_del_dialogo()
    if t is None:
        return
    st.warning("Revisa los datos. No se guarda nada hasta que confirmes.", icon=":material/fact_check:")
    aviso_modo_prueba()
    modelo = nombre_modelo(t["modelos"], auto["id_modelo"])
    servicio = t["servicios"][t["servicios"]["id_servicio"] == cita["id_servicio"]].iloc[0]
    fecha = date.fromisoformat(cita["fecha_cita"])
    asesor = citas.nombre_asesor(t["asesores"], cita["id_asesor"])
    precio = precios.precio_del_servicio(
        t["modelos"], t["precios"], auto["id_modelo"], cita["id_servicio"], fecha)
    texto_precio = (f"{formato_precio(precio.monto)} ({precio.descripcion_clase})" if precio is not None
                    else "Sin precio registrado para este modelo")
    st.html(e.tarjeta_texto("Cliente", e.lista_datos([
        ("Nombre", nombre_completo(cliente)),
        ("Celular", formato_telefono(cliente["telefono_celular"])),
        ("Correo", cliente["correo"]),
    ])))
    st.html(e.tarjeta_texto("Auto", e.lista_datos([
        ("Modelo", f"{modelo} {auto['anio']}"),
        ("Placas", auto["placas"]),
        ("Color", auto["color"]),
        ("Número de serie", auto["numero_serie"]),
        ("Kilometraje", km(cita["kilometraje"])),
    ])))
    st.html(e.tarjeta_texto("Cita", e.lista_datos([
        ("Fecha", etiqueta_fecha_con_mes(fecha)),
        ("Hora", cita["hora_cita"]),
        ("Asesor", asesor),
        ("Servicio", f"{servicio['montana']} · {km(servicio['kilometraje_servicio'])}"),
        ("Precio", texto_precio),
    ])))

    col_no, col_si = st.columns(2)
    if col_no.button("No, volver", key="alta_no", width="stretch", icon=":material/arrow_back:"):
        st.rerun()  # el formulario sigue como estaba
    if col_si.button("Sí, registrar cliente", key="alta_si", type="primary", width="stretch",
                     icon=":material/check:"):
        errores = ejecutar_guardado(alta_cliente.registrar, cliente, auto, cita, config.ahora())
        if errores:
            mostrar_errores(errores)
            return
        texto = (
            f"Cliente registrado: {nombre_completo(cliente)} ({cliente['id_cliente']}), {modelo} {auto['anio']} "
            f"placas {auto['placas']} ({auto['id_automovil']}). Cita: {etiqueta_fecha_con_mes(fecha)} a las "
            f"{cita['hora_cita']} con {asesor} ({cita['id_historial']})."
        )
        if fecha == config.hoy():
            texto += " Cuando recibas el auto, usa «Recibir auto» en «Citas pendientes»."
        st.session_state["aviso_alta"] = texto
        st.session_state["alta_numero"] = st.session_state.get("alta_numero", 0) + 1  # formulario en blanco
        st.rerun()  # cierra el diálogo y vuelve a leer los CSV


def seccion_cliente_nuevo(t):
    """Formulario para quien nunca ha venido: datos del cliente, de su auto y de su próxima cita."""
    ahora = config.ahora()
    hoy = ahora.date()
    numero = st.session_state.get("alta_numero", 0)  # cambia al guardar: así los campos salen vacíos
    p = f"alta{numero}_"
    pc = f"cita_nuevo{numero}_"  # empieza con «cita_» para que el calendario tenga el mismo diseño (estilos.py)
    servicios = t["servicios"]

    with st.container(key="cliente_nuevo"):  # borde de sección (ver estilos.py)
        st.html(e.titulo_seccion("Cliente nuevo", "Para quien nunca ha venido: sus datos, su auto y su próxima cita"))
        aviso = st.session_state.pop("aviso_alta", None)  # alta recién hecha (se muestra una vez)
        if aviso:
            st.success(aviso, icon=":material/person_add:")

        st.subheader("1. Datos del cliente", anchor=False)
        col_nombre, col_paterno, col_materno = st.columns(3)
        nombre = col_nombre.text_input("Nombre(s)", key=p + "nombre", max_chars=alta_cliente.MAX_NOMBRE)
        paterno = col_paterno.text_input("Apellido paterno", key=p + "paterno", max_chars=alta_cliente.MAX_NOMBRE)
        materno = col_materno.text_input("Apellido materno", key=p + "materno", max_chars=alta_cliente.MAX_NOMBRE)
        col_celular, col_correo = st.columns(2)
        telefono = col_celular.text_input(
            "Celular", key=p + "telefono", type="phone", max_chars=20, placeholder="56-5487-8963",
            help="10 dígitos; los guiones se ponen solos. No puede ser de otro cliente.")
        digitos = len(alta_cliente.limpiar_celular(telefono))
        if digitos and digitos != alta_cliente.DIGITOS_CELULAR:
            col_celular.caption(f":red[El celular debe tener {alta_cliente.DIGITOS_CELULAR} dígitos (van {digitos}).]")
        correo = col_correo.text_input(
            "Correo electrónico", key=p + "correo", max_chars=alta_cliente.MAX_CORREO,
            placeholder="nombre@ejemplo.com")

        st.subheader("2. Datos del auto", anchor=False)
        ordenados = t["modelos"].sort_values("modelo")
        modelos = {m["id_modelo"]: f"{m['marca']} {m['modelo']}" for _, m in ordenados.iterrows()}
        col_modelo, col_anio = st.columns(2)
        id_modelo = col_modelo.selectbox(
            "Modelo", options=list(modelos), format_func=modelos.get, index=None,
            placeholder="Elige o escribe el modelo", key=p + "modelo")
        anio = col_anio.selectbox(
            "Año", options=list(range(hoy.year + 1, alta_cliente.ANIO_MINIMO - 1, -1)), index=None,
            placeholder="Elige el año", key=p + "anio")
        col_placas, col_color, col_serie = st.columns(3)
        placas = col_placas.text_input("Placas", key=p + "placas", max_chars=12, placeholder="ABC-123-D")
        color = col_color.selectbox(
            "Color", options=sorted({c.upper() for c in t["automoviles"]["color"] if c}), index=None,
            accept_new_options=True, placeholder="Elige o escribe el color", key=p + "color")
        serie = col_serie.text_input(
            "Número de serie", key=p + "serie", max_chars=alta_cliente.LARGO_SERIE,  # al llegar a 17 se bloquea
            placeholder=f"{alta_cliente.LARGO_SERIE}, sin I, O ni Q",
            help=f"{alta_cliente.LARGO_SERIE} letras o números. Nunca lleva I, O ni Q: se confunden con 1 y 0. "
                 "No puede ser de otro auto.")
        capturada = alta_cliente.limpiar_serie(serie)
        if capturada:  # se avisa al capturarlo, sin esperar a «Revisar registro»
            for mensaje in alta_cliente.errores_de_serie(capturada):
                col_serie.caption(f":red[{mensaje}]")

        st.subheader("3. Próxima cita", anchor=False)
        # ---- kilometraje y, según él, el servicio sugerido (se puede cambiar)
        clave_km = pc + "km"
        col_km, col_servicio = st.columns(2)
        with col_km:  # auto nuevo: no hay kilometraje anterior, solo debe ser mayor que cero
            km_capturado = campo_km(clave_km, None, "El que marca el auto hoy. Al capturarlo se sugiere el servicio.",
                                    ejemplo="Ejemplo: 49,800", minimo=1)
        sugerencia, error_sugerencia = calcular_sugerencia(servicios, None, km_capturado or None)
        sugerido_id = sugerencia.paquete["id_servicio"] if sugerencia is not None else None
        if st.session_state.get(pc + "servicio_base", "sin iniciar") != sugerido_id or pc + "servicio" not in st.session_state:
            st.session_state[pc + "servicio"] = sugerido_id
            st.session_state[pc + "servicio_base"] = sugerido_id
        etiquetas = {
            s["id_servicio"]: f"{s['montana']} · {int(s['kilometraje_servicio']):,} km"
            for _, s in servicios.sort_values("kilometraje_servicio").iterrows()
        }
        with col_servicio:
            id_servicio = st.selectbox(
                "Servicio", options=list(etiquetas), format_func=etiquetas.get, index=None,
                placeholder="Elige el servicio", key=pc + "servicio")
            if error_sugerencia is not None:
                st.warning(f"No se pudo calcular el servicio sugerido: {error_sugerencia}", icon=":material/warning:")
            elif sugerencia is not None:
                st.caption(f"Sugerido por su kilometraje: {sugerencia.paquete['montana']}.")
            else:
                st.caption("Captura el kilometraje para sugerir el servicio.")

        # ---- fecha, asesor y hora (las mismas reglas que cualquier cita)
        if citas.asesores_activos(t["asesores"]).empty:
            st.error("No hay asesores activos para asignar la cita.", icon=":material/error:")
            return
        if st.session_state.get(pc + "fecha") is None or st.session_state[pc + "fecha"] < hoy:
            st.session_state[pc + "fecha"] = citas.fecha_inicial(ahora)
        col_fecha, col_hora = st.columns(2)
        with col_fecha:
            st.markdown("Fecha")
            fecha = calendario_de_fechas(pc, hoy, ahora, citas.fecha_maxima(hoy))
        with col_hora:
            id_asesor = elegir_asesor(t, None, fecha, pc)
            elegir_hora(t, id_asesor, fecha, ahora, pc)

        if id_servicio is not None:
            precio = precios.precio_del_servicio(t["modelos"], t["precios"], id_modelo, id_servicio, fecha)
            if id_modelo is not None:
                tarjetas_del_servicio(servicios, id_servicio, precio)
            else:
                st.caption("Elige el modelo del auto para ver el precio del servicio.")

        if st.button("Revisar registro", key=p + "revisar", type="primary", icon=":material/fact_check:"):
            cliente = alta_cliente.construir_cliente(t, nombre, paterno, materno, telefono, correo, ahora)
            auto = alta_cliente.construir_auto(
                t, cliente["id_cliente"], id_modelo, anio, placas, color, serie, ahora)
            km_texto = km_capturado if km_capturado is not None else st.session_state[clave_km]
            cita = alta_cliente.construir_cita(
                t, cliente, auto, fecha, st.session_state.get(pc + "hora"), id_asesor, id_servicio, km_texto, ahora)
            errores = alta_cliente.validar_alta(t, cliente, auto, cita, ahora)
            if errores:
                mostrar_errores(errores)
            else:
                dialogo_alta(cliente, auto, cita)


# ---------------------------------------------------------------- clientes a recuperar

@st.cache_data(show_spinner="Buscando clientes a recuperar…")
def _a_recuperar_en_cache(firma, hoy):
    """Autos por recuperar; se recalcula solo si cambia un CSV o pasa el día (el cálculo tarda un par de segundos)."""
    return recuperar.clientes_a_recuperar(_tablas_en_cache(firma), hoy)


def fecha_corta(fecha):
    """'08/Abr/2017'."""
    return f"{fecha.day:02d}/{e.MESES[fecha.month - 1][:3].capitalize()}/{fecha.year}"


def texto_dias(dias):
    """'3,517 días' ('1 día' en singular)."""
    return f"{dias:,} día{'s' if dias != 1 else ''}"


def renglon_a_recuperar(c):
    """HTML del renglón de un auto por recuperar."""
    avisos = ""
    if c.vencido:
        avisos += e.chip("Servicio vencido", "rojo", con_icono="alerta")
    if c.no_asistio:
        avisos += e.chip("No asistió a su última cita", "ambar")
    return e.renglon_recuperar(
        c.cliente,
        formato_telefono(c.celular),
        e.chip_retraso(f"{texto_dias(c.dias_retraso)} de retraso", c.dias_retraso),
        f"{c.modelo} {c.anio}",
        c.placas,
        fecha_corta(c.ultima_visita),
        c.ultimo_servicio,
        km(c.km) if c.km is not None else "Sin registro",
        c.servicio_toca or "No se pudo calcular",
        avisos,
    )


def seccion_recuperar(t):
    """Los autos que no han regresado, en dos pestañas: «Por recuperar» (de 6 meses a 2 años) y «Perdidos» (más de 2 años).

    Cada auto es una tarjeta con el celular y el botón para agendar cita; el color de la tarjeta sube de azul
    hielo (6 meses) a rojo fuego (5 años o más) según los días desde su último servicio.
    """
    with st.container(key="recuperar"):  # borde de sección (ver estilos.py)
        st.html(e.titulo_seccion("Clientes a recuperar", "Autos sin cita programada que no han regresado"))
        aviso = st.session_state.pop("aviso_cita", None)  # cita recién agendada desde esta lista (se muestra una vez)
        if aviso:
            st.success(aviso["texto"], icon=":material/event_available:")

        lista = _a_recuperar_en_cache(firma_datos(), config.hoy())
        if not lista:
            st.info("No hay autos por recuperar: todos tienen cita programada o vinieron hace menos de 6 meses.",
                    icon=":material/check_circle:")
            return
        por_recuperar, perdidos = recuperar.separar(lista)
        st.html(e.leyenda_retraso())
        st.html(e.estilo_tarjetas_retraso([(f"fila_recuperar_{c.id_automovil}", c.dias_retraso) for c in lista]))
        pestana_recuperar, pestana_perdidos = st.tabs([
            f"Por recuperar ({len(por_recuperar)})", f"Perdidos ({len(perdidos)})",
        ])
        with pestana_recuperar:
            tarjetas_a_recuperar(
                t, por_recuperar, "De 6 meses a 2 años sin venir: todavía se pueden recuperar.",
                "Ningún auto sin cita programada lleva entre 6 meses y 2 años sin venir.")
        with pestana_perdidos:
            tarjetas_a_recuperar(
                t, perdidos, "Más de 2 años sin venir: se consideran perdidos.",
                "Ningún auto sin cita programada lleva más de 2 años sin venir.")


def tarjetas_a_recuperar(t, lista, descripcion, texto_vacio):
    """Una tarjeta por auto, del que más días lleva sin venir al que menos, con su botón «Agendar cita»."""
    if not lista:
        st.info(texto_vacio, icon=":material/check_circle:")
        return
    st.caption(
        f"{len(lista)} auto{'s' if len(lista) != 1 else ''} · {descripcion} "
        "Los días se cuentan desde su último servicio."
    )
    for c in lista:
        with st.container(key=f"fila_recuperar_{c.id_automovil}"):  # tarjeta del auto (color en estilos.py)
            col_texto, col_boton = st.columns([6, 1], vertical_alignment="center")
            col_texto.html(renglon_a_recuperar(c))
            if col_boton.button(
                "Agendar cita", key=f"recuperar_agendar_{c.id_automovil}", type="primary", width="stretch",
                icon=":material/event:", on_click=iniciar_dialogo_cita, args=(c.id_automovil,),
            ):
                abrir_dialogo_cita(t, c.id_automovil)


@st.cache_data(show_spinner=False)
def _servicios_en_cache(firma, hoy):
    """Servicios realizados con su precio; se recalcula solo si cambia un CSV o pasa el día."""
    return estadisticas.servicios_realizados(_tablas_en_cache(firma), hoy)


def recuadro_autos(servicios, anio, hoy):
    """Arriba a la izquierda: autos atendidos del año y barras por mes."""
    with st.container(key="est_autos"):
        total = estadisticas.total_autos(servicios, anio)
        periodo = f"en lo que va de {anio}" if anio == hoy.year else f"en {anio}"
        st.html(e.cifra_titulo(f"{total:,}", f"autos atendidos {periodo}"))
        st.altair_chart(
            graficas.barras_por_mes(estadisticas.autos_por_mes(servicios, anio, hoy), "autos", "Autos atendidos",
                                    e.AZUL_ACERO, ",.0f"),
            width="stretch", alt=f"Autos atendidos por mes en {anio}: {total} en total",
        )


def recuadro_asesores(servicios, asesores, anio):
    """Arriba a la derecha: por asesor, sus autos atendidos (barra) y las ventas que generó."""
    with st.container(key="est_asesores"):
        st.html(e.titulo_recuadro("Asesores"))
        df = estadisticas.por_asesor(servicios, asesores, anio)
        hay_precios = estadisticas.hay_precios(servicios, anio)
        columnas = {
            "asesor": st.column_config.TextColumn("Asesor"),
            "autos": st.column_config.ProgressColumn(
                "Autos atendidos", format="%d autos", min_value=0, max_value=max(int(df["autos"].max()), 1)),
            "ventas": st.column_config.NumberColumn("Venta total", format="$%,d"),
        }
        mostrar = df[["asesor", "autos", "ventas"] if hay_precios else ["asesor", "autos"]]
        st.dataframe(mostrar, hide_index=True, column_config=columnas, width="stretch",
                     alt=f"Autos atendidos y ventas por asesor en {anio}")
        if hay_precios:
            st.caption(f"Total: {int(df['autos'].sum()):,} autos · {formato_precio(int(df['ventas'].sum()))}.")
        else:
            st.caption(f"Sin ventas: no hay lista de precios para {anio}.")


def recuadro_ventas(servicios, anio, hoy, tabla_precios):
    """Abajo a la izquierda: ventas del año y pastel por mes."""
    with st.container(key="est_ventas"):
        st.html(e.titulo_recuadro("Ventas mensuales"))
        if not estadisticas.hay_precios(servicios, anio):
            primera = fecha_o_none(tabla_precios["vigente_desde"].min()) if not tabla_precios.empty else None
            desde = f" La primera lista rige desde el {fecha_corta(primera)}." if primera else ""
            st.info(f"No hay lista de precios para {anio}, así que no se pueden calcular las ventas.{desde}",
                    icon=":material/info:")
            return
        total = estadisticas.total_ventas(servicios, anio)
        periodo = f"en lo que va de {anio}" if anio == hoy.year else f"en {anio}"
        st.html(e.cifra_titulo(f"${total:,}", f"MXN en ventas {periodo}"))
        por_mes = estadisticas.ventas_por_mes(servicios, anio, hoy)
        st.altair_chart(graficas.pastel_ventas(por_mes), width="stretch",
                        alt=f"Ventas por mes en {anio}: {formato_precio(total)} en total")
        mejor = por_mes.loc[por_mes["ventas"].idxmax()]
        st.caption(
            f"Mejor mes: {mejor['mes_nombre']} ({formato_precio(int(mejor['ventas']))}). "
            "Cada servicio suma el precio de lista de su paquete según la clase del modelo (IVA incluido)."
        )
        sin_precio = estadisticas.servicios_sin_precio(servicios, anio)
        if sin_precio:
            st.caption(f"{sin_precio} servicio{'s' if sin_precio != 1 else ''} sin precio registrado no suma{'n' if sin_precio != 1 else ''}.")


def recuadro_clientes(t, servicios, hoy):
    """Abajo a la derecha: autos activos, por recuperar y perdidos (a hoy, no del año elegido)."""
    with st.container(key="est_clientes"):
        st.html(e.titulo_recuadro("Clientes activos, por recuperar y perdidos"))
        lista = _a_recuperar_en_cache(firma_datos(), hoy)
        estado = estadisticas.estado_de_autos(t, servicios, lista)
        st.html(e.rejilla([
            e.tarjeta_dato("Activos", f"{estado['activos']:,}", "Con servicio al corriente"),
            e.tarjeta_dato("Por recuperar", f"{estado['por_recuperar']:,}", "De 6 meses a 2 años sin venir"),
            e.tarjeta_dato("Perdidos", f"{estado['perdidos']:,}", "Más de 2 años sin venir"),
        ]))
        st.altair_chart(
            graficas.barra_estados([("Activos", estado["activos"]), ("Por recuperar", estado["por_recuperar"]),
                                    ("Perdidos", estado["perdidos"])]),
            width="stretch",
            alt=(f"De los autos con servicio, {estado['activos']} están activos, {estado['por_recuperar']} por "
                 f"recuperar y {estado['perdidos']} perdidos"),
        )
        st.caption(
            "Cuenta autos (un cliente con dos autos cuenta dos veces), igual que la sección «Clientes a recuperar»; "
            "es la situación de hoy, no del año elegido. "
            f"{estado['sin_visitas']} autos nunca han venido a servicio y no se cuentan."
        )


def recuadro_paquetes(servicios, catalogo, anio):
    """A lo ancho: servicios realizados por paquete (montaña), dibujados como el perfil de una montaña."""
    with st.container(key="est_paquetes"):
        st.html(e.titulo_recuadro("Servicios realizados por paquete"))
        df = estadisticas.servicios_por_paquete(servicios, catalogo, anio)
        total = int(df["servicios"].sum())
        if total == 0:
            st.info(f"No hay servicios realizados en {anio}.", icon=":material/info:")
            return
        mejor = df[df["servicios"] == df["servicios"].max()]
        st.altair_chart(
            graficas.perfil_montana(df), width="stretch",
            alt=f"Servicios por paquete en {anio}: el más solicitado es {', '.join(mejor['montana'])} con "
                f"{int(mejor['servicios'].iloc[0])} de {total}",
        )
        nombres = ", ".join(f"{m} ({k:,} km)" for m, k in zip(mejor["montana"], mejor["km"]))
        st.caption(
            f"Más solicitado: {nombres} con {int(mejor['servicios'].iloc[0]):,} de {total:,} servicios. "
            "Los paquetes van de menor a mayor kilometraje; la silueta sube con los servicios de cada uno."
        )


def recuadro_citas(t, anio, hoy):
    """Abajo, a lo ancho: citas que el cliente no atendió (NO_ASISTIO) en el año."""
    with st.container(key="est_citas"):
        st.html(e.titulo_recuadro("Citas no atendidas por los clientes"))
        vencidas = estadisticas.citas_ya_vencidas(t, anio)
        faltaron, cerradas, porcentaje = estadisticas.resumen_no_asistio(vencidas)
        col_cifra, col_grafica = st.columns([1, 2], vertical_alignment="center")
        with col_cifra:
            st.html(e.cifra_titulo(f"{faltaron:,}", f"citas no atendidas en {anio}"))
            st.caption(
                f"Son el {porcentaje:.1f} % de las {cerradas:,} citas que ya tuvieron su día (cumplidas más no "
                "asistió). No cuentan las canceladas ni las programadas."
            )
        with col_grafica:
            st.altair_chart(
                graficas.barras_por_mes(estadisticas.no_asistio_por_mes(vencidas, anio, hoy), "no_asistio",
                                        "Citas no atendidas", graficas.COLOR_NO_ASISTIO, ",.0f", alto=200),
                width="stretch", alt=f"Citas no atendidas por mes en {anio}: {faltaron} en total",
            )


def seccion_estadisticas(t):
    """Tablero de estadísticas (solo lee): autos atendidos, asesores, ventas, estado de los clientes y citas no atendidas."""
    hoy = config.hoy()
    servicios = _servicios_en_cache(firma_datos(), hoy)
    with st.container(key="estadisticas"):
        col_titulo, col_anio = st.columns([4, 1], vertical_alignment="bottom")
        col_titulo.html(e.titulo_seccion("Estadísticas", "Del historial de servicios y la lista de precios"))
        anio = col_anio.selectbox("Año", estadisticas.anios(servicios, hoy), key="anio_estadisticas")

        arriba_izquierda, arriba_derecha = st.columns(2)
        with arriba_izquierda:
            recuadro_autos(servicios, anio, hoy)
        with arriba_derecha:
            recuadro_asesores(servicios, t["asesores"], anio)
        abajo_izquierda, abajo_derecha = st.columns(2)
        with abajo_izquierda:
            recuadro_ventas(servicios, anio, hoy, t["precios"])
        with abajo_derecha:
            with st.spinner("Contando clientes…"):
                recuadro_clientes(t, servicios, hoy)
        recuadro_paquetes(servicios, t["servicios"], anio)
        recuadro_citas(t, anio, hoy)


# ---------------------------------------------------------------- página

e.aplicar_estilos()
captura.activar()  # mayúsculas al escribir y celular con guiones
e.encabezado(config.hoy())

try:
    datos_supabase.activar()  # Supabase si está en secrets.toml; si no, los CSV
    t = tablas()
except (DatosInvalidos, OSError) as error:
    # Un valor ilegible en un CSV (p. ej. un km vacío) o una base sin conexión se explican en pantalla
    st.error(f"No se pueden leer los datos. {error}", icon=":material/error:")
    st.stop()

SECCION_BUSCAR, SECCION_CITAS = "Buscar cliente", "Citas pendientes"
SECCION_RECUPERAR, SECCION_ESTADISTICAS = "Clientes a recuperar", "Estadísticas"
SECCION_NUEVO = "Cliente nuevo"
limpiar_estado_tras_reset()
col_seccion, col_reset = st.columns([5, 1], vertical_alignment="center")
with col_seccion:
    seccion = st.segmented_control(
        "Sección", [SECCION_BUSCAR, SECCION_CITAS, SECCION_NUEVO, SECCION_RECUPERAR, SECCION_ESTADISTICAS],
        default=SECCION_BUSCAR, key="seccion", label_visibility="collapsed",
    )
with col_reset:
    if st.button("Resetear datos", key="abrir_reset", icon=":material/restart_alt:", width="stretch"):
        dialogo_resetear()

aviso_reset = st.session_state.pop("aviso_reset", None)  # resultado de un reseteo recién hecho (se muestra una vez)
if aviso_reset:
    st.success(aviso_reset, icon=":material/restart_alt:")

texto_servicio_registrado = st.session_state.pop("aviso_servicio", None)  # servicio recién registrado (se muestra una vez)
if texto_servicio_registrado:
    st.success(texto_servicio_registrado, icon=":material/build_circle:")
texto_promocion = st.session_state.pop("aviso_por_fuera", None)
if texto_promocion:
    alerta_por_fuera(texto_promocion)

t = cerrar_citas_pasadas(t)  # antes de dibujar: lo que sigue ya ve esas citas como «No asistió»
aviso_citas_sin_atender(t)
abrir_servicio_pedido(t)  # si el asesor pidió registrar el servicio desde la lista de citas sin atender

if seccion == SECCION_CITAS:
    seccion_citas_pendientes(t)
    st.stop()

if seccion == SECCION_NUEVO:
    seccion_cliente_nuevo(t)
    st.stop()

if seccion == SECCION_RECUPERAR:
    seccion_recuperar(t)
    st.stop()  # el resto de la página es la búsqueda de clientes

if seccion == SECCION_ESTADISTICAS:
    seccion_estadisticas(t)
    st.stop()

ETIQUETA_BUSQUEDA = "Buscar por ID del auto, ID del cliente, nombre, celular, modelo, color o placas del auto"
PLACEHOLDER_BUSQUEDA = "Nombre, celular, modelo, placas o ID"

with st.container(key="buscador"):  # borde de sección (ver estilos.py)
    # Busca mientras se escribe (live): la lista se acota con cada letra, tras una pausa de 300 ms
    texto = st.text_input(
        ETIQUETA_BUSQUEDA,
        key="busqueda",
        type="search",  # trae el botón con tache al extremo derecho para borrar el contenido
        placeholder=PLACEHOLDER_BUSQUEDA,
        icon=":material/search:",
        live="300ms",
        label_visibility="collapsed",  # la etiqueta no se ve (el texto de ayuda ya lo explica); se conserva para lectores de pantalla
    )
    st.html(
        '<div class="sa-chips">'
        + e.chip("Nombre de Cliente")
        + e.chip(f"Celular · {MIN_DIGITOS_TELEFONO}+ dígitos") + e.chip("Modelo y color del auto") + e.chip("Placas")
        + "</div>"
    )

tipo, valor = detectar_tipo(texto or "")

if tipo == "vacio":
    # La indicación para empezar va como placeholder del buscador; con solo espacios se avisa
    if texto:
        st.caption("Solo hay espacios: escribe un ID, nombre, celular, modelo o placas para buscar.")

elif tipo == "id_incompleto":
    st.caption("Formato esperado: `AUT-` + 3 caracteres o `CL-` + 5 caracteres (letras o números).")

elif tipo == "telefono_incompleto":
    st.caption(f"Escribe al menos {MIN_DIGITOS_TELEFONO} dígitos del celular para buscar.")

elif tipo == "auto":
    mostrar_auto_con_dueno(t, valor)

elif tipo == "cliente":
    clientes = t["clientes"]
    fila = clientes[clientes["id_cliente"] == valor]
    if fila.empty:
        aviso_registro(f"No encontramos el cliente `{valor}`. Prueba con su nombre o su celular.")
    else:
        id_auto = seccion_cliente(t, fila.iloc[0])
        if id_auto:
            mostrar_ficha(t, id_auto)

elif tipo == "telefono":
    mostrar_resultados(
        t,
        buscar_por_telefono(t["clientes"], valor),
        valor,
        f"Ningún cliente tiene un celular que empiece con {recortar(valor)}.",
    )

else:  # búsqueda por texto: nombre del cliente, modelo o placas del auto
    mostrar_busqueda_nombre(t, valor)
