"""Gráficas de la sección Estadísticas (Altair, con los colores de la app).

Solo arman la gráfica a partir de DataFrames ya calculados en `estadisticas.py`; no leen ni calculan datos.
"""

import altair as alt
import pandas as pd

import estilos as e
from estadisticas import MESES_CORTOS

# Un solo color por gráfica (un solo tipo de dato): azul acero para autos y ventas, ámbar oscuro para las faltas
COLOR_NO_ASISTIO = "#C77700"
# Estados de los autos, con las etiquetas que se ven en pantalla. El gris es a propósito: «perdidos» es lo apagado.
COLORES_ESTADO = {"Activos": e.AZUL_ACERO, "Por recuperar": COLOR_NO_ASISTIO, "Perdidos": e.TEXTO_SUAVE}
# Rampa de un solo tono (más ventas = más oscuro) para los sectores del pastel
RAMPA_VENTAS = ["#A9C4E6", e.AZUL_MARINO]


def barras_por_mes(df, columna, titulo, color, formato, alto=260):
    """Barras de los 12 meses con su cifra encima. Los meses que todavía no llegan quedan vacíos.

    df: columnas mes_corto, mes_nombre y `columna`. formato: de Vega (',.0f' o '$,.0f').
    """
    tope = max(float(df[columna].max()) if df[columna].notna().any() else 0.0, 1.0) * 1.18  # aire para la cifra
    y = alt.Y(f"{columna}:Q", title=None, axis=None, scale=alt.Scale(domain=[0, tope]))
    base = alt.Chart(df).encode(
        x=alt.X("mes_corto:N", sort=MESES_CORTOS, title=None,
                axis=alt.Axis(labelAngle=0, ticks=False, domainColor=e.BORDE, labelColor=e.TEXTO, labelFontSize=12)),
        y=y,
    )
    barras = base.mark_bar(color=color, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        tooltip=[alt.Tooltip("mes_nombre:N", title="Mes"), alt.Tooltip(f"{columna}:Q", title=titulo, format=formato)],
    )
    cifras = base.mark_text(dy=-8, fontSize=12, color=e.TEXTO).encode(text=alt.Text(f"{columna}:Q", format=formato))
    return (barras + cifras).properties(height=alto).configure_view(stroke=None)


def pastel_ventas(df, alto=300):
    """Pastel de ventas por mes (como en el boceto): un sector por mes, en orden de enero a diciembre.

    df: columnas mes, mes_corto, mes_nombre y ventas. Los meses sin ventas no aparecen.
    Cada sector lleva el mes y su porcentaje; el monto está en el tooltip.
    """
    d = df[df["ventas"].fillna(0) > 0].copy()
    d["parte"] = d["ventas"] / d["ventas"].sum()
    d["etiqueta"] = d.apply(lambda f: f"{f['mes_corto']} {f['parte']:.0%}", axis=1)
    base = alt.Chart(d).encode(
        theta=alt.Theta("ventas:Q", stack=True),
        order=alt.Order("mes:Q", sort="ascending"),
    )
    sectores = base.mark_arc(outerRadius=105, stroke="#FFFFFF", strokeWidth=2).encode(
        color=alt.Color("ventas:Q", scale=alt.Scale(range=RAMPA_VENTAS), legend=None),
        tooltip=[alt.Tooltip("mes_nombre:N", title="Mes"), alt.Tooltip("ventas:Q", title="Ventas", format="$,.0f"),
                 alt.Tooltip("parte:Q", title="Del año", format=".1%")],
    )
    etiquetas = base.mark_text(radius=128, fontSize=12, color=e.TEXTO).encode(text="etiqueta:N")
    return (sectores + etiquetas).properties(height=alto).configure_view(stroke=None)


def perfil_montana(df, alto=340):
    """Servicios por paquete como el perfil de una montaña (como en el boceto): una columna por paquete,
    de menor a mayor kilometraje, separadas por líneas verticales; la silueta sube con los servicios.

    df: columnas montana, km, servicios y posicion (de `estadisticas.servicios_por_paquete`).
    El paquete más solicitado se resalta; cada columna lleva su cifra y debajo el nombre de su montaña.
    """
    n = len(df)
    d = df.copy()
    d["centro"] = d["posicion"] + 0.5
    d["inicio"], d["fin"] = d["posicion"], d["posicion"] + 1
    d["etiqueta"] = d["montana"] + " · " + d["km"].map(lambda k: f"{k:,} km")
    tope = max(int(d["servicios"].max()), 1)
    # Silueta: pasa por el centro de cada columna y se extiende plana hasta los bordes (sin inventar valores)
    silueta = pd.concat([
        d[["centro", "servicios"]].iloc[[0]].assign(centro=0.0),
        d[["centro", "servicios"]],
        d[["centro", "servicios"]].iloc[[-1]].assign(centro=float(n)),
    ])
    x = alt.X("centro:Q", title=None, scale=alt.Scale(domain=[0, n], nice=False))
    y = alt.Y("servicios:Q", title=None, axis=None, scale=alt.Scale(domain=[0, tope * 1.2]))
    # Solo en el eje se abrevia «Pico de Orizaba»; el tooltip y el pie de la gráfica llevan el nombre completo
    nombres = "[" + ",".join(repr(m.replace("Pico de ", "P. ")) for m in d["montana"]) + "]"
    eje = alt.Axis(values=list(d["centro"]), labelExpr=f"{nombres}[floor(datum.value)]", labelAngle=-90, labelOverlap=False, ticks=False, grid=False,
                   domainColor=e.BORDE, labelColor="#8394A8", labelFontSize=19, labelFontWeight="bold", labelPadding=6)
    area = alt.Chart(silueta).mark_area(
        interpolate="monotone", color="#A9C4E6", opacity=0.85, line={"color": e.AZUL_ACERO, "strokeWidth": 2},
    ).encode(x=x.axis(eje), y=y)
    lineas = alt.Chart(pd.DataFrame({"borde": range(n + 1)})).mark_rule(color="#FFFFFF", strokeWidth=2).encode(
        x=alt.X("borde:Q", scale=alt.Scale(domain=[0, n], nice=False), axis=eje))
    # Zona de cada paquete: invisible, pero da el tooltip y resalta el más solicitado
    mejor = d["servicios"].eq(d["servicios"].max()) & (d["servicios"] > 0)
    zonas = alt.Chart(d.assign(mejor=mejor, base=0.0, techo=tope * 1.2)).mark_rect(color=e.AZUL_ACERO).encode(
        x=alt.X("inicio:Q", scale=alt.Scale(domain=[0, n], nice=False), axis=eje), x2="fin:Q",
        y=alt.Y("base:Q", scale=alt.Scale(domain=[0, tope * 1.2]), axis=None), y2="techo:Q",
        opacity=alt.condition(alt.datum.mejor, alt.value(0.28), alt.value(0)),
        tooltip=[alt.Tooltip("etiqueta:N", title="Paquete"), alt.Tooltip("servicios:Q", title="Servicios", format=",d")],
    )
    cifras = alt.Chart(d).mark_text(dy=-10, fontSize=13, fontWeight="bold", color=e.AZUL_MARINO).encode(
        x=alt.X("centro:Q", scale=alt.Scale(domain=[0, n], nice=False), axis=eje), y=y,
        text=alt.Text("servicios:Q", format=",d"))
    return (area + zonas + lineas + cifras).properties(height=alto).configure_view(stroke=None)


def barra_estados(conteos, alto=92):
    """Una sola barra dividida en tres (activos, por recuperar, perdidos) con la cifra de cada tramo.

    conteos: lista de (nombre, autos) en el orden en que se dibujan. Los nombres deben estar en COLORES_ESTADO.
    """
    total = sum(n for _, n in conteos) or 1
    filas, inicio = [], 0.0
    for nombre, n in conteos:
        fin = inicio + n / total
        filas.append({"estado": nombre, "autos": n, "inicio": inicio, "fin": fin, "centro": (inicio + fin) / 2,
                      "parte": n / total})
        inicio = fin
    d = pd.DataFrame(filas)
    x = alt.X("inicio:Q", axis=None, scale=alt.Scale(domain=[0, 1]))
    base = alt.Chart(d)
    barra = base.mark_bar(stroke="#FFFFFF", strokeWidth=2, cornerRadius=3, size=42).encode(
        x=x, x2="fin:Q",
        color=alt.Color(
            "estado:N", sort=list(COLORES_ESTADO),
            scale=alt.Scale(domain=list(COLORES_ESTADO), range=list(COLORES_ESTADO.values())),
            legend=alt.Legend(orient="bottom", title=None, symbolType="square", labelColor=e.TEXTO, labelFontSize=13),
        ),
        tooltip=[alt.Tooltip("estado:N", title="Estado"), alt.Tooltip("autos:Q", title="Autos", format=",d"),
                 alt.Tooltip("parte:Q", title="Del total", format=".1%")],
    )
    cifras = (
        base.transform_filter(alt.datum.parte >= 0.06)  # un tramo muy delgado no cabe con su cifra
        .mark_text(color="#FFFFFF", fontWeight="bold", fontSize=15)
        .encode(x=alt.X("centro:Q", axis=None, scale=alt.Scale(domain=[0, 1])), text=alt.Text("autos:Q", format=",d"))
    )
    return (barra + cifras).properties(height=alto).configure_view(stroke=None)
