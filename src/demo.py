"""Resetear datos: deja los CSV de demostración listos para la fecha de hoy.

La copia limpia vive en `datos_demo/` (config.CARPETA_DEMO) con las fechas del día en que se generó (la «ancla»:
la fecha_registro más reciente de su historial). Para ponerla al día se recorren **todas** las fechas la misma
cantidad de semanas completas, la mayor que no deje nada registrado en el futuro:

- se conserva todo lo coherente: kilometrajes, vínculos cita → servicio, día de la semana y hora de cada cita,
  y los bloques de cada asesor (nadie queda en domingo ni con dos citas a la misma hora);
- el historial queda «como si hoy fuera hoy»: servicios hasta hoy, citas por atender en los próximos días,
  no asistió y canceladas;
- hoy quedan CITAS_DE_HOY citas programadas repartidas a lo largo del día (según la hora a la que se mire, unas
  ya vencieron y otras siguen pendientes) y no queda ninguna programada en días anteriores;
- los precios se arman para **cada año** desde el primero con servicios hasta el actual: las listas de la copia
  se conservan tal cual y los demás años suben o bajan INFLACION_ANUAL por año.

Lógica pura (sin Streamlit). `preparar` no escribe nada; `resetear` escribe los 7 CSV de golpe y, si algo falla
a la mitad, deja los originales como estaban.
"""

import csv
import io
from dataclasses import dataclass
from datetime import date, timedelta

import citas
import config
import datos

# Columnas con fecha de cada tabla que se recorren (las de precios se arman aparte)
COLUMNAS_FECHA = {
    "clientes": ["fecha_alta"],
    "automoviles": ["fecha_alta"],
    "asesores": ["fecha_alta"],
    "historial": ["fecha_registro", "fecha_cita", "fecha_servicio", "proxima_visita"],
}
# Cuánto sube la lista de precios de un año al siguiente (6 %)
INFLACION_ANUAL = 1.06
# Citas programadas que quedan para el día en que se resetea (ninguna si es domingo: el taller no abre)
CITAS_DE_HOY = 10


@dataclass
class Resumen:
    """Qué quedó (o quedaría) después de resetear; sirve para la pantalla de confirmación y el aviso final."""

    hoy: date
    ancla: date               # fecha del día en que se generó la copia de demostración
    semanas: int              # cuántas semanas se recorrieron las fechas
    servicios: int            # servicios realizados
    programadas: int          # citas programadas, de hoy en adelante
    de_hoy: int               # de ellas, las de hoy
    no_asistio: int
    canceladas: int
    primer_anio_precios: int
    ultimo_anio_precios: int
    filas_precios: int

    @property
    def dias(self):
        return self.semanas * 7


def _leer(carpeta, archivo):
    """Filas (listas de texto) de un CSV, con el encabezado como primera fila."""
    ruta = carpeta / archivo
    if not ruta.exists():
        raise FileNotFoundError(f"Falta {archivo} en la copia de demostración ({carpeta}).")
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def _texto(filas):
    """Las filas como CSV con el mismo formato que los archivos: coma, comillas solo si hacen falta y fin de línea LF."""
    salida = io.StringIO(newline="")
    csv.writer(salida, lineterminator="\n").writerows(filas)
    return salida.getvalue()


def _fecha_o_none(valor):
    try:
        return date.fromisoformat(valor)
    except ValueError:  # vacía o mal escrita: no se toca
        return None


def fecha_ancla(carpeta=config.CARPETA_DEMO):
    """Fecha de la copia de demostración: la fecha_registro más reciente de su historial."""
    filas = _leer(carpeta, datos.ARCHIVOS["historial"])
    columna = filas[0].index("fecha_registro")
    fechas = [f for f in (_fecha_o_none(fila[columna]) for fila in filas[1:]) if f is not None]
    if not fechas:
        raise ValueError("El historial de la copia de demostración no tiene fechas de registro.")
    return max(fechas)


def semanas_a_recorrer(ancla, hoy):
    """Semanas completas de diferencia entre la ancla y hoy (hacia abajo: nada queda en el futuro)."""
    return (hoy - ancla).days // 7


def _recorrer(filas, columnas, dias):
    """Copia de las filas con las columnas de fecha recorridas `dias` días; lo demás queda igual."""
    posiciones = [filas[0].index(c) for c in columnas]
    nuevas = [list(filas[0])]
    for fila in filas[1:]:
        fila = list(fila)
        for i in posiciones:
            fecha = _fecha_o_none(fila[i])
            if fecha is not None:
                fila[i] = (fecha + timedelta(days=dias)).isoformat()
        nuevas.append(fila)
    return nuevas


def _precio_del_vecino(vecino, hacia_adelante):
    """Precio de la lista del año siguiente (o anterior) a partir del de `vecino`, terminado en 90 (1,792 → 1,790).

    Siempre cambia al menos 100 pesos: con precios chicos el redondeo solo dejaría dos años seguidos en lo mismo.
    """
    if hacia_adelante:
        return max(round(vecino * INFLACION_ANUAL / 100) * 100 - 10, vecino + 100)
    return max(min(round(vecino / INFLACION_ANUAL / 100) * 100 - 10, vecino - 100), 90)


def _precios_por_anio(filas, primer_anio, ultimo_anio):
    """Filas de precios_servicios.csv con una lista para cada año de primer_anio a ultimo_anio.

    Los años que la copia ya trae se conservan tal cual; los demás se calculan año con año a partir del
    más cercano (hacia atrás dividiendo y hacia adelante multiplicando por INFLACION_ANUAL), cada uno en su
    1 de enero.
    """
    encabezado, cuerpo = filas[0], filas[1:]
    i_srv, i_clase, i_precio, i_desde = (encabezado.index(c) for c in
                                         ("id_servicio", "clase_precio", "precio_mxn", "vigente_desde"))
    por_anio, orden = {}, []
    for fila in cuerpo:
        anio = int(fila[i_desde][:4])
        clave = (fila[i_srv], fila[i_clase])
        if clave not in orden:
            orden.append(clave)
        por_anio.setdefault(anio, {})[clave] = fila[i_desde], int(fila[i_precio])
    if not por_anio:
        raise ValueError("La copia de demostración no trae ninguna lista de precios.")
    desde, hasta = min(por_anio), max(por_anio)
    for anio in range(desde - 1, primer_anio - 1, -1):  # años anteriores: se dividen entre la inflación
        por_anio[anio] = {c: (f"{anio}-01-01", _precio_del_vecino(por_anio[anio + 1][c][1], False)) for c in orden}
    for anio in range(hasta + 1, ultimo_anio + 1):  # años posteriores: se multiplican
        por_anio[anio] = {c: (f"{anio}-01-01", _precio_del_vecino(por_anio[anio - 1][c][1], True)) for c in orden}
    nuevas = [encabezado]
    for clave in orden:
        for anio in sorted(a for a in por_anio if primer_anio <= a <= ultimo_anio and clave in por_anio[a]):
            vigente_desde, monto = por_anio[anio][clave]
            fila = [""] * len(encabezado)
            fila[i_srv], fila[i_clase], fila[i_precio], fila[i_desde] = clave[0], clave[1], str(monto), vigente_desde
            nuevas.append(fila)
    return nuevas


def _horas_repartidas(cantidad):
    """`cantidad` bloques del taller repartidos del primero al último del día."""
    bloques = config.bloques_de_cita()
    return [bloques[round(i * (len(bloques) - 1) / (cantidad - 1))] for i in range(cantidad)]


def _horas_por_llenar(ya_tomadas):
    """Horas para las citas que faltan hoy: las repartidas, quitando la más cercana a cada cita que ya había."""
    orden = {hora: i for i, hora in enumerate(config.bloques_de_cita())}
    libres = _horas_repartidas(CITAS_DE_HOY)
    for hora in sorted(ya_tomadas):
        if libres:
            libres.remove(min(libres, key=lambda h: abs(orden[h] - orden.get(hora, 0))))
    return libres


def _citas_de_hoy(historial, asesores, hoy):
    """Pone las citas de hoy y cierra las que quedaron en días anteriores (cambia las filas de `historial`).

    Para hoy se toman citas programadas de la propia copia: primero las que quedaron en días anteriores (la más
    reciente primero) y después las más lejanas. Solo cambian su fecha, su hora y, si hace falta porque ese
    bloque está ocupado, su asesor. Las de días anteriores que sobran quedan como NO_ASISTIO. En domingo no
    se pone ninguna.
    """
    columnas = historial[0]
    i_tipo, i_estado, i_fecha, i_hora, i_asesor = (columnas.index(c) for c in
                                                   ("tipo_registro", "estado_cita", "fecha_cita", "hora_cita",
                                                    "id_asesor"))
    texto_hoy = hoy.isoformat()
    programadas = [f for f in historial[1:] if f[i_estado] == citas.ESTADO_PROGRAMADA]

    if hoy.weekday() in config.DIAS_HABILES:
        activos = [f[asesores[0].index("id_asesor")] for f in asesores[1:] if f[asesores[0].index("activo")] == "SI"]
        ocupados = {(f[i_asesor], f[i_hora]) for f in historial[1:]
                    if f[i_tipo] == "CITA" and f[i_fecha] == texto_hoy and f[i_estado] in citas.ESTADOS_QUE_OCUPAN_BLOQUE}
        momento = lambda f: (f[i_fecha], f[i_hora])
        candidatas = (sorted((f for f in programadas if f[i_fecha] < texto_hoy), key=momento, reverse=True)
                      + sorted((f for f in programadas if f[i_fecha] > texto_hoy), key=momento, reverse=True))
        horas = _horas_por_llenar([f[i_hora] for f in programadas if f[i_fecha] == texto_hoy])
        for hora in horas:
            if not candidatas:
                break
            libres = [a for a in activos if (a, hora) not in ocupados]
            if not libres:
                continue
            fila = candidatas.pop(0)
            if fila[i_asesor] not in libres:  # el de la cita no puede: el libre con menos citas hoy
                fila[i_asesor] = min(libres, key=lambda a: sum(1 for asesor, _ in ocupados if asesor == a))
            fila[i_fecha], fila[i_hora] = texto_hoy, hora
            ocupados.add((fila[i_asesor], hora))

    for fila in programadas:
        if fila[i_fecha] < texto_hoy:
            fila[i_estado] = citas.ESTADO_NO_ASISTIO


def preparar(hoy=None, carpeta_demo=config.CARPETA_DEMO):
    """(textos, resumen): el contenido que tendrían los 7 CSV al resetear para `hoy`. No escribe nada.

    textos: {nombre de archivo: texto del CSV}. Lanza FileNotFoundError si falta un archivo de la copia.
    """
    hoy = hoy or config.hoy()
    ancla = fecha_ancla(carpeta_demo)
    semanas = semanas_a_recorrer(ancla, hoy)
    dias = semanas * 7

    tablas = {nombre: _leer(carpeta_demo, archivo) for nombre, archivo in datos.ARCHIVOS.items()}
    for nombre, columnas in COLUMNAS_FECHA.items():
        tablas[nombre] = _recorrer(tablas[nombre], columnas, dias)

    historial = tablas["historial"]
    encabezado = historial[0]
    i_tipo, i_estado = encabezado.index("tipo_registro"), encabezado.index("estado_cita")
    fechas_visitas = [
        f for fila in historial[1:]
        for f in (_fecha_o_none(fila[encabezado.index("fecha_servicio")]), _fecha_o_none(fila[encabezado.index("fecha_cita")]))
        if f is not None
    ]
    primer_anio = min(f.year for f in fechas_visitas)
    tablas["precios"] = _precios_por_anio(tablas["precios"], primer_anio, hoy.year)
    _citas_de_hoy(historial, tablas["asesores"], hoy)

    cuerpo = historial[1:]
    i_cita = encabezado.index("fecha_cita")
    fechas_programadas = [f[i_cita] for f in cuerpo if f[i_estado] == "PROGRAMADA"]
    resumen = Resumen(
        hoy=hoy, ancla=ancla, semanas=semanas,
        servicios=sum(1 for f in cuerpo if f[i_tipo] == "SERVICIO_REALIZADO"),
        programadas=len(fechas_programadas),
        de_hoy=fechas_programadas.count(hoy.isoformat()),
        no_asistio=sum(1 for f in cuerpo if f[i_estado] == "NO_ASISTIO"),
        canceladas=sum(1 for f in cuerpo if f[i_estado] == "CANCELADA"),
        primer_anio_precios=primer_anio, ultimo_anio_precios=hoy.year, filas_precios=len(tablas["precios"]) - 1,
    )
    return {datos.ARCHIVOS[nombre]: _texto(filas) for nombre, filas in tablas.items()}, resumen


def resetear(hoy=None, carpeta_demo=config.CARPETA_DEMO, carpeta_datos=config.CARPETA_DATOS):
    """Reemplaza los 7 CSV de `carpeta_datos` por la demostración puesta al día para `hoy`. Regresa el Resumen.

    Solo debe llamarse después de que el usuario confirmó. Todo va bajo BLOQUEO_ESCRITURA, igual que las citas.
    """
    textos, resumen = preparar(hoy, carpeta_demo)
    try:
        with datos.BLOQUEO_ESCRITURA:
            datos.escribir_varios(textos, carpeta_datos)
    except OSError as error:
        raise OSError(
            "No se pudieron resetear los datos (¿hay un CSV abierto en otro programa?). "
            f"Los datos quedaron como estaban. Detalle: {error}"
        ) from error
    return resumen
