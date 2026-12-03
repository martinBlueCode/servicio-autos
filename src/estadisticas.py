"""Estadísticas del taller: autos atendidos, ventas, asesores, estado de los clientes y citas no atendidas.

Lógica pura (sin Streamlit) para poder probarla. Solo lee; no escribe nada.

- «Autos atendidos» = servicios realizados (`SERVICIO_REALIZADO`) por fecha de servicio. Un auto que viene
  dos veces en el año cuenta dos veces.
- «Ventas» = precio de lista del paquete que se hizo, según la clase de precio del modelo del auto y la
  fecha del servicio (la misma regla de `precios.py`: la vigencia más reciente que no pase de esa fecha).
  Un servicio sin precio (modelo sin clase o fecha anterior a la primera lista) no suma nada y se cuenta aparte.
- Clientes activos / por recuperar / perdidos: se cuentan **autos**, igual que la sección «Clientes a recuperar»,
  para que las cifras coincidan con las pestañas de esa lista.
- «Citas no atendidas» = citas en `NO_ASISTIO`. El porcentaje se calcula sobre las citas que ya tuvieron su día
  (cumplidas + no asistió); las canceladas y las programadas no cuentan.
"""

import pandas as pd

import citas
import recuperar

MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]


def servicios_realizados(t, hoy):
    """Un renglón por servicio realizado (con fecha hasta hoy) y su precio de lista.

    Columnas: id_historial, id_automovil, id_servicio, id_asesor, fecha, anio, mes, clase_precio y
    precio (pesos; NaN si no hay precio para ese modelo en esa fecha).
    """
    h = t["historial"]
    s = h[(h["tipo_registro"] == "SERVICIO_REALIZADO") & (h["fecha_servicio"] != "")
          & (h["fecha_servicio"] <= hoy.isoformat())]
    s = s[["id_historial", "id_automovil", "id_servicio", "id_asesor", "fecha_servicio"]].copy()
    s["fecha"] = pd.to_datetime(s["fecha_servicio"], errors="coerce")
    s = s.dropna(subset=["fecha"]).drop(columns="fecha_servicio")

    # Clase de precio del modelo de cada auto ("" si el auto o el modelo no existen)
    clases = t["automoviles"][["id_automovil", "id_modelo"]].merge(
        t["modelos"][["id_modelo", "clase_precio"]], on="id_modelo", how="left")
    s = s.merge(clases[["id_automovil", "clase_precio"]], on="id_automovil", how="left")
    s["clase_precio"] = s["clase_precio"].fillna("").astype(str)

    # Precio vigente en la fecha del servicio: la fila de precios más reciente que no pase de esa fecha
    p = t["precios"][["id_servicio", "clase_precio", "precio_mxn", "vigente_desde"]].copy()
    p["vigente"] = pd.to_datetime(p["vigente_desde"], errors="coerce")
    p = p.dropna(subset=["vigente"]).sort_values("vigente")
    for llave in ("id_servicio", "clase_precio"):  # merge_asof exige el mismo tipo de texto en ambos lados
        s[llave] = s[llave].astype(str)
        p[llave] = p[llave].astype(str)
    s = s.sort_values("fecha")
    s = pd.merge_asof(
        s, p[["id_servicio", "clase_precio", "precio_mxn", "vigente"]],
        left_on="fecha", right_on="vigente", by=["id_servicio", "clase_precio"], direction="backward",
    )
    s["precio"] = s["precio_mxn"].astype("float64")
    s["anio"] = s["fecha"].dt.year
    s["mes"] = s["fecha"].dt.month
    columnas = ["id_historial", "id_automovil", "id_servicio", "id_asesor", "fecha", "anio", "mes",
                "clase_precio", "precio"]
    return s[columnas].reset_index(drop=True)


def anios(servicios, hoy):
    """Años para elegir, del más reciente al más antiguo: los que tienen servicios y el año de hoy."""
    return sorted(set(servicios["anio"].astype(int)) | {hoy.year}, reverse=True)


def _doce_meses(valores, anio, hoy, columna):
    """Los 12 meses del año con su valor; los meses que todavía no llegan quedan en NaN (sin barra)."""
    df = pd.DataFrame({"mes": range(1, 13)})
    df["mes_corto"] = df["mes"].map(lambda m: MESES_CORTOS[m - 1])
    df["mes_nombre"] = df["mes"].map(lambda m: MESES[m - 1])
    df[columna] = df["mes"].map(valores).fillna(0.0).astype("float64")
    if anio > hoy.year:
        df[columna] = float("nan")
    elif anio == hoy.year:
        df.loc[df["mes"] > hoy.month, columna] = float("nan")
    return df


def autos_por_mes(servicios, anio, hoy):
    """Autos atendidos por mes del año: columnas mes, mes_corto, mes_nombre y autos."""
    del_anio = servicios[servicios["anio"] == anio]
    return _doce_meses(del_anio.groupby("mes").size().to_dict(), anio, hoy, "autos")


def ventas_por_mes(servicios, anio, hoy):
    """Ventas (pesos) por mes del año: columnas mes, mes_corto, mes_nombre y ventas."""
    del_anio = servicios[servicios["anio"] == anio]
    return _doce_meses(del_anio.groupby("mes")["precio"].sum().to_dict(), anio, hoy, "ventas")


def total_autos(servicios, anio):
    return int((servicios["anio"] == anio).sum())


def total_ventas(servicios, anio):
    return int(servicios.loc[servicios["anio"] == anio, "precio"].sum())


def hay_precios(servicios, anio):
    """True si al menos un servicio del año tiene precio (si no, el año es anterior a la primera lista)."""
    return bool(servicios.loc[servicios["anio"] == anio, "precio"].notna().any())


def servicios_sin_precio(servicios, anio):
    """Cuántos servicios del año no tienen precio (modelo sin clase, o fecha anterior a la primera lista)."""
    return int(servicios.loc[servicios["anio"] == anio, "precio"].isna().sum())


def servicios_por_paquete(servicios, catalogo, anio):
    """Cuántos servicios se hicieron de cada paquete (montaña) en el año, de menor a mayor kilometraje.

    Columnas: id_servicio, montana, km, servicios, posicion (0 a N-1). Incluye los 16 paquetes del catálogo
    aunque tengan cero; un servicio con un id que no esté en el catálogo no se cuenta aquí.
    """
    hechos = servicios.loc[servicios["anio"] == anio, "id_servicio"].value_counts().to_dict()
    df = pd.DataFrame({
        "id_servicio": catalogo["id_servicio"].astype(str),
        "montana": catalogo["montana"].astype(str),
        "km": pd.to_numeric(catalogo["kilometraje_servicio"], errors="coerce"),
    }).dropna(subset=["km"]).sort_values("km").reset_index(drop=True)
    df["km"] = df["km"].astype(int)
    df["servicios"] = df["id_servicio"].map(lambda i: int(hechos.get(i, 0)))
    df["posicion"] = range(len(df))
    return df


def por_asesor(servicios, asesores, anio):
    """Autos atendidos y ventas de cada asesor en el año, del que más autos atendió al que menos.

    Columnas: id_asesor, asesor, autos, ventas. Incluye a todos los asesores de asesores.csv (aunque tengan
    cero) y a cualquier id que aparezca en el historial aunque ya no esté en el catálogo.
    """
    del_anio = servicios[servicios["anio"] == anio]
    autos = del_anio.groupby("id_asesor").size().to_dict()
    ventas = del_anio.groupby("id_asesor")["precio"].sum().to_dict()
    ids = list(asesores["id_asesor"]) + [a for a in autos if a not in set(asesores["id_asesor"])]
    filas = [
        {"id_asesor": a, "asesor": citas.nombre_asesor(asesores, a), "autos": int(autos.get(a, 0)),
         "ventas": int(ventas.get(a, 0))}
        for a in ids
    ]
    df = pd.DataFrame(filas, columns=["id_asesor", "asesor", "autos", "ventas"])
    return df.sort_values(["autos", "ventas", "asesor"], ascending=[False, False, True]).reset_index(drop=True)


def estado_de_autos(t, servicios, lista_a_recuperar):
    """Cuántos autos hay activos, por recuperar y perdidos (hoy), y cuántos nunca han venido a servicio.

    «Por recuperar» y «perdidos» salen de la lista de `recuperar.clientes_a_recuperar` (de 180 a 730 días
    sin servicio, y más de 730). Activo = tiene servicios y no está en esa lista. Los autos que nunca han
    tenido un servicio no son ni activos ni perdidos: van aparte como `sin_visitas`.
    """
    en_catalogo = set(t["automoviles"]["id_automovil"])
    con_servicio = len(set(servicios["id_automovil"]) & en_catalogo)
    por_recuperar, perdidos = recuperar.separar(lista_a_recuperar)
    return {
        "activos": max(con_servicio - len(lista_a_recuperar), 0),
        "por_recuperar": len(por_recuperar),
        "perdidos": len(perdidos),
        "sin_visitas": len(en_catalogo) - con_servicio,
    }


def citas_ya_vencidas(t, anio):
    """Citas del año que ya tuvieron su día: cumplidas o no asistió (por fecha de la cita)."""
    h = t["historial"]
    c = h[(h["tipo_registro"] == "CITA") & h["estado_cita"].isin(["CUMPLIDA", "NO_ASISTIO"])
          & (h["fecha_cita"].str[:4] == str(anio))]
    return c[["id_historial", "id_automovil", "id_asesor", "fecha_cita", "estado_cita"]].copy()


def no_asistio_por_mes(vencidas, anio, hoy):
    """Citas en NO_ASISTIO por mes del año: columnas mes, mes_corto, mes_nombre y no_asistio."""
    no_asistio = vencidas[vencidas["estado_cita"] == "NO_ASISTIO"]
    meses = no_asistio["fecha_cita"].str[5:7].astype(int)
    return _doce_meses(meses.value_counts().to_dict(), anio, hoy, "no_asistio")


def resumen_no_asistio(vencidas):
    """(no asistieron, citas que ya tuvieron su día, porcentaje). El porcentaje es 0.0 si no hay citas."""
    cerradas = len(vencidas)
    faltaron = int((vencidas["estado_cita"] == "NO_ASISTIO").sum())
    return faltaron, cerradas, (100.0 * faltaron / cerradas if cerradas else 0.0)
